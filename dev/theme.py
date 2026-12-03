"""Write theme.yml's colors into the /rig pane and the docs' palette: `just theme`.

theme.yml is the source of record; scripts/rig reads it directly. The pane is a Claude Code mod, which
can't read YAML, so it gets hooks/switch/theme.ts, and the docs get docs/colors.md. With --check, write
nothing and exit 1 when either file is out of date.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
SOURCE = REPO / "theme.yml"
TS = REPO / "hooks" / "switch" / "theme.ts"
DOCS = REPO / "docs" / "colors.md"
TOOL_NAMES = {"claude": "Claude Code", "grok": "Grok Build", "codex": "Codex"}


def load() -> dict:
    return yaml.safe_load(SOURCE.read_text())


def ts(theme: dict) -> str:
    def block(name: str) -> str:
        rows = "".join(f"    {key}: {json.dumps(color['hex'])},\n" for key, color in theme[name].items())
        return f"  {name}: {{\n{rows}  }},\n"
    return ("// Generated from theme.yml by `just theme`: edit theme.yml, then regenerate.\n"
            f"export const THEME = {{\n{block('colors')}{block('tools')}}} as const\n")


def swatch(hex_color: str) -> str:
    return (f'<span style="display:inline-block;width:2.5em;height:1.2em;vertical-align:middle;'
            f'border:1px solid #888;background:{hex_color}"></span>')


def docs(theme: dict) -> str:
    def table(name: str, label) -> str:
        rows = "".join(f"| {swatch(c['hex'])} | {label(key)} | `{c['hex']}` | {c['use']} |\n"
                       for key, c in theme[name].items())
        return "| | Name | Hex | Used for |\n| --- | --- | --- | --- |\n" + rows
    return (
        "<!-- Generated from theme.yml by `just theme`: edit theme.yml, then regenerate. -->\n"
        "# Colors\n\n"
        "rig draws the picker, the rig editor, and the `/rig` pane in Claude Code from one palette, kept in "
        "[`theme.yml`](https://github.com/chris-peterson/rig/blob/main/theme.yml), so the three look alike and "
        "the screenshots on this site match what your terminal shows.\n\n"
        "## Palette\n\n"
        "revdiff's Dracula theme, so rig reads like the review tool beside it.\n\n"
        f"{table('colors', lambda key: f'`{key}`')}\n"
        "## Tools\n\n"
        "The picker's outline takes the color of the tool whose tab is chosen, so the tool a launch starts "
        "shows at the edge of the screen as well as in the tab row.\n\n"
        f"{table('tools', lambda key: TOOL_NAMES[key])}"
    )


def main(args: list[str]) -> int:
    theme = load()
    wanted = {TS: ts(theme), DOCS: docs(theme)}
    stale = [path for path, text in wanted.items() if not path.exists() or path.read_text() != text]
    if "--check" in args:
        for path in stale:
            print(f"{path.relative_to(REPO)} is out of date with theme.yml; run `just theme`", file=sys.stderr)
        return 1 if stale else 0
    for path in stale:
        path.write_text(wanted[path])
        print(f"wrote {path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
