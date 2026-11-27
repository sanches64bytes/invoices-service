"""SEFIN-RO NFC-e integration."""

from .client import collect
from .parser import parse_ro_nfce_html

__all__ = ("collect", "parse_ro_nfce_html")
