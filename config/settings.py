import os
from pathlib import Path

from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = os.environ.get("ENV_FILE", default=".env")


class CelerySettings(BaseModel):
    broker_url: SecretStr = SecretStr("redis://localhost:6379/0")
    result_backend: SecretStr = SecretStr("redis://localhost:6379/0")


class NFCeSettings(BaseModel):
    ac_enabled: bool = True
    al_enabled: bool = True
    am_enabled: bool = True
    ap_enabled: bool = False
    rj_enabled: bool = True
    sp_enabled: bool = True


class Settings(BaseSettings):
    celery: CelerySettings = CelerySettings()
    nfce: NFCeSettings = NFCeSettings()
    database_url: str = "sqlite:///./data/invoice-service.db"
    debug: bool = True
    timezone: str = "America/Sao_Paulo"

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_nested_delimiter="__")


settings = Settings()

STATE_FLAG_FIELDS = {
    "AC": "ac_enabled",
    "AL": "al_enabled",
    "AM": "am_enabled",
    "AP": "ap_enabled",
    "RJ": "rj_enabled",
    "SP": "sp_enabled",
}


def state_enabled(state: str) -> bool:
    """Return whether the state integration is enabled in global settings."""

    try:
        field = STATE_FLAG_FIELDS[state.upper()]
    except KeyError as exc:
        raise ValueError(f"UF não suportada: {state}") from exc
    return bool(getattr(settings.nfce, field))


def set_state_enabled(state: str, enabled: bool) -> None:
    """Persist one state flag in the configured environment file."""

    normalized_state = state.upper()
    field = STATE_FLAG_FIELDS.get(normalized_state)
    if field is None:
        raise ValueError(f"UF não suportada: {normalized_state}")

    env_path = Path(ENV_FILE)
    lines = env_path.read_text().splitlines() if env_path.exists() else []
    key = f"NFCE__{normalized_state}_ENABLED"
    replacement = f"{key}={'true' if enabled else 'false'}"
    for index, line in enumerate(lines):
        if line.startswith(f"{key}="):
            lines[index] = replacement
            break
    else:
        if lines and lines[-1]:
            lines.append("")
        lines.append(replacement)
    env_path.write_text("\n".join(lines) + "\n")
    setattr(settings.nfce, field, enabled)
