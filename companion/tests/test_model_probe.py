"""Testar a chave antes de salvar: a NVIDIA recusa a conversa (403) mesmo com a chave certa quando a
conta não tem «Public API Endpoints», e um modelo fora de linha responde 410. O teste diz o que
aconteceu, e só bloqueia quando o erro é definitivo."""

from __future__ import annotations

import unittest
from unittest import mock

import httpx

from _loader import load

NV = "https://integrate.api.nvidia.com/v1"
KEY = "nvapi-test-placeholder"


def _fake_post(status: int, body: str):
    def post(self, url, *, headers=None, json=None, **kw):
        return httpx.Response(status, text=body, request=httpx.Request("POST", url))

    return post


class ModelProbeTest(unittest.TestCase):
    def setUp(self):
        _, (self.probe, self.models) = load("model_probe", "models")

    def _call(self, status: int, body: str, base_url: str = NV, model: str = "nvidia/nemotron-3.5-bolt-e4b"):
        with mock.patch.object(httpx.Client, "post", _fake_post(status, body)):
            return self.probe.probe(base_url, model, KEY)

    def test_a_working_key_is_not_blocked(self):
        verdict = self._call(200, '{"choices":[{"message":{"content":"pong"}}]}')
        self.assertTrue(verdict["ok"])
        self.assertFalse(verdict["blocked"])
        self.assertEqual(verdict["code"], "ok")

    def test_nvidia_403_means_the_account_lacks_public_api_endpoints(self):
        verdict = self._call(403, '{"status":403,"title":"Forbidden","detail":"Authorization failed"}')
        self.assertTrue(verdict["blocked"])
        self.assertEqual(verdict["code"], "nvidia_entitlement")
        self.assertIn("Public API Endpoints", verdict["message"])
        self.assertIn("fórum", verdict["message"])

    def test_a_plain_401_is_an_invalid_key(self):
        verdict = self._call(401, '{"error":{"code":"InvalidApiKey"}}', base_url="https://api.example.invalid/v1")
        self.assertTrue(verdict["blocked"])
        self.assertEqual(verdict["code"], "auth")

    def test_a_retired_model_is_blocked_with_the_end_of_life_reason(self):
        verdict = self._call(
            410,
            '{"type":"about:blank","title":"Gone","status":410,"detail":"The model '
            "'nvidia/llama-3.3-nemotron-super-49b-v1.5' has reached its end of life on 2026-08-26\"}",
        )
        self.assertTrue(verdict["blocked"])
        self.assertEqual(verdict["code"], "model_eol")
        self.assertIn("Escolha outro modelo", verdict["message"])

    def test_an_id_nvidia_does_not_serve_is_blocked(self):
        verdict = self._call(404, "404 page not found", model="nvidia/cosmos3-nano")
        self.assertTrue(verdict["blocked"])
        self.assertEqual(verdict["code"], "model_not_found")

    def test_a_404_about_the_model_is_not_a_wrong_address(self):
        verdict = self._call(
            404,
            '{"error":{"message":"Model not found, inaccessible, and/or not deployed","param":"model",'
            '"code":"NOT_FOUND"},"request_id":"r1"}',
            base_url="https://api.fireworks.ai/inference/v1",
            model="accounts/fireworks/models/whatever",
        )
        self.assertTrue(verdict["blocked"])
        self.assertEqual(verdict["code"], "model_not_found")
        self.assertIn("ID de modelo", verdict["message"])

    def test_rate_limit_and_timeouts_do_not_block_saving(self):
        limited = self._call(429, '{"error":{"message":"too many requests"}}')
        self.assertFalse(limited["ok"])
        self.assertFalse(limited["blocked"])
        self.assertEqual(limited["code"], "rate_limit")

        with mock.patch.object(httpx.Client, "post", side_effect=httpx.ConnectTimeout("slow")):
            timed_out = self.probe.probe(NV, "nvidia/nemotron-3.5-bolt-e4b", KEY)
        self.assertFalse(timed_out["ok"])
        self.assertFalse(timed_out["blocked"])
        self.assertEqual(timed_out["code"], "timeout")

    def test_an_openai_reasoning_model_retries_with_max_completion_tokens(self):
        seen: list[dict] = []

        def post(self, url, *, headers=None, json=None, **kw):
            seen.append(dict(json or {}))
            request = httpx.Request("POST", url)
            if len(seen) == 1:
                return httpx.Response(400, json={"error": {"message": "Unsupported parameter: 'max_tokens'. "
                                                                     "Use 'max_completion_tokens' instead."}},
                                      request=request)
            return httpx.Response(200, json={"id": "ok"}, request=request)

        with mock.patch.object(httpx.Client, "post", post):
            verdict = self.probe.probe("https://api.openai.com/v1", "o3-mini", "sk-test-placeholder")
        self.assertTrue(verdict["ok"], verdict)
        self.assertEqual(seen[1].get("max_completion_tokens"), 16)

    def test_a_blocked_key_is_not_saved_as_a_model(self):
        # add_preset imports the probe from the same package the loader built, so patching it here
        # is the call the add actually makes.
        with mock.patch.object(self.probe, "probe", return_value={
            "ok": False, "blocked": True, "code": "nvidia_entitlement",
            "message": "A conta não tem «Public API Endpoints».",
        }):
            with self.assertRaises(ValueError) as raised:
                self.models.add_preset({"kind": "text", "vendor": "nvidia",
                                        "model": "nvidia/nemotron-3.5-bolt-e4b", "api_key": KEY})
        self.assertIn("Public API Endpoints", str(raised.exception))
        self.assertEqual(self.models.read_models()["presets"], {})

    def test_the_health_message_explains_the_nvidia_403(self):
        message = self.models.short_error(
            '403 {"status":403,"title":"Forbidden","detail":"Authorization failed"}', "NVIDIA Nemotron", NV)
        self.assertIn("Public API Endpoints", message)


class CheckMutationTest(unittest.TestCase):
    def test_the_app_can_test_a_key_without_adding_a_model(self):
        import asyncio
        import importlib

        from test_auth_devices import _companion_pkg

        package = _companion_pkg()
        server = importlib.import_module(f"{package}.server")
        probe_module = importlib.import_module(f"{package}.modules.model_probe")
        values = {"vendor": "nvidia", "model": "nvidia/nemotron-3.5-bolt-e4b", "api_key": KEY}
        with mock.patch.object(probe_module, "probe_request", return_value={"ok": True, "blocked": False, "code": "ok"}) as call:
            answer = asyncio.run(server._models_check(None, {"test": values}))
        self.assertTrue(answer["ok"])
        call.assert_called_once_with(values)


if __name__ == "__main__":
    unittest.main()
