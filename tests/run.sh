#!/bin/sh
# Build Glon with the connector's profile and run the tests side by side.
# official_client.py needs the Python package "mcp", and caddy.py needs Caddy
# (CADDY_BIN, or on the PATH); without them they are skipped.
set -eu
cd "$(dirname "$0")/../.."
WORLDS_PROFILE=server-https-mcp ./scripts/worlds-build.sh
out=$(mktemp -d)
python3 tests/glon-worlds-mcp/acceptance.py >"$out/acceptance" 2>&1 & first=$!
python3 tests/glon-worlds-mcp/sessions.py >"$out/sessions" 2>&1 & fifth=$!
python3 tests/glon-worlds-mcp/presence.py >"$out/presence" 2>&1 & sixth=$!
python3 tests/glon-worlds-mcp/launcher.py >"$out/launcher" 2>&1 & seventh=$!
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
fourth=
if node -e 'require(process.argv[1] + "/playwright")' "${PLAYWRIGHT_DIR:-/opt/node22/lib/node_modules/}" 2>/dev/null; then
    python3 tests/glon-worlds-mcp/browser.py >"$out/browser" 2>&1 & fourth=$!
else
    echo "SKIPPED: browser.py (Playwright was not found; set PLAYWRIGHT_DIR)"
fi
code=0
wait "$first" || code=1
wait "$fifth" || code=1
wait "$sixth" || code=1
wait "$seventh" || code=1
[ -z "$second" ] || wait "$second" || code=1
[ -z "$third" ] || wait "$third" || code=1
[ -z "$fourth" ] || wait "$fourth" || code=1
cat "$out"/*
rm -r "$out"
exit $code
