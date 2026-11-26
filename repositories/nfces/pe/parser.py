from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

from ..sp.parser import (
    AdditionalInfo,
    Address,
    Issuer,
    NFeEvent,
    NFeIdentification,
    ParsedNFe,
    Payment,
    Product,
    ProductIBSCBS,
    ProductTaxGroup,
    Recipient,
    Totals,
    Transport,
)

PE_TIMEZONE = ZoneInfo("America/Recife")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _child(node: ET.Element | None, name: str) -> ET.Element | None:
    if node is None:
        return None
    return next((item for item in node if _local(item.tag) == name), None)


def _children(node: ET.Element | None, name: str) -> list[ET.Element]:
    if node is None:
        return []
    return [item for item in node if _local(item.tag) == name]


def _text(node: ET.Element | None, name: str, default: str | None = None) -> str | None:
    child = _child(node, name)
    value = child.text.strip() if child is not None and child.text else None
    return value or default


def _decimal(value: str | None) -> Decimal | None:
    if not value:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _numbers(value: str | None) -> str | None:
    return re.sub(r"\D", "", value) if value else None


def _datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed.replace(tzinfo=PE_TIMEZONE) if parsed.tzinfo is None else parsed


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _address(node: ET.Element | None, *, issuer: bool = False) -> Address | None:
    if node is None:
        return None
    address = Address(
        street=_text(node, "xLgr"),
        district=_text(node, "xBairro"),
        zip_code=_numbers(_text(node, "CEP")),
        city=_text(node, "xMun"),
        state=_text(node, "UF"),
        country=_text(node, "xPais"),
        phone=_numbers(_text(node, "fone")),
    )
    return address if issuer or address.street else None


def _tax_group(node: ET.Element | None, group: str) -> ProductTaxGroup | None:
    tax = _child(node, group)
    if tax is None:
        return None
    variant = next(iter(tax), None)
    if variant is None:
        return ProductTaxGroup()
    extra: dict[str, Decimal | str | None] = {}
    for item in variant:
        if _local(item.tag) not in {
            "orig",
            "CST",
            "CSOSN",
            "modBC",
            "vBC",
            "pICMS",
            "vICMS",
        }:
            extra[_local(item.tag)] = _decimal(item.text) if item.text else None
    return ProductTaxGroup(
        cst=_text(variant, "CST") or _text(variant, "CSOSN"),
        origin=_text(variant, "orig"),
        taxation=_text(variant, "modBC"),
        base_value=_decimal(_text(variant, "vBC")),
        rate=_decimal(_text(variant, "pICMS")),
        value=_decimal(_text(variant, "vICMS")),
        extra=extra,
    )


def _product_tax(
    node: ET.Element | None,
) -> tuple[
    ProductTaxGroup | None,
    ProductTaxGroup | None,
    ProductTaxGroup | None,
    ProductIBSCBS | None,
]:
    return (
        _tax_group(node, "ICMS"),
        _tax_group(node, "PIS"),
        _tax_group(node, "COFINS"),
        None,
    )


def _products(det_nodes: list[ET.Element]) -> list[Product]:
    result = []
    for det in det_nodes:
        prod = _child(det, "prod")
        tax = _child(det, "imposto")
        if prod is None:
            continue
        icms, pis, cofins, ibs_cbs = _product_tax(tax)
        result.append(
            Product(
                number=int(det.attrib.get("nItem", "0")) or None,
                description=_text(prod, "xProd"),
                quantity=_decimal(_text(prod, "qCom")),
                commercial_unit=_text(prod, "uCom"),
                total_value=_decimal(_text(prod, "vProd")),
                product_code=_text(prod, "cProd"),
                ncm_code=_text(prod, "NCM"),
                cest_code=_text(prod, "CEST"),
                relevant_scale_indicator=_text(prod, "indEscala"),
                manufacturer_cnpj=_numbers(_text(prod, "CNPJFab")),
                tax_benefit_code=_text(prod, "cBenef"),
                tipi_ex_code=_text(prod, "EXTIPI"),
                cfop=_text(prod, "CFOP"),
                other_expenses=_decimal(_text(prod, "vOutro")),
                discount_value=_decimal(_text(prod, "vDesc")),
                freight_value=_decimal(_text(prod, "vFrete")),
                insurance_value=_decimal(_text(prod, "vSeg")),
                total_composition_indicator=_text(prod, "indTot") == "1",
                commercial_ean=_text(prod, "cEAN"),
                tributary_ean=_text(prod, "cEANTrib"),
                tributary_unit=_text(prod, "uTrib"),
                commercial_quantity=_decimal(_text(prod, "qCom")),
                tributary_quantity=_decimal(_text(prod, "qTrib")),
                commercial_unit_value=_decimal(_text(prod, "vUnCom")),
                tributary_unit_value=_decimal(_text(prod, "vUnTrib")),
                purchase_order_number=_text(prod, "xPed"),
                purchase_order_item=_text(prod, "nItemPed"),
                approximate_tax_value=_decimal(_text(tax, "vTotTrib")),
                fci_number=_text(prod, "nFCI"),
                icms=icms,
                pis=pis,
                cofins=cofins,
                ibs_cbs=ibs_cbs,
                additional_description=_text(prod, "infAdProd"),
                referenced_dfe_access_key=_text(prod, "chNFe"),
                referenced_dfe_item_number=None,
            )
        )
    return result


