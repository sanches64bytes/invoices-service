"""NFC-e repository for the official SEFAZ-AL portal."""

from .client import collect
from .parser import parse_al_nfce_html

__all__ = ("collect", "parse_al_nfce_html")
