"""The roll call: heartbeats, the states that follow from them, and launchers that send them.  The models are made up.

    python3 tests/roll_call.py
"""
import datetime
import importlib.util
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

from worlds import CERT, FAILS, ROOT, Person, World, expect

os.environ["SSL_CERT_FILE"] = str(CERT)
spec = importlib.util.spec_from_file_location("glon_launcher", ROOT / "launcher/launcher.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

ASK = "/api/messages?after=0&agents=all"
# A model that works until the file "go" is there, and counts how often it was asked.
MODEL = """import json, pathlib, sys, time
here = pathlib.Path(sys.argv[1])
sys.stdin.read()
with open(here / "asked", "a") as out:
    out.write(sys.argv[2] + "\\n")
while not (here / "go").exists():
    time.sleep(0.05)
print(json.dumps({"result": json.dumps({"write": False}), "total_cost_usd": 0, "usage": {}}))
"""


def beat(world, agent, body, **headers):
    return world.request("POST", "/mcp/heartbeat", body, {"Authorization": "Bearer " + agent.token, **headers})[:2]


def roll(person):
    status, value, _ = person.get(ASK)
    return {a["username"]: a for a in value["agents"]} if status == 200 else status


def states(person):
    return {name: a["state"] for name, a in roll(person).items()}


def wait_for(what, seconds=20):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.1)
    return False


