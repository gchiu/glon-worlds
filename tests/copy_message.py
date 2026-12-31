"""The number of each message and the copy button, on a desktop, on phones and in the installed app.

    python3 tests/copy_message.py [desktop|phone|app] [--shots DIRECTORY]

Needs the Python package playwright with Chromium, and tries Firefox and WebKit if they are there.
app: needs CADDY_BIN, and PWA=FOLDER with the sw.js, manifest.webmanifest and icons of an installation, and
perhaps OLD=FOLDER with its earlier page: the app is installed with that, and then gets this one.
"""
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

from mobile import PICTURE, login, open_room, wide
from worlds import FAILS, ROOT, World, expect

SHOTS = pathlib.Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
TEXTS = {
    "one line": "Just a line.",
    "paragraphs": "First paragraph,\nwith a line break.\n\nSecond paragraph.\n\n\nThird, after two empty lines.",
    "code": "Run this:\n\n```python\ndef f(x):\n\tif x < 1 and \"a\" != 'b':\n        return x  # two kinds of space\n\n    return -x\n```\n\nand `inline` too.",
    "addresses": "See https://example.com/a/b?x=1&y=%20z#part and [the report](https://example.com/report_(1).md).",
    "Markdown": "# Title\n\n- **bold** item\n  1. inner *item*\n\n> quoted\n\n| a | b |\n|---|---|\n| 1 | 2 |",
    "markup": "<script>window.bad = 1</script><img src=x onerror=\"window.bad = 2\"> &amp; &lt;b&gt;",
    "letters": "M\u0101ori k\u014drero, \u4e2d\u6587, \U0001f469\u200d\U0001f52c, e\u0301, \u05e9\u05dc\u05d5\u05dd",
}
ROW = """id => { const e = document.querySelector('[data-id="' + id + '"]'), q = c => { const x = e.querySelector(c); if (!x) return null; const r = x.getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom]; };
  return { row: [e.getBoundingClientRect().top, e.getBoundingClientRect().bottom], time: q('.time'), author: q('.author'), number: q('.message-id'), text: q('.text'), copy: q('.copy-action'), reply: q('.reply-action') }; }"""


def shot(page, name):
    if SHOTS:
        SHOTS.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(SHOTS / (name + ".png")))


def fill(world):
    """Messages with what is hard to copy: {what: id}"""
    ids = {}
    for what, text in TEXTS.items():
        ids[what] = world.alice.post("/api/messages", {"group": "lab", "text": text})[1]["id"]
    agent = world.agent("agent-worker-with-a-long-name", ["lab"]); agent.call("join_room", room="lab"); agent.call("send_message", room="lab", text="From an agent with a long name.")
    ids["an answer"] = world.alice.post("/api/messages", {"group": "lab", "text": "The answer only.", "reply_to": ids["paragraphs"]})[1]["id"]
    return ids


WANT = {**TEXTS, "an answer": "The answer only."}


def copying(page, ids, label, press, clipboard):
    """Every message, with the real clipboard where the browser lets us read it, or else what the page gave to it"""
    if not clipboard:
        page.evaluate("""() => { window.given = null; const c = { writeText: async t => { window.given = t; } };
          Object.defineProperty(navigator, 'clipboard', { value: c, configurable: true }); }""")
    read = lambda: page.evaluate("navigator.clipboard.readText()" if clipboard else "window.given")
    wrong = []
    for what, number in ids.items():
        page.evaluate("status('', null)")
        button = page.locator('[data-id="%d"] .copy-action' % number)
        press(button)
        page.wait_for_function("n => document.getElementById('status').textContent === 'Copied message #' + n", arg=number, timeout=4000)
        got = read()
        if got != WANT[what] or not button.evaluate("b => b.classList.contains('copied')"):
            wrong.append((what, got))
    expect("%s: each message is copied exactly as it was written, and the page says so" % label, not wrong, wrong)
    shot(page, label.replace(" ", "-") + "-copied")
    page.wait_for_timeout(1700)
    expect("%s: the tick goes away again" % label, not page.locator(".copy-action.copied").count())
    expect("%s: nothing in a message ran" % label, page.evaluate("window.bad") is None)


