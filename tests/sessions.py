#!/usr/bin/env python3
"""How long a person stays signed in: 8 hours without use, 24 hours at most, or what a file like sessions.glon says.
Nobody waits here: the times of a session are moved back in the database, as if that much time had gone by."""
import pathlib
import sys
import time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from worlds import FAILS, ROOT, WORLDS, Person, World, expect  # noqa: E402

HOUR = 3600
POLL = "/api/messages?group=lab&after=0&limit=9"


def last(world):
    return world.db("SELECT id,created_at,expires_at,revoked_at FROM auth_sessions_v2 ORDER BY id DESC LIMIT 1")[0]


def ago(world, seconds):
    world.db("UPDATE auth_sessions_v2 SET created_at=created_at-?,expires_at=expires_at-? WHERE id=?", seconds, seconds, last(world)[0])


def left(world):
    return last(world)[2] - time.time()


def near(value, want):
    return abs(value - want) < 30


def limits(world, idle, longest):
    """The rules, for any two limits"""
    alice = Person(world, "alice")
    expect("a new session ends after %d s without use" % idle, near(left(world), idle), left(world))
    polled = [alice.get(POLL)[0] for _ in range(3)]
    ago(world, idle // 2)
    polled += [alice.get(POLL)[0], alice.get("/media/nothing.png")[0], alice.post("/api/preview", {"id": 0})[0]]
    expect("the page's own requests are answered, and do not make it longer", polled[:4] == [200] * 4 and 401 not in polled and near(left(world), idle - idle // 2), (polled, left(world)))
    for what, do in (("a poll that says that the person is there", lambda: alice.get(POLL + "&active=1")), ("opening a room", lambda: alice.get("/api/messages?group=lab&latest=1&limit=9")),
                     ("a message", lambda: alice.post("/api/messages", {"group": "lab", "text": "still here"})), ("opening the page", lambda: alice.get("/api/auth/session")), ("the list of rooms", lambda: alice.get("/api/groups"))):
        world.db("UPDATE auth_sessions_v2 SET expires_at=? WHERE id=?", int(time.time()) + 40, last(world)[0])
        status = do()[0]
        expect(what + " makes it longer", status in (200, 201) and near(left(world), min(idle, last(world)[1] + longest - time.time())), (status, left(world)))
    alice = Person(world, "alice")
    ago(world, idle - 20)
    expect("just before the end it is still open", alice.get(POLL)[0] == 200)
    ago(world, 21)
    seen = [alice.get(POLL + "&active=1")[0], alice.get("/api/groups")[0], alice.post("/api/messages", {"group": "lab", "text": "too late"})[0], alice.get("/api/auth/session")[1]["user"]]
    expect("after it nothing is answered, and use does not bring it back", seen == [401, 401, 401, None] and left(world) < 0, seen)
    alice = Person(world, "alice")
    world.db("UPDATE auth_sessions_v2 SET created_at=created_at-?,expires_at=? WHERE id=?", longest - 40, int(time.time()) + 40, last(world)[0])
    status = alice.get("/api/groups")[0]
    expect("use cannot make it longer than %d s in all" % longest, status == 200 and left(world) <= 41, (status, left(world)))
    world.db("UPDATE auth_sessions_v2 SET created_at=created_at-41,expires_at=? WHERE id=?", int(time.time()) + 9999, last(world)[0])
    expect("the longest holds whatever expires_at says", [alice.get(POLL)[0], alice.get("/api/groups")[0]] == [401, 401])


def main():
    world = World(18473)
    try:
        world.people()
        agent = world.agent("agent-life", ["lab"])
        credential = world.db("SELECT created_at,expires_at FROM agent_tokens WHERE id=?", agent.id)
        limits(world, 8 * HOUR, 24 * HOUR)

        status, _, answer = world.request("POST", "/api/auth/login", {"username": "alice", "password": "password123"})
        cookie = answer.getheader("Set-Cookie")
        expect("the cookie lasts as long as the longest, and is as closed as before", cookie.split("; ")[1:] == ["HttpOnly", "Secure", "SameSite=Lax", "Path=/", "Max-Age=86400"], cookie)
        alice = Person(world, "alice")
        before = len(world.db("SELECT 1 FROM messages"))
        body, only = {"group": "lab", "text": "forged"}, {"Cookie": alice.headers["Cookie"]}
        seen = [world.request("POST", "/api/messages", body, only)[0], world.request("POST", "/api/messages", body, {**only, "X-CSRF-Token": "0" * 32})[0]]
        expect("without the right CSRF token nothing is posted", seen == [403, 403] and len(world.db("SELECT 1 FROM messages")) == before, seen)
        other = Person(world, "alice")
        expect("logging out", alice.post("/api/auth/logout", {})[0] == 200)
        expect("ends that session for good, and no other", [alice.get(POLL + "&active=1")[0], alice.get("/api/groups")[0], other.get("/api/groups")[0]] == [401, 401, 200])
        world.db("UPDATE auth_sessions_v2 SET revoked_at=1 WHERE id=?", last(world)[0])
        expect("a session revoked in the database is over at once", [other.get("/api/groups")[0], other.get(POLL)[0]] == [401, 401])
        bob = Person(world, "bob")
        open_before = bob.get("/api/groups")[0]
        world.db("UPDATE users SET status='disabled' WHERE username='bob'")
        expect("so is that of a disabled person", (open_before, bob.get("/api/groups")[0], bob.get("/api/auth/session")[1]["user"]) == (200, 401, None))
        expect("a wrong session cookie opens nothing", world.request("GET", "/api/groups", None, {"Cookie": "gw_session=" + "0" * 64})[0] == 401)
        expect("the agent still works", agent.call("list_rooms")[0] == 1)
        expect("and its credential ends when it did", world.db("SELECT created_at,expires_at FROM agent_tokens WHERE id=?", agent.id) == credential)

        world.stop()
        settings = (WORLDS / "sessions.glon").read_text()
        expect("sessions.glon has the limits that hold without it", "gw/session-limits 28800 86400\n" in settings)
        changed = world.base / "sessions.glon"
        changed.write_text(settings.replace("28800 86400", "600 7200"))
        world.more = [str(changed)]
        world.start()
        limits(world, 600, 7200)
        world.stop()
        for bad in ("59 86400", "28800 28799", "28800 2592001", '"8h" 86400', "none none", "-1 86400"):
            changed.write_text(settings.replace("28800 86400", bad))
            expect("the server does not start with " + bad, world.refuses_to_start())
        world.process = None
    finally:
        world.close()
    print("%d failed" % len(FAILS))
    return bool(FAILS)


if __name__ == "__main__":
    sys.exit(main())
