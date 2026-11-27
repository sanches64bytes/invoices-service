import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from cli.commands.config import list_proxies_command
from persistence.database import Base
from persistence.models import ServiceSetting
from persistence.proxies import (
    add_proxy,
    delete_proxy,
    display_proxy_url,
    edit_proxy,
    list_proxies,
    rotating_proxies,
    set_proxy_enabled,
)
from repositories.nfces.proxy import ProxyConfig
from services.nfce import NFCeQuery, consult_nfce


class SystemProxyTests(TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        engine = create_engine(f"sqlite:///{Path(self.directory.name) / 'test.db'}")
        Base.metadata.create_all(engine)
        session_factory = sessionmaker(bind=engine, expire_on_commit=False)
        self.session_patch = patch("persistence.proxies.SessionLocal", session_factory)
        self.session_patch.start()
        with session_factory.begin() as session:
            session.add(ServiceSetting(key="nfce.proxy.next", value="0"))
        self.engine = engine

    def tearDown(self) -> None:
        self.session_patch.stop()
        self.engine.dispose()
        self.directory.cleanup()

    def test_manage_and_rotate_active_proxies_between_consultations(self) -> None:
        first = add_proxy("http://user:secret@first.example:8080")
        second = add_proxy("http://second.example:8080")
        with self.assertRaisesRegex(ValueError, "já está cadastrado"):
            add_proxy(first.url)
        self.assertEqual(
            [row.proxy_id for row in list_proxies()], [first.proxy_id, second.proxy_id]
        )
        self.assertEqual(
            display_proxy_url(first.url), "http://first.example:8080 (autenticado)"
        )
        self.assertEqual(
            [proxy.url for proxy in rotating_proxies()], [first.url, second.url]
        )
        self.assertEqual(
            [proxy.url for proxy in rotating_proxies()], [second.url, first.url]
        )
        set_proxy_enabled(first.proxy_id, False)
        self.assertEqual([proxy.url for proxy in rotating_proxies()], [second.url])
        set_proxy_enabled(second.proxy_id, False)
        self.assertEqual(rotating_proxies(), ())
        set_proxy_enabled(second.proxy_id, True)
        edited = edit_proxy(second.proxy_id, "https://new.example:8443")
        self.assertEqual(edited.url, "https://new.example:8443")
        self.assertTrue(delete_proxy(first.proxy_id))
        self.assertFalse(delete_proxy(first.proxy_id))

    def test_reject_invalid_proxy_without_storing_it(self) -> None:
        for url in (
            "socks5://host:1080",
            "http://host",
            "http://host:80/path",
            "http://host:80\nattack",
        ):
            with self.subTest(url=url), self.assertRaises(ValueError):
                add_proxy(url)
        self.assertEqual(list_proxies(), [])

    def test_cli_list_hides_credentials(self) -> None:
        add_proxy("http://user:secret@host.example:8080")
        with (
            patch("cli.commands.config.init_db"),
            patch("cli.commands.config.typer.echo") as output,
        ):
            list_proxies_command()
        self.assertIn("host.example:8080", output.call_args.args[0])
        self.assertNotIn("secret", output.call_args.args[0])

    def test_service_uses_global_rotation_and_explicit_override(self) -> None:
        first = add_proxy("http://first.example:8080")
        second = add_proxy("http://second.example:8080")
        repository = SimpleNamespace(collect=lambda *args: "invoice")
        query = NFCeQuery(access_key="35" + "0" * 42)
        with patch(
            "services.nfce.NFCeRepositoryFactory.for_access_key",
            return_value=repository,
        ) as factory:
            self.assertEqual(consult_nfce(query), "invoice")
            self.assertEqual(
                [p.url for p in factory.call_args.args[1]], [first.url, second.url]
            )
            self.assertEqual(consult_nfce(query), "invoice")
            self.assertEqual(
                [p.url for p in factory.call_args.args[1]], [second.url, first.url]
            )
            explicit = ProxyConfig.from_url("http://explicit.example:8080")
            consult_nfce(NFCeQuery(access_key=query.access_key, proxies=(explicit,)))
            self.assertEqual(factory.call_args.args[1], (explicit,))
