"""Check profiles against a running RoundScope server in disposable browser contexts."""
import argparse
import re
import shutil
import sys
from urllib.parse import parse_qsl, urljoin, urlsplit

from playwright.sync_api import sync_playwright


def query(url):
    return dict(parse_qsl(urlsplit(url).query))


def score(value):
    return "—" if value is None else str(value)


def average(items):
    values = [item["score"] for item in items]
    return None if None in values else int(sum(values) / len(values) + 0.5)


def ready(page):
    page.wait_for_selector("#workspace:not([aria-busy]) .profile-heading")
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def check_evidence(page, button, *groups):
    """Check exact IDs on each populated tab, then open and return from a real replay."""
    button.click()
    panel = page.locator("#panel.evidence[open]")
    tabs = panel.locator("[data-act=subset]")
    rows = panel.locator(".roundrow")
    expected = [ids for ids in groups if ids]
    assert expected and tabs.count() == len(expected)
    for index, ids in enumerate(expected):
        tabs.nth(index).click()
        actual = rows.evaluate_all("items => items.map(el => el.dataset.v)")
        assert sorted(actual) == sorted(ids), (actual, ids)
    rid = rows.first.get_attribute("data-v")
    with page.expect_request("**/api/replay?*") as replay:
        rows.first.click()
    assert query(replay.value.url)["rid"] == rid
    page.wait_for_selector("#seek")
    page.locator("#panel [data-act=back]").click()
    assert rows.first.get_attribute("data-v") == rid
    panel.locator("[data-act=close]").click()


def check_portrait(page, data, english, player=None):
    if player:
        card = page.locator(".player-card")
        label = card.locator(".main-agent")
        assert query(page.url)["player"] == player["id"]
        assert ("Most played" if english else "常用角色") in label.text_content()
        main, count = max(player["agents"], key=lambda agent: agent[1])
        name = page.locator(".profile-picks .active img").get_attribute("alt")
        assert label.locator("text").nth(1).text_content() == name
        total = player["n"]
    else:
        card = page.locator(".team-card")
        label = card.locator(".main-lineup")
        assert ("Top lineup" if english else "常用阵容") in label.text_content()
        comp = max(data["economy"]["comps"], key=lambda entry: entry["n"])
        main, count, total = comp["key"], comp["n"], data["n"]
    assert label.locator("text").last.text_content() == f"{count} / {total}"
    box, tag = card.bounding_box(), label.bounding_box()
    assert all(tag[a] + tag[b] / 2 < box[a] + box[b] / 2 for a, b in (("x", "width"), ("y", "height")))
    agents = [re.sub("[^a-z]", "", name.lower()) for name in main.split("+")]
    actual = card.locator("image").evaluate_all("images => images.map(img => img.getAttribute('href'))")
    assert actual == [f"/art/agents/{agent}.png" for agent in agents]


def check_profile(page, profile, subject):
    metrics = profile["metrics"]
    scores = [score(m["score"]) for m in metrics]
    card = page.locator(f".{subject}-card")
    assert len(metrics) == 6 and card.is_visible()
    assert profile["overall"] == average(metrics)
    assert card.locator(".overall").text_content() == score(profile["overall"])
    assert card.locator(".card-stat").all_text_contents() == scores
    axes = page.locator(".axis-toggle")
    assert axes.locator("strong").all_text_contents() == scores
    # A detail omits round lists that exactly match its parent axis.
    groups = [[dict(rids=m["rids"], hit_rids=m["hit_rids"]) | d for d in m["details"]]
              for m in metrics]
    sample = max((d for group in groups for d in group),
                 key=lambda d: (0 < len(d["hit_rids"]) < len(d["rids"]), len(d["hit_rids"]), len(d["rids"])))
    assert sample["rids"]
    for i, metric in enumerate(metrics):
        axis = axes.nth(i)
        key = metric["key"]
        assert axis.get_attribute("data-v") == key
        if axis.get_attribute("aria-expanded") != "true":
            axis.click()
        assert axis.get_attribute("aria-expanded") == "true"
        assert query(page.url).get("axis", "kpr") == key
        details = groups[i]
        rows = page.locator(".profile-detail")
        assert len(details) == rows.count() == 3
        assert metric["score"] == average(details), key
        assert rows.locator("strong").all_text_contents() == [score(d["score"]) for d in details]
        for j, detail in enumerate(details):
            row = rows.nth(j)
            assert row.locator("b").inner_text() not in ("", "undefined")
            assert (row.get_attribute("data-act") == "evidence") == bool(detail["rids"]), detail["key"]
            if detail is sample:
                check_evidence(page, row, detail["hit_rids"], detail["rids"])
    page.locator("[data-act=profileView][data-v=radar]").click()
    state = query(page.url)
    assert state["face"] == "radar" and state.get("subject", "player") == subject
    assert ("player" in state) == (subject == "player")
    assert state["axis"] == metrics[-1]["key"]
    page.reload()
    ready(page)
    chart = page.locator(".profile-chart")
    assert chart.locator(".axis-score").all_text_contents() == scores
    assert chart.locator("circle").count() == 6 - scores.count("—")
    assert chart.locator("polygon[fill-opacity]").count() == int("—" not in scores)
    assert axes.last.get_attribute("aria-expanded") == "true"
    axes.last.click()
    assert page.locator(".profile-detail").count() == 0 and query(page.url)["axis"] == "none"
    page.locator("[data-act=profileView][data-v=card]").click()
    assert card.is_visible() and "face" not in query(page.url)


