"""SEFAZ-RS NFC-e integration."""

from .client import collect
from .parser import parse_rs_nfce_html

__all__ = ("collect", "parse_rs_nfce_html")
