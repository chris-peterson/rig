# Supported tools

rig launches three coding agents, **Claude Code**, **Grok Build**, and
**Codex**, and assumes none of them. Each gets the same rigs, folder rules,
picker, and pins, with the differences below.

| Tool | Launch | Tested with |
| --- | --- | --- |
| Claude Code | `claude`, or `rig claude` | Claude Code 2.1.329 |
| Grok Build | `grok`, or `rig grok` | grok 1.0.100 |
| Codex | `codex`, or `rig codex` | Codex 0.172.0 |

Each launch runs one tool. Your rigs, `~/.rig/rigs.yml`, and your pins are the
same for all three, so the picker's graph is the same on every tool's tab.
Nothing yet calls for a rig or a pin to differ by tool; should that change, the
tabs are where it will show.

## Choosing the tool

Typing `claude`, `grok`, or `codex` says which tool you want, so rig launches it
without asking. `rig` on its own doesn't, so rig looks for the three on your
PATH:

- **One found**: rig launches it. The picker, when it opens, shows that tool's
  tab alone, marked `detected`.
- **More than one**: the picker opens, even for a launch with arguments such as
  `rig use web`, with a tab for each tool across the top. `t` moves to the next
  tab, or click one. The first tool found starts selected, in the order Claude
  Code, Codex, Grok Build.
- **None**: rig stops, naming the commands it looked for.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="resources/picker-tools.svg">
  <img src="resources/picker-tools.gif" alt="The picker's tool tabs: t moves from Claude Code to Codex, to Grok Build, and back">
</picture>

With more than one tool and no terminal to ask at, as in a script, rig stops and
names `rig claude`, `rig codex`, and so on; name the tool there. The same goes
for `rig use none`. A launch's options narrow the choice: `rig -m gpt-5` offers
only the tools that take `-m`. A tool's own command, such as `rig mcp list`,
runs the tool that has it, and asks you to name the tool when more than one
does.

## What each tool gets

| | Claude Code | Grok Build | Codex |
| --- | --- | --- | --- |
| Rigs, `base`, `full`, `none` | ✓ | ✓ | ✓ |
| Folder rules | ✓ | ✓ | ✓ |
| The `--select` picker and `rig setup` | ✓ | ✓ | ✓ |
| Pins | ✓ | ✓ | ✓, copied at each launch |
| Installs a missing rig plugin at launch | ✓ | ✓, through Claude Code | names the `codex plugin add` |
| `/rig` switching mid-session | ✓, in the session | ✓, quit, then it resumes | – |
| Plugins from the tool's own marketplaces | ✓ | – | ✓ |
| Events recorded in [`~/.rig/events.jsonl`](/reference#rigeventsjsonl) | ✓ | ✓ | ✓, once you trust rig's hooks |

## Grok Build

```bash
grok                        # base plus your default rigs, in Grok Build
grok use web infra          # base plus both
grok --select               # pick on the graph, then launch
rig grok -p "fix the bug"   # the same through rig; grok's own options pass through
```

`/rig:install-rig` makes `grok` run `rig grok` in new shells when grok is on
your PATH, as it does for `claude`. Grok's own commands (`grok plugin list`,
`grok inspect`) run unchanged, with no rig.

**Plugins come from Claude Code.** Grok Build finds the plugins Claude Code
installed and loads them by name, so a rig's `anchor@acme` is grok's `anchor`.
A plugin a rig names that isn't installed is installed with
`claude plugin install`, so Claude Code needs to be on your PATH too. Plugins
you installed through grok's own marketplace aren't part of any rig.

**Not every plugin loads in grok.** Grok reads Claude Code's plugin format, but
it skips some plugins without saying so. Before grok starts, rig asks it which
of the launch's plugins it loaded, and names the ones it didn't:

```text
rig: base + web, 9 plugins
tool: Grok Build
not loaded by grok, which doesn't find it: <plugin>
```

Check that line before relying on a plugin's hooks, guardrails especially.

**Each launch has a grok home of its own.** Grok has no way to choose plugins
for one session: its only switch is `[plugins]` in `~/.grok/config.toml`, which
every grok session shares. So rig never writes that table. It starts each grok
launch with a grok home of its own, under `~/.rig/grok/`, that links everything
in `~/.grok` except two things:

- **`config.toml`** is a copy of yours whose `[plugins]` table turns on the
  launch's plugins and nothing else. Your `paths`, `enabled`, and `disabled`
  entries don't apply to a rig launch.
- **`plugins/`** links your grok plugins folder's entries, plus each pin's
  checkout under its plugin's name, standing in for the installed copy.

Two grok sessions on different rigs run side by side without touching each
other's plugins.

The launch's grok home is `~/.rig/grok/1`, or the next number up while another
grok launch holds it, so a pinned plugin's scripts keep the same path from one
launch to the next. An *Always allow* you give one of them in grok goes on
applying, as grok's grants name the command's path.

