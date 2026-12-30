"""Check Operator samples, time slices, evidence and recovery from an empty filter."""
from playwright.sync_api import expect

from check_atlas import workspace
from check_prep import fits, query, report, run


def sniper(page, action):
    with page.expect_response("**/api/sniper?*") as response:
        action()
    reply = response.value
    assert reply.ok, reply.url
    data = reply.json()
    page.locator(".sniper").wait_for()
    assert query(page.url)["view"] == "sniper" and query(reply.url).items() <= query(page.url).items()
    assert data["hits"] == len(data["rids"]) == data["known"] - len(data["counter_rids"])
    assert data["total"] == len(data["events"]) == data["located"] + data["dead"] + data["unknown"]
    assert data["located"] == sum(bool(e["xy"]) for e in data["events"])
    assert all(e["rid"] in data["rids"] for e in data["events"])
    fits(page)
    return data


def choose(page, key, value):
    selector = f".sniper select[data-choice={key}]"
    result = sniper(page, lambda: page.select_option(selector, value))
    expect(page.locator(selector)).to_have_value(value)
    assert query(page.url).get(key, "") == value
    return result


def proof(page, data):
    for name in ("overall", "owners", "economy", "zones"):
        item = data if name == "overall" else data[name][0]
        for mode, key in (("hits", "rids"), ("exceptions", "counter_rids")):
            if not item.get(key):
                continue
            page.locator(f'[data-sniper={name}][data-index="0"][data-proof={mode}]').click()
            rows = page.locator("dialog[open] a[data-rid]")
            expect(rows).to_have_count(len(item[key]))
            assert sorted(rows.evaluate_all("rows => rows.map(r => r.dataset.rid)")) == sorted(item[key])
            page.keyboard.press("Escape")
            expect(rows).to_have_count(0)


def exercise(page, english):
    scope = workspace(page, english)
    tab = page.locator("#views [data-view=sniper]")
    expect(tab).to_contain_text("Sniper" if english else "狙击")
    entry = page.locator("[data-prep=sniper]").first
    data = sniper(page, entry.click if english and entry.count() else tab.click)
    expect(tab).to_have_attribute("aria-current", "page")
    rows = report(page, scope["opponent"], scope["map"], "defender", "")
    assert data["n"] == len(rows) and data["side"] == "defender"
    assert set(data["rids"]) == {r["rid"] for r in rows if r["operators"]}
    assert set(data["counter_rids"]) == {r["rid"] for r in rows if r["operators"] == 0}
    assert data["window"] == "opening" and data["located"]
    assert all(0 <= e["t"] < 20000 for e in data["events"])
    proof(page, data)
    page.locator("#main-map img").first.evaluate("img => img.decode()")
    page.locator("[data-atlas-mode=scatter]").click()
    expect(page.locator("#main-map.scatter")).to_be_visible()
    middle = choose(page, "window", "middle")
    assert middle["rids"] == data["rids"]
    assert all(20000 <= e["t"] < 40000 for e in middle["events"])
    assert middle["dead"] == sum(e["alive"] is False for e in middle["events"])
    assert all(not e["xy"] for e in middle["events"] if e["alive"] is False)
    late = choose(page, "window", "40")
    assert all(e["t"] == 40000 for e in late["events"])
    tick = choose(page, "window", "10")
    assert tick["sampled"] and tick["events"]
    assert all(e["t"] == 10000 for e in tick["events"])
    owner = data["owners"][0]
    choose(page, "hero", owner["agent"])
    filtered = choose(page, "caster", owner["id"])
    assert filtered["events"]
    assert all(e["agent"] == owner["agent"] and e["player_id"] == owner["id"] for e in filtered["events"])
    empty = choose(page, "buy", "pistol")
    assert empty["hits"] == 0 and not empty["events"]
    expect(page.locator(".sniper-empty")).to_be_visible()
    restored = sniper(page, page.go_back)
    assert restored["events"] == filtered["events"]
    assert sniper(page, page.reload)["events"] == filtered["events"]


if __name__ == "__main__":
    run(exercise)
