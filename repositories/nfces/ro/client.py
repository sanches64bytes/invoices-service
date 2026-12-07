from __future__ import annotations

import base64
import logging
import re
from collections.abc import Callable
from io import BytesIO
from typing import Any

import httpx
import pytesseract
from bs4 import BeautifulSoup
from PIL import Image, ImageOps

from ..captcha import remote_candidate
from ..proxy import ProxyConfig
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    RetryableROError,
    ROCaptchaError,
    ROConsultationExhaustedError,
    ROInvalidAccessKeyError,
    RONFCeError,
    ROPortalPageError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.nfce.sefin.ro.gov.br"
CONSULTATION_PATH = "/consultanfce/consulta.jsp"
DETAIL_PATH = "/consultanfce/consulta2.jsp"
CAPTCHA_ROTATIONS = 5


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


def _is_captcha_page(page: BeautifulSoup) -> bool:
    return bool(page.select_one("form#form_nfce input[name='sefin_response']"))


def _captcha_candidates(
    page: BeautifulSoup, proxy: ProxyConfig | None = None
) -> list[str]:
    image = page.select_one("form#form_nfce img[src^='data:image']")
    if image is None:
        raise ROPortalPageError("A imagem de CAPTCHA da SEFIN-RO não foi encontrada.")
    source = image.get("src", "")
    if "," not in source:
        raise ROPortalPageError("A imagem de CAPTCHA da SEFIN-RO está inválida.")
    try:
        original = Image.open(
            BytesIO(base64.b64decode(source.split(",", 1)[1]))
        ).convert("L")
    except (ValueError, OSError) as exc:
        raise ROCaptchaError(
            "Não foi possível carregar o CAPTCHA da SEFIN-RO."
        ) from exc

    remote = remote_candidate(original, set(range(4, 9)), proxy=proxy)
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
    config = (
        "--psm {psm} -c tessedit_char_whitelist="
        "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    )
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
            data = pytesseract.image_to_data(
                variant,
                lang="eng",
                config=config.format(psm=psm),
                output_type=pytesseract.Output.DICT,
            )
            parts: list[str] = []
            confidence: list[float] = []
            for value, raw_confidence in zip(data["text"], data["conf"], strict=False):
                normalized = re.sub(r"[^A-Za-z0-9]", "", value)
                if normalized:
                    parts.append(normalized)
                    try:
                        confidence.append(float(raw_confidence))
                    except ValueError:
                        confidence.append(0.0)
            candidate = "".join(parts)
            if 4 <= len(candidate) <= 8:
                score = sum(confidence) / len(confidence) if confidence else 0.0
                candidates[candidate] = max(score, candidates.get(candidate, 0.0))
    if not candidates:
        raise ROCaptchaError("Não foi possível interpretar o CAPTCHA da SEFIN-RO.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _request_post(client: httpx.Client, *, data: dict[str, str]) -> BeautifulSoup:
    try:
        response = client.post(
            "/consultanfce/dados_nfce.jsp",
            data=data,
            headers={
                "Origin": BASE_URL,
                "Referer": f"{BASE_URL}{CONSULTATION_PATH}",
            },
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableROError("Falha ao enviar o CAPTCHA para a SEFIN-RO.") from exc
    return BeautifulSoup(response.content, "html.parser")


def _request_detail(client: httpx.Client) -> BeautifulSoup:
    try:
        response = client.get(
            DETAIL_PATH,
            params={"tipo": "detalhada"},
            follow_redirects=True,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableROError("Falha ao carregar os detalhes da SEFIN-RO.") from exc
    return BeautifulSoup(response.content, "html.parser")


def _query_detailed(
    client: httpx.Client,
    access_key: str,
    qr_code: str | None,
    proxy: ProxyConfig | None = None,
) -> BeautifulSoup:
    initial = _request(client, access_key=access_key, qr_code=qr_code)
    if not _is_captcha_page(initial):
        _validate_page(initial, access_key)
        return initial

    for rotation in range(1, CAPTCHA_ROTATIONS + 1):
        if rotation > 1:
            initial = _request(client, access_key=access_key, qr_code=qr_code)
        candidates = _captcha_candidates(initial, proxy)
        token_node = initial.select_one("input[name='csrf_token']")
        if token_node is None:
            raise ROPortalPageError("O token CSRF da SEFIN-RO não foi encontrado.")
        token = token_node.get("value", "")
        for candidate in candidates[:3]:
            result = _request_post(
                client,
                data={"sefin_response": candidate, "csrf_token": token},
            )
            if result.select_one("#tabResult"):
                detailed = _request_detail(client)
                _validate_page(detailed, access_key)
                return detailed
            if not _is_captcha_page(result):
                _validate_page(result, access_key)
        logger.warning(
            "ro_nfce.captcha_rotation rotation=%s/%s candidates=%s",
            rotation,
            CAPTCHA_ROTATIONS,
            len(candidates),
        )
    raise ROCaptchaError(
        "Todas as alternativas de CAPTCHA da SEFIN-RO foram rejeitadas."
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
) -> parser.ParsedNFe:
    """Consult a detailed NFC-e through the SEFIN-RO public HTML portal."""

    del fallback
    attempts = max(1, min(max_attempts, 5))
    last_error: RONFCeError | None = None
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
                page = _query_detailed(client, access_key, qr_code, proxy)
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
        except (ROInvalidAccessKeyError, ROPortalPageError, ROCaptchaError) as exc:
            last_error = exc
            logger.warning(
                "ro_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
        except ValueError as exc:
            raise ROPortalPageError(str(exc)) from exc
    raise ROConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e em Rondônia falharam."
    ) from last_error
