"""Swap only verified portable binaries. Never replace the directory holding the database."""
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import release_update

MAC_EXECUTABLE = Path("Contents/MacOS/RoundScope")
WORK = ".roundscope-update-"
CLEANUP = "ROUNDSCOPE_FINISHED_UPDATE"


def installation():
    if not getattr(sys, "frozen", False):
        return None, None
    exe = Path(sys.executable).resolve()
    if sys.platform == "win32" and exe.name.lower() == "roundscope.exe":
        return exe, "windows-x64"
    if sys.platform == "darwin" and exe.parts[-3:] == MAC_EXECUTABLE.parts:
        bundle = exe.parents[2]
        arch = platform.machine()
        if bundle.suffix == ".app" and arch in ("arm64", "x86_64"):
            return bundle, "macos-" + arch
    return None, None


def directory():
    app, _ = installation()
    if app:
        return app.parent
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1] / "build"


def _environment():
    # A new one-file program needs its own unpacked runtime, independent of the exiting one.
    return dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")


def _binary(app):
    return app / MAC_EXECUTABLE if app.suffix == ".app" else app


def download(current, release, progress, cancel):
    work = Path(tempfile.mkdtemp(prefix=WORK, dir=current.parent))
    try:
        staged = release_update.stage(release, work, progress, cancel)
        if staged.suffix == ".app":
            subprocess.run(["/usr/bin/codesign", "--verify", "--strict", staged], check=True, timeout=45)
        if cancel.is_set():
            raise InterruptedError
        # Check the downloaded program before the existing server is stopped.
        subprocess.run([_binary(staged), "--check-launcher"], cwd=work,
                       env=dict(_environment(), ROUNDSCOPE_CHECK_VERSION=release.version), check=True, timeout=90)
        if cancel.is_set():
            raise InterruptedError
        return staged
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise


def install(current, staged):
    """The caller has stopped its own server and owns the staging directory."""
    work = staged.parent
    if work.parent != current.parent or not _work_folder(work):
        raise ValueError("Invalid staging location")
    try:
        _swap(current, staged, work)
    except Exception:
        if not (work / "previous.app").exists():
            shutil.rmtree(work, ignore_errors=True)
        raise


def _swap(current, staged, work):
    if staged.suffix == ".app":
        backup = work / "previous.app"
        current.rename(backup)
        try:
            staged.rename(current)
            subprocess.Popen([_binary(current)], cwd=current.parent, env=_environment())
        except Exception:
            if current.exists():
                current.rename(staged)
            backup.rename(current)
            raise
        shutil.rmtree(work, ignore_errors=True)
    else:
        # Windows locks the running onefile executable until both processes exit.
        # A copy of the current application doubles as the installer and rollback image.
        helper = work / "Installer.exe"
        shutil.copy2(current, helper)
        subprocess.Popen([helper, "--finish-update"], cwd=work, env=_environment())


def _work_folder(path):
    return bool(re.fullmatch(r"\.roundscope-update-[a-z0-9_]{8}", path.name)) and not path.is_symlink() and not path.is_junction()


def finish_windows(helper):
    work = helper.parent
    if helper.name != "Installer.exe" or not _work_folder(work):
        raise ValueError("Invalid update helper")
    staged = work / "RoundScope.exe"
    current = work.parent / "RoundScope.exe"
    if not current.is_file() or not staged.is_file() or current.is_symlink() or staged.is_symlink():
        raise ValueError("Invalid update paths")
    deadline = time.monotonic() + 45
    while True:
        try:
            staged.replace(current)
            break
        except PermissionError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.25)
    env = _environment()
    env[CLEANUP] = work.name
    try:
        subprocess.Popen([current], cwd=current.parent, env=env)
    except OSError:
        shutil.copy2(helper, staged)
        staged.replace(current)
        raise


def cleanup_windows(current):
    name = os.environ.pop(CLEANUP, "")
    if not name or not current or Path(name).name != name:
        return
    work = current.parent / name
    if not _work_folder(work):
        return
    # Remove only our helper. Never recursively delete a caller-supplied path.
    for _ in range(30):
        try:
            (work / "Installer.exe").unlink(missing_ok=True)
            work.rmdir()
            return
        except PermissionError:
            time.sleep(.1)
        except OSError:
            return
