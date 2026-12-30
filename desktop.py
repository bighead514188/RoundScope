"""Portable GUI launcher. Explicit server arguments preserve the headless CLI."""
import os
from pathlib import Path
import sys

from scout.desktop_update import directory


def prepare():
    from threading import Event
    from scout.launcher import prepare_snapshot

    def progress(title, detail, fraction):
        print(title, detail, flush=True)

    db = directory() / "arena.duckdb"
    if not db.exists():
        prepare_snapshot(db, progress, Event())


def main():
    if sys.platform == "darwin" and not os.getenv("SSL_CERT_FILE") and Path("/etc/ssl/cert.pem").is_file():
        os.environ["SSL_CERT_FILE"] = "/etc/ssl/cert.pem"
    if sys.argv[1:] == ["--finish-update"] and sys.platform == "win32" and getattr(sys, "frozen", False):
        from scout.desktop_update import finish_windows
        try:
            finish_windows(Path(sys.executable).resolve())
        except Exception:
            from tkinter.messagebox import showerror
            showerror("RoundScope", "更新未完成。请关闭其他实例，检查安装目录的写入权限后重新打开 RoundScope。")
            return 1
        return 0
    if not sys.argv[1:] or sys.argv[1:] in (["--check-launcher"], ["--browser"]):
        from scout import __version__
        from scout.launcher import launch
        if "--check-launcher" in sys.argv and os.getenv("ROUNDSCOPE_CHECK_VERSION", __version__) != __version__:
            return 1
        return launch(check="--check-launcher" in sys.argv)
    from scout.server import main as serve
    if "--prepare" in sys.argv:
        sys.argv.remove("--prepare")
        prepare()
    serve(desktop=True)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        pass
