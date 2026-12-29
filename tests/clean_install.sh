#!/bin/bash
# Install the archive as docs/INSTALL.md says, on systems that never saw it, and run the demonstration without a model.
#   clean_install.sh ARCHIVE [IMAGE...]     each IMAGE in Docker, as shipped, without a network; "here" is this system
# The archive's .sha256 lies beside it.  No network: so the demonstration cannot ask a model, even by mistake.
set -euo pipefail
archive=$(readlink -f "$1"); shift; [ $# -gt 0 ] || set -- here
name=$(basename "$archive" .tar.gz); folder=$(dirname "$archive"); failed=0
steps=$(cat <<'X'
set -euo pipefail
fail() { echo "FAIL $*"; exit 1; }
export GLON_WORLDS_ADMIN_PASSWORD="made up for this test" HOME=$(mktemp -d); cd "$HOME"
. /etc/os-release; echo "system: $PRETTY_NAME; user $(id -u); python: $(command -v python3 || echo none); openssl: $(command -v openssl || echo none)"
cp "$1/$2.tar.gz" "$1/$2.tar.gz.sha256" .
sha256sum -c "$2.tar.gz.sha256"
tar -xzf "$2.tar.gz"; cd "$2"
./glon-worlds setup --port "$3"
./glon-worlds status
exec 3<>"/dev/tcp/127.0.0.1/$3"; printf 'GET / HTTP/1.0\r\nHost: localhost:%s\r\n\r\n' "$3" >&3; page=$(cat <&3 | tr -d '\0'); exec 3>&-
[[ $page == *" 200 "* && $page == *"Glon Worlds"* ]] || fail "the page"
out=$(./glon-worlds demo --scripted); echo "$out"
[ "$(grep -cE '^#[0-9]+ agent-(one|two): ' <<< "$out")" = 3 ] || fail "the demonstration"
./glon-worlds agent list
./glon-worlds backup "$HOME/b.tar.gz"
./glon-worlds stop; ./glon-worlds restore "$HOME/b.tar.gz"; ./glon-worlds start; ./glon-worlds status; ./glon-worlds stop
echo delete | ./glon-worlds uninstall --purge
cd "$HOME"; [ ! -e "$2" ] && [ ! -e .glon-worlds ] || fail "something was left"
echo "everything worked, and nothing was left"
X
)
for image in "$@"; do
    echo "== $image"
    if [ "$image" = here ]; then bash -c "$steps" - "$folder" "$name" 8791 || failed=1
    else docker run --rm -i --network none --user 1000:1000 -v "$folder:/given:ro" "$image" bash -c "$steps" - /given "$name" 8765 || failed=1; fi
done
[ $failed = 0 ] && echo "CLEAN_INSTALL PASS" || { echo "CLEAN_INSTALL FAIL"; exit 1; }
