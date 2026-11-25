from pydantic import BaseModel, ConfigDict, field_validator

from services.nfce import normalize_access_key


class ModuleSupport(BaseModel):
    model_config = ConfigDict(frozen=True)

    module: str
    document: str
    states: list[str]
    access_key: bool = True
    qr_code: bool = True


class CapabilitiesResponse(BaseModel):
    modules: list[ModuleSupport]


class ConsultationRequest(BaseModel):
    access_key: str

    @field_validator("access_key")
    @classmethod
    def validate_access_key(cls, value: str) -> str:
        return normalize_access_key(value)


class ConsultationQueuedResponse(BaseModel):
    task_id: str
    status: str
    status_url: str
