from __future__ import annotations

import logging
import re
import time
from collections.abc import Callable
from io import BytesIO
from typing import Any
from urllib.parse import urljoin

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
    BACaptchaError,
    BAConsultationExhaustedError,
    BAInvalidAccessKeyError,
    BAInvoiceNotFoundError,
    BAPortalPageError,
    RetryableBAError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "http://nfe.sefaz.ba.gov.br"
CONSULTATION_PATH = "/servicos/nfce/Modulos/Geral/NFCEC_consulta_chave_acesso.aspx"
DANFE_PATH = "/servicos/nfce/Modulos/Geral/NFCEC_consulta_danfe.aspx"
TABS_PATH = "/servicos/nfce/Modulos/Geral/NFCEC_consulta_abas.aspx"
QR_PATH = "/servicos/nfce/qrcode.aspx"
ANTI_ROBO_PATH = "/servicos/nfce/Modulos/AntiRobo/NFCEC_anti_robo.aspx"
DEFAULT_MAX_ATTEMPTS = 10
DEFAULT_TIMEOUT = 90.0
RETRY_BACKOFF_SECONDS = 1.0
CAPTCHA_LENGTHS = frozenset({4, 5})


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableBAError("Falha de transporte ao consultar a SEFAZ-BA.") from exc
    logger.debug(
        "ba_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return response


def _form(page: BeautifulSoup, fallback: str) -> tuple[str, dict[str, str]]:
    form = page.find("form")
    if form is None:
        raise BAPortalPageError("O portal não retornou o formulário da NFC-e.")
    fields = {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") == "hidden"
    }
    form_url = urljoin(BASE_URL, fallback)
    return urljoin(form_url, form.get("action") or fallback), fields


def _format_key(access_key: str) -> str:
    cnpj = access_key[6:20]
    cnpj = f"{cnpj[:2]}.{cnpj[2:5]}.{cnpj[5:8]}/{cnpj[8:12]}-{cnpj[12:]}"
    number = access_key[25:34]
    number = f"{number[:3]}.{number[3:6]}.{number[6:]}"
    code = access_key[34:44]
    code = f"{code[:3]}.{code[3:6]}.{code[6:9]}-{code[9]}"
    return (
        f"{access_key[:2]}-{access_key[2:6]}-{cnpj}-{access_key[20:22]}-"
        f"{access_key[22:25]}-{number}-{code}"
    )


def _captcha_url(image_path: str) -> str:
    """Resolve the CAPTCHA path relative to the consultation form."""

    return urljoin(f"{BASE_URL}{CONSULTATION_PATH}", image_path)


def _captcha_candidates(
    client: httpx.Client, page: BeautifulSoup, proxy: ProxyConfig | None = None
) -> list[str]:
    image = page.find("img", id="img_captcha")
    image_path = image.get("src") if image else None
    if not image_path:
        raise BAPortalPageError("A imagem anti-robô da SEFAZ-BA não foi encontrada.")
    response = _request(client, "GET", _captcha_url(image_path))
    try:
        original = Image.open(BytesIO(response.content)).convert("L")
    except OSError as exc:
        raise BACaptchaError(
            "Não foi possível carregar o captcha da SEFAZ-BA."
        ) from exc

    remote = remote_candidate(original, {4, 5}, proxy=proxy)
    if remote:
        return [remote]
    enlarged = original.resize(
        (original.width * 4, original.height * 4), Image.Resampling.LANCZOS
    )
    contrasted = ImageOps.autocontrast(enlarged)
    variants = (
        original,
        enlarged,
        contrasted,
        ImageOps.invert(contrasted),
        contrasted.point(lambda pixel: 255 if pixel > 120 else 0),
        contrasted.point(lambda pixel: 255 if pixel > 170 else 0),
    )
    candidates: dict[str, float] = {}
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
            data = pytesseract.image_to_data(
                variant,
                lang="eng",
                config=(
                    f"--psm {psm} -c tessedit_char_whitelist="
                    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
                ),
                output_type=pytesseract.Output.DICT,
            )
            parts: list[str] = []
            scores: list[float] = []
            for text, confidence in zip(data["text"], data["conf"], strict=False):
                value = re.sub(r"[^A-Za-z0-9]", "", text)
                if value:
                    parts.append(value)
                    try:
                        scores.append(float(confidence))
                    except ValueError:
                        scores.append(0.0)
            value = "".join(parts).lower()
            if len(value) in CAPTCHA_LENGTHS:
                score = sum(scores) / len(scores) if scores else 0.0
                candidates[value] = max(score, candidates.get(value, 0.0))
    if not candidates:
        raise BACaptchaError("Não foi possível interpretar o captcha da SEFAZ-BA.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _validate_page(page: BeautifulSoup) -> None:
    text = page.get_text(" ", strip=True).lower()
    if "não encontrada" in text or "nao encontrada" in text:
        raise BAInvoiceNotFoundError("A NFC-e não foi encontrada na SEFAZ-BA.")
    if (
        ("código" in text and "anti-roubo" in text)
        or "código incorreto" in text
        or "codigo incorreto" in text
    ):
        raise BACaptchaError("O captcha informado foi rejeitado pela SEFAZ-BA.")
    if not page.select_one("#btn_visualizar_abas"):
        raise BAPortalPageError("A SEFAZ-BA não retornou o DANFE da NFC-e.")


def _query_by_qr(client: httpx.Client, access_key: str, qr_code: str) -> BeautifulSoup:
    response = _request(client, "GET", QR_PATH, params={"p": qr_code})
    page = _page(response)
    _validate_page(page)
    key_node = page.select_one("#lbl_chave_acesso")
    returned_key = re.sub(r"\D", "", key_node.get_text() if key_node else "")
    if returned_key and returned_key != access_key:
        raise BAInvalidAccessKeyError(
            "A chave de acesso não corresponde ao QR Code informado."
        )
    return page


def _query_by_key(
    client: httpx.Client, access_key: str, proxy: ProxyConfig | None = None
) -> BeautifulSoup:
    start_response = _request(client, "GET", CONSULTATION_PATH)
    start = _page(start_response)
    action, payload = _form(start, CONSULTATION_PATH)
    payload.update(
        {
            "txt_chave_acesso": _format_key(access_key),
            "txt_cod_antirobo": _captcha_candidates(client, start, proxy)[0],
            "btn_consulta_completa": "Consultar",
        }
    )
    result = _page(_request(client, "POST", action, data=payload))
    _validate_page(result)
    return result


def _open_tabs(client: httpx.Client, danfe: BeautifulSoup) -> list[BeautifulSoup]:
    action, payload = _form(danfe, DANFE_PATH)
    payload["btn_visualizar_abas"] = "Visualizar em Abas"
    tabs = _page(_request(client, "POST", action, data=payload))
    pages = [tabs]
    tab_names = (
        "btn_aba_emitente",
        "btn_aba_destinatario",
        "btn_aba_produtos",
        "btn_aba_totais",
        "btn_aba_transporte",
        "btn_aba_cobranca",
        "btn_aba_infadicionais",
    )
    for tab_name in tab_names:
        action, payload = _form(tabs, TABS_PATH)
        payload.update(
            {
                f"{tab_name}.x": "1",
                f"{tab_name}.y": "1",
                "hid_uf_dest": "",
            }
        )
        tabs = _page(_request(client, "POST", action, data=payload))
        pages.append(tabs)
    return pages


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout: float = DEFAULT_TIMEOUT,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> ParsedNFe:
    """Consult a detailed NFC-e through the SEFAZ-BA WebForms portal."""

    del fallback
    attempts = max(1, min(max_attempts, DEFAULT_MAX_ATTEMPTS))
    last_error: RetryableBAError | None = None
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
                danfe = (
                    _query_by_qr(client, access_key, qr_code)
                    if qr_code
                    else _query_by_key(client, access_key, proxy)
                )
                try:
                    pages = _open_tabs(client, danfe)
                except RetryableBAError as exc:
                    if qr_code:
                        raise SummaryFallbackError(
                            parser.parse_nfe_html(danfe), exc
                        ) from exc
                    raise
                return parser.merge_pages(pages)
        except RetryableBAError as exc:
            last_error = exc
            logger.warning(
                "ba_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
            if attempt < attempts:
                time.sleep(RETRY_BACKOFF_SECONDS * (2 ** (attempt - 1)))
    raise BAConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e na Bahia falharam."
    ) from last_error
