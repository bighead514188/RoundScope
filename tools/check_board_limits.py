"""Exercise plan conflicts, limits and recovery with disposable Edge profiles."""
import argparse
import json

from playwright.sync_api import sync_playwright

from audit_board import click, saved, upload


def conflicts(page):
    stale = page.context.new_page()
    stale.goto(page.url)
    stale.wait_for_selector("#steps .lit")
    click(page, "add")
    original = saved(page)
    stale.fill("#name", "教练副本")
    fork = saved(stale)
    assert fork["title"] == "教练副本" and fork["id"] != original["id"]
    click(stale, "undo")
    assert saved(stale)["id"] == fork["id"] and saved(page) == original
    click(stale, "redo")
    assert saved(stale) == fork
    click(stale, "library")
    click(stale, "remove", original["id"])
    page.fill("#name", "another change")
    stale.click("#sheet [type=submit]")
    assert saved(page)["title"] == "another change", "Stale confirmation deleted a fresh edit"
    click(stale, "remove", original["id"])
    stale.click("#sheet [type=submit]")
    assert saved(page) is None
    click(page, "add")
    assert saved(page)["id"] not in (original["id"], fork["id"])
    assert page.evaluate("localStorage.length") == 2


def quota(page):
    original = saved(page)
    page.evaluate("""() => {
      Storage.prototype.setItem = () => {throw new DOMException('quota', 'QuotaExceededError')}
    }""")
    click(page, "add")
    assert saved(page) == original
    page.wait_for_selector("#saved.failed")
    url = page.url
    click(page, "language")
    assert page.url == url
    click(page, "export")
    with page.expect_download() as result:
        click(page, "json")
    backup = result.value.path().read_text(encoding="utf8")
    assert len(json.loads(backup)["steps"]) == 2
    assert page.evaluate("""async raw => {
        const store=await import('/board-store.js')
        return store.importPlan(raw).steps.length
    }""", backup) == 2
    click(page, "close")
    click(page, "back")
    assert page.url == url, "Cancelled backup confirmation allowed navigation"


def limits(page):
    assert page.evaluate("""async () => {
      const {newPlan,encodePlan,importPlan}=await import('/board-store.js')
      const doc=newPlan('lotus','Boundary')
      const base={x:0,y:1000,color:'#55efc4',width:5}
      const item={...base,kind:'agent',agent:'jett',estimated:true}
      doc.steps[0].items.push(item)
      const restored=importPlan(encodePlan(doc))
      if(!restored.steps[0].items[0].estimated)return false
      item.estimated='yes'
      try{encodePlan(doc);return false}catch(e){if(!(e instanceof TypeError))throw e}
      const dense={...base,kind:'text',text:'😀'.repeat(120)}
      doc.steps=Array.from({length:30},()=>({title:'',note:'',items:Array(300).fill(dense)}))
      try{encodePlan(doc);return false}catch(e){return e instanceof RangeError}
    }""")
    doc = saved(page)
    count = page.evaluate("localStorage.length")
    page.goto(page.url.split("?")[0] + "?id=missing")
    page.wait_for_selector("#sheet [role=alert]:visible")
    assert page.evaluate("localStorage.length") == count
    upload(page, doc)
    page.wait_for_selector("#steps .lit")
    assert saved(page)["id"] != doc["id"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for test in conflicts, quota, limits:
            with browser.new_context(viewport={"width": 1440, "height": 900}) as context:
                context.set_default_timeout(5000)
                page = context.new_page()
                page.goto(f"http://127.0.0.1:{args.port}/board.html?map=lotus")
                page.wait_for_selector("#steps .lit")
                test(page)
                print("PASS", test.__name__)
        browser.close()
