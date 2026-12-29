"""Smoke-test the Windows executable or extracted macOS release using synthetic data."""
import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HOST = "127.0.0.1"


def launcher(root, version, arch):
    if not arch:
        return Path("build/RoundScope.exe").resolve(strict=True)

    archive = Path("build") / f"RoundScope-{version}-macOS-{arch}.zip"
    names = ("RoundScope/RoundScope", "RoundScope/Start.command", "RoundScope/Prepare.command")
    # Test the distributed permissions. Python's ZipFile.extract() drops executable bits.
    subprocess.run(["/usr/bin/unzip", "-q", archive, *names, "-d", root],
                   stdin=subprocess.DEVNULL, check=True)
    for name in names:
        path = root / name
        if path.is_symlink() or not path.is_file() or not os.access(path, os.X_OK):
            raise ValueError(f"Expected an executable file in {archive}: {name}")
    return root / "RoundScope/Start.command"


def snapshot(root):
    # This script may live in a different checkout from the tag being packaged.
    sys.path.insert(0, str(Path.cwd()))
    from tests.test_timeline import sample, write_stream
    from valprep.build import build

    for name in ("meta", "val", "val-ability-supplements"):
        (root / name).mkdir()
    write_stream(root / "val/events_1_grid.jsonl.zst", sample())
    (root / "meta/games.csv").write_text(
        "title,series_id,session,game_id,session_valid,finished,team1_id,team1_score,team2_id,team2_score\n"
        "val,1,1,g,True,True,0,1,1,0\n", encoding="utf-8")
    db = root / "test.duckdb"
    build(root, ["1"], db)
    return db


def verify(process, port, version):
    def get(path):
        with closing(HTTPConnection(HOST, port, timeout=15)) as conn:
            conn.request("GET", path)
            response = conn.getresponse()
            assert response.status == 200, (path, response.status)
            return response.read()

    deadline = time.monotonic() + 90
    while process.poll() is None:
        try:
            assert json.loads(get("/api/health"))["status"] == "ok"
            break
        except ConnectionRefusedError:
            if time.monotonic() > deadline:
                raise TimeoutError("RoundScope did not start")
            time.sleep(0.25)
    else:
        raise RuntimeError(f"RoundScope exited early with code {process.returncode}")

    catalog = json.loads(get("/api/catalog"))
    assert catalog["version"] == version, (catalog["version"], version)
    assert catalog["stats"]["rounds"] == 1 and len(catalog["teams"]) == 2
    report = json.loads(get("/api/report?team=0&map=test&window=early"))
    assert report["n"] == 1 and [e["t"] for e in report["spatial"]["events"]] == [5000, 9999]
    rid = report["rounds"][0]["rid"]
    replay = json.loads(get("/api/replay?rid=" + rid))
    assert replay["round"]["rid"] == rid and len(replay["players"]) == 10 and len(replay["frames"]) == 21
    web = Path("web")
    if (web / "profile-compare.js").exists():
        profiles = json.loads(get("/api/report?team=0&map=test&mode=profiles"))
        assert profiles["team_profile"] == report["team_profile"]
        assert [len(m["details"]) for m in profiles["team_profile"]["metrics"]] == [3] * 6
    for asset in web.iterdir():
        if asset.suffix in {".html", ".js", ".css", ".svg"}:
            route = "/" if asset.name == "index.html" else "/" + asset.name
            assert get(route) == asset.read_bytes(), route


def stop(process):
    # The PyInstaller onefile bootloader hosts Waitress in a child process.
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True, timeout=15)
    else:
        os.killpg(process.pid, signal.SIGTERM)
        try:
            process.wait(timeout=15)
            return
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=15)


def main(version, arch):
    with TemporaryDirectory() as temp:
        root = Path(temp)
        exe = launcher(root, version, arch)
        db = snapshot(root)
        with socket.socket() as probe:
            probe.bind((HOST, 0))
            port = probe.getsockname()[1]
        env = dict(os.environ, TEMP=temp, TMP=temp, TMPDIR=temp)
        env.pop("ROUNDSCOPE_PASSWORD", None)
        cmd = [exe, "--no-browser", "--host", HOST, "--port", str(port)]
        if arch:
            # Exercise the same script and sibling database lookup as a Finder launch.
            db.rename(exe.parent / "arena.duckdb")
        else:
            cmd.extend(["--db", db])
        process = subprocess.Popen(cmd, cwd=temp, env=env, stdin=subprocess.DEVNULL,
                                   start_new_session=os.name != "nt")
        try:
            verify(process, port, version + ".0" if version.count(".") == 1 else version)
        finally:
            stop(process)
        with socket.socket() as probe:
            probe.settimeout(2)
            assert probe.connect_ex((HOST, port)) != 0, "RoundScope is still listening"
    print(f"PASS RoundScope {version}: synthetic report, replay and bundled web assets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    parser.add_argument("--arch", choices=("arm64", "x86_64"), help="macOS ZIP architecture. Omit for Windows.")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O to enable assertions")
    main(args.version, args.arch)
