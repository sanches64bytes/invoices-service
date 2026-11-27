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
    RetryableROError,
    ROConsultationExhaustedError,
    ROInvalidAccessKeyError,
    ROPortalPageError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.nfce.sefin.ro.gov.br"
CONSULTATION_PATH = "/consultanfce/consulta.jsp"


def _request(
    client: httpx.Client, *, access_key: str, qr_code: str | None
) -> BeautifulSoup:
    params = {"p": qr_code} if qr_code else {"chNFe": access_key, "tpAmb": "1"}
    try:
        response = client.get(
            CONSULTATION_PATH,
            params=params,
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableROError("Falha de transporte ao consultar a SEFIN-RO.") from exc
    logger.debug(
        "ro_nfce.http endpoint=%s status=%s bytes=%s",
        CONSULTATION_PATH,
        response.status_code,
        len(response.content),
    )
    return BeautifulSoup(response.content, "html.parser")


def _validate_page(page: BeautifulSoup, access_key: str) -> None:
    key_node = page.select_one("#sefin_dados_gerais")
    text = (
        key_node.get_text(" ", strip=True)
        if key_node
        else page.get_text(" ", strip=True)
    )
    if access_key not in text:
        lowered = text.lower()
        if "não encontrada" in lowered or "nao encontrada" in lowered:
            raise ROInvalidAccessKeyError("A NFC-e não foi encontrada na SEFIN-RO.")
        raise ROPortalPageError("A SEFIN-RO não retornou uma NFC-e válida.")
    if not page.select_one("#sefin_NFCe") or not page.select_one("#sefin_Prod"):
        raise ROPortalPageError("A SEFIN-RO não retornou a página detalhada da NFC-e.")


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
    """Consult a detailed NFC-e through the SEFIN-RO public HTML portal."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableROError | None = None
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
                page = _request(client, access_key=access_key, qr_code=qr_code)
                _validate_page(page, access_key)
                return parser.parse_ro_nfce_html(
                    page,
                    access_key=access_key,
                    qr_code=qr_code,
                )
        except RetryableROError as exc:
            last_error = exc
            logger.warning(
                "ro_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
        except (ROInvalidAccessKeyError, ROPortalPageError) as exc:
            raise exc
        except ValueError as exc:
            raise ROPortalPageError(str(exc)) from exc
    raise ROConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Rondônia falharam."
    ) from last_error
