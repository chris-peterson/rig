"""RELAY-01..09: append the bridge.ai events a session's shell commands print to ~/.rig/events.jsonl.

Reads one hook's input on stdin, prints nothing, and always exits 0. Runs on the
system's python3, so it uses only the standard library, back to Python 3.9.

What the hooks receive (Claude Code 2.1.356, Codex 0.172.0, Grok Build 1.0.116):

- Claude Code sends a command's output, or the path of a file when the output is
  long or the command runs in the background.
- Grok Build does the same under other names.
- Codex sends only what its last poll of the command returned, and nothing for a
  command it never polls again. Its session record holds each finished command's
  whole output under the same call id, written before the hook runs, so events are
  read from there.
"""

import fcntl
import json
import os
import re
import signal
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

# As Bridge reads one (its EVENTS-02): the key, then nothing more or one space and a JSON object.
EVENT = re.compile(r"(codes\.bridgeai\.[a-z0-9][a-z0-9-]*/[a-z0-9]+\.[a-z0-9]+)(?: (\{.*\}))?[ \t\r\n]*")
PREFIX = b"codes.bridgeai."
KEEP = timedelta(days=7)  # RELAY-05
SLACK = timedelta(days=1)  # past KEEP before a trim, so the file is rewritten once a day at most
SECONDS = 5  # RELAY-04: give up rather than hold a session up
REMEMBERED = 200  # Codex call ids kept per record


def stamp(when):
    return when.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def not_json(constant):
    raise ValueError(constant)


def number(digits):
    """Python before 3.11 turns any number of digits into an int, and the alarm can't interrupt a long one."""
    if len(digits) > 4300:
        raise ValueError("number too long")
    return int(digits)


def events_in(lines):
    """RELAY-01: the (key, body) of each line that is an event; a line that starts like one but whose body isn't a
    JSON object is no event."""
    for line in lines:
        if isinstance(line, bytes):
            if not line.startswith(PREFIX):
                continue
            line = line.decode("utf-8", "replace")
        match = EVENT.fullmatch(line)
        if not match:
            continue
        try:
            yield match.group(1), json.loads(match.group(2) or "{}", parse_constant=not_json, parse_int=number)
        except (ValueError, RecursionError):  # the second from a body nested too deep to read
            continue


def tool_of(hook):
    """RELAY-03: the tool, by the fields only it sends. Codex's SessionStart has no turn_id, but Codex alone runs this
    on that event. RIG_TOOL is no guide: a tool started from another tool's session inherits that one's."""
    if "hookEventName" in hook:
        return "grok"
    return "codex" if "turn_id" in hook or hook.get("hook_event_name") == "SessionStart" else "claude"


def record_of(hook):
    """RELAY-02: the record that holds the call: the subagent's own where the hook reports its parent's, as all of
    Claude Code's do and Codex's SubagentStop. Links are resolved, since a launch's own home (GROK-01, CODEX-01) is
    gone once the session ends."""
    path = hook.get("agent_transcript_path") or hook.get("transcript_path")
    if not path:
        return None
    if hook.get("agent_id"):
        own = Path(path).with_suffix("") / "subagents" / f"agent-{hook['agent_id']}.jsonl"
        if own.exists():
            path = own
    return os.path.realpath(path)


def new_lines(path, offset, last=False):
    """The lines a file gained since an offset, and the offset after them. A line still being written waits for the
    next read, unless this is the last one."""
    try:
        with open(path, "rb") as file:
            if os.fstat(file.fileno()).st_size < offset:
                offset = 0
            file.seek(offset)
            data = file.read()
    except OSError:
        return [], offset
    end = len(data) if last else data.rfind(b"\n") + 1
    return data[:end].splitlines(), offset + end


