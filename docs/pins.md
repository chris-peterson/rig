# Pins

Developing a plugin usually means a loop of edit, publish, update, restart, or
a `--plugin-dir` you have to remember on every launch. A **pin** removes the
loop: it points rig at your local checkout of a plugin, and that checkout
stands in for the installed copy in every launch whose rigs include the plugin.
Your edits take effect in the next session you start, with no marketplace
release.

```bash
rig pin ~/src/acme/widget      # pin a checkout by path
rig pin widget                 # or by name, found among your local clones
rig pin                        # or the checkout you're in
rig pins                       # list the pins and how long each has been pinned
rig unpin widget               # back to the installed copy
rig unpin                      # unpin the checkout you're in
```

`claude plugin pin` and `claude plugin unpin` work the same way. The launch
summary lists the pins that load, with how long each has been pinned, so a pin
you forgot about doesn't go unnoticed:

```text
rig: base + web, 9 plugins
📌 widget  ~/src/acme/widget  (3 days ago)
```

`rig pins` lists every pin the same way, its ages colored green under a day,
yellow under a week, and red after, so the one you pinned weeks ago and forgot
stands out.

## When a pin loads

A pin follows its plugin: it loads when the launch's rigs include the plugin,
and stays out when they don't. The picker shows a pin the rigs leave out, not
loading, so you can bring it in for one launch. A pin whose checkout you start
in, or above, is skipped for that launch
([below](#working-inside-a-pinned-checkout)).

A pin with no installed copy is different. It stands in for nothing, so pinning
it can only mean loading it: that's a plugin you're writing that no
marketplace lists yet. It loads in every launch, offered selected in the picker
in case you want to leave it out, and the launch summary marks it
`no installed copy`.

## Pinning from the picker

In the picker, `p` pins the plugin on the cursor's row. rig finds the checkout
the way `rig pin <name>` does, without asking for a path; when it finds none,
it opens a folder browser over your home folder. Move to the plugin's folder
and press `p` or *Pin this folder*. A folder holding no plugin manifest, or
another plugin's, is refused with the reason. A plugin in a subfolder of its
repo is pinned at that subfolder.

Toggling a pinned plugin's row opens its pin: its checkout, its age, and
whether it loads. `enter` or `u` unpins it for this launch and the ones after;
`l` takes the plugin out of this launch or puts it in, and `c` loads the
checkout or uses the installed copy.

## A plugin's command

Some plugins also put a command on your PATH, as beacon does with `beacon`. A
pin switches it too: while the plugin is pinned, the command runs the
checkout's copy, and once you unpin it, the installed copy's. Shells you
already have open pick up the change on the command's next run.

rig learns the command from the `cli:` block in the plugin's `plugin.yml`:

```yaml
cli:
  invoke: python3 scripts/widget   # what runs it; paths start at the plugin's root
  name: widget                     # optional; the plugin's name otherwise
  completions: python3 scripts/widget completions --print   # optional; prints its zsh completion
```

A plugin without that block pins as it always has. If your command is compiled,
point `invoke` at the built file: rig runs whatever you last built.

With `completions`, tab completion switches too. rig runs that command line in
your checkout when you pin it and again at each launch, and writes what it
prints to `~/.zsh/completions/_<command>`; shells you open afterwards use it.
`rig unpin` puts back the file that was there before. The command line has to
print the script, starting with its `#compdef` line, and not install it.

The switch is a small file rig writes at `~/.local/bin/<command>`. If the
plugin's own installer already put its wrapper there, rig replaces it, and does
so again at the next launch if the installer writes it back while the plugin is
pinned. Any other file of that name stays as it is, and rig tells you to remove
it if you want the command to switch. `rig pins` names each pin's command, and
`rig doctor` checks that each one runs and that its completion is in place.

The pin's choice holds in every shell on your machine, not only in sessions rig
launches, so pinning a checkout means trusting its command wherever you type it.
The exception is a session that skipped the pin
([below](#working-inside-a-pinned-checkout)): there, the command is the
installed copy's, as its hooks and skills are.

rig's own command doesn't switch, so you can always unpin a checkout that's
broken.

## Pinning by name

`rig pin <name>` looks the plugin up in your known marketplaces and expects its
source repo cloned at `<folder>/<owner>/<repo>`, under a folder you name per
host in `~/.rig/rigs.yml`:

```yaml
clones:
  github.com: ~/src/github
```

Without a `clones:` entry, rig learns the folder from your pins: one pin at
`~/src/github/acme/widget`, whose `origin` is `github.com/acme/widget`, puts
github.com's clones in `~/src/github`, so every plugin cloned beside it pins by
name. When a name doesn't resolve, rig says why and you pin it by path. Tab
after `rig pin` offers the names that resolve either way.

## Working inside a pinned checkout

Starting a session inside a pinned checkout, or in a folder above one, would
have the session edit the files it's running on, which can give unpredictable
results. So that launch skips the pin, for that session only: the installed
copy loads where there is one, and the pin stays in place for the next launch.

When the pin would otherwise load, the launch stops at the picker first, even a
plain `claude`, with one warning naming the pin. **ok** (`o`),
enter, escape, or `g` keeps it skipped; **ignore (use inline version anyway)**
(`i`) loads the checkout; `c` cancels the launch.
A checkout loading this way is marked ❗ in place of 📌. A launch with no one at
the terminal to ask, such as `claude -p`, skips it.

When a loaded pin's checkout holds the folder you start in, or sits inside it,
rig sets `CLAUDE_CODE_AUTO_MODE_SERVER=0` for that session, since auto mode
refuses edits there otherwise
([anthropics/claude-code#95982](https://github.com/anthropics/claude-code/issues/95982)).
A value you set yourself wins. This leans on auto mode's billed classifier
fallback, which Claude Code 2.1.327 announced an upcoming release removes; once
it's gone, edits in a pinned checkout are asked about or denied until #95982 is
fixed.
