from typing import Annotated

from celery import Celery
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config.celery import app as celery_app
from persistence.clients import get_client_by_token
from persistence.models import ClientRecord

bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Token de autenticação gerado pelo CLI para o cliente.",
)


def get_celery_app() -> Celery:
    return celery_app


def get_authenticated_client(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> ClientRecord:
    """Resolve a client from an ``Authorization: Bearer`` token."""

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Envie o token no header Authorization como Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = credentials.credentials.strip()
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
