#!/bin/bash
# SWITCH-07, SWITCH-09: in a Grok Build session rig launched, /rig records a
# switch and blocks the prompt. Claude Code loads this hook too; unless this
# is a Grok launch it leaves the prompt alone.
set -euo pipefail

[ "${RIG_TOOL:-}" = grok ] || exit 0
exec python3 "$CLAUDE_PLUGIN_ROOT/scripts/rig" grok-prompt
