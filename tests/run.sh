#!/bin/sh
# Build Glon Worlds from the pinned runtime and run the tests of the source.
#   run.sh          all
#   run.sh core     server, credentials, launcher, MCP, and the page in Chromium
#   run.sh phones   the page's layouts on phones, in WebKit and Chromium; the desktop's pictures
# Browser tests need Python's playwright, and
# official_client.py the Python package mcp; what is missing is skipped, and named.
set -eu
cd "$(dirname "$0")/.."
part=${1:-all}
case $part in all|core|phones) ;; *) echo "run.sh [core|phones]"; exit 2;; esac
runtime/build.sh
tests/make-cert.sh > /dev/null 2>&1        # before the suites start side by side
out=$(mktemp -d); failed=0
have() { python3 -c "import $1" 2>/dev/null; }
check() { name=$1; shift; if "$@" > "$out/$name" 2>&1; then echo "passed   $name"; else echo "FAILED   $name"; echo "$name" >> "$out/failed"; grep "^FAIL" "$out/$name" || tail -n 15 "$out/$name"; fi; }
R=tests/regression
if [ $part != phones ]; then
check acceptance python3 tests/acceptance.py &
check sessions python3 tests/sessions.py &
check launcher python3 tests/launcher.py &
check roll-call python3 tests/roll_call.py &
check documents python3 tests/documents.py &
check reports env PORT=8686 python3 tests/reports.py rules room &
check reports-limits env PORT=8687 python3 tests/reports.py limits &
check invitations python3 $R/invitations.py &
wait
check hosted-server env PORT=8697 python3 tests/hosted.py server &
check hosted-computer env PORT=8698 python3 tests/hosted.py host &
wait
check registration python3 $R/registration_groups.py &
check storage python3 $R/storage.py &
check schema-older python3 $R/schema.py &
check private-messages python3 $R/private_messages.py &
wait
check groups python3 $R/phase_b.py &
check cache python3 $R/cache.py &
check page python3 $R/ui.py &
wait
if have mcp; then check official-client python3 tests/official_client.py; else echo "skipped  official_client.py: no Python package mcp"; fi
if command -v node > /dev/null; then check pagination node $R/ui_pagination.js; else echo "skipped  ui_pagination.js: no Node"; fi
if have playwright; then
    check agents-page python3 tests/agents_page.py &
    check hosted-page env PORT=8720 python3 tests/hosted_page.py &
    check presence python3 tests/presence.py &
    check roll-call-page python3 tests/roll_call_page.py &
    wait
else echo "skipped  presence.py, roll_call_page.py: no playwright"; fi
fi
if [ $part != core ]; then
if have playwright; then
    check phone-iphone env ONLY=iphone PORT=8675 python3 tests/mobile.py &
    check phone-android env ONLY=android-side PORT=8676 python3 tests/mobile.py &
    check copy-desktop env PORT=8901 python3 tests/copy_message.py desktop &
    check copy-phone env PORT=8902 python3 tests/copy_message.py phone &
    check phone-same-desktop env ONLY=rest PORT=8677 python3 tests/mobile.py &
    wait
else echo "skipped  mobile.py: no playwright"; fi
fi
[ ! -s "$out/failed" ] || failed=1
rm -r "${out:?}"
exit $failed
