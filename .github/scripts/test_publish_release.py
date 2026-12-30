"""Exercise release decisions without a GitHub token or network."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from publish_release import MAC_MANIFEST, publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.dist = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY="test/RoundScope"))
        self.api = self.enterContext(patch("publish_release.request"))
        self.previous = dict(id=1, tag_name="1.1", draft=False, prerelease=False, body=None)

    def assets(self, version, gui=False):
        names = ["RoundScope.exe", f"RoundScope-{version}-Windows.zip", f"RoundScope-{version}-Source.zip"]
        manifest = ""
        for name in names:
            data = name.encode()
            (self.dist / name).write_bytes(data)
            manifest += f"{sha256(data).hexdigest()}  {name}\r\n"
        (self.dist / "SHA256SUMS.txt").write_bytes(manifest.encode())
        names.append("SHA256SUMS.txt")
        mac_manifest = ""
        for arch in ("arm64", "x86_64"):
            name = f"RoundScope-{version}-macOS-{arch}.zip"
            with ZipFile(self.dist / name, "w") as archive:
                binary = "RoundScope.app/Contents/MacOS/RoundScope" if gui else "RoundScope"
                archive.writestr("RoundScope/" + binary, arch.encode())
            data = (self.dist / name).read_bytes()
            names.append(name)
            mac_manifest += f"{sha256(data).hexdigest()}  {name}\n"
        (self.dist / MAC_MANIFEST).write_bytes(mac_manifest.encode())
        return [dict(name=name, state="uploaded", digest="sha256:" + sha256((self.dist / name).read_bytes()).hexdigest())
                for name in [*names, MAC_MANIFEST]]

    def test_backfill_keeps_latest_and_newer_tag_promotes(self):
        for tag, latest in [("1.0", "false"), ("v1.10.0", "true")]:
            with self.subTest(tag=tag):
                gui = tag.startswith("v")
                assets = self.assets(tag.removeprefix("v"), gui=gui)
                self.api.reset_mock()
                self.api.side_effect = [
                    {"sha": "ok"}, [self.previous], {"id": 2, "assets": []}, *([{}] * len(assets)),
                    assets, [self.previous], {"sha": "ok"}, {"html_url": "test"},
                ]
                publish(tag, "ok", self.dist)
                self.api.assert_called_with("releases/2", "PATCH", {"draft": False, "make_latest": latest})
                body = self.api.call_args_list[2].args[2]["body"]
                self.assertEqual("RoundScope.app" in body, gui)
                self.assertEqual("Prepare.cmd" in body, not gui)
                self.assertEqual("Start.command" in body, not gui)

    def test_repair_interrupted_upload_and_recheck_tag_before_publication(self):
        assets = self.assets("1.0")
        draft = dict(tag_name="1.0", draft=True, id=2, body="<!-- RoundScope Windows release ok -->",
                     assets=[assets[0], dict(assets[1], state="starter", id=7)])
        self.api.side_effect = [
            {"sha": "ok"}, [draft], None, *([{}] * (len(assets) - 1)), assets, [self.previous], {"sha": "moved"},
        ]
        with self.assertRaisesRegex(ValueError, "Tag moved"):
            publish("1.0", "ok", self.dist)
        self.api.assert_any_call("releases/assets/7", "DELETE")
        self.assertFalse(any("PATCH" in c.args for c in self.api.call_args_list))

    def test_existing_publication_or_manual_draft_is_never_overwritten(self):
        self.assets("1.1")
        self.api.side_effect = [{"sha": "ok"}, [self.previous]]
        publish("1.1", "ok", self.dist)
        self.api.side_effect = [{"sha": "ok"}, [dict(self.previous, draft=True)]]
        with self.assertRaisesRegex(ValueError, "unrelated draft"):
            publish("1.1", "ok", self.dist)
        self.assertTrue(all(len(c.args) == 1 for c in self.api.call_args_list))

    def test_mac_backfill_preserves_existing_files_notes_and_latest(self):
        assets = self.assets("1.1")
        release = dict(self.previous, html_url="test", assets=assets[:5])
        with ZipFile(self.dist / assets[4]["name"], "a") as archive:
            archive.writestr("RoundScope/START-HERE.txt", "another build")
        self.api.side_effect = [
            {"sha": "ok"}, [release], {}, {}, assets, {"sha": "ok"},
            {"body": "## Windows x64\n\nOriginal\n\n## Changelog\n\nText"}, {},
        ]
        publish("1.1", "ok", self.dist, macos_only=True)
        writes = [c.args for c in self.api.call_args_list if len(c.args) > 1]
        self.assertEqual([c[1] for c in writes], ["POST", "POST", "PATCH"])
        self.assertEqual([c[2].name for c in writes[:2]], [assets[5]["name"], MAC_MANIFEST])
        self.assertIn(assets[4]["digest"][7:], (self.dist / MAC_MANIFEST).read_text())
        self.assertEqual(writes[-1][2].keys(), {"body"})
        body = writes[-1][2]["body"]
        self.assertIn("Original\n\n## macOS", body)
        self.assertIn("/releases/download/1.1/RoundScope-1.1-macOS-arm64.zip", body)
        self.assertTrue(body.endswith("## Changelog\n\nText"))

        self.api.reset_mock()
        self.api.side_effect = [
            {"sha": "ok"}, [dict(release, assets=assets)], assets, {"sha": "ok"}, {"body": body},
        ]
        publish("1.1", "ok", self.dist, macos_only=True)
        self.assertTrue(all(len(c.args) == 1 for c in self.api.call_args_list))

    def test_mac_backfill_rejects_missing_draft_or_conflicting_release(self):
        assets = self.assets("1.1")
        assets[-1]["digest"] = "sha256:" + "0" * 64
        for releases in ([], [dict(self.previous, draft=True)], [dict(self.previous, immutable=True)],
                         [dict(self.previous, assets=assets)]):
            self.api.side_effect = [{"sha": "ok"}, releases]
            with self.assertRaises(ValueError):
                publish("1.1", "ok", self.dist, macos_only=True)
        self.assertTrue(all(len(c.args) == 1 for c in self.api.call_args_list))

    def test_wrong_commit_or_invalid_files_stop_publication(self):
        self.api.side_effect = [{"sha": "moved"}, {"sha": "ok"}, {"sha": "ok"}, [],
                                {"id": 2, "assets": []}, *([{}] * 7), []]
        with self.assertRaisesRegex(ValueError, "Tag moved"):
            publish("1.0", "ok", self.dist)
        self.assets("1.0")
        (self.dist / "RoundScope.exe").write_bytes(b"bad")
        with self.assertRaisesRegex(ValueError, "SHA256SUMS"):
            publish("1.0", "ok", self.dist)
        self.assets("1.0")
        with self.assertRaisesRegex(ValueError, "Remote release assets"):
            publish("1.0", "ok", self.dist)
        self.assertFalse(any("PATCH" in c.args for c in self.api.call_args_list))