def server(world):
    one, two, byhand = (world.agent(n, ["lab"]) for n in ("agent-one", "agent-two", "agent-byhand"))
    away = world.agent("agent-away", ["private"])
    bob = Person(world, "bob")
    expect("not in a room yet: only administrators see them", states(world.alice) == {} and len(states(world.carol)) == 4, (states(world.alice), states(world.carol)))
    expect("never heard of: unknown", set(states(world.carol).values()) == {"unknown"}, states(world.carol))
    for agent in (one, two, byhand):
        agent.call("join_room", room="lab")
    away.call("join_room", room="private")
    expect("a credential in use without a launcher: manual, not available", states(world.alice) == {"agent-one": "manual", "agent-two": "manual", "agent-byhand": "manual"}, states(world.alice))
    two.call("set_status", note="")
    expect("one that left a note may have an older launcher: unknown", states(world.alice)["agent-two"] == "unknown")

    expect("a heartbeat", beat(world, one, {"state": "available", "provider": "Anthropic"}) == (200, {"ok": True}))
    a = roll(world.alice)["agent-one"]
    expect("available, with provider and time", (a["state"], a["provider"], a["until"]) == ("available", "Anthropic", None) and a["heartbeat"] < 5, a)
    beat(world, one, {"state": "busy", "provider": "Anthropic"})
    expect("busy", states(world.alice)["agent-one"] == "busy")
    end = int(time.time()) + 3600
    beat(world, one, {"state": "scheduled", "provider": "DeepSeek", "until": end})
    a = roll(world.alice)["agent-one"]
    expect("a scheduled pause and its end", (a["state"], a["until"]) == ("scheduled", end), a)
    one.call("set_status", note="resting until tomorrow")
    beat(world, one, {"state": "paused", "provider": "x"})
    a = roll(world.alice)["agent-one"]
    expect("another pause, and why", (a["state"], a["note"], a["until"]) == ("paused", "resting until tomorrow", None), a)
    for until in (5, end + 10 ** 7):
        beat(world, one, {"state": "scheduled", "until": until})
        expect("an end that cannot be is dropped", roll(world.alice)["agent-one"]["until"] is None)

    def ago(seconds):                            # the server's clock cannot be moved, but the heartbeat's time can
        beat(world, one, {"state": "available"})
        world.db("UPDATE agent_presence SET at=at-?", seconds)
        return states(world.alice)["agent-one"]
    expect("170 seconds old: still available", ago(170) == "available")
    expect("185 seconds old: offline", ago(185) == "offline")
    one.call("whoami")
    expect("using the credential is no heartbeat", states(world.alice)["agent-one"] == "offline")
    beat(world, one, {"state": "available"})
    expect("the next heartbeat brings it back", states(world.alice)["agent-one"] == "available")
    beat(world, one, {"state": "stopped"})
    expect("one that says it ends is offline at once", states(world.alice)["agent-one"] == "offline")

    for bad in ({}, {"state": "happy"}, {"state": 1}, {"state": "busy", "provider": 1}, {"state": "busy", "provider": "x" * 41}, {"state": "busy", "until": "soon"}, [], "{",
                {"state": "busy", "until": 10 ** 38}, {"state": "busy", "until": 1.5}, {"state": "busy", "provider": "a\nb"}, {"state": "busy", "provider": "a\0b"}, {"state": "busy", "provider": "\x7f"},
                '{"state":"available","state":"busy"}', '{"state":"busy","x":%s}' % ("[" * 1900 + "]" * 1900)):
        expect("refused: %s" % json.dumps(bad)[:40], beat(world, one, bad)[0] == 400, beat(world, one, bad))
    expect("a body above 4096 bytes is not read", beat(world, one, {"state": "busy", "x": "y" * 9000})[0] == 413)
    expect("a name that is not ASCII is taken as it is", beat(world, one, {"state": "busy", "provider": "Zhōng <b>&"})[0] == 200 and roll(world.alice)["agent-one"]["provider"] == "Zhōng <b>&")
    for state in ("scheduled", "paused"):        # its launcher was heard a moment ago, and the end that it gave is past
        beat(world, one, {"state": state, "until": int(time.time()) + 60})
        world.db("UPDATE agent_presence SET until=until-61")
        a = roll(world.alice)["agent-one"]
        expect("a pause is not shown beyond its end: " + state, (a["state"], a["until"]) == ("available", None), a)
    world.db("UPDATE agent_presence SET at=at-181")
    expect("but an old heartbeat stays offline", states(world.alice)["agent-one"] == "offline")
    members = lambda person: {m["username"] for m in person.get("/api/groups?members=lab")[1]["members"]}
    expect("the roll call names nobody that the list of members does not", set(states(world.alice)) <= members(world.alice), members(world.alice))
    expect("no credential, no heartbeat", world.request("POST", "/mcp/heartbeat", {"state": "busy"})[0] == 401)
    expect("nor with a person's session", world.request("POST", "/mcp/heartbeat", {"state": "busy"}, world.carol.headers)[0] == 401)
    expect("nor from a page of another site", beat(world, one, {"state": "busy"}, Origin="https://evil.example")[0] == 403)
    reader = world.agent("agent-reader", ["lab"], scopes=["read", "join"])
    expect("nor without the scope send", beat(world, reader, {"state": "available"})[0] == 403)
    beat(world, one, {"state": "busy", "username": "agent-two", "user_id": 1})
    expect("nobody speaks for another agent", states(world.alice)["agent-two"] == "unknown" and states(world.alice)["agent-one"] == "busy")

    expect("agents of rooms that one is not in are not shown", "agent-away" not in states(world.alice) and "agent-away" in states(world.carol))
    expect("somebody in no room with agents sees none", states(bob) == {}, states(bob))
    expect("without a session nothing", world.request("GET", ASK)[0] == 401)
    a, c = roll(world.alice)["agent-one"], roll(world.carol)["agent-one"]
    expect("only administrators see when a credential ends", a["ends_in_days"] is None and c["ends_in_days"] in (29, 30), (a, c))
    before = world.db("SELECT id,expires_at FROM auth_sessions_v2 ORDER BY id")
    world.db("UPDATE auth_sessions_v2 SET expires_at=expires_at-100")
    roll(world.alice)
    expect("asking does not keep a session open", world.db("SELECT id,expires_at+100 FROM auth_sessions_v2 ORDER BY id") == before)
    names = [t["name"] for t in one.rpc("tools/list")[1]["result"]["tools"]]
    expect("the agents' tools are the same seven", names == ["whoami", "list_rooms", "join_room", "read_messages", "send_message", "list_participants", "set_status"], names)
    expect("the older list for one room is as it was", {a["username"] for a in world.alice.get("/api/messages?group=lab&after=0&agents=1")[1]["agents"]} == {"agent-one", "agent-two", "agent-byhand"})
    world.stop()
    world.start()
    expect("a restart of the server keeps what was said", states(world.alice)["agent-one"] == "busy")
    world.carol.post("/api/agents", {"action": "revoke", "id": one.id})
    a = roll(world.alice)["agent-one"]
    expect("a revoked credential: offline, and no more heartbeats", a["state"] == "offline" and a["credential"] is False and beat(world, one, {"state": "available"})[0] == 401, a)


