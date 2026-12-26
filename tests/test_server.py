import gzip
import json
import os
import sys
import unittest
from contextlib import redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from scout.server import create_app, main


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.web = Path(self.enterContext(TemporaryDirectory()))
        (self.web / "index.html").write_text("RoundScope")
        (self.web / "data.csv").write_text("secret")
        self.scout = Mock()
        self.scout.catalog.return_value = {"teams": ["C9"]}
        self.scout.report.return_value = {"text": "a" * 2000}
        self.scout.replay.return_value = {"events": []}
        self.app = create_app(self.scout, self.web, limit=1)

    def get(self, url, **kwargs):
        path, _, query = url.partition("?")
        env = dict(PATH_INFO=path, QUERY_STRING=query, HTTP_HOST="127.0.0.1:8765",
                   REQUEST_METHOD="GET")
        env.update(kwargs)
        start = Mock()
        body = b"".join(self.app(env, start))
        status, headers = start.call_args.args
        return int(status[:3]), dict(headers), body

    def test_static(self):
        status, headers, body = self.get("/")
        self.assertEqual((status, body), (200, b"RoundScope"))
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertEqual(self.get("/", REQUEST_METHOD="HEAD")[2], b"")
        for path in ("/../index.html", "/data.csv", "/.env", "/..\\index.html", "//index.html"):
            self.assertEqual(self.get(path)[0], 404)

    def test_report(self):
        url = "/api/report?team=C9&map=A%20B"
        status, headers, body = self.get(url, HTTP_ACCEPT_ENCODING="br, gzip")
        self.assertEqual(status, 200)
        self.scout.report.assert_called_once_with({"team": "C9", "map": "A B"})
        self.assertEqual(json.loads(gzip.decompress(body)), self.scout.report.return_value)
        status, _, body = self.get(url, HTTP_ACCEPT_ENCODING="gzip",
                                   HTTP_IF_NONE_MATCH=headers["ETag"])
        self.assertEqual((status, body), (304, b""))
        self.assertNotIn("Content-Encoding", self.get(url, HTTP_ACCEPT_ENCODING="gzip;q=0")[1])

    def test_routes(self):
        self.assertEqual(json.loads(self.get("/api/catalog")[2]), {"teams": ["C9"]})
        self.assertEqual(self.get("/api/replay")[0], 400)
        self.assertEqual(self.get("/api/replay?rid=1")[0], 200)
        self.scout.replay.assert_called_once_with("1")
        self.scout.replay.side_effect = KeyError("unknown")
        self.assertEqual(self.get("/api/replay?rid=2")[0], 404)
        self.scout.report.side_effect = ValueError("invalid map")
        self.assertEqual(self.get("/api/report")[0], 400)
        self.scout.report.side_effect = RuntimeError("internal secret")
        with self.assertLogs(level="ERROR"):
            status, _, body = self.get("/api/report")
        self.assertEqual(status, 500)
        self.assertNotIn(b"secret", body)

    def test_limit(self):
        self.scout.report.side_effect = lambda _: {"busy": self.get("/api/catalog")[0]}
        self.assertEqual(json.loads(self.get("/api/report")[2]), {"busy": 503})
        self.assertEqual(self.get("/api/catalog")[0], 200)

    def test_access(self):
        self.assertEqual(self.get("/", HTTP_HOST="other.test")[0], 403)
        self.assertEqual(self.get("/", HTTP_SEC_FETCH_SITE="cross-site")[0], 403)
        navigation = dict(HTTP_SEC_FETCH_SITE="cross-site", HTTP_SEC_FETCH_MODE="navigate")
        self.assertEqual(self.get("/", **navigation)[0], 200)
        self.assertEqual(self.get("/api/catalog", **navigation)[0], 403)
        self.assertEqual(self.get("/", REQUEST_METHOD="POST")[0], 405)
        self.app = create_app(self.scout, self.web, password="test")
        for path in ("/", "/api/health", "/api/report"):
            self.assertEqual(self.get(path)[0], 401)
            self.assertEqual(self.get(path, HTTP_AUTHORIZATION="Basic c2NvdXQ6dGVzdA==")[0], 200)

    def test_nonlocal_password_required(self):
        with patch.dict(os.environ, ROUNDSCOPE_PASSWORD=""), redirect_stderr(StringIO()) as err:
            with patch.object(sys, "argv", ["server", "--host", "0.0.0.0"]):
                with self.assertRaises(SystemExit):
                    main()
            self.assertIn("ROUNDSCOPE_PASSWORD", err.getvalue())
