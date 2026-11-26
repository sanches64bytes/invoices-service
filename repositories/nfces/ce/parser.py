from __future__ import annotations

from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, parse_nfe_html


def parse_ce_nfce_html(page: BeautifulSoup) -> ParsedNFe:
    """Parse the complete CE JSF response into the shared NFC-e model."""

    return parse_nfe_html(page)
