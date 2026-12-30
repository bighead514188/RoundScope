"""Build a native, data-free macOS portable release from the checkout in cwd."""
import argparse
from importlib.metadata import distribution
from pathlib import Path
import platform
import re
import stat
import subprocess
import sys
import sysconfig
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from stamp_version import VERSION

OUT = Path("build")
BINARY = OUT / "RoundScope"
APP = OUT / "RoundScope.app"
APP_BINARY = APP / "Contents/MacOS/RoundScope"
LAUNCHER = Path("scout/launcher_ui.py")
EXECUTABLES = {"RoundScope", APP_BINARY.relative_to(OUT).as_posix(), "Start.command", "Prepare.command"}
EXCLUDED = (".duckdb", ".duckdb.wal", ".parquet", ".zst", ".csv", ".jsonl", ".env", ".key", ".pem", ".pfx")
LICENSE = "https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md"

HEADER = """#!/bin/bash
set -eu
cd -- "$(dirname "$0")"
"""
FORWARD = HEADER + 'exec ./RoundScope.app/Contents/MacOS/RoundScope "$@"\n'
APP_GUIDE = """RoundScope {version} · macOS {arch}

完整解压到可写目录，双击 RoundScope.app 打开启动器。无需安装 Python 或保持终端打开。
已有兼容的 arena.duckdb 时，将它放在 RoundScope.app 同一目录，再启动本地服务。
首次准备数据前请阅读 GRID 数据许可。只有获授权的参赛团队和评审可以在启动器中确认许可并下载数据。
{license}

程序使用临时签名（ad hoc），未经 Apple 公证。请先核对 GitHub 发布页的 SHA-256 校验值。
仅限本机授权使用。请勿分享比赛数据库、原始数据或含比赛明细的导出文件。
"""
START = HEADER + """if [ ! -f arena.duckdb ]; then
    echo '未找到 arena.duckdb。请将已有数据库放在本目录，或在获得数据授权后双击 Prepare.command。'
    exit 1
fi
echo '请保持终端窗口打开。按 Control+C 停止服务。'
exec ./RoundScope --browser "$@"
"""
PREPARE = HEADER + """if [ -f arena.duckdb ]; then
    exec ./Start.command
fi
echo '将联网下载 GRID 赛事数据并在本目录生成 arena.duckdb。仅限获授权的赛事团队和评审。'
echo '%s'
echo '确认已阅读许可并获授权，请输入 YES 后按回车。其他输入取消。'
read -r answer
[ "$answer" = YES ] || exit 0
export STL_DATA_DIR="${STL_DATA_DIR:-$HOME/Library/Application Support/RoundScope/stl-hackathon-2026-grid-starter}"
if [ -z "${SSL_CERT_FILE:-}" ] && [ -f /etc/ssl/cert.pem ]; then
    export SSL_CERT_FILE=/etc/ssl/cert.pem
fi
echo '准备完成后将启动服务。请保持终端窗口打开，按 Control+C 停止服务。'
exec ./RoundScope --prepare --browser
""" % LICENSE
GUIDE = """RoundScope {version} · macOS {arch}

请完整解压到可写目录。程序已内置 Python，使用临时签名（ad hoc），未经 Apple 公证。
首次打开前请核对 GitHub 发布页的 SHA-256 校验值。若系统阻止打开，请先确认来源可信。

1. 已有兼容的 arena.duckdb 时，把它放在 RoundScope 可执行文件旁，双击 Start.command。
2. 没有数据库时，只有获授权的赛事团队和评审可在阅读许可后双击 Prepare.command。
   {license}
   确认后会下载数据、在本目录建库并启动。已有数据库会直接复用。
   默认缓存位于 ~/Library/Application Support/RoundScope/stl-hackathon-2026-grid-starter。
   如需使用其他授权缓存，可在终端设置 STL_DATA_DIR 后执行 ./Prepare.command。
3. 保持终端窗口打开。浏览器未自动打开时访问 http://127.0.0.1:8765/ 。
   在终端按 Control+C 停止服务。再次使用请双击 Start.command。

仅限本机授权使用。请勿分享比赛数据库、原始数据或含比赛明细的导出文件。
"""


