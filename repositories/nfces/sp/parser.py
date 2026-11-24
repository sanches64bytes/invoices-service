from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from itertools import zip_longest
from typing import Any
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup, Tag
from dateutil import parser as date_parser

COMMERCIAL_UNITS = {
    "UN",
    "KG",
    "G",
    "L",
    "ML",
    "M",
    "M2",
    "M3",
    "CX",
    "PC",
    "PCT",
}
TAXABLE_UNITS = COMMERCIAL_UNITS

NFE_TIMEZONE = ZoneInfo("America/Sao_Paulo")


@dataclass(slots=True)
class NFeEvent:
    name: str | None
    protocol: str | None
    authorized_at: datetime | None
    included_at: datetime | None


@dataclass(slots=True)
class NFeIdentification:
    access_key: str | None
    model: str | None
    series: str | None
    number: str | None
    issued_at: datetime | None
    exit_entry_at: datetime | None
    total_value: Decimal | None
    process: str | None
    process_version: str | None
    emission_type: str | None
    purpose: str | None
    debit_note_type: str | None
    credit_note_type: str | None
    operation_nature: str | None
    intermediary_indicator: str | None
    operation_type: str | None
    digest_value: str | None
    delivery_forecast_at: datetime | None
    city_code_taxable_event: str | None
    city_code_taxable_event_ibs_cbs: str | None
    government_entity_type: str | None
    tax_rate_reduction_percentage_gov_purchases: Decimal | None
    government_entity_operation_type: str | None
    current_status: str | None
    authorization_environment: str | None
    events: list[NFeEvent] = field(default_factory=list)


@dataclass(slots=True)
class Address:
    street: str | None
    district: str | None
    zip_code: str | None
    city: str | None
    state: str | None
    country: str | None
    phone: str | None


@dataclass(slots=True)
class Issuer:
    legal_name: str | None
    trade_name: str | None
    cnpj: str | None
    state_registration: str | None
    state_registration_st: str | None
    municipal_registration: str | None
    cnae: str | None
    tax_regime_code: str | None
    icms_taxable_event_city_code: str | None
    address: Address


@dataclass(slots=True)
class Recipient:
    document: str
    type_document: str
    name: str | None
    state_registration_indicator: str | None
    state_registration: str | None
    suframa_registration: str | None
    municipal_registration: str | None
    email: str | None
    address: Address


@dataclass(slots=True)
class ProductTaxGroup:
    cst: str | None = None
    origin: str | None = None
    taxation: str | None = None
    base_value: Decimal | None = None
    rate: Decimal | None = None
    value: Decimal | None = None
    extra: dict[str, Decimal | str | None] = field(default_factory=dict)


@dataclass(slots=True)
class ProductIBSCBS:
    cst: str | None = None
    tax_classification: str | None = None
    donation_operation: str | None = None
    base_value: Decimal | None = None
    ibs_state_rate: Decimal | None = None
    ibs_state_value: Decimal | None = None
    ibs_city_rate: Decimal | None = None
    ibs_city_value: Decimal | None = None
    ibs_value: Decimal | None = None
    cbs_rate: Decimal | None = None
    cbs_value: Decimal | None = None


@dataclass(slots=True)
class Product:
    number: int | None
    description: str | None
    quantity: Decimal | None
    commercial_unit: str | None
    total_value: Decimal | None

    product_code: str | None
    ncm_code: str | None
    cest_code: str | None
    relevant_scale_indicator: str | None
    manufacturer_cnpj: str | None
    tax_benefit_code: str | None
    tipi_ex_code: str | None
    cfop: str | None

    other_expenses: Decimal | None
    discount_value: Decimal | None
    freight_value: Decimal | None
    insurance_value: Decimal | None

    total_composition_indicator: bool | None
    commercial_ean: str | None
    tributary_ean: str | None
    tributary_unit: str | None
    commercial_quantity: Decimal | None
    tributary_quantity: Decimal | None
    commercial_unit_value: Decimal | None
    tributary_unit_value: Decimal | None

    purchase_order_number: str | None
    purchase_order_item: str | None
    approximate_tax_value: Decimal | None
    fci_number: str | None

    icms: ProductTaxGroup | None
    pis: ProductTaxGroup | None
    cofins: ProductTaxGroup | None
    ibs_cbs: ProductIBSCBS | None
    additional_description: str | None
    referenced_dfe_access_key: str | None
    referenced_dfe_item_number: int | None


