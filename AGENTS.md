# rig

A Claude Code plugin and CLI that launches Claude Code, Grok Build, or Codex with a
named set of plugins (a rig), the local plugin checkouts you've pinned, and the
sandbox when a launch or a rig asks for it. What it does for a *user* lives on
the docs site (https://chris-peterson.github.io/rig); this file is for working
on rig itself.

rig is spec-driven. `SPEC.md` is the requirement source of record and
`STATUS.md` its coverage ledger, both maintained with sextant
(`/sextant:spec-req`, `/sextant:spec-status`). A change to behavior updates the
requirement and the ledger in the same commit.

## Tools

rig supports several AI tools, each with a one-word slug that the code, the
spec, and these notes use to name it:

| Slug | Tool |
|------|------|
| `claude` | Claude Code |
| `grok` | Grok Build |
| `codex` | Codex |

Any change to what a launched session gets (a hook, a skill, a command, a
message shown in the session) has to account for each tool. `claude` comes
first: it's the tool in daily use, so build the best version there with what it
offers (mods, toasts, panes), and don't hold it back to what the others can do.
Then give `grok` and `codex` the nearest thing their own surfaces support, even
if it's plainer, such as a hook's `systemMessage` or a line rig prints before
the launch. Where one of them can't have the behavior at all, the requirement
says it's `claude`'s alone. A `grok` or `codex` surface is tried live before
anything relies on it, since their hooks don't behave like `claude`'s;
STATUS.md's GROK and CODEX rows record what has been checked.

## Commands

```bash
just test             # run the test suite, including completion parity, and the mod's tests
just demo             # run rig against a throwaway HOME and a stand-in claude
just run <args>       # run rig from this checkout against your real setup
just trial-on         # point the rig on PATH at this checkout; just trial-off reverts
just check            # claude plugin validate, as the projection job runs it
just generate         # regenerate plugin.json and docs/ from plugin.yml and the sources
just check-generated  # generate, then show what it wrote
just docs             # render the docsify site and serve it locally
just screenshots      # re-render docs/resources/ (stills and GIFs) after a change to the picker or editor
```

The recipes run shipyard straight from its git ref via `uvx`, so there is
nothing to install. They are for seeing the projection before you push; CI is
the writer for what lands.

## Layout

```text
plugin.yml               canonical descriptor: manifest, marketplace entry, docs previews
scripts/rig              the CLI, one Python file run through `uv run --script`; holds the zsh completion
scripts/install.sh       what /rig:install-rig runs: offers uv when it's missing, then `rig install-cli`
scripts/trial-off.sh     what `just trial-off` runs: reinstalls the CLI from the newest plugin build
commands/install-rig.md  the bootstrap that puts `rig` on PATH
hooks/switch.ts          the mod behind /rig: the picker in a pane, then `rig switch` and an exit
hooks/hooks.yml          hook source; cli-freshness.sh reports a stale `rig` on PATH
hooks/relay.sh, relay.py the event relay: bridge.ai events from shell commands into ~/.rig/events.jsonl
.codex-plugin/           Codex's manifest, skill, and hooks.json (by hand: Codex can't read hooks/hooks.json)
tests/                   unittest suite; a test covering a requirement names its ID
dev/demo.py              what `just demo` runs
dev/screenshots.py       what `just screenshots` runs: the docs' SVGs and GIFs of the picker and editor
theme.yml                rig's colors: scripts/rig reads it; `just theme` writes the pane's and the docs' copies
dev/theme.py             what `just theme` runs: hooks/switch/theme.ts and docs/colors.md from theme.yml
SPEC.md / STATUS.md      rig's requirements and their coverage
docs/                    docsify site; the tracked pages, resources, and sidebar are source
```

`.claude-plugin/plugin.json`, `hooks/hooks.json`, `plugin.yml`'s
`suite.describe` block, and most of `docs/` are **generated** by shipyard from
the sources above, and `hooks/switch/theme.ts` and `docs/colors.md` by
`just theme` from `theme.yml`. Never hand-edit a generated file; edit its
source and run `just generate`, which runs both.

Releases are dispatched, not tagged by hand: run the **Release** workflow with a
bump level, and shipyard derives the version from `plugin.yml`, retitles
`CHANGELOG.md`'s `## Unreleased` section, commits, tags that commit, and
publishes. Write the notes into `## Unreleased` first.

## Glossary

The spec's Concepts section defines rig, pin, sandbox, and launch.
