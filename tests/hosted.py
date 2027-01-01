"""Agents that administrators create on the page and computers run: the server's rules, and host.py with a made-up model.

    python3 tests/hosted.py [server] [host]
"""
import hashlib
import json
import os
import pathlib
import secrets
import signal
import subprocess
import sys
import tempfile
import time

from worlds import CERT, FAILS, ROOT, World, expect

PRESETS = [{"id": "quick", "label": "Quick", "provider": "Test", "turns": 20, "ready": True}, {"id": "gone", "label": "Gone", "provider": "Test", "turns": 5, "ready": False}]
sha = lambda text: hashlib.sha256(text.encode()).hexdigest()


class Computer:
    """What host.py says to the server, by hand"""
    def __init__(self, world):
        self.world, self.token = world, "gwh_" + secrets.token_hex(32)

    def post(self, path, body, token=None, **headers):
        return self.world.request("POST", "/api/host/" + path, body, {"Authorization": "Bearer " + (token or self.token), **headers})

    def ask(self, agent, name="laptop"):
        return self.post("ask", {"name": name, "hash": sha(self.token)}, agent.token)

    def sync(self, **body):
        return self.post("sync", body)

    def enrol(self, name):
        token = "gwa_" + secrets.token_hex(32)
        return self.post("enrol", {"agent": name, "hash": sha(token)})[0], token


