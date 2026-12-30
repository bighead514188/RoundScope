"""Exercise the sentinel atlas, filters, round evidence and board return."""
from urllib.parse import urlencode

from playwright.sync_api import expect

from check_prep import fits, load, query, run, sample


def workspace(page, english):
    scope, _, _ = sample(page.request.get("/api/catalog").json())
    main = dict(team=scope["team"], against=scope["opponent"], map=scope["map"], side=scope["side"])
    if english:
        main["lang"] = "en"
    page.goto("/?" + urlencode(main))
    page.locator("#workspace:not([aria-busy]) .kpi").first.wait_for()
    fits(page)
    size = page.viewport_size
    for width in (1491, 1500, 1536):
        page.set_viewport_size(size | {"width": width})
        assert page.locator(".top-inner").evaluate("el => el.scrollWidth <= el.clientWidth + 1"), width
    page.set_viewport_size(size)
    load(page, page.locator("a[href*='prep.html']").first.click, scope)
    return scope


def atlas(page, action):
    with page.expect_response("**/api/atlas?*") as response:
        action()
    reply = response.value
    assert reply.ok, reply.url
    data = reply.json()
    page.locator(".atlas #main-map canvas").wait_for()
    page.locator("#main-map img").first.evaluate("img => img.decode()")
    assert data["total"] == len(data["events"]) == data["located"] + data["unknown"]
    assert data["located"] == sum(bool(event["xy"]) for event in data["events"])
    assert query(page.url)["view"] == "atlas"
    assert query(reply.url).items() <= query(page.url).items()
    fits(page)
    return data


def proof(page, data):
    for kind in ("zones", "hotspots", "combos"):
        if not data[kind]:
            continue
        item = data[kind][0]
        assert len(item["rids"]) == item["hits"]
        assert item["n"] == len(set(item["rids"] + item["counter_rids"]))
        for side, key in (("hits", "rids"), ("exceptions", "counter_rids")):
            if not item[key]:
                continue
            page.locator(f'[data-atlas={kind}][data-index="0"][data-proof={side}]').first.click()
            rows = page.locator("dialog[open] a[data-rid]")
            expect(rows).to_have_count(len(item[key]))
            assert sorted(rows.evaluate_all("rows => rows.map(r => r.dataset.rid)")) == sorted(item[key])
            page.keyboard.press("Escape")
            expect(rows).to_have_count(0)


def exercise(page, english):
    scope = workspace(page, english)
    tab = page.locator("#views [data-view=atlas]")
    expect(tab).to_contain_text("Sentinel" if english else "哨兵")
    data = atlas(page, tab.click)
    assert data["zones"] and data["hotspots"]
    expect(tab).to_have_attribute("aria-current", "page")
    proof(page, data)
    page.locator("[data-atlas-mode=scatter]").click()
    canvas = page.locator("#main-map canvas")
    box = canvas.bounding_box()
    point = next(e for e in data["events"] if e["xy"])
    x, y = point["xy"]
    canvas.click(position={"x": x * box["width"], "y": y * box["height"]})
    expect(page.locator(f'dialog[open] a[data-rid="{point["rid"]}"]')).to_be_visible()
    page.keyboard.press("Escape")
    page.locator("[data-atlas-mode=heat]").click()
    original = query(page.url)
    hero = data["hotspots"][0]["agent"]
    filtered = atlas(page, lambda: page.select_option("[data-choice=hero]", hero))
    assert filtered["events"] and all(e["agent"] == hero for e in filtered["events"])
    assert query(page.url)["hero"] == hero
    restored = atlas(page, page.go_back)
    assert query(page.url) == original and restored["events"] == data["events"]
    event = data["events"][0]
    for key, field in (("ability", "ability"), ("caster", "player_id")):
        value = event[field]
        filtered = atlas(page, lambda: page.select_option(f"[data-choice={key}]", value))
        assert query(page.url)[key] == value
        assert filtered["events"] and all(e[field] == value for e in filtered["events"])
    atlas(page, lambda: page.select_option("[data-choice=window]", "round"))
    saved = query(page.url)
    assert saved == original | {"window": "round"}
    page.locator("#board").click()
    page.locator("#steps .lit").wait_for()
    assert query(page.url)["map"] == scope["map"]
    atlas(page, page.locator("[data-do=back][aria-label]").click)
    assert query(page.url) == saved


if __name__ == "__main__":
    run(exercise)
