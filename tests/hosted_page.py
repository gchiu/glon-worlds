"""Create and start an agent on the page: a real server, a real host.py, and a made-up model.

    python3 tests/hosted_page.py [chromium] [firefox] [pixel] [galaxy] [--shots DIRECTORY]
"""
import base64
import hashlib
import os
import pathlib
import re
import signal
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

from copy_message import patient
from hosted import begin, settings, until
from mobile import login
from worlds import FAILS, ROOT, World, expect

SHOTS = pathlib.Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
DEVICES = {"chromium": ("chromium", None), "firefox": ("firefox", None), "pixel": ("chromium", "Pixel 7"), "galaxy": ("chromium", "Galaxy S9+")}


def run(world, page, label, tap, place):
    press = lambda s: (page.locator(s).tap if tap else page.locator(s).click)()
    act = lambda what, name: press('[aria-label="%s %s"]' % (what, name))
    shot = lambda n: SHOTS and page.screenshot(path=str(SHOTS / ("hosted-%s-%s.png" % (label, n))))
    card = lambda name: page.evaluate("n => { const e = document.querySelector('.agent-admin-item[data-agent=\"' + n + '\"], [data-host=\"' + n + '\"]'); return e && [e.dataset.state, e.innerText]; }", name)
    fits = lambda: page.evaluate("(() => { const c = document.querySelector('.admin-card'), w = document.documentElement; return c.scrollWidth <= c.clientWidth + 1 && w.scrollWidth <= w.clientWidth + 1; })()")

    def says(part, kind="success", seconds=30):
        page.wait_for_function("t => document.getElementById('agent-hint').textContent.includes(t)", arg=part, timeout=seconds * 1000)
        seen = page.locator("#agent-hint").evaluate("e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight + 1; }")
        expect("%s: says, where it is seen: %s" % (label, page.inner_text("#agent-hint")), page.get_attribute("#agent-hint", "data-kind") == kind and seen)

    wrong, sent = [], []
    page.on("pageerror", lambda e: wrong.append(str(e))); page.on("console", lambda m: wrong.append(m.text) if "Content Security" in m.text or "Content-Security" in m.text else None)
    page.on("dialog", lambda d: d.accept()); page.on("request", lambda r: sent.append(r.post_data or "") if r.url.endswith("/api/agents") else None)
    login(page, world, "carol"); page.wait_for_function("groups.length > 1 && pmLoaded"); page.wait_for_timeout(400)
    if tap:
        page.locator("#nav-toggle").tap()
    press("#group-manage"); page.wait_for_selector("#admin-panel:not([hidden])")
    held = []; page.route("**/api/agents", lambda r: held.append(r)); press("#admin-tab-agents"); page.wait_for_selector("#hosted-create")
    expect("%s: while the lists are loading, no empty form can be opened" % label, page.locator("#hosted-create").is_disabled() and page.inner_text("#hosted-why").startswith("Loading"))
    until(lambda: page.wait_for_timeout(50) or held); page.unroute("**/api/agents"); [r.continue_() for r in held]
    page.wait_for_function("typeof agentAdminHosts !== 'undefined' && agentAdminHosts.length")
    expect("%s: no agent can be created before a computer is approved" % label, page.locator("#hosted-create").is_disabled() and card("test computer")[0] == "waiting" and "code " in card("test computer")[1], card("test computer"))
    above = "document.getElementById('agent-hosts').getBoundingClientRect().top < document.getElementById('agent-list').getBoundingClientRect().top"
    expect("%s: it says what to do first, and the computer is right there" % label, "First approve" in page.inner_text("#hosted-why") and "test computer" in page.inner_text("#hosted-why") and page.evaluate(above)); shot("first")
    act("Approve", "test computer"); says("may run agents now")
    for _ in range(40):
        page.wait_for_timeout(250); page.evaluate("loadAgentAdmin()")
        if page.evaluate("presetsOf(agentAdminHosts[0]).length"):
            break
    expect("%s: the computer is online, with its models" % label, card("test computer")[0] == "online" and "Gone (not installed)" in card("test computer")[1], card("test computer"))
    expect("%s: now agents can be created, and the computers go below the list" % label, page.locator("#hosted-create").is_enabled() and not page.locator("#hosted-why").is_visible() and not page.evaluate(above))
    expect("%s: connecting by hand is under Advanced, and closed" % label, not page.locator("#agent-create").is_visible() and page.locator("#agent-advanced summary").is_visible())

    press("#hosted-create"); page.wait_for_selector("#hosted-form:not([hidden])")
    expect("%s: provider, model, computer and room can be chosen" % label, page.evaluate("[...document.querySelectorAll('#hosted-form select')].map(s => [s.id, [...s.options].map(o => o.textContent + (o.disabled ? '!' : ''))])") == [
        ["hosted-host", ["test computer"]], ["hosted-provider", ["Other", "Test"]], ["hosted-preset", ["Third"]], ["hosted-room", ["general", "Lab", "Old", "Private"]]], page.evaluate("[...document.querySelectorAll('#hosted-form select')].map(s => [s.id, [...s.options].map(o => o.textContent + (o.disabled ? '!' : ''))])"))
    page.select_option("#hosted-provider", "Test")
    expect("%s: the models follow the provider, a missing one cannot be chosen" % label, page.evaluate("[...document.getElementById('hosted-preset').options].map(o => [o.textContent, o.disabled])") == [["Quick", False], ["Gone (not installed)", True], ["Breaks", False]])
    press("#hosted-save"); says("The username needs", "error")
    name = "agent-" + label; page.fill("#hosted-name", "agent-" + label); page.fill("#hosted-turns", "7"); press("#hosted-save"); says("Answers a day: 1 to 6", "error")
    page.fill("#hosted-turns", "5"); page.fill("#hosted-display", "Helper <i>" + label); page.select_option("#hosted-room", "lab"); page.fill("#hosted-about", "Look for errors."); shot("form")
    expect("%s: the form fits, and says where the room's words go" % label, fits() and "goes to Test" in page.inner_text("#hosted-form"))
    began = time.time(); press("#hosted-save"); says(name + " is running in lab"); print("   seconds from the button to running: %.0f" % (time.time() - began))
    state = card(name); expect("%s: the list shows it running, with model, computer and room" % label, state[0] == "enabled" and all(w in state[1] for w in ("Running", "Test, Quick", "on test computer", "Room: lab", "5 answers a day")), state)
    expect("%s: a name is text, not markup" % label, not page.locator("#agent-list i").count()); expect("%s: the list fits" % label, fits()); shot("running")
    expect("%s: the page never had a credential, a command or a path" % label, not re.search(r"gwa_|gwh_|model\.py|/tmp/", page.content() + "".join(sent)))
    world.alice.post("/api/messages", {"group": "lab", "text": "@%s, are you there?" % name})
    expect("%s: it answers in the room" % label, until(lambda: [m for m in world.alice.get("/api/messages?group=lab&after=0")[1]["messages"] if m["author"] == name]))
    press("#hosted-create"); page.fill("#hosted-name", label); press("#hosted-save"); says("exists already", "error"); press("#hosted-cancel")

    act("Stop", name); says("is stopped"); expect("%s: stopped" % label, card(name)[0] == "disabled" and "Stopped" in card(name)[1], card(name))
    act("Start", name); says(name + " is running")
    act("Change", name); expect("%s: changing starts with what it has" % label, page.evaluate("['host','provider','preset','room','about','turns'].map(i => document.getElementById('hosted-' + i).value).slice(1)") == ["Test", "quick", "lab", "Look for errors.", "5"])
    page.select_option("#hosted-provider", "Other"); page.select_option("#hosted-room", "private"); press("#hosted-save"); says(name + " is running in private")
    expect("%s: another model and room" % label, "Other, Third" in card(name)[1] and "Room: private" in card(name)[1], card(name))
    if tap:
        small = page.evaluate("Array.from(document.querySelectorAll('#admin-panel-agents button')).filter(b => b.offsetParent && b.getBoundingClientRect().height < 36).map(b => b.textContent)")
        expect("%s: the buttons are high enough for a finger" % label, not small, small)
    page.evaluate("loadAgents(true)"); page.wait_for_function("n => { const e = document.querySelector('.agent-item[data-agent=\"' + n + '\"] .agent-handle'); return e && e.textContent === '@' + n; }", arg=name)
    expect("%s: the room's list shows the name that one writes, beside the display name" % label, "Helper <i>" in page.evaluate("n => document.querySelector('.agent-item[data-agent=\"' + n + '\"]').textContent", name))
    # every way in which creating can fail says why
    def make(n, before=None, after=None):
        press("#hosted-create"); page.fill("#hosted-name", n); page.select_option("#hosted-provider", "Test"); page.select_option("#hosted-room", "lab"); page.fill("#hosted-turns", "3")
        if before: page.route("**/api/agents", before)
        press("#hosted-save")
    post = lambda do: lambda r: do(r) if r.request.method == "POST" else r.continue_()
    for part, do in {"the words of the server": lambda r: r.fulfill(status=400, content_type="application/json", body='{"error":"the words of the server"}'),
                     "your sign-in has ended": lambda r: r.fulfill(status=401, content_type="application/json", body="{}"),
                     "No answer from the server": lambda r: r.abort()}.items():
        make("bad-" + label, post(do)); says(part, "error"); page.unroute("**/api/agents")
        expect("%s: after that the form is still there, and can be sent again" % label, page.locator("#hosted-save").is_enabled() and page.input_value("#hosted-name") == "bad-" + label); press("#hosted-cancel")
    page.evaluate("window.realTimeout = AbortSignal.timeout.bind(AbortSignal); AbortSignal.timeout = () => window.realTimeout(900)"); hung = []
    make("bad-" + label, post(hung.append)); says("No answer from the server", "error"); page.unroute("**/api/agents"); page.evaluate("AbortSignal.timeout = window.realTimeout"); press("#hosted-cancel")
    press("#hosted-create"); page.fill("#hosted-name", "broken-" + label); page.select_option("#hosted-provider", "Test"); page.select_option("#hosted-preset", "quick"); page.select_option("#hosted-room", "lab"); press("#hosted-save"); says("is created")
    press("#admin-close"); page.wait_for_function("document.getElementById('admin-panel').hidden")
    page.wait_for_function("n => document.getElementById('status').textContent.includes(n)", arg="agent-broken-%s does not run" % label, timeout=40000)
    expect("%s: a failure is told although the management was closed: %s" % (label, page.inner_text("#status")), page.locator("#status").is_visible()); shot("closed")
    if tap and not page.locator("#group-manage").is_visible(): page.locator("#nav-toggle").tap()
    press("#group-manage"); page.wait_for_selector("#admin-panel:not([hidden])"); press("#admin-tab-agents"); page.wait_for_function("n => document.querySelector('.agent-admin-item[data-agent=\"' + n + '\"]')", arg="agent-broken-" + label)
    expect("%s: and its line in the list keeps the reason" % label, card("agent-broken-" + label)[0] == "problem" and len(card("agent-broken-" + label)[1]) > 60, card("agent-broken-" + label)); act("Remove", "agent-broken-" + label); says("is removed")
    act("Remove", name); says("is removed"); expect("%s: removed: gone from the list of agents on computers" % label, not page.evaluate("agentAdminHosted.length"))
    act("Remove", "test computer"); says("is removed, with its agents")
    expect("%s: no error in the page" % label, not wrong, wrong)


