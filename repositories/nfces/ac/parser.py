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
    ProductTaxGroup,
    Recipient,
    Totals,
    Transport,
)

AC_TIMEZONE = ZoneInfo("America/Rio_Branco")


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
    if not value or value.lower() in {"-", "nan", "não informado"}:
        return None
    value = value.replace("R$", "").strip()
    if "," in value and "." in value:
        value = value.replace(".", "").replace(",", ".")
    elif "," in value:
        value = value.replace(",", ".")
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
    return parsed.replace(tzinfo=AC_TIMEZONE) if parsed.tzinfo is None else parsed


def _table(soup: BeautifulSoup, title: str) -> Tag | None:
    for table in soup.select("table.tabela"):
        head = table.select_one(".head")
        if head and title.lower() in head.get_text(" ", strip=True).lower():
            return table
    return None


def _pairs(table: Tag | None) -> dict[str, str]:
    result: dict[str, str] = {}
    if table is None:
        return result
    labels = table.select(".atributo")
    values = table.select(".valor")
    for label, value in zip(labels, values, strict=False):
        key = _clean(label.get_text(" ", strip=True))
        content = _clean(value.get_text(" ", strip=True))
        if key and content:
            result[key] = content
    return result


def _find_key(soup: BeautifulSoup, access_key: str) -> str:
    return access_key


def _parse_identification(soup: BeautifulSoup, access_key: str) -> NFeIdentification:
    data = _pairs(_table(soup, "Dados da NFC-e"))
    emission = _pairs(_table(soup, "Emissão"))
    situation = _table(soup, "Situação atual")
    status = (
        situation.select_one(".head").get_text(" ", strip=True) if situation else ""
    )
    return NFeIdentification(
        access_key=_find_key(soup, access_key),
        model=access_key[20:22],
        series=data.get("Série"),
        number=data.get("Número"),
        issued_at=_datetime(data.get("Data de emissão")),
        exit_entry_at=None,
        total_value=_decimal(data.get("Valor Total da Nota Fiscal")),
        process=emission.get("Processo"),
        process_version=emission.get("Versão do Processo"),
        emission_type=emission.get("Tipo de Emissão"),
        purpose=emission.get("Finalidade"),
        debit_note_type=None,
        credit_note_type=None,
        operation_nature=emission.get("Natureza da Operação"),
        intermediary_indicator=None,
        operation_type=emission.get("Tipo da Operação"),
        digest_value=emission.get("Digest Value da NFC-e"),
        delivery_forecast_at=None,
        city_code_taxable_event=None,
        city_code_taxable_event_ibs_cbs=None,
        government_entity_type=None,
        tax_rate_reduction_percentage_gov_purchases=None,
        government_entity_operation_type=None,
        current_status=status.replace("Situação atual:", "").strip() or None,
        authorization_environment="production",
        events=[],
    )


def _parse_issuer(soup: BeautifulSoup) -> Issuer:
    data = _pairs(_table(soup, "Dados do emitente"))
    return Issuer(
        legal_name=data.get("Nome / Razão Social"),
        trade_name=data.get("Nome Fantasia"),
        cnpj=_numbers(data.get("CNPJ")),
        state_registration=_numbers(data.get("Inscrição Estadual")),
        state_registration_st=None,
        municipal_registration=None,
        cnae=None,
        tax_regime_code=data.get("Código de Regime Tributário"),
        icms_taxable_event_city_code=data.get(
            "Município da Ocorrência do Fato Gerador do ICMS"
        ),
        address=Address(
            street=data.get("Endereço"),
            district=data.get("Bairro / Distrito"),
            zip_code=_numbers(data.get("CEP")),
            city=data.get("Município"),
            state=data.get("UF"),
            country=data.get("País"),
            phone=_numbers(data.get("Fone / Fax")),
        ),
    )


def _parse_recipient(soup: BeautifulSoup) -> Recipient | None:
    data = _pairs(_table(soup, "Dados do destinatário"))
    document = _numbers(data.get("CPF") or data.get("CNPJ"))
    if not document:
        return None
    return Recipient(
        document=document,
        type_document="01" if len(document) == 11 else "02",
        name=data.get("Nome/Razão Social"),
        state_registration_indicator=None,
        state_registration=_numbers(data.get("Inscrição Estadual")),
        suframa_registration=None,
        municipal_registration=None,
        email=None,
        address=Address(
            street=data.get("Endereço"),
            district=data.get("Bairro / Distrito"),
            zip_code=_numbers(data.get("CEP")),
            city=data.get("Município"),
            state=data.get("UF"),
            country=data.get("País"),
            phone=None,
        ),
    )


def _product_tables(soup: BeautifulSoup) -> list[Tag]:
    section = _table(soup, "Dados dos produtos e serviços")
    return section.select(".CollapsiblePanel") if section else []


