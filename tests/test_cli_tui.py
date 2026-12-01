import io
import stat
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock, patch

import typer
from textual.widgets import Button, Checkbox, DataTable, Input, TabbedContent, TextArea

from cli.app import version
from cli.commands.nfce import consult, write_invoice
from cli.tui import (
    ConfirmScreen,
    InvoiceApp,
    ProxyScreen,
    TokenScreen,
    WebhookScreen,
    launch,
)


class InvoiceOutputTests(TestCase):
    def test_version_prints_project_version(self) -> None:
        stdout = io.StringIO()
        with (
            patch("cli.app.get_version", return_value="0.1.48"),
            redirect_stdout(stdout),
        ):
            version()

        self.assertEqual(stdout.getvalue(), "0.1.48\n")

    def test_output_file_is_private_and_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invoice.json"
            write_invoice(path, '{"ok": true}')

            self.assertEqual(path.read_text(encoding="utf-8"), '{"ok": true}\n')
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            with self.assertRaises(FileExistsError):
                write_invoice(path, "replacement")
            self.assertEqual(path.read_text(encoding="utf-8"), '{"ok": true}\n')

    @patch("cli.commands.nfce.serialize_invoice", return_value={"ok": True})
    @patch("cli.commands.nfce.consult_nfce")
    @patch("cli.commands.nfce.NFCeQuery.from_values")
    def test_consult_output_writes_file_without_json_on_stdout(
        self, query, _collect, _serialize
    ) -> None:
        query.return_value = SimpleNamespace(access_key="43" + "0" * 42)
        stdout = io.StringIO()
        stderr = io.StringIO()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invoice.json"
            with redirect_stdout(stdout), redirect_stderr(stderr):
                consult(
                    access_key=query.return_value.access_key,
                    qr_code=None,
                    fallback=False,
                    compact=False,
                    proxy=None,
                    output=path,
                )

            self.assertEqual(stdout.getvalue(), "")
            self.assertIn("NFC-e de RS", stderr.getvalue())
            self.assertEqual(path.read_text(encoding="utf-8"), '{\n  "ok": true\n}\n')


class TerminalLaunchTests(TestCase):
    @patch("cli.tui.sys.stdout.isatty", return_value=False)
    @patch("cli.tui.sys.stdin.isatty", return_value=False)
    def test_launch_requires_terminal(self, _stdin, _stdout) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(typer.Exit) as raised:
            launch()
        self.assertEqual(raised.exception.exit_code, 2)


