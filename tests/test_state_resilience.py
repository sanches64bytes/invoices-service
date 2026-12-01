from unittest import TestCase
from unittest.mock import MagicMock, patch

from bs4 import BeautifulSoup

from repositories.nfces import ac, al, am, ba
from repositories.nfces.result import SummaryFallbackError


class AcreConsultationTests(TestCase):
    def test_uses_current_https_sefaznet_host(self) -> None:
        self.assertEqual(ac.client.BASE_URL, "https://www.sefaznet.ac.gov.br")

    def test_retries_transient_transport_failures_with_backoff(self) -> None:
        self.assertEqual(ac.client.DEFAULT_MAX_ATTEMPTS, 5)
        self.assertEqual(ac.client.RETRY_BACKOFF_SECONDS, 1.0)


class AlagoasConsultationTests(TestCase):
    def test_uses_action_returned_by_current_portal_form(self) -> None:
        page = BeautifulSoup('<form action="consultarNFCe.htm"></form>', "html.parser")
        form = page.find("form")
        self.assertEqual(
            al.client.urljoin(
                f"{al.client.BASE_URL}{al.client.CONSULTATION_PATH}",
                form.get("action"),
            ),
            "https://nfce.sefaz.al.gov.br/consultarNFCe.htm",
        )

    def test_accepts_summary_page_from_access_key_flow(self) -> None:
        key = "27" + "0" * 42
        page = BeautifulSoup(
            f'<div class="chave">{key}</div><div id="totalNota">Resumo</div>',
            "html.parser",
        )

        al.client._validate_result(page, key)

    @patch("repositories.nfces.al.client.parser.parse_al_nfce_html")
    @patch("repositories.nfces.al.client._query_key")
    @patch("repositories.nfces.al.client._validate_result")
    @patch("repositories.nfces.al.client.httpx.Client")
    def test_passes_access_key_to_summary_parser(
        self, client, validate, query, parse
    ) -> None:
        key = "27" + "0" * 42
        invoice = object()
        parse.return_value = invoice
        client.return_value.__enter__.return_value = MagicMock()

        result = al.client.collect(key, max_attempts=1)

        self.assertIs(result, invoice)
        parse.assert_called_once_with(query.return_value, access_key=key, qr_code=None)
        validate.assert_called_once_with(query.return_value, key)


class AmazonasFallbackTests(TestCase):
    @patch("repositories.nfces.am.client._query_detailed")
    @patch("repositories.nfces.am.client._validate_qr", return_value=object())
    @patch("repositories.nfces.am.client.httpx.Client")
    def test_returns_qr_summary_when_detailed_parsing_fails(
        self, client, validate_qr, query_detailed
    ) -> None:
        summary = validate_qr.return_value
        query_detailed.side_effect = ValueError("layout alterado")
        client.return_value.__enter__.return_value = MagicMock()
        key = "13" + "0" * 42

        with self.assertRaises(SummaryFallbackError) as raised:
            am.client.collect(key, qr_code="payload", max_attempts=1)

        self.assertIs(raised.exception.invoice, summary)
        self.assertIsInstance(raised.exception.detail_error, ValueError)


class BahiaConsultationTests(TestCase):
    def test_uses_ten_attempts_for_transient_portal_failures(self) -> None:
        self.assertEqual(ba.client.DEFAULT_MAX_ATTEMPTS, 10)

    def test_classifies_incorrect_captcha_as_captcha_error(self) -> None:
        page = BeautifulSoup("<p>Código incorreto tente novamente</p>", "html.parser")
        with self.assertRaises(ba.errors.BACaptchaError):
            ba.client._validate_page(page)

    def test_accepts_both_captcha_lengths_used_by_portal(self) -> None:
        self.assertEqual(ba.client.CAPTCHA_LENGTHS, {4, 5})

    def test_resolves_relative_captcha_path_from_form_url(self) -> None:
        self.assertEqual(
            ba.client._captcha_url("../AntiRobo/NFCEC_anti_robo.aspx"),
            "http://nfe.sefaz.ba.gov.br/servicos/nfce/Modulos/AntiRobo/"
            "NFCEC_anti_robo.aspx",
        )

    @patch("repositories.nfces.ba.client.time.sleep")
    @patch("repositories.nfces.ba.client.parser.merge_pages", return_value=object())
    @patch(
        "repositories.nfces.ba.client._open_tabs",
        return_value=[BeautifulSoup("", "html.parser")],
    )
    @patch("repositories.nfces.ba.client._query_by_key")
    @patch("repositories.nfces.ba.client.httpx.Client")
    def test_retries_with_exponential_backoff(
        self, client, query_key, open_tabs, merge_pages, sleep
    ) -> None:
        query_key.side_effect = [
            ba.errors.RetryableBAError("timeout"),
            BeautifulSoup('<button id="btn_visualizar_abas"></button>', "html.parser"),
        ]
        client.return_value.__enter__.return_value = MagicMock()
        key = "29" + "0" * 42

        result = ba.client.collect(key, max_attempts=2)

        self.assertIs(result, merge_pages.return_value)
        sleep.assert_called_once_with(1.0)
