from fastapi import APIRouter
from pydantic import BaseModel

from api.v1.nfce.schemas import SCHEMA_VERSION

router = APIRouter(tags=["Health"])


class HealthResponse(BaseModel):
    """Health check response for the running API service."""

    schema_version: str = SCHEMA_VERSION
    status: str
    service: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", service="invoice-service")
