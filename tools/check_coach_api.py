"""Exercise the coach provider UI against a local arena service with mocked APIs.

    python tools/check_coach_api.py --port 18984

Only replay and report metadata are loaded from localhost. All credentials are
synthetic, all coach calls are intercepted, and external requests fail the test.
"""
import re
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect

if __package__:
    from .check_coach import Mock, TEXT, position, run_checks, scope, source
else:
    from check_coach import Mock, TEXT, position, run_checks, scope, source


LOCAL = dict(model="Qwen3.5-9B", local=True, ready=True)
PRESET = dict(model="server-model", local=False, ready=True, host="preset.invalid")
CUSTOM = dict(base_url="https://mock.invalid/v1", model="mock-team/coach-v1", key="QA-only-invalid-key")
TEST = "/api/coach/test"
RUN = "/api/coach"


class Providers(Mock):
    def __init__(self, context, base, rounds, lang):
        super().__init__(context, base, rounds, lang)
        self.status = dict(LOCAL, configured=PRESET, custom=True)
        # Also notice writes removed before the next DOM assertion and attempts
        # blocked by CSP before Playwright could route a request.
        context.add_init_script("""
          window.qaCoachAudit = []
          const put = Storage.prototype.setItem
          Storage.prototype.setItem = function(k,v) {
            if ((String(k)+v).includes('QA-only-')) window.qaCoachAudit.push('storage')
            return put.apply(this,arguments)
          }
          addEventListener('securitypolicyviolation', e => {
            if (e.effectiveDirective === 'connect-src') window.qaCoachAudit.push('external')
          })
        """)

    @staticmethod
    def answer(provider, model):
        return dict(ok=True, provider=provider, model=model, local=provider == "local")

    def route(self, route):
        req = route.request
        url = urlsplit(req.url)
        if "QA-only-" in unquote(req.url) or "QA-only-" in str(req.headers):
            self.errors.append("Key in URL or request header")
            return route.abort()
        if req.method != "POST" or url.path not in (RUN, TEST) or url.netloc != self.host or url.scheme != "http":
            return super().route(route)
        body = req.post_data_json
        self.posts.append((url.path, body))
        provider = body.get("provider", "local")
        if url.query or "application/json" not in req.headers.get("content-type", ""):
            self.errors.append("Unexpected query or content type")
        if self.next is not None:
            handler, self.next = self.next, None
            return handler(route)
        model = {"local": LOCAL, "configured": PRESET, "custom": body.get("api", {})}[provider]["model"]
        if url.path == TEST:
            return route.fulfill(json=self.answer(provider, model))
        r = next(row for row in self.rounds.values() if row["rid"] == body["rid"])
        result = self.report(body["scope"], r["round_no"])
        result.update(provider=provider, local=provider == "local", model=model,
                      summary=f"{provider} / {model} / {body['scope']}")
        return route.fulfill(json=result)

    def sent(self, path, provider, key="round", number=1, api=CUSTOM):
        body = dict(lang=self.lang)
        if path == RUN:
            body.update(rid=self.rounds["lotus", number]["rid"], scope=key)
        if provider != "local":
            body.update(provider=provider, consent=True)
        if provider == "custom":
            body["api"] = api
        assert self.posts.pop(0) == (path, body), "Coach payload included missing or extraneous fields"

    def audit(self, page):
        assert not self.errors, self.errors
        assert not self.posts, "Unexpected coach request"
        assert not page.evaluate("""() => window.qaCoachAudit.length ||
          [location.href, window.name, document.cookie, document.body.innerText,
           document.documentElement.outerHTML, JSON.stringify(history.state),
           JSON.stringify(localStorage), JSON.stringify(sessionStorage)]
             .some(s => s.includes('QA-only-'))"""), "Credential leak or blocked connection"


def field(page, name):
    return page.locator("#coach-" + name)


