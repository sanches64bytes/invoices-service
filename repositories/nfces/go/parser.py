from __future__ import annotations

import ast

from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, parse_nfe_html


def _javascript_argument(source: str, marker: str) -> str:
    start = source.find(marker)
    if start < 0:
        raise ValueError("Conteúdo detalhado da SEFAZ-GO não encontrado.")
    position = start
    quoted: list[str] = []
    for _ in range(3):
        quote = source.find("'", position)
        if quote < 0:
            raise ValueError("HTML detalhado da SEFAZ-GO está incompleto.")
        end = quote + 1
        while True:
            end = source.find("'", end)
            if end < 0:
                raise ValueError("HTML detalhado da SEFAZ-GO está incompleto.")
            if source[end - 1] != "\\":
                break
            end += 1
        quoted.append(source[quote : end + 1])
        position = end + 1
    # The portal escapes HTML slashes as ``<\\/tag>``.  Normalize before
    # literal_eval so Python does not emit an invalid-escape warning.
    return ast.literal_eval(quoted[2].replace("\\/", "/"))


def parse_go_nfce_html(page: BeautifulSoup, access_key: str) -> ParsedNFe:
    """Extract the embedded XSLT HTML returned by the GO render endpoint."""

    html = _javascript_argument(page.decode(), "new XmlNFE(")
    parsed = parse_nfe_html(BeautifulSoup(html, "html.parser"))
    if parsed.identification.access_key != access_key:
        raise ValueError("A chave retornada pela SEFAZ-GO não corresponde à consulta.")
    return parsed