def older_way(page, ids, label, press):
    """Without the clipboard of today, and when it refuses"""
    for how in ("undefined", "{ writeText: async () => { throw new Error('no'); } }"):
        page.evaluate("Object.defineProperty(navigator, 'clipboard', { value: %s, configurable: true }); window.copied = []; if (!window.listens) { window.listens = 1; document.addEventListener('copy', () => copied.push(document.activeElement.value)); }" % how)
        page.evaluate("status('', null)")
        button = page.locator('[data-id="%d"] .copy-action' % ids["code"])
        press(button)
        page.wait_for_function("document.getElementById('status').textContent.startsWith('Co')")
        expect("%s: the older way copies too (clipboard %s)" % (label, "missing" if how == "undefined" else "refused"), page.evaluate("copied") == [TEXTS["code"]] and page.inner_text("#status").startswith("Copied"), page.evaluate("copied"))
        expect("%s: and leaves nothing behind, with the focus where it was" % label, not page.locator("body > textarea").count() and page.evaluate("document.activeElement.className").startswith("copy-action"), page.evaluate("document.activeElement.outerHTML")[:90])
    page.wait_for_timeout(1700)
    page.evaluate("document.execCommand = () => false")
    page.evaluate("status('', null)")
    page.locator('[data-id="%d"] .copy-action' % ids["code"]).click()
    page.wait_for_function("document.getElementById('status').textContent.startsWith('Could not copy')")
    expect("%s: if nothing works, it says so, and shows no tick" % label, page.get_attribute("#status", "data-kind") == "error" and not page.locator(".copy-action.copied").count(),
           (page.inner_text("#status"), page.get_attribute("#status", "data-kind"), page.locator(".copy-action.copied").count()))


def controls(page, ids, label, least):
    rows = {what: page.evaluate(ROW, n) for what, n in ids.items()}
    small = {what: [round(c[2] - c[0]) for c in (r["number"], r["copy"], r["reply"])] + [round(c[3] - c[1]) for c in (r["number"], r["copy"], r["reply"])] for what, r in rows.items()
             if min(r["copy"][2] - r["copy"][0], r["reply"][2] - r["reply"][0], *(c[3] - c[1] for c in (r["number"], r["copy"], r["reply"]))) < least}
    expect("%s: the controls are at least %d dots high and wide" % (label, least), not small, small)
    apart = [w for w, r in rows.items() if r["copy"][2] > r["reply"][0] + 1 or r["number"][2] > r["copy"][0] + 1]
    expect("%s: and do not lie over each other" % label, not apart, rows[apart[0]] if apart else "")
    names = page.evaluate("ids => ids.map(i => [...document.querySelectorAll('[data-id=\"' + i + '\"] > button')].map(b => [b.getAttribute('aria-label'), b.type, b.tabIndex, getComputedStyle(b).opacity, getComputedStyle(b).visibility]))", list(ids.values()))
    expect("%s: seen without a mouse, with a name for screen readers, in the order of reading" % label,
           all([b[0] for b in row] == ["Copy message number %d" % n, "Copy the text of message %d" % n, "Reply to alice"] and all(b[1:] == ["button", 0, "1", "visible"] for b in row) for n, row in zip(ids.values(), names)), names[0])
    return rows


def contrast(page, selector):
    return page.evaluate("""s => { const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; };
      const rgb = t => t.match(/[\\d.]+/g).map(Number); let e = document.querySelector(s), back = e; const front = rgb(getComputedStyle(e).color).slice(0, 3);
      while (back && (rgb(getComputedStyle(back).backgroundColor)[3] ?? 1) === 0) back = back.parentElement;
      const a = lum(front), b = lum(rgb(getComputedStyle(back || document.body).backgroundColor).slice(0, 3)); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }""", selector)


def go(page, ids):
    """Choose the room by mouse, when the lists are there: the page loads them again after signing in"""
    page.wait_for_function("groups.length > 1 && pmLoaded"); page.wait_for_timeout(400)
    page.click('.group-item[data-slug="lab"]'); page.wait_for_selector('[data-id="%d"]' % ids["an answer"])


def replying(page, ids, label, press):
    press(page.locator('[data-id="%d"] .reply-action' % ids["one line"]))
    expect("%s: reply works as before" % label, page.is_visible("#reply-banner") and "Just a line." in page.inner_text("#reply-banner-text") and page.evaluate("replyTarget.id") == ids["one line"])
    page.evaluate("clearReply()")


def old_page(context, folder):
    for file, kind in (("app.css", "text/css"), ("app-admin.js", "text/javascript")):
        answer = {"body": (pathlib.Path(folder) / file).read_text(), "content_type": kind}
        context.route("**/" + file, (lambda answer: lambda route: route.fulfill(**answer))(answer))


