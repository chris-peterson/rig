# rig: Spec Coverage Status

Tracking status of the requirements declared in [`SPEC.md`](SPEC.md).
Maintained by `/sextant:spec-status`.

**Last audit:** 2026-12-28
**Spec version:** root SPEC.md (unversioned)
**Plugin version:** 1.2.0
**Coverage:** 164 Covered, 0 Partial, 0 Missing/Contradicts
**Evidence pointers:** file

## Status by category

| Prefix | Count | Status | Notes |
|--------|------:|--------|-------|
| DEFINE-01..02 | 2 | All Covered | `scripts/rig` (`load_config`, `check_rules`, `rule_problem`), tests in `tests/test_rig.py` |
| COMPOSE-01..09 | 9 | All Covered | `scripts/rig` (`cmd_use`, `take_rigs`, `selection`, `plan`, `default_rigs`, `confirm_none`, `stock_args`), tests in `tests/test_rig.py`. Rigs are flat: `base` loads in every launch, the named rigs add to it, and `full` is every plugin installed for the working directory. COMPOSE-06 turns off every plugin Claude Code knows of in the overlay; a Grok Build launch enables none and loads no pins |
| RULE-01..03 | 3 | All Covered | `scripts/rig` (`default_rigs`, `rule_match`, `path_matches`, `glob_pattern`, `repo_files`), tests in `tests/test_rig.py`. Rules match the resolved working directory and `$PWD`, and list a repo's files once per launch with `git ls-files --cached --others --exclude-standard`; the globs support `*`, `?`, and `**`, not bracket classes or GitLab's extglob braces |
| INSTALL-01..02 | 2 | All Covered | `scripts/rig` (`install`, `claude_args`, `confirmation`), tests in `tests/test_rig.py`. Both tools install through `claude plugin install`, since Grok Build loads the plugins Claude Code installed |
| LIST-01..03 | 3 | All Covered | `scripts/rig` (`cmd_list`, `graph_of`, `Graph`), tests in `tests/test_rig.py` |
| SETUP-01..06 | 8 | All Covered | `scripts/rig` (`RigEdits`, `setup`, `launch`), tests in `tests/test_rig.py`; SETUP-01 and SETUP-05 drive the editor through a pty. Includes SETUP-04a..b. SETUP-04a reads the settings file as text, since the blank lines don't survive a JSON parse. `claude plugin disable` rewrites the file without them (verified 2026-11-10, Claude Code project scope), so the groups last only in a file edited by hand |
| EDITOR-01..18 | 18 | All Covered | `scripts/rig` (`RigEdits`, `RigEdits.check_name` for EDITOR-18, `editor_app`, `use_theme`, `text_editor`, `edit_text`, `rule_problem`, `file_stamp`), tests in `tests/test_rig.py` drive it headless with Textual's pilot, keys and clicks. The rig list draws its bracket with box characters down the right of each row; both screens use revdiff's Dracula colors, copied into `DRACULA`. EDITOR-15's tests run a stand-in `GIT_EDITOR` under the headless pilot, where Textual can't suspend, so handing a real terminal to the editor (`App.suspend`) hasn't been tried. EDITOR-16's link is an OSC 8 hyperlink (Rich's `link` style, which Textual writes out); the tests check the style, and a cmd+click in a real terminal, where Textual holds the mouse, hasn't been tried. EDITOR-17 polls the file's mtime once a second |
| PIN-01..20 | 19 | All Covered | `scripts/rig` (`cmd_pin` and `cmd_unpin` for PIN-19 and PIN-20, `plan`, `PinOffer`, `claude_args`, `describe_pins`, `resolve_name`, `inferred_roots`, `select_app`'s `pin_row`, `pin_at`, `FolderBrowser`, and `LiveWarning`, `age_color`, `AGE_BANDS`, and `freshness` for PIN-06), `hooks/switch/model.ts` (`planOf`, `isSelected`, `hereNotes`), tests in `tests/test_rig.py` and `tests/switch*.test.ts`. PIN-07 and PIN-09 offer pins in the picker under `--select`, driven through a pty. PIN-07 skips a live checkout (`PinOffer.live`, `skipped`) at a terminal and with no one to ask; `LiveWarning` is the one warning, its Ignore driven with the pilot and through a pty, and `g` and `q` are bound on it, since a modal screen keeps the app's bindings from firing. PIN-15's pin shows loading in the picker (`Picker.render` reads `PinOffer.alone`), driven with the pilot. PIN-12's 📌 comes from `plugin_cell` and `pin_lines`, one each for a plugin's name and a pin's line, and the graph pads it as two cells (`cells`). PIN-08 in Claude Code uses `--plugin-dir`: the checkout loads as `<name>@inline` and the installed copy doesn't load, including when the overlay disables it (verified 2026-11-10). PIN-15 counts a copy as installed when it's installed for the working directory (`installed_for`), the set `plan` already takes; a copy installed only for another project doesn't count. PIN-02 infers a host's clone folder from a pin only where the checkout's git toplevel ends in its `origin`'s repo path; `clones:` wins over an inferred folder. PIN-03, PIN-14, and PIN-18 read either manifest through `manifest_name` (`MANIFESTS`, `.claude-plugin` first). PIN-17's tests stand in for `resolve_name`, and PIN-18 drives the browser (Textual's `DirectoryTree`, rooted at the home folder, hidden folders left out) with keys and a click. PIN-06's colors are hues, as truecolor, each band shading toward the next, checked through a pty with and without `NO_COLOR`. PIN-13's dialog is sized to its buttons as well as its checkout, and a dialog over the picker or editor hides the toasts of the screen beneath, since Textual draws them on both (Textual 8.2.8). PIN-11 is retired, moved to CLAUDE-03. |
| CLI-01..09 | 9 | All Covered | `scripts/rig` (`sync_commands`, `declared_command`, `entry_point`, `installed_root`, `record_text`, `file_owner`, and `command_notes`), tested in `tests/test_rig.py` (`Commands`, and `Picker` for the picker's pins) by running the shims through `/bin/sh`, one from a zsh opened before the pin. The shim sources `~/.rig/commands/<command>`, which rig rewrites, and costs no more than the plugins' own bash wrappers (median 16 ms against 20 ms, 2026-12-24). Run against the real beacon and tack checkouts and their released builds (beacon 3.1.1, tack 1.10.0, 2026-12-24). CLI-05 reads `RIG_UNPINNED`, which `claude_args` sets for every tool; it's tested under a stand-in claude, and hasn't been tried in a live Grok Build or Codex session's shell. CLI-08 and CLI-09 are `sync_completion` and `completion_text`; the replaced file waits in `~/.rig/completions/`. Pressing tab in a new zsh, in a throwaway home with a copy of beacon's checkout that declares `completions`, completed from the checkout while pinned and from the earlier file before and after (2026-12-28) |
| LAUNCH-01..20 | 17 | All Covered | `scripts/rig` (`shortcut` and `shortcut_footer` for LAUNCH-20, `launch`, `claude_args`, `headline`, `describe_pins`, `describe_sandbox`, and `paint` for LAUNCH-19, `confirmation`, `select_app`, `editor_app`, `run_claude`, `run_app`), tests in `tests/test_rig.py`; LAUNCH-18's toasts come from the `/rig` mod's `session.start` (`hooks/switch.ts`), reading `RIG_LAUNCHED` and `RIG_LIVE`, which `launch` sets on a launch that is no switch, tested in `tests/switch.test.ts`; in Grok Build and Codex, `hooks/launched.sh` runs `cmd_launched`, which answers only where `RIG_TOOL` isn't `claude`. Driven through a pty from a rig pin (2026-12-02): Grok Build 1.0.100 shows the message once the welcome card gives way, and Codex 0.172.0 shows it as `Hook · rig: launched …` above the first reply, once its hooks are trusted; LAUNCH-05 and LAUNCH-07..13 drive the picker with Textual's pilot, keys and clicks, and through a pty. LAUNCH-05: a launch with arguments and no `--select` skips the picker (`claude_args`) unless it skips a pin it would otherwise load for its live checkout (`PinOffer.skipped`), checked through a pty; a picker that opens with something to decide shows a Textual notification as its notice, the cursor on the first pin to choose. The picker draws the same `Graph` pieces `rig list --graph` prints. LAUNCH-13's click is driven through the handler, since Textual's pilot can't click the bar on a bordered screen's inner edge. LAUNCH-06's Ctrl-C handling is untested. A launch whose arguments carry `--settings` is refused, since a second `--settings` replaces the first (verified 2026-11-10). LAUNCH-15's tests close the picker's pty with SIGHUP ignored and with no controlling terminal; the editor shares `run_app` but isn't driven through a hangup. LAUNCH-19's colors are checked through a pty, with and without `NO_COLOR`; other pty tests read the text with its colors taken out. LAUNCH-04 and LAUNCH-16 are retired, moved to TOOL-03 and TOOL-04; LAUNCH-14 (the beacon badge) is retired |
| SWITCH-01..09 | 9 | All Covered | The `/rig` mod (`hooks/switch.ts`, `hooks/switch/model.ts`, `hooks/switch/view.tsx`) over `scripts/rig` (`cmd_switch`, `switch_state`, `launch`, `claude_args`, `take_switch`); tests in `tests/test_rig.py` have a stand-in claude run `rig switch`, with rigs and with `--picks`, and check the relaunch, and `tests/switch.test.ts` drives the mod under `claude plugin test`. The command is `/rig`, not `/rig:switch`: a mod can't register a name with `:` (Claude Code 2.1.329). The mod's exit through `$.command.run` was tried live; the pane hasn't been driven interactively, and its focus-follow scroll is untested. SWITCH-05's `h` `j` `k` `l` buttons are tested through `stepOf`; the `$.ui.focus` call that moves the ring isn't, since `claude plugin test` gives a test no stand-in for it. SWITCH-05's narrow layout follows the `Pane`'s `bodyColumns` (`acrossWidth`, `tiersOf`, `stagger`) and asks the dock for `columns`; the staggered rows are checked as text, not as drawn. SWITCH-06 is `carried_args`, which reads each option's value shape (`<value>`, `[value]`, `<values...>`) from `claude --help` (`claude_help`); checked against Claude Code 2.1.329's help, and a relaunch through a stand-in claude. SWITCH-07..09 are Grok Build: `commands/rig.md` so `/rig` exists, `hooks/grok-switch.sh` blocking the prompt only when `RIG_TOOL` is `grok`, and `launch_grok` ending the session by typing `/quit` for you; a bare `/rig` opens the picker while the session is up, confirming ends it, and cancelling leaves it. A session that has already exited still gets the picker afterwards, and cancelling that one resumes the rigs already in use. The stand-in grok runs `rig switch`, and `grok-prompt` is tested on the hook event. Tried on grok 1.0.100 (2026-12-04), this checkout pinned into a throwaway home: `/rig web` blocked the prompt, `/quit` resumed that session, and SessionStart showed `rig: switched to base + web`. `quiet_grok_block` drops that block's notice from the resumed conversation |
| TOOL-01..10 | 10 | All Covered | `scripts/rig` (`main` setting `AGENT` and `NAMED`, `offer_tools`, `tools_on_path`, `subcommand_tool`, `unknown_options` and `refuse_unknown`, `claude_help` read once per tool, `launch`, `claude_args`, `select_app`'s `Tabs`, `action_next_tool`, and its outline in `TOOL_COLORS`, read from `theme.yml` (`load_theme`), `exec_claude`, `install_claude_function`, `snippet_text`), tests in `tests/test_rig.py` (`Grok`, `Codex`, `ToolChoice`, `Picker`, `Shell`, `Launch`). TOOL-06 finds a tool with `shutil.which`; TOOL-07 is driven through a pty with stand-in claude and codex; TOOL-09's tabs are Textual's `Tabs` (`ToolTabs`), focused first when there's a tool to choose and unfocusable when there isn't, colored by a `tool-<slug>` class on the screen (`paint`), driven with the pilot by `t`, a click, the arrow and tab keys, and `j` and `k`. Claude Code's `--sandbox` and `--settings` are read once the tool is chosen, so a launch choosing among tools refuses a second `--settings` only after the picker. Help parsing takes options indented up to eight spaces, as `grok --help` lays them out, and a command's `[aliases: …]`, as `codex --help` lists `exec`'s `e` |
| CLAUDE-01..05 | 5 | All Covered | `scripts/rig` (`refuse_settings` for CLAUDE-05, `overlay`, `project_off`, `turn_off_user_plugins`, `auto_mode_server_off`, `SANDBOX_SETTINGS`), tests in `tests/test_rig.py`. CLAUDE-01 is a per-launch `--settings` overlay that names only the launch's plugins and pinned plugins' installed copies, since a `--settings` value outranks every settings file; it leaves out a rig plugin a project settings file sets to `false` (`project_off`), skipping `~/.claude/settings.json` when the walk up from the working directory reaches the home folder. `/plugin enable` loading mid-session under the overlay hasn't been tried. CLAUDE-02 edits `~/.claude/settings.json` as text to keep its blank-line groups. CLAUDE-03 works around anthropics/claude-code#95982; it sets the value per launch rather than in rig's own environment, so a switch's relaunch sees only what the user set. CLAUDE-04's overlay carries ai-sdlc's strict sandbox block plus `autoAllowBashIfSandboxed`, which Claude Code 2.1.325 turned off by default and 2.1.345 stopped honoring in auto mode; a launch on a machine without the sandbox hasn't been tried |
| GROK-01..09 | 9 | All Covered | `scripts/rig` (`run_grok`, `tool_slot`, `build_grok_home`, `grok_config`, `without_plugins_table`, `carry_back`, `carry_entries`, `grok_misses`, `rig_options`), tests in `tests/test_rig.py` (`Grok`) against a stand-in grok. Each launch's grok home is `~/.rig/grok/<n>`, the first slot no running launch holds by `flock` on `<n>.lock` (GROK-09), linking `~/.grok` (or `$GROK_HOME`) entry by entry; the `[plugins]` table is found as text (a header at the start of a line), and the result is checked with `tomllib`. Checked against grok 1.0.92 through `grok inspect` in a rig-built home (2026-11-24): plugins Claude Code installed load by name, pins load from their checkouts, and a plugin grok skips (ClaudeWatch) is named. An interactive session through rig was tried on grok 1.0.100 (2026-12-04): `/rig web` blocked, `/quit` resumed the same session, and SessionStart showed `rig: switched to base + web`. Grok's own writes into its home during one haven't been tried |
| CODEX-01..09 | 9 | All Covered | `scripts/rig` (`run_codex`, `tool_slot`, `build_codex_home`, `copy_checkout`, `codex_installs`, `codex_override`, `codex_missing`, `carry_entries`, `rig_options`, `drop_modules`), tests in `tests/test_rig.py` (`Codex`) against a stand-in Codex that records the actual launch override and rejects an unexpected marketplace lookup. Each launch's Codex home is `~/.rig/codex/<n>`, linking `~/.codex` (or `$CODEX_HOME`) entry by entry, with `CODEX_SQLITE_HOME` pointed at the user's. Checked against Codex 0.172.0 (2026-11-30): a linked version folder or `plugin.json` doesn't load, and a link anywhere in a plugin's folder drops its hooks, hence the copy; a copied pin under `rig-pins` loads its skills (`codex debug prompt-input`) and its hooks (the TUI's hook review, from `~/.rig/codex/1`); a dotted `-c plugins."x@m".enabled` is ignored and the inline table is read; the remote `openai-curated-remote` plugins take no override, as verified live. A real turn through `rig codex` in a pty landed in `~/.codex` (`threads`, `sessions/`, `history.jsonl`), with `config.toml` and `codex plugin list` unchanged afterwards. Driven through a pty (2026-12-01) with a throwaway pin holding only `.codex-plugin/plugin.json`: its skill answered in a session, its SessionStart, UserPromptSubmit, and PreToolUse hooks ran once trusted, with `CLAUDE_PLUGIN_ROOT` and `PLUGIN_ROOT` both the copy under `rig-pins`; an edit to the skill reached the next launch with no re-pin, and Codex asked to trust the hooks again, since its trust covers the whole plugin's contents. CODEX-04 checks an unreadable cache and incomplete entries. CODEX-09 adds a cached install between launches and verifies the next launch sees it with zero listing calls. A timed Codex 0.172.0 launch using the local base rig and pin selection reached the client in 0.93 seconds with the listing command blocked |
| SHELL-01..09 | 7 | All Covered | `scripts/rig` (`main`, `version_display`, `cmd_install_cli`, `install_wrapper`, `install_completions`, `cmd_freshness`), `scripts/install.sh`, `commands/install-rig.md`, `hooks/cli-freshness.sh`; tests run the install against a throwaway HOME. SHELL-03 no longer takes a `rig` prefix (`rig rig <command>`), and TAB-02 no longer offers one. SHELL-02 counts a `rig` running a checkout outside the plugin cache as current, as `just trial-on` leaves it. SHELL-08's PATH warning is untested. SHELL-09's tests run `scripts/install.sh` with stand-ins for `brew`, `curl`, and `uv`; the question the command has the session ask is not tried live. SHELL-04 and SHELL-06 are retired, moved to TOOL-05 and TOOL-02 |
| TAB-01..07 | 7 | All Covered | `scripts/rig` (`ZSH_COMPLETION`, `resumable_sessions`, `session_title`); tests check parity, zsh syntax, and the awk readers, and run `_rig` in zsh with stand-ins for `compadd` and `_default` for TAB-03 and TAB-06, and for `_describe` and `_rig_help_commands` for TAB-01, which finds the tools with `whence -p`. Live completion inside a real widget (`IPREFIX` after a comma) hasn't been tried. TAB-07 reads Claude Code's transcripts under `~/.claude/projects/` (an internal layout: the folder slug, and the `custom-title` and `ai-title` lines), only their first and last 256 KB, and offers the 50 newest |
| DOCTOR-01..07 | 7 | All Covered | `scripts/rig` (`cmd_doctor`, `shell_probe`, `check_command` for DOCTOR-06, and `check_completion` for DOCTOR-07), tests in `tests/test_rig.py` probe a new zsh in a throwaway HOME. On a live machine (2026-11-10) it caught a `~/.zcompdump` from before `_rig`, read by `compinit -C` |

### Codex switch prototype and hooks

| ID | Status | Evidence |
|----|--------|----------|
| CODEX-10 | Covered | `dev/codex-switch.py`, `scripts/rig` (`cmd_switch`, `run_codex`), and `test_codex_10_picker_cancel_unchanged_and_resume`. In a local Codex 0.172.0 terminal with workspace-write permissions and a throwaway home, Escape and unchanged picks kept the client open. Switching to a rig with a pinned plugin resumed the same thread ID, and its skill appeared in the resumed client's skill list. With the rig pin loaded, the Codex composer offered `switch (rig)` and inserted `$rig:switch`. The Codex plugin manifest points to `.codex-plugin/skills/`, outside Claude’s skills directory. With both the installed rig command and uv disabled, a scripted local model response ran the pinned skill’s bundled Python helper in the workspace-write sandbox. In a Codex 0.172.0 terminal filled with preceding output, the highlighted “Rig session · Launched base” row appeared at the bottom alongside the idle composer before any input. Also verified in an iTerm screenshot with the Codex splash at the top of the viewport. The bottom row remained while typing and after a resize from 18 to 15 rows, then cleared on Enter. On the first turn, the terminal showed “Hook · rig: launched base” and the local provider received the same notice in developer context. The terminal test also checks the footer names the destination rig after a switch. The picker opened and Escape returned to the composer. Confirming the current selection returned “Switch ignored. This session already uses base.” to the skill, and the scripted response displayed it in the conversation. A separate launch with `--resume <thread-id>` and a named rig loaded its pinned plugin, and the resumed shell reported the original thread ID. |
| CODEX-11 | Covered | `.codex-plugin/plugin.json` (`hooks`) and `.codex-plugin/hooks.json`, written by hand; `test_codex_11_the_installed_plugin_names_hooks_codex_can_read`. With a copy installed in Codex 0.172.0 from a local marketplace (2026-12-22), its hooks ran with `modules` still in `hooks/hooks.json`; released rig 1.2.0 fails there with `unknown field modules`. Tried with `--dangerously-bypass-hook-trust`; Codex otherwise asks to trust the hooks first, and again after an update |

### Event relay

| ID | Status | Evidence |
|----|--------|----------|
| RELAY-01..09 | Covered | `hooks/relay.sh` (the check for nothing to relay, in Claude Code and Grok Build), `hooks/relay.py`, `hooks/hooks.yml`, `.codex-plugin/hooks.json`; `tests/test_relay.py`. Run live in Claude Code 2.1.356, Grok Build 1.0.116, and Codex 0.172.0 (2026-12-22): events from a foreground command, a long output, a background command, a Claude Code subagent, and a command Codex polled or never polled again each landed once, with a record that held the call. Not relayed, as RELAY-07 and RELAY-08 say: an event in the cut part of a failed command's output in Claude Code, or in the middle of one past about 64 KB in Codex. Grok Build's own background option was tried only in headless runs. In Codex 0.172.0 (2026-12-28), a resumed session relayed only its new event, and a subagent's events landed once each under its own record, among them one from a background command that only its `SubagentStop` hook picked up |

## Audit history

### 2026-12-28 — Footers tie each key to its action

STATUS.md updated: +1 ID (LAUNCH-20, Covered): the picker's and the rig editor's footers and dialog buttons underline an action's key in its name (`tool`, `save`), or put it in front where no word starts with it (`f2 rename`). LAUNCH-13's launch item reads `go`. LAUNCH-07 and SWITCH-05 cancel on `c` instead of `q`. EDITOR-06 takes `space` on the rig, and EDITOR-07 and EDITOR-14 take `d`. PIN-07 and PIN-13 give each dialog button a key. Claude Code draws the `/rig` pane's keys beside its buttons. Coverage 163 → 164 of 164.

### 2026-12-28 — The install offers uv

STATUS.md updated: +1 ID (SHELL-09, Covered): `/rig:install-rig` offers to install uv when it's missing, then goes on with rig's install. SHELL-08's refusal now covers `rig install-cli` run on its own. Coverage 162 → 163 of 163.

### 2026-12-28 — A pin switches the command's tab completion

STATUS.md updated: +3 IDs (CLI-08, CLI-09, DOCTOR-07, Covered): while a plugin is pinned, new shells complete its command from the checkout, where its `cli:` block declares `completions`, and unpinning puts the earlier completion back. Coverage 149 → 152 of 152.

### 2026-12-24 — A pin switches the plugin's command

STATUS.md updated: +8 IDs (CLI-01..07, DOCTOR-06, Covered): a pinned plugin's command on PATH runs the checkout's copy through a shim rig owns, and the installed copy's once unpinned. Coverage 141 → 149 of 149.

### 2026-12-22 — The event relay

STATUS.md updated: RELAY-01..05 Missing → Covered, +5 IDs (RELAY-06..09, CODEX-11, Covered). RELAY-01 covers shell commands only, RELAY-02 says which record a subagent's call names, RELAY-03 takes the tool from the hook's input alone, and RELAY-04 allows for saved outputs and Codex's record. SHELL-02 reworded to leave Codex out, where it called an installed or pinned copy outdated. Coverage 141 of 146 → 151 of 151.

### 2026-12-22 — The event relay's requirements

STATUS.md updated: +5 IDs (RELAY-01..05, Missing), moved here from Bridge's spec, where they were RIG-01..05. Bridge reads the relay file to show events live from Claude Code, Codex, and Grok Build. Coverage 141 of 146.

### 2026-12-19 — `e` and `j` from the tool tabs

STATUS.md updated: LAUNCH-10 and TOOL-09 amended, still Covered: `e` opens the rig editor from the tool tabs as well as the graph, keeping the tool chosen, and `j` moves from the tabs to the graph; plugin version 1.0.3 → 1.2.0; coverage unchanged at 141 of 141.

### 2026-12-09 — A quieter launch summary

STATUS.md updated: +1 ID (LAUNCH-19, Covered); LAUNCH-02 reworded, still Covered: the summary leaves out the pins when there are none and the sandbox when it's off. LAUNCH-19 colors the summary at a terminal. Coverage 140 → 141 of 141.

### 2026-12-04 — Grok Build `/rig` ends the session itself

STATUS.md updated: SWITCH-07 and SWITCH-09 reworded, still Covered. `/rig` opens the picker over a session that is still up and ends Grok on confirm; `/rig <rig>` ends the session without a quit the user types. A session already gone keeps the picker-after-exit path. SWITCH-08: the resumed conversation drops the hook block that kept `/rig` from the model (`quiet_grok_block`).

### 2026-12-04 — Grok Build `/rig` tried live

STATUS.md updated: SWITCH and GROK notes record a grok 1.0.100 session. `/rig web` blocked the prompt, `/quit` resumed that session, and SessionStart showed `rig: switched to base + web`. Coverage unchanged, 140 of 140. Grok's own writes into its home during a session remain untried.

### 2026-12-03 — Grok Build `/rig`

STATUS.md updated: +3 IDs (SWITCH-07..09, Covered). `/rig` in a Grok Build session rig launched records a switch and blocks the prompt; after quit, the parent resumes the conversation, and a bare `/rig` opens the picker with cancel resuming the rigs already in use. SWITCH-01..06 stay Claude Code's.

### 2026-12-02 — Coverage refresh (spec-status)

STATUS.md updated: +1 ID (LAUNCH-18, Covered): a launch says what it loaded, in a toast in Claude Code as a switch's relaunch does, and through rig's `SessionStart` hook in Grok Build and Codex. CODEX-02 reworded: a pin's copy leaves out Claude Code's mods, which kept Codex from running any of its hooks.

### 2026-12-01 — Coverage refresh (spec-status, after a live Codex probe)

STATUS.md updated: +1 ID (CODEX-09, Covered); coverage 134 → 135 of 135. CODEX row records a pin's skill and hooks running under Codex. PIN-15's picker row fixed to show the pin loading (code changed), still Covered.

### 2026-12-01 — Coverage refresh (spec-status, after spec-sync --to-spec)

STATUS.md updated: +7 IDs captured from drift (COMPOSE-09, EDITOR-18, PIN-19, PIN-20, CLAUDE-05, SHELL-07, SHELL-08, Covered); DEFINE-02, SETUP-04, LAUNCH-03, TOOL-09, GROK-01, GROK-04, CODEX-01, CODEX-04, CODEX-06, SHELL-02, DOCTOR-01 amended to match the code, still Covered; SETUP-04's draft now waits for a save (code changed); coverage 127 → 134 of 134. SHELL-03 and TAB-02 reworded to drop the `rig` prefix, still Covered.

### 2026-12-01 — Coverage refresh (spec-status)

STATUS.md updated: +5 IDs (TOOL-06..10, Covered); TOOL-01..04, LAUNCH-05, LAUNCH-07, SHELL-05, TAB-01 reworded so `rig` assumes no tool, still Covered; coverage 122 → 127 of 127.

### 2026-11-30 — Coverage refresh (spec-status)

STATUS.md updated: +8 IDs (CODEX-01..08, Covered); TOOL-01, -02, -05, LAUNCH-02, PIN-03, -14, -18 reworded for Codex, still Covered; coverage header corrected 114 → 122 of 122; plugin version 1.0.1 → 1.0.3.

### 2026-11-29 — Coverage refresh (spec-status)

STATUS.md updated: 3 Contradicts → Covered (CLAUDE-03 fixed in code; PIN-08 and PIN-12 reworded for PIN-07's exception); the 5 needs-decision items resolved. PIN-07 leaves the switch pane's marks to the relaunch, SWITCH-02's relaunch warns about a live checkout it loads, and SWITCH-01 says naming the session's rigs keeps it.

### 2026-11-29 — Coverage refresh (spec-status)

STATUS.md updated: 115 → 114 IDs (LAUNCH-14, retired 2026-11-28, was still counted), 3 Covered → Contradicts (CLAUDE-03, PIN-08, PIN-12), plugin version unreleased → 1.0.1; 5 needs-decision flagged. SWITCH-05 reworded: its toast names only the pins PIN-07 skips that would otherwise load, among pins the session starts in or above.

### 2026-11-28 — Coverage refresh (spec-status)

STATUS.md updated: coverage unchanged (115 of 115); PIN-07 and LAUNCH-05 reworded (a launch in or above a pinned checkout skips the pin by default, with one warning in the picker whose `Ignore (use inline version anyway)` loads it).

### 2026-11-24 — Coverage refresh (spec-status)

STATUS.md updated: coverage unchanged (115 of 115); LAUNCH-05 reworded (a launch that would load a pin whose checkout holds or sits under the working directory opens the picker first).

### 2026-11-24 — Coverage refresh (spec-status)

STATUS.md updated: +1 ID (GROK-09, a reused grok home path so grok's remembered grants for a pin's scripts keep applying; Covered). Coverage 115 of 115.

### 2026-11-24: Tools, and the RIG category decomposed

STATUS.md updated: Grok Build support adds TOOL-01..05, CLAUDE-01..04, and
GROK-01..08. RIG-01..20 retired as a category, moved to DEFINE, COMPOSE, RULE,
INSTALL, LIST, and CLAUDE by what each is about; SANDBOX-01 moved to CLAUDE-04;
PIN-11, LAUNCH-04, LAUNCH-16, SHELL-04, and SHELL-06 struck in place, moved to
CLAUDE-03 and TOOL-03, -04, -05, -02. All Covered; coverage 114 of 114.

### 2026-11-24: Rules on show in the rig editor

STATUS.md updated: +2 IDs (EDITOR-16 the rig editor shows the selected rig's
rules read-only under its plugins, over a link to `rigs.yml`; EDITOR-17 a
change to `rigs.yml` made outside the editor is taken up, or named when the
editor has unsaved changes; both Covered). Coverage 105 of 105.

### 2026-11-24 — Coverage refresh (spec-status)

STATUS.md updated: coverage unchanged (103 of 103); LAUNCH-05 reworded (a
launch with arguments skips the picker), LAUNCH-07 and SWITCH-05 move on hjkl
and launch or switch on `g`, LAUNCH-13's footer item and SWITCH-05's button read `Go`, LAUNCH-07's title is `rig select` over the command line, EDITOR-03 adds `j`/`k`, RIG-08, PIN-07, and PIN-09
reworded for the picker opening only on `rig` alone or `--select`; all Covered.

### 2026-11-23: Pin any plugin

STATUS.md updated: +3 IDs (PIN-16 an unresolved `rig pin <name>` names the
path form, PIN-17 `p` in the picker pins a row, PIN-18 the picker's folder
browser; all Covered); PIN-02 and TAB-04 widened to clone folders inferred from
existing pins, still Covered (#2). Coverage 103 of 103.

### 2026-11-23: A plugin under development stays loaded

STATUS.md updated: +2 IDs (PIN-15 a pin with no installed copy loads without
asking, SWITCH-06 a switch's relaunch keeps the options passed through; both
Covered); PIN-09, PIN-10, and LAUNCH-05 narrowed to pins with an installed
copy, still Covered (#3). SWITCH-02 reworded: the relaunch adds no turn,
and the `/rig` mod toasts what the session switched to (`RIG_SWITCHED`); the
toast at a live session start hasn't been seen yet. Coverage 100 of 100.

### 2026-11-21: A project's plugin opt-out holds

RIG-04 reworded: a rig plugin a project settings file sets to `false` stays
out of the overlay, named on the launch summary, unless picked on its own; a
user-level `false` doesn't count (#1). Still Covered. Coverage 98 of 98.

### 2026-11-21: Rules from the rig editor, escape closes messages

STATUS.md updated: +2 IDs (EDITOR-15 `r` edits a rig's rules in git's
editor, LAUNCH-17 escape takes a message away in the picker and the editor;
both Covered); EDITOR-08 reworded for rules the editor can now change, still
Covered. Coverage 97 of 97. Then +1 ID (TAB-07, `--resume` offers the
folder's sessions, Covered). Coverage 98 of 98.

### 2026-11-20: A narrow switch pane

SWITCH-05 reworded: the pane names plugins without their marketplace,
staggers the rig names over rows when the pane is too narrow for one, asks the
dock for only the width two such rows take, and ends the pin toast in ✕. `l`
with nothing changed now closes the pane and keeps the session: it used to exit
Claude Code with no switch recorded, so rig ended instead of relaunching.
The pane colors what a switch brings in green and what it takes out red
(`changesOf`), and lists those plugins under the summary. Still Covered.
Coverage 95 of 95.

### 2026-11-20: Bare rig picks, pins lists

STATUS.md updated: +1 ID (PIN-14 bare `pin`/`unpin` act on the checkout the
working directory is in, Covered); PIN-06 moves the listing to `rig pins`,
SHELL-05 makes bare `rig` open the `--select` picker at a terminal, and PIN-12
follows. PIN-07 marks a loading pin ❗ when the launch starts in or above its
checkout, with a warning and Skip for this launch in its pin dialog.
`claude plugin test` runs only with `hooks/hooks.json` generated by shipyard's
unreleased `hook-modules` branch, since shipyard v2 drops the mod's
`modules`. +1 ID: LAUNCH-16 refuses an option neither rig nor Claude Code
takes, and LAUNCH-03 now refuses a lone word that is neither's command.
Coverage 95 of 95.

### 2026-11-19 — Coverage refresh (spec-status)

STATUS.md updated: coverage unchanged (93 of 93); LAUNCH-05, RIG-08, PIN-07,
PIN-09, PIN-12, LAUNCH-15, and SWITCH-01..05 reworded for the picker replacing
the launch confirmation and the `/rig` mod replacing the switch skill.

### 2026-11-18: Default rigs by rule

STATUS.md updated: +3 IDs (RIG-18 rules make a rig a default where they match,
RIG-19 `path` as git's `gitdir/i:`, RIG-20 `exists` as GitLab CI's
`rules:exists`; all Covered); RIG-07, RIG-11, RIG-13, LAUNCH-02, and EDITOR-08
reworded for rules, still Covered, and the default rigs concept now takes in the
rigs whose rules match. Coverage 93 of 93.

### 2026-11-15: Hangup ends the full-screen apps

STATUS.md updated: +1 ID (LAUNCH-15, Covered). A picker whose terminal closed
with SIGHUP ignored kept running and spun a core. Coverage 90 of 90.

### 2026-11-12: Coverage refresh (spec-status)

STATUS.md updated: +12 IDs (PIN-12 📌 for pins; LAUNCH-07..13 the `--select`
picker, `full` going alone in it, `e` to the editor, single plugins picked or
taken out, `all N plugins`, and the 🚀; PIN-13 a pin's details and Unpin on a click;
RIG-15..17 the `none` preset; all Covered); RIG-11, RIG-14, TAB-03, and
TAB-06 reworded, still Covered. Coverage 88 of 88.

### 2026-11-11: Moving plugins between base and a rig (spec-status)

STATUS.md updated: +1 ID (EDITOR-13, Covered); EDITOR-01, EDITOR-04,
EDITOR-06, SHELL-05, and SETUP-04..04b reworded. Coverage 73 of 73. Then +1
ID (EDITOR-14, dismissing a draft, Covered); EDITOR-04, EDITOR-10, and
EDITOR-13 reworded. Coverage 74 of 74. Then +2 IDs (RIG-13 `rig list --json`,
RIG-14 `rig list --graph`, both Covered). Coverage 76 of 76.

### 2026-11-11: Rigs add to a base rig (spec-status)

STATUS.md updated: coverage unchanged at 72 of 72. RIG-02, RIG-03, RIG-05..07,
RIG-10..11, SETUP-03..04, EDITOR-01..02, EDITOR-04..07, EDITOR-10..12,
LAUNCH-02, LAUNCH-05, PIN-08..10, SWITCH-01..05, and TAB-03 reworded for rigs
that add to the base rig in place of extending one another, and for `full`.

### 2026-11-11: Launch leaves other plugins to the settings files (spec-status)

STATUS.md updated: +1 ID (RIG-12, Covered); RIG-04 reworded, still Covered.
Coverage 72 of 72.

### 2026-11-11: Switching rigs mid-session (spec-status)

STATUS.md updated: +6 IDs (SWITCH-01..05, LAUNCH-06), all Covered. Coverage
71 of 71.

### 2026-11-11: Coverage refresh (spec-status)

STATUS.md updated: +1 ID (LAUNCH-05, Covered); RIG-08, PIN-07, and PIN-09
reworded for the launch confirmation, still Covered. Coverage 65 of 65.

### 2026-11-10: Coverage refresh (spec-status)

STATUS.md updated: +8 IDs (SHELL-05..06, DOCTOR-01..05, PIN-11), all
Covered; SHELL-04 and RIG-06 reworded. Coverage 64 of 64.

### 2026-11-10: Rig editor (spec-status)

STATUS.md updated: +12 EDITOR IDs, RIG-10..11 added, SANDBOX-02 removed,
SETUP-02..05 reworded for the rig editor, all Covered. Coverage 56 of 56. A rig
extends one rig, every rig but the base rig extends one, and a rig's definition
no longer carries the sandbox.

### 2026-11-10: Retired RIG requirements removed, RIG renumbered

The retired RIG-06 and RIG-08 are gone from SPEC.md, and the RIG IDs after them
moved down: RIG-07 → RIG-06, RIG-09 → RIG-07, RIG-10 → RIG-08, RIG-11 →
RIG-09. Entries below this one use the old numbers. Coverage unchanged at 43 of
43.

### 2026-11-10: Coverage refresh (spec-status)

STATUS.md updated: 33 → 43 live IDs (RIG-06, RIG-08 retired; LAUNCH-03..04,
SHELL-01..04, TAB-01..06 added), 0 → 43 Covered with the first build of
`scripts/rig`.

### 2026-11-10: Suggested rigs at setup

SETUP-04a..b added, both Missing: setup suggests one rig per blank-line group
in the settings file's `enabledPlugins` block, or one per marketplace when the
block has no groups. Coverage 0 of 33.

### 2026-11-10: First-run setup

New SETUP category, SETUP-01..06 all Missing: an interactive launch with no
rig definitions asks which enabled plugins form the base rig, makes it the
default, then offers named rigs extending it until the rest of the enabled
plugins are covered. `rig setup` reruns it; a headless launch with no
definitions is refused. Coverage 0 of 31.

### 2026-11-10: Pins load with the rig that uses them

A pin stands in for its plugin's installed copy. PIN-01 now records a pin for
the plugin a checkout holds, rather than loading it into every launch, and
PIN-08..10 added, all Missing: a rig that includes a pinned plugin loads the
checkout, and a pin outside the rig is asked about, or left out when no one
can be asked. Coverage 0 of 25.

### 2026-11-10: Plugins a rig names but aren't installed

RIG-10 and RIG-11 added, both Missing: a rig naming an uninstalled plugin
offers the install and waits for confirmation, and refuses when no one can
confirm. Coverage 0 of 22.

### 2026-11-10: First requirements

RIG, PIN, SANDBOX, and LAUNCH requirements added via `/sextant:spec-req new`,
all Missing ahead of the initial build. The PIN requirements describe the
behavior of ai-sdlc's `claude-pins.py`, which the build ports.

### 2026-11-10: Spec bootstrapped

SPEC.md scaffolded with six empty categories via `/sextant:spec-req init`.
