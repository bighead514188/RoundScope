"""Coach HTTP boundaries, with no model process, network access or match files."""

import json
import os
import unittest
from http.client import IncompleteRead
from io import BytesIO
from subprocess import TimeoutExpired
from unittest.mock import MagicMock, Mock, patch
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request

from scout import coach_model as transport
from scout.coach import Coach, ERRORS, ModelFailure
from scout.server import create_app


class CoachRoutes(unittest.TestCase):
    payload = {"rid": "test-round", "scope": "map", "lang": "zh"}

    def setUp(self):
        self.coach = Mock()
        self.coach.status.return_value = {"model": "test", "ready": True, "local": True}
        self.coach.analyze.return_value = {"summary": "测验"}
        self.app = create_app(Mock(), coach=self.coach)

    def request(self, path="/api/coach", method="POST", raw=None, **overrides):
        if raw is None:
            raw = json.dumps(self.payload).encode()
        env = dict(PATH_INFO=path, REQUEST_METHOD=method, HTTP_HOST="127.0.0.1:8765",
                   CONTENT_TYPE="application/json; charset=utf-8", CONTENT_LENGTH=str(len(raw)))
        env["wsgi.input"] = BytesIO(raw)
        env.update(overrides)
        start = Mock()
        body = b"".join(self.app(env, start))
        status, headers = start.call_args.args
        return int(status[:3]), dict(headers), json.loads(body) if body else None

    def test_access_controls_apply_before_model_calls(self):
        for path, method in [("/api/coach", "POST"), ("/api/coach/status", "GET")]:
            for headers in (dict(HTTP_HOST="example.invalid"),
                            dict(HTTP_SEC_FETCH_SITE="cross-site"), dict(HTTP_SEC_FETCH_SITE="same-site")):
                self.assertEqual(self.request(path, method, **headers)[0], 403)
        self.app = create_app(Mock(), password="test", coach=self.coach)
        for path, method in [("/api/coach", "POST"), ("/api/coach/status", "GET")]:
            self.assertEqual(self.request(path, method)[0], 401)
        self.coach.analyze.assert_not_called()
        self.coach.status.assert_not_called()
        auth = {"HTTP_AUTHORIZATION": "Basic c2NvdXQ6dGVzdA=="}
        self.assertEqual(self.request("/api/coach/status", "GET", **auth)[2],
                         self.coach.status.return_value)
        self.assertEqual(self.request(**auth)[0], 200)

    def test_pregame_shares_post_only_and_consent_guards(self):
        path = "/api/coach/counter"
        self.coach.counterplay.return_value = {"plan": 1}
        scope = dict(team="0", opponent="1", side="attacker", map="lotus", card="example")
        data = dict(scope=scope, lang="zh")
        raw = json.dumps(data).encode()
        self.assertEqual(self.request(path, "GET")[0], 405)
        self.assertEqual(self.request(path, raw=raw, HTTP_ORIGIN="https://example.org")[0], 403)
        external = json.dumps(data | dict(provider="configured")).encode()
        self.assertEqual(self.request(path, raw=external)[0], 403)
        self.coach.counterplay.assert_not_called()
        status, headers, result = self.request(path, raw=raw)
        self.assertEqual((status, headers["Cache-Control"], result), (200, "no-store", {"plan": 1}))
        self.coach.counterplay.assert_called_once_with(scope, "zh")
        self.coach.analyze.assert_not_called()

    def test_bad_envelopes_do_not_reach_coach(self):
        for method in ("GET", "HEAD", "PUT"):
            status, headers, _ = self.request(method=method)
            self.assertEqual((status, headers["Allow"]), (405, "POST"))
        self.assertEqual(self.request("/api/coach/status")[0], 405)
        self.assertEqual(self.request(CONTENT_TYPE="text/plain")[0], 415)
        for size in ("", "0", "-1", "8193", "abc"):
            self.assertEqual(self.request(CONTENT_LENGTH=size)[0], 400)
        self.assertEqual(self.request(QUERY_STRING="rid=other")[0], 400)
        extra = json.dumps(dict(self.payload, model="other")).encode()
        for raw in (b"{", b"null", b"[]", b"{}", b'{"rid":"r"}', extra):
            self.assertEqual(self.request(raw=raw)[0], 400)
        self.coach.analyze.assert_not_called()

    def test_maximum_body_and_no_response_cache(self):
        raw = json.dumps(self.payload).encode().ljust(8192)
        status, headers, data = self.request(raw=raw)
        self.coach.analyze.assert_called_once_with("test-round", "map", "zh")
        self.assertEqual((status, data), (200, self.coach.analyze.return_value))
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertNotIn("ETag", headers)

    def test_parameter_validation_and_unknown_round(self):
        model = Mock()
        self.app = create_app(Mock(), coach=Coach(Mock(rows={}), model))
        for change in (dict(rid=None), dict(rid=""), dict(rid="x"*257),
                       dict(lang="fr"), dict(scope=[]), dict(scope="all")):
            raw = json.dumps(dict(self.payload, **change)).encode()
            self.assertEqual(self.request(raw=raw)[0], 400)
        self.assertEqual(self.request()[0], 404)
        model.session.assert_not_called()

    def test_localized_model_failures(self):
        codes = {"setup": 503, "busy": 429, "startup": 503, "auth": 502, "upstream": 502,
                 "timeout": 504, "invalid": 502}
        for code, expected in codes.items():
            self.coach.analyze.side_effect = ModelFailure(code)
            for lang in ("zh", "en"):
                with self.subTest(code=code, lang=lang):
                    raw = json.dumps(dict(self.payload, lang=lang)).encode()
                    status, headers, data = self.request(raw=raw)
                    self.assertEqual(status, expected)
                    self.assertEqual(headers["Cache-Control"], "no-store")
                    self.assertEqual(data, {"error": ERRORS[code][1 if lang == "zh" else 2], "code": code})

    def test_unexpected_failure_redacts_details(self):
        self.coach.analyze.side_effect = RuntimeError("private-placeholder")
        with self.assertLogs(level="ERROR") as logs:
            status, headers, data = self.request()
        self.assertEqual(status, 500)
        self.assertNotIn("private-placeholder", str((headers, data, logs.output)))