def choose(page, provider):
    field(page, "provider").select_option(provider)
    expect(field(page, "provider")).to_have_value(provider)
    if provider != "local":
        expect(field(page, "consent")).not_to_be_checked()
        expect(field(page, "test")).to_be_disabled()
        blocked(page)


def blocked(page):
    button = field(page, "run")
    assert not button.is_visible() or not button.is_enabled(), "Analysis enabled without consent"


def custom(page):
    choose(page, "custom")
    expect(field(page, "key")).to_have_attribute("type", "password")
    for name, prop in (("url", "base_url"), ("model", "model"), ("key", "key")):
        field(page, name).fill(CUSTOM[prop])
    expect(field(page, "test")).to_be_disabled()
    blocked(page)


def probe(page, mock, provider, touch=False):
    result = field(page, "test-result")
    with page.expect_response("**" + TEST):
        field(page, "test").tap() if touch else field(page, "test").click()
    mock.sent(TEST, provider)
    expect(result).to_contain_text(re.compile("成功|通过|success|connected|passed", re.I))
    expect(page.locator(".coach-summary")).to_have_count(0)


def analyze(page, mock, provider, key="round", touch=False):
    button = field(page, "run")
    button.tap() if touch else button.click()
    summary = page.locator(".coach-summary")
    model = {"local": LOCAL, "configured": PRESET, "custom": CUSTOM}[provider]["model"]
    expect(summary).to_contain_text(f"{provider} / {model} / {key}")
    mock.sent(RUN, provider, key)
    mock.audit(page)


def defaults_and_preset(page, mock):
    source(page, mock)
    expect(field(page, "provider")).to_have_value("local")
    expect(field(page, "provider").locator("option:checked")).to_contain_text("Qwen")
    expect(field(page, "consent")).to_be_hidden()
    expect(field(page, "test")).to_be_hidden()
    analyze(page, mock, "local")
    choose(page, "configured")
    expect(field(page, "preset")).to_contain_text(PRESET["host"])
    expect(field(page, "preset")).to_contain_text(PRESET["model"])
    expect(field(page, "key")).to_be_hidden()
    expect(page.locator(".coach-summary")).to_have_count(0)
    field(page, "consent").check()
    probe(page, mock, "configured")
    analyze(page, mock, "configured")
    choose(page, "custom")
    expect(page.locator(".coach-summary")).to_have_count(0)
    mock.audit(page)


def manual(page, mock):
    mock.status = dict(LOCAL, ready=False, custom=True, configured=None)
    source(page, mock)
    expect(field(page, "provider").locator('[value="configured"]')).to_have_count(0)
    custom(page)
    field(page, "consent").check()
    mock.next = lambda route: route.fulfill(status=502, json=dict(code="auth", error="Rejected " + TEXT))
    field(page, "test").click()
    result = field(page, "test-result")
    expect(result).to_contain_text("Rejected " + TEXT)
    expect(page.locator("#coach [data-qa-coach]")).to_have_count(0)
    mock.sent(TEST, "custom")
    probe(page, mock, "custom")
    scope(page, "series")
    field(page, "consent").check()
    mock.next = lambda route: route.fulfill(status=503, json=dict(code="busy", error="Please retry"))
    field(page, "run").click()
    expect(page.locator("#coach [role=alert]")).to_contain_text("Please retry")
    mock.sent(RUN, "custom", "series")
    analyze(page, mock, "custom", "series")
    page.locator('[data-coach-ref="2"]').click()
    position(page, mock.rounds["abyss", 3], 0)
    for name in ("provider", "url", "model", "key", "consent", "test"):
        expect(field(page, name)).to_be_disabled()
    field(page, "return").click()
    position(page, mock.rounds["lotus", 1], 0)
    expect(field(page, "provider")).to_be_enabled()
    field(page, "model").fill("new-model")
    expect(field(page, "consent")).not_to_be_checked()
    expect(page.locator(".coach-summary")).to_have_count(0)
    mock.audit(page)


