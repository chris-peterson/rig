"""Walk through rig against a throwaway HOME and a stand-in claude and codex that print what they were given.

Nothing here reads or writes your real ~/.rig, ~/.claude, or ~/.codex, and no session starts.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RIG = REPO / "scripts" / "rig"

STAND_IN = textwrap.dedent('''\
    #!{python}
    import json, sys
    args = sys.argv[1:]
    if args == ["--help"]:
        print("Commands:\\n  mcp                     Configure MCP servers\\n  plugin|plugins          Manage plugins")
        sys.exit(0)
    shown = []
    while args:
        arg = args.pop(0)
        if arg == "--settings":
            settings = json.loads(args.pop(0))
            on = sorted(k for k, v in settings["enabledPlugins"].items() if v)
            off = sorted(k for k, v in settings["enabledPlugins"].items() if not v)
            shown.append("--settings  enabled: " + ", ".join(on) + ("; off: " + ", ".join(off) if off else "")
                         + ("; sandbox on" if "sandbox" in settings else ""))
        elif arg == "--plugin-dir":
            shown.append(f"--plugin-dir {{args.pop(0)}}")
        else:
            shown.append(arg)
    print("  claude got:", *shown, sep="\\n    ")
    ''')

CODEX_STAND_IN = textwrap.dedent('''\
    #!{python}
    import json, os, sys, tomllib
    from pathlib import Path
    args = sys.argv[1:]
    if args == ["--help"]:
        print("Commands:\\n  exec              Run Codex non-interactively\\n  plugin            Manage Codex plugins")
        print("Options:\\n  -c, --config <key=value>\\n  -m, --model <MODEL>")
        sys.exit(0)
    installed = [{{"pluginId": p, "name": p.split("@")[0], "installed": True, "enabled": True}}
                 for p in ("anchor@acme", "beacon@acme", "frontend-design@acme", "imagegen@openai")]
    states = {{}}
    for flag, value in zip(args, args[1:]):
        if flag == "-c" and value.startswith("plugins="):
            states = {{k: v["enabled"] for k, v in tomllib.loads("p=" + value[8:])["p"].items()}}
    if args[:3] == ["plugin", "list", "--json"]:
        print(json.dumps({{"installed": [{{**p, "enabled": states.get(p["pluginId"], True)}} for p in installed],
                          "available": [{{"pluginId": "tack@acme", "name": "tack"}}]}}))
        sys.exit(0)
    home = Path(os.environ["CODEX_HOME"])
    pins = home / "plugins" / "cache" / "rig-pins"
    shown = ["CODEX_HOME " + str(home).replace(os.environ["HOME"], "~"),
             "enabled: " + ", ".join(k for k, v in states.items() if v),
             "off: " + ", ".join(k for k, v in states.items() if not v)]
    shown += [f"pin copied to plugins/cache/rig-pins/{{p.relative_to(pins)}}" for p in sorted(pins.glob("*/*"))]
    rest = args[2:]
    print("  codex got:", *shown, *(["args: " + " ".join(rest)] if rest else []), sep="\\n    ")
    ''')

RIGS = """\
rigs:
  base:
    plugins: [anchor@acme, beacon@acme]
  web:
    plugins: [frontend-design@acme]
  ops:
    plugins: [tack@acme]
"""


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        home, bin_dir = Path(tmp) / "home", Path(tmp) / "bin"
        bin_dir.mkdir()
        claude = bin_dir / "claude"
        claude.write_text(STAND_IN.format(python=sys.executable))
        claude.chmod(0o755)
        codex = bin_dir / "codex"
        codex.write_text(CODEX_STAND_IN.format(python=sys.executable))
        codex.chmod(0o755)
        plugins = home / ".claude" / "plugins"
        plugins.mkdir(parents=True)
        ids = ["anchor@acme", "beacon@acme", "frontend-design@acme", "tack@acme"]
        (plugins / "installed_plugins.json").write_text(json.dumps(
            {"version": 2, "plugins": {i: [{"scope": "user"}] for i in ids}}))
        (home / ".rig").mkdir()
        (home / ".rig" / "rigs.yml").write_text(RIGS)
        checkout = home / "src" / "anchor"
        (checkout / ".claude-plugin").mkdir(parents=True)
        (checkout / ".claude-plugin" / "plugin.json").write_text('{"name": "anchor"}')
        env = {**os.environ, "HOME": str(home), "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}"}

        def step(title: str, *args: str, cwd: Path = home) -> None:
            where = "" if cwd == home else f"(in ~/{cwd.relative_to(home)}) "
            print(f"\n{where}$ rig {' '.join(args)}    # {title}", flush=True)
            subprocess.run([sys.executable, str(RIG), *args], env=env, cwd=cwd, stdin=subprocess.DEVNULL,
                           stderr=subprocess.STDOUT)

        print("A throwaway HOME with four installed plugins and three rigs. The stand-in claude prints its arguments.")
        step("the rigs", "list")
        step("plain launch: the base rig only", "-p", "hi")
        step("a named rig adds its plugins to the base rig's", "use", "web", "-p", "hi")
        step("several rigs at once", "use", "web,ops", "-p", "hi")
        step("full: every installed plugin", "use", "full", "-p", "hi")
        step("pin a local checkout of anchor", "pin", "src/anchor")
        step("the rig includes anchor, so the checkout stands in for the installed copy", "-p", "hi")
        step("--sandbox turns the sandbox on for one launch", "use", "web", "--sandbox", "-p", "hi")
        step("Claude Code's own subcommands go through untouched", "plugin", "list")
        work = home / "work"
        work.mkdir()
        step("Codex gets the same rigs and pins, matched to its installs by name", "codex", "use", "web,ops", "hi",
             cwd=work)


if __name__ == "__main__":
    main()
