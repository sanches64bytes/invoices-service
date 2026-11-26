from celery import Celery
from fastapi import Header, HTTPException, status

from config.celery import app as celery_app
from persistence.clients import get_client_by_token
from persistence.models import ClientRecord


def get_celery_app() -> Celery:
    return celery_app


def get_authenticated_client(
    authorization: str | None = Header(default=None),
) -> ClientRecord:
    """Resolve a client from an ``Authorization: Bearer`` token."""

    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Envie o token no header Authorization como Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = authorization[7:].strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticação inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    client = get_client_by_token(token)
    if client is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticação inválido.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return client