@dataclass(slots=True)
class Totals:
    icms_base_value: Decimal | None
    icms_value: Decimal | None
    icms_desonerated_value: Decimal | None
    fcp_uf_value: Decimal | None
    icms_interstate_destination_uf_total: Decimal | None
    icms_interstate_origin_uf_total: Decimal | None
    icms_st_base_value: Decimal | None
    icms_substitution_value: Decimal | None
    fcp_st_value: Decimal | None
    fcp_st_retained_value: Decimal | None
    icms_monophasic_own_taxed_quantity_total: Decimal | None
    icms_monophasic_own_value: Decimal | None
    icms_monophasic_with_retention_taxed_quantity_total: Decimal | None
    icms_monophasic_retention_value: Decimal | None
    icms_monophasic_previously_retained_taxed_quantity_total: Decimal | None
    icms_monophasic_previously_retained_value: Decimal | None
    products_value: Decimal | None
    freight_value: Decimal | None
    insurance_value: Decimal | None
    discount_value: Decimal | None
    ii_value: Decimal | None
    ipi_value: Decimal | None
    ipi_returned_value: Decimal | None
    pis_value: Decimal | None
    cofins_value: Decimal | None
    other_expenses_value: Decimal | None
    invoice_total_value: Decimal | None
    approximate_tax_value: Decimal | None
    ibs_cbs_tax_base: Decimal | None
    ibs_state_deferral: Decimal | None
    ibs_state_tax_refund: Decimal | None
    ibs_state_value: Decimal | None
    ibs_municipal_deferral: Decimal | None
    ibs_municipal_tax_refund: Decimal | None
    ibs_municipal_value: Decimal | None
    ibs_total: Decimal | None
    ibs_presumed_credit: Decimal | None
    ibs_presumed_credit_suspensive_condition: Decimal | None
    cbs_deferral: Decimal | None
    cbs_tax_refund: Decimal | None
    cbs_total: Decimal | None
    cbs_presumed_credit: Decimal | None
    cbs_presumed_credit_suspensive_condition: Decimal | None


@dataclass(slots=True)
class Transport:
    freight_modality: str | None


@dataclass(slots=True)
class Payment:
    indicator: str | None
    method: str | None
    method_description: str | None

    amount: Decimal | None
    paid_at: date | None

    transactional_cnpj: str | None
    processing_state: str | None

    acquirer_cnpj: str | None

    card_integration_type: str | None
    card_cnpj: str | None
    card_brand: str | None
    authorization_code: str | None

    beneficiary_cnpj: str | None
    terminal_id: str | None

    change_amount: Decimal | None


@dataclass(slots=True)
class AdditionalInfo:
    print_format: str | None
    qr_code: str | None
    nfce_url: str | None
    complementary_info: str | None
    taxpayer_info: str | None
    xslt_version: str | None


@dataclass(slots=True)
class AvulsaInfo:
    cnpj: str
    tax_department: str | None
    employee_registration: str | None
    employee_name: str | None
    phone_or_fax: str | None
    state: str | None
    collection_document_number: str | None
    collection_document_total_value: Decimal | None
    collection_document_issued_at: datetime | None
    collection_document_paid_at: datetime | None


@dataclass(slots=True)
class ParsedNFe:
    identification: NFeIdentification
    issuer: Issuer
    recipient: Recipient | None
    products: list[Product]
    totals: Totals
    transport: Transport
    payments: list[Payment]
    additional_info: AdditionalInfo
    avulsa: AvulsaInfo | None
    consulted_at: datetime | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _normalize_unit(value: str | None, choices) -> str | None:
    """Keep known unit choices and normalize unknown provider-specific codes."""
    if value is None:
        return None

    normalized = (_clean(value) or "").upper()
    if not normalized:
        return None
    if normalized in choices:
        return normalized
    return re.sub(r"[^A-Za-z]", "", normalized) or None


