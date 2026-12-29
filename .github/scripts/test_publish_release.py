"""Exercise release decisions without a GitHub token or network."""
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from publish_release import publish


class PublishTests(unittest.TestCase):
    def setUp(self):
        self.dist = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, GITHUB_REPOSITORY="test/RoundScope"))
        self.api = self.enterContext(patch("publish_release.request"))
        self.previous = dict(id=1, tag_name="1.1", draft=False, prerelease=False, body=None)

    def assets(self, version):
        names = ["RoundScope.exe", f"RoundScope-{version}-Windows.zip", f"RoundScope-{version}-Source.zip"]
        manifest = ""
        for name in names:
            data = name.encode()
            (self.dist / name).write_bytes(data)
            manifest += f"{sha256(data).hexdigest()}  {name}\r\n"
        (self.dist / "SHA256SUMS.txt").write_bytes(manifest.encode())
        return [dict(name=name, state="uploaded", digest="sha256:" + sha256((self.dist / name).read_bytes()).hexdigest())
                for name in [*names, "SHA256SUMS.txt"]]

    def test_backfill_keeps_latest_and_newer_tag_promotes(self):
        for tag, latest in [("1.0", "false"), ("v1.10.0", "true")]:
            with self.subTest(tag=tag):
                assets = self.assets(tag.removeprefix("v"))
                self.api.side_effect = [
                    {"sha": "ok"}, [self.previous], {"id": 2, "assets": []}, *([{}] * 4),
                    assets, [self.previous], {"sha": "ok"}, {"html_url": "test"},
                ]
                publish(tag, "ok", self.dist)
                self.api.assert_called_with("releases/2", "PATCH", {"draft": False, "make_latest": latest})

    def test_repair_interrupted_upload_and_recheck_tag_before_publication(self):
        assets = self.assets("1.0")
        draft = dict(tag_name="1.0", draft=True, id=2, body="<!-- RoundScope Windows release ok -->",
                     assets=[assets[0], dict(assets[1], state="starter", id=7)])
        self.api.side_effect = [
            {"sha": "ok"}, [draft], None, *([{}] * 3), assets, [self.previous], {"sha": "moved"},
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

    def test_wrong_commit_or_invalid_files_stop_publication(self):
        self.api.side_effect = [{"sha": "moved"}, {"sha": "ok"}, {"sha": "ok"}, [],
                                {"id": 2, "assets": []}, *([{}] * 4), []]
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
