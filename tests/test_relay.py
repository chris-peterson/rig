"""RELAY-01..09, CODEX-11: the relay hook, fed the input each tool was seen to send it."""

from __future__ import annotations

import fcntl
import json
import os
import stat
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CREATED = 'codes.bridgeai.anchor/cr.created {"uri":"https://x/1","title":"Say \\"hi\\""}'
PUSHED = 'codes.bridgeai.anchor/commit.pushed {"sha":"abc"}'


def compact(value) -> str:
    return json.dumps(value, separators=(",", ":"))


def ago(**age) -> str:
    return (datetime.now(timezone.utc) - timedelta(**age)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class RelayCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name).resolve()
        self.home = self.tmp / "home"
        self.home.mkdir()
        self.env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "RIG_TOOL": "claude"}
        self.file = self.home / ".rig" / "events.jsonl"
        self.states = self.home / ".rig" / "relay"
        self.record = self.tmp / "projects" / "s1.jsonl"
        self.record.parent.mkdir()
        self.record.write_text("")

    def hook(self, payload: dict | str, codex: bool = False, env: dict | None = None) -> None:
        """Run the hook as its tool does; RELAY-04 has every run exit 0 and print nothing."""
        script = ["python3", "-I", str(REPO / "hooks/relay.py")] if codex else ["bash", str(REPO / "hooks/relay.sh")]
        text = payload if isinstance(payload, str) else compact(payload)
        result = subprocess.run(script, input=text, capture_output=True, text=True, env={**self.env, **(env or {})})
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def relayed(self) -> list[dict]:
        return [json.loads(line) for line in self.file.read_text().splitlines()] if self.file.exists() else []

    def keys(self) -> list[str]:
        return [record["key"].removeprefix("codes.bridgeai.") for record in self.relayed()]

    def claude(self, event: str = "PostToolUse", **fields) -> dict:
        call = {"tool_name": "Bash", "tool_input": {"command": "x"}, "tool_use_id": "toolu_1"} if "Tool" in event else {}
        return {"session_id": "s1", "transcript_path": str(self.record), "cwd": "/work", "prompt_id": "p",
                "hook_event_name": event, **call, **fields}

    def claude_output(self, stdout: str, **fields) -> dict:
        return self.claude(tool_response={"stdout": stdout, "stderr": "", "interrupted": False, **fields})

    def grok(self, event: str = "PostToolUse", result: dict | None = None, **fields) -> dict:
        call = {"toolName": "run_terminal_command", "toolUseId": "call-1"} if "Tool" in event else {}
        late = {"tool_name": "run_terminal_command", "tool_use_id": "call-1", "tool_response": result} if call else {}
        return {"hookEventName": "x", "sessionId": "g1", "cwd": "/work", **call, "toolResult": result, **fields,
                "hook_event_name": event, "session_id": "g1", "transcript_path": str(self.record), **late}

    def codex(self, event: str = "PostToolUse", **fields) -> dict:
        return {"session_id": "c1", "turn_id": "t1", "transcript_path": str(self.record), "cwd": "/work",
                "hook_event_name": event, **fields}

    def codex_ran(self, call: str, output: str, when: str = "2026-12-22T21:08:57.062Z") -> None:
        with self.record.open("a") as record:
            record.write(compact({"timestamp": when, "type": "event_msg", "payload": {
                "type": "item_completed", "item": {"type": "CommandExecution", "id": call,
                                                   "aggregated_output": output}}}) + "\n")


