"""SEFAZ-MS NFC-e integration."""

from .client import collect
from .parser import parse_ms_nfce_html

__all__ = ("collect", "parse_ms_nfce_html")
