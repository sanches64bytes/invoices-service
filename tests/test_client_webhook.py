import io
from contextlib import redirect_stdout
from unittest import TestCase
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from cli.commands.config import clear_client_webhook, webhook
from persistence.clients import (
    clear_webhook,
    configure_webhook,
    save_webhook,
    update_client,
    validate_webhook_url,
)
from persistence.models import ClientRecord


class ClearWebhookTests(TestCase):
    @patch("cli.commands.config.clear_webhook", return_value=True)
    @patch("cli.commands.config.init_db")
    def test_cli_clear_webhook(self, _init, clear) -> None:
        with redirect_stdout(io.StringIO()) as output:
            clear_client_webhook(7, confirm=True)
        clear.assert_called_once_with(7)
        self.assertIn("Webhook removido", output.getvalue())

    def test_clear_removes_url_and_token_without_enabling_client(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        ClientRecord.__table__.create(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as session:
            session.add(
                ClientRecord(
                    client_id=7,
                    auth_token_hash="a" * 64,
                    webhook_url="https://example.test/hook",
                    webhook_token="example-token",
                    enabled=False,
                )
            )

        with patch("persistence.clients.SessionLocal", sessions):
            self.assertTrue(clear_webhook(7))
            self.assertFalse(clear_webhook(99))

        with sessions() as session:
            client = session.get(ClientRecord, 7)
            self.assertIsNone(client.webhook_url)
            self.assertIsNone(client.webhook_token)
            self.assertFalse(client.enabled)
        engine.dispose()


class ConfigureWebhookTests(TestCase):
    def test_generates_preserves_and_rotates_token(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        ClientRecord.__table__.create(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as session:
            session.add(
                ClientRecord(
                    client_id=7,
                    auth_token_hash="a" * 64,
                    enabled=False,
                )
            )

        with (
            patch("persistence.clients.SessionLocal", sessions),
            patch(
                "persistence.clients.secrets.token_urlsafe",
                side_effect=["generated-token", "rotated-token"],
            ) as generate,
        ):
            client, token = configure_webhook(7, "https://example.test/hook")
            self.assertEqual(client.client_id, 7)
            self.assertEqual(token, "generated-token")

            _, unchanged = configure_webhook(7, "https://example.test/new")
            self.assertIsNone(unchanged)

            _, rotated = configure_webhook(
                7, "https://example.test/new", rotate_token=True
            )
            self.assertEqual(rotated, "rotated-token")
            self.assertEqual(generate.call_count, 2)

        with sessions() as session:
            client = session.get(ClientRecord, 7)
            self.assertEqual(client.webhook_url, "https://example.test/new")
            self.assertEqual(client.webhook_token, "rotated-token")
            self.assertFalse(client.enabled)
        engine.dispose()

    def test_rejects_invalid_url(self) -> None:
        for url in (
            "ftp://example.test",
            "https://user:pass@example.test",
            "http://user:pass@example.test",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_webhook_url(url)

        for url in ("http://example.test/hook", "https://example.test/hook"):
            with self.subTest(url=url):
                self.assertEqual(validate_webhook_url(url), url)

    def test_all_webhook_writes_validate_url_and_preserve_client_status(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        ClientRecord.__table__.create(engine)
        sessions = sessionmaker(bind=engine, expire_on_commit=False)
        with sessions.begin() as session:
            session.add(
                ClientRecord(client_id=7, auth_token_hash="a" * 64, enabled=False)
            )

        with patch("persistence.clients.SessionLocal", sessions):
            saved = save_webhook(
                client_id=7,
                webhook_url="http://example.test/hook",
                webhook_token="test-token",
            )
            self.assertFalse(saved.enabled)
            self.assertEqual(saved.webhook_url, "http://example.test/hook")
            updated = update_client(7, webhook_url="https://example.test/new")
            self.assertFalse(updated.enabled)
            self.assertEqual(updated.webhook_url, "https://example.test/new")
            for write in (
                lambda: save_webhook(
                    client_id=7,
                    webhook_url="ftp://example.test/hook",
                    webhook_token="test-token",
                ),
                lambda: update_client(7, webhook_url="ftp://example.test/hook"),
            ):
                with self.assertRaises(ValueError):
                    write()

        engine.dispose()

    @patch("cli.commands.config.configure_webhook")
    @patch("cli.commands.config.init_db")
    def test_cli_generates_webhook_token(self, _init, configure) -> None:
        configure.return_value = (
            ClientRecord(client_id=7, auth_token_hash="a" * 64),
            "generated-token",
        )
        with redirect_stdout(io.StringIO()) as output:
            webhook(
                client_id=7,
                url="https://example.test/hook",
                webhook_token=None,
                rotate_token=False,
            )
        configure.assert_called_once_with(
            7, "https://example.test/hook", rotate_token=False
        )
        self.assertIn("generated-token", output.getvalue())
