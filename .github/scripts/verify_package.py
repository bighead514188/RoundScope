"""Verify the artifacts made by the target tag's packaging scripts."""
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

from PyInstaller.archive.readers import CArchiveReader

from publish_release import checksums

EXCLUDED = (".duckdb", ".duckdb.wal", ".parquet", ".zst", ".csv", ".jsonl", ".env", ".key", ".pem", ".pfx")


def verify(version):
    folder = Path("build")
    checksums(folder, version)
    binary = folder / "RoundScope.exe"
    data = binary.read_bytes()
    offset = struct.unpack_from("<I", data, 0x3C)[0]
    if data[:2] != b"MZ" or data[offset:offset + 6] != b"PE\0\0\x64\x86":
        raise ValueError("Expected an x64 Windows executable")
    app = CArchiveReader(str(binary))
    for name in app.toc:
        if name.lower().endswith(EXCLUDED):
            raise ValueError(f"Unexpected data in executable: {name}")
    for kind in ("Source", "Windows"):
        with ZipFile(folder / f"RoundScope-{version}-{kind}.zip") as archive:
            for name in archive.namelist():
                if (not name.startswith("RoundScope/") or ".." in name.split("/")
                        or name.lower().endswith(EXCLUDED)):
                    raise ValueError(f"Unexpected archive entry: {name}")
            if kind == "Windows":
                if archive.read("RoundScope/RoundScope.exe") != data:
                    raise ValueError("Packaged and standalone executables differ")
                archive.getinfo("RoundScope/Prepare.cmd")
                archive.getinfo("RoundScope/START-HERE.md")
                archive.getinfo("RoundScope/licenses/Python.txt")
            else:
                for name in ("desktop.py", "scout/service.py", "web/app.js", "tools/package_release.py"):
                    if archive.read("RoundScope/" + name) != Path(name).read_bytes():
                        raise ValueError(f"Packaged source differs from build input: {name}")
    print(f"Verified Windows x64 build, archives and checksums for {version}")


if __name__ == "__main__":
    verify(sys.argv[1])
