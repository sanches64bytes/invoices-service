from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag
from dateutil import parser as date_parser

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

AL_TIMEZONE = ZoneInfo("America/Maceio")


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
    if not value or value.lower() in {"não se aplica", "nao se aplica", "-"}:
        return None
    value = value.replace("R$", "").replace(".", "").replace(",", ".")
    value = re.sub(r"[^\d.-]", "", value)
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


def _datetime(value: str | None) -> datetime | None:
    value = _clean(value)
    if not value:
        return None
    try:
        parsed = date_parser.parse(value, dayfirst=True)
    except TypeError, ValueError, OverflowError:
        return None
    return parsed.replace(tzinfo=AL_TIMEZONE) if parsed.tzinfo is None else parsed


def _text(root: Tag | BeautifulSoup | None, selector: str) -> str | None:
    node = root.select_one(selector) if root else None
    return _clean(node.get_text(" ", strip=True)) if node else None


def _section_text(soup: BeautifulSoup, title: str) -> str | None:
    for section in soup.select("#infos > div"):
        heading = _text(section, "h4")
        if heading and title.lower() in heading.lower():
            content = section.find("div", class_="ui-collapsible-content")
            return _clean(content.get_text(" ", strip=True) if content else "")
    return None


def _value(
    text: str | None, label: str, next_labels: tuple[str, ...] = ()
) -> str | None:
    if not text:
        return None
    boundary = "|".join(re.escape(item) for item in next_labels)
    suffix = rf"(?=\s+(?:{boundary})\s*:|$)" if boundary else r"$"
    match = re.search(rf"{re.escape(label)}\s*:\s*(.*?){suffix}", text)
    return _clean(match.group(1)) if match else None


def _key(soup: BeautifulSoup) -> str | None:
    return _numbers(_text(soup, ".chave"))


def _parse_identification(
    soup: BeautifulSoup, access_key: str | None = None
) -> NFeIdentification:
    key = _key(soup) or access_key
    general = _section_text(soup, "Informações gerais da Nota") or ""
    emission = _value(general, "Emissão", ("Protocolo de Autorização",))
    emission = emission.split(" - ", 1)[0] if emission else None
    return NFeIdentification(
        access_key=key,
        model=key[20:22] if key else "65",
        series=_value(general, "Série", ("Emissão",)),
        number=_value(general, "Número", ("Série",)),
        issued_at=_datetime(emission),
        exit_entry_at=None,
        total_value=_decimal(_total_values(soup).get("Valor a pagar R$")),
        process=None,
        process_version=None,
        emission_type=_value(general, "EMISSÃO"),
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
        current_status=_value(general, "EMISSÃO"),
        authorization_environment=(
            "production" if "produção" in general.lower() else "homologation"
        ),
        events=[],
    )


def _parse_issuer(soup: BeautifulSoup) -> Issuer:
    top = soup.select_one(".txtCenter")
    values = (
        [
            _clean(node.get_text(" ", strip=True))
            for node in top.find_all("div", recursive=False)
        ]
        if top
        else []
    )
    cnpj = _value(values[1] if len(values) > 1 else None, "CNPJ")
    address_text = values[2] if len(values) > 2 else None
    address_parts = [part.strip() for part in (address_text or "").split(",")]
    return Issuer(
        legal_name=values[0] if values else None,
        trade_name=None,
        cnpj=_numbers(cnpj),
        state_registration=None,
        state_registration_st=None,
        municipal_registration=None,
        cnae=None,
        tax_regime_code=None,
        icms_taxable_event_city_code=None,
        address=Address(
            street=address_parts[0] if address_parts else None,
            district=address_parts[3] if len(address_parts) > 3 else None,
            zip_code=None,
            city=address_parts[4] if len(address_parts) > 4 else None,
            state=address_parts[5] if len(address_parts) > 5 else "AL",
            country="Brasil",
            phone=None,
        ),
    )


def _parse_recipient(soup: BeautifulSoup) -> Recipient | None:
    text = _section_text(soup, "Consumidor")
    if not text:
        return None
    document = _numbers(
        _value(text, "CPF", ("Nome",)) or _value(text, "CNPJ", ("Nome",))
    )
    if not document:
        return None
    return Recipient(
        document=document,
        type_document="01" if len(document) == 11 else "02",
        name=_value(text, "Nome"),
        state_registration_indicator=None,
        state_registration=None,
        suframa_registration=None,
        municipal_registration=None,
        email=None,
        address=Address(None, None, None, None, "AL", "Brasil", None),
    )


