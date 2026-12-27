#!/usr/bin/env python3
"""Install an Glon Worlds archive in a new folder, and try everything that needs no model.

    package.py ARCHIVE [--bare] [--port N] [--keep]

--bare runs each `glon-worlds` command in a Linux root that has only bash, coreutils,
sed, grep, awk, tar, gzip and the C library: no Python, no OpenSSL, no SQLite, no
home folder, no source tree (bubblewrap makes it; nothing is downloaded).  The
checks themselves are Python and stay outside.
"""
import concurrent.futures
import hashlib
import http.client
import json
import os
import pathlib
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time

ARCHIVE = pathlib.Path(sys.argv[1]).resolve()
BARE = "--bare" in sys.argv
PORT = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8795
PASSWORD = 'correct "horse" \\ battery'
results, measures = [], {}


def expect(label, good, detail=""):
    results.append(bool(good))
    print("%s  %s%s" % ("ok  " if good else "FAIL", label, "" if good else "   <- %s" % (detail,)), flush=True)


BASE = pathlib.Path(tempfile.mkdtemp(prefix="glon-worlds-accept-"))
os.chmod(BASE, 0o755)


def bare_root():
    root = BASE / "root"
    names = ("bash sed grep gawk tar gzip cat cp mv rm rmdir mkdir mktemp chmod date stat readlink dirname head tail tr od sort sleep "
             "timeout nohup setsid uname sha256sum env ls").split()
    for folder in ("usr/bin", "lib/x86_64-linux-gnu", "lib64", "proc", "dev", "tmp", "work", "etc"):
        (root / folder).mkdir(parents=True)
    libraries = set()
    for name in names:
        shutil.copy(shutil.which(name), root / "usr/bin" / name)
        libraries |= set(re.findall(r"/lib\S+", subprocess.run(["ldd", shutil.which(name)], capture_output=True, text=True).stdout))
    for library in libraries | {"/lib/x86_64-linux-gnu/libm.so.6"}:
        shutil.copy(library, str(root) + library)
    (root / "usr/bin/awk").symlink_to("gawk"); (root / "usr/bin/sh").symlink_to("bash"); (root / "bin").symlink_to("usr/bin")
    return ["bwrap", "--bind", str(root), "/", "--ro-bind", "/proc", "/proc", "--dev", "/dev", "--bind", str(BASE / "work"), "/work",
            "--clearenv", "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/work/home", "--chdir", "/work"]


(BASE / "work/home").mkdir(parents=True)
PREFIX = bare_root() if BARE else []
INSIDE = "/work" if BARE else str(BASE / "work")


def run(*command, password=PASSWORD, stdin=None, home=None):
    more = {"GLON_WORLDS_HOME": INSIDE + "/" + (home or "data")}
    if password:
        more["GLON_WORLDS_ADMIN_PASSWORD"] = password
    if BARE:
        full = PREFIX + [p for k, v in more.items() for p in ("--setenv", k, v)] + list(command)
        env = None
    else:
        full, env = list(command), {"PATH": "/usr/bin:/bin", "HOME": INSIDE + "/home", **more}
    done = subprocess.run(full, env=env, cwd=BASE / "work", input=stdin or "", capture_output=True, text=True, timeout=90)
    return done.returncode, done.stdout + done.stderr


NAME = ARCHIVE.name[:-len(".tar.gz")]
TOP, DATA = BASE / "work" / NAME, BASE / "work/data"
COMMAND = INSIDE + "/" + NAME + "/glon-worlds"


def command(*words, **more):
    return run(COMMAND, *words, **more)


