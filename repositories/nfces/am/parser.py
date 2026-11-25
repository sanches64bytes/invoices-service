from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, parse_nfe_html


def parse_am_nfce_html(soup: BeautifulSoup) -> ParsedNFe:
    """Parse the detailed NFC-e HTML returned by SEFAZ-AM."""

    return parse_nfe_html(soup)
