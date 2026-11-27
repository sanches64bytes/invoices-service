"""SEFAZ-TO NFC-e integration."""

from .client import collect
from .parser import parse_to_nfce_xml

__all__ = ("collect", "parse_to_nfce_xml")
