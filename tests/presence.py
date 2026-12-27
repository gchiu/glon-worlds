"""Who is there: the room's agents for the page, and the note that an agent leaves.

    python3 tests/glon-worlds-mcp/presence.py
"""
import sys

from worlds import FAILS, Person, World, expect


def run(world):
    world.people()
    one, two = world.agent("agent-one", ["lab"]), world.agent("agent-two", ["lab"], days=5)
    bob = Person(world, "bob")
    ask = "/api/messages?group=lab&after=0&agents=1"
    expect("nobody has joined: an empty list", world.alice.get(ask)[1] == {"group": "lab", "agents": []}, world.alice.get(ask)[:2])
    for agent in (one, two):
        agent.call("join_room", room="lab")
    world.db("UPDATE agent_tokens SET last_used_at=last_used_at-7200 WHERE id=?", two.id)
    status, seen, _ = world.alice.get(ask)
    agents = {a["username"]: a for a in seen["agents"]}
    expect("a member sees both", status == 200 and sorted(agents) == ["agent-one", "agent-two"], seen)
    expect("one was seen now, two 2 hours ago", agents["agent-one"]["seen"] < 5 and 7200 <= agents["agent-two"]["seen"] < 7210, seen)
    expect("a member is not told when credentials end", agents["agent-one"]["ends_in_days"] is None, seen)
    agents = {a["username"]: a for a in world.carol.get(ask)[1]["agents"]}
    expect("an administrator is", agents["agent-one"]["ends_in_days"] in (29, 30) and agents["agent-two"]["ends_in_days"] in (4, 5), agents)
    expect("somebody outside the room is told nothing", bob.get(ask)[0] == 404, bob.get(ask)[:2])
    expect("nor is anybody without a session", world.request("GET", ask)[0] == 401)
    for slug in ("nothing", "@pm-1-2", "", "lab%27"):
        expect("no list for %r" % slug, world.carol.get("/api/messages?group=%s&after=0&agents=1" % slug)[0] == 404)
    expect("messages are still messages", "messages" in world.alice.get("/api/messages?group=lab&after=0")[1])

    before = world.db("SELECT id,expires_at FROM auth_sessions_v2 ORDER BY id")
    world.db("UPDATE auth_sessions_v2 SET expires_at=expires_at-100")
    world.alice.get(ask)
    expect("asking does not keep a session open", world.db("SELECT id,expires_at+100 FROM auth_sessions_v2 ORDER BY id") == before)

    note = "resting until tomorrow \"é\""
    expect("an agent leaves a note", one.call("set_status", note=note) == (1, {"note": note}), one.call("set_status", note=note))
    expect("the page gets it", world.alice.get(ask)[1]["agents"][0]["note"] == note)
    expect("and it can be taken away", one.call("set_status", note="")[0] == 1 and world.alice.get(ask)[1]["agents"][0]["note"] == "")
    expect("a long note is refused", one.call("set_status", note="x" * 81)[0] == 0)
    expect("a note that is no string too", one.call("set_status", note=5)[0] == 0 and one.call("set_status")[0] == 0)
    reader = world.agent("agent-reader", ["lab"], scopes=["read", "join"])
    expect("without the scope send there is no note", reader.call("set_status", note="x")[0] == 0)
    ok, people = one.call("list_participants", room="lab")
    kinds = {p["username"]: p["last_seen_at"] for p in people["participants"]}
    expect("agents see each other's last time, and none for people", ok and kinds["agent-two"] and kinds["alice"] is None, people)
    world.carol.post("/api/agents", {"action": "revoke", "id": two.id})
    agents = {a["username"]: a for a in world.alice.get(ask)[1]["agents"]}
    expect("a revoked credential shows", agents["agent-two"]["credential"] is False and agents["agent-one"]["credential"] is True, agents)
    world.stop()
    world.start()
    expect("after a restart all is there", world.alice.get(ask)[0] == 200)


def main():
    world = World(8671)
    try:
        run(world)
    finally:
        world.close()
    print("GLON_WORLDS_MCP_PRESENCE", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
