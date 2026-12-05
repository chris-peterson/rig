---
name: switch
description: Open the interactive rig picker when the user wants to change which rigs, plugins, or pins their current Codex CLI conversation loads.
---

Use the directory containing this `SKILL.md` as the shell tool's working
directory and run the bundled helper with the system Python.

```sh
python3 scripts/request.py
```

The launcher owns the terminal and the user makes the selections. Wait for the
helper to finish, including polling its shell session if needed. If it prints a
message, relay it to the user. An empty result needs no reply.
