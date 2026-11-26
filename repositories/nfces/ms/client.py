from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from ..sp.parser import ParsedNFe
from . import parser
from .errors import (
    MSConsultationExhaustedError,
    MSInvalidAccessKeyError,
    MSPortalPageError,
    MSQRCodeRequiredError,
    RetryableMSError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.dfe.ms.gov.br"
QR_PATH = "/nfce/qrcode/"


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
    """Consult the MS NFC-e through its QR Code only."""

    del fallback
    if not qr_code:
        raise MSQRCodeRequiredError(
            "A consulta de NFC-e no Mato Grosso do Sul exige o QR Code; "
            "a consulta pela chave usa reCAPTCHA e não é automatizada."
        )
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
