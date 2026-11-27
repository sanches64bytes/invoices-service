from datetime import UTC, datetime

from fastapi import APIRouter, Response, status
from kombu.exceptions import OperationalError
from pydantic import BaseModel, Field

from api.v1.nfce.schemas import SCHEMA_VERSION
from config.celery import app as celery_app
from persistence.metrics import consultation_health_metrics

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Health check response for the running API service."""

    schema_version: str = SCHEMA_VERSION
    status: str
    service: str
    generated_at: str
    period_days: int = 7
    total_consultations: int = 0
    successful_consultations: int = 0
    failed_consultations: int = 0
    success_rate: float | None = None
    failing_states: list[str] = Field(default_factory=list)
    states: list[dict[str, object]] = Field(default_factory=list)
    last_7_days: list[dict[str, object]] = Field(default_factory=list)


@router.get("/health", response_model=HealthResponse)
def health(response: Response) -> HealthResponse:
    metrics = consultation_health_metrics()
    try:
        with celery_app.connection_for_read(connect_timeout=1) as connection:
            connection.connect()
        queue_available = True
    except OSError, OperationalError:
        queue_available = False
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    states = [
        {
            "state": state,
            "total": bucket.total,
            "successful": bucket.successful,
            "failed": bucket.failed,
            "success_rate": bucket.success_rate,
        }
        for state, bucket in sorted(metrics.by_state.items())
    ]
    return HealthResponse(
        status="ok" if queue_available else "degraded",
        service="invoice-service",
        generated_at=datetime.now(UTC).isoformat(),
        total_consultations=metrics.total,
        successful_consultations=metrics.successful,
        failed_consultations=metrics.failed,
        success_rate=metrics.success_rate,
        failing_states=[state["state"] for state in states if state["failed"]],
        states=states,
        last_7_days=[
            {
                "date": day.isoformat(),
                "total": bucket.total,
                "successful": bucket.successful,
                "failed": bucket.failed,
                "success_rate": bucket.success_rate,
            }
            for day, bucket in metrics.by_day.items()
        ],
    )
