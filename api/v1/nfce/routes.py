from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from celery import Celery
from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status

from persistence.consultations import (
    create_consultation as persist_consultation,
)
from persistence.consultations import (
    get_consultation,
)
from repositories.nfces.support import available_states
from services.nfce import state_from_access_key
from services.tasks import consult_nfce_task

from .dependencies import get_celery_app
from .schemas import (
    CapabilitiesResponse,
    ConsultationQueuedResponse,
    ConsultationRequest,
    ConsultationStatusResponse,
    ModuleSupport,
    StateSupport,
)

router = APIRouter(prefix="/nfces", tags=["NFC-e"])


@router.get(
    "/capabilities",
    response_model=CapabilitiesResponse,
    summary="Listar capacidades da NFC-e",
    description=(
        "Retorna os módulos, estados, versão do documento e nível de resposta "
        "disponíveis nesta instalação."
    ),
)
def capabilities() -> CapabilitiesResponse:
    """List the fiscal document modules and states currently available."""

    return CapabilitiesResponse(
        modules=[
            ModuleSupport(
                module="nfce",
                document="NFC-e",
                states=sorted(available_states()),
                state_support=[
                    StateSupport(
                        state=state,
                        document_version="4.00",
                        response_type="detailed",
                    )
                    for state in sorted(available_states())
                ],
            )
        ]
    )


@router.post(
    "/consultations",
    response_model=ConsultationQueuedResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enfileirar consulta de NFC-e",
    description=(
        "Aceita chave de acesso, QR Code ou ambos. A consulta é assíncrona e "
        "o resultado deve ser acompanhado pela rota de polling."
    ),
)
def create_consultation(payload: ConsultationRequest) -> ConsultationQueuedResponse:
    """Validate an access key and enqueue its NFC-e consultation."""

    submitted_at = datetime.now(UTC).isoformat()
    task_id = str(uuid4())
    state = state_from_access_key(payload.access_key)
    try:
        persist_consultation(
            task_id=task_id,
            access_key=payload.access_key,
            qr_code=payload.qr_code,
            state=state,
            submitted_at=submitted_at,
        )
        task = consult_nfce_task.apply_async(
            args=(payload.access_key, payload.qr_code),
            headers={"submitted_at": submitted_at},
            task_id=task_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="A fila de consultas está indisponível.",
        ) from exc
    return ConsultationQueuedResponse(
        task_id=task.id,
        status="PENDING",
        state=state,
        status_url=f"/v1/nfces/consultations/{task.id}",
        submitted_at=submitted_at,
    )


@router.get(
    "/consultations/{task_id}",
    response_model=ConsultationStatusResponse,
    summary="Consultar status da tarefa",
    description=(
        "Retorna o estado atual da consulta. Os status normalizados possíveis "
        "são queued, processing, retrying, completed e failed."
    ),
)
def consultation_status(
    task_id: str,
    celery: Annotated[Celery, Depends(get_celery_app)],
) -> ConsultationStatusResponse:
    """Return the current state and result of a queued consultation."""

    record = get_consultation(task_id)
    if record is not None:
        response: dict[str, Any] = {
            "task_id": task_id,
            "status": record.status,
            "state": record.state,
            "response_status": record.response_status,
            "response_type": record.response_type,
            "attempts": record.attempts,
            "submitted_at": record.submitted_at,
            "started_at": record.started_at,
            "finished_at": record.finished_at,
        }
        if record.result_json:
            response["result"] = json.loads(record.result_json)
        if record.error_type:
            response["error"] = {
                "type": record.error_type,
                "message": record.error_message or "",
            }
        return ConsultationStatusResponse(**response)

    try:
        task = AsyncResult(task_id, app=celery)
        task_status = task.status
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O backend da fila está indisponível.",
        ) from exc
    info = task.info if isinstance(task.info, dict) else {}
    status_map = {
        "PENDING": "queued",
        "STARTED": "processing",
        "RETRY": "retrying",
        "SUCCESS": "completed",
        "FAILURE": "failed",
    }
    response: dict[str, Any] = {
        "task_id": task_id,
        "status": task_status,
        "state": info.get("state"),
        "response_status": status_map.get(task_status, task_status.lower()),
        "response_type": info.get("response_type"),
        "attempts": info.get("attempts", 0),
        "submitted_at": info.get("submitted_at"),
        "started_at": info.get("started_at"),
        "finished_at": info.get("finished_at"),
    }
    if task.successful():
        result = task.result if isinstance(task.result, dict) else {}
        metadata = result.get("metadata", {})
        if isinstance(metadata, dict):
            response.update(metadata)
        response["result"] = result.get("data", result)
    elif task.failed():
        response["error"] = {
            "type": type(task.result).__name__,
            "message": str(task.result),
        }
    return response
