"""Draw two Lotus paths, check distinct-round proximity and transfer one to the board."""
from math import floor

from playwright.sync_api import expect

from check_atlas import workspace
from check_counter import saved
from check_prep import fits, query, run


def observations(page, action):
    with page.expect_response("**/api/routes?*") as response:
        action()
    reply = response.value
    assert reply.ok and query(page.url)["view"] == "routes"
    page.locator("svg[data-route-canvas]").wait_for()
    fits(page)
    return reply.json()


def place(page, xy):
    canvas = page.locator("svg[data-route-canvas]")
    box = canvas.bounding_box()
    canvas.click(position={"x": xy[0] * box["width"], "y": xy[1] * box["height"]})


def move_vertex(page):
    vertex = page.locator('circle[data-path=B][data-route-point="1"]')
    vertex.scroll_into_view_if_needed()
    box = vertex.bounding_box()
    x, y = box["x"] + box["width"]/2, box["y"] + box["height"]/2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 22, y + 12, steps=6)
    page.mouse.up()


def toggle_layers(page):
    dots = page.locator(".route-stage canvas")
    visible = "c => c.getContext('2d').getImageData(0,0,c.width,c.height).data.some(Boolean)"
    layers = page.locator("[data-route-layer]").all()
    assert len(layers) == 3
    for layer in layers:
        layer.uncheck()
    assert not dots.evaluate(visible)
    for layer in layers:
        layer.check()
    assert dots.evaluate(visible)


def assess(page, action, lengths, radius):
    def matches(response):
        if not response.url.endswith("/api/routes/evaluate"):
            return False
        body = response.request.post_data_json
        return body["radius"] == radius and {k: len(p) for k, p in body["paths"].items()} == lengths

    with page.expect_response(matches) as result:
        action()
    reply = result.value
    assert reply.ok and reply.request.method == "POST", reply.url
    payload, data = reply.request.post_data_json, reply.json()
    assert data["radius"] == radius and data["results"].keys() == lengths.keys()
    assert data["window"] == payload["scope"].get("window", "opening")
    for key in lengths:
        page.locator(f".route-result [data-route={key}]").wait_for()
    return payload["paths"], data["results"]


def validate(data, points, result, radius):
    """Reconstruct the expected round sets from the displayed observations in metres."""
    def metres(xy):
        return complex(xy[0] * data["scale"][0], xy[1] * data["scale"][1])

    def group(actual, hits, eligible):
        assert len(actual["rids"]) == actual["hits"] == len(hits)
        assert set(actual["rids"]) == hits
        assert actual["n"] == len(eligible) == actual["hits"] + len(actual["counter_rids"])
        assert set(actual["counter_rids"]) == eligible - hits

    events = data["events"]
    eligible = {e["rid"] for e in events}
    assert len(eligible) == data["eligible"]
    layers = {name: set() for name in ("setup", "utility", "operator")}
    points = list(map(metres, points))
    for a, b, segment in zip(points[:-1], points[1:], result["segments"], strict=True):
        hits = set()
        for event in events:
            p = metres(event["xy"])
            # The real part in segment coordinates is progress from the start to the end.
            t = min(1, max(0, ((p - a) / (b - a)).real))
            if abs(p - (a + t * (b - a))) <= radius + 1e-9:
                hits.add(event["rid"])
                layers[event["kind"]].add(event["rid"])
        group(segment, hits, eligible)
    for name, hits in layers.items():
        group(result["layers"][name], hits, {e["rid"] for e in events if e["kind"] == name})
    group(result, set.union(*layers.values()), eligible)


def evidence(page, button, expected):
    assert expected
    button.click()
    links = page.locator("dialog[open] a[data-rid]")
    expect(links).to_have_count(len(expected))
    assert sorted(links.evaluate_all("links => links.map(a => a.dataset.rid)")) == sorted(expected)
    page.keyboard.press("Escape")
    expect(links).to_have_count(0)


