"""Provider routing and outbound boundaries. No external requests or live credentials."""

from contextlib import nullcontext
from io import BytesIO
import os
import socket
from unittest import TestCase
from unittest.mock import Mock, patch

import orjson

from scout.coach import Coach
from scout.coach_model import DEFAULT_MODEL, Model, ModelFailure, _custom_post
from scout.server import create_app
from tests.test_coach import answer
from tests.test_coach_privacy import synthetic


API = dict(base_url="https://model.invalid/v1", key="fixture-secret", model="api-model")


def reply(value):
    return orjson.dumps({"choices": [{"message": {"content": orjson.dumps(value).decode()}}]})


class ApiTests(TestCase):
    def setUp(self):
        scout, rid = synthetic()
        self.enterContext(patch.dict(os.environ, ROUNDSCOPE_COACH_URL="https://preset.invalid/v1",
                                     ROUNDSCOPE_COACH_KEY="private-server-key", ROUNDSCOPE_COACH_MODEL="preset",
                                     ROUNDSCOPE_COACH_ALLOW_REMOTE="1"))
        self.coach = Coach(scout)
        self.app = create_app(scout, coach=self.coach, desktop_api=True)
        self.local = dict(rid=rid, scope="round", lang="zh")
        self.ext = dict(self.local, provider="custom", consent=True, api=API)
        self.probe = dict(provider="custom", consent=True, api=API, lang="zh")
        self.post = self.enterContext(patch("scout.coach_model._custom_post", return_value=reply(answer())))

    def request(self, payload=None, path="/api/coach", **kw):
        raw = orjson.dumps(payload)
        env = dict(HTTP_HOST="127.0.0.1:8765", REMOTE_ADDR="127.0.0.1", HTTP_ORIGIN="http://127.0.0.1:8765",
                   REQUEST_METHOD="GET" if payload is None else "POST", PATH_INFO=path,
                   CONTENT_LENGTH=str(len(raw)), CONTENT_TYPE="application/json")
        env["wsgi.input"] = BytesIO(raw)
        env.update(kw)
        start = Mock()
        result = b"".join(self.app(env, start))
        self.assertNotIn(API["key"].encode(), result)
        self.assertNotIn(b"private-server-key", result)
        status, headers = start.call_args.args
        self.assertEqual(dict(headers)["Cache-Control"], "no-store")
        return int(status[:3]), orjson.loads(result)

    def test_managed_qwen_is_default_even_with_environment(self):
        status, data = self.request(path="/api/coach/status")
        self.assertEqual(status, 200)
        self.assertTrue(data["custom"] and data["local"])
        self.assertEqual(data["model"], DEFAULT_MODEL)
        self.assertEqual(data["configured"], dict(host="preset.invalid", model="preset", ready=True, local=False))
        self.assertEqual(self.coach.model.base, "")
        self.assertEqual(self.coach.model.key, "")
        self.post.assert_not_called()

    def test_no_server_side_cache_for_user_keys(self):
        for scope in ("round", "map", "series"):
            for name in ("api-model", "other"):
                status, data = self.request(dict(self.ext, scope=scope, api=dict(API, model=name)))
                self.assertEqual((status, data["cached"], data["provider"], data["model"]),
                                 (200, False, "custom", name))
                self.assertTrue(data["findings"][0]["refs"])
                url, raw, headers, _ = self.post.call_args.args
                self.assertEqual(url, "https://model.invalid/v1/chat/completions")
                self.assertNotIn(b"PRIVATE", raw)
                self.assertNotIn(API["key"].encode(), raw)
                self.assertEqual(headers["Authorization"], "Bearer " + API["key"])
                self.assertFalse(orjson.loads(raw)["store"])
        self.assertEqual(self.post.call_count, 6)
        self.assertFalse(self.coach.cache)

    def test_legacy_and_preset_cache_are_separate(self):
        for model in (self.coach.model, self.coach.configured):
            model.session = Mock(side_effect=lambda _: nullcontext(None))
            model.complete = Mock(return_value=answer())
        for provider in ("local", "configured"):
            payload = self.local if provider == "local" else dict(self.local, provider=provider, consent=True)
            status, data = self.request(payload)
            self.assertEqual((status, data["provider"], data["cached"]), (200, provider, False))
            self.assertTrue(self.request(payload)[1]["cached"])
        self.assertEqual(len(self.coach.cache), 2)
        self.post.assert_not_called()

    def test_probe_uses_fixed_non_match_message(self):
        self.post.return_value = reply({"ok": True})
        api = dict(API, base_url="https://api.openai.com/v1/chat/completions/")
        status, data = self.request(dict(self.probe, api=api), "/api/coach/test")
        self.assertEqual((status, data["ok"], data["provider"]), (200, True, "custom"))
        url, raw, _, _ = self.post.call_args.args
        self.assertEqual(url, "https://api.openai.com/v1/chat/completions")
        payload = orjson.loads(raw)
        self.assertIn("max_completion_tokens", payload)
        self.assertNotIn("max_tokens", payload)
        self.assertEqual(payload["messages"], [{"role": "user", "content": 'Return only this JSON: {"ok":true}'}])
        self.post.return_value = reply({"ok": False})
        self.assertEqual(self.request(self.probe, "/api/coach/test")[1]["code"], "test")
        self.post.return_value = orjson.dumps({"choices": [{"finish_reason": "length"}]})
        self.assertEqual(self.request(self.probe, "/api/coach/test")[1]["code"], "test")

    def test_no_fallback_and_no_credentials_in_errors(self):
        self.coach.model.session = Mock()
        self.post.side_effect = ModelFailure("auth")
        self.assertEqual(self.request(self.ext)[1]["code"], "auth")
        self.post.side_effect = None
        for key in (API["key"], 'fixture-"key', "fixt\\ure"):
            self.post.return_value = reply(answer(diagnosis="敏感字段不应显示" + key))
            self.assertEqual(self.request(dict(self.ext, api=dict(API, key=key)))[1]["code"], "invalid")
        self.coach.model.session.assert_not_called()
        self.assertFalse(self.coach.cache)

    def test_prohibit_unapproved_or_forwarded_requests(self):
        for consent in (None, False, 1, "yes"):
            self.assertEqual(self.request(dict(self.ext, consent=consent))[0], 403)
        for env in (dict(HTTP_X_FORWARDED_FOR="localhost"), dict(REMOTE_ADDR="203.0.113.12")):
            self.assertFalse(self.request(path="/api/coach/status", **env)[1]["custom"])
            self.assertEqual(self.request(self.ext, **env)[0], 400)
        self.assertEqual(self.request(self.ext, HTTP_ORIGIN="https://other.invalid")[0], 403)
        self.assertEqual(self.request(dict(self.ext, provider="configured"))[0], 400)
        self.assertEqual(self.request(self.ext, "/api/coach/test")[0], 400)
        self.assertEqual(self.request(dict(self.ext, prompts=[]))[0], 400)
        self.app = create_app(self.coach.scout, coach=self.coach, desktop_api=False)
        self.assertEqual(self.request(self.ext)[0], 400)
        self.post.assert_not_called()

    def test_reject_invalid_config_before_network(self):
        invalid = [dict(base_url=value) for value in ("http://model.invalid", "https://localhost",
                   "https://127.0.0.1", "https://[::1]", "https://model.invalid#bad", "https://a@b.invalid",
                   "https://model.invalid?a", "https://model.invalid:99999", "https://model.invalid/\r\nv1")]
        for change in [*invalid, dict(key=""), dict(key="bad\nkey"), dict(key="k"*2049), dict(model=None),
                       dict(model=""), dict(model="m"*129), dict(name="extra")]:
            with self.subTest(change=change):
                self.assertEqual(self.request(dict(self.ext, api=dict(API, **change)))[0], 400)
        self.post.assert_not_called()


