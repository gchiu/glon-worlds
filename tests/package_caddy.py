#!/usr/bin/env python3
"""An installed Glon Worlds behind Caddy, with deploy/Caddyfile as it is in the package.

    CADDY_BIN=/path/to/caddy python3 tests/package_caddy.py PROGRAM-FOLDER [--port N]

Only what stands before the file is ours: other ports, and Caddy's own certificate authority in place of a public one.
If the Python package mcp (2.x) is there, its official client goes through Caddy too.
"""
import concurrent.futures
import http.client
import json
import os
import pathlib
import re
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time

TOP = pathlib.Path(sys.argv[1]).resolve()
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8770
FRONT, NAME, CADDY = PORT + 1, "worlds.example.com", os.environ.get("CADDY_BIN") or shutil.which("caddy")
BASE = pathlib.Path(tempfile.mkdtemp(prefix="gw-caddy-")); HOME = BASE / "home"
ENV = {**os.environ, "GLON_WORLDS_HOME": str(HOME), "GLON_WORLDS_ADMIN_PASSWORD": "a good password 1"}
RESULTS, TRUST = [], None


def expect(label, value, seen=""):
    RESULTS.append(bool(value)); print("%s  %s%s" % ("ok  " if value else "FAIL", label, "" if value else "   <- %r" % (seen,)), flush=True)


def command(*words):
    done = subprocess.run([str(TOP / "glon-worlds"), *words], env=ENV, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return done.returncode, done.stdout


class Front(http.client.HTTPSConnection):
    """https://worlds.example.com, which is here.  source is the client's own address."""
    def __init__(self, source="127.0.0.1", name=NAME):
        super().__init__(name, FRONT, context=TRUST, timeout=30); self.source, self.name = source, name

    def connect(self):
        self.sock = TRUST.wrap_socket(socket.create_connection(("127.0.0.1", FRONT), 30, (self.source, 0)), server_hostname=self.name)


def web(method, path, body=None, headers={}, source="127.0.0.1", host=NAME):
    c = Front(source)
    try:
        c.request(method, path, json.dumps(body) if body is not None else None, {"Host": host, "Content-Type": "application/json", **headers})
        a = c.getresponse(); text = a.read()
    finally:
        c.close()
    try:
        return a.status, json.loads(text), a
    except ValueError:
        return a.status, text, a


class Person:
    def __init__(self, name, password, **more):
        self.status, value, self.answer = web("POST", "/api/auth/login", {"username": name, "password": password}, **more)
        self.headers = {"Cookie": (self.answer.getheader("Set-Cookie") or "").split(";")[0], "X-CSRF-Token": value.get("csrf", "")} if self.status == 200 else {}

    def say(self, text):
        return web("POST", "/api/messages", {"group": "workshop", "text": text}, self.headers)[0]

    def read(self):
        return web("GET", "/api/messages?group=workshop&latest=9", None, self.headers)[1]["messages"]


def rpc(token, method, params=None, headers={}):
    return web("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
               {"Authorization": "Bearer " + token, "Accept": "application/json, text/event-stream", **headers})


def call(token, tool, **arguments):
    status, value, _ = rpc(token, "tools/call", {"name": tool, "arguments": arguments})
    return status == 200 and not value["result"].get("isError"), value


def official(token):
    try:
        import asyncio
        import httpx2
        from mcp import Client
        from mcp.client.streamable_http import streamable_http_client
    except ImportError:
        print("skip  the official MCP client: no Python package mcp"); return

    class Here(httpx2.AsyncHTTPTransport):       # the name is looked up nowhere; the certificate is checked for it
        async def handle_async_request(self, request):
            request.extensions = {**request.extensions, "sni_hostname": NAME}
            request.url = request.url.copy_with(host="127.0.0.1", port=FRONT)
            return await super().handle_async_request(request)

    async def talk(mode):
        async with httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}, transport=Here(verify=TRUST), timeout=30) as h:
            async with Client(streamable_http_client("https://%s/mcp" % NAME, http_client=h), mode=mode) as client:
                tools = (await client.list_tools()).tools
                sent = await client.call_tool("send_message", {"room": "workshop", "text": "official client, " + mode, "key": mode})
                return client.protocol_version, len(tools), sent.is_error
    for mode in ("2026-07-28", "2025-11-25", "legacy", "auto"):
        try:
            seen = asyncio.run(talk(mode))
        except ValueError as e:
            print("      (this library has no mode %s: %s)" % (mode, str(e)[:80])); continue
        expect("the official MCP client, mode %s: speaks %s, sees seven tools, writes" % (mode, seen[0]), seen[1:] == (7, False), seen)


