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
    GOConsultationExhaustedError,
    GOPortalPageError,
    RetryableGOError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://nfeweb.sefaz.go.gov.br/nfeweb"
QR_PATH = "/sites/nfce/danfeNFCe"
DETAIL_PATH = "/sites/nfce/render/NFCe"
KEY_PATH = "/sites/nfe/consulta-completa"
RENDER_PATH = "/sites/nfce/render/xml-consulta-completa"


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableGOError("Falha de transporte ao consultar a SEFAZ-GO.") from exc
    logger.debug(
        "go_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return response


def _validate_qr_page(page: BeautifulSoup, access_key: str) -> None:
    iframe = page.find("iframe", src=True)
    if iframe is None or access_key not in iframe.get("src", ""):
        raise GOPortalPageError("O QR Code não retornou uma NFC-e válida na SEFAZ-GO.")


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    start = BeautifulSoup(
        _request(client, "GET", KEY_PATH).content,
        "html.parser",
    )
    token = solve_site_challenge(
        start,
        "https://nfeweb.sefaz.go.gov.br/nfeweb/sites/nfe/consulta-completa",
        kind="turnstile",
        proxy=proxy,
    )
    if not token:
        raise GOPortalPageError("Não foi possível obter o token Turnstile da SEFAZ-GO.")
    return BeautifulSoup(
        _request(
            client,
            "GET",
            RENDER_PATH,
            params={"g-recaptcha-response": token, "chaveAcesso": access_key},
        ).content,
        "html.parser",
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
    """Consult a detailed Goiás NFC-e through QR Code or access key."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableGOError | None = None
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
                    return parser.parse_go_nfce_html(page, access_key)
                qr_page = BeautifulSoup(
                    _request(client, "GET", QR_PATH, params={"p": qr_code}).content,
                    "html.parser",
                )
                _validate_qr_page(qr_page, access_key)
                detail_page = BeautifulSoup(
                    _request(
                        client, "GET", DETAIL_PATH, params={"chNFe": access_key}
                    ).content,
                    "html.parser",
                )
                return parser.parse_go_nfce_html(detail_page, access_key)
        except RetryableGOError as exc:
            last_error = exc
            logger.warning(
                "go_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
        except ValueError as exc:
            raise GOPortalPageError(str(exc)) from exc
    raise GOConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Goiás falharam."
    ) from last_error
