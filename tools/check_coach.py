"""Browser checks for AI coach UI with mock responses, never a model call.

Start a local read-only service with the current arena or four-series schema:
    python -m scout.server --db build/arena.duckdb --port 18984
    python tools/check_coach.py --port 18984
"""
import argparse
import re
import traceback
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


SERIES = "2748754"
TEAM = "79"
REPLAY = "**/api/replay?*"
COACH = "**/api/coach"
TEXT = """<em data-qa-coach="check">A&B 'sample'</em>"""
READY = dict(ready=True, model="Mock / UI only", local=True)


def load_rounds(context, base):
    """Load only local match metadata. All referenced replays use the real read-only API."""
    rounds = {}
    for arena in ("lotus", "abyss", "pearl"):
        reply = context.request.get(base + "/api/report", max_redirects=0,
                                    params={"team": TEAM, "series": SERIES, "map": arena})
        assert reply.ok, f"Fixture request failed ({reply.status})"
        for row in reply.json()["rounds"]:
            rounds[arena, row["round_no"]] = row
    assert ("lotus", 1) in rounds and ("abyss", 3) in rounds, "Missing series 2748754"
    return rounds


def reference(row, time):
    return dict(rid=row["rid"], map_name=row["map_name"], round_no=row["round_no"],
                elapsed_ms=time, fact="Marker " + TEXT)


class Mock:
    def __init__(self, context, base, rounds, lang):
        self.rounds, self.lang = rounds, lang
        self.status = READY
        self.next = None
        self.posts, self.errors = [], []
        self.checks = 0
        self.host = urlsplit(base).netloc
        context.route("**/*", self.route)
        context.route_web_socket("**/*", lambda ws: (self.errors.append("Unexpected socket"), ws.close()))
        context.on("page", lambda p: p.on("pageerror", lambda exc: self.errors.append(str(exc))))

    def report(self, scope, number=1):
        r = self.rounds["lotus", number]
        refs = [reference(r, 1550)]
        if scope != "round":
            refs.append(reference(self.rounds["lotus", 2], 3720))
        if scope == "series":
            refs.append(reference(self.rounds["abyss", 3], None))
        n = {"round": 1, "map": sum(m == "lotus" for m, _ in self.rounds),
             "series": len(self.rounds)}[scope]
        return dict(scope=scope, lang=self.lang, model=self.status["model"], local=self.status["local"],
                    provider="local",
                    cached=scope == "series", team=r["team_name"], opponent=r["opponent_name"],
                    series_id=SERIES, maps=3 if scope == "series" else 1, rounds=n,
                    summary=f"Mock {scope} R{number} " + TEXT, context="Context " + TEXT,
                    findings=[dict(title="Finding " + TEXT, diagnosis="Review " + TEXT,
                                   adjustment="Adjustment " + TEXT, refs=refs)],
                    drill="Practice " + TEXT, limitations=["Scope " + TEXT])

    def route(self, route):
        req = route.request
        url = urlsplit(req.url)
        if url.scheme in ("blob", "data"):
            return route.continue_()
        if url.scheme != "http" or url.netloc != self.host:
            self.errors.append("Blocked external request")
            return route.abort()
        if url.path == "/api/coach/status" and req.method == "GET":
            self.checks += 1
            if url.query:
                self.errors.append("Unexpected status query")
            return route.fulfill(json=self.status)
        if url.path == "/api/coach" and req.method == "POST":
            post = req.post_data_json
            self.posts.append(post)
            if url.query or set(post) != {"rid", "scope", "lang"} or post["lang"] != self.lang:
                self.errors.append("Unexpected coach request metadata")
            if self.next is not None:
                handler, self.next = self.next, None
                return handler(route)
            row = next(r for r in self.rounds.values() if r["rid"] == post["rid"])
            return route.fulfill(json=self.report(post["scope"], row["round_no"]))
        if req.method != "GET" or url.path.startswith("/api/coach"):
            self.errors.append("Unexpected " + req.method + " " + url.path)
            return route.abort()
        return route.continue_()


