"""Reports that development workers submit for review, for launcher.py.

A worker is an agent that an administrator put into "submissions" of the settings,
with a repository, branches, paths and reviewers.  If it posts a link to a report there,
github_broker.py finds the exact commit and file, and each reviewer is asked once.

WHAT KEEPS IT FROM RUNNING AWAY
  - one review for each content of a file and reviewer, whatever commit, path, message or
    worker it comes from; a newer revision takes the place of one that still waits
  - "reviews_day" for a worker, "file_day" for one file: further ones wait for the next day
  - reviews use at most half of what a reviewer may use in a day, and none starts that might
    go past a limit; persons' questions come first
  - a reviewer is never a worker, and no agent of this launcher is: a review starts no review
  - at most 8 reports of a worker wait, and 2 attempts are made at a review

Nothing that a review says is carried out by this program: it is a message, no more.
States: new, waiting, asking; then reviewed, duplicate, superseded, refused or failed.
"""
import time

from github_broker import Later, Unavailable

LIVE = ("new", "waiting", "asking")
SHARE = 0.5                      # of a reviewer's daily limits, for reviews
WAITING, KEPT, TRIES = 8, 200, 2
AGAIN, GIVE_UP = 600, 86400      # seconds: between two tries to reach GitHub, and until it is given up
WHAT = ("turns", "tokens", "dollars", "messages")


