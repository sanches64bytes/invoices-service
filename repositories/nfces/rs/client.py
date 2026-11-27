from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import httpx
from bs4 import BeautifulSoup

from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    RetryableRSError,
    RSConsultationExhaustedError,
    RSInvalidAccessKeyError,
    RSPortalPageError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

LEGACY_BASE_URL = "https://www.sefaz.rs.gov.br"
LEGACY_START_PATH = "/ASP/AAE_ROOT/NFE/SAT-WEB-NFE-NFC_1.asp"
LEGACY_QUERY_PATH = "/ASP/AAE_ROOT/NFE/SAT-WEB-NFE-NFC_2.asp"
QR_BASE_URL = "https://dfe-portal.svrs.rs.gov.br"
QR_PATH = "/Dfe/QrCodeNFce"


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableRSError("Falha de transporte ao consultar a SEFAZ-RS.") from exc
    return response


def _query_key(client: httpx.Client, access_key: str) -> BeautifulSoup:
    _request(client, "GET", LEGACY_START_PATH)
    response = _request(
        client,
        "POST",
        LEGACY_QUERY_PATH,
        data={"HML": "false", "chaveNFe": access_key, "Action": "Avançar"},
        headers={"Referer": f"{LEGACY_BASE_URL}{LEGACY_START_PATH}"},
    )
    page = BeautifulSoup(response.content, "html.parser")
    if not page.select_one("#nfce"):
        raise RSPortalPageError("A consulta legada da SEFAZ-RS não retornou a NFC-e.")
    return page


def _query_qr(client: httpx.Client, access_key: str, qr_code: str) -> BeautifulSoup:
    response = _request(
        client,
        "GET",
        f"{QR_BASE_URL}{QR_PATH}",
        params={"p": qr_code},
    )
    page = BeautifulSoup(response.content, "html.parser")
    if not page.select_one("#tabResult") or not page.select_one("#infos"):
        raise RSPortalPageError("O QR Code não retornou uma NFC-e válida na SEFAZ-RS.")
    return page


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
    """Consult RS by key in the legacy detailed portal or QR summary endpoint."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableRSError | None = None
    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            options: dict[str, Any] = {
                "base_url": LEGACY_BASE_URL,
                "headers": browser_headers(),
                "follow_redirects": True,
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                if qr_code:
                    page = _query_qr(client, access_key, qr_code)
                else:
                    page = _query_key(client, access_key)
                return parser.parse_rs_nfce_html(
                    page, access_key=access_key, qr_code=qr_code
                )
        except (RetryableRSError, RSPortalPageError, RSInvalidAccessKeyError) as exc:
            last_error = exc
            logger.warning(
                "rs_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise RSConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Rio Grande do Sul falharam."
    ) from last_error
