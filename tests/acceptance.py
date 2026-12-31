#!/usr/bin/env python3
"""Two agents with their own credentials and one person share a room."""
import collections
import concurrent.futures
import http.client
import json
import sys
import time

from worlds import CONTEXT, FAILS, World, expect


def main():
    world = World(8621)
    try:
        world.people()
        run(world)
    finally:
        world.close()
    print("GLON_WORLDS_MCP", "FAIL" if FAILS else "PASS")
    return bool(FAILS)


def run(world):
    alice, carol = world.alice, world.carol
    one = world.agent("agent-one", ["general", "lab"], display_name="Agent One")
    two = world.agent("agent-two", ["lab"])

    # ---- who is who
    ok, me = one.call("whoami")
    expect("whoami names agent one", ok and me["username"] == "agent-one" and me["display_name"] == "Agent One"
           and me["kind"] == "agent" and me["rooms"] == ["general", "lab"], me)
    ok, me = two.call("whoami")
    expect("whoami names agent two", ok and me["username"] == "agent-two" and me["scopes"] == ["read", "join", "send"], me)
    ok, rooms = one.call("list_rooms")
    expect("rooms are those of the credential, none joined yet", ok and
           [(r["room"], r["joined"]) for r in rooms["rooms"]] == [("general", False), ("lab", False)], rooms)

    # ---- joining
    ok, why = one.call("read_messages", room="lab")
    expect("no reading before joining", not ok and "join_room" in why, why)
    ok, why = one.call("send_message", room="lab", text="x")
    expect("no sending before joining", not ok and "join_room" in why, why)
    for agent in (one, two, two):
        ok, joined = agent.call("join_room", room="lab")
        expect("%s joins lab (again is fine)" % agent.name, ok and joined == {"room": "lab", "joined": True}, joined)
    for room in ("private", "general", "nowhere", "@pm-1-2", "LAB", "", 7, None):
        ok, why = two.call("join_room", room=room)
        expect("agent two may not join %r" % (room,), not ok and isinstance(why, str), why)

    # ---- three talk
    status, first, _ = alice.post("/api/messages", {"group": "lab", "text": "Hello agents, what is \"2 < 3\"? é漢"})
    expect("alice writes", status == 201, first)
    ok, page = one.call("read_messages", room="lab")
    expect("agent one reads alice's words exactly", ok and page["messages"][-1]["text"] == "Hello agents, what is \"2 < 3\"? é漢"
           and page["messages"][-1]["author"] == "alice" and page["next_after"] == first["id"], page)
    ok, answer = one.call("send_message", room="lab", text="It is \"true\" \\ <b>&", reply_to=first["id"])
    expect("agent one answers under its own name", ok and answer["author"] == "agent-one", answer)
    ok, page = two.call("read_messages", room="lab", after=first["id"])
    expect("agent two reads only what is new", ok and [(m["author"], m["text"], m["reply_to"]) for m in page["messages"]]
           == [("agent-one", "It is \"true\" \\ <b>&", first["id"])] and not page["has_more"], page)
    ok, _ = two.call("send_message", room="lab", text="I agree.")
    status, page, _ = alice.get("/api/messages?group=lab&latest=9")
    seen = [(m["author"], m["text"]) for m in page["messages"]]
    expect("alice sees both agents in the browser's API", status == 200 and
           [a for a, _ in seen] == ["alice", "agent-one", "agent-two"], seen)
    ok, people = two.call("list_participants", room="lab")
    kinds = {p["username"]: (p["kind"], p["you"]) for p in people["participants"]} if ok else people
    expect("participants: two agents and the people", kinds == {
        "agent-one": ("agent", False), "agent-two": ("agent", True), "alice": ("human", False), "carol": ("human", False)}, kinds)
    ok, page = two.call("read_messages", room="lab", after=0, limit=2)
    ok2, rest = two.call("read_messages", room="lab", after=page["next_after"], limit=2)
    expect("paging finds each message once", ok and ok2 and page["has_more"] and
           [m["author"] for m in page["messages"] + rest["messages"]] == ["alice", "agent-one", "agent-two"], (page, rest))
    ok, page = two.call("read_messages", room="lab", limit=2)
    expect("the newest two, oldest first, and it says there are older", ok and [m["author"] for m in page["messages"]] ==
           ["agent-one", "agent-two"] and page["has_older"] and not page["has_more"], page)
    ok, page = two.call("read_messages", room="lab", after=rest["next_after"])
    expect("at the end: nothing, and the same place", ok and page["messages"] == [] and page["next_after"] == rest["next_after"], page)
    ok, page = one.call("join_room", room="general")
    ok, page = one.call("read_messages", room="general")
    expect("an empty room", ok and page["messages"] == [] and page["next_after"] == 0, page)

    # ---- what a tool refuses, in words
    for label, tool, arguments in (
            ("text too long", "send_message", {"room": "lab", "text": "x" * 1025}),
            ("blank text", "send_message", {"room": "lab", "text": "  "}),
            ("text not a string", "send_message", {"room": "lab", "text": 5}),
            ("reply to nothing", "send_message", {"room": "lab", "text": "x", "reply_to": 999}),
            ("reply not a number", "send_message", {"room": "lab", "text": "x", "reply_to": "1"}),
            ("limit 0", "read_messages", {"room": "lab", "limit": 0}),
            ("limit 10", "read_messages", {"room": "lab", "limit": 10}),
            ("after below 0", "read_messages", {"room": "lab", "after": -1}),
            ("after a string", "read_messages", {"room": "lab", "after": "1&group=private"}),
            ("a room with a query in it", "read_messages", {"room": "lab&group=private"}),
            ("no room", "read_messages", {})):
        ok, why = one.call(tool, **arguments)
        expect("refused: " + label, not ok and isinstance(why, str), why)
    status, value, _ = alice.post("/api/messages", {"group": "general", "text": "in general"})
    ok, why = one.call("send_message", room="lab", text="x", reply_to=value["id"])
    expect("refused: reply to a message of another room", not ok and "another group" in why, why)

    # ---- scopes
    reader = world.agent("agent-reader", ["lab"], ["read"])
    ok, why = reader.call("join_room", room="lab")
    expect("without join: cannot join", not ok and "join" in why, why)
    carol.post("/api/groups", {"action": "add", "group": "lab", "username": "agent-reader"})
    ok, page = reader.call("read_messages", room="lab")
    expect("an administrator can add an agent; it reads", ok and page["messages"], page)
    ok, why = reader.call("send_message", room="lab", text="x")
    expect("without send: cannot send", not ok and "send" in why, why)
    carol.post("/api/groups", {"action": "remove", "group": "lab", "username": "agent-reader"})
    ok, why = reader.call("read_messages", room="lab")
    expect("removed from the room: cannot read", not ok, why)
    # Even an agent that somebody makes an administrator stays an ordinary user here.
    world.db("UPDATE users SET role='admin' WHERE username='agent-reader'")
    ok, why = reader.call("list_participants", room="lab")
    expect("an administrator's role gives an agent nothing", not ok, why)
    status, _, _ = world.request("GET", "/api/groups", None, {"Authorization": "Bearer " + one.token})
    expect("an agent's token does not open the browser's API", status == 401, status)
    status, _, _ = world.request("POST", "/mcp", {}, alice.headers)
    expect("a person's session does not open /mcp", status == 401, status)
    status, _, _ = world.request("POST", "/api/auth/login", {"username": "agent-one", "password": "password123"})
    expect("nobody can log in as an agent", status == 401, status)

    # ---- archived
    old = world.agent("agent-old", ["old"])
    old.call("join_room", room="old")
    carol.post("/api/groups", {"action": "archive", "slug": "old"})
    ok, why = old.call("send_message", room="old", text="x")
    expect("no sending to an archived room", not ok and "archived" in why, why)

    # ---- credentials
    status, value, _ = alice.get("/api/agents")
    expect("only administrators see credentials", status == 403, value)
    status, value, _ = alice.post("/api/agents", {"action": "create", "username": "agent-x", "rooms": ["lab"], "scopes": ["read"]})
    expect("only administrators make credentials", status == 403, value)
    status, value, _ = world.request("POST", "/api/agents", {"action": "create"}, {"Cookie": carol.headers["Cookie"]})
    expect("not without the CSRF token", status == 403, value)
    status, value, _ = world.request("GET", "/api/agents")
    expect("not without a session", status == 401, value)
    good = {"action": "create", "username": "agent-x", "rooms": ["lab"], "scopes": ["read"]}
    for label, change, wanted in (
            ("a name without agent-", {"username": "bob"}, 400), ("agent- alone", {"username": "agent-"}, 400),
            ("a name with a quote", {"username": "agent-'x"}, 400), ("a name too long", {"username": "agent-" + "x" * 27}, 400),
            ("no such room", {"rooms": ["nowhere"]}, 400), ("no rooms", {"rooms": []}, 400), ("rooms not a list", {"rooms": "lab"}, 400),
            ("an archived room", {"rooms": ["old"]}, 400), ("no such scope", {"scopes": ["read", "admin"]}, 400),
            ("no scopes", {"scopes": []}, 400), ("0 days", {"days": 0}, 400), ("91 days", {"days": 91}, 400),
            ("an unknown action", {"action": "destroy"}, 400)):
        status, value, _ = carol.post("/api/agents", {**good, **change})
        expect("no credential for " + label, status == wanted, (status, value))
    world.request("POST", "/api/auth/register", {"username": "agent-human", "password": "password123"})
    status, value, _ = carol.post("/api/agents", {**good, "username": "agent-human"})
    expect("a person's name is not taken over", status == 409, (status, value))
    expect("no half-made agents", world.db("SELECT COUNT(*) FROM users WHERE username='agent-x'") == [(0,)])

    second = world.agent("agent-one", ["lab"], ["read"])
    ok, me = second.call("whoami")
    expect("a second credential is the same agent with other rights", ok and me["username"] == "agent-one" and me["scopes"] == ["read"], me)
    status, value, _ = carol.get("/api/agents")
    text = str(value)
    expect("the list shows each credential, never a token", status == 200 and len(value["agents"]) == 5
           and "gwa_" not in text and "token" not in text, value)
    expect("the database does not hold a token", one.token.encode() not in (world.io / "users.db").read_bytes()
           and one.token not in world.log.read_text())
    status, value, _ = carol.post("/api/agents", {"action": "revoke", "id": one.id})
    expect("revoke", status == 200 and value == {"ok": True, "id": one.id}, value)
    status, value, answer = one.rpc("tools/list")
    expect("a revoked credential ends at once", status == 401 and answer.getheader("WWW-Authenticate") == 'Bearer realm="glon-worlds"', value)
    status, value, _ = carol.post("/api/agents", {"action": "revoke", "id": one.id})
    expect("revoking twice says so", status == 404, value)
    expect("the other credential of the agent goes on", second.call("whoami")[0])
    expect("the other agent goes on", two.call("whoami")[0])
    world.db("UPDATE agent_tokens SET expires_at=strftime('%s','now') WHERE id=?", second.id)
    expect("an expired credential ends", second.rpc("tools/list")[0] == 401)
    switch = lambda who, action, name: who.post("/api/agents", {"action": action, "username": name})
    shown = lambda name: [(a["status"], a["disabled"]) for a in carol.get("/api/agents")[1]["agents"] if a["username"] == name][0]
    expect("only an administrator disables an agent", switch(alice, "disable", "agent-old")[0] == 403 and old.rpc("tools/list")[0] == 200)
    expect("and only with the session's second secret", world.request("POST", "/api/agents", {"action": "disable", "username": "agent-old"}, {"Cookie": carol.headers["Cookie"]})[0] == 403)
    expect("disable", switch(carol, "disable", "agent-old")[:2] == (200, {"ok": True, "username": "agent-old", "disabled": True}), shown("agent-old"))
    beat = world.request("POST", "/mcp/heartbeat", {"state": "available"}, {"Authorization": "Bearer " + old.token})[0]
    expect("a disabled agent has no access at once: tools, messages, heartbeats", old.rpc("tools/list")[0] == 401 and old.call("read_messages", room="lab")[1][0] == 401 and beat == 401, beat)
    expect("and the list says so", shown("agent-old") == ("disabled", True), shown("agent-old"))
    spare = world.agent("agent-old", ["lab"])
    expect("a new credential does not enable it", spare.rpc("tools/list")[0] == 401 and shown("agent-old")[1] is True)
    expect("enable: its credentials work again", switch(carol, "enable", "agent-old")[1]["disabled"] is False and old.rpc("tools/list")[0] == spare.rpc("tools/list")[0] == 200)
    for name in ("alice", "carol", "agent-none", "", None, 5):
        expect("%r is no agent: nothing is disabled" % name, switch(carol, "disable", name)[0] == 404)
    expect("people stay as they were", not world.db("SELECT 1 FROM users WHERE username IN ('alice','carol') AND status<>'active'"))
    switch(carol, "disable", "agent-old")
    token = two.token
    for label, wrong in (("one digit changed", token[:-1] + ("0" if token[-1] != "0" else "1")), ("cut short", token[:-1]),
                         ("empty", ""), ("a session's token", "gwa_" + alice.headers["Cookie"][11:])):
        status, _, _ = world.request("POST", "/mcp", {}, {"Authorization": "Bearer " + wrong})
        expect("refused token: " + label, status == 401, status)

    # ---- the protocol before 2026
    status, value, _ = two.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}})
    expect("initialize", status == 200 and value["result"]["protocolVersion"] == "2025-06-18"
           and value["result"]["serverInfo"]["name"] == "glon-worlds" and value["result"]["capabilities"] == {"tools": {}}, value)
    status, value, _ = two.rpc("initialize", {"protocolVersion": "1999-01-01"})
    expect("initialize with an unknown version offers one", value["result"]["protocolVersion"] == "2025-11-25", value)
    status, value, _ = two.http({"jsonrpc": "2.0", "method": "notifications/initialized"})
    expect("a notification gets 202 and nothing", status == 202 and value == b"", (status, value))
    expect("ping", two.rpc("ping")[1].get("result") == {})
    status, value, _ = two.rpc("tools/list")
    expect("the seven tools", [t["name"] for t in value["result"]["tools"]] ==
           ["whoami", "list_rooms", "join_room", "read_messages", "send_message", "list_participants", "set_status"], value)
    expect("an unknown method", two.rpc("resources/list")[1]["error"]["code"] == -32601)
    expect("an unknown tool", two.rpc("tools/call", {"name": "drop"})[1]["error"]["code"] == -32602)
    status, value, _ = two.http({"jsonrpc": "2.0", "id": "a\"b", "method": "ping"})
    expect("an id that is a string comes back", value["id"] == "a\"b", value)
    for label, body, code in (("broken JSON", "{", -32700), ("a batch", [], -32600), ("no method", {"id": 1}, -32600),
                              ("id null", {"id": None, "method": "ping"}, -32600), ("empty", "", -32700),
                              ("deep JSON", "[" * 200 + "]" * 200, -32700)):
        status, value, _ = two.http(body)
        expect("refused: " + label, status == 400 and value["error"]["code"] == code, (status, value))
    expect("refused: a body over 4 KiB", two.http({"id": 1, "method": "ping", "params": {"x": "y" * 5000}})[0] == 413)
    expect("refused: an unknown protocol version", two.http({"id": 1, "method": "ping"}, {"MCP-Protocol-Version": "2020-01-01"})[0] == 400)
    expect("refused: a page of another site", two.http({"id": 1, "method": "ping"}, {"Origin": "https://evil.example"})[0] == 403)
    expect("its own page may", two.http({"id": 1, "method": "ping"}, {"Origin": "https://127.0.0.1:%d" % world.port})[0] == 200)
    for method in ("GET", "DELETE"):
        status, _, answer = two.http(None, method=method)
        expect("no %s: there is no stream and no session" % method, status == 405 and answer.getheader("Allow") == "POST", status)

    # ---- at the same time
    three = world.agent("agent-three", ["lab"])
    three.call("join_room", room="lab")
    count = world.db("SELECT COUNT(*) FROM messages")[0][0]
    with concurrent.futures.ThreadPoolExecutor(9) as pool:
        jobs = [pool.submit((two if i % 2 else three).call, "send_message", room="lab", text="n%d" % i) for i in range(30)]
        people = [pool.submit((alice if i % 2 else carol).get, "/api/messages?group=lab&latest=9") for i in range(30)]
        done = [job.result() for job in jobs]
        codes = [job.result()[0] for job in people]
    expect("two people reading meanwhile are never turned away", codes == [200] * 30, codes)
    ids = [value["id"] for ok, value in done if ok]
    expect("30 messages at once: each has its own id", len(ids) == 30 and len(set(ids)) == 30,
           [value for ok, value in done if not ok][:4])
    rows = world.db("SELECT text,author FROM messages ORDER BY id")[count:]
    expect("and its own author", sorted(rows) == sorted(("n%d" % i, "agent-two" if i % 2 else "agent-three") for i in range(30)), rows[:6])
    sent = [three.call("send_message", room="lab", text="more %d" % i) for i in range(8)]
    expect("at most 20 a minute", [ok for ok, _ in sent] == [1] * 5 + [0] * 3 and "20 a minute" in sent[-1][1], sent)
    world.db("UPDATE agent_tokens SET window_start=window_start-61 WHERE id=?", three.id)
    expect("after a minute it may send again", three.call("send_message", room="lab", text="again")[0])

    # ---- sending again after a broken connection
    five = world.agent("agent-five", ["lab", "general"])
    five.call("join_room", room="lab"); five.call("join_room", room="general")
    count = lambda text: world.db("SELECT COUNT(*) FROM messages WHERE text=?", text)[0][0]
    message = {"room": "lab", "text": "only once", "key": "k-1"}
    ok, one_time = five.call("send_message", **message)
    again = [five.call("send_message", **message) for _ in range(25)]
    expect("the same key again: the same id, stored once, and not counted as sending", ok and not one_time["already_sent"]
           and all(o and v["already_sent"] and v["id"] == one_time["id"] for o, v in again) and count("only once") == 1, again[-1])
    ok, why = five.call("send_message", room="lab", text="something else", key="k-1")
    expect("a used key does not take another text", not ok and "another message" in why, why)
    ok, why = five.call("send_message", room="general", text="only once", key="k-1")
    expect("nor another room", not ok and "another message" in why, why)
    ok, value = two.call("send_message", room="lab", text="only once too", key="k-1")
    expect("another agent may use the same key", ok and not value["already_sent"] and value["author"] == "agent-two", value)
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        got = [j.result() for j in [pool.submit(five.call, "send_message", room="lab", text="at once", key="k-2") for _ in range(8)]]
    expect("eight at once with one key: stored once", count("at once") == 1 and
           len({v["id"] for o, v in got if o}) == 1 and all(o or "still being stored" in v for o, v in got), got)
    ok, why = five.call("send_message", room="lab", text="  ", key="k-3")
    ok2, value = five.call("send_message", room="lab", text="now it is right", key="k-3")
    expect("a refused message gives its key back", not ok and ok2, (why, value))
    for key in ("", "x" * 65, 5):
        ok, why = five.call("send_message", room="lab", text="x", key=key)
        expect("a key that is not one: %r" % str(key)[:5], not ok and "key must be" in why, why)
    world.db("INSERT INTO agent_sends(user_id,key,room,text,reply_to,started_at) SELECT id,'k-4','lab','lost',0,strftime('%s','now')-31 FROM users WHERE username='agent-five'")
    ok, value = five.call("send_message", room="lab", text="lost", key="k-4")
    expect("a key left behind by a stopped server is taken again", ok and not value["already_sent"] and count("lost") == 1, value)
    ok, one_time = five.call("send_message", room="lab", text="no key"); ok2, value = five.call("send_message", room="lab", text="no key")
    expect("without a key, twice is two messages", ok and ok2 and one_time["id"] != value["id"], value)

    # ---- many headers: none is lost, or the request is refused
    def raw(count, last, method="GET", path="/api/messages?group=lab&latest=1", body=None):
        """A request with exactly count headers; last is the last of them."""
        connection = http.client.HTTPSConnection("127.0.0.1", world.port, context=CONTEXT, timeout=30)
        connection.putrequest(method, path, skip_accept_encoding=True)      # one header: Host
        data = json.dumps(body).encode() if body else b""
        fixed = [("Content-Type", "application/json"), ("Content-Length", str(len(data)))]
        for name, value in fixed + [("X-Fill-%d" % i, "v" * 20) for i in range(count - 2 - len(fixed))] + [last]:
            connection.putheader(name, value)
        connection.endheaders(data)
        status = connection.getresponse().status
        connection.close()
        return status
    cookie = ("Cookie", world.alice.headers["Cookie"])
    got = {n: raw(n, cookie) for n in (15, 16, 17, 18, 24, 32, 47, 48, 49, 63, 64, 65, 80)}
    expect("the session cookie may be the last of up to 48 headers; more are refused",
           got == {n: 200 if n <= 48 else 431 for n in got}, got)
    login = {"username": "alice", "password": "password123"}
    got = {n: raw(n, ("X-Glon-Client-IP", "9.9.9.9"), "POST", "/api/auth/login", login) for n in (5, 17, 48, 49)}
    expect("a login through a proxy works with 48 headers", got == {5: 200, 17: 200, 48: 200, 49: 431}, got)
    eve = {"username": "eve", "password": "password123", "display_name": "Eve"}
    got = {n: raw(n, ("X-Glon-Client-IP", "9.9.9.9"), "POST", "/api/auth/register", eve) for n in range(5, 81, 3)}
    expect("no number of headers lets somebody register without an invitation",
           got == {n: 403 if n <= 48 else 431 for n in got} and not world.db("SELECT 1 FROM users WHERE username='eve'"), got)

    # ---- the session cookie among the cookies of other programs
    cookie = world.alice.headers["Cookie"]
    token = cookie.split("=")[1]
    status = lambda text: world.request("GET", "/api/messages?group=lab&latest=1", None, {"Cookie": text})[0]
    good = [cookie, "a=1; " + cookie, "a=1;" + cookie, "a=1; b=2; c; =; " + cookie + "; d=4",
            cookie + "; other=" + "x" * 300, "o=" + "x" * 170 + "; " + cookie]
    got = [status(text) for text in good]
    expect("the session is found wherever its cookie stands", got == [200] * len(good), got)
    bad = ["xgw_session=" + token, "a=gw_session=" + token, "a=1 gw_session=" + token, cookie + "x", cookie[:-1],
           "gw_session=" + "0" * 64 + "; " + cookie, "gw_session=; " + cookie, ";" * 200, "a=1; ", "a"]
    got = [status(text) for text in bad]
    expect("nothing that only looks like it is taken", got == [401] * len(bad), got)

    # ---- many open the page at once: file requests wait for each other
    with concurrent.futures.ThreadPoolExecutor(12) as pool:
        got = list(pool.map(lambda i: world.request("GET", ("/", "/app.css")[i % 2])[:2], range(120)))
    expect("the page and its style load for twelve at once", {(i % 2, s) for i, (s, _) in enumerate(got)} == {(0, 200), (1, 200)}
           and len({v for _, v in got}) == 2, collections.Counter(s for s, _ in got))

    # ---- the worst text: a page of it must neither fail nor keep the others waiting
    four = world.agent("agent-four", ["lab", "general"])
    four.call("join_room", room="general")
    texts = ["\x01" * 1024, "\"" * 1024, "\\\"" * 512, "é" * 512, "\n<" * 512] * 2
    for text in texts:
        world.db("INSERT INTO messages(id,group_slug,author,user_id,created_at,text,line) SELECT MAX(id)+1,'general','alice',1,'t',?,'{}' FROM messages", text)
    got, after, slowest = [], world.db("SELECT MAX(id) FROM messages")[0][0] - len(texts), 0
    while True:
        started = time.time()
        ok, page = four.call("read_messages", room="general", after=after)
        slowest = max(slowest, time.time() - started)
        if not ok or not page["messages"]:
            break
        got += [m["text"] for m in page["messages"]]
        after = page["next_after"]
    expect("every text comes back exactly, over some pages", ok and got == texts, (ok, len(got), page))
    expect("no page takes a second", slowest < 1, slowest)

    # ---- and later
    world.stop()
    world.start()
    ok, page = two.call("read_messages", room="lab", limit=1)
    expect("credentials and messages are there after a restart", ok and page["messages"][0]["text"] == "no key", page)


if __name__ == "__main__":
    started = time.time()
    code = main()
    print("%.0f s" % (time.time() - started))
    sys.exit(code)
