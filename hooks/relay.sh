#!/bin/bash
# RELAY-01..09, in Claude Code and Grok Build: hand a hook's input to relay.py when
# it may carry a bridge.ai event, which is when it holds one, names a file the tool
# saved the output to, or its session has a background command being followed.
# Anything else ends here, since this runs after every shell command. Codex runs
# relay.py directly (.codex-plugin/hooks.json). Always exits 0 and prints nothing.

input=$(cat) || exit 0
case $input in
  *codes.bridgeai.* | *'"persistedOutputPath":'* | *'"backgroundTaskId":'* | *'"truncated":true'* | *'"BackgroundTaskStarted"'*) ;;
  *)
    session=${input:0:2000}
    case $session in
      *'"sessionId":"'*) session=${session#*'"sessionId":"'} ;;
      *'"session_id":"'*) session=${session#*'"session_id":"'} ;;
      *) exit 0 ;;
    esac
    [ -e "$HOME/.rig/relay/${session%%'"'*}.json" ] || exit 0
    ;;
esac
printf '%s\n' "$input" | python3 -I "${BASH_SOURCE[0]%/*}/relay.py" >/dev/null 2>&1
exit 0