class NetworkTests(TestCase):
    def test_nonpublic_or_mixed_dns_rejected_before_connect(self):
        records = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 443))]
        with patch("scout.coach_model.socket.getaddrinfo") as lookup, patch("socket.socket") as connect:
            for address in ("127.0.0.1", "10.0.0.1", "169.254.169.254", "::1", "fc00::1",
                            "::ffff:127.0.0.1", "224.0.0.1", "100.64.0.1"):
                lookup.return_value = records + [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (address, 443))]
                with self.assertRaisesRegex(ModelFailure, "address"):
                    _custom_post(API["base_url"], b"", {}, 0)
            connect.assert_not_called()

    def test_pin_address_keep_tls_hostname_and_reject_redirect(self):
        from time import monotonic
        address = ("8.8.8.8", 443)
        lookup = self.enterContext(patch("socket.getaddrinfo", return_value=[
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", address)]))
        sock = self.enterContext(patch("socket.socket")).return_value
        tls = self.enterContext(patch("ssl.create_default_context")).return_value
        connection = self.enterContext(patch("scout.coach_model.HTTPSConnection")).return_value
        connection.getresponse.return_value.__enter__.return_value.status = 302
        with self.assertRaisesRegex(ModelFailure, "upstream"):
            _custom_post(API["base_url"], b"{}", {}, monotonic()+10)
        lookup.assert_called_once()
        sock.connect.assert_called_once_with(address)
        tls.wrap_socket.assert_called_once_with(sock, server_hostname="model.invalid")
        connection.request.assert_called_once()
        connection.close.assert_called_once()