def side_by_side(items):
    left, right = [item.bounding_box() for item in items.all()]
    assert left["x"] + left["width"] <= right["x"] and abs(left["y"] - right["y"]) < 2, (left, right)


def paired_scores(left, right):
    return [score(item["score"]) for pair in zip(left, right, strict=True) for item in pair]


def check_values(page, left, right):
    ready(page)
    axes = page.locator(".compare-axis")
    assert page.locator(".compare-overall b").all_text_contents() == [score(p["overall"]) for p in (left, right)]
    assert axes.count() == 6
    assert axes.locator("strong").all_text_contents() == paired_scores(left["metrics"], right["metrics"])
    side_by_side(axes.first.locator("strong"))


def check_radars(page, left, right):
    page.locator("[data-act=profileView][data-v=radar]").click()
    charts = page.locator(".compare-radars svg")
    side_by_side(charts)
    split = charts.locator(".axis-score").all_text_contents()
    page.locator("[data-act=radarLayout][data-v=overlay]").click()
    assert charts.count() == 1 and query(page.url)["overlay"] == "1"
    page.reload()
    ready(page)
    assert charts.count() == 1
    assert charts.locator(".axis-score").all_text_contents() == split
    for series, profile in zip(charts.locator(".radar-series").all(), (left, right), strict=True):
        scores = [score(m["score"]) for m in profile["metrics"]]
        assert series.locator(".axis-score").all_text_contents() == scores
        assert series.locator("polygon").count() == int("—" not in scores)
    page.locator("[data-act=radarLayout][data-v=split]").click()
    side_by_side(charts)


def report(page, data, **filters):
    """Independently request the expected scope, without reading filters back from the UI."""
    params = data["scope"] | filters | {"mode": "profiles"}
    response = page.request.get(urljoin(page.url, "/api/report"), params=params)
    assert response.ok, params
    return response.json()