def parse_nfe_html(soup: BeautifulSoup) -> ParsedNFe:

    return ParsedNFe(
        identification=_parse_identification(soup),
        issuer=_parse_issuer(soup),
        recipient=_parse_recipient(soup),
        products=_parse_products(soup),
        totals=_parse_totals(soup),
        transport=_parse_transport(soup),
        payments=_parse_payments(soup),
        additional_info=_parse_additional_info(soup),
        avulsa=_parse_avulsa(soup),
        consulted_at=_parse_consulted_at(soup),
    )


def _parse_identification(soup: BeautifulSoup) -> NFeIdentification:
    data = _pairs_from_section(soup, "NFe")

    return NFeIdentification(
        access_key=_find_access_key(soup),
        model=data.get("Modelo"),
        series=data.get("Série"),
        number=data.get("Número"),
        issued_at=_parse_datetime(data.get("Data de Emissão")),
        exit_entry_at=_parse_datetime(data.get("Data Saída/Entrada")),
        total_value=_decimal(data.get("Valor Total da Nota Fiscal")),
        process=_parse_choice(data.get("Processo")),
        process_version=data.get("Versão do Processo"),
        emission_type=_parse_choice(data.get("Tipo de Emissão")),
        purpose=_parse_choice(data.get("Finalidade")),
        debit_note_type=_parse_choice(data.get("Tipo de Nota de Débito")),
        credit_note_type=_parse_choice(data.get("Tipo de Nota de Crédito")),
        operation_nature=data.get("Natureza da Operação"),
        intermediary_indicator=data.get("Indicador de Intermediador/Marketplace"),
        operation_type=_parse_choice(data.get("Tipo da Operação")),
        digest_value=data.get("Digest Value da NF-e"),
        delivery_forecast_at=_parse_datetime(data.get("Data da previsão de entrega")),
        city_code_taxable_event=data.get(
            "Código do Município de Ocorrência do Fato Gerador"
        ),
        city_code_taxable_event_ibs_cbs=data.get(
            "Código do Município de Ocorrência do Fato Gerador do IBS / CBS"
        ),
        government_entity_type=_parse_choice(data.get("Tipo de ente governamental")),
        tax_rate_reduction_percentage_gov_purchases=_decimal(
            data.get("Percentual de redução de alíquota em compra governamental")
        ),
        government_entity_operation_type=_parse_choice(
            data.get("Tipo de operação com o ente governamental")
        ),
        current_status=_find_status(soup),
        authorization_environment=_find_authorization_environment(soup),
        events=_parse_events(soup),
    )


def _parse_issuer(soup: BeautifulSoup) -> Issuer:
    data = _pairs_from_section(soup, "Emitente")

    street = data.get("Endereço")
    return Issuer(
        legal_name=data.get("Nome / Razão Social"),
        trade_name=data.get("Nome Fantasia"),
        cnpj=_only_numbers(data.get("CNPJ")),
        state_registration=_only_numbers(data.get("Inscrição Estadual")),
        state_registration_st=data.get("Inscrição Estadual do Substituto Tributário"),
        municipal_registration=_only_numbers(data.get("Inscrição Municipal")),
        cnae=data.get("CNAE Fiscal"),
        tax_regime_code=_parse_choice(data.get("Código de Regime Tributário")),
        icms_taxable_event_city_code=data.get(
            "Município da Ocorrência do Fato Gerador do ICMS"
        ),
        address=Address(
            street=street,
            district=data.get("Bairro / Distrito"),
            zip_code=_only_numbers(data.get("CEP")),
            city=data.get("Município"),
            state=data.get("UF"),
            country=data.get("País"),
            phone=_only_numbers(data.get("Telefone")),
        )
        if street
        else None,
    )


