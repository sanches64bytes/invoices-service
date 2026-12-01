from datetime import UTC, datetime

from config.celery import app
from persistence import init_db
from persistence.consultations import (
    complete_consultation,
    create_consultation,
    fail_consultation,
    get_consultation,
    safe_update,
)
from repositories.nfces.support import STATE_BY_CODE, response_type_for_state
from services.captchaai import solve

from .nfce import NFCeQuery, consult_nfce, serialize_invoice
from .webhooks import dispatch_webhook


def _now() -> str:
    return datetime.now(UTC).isoformat()


@app.task(
    name="services.tasks.solve_captcha",
    bind=True,
    autoretry_for=(),
    acks_late=True,
)
def solve_captcha_task(
    task,
    kind: str,
    parameters: dict[str, str],
    proxy_parameters: dict[str, str] | None = None,
) -> dict[str, object] | None:
    """Solve one CAPTCHA in the dedicated, concurrency-limited queue."""

    task.update_state(state="STARTED")
    return solve(kind, parameters, proxy_parameters=proxy_parameters)


@app.task(
    name="services.tasks.solve_captcha_image",
    bind=True,
    autoretry_for=(),
    acks_late=True,
)
def solve_captcha_image_task(
    task,
    image: bytes,
    proxy_parameters: dict[str, str] | None = None,
) -> str | None:
    """Solve one image CAPTCHA in the dedicated CAPTCHA queue."""

    from services.captchaai import solve_image

    task.update_state(state="STARTED")
    return solve_image(image, proxy_parameters=proxy_parameters)


@app.task(bind=True, name="services.tasks.consult_nfce")
def consult_nfce_task(
    task,
    access_key: str,
    qr_code: str | None = None,
    submitted_at: str | None = None,
    client_id: int | None = None,
) -> dict[str, object]:
    """Execute an NFC-e consultation in a Celery worker."""

    request_headers = task.request.headers or {}
    submitted_at = submitted_at or request_headers.get("submitted_at")
    client_id = client_id or request_headers.get("client_id")
    if client_id is not None:
        client_id = int(client_id)
    init_db()
    state = STATE_BY_CODE.get(access_key[:2], access_key[:2])
    metadata: dict[str, object] = {
        "state": state,
        "response_type": response_type_for_state(state),
        "attempts": 0,
        "submitted_at": submitted_at or _now(),
        "started_at": _now(),
        "finished_at": None,
        "error_type": None,
        "error_message": None,
    }
    task_id = task.request.id
    if get_consultation(task_id) is None:
        create_consultation(
            task_id=task_id,
            client_id=client_id,
            access_key=access_key,
            qr_code=qr_code,
            state=str(metadata["state"]),
            submitted_at=str(metadata["submitted_at"]),
            response_type=str(metadata["response_type"]),
        )

    def on_attempt(attempt: int) -> None:
        metadata["attempts"] = attempt
        task.update_state(state="STARTED", meta=metadata)
        safe_update(
            task_id,
            {"status": "STARTED", "response_status": "processing", "attempts": attempt},
        )

    try:
        task.update_state(state="STARTED", meta=metadata)
        safe_update(
            task_id,
            {
                "status": "STARTED",
                "response_status": "processing",
                "started_at": metadata["started_at"],
            },
        )

        def on_partial(detail_error: Exception) -> None:
            metadata["response_type"] = "summary"
            metadata["error_type"] = type(detail_error).__name__
            metadata["error_message"] = str(detail_error)

        invoice = consult_nfce(
            NFCeQuery.from_values(access_key=access_key, qr_code=qr_code),
            on_attempt=on_attempt,
            on_partial=on_partial,
        )
    except Exception as exc:
        metadata["finished_at"] = _now()
        try:
            fail_consultation(task_id, metadata, exc)
        except Exception:
            safe_update(task_id, metadata)
        dispatch_webhook(
            client_id,
            {
                "schema_version": "1.0",
                "event": "consultation.failed",
                "task_id": task_id,
                "status": "failed",
                "state": metadata["state"],
                "response_type": metadata["response_type"],
                "attempts": metadata["attempts"],
                "submitted_at": metadata["submitted_at"],
                "started_at": metadata["started_at"],
                "finished_at": metadata["finished_at"],
                "error": {"type": type(exc).__name__, "message": str(exc)},
            },
        )
        raise
    metadata["finished_at"] = _now()
    data = serialize_invoice(invoice)
    complete_consultation(task_id, metadata, data)
    dispatch_webhook(
        client_id,
        {
            "schema_version": "1.0",
            "event": "consultation.completed",
            "task_id": task_id,
            "status": "completed",
            "state": metadata["state"],
            "response_type": metadata["response_type"],
            "attempts": metadata["attempts"],
            "submitted_at": metadata["submitted_at"],
            "started_at": metadata["started_at"],
            "finished_at": metadata["finished_at"],
            "result": data,
            "detail_error": (
                {
                    "type": metadata["error_type"],
                    "message": metadata["error_message"],
                }
                if metadata["error_type"]
                else None
            ),
        },
    )
    return {"metadata": metadata, "data": data}
