from __future__ import annotations

import json
import logging
import random
import re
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
    RetryableRRError,
    RRCaptchaError,
    RRConsultationExhaustedError,
    RRInvalidAccessKeyError,
    RRNFCeError,
    RRPortalPageError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://portalweb.sefaz.rr.gov.br/nfce/servlet"
CONSULTATION_PATH = "/wp_consulta_nfce"
QR_PATH = "/qrcode"
CAPTCHA_IMAGE_PATH = "/../static/Captcha/images"
CAPTCHA_IMAGE_COUNT = 191


def _response_page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableRRError("Falha de transporte ao consultar a SEFAZ-RR.") from exc
    return response


def _captcha_candidates(
    page: BeautifulSoup, client: httpx.Client, proxy: ProxyConfig | None = None
) -> list[str]:
    candidates: dict[str, float] = {}
    config = (
        "--psm {psm} -c tessedit_char_whitelist="
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    )
    for image_number in random.sample(range(1, CAPTCHA_IMAGE_COUNT + 1), 8):
        try:
            response = _request(
                client,
                "GET",
                f"{CAPTCHA_IMAGE_PATH}/{image_number}.jpg",
            )
            original = Image.open(BytesIO(response.content)).convert("L")
        except OSError, RetryableRRError:
            continue
        remote = remote_candidate(original, set(range(4, 11)), proxy=proxy)
        if remote:
            return [remote]
        enlarged = original.resize(
            (original.width * 5, original.height * 5), Image.Resampling.LANCZOS
        )
        variants = (
            original,
            enlarged,
            ImageOps.autocontrast(enlarged),
            ImageOps.invert(ImageOps.autocontrast(enlarged)),
        )
        for variant in variants:
            for psm in (6, 7, 8, 10, 11, 13):
                data = pytesseract.image_to_data(
                    variant,
                    lang="eng",
                    config=config.format(psm=psm),
                    output_type=pytesseract.Output.DICT,
                )
                value = "".join(
                    re.sub(r"[^A-Za-z0-9]", "", text) for text in data["text"] if text
                )
                if 4 <= len(value) <= 10:
                    confidence = [
                        float(raw) for raw in data["conf"] if raw not in {"", "-1"}
                    ]
                    candidates[value] = max(
                        sum(confidence) / len(confidence) if confidence else 0.0,
                        candidates.get(value, 0.0),
                    )
    if not candidates:
        raise RRCaptchaError("Não foi possível interpretar o CAPTCHA da SEFAZ-RR.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _gx_state(page: BeautifulSoup, *, captcha_valid: bool) -> dict[str, Any]:
    node = page.select_one("input[name='GXState']")
    if node is None:
        raise RRPortalPageError("O estado da sessão GeneXus não foi encontrado.")
    try:
        state = json.loads(node.get("value", "{}"))
    except json.JSONDecodeError as exc:
        raise RRPortalPageError("O estado da sessão SEFAZ-RR está inválido.") from exc
    state.update(
        {
            "_EventName": "E'CONSULTAR'.",
            "CAPTCHA1_Validationresult": 1 if captcha_valid else 0,
            "IsModified": "1",
            "CAPTCHA1_Width": "140",
            "CAPTCHA1_Height": "39",
            "CAPTCHA1_Visible": 1,
        }
    )
    return state


def _is_result(page: BeautifulSoup) -> bool:
    return bool(page.select_one(".gx-cupom"))


def _query_qr(client: httpx.Client, access_key: str, qr_code: str) -> BeautifulSoup:
    page = _response_page(_request(client, "GET", QR_PATH, params={"p": qr_code}))
    if not _is_result(page):
        raise RRPortalPageError("O QR Code não retornou uma NFC-e válida na SEFAZ-RR.")
    return page


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    initial = _response_page(_request(client, "GET", CONSULTATION_PATH))
    form = initial.select_one("form#MAINFORM")
    if form is None:
        raise RRPortalPageError("O formulário da SEFAZ-RR não foi encontrado.")
    action = form.get("action") or CONSULTATION_PATH
    fields = {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") == "hidden"
    }
    for captcha in _captcha_candidates(initial, client, proxy)[:5]:
        fields["GXState"] = json.dumps(
            _gx_state(initial, captcha_valid=True), separators=(",", ":")
        )
        response = _request(
            client,
            "POST",
            action,
            params={"gx-no-cache": "1"},
            data={
                **fields,
                "vNFCE_NR_DANF": access_key,
                "cfield": captcha,
                "BTNCONSULTARGX": "Consultar NFC-e",
                "BTNNOVACONSULTAGX": "Nova consulta",
            },
            headers={
                "gxajaxrequest": "1",
                "Origin": "https://portalweb.sefaz.rr.gov.br",
                "Referer": f"{BASE_URL}{CONSULTATION_PATH}",
            },
        )
        try:
            payload = response.json()
            caption = payload["gxProps"][0]["TEXTBLOCKMENSAGEM"]["Caption"]
            page = BeautifulSoup(caption, "html.parser")
        except (ValueError, KeyError, TypeError) as exc:
            raise RRPortalPageError(
                "A resposta AJAX da SEFAZ-RR está inválida."
            ) from exc
        if _is_result(page):
            return page
    raise RRCaptchaError(
        "Todas as alternativas de CAPTCHA da SEFAZ-RR foram rejeitadas."
    )


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = 3,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> parser.ParsedNFe:
    """Consult RR by QR Code first, or by key with image CAPTCHA."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RRNFCeError | None = None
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
                page = (
                    _query_qr(client, access_key, qr_code)
                    if qr_code
                    else _query_key(client, access_key, proxy)
                )
                return parser.parse_rr_nfce_html(
                    page, access_key=access_key, qr_code=qr_code
                )
        except (
            RetryableRRError,
            RRCaptchaError,
            RRPortalPageError,
            RRInvalidAccessKeyError,
        ) as exc:
            last_error = exc
            logger.warning(
                "rr_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise RRConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Roraima falharam."
    ) from last_error