class Relay:
    """The relay file and one session's state (one record's, in Codex), both changed only while the lock is held
    (RELAY-09)."""

    def __init__(self, hook):
        self.hook = hook
        self.tool = tool_of(hook)
        self.session = str(hook["session_id"])
        if not re.fullmatch(r"[\w-]+", self.session):
            raise ValueError("session id")
        self.now = datetime.now(timezone.utc)
        home = Path.home() / ".rig"
        self.file = home / "events.jsonl"
        self.folder = home / "relay"
        # A Codex subagent's hooks name its own record but its parent's session, so each record keeps its own offset.
        record = record_of(hook) if self.tool == "codex" else None
        self.state_file = self.folder / f"{Path(record).stem if record else self.session}.json"
        self.records = []

    def run(self):
        self.folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        with open(self.folder / "lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            try:
                state = json.loads(self.state_file.read_text())
            except (OSError, ValueError):
                state = None
            state = self.codex(state) if self.tool == "codex" else self.claude_or_grok(state)
            # The records first: a crash between the two repeats an event rather than losing it.
            if self.records:
                self.append()
            if state:
                fresh = self.state_file.with_suffix(".new")
                fresh.write_text(json.dumps(state))
                os.replace(fresh, self.state_file)
            elif self.state_file.exists():
                self.state_file.unlink()

    def add(self, lines, call, record, cwd, when=None):
        for key, body in events_in(lines):
            entry = {"time": when or stamp(self.now), "tool": self.tool, "session": self.session, "cwd": cwd,
                     "call": call, "record": record, "key": key, "body": body}
            try:
                self.records.append(json.dumps(entry, separators=(",", ":")).encode() + b"\n")
            except RecursionError:  # a body can be nested too deep to write but not to read
                continue

    def claude_or_grok(self, state):
        """RELAY-06, RELAY-07: the call's events, from its output or the file that holds the whole of it, then what
        each background command the session started has printed since."""
        hook, tasks = self.hook, (state or {}).get("tasks", [])
        event = hook.get("hook_event_name")
        if event in ("PostToolUse", "PostToolUseFailure"):
            call, record, cwd = hook.get("tool_use_id"), record_of(hook), hook.get("cwd")
            output = hook.get("tool_response", hook.get("error"))
            output = output if isinstance(output, dict) else {"stdout": output if isinstance(output, str) else ""}
            task = output.get("backgroundTaskId") or output.get("task_id")
            if task:
                path = output.get("backgroundOutputPath") or output.get("output_file")
                if path:
                    tasks.append({"id": task, "file": os.path.realpath(path), "offset": 0, "call": call,
                                  "record": record, "cwd": cwd})
            else:
                whole = output.get("persistedOutputPath") or (output.get("truncated") and output.get("output_file"))
                lines = new_lines(whole, 0, last=True)[0] if whole else []
                if not lines:
                    text = output.get("output_for_prompt") or "\n".join(
                        part for part in (output.get("stdout"), output.get("stderr")) if isinstance(part, str))
                    lines = text.split("\n")
                self.add(lines, call, record, cwd)
        running = hook.get("background_tasks", hook.get("backgroundTasks")) if event == "Stop" else None
        ids = None if running is None else {task.get("id") or task.get("taskId") for task in running}
        kept = []
        for task in tasks:
            ended = ids is not None and task["id"] not in ids
            lines, task["offset"] = new_lines(task["file"], task["offset"], last=ended)
            self.add(lines, task["call"], task["record"], task["cwd"])
            if not ended:
                kept.append(task)
        return {"tasks": kept} if kept else None

    def codex(self, state):
        """RELAY-08: the events of each command the session's record gained, whichever call's hook this is; and of
        the hook's own output when the record doesn't have the call."""
        hook, record = self.hook, record_of(self.hook)
        event = hook.get("hook_event_name")
        if state is None:
            # A resumed or forked session's record opens with commands that ran before.
            start = os.path.getsize(record) if event == "SessionStart" and record and os.path.exists(record) else 0
            state = {"offset": start, "calls": []}
        lines, state["offset"] = new_lines(record, state["offset"]) if record else ([], state["offset"])
        calls = state["calls"]
        for line in lines:
            if b'"CommandExecution"' not in line:
                continue
            try:
                entry = json.loads(line)
                item = entry["payload"]["item"]
                if item["type"] != "CommandExecution" or entry["payload"]["type"] != "item_completed":
                    continue
                call, output = item["id"], item["aggregated_output"]
            except (ValueError, KeyError, TypeError, RecursionError):
                continue
            if call not in calls and isinstance(output, str):
                calls.append(call)
                self.add(output.split("\n"), call, record, hook.get("cwd"), entry.get("timestamp"))
        call = hook.get("tool_use_id")
        if event == "PostToolUse" and call not in calls and isinstance(hook.get("tool_response"), str):
            calls.append(call)
            self.add(hook["tool_response"].split("\n"), call, record, hook.get("cwd"))
        state["calls"] = calls[-REMEMBERED:]
        return state

    def append(self):
        """RELAY-05, RELAY-09: drop what's older than seven days once a day's worth is, then add the new records in
        one write, in a file only its owner can read."""
        try:
            with open(self.file, "rb") as file:
                oldest = file.readline()
                size = file.seek(0, os.SEEK_END)
                file.seek(max(size - 1, 0))
                torn = size and file.read(1) != b"\n"
        except OSError:
            oldest, torn = b"", False
        if oldest and self.older(oldest, KEEP + SLACK):
            self.trim()
            torn = False
        data = b"".join(self.records)
        handle = os.open(self.file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(handle, b"\n" + data if torn else data)
        finally:
            os.close(handle)

    def older(self, line, age):
        """Whether a record is past an age; a line that can't be read is."""
        try:
            return json.loads(line)["time"] < stamp(self.now - age)
        except (ValueError, KeyError, TypeError, RecursionError):
            return True

    def trim(self):
        fresh = self.folder / "events.new"
        handle = os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with open(self.file, "rb") as old, os.fdopen(handle, "wb") as new:
            new.writelines(line.rstrip(b"\n") + b"\n" for line in old if not self.older(line, KEEP))
        os.replace(fresh, self.file)
        for state in self.folder.glob("*.json"):
            if state.stat().st_mtime < time.time() - KEEP.total_seconds():
                state.unlink()


def main():
    signal.signal(signal.SIGALRM, lambda *_: os._exit(0))  # dying by the signal would have bash report it
    signal.alarm(SECONDS)
    Relay(json.load(sys.stdin.buffer)).run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
