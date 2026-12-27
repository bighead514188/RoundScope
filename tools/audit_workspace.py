"""Exercise RoundScope in disposable Edge contexts against a running local server."""
import argparse
import re
import sys
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import TimeoutError as PlaywrightTimeout, sync_playwright


REPORT = "**/api/report?*"


def click(page, action, value=None):
    selector = f'[data-act="{action}"]'
    if value is not None:
        selector += f'[data-v="{value}"]'
    page.locator(selector).first.click()


def ready(page):
    page.locator("#workspace:not([aria-busy]) .box").first.wait_for()


def count(text):
    match = re.search(r"([\d,]+)\s*个?回合", text)
    if not match:
        raise ValueError(f"Missing sample size in {text[:100]!r}")
    return int(match[1].replace(",", ""))


def sample(page):
    return count(page.locator(".teampick small").inner_text())


def export_failure(page):
    before = sample(page)
    page.route(REPORT, lambda route: route.fulfill(status=503, json={"error": "Busy"}))
    with page.expect_response(lambda r: r.status == 503 and "/api/report?" in r.url):
        click(page, "side", "defender")
    page.locator("#workspace[aria-busy]").wait_for(state="detached")
    button = page.locator('[data-act="export"]')
    if button.is_visible() and button.is_enabled():
        button.click()
    brief = page.locator("#panel[open] .brief")
    if not brief.is_visible():
        return "blocked", "blocked"
    return "blocked", f"{brief.locator('h2').inner_text()} ({count(brief.inner_text())} rounds, prior={before})"


def report_race(page):
    """Hold the full response until a keyboard-driven spatial request can overtake it."""
    held = []

    def intercept(route):
        query = parse_qs(urlsplit(route.request.url).query)
        if query.get("mode") == ["full"] and not held:
            held.append(route)
        else:
            route.continue_()

    page.route(REPORT, intercept)
    with page.expect_request(REPORT):
        click(page, "side", "attacker")
    hero = page.locator('[data-choice="hero"]')
    if hero.is_visible() and hero.is_enabled():
        hero.focus()
        if hero.evaluate("el => el === document.activeElement"):
            page.keyboard.press("ArrowDown")
    # A fixed UI can block the change or queue it until the delayed response arrives.
    if "hero=" in page.url:
        try:
            page.wait_for_selector("#workspace:not([aria-busy])", timeout=1500)
        except PlaywrightTimeout:
            pass
    if not held:
        raise RuntimeError("No full report intercepted")
    with page.expect_response(lambda r: r.url == held[0].request.url):
        held[0].continue_()
    page.wait_for_load_state("networkidle")
    ready(page)
    actual = sample(page)
    page.unroute(REPORT)
    page.reload()
    ready(page)
    return sample(page), actual


def print_scope(page):
    before = sample(page)
    click(page, "export")
    page.locator("#panel .brief").wait_for()
    click(page, "close")
    click(page, "side", "attacker")
    ready(page)
    after = sample(page)
    if after == before:
        raise ValueError("Need different all-side and attack samples")
    page.emulate_media(media="print")
    brief = page.locator("#print .brief")
    actual = count(brief.inner_text()) if brief.is_visible() else None
    return {None, after}, actual


def replay_filter(page):
    # Choose a real prep event with a named actor, independent of series and roster.
    rounds = page.locator('#workspace [data-act="round"]')
    for i in range(min(rounds.count(), 8)):
        rounds.nth(i).click()
        page.locator('[data-choice="etype"]').select_option("prep")
        owner = page.locator('[data-choice="owner"]')
        names = owner.locator("option").all_text_contents()[1:]
        for row in page.locator("#eventlog .logline").all():
            actor = row.locator(".logtext b").inner_text().strip()
            if actor not in names:
                continue
            row.click()

            def state():
                selected = page.locator(".logline.selected")
                return (selected.first.get_attribute("data-v") if selected.count() else None,
                        page.locator("#frame-status").inner_text())

            before = state()
            owner.select_option(label=actor)
            return before, state()
        click(page, "close")
    raise ValueError("No prep event with an identifiable actor in the first eight rounds")


def archive_history(page):
    page.locator('[data-choice="result"]').select_option("loss")
    page.locator("#search").fill("R1")
    click(page, "tab", "users")
    ready(page)
    click(page, "tab", "replay")
    ready(page)
    page.go_back()
    ready(page)
    page.go_back()
    ready(page)
    return ("loss", "R1"), (page.locator('[data-choice="result"]').input_value(),
                            page.locator("#search").input_value())


def bookmark_language(page):
    click(page, "round")
    page.locator("#memo").fill("Audit note")
    click(page, "mark")
    click(page, "close")
    page.locator('[data-choice="result"]').select_option("saved")
    page.locator("#search").fill("Audit note")
    page.locator("#workspace .memo").wait_for()
    click(page, "language")
    page.wait_for_url("**lang=en*")
    ready(page)
    return ("saved", "Audit note", 1), (page.locator('[data-choice="result"]').input_value(),
                                       page.locator("#search").input_value(),
                                       page.locator("#workspace .memo").count())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=8765, type=int)
    args = parser.parse_args()
    cases = [(export_failure, ""), (report_race, "?page=map"), (print_scope, ""),
             (replay_filter, "?page=replay"), (archive_history, "?page=replay"),
             (bookmark_language, "?page=replay")]
    failures = 0
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        for test, query in cases:
            context = browser.new_context(viewport={"width": 1600, "height": 1100})
            page = context.new_page()
            page.set_default_timeout(8000)
            try:
                page.goto(f"http://127.0.0.1:{args.port}/{query}")
                ready(page)
                expected, actual = test(page)
                passed = actual in expected if isinstance(expected, set) else actual == expected
            except Exception as exc:
                passed = False
                expected, actual = "completed check", f"{type(exc).__name__}: {str(exc).splitlines()[0]}"
            finally:
                context.close()
            failures += not passed
            print(f"{'PASS' if passed else 'FAIL'} {test.__name__} expected={expected!r} actual={actual!r}", flush=True)
        browser.close()
    print(f"{len(cases)-failures}/{len(cases)} passed")
    return int(bool(failures))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