def board(page, button, paths, result):
    source = query(page.url)
    path = paths["A"]
    button.click()
    page.locator("#steps .lit").wait_for()
    plan = saved(page, query(page.url)["id"])
    assert len(plan["steps"]) == 1 and plan["map"] == source["map"]
    items = plan["steps"][0]["items"]
    arrow, = [item for item in items if item["kind"] == "arrow"]
    points = [[arrow["x"], arrow["y"]], *arrow["points"]]
    assert points == [[floor(c * 1000 + 0.5) for c in point] for point in path]
    pin, = [item for item in items if item["kind"] == "pin"]
    i = max(range(len(result["segments"])), key=lambda j: result["segments"][j]["hits"])
    assert [pin["x"], pin["y"]] == [floor((a+b)*500 + 0.5) for a, b in zip(*path[i:i+2])]
    restored, _ = assess(page, page.locator("[data-do=back][aria-label]").click, {"A": 3, "B": 3}, 4)
    assert query(page.url) == source and restored == paths


def exercise(page, english):
    scope = workspace(page, english)
    assert scope["map"] == "lotus", "This check uses the Lotus A and B callouts"
    data = observations(page, page.locator("[data-view=routes]").click)
    sites = {m["name"]: m["xy"] for m in data["markers"]}
    place(page, sites["A Door"])
    place(page, sites["A Site"])
    place(page, sites["A Stairs"])
    page.locator("[data-route-path=B]").click()
    place(page, sites["B Pillars"])
    place(page, sites["B Main"])
    lengths = {"A": 3, "B": 3}
    paths, results = assess(page, lambda: place(page, sites["B Site"]), lengths, 8)
    for key in lengths:
        validate(data, paths[key], results[key], 8)
    assert results["A"]["hits"] != results["B"]["hits"]
    delta = abs(results["A"]["hits"] - results["B"]["hits"])
    expect(page.locator(".route-delta")).to_contain_text(str(delta))
    assert sum(s["hits"] for s in results["A"]["segments"]) > results["A"]["hits"]
    fits(page)
    toggle_layers(page)
    undo = page.locator("[data-route-action=undo]")
    moved, moved_results = assess(page, lambda: move_vertex(page), lengths, 8)
    assert moved["B"][1] != paths["B"][1] and moved["A"] == paths["A"]
    validate(data, moved["B"], moved_results["B"], 8)
    assert assess(page, undo.click, lengths, 8)[0] == paths
    radius = page.locator("[data-route-radius]")
    narrowed, small = assess(page, lambda: radius.fill("4"), lengths, 4)
    assert narrowed == paths
    for key in lengths:
        validate(data, paths[key], small[key], 4)
        assert set(small[key]["rids"]) <= set(results[key]["rids"])
    left = page.locator(".route-result [data-route=A]")
    for mode, field in (("hits", "rids"), ("exceptions", "counter_rids")):
        evidence(page, left.locator(f"[data-proof={mode}]").first, small["A"][field])
    left.locator('[data-segment="0"]').click()
    expect(page.locator('[data-route-highlight=A]')).to_have_count(1)
    evidence(page, left.locator('[data-section="0"] [data-proof=hits]'), small["A"]["segments"][0]["rids"])
    evidence(page, left.locator('[data-layer-row=utility] [data-proof=hits]'), small["A"]["layers"]["utility"]["rids"])
    shorter, _ = assess(page, undo.click, {"A": 3, "B": 2}, 4)
    assert shorter["B"] == paths["B"][:2]
    edited, _ = assess(page, lambda: place(page, sites["A Link"]), lengths, 4)
    assert edited["A"] == paths["A"] and edited["B"] != paths["B"]
    with page.expect_response("**/api/routes?*") as updated:
        kept, middle = assess(page, lambda: page.select_option("[data-choice=window]", "middle"), lengths, 4)
    assert kept == edited and query(page.url)["window"] == "middle"
    for key in lengths:
        validate(updated.value.json(), kept[key], middle[key], 4)
    board(page, left.locator("[data-route-board]"), kept, middle["A"])
    page.locator("[data-route-path=A]").click()
    clone, pair = assess(page, page.locator("[data-route-action=copy]").click, lengths, 4)
    assert clone["A"] == clone["B"] == kept["A"] and pair["A"] == pair["B"]
    one, _ = assess(page, page.locator("[data-route-action=clear]").click, {"A": 3}, 4)
    assert one == {"A": kept["A"]}
    expect(page.locator("[data-route=B]")).to_have_count(0)


if __name__ == "__main__":
    run(exercise)