When grok exits, rig carries back what the session wrote. A setting changed
with `/settings` goes into your `config.toml`, which keeps your own `[plugins]`
table. A file grok created or replaced, such as a refreshed sign-in, goes back
into `~/.grok`. If your `config.toml` changed while the session ran, rig leaves
it alone and saves the session's settings beside it as
`config.toml.rig-<number>`, naming both.

**Switching rigs.** `/rig` in a session rig launched at a terminal opens the
picker over the session, set to the rigs it loads. Confirming ends Grok and
resumes the conversation on that pick; cancelling leaves the session up.
`/rig web` (or any rigs) ends the session on its own and resumes it on those
rigs. The resumed conversation does not keep the hook notice that held the
command back. A session rig did not launch says so and names
`grok use <rig>... --resume <id>`.

**What doesn't apply to grok:**

- rig doesn't touch Claude Code's settings for a grok launch: the plugins
  `~/.claude/settings.json` enables stay as they are.
- `--sandbox` is grok's own option, `--sandbox <profile>`, and passes to grok
  unchanged.
- Tab completion after `grok` is grok's own, so it doesn't offer your rigs.

## Codex

```bash
codex                       # base plus your default rigs, in Codex
codex use web infra         # base plus both
codex --select              # pick on the graph, then launch
rig codex -m gpt-5 "fix it" # the same through rig; Codex's own options pass through
```

`/rig:install-rig` makes `codex` run `rig codex` in new shells when Codex is on
your PATH, as it does for `claude`. Codex's own commands (`codex exec`,
`codex resume`, `codex plugin list`) run unchanged, with no rig.

**Plugins come from Codex.** Codex installs plugins from its own marketplaces,
and reads Claude Code's plugin format, so most plugins install in both. A rig's
plugins match Codex's installs by name, so a rig's `anchor@acme` is whichever
`anchor` Codex installed. A launch turns on the rig's plugins and turns off
every other plugin Codex installed from a marketplace, for that session only:
it passes Codex a `-c plugins={…}` override and never writes
`~/.codex/config.toml`. A rig plugin Codex hasn't installed is named before
Codex starts:

```text
rig: base + web, 9 plugins
tool: Codex
not installed in Codex, so not loaded: tack@acme; `codex plugin add <plugin>` installs one
left to Codex, which takes no override for its remote plugins: pages, sites
```

Rig reads installed plugin manifests from the local Codex cache on each launch
and switch. Account-managed plugins stay under Codex’s control. Rig starts
Codex as soon as the local pins and settings are ready. You can still run
`codex plugin list` yourself to query the marketplaces.

**Each launch has a Codex home of its own.** Codex loads plugins only from
`~/.codex/plugins/cache`, and has no flag like Claude Code's `--plugin-dir`. So
rig starts each launch with a Codex home under `~/.rig/codex/` that links
everything in `~/.codex`, and builds its own `plugins/cache` beside them:
links to your installed plugins, and a copy of each pinned checkout. Your
history, sessions, sign-in, and settings stay in `~/.codex`, so `codex resume`
finds a session rig started, and hook trust you grant in one is kept.

**A pin is copied at each launch.** Codex skips a plugin whose folder holds a
link, so rig copies the checkout's files (the ones git doesn't ignore, without
`.git`) into the launch's Codex home as `<plugin>@rig-pins`. An edit to the
checkout reaches the next launch without pinning again; it doesn't reach a
session already running. The [command the plugin ships](/pins#a-plugins-command)
is the exception: it runs from the checkout itself, so an edit to it takes
effect at once. Codex keeps a pin's hook trust apart from the released
copy's, and asks you to review a pin's hooks again after any change to the
checkout, even one that leaves the hooks alone: its trust covers the plugin's
whole contents. Until you do, each of those hooks reports `plugin contents
changed; hook approval required` instead of running. Codex turns a plugin's `commands/` into skills only when it installs
the plugin, so a pin's slash commands don't reach Codex.

The launch's Codex home is `~/.rig/codex/1`, or the next number up while another
Codex launch holds it, so a command you approve from a pin's scripts keeps
applying. When Codex exits, a file the session created or replaced goes back
into `~/.codex`, and rig removes the launch's Codex home.

**What doesn't apply to Codex:**

- `/rig` mid-session switching runs on Claude Code's own extension points.
  To change rigs in Codex, exit, relaunch with `codex use infra`, and pick the
  conversation up with `/resume` in the session. `codex resume` is Codex's own
  command, so it starts with no rig.
- rig doesn't touch Claude Code's settings for a Codex launch.
- `--sandbox` is Codex's own option, `-s, --sandbox <mode>`, and passes to Codex
  unchanged.
- Tab completion after `codex` is Codex's own, so it doesn't offer your rigs.
