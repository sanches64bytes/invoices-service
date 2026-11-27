"""SEFAZ-RR NFC-e integration."""

from .client import collect
from .parser import parse_rr_nfce_html

__all__ = ("collect", "parse_rr_nfce_html")
