"""Headless acceptance of the coach board. Uses isolated, disposable browser storage."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright


def check(port, out=None):
    root = f"http://127.0.0.1:{port}"
    issues = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="zh-CN")
        page.set_default_timeout(4500)
        page.on("pageerror", lambda exc: issues.append(str(exc)))
        page.on("response", lambda r: issues.append(r.url) if r.status >= 400 else None)
        page.on("request", lambda r: issues.append(r.url) if urlparse(r.url).scheme == "https" else None)

        def click(action, value=None):
            target = f'[data-do="{action}"]'
            if value is not None:
                target += f'[data-value="{value}"]'
            page.locator(target+":visible").last.click()

        def plan():
            return page.evaluate("""()=>{
              const id=new URL(location.href).searchParams.get('id')
              return JSON.parse(localStorage.getItem('roundscope:board:1:'+id).split('\\n')[1])
            }""")

        def shot(name):
            if out:
                out.mkdir(exist_ok=True, parents=True)
                page.wait_for_timeout(150)
                page.screenshot(path=out / (name+".png"))

        def drag(a, b):
            page.mouse.move(*a)
            page.mouse.down()
            page.mouse.move(*b, steps=9)
            page.mouse.up()

        page.goto(root+"/?page=map")
        page.locator(".open-board").click()
        page.wait_for_selector("#kit .roster button")
        assert page.locator(".roster button").count() == 30
        assert page.locator(".spells button").count() == 4
        assert page.locator(".palette button").count() == 8
        assert plan()["map"] == "lotus"
        page.fill("#name", "莲华古城 · A 区协同")
        click("agent", "jett")
        page.mouse.click(1048, 524)
        assert plan()["steps"][0]["items"][0]["agent"] == "jett"
        drag((1048, 524), (1027, 489))
        assert 730 < plan()["steps"][0]["items"][0]["x"] < 760
        avatar = page.locator('[data-do="agent"][data-value="omen"]').bounding_box()
        drag((avatar["x"]+10, avatar["y"]+10), (940, 608))
        assert len(plan()["steps"][0]["items"]) == 2
        click("ability", "E")
        page.mouse.click(1048, 352)
        assert plan()["steps"][0]["items"][-1]["slot"] == "E"
        click("team", 1)
        click("agent", "killjoy")
        page.mouse.click(1012, 262)
        assert plan()["steps"][0]["items"][-1]["color"] == "#ff697d"
        click("team", 0)
        click("utility", "smoke")
        page.mouse.click(986, 392)
        click("utility", "spike")
        page.mouse.click(1127, 322)
        click("tool", "arrow")
        drag((1042, 471), (1099, 392))
        click("tool", "dash")
        drag((957, 591), (1009, 519))
        click("tool", "text")
        page.mouse.click(933, 461)
        page.fill('#sheet input', '封烟后进点')
        page.click('#sheet [type=submit]')
        assert len(plan()["steps"][0]["items"]) == 9
        click("add")
        click("stepInfo")
        page.fill('#sheet input', '协同进点')
        page.fill('#sheet textarea', '先封回防路线，再由捷风进点，后排跟进补枪。')
        page.click('#sheet [type=submit]')
        click("tool", "number")
        page.mouse.click(1120, 426)
        click("tool", "select")
        click("barriers")
        shot("board")
        click("names")
        click("flip")
        click("in")
        click("fit")
        click("flip")
        click("names")
        assert [len(s["items"]) for s in plan()["steps"]] == [9, 10]
        click("show")
        page.keyboard.press("ArrowLeft")
        assert "1 / 2" in page.locator("#sequence").inner_text()
        page.keyboard.press("ArrowRight")
        assert "协同进点" in page.locator("#sequence").inner_text()
        page.keyboard.press("Escape")
        click("clear")
        page.click('#sheet [type=submit]')
        assert len(plan()["steps"][1]["items"]) == 0
        click("undo")
        original = plan()
        assert len(original["steps"][1]["items"]) == 10
        click("redo")
        click("undo")
        page.reload(wait_until="networkidle")
        assert plan() == original
        for which in ("png", "json"):
            click("export")
            with page.expect_download() as downloaded:
                click(which)
            raw = downloaded.value.path().read_bytes()
            if which == "png":
                assert raw.startswith(b"\x89PNG") and len(raw) > 50000
            else:
                assert json.loads(raw) == original
        click("library")
        page.set_input_files("#upload", {"name":"plan.json","mimeType":"application/json","buffer":raw})
        page.wait_for_selector("#sheet", state="hidden")
        assert plan()["steps"] == original["steps"] and plan()["id"] != original["id"]
        click("step", 1)
        for name in ("line", "circle", "rect", "pen"):
            click("tool", name)
            drag((810, 275), (862, 329))
        assert len(plan()["steps"][1]["items"]) == 14
        click("tool", "erase")
        page.mouse.click(810, 275)
        assert len(plan()["steps"][1]["items"]) == 13
        click("map")
        choices = page.locator("[data-do=switch]").evaluate_all("xs => xs.map(x=>x.dataset.value)")
        assert len(choices) == 13
        for m in choices:
            if not page.locator("dialog").is_visible():
                click("map")
            click("switch", m)
            assert plan()["map"] == m
            page.evaluate("""async m=>Promise.all(['','-start'].map(async s=>{
              const a=new Image();a.src='/art/tactical/'+m+s+'.svg';await a.decode()
            }))""", m)
        click("library")
        click("open", original["id"])
        assert plan() == original
        click("language")
        page.wait_for_selector('html[lang=en] #kit')
        assert plan() == original
        for w in (1440, 1024, 780, 390, 320):
            page.set_viewport_size({"width": w,"height": 844})
            assert page.evaluate("['bar','sequence'].every(k=>{let n=document.getElementById(k);return n.scrollWidth<=n.clientWidth})"), w
        click("kit")
        click("agent","sage")
        page.mouse.click(160,400)
        assert plan()["steps"][0]["items"][-1]["agent"] == "sage"
        click("back")
        page.wait_for_selector('#main-map')
        page.click('nav [data-v="replay"]')
        page.locator(".chips button").first.click()
        page.wait_for_selector('#seek')
        page.wait_for_selector('[data-act=fromReplay]:enabled')
        positions = page.locator("#replay-map .piece").evaluate_all("""xs=>xs.map(el=>
          [Math.round(parseFloat(el.style.left)*10),Math.round(parseFloat(el.style.top)*10)])""")
        page.click('[data-act=fromReplay]')
        page.wait_for_selector('#kit .roster button',state="attached")
        imported = plan()["steps"][0]
        assert "GRID" in imported["note"] and len(imported["items"]) == len(positions)
        assert all("angle" not in o for o in imported["items"])
        for o, (x,y) in zip(imported["items"],positions):
            assert abs(o["x"]-x)<.51 and abs(o["y"]-y)<.51
        assert {o["color"] for o in imported["items"]} == {"#55efc4","#ff697d"}
        assert not issues, issues[:5]
        browser.close()
    print("PASS 13 maps, roster and abilities, gestures, steps, persistence, PNG/JSON, presentation and mobile")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    check(args.port, args.out)
