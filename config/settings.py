import os

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = os.environ.get("ENV_FILE", default=".env")


class CelerySettings(BaseModel):
    broker_url: SecretStr = SecretStr("redis://localhost:6379/0")
    result_backend: SecretStr = SecretStr("redis://localhost:6379/0")


class NFCeSettings(BaseModel):
    """Non-persisted NFC-e integration settings."""


class Settings(BaseSettings):
    captchaai_api_key: SecretStr = SecretStr("")
    captchaai_max_concurrent: int = Field(default=2, ge=1)
    celery: CelerySettings = CelerySettings()
    nfce: NFCeSettings = NFCeSettings()
    database_url: str = "sqlite:///./data/invoice-service.db"
    debug: bool = True
    timezone: str = "America/Sao_Paulo"

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_nested_delimiter="__")


settings = Settings()
