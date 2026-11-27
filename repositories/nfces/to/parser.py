from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from ..pe.parser import parse_pe_nfce_xml
from ..sp.parser import ParsedNFe

TO_TIMEZONE = ZoneInfo("America/Araguaina")


def parse_to_nfce_xml(
    content: bytes, access_key: str, qr_code: str | None = None
) -> ParsedNFe:
    """Parse the standard nfeProc XML returned by the SEFAZ-TO API."""

    invoice = parse_pe_nfce_xml(content, access_key, qr_code)
    payments = [replace(payment, processing_state="TO") for payment in invoice.payments]
    return replace(
        invoice,
        payments=payments,
        consulted_at=datetime.now(TO_TIMEZONE),
    )
