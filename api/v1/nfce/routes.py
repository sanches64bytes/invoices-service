from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from persistence.consultations import create_consultation as persist_consultation
from persistence.consultations import get_consultation
from persistence.models import ClientRecord
from persistence.settings import get_state_enabled
from repositories.nfces.support import supported_states
from services.nfce import state_from_access_key
from services.tasks import consult_nfce_task

from .dependencies import get_authenticated_client
from .schemas import (
    CapabilitiesResponse,
    ConsultationQueuedResponse,
    ConsultationRequest,
    ConsultationStatusResponse,
    ModuleSupport,
    StateSupport,
)

router = APIRouter(prefix="/nfces", tags=["NFC-e"])

STATE_INPUT_CAPABILITIES = {
    # key-only, qr-only, both, qr response, fallback, qr validation-only,
    # qr fallback, detailed access key only
    "AC": (True, False, False, "unsupported", "none", False, False, True),
    "AL": (True, True, True, "detailed", "none", False, False, False),
    "AM": (True, True, True, "summary", "summary", True, True, True),
    "AP": (True, False, False, "unsupported", "none", False, False, True),
    "BA": (True, True, True, "summary", "summary", False, True, False),
    "CE": (True, True, True, "summary", "summary", True, True, True),
    "GO": (False, True, False, "detailed", "none", False, False, False),
    "MS": (False, True, False, "summary", "none", False, False, False),
    "PA": (False, True, False, "summary", "none", False, False, False),
    "PE": (False, True, False, "detailed", "none", False, False, False),
    "PR": (True, True, True, "summary", "none", False, False, False),
    "RO": (True, True, True, "detailed", "none", False, False, True),
    "RR": (True, True, True, "detailed", "none", False, False, True),
    "RS": (True, True, True, "summary", "summary", False, True, True),
    "TO": (False, True, False, "detailed", "none", False, False, False),
    "RJ": (True, True, True, "summary", "summary", True, True, True),
    "SP": (True, True, True, "detailed", "none", False, False, False),
}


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
                states=sorted(supported_states()),
                state_support=[
                    StateSupport(
                        state=state,
                        document_version="4.00",
                        response_type="detailed",
                        enabled=get_state_enabled(state),
                        access_key_only=STATE_INPUT_CAPABILITIES[state][0],
                        qr_code_only=STATE_INPUT_CAPABILITIES[state][1],
                        access_key_and_qr_code=STATE_INPUT_CAPABILITIES[state][2],
                        qr_code_status=STATE_INPUT_CAPABILITIES[state][3],
                        fallback_response_type=STATE_INPUT_CAPABILITIES[state][4],
                        qr_code_validation_only=STATE_INPUT_CAPABILITIES[state][5],
                        qr_code_fallback=STATE_INPUT_CAPABILITIES[state][6],
                        detailed_access_key_only=STATE_INPUT_CAPABILITIES[state][7],
                    )
                    for state in sorted(supported_states())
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
def create_consultation(
    payload: ConsultationRequest,
    client: Annotated[ClientRecord, Depends(get_authenticated_client)],
) -> ConsultationQueuedResponse:
    """Validate an access key and enqueue its NFC-e consultation."""

    submitted_at = datetime.now(UTC).isoformat()
    task_id = str(uuid4())
    state = state_from_access_key(payload.access_key)
    try:
        persist_consultation(
            task_id=task_id,
            client_id=client.client_id,
            access_key=payload.access_key,
            qr_code=payload.qr_code,
            state=state,
            submitted_at=submitted_at,
        )
        task = consult_nfce_task.apply_async(
            args=(payload.access_key, payload.qr_code),
            kwargs={"client_id": client.client_id},
            headers={"submitted_at": submitted_at, "client_id": client.client_id},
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
    client: Annotated[ClientRecord, Depends(get_authenticated_client)],
) -> ConsultationStatusResponse:
    """Return the current state and result of a queued consultation."""

    record = get_consultation(task_id, client.client_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Consulta não encontrada para este cliente.",
        )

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
        error = {
            "type": record.error_type,
            "message": record.error_message or "",
        }
        response["detail_error" if record.status == "SUCCESS" else "error"] = error
    return ConsultationStatusResponse(**response)
