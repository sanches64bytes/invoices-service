"""Persisted system proxy pool and consultation-level rotation."""

from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy import Integer, cast, select, update
from sqlalchemy.exc import IntegrityError

from repositories.nfces.proxy import ProxyConfig

from .database import SessionLocal
from .models import ProxyRecord, ServiceSetting

CURSOR_KEY = "nfce.proxy.next"


def display_proxy_url(url: str) -> str:
    """Show a destination without exposing proxy credentials."""

    parsed = urlparse(url)
    host = parsed.netloc.rsplit("@", 1)[-1]
    suffix = " (autenticado)" if parsed.username is not None else ""
    return f"{parsed.scheme}://{host}{suffix}"


def validate_proxy_url(url: str) -> str:
    value = url.strip()
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(
            "A URL do proxy não pode conter espaços ou caracteres de controle."
        )
    ProxyConfig.from_url(value)
    parsed = urlparse(value)
    if parsed.path not in {"", "/"} or parsed.query or parsed.fragment:
        raise ValueError("O proxy deve conter apenas esquema, host e porta.")
    return value


def list_proxies() -> list[ProxyRecord]:
    with SessionLocal() as session:
        return list(session.scalars(select(ProxyRecord).order_by(ProxyRecord.proxy_id)))


def add_proxy(url: str) -> ProxyRecord:
    value = validate_proxy_url(url)
    try:
        with SessionLocal.begin() as session:
            proxy = ProxyRecord(url=value, enabled=True)
            session.add(proxy)
            session.flush()
    except IntegrityError as exc:
        raise ValueError("Este proxy já está cadastrado.") from exc
    return proxy


def edit_proxy(proxy_id: int, url: str) -> ProxyRecord | None:
    value = validate_proxy_url(url)
    try:
        with SessionLocal.begin() as session:
            proxy = session.get(ProxyRecord, proxy_id)
            if proxy is not None:
                proxy.url = value
    except IntegrityError as exc:
        raise ValueError("Este proxy já está cadastrado.") from exc
    return proxy


def set_proxy_enabled(proxy_id: int, enabled: bool) -> ProxyRecord | None:
    with SessionLocal.begin() as session:
        proxy = session.get(ProxyRecord, proxy_id)
        if proxy is not None:
            proxy.enabled = enabled
    return proxy


def delete_proxy(proxy_id: int) -> bool:
    with SessionLocal.begin() as session:
        proxy = session.get(ProxyRecord, proxy_id)
        if proxy is None:
            return False
        session.delete(proxy)
    return True


def rotating_proxies() -> tuple[ProxyConfig, ...]:
    """Advance one shared cursor and return active proxies in retry order."""

    with SessionLocal.begin() as session:
        next_value = session.scalar(
            update(ServiceSetting)
            .where(ServiceSetting.key == CURSOR_KEY)
            .values(value=cast(ServiceSetting.value, Integer) + 1)
            .returning(ServiceSetting.value)
        )
        if next_value is None:
            raise RuntimeError("Configuração de rotação de proxies ausente.")
        rows = list(
            session.scalars(
                select(ProxyRecord)
                .where(ProxyRecord.enabled.is_(True))
                .order_by(ProxyRecord.proxy_id)
            )
        )
        if not rows:
            return ()
        start = (int(next_value) - 1) % len(rows)
        ordered = rows[start:] + rows[:start]
        return tuple(ProxyConfig.from_url(row.url) for row in ordered)