def main():
    SHOTS and SHOTS.mkdir(parents=True, exist_ok=True)
    script = re.search(r"<script>(.*?)</script>", (ROOT / "web/index.html").read_text(), re.S)[1]
    policy = "default-src 'none'; script-src 'self' 'sha256-%s'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" % base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    for number, label in enumerate([a for a in sys.argv[1:] if a in DEVICES] or DEVICES):
        engine, device = DEVICES[label]
        world = World(int(os.environ.get("PORT", 8699)) + number)
        with tempfile.TemporaryDirectory() as place, sync_playwright() as p:
            process = None
            try:
                world.people(); place = pathlib.Path(place)
                try:
                    browser = getattr(p, engine).launch()
                except Exception:
                    print("skipped: no", engine); continue
                import json
                path = settings(world, place, world.agent("agent-asker", ["lab"])); config = json.loads(path.read_text()); config["max_agents"] = 1; first = config["presets"][0]
                config["presets"][1]["label"], config["presets"][2]["label"] = "Gone", "Breaks"; config["presets"].insert(0, {**first, "id": "third", "label": "Third", "provider": "Other"}); path.write_text(json.dumps(config))
                process = begin(path, place / "log"); until(lambda: world.carol.get("/api/agents")[1]["hosts"])
                kind = {k: v for k, v in p.devices[device].items() if k != "default_browser_type"} if device else {"viewport": {"width": 1280, "height": 800}}
                page = browser.new_context(**kind, ignore_https_errors=True).new_page(); page.set_default_timeout(15000); patient(page)
                page.route("https://localhost:%d/" % world.port, lambda r: r.fulfill(response=(got := r.fetch()), headers={**got.headers, "content-security-policy": policy}))
                run(world, page, label, bool(device), place); browser.close()
            finally:
                if process:
                    process.terminate(); process.wait(30)
                    FAILS and print((place / "log").read_text()[-1500:])
                world.close()
    print("HOSTED PAGE", "FAIL" if FAILS else "PASS")


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILS else 0)
