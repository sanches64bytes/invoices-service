from __future__ import annotations

from typing import Annotated, Any

from celery import Celery
from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status

from services.tasks import consult_nfce_task

from .dependencies import get_celery_app
from .schemas import (
    CapabilitiesResponse,
    ConsultationQueuedResponse,
    ConsultationRequest,
    ModuleSupport,
)

router = APIRouter(prefix="/nfces", tags=["NFC-e"])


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
        task = consult_nfce_task.delay(payload.access_key, payload.qr_code)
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
def consultation_status(
    task_id: str,
    celery: Annotated[Celery, Depends(get_celery_app)],
) -> dict[str, Any]:
    """Return the current state and result of a queued consultation."""

    try:
        task = AsyncResult(task_id, app=celery)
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