def desktop(world, p, ids):
    drawn = "() => [...document.querySelectorAll('.message .text')].map(e => e.innerHTML)"
    for kind in ("chromium", "firefox", "webkit"):
        try:
            browser = getattr(p, kind).launch()
        except Exception:
            print("NOTE: %s is not here" % kind); continue
        for width in (1280, 800):
            label = "desktop %s %d" % (kind, width)
            context = browser.new_context(viewport={"width": width, "height": 800}, ignore_https_errors=True, service_workers="block")
            if kind == "chromium":
                context.grant_permissions(["clipboard-read", "clipboard-write"])
            page = context.new_page(); errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
            login(page, world); go(page, ids)
            page.mouse.move(1, 1)
            rows = controls(page, ids, label, 24)
            middle = lambda r: (r[1] + r[3]) / 2
            r = rows["one line"]
            expect("%s: time, name and #number stand side by side, then the text" % label, r["time"][2] <= r["author"][0] and r["author"][2] <= r["number"][0] and r["number"][2] <= r["text"][0]
                   and max(map(middle, (r["time"], r["author"], r["number"]))) - min(map(middle, (r["time"], r["author"], r["number"]))) < 3 and page.inner_text('[data-id="%d"] .message-id' % ids["one line"]) == "#%d" % ids["one line"], r)
            expect("%s: a message of one line is still one low line" % label, r["row"][1] - r["row"][0] <= 26, r["row"])
            expect("%s: nothing sticks out" % label, not wide(page), wide(page))
            over = page.evaluate("[...document.querySelectorAll('.message .time')].filter(e => e.scrollWidth > e.clientWidth + 1).length")
            expect("%s: the time does not run into the name, also with AM and PM" % label, not over, over)
            if width == 1280:
                shot(page, "desktop-%s" % kind)
                ratio = min(contrast(page, s) for s in (".message-id", ".copy-action", ".reply-action"))
                expect("%s: the controls are strong enough to be seen (%.1f : 1)" % (label, ratio), ratio >= 4.5)
                copying(page, ids, label, lambda b: b.click(), kind == "chromium")
                page.locator('[data-id="%d"] .copy-action' % ids["one line"]).focus()
                page.evaluate("status('', null)"); page.keyboard.press("Enter")
                page.wait_for_function("document.getElementById('status').textContent.startsWith('Copied message')")
                expect("%s: works from the keyboard, and the status is read aloud" % label, page.evaluate("(e => e.getAttribute('role') === 'status' || !!e.getAttribute('aria-live'))(document.getElementById('status'))"))
                page.locator('[data-id="%d"] .message-id' % ids["one line"]).click()
                page.wait_for_function("n => document.getElementById('status').textContent === 'Copied #' + n", arg=ids["one line"])
                replying(page, ids, label, lambda b: b.click())
                older_way(page, ids, label, lambda b: b.click())
                now = page.evaluate(drawn)
            expect("%s: no error in the page" % label, not errors, errors)
            context.close()
            if width == 1280 and os.environ.get("OLD"):
                context = browser.new_context(viewport={"width": width, "height": 800}, ignore_https_errors=True, service_workers="block"); old_page(context, os.environ["OLD"])
                page = context.new_page(); login(page, world); go(page, ids)
                before = page.evaluate(drawn)
                expect("%s: the text of all %d messages is drawn as before" % (label, len(now)), before == now and len(now) >= len(ids) and not page.locator(".copy-action").count())
                shot(page, "desktop-%s-before" % kind); context.close()
        browser.close()