def consent_and_clear(page, mock):
    source(page, mock)
    custom(page)
    consent = field(page, "consent")
    for name, new in (("model", "another-model"), ("key", "QA-only-another"), ("url", "https://new.invalid/v1")):
        consent.check()
        expect(field(page, "test")).to_be_enabled()
        field(page, name).fill(new)
        expect(consent).not_to_be_checked()
        expect(field(page, "test")).to_be_disabled()
        blocked(page)
    expect(field(page, "key")).to_have_value("")
    for bad in ("http://mock.invalid/v1", "https://127.0.0.1/", "https://mock.invalid/v1?x=1"):
        field(page, "url").fill(bad)
        field(page, "key").fill(CUSTOM["key"])
        consent.check()
        expect(field(page, "config-error")).not_to_be_empty()
        expect(field(page, "test")).to_be_disabled()
        blocked(page)
    field(page, "url").fill(CUSTOM["base_url"])
    field(page, "key").fill(CUSTOM["key"])
    for name, invalid in (("model", "two words"), ("model", "m" * 129),
                          ("key", "QA-only-invalid key"), ("key", "x" * 2049)):
        previous = field(page, name).input_value()
        field(page, name).fill(invalid)
        consent.check()
        expect(field(page, "config-error")).not_to_be_empty()
        expect(field(page, "test")).to_be_disabled()
        blocked(page)
        field(page, name).fill(previous)
    consent.check()
    field(page, "clear").click()
    expect(consent).not_to_be_checked()
    expect(field(page, "key")).to_have_value("")
    expect(field(page, "url")).to_have_value(CUSTOM["base_url"])
    expect(field(page, "model")).to_have_value("another-model")
    expect(field(page, "test")).to_be_disabled()
    mock.audit(page)


def reopen_and_refresh(page, mock):
    source(page, mock)
    custom(page)
    field(page, "consent").check()
    mock.audit(page)
    page.locator("#panel [data-act=close]").click()
    source(page, mock, number=4)
    expect(field(page, "provider")).to_have_value("custom")
    expect(field(page, "key")).to_have_value("")
    expect(field(page, "consent")).not_to_be_checked()
    expect(field(page, "test")).to_be_disabled()
    field(page, "consent").check()
    probe(page, mock, "custom")
    mock.audit(page)
    page.reload()
    source(page, mock)
    expect(field(page, "provider")).to_have_value("local")
    choose(page, "custom")
    for name in ("url", "model", "key"):
        expect(field(page, name)).to_have_value("")
    field(page, "consent").check()
    expect(field(page, "test")).to_be_disabled()
    mock.audit(page)


def restricted(page, mock):
    mock.status = dict(LOCAL, custom=False, configured=dict(PRESET, ready=False))
    source(page, mock)
    expect(field(page, "provider")).to_have_value("local")
    expect(field(page, "provider").locator('[value="custom"]')).to_have_count(0)
    choose(page, "configured")
    field(page, "consent").check()
    expect(field(page, "test")).to_be_disabled()
    blocked(page)
    choose(page, "local")
    analyze(page, mock, "local")
    # Backwards-compatible status replies without opt-in flags must stay local.
    page.locator("#panel [data-act=close]").click()
    mock.status = LOCAL
    source(page, mock)
    expect(field(page, "run")).to_be_enabled()
    expect(field(page, "provider").locator('[value="custom"],[value="configured"]')).to_have_count(0)
    analyze(page, mock, "local")