def build(arch):
    OUT.mkdir(exist_ok=True)
    gui = LAUNCHER.is_file()
    args = [sys.executable, "-m", "PyInstaller", "--onefile", "--windowed" if gui else "--console", "--noconfirm",
            "--target-arch", arch, "--name", "RoundScope", "--specpath", "build/spec",
            "--distpath", "build", "--workpath", "build/pywork", "--paths", str(Path.cwd()),
            "--copy-metadata", "duckdb", "--hidden-import", "_duckdb", "--copy-metadata", "waitress",
            "--collect-data", "tzdata", "--log-level", "WARN"]
    if gui:
        args += ["--osx-bundle-identifier", "io.github.bighead514188.RoundScope"]
    else:
        args += ["--exclude-module", "tkinter"]
    for package in ("matplotlib", "pandas", "numpy", "IPython", "PIL", "playwright"):
        args += ["--exclude-module", package]
    assets = [p for p in Path("web").rglob("*")
              if p.is_file() and p.suffix in {".woff2", ".js", ".css", ".html", ".svg", ".png"}]
    for path in [*assets, Path("scout/maps.json"), *Path("valprep").glob("*.sql"), *Path("docs").glob("*-OFL.txt")]:
        args += ["--add-data", f"{path.absolute()}:{path.parent}"]
    entry = Path("desktop.py")
    if not gui:
        # Historical launchers refer to the Windows helper in their error message.
        entry = OUT / "desktop.py"
        entry.write_text(Path("desktop.py").read_text(encoding="utf-8").replace("Prepare.cmd", "Prepare.command"),
                         encoding="utf-8")
    subprocess.run([*args, entry], check=True)


def verify_binary(arch):
    from PyInstaller.archive.readers import CArchiveReader

    target, binary = (APP, APP_BINARY) if LAUNCHER.is_file() else (BINARY, BINARY)
    if subprocess.check_output(["lipo", "-archs", binary], text=True).split() != [arch]:
        raise ValueError(f"Expected a thin {arch} Mach-O executable")
    # PyInstaller signs every Mach-O ad hoc when no Developer ID is supplied.
    subprocess.run(["codesign", "--verify", "--strict", "--verbose", target], check=True)
    signature = subprocess.check_output(["codesign", "-dv", target], stderr=subprocess.STDOUT, text=True)
    if "Signature=adhoc" not in signature or not binary.stat().st_mode & stat.S_IXUSR:
        raise ValueError("Expected an executable with an ad hoc signature")
    for name in CArchiveReader(str(binary)).toc:
        if name.lower().endswith(EXCLUDED):
            raise ValueError(f"Unexpected file in executable: {name}")


def licenses():
    python = Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"
    if not python.exists():
        python = Path(sys.base_prefix) / "LICENSE.txt"
    yield "Python.txt", python
    for path in Path("docs").glob("*-OFL.txt"):
        yield path.name, path
    if Path("web/icarus.html").is_file():
        yield "icarus.html", Path("web/icarus.html")
    for package in ("duckdb", "waitress", "orjson", "tzdata", "pyinstaller"):
        for f in distribution(package).files or ():
            if ".dist-info/" in str(f) and f.name.upper().startswith(("LICENSE", "COPYING", "NOTICE")):
                yield package + "-" + f.name, Path(f.locate())


def package(version, arch):
    archive = OUT / f"RoundScope-{version}-macOS-{arch}.zip"
    if LAUNCHER.is_file():
        files = {"Start.command": FORWARD.encode(), "Prepare.command": FORWARD.encode()}
        if APP.is_symlink() or not APP_BINARY.is_file() or not (APP / "Contents/Info.plist").is_file():
            raise ValueError("Expected a complete RoundScope.app")
        for path in sorted(APP.rglob("*")):
            if path.is_symlink() or path.name.lower().endswith(EXCLUDED):
                raise ValueError(f"Unexpected bundle entry: {path}")
            if path.is_file():
                files[path.relative_to(OUT).as_posix()] = path.read_bytes()
        guide = APP_GUIDE
    else:
        files = {"RoundScope": BINARY.read_bytes(), "Start.command": START.encode(),
                 "Prepare.command": PREPARE.encode()}
        guide = GUIDE
    files["START-HERE.txt"] = guide.format(version=version, arch=arch, license=LICENSE).encode()
    if Path("docs/ai-coach.md").is_file():
        files["docs/ai-coach.md"] = Path("docs/ai-coach.md").read_bytes()
    files.update({"licenses/" + name: path.read_bytes() for name, path in licenses()})
    with ZipFile(archive, "w") as z:
        for name, data in files.items():
            entry = ZipInfo("RoundScope/" + name)
            entry.create_system = 3  # Unix permissions for Finder's Archive Utility
            entry.external_attr = (stat.S_IFREG | (0o755 if name in EXECUTABLES else 0o644)) << 16
            z.writestr(entry, data, compress_type=ZIP_DEFLATED)
    with ZipFile(archive) as z:
        for name, data in files.items():
            entry = z.getinfo("RoundScope/" + name)
            if z.read(entry) != data or bool(entry.external_attr >> 16 & 0o111) != (name in EXECUTABLES):
                raise ValueError(f"Bad archive member: {name}")
    print(f"Verified {archive} ({archive.stat().st_size} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--arch", choices=("arm64", "x86_64"), required=True)
    args = parser.parse_args()
    if not re.fullmatch(VERSION, args.version):
        parser.error("Expected a numeric release version")
    if sys.platform != "darwin" or platform.machine() != args.arch:
        parser.error(f"Build with native macOS {args.arch} Python")
    build(args.arch)
    verify_binary(args.arch)
    package(args.version, args.arch)