class Claude(RelayCase):
    def test_relay_01_02_one_record_for_each_event(self):
        self.hook(self.claude_output(f"before\n{CREATED}\n{PUSHED}\nafter"))
        first, second = self.relayed()
        self.assertEqual(list(first), ["time", "tool", "session", "cwd", "call", "record", "key", "body"])
        self.assertRegex(first.pop("time"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        self.assertEqual(first, {"tool": "claude", "session": "s1", "cwd": "/work", "call": "toolu_1",
                                 "record": str(self.record), "key": "codes.bridgeai.anchor/cr.created",
                                 "body": {"uri": "https://x/1", "title": 'Say "hi"'}})
        self.assertEqual(second["key"], "codes.bridgeai.anchor/commit.pushed")

    def test_relay_01_only_whole_event_lines_count(self):
        self.hook(self.claude_output("\n".join([
            "  " + CREATED, "see " + CREATED, "codes.bridgeai.anchor/cr.created {'uri': 1}",
            "codes.bridgeai.anchor/cr.created [1]", 'codes.bridgeai.anchor/cr.created {"n":NaN}',
            "codes.bridgeai.anchor/cr.created and more", "codes.bridgeai.tack/session.ended"])))
        self.assertEqual([(r["key"], r["body"]) for r in self.relayed()], [("codes.bridgeai.tack/session.ended", {})])

    def test_relay_04_a_number_too_long_to_parse_in_time_is_skipped(self):
        self.hook(self.claude_output('codes.bridgeai.a/b.c {"x":' + "9" * 5000 + "}\n" + PUSHED))
        self.assertEqual(self.keys(), ["anchor/commit.pushed"])

    def test_relay_01_a_failed_command_and_stderr(self):
        self.hook(self.claude("PostToolUseFailure", error=f"Exit code 3\n{CREATED}"))
        self.hook(self.claude_output("", stderr=PUSHED))
        self.assertEqual(self.keys(), ["anchor/cr.created", "anchor/commit.pushed"])

    def test_relay_01_a_prompt_or_command_quoting_an_event_is_none(self):
        self.hook(self.claude("UserPromptSubmit", prompt=CREATED))
        self.hook(self.claude(tool_input={"command": CREATED}, tool_response={"stdout": "ok", "stderr": ""}))
        self.assertEqual(self.relayed(), [])

    def test_relay_02_a_subagents_call_names_its_own_record(self):
        own = self.record.with_suffix("") / "subagents" / "agent-a1.jsonl"
        own.parent.mkdir(parents=True)
        own.write_text("")
        self.hook({**self.claude_output(CREATED), "agent_id": "a1"})
        self.assertEqual(self.relayed()[0]["record"], str(own))

    def test_relay_04_no_event_leaves_nothing_behind(self):
        self.hook(self.claude_output("ok"))
        self.assertFalse((self.home / ".rig").exists())

    def test_relay_04_no_failure_reaches_the_tool_call(self):
        self.hook("not json codes.bridgeai.")
        self.hook("")
        self.hook({"hook_event_name": "PostToolUse", "tool_response": CREATED})
        self.hook({**self.claude_output(CREATED), "session_id": "../../up"})
        self.home.joinpath(".rig").write_text("in the way")
        self.hook(self.claude_output(CREATED))
        self.assertEqual(self.home.joinpath(".rig").read_text(), "in the way")

    def test_relay_06_a_background_commands_events_as_they_come(self):
        output = self.tmp / "b1.output"
        output.write_text(CREATED + "\ncodes.bridgeai.anchor/commit.pu")
        self.hook(self.claude_output("", backgroundTaskId="b1", backgroundOutputPath=str(output)))
        self.assertEqual(self.keys(), ["anchor/cr.created"])
        output.write_text(f"{CREATED}\n{PUSHED}\n")
        self.hook({**self.claude_output("ok"), "tool_use_id": "toolu_2"})
        self.hook(self.claude("Stop", background_tasks=[{"id": "b1"}]))
        self.assertEqual(self.keys(), ["anchor/cr.created", "anchor/commit.pushed"])
        with output.open("a") as file:
            file.write("codes.bridgeai.anchor/attention.released")
        self.hook(self.claude("UserPromptSubmit", prompt="<task-notification>"))
        self.assertEqual(len(self.relayed()), 2)
        self.hook(self.claude("Stop", background_tasks=[]))
        self.assertEqual(self.keys()[2:], ["anchor/attention.released"])
        self.assertEqual({r["call"] for r in self.relayed()}, {"toolu_1"})
        self.assertFalse((self.states / "s1.json").exists())

    def test_relay_07_a_long_output_is_read_from_its_file(self):
        whole = self.tmp / "tool-results.txt"
        whole.write_text("x\n" * 50000 + CREATED + "\n" + "x\n" * 50000 + PUSHED)
        self.hook(self.claude_output("x\n" * 15000 + PUSHED, persistedOutputPath=str(whole)))
        self.assertEqual(self.keys(), ["anchor/cr.created", "anchor/commit.pushed"])

    def test_relay_07_a_missing_file_leaves_what_the_hook_got(self):
        self.hook(self.claude_output(PUSHED, persistedOutputPath=str(self.tmp / "gone")))
        self.assertEqual(self.keys(), ["anchor/commit.pushed"])


class Grok(RelayCase):
    def result(self, text: str, **fields) -> dict:
        return {"type": "Bash", "output": list(text.encode()), "output_for_prompt": f"exit: 0\n{text}",
                "truncated": False, "output_file": str(self.tmp / "call.log"), **fields}

    def test_relay_03_the_tool_comes_from_the_input_not_rig_tool(self):
        self.hook(self.grok(result=self.result(CREATED)))
        self.assertEqual((self.relayed()[0]["tool"], self.relayed()[0]["call"]), ("grok", "call-1"))

    def test_relay_02_the_record_outlives_the_launchs_grok_home(self):
        slot = self.home / ".rig" / "grok" / "1"
        slot.mkdir(parents=True)
        (slot / "sessions").symlink_to(self.record.parent)
        self.hook({**self.grok(result=self.result(CREATED)), "transcript_path": str(slot / "sessions" / "s1.jsonl")})
        self.assertEqual(self.relayed()[0]["record"], str(self.record))

    def test_relay_06_a_background_command(self):
        output = self.tmp / "bg.log"
        output.write_text("")
        self.hook(self.grok(result={"type": "BackgroundTaskStarted", "task_id": "t9", "output_file": str(output)}))
        output.write_text(PUSHED + "\n")
        self.hook(self.grok("Notification", message="Background task completed: t9"))
        self.assertEqual(self.keys(), ["anchor/commit.pushed"])
        self.hook(self.grok("Stop"))
        self.assertTrue((self.states / "g1.json").exists())
        self.hook(self.grok("Stop", backgroundTasks=[]))
        self.assertFalse((self.states / "g1.json").exists())
        self.assertEqual(len(self.relayed()), 1)

    def test_relay_07_a_long_output_is_read_from_its_file(self):
        (self.tmp / "call.log").write_text(f"a\n{CREATED}\nb\n")
        self.hook(self.grok(result=self.result("a\n...\nb", truncated=True)))
        self.assertEqual(self.keys(), ["anchor/cr.created"])


class Codex(RelayCase):
    def test_relay_08_the_whole_output_comes_from_the_record(self):
        self.codex_ran("exec-1", f"{CREATED}\n{PUSHED}\n")
        self.hook(self.codex(tool_use_id="exec-1", tool_response=PUSHED + "\n"), codex=True)
        self.assertEqual(self.keys(), ["anchor/cr.created", "anchor/commit.pushed"])
        self.assertEqual({(r["tool"], r["call"], r["time"], r["cwd"]) for r in self.relayed()},
                         {("codex", "exec-1", "2026-12-22T21:08:57.062Z", "/work")})

    def test_relay_08_a_command_no_hook_ran_for(self):
        self.codex_ran("exec-bg", CREATED)
        self.codex_ran("exec-2", "ok")
        self.hook(self.codex(tool_use_id="exec-2", tool_response="ok"), codex=True)
        self.codex_ran("exec-late", PUSHED)
        self.hook(self.codex("Stop"), codex=True)
        self.hook(self.codex("Stop"), codex=True)
        self.assertEqual([r["call"] for r in self.relayed()], ["exec-bg", "exec-late"])

    def test_relay_08_parallel_calls_are_relayed_once(self):
        self.codex_ran("exec-1", CREATED)
        self.codex_ran("exec-2", PUSHED)
        for call, output in (("exec-1", CREATED), ("exec-2", PUSHED)):
            self.hook(self.codex(tool_use_id=call, tool_response=output), codex=True)
        self.assertEqual([r["call"] for r in self.relayed()], ["exec-1", "exec-2"])

    def test_relay_08_a_resumed_sessions_past_is_not_relayed(self):
        self.codex_ran("exec-old", CREATED)
        start = self.codex("SessionStart", source="resume")
        del start["turn_id"]  # Codex sends none on this event
        self.hook(start, codex=True)
        self.codex_ran("exec-new", PUSHED)
        self.hook(self.codex("Stop"), codex=True)
        self.assertEqual([r["call"] for r in self.relayed()], ["exec-new"])

    def test_relay_08_a_subagents_record_is_read_apart_from_its_parents(self):
        self.codex_ran("exec-parent", CREATED)
        self.hook(self.codex("Stop"), codex=True)
        parent, self.record = self.record, self.record.with_name("subagent.jsonl")
        self.codex_ran("exec-sub", PUSHED)
        self.codex_ran("exec-long", "x" * 1000)
        self.hook(self.codex("SubagentStop", agent_id="a1", transcript_path=str(parent),
                             agent_transcript_path=str(self.record)), codex=True)
        self.assertEqual([(r["call"], r["session"]) for r in self.relayed()], [("exec-parent", "c1"), ("exec-sub", "c1")])

    def test_relay_08_falls_back_to_the_hooks_output(self):
        self.record.write_text('{"payload":{"item":{"type":"CommandExecution"}}}\nnot json "CommandExecution"\n')
        self.hook(self.codex(tool_use_id="exec-1", tool_response=CREATED), codex=True)
        self.assertEqual(self.keys(), ["anchor/cr.created"])

    def test_relay_01_a_body_nested_too_deep_doesnt_stop_the_rest(self):
        for depth in (985, 990, 995, 20000):
            self.codex_ran(f"exec-{depth}", 'codes.bridgeai.a/b.c {"x":' + "[" * depth + "]" * depth + "}")
        self.codex_ran("exec-after", PUSHED)
        self.hook(self.codex("Stop"), codex=True)
        self.assertEqual(self.file.read_text().count('"exec-after"'), 1)

    def test_codex_11_the_installed_plugin_names_hooks_codex_can_read(self):
        manifest = json.loads((REPO / ".codex-plugin/plugin.json").read_text())
        hooks = json.loads((REPO / manifest["hooks"]).read_text())
        self.assertEqual(list(hooks), ["hooks"])
        commands = {event: [hook["command"] for group in groups for hook in group["hooks"]]
                    for event, groups in hooks["hooks"].items()}
        self.assertEqual({event for event, run in commands.items() if any("relay.py" in c for c in run)},
                         {"SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "SubagentStop"})
        self.assertTrue(any("launched.sh" in c for c in commands["SessionStart"]))


class File(RelayCase):
    def seed(self, *times: str) -> None:
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text("".join(compact({"time": when, "key": when}) + "\n" for when in times))

    def test_relay_05_events_past_seven_days_are_dropped(self):
        old, kept = ago(days=9), ago(days=6)
        self.seed(old, ago(days=7, hours=1), kept)
        self.hook(self.claude_output(PUSHED))
        self.assertEqual([r["key"] for r in self.relayed()], [kept, "codes.bridgeai.anchor/commit.pushed"])
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)

    def test_relay_05_a_line_nested_too_deep_to_read_is_dropped(self):
        self.file.parent.mkdir()
        self.file.write_text('{"time":"' + ago(days=9) + '","body":' + "[" * 200000 + "]" * 200000 + "}\n")
        self.hook(self.claude_output(PUSHED))
        self.assertEqual(self.keys(), ["anchor/commit.pushed"])

    def test_relay_05_nothing_inside_seven_days_is_dropped(self):
        times = [ago(days=7, hours=12), ago(days=6, hours=23), ago(hours=1)]
        self.seed(*times)
        self.hook(self.claude_output(PUSHED))
        self.assertEqual([r["key"] for r in self.relayed()][:3], times)

    def test_relay_05_state_of_sessions_gone_seven_days_is_dropped(self):
        self.seed(ago(days=9))
        self.states.mkdir()
        for name, age in (("gone", 8), ("recent", 6)):
            (self.states / f"{name}.json").write_text("{}")
            os.utime(self.states / f"{name}.json", (time.time() - age * 86400,) * 2)
        self.hook(self.claude_output(PUSHED))
        self.assertEqual([p.name for p in self.states.glob("*.json")], ["recent.json"])

    def test_relay_09_only_the_owner_can_read_it(self):
        self.hook(self.claude_output(PUSHED))
        self.assertEqual(stat.S_IMODE(self.file.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.states.stat().st_mode), 0o700)

    def test_relay_09_a_torn_line_doesnt_swallow_the_next(self):
        self.file.parent.mkdir()
        self.file.write_text(compact({"time": ago(hours=1), "key": "whole"}) + '\n{"time":"2')
        self.hook(self.claude_output(PUSHED))
        self.assertEqual(json.loads(self.file.read_text().splitlines()[-1])["key"], "codes.bridgeai.anchor/commit.pushed")

    def test_relay_09_sessions_appending_through_a_trim_lose_nothing(self):
        self.seed(ago(days=9), *[ago(hours=1)] * 200)
        runs = []
        for n in range(24):
            payload = {**self.claude_output(f'codes.bridgeai.a/b.c {{"n":{n}}}'), "session_id": f"s{n}"}
            run = subprocess.Popen(["bash", str(REPO / "hooks/relay.sh")], stdin=subprocess.PIPE, env=self.env)
            run.stdin.write(compact(payload).encode())
            run.stdin.close()
            runs.append(run)
        self.assertEqual({run.wait(timeout=20) for run in runs}, {0})
        records = self.relayed()
        self.assertEqual(sorted(r["body"]["n"] for r in records if "body" in r), list(range(24)))
        self.assertEqual(len(records), 224)

    def test_relay_04_gives_up_when_the_lock_is_held(self):
        self.states.mkdir(parents=True)
        with (self.states / "lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            started = time.monotonic()
            run = subprocess.run(["bash", str(REPO / "hooks/relay.sh")], input=compact(self.claude_output(PUSHED)),
                                 text=True, env=self.env, check=True, capture_output=True, timeout=15)
        self.assertLess(time.monotonic() - started, 10)
        self.assertEqual((run.stdout, run.stderr), ("", ""))
        self.assertEqual(self.relayed(), [])


if __name__ == "__main__":
    unittest.main()
