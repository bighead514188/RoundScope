"""Regression checks for reporting, retry and private notes in disposable Edge contexts."""
import argparse
from urllib.parse import parse_qs, unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

from audit_workspace import REPORT, click, count, ready, sample


def scope(request):
    return parse_qs(urlsplit(request.url).query)


def brief_size(page):
    click(page, "export")
    panel = page.locator("#panel[open] .brief")
    expect(panel).to_be_visible()
    size = count(panel.inner_text())
    click(page, "close")
    return size


def print_view(page):
    # Capture the real beforeprint event after the application's print handler.
    page.evaluate("""() => {
      window.auditPrint = null
      window.addEventListener('beforeprint', () => {
        window.auditPrint = document.querySelector('#print').textContent
      }, {once: true})
    }""")
    assert page.pdf(format="A4").startswith(b"%PDF"), "Print did not produce a PDF"
    expect(page.locator("#print")).to_be_empty()
    text = page.evaluate("window.auditPrint")
    assert text is not None, "Print handler was not invoked"
    return text


def busy_export(page):
    old = sample(page)
    assert brief_size(page) == old
    delayed = []
    page.route(REPORT, delayed.append, times=1)
    with page.expect_request(REPORT):
        click(page, "side", "attacker")
    expect(page.locator("#workspace[aria-busy=true]")).to_be_visible()
    expect(page.locator('[data-act="export"]')).to_be_disabled()
    assert not print_view(page).strip(), "A previous report was printable during loading"
    with page.expect_response(REPORT) as result:
        delayed[0].continue_()
    ready(page)
    current = result.value.json()["n"]
    assert old != current, "Fixture needs distinct scopes"
    assert sample(page) == brief_size(page) == current
    assert count(print_view(page)) == current


def retry(page, spatial=False):
    old = sample(page)
    page.route(REPORT, lambda r: r.fulfill(status=503, json={"error": "Busy"}), times=1)
    with page.expect_response(REPORT) as failed:
        if spatial:
            page.locator('[data-choice="window"]').select_option("late")
        else:
            click(page, "side", "defender")
    assert failed.value.status == 503
    query = scope(failed.value.request)
    assert query["mode"] == (["spatial"] if spatial else ["full"])
    expect(page.locator('[data-act="retry"]')).to_be_visible()
    expect(page.locator('[data-act="export"]')).to_be_disabled()
    assert not print_view(page).strip(), "A failed report left the old brief printable"
    location = page.url
    with page.expect_response(REPORT) as retried:
        click(page, "retry")
    ready(page)
    assert page.url == location
    assert retried.value.ok and scope(retried.value.request) == dict(query, mode=["full"])
    current = retried.value.json()["n"]
    assert current == sample(page) == brief_size(page)
    if spatial:
        expect(page.locator('[data-choice="window"]')).to_have_value("late")
        assert current == old
    else:
        assert current != old
        expect(page.locator('[data-act=side][data-v=defender]')).to_have_class("active")


def spatial_retry(page):
    retry(page, spatial=True)


def out_of_order(page):
    # The superseded request fails only after the new cohort has already rendered.
    pending = []
    page.route(REPORT, pending.append, times=1)
    with page.expect_request(REPORT):
        click(page, "side", "attacker")
    with page.expect_response(REPORT) as current:
        click(page, "side", "defender")
    ready(page)
    assert scope(current.value.request)["side"] == ["defender"]
    n = current.value.json()["n"]
    with page.expect_response(lambda r: r.status == 503 and "/api/report?" in r.url):
        pending[0].fulfill(status=503, json={"error": "Late failure"})
    page.wait_for_load_state("networkidle")
    assert sample(page) == brief_size(page) == n
    expect(page.locator('[data-act="retry"]')).to_have_count(0)


def private_note(page):
    marker = "RS-private-test-2601"
    requests = []
    page.on("request", lambda req: requests.append(unquote(req.url)))
    click(page, "side", "defender")
    ready(page)
    click(page, "round")
    page.locator("#memo").fill(marker + " <test>")
    click(page, "mark")
    click(page, "close")
    page.locator('[data-choice="result"]').select_option("saved")
    page.locator("#search").fill(marker)
    expect(page.locator("#workspace .memo")).to_have_text(marker + " <test>")
    assert marker not in unquote(page.url)
    assert marker + " <test>" in print_view(page)
    click(page, "side", "attacker")
    ready(page)
    assert marker not in print_view(page), "Defender note appeared in attack print"
    page.go_back()
    ready(page)
    expect(page.locator("#search")).to_have_value(marker)
    expect(page.locator('[data-choice="result"]')).to_have_value("saved")
    click(page, "round")
    click(page, "unmark")
    click(page, "close")
    assert marker not in print_view(page), "Deleted note remained in a printout"
    click(page, "board")
    page.wait_for_selector("#pitch")
    assert marker not in unquote(page.url)
    assert not any(marker in url for url in requests), "A request URL included private text"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    checks = [(busy_export, ""), (retry, ""), (spatial_retry, "?page=map"),
              (out_of_order, "?page=map"), (private_note, "?page=replay")]
    failures = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge")
        for run, query in checks:
            context = browser.new_context(viewport={"width": 1440, "height": 960})
            context.set_default_timeout(8000)
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            try:
                page.goto(f"http://127.0.0.1:{args.port}/{query}")
                ready(page)
                run(page)
                assert not errors, errors
                print("PASS", run.__name__, flush=True)
            except Exception as exc:
                failures += 1
                print("FAIL", run.__name__, type(exc).__name__, str(exc)[:360], flush=True)
            finally:
                context.close()
        browser.close()
    return int(bool(failures))


if __name__ == "__main__":
    raise SystemExit(main())
