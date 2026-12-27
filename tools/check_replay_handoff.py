"""Verify the known Lotus gap and the optional two-second fixture in clean Edge contexts."""

import argparse
import re

from playwright.sync_api import sync_playwright


def replay(page, root, language):
    page.goto(root + "/?page=replay&team=79&map=lotus&side=defender&series=2843069&lang=" + language)
    round_button = page.locator('.chips [data-v$=".23.79"]')
    mode = "win" if round_button.get_attribute("class") == "won" else "loss"
    page.locator('[data-choice="result"]').select_option(mode)
    page.locator("#search").fill("R23")
    with page.expect_response("**/api/replay?*") as response:
        round_button.click()
    data = response.value.json()
    assert data["round"]["series_id"] == "2843069" and data["round"]["round_no"] == 23
    frames = {frame["t"]: frame["players"] for frame in data["frames"]}
    seek = page.locator("#seek")
    seek.wait_for()
    toggle = page.locator("#show-estimates")
    board = page.locator('[data-act="fromReplay"]')
    pieces = page.locator("#replay-map .piece")
    estimates = page.locator("#replay-map .piece.estimated")

    def jump(t):
        seek.evaluate("(el, t) => { el.value = t; el.dispatchEvent(new Event('input')) }", t)

    assert toggle.is_checked()
    for t in range(10000, 15000, 1000):
        jump(t)
        rows = frames[t]
        assert len(rows) == 10 and all(row["alive"] and row["xy"] is None for row in rows)
        assert sum("estimate_xy" in row for row in rows) == pieces.count() == estimates.count() == 8
        for row in rows:
            if "estimate_xy" in row:
                assert row["estimate_from_ms"] < t < row["estimate_to_ms"]
        assert all("≈" in text for text in estimates.all_inner_texts())
    toggle.uncheck()
    assert not pieces.count() and board.is_disabled()
    jump(15000)
    assert pieces.count() == 10 and not estimates.count() and board.is_enabled()
    jump(9000)
    assert pieces.count() == 9
    toggle.check()
    assert pieces.count() == 10 and estimates.count() == 1
    if language == "en":
        page.locator(".evidence-details").evaluate("el => el.open = true")
        assert not re.search(r"[\u3400-\u9fff]", page.locator(".replaydialog").inner_text())
    board.click()
    page.wait_for_selector("#steps .lit")
    step = page.evaluate("""async () => {
      const {loadPlan} = await import('/board-store.js')
      return loadPlan(new URL(location.href).searchParams.get('id')).steps[0]
    }""")
    assert len(step["items"]) == 10 and sum(bool(i.get("estimated")) for i in step["items"]) == 1
    assert all(v in step["note"] for v in ("2843069", "R23", "9000 ms", "≈"))
    assert page.evaluate("""async step => {
      const {move} = await import('/board-draw.js')
      const item = step.items.find(i => i.estimated)
      return !move(item, 20, 0).estimated && move(item, 0, 0).estimated && item.estimated
    }""", step)
    assert "R23" not in page.url
    page.locator('[data-do="back"][aria-label]').click()
    page.locator("#search").wait_for()
    assert page.locator("#search").input_value() == "R23" and "R23" not in page.url
    assert page.locator('[data-choice="result"]').input_value() == mode
    print("PASS replay estimates, original positions and board handoff", language)


def unavailable_tick(page, root):
    page.goto(root + "/?page=map&team=79&map=lotus&side=defender&layer=op&at=5")
    times = page.locator('[data-choice="at"]')
    times.wait_for()
    assert "未采样" in page.locator("#mapfoot").inner_text()
    assert "未采样" in times.locator("option:checked").inner_text()
    times.select_option("10")
    page.locator("#workspace:not([aria-busy]) #mapfoot b").wait_for()
    assert page.locator("#mapfoot b").inner_text() == "2"
    assert times.locator("option").evaluate_all("xs => xs.map(x => x.value)") == ["0", "10", "20", "30", "40"]
    print("PASS unavailable OP tick, selection and recovery")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--step-port", type=int, help="Server using the two-second 2775970/2775973 fixture")
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for language in ("zh", "en"):
            with browser.new_context(viewport={"width": 1440, "height": 960}) as context:
                context.set_default_timeout(8000)
                replay(context.new_page(), f"http://127.0.0.1:{args.port}", language)
        if args.step_port:
            with browser.new_context() as context:
                context.set_default_timeout(8000)
                unavailable_tick(context.new_page(), f"http://127.0.0.1:{args.step_port}")
        browser.close()
