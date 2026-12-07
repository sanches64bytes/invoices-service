from unittest import TestCase
from unittest.mock import patch

from pydantic import SecretStr

from services.captchaai import KINDS, CaptchaAIError, solve, solve_image


class CaptchaAITests(TestCase):
    def test_all_kinds_disabled_without_key(self):
        with (
            patch("services.captchaai.settings.captchaai_api_key", SecretStr(" ")),
            patch("services.captchaai.httpx.Client") as client,
        ):
            for kind in KINDS:
                self.assertIsNone(solve(kind))
            client.assert_not_called()

    def test_preserves_enterprise_metadata(self):
        with (
            patch("services.captchaai.settings.captchaai_api_key", SecretStr("test")),
            patch("services.captchaai.httpx.Client") as factory,
            patch("services.captchaai.time.sleep"),
        ):
            client = factory.return_value.__enter__.return_value
            client.post.return_value.json.return_value = {"status": 1, "request": "id"}
            result = {"status": 1, "result": "token", "user_agent": "agent"}
            client.get.return_value.json.return_value = result
            self.assertEqual(
                solve(
                    "recaptcha_v2_enterprise",
                    {
                        "googlekey": "site",
                        "pageurl": "https://example.com",
                    },
                    proxy_parameters={
                        "proxy": "user:pass@proxy.example:8080",
                        "proxytype": "HTTP",
                    },
                ),
                result,
            )
            self.assertEqual(client.post.call_args.kwargs["data"]["enterprise"], "1")
            self.assertEqual(
                client.post.call_args.kwargs["data"]["proxy"],
                "user:pass@proxy.example:8080",
            )
            self.assertEqual(client.post.call_args.kwargs["data"]["proxytype"], "HTTP")

    def test_missing_proxy_rejected_before_network(self):
        with (
            patch("services.captchaai.settings.captchaai_api_key", SecretStr("test")),
            patch("services.captchaai.httpx.Client") as client,
        ):
            with self.assertRaises(CaptchaAIError):
                solve("cloudflare_challenge", {"pageurl": "https://example.com"})
            client.assert_not_called()

    def test_missing_key_never_connects(self):
        with (
            patch("services.captchaai.settings.captchaai_api_key", SecretStr("")),
            patch("services.captchaai.httpx.Client") as client,
        ):
            self.assertIsNone(solve_image(b""))
            client.assert_not_called()

    def test_polls_until_solved(self):
        with (
            patch("services.captchaai.settings.captchaai_api_key", SecretStr("test")),
            patch("services.captchaai.httpx.Client") as factory,
            patch("services.captchaai.time.sleep"),
        ):
            client = factory.return_value.__enter__.return_value
            client.post.return_value.json.return_value = {"status": 1, "request": "id"}
            client.get.return_value.json.side_effect = [
                {"status": 0, "request": "CAPCHA_NOT_READY"},
                {"status": 1, "request": "ABC"},
            ]
            self.assertEqual(solve_image(b"x" * 100), "ABC")
            self.assertEqual(client.get.call_count, 2)
