#!/bin/bash
# SessionStart: in Grok Build and Codex, say what rig launched (LAUNCH-18). In
# Claude Code the /rig mod shows it as a toast, so `rig launched` stays quiet there.
set -euo pipefail

[ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -n "${RIG_LAUNCHED:-}${RIG_SWITCHED:-}" ] || exit 0
exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/rig" launched