def cancel_and_switch(page, mock):
    source(page, mock)
    custom(page)
    field(page, "consent").check()
    held = []

    def delay(path):
        mock.next = held.append
        with page.expect_request("**" + path):
            field(page, "run" if path == RUN else "test").click()
        mock.sent(path, "custom")
        expect(field(page, "cancel")).to_be_visible()
        expect(field(page, "test")).to_be_disabled()

    def release(data):
        held.pop().fulfill(json=data)
        page.wait_for_load_state("networkidle")

    old_test = mock.answer("custom", CUSTOM["model"])
    delay(TEST)
    field(page, "cancel").click()
    release(old_test)
    expect(field(page, "test-result")).to_be_empty()
    delay(TEST)
    choose(page, "configured")
    field(page, "consent").check()
    probe(page, mock, "configured")
    release(old_test)
    expect(field(page, "test-result")).to_contain_text(PRESET["model"])
    choose(page, "custom")
    field(page, "consent").check()
    delay(RUN)
    old_report = dict(mock.report("round"), provider="custom", local=False, model=CUSTOM["model"])
    choose(page, "local")
    analyze(page, mock, "local")
    release(old_report)
    expect(page.locator(".coach-summary")).to_contain_text(LOCAL["model"])
    choose(page, "custom")
    field(page, "consent").check()
    delay(RUN)
    field(page, "clear").click()
    release(old_report)
    expect(field(page, "consent")).not_to_be_checked()
    expect(page.locator(".coach-summary")).to_have_count(0)
    blocked(page)
    mock.audit(page)


def reject_mismatch(page, mock):
    # Old services might advertise a remote model as the default. Never infer consent.
    mock.status = dict(LOCAL, local=False)
    source(page, mock)
    expect(page.locator("#coach [role=alert]")).to_be_visible()
    blocked(page)
    mock.status = dict(LOCAL, custom=True, configured=None)
    field(page, "check").click()
    custom(page)
    field(page, "consent").check()
    mock.next = lambda route: route.fulfill(json=mock.answer("configured", CUSTOM["model"]))
    field(page, "test").click()
    expect(field(page, "test-result")).to_contain_text("retry")
    mock.sent(TEST, "custom")
    mock.next = lambda route: route.fulfill(json=mock.report("round"))
    field(page, "run").click()
    expect(page.locator("#coach [role=alert]")).to_be_visible()
    expect(page.locator(".coach-summary")).to_have_count(0)
    mock.sent(RUN, "custom")
    analyze(page, mock, "custom")


def redact_echo(page, mock):
    source(page, mock)
    custom(page)
    for key in (CUSTOM["key"], 'QA-only-"quoted"', r"QA-only-back\slash"):
        field(page, "key").fill(key)
        field(page, "consent").check()
        failure = dict(code="auth", error="Mock error echoing " + key)
        mock.next = lambda route: route.fulfill(status=502, json=failure)
        field(page, "test").click()
        expect(field(page, "test-result")).to_contain_text("retry")
        mock.sent(TEST, "custom", api=dict(CUSTOM, key=key))
        mock.audit(page)
    report = dict(mock.report("round"), local=False, provider="custom", model=CUSTOM["model"])
    report["findings"][0]["refs"][0]["fact"] = "Nested mock echo " + key
    mock.next = lambda route: route.fulfill(json=report)
    field(page, "run").click()
    expect(page.locator("#coach [role=alert]")).to_contain_text("retry")
    expect(page.locator(".coach-summary")).to_have_count(0)
    mock.sent(RUN, "custom", api=dict(CUSTOM, key=key))
    mock.audit(page)


def mobile(page, mock):
    source(page, mock, touch=True)
    custom(page)
    field(page, "consent").tap()
    probe(page, mock, "custom", touch=True)
    analyze(page, mock, "custom", touch=True)
    for selector in ("#panel", "#coach", ".coach-settings"):
        w, outer = page.locator(selector).evaluate("e => [e.scrollWidth, e.clientWidth]")
        assert w <= outer + 1, f"Mobile overflow in {selector}: {w} > {outer}"
    field(page, "clear").tap()
    blocked(page)
    mock.audit(page)


if __name__ == "__main__":
    tests = [(defaults_and_preset, "zh", False), (manual, "en", False),
             (consent_and_clear, "zh", False), (reopen_and_refresh, "en", False),
             (restricted, "zh", False), (cancel_and_switch, "zh", False),
             (reject_mismatch, "en", False), (redact_echo, "en", False),
             (mobile, "zh", True), (mobile, "en", True)]
    raise SystemExit(run_checks(tests, Providers, __doc__))