def check_scopes(page, data, opponent):
    # Both slots now hold the same team. Use a real game to keep the right side nonempty.
    game = report(page, data, against=opponent)["rounds"][0]
    right_side = game["side"]
    left_side = "defender" if right_side == "attacker" else "attacker"
    series = next((r["series_id"] for r in data["rounds"] if r["side"] == left_side), game["series_id"])
    for slot, choice, side, field, value in (
        ("a", "leftSide", left_side, "series", series),
        ("b", "compareSide", right_side, "against", opponent),
    ):
        page.select_option(f"[data-choice={choice}]", side)
        ready(page)
        page.locator(f"[data-act=compareFilters][data-v={slot}]").click()
        page.select_option(f"#panel [data-choice=draft-{field}]", value)
        page.locator("#panel [data-act=apply]").click()
        ready(page)

    page.reload()
    ready(page)
    state = query(page.url)
    assert (state["side"], state["series"]) == (left_side, series)
    assert (state["compareSide"], state["compareAgainst"]) == (right_side, opponent)
    left = report(page, data, side=left_side, series=series)
    right = report(page, data, side=right_side, against=opponent)
    if left["n"]:
        check_values(page, left["team_profile"], right["team_profile"])
    else:
        assert page.locator(".comparison .empty").is_visible()
    check_evidence(page, page.locator(".series-b [data-act=evidence]"), [r["rid"] for r in right["rounds"]])

    page.locator("[data-act=compareReset][data-v=a]").click()
    check_values(page, data["team_profile"], right["team_profile"])
    state = query(page.url)
    assert not {"side", "series"} & state.keys()
    assert (state["compareSide"], state["compareAgainst"]) == (right_side, opponent)
    # A right side with no filters must stay unfiltered after opening the saved link.
    page.select_option("[data-choice=leftSide]", right_side)
    ready(page)
    page.locator("[data-act=compareReset][data-v=b]").click()
    ready(page)
    page.reload()
    check_values(page, report(page, data, side=right_side)["team_profile"], data["team_profile"])
    state = query(page.url)
    assert state["side"] == right_side and not {"compareSide", "compareAgainst"} & state.keys()
    page.select_option("[data-choice=leftSide]", "")
    check_values(page, data["team_profile"], data["team_profile"])

    current = data["scope"]["map"]
    maps = page.locator("[data-choice=compareMap] option").evaluate_all("options => options.map(o => o.value)")
    if len(maps) > 1:
        other = next(m for m in maps if m != current)
        alternate = report(page, data, map=other)
        page.select_option("[data-choice=compareMap]", other)
        ready(page)
        page.reload()
        check_values(page, data["team_profile"], alternate["team_profile"])
        assert query(page.url)["compareMap"] == other
        assert page.locator("[data-choice=leftMap]").input_value() == current
        page.select_option("[data-choice=leftMap]", other)
        check_values(page, alternate["team_profile"], alternate["team_profile"])
        page.select_option("[data-choice=leftMap]", current)
        check_values(page, data["team_profile"], alternate["team_profile"])


def check_comparison(page, data):
    opponent = page.locator("[data-choice=against] option").nth(1).get_attribute("value")
    compare = page.locator("[data-act=profileCompare]")
    compare.click()
    ready(page)
    state = query(page.url)
    assert state["compare"] == "1" and state["compareTeam"] == data["scope"]["team"]
    assert state["compareMap"] == data["scope"]["map"]
    assert state["player"] != state["comparePlayer"]
    lineup = {p["id"]: p["profile"] for p in data["players"]}
    selection = next(pid for pid in lineup if pid not in (state["player"], state["comparePlayer"]))
    page.locator("[data-choice=leftPlayer]").select_option(selection)
    left = lineup[selection]
    check_values(page, left, lineup[state["comparePlayer"]])

    page.select_option("[data-choice=comparePlayer]", selection)
    check_values(page, left, left)
    player = next(p for p in data["players"] if p["id"] == selection)
    side = next(r["side"] for r in data["rounds"] if r["rid"] in player["rids"])
    page.select_option("[data-choice=compareSide]", side)
    ready(page)
    page.reload()
    subset = report(page, data, side=side)
    filtered = next(p for p in subset["players"] if p["id"] == selection)
    check_values(page, left, filtered["profile"])
    state = query(page.url)
    assert state["player"] == state["comparePlayer"] == selection
    assert "side" not in state and state["compareSide"] == side
    page.locator("[data-act=compareReset][data-v=b]").click()
    check_values(page, left, left)

    team = page.locator("[data-choice=compareTeam]")
    with page.expect_response(lambda r: query(r.url).get("mode") == "profiles") as response:
        team.select_option(opponent)
    ready(page)
    peer = response.value.json()
    assert peer["scope"]["team"] == opponent and peer["scope"]["map"] == data["scope"]["map"]
    player = next(p for p in reversed(peer["players"]) if p["id"] != selection)
    page.locator("[data-choice=comparePlayer]").select_option(player["id"])
    right = player["profile"]
    check_values(page, left, right)
    kills = page.locator(".compare-axis[data-v=kpr]")
    if kills.get_attribute("aria-expanded") == "true":
        kills.click()
    kills.press("Enter")
    assert kills.evaluate("el => el === document.activeElement"), "Focus lost on expanding a rating"
    details = page.locator(".compare-detail")
    assert details.count() == 3
    metric = right["metrics"][0]
    expected = paired_scores(left["metrics"][0]["details"], metric["details"])
    assert details.locator("strong").all_text_contents() == expected
    check_evidence(page, details.first.locator(".compare-value").nth(1), metric["hit_rids"], metric["rids"])
    check_radars(page, left, right)
    assert query(page.url)["comparePlayer"] == player["id"]
    page.locator("[data-act=profileSubject][data-v=team]").click()
    ready(page)
    assert team.input_value() == opponent
    check_values(page, data["team_profile"], peer["team_profile"])
    check_radars(page, data["team_profile"], peer["team_profile"])
    page.locator("[data-act=profileView][data-v=card]").click()
    primary = data["scope"]["team"]
    page.locator("[data-choice=leftTeam]").select_option(opponent)
    check_values(page, peer["team_profile"], peer["team_profile"])
    assert team.input_value() == opponent
    page.locator("[data-choice=leftTeam]").select_option(primary)
    check_values(page, data["team_profile"], peer["team_profile"])
    team.select_option(primary)
    check_values(page, data["team_profile"], data["team_profile"])
    check_scopes(page, data, opponent)
    compare.click()
    assert not any(key.startswith("compare") for key in query(page.url))


