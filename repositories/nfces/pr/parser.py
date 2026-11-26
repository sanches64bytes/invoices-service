from __future__ import annotations

import re
from dataclasses import replace
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

from ..al.parser import parse_al_nfce_html
from ..sp.parser import ParsedNFe, Product

PR_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _pr_datetime(value: datetime | None) -> datetime | None:
    return value.replace(tzinfo=PR_TIMEZONE) if value else None


def parse_pr_nfce_html(page: BeautifulSoup, qr_code: str | None = None) -> ParsedNFe:
    """Parse the DANFE HTML returned by the PR QR/key portals."""

    for section in page.select("#infos > div"):
        if section.find("div", class_="ui-collapsible-content") is None:
            content = section.find("ul")
            if content is not None:
                wrapper = page.new_tag("div", attrs={"class": "ui-collapsible-content"})
                content.replace_with(wrapper)
                wrapper.append(content)

    parsed = parse_al_nfce_html(page, qr_code=qr_code)
    if not parsed.products:
        parsed = replace(parsed, products=_summary_products(page))
    identification = replace(
        parsed.identification,
        issued_at=_pr_datetime(parsed.identification.issued_at),
        events=[
            replace(event, authorized_at=_pr_datetime(event.authorized_at))
            for event in parsed.identification.events
        ],
    )
    return replace(
        parsed,
        identification=identification,
        payments=[
            replace(payment, processing_state="PR") for payment in parsed.payments
        ],
        consulted_at=_pr_datetime(parsed.consulted_at),
    )


def _summary_decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value.replace(".", "").replace(",", "."))
    except InvalidOperation:
        return None


def _summary_products(page: BeautifulSoup) -> list[Product]:
    products: list[Product] = []
    for number, row in enumerate(page.select("#tabResult tr"), start=1):
        description = row.select_one(".txtTit2, .txtTit")
        if description is None:
            continue
        code_node = row.select_one(".RCod")
        code_match = re.search(r"\d+", code_node.get_text() if code_node else "")
        quantity = row.select_one(".Rqtd")
        unit = row.select_one(".RUN")
        unit_value = row.select_one(".RvlUnit")
        total = row.select_one(".valor")
        products.append(
            Product(
                number=number,
                description=description.get_text(" ", strip=True),
                quantity=_summary_decimal(
                    re.sub(r"^.*?:", "", quantity.get_text(" ", strip=True))
                    if quantity
                    else None
                ),
                commercial_unit=(
                    re.sub(r"^.*?:", "", unit.get_text(" ", strip=True)).strip()
                    if unit
                    else None
                ),
                total_value=_summary_decimal(total.get_text(" ", strip=True))
                if total
                else None,
                product_code=code_match.group(0) if code_match else None,
                ncm_code=None,
                cest_code=None,
                relevant_scale_indicator=None,
                manufacturer_cnpj=None,
                tax_benefit_code=None,
                tipi_ex_code=None,
                cfop=None,
                other_expenses=None,
                discount_value=None,
                freight_value=None,
                insurance_value=None,
                total_composition_indicator=None,
                commercial_ean=None,
                tributary_ean=None,
                tributary_unit=None,
                commercial_quantity=None,
                tributary_quantity=None,
                commercial_unit_value=_summary_decimal(
                    re.sub(r"^.*?:", "", unit_value.get_text(" ", strip=True))
                    if unit_value
                    else None
                ),
                tributary_unit_value=None,
                purchase_order_number=None,
                purchase_order_item=None,
                approximate_tax_value=None,
                fci_number=None,
                icms=None,
                pis=None,
                cofins=None,
                ibs_cbs=None,
                additional_description=None,
                referenced_dfe_access_key=None,
                referenced_dfe_item_number=None,
            )
        )
    return products
