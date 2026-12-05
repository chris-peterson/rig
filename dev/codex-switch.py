# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml", "textual"]
# ///
"""Try the Codex picker from a checkout: uv run --script dev/codex-switch.py [--resume UUID] [rig ...].

Start in the project directory with the rig plugin loaded and use $rig:switch
in the Codex composer.
"""

import argparse
import errno
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import pty
import select
import signal
import subprocess
import sys
import tempfile
import termios
import tty
from pathlib import Path
from uuid import UUID

from rich.console import Console
from rich.text import Text


def load_rig():
    script = Path(__file__).resolve().parents[1] / "scripts" / "rig"
    loader = importlib.machinery.SourceFileLoader("rig", str(script))
    spec = importlib.util.spec_from_loader("rig", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    module.AGENT, module.NAMED, module.TOOLS = module.CODEX, True, [module.CODEX]
    return module


def pick(rig, selected, chose):
    """Seed the existing picker with the actual launch selections, including individual pins."""
    added, removed = rig.picked(chose)
    pin_choices = chose["pins"].copy()
    while True:
        config = rig.load_config()
        cwd = Path.cwd()
        rigs, pins = config["rigs"], rig.checked_pins()
        installed = rig.installed_for(cwd)
        everything = sorted(installed, key=str.casefold)
        defaults = rig.default_rigs(config, cwd)
        columns = [{"name": name, "default": name in defaults,
                    "plugins": everything if name == rig.FULL else rigs[name]["plugins"]}
                   for name in rig.rig_order(rigs)]
        plan = lambda names, *changes: rig.plan(names, rigs, installed, pins, cwd, *changes)
        current = plan([name for name in selected if name in rigs or name == rig.FULL], added, removed)
        app = rig.select_app(plan, columns, everything, pins, current, False, "$rig:switch")
        app.pin_choices.update(pin_choices)
        answer = rig.run_app(app)
        if answer is None:
            return None
        if answer[0] == rig.EDIT:
            _, selected, added, removed = answer
            pin_choices = app.pin_choices
            rig.setup()
            continue
        names, chosen, added, removed = answer
        return {"rigs": names, "added": added, "removed": removed,
                "pins": {pin["path"]: load for pin, load in chosen}}


def write_all(fd, data):
    view = memoryview(data)
    while view:
        view = view[os.write(fd, view):]


FRAME_END = b"\x1b[?2026l"  # Codex finishes each synchronized terminal redraw with DECRST 2026.


def footer_line(rows, columns, label, accent):
    """Paint the launcher's reserved last row, restoring the composer's cursor and attributes."""
    line = Text(f" Rig session · {label} ", style=f"bold reverse {accent}")
    line.truncate(columns - 1, overflow="ellipsis")
    console = Console(stderr=True, width=columns)
    with console.capture() as rendered:
        console.print(line, end="")
    return f"\x1b7\x1b[{rows};1H\x1b[2K{rendered.get()}\x1b8".encode()


def relay(args, env, requests, on_request, label, accent):
    """Relay Codex's controlling PTY and reserve a startup row until the first Enter."""
    terminal = sys.stdin.fileno()
    screen = sys.stdout.fileno()
    saved = termios.tcgetattr(terminal)
    master, slave = pty.openpty()
    child = None
    startup = True
    footer = b""
    frame_tail = b""

    def resize(*_):
        nonlocal footer
        rows, columns = termios.tcgetwinsize(terminal)
        footer = footer_line(rows, columns, label, accent) if startup and rows >= 3 and columns >= 2 else b""
        termios.tcsetwinsize(master, (rows - bool(footer), columns))

    def dismiss_footer():
        nonlocal startup
        startup = False
        if footer:
            rows, _ = termios.tcgetwinsize(terminal)
            write_all(screen, f"\x1b7\x1b[{rows};1H\x1b[2K\x1b8".encode())
            resize()

    def stop(signum, _frame):
        raise SystemExit(128 + signum)

    previous = {sig: signal.signal(sig, handler) for sig, handler in (
        (signal.SIGWINCH, resize), (signal.SIGTERM, stop), (signal.SIGHUP, stop))}
    try:
        resize()
        if footer:
            # Leave room even when the launch diagnostics ended at the physical bottom.
            write_all(screen, b"\n\x1b[A" + footer)
        termios.tcsetattr(slave, termios.TCSANOW, saved)
        child = subprocess.Popen(["codex", *args], stdin=slave, stdout=slave, stderr=slave,
                                 env={**os.environ, **env}, start_new_session=True,
                                 preexec_fn=lambda: fcntl.ioctl(0, termios.TIOCSCTTY, 0))
        os.close(slave)
        slave = None
        tty.setraw(terminal, termios.TCSANOW)
        closing = False
        while True:
            ready, _, _ = select.select([terminal, master, requests], [], [])
            if master in ready:
                try:
                    output = os.read(master, 65536)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
                if not output:
                    break
                if footer:
                    # Insert only after a completed frame, even when its delimiter straddles reads.
                    stream = frame_tail + output
                    at = stream.rfind(FRAME_END)
                    if at >= 0:
                        end = at + len(FRAME_END) - len(frame_tail)
                        output = output[:end] + footer + output[end:]
                    frame_tail = stream[1 - len(FRAME_END):]
                write_all(screen, output)
            if requests in ready:
                message = os.read(requests, 32)
                if closing or len(message) != 32:
                    continue
                if startup:
                    dismiss_footer()
                thread = str(UUID(bytes=message[:16]))
                token = UUID(bytes=message[16:])
                termios.tcsetattr(terminal, termios.TCSANOW, saved)
                try:
                    closing = on_request(thread, token)
                finally:
                    tty.setraw(terminal, termios.TCSANOW)
                    # Textual disables focus events and bracketed paste on exit. Codex enabled both.
                    write_all(screen, b"\x1b[?1004h\x1b[?2004h")
                    resize()
                if closing:
                    # Use Codex's quit shortcut. Injecting composer text could submit a prompt.
                    write_all(master, b"\x04")
                continue
            if terminal in ready:
                keys = os.read(terminal, 65536)
                if not keys:
                    break
                if startup and (b"\r" in keys or b"\n" in keys):
                    dismiss_footer()
                write_all(master, keys)
        return child.wait(timeout=5)
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        if os.isatty(terminal):
            if footer:
                dismiss_footer()
            termios.tcsetattr(terminal, termios.TCSANOW, saved)
        os.close(master)
        if slave is not None:
            os.close(slave)
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=5)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main():
    parser = argparse.ArgumentParser(description="Launch Codex with the interactive rig switch picker.")
    parser.add_argument("--resume", type=UUID, metavar="UUID", help="resume this exact Codex thread")
    parser.add_argument("rigs", nargs="*", help="rigs to load (default: the rigs for this directory)")
    options = parser.parse_args()
    if not all(stream.isatty() for stream in (sys.stdin, sys.stdout, sys.stderr)):
        sys.exit("The Codex switch prototype needs a terminal.")
    rig = load_rig()
    config = rig.ensure_config([])
    selected = rig.selection(options.rigs) if options.rigs else list(rig.default_rigs(config, Path.cwd()))
    if rig.NONE in selected:
        sys.exit("This prototype takes named rigs or base.")
    resume = ["resume", str(options.resume)] if options.resume else []
    picks = None
    while True:
        selected, _, chose = rig.claude_args(selected, [], picks=picks)
        current = {"rigs": selected, **{key: chose[key] for key in ("added", "removed", "pins")}}
        pending = None

        active = rig.label(selected, *rig.picked(chose))

        def on_request(thread, token):
            nonlocal pending
            result = ""
            try:
                answer = pick(rig, selected, chose)
            except SystemExit as error:
                if not isinstance(error.code, str):
                    raise
                result = error.code
            else:
                if answer == current:
                    result = f"Switch ignored. This session already uses {active}."
                elif answer is not None:
                    pending = (thread, answer)
            # Publish the complete result at once for the helper that opened this picker.
            reply = request.with_name(token.hex)
            writing = reply.with_suffix(".tmp")
            writing.write_text(result)
            writing.replace(reply)
            return pending is not None

        with tempfile.TemporaryDirectory(prefix="rig-codex-switch-") as folder:
            request = Path(folder) / "request"
            # Inline mode leaves the conversation in the primary screen while Textual uses the alternate one.
            args = ["--no-daemon", "--no-alt-screen", "-c",
                    f"shell_environment_policy.set.RIG_CODEX_PICKER_REQUEST={json.dumps(str(request))}", *resume]
            switched = picks is not None
            notice = {rig.TOOL_ENV: rig.CODEX, rig.LAUNCHED_ENV: "" if switched else active,
                      rig.SWITCHED_ENV: active if switched else "",
                      rig.LIVE_ENV: " ".join(p["plugin"] for p in chose["loaded"] if rig.pinned_here(p, Path.cwd()))}
            os.mkfifo(request, 0o600)
            # Holding both ends keeps ordinary helper exits from looking like an end-of-file to the relay.
            requests = os.open(request, os.O_RDWR | os.O_NONBLOCK)
            try:
                def start(argv, env):
                    verb = "Switched to" if switched else "Launched"
                    return relay(argv, env, requests, on_request, f"{verb} {active}", rig.DRACULA["accent"])

                status = rig.run_codex(args, chose["ids"], chose["loaded"], notice, runner=start)
            finally:
                os.close(requests)
        if status or pending is None:
            return status
        thread, picks = pending
        selected, resume = picks["rigs"], ["resume", thread]
        print(f"rig: resuming {thread} with {rig.label(selected, *rig.picked(picks))}", file=sys.stderr)


if __name__ == "__main__":
    sys.exit(main())
