"""Exercise the installation filesystem with inert files and mocked child processes."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch

from scout import desktop_update as update, launcher
from scout.release_update import Release


class DesktopUpdateTests(TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.db = self.root / "arena.duckdb"
        self.db.write_bytes(b"original")
        self.work = Path(mkdtemp(prefix=update.WORK, dir=self.root))
        self.spawn = self.enterContext(patch.object(update.subprocess, "Popen"))
        self.verify = self.enterContext(patch.object(update.subprocess, "run"))
        self.current = self.root / "RoundScope.exe"
        self.staged = self.work / "RoundScope.exe"
        self.helper = self.work / "Installer.exe"
        self.current.write_bytes(b"previous")
        self.staged.write_bytes(b"new")

    def tearDown(self):
        self.assertEqual(self.db.read_bytes(), b"original")

    def test_frozen_paths_and_targets(self):
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "platform", "win32"), \
                patch.object(sys, "executable", str(self.current)):
            self.assertEqual(update.installation(), (self.current, "windows-x64"))
            self.assertEqual(update.directory(), self.db.parent)
            with patch.object(sys, "executable", str(self.root / "renamed.exe")):
                self.assertEqual(update.installation(), (None, None))
        app = self.root / "RoundScope.app"
        with patch.object(sys, "frozen", True, create=True), patch.object(sys, "platform", "darwin"), \
                patch.object(sys, "executable", str(app / update.MAC_EXECUTABLE)):
            for arch in ("arm64", "x86_64"):
                with patch.object(update.platform, "machine", return_value=arch):
                    self.assertEqual(update.installation(), (app, "macos-" + arch))
                    self.assertEqual(update.directory(), self.db.parent)

    def test_failed_preflight_leaves_old_program_and_cleans_staging(self):
        def stage(release, folder, progress, cancel):
            path = folder / release.name
            path.write_bytes(b"broken")
            return path

        release = Release("v2.1", "windows-x64", 6, "0"*64)
        before = set(self.root.iterdir())
        self.verify.side_effect = subprocess.CalledProcessError(1, "preflight")
        with patch.object(update.release_update, "stage", stage), self.assertRaises(subprocess.CalledProcessError):
            update.download(self.current, release, Mock(), Event())
        self.assertEqual(self.verify.call_args.args[0][1], "--check-launcher")
        env = self.verify.call_args.kwargs["env"]
        self.assertEqual(env["ROUNDSCOPE_CHECK_VERSION"], "2.1")
        self.assertEqual(env["PYINSTALLER_RESET_ENVIRONMENT"], "1")
        self.assertEqual(set(self.root.iterdir()), before)
        self.assertEqual(self.current.read_bytes(), b"previous")
        self.spawn.assert_not_called()

    def test_mac_swap_and_relaunch(self):
        for fail in (True, False):
            with self.subTest(fail=fail):
                app = self.root / "RoundScope.app"
                new = self.work / "RoundScope.app"
                for path, data in ((app, b"previous"), (new, b"new")):
                    binary = path / update.MAC_EXECUTABLE
                    binary.parent.mkdir(parents=True, exist_ok=True)
                    binary.write_bytes(data)
                self.spawn.side_effect = OSError("locked") if fail else None
                if fail:
                    with self.assertRaises(OSError):
                        update.install(app, new)
                else:
                    update.install(app, new)
                self.assertFalse(self.work.exists())
                binary = app / update.MAC_EXECUTABLE
                self.assertEqual(self.spawn.call_args.args[0], [binary])
                self.assertEqual(binary.read_bytes(), b"previous" if fail else b"new")

    def test_windows_locked_until_exit_and_cleanup(self):
        update.install(self.current, self.staged)
        self.assertEqual(self.spawn.call_args.args[0], [self.helper, "--finish-update"])
        self.assertEqual(self.helper.read_bytes(), b"previous")
        self.assertEqual(self.current.read_bytes(), b"previous")
        replace = self.staged.replace
        attempts = []

        def locked_then_ok(target):
            attempts.append(target)
            if len(attempts) == 1:
                raise PermissionError("still running")
            return replace(target)

        with patch.object(Path, "replace", side_effect=locked_then_ok), patch.object(update.time, "sleep"):
            update.finish_windows(self.helper)
        self.assertEqual(attempts, [self.current, self.current])
        self.assertEqual(self.current.read_bytes(), b"new")
        self.assertEqual(self.spawn.call_args.args[0], [self.current])
        name = self.spawn.call_args.kwargs["env"][update.CLEANUP]
        self.assertEqual(name, self.work.name)
        with patch.dict(os.environ, {update.CLEANUP: name}):
            update.cleanup_windows(self.current)
        self.assertFalse(self.work.exists())

    def test_windows_failed_restart_restores_original(self):
        update.install(self.current, self.staged)
        self.spawn.side_effect = OSError("cannot start")
        with self.assertRaises(OSError):
            update.finish_windows(self.helper)
        self.assertEqual(self.current.read_bytes(), b"previous")

    def test_reject_paths_outside_staging(self):
        with self.assertRaises(ValueError):
            update.finish_windows(self.root / "Installer.exe")
        with self.assertRaises(ValueError):
            update.install(self.current, self.root / "bad.exe")
        self.helper.touch()
        with patch.dict(os.environ, {update.CLEANUP: "../" + self.work.name}):
            update.cleanup_windows(self.current)
        self.assertTrue(self.helper.exists())
        self.assertEqual(self.current.read_bytes(), b"previous")


class SnapshotTests(TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.db = self.folder / "arena.duckdb"
        self.select = self.enterContext(patch("tools.fetch_arena.select_series", return_value=["1"]))
        self.build = self.enterContext(patch("valprep.build.build"))
        self.cancel = Event()
        self.progress = Mock()

    def test_verified_snapshot_and_existing_file(self):
        def build(root, ids, staged, progress):
            self.assertFalse(self.db.exists())
            staged.write_bytes(b"ok")
            progress(1, 1)
            return (1, 1, 10), []

        self.build.side_effect = build
        for _ in range(2):
            launcher.prepare_snapshot(self.db, self.progress, self.cancel)
        self.select.assert_called_once()
        self.build.assert_called_once()
        self.assertEqual(self.db.read_bytes(), b"ok")
        self.assertEqual(list(self.folder.iterdir()), [self.db])

    def test_dont_publish_cancelled_or_empty_build(self):
        self.build.return_value = ((0, 0, 0), [])
        with self.assertRaises(ValueError):
            launcher.prepare_snapshot(self.db, self.progress, self.cancel)

        def cancelled(root, ids, staged, progress):
            staged.write_bytes(b"discard")
            self.cancel.set()
            return (1, 1, 10), []

        self.build.side_effect = cancelled
        launcher.prepare_snapshot(self.db, self.progress, self.cancel)
        self.assertFalse(list(self.folder.iterdir()))
