from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from .database import SessionLocal
from .models import ConsultationRecord


@dataclass(slots=True)
class MetricBucket:
    total: int = 0
    successful: int = 0
    failed: int = 0

    @property
    def success_rate(self) -> float | None:
        return round(self.successful * 100 / self.total, 2) if self.total else None


@dataclass(slots=True)
class ConsultationHealthMetrics:
    total: int
    successful: int
    failed: int
    by_state: dict[str, MetricBucket]
    by_day: dict[date, MetricBucket]

    @property
    def success_rate(self) -> float | None:
        return round(self.successful * 100 / self.total, 2) if self.total else None


def consultation_health_metrics(days: int = 7) -> ConsultationHealthMetrics:
    """Aggregate terminal consultations for the requested calendar window."""

    today = datetime.now(UTC).date()
    first_day = today - timedelta(days=days - 1)
    start = datetime.combine(first_day, datetime.min.time())
    by_state: dict[str, MetricBucket] = defaultdict(MetricBucket)
    by_day = {
        first_day + timedelta(days=offset): MetricBucket() for offset in range(days)
    }

    with SessionLocal() as session:
        records = session.scalars(
            select(ConsultationRecord).where(ConsultationRecord.created_at >= start)
        ).all()

    total = successful = failed = 0
    for record in records:
        if record.status not in {"SUCCESS", "FAILURE"}:
            continue
        bucket = by_state[record.state]
        day_bucket = by_day[record.created_at.date()]
        for target in (bucket, day_bucket):
            target.total += 1
            if record.status == "SUCCESS":
                target.successful += 1
            else:
                target.failed += 1
        total += 1
        if record.status == "SUCCESS":
            successful += 1
        else:
            failed += 1

    return ConsultationHealthMetrics(
        total=total,
        successful=successful,
        failed=failed,
        by_state=dict(by_state),
        by_day=by_day,
    )
