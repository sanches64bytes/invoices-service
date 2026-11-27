from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag

from ..sp.parser import (
    AdditionalInfo,
    Address,
    Issuer,
    NFeIdentification,
    ParsedNFe,
    Product,
    Recipient,
    Totals,
    Transport,
)

RR_TIMEZONE = ZoneInfo("America/Boa_Vista")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def _numbers(value: str | None) -> str | None:
    value = _clean(value)
    return re.sub(r"\D", "", value) if value else None


def _decimal(value: str | None) -> Decimal | None:
    value = _clean(value)
    if not value:
        return None
    value = value.replace("R$", "").replace(".", "").replace(",", ".")
    value = re.sub(r"[^\d.-]", "", value)
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


def _field(root: Tag | BeautifulSoup, selector: str) -> str | None:
    node = root.select_one(selector)
    return _clean(node.get_text(" ", strip=True)) if node else None


def _meta(cupom: Tag) -> dict[str, str | None]:
    values = [
        _clean(node.get_text(" ", strip=True))
        for node in cupom.select(".gx-cupom-meta div strong")
    ]
    return {
        "number": values[0] if len(values) > 0 else None,
        "series": values[1] if len(values) > 1 else None,
        "issued_at": values[2] if len(values) > 2 else None,
    }


def _parse_datetime(value: str | None) -> datetime | None:
    value = _clean(value)
    if not value:
        return None
    try:
        return datetime.strptime(value, "%d/%m/%Y %H:%M:%S").replace(tzinfo=RR_TIMEZONE)
    except ValueError:
        return None


def _parse_issuer(cupom: Tag) -> Issuer:
    raw = _field(cupom, ".gx-cupom-emitente") or ""
    cnpj_match = re.search(r"CNPJ/CPF:\s*([\d./-]+)", raw)
    address = raw.split(cnpj_match.group(0), 1)[-1].strip() if cnpj_match else ""
    parts = [part.strip() for part in address.rsplit(" - ", 2)]
    return Issuer(
        legal_name=_field(cupom, ".gx-cupom-razao"),
        trade_name=None,
        cnpj=_numbers(cnpj_match.group(1)) if cnpj_match else None,
        state_registration=None,
        state_registration_st=None,
        municipal_registration=None,
        cnae=None,
        tax_regime_code=None,
        icms_taxable_event_city_code=None,
        address=Address(
            street=parts[0] if parts else None,
            district=parts[1] if len(parts) > 1 else None,
            zip_code=None,
            city=parts[2].split("/", 1)[0] if len(parts) > 2 else None,
            state="RR",
            country="Brasil",
            phone=None,
        ),
    )


def _parse_recipient(cupom: Tag) -> Recipient | None:
    raw = _field(cupom, ".gx-cupom-consumidor") or ""
    match = re.search(r"CPF/CNPJ:\s*([\d./-]+)", raw)
    if not match:
        return None
    document = _numbers(match.group(1))
    return Recipient(
        document=document or "",
        type_document="01" if len(document or "") == 11 else "02",
        name="Consumidor",
        state_registration_indicator=None,
        state_registration=None,
        suframa_registration=None,
        municipal_registration=None,
        email=None,
        address=None,
    )


def _parse_products(cupom: Tag) -> list[Product]:
    products: list[Product] = []
    for number, row in enumerate(cupom.select(".gx-cupom-itens tbody tr"), 1):
        cells = [_clean(cell.get_text(" ", strip=True)) for cell in row.find_all("td")]
        if len(cells) < 5 or not cells[1] or "Nenhum produto" in cells[1]:
            continue
        products.append(
            Product(
                number=number,
                description=cells[1],
                quantity=_decimal(cells[2]),
                commercial_unit=None,
                total_value=_decimal(cells[4]),
                product_code=None,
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
                commercial_unit_value=_decimal(cells[3]),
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


def parse_rr_nfce_html(
    page: BeautifulSoup, *, access_key: str, qr_code: str | None = None
) -> ParsedNFe:
    cupom = page.select_one(".gx-cupom")
    if cupom is None:
        raise ValueError("DANFE NFC-e de Roraima não encontrada.")
    key = _numbers(_field(cupom, ".gx-cupom-chave strong"))
    if key != access_key:
        raise ValueError("A chave retornada pela SEFAZ-RR não corresponde à consulta.")
    meta = _meta(cupom)
    summary = _field(cupom, ".gx-cupom-resumo") or ""
    total_match = re.search(r"VALOR TOTAL\s+R\$\s*([\d.,]+)", summary)
    return ParsedNFe(
        identification=NFeIdentification(
            access_key=key,
            model="65",
            series=meta["series"],
            number=meta["number"],
            issued_at=_parse_datetime(meta["issued_at"]),
            exit_entry_at=None,
            total_value=_decimal(total_match.group(1)) if total_match else None,
            process=None,
            process_version=None,
            emission_type=None,
            purpose=None,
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
            current_status=_field(cupom, ".gx-cupom-status"),
            authorization_environment="production",
            events=[],
        ),
        issuer=_parse_issuer(cupom),
        recipient=_parse_recipient(cupom),
        products=_parse_products(cupom),
        totals=Totals(
            icms_base_value=None,
            icms_value=None,
            icms_desonerated_value=None,
            fcp_uf_value=None,
            icms_interstate_destination_uf_total=None,
            icms_interstate_origin_uf_total=None,
            icms_st_base_value=None,
            icms_substitution_value=None,
            fcp_st_value=None,
            fcp_st_retained_value=None,
            icms_monophasic_own_taxed_quantity_total=None,
            icms_monophasic_own_value=None,
            icms_monophasic_with_retention_taxed_quantity_total=None,
            icms_monophasic_retention_value=None,
            icms_monophasic_previously_retained_taxed_quantity_total=None,
            icms_monophasic_previously_retained_value=None,
            products_value=None,
            freight_value=None,
            insurance_value=None,
            discount_value=None,
            ii_value=None,
            ipi_value=None,
            ipi_returned_value=None,
            pis_value=None,
            cofins_value=None,
            other_expenses_value=None,
            invoice_total_value=_decimal(total_match.group(1)) if total_match else None,
            approximate_tax_value=None,
            ibs_cbs_tax_base=None,
            ibs_state_deferral=None,
            ibs_state_tax_refund=None,
            ibs_state_value=None,
            ibs_municipal_deferral=None,
            ibs_municipal_tax_refund=None,
            ibs_municipal_value=None,
            ibs_total=None,
            ibs_presumed_credit=None,
            ibs_presumed_credit_suspensive_condition=None,
            cbs_deferral=None,
            cbs_tax_refund=None,
            cbs_total=None,
            cbs_presumed_credit=None,
            cbs_presumed_credit_suspensive_condition=None,
        ),
        transport=Transport(freight_modality=None),
        payments=[],
        additional_info=AdditionalInfo(
            print_format="DANFE NFC-e",
            qr_code=qr_code,
            nfce_url=None,
            complementary_info=_field(cupom, ".gx-cupom-adicional"),
            taxpayer_info=None,
            xslt_version=None,
        ),
        avulsa=None,
        consulted_at=datetime.now(RR_TIMEZONE),
    )
