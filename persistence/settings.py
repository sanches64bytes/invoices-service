from __future__ import annotations

from sqlalchemy import select

from .database import SessionLocal
from .models import ServiceSetting

STATE_SETTING_KEYS = {
    "BA": "nfce.ba.enabled",
    "CE": "nfce.ce.enabled",
    "GO": "nfce.go.enabled",
    "MS": "nfce.ms.enabled",
    "PA": "nfce.pa.enabled",
    "PE": "nfce.pe.enabled",
    "PR": "nfce.pr.enabled",
    "RO": "nfce.ro.enabled",
    "RR": "nfce.rr.enabled",
    "RS": "nfce.rs.enabled",
    "TO": "nfce.to.enabled",
    "AC": "nfce.ac.enabled",
    "AL": "nfce.al.enabled",
    "AM": "nfce.am.enabled",
    "AP": "nfce.ap.enabled",
    "RJ": "nfce.rj.enabled",
    "SP": "nfce.sp.enabled",
}


def get_state_enabled(state: str) -> bool:
    """Read the enabled flag for a state from the settings table."""

    key = STATE_SETTING_KEYS.get(state.upper())
    if key is None:
        raise ValueError(f"UF não suportada: {state}")
    with SessionLocal() as session:
        setting = session.get(ServiceSetting, key)
    if setting is None:
        raise RuntimeError(f"Configuração ausente no banco: {key}")
    return setting.value.lower() == "true"


def set_state_enabled(state: str, enabled: bool) -> None:
    """Persist the enabled flag for a state."""

    key = STATE_SETTING_KEYS.get(state.upper())
    if key is None:
        raise ValueError(f"UF não suportada: {state}")
    with SessionLocal.begin() as session:
        setting = session.get(ServiceSetting, key)
        if setting is None:
            session.add(ServiceSetting(key=key, value=str(enabled).lower()))
        else:
            setting.value = str(enabled).lower()


def list_state_settings() -> dict[str, bool]:
    """Return persisted state flags keyed by UF."""

    with SessionLocal() as session:
        rows = session.scalars(
            select(ServiceSetting).where(
                ServiceSetting.key.in_(STATE_SETTING_KEYS.values())
            )
        ).all()
    by_key = {row.key: row.value.lower() == "true" for row in rows}
    return {
        state: by_key[key] for state, key in STATE_SETTING_KEYS.items() if key in by_key
    }
