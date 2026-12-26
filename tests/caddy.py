"""The connector behind Caddy, over HTTPS with a checked certificate.

    CADDY_BIN=/path/to/caddy python3 tests/glon-worlds-mcp/caddy.py

Uses examples/glon-worlds-mcp/Caddyfile as it is.
"""
import concurrent.futures
import http.client
import json
import os
import shutil
import socket
import ssl
import subprocess
import sys
import time

from worlds import FAILS, ROOT, World, expect

CADDY = os.environ.get("CADDY_BIN") or shutil.which("caddy")


class Proxied(World):
    """A World whose requests go through Caddy.  direct is Glon's own port."""

    def __init__(self, port):
        super().__init__(port)
        self.front, self.caddy, self.trust = port + 1, None, None

    def start_caddy(self):
        data = self.base / "caddy"
        self.caddy = subprocess.Popen(
            [CADDY, "run", "--config", str(ROOT / "examples/glon-worlds-mcp/Caddyfile")],
            env={**os.environ, "XDG_DATA_HOME": str(data), "XDG_CONFIG_HOME": str(data),
                 "WORLDS_SITE": "https://localhost:%d" % self.front, "WORLDS_TLS": "internal",
                 "WORLDS_GLON": "127.0.0.1:%d" % self.port},
            stdout=open(self.base / "caddy.log", "w"), stderr=subprocess.STDOUT)
        root = data / "caddy/pki/authorities/local/root.crt"
        for _ in range(200):
            try:
                self.trust = ssl.create_default_context(cafile=str(root))   # names and dates are checked
                self.request("GET", "/api/me")
                return
            except (OSError, http.client.HTTPException):
                time.sleep(0.05)
        raise SystemExit("Caddy did not start: " + (self.base / "caddy.log").read_text()[-800:])

    def connection(self, source=None):
        return http.client.HTTPSConnection("localhost", self.front, context=self.trust, timeout=30, source_address=source)

    def request(self, method, path, body=None, headers=None, source=None):
        if not self.caddy:
            return super().request(method, path, body, headers)
        connection = self.connection(source)
        try:
            connection.request(method, path, json.dumps(body) if isinstance(body, (dict, list)) else body,
                               {"Content-Type": "application/json", **(headers or {})})
            answer = connection.getresponse()
            text = answer.read()
        finally:
            connection.close()
        try:
            return answer.status, json.loads(text), answer
        except ValueError:
            return answer.status, text, answer

    def close(self):
        if self.caddy:
            self.caddy.terminate()
            self.caddy.wait(timeout=10)
        super().close()


