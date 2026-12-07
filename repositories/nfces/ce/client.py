from __future__ import annotations

import json
import logging
import re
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
    CECaptchaError,
    CEConsultationExhaustedError,
    CEInvoiceNotFoundError,
    CEPortalPageError,
    CEQRCodeError,
    RetryableCEError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "http://nfce.sefaz.ce.gov.br"
CONSULTATION_PATH = "/pages/consultaNota.jsf"
QR_PAGE_PATH = "/pages/ShowNFCe.html"
QR_API_PATH = "/nfce/api/notasFiscal/qrcodev2/"
DEFAULT_MAX_ATTEMPTS = 3


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableCEError("Falha de transporte ao consultar a SEFAZ-CE.") from exc
    logger.debug(
        "ce_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return response


def _form(page: BeautifulSoup) -> tuple[str, dict[str, str]]:
    form = page.find("form", id="acompanhamentoForm")
    if form is None:
        raise CEPortalPageError("O formulário da SEFAZ-CE não foi encontrado.")
    action = form.get("action") or CONSULTATION_PATH
    form_url = urljoin(BASE_URL, CONSULTATION_PATH)
    fields = {
        node["name"]: node.get("value", "")
        for node in form.find_all("input")
        if node.get("name") and node.get("type") == "hidden"
    }
    return urljoin(form_url, action), fields


def _captcha_candidates(
    client: httpx.Client, page: BeautifulSoup, proxy: ProxyConfig | None = None
) -> list[str]:
    image = page.find("img", id="captcha_CaptchaImage")
    image_path = image.get("src") if image else None
    if not image_path:
        raise CEPortalPageError("A imagem de captcha da SEFAZ-CE não foi encontrada.")
    response = _request(client, "GET", urljoin(BASE_URL, image_path))
    try:
        original = Image.open(BytesIO(response.content)).convert("L")
    except OSError as exc:
        raise CECaptchaError(
            "Não foi possível carregar o captcha da SEFAZ-CE."
        ) from exc

    remote = remote_candidate(original, {4}, proxy=proxy)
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
            config = (
                f"--psm {psm} -c tessedit_char_whitelist="
                "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
            )
            for language in ("eng", "por"):
                data = pytesseract.image_to_data(
                    variant,
                    lang=language,
                    config=config,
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
                if len(value) == 4:
                    score = sum(scores) / len(scores) if scores else 0.0
                    candidates[value] = max(score, candidates.get(value, 0.0))

                text = pytesseract.image_to_string(
                    variant, lang=language, config=config
                )
                for match in re.findall(r"[A-Za-z0-9]{4}", text):
                    candidates.setdefault(match.lower(), 0.0)
    if not candidates:
        raise CECaptchaError("Não foi possível interpretar o captcha da SEFAZ-CE.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _query_qr(client: httpx.Client, access_key: str, qr_code: str) -> ParsedNFe:
    fields = qr_code.split("|")
    if len(fields) < 8:
        raise CEQRCodeError("O QR Code da NFC-e do Ceará está incompleto.")
    payload = {
        "chave_acesso": fields[0],
        "versao_qrcode": fields[1],
        "tipo_ambiente": fields[2],
        "dia_data_emissao": fields[3],
        "valor_total_nfce": fields[4],
        "digVal": fields[5],
        "identificador_csc": fields[6],
        "codigo_hash": fields[7],
    }
    _request(client, "GET", QR_PAGE_PATH, params={"p": qr_code})
    response = _request(client, "POST", QR_API_PATH, json=payload)
    try:
        data = response.json()
    except json.JSONDecodeError as exc:
        raise CEQRCodeError("A SEFAZ-CE retornou um QR Code inválido.") from exc
    xml = data.get("xml") if isinstance(data, dict) else None
    if not isinstance(xml, str) or access_key not in re.sub(r"\D", "", xml):
        raise CEQRCodeError("A chave não foi validada pelo QR Code da SEFAZ-CE.")
    return parser.parse_ce_qr_summary(BeautifulSoup(xml, "html.parser"), access_key)


def _query_detailed(
    client: httpx.Client,
    access_key: str,
    captcha_index: int = 0,
    proxy: ProxyConfig | None = None,
) -> BeautifulSoup:
    initial_response = _request(client, "GET", CONSULTATION_PATH)
    initial = _page(initial_response)
    action, fields = _form(initial)
    fields.update(
        {
            "acompanhamentoForm:chaveAcesso": access_key,
            "acompanhamentoForm:j_idt54": "Consulta Completa",
        }
    )
    candidates = _captcha_candidates(client, initial, proxy)
    captcha = candidates[captcha_index % len(candidates)]
    fields["acompanhamentoForm:codigoAcesso"] = captcha
    result = _page(_request(client, "POST", action, data=fields))
    text = result.get_text(" ", strip=True).lower()
    if "código inválido" in text or "codigo invalido" in text:
        raise CECaptchaError("O captcha informado foi rejeitado pela SEFAZ-CE.")
    if result.select_one("#acompanhamentoForm\\:codigoAcesso"):
        raise CECaptchaError("O captcha informado foi rejeitado pela SEFAZ-CE.")
    if "não encontrada" in text or "nao encontrada" in text:
        raise CEInvoiceNotFoundError("A NFC-e não foi encontrada na SEFAZ-CE.")
    if not result.select_one("#xmlContent"):
        raise CEPortalPageError("A SEFAZ-CE não retornou a consulta completa.")
    return result


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> ParsedNFe:
    """Consult a detailed NFC-e through the SEFAZ-CE JSF portal."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RetryableCEError | None = None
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
                summary = None
                if qr_code:
                    summary = _query_qr(client, access_key, qr_code)
                try:
                    detailed = _query_detailed(client, access_key, attempt - 1, proxy)
                except RetryableCEError as exc:
                    if summary is not None:
                        raise SummaryFallbackError(summary, exc) from exc
                    raise
                return parser.parse_ce_nfce_html(detailed)
        except RetryableCEError as exc:
            last_error = exc
            logger.warning(
                "ce_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise CEConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Ceará falharam."
    ) from last_error
