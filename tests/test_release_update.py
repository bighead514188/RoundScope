"""All HTTP and release packages are simulated. No live service or installer is used."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from scout import release_update as update

RELEASES = "https://github.com/bighead514188/RoundScope/releases"
ASSET = "https://release-assets.githubusercontent.com/github-production-release-asset/1512759191/ab-cd?sig=opaque"
APP = "RoundScope/RoundScope.app/"
MAIN = APP + "Contents/MacOS/RoundScope"
EXE = b"Simulated RoundScope executable"


def metadata(tag="v2.1", name="RoundScope.exe", data=EXE):
    asset = dict(name=name, state="uploaded", size=len(data), digest="sha256:" + sha256(data).hexdigest(),
                 browser_download_url=f"{RELEASES}/download/{tag}/{name}")
    return dict(tag_name=tag, html_url=f"{RELEASES}/tag/{tag}", draft=False, prerelease=False, assets=[asset])


def archive(*entries):
    result = BytesIO()
    with ZipFile(result, "w") as z:
        for name, mode in entries:
            info = ZipInfo(name)
            # Preserve even deliberately malformed entries. ZipInfo normalizes backslashes on Windows.
            info.filename = name
            info.create_system = 3
            info.external_attr = mode << 16
            z.writestr(info, EXE, compress_type=ZIP_DEFLATED)
    return result.getvalue()


def http(data=b"", status=200, **headers):
    response = BytesIO(data)
    response.status = status
    response.getheader = headers.get
    return response


class UpdateTests(TestCase):
    def setUp(self):
        self.proxies = self.enterContext(patch.object(update, "getproxies", return_value={}))
        self.conn = self.enterContext(patch.object(update, "HTTPSConnection"))
        self.enterContext(patch.object(update.ssl, "create_default_context"))
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.stop = Event()
        self.progress = Mock()

    def feed(self, *responses):
        self.conn.return_value.getresponse.side_effect = responses

    def check(self, info, current="2.0", target="windows-x64"):
        self.feed(http(json.dumps(info).encode()))
        return update.latest(current, target)

    def stage(self, release):
        return update.stage(release, self.root, self.progress, self.stop)

    def test_stable_numeric_tags_and_architectures(self):
        self.assertIsNone(self.check(metadata("2.0.0")))
        self.assertIsNone(self.check(metadata("v2.0"), current="2.0.0"))
        self.assertIsNone(self.check(metadata("v2.9.9"), current="v2.10"))
        for arch in ("arm64", "x86_64"):
            name = f"RoundScope-2.10.1-macOS-{arch}.zip"
            release = self.check(metadata("v2.10.1", name), current="2.9", target="macos-" + arch)
            self.assertEqual((release.version, release.name), ("2.10.1", name))
        self.assertEqual(self.conn.call_args.args, ("api.github.com",))
        self.assertEqual(self.conn.return_value.request.call_args.args,
                         ("GET", "/repos/bighead514188/RoundScope/releases/latest"))
        for tag in ("2", "2.1.0-beta", "V1.0", "2.1/../evil", "02.1", "2.1\n"):
            with self.assertRaises(ValueError):
                self.check(metadata(tag))
        for current, target in (("1.0", "windows"), ("latest", "windows-x64")):
            with self.assertRaises(ValueError):
                update.latest(current, target)

    def test_https_tunnel_keeps_the_release_origin(self):
        self.proxies.return_value = {"https": "http://proxy.example:8080"}
        with patch.object(update, "proxy_bypass", return_value=False):
            self.assertEqual(self.check(metadata()).name, "RoundScope.exe")
        self.assertEqual(self.conn.call_args.args, ("proxy.example", 8080))
        self.conn.return_value.set_tunnel.assert_called_once_with("api.github.com", 443)

    def test_untrusted_or_ambiguous_metadata(self):
        for change in (dict(prerelease=True), dict(draft=True), dict(html_url="https://example.org"),
                       dict(assets=[]), dict(assets=metadata()["assets"] * 2)):
            with self.assertRaises(ValueError):
                self.check(metadata() | change)
        for change in (dict(name="other.exe"), dict(state="new"), dict(size=-1), dict(size=True),
                       dict(size=2**31), dict(digest=None), dict(digest="sha256:" + "g" * 64),
                       dict(digest="md5:" + "a" * 64), dict(browser_download_url="https://github.com/other")):
            info = metadata()
            info["assets"][0].update(change)
            with self.assertRaises(ValueError):
                self.check(info)
        self.feed(http(b"x" * (1024 * 1024 + 1)))
        with self.assertRaisesRegex(ValueError, "limit"):
            update.latest("1.0", "windows-x64")

    def test_verified_windows_download_and_progress(self):
        release = self.check(metadata())
        self.feed(http(status=302, Location=ASSET), http(EXE, **{"Content-Length": str(len(EXE))}))
        with patch.object(update, "_CHUNK", 7):
            output = self.stage(release)
        self.assertEqual(self.conn.call_args_list[1].args, ("github.com",))
        self.assertEqual(self.conn.return_value.request.call_args_list[1].args,
                         ("GET", "/bighead514188/RoundScope/releases/download/v2.1/RoundScope.exe"))
        self.assertEqual(self.conn.call_args.args, ("release-assets.githubusercontent.com",))
        self.assertEqual(output, self.root / "RoundScope.exe")
        self.assertEqual(output.read_bytes(), EXE)
        self.assertEqual(list(self.root.iterdir()), [output])
        self.assertGreater(self.progress.call_count, 1)
        self.progress.assert_called_with(len(EXE), len(EXE))
        with self.assertRaises(ValueError):
            self.stage(release)
        self.assertEqual(output.read_bytes(), EXE)

    def test_only_one_release_redirect_and_no_api_redirect(self):
        self.feed(http(status=302, Location=ASSET))
        with self.assertRaises(OSError):
            update.latest("2.0", "windows-x64")
        release = self.check(metadata())
        for location in (ASSET.replace("https:", "http:"), ASSET.replace("1512759191", "1"),
                         ASSET.replace(".com", ".com.example.org"), ASSET.replace(".com", ".com@localhost"),
                         ASSET.replace(".com", ".com:9000"), "file:///tmp/release", "/redirect"):
            self.feed(http(status=302, Location=location))
            before = self.conn.call_count
            with self.assertRaises(ValueError):
                self.stage(release)
            self.assertEqual(self.conn.call_count, before + 1)
        self.feed(http(status=302, Location=ASSET), http(status=307, Location=ASSET))
        with self.assertRaises(OSError):
            self.stage(release)
        self.assertFalse(list(self.root.iterdir()))

    def test_unknown_length_integrity_and_cancel(self):
        release = self.check(metadata())
        for response in (http(EXE[:-1]), http(EXE + b"!"), http(b"?" * len(EXE)),
                         http(EXE, **{"Content-Length": "1"})):
            self.feed(response)
            with self.assertRaises(ValueError):
                self.stage(release)
            self.assertFalse(list(self.root.iterdir()))
        self.feed(http(EXE))
        self.progress.side_effect = lambda *_: self.stop.set()
        with self.assertRaises(InterruptedError):
            self.stage(release)
        self.assertFalse(list(self.root.iterdir()))
        self.conn.reset_mock()
        with self.assertRaises(InterruptedError):
            self.stage(release)
        self.conn.assert_not_called()
        self.stop.clear()
        with patch.object(update, "monotonic", side_effect=[1, 605]), self.assertRaises(TimeoutError):
            self.stage(release)

    def test_cancel_while_waiting_for_http(self):
        release = self.check(metadata())

        def interrupted_request():
            self.stop.set()
            raise TimeoutError

        self.conn.return_value.getresponse.side_effect = interrupted_request
        with self.assertRaises(InterruptedError):
            self.stage(release)
        self.assertFalse(list(self.root.iterdir()))

    def mac(self, *entries):
        payload = archive(*entries)
        info = metadata(name="RoundScope-2.1-macOS-arm64.zip", data=payload)
        release = self.check(info, target="macos-arm64")
        self.feed(http(payload))
        return self.stage(release)

    def test_only_mac_app_extracted(self):
        app = self.mac((MAIN, 0o100755), (APP + "Contents/Info.plist", 0o100644),
                       ("RoundScope/arena.duckdb", 0o100644), ("RoundScope/Prepare.command", 0o100755))
        self.assertEqual(app, self.root / "RoundScope.app")
        self.assertEqual(list(self.root.iterdir()), [app])
        binary = app / "Contents/MacOS/RoundScope"
        self.assertEqual(binary.read_bytes(), EXE)
        self.assertTrue((app / "Contents/Info.plist").is_file())
        if os.name != "nt":
            self.assertTrue(binary.stat().st_mode & stat.S_IXUSR)

    def test_mac_unsafe_members_and_expansion_limit(self):
        for entry in ((APP + "../escape", 0o100644), (APP + "Contents/link", 0o120777),
                      (APP + "Contents\\file", 0o100644), (APP + "Contents/fifo", 0o010644),
                      ("/absolute", 0o100755), (APP + "contents/macos/roundscope", 0o100755)):
            with self.subTest(entry=entry), self.assertRaises(ValueError):
                self.mac((MAIN, 0o100755), entry)
            self.assertFalse(list(self.root.iterdir()))
        with self.assertRaises(ValueError):
            self.mac((MAIN, 0o100644))
        with self.assertRaises(ValueError):
            self.mac(("RoundScope/other", 0o100755))
        with patch.object(update, "_MAX_EXPANDED", 10), self.assertRaises(ValueError):
            self.mac((MAIN, 0o100755))
        self.assertFalse(list(self.root.iterdir()))
