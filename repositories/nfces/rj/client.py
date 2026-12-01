from __future__ import annotations

import logging
import re
from collections.abc import Callable
from typing import Any
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from ..captcha import solve_site_challenge
from ..proxy import ProxyConfig
from ..result import SummaryFallbackError
from ..sp.headers import browser_headers
from ..sp.parser import ParsedNFe, parse_nfe_html
from . import parser
from .errors import (
    RetryableRJError,
    RJConsultationExhaustedError,
    RJInvalidAccessKeyError,
    RJInvoiceNotFoundError,
    RJPortalPageError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://consultadfe.fazenda.rj.gov.br"
QR_START_PATH = "consultaNFCe/QRCode"
QR_SUBMIT_PATH = "consultaNFCe/paginas/consultaQRCode.faces"
KEY_START_PATH = "consultaDFe/paginas/consultaChaveAcesso.faces"


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> BeautifulSoup:
    try:
        kwargs.pop("follow_redirects", None)
        response = client.request(method, path, follow_redirects=False, **kwargs)
        for _ in range(5):
            if response.status_code not in {301, 302, 303, 307, 308}:
                break
            location = response.headers.get("location")
            if not location:
                break
            if location.startswith("http://consultadfe.fazenda.rj.gov.br"):
                location = location.replace("http://", "https://", 1)
            redirect_method = method if response.status_code in {307, 308} else "GET"
            redirect_kwargs = kwargs if redirect_method == method else {}
            response = client.request(
                redirect_method,
                location,
                follow_redirects=False,
                **redirect_kwargs,
            )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableRJError("Falha de transporte ao consultar a SEFAZ-RJ.") from exc
    logger.debug(
        "rj_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return _page(response)


def _form_fields(page: BeautifulSoup) -> dict[str, str]:
    form = page.find("form")
    if form is None:
        raise RJPortalPageError("O portal não retornou um formulário de consulta.")
    fields = {}
    for input_node in form.find_all("input"):
        name = input_node.get("name")
        if name and input_node.get("type") == "hidden":
            fields[name] = input_node.get("value", "")
            if name.endswith("javax.faces.ViewState") or (
                "javax.faces.ViewState:" in name
            ):
                fields["javax.faces.ViewState"] = input_node.get("value", "")
    return fields


def _form_action(page: BeautifulSoup, fallback: str) -> str:
    form = page.find("form")
    action = form.get("action") if form else None
    return action or fallback


def _validate_result(page: BeautifulSoup) -> None:
    text = page.get_text(" ", strip=True)
    if "não encontrado" in text.lower() or "não existe" in text.lower():
        raise RJInvoiceNotFoundError("A NFC-e não foi encontrada na SEFAZ-RJ.")
    if "chave de acesso" in text.lower() and not page.select_one(".chave"):
        if "inválida" in text.lower() or "invalida" in text.lower():
            raise RJInvalidAccessKeyError("A chave de acesso informada é inválida.")
    if not page.select_one("#tabResult") or not page.select_one("#infos"):
        raise RJPortalPageError("O portal não retornou o HTML de uma NFC-e.")


def _validate_qr(
    client: httpx.Client,
    access_key: str,
    qr_code: str,
    proxy: ProxyConfig | None = None,
) -> ParsedNFe | None:
    """Use the QR endpoint only to confirm its key before detailed extraction."""

    start = _request(client, "GET", QR_START_PATH, params={"p": qr_code})
    payload = _form_fields(start)
    payload.update(
        {
            "formulario": "formulario",
            "recaptchaResponse": solve_site_challenge(
                start,
                urljoin(BASE_URL, _form_action(start, QR_SUBMIT_PATH)),
                proxy=proxy,
            )
            or "",
            "btSubmitQRCode": "btSubmitQRCode",
            "chNFe": "",
            "nVersao": "",
            "cDest": "",
            "tpAmb": "",
            "dhEmi": "",
            "vNF": "",
            "vICMS": "",
            "digVal": "",
            "cIdToken": "",
            "cHashQRCode": "",
            "p": qr_code,
        }
    )
    summary = _request(
        client,
        "POST",
        _form_action(start, QR_SUBMIT_PATH),
        data=payload,
        follow_redirects=True,
    )
    _validate_result(summary)
    key_node = summary.select_one(".chave")
    qr_key = re.sub(r"\D", "", key_node.get_text(" ", strip=True) if key_node else "")
    if qr_key[:44] != access_key:
        raise RJInvalidAccessKeyError(
            "A chave de acesso não corresponde ao QR Code informado."
        )
    try:
        return parser.parse_rj_nfce_html(summary)
    except AttributeError, ValueError, TypeError:
        return None


def _query_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    start = _request(client, "GET", KEY_START_PATH)
    payload = _form_fields(start)
    payload.update(
        {
            "formulario": "formulario",
            "chaveAcesso": _format_key(access_key),
            "j_idt41": "1",
            "consultarBtn": "Consultar",
        }
    )
    payload["recaptchaResponse"] = (
        solve_site_challenge(
            start,
            urljoin(BASE_URL, _form_action(start, KEY_START_PATH)),
            proxy=proxy,
        )
        or ""
    )
    return _request(
        client,
        "POST",
        _form_action(start, KEY_START_PATH),
        data=payload,
        follow_redirects=True,
    )


def _query_detailed(client: httpx.Client, summary: BeautifulSoup) -> BeautifulSoup:
    """Open the detailed NFC-e page from the normal RJ result page."""

    payload = _form_fields(summary)
    payload.update({"j_idt16.x": "105", "j_idt16.y": "17"})
    return _request(
        client,
        "POST",
        _form_action(summary, "consultaDFe/paginas/resultadoNfce.faces"),
        data=payload,
        follow_redirects=True,
    )


def _format_key(access_key: str) -> str:
    return " ".join(access_key[index : index + 4] for index in range(0, 44, 4))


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
    """Consult an NFC-e in SEFAZ-RJ using its QR Code or access key."""

    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableRJError | None = None
    qr_summary: ParsedNFe | None = None

    # QR Code is only a pre-validation. It must not consume one of the
    # attempts reserved for the detailed consultation flow.
    if qr_code:
        proxy = proxies[0] if proxies else None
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
            qr_summary = _validate_qr(client, access_key, qr_code, proxy)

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
                # The normal key flow is required to reach the detailed page.
                summary = _query_key(client, access_key, proxy)
                _validate_result(summary)
                detailed = _query_detailed(client, summary)
                if detailed.select_one("#NFe"):
                    return parse_nfe_html(detailed)
                return parser.parse_rj_nfce_html(detailed)
        except RetryableRJError as exc:
            last_error = exc
            logger.warning(
                "rj_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    if qr_summary is not None and last_error is not None:
        raise SummaryFallbackError(qr_summary, last_error) from last_error
    raise RJConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no RJ falharam."
    ) from last_error
