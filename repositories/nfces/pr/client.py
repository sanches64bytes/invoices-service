from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from io import BytesIO
from typing import Any
from urllib.parse import urljoin

import httpx
import pytesseract
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

from ..captcha import remote_candidate
from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from ..sp.parser import ParsedNFe
from . import parser
from .errors import (
    PRCaptchaError,
    PRConsultationExhaustedError,
    PRInvalidAccessKeyError,
    PRPortalPageError,
    RetryablePRError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://sped.fazenda.pr.gov.br"
KEY_PATH = "/NFCe/webservices/sped/nfce/completa"
QR_BASE_URL = "https://www.fazenda.pr.gov.br"
QR_PATH = "/nfce/qrcode"
DEFAULT_MAX_ATTEMPTS = 3


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryablePRError("Falha de transporte ao consultar a SEFAZ-PR.") from exc
    return response


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _captcha_candidates(
    client: httpx.Client, page: BeautifulSoup, proxy: ProxyConfig | None = None
) -> list[str]:
    image = page.select_one("img[alt='CAPTCHA de imagem']")
    sid = page.select_one("input[name='captcha_sid']")
    if image is None or sid is None:
        raise PRPortalPageError("A imagem de CAPTCHA da SEFAZ-PR não foi encontrada.")
    try:
        response = _request(client, "GET", image.get("src", ""))
        original = Image.open(BytesIO(response.content)).convert("L")
    except (OSError, httpx.HTTPError) as exc:
        raise PRCaptchaError(
            "Não foi possível carregar o CAPTCHA da SEFAZ-PR."
        ) from exc

    remote = remote_candidate(original, set(range(4, 9)), proxy=proxy)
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
    candidates: dict[str, float] = {}
    config = (
        "--psm {psm} -c tessedit_char_whitelist="
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    )
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
            data = pytesseract.image_to_data(
                variant,
                lang="eng",
                config=config.format(psm=psm),
                output_type=pytesseract.Output.DICT,
            )
            values = []
            confidence = []
            for text, raw_confidence in zip(data["text"], data["conf"], strict=False):
                value = re.sub(r"[^A-Za-z0-9]", "", text)
                if value:
                    values.append(value)
                    try:
                        confidence.append(float(raw_confidence))
                    except ValueError:
                        confidence.append(0.0)
            candidate = "".join(values)
            if 4 <= len(candidate) <= 8:
                score = sum(confidence) / len(confidence) if confidence else 0.0
                candidates[candidate] = max(score, candidates.get(candidate, 0.0))
    if not candidates:
        raise PRCaptchaError("Não foi possível interpretar o CAPTCHA da SEFAZ-PR.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _key_form(page: BeautifulSoup, access_key: str) -> tuple[str, dict[str, str]]:
    form = next(
        (
            item
            for item in page.find_all(
                "form", action=re.compile("NFCe/webservices/sped/nfce/completa")
            )
            if item.select_one("input[name='captcha_sid']")
        ),
        None,
    )
    if form is None:
        raise PRPortalPageError(
            "O formulário de consulta da SEFAZ-PR não foi encontrado."
        )
    fields = {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") in {"hidden", "radio"}
    }
    fields.update(
        {
            "txRota": "nfce",
            "txTipo": "completa",
            "txOrigem": "formulario",
            "txChave": access_key,
            "validador": "",
            "txAmbiente": "1",
            "op": "Consultar",
        }
    )
    return urljoin(BASE_URL, form.get("action") or KEY_PATH), fields


def _validate_page(page: BeautifulSoup, access_key: str) -> None:
    key = (
        re.sub(r"\D", "", page.select_one(".chave").get_text())
        if page.select_one(".chave")
        else ""
    )
    if key and key != access_key:
        raise PRInvalidAccessKeyError("A chave retornada não corresponde à consulta.")
    text = page.get_text(" ", strip=True).lower()
    if "captcha" in text and not page.select_one("#tabResult"):
        raise PRCaptchaError("O CAPTCHA da SEFAZ-PR foi rejeitado.")
    if not page.select_one("#tabResult") or not page.select_one("#infos"):
        raise PRPortalPageError("A SEFAZ-PR não retornou a DANFE da NFC-e.")


def _query_qr(client: httpx.Client, access_key: str, qr_code: str) -> ParsedNFe:
    response = client.get(
        f"{QR_BASE_URL}{QR_PATH}",
        params={"p": qr_code},
        follow_redirects=True,
    )
    response.raise_for_status()
    page = _page(response)
    _validate_page(page, access_key)
    return parser.parse_pr_nfce_html(page, qr_code=qr_code)


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> ParsedNFe:
    start = _page(_request(client, "GET", KEY_PATH))
    action, fields = _key_form(start, access_key)
    for captcha in _captcha_candidates(client, start, proxy):
        payload = {**fields, "captcha_response": captcha}
        result = _page(
            _request(
                client,
                "POST",
                action,
                data=payload,
                headers={"Origin": BASE_URL, "Referer": f"{BASE_URL}{KEY_PATH}"},
            )
        )
        try:
            _validate_page(result, access_key)
            return parser.parse_pr_nfce_html(result)
        except PRCaptchaError:
            continue
    raise PRCaptchaError(
        "Todas as alternativas de CAPTCHA da SEFAZ-PR foram rejeitadas."
    )


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> ParsedNFe:
    """Consult PR by QR Code first, then by key with image CAPTCHA."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryablePRError | None = None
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
                if qr_code:
                    try:
                        return _query_qr(client, access_key, qr_code)
                    except (PRPortalPageError, RetryablePRError) as exc:
                        logger.warning(
                            "pr_nfce.qr_failed code=%s", getattr(exc, "code", "error")
                        )
                return _query_key(client, access_key, proxy)
        except (RetryablePRError, PRPortalPageError, PRCaptchaError) as exc:
            last_error = exc
            logger.warning(
                "pr_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
            time.sleep(0.5)
    raise PRConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Paraná falharam."
    ) from last_error