def _parse_recipient(soup: BeautifulSoup) -> Recipient | None:
    data = _pairs_from_section(soup, "DestRem")

    document = None
    type_document = None

    unkown_document = data.get("CNPJ/CPF/Id. Estrangeiro")
    cpf_document = data.get("CPF")
    cnpj_document = data.get("CNPJ")
    foreign_id = data.get("Id. Estrangeiro")

    if cpf_document:
        type_document = "01"
        document = cpf_document
    elif cnpj_document:
        type_document = "02"
        document = cnpj_document
    elif foreign_id:
        type_document = "03"
        document = foreign_id
    elif unkown_document:
        type_document = "04"
        document = unkown_document

    if not document:
        return None

    address = Address(
        street=data.get("Endereço"),
        district=data.get("Bairro / Distrito"),
        zip_code=data.get("CEP"),
        city=data.get("Município"),
        state=data.get("UF"),
        country=data.get("País"),
        phone=data.get("Telefone"),
    )

    return Recipient(
        name=data.get("Nome / Razão Social"),
        document=_only_numbers(document),
        type_document=type_document,
        state_registration_indicator=_parse_choice(data.get("Indicador IE")),
        state_registration=_only_numbers(data.get("Inscrição Estadual")),
        suframa_registration=_only_numbers(data.get("Inscrição SUFRAMA")),
        municipal_registration=_only_numbers(data.get("IM")),
        email=data.get("E-mail"),
        address=address if address.street else None,
    )


def _parse_products(soup: BeautifulSoup) -> list[Product]:
    root = soup.select_one("#Prod")
    if not root:
        return []

    products: list[Product] = []

    for summary_table in root.select("table.toggle.box"):
        detail_table = _next_detail_table(summary_table)
        summary = _parse_product_summary(summary_table)
        detail = _pairs_from_root(detail_table)

        relevant_scale_indicator = _parse_choice(
            detail.get("Indicador de Escala Relevante")
        )
        relevant_scale_indicator = (
            relevant_scale_indicator == "S"
            if relevant_scale_indicator
            else relevant_scale_indicator
        )

        products.append(
            Product(
                number=_int(summary.get("number")),
                description=summary.get("description"),
                quantity=_decimal(summary.get("quantity")),
                commercial_unit=_normalize_unit(
                    summary.get("commercial_unit"),
                    COMMERCIAL_UNITS,
                ),
                total_value=_decimal(summary.get("total_value")),
                product_code=detail.get("Código do Produto"),
                ncm_code=detail.get("Código NCM"),
                cest_code=detail.get("Código CEST"),
                relevant_scale_indicator=relevant_scale_indicator,
                manufacturer_cnpj=_only_numbers(
                    detail.get("CNPJ do Fabricante da Mercadoria")
                ),
                tax_benefit_code=detail.get("Código de Benefício Fiscal na UF"),
                tipi_ex_code=detail.get("Código EX da TIPI"),
                cfop=detail.get("CFOP"),
                other_expenses=_decimal(detail.get("Outras Despesas Acessórias")),
                discount_value=_decimal(detail.get("Valor do Desconto")),
                freight_value=_decimal(detail.get("Valor Total do Frete")),
                insurance_value=_decimal(detail.get("Valor do Seguro")),
                total_composition_indicator=_parse_choice(
                    detail.get("Indicador de Composição do Valor Total da NF-e")
                ),
                commercial_ean=detail.get("Código EAN Comercial"),
                tributary_ean=detail.get("Código EAN Tributável"),
                tributary_unit=_normalize_unit(
                    detail.get("Unidade Tributável"),
                    TAXABLE_UNITS,
                ),
                commercial_quantity=_decimal(detail.get("Quantidade Comercial")),
                tributary_quantity=_decimal(detail.get("Quantidade Tributável")),
                commercial_unit_value=_decimal(
                    detail.get("Valor unitário de comercialização")
                ),
                tributary_unit_value=_decimal(
                    detail.get("Valor unitário de tributação")
                ),
                purchase_order_number=detail.get("Número do pedido de compra"),
                purchase_order_item=detail.get("Item do pedido de compra"),
                approximate_tax_value=_decimal(
                    detail.get("Valor Aproximado dos Tributos")
                ),
                fci_number=detail.get("Número da FCI"),
                icms=_parse_icms(detail),
                pis=_parse_tax_group(detail, "PIS"),
                cofins=_parse_tax_group(detail, "COFINS"),
                ibs_cbs=_parse_ibs_cbs(detail),
                additional_description=detail.get("Descrição"),
                referenced_dfe_access_key=detail.get(
                    "Chave de Acesso do DFe referenciado"
                ),
                referenced_dfe_item_number=_int(detail.get("Número do item")),
            )
        )

    return products


