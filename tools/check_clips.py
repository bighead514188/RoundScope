"""Exercise 2D clip playback, automatic advance and timestamped replay links."""
from playwright.sync_api import expect

from check_atlas import workspace
from check_prep import fits, query, run


def playlist(page, action):
    with page.expect_response("**/api/clips?*") as result:
        action()
    assert result.value.ok, result.value.url
    data = result.value.json()
    clips = data["clips"]
    assert 1 < len(clips) <= 6 and len({c["rid"] for c in clips}) == len(clips)
    assert data["total_ms"] == sum(c["end_ms"] - c["start_ms"] for c in clips)
    for c in clips:
        key = "rids" if c["hit"] else "counter_rids"
        assert c["rid"] in data["card"][key] and c["start_ms"] < c["end_ms"]
        if c["focus_ms"] is not None:
            assert c["hit"] and c["start_ms"] <= c["focus_ms"] <= c["end_ms"]
    expect(page.locator("[data-clip-index]")).to_have_count(len(clips))
    expect(page.locator("[data-choice=card]")).to_have_value(data["card"]["id"])
    assert query(page.url)["view"] == "clips"
    fits(page)
    return data


def current(page, clips, i, lang):
    clip = clips[i]
    expect(page.locator(f'[data-clip-index="{i}"]')).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".clips-current h3")).to_contain_text(clip["reason"][lang])
    seek = page.locator("[data-clip-seek]")
    expect(seek).to_have_attribute("min", str(clip["start_ms"]))
    expect(seek).to_have_attribute("max", str(clip["end_ms"]))
    expect(seek).to_be_enabled()
    expect(page.locator(".clip-player canvas")).to_be_visible()
    link = query(page.locator("[data-clip-full]").get_attribute("href"))
    assert link["rid"] == clip["rid"]
    assert int(link["at_ms"]) == (clip["start_ms"] if clip["focus_ms"] is None else clip["focus_ms"])


def seek_to(page, time):
    page.locator("[data-clip-seek]").evaluate("""(el,t) => {
        el.value=t
        el.dispatchEvent(new Event("input", {bubbles:true}))
    }""", time)
    expect(page.locator("[data-clip-play]")).to_have_attribute("aria-pressed", "false")


def playback(page, clips, lang):
    play, seek = page.locator("[data-clip-play]"), page.locator("[data-clip-seek]")
    expect(page.locator("[data-clip-auto]")).to_be_checked()
    start = clips[0]["start_ms"]
    seek_to(page, start)
    play.click()
    expect(play).to_have_attribute("aria-pressed", "true")
    page.wait_for_function("t => +document.querySelector('[data-clip-seek]').value > t", arg=start)
    play.click()
    expect(play).to_have_attribute("aria-pressed", "false")
    paused = seek.input_value()
    page.evaluate("new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))")
    assert seek.input_value() == paused
    assert page.locator(".clip-player canvas").evaluate("""canvas =>
        canvas.getContext("2d").getImageData(0,0,canvas.width,canvas.height).data.some(Boolean)""")
    seek_to(page, clips[0]["end_ms"] - 180)
    play.click()
    current(page, clips, 1, lang)
    expect(play).to_have_attribute("aria-pressed", "true")
    play.click()
    page.locator("[data-clip-prev]").click()
    current(page, clips, 0, lang)
    page.locator("[data-clip-next]").click()
    current(page, clips, 1, lang)
    page.locator("[data-clip-auto]").uncheck()
    seek_to(page, clips[1]["end_ms"] - 180)
    play.click()
    expect(seek).to_have_value(str(clips[1]["end_ms"]))
    expect(play).to_have_attribute("aria-pressed", "false")
    current(page, clips, 1, lang)


def replay(page, clip):
    with page.expect_response("**/api/replay?*") as result:
        page.locator("[data-clip-full]").click()
    data = result.value.json()
    assert data["round"]["rid"] == clip["rid"]
    time = clip["start_ms"] if clip["focus_ms"] is None else clip["focus_ms"]
    expect(page.locator("#seek")).to_have_value(str(max(time, 0)))
    if time < 0:
        expect(page.locator("[data-choice=etype]")).to_have_value("prep")
        selected = page.locator("#eventlog .logline.selected")
        event = data["events"][int(selected.get_attribute("data-v"))]
        assert event["elapsed_ms"] == time and event["phase"] == "buy"


def exercise(page, english):
    workspace(page, english)
    lang = "en" if english else "zh"
    data = playlist(page, page.locator("#views [data-view=clips]").click)
    clips = data["clips"]
    current(page, clips, 0, lang)
    playback(page, clips, lang)
    page.locator('[data-clip-index="0"]').click()
    current(page, clips, 0, lang)
    replay(page, clips[0])
    playlist(page, page.go_back)
    card = next(c for c in data["cards"] if c["counter_rids"] and c["map_params"].get("window") == "prep")
    other = playlist(page, lambda: page.select_option("[data-choice=card]", card["id"]))
    assert query(page.url)["card"] == card["id"] == other["card"]["id"]
    clips = other["clips"]
    for hit in (False, True):
        i, clip = next((i, c) for i, c in enumerate(clips) if c["hit"] == hit)
        page.locator(f'[data-clip-index="{i}"]').click()
        current(page, clips, i, lang)
        if hit:
            assert clip["focus_ms"] < 0
            replay(page, clip)
        else:
            assert clip["focus_ms"] is None


if __name__ == "__main__":
    run(exercise)
