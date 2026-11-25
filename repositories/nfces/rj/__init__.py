"""NFC-e repository for the official SEFAZ-RJ portal."""

from .client import collect
from .parser import parse_rj_nfce_html

__all__ = ("collect", "parse_rj_nfce_html")