def _payments(pag: ET.Element | None) -> list[Payment]:
    result = []
    for detail in _children(pag, "detPag"):
        card = _child(detail, "card")
        result.append(
            Payment(
                indicator=_text(detail, "indPag"),
                method=_text(detail, "tPag"),
                method_description=None,
                amount=_decimal(_text(detail, "vPag")),
                paid_at=_date(_text(detail, "dPag")),
                transactional_cnpj=None,
                processing_state="PE",
                acquirer_cnpj=_numbers(_text(card, "CNPJ")),
                card_integration_type=_text(card, "tpIntegra"),
                card_cnpj=_numbers(_text(card, "CNPJ")),
                card_brand=_text(card, "tBand"),
                authorization_code=_text(card, "cAut"),
                beneficiary_cnpj=_numbers(_text(card, "CNPJReceb")),
                terminal_id=_text(card, "idTermPag"),
                change_amount=None,
            )
        )
    return result


def parse_pe_nfce_xml(
    content: bytes, access_key: str, qr_code: str | None = None
) -> ParsedNFe:
    """Parse the complete ``nfeProc`` XML returned by the PE QR endpoint."""

    root = ET.fromstring(content)
    inf_nfe = next((node for node in root.iter() if _local(node.tag) == "infNFe"), None)
    if inf_nfe is None:
        raise ValueError("A SEFAZ-PE não retornou um XML nfeProc válido.")
    returned_key = inf_nfe.attrib.get("Id", "").removeprefix("NFe")
    if returned_key != access_key:
        raise ValueError("A chave retornada não corresponde à consulta.")

    ide = _child(inf_nfe, "ide")
    emit = _child(inf_nfe, "emit")
    dest = _child(inf_nfe, "dest")
    total = _child(_child(inf_nfe, "total"), "ICMSTot")
    prot = next((node for node in root.iter() if _local(node.tag) == "infProt"), None)
    emit_address = _address(_child(emit, "enderEmit"), issuer=True)
    issuer = Issuer(
        legal_name=_text(emit, "xNome"),
        trade_name=_text(emit, "xFant"),
        cnpj=_numbers(_text(emit, "CNPJ")),
        state_registration=_numbers(_text(emit, "IE")),
        state_registration_st=None,
        municipal_registration=_numbers(_text(emit, "IM")),
        cnae=_text(emit, "CNAE"),
        tax_regime_code=_text(emit, "CRT"),
        icms_taxable_event_city_code=_text(emit, "cMun"),
        address=emit_address,
    )
    recipient = None
    if dest is not None:
        document = _numbers(_text(dest, "CPF") or _text(dest, "CNPJ"))
        if document:
            recipient = Recipient(
                document=document,
                type_document="01" if len(document) == 11 else "02",
                name=_text(dest, "xNome"),
                state_registration_indicator=_text(dest, "indIEDest"),
                state_registration=_numbers(_text(dest, "IE")),
                suframa_registration=_text(dest, "ISUF"),
                municipal_registration=_text(dest, "IM"),
                email=_text(dest, "email"),
                address=_address(_child(dest, "enderDest")),
            )
    event = NFeEvent(
        name=_text(prot, "xMotivo"),
        protocol=_text(prot, "nProt"),
        authorized_at=_datetime(_text(prot, "dhRecbto")),
        included_at=None,
    )
    additional = _child(inf_nfe, "infAdic")
    supl = _child(inf_nfe, "infNFeSupl")
    return ParsedNFe(
        identification=NFeIdentification(
            access_key=access_key,
            model=_text(ide, "mod"),
            series=_text(ide, "serie"),
            number=_text(ide, "nNF"),
            issued_at=_datetime(_text(ide, "dhEmi")),
            exit_entry_at=_datetime(_text(ide, "dhSaiEnt")),
            total_value=_decimal(_text(total, "vNF")),
            process=_text(ide, "procEmi"),
            process_version=_text(ide, "verProc"),
            emission_type=_text(ide, "tpEmis"),
            purpose=_text(ide, "finNFe"),
            debit_note_type=None,
            credit_note_type=None,
            operation_nature=_text(ide, "natOp"),
            intermediary_indicator=_text(ide, "indIntermed"),
            operation_type=_text(ide, "tpNF"),
            digest_value=_text(prot, "digVal"),
            delivery_forecast_at=None,
            city_code_taxable_event=_text(ide, "cMunFG"),
            city_code_taxable_event_ibs_cbs=None,
            government_entity_type=None,
            tax_rate_reduction_percentage_gov_purchases=None,
            government_entity_operation_type=None,
            current_status=_text(prot, "xMotivo"),
            authorization_environment="production"
            if _text(ide, "tpAmb") == "1"
            else "homologation",
            events=[event] if _text(prot, "nProt") else [],
        ),
        issuer=issuer,
        recipient=recipient,
        products=_products(_children(inf_nfe, "det")),
        totals=Totals(
            icms_base_value=_decimal(_text(total, "vBC")),
            icms_value=_decimal(_text(total, "vICMS")),
            icms_desonerated_value=_decimal(_text(total, "vICMSDeson")),
            fcp_uf_value=_decimal(_text(total, "vFCP")),
            icms_interstate_destination_uf_total=_decimal(_text(total, "vICMSUFDest")),
            icms_interstate_origin_uf_total=_decimal(_text(total, "vICMSUFRemet")),
            icms_st_base_value=_decimal(_text(total, "vBCST")),
            icms_substitution_value=_decimal(_text(total, "vST")),
            fcp_st_value=_decimal(_text(total, "vFCPST")),
            fcp_st_retained_value=_decimal(_text(total, "vFCPSTRet")),
            icms_monophasic_own_taxed_quantity_total=_decimal(_text(total, "qBCMono")),
            icms_monophasic_own_value=_decimal(_text(total, "vICMSMono")),
            icms_monophasic_with_retention_taxed_quantity_total=_decimal(
                _text(total, "qBCMonoReten")
            ),
            icms_monophasic_retention_value=_decimal(_text(total, "vICMSMonoReten")),
            icms_monophasic_previously_retained_taxed_quantity_total=_decimal(
                _text(total, "qBCMonoRet")
            ),
            icms_monophasic_previously_retained_value=_decimal(
                _text(total, "vICMSMonoRet")
            ),
            products_value=_decimal(_text(total, "vProd")),
            freight_value=_decimal(_text(total, "vFrete")),
            insurance_value=_decimal(_text(total, "vSeg")),
            discount_value=_decimal(_text(total, "vDesc")),
            ii_value=_decimal(_text(total, "vII")),
            ipi_value=_decimal(_text(total, "vIPI")),
            ipi_returned_value=_decimal(_text(total, "vIPIDevol")),
            pis_value=_decimal(_text(total, "vPIS")),
            cofins_value=_decimal(_text(total, "vCOFINS")),
            other_expenses_value=_decimal(_text(total, "vOutro")),
            invoice_total_value=_decimal(_text(total, "vNF")),
            approximate_tax_value=_decimal(_text(total, "vTotTrib")),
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
        transport=Transport(
            freight_modality=_text(_child(inf_nfe, "transp"), "modFrete")
        ),
        payments=_payments(_child(inf_nfe, "pag")),
        additional_info=AdditionalInfo(
            print_format="NFC-e",
            qr_code=qr_code or _text(supl, "qrCode"),
            nfce_url=_text(supl, "urlChave"),
            complementary_info=_text(additional, "infCpl"),
            taxpayer_info=_text(additional, "infAdFisco"),
            xslt_version=None,
        ),
        avulsa=None,
        consulted_at=datetime.now(PE_TIMEZONE),
    )
