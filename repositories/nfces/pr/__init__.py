"""SEFAZ-PR NFC-e integration."""

from .client import collect
from .parser import parse_pr_nfce_html

__all__ = ("collect", "parse_pr_nfce_html")
