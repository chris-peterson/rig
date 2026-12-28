# rig

Switch Claude Code, Grok Build, or Codex between named groups of plugins, and pin
your local plugin checkouts in while you develop them.

→ **[Docs](https://chris-peterson.github.io/rig)**

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/resources/picker.svg">
  <img src="docs/resources/picker.gif" alt="The rig picker: space turns the data rig on, so its two plugins load too, and space again turns it off">
</picture>

Claude Code loads every plugin you've enabled into every session, so each one
costs context whether or not the work needs it, and a skill meant for one job
can trigger in another. rig lets you name a group of plugins once, as a **rig**,
and launch with the rigs the work calls for. Each session gets its own set, and
a rig can load by itself in the folders it fits.

```bash
claude                  # the base rig, plus the rigs that fit this folder
rig use web infra       # base + web + infra
rig                     # pick the rigs, then launch
```

## Install

```bash
claude plugin marketplace add chris-peterson/claude-marketplace
claude plugin install rig@chris-peterson
```

Then run `/rig:install-rig` in a Claude Code session, which puts `rig` on your
PATH and makes `claude` run it in new shells.

rig turns off the plugins your Claude Code settings enable and loads your rigs
instead; [Getting started](https://chris-peterson.github.io/rig/#/getting-started?id=before-you-adopt-it)
says what that changes.

## Working on rig

The repo layout, commands, and how the generated files are written are in
[AGENTS.md](./AGENTS.md).
