from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag

from ..al.parser import parse_al_nfce_html
from ..sp.parser import (
    AdditionalInfo,
    Address,
    Issuer,
    NFeIdentification,
    ParsedNFe,
    Product,
    Totals,
    Transport,
)

RS_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def _numbers(value: str | None) -> str | None:
    return re.sub(r"\D", "", value) if value else None


def _decimal(value: str | None) -> Decimal | None:
    value = _clean(value)
    if not value:
        return None
    value = value.replace("R$", "").replace(".", "").replace(",", ".")
    try:
        return Decimal(re.sub(r"[^\d.-]", "", value))
    except InvalidOperation:
        return None


def _value(root: Tag, label: str) -> str | None:
    for row in root.select("tr"):
        cells = row.find_all("td", recursive=False)
        for index, cell in enumerate(cells):
            text = _clean(cell.get_text(" ", strip=True)) or ""
            if label.lower() not in text.lower():
                continue
            if index + 1 < len(cells):
                return _clean(cells[index + 1].get_text(" ", strip=True))
            if len(cells) >= 2:
                return _clean(cells[-1].get_text(" ", strip=True))
    return None


def _date(value: str | None) -> datetime | None:
    value = _clean(value)
    if not value:
        return None
    match = re.search(r"\d{2}/\d{2}/\d{4} \d{2}:\d{2}:\d{2}", value)
    if not match:
        return None
    return datetime.strptime(match.group(), "%d/%m/%Y %H:%M:%S").replace(
        tzinfo=RS_TIMEZONE
    )


def _empty_totals(total: Decimal | None, discount: Decimal | None) -> Totals:
    fields = {field: None for field in Totals.__dataclass_fields__}
    fields.update(
        invoice_total_value=total,
        discount_value=discount,
    )
    return Totals(**fields)


def _parse_legacy(page: BeautifulSoup, access_key: str) -> ParsedNFe:
    root = page.select_one("#nfce")
    if root is None:
        raise ValueError("Consulta detalhada da NFC-e do RS não encontrada.")
    text = root.get_text(" ", strip=True)
    key_match = re.search(r"(?:CHAVE DE ACESSO)\s+([\d ]{44,})", text, re.I)
    returned_key = _numbers(key_match.group(1)) if key_match else None
    if returned_key != access_key:
        raise ValueError("A chave retornada pela SEFAZ-RS não corresponde à consulta.")
    issuer_text = root.select_one('.NFCCabecalho_SubTitulo[align="left"]')
    issuer_name = issuer_text.get_text(" ", strip=True) if issuer_text else None
    cnpj_match = re.search(r"CNPJ:\s*([\d./-]+)", text)
    item_rows = root.select("tr[id^='Item']")
    products = []
    for number, row in enumerate(item_rows, 1):
        cells = [_clean(cell.get_text(" ", strip=True)) for cell in row.find_all("td")]
        if len(cells) < 6:
            continue
        products.append(
            Product(
                number=number,
                description=cells[1],
                quantity=_decimal(cells[2]),
                commercial_unit=cells[3],
                total_value=_decimal(cells[5]),
                product_code=cells[0],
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
                commercial_quantity=_decimal(cells[2]),
                tributary_quantity=None,
                commercial_unit_value=_decimal(cells[4]),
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
    total = _decimal(_value(root, "Valor total R$"))
    discount = _decimal(_value(root, "Valor descontos R$"))
    number_match = re.search(
        r"NFC-e nº:\s*(\d+).*?Série:\s*(\d+).*?Data de Emissão:\s*([^\n]+)",
        text,
        re.I,
    )
    number = number_match.group(1) if number_match else None
    series = number_match.group(2) if number_match else None
    issued_at = _date(number_match.group(3)) if number_match else None
    return ParsedNFe(
        identification=NFeIdentification(
            access_key=access_key,
            model="65",
            series=series,
            number=number,
            issued_at=issued_at,
            exit_entry_at=None,
            total_value=total,
            process=None,
            process_version=None,
            emission_type="1",
            purpose="1",
            debit_note_type=None,
            credit_note_type=None,
            operation_nature=None,
            intermediary_indicator=None,
            operation_type=None,
            digest_value=None,
            delivery_forecast_at=None,
            city_code_taxable_event=None,
            city_code_taxable_event_ibs_cbs=None,
            government_entity_type=None,
            tax_rate_reduction_percentage_gov_purchases=None,
            government_entity_operation_type=None,
            current_status="AUTORIZADA",
            authorization_environment="production",
            events=[],
        ),
        issuer=Issuer(
            legal_name=issuer_name,
            trade_name=None,
            cnpj=_numbers(cnpj_match.group(1)) if cnpj_match else None,
            state_registration=None,
            state_registration_st=None,
            municipal_registration=None,
            cnae=None,
            tax_regime_code=None,
            icms_taxable_event_city_code=None,
            address=Address(None, None, None, None, "RS", "Brasil", None),
        ),
        recipient=None,
        products=products,
        totals=_empty_totals(total, discount),
        transport=Transport(freight_modality=None),
        payments=[],
        additional_info=AdditionalInfo(
            print_format="DANFE NFC-e",
            qr_code=None,
            nfce_url=None,
            complementary_info=None,
            taxpayer_info=None,
            xslt_version=None,
        ),
        avulsa=None,
        consulted_at=datetime.now(RS_TIMEZONE),
    )


def parse_rs_nfce_html(
    page: BeautifulSoup, *, access_key: str, qr_code: str | None = None
) -> ParsedNFe:
    if page.select_one("#nfce"):
        invoice = _parse_legacy(page, access_key)
    else:
        invoice = parse_al_nfce_html(page, qr_code=qr_code)
        if invoice.identification.access_key != access_key:
            raise ValueError(
                "A chave retornada pela SEFAZ-RS não corresponde à consulta."
            )
    invoice.additional_info.qr_code = qr_code
    return invoice