def source(page, mock, number=1, touch=False):
    btn = page.locator(f'.chips [data-v="{mock.rounds["lotus", number]["rid"]}"]')
    btn.tap() if touch else btn.click()
    expect(page.locator("#coach-toggle")).to_have_attribute("aria-expanded", "false")
    expect(page.locator(".event-panel")).to_be_visible()
    assert not page.locator("#coach").is_visible()
    toggle = page.locator("#coach-toggle")
    toggle.tap() if touch else toggle.click()
    expect(page.locator("#coach")).to_be_visible()
    expect(page.locator(".event-panel")).to_be_hidden()


def scope(page, key):
    button = page.locator(f'[data-coach-scope="{key}"]')
    button.click()
    expect(button).to_have_attribute("aria-pressed", "true")


def run(page, mock, key, number=1, touch=False):
    button = page.locator("#coach-run")
    button.tap() if touch else button.click()
    expect(page.locator(".coach-summary")).to_contain_text(f"Mock {key} R{number}")
    assert mock.posts[-1] == dict(scope=key, rid=mock.rounds["lotus", number]["rid"], lang=mock.lang)
    expect(page.locator("#coach [data-qa-coach]")).to_have_count(0)
    expect(page.locator(".coach-results")).to_contain_text(TEXT)


def position(page, row, time):
    expect(page.locator("#notepad [data-act=mark]")).to_have_attribute("data-v", row["rid"])
    expect(page.locator("#seek")).to_have_value(str(time))
    expect(page.locator(".match-head")).to_contain_text(f'R{row["round_no"]}')
    expect(page.locator(".evidence-details")).to_contain_text(row["game_id"])


def scopes_and_return(page, mock):
    source(page, mock)
    page.locator("#memo").fill("Private unsaved note")
    page.locator("#seek").evaluate("el => { el.value = 7234; el.dispatchEvent(new Event('input')) }")
    page.locator("#show-estimates").uncheck()
    page.locator("#coach-toggle").click()
    page.locator("[data-choice=etype]").select_option("kills")
    page.locator("#coach-toggle").click()
    assert not mock.posts
    for index, key in enumerate(("round", "map", "series"), 1):
        scope(page, key)
        run(page, mock, key)
        expect(page.locator("[data-coach-ref]")).to_have_count(index)
        report = mock.report(key)
        expect(page.locator(".coach-summary b")).to_contain_text(
            f"{report['maps']} 个地图局 · {report['rounds']} 个回合")
        page.locator(".coach-summary summary").click()
        expect(page.locator(".coach-summary details p")).to_have_text("Context " + TEXT)
    expect(page.locator(".coach-summary")).to_contain_text("缓存")
    refs = page.locator("[data-coach-ref]")
    refs.nth(1).click()
    position(page, mock.rounds["lotus", 2], 3720)
    expect(page.locator('[data-coach-scope="map"]')).to_be_disabled()
    expect(page.locator("#memo")).to_have_value("")
    page.locator("#memo").fill("Evidence draft")
    refs.nth(2).click()
    position(page, mock.rounds["abyss", 3], 0)
    expect(page.locator("#memo")).to_have_value("")
    refs.nth(1).click()
    position(page, mock.rounds["lotus", 2], 3720)
    expect(page.locator("#memo")).to_have_value("Evidence draft")
    page.locator("#coach-return").click()
    position(page, mock.rounds["lotus", 1], 7234)
    expect(page.locator("#show-estimates")).not_to_be_checked()
    expect(page.locator("#memo")).to_have_value("Private unsaved note")
    expect(page.locator("[data-choice=etype]")).to_have_value("kills")
    scope(page, "round")
    expect(page.locator(".coach-summary")).to_contain_text("Mock round")
    refs.first.click()
    position(page, mock.rounds["lotus", 1], 1550)
    page.keyboard.press("Escape")
    position(page, mock.rounds["lotus", 1], 7234)
    assert len(mock.posts) == 3 and mock.checks == 1
    page.locator('[data-act=step][data-v="1"]').click()
    position(page, mock.rounds["lotus", 1], 8000)


