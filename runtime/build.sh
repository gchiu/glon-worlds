#!/bin/sh
# Get Glon at the commit in runtime/PIN, apply runtime/patches, and build it into
# build/bin.  GLON_SOURCE may name a local clone; the commit's hash is checked
# either way.  Frozen S1 must be exactly the files in runtime/S1.sha256.
set -eu
cd "$(dirname "$0")/.."
COMMIT=$(sed -n 's/^commit //p' runtime/PIN)
SOURCE=${GLON_SOURCE:-$(sed -n 's/^source //p' runtime/PIN)}
R=build/runtime
if [ ! -d "$R/.git" ]; then
    mkdir -p "$R"; git -C "$R" init -q
    git -C "$R" fetch -q --depth 1 "$SOURCE" "$COMMIT" || { rm -rf build/runtime; echo "cannot get $COMMIT from $SOURCE" >&2; exit 1; }
    git -C "$R" -c advice.detachedHead=false checkout -q FETCH_HEAD
fi
[ "$(git -C "$R" rev-parse HEAD)" = "$COMMIT" ] || { echo "$R is not at $COMMIT; move it away" >&2; exit 1; }
git -C "$R" checkout -q -- .
for patch in runtime/patches/*.patch; do git -C "$R" apply "../../$patch"; done
( cd "$R" && sha256sum --quiet -c ../../runtime/S1.sha256 ) || { echo "frozen S1 has changed" >&2; exit 1; }
echo "Glon $COMMIT; frozen S1 unchanged"
# As the server in production, but OpenSSL and SQLite are linked into the program.
make -C "$R" glon MODULES=file,http,sqlite,sec,task MEM_PROFILE=server-https-mcp \
    SQLITE_LIBS='-Wl,-Bstatic -lsqlite3 -Wl,-Bdynamic -ldl -lm' \
    OPENSSL_LIBS='-Wl,-Bstatic -lssl -lcrypto -Wl,-Bdynamic -ldl' > build/runtime.log 2>&1 || { tail -20 build/runtime.log >&2; exit 1; }
mkdir -p build/bin/glon-lib; cp "$R/glon" build/bin/glon; cp "$R"/glon-lib/*.glon build/bin/glon-lib/
