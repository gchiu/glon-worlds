"""The page on phones, in real browser engines: Chromium as on Android, WebKit as on an iPhone, Firefox; upright and on the side.

    python3 tests/mobile.py [SHOTS-DIRECTORY]

Needs the Python package playwright with its Chromium and WebKit.  A real on-screen keyboard cannot be had here: for Android the page is made
lower, which is what `interactive-widget=resizes-content` asks for; for an iPhone window.visualViewport says so, as there.
BASE=COMMIT names the version that a wide screen is compared with (default: the commit before this page): each element must be where it was.
"""
import base64
import os
import pathlib
import signal
import subprocess
import sys

from playwright.sync_api import sync_playwright

from worlds import FAILS, ROOT, World, expect

WEB = "web/"
PICTURE = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
BASE = os.environ.get("MOBILE_BASE", "174b8a9")             # the last version before the page for phones
SHOTS = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else None
LONG = ["A report of the usual length. " * 12, "https://example.com/" + "a-very-long-address/" * 15, "W" * 700,
        "```python\n" + "value = compute_something_with_a_long_name(argument_one, argument_two, argument_three)\n" * 5 + "```",
        "# Heading\n\n- **commit** `77c4324affeffba6493f3ed154db0411c73bf803`\n- file `" + "examples/deep/" * 8 + "x.glon`\n\n> " + "quoted " * 30,
        "| table | that | is | wide |\n|---|---|---|---|\n| " + "cell " * 60 + "|"]
KEYBOARD = """(() => { const v = new EventTarget(); let keys = 0; v.offsetTop = 0; v.scale = 1;
  Object.defineProperty(v, 'height', { get: () => innerHeight - keys }); Object.defineProperty(v, 'width', { get: () => innerWidth });
  Object.defineProperty(window, 'visualViewport', { value: v, configurable: true });
  window.keyboard = (h, top) => { keys = h; v.offsetTop = top || 0; v.dispatchEvent(new Event('resize')); }; })()"""
BOX = "e => { const r = e.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; }"


def login(page, world, who="alice", room="Lab"):
    page.goto("https://localhost:%d/" % world.port)
    page.fill("#login-username", who)
    page.fill("#login-password", "password123")
    page.click("#login-button")
    page.wait_for_selector("#chat:not([hidden])")
    page.wait_for_selector(".pm-section", state="attached")
    page.wait_for_function("document.getElementById('group').textContent && !document.getElementById('send-button').disabled")
    if room:
        page.wait_for_selector('.group-item[data-slug="%s"]' % room.lower(), state="attached")


def open_room(page, slug):
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    page.tap('.group-item[data-slug="%s"]' % slug)
    page.wait_for_function("s => document.getElementById('group').textContent.toLowerCase() === s && !document.getElementById('send-button').disabled", arg=slug)
    page.wait_for_timeout(350)


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / (name + ".png")))


def wide(page):
    """What sticks out at the side, or can be scrolled sideways"""
    return page.evaluate("""() => { const bad = [], w = innerWidth;
      for (const e of [document.documentElement, document.body, ...document.querySelectorAll('#messages, #messages *, #send, .app-header')]) {
        const r = e.getBoundingClientRect();
        if (e.closest('#groups-panel') || !r.width) continue;
        if (r.right > w + 1 || r.left < -1) bad.push((e.id || e.className || e.tagName) + ' ' + Math.round(r.right));
        else if (e.scrollWidth > e.clientWidth + 1 && ['auto', 'scroll'].includes(getComputedStyle(e).overflowX)) bad.push('scrolls ' + (e.id || e.className || e.tagName));
      }
      return bad.slice(0, 5); }""")


def last_seen(page):
    return page.evaluate("""() => { const m = document.getElementById('messages'), l = m.querySelector('.message:last-child').getBoundingClientRect(), b = m.getBoundingClientRect();
      return l.bottom <= b.bottom + 1 && l.bottom > b.top; }""")