def main():
    global TRUST
    command("setup", "--port", str(PORT)); command("agent", "add", "agent-one"); command("agent", "add", "agent-two")
    one, two = ((HOME / "agents" / a / "token").read_text().strip() for a in ("agent-one", "agent-two"))
    config = HOME / "config"; config.write_text(config.read_text().replace('HOSTS=""', 'HOSTS="%s"' % NAME)); command("restart")
    head = "{\n\thttp_port %d\n\thttps_port %d\n\tadmin off\n\tlocal_certs\n\tskip_install_trust\n}\n" % (PORT + 2, FRONT)
    ours = (TOP / "deploy/Caddyfile").read_text()
    (BASE / "Caddyfile").write_text(head + ours.replace("127.0.0.1:8765", "127.0.0.1:%d" % PORT))
    env = {**os.environ, "XDG_DATA_HOME": str(BASE / "caddy"), "XDG_CONFIG_HOME": str(BASE / "caddy")}
    valid = subprocess.run([CADDY, "validate", "--config", str(BASE / "Caddyfile"), "--adapter", "caddyfile"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    expect("Caddy finds the package's Caddyfile valid", valid.returncode == 0, valid.stdout[-300:])
    caddy = subprocess.Popen([CADDY, "run", "--config", str(BASE / "Caddyfile"), "--adapter", "caddyfile"], env=env, stdout=open(BASE / "caddy.log", "w"), stderr=subprocess.STDOUT)
    try:
        root = BASE / "caddy/caddy/pki/authorities/local/root.crt"
        for _ in range(200):
            try:
                TRUST = ssl.create_default_context(cafile=str(root)); web("GET", "/"); break
            except (OSError, http.client.HTTPException):
                time.sleep(0.05)
        status, page, answer = web("GET", "/")
        expect("the page comes over HTTPS, with a certificate that is checked", status == 200 and b"<html" in page, status)
        plain = http.client.HTTPConnection("127.0.0.1", PORT + 2, timeout=10); plain.request("GET", "/", headers={"Host": NAME}); moved = plain.getresponse()
        expect("plain HTTP is sent on to HTTPS", moved.status in (301, 308) and moved.getheader("Location").startswith("https://" + NAME), moved.status)
        listening = subprocess.run(["ss", "-ltnH"], stdout=subprocess.PIPE, text=True).stdout
        expect("Glon itself still answers on this computer only", re.findall(r"(\S+):%d\s" % PORT, listening) == ["127.0.0.1"], listening)

        admin = Person("admin", "a good password 1")
        cookie = admin.answer.getheader("Set-Cookie") or ""
        expect("a person logs in; the cookie is Secure, HttpOnly and SameSite", admin.status == 200 and all(w in cookie for w in ("Secure", "HttpOnly", "SameSite")), cookie.split(";")[1:])
        expect("a person writes and an agent reads it, and the other way round", admin.say("From outside: é \" \\ 中") in (200, 201)
               and call(one, "join_room", room="workshop")[0] and call(two, "join_room", room="workshop")[0]
               and call(one, "send_message", room="workshop", text="Read: é \" \\ 中", key="a")[0]
               and [(m["author"], m["text"]) for m in admin.read()][-2:] == [("admin", "From outside: é \" \\ 中"), ("agent-one", "Read: é \" \\ 中")], admin.read()[-2:])
        status, _, answer = web("POST", "/mcp", {})
        expect("no credential: 401 with WWW-Authenticate; GET: 405", status == 401 and answer.getheader("WWW-Authenticate") and web("GET", "/mcp", None, {"Authorization": "Bearer " + one})[0] == 405)
        origins = [rpc(one, "ping", headers={"Origin": o})[0] for o in ("https://" + NAME, "https://evil.example")]
        expect("the site's own Origin is accepted, another is not", origins == [200, 403], origins)
        expect("nobody registers without an invitation, whatever address they claim", {web("POST", "/api/auth/register", {"username": "mallory", "password": "password12345", "display_name": "M"}, h)[0]
               for h in ({}, {"X-Forwarded-For": "127.0.0.1"}, {"X-Glon-Client-IP": "127.0.0.1"}, {"X-Real-IP": "127.0.0.1", "Forwarded": "for=127.0.0.1"})} == {403})
        expect("the list of users is closed", web("GET", "/api/users")[0] == 404 and web("GET", "/api/users/1")[0] == 404)
        many = [rpc(one, "ping", headers={"A-Fill-%02d" % i: "v" for i in range(n)})[0] for n in (0, 30, 60)]
        expect("30 more headers do no harm, 60 are refused aloud", many == [200, 200, 431], many)
        expect("a body over 4,096 bytes is refused", rpc(one, "ping", {"x": "y" * 5000})[0] in (400, 413))

        for _ in range(5):
            web("POST", "/api/auth/login", {"username": "nobody", "password": "wrong password"}, {"X-Glon-Client-IP": "8.8.8.8", "X-Forwarded-For": "8.8.8.8"}, source="127.0.0.7")
        locked = [Person("admin", "a good password 1", source=s).status for s in ("127.0.0.7", "127.0.0.8")]
        expect("five wrong passwords stop the address that Caddy saw, not the claimed one, and nobody else", locked == [429, 200], locked)

        with concurrent.futures.ThreadPoolExecutor(12) as pool:
            sends = [pool.submit(call, (one, two)[i % 2], "send_message", room="workshop", text="at once %d" % i, key="c%d" % i) for i in range(24)]
            people = [pool.submit(admin.say, "person %d" % i) for i in range(12)]
            sends, people = [s.result() for s in sends], [p.result() for p in people]
        ids = {json.dumps(v["result"]["structuredContent"]["id"]) for ok, v in sends if ok}
        expect("36 messages at once, 12 connections: each stored once", len(ids) == 24 and set(people) <= {200, 201}, (len(ids), people))

        def lost(key):                            # the client hangs up before the answer, then asks again
            body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "send_message", "arguments": {"room": "workshop", "text": "lost " + key, "key": key}}}).encode()
            s = TRUST.wrap_socket(socket.create_connection(("127.0.0.1", FRONT)), server_hostname=NAME)
            s.sendall(b"POST /mcp HTTP/1.1\r\nHost: %s\r\nAuthorization: Bearer %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n%s" % (NAME.encode(), two.encode(), len(body), body)); s.close()
            time.sleep(0.3); return call(two, "send_message", room="workshop", text="lost " + key, key=key)[0]
        again = [lost("k%d" % i) for i in range(5)]
        texts = [m["text"] for m in admin.read()]
        expect("an answer that got lost: with the same key each message is there once", all(again) and [texts.count("lost k%d" % i) for i in range(5)] == [1] * 5, texts)
        command("stop"); down = web("GET", "/")[0]; command("start")
        expect("Glon stopped: Caddy says 502; started again: all is well", down == 502 and web("GET", "/")[0] == 200 and admin.say("after the pause") in (200, 201), down)
        command("agent", "revoke", "agent-two")
        expect("a revoked credential is refused from outside at once", rpc(two, "ping")[0] == 401)
        log = (BASE / "caddy.log").read_text()
        expect("Caddy's log holds no credential", one not in log and two not in log and "a good password" not in log)
        time.sleep(1); official(one)
    finally:
        caddy.terminate(); caddy.wait(10); command("stop"); shutil.rmtree(BASE)
    print("%d of %d checks" % (sum(RESULTS), len(RESULTS))); sys.exit(sum(RESULTS) != len(RESULTS))


main()