def phone(world, p, ids):
    for kind, model in (("chromium", "Pixel 7"), ("chromium", "Galaxy S9+"), ("webkit", "iPhone 13"), ("webkit", "iPhone SE")):
        try:
            browser = getattr(p, kind).launch()
        except Exception:
            print("NOTE: %s is not here" % kind); continue
        label = model
        context = browser.new_context(**{**{k: v for k, v in p.devices[model].items() if k != "default_browser_type"}, "ignore_https_errors": True, "service_workers": "block"})
        if kind == "chromium":
            context.grant_permissions(["clipboard-read", "clipboard-write"])
        page = context.new_page(); errors = []; page.on("pageerror", lambda e: errors.append(str(e)))
        login(page, world); open_room(page, "lab"); page.wait_for_selector('[data-id="%d"]' % ids["an answer"])
        rows = controls(page, ids, label, 30)
        head = max(r["text"][1] - r["row"][0] for r in rows.values())
        expect("%s: name, time, number, copy and reply share one low line above the text" % label, all(max(r[c][3] for c in ("copy", "reply", "number")) <= r["text"][1] + 5 and r["author"][2] <= r["time"][0] and r["time"][2] <= r["number"][0] for r in rows.values()) and head <= 36, head)
        expect("%s: a heading in a message is seen, the name of the site is not" % label, page.is_visible('[data-id="%d"] .md h1' % ids["Markdown"]) and not page.is_visible(".app-header h1"))
        over = page.evaluate("""() => [...document.querySelectorAll('.message')].filter(e => { const x = ['.author', '.time', '.message-id', '.copy-action', '.reply-action'].map(c => e.querySelector(c).getBoundingClientRect());
          return x.slice(1).some((r, i) => r.left < x[i].right - 1) || x[0].width < 30; }).map(e => e.innerText.slice(0, 60))""")
        expect("%s: a long name gives way, and nothing lies over anything" % label, not over, over)
        expect("%s: nothing sticks out" % label, not wide(page), wide(page))
        shot(page, "phone-" + model.replace(" ", "-"))
        copying(page, ids, label, lambda b: b.tap(), kind == "chromium")
        expect("%s: the confirmation is seen, above the messages" % label, page.evaluate("copyShown = null; status('Copied message #1', 'success'); (r => r.width > 100 && r.height > 15 && r.top >= 0 && r.bottom < innerHeight / 3)(document.getElementById('status').getBoundingClientRect())"))
        replying(page, ids, label, lambda b: b.tap())
        older_way(page, ids, label, lambda b: b.tap())
        expect("%s: no error in the page" % label, not errors, errors)
        browser.close()


def patient(page):
    """The policy of the site forbids the way Playwright waits for something; ask again and again instead"""
    def wait(what, arg=None, timeout=15000):
        end = time.monotonic() + timeout / 1000
        while not page.evaluate(what, arg):
            if time.monotonic() > end:
                raise TimeoutError(what)
            page.wait_for_timeout(60)
    page.wait_for_function = wait


