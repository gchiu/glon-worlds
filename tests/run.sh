#!/bin/sh
# Build Glon with the connector's profile and run the tests side by side.
# official_client.py needs the Python package "mcp", and caddy.py needs Caddy
# (CADDY_BIN, or on the PATH); without them they are skipped.
set -eu
cd "$(dirname "$0")/../.."
WORLDS_PROFILE=server-https-mcp ./scripts/worlds-build.sh
out=$(mktemp -d)
python3 tests/glon-worlds-mcp/acceptance.py >"$out/acceptance" 2>&1 & first=$!
second=
if python3 -c 'import mcp' 2>/dev/null; then
    python3 tests/glon-worlds-mcp/official_client.py >"$out/official" 2>&1 & second=$!
else
    echo "SKIPPED: official_client.py (the Python package mcp is not installed)"
fi
third=
if [ -n "${CADDY_BIN:-$(command -v caddy || true)}" ]; then
    python3 tests/glon-worlds-mcp/caddy.py >"$out/caddy" 2>&1 & third=$!
else
    echo "SKIPPED: caddy.py (Caddy was not found)"
fi
code=0
wait "$first" || code=1
[ -z "$second" ] || wait "$second" || code=1
[ -z "$third" ] || wait "$third" || code=1
cat "$out"/*
rm -r "$out"
exit $code