def _parse_products(soup: BeautifulSoup) -> list[Product]:
    products: list[Product] = []
    for panel in _product_tables(soup):
        summary = panel.select_one(".tabela2")
        rows = summary.select("tr") if summary else []
        if len(rows) < 2:
            continue
        values = [
            _clean(cell.get_text(" ", strip=True)) for cell in rows[1].find_all("td")
        ]
        detail = _pairs(panel.select_one(".CollapsiblePanelContent table.tabela"))
        if len(values) < 5:
            continue
        products.append(
            Product(
                number=int(values[0]) if values[0] and values[0].isdigit() else None,
                description=values[1],
                quantity=_decimal(values[2]),
                commercial_unit=values[3],
                total_value=_decimal(values[4]),
                product_code=detail.get("Código do Produto"),
                ncm_code=detail.get("Código NCM"),
                cest_code=None,
                relevant_scale_indicator=None,
                manufacturer_cnpj=None,
                tax_benefit_code=None,
                tipi_ex_code=None,
                cfop=detail.get("CFOP"),
                other_expenses=_decimal(detail.get("Outras Despesas Acessórias")),
                discount_value=_decimal(detail.get("Valor do Desconto")),
                freight_value=_decimal(detail.get("Valor do Frete")),
                insurance_value=None,
                total_composition_indicator=True,
                commercial_ean=detail.get("CEAN"),
                tributary_ean=detail.get("CEANTrib"),
                tributary_unit=detail.get("Unidade Tributável"),
                commercial_quantity=_decimal(detail.get("Quantidade Comercial")),
                tributary_quantity=_decimal(detail.get("Quantidade Tributável")),
                commercial_unit_value=_decimal(
                    detail.get("Valor unitário de comercialização")
                ),
                tributary_unit_value=_decimal(
                    detail.get("Valor unitário de tributação")
                ),
                purchase_order_number=None,
                purchase_order_item=None,
                approximate_tax_value=None,
                fci_number=None,
                icms=ProductTaxGroup(
                    taxation=detail.get("Tributação do ICMS"),
                    base_value=_decimal(detail.get("Base de Cálculo do ICMS Normal")),
                    rate=_decimal(detail.get("Alíquota do ICMS Normal")),
                    value=_decimal(detail.get("Valor do ICMS Normal")),
                ),
                pis=None,
                cofins=None,
                ibs_cbs=None,
                additional_description=None,
                referenced_dfe_access_key=None,
                referenced_dfe_item_number=None,
            )
        )
    return products


def _parse_totals(soup: BeautifulSoup) -> Totals:
    data = _pairs(_table(soup, "Totais"))
    return Totals(
        icms_base_value=_decimal(data.get("Base de Cálculo ICMS")),
        icms_value=_decimal(data.get("Valor do ICMS")),
        icms_desonerated_value=None,
        fcp_uf_value=None,
        icms_interstate_destination_uf_total=None,
        icms_interstate_origin_uf_total=None,
        icms_st_base_value=_decimal(data.get("Base de Cálculo ICMS ST")),
        icms_substitution_value=_decimal(data.get("Valor ICMS Substituição")),
        fcp_st_value=None,
        fcp_st_retained_value=None,
        icms_monophasic_own_taxed_quantity_total=None,
        icms_monophasic_own_value=None,
        icms_monophasic_with_retention_taxed_quantity_total=None,
        icms_monophasic_retention_value=None,
        icms_monophasic_previously_retained_taxed_quantity_total=None,
        icms_monophasic_previously_retained_value=None,
        products_value=_decimal(data.get("Valor Total dos Produtos e Serviços")),
        freight_value=_decimal(data.get("Valor do Frete")),
        insurance_value=_decimal(data.get("Valor do Seguro")),
        discount_value=_decimal(data.get("Valor total dos descontos")),
        ii_value=_decimal(data.get("Valor Total do II")),
        ipi_value=_decimal(data.get("Valor Total do IPI")),
        ipi_returned_value=None,
        pis_value=_decimal(data.get("Valor do PIS")),
        cofins_value=_decimal(data.get("Valor da COFINS")),
        other_expenses_value=None,
        invoice_total_value=_decimal(data.get("Valor Total da NFe")),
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
    )


def _parse_payments(soup: BeautifulSoup) -> list[Payment]:
    table = _table(soup, "Dados de Cobrança")
    data = _pairs(table)
    if not data.get("Forma de Pagamento"):
        return []
    return [
        Payment(
            indicator=None,
            method=data.get("Forma de Pagamento"),
            method_description=None,
            amount=_decimal(data.get("Valor do Pagamento")),
            paid_at=None,
            transactional_cnpj=None,
            processing_state="AC",
            acquirer_cnpj=_numbers(data.get("CNPJ da Credenciadora")),
            card_integration_type=None,
            card_cnpj=None,
            card_brand=data.get("Bandeira da operadora"),
            authorization_code=data.get("Número de autorização"),
            beneficiary_cnpj=None,
            terminal_id=None,
            change_amount=None,
        )
    ]


def parse_ac_nfce_html(soup: BeautifulSoup, access_key: str) -> ParsedNFe:
    """Parse the detailed legacy SEFAZ-AC tabbed HTML."""

    additional = _pairs(_table(soup, "Informacões Adicionais"))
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
            qr_code=None,
            nfce_url=None,
            complementary_info=next(iter(additional.values()), None),
            taxpayer_info=next(iter(additional.values()), None),
            xslt_version=None,
        ),
        avulsa=None,
        consulted_at=datetime.now(AC_TIMEZONE),
    )
