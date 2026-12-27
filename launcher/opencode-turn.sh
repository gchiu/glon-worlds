#!/bin/bash
# One question to OpenCode (1 or 2) without tools of its own:  opencode-turn.sh MODEL [SETTINGS.json]
# The question comes on standard input.  SETTINGS.json, if given, is the only source of what is allowed.
#
# OpenCode merges settings from many places, and one that allows its shell, in your own settings, in your
# home folder or in any folder above this one, would win over a denial elsewhere.  So: an empty settings folder,
# no settings of projects, and the denial given last, for everything and for the agent that runs.
# And no CLAUDE.md or AGENTS.md of yours, which the model could repeat in the room.
set -eu
umask 077
opencode=${OPENCODE_BIN:-opencode}
settings='{"share":"disabled","default_agent":"build","permission":{"*":"deny"},"agent":{"build":{"permission":{"*":"deny"}}}}'
[ -z "${2:-}" ] || settings=$(cat "$2")
question=$(cat)
case $("$opencode" --version < /dev/null 2> /dev/null) in
    1.*) how=() ;;
    2.* | *" v2."*) how=(--standalone) ;;    # else a server that already runs, with other settings, would do the work
    *) echo "this version of OpenCode was not tested with Glon Worlds: 1 and 2 were" >&2; exit 3 ;;
esac
clean=${XDG_CACHE_HOME:-$HOME/.cache}/glon-worlds/opencode
rm -rf "${clean:?}/opencode"; mkdir -p "$clean/opencode"
unset OPENCODE_CONFIG OPENCODE_CONFIG_DIR OPENCODE_PERMISSION
export XDG_CONFIG_HOME=$clean OPENCODE_CONFIG_CONTENT=$settings OPENCODE_DISABLE_PROJECT_CONFIG=1 OPENCODE_DISABLE_CLAUDE_CODE=1 OPENCODE_DISABLE_AUTOUPDATE=1
exec "$opencode" run "${how[@]}" --agent build ${OPENCODE_FORMAT:+--format "$OPENCODE_FORMAT"} --model "$1" "$question" < /dev/null
