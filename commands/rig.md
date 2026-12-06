---
description: In Grok Build, switch this session to other rigs; rig resumes the conversation on them
disable-model-invocation: true
---

This command is the Grok Build `/rig`. A hook should have recorded the switch and blocked this prompt before you read it.

If you are reading this, that hook did not run. Tell the user the switch did not happen. To switch, they quit Grok and run `grok use <the rigs they named> --resume <session id>` from the shell. Do not run a switch yourself, and do not continue as if the rigs had changed.

In Claude Code, `/rig` is the in-session pane, not this command.
