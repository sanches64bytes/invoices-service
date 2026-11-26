from datetime import UTC, datetime

from config.celery import app
from persistence import init_db
from persistence.consultations import (
    complete_consultation,
    create_consultation,
    fail_consultation,
    safe_update,
)

from .nfce import NFCeQuery, consult_nfce, serialize_invoice, state_from_access_key


def _now() -> str:
    return datetime.now(UTC).isoformat()


@app.task(bind=True, name="services.tasks.consult_nfce")
def consult_nfce_task(
    task,
    access_key: str,
    qr_code: str | None = None,
    submitted_at: str | None = None,
) -> dict[str, object]:
    """Execute an NFC-e consultation in a Celery worker."""

    request_headers = task.request.headers or {}
    submitted_at = submitted_at or request_headers.get("submitted_at")
    metadata: dict[str, object] = {
        "state": state_from_access_key(access_key),
        "response_type": "detailed",
        "attempts": 0,
        "submitted_at": submitted_at or _now(),
        "started_at": _now(),
        "finished_at": None,
    }
    task_id = task.request.id
    init_db()
    try:
        create_consultation(
            task_id=task_id,
            access_key=access_key,
            qr_code=qr_code,
            state=str(metadata["state"]),
            submitted_at=str(metadata["submitted_at"]),
        )
    except Exception:
        # The API normally creates the record before publishing the task.
        # Tasks submitted by the CLI may create it here instead.
        safe_update(task_id, metadata)

    def on_attempt(attempt: int) -> None:
        metadata["attempts"] = attempt
        task.update_state(state="STARTED", meta=metadata)
        safe_update(
            task_id,
            {"status": "STARTED", "response_status": "processing", "attempts": attempt},
        )

    task.update_state(state="STARTED", meta=metadata)
    safe_update(
        task_id,
        {
            "status": "STARTED",
            "response_status": "processing",
            "started_at": metadata["started_at"],
        },
    )
    try:
        invoice = consult_nfce(
            NFCeQuery.from_values(access_key=access_key, qr_code=qr_code),
            on_attempt=on_attempt,
        )
    except Exception as exc:
        metadata["finished_at"] = _now()
        try:
            fail_consultation(task_id, metadata, exc)
        except Exception:
            safe_update(task_id, metadata)
        raise
    metadata["finished_at"] = _now()
    data = serialize_invoice(invoice)
    complete_consultation(task_id, metadata, data)
    return {"metadata": metadata, "data": data}
