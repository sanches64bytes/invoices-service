"""Optional remote OCR shared by state clients."""

import re
from io import BytesIO

from PIL import Image

from config.settings import settings


def solve_image(image: bytes) -> str | None:
    """Resolve a imagem somente quando o OCR remoto for realmente usado.

    O import tardio evita que a inicialização dos repositórios crie um ciclo
    com o pacote ``services``.
    """
    from services.captchaai import solve_image as captchaai_solve_image

    return captchaai_solve_image(image)


def remote_candidate(image: Image.Image, lengths: range | set[int]) -> str | None:
    if not settings.captchaai_api_key.get_secret_value().strip():
        return None
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    try:
        value = solve_image(buffer.getvalue())
    except Exception as exc:
        from services.captchaai import CaptchaAIError

        if isinstance(exc, CaptchaAIError):
            return None
        raise
    if not value:
        return None
    value = re.sub(r"[^A-Za-z0-9]", "", value).lower()
    return value if len(value) in lengths else None