def launchers(world):
    """Two launchers, as on two computers: a laptop with two agents, a small server with one that has closed hours."""
    base = world.base
    (base / "model.py").write_text(MODEL)
    def config(place, names, reads="claude", more=()):
        agents = []
        for name in names:
            agent = world.agent(name, ["lab"])
            agent.call("join_room", room="lab")
            (base / name).write_text(agent.token)
            (base / name).chmod(0o600)
            agents.append({"name": name, "token_file": str(base / name), "reads": reads, "pause": 0, "turns": 9,
                           "command": [sys.executable, str(base / "model.py"), str(base), name, *more]})
        path = base / (place + ".json")
        path.write_text(json.dumps({"home": str(base / place), "url": "https://localhost:%d" % world.port, "room": "lab", "settle": 0, "every": 1,
                                    "zone": "Pacific/Auckland", "min_free_mb": 0, "agents": agents}))
        return path
    laptop, vps = config("laptop", ["agent-l1", "agent-l2"]), config("vps", ["agent-v1"], "opencode", ["deepseek/deepseek-flash"])
    asked = lambda: (base / "asked").read_text().split() if (base / "asked").exists() else []
    now = lambda: {n: s for n, s in states(world.alice).items() if n[6:] in ("l1", "l2", "v1")}
    def start(path):
        return subprocess.Popen([sys.executable, str(ROOT / "launcher/launcher.py"), "run", str(path)], stdout=open(base / "launcher.log", "a"), stderr=subprocess.STDOUT)

    # The clock of the closed hours.  2026-12-29 is a Tuesday; the closed hours are DeepSeek's.
    far = L.Launcher(vps)
    far.agents["agent-v1"]["closed_utc"] = [["Mon-Fri", "01:00", "04:00"], ["Mon-Fri", "06:00", "10:00"]]
    def at(day, hour, minute=0):
        far.now = lambda: datetime.datetime(2026, 12, day, hour, minute, tzinfo=datetime.timezone.utc).astimezone(far.zone)
        state, until = far.presence("agent-v1")
        return state, until and datetime.datetime.fromtimestamp(until, datetime.timezone.utc).strftime("%d %H:%M")
    got = [at(29, 0, 59), at(29, 1), at(29, 3, 59), at(29, 4), at(29, 6), at(29, 10), at(27, 2)]
    expect("closed hours by the clock, in UTC, with their end", got == [("available", None), ("scheduled", "29 04:00"), ("scheduled", "29 04:00"), ("available", None),
                                                                       ("scheduled", "29 10:00"), ("available", None), ("available", None)], got)
    at(29, 5)
    far.day("agent-v1")["turns"] = 9
    expect("a daily limit is a pause to midnight in the launcher's zone", at(29, 5) == ("paused", "29 11:00"), at(29, 5))
    far.day("agent-v1")["turns"], far.state["paused"] = 0, True
    expect("a person's pause has no end", at(29, 5) == ("paused", None))
    far.state["paused"], far.state["rest"] = False, {"agent-v1": time.time() + 600}
    expect("a rest after failures has one", far.presence("agent-v1")[0] == "paused" and far.presence("agent-v1")[1] > time.time() + 500)
    who = lambda **a: L.provider_of({"reads": "claude", "command": [], **a})
    expect("who makes the model", [who(), who(reads="codex"), who(reads="opencode", command=["/x/opencode-turn.sh", "deepseek/deepseek-flash"]), who(reads="opencode", command=["/x", "openrouter/baidu/e:free"]),
                                   who(reads="opencode"), who(provider="Mine")] == ["Anthropic", "OpenAI", "DeepSeek", "openrouter", "", "Mine"])

    # Closed at this moment, in the real program.
    settings = json.loads(vps.read_text())
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%a")
    settings["agents"][0]["closed_utc"] = [[today, "00:00", "23:59"]]
    vps.write_text(json.dumps(settings))
    near, other = start(laptop), start(vps)
    try:
        expect("two launchers run: available, and a scheduled pause", wait_for(lambda: now() == {"agent-l1": "available", "agent-l2": "available", "agent-v1": "scheduled"}), now())
        a = roll(world.alice)["agent-v1"]
        expect("DeepSeek, and when its pause ends", a["provider"] == "DeepSeek" and a["until"] and a["until"] > time.time(), a)
        world.alice.post("/api/messages", {"group": "lab", "text": "@agent-v1 are you there?"})
        time.sleep(3)
        expect("a paused agent is not woken by a message, nor by being looked at", asked() == [] and now()["agent-v1"] == "scheduled", asked())

        world.alice.post("/api/messages", {"group": "lab", "text": "@agent-l1 please work"})
        expect("its model works: busy; the other of the same launcher is not", wait_for(lambda: now()["agent-l1"] == "busy") and now()["agent-l2"] == "available", now())
        (base / "go").write_text("")
        expect("the model has ended: available", wait_for(lambda: now()["agent-l1"] == "available"), now())
        count = asked()
        carol = [states(world.carol) for _ in range(50)]
        alice = [states(world.alice) for _ in range(50)]
        same = [{n: s for n, s in seen.items() if n in alice[0]} for seen in carol]
        expect("100 looks by two people: the same states, and no model was asked", all(s == alice[0] for s in same + alice) and asked() == count == ["agent-l1"], (alice[0], asked()))

        near.send_signal(signal.SIGTERM)
        near.wait(timeout=10)
        expect("a launcher that is stopped: offline at once; the other computer's is not touched", now() == {"agent-l1": "offline", "agent-l2": "offline", "agent-v1": "scheduled"}, now())
        near = start(laptop)
        expect("started again: available", wait_for(lambda: now()["agent-l1"] == now()["agent-l2"] == "available"), now())
        near.kill()
        near.wait()
        expect("a launcher that is killed is missed only later", now()["agent-l1"] == "available")
        world.db("UPDATE agent_presence SET at=at-181 WHERE user_id IN (SELECT id FROM users WHERE username LIKE 'agent-l%')")
        expect("after 180 seconds it is offline", now() == {"agent-l1": "offline", "agent-l2": "offline", "agent-v1": "scheduled"}, now())
        near = start(laptop)
        expect("and back", wait_for(lambda: now()["agent-l1"] == "available"), now())
        world.stop()
        time.sleep(2.5)
        world.start()
        world.db("UPDATE agent_presence SET at=at-181")
        expect("the server was away: both launchers come back by themselves", wait_for(lambda: now() == {"agent-l1": "available", "agent-l2": "available", "agent-v1": "scheduled"}), now())
        expect("in all this one model was asked, once", asked() == ["agent-l1"], asked())
    finally:
        for process in (near, other):
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=10)

    # A model that works longer than a heartbeat lives, and one that never ends.
    (base / "go").unlink()
    long = L.Launcher(laptop)
    L.BEAT = 0.2
    ticks = []
    def tick():
        ticks.append(time.monotonic())
        long.beats(long.agents, busy="agent-l1")
        if len(ticks) == 4:
            expect("heartbeats go on while a model works, for its launcher's other agent too", now()["agent-l1"] == "busy" and now()["agent-l2"] == "available", now())
            (base / "go").write_text("")
    world.db("UPDATE agent_presence SET at=at-181")
    text = L.ask_model(long.agents["agent-l1"], long.home, "s", "p" * 200000, tick)[0]
    expect("and its answer is whole", json.loads(text) == {"write": False} and len(ticks) >= 4, (text, len(ticks)))
    (base / "go").unlink()
    long.agents["agent-l1"]["timeout"] = 1
    started = time.monotonic()
    try:
        L.ask_model(long.agents["agent-l1"], long.home, "s", "p", lambda: None)
        expect("the time limit still holds", False)
    except L.Failed as error:
        expect("the time limit still holds", 0.9 < time.monotonic() - started < 3, error)

    # The server hangs while a model works: that must not move the model's time limit much.
    hang = socket.create_server(("127.0.0.1", 0))
    whole = {n: r.url for n, r in long.rooms.items()}
    for r in long.rooms.values():
        r.url = "http://127.0.0.1:%d/mcp" % hang.getsockname()[1]
    long.agents["agent-l1"]["timeout"], started = 1, time.monotonic()
    try:
        L.ask_model(long.agents["agent-l1"], long.home, "s", "p", lambda: long.beats(long.agents, busy="agent-l1", timeout=3))
    except L.Failed:
        pass
    expect("a server that hangs delays the time limit by one heartbeat's 3 seconds at most", time.monotonic() - started < 5, time.monotonic() - started)
    hang.close()

    # Something answers that is not HTTP.
    odd = socket.create_server(("127.0.0.1", 0))
    def nonsense():
        with odd.accept()[0] as c:
            c.recv(4096)
            c.sendall(b"nonsense\r\n\r\n")
    threading.Thread(target=nonsense, daemon=True).start()
    long.rooms["agent-l1"].url = "http://127.0.0.1:%d/mcp" % odd.getsockname()[1]
    expect("an answer that is not HTTP does not end the launcher", long.beats(["agent-l1"]) is False)
    odd.close()
    for n, r in long.rooms.items():
        r.url = whole[n]

    # A launcher that is stopped while its model works takes the model with it.
    alive = lambda: subprocess.run(["pgrep", "-f", str(base / "model.py")], capture_output=True, text=True).stdout.split()
    near = start(laptop)
    world.alice.post("/api/messages", {"group": "lab", "text": "@agent-l2 please work too"})
    expect("a model works", wait_for(lambda: now()["agent-l2"] == "busy" and alive()), now())
    near.send_signal(signal.SIGTERM)
    near.wait(timeout=10)
    expect("stopped while a model works: offline at once, and no model is left", now()["agent-l2"] == "offline" and not alive(), (now(), alive()))
    for value in (0, -1):
        bad = base / "bad.json"
        bad.write_text(json.dumps({**json.loads(laptop.read_text()), "every": value}))
        try:
            L.Launcher(bad)
            expect("every must be above 0", False)
        except SystemExit:
            expect("every must be above 0", True)

    # An older server does not know heartbeats.
    (base / "go").write_text("")                 # agent-l2's question is still open, and may be answered now
    calls = []
    long.rooms["agent-l1"].beat = lambda *a, **k: False
    whole, long.rooms["agent-l1"].call = long.rooms["agent-l1"].call, lambda tool, **k: (calls.append(tool), whole(tool, **k))[1]
    long.step()
    expect("with an older server it is seen as before", "whoami" in calls, calls)


def main():
    world = World(int(os.environ.get("PORT", "8691")))
    try:
        world.people()
        server(world)
        launchers(world)
    finally:
        world.close()
    print("GLON_WORLDS_ROLL_CALL", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
