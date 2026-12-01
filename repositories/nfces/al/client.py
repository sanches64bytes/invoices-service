from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    ALConsultationExhaustedError,
    ALInvalidAccessKeyError,
    ALInvoiceNotFoundError,
    ALPortalPageError,
    RetryableALError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://nfce.sefaz.al.gov.br"
CONSULTATION_PATH = "/consultaNFCe.htm"
QR_CODE_PATH = "/QRCode/consultarNFCe.jsp"


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> BeautifulSoup:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableALError("Falha de transporte ao consultar a SEFAZ-AL.") from exc
    logger.debug(
        "al_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return _page(response)


def _extract_access_key(page: BeautifulSoup) -> str | None:
    key_node = page.select_one(".chave")
    if key_node:
        key = re.sub(r"\D", "", key_node.get_text(" ", strip=True))
        if len(key) == 44:
            return key
    text = page.get_text(" ", strip=True)
    match = re.search(r"\b\d{44}\b", re.sub(r"\D", " ", text))
    return match.group(0) if match else None


def _validate_result(page: BeautifulSoup, access_key: str) -> None:
    key = _extract_access_key(page)
    text = page.get_text(" ", strip=True).lower()
    if key is None:
        if "não encontrada" in text or "nao encontrada" in text:
            raise ALInvoiceNotFoundError("A NFC-e não foi encontrada na SEFAZ-AL.")
        raise ALPortalPageError("O portal não retornou uma NFC-e válida.")
    if key != access_key:
        raise ALInvalidAccessKeyError(
            "A chave de acesso retornada não corresponde à consulta."
        )
    if not any(
        page.select_one(selector)
        for selector in ("#tabResult", "#infos", "#totalNota", ".txtCenter")
    ):
        raise ALPortalPageError("A consulta AL não retornou dados da NFC-e.")


def _format_access_key(access_key: str) -> str:
    return " ".join(access_key[index : index + 4] for index in range(0, 44, 4))


def _query_key(client: httpx.Client, access_key: str) -> BeautifulSoup:
    initial = _request(client, "GET", CONSULTATION_PATH)
    form = initial.find("form")
    action = form.get("action") if form else None
    action_url = urljoin(f"{BASE_URL}{CONSULTATION_PATH}", action or CONSULTATION_PATH)
    return _request(
        client,
        "POST",
        action_url,
        data={"tipoAmbiente": "1", "chaveAcesso": _format_access_key(access_key)},
    )


def _query_qr(client: httpx.Client, qr_code: str) -> BeautifulSoup:
    # Establish the same session used by the public portal before opening the
    # QR endpoint. The browser capture shows both requests sharing JSESSIONID.
    _request(client, "GET", CONSULTATION_PATH)
    return _request(client, "GET", QR_CODE_PATH, params={"p": qr_code})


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
    """Consult a detailed NFC-e directly on the SEFAZ-AL HTML portal."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableALError | None = None

    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            options: dict[str, Any] = {
                "base_url": BASE_URL,
                "headers": browser_headers(),
                "follow_redirects": True,
                "http2": True,
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                if qr_code:
                    try:
                        page = _query_qr(client, qr_code)
                        _validate_result(page, access_key)
                    except ALPortalPageError:
                        logger.warning(
                            "al_nfce.qr_unavailable falling_back_to_access_key"
                        )
                        page = _query_key(client, access_key)
                else:
                    page = _query_key(client, access_key)
                _validate_result(page, access_key)
                return parser.parse_al_nfce_html(
                    page, access_key=access_key, qr_code=qr_code
                )
        except RetryableALError as exc:
            last_error = exc
            logger.warning(
                "al_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )

    raise ALConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Alagoas falharam."
    ) from last_error
