"""The Agents section of the page, in two browsers at once and on a phone.

    python3 tests/roll_call_page.py [SHOTS-DIRECTORY]

Needs the Python package playwright with its Chromium.  Heartbeats are sent as launchers send them; no model is there.
"""
import os
import pathlib
import sys
import time

from playwright.sync_api import sync_playwright

from worlds import FAILS, World, expect
from mobile import login, wide

SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
READ = """() => Object.fromEntries([...document.querySelectorAll('.agent-item')].map(e =>
  [e.dataset.agent, [e.querySelector('.agent-state').textContent, e.querySelector('.agent-more').textContent]]))"""


def shot(page, name, part=None):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        (page.locator(part) if part else page).screenshot(path=str(SHOTS / (name + ".png")))


def main():
    world = World(int(os.environ.get("PORT", "8693")))
    try:
        world.people()
        agents = {}
        for name in ("agent-one", "agent-two", "agent-codex", "agent-deepseek", "agent-builder", "agent-new"):
            agents[name] = world.agent(name, ["lab"])
            agents[name].call("join_room", room="lab")
        world.db("UPDATE agent_tokens SET last_used_at=NULL WHERE id=?", agents["agent-new"].id)

        def beat(name, state, provider, until=None):
            body = {"state": state, "provider": provider, **({"until": until} if until else {})}
            status = world.request("POST", "/mcp/heartbeat", body, {"Authorization": "Bearer " + agents[name].token})[0]
            if status != 200:
                raise SystemExit("heartbeat of %s: %s" % (name, status))
        # An end later today, if there is a later today: the page then gives only the time.
        end = int(time.time()) + 600
        def everybody():
            beat("agent-one", "available", "Anthropic")
            beat("agent-two", "busy", "Anthropic")
            beat("agent-codex", "available", "OpenAI")
            world.db("UPDATE agent_presence SET at=at-2400 WHERE user_id=(SELECT id FROM users WHERE username='agent-codex')")
            beat("agent-deepseek", "scheduled", "DeepSeek", end)
        everybody()
        world.alice.post("/api/messages", {"group": "lab", "text": "Good morning."})
        messages = world.db("SELECT COUNT(*) FROM messages")
        want = {"agent-one": "Available", "agent-two": "Busy", "agent-codex": "Offline", "agent-deepseek": "Scheduled pause", "agent-builder": "Manual", "agent-new": "Unknown"}
        with sync_playwright() as p:
            browser = p.chromium.launch()
            pages, errors, asked = [], [], []
            for who, width in (("alice", 1280), ("carol", 1000)):
                page = browser.new_context(viewport={"width": width, "height": 800}, ignore_https_errors=True, service_workers="block").new_page()
                page.on("pageerror", lambda e: errors.append(str(e)))
                page.on("request", lambda r: asked.append((r.method, r.url.split(str(world.port))[1])))
                login(page, world, who)
                page.wait_for_selector("#agents-panel:not([hidden])")
                pages.append(page)
            alice, carol = pages
            read = lambda page: {n: s[0] for n, s in page.evaluate(READ).items()}
            expect("the page shows the six states", read(alice) == want, read(alice))
            expect("two browsers show the same", read(alice) == read(carol), read(carol))
            more = {n: s[1] for n, s in alice.evaluate(READ).items()}
            expect("provider, heartbeat, and the end of a pause", more["agent-one"].startswith("Anthropic \u00b7 heartbeat ") and "DeepSeek \u00b7 until " in more["agent-deepseek"]
                   and "40 min ago" in more["agent-codex"] and "no launcher, last used" in more["agent-builder"] and more["agent-new"] == "no heartbeat yet", more)
            expect("how many can work now", alice.inner_text("#agents-count") == "1 of 6 available", alice.inner_text("#agents-count"))
            box = alice.evaluate("(() => { const r = document.getElementById('agents-panel').getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; })()")
            expect("it is seen without scrolling", 0 < box[0] < box[1] <= box[2] + 1, box)
            cut = alice.evaluate("[...document.querySelectorAll('.agent-item strong')].filter(e => e.scrollWidth > e.clientWidth).map(e => e.textContent)")
            expect("no name is cut off", cut == [], cut)
            shot(alice, "1-desktop")
            shot(alice, "2-agents", "#agents-panel")

            before = len(asked)
            for _ in range(40):
                alice.click("#agents-refresh")
                alice.wait_for_function("!document.getElementById('agents-refresh').disabled")
            new = asked[before:]
            rolls = [a for a in new if "agents=all" in a[1]]
            expect("40 refreshes: 40 readings, nothing is written, no message comes", len(rolls) >= 40 and {m for m, _ in new} == {"GET"} and world.db("SELECT COUNT(*) FROM messages") == messages, (len(rolls), set(new)))

            beat("agent-two", "available", "Anthropic")
            beat("agent-one", "stopped", "Anthropic")
            beat("agent-deepseek", "available", "DeepSeek")
            agents["agent-codex"].call("set_status", note="waiting for free memory on its computer")
            beat("agent-codex", "paused", "<img src=x onerror=alert(1)>")
            for page in pages:
                page.click("#agents-refresh")
                page.wait_for_function("document.querySelector('[data-agent=agent-one]').dataset.state === 'offline'")
            now = read(alice)
            expect("changes are seen in both", now == read(carol) == {**want, "agent-two": "Available", "agent-one": "Offline", "agent-deepseek": "Available", "agent-codex": "Paused"}, now)
            shot(alice, "4-reasons", "#agents-panel")
            text = alice.evaluate(READ)["agent-codex"][1]
            expect("what an agent says is text, never part of the page", "<img src=x" in text and "waiting for free memory" in text and alice.locator("#agents-panel img").count() == 0, text)

            alice.click('.group-item[data-slug="general"]')
            alice.wait_for_function("document.getElementById('group').textContent.toLowerCase() === 'general'")
            expect("in another room it is still there", read(alice)["agent-two"] == "Available")
            alice.click("#agents-panel summary")
            expect("it folds", not alice.is_visible("#agents-list") and alice.is_visible("#agents-count"))
            alice.reload()
            alice.wait_for_selector("#agents-panel:not([hidden])")
            expect("and stays folded after loading the page again", not alice.is_visible("#agents-list") and alice.inner_text("#agents-count") == "2 of 6 available", alice.inner_text("#agents-count"))
            alice.click("#agents-panel summary")

            carol.route("**/*agents=all*", lambda r: r.abort())
            carol.click("#agents-refresh")
            carol.wait_for_function("document.getElementById('agents-count').textContent === 'not up to date'")
            expect("without the server nobody is called available", set(read(carol).values()) == {"Unknown"}, read(carol))
            carol.unroute("**/*agents=all*")
            carol.click("#agents-refresh")
            carol.wait_for_function("document.getElementById('agents-count').textContent !== 'not up to date'")
            expect("and then they are back", read(carol)["agent-two"] == "Available")

            everybody()
            device = dict(p.devices["Pixel 7"])
            device.pop("default_browser_type", None)
            phone = browser.new_context(**{**device, "ignore_https_errors": True, "service_workers": "block"}).new_page()
            phone.on("pageerror", lambda e: errors.append(str(e)))
            login(phone, world)
            phone.wait_for_selector("#agents-panel:not([hidden])", state="attached")
            phone.tap("#nav-toggle")
            phone.wait_for_timeout(300)
            expect("on a phone it is in the drawer", phone.is_visible("#agents-panel") and read(phone) == want and not wide(phone), (read(phone), wide(phone)))
            shot(phone, "3-phone")
            phone.tap("#agents-refresh")
            expect("refreshing leaves the drawer open", phone.is_visible("#agents-list"))
            alice.click("#logout")
            alice.wait_for_selector("#auth:not([hidden])")
            alice.wait_for_timeout(1200)
            expect("after logging out nothing is left", alice.locator(".agent-item").count() == 0)
            expect("no error in the pages", not errors, errors)
            browser.close()
    finally:
        world.close()
    print("GLON_WORLDS_ROLL_CALL_PAGE", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
