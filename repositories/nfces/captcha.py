"""Optional remote OCR shared by state clients."""

import re
from io import BytesIO
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup
from celery.exceptions import TimeoutError as CeleryTimeoutError
from kombu.exceptions import OperationalError as BrokerOperationalError
from PIL import Image
from redis.exceptions import RedisError

from config.settings import settings

from .proxy import ProxyConfig

CAPTCHA_TASK_TIMEOUT = 600


def solve_image(image: bytes, proxy: ProxyConfig | None = None) -> str | None:
    """Resolve a imagem somente quando o OCR remoto for realmente usado.

    O import tardio evita que a inicialização dos repositórios crie um ciclo
    com o pacote ``services``.
    """
    from celery import current_task
    from celery.result import allow_join_result

    task_name = getattr(current_task, "name", None)
    if task_name and task_name not in {
        "services.tasks.solve_captcha",
        "services.tasks.solve_captcha_image",
    }:
        from services.tasks import solve_captcha_image_task

        proxy_parameters = proxy.captchaai_parameters() if proxy else None
        try:
            result = solve_captcha_image_task.apply_async(
                args=(image, proxy_parameters), queue="captcha"
            )
            with allow_join_result():
                return result.get(timeout=CAPTCHA_TASK_TIMEOUT)
        except CeleryTimeoutError, BrokerOperationalError, RedisError:
            return None

    from services.captchaai import solve_image as captchaai_solve_image

    proxy_parameters = proxy.captchaai_parameters() if proxy else None
    if proxy_parameters:
        return captchaai_solve_image(image, proxy_parameters=proxy_parameters)
    return captchaai_solve_image(image)


def _sitekey(page: BeautifulSoup) -> str | None:
    for node in page.select("[data-sitekey], [data-site-key], [data-site_key]"):
        for attribute in ("data-sitekey", "data-site-key", "data-site_key"):
            value = node.get(attribute)
            if isinstance(value, str) and value.strip():
                return value.strip()

    for node in page.select("iframe[src]"):
        query = parse_qs(urlparse(node["src"]).query)
        for name in ("k", "sitekey", "site_key"):
            values = query.get(name)
            if values and values[0].strip():
                return values[0].strip()

    text = str(page)
    match = re.search(
        r"(?:sitekey|siteKey|site_key|googlekey)\s*[:=]\s*['\"]([^'\"]+)['\"]",
        text,
    )
    return match.group(1).strip() if match else None


def solve_site_challenge(
    page: BeautifulSoup,
    pageurl: str,
    *,
    kind: str = "recaptcha_v2",
    proxy: ProxyConfig | None = None,
) -> str | None:
    """Solve a page challenge when CaptchaAI is configured and a site key exists.

    The token is intentionally returned only to the caller; it must never be
    logged or persisted. A missing key or disabled provider keeps the existing
    portal flow unchanged.
    """

    if not settings.captchaai_api_key.get_secret_value().strip():
        return None
    sitekey = _sitekey(page)
    if not sitekey:
        return None

    from celery import current_task
    from celery.result import allow_join_result

    from services.captchaai import CaptchaAIError, solve

    parameter_name = "sitekey" if kind == "turnstile" else "googlekey"
    try:
        parameters = {parameter_name: sitekey, "pageurl": pageurl}
        proxy_parameters = proxy.captchaai_parameters() if proxy else None
        task_name = getattr(current_task, "name", None)
        if task_name and task_name != "services.tasks.solve_captcha":
            from services.tasks import solve_captcha_task

            result = solve_captcha_task.apply_async(
                args=(kind, parameters, proxy_parameters),
                queue="captcha",
            )
            with allow_join_result():
                result = result.get(timeout=CAPTCHA_TASK_TIMEOUT)
        else:
            if proxy_parameters:
                result = solve(kind, parameters, proxy_parameters=proxy_parameters)
            else:
                result = solve(kind, parameters)
    except CaptchaAIError, CeleryTimeoutError, BrokerOperationalError, RedisError:
        return None
    if not result:
        return None
    token = result.get("request") or result.get("result")
    return token.strip() if isinstance(token, str) and token.strip() else None


def remote_candidate(
    image: Image.Image,
    lengths: range | set[int],
    proxy: ProxyConfig | None = None,
) -> str | None:
    if not settings.captchaai_api_key.get_secret_value().strip():
        return None
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    try:
        value = (
            solve_image(buffer.getvalue(), proxy=proxy)
            if proxy
            else solve_image(buffer.getvalue())
        )
    except Exception as exc:
        from services.captchaai import CaptchaAIError

        if isinstance(exc, CaptchaAIError):
            return None
        raise
    if not value:
        return None
    value = re.sub(r"[^A-Za-z0-9]", "", value).lower()
    return value if len(value) in lengths else None
