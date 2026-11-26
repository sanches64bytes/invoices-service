from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..al.parser import parse_al_nfce_html
from ..sp.parser import ParsedNFe

PA_TIMEZONE = ZoneInfo("America/Belem")


def _pa_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value.replace(tzinfo=PA_TIMEZONE)


def parse_pa_nfce_html(page: BeautifulSoup, qr_code: str | None = None) -> ParsedNFe:
    """Parse the DANFE-like HTML returned by the PA QR endpoint."""

    # The API response uses ``<ul>`` directly, while the browser-enhanced
    # result wraps the same content in ``ui-collapsible-content``.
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
        issued_at=_pa_datetime(parsed.identification.issued_at),
        events=[
            replace(event, authorized_at=_pa_datetime(event.authorized_at))
            for event in parsed.identification.events
        ],
    )
    payments = [replace(payment, processing_state="PA") for payment in parsed.payments]
    return replace(
        parsed,
        identification=identification,
        payments=payments,
        consulted_at=_pa_datetime(parsed.consulted_at),
    )
