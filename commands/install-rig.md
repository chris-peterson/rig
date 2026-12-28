---
description: Put the rig command on PATH with tab completion and make claude (and grok and codex, when they're on PATH) run rig, or refresh them after a plugin update
disable-model-invocation: true
---

Run rig's install bootstrap, then report its output as-is. Do no other work.

```bash
bash "${CLAUDE_PLUGIN_ROOT}/scripts/install.sh"
```

If it exits 3, uv is missing and nothing was installed. Ask the user whether to
install uv, offering each `--uv` choice the output lists, Homebrew first when
it's there, and a choice not to. Once they pick one, run the same command with
that choice added, such as `--uv brew`. If they decline, stop, and say rig isn't
set up because it needs uv. Never install uv without their answer.

The install makes `claude` run rig in new shells, and `grok` and `codex` too when
Grok Build or Codex is on PATH, unless another shell function already defines
it.
