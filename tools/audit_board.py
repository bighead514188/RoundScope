"""Run isolated board edge cases. Each FAIL identifies an unresolved regression."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright


def click(page, action, value=None):
    selector = f'[data-do="{action}"]'
    if value is not None:
        selector += f'[data-value="{value}"]'
    page.locator(selector + ":visible").last.click()


def saved(page):
    return page.evaluate(r"""() => {
      const id = new URL(location.href).searchParams.get('id')
      const raw = localStorage.getItem('roundscope:board:1:' + id)
      return raw && JSON.parse(raw.split('\n')[1])
    }""")


def upload(page, payload):
    page.set_input_files("#upload", {
        "name": "audit.json", "mimeType": "application/json",
        "buffer": json.dumps(payload, separators=(",", ":")).encode(),
    })


def stale_presenter(page):
    click(page, "add")
    other = page.context.new_page()
    other.goto(page.url)
    other.wait_for_selector("#steps .lit")
    click(page, "agent", "jett")
    page.mouse.click(870, 400)
    before = saved(page)
    assert before["steps"][1]["items"], "Setup failed to place the agent"
    click(other, "show")
    other.keyboard.press("ArrowLeft")
    assert saved(page) == before, "Changing slides in a stale tab overwrote another tab's edit"


def deleted_plan(page):
    click(page, "add")
    original = saved(page)
    other = page.context.new_page()
    other.goto(page.url)
    other.wait_for_selector("#steps .lit")
    click(page, "new")
    click(page, "create", "ascent")
    click(page, "library")
    click(page, "remove", original["id"])
    page.locator("#sheet [type=submit]").click()
    assert saved(other) is None, "Setup failed to delete the plan"
    click(other, "show")
    other.keyboard.press("ArrowLeft")
    assert saved(other) is None, "An old tab restored the deleted plan by changing slides"


def missing_link(page):
    count = page.evaluate("localStorage.length")
    page.goto(page.url.split("?")[0] + "?map=lotus&lang=en&id=absent-plan")
    page.wait_for_load_state("networkidle")
    notice = page.locator("#toast:visible, dialog[open], [role=alert]:visible")
    assert page.evaluate("localStorage.length") == count or notice.count(), (
        "Opening a missing plan silently saved a new blank strategy"
    )


def sketch_copy(page):
    doc = saved(page)
    doc["title"] = "Dense sketch"
    doc["steps"][0]["items"] = [
        {"kind": "pen", "x": 200, "y": y, "color": "#55efc4", "width": 4,
         "points": [[200 + i % 600, y + i % 5] for i in range(6400)]}
        for y in range(100, 500, 50)
    ]
    upload(page, doc)
    page.wait_for_function("document.querySelector('#name').value === 'Dense sketch'")
    click(page, "add")
    if page.locator("#steps button").count() == 1:
        assert saved(page)["steps"] == doc["steps"], "Rejected copy altered the original"
        return
    click(page, "export")
    with page.expect_download() as downloaded:
        click(page, "json")
    backup = downloaded.value.path().read_text(encoding="utf8")
    assert len(json.loads(backup)["steps"]) == 2, "Export omitted a visible step"
    error = page.evaluate("""async text => {
      const store = await import('/board-store.js')
      try { store.importPlan(text); return '' } catch(e) { return e.message }
    }""", backup)
    assert not error, f"Exported backup cannot be re-imported ({len(backup.encode())} bytes, {error})"
    assert len(saved(page)["steps"]) == 2, "New step was not persisted"


def unique_numbers(page):
    click(page, "tool", "number")
    for x in (760, 830, 900):
        page.mouse.click(x, 425)
    click(page, "tool", "erase")
    page.mouse.click(830, 425)
    click(page, "tool", "number")
    page.mouse.click(975, 425)
    numbers = [o["text"] for o in saved(page)["steps"][0]["items"]]
    assert len(set(numbers)) == len(numbers) == 3, f"Automatic numbering produced {numbers}"


def import_feedback(page):
    click(page, "library")
    upload(page, {})
    page.wait_for_selector("#toast:visible, dialog [role=alert]:visible")
    obscured = page.evaluate("""() => !!document.querySelector('dialog:modal') &&
        !document.querySelector('dialog:modal #toast, dialog:modal [role=alert]')""")
    assert not obscured, "Import failure message is behind the modal backdrop"


def small_screen(page):
    page.locator('[data-do="kit"]').tap()
    page.locator('[data-do="agent"][data-value="jett"]').tap()
    page.touchscreen.tap(154, 321)
    assert saved(page)["steps"][0]["items"], "Setup failed to place the agent"
    assert not page.evaluate("!!document.elementFromPoint(154,321).closest('#inspector')"), (
        "The inspector covers the selected agent on a 320x568 screen"
    )


def check(port, out):
    failures = 0
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        for test in (stale_presenter, deleted_plan, sketch_copy, unique_numbers,
                     import_feedback, small_screen, missing_link):
            touch = test == small_screen
            w, h = (320, 568) if touch else (1440, 900)
            context = browser.new_context(viewport={"width": w, "height": h},
                                          has_touch=touch, is_mobile=touch)
            context.set_default_timeout(5000)
            page = context.new_page()
            try:
                page.goto(f"http://127.0.0.1:{port}/board.html?map=lotus&lang=en")
                page.wait_for_selector("#steps .lit")
                test(page)
                print("PASS", test.__name__)
            except Exception as exc:
                failures += 1
                print("FAIL", test.__name__, str(exc).splitlines()[0])
                if out:
                    out.mkdir(exist_ok=True, parents=True)
                    page.screenshot(path=out / (test.__name__ + ".png"))
            finally:
                context.close()
        browser.close()
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    raise SystemExit(1 if check(args.port, args.out) else 0)
