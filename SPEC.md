# rig specification

rig launches Claude Code, Grok Build, or Codex with a chosen set of plugins (a rig),
loads pinned local plugin checkouts into every launch, and can run a Claude
Code session inside Claude Code's sandbox. It assumes none of the three: a
launch through `claude`, `grok`, or `codex` names its tool, and a launch
through `rig` finds the tools on PATH and, where there's more than one, lets
the user choose.

Requirements use [EARS syntax](https://alistairmavin.com/ears). Each is one of:
Ubiquitous (`The <system> shall …`), State-Driven (`While …`), Event-Driven
(`When …`), Optional (`Where …`), or Unwanted Behaviour (`If … then …`).

Each requirement is its own heading carrying a stable ID (`XX-NN`), one level
below its category's heading, so every requirement has a linkable anchor
(`SPEC.md#xx-nn`). Lettered decompositions (`XX-NNa`) each count as one.

## Concepts

- **rig**: a named set of plugins chosen for a kind of work. A launch loads the
  base rig and any number of other rigs on top of it.
- **base rig**: the rig named `base`, which every launch loads. First-run setup
  creates it from the plugins you want in every session.
- **full**: a rig that rig provides, holding every installed plugin.
- **none**: a preset that rig provides, launching the tool as it ships, with no
  plugins at all.
- **default rigs**: the rigs a launch adds to the base rig when it names none:
  the rigs listed as defaults, and the rigs whose rules match the working
  directory.
- **rule**: a condition on a rig, on the working directory's path or the files
  in its repository, under which the rig is a default rig.
- **pin**: a local plugin checkout that stands in for the plugin's installed
  copy, so changes to the checkout can be used for a stretch of real work
  before a marketplace release.
- **command**: the command-line tool a plugin ships for the user's PATH, as its
  `plugin.yml` declares it.
- **shim**: the file rig puts in `~/.local/bin` under a command's name, which
  runs the pinned checkout's copy of the command or the installed one's.
- **sandbox**: Claude Code's sandbox for Bash commands, which a launch can turn
  on.
- **launch**: one start of a tool through rig.
- **tool**: the coding agent a launch starts: Claude Code, Grok Build, or
  Codex. A launch *names* its tool when it runs as `rig claude`, `rig grok`, or
  `rig codex`, as the `claude`, `grok`, and `codex` shell functions do; a
  launch as `rig` alone *offers* the tools it finds on PATH.
- **tool tabs**: the row of tools across the top of the picker, one tab for
  each tool the launch offers.
- **switch**: moving a session to other rigs, carrying its conversation over.
- **event**: a bridge.ai announcement, one line of a tool call's output that
  starts with `codes.bridgeai.<plugin>/<entity>.<event>` and carries either
  nothing more or one space and a JSON object, per the
  [events spec](https://chris-peterson.github.io/claude-marketplace/spec/events.html).
- **relay file**: `~/.rig/events.jsonl`, where rig records the events sessions
  announce, whichever tool they run in, for a reader such as
  [Bridge](https://github.com/chris-peterson/bridge).

## Requirements

### `DEFINE`
Rig definitions

#### `DEFINE-01`
The system shall read rig definitions from a user-level file, each naming the
plugins it loads.

#### `DEFINE-02`
If the rig definitions give a rig anything but plugins and rules, give the base
rig rules, give a rule a condition other than `path` and `exists` or no
condition at all, define a rig named `full` or `none`, define no rig named
`base`, or list as a default a rig they don't define, then the system shall
refuse the launch, saying which.

### `COMPOSE`
Which rigs a launch loads

#### `COMPOSE-01`
The system shall load the base rig's plugins in every launch, along with the
plugins of each rig the launch names.

#### `COMPOSE-02`
When a launch names several rigs, separated by spaces, commas, or both, the
system shall load the plugins of all of them.

#### `COMPOSE-03`
When the user runs `rig use <rig>...`, the system shall launch the tool with
the base rig and the named rigs.

#### `COMPOSE-04`
When a launch names no rig, the system shall launch the tool with the base
rig and the default rigs.

#### `COMPOSE-05`
The system shall provide a rig named `full` that loads every installed plugin.

#### `COMPOSE-06`
When a launch names `none`, the system shall start the tool with every
plugin it knows of turned off, the base rig's and pinned plugins' included.

#### `COMPOSE-07`
When a launch names `none`, the system shall say what the session goes without
and launch only once the user at the terminal confirms.

#### `COMPOSE-08`
If a launch names `none` along with other rigs, or no one is at a terminal to
confirm it, then the system shall refuse the launch.

#### `COMPOSE-09`
If `rig use` names no rig before its other arguments, or its first name isn't
a rig, then the system shall refuse the launch, naming the rigs.

### `RULE`
Folder rules

#### `RULE-01`
Where a rig has rules, the system shall make it a default rig in a working
directory where any of its rules matches, a rule matching when each of its
conditions does.

#### `RULE-02`
When a rule gives a `path`, the system shall match the working directory against
it as git's `includeIf "gitdir/i:"` matches its pattern: ignoring case, `~/`
standing for the home folder, a pattern that doesn't start with `/` or `~/`
matching at any depth, `**` spanning folders, and a trailing `/` matching the
folder and everything under it.

#### `RULE-03`
When a rule gives `exists`, the system shall match it when a file that matches
one of its globs, from the root of the working directory's git repository,
is tracked there or untracked and not ignored, as GitLab CI's `rules:exists`
matches; outside a repository, when one of the first 10,000 files under the
working directory matches.

### `INSTALL`
Rig plugins not yet installed

#### `INSTALL-01`
If a rig names a plugin that is not installed, then the system shall install
it once an interactive launch goes ahead; where the picker is open, it shall
mark the plugin there and refuse the launch if the user cancels.

#### `INSTALL-02`
If a rig names a plugin that is not installed and no one is at a terminal to
confirm, then the system shall refuse the launch, naming the plugin.

### `LIST`
Listing the rigs

#### `LIST-01`
When the user runs `rig list`, the system shall list each rig with its plugins,
marking the base rig and the default rigs, and naming the rule that makes a rig
a default in the working directory.

#### `LIST-02`
When the user runs `rig list --json`, the system shall print the rigs, their
plugins and rules, and the default rigs as JSON.

#### `LIST-03`
When the user runs `rig list --graph`, the system shall print a table of
plugins against rigs, marking each rig that loads each plugin, listing the
installed plugins no rig names after the rest, then any pinned plugin neither
lists.

### `SETUP`
First-run setup

#### `SETUP-01`
When an interactive launch finds no rig definitions, the system shall run
first-run setup before launching.

#### `SETUP-02`
When first-run setup opens the rig editor, the system shall start a base rig
with the plugins Claude Code's settings enable already selected.

#### `SETUP-03`
When the user saves first-run setup, the system shall write the base rig to the
rig definitions.

#### `SETUP-04`
While the rig editor is open, the system shall show a draft rig for each group
of installed plugins that no rig names, whether the settings turn them on or
off, making a draft a rig only once the user keeps it under a name, as an
unsaved change like any other.

#### `SETUP-04a`
Where the `enabledPlugins` block of the user's Claude Code settings file
separates its entries into groups with blank lines, the system shall make one
draft rig per group, counting entries that are on and off alike, and suggest a
name: the plugin's own for a group of one, else the start the plugins' names
share, else their marketplace, else the first plugin's name, unique among the
rigs and drafts.

#### `SETUP-04b`
Where the `enabledPlugins` block has no blank-line groups, or doesn't list an
installed plugin, the system shall put those plugins in one draft rig per
marketplace, named after the marketplace, or after the plugin when it holds
one.

#### `SETUP-05`
When the user runs `rig setup`, the system shall open the rig editor on the
existing rig definitions.

#### `SETUP-06`
If a launch finds no rig definitions and no one is at a terminal, then the
system shall refuse the launch, naming `rig setup`.

### `EDITOR`
Rig editor

#### `EDITOR-01`
The rig editor shall list the rigs in one pane, the base rig first, the other
rigs and drafts after it, and `full` last, joined by a bracket, marking the
base rig and `full` as built in, with the plugins of the selected rig in a
second pane.

#### `EDITOR-02`
The rig editor shall offer every installed plugin, and every plugin a rig
names, as a candidate for the selected rig, and show `full` with every
installed plugin locked.

#### `EDITOR-03`
The rig editor shall move through rigs and plugins with the arrow keys, `j`
and `k`, or the mouse, and toggle the highlighted plugin with space or a click.

#### `EDITOR-04`
The rig editor shall show every rig other than the base rig as the base rig's
plugins in a box of their own, then `+`, then the rig's own box, and when the
user toggles a plugin in the base rig's box, move it into the rig.

#### `EDITOR-05`
When the user creates a rig, the system shall ask for its name, refusing a
name another rig has.

#### `EDITOR-06`
When the user presses space on a rig, the system shall make it a default, one
of the rigs a launch naming no rig uses, or stop it being one, marking the
defaults ★ and showing the rigs such a launch loads.

#### `EDITOR-07`
When the user presses `d` on a rig, the system shall delete it; if the user
deletes or renames the base rig or `full`, then the system shall refuse, saying
why.

#### `EDITOR-08`
When the user saves, the system shall write the rigs to the rig definitions
file, the base rig first and the rest in alphabetical order, each with its
plugins in alphabetical order and its rules in the order they're written.

#### `EDITOR-09`
If the user quits the rig editor with unsaved changes, then the system shall
ask whether to save them, `q` saving and quitting, `d` discarding, and escape
going back to the editor.

#### `EDITOR-10`
When the user presses F2 on a rig or double-clicks it, or presses `s` on a
draft or double-clicks it, the system shall open it for naming.

#### `EDITOR-11`
When the user renames a rig, the system shall carry the new name to the
default rigs.

#### `EDITOR-12`
The rig editor shall list the rigs between the base rig and `full` in
alphabetical order, re-sorting them as rigs are created or renamed.

#### `EDITOR-13`
When the user presses `>` on a plugin with a rig other than the base rig
selected, the system shall put the plugin in that rig and take it off the base
rig, and when the user presses `<` on a plugin, put it on the base rig and take
it out of the selected rig.

#### `EDITOR-14`
When the user presses `d` on a draft, the system shall dismiss it, and stop
offering its plugins as a draft once the rigs are saved.

#### `EDITOR-15`
When the user presses `r` on a rig other than the base rig and `full`, the
system shall open the rig's rules as YAML in git's editor, or where git isn't
on PATH in `$VISUAL`, then `$EDITOR`, then `vi`, and once the editor closes,
take the rules it saved as an unsaved change and name them in the rig's box;
if they don't parse or aren't rules, keep the rules as they were, say why, and
open what the user wrote on the next `r`.

#### `EDITOR-16`
While a rig is selected, the rig editor shall show its rules, read-only, in a
third box under its plugins, as YAML in the form the rig definitions file
holds them, marked when they aren't saved yet, over the rig definitions file's
path as a terminal hyperlink to the file.

#### `EDITOR-17`
When the rig definitions file changes outside the rig editor, the system shall
take up the change if the editor has none unsaved, or else keep its own and
say that saving would write over the change.

#### `EDITOR-18`
If the user names a rig with anything but letters, digits, `.`, `_`, and `-`,
or with a first character that isn't a letter or digit, then the system shall
refuse the name, saying which characters a name takes.

### `PIN`
Local pins

#### `PIN-01`
When the user runs `rig pin <path>`, the system shall record that checkout as a
pin for the plugin it holds.

#### `PIN-02`
When `rig pin` is given a name that is not a path, the system shall resolve it
to the local clone of that plugin's marketplace source repo, found under the
folder `clones:` in `~/.rig/rigs.yml` names for the repo's host, or, where it
names none, under the folder an existing pin's checkout and its `origin` show
that host's clones live in.

#### `PIN-03`
If a pin target holds no plugin manifest, `.claude-plugin/plugin.json` or
`.codex-plugin/plugin.json`, then the system shall refuse the pin; the pin
takes the plugin's name from the first of the two it holds.

#### `PIN-04`
If a pinned checkout is missing at launch, then the system shall stop the
launch, naming the pin and how to unpin it.

#### `PIN-05`
When the user runs `rig unpin <path|name>`, the system shall stop loading that
checkout.

#### `PIN-06`
When the user runs `rig pins`, the system shall list the pins, indented one
space, their checkouts lined up, with when each was pinned, colored at a
terminal without NO_COLOR green under a day old, yellow under a week, and red
after, each shading toward the next as the pin ages.

#### `PIN-07`
When a launch starts inside a pinned checkout or in a folder above it, the
system shall skip that pin for the launch, loading the installed copy where one
is, and note `skipped` on its line of the launch summary. When such a launch
opens the picker and a pin it skips would otherwise load, the system shall show
one warning naming each such pin, where `ok` (`o`), enter, escape, or `g` keeps
them skipped, `ignore (use inline version anyway)` (`i`) loads their checkouts,
and `c` cancels the launch. While a
pin loads whose checkout the launch starts in or above, the system shall mark it
❗ in place of 📌 in the picker and its legend, and warn in its dialog that the
session runs on the files it edits. The switch pane shall leave these marks and
the warning to the relaunch, as SWITCH-02 says.

> Rationale: a session that loads the checkout it edits runs on half-made
> changes, so loading it takes the user's say-so.

#### `PIN-08`
When a launch's rigs include a pinned plugin, the system shall load the pinned
checkout in place of the installed copy, unless PIN-07 skips it.

#### `PIN-09`
When an interactive launch's rigs do not include a pinned plugin that has a
copy installed for the working directory, the system shall leave that pin out,
and offer it in the picker not loading.

#### `PIN-10`
If a launch's rigs do not include a pinned plugin that has a copy installed
for the working directory and no one is at a terminal to ask, then the system
shall launch without that pin.

#### ~~`PIN-11`~~
~~Where a launch loads a pin whose checkout holds the working directory or sits~~
~~inside it, the system shall start Claude Code with~~
~~`CLAUDE_CODE_AUTO_MODE_SERVER=0`, unless the environment already sets it, and~~
~~say so before Claude Code starts.~~

~~> Rationale: works around anthropics/claude-code#95982 by putting auto mode on~~
~~> its billed classifier fallback. Claude Code 2.1.327 announced that fallback's~~
~~> removal, so this requirement expires with it; retire it once #95982 is fixed.~~

_Retired 2026-11-24: moved to [CLAUDE-03](#claude-03). The ID is not reused._

#### `PIN-12`
The system shall mark each pinned plugin with 📌 in front of its name wherever
it lists plugins or pins: the launch summary, `rig pins`, `rig list`, the graph,
the picker, the switch pane, and the rig editor, except where PIN-07 marks it ❗
in its place.

#### `PIN-13`
When the user toggles a pinned plugin's row in the picker, the system shall
show the pin's checkout, when it was pinned, and whether it loads, unpinning it
on enter or `u`, taking the plugin out of the launch or putting it in on a
second button or `l`, loading the checkout or skipping it on a third or `c`, and
closing on escape or a click on its ✕.

#### `PIN-14`
When the user runs `rig pin` or `rig unpin` with no arguments, the system shall
act on the checkout the working directory is in: for `pin`, the nearest folder
at or above it that holds a plugin manifest, either one PIN-03 names; for `unpin`, the pin whose
checkout holds it.

#### `PIN-15`
When a launch's rigs do not include a pinned plugin and no copy of it is
installed for the working directory, the system shall load the pin without
asking, offer it in the picker loading, and note `no installed copy` on its
line of the launch summary; a launch that starts in or above its checkout
offers it as PIN-07 says.

> Rationale: such a pin stands in for nothing, so pinning it can only mean
> loading it: a plugin under development that no marketplace lists yet.

#### `PIN-16`
If `rig pin` can't resolve a name to a checkout, then the system shall refuse
the pin, saying why and naming `rig pin <path>`.

#### `PIN-17`
When the user presses `p` on a plugin's row in the picker, the system shall
open the pin's dialog for a pinned plugin, and for any other, pin the checkout
its name resolves to as PIN-02 says, asking for no path, or, where it resolves
to none, open a folder browser.

#### `PIN-18`
When the user pins a folder from the picker's folder browser, the system shall
pin it for the row's plugin, refusing a folder that holds neither plugin
manifest PIN-03 names, or holds another plugin's, and saying why, and close the browser on escape or a
click on its ✕.

#### `PIN-19`
If `rig pin` names a plugin already pinned at another checkout, then the system
shall refuse the pin, naming `rig unpin`; where the checkout is already the
plugin's pin, it shall say so and change nothing.

#### `PIN-20`
If `rig unpin` names a path or name that matches no pin, or a name more than
one pin matches, or runs with no arguments where no pin's checkout holds the
working directory, then the system shall refuse it, naming the pins.

### `CLI`
A plugin's command

#### `CLI-01`
While a plugin that declares a command is pinned, the system shall have the
command's shim run the checkout's entry point, with the caller's arguments and
the entry point's exit status, whether the pin came from `rig pin` or the
picker; a pin that has no shim yet gets one at the next launch.

> Rationale: a pinned checkout's hooks call the plugin's command by name, and a
> released command may lack what they pass it.

#### `CLI-02`
When a plugin is unpinned, the system shall have its shim run the installed
copy's entry point, changing no file on PATH, and shall follow the plugin to
its updated install at each launch. The installed copy is Claude Code's, which
Grok Build loads too, or, where Claude Code has none, Codex's.

#### `CLI-03`
The system shall take a plugin's command from the `cli:` block of its
`plugin.yml`: `invoke`, the command line that runs it, whose paths are relative
to the plugin's root, and `name`, which defaults to the plugin's. Where a plugin
declares none, or names `rig` or one of the tools, the system shall write no
shim; where it can't use the declaration, it shall pin the plugin and say why
its command doesn't switch.

> Rationale: shipyard already reads this block to document a plugin's CLI, so
> beacon's and tack's released builds declare their commands. rig stays out so
> that a checkout that breaks `rig` can still be unpinned.

#### `CLI-04`
If `~/.local/bin` already holds a file of a command's name that is not rig's
shim, then the system shall leave it alone and name it, unless all the file does
is run a file in the pinned checkout or in an installed build of the same
plugin, as a plugin's own install step writes it; that one the system shall
replace with the shim, saying so. Once a plugin is unpinned, the system shall
not write its shim again where the user or the plugin has removed or replaced
it.

#### `CLI-05`
While a session runs whose launch loaded a pinned plugin's installed copy in
place of its checkout, the system shall have the plugin's shim run the installed
copy's entry point in that session.

#### `CLI-06`
If the copy of a command that a shim would run is missing, or the plugin is
neither pinned nor installed, then the shim shall say so and exit 127.

#### `CLI-07`
When the user runs `rig pins`, the system shall name each pin's command, and say
so where it doesn't switch with the pin.

#### `CLI-08`
While a plugin is pinned whose command switches with the pin and whose
checkout's `cli:` block declares `completions`, a command line that prints the
command's zsh completion, the system shall hold what it prints in
`~/.zsh/completions/_<command>`, written when the plugin is pinned and at each
launch, and shall keep the file it replaces. If the command line fails or prints
no zsh completion, then the system shall leave the file as it is and say why.

> Rationale: a checkout's new subcommands and options otherwise complete as the
> released command's do. The script is printed rather than installed so that rig
> alone decides which copy's completion is in place.

#### `CLI-09`
When a plugin is unpinned, or its command stops switching with its pin, the
system shall put back the completion file that the checkout's replaced, or
remove the checkout's where there was none. A completion the plugin's own
installer writes while the plugin is pinned becomes the one put back.

### `LAUNCH`
Launch

#### `LAUNCH-01`
The system shall pass every argument it does not consume to the tool
unchanged.

#### `LAUNCH-02`
When a launch starts, the system shall print the rigs, the rule that made each
rig a default, the pins, if any, and, in Claude Code, the sandbox, if it is on,
or, in Grok Build and Codex, the tool's name, before the tool starts.

> Rationale: a line that reports a launch's default, no pins or the sandbox
> off, says nothing the user needs before every launch, and pushes the lines
> that do up the screen.

#### `LAUNCH-03`
When the user runs `rig` with arguments that start with an option or a prompt
of more than one word, the system shall launch the default rig and pass the
arguments to the tool; if they start with a single word that is neither
rig's command nor the tool's, then the system shall refuse it as an unknown
command. Where the launch names its tool, the system shall pass such a word to
the tool as its prompt, as the tool itself would take it.

#### ~~`LAUNCH-04`~~
~~When the first argument is a Claude Code subcommand, the system shall run~~
~~Claude Code with the arguments unchanged, without loading a rig.~~

_Retired 2026-11-24: moved to [TOOL-03](#tool-03). The ID is not reused._

#### `LAUNCH-05`
When an interactive launch has arguments and no `--select`, the system shall
launch without the picker, whatever it has to install or pins to choose, each
pin loading as the picker would offer it, unless it offers more than one tool
(TOOL-07), or skips a pin it would otherwise load because the working
directory is in or above its checkout: then it shall open the picker first,
with PIN-07's warning for such a pin. When the picker opens on
a launch with a plugin to install or a pin to choose, it shall start with its
cursor on the first pin to choose, else the first plugin to install, and a
notice naming each pin the rigs leave out that has an installed copy, and the
plugins that install at launch.

#### `LAUNCH-06`
While an interactive launch runs, the system shall stay running until Claude
Code exits, leaving Ctrl-C to Claude Code, and then exit with Claude Code's
exit status.

#### `LAUNCH-07`
Where a launch passes `--select`, the system shall first show a picker headed
`rig select` with the command line that opened it, under the tool tabs
(TOOL-09): the plugins against the rigs as
`rig list --graph` shows them, with `full` among the rigs, each row on one line,
marking under each rig whether the launch loads it whole or in part, with one
cursor on a rig's name or a plugin's row that the arrow keys, `h`, `j`, `k`,
`l`, and tab move,
toggling what the cursor is on with space or enter, a rig other than the base
rig toggling on a click on its name or anywhere in its column, a plugin
toggling on a click on its name, launching on `g`,
Shift+Enter, or a click on the footer's 🚀, and refusing the launch on `c`.

#### `LAUNCH-09`
When the user chooses `full` in the picker, the system shall take away the other
rigs chosen, and when the user chooses another rig, take away `full`.

#### `LAUNCH-10`
When the user presses `e` in the picker, on the graph or on the tool tabs, the
system shall open the rig editor, then reopen the picker on the edited rigs,
keeping the rigs and the tool chosen that still exist.

#### `LAUNCH-11`
When the user toggles a plugin with no pin in the picker, or chooses to on a
pinned plugin's dialog, the system shall take that plugin out of the launch, or put it in,
whatever rigs hold it, marking each rig the launch then loads only part of as partly loaded,
explaining that mark only while some rig carries it, and naming the plugins
picked and taken out after the rigs.

#### `LAUNCH-08`
If a launch passes `--select` and no one is at a terminal, then the system
shall refuse the launch.

#### `LAUNCH-12`
When a launch's rigs include `full`, the system shall describe it as all of its
plugins, naming the ones taken out, in place of the rigs.

#### `LAUNCH-13`
The picker shall end its footer with a `go` 🚀 launch item, animated unless
Textual's animations are off, that launches on a click.

#### ~~`LAUNCH-14`~~
~~Where beacon is installed, when a session rig launched at a terminal starts,~~
~~the system shall put the project's name on beacon's pane badge, followed by~~
~~` · ` and the session's rigs separated by ` ✦ `.~~

_Retired 2026-11-27: the badge was noise; `/rig` shows a session's rigs when
you want them. The ID is not reused._

#### `LAUNCH-15`
If the terminal goes away while the picker or the rig editor is open, then the system shall exit as a hangup ends it, even when it
started with SIGHUP ignored.

#### ~~`LAUNCH-16`~~
~~If a launch's arguments carry, before any `--`, an option that neither rig nor~~
~~Claude Code's `--help` lists, then the system shall refuse the launch before~~
~~the picker opens, naming the option.~~

_Retired 2026-11-24: moved to [TOOL-04](#tool-04). The ID is not reused._

#### `LAUNCH-17`
While the picker or the rig editor shows a message, the system shall take the
message away on escape, leaving the picker or editor open; with no message on
show, escape refuses the picker's launch.

#### `LAUNCH-18`
When a session rig launched starts, other than by a switch's relaunch, the
system shall name what the session launched, and warn about each pin it loads
whose checkout the session runs in or above that the session runs on the files
it edits: in Claude Code with a toast for each, and in Grok Build and Codex
with a message from rig's `SessionStart` hook. In Codex the hook shall also
supply that message as context for the assistant's first reply.

> Rationale: each tool's screen replaces the summary rig prints before it
> starts. Grok Build and Codex have no toast a plugin can show, so they get the
> hook's message: Grok Build shows it once its welcome card gives way to the
> conversation, and Codex, which runs `SessionStart` hooks with the first turn,
> shows it above the first reply (checked against Grok Build 1.0.100 and Codex
> 0.172.0, 2026-12-02).

#### `LAUNCH-20`
The footers of the picker and the rig editor, and the buttons of their dialogs,
shall tie each action to its key:
where a word of the action's name starts with the key, by underlining that
letter, and otherwise by putting the key in front of the name.

#### `LAUNCH-19`
Where LAUNCH-02's summary goes to a terminal and `NO_COLOR` is not set, the
system shall show the rigs in bold, the rule line, a pin's notes, and a pin
that doesn't load dimmed, the lines that change what the rigs load (plugins
turned off, left off by a project, the auto mode server) in yellow, and the
sandbox on in green.

> Rationale: the summary is read at a glance before the tool's screen replaces
> it, so what the launch loads stands out and why it does recedes. The colors
> are the terminal's named ones, not theme.yml's, so they read on a light
> terminal as well as a dark one.

### `SWITCH`
Switching rigs mid-session, in Claude Code and Grok Build

#### `SWITCH-01`
When the user runs `/rig <rig>...` in a session rig launched at a
terminal, the system shall record the switch and exit Claude Code; if the rigs
named are the ones the session runs, then the system shall say so and keep the
session without relaunching it.

#### `SWITCH-02`
When Claude Code exits after a recorded switch, the system shall launch the
named rigs resuming the same conversation, with the launch's sandbox state:
with the plugins and pins chosen in the switch pane, without asking again, or,
for a switch that names rigs, offering pins as any launch does. The resumed
conversation shall open with no new turn, and a toast naming what the session
switched to, and another for each pin it loads whose checkout the session runs
in or above, warning that the session runs on the files it edits.

#### `SWITCH-03`
If the user runs `/rig`, naming rigs or not, in a session rig did not
launch at a terminal, then the system shall refuse the switch, naming the
command that resumes the conversation with those rigs, or with the session's
own.

#### `SWITCH-04`
If `/rig` names a rig that isn't defined, then the system shall refuse
the switch, naming the rigs.

#### `SWITCH-05`
When the user runs `/rig` naming no rig in a session rig launched at a
terminal, the system shall open a pane with the picker's graph, set to the
rigs, plugins, and pins the session loads, toggling them as the picker does,
with a toast ending in ✕ naming each pin PIN-07 skips that would otherwise
load and whether its checkout loads, and `h`, `j`, `k`, and `l` buttons that move its
cursor as the arrow keys move the picker's; it shall record the switch and exit Claude Code on
`g`, or, when the picks are what the session already loads, close and keep the
session, and close without a switch on escape or `c`. The pane shall name each
plugin without its marketplace unless two rows share the name, stagger the rig
names over as few rows as fit when the pane is too narrow for them on one, and
ask a docked seat for no more width than two such rows take. Against what the
session loads, it shall show each rig and plugin the switch brings in in green
and each it takes out in red, listing those plugins under the summary.

#### `SWITCH-06`
When a switch relaunches Claude Code, the system shall pass it the options the
launch before it passed through, each with its values as `claude --help` says
it takes them, leaving out the prompt, anything after `--`, and the options that
pick or start a conversation.

#### `SWITCH-07`
When the user runs `/rig <rig>...` in a Grok Build session rig launched at a
terminal, the system shall record the switch and end that session, without
giving the prompt to the model, so the conversation relaunches with those rigs.
If the rigs named are the ones the session runs, then the system shall say so
and keep the session without relaunching it. If that session was not launched
by rig at a terminal, then the system shall refuse, naming `grok use` with
those rigs and the session. Outside a Grok Build session the system shall leave
the prompt alone.

#### `SWITCH-08`
When Grok Build exits after a recorded switch, the system shall launch the
named rigs resuming the same conversation, rebuilding that launch's grok home,
with the options the launch before it passed through, each with its values as
`grok --help` says it takes them, leaving out the prompt, anything after `--`,
and the options that pick or start a conversation: with the plugins and pins
chosen where the switch recorded them, without asking again, or, for a switch
that names rigs, offering pins as any launch does. Cancelling that offer shall
resume the rigs already in use. The resumed conversation shall open with no new
turn, and a message naming what the session switched to. It shall not show the
hook block that kept the command from the model.

#### `SWITCH-09`
When the user runs `/rig` naming no rig in a Grok Build session rig launched
at a terminal, the system shall open the picker set to the rigs, plugins, and
pins the session loads, without giving the prompt to the model. Confirming
shall end the session and launch that pick resuming the same conversation.
Cancelling shall keep the session. When the session has already exited with
that request recorded, confirming resumes the pick and cancelling resumes the
rigs already in use.

### `TOOL`
The tool a launch starts

#### `TOOL-01`
The system shall launch the tool a launch names, or else the one it offers or
the user chooses, reading the same rig definitions and pins whichever tool a
launch starts.

> Rationale: nothing yet calls for a rig's plugins, or a pin, to differ by
> tool, so every tool reads the same ones and the picker's graph is the same on
> every tab. The tool tabs leave room for that to change: a later revision may
> let a rig, a default, or a pin apply to some tools and not others, shown on
> the tabs it applies to.

#### `TOOL-02`
When the user runs `rig claude`, `rig grok`, or `rig codex`, the system shall
treat the arguments that follow as arguments to `rig`, launching that tool
without asking which, with the default rigs when none follow.

#### `TOOL-03`
When the first argument is a command the tool's `--help` lists, the system
shall run the tool with the arguments unchanged, without loading a rig; for a
launch as `rig`, the tool is the one on PATH whose `--help` lists it.

#### `TOOL-04`
If a launch's arguments carry, before any `--`, an option that neither rig nor
the tool's `--help` lists, then the system shall refuse the launch before the
picker opens, naming the option; a launch as `rig` offers only the tools that
take each of its options, and is refused when none does.

#### `TOOL-05`
Where no other shell function defines `claude`, the install shall make `claude`
run `rig claude`; where Grok Build is on PATH and no other shell function
defines `grok`, make `grok` run `rig grok`; and where Codex is on PATH and no
other shell function defines `codex`, make `codex` run `rig codex`.

#### `TOOL-06`
When a launch runs as `rig`, the system shall offer each tool it launches that
is on PATH, in the order Claude Code, Codex, Grok Build, launching the one it
offers without asking where it offers only one; where none is on PATH, it shall
refuse the launch, naming the three commands it looks for.

#### `TOOL-07`
When an interactive launch as `rig` offers more than one tool, the system shall
open the picker so the user chooses the tool, whatever the launch's arguments,
with the tab of the first tool it offers selected.

> Rationale: a launch as `rig` doesn't say which tool it wants, so rig shouldn't
> assume one; a launch through `claude`, `grok`, or `codex` already did.

#### `TOOL-08`
If a launch as `rig` offers more than one tool, and no one is at a terminal to
choose or the launch names `none`, then the system shall refuse the launch,
naming `rig <tool>` for each tool it offers.

#### `TOOL-09`
The picker shall show a tab for each tool the launch offers above the graph,
the chosen tool's tab selected, choosing a tool on `t`, which moves to the next
tab and wraps, or a click on its tab; where the launch names its tool or offers
only one, it shall show that tool's tab alone and read-only, marked `detected`
when rig found it on PATH. Where it offers more than one, the tabs shall hold
the focus when the picker opens, left and right or tab and shift+tab choosing
the tool, down, `j`, enter, or space moving the focus to the graph, and up or
`k` from the rig names moving it back. The picker's outline, the graph's box, the selected
tab's underline, and the launch item shall take the chosen tool's brand color,
as `theme.yml` names it, and the launch item shall name the tool. While Claude
Code's tab is selected, the picker shall show the launch's sandbox state under
the graph.

#### `TOOL-10`
If the first argument of a launch as `rig` is a command the `--help` of more
than one tool on PATH lists, then the system shall refuse it, naming
`rig <tool> <command>` for each.

### `CLAUDE`
Launching Claude Code

#### `CLAUDE-01`
When a Claude Code launch uses rigs, the system shall start Claude Code with their
plugins enabled for that session, setting no other plugin's state apart from
pins, so a plugin enabled during the session loads. A rig plugin that a project
settings file covering the working directory sets to `false` is left to the
settings files and named on the launch summary, unless the user picked it on
its own; a `false` in the user's settings file does not keep it out.

#### `CLAUDE-02`
When a Claude Code launch starts, the system shall turn off each plugin the user's Claude
Code settings file enables, naming the ones the launch's rigs don't include.

#### `CLAUDE-03`
Where a launch loads a pin whose checkout holds the working directory or sits
inside it, the system shall start Claude Code with
`CLAUDE_CODE_AUTO_MODE_SERVER=0`, unless the environment rig started in already
sets it, and say so before Claude Code starts.

> Rationale: works around anthropics/claude-code#95982 by putting auto mode on
> its billed classifier fallback. Claude Code 2.1.327 announced that fallback's
> removal, so this requirement expires with it; retire it once #95982 is fixed.

#### `CLAUDE-05`
If a Claude Code launch's arguments carry `--settings`, then the system shall
refuse the launch, naming the user's and the project's settings files to put
those settings in.

> Rationale: rig starts Claude Code with a `--settings` of its own (CLAUDE-01),
> and a second one replaces the first rather than adding to it.

#### `CLAUDE-04`
Where a Claude Code launch passes `--sandbox`, the system shall start Claude Code with the
sandbox on, running sandboxed commands without a permission prompt outside auto mode (where Claude Code 2.1.345 checks them like any other command), failing if
the sandbox is unavailable and allowing no unsandboxed commands.

### `GROK`
Launching Grok Build

#### `GROK-01`
When a launch starts Grok Build, the system shall start it with a grok home of
its own for that launch, linking each entry of the user's grok home
(`$GROK_HOME` where the environment sets it, else `~/.grok`) other than
`config.toml` and `plugins`, so the launch writes no file another grok session
reads.

#### `GROK-02`
When a launch starts Grok Build, the system shall write the launch's
`config.toml` as the user's, with its `[plugins]` table replaced by one that
enables each of the launch's plugins by its name without the marketplace.

#### `GROK-03`
When a launch starts Grok Build, the system shall fill the launch's `plugins`
folder with a link to each entry of the user's grok `plugins` folder and, for
each pin the launch loads, a link to its checkout under the plugin's name,
standing in for the installed copy.

#### `GROK-04`
When Grok Build exits, the system shall carry each file the session wrote in
the launch's grok home back to the user's: a changed `config.toml` with the
user's own `[plugins]` table kept, and each other entry the session created or
replaced, keeping the user's own where both hold a folder by the same name and
naming it; then remove the launch's grok home and exit with Grok Build's exit
status.

#### `GROK-05`
If the user's `config.toml` changed while a Grok Build launch ran, and the
session changed the launch's copy too, then the system shall leave the user's
file as it is, keep the session's copy beside it, and name both.

#### `GROK-06`
When a launch starts Grok Build, the system shall pass `--sandbox` to it as
Grok Build's own option, with its value.

#### `GROK-07`
While a launch starts Grok Build, the system shall leave Claude Code's settings
files unchanged and set no Claude Code environment variable.

#### `GROK-08`
If Grok Build doesn't load one of a launch's plugins, as `grok inspect` reports
in the launch's grok home, then the system shall name it before Grok Build
starts.

#### `GROK-09`
When a launch starts Grok Build, the system shall put its grok home at the
first numbered path no running Grok Build launch holds, so a later launch
reuses the path, and a command grok remembers as always allowed from a pinned
plugin keeps applying.

### `CODEX`
Launching Codex

#### `CODEX-01`
When a launch starts Codex, the system shall start it with a Codex home of its
own, at the first numbered path no running Codex launch holds, linking each
entry of the user's Codex home (`$CODEX_HOME` where the environment sets it,
else `~/.codex`) other than `plugins`, and pointing
`CODEX_SQLITE_HOME` at the user's Codex home unless the environment sets it, so
the session's history, sessions, and settings land where plain `codex` finds
them.

> Rationale: Codex reads its plugins only from `$CODEX_HOME/plugins/cache`, and
> has no flag like Claude Code's `--plugin-dir`. Codex writes `config.toml`
> through a link in place, so hook trust granted in a session persists, and
> `CODEX_SQLITE_HOME` keeps its SQLite stores and their `-wal` and `-shm` files
> beside the user's (checked against Codex 0.172.0, 2026-11-30). The reused
> path keeps a command Codex remembers as approved from a pin's scripts
> applying, as GROK-09 does for Grok Build.

#### `CODEX-02`
When a launch starts Codex, the system shall fill the launch's `plugins` folder
with a link to each entry of the user's other than `cache`, and its `cache`
folder with a link to each marketplace folder of the user's and, for each pin
the launch loads, a copy of the checkout's files that git doesn't ignore,
without `.git`, as plugin `<name>@rig-pins`, with Claude Code's mods
(`modules`) taken out of the copy's `hooks/hooks.json`.

> Rationale: Codex 0.172.0 refuses a hooks file with a field it doesn't know,
> and with it every hook in the file, so a pin with a mod ran none of its hooks
> in Codex (checked 2026-12-02). Codex 0.172.0 skips a plugin whose version folder or manifest is a
> link, and skips every hook of a plugin whose folder holds any link, so a pin
> can't be linked as it is for Grok Build (checked 2026-11-30). The copy is made
> anew for each launch, so an edit to the checkout reaches the next launch
> without pinning again. Codex loads a plugin under a marketplace it has no
> record of, and `rig-pins` keeps a pin's hook trust and plugin data apart from
> the released copy's, as `--plugin-dir` does in Claude Code. Codex turns a
> plugin's `commands/` into skills when it installs one, not when it loads one,
> so a pin's slash commands don't reach Codex.

#### `CODEX-03`
When a launch starts Codex, the system shall pass it a `-c plugins={…}` override
that enables each plugin Codex has installed from a marketplace whose name is
one of the launch's plugins, turns off each other one, and enables each pin the
launch loads in place of its installed copies, leaving the user's `config.toml`
unchanged. The system shall name each account-managed plugin in Codex's local cache
as left to Codex.

> Rationale: rig matches a rig's plugins to Codex's installs by name, as it does
> for Grok Build, since a plugin can be installed from a different marketplace
> in each tool. Codex splits a dotted `-c` key on every `.`, quotes or no, so
> `-c plugins."x@m".enabled=false` is silently ignored; an inline table is the
> form it reads. Codex's remote plugins (`openai-curated-remote`, installed by
> default with the account) take no override, either way, and give the
> session no skills of their own (checked against Codex 0.172.0, 2026-11-30).

#### `CODEX-04`
The system shall identify installed plugins from version directories in
Codex’s local plugin cache that contain a Codex or Claude plugin manifest.
It shall ignore incomplete entries and symlinked versions or manifests.
An absent cache shall allow a first launch with pins. An unreadable cache
shall stop the launch and report the error.

#### `CODEX-05`
If one of a launch's plugins is neither installed in Codex nor a pin the launch
loads, then the system shall name it before Codex starts, as `codex plugin add`
would take it to install it.

#### `CODEX-06`
When Codex exits, the system shall carry each entry the session created or
replaced in the launch's Codex home, its `plugins` folder, or its `cache` folder
back to the user's, keeping the user's own where both hold a folder by the same
name and naming it, then remove the launch's Codex home and exit with Codex's
exit status.

#### `CODEX-07`
When a launch starts Codex, the system shall pass `--sandbox` to it as Codex's
own option, with its value.

#### `CODEX-08`
While a launch starts Codex, the system shall leave Claude Code's settings
files unchanged and set no Claude Code environment variable.

#### `CODEX-09`
A launch or switch shall determine plugin settings from local files and start
the Codex client without running `codex plugin list` or waiting for an account
marketplace lookup. An explicit plugin-list command shall still pass through.

#### `CODEX-10`
When a user invokes `$rig:switch` in the local CLI launched by the Codex
switch prototype with the rig plugin loaded, rig shall open
its interactive picker on the current rigs, plugins, and pins. Cancelling or
confirming unchanged picks shall return control to the running client.
On confirmation of unchanged picks the skill shall say in the conversation
that the switch was ignored because the session already uses that selection.
Confirming changed picks shall close that client and resume its exact thread
with the new selection. On launch and after switching, the prototype shall
show the active rig in a highlighted row below the Codex composer before the
user types. It shall stay visible through redraws and resizing until the
user presses Enter or opens the picker.
The request shall work with workspace-write sandbox
permissions and a read-only uv cache. The plugin shall expose this skill
only to Codex.
Starting the prototype with `--resume <thread-id>`
shall open that saved thread with the rigs and pins chosen for this launch.

#### `CODEX-11`
Where rig is installed in Codex, or pinned, Codex shall run rig's hooks, from a
hooks file of their own that the Codex manifest names.

> Rationale: Codex 0.172.0 refuses `hooks/hooks.json` over Claude Code's mods
> (`modules`), and with it every hook in the file. CODEX-02 takes them out of a
> pin's copy, but nothing does for an installed one.

### `RELAY`
Event relay

#### `RELAY-01`
When a shell command run by a tool call prints an event, in a session of any
tool the system supports, the system shall append one record per event to the
relay file. An event is a line holding only
`codes.bridgeai.<plugin>/<entity>.<event>`, alone or followed by one space and a
JSON object.

> Rationale: only shell commands count, since other results repeat events. A
> subagent's result can quote the events its commands printed, and a file read
> can quote one from a document.

#### `RELAY-02`
The system shall write each relay record as one JSON line carrying the time, the
tool's slug, the session id, the working directory, the tool call's id, the path
of the session's own record, the event's key, and its body (`{}` for an event
without one). The path shall be one that lasts after the session, and for a
Claude Code subagent's call, the subagent's own record.

> Rationale: Codex and Grok Build report the path through the launch's own home
> (CODEX-01, GROK-01), which rig removes when the session ends. Claude Code
> reports the parent session's record for a subagent's call.

#### `RELAY-03`
The system shall take a relay record's tool from the hook's input, and never
from `RIG_TOOL`.

> Rationale: a Codex or Grok Build started from a session's shell inherits that
> session's `RIG_TOOL` (seen from Claude Code, 2026-12-22).

#### `RELAY-04`
When a hook's input holds no `codes.bridgeai.` and names no saved output, and
its session has no background command being followed, the system's relay hook
shall exit without parsing it; in Codex, it shall read no more than its session's
record gained since the last hook. It shall print nothing, give up after five
seconds, and never fail or block a tool call.

#### `RELAY-05`
The system shall keep the last seven days of events in the relay file, dropping
older ones as new ones arrive.

#### `RELAY-06`
When a shell command runs in the background in Claude Code or Grok Build, the
system shall relay the events it has printed each time one of the session's
hooks runs, among them the one that reports the command finished, under the id
of the call that started it.

> Rationale: the call's own hook runs as the command starts, before it prints
> anything. Both tools name the file its output goes to.

#### `RELAY-07`
Where Claude Code or Grok Build cuts a long output short and names the file that
holds the whole of it, the system shall take the events from that file.

> Rationale: Claude Code names no file for a command that fails, so an event in
> the part it cuts from a failed command's output (past 10,000 characters) isn't
> relayed (Claude Code 2.1.356).

#### `RELAY-08`
In Codex, the system shall take a command's events from its entry in the
session's record, whichever hook runs next, and from the hook's own output where
the record doesn't have the call. It shall not relay commands a resumed or
forked session's record already held when the session started.

> Rationale: Codex gives the hook only what its last poll of a command returned,
> and runs no hook for a command it never polls again, but it writes each
> finished command's whole output to the record before the hook runs. It leaves
> out the middle of an output past about 64 KB, so an event there isn't relayed.
> A subagent's hooks carry its parent's session id but name the subagent's own
> record, so how far the relay has read is kept for each record. A subagent ends
> with a `SubagentStop` hook, never a `Stop` (Codex 0.172.0).

#### `RELAY-09`
The system shall let only the file's owner read the relay file, and shall append
to it and trim it one session at a time, so that no session's record is lost.

> Rationale: events carry titles and URLs from private work. A trim replaces the
> file, so a reader following it reopens it when it does.

### `SHELL`
Shell integration

#### `SHELL-01`
When the user runs `/rig:install-rig`, the system shall put a `rig` command on
PATH that runs the installed version.

#### `SHELL-02`
When a Claude Code or Grok Build session starts and the `rig` command on PATH
runs a version other than the one installed, the system shall tell the user to
run `/rig:install-rig`; a `rig` that runs a checkout outside the plugin cache
counts as current.

> Rationale: `just trial-on` points `rig` at a checkout on purpose, to try it.
> Codex keeps its own copy of the plugin, which the `rig` on PATH never runs, so
> the check would call every install outdated there.

#### `SHELL-03`
The system shall accept `rig plugin pin|unpin`, and so `claude plugin
pin|unpin`, as `rig pin|unpin`.

#### ~~`SHELL-04`~~
~~Where no other shell function defines `claude`, the install shall make `claude`~~
~~run `rig claude`.~~

_Retired 2026-11-24: moved to [TOOL-05](#tool-05). The ID is not reused._

#### `SHELL-05`
When the user runs `rig` with no arguments and someone is at a terminal, the
system shall launch as `rig --select` does, opening first-run setup first when
no rigs are defined; with no one at a terminal, it shall print its usage without
launching a tool.

#### ~~`SHELL-06`~~
~~When the user runs `rig claude`, the system shall treat the arguments that~~
~~follow as arguments to `rig`, launching the default rig when none follow.~~

_Retired 2026-11-24: moved to [TOOL-02](#tool-02). The ID is not reused._

#### `SHELL-07`
When the user runs `rig --help`, `rig -h`, or `rig help`, the system shall print
its usage; when the user runs `rig --version`, it shall print its version,
marked as a development build with its commit when it runs from a git
checkout.

#### `SHELL-08`
When the user runs `/rig:install-rig`, the system shall install rig's zsh
completion, add to `~/.zshrc` only the lines that load it and rig's shell
functions that aren't there already, and warn when the folder that holds `rig`
isn't on PATH; if `rig install-cli` runs with no `uv` on PATH, then it shall
refuse the install, naming `uv`.

#### `SHELL-09`
When the user runs `/rig:install-rig` and `uv` isn't on PATH, the system shall
offer to install it, with Homebrew where `brew` is on PATH or with uv's own
installer, and shall go on with rig's install once uv is in place; it shall
install neither uv nor rig until the user chooses.

> Rationale: rig runs through uv, and someone installing a Claude Code plugin
> may not have it. The tool is theirs, so they pick where it comes from.

### `TAB`
Tab completion

#### `TAB-01`
When the user completes the first argument of `rig`, the system shall offer
rig's commands and the tools it launches that are on PATH; after `claude`, or
as `claude`'s first argument, it shall offer Claude Code's subcommands too.

#### `TAB-02`
Where `claude` runs rig, the system shall complete `claude` as it completes
`rig claude`.

#### `TAB-03`
When the user completes an argument of `rig use` that follows only rig names,
or a rig name after rig names joined by commas, the system shall offer the rigs
not yet named apart from the base rig, `full` among them, and `none` when
nothing is named yet.

#### `TAB-04`
When the user completes an argument of `rig pin`, the system shall offer the
marketplace plugins that resolve to a local clone as PIN-02 says and aren't pinned, along with
directories.

#### `TAB-05`
When the user completes an argument of `rig unpin`, the system shall offer the
pinned plugins.

#### `TAB-06`
When the user completes a flag of a launch, the system shall offer `--sandbox`
and `--select`.

#### `TAB-07`
When the user completes the value of `--resume` or `-r` in a launch, the system
shall offer the Claude Code sessions of the working directory, newest first,
each described by its `/rename` title, else the title Claude Code gave it, else
its first prompt.

### `DOCTOR`
Doctor

#### `DOCTOR-01`
When the user runs `rig doctor`, the system shall check that the `rig` command
a new zsh finds on PATH runs the installed version, or a checkout outside the
plugin cache, as SHELL-02 counts it.

#### `DOCTOR-02`
When the user runs `rig doctor`, the system shall check that `claude` runs rig
in a new zsh, naming the file that defines `claude` when it doesn't.

#### `DOCTOR-03`
When the user runs `rig doctor`, the system shall check that a new zsh
completes `rig` and `claude` with the installed version's completion.

#### `DOCTOR-04`
If a doctor check fails, then the system shall print the command that fixes it
and exit non-zero.

#### `DOCTOR-05`
When the user runs `rig doctor`, the system shall run Claude Code's `doctor`
after its own checks.

#### `DOCTOR-06`
When the user runs `rig doctor`, the system shall check, for each command a pin
declares or rig holds a shim for, that a new zsh finds rig's shim under its name
and that the entry point the shim runs exists.

#### `DOCTOR-07`
When the user runs `rig doctor`, the system shall check, for each pinned
command whose completion switches, that a new zsh completes it with the pinned
checkout's current completion.
