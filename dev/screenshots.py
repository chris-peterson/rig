"""Render rig's full-screen views for the docs, against a throwaway HOME and sample rigs.

Each view is an SVG still. The ones with something to operate are also a GIF of the real app doing one
thing: it opens with the cursor already in place, and each key flashes over the middle of the screen as
it's pressed. The page around it says what it shows. The docs show the still in place of the GIF to a
reader who asks for reduced motion.

The views draw in rig's own Dracula theme, so they match what a terminal shows. Re-run after a change
to the picker or the editor: `just screenshots`. Nothing reads or writes your real ~/.rig. The GIFs are
rasterized in the Google Chrome you have installed.
"""

from __future__ import annotations

import asyncio
import html
import importlib.machinery
import importlib.util
import io
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from playwright.async_api import async_playwright

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "docs" / "resources"
SIZE = (100, 24)
GIF_WIDTH = 1100

RIGS = {
    "base": {"plugins": ["anchor@acme", "beacon@acme", "guardrails@acme"]},
    "web": {"plugins": ["frontend-design@acme", "playwright@acme", "widget@acme"]},
    "infra": {"plugins": ["terraform@acme", "k8s@acme"], "rules": [{"path": "*infra*/"}, {"exists": ["**/*.tf"]}]},
    "spec": {"plugins": ["sextant@acme"], "rules": [{"exists": "SPEC.md"}]},
    "data": {"plugins": ["notebooks@acme", "warehouse@acme"]},
}
DEFAULT = ["web"]
INSTALLED = sorted({p for rig in RIGS.values() for p in rig["plugins"]})


