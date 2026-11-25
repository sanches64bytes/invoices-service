"""NFC-e repository for the legacy SEFAZ-AC portal."""

from .client import collect
from .parser import parse_ac_nfce_html

__all__ = ("collect", "parse_ac_nfce_html")
