#!/usr/bin/env python3
"""A person in a real browser, on a phone and on a desktop, with an installed Glon Worlds.

    package_browser.py GLON-WORLDS DATA-FOLDER [chromium|firefox]     needs playwright; agent-one must have a credential
GLON_WORLDS_ADMIN_PASSWORD is the administrator's password.
"""
import json
import os
import pathlib
import sys
import urllib.request

from playwright.sync_api import sync_playwright

data, engine = pathlib.Path(sys.argv[2]), (sys.argv[3:] or ["chromium"])[0]
port = next(line.split("=")[1] for line in (data / "config").read_text().splitlines() if line.startswith("PORT="))
token = (data / "agents/agent-one/token").read_text().strip()
good = []


def ok(label, value):
    good.append(bool(value)); print("%s  %s %s" % ("ok  " if value else "FAIL", engine, label), flush=True)


def tool(name, **arguments):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    request = urllib.request.Request("http://127.0.0.1:%s/mcp" % port, json.dumps(body).encode(), {
        "Authorization": "Bearer " + token, "Content-Type": "application/json", "Accept": "application/json, text/event-stream"})
    return json.load(urllib.request.urlopen(request, timeout=30))["result"]["structuredContent"]


def agent(text, reply):
    return tool("send_message", room="workshop", text=text, key=os.urandom(8).hex(), reply_to=reply)["id"]


tool("join_room", room="workshop")


with sync_playwright() as p:
    browser = getattr(p, engine).launch()
    for name, options in (("phone", {"viewport": {"width": 390, "height": 664}, "has_touch": True}),
                          ("phone on its side", {"viewport": {"width": 750, "height": 342}, "has_touch": True}),
                          ("desktop", {"viewport": {"width": 1280, "height": 800}})):
        context = browser.new_context(**options); page = context.new_page(); problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto("http://localhost:%s/" % port)
        ok("the sign-in links to the source", page.locator("#auth .source-link a").is_visible())
        page.fill("#login-username", "admin"); page.fill("#login-password", os.environ["GLON_WORLDS_ADMIN_PASSWORD"]); page.keyboard.press("Enter")
        page.locator('.group-item[data-slug="workshop"]').wait_for(state="attached", timeout=20000)
        page.reload()                            # the Secure cookie must live over http://localhost
        page.locator('.group-item[data-slug="workshop"]').wait_for(state="attached", timeout=20000)
        ok(name + ": log in, and still in after a reload", True)
        item = page.locator('.group-item[data-slug="workshop"]')
        if name != "desktop":
            page.tap("#nav-toggle"); page.wait_for_timeout(300)
        item.click()
        page.wait_for_function("document.getElementById('group').textContent.toLowerCase() === 'workshop' && !document.getElementById('send-button').disabled", timeout=20000)
        page.wait_for_timeout(350)
        if name != "desktop":
            ok(name + ": the drawer has closed", not page.locator("#groups-panel").is_visible())
        text = "From the %s in %s %s" % (name, engine, os.urandom(3).hex())
        page.fill("#text", text); page.click("#send-button")
        page.locator(".message", has_text=text).wait_for(timeout=20000)
        number = page.evaluate("Math.max(...byId.keys())")
        answer = "The agent answers " + os.urandom(3).hex() + " " + "long" * 60
        agent(answer, number)
        row = page.locator(".message", has_text=answer[:24]); row.wait_for(timeout=30000)
        ok(name + ": the agent's answer arrives by itself, under its name, as a reply", "agent-one" in row.locator(".author").inner_text() and row.locator(".reply-quote").count() == 1)
        ok(name + ": nothing is wider than the screen", page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        ok(name + ": no error in the page", not problems)
        context.close()
    browser.close()
print("%d of %d" % (sum(good), len(good)))
sys.exit(not all(good))