def load_rig():
    loader = importlib.machinery.SourceFileLoader("rig", str(REPO / "scripts" / "rig"))
    spec = importlib.util.spec_from_loader("rig", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@dataclass
class Demo:
    """One GIF, showing one thing: `ready` puts the cursor in place unseen, and `keys` are the ones shown. Pick
    what changes to sit clear of the middle, where the keys flash."""

    ready: list[str]
    keys: list[str]


CHOOSE_TOOL = Demo([], ["t", "t", "t"])
TOGGLE_RIG = Demo([], ["space", "space"])
EDIT_RIG = Demo(["down", "tab", "tab", *["down"] * 7], ["space", "s"])

# How long the view holds between keys, and a key's opacity and seconds over the view before the press and after it.
HOLD = 1.8
PRESS = [(1.0, 0.5)]
RELEASE = [(1.0, 0.2), (0.6, 0.08), (0.25, 0.08)]


def picker(rig, selected: list[str], **tools):
    pins = [{"plugin": "widget", "path": str(Path.home() / "src" / "acme" / "widget"),
             "pinned_at": "2026-11-20T09:00:00+00:00"}]
    rig.write_pins(pins)
    rigs = {name: {"plugins": r["plugins"]} for name, r in RIGS.items()}
    plan_for = lambda names, *picks: rig.plan(names, rigs, set(INSTALLED), pins, Path.home() / "src" / "acme" / "shop", *picks)
    columns = [{"name": n, "default": n in DEFAULT, "plugins": INSTALLED if n == "full" else rigs[n]["plugins"]}
               for n in rig.rig_order(rigs)]
    return rig.select_app(plan_for, columns, INSTALLED, pins, plan_for(selected), False, "rig --select", **tools)


def editor(rig):
    config = {"default": DEFAULT, "clones": {}, "rigs": RIGS}
    return rig.editor_app(rig.RigEdits(config, [], [], INSTALLED))


def first_run(rig):
    """The editor before any rig is saved: base holds what the settings enable, and each marketplace's other
    plugins are a suggestion."""
    enabled = RIGS["base"]["plugins"] + RIGS["web"]["plugins"]
    others = ["terraform@infra-tools", "k8s@infra-tools", "notebooks@data-tools", "warehouse@data-tools"]
    return rig.editor_app(rig.RigEdits(None, enabled, [], enabled + others))


async def shoot(app, name: str, keys: list[str]) -> None:
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        for key in keys:
            await pilot.press(key)
        await pilot.pause()
        path = app.save_screenshot(filename=f"{name}.svg", path=str(OUT))
    print(f"wrote {Path(path).relative_to(REPO)}")


async def record(app, name: str, demo: Demo, browser) -> None:
    """Drive the app through the demo and write one looping GIF of it."""
    shots: list[tuple[str, str, float, float]] = []
    async with app.run_test(size=SIZE, notifications=True) as pilot:
        await pilot.pause()
        for key in demo.ready:
            await pilot.press(key)
            await pilot.pause()
        view = app.export_screenshot()
        shots.append((view, "", 0, HOLD))
        for key in demo.keys:
            shots += [(view, key, opacity, seconds) for opacity, seconds in PRESS]
            await pilot.press(key)
            await pilot.pause(0.2)
            view = app.export_screenshot()
            shots += [(view, key, opacity, seconds) for opacity, seconds in RELEASE]
            shots.append((view, "", 0, HOLD))
    if shots[-1] == shots[0]:
        shots.pop()  # back where it began, so the loop's first frame is the hold
    page = await browser.new_page(viewport={"width": GIF_WIDTH, "height": 800})
    frames = [await rasterize(page, view, key, opacity) for view, key, opacity, _ in shots]
    await page.close()
    write_gif(OUT / f"{name}.gif", frames, [seconds for *_, seconds in shots])


async def rasterize(page, svg: str, key: str, opacity: float) -> Image.Image:
    keycap = f'<kbd style="opacity: {opacity}">{html.escape(key)}</kbd>' if key else ""
    await page.set_content(f"""<style>
        body {{ margin: 0; background: #282a36; }}
        #frame {{ position: relative; width: {GIF_WIDTH}px; }}
        svg {{ display: block; width: 100%; height: auto; }}
        kbd {{ position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%);
               box-sizing: border-box; min-width: 96px; padding: 20px 30px 22px; text-align: center;
               font: 600 40px/1.2 -apple-system, "Helvetica Neue", Arial, sans-serif; color: #33353b;
               background: linear-gradient(#ffffff, #e4e5e8); border: 1px solid #b4b6bc; border-radius: 14px;
               box-shadow: 0 6px 0 #a3a5ac, 0 14px 28px rgba(0, 0, 0, 0.5); }}
        </style><div id="frame">{svg}{keycap}</div>""")
    await page.evaluate("""async () => {
        await Promise.all(['400', '700'].map(w => document.fonts.load(w + ' 20px "Fira Code"')));
        if (![...document.fonts].some(f => f.status === 'loaded')) throw new Error('Fira Code did not load');
    }""")
    return Image.open(io.BytesIO(await page.locator("#frame").screenshot())).convert("RGB")


def write_gif(path: Path, frames: list[Image.Image], seconds: list[float]) -> None:
    """One palette across the frames, so a color doesn't shift from one to the next."""
    width, height = frames[0].size
    sheet = Image.new("RGB", (width, height * len(frames)))
    for index, frame in enumerate(frames):
        sheet.paste(frame, (0, height * index))
    palette = sheet.quantize(256, dither=Image.Dither.NONE)
    indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in frames]
    indexed[0].save(path, save_all=True, append_images=indexed[1:], duration=[int(s * 1000) for s in seconds],
                    loop=0, optimize=True)
    print(f"wrote {path.relative_to(REPO)} ({path.stat().st_size // 1024} KB, {len(frames)} frames)")


async def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    os.environ["TEXTUAL_ANIMATIONS"] = "none"
    rig = load_rig()
    three = {"tools": ["claude", "codex", "grok"], "tool": "claude"}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(channel="chrome")
        for view in (
            lambda: shoot(picker(rig, ["web"]), "picker", ["space"]),
            lambda: shoot(picker(rig, ["web"], **three), "picker-tools", []),
            lambda: shoot(editor(rig), "setup", [*EDIT_RIG.ready, "space"]),
            lambda: shoot(first_run(rig), "first-run", []),
            lambda: record(picker(rig, ["web"]), "picker", TOGGLE_RIG, browser),
            lambda: record(picker(rig, ["web"], **three), "picker-tools", CHOOSE_TOOL, browser),
            lambda: record(editor(rig), "setup", EDIT_RIG, browser),
        ):
            with tempfile.TemporaryDirectory() as home:
                os.environ["HOME"] = home
                await view()
        await browser.close()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
