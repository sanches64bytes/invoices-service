"""Optional CaptchaAI image solver. No credentials means no network traffic."""

import time
from collections.abc import Mapping
from threading import BoundedSemaphore
from typing import Any

import httpx

from config.settings import settings

CAPTCHA_SOLVER_SEMAPHORE = BoundedSemaphore(max(1, settings.captchaai_max_concurrent))


class CaptchaAIError(Exception):
    """Sanitized provider failure."""


# Public kind -> provider method, required fields, preset fields, initial wait.
KINDS = {
    "normal": ("post", (), {}, 5),
    "grid": ("post", ("grid_size", "instructions"), {"img_type": "recaptcha"}, 5),
    "bls": ("bls", ("instructions",), {}, 5),
    "recaptcha_v2": ("userrecaptcha", ("googlekey", "pageurl"), {}, 20),
    "recaptcha_v2_callback": ("userrecaptcha", ("googlekey", "pageurl"), {}, 20),
    "recaptcha_v2_invisible": (
        "userrecaptcha",
        ("googlekey", "pageurl"),
        {"invisible": "1"},
        20,
    ),
    "recaptcha_v2_enterprise": (
        "userrecaptcha",
        ("googlekey", "pageurl"),
        {"enterprise": "1"},
        20,
    ),
    "recaptcha_v3": (
        "userrecaptcha",
        ("googlekey", "pageurl"),
        {"version": "v3"},
        20,
    ),
    "recaptcha_v3_enterprise": (
        "userrecaptcha",
        ("googlekey", "pageurl"),
        {"version": "v3", "enterprise": "1"},
        20,
    ),
    "geetest_v3": ("geetest", ("gt", "challenge", "pageurl"), {}, 20),
    "turnstile": ("turnstile", ("sitekey", "pageurl"), {}, 15),
    "cloudflare_challenge": (
        "cloudflare_challenge",
        ("pageurl", "proxy", "proxytype"),
        {},
        20,
    ),
    "captchafox": (
        "captchafox",
        ("sitekey", "pageurl", "proxy", "proxytype"),
        {},
        15,
    ),
    "friendly_captcha": ("friendly_captcha", ("sitekey", "pageurl"), {}, 15),
    "lemin": ("lemin", ("captcha_id", "pageurl"), {}, 15),
}


def solve(
    kind: str,
    parameters: Mapping[str, str] | None = None,
    *,
    image: bytes | None = None,
    images: tuple[str, ...] = (),
    proxy_parameters: Mapping[str, str] | None = None,
) -> dict[str, Any] | None:
    """Return the complete provider response; disabled without an API key.

    Parameters use provider names. BLS images are nine base64 data URIs.
    Callback execution and applying tokens are responsibilities of the caller.
    """
    key = settings.captchaai_api_key.get_secret_value().strip()
    if not key:
        return None
    if kind not in KINDS:
        raise CaptchaAIError("Tipo de CAPTCHA não suportado.")
    method, required, presets, delay = KINDS[kind]
    params = {**dict(parameters or {}), **dict(proxy_parameters or {})}
    if {"key", "json", "method"} & params.keys():
        raise CaptchaAIError("Parâmetros reservados não podem ser sobrescritos.")
    if any(not isinstance(v, str) or not v.strip() for v in params.values()):
        raise CaptchaAIError("Parâmetros devem ser textos não vazios.")
    if any(not params.get(name) for name in required):
        raise CaptchaAIError("Parâmetros obrigatórios ausentes.")
    files = None
    if kind in {"normal", "grid"}:
        if image is None or not 100 <= len(image) <= 100 * 1024:
            raise CaptchaAIError("Imagem CAPTCHA fora do limite permitido.")
        files = {"file": ("captcha.png", image)}
    elif kind == "bls":
        if len(images) != 9 or any(
            not item.startswith("data:image/") or ";base64," not in item
            for item in images
        ):
            raise CaptchaAIError("BLS exige nove imagens em data URI base64.")
        files = {f"image_base64_{i + 1}": (None, item) for i, item in enumerate(images)}

    def read(response: httpx.Response) -> dict[str, Any]:
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict):
            raise CaptchaAIError("Resposta inválida do CaptchaAI.")
        return value

    try:
        with CAPTCHA_SOLVER_SEMAPHORE:
            with httpx.Client(timeout=15, trust_env=False) as client:
                data = {
                    **params,
                    **presets,
                    "method": method,
                    "key": key,
                    "json": "1",
                }
                submitted = read(
                    client.post(
                        "https://ocr.captchaai.com/in.php",
                        data=data,
                        files=files,
                    )
                )
                task_id = submitted.get("request")
                if (
                    submitted.get("status") != 1
                    or not isinstance(task_id, str)
                    or not task_id
                ):
                    raise CaptchaAIError("CaptchaAI recusou a tarefa.")
                for attempt in range(24):
                    time.sleep(delay if attempt == 0 else 5)
                    result = read(
                        client.get(
                            "https://ocr.captchaai.com/res.php",
                            params={
                                "key": key,
                                "action": "get",
                                "id": task_id,
                                "json": "1",
                            },
                        )
                    )
                    if kind == "geetest_v3" and all(
                        result.get(field)
                        for field in ("challenge", "validate", "seccode")
                    ):
                        return result
                    if result.get("status") == 1 and (
                        result.get("request") or result.get("result")
                    ):
                        return result
                    if result.get("request") != "CAPCHA_NOT_READY":
                        raise CaptchaAIError(
                            "CaptchaAI não conseguiu resolver o desafio."
                        )
                raise CaptchaAIError("Tempo limite de consulta ao CaptchaAI excedido.")
    except httpx.HTTPError, ValueError:
        raise CaptchaAIError("Falha de comunicação com o CaptchaAI.") from None


def solve_image(
    image: bytes,
    *,
    proxy_parameters: Mapping[str, str] | None = None,
) -> str | None:
    key = settings.captchaai_api_key.get_secret_value().strip()
    if not key:
        return None
    if not 100 <= len(image) <= 100 * 1024:
        raise CaptchaAIError("Imagem CAPTCHA fora do limite permitido.")

    def read(response: httpx.Response) -> tuple[bool, str]:
        response.raise_for_status()
        value = response.json()
        if not isinstance(value, dict) or not isinstance(value.get("request"), str):
            raise CaptchaAIError("Resposta inválida do CaptchaAI.")
        return value.get("status") == 1, value["request"]

    try:
        with CAPTCHA_SOLVER_SEMAPHORE:
            with httpx.Client(timeout=15, trust_env=False) as client:
                ok, task_id = read(
                    client.post(
                        "https://ocr.captchaai.com/in.php",
                        data={
                            "key": key,
                            "method": "post",
                            "json": "1",
                            **dict(proxy_parameters or {}),
                        },
                        files={"file": ("captcha.png", image)},
                    )
                )
                if not ok or not task_id:
                    raise CaptchaAIError("CaptchaAI recusou a tarefa.")
                for _ in range(24):
                    time.sleep(5)
                    ok, result = read(
                        client.get(
                            "https://ocr.captchaai.com/res.php",
                            params={
                                "key": key,
                                "action": "get",
                                "id": task_id,
                                "json": "1",
                            },
                        )
                    )
                    if ok and result.strip():
                        return result.strip()
                    if result != "CAPCHA_NOT_READY":
                        raise CaptchaAIError(
                            "CaptchaAI não conseguiu resolver a imagem."
                        )
                raise CaptchaAIError("Tempo limite de consulta ao CaptchaAI excedido.")
    except httpx.HTTPError, ValueError:
        raise CaptchaAIError("Falha de comunicação com o CaptchaAI.") from None
