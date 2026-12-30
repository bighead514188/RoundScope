"""Test both target layouts before installing any native build dependencies."""
from contextlib import chdir
import os
from pathlib import Path
import stat
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import package_macos as mac
import smoke_app


class PackageTests(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(root))
        self.enterContext(patch.object(mac, "licenses", return_value=[]))
        Path("desktop.py").write_text("Prepare.cmd", encoding="utf-8")
        mac.OUT.mkdir()
        self.archive = mac.OUT / "RoundScope-2.1-macOS-arm64.zip"

    def app(self):
        mac.LAUNCHER.parent.mkdir()
        mac.LAUNCHER.touch()
        mac.APP_BINARY.parent.mkdir(parents=True)
        mac.APP_BINARY.write_bytes(b'#!/bin/bash\nprintf "%s\\n" "$@"\n')
        (mac.APP / "Contents/Info.plist").write_bytes(b"metadata")
        resources = mac.APP / "Contents/_CodeSignature/CodeResources"
        resources.parent.mkdir()
        resources.write_bytes(b"signature")

    def test_build_and_archive_follow_target_checkout(self):
        mac.BINARY.write_bytes(b"console")
        for gui in (False, True):
            with self.subTest(gui=gui):
                if gui:
                    self.app()
                with patch("package_macos.subprocess.run") as run:
                    mac.build("arm64")
                args = run.call_args.args[0]
                self.assertIn("--onefile", args)
                self.assertIn("--windowed" if gui else "--console", args)
                self.assertEqual("tkinter" in args, not gui)
                mac.package("2.1", "arm64")
                with ZipFile(self.archive) as z:
                    self.assertEqual("RoundScope/RoundScope" in z.namelist(), not gui)
                    self.assertEqual(smoke_app.APP_EXE.as_posix() in z.namelist(), gui)
                    self.assertEqual(b"RoundScope.app" in z.read("RoundScope/START-HERE.txt"), gui)
                    for f in z.infolist():
                        self.assertTrue(stat.S_ISREG(f.external_attr >> 16))
                        expected = f.filename.endswith((".command", "/RoundScope"))
                        self.assertEqual(bool((f.external_attr >> 16) & 0o111), expected)
                    if gui:
                        self.assertEqual(z.read("RoundScope/RoundScope.app/Contents/_CodeSignature/CodeResources"),
                                         b"signature")

    @unittest.skipUnless(Path("/usr/bin/unzip").is_file() and os.name == "posix", "Requires Unix unzip")
    def test_command_arguments_and_permissions_survive_unzip(self):
        self.app()
        mac.package("2.1", "arm64")
        dest = Path("folder with spaces")
        subprocess.run(["/usr/bin/unzip", "-q", self.archive, "-d", dest], check=True)
        for command in ("Start.command", "Prepare.command"):
            output = subprocess.check_output([dest / "RoundScope" / command, "--no-browser", "file name"],
                                             text=True, stdin=subprocess.DEVNULL)
            self.assertEqual(output, "--no-browser\nfile name\n")

    @unittest.skipUnless(os.name == "posix", "Requires Unix symbolic links")
    def test_reject_links_inside_bundle(self):
        self.app()
        (mac.APP / "Contents/linked").symlink_to("Info.plist")
        with self.assertRaisesRegex(ValueError, "Unexpected bundle entry"):
            mac.package("2.1", "arm64")

    def test_only_explicit_display_failure_may_skip_layout_check(self):
        with patch("smoke_app.subprocess.Popen") as spawn:
            for code in (0, 77):
                spawn.return_value.wait.return_value = code
                smoke_app.check_launcher("exe", ".", {})
                self.assertEqual(spawn.call_args.args[0], ["exe", "--check-launcher"])
            spawn.return_value.wait.return_value = 1
            with self.assertRaisesRegex(RuntimeError, "code 1"):
                smoke_app.check_launcher("exe", ".", {})
