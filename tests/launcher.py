"""The launcher: its rules, and the whole of it with a real Glon Worlds and a made-up model.

    python3 tests/launcher.py
"""
import subprocess
import shutil
import datetime
import importlib.util
import json
import os
import pathlib
import sys
import tempfile
import time

from worlds import CERT, FAILS, ROOT, World, expect

os.environ["SSL_CERT_FILE"] = str(CERT)
spec = importlib.util.spec_from_file_location("glon_launcher", ROOT / "launcher/launcher.py")
L = importlib.util.module_from_spec(spec)
spec.loader.exec_module(L)

# A model that answers what the file "say" says, and keeps what it was asked.
MODEL = """import json, os, pathlib, sys
here = pathlib.Path(sys.argv[1])
prompt = sys.stdin.read()
with open(here / "asked", "a") as out:
    out.write(json.dumps({"name": sys.argv[2], "prompt": prompt, "env": sorted(os.environ)}) + "\\n")
say = (here / "say").read_text()
if say == "FAIL":
    sys.exit(3)
print(json.dumps({"result": say, "total_cost_usd": 0.01, "usage": {"input_tokens": 900, "output_tokens": 100}}))
"""


def opencode():
    """OpenCode by itself has a shell: only opencode-turn.sh may start it, and an answer after a tool is not sent."""
    with tempfile.TemporaryDirectory() as place:
        place = pathlib.Path(place); program = place / "opencode"
        def ask(version, words, command=ROOT / "launcher/opencode-turn.sh"):
            program.write_text("#!/bin/sh\n[ \"$1\" != --version ] || { echo %s; exit; }\nenv > %s/env; echo \"$@\" > %s/words\ncat <<'X'\n%s\nX\n" % (version, place, place, words)); program.chmod(0o755)
            try:
                return L.ask_model({"prompt": "both", "reads": "opencode", "command": [str(command), "some/model"], "env": {"OPENCODE_BIN": str(program), "XDG_CACHE_HOME": str(place)}, "timeout": 20}, place, "s", "p")[0]
            except L.Failed as e:
                return e
        text = '{"part":{"type":"text","text":"hello"}}'
        for version, alone in (("1.19.6", False), ("opencode v2.6.7", True)):
            got = ask("'%s'" % version, text); env = dict(l.split("=", 1) for l in (place / "env").read_text().splitlines() if "=" in l); words = (place / "words").read_text()
            given = json.loads(env["OPENCODE_CONFIG_CONTENT"])
            expect("%s: no tools, no settings of the person's" % version, got == "hello" and given["permission"] == given["agent"]["build"]["permission"] == {"*": "deny"} and "--agent build" in words
                   and env["XDG_CONFIG_HOME"].startswith(str(place)) and env["OPENCODE_DISABLE_PROJECT_CONFIG"] == "1" and ("--standalone" in words) == alone, (got, words))
        expect("an unknown version is not started", isinstance(ask("9.0.0", text), L.Failed))
        expect("a bare opencode is refused", isinstance(ask("1.19.6", text, program), L.Failed))
        expect("an answer after a tool was used is not sent", isinstance(ask("1.19.6", '{"part":{"type":"tool","tool":"bash","state":{"status":"completed"}}}\n' + text), L.Failed))


