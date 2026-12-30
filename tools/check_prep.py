"""Exercise match preparation on a temporary loopback server with a read-only snapshot."""
import argparse
import shutil
import sys
from contextlib import closing, contextmanager
from pathlib import Path
from socketserver import ThreadingMixIn
from threading import Thread
from urllib.parse import parse_qsl, urlencode, urlsplit
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scout.server import create_app
from scout.service import Scout


class LocalServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_request(self, *args):
        pass


@contextmanager
def local_app(db):
    with closing(Scout(db)) as scout, make_server(
        "127.0.0.1", 0, create_app(scout), LocalServer, QuietHandler
    ) as server:
        worker = Thread(target=server.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            worker.join()


def query(url):
    return dict(parse_qsl(urlsplit(url).query))


def fits(page):
    page.evaluate("document.fonts.ready")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def report(page, team, arena, side, patch):
    result = page.request.get("/api/report", max_redirects=0, params={
        "team": team, "map": arena, "side": side, "patch": patch, "mode": "profiles"})
    assert result.ok, result.status
    return result.json()["rounds"]


def load(page, action, scope):
    """Cross-check both samples against independent team reports, including the side reversal."""
    with page.expect_response("**/api/prep?*") as response:
        action()
    reply = response.value
    assert reply.ok and reply.request.method == "GET", reply.url
    data = reply.json()
    cards = page.locator("article.prep-card")
    assert data["cards"], scope
    expect(cards).to_have_count(len(data["cards"]))
    for key, value in scope.items():
        expect(page.locator(f"select[data-choice={key}]")).to_have_value(value)
        assert query(reply.url).get(key, "") == query(page.url).get(key, "") == value, key
    side = {"attacker": "defender", "defender": "attacker"}[scope["side"]]
    assert data["side"] == side
    rows = report(page, scope["opponent"], scope["map"], side, scope["patch"])
    ours = report(page, scope["team"], scope["map"], scope["side"], scope["patch"])
    assert data["n"] == len(rows) == len(data["rounds"]) > 0
    assert data["own_n"] == len(ours)
    assert data["games"] == len({(r["series_id"], r["session_no"], r["game_id"]) for r in rows})
    assert data["series"] == len({r["series_id"] for r in rows})
    assert {r["rid"] for r in rows} == {r["rid"] for r in data["rounds"]}
    for i, n in enumerate((len(ours), len(rows))):
        expect(page.locator(".prep-team small").nth(i)).to_contain_text(str(n))
    fits(page)
    return data


def evidence(page, data, language):
    cards = page.locator("article.prep-card")
    for i, card in enumerate(data["cards"]):
        view = cards.nth(i)
        expect(view).to_contain_text(card["title"][language])
        expect(view).to_contain_text(card["action"][language])
        assert view.locator("[data-prep=exceptions]").is_enabled() == bool(card["counter_rids"])
        assert view.locator("[data-prep=map]").is_enabled() == bool(card["map_params"])
    page.emulate_media(media="print")
    expect(cards.first.locator(".prep-print-links")).to_be_visible()
    expect(cards.first.locator(".prep-card-actions")).to_be_hidden()
    page.emulate_media(media="screen")
    for action, key in (("hits", "rids"), ("exceptions", "counter_rids")):
        i, card = next((i, c) for i, c in enumerate(data["cards"]) if c[key])
        page.locator(f'[data-prep={action}][data-index="{i}"]').click()
        dialog = page.locator("dialog[open]")
        expect(dialog).to_be_visible()
        actual = dialog.locator("a[data-rid]").evaluate_all("rows => rows.map(r => r.dataset.rid)")
        assert sorted(actual) == sorted(card[key]), (action, actual, card[key])
        assert dialog.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        if action == "hits":
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
        else:
            with page.expect_response("**/api/replay?*") as replay:
                dialog.locator("a[data-rid]").first.click()
            assert replay.value.json()["round"]["rid"] == actual[0]
            page.locator("#seek").wait_for()
            page.go_back()
            cards.first.wait_for()


def sample(catalog):
    """Find a pair with two shared maps, preferring the most played maps."""
    for team in catalog["teams"]:
        opponents = {g["opponent"] for m in team["maps"] for g in m["games"]}
        for other in catalog["teams"]:
            if other["id"] not in opponents:
                continue
            maps = [m for m in other["maps"] if any(g["opponent"] == team["id"] for g in m["games"])]
            if maps and len(other["maps"]) >= 2:
                second = next(m for m in other["maps"] if m != maps[0])
                scope = dict(team=team["id"], opponent=other["id"], map=maps[0]["id"], side="attacker", patch="")
                return scope, second["id"], second["games"][0]["patch"]
    raise AssertionError("This check needs opponents with a head-to-head game and a second map")


def exercise(page, english):
    lang = {"lang": "en"} if english else {}
    scope, arena, patch = sample(page.request.get("/api/catalog").json())
    main = dict(team=scope["team"], against=scope["opponent"], map=scope["map"], side=scope["side"])
    page.goto("/?" + urlencode(main | lang))
    page.locator("#workspace:not([aria-busy]) .kpi").first.wait_for()
    entry = page.locator("a[href*='prep.html']").first
    expect(entry).to_be_visible()
    fits(page)
    data = load(page, entry.click, scope)
    expect(page.locator("html")).to_have_attribute("lang", "en" if english else "zh-CN")
    evidence(page, data, "en" if english else "zh")
    swap = page.locator("#swap")
    swapped = dict(scope, team=scope["opponent"], opponent=scope["team"])
    if swap.is_visible():
        load(page, swap.click, swapped | {"side": "defender"})
    else:
        load(page, lambda: page.select_option("[data-choice=team]", scope["opponent"]), swapped)
    load(page, page.go_back, scope)
    for key, value in (("side", "defender"), ("map", arena), ("patch", patch)):
        scope[key] = value
        load(page, lambda: page.select_option(f"select[data-choice={key}]", value), scope)
    data = load(page, page.reload, scope)
    i, card = next((i, c) for i, c in enumerate(data["cards"]) if c["map_params"])
    with page.expect_response("**/api/report?*") as result:
        page.locator(f'[data-prep=map][data-index="{i}"]').click()
    page.locator("#workspace:not([aria-busy]) #main-map canvas").wait_for()
    assert query(page.url)["page"] == "map"
    expected = dict(team=scope["opponent"], side=data["side"], map=scope["map"], patch=scope["patch"])
    assert expected.items() <= result.value.json()["scope"].items()
    assert card["map_params"].items() <= query(result.value.url).items()
    assert query(page.url).get("lang") == lang.get("lang")
    fits(page)


def run(test):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=ROOT / "build/prep-synthetic.duckdb")
    parser.add_argument("--browser", help="Path to a Chromium-compatible browser")
    args = parser.parse_args()
    path = args.browser or shutil.which("chromium") or shutil.which("google-chrome")
    launch = {"executable_path": path} if path else {}
    if not path and sys.platform == "win32":
        launch = {"channel": "msedge"}
    with local_app(args.db) as root, sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, **launch)
        for width, locale in ((1440, "zh-CN"), (390, "en-US")):
            with browser.new_context(base_url=root, locale=locale,
                                     viewport={"width": width, "height": 844}) as context:
                context.set_default_timeout(8000)
                errors = []
                page = context.new_page()
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                page.on("response", lambda r: errors.append(f"{r.status} {r.url}") if r.status >= 400 else None)
                page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
                test(page, locale == "en-US")
                assert not errors, errors
                print(f"PASS {width}px {locale}")
        browser.close()


if __name__ == "__main__":
    run(exercise)
