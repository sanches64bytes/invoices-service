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
    Payment,
    Product,
    Recipient,
    Totals,
    Transport,
)

RJ_TIMEZONE = ZoneInfo("America/Sao_Paulo")


def parse_rj_nfce_html(soup: BeautifulSoup) -> ParsedNFe:
    """Normalize the mobile HTML returned by SEFAZ-RJ."""

    access_key = _text(soup.select_one(".chave"))
    access_key = re.sub(r"\D", "", access_key or "") or None
    issuer = _parse_issuer(soup)
    products = _parse_products(soup)
    payment = _parse_payment(soup)
    totals = _parse_totals(soup)
    info = _text(soup.select_one("#infos")) or ""
    issued_at = _date_time(_match(info, r"Emissão:\s*([^\-]+)"))
    protocol = _match(info, r"Protocolo de Autorização:\s*(\d+)")
    number = _match(info, r"Número:\s*(\d+)")
    series = _match(info, r"Série:\s*(\d+)")
    environment = "Produção" if "Ambiente de Produção" in info else None

    identification = NFeIdentification(
        access_key=access_key,
        model="65",
        series=series,
        number=number,
        issued_at=issued_at,
        exit_entry_at=None,
        total_value=totals.invoice_total_value,
        process=None,
        process_version=None,
        emission_type="Normal" if "EMISSÃO NORMAL" in info else None,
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
        current_status="Autorizada" if protocol else None,
        authorization_environment=environment,
        events=[],
    )
    identification.events = []

    return ParsedNFe(
        identification=identification,
        issuer=issuer,
        recipient=_parse_recipient(soup),
        products=products,
        totals=totals,
        transport=Transport(freight_modality=None),
        payments=[payment] if payment else [],
        additional_info=AdditionalInfo(
            print_format="DANFE NFC-e",
            qr_code=None,
            nfce_url=None,
            complementary_info=_contributor_info(soup),
            taxpayer_info=_contributor_info(soup),
            xslt_version=_match(info, r"Versão XSLT:\s*([\d.]+)"),
        ),
        avulsa=None,
        consulted_at=None,
    )


def _parse_issuer(soup: BeautifulSoup) -> Issuer:
    name = _text(soup.select_one(".txtTopo"))
    cnpj = _numbers(_text(soup.find("div", string=re.compile("CNPJ"))))
    address_nodes = soup.select(".txtCenter .text")
    address = _text(address_nodes[-1]) if address_nodes else ""
    parts = [part.strip() for part in re.split(r"\s*,\s*|\n", address) if part.strip()]
    if parts and parts[-1].upper() == "RJ":
        city = parts[-2] if len(parts) > 1 else None
        district = parts[-3] if len(parts) > 2 else None
        street = ", ".join(parts[:-3]) if len(parts) > 3 else address or None
    else:
        city = parts[-1] if parts else None
        district = parts[-2] if len(parts) > 1 else None
        street = ", ".join(parts[:-2]) if len(parts) > 2 else address or None
    return Issuer(
        legal_name=name,
        trade_name=None,
        cnpj=cnpj,
        state_registration=None,
        state_registration_st=None,
        municipal_registration=None,
        cnae=None,
        tax_regime_code=None,
        icms_taxable_event_city_code=None,
        address=Address(
            street=street,
            district=district,
            zip_code=None,
            city=city,
            state="RJ",
            country="Brasil",
            phone=None,
        ),
    )


def _parse_recipient(soup: BeautifulSoup) -> Recipient | None:
    consumer = next(
        (
            section
            for section in soup.select("#infos .ui-collapsible")
            if "Consumidor" in (_text(section) or "")
        ),
        None,
    )
    if not consumer:
        return None
    text = _text(consumer) or ""
    document = _numbers(_match(text, r"CPF:\s*([\d.-]+)"))
    name = _match(text, r"Nome:\s*(.+)")
    if not document:
        return None
    return Recipient(
        document=document,
        type_document="CPF",
        name=name,
        state_registration_indicator=None,
        state_registration=None,
        suframa_registration=None,
        municipal_registration=None,
        email=None,
        address=Address(None, None, None, None, None, None, None),
    )