def phone(world, kind, apple, browser, name, device, side):
    def ok(label, condition, detail=""):
        expect("%s: %s" % (name, label), condition, detail)
    context = browser.new_context(**{**device, "ignore_https_errors": True, "service_workers": "block"})
    if kind == "chromium":
        context.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://localhost:%d" % world.port)
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    if apple:
        page.add_init_script(KEYBOARD)
    page.add_init_script("window.copied = []; document.addEventListener('copy', () => copied.push(String(document.activeElement.value)));")
    page.goto("https://localhost:%d/" % world.port)
    page.wait_for_selector("#auth:not([hidden])")
    ok("signing in: nothing sticks out, no room is named", not wide(page) and not page.is_visible("#group") and not page.is_visible("#nav-toggle"), wide(page))
    shot(page, name + "-0-login")
    login(page, world)
    w, h = page.evaluate("[innerWidth, innerHeight]")

    # 1, 6: the drawer and the header
    panel = page.locator("#groups-panel")
    ok("the drawer is closed at first and cannot be reached", not panel.is_visible() and page.evaluate("getComputedStyle(document.getElementById('groups-panel')).visibility") == "hidden")
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    inside = page.evaluate("""() => ['group-list', 'pm-section', 'pm-new', 'agents-panel', 'user', 'logout'].filter(i => !document.getElementById('groups-panel').contains(document.getElementById(i)))""")
    ok("groups, private messages, agents and account are in it", panel.is_visible() and not inside and page.locator("#logout").is_visible(), inside)
    left, top, right, bottom = page.eval_on_selector("#groups-panel", BOX)
    ok("it is as high as the screen and leaves some of the page", top <= 0 and bottom >= h - 1 and right < w * .9, (left, top, right, bottom))
    shot(page, name + "-1-drawer")
    page.evaluate("loadGroups(0, { preserveSelection: true })")
    page.wait_for_timeout(300)
    ok("loading the groups again does not close it", panel.is_visible())
    page.touchscreen.tap(w - 12, h / 2)
    page.wait_for_timeout(300)
    ok("a tap beside it closes it", not panel.is_visible())
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    ok("so does Escape", not panel.is_visible())
    open_room(page, "lab")
    ok("choosing a room closes it, and the header names the room", not panel.is_visible() and page.inner_text("#group") == "Lab" and page.is_visible("#group"))
    header = page.eval_on_selector(".app-header", BOX)
    ok("the header is one low line", header[3] - header[1] <= 48, header)

    # 2: the conversation
    m = page.eval_on_selector("#messages", BOX)
    share = (m[3] - m[1]) * (m[2] - m[0]) / (w * h)
    ok("the conversation has %d%% of the screen: all but %d dots of its height" % (round(share * 100), h - m[3] + m[1]), h - m[3] + m[1] <= 106 and m[2] - m[0] >= w - 1, (m, h))
    ok("it begins at its end", last_seen(page))
    shot(page, name + "-2-room")

    # 3: one line above each message
    rows = page.evaluate("""() => [...document.querySelectorAll('.message')].map(e => { const q = c => e.querySelector(c).getBoundingClientRect(), a = q('.author'), t = q('.time'), n = q('.message-id'), x = q('.text');
      const mid = r => (r.top + r.bottom) / 2; return [Math.max(mid(a), mid(t), mid(n)) - Math.min(mid(a), mid(t), mid(n)), x.top - Math.max(a.bottom, t.bottom), x.left - a.left, x.width / e.clientWidth, n.height]; })""")
    ok("name, time and number are on one line, the text is below and as wide as the screen",
       rows and all(r[0] < 3 and r[1] >= -1 and abs(r[2]) < 2 and r[3] > .9 and r[4] >= 28 for r in rows), rows[:3])
    number = page.locator(".message-id").last
    said = number.inner_text()
    number.tap()
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Copied')")
    copied = page.evaluate("navigator.clipboard.readText()") if kind == "chromium" else said
    ok("a tap copies the number", copied == said and page.inner_text("#status") == "Copied " + said, (copied, said))

    # 7: long messages
    ok("long messages wrap: nothing sticks out, nothing scrolls sideways", not wide(page), wide(page))

    # 4: the box
    one = page.eval_on_selector("#text", "e => e.offsetHeight")
    page.fill("#text", "one\ntwo\nthree\nfour")
    four = page.eval_on_selector("#text", "e => e.offsetHeight")
    page.fill("#text", "\n".join("line %d" % i for i in range(40)))
    most = page.eval_on_selector("#text", "e => e.offsetHeight")
    ok("the box has one line, grows, and stops growing", one <= 48 and four > one + 30 and most <= h * .36 + 2 and last_seen(page), (one, four, most, h))
    shot(page, name + "-3-long-draft")
    page.fill("#text", "")
    ok("and is low again when empty", page.eval_on_selector("#text", "e => e.offsetHeight") == one)

    # 5: the picture
    a, s, t = (page.eval_on_selector(q, BOX) for q in (".attach", "#send-button", "#text"))
    ok("the paper clip is between the box and Send, on one line", t[2] <= a[0] and a[2] <= s[0] and abs(a[3] - s[3]) < 2 and abs(a[3] - t[3]) < 2 and a[2] - a[0] <= 48, (t, a, s))
    picture = {"name": "a picture with a rather long name for a phone.png", "mimeType": "image/png", "buffer": PICTURE}
    page.set_input_files("#image", picture)
    ok("the chosen picture is named, and fits", page.is_visible("#attach-chosen") and "KB" in page.inner_text("#attach-name") and not wide(page), wide(page))
    page.tap("#attach-remove")
    ok("it can be taken back", not page.is_visible("#attach-chosen") and page.evaluate("document.getElementById('image').files.length") == 0)

    # 8: replies, with the keyboard
    before = page.evaluate("Math.max(...byId.keys())")
    target = page.locator(".message").last
    author = target.locator(".author").inner_text()
    target.locator(".reply-action").tap()
    ok("a reply names whom it answers, and the box is ready", page.is_visible("#reply-banner") and author in page.inner_text("#reply-banner-text") and page.evaluate("document.activeElement.id") == "text")
    if not apple:
        page.set_viewport_size({"width": w, "height": h - (170 if side else 300)})
    else:
        page.evaluate("([h, t]) => keyboard(h, t)", [170 if side else 330, 0 if side else 40])
    page.wait_for_timeout(200)
    room = page.evaluate("[visualViewport.height, visualViewport.offsetTop]")
    s, m, t = (page.eval_on_selector(q, BOX) for q in ("#send", "#messages", "#text"))
    ok("with the keyboard, the box is above it and the last message is seen", s[3] <= sum(room) + 1 and t[1] >= room[1] and m[3] - m[1] >= 40 and last_seen(page), (room, s, m))
    shot(page, name + "-4-keyboard")
    page.fill("#text", "An answer from %s" % name)
    page.tap("#send-button")
    page.wait_for_function("n => Math.max(...byId.keys()) > n && !document.getElementById('send-button').disabled", arg=before)
    if not apple:
        page.set_viewport_size({"width": w, "height": h})
    else:
        page.evaluate("keyboard(0, 0)")
    page.wait_for_timeout(250)
    ok("the answer is sent, shown with what it answers, and the box is empty and low",
       page.locator(".message").last.locator(".reply-quote").count() == 1 and page.input_value("#text") == "" and page.eval_on_selector("#text", "e => e.offsetHeight") == one and not page.is_visible("#reply-banner") and last_seen(page))
    page.locator(".message").last.locator(".reply-quote").tap()
    page.wait_for_timeout(700)
    ok("a tap on the quotation goes to the message", page.evaluate("id => { const r = document.querySelector('[data-id=\"' + id + '\"]').getBoundingClientRect(), b = document.getElementById('messages').getBoundingClientRect(); return r.bottom > b.top && r.top < b.bottom; }", before))

    # 8: scrolling, older and new messages
    page.evaluate("messagesEl.scrollTop = 0")
    page.wait_for_selector("#older", state="visible")
    first = page.evaluate("Math.min(...byId.keys())")
    count = page.evaluate("byId.size")
    where = page.evaluate("id => document.querySelector('[data-id=\"' + id + '\"]').getBoundingClientRect().top", first)
    page.tap("#older")
    page.wait_for_function("n => byId.size > n && !document.getElementById('send-button').disabled", arg=count)
    page.wait_for_timeout(150)
    now = page.evaluate("id => document.querySelector('[data-id=\"' + id + '\"]').getBoundingClientRect().top", first)
    ok("older messages come above, and what was read stays where it was", abs(now - where) < 40, (where, now))
    top = page.evaluate("messagesEl.scrollTop = Math.round(messagesEl.scrollHeight / 3)")
    page.wait_for_timeout(100)
    top = page.evaluate("messagesEl.scrollTop")
    world.carol.post("/api/messages", {"group": "lab", "text": "News for %s" % name})
    page.wait_for_selector("#newer", state="visible", timeout=9000)
    ok("news does not move what is being read, and is announced", page.evaluate("messagesEl.scrollTop") == top and page.inner_text("#newer").startswith("1 new message"), page.inner_text("#newer"))
    shot(page, name + "-5-news")
    page.tap("#newer")
    page.wait_for_timeout(300)
    ok("a tap goes to it", last_seen(page) and not page.is_visible("#newer") and "News for" in page.locator(".message").last.inner_text())
    world.carol.post("/api/messages", {"group": "lab", "text": "More news for %s" % name})
    page.wait_for_function("t => document.querySelector('.message:last-child .text').textContent === t", arg="More news for %s" % name, timeout=9000)
    page.wait_for_timeout(100)
    ok("at the end, new messages come into view by themselves", last_seen(page) and not page.is_visible("#newer"))

    # 8: the phone is turned
    page.set_viewport_size({"width": h, "height": w})
    page.wait_for_timeout(300)
    ok("turned: nothing sticks out, the last message is still seen", not wide(page) and last_seen(page) and page.is_visible("#nav-toggle"), wide(page))
    page.set_viewport_size({"width": w, "height": h})
    page.wait_for_timeout(300)

    # A picture goes, and a private conversation
    page.set_input_files("#image", picture)
    page.tap("#send-button")
    page.wait_for_selector(".message:last-child img", timeout=15000)
    page.wait_for_timeout(500)
    ok("a picture is sent and seen to its end", last_seen(page) and not wide(page) and not page.is_visible("#attach-chosen"), wide(page))
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    page.tap("#pm-new")
    page.fill("#pm-new-username", "bob")
    page.tap("#pm-new-form button")
    page.wait_for_function("document.getElementById('group').textContent === 'Bob'")
    try:
        page.wait_for_selector("#groups-panel", state="hidden", timeout=5000)
    except Exception:
        pass
    ok("a private conversation opens from the drawer, and closes it", not panel.is_visible())
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    page.tap("#logout")
    page.wait_for_selector("#auth:not([hidden])")
    ok("logging out works from the drawer, and closes it", page.is_visible("#login-button") and not page.evaluate("document.body.classList.contains('nav-open')"))
    ok("no error in the page", not errors, errors)
    context.close()


