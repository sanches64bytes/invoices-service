from __future__ import annotations

import base64
import logging
import re
import time
from collections.abc import Callable
from io import BytesIO
from typing import Any

import httpx
import pytesseract
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

from ..captcha import remote_candidate
from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    ACCaptchaError,
    ACConsultationExhaustedError,
    ACPortalPageError,
    RetryableACError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.sefaznet.ac.gov.br"
CONSULTATION_PATH = "/nfce/consulta.xhtml"
DANFE_PATH = "/nfce/danfeNfce.xhtml"
DETAILED_PATH = "/nfce/danfe.xhtml"
DEFAULT_MAX_ATTEMPTS = 5
RETRY_BACKOFF_SECONDS = 1.0


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> BeautifulSoup:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableACError("Falha de transporte ao consultar a SEFAZ-AC.") from exc
    logger.debug(
        "ac_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return _page(response)


def _hidden_fields(page: BeautifulSoup, form_id: str) -> dict[str, str]:
    form = page.find("form", id=form_id)
    if form is None:
        raise ACPortalPageError(f"Formulário ausente: {form_id}")
    return {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") == "hidden"
    }


def _form_action(page: BeautifulSoup, form_id: str, fallback: str) -> str:
    form = page.find("form", id=form_id)
    return form.get("action") if form and form.get("action") else fallback


def _format_key(access_key: str) -> str:
    return " ".join(access_key[index : index + 4] for index in range(0, 44, 4))


def _captcha_candidates(
    page: BeautifulSoup, proxy: ProxyConfig | None = None
) -> list[str]:
    image = page.find("img", id="img")
    source = image.get("src") if image else None
    if not source or "," not in source:
        raise ACPortalPageError("A imagem de captcha não foi encontrada.")
    try:
        encoded = source.split(",", 1)[1].split(";", 1)[0]
        image_data = base64.b64decode(encoded)
        original = Image.open(BytesIO(image_data)).convert("L")
    except (ValueError, OSError) as exc:
        raise ACPortalPageError(
            "Não foi possível carregar o captcha da SEFAZ-AC."
        ) from exc

    remote = remote_candidate(original, {6}, proxy=proxy)
    if remote:
        return [remote]
    enlarged = original.resize(
        (original.width * 4, original.height * 4), Image.Resampling.LANCZOS
    )
    contrasted = ImageOps.autocontrast(enlarged)
    variants = (
        original,
        enlarged,
        contrasted,
        ImageOps.invert(contrasted),
        contrasted.point(lambda pixel: 255 if pixel > 120 else 0),
        contrasted.point(lambda pixel: 255 if pixel > 170 else 0),
    )
    candidates: list[str] = []
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
            value = pytesseract.image_to_string(
                variant,
                lang="por",
                config=(
                    f"--psm {psm} "
                    "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                    "abcdefghijklmnopqrstuvwxyz0123456789"
                ),
            )
            value = re.sub(r"[^A-Za-z0-9]", "", value).lower()
            if len(value) == 6 and value not in candidates:
                candidates.append(value)
    if not candidates:
        raise ACCaptchaError("Não foi possível interpretar o captcha da SEFAZ-AC.")
    return candidates


def _query_summary(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    initial = _request(client, "GET", CONSULTATION_PATH)
    action = _form_action(initial, "consulta_nfce", CONSULTATION_PATH)
    fields = _hidden_fields(initial, "consulta_nfce")
    fields.update(
        {
            "consulta_nfce": "consulta_nfce",
            "chave_acesso": _format_key(access_key),
            "tpAmb": "1",
            "javax.faces.source": "j_idt22",
            "javax.faces.partial.event": "click",
            "javax.faces.partial.execute": "j_idt22 consulta_nfce",
            "javax.faces.partial.render": "consulta_nfce",
            "javax.faces.behavior.event": "action",
            "javax.faces.partial.ajax": "true",
        }
    )
    for captcha in _captcha_candidates(initial, proxy):
        request_fields = {**fields, "j_idt15": captcha}
        _request(
            client,
            "POST",
            action,
            data=request_fields,
            headers={"Faces-Request": "partial/ajax"},
        )
        danfe = _request(client, "GET", DANFE_PATH)
        if danfe.select_one("#danfe"):
            return danfe
        time.sleep(0.5)
    raise ACCaptchaError("O captcha informado foi rejeitado pela SEFAZ-AC.")


def _query_detailed(client: httpx.Client, summary: BeautifulSoup) -> BeautifulSoup:
    fields = _hidden_fields(summary, "menudanfe")
    fields.update(
        {
            "menudanfe": "menudanfe",
            "javax.faces.source": "j_idt9",
            "javax.faces.partial.event": "click",
            "javax.faces.partial.execute": "j_idt9 j_idt9",
            "javax.faces.behavior.event": "action",
            "javax.faces.partial.ajax": "true",
        }
    )
    action = _form_action(summary, "menudanfe", DANFE_PATH)
    _request(
        client,
        "POST",
        action,
        data=fields,
        headers={"Faces-Request": "partial/ajax"},
    )
    detailed = _request(client, "GET", DETAILED_PATH)
    if not detailed.select_one("#TabbedPanels2"):
        raise ACPortalPageError("A SEFAZ-AC não retornou a consulta detalhada.")
    return detailed


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> parser.ParsedNFe:
    """Consult an NFC-e through the legacy SEFAZ-AC JSF portal."""

    del fallback, qr_code
    attempts = max(1, min(max_attempts, DEFAULT_MAX_ATTEMPTS))
    last_error: RetryableACError | None = None
    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            options: dict[str, Any] = {
                "base_url": BASE_URL,
                "headers": browser_headers(),
                "follow_redirects": True,
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                summary = _query_summary(client, access_key, proxy)
                detailed = _query_detailed(client, summary)
                return parser.parse_ac_nfce_html(detailed, access_key)
        except RetryableACError as exc:
            last_error = exc
            logger.warning(
                "ac_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
            if attempt < attempts:
                time.sleep(RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1)))
    raise ACConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Acre falharam."
    ) from last_error