def _parse_products(soup: BeautifulSoup) -> list[Product]:
    products = []
    for number, row in enumerate(soup.select("#tabResult tr"), 1):
        description = _text(row, ".txtTit")
        if not description:
            continue
        code = _text(row, ".RCod")
        quantity = _text(row, ".Rqtd")
        unit = _text(row, ".RUN")
        unit_value = _text(row, ".RvlUnit")
        total = _text(row, ".valor")
        products.append(
            Product(
                number=number,
                description=re.sub(r"\s*\(Código:.*", "", description),
                quantity=_decimal(quantity),
                commercial_unit=unit.replace("UN:", "").strip() if unit else None,
                total_value=_decimal(total),
                product_code=_numbers(code),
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
                commercial_quantity=_decimal(quantity),
                tributary_quantity=None,
                commercial_unit_value=_decimal(unit_value),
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


def _total_text(soup: BeautifulSoup) -> str:
    return _clean(soup.select_one("#totalNota").get_text(" ", strip=True)) or ""


def _total_values(soup: BeautifulSoup) -> dict[str, str]:
    result: dict[str, str] = {}
    for row in soup.select("#totalNota > div"):
        label = row.find("label")
        value = row.find("span")
        if label and value:
            key = _clean(label.get_text(" ", strip=True))
            key = key.rstrip(":") if key else key
            text = _clean(value.get_text(" ", strip=True))
            if key and text:
                result[key] = text
    return result


def _parse_totals(soup: BeautifulSoup) -> Totals:
    values = _total_values(soup)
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
        invoice_total_value=_decimal(values.get("Valor a pagar R$")),
        approximate_tax_value=_decimal(
            values.get(
                "Informação dos Tributos Totais Incidentes (Lei Federal 12.741/2012) R$"
            )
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


def _parse_payments(soup: BeautifulSoup) -> list[Payment]:
    method = None
    amount = None
    for row in soup.select("#totalNota > div"):
        label = row.find("label")
        value = row.find("span")
        if not label or not value:
            continue
        label_text = _clean(label.get_text(" ", strip=True))
        label_text = label_text.rstrip(":") if label_text else label_text
        if label_text and label_text not in {
            "Qtd. total de itens",
            "Valor a pagar R$",
            "Forma de pagamento",
            "Valor pago R$",
            "Troco",
        }:
            method = label_text.rstrip(":")
            amount = _decimal(value.get_text(" ", strip=True))
            break
    values = _total_values(soup)
    if not method:
        return []
    return [
        Payment(
            indicator=None,
            method=method,
            method_description=None,
            amount=amount,
            paid_at=None,
            transactional_cnpj=None,
            processing_state="AL",
            acquirer_cnpj=None,
            card_integration_type=None,
            card_cnpj=None,
            card_brand=None,
            authorization_code=None,
            beneficiary_cnpj=None,
            terminal_id=None,
            change_amount=_decimal(values.get("Troco")),
        )
    ]


def parse_al_nfce_html(
    soup: BeautifulSoup,
    access_key: str | None = None,
    qr_code: str | None = None,
) -> ParsedNFe:
    """Parse the DANFE-like HTML returned by SEFAZ-AL."""

    contributor_info = _section_text(soup, "Informações de interesse")
    return ParsedNFe(
        identification=_parse_identification(soup, access_key),
        issuer=_parse_issuer(soup),
        recipient=_parse_recipient(soup),
        products=_parse_products(soup),
        totals=_parse_totals(soup),
        transport=Transport(freight_modality=None),
        payments=_parse_payments(soup),
        additional_info=AdditionalInfo(
            print_format="NFC-e",
            qr_code=qr_code,
            nfce_url=None,
            complementary_info=contributor_info,
            taxpayer_info=contributor_info,
            xslt_version=_value(
                _section_text(soup, "Informações gerais da Nota"), "Versão XSLT"
            ),
        ),
        avulsa=None,
        consulted_at=datetime.now(AL_TIMEZONE),
    )