class ModelTransport(unittest.TestCase):
    def model(self, url="http://localhost:8000/v1", *, remote=False, name="fixture"):
        with patch.dict(os.environ, ROUNDSCOPE_COACH_URL=url, ROUNDSCOPE_COACH_MODEL=name,
                        ROUNDSCOPE_COACH_KEY="fixture-key", ROUNDSCOPE_COACH_ALLOW_REMOTE=str(int(remote))):
            model = transport.Model.from_environment() if url else transport.Model()
        model.http.open = MagicMock()
        return model

    def setUp(self):
        self.enterContext(patch.object(transport, "monotonic", return_value=100))

    @staticmethod
    def complete(model, deadline=120):
        with model.session(deadline) as session:
            return model.complete(session, [{"role": "user", "content": "test"}], {}, deadline)

    def test_endpoint_policy_and_status(self):
        for url, allow in [("https://model.invalid", False), ("http://model.invalid", True),
                           ("file:///tmp", True), ("https://user:pass@model.invalid", True),
                           ("http://localhost:0", False), ("http://127.0.0.1:bad", False),
                           ("https://model.invalid/v1?key=x", True), ("http://localhost/#x", False)]:
            with self.subTest(url=url):
                model = self.model(url, remote=allow)
                self.assertFalse(model.status()["ready"])
                with self.assertRaisesRegex(ModelFailure, "^setup$"):
                    self.complete(model)
                model.http.open.assert_not_called()
        for name in ("", "x"*129):
            self.assertFalse(self.model(name=name).status()["ready"])
        for host in ("localhost", "127.0.0.1", "[::1]"):
            self.assertEqual(self.model(f"http://{host}/v1").status(),
                             {"ready": True, "model": "fixture", "local": True})

    def test_remote_request_uses_server_config_and_short_budget(self):
        model = self.model("https://model.invalid/v1/", remote=True)
        self.assertEqual(model.status(), {"ready": True, "model": "fixture", "local": False})
        response = model.http.open.return_value.__enter__.return_value
        response.read.return_value = b'{"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}'
        self.assertEqual(self.complete(model), {})
        request = model.http.open.call_args.args[0]
        self.assertEqual(model.http.open.call_args.kwargs["timeout"], 20)
        self.assertEqual(request.full_url, "https://model.invalid/v1/chat/completions")
        self.assertEqual(request.get_header("Authorization"), "Bearer fixture-key")
        self.assertNotIn(b"fixture-key", request.data)
        payload = json.loads(request.data)
        self.assertFalse(payload["store"])
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["model"], "fixture")
        self.assertNotIn("schema", payload["response_format"])
        response.read.assert_called_once_with(131073)

    def test_redirect_has_no_follow_up_request(self):
        model = self.model()
        handlers = [h for h in model.http.handlers if isinstance(h, HTTPRedirectHandler)]
        self.assertEqual(len(handlers), 1)
        req = Request(model.base, headers={"Authorization": "Bearer fixture-key"})
        for status in (301, 302, 303, 307, 308):
            self.assertIsNone(handlers[0].redirect_request(req, None, status, "redirect", {},
                                                         "https://other.invalid/"))
        model.http.open.assert_not_called()

    def test_timeout_and_transport_errors(self):
        model = self.model()
        with self.assertRaisesRegex(ModelFailure, "^timeout$"):
            self.complete(model, deadline=100)
        model.http.open.assert_not_called()
        for exc, code in [(TimeoutError(), "timeout"), (URLError(TimeoutError()), "timeout"),
                          (URLError(OSError()), "upstream"), (OSError("private-placeholder"), "upstream")]:
            model.http.open.side_effect = exc
            with self.assertRaisesRegex(ModelFailure, f"^{code}$"):
                self.complete(model)
        for status in (302, 401, 403, 503):
            body = BytesIO(b"private-placeholder")
            model.http.open.side_effect = HTTPError(model.base, status, "private-placeholder", {}, body)
            code = "auth" if status in (401, 403) else "upstream"
            with self.assertRaisesRegex(ModelFailure, f"^{code}$"):
                self.complete(model)
            self.assertTrue(body.closed)

    def test_interrupted_response_is_an_upstream_failure(self):
        model = self.model()
        response = model.http.open.return_value.__enter__.return_value
        response.read.side_effect = IncompleteRead(b"private-placeholder", 8)
        with self.assertRaisesRegex(ModelFailure, "^upstream$"):
            self.complete(model)

    def test_managed_session_is_loopback_only_and_always_cleans_up(self):
        model = self.model("")
        self.enterContext(patch.object(model, "status", return_value={"ready": True}))
        socket = self.enterContext(patch.object(transport.socket, "socket"))
        listener = socket.return_value.__enter__.return_value
        listener.getsockname.return_value = ("127.0.0.1", 12345)
        start = self.enterContext(patch.object(transport.subprocess, "Popen"))
        process = start.return_value
        process.poll.return_value = None
        process.wait.side_effect = [TimeoutExpired("test", 3), 0]
        self.enterContext(patch.dict(os.environ, ROUNDSCOPE_PASSWORD="private-placeholder",
                                     LLAMA_API_KEY="old-key", GGML_TEST="not-forwarded"))
        model.http.open.return_value.__enter__.return_value.status = 200
        with self.assertRaisesRegex(RuntimeError, "^test interruption$"):
            with model.session(120) as (base, key):
                self.assertEqual(base, "http://127.0.0.1:12345/v1")
                listener.bind.assert_called_once_with(("127.0.0.1", 0))
                command = start.call_args.args[0]
                env = start.call_args.kwargs["env"]
                self.assertEqual(command[command.index("--host")+1], "127.0.0.1")
                self.assertIn("--offline", command)
                self.assertNotIn("ROUNDSCOPE_PASSWORD", env)
                self.assertNotIn("GGML_TEST", env)
                self.assertNotIn(key, command)
                self.assertNotEqual(key, "old-key")
                self.assertEqual(env["LLAMA_API_KEY"], key)
                probe = model.http.open.call_args.args[0]
                self.assertEqual(probe.get_header("Authorization"), "Bearer " + key)
                raise RuntimeError("test interruption")
        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    def test_malformed_truncated_and_oversize_results(self):
        model = self.model()
        response = model.http.open.return_value.__enter__.return_value
        for raw in (b"?", b'{"choices":[]}', b'{"choices":[{"message":{"content":null}}]}',
                    b'{"choices":[{"finish_reason":"length","message":{"content":"{}"}}]}',
                    b'{"choices":[{"message":{"content":"{}"}}]}'.ljust(131073)):
            response.read.return_value = raw
            with self.assertRaisesRegex(ModelFailure, "^invalid$"):
                self.complete(model)
