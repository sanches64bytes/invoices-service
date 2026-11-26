from __future__ import annotations

import logging
from collections.abc import Mapping

import httpx

from persistence.clients import get_client_by_id

logger = logging.getLogger(__name__)


def dispatch_webhook(client_id: int | None, payload: Mapping[str, object]) -> None:
    """Send a terminal consultation event without changing task outcome."""

    if client_id is None:
        return
    try:
        client = get_client_by_id(client_id)
        if client is None or not client.webhook_url or not client.webhook_token:
            return
        response = httpx.post(
            client.webhook_url,
            json=dict(payload),
            headers={
                "Content-Type": "application/json",
                "User-Agent": "invoice-service-webhook/1.0",
                "X-Invoice-Service-Webhook-Token": client.webhook_token,
                "X-Invoice-Service-Event": str(payload["event"]),
            },
            timeout=15.0,
            follow_redirects=False,
        )
        response.raise_for_status()
        logger.info(
            "consultation.webhook_delivered task_id=%s event=%s status=%s",
            payload.get("task_id"),
            payload.get("event"),
            response.status_code,
        )
    except Exception:
        logger.exception(
            "consultation.webhook_failed task_id=%s event=%s",
            payload.get("task_id"),
            payload.get("event"),
        )
