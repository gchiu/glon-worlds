"""The administrators' tab Agents: create, renew, disable, revoke, and the settings it gives.

    python3 tests/agents_page.py [chromium] [firefox] [pixel] [galaxy] [rest] [--shots DIRECTORY]
"""
import base64
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

from copy_message import patient
from mobile import login
from worlds import FAILS, ROOT, World, expect

SHOTS = pathlib.Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
CARDS = "Array.from(document.querySelectorAll('.agent-admin-item')).map(e => e.dataset.agent + ':' + e.dataset.state)"


def run(world, page, label, tap):
    press = lambda s: (page.locator(s).tap if tap else page.locator(s).click)()
    act = lambda what, name: press('[aria-label="%s %s"]' % (what, name))
    shot = lambda n: SHOTS and page.screenshot(path=str(SHOTS / ("agents-%s-%s.png" % (label, n))))
    works = lambda token, tool="list_rooms": world.request("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": {}}}, {"Authorization": "Bearer " + token, "MCP-Protocol-Version": "2025-11-25"})
    fits = lambda: page.evaluate("(() => { const c = document.querySelector('.admin-card'), w = document.documentElement; return c.scrollWidth <= c.clientWidth + 1 && w.scrollWidth <= w.clientWidth + 1; })()")

    def says(start, kind="success"):
        page.wait_for_function("t => document.getElementById('agent-hint').textContent.startsWith(t)", arg=start, timeout=15000)
        text = page.inner_text("#agent-hint")
        ok = page.get_attribute("#agent-hint", "data-kind") == kind and page.get_attribute("#agent-hint", "role") == "status" and page.locator("#agent-hint").evaluate(
            "e => { const r = e.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight + 1; }")
        expect("%s: says, where it is seen: %s" % (label, text), ok)

    def manage():
        if tap and not page.locator("#group-manage").is_visible():
            page.locator("#nav-toggle").tap()
        press("#group-manage"); page.wait_for_selector("#admin-panel:not([hidden])"); press("#admin-tab-agents")
        page.wait_for_function("typeof agentAdminList !== 'undefined' && agentAdminRooms.length")
        page.evaluate("loadAgentAdmin()")       # and until the list is not drawn again under the pointer
        if not page.evaluate("document.getElementById('agent-advanced').open"):
            press("#agent-advanced > summary")

    asked, wrong, dialogs = [], [], []
    page.on("request", lambda r: asked.append(r.url)); page.on("pageerror", lambda e: wrong.append(str(e))); page.on("console", lambda m: wrong.append(m.text) if "Content Security" in m.text or "Content-Security" in m.text else None)
    answer = [True]
    page.on("dialog", lambda d: (dialogs.append(d.message), d.accept() if answer[0] else d.dismiss()))
    login(page, world, "carol"); page.wait_for_function("groups.length > 1 && pmLoaded"); page.wait_for_timeout(400)
    expect("%s: the section is not loaded before it is opened" % label, not [u for u in asked if "app-agents" in u])
    manage()

    # create a worker
    worker, talker = "agent-worker-%s" % label, "agent-%s" % label
    press("#agent-create"); page.select_option("#agent-kind", "agent-worker-"); shot("form")
    expect("%s: the form fits" % label, fits())
    press("#agent-save"); says("The username needs", "error")
    page.fill("#agent-name", label); press("#agent-save"); says("Choose at least one room", "error")
    page.fill("#agent-display", "Worker <b>" + label); press('[name="agent-room"][value="lab"]')
    page.fill("#agent-days", "91"); press("#agent-save"); says("The credential ends after", "error")
    page.fill("#agent-days", "7"); press("#agent-save"); says(worker + " is created")
    first = page.input_value("#agent-token")
    row = world.db("SELECT u.display_name,t.rooms,t.scopes,t.expires_at-t.created_at FROM agent_tokens t JOIN users u ON u.id=t.user_id WHERE u.username=?", worker)
    expect("%s: the server has what was chosen" % label, row == [("Worker <b>" + label, '["lab"]', '["read","join","send"]', 7 * 86400)], row)
    expect("%s: the credential works, and is hidden on the page" % label, works(first)[0] == 200 and page.get_attribute("#agent-token", "type") == "password")
    shown = "".join(page.evaluate("Array.from(document.querySelectorAll('#agent-place option')).map(o => { const p = document.getElementById('agent-place'); p.value = o.value; p.dispatchEvent(new Event('change')); return document.getElementById('agent-made').textContent; })"))
    expect("%s: no settings hold the credential, nor does anything stored or asked" % label, first not in shown and first not in page.evaluate("JSON.stringify([{...localStorage}, {...sessionStorage}, location.href, document.title])") and not [u for u in asked if first[4:] in u])
    expect("%s: a display name is text, not markup" % label, not page.locator("#agent-list b").count())
    expect("%s: the credential's part fits" % label, fits()); page.evaluate("document.getElementById('agent-made').scrollIntoView()"); shot("credential")

    # the settings, in a shell with a home of its own
    page.select_option("#agent-place", "claude")
    with tempfile.TemporaryDirectory() as home:
        env = {"HOME": home, "PATH": home + ":" + os.environ["PATH"]}
        (pathlib.Path(home) / "claude").write_text('#!/bin/bash\necho "$GLON_WORLDS_TOKEN|$2|$*"\n'); os.chmod(home + "/claude", 0o755)
        subprocess.run(["bash", "-c", page.inner_text("#agent-store")], input=first + "\n", text=True, env=env, check=True)
        file = pathlib.Path(home) / ".config/glon-worlds" / (worker + ".token")
        expect("%s: the command stores it for the owner only" % label, file.read_text() == first and file.stat().st_mode & 0o777 == 0o600 and file.parent.stat().st_mode & 0o777 == 0o700)
        said = subprocess.run(["bash", "-c", page.inner_text("#agent-settings")], text=True, capture_output=True, env=env, check=True).stdout.strip().split("|")
        made = json.loads(pathlib.Path(said[1]).read_text())["mcpServers"]["worlds"]
        expect("%s: the settings start the program with it, and it is not in the command" % label, said[0] == first and first not in said[2] and made["url"].endswith("/mcp") and made["headers"] == {"Authorization": "Bearer ${GLON_WORLDS_TOKEN}"}, said)
    page.evaluate("Object.defineProperty(navigator, 'clipboard', { value: { writeText: async t => { window.given = t; } }, configurable: true })")
    press("#agent-token-copy"); says("Credential copied"); expect("%s: the copy is exact" % label, page.evaluate("given") == first)
    page.mouse.click(2, 300); expect("%s: a touch beside the card does not lose the credential" % label, page.input_value("#agent-token") == first)
    press("#agent-done"); says("The credential was removed", "")
    expect("%s: and then it is gone from the page" % label, first not in page.content() and page.input_value("#agent-token") == "")

    # an agent with fewer permissions; closing takes the credential away
    press("#agent-create"); page.fill("#agent-name", label); press('[name="agent-room"][value="general"]'); press('[name="agent-right"][value="send"]')
    press("#agent-save"); says(talker + " is created"); second = page.input_value("#agent-token")
    expect("%s: only the permissions that were chosen" % label, json.loads(works(second, "whoami")[1]["result"]["content"][0]["text"])["scopes"] == ["read", "join"])
    press("#admin-close"); expect("%s: closing the management removes the credential" % label, page.input_value("#agent-token") == "" and not page.locator("#agent-made").is_visible())
    manage()
    press("#agent-create"); page.fill("#agent-name", label); press('[name="agent-room"][value="lab"]'); press("#agent-save"); says(talker + " exists already", "error"); press("#agent-cancel")

    # disable, enable
    answer[0] = False; act("Disable", worker); page.wait_for_timeout(300); expect("%s: nothing happens if one says no" % label, works(first)[0] == 200 and "loses access at once" in dialogs[-1])
    answer[0] = True; act("Disable", worker); says(worker + " is disabled")
    expect("%s: disabled: no access" % label, works(first)[0] == 401 and worker + ":disabled" in page.evaluate(CARDS), page.evaluate(CARDS)); shot("list")
    act("Enable", worker); says(worker + " is enabled"); expect("%s: enabled: it works again" % label, works(first)[0] == 200 and worker + ":enabled" in page.evaluate(CARDS))

    # renew, with other rooms; keep the old one, then end both
    act("Renew", worker); expect("%s: renewing starts with the rights it has" % label, page.evaluate("[agentChosen(agentUi.rooms), agentChosen(agentUi.rights)]") == [["lab"], ["read", "join", "send"]])
    press('[name="agent-room"][value="private"]'); press("#agent-end-old"); press("#agent-save"); says("New credential for " + worker)
    third = page.input_value("#agent-token"); expect("%s: old and new work, if the old one is kept" % label, third != first and works(first)[0] == works(third)[0] == 200)
    act("Renew", worker); press("#agent-save"); page.wait_for_function("document.getElementById('agent-hint').textContent.includes('old one has ended')"); fourth = page.input_value("#agent-token")
    expect("%s: renewing ends all old ones" % label, [works(t)[0] for t in (first, third, fourth)] == [401, 401, 200])
    act("Revoke", worker); says("Revoked"); expect("%s: revoked: no access, and still in the list" % label, works(fourth)[0] == 401 and worker + ":revoked" in page.evaluate(CARDS))
    expect("%s: a revoked agent can be renewed, not revoked" % label, page.locator('[aria-label="Renew %s"]' % worker).count() == 1 and page.locator('[aria-label="Revoke %s"]' % worker).count() == 0)
    if tap:
        small = page.evaluate("Array.from(document.querySelectorAll('#admin-panel-agents button, .admin-tab')).filter(b => b.offsetParent && b.getBoundingClientRect().height < 36).map(b => b.textContent)")
        expect("%s: the buttons are high enough for a finger" % label, not small, small)
    tabs = page.evaluate("Array.from(document.querySelectorAll('.admin-tab')).map(b => { const r = b.getBoundingClientRect(); return b.scrollWidth <= b.clientWidth + 1 && r.left >= 0 && r.right <= innerWidth; })")
    expect("%s: all five tabs are seen whole" % label, tabs == [True] * 5, tabs)
    act("Renew", talker); press("#agent-save"); says("New credential for " + talker)
    page.evaluate("logoutEl.click()"); page.wait_for_selector("#auth:not([hidden])")
    expect("%s: signing out removes the credential" % label, page.input_value("#agent-token") == "" and not page.locator("#admin-panel").is_visible())
    expect("%s: no error in the page" % label, not wrong, wrong)


