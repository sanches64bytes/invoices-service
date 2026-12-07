from __future__ import annotations

import logging
import random
import re
import time
from collections.abc import Callable
from hashlib import sha256
from io import BytesIO
from typing import Any

import httpx
import pytesseract
from bs4 import BeautifulSoup
from PIL import Image

from ..proxy import ProxyConfig
from . import parser
from .errors import (
    CaptchaError,
    ConsultationExhaustedError,
    InvalidAccessKeyError,
    InvoiceNotFoundError,
    PortalPageError,
    RetryableNFCeError,
    UnsupportedStateError,
)
from .headers import browser_headers

logger = logging.getLogger(__name__)
# httpx includes query strings in its INFO request logs. The QR Code payload
# is a credential-like value, so transport metadata must stay out of logs.
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.nfce.fazenda.sp.gov.br"
PUBLIC_QUERY_PATH = "NFCeConsultaPublica/Paginas/ConsultaPublica.aspx"
QR_CODE_PATH = "qrcode"
CAPTCHA_PATH = "NFCeConsultaPublica/Captcha/RandomImageHandler.ashx"
DETAILS_PATH = (
    "NFCeConsultaPublica/Paginas/ConsultaResponsiva/ConsultaResumidaRJFrame_v400.aspx"
)
REQUIRED_INPUTS = ("__VIEWSTATE", "__VIEWSTATEGENERATOR", "__EVENTVALIDATION")


def _response(response: httpx.Response, method: str, endpoint: str) -> None:
    logger.debug(
        "nfce.http method=%s endpoint=%s status=%s bytes=%s content_type=%s",
        method,
        endpoint,
        response.status_code,
        len(response.content),
        response.headers.get("content-type", ""),
    )


