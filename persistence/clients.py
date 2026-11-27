from __future__ import annotations

import hashlib
import secrets
from urllib.parse import urlsplit

from sqlalchemy import select

from .database import SessionLocal
from .models import ClientRecord


def token_hash(token: str) -> str:
    if not token or not token.strip():
        raise ValueError("O token de autenticação não pode ser vazio.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_client_by_token(token: str) -> ClientRecord | None:
    digest = token_hash(token)
    with SessionLocal() as session:
        client = session.scalar(
            select(ClientRecord).where(ClientRecord.auth_token_hash == digest)
        )
        if client is None or not client.enabled:
            return None
        return client


def get_client_by_id(client_id: int) -> ClientRecord | None:
    with SessionLocal() as session:
        client = session.get(ClientRecord, client_id)
        if client is None or not client.enabled:
            return None
        return client


def save_webhook(
    *, client_id: int, webhook_url: str, webhook_token: str
) -> ClientRecord:
    if not webhook_url.strip():
        raise ValueError("A URL de webhook não pode ser vazia.")
    if not webhook_token.strip():
        raise ValueError("O token do webhook não pode ser vazio.")

    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            raise ValueError(f"Cliente não encontrado: {client_id}")
        client.webhook_url = webhook_url
        client.webhook_token = webhook_token
        client.enabled = True
        session.flush()
        return client


def validate_webhook_url(value: str) -> str:
    """Require an HTTPS endpoint without credentials in the URL."""

    url = value.strip()
    try:
        parsed = urlsplit(url)
        valid = (
            parsed.scheme == "https"
            and parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and (parsed.port is None or parsed.port > 0)
            and not any(character.isspace() for character in url)
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError("Informe uma URL HTTPS válida, sem credenciais embutidas.")
    return url


def configure_webhook(
    client_id: int, webhook_url: str, *, rotate_token: bool = False
) -> tuple[ClientRecord, str | None]:
    """Save a webhook and generate a token on creation or explicit rotation."""

    url = validate_webhook_url(webhook_url)
    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            raise ValueError(f"Cliente não encontrado: {client_id}")
        token = None
        if not client.webhook_url or not client.webhook_token or rotate_token:
            token = secrets.token_urlsafe(32)
            client.webhook_token = token
        client.webhook_url = url
        session.flush()
        return client, token


def create_client() -> tuple[ClientRecord, str]:
    """Create a client and return its raw token exactly once."""

    auth_token = secrets.token_urlsafe(32)
    digest = token_hash(auth_token)
    with SessionLocal.begin() as session:
        client = ClientRecord(
            auth_token_hash=digest,
        )
        session.add(client)
        session.flush()
        return client, auth_token


def rotate_auth_token(client_id: int) -> tuple[ClientRecord, str] | None:
    """Generate and persist a new authentication token for a client."""

    auth_token = secrets.token_urlsafe(32)
    digest = token_hash(auth_token)
    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            return None
        client.auth_token_hash = digest
        session.flush()
        return client, auth_token


def list_clients() -> list[ClientRecord]:
    with SessionLocal() as session:
        query = select(ClientRecord).order_by(ClientRecord.client_id)
        return list(session.scalars(query))


def update_client(
    client_id: int,
    *,
    enabled: bool | None = None,
    webhook_url: str | None = None,
    webhook_token: str | None = None,
) -> ClientRecord | None:
    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            return None
        if enabled is not None:
            client.enabled = enabled
        if webhook_url is not None:
            if not webhook_url.strip():
                raise ValueError("A URL de webhook não pode ser vazia.")
            client.webhook_url = webhook_url
        if webhook_token is not None:
            if not webhook_token.strip():
                raise ValueError("O token do webhook não pode ser vazio.")
            client.webhook_token = webhook_token
        session.flush()
        return client


def clear_webhook(client_id: int) -> bool:
    """Remove both webhook settings without changing the client's status."""

    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            return False
        client.webhook_url = None
        client.webhook_token = None
        return True


def delete_client(client_id: int) -> bool:
    with SessionLocal.begin() as session:
        client = session.get(ClientRecord, client_id)
        if client is None:
            return False
        session.delete(client)
        return True
