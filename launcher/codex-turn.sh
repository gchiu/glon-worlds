#!/bin/bash
# One question to Codex: text on standard input, JSON lines out (or plain text with CODEX_PLAIN).  More options of Codex may follow.
# Codex gets no shell, no sub-agents, no web, no credential of the room and none of your settings.  What is left
# cannot be switched off: JavaScript without files or network, and apply_patch, which the read-only sandbox refuses.
set -eu
codex=${CODEX_BIN:-codex}
off=(); json=(--json); [ -z "${CODEX_PLAIN:-}" ] || json=()
known=$("$codex" features list < /dev/null 2>/dev/null | awk '{print $1}')
for f in shell_tool unified_exec unified_exec_tty shell_snapshot apps plugins remote_plugin hooks browser_use browser_use_external \
    in_app_browser computer_use image_generation multi_agent multi_agent_v2 multi_agent_mode multi_agent_v2_dynamic_tools \
    agent_message_board agent_message_board_mcp model_catalog_lookup apply_patch_freeform auth_elicitation defer_async_user_messaging view_image goals tool_suggest sleep_tool workspace_dependencies; do
    if grep -qx "$f" <<< "$known"; then off+=(--disable "$f"); fi
done
exec "$codex" exec --ignore-user-config --ignore-rules --skip-git-repo-check --ephemeral "${json[@]}" -s read-only \
    -c 'approval_policy="never"' -c 'web_search="disabled"' -c project_doc_max_bytes=0 -c agents.enabled=false "${off[@]}" "$@" -
