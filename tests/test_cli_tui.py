import io
import stat
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import typer

from cli.commands.nfce import consult, write_invoice
from cli.tui import _consult, _states, launch


class InvoiceOutputTests(TestCase):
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


class TerminalInterfaceTests(TestCase):
    @patch("cli.tui.sys.stdout.isatty", return_value=False)
    @patch("cli.tui.sys.stdin.isatty", return_value=False)
    def test_launch_requires_terminal(self, _stdin, _stdout) -> None:
        with redirect_stderr(io.StringIO()), self.assertRaises(typer.Exit) as raised:
            launch()
        self.assertEqual(raised.exception.exit_code, 2)

    @patch("cli.tui.set_state_enabled")
    @patch("cli.tui.list_state_settings", return_value={"SP": True})
    @patch("cli.tui.init_db")
    @patch("cli.tui._confirm", return_value=True)
    @patch("cli.tui._menu", side_effect=[0, None])
    def test_state_toggle_requires_confirmation(
        self, _menu, _confirm, _init, _settings, update
    ) -> None:
        _states(SimpleNamespace())
        update.assert_called_once_with("SP", False)

    @patch("cli.tui._view")
    @patch("cli.tui.serialize_invoice", return_value={"ok": True})
    @patch("cli.tui.consult_nfce")
    @patch("cli.tui.NFCeQuery.from_values")
    @patch("cli.tui.init_db")
    @patch("cli.tui._confirm", return_value=False)
    @patch("cli.tui._prompt", side_effect=["43" + "0" * 42, ""])
    def test_consultation_uses_shared_service(
        self, _prompt, _confirm, _init, query, collect, _serialize, view
    ) -> None:
        query.return_value = SimpleNamespace(access_key="43" + "0" * 42)
        screen = SimpleNamespace()

        _consult(screen)

        collect.assert_called_once()
        self.assertIs(collect.call_args.args[0], query.return_value)
        self.assertEqual(view.call_args.args[0], screen)
        self.assertIn('"ok": true', view.call_args.args[2])
