from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from datetime import date, datetime, timedelta

from sqlalchemy import and_, or_, select

from .database import SessionLocal
from .models import ConsultationRecord

logger = logging.getLogger(__name__)
PUBLIC_ERROR_MESSAGE = "A consulta não pôde ser concluída."
PUBLIC_NOT_FOUND_MESSAGE = "A NFC-e não foi encontrada na SEFAZ."
INVOICE_NOT_FOUND_TYPES = frozenset(
    {
        "InvoiceNotFoundError",
        "ALInvoiceNotFoundError",
        "AMInvoiceNotFoundError",
        "BAInvoiceNotFoundError",
        "CEInvoiceNotFoundError",
        "RJInvoiceNotFoundError",
    }
)


def public_error_code(error_type: str) -> str:
    """Return a stable, safe code for consultation consumers."""
    return (
        "invoice_not_found"
        if error_type in INVOICE_NOT_FOUND_TYPES
        else "consultation_failed"
    )


def public_error_message(error_type: str) -> str:
    return (
        PUBLIC_NOT_FOUND_MESSAGE
        if public_error_code(error_type) == "invoice_not_found"
        else PUBLIC_ERROR_MESSAGE
    )


def create_consultation(
    *,
    task_id: str,
    client_id: int | None,
    access_key: str,
    qr_code: str | None,
    state: str,
    submitted_at: str,
    response_type: str = "detailed",
) -> None:
    with SessionLocal.begin() as session:
        session.add(
            ConsultationRecord(
                task_id=task_id,
                client_id=client_id,
                access_key=access_key,
                qr_code=qr_code,
                state=state,
                submitted_at=submitted_at,
                response_type=response_type,
            )
        )


def update_consultation(task_id: str, values: Mapping[str, object]) -> None:
    with SessionLocal.begin() as session:
        record = session.get(ConsultationRecord, task_id)
        if record is None:
            return
        for key, value in values.items():
            if hasattr(record, key):
                setattr(record, key, value)


def complete_consultation(
    task_id: str, metadata: Mapping[str, object], result: Mapping[str, object]
) -> None:
    update_consultation(
        task_id,
        {
            **metadata,
            "status": "SUCCESS",
            "response_status": "completed",
            "result_json": json.dumps(result, ensure_ascii=False, default=str),
        },
    )


def fail_consultation(
    task_id: str, metadata: Mapping[str, object], exc: Exception
) -> None:
    update_consultation(
        task_id,
        {
            **metadata,
            "status": "FAILURE",
            "response_status": "failed",
            "error_type": type(exc).__name__,
            "error_message": public_error_message(type(exc).__name__),
        },
    )


def get_consultation(
    task_id: str, client_id: int | None = None
) -> ConsultationRecord | None:
    with SessionLocal() as session:
        query = select(ConsultationRecord).where(ConsultationRecord.task_id == task_id)
        if client_id is not None:
            query = query.where(ConsultationRecord.client_id == client_id)
        return session.scalar(query)


def list_consultations(
    *,
    client_id: int,
    limit: int,
    cursor_created_at: datetime | None = None,
    cursor_task_id: str | None = None,
    state: str | None = None,
    status: str | None = None,
    response_status: str | None = None,
    created_from: date | None = None,
    created_to: date | None = None,
) -> list[ConsultationRecord]:
    """List one client's consultations in descending creation order."""

    query = select(ConsultationRecord).where(ConsultationRecord.client_id == client_id)
    if cursor_created_at is not None and cursor_task_id is not None:
        query = query.where(
            or_(
                ConsultationRecord.created_at < cursor_created_at,
                and_(
                    ConsultationRecord.created_at == cursor_created_at,
                    ConsultationRecord.task_id < cursor_task_id,
                ),
            )
        )
    if state:
        query = query.where(ConsultationRecord.state == state)
    if status:
        query = query.where(ConsultationRecord.status == status)
    if response_status:
        query = query.where(ConsultationRecord.response_status == response_status)
    if created_from:
        query = query.where(
            ConsultationRecord.created_at
            >= datetime.combine(created_from, datetime.min.time())
        )
    if created_to:
        query = query.where(
            ConsultationRecord.created_at
            < datetime.combine(created_to + timedelta(days=1), datetime.min.time())
        )
    query = query.order_by(
        ConsultationRecord.created_at.desc(), ConsultationRecord.task_id.desc()
    ).limit(limit)
    with SessionLocal() as session:
        return list(session.scalars(query).all())


def safe_update(task_id: str, values: Mapping[str, object]) -> None:
    """Keep persistence failures from hiding the original task outcome."""

    try:
        update_consultation(task_id, values)
    except Exception:
        logger.exception("consultation.persistence_update_failed task_id=%s", task_id)
