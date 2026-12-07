from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.nfce import NFCeQuery

SCHEMA_VERSION = "1.0"


class StateSupport(BaseModel):
    """Capabilities of the NFC-e response for one Brazilian state."""

    state: str
    enabled: bool = Field(
        description="Whether this state currently accepts new consultation tasks."
    )
    document_version: str = Field(
        description="Version of the fiscal document layout supported by the state."
    )
    response_type: Literal["summary", "detailed"] = Field(
        description="Level of fiscal data returned by the state integration."
    )
    access_key_only: bool = Field(
        description="Whether a request containing only the access key works."
    )
    qr_code_only: bool = Field(
        description="Whether a request containing only the QR Code works."
    )
    access_key_and_qr_code: bool = Field(
        description="Whether a request containing both inputs works."
    )
    qr_code_status: Literal["unsupported", "summary", "detailed"] = Field(
        description=(
            "Information returned directly by the QR Code: unsupported, "
            "summary, or detailed."
        )
    )
    fallback_response_type: Literal["none", "summary"] = Field(
        description="Response type available if detailed extraction fails."
    )
    qr_code_validation_only: bool = Field(
        description="Whether the QR Code is used only to validate the invoice key."
    )
    qr_code_fallback: bool = Field(
        description="Whether the QR Code result can be used as a fallback response."
    )
    detailed_access_key_only: bool = Field(
        description="Whether detailed extraction requires the access key flow."
    )


class ModuleSupport(BaseModel):
    """Supported fiscal document module and its state-specific capabilities."""

    model_config = ConfigDict(frozen=True)

    module: str = Field(description="Internal module identifier.")
    document: str = Field(description="Human-readable fiscal document name.")
    states: list[str] = Field(description="States supported by this module.")
    state_support: list[StateSupport] = Field(
        description="Capabilities and document version for each supported state."
    )
    access_key: bool = Field(
        default=True, description="Whether consultation by access key is supported."
    )
    qr_code: bool = Field(
        default=True, description="Whether consultation input accepts a QR Code."
    )


class CapabilitiesResponse(BaseModel):
    """Response returned by ``GET /v1/nfces/capabilities``."""

    schema_version: str = Field(
        default=SCHEMA_VERSION,
        description="Version of this API response schema.",
    )
    modules: list[ModuleSupport] = Field(
        description="Fiscal modules and their supported states."
    )


class ConsultationRequest(BaseModel):
    """Input accepted when creating an asynchronous NFC-e consultation."""

    access_key: str | None = Field(
        default=None,
        description=(
            "44-digit NFC-e access key. Optional when it is present in qr_code."
        ),
    )
    qr_code: str | None = Field(
        default=None,
        description=(
            "Raw QR payload or public QR URL. Optional when access_key is sent."
        ),
    )

    @model_validator(mode="after")
    def validate_query(self) -> ConsultationRequest:
        query = NFCeQuery.from_values(
            access_key=self.access_key,
            qr_code=self.qr_code,
        )
        self.access_key = query.access_key
        self.qr_code = query.qr_code
        return self


class ConsultationQueuedResponse(BaseModel):
    """Response returned after a consultation is accepted by the queue."""

    schema_version: str = Field(
        default=SCHEMA_VERSION,
        description="Version of this API response schema.",
    )
    task_id: str = Field(description="Celery task identifier used for polling.")
    status: Literal["PENDING"] = Field(
        description="Celery status immediately after enqueueing."
    )
    state: str = Field(description="Brazilian state encoded in the access key.")
    status_url: str = Field(description="Relative URL used to poll the task.")
    response_status: Literal["queued"] = Field(
        default="queued", description="Normalized API status."
    )
    response_type: Literal["summary", "detailed"] = Field(
        default="detailed", description="Expected level of the fiscal response."
    )
    attempts: int = Field(
        default=0, ge=0, description="Number of extraction attempts executed."
    )
    submitted_at: str = Field(description="UTC timestamp when the task was queued.")


class ConsultationError(BaseModel):
    """Structured error returned when a consultation fails."""

    type: str = Field(description="Python/domain exception type.")
    code: Literal["invoice_not_found", "consultation_failed"] = Field(
        description="Stable error code for client-side handling."
    )
    message: str = Field(description="Human-readable failure description.")


class ConsultationStatusResponse(BaseModel):
    """Polling response for a queued NFC-e consultation.

    ``result`` is present only on ``SUCCESS`` and contains the normalized
    NFC-e document. ``error`` is present only on ``FAILURE``.
    """

    schema_version: str = Field(
        default=SCHEMA_VERSION,
        description="Version of this API response schema.",
    )
    task_id: str = Field(description="Celery task identifier.")
    status: Literal["PENDING", "STARTED", "RETRY", "SUCCESS", "FAILURE"] = Field(
        description="Raw Celery task status."
    )
    state: str | None = Field(
        default=None,
        description="Brazilian state encoded in the access key, when available.",
    )
    response_status: Literal[
        "queued", "processing", "retrying", "completed", "failed"
    ] = Field(description="Normalized API task status.")
    response_type: Literal["summary", "detailed"] | None = Field(
        default=None,
        description="Level of fiscal data returned or expected.",
    )
    attempts: int = Field(
        default=0, ge=0, description="Number of extraction attempts executed."
    )
    submitted_at: str | None = Field(
        default=None, description="UTC timestamp when the task was queued."
    )
    started_at: str | None = Field(
        default=None, description="UTC timestamp when extraction started."
    )
    finished_at: str | None = Field(
        default=None, description="UTC timestamp when extraction finished."
    )
    result: dict[str, object] | None = Field(
        default=None,
        description=(
            "Normalized NFC-e document. It may be detailed or summarized "
            "according to response_type."
        ),
    )
    error: ConsultationError | None = Field(
        default=None,
        description="Failure details. Present only when response_status is failed.",
    )
    detail_error: ConsultationError | None = Field(
        default=None,
        description=(
            "Detailed extraction error when a summarized QR Code response was "
            "successfully returned."
        ),
    )


class ConsultationListItem(ConsultationStatusResponse):
    """One consultation returned by the client task listing."""


class ConsultationListResponse(BaseModel):
    """Cursor-paginated consultations owned by the authenticated client."""

    schema_version: str = Field(
        default=SCHEMA_VERSION,
        description="Version of this API response schema.",
    )
    items: list[ConsultationListItem] = Field(
        description="Consultations ordered from newest to oldest."
    )
    next_cursor: str | None = Field(
        default=None,
        description="Opaque cursor for the next page, or null on the last page.",
    )
    has_more: bool = Field(description="Whether another page is available.")