def retry(page, mock):
    mock.status = dict(READY, ready=False)
    source(page, mock)
    expect(page.locator("#coach-check")).to_be_visible()
    expect(page.locator("#coach-run")).to_have_count(0)
    mock.status = dict(READY, model="Mock model " + TEXT)
    page.locator("#coach-check").click()
    expect(page.locator(".coach-source")).to_contain_text(TEXT)
    expect(page.locator("#coach")).to_contain_text(re.compile("local model", re.I))
    assert not mock.posts
    mock.next = lambda route: route.fulfill(status=503, json=dict(error="Busy " + TEXT, code="busy"))
    page.locator("#coach-run").click()
    alert = page.locator("#coach [role=alert]")
    expect(alert).to_have_text("Busy " + TEXT)
    expect(page.locator("#coach [data-qa-coach]")).to_have_count(0)
    mock.next = lambda route: route.fulfill(json=mock.report("series"))
    page.locator("#coach-run").click()
    expect(alert).to_contain_text("retry")
    expect(page.locator("[data-coach-ref]")).to_have_count(0)
    scope(page, "map")
    run(page, mock, "map")
    expect(page.locator("#coach")).to_contain_text("Practice drill")
    assert not re.search(r"[\u3400-\u9fff]", page.locator("#coach").inner_text())
    page.route(REPLAY, lambda route: route.fulfill(status=503, json=dict(error="Busy")), times=1)
    ref = page.locator('[data-coach-ref="1"]')
    ref.click()
    expect(page.locator(".coach-notice")).to_contain_text("retry")
    position(page, mock.rounds["lotus", 1], 0)
    ref.click()
    position(page, mock.rounds["lotus", 2], 3720)
    expect(page.locator("#coach-return")).to_have_text("Original round")
    page.locator("#coach-return").click()
    position(page, mock.rounds["lotus", 1], 0)


def invalid_evidence(page, mock):
    source(page, mock)
    origin = mock.rounds["lotus", 1]
    missing = mock.report("round")
    del missing["summary"]
    empty = mock.report("round")
    empty["findings"][0]["refs"] = []
    wrong_round = mock.report("round")
    wrong_round["findings"][0]["refs"] = [reference(mock.rounds["lotus", 2], 1200)]
    wrong_map = mock.report("map")
    wrong_map["findings"][0]["refs"] = [reference(mock.rounds["abyss", 3], 1200)]
    for bad in (missing, empty, wrong_round, wrong_map):
        scope(page, bad["scope"])
        mock.next = lambda route: route.fulfill(json=bad)
        with page.expect_response(COACH):
            page.locator("#coach-run").click()
        expect(page.locator("#coach [role=alert]")).to_be_visible()
        expect(page.locator("[data-coach-ref]")).to_have_count(0)
        position(page, origin, 0)

    # A valid replay in the same match, but from the opponent's perspective.
    catalog = page.request.get(f"http://{mock.host}/api/catalog", max_redirects=0).json()
    team = next(t["id"] for t in catalog["teams"] if t["name"] == origin["opponent_name"])
    opposing = page.request.get(f"http://{mock.host}/api/report", max_redirects=0,
                                params={"team": team, "series": SERIES, "map": "lotus"}).json()
    other = next(r for r in opposing["rounds"] if r["round_no"] == 1)
    assert other["game_id"] == origin["game_id"] and other["team_id"] != origin["team_id"]
    payload = mock.report("map")
    payload["findings"][0]["refs"].append(reference(other, 900))
    mock.next = lambda route: route.fulfill(json=payload)
    run(page, mock, "map")
    page.locator('[data-coach-ref="2"]').click()
    expect(page.locator(".coach-notice")).to_contain_text("再次")
    position(page, origin, 0)
    expect(page.locator("#coach-return")).to_be_hidden()
    page.locator('[data-coach-ref="1"]').click()
    position(page, mock.rounds["lotus", 2], 3720)


