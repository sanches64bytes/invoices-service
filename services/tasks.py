import json
from datetime import UTC, datetime

from celery.exceptions import Retry
from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError

from config.celery import app
from persistence import init_db
from persistence.consultations import (
    complete_consultation,
    create_consultation,
    fail_consultation,
    get_consultation,
    public_error_code,
    public_error_message,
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


@app.task(
    bind=True,
    name="services.tasks.consult_nfce",
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(OperationalError, InterfaceError, TimeoutError),
    retry_backoff=True,
    retry_backoff_max=60,
    max_retries=None,
)
def consult_nfce_task(
    task,
    access_key: str,
    qr_code: str | None = None,
    submitted_at: str | None = None,
    client_id: int | None = None,
    completed_result: dict[str, object] | None = None,
    completed_metadata: dict[str, object] | None = None,
) -> dict[str, object]:
    """Execute an NFC-e consultation in a Celery worker."""

    request_headers = task.request.headers or {}
    submitted_at = submitted_at or request_headers.get("submitted_at")
    client_id = client_id or request_headers.get("client_id")
    if client_id is not None:
        client_id = int(client_id)
    state = STATE_BY_CODE.get(access_key[:2], access_key[:2])
    metadata: dict[str, object] = (
        completed_metadata.copy()
        if completed_metadata
        else {
            "state": state,
            "response_type": response_type_for_state(state),
            "attempts": 0,
            "submitted_at": submitted_at or _now(),
            "started_at": _now(),
            "finished_at": None,
            "error_type": None,
            "error_message": None,
        }
    )
    task_id = task.request.id

    def on_attempt(attempt: int) -> None:
        metadata["attempts"] = attempt
        task.update_state(state="STARTED", meta=metadata)
        safe_update(
            task_id,
            {"status": "STARTED", "response_status": "processing", "attempts": attempt},
        )

    try:
        init_db()
        record = get_consultation(task_id)
        if record is not None and record.status == "SUCCESS":
            return {
                "metadata": metadata,
                "data": json.loads(record.result_json) if record.result_json else {},
            }
        if record is None:
            create_consultation(
                task_id=task_id,
                client_id=client_id,
                access_key=access_key,
                qr_code=qr_code,
                state=str(metadata["state"]),
                submitted_at=str(metadata["submitted_at"]),
                response_type=str(metadata["response_type"]),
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

        if completed_result is None:

            def on_partial(detail_error: Exception) -> None:
                metadata["response_type"] = "summary"
                metadata["error_type"] = type(detail_error).__name__
                metadata["error_message"] = public_error_message(
                    type(detail_error).__name__
                )

            invoice = consult_nfce(
                NFCeQuery.from_values(access_key=access_key, qr_code=qr_code),
                on_attempt=on_attempt,
                on_partial=on_partial,
            )
            data = serialize_invoice(invoice)
            metadata["finished_at"] = _now()
        else:
            data = completed_result
        try:
            complete_consultation(task_id, metadata, data)
        except (OperationalError, InterfaceError, TimeoutError) as exc:
            retry_kwargs = {
                **(task.request.kwargs or {}),
                "completed_result": data,
                "completed_metadata": metadata,
            }
            raise task.retry(
                exc=exc,
                kwargs=retry_kwargs,
                countdown=min(60, 2 ** min(task.request.retries, 6)),
            ) from exc
    except OperationalError, InterfaceError, TimeoutError:
        raise
    except Retry:
        raise
    except Exception as exc:
        metadata["finished_at"] = _now()
        fail_consultation(task_id, metadata, exc)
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
                "error": {
                    "type": type(exc).__name__,
                    "code": public_error_code(type(exc).__name__),
                    "message": public_error_message(type(exc).__name__),
                },
            },
        )
        raise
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
                    "code": public_error_code(str(metadata["error_type"])),
                    "message": metadata["error_message"],
                }
                if metadata["error_type"]
                else None
            ),
        },
    )
    return {"metadata": metadata, "data": data}