def _html(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _field(page: BeautifulSoup, field_id: str) -> str:
    field = page.find("input", id=field_id)
    value = field.get("value") if field else None
    if value is None:
        raise PortalPageError(f"Campo obrigatório ausente: {field_id}")
    return value


def initialize_session(client: httpx.Client) -> BeautifulSoup:
    try:
        response = client.get(PUBLIC_QUERY_PATH)
        _response(response, "GET", PUBLIC_QUERY_PATH)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableNFCeError(
            "Falha ao iniciar a sessão no portal da SEFAZ."
        ) from exc

    page = _html(response)
    missing = [
        field for field in REQUIRED_INPUTS if page.find("input", id=field) is None
    ]
    if missing:
        digest = sha256(response.content).hexdigest()[:16]
        logger.warning("nfce.portal_page_invalid missing=%s sha256=%s", missing, digest)
        raise PortalPageError(
            f"Campos ausentes na página do portal: {', '.join(missing)}"
        )
    return page


def _captcha(
    client: httpx.Client, attempts: int = 50, proxy: ProxyConfig | None = None
) -> str:
    for attempt in range(1, attempts + 1):
        try:
            response = client.get(CAPTCHA_PATH, params={"q": random.random()})
            _response(response, "GET", CAPTCHA_PATH)
            response.raise_for_status()
            image = Image.open(BytesIO(response.content))
            from ..captcha import remote_candidate

            remote = remote_candidate(image, {6}, proxy=proxy)
            value = (
                remote
                if remote and remote.isdigit()
                else (pytesseract.image_to_string(image, lang="por").strip())
            )
        except (httpx.HTTPError, OSError) as exc:
            logger.debug(
                "nfce.captcha_failed attempt=%s error=%s", attempt, type(exc).__name__
            )
            value = ""
        value = re.sub(r"\D", "", value)
        if len(value) >= 6:
            return value[:6]
        time.sleep(1)
    raise CaptchaError("Não foi possível interpretar o captcha do portal.")


def _tsm_value(page: BeautifulSoup) -> str:
    marker = "_TSM_CombinedScripts_="
    source = str(page)
    if marker not in source:
        return ""
    value = source.split(marker, 1)[1].split('"', 1)[0].split("&amp;", 1)[0]
    return httpx.URL(f"http://local/?{marker}{value}").params["_TSM_CombinedScripts_"]


def query_payload(page: BeautifulSoup, access_key: str, captcha: str) -> dict[str, str]:
    return {
        "ctl26_HiddenField": _tsm_value(page),
        "__EVENTTARGET": "",
        "__EVENTARGUMENT": "",
        "__LASTFOCUS": "",
        "__VIEWSTATE": _field(page, "__VIEWSTATE"),
        "__VIEWSTATEGENERATOR": _field(page, "__VIEWSTATEGENERATOR"),
        "__EVENTVALIDATION": _field(page, "__EVENTVALIDATION"),
        "ctl00$hdfNegacaoAtual": "",
        "ctl00$hdfConfirmacaoAtual": "",
        "ctl00$hdfProsseguimentoAtual": "",
        "ctl00$hdfMsgConfirmacao": "",
        "ctl00$hdfMsgConfirmacaoSair": "",
        "ctl00$hdfMsgConfirmacaoRecusa": "",
        "ctl00$txtMotivoRecusa": "",
        "ctl00$txtMotivoRecusaTemp": "",
        "ctl00$Conteudo$txtChaveAcesso": access_key,
        "ctl00$Conteudo$ctlCaptcha$txCodigo": captcha,
        "ctl00$Conteudo$btnConsultaResumida": "Consultar",
    }


def _portal_error(page: BeautifulSoup) -> None:
    text = page.get_text(" ", strip=True)
    if "Captcha informado incorretamente" in text:
        raise CaptchaError("O captcha informado foi rejeitado pelo portal.")
    if "Chave de Acesso inválida" in text:
        raise InvalidAccessKeyError("A chave de acesso informada é inválida.")
    if "UF diferente de 35" in text:
        raise UnsupportedStateError("A chave não pertence ao estado de São Paulo.")
    if "Documento Fiscal (NFC-e) Inexistente" in text:
        raise InvoiceNotFoundError("A NFC-e não existe na base da SEFAZ.")
    if not page.find("input", id="btnVisualizarAbas"):
        raise PortalPageError("O portal não retornou a consulta resumida da NFC-e.")


def query(
    client: httpx.Client,
    *,
    payload: dict[str, Any] | None = None,
    qr_code: str | None = None,
) -> BeautifulSoup:
    try:
        if qr_code:
            response = client.get(QR_CODE_PATH, params={"p": qr_code})
            method, endpoint = "GET", QR_CODE_PATH
        else:
            if payload is None:
                raise ValueError("payload ou qr_code deve ser informado")
            response = client.post(PUBLIC_QUERY_PATH, data=payload)
            method, endpoint = "POST", PUBLIC_QUERY_PATH
        _response(response, method, endpoint)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableNFCeError("Falha ao consultar o portal da SEFAZ.") from exc
    page = _html(response)
    _portal_error(page)
    return page


def details_payload(summary: BeautifulSoup) -> dict[str, str]:
    payload = {"__EVENTTARGET": "btnVisualizarAbas", "__EVENTARGUMENT": ""}
    for field in REQUIRED_INPUTS:
        node = summary.find("input", id=field)
        if node and node.get("value") is not None:
            payload[field] = node["value"]
    return payload


def details(client: httpx.Client, payload: dict[str, Any]) -> BeautifulSoup:
    try:
        response = client.post(DETAILS_PATH, data=payload)
        _response(response, "POST", DETAILS_PATH)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableNFCeError("Falha ao abrir os detalhes da NFC-e.") from exc
    page = _html(response)
    if not page.find("input", id="Conteudo_btnVisualizarDanfe"):
        raise PortalPageError("O portal não retornou os detalhes da NFC-e.")
    return page


def _run(
    client: httpx.Client,
    access_key: str,
    qr_code: str | None,
    fallback: bool,
    proxy: ProxyConfig | None = None,
) -> parser.ParsedNFe:
    if qr_code:
        # A QR Code has priority over the key/captcha flow. If it fails, the
        # caller receives the QR error and no fallback by access key is used.
        initialize_session(client)
        summary = query(client, qr_code=qr_code)
    else:
        page = initialize_session(client)
        summary = query(
            client,
            payload=query_payload(page, access_key, _captcha(client, proxy=proxy)),
        )
    return parser.parse_nfe_html(details(client, details_payload(summary)))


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
    """Consult an NFC-e on SEFAZ-SP, renewing the HTTP session on transient failures."""

    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableNFCeError | None = None
    for attempt in range(1, attempts + 1):
        if on_attempt is not None:
            on_attempt(attempt)
        try:
            proxy = proxies[(attempt - 1) % len(proxies)] if proxies else None
            client_options = {
                "base_url": BASE_URL,
                "headers": browser_headers(),
                "follow_redirects": True,
                "http2": True,
                "trust_env": False,
                "timeout": timeout,
            }
            if proxy is not None:
                client_options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(
                **client_options,
            ) as client:
                return _run(client, access_key, qr_code, fallback, proxy)
        except RetryableNFCeError as exc:
            last_error = exc
            logger.warning(
                "nfce.attempt_failed attempt=%s/%s code=%s", attempt, attempts, exc.code
            )
    raise ConsultationExhaustedError(
        "Todas as tentativas de consulta falharam."
    ) from last_error