def _parse_totals(soup: BeautifulSoup) -> Totals:
    data = _pairs_from_section(soup, "Totais")

    return Totals(
        icms_base_value=_decimal(data.get("Base de Cálculo ICMS")),
        icms_value=_decimal(data.get("Valor do ICMS")),
        icms_desonerated_value=_decimal(data.get("Valor do ICMS Desonerado")),
        fcp_uf_value=_decimal(data.get("Valor Total do FCP")),
        icms_interstate_destination_uf_total=_decimal(
            data.get("Valor Total ICMS Interestadual UF Destino")
        ),
        icms_interstate_origin_uf_total=_decimal(
            data.get("Valor Total ICMS Interestadual UF Rem.")
        ),
        icms_st_base_value=_decimal(data.get("Base de Cálculo ICMS ST")),
        icms_substitution_value=_decimal(data.get("Valor ICMS Substituição")),
        fcp_st_value=_decimal(data.get("Valor Total do FCP retido por ST")),
        fcp_st_retained_value=_decimal(
            data.get("Valor Total do FCP retido anteriormente por ST")
        ),
        icms_monophasic_own_taxed_quantity_total=_decimal(
            data.get("Valor total da quantidade tributada do ICMS monofásico próprio")
        ),
        icms_monophasic_own_value=_decimal(
            data.get("Valor total do ICMS monofásico próprio")
        ),
        icms_monophasic_with_retention_taxed_quantity_total=_decimal(
            data.get(
                "Valor total da quantidade tributada do ICMS monofásico sujeito a "
                "retenção"
            )
        ),
        icms_monophasic_retention_value=_decimal(
            data.get("Valor total do ICMS monofásico sujeito a retenção")
        ),
        icms_monophasic_previously_retained_taxed_quantity_total=_decimal(
            data.get(
                "Valor total da quantidade tributada do ICMS monofásico retido "
                "anteriormente"
            )
        ),
        icms_monophasic_previously_retained_value=_decimal(
            data.get("Valor total do ICMS monofásico retido anteriormente")
        ),
        products_value=_decimal(data.get("Valor Total dos Produtos")),
        freight_value=_decimal(data.get("Valor do Frete")),
        insurance_value=_decimal(data.get("Valor do Seguro")),
        discount_value=_decimal(data.get("Valor Total dos Descontos")),
        ii_value=_decimal(data.get("Valor Total do II")),
        ipi_value=_decimal(data.get("Valor Total do IPI")),
        ipi_returned_value=_decimal(data.get("Valor Total do IPI Devolvido")),
        pis_value=_decimal(data.get("Valor do PIS")),
        cofins_value=_decimal(data.get("Valor da COFINS")),
        other_expenses_value=_decimal(data.get("Outras Despesas Acessórias")),
        invoice_total_value=_decimal(data.get("Valor Total da NFe")),
        approximate_tax_value=_decimal(data.get("Valor Aproximado dos Tributos")),
        ibs_cbs_tax_base=_decimal(data.get("Base de Cálculo do IBS e CBS")),
        ibs_state_deferral=_decimal(data.get("IBS Estadual – Diferimento")),
        ibs_state_tax_refund=_decimal(data.get("IBS Estadual – Devolução de Tributo")),
        ibs_state_value=_decimal(data.get("IBS Estadual – Valor do IBS")),
        ibs_municipal_deferral=_decimal(data.get("IBS Municipal – Diferimento")),
        ibs_municipal_tax_refund=_decimal(
            data.get("IBS Municipal – Devolução de Tributo")
        ),
        ibs_municipal_value=_decimal(data.get("IBS Municipal – Valor do IBS")),
        ibs_total=_decimal(data.get("IBS – Total")),
        ibs_presumed_credit=_decimal(data.get("Crédito Presumido – IBS")),
        ibs_presumed_credit_suspensive_condition=_decimal(
            data.get("Crédito Presumido Condição Suspensiva – IBS")
        ),
        cbs_deferral=_decimal(data.get("CBS – Diferimento")),
        cbs_tax_refund=_decimal(data.get("CBS – Devolução de Tributo")),
        cbs_total=_decimal(data.get("CBS – Valor Total")),
        cbs_presumed_credit=_decimal(data.get("CBS – Crédito Presumido")),
        cbs_presumed_credit_suspensive_condition=_decimal(
            data.get("CBS – Crédito Presumido Condição Suspensiva")
        ),
    )


