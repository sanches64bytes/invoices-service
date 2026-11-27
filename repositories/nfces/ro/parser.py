from __future__ import annotations

from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, parse_nfe_html


def parse_ro_nfce_html(
    page: BeautifulSoup,
    *,
    access_key: str,
    qr_code: str | None = None,
) -> ParsedNFe:
    """Parse the DANFE-like HTML returned by the SEFIN-RO portal.

    RO uses the same label/span DANFE layout as the generic NF-e renderer,
    while keeping its own consultation endpoints. The state adapter remains
    separate so transport and validation rules are not coupled to another UF.
    """

    invoice = parse_nfe_html(page)
    returned_key = invoice.identification.access_key
    if returned_key != access_key:
        raise ValueError("A chave retornada pela SEFIN-RO não corresponde à consulta.")
    if qr_code:
        invoice.additional_info.qr_code = qr_code
    return invoice
