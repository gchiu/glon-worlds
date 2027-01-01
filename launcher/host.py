#!/usr/bin/env python3
"""Run the agents that administrators create on the page of Glon Worlds, on this computer.

    host.py run CONFIG.json      go on for ever (systemd starts this)
    host.py check CONFIG.json    the models that this computer offers; asks nobody

An administrator chooses a computer, one of its "presets", a room and a few limits.  This
program asks the server every few seconds which agents it shall have, and runs launcher.py
for each of them: the model has no tools, and all rules and limits of the launcher hold.

WHAT THE SERVER CAN MAKE IT DO: start or stop an agent with a preset of THIS file, in a room, with a
text about its part, and with fewer turns than the preset allows.  Commands, programs, folders,
variables and the higher limits are in this file only.  What does not fit is refused, and said so.

CREDENTIALS are made here and stay here, in files that only you can read; the server gets their
SHA-256.  The first start asks to be let in, with the credential of an agent that you have
already ("ask_with").  An administrator then sees this computer on the page, with the
code that this program logs, and says yes.  An agent's credential is renewed a week before it ends.
"""
import fcntl
import hashlib
import json
import os
import pathlib
import re
import secrets
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import launcher
from launcher import log

DEFAULTS = {"every": 15, "zone": "UTC", "subject": "software", "min_free_mb": 500, "max_agents": 4, "launcher": {}}
OF_PRESET = {"id", "label", "command", "prompt", "reads", "env", "closed_utc", "open_dates", "turns", "tokens", "dollars", "messages", "pause", "timeout", "provider"}
WEEK = 7 * 86400


