from __future__ import annotations

import logging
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
    PEConsultationExhaustedError,
    PEInvalidAccessKeyError,
    PEPortalPageError,
    RetryablePEError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://nfce.sefaz.pe.gov.br"
QR_PATH = "/nfce/consulta"
KEY_PATH = "/nfce-web/entradaConsNfce?tp=C"
KEY_SUBMIT_PATH = "/nfce-web/consNfce"


def _request(client: httpx.Client, **kwargs: Any) -> bytes:
    try:
        response = client.request(follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryablePEError("Falha de transporte ao consultar a SEFAZ-PE.") from exc
    logger.debug(
        "pe_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        kwargs.get("method"),
        kwargs.get("url"),
        response.status_code,
        len(response.content),
    )
    return response.content


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> bytes:
    start = _request(client, method="GET", url=KEY_PATH)
    page = BeautifulSoup(start, "html.parser")
    token = solve_site_challenge(
        page,
        "https://nfce.sefaz.pe.gov.br/nfce/consulta",
        proxy=proxy,
    )
    if not token:
        raise PEPortalPageError("Não foi possível obter o token reCAPTCHA da SEFAZ-PE.")
    return _request(
        client,
        method="POST",
        url=KEY_SUBMIT_PATH,
        data={
            "tp": "C",
            "chave": access_key,
            "g-recaptcha-response": token,
        },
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
) -> ParsedNFe:
    """Consult the complete PE NFC-e XML through QR Code or access key."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryablePEError | None = None
    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            options: dict[str, Any] = {
                "base_url": BASE_URL,
                "headers": browser_headers(),
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                if not qr_code:
                    content = _query_key(client, access_key, proxy)
                    return parser.parse_pe_nfce_xml(content, access_key)
                content = _request(
                    client, method="GET", url=QR_PATH, params={"p": qr_code}
                )
                try:
                    invoice = parser.parse_pe_nfce_xml(content, access_key, qr_code)
                except ValueError as exc:
                    if "chave retornada" in str(exc):
                        raise PEInvalidAccessKeyError(str(exc)) from exc
                    raise PEPortalPageError(str(exc)) from exc
                if (
                    invoice.identification.current_status
                    and "autorizado"
                    not in invoice.identification.current_status.lower()
                ):
                    raise PEPortalPageError("A NFC-e não está autorizada na SEFAZ-PE.")
                return invoice
        except RetryablePEError as exc:
            last_error = exc
            logger.warning(
                "pe_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise PEConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Pernambuco falharam."
    ) from last_error
