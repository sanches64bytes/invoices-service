from __future__ import annotations

import re
from dataclasses import fields, replace
from decimal import Decimal, InvalidOperation

from bs4 import BeautifulSoup

from ..sp.parser import ParsedNFe, Payment, Product, parse_nfe_html


def parse_ce_nfce_html(page: BeautifulSoup) -> ParsedNFe:
    """Parse the complete CE JSF response into the shared NFC-e model."""

    return parse_nfe_html(page)


def _decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    normalized = value.replace(".", "").replace(",", ".")
    try:
        return Decimal(re.sub(r"[^\d.-]", "", normalized))
    except InvalidOperation:
        return None


def _empty_dataclass(model: type) -> object:
    return model(**{field.name: None for field in fields(model)})


def parse_ce_qr_summary(page: BeautifulSoup, access_key: str) -> ParsedNFe:
    """Parse the compact HTML returned by the CE QR Code endpoint."""

    parsed = parse_nfe_html(page)
    text = page.get_text(" ", strip=True)
    number_match = re.search(r"Número:\s*(\d+)", text)
    series_match = re.search(r"Série:\s*(\d+)", text)
    issuer_name = page.select_one(".txtTopo")
    issuer_cnpj = re.search(r"CNPJ:([\d./-]+)", text)
    identification = replace(
        parsed.identification,
        access_key=access_key,
        number=number_match.group(1) if number_match else None,
        series=series_match.group(1) if series_match else None,
    )
    issuer = replace(
        parsed.issuer,
        legal_name=issuer_name.get_text(" ", strip=True) if issuer_name else None,
        cnpj=(re.sub(r"\D", "", issuer_cnpj.group(1)) if issuer_cnpj else None),
    )

    products: list[Product] = []
    for index, row in enumerate(page.select("#tabResult tr"), start=1):
        description_node = row.select_one(".txtTit")
        total_node = row.select_one(".valor")
        if not description_node:
            continue
        description = description_node.get_text(" ", strip=True)
        code_node = row.select_one(".RCod")
        quantity_node = row.select_one(".Rqtd")
        unit_node = row.select_one(".RUN")
        unit_value_node = row.select_one(".RvlUnit")
        product = _empty_dataclass(Product)
        products.append(
            replace(
                product,
                number=index,
                description=re.sub(r"\s+", " ", description),
                product_code=(
                    re.sub(r"\D", "", code_node.get_text()) if code_node else None
                ),
                quantity=_decimal(quantity_node.get_text() if quantity_node else None),
                commercial_unit=(
                    unit_node.get_text(" ", strip=True).split(":", 1)[-1].strip()
                    if unit_node
                    else None
                ),
                commercial_unit_value=_decimal(
                    unit_value_node.get_text() if unit_value_node else None
                ),
                total_value=_decimal(total_node.get_text() if total_node else None),
            )
        )

    total_node = page.select_one("#totalNota .txtMax")
    total_value = _decimal(total_node.get_text() if total_node else None)
    identification = replace(identification, total_value=total_value)
    totals = replace(
        parsed.totals,
        invoice_total_value=total_value,
    )
    payment_method = page.select_one("#linhaForma")
    payments = parsed.payments
    if payment_method:
        payment = _empty_dataclass(Payment)
        payments = [
            replace(
                payment,
                method=payment_method.get_text(" ", strip=True),
                amount=totals.invoice_total_value,
            )
        ]
    return replace(
        parsed,
        identification=identification,
        issuer=issuer,
        products=products,
        totals=totals,
        payments=payments,
    )
