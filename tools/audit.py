#!/usr/bin/env python3
"""Look for private material in every version of every file, every commit message and every name.

    audit.py REPOSITORY [ARCHIVE.tar.gz] [--private FILE]

FILE has one text per line that must not appear (your own tokens, hosts, names);
such a line is never printed, only its number.  What is found and known to be
harmless is in KNOWN, with the reason.  Exit 1 if anything else is found.
"""
import math
import re
import subprocess
import sys
import tarfile

PATTERNS = {
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY",
    "Glon Worlds credential": r"gwa_[A-Za-z0-9_-]{20,}",
    "API key": r"\b(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w+|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[abprs]-[\w-]+)",
    "bearer token": r"Bearer +[A-Za-z0-9_\-.]{24,}",
    "e-mail address": r"\b[\w.+-]+@[\w-]+\.[A-Za-z][\w.-]*",
    "IPv4 address": r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])",
    "home folder": r"/home/\w+|/Users/\w+|C:\\+Users\\+\w+|/root/\w\S*",
    "session link": r"claude\.ai/(code|chat)/\S+",
    "database": r"\ASQLite format 3\0",
}
KNOWN = [
    (r"^(127\.\d+\.\d+\.\d+|0\.0\.0\.0|255\.255\.255\.255)$", "this computer"),
    (r"^(192\.0\.2|198\.51\.100|203\.0\.113)\.\d+$", "addresses reserved for examples"),
    (r"^(10|192\.168|172\.(1[6-9]|2\d|3[01]))\.[\d.]+$|^169\.254\.169\.254$", "private addresses, in tests of what must be refused"),
    (r"^(8\.8\.8\.8|1\.1\.1\.1|9\.9\.9\.9|1\.2\.3\.4)$", "made-up clients in tests"),
    (r"@(users\.noreply\.github\.com|anthropic\.com|example\.(invalid|com|org))$", "authors, and examples"),
    (r"^gwa_(.)\1+$|^gwa_x+$", "made-up credential"),
    (r"^/home/user$", "example"),
    (r"^(tiago\.dionizio@ist\.utl\.pt|doug\.currie@alum\.mit\.edu|jloup@gzip\.org|madler@alumni\.caltech\.edu)$", "authors named in CivetWeb's licence"),
]
where = [a for a in sys.argv[1:] if not a.startswith("--")]
private = []
if "--private" in sys.argv:
    name = sys.argv[sys.argv.index("--private") + 1]; where.remove(name)
    private = [line.rstrip("\n") for line in open(name, encoding="utf-8") if len(line.strip()) >= 4]


def git(*words):
    return subprocess.run(["git", "-C", where[0], *words], capture_output=True, check=True).stdout


def texts():
    seen = set()
    for commit in git("rev-list", "--all").decode().split():
        yield "commit " + commit[:8], git("cat-file", "commit", commit)
        for line in git("ls-tree", "-r", commit).decode().splitlines():
            info, path = line.split("\t"); blob = info.split()[2]
            if blob not in seen:
                seen.add(blob); yield "%s in %s" % (path, commit[:8]), git("cat-file", "blob", blob)
        yield "file names in " + commit[:8], git("ls-tree", "-r", "--name-only", commit)
    for name in where[1:]:
        with tarfile.open(name) as tar:
            for member in tar.getmembers():
                yield "archive: owner of " + member.name, ("%s %s" % (member.uname, member.gname)).encode()
                if member.isfile():
                    yield "archive: " + member.name, tar.extractfile(member).read()


count, bad, harmless = 0, [], {}
for place, content in texts():
    count += 1
    text = content.decode("utf-8", "replace")
    binary = "\0" in text
    for kind, pattern in PATTERNS.items():
        if binary and kind in ("e-mail address", "IPv4 address"):
            continue                              # chance hits in machine code, and OpenSSL's authors
        for found in re.finditer(pattern, text):
            found = found[0].rstrip(".,")
            reason = next((r for p, r in KNOWN if re.search(p, found)), None)
            if reason:
                harmless.setdefault((reason, found), 0); harmless[reason, found] += 1
            else:
                bad.append((kind, place, found[:12] + "..." if kind in ("Glon Worlds credential", "API key", "bearer token") else found[:2] + "..." if kind == "e-mail address" else found))
    if not binary:
        for word in re.findall(r"(?<![\w+/=-])[A-Za-z0-9+/_-]{40,}(?![\w+/=-])", text):   # a random text without a known form
            entropy = -sum(word.count(c) / len(word) * math.log2(word.count(c) / len(word)) for c in set(word))
            if entropy > 4.6 and re.search(r"\d", word) and re.search(r"[A-Z]", word) and re.search(r"[a-z]", word):
                bad.append(("random text", place, word[:12] + "..."))
    low = text.lower()
    for number, line in enumerate(private, 1):
        if line.lower() in low:
            bad.append(("private list, line %d" % number, place, ""))
print("%d texts looked at%s" % (count, ", with %d private texts" % len(private) if private else ""))
for (reason, found), n in sorted(harmless.items()):
    print("  harmless: %-50s %s (%d)" % (reason, found, n))
for item in dict.fromkeys(bad):
    print("  FOUND: %s | %s | %s" % item)
print("%d findings" % len(set(bad)))
sys.exit(bool(bad))
