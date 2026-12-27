#!/usr/bin/env python3
"""Make the history of glon-worlds from the Glon repository.

    extract-history.py SOURCE-REPOSITORY NEW-FOLDER [LAST-COMMIT]

Takes the commits that changed Glon Worlds, with their dates and messages, and
only the files named in MAP, at their new places.  Nothing else is copied: a file
that is not in MAP cannot get into the new repository.  The same input gives the
same commits.  Two chains are joined: development up to W5.7, and the published
W5.10 with what follows it (W5.8 to W5.10 were published as one commit).
"""
import os
import re
import subprocess
import sys

SOURCE, NEW = sys.argv[1], sys.argv[2]
FIRST_CHAIN, BASELINE, RUNTIME = "4bb8036b", "92d37ec6", "fc8176ab"
LAST = sys.argv[3] if len(sys.argv) > 3 else "3be0b97"

APP = {
    "examples/glon-worlds-g3b/server.glon": "app/server.glon",
    "examples/glon-worlds-g3b/sessions.glon": "app/sessions.glon",
    "examples/glon-worlds-g3b/web/index.html": "web/index.html",
    "examples/glon-worlds-g3b/web/app.css": "web/app.css",
    "examples/glon-worlds-g3b/web/app-admin.js": "web/app-admin.js",
    "examples/glon-worlds-mcp/mcp.glon": "app/mcp.glon",
    "modules/file-queue.glon": "app/file-queue.glon",
    "examples/glon-worlds-mcp/Caddyfile": "deploy/Caddyfile",
    "examples/glon-worlds-mcp/README.md": "docs/CONNECTOR.md",
    "examples/glon-worlds-mcp/CONNECTING.md": "docs/CLIENTS.md",
    "examples/glon-worlds-mcp/launcher/launcher.py": "launcher/launcher.py",
}
TESTS = (("tests/glon-worlds-mcp/", "tests/"), ("tests/support/glon-worlds-w5.7.3/scripts/", "tests/support/"),
         ("tests/glon-worlds-w5.7/", "tests/regression/"), ("tests/glon-worlds-w5.9/", "tests/regression/"), ("tests/glon-worlds-m11b/", "tests/regression/"))
NOT = {"tests/glon-worlds-mcp/move.py"}           # it rehearsed the move of one production server
PATCHED = ("glon_http.c", "glon_http.h", "modules/http.glon")
AUTHORS = {"Zhaoshirong": ("Zhaoshirong", "gchiu@users.noreply.github.com"), "Graham Chiu": ("Graham Chiu", "gchiu@users.noreply.github.com")}


def git(where, *words, data=None, env=None):
    done = subprocess.run(["git", "-C", where, *words], input=data, capture_output=True, env={**os.environ, **(env or {})})
    if done.returncode:
        raise SystemExit("git %s: %s" % (" ".join(words[:3]), done.stderr.decode()))
    return done.stdout


def place(path, tests):
    if path in APP:
        return APP[path]
    if tests and path not in NOT:
        for old, new in TESTS:
            if path.startswith(old):
                return new + path[len(old):]
    return None


def commits(last, first=None):
    paths = list(APP) + [t for t, _ in TESTS] + list(PATCHED if first else ())
    span = [last] + (["^" + first] if first else [])
    return git(SOURCE, "log", "--reverse", "--topo-order", "--no-merges", "--format=%H", *span, "--", *paths).decode().split()


os.makedirs(NEW)
git(NEW, "init", "-q", "-b", "main")
base = git(SOURCE, "rev-parse", BASELINE).decode().strip()
chain = commits(FIRST_CHAIN) + [base] + commits(LAST, base)
parent, tree_before, blobs = None, None, {}
for commit in chain:
    later = commit == base or subprocess.run(["git", "-C", SOURCE, "merge-base", "--is-ancestor", base, commit]).returncode == 0
    lines = []
    for line in git(SOURCE, "ls-tree", "-r", commit).decode().splitlines():
        info, path = line.split("\t")
        mode, _, blob = info.split()
        new = place(path, later)
        if new:
            if blob not in blobs:
                blobs[blob] = git(NEW, "hash-object", "-w", "--stdin", data=git(SOURCE, "cat-file", "blob", blob)).decode().strip()
            lines.append("%s %s\t%s" % (mode, blobs[blob], new))
    if later and commit != base:
        patch = git(SOURCE, "diff", "--no-color", "--no-ext-diff", "--full-index", RUNTIME, commit, "--", *PATCHED)
        if patch and subprocess.run(["git", "-C", SOURCE, "merge-base", "--is-ancestor", RUNTIME, commit]).returncode == 0:
            blob = git(NEW, "hash-object", "-w", "--stdin", data=patch).decode().strip()
            lines.append("100644 %s\truntime/patches/0001-request-headers.patch" % blob)
    env = {"GIT_INDEX_FILE": os.path.abspath(NEW) + "/.git/index.new"}
    if os.path.exists(env["GIT_INDEX_FILE"]):
        os.remove(env["GIT_INDEX_FILE"])
    git(NEW, "update-index", "--add", "--index-info", data=("\n".join(lines) + "\n").encode(), env=env)
    tree = git(NEW, "write-tree", env=env).decode().strip()
    if tree == tree_before:
        continue
    who, mail, when, message = git(SOURCE, "log", "-1", "--format=%an%x00%ae%x00%aI%x00%B", commit).decode().split("\0")
    who, mail = AUTHORS.get(who, (who, mail))
    message = re.sub(r"^(Claude-Session: .*|Private until .*)\n?", "", message, flags=re.M)
    message = re.sub(r"\n{3,}", "\n\n", message).strip() + "\n\nFrom rebol-substrate-experiment %s\n" % commit[:12]
    names = {"GIT_AUTHOR_NAME": who, "GIT_AUTHOR_EMAIL": mail, "GIT_AUTHOR_DATE": when,
             "GIT_COMMITTER_NAME": who, "GIT_COMMITTER_EMAIL": mail, "GIT_COMMITTER_DATE": when}
    parent = git(NEW, "commit-tree", tree, *(["-p", parent] if parent else []), data=message.encode(), env=names).decode().strip()
    tree_before = tree
git(NEW, "update-ref", "refs/heads/main", parent)
os.remove(os.path.abspath(NEW) + "/.git/index.new")
git(NEW, "reset", "-q", "--hard")
print("%d commits, main is %s" % (len(git(NEW, "rev-list", "main").split()), parent))
