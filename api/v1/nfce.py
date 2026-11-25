from __future__ import annotations

from typing import Any

from celery.result import AsyncResult
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, field_validator

from config.celery import app as celery_app
from services.nfce import normalize_access_key
from services.tasks import consult_nfce_task

router = APIRouter(prefix="/nfces", tags=["NFC-e"])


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


@router.get("/capabilities", response_model=CapabilitiesResponse)
def capabilities() -> CapabilitiesResponse:
    """List the fiscal document modules and states currently available."""

    return CapabilitiesResponse(
        modules=[
            ModuleSupport(
                module="nfce",
                document="NFC-e",
                states=["RJ", "SP"],
            )
        ]
    )


@router.post(
    "/consultations",
    response_model=ConsultationQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_consultation(payload: ConsultationRequest) -> ConsultationQueuedResponse:
    """Validate an access key and enqueue its NFC-e consultation."""

    try:
        task = consult_nfce_task.delay(payload.access_key)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A fila de consultas está indisponível.",
        ) from exc
    return ConsultationQueuedResponse(
        task_id=task.id,
        status="PENDING",
        status_url=f"/v1/nfces/consultations/{task.id}",
    )


@router.get("/consultations/{task_id}")
def consultation_status(task_id: str) -> dict[str, Any]:
    """Return the current state and result of a queued consultation."""

    try:
        task = AsyncResult(task_id, app=celery_app)
        task_status = task.status
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O backend da fila está indisponível.",
        ) from exc
    response: dict[str, Any] = {"task_id": task_id, "status": task_status}
    if task.successful():
        response["result"] = task.result
    elif task.failed():
        response["error"] = {
            "type": type(task.result).__name__,
            "message": str(task.result),
        }
    return response


@router.get("/{unsupported_path}")
def unsupported_nfce_path(unsupported_path: str) -> None:
    raise HTTPException(status_code=404, detail="Rota de NFC-e não encontrada.")
