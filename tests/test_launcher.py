"""Deterministic desktop controller tests with no GUI, network or worker threads."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import ANY, Mock, patch

from scout import launcher


class FakeRoot:
    def __init__(self):
        self.pending = []
        self.destroyed = False

    def after(self, delay, callback):
        self.pending.append(callback)

    def tick(self):
        """Advance one batch of callbacks, leaving rescheduled work for the next tick."""
        ready, self.pending = self.pending, []
        for callback in ready:
            if not self.destroyed:
                callback()

    def destroy(self):
        self.destroyed = True


def inline_worker(work):
    work()
    # Tests can keep a fake worker alive while the controller awaits shutdown.
    return Mock(is_alive=Mock(return_value=False))


class LauncherTests(unittest.TestCase):
    def setUp(self):
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.app = folder / "RoundScope.exe"
        self.staged = folder / ".roundscope-update-test" / self.app.name
        self.release = launcher.release_update.Release("v9.9", "windows-x64", 42, "0" * 64)
        self.desktop = self.enterContext(patch.object(launcher, "desktop_update"))
        self.desktop.directory.return_value = folder
        self.desktop.installation.return_value = self.app, self.release.target
        self.latest = self.enterContext(patch.object(launcher.release_update, "latest", return_value=None))
        self.browser = self.enterContext(patch.object(launcher.webbrowser, "open"))
        self.existing = self.enterContext(patch.object(launcher, "already_running", return_value=False))
        self.prepare = self.enterContext(patch.object(launcher, "prepare_snapshot"))
        self.server = self.enterContext(patch.object(launcher, "serve"))
        self.server.side_effect = self.ready
        self.enterContext(patch.object(launcher, "_worker", inline_worker))
        self.root = FakeRoot()
        self.view = Mock(spec=["show", "update_status"])
        self.controller = launcher.Controller(self.root, self.view)

    @staticmethod
    def ready(db, stop, ready):
        ready(2, 1200)

    @property
    def enabled(self):
        return self.view.update_status.call_args.args[2]

    def start_installed(self, release=None):
        self.controller.db.touch()
        self.latest.return_value = release
        self.controller.start()
        self.root.tick()

    def test_first_use_requires_explicit_prepare(self):
        c = self.controller
        self.assertEqual(c.db, self.app.parent / "arena.duckdb")
        c.start()
        self.assertEqual(c.stage, "starting")
        self.assertFalse(self.enabled)
        self.desktop.cleanup_windows.assert_called_once_with(self.app)
        self.latest.assert_called_once_with(launcher.__version__, self.release.target)
        c.action("prepare")  # Invalid during startup.
        self.root.tick()
        self.assertEqual(c.stage, "missing")
        c.action("license")
        self.browser.assert_called_once_with(launcher.LICENSE)
        self.prepare.assert_not_called()
        self.server.assert_not_called()

        def prepare(db, progress, cancel):
            progress("test", "halfway", .5)
            db.touch()

        self.prepare.side_effect = prepare
        c.action("prepare")
        c.action("prepare")
        self.assertFalse(self.enabled)
        self.root.tick()
        self.prepare.assert_called_once_with(c.db, ANY, c.cancel)
        self.view.show.assert_any_call("preparing", "test", "halfway", .5)
        self.assertEqual([call.args[0] for call in self.view.show.call_args_list][-2:], ["loading", "running"])
        self.assertTrue(self.enabled)
        self.root.tick()
        self.assertEqual(self.browser.call_args.args, (launcher.URL,))

    def test_prepare_failure_does_not_repeat_download_on_retry(self):
        c = self.controller
        c.start()
        self.root.tick()
        self.prepare.side_effect = OSError("unavailable")
        c.action("prepare")
        self.root.tick()
        self.assertEqual(c.stage, "error")
        c.action("retry")
        self.root.tick()
        self.assertEqual(c.stage, "missing")
        self.prepare.assert_called_once()
        self.server.assert_not_called()

    def test_offline_check_does_not_block_existing_database(self):
        self.latest.side_effect = [OSError("offline"), self.release]
        self.start_installed()
        c = self.controller
        self.assertEqual(c.stage, "running")
        self.assertTrue(self.enabled)
        self.assertFalse(c.checking)
        self.prepare.assert_not_called()
        self.root.tick()
        self.browser.assert_called_once_with(launcher.URL)
        c.action("update")
        c.action("update")
        self.assertFalse(self.enabled)
        self.assertEqual(self.latest.call_count, 2)
        self.root.tick()
        self.assertTrue(self.enabled)
        self.assertIn(self.release.version, self.view.update_status.call_args.args[1])
        self.desktop.download.assert_not_called()

    def test_source_build_links_to_release_page_only(self):
        self.desktop.installation.return_value = None, None
        self.controller = launcher.Controller(self.root, self.view)
        self.controller.start()
        self.root.tick()
        self.assertTrue(self.enabled)
        self.controller.action("update")
        self.browser.assert_called_once_with(launcher.RELEASES)
        self.latest.assert_not_called()
        self.desktop.download.assert_not_called()

    def test_existing_instance_cannot_replace_running_program(self):
        self.existing.return_value = True
        self.start_installed(self.release)
        self.assertEqual(self.controller.stage, "existing")
        self.assertFalse(self.enabled)
        self.controller.action("update")
        self.controller.action("open")
        self.browser.assert_called_once_with(launcher.URL)
        self.server.assert_not_called()
        self.desktop.download.assert_not_called()

    def test_busy_port_retry_starts_service(self):
        self.server.side_effect = OSError(98, "busy")
        self.start_installed()
        self.assertEqual(self.controller.stage, "error")
        self.assertIn("8765", self.view.show.call_args.args[2])
        self.server.side_effect = self.ready
        self.controller.action("retry")
        self.root.tick()
        self.assertEqual(self.controller.stage, "running")
        self.assertEqual(self.server.call_count, 2)
        self.prepare.assert_not_called()

    def test_download_failure_preserves_service_and_allows_retry(self):
        self.start_installed(self.release)
        c = self.controller
        self.root.tick()
        self.browser.assert_not_called()
        self.desktop.download.side_effect = [OSError("offline"), self.staged]
        c.action("update")
        self.root.tick()
        self.assertEqual(c.stage, "running")
        self.assertTrue(self.enabled)
        self.assertFalse(c.server_stop.is_set())
        self.desktop.install.assert_not_called()
        c.action("update")
        self.assertEqual(c.stage, "updating")
        self.assertEqual(self.desktop.download.call_count, 2)

    def test_install_waits_for_service_shutdown(self):
        self.start_installed(self.release)
        c = self.controller
        c.job.is_alive.return_value = True

        def download(app, release, progress, cancel):
            progress(1, 4)
            progress(4, 4)
            return self.staged

        self.desktop.download.side_effect = download
        c.action("update")
        c.action("update")
        self.desktop.download.assert_called_once_with(self.app, self.release, ANY, c.cancel)
        self.assertFalse(c.server_stop.is_set())
        self.assertFalse(self.enabled)
        self.root.tick()
        self.assertTrue(c.server_stop.is_set())
        self.assertTrue(c.installing)
        self.assertTrue(any(call.args[3] == .25 for call in self.view.show.call_args_list))
        self.root.tick()
        self.desktop.install.assert_not_called()
        self.assertFalse(self.root.destroyed)
        c.job.is_alive.return_value = False
        self.root.tick()
        self.desktop.install.assert_called_once_with(self.app, self.staged)
        self.assertTrue(self.root.destroyed)

    def test_failed_install_can_restart_current_service(self):
        self.start_installed(self.release)
        self.desktop.download.return_value = self.staged
        self.desktop.install.side_effect = OSError("locked")
        self.controller.action("update")
        self.root.tick()
        self.root.tick()
        self.assertEqual(self.controller.stage, "error")
        self.assertFalse(self.controller.installing)
        self.assertFalse(self.root.destroyed)
        self.controller.action("retry")
        self.root.tick()
        self.assertFalse(self.controller.server_stop.is_set())
        self.assertEqual(self.controller.stage, "running")

    def test_close_cancels_update_and_discards_queued_install(self):
        self.start_installed(self.release)
        self.staged.parent.mkdir()
        self.staged.touch()
        self.desktop.download.return_value = self.staged
        c = self.controller
        c.action("update")
        c.updater.is_alive.return_value = True
        c.action("close")
        c.action("open")
        self.assertTrue(c.cancel.is_set())
        self.assertTrue(c.server_stop.is_set())
        self.root.tick()
        self.assertFalse(self.root.destroyed)
        self.assertFalse(self.staged.parent.exists())
        self.assertTrue(c.db.exists())
        c.updater.is_alive.return_value = False
        self.root.tick()
        self.assertTrue(self.root.destroyed)
        self.desktop.install.assert_not_called()
        self.browser.assert_not_called()

    def test_close_suppresses_pending_browser_launch(self):
        self.start_installed()
        self.controller.action("close")
        self.root.tick()
        self.assertTrue(self.root.destroyed)
        self.browser.assert_not_called()

    def test_close_drains_install_queued_just_as_updater_exits(self):
        self.start_installed(self.release)
        self.staged.parent.mkdir()
        self.staged.touch()
        c = self.controller

        def finish_while_polling():
            # The first queue drain has ended, but the worker hasn't exited yet.
            c.events.put(("install", self.staged))
            c.updater.is_alive.side_effect = None
            return False

        c.updater = Mock()
        c.updater.is_alive.return_value = False
        c.updater.is_alive.side_effect = finish_while_polling
        c.action("close")
        self.root.tick()
        self.root.tick()
        self.assertTrue(self.root.destroyed)
        self.assertTrue(c.events.empty())
        self.assertFalse(self.staged.parent.exists())
        self.assertTrue(c.db.exists())
        self.desktop.install.assert_not_called()
