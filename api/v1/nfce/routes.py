from __future__ import annotations

import json
import logging
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status

from persistence.consultations import create_consultation as persist_consultation
from persistence.consultations import (
    fail_consultation,
    get_consultation,
    list_consultations,
    public_error_code,
    public_error_message,
)
from persistence.models import ClientRecord
from persistence.settings import get_state_enabled
from repositories.nfces.support import response_type_for_state, supported_states
from services.nfce import state_from_access_key
from services.tasks import consult_nfce_task

from .dependencies import get_authenticated_client
from .schemas import (
    CapabilitiesResponse,
    ConsultationListItem,
    ConsultationListResponse,
    ConsultationQueuedResponse,
    ConsultationRequest,
    ConsultationStatusResponse,
    ModuleSupport,
    StateSupport,
)

router = APIRouter(prefix="/nfces", tags=["NFC-e"])
logger = logging.getLogger(__name__)


class QueuePublicationError(Exception):
    """The consultation could not be published to the task queue."""


RawConsultationStatus = Literal["PENDING", "STARTED", "RETRY", "SUCCESS", "FAILURE"]
NormalizedConsultationStatus = Literal[
    "queued", "processing", "retrying", "completed", "failed"
]


def _encode_cursor(record: Any) -> str:
    value = json.dumps(
        {"created_at": record.created_at.isoformat(), "task_id": record.task_id},
        separators=(",", ":"),
    ).encode()
    return urlsafe_b64encode(value).decode().rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, str]:
    try:
        padding = "=" * (-len(cursor) % 4)
        value = json.loads(urlsafe_b64decode(cursor + padding))
        created_at = datetime.fromisoformat(value["created_at"])
        task_id = value["task_id"]
        if created_at.tzinfo is not None or not isinstance(task_id, str):
            raise ValueError
        return created_at, task_id
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cursor de paginação inválido.",
        ) from exc


def _consultation_response(record: Any) -> dict[str, Any]:
    response: dict[str, Any] = {
        "task_id": record.task_id,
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
        code = public_error_code(record.error_type)
        error = {
            "type": record.error_type,
            "code": code,
            "message": (
                public_error_message(record.error_type)
                if code == "invoice_not_found"
                else record.error_message or ""
            ),
        }
        response["detail_error" if record.status == "SUCCESS" else "error"] = error
    return response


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
                        response_type=response_type_for_state(state),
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
            response_type=response_type_for_state(state),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="O registro da consulta está indisponível.",
        ) from exc

    try:
        task = consult_nfce_task.apply_async(
            args=(payload.access_key, payload.qr_code),
            kwargs={"client_id": client.client_id},
            headers={"submitted_at": submitted_at, "client_id": client.client_id},
            task_id=task_id,
        )
    except Exception as exc:
        try:
            fail_consultation(
                task_id,
                {"finished_at": datetime.now(UTC).isoformat()},
                QueuePublicationError("A fila de consultas está indisponível."),
            )
        except Exception as persistence_exc:
            logger.warning(
                "consultation.queue_failure_persistence_failed "
                "task_id=%s error_type=%s",
                task_id,
                type(persistence_exc).__name__,
            )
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
    "/consultations",
    response_model=ConsultationListResponse,
    summary="Listar tarefas de consulta",
    description=(
        "Lista somente as tarefas do cliente autenticado, da mais recente "
        "para a mais antiga, usando paginação por cursor."
    ),
)
def list_client_consultations(
    client: Annotated[ClientRecord, Depends(get_authenticated_client)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: str | None = None,
    state: Annotated[str | None, Query(min_length=2, max_length=2)] = None,
    raw_status: Annotated[RawConsultationStatus | None, Query(alias="status")] = None,
    response_status: NormalizedConsultationStatus | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
) -> ConsultationListResponse:
    """Return the authenticated client's consultations with optional filters."""

    if created_from and created_to and created_from > created_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="created_from não pode ser posterior a created_to.",
        )
    cursor_created_at = cursor_task_id = None
    if cursor:
        cursor_created_at, cursor_task_id = _decode_cursor(cursor)
    records = list_consultations(
        client_id=client.client_id,
        limit=limit + 1,
        cursor_created_at=cursor_created_at,
        cursor_task_id=cursor_task_id,
        state=state.upper() if state else None,
        status=raw_status,
        response_status=response_status,
        created_from=created_from,
        created_to=created_to,
    )
    has_more = len(records) > limit
    page = records[:limit]
    return ConsultationListResponse(
        items=[
            ConsultationListItem(**_consultation_response(record)) for record in page
        ],
        next_cursor=_encode_cursor(page[-1]) if has_more and page else None,
        has_more=has_more,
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

    return ConsultationStatusResponse(**_consultation_response(record))