def races(page, mock):
    source(page, mock)
    held = []

    def defer():
        mock.next = held.append
        with page.expect_request(COACH):
            page.locator("#coach-run").click()
        expect(page.locator("#coach-cancel")).to_be_visible()

    def release(payload):
        held.pop().fulfill(json=payload)
        page.wait_for_load_state("networkidle")

    defer()
    page.locator("#coach-cancel").click()
    release(mock.report("round"))
    expect(page.locator("#coach-run")).to_be_visible()
    expect(page.locator(".coach-summary")).to_have_count(0)
    defer()
    scope(page, "map")
    run(page, mock, "map")
    release(mock.report("round"))
    expect(page.locator(".coach-summary")).to_contain_text("Mock map R1")
    scope(page, "series")
    defer()
    page.locator("#panel [data-act=close]").click()
    source(page, mock, number=4)
    scope(page, "series")
    run(page, mock, "series", number=4)
    release(mock.report("series"))
    expect(page.locator(".coach-summary")).to_contain_text("Mock series R4")
    # The last evidence selection must win even when the earlier replay is delayed.
    page.route(REPLAY, held.append, times=1)
    with page.expect_request(REPLAY):
        page.locator('[data-coach-ref="1"]').click()
    page.locator('[data-coach-ref="2"]').click()
    position(page, mock.rounds["abyss", 3], 0)
    route = held.pop()
    assert parse_qs(urlsplit(route.request.url).query)["rid"] == [mock.rounds["lotus", 2]["rid"]]
    route.fulfill(status=503, json={"error": "Late failure"})
    page.wait_for_load_state("networkidle")
    expect(page.locator(".coach-notice")).to_be_empty()
    position(page, mock.rounds["abyss", 3], 0)
    page.locator("#coach-return").click()
    position(page, mock.rounds["lotus", 4], 0)


def stacked_replay(page, mock):
    page.locator(".game [data-act=evidence]").first.click()
    rows = page.locator("#panel .roundrow")
    before = rows.evaluate_all("items => items.map(e => e.dataset.v)")
    page.locator(f'#panel [data-v="{mock.rounds["lotus", 1]["rid"]}"]').click()
    page.locator("#coach-toggle").click()
    scope(page, "series")
    run(page, mock, "series")
    page.locator('[data-coach-ref="2"]').click()
    position(page, mock.rounds["abyss", 3], 0)
    expect(page.locator("#panel [data-act=back]")).to_be_hidden()
    page.keyboard.press("Escape")
    position(page, mock.rounds["lotus", 1], 0)
    page.keyboard.press("Escape")
    expect(rows.first).to_be_visible()
    assert before == rows.evaluate_all("items => items.map(e => e.dataset.v)")
    expect(page.locator("#coach-toggle")).to_have_count(0)


def event_handoff(page, mock):
    source(page, mock)
    scope(page, "map")
    run(page, mock, "map")
    held = []
    page.route(REPLAY, held.append, times=1)
    with page.expect_request(REPLAY):
        page.locator('[data-coach-ref="1"]').click()
    page.locator("#coach-toggle").click()
    page.locator("#eventlog [data-act=seek]").nth(3).click()
    selected = int(page.locator("#seek").input_value())
    held.pop().continue_()
    page.wait_for_load_state("networkidle")
    position(page, mock.rounds["lotus", 1], selected)
    expect(page.locator("#coach-return")).to_be_hidden()
    page.locator("#coach-toggle").click()
    expect(page.locator(".coach-notice")).to_be_empty()
    expect(page.locator(".coach-summary")).to_contain_text("Mock map R1")


