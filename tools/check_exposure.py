"""Check self-scouting scope, held-out series and round links in both languages."""
from playwright.sync_api import expect

from check_atlas import workspace
from check_prep import fits, query, report, run


def exposure(page, action, scope):
    with page.expect_response("**/api/exposure?*") as response:
        action()
    reply = response.value
    assert reply.ok, reply.url
    data = reply.json()
    page.locator(".exposure").wait_for()
    assert query(page.url)["view"] == "exposure"
    for key, value in scope.items():
        assert query(reply.url).get(key, "") == query(page.url).get(key, "") == value, key
    rows = report(page, scope["team"], scope["map"], scope["side"], scope["patch"])
    if scope.get("composition"):
        rows = [r for r in rows if r["composition"] == scope["composition"]]
    assert all(r["team_id"] == scope["team"] and r["side"] == scope["side"] for r in data["rounds"])
    assert {r["rid"] for r in data["rounds"]} == {r["rid"] for r in rows}
    assert data["own_n"] == len(rows) == data["train_n"] + data["test_n"] + data["excluded_n"]
    expect(page.locator("article.exposure-card")).to_have_count(len(data["cards"]))
    fits(page)
    return data


def evidence(page, data, scope):
    rounds = {r["rid"]: r for r in data["rounds"]}
    recent = max(rounds.values(), key=lambda r: r["live_start"])["series_id"]
    assert recent == data["holdout"]
    assert data["test_n"] == sum(r["series_id"] == recent for r in rounds.values())
    assert data["train_n"] > 0 and data["test_n"] > 0
    checked = set()
    for index, card in enumerate(data["cards"]):
        for stage in ("train", "test"):
            group = card[stage]
            assert len(group["rids"]) == group["hits"]
            assert len(set(group["rids"] + group["counter_rids"])) == group["n"]
            for mode, key in (("hits", "rids"), ("exceptions", "counter_rids")):
                ids = group[key]
                assert all((rounds[rid]["series_id"] == recent) == (stage == "test") for rid in ids)
                button = page.locator(f'[data-exposure={stage}][data-index="{index}"][data-proof={mode}]')
                assert button.is_enabled() == bool(ids)
                if not ids or (stage, mode) in checked:
                    continue
                button.click()
                links = page.locator("dialog[open] a[data-rid]")
                expect(links).to_have_count(len(ids))
                actual = links.evaluate_all("nodes => nodes.map(a => a.dataset.rid)")
                assert sorted(actual) == sorted(ids)
                target = query(links.first.get_attribute("href"))
                assert (target["team"], target["side"], target["rid"]) == (scope["team"], scope["side"], actual[0])
                page.keyboard.press("Escape")
                expect(links).to_have_count(0)
                checked.add((stage, mode))
    assert {("train", "hits"), ("test", "hits")} <= checked
    assert any(mode == "exceptions" for _, mode in checked)


def exercise(page, english):
    scope = workspace(page, english)
    tab = page.locator("#views [data-view=exposure]")
    data = exposure(page, tab.click, scope)
    expect(tab).to_have_attribute("aria-current", "page")
    expect(page.locator(".prep-team")).to_have_count(1)
    expect(page.locator(".prep-team > div > b")).to_have_text(data["rounds"][0]["team_name"])
    page.locator("#home").click()
    entry = page.locator("#workspace:not([aria-busy]) a.self-link")
    expect(entry).to_be_visible()
    assert query(page.url)["page"] == "brain"
    fits(page)
    back = exposure(page, entry.click, {k: v for k, v in scope.items() if k != "opponent"})
    assert back["rounds"] == data["rounds"]
    scope["opponent"] = query(page.url)["opponent"]
    assert query(page.url).get("lang") == ("en" if english else None)
    evidence(page, data, scope)
    side = scope | {"side": "defender"}
    other = exposure(page, lambda: page.select_option("[data-choice=side]", "defender"), side)
    assert {r["rid"] for r in data["rounds"]}.isdisjoint(r["rid"] for r in other["rounds"])
    lineup = other["options"]["compositions"][0]
    selected = exposure(page, lambda: page.select_option("[data-choice=composition]", lineup),
                        side | {"composition": lineup})
    assert 0 < selected["own_n"] < other["own_n"]
    assert selected["holdout"] is None and selected["test_n"] == 0
    expect(page.locator(".exposure-limited").first).to_be_visible()
    assert all(card["test"]["n"] == 0 for card in selected["cards"])
    expect(page.locator(".exposure-heading span").first).to_have_text("Unverified" if english else "无法验证")
    target = query(page.locator("a[data-exposure-map]").first.get_attribute("href"))
    assert (target["team"], target["side"], target["composition"]) == (scope["team"], "defender", lineup)
    restored = exposure(page, page.go_back, side)
    assert restored["holdout"] == other["holdout"]
    expect(page.locator(".exposure-limited")).to_have_count(0)


if __name__ == "__main__":
    run(exercise)