def _parse_transport(soup: BeautifulSoup) -> Transport:
    data = _pairs_from_section(soup, "Transporte")
    return Transport(
        freight_modality=_parse_choice(data.get("Modalidade do Frete")),
    )


def _parse_payment_summary(table: Tag):
    tags = table.select("td span")
    return {
        "indicator": _clean(tags[0].get_text(" ", strip=True)) if tags[0] else None,
        "method": _clean(tags[1].get_text(" ", strip=True)) if tags[1] else None,
        "method_description": _clean(tags[2].get_text(" ", strip=True))
        if tags[2]
        else None,
    }


def _parse_payments(soup: BeautifulSoup) -> list[Payment]:
    cobranca = soup.select_one("#Cobranca")
    if not cobranca:
        return []

    payments: list[Payment] = []

    for summary_table in cobranca.select("table.toggle.box"):
        detail_table = _next_detail_table(summary_table)
        summary = _parse_payment_summary(summary_table)
        detail = _pairs_from_root(detail_table)

        if not summary:
            continue

        payments.append(
            Payment(
                indicator=_parse_choice(summary.get("indicator")),
                method=_parse_choice(summary.get("method")),
                method_description=_parse_choice(summary.get("method_description")),
                amount=_decimal(detail.get("Valor do Pagamento")),
                paid_at=_parse_date(detail.get("Data do Pagamento")),
                transactional_cnpj=_only_numbers(
                    detail.get("CNPJ transacional do pagamento")
                ),
                processing_state=detail.get("UF onde o pagamento foi processado"),
                acquirer_cnpj=_only_numbers(detail.get("CNPJ da Credenciadora")),
                card_integration_type=_parse_choice(
                    detail.get("Tipo de Integração Pagamento")
                ),
                card_cnpj=_only_numbers(detail.get("CNPJ da Credenciadora")),
                card_brand=_parse_choice(detail.get("Bandeira da operadora")),
                authorization_code=detail.get("Número de autorização"),
                beneficiary_cnpj=_only_numbers(
                    detail.get("CNPJ do beneficiário de pagamento")
                ),
                terminal_id=detail.get("Identificador do terminal de pagamento"),
                change_amount=_decimal(detail.get("Troco")),
            )
        )

    return payments


def _parse_additional_info(soup: BeautifulSoup) -> AdditionalInfo:
    data = _pairs_from_section(soup, "Inf")
    version_tag = soup.select_one("#Inf #Versao")

    return AdditionalInfo(
        print_format=_parse_choice(data.get("Formato de Impressão DANFE")),
        qr_code=data.get("QR-Code"),
        nfce_url=data.get("URL NFC-e"),
        complementary_info=data.get("Descrição"),
        taxpayer_info=data.get("Informações Adicionais de Interesse do Fisco"),
        xslt_version=(
            _clean(version_tag.get_text(" ", strip=True)) if version_tag else None
        ),
    )


def _parse_avulsa(soup: BeautifulSoup) -> AvulsaInfo | None:
    data = _pairs_from_section(soup, "Avulsa")
    cnpj = _only_numbers(data.get("CNPJ"))

    if not cnpj:
        return None

    return AvulsaInfo(
        cnpj=cnpj,
        tax_department=data.get("Repartição Fiscal do Emitente"),
        employee_registration=data.get("Matrícula do Funcionário"),
        employee_name=data.get("Nome do Funcionário"),
        phone_or_fax=data.get("Fone / Fax"),
        state=data.get("UF"),
        collection_document_number=data.get("Número do Documento Arrecadação"),
        collection_document_total_value=_decimal(
            data.get("Valor Total do Documento Arrecadação")
        ),
        collection_document_issued_at=_parse_datetime(
            data.get("Data de Emissão do Documento Arrecadação")
        ),
        collection_document_paid_at=_parse_datetime(
            data.get("Data do Pagamento do Documento Arrecadação")
        ),
    )