def timeout_retry(page, mock):
    page.clock.install()
    source(page, mock)
    held = []
    mock.next = held.append
    with page.expect_request(COACH):
        page.locator("#coach-run").click()
    expect(page.locator("#coach-cancel")).to_be_visible()
    page.clock.fast_forward(240_000)
    expect(page.locator("#coach [role=alert]")).to_contain_text("timed out")
    held.pop().fulfill(json=mock.report("round"))
    expect(page.locator("#coach-run")).to_be_visible()
    run(page, mock, "round")
    assert len(mock.posts) == 2


def language_change(page, mock):
    source(page, mock)
    page.locator("#memo").fill("local-only-note")
    page.locator("#notepad [data-act=mark]").click()
    run(page, mock, "round")
    page.locator("#panel [data-act=close]").click()
    mock.lang = "en"
    page.locator('[data-act="language"]').click()
    expect(page.locator("html")).to_have_attribute("lang", "en")
    page.route("**/api/coach/status", lambda r: r.abort(), times=1)
    source(page, mock)
    expect(page.locator("#coach [role=alert]")).to_contain_text("retry")
    expect(page.locator("#memo")).to_have_value("local-only-note")
    expect(page.locator(".coach-summary")).to_have_count(0)
    page.locator("#coach-check").click()
    run(page, mock, "round")
    assert [r["lang"] for r in mock.posts] == ["zh", "en"]
    expect(page.locator(".coach-summary")).to_contain_text("1 map · 1 round")


def mobile(page, mock):
    def fits():
        for selector in ("#panel", "#coach", ".modal-top"):
            dims = page.locator(selector).evaluate("e => [e.scrollWidth, e.clientWidth]")
            assert dims[0] <= dims[1] + 1, f"Horizontal overflow in {selector}: {dims}"

    source(page, mock, touch=True)
    page.locator('[data-coach-scope="series"]').tap()
    run(page, mock, "series", touch=True)
    fits()
    page.locator('[data-coach-ref="2"]').tap()
    position(page, mock.rounds["abyss", 3], 0)
    fits()
    expect(page.locator("#coach-return")).to_be_in_viewport()
    page.locator("#coach-return").tap()
    position(page, mock.rounds["lotus", 1], 0)
    page.locator("#coach-toggle").tap()
    expect(page.locator(".event-panel")).to_be_visible()


def main():
    checks = [(scopes_and_return, "zh", False), (retry, "en", False), (invalid_evidence, "zh", False),
              (races, "zh", False), (event_handoff, "zh", False), (timeout_retry, "en", False),
              (stacked_replay, "en", False), (language_change, "zh", False),
              (mobile, "zh", True), (mobile, "en", True)]
    return run_checks(checks, Mock, __doc__)


def run_checks(checks, mock_type, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--port", type=int, default=8765)
    base = f"http://127.0.0.1:{parser.parse_args().port}"
    failed = 0
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge")
        with browser.new_context() as context:
            rounds = load_rounds(context, base)
        for test, lang, touch in checks:
            width, height = (360, 800) if touch else (1440, 960)
            with browser.new_context(viewport={"width": width, "height": height},
                                     is_mobile=touch, has_touch=touch, service_workers="block") as context:
                context.set_default_timeout(7000)
                mock = mock_type(context, base, rounds, lang)
                page = context.new_page()
                try:
                    page.goto(f"{base}/?page=replay&map=lotus&team={TEAM}&series={SERIES}&lang={lang}")
                    page.locator(".chips [data-act=round]").first.wait_for()
                    assert not mock.checks and not mock.posts
                    test(page, mock)
                    assert not mock.errors, mock.errors
                    print("PASS mocked coach", test.__name__, lang, flush=True)
                except Exception:
                    failed += 1
                    print("FAIL", test.__name__, lang, mock.errors, flush=True)
                    traceback.print_exc()
        browser.close()
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
