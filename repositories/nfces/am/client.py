from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from io import BytesIO
from typing import Any

import httpx
import pytesseract
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

from ..captcha import remote_candidate
from ..proxy import ProxyConfig
from ..result import SummaryFallbackError
from ..sp.headers import browser_headers
from ..sp.parser import ParsedNFe
from . import parser
from .errors import (
    AMCaptchaError,
    AMConsultationExhaustedError,
    AMInvalidAccessKeyError,
    AMInvoiceNotFoundError,
    AMPortalPageError,
    RetryableAMError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.sefaz.am.gov.br"
QR_BASE_URL = "https://sistemas.sefaz.am.gov.br"
CONSULTATION_FORM_PATH = "/nfce/formConsulta.do"
CONSULTATION_PATH = "/nfce/consultarNFCe.do"
OPEN_TABS_PATH = "/nfce/consultarNFCe.do?acao=abrirAbas"
DETAILS_PATH = "/nfce/jsp/consultanfce/resultadoConsultaNFCeAbas.jsp"


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, url: str, **kwargs: Any
) -> BeautifulSoup:
    try:
        response = client.request(method, url, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableAMError("Falha de transporte ao consultar a SEFAZ-AM.") from exc
    logger.debug(
        "am_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        url,
        response.status_code,
        len(response.content),
    )
    return _page(response)


def _form_fields(page: BeautifulSoup) -> tuple[str, dict[str, str]]:
    form = page.find("form")
    if form is None:
        raise AMPortalPageError("O portal não retornou o formulário de consulta.")
    action = form.get("action") or CONSULTATION_PATH
    fields = {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") == "hidden"
    }
    return action, fields


def _extract_access_key(page: BeautifulSoup) -> str | None:
    text = page.get_text(" ", strip=True)
    match = re.search(r"(?:Chave de acesso:|Chave de Acesso:)\s*([\d\s]{44,})", text)
    if match:
        digits = re.sub(r"\D", "", match.group(1))
        if len(digits) >= 44:
            return digits[:44]
    match = re.search(r"\b\d{44}\b", re.sub(r"\D", " ", text))
    return match.group(0) if match else None


def _validate_qr(
    client: httpx.Client, access_key: str, qr_code: str
) -> ParsedNFe | None:
    page = _request(
        client,
        "GET",
        f"{QR_BASE_URL}/nfceweb/consultarNFCe.jsp",
        params={"p": qr_code},
    )
    qr_key = _extract_access_key(page)
    if qr_key is None:
        raise AMPortalPageError("O QR Code não retornou uma NFC-e válida.")
    if qr_key != access_key:
        raise AMInvalidAccessKeyError(
            "A chave de acesso não corresponde ao QR Code informado."
        )
    try:
        parsed = parser.parse_am_nfce_html(page)
        return parsed if parsed.identification.access_key == access_key else None
    except AttributeError, ValueError, TypeError:
        return None


def _captcha_candidates(
    client: httpx.Client,
    page: BeautifulSoup,
    attempts: int = 5,
    proxy: ProxyConfig | None = None,
) -> list[str]:
    image = page.find("img", id="imgAntiRobo")
    image_path = image.get("src") if image else None
    if not image_path:
        raise AMPortalPageError("A imagem de captcha não foi encontrada.")
    candidates: list[str] = []
    for attempt in range(1, attempts + 1):
        try:
            image_url = (
                image_path
                if image_path.startswith("http")
                else f"{BASE_URL}/{image_path.lstrip('/')}"
            )
            response = client.get(image_url)
            response.raise_for_status()
            image_data = Image.open(BytesIO(response.content)).convert("L")
            remote = remote_candidate(image_data, {4}, proxy=proxy)
            if remote:
                return [remote]
            enlarged = image_data.resize(
                (image_data.width * 4, image_data.height * 4),
                Image.Resampling.LANCZOS,
            )
            variants = (
                image_data,
                enlarged,
                ImageOps.autocontrast(enlarged),
                enlarged.point(lambda pixel: 255 if pixel > 160 else 0),
            )
            for variant in variants:
                for psm in (7, 8, 10, 13):
                    value = pytesseract.image_to_string(
                        variant,
                        lang="por",
                        config=(
                            f"--psm {psm} "
                            "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                            "abcdefghijklmnopqrstuvwxyz0123456789"
                        ),
                    )
                    value = re.sub(r"[^A-Za-z0-9]", "", value).lower()
                    if len(value) == 4 and value not in candidates:
                        candidates.append(value)
        except (httpx.HTTPError, OSError) as exc:
            logger.debug(
                "am_nfce.captcha_failed attempt=%s error=%s",
                attempt,
                type(exc).__name__,
            )
        time.sleep(1)
    if not candidates:
        raise AMCaptchaError("Não foi possível interpretar o captcha da SEFAZ-AM.")
    return candidates


def _query_detailed(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    start = _request(client, "GET", f"{BASE_URL}{CONSULTATION_FORM_PATH}")
    action, payload = _form_fields(start)
    payload.update({"fase": "1", "txtChaveAcessoNFe": access_key})
    action_url = (
        action if action.startswith("http") else f"{BASE_URL}/nfce/{action.lstrip('/')}"
    )
    for captcha in _captcha_candidates(client, start, proxy=proxy):
        request_payload = {**payload, "txtCodigoImpresso": captcha}
        summary = _request(client, "POST", action_url, data=request_payload)
        if summary.select_one("iframe"):
            break
        text = summary.get_text(" ", strip=True).lower()
        if "código não confere" in text or "codigo nao confere" in text:
            continue
        if "inexistente" in text or "não encontrada" in text:
            raise AMInvoiceNotFoundError("A NFC-e não foi encontrada na SEFAZ-AM.")
        raise AMPortalPageError("A consulta AM não retornou a página resumida.")
    else:
        raise AMCaptchaError("O captcha informado foi rejeitado pela SEFAZ-AM.")
    _request(client, "GET", f"{BASE_URL}{OPEN_TABS_PATH}")
    return _request(client, "GET", f"{BASE_URL}{DETAILS_PATH}")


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
    """Validate an optional QR Code and extract the detailed NFC-e by key."""

    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableAMError | None = None
    qr_summary: ParsedNFe | None = None

    # QR Code is only a pre-validation. It must not consume one of the
    # attempts reserved for the detailed consultation/captcha flow.
    if qr_code:
        proxy = proxies[0] if proxies else None
        options: dict[str, Any] = {
            "headers": browser_headers(),
            "http2": True,
            "trust_env": False,
            "timeout": timeout,
        }
        if proxy:
            options["proxy"] = proxy.httpx_proxy()
        with httpx.Client(**options) as client:
            qr_summary = _validate_qr(client, access_key, qr_code)

    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            options: dict[str, Any] = {
                "headers": browser_headers(),
                "http2": True,
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                detailed = _query_detailed(client, access_key, proxy)
                return parser.parse_am_nfce_html(detailed)
        except RetryableAMError as exc:
            last_error = exc
            logger.warning(
                "am_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
        except Exception as exc:
            if qr_summary is not None:
                raise SummaryFallbackError(qr_summary, exc) from exc
            raise
    if qr_summary is not None and last_error is not None:
        raise SummaryFallbackError(qr_summary, last_error) from last_error
    raise AMConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Amazonas falharam."
    ) from last_error
