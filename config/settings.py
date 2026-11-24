import os

from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = os.environ.get("ENV_FILE", default=".env")


class CelerySettings(BaseModel):
    broker_url: SecretStr
    result_backend: SecretStr


class Settings(BaseSettings):
    celery: CelerySettings
    debug: bool = True
    timezone: str = "America/Sao_Paulo"

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_nested_delimiter="__")


settings = Settings()
