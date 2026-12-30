"""Exercise rule and mock-AI counterplans, saved boards and offline fallback."""
from urllib.parse import urlsplit

from playwright.sync_api import expect

from check_atlas import workspace
from check_prep import fits, query, run


MOCK = dict(plan=1, brief="Mock briefing only", calls=["Call A", "Call B", "Call C"],
            model="mock", local=True)


def mock_coach(context):
    """Only the fixture service may receive reads. No model receives any requests."""
    host = urlsplit(context.request.get("/api/health", max_redirects=0).url).netloc
    posts, blocked = [], []

    def route(r):
        req = r.request
        url = urlsplit(req.url)
        if url.scheme == "http" and url.netloc == host:
            if url.path == "/api/coach/status" and req.method == "GET":
                return r.fulfill(json=dict(ready=True, model="mock", local=True))
            if url.path == "/api/coach/counter" and req.method == "POST":
                posts.append(req.post_data_json)
                if len(posts) == 1:
                    return r.fulfill(json=MOCK)
                return r.fulfill(status=503, json=dict(code="busy", error="Busy"))
            if req.method == "GET" and not url.path.startswith("/api/coach"):
                return r.continue_()
        blocked.append((req.method, url.path))
        r.abort()

    context.route("**/*", route)
    context.route_web_socket("**/*", lambda ws: (blocked.append("socket"), ws.close()))
    return posts, blocked


def counter(page, action):
    with page.expect_response("**/api/counter?*") as result:
        action()
    assert result.value.ok, result.value.url
    data = result.value.json()
    page.locator(".counter [data-counter-board]").wait_for()
    assert query(page.url)["view"] == "counter"
    assert len(data["plans"]) == 2
    expect(page.locator("[data-choice=card]")).to_have_value(data["card"]["id"])
    expect(page.locator("[data-choice=composition]")).to_have_value(data["composition"])
    fits(page)
    return data


def saved(page, plan_id):
    return page.evaluate("async id => (await import('/board-store.js')).loadPlan(id)", plan_id)


def board(page, data, index, lang, *, ai=False):
    source = query(page.url)
    page.locator("[data-counter-board]").click()
    steps = page.locator("#steps button")
    expect(steps).to_have_count(3)
    plan_id = query(page.url)["id"]
    plan = saved(page, plan_id)
    assert plan["map"] == source["map"] and len(plan["steps"]) == 3
    rule = data["plans"][index]
    for i, step in enumerate(plan["steps"]):
        original = rule["steps"][i]
        assert original["note"][lang] in step["note"]
        assert (MOCK["calls"][i] in step["note"]) == ai
        point = original["xy"] or (data["focus"] or {}).get("xy")
        if point:
            marker = next(it for it in step["items"] if it["kind"] == "utility")
            assert marker["utility"] == original["utility"]
            assert all(abs(marker[key] - value * 1000) <= 0.5 for key, value in zip(("x", "y"), point))
            assert any(it["kind"] == "text" for it in step["items"])
    assert (MOCK["brief"] in plan["steps"][0]["note"]) == ai
    steps.nth(1).click()
    assert query(page.url)["step"] == "2"
    page.reload()
    expect(steps.nth(1)).to_have_class("lit")
    assert saved(page, plan_id) == plan
    counter(page, page.locator("[data-do=back][aria-label]").click)
    assert query(page.url) == source
    return plan


def failure(context, url):
    # Isolate the intentional 503 from the success page's HTTP error checks.
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    counter(page, lambda: page.goto(url))
    with page.expect_response("**/api/coach/counter") as response:
        page.locator("[data-counter-ai]").click()
    assert response.value.status == 503
    expect(page.locator(".counter-error")).to_be_visible()
    expect(page.locator("[data-counter-board]")).to_be_enabled()
    expect(page.locator(".counter-output")).to_be_hidden()
    page.locator('[data-counter-plan="1"]').click()
    expect(page.locator('[data-counter-plan="1"]')).to_have_attribute("aria-pressed", "true")
    assert not errors, errors
    page.close()


def exercise(page, english):
    posts, blocked = mock_coach(page.context)
    lang = "en" if english else "zh"
    scope = workspace(page, english)
    entry = page.locator("[data-prep=counter]" if english else "[data-view=counter]").first
    data = counter(page, entry.click)
    card = next(c for c in data["cards"] if c["counter_rids"] and c["id"] != data["card"]["id"])
    lineup = next(c for c in data["compositions"] if c != data["composition"])
    counter(page, lambda: page.select_option("[data-choice=card]", card["id"]))
    data = counter(page, lambda: page.select_option("[data-choice=composition]", lineup))
    assert data["card"]["id"] == card["id"] and data["composition"] == lineup
    assert data["focus"]["rid"] in card["rids"]
    expect(page.locator(".counter-pin")).to_be_visible()
    for mode, key in (("hits", "rids"), ("exceptions", "counter_rids")):
        page.locator(f"[data-counter-proof={mode}]").click()
        rows = page.locator("dialog[open] a[data-rid]")
        expect(rows).to_have_count(len(card[key]))
        assert sorted(rows.evaluate_all("links => links.map(a => a.dataset.rid)")) == sorted(card[key])
        page.keyboard.press("Escape")
    for index in (1, 0):
        button = page.locator(f'[data-counter-plan="{index}"]')
        button.click()
        expect(button).to_have_attribute("aria-pressed", "true")
    rule = board(page, data, 0, lang)
    assert not posts
    page.locator("[data-counter-ai]").click()
    expect(page.locator(".counter-output")).to_contain_text(MOCK["brief"])
    assert len(posts) == 1 and set(posts[0]) == {"scope", "lang"} and posts[0]["lang"] == lang
    request = posts[0]["scope"]
    assert all(request.get(key, "") == value for key, value in scope.items())
    assert request["composition"] == lineup and request["card"] == card["id"]
    ai = board(page, data, 1, lang, ai=True)
    assert ai["id"] != rule["id"] and saved(page, rule["id"]) == rule
    failure(page.context, page.url)
    assert len(posts) == 2 and not blocked, blocked


if __name__ == "__main__":
    run(exercise)
