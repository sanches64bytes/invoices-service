"""NFC-e repository for the official SEFAZ-AM portal."""

from .client import collect
from .parser import parse_am_nfce_html

__all__ = ("collect", "parse_am_nfce_html")
