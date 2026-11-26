"""SEFAZ-PA NFC-e integration."""

from .client import collect
from .parser import parse_pa_nfce_html

__all__ = ("collect", "parse_pa_nfce_html")