def _parse_products(soup: BeautifulSoup) -> list[Product]:
    products = []
    for number, row in enumerate(soup.select("#tabResult tr[id^='Item']"), start=1):
        description = _text(row.select_one(".txtTit"))
        code = _match(_text(row.select_one(".RCod")) or "", r"Código:\s*([^\)]+)")
        quantity = _decimal(
            _match(_text(row.select_one(".Rqtd")) or "", r"Qtde.:\s*(.+)")
        )
        unit = _match(_text(row.select_one(".RUN")) or "", r"UN:\s*(.+)")
        unit_value = _decimal(
            _match(_text(row.select_one(".RvlUnit")) or "", r"Vl. Unit.:\s*(.+)")
        )
        total = _decimal(_text(row.select_one(".valor")))
        products.append(
            Product(
                number=number,
                description=description,
                quantity=quantity,
                commercial_unit=unit,
                total_value=total,
                product_code=code,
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
                tributary_unit=unit,
                commercial_quantity=quantity,
                tributary_quantity=quantity,
                commercial_unit_value=unit_value,
                tributary_unit_value=unit_value,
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


def _parse_payment(soup: BeautifulSoup) -> Payment | None:
    payment_row = soup.select_one("#linhaForma + #linhaTotal")
    if not payment_row:
        payment_row = next(
            (
                row
                for row in soup.select("#totalNota #linhaTotal")
                if row.select_one(".txtTitR")
            ),
            None,
        )
    if not payment_row:
        return None
    method = _text(payment_row.select_one("label"))
    amount = _decimal(_text(payment_row.select_one("span")))
    return Payment(
        indicator=None,
        method=method,
        method_description=method,
        amount=amount,
        paid_at=None,
        transactional_cnpj=None,
        processing_state=None,
        acquirer_cnpj=None,
        card_integration_type=None,
        card_cnpj=None,
        card_brand=None,
        authorization_code=None,
        beneficiary_cnpj=None,
        terminal_id=None,
        change_amount=None,
    )


def _parse_totals(soup: BeautifulSoup) -> Totals:
    values: dict[str, Decimal | None] = {}
    for row in soup.select('#totalNota [id="linhaTotal"]'):
        label = _text(row.select_one("label"))
        value = _decimal(_text(row.select_one("span")))
        if label:
            values[label.rstrip(":")] = value
    return Totals(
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
        invoice_total_value=values.get("Valor a pagar R$"),
        approximate_tax_value=values.get(
            "Informação dos Tributos Totais Incidentes (Lei Federal 12.741/2012) R$"
        ),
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
    )


def _contributor_info(soup: BeautifulSoup) -> str | None:
    for section in soup.select("#infos .ui-collapsible"):
        if "interesse do contribuinte" in (_text(section) or "").lower():
            return _text(section)
    return None


def _text(node: Tag | None) -> str | None:
    if node is None:
        return None
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip() or None


def _match(value: str, pattern: str) -> str | None:
    match = re.search(pattern, value, re.IGNORECASE)
    return match.group(1).strip() if match else None


def _numbers(value: str | None) -> str | None:
    digits = re.sub(r"\D", "", value or "")
    return digits or None


def _decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    normalized = re.sub(r"[^\d,.-]", "", value).replace(".", "").replace(",", ".")
    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def _date_time(value: str | None) -> datetime | None:
    if not value:
        return None
    value = value.replace(" às ", " ").strip()
    match = re.search(
        r"(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2}:\d{2})([-+]\d{2}:\d{2})?",
        value,
    )
    if not match:
        return None
    date_part, time_part, offset = match.groups()
    iso = f"{date_part[6:]}-{date_part[3:5]}-{date_part[:2]}T{time_part}{offset or ''}"
    try:
        parsed = datetime.fromisoformat(iso)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=RJ_TIMEZONE)