def main():
    world = World(int(os.environ.get("PORT", 8695)))
    SHOTS and SHOTS.mkdir(parents=True, exist_ok=True)
    devices = {"chromium": ("chromium", None), "firefox": ("firefox", None), "pixel": ("chromium", "Pixel 7"), "galaxy": ("chromium", "Galaxy S9+")}
    parts = [a for a in sys.argv[1:] if a in (*devices, "rest")] or [*devices, "rest"]
    # The policy of the live site: this page's inline script by its hash, and files of the site itself.
    script = re.search(r"<script>(.*?)</script>", (ROOT / "web/index.html").read_text(), re.S)[1]
    policy = "default-src 'none'; script-src 'self' 'sha256-%s'; style-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'" % base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    try:
        world.people()
        with sync_playwright() as p:
            for label in [x for x in parts if x != "rest"]:
                engine, device = devices[label]
                try:
                    browser = getattr(p, engine).launch()
                except Exception:
                    print("skipped: no", engine); continue
                kind = {k: v for k, v in p.devices[device].items() if k != "default_browser_type"} if device else {"viewport": {"width": 1280, "height": 800}}
                page = browser.new_context(**kind, ignore_https_errors=True).new_page()
                page.set_default_timeout(15000)
                patient(page)
                page.route("https://localhost:%d/" % world.port, lambda r: r.fulfill(response=(got := r.fetch()), headers={**got.headers, "content-security-policy": policy}))
                run(world, page, label, bool(device)); browser.close()
            if "rest" not in parts:
                return
            browser = p.chromium.launch(); page = browser.new_context(ignore_https_errors=True).new_page()
            login(page, world, "alice"); page.wait_for_function("groups.length > 1 && pmLoaded")
            page.evaluate("setAdminTab('agents')"); page.wait_for_timeout(700)
            expect("somebody else gets nothing", not page.evaluate("typeof agentAdminList !== 'undefined' && agentAdminList.length > 0") and world.alice.get("/api/agents")[0] == 403)
            browser.close()
        for _ in range(110):                    # many old credentials hide no agent
            made = world.agent("agent-often", ["lab"])
            world.carol.post("/api/agents", {"action": "revoke", "id": made.id})
        names = {a["username"] for a in world.carol.get("/api/agents")[1]["agents"]}
        expect("after 110 renewals of one, every agent is still listed", names == {n for n, in world.db("SELECT username FROM users WHERE username LIKE 'agent-%'")}, names)
    finally:
        world.close()
        print("AGENTS PAGE", "FAIL" if FAILS else "PASS")


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILS else 0)