def _parse_events(soup: BeautifulSoup) -> list[NFeEvent]:
    root = soup.select_one("#NFe")
    if not root:
        return []

    events: list[NFeEvent] = []

    for fieldset in root.select("fieldset"):
        legend_text = (
            _clean(fieldset.legend.get_text(" ", strip=True)) if fieldset.legend else ""
        )
        if "Situação Atual" not in legend_text:
            continue

        rows = fieldset.select("table.box tr")
        for row in rows[1:]:
            cells = [_clean(td.get_text(" ", strip=True)) for td in row.find_all("td")]
            if len(cells) < 4:
                continue

            events.append(
                NFeEvent(
                    name=cells[0] or None,
                    protocol=cells[1] or None,
                    authorized_at=_parse_datetime(cells[2]),
                    included_at=_parse_datetime(cells[3]),
                )
            )

    return events


def _parse_icms(data: dict[str, str]) -> ProductTaxGroup | None:
    cst = _parse_choice(data.get("CST"))
    return ProductTaxGroup(
        cst=cst,
        origin=_parse_choice(data.get("Origem da Mercadoria")),
        taxation=_parse_choice(data.get("Tributação do ICMS")),
        base_value=_decimal(
            data.get("Base de Cálculo do ICMS Normal")
            or data.get("Valor da BC do ICMS ST retido")
            or data.get("Valor da base de cálculo efetiva")
        ),
        rate=_decimal(
            data.get("Alíquota do ICMS Normal")
            or data.get("Alíquota do ICMS efetiva")
            or data.get("Alíquota suportada pelo Consumidor Final")
        ),
        value=_decimal(
            data.get("Valor do ICMS Normal")
            or data.get("Valor do ICMS efetivo")
            or data.get("Valor do ICMS ST retido")
        ),
        extra={
            "bc_modality": data.get("Modalidade Definição da BC ICMS NORMAL"),
            "fcp_rate": _decimal(
                data.get("Percentual do Fundo de Combate à Pobreza (FCP)")
            ),
            "fcp_value": _decimal(
                data.get("Valor do Fundo de Combate à Pobreza (FCP)")
            ),
        },
    )


def _parse_tax_group(data: dict[str, str], group: str) -> ProductTaxGroup | None:
    # Como PIS e COFINS repetem os mesmos labels: CST, Base de Cálculo,
    # Alíquota e Valor, esse parser usa os campos encontrados no bloco.
    # Em HTMLs com ambos, a função _pairs_from_root numera duplicados.
    if group == "PIS":
        cst_key = "CST #2" if "CST #2" in data else "CST"
        base_key = "Base de Cálculo"
        rate_key = "Alíquota"
        value_key = "Valor"
    else:
        cst_key = "CST #3" if "CST #3" in data else "CST #2"
        base_key = "Base de Cálculo #2"
        rate_key = "Alíquota #2"
        value_key = "Valor #2"

    cst = _parse_choice(data.get(cst_key))
    if not cst:
        return None

    return ProductTaxGroup(
        cst=cst,
        base_value=_decimal(data.get(base_key)),
        rate=_decimal(data.get(rate_key)),
        value=_decimal(data.get(value_key)),
    )


def _parse_ibs_cbs(data: dict[str, str]) -> ProductIBSCBS | None:
    cst = _parse_choice(data.get("CST #2") or data.get("CST"))
    if not cst:
        return None

    return ProductIBSCBS(
        cst=cst,
        tax_classification=data.get("cClassTrib"),
        donation_operation=data.get("Operação de Doação"),
        base_value=_decimal(data.get("Valor da BC")),
        ibs_state_rate=_decimal(data.get("Aliquota do IBS da UF")),
        ibs_state_value=_decimal(data.get("Valor do IBS de competência das UF")),
        ibs_city_rate=_decimal(data.get("Aliquota do IBS do Município")),
        ibs_city_value=_decimal(data.get("Valor do IBS Municipal")),
        ibs_value=_decimal(data.get("Valor do IBS")),
        cbs_rate=_decimal(data.get("Aliquota da CBS")),
        cbs_value=_decimal(data.get("Valor da CBS")),
    )


def _pairs_from_section(soup: BeautifulSoup, section_id: str) -> dict[str, str]:
    section = soup.find(id=section_id)
    if not isinstance(section, Tag):
        return {}
    return _pairs_from_root(section)


