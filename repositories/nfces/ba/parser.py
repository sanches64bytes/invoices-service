from __future__ import annotations

from dataclasses import fields, is_dataclass, replace
from typing import Any

from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, parse_nfe_html


def _empty(value: Any) -> bool:
    return value is None or value == "" or value == []


def _merge_value(current: Any, incoming: Any) -> Any:
    if is_dataclass(current) and is_dataclass(incoming):
        values = {
            field.name: _merge_value(
                getattr(current, field.name), getattr(incoming, field.name)
            )
            for field in fields(current)
        }
        return replace(current, **values)
    if isinstance(current, list) and isinstance(incoming, list):
        if not current:
            return incoming
        if not incoming:
            return current
        merged = list(current)
        for index, value in enumerate(incoming):
            if index < len(merged):
                merged[index] = _merge_value(merged[index], value)
            else:
                merged.append(value)
        return merged
    return incoming if _empty(current) and not _empty(incoming) else current


def merge_pages(pages: list[BeautifulSoup]) -> ParsedNFe:
    if not pages:
        raise ValueError("O portal da SEFAZ-BA não retornou páginas detalhadas.")
    parsed = parse_nfe_html(pages[0])
    for page in pages[1:]:
        parsed = _merge_value(parsed, parse_nfe_html(page))
    return parsed
