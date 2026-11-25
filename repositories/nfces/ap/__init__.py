"""NFC-e repository for the SEFAZ-AP SATE portal."""

from .client import collect
from .parser import parse_ap_nfce_html

__all__ = ("collect", "parse_ap_nfce_html")
