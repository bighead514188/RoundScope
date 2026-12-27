"""Replay real snapshot discrepancies in a clean Edge profile, without editing the snapshot."""
import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright


def load(page, root, tab, **params):
    query = urlencode(params)
    data = page.request.get(root + "/api/report?" + query).json()
    if not data.get("n"):
        raise LookupError("No rounds for this snapshot fixture")
    page.goto(root + "/?page=" + tab + "&" + query)
    page.locator("#workspace:not([aria-busy]) .box").first.wait_for()
    return data


def distribution(page, root):
    data = load(page, root, "chart", team="1079", map="haven", patch="10.05", side="attacker")
    cards = data["intelligence"]["tendencies"]
    index, card = next((i, c) for i, c in enumerate(cards)
                       if c["agent"] == "yoru" and c["ability"] == "gatecrash")
    page.locator(f'[data-act="locate"][data-v="{index}"]').click()
    page.locator('#workspace:not([aria-busy]) [data-choice="window"]').wait_for()
    assert page.locator('[data-choice="window"]').input_value() == "early_full"
    text = page.locator("#mapfoot").inner_text()
    pair = re.search(r"(\d+)\s*/\s*(\d+)", text)
    if not pair:
        raise ValueError("Map denominator unavailable")
    return (card["hits"], card["n"]), tuple(map(int, pair.groups()))


def operator_avatar(page, root):
    data = load(page, root, "map", team="79", map="lotus", side="defender", layer="op")
    holder = next(p for p in data["players"] if p["name"] == "OXY")
    agents = {o["agent"] for o in data["operators"]["owners"] if o["id"] == holder["id"]}
    if len(agents) != 1:
        raise LookupError("Expected a single observed agent for this fixture")
    row = page.locator(".abilityrow").filter(has=page.get_by_text("OXY", exact=True))
    avatar = row.locator("img")
    if not avatar.count():
        return "no misleading avatar", "no misleading avatar"
    return next(iter(agents)), Path(avatar.get_attribute("src")).stem


def zero_time_prep(page, root):
    data = load(page, root, "map", team="337", map="pearl", window="prep",
                ability="gatecrash", hero="yoru")
    point = next(e for e in data["spatial"]["events"] if e["t"] == 0 and e["xy"])
    canvas = page.locator("#main-map canvas")
    box = canvas.bounding_box()
    canvas.hover(position={"x": box["width"] * point["xy"][0], "y": box["height"] * point["xy"][1]})
    tooltip = page.locator("#tooltip:visible").inner_text()
    if point["name"] not in tooltip:
        raise LookupError("Hover did not reach the expected player")
    return "准备期", "准备期" if "准备" in tooltip else tooltip.replace("\n", " ")


def opening_sidearm(page, root):
    data = load(page, root, "users", team="79", map="lotus", weapon="shorty")
    if data["n"] != 166:
        raise LookupError("Recompute the starting-inventory baseline for this snapshot")
    # Independently counted 'shorty' in player_rounds.start_inventory for this fixture.
    expected = {"Xeppaa": 122, "OXY": 137}
    actual = {}
    for name in expected:
        player = next(p for p in data["players"] if p["name"] == name)
        page.locator(f'button[data-act="player"][data-v="{player["id"]}"]').click()
        panel = page.locator("#panel[open]")
        panel.locator(".playerinfo").wait_for()
        row = panel.locator(".abilityrow").filter(has=page.get_by_text("短炮", exact=True))
        actual[name] = int(re.search(r"(\d+)\s*回合", row.inner_text()).group(1)) if row.count() else 0
        if name != "OXY":
            panel.locator('[data-act="close"]').click()
    return expected, actual


def check_step_pair(paths):
    """Check agreement where ticks exist, and distinguish missing ticks from zero holders."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scout.service import Scout
    series = []
    for path, expected_step in zip(paths, (1000, 2000)):
        scout = Scout(path)
        try:
            assert scout.settings["step_ms"] == expected_step
            counts = []
            for at in (0, 5, 10, 15, 20):
                result = scout.report(dict(team="79", map="lotus", side="defender", layer="op",
                                           at=str(at), mode="spatial"))
                present = at * 1000 % expected_step == 0
                assert (at in scout.settings["op_times"]) == present
                assert result["sampled"] == present
                if not present:
                    assert result["eligible"] is None and result["located"] is None
                    assert not result["events"] and not result["rids"]
                counts.append(len(result["events"]) if present else None)
            series.append(counts)
        finally:
            scout.close()
    if series[0] != [2] * 5:
        raise LookupError("Expected a one-second reference snapshot for 2775970 and 2775973")
    failed = series[1] != [2, None, 2, None, 2]
    print("FAIL" if failed else "PASS", "step_pair", "seconds=0,5,10,15,20", *series)
    return int(failed)


def scan_cards(path):
    """Compare the default tendency cards with the current 'locate' request parameters."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scout.service import Scout
    scout = Scout(path)
    reports = cards = mismatches = count_changed = members_changed = 0
    affected = set()
    try:
        for team in scout.teams:
            for record in team["maps"]:
                scope = dict(team=team["id"], map=record["id"])
                report = scout.report(scope)
                reports += 1
                for card in report["intelligence"]["tendencies"]:
                    cards += 1
                    params = {k: card[k] for k in ("side", "patch", "agent", "ability")}
                    params["hero"] = params.pop("agent")
                    spatial = scout.report(dict(**scope, **params, window="early_full",
                                                layer="utility", mode="spatial"))
                    expected = card["hits"], card["n"]
                    actual = len(spatial["rids"]), spatial["eligible"]
                    same = set(card["rids"]) == set(spatial["rids"])
                    if expected == actual and same:
                        continue
                    mismatches += 1
                    affected.add((scope["team"], scope["map"]))
                    count_changed += expected[0] != actual[0]
                    members_changed += not same
                    print("DIFF", *scope.values(), *params.values(), expected, "->", actual)
    finally:
        scout.close()
    print("FAIL" if mismatches else "PASS", "scan_cards", f"{reports=} {cards=} {mismatches=}",
          f"affected_reports={len(affected)} {count_changed=} {members_changed=}")
    return int(bool(mismatches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--scan", type=Path, metavar="DB",
                        help="Run only the read-only comparison of all default cards in this snapshot")
    checks.add_argument("--step-pair", type=Path, nargs=2, metavar=("ONE_SECOND", "TWO_SECONDS"),
                        help="Compare OP snapshot counts for series 2775970 and 2775973")
    args = parser.parse_args()
    if args.scan:
        return scan_cards(args.scan)
    if args.step_pair:
        return check_step_pair(args.step_pair)
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for case in [distribution, operator_avatar, zero_time_prep, opening_sidearm]:
            page = browser.new_page(viewport={"width": 1440, "height": 960})
            page.set_default_timeout(6000)
            try:
                expected, actual = case(page, f"http://127.0.0.1:{args.port}")
                ok = expected == actual
                print("PASS" if ok else "FAIL", case.__name__, f"{expected=} {actual=}")
                failures += not ok
                if args.out and not ok:
                    args.out.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=args.out / f"{case.__name__}.png", full_page=True)
            except Exception as exc:
                failures += 1
                print("ERROR", case.__name__, type(exc).__name__, str(exc)[:160])
            finally:
                page.close()
        browser.close()
    return int(bool(failures))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    raise SystemExit(main())