def run(world):
    world.people()
    world.start_caddy()
    count = lambda text: world.db("SELECT COUNT(*) FROM messages WHERE text=?", text)[0][0]

    # ---- people and agents through the proxy
    status, value, _ = world.request("POST", "/api/auth/login", {"username": "alice", "password": "password123"})
    expect("a person logs in", status == 200, (status, value))
    one, two = world.agent("agent-one", ["lab"]), world.agent("agent-two", ["lab"])
    expect("two agents join", one.call("join_room", room="lab")[0] and two.call("join_room", room="lab")[0])
    ok, first = one.call("send_message", room="lab", text="through Caddy: é \" \\ 中", key="first")
    ok2, page = two.call("read_messages", room="lab")
    expect("one writes, the other reads the same", ok and ok2 and page["messages"][-1]["text"] == "through Caddy: é \" \\ 中"
           and page["messages"][-1]["author"] == "agent-one", page)
    status, _, answer = one.http(None, method="GET")
    expect("GET /mcp is still 405", status == 405 and answer.getheader("Allow") == "POST", status)
    status, _, answer = world.request("POST", "/mcp", {}, {})
    expect("no credential: 401 with WWW-Authenticate", status == 401 and answer.getheader("WWW-Authenticate"), status)
    status, _, _ = one.http({"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"Origin": "https://localhost:%d" % world.front})
    other, _, _ = one.http({"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"Origin": "https://evil.example"})
    expect("the site's own Origin is accepted, another is not", (status, other) == (200, 403), (status, other))
    expect("the old user registry is closed", world.request("GET", "/api/users")[0] == 404)

    # ---- many headers
    ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    for name in ("A-Fill-%02d", "Z-Fill-%02d"):
        got = {n: one.http(ping, {name % i: "v" for i in range(n)})[0] for n in (0, 2, 4, 6, 8, 12, 20, 60)}
        expect("%s: up to 6 more headers work, and more give 200 or 431" % name[0],
               all(got[n] == 200 for n in (0, 2, 4, 6)) and set(got.values()) <= {200, 431}, got)
        print("     ", got)
    eve = {"username": "eve", "password": "password123", "display_name": "Eve"}
    got = [world.request("POST", "/api/auth/register", eve, {"A-Fill-%02d" % i: "v" for i in range(n)})[0]
           for n in (0, 4, 8, 12, 20)]
    expect("nobody registers without an invitation, whatever headers they send", set(got) == {403}, got)
    got = [one.http(ping, {"User-Agent": "u" * n})[0] for n in (200, 256, 2000)]
    try:
        # Glon refuses before it has read everything, so its answer may arrive cut short.
        got.append(one.http(ping, {"User-Agent": "u" * 8000})[0])
    except http.client.IncompleteRead:
        got.append(400)
    expect("a header of 2,000 bytes does no harm, one of 8,000 is refused", got[:3] == [200] * 3 and got[3] in (400, 502), got)
    expect("and the server goes on", one.http(ping)[0] == 200)
    status, _, _ = one.http({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {"x": "y" * 5000}})
    expect("a body over 4,096 bytes is refused: %s" % status, status in (400, 413), status)

    # ---- the address of the client: five wrong passwords lock out only that one
    wrong = {"username": "nobody", "password": "wrong-password"}
    for _ in range(6):
        world.request("POST", "/api/auth/login", wrong, {"X-Glon-Client-IP": "8.8.8.8"}, source=("127.0.0.7", 0))
    keys = [k for k, in world.db("SELECT key FROM auth_rate WHERE key LIKE 'ip:%'")]
    expect("Glon sees the address that Caddy saw, not the one that was claimed", keys == ["ip:127.0.0.7"], keys)

    # ---- many at once
    started = time.time()
    with concurrent.futures.ThreadPoolExecutor(16) as pool:
        sends = [pool.submit((one, two)[i % 2].call, "send_message", room="lab", text="at once %d" % i, key="c%d" % i)
                 for i in range(30)]
        reads = [pool.submit((one, two)[i % 2].call, "read_messages", room="lab") for i in range(60)]
        people = [pool.submit(world.alice.get, "/api/messages?group=lab&latest=9") for _ in range(30)]
        sends, reads = [j.result() for j in sends], [j.result() for j in reads]
        people = [j.result()[0] for j in people]
    print("      120 requests, 16 at once: %.1f s" % (time.time() - started))
    stored = dict(world.db("SELECT text,author FROM messages WHERE text LIKE 'at once %'"))
    expect("30 sends at once: all stored once, under the right name", all(ok for ok, _ in sends) and
           stored == {"at once %d" % i: ("agent-one", "agent-two")[i % 2] for i in range(30)}
           and len({v["id"] for _, v in sends}) == 30, [v for ok, v in sends if not ok][:3])
    expect("60 reads by agents and 30 by a person beside them", all(ok for ok, _ in reads) and set(people) == {200}, people)
    world.db("UPDATE agent_tokens SET window_start=0")

    # ---- the answer is lost: the client hangs up after sending
    def lose(text, key):
        body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "send_message", "arguments": {"room": "lab", "text": text, "key": key}}}).encode()
        raw = world.trust.wrap_socket(socket.create_connection(("localhost", world.front)), server_hostname="localhost")
        raw.sendall(b"POST /mcp HTTP/1.1\r\nHost: localhost:%d\r\nAuthorization: Bearer %s\r\nContent-Type: application/json\r\n"
                    b"Content-Length: %d\r\n\r\n%s" % (world.front, one.token.encode(), len(body), body))
        raw.close()
    for i in range(5):
        lose("lost answer %d" % i, "lost%d" % i)
    results = []
    for i in range(5):
        for _ in range(20):
            ok, value = one.call("send_message", room="lab", text="lost answer %d" % i, key="lost%d" % i)
            if ok or "still being stored" not in str(value):
                break
            time.sleep(2)
        results.append(ok)
    expect("the client hung up five times and sent again: each stored once",
           all(results) and [count("lost answer %d" % i) for i in range(5)] == [1] * 5, results)

    # ---- Glon stops and starts again while a client keeps its connection
    keep = world.connection()
    headers = {"Authorization": "Bearer " + two.token, "Content-Type": "application/json"}
    body = lambda key: json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "send_message", "arguments": {"room": "lab", "text": "restart " + key, "key": key}}})
    keep.request("POST", "/mcp", body("r1"), headers)
    expect("before the stop", b"already_sent" in keep.getresponse().read())
    world.stop()
    keep.request("POST", "/mcp", body("r2"), headers)
    answer = keep.getresponse(); answer.read()
    expect("Glon is stopped: Caddy says 502", answer.status == 502, answer.status)
    world.start()
    got = []
    for _ in range(2):
        keep.request("POST", "/mcp", body("r2"), headers)
        got.append(json.loads(keep.getresponse().read())["result"]["structuredContent"])
    keep.close()
    expect("after the start the same key stores it, once", [g["already_sent"] for g in got] == [False, True]
           and got[0]["id"] == got[1]["id"] and count("restart r2") == 1, got)
    for i in range(5):
        two.call("send_message", room="lab", text="no key %d" % i)
    expect("Caddy repeats nothing by itself", [count("no key %d" % i) for i in range(5)] == [1] * 5)

    # ---- revoked
    world.carol = type(world.carol)(world, "carol")
    status, _, _ = world.carol.post("/api/agents", {"action": "revoke", "id": one.id})
    expect("a revoked credential ends at once, the other goes on", status == 200 and one.http(ping)[0] == 401
           and two.http(ping)[0] == 200)


def main():
    if not CADDY:
        raise SystemExit("set CADDY_BIN, or put caddy on the PATH")
    world = Proxied(8651)
    try:
        run(world)
    finally:
        world.close()
    print("GLON_WORLDS_MCP_CADDY", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
