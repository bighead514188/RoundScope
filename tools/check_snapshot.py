"""Read-only acceptance test for every selected team and map. Run as python -m tools.check_snapshot."""
import argparse
import statistics
import time
from pathlib import Path

import orjson

from scout.service import Scout
from valprep.build import validate


def check(snapshot):
    t0 = time.perf_counter()
    scout = Scout(snapshot)
    try:
        elapsed = time.perf_counter()-t0
        validate(scout.db)
        catalog = scout.catalog()
        total = 0
        candidates = 0
        timings = []
        replays = 0
        for team in catalog["teams"]:
            for map_record in team["maps"]:
                tick = time.perf_counter()
                report = scout.report(dict(team=team["id"], map=map_record["id"]))
                orjson.dumps(report)
                timings.append(time.perf_counter()-tick)
                assert report["n"] == map_record["n"] == report["kpis"][0]["n"]
                assert sum(x["n"] for x in report["economy"]["matrix"]) == report["n"]
                assert sum(len(p["rids"]) for p in report["players"]) == 5*report["n"]
                assert sum(p["n"] for p in report["spatial"]["zones"]) == report["spatial"]["located"]
                team_ids = {r["rid"] for r in report["rounds"]}
                for player in report["players"]:
                    profile = player["profile"]
                    appearances = set(player["rids"])
                    assert appearances <= team_ids and len(appearances) == player["n"]
                    metrics = {m["key"]: m for m in profile["metrics"]}
                    assert set(metrics) == {"kpr", "adr", "opening", "apr", "survival", "trade"}
                    assert metrics["kpr"]["total"] == player["kills"]
                    assert metrics["opening"]["hit_rids"] == player["fk_rids"]
                    assert metrics["adr"]["n"] == player["damage_n"]
                    for metric in metrics.values():
                        eligible = set(metric["rids"])
                        assert set(metric["hit_rids"]) <= eligible <= appearances
                        assert len(eligible) == metric["n"] == len(metric["rids"])
                        assert (metric["value"] is None) == (not eligible)
                        assert metric["score"] is None or 0 <= metric["score"] <= 99
                    assert (profile["overall"] is None) == any(m["score"] is None for m in metrics.values())
                peers = {r["rid"] for r in report["peers"]}
                assert not peers & team_ids
                assert all(scout.rows[rid]["opponent_id"] != team["id"] for rid in peers)
                for group in report["intelligence"].values():
                    for item in group:
                        for key in ("rids", "train_rids", "prior_rids", "counter_rids"):
                            assert set(item.get(key, [])) <= team_ids
                        assert set(item.get("peer_rids", [])) <= peers
                        if item.get("train_rids"):
                            assert not set(item["train_rids"]) & set(item["rids"])
                for pref in report["intelligence"]["tendencies"]:
                    assert len(pref["rids"]) == pref["hits"] and len(pref["peer_rids"]) == pref["peer_n"]
                    assert len(pref["rids"]) + len(pref["counter_rids"]) == pref["n"]
                    candidates += 1
                item = scout.replay(report["rounds"][0]["rid"])
                orjson.dumps(item)
                assert len(item["players"]) == 10
                assert item["frames"] and all(len(f["players"]) == 10 for f in item["frames"])
                assert all(f["t"] <= item["round"]["duration_ms"] for f in item["frames"])
                replays += 1
                total += report["n"]
        assert total == 2*catalog["stats"]["rounds"]
        print(f"PASS {len(catalog['teams'])} teams / {len(timings)} team-map reports / {replays} replays")
        print(f"{total} team-rounds / {candidates} review cards / boot {elapsed:.2f}s")
        print(f"Uncached computation + JSON, no network: median {1000*statistics.median(timings):.0f} ms, "
              f"p95 {1000*sorted(timings)[int(.95*len(timings))]:.0f} ms")
    finally:
        scout.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path("build/arena.duckdb"))
    check(parser.parse_args().db)