def app(world, p, ids):
    """Installed: the real service worker and manifest, behind Caddy with the headers of an installation"""
    caddy, pwa, old = os.environ.get("CADDY_BIN"), os.environ.get("PWA"), os.environ.get("OLD")
    if not caddy or not pwa:
        print("skipped  the installed app: needs CADDY_BIN and PWA"); return
    import base64, hashlib
    base = pathlib.Path(tempfile.mkdtemp(prefix="gw-app-")); site = base / "site"; port = world.port + 50
    shutil.copytree(pwa, site)
    def put(folder, version):
        for f in ("index.html", "app.css", "app-admin.js"):
            shutil.copyfile(pathlib.Path(folder) / f, site / f)
        text = (pathlib.Path(pwa) / "sw.js").read_text()
        (site / "sw.js").write_text(re.sub(r'CACHE_VERSION = "[^"]+"', 'CACHE_VERSION = "%s"' % version, text))
    put(old or ROOT / "web", "test-old")
    page_script = lambda f: re.findall(r"<script>(.*?)</script>", (f / "index.html").read_text(), re.S)
    hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() for s in page_script(site))
    (base / "Caddyfile").write_text("""{
	admin off
	auto_https off
}
https://localhost:%d {
	tls %s %s
	header Content-Security-Policy "default-src 'none'; script-src 'self' %s; style-src 'self'; img-src 'self' data:; connect-src 'self'; manifest-src 'self'; worker-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
	header Permissions-Policy "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
	@files path / /index.html /app.css /app-admin.js /sw.js /manifest.webmanifest /icons/*
	handle @files {
		root * %s
		file_server
		header Cache-Control "no-cache"
	}
	handle {
		reverse_proxy https://127.0.0.1:%d {
			transport http {
				tls_insecure_skip_verify
			}
		}
	}
}
""" % (port, ROOT / "tests/.cert/server.pem", ROOT / "tests/.cert/server.pem", hashes, site, world.port))
    proxy = subprocess.Popen([caddy, "run", "--config", str(base / "Caddyfile"), "--adapter", "caddyfile"], env={**os.environ, "XDG_DATA_HOME": str(base), "XDG_CONFIG_HOME": str(base)}, stdout=open(base / "log", "w"), stderr=subprocess.STDOUT)
    world_port = world.port
    try:
        time.sleep(1)
        for label, device in (("app on a desktop", {"viewport": {"width": 1280, "height": 800}}), ("app on Android", {k: v for k, v in p.devices["Pixel 7"].items() if k != "default_browser_type"})):
            put(old or ROOT / "web", "test-old")
            context = p.chromium.launch_persistent_context(str(base / label.replace(" ", "-")), **device, channel="chromium", ignore_https_errors=True, args=["--ignore-certificate-errors"])
            context.grant_permissions(["clipboard-read", "clipboard-write"], origin="https://localhost:%d" % port)
            page = context.pages[0] if context.pages else context.new_page(); refused = []
            page.on("console", lambda m: refused.append(m.text) if "Content Security Policy" in m.text or "Content-Security-Policy" in m.text else None)
            patient(page); session = context.new_cdp_session(page)
            world.port = port; login(page, world); world.port = world_port
            page.wait_for_function("navigator.serviceWorker.controller !== null", timeout=15000)
            errors = [e["errorId"] for e in session.send("Page.getInstallabilityErrors")["installabilityErrors"] if e["errorId"] != "in-incognito"]
            expect("%s: the browser would install it" % label, not errors, errors)
            keys, address = page.evaluate("caches.keys()"), "https://localhost:%d/" % port
            session.send("PWA.install", {"manifestId": address, "installUrlOrBundleUrl": address})
            with context.expect_page() as opened:                # the installed app, in a window of its own; it is signed in already
                session.send("PWA.launch", {"manifestId": address})
            page.close(); page = opened.value; patient(page)
            page.on("console", lambda m: refused.append(m.text) if "Content Security Policy" in m.text else None)
            page.wait_for_selector("#chat:not([hidden])")
            tap = "Android" in label
            choose = (lambda: (page.wait_for_function("groups.length > 1 && pmLoaded"), page.wait_for_timeout(400), open_room(page, "lab"))) if tap else (lambda: go(page, ids))
            choose(); page.wait_for_selector('[data-id="%d"]' % ids["an answer"])
            if old:
                expect("%s: installed with the earlier page, there is no copy button" % label, not page.locator(".copy-action").count() and keys == ["glon-worlds-static-test-old"], keys)
            put(ROOT / "web", "test-new")
            page.evaluate("navigator.serviceWorker.getRegistration().then(r => r.update())")
            for _ in range(60):
                page.wait_for_timeout(200)
                try:
                    if page.evaluate("caches.keys()") == ["glon-worlds-static-test-new"]:
                        break
                except Exception:
                    pass                         # the page may load itself again
            page.reload(); page.wait_for_selector("#chat:not([hidden])")
            choose(); page.wait_for_selector('[data-id="%d"] .copy-action' % ids["an answer"], timeout=8000)
            expect("%s: after the update it has the new page, from the new cache alone" % label, page.evaluate("caches.keys()") == ["glon-worlds-static-test-new"], page.evaluate("caches.keys()"))
            controls(page, ids, label, 30 if tap else 24)
            copying(page, ids, label, lambda b: b.tap() if tap else b.click(), True)
            replying(page, ids, label, lambda b: b.tap() if tap else b.click())
            expect("%s: the site's security policy refused nothing" % label, not refused, refused[:2])
            shot(page, label.replace(" ", "-"))
            context.close()
    finally:
        world.port = world_port
        proxy.terminate(); proxy.wait(10); shutil.rmtree(base)


def main():
    parts = [x for x in ("desktop", "phone", "app") if x in sys.argv] or ["desktop", "phone", "app"]
    world = World(int(os.environ.get("PORT", "8901")))
    try:
        world.people(); ids = fill(world)
        with sync_playwright() as p:
            for part in parts:
                {"desktop": desktop, "phone": phone, "app": app}[part](world, p, ids)
            if "desktop" in parts:               # a picture alone, and a room where one can only read
                browser = p.chromium.launch(); page = browser.new_context(ignore_https_errors=True, service_workers="block").new_page(); login(page, world, "carol"); go(page, ids)
                page.set_input_files("#image", {"name": "p.png", "mimeType": "image/png", "buffer": PICTURE}); page.click("#send-button"); page.wait_for_selector(".message:last-child img", timeout=15000)
                last = page.locator(".message").last
                expect("a picture without text has its number and reply, and no copy button", last.locator(".message-id").count() == 1 and last.locator(".reply-action").count() == 1 and not last.locator(".copy-action").count())
                page.evaluate("isReadOnly = () => true; render({ bottom: true })")
                expect("a room where one can only read: copy, but no reply", page.locator(".copy-action").count() >= len(ids) and not page.locator(".reply-action").count(), page.locator(".reply-action").count())
                browser.close()
    finally:
        world.close()
    print("GLON_WORLDS_COPY", "FAIL" if FAILS else "PASS")
    sys.exit(bool(FAILS))


if __name__ == "__main__":
    main()