class TextualInterfaceTests(IsolatedAsyncioTestCase):
    @patch("cli.tui.list_proxies", return_value=[])
    @patch("cli.tui.list_clients", return_value=[])
    @patch("cli.tui.list_state_settings", return_value={})
    @patch("cli.tui.init_db")
    async def test_proxy_management(self, _init, _settings, _clients, listed) -> None:
        proxy = SimpleNamespace(
            proxy_id=3, url="http://user:secret@host.example:8080", enabled=True
        )
        app = InvoiceApp()
        with (
            patch("cli.tui.add_proxy", return_value=proxy) as add,
            patch("cli.tui.edit_proxy", return_value=proxy) as edit,
            patch("cli.tui.set_proxy_enabled", return_value=proxy) as toggle,
            patch("cli.tui.delete_proxy", return_value=True) as delete,
        ):
            async with app.run_test() as pilot:
                app.query_one(TabbedContent).active = "proxies-tab"
                await pilot.pause()
                app.query_one("#add-proxy", Button).press()
                await pilot.pause()
                self.assertIsInstance(app.screen, ProxyScreen)
                editor = app.screen.query_one("#proxy-url", Input)
                self.assertTrue(editor.password)
                editor.value = "http://host.example:8080"
                app.screen.query_one("#save-proxy", Button).press()
                await pilot.pause()
                add.assert_called_once_with("http://host.example:8080")

                listed.return_value = [proxy]
                app._refresh_proxies()
                table = app.query_one("#proxies", DataTable)
                self.assertNotIn("secret", str(table.get_row_at(0)))
                app.query_one("#edit-proxy", Button).press()
                await pilot.pause()
                self.assertEqual(app.screen.query_one("#proxy-url", Input).value, "")
                app.screen.query_one(
                    "#proxy-url", Input
                ).value = "https://new.example:8443"
                app.screen.query_one("#save-proxy", Button).press()
                await pilot.pause()
                edit.assert_called_once_with(3, "https://new.example:8443")

                app.query_one("#toggle-proxy", Button).press()
                await pilot.pause()
                toggle.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                toggle.assert_called_once_with(3, False)

                app.query_one("#delete-proxy", Button).press()
                await pilot.pause()
                delete.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                delete.assert_called_once_with(3)

    @patch("cli.tui.list_clients", return_value=[])
    @patch("cli.tui.list_state_settings", return_value={"SP": True})
    @patch("cli.tui.init_db")
    @patch("cli.tui.NFCeQuery.from_values")
    async def test_state_confirmation_and_consultation_form(
        self, query, _init, _settings, _clients
    ) -> None:
        query.return_value = SimpleNamespace(access_key="43" + "0" * 42)
        app = InvoiceApp()
        with patch("cli.tui.set_state_enabled") as update:
            async with app.run_test() as pilot:
                app.query_one(TabbedContent).active = "states-tab"
                await pilot.pause()
                app.query_one("#toggle-state", Button).press()
                await pilot.pause()
                update.assert_not_called()
                self.assertIsInstance(app.screen, ConfirmScreen)
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                update.assert_called_once_with("SP", False)
                app.query_one(TabbedContent).active = "consult-tab"
                await pilot.pause()
                access_input = app.query_one("#access-key", Input)
                access_input.value = query.return_value.access_key
                with patch.object(app, "_consult_in_background") as worker:
                    app.query_one("#consult", Button).press()
                    await pilot.pause()
                    worker.assert_called_once_with(query.return_value, "RS")
                self.assertTrue(app.query_one("#consult", Button).disabled)
                app._finish_consultation('{"ok": true}', "RS", False)
                self.assertIn('"ok": true', app.query_one("#result", TextArea).text)
                self.assertFalse(app.query_one("#consult", Button).disabled)
                self.assertEqual(app.query_one("#states", DataTable).row_count, 1)

    @patch("cli.tui.list_state_settings", return_value={"SP": True})
    @patch("cli.tui.init_db")
    async def test_client_management(self, _init, _settings) -> None:
        client = SimpleNamespace(
            client_id=7,
            enabled=True,
            webhook_url=None,
            webhook_token=None,
        )
        app = InvoiceApp()
        with (
            patch("cli.tui.list_clients", return_value=[client]),
            patch(
                "cli.tui.create_client", return_value=(client, "new-auth-token")
            ) as create,
            patch("cli.tui.update_client", return_value=client) as update,
            patch(
                "cli.tui.configure_webhook",
                return_value=(client, "new-webhook-token"),
            ) as configure,
            patch("cli.tui.clear_webhook", return_value=True) as clear,
            patch(
                "cli.tui.rotate_auth_token", return_value=(client, "rotated-token")
            ) as rotate,
            patch("cli.tui.delete_client", return_value=True) as delete,
        ):
            async with app.run_test() as pilot:
                app.query_one(TabbedContent).active = "clients-tab"
                await pilot.pause()

                app.query_one("#create-client", Button).press()
                await pilot.pause()
                create.assert_called_once()
                self.assertIsInstance(app.screen, TokenScreen)
                self.assertEqual(
                    app.screen.query_one("#token-value", TextArea).text,
                    "new-auth-token",
                )
                app.screen.query_one("#close-token", Button).press()
                await pilot.pause()

                app.query_one("#toggle-client", Button).press()
                await pilot.pause()
                update.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                update.assert_called_with(7, enabled=False)

                app.query_one("#edit-webhook", Button).press()
                await pilot.pause()
                self.assertIsInstance(app.screen, WebhookScreen)
                webhook_url = app.screen.query_one("#webhook-url", Input)
                webhook_url.value = "https://example.test/hook"
                app.screen.query_one("#save-webhook", Button).press()
                await pilot.pause()
                configure.assert_called_once_with(
                    7, "https://example.test/hook", rotate_token=False
                )
                self.assertIsInstance(app.screen, TokenScreen)
                self.assertEqual(
                    app.screen.query_one("#token-value", TextArea).text,
                    "new-webhook-token",
                )
                app.screen.query_one("#close-token", Button).press()
                await pilot.pause()

                client.webhook_url = "https://example.test/hook"
                client.webhook_token = "stored-webhook-token"
                app._refresh_clients()
                app.query_one("#clear-webhook", Button).press()
                await pilot.pause()
                clear.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                clear.assert_called_once_with(7)

                app.query_one("#rotate-token", Button).press()
                await pilot.pause()
                rotate.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                rotate.assert_called_once_with(7)
                self.assertIsInstance(app.screen, TokenScreen)
                app.screen.query_one("#close-token", Button).press()
                await pilot.pause()

                app.query_one("#delete-client", Button).press()
                await pilot.pause()
                delete.assert_not_called()
                app.screen.query_one("#confirm", Button).press()
                await pilot.pause()
                delete.assert_called_once_with(7)

    @patch("cli.tui.list_clients", return_value=[])
    @patch("cli.tui.list_state_settings", return_value={})
    @patch("cli.tui.init_db")
    async def test_webhook_editor_validates_url_and_keeps_existing_token(
        self, _init, _settings, _clients
    ) -> None:
        app = InvoiceApp()
        results = []
        async with app.run_test() as pilot:
            app.push_screen(
                WebhookScreen("https://example.test/old", has_token=True),
                results.append,
            )
            await pilot.pause()
            screen = app.screen
            self.assertFalse(screen.query_one("#rotate-webhook-token", Checkbox).value)
            screen.query_one("#webhook-url", Input).value = "http://example.test/hook"
            screen.query_one("#save-webhook", Button).press()
            await pilot.pause()
            self.assertIsInstance(app.screen, WebhookScreen)
            screen.query_one("#webhook-url", Input).value = "https://example.test/new"
            screen.query_one("#save-webhook", Button).press()
            await pilot.pause()
            self.assertEqual(results, [("https://example.test/new", False)])

            app.push_screen(
                WebhookScreen("https://example.test/new", has_token=True),
                results.append,
            )
            await pilot.pause()
            app.screen.query_one("#rotate-webhook-token", Checkbox).value = True
            app.screen.query_one("#save-webhook", Button).press()
            await pilot.pause()
            self.assertEqual(results[-1], ("https://example.test/new", True))


class BackgroundConsultationTests(TestCase):
    @patch("cli.tui.serialize_invoice", return_value={"ok": True})
    @patch("cli.tui.consult_nfce")
    def test_worker_uses_shared_service(self, collect, _serialize) -> None:
        query = SimpleNamespace(access_key="43" + "0" * 42)
        app = Mock()

        InvoiceApp._consult_in_background.__wrapped__(app, query, "RS")

        collect.assert_called_once()
        self.assertIs(collect.call_args.args[0], query)
        app.call_from_thread.assert_called_once()
        self.assertIn('"ok": true', app.call_from_thread.call_args.args[1])
