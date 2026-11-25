from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from repositories.nfces.proxy import ProxyConfig
from repositories.nfces.repository import NFCeRepositoryFactory
from repositories.nfces.sp import ParsedNFe

STATE_BY_ACCESS_KEY_PREFIX = {
    "16": "AP",
    "12": "AC",
    "27": "AL",
    "13": "AM",
    "33": "RJ",
    "35": "SP",
}


def state_from_access_key(access_key: str) -> str:
    """Return the Brazilian state encoded in the NFC-e access key."""

    try:
        return STATE_BY_ACCESS_KEY_PREFIX[access_key[:2]]
    except KeyError as exc:
        raise ValueError(f"UF não suportada: {access_key[:2]}") from exc


@dataclass(frozen=True, slots=True)
class NFCeQuery:
    """Input shared by the CLI, API and asynchronous workers."""

    access_key: str
    qr_code: str | None = None
    fallback: bool = False
    proxies: tuple[ProxyConfig, ...] = ()

    @classmethod
    def from_values(
        cls,
        access_key: str | None = None,
        qr_code: str | None = None,
        fallback: bool = False,
        proxies: tuple[ProxyConfig, ...] = (),
    ) -> NFCeQuery:
        normalized_qr_code = normalize_qr_code(qr_code) if qr_code is not None else None
        normalized_key = normalize_access_key(access_key or normalized_qr_code)
        if normalized_qr_code:
            qr_key = normalize_access_key(normalized_qr_code)
            if access_key and normalized_key != qr_key:
                raise ValueError(
                    "A chave de acesso não corresponde ao QR Code informado."
                )
        return cls(
            access_key=normalized_key,
            qr_code=normalized_qr_code,
            fallback=fallback,
            proxies=proxies,
        )


def extract_qr_code(value: str) -> str:
    """Accept either the raw QR payload or the public consultation URL."""

    value = value.strip()
    parsed = urlparse(value)
    if parsed.query:
        payload = parse_qs(parsed.query).get("p", [None])[0]
        if payload:
            return payload
    return value


def normalize_qr_code(value: str) -> str:
    """Extract and validate the structured NFC-e QR Code payload."""

    if not value or not value.strip():
        raise ValueError("O QR Code da NFC-e não pode ser vazio.")

    payload = extract_qr_code(value)
    fields = payload.split("|")
    if len(fields) < 5 or not re.fullmatch(r"\d{44}", fields[0]):
        raise ValueError(
            "O QR Code da NFC-e deve conter uma chave de 44 dígitos "
            "e os campos de consulta separados por '|'."
        )
    return payload


def normalize_access_key(value: str | None) -> str:
    if not value:
        raise ValueError("Informe a chave de acesso ou o QR Code da NFC-e.")

    match = re.search(r"(?<!\d)\d{44}(?!\d)", value)
    if not match:
        raise ValueError("A chave de acesso deve conter 44 dígitos.")
    return match.group(0)


def consult_nfce(
    query: NFCeQuery,
    on_attempt: Callable[[int], None] | None = None,
) -> ParsedNFe:
    """Consult and normalize an NFC-e through the state repository."""

    repository = NFCeRepositoryFactory.for_access_key(query.access_key, query.proxies)
    return repository.collect(
        query.access_key,
        query.qr_code,
        query.fallback,
        query.proxies,
        on_attempt,
    )


def serialize_invoice(invoice: ParsedNFe) -> dict[str, object]:
    """Convert the domain result to JSON-safe data for APIs and Celery."""

    return json.loads(json.dumps(invoice.to_dict(), default=_json_default))


def _json_default(value: object) -> str:
    if hasattr(value, "isoformat"):
        return value.isoformat()
    return str(value)
