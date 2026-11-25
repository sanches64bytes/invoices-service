from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator

from services.nfce import NFCeQuery


class StateSupport(BaseModel):
    state: str
    document_version: str
    response_type: str


class ModuleSupport(BaseModel):
    model_config = ConfigDict(frozen=True)

    module: str
    document: str
    states: list[str]
    state_support: list[StateSupport]
    access_key: bool = True
    qr_code: bool = True


class CapabilitiesResponse(BaseModel):
    modules: list[ModuleSupport]


class ConsultationRequest(BaseModel):
    access_key: str | None = None
    qr_code: str | None = None

    @model_validator(mode="after")
    def validate_query(self) -> ConsultationRequest:
        query = NFCeQuery.from_values(
            access_key=self.access_key,
            qr_code=self.qr_code,
        )
        self.access_key = query.access_key
        self.qr_code = query.qr_code
        return self


class ConsultationQueuedResponse(BaseModel):
    task_id: str
    status: str
    state: str
    status_url: str
    response_status: str = "queued"
    response_type: str = "detailed"
    attempts: int = 0
    submitted_at: str


class ConsultationStatusResponse(BaseModel):
    task_id: str
    status: str
    state: str | None = None
    response_status: str
    response_type: str | None = None
    attempts: int = 0
    submitted_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
    result: dict[str, object] | None = None
    error: dict[str, str] | None = None
