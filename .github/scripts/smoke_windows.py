"""Run from the target release checkout. Use only its synthetic test data."""
import argparse
from contextlib import closing
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HOST = "127.0.0.1"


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


def main(version):
    exe = Path("build/RoundScope.exe").resolve(strict=True)
    with socket.socket() as probe:
        probe.bind((HOST, 0))
        port = probe.getsockname()[1]
    with TemporaryDirectory() as temp:
        db = snapshot(Path(temp))
        env = dict(os.environ, TEMP=temp, TMP=temp, TMPDIR=temp)
        env.pop("ROUNDSCOPE_PASSWORD", None)
        cmd = [exe, "--no-browser", "--db", db, "--host", HOST, "--port", str(port)]
        process = subprocess.Popen(cmd, cwd=temp, env=env, stdin=subprocess.DEVNULL)
        try:
            verify(process, port, version)
        finally:
            if process.poll() is None:
                if os.name == "nt":
                    # PyInstaller onefile hosts the server in a child process.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], check=True, timeout=15)
                else:
                    process.terminate()
                process.wait(timeout=15)
    print(f"PASS RoundScope {version}: synthetic report, replay and bundled web assets")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", required=True)
    tag = parser.parse_args().version
    if not __debug__:
        parser.error("Run without -O to enable assertions")
    main(tag + ".0" if tag.count(".") == 1 else tag)