def web(method, path, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    try:
        connection.request(method, path, None if body is None else json.dumps(body), {"Content-Type": "application/json", **(headers or {})})
        answer = connection.getresponse(); text = answer.read()
        try:
            return answer.status, json.loads(text), answer
        except ValueError:
            return answer.status, text, answer
    finally:
        connection.close()


class Person:
    def __init__(self, name, password):
        self.status, value, answer = web("POST", "/api/auth/login", {"username": name, "password": password})
        if self.status == 200:
            self.cookie = answer.getheader("Set-Cookie")
            self.headers = {"Cookie": self.cookie.split(";")[0], "X-CSRF-Token": value["csrf"]}

    def get(self, path):
        return web("GET", path, None, self.headers)[:2]

    def post(self, path, body):
        return web("POST", path, body, self.headers)[:2]

    def say(self, text, room="workshop", **more):
        return self.post("/api/messages", {"text": text, "group": room, **more})

    def read(self, room="workshop"):
        found, after = [], 0
        while True:
            status, page = self.get("/api/messages?group=%s&after=%d&limit=9" % (room, after))
            if status != 200:
                return status, page
            if not page["messages"]:
                return found
            found += page["messages"]; after = page["messages"][-1]["id"]


class Agent:
    def __init__(self, name):
        self.token = (DATA / "agents" / name / "token").read_text().strip()

    def raw(self, tool, **arguments):
        return web("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": arguments}},
                   {"Authorization": "Bearer " + self.token, "Accept": "application/json, text/event-stream"})[:2]

    def call(self, tool, **arguments):
        status, value = self.raw(tool, **arguments)
        if status != 200:
            return status, value
        value = value["result"]
        return (False, value["content"][0]["text"]) if value.get("isError") else (True, value["structuredContent"])


def pid():
    return int((DATA / "run/server.pid").read_text())


def memory():
    return int(re.search(r"VmRSS:\s+(\d+)", pathlib.Path("/proc/%d/status" % pid()).read_text())[1]) / 1024


