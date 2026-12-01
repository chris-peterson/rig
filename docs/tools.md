# Supported tools

rig launches three coding agents. **Claude Code** is the one it was built for
and the default. **Grok Build** and **Codex** get the same rigs, folder rules,
picker, and pins, with the differences below.

| Tool | Launch | Tested with |
| --- | --- | --- |
| Claude Code | `claude`, or `rig` | Claude Code 2.1.329 |
| Grok Build | `grok`, or `rig grok` | grok 1.0.92 |
| Codex | `codex`, or `rig codex` | Codex 0.172.0 |

Each launch runs one tool. Your rigs, `~/.rig/rigs.yml`, and your pins are the
same for all three.

## What each tool gets

| | Claude Code | Grok Build | Codex |
| --- | --- | --- | --- |
| Rigs, `base`, `full`, `none` | ✓ | ✓ | ✓ |
| Folder rules | ✓ | ✓ | ✓ |
| The `--select` picker and `rig setup` | ✓ | ✓ | ✓ |
| Pins | ✓ | ✓ | ✓, copied at each launch |
| Installs a missing rig plugin at launch | ✓ | ✓, through Claude Code | names the `codex plugin add` |
| `/rig` switching mid-session | ✓ | – | – |
| Plugins from the tool's own marketplaces | ✓ | – | ✓ |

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
not loaded by grok, which doesn't find it: ClaudeWatch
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

**What doesn't apply to grok:**

- `/rig` mid-session switching runs on Claude Code's own extension points.
  To change rigs in grok, exit and relaunch: `grok use infra --resume <id>`.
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

Codex's remote plugins, the ones that come with your OpenAI account, take no
override, so they stay as Codex has them. If Codex ever stops taking the
override, rig stops the launch and says so, rather than start a session with
the wrong plugins.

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
session already running. Codex keeps a pin's hook trust apart from the released
copy's, and asks you to review a pin's hooks again after you change the
checkout. Codex turns a plugin's `commands/` into skills only when it installs
the plugin, so a pin's commands don't reach Codex.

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
