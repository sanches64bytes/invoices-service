import os

from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = os.environ.get("ENV_FILE", default=".env")


class CelerySettings(BaseModel):
    broker_url: SecretStr = SecretStr("redis://localhost:6379/0")
    result_backend: SecretStr = SecretStr("redis://localhost:6379/0")


class Settings(BaseSettings):
    celery: CelerySettings = CelerySettings()
    debug: bool = True
    timezone: str = "America/Sao_Paulo"

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_nested_delimiter="__")


settings = Settings()