class Out(Exception):
    """The server does not know this computer, or an administrator removed it."""


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def private(path, text):
    """Write a file that only its owner can read, all or nothing"""
    new = path.with_name(path.name + ".part")
    new.unlink(missing_ok=True)
    with os.fdopen(os.open(new, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as out:
        out.write(text)
    os.replace(new, path)


class Host:
    def __init__(self, path):
        self.config = {**DEFAULTS, **json.loads(pathlib.Path(path).read_text())}
        self.url, self.name = self.config["url"].rstrip("/"), self.config["name"]
        if not re.fullmatch(r"[A-Za-z0-9 _.-]{1,32}", self.name):
            raise SystemExit('"name" of this computer: at most 32 letters, digits, spaces and _.-')
        self.home = pathlib.Path(self.config["home"]).expanduser()
        self.home.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.presets = {}
        for one in self.config["presets"]:
            if set(one) - OF_PRESET or not re.fullmatch(r"[a-z0-9-]{1,32}", one.get("id", "")) or one["id"] in self.presets or not one.get("command") or one.get("reads") not in launcher.READERS:
                raise SystemExit("the preset %r needs id, label, command and reads, and has only known settings" % one.get("id"))
            self.presets[one["id"]] = {**launcher.AGENT, **one}
            launcher.dates(self.presets[one["id"]]["open_dates"])
        self.children, self.states, self.fails, self.told = {}, {}, {}, (None, 0)

    # -- the server

    def post(self, path, body, token):
        request = urllib.request.Request(self.url + "/api/host/" + path, json.dumps(body).encode(), {
            "Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "glon-launcher"})
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as error:
            if error.code == 401:
                raise Out() from None
            if error.code in (400, 403, 404):
                raise launcher.Refused("the server refused it (%d)" % error.code) from None
            raise ConnectionError("HTTP %d" % error.code) from None
        except (OSError, ValueError) as error:
            raise ConnectionError(type(error).__name__) from None

    def offer(self):
        """What the page may show of the presets: no commands"""
        return [{"id": p["id"], "label": str(p["label"])[:40], "provider": launcher.provider_of(p), "turns": p["turns"], "closed_utc": p["closed_utc"],
                 "ready": bool(shutil.which(os.path.expanduser(p["command"][0])))} for p in self.presets.values()]

    def token(self):
        return (self.home / "host.token").read_text()

    def ask(self):
        """A new token for this computer; an administrator must say yes to it."""
        token = "gwh_" + secrets.token_hex(32)
        agent = launcher.Room(self.url, "", self.config["ask_with"]).token
        code = self.post("ask", {"name": self.name, "hash": sha(token)}, agent)["code"]
        private(self.home / "host.token", token)
        self.told = (None, 0)
        log("this computer asks to be let in, with the code %s: an administrator says yes on the page" % code)

    def sync(self):
        offer, body = self.offer(), {"agents": [{"name": n, "state": s, "why": w} for n, (s, w) in self.states.items()]}
        if self.told[0] != offer or time.time() - self.told[1] > 3600:
            body["presets"] = offer
        found = self.post("sync", body, self.token())
        if "presets" in body:
            self.told = (offer, time.time())
        return found

    # -- the agents

    def folder(self, name):
        return self.home / "agents" / name

    def settings(self, one):
        """launcher.py's settings for an agent, or a ValueError.  Everything from the server is looked at here."""
        preset = self.presets.get(one.get("preset"))
        if not preset:
            raise ValueError("this computer has no such preset")
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", str(one.get("room"))) or type(one.get("turns")) is not int or not 1 <= one["turns"] <= 200 \
                or not isinstance(one.get("about"), str) or len(one["about"].encode()) > 600 or not isinstance(one.get("duty"), bool):
            raise ValueError("the settings from the server were not understood")
        if not shutil.which(os.path.expanduser(preset["command"][0])):
            raise ValueError("the program of this model is not installed")
        turns, folder = min(one["turns"], preset["turns"]), self.folder(one["name"])
        agent = {k: v for k, v in preset.items() if k not in ("id", "label")}
        agent.update(name=one["name"], token_file=str(folder / "token"), about=one["about"], turns=turns, messages=min(turns, preset["messages"]), propose_at=None,
                     command=[os.path.expanduser(preset["command"][0]), *preset["command"][1:]])
        return {"settle": 20, "every": 30, "chain": 6, **self.config["launcher"], "url": self.url, "room": one["room"], "home": str(folder / one["room"]), "zone": self.config["zone"], "subject": self.config["subject"],
                "min_free_mb": self.config["min_free_mb"], "model_lock": str(self.home / "model.lock"), "duty": [one["name"]] if one["duty"] else [], "proposals": 0, "agents": [agent]}

    def credential(self, one):
        """The file with a credential that the server accepts.  True if it is another one than before."""
        file = self.folder(one["name"]) / "token"
        new = file.with_name("token.new")
        good = one["credential"]
        if good and (one["ends"] or 0) > time.time() + WEEK:
            if file.exists() and sha(file.read_text()) == good:
                return False
            if new.exists() and sha(new.read_text()) == good:      # the answer to enrol was lost
                os.replace(new, file)
                return True
        token = "gwa_" + secrets.token_hex(32)
        private(new, token)
        self.post("enrol", {"agent": one["name"], "hash": sha(token)}, self.token())
        os.replace(new, file)
        log(one["name"], "has a new credential")
        return True

    def stop(self, name):
        child = self.children.pop(name, None)
        if child and child["process"].poll() is None:
            child["process"].terminate()
            try:
                child["process"].wait(15)
            except subprocess.TimeoutExpired:
                child["process"].kill()
                child["process"].wait()
            log(name, "stopped")

    def start(self, one):
        """Make it run as the server wants, and say (state, why)."""
        name = one["name"]
        if not one["run"]:
            self.stop(name)
            self.fails.pop(name, None)
            return "stopped", ""
        if one["credential"] == "revoked":
            self.stop(name)
            return "problem", "its credential was revoked: remove the agent and create it again"
        settings = json.dumps(self.settings(one), indent=1)
        self.folder(name).mkdir(mode=0o700, parents=True, exist_ok=True)
        fresh, child = self.credential(one), self.children.get(name)
        if child and child["process"].poll() is None and child["settings"] == settings and not fresh:
            if time.time() - child["at"] > 120:
                self.fails.pop(name, None)
            return "running" if time.time() - child["at"] > 2 else "starting", ""
        if child and child["process"].poll() is not None and child["settings"] == settings:     # it ended by itself
            count, again = self.fails.get(name, (0, 0))
            if not child.get("seen"):
                child["seen"] = True
                count, again = count + 1, time.time() + min(15 * 2 ** count, 600)
                self.fails[name] = count, again
                log(name, "ended by itself, exit %s" % child["process"].returncode)
            if time.time() < again:
                return "problem", "it ended by itself (%d times), and is started again" % count
        self.stop(name)
        room = launcher.Room(self.url, one["room"], str(self.folder(name) / "token"))
        room.call("join_room", room=one["room"])
        path = self.folder(name) / "launcher.json"
        private(path, settings)
        process = subprocess.Popen([sys.executable, "-B", str(pathlib.Path(__file__).resolve().parent / "launcher.py"), "run", str(path)], stdin=subprocess.DEVNULL)
        self.children[name] = {"process": process, "settings": settings, "at": time.time()}
        log(name, "started with", one["preset"], "in", one["room"])
        return "starting", ""

    def follow(self, wanted):
        """Do what the server's list says.  An agent with a problem does not keep the others from running."""
        wanted = [one for one in wanted if re.fullmatch(r"agent-[a-z0-9-]{1,26}", str(one.get("name")))]
        names = {one["name"] for one in wanted}
        for name in set(self.children) - names:
            self.stop(name)
        for folder in (self.home / "agents").glob("*"):          # taken from this computer: its credential has ended
            if folder.name not in names:
                shutil.rmtree(folder)
                log(folder.name, "was removed")
        states, running = {}, 0
        for one in wanted:
            try:
                running += one.get("run") is True
                if running > self.config["max_agents"] and one.get("run"):
                    self.stop(one["name"])
                    raise ValueError("this computer runs at most %d agents" % self.config["max_agents"])
                states[one["name"]] = self.start(one)
            except (ValueError, KeyError, TypeError) as error:
                self.stop(one["name"])
                states[one["name"]] = "problem", str(error) if type(error) is ValueError else "the settings from the server were not understood"
            except launcher.Refused as error:
                states[one["name"]] = "problem", str(error)
        self.fails = {n: f for n, f in self.fails.items() if n in names}
        changed = states != self.states
        self.states = states
        return changed

    def stop_all(self):
        for child in self.children.values():
            if child["process"].poll() is None:
                child["process"].terminate()
        for name in list(self.children):
            self.stop(name)

    def step(self):
        if not (self.home / "host.token").exists():
            self.ask()
        found = self.sync()
        if not found["approved"]:
            return
        if self.follow(found["agents"]):
            self.sync()                                          # the page learns it at once

    def run(self):
        lock = open(self.home / "lock", "w")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("another host.py uses %s" % self.home) from None
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
        log("%s offers: %s" % (self.name, ", ".join(p["id"] + ("" if p["ready"] else " (not installed)") for p in self.offer())))
        wait, first = self.config["every"], True
        try:
            while True:
                try:
                    self.step()
                    wait, first = self.config["every"], False
                except Out:
                    self.stop_all()
                    self.states = {}
                    if not first:
                        log("an administrator removed this computer. To ask again, start this program again.")
                        while True:                              # not an end: systemd would start it, and it would ask again and again
                            time.sleep(3600)
                    (self.home / "host.token").unlink(missing_ok=True)
                    first = False
                    continue
                except (ConnectionError, launcher.Refused) as error:     # the agents that run go on
                    wait = min(wait * 2, 120)
                    log("the server: %s; again in %d s" % (error, wait))
                time.sleep(wait)
        finally:
            self.stop_all()

    def check(self):
        for p in self.offer():
            log("%-20s %-20s %-10s %s" % (p["id"], p["label"], p["provider"], "ready" if p["ready"] else "its program is not installed"))


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 3 or sys.argv[1] not in ("run", "check"):
        raise SystemExit(__doc__)
    getattr(Host(sys.argv[2]), sys.argv[1])()
