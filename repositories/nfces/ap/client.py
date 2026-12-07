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
from ..sp.headers import browser_headers
from . import parser
from .errors import (
    APCaptchaError,
    APConsultationExhaustedError,
    RetryableAPError,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)

BASE_URL = "https://www.sefaz.ap.gov.br"
CONSULTATION_PATH = "/sate/fis/FISf_ConsultarNFCE.do"
SUBMIT_PATH = "/sate/fis/FISf_ExibirNFCE.do"
CAPTCHA_PATH = "/sate/servicos/JCaptcha"
# The SEFAZ-AP endpoint currently presents an incomplete/untrusted certificate
# chain to httpx, although it is accepted by the browser used for the capture.
# Keep this exception local to AP instead of weakening TLS for other states.
VERIFY_TLS = False
DEFAULT_MAX_ATTEMPTS = 8
MAX_ATTEMPTS = 10
CAPTCHA_ROTATIONS = 4


def _page(response: httpx.Response) -> BeautifulSoup:
    return BeautifulSoup(response.content, "html.parser")


def _request(
    client: httpx.Client, method: str, path: str, **kwargs: Any
) -> httpx.Response:
    try:
        response = client.request(method, path, follow_redirects=True, **kwargs)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise RetryableAPError("Falha de transporte ao consultar a SEFAZ-AP.") from exc
    logger.debug(
        "ap_nfce.http method=%s endpoint=%s status=%s bytes=%s",
        method,
        path,
        response.status_code,
        len(response.content),
    )
    return response


def _captcha_candidates(
    client: httpx.Client, proxy: ProxyConfig | None = None
) -> list[str]:
    try:
        response = _request(client, "GET", CAPTCHA_PATH)
        original = Image.open(BytesIO(response.content)).convert("L")
    except (httpx.HTTPError, OSError) as exc:
        raise APCaptchaError(
            "Não foi possível carregar o captcha da SEFAZ-AP."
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
    ocr_config = (
        "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ"
        "abcdefghijklmnopqrstuvwxyz0123456789"
    )
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
            data = pytesseract.image_to_data(
                variant,
                lang="eng",
                config=f"--psm {psm} {ocr_config}",
                output_type=pytesseract.Output.DICT,
            )
            parts: list[str] = []
            confidence: list[float] = []
            for text, raw_confidence in zip(data["text"], data["conf"], strict=False):
                normalized = re.sub(r"[^A-Za-z0-9]", "", text)
                if normalized:
                    parts.append(normalized)
                    try:
                        confidence.append(float(raw_confidence))
                    except ValueError:
                        confidence.append(0.0)
            value = "".join(parts).lower()
            if len(value) == 4:
                score = sum(confidence) / len(confidence) if confidence else 0.0
                candidates[value] = max(score, candidates.get(value, 0.0))
    if not candidates:
        raise APCaptchaError("Não foi possível interpretar o captcha da SEFAZ-AP.")
    return sorted(candidates, key=candidates.get, reverse=True)


def _query(
    client: httpx.Client,
    access_key: str,
    captcha_rotations: int = CAPTCHA_ROTATIONS,
    proxy: ProxyConfig | None = None,
) -> BeautifulSoup:
    """Query the portal, rotating the captcha session when OCR fails."""

    for rotation in range(1, captcha_rotations + 1):
        # limparSessao creates a fresh portal session and therefore a fresh
        # captcha association. Never reuse a captcha after a rejection.
        _request(
            client,
            "GET",
            CONSULTATION_PATH,
            params={"limparSessao": "true", "chNFe": access_key},
        )
        candidates = _captcha_candidates(client, proxy)
        captcha = candidates[0]
        logger.debug(
            "ap_nfce.captcha_rotation rotation=%s/%s candidates=%s",
            rotation,
            captcha_rotations,
            len(candidates),
        )
        response = _request(
            client,
            "POST",
            SUBMIT_PATH,
            data={
                # O portal recebe a chave sem máscara no POST. A máscara é
                # usada apenas na apresentação do formulário após a consulta.
                "edtID": access_key,
                "edtCaptchaResponse": captcha,
                "hidAcao": "consultar",
                "hidHistorico": "-1",
                "btnConsultar": "Consultar",
            },
            headers={
                "Origin": BASE_URL,
                "Referer": f"{BASE_URL}{CONSULTATION_PATH}",
            },
        )
        page = _page(response)
        if page.select_one("input[name='edtNumero']"):
            return page
        if rotation < captcha_rotations:
            time.sleep(0.5)
    raise APCaptchaError("O captcha informado foi rejeitado pela SEFAZ-AP.")


def collect(
    access_key: str,
    qr_code: str | None = None,
    fallback: bool = False,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    timeout: float = 60,
    proxies: tuple[ProxyConfig, ...] = (),
    on_attempt: Callable[[int], None] | None = None,
) -> parser.ParsedNFe:
    """Consult a detailed NFC-e through the SATE HTML portal."""

    del fallback, qr_code
    attempts = max(1, min(max_attempts, MAX_ATTEMPTS))
    last_error: RetryableAPError | None = None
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
                "verify": VERIFY_TLS,
            }
            if proxy:
                options["proxy"] = proxy.httpx_proxy()
            with httpx.Client(**options) as client:
                page = _query(client, access_key, proxy=proxy)
                return parser.parse_ap_nfce_html(page, access_key)
        except RetryableAPError as exc:
            last_error = exc
            logger.warning(
                "ap_nfce.attempt_failed attempt=%s/%s code=%s",
                attempt,
                attempts,
                exc.code,
            )
    raise APConsultationExhaustedError(
        "Todas as tentativas de consulta da NFC-e no Amapá falharam."
    ) from last_error
