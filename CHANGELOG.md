# Changelog

## Unreleased

- The picker and the rig editor underline the key to press in each action's
  name, such as the `t` in tool. Where no word starts with the key, it comes
  first, as in `f2 rename`. The buttons in their dialogs do the same, and each
  now has a key.
- Changed key mappings:
  - `c` cancels the picker and `/rig` (was `q`)
  - `d` deletes a rig or dismisses a draft in `rig setup` (was `x`)
  - `space` on a rig in `rig setup` makes it a default, ★ (was `d`)
- `/rig:install-rig` offers to install [uv](https://docs.astral.sh/uv/), which
  rig runs through, when you don't have it: with Homebrew or uv's own
  installer, whichever you pick. Then it goes on to set up rig.
- Fixed: turning a plugin on or off in `rig setup` could switch you from the rig
  you were editing to `base`.

## 1.3.0

- Pinning a plugin now switches the command it puts on your PATH, too. With
  beacon pinned, `beacon` runs your checkout in every shell, and `rig unpin`
  puts the installed one back, with no separate install step. It works for any
  plugin whose `plugin.yml` says how to run its command, as beacon's and tack's
  already do. If the plugin's installer had put its own wrapper in
  `~/.local/bin`, rig replaces it; any other file there is left alone.
- A pinned plugin's tab completion can switch with its command. If the plugin's
  `plugin.yml` says how to print its zsh completion (`cli: completions:`), new
  shells complete from your checkout while it's pinned, and `rig unpin` puts the
  earlier completion back.
- `rig pins` names each pin's command, and `rig doctor` checks that it runs and
  that its tab completion is in place.
- rig records the bridge.ai events your sessions announce (a pull request
  opened, a pipeline finished) in `~/.rig/events.jsonl`, from Claude Code, Grok
  Build, and Codex, so Bridge can show them as they happen. It keeps seven days,
  in a file only you can read.
- rig's hooks run in Codex when rig is installed there, not only from a pin.
  Codex asks you to trust them first.
- A Codex session no longer says the `rig` command is outdated when it isn't.
- rig has a new icon, a drilling derrick in orange, drawn in the style the
  other plugins in the marketplace share. The docs site's favicon matches it.
- In the picker, `e` opens the rig editor while the tool tabs have the focus
  too, not only from the graph, and the tool you chose is still chosen when
  you come back.
- `j` moves from the tool tabs down to the graph, as `down`, `enter`, and
  `space` do, and as `k` already moved back up.

## 1.2.0

- The summary rig prints before a launch says less: no `📌 none` line when
  nothing is pinned, and no `sandbox: off` line, since off is every launch's
  default. `sandbox: on` still shows when you pass `--sandbox`.
- At a terminal, the summary is colored for a glance: the rigs in bold, the
  rule line and pin notes dimmed, a pin that doesn't load dimmed, warnings
  (plugins turned off, left off by a project, the auto mode server) in yellow,
  and `sandbox: on` in green. `NO_COLOR` turns it off.
- `rig pins` colors each pin's age so a forgotten pin stands out: green under a
  day, yellow under a week, red after. Checkouts line up in a column there and
  in the launch summary.
- The pin dialog fits its buttons, so a third one such as "Load checkout" is no
  longer cut off at its edge.
- A dialog over the picker or the rig editor no longer shows the notice beneath
  it a second time.
- Cancelling the picker after `/rig` in Grok Build resumes the conversation
  even when Grok exits as the picker opens; it could end the session instead.
- A launch no longer shows its toast twice when rig's plugin loads late in
  Claude Code.
- `--sandbox` skips the permission prompt for sandboxed commands only outside
  auto mode: since Claude Code 2.1.345, auto mode checks them like any other
  command.

## 1.1.0

- `/rig` switches rigs mid-session in Grok Build as it does in Claude Code:
  `/rig <rig>...` relaunches with those rigs, and `/rig` on its own opens the
  picker, then resumes the same conversation on what you pick.
- A session rig launches now says what it loaded, and warns about each pin
  loading the checkout you're in or above: in Claude Code with a toast, as a
  `/rig` switch's relaunch does, and in Grok Build and Codex with a message from
  rig's startup hook. Codex shows it with the first reply.
- The picker takes the color of the tool it launches: Claude's clay, Grok's
  white, or Codex's periwinkle, on its outline, the graph's box, the tab's
  underline, and the launch item, which now names the tool. With more than one
  tool to choose, the tabs hold the focus when the picker opens: left and right
  (or tab and shift+tab) choose the tool, and down, enter, or space move on to
  the rigs.
- With more than one tool on PATH, `rig` now offers them in the order Claude
  Code, Codex, Grok Build, and the picker always starts on the first one found
  rather than the tool you launched last.
- The docs site has a [Colors](https://chris-peterson.github.io/rig/#/colors)
  page showing rig's palette and each tool's color, generated from
  `theme.yml`, which now holds every color rig draws.
- Codex now runs a pinned plugin's hooks. It refused the plugin's whole hooks
  file over the Claude Code mods listed there, so a pin with a mod, rig itself
  included, ran no hooks in Codex.
- **`rig` no longer assumes Claude Code.** `claude`, `grok`, and
  `codex` (or `rig claude`, `rig grok`, `rig codex`) name their tool and launch
  it without asking. `rig` on its own finds the tools on your PATH: with one,
  it launches that one; with more than one, the picker opens with a tab for
  each, even for `rig use web`. `t` moves between the tabs. With no terminal to ask at, `rig -p …` and the like
  stop and name `rig claude`, `rig codex`, and so on; scripts that relied on
  `rig` meaning Claude Code should say `rig claude`.
- A launch's options narrow the tools on offer: `rig -m gpt-5` offers only the
  tools that take `-m`. A tool's own command through `rig`, such as
  `rig mcp list`, runs the tool that has it, and asks you to name the tool when
  more than one does.
- `rig rig <command>`, and so `claude rig <command>`, is gone: rig's commands
  already run after `claude` (`claude list`, `claude pin`), and `rig claude`,
  `rig grok`, and `rig codex` name the tool.
- Naming a draft in `rig setup` makes it a rig without saving: it waits, with
  your other changes, for the next `s`, rather than writing them all at once.
- The rig editor's default line reads "a launch loads …" in place of
  "claude launches …", since a launch can start any of the three tools.
- Tab completion offers `claude`, `grok`, and `codex` after `rig`, each when
  it's on your PATH, and Claude Code's own commands after `claude` or
  `rig claude`.
- **Codex support.** `codex`, or `rig codex`, launches Codex with the same
  rigs, folder rules, picker, and pins as `claude`. A rig's plugins match
  Codex's own installs by name; the launch turns them on and every other plugin
  Codex installed from a marketplace off, for that session only, and leaves
  `~/.codex/config.toml` alone. rig names a rig plugin Codex hasn't installed,
  with the `codex plugin add` that would add it. A launch reads Codex's
  installed plugins from its local cache, so it never waits on Codex's account
  plugin lookup.
- A pin loads in Codex as `<plugin>@rig-pins`: each launch copies the
  checkout's files into a Codex home of its own under `~/.rig/codex/`, so an
  edit reaches the next launch without pinning again. History, sessions,
  sign-in, and settings stay in `~/.codex`, so `codex resume` finds a session
  rig started. `/rig:install-rig` makes `codex` run rig when Codex is on your
  PATH. Codex's own commands, such as `codex exec`, run unchanged.
- `rig pin` accepts a checkout that holds only `.codex-plugin/plugin.json`.

## 1.0.3

- A `/rig` switch whose relaunch loads a pinned checkout you're in, or above,
  now warns about it in a toast, as the launch's picker does.
- A `/rig` switch's relaunch no longer turns auto mode's server off when it
  stops loading the pinned checkout you're in; rig had been mistaking its own
  setting for yours.

## 1.0.2

- The `/rig` switch pane now treats a session started in a folder above a
  pinned checkout the way the launch does: it skips the pin by default, and its
  toast names the pin.

## 1.0.1

- A launch inside a pinned checkout, or in a folder above one, now skips that
  pin for the session by default and loads the installed copy, since the
  session would otherwise run on the files it edits. The picker shows one
  warning naming the pin; **Ignore (use inline version anyway)** loads the
  checkout. `claude -p` and other launches with no one to ask skip it.
- rig no longer puts a session's rigs on beacon's pane badge at startup, so
  beacon shows its own `project · task` label again. Run `/rig` to see which
  rigs a session has.

## 1.0.0

- The beacon pane badge leads with the project's name, `rig · web ✦ docs`,
  since rig's badge takes the place of beacon's own project label.
- **Grok Build support.** `grok`, or `rig grok`, launches Grok Build with the
  same rigs, folder rules, picker, and pins as `claude`. Grok loads the plugins
  Claude Code installed, by name. Grok has no per-session plugin switch, so
  each launch gets a grok home of its own under `~/.rig/grok/`, with a
  `config.toml` that turns on the launch's plugins and a `plugins/` folder
  holding your pins; your `~/.grok/config.toml` isn't written for a launch.
  What the session writes there, such as a `/settings` change or a refreshed
  sign-in, is carried back when grok exits. rig names any rig plugin grok
  doesn't load before it starts. `/rig:install-rig` makes `grok` run rig when
  grok is on your PATH. `/rig` switching is Claude Code only. The new
  *Supported tools* page lists what each tool gets.
- **rig 1.0.** The [docs](https://chris-peterson.github.io/rig) are rewritten
  around what rig is for: switching Claude Code between groups of plugins, so
  each session loads only the plugins its work needs. The home page says why
  that matters, *Getting started* walks through installing and the first
  launch, *Rigs* covers shaping rigs, folder rules, and switching mid-session,
  *Pins* covers developing plugins against a local checkout, and *Reference*
  holds the commands, the keys, and the `~/.rig/rigs.yml` format. The pages
  show the picker and the rig editor as they look in a terminal. *Using rig*
  is gone; its content is spread across these pages.
- `rig setup` shows the selected rig's rules in a box under its plugins, as
  `~/.rig/rigs.yml` holds them, so you can browse them without opening an
  editor. Under them, the file's path is a link: cmd+click it to edit the file
  directly, and the editor takes up what you save there, unless it has unsaved
  changes of its own, which it keeps and warns about.
- A launch with arguments, including plain `claude`, no longer opens the
  picker on its own when it has a plugin to install or a pin your rigs leave
  out. It installs what the rigs need and leaves that pin out, and the launch
  summary says so. It still stops at the picker when it would load a pin whose
  checkout you're starting in, or above, since the session would edit the
  files it runs on. `rig` alone and `--select` still open the picker, with the
  same notice when there's something to decide.
- **The launch key is now `g`, not `l`**, in the `--select` picker, and the
  `/rig` pane switches on `g` too. `l` now moves right, so the picker moves
  with `h` `j` `k` `l` as well as the arrow keys. The `/rig` pane's footer
  shows `h` `j` `k` `l` buttons that move its cursor the same way. `rig setup`
  takes `j` and `k` for down and up. The picker's footer reads `g Go` in place
  of `l Launch`, and the `/rig` pane's button reads `Go` in place of `Switch`;
  Shift+Enter and the 🚀 still launch.
- The picker's title names its mode, `rig select`, as `rig setup` and the
  `/rig` pane's `rig switch` do; the command line that opened it moves to the
  bottom border.

## 0.5.0

- `p` in the `--select` picker pins the plugin on the cursor's row. rig pins
  the checkout it finds without asking for a path, and when it finds none,
  opens a folder browser so you can point at one. It refuses a folder that
  holds no plugin, or a different plugin than the row's. Before, the picker
  could unpin but never pin.
- `rig pin <name>` finds clones without a `clones:` entry in
  `~/.rig/rigs.yml`: an existing pin's checkout and its `origin` show where
  that host's clones live. Tab after `rig pin` offers those names too, and a
  name that still doesn't resolve says to pin it by path, `rig pin <path>`.
- `rig setup` no longer crashes when the cursor reaches a rig whose rules name
  only files (`exists:`) and no `path:`. It crashed while titling the rig's
  plugin list.
- A pin for a plugin with no installed copy, such as one you're writing that
  no marketplace lists yet, now loads in every launch without asking, with or
  without a terminal. The picker offers it selected, so you can still leave it
  out, and the launch summary marks it `no installed copy`. A pin for an
  installed plugin your rigs leave out is still offered unselected.
- A switch keeps the options you passed to Claude Code, such as `--plugin-dir`,
  `--model`, or `--add-dir`, so a plugin loaded by hand no longer disappears
  after `/rig`. The prompt doesn't carry over, and neither do the options that
  pick or start a conversation, such as `--continue`, `--resume`, or
  `--worktree`.
- A switch resumes the conversation quietly. rig used to open the relaunched
  session with a turn asking Claude to confirm the switch, which held up
  whatever you typed next, a second `/rig` included. A toast now names the
  rigs it switched to, and nothing is added to the conversation.

## 0.4.0

- `r` in `rig setup` opens the selected rig's rules in your editor: git's
  editor, or `$VISUAL`, `$EDITOR`, or `vi` without git. Saving and closing
  makes them unsaved changes, and the rig's box shows them. Rules that don't
  hold are refused with the reason, and the next `r` opens what you wrote.
- Tab after `claude --resume` or `-r` (and `rig use … --resume`) offers the
  current folder's sessions, newest first, each with its `/rename` title or the
  title Claude Code gave it. Run `/rig:install-rig` again to pick it up.
- Escape in the picker or the rig editor closes the message on show instead of
  cancelling. With no message showing, escape still cancels the picker.
- A plugin your project turns off (`false` under `enabledPlugins` in its
  `.claude/settings.json` or `settings.local.json`) stays off when a rig names
  it, and the launch summary says which file kept it out. A `false` in
  `~/.claude/settings.json` still gives way to the rig, and a plugin you pick
  on its own in the picker still loads.

## 0.3.0

- The `/rig` pane fits a sidebar: it names plugins without their marketplace
  (unless two share a name), staggers the rig names over two or more rows
  when they don't fit on one, and docks only as wide as that needs. The toast for
  a pin holding your folder ends in ✕; a click on it closes it.
- The `/rig` pane shows what you change against what the session loads: rigs
  and plugins coming in turn green, ones going turn red, and a line under the
  summary lists the plugins each way.
- `l` in the `/rig` pane with nothing changed closes the pane and keeps the
  session. It used to exit Claude Code without recording a switch, so rig
  ended instead of relaunching.
- `rig` with no arguments opens the `--select` picker at a terminal instead of
  printing its usage. `claude` with no arguments still launches the default
  rigs straight away.
- `rig pin` with no arguments pins the checkout you're in, and `rig unpin` with
  none unpins it. Listing the pins moved to `rig pins`, which indents them.
- A pin that loads while you launch inside its checkout, or in a folder above
  it, shows ❗ in place of 📌 in the picker, since the session runs on the
  files it edits. Its dialog warns about that and offers Skip for this launch,
  which loads the installed copy this once and leaves the pin in place.
- The picker's 🚀 counts down to launch: five `>` chevrons light toward it,
  one every half second, twice as fast under the pointer.
- A click anywhere in a rig's column toggles the rig, not only a click on its
  name; a click on a plugin's name still toggles the plugin.
- 📌 sits in front of a pinned plugin's name, in a margin of its own in the
  graph, as it does in `rig pins`.
- rig refuses a command it doesn't know: `rig --graph` or `rig lsit` stops
  with what to type instead, rather than opening the picker and handing
  Claude Code an option it refuses. A one-word prompt goes after `--`:
  `rig -- hi`. `claude hi` still starts a session with that prompt.
- The picker drops the line of instructions under the graph; the footer's key
  bindings say the same.
- The picker's legend sits in the graph's top border, so it no longer pushes
  the graph past the window's width, and the vertical scrollbar is thinner.

- A rig can carry `rules` that make it a default wherever they match, so a
  plain `claude` loads what the folder needs: `path` for where you launch
  (`~/src/acme/`, or `*infra*/` for any folder with infra in its name) and
  `exists` for files in the repo (`**/*.tf`, `SPEC.md`). The launch line says
  which rule added each rig, and `rig list` shows the defaults for the current
  folder. Rules add to the `default` list, which still applies everywhere.
- `/rig` replaces `/rig:switch` and opens the `--select` picker inside the
  session, set to what the session loads now: toggle rigs, single plugins, and
  pins, then `l` switches. Claude Code exits on its own and rig relaunches the
  conversation with what you picked, so there's no `/exit` to type. A toast
  names the pin that holds the current folder. `/rig <rig>...` switches
  straight to the rigs you name. This needs a Claude Code with function hooks
  (mods).
- The launch confirmation is gone. A launch with a pin to choose or a plugin
  to install opens the `--select` picker instead, with a toast saying why and
  the cursor on that pin. `l` launches, where `enter` used to.

## 0.2.0

- Closing the terminal under the `--select` picker, the launch confirmation,
  or the rig editor now ends rig. Started with SIGHUP ignored, it used to keep
  running with no terminal, using a full CPU core until killed.
- `--sandbox` launches run sandboxed Bash commands without a permission prompt
  again. Claude Code 2.1.325 started prompting for them by default; rig now
  sets `sandbox.autoAllowBashIfSandboxed` to keep the old behavior.
- With beacon installed, a session rig launches at a terminal shows its rigs
  on the pane badge, `web ✦ docs`, and a switch updates it when the
  conversation relaunches.
- After `/rig:switch` and `/exit`, the relaunched conversation opens with a
  turn saying the switch is done and what the new rigs bring, instead of
  coming back to the old "type `/exit`" message.
- `claude --select` (or `rig use <rig>... --select`) opens a picker before the
  launch: the `rig list --graph` table with `full` added. One cursor moves over
  the rig names and plugin rows with the arrow keys and tab, and space, enter,
  or a click toggles what it's on: a rig (`full` goes alone, and `base` always
  loads) or a single plugin. A rig you've taken a plugin from, or picked one
  of, shows a ◐ under its name where a loaded one shows a ✓, and the launch
  summary names those plugins: `base + web + x@m - a@m`. `e` opens the rig
  editor and comes back; `l`, Shift+Enter, or the 🚀 at the end of the footer
  launches, and `q` cancels.
- Toggling a pinned plugin's row in the picker shows the pin's checkout, its
  age, and whether it loads, with Unpin as the default and buttons to leave
  the plugin out of the launch or put it in, and to load the checkout or skip
  it; escape or the ✕ closes it.
- `rig use none` launches stock Claude Code with every plugin off, the base
  rig's and your pins included. It says what you'll go without and asks first,
  and refuses without a terminal to ask at.
- A launch with `full` says `all 40 plugins` rather than `base + full`.
- A 📌 marks pinned plugins in the launch summary, `rig pin`, `rig list`, the
  graph, the launch confirmation, and the rig editor, in place of the words
  "pinned" and "pins:".
- Tab completion for `rig use` offers the rigs again after a comma
  (`rig use web,<tab>`) and after comma-joined names, leaves out the rigs
  already named and `base`, and offers `--select` alongside `--sandbox`.

## 0.1.0

- `claude` launches Claude Code with the base rig and your default rigs, and
  `rig use web infra` with the base rig and the rigs you name (`web,infra`
  works too); `full` is every installed plugin. Those plugins are enabled for
  that session. Each launch turns off the plugins your
  `~/.claude/settings.json` enables, so `/plugin enable` works mid-session and
  lasts until the next launch. `rig` on its own prints its usage.
- Arguments rig doesn't recognize go to Claude Code unchanged, so prompts and
  flags work as they do with `claude`. Claude Code's own subcommands
  (`rig plugin list`, `rig mcp`) run without a rig.
- `rig setup` opens a full-screen rig editor, driven by the arrow keys, space,
  and the mouse: pick each rig's plugins, name it, and mark the default rigs.
  An interactive launch with no rigs opens it first, starting a base rig from
  the plugins your settings enable and suggesting draft rigs for the rest.
- `rig pin <path|name>` makes a local plugin checkout stand in for the
  installed copy in rigs that use it. `rig unpin` undoes it, and a bare
  `rig pin` lists the pins. A launch inside a pinned checkout, or from a
  folder that holds one, sets `CLAUDE_CODE_AUTO_MODE_SERVER=0`, since auto
  mode refuses edits there otherwise
  ([anthropics/claude-code#95982](https://github.com/anthropics/claude-code/issues/95982)).
- `rig --sandbox` runs Bash in Claude Code's sandbox with no unsandboxed
  commands.
- A launch with something to decide opens one confirmation screen: the rigs,
  which you can add to or take from, the plugins they load, marking what
  installs at launch, and the pins they leave to choose, each preselected as
  the launch would load it. `enter` launches, `q` cancels.
- `/rig:switch <rig>...` moves a session to other rigs: type `/exit` after it,
  and rig relaunches the same conversation with the new rigs' plugins.
- `/rig:install-rig` puts `rig` on your PATH with zsh tab completion and makes
  `claude` run rig, leaving a `claude` shell function of your own alone. A
  session start tells you when an update left the installed `rig` behind.
- `rig doctor` checks what a new zsh sees (the `rig` on PATH, the `claude`
  function, tab completion for both), prints the fix for each failed check,
  then runs Claude Code's own doctor. `claude doctor` does the same.
