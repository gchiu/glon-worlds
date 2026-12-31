"""A made-up api.github.com for tests: the read-only calls that launcher/github_broker.py makes, answered from a real Git
repository, and ways to misbehave."""
import http.client
import http.server
import json
import os
import pathlib
import re
import subprocess
import threading
import time
import urllib.parse


class Repository:
    """A Git repository with files, a symbolic link, a submodule and a commit that is in no branch."""

    def __init__(self, folder):
        self.folder, self.day = pathlib.Path(folder), 1
        self.folder.mkdir(parents=True)
        self.git("init", "-q", "-b", "main")

    def git(self, *words, raw=False, **more):
        date = "2026-12-%02dT10:00:00Z" % self.day
        env = {"PATH": os.environ["PATH"], "HOME": str(self.folder), "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date,
               "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}
        done = subprocess.run(["git", *words], cwd=self.folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **more)
        if done.returncode:
            raise KeyError(done.stderr.decode())
        return done.stdout if raw else done.stdout.decode().strip()

    def commit(self, files, day):
        self.day = day
        for name, data in files.items():
            path = self.folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(data, pathlib.Path):
                path.symlink_to(data)
            else:
                path.write_bytes(data if isinstance(data, bytes) else data.encode())
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "day %d" % day)
        return self.git("rev-parse", "HEAD")


class GitHub:
    """repositories: {"owner/name": Repository}.  asked: every request, with its headers.  trouble: how to misbehave."""

    def __init__(self, repositories, private=None):
        """private: {"owner/name": the only credential that opens it}"""
        self.repositories, self.asked, self.trouble, self.private = repositories, [], None, private or {}
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            log_message = lambda *a: None

            def send(self, status, body, **headers):
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key.replace("_", "-"), value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def other(self):
                outer.asked.append((self.command, self.path, dict(self.headers)))
                self.send(405, b"")
            do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = other

            def do_GET(self):
                outer.asked.append(("GET", self.path, dict(self.headers)))
                try:
                    self.answer(outer.trouble)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def answer(self, trouble):
                if trouble == "redirect":
                    return self.send(301, b"{}", Location="http://127.0.0.1:%d/elsewhere" % outer.port)
                if trouble == "limit":
                    return self.send(403, b"{}", X_RateLimit_Remaining="0", X_RateLimit_Reset=str(int(time.time()) + 600))
                if trouble == "forbidden":
                    return self.send(403, json.dumps({"message": "Resource not accessible", "echo": self.headers.get("Authorization")}).encode(), X_RateLimit_Remaining="4000")
                if trouble == "error":
                    return self.send(500, b"")
                if trouble == "garbage":
                    return self.send(200, b"<html>")
                if trouble == "deep":
                    return self.send(200, b"[" * 200000)
                if trouble == "shape":
                    return self.send(200, b'{"ref": 5, "object": [], "tree": 7}')
                if trouble == "huge":
                    self.send_response(200); self.end_headers()
                    for _ in range(80):
                        self.wfile.write(b" " * 65536)
                    return
                if trouble in ("drip", "drip headers"):
                    self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 9000\r\n" + (b"\r\n" if trouble == "drip" else b"X-A: "))
                    for _ in range(100):
                        self.wfile.write(b" "); self.wfile.flush(); time.sleep(0.1)
                    return
                url = urllib.parse.urlsplit(self.path)
                found = re.fullmatch(r"/repos/([^/]+/[^/]+)/(.+)", url.path)
                repository = outer.repositories.get(found[1]) if found else None
                try:
                    given = self.headers.get("Authorization")
                    if given and given[7:] not in outer.private.values():
                        return self.send(401, json.dumps({"message": "Bad credentials", "echo": given}).encode())
                    if not repository or (found[1] in outer.private and given != "Bearer " + outer.private[found[1]]):
                        raise KeyError
                    value = outer.value(repository, urllib.parse.unquote(found[2]), dict(urllib.parse.parse_qsl(url.query)))
                except KeyError:
                    return self.send(404, b'{"message":"Not Found"}')
                if isinstance(value, bytes):
                    return self.send(200, value + (b"x" if trouble == "other bytes" else b""))
                self.send(200, json.dumps(value).encode(), **({"GitHub_Authentication_Token_Expiration": "2027-01-30 00:00:00 UTC"} if given else {}))

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def connect(self, timeout):
        return http.client.HTTPConnection("127.0.0.1", self.port, timeout=timeout)

    def value(self, r, path, query):
        if path.startswith("git/ref/heads/"):
            branch = path[14:]
            return {"ref": "refs/heads/" + branch, "object": {"type": "commit", "sha": r.git("rev-parse", "--verify", "refs/heads/" + branch)}}
        if path.startswith("git/trees/"):
            tree = []
            for line in r.git("ls-tree", "-l", "-z", path[10:]).split("\0"):
                if line:
                    about, name = line.split("\t", 1)
                    mode, kind, sha, size = about.split()
                    tree.append({"path": name, "mode": mode, "type": kind, "sha": sha, **({"size": int(size)} if size != "-" else {})})
            return {"sha": path[10:], "tree": tree, "truncated": self.trouble == "truncated"}
        if path.startswith("git/blobs/"):
            return r.git("cat-file", "blob", path[10:], raw=True)
        if path.startswith("compare/"):
            base, head = path[8:].split("...")
            ahead, behind = (int(r.git("rev-list", "--count", a + ".." + b)) for a, b in ((base, head), (head, base)))
            return {"status": "identical" if not ahead + behind else "behind" if not ahead else "ahead" if not behind else "diverged",
                    "merge_base_commit": {"sha": r.git("merge-base", base, head)}}
        if path == "commits":
            lines = r.git("log", "-n", query["per_page"], "--format=%H %cI", query["sha"], "--", query["path"]).splitlines()
            return [{"sha": l.split()[0], "commit": {"committer": {"date": l.split()[1].replace("+00:00", "Z")}}} for l in lines]
        if path.startswith("commits/"):
            return {"files": [{"filename": f} for f in r.git("show", "--format=", "--name-only", path[8:]).splitlines()]}
        raise KeyError(path)
