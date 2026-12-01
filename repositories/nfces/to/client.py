from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import Any

import httpx
from bs4 import BeautifulSoup

from config.settings import settings

from ..captcha import solve_site_challenge
from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    RetryableTOError,
    TOConsultationExhaustedError,
    TOInvalidAccessKeyError,
    TOPortalPageError,
    TOQRCodeRequiredError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.sefaz.to.gov.br/nfce"
API_PATH = "/api/nfe"


def _request(
    client: httpx.Client,
    qr_code: str,
    access_key: str,
    proxy: ProxyConfig | None = None,
) -> bytes:
    recaptcha_token = ""
    if settings.captchaai_api_key.get_secret_value().strip():
        try:
            challenge_response = client.get("https://www.sefaz.to.gov.br/nfce/")
            challenge_response.raise_for_status()
            challenge_page = BeautifulSoup(challenge_response.content, "html.parser")
            recaptcha_token = (
                solve_site_challenge(
                    challenge_page,
                    "https://www.sefaz.to.gov.br/nfce/",
                    proxy=proxy,
                )
                or ""
            )
        except httpx.HTTPError:
            recaptcha_token = ""
    try:
        response = client.post(
            API_PATH,
            json={
                "chave": access_key,
                "recaptchaToken": recaptcha_token,
                "qrCodeParam": qr_code,
            },
        )
        response.raise_for_status()
        data = response.json()
    except (httpx.HTTPError, json.JSONDecodeError) as exc:
        raise RetryableTOError("Falha de transporte ao consultar a SEFAZ-TO.") from exc
    xml = data.get("xml") if isinstance(data, dict) else None
    if not isinstance(xml, str) or not xml.strip():
        error = data.get("error") if isinstance(data, dict) else None
        if error == "NOT_FOUND":
            raise TOPortalPageError("A NFC-e não foi encontrada na SEFAZ-TO.")
        raise TOPortalPageError("A SEFAZ-TO não retornou o XML da NFC-e.")
    return xml.encode()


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
    """Consult the detailed SEFAZ-TO XML through the QR Code only."""

    del fallback
    if not qr_code:
        raise TOQRCodeRequiredError(
            "A consulta de NFC-e no Tocantins exige o QR Code; a consulta "
            "somente pela chave utiliza reCAPTCHA e não é automatizada."
        )
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableTOError | None = None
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
                content = _request(client, qr_code, access_key, proxy)
                try:
                    return parser.parse_to_nfce_xml(content, access_key, qr_code)
                except ValueError as exc:
                    if "chave" in str(exc).lower():
                        raise TOInvalidAccessKeyError(str(exc)) from exc
                    raise TOPortalPageError(str(exc)) from exc
        except (RetryableTOError, TOInvalidAccessKeyError, TOPortalPageError) as exc:
            last_error = exc
            logger.warning(
                "to_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise TOConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Tocantins falharam."
    ) from last_error