def _pairs_from_root(root: Tag | None) -> dict[str, str | None]:
    if root is None:
        return {}

    result: dict[str, str | None] = {}

    labels = root.find_all("label")
    spans = root.find_all("span")

    for label, span in zip_longest(labels, spans):
        if label is None:
            break

        key = _clean(label.get_text(" ", strip=True))
        if not key:
            continue

        value = _clean(span.get_text(" ", strip=True)) if span else None

        _put_unique(result, key, value)

    return result


def _put_unique(data: dict[str, str], key: str, value: str) -> None:
    if key not in data:
        data[key] = value
        return

    index = 2
    while f"{key} #{index}" in data:
        index += 1

    data[f"{key} #{index}"] = value


def _parse_product_summary(table: Tag) -> dict[str, str | None]:
    def cell(class_name: str) -> str | None:
        tag = table.select_one(f"td.{class_name} span")
        return _clean(tag.get_text(" ", strip=True)) if tag else None

    return {
        "number": cell("fixo-prod-serv-numero"),
        "description": cell("fixo-prod-serv-descricao"),
        "quantity": cell("fixo-prod-serv-qtd"),
        "commercial_unit": cell("fixo-prod-serv-uc"),
        "total_value": cell("fixo-prod-serv-vb"),
    }


def _next_detail_table(table: Tag) -> Tag | None:
    current = table

    while True:
        current = current.find_next_sibling()
        if current is None:
            return None

        if not isinstance(current, Tag):
            continue

        classes = current.get("class", [])

        if "toggable" in classes:
            return current

        if "toggle" in classes:
            return None


def _find_access_key(soup: BeautifulSoup) -> str | None:
    text = soup.get_text(" ", strip=True)
    match = re.search(r"\b\d{44}\b", text)
    if match:
        return match.group(0)

    compact = re.sub(r"\D", "", text)
    match = re.search(r"\d{44}", compact)
    return match.group(0) if match else None


def _find_status(soup: BeautifulSoup) -> str | None:
    text = soup.get_text(" ", strip=True)
    match = re.search(r"Situação Atual:\s*([A-ZÁÉÍÓÚÂÊÔÃÕÇ ]+)", text)
    return _clean(match.group(1)) if match else None


def _find_authorization_environment(soup: BeautifulSoup) -> str | None:
    text = soup.get_text(" ", strip=True)
    match = re.search(r"Ambiente de autorização:\s*([^)]+)", text)
    return _clean(match.group(1)) if match else None


def _parse_consulted_at(soup: BeautifulSoup) -> datetime | None:
    tag = soup.select_one(".timestampConsulta")
    if not tag:
        return None

    text = _clean(tag.get_text(" ", strip=True))
    text = text.replace("Data/Hora:", "").strip()

    return _parse_datetime(text)


def _decimal(value: str | None) -> Decimal | None:
    value = _clean(value)
    if not value:
        return None

    value = value.replace(".", "").replace(",", ".")

    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _int(value: str | None) -> int | None:
    value = _clean(value)
    if not value:
        return None

    digits = re.sub(r"\D", "", value)
    return int(digits) if digits else None


def _parse_datetime(value: str | None) -> datetime | None:
    value = _clean(value)
    if not value:
        return None

    value = value.replace(" às ", " ")

    match = re.search(
        r"(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2}(?::\d{2})?)([-+]\d{2}:\d{2})?",
        value,
    )
    if not match:
        return None

    date_part, time_part, timezone_part = match.groups()

    if len(time_part) == 5:
        time_part += ":00"

    iso_value = (
        f"{date_part[6:10]}-{date_part[3:5]}-{date_part[0:2]}"
        f"T{time_part}{timezone_part or ''}"
    )

    try:
        parsed = datetime.fromisoformat(iso_value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=NFE_TIMEZONE)
        return parsed
    except ValueError:
        return None


def _parse_date(value: str | None) -> date | None:
    if not value:
        return value

    try:
        return date_parser.parse(value, dayfirst=True).date()
    except ValueError, TypeError:
        return None


def _parse_choice(value: str | None) -> str | None:
    if not value:
        return value

    value = value.strip().split("-")
    return value[0].strip()


def _clean(value: str | None) -> str | None:
    if not value:
        return None

    value = value.replace("\xa0", " ")
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def _only_numbers(value: str | None) -> str | None:
    if not value:
        return None

    return re.sub(r"\D", "", value)
