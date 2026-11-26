"""SEFAZ-PE NFC-e integration."""

from .client import collect
from .parser import parse_pe_nfce_xml

__all__ = ("collect", "parse_pe_nfce_xml")
