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


def _format_access_key(access_key: str) -> str:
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


def _captcha_candidates(client: httpx.Client) -> list[str]:
    try:
        response = _request(client, "GET", CAPTCHA_PATH)
        original = Image.open(BytesIO(response.content)).convert("L")
    except (httpx.HTTPError, OSError) as exc:
        raise APCaptchaError(
            "Não foi possível carregar o captcha da SEFAZ-AP."
        ) from exc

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
    candidates: list[str] = []
    for variant in variants:
        for psm in (6, 7, 8, 10, 11, 13):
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
    if not candidates:
        raise APCaptchaError("Não foi possível interpretar o captcha da SEFAZ-AP.")
    return candidates


def _query(client: httpx.Client, access_key: str) -> BeautifulSoup:
    _request(
        client,
        "GET",
        CONSULTATION_PATH,
        params={"limparSessao": "true", "chNFe": access_key},
    )
    for captcha in _captcha_candidates(client):
        response = _request(
            client,
            "POST",
            SUBMIT_PATH,
            data={
                "edtID": _format_access_key(access_key),
                "edtCaptchaResponse": captcha,
                "hidAcao": "consultar",
                "hidHistorico": "-1",
                "btnConsultar": "Consultar",
            },
        )
        page = _page(response)
        if page.select_one("input[name='edtNumero']"):
            return page
        time.sleep(0.5)
    raise APCaptchaError("O captcha informado foi rejeitado pela SEFAZ-AP.")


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
    """Consult a detailed NFC-e through the SATE HTML portal."""

    del fallback, qr_code
    attempts = max(1, min(max_attempts, 5))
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
                page = _query(client, access_key)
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
