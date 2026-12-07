from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..captcha import solve_site_challenge
from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from ..sp.parser import ParsedNFe
from . import parser
from .errors import (
    MSConsultationExhaustedError,
    MSInvalidAccessKeyError,
    MSPortalPageError,
    RetryableMSError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.dfe.ms.gov.br"
QR_PATH = "/nfce/qrcode/"
KEY_PATH = "/nfce/consulta/"


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> BeautifulSoup:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableMSError("Falha de transporte ao consultar a SEFAZ-MS.") from exc
    logger.debug(
        "ms_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    content = re.sub(rb"^\s*<\?xml[^>]*\?>", b"", response.content, count=1)
    return BeautifulSoup(content, "html.parser")


def _extract_access_key(page: BeautifulSoup) -> str | None:
    node = page.select_one(".chave")
    text = node.get_text(" ", strip=True) if node else page.get_text(" ", strip=True)
    digits = re.sub(r"\D", "", text)
    match = re.search(r"50\d{42}", digits)
    return match.group(0) if match else None


def _validate_result(page: BeautifulSoup, access_key: str) -> None:
    returned_key = _extract_access_key(page)
    if returned_key is None:
        raise MSPortalPageError("O QR Code não retornou uma NFC-e válida na SEFAZ-MS.")
    if returned_key != access_key:
        raise MSInvalidAccessKeyError(
            "A chave retornada não corresponde ao QR Code informado."
        )
    if not page.select_one("#tabResult") or not page.select_one("#infos"):
        raise MSPortalPageError("A SEFAZ-MS não retornou o resumo da NFC-e.")


def _form_fields(page: BeautifulSoup) -> dict[str, str]:
    form = page.select_one("form#formListar")
    if form is None:
        raise MSPortalPageError("A SEFAZ-MS não retornou o formulário de consulta.")
    fields: dict[str, str] = {}
    for node in form.select("input[type='hidden']"):
        name = node.get("name")
        if name:
            fields[name] = node.get("value", "")
    return fields


def _form_action(page: BeautifulSoup) -> str:
    form = page.select_one("form#formListar")
    action = form.get("action") if form else None
    return action or KEY_PATH


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    start = _request(client, "GET", KEY_PATH)
    token = solve_site_challenge(
        start,
        "https://www.dfe.ms.gov.br/nfce/consulta/",
        proxy=proxy,
    )
    if not token:
        raise MSPortalPageError("Não foi possível obter o token reCAPTCHA da SEFAZ-MS.")
    payload = _form_fields(start)
    payload.update(
        {
            "formListar:j_idt24": "1",
            "formListar:j_idt29": access_key,
            "g-recaptcha-response": token,
            "formListar:enter": "formListar:enter",
        }
    )
    return _request(client, "POST", _form_action(start), data=payload)


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = 3,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> ParsedNFe:
    """Consult the MS NFC-e through its QR Code or access key."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableMSError | None = None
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
                if not qr_code:
                    page = _query_key(client, access_key, proxy)
                    _validate_result(page, access_key)
                    return parser.parse_ms_nfce_html(page)
                page = _request(client, "GET", QR_PATH, params={"p": qr_code})
                _validate_result(page, access_key)
                return parser.parse_ms_nfce_html(page, qr_code=qr_code)
        except RetryableMSError as exc:
            last_error = exc
            logger.warning(
                "ms_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise MSConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Mato Grosso do Sul falharam."
    ) from last_error
