"""Optional remote OCR shared by state clients."""

import re
from io import BytesIO

from PIL import Image

from config.settings import settings
from services.captchaai import CaptchaAIError, solve_image


def remote_candidate(image: Image.Image, lengths: range | set[int]) -> str | None:
    if not settings.captchaai_api_key.get_secret_value().strip():
        return None
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    try:
        value = solve_image(buffer.getvalue())
    except CaptchaAIError:
        return None
    if not value:
        return None
    value = re.sub(r"[^A-Za-z0-9]", "", value).lower()
    return value if len(value) in lengths else None
