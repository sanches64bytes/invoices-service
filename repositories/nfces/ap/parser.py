from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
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

AP_TIMEZONE = ZoneInfo("America/Belem")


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
    value = value.replace(".", "").replace(",", ".") if "," in value else value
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
    return parsed.replace(tzinfo=AP_TIMEZONE) if parsed.tzinfo is None else parsed


def _values(soup: BeautifulSoup, name: str) -> list[str]:
    return [
        value
        for node in soup.find_all(attrs={"name": name})
        if (value := _clean(node.get("value"))) is not None
    ]


def _field(soup: BeautifulSoup, name: str, default: str | None = None) -> str | None:
    values = _values(soup, name)
    return values[0] if values else default


def _parse_identification(soup: BeautifulSoup, access_key: str) -> NFeIdentification:
    status = _field(soup, "edtSituacao")
    return NFeIdentification(
        access_key=access_key,
        model=_field(soup, "edtModelo"),
        series=_field(soup, "edtSerie"),
        number=_field(soup, "edtNumero"),
        issued_at=_datetime(_field(soup, "edtDEmis")),
        exit_entry_at=None,
        total_value=_decimal(_field(soup, "edtVNF")),
        process=_field(soup, "edtProcesso"),
        process_version=_field(soup, "edtVerProc"),
        emission_type=_field(soup, "edtTpEmis"),
        purpose=_field(soup, "edtFinalidade"),
        debit_note_type=None,
        credit_note_type=None,
        operation_nature=_field(soup, "edtNatOp"),
        intermediary_indicator=None,
        operation_type=_field(soup, "edtTpOp"),
        digest_value=_field(soup, "edtDigestValue"),
        delivery_forecast_at=None,
        city_code_taxable_event=None,
        city_code_taxable_event_ibs_cbs=None,
        government_entity_type=None,
        tax_rate_reduction_percentage_gov_purchases=None,
        government_entity_operation_type=None,
        current_status=status,
        authorization_environment="production",
        events=[],
    )


def _parse_issuer(soup: BeautifulSoup) -> Issuer:
    return Issuer(
        legal_name=_field(soup, "edtNomeEmi"),
        trade_name=None,
        cnpj=_numbers(_field(soup, "edtDocumentoEmi")),
        state_registration=_numbers(_field(soup, "edtIEEmi")),
        state_registration_st=None,
        municipal_registration=None,
        cnae=None,
        tax_regime_code=None,
        icms_taxable_event_city_code=_field(soup, "edtCodCidadeEmi"),
        address=Address(
            street=_field(soup, "edtEndEmi"),
            district=_field(soup, "edtBairroEmi"),
            zip_code=_numbers(_field(soup, "edtCEPEmi")),
            city=_field(soup, "edtCidadeEmi"),
            state=_field(soup, "edtUFEmi"),
            country=_field(soup, "edtPaisEmi"),
            phone=_numbers(_field(soup, "edtFoneEmi")),
        ),
    )


def _parse_recipient(soup: BeautifulSoup) -> Recipient | None:
    document = _numbers(_field(soup, "edtDocumentoDest"))
    if not document:
        return None
    return Recipient(
        document=document,
        type_document="01" if len(document) == 11 else "02",
        name=_field(soup, "edtNomeDest"),
        state_registration_indicator=None,
        state_registration=_numbers(_field(soup, "edtIEDest")),
        suframa_registration=None,
        municipal_registration=None,
        email=None,
        address=Address(
            street=_field(soup, "edtEndDest"),
            district=_field(soup, "edtBairroDest"),
            zip_code=_numbers(_field(soup, "edtCEPDest")),
            city=_field(soup, "edtCidadeDest"),
            state=_field(soup, "edtUFDest"),
            country=_field(soup, "edtPaisDest"),
            phone=_numbers(_field(soup, "edtFoneDest")),
        ),
    )


