from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from bs4 import BeautifulSoup
from celery.exceptions import TimeoutError as CeleryTimeoutError
from kombu.exceptions import OperationalError as BrokerOperationalError
from PIL import Image
from pydantic import SecretStr

from repositories.nfces.captcha import (
    CAPTCHA_TASK_TIMEOUT,
    remote_candidate,
    solve_site_challenge,
)
from repositories.nfces.captcha import solve_image as lazy_solve_image
from repositories.nfces.proxy import ProxyConfig
from services.captchaai import CaptchaAIError


class RemoteCaptchaTests(TestCase):
    def test_site_challenge_uses_recaptcha_sitekey(self):
        page = BeautifulSoup(
            '<div class="g-recaptcha" data-sitekey="public-key"></div>',
            "html.parser",
        )
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "services.captchaai.solve",
                return_value={"status": 1, "request": "token"},
            ) as solve,
        ):
            self.assertEqual(
                solve_site_challenge(page, "https://example.com/form"), "token"
            )
            solve.assert_called_once_with(
                "recaptcha_v2",
                {"googlekey": "public-key", "pageurl": "https://example.com/form"},
            )

    def test_site_challenge_supports_turnstile_and_missing_key(self):
        page = BeautifulSoup('<div data-sitekey="turnstile-key"></div>', "html.parser")
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "services.captchaai.solve",
                return_value={"status": 1, "result": "token"},
            ) as solve,
        ):
            self.assertEqual(
                solve_site_challenge(
                    page, "https://example.com/form", kind="turnstile"
                ),
                "token",
            )
            solve.assert_called_once_with(
                "turnstile",
                {"sitekey": "turnstile-key", "pageurl": "https://example.com/form"},
            )

        with patch(
            "repositories.nfces.captcha.settings.captchaai_api_key", SecretStr("")
        ):
            self.assertIsNone(solve_site_challenge(page, "https://example.com/form"))

    def test_site_challenge_forwards_proxy_to_provider(self):
        page = BeautifulSoup('<div data-sitekey="public-key"></div>', "html.parser")
        proxy = ProxyConfig.from_url("http://user:pass@proxy.example:8080")
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "services.captchaai.solve",
                return_value={"status": 1, "request": "token"},
            ) as solve,
        ):
            self.assertEqual(
                solve_site_challenge(page, "https://example.com/form", proxy=proxy),
                "token",
            )
            self.assertEqual(
                solve.call_args.kwargs["proxy_parameters"],
                {"proxy": "user:pass@proxy.example:8080", "proxytype": "HTTP"},
            )

    def test_solver_is_loaded_lazily(self):
        with patch("services.captchaai.solve_image", return_value="AB12") as solve:
            self.assertEqual(lazy_solve_image(b"image"), "AB12")
            solve.assert_called_once_with(b"image")

    def test_image_queue_timeout_falls_back(self):
        with (
            patch(
                "celery.current_task",
                SimpleNamespace(name="services.tasks.consult_nfce"),
            ),
            patch("services.tasks.solve_captcha_image_task.apply_async") as submit,
        ):
            submit.return_value.get.side_effect = CeleryTimeoutError()
            self.assertIsNone(lazy_solve_image(b"image"))
            submit.return_value.get.assert_called_once_with(
                timeout=CAPTCHA_TASK_TIMEOUT
            )

    def test_image_queue_receives_proxy(self):
        proxy = ProxyConfig.from_url("http://user:pass@proxy.example:8080")
        with (
            patch(
                "celery.current_task",
                SimpleNamespace(name="services.tasks.consult_nfce"),
            ),
            patch("services.tasks.solve_captcha_image_task.apply_async") as submit,
        ):
            submit.return_value.get.return_value = "AB12"
            self.assertEqual(lazy_solve_image(b"image", proxy), "AB12")
            submit.assert_called_once_with(
                args=(
                    b"image",
                    {"proxy": "user:pass@proxy.example:8080", "proxytype": "HTTP"},
                ),
                queue="captcha",
            )
            submit.return_value.get.assert_called_once_with(
                timeout=CAPTCHA_TASK_TIMEOUT
            )

    def test_site_queue_broker_failure_falls_back(self):
        page = BeautifulSoup('<div data-sitekey="public-key"></div>', "html.parser")
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "celery.current_task",
                SimpleNamespace(name="services.tasks.consult_nfce"),
            ),
            patch(
                "services.tasks.solve_captcha_task.apply_async",
                side_effect=BrokerOperationalError("broker unavailable"),
            ),
        ):
            self.assertIsNone(solve_site_challenge(page, "https://example.com/form"))

    def test_image_candidate_forwards_proxy(self):
        proxy = ProxyConfig.from_url("http://user:pass@proxy.example:8080")
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "repositories.nfces.captcha.solve_image", return_value="AB12"
            ) as solve,
        ):
            self.assertEqual(
                remote_candidate(Image.new("L", (100, 40)), {4}, proxy=proxy),
                "ab12",
            )
            self.assertIs(solve.call_args.kwargs["proxy"], proxy)

    def test_disabled_does_not_send_image(self):
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key", SecretStr("")
            ),
            patch("repositories.nfces.captcha.solve_image") as solve,
        ):
            self.assertIsNone(remote_candidate(Image.new("L", (100, 40)), {4}))
            solve.assert_not_called()

    def test_failure_or_invalid_length_falls_back(self):
        with patch(
            "repositories.nfces.captcha.settings.captchaai_api_key", SecretStr("test")
        ):
            for answer in ("ABC", CaptchaAIError("falha")):
                with patch("repositories.nfces.captcha.solve_image") as solve:
                    if isinstance(answer, Exception):
                        solve.side_effect = answer
                    else:
                        solve.return_value = answer
                    self.assertIsNone(remote_candidate(Image.new("L", (100, 40)), {4}))

    def test_valid_candidate_is_used(self):
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch("repositories.nfces.captcha.solve_image", return_value="AB12"),
        ):
            self.assertEqual(remote_candidate(Image.new("L", (100, 40)), {4}), "ab12")

    def test_unexpected_solver_error_is_not_hidden(self):
        with (
            patch(
                "repositories.nfces.captcha.settings.captchaai_api_key",
                SecretStr("test"),
            ),
            patch(
                "repositories.nfces.captcha.solve_image",
                side_effect=RuntimeError("falha inesperada"),
            ),
        ):
            with self.assertRaisesRegex(RuntimeError, "falha inesperada"):
                remote_candidate(Image.new("L", (100, 40)), {4})