def server(world):
    carol, alice = world.carol, world.alice
    one, two = world.agent("agent-one", ["lab"]), world.agent("agent-two", ["lab"])
    reader = world.agent("agent-reader", ["lab"], ["read"])
    works = lambda token: world.request("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "whoami", "arguments": {}}}, {"Authorization": "Bearer " + token})
    admin = lambda **body: carol.post("/api/agents", body)
    want = {"action": "host", "username": "agent-new", "display_name": "New", "preset": "quick", "room": "lab", "about": "Look for errors.", "turns": 9, "duty": False}
    lap, vps = Computer(world), Computer(world)

    expect("a computer asks with an agent's credential", lap.ask(one)[:2] == (200, {"ok": True, "code": sha(lap.token)[:8]}), lap.ask(one)[:2])
    expect("nobody else can: no token, a reader, a wrong one", [lap.post("ask", {"name": "x", "hash": "a" * 64}, t)[0] for t in (reader.token, "gwa_" + "0" * 64)] == [403, 403] and world.request("POST", "/api/host/ask", {})[0] == 401)
    bad = [lap.post("ask", b, one.token)[0] for b in ({}, {"name": "<b>", "hash": "a" * 64}, {"name": "x", "hash": "A" * 64}, {"name": "x" * 33, "hash": "a" * 64}, {"name": 5, "hash": "a" * 64}, "nonsense", {"name": "x"})]
    expect("a question with wrong values is refused", all(b in (400, 403) for b in bad), bad)
    expect("nor from a browser's page", lap.post("ask", {"name": "x", "hash": "a" * 64}, one.token, Origin="https://evil.example")[0] == 401)
    expect("before an administrator says yes it gets nothing", lap.sync(presets=PRESETS, agents=[])[1] == {"approved": False, "agents": []}, lap.sync()[1])
    listed = admin and carol.get("/api/agents")[1]["hosts"]
    host = listed[0]["id"]
    expect("administrators see who asks, with its code", len(listed) == 1 and (listed[0]["name"], listed[0]["approved"], listed[0]["asked_by"], listed[0]["code"]) == ("laptop", False, "agent-one", sha(lap.token)[:8]), listed)
    expect("no agent can be put on it yet", admin(**want, host=host)[0] == 400)
    expect("only an administrator approves", alice.post("/api/agents", {"action": "approve-host", "id": host})[0] == 403 and alice.post("/api/agents", {**want, "host": host})[0] == 403 and carol.post("/api/agents", {"action": "approve-host", "id": 999})[0] == 404)
    expect("approve", admin(action="approve-host", id=host)[0] == 200 and lap.sync()[1] == {"approved": True, "agents": []})

    for label, change in {"a command as preset": {"preset": "bash -c id"}, "a preset it does not have": {"preset": "other"}, "one whose program is missing": {"preset": "gone"}, "no such room": {"room": "nowhere"}, "a private conversation": {"room": "@pm-1-2"},
                          "a person's name": {"username": "alice"}, "a path as name": {"username": "agent-../x"}, "a name with capitals": {"username": "agent-X"}, "a long name": {"username": "agent-" + "x" * 27}, "an agent that exists": {"username": "agent-one"},
                          "no turns": {"turns": 0}, "too many turns": {"turns": 201}, "turns as text": {"turns": "9"}, "no duty": {"duty": None}, "a long text": {"about": "\u00e9" * 301}, "another computer": {"host": 999}, "a change of nothing": {"change": True}}.items():
        status, value, _ = admin(**{**want, "host": host, **change})
        expect("refused: " + label, status == 400 and value["error"], (status, value))
    expect("nothing of that is left", carol.get("/api/agents")[1]["hosted"] == [] and one.rpc("tools/list")[0] == 200)
    expect("a computer cannot help itself to an agent", lap.enrol("agent-new")[0] == 403 and lap.enrol("agent-one")[0] == 403 and not world.db("SELECT 1 FROM users WHERE username='agent-new'") and one.rpc("tools/list")[0] == 200)

    status, value, _ = admin(**want, host=host)
    expect("an administrator gives it one", status == 201, value)
    given = lap.sync()[1]["agents"]
    expect("the computer gets names and numbers, no command and no secret", given == [{"name": "agent-new", "preset": "quick", "room": "lab", "about": "Look for errors.", "turns": 9, "duty": False, "run": True, "credential": "", "ends": None}], given)
    vps.ask(two, "vps"); other = [h["id"] for h in carol.get("/api/agents")[1]["hosts"] if h["name"] == "vps"][0]; admin(action="approve-host", id=other); vps.sync(presets=PRESETS)
    expect("another computer does not see it, nor gets its credential", vps.sync()[1]["agents"] == [] and vps.enrol("agent-new")[0] == 403)
    status, first = lap.enrol("agent-new")
    me = json.loads(works(first)[1]["result"]["content"][0]["text"])
    expect("the computer makes the credential, for this room only", status == 200 and me["rooms"] == ["lab"] and me["username"] == "agent-new" and me["scopes"] == ["read", "join", "send"], me)
    expect("the server never had it", first.encode() not in (world.io / "users.db").read_bytes() and lap.token.encode() not in (world.io / "users.db").read_bytes() and first not in str(carol.get("/api/agents")[1]))
    status, second = lap.enrol("agent-new")
    expect("a new one ends the old one", status == 200 and works(first)[0] == 401 and works(second)[0] == 200 and lap.sync()[1]["agents"][0]["credential"] == sha(second))
    lap.sync(agents=[{"name": "agent-new", "state": "running", "why": ""}, {"name": "agent-one", "state": "running", "why": "x"}, {"name": 5}, 7])
    vps.sync(agents=[{"name": "agent-new", "state": "problem", "why": "I lie"}])
    seen = carol.get("/api/agents")[1]["hosted"][0]
    expect("the page learns the state from its own computer only", (seen["state"], seen["why"], seen["disabled"]) == ("running", "", False), seen)

    admin(action="disable", username="agent-new")
    expect("stopped: no access at once, and the computer is told", works(second)[0] == 401 and lap.sync()[1]["agents"][0]["run"] is False and lap.enrol("agent-new")[0] == 403)
    admin(action="enable", username="agent-new"); expect("started again", works(second)[0] == 200 and lap.sync()[1]["agents"][0]["run"] is True)
    admin(**{**want, "host": host, "change": True, "turns": 3, "about": ""})
    expect("changing its turns keeps the credential", works(second)[0] == 200 and lap.sync()[1]["agents"][0]["turns"] == 3)
    admin(**{**want, "host": host, "change": True, "room": "private"})
    expect("another room: the old credential ends", works(second)[0] == 401 and lap.sync()[1]["agents"][0]["credential"] == "")
    third = lap.enrol("agent-new")[1]; expect("and a new one is for that room only", json.loads(works(third)[1]["result"]["content"][0]["text"])["rooms"] == ["private"])
    admin(**{**want, "host": other, "change": True})
    expect("moved to another computer: the first has nothing any more", works(third)[0] == 401 and lap.sync()[1]["agents"] == [] and lap.enrol("agent-new")[0] == 403 and vps.enrol("agent-new")[0] == 200)
    number = world.db("SELECT MAX(t.id) FROM agent_tokens t JOIN users u ON u.id=t.user_id WHERE username='agent-new'")[0][0]
    admin(action="revoke", id=number)
    expect("a credential that a person revoked is not made again", vps.sync()[1]["agents"][0]["credential"] == "revoked" and vps.enrol("agent-new")[0] == 403)
    expect("remove", admin(action="remove", username="agent-new")[0] == 200 and admin(action="remove", username="agent-new")[0] == 404 and vps.sync()[1]["agents"] == [] and vps.enrol("agent-new")[0] == 403)
    expect("a removed one can be created again", admin(**want, host=host)[0] == 201)
    status, fourth = lap.enrol("agent-new"); expect("and works", status == 200 and works(fourth)[0] == 200)
    expect("agents that were not made here cannot be removed so", admin(action="remove", username="agent-one")[0] == 404 and one.rpc("tools/list")[0] == 200)
    for n in range(7):
        admin(**{**want, "username": "agent-n%d" % n, "host": host})
    expect("at most 8 on a computer", admin(**{**want, "username": "agent-n8", "host": host})[0] == 400 and len(lap.sync()[1]["agents"]) == 8)
    expect("remove a computer: it and its agents are out at once", admin(action="remove-host", id=host)[0] == 200 and lap.sync()[0] == 401 and works(fourth)[0] == 401 and lap.enrol("agent-n1")[0] == 403 and vps.sync()[0] == 200)
    expect("the others go on", one.rpc("tools/list")[0] == two.rpc("tools/list")[0] == 200)
    again = [Computer(world), Computer(world)]; [c.ask(one, "again") for c in again]
    expect("one open question of an agent at a time", [h["code"] for h in carol.get("/api/agents")[1]["hosts"] if not h["approved"]] == [sha(again[1].token)[:8]])
    expect("a computer's token opens nothing else", works(lap.token)[0] == works(again[1].token)[0] == 401 and world.request("GET", "/api/agents", None, {"Authorization": "Bearer " + vps.token})[0] == 401)
    world.stop(); world.start(); expect("all is there after a restart", vps.sync()[1]["approved"] is True)


MODEL = """import json, os, pathlib, sys, time
here = pathlib.Path(sys.argv[1]); prompt = sys.stdin.read()
with open(here / "asked", "a") as out:
    out.write(json.dumps({"system": sys.argv[2], "prompt": prompt, "env": sorted(os.environ), "at": [time.time(), (time.sleep(1.5), time.time())[1]]}) + "\\n")
print(json.dumps({"result": json.dumps({"write": True, "reply_to": None, "text": "Hosted answer %d." % time.time_ns()}), "total_cost_usd": 0.001, "usage": {"input_tokens": 10, "output_tokens": 10}}))
"""


def settings(world, place, asker, **more):
    """host.json with two presets of a made-up model"""
    (place / "model.py").write_text(MODEL); token = place / "asker.token"; token.write_text(asker.token); token.chmod(0o600)
    preset = {"label": "Quick", "provider": "Test", "command": [sys.executable, str(place / "model.py"), str(place), "{system}"], "prompt": "stdin", "reads": "claude", "turns": 6, "tokens": 1000, "dollars": 0.1, "messages": 6, "pause": 0}
    config = {"name": "test computer", "url": "https://localhost:%d" % world.port, "home": str(place / "home"), "ask_with": str(token), "every": 1, "min_free_mb": 1, "max_agents": 3, "launcher": {"every": 1, "settle": 0},
              "presets": [{"id": "quick", **preset}, {"id": "gone", **preset, "command": ["/nowhere/model"]}, {"id": "breaks", **preset, "command": [sys.executable, "-c", "raise SystemExit(3)"]}], **more}
    (place / "host.json").write_text(json.dumps(config)); return place / "host.json"


def begin(path, log):
    return subprocess.Popen([sys.executable, "-B", str(ROOT / "launcher/host.py"), "run", str(path)], stdout=open(log, "a"), stderr=subprocess.STDOUT, env={**os.environ, "SSL_CERT_FILE": str(CERT)}, start_new_session=True)


def until(what, seconds=25):
    end = time.time() + seconds
    while time.time() < end:
        got = what()
        if got:
            return got
        time.sleep(0.2)
    return None


def host(world):
    carol, alice = world.carol, world.alice
    asker = world.agent("agent-asker", ["lab"])
    admin = lambda **body: carol.post("/api/agents", body)
    listed = lambda: carol.get("/api/agents")[1]
    say = lambda text, room="lab": alice.post("/api/messages", {"group": room, "text": text})[1]["id"]
    texts = lambda name, room="lab": [m["text"] for m in carol.get("/api/messages?group=%s&after=0" % room)[1]["messages"] if m["author"] == name]
    state = lambda name: next(((h["state"], h["why"]) for h in listed()["hosted"] if h["username"] == name), None)
    alive = lambda: [l for l in subprocess.run(["pgrep", "-af", str(place)], capture_output=True, text=True).stdout.splitlines() if "launcher.py" in l]
    with tempfile.TemporaryDirectory() as place:
        place = pathlib.Path(place); log = place / "log"; path = settings(world, place, asker)
        process = begin(path, log)
        try:
            mine = until(lambda: next((h for h in listed()["hosts"] if h["name"] == "test computer"), None))
            expect("the computer asks by itself, and logs the code that the page shows", mine and not mine["approved"] and "code " + mine["code"] in log.read_text(), log.read_text())
            admin(action="approve-host", id=mine["id"])
            offered = until(lambda: next((h["presets"] for h in listed()["hosts"] if h["id"] == mine["id"] and h["approved"] and h["presets"]), None))
            expect("it offers its presets without commands", [(p["id"], p["ready"]) for p in offered] == [("quick", True), ("gone", False), ("breaks", True)] and "model.py" not in json.dumps(offered), offered)
            want = {"action": "host", "display_name": "Hosted", "host": mine["id"], "preset": "quick", "room": "lab", "about": "Your part: $(touch %s/bad) `id` {both}" % place, "turns": 50, "duty": False}
            began = time.time(); admin(**want, username="agent-h1")
            expect("created on the page, it runs without anybody touching the computer", until(lambda: state("agent-h1") == ("running", "")), (state("agent-h1"), log.read_text()[-900:]))
            print("   seconds until it ran: %.1f" % (time.time() - began))
            until(lambda: listed()["hosted"][0]["now"] == "available"); say("@agent-h1, are you there?")
            expect("and answers in its room", until(lambda: texts("agent-h1")), log.read_text()[-900:])
            asked = json.loads((place / "asked").read_text().splitlines()[0])
            expect("the text about its part reaches the model as text", "$(touch" in asked["system"] and not (place / "bad").exists())
            expect("no credential reaches the model", "gwa_" not in json.dumps(asked) and "gwh_" not in json.dumps(asked) and not [e for e in asked["env"] if "TOKEN" in e or "KEY" in e], asked["env"])
            made = json.loads((place / "home/agents/agent-h1/launcher.json").read_text())
            expect("this computer's limits are the upper ones", made["agents"][0]["turns"] == 6 and made["agents"][0]["tokens"] == 1000, made)
            files = [f for f in (place / "home").rglob("*") if f.is_file() and f.stat().st_mode & 0o077]
            expect("its files are for the owner only, and no log has a credential", not files and "gwa_" not in log.read_text() and "gwh_" not in log.read_text(), files)

            admin(**{**want, "username": "agent-h2", "duty": True}); until(lambda: state("agent-h2") == ("running", "")); until(lambda: all(h["now"] == "available" for h in listed()["hosted"]))
            before = len((place / "asked").read_text().splitlines()); say("@agents, one word each.")
            until(lambda: len((place / "asked").read_text().splitlines()) >= before + 2)
            spans = sorted(json.loads(l)["at"] for l in (place / "asked").read_text().splitlines()[before:before + 2])
            expect("two agents, but one model at a time", len(spans) == 2 and spans[1][0] >= spans[0][1], spans)

            admin(**{**want, "username": "agent-h3", "preset": "breaks"})
            until(lambda: state("agent-h3") == ("running", "")); say("@agent-h3?"); time.sleep(4)
            expect("a model that fails leaves the others running", state("agent-h1") == state("agent-h2") == ("running", ""), listed()["hosted"])
            admin(**{**want, "username": "agent-h4"})
            expect("more than this computer allows is refused, and said", until(lambda: (state("agent-h4") or ("",))[0] == "problem") and "at most 3" in state("agent-h4")[1], state("agent-h4"))
            admin(action="remove", username="agent-h4"); admin(action="remove", username="agent-h3")
            expect("removed: nothing of it stays here", until(lambda: not (place / "home/agents/agent-h3").exists() and len(alive()) == 2), alive())

            admin(action="disable", username="agent-h1")
            expect("stopped on the page: its program ends", until(lambda: len(alive()) == 1 and state("agent-h1") == ("stopped", "")), (alive(), state("agent-h1")))
            admin(action="enable", username="agent-h1"); expect("and starts again", until(lambda: len(alive()) == 2 and state("agent-h1") == ("running", "")), state("agent-h1"))
            carol.post("/api/groups", {"action": "add", "group": "private", "username": "alice"}); admin(**{**want, "username": "agent-h1", "room": "private", "change": True})
            until(lambda: state("agent-h1") == ("running", "") and json.loads((place / "home/agents/agent-h1/launcher.json").read_text())["room"] == "private"); time.sleep(2)
            say("@agent-h1, here?", "private"); expect("moved to another room, it answers there", until(lambda: texts("agent-h1", "private")), log.read_text()[-900:])

            child = int(alive()[0].split()[0]); os.kill(child, signal.SIGKILL)
            expect("a launcher that dies is started again", until(lambda: len(alive()) == 1, 5) and until(lambda: len(alive()) == 2 and child not in [int(l.split()[0]) for l in alive()], 30), alive())
            token = place / "home/agents/agent-h2/token"; first = token.read_text()
            world.db("UPDATE agent_tokens SET expires_at=strftime('%s','now')+86400 WHERE token_hash=?", sha(first))
            expect("a credential is renewed before it ends", until(lambda: token.exists() and token.read_text() != first and state("agent-h2") == ("running", "")) and world.db("SELECT revoked_at IS NOT NULL FROM agent_tokens WHERE token_hash=?", sha(first)) == [(1,)])
            token.write_text("gwa_" + "0" * 64); expect("a damaged one is made anew", until(lambda: token.read_text() != "gwa_" + "0" * 64 and state("agent-h2") == ("running", "")))
            until(lambda: len(alive()) == 2)         # the new credential has started it again
            world.stop(); time.sleep(3); running = len(alive()); world.start()
            expect("without the server the agents wait, and go on after it", running == 2 and until(lambda: state("agent-h2") == ("running", "") and len(alive()) == 2, 40), (running, log.read_text()[-600:]))

            process.terminate(); process.wait(30)
            expect("told to end, it ends all", not alive(), alive())
            process = begin(path, log); expect("after a restart all run again, without a new yes", until(lambda: len(alive()) == 2, 30), log.read_text()[-600:])
            admin(action="remove-host", id=mine["id"])
            expect("a removed computer stops everything, and does not ask again by itself", until(lambda: not alive(), 40) and not time.sleep(3) and not [h for h in listed()["hosts"] if h["name"] == "test computer"], (alive(), listed()["hosts"]))
        finally:
            process.terminate()
            try:
                process.wait(30)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)

    # What the server could say, if it were in bad hands
    sys.path.insert(0, str(ROOT / "launcher")); import host as H
    with tempfile.TemporaryDirectory() as place:
        place = pathlib.Path(place); h = H.Host(settings(world, place, asker)); started = []
        h.post = lambda *a: {"ok": True}; real, H.subprocess.Popen = H.subprocess.Popen, lambda command, **k: started.append(command)
        good = {"name": "agent-x", "preset": "quick", "room": "lab", "about": "", "turns": 5, "duty": False, "run": True, "credential": "", "ends": None}
        outside = place / "keep"; outside.mkdir(); (outside / "file").write_text("x")
        for label, change in {"a command": {"preset": ["bash", "-c", "id"]}, "an unknown preset": {"preset": "bash"}, "a room as path": {"room": "../../x"}, "turns as text": {"turns": "5"}, "true as turns": {"turns": True}, "no text": {"about": None}, "a long text": {"about": "x" * 601},
                              "a missing program": {"preset": "gone"}, "nothing": {"room": None}, "duty as text": {"duty": "yes"}}.items():
            h.follow([{**good, **change}]); expect("refused here too: " + label, h.states["agent-x"][0] == "problem" and not started, (h.states, started))
        h.follow([{**good, "name": n} for n in ("../keep", "agent-../keep", "agent-", "alice", None, 5)]); expect("names that are paths are not looked at", not started and h.states == {} and (outside / "file").exists(), h.states)
        given = h.settings({**good, "command": ["bash"], "env": {"X": "1"}, "token_file": "/etc/passwd", "closed_utc": [], "tokens": 10 ** 9, "agents": []})["agents"][0]
        expect("further settings from the server have no effect", given["command"][1].endswith("model.py") and given["env"] == {} and given["tokens"] == 1000 and "home/agents" in given["token_file"], given)
        H.subprocess.Popen = real


def main():
    parts = [a for a in sys.argv[1:] if a in ("server", "host")] or ["server", "host"]
    world = World(int(os.environ.get("PORT", 8697)))
    try:
        world.people()
        for part in parts:
            globals()[part](world)
    finally:
        world.close()
        print("HOSTED", "FAIL" if FAILS else "PASS")


if __name__ == "__main__":
    main()
    sys.exit(1 if FAILS else 0)
