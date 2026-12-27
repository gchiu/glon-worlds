#!/usr/bin/env python3
"""The database that Glon Worlds makes by itself has the tables that the migrations of older stores make.

    schema.py DATA-FOLDER      (after `glon-worlds setup`; it is only read)
"""
import os
import pathlib
import re
import sqlite3
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import worlds  # noqa: E402


def shape(base):
    """Columns, keys and indexes as SQLite sees them, and the text of views and triggers: not how a statement was spaced."""
    found = {}
    for kind, name, sql in base.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"):
        if kind == "table":
            found[name] = (base.execute("PRAGMA table_info(%s)" % name).fetchall(), sorted(r[2:] for r in base.execute("PRAGMA foreign_key_list(%s)" % name)),
                           sorted(r[2:] for r in base.execute("PRAGMA index_list(%s)" % name)))
        else:
            found[name] = re.sub(r"\s+|IF NOT EXISTS", "", sql or "")
    return found


ours = sqlite3.connect("file:%s/io/users.db?mode=ro" % sys.argv[1], uri=True)
world = worlds.World(int(os.environ.get("PORT", "8680")))
try:
    world.people()                               # older tables, and both migrations
    theirs = sqlite3.connect("file:%s/users.db?mode=ro" % world.io, uri=True)
    a, b = shape(ours), shape(theirs)
    wrong = [n for n in sorted(a.keys() | b.keys()) if a.get(n) != b.get(n)]
    for name in wrong:
        print("FAIL ", name, "\n  glon-worlds    ", a.get(name), "\n  migrations", b.get(name))
    keys = [dict(d.execute("SELECT key,value FROM meta").fetchall()) for d in (ours, theirs)]
    for key in ("schema_version", "messages_migrated"):
        if keys[0].get(key) != keys[1].get(key):
            wrong.append(key); print("FAIL ", key, keys[0].get(key), keys[1].get(key))
    print("%d tables, indexes, views and triggers compared, %d differ" % (len(a.keys() | b.keys()), len(wrong)))
finally:
    world.close()
sys.exit(bool(wrong))
