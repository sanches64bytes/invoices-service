from __future__ import annotations

from persistence.settings import get_state_enabled

STATE_BY_CODE = {
    "29": "BA",
    "23": "CE",
    "52": "GO",
    "50": "MS",
    "15": "PA",
    "26": "PE",
    "41": "PR",
    "11": "RO",
    "14": "RR",
    "43": "RS",
    "17": "TO",
    "12": "AC",
    "13": "AM",
    "16": "AP",
    "27": "AL",
    "33": "RJ",
    "35": "SP",
}

STATE_RESPONSE_TYPES = {"AL": "summary"}


class UnsupportedNFCeStateError(ValueError):
    """Raised when a key belongs to an unavailable NFC-e state."""


def state_for_access_key(access_key: str) -> str:
    """Validate and return the enabled state encoded in an access key."""

    if len(access_key) != 44 or not access_key.isdigit():
        raise ValueError("A chave de acesso deve conter 44 dígitos.")

    state_code = access_key[:2]
    state = STATE_BY_CODE.get(state_code)
    if state is None:
        raise UnsupportedNFCeStateError(
            f"A UF {state_code} não é suportada para NFC-e."
        )
    if not get_state_enabled(state):
        raise UnsupportedNFCeStateError(
            f"A consulta de NFC-e de {state} está temporariamente desativada."
        )
    return state


def available_states() -> tuple[str, ...]:
    """Return enabled UFs in stable code order."""

    return tuple(state for state in STATE_BY_CODE.values() if get_state_enabled(state))


def supported_states() -> tuple[str, ...]:
    """Return every implemented state, including disabled integrations."""

    return tuple(STATE_BY_CODE.values())


def response_type_for_state(state: str) -> str:
    """Return the highest level of data exposed by a state integration."""

    return STATE_RESPONSE_TYPES.get(state.upper(), "detailed")