def exercise(page, root, english):
    problems = []
    page.on("pageerror", lambda error: problems.append(str(error)))
    page.on("response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    with page.expect_response("**/api/report?*") as response:
        page.goto(root + "/?page=profiles" + ("&lang=en" if english else ""))
    ready(page)
    data = response.value.json()
    picks = page.locator(".profile-picks [data-act=pickPlayer]")
    players = data["players"]
    assert picks.count() == len(players)
    assert page.locator(".axis-toggle[aria-expanded=true]").get_attribute("data-v") == "kpr"
    # Exercise a non-default player, preferring someone who played multiple agents.
    index = max(range(1, len(players)), key=lambda i: len(players[i]["agents"]))
    picks.nth(index).click()
    player = players[index]
    check_portrait(page, data, english, player)
    check_profile(page, player["profile"], "player")
    team = page.locator("[data-act=profileSubject][data-v=team]")
    team.click()
    assert query(page.url)["subject"] == "team"
    assert ("Team" if english else "战队") in team.text_content()
    check_portrait(page, data, english)
    check_evidence(page, page.locator(".profile-more [data-act=evidence]").last, data["economy"]["comps"][0]["rids"])
    check_profile(page, data["team_profile"], "team")
    page.locator("[data-act=profileSubject][data-v=player]").click()
    assert page.locator(".player-card").is_visible()
    team.click()
    picks.first.click()
    check_portrait(page, data, english, players[0])
    assert query(page.url).get("subject", "player") == "player"
    check_comparison(page, data)
    picks.nth(index).click()
    side = data["rounds"][0]["side"]
    with page.expect_response("**/api/report?*") as filtered:
        page.locator(f"[data-act=side][data-v={side}]").click()
    ready(page)
    assert query(page.url)["side"] == side
    subset = filtered.value.json()
    selected = next((p for p in subset["players"] if p["id"] == player["id"]), subset["players"][0])
    check_portrait(page, subset, english, selected)
    team.click()
    check_portrait(page, subset, english)
    filtered_team = subset["team_profile"]
    assert page.locator(".team-card .card-stat").all_text_contents() == [
        score(m["score"]) for m in filtered_team["metrics"]]
    assert not problems, problems


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--browser", help="Path to a Chromium-compatible browser")
    args = parser.parse_args()
    executable = args.browser or shutil.which("chromium") or shutil.which("google-chrome")
    launch = {"executable_path": executable} if executable else {}
    if not launch and sys.platform == "win32":
        launch = {"channel": "msedge"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, **launch)
        for width, locale in ((1440, "zh-CN"), (390, "en-US")):
            with browser.new_context(viewport={"width": width, "height": 844}, locale=locale) as context:
                context.set_default_timeout(8000)
                exercise(context.new_page(), f"http://127.0.0.1:{args.port}", locale == "en-US")
                print(f"PASS {width}px {locale} · player and team profiles, comparisons, radars, evidence and URL state")
        browser.close()