def manage(world, browser, device):
    """An administrator's tools on a phone"""
    context = browser.new_context(**{**device, "ignore_https_errors": True, "service_workers": "block"})
    page = context.new_page()
    login(page, world, "carol")
    open_room(page, "lab")
    page.tap("#nav-toggle")
    page.wait_for_timeout(300)
    page.tap("#group-manage")
    page.wait_for_selector("#admin-panel:not([hidden])")
    page.wait_for_timeout(500)
    shot(page, "admin")
    out = []
    for tab in ("groups", "members", "users", "invites"):
        page.tap("#admin-tab-" + tab)
        page.wait_for_timeout(150)
        out += page.evaluate("[...document.querySelectorAll('.admin-card *')].filter(e => e.getBoundingClientRect().right > innerWidth + 1).map(e => e.id || e.className)")
    expect("management opens from the drawer, and all four parts fit", page.locator("#groups-panel").is_visible() is False and not out, out[:5])
    page.tap("#admin-close")
    expect("and closes", not page.is_visible("#admin-panel"))
    context.close()


def desktop(world, browser):
    """A wide screen: each element where it was, with the same look, as with the version before.  The rows of messages have
    a number and a copy button since; copy_message.py looks at them."""
    old = {f: subprocess.run(["git", "show", "%s:%s%s" % (BASE, WEB, f)], cwd=ROOT, capture_output=True, check=True).stdout.decode() for f in ("app.css", "app-admin.js")}
    seen = {}
    for width, height in ((1280, 800), (900, 700), (1000, 450)):
        for version in ("before", "now"):
            context = browser.new_context(viewport={"width": width, "height": height}, ignore_https_errors=True, service_workers="block")
            page = context.new_page()
            if version == "before":
                page.route("**/app.css", lambda r: r.fulfill(body=old["app.css"], content_type="text/css"))
                page.route("**/app-admin.js", lambda r: r.fulfill(body=old["app-admin.js"], content_type="text/javascript"))
            login(page, world, "carol")
            # Newer than the version before: the source link, and the agents in the side panel instead of above the room.
            page.add_style_tag(content=".source-link, #agents-line, #agents-panel { display: none !important }")
            page.wait_for_function("groups.length > 1 && pmLoaded")
            page.wait_for_timeout(400)
            page.click('.group-item[data-slug="lab"]')
            try:
                page.wait_for_function("document.getElementById('group').textContent === 'Lab' && !document.getElementById('send-button').disabled", timeout=8000)
            except Exception:
                shot(page, "desktop-stuck")
                raise SystemExit("stuck: %s %s %s" % (width, version, page.inner_text("body")[:500]))
            page.wait_for_selector("#agents-line:not([hidden]), #agents-panel:not([hidden])", state="attached")
            page.fill("#text", "one\ntwo\nthree")
            page.locator(".reply-action").last.click()
            page.evaluate("stopPolling = true; clearTimeout(pollTimer); status('', null)")
            page.wait_for_timeout(300)
            seen[version] = page.evaluate("""() => [...document.querySelectorAll('body *')].filter(e => !e.closest('#messages') && e.getClientRects().length && !['SCRIPT'].includes(e.tagName)).map(e => {
              const r = e.getBoundingClientRect(), c = getComputedStyle(e);
              return [e.tagName, e.id, e.className.replace ? e.className.replace(/ ?(minor|off|at-top)/g, '') : '', Math.round(r.left * 4), Math.round(r.top * 4), Math.round(r.width * 4), Math.round(r.height * 4), c.color, c.backgroundColor, c.fontSize].join(' '); })""")
            page.mouse.move(1, 1)
            seen[version + " picture"] = page.screenshot(animations="disabled", caret="hide", mask=[page.locator("#messages")])
            shot(page, "desktop-%d-%s" % (width, version))
            context.close()
        first = next((p for p in zip(seen["before"], seen["now"]) if p[0] != p[1]), None)
        expect("%d x %d: all %d elements are where they were" % (width, height, len(seen["before"])), seen["before"] == seen["now"] and len(seen["now"]) > 40, (len(seen["before"]), len(seen["now"]), first))
        expect("%d x %d: the picture is the same, dot by dot" % (width, height), seen["before picture"] == seen["now picture"])


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit("stopped"))       # so that the server ends too
    world = World(int(os.environ.get("PORT", "8671")))
    try:
        world.people()
        world.agent("agent-one", ["lab"]).call("join_room", room="lab")
        agent = world.agent("agent-two-with-a-long-name", ["lab"])
        agent.call("join_room", room="lab")
        for i in range(14):
            (world.alice if i % 2 else world.carol).post("/api/messages", {"group": "lab", "text": "Message %d, an ordinary one." % i})
        for i, text in enumerate(LONG):
            world.db("UPDATE agent_tokens SET window_start=0")
            done, why = agent.call("send_message", room="lab", text=text[:1000])
            if not done:
                raise SystemExit("not posted: %s" % (why,))
        want = os.environ.get("ONLY", "")
        with sync_playwright() as p:
            apple = "webkit"
            try:
                p.webkit.launch().close()
            except Exception:
                apple = "chromium"
                print("NOTE: WebKit does not start here; the iPhone's sizes and keyboard are tried in Chromium")
            for kind, label, model in ((apple, "iphone", "iPhone 13"), (apple, "iphone-se", "iPhone SE"), ("chromium", "android", "Pixel 7"), ("firefox", "firefox", "Pixel 7")):
                for side in (False, True):
                    name = label + ("-side" if side else "")
                    if want and want != name:
                        continue
                    browser = getattr(p, kind).launch()
                    try:
                        device = dict(p.devices[model + (" landscape" if side else "")])
                        device.pop("default_browser_type", None)
                        if kind == "firefox":                       # it cannot play a phone, only its size
                            device.pop("is_mobile")
                            device.pop("user_agent")
                        phone(world, kind, label.startswith("iphone"), browser, name, device, side)
                    except Exception as e:
                        expect("%s went to its end" % name, False, str(e)[:900])
                    browser.close()
            if want in ("", "rest"):
                browser = getattr(p, apple).launch()
                manage(world, browser, p.devices["iPhone 13"])
                browser.close()
                browser = p.chromium.launch()
                desktop(world, browser)
                browser.close()
    finally:
        world.close()
    print("PASS" if not FAILS else "%d FAILED" % len(FAILS))
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
