"""A person posts again and again in a real browser while two MCP agents read and write.

    python3 tests/glon-worlds-mcp/browser.py

Once connected directly, and once through Caddy if there is one (CADDY_BIN).
Needs Node and Playwright with Chromium (PLAYWRIGHT_DIR: where it is installed).
"""
import json
import os
import pathlib
import subprocess
import sys
import threading
import time

from caddy import CADDY, Proxied
from worlds import FAILS, expect

HERE = pathlib.Path(__file__).resolve().parent
POSTS = 15


def person(world, port, prefix, extra=0):
    done = subprocess.run(["node", str(HERE / "browser.mjs"), "https://localhost:%d/" % port, "Lab", str(POSTS), prefix, str(extra)],
                          capture_output=True, text=True, timeout=110)
    if done.returncode:
        raise SystemExit("the browser failed: " + done.stderr[-1500:])
    return json.loads(done.stdout)


def busy(agent, stop, problems, counts):
    """Reads all the time, and writes as often as it may."""
    last, sent = 0, 0
    while not stop.is_set():
        ok, page = agent.call("read_messages", room="lab", after=last)
        if ok:
            last = page["next_after"]
            counts["read"] += 1
        else:
            problems.append((agent.name, page))
        if time.time() - sent > 3.2:
            sent = time.time()
            ok, why = agent.call("send_message", room="lab", text="%s is busy %d" % (agent.name, counts["sent"]))
            counts["sent"] += 1
            if not ok:
                problems.append((agent.name, why))


def run(world):
    world.people()
    agents = [world.agent("agent-one", ["lab"]), world.agent("agent-two", ["lab"])]
    for agent in agents:
        agent.call("join_room", room="lab")
    ways = [("directly", world.port, 0), ("directly, with 8 more headers", world.port, 8)]
    if CADDY:
        ways.append(("through Caddy", world.front, 0))
    for number, (way, port, extra) in enumerate(ways):
        if port == world.front:
            world.start_caddy()
        world.db("UPDATE agent_tokens SET window_start=0")
        stop, problems, counts = threading.Event(), [], {"read": 0, "sent": 0}
        threads = [threading.Thread(target=busy, args=(agent, stop, problems, counts)) for agent in agents]
        for thread in threads:
            thread.start()
        prefix = "person %d-" % number
        try:
            seen = person(world, port, prefix, extra)
        finally:
            stop.set()
            for thread in threads:
                thread.join()
        print("     ", way, seen, counts)
        expect("%s: %d posts, never logged out" % (way, POSTS), seen["posts"] == [201] * POSTS and seen["loggedOut"] is None, seen)
        expect("%s: nothing else was refused" % way, not seen["refused"], seen["refused"])
        stored = world.db("SELECT text,author FROM messages WHERE text LIKE ? ORDER BY id", prefix + "%")
        expect("%s: each stored once, in order, as alice" % way, stored == [(prefix + str(i), "alice") for i in range(POSTS)], stored)
        expect("%s: the page shows them" % way, seen["shown"] > 0, seen["shown"])
        expect("%s: both agents went on beside it" % way, not problems and counts["sent"] >= 2 and counts["read"] >= 10,
               (problems[:3], counts))


def idle(world):
    """An open page asks for messages by itself; only a person at it keeps the session open."""
    done = subprocess.run(["node", str(HERE / "idle.mjs"), "https://localhost:%d/" % world.port, "Lab"], capture_output=True, text=True, timeout=110)
    if done.returncode:
        raise SystemExit("the browser failed: " + done.stderr[-1500:])
    seen = json.loads(done.stdout)
    print("     ", seen)
    expect("a page with nobody at it keeps asking, and never says that somebody is there", seen["alone"]["polls"] >= 40 and seen["alone"]["active"] == 0 and seen["open"], seen)
    expect("one that is used says so, once a minute at most", [seen[k]["active"] for k in ("moved", "soon", "later", "after")] == [1, 0, 1, 0], seen)


def there(world):
    """The line above the room: available, a note, last seen, no credential."""
    for name in ("agent-old", "agent-shut", "agent-rests"):
        agent = world.agent(name, ["lab"])
        agent.call("join_room", room="lab")
        if name == "agent-rests":
            agent.call("set_status", note="resting until tomorrow <b>")
        elif name == "agent-old":
            world.db("UPDATE agent_tokens SET last_used_at=last_used_at-7300 WHERE id=?", agent.id)
        else:
            world.carol.post("/api/agents", {"action": "revoke", "id": agent.id})
    world.db("UPDATE agent_tokens SET last_used_at=strftime('%s','now') WHERE user_id IN (SELECT id FROM users WHERE username='agent-one')")
    picture = os.environ.get("SHOT_AGENTS", "")
    done = subprocess.run(["node", str(HERE / "agents.mjs"), "https://localhost:%d/" % world.port, "Lab", "General", picture],
                          capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise SystemExit("the browser failed: " + done.stderr[-1500:])
    seen = json.loads(done.stdout)
    items = {i[1]: (i[0], i[2]) for i in seen["items"]}
    expect("the page says who is there", items.get("agent-one") == ("here", "available") and items.get("agent-rests") == ("away", "resting until tomorrow <b>")
           and items.get("agent-old") == ("away", "last seen 2 h ago") and items.get("agent-shut") == ("none", "no valid credential"), seen)
    expect("it does not ask all the time, and a room without agents has no line", seen["extra"] == 0 and seen["hidden"] and not seen["errors"], seen)
    expect("nothing sticks out on a phone", seen["wide"] <= 390, seen["wide"])


def main():
    world = Proxied(8661)
    try:
        run(world)
        there(world)
        idle(world)
    finally:
        world.close()
    print("GLON_WORLDS_MCP_BROWSER", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