def _parse_products(soup: BeautifulSoup) -> list[Product]:
    descriptions = _values(soup, "edtDescProd")
    products: list[Product] = []
    fields = {
        name: _values(soup, name)
        for name in (
            "edtProdNum",
            "edtQtdProd",
            "edtUnidTrib",
            "edtValorProd",
            "edtCodProd",
            "edtCodEAN",
            "edtNCN",
            "edtCFOP",
            "edtEXTIP",
            "edtImpVTotTrib",
            "edtOrigICMS",
            "edtCSTICMS",
            "edtVBCICMS",
            "edtPICMS",
            "edtVICMS",
        )
    }
    for index, description in enumerate(descriptions):

        def value(name: str, item_index: int = index) -> str | None:
            values = fields[name]
            return values[item_index] if item_index < len(values) else None

        products.append(
            Product(
                number=int(value("edtProdNum")) if value("edtProdNum") else index + 1,
                description=description,
                quantity=_decimal(value("edtQtdProd")),
                commercial_unit=value("edtUnidTrib"),
                total_value=_decimal(value("edtValorProd")),
                product_code=value("edtCodProd"),
                ncm_code=value("edtNCN"),
                cest_code=None,
                relevant_scale_indicator=None,
                manufacturer_cnpj=None,
                tax_benefit_code=None,
                tipi_ex_code=value("edtEXTIP"),
                cfop=value("edtCFOP"),
                other_expenses=None,
                discount_value=None,
                freight_value=None,
                insurance_value=None,
                total_composition_indicator=None,
                commercial_ean=value("edtCodEAN"),
                tributary_ean=None,
                tributary_unit=value("edtUnidTrib"),
                commercial_quantity=_decimal(value("edtQtdProd")),
                tributary_quantity=None,
                commercial_unit_value=None,
                tributary_unit_value=None,
                purchase_order_number=None,
                purchase_order_item=None,
                approximate_tax_value=_decimal(value("edtImpVTotTrib")),
                fci_number=None,
                icms=ProductTaxGroup(
                    origin=value("edtOrigICMS"),
                    taxation=value("edtCSTICMS"),
                    base_value=_decimal(value("edtVBCICMS")),
                    rate=_decimal(value("edtPICMS")),
                    value=_decimal(value("edtVICMS")),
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
    def money(name: str) -> Decimal | None:
        return _decimal(_field(soup, name))

    return Totals(
        icms_base_value=money("edtVBCICMS"),
        icms_value=money("edtVICMS"),
        icms_desonerated_value=None,
        fcp_uf_value=None,
        icms_interstate_destination_uf_total=None,
        icms_interstate_origin_uf_total=None,
        icms_st_base_value=money("edtVBCST"),
        icms_substitution_value=money("edtVST"),
        fcp_st_value=None,
        fcp_st_retained_value=None,
        icms_monophasic_own_taxed_quantity_total=None,
        icms_monophasic_own_value=None,
        icms_monophasic_with_retention_taxed_quantity_total=None,
        icms_monophasic_retention_value=None,
        icms_monophasic_previously_retained_taxed_quantity_total=None,
        icms_monophasic_previously_retained_value=None,
        products_value=money("edtTotProd"),
        freight_value=money("edtVFrete"),
        insurance_value=money("edtVSeg"),
        discount_value=money("edtVTotDesc"),
        ii_value=money("edtVII"),
        ipi_value=money("edtVIPI"),
        ipi_returned_value=None,
        pis_value=money("edtVPIS"),
        cofins_value=money("edtVCOFINS"),
        other_expenses_value=money("edtOutro"),
        invoice_total_value=money("edtVTotNF"),
        approximate_tax_value=money("edtVTotTrib"),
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
    method = _field(soup, "edtTipoPagamento")
    amount = _field(soup, "edtVPagamento")
    if not method and not amount:
        return []
    return [
        Payment(
            indicator=None,
            method=method,
            method_description=None,
            amount=_decimal(amount),
            paid_at=None,
            transactional_cnpj=None,
            processing_state="AP",
            acquirer_cnpj=None,
            card_integration_type=None,
            card_cnpj=None,
            card_brand=None,
            authorization_code=None,
            beneficiary_cnpj=None,
            terminal_id=None,
            change_amount=None,
        )
    ]


def parse_ap_nfce_html(soup: BeautifulSoup, access_key: str) -> ParsedNFe:
    """Parse the detailed HTML returned by the SATE portal."""

    return ParsedNFe(
        identification=_parse_identification(soup, access_key),
        issuer=_parse_issuer(soup),
        recipient=_parse_recipient(soup),
        products=_parse_products(soup),
        totals=_parse_totals(soup),
        transport=Transport(freight_modality=_field(soup, "edtModFrete")),
        payments=_parse_payments(soup),
        additional_info=AdditionalInfo(
            print_format=_field(soup, "edtFormImprDanfe"),
            qr_code=None,
            nfce_url=None,
            complementary_info=_field(soup, "txaInfAdic"),
            taxpayer_info=None,
            xslt_version=_field(soup, "edtVersao"),
        ),
        avulsa=None,
        consulted_at=datetime.now(AP_TIMEZONE),
    )
