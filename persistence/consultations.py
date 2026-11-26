from __future__ import annotations

import json
import logging
from collections.abc import Mapping

from sqlalchemy import select

from .database import SessionLocal
from .models import ConsultationRecord

logger = logging.getLogger(__name__)


def create_consultation(
    *,
    task_id: str,
    client_id: int | None,
    access_key: str,
    qr_code: str | None,
    state: str,
    submitted_at: str,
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
                response_type="detailed",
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
            "error_message": str(exc),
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


def safe_update(task_id: str, values: Mapping[str, object]) -> None:
    """Keep persistence failures from hiding the original task outcome."""

    try:
        update_consultation(task_id, values)
    except Exception:
        logger.exception("consultation.persistence_update_failed task_id=%s", task_id)
