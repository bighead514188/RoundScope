"""Validate ability geometry and replay interactions in a disposable Edge context."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def board(page, root):
    page.goto(root + "/board.html?map=bind", wait_until="networkidle")
    maps = json.loads((Path(__file__).resolve().parents[1] / "scout/maps.json").read_text("utf-8"))
    scales = page.evaluate("async () => (await import('/callouts.js')).mapUnitsPerMeter")
    assert scales.keys() == maps.keys()
    for name, factor in scales.items():
        a, b = maps[name]["transform"][:2]
        assert abs(abs(a) * 100_000 - factor) < 1e-6 and abs(a) == abs(b)
    page.locator("[data-do=ability][data-value=E]").click()
    assert "半径" in page.locator(".ability-info").inner_text()
    page.mouse.click(808, 394)
    page.wait_for_selector("#inspector [data-prop=size]")

    def pixels(x, y):
        # Count bright mint ink in the neighborhood. No PNG encoding or image-dependent
        # equality checks while browser fonts/ability icons finish loading.
        return page.locator("#pitch").evaluate("""async (el,[x,y]) => {
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))
          const rect=el.getBoundingClientRect()
          const {data}=el.getContext("2d").getImageData(x-rect.left-25,y-rect.top-25,50,50)
          let count=0
          for(let i=0;i<data.length;i+=4)if(data[i]<165&&data[i+1]>195&&data[i+2]>165)count++
          return count
        }""", [x, y])

    enabled = pixels(808, 394)
    page.locator("[data-do=ranges]").click()
    assert page.locator(".ability-info").count() == 0 and enabled > pixels(808, 394)
    page.locator("[data-do=ranges]").click()
    assert pixels(808, 394) > 10
    # Drag an ability from the shelf, rotate the placed shape, and reload the saved plan.
    spell = page.locator("[data-do=ability][data-value=Q]").bounding_box()
    page.mouse.move(spell["x"] + 8, spell["y"] + 8)
    page.mouse.down()
    page.mouse.move(966, 503, steps=6)
    page.mouse.up()
    angle = page.locator("[data-prop=angle]")
    before = pixels(966, 452)
    angle.fill("90")
    assert before > pixels(966, 452)
    page.reload(wait_until="networkidle")
    assert page.evaluate("""async () => {
      const {loadPlan}=await import('/board-store.js')
      const items=loadPlan(new URL(location.href).searchParams.get('id')).steps[0].items
      return items.length===2 && items[1].angle===90
    }""")
    page.set_viewport_size({"width": 320, "height": 760})
    assert page.evaluate("""document.querySelector('#views').getBoundingClientRect().right <=
      document.querySelector('#history').getBoundingClientRect().left""")
    page.set_viewport_size({"width": 844, "height": 390})
    page.goto(root + "/board.html?map=fracture&lang=en", wait_until="networkidle")
    page.locator("[data-do=agent][data-value=neon]").click()
    page.locator("[data-do=ability][data-value=C]").click()
    page.mouse.click(546, 199)
    page.wait_for_selector("#inspector .ability-info")
    assert page.locator("#tools button").evaluate_all("""items => items.slice(0, 2).every(el => {
      const b = el.getBoundingClientRect()
      return el.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2))
    })""")
    page.set_viewport_size({"width": 1360, "height": 920})


def replay(page, root):
    # Only replace event/agent fields in this test context. Server data stays read-only.
    def fixture(route):
        response = route.fetch()
        data = response.json()
        caster, healer = data["players"][:2]
        caster["agent"], healer["agent"] = "omen", "skye"
        data["events"] = [
            dict(event_id=f"demo{i}", seq=i, event_index=0, phase="live", elapsed_ms=t,
                 kind="player-used-ability", actor_id=p["player_id"], target_id=ability, xy=xy)
            for i, (t, p, ability, xy) in enumerate([
                (200, caster, "dark-cover", [.5, .5]), (200, caster, "paranoia", None),
                (3500, healer, "regrowth", [.4, .4]), (4100, caster, "unknown", None)
            ])
        ]
        route.fulfill(response=response, json=data)

    page.route("**/api/replay?*", fixture)
    page.goto(root + "/?page=replay&lang=en")
    page.locator(".chips button").first.click()
    log, panel = page.locator(".logline"), page.locator("#range-info")
    layer = page.locator("#replay-map canvas")

    def painted():
        return layer.evaluate("""c => new Uint32Array(c.getContext('2d')
          .getImageData(0,0,c.width,c.height).data.buffer).some(x=>x!==0)""")

    log.nth(0).click()
    assert "Radius" in panel.inner_text() and page.locator(".cast-marker").count() == 1
    assert not painted()  # A remote smoke must not be drawn over its caster.
    layer.click(position={"x": 100, "y": 100})
    assert painted()
    page.locator("#range-clear").click()
    assert not painted()
    page.locator("#replay-map [data-v=add]").click()
    box = layer.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 45, y + 20, steps=20)
    page.mouse.up()
    assert layer.bounding_box()["x"] > box["x"] + 40
    assert not painted() and page.locator("#range-clear").is_hidden()
    page.mouse.click(x, y)
    assert painted() and page.locator("#range-clear").is_visible()
    page.locator("#replay-map [data-v=reset]").click()
    log.nth(1).click()
    assert "unavailable" in panel.inner_text() and not page.locator(".cast-marker").count()
    layer.click(position={"x": 130, "y": 180})
    assert painted()
    page.locator("#range-angle").fill("90")
    page.locator("#show-estimates").uncheck()
    assert painted() and page.locator("#range-angle").input_value() == "90"
    page.locator("#show-ranges").uncheck()
    assert panel.is_hidden() and not painted() and not page.locator(".range-label:visible").count()
    page.locator("#show-ranges").check()
    assert not painted() and "Paranoia" in panel.inner_text()
    log.nth(2).click()
    assert painted() and "Regrowth" in panel.inner_text()
    log.nth(3).click()
    assert not painted() and not panel.locator("canvas").count()
    page.locator("#seek").fill("0")
    page.locator("[data-act=play]").click()
    panel.filter(has_text="Paranoia").wait_for()
    page.locator("[data-act=play]").click()
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator("#panel").evaluate("el=>el.scrollWidth<=el.clientWidth")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    root = f"http://127.0.0.1:{parser.parse_args().port}"
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        with browser.new_context(viewport={"width": 1360, "height": 920}) as context:
            errors = []
            page = context.new_page()
            page.set_default_timeout(8000)
            page.on("pageerror", lambda e: errors.append(str(e)))
            board(page, root)
            replay(page, root)
            assert not errors, errors
        browser.close()
    print("PASS map scales, ability previews, drag, rotation, mobile, playback and missing cast positions")