def rules():
    names, sources = {"agent-one", "agent-two"}, ["agent-builder"]

    def who(author, text, reply=None, chain=0, number=10, free=None):
        return sorted(L.wanted({"id": number, "author": author, "text": text, "reply_to": reply}, {5: "agent-two", 6: "alice", 7: "agent-codex"},
                               names, names if free is None else free, sources, chain, 3))
    expect("a person names one", who("alice", "What does agent-two think?") == ["agent-two"])
    expect("a person names all", who("alice", "@agents, please look") == ["agent-one", "agent-two"])
    expect("a person answers one", who("alice", "why?", 5) == ["agent-two"])
    expect("a person names nobody: one, in turn", [who("alice", "Hello", number=n) for n in (10, 11)] == [["agent-one"], ["agent-two"]])
    expect("then only one that may", who("alice", "Hello", number=10, free={"agent-two"}) == ["agent-two"])
    expect("no duty here: what names nobody is for the other launcher", who("alice", "Hello", free=set()) == [] and who("agent-builder", "Done.", free=set()) == [] and who("alice", "agent-two?", free=set()) == ["agent-two"])
    expect("a person speaks to an agent of somebody else", who("alice", "@agent-codex, please") == [] and who("alice", "why?", 7) == [])
    expect("an agent's bare name is no call", who("agent-codex", "agent-one is right") == [])
    expect("with @ it is", who("agent-codex", "@agent-one is that right?") == ["agent-one"])
    expect("a longer name is another name", who("alice", "@agent-one-b?") == [])
    expect("an agent answers one", who("agent-one", "no", 5) == ["agent-two"])
    expect("nobody is woken by himself", who("agent-two", "@agent-two", 5) == [])
    expect("a chain of agents ends", who("agent-one", "@agent-two?", chain=3) == [] and who("alice", "@agent-two?", chain=9) == ["agent-two"])
    expect("other agents' talk wakes nobody", who("agent-codex", "Done.") == [])
    expect("a report wakes one", who("agent-builder", "Build finished.") == ["agent-one"])
    expect("a person's order is only an order", who("alice", "agents pause") == []
           and L.order_in({"author": "alice", "text": "@agents: pause!"}) == "pause" and L.order_in({"author": "alice", "text": "agents resume"}) == "resume")
    expect("an agent cannot give it", L.order_in({"author": "agent-one", "text": "agents pause"}) is None)
    expect("nor does a sentence about it", L.order_in({"author": "alice", "text": "should agents pause here?"}) is None)

    old = ["The table should be locked before the row is read, because two agents may claim it at once."]
    expect("nearly the same text repeats", L.repeats("As I said: the table should be locked before the row is read, because two agents may claim it.", old))
    expect("another does not", not L.repeats("The test on Windows failed in the third step; can somebody try 1.2?", old))
    expect("short ones: only the same", L.repeats("Agreed.", ["agreed"]) and not L.repeats("Disagreed.", ["agreed"]))
    closed = [["Mon-Fri", "14:00", "17:00"], ["Mon-Fri", "19:00", "23:00"]]
    def at(day, hour, minute=0):
        end = L.closed_now(closed, datetime.datetime(2026, 12, day, hour, minute))
        return end and end.strftime("%H:%M")
    utc = lambda month, day, hour: L.closed_now([["Mon-Fri", "01:00", "04:00"], ["Mon-Fri", "06:00", "10:00"]], datetime.datetime(2027, month, day, hour), ["2027-01-01", "2027-02-05"]) is None
    expect("closed hours do not count on the open dates, and only there", [utc(1, 1, 1), utc(1, 1, 9), utc(2, 5, 7), utc(1, 4, 1), utc(2, 4, 7), utc(1, 8, 9), utc(1, 4, 5)] == [True, True, True, False, False, False, True])
    bad = 0
    for wrong in ("2027-01-01", ["2027-1-1"], ["2027-02-30"], ["01.01.2027"], [20270101], None):
        try:
            L.dates(wrong)
        except ValueError:
            bad += 1
    expect("a mistyped open date is refused", bad == 6 and L.dates(["2027-01-01"]) and L.dates([]) == [])
    expect("closed hours", [at(28, 13, 59), at(28, 14), at(28, 16, 59), at(28, 17), at(28, 19), at(27, 15)] == [None, "17:00", "17:00", None, "23:00", None])
    expect("an answer is read", L.parse('Here: {"write": true, "reply_to": 5, "text": " x "}', {5}) == (5, "x"))
    expect("an unknown reply is dropped", L.parse('{"write": true, "reply_to": 9, "text": "x"}', {5}) == (None, "x"))
    for bad in ('<\uff5cDSML\uff5cinvoke name=x>', "<tool_call>ls</tool_call>", "<function_call>"):
        try:
            L.parse(json.dumps({"write": True, "text": "I look. " + bad}), set())
            expect("a tool call as text is refused", False, bad)
        except ValueError:
            expect("a tool call as text is refused", True)
    expect("a word about tools is not", L.parse('{"write": true, "text": "Which parameter < 5 does this function take?"}', set()) is not None)
    expect("no wish to write", L.parse('{"write": false, "why": "settled"}', set()) is None)
    for bad in ("I agree", '{"write": "yes"}', '{"write": true}', '{"write": true, "text": "%s"}' % ("é" * 600), "{"):
        try:
            L.parse(bad, set())
            expect("refused: " + bad[:30], False)
        except ValueError:
            expect("refused: " + bad[:30], True)
    lines = [{"type": "step_start", "part": {"type": "step-start"}}, {"type": "text", "part": {"type": "text", "text": "hi"}},
             {"type": "step_finish", "part": {"type": "step-finish", "cost": 0.5, "tokens": {"input": 1, "output": 2, "reasoning": 3, "cache": {"read": 4, "write": 5}}}}]
    expect("OpenCode's output", L.read_opencode("\n".join(map(json.dumps, lines))) == ("hi", 15, 0.5))
    lines = [{"type": "item.completed", "item": {"type": "agent_message", "text": "hi"}}, {"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 2}}]
    expect("Codex's output", L.read_codex("\n".join(map(json.dumps, lines))) == ("hi", 7, 0))

    answers = {"/branches?per_page=100": [{"name": "main", "commit": {"sha": "b"}}, {"name": "new", "commit": {"sha": "c"}}, {"name": "old", "commit": {"sha": "o"}}],
               "/compare/a...b": {"commits": [{"commit": {"message": "Fix it\n\nlong"}}]}, "/commits/c": {"commit": {"message": "Start"}}}
    fetch, L.fetch = L.fetch, lambda url: answers[url.removeprefix("https://api.github.com/repos/x/y")]
    expect("news of the repository", L.repository_news("x/y", {"main": "a", "old": "o"})[0] ==
           [{"branch": "main", "commits": ["Fix it"]}, {"branch": "new", "commits": ["Start"]}])
    expect("the first look is no news", L.repository_news("x/y", None) == ([], {"main": "b", "new": "c", "old": "o"}))
    L.fetch = fetch


def whole(world):
    world.people()
    base = world.base
    (base / "model.py").write_text(MODEL)
    agents = []
    for name in ("agent-one", "agent-two"):
        agent = world.agent(name, ["lab"])
        agent.call("join_room", room="lab")
        (base / name).write_text(agent.token)
        (base / name).chmod(0o600)
        agents.append({"name": name, "token_file": str(base / name), "reads": "claude", "pause": 0, "turns": 4, "messages": 50,
                       "command": [sys.executable, str(base / "model.py"), str(base), name]})
    builder = world.agent("agent-builder", ["lab"])
    builder.call("join_room", room="lab")
    config = {"home": str(base / "home"), "url": "https://localhost:%d" % world.port, "room": "lab", "settle": 0, "zone": "Pacific/Auckland", "chain": 3,
              "sources": ["agent-builder"], "min_free_mb": 0, "agents": agents}
    (base / "config.json").write_text(json.dumps(config))
    os.environ["SECRET_OF_OURS"] = "x"
    fresh = lambda: L.Launcher(base / "config.json")
    asked = lambda: [json.loads(line) for line in (base / "asked").read_text().splitlines()] if (base / "asked").exists() else []
    said = lambda text: (base / "say").write_text(text if isinstance(text, str) else json.dumps(text))
    write = lambda text, **more: said({"write": True, "text": text, **more})
    person = lambda text, **more: world.alice.post("/api/messages", {"group": "lab", "text": text, **more})[1]["id"]
    rows = lambda: world.db("SELECT author,text,reply_to FROM messages WHERE group_slug='lab' ORDER BY id")
    state = lambda: {a["username"]: a for a in world.alice.get("/api/messages?group=lab&after=0&agents=1")[1]["agents"]}

    person("An old message, before the launcher.")
    launcher = fresh()
    for duty, wanted in ((["agent-one"], ["agent-one"]), ([], []), (["agent-two"], ["agent-two"])):
        (base / "config.json").write_text(json.dumps({**config, "duty": duty, "home": str(base / ("duty-%d" % len(str(duty))))}))
        one = fresh(); one.state["seen"] = 0; one.read()
        expect("duty %s" % duty, sorted(one.state["waiting"]) == wanted, one.state["waiting"])
    try:
        (base / "config.json").write_text(json.dumps({**config, "duty": ["agent-x"]})); fresh(); expect("duty for an unknown agent", False)
    except SystemExit:
        expect("duty for an unknown agent", True)
    (base / "config.json").write_text(json.dumps(config))
    launcher.check()
    launcher.step()
    launcher.step()
    expect("what was there before is no question", asked() == [] and len(rows()) == 1)
    expect("both are seen", all(state()[n]["seen"] < 10 and state()[n]["note"] == "" for n in ("agent-one", "agent-two")), state())

    number = person("agent-two: how large is a cell?")
    write("A cell has 8 bytes.", reply_to=number)
    launcher.step()
    launcher.step()
    expect("a named agent answers once", rows()[1:] == [("alice", "agent-two: how large is a cell?", None), ("agent-two", "A cell has 8 bytes.", number)], rows())
    one = asked()[0]
    expect("it got the messages and the question", "An old message" in one["prompt"] and str(number) in one["prompt"])
    token = (base / "agent-two").read_text()
    expect("but no credential and nothing of our surroundings", token not in json.dumps(one) and "SECRET_OF_OURS" not in one["env"], one["env"])

    count = len(rows())
    person("agent-two, and again, how large?")
    launcher.step()
    expect("the same answer is not sent a second time", len(rows()) == count + 1, rows()[-2:])
    said({"write": False, "why": "settled"})
    person("agent-two, thanks")
    launcher.step()
    expect("silence is an answer", len(rows()) == count + 2)

    # Too little memory for a turn: the question waits, and the page says why.  The server keeps and shows it.
    short = "waiting for free memory on its computer"
    shown = lambda: [(a["state"], a["note"] or "") for a in sorted(world.alice.get("/api/messages?after=0&agents=all")[1]["agents"], key=lambda a: a["username"])
                     if a["username"] in ("agent-one", "agent-two")]
    real, clock, late = launcher.memory_free, time.monotonic, [0]
    least, launcher.config["min_free_mb"] = launcher.config["min_free_mb"], 820
    most, launcher.agents["agent-two"]["turns"] = launcher.agents["agent-two"]["turns"], 40
    launcher.memory_free = lambda: 400
    launcher.step()
    expect("memory short for a moment is no news", shown() == [("available", "")] * 2, shown())
    turns, count, duty = len(asked()), len(rows()), dict(launcher.state["waiting"])
    write("Yes, still working.")
    number = person("agent-two, are you still working?")
    launcher.step()
    expect("a question that waits for memory: said at once", shown() == [("paused", short)] * 2 and len(asked()) == turns, shown())
    expect("the question is kept, and who is asked does not change", launcher.state["waiting"] == {**duty, "agent-two": [number]} and launcher.held("agent-two") == (None, ""), launcher.state["waiting"])
    def health():
        ran = subprocess.run([sys.executable, str(ROOT / "launcher/launcher.py"), "health", str(base / "config.json")], capture_output=True, text=True)
        return json.loads(ran.stdout), ran.stdout
    got, text = health()
    expect("health, for a program: short of memory, since when, and one question waits", got["memory"]["short"] and abs(got["memory"]["since"] - time.time()) < 60 and abs(got["saved"] - time.time()) < 60
           and got["agents"]["agent-two"] == {"state": "paused", "why": "memory", "until": None, "waiting": 1, "asking": False}, got)
    expect("health shows no message and no credential", "still working" not in text and token not in text and "gwa_" not in text, text)
    again = fresh(); again.memory_free = lambda: 400; again.config["min_free_mb"] = 820; again.step()
    expect("a restart while it waits: the question is kept, and the page still says why", again.state["waiting"].get("agent-two") == [number] and again.state["short"] == got["memory"]["since"] and shown() == [("paused", short)] * 2, (again.state["waiting"], shown()))
    launcher = again
    launcher.agents["agent-two"]["turns"] = 40
    launcher.state["paused"] = True; launcher.step()
    expect("a pause by a person goes before it", shown() == [("paused", "paused by a person")] * 2, shown())
    launcher.state["paused"] = False; launcher.memory_free = lambda: 5000
    launcher.step()
    expect("memory is free: the answer, and available at once", rows()[-1][:2] == ("agent-two", "Yes, still working.") and len(asked()) == turns + 1 and shown() == [("available", "")] * 2, (rows()[-1], shown()))
    L.time.monotonic = lambda: clock() + late[0]
    try:
        launcher.memory_free = lambda: 400
        launcher.step(); late[0] = 61; launcher.step()
        expect("short for a minute, and no question: said too", shown() == [("paused", short)] * 2, shown())
        launcher.memory_free = lambda: 5000
        launcher.step(); first = shown(); late[0] = 122; launcher.step()
        expect("free for a minute: available", first == [("paused", short)] * 2 and shown() == [("available", "")] * 2, (first, shown()))
    finally:
        L.time.monotonic = clock
    launcher.memory_free, launcher.config["min_free_mb"], launcher.agents["agent-two"]["turns"] = real, least, most

    # A restart while the model works: a real launcher, ended as systemd ends it.  The question is asked again, and answered once.
    slow = json.loads((base / "config.json").read_text())
    for one in slow["agents"]:
        one.update(turns=40, command=[sys.executable, "-c", "import pathlib,sys,time; pathlib.Path(sys.argv[1]).write_text('x'); time.sleep(50)", str(base / "works")])
    (base / "slow.json").write_text(json.dumps({**slow, "every": 1}))
    launcher.save(); count = len(rows())
    number, later = person("agent-two, does this outlive a restart?"), None
    process = subprocess.Popen([sys.executable, str(ROOT / "launcher/launcher.py"), "run", str(base / "slow.json")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    end = time.monotonic() + 20
    while not (base / "works").exists() and time.monotonic() < end:
        time.sleep(0.1)
    later = person("agent-two, and this, written meanwhile?")
    process.terminate(); process.wait(20)
    left = json.loads((base / "home/state.json").read_text())
    expect("ended while the model works: the question is in the file", (base / "works").exists() and left["asking"] == {"name": "agent-two", "ids": [number]} and len(rows()) == count + 2, left["asking"])
    launcher = fresh(); launcher.agents["agent-two"]["turns"] = 40
    write("It does outlive one."); turns = len(asked())
    launcher.step(); launcher.step()
    expect("after the restart both are answered, once", len(asked()) == turns + 1 and "Messages %d, %d may need" % (number, later) in asked()[-1]["prompt"] and rows()[-1][:2] == ("agent-two", "It does outlive one.")
           and len(rows()) == count + 3 and launcher.state["asking"] is None and not launcher.state["waiting"], (asked()[-1]["prompt"][-300:], rows()[count:]))
    real, launcher.rooms["agent-two"].newest = launcher.rooms["agent-two"].newest, lambda: (_ for _ in ()).throw(ConnectionError("away"))
    number = person("agent-two, and when the server is away?"); write("Also then.")
    try:
        launcher.step(); expect("the server is away", False)
    except ConnectionError:
        launcher.rooms["agent-two"].newest = real
    launcher.step()
    expect("the server went away before the model was asked: answered later", rows()[-1][:2] == ("agent-two", "Also then."), rows()[-1])

    # Two agents that would go on for ever.
    launcher.agents["agent-one"]["turns"] = launcher.agents["agent-two"]["turns"] = 40
    person("@agent-one start please")
    before = len(rows())
    words = ["alpha beta gamma", "delta epsilon zeta", "eta theta iota", "kappa lambda my", "ny xi omikron", "pi rho sigma", "tau phi chi", "psi omega eins"]
    for index, text in enumerate(words):
        write("%s %d @agent-%s?" % (text, index, "two" if index % 2 == 0 else "one"))
        launcher.step()
    expect("a chain of agents ends by itself", len(rows()) == before + 4, rows()[before:])
    write("nine ten eleven")
    person("agent-one, one more")
    launcher.step()
    expect("a person's word starts it again", rows()[-1][:2] == ("agent-one", "nine ten eleven"), rows()[-1])

    person("agents pause")
    launcher.step()
    turns = len(asked())
    person("agent-one? agent-two?")
    launcher.step()
    expect("pause: nobody is asked, and the page says so", len(asked()) == turns and {a["note"] for n, a in state().items() if n != "agent-builder"} == {"paused by a person"}, state())
    launcher = fresh()
    expect("a restart keeps it", launcher.state["paused"])
    launcher.agents["agent-two"]["turns"] = 40
    person("agents resume")
    launcher.step()
    write("twelve thirteen fourteen")
    person("agent-two, are you there?")
    launcher.step()
    expect("resume", rows()[-1][:2] == ("agent-two", "twelve thirteen fourteen") and state()["agent-two"]["note"] == "", (rows()[-1], state()))

    # The limits are again those of the file: 4 turns a day, and both had more.
    launcher = fresh()
    turns = len(asked())
    person("agent-two, more")
    launcher.step()
    expect("the daily limit holds, also after a restart", len(asked()) == turns and state()["agent-two"]["note"].startswith("resting until tomorrow"), state())
    launcher.now = lambda: datetime.datetime.now(launcher.zone) + datetime.timedelta(days=1)
    write("the next day has come")
    launcher.step()
    expect("the next day the question is answered", rows()[-1][:2] == ("agent-two", "the next day has come"), rows()[-1])
    for what, value in (("tokens", 10 ** 6), ("dollars", 1), ("messages", 50)):
        launcher.day("agent-one")[what] = value
        expect("a daily limit of " + what, launcher.held("agent-one")[0] == "daily limit of " + what)
        launcher.day("agent-one")[what] = 0

    launcher.now = lambda: datetime.datetime(2027, 1, 5, 3, tzinfo=launcher.zone)
    launcher.agents["agent-one"]["closed_utc"] = [["Mon", "13:00", "16:00"]]
    expect("closed hours are UTC, and the note is in the room's own time", launcher.held("agent-one") == ("closed hours", "not available until 05:00"),
           launcher.held("agent-one"))
    today = launcher.now().astimezone(datetime.timezone.utc).strftime("%Y-%m-%d")
    launcher.agents["agent-one"]["open_dates"] = [today]
    expect("on an open date the agent is not held", launcher.held("agent-one")[0] != "closed hours", launcher.held("agent-one"))
    launcher.agents["agent-one"]["open_dates"] = []; launcher.agents["agent-one"]["closed_utc"] = []
    launcher.now = lambda: datetime.datetime.now(launcher.zone) + datetime.timedelta(days=1)

    # A program that hangs, and has put a server into a session of its own, as OpenCode does.
    hangs = pathlib.Path(tempfile.mkdtemp()); (hangs / "a").mkdir()
    code = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)'],start_new_session=True,stdout=subprocess.DEVNULL); open(%r,'w').write(str(p.pid)); time.sleep(60)" % str(hangs / "pid")
    other = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], start_new_session=True)
    try:
        L.ask_model({**L.AGENT, "command": [sys.executable, "-c", code], "prompt": "none", "reads": "claude", "timeout": 2}, hangs / "a", "s", "p"); late = ""
    except L.Failed as e:
        late = str(e)
    time.sleep(.3); left = pathlib.Path("/proc/%s/stat" % (hangs / "pid").read_text())
    expect("a model that hangs is ended with its server, and nothing else is", late.startswith("no answer in 2 s") and (not left.exists() or ") Z" in left.read_text()) and other.poll() is None, late)
    other.kill(); other.wait(); shutil.rmtree(hangs)

    # A program that fails.
    said("FAIL")
    person("agent-one, hello?")
    turns = len(asked())
    for _ in range(6):
        launcher.step()
    expect("three failures, then a rest", len(asked()) == turns + 3 and "failed" in state()["agent-one"]["note"], (len(asked()) - turns, state()))
    write("back again with news")
    launcher.state["rest"] = {}
    launcher.step()
    expect("the question still waited", rows()[-1][:2] == ("agent-one", "back again with news"), rows()[-1])
    said("I think that is fine.")
    count = len(rows())
    person("agent-one, please answer")
    launcher.step()
    expect("what is no JSON is not sent", len(rows()) == count + 1)

    # The server is away between asking and sending; then the message is there once.
    write("a message for later")
    launcher.state["out"] = {"name": "agent-one", "reply_to": None, "text": "once only", "key": "k1"}
    launcher.save()
    again = fresh()
    launcher.send()
    again.now = launcher.now
    again.send()
    expect("a crash while sending: stored once", [r[1] for r in rows()].count("once only") == 1)
    world.stop()
    try:
        launcher.step()
        expect("a server that is away", False)
    except ConnectionError:
        expect("a server that is away", True)
    world.start()

    # Proposals.
    launcher = fresh()
    launcher.now = lambda: datetime.datetime.now(launcher.zone).replace(hour=12) + datetime.timedelta(days=2)
    launcher.config["proposals"] = 1
    said({"write": False})
    launcher.step()
    launcher.state["news"], launcher.state["waiting"], launcher.state["chain"] = [], {}, 0
    for agent in launcher.agents.values():
        agent["propose_at"] = "09:00"
    turns = len(asked())
    launcher.step()
    expect("without news there is no proposal, and nobody is asked", len(asked()) == turns)
    builder.call("send_message", room="lab", text="Report: the new build is out.")
    write("Proposal: test the restore each month.")
    launcher.step()                              # the comment on the report, by one
    launcher.step()
    write("Proposal: another matter entirely, please.")
    launcher.step()
    launcher.step()
    made = [r for r in rows() if r[1].startswith("Proposal")]
    expect("news: one comment at most and one proposal a day", len(made) == 2, made)
    kinds = [(u["kind"], u["result"]) for u in map(json.loads, (base / "home/usage.jsonl").read_text().splitlines())]
    expect("each was asked once, and what repeats the other was held back", [r for k, r in kinds if k == "proposal"] ==
           ["not sent: it repeats an earlier message", "writes"], kinds[-6:])

    (base / "backups").mkdir()
    launcher.config["alerts"] = [{"folder": str(base / "backups"), "files": "*.age", "hours": 30, "agent": "agent-one", "text": "Backup warning:"}]
    launcher.step()
    launcher.step()
    expect("a missing backup is told once a day", [r[1] for r in rows()].count("Backup warning: There is none.") == 1)
    (base / "backups/x.age").write_text("x")
    launcher.state["alerted"] = {}
    count = len(rows())
    launcher.step()
    expect("a fresh one is not", not any("Backup" in r[1] for r in rows()[count:]))
    text = (base / "home/state.json").read_text() + (base / "home/usage.jsonl").read_text()
    expect("no credential in its files", token not in text and (base / "agent-one").read_text() not in text)
    launcher.usage()


def main():
    rules()
    opencode()
    world = World(int(os.environ.get("PORT", "8681")))
    try:
        whole(world)
    finally:
        world.close()
    print("GLON_WORLDS_MCP_LAUNCHER", "FAIL" if FAILS else "PASS")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
