"""Check release labels in temporary copies without needing Git history or a network."""

from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from stamp_version import LABELS, stamp


class StampTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[2]
        self.root = Path(self.enterContext(TemporaryDirectory()))
        for name in (*LABELS, "docs/validation.md", "web/board-store.js"):
            path = self.root / name
            path.parent.mkdir(exist_ok=True, parents=True)
            copyfile(source / name, path)

    def test_version_formats_and_repeatability(self):
        launcher = self.root / "tools/Prepare.cmd"
        launcher.write_bytes(launcher.read_text(encoding="utf-8").replace("\n", "\r\n").encode())
        history = (self.root / "docs/validation.md").read_bytes()
        storage = (self.root / "web/board-store.js").read_bytes()
        for version, catalog in (("12.34", "12.34.0"), ("12.34.5", "12.34.5"), ("12.34.0", "12.34.0")):
            with self.subTest(version=version):
                stamp(self.root, version)
                self.assertIn(f'PREFIX = "RoundScope-{version}-"'.encode(),
                              (self.root / "tools/package_release.py").read_bytes())
                self.assertIn(f'version="{catalog}"'.encode(), (self.root / "scout/service.py").read_bytes())
                self.assertTrue((self.root / "README.md").read_bytes().startswith(f"# RoundScope {version}　".encode()))
                self.assertEqual((self.root / "web/app.js").read_bytes().count(version.encode()), 3)
                self.assertTrue(any(f"\r\n{cmd} RoundScope {version} -".encode() in launcher.read_bytes()
                                    for cmd in ("echo", "rem")))
                with patch.object(Path, "write_bytes", side_effect=AssertionError):
                    self.assertEqual(stamp(self.root, version), 0)
        self.assertEqual((self.root / "docs/validation.md").read_bytes(), history)
        self.assertEqual((self.root / "web/board-store.js").read_bytes(), storage)

    def test_console_and_graphical_launchers(self):
        batch = self.root / "tools/Prepare.cmd"
        module = self.root / "scout/__init__.py"
        for cmd, label in (("echo", '"""RoundScope {} – local analysis."""'), ("rem", '__version__ = "{}"')):
            with self.subTest(cmd=cmd):
                line = f"@echo off\r\n{cmd} RoundScope 1.0 - test\r\n"
                batch.write_bytes(line.encode())
                module.write_text(label.format("1.0"), encoding="utf-8")
                stamp(self.root, "3.4.5")
                self.assertEqual(batch.read_bytes(), line.replace("1.0", "3.4.5").encode())
                self.assertEqual(module.read_text(encoding="utf-8"), label.format("3.4.5"))

    def test_bad_tag_or_label_never_partially_stamps(self):
        for invalid in ("1", "v1.2", "01.2", "1.02.3", "1.2-rc", "1.2.3.4", "1.2\n", "../1.2"):
            with self.subTest(version=invalid), self.assertRaises(ValueError):
                stamp(self.root, invalid)
        app = self.root / "web/app.js"
        original = app.read_bytes()
        for malformed in (b"", original * 2):
            app.write_bytes(malformed)
            with patch.object(Path, "write_bytes", side_effect=AssertionError):
                with self.assertRaisesRegex(ValueError, "web/app.js"):
                    stamp(self.root, "12.34")


if __name__ == "__main__":
    unittest.main()
