"""Headless Edge acceptance for the full circuit. Uses a fresh, disposable browser context."""
import argparse
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def check(port, out):
    url = f"http://127.0.0.1:{port}"
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 960}, locale="zh-CN")
        page.set_default_timeout(8000)
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.on("response", lambda r: problems.append(f"{r.status} {r.url}") if r.status >= 400 else None)
        page.on("request", lambda r: problems.append(r.url) if urlparse(r.url).scheme == "https" else None)

        def ready():
            page.wait_for_selector("#workspace:not([aria-busy]) > *")
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url
            for selector in (".top-inner", "nav"):
                assert page.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth+1"), selector

        def tab(key):
            page.click(f'nav button[data-v="{key}"]')
            ready()
            assert page.locator(f'nav [data-v="{key}"].current').count() == 1

        def action(key, value=None):
            sel = f'[data-act="{key}"]'
            if value is not None:
                sel += f'[data-v="{value}"]'
            page.locator(sel).first.click()
            ready()

        def choose(key, value):
            page.select_option(f'[data-choice="{key}"]', value)
            ready()

        def shot(stem):
            if out:
                out.mkdir(exist_ok=True, parents=True)
                page.wait_for_timeout(230)
                page.screenshot(path=out / f"{stem}.png")

        page.goto(url + "/", wait_until="networkidle")
        ready()
        assert page.locator(".kpi").count() == 4
        shot("RoundScope")
        action("export")
        assert "20/29" in page.locator("#panel .brief").inner_text()
        page.emulate_media(media="print")
        assert page.locator("#print").is_visible() and not page.locator("#panel").is_visible()
        if out:
            margins = {s: "14mm" for s in ("left", "right", "top", "bottom")}
            page.pdf(path=out / "RoundScope-brief.pdf", margin=margins, print_background=True, format="A4")
        page.emulate_media(media="screen")
        action("close")
        tab("chart")
        assert page.locator(".preference").count() == 4
        shot("RoundScope-insights")
        page.locator(".preference [data-act=evidence]").first.click()
        assert page.locator(".roundrow").count() == 20
        action("subset", "1")
        assert page.locator(".roundrow").count() == 9
        action("subset", "2")
        assert page.locator(".roundrow").count() == 36
        page.locator(".roundrow").first.click()
        page.wait_for_selector("#seek")
        action("back")
        assert page.locator(".roundrow").count() == 36
        action("close")
        action("locate", "0")
        assert "fast-lane" in page.url and "10.06" in page.url
        assert "16 / 20" in page.locator("#spatial-details").inner_text()
        shot("RoundScope-open")
        action("display", "dot")
        action("zoom", "add")
        action("zoom", "reset")
        path = "/api/report?team=79&map=lotus&side=attacker&hero=neon&ability=fast-lane&window=early&patch=10.06"
        event = page.request.get(url + path).json()["spatial"]["events"][0]
        canvas = page.locator("#main-map canvas")
        canvas.scroll_into_view_if_needed()
        rect = canvas.bounding_box()
        page.mouse.click(rect["x"]+event["xy"][0]*rect["width"], rect["y"]+event["xy"][1]*rect["height"])
        page.locator(".roundrow").first.click()
        page.wait_for_selector("#seek")
        assert page.locator(".cast-marker").count() == 1
        assert page.locator("#replay-map .plot").bounding_box()["width"] > 220
        assert page.locator(".fighter").count() == 10
        shot("RoundScope-replay")
        action("step", "1")
        action("play")
        page.wait_for_timeout(450)
        action("play")
        assert int(page.locator("#seek").input_value()) >= 1000
        choose("etype", "casts")
        assert page.locator(".logline").count() > 0
        page.fill("#memo", "Test <b>22</b>")
        action("mark")
        action("close")
        tab("replay")
        choose("result", "saved")
        assert page.locator(".memo").inner_text() == "Test <b>22</b>"
        page.fill("#search", "22")
        action("export")
        with page.expect_download() as dl:
            action("save")
        assert "Test <b>22</b>" in dl.value.path().read_text(encoding="utf-8-sig")
        action("close")
        page.locator(".roundrow").first.click()
        action("unmark")
        action("close")
        action("reset")
        tab("users")
        action("sort", "kills")
        action("player")
        assert page.locator(".playerinfo").is_visible()
        action("profile")
        assert page.locator(".player-card").is_visible()
        shot("RoundScope-profile")
        players = page.request.get(url + "/api/report?team=79&map=lotus").json()["players"]
        assert len(players) == page.locator(".profile-picks button").count()
        for player in players:
            action("pickPlayer", player["id"])
            scores = [str(metric["score"]) for metric in player["profile"]["metrics"]]
            assert page.locator(".card-stat").all_text_contents() == scores
            assert page.locator(".axis-toggle strong").all_text_contents() == scores
            assert page.locator(".overall").text_content() == str(player["profile"]["overall"])
            action("profileView", "radar")
            assert page.locator(".axis-score").all_text_contents() == scores
            action("profileView", "card")
        action("profileView", "radar")
        page.reload(wait_until="networkidle")
        ready()
        assert page.locator(".profile-chart b").inner_text() == player["name"]
        shot("RoundScope-radar")
        action("profileAxis", "trade")
        page.locator(".profile-detail").first.click()
        trades = player["profile"]["metrics"][-1]
        assert page.locator(".roundrow").count() == len(trades["hit_rids"])
        action("subset", "1")
        assert page.locator(".roundrow").count() == trades["n"]
        page.locator(".roundrow").first.click()
        page.wait_for_selector("#seek")
        action("close")
        action("side", "attacker")
        assert page.locator(".profile-chart b").inner_text() == player["name"]
        filtered = page.request.get(url + "/api/report?team=79&map=lotus&side=attacker").json()
        attack = next(p for p in filtered["players"] if p["id"] == player["id"])
        assert attack["n"] < player["n"]
        action("profileAxis", "kpr")
        assert page.locator(".profile-detail small").first.inner_text().endswith(f"/ {attack['n']}")
        action("reset")
        tab("brain")
        assert page.locator(".analysis-card").count() > 4
        tab("map")
        choose("window", "prep")
        assert page.locator("#spatial-details .insight").count() > 0
        action("layer", "op")
        choose("at", "10")
        action("filters")
        choose("draft-weapon", "operator")
        action("apply")
        assert "4 个回合" in page.locator(".teampick").inner_text()
        action("filters")
        choose("draft-buy", "pistol")
        action("apply")
        assert page.locator(".zero").is_visible()
        action("reset")
        choose("team", "3429")
        assert "Cloud9 GC" in page.locator(".teampick").inner_text()
        action("data")
        assert "6,826" in page.locator("#panel").inner_text()
        action("close")
        # Deep links to late substitutes must reveal the selected player in either list layout.
        page.goto(url + "/?team=99&page=profiles", wait_until="networkidle")
        last = page.locator(".profile-picks button").last
        last_id = last.get_attribute("data-v")
        last.click()
        for width, face in ((1461, "radar"), (710, "card"), (390, "radar")):
            page.set_viewport_size({"width": width, "height": 844})
            action("profileView", face)
            page.reload(wait_until="networkidle")
            ready()
            active = page.locator(".profile-picks .active")
            assert active.get_attribute("data-v") == last_id
            assert active.evaluate("""el => {
                const a=el.getBoundingClientRect(), b=el.parentElement.getBoundingClientRect()
                return a.left>=b.left && a.right<=b.right && a.top>=b.top && a.bottom<=b.bottom
            }""")
        for width in (1280, 1024, 768, 390):
            page.set_viewport_size({"width": width, "height": 844})
            page.goto(url, wait_until="networkidle")
            for target in ("overview", "map", "profiles", "users", "brain", "chart", "replay"):
                tab(target)
                if target == "chart" and width == 390:
                    shot("RoundScope-phone")
        page.locator(".chips button").first.click()
        page.wait_for_selector("#seek")
        assert page.locator("#panel").evaluate("el=>el.scrollWidth<=el.clientWidth")
        assert page.locator("#replay-map .plot").bounding_box()["width"] > 220
        action("close")
        page.locator("[data-act=language]").click()
        page.wait_for_selector("html[lang=en] .games")

        def check_english():
            found = page.evaluate(r"""() => Array.from(new Set(
              [...document.querySelectorAll('body *:not(.locale):not(.memo)')].flatMap(el=>[
                el.title||'',el.placeholder||'',el.getAttribute('aria-label')||'',
                ...[...el.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim())
              ]).filter(x=>typeof x==='string' && /[\u3400-\u9fff]/.test(x))))""")
            assert not found, (page.url, found[:3])

        for width in (390, 1024, 1440):
            page.set_viewport_size({"width": width, "height": 930})
            for target in ("overview", "map", "profiles", "users", "brain", "chart", "replay"):
                tab(target)
                check_english()
                if target == "profiles":
                    for face in ("card", "radar"):
                        action("profileView", face)
                        check_english()
                if width == 1440 and target == "overview":
                    shot("RoundScope-English")
        page.locator(".chips button").first.click()
        page.wait_for_selector("#seek")
        check_english()
        action("close")
        for dialog_name in ("filters", "help", "data", "export"):
            action(dialog_name)
            check_english()
            if dialog_name == "export" and out:
                page.emulate_media(media="print")
                page.pdf(path=out / "RoundScope-brief-EN.pdf", margin=margins, print_background=True, format="A4")
                page.emulate_media(media="screen")
            action("close")
        browser.close()
        if problems:
            raise AssertionError(problems[:10])
        print("PASS bilingual navigation, evidence, spatial drill-down, replay, notes, export, filters and 4 viewports")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    check(args.port, args.out)
