from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..al.parser import parse_al_nfce_html
from ..sp.parser import ParsedNFe

MS_TIMEZONE = ZoneInfo("America/Campo_Grande")


def _ms_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=MS_TIMEZONE)


def parse_ms_nfce_html(page: BeautifulSoup, qr_code: str | None = None) -> ParsedNFe:
    """Parse the DANFE-like HTML returned by the MS QR endpoint."""

    # The browser capture contains the JavaScript-enhanced markup, while the
    # direct HTTP response leaves each information section as an ``<ul>``.
    # Normalize both forms to the structure shared by the AL parser.
    for section in page.select("#infos > div"):
        if section.find("div", class_="ui-collapsible-content") is None:
            content = section.find("ul")
            if content is not None:
                wrapper = page.new_tag("div", attrs={"class": "ui-collapsible-content"})
                content.replace_with(wrapper)
                wrapper.append(content)

    parsed = parse_al_nfce_html(page, qr_code=qr_code)
    identification = replace(
        parsed.identification,
        issued_at=_ms_datetime(parsed.identification.issued_at),
        events=[
            replace(event, authorized_at=_ms_datetime(event.authorized_at))
            for event in parsed.identification.events
        ],
    )
    payments = [replace(payment, processing_state="MS") for payment in parsed.payments]
    return replace(
        parsed,
        identification=identification,
        payments=payments,
        consulted_at=_ms_datetime(parsed.consulted_at),
    )