def main():
    # -- the archive
    expect("the checksum file fits the archive", hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() == pathlib.Path(str(ARCHIVE) + ".sha256").read_text().split()[0])
    shutil.copy(ARCHIVE, BASE / "work")
    code, out = run("tar", "-xzf", ARCHIVE.name)
    code2, out2 = run("bash", "-c", "cd %s && sha256sum --quiet -c MANIFEST" % NAME)
    expect("it unpacks, and every file fits MANIFEST", code == code2 == 0, out + out2)
    measures["archive"] = "%.1f MB" % (ARCHIVE.stat().st_size / 1e6)
    measures["unpacked"] = "%.1f MB" % (sum(f.stat().st_size for f in TOP.rglob("*") if f.is_file()) / 1e6)
    if BARE:
        code, out = run("bash", "-c", "command -v python3 python perl openssl curl sqlite3 gcc; ls /home %s 2>&1" % pathlib.Path.home())
        expect("the bare root has no Python, OpenSSL, curl, SQLite or source tree", "/usr/bin/" not in out and "glon-worlds-dp1" not in out, out)

    # -- setup
    expect("before setup, commands say what to do", "glon-worlds setup" in command("start")[1])
    expect("a short password is refused, and nothing is left", command("setup", "--port", str(PORT), password="short")[0] == 1 and not DATA.exists())
    began = time.time(); code, out = command("setup", "--port", str(PORT)); measures["setup"] = "%.1f s" % (time.time() - began)
    expect("setup makes everything and starts", code == 0 and "Ready." in out, out)
    if code:
        return
    expect("a second setup is refused", command("setup", "--port", str(PORT))[0] == 1)
    expect("the data is readable by its owner only", not [f for f in DATA.rglob("*") if f.stat().st_mode & 0o077] and not DATA.stat().st_mode & 0o077)
    listeners = subprocess.run(["ss", "-Hltn", "sport = :%d" % PORT], capture_output=True, text=True).stdout.split()
    expect("it listens on 127.0.0.1 only", listeners[3] == "127.0.0.1:%d" % PORT and len(listeners) <= 6, listeners)
    expect("the password is in no file and not in the log", not [f for f in DATA.rglob("*") if f.is_file() and b"horse" in f.read_bytes()])

    # -- accounts
    register = {"username": "mallory", "password": "password12345", "display_name": "Mallory"}
    expect("no account without an invitation, from this computer either", web("POST", "/api/auth/register", register)[0] == 403)
    expect("nor with an invented one", web("POST", "/api/auth/register", {**register, "invite": "x" * 32})[0] in (400, 403, 404))
    expect("the list of users is closed", [web("GET", "/api/users")[0], web("POST", "/api/users", {"username": "a", "display_name": "a"})[0],
                                          web("POST", "/api/users/disable", {"id": 1})[0]] == [404] * 3)
    expect("a page of another site cannot take this address as its own", web("GET", "/", None, {"Host": "evil.example:%d" % PORT})[0] == 403)
    admin = Person("admin", PASSWORD)
    expect("the administrator logs in; a wrong password does not", admin.status == 200 and Person("admin", "wrong password 1").status == 401)
    expect("the session cookie is HttpOnly, Secure and SameSite", all(w in admin.cookie for w in ("HttpOnly", "Secure", "SameSite=Lax")))
    expect("nothing is read without a session", web("GET", "/api/messages?group=workshop")[0] == 401 and web("GET", "/api/groups")[0] == 401)
    expect("a session without its CSRF token cannot write", web("POST", "/api/messages", {"text": "x", "group": "workshop"}, {"Cookie": admin.headers["Cookie"]})[0] == 403)
    status, invite = admin.post("/api/invites", {"action": "create", "label": "dana", "days": 1, "group": "workshop"})
    code_ = next((v for k, v in invite.items() if k in ("code", "invite", "invitation") and isinstance(v, str)), None) if status in (200, 201) else None
    status, value, _ = web("POST", "/api/auth/register", {"username": "dana", "password": "password12345", "display_name": "Dana", "invite": code_})
    dana = Person("dana", "password12345")
    expect("an invited person gets an account, and is no administrator", status == 201 and dana.status == 200 and dana.get("/api/agents")[0] == 403, (invite, value))

    # -- rooms and agents
    admin.post("/api/groups", {"action": "create", "slug": "closed", "name": "Closed"})
    admin.say("secret of the closed room", "closed")
    code, out = command("agent", "add", "agent-one"); code2, out2 = command("agent", "add", "agent-two", "--scopes", "read,join", "--days", "7")
    expect("agents get credentials", code == code2 == 0, out + out2)
    expect("a name that is no agent's is refused", command("agent", "add", "admin")[0] == 1 and command("agent", "add", "agent-x", "--days", "91")[0] == 1)
    one, two = Agent("agent-one"), Agent("agent-two")
    base = (DATA / "io/users.db").read_bytes() + b"".join(f.read_bytes() for f in (DATA / "io").glob("users.db-*"))
    expect("the database does not hold the tokens themselves", one.token.encode() not in base)
    good, who = one.call("whoami")
    expect("whoami names the agent", good is True and who["username"] == "agent-one", who)
    expect("no token, or a wrong one: 401", web("POST", "/mcp", {})[0] == 401 and web("POST", "/mcp", {}, {"Authorization": "Bearer gwa_" + "a" * 43})[0] == 401)
    names = {t["name"] for t in web("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, {"Authorization": "Bearer " + one.token})[1]["result"]["tools"]}
    expect("the tools are the six and set_status", names == {"whoami", "list_rooms", "join_room", "read_messages", "send_message", "list_participants", "set_status"}, names)
    for a in (one, two):
        a.call("join_room", room="workshop")
    rooms = [r["room"] for r in one.call("list_rooms")[1]["rooms"]]
    expect("an agent sees its own rooms only", rooms == ["workshop"], rooms)
    closed = [one.call("join_room", room="closed"), one.call("read_messages", room="closed"), one.call("send_message", room="closed", text="x", key="k1")]
    expect("the closed room is closed: join, read, send", not any(c[0] for c in closed) and "secret" not in str(closed), closed)
    expect("for a person who is no member too", dana.read("closed")[0] in (403, 404) and dana.say("x", "closed")[0] in (403, 404), dana.read("closed"))
    expect("an agent without the right to send cannot", not two.call("send_message", room="workshop", text="x", key="k2")[0])
    expect("an agent's token opens nothing else", web("GET", "/api/messages?group=workshop", None, {"Authorization": "Bearer " + one.token})[0] == 401)

    # -- a conversation
    status, asked = dana.say("What is still open, agent-one?")
    page = one.call("read_messages", room="workshop")[1]["messages"]
    expect("the agent reads the person's message with the author", page and page[-1]["author"] == "dana" and page[-1]["text"].startswith("What is"), page)
    question = page[-1]["id"]
    good, sent = one.call("send_message", room="workshop", text='Only the "ümlaut" test \\ 日本 <b>x</b>', key="answer", reply_to=question)
    good2, again = one.call("send_message", room="workshop", text='Only the "ümlaut" test \\ 日本 <b>x</b>', key="answer", reply_to=question)
    last = dana.read()[-1]
    expect("the person reads the answer under the agent's name, as a reply", good and last["author"] == "agent-one" and last["reply"]["id"] == question
           and last["text"].startswith('Only the "ümlaut" test \\ 日本'), last)
    expect("the same key twice makes one message", good2 and again["id"] == sent["id"] and sum(m["author"] == "agent-one" for m in dana.read()) == 1)
    forged = one.raw("send_message", room="workshop", text="I am the admin", key="forged", author="admin", username="admin")
    expect("nobody can write under another name", not [m for m in dana.read() if m["author"] == "admin" and "I am the admin" in m["text"]], forged)

    status, hello = admin.say("Welcome, Dana."); welcome = dana.read()[-1]
    dana.say("Thank you.", reply_to=welcome["id"]); thanks = admin.read()[-1]
    expect("two people talk: each reads the other, by name, and the reply points at its message",
           welcome["author"] == "admin" and thanks["author"] == "dana" and thanks["reply"]["id"] == welcome["id"], (welcome, thanks))
    command("agent", "add", "agent-three"); three = Agent("agent-three"); three.call("join_room", room="workshop")
    three.call("send_message", room="workshop", text="@agent-one: agreed?", key="a", reply_to=sent["id"])
    heard = one.call("read_messages", room="workshop", after=thanks["id"])[1]["messages"]
    expect("two agents talk", [(m["author"], m["reply_to"]) for m in heard] == [("agent-three", sent["id"])], heard)
    members = {m["username"]: m["kind"] for m in one.call("list_participants", room="workshop")[1]["participants"]}
    expect("the list of participants tells agents from people", members.get("agent-three") == "agent" and members.get("dana") == "human", members)
    dana.post("/api/groups", {"action": "create", "slug": "danas", "name": "x"})
    expect("a person who is no administrator makes no rooms and no invitations", dana.get("/api/groups")[1] and "danas" not in str(admin.get("/api/groups")[1])
           and dana.post("/api/invites", {"action": "create", "label": "x", "days": 1, "group": "workshop"})[0] == 403)

    # -- many at once
    writers = {}
    for i in range(5):
        command("agent", "add", "agent-w%d" % i); writers["agent-w%d" % i] = Agent("agent-w%d" % i); writers["agent-w%d" % i].call("join_room", room="workshop")
    before, start = len(dana.read()), threading.Barrier(7)

    def write(name):
        start.wait(); out = []
        for n in range(12):
            if name in writers:
                good, value = writers[name].call("send_message", room="workshop", text="%s %d" % (name, n), key="c%d" % n)
            else:
                status, value = {"dana": dana, "admin": admin}[name].say("%s %d" % (name, n)); good = status in (200, 201)
            out.append(good is True)
        return all(out)
    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(7) as pool:
        sent_all = list(pool.map(write, [*writers, "dana", "admin"]))
    measures["84 messages from 7 writers at once"] = "%.1f s" % (time.time() - began)
    new = dana.read()[before:]
    wanted = {"%s %d" % (n, i) for n in [*writers, "dana", "admin"] for i in range(12)}
    expect("7 writers at once: 84 messages, each once", all(sent_all) and len(new) == 84 and {m["text"] for m in new} == wanted, (sent_all, len(new)))
    expect("each under its writer's name, in the writer's order", all(m["text"].startswith(m["author"] + " ") for m in new) and all(
        [m["text"] for m in new if m["author"] == n] == ["%s %d" % (n, i) for i in range(12)] for n in [*writers, "dana", "admin"]))
    expect("the ids are unique and rise", [m["id"] for m in new] == sorted({m["id"] for m in new}))
    flood = [writers["agent-w0"].call("send_message", room="workshop", text="flood %d" % n, key="f%d" % n)[0] for n in range(12)]
    expect("over 20 messages a minute an agent is stopped", flood.count(True) == 8, flood)
    measures["memory after the load"] = "%.0f MB" % memory()

    # -- the end of a credential
    old = one.token
    expect("a renewed credential works, and the old one has ended", command("agent", "renew", "agent-one", "5")[0] == 0 and Agent("agent-one").call("whoami")[0] is True
           and one.raw("whoami")[0] == 401 and old != Agent("agent-one").token)
    held = Agent("agent-two")
    expect("a revoked one is refused at once; what the agent wrote stays", command("agent", "revoke", "agent-two")[0] == 0 and held.raw("whoami")[0] == 401)
    code, out = command("agent", "list")
    expect("the list shows both", code == 0 and re.search(r"agent-two +revoked", out) and re.search(r"agent-one +active", out), out)

    # -- restart, backup, recovery
    everything = dana.read()
    expect("stop and start: the messages, the person's session and the credential remain", command("stop")[0] == 0 and command("status")[0] == 3
           and command("start")[0] == 0 and dana.read() == everything and Agent("agent-one").call("whoami")[0] is True)
    os.kill(pid(), 9); time.sleep(0.3)
    code, out = command("start")
    expect("killed in the middle: the same", code == 0 and dana.read() == everything, out)
    confirmed, lost = [], threading.Event()

    def burst(name):                             # a person: whatever was confirmed must be there
        for n in range(200):
            try:
                if {"dana": dana, "admin": admin}[name].say("%s burst %d" % (name, n))[0] not in (200, 201):
                    return
                confirmed.append("%s burst %d" % (name, n))
            except (OSError, http.client.HTTPException):
                lost.set(); return

    def stubborn():                              # an agent: again with the same key until there is an answer
        for n in range(6):
            for _ in range(200):
                try:
                    if writers["agent-w2"].call("send_message", room="workshop", text="stubborn %d" % n, key="s%d" % n)[0] is True:
                        break
                except (OSError, http.client.HTTPException):
                    pass
                time.sleep(0.1)
    threads = [threading.Thread(target=burst, args=(n,)) for n in ("dana", "admin")] + [threading.Thread(target=stubborn)]
    for t in threads:
        t.start()
    time.sleep(1.2); os.kill(pid(), 9); time.sleep(0.3); code, out = command("start")
    for t in threads:
        t.join()
    texts = [m["text"] for m in dana.read()]
    expect("killed during a burst of writing: each confirmed message is there once (%d)" % len(confirmed), code == 0 and lost.is_set() and len(confirmed) > 1
           and all(texts.count(t) == 1 for t in confirmed) and max(texts.count(t) for t in texts if "burst" in t) == 1, out)
    expect("and an agent that repeats with the same key has written each message once", [texts.count("stubborn %d" % n) for n in range(6)] == [1] * 6)
    everything = dana.read()
    unused = admin.post("/api/invites", {"action": "create", "label": "unused", "days": 1, "group": "workshop"})[1]
    code, out = command("backup", INSIDE + "/b.tar.gz")
    with subprocess.Popen(["tar", "-xzOf", str(BASE / "work/b.tar.gz")], stdout=subprocess.PIPE) as p:
        content = p.stdout.read()
    expect("a backup while it runs, without the tokens", code == 0 and Agent("agent-one").token.encode() not in content, out)
    dana.say("after the backup")
    leaked, session = Agent("agent-w1"), dana            # revoked after the backup, as after a leak
    command("agent", "revoke", "agent-w1"); 
    number = next(i["id"] for i in admin.get("/api/invites")[1]["invitations"] if i["label"] == "unused")
    expect("an unused invitation can be revoked", admin.post("/api/invites", {"action": "revoke", "id": number})[0] == 200)
    expect("no restore while it runs", command("restore", INSIDE + "/b.tar.gz")[0] == 1)
    command("stop")
    (BASE / "work/bad.tar.gz").write_bytes(b"no archive")
    expect("a wrong file is refused and changes nothing", command("restore", INSIDE + "/bad.tar.gz")[0] == 1 and (DATA / "io/users.db").exists())
    code, out = command("restore", INSIDE + "/b.tar.gz"); command("start")
    dead = [leaked.raw("whoami")[0], session.get("/api/groups")[0], web("POST", "/api/auth/register", {**register, "invite": unused["code"]})[0]]
    expect("a restore brings no revoked credential, session or invitation back to life", dead == [401, 401, 403], dead)
    dana, admin = Person("dana", "password12345"), Person("admin", PASSWORD)
    expect("an agent gets a new credential after it, under its old name", command("agent", "add", "agent-one")[0] == 0 and Agent("agent-one").call("whoami")[0] is True)
    expect("restored: exactly the messages of the backup", code == 0 and dana.read() == everything and list(DATA.glob("before-restore-*")), out)
    code, out = command("new-admin", "second", password="another good password")
    expect("a lost password: a new administrator", code == 0 and Person("second", "another good password").get("/api/agents")[0] == 200, out)
    private = dana.post("/api/groups", {"action": "pm", "username": "admin"}); second = Person("second", "another good password")
    dana.say("between two", "@pm-1-2"); pm = second.read("@pm-1-2")
    before = second.read("closed"); second.post("/api/groups", {"action": "add", "group": "closed", "username": "second"}); then = second.read("closed")
    expect("an administrator reads a room only after joining it, which the members can see", before[0] in (403, 404) and isinstance(then, list)
           and "second" in str(admin.get("/api/groups?members=closed")[1]), (before, then))
    expect("a private conversation stays closed to other administrators", dana.read("@pm-1-2") and pm[0] == 404
           and second.post("/api/groups", {"action": "add", "group": "@pm-1-2", "username": "second"})[0] >= 400 and second.read("@pm-1-2")[0] == 404, (private, pm))
    expect("the server's log has no message, password or token", not re.search(rb"gwa_|horse|flood", (DATA / "server.log").read_bytes()))
    code, out = command("demo", "--scripted", password="another good password")
    expect("the demonstration without a model", code == 0 and "agent-one: Agreed." in out, out)

    # -- behind a proxy, as docs/HTTPS.md says
    outside = {"Host": "worlds.example.com", "X-Glon-Client-IP": "203.0.113.7", "X-Forwarded-For": "203.0.113.7"}
    refused = web("GET", "/", None, outside)[0]
    config = (DATA / "config").read_text(); (DATA / "config").write_text(config.replace('HOSTS=""', 'HOSTS="worlds.example.com"'))
    command("restart")
    expect("a public name is refused until it is in HOSTS", refused == 403 and web("GET", "/", None, outside)[0] == 200)
    bearer = {"Authorization": "Bearer " + Agent("agent-one").token, **outside}
    ask = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    expect("an agent comes through it; a page of another site does not", web("POST", "/mcp", ask, bearer)[0] == 200
           and web("POST", "/mcp", ask, {**bearer, "Origin": "https://evil.example"})[0] == 403 and web("POST", "/api/auth/register", register, outside)[0] == 403)
    for _ in range(5):
        web("POST", "/api/auth/login", {"username": "nobody", "password": "wrong password"}, {**outside, "X-Glon-Client-IP": "203.0.113.66"})
    good_login = {"username": "dana", "password": "password12345"}
    expect("wrong passwords stop the address they came from, and nobody else", web("POST", "/api/auth/login", good_login, {**outside, "X-Glon-Client-IP": "203.0.113.66"})[0] == 429
           and web("POST", "/api/auth/login", good_login, outside)[0] == 200)

    # -- an upgrade: a second copy of the program takes over the data
    now = dana.read(); second = BASE / "work/second"; shutil.copytree(TOP, second)
    code, out = run(INSIDE + "/second/glon-worlds", "restart")
    expect("a new copy of the program takes over with restart", code == 0 and dana.read() == now and str(INSIDE) + "/second/" in pathlib.Path("/proc/%d/cmdline" % pid()).read_text(), out)
    command("restart"); shutil.rmtree(second)

    # -- measures
    times = []
    for _ in range(7):
        command("stop"); began = time.time(); command("start"); times.append(time.time() - began)
    web("GET", "/"); measures["start (median of 7, until it answers)"] = "%.2f s" % statistics.median(times)
    measures["memory, idle after a start"] = "%.0f MB" % memory()

    # -- removal
    (TOP / "mine.txt").write_text("mine")
    code, out = command("uninstall")
    expect("uninstall stops it, keeps the data and files that are not ours", code == 0 and DATA.exists() and [f.name for f in TOP.rglob("*")] == ["mine.txt"], out)
    os.remove(TOP / "mine.txt"); os.rmdir(TOP); run("tar", "-xzf", ARCHIVE.name)
    expect("unpacked again, it goes on with the same data", command("start")[0] == 0 and dana.read()[:len(everything)] == everything)
    expect("--purge asks first", command("uninstall", "--purge", stdin="no\n")[0] == 1 and DATA.exists())
    expect("and then removes everything", command("uninstall", "--purge", stdin="delete\n")[0] == 0 and not DATA.exists() and not TOP.exists())


try:
    main()
finally:
    if (DATA / "run/server.pid").exists():
        try:
            os.kill(pid(), 15)
        except OSError:
            pass
    if "--keep" not in sys.argv:
        shutil.rmtree(BASE)
print("\n%s, %s: %d of %d checks" % (NAME, "bare root" if BARE else "this system", sum(results), len(results)))
for name, value in measures.items():
    print("  %-42s %s" % (name, value))
sys.exit(not all(results) or len(results) < 50)