class Reports:
    def __init__(self, launcher, log):
        self.launcher, self.broker, self.log = launcher, launcher.broker, log
        self.state = launcher.state.setdefault("reports", {})
        self.state.setdefault("items", [])
        self.state.setdefault("done", {})        # what was reviewed: "reviewer repository blob" -> message that submitted it
        for rule in self.broker.submissions:
            if rule["worker"] in launcher.agents:
                raise SystemExit('"submissions": %s is an agent of this launcher, and cannot be a worker' % rule["worker"])
            for name in rule["reviewers"]:
                if name not in launcher.agents:
                    raise SystemExit('"submissions": the reviewer %s is not in "agents"' % name)
                agent, need = launcher.agents[name], self.need(name)
                if any(need[what] > agent[what] * SHARE for what in ("turns", "tokens", "messages")):
                    raise SystemExit('"submissions": the daily limits of %s are too small for a review' % name)

    # -- budgets

    def need(self, name):
        """What one more turn may take: a full question, or the dearest of this day."""
        most = self.launcher.day(name).get("most", {})
        return {"turns": 1, "messages": 1, "dollars": most.get("dollars", 0),
                "tokens": max(self.broker.limits["context_bytes"] // 3 + 4000, most.get("tokens", 0))}

    def room(self, name, turns=1):
        """True if the reviewer has room for so many turns, in its limits and in the share of reviews."""
        day, agent, need = self.launcher.day(name), self.launcher.agents[name], self.need(name)
        used = day.get("reviews", {})
        for what in WHAT:
            more = need[what] * (1 if what == "messages" else turns)
            if day[what] + more > agent[what] or used.get(what, 0) + more > agent[what] * SHARE:
                return False
        return True

    def used(self, name, **amounts):
        used = self.launcher.day(name).setdefault("reviews", {})
        for what, amount in amounts.items():
            used[what] = used.get(what, 0) + amount

    # -- the queue

    def live(self):
        return [i for i in self.state["items"] if i["state"] in LIVE]

    def end(self, item, state, why=""):
        item.update(state=state, why=why)
        self.log("report in message %d for %s: %s%s" % (item["message"], item["reviewer"], state, why and ", " + why))
        # The worker also spoke to the reviewer: then this is an ordinary message, under the ordinary limits.
        same = [i for i in self.state["items"] if (i["message"], i["reviewer"]) == (item["message"], item["reviewer"])]
        waiting = self.launcher.state["waiting"]
        if item["named"] and state in ("duplicate", "refused") and not any(i["state"] in LIVE + ("reviewed",) for i in same) \
                and item["message"] not in waiting.get(item["reviewer"], []):
            waiting.setdefault(item["reviewer"], []).append(item["message"])
        over = [i for i in self.state["items"] if i["state"] not in LIVE][:-KEPT]
        self.state["items"] = [i for i in self.state["items"] if i not in over]

    def take(self, message, named):
        """Queue what a message submits; GitHub is not asked yet.  Gives the reviewers that will have it."""
        taken = set()
        for rule, link, why in self.broker.submitted(message["author"], message["text"]):
            if why:
                self.log("report in message %d: refused, %s" % (message["id"], why))
                continue
            for name in rule["reviewers"]:
                if sum(i["worker"] == message["author"] for i in self.live()) >= WAITING:
                    self.log("report in message %d: refused, %d reports of this worker wait already" % (message["id"], WAITING))
                    continue
                self.state["items"].append({"message": message["id"], "reply_to": message.get("reply_to"), "worker": message["author"], "reviewer": name, "link": list(link),
                                            "named": name in named, "state": "new", "why": "", "at": time.time(), "after": 0, "tries": 0})
                self.log("report in message %d: queued for %s" % (message["id"], name))
                taken.add(name)
        return taken

    def key(self, item):
        return "%s %s %s" % (item["reviewer"], item["repository"].lower(), item["blob"])

    def later(self, item, why):
        if time.time() - item["at"] > GIVE_UP:
            return self.end(item, "refused", why)
        item.update(after=time.time() + AGAIN, why=why)
        self.log("report in message %d: again later, %s" % (item["message"], why))

    def resolve(self):
        """One new report: its exact commit and file, and if it was reviewed already."""
        item = next((i for i in self.state["items"] if i["state"] == "new" and i["after"] <= time.time()), None)
        if not item:
            return
        try:
            item.update(self.broker.resolve(item))
        except Later as error:
            return self.later(item, str(error))
        except Unavailable as error:
            return self.end(item, "refused", str(error))
        if self.key(item) in self.state["done"]:
            return self.end(item, "duplicate", "this content was reviewed after message %d" % self.state["done"][self.key(item)])
        others = [i for i in self.live() if i is not item and i["state"] != "new"]
        same = next((i for i in others if self.key(i) == self.key(item)), None)
        if same:
            return self.end(item, "duplicate", "it waits already, from message %d" % same["message"])
        item.update(state="waiting", why="")
        for old in others:
            if old["state"] == "waiting" and old["message"] < item["message"] and all(old[k] == item[k] for k in ("worker", "reviewer", "repository", "path")):
                self.end(old, "superseded", "by message %d" % item["message"])

    def hold(self, item):
        """Why this report cannot be reviewed now, or None"""
        rule = self.broker.rule(item)
        if not rule:
            return None                          # it was taken out of the settings: review() finds that and says so
        today = self.launcher.now().date().isoformat()
        begun = [i for i in self.state["items"] if i.get("day") == today and i is not item]
        if item.get("day") != today:
            if sum(i["worker"] == item["worker"] for i in begun) >= rule["reviews_day"]:
                return "daily limit of reviews for the worker"
            if sum((i["reviewer"], i.get("repository"), i.get("path")) == (item["reviewer"], item["repository"], item["path"]) for i in begun) >= rule["file_day"]:
                return "daily limit of reviews of one file"
        if not self.room(item["reviewer"]):
            return "the reviewer's daily share for reviews is used"
        return None

    def work(self):
        """One review, if one may be made now.  True if a model was asked."""
        for item in [i for i in self.state["items"] if i["state"] in ("waiting", "asking") and i["after"] <= time.time()]:
            why = self.hold(item)
            if why or not self.launcher.ready(item["reviewer"]):
                if why and why != item["why"]:
                    item["why"] = why
                    self.log("report in message %d waits: %s" % (item["message"], why))
                continue
            if item["tries"] >= TRIES:           # also after a crash in the middle
                self.end(item, "failed", "no review after %d attempts" % TRIES)
                continue
            try:
                reading = self.broker.review(item)
            except Later as error:
                self.later(item, str(error))
                continue
            except Unavailable as error:
                self.end(item, "refused", str(error))
                continue
            before = [i for i in self.state["items"] if i.get("answer") and all(i.get(k) == item[k] for k in ("reviewer", "repository", "path"))]
            self.launcher.review(item, reading, before[-1]["answer"] if before else None)
            if item["state"] == "asking" and item["tries"] >= TRIES:
                self.end(item, "failed", "no review after %d attempts" % TRIES)
            return True
        return False

    def begin(self, item):
        """The model is about to be asked.  Saved before it is, so that a crash counts as an attempt."""
        item.update(state="asking", why="", tries=item["tries"] + 1, day=self.launcher.now().date().isoformat())

    def written(self, item):
        """The review is about to be sent: from here on it exists, also after a crash."""
        item.update(state="reviewed", why="")
        self.state["done"][self.key(item)] = item["message"]
        for old in list(self.state["done"])[:-2000]:
            del self.state["done"][old]

    def sent(self, mark, number):
        """number: the review's message, or None if the server refused it"""
        for item in self.state["items"]:
            if [item["message"], item["reviewer"], item.get("blob")] == mark and item["state"] == "reviewed":
                if number:
                    item["answer"] = number
                else:
                    self.state["done"].pop(self.key(item), None)
                    self.end(item, "failed", "the server refused the message")

    def lines(self):
        """For "launcher.py reviews": what was submitted, and what became of it"""
        yield "%-8s %-11s %-28s %-14s %s" % ("message", "state", "worker", "reviewer", "report")
        for i in self.state["items"]:
            yield "%-8d %-11s %-28s %-14s %s%s%s" % (
                i["message"], i["state"], i["worker"], i["reviewer"], "%s @ %s: %s" % (i["repository"], i["commit"][:12], i["path"]) if i.get("commit") else "/".join(i["link"]),
                " - review: message %d" % i["answer"] if i.get("answer") else "", " - " + i["why"] if i["why"] else "")
