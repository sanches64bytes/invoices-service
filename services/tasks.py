from datetime import UTC, datetime

from config.celery import app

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

    def on_attempt(attempt: int) -> None:
        metadata["attempts"] = attempt
        task.update_state(state="STARTED", meta=metadata)

    task.update_state(state="STARTED", meta=metadata)
    try:
        invoice = consult_nfce(
            NFCeQuery.from_values(access_key=access_key, qr_code=qr_code),
            on_attempt=on_attempt,
        )
    except Exception:
        metadata["finished_at"] = _now()
        raise
    metadata["finished_at"] = _now()
    return {"metadata": metadata, "data": serialize_invoice(invoice)}
