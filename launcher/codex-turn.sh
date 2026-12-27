#!/bin/bash
# One question to Codex for launcher.py: text on standard input, JSON lines out.
# Codex gets no tools, no credential of the room and none of your settings.
set -eu
codex=${CODEX_BIN:-codex}
off=()
known=$("$codex" features list < /dev/null 2>/dev/null | awk '{print $1}')
for f in shell_tool unified_exec unified_exec_tty shell_snapshot apps plugins remote_plugin hooks browser_use browser_use_external \
    in_app_browser computer_use image_generation multi_agent view_image goals tool_suggest sleep_tool workspace_dependencies; do
    if grep -qx "$f" <<< "$known"; then off+=(--disable "$f"); fi
done
exec "$codex" exec --ignore-user-config --ignore-rules --skip-git-repo-check --ephemeral --json -s read-only \
    -c 'approval_policy="never"' -c 'web_search="disabled"' -c project_doc_max_bytes=0 "${off[@]}" -
