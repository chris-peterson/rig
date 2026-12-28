"""rig's tests. Each test that covers a requirement names its ID."""

from __future__ import annotations

import contextlib
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
import pty
import re
import select
import struct
import subprocess
import sys
import tempfile
import termios
import textwrap
import time
import unittest
import unittest.mock
from pathlib import Path

KEYS = {"space": b" ", "tab": b"\t", "enter": b"\r", "escape": b"\x1b", "down": b"\x1b[B", "s": b"s", "q": b"q", "c": b"c", "d": b"d", "e": b"e", "x": b"x", "g": b"g", "h": b"h", "l": b"l", "t": b"t"}
ALT_SCREEN = b"\x1b[?1049h"
SGR = re.compile(r"\x1b\[[0-9;]*m")  # colors, taken out of a pty's text unless a test asks for them

REPO = Path(__file__).resolve().parent.parent
RIG = REPO / "scripts" / "rig"

FAKE_CLAUDE = textwrap.dedent('''\
    #!{python}
    import json, os, sys
    HELP = """Usage: claude [options] [command] [prompt]

    Options:
      --add-dir <directories...>            More directories Claude can access
      -c, --continue                        Continue the most recent conversation
      -d, --debug [filter]                  Enable debug mode
      --model <model>                       Model for the current session
      --plugin-dir <path>                   Load a plugin from a directory
      -p, --print                           Print response and exit
      -r, --resume [value]                  Resume a conversation
      --settings <file-or-json>             Path to a settings file or a JSON string

    Commands:
      doctor                                Check the health of your Claude Code
                                            installation.
      install [options] [target]            Install Claude Code native build
      mcp                                   Configure and manage MCP servers
      plugin|plugins                        Manage Claude Code plugins
    """
    if sys.argv[1:] == ["--help"]:
        print(HELP)
        sys.exit(0)
    with open(os.environ["RIG_TEST_ARGV"], "a") as f:
        f.write(json.dumps(sys.argv[1:]) + "\\n")
    with open(os.environ["RIG_TEST_ARGV"] + ".auto-mode", "a") as f:
        f.write(json.dumps(os.environ.get("CLAUDE_CODE_AUTO_MODE_SERVER")) + "\\n")
    if os.environ.get("RIG_TEST_SWITCH_TO") and "--resume" not in sys.argv:
        import subprocess
        to = os.environ["RIG_TEST_SWITCH_TO"]
        how = ["--picks", to] if to.startswith("{{") else [to]
        subprocess.run([sys.executable, os.environ["RIG_TEST_RIG"], "switch", *how, "--session", "abc"], check=True)
    with open(os.environ["RIG_TEST_ARGV"] + ".picks", "a") as f:
        f.write(json.dumps(os.environ.get("RIG_PICKS")) + "\\n")
    with open(os.environ["RIG_TEST_ARGV"] + ".switched", "a") as f:
        f.write(json.dumps(os.environ.get("RIG_SWITCHED")) + "\\n")
    with open(os.environ["RIG_TEST_ARGV"] + ".launched", "a") as f:
        f.write(json.dumps(os.environ.get("RIG_LAUNCHED")) + "\\n")
    with open(os.environ["RIG_TEST_ARGV"] + ".live", "a") as f:
        f.write(json.dumps(os.environ.get("RIG_LIVE")) + "\\n")
    sys.exit(int(os.environ.get("RIG_TEST_EXIT", "0")))
    ''')


# The PATH outside tests, less any folder holding a grok or a codex, so only a test's stand-in for either is found.
WITHOUT_TOOLS = os.pathsep.join(d for d in os.environ["PATH"].split(os.pathsep)
                                if not (Path(d) / "grok").exists() and not (Path(d) / "codex").exists())


def load_rig():
    loader = importlib.machinery.SourceFileLoader("rig", str(RIG))
    spec = importlib.util.spec_from_loader("rig", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class RigCase(unittest.TestCase):
    """Runs scripts/rig against a temporary HOME with a fake claude on PATH."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "home"
        self.home.mkdir()
        self.bin = Path(self._tmp.name) / "bin"
        self.bin.mkdir()
        self.argv_log = Path(self._tmp.name) / "claude-argv.jsonl"
        fake = self.bin / "claude"
        fake.write_text(FAKE_CLAUDE.format(python=sys.executable))
        fake.chmod(0o755)
        self.env = {
            "HOME": str(self.home),
            "PATH": f"{self.bin}{os.pathsep}{WITHOUT_TOOLS}",
            "RIG_TEST_ARGV": str(self.argv_log),
            "TERM": "xterm-256color",
            "TEXTUAL_ANIMATIONS": "none",
        }

    def tearDown(self):
        self._tmp.cleanup()

    def rig(self, *args: str, cwd: Path | None = None, env: dict | None = None, input: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(RIG), *args], capture_output=True, text=True,
                              env={**self.env, **(env or {})}, cwd=cwd or self.home,
                              input=input, stdin=None if input is not None else subprocess.DEVNULL)

    def rig_tty(self, *args: str, answers: str = "", keys: list[str] = (), cwd: Path | None = None,
                script: Path = RIG, colors: bool = False) -> tuple[int, str]:
        """Run rig with a terminal on stdin and stderr, typing the answers, or pressing the keys once a
        full-screen app is drawing; returns (status, terminal text), its colors taken out unless `colors`."""
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 110, 0, 0))
        proc = subprocess.Popen([sys.executable, str(script), *args], stdin=slave, stderr=slave,
                                stdout=slave, env=self.env, cwd=cwd or self.home)
        os.close(slave)
        os.write(master, answers.encode())
        pending = [KEYS[key] for key in keys]
        output = b""
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            ready, _, _ = select.select([master], [], [], 0.3)
            if pending and not ready and ALT_SCREEN in output:
                os.write(master, pending.pop(0))
                continue
            if ready:
                try:
                    chunk = os.read(master, 4096)
                except OSError:
                    break
                if not chunk:
                    break
                output += chunk
            elif proc.poll() is not None:
                break
        status = proc.wait(timeout=5)
        os.close(master)
        text = output.decode(errors="replace").replace("\r\n", "\n")
        return status, text if colors else SGR.sub("", text)

    def claude_calls(self) -> list[list[str]]:
        if not self.argv_log.exists():
            return []
        return [json.loads(line) for line in self.argv_log.read_text().splitlines()]

    def auto_mode_server(self) -> str | None:
        """CLAUDE_CODE_AUTO_MODE_SERVER as the one claude launch saw it."""
        values = Path(f"{self.argv_log}.auto-mode").read_text().splitlines()
        self.assertEqual(len(values), 1, values)
        return json.loads(values[0])

    def write_rigs(self, text: str) -> None:
        path = self.home / ".rig" / "rigs.yml"
        path.parent.mkdir(exist_ok=True)
        path.write_text(textwrap.dedent(text))

    def write_installed(self, *ids: str, project: dict[str, Path] | None = None) -> None:
        plugins = {i: [{"scope": "user", "installPath": "/x"}] for i in ids}
        for plugin_id, folder in (project or {}).items():
            plugins.setdefault(plugin_id, []).append({"scope": "project", "projectPath": str(folder)})
        path = self.home / ".claude" / "plugins" / "installed_plugins.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": 2, "plugins": plugins}))

    def write_settings(self, folder: Path, enabled: dict[str, bool]) -> None:
        path = folder / ".claude" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"enabledPlugins": enabled}, indent=2))

    def write_wrapper(self, target: Path):
        wrapper = self.home / ".local" / "bin" / "rig"
        wrapper.parent.mkdir(parents=True, exist_ok=True)
        wrapper.write_text(f'#!/bin/sh\nexec uv run --quiet --script "{target}" "$@"\n')
        wrapper.chmod(0o755)

    def launched(self) -> tuple[dict, list[str]]:
        """The settings overlay and the remaining arguments of the one claude launch."""
        calls = [c for c in self.claude_calls() if c[:1] == ["--settings"]]
        self.assertEqual(len(calls), 1, self.claude_calls())
        return json.loads(calls[0][1]), calls[0][2:]


BASIC_RIGS = """\
    rigs:
      base:
        plugins: [a@m, b@m]
      web:
        plugins: [c@n]
    """


class Rigs(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n", "d@n")

    def test_def_01_reads_rigs_from_user_file(self):
        self.assertEqual(self.rig("-p", "hi").returncode, 0)
        enabled = self.launched()[0]["enabledPlugins"]
        self.assertTrue(enabled["a@m"] and enabled["b@m"])

    def enabled_sets(self) -> list[set[str]]:
        return [{k for k, v in json.loads(c[1])["enabledPlugins"].items() if v}
                for c in self.claude_calls() if c[:1] == ["--settings"]]

    def test_compose_01_base_loads_with_the_named_rig(self):
        self.rig("use", "web", "-p", "hi")
        self.assertEqual(self.enabled_sets(), [{"a@m", "b@m", "c@n"}])

    def test_compose_02_several_rigs_by_spaces_commas_or_quotes(self):
        self.write_rigs(BASIC_RIGS.rstrip(" ") + "      tools:\n        plugins: [d@n]\n")
        for names in (["web", "tools"], ["web,tools"], ["web tools"], ["web, tools"]):
            self.rig("use", *names, "-p", "web")
        self.assertEqual(self.enabled_sets(), [{"a@m", "b@m", "c@n", "d@n"}] * 4)
        self.assertEqual({tuple(c[2:]) for c in self.claude_calls()}, {("-p", "web")})

    def test_compose_05_full_loads_every_installed_plugin(self):
        result = self.rig("use", "full", "-p", "hi")
        self.assertEqual(self.enabled_sets(), [{"a@m", "b@m", "c@n", "d@n"}])
        self.assertIn("rig: all 4 plugins", result.stderr)

    def test_def_02_rig_definitions_out_of_shape_refused(self):
        cases = {
            "rigs:\n  base: {plugins: []}\n  none: {plugins: []}\n": "defines a rig named none",
            "default: [web]\nrigs:\n  base: {plugins: []}\n": "include web, which",
            "rigs:\n  base: {plugins: []}\n  web: {extends: base, plugins: []}\n": "Take out anything else, such as `extends`",
            "rigs:\n  base: {plugins: [], sandbox: true}\n": "a rig holds only `plugins`",
            "rigs:\n  base: {plugins: []}\n  full: {plugins: []}\n": "defines a rig named full",
            "rigs:\n  core: {plugins: []}\n": "defines no rig named base",
        }
        for text, message in cases.items():
            self.write_rigs(text)
            result = self.rig("-p", "hi")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_claude_01_launch_settings_name_only_the_rig(self):
        self.write_settings(self.home, {"d@n": False})
        self.rig("-p", "hi")
        self.assertEqual(self.launched()[0]["enabledPlugins"], {"a@m": True, "b@m": True})

    def test_claude_01_project_settings_left_to_the_project(self):
        project = self.home / "src" / "proj"
        project.mkdir(parents=True)
        self.write_settings(project, {"p@n": True})
        self.rig("-p", "hi", cwd=project)
        self.assertNotIn("p@n", self.launched()[0]["enabledPlugins"])
        self.assertIn('"p@n": true', (project / ".claude" / "settings.json").read_text())

    def project_off(self, name: str = "settings.json") -> Path:
        """A project whose settings file of that name sets the base rig's b@m to false."""
        project = self.home / "src" / "proj"
        path = project / ".claude" / name
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"enabledPlugins": {"b@m": False}}))
        return project

    def test_claude_01_project_off_keeps_a_rig_plugin_out(self):
        project = self.project_off()
        for cwd in (project, project / "sub"):
            cwd.mkdir(exist_ok=True)
            result = self.rig("-p", "hi", cwd=cwd)
            self.assertIn("\nleft off by ~/src/proj/.claude/settings.json: b@m\n", result.stderr)
        self.assertEqual(self.enabled_sets(), [{"a@m"}] * 2)
        self.assertNotIn("b@m", self.launched_overlays()[0]["enabledPlugins"])

    def test_claude_01_project_local_off_keeps_a_rig_plugin_out(self):
        self.rig("-p", "hi", cwd=self.project_off("settings.local.json"))
        self.assertEqual(self.launched()[0]["enabledPlugins"], {"a@m": True})

    def test_claude_01_user_off_does_not_keep_a_rig_plugin_out(self):
        self.write_settings(self.home, {"b@m": False})
        result = self.rig("-p", "hi")
        self.assertEqual(self.launched()[0]["enabledPlugins"], {"a@m": True, "b@m": True})
        self.assertNotIn("left off", result.stderr)

    def launched_overlays(self) -> list[dict]:
        return [json.loads(c[1]) for c in self.claude_calls() if c[:1] == ["--settings"]]

    def test_claude_02_user_settings_plugins_turned_off(self):
        path = self.home / ".claude" / "settings.json"
        path.write_text('{\n  "enabledPlugins": {\n    "a@m": true,\n\n    "d@n": true,\n    "e@n": false\n  },\n'
                        '  "model": "opus"\n}\n')
        result = self.rig("-p", "hi")
        self.assertIn("turned off in ~/.claude/settings.json: d@n\n", result.stderr)
        self.assertEqual(path.read_text(), '{\n  "enabledPlugins": {\n    "a@m": false,\n\n    "d@n": false,\n'
                                           '    "e@n": false\n  },\n  "model": "opus"\n}\n')
        self.assertNotIn("turned off", self.rig("-p", "hi").stderr)

    def test_compose_03_use_launches_named_rig(self):
        result = self.rig("use", "web", "-p", "hi")
        self.assertIn("rig: base + web, 3 plugins", result.stderr)
        self.assertEqual(self.launched()[1], ["-p", "hi"])

    def test_compose_09_use_unknown_rig(self):
        result = self.rig("use", "nope")
        self.assertIn("no rig named nope. Rigs: base, web, full", result.stderr)
        for args in ([], ["-p", "hi"]):
            result = self.rig("use", *args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("use takes one or more rig names", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_compose_04_launch_naming_no_rig_uses_default(self):
        result = self.rig("claude")
        self.assertIn("rig: base, 2 plugins", result.stderr)
        self.assertEqual(self.launched()[1], [])

    def test_compose_04_default_rigs_added_to_base(self):
        self.write_rigs("default: [web]\n" + textwrap.dedent(BASIC_RIGS))
        result = self.rig("-p", "hi")
        self.assertIn("rig: base + web, 3 plugins", result.stderr)

    def test_tool_02_rig_claude_runs_rig_commands(self):
        self.assertTrue(self.rig("claude", "list").stdout.startswith("base (every launch)"))
        self.assertEqual(self.claude_calls(), [])

    def test_tool_02_rig_claude_launches_with_arguments(self):
        self.rig("claude", "-p", "hi")
        self.assertEqual(self.launched()[1], ["-p", "hi"])

    def test_list_01_list(self):
        result = self.rig("list")
        self.assertEqual(result.stdout, textwrap.dedent("""\
            base (every launch)
              plugins: a@m, b@m
            web
              plugins: c@n
            full
              plugins: every installed plugin
            """))

    def test_list_02_list_json(self):
        self.write_rigs("default: [web]\n" + textwrap.dedent(BASIC_RIGS))
        listed = json.loads(self.rig("list", "--json").stdout)
        self.assertEqual(listed["default"], ["web"])
        self.assertEqual([(r["name"], r["built_in"], r["default"]) for r in listed["rigs"]],
                         [("base", True, False), ("web", False, True), ("full", True, False)])
        self.assertEqual(listed["rigs"][2]["plugins"], ["a@m", "b@m", "c@n", "d@n"])

    def test_list_03_list_graph(self):
        self.write_rigs("default: [web]\n" + textwrap.dedent(BASIC_RIGS))
        self.assertEqual(self.rig("list", "--graph").stdout, textwrap.dedent("""\
            plugin  base  ★web
            a@m      ●     ·
            b@m      ●     ·
            c@n      ·     ●
            d@n      ·     ·
            """))

    def test_compose_08_none_refused_headless_and_alongside_other_rigs(self):
        result = self.rig("use", "none", "-p", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("needs someone at a terminal to confirm it", result.stderr)
        status, output = self.rig_tty("use", "none", "web", answers="y\n")
        self.assertNotEqual(status, 0)
        self.assertIn("none launches Claude Code with no plugins, so it goes alone", output)
        self.assertEqual(self.claude_calls(), [])

    def test_compose_07_none_launches_once_confirmed(self):
        self.write_settings(self.home / "proj", {"p@n": True})
        status, output = self.rig_tty("use", "none", answers="n\n")
        self.assertNotEqual(status, 0)
        self.assertIn("Launch with no plugins? [y/N]", output)
        self.assertEqual(self.claude_calls(), [])
        status, output = self.rig_tty("use", "none", "--sandbox", answers="y\n", cwd=self.home / "proj")
        self.assertEqual(status, 0, output)
        self.assertIn("rig: none, no plugins", output)
        settings, rest = self.launched()
        self.assertEqual(settings["enabledPlugins"], dict.fromkeys(["a@m", "b@m", "c@n", "d@n", "p@n"], False))
        self.assertTrue(settings["sandbox"]["enabled"])
        self.assertEqual(rest, [])

    def test_install_02_missing_plugin_refused_headless(self):
        self.write_installed("a@m")
        result = self.rig("-p", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("b@m", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_install_01_missing_plugin_installed_on_launch(self):
        self.write_installed("a@m")
        status, output = self.rig_tty("--select", keys=["g"])
        self.assertEqual(status, 0, output)
        self.assertIn("installs at launch: b@m", output)
        self.assertEqual(self.claude_calls()[0], ["plugin", "install", "b@m"])
        self.assertEqual(self.claude_calls()[1][0], "--settings")

    def test_install_01_launch_05_missing_plugin_installed_without_the_picker(self):
        self.write_installed("a@m")
        status, output = self.rig_tty("claude")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertEqual(self.claude_calls()[0], ["plugin", "install", "b@m"])
        self.assertEqual(self.claude_calls()[1][0], "--settings")

    def test_install_01_missing_plugin_refused_on_cancel(self):
        self.write_installed("a@m")
        status, output = self.rig_tty("--select", keys=["c"])
        self.assertNotEqual(status, 0)
        self.assertIn("launch cancelled", output)
        self.assertEqual(self.claude_calls(), [])

    def test_install_01_project_scope_install_counts(self):
        project = self.home / "proj"
        project.mkdir()
        self.write_installed("a@m", project={"b@m": project})
        self.assertEqual(self.rig("-p", "hi", cwd=project).returncode, 0)


RULE_RIGS = """\
    rigs:
      base:
        plugins: [core@tools]
      work:
        plugins: [deploy@acme]
        rules:
          - path: ~/src/acme/
      infra:
        plugins: [terraform@tools]
        rules:
          - path: "*infra*/"
          - exists: ["**/*.tf"]
      spec:
        plugins: [spec-kit@tools]
        rules:
          - exists: SPEC.md
      both:
        plugins: [release@acme]
        rules:
          - path: ~/src/acme/
            exists: [Makefile]
    """


class Rules(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs(RULE_RIGS)
        self.write_installed("core@tools", "deploy@acme", "terraform@tools", "spec-kit@tools", "release@acme")

    def folder(self, *parts: str) -> Path:
        path = self.home.joinpath(*parts)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def repo(self, *parts: str) -> Path:
        path = self.folder(*parts)
        subprocess.run(["git", "init", "-q"], cwd=path, check=True)
        return path

    def rigs_at(self, cwd: Path) -> str:
        result = self.rig("-p", "hi", cwd=cwd)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stderr.splitlines()[0]

    def test_rule_01_matching_rule_makes_a_default_rig(self):
        self.assertTrue(self.rigs_at(self.folder("src", "acme", "svc")).startswith("rig: base + work,"))
        self.assertTrue(self.rigs_at(self.folder("src", "github", "svc")).startswith("rig: base,"))

    def test_rule_01_rules_add_to_the_listed_defaults(self):
        self.write_rigs("default: [spec]\n" + textwrap.dedent(RULE_RIGS))
        self.assertTrue(self.rigs_at(self.folder("src", "acme")).startswith("rig: base + spec + work,"))

    def test_rule_01_a_rule_matches_only_when_each_condition_does(self):
        svc = self.repo("src", "acme", "svc")
        self.assertNotIn("both", self.rigs_at(svc))
        (svc / "Makefile").write_text("")
        self.assertIn("+ both", self.rigs_at(svc))
        other = self.repo("src", "other")
        (other / "Makefile").write_text("")
        self.assertNotIn("both", self.rigs_at(other))

    def test_rule_02_path_matching(self):
        rig = load_rig()
        home = Path.home().resolve()
        cases = [("~/src/acme/", home / "src" / "acme", True),
                 ("~/src/acme/", home / "src" / "acme" / "a" / "b", True),
                 ("~/src/acme/", home / "src" / "acme-old", False),
                 ("~/src/acme", home / "src" / "acme", True),
                 ("~/src/acme", home / "src" / "acme" / "a", False),
                 ("*infra*/", Path("/x/infrastructure/toolbox"), True),
                 ("*infra*/", Path("/x/Cloud-Infra"), True),
                 ("*infra*/", Path("/x/web/Infrastructure"), True),
                 ("*infra*/", Path("/x/shop/api"), False),
                 ("~/SRC/Acme/", home / "src" / "acme" / "a", True),
                 ("/x/*/api", Path("/x/a/api"), True),
                 ("/x/*/api", Path("/x/a/b/api"), False),
                 ("/x/**/api", Path("/x/a/b/api"), True)]
        for pattern, folder, expected in cases:
            with self.subTest(pattern=pattern, folder=folder):
                self.assertEqual(rig.path_matches(pattern, folder), expected)

    def test_rule_03_exists_matches_the_repository_from_its_root(self):
        repo = self.repo("src", "tf-svc")
        sub = self.folder("src", "tf-svc", "deep", "er")
        self.assertNotIn("infra", self.rigs_at(sub))
        (repo / "deploy").mkdir()
        (repo / "deploy" / "main.tf").write_text("")
        self.assertIn("+ infra", self.rigs_at(sub))
        (sub / "SPEC.md").write_text("")
        self.assertNotIn("spec", self.rigs_at(sub))
        (repo / "SPEC.md").write_text("")
        self.assertIn("+ spec", self.rigs_at(sub))

    def test_rule_03_ignored_files_dont_count(self):
        repo = self.repo("src", "app")
        (repo / ".gitignore").write_text("vendor/\n")
        self.folder("src", "app", "vendor")
        (repo / "vendor" / "x.tf").write_text("")
        self.assertNotIn("infra", self.rigs_at(repo))

    def test_rule_03_outside_a_repository_the_files_under_the_folder(self):
        folder = self.folder("scratch", "plain")
        self.folder("scratch", "plain", "a")
        (folder / "a" / "main.tf").write_text("")
        self.assertIn("+ infra", self.rigs_at(folder))

    def test_launch_02_names_the_rule_behind_each_default(self):
        repo = self.repo("src", "acme", "infrastructure", "toolbox")
        (repo / "SPEC.md").write_text("")
        stderr = self.rig("-p", "hi", cwd=repo).stderr
        self.assertIn("rig: base + infra + spec + work, 4 plugins\n"
                      "by rule: infra (path *infra*/), spec (exists SPEC.md), work (path ~/src/acme/)\n", stderr)

    def test_launch_02_named_rigs_skip_the_rules(self):
        result = self.rig("use", "spec", "-p", "hi", cwd=self.folder("src", "acme"))
        self.assertIn("rig: base + spec, 2 plugins\n", result.stderr)
        self.assertNotIn("by rule", result.stderr)

    def test_list_01_list_names_the_rule(self):
        out = self.rig("list", cwd=self.folder("src", "acme")).stdout
        self.assertIn("work (default here: path ~/src/acme/)\n", out)
        self.assertIn("\ninfra\n", out)

    def test_list_02_list_json_carries_rules(self):
        listed = json.loads(self.rig("list", "--json", cwd=self.folder("src", "acme")).stdout)
        self.assertEqual(listed["default"], ["work"])
        rigs = {r["name"]: r for r in listed["rigs"]}
        self.assertEqual(rigs["work"]["rules"], [{"path": "~/src/acme/"}])
        self.assertEqual(rigs["work"]["rule"], "path ~/src/acme/")
        self.assertEqual((rigs["infra"]["default"], rigs["infra"]["rule"]), (False, None))

    def test_list_03_graph_stars_the_defaults_here(self):
        head = self.rig("list", "--graph", cwd=self.folder("src", "acme")).stdout.splitlines()[0]
        self.assertIn("★work", head)
        self.assertNotIn("★infra", head)

    def test_def_02_rules_out_of_shape_refused(self):
        cases = {
            "rigs:\n  base: {plugins: [], rules: [{path: x/}]}\n": "rig base in",
            "rigs:\n  base: {plugins: []}\n  web: {rules: [{branch: main}]}\n": "gives path, exists, or both",
            "rigs:\n  base: {plugins: []}\n  web: {rules: [{}]}\n": "gives path, exists, or both",
            "rigs:\n  base: {plugins: []}\n  web: {rules: {path: x/}}\n": "rules should be a list",
            "rigs:\n  base: {plugins: []}\n  web: {rules: [{exists: []}]}\n": "exists should be a glob",
            "rigs:\n  base: {plugins: []}\n  web: {rules: [{path: [a, b]}]}\n": "path should be one pattern",
        }
        for text, message in cases.items():
            with self.subTest(text=text):
                self.write_rigs(text)
                result = self.rig("-p", "hi")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
        self.assertEqual(self.claude_calls(), [])


class Launch(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n")

    def test_launch_01_args_pass_unchanged(self):
        args = ["--model", "haiku", "-c", "fix the bug", "--", "-x"]
        self.rig(*args)
        self.assertEqual(self.launched()[1], args)

    def test_launch_02_prints_rig_before_claude(self):
        result = self.rig("-p", "hi")
        self.assertTrue(result.stderr.startswith("rig: base"))

    def test_launch_03_a_word_neither_command_is_refused(self):
        result = self.rig("web", "-p")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown command web. See rig --help; to launch that rig: rig use web", result.stderr)
        result = self.rig("lsit")
        self.assertIn("to start a session with it as the prompt: rig -- lsit", result.stderr)
        self.assertEqual(self.claude_calls(), [])
        self.rig("-p", "--", "hi")
        self.assertEqual(self.launched()[1], ["-p", "--", "hi"])

    def test_launch_03_a_named_tool_takes_a_word_as_the_prompt(self):
        result = self.rig("claude", "web")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.claude_calls()[-1][-1], "web")

    def test_tool_04_an_option_neither_takes_is_refused(self):
        for args in (["--graph"], ["-p", "--nope=1", "hi"], ["use", "web", "--graph"]):
            result = self.rig(*args)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown option", result.stderr)
        self.assertIn("For the graph: rig list --graph.", self.rig("--graph").stderr)
        self.assertEqual(self.claude_calls(), [])
        self.rig("claude", "-p", "--", "--graph")
        self.assertEqual(self.launched()[1], ["-p", "--", "--graph"])

    def test_claude_05_launch_refuses_second_settings_flag(self):
        for flag in (["--settings", "{}"], ["--settings={}"]):
            result = self.rig(*flag)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("a second --settings replaces the first", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_no_rigs_file_refused(self):
        (self.home / ".rig" / "rigs.yml").unlink()
        result = self.rig("-p", "hi")
        self.assertIn("run `rig setup`", result.stderr)


class Switch(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n")
        self.env["RIG_TEST_RIG"] = str(RIG)

    def launches(self) -> list[tuple[set[str], list[str]]]:
        """(enabled plugins, remaining arguments) for each claude launch, in order."""
        return [({p for p, on in json.loads(c[1])["enabledPlugins"].items() if on}, c[2:])
                for c in self.claude_calls() if c[:1] == ["--settings"]]

    def test_switch_02_exit_relaunches_the_conversation_with_the_new_rig(self):
        self.env["RIG_TEST_SWITCH_TO"] = "web"
        status, output = self.rig_tty("claude", "--sandbox", "fix the bug")
        self.assertEqual(status, 0, output)
        self.assertIn("rig: relaunching this conversation with base + web", output)
        (first, first_args), (second, second_args) = self.launches()
        self.assertEqual((first, first_args), ({"a@m", "b@m"}, ["fix the bug"]))
        self.assertEqual((second, second_args), ({"a@m", "b@m", "c@n"}, ["--resume", "abc"]))
        switched = [json.loads(line) for line in Path(f"{self.argv_log}.switched").read_text().splitlines()]
        self.assertEqual(switched, ["", "base + web"])
        launched = [json.loads(line) for line in Path(f"{self.argv_log}.launched").read_text().splitlines()]
        self.assertEqual(launched, ["base", ""])
        self.assertIn("sandbox", json.loads(self.claude_calls()[1][1]))
        self.assertEqual(list((self.home / ".rig" / "switch").iterdir()), [])

    def test_switch_06_relaunch_keeps_the_options_passed_through(self):
        self.env["RIG_TEST_SWITCH_TO"] = "web"
        mod = self.home / "mod"
        status, output = self.rig_tty("claude", "--model", "opus", "fix the bug", "--plugin-dir", str(mod),
                                      "--add-dir", "x", "y", "-c")
        self.assertEqual(status, 0, output)
        (_, first_args), (_, second_args) = self.launches()
        self.assertEqual(first_args, ["--model", "opus", "fix the bug", "--plugin-dir", str(mod), "--add-dir", "x", "y", "-c"])
        self.assertEqual(second_args, ["--model", "opus", "--plugin-dir", str(mod), "--add-dir", "x", "y", "--resume", "abc"])

    def test_switch_06_carried_arguments(self):
        rig = load_rig()
        rig._CLAUDE_HELP["claude"] = (set(), {"--plugin-dir": rig.VALUE, "--add-dir": rig.VALUES, "-d": rig.OPTIONAL,
                                              "--debug": rig.OPTIONAL, "-r": rig.OPTIONAL, "--resume": rig.OPTIONAL,
                                              "--session-id": rig.VALUE, "-w": rig.OPTIONAL, "--bare": rig.FLAG})
        self.assertEqual(rig.carried_args(["--plugin-dir=/m", "--debug", "hooks", "go", "--bare"]),
                         ["--plugin-dir=/m", "--debug", "hooks", "--bare"])
        self.assertEqual(rig.carried_args(["-d", "--add-dir", "a", "b", "--plugin-dir", "-weird", "--", "--bare"]),
                         ["-d", "--add-dir", "a", "b", "--plugin-dir", "-weird"])
        relaunch = ["--plugin-dir", "/m", "--resume", "abc"]
        self.assertEqual(rig.carried_args(relaunch), ["--plugin-dir", "/m"])
        self.assertEqual(rig.carried_args(["--session-id", "u", "-w", "tree", "-r", "--bare"]), ["--bare"])

    def test_launch_06_exits_with_claudes_status(self):
        self.env["RIG_TEST_EXIT"] = "3"
        status, output = self.rig_tty("claude")
        self.assertEqual(status, 3, output)
        self.assertEqual(len(self.launches()), 1)

    def test_switch_03_session_rig_did_not_launch_refused(self):
        result = self.rig("switch", "web", "--session", "abc")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rig use web --resume abc", result.stderr)

    def test_switch_04_unknown_rig_refused(self):
        result = self.rig("switch", "nope", "--session", "abc", env={"RIG_SWITCH_FILE": str(self.home / "s.yml")})
        self.assertIn("no rig named nope. Rigs: base, web, full", result.stderr)
        self.assertFalse((self.home / "s.yml").exists())

    def test_switch_05_state_is_what_the_pane_draws(self):
        picks = {"added": ["c@n"], "removed": [], "pins": {}}
        result = self.rig("switch", "--state", env={"RIG_CURRENT": "base", "RIG_PICKS": json.dumps(picks),
                                                    "RIG_SWITCH_FILE": str(self.home / "s.yml")})
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(result.stdout)
        self.assertTrue(state["launched"])
        self.assertEqual([(r["name"], r["built_in"], r["plugins"]) for r in state["rigs"]],
                         [("base", True, ["a@m", "b@m"]), ("web", False, ["c@n"]), ("full", True, ["a@m", "b@m", "c@n"])])
        self.assertEqual(state["installed"], ["a@m", "b@m", "c@n"])
        self.assertEqual(state["current"], {"rigs": [], "added": ["c@n"], "removed": [], "pins": {}})
        self.assertEqual((state["pins"], state["here"]), ([], []))

    def test_switch_05_state_names_the_pins_the_session_is_in_or_above(self):
        checkouts = {}
        for name in ("b", "x"):
            checkouts[name] = self.home / "src" / name
            (checkouts[name] / ".claude-plugin").mkdir(parents=True)
            (checkouts[name] / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
            self.rig("pin", str(checkouts[name]))
        here = lambda cwd: json.loads(self.rig("switch", "--state", cwd=cwd).stdout)["here"]
        self.assertEqual(here(checkouts["b"]), [str(checkouts["b"].resolve())])
        self.assertEqual(sorted(here(self.home / "src")), sorted(str(c.resolve()) for c in checkouts.values()))
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        self.assertEqual(here(elsewhere), [])

    def test_switch_01_naming_the_rigs_the_session_runs_says_so_and_records_nothing(self):
        request = self.home / "s.yml"
        picks = {"added": ["x@n"], "removed": [], "pins": {}}
        result = self.rig("switch", "web", "--session", "abc",
                          env={"RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "web", "RIG_PICKS": json.dumps(picks)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "rig: this session already uses base + web.\n")
        self.assertFalse(request.exists())

    def test_switch_05_state_outside_a_rig_launch(self):
        state = json.loads(self.rig("switch", "--state").stdout)
        self.assertFalse(state["launched"])

    def test_switch_05_pane_picks_recorded(self):
        request = self.home / "s.yml"
        picks = {"rigs": ["web"], "added": [], "removed": ["b@m"], "pins": {}}
        result = self.rig("switch", "--picks", json.dumps(picks), "--session", "abc",
                          env={"RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "base"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("relaunching this conversation with base + web - b@m", result.stdout)
        import yaml
        self.assertEqual(yaml.safe_load(request.read_text()),
                         {"rigs": ["web"], "added": [], "removed": ["b@m"], "pins": {}, "session": "abc"})

    def test_switch_05_pane_picks_unknown_rig_refused(self):
        picks = {"rigs": ["nope"], "added": [], "removed": [], "pins": {}}
        result = self.rig("switch", "--picks", json.dumps(picks), "--session", "abc",
                          env={"RIG_SWITCH_FILE": str(self.home / "s.yml")})
        self.assertIn("no rig named nope", result.stderr)
        self.assertFalse((self.home / "s.yml").exists())

    def test_switch_02_pane_picks_relaunch_without_asking(self):
        self.env["RIG_TEST_SWITCH_TO"] = json.dumps({"rigs": [], "added": ["c@n"], "removed": ["a@m"], "pins": {}})
        status, output = self.rig_tty("claude")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertIn("switching to base + c@n - a@m", output)
        (_, _), (second, second_args) = self.launches()
        self.assertEqual((second, second_args[:2]), ({"b@m", "c@n"}, ["--resume", "abc"]))
        seen = [json.loads(line) for line in Path(f"{self.argv_log}.picks").read_text().splitlines()]
        self.assertEqual(json.loads(seen[1]), {"added": ["c@n"], "removed": ["a@m"], "pins": {}})

    def test_switch_01_records_several_rigs(self):
        request = self.home / "s.yml"
        result = self.rig("switch", "web", "full", "--session", "abc", env={"RIG_SWITCH_FILE": str(request)})
        self.assertIn("with base + web + full", result.stdout)
        import yaml
        self.assertEqual(yaml.safe_load(request.read_text())["rigs"], ["web", "full"])

    def test_switch_01_records_the_rig_and_session(self):
        request = self.home / "s.yml"
        result = self.rig("switch", "web", "--session", "abc",
                          env={"RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "base"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("rig: relaunching this conversation with base + web.", result.stdout)
        import yaml
        self.assertEqual(yaml.safe_load(request.read_text()), {"rigs": ["web"], "session": "abc"})

    def test_switch_07_grok_prompt_blocks_and_records(self):
        request = self.home / "s.yml"
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "/rig web", "sessionId": "abc"}),
                          env={"RIG_TOOL": "grok", "RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "base"})
        self.assertEqual(result.returncode, 0, result.stderr)
        decision = json.loads(result.stdout)
        self.assertEqual(decision["decision"], "block")
        self.assertIn("relaunching this conversation with base + web", decision["reason"])
        self.assertNotIn("/quit", decision["reason"])
        import yaml
        self.assertEqual(yaml.safe_load(request.read_text()), {"rigs": ["web"], "session": "abc"})

    def test_switch_07_leaves_other_prompts_and_claude_alone(self):
        request = self.home / "s.yml"
        env = {"RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "base"}
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "/rig web", "sessionId": "abc"}), env=env)
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertFalse(request.exists())
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "ping", "sessionId": "abc"}),
                          env={**env, "RIG_TOOL": "grok"})
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertFalse(request.exists())

    def test_switch_07_refuses_without_a_launch(self):
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "/rig web", "sessionId": "abc"}),
                          env={"RIG_TOOL": "grok"})
        self.assertEqual(result.returncode, 0, result.stderr)
        reason = json.loads(result.stdout)["reason"]
        self.assertIn("Exit Grok Build", reason)
        self.assertIn("grok use web --resume abc", reason)

    def test_switch_07_already_uses_blocks_without_recording(self):
        request = self.home / "s.yml"
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "/rig web", "sessionId": "abc"}),
                          env={"RIG_TOOL": "grok", "RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "web"})
        reason = json.loads(result.stdout)["reason"]
        self.assertIn("already uses base + web", reason)
        self.assertNotIn("Quit Grok", reason)
        self.assertFalse(request.exists())

    def test_switch_09_bare_rig_records_a_pick(self):
        request = self.home / "s.yml"
        result = self.rig("grok-prompt", input=json.dumps({"prompt": "/rig", "sessionId": "abc"}),
                          env={"RIG_TOOL": "grok", "RIG_SWITCH_FILE": str(request), "RIG_CURRENT": "web"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("choosing rigs for this conversation", json.loads(result.stdout)["reason"])
        self.assertNotIn("/quit", json.loads(result.stdout)["reason"])
        import yaml
        self.assertEqual(yaml.safe_load(request.read_text()), {"session": "abc", "pick": True})

    def test_switch_03_grok_names_grok_use(self):
        result = self.rig("switch", "web", "--session", "abc", env={"RIG_TOOL": "grok"})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("grok use web --resume abc", result.stderr)
        self.assertNotIn("rig use web", result.stderr)


class Help(RigCase):
    def test_shell_07_help_prints_usage_and_exits_zero(self):
        for flag in ("--help", "-h", "help"):
            result = self.rig(flag)
            self.assertEqual(result.returncode, 0, flag)
            self.assertIn("usage: rig", result.stdout)

    def test_shell_07_version_matches_plugin_json(self):
        manifest = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
        result = self.rig("--version")
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout.strip(), rf"^rig {re.escape(manifest['version'])}(-dev(\.g[0-9a-f]{{7}}(\.dirty)?)?)?$")


class Shell(RigCase):
    def test_launch_03_a_rig_prefix_is_an_unknown_command(self):
        result = self.rig("rig", "list")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown command rig", result.stderr)

    def test_tool_03_claude_subcommand_passes_through_unchanged(self):
        result = self.rig("plugin", "list", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.claude_calls(), [["plugin", "list", "--json"]])
        self.assertEqual(result.stderr, "")

    def test_shell_03_plugin_pin_is_rigs(self):
        result = self.rig("plugin", "pin", "./nope/b")
        self.assertIn("does not exist", result.stderr)
        self.rig("plugins", "unpin", "nope")
        self.rig("plugin", "list")
        self.assertEqual(self.claude_calls(), [["plugin", "list"]])

    def test_tool_03_subcommand_alias(self):
        self.rig("plugins", "list")
        self.assertEqual(self.claude_calls(), [["plugins", "list"]])

    def test_shell_01_install_writes_wrapper_on_path(self):
        result = self.rig("install-cli")
        self.assertEqual(result.returncode, 0, result.stderr)
        wrapper = self.home / ".local" / "bin" / "rig"
        self.assertIn(f'"{RIG.resolve()}"', wrapper.read_text())
        self.assertTrue(os.access(wrapper, os.X_OK))
        self.assertIn("fpath=(~/.zsh/completions $fpath)", (self.home / ".zshrc").read_text())
        self.assertTrue((self.home / ".zsh" / "completions" / "_rig").read_text().startswith("#compdef rig"))

    def test_shell_01_install_is_idempotent(self):
        self.rig("install-cli")
        zshrc = (self.home / ".zshrc").read_text()
        result = self.rig("install-cli")
        self.assertIn("already installed", result.stdout)
        self.assertEqual((self.home / ".zshrc").read_text(), zshrc)

    def test_shell_01_fpath_goes_before_compinit(self):
        (self.home / ".zshrc").write_text("export FOO=1\nautoload -Uz compinit && compinit\n")
        self.rig("install-cli")
        lines = (self.home / ".zshrc").read_text().splitlines()
        self.assertLess(lines.index("fpath=(~/.zsh/completions $fpath)"),
                        lines.index("autoload -Uz compinit && compinit"))

    def test_shell_01_bashcompinit_is_not_compinit(self):
        (self.home / ".zshrc").write_text("autoload -U bashcompinit && bashcompinit\n")
        self.rig("install-cli")
        lines = (self.home / ".zshrc").read_text().splitlines()
        self.assertEqual(lines[1:3], ["fpath=(~/.zsh/completions $fpath)", "autoload -Uz compinit && compinit"])

    def test_tool_05_install_makes_claude_run_rig(self):
        self.rig("install-cli")
        self.assertIn('claude() { rig claude "$@" }', (self.home / ".zsh" / "rig.zsh").read_text())
        self.assertIn("source ~/.zsh/rig.zsh", (self.home / ".zshrc").read_text())
        found = subprocess.run(["zsh", "-ic", "whence -w claude"], capture_output=True, text=True,
                               env=self.env, stdin=subprocess.DEVNULL)
        self.assertIn("claude: function", found.stdout)

    def test_tool_05_leaves_another_claude_function_alone(self):
        other = self.home / "other.zsh"
        other.write_text("claude() { echo other }\n")
        (self.home / ".zshrc").write_text(f"source {other}\n")
        result = self.rig("install-cli")
        self.assertIn(f"claude is a shell function from {other}", result.stdout)
        self.assertFalse((self.home / ".zsh" / "rig.zsh").exists())

    def test_shell_08_install_refuses_without_uv(self):
        result = self.rig("install-cli", env={"PATH": str(self.bin)})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("uv is not on PATH", result.stderr)
        self.assertFalse((self.home / ".local" / "bin" / "rig").exists())

    def bootstrap(self, *args: str, tools: dict[str, str]) -> subprocess.CompletedProcess:
        """Run scripts/install.sh with only the system's folders and these stand-in tools on PATH, each logging its
        call. The stand-ins mean no test can install anything for real."""
        for name, body in tools.items():
            (self.bin / name).write_text(f'#!/bin/sh\necho {name} "$@" >> "{self.home}/calls"\n{body}\n')
            (self.bin / name).chmod(0o755)
        return subprocess.run(["/bin/bash", str(RIG.parent / "install.sh"), *args], capture_output=True, text=True,
                              env={**self.env, "PATH": f"{self.bin}:/usr/bin:/bin"}, cwd=self.home,
                              stdin=subprocess.DEVNULL)

    def stand_in_uv(self) -> Path:
        """A uv that runs the script `uv run --quiet --script` names, for an installer to copy into place."""
        uv = self.home / "stand-in-uv"
        uv.write_text(f'#!/bin/sh\nshift 3\nexec "{sys.executable}" "$@"\n')
        uv.chmod(0o755)
        return uv

    def calls(self) -> str:
        log = self.home / "calls"
        return log.read_text() if log.exists() else ""

    def rig_installed(self) -> bool:
        return (self.home / ".local" / "bin" / "rig").exists()

    def test_shell_09_no_uv_offers_the_installs_and_changes_nothing(self):
        result = self.bootstrap(tools={"curl": ""})
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("--uv astral", result.stdout)
        self.assertNotIn("--uv brew", result.stdout)
        result = self.bootstrap(tools={"curl": "", "brew": ""})
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertIn("--uv brew", result.stdout)
        self.assertEqual(self.calls(), "")
        self.assertFalse(self.rig_installed())

    def test_shell_09_homebrew_installs_uv_then_rig(self):
        result = self.bootstrap("--uv", "brew", tools={"brew": f'cp "{self.stand_in_uv()}" "{self.bin}/uv"'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), "brew install uv\n")
        self.assertTrue(self.rig_installed())

    def test_shell_09_uvs_own_installer_then_rig(self):
        installer = self.home / "installer"
        installer.write_text(f'mkdir -p "$UV_INSTALL_DIR"\ncp "{self.stand_in_uv()}" "$UV_INSTALL_DIR/uv"\n')
        result = self.bootstrap("--uv", "astral", tools={"curl": f'cp "{installer}" "$4"'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("https://astral.sh/uv/install.sh", self.calls())
        self.assertTrue((self.home / ".local" / "bin" / "uv").exists())
        self.assertTrue(self.rig_installed())

    def test_shell_09_a_failed_uv_install_leaves_rig_uninstalled(self):
        for how, tool in (("brew", "brew"), ("astral", "curl")):
            with self.subTest(how):
                self.assertNotEqual(self.bootstrap("--uv", how, tools={tool: "exit 1"}).returncode, 0)
                self.assertFalse(self.rig_installed())

    def test_shell_09_with_uv_on_path_installs_rig_at_once(self):
        result = self.bootstrap(tools={"uv": f'exec "{self.stand_in_uv()}" "$@"', "brew": "", "curl": ""})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("brew", self.calls())
        self.assertNotIn("curl", self.calls())
        self.assertTrue(self.rig_installed())

    def test_install_cli_takes_no_arguments(self):
        result = self.rig("install-cli", "--claude")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("install-cli takes no arguments", result.stderr)

    def test_shell_05_bare_rig_without_a_terminal_prints_usage(self):
        result = self.rig()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("usage: rig"))
        self.assertEqual(self.claude_calls(), [])

    def test_tool_02_rig_claude_passes_subcommands_through(self):
        self.rig("claude", "plugin", "list")
        self.assertEqual(self.claude_calls(), [["plugin", "list"]])

    def test_launch_18_hook_says_what_grok_or_codex_launched(self):
        live = "❗ b: loading the checkout you're in or above, so the session runs on the files it edits"
        for tool in ("grok", "codex"):
            result = self.rig("launched", env={"RIG_TOOL": tool, "RIG_LAUNCHED": "base + web", "RIG_LIVE": "b"})
            message = f"rig: launched base + web\n{live}"
            expected = {"systemMessage": message}
            if tool == "codex":
                expected["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": message}
            self.assertEqual(json.loads(result.stdout), expected)

    def test_launch_18_hook_leaves_claude_code_to_the_mod(self):
        for env in ({"RIG_TOOL": "claude", "RIG_LAUNCHED": "base"}, {"RIG_TOOL": "grok", "RIG_LAUNCHED": ""},
                    {"RIG_LAUNCHED": "base"},
                    {"RIG_TOOL": "claude", "RIG_SWITCHED": "base + web", "RIG_LAUNCHED": ""}):
            result = self.rig("launched", env=env)
            self.assertEqual((result.returncode, result.stdout), (0, ""), env)

    def test_switch_08_hook_names_what_the_session_switched_to(self):
        live = "❗ b: loading the checkout you're in or above, so the session runs on the files it edits"
        result = self.rig("launched", env={"RIG_TOOL": "grok", "RIG_SWITCHED": "base + web", "RIG_LIVE": "b"})
        self.assertEqual(json.loads(result.stdout), {"systemMessage": f"rig: switched to base + web\n{live}"})

    def test_shell_02_silent_without_wrapper(self):
        result = self.rig("freshness")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_shell_02_silent_when_wrapper_runs_this_copy(self):
        self.write_wrapper(RIG.resolve())
        self.assertEqual(self.rig("freshness").stdout, "")

    def test_shell_02_reports_wrapper_into_gone_install(self):
        self.write_wrapper(self.home / ".claude" / "plugins" / "cache" / "m" / "rig" / "0.0.1" / "scripts" / "rig")
        report = json.loads(self.rig("freshness").stdout)
        self.assertEqual(report["systemMessage"], "rig: /rig:install-rig  # cli is outdated")
        self.assertIn("is gone", report["hookSpecificOutput"]["additionalContext"])

    def test_shell_02_reports_wrapper_into_older_install(self):
        old = self.home / ".claude" / "plugins" / "cache" / "m" / "rig" / "0.0.1" / "scripts" / "rig"
        old.parent.mkdir(parents=True)
        old.write_text("")
        self.write_wrapper(old)
        report = json.loads(self.rig("freshness").stdout)
        self.assertIn("is an older install", report["hookSpecificOutput"]["additionalContext"])

    def test_shell_02_silent_for_a_dev_checkout(self):
        checkout = self.home / "src" / "rig" / "scripts" / "rig"
        checkout.parent.mkdir(parents=True)
        checkout.write_text("")
        self.write_wrapper(checkout)
        self.assertEqual(self.rig("freshness").stdout, "")


class Doctor(RigCase):
    """`rig doctor` against a new zsh in the throwaway HOME, with its ~/.local/bin first on PATH
    and no other rig on PATH."""

    def setUp(self):
        super().setUp()
        rest = [p for p in self.env["PATH"].split(os.pathsep) if not (Path(p) / "rig").exists()]
        self.env["PATH"] = os.pathsep.join([str(self.home / ".local" / "bin"), *rest])
        # CI images can ship group-writable system completion directories, which make a plain
        # compinit abort; -u keeps that machine detail out of the checks under test.
        (self.home / ".zshrc").write_text("autoload -Uz compinit && compinit -u\n")

    def plugin_build(self, version: str) -> Path:
        script = self.home / ".claude" / "plugins" / "cache" / "m" / "rig" / version / "scripts" / "rig"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text("")
        return script

    def install_rig_plugin(self, version: str) -> None:
        path = self.home / ".claude" / "plugins" / "installed_plugins.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        entry = {"scope": "user", "installPath": str(self.plugin_build(version).parent.parent)}
        path.write_text(json.dumps({"version": 2, "plugins": {"rig@m": [entry]}}))

    def test_doctor_01_to_03_pass_after_install(self):
        self.rig("install-cli")
        result = self.rig("doctor")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout, textwrap.dedent(f"""\
            rig shell setup:
              ✓ rig runs the checkout at {REPO}
              ✓ claude runs rig (~/.zsh/rig.zsh)
              ✓ zsh completes rig
              ✓ zsh completes claude as rig

            """))

    def test_doctor_01_wrapper_into_older_install(self):
        self.install_rig_plugin("0.0.2")
        self.write_wrapper(self.plugin_build("0.0.1"))
        result = self.rig("doctor")
        self.assertEqual(result.returncode, 1)
        self.assertIn("✗ rig runs ~/.claude/plugins/cache/m/rig/0.0.1/scripts/rig, not the installed "
                      "~/.claude/plugins/cache/m/rig/0.0.2/scripts/rig\n"
                      "      fix: run /rig:install-rig in Claude Code\n", result.stdout)

    def test_doctor_01_wrapper_into_gone_install(self):
        self.write_wrapper(self.home / ".claude" / "plugins" / "cache" / "m" / "rig" / "0.0.1" / "scripts" / "rig")
        self.assertIn("✗ rig runs ~/.claude/plugins/cache/m/rig/0.0.1/scripts/rig, which is gone",
                      self.rig("doctor").stdout)

    def test_doctor_01_installed_plugin_passes(self):
        self.install_rig_plugin("0.0.2")
        self.write_wrapper(self.plugin_build("0.0.2"))
        self.assertIn("✓ rig runs the installed plugin at ~/.claude/plugins/cache/m/rig/0.0.2",
                      self.rig("doctor").stdout)

    def test_doctor_01_no_rig_on_path(self):
        result = self.rig("doctor")
        self.assertIn("✗ a new zsh finds no rig on PATH\n      fix: run /rig:install-rig in Claude Code",
                      result.stdout)

    def test_doctor_02_another_claude_function(self):
        other = self.home / "other.zsh"
        other.write_text("claude() { echo other }\n")
        (self.home / ".zshrc").write_text(f"source {other}\n")
        self.rig("install-cli")
        result = self.rig("doctor")
        self.assertEqual(result.returncode, 1)
        self.assertIn("✗ claude is a shell function from ~/other.zsh\n"
                      "      fix: remove that claude function, then run /rig:install-rig in Claude Code\n",
                      result.stdout)

    def test_doctor_03_outdated_completion(self):
        self.rig("install-cli")
        (self.home / ".zsh" / "completions" / "_rig").write_text("#compdef rig\n")
        self.assertIn("✗ ~/.zsh/completions/_rig is out of date", self.rig("doctor").stdout)

    def test_doctor_03_fpath_after_compinit(self):
        self.rig("install-cli")
        zshrc = self.home / ".zshrc"
        lines = zshrc.read_text().splitlines()
        lines.remove("fpath=(~/.zsh/completions $fpath)")
        zshrc.write_text("\n".join(lines + ["fpath=(~/.zsh/completions $fpath)"]) + "\n")
        self.assertIn("✗ compinit didn't register rig's completion\n"
                      "      fix: put `fpath=(~/.zsh/completions $fpath)` before compinit in ~/.zshrc\n",
                      self.rig("doctor").stdout)

    def test_doctor_03_compinit_reads_a_dump_from_before_rig(self):
        (self.home / ".zshrc").write_text("fpath=(~/.zsh/completions $fpath)\nautoload -Uz compinit && compinit -C\n")
        subprocess.run(["zsh", "-ic", "true"], env=self.env, stdin=subprocess.DEVNULL, capture_output=True)
        self.rig("install-cli")
        self.assertIn("✗ compinit didn't register rig's completion\n"
                      "      fix: rm ~/.zcompdump*, then open a new shell; compinit read a dump from before "
                      "rig's completion\n", self.rig("doctor").stdout)
        for dump in self.home.glob(".zcompdump*"):
            dump.unlink()
        self.assertIn("✓ zsh completes rig", self.rig("doctor").stdout)

    def test_doctor_03_install_under_group_writable_umask_passes(self):
        old = os.umask(0o002)
        try:
            self.rig("install-cli")
        finally:
            os.umask(old)
        for folder in (self.home / ".zsh", self.home / ".zsh" / "completions"):
            self.assertEqual(folder.stat().st_mode & 0o777, 0o755)
        self.assertIn("✓ zsh completes rig", self.rig("doctor").stdout)

    def test_doctor_03_claude_not_completed_as_rig(self):
        self.assertIn("✗ zsh doesn't complete claude as rig", self.rig("doctor").stdout)

    def test_doctor_05_runs_claude_doctor_after_its_checks(self):
        result = self.rig("doctor")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.claude_calls(), [["doctor"]])


class Pins(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n", "x@n")
        self.ckout = self.checkout("b")
        self.away = self.home / "work"
        self.away.mkdir()

    def rig(self, *args: str, cwd: Path | None = None, env: dict | None = None) -> subprocess.CompletedProcess:
        """Run from a folder beside the checkouts, since one above them skips their pins (PIN-07)."""
        return super().rig(*args, cwd=cwd or self.away, env=env)

    def rig_tty(self, *args: str, cwd: Path | None = None, **more) -> tuple[int, str]:
        return super().rig_tty(*args, cwd=cwd or self.away, **more)

    def checkout(self, name: str, folder: str | None = None) -> Path:
        path = self.home / "src" / (folder or name)
        (path / ".claude-plugin").mkdir(parents=True)
        (path / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
        return path

    def pins(self) -> list[dict]:
        import yaml
        return yaml.safe_load((self.home / ".rig" / "pins.yml").read_text())

    def test_pin_01_records_pin_for_the_plugin(self):
        result = self.rig("pin", str(self.ckout))
        self.assertEqual(result.returncode, 0, result.stderr)
        [pin] = self.pins()
        self.assertEqual((pin["plugin"], pin["path"]), ("b", str(self.ckout.resolve())))

    def test_pin_01_same_plugin_twice_refused(self):
        self.rig("pin", str(self.ckout))
        other = self.checkout("b", "b-fork")
        result = self.rig("pin", str(other))
        self.assertIn("b is already pinned", result.stderr)

    def test_pin_02_name_resolves_to_marketplace_clone(self):
        clones = self.market_clones("widget")
        no_clones = self.rig("pin", "widget")
        self.assertIn("nor a pin shows where your github.com clones live", no_clones.stderr)
        self.write_rigs(BASIC_RIGS.rstrip(" ") + f"    clones:\n      github.com: {clones}\n")
        result = self.rig("pin", "widget")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.pins()[0]["path"], str((clones / "acme" / "widget").resolve()))
        self.assertEqual(self.rig("complete", "pinnable").stdout, "")

    def market_clones(self, *names: str) -> Path:
        """A marketplace listing each name from github.com/acme/<name>, each cloned under the folder returned."""
        clones = self.home / "src" / "github"
        for name in names:
            clone = clones / "acme" / name
            (clone / ".claude-plugin").mkdir(parents=True)
            (clone / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
            subprocess.run(["git", "init", "-q", str(clone)], check=True)
            subprocess.run(["git", "-C", str(clone), "remote", "add", "origin", f"git@github.com:acme/{name}.git"],
                           check=True)
        market = self.home / ".claude" / "plugins" / "marketplaces" / "acme"
        (market / ".claude-plugin").mkdir(parents=True)
        (market / ".claude-plugin" / "marketplace.json").write_text(json.dumps(
            {"plugins": [{"name": name, "source": {"source": "github", "repo": f"acme/{name}"}} for name in names]}))
        (self.home / ".claude" / "plugins" / "known_marketplaces.json").write_text(json.dumps(
            {"acme": {"installLocation": str(market), "source": {"source": "github", "repo": "acme/market"}}}))
        return clones

    def test_pin_02_name_resolves_through_the_folder_a_pin_shows(self):
        clones = self.market_clones("widget", "gadget")
        self.assertEqual(self.rig("complete", "pinnable").stdout, "")
        self.assertEqual(self.rig("pin", str(clones / "acme" / "widget")).returncode, 0)
        self.assertEqual(self.rig("complete", "pinnable").stdout, "gadget:~/src/github/acme/gadget\n")
        result = self.rig("pin", "gadget")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({pin["plugin"]: pin["path"] for pin in self.pins()}["gadget"],
                         str((clones / "acme" / "gadget").resolve()))

    def test_pin_16_unresolved_name_names_the_path_form(self):
        self.market_clones("widget")
        result = self.rig("pin", "widget")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("rig pin <path>", result.stderr)
        self.assertIn("rig pin <path>", self.rig("pin", "nosuch").stderr)

    def test_pin_03_no_manifest_refused(self):
        empty = self.home / "empty"
        empty.mkdir()
        result = self.rig("pin", str(empty))
        self.assertIn("holds no plugin manifest", result.stderr)
        self.assertIn(".codex-plugin/plugin.json", result.stderr)
        self.assertFalse((self.home / ".rig" / "pins.yml").exists())

    def test_pin_03_a_codex_manifest_alone_is_a_plugin(self):
        codex_only = self.home / "src" / "cx"
        (codex_only / ".codex-plugin" / "deep").mkdir(parents=True)
        (codex_only / ".codex-plugin" / "plugin.json").write_text(json.dumps({"name": "cx"}))
        result = self.rig("pin", str(codex_only))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.rig("pin", cwd=codex_only / ".codex-plugin" / "deep").stdout,
                         "rig: cx is already pinned at ~/src/cx\n")
        self.assertEqual([pin["plugin"] for pin in self.pins()], ["cx"])

    def test_pin_03_the_claude_manifest_names_a_plugin_holding_both(self):
        (self.ckout / ".codex-plugin").mkdir()
        (self.ckout / ".codex-plugin" / "plugin.json").write_text(json.dumps({"name": "other"}))
        self.rig("pin", str(self.ckout))
        self.assertEqual([pin["plugin"] for pin in self.pins()], ["b"])

    def test_pin_04_missing_checkout_stops_launch(self):
        self.rig("pin", str(self.ckout))
        (self.ckout / ".claude-plugin" / "plugin.json").unlink()
        (self.ckout / ".claude-plugin").rmdir()
        self.ckout.rmdir()
        result = self.rig("-p", "hi")
        self.assertIn("pinned plugin b is missing", result.stderr)
        self.assertIn("rig unpin b", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_pin_05_unpin_by_name_and_path(self):
        self.rig("pin", str(self.ckout))
        self.assertEqual(self.rig("unpin", "b").returncode, 0)
        self.assertEqual(self.pins(), [])
        self.rig("pin", str(self.ckout))
        self.assertEqual(self.rig("unpin", str(self.ckout)).returncode, 0)
        self.assertEqual(self.pins(), [])
        self.rig("-p", "hi")
        self.assertNotIn("--plugin-dir", self.launched()[1])

    def test_pin_19_a_plugin_pinned_elsewhere_is_refused(self):
        self.rig("pin", str(self.ckout))
        again = self.rig("pin", str(self.ckout))
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("b is already pinned at ~/src/b", again.stdout)
        other = self.home / "elsewhere" / "b"
        (other / ".claude-plugin").mkdir(parents=True)
        (other / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "b"}))
        result = self.rig("pin", str(other))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unpin it first: rig unpin b", result.stderr)
        self.assertEqual([pin["path"] for pin in self.pins()], [str(self.ckout.resolve())])

    def test_pin_20_unpin_refuses_what_matches_no_pin_or_several(self):
        self.assertIn("nope is not pinned. Pinned: none", self.rig("unpin", "nope").stderr)
        self.rig("pin", str(self.ckout))
        bare = self.rig("unpin", cwd=self.home)
        self.assertNotEqual(bare.returncode, 0)
        self.assertIn("no pin holds ~; name one: rig unpin <path|name>. Pinned: b", bare.stderr)
        other = self.home / "elsewhere" / "b"
        (other / ".claude-plugin").mkdir(parents=True)
        (other / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "c"}))
        self.rig("pin", str(other))
        several = self.rig("unpin", "b")
        self.assertNotEqual(several.returncode, 0)
        self.assertIn("b matches 2 pins; pass the path", several.stderr)
        self.assertEqual(sorted(pin["plugin"] for pin in self.pins()), ["b", "c"])

    def test_pin_06_pins_lists_with_age_indented(self):
        self.assertEqual(self.rig("pins").stdout, "No plugins pinned.\n")
        self.rig("pin", str(self.ckout))
        self.assertRegex(self.rig("pins").stdout, r"^ 📌 b  ~/src/b  \(just now\)\n$")
        self.assertIn("pins takes no arguments", self.rig("pins", "b").stderr)

    def pinned(self, *ages: tuple[str, str, int]) -> None:
        """Pins of (name, folder, hours ago), written straight to pins.yml."""
        from datetime import datetime, timedelta, timezone
        import yaml
        now = datetime.now(timezone.utc)
        (self.home / ".rig" / "pins.yml").write_text(yaml.safe_dump([
            {"plugin": name, "path": str(self.home / "src" / folder),
             "pinned_at": (now - timedelta(hours=hours)).isoformat(timespec="seconds")} for name, folder, hours in ages]))

    def test_pin_06_pins_line_up_the_checkouts(self):
        self.pinned(("anchor", "anchor", 30), ("b", "a-much-longer-folder", 2))
        lines = self.rig("pins").stdout.splitlines()
        self.assertEqual(lines, [" 📌 b       ~/src/a-much-longer-folder  (2 hours ago, missing)",
                                 " 📌 anchor  ~/src/anchor                (1 day ago, missing)"])

    def test_pin_06_ages_are_colored_at_a_terminal(self):
        self.pinned(("b", "b", 3))
        status, output = self.rig_tty("pins", colors=True)
        self.assertEqual(status, 0, output)
        self.assertRegex(output, r"\(\x1b\[38;2;\d+;\d+;\d+m3 hours ago\x1b\[0m\)")

    def test_pin_06_ages_are_green_under_a_day_yellow_under_a_week_red_after_each_shading_toward_the_next(self):
        from datetime import datetime, timedelta, timezone
        rig = load_rig()
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        color = lambda hours: rig.age_color((now - timedelta(hours=hours)).isoformat(), now)
        for hours, fresh in ((0, 1), (12, 0.925), (24, 0.5), (24 * 4, 0.425), (24 * 7, 0.12), (24 * 21, 0.04),
                             (24 * 40, 0)):
            self.assertEqual(color(hours), rig.freshness(fresh), hours)
        self.assertEqual(rig.freshness(1), "38;2;69;230;69")
        self.assertEqual(rig.freshness(0.5), "38;2;230;230;69")
        self.assertEqual(rig.freshness(0), "38;2;230;69;69")

    def test_pin_06_no_color_keeps_the_ages_plain(self):
        self.pinned(("b", "b", 0))
        with unittest.mock.patch.dict(self.env, {"NO_COLOR": "1"}):
            status, output = self.rig_tty("pins", colors=True)
        self.assertNotIn("\x1b[", output)

    def test_pin_14_bare_pin_and_unpin_take_the_checkout_this_folder_is_in(self):
        inside = self.ckout / "skills" / "deep"
        inside.mkdir(parents=True)
        result = self.rig("pin", cwd=inside)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([pin["path"] for pin in self.pins()], [str(self.ckout.resolve())])
        result = self.rig("unpin", cwd=self.home)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no pin holds", result.stderr)
        result = self.rig("unpin", cwd=inside)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.pins(), [])

    def test_pin_14_bare_pin_outside_a_checkout_refused(self):
        result = self.rig("pin", cwd=self.home)
        self.assertIn("holds no plugin manifest", result.stderr)

    def test_pin_07_pin_holding_cwd_skipped_with_one_warning(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("--select", keys=["g"], cwd=self.ckout)
        self.assertEqual(status, 0, output)
        self.assertIn("Skipping the checkout you're in", output)
        self.assertIn("📌 b  ~/src/b  (just now, skipped: launched in or above its checkout)", output)
        overlay, args = self.launched()
        self.assertNotIn("--plugin-dir", args)
        self.assertIs(overlay["enabledPlugins"]["b@m"], True)
        self.assertIsNone(self.auto_mode_server())
        self.assertEqual(len(self.pins()), 1)

    def test_pin_07_ignore_loads_the_checkout_anyway(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("--select", keys=["tab", "enter", "g"], cwd=self.ckout)
        self.assertEqual(status, 0, output)
        self.assertIn("📌 b  ~/src/b  (just now, ❗ live checkout)", output)
        self.assertEqual(self.launched()[1][:2], ["--plugin-dir", str(self.ckout.resolve())])

    def test_pin_07_no_one_to_ask_skips_the_checkout(self):
        self.rig("pin", str(self.ckout))
        result = self.rig("-p", "hi", cwd=self.ckout)
        overlay, args = self.launched()
        self.assertNotIn("--plugin-dir", args)
        self.assertIs(overlay["enabledPlugins"]["b@m"], True)
        self.assertIn("📌 b  ~/src/b  (just now, skipped: launched in or above its checkout)", result.stderr)

    def test_launch_05_pin_holding_cwd_opens_the_picker(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("claude", keys=["g"], cwd=self.ckout)
        self.assertEqual(status, 0, output)
        self.assertIn(ALT_SCREEN.decode(), output)
        self.assertIn("Skipping the checkout you're in", output)
        self.assertNotIn("--plugin-dir", self.launched()[1])

    def test_launch_05_folder_above_a_loading_pin_opens_the_picker(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("claude", keys=["c"], cwd=self.home / "src")
        self.assertNotEqual(status, 0, output)
        self.assertIn(ALT_SCREEN.decode(), output)
        self.assertEqual(self.claude_calls(), [])

    def test_launch_05_live_checkout_of_a_pin_not_loading_launches_without_the_picker(self):
        x = self.checkout("x")
        self.rig("pin", str(x))
        status, output = self.rig_tty("claude", cwd=self.home / "src")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertIn("📌 x  ~/src/x  (just now, not loaded)", output)

    def test_pin_08_rig_plugin_loads_from_checkout(self):
        self.rig("pin", str(self.ckout))
        result = self.rig("-p", "hi")
        overlay, args = self.launched()
        self.assertEqual(args[:2], ["--plugin-dir", str(self.ckout.resolve())])
        self.assertIs(overlay["enabledPlugins"]["b@m"], False)
        self.assertIn("\n📌 b  ~/src/b  (just now)\n", result.stderr)

    def test_claude_03_pin_holding_cwd_turns_auto_mode_server_off(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("--select", keys=["tab", "enter", "g"], cwd=self.ckout)
        self.assertEqual(status, 0, output)
        self.assertEqual(self.auto_mode_server(), "0")
        self.assertIn("auto mode: CLAUDE_CODE_AUTO_MODE_SERVER=0, since b is pinned here", output)

    def relaunched_from_the_checkout(self, load: bool) -> tuple[list, list]:
        """Launch in the pinned checkout, load it from the warning, then switch to web with the checkout loading or not:
        (auto mode server, RIG_LIVE) for each launch."""
        self.rig("pin", str(self.ckout))
        self.env["RIG_TEST_RIG"] = str(RIG)
        self.env["RIG_TEST_SWITCH_TO"] = json.dumps(
            {"rigs": ["web"], "added": [], "removed": [], "pins": {str(self.ckout.resolve()): load}})
        status, output = self.rig_tty("--select", keys=["tab", "enter", "g"], cwd=self.ckout)
        self.assertEqual(status, 0, output)
        read = lambda suffix: [json.loads(line) for line in Path(f"{self.argv_log}.{suffix}").read_text().splitlines()]
        return read("auto-mode"), read("live")

    def test_claude_03_a_relaunch_that_skips_the_checkout_leaves_auto_mode_server(self):
        self.assertEqual(self.relaunched_from_the_checkout(False), (["0", None], ["b", ""]))

    def test_switch_02_a_relaunch_loading_a_live_checkout_names_it_for_the_warning(self):
        self.assertEqual(self.relaunched_from_the_checkout(True), (["0", "0"], ["b", "b"]))

    def test_claude_03_folder_holding_pin_turns_auto_mode_server_off(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("--select", keys=["tab", "enter", "g"], cwd=self.home / "src")
        self.assertEqual(status, 0, output)
        self.assertEqual(self.auto_mode_server(), "0")

    def test_claude_03_skipped_live_checkout_leaves_auto_mode_server(self):
        self.rig("pin", str(self.ckout))
        self.rig("-p", "hi", cwd=self.ckout)
        self.assertIsNone(self.auto_mode_server())

    def test_claude_03_unrelated_folder_leaves_auto_mode_server(self):
        self.rig("pin", str(self.ckout))
        elsewhere = self.home / "elsewhere"
        elsewhere.mkdir()
        result = self.rig("-p", "hi", cwd=elsewhere)
        self.assertIsNone(self.auto_mode_server())
        self.assertNotIn("auto mode:", result.stderr)

    def test_claude_03_pin_not_loaded_leaves_auto_mode_server(self):
        x = self.checkout("x")
        self.rig("pin", str(x))
        self.rig("-p", "hi", cwd=x)
        self.assertIsNone(self.auto_mode_server())

    def test_claude_03_environment_value_kept(self):
        self.rig("pin", str(self.ckout))
        result = self.rig("-p", "hi", cwd=self.ckout, env={"CLAUDE_CODE_AUTO_MODE_SERVER": "1"})
        self.assertEqual(self.auto_mode_server(), "1")
        self.assertNotIn("auto mode:", result.stderr)

    def test_pin_09_pin_outside_rig_can_be_loaded(self):
        self.rig("pin", str(self.checkout("x")))
        status, output = self.rig_tty("--select", keys=["enter", "tab", "tab", "enter", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("x isn't in these rigs", output)
        self.assertIn("--plugin-dir", self.launched()[1])

    def test_launch_05_pin_outside_rig_left_out_without_the_picker(self):
        self.rig("pin", str(self.checkout("x")))
        status, output = self.rig_tty("--", "hi")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertNotIn("--plugin-dir", self.launched()[1])
        self.assertIn("📌 x  ~/src/x  (just now, not loaded)", output)

    def test_launch_05_nothing_to_choose_launches_without_confirmation(self):
        self.rig("pin", str(self.ckout))
        status, output = self.rig_tty("claude")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertEqual(self.launched()[1][:1], ["--plugin-dir"])

    def test_pin_10_pin_outside_rig_left_out_headless(self):
        self.rig("pin", str(self.checkout("x")))
        result = self.rig("-p", "hi")
        self.assertNotIn("--plugin-dir", self.launched()[1])
        self.assertIn("📌 x  ~/src/x  (just now, not loaded)", result.stderr)

    def test_pin_15_pin_with_no_installed_copy_loads_headless(self):
        mod = self.checkout("mod")
        self.rig("pin", str(mod))
        result = self.rig("-p", "hi")
        self.assertEqual(self.launched()[1][:2], ["--plugin-dir", str(mod.resolve())])
        self.assertIn("📌 mod  ~/src/mod  (just now, no installed copy)", result.stderr)

    def test_pin_15_pin_with_no_installed_copy_loads_without_asking(self):
        mod = self.checkout("mod")
        self.rig("pin", str(mod))
        status, output = self.rig_tty("claude")
        self.assertEqual(status, 0, output)
        self.assertNotIn(ALT_SCREEN.decode(), output)
        self.assertEqual(self.launched()[1][:2], ["--plugin-dir", str(mod.resolve())])

    def test_pin_15_inside_a_pin_with_no_installed_copy_skips_as_pin_07_does(self):
        mod = self.checkout("mod")
        self.rig("pin", str(mod))
        status, output = self.rig_tty("--select", keys=["g"], cwd=mod)
        self.assertEqual(status, 0, output)
        self.assertIn("Skipping the checkout you're in", output)
        self.assertNotIn("--plugin-dir", self.launched()[1])
        status, output = self.rig_tty("--select", keys=["tab", "enter", "g"], cwd=mod)
        self.assertEqual(status, 0, output)
        self.assertEqual(self.claude_calls()[-1][2:4], ["--plugin-dir", str(mod.resolve())])

    def test_pin_15_offered_loading_and_can_be_skipped(self):
        rig = load_rig()
        mod, b = {"plugin": "mod", "path": str(self.home / "src" / "mod")}, {"plugin": "b", "path": str(self.ckout)}
        rigs = {"base": {"plugins": ["a@m"]}}
        mod_offer, b_offer = rig.plan([], rigs, {"a@m", "b@m"}, [mod, b], self.away).offered
        self.assertEqual((mod_offer.alone, mod_offer.selected, mod_offer.locked, mod_offer.settled), (True, True, False, True))
        self.assertEqual((b_offer.alone, b_offer.selected, b_offer.settled), (False, False, False))
        [in_rig] = rig.plan([], {"base": {"plugins": ["mod@m"]}}, set(), [mod], self.away).offered
        self.assertFalse(in_rig.alone)

    def test_pin_12_list_and_graph_mark_pinned_plugins(self):
        self.rig("pin", str(self.ckout))
        self.assertIn("  plugins: a@m, 📌 b@m\n", self.rig("list").stdout)
        self.assertEqual(self.rig("list", "--graph").stdout, textwrap.dedent("""\
               plugin  base  web
               a@m      ●     ·
            📌 b@m      ●     ·
               c@n      ·     ●
               x@n      ·     ·
            """))

    def test_launch_07_select_needs_a_terminal(self):
        result = self.rig("--select", "-p", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--select opens a picker, so it needs a terminal", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_launch_07_select_picks_rigs_before_launching(self):
        status, output = self.rig_tty("--select", "--", "hi", keys=["space", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("rig: base + web, 3 plugins", output)
        self.assertNotIn("--select", self.launched()[1])
        self.assertEqual(self.launched()[1], ["--", "hi"])

    def test_launch_11_plugins_picked_on_their_own(self):
        status, output = self.rig_tty("--select", "--", "hi", keys=["down", "enter", "down", "down", "down", "enter", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("rig: base + x@n - a@m, 2 plugins", output)
        self.assertEqual(self.launched()[0]["enabledPlugins"], {"a@m": False, "b@m": True, "x@n": True})

    def test_claude_01_project_off_yields_to_a_plugin_picked_on_its_own(self):
        self.write_settings(self.away, {"x@n": False})
        status, output = self.rig_tty("--select", "--", "hi", keys=["down", "enter", "down", "down", "down", "enter", "g"])
        self.assertEqual(status, 0, output)
        self.assertEqual(self.launched()[0]["enabledPlugins"], {"a@m": False, "b@m": True, "x@n": True})

    def test_claude_01_project_off_leaves_a_pin_as_it_is(self):
        self.write_settings(self.away, {"b@m": False})
        self.rig("pin", str(self.ckout))
        self.rig("-p", "hi")
        overlay, args = self.launched()
        self.assertEqual(args[:2], ["--plugin-dir", str(self.ckout.resolve())])
        self.assertEqual(overlay["enabledPlugins"], {"a@m": True, "b@m": False})

    def test_launch_07_e_opens_the_editor_then_the_picker_again(self):
        status, output = self.rig_tty("--select", "--", "hi", keys=["space", "e", "q", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("rig setup", output)
        self.assertIn("rig: base + web, 3 plugins", output)
        self.assertEqual(self.launched()[1], ["--", "hi"])

    def picker_status_after_hangup(self, preexec) -> int | None:
        """Open the picker on a pty, close the pty as a closed tab does, and return rig's exit status,
        or None if it is still running five seconds later (killing it)."""
        master, slave = pty.openpty()
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 110, 0, 0))
        proc = subprocess.Popen([sys.executable, str(RIG), "--select", "--", "hi"], stdin=slave, stdout=slave,
                                stderr=slave, env=self.env, cwd=self.home, preexec_fn=preexec)
        os.close(slave)
        output, deadline = b"", time.monotonic() + 30
        while ALT_SCREEN not in output and time.monotonic() < deadline and proc.poll() is None:
            if select.select([master], [], [], 0.3)[0]:
                output += os.read(master, 4096)
        self.assertIn(ALT_SCREEN, output, output.decode(errors="replace"))
        time.sleep(1)
        os.close(master)
        try:
            return proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            return None

    def test_launch_15_picker_exits_on_hangup_with_sighup_ignored(self):
        import signal

        def hup_immune_session():
            os.setsid()
            fcntl.ioctl(0, termios.TIOCSCTTY, 0)
            signal.signal(signal.SIGHUP, signal.SIG_IGN)

        self.assertEqual(self.picker_status_after_hangup(hup_immune_session), -signal.SIGHUP)
        self.assertEqual(self.claude_calls(), [])

    def test_launch_15_picker_exits_on_hangup_without_sighup(self):
        import signal
        self.assertEqual(self.picker_status_after_hangup(os.setsid), -signal.SIGHUP)
        self.assertEqual(self.claude_calls(), [])

    def test_tab_unpin_names_read_from_pins_file(self):
        self.rig("pin", str(self.ckout))
        self.rig("pin", str(self.checkout("x")))
        program = CompletionParity().awk_program("_rig_pinned")
        names = subprocess.run(["awk", program, str(self.home / ".rig" / "pins.yml")],
                               capture_output=True, text=True).stdout.split()
        self.assertEqual(names, ["b", "x"])


class Commands(RigCase):
    """CLI-01..07, DOCTOR-06: a pinned plugin's command on PATH follows its pin, run for real through /bin/sh."""

    def setUp(self):
        super().setUp()
        self.write_rigs("""\
            rigs:
              base:
                plugins: [b@m]
              web:
                plugins: [c@n]
            """)
        self.away = self.home / "work"
        self.away.mkdir()
        self.shims = self.home / ".local" / "bin"
        self.shims.mkdir(parents=True)
        self.env["PATH"] = os.pathsep.join([str(self.shims), self.env["PATH"]])
        self.build = self.copy(self.home / ".claude" / "plugins" / "cache" / "m" / "b" / "1.0.0", "b", "installed")
        self.ckout = self.copy(self.home / "src" / "b checkout's", "b", "checkout")
        self.install(self.build)

    def rig(self, *args: str, cwd: Path | None = None, **more) -> subprocess.CompletedProcess:
        return super().rig(*args, cwd=cwd or self.away, **more)

    def copy(self, root: Path, name: str, says: str, cli: str | None = "cli:\n  invoke: sh tools/run.sh\n") -> Path:
        """A copy of the plugin whose command says which copy it is, with its arguments, and exits 3."""
        (root / ".claude-plugin").mkdir(parents=True)
        (root / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
        (root / "plugin.yml").write_text(f"name: {name}\n{cli or ''}")
        (root / "tools").mkdir()
        (root / "tools" / "run.sh").write_text(f'printf "%s\\n" "{says}" "$@"\nexit 3\n')
        return root

    def install(self, *builds: Path) -> None:
        plugins = {"c@n": [{"scope": "user", "installPath": "/x"}]}
        for build in builds:
            plugins.setdefault(f"{build.parent.name}@m", []).append({"scope": "user", "installPath": str(build)})
        path = self.home / ".claude" / "plugins" / "installed_plugins.json"
        path.write_text(json.dumps({"version": 2, "plugins": plugins}))

    def b(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(self.shims / "b"), *args], capture_output=True, text=True, cwd=self.away,
                              env={**self.env, **env})

    def own_wrapper(self, target: Path) -> str:
        text = f'#!/usr/bin/env bash\nexec sh "{target}" "$@"\n'
        (self.shims / "b").write_text(text)
        (self.shims / "b").chmod(0o755)
        return text

    def test_cli_01_and_02_the_command_follows_the_pin_in_an_open_shell(self):
        self.own_wrapper(self.build / "tools" / "run.sh")
        shell = subprocess.Popen(["zsh", "-f"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1,
                                 env=self.env, cwd=self.away)

        def said() -> str:
            shell.stdin.write("b; echo\n")
            line = shell.stdout.readline().strip()
            shell.stdout.readline()
            return line
        try:
            self.assertEqual(said(), "installed")
            self.assertEqual(self.rig("pin", str(self.ckout)).returncode, 0)
            shim = (self.shims / "b").read_text()
            self.assertEqual(said(), "checkout")
            self.assertEqual(self.rig("unpin", "b").returncode, 0)
            self.assertEqual(said(), "installed")
            self.assertEqual((self.shims / "b").read_text(), shim)
        finally:
            shell.communicate()

    def test_cli_01_arguments_and_the_exit_status_pass_through(self):
        self.rig("pin", str(self.ckout))
        result = self.b("a b", "$HOME", "it's", "")
        self.assertEqual((result.stdout, result.stderr, result.returncode), ("checkout\na b\n$HOME\nit's\n\n", "", 3))

    def test_cli_03_no_declaration_no_shim(self):
        for index, text in enumerate(("name: b\n", "name: b\ncli:\n  engine: argparse\n", "name: b\nsuite:\n  cli: true\n", "")):
            (self.ckout / "plugin.yml").write_text(text)
            result = self.rig("pin", str(self.ckout))
            self.assertEqual((result.returncode, result.stderr), (0, ""), index)
            self.assertEqual(len(result.stdout.splitlines()), 1, result.stdout)
            self.assertEqual(self.rig("unpin", "b").returncode, 0)
            self.assertEqual(list(self.shims.iterdir()), [])
            self.assertFalse((self.home / ".rig" / "commands").exists())

    def test_cli_03_cli_name_names_the_command(self):
        for root in (self.ckout, self.build):
            (root / "plugin.yml").write_text("cli:\n  name: bee\n  invoke: sh tools/run.sh\n")
        self.rig("pin", str(self.ckout))
        self.assertEqual([path.name for path in self.shims.iterdir()], ["bee"])

    def test_cli_03_a_declaration_rig_cannot_use_still_pins(self):
        for text, why in (("cli: [", "as YAML"), ("cli:\n  invoke: python3 -m b\n", "names no file in the plugin"),
                          ("cli:\n  name: ../../b\n  invoke: tools/run.sh\n", "can't be a file name on PATH"),
                          ("cli:\n  invoke: sh 'tools\n", "No closing quotation")):
            (self.ckout / "plugin.yml").write_text(text)
            result = self.rig("pin", str(self.ckout))
            self.assertEqual(result.returncode, 0, text)
            self.assertIn(why, result.stderr)
            self.assertIn("command not switched", self.rig("pins").stdout)
            self.assertEqual(self.rig("-p", "hi").returncode, 0)
            self.rig("unpin", "b")
            self.assertEqual(list(self.shims.iterdir()), [])

    def test_cli_03_never_switches_rig_or_a_tool(self):
        for name in ("rig", "claude", "grok", "codex"):
            (self.ckout / "plugin.yml").write_text(f"cli:\n  name: {name}\n  invoke: tools/run.sh\n")
            self.rig("pin", str(self.ckout))
            self.rig("unpin", "b")
        self.assertEqual(list(self.shims.iterdir()), [])

    def test_cli_04_another_file_of_that_name_is_named_and_left(self):
        elsewhere = self.home / "elsewhere.sh"
        elsewhere.write_text("")
        for text in ("#!/bin/sh\necho mine\n", f'#!/usr/bin/env bash\nexec sh "{elsewhere}" "$@"\n',
                     f'#!/usr/bin/env bash\nexport X=1\nexec sh "{self.build}/tools/run.sh" "$@"\n'):
            (self.shims / "b").write_text(text)
            result = self.rig("pin", str(self.ckout))
            self.assertEqual(result.returncode, 0)
            self.assertIn("~/.local/bin/b isn't rig's, so b doesn't switch with the pin. Remove it, then: rig pin",
                          result.stderr)
            self.assertIn("command: b, not switched; see rig doctor", self.rig("pins").stdout)
            self.rig("unpin", "b")
            self.assertEqual((self.shims / "b").read_text(), text)
        (self.shims / "b").unlink()
        (self.shims / "b").symlink_to(elsewhere)
        self.rig("pin", str(self.ckout))
        self.assertTrue((self.shims / "b").is_symlink())
        (self.shims / "b").unlink()
        self.assertEqual(self.rig("pin", str(self.ckout)).stderr, "")
        self.assertEqual(self.b().stdout, "checkout\n")

    def test_cli_04_the_plugins_own_wrapper_is_replaced(self):
        for target in (self.build, self.ckout):
            self.own_wrapper(target / "tools" / "run.sh")
            self.assertIn("which replaced b's own wrapper", self.rig("pin", str(self.ckout)).stdout)
            self.assertEqual(self.b().stdout, "checkout\n")

    def test_cli_04_a_wrapper_the_plugin_wrote_over_the_shim_is_replaced(self):
        self.rig("pin", str(self.ckout))
        self.own_wrapper(self.build / "tools" / "run.sh")
        self.assertIn("replaced b's own wrapper", self.rig("-p", "hi").stderr)
        self.assertEqual(self.b().stdout, "checkout\n")
        self.own_wrapper(self.ckout / "tools" / "run.sh")
        self.rig("unpin", "b")
        self.assertEqual(self.b().stdout, "installed\n")
        for root in (self.ckout, self.build):
            self.rig("pin", str(self.ckout))
            self.rig("unpin", "b")
            text = self.own_wrapper(root / "tools" / "run.sh")
            self.rig("-p", "hi")
            self.assertEqual((self.shims / "b").read_text(), text)

    def test_cli_04_a_shim_the_user_removed_stays_removed_once_unpinned(self):
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        (self.shims / "b").unlink()
        self.rig("-p", "hi")
        self.assertEqual(list(self.shims.iterdir()), [])
        self.assertEqual(list((self.home / ".rig" / "commands").iterdir()), [])

    def test_cli_04_two_plugins_with_one_command_keep_the_first(self):
        other = self.copy(self.home / "src" / "d", "d", "other", "cli:\n  name: b\n  invoke: tools/run.sh\n")
        self.rig("pin", str(self.ckout))
        self.assertIn("b already switches with b's pin, so d's doesn't", self.rig("pin", str(other)).stderr)
        self.assertEqual(self.b().stdout, "checkout\n")

    def test_cli_01_a_pin_takes_over_the_command_an_unpinned_plugin_left(self):
        other = self.copy(self.home / "src" / "d", "d", "other", "cli:\n  name: b\n  invoke: sh tools/run.sh\n")
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        self.assertEqual(self.rig("pin", str(other)).stderr, "")
        self.assertEqual(self.b().stdout, "other\n")

    def test_cli_02_an_installed_build_from_before_the_declaration_still_runs(self):
        (self.build / "plugin.yml").write_text("name: b\n")
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        self.assertEqual(self.b().stdout, "installed\n")

    def test_cli_02_a_launch_follows_a_plugin_update(self):
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        self.install(self.copy(self.build.parent / "1.1.0", "b", "updated"))
        self.rig("-p", "hi")
        self.assertEqual(self.b().stdout, "updated\n")

    def test_cli_02_a_copy_only_codex_has(self):
        self.install()
        self.copy(self.home / ".codex" / "plugins" / "cache" / "m" / "b" / "1.0.0", "b", "codex's")
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        self.assertEqual(self.b().stdout, "codex's\n")

    def test_cli_05_a_launch_that_skips_the_pin_runs_the_installed_command(self):
        fake = self.bin / "claude"
        fake.write_text(fake.read_text().replace("sys.exit(int(", "import subprocess\nsubprocess.run(['b'])\nsys.exit(int("))
        self.rig("pin", str(self.ckout))
        self.assertEqual(self.rig("-p", "hi").stdout, "checkout\n")
        self.assertEqual(self.rig("-p", "hi", cwd=self.ckout).stdout, "installed\n")
        self.assertEqual(self.rig("-p", "hi", env={"RIG_UNPINNED": "b"}).stdout, "checkout\n")
        self.assertEqual(self.b(RIG_UNPINNED="a bb c").stdout, "checkout\n")

    def test_cli_05_a_declined_switch_to_none_keeps_the_sessions_commands(self):
        rig = load_rig()
        rig.AGENT = rig.GROK
        rig.interactive = lambda args: True
        for answer, left in (("n\n", "b"), ("y\n", "")):
            with unittest.mock.patch.dict(os.environ, {"HOME": str(self.home), "RIG_UNPINNED": "b"}), \
                 unittest.mock.patch("sys.stdin", io.StringIO(answer)), contextlib.redirect_stderr(io.StringIO()):
                with contextlib.suppress(rig.LaunchCancelled):
                    rig.claude_args(["none"], [], allow_cancel=True)
                self.assertEqual(os.environ["RIG_UNPINNED"], left)

    def test_cli_06_no_installed_copy(self):
        self.install()
        self.rig("pin", str(self.ckout))
        self.assertEqual(self.b().stdout, "checkout\n")
        self.rig("unpin", "b")
        result = self.b()
        self.assertEqual((result.returncode, result.stdout), (127, ""))
        self.assertEqual(result.stderr, "b: the b plugin isn't installed, and no checkout of it is pinned; "
                                        "to pin one: rig pin <path>\n")

    def test_cli_06_an_entry_point_not_built_says_so(self):
        self.rig("pin", str(self.ckout))
        (self.ckout / "tools" / "run.sh").unlink()
        result = self.b()
        self.assertEqual((result.returncode, result.stdout), (127, ""))
        self.assertIn("tools/run.sh is missing; build the checkout, or: rig unpin b", result.stderr)

    def test_cli_01_a_pin_from_before_shims_gets_one_at_launch(self):
        self.rig("pin", str(self.ckout))
        (self.shims / "b").unlink()
        (self.home / ".rig" / "commands" / "b").unlink()
        self.assertIn("command: b, not switched", self.rig("pins").stdout)
        self.assertIn("rig: b now runs the copy your pins choose", self.rig("-p", "hi").stderr)
        self.assertEqual(self.b().stdout, "checkout\n")

    def test_cli_07_pins_names_the_command(self):
        self.rig("pin", str(self.ckout))
        self.assertIn("(just now, command: b)", self.rig("pins").stdout)

    def completing(self) -> Path:
        """The checkout prints a completion; returns the file zsh reads it from."""
        (self.ckout / "plugin.yml").write_text("cli:\n  invoke: sh tools/run.sh\n  completions: sh tools/complete.sh\n")
        self.complete_with("checkout")
        return self.home / ".zsh" / "completions" / "_b"

    def complete_with(self, says: str) -> None:
        (self.ckout / "tools" / "complete.sh").write_text(f"printf '#compdef b\\ncompadd {says}\\n'\n")

    def test_cli_08_and_09_the_completion_follows_the_pin(self):
        path = self.completing()
        path.parent.mkdir(parents=True)
        path.write_text("#compdef b\ncompadd installed\n")
        self.assertIn("new shells complete b from the checkout", self.rig("pin", str(self.ckout)).stdout)
        self.assertRegex(path.read_text(), r"\A#compdef b\n# rig: .*\ncompadd checkout\n\Z")
        self.complete_with("edited")
        self.assertNotIn("new shells", self.rig("-p", "hi").stderr)
        self.assertIn("compadd edited", path.read_text())
        self.assertEqual(self.rig("unpin", "b").returncode, 0)
        self.assertEqual(path.read_text(), "#compdef b\ncompadd installed\n")
        self.assertEqual(list((self.home / ".rig" / "completions").iterdir()), [])

    def test_cli_08_a_completion_the_plugin_wrote_while_pinned_is_the_one_put_back(self):
        path = self.completing()
        self.rig("pin", str(self.ckout))
        path.write_text("#compdef b\ncompadd newer\n")
        self.rig("-p", "hi")
        self.assertIn("compadd checkout", path.read_text())
        self.rig("unpin", "b")
        self.assertEqual(path.read_text(), "#compdef b\ncompadd newer\n")

    def test_cli_09_with_no_completion_before_the_pin_none_is_left(self):
        path = self.completing()
        self.rig("pin", str(self.ckout))
        self.assertTrue(path.is_file())
        (self.shims / "b").unlink()
        self.rig("unpin", "b")
        self.assertFalse(path.exists())

    def test_cli_09_a_checkout_that_stops_declaring_one_gives_the_file_back(self):
        path = self.completing()
        self.rig("pin", str(self.ckout))
        (self.ckout / "plugin.yml").write_text("cli:\n  invoke: sh tools/run.sh\n")
        self.rig("-p", "hi")
        self.assertFalse(path.exists())

    def test_cli_08_a_command_that_prints_no_completion_leaves_the_file(self):
        path = self.completing()
        path.parent.mkdir(parents=True)
        path.write_text("#compdef b\n")
        for script in ("echo installed it\n", "printf '#compdef b\\n'; exit 1\n"):
            (self.ckout / "tools" / "complete.sh").write_text(script)
            result = self.rig("pin", str(self.ckout))
            self.assertEqual(result.returncode, 0)
            self.assertIn("b's tab completion doesn't switch with its pin: `sh tools/complete.sh` printed no zsh "
                          "completion", result.stderr)
            self.assertEqual(self.b().stdout, "checkout\n")
            self.rig("unpin", "b")
            self.assertEqual(path.read_text(), "#compdef b\n")

    def test_cli_08_a_command_that_does_not_switch_keeps_its_completion(self):
        path = self.completing()
        (self.shims / "b").write_text("mine")
        self.rig("pin", str(self.ckout))
        self.assertFalse(path.exists())

    def doctor(self) -> str:
        return self.rig("doctor").stdout

    def test_doctor_07_checks_the_completion(self):
        path = self.completing()
        self.rig("pin", str(self.ckout))
        self.assertIn("✗ compinit didn't register b's completion", self.doctor())
        (self.home / ".zshrc").write_text("fpath=(~/.zsh/completions $fpath)\nautoload -Uz compinit && compinit -u\n")
        self.assertIn("✓ zsh completes b from the pinned checkout\n", self.doctor())
        path.write_text("#compdef b\n")
        self.assertIn("✗ ~/.zsh/completions/_b isn't the pinned checkout's completion", self.doctor())
        (self.ckout / "tools" / "complete.sh").write_text("exit 1\n")
        self.assertIn("✗ b's tab completion doesn't switch with its pin", self.doctor())

    def test_doctor_06_checks_each_command(self):
        self.assertNotIn("b runs", self.doctor())
        self.rig("pin", str(self.ckout))
        self.assertIn("✓ b runs the pinned checkout's ~/src/b checkout's/tools/run.sh\n", self.doctor())
        (self.ckout / "tools" / "run.sh").rename(self.ckout / "tools" / "gone")
        self.assertIn("✗ b runs the pinned checkout's ~/src/b checkout's/tools/run.sh, which is missing\n"
                      "      fix: build the checkout, or: rig unpin b\n", self.doctor())
        self.rig("unpin", "b")
        self.assertIn("✓ b runs the installed copy's ~/.claude/plugins/cache/m/b/1.0.0/tools/run.sh\n", self.doctor())
        self.install()
        self.assertIn("✗ b can't run: the b plugin isn't installed", self.doctor())

    def test_doctor_06_leaves_out_a_command_rig_no_longer_holds(self):
        self.rig("pin", str(self.ckout))
        self.rig("unpin", "b")
        (self.shims / "b").write_text("mine")
        self.assertNotIn("~/.local/bin/b", self.doctor())
        (self.shims / "b").unlink()
        self.assertNotIn("~/.local/bin/b", self.doctor())

    def test_doctor_06_names_a_pin_whose_command_another_pin_has(self):
        self.rig("pin", str(self.ckout))
        self.rig("pin", str(self.copy(self.home / "src" / "d", "d", "other", "cli:\n  name: b\n  invoke: tools/run.sh\n")))
        self.assertIn("✗ b switches with b's pin, so d's doesn't\n"
                      "      fix: unpin one of them: rig unpin b, or rig unpin d\n", self.doctor())

    def test_doctor_06_a_file_that_is_not_the_shim(self):
        self.rig("pin", str(self.ckout))
        self.own_wrapper(self.build / "tools" / "run.sh")
        self.assertIn("✗ ~/.local/bin/b is b's own wrapper", self.doctor())
        (self.shims / "b").write_text("mine")
        self.assertIn("✗ ~/.local/bin/b isn't rig's", self.doctor())
        (self.shims / "b").unlink()
        self.assertIn("✗ b has no shim at ~/.local/bin/b", self.doctor())
        self.rig("install-cli")
        self.assertIn("✓ b runs the pinned checkout's", self.doctor())
        shadow = self.home / "first"
        shadow.mkdir()
        (shadow / "b").write_text("#!/bin/sh\n")
        (shadow / "b").chmod(0o755)
        self.env["PATH"] = os.pathsep.join([str(shadow), self.env["PATH"]])
        self.assertIn("✗ b on PATH is ~/first/b, not ~/.local/bin/b", self.doctor())


class Sandbox(RigCase):
    def setUp(self):
        super().setUp()
        self.write_rigs("""\
            default: base
            rigs:
              base: {plugins: [a@m]}
            """)
        self.write_installed("a@m")

    def test_claude_04_flag_turns_sandbox_on_strictly(self):
        result = self.rig("--sandbox", "-p", "hi")
        overlay, args = self.launched()
        self.assertEqual(overlay["sandbox"],
                         {"enabled": True, "failIfUnavailable": True, "allowUnsandboxedCommands": False,
                          "autoAllowBashIfSandboxed": True})
        self.assertEqual(args, ["-p", "hi"])
        self.assertIn("sandbox: on", result.stderr)

    def test_claude_04_flag_after_rig_name(self):
        self.rig("use", "base", "-p", "hi", "--sandbox")
        overlay, args = self.launched()
        self.assertIn("sandbox", overlay)
        self.assertEqual(args, ["-p", "hi"])

    def test_claude_04_flag_after_double_dash_goes_to_claude(self):
        self.rig("-p", "--", "--sandbox")
        overlay, args = self.launched()
        self.assertNotIn("sandbox", overlay)
        self.assertEqual(args, ["-p", "--", "--sandbox"])

    def test_launch_02_says_nothing_of_no_pins_or_the_sandbox_off(self):
        result = self.rig("-p", "hi")
        self.assertNotIn("sandbox", self.launched()[0])
        self.assertEqual(result.stderr, "rig: base, 1 plugin\n")

    def test_launch_19_colors_the_summary_at_a_terminal(self):
        status, output = self.rig_tty("--sandbox", "-p", "hi", colors=True)
        self.assertEqual(status, 0, output)
        self.assertIn("\x1b[2mrig:\x1b[0m \x1b[1mbase\x1b[0m, 1 plugin\n\x1b[32msandbox: on\x1b[0m\n", output)

    def test_launch_19_no_color_keeps_the_summary_plain(self):
        with unittest.mock.patch.dict(self.env, {"NO_COLOR": "1"}):
            status, output = self.rig_tty("--sandbox", "-p", "hi", colors=True)
        self.assertEqual(status, 0, output)
        self.assertIn("rig: base, 1 plugin\nsandbox: on\n", output)
        self.assertNotIn("\x1b[", output)


GROUPED_SETTINGS = """{
  "model": "opus",
  "enabledPlugins": {
    "a@m": true,
    "b@m": true,

    "c@n": true,
    "d@n": true,

    "e@o": true,
    "f@o": false
  }
}
"""

FLAT_SETTINGS = """{
  "enabledPlugins": {
    "a@m": true,
    "b@m": true,
    "c@n": true,
    "d@n": true,
    "e@o": true
  }
}
"""


class Setup(RigCase):
    """First-run setup and `rig setup` driven through a terminal, as a person would."""

    def setUp(self):
        super().setUp()
        self.write_installed("a@m", "b@m", "c@n", "d@n", "e@o", "f@o")

    def settings(self, text: str) -> None:
        path = self.home / ".claude" / "settings.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def config(self) -> dict:
        import yaml
        return yaml.safe_load((self.home / ".rig" / "rigs.yml").read_text())

    def test_setup_01_interactive_launch_runs_setup_then_launches(self):
        self.settings(FLAT_SETTINGS)
        status, output = self.rig_tty("claude", keys=["tab", "space", "s", "q"])
        self.assertEqual(status, 0, output)
        self.assertEqual(self.config()["rigs"]["base"]["plugins"], ["b@m", "c@n", "d@n", "e@o"])
        enabled = self.launched()[0]["enabledPlugins"]
        self.assertEqual({k for k, v in enabled.items() if v}, {"b@m", "c@n", "d@n", "e@o"})

    def test_setup_01_launch_stops_when_setup_saves_nothing(self):
        self.settings(FLAT_SETTINGS)
        status, output = self.rig_tty("claude", keys=["q", "d"])
        self.assertNotEqual(status, 0)
        self.assertIn("setup closed without saving any rigs", output)
        self.assertEqual(self.claude_calls(), [])

    def test_setup_05_rerun_opens_existing_rigs(self):
        self.settings(FLAT_SETTINGS)
        self.write_rigs("""\
            default: [web]
            rigs:
              base: {plugins: [a@m]}
              web: {plugins: [c@n, d@n]}
            """)
        status, output = self.rig_tty("setup", keys=["tab", "down", "space", "s", "q"])
        self.assertEqual(status, 0, output)
        config = self.config()
        self.assertEqual(config["default"], ["web"])
        self.assertEqual(config["rigs"]["base"]["plugins"], ["a@m", "b@m"])
        self.assertEqual(config["rigs"]["web"]["plugins"], ["c@n", "d@n"])

    def test_shell_05_bare_rig_opens_setup_without_rigs(self):
        self.settings(FLAT_SETTINGS)
        status, output = self.rig_tty(keys=["s", "q", "c"])
        self.assertIn("launch cancelled", output)
        self.assertEqual(self.config()["rigs"]["base"]["plugins"], ["a@m", "b@m", "c@n", "d@n", "e@o"])
        self.assertEqual(self.claude_calls(), [])

    def test_shell_05_bare_rig_opens_the_picker_once_rigs_exist(self):
        self.write_rigs("rigs:\n  base: {plugins: [a@m]}\n")
        status, output = self.rig_tty(keys=["c"])
        self.assertNotEqual(status, 0, output)
        self.assertIn("launch cancelled", output)
        self.assertNotIn("usage: rig", output)
        self.assertEqual(self.claude_calls(), [])

    def test_setup_needs_a_terminal(self):
        result = self.rig("setup")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("needs a terminal", result.stderr)

    def test_setup_06_headless_launch_without_rigs_refused(self):
        self.settings(FLAT_SETTINGS)
        result = self.rig("-p", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("run `rig setup`", result.stderr)
        self.assertEqual(self.claude_calls(), [])


ENABLED = ["a@m", "b@m", "c@n", "d@n", "e@o"]
GROUPS = [["a@m", "b@m"], ["c@n", "d@n"], ["e@o"]]
INSTALLED = [*ENABLED, "f@o"]


def three_rigs() -> dict:
    """base, and the rigs api and web, with web a default."""
    return {"default": ["web"], "clones": {}, "rigs": {
        "base": {"plugins": ["a@m", "b@m"]},
        "web": {"plugins": ["c@n"]},
        "api": {"plugins": ["d@n"]},
    }}


class Edits(unittest.TestCase):
    """The rig editor's changes to the rig definitions, apart from the screen."""

    rig = load_rig()

    def existing(self):
        return self.rig.RigEdits(three_rigs(), ENABLED, [], INSTALLED)

    def first_run(self, groups=()):
        edits = self.rig.RigEdits(None, ENABLED, list(groups), INSTALLED)
        for plugin_id in ("c@n", "d@n", "e@o"):
            edits.toggle("base", plugin_id, False)
        return edits

    def test_setup_02_first_run_starts_base_with_enabled_plugins(self):
        edits = self.rig.RigEdits(None, ENABLED, [], INSTALLED)
        self.assertEqual(edits.rigs, {"base": ENABLED})
        self.assertEqual(edits.default, [])
        self.assertEqual(edits.drafts(), [("f", ["f@o"])])
        self.assertTrue(edits.dirty)

    def test_setup_04a_one_draft_per_blank_line_group(self):
        self.assertEqual(self.first_run(GROUPS).drafts(), [("n", ["c@n", "d@n"]), ("e", ["e@o"]), ("f", ["f@o"])])

    def test_setup_04a_plugins_turned_off_group_with_the_rest(self):
        groups = [["a@m", "b@m"], ["c@n", "d@n"], ["e@o", "f@o"]]
        self.assertEqual(self.first_run(groups).drafts(), [("n", ["c@n", "d@n"]), ("o", ["e@o", "f@o"])])

    def test_setup_04a_draft_names(self):
        name = self.rig.draft_name
        self.assertEqual(name(["robot-sheriff@g"]), "robot-sheriff")
        self.assertEqual(name(["uni-audit@g", "uni-merge@g", "uni-tools@g"]), "uni")
        self.assertEqual(name(["infra-sql@g", "infra-tools@h"]), "infra")
        self.assertEqual(name(["anchor@g", "beacon@g"]), "g")
        self.assertEqual(name(["anchor@g", "mate@h"]), "anchor")

    def test_setup_04a_draft_names_kept_unique(self):
        groups = [["a@m", "b@m"], ["c@n"], ["d@n"], ["e@o", "f@o"]]
        edits = self.rig.RigEdits({"default": [], "rigs": {"base": {"plugins": ["a@m", "b@m"]}, "o": {"plugins": []}}},
                                  ENABLED, groups, INSTALLED)
        self.assertEqual([name for name, _ in edits.drafts()], ["c", "d", "o-2"])

    def test_setup_04b_one_draft_per_marketplace(self):
        self.assertEqual(self.first_run().drafts(), [("n", ["c@n", "d@n"]), ("o", ["e@o", "f@o"])])

    def test_setup_04_draft_kept_under_a_name(self):
        edits = self.first_run()
        edits.keep_draft(0, "web")
        self.assertEqual(edits.rigs["web"], ["c@n", "d@n"])
        self.assertEqual(edits.drafts(), [("o", ["e@o", "f@o"])])

    def test_editor_01_base_first_full_last(self):
        edits = self.existing()
        edits.create("Zed")
        self.assertEqual(edits.order(), ["base", "api", "web", "Zed", "full"])

    def test_editor_02_candidates_are_installed_and_named_plugins(self):
        config = {"default": [], "rigs": {"base": {"plugins": ["z@gone"]}}}
        edits = self.rig.RigEdits(config, ["a@m"], [], INSTALLED)
        self.assertEqual(set(edits.candidates), {*INSTALLED, "z@gone"})

    def test_editor_04_base_plugins_shown_in_every_other_rig(self):
        edits = self.existing()
        self.assertEqual(edits.inherited("web"), {"a@m": "base", "b@m": "base"})
        self.assertEqual(edits.inherited("base"), {})

    def test_editor_06_default_toggles(self):
        edits = self.existing()
        edits.make_default("api")
        self.assertEqual(edits.default, ["web", "api"])
        edits.make_default("web")
        self.assertEqual(edits.default, ["api"])
        with self.assertRaisesRegex(self.rig.Refused, "loads in every launch"):
            edits.make_default("base")

    def test_editor_13_plugins_move_between_base_and_a_rig(self):
        edits = self.existing()
        edits.move_down("web", "b@m")
        self.assertEqual((edits.rigs["base"], edits.rigs["web"]), (["a@m"], ["b@m", "c@n"]))
        edits.move_up("web", "c@n")
        self.assertEqual((edits.rigs["base"], edits.rigs["web"]), (["a@m", "c@n"], ["b@m"]))
        edits.move_down("web", "e@o")
        self.assertEqual(edits.rigs["web"], ["b@m", "e@o"])
        edits.move_up("base", "f@o")
        self.assertEqual(edits.rigs["base"], ["a@m", "c@n", "f@o"])
        with self.assertRaisesRegex(self.rig.Refused, "on base already"):
            edits.move_up("web", "a@m")
        with self.assertRaisesRegex(self.rig.Refused, "Select the rig"):
            edits.move_down("base", "d@n")

    def test_editor_07_base_and_full_kept(self):
        edits = self.existing()
        for name in ("base", "full"):
            with self.assertRaisesRegex(self.rig.Refused, "can't be deleted"):
                edits.delete(name)
        edits.delete("web")
        self.assertNotIn("web", edits.rigs)
        self.assertEqual(edits.default, [])

    def test_editor_11_rename_carries_to_the_default(self):
        edits = self.existing()
        edits.rename("web", "front")
        self.assertEqual(edits.default, ["front"])
        self.assertEqual(edits.order(), ["base", "api", "front", "full"])
        for name in ("base", "full"):
            with self.assertRaisesRegex(self.rig.Refused, "can't be renamed"):
                edits.rename(name, "core")

    def test_editor_10_refused_rename_changes_nothing(self):
        edits = self.existing()
        for taken in ("api", "full"):
            with self.assertRaisesRegex(self.rig.Refused, "already a rig"):
                edits.rename("web", taken)
        self.assertIn("web", edits.rigs)

    def test_editor_12_rigs_listed_alphabetically_as_they_change(self):
        edits = self.existing()
        edits.create("zeta")
        edits.create("Alpha")
        self.assertEqual(edits.order(), ["base", "Alpha", "api", "web", "zeta", "full"])
        edits.rename("zeta", "beta")
        self.assertEqual(edits.order(), ["base", "Alpha", "api", "beta", "web", "full"])

    def test_editor_08_rules_kept_through_rename_and_save(self):
        rules = [{"path": "~/src/acme/"}, {"exists": ["**/*.tf"]}]
        config = {"default": [], "clones": {}, "rigs": {
            "base": {"plugins": ["b@m"]}, "web": {"plugins": ["a@m"], "rules": rules}, "api": {"plugins": []}}}
        edits = self.rig.RigEdits(config, [], [], [])
        edits.rename("web", "front")
        with tempfile.TemporaryDirectory() as home:
            previous, os.environ["HOME"] = os.environ["HOME"], home
            try:
                edits.save()
                import yaml
                saved = yaml.safe_load((Path(home) / ".rig" / "rigs.yml").read_text())
            finally:
                os.environ["HOME"] = previous
        self.assertEqual(saved["rigs"]["front"], {"plugins": ["a@m"], "rules": rules})
        self.assertEqual(saved["rigs"]["api"], {})

    def test_editor_15_rules_round_trip_through_text(self):
        import yaml
        edits = self.rig.RigEdits(three_rigs(), [], [], [])
        text = edits.rules_text("web")
        self.assertEqual(yaml.safe_load(text), [])
        self.assertTrue(text.startswith("# Rules for web:"))
        edits.dirty = False
        edits.set_rules("web", text.replace("[]\n", "- path: ~/src/web/\n  exists: package.json\n"))
        self.assertTrue(edits.dirty)
        self.assertEqual(edits.rules["web"], [{"path": "~/src/web/", "exists": "package.json"}])
        self.assertEqual(yaml.safe_load(edits.rules_text("web")), edits.rules["web"])
        edits.set_rules("web", "[]")
        self.assertNotIn("web", edits.rules)

    def test_editor_15_unchanged_rules_leave_the_edits_clean(self):
        config = three_rigs()
        config["rigs"]["web"]["rules"] = [{"path": "~/src/web/"}]
        edits = self.rig.RigEdits(config, [], [], [])
        edits.set_rules("web", edits.rules_text("web"))
        self.assertFalse(edits.dirty)

    def test_editor_15_rules_that_dont_hold_are_kept_for_the_next_edit(self):
        config = three_rigs()
        config["rigs"]["web"]["rules"] = [{"path": "~/src/web/"}]
        edits = self.rig.RigEdits(config, [], [], [])
        for wrong in ("- path: [unclosed\n", "- branch: main\n", "path: ~/src/\n"):
            with self.assertRaises(self.rig.Refused):
                edits.set_rules("web", wrong)
            self.assertEqual(edits.rules["web"], [{"path": "~/src/web/"}])
            self.assertEqual(edits.rules_text("web"), wrong)
        self.assertFalse(edits.dirty)
        edits.rename("web", "front")
        self.assertEqual(edits.rules_text("front"), "path: ~/src/\n")

    def test_editor_15_describes_each_shape_of_rule(self):
        describe = self.rig.describe_rule
        self.assertEqual(describe({"exists": ["a.json", "b.json"]}), "exists a.json b.json")
        self.assertEqual(describe({"exists": "a.json"}), "exists a.json")
        self.assertEqual(describe({"path": "~/src/web/"}), "path ~/src/web/")
        self.assertEqual(describe({"path": "~/src/web/", "exists": "a.json"}), "path ~/src/web/, exists a.json")

    def test_editor_15_base_and_full_take_no_rules(self):
        edits = self.rig.RigEdits(three_rigs(), [], [], [])
        for name in ("base", "full"):
            with self.assertRaises(self.rig.Refused):
                edits.rules_text(name)

    def test_editor_15_git_editor_first_then_visual_editor_vi(self):
        env = {k: v for k, v in os.environ.items() if k not in ("GIT_EDITOR", "VISUAL", "EDITOR")}
        with unittest.mock.patch.dict(os.environ, {**env, "GIT_EDITOR": "from-git"}, clear=True):
            self.assertEqual(self.rig.text_editor(), "from-git")
        with unittest.mock.patch.dict(os.environ, {**env, "PATH": "/nonexistent", "EDITOR": "ed"}, clear=True):
            self.assertEqual(self.rig.text_editor(), "ed")
        with unittest.mock.patch.dict(os.environ, {**env, "PATH": "/nonexistent", "VISUAL": "vis", "EDITOR": "ed"}, clear=True):
            self.assertEqual(self.rig.text_editor(), "vis")
        with unittest.mock.patch.dict(os.environ, {**env, "PATH": "/nonexistent"}, clear=True):
            self.assertEqual(self.rig.text_editor(), "vi")

    def test_editor_08_saved_in_alphabetical_order(self):
        config = {"default": ["web", "api"], "clones": {}, "rigs": {
            "web": {"plugins": ["z@m", "a@m"]}, "base": {"plugins": ["b@m"]}, "api": {"plugins": []}}}
        edits = self.rig.RigEdits(config, [], [], [])
        edits.toggle("base", "a@m", True)
        self.assertEqual(edits.rigs["base"], ["a@m", "b@m"])
        with tempfile.TemporaryDirectory() as home:
            previous, os.environ["HOME"] = os.environ["HOME"], home
            try:
                edits.save()
                import yaml
                saved = yaml.safe_load((Path(home) / ".rig" / "rigs.yml").read_text())
            finally:
                os.environ["HOME"] = previous
        self.assertEqual(list(saved["rigs"]), ["base", "api", "web"])
        self.assertEqual(saved["rigs"]["web"]["plugins"], ["a@m", "z@m"])
        self.assertEqual(saved["default"], ["api", "web"])

    def test_editor_05_editor_18_new_rig_name_checked(self):
        edits = self.existing()
        for taken in ("web", "full"):
            with self.assertRaisesRegex(self.rig.Refused, "already a rig"):
                edits.create(taken)
        with self.assertRaisesRegex(self.rig.Refused, "letters, digits"):
            edits.create("no spaces")


class Editor(unittest.IsolatedAsyncioTestCase):
    """The rig editor on screen, driven by keys and clicks."""

    rig = load_rig()

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = self._tmp.name

    def tearDown(self):
        os.environ["HOME"] = self._home
        self._tmp.cleanup()

    NAMED = ["a@m", "b@m", "c@n", "d@n"]

    def existing(self):
        return self.rig.RigEdits(three_rigs(), self.NAMED, [], self.NAMED)

    def saved(self) -> dict:
        import yaml
        return yaml.safe_load((Path(self._tmp.name) / ".rig" / "rigs.yml").read_text())

    def running(self, edits):
        app = self.rig.editor_app(edits)
        return app, app.run_test(size=(110, 30))

    def options(self, app) -> list[tuple[str, bool, bool]]:
        """(plugin, selected, locked) for each row of the plugins pane."""
        listing = app.screen.query_one("#plugins")
        rows = [listing.get_option_at_index(i) for i in range(listing.option_count)]
        return [(row.value, row.value in listing.selected, row.disabled) for row in rows]

    def rows(self, app) -> list[tuple[str, str | int]]:
        return [node.data for node in app.screen.query_one("#rigs").root.children]

    def test_setup_04a_groups_read_from_the_settings_file(self):
        path = Path(self._tmp.name) / ".claude" / "settings.json"
        (path.parent / "plugins").mkdir(parents=True)
        path.write_text(GROUPED_SETTINGS)
        (path.parent / "plugins" / "installed_plugins.json").write_text(
            json.dumps({"plugins": {i: [{"scope": "user"}] for i in INSTALLED}}))
        edits = self.rig.open_edits()
        self.assertEqual(edits.rigs["base"], ENABLED)
        edits.toggle("base", "e@o", False)
        self.assertEqual(edits.drafts(), [("o", ["e@o", "f@o"])])

    async def test_editor_01_base_at_the_top_full_at_the_bottom(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.rows(app), [("rig", "base"), ("rig", "api"), ("rig", "web"), ("rig", "full")])
            labels = [str(node.label) for node in app.screen.query_one("#rigs").root.children]
            self.assertEqual([label[-1] for label in labels], ["┐", "│", "│", "┘"])
            self.assertEqual([label.split()[0] for label in labels], ["base", "api", "★", "full"])
            self.assertTrue(labels[0].startswith("  base") and labels[1].startswith("    api"))
            self.assertEqual(app.screen.border_title, "rig setup")

    async def test_editor_03_space_and_click_toggle_plugins(self):
        edits = self.rig.RigEdits(None, ENABLED, [], INSTALLED)
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            self.assertIs(app.screen.focused, app.screen.query_one("#rigs"))
            await pilot.press("tab", "space")
            await pilot.pause()
            self.assertNotIn("a@m", edits.rigs["base"])
            row = [value for value, _, _ in self.options(app)].index("f@o")
            await pilot.click(app.screen.query_one("#plugins"), offset=(4, row + 1))
            await pilot.pause()
            self.assertIn("f@o", edits.rigs["base"])
            await pilot.press("s")
            await pilot.pause()
        self.assertEqual(self.saved()["rigs"]["base"], {"plugins": ["b@m", "c@n", "d@n", "e@o", "f@o"]})

    async def test_editor_04_base_box_then_the_rigs_own(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down")
            await pilot.pause()
            base_box = app.screen.query_one("#base-plugins")
            self.assertEqual((base_box.border_title, app.screen.query_one("#plugins").border_title), ("base", "api"))
            self.assertEqual([base_box.get_option_at_index(i).value for i in range(base_box.option_count)],
                             ["a@m", "b@m"])
            self.assertEqual([value for value, _, _ in self.options(app)], ["c@n", "d@n"])
            app.screen.query_one("#rigs").focus()
            await pilot.press("up")
            await pilot.pause()
            self.assertFalse(base_box.display)

    async def test_editor_04_toggling_a_base_plugin_moves_it_into_the_rig(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down")
            app.screen.query_one("#base-plugins").focus()
            await pilot.press("space")
            await pilot.pause()
            self.assertEqual((edits.rigs["base"], edits.rigs["api"]), (["b@m"], ["a@m", "d@n"]))
            listing = app.screen.query_one("#plugins")
            self.assertIs(app.screen.focused, listing)
            self.assertEqual(listing.get_option_at_index(listing.highlighted).value, "a@m")

    async def test_editor_04_a_toggle_keeps_the_rig_selected(self):
        """The rig stays selected after a toggle in either box, so the next key lands on it too: d deletes it."""
        for tabs, plugin in ((["tab"], "a@m"), (["tab", "tab"], "c@n")):
            with self.subTest(plugin=plugin):
                edits = self.existing()
                app, running = self.running(edits)
                async with running as pilot:
                    await pilot.pause()
                    await pilot.press("down", *tabs)
                    await pilot.pause()
                    await pilot.press("space")
                    await pilot.pause()
                    self.assertIn(plugin, edits.rigs["api"])
                    self.assertEqual(app.screen.current, ("rig", "api"))
                    self.assertEqual(app.screen.query_one("#plugins").border_title, "api")
                    await pilot.press("d")
                    await pilot.pause()
                    self.assertNotIn("api", edits.rigs)

    async def test_editor_03_j_and_k_move_as_down_and_up(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            rigs = app.screen.query_one("#rigs")
            rigs.focus()
            line = rigs.cursor_line
            await pilot.press("j")
            self.assertEqual(rigs.cursor_line, line + 1)
            await pilot.press("k")
            self.assertEqual(rigs.cursor_line, line)
            await pilot.press("j")
            base_box = app.screen.query_one("#base-plugins")
            base_box.focus()
            base_box.highlighted = 0
            await pilot.press("j", "j")
            await pilot.pause()
            listing = app.screen.query_one("#plugins")
            self.assertIs(app.screen.focused, listing)
            await pilot.press("k")
            self.assertIs(app.screen.focused, base_box)

    async def test_editor_04_arrows_cross_from_the_base_box_into_the_rigs(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down")
            base_box = app.screen.query_one("#base-plugins")
            base_box.focus()
            base_box.highlighted = 0
            await pilot.press("down", "down")
            await pilot.pause()
            listing = app.screen.query_one("#plugins")
            self.assertIs(app.screen.focused, listing)
            self.assertEqual(listing.highlighted, 0)
            await pilot.press("up")
            self.assertIs(app.screen.focused, base_box)

    async def test_editor_13_keys_move_a_plugin_down_and_back(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down")
            base_box = app.screen.query_one("#base-plugins")
            base_box.focus()
            base_box.highlighted = 0
            await pilot.press("greater_than_sign")
            await pilot.pause()
            self.assertEqual((edits.rigs["base"], edits.rigs["api"]), (["b@m"], ["a@m", "d@n"]))
            await pilot.press("less_than_sign")
            await pilot.pause()
            self.assertEqual((edits.rigs["base"], edits.rigs["api"]), (["a@m", "b@m"], ["d@n"]))

    async def test_editor_13_push_onto_base_from_base_and_space_named_in_the_footer(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            listing = app.screen.query_one("#plugins")
            listing.highlighted = [value for value, _, _ in self.options(app)].index("c@n")
            await pilot.press("less_than_sign")
            await pilot.pause()
            self.assertIn("c@n", edits.rigs["base"])
            self.assertIn("space", [binding.key for binding in type(listing).BINDINGS if binding.show])

    async def test_editor_14_d_dismisses_a_draft_for_good(self):
        edits = self.rig.RigEdits(None, ENABLED, [], INSTALLED)
        edits.toggle("base", "e@o", False)
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "down", "d", "s")
            await pilot.pause()
            self.assertEqual(self.rows(app), [("rig", "base"), ("rig", "full")])
        self.assertEqual(self.saved()["dismissed"], ["e@o", "f@o"])
        reopened = self.rig.RigEdits(self.rig.load_config(), ENABLED, [], INSTALLED)
        self.assertEqual(reopened.drafts(), [])

    async def test_editor_messages_replace_each_other(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            await pilot.press("d", "f2", "d")
            await pilot.pause()
            self.assertEqual(len(app._notifications), 1)

    async def test_launch_17_escape_takes_a_message_away_in_the_editor(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            await pilot.press("d")
            await pilot.pause()
            self.assertEqual(len(app._notifications), 1)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(len(app._notifications), 0)
            self.assertEqual(type(app.screen).__name__, "Editor")

    def stand_in_editor(self, written: str) -> str:
        """A GIT_EDITOR that writes `written` over the file it's given."""
        script = Path(self._tmp.name) / "editor.sh"
        script.write_text(f"#!/bin/sh\nprintf -- '{written}' > \"$1\"\n")
        script.chmod(0o755)
        return str(script)

    async def test_editor_15_r_edits_the_rules_and_names_them(self):
        app, running = self.running(self.existing())
        editor = self.stand_in_editor("- path: ~/src/web/\n")
        with unittest.mock.patch.dict(os.environ, {"GIT_EDITOR": editor}):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "down", "r")
                await pilot.pause()
                self.assertEqual(app.screen.query_one("#plugins").border_title, "web  default where path ~/src/web/")
                await pilot.press("s")
                await pilot.pause()
        self.assertEqual(self.saved()["rigs"]["web"]["rules"], [{"path": "~/src/web/"}])

    async def test_editor_15_rules_that_dont_hold_say_why(self):
        app, running = self.running(self.existing())
        editor = self.stand_in_editor("- branch: main\n")
        with unittest.mock.patch.dict(os.environ, {"GIT_EDITOR": editor}):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "down", "r")
                await pilot.pause()
                [message] = [n.message for n in app._notifications]
                self.assertIn("nothing else", message)
                self.assertEqual(app.screen.query_one("#plugins").border_title, "web")

    def rules_box(self, app) -> tuple[str, str]:
        """The rules box's title and its text."""
        box = app.screen.query_one("#rules")
        return box.border_title, str(box.content)

    async def test_editor_16_rules_box_shows_the_rules_read_only_over_the_file(self):
        config = three_rigs()
        config["rigs"]["web"]["rules"] = [{"path": "~/src/web/", "exists": ["package.json"]}]
        self.rig.save_config(config)
        app, running = self.running(self.rig.RigEdits(self.rig.load_config(), self.NAMED, [], self.NAMED))
        async with running as pilot:
            await pilot.pause()
            title, text = self.rules_box(app)
            self.assertIn("base loads in every launch", text)
            await pilot.press("down", "down")
            await pilot.pause()
            title, text = self.rules_box(app)
            self.assertEqual(title, "rules")
            self.assertEqual(text.splitlines(), ["- path: ~/src/web/", "  exists:", "  - package.json", "~/.rig/rigs.yml"])
            link = app.screen.query_one("#rules").content.get_style_at_offset(app.console, len(text) - 1).link
            self.assertEqual(link, (Path(self._tmp.name) / ".rig" / "rigs.yml").resolve().as_uri())
            await pilot.press("up")
            await pilot.pause()
            self.assertIn("none: r adds them", self.rules_box(app)[1])

    async def test_editor_16_rules_box_marks_rules_not_yet_saved(self):
        app, running = self.running(self.existing())
        editor = self.stand_in_editor("- path: ~/src/web/\n")
        with unittest.mock.patch.dict(os.environ, {"GIT_EDITOR": editor}):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "down", "r")
                await pilot.pause()
                title, text = self.rules_box(app)
                self.assertEqual(title, "rules, unsaved")
                self.assertIn("~/.rig/rigs.yml, once s writes it", text)
                await pilot.press("s")
                await pilot.pause()
                self.assertEqual(self.rules_box(app)[0], "rules")

    async def test_editor_17_a_change_to_the_file_is_taken_up(self):
        self.rig.save_config(three_rigs())
        app, running = self.running(self.rig.RigEdits(self.rig.load_config(), self.NAMED, [], self.NAMED))
        async with running as pilot:
            await pilot.pause()
            config = three_rigs()
            config["rigs"]["web"]["rules"] = [{"path": "~/src/web/"}]
            self.rig.save_config(config)
            app.screen.check_file()
            await pilot.press("down", "down")
            await pilot.pause()
            self.assertEqual(self.rules_box(app)[1].splitlines()[0], "- path: ~/src/web/")

    async def test_editor_17_a_move_made_as_the_file_is_taken_up_stands(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            app.screen.rebuild()
            app.screen.query_one("#rigs").action_cursor_down()
            await pilot.pause()
            await pilot.pause()
            self.assertEqual(app.screen.current, ("rig", "api"))

    async def test_editor_17_unsaved_changes_are_kept_and_the_change_named(self):
        self.rig.save_config(three_rigs())
        app, running = self.running(self.rig.RigEdits(self.rig.load_config(), self.NAMED, [], self.NAMED))
        async with running as pilot:
            await pilot.pause()
            await pilot.press("down", "space")
            await pilot.pause()
            config = three_rigs()
            config["rigs"]["web"]["rules"] = [{"path": "~/src/web/"}]
            self.rig.save_config(config)
            app.screen.check_file()
            await pilot.pause()
            self.assertIn("changed outside the editor", [n.message for n in app._notifications][-1])
            await pilot.press("down")
            await pilot.pause()
            self.assertIn("none: r adds them", self.rules_box(app)[1])

    async def test_editor_06_shows_what_a_plain_launch_loads(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(app.screen.query_one("#rigs").border_subtitle, "a launch loads base + web")

    async def test_editor_02_full_shows_every_installed_plugin_locked(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "down", "down")
            await pilot.pause()
            self.assertEqual(self.options(app), [(p, True, True) for p in self.NAMED])

    async def test_pin_12_editor_marks_pinned_plugins(self):
        app, running = self.running(self.rig.RigEdits(three_rigs(), self.NAMED, [], self.NAMED, {"b"}))
        async with running as pilot:
            await pilot.pause()
            listing = app.screen.query_one("#plugins")
            prompts = [str(listing.get_option_at_index(i).prompt) for i in range(listing.option_count)]
            self.assertEqual(prompts, ["a@m", "📌 b@m", "c@n", "d@n"])

    async def test_setup_04_draft_kept_from_the_editor(self):
        edits = self.rig.RigEdits(None, ENABLED, [], INSTALLED)
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("tab", "down", "down", "space", "down", "space", "down", "space")
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "down", "s")
            await pilot.pause()
            self.assertEqual(app.screen.query_one("#name").value, "n")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(self.rows(app), [("rig", "base"), ("rig", "n"), ("heading", 0), ("draft", 0), ("rig", "full")])
            self.assertFalse((Path(self._tmp.name) / ".rig" / "rigs.yml").exists())
            self.assertTrue(edits.dirty)
            await pilot.press("s")
            await pilot.pause()
        rigs = self.saved()["rigs"]
        self.assertEqual(rigs["n"], {"plugins": ["c@n", "d@n"]})
        self.assertNotIn("o", rigs)

    async def test_editor_new_rig_from_keys(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("n")
            await pilot.pause()
            await pilot.press(*"tools", "enter")
            await pilot.pause()
            self.assertEqual(self.rows(app)[2], ("rig", "tools"))
        self.assertEqual(edits.rigs["tools"], [])

    async def test_editor_10_double_click_opens_a_rig_for_renaming(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.double_click("#rigs", offset=(8, 2))
            await pilot.pause()
            name = app.screen.query_one("#name")
            self.assertEqual(name.value, "api")
            name.value = "back"
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(self.rows(app), [("rig", "base"), ("rig", "back"), ("rig", "web"), ("rig", "full")])

    async def test_setup_04_s_names_a_draft_and_keeps_it(self):
        edits = self.rig.RigEdits(None, ENABLED, [], INSTALLED)
        edits.toggle("base", "e@o", False)
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "down", "s")
            await pilot.pause()
            self.assertEqual(app.screen.query_one("#name").value, "o")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(edits.rigs["o"], ["e@o", "f@o"])
            self.assertFalse((Path(self._tmp.name) / ".rig" / "rigs.yml").exists())
            await pilot.press("s")
            await pilot.pause()
        self.assertEqual(self.saved()["rigs"]["o"], {"plugins": ["e@o", "f@o"]})

    async def test_editor_10_f2_opens_a_rig_for_renaming(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "f2")
            await pilot.pause()
            self.assertEqual(app.screen.query_one("#name").value, "api")

    async def test_editor_06_default_from_keys(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            app.screen.query_one("#rigs").focus()
            await pilot.press("down", "space")
            await pilot.pause()
            self.assertEqual(edits.default, ["web", "api"])
            await pilot.press("space")
            await pilot.pause()
        self.assertEqual(edits.default, ["web"])

    async def test_editor_07_d_deletes_the_selected_rig_and_x_does_nothing(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("down", "x")
            await pilot.pause()
            self.assertIn("api", edits.rigs)
            await pilot.press("d")
            await pilot.pause()
        self.assertNotIn("api", edits.rigs)

    async def test_editor_07_refusals_shown(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("d")
            await pilot.pause()
            self.assertIn("base", edits.rigs)
            self.assertIn("can't be deleted", str(list(app._notifications)[0].message))
            await pilot.press("f2")
            await pilot.pause()
            self.assertIn("can't be renamed", str(list(app._notifications)[0].message))

    async def test_editor_09_quit_with_unsaved_changes_saves_by_default(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("tab", "space", "q")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "SaveOnQuit")
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "Editor")
            await pilot.press("q", "q")
            await pilot.pause()
            self.assertFalse(app.is_running)
        self.assertEqual(self.saved()["rigs"]["base"], {"plugins": ["b@m"]})

    async def test_editor_dropped_keys_do_nothing(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("enter", "e", "delete", "escape", "tab", "enter", "shift+up", "ctrl+s")
            await pilot.pause()
            self.assertTrue(app.is_running)
            self.assertEqual(type(app.screen).__name__, "Editor")
            self.assertEqual(edits.rigs, {name: rig["plugins"] for name, rig in three_rigs()["rigs"].items()})
            self.assertFalse((Path(self._tmp.name) / ".rig" / "rigs.yml").exists())

    async def test_editor_09_q_twice_saves_and_quits(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            await pilot.press("tab", "space", "q", "q")
            await pilot.pause()
            self.assertFalse(app.is_running)
        self.assertEqual(self.saved()["rigs"]["base"], {"plugins": ["b@m"]})

    async def test_editor_09_quit_can_discard(self):
        edits = self.existing()
        app, running = self.running(edits)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("tab", "space", "q", "d")
            await pilot.pause()
            self.assertFalse(app.is_running)
        self.assertFalse((Path(self._tmp.name) / ".rig" / "rigs.yml").exists())

    async def test_editor_09_quit_without_changes_asks_nothing(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            await pilot.press("q")
            await pilot.pause()
            self.assertFalse(app.is_running)
        self.assertFalse((Path(self._tmp.name) / ".rig" / "rigs.yml").exists())

    async def test_editor_08_save_key(self):
        app, running = self.running(self.existing())
        async with running as pilot:
            await pilot.pause()
            await pilot.press("tab", "space", "s", "q")
            await pilot.pause()
            self.assertFalse(app.is_running)
        self.assertEqual(self.saved()["rigs"]["base"], {"plugins": ["b@m"]})


class Picker(unittest.IsolatedAsyncioTestCase):
    """The --select picker on screen, driven by keys and clicks."""

    rig = load_rig()
    RIGS = {"base": {"plugins": ["a@m", "inrig@m"]}, "web": {"plugins": ["here@m", "z@m"]}}
    INSTALLED = ["a@m", "here@m", "inrig@m", "outside@m"]

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._home = os.environ.get("HOME")
        os.environ["HOME"] = self._tmp.name

    def tearDown(self):
        os.environ["HOME"] = self._home
        self._tmp.cleanup()

    def running(self, selected=("web",), confirm=False, extra=(), **tools):
        pin = lambda name: {"plugin": name, "path": f"/src/{name}", "pinned_at": "2026-01-01T00:00:00+00:00"}
        pins = [pin("inrig"), pin("here"), pin("outside"), *map(pin, extra)]
        self.rig.write_pins(pins)
        plan_for = lambda names, *picks: self.rig.plan(names, self.RIGS, set(self.INSTALLED), pins, Path("/src/here"), *picks)
        columns = [{"name": name, "default": name == "web",
                    "plugins": self.INSTALLED if name == "full" else self.RIGS[name]["plugins"]}
                   for name in self.rig.rig_order(self.RIGS)]
        initial = plan_for(list(selected))
        notice, focus = self.rig.confirmation(initial, self.rig.graph_of(columns, self.INSTALLED, pins).rows) \
            if confirm else ("", None)
        self.notice = notice
        app = self.rig.select_app(plan_for, columns, self.INSTALLED, pins, initial, False, "rig --select", notice, focus,
                                  confirm, **tools)
        self.layout = app.LAYOUT
        return app, app.run_test(size=(110, 30))

    def summary(self, app) -> str:
        return str(app.query_one("#summary").render())

    def lines(self, app) -> list[str]:
        return [line.rstrip() for line in str(app.query_one("#graph").render()).splitlines()]

    def legend(self, app) -> str:
        from rich.text import Text
        return Text.from_markup(str(app.query_one("#scroll").border_title)).plain

    def choices(self, app) -> dict[str, bool]:
        return {pin["plugin"]: load for pin, load in app.return_value[1]}

    def x_of(self, column: int) -> int:
        """A terminal column inside the graph's column: -1 the plugin's name, 0.. a rig."""
        at = 0
        for text, piece in self.layout.header():
            if piece == column and text.strip():
                return at + 1
            at += self.rig.cells(text)

    def name_style(self, app, name: str) -> str:
        """The style on a plugin's name in the picker's graph."""
        line = next(line for line in app.query_one("#graph").render().split("\n") if f" {name}" in line.plain)
        at = line.plain.index(name)
        return " ".join(str(span.style) for span in line.spans if span.start <= at < span.end)

    async def test_pin_15_a_pin_with_no_installed_copy_shows_loading(self):
        app, running = self.running(extra=("mod",))
        async with running as pilot:
            await pilot.pause()
            self.assertNotIn(self.rig.MUTED, self.name_style(app, "mod"))
            self.assertIn(self.rig.MUTED, self.name_style(app, "outside@m"))
            app.pin_choices["/src/mod"] = False
            self.assertIn(self.rig.MUTED, self.name_style(app, "mod"))

    async def test_launch_05_opened_unasked_says_why_with_the_cursor_on_the_pin(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.notice.splitlines(), [
                "📌 outside isn't in these rigs, so its checkout loads only if you choose it.",
                "installs at launch: z@m",
                "Enter on a row changes it; g goes, c cancels."])
            self.assertEqual([n.message for n in app._notifications], [self.notice])
            self.assertEqual(type(app.screen).__name__, "LiveWarning")
            details = str(app.screen.query_one("#pin-details").render())
            self.assertIn("This session skips it:", details)
            self.assertIn("📌 here  /src/here  the installed copy loads", details)
            self.assertEqual(app.focused.id, "keep")
            await pilot.press("enter")
            await pilot.pause()
            picker = app.query_one("#graph")
            self.assertEqual(self.layout.rows[picker.row], "here@m")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            await pilot.press("escape", "g")
        self.assertEqual(app.return_value[0], ["web"])
        self.assertEqual(self.choices(app), {"inrig": True, "here": False, "outside": False})

    async def test_launch_05_a_dialog_over_the_picker_shows_the_notice_once(self):
        from textual.widgets._toast import Toast
        app, _ = self.running(confirm=True)
        async with app.run_test(size=(110, 30), notifications=True) as pilot:
            await pilot.pause()
            await pilot.press("enter", "enter")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            shown = lambda screen: [toast.display for toast in screen.query(Toast)]
            self.assertEqual([shown(screen) for screen in app.screen_stack], [[False], [True]])
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(shown(app.screen), [True])

    async def test_pin_13_the_dialog_is_wide_enough_for_its_buttons(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("enter", "enter")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            inside = app.screen.query_one("#pin-buttons").content_region
            labels = {button.id: str(button.label) for button in app.screen.query("Button")}
            self.assertEqual(labels, {"unpin": "unpin", "toggle": "leave out", "pin-load": "load checkout"})
            for button in app.screen.query("Button"):
                self.assertEqual(button.region.intersection(inside), button.region, button.id)

    async def test_pin_07_ignore_on_the_warning_loads_the_checkout(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#ignore")
            await pilot.pause()
            self.assertNotEqual(type(app.screen).__name__, "LiveWarning")
            self.assertIn("❗ = live checkout", self.legend(app))
            await pilot.press("g")
        self.assertEqual(self.choices(app), {"inrig": True, "here": True, "outside": False})

    async def test_pin_07_the_warnings_keys(self):
        for key, choice in (("i", True), ("o", False)):
            with self.subTest(key=key):
                app, running = self.running(confirm=True)
                async with running as pilot:
                    await pilot.pause()
                    await pilot.press(key)
                    await pilot.pause()
                    self.assertNotEqual(type(app.screen).__name__, "LiveWarning")
                    await pilot.press("g")
                self.assertEqual(self.choices(app), {"inrig": True, "here": choice, "outside": False})

    async def test_pin_13_the_dialogs_keys(self):
        def underlined(app) -> dict[str, str]:
            return {b.id: "".join(b.label.plain[s.start:s.end] for s in b.label.spans if "u" in str(s.style).split())
                    for b in app.screen.query("Button")}
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("down", "down", "down", "enter")
            await pilot.pause()
            self.assertEqual(underlined(app), {"unpin": "u", "toggle": "l", "pin-load": "c"})
            await pilot.press("c")
            await pilot.pause()
            self.assertTrue(app.load(app.offer("here@m")))
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("l")
            await pilot.pause()
            self.assertEqual(app.current.removed, ["here@m"])
            await pilot.press("enter")
            await pilot.pause()
            await pilot.press("u")
            await pilot.pause()
            self.assertIsNone(app.offer("here@m"))

    async def test_pin_07_g_on_the_warning_goes_with_the_checkout_skipped(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("g")
        self.assertEqual(self.choices(app), {"inrig": True, "here": False, "outside": False})

    def tabs(self, app) -> list[str]:
        from textual.widgets import Tab
        return [str(tab.label) for tab in app.query(Tab)]

    async def test_tool_09_a_tab_for_each_tool_t_and_a_click_choose(self):
        from textual.color import Color
        outline = lambda: app.screen.styles.border_top
        app, running = self.running(tools=["claude", "codex", "grok"], tool="grok", detected=True)
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.tabs(app), ["Claude Code", "Codex", "Grok Build"])
            self.assertEqual(app.query_one("#tools").active, "tool-grok")
            self.assertFalse(app.query_one("#sandbox").display)
            self.assertEqual(outline(), ("round", Color.parse("#ffffff")))
            await pilot.press("t")
            await pilot.pause()
            self.assertEqual(app.tool, "claude")
            self.assertEqual(outline(), ("round", Color.parse("#d97757")))
            self.assertTrue(app.query_one("#sandbox").display)
            await pilot.press("t")
            await pilot.pause()
            self.assertEqual(app.tool, "codex")
            self.assertEqual(outline(), ("round", Color.parse("#8b93ff")))
            self.assertFalse(app.query_one("#sandbox").display)
            await pilot.click("#tool-codex")
            await pilot.pause()
            self.assertEqual(app.tool, "codex")
            await pilot.press("g")
        self.assertEqual(app.tool, "codex")
        self.assertEqual(app.return_value[0], ["web"])

    async def test_tool_09_the_tabs_hold_the_focus_first_and_down_goes_to_the_graph(self):
        from textual.color import Color
        app, running = self.running(tools=["claude", "codex", "grok"], tool="claude", detected=True)
        tabs = lambda: app.query_one("#tools")
        async with running as pilot:
            await pilot.pause()
            self.assertIs(app.focused, tabs())
            for key, tool in [("right", "codex"), ("tab", "grok"), ("tab", "claude"), ("shift+tab", "grok"),
                              ("left", "codex")]:
                await pilot.press(key)
                await pilot.pause()
                self.assertEqual(app.tool, tool, key)
            await pilot.press("left")
            await pilot.pause()
            colors = [app.screen.styles.border_top, app.query_one("#scroll").styles.border_top]
            self.assertEqual(colors, [("round", Color.parse("#d97757"))] * 2)
            self.assertEqual(app.query_one("#launch").styles.background, Color.parse("#d97757"))
            self.assertIn("go Claude Code", app.query_one("#launch").render().plain)
            for key in ["down", "j", "enter", "space"]:
                tabs().focus()
                await pilot.press(key)
                await pilot.pause()
                self.assertIs(app.focused, app.query_one("#graph"), key)
            self.assertEqual(app.tool, "claude")
            await pilot.press("up")
            await pilot.pause()
            self.assertIs(app.focused, tabs())
            await pilot.press("j", "k")
            await pilot.pause()
            self.assertIs(app.focused, tabs())
            await pilot.press("c")

    async def test_launch_10_e_on_the_tool_tabs_leaves_for_the_editor_with_the_tool_chosen(self):
        app, running = self.running(tools=["claude", "codex", "grok"], tool="claude", detected=True)
        async with running as pilot:
            await pilot.pause()
            self.assertIs(app.focused, app.query_one("#tools"))
            await pilot.press("right", "e")
        self.assertEqual(app.return_value[0], "edit")
        self.assertEqual(app.tool, "codex")

    async def test_tool_09_one_tool_leaves_the_focus_on_the_graph(self):
        app, running = self.running(tools=["codex"], tool="codex", detected=True)
        async with running as pilot:
            await pilot.pause()
            self.assertIs(app.focused, app.query_one("#graph"))
            self.assertIn("go Codex", app.query_one("#launch").render().plain)
            await pilot.press("c")

    async def test_tool_09_one_tool_shows_alone_read_only_marked_detected(self):
        app, running = self.running(tools=["codex"], tool="codex", detected=True)
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.tabs(app), ["Codex  detected"])
            await pilot.press("t")
            await pilot.pause()
            self.assertEqual(app.tool, "codex")
            await pilot.press("g")
        self.assertEqual(app.tool, "codex")

    async def test_tool_09_a_named_tool_shows_alone_unmarked(self):
        app, running = self.running(tools=["claude"], tool="claude", detected=False)
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.tabs(app), ["Claude Code"])
            self.assertTrue(app.query_one("#sandbox").display)

    async def test_launch_05_c_cancels(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            await pilot.press("c")
        self.assertIsNone(app.return_value)

    async def test_launch_17_escape_takes_the_message_away_then_cancels(self):
        app, running = self.running(confirm=True)
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(len(app._notifications), 1)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "Screen")
            self.assertEqual(len(app._notifications), 1)
            await pilot.press("escape")
            await pilot.pause()
            self.assertEqual(len(app._notifications), 0)
            self.assertTrue(app.is_running)
            await pilot.press("escape")
        self.assertIsNone(app.return_value)

    def test_launch_05_nothing_left_open_says_nothing_but_the_keys(self):
        pins = [{"plugin": "inrig", "path": "/src/inrig", "pinned_at": "2026-01-01T00:00:00+00:00"}]
        current = self.rig.plan([], self.RIGS, set(self.INSTALLED), pins, Path("/elsewhere"))
        self.assertEqual(self.rig.confirmation(current, ["a@m", "inrig@m"]),
                         ("Enter on a row changes it; g goes, c cancels.", None))

    async def test_launch_07_the_graph_with_full_and_the_pins(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            lines = self.lines(app)
            self.assertEqual(lines, ["   plugin     base  ★web  full",
                                     "               ✓     ✓",
                                     "   a@m         ●     ·     ●",
                                     "📌 inrig@m     ●     ·     ●",
                                     "📌 here@m      ·     ●     ●",
                                     "   z@m         ·     ●     ·    installs at launch",
                                     "📌 outside@m   ·     ·     ●"])
            self.assertEqual(lines[0], self.layout.text().splitlines()[0])
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("g")
        self.assertEqual(app.return_value[0], ["web"])
        self.assertEqual(self.choices(app), {"inrig": True, "here": False, "outside": False})

    async def test_launch_07_header_names_the_command_and_rows_never_wrap(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            self.assertEqual((app.screen.border_title, app.screen.border_subtitle), ("rig select", "rig --select"))
            await pilot.resize_terminal(40, 30)
            await pilot.pause()
            graph = app.query_one("#graph")
            self.assertEqual(graph.size.width, max(self.rig.cells(line) for line in self.lines(app)))
            self.assertEqual(graph.size.height, len(self.layout.rows) + 2)

    def test_launch_07_invocation_is_the_command_line_typed(self):
        argv = sys.argv
        try:
            for typed, shown in ((["rig", "--select"], "rig --select"), (["rig", "use", "web", "--select"], "rig use web --select"),
                                 (["rig", "claude", "--select"], "claude --select")):
                sys.argv = typed
                self.assertEqual(self.rig.invocation(), shown)
        finally:
            sys.argv = argv

    async def test_launch_07_tab_runs_across_the_rigs(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            graph = app.query_one("#graph")
            await pilot.press("tab")
            self.assertEqual(graph.column, 2)
            await pilot.press("tab")
            self.assertEqual(graph.column, 1)
            await pilot.press("shift+tab")
            self.assertEqual(graph.column, 2)
            self.assertIs(app.focused, graph)

    async def test_launch_07_hjkl_move_as_the_arrows_do(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            graph = app.query_one("#graph")
            self.assertEqual(graph.row, self.rig.RIGS)
            await pilot.press("j", "j")
            self.assertEqual(graph.row, 1)
            await pilot.press("k", "k", "k")
            self.assertEqual(graph.row, self.rig.RIGS)
            column = graph.column
            await pilot.press("l")
            self.assertEqual(graph.column, column + 1)
            await pilot.press("h")
            self.assertEqual(graph.column, column)
            await pilot.press("j", "l")
            self.assertEqual((graph.row, graph.column), (self.rig.RIGS, column))
            await pilot.press("c")

    async def test_launch_07_keys_toggle_rigs_and_never_reach_base(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("space", "right", "space")
            self.assertEqual(self.summary(app), "all 4 plugins")
            await pilot.press("left", "left", "left", "space")
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            self.assertEqual(app.query_one("#graph").column, 1)
            await pilot.press("g")
        self.assertEqual(app.return_value[0], ["web"])

    async def test_launch_07_full_goes_alone(self):
        app, running = self.running(selected=("web",))
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(2), 0))
            self.assertEqual(self.summary(app), "all 4 plugins")
            await pilot.click("#graph", offset=(self.x_of(1), 0))
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("g")
        self.assertEqual(app.return_value[0], ["web"])

    async def test_launch_07_a_click_on_base_toggles_nothing(self):
        app, running = self.running(selected=())
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(0), 0))
            self.assertEqual(self.summary(app), "base: 2 plugins")
            await pilot.press("g")
        self.assertEqual(app.return_value[0], [])

    async def test_launch_11_a_click_on_a_row_picks_or_drops_its_plugin(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(-1), 6))
            await pilot.click("#toggle")
            self.assertEqual(self.summary(app), "base + web + outside@m: 5 plugins")
            self.assertEqual([app.state(c) for c in range(3)], ["on", "on", "off"])
            await pilot.click("#graph", offset=(self.x_of(-1), 2))
            self.assertEqual(self.summary(app), "base + web + outside@m - a@m: 4 plugins")
            self.assertEqual(app.state(0), "partial")
            self.assertEqual(self.lines(app)[1].split()[:2], ["◐", "✓"])
            await pilot.press("g")
        self.assertEqual(app.return_value[2:], (["outside@m"], ["a@m"]))

    async def test_launch_11_a_partly_loaded_rig_comes_in_whole(self):
        app, running = self.running(selected=())
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(-1), 4))
            await pilot.click("#toggle")
            self.assertEqual(self.summary(app), "base + here@m: 3 plugins")
            self.assertEqual(app.state(1), "partial")
            await pilot.click("#graph", offset=(self.x_of(1), 0))
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("down", "enter", "left", "space")
            self.assertEqual(self.summary(app), "base - a@m: 1 plugin")
            await pilot.click("#graph", offset=(self.x_of(0), 0))
            self.assertEqual(self.summary(app), "base: 2 plugins")
            await pilot.press("g")
        self.assertEqual(app.return_value[2:], ([], []))

    async def test_pin_13_the_dialog_loads_or_skips_the_checkout(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("down", "down", "down", "enter")
            await pilot.pause()
            self.assertEqual(str(app.screen.query_one("#pin-load").label), "load checkout")
            self.assertIn("launching in or above this checkout", str(app.screen.query_one("#pin-details").render()))
            await pilot.click("#pin-load")
            await pilot.press("enter")
            await pilot.pause()
            self.assertEqual(str(app.screen.query_one("#pin-load").label), "skip checkout")
            await pilot.press("escape")
            await pilot.press("down", "down", "enter")
            await pilot.pause()
            await pilot.click("#pin-load")
            await pilot.press("up", "up", "up", "enter")
            await pilot.pause()
            self.assertEqual(len(app.screen.query("#pin-load")), 0)
            await pilot.press("escape", "g")
        self.assertEqual(self.choices(app), {"inrig": True, "here": True, "outside": True})

    async def test_pin_17_p_pins_the_checkout_a_name_resolves_to(self):
        checkout = Path(self._tmp.name) / "src" / "a"
        (checkout / ".claude-plugin").mkdir(parents=True)
        (checkout / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "a"}))
        app, running = self.running()
        with unittest.mock.patch.object(self.rig, "resolve_name", return_value=checkout):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "p")
                await pilot.pause()
                self.assertNotEqual(type(app.screen).__name__, "FolderBrowser")
                self.assertIn(f"{self.rig.PIN} a", self.lines(app)[2])
                await pilot.press("p")
                await pilot.pause()
                self.assertEqual(type(app.screen).__name__, "PinDialog")
                await pilot.press("escape", "g")
        self.assertEqual(self.choices(app)["a"], True)
        self.assertIn(str(checkout.resolve()), [pin["path"] for pin in self.rig.read_pins()])

    async def test_cli_01_and_02_pinning_in_the_picker_switches_the_command(self):
        home = Path(self._tmp.name)
        checkout = home / "src" / "a"
        (checkout / ".claude-plugin").mkdir(parents=True)
        (checkout / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "a"}))
        (checkout / "plugin.yml").write_text("cli:\n  invoke: sh run.sh\n")
        (checkout / "run.sh").write_text("echo checkout\n")
        said = lambda: subprocess.run([home / ".local" / "bin" / "a"], capture_output=True, text=True)
        app, running = self.running()
        with unittest.mock.patch.object(self.rig, "resolve_name", return_value=checkout):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "p")
                await pilot.pause()
                self.assertEqual(said().stdout, "checkout\n")
                self.assertIn("a now runs the copy your pins choose", "\n".join(n.message for n in app._notifications))
                await pilot.press("p")
                await pilot.pause()
                await pilot.press("enter")
                await pilot.pause()
                self.assertIn("the a plugin isn't installed", said().stderr)
                await pilot.press("c")

    async def test_pin_18_the_browser_pins_only_the_rows_plugin(self):
        home = Path(self._tmp.name)
        for folder, name in (("aaa", None), ("other", "z"), ("plug", "a")):
            (home / folder).mkdir()
            if name:
                (home / folder / ".claude-plugin").mkdir()
                (home / folder / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
        app, running = self.running()
        unresolved = self.rig.Unresolved("a comes from nowhere. Pin it by path: rig pin <path>")
        with unittest.mock.patch.object(self.rig, "resolve_name", side_effect=unresolved):
            async with running as pilot:
                await pilot.pause()
                await pilot.press("down", "p")
                await pilot.pause(0.3)
                self.assertEqual(type(app.screen).__name__, "FolderBrowser")
                self.assertIn("comes from nowhere", str(app.screen.query_one("#browse-why").render()))
                refused = lambda: str(app.screen.query_one("#browse-refused").render())
                await pilot.press("down", "p")
                self.assertIn("aaa holds no plugin manifest", refused())
                await pilot.press("down", "p")
                self.assertIn("other holds z, not a", refused())
                await pilot.press("g")
                self.assertEqual(type(app.screen).__name__, "FolderBrowser")
                await pilot.press("down")
                await pilot.click("#pin-folder")
                await pilot.pause()
                self.assertNotEqual(type(app.screen).__name__, "FolderBrowser")
                await pilot.press("g")
        self.assertEqual({pin["plugin"]: pin["path"] for pin in self.rig.read_pins()}["a"], str((home / "plug").resolve()))

    async def test_launch_07_e_leaves_for_the_editor_with_the_rigs_chosen(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("right", "space", "e")
        self.assertEqual(app.return_value, ("edit", ["full"], [], []))

    def test_launch_20_a_key_is_a_letter_of_the_action_or_in_front_of_it(self):
        for key, action, drawn in (("t", "tool", ("", "t", "ool")), ("e", "edit rigs", ("", "e", "dit rigs")),
                                   ("q", "save and quit", ("save and ", "q", "uit")),
                                   ("c", "cancel", ("", "c", "ancel")), ("d", "delete", ("", "d", "elete")),
                                   ("e", "delete", ("", "e", " delete")), ("space", "toggle", ("", "space", " toggle")),
                                   (">", "pull", ("", ">", " pull"))):
            with self.subTest(key=key, action=action):
                self.assertEqual(self.rig.shortcut(key, action), drawn)

    async def test_launch_20_the_footers_underline_the_keys(self):
        def drawn(app) -> dict[str, str]:
            """Each footer action as it reads, with the letters it underlines."""
            texts = [key.render() for key in app.screen.query("FooterKey")]
            return {text.plain.strip(): "".join(text.plain[span.start:span.end] for span in text.spans
                                                if "underline" in str(span.style)) for text in texts}
        app, running = self.running(tools=["claude", "codex"], tool="claude")
        async with running as pilot:
            await pilot.pause()
            await pilot.pause()
            self.assertEqual({k: v for k, v in drawn(app).items() if k in ("tool", "edit rigs", "cancel")},
                             {"tool": "t", "edit rigs": "e", "cancel": "c"})
            await pilot.press("q")
            await pilot.pause()
            self.assertTrue(app.is_running, "q is no key of the picker's")
        editor = self.rig.editor_app(self.rig.RigEdits(three_rigs(), ["a@m"], [], ["a@m"]))
        async with editor.run_test(size=(110, 30)) as pilot:
            await pilot.pause()
            await pilot.pause()
            self.assertEqual({k: v for k, v in drawn(editor).items() if k in ("save", "delete", "f2 rename")},
                             {"save": "s", "delete": "d", "f2 rename": ""})

    async def test_launch_13_the_rocket_at_the_end_of_the_footer_launches(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            rocket, footer = app.query_one("#launch"), app.query_one("Footer")
            self.assertTrue(str(rocket.render()).startswith(" go "))
            self.assertIn("🚀", str(rocket.render()))
            self.assertEqual(rocket.region.right, footer.region.right + rocket.region.width)
            self.assertEqual(rocket.region.y, footer.region.y)
            first = rocket.tick
            lit = rocket.lit
            self.assertIn(">" * self.rig.COUNTDOWN_CELLS + " 🚀", str(rocket.render()))
            await pilot.pause(self.rig.COUNTDOWN_STEP * 1.5)
            self.assertEqual(rocket.lit, lit + 1)
            self.assertGreater(rocket.tick, first)
            # pilot.click measures the screen less its border, so it can't reach the bar on the border's inner edge
            rocket.on_click()
            await pilot.pause()
        self.assertEqual(app.return_value[0], ["web"])

    async def test_launch_11_partly_loaded_named_in_the_legend_only_while_a_rig_is(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            self.assertNotIn("◐ = part", self.legend(app))
            await pilot.press("down", "enter")
            self.assertEqual(self.legend(app), "★ = default  ✓ = loads  ◐ = part")
            await pilot.press("enter")
            self.assertNotIn("◐ = part", self.legend(app))

    async def test_pin_13_a_click_on_a_pin_opens_it_and_escape_or_the_x_closes_it(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            pin_x = self.rig.cells("inrig@m ")
            await pilot.click("#graph", offset=(pin_x, 3))
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            self.assertEqual(app.focused.id, "unpin")
            details = str(app.screen.query_one("#pin-details").render())
            self.assertIn("/src/inrig", details)
            self.assertIn("in these rigs, so the checkout loads", details)
            await pilot.press("escape")
            self.assertNotEqual(type(app.screen).__name__, "PinDialog")
            await pilot.click("#graph", offset=(pin_x, 3))
            await pilot.pause()
            await pilot.click("#pin-close")
            await pilot.pause()
            self.assertNotEqual(type(app.screen).__name__, "PinDialog")
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("g")
        self.assertEqual(self.choices(app), {"inrig": True, "here": False, "outside": False})
        self.assertEqual(len(self.rig.read_pins()), 3)

    async def test_launch_07_a_click_in_a_rigs_column_on_any_row_toggles_the_rig(self):
        app, running = self.running(selected=())
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(1), 5))
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            self.assertEqual(app.query_one("#graph").row, self.rig.RIGS)
            await pilot.click("#graph", offset=(self.x_of(0), 3))
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            self.assertNotEqual(type(app.screen).__name__, "PinDialog")
            await pilot.click("#graph", offset=(self.x_of(1), 2))
            await pilot.press("g")
        self.assertEqual(app.return_value[0], [])

    async def test_pin_13_a_click_on_a_pinned_plugins_name_opens_it_to_toggle_the_plugin(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.x_of(-1), 3))
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.click("#toggle")
            await pilot.pause()
            self.assertNotEqual(type(app.screen).__name__, "PinDialog")
            self.assertEqual(self.summary(app), "base + web - inrig@m: 3 plugins")
            await pilot.click("#graph", offset=(self.x_of(-1), 2))
            await pilot.pause()
            self.assertEqual(self.summary(app), "base + web - inrig@m - a@m: 2 plugins")
            await pilot.press("g")
        self.assertEqual(app.return_value[3], ["inrig@m", "a@m"])

    async def test_pin_13_enter_unpins(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.click("#graph", offset=(self.rig.cells("inrig@m "), 3))
            await pilot.pause()
            await pilot.press("enter")
            await pilot.pause()
            self.assertNotEqual(type(app.screen).__name__, "PinDialog")
            self.assertEqual(self.lines(app)[3].rstrip(), "   inrig@m     ●     ·     ●")
            self.assertEqual([p["plugin"] for p in self.rig.read_pins()], ["here", "outside"])
            await pilot.press("g")
        self.assertEqual(self.choices(app), {"here": False, "outside": False})

    async def test_launch_07_space_and_enter_toggle_what_the_cursor_is_on_and_l_launches(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            graph = app.query_one("#graph")
            await pilot.press("enter")
            self.assertEqual(self.summary(app), "base: 2 plugins")
            await pilot.press("space")
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("down", "space")
            self.assertEqual(self.summary(app), "base + web - a@m: 3 plugins")
            await pilot.press("enter")
            self.assertEqual(self.summary(app), "base + web: 4 plugins")
            await pilot.press("space", "right")
            self.assertEqual((graph.row, graph.column), (-1, 1))
            await pilot.press("down", "down", "enter")
            await pilot.pause()
            self.assertEqual(type(app.screen).__name__, "PinDialog")
            await pilot.press("g")
            self.assertIsNone(app.return_value)
            await pilot.press("escape", "g")
        self.assertEqual(app.return_value[0], ["web"])
        self.assertEqual(app.return_value[3], ["a@m"])

    async def test_launch_07_shift_enter_launches(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("shift+enter")
        self.assertEqual(app.return_value[0], ["web"])

    async def test_launch_07_the_legend_names_only_the_marks_on_screen(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            self.assertEqual(self.legend(app), "★ = default  ✓ = loads")
            self.assertTrue(all(self.rig.cells(line) <= app.query_one("#graph").measure() for line in self.lines(app)))
            app.toggle_pin("here@m")
            self.assertEqual(self.legend(app), "★ = default  ✓ = loads  ❗ = live checkout")
            app.toggle_pin("here@m")
            await pilot.press("space")
            self.assertEqual(self.legend(app), "★ = default")
            await pilot.press("down", "enter")
            self.assertEqual(self.legend(app), "★ = default  ◐ = part")

    async def test_launch_07_q_cancels(self):
        app, running = self.running()
        async with running as pilot:
            await pilot.pause()
            await pilot.press("c")
        self.assertIsNone(app.return_value)


class Theme(unittest.TestCase):
    """theme.yml is the one source of rig's colors: the CLI reads it, and the pane and the docs are generated from it."""

    def test_tool_09_the_cli_draws_theme_yml(self):
        import yaml
        theme = yaml.safe_load((RIG.parent.parent / "theme.yml").read_text())
        rig = load_rig()
        self.assertEqual(rig.DRACULA, {name: c["hex"] for name, c in theme["colors"].items()})
        self.assertEqual(rig.TOOL_COLORS, {name: c["hex"] for name, c in theme["tools"].items()})
        self.assertEqual(set(rig.TOOL_COLORS), set(rig.AGENT_NAMES))

    def test_tool_09_the_pane_and_the_docs_match_theme_yml(self):
        result = subprocess.run([sys.executable, str(RIG.parent.parent / "dev" / "theme.py"), "--check"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


class CompletionParity(unittest.TestCase):
    """Every command the dispatcher accepts is offered by the zsh completion, and nothing else is."""

    rig = load_rig()

    def offered(self) -> set[str]:
        block = re.search(r"local -a commands=\(\s*\n(.*?)\n\s*\)", self.rig.ZSH_COMPLETION, re.DOTALL).group(1)
        return {entry.split(":", 1)[0] for entry in re.findall(r"'([^']*)'", block)}

    def test_commands_match(self):
        dispatch = set(self.rig.COMMANDS)
        self.assertGreater(len(dispatch), 0)
        expected = dispatch - self.rig.UNCOMPLETED_COMMANDS
        self.assertEqual(self.offered(), expected,
                         f"missing: {sorted(expected - self.offered())}; stale: {sorted(self.offered() - expected)}")

    def test_taken_claude_subcommands_offered(self):
        block = re.search(r"local -a taken=\((.*?)\)\n", self.rig.ZSH_COMPLETION, re.DOTALL).group(1)
        offered = {entry.split(":", 1)[0] for entry in re.findall(r"'([^']*)'", block)}
        self.assertEqual(offered, set(self.rig.CLAUDE_SUBCOMMANDS_TAKEN["plugin"]))
        self.assertLessEqual(offered, set(self.rig.COMMANDS))

    def test_uncompleted_commands_are_real(self):
        self.assertLessEqual(self.rig.UNCOMPLETED_COMMANDS, set(self.rig.COMMANDS))

    def test_completion_cases_name_real_commands(self):
        cases = set(re.findall(r"^    ([a-z][a-z|-]*)\)", self.rig.ZSH_COMPLETION, re.MULTILINE))
        names = {name for case in cases for name in case.split("|")}
        self.assertLessEqual(names, set(self.rig.COMMANDS))

    def awk_program(self, helper: str) -> str:
        body = re.search(rf"^{helper}\(\) {{\n(.*?)\n}}", self.rig.ZSH_COMPLETION, re.DOTALL | re.MULTILINE).group(1)
        return re.search(r"awk '(.*?)' \$file", body, re.DOTALL).group(1)

    def test_tab_03_rig_names_read_from_rigs_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "rigs.yml"
            for text in (textwrap.dedent(BASIC_RIGS),
                         "default: [web-dev]\nclones:\n  github.com: ~/src\nrigs:\n  base:\n    plugins:\n    - a@m\n"
                         "  web-dev:\n    plugins: []\n"):
                path.write_text(text)
                names = subprocess.run(["awk", self.awk_program("_rig_names"), str(path)],
                                       capture_output=True, text=True).stdout.split()
                self.assertIn(names, (["base", "web"], ["base", "web-dev"]))

    STUBS = textwrap.dedent("""\
        compadd() {
          local -a a=("$@")
          if [[ $a[-2] == -a ]]; then print -rl -- ${(P)a[-1]}; else print -rl -- ${a[$a[(i)--]+1,-1]}; fi
        }
        _default() { print -r -- _default }
        _rig_sessions() { print -r -- _rig_sessions }
        words=("$@"); CURRENT=$#; PREFIX=$words[-1]; IPREFIX=; service=rig
        _rig
        print -r -- "IPREFIX=$IPREFIX"
        """)

    def complete(self, *words: str) -> list[str]:
        """What `rig <words>` completes to with the cursor at the end of the last word, read through stand-ins
        for the zsh builtins only a completion widget can call."""
        script = self.rig.ZSH_COMPLETION.replace('\n_rig "$@"\n', "\n") + self.STUBS
        result = subprocess.run(["zsh", "-f", "-c", script, "zsh", "rig", *words], capture_output=True, text=True,
                                env={**os.environ, "HOME": self.home})
        self.assertEqual(result.stderr, "")
        return result.stdout.splitlines()

    def test_tab_03_rigs_offered_after_spaces_and_commas(self):
        with tempfile.TemporaryDirectory() as home:
            self.home = home
            (Path(home) / ".rig").mkdir()
            (Path(home) / ".rig" / "rigs.yml").write_text(textwrap.dedent(BASIC_RIGS) + "  tools:\n    plugins: []\n")
            self.assertEqual(self.complete("use", ""), ["web", "tools", "full", "none", "IPREFIX="])
            self.assertEqual(self.complete("use", "none,"), ["IPREFIX=none,"])
            self.assertEqual(self.complete("use", "web", ""), ["tools", "full", "IPREFIX="])
            self.assertEqual(self.complete("use", "web,"), ["tools", "full", "IPREFIX=web,"])
            self.assertEqual(self.complete("use", "base,web,to"), ["tools", "full", "IPREFIX=base,web,"])
            self.assertEqual(self.complete("use", "web,tools", ""), ["full", "IPREFIX="])
            self.assertEqual(self.complete("use", "web", "tools", "full,"), ["IPREFIX=full,"])
            self.assertEqual(self.complete("use", "nope,"), ["_default", "IPREFIX="])
            self.assertEqual(self.complete("use", "web", "-p", ""), ["_default", "IPREFIX="])

    def test_tab_01_the_first_argument_offers_commands_and_the_tools_on_path(self):
        stubs = self.STUBS.replace("_default() {", "_describe() { print -rl -- ${${(P)${@[-1]}}%%:*} }\n"
                                   "_rig_help_commands() { print -r -- $1 }\n_default() {")
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as tools:
            for tool in ("claude", "codex"):
                (Path(tools) / tool).write_text("#!/bin/sh\n")
                (Path(tools) / tool).chmod(0o755)
            script = self.rig.ZSH_COMPLETION.replace('\n_rig "$@"\n', "\n") + stubs
            run = lambda service, *words: subprocess.run(
                ["zsh", "-f", "-c", script.replace("service=rig", f"service={service}"), "zsh", service, *words],
                capture_output=True, text=True, env={**os.environ, "HOME": home, "PATH": f"{tools}:/bin:/usr/bin"}
            ).stdout.splitlines()
            offered = run("rig", "")
            self.assertIn("claude", offered)
            self.assertIn("codex", offered)
            self.assertNotIn("grok", offered)
            self.assertIn("use", offered)
            self.assertNotIn("_rig_claude_cmds", offered)
            self.assertIn("_rig_claude_cmds", run("rig", "claude", ""))
            self.assertNotIn("codex", run("rig", "claude", ""))
            self.assertIn("_rig_claude_cmds", run("claude", ""))
            self.assertNotIn("_rig_claude_cmds", run("rig", "codex", ""))

    def test_tab_06_launch_flags(self):
        with tempfile.TemporaryDirectory() as home:
            self.home = home
            self.assertEqual(self.complete("use", "web", "--s"), ["--sandbox", "--select", "IPREFIX="])

    def test_tab_07_resume_offers_sessions(self):
        with tempfile.TemporaryDirectory() as home:
            self.home = home
            self.assertEqual(self.complete("--resume", ""), ["_rig_sessions", "IPREFIX="])
            self.assertEqual(self.complete("use", "web", "-r", "ab"), ["_rig_sessions", "IPREFIX="])
            self.assertEqual(self.complete("rig", "--resume", ""), ["_rig_sessions", "IPREFIX="])
            self.assertEqual(self.complete("use", "web", "--resume", "--s"), ["--sandbox", "--select", "IPREFIX="])

    def test_tab_07_sessions_newest_first_with_their_titles(self):
        with tempfile.TemporaryDirectory() as home, unittest.mock.patch.dict(os.environ, {"HOME": home}):
            folder = Path(home) / ".claude" / "projects" / "-src-acme-web"
            folder.mkdir(parents=True)
            line = lambda **entry: json.dumps(entry) + "\n"
            transcripts = {
                "renamed": line(type="user", message={"content": "fix the build"}) + line(type="ai-title", aiTitle="Build fix")
                           + line(type="custom-title", customTitle="build-42"),
                "titled": line(type="user", message={"content": "<command-name>/x</command-name>"})
                          + line(type="user", message={"content": [{"type": "text", "text": "add a  flag"}]})
                          + line(type="ai-title", aiTitle="Add a flag"),
                "untitled": line(type="user", isMeta=True, message={"content": "caveat"})
                            + line(type="user", message={"content": "why is CI\nred?"}),
            }
            for age, (name, text) in enumerate(transcripts.items()):
                path = folder / f"{name}.jsonl"
                path.write_text(text)
                os.utime(path, (1_000_000 - age, 1_000_000 - age))
            self.assertEqual(self.rig.resumable_sessions("/src/acme/web"),
                             [("renamed", "build-42"), ("titled", "Add a flag"), ("untitled", "why is CI red?")])
            self.assertEqual(self.rig.resumable_sessions("/src/elsewhere"), [])

    def test_zsh_parses_the_completion(self):
        with tempfile.NamedTemporaryFile("w", suffix=".zsh") as f:
            f.write(self.rig.ZSH_COMPLETION)
            f.flush()
            result = subprocess.run(["zsh", "-n", f.name], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


FAKE_GROK = textwrap.dedent('''\
    #!{python}
    import json, os, sys
    from pathlib import Path
    HELP = """Grok Build TUI

    Usage: grok [OPTIONS] [PROMPT]... [COMMAND]

    Options:
          --add-dir <DIR>
              Also work in this folder
      -c, --continue
          Continue the most recent session
      -m, --model <MODEL>
              Model ID to use
      -r, --resume [<SESSION_ID_OR_TITLE>]
              Resume a session
          --sandbox <PROFILE>
              Sandbox profile
      -p, --single [<PROMPT>]
              Single-turn prompt

    Commands:
      inspect      Show the configuration Grok discovers for this directory
      plugin       Manage plugins and marketplace sources
    """
    if sys.argv[1:] == ["--help"]:
        print(HELP)
        sys.exit(0)
    if sys.argv[1:] == ["inspect", "--json"]:
        import tomllib
        config = tomllib.loads((Path(os.environ["GROK_HOME"]) / "config.toml").read_text())
        hidden = os.environ.get("RIG_TEST_GROK_HIDES", "")
        print(json.dumps({{"plugins": [{{"name": n, "enabled": True}} for n in config["plugins"]["enabled"]
                                      if n != hidden]}}))
        sys.exit(0)
    buf = b""
    if os.environ.get("RIG_TEST_SWITCH_TO") and os.environ.get("RIG_SWITCH_FILE") and "--resume" not in sys.argv:
        import subprocess
        to = os.environ["RIG_TEST_SWITCH_TO"]
        how = ["--picks", to] if to.startswith("{{") else ["--pick"] if to == "pick" else [to]
        subprocess.run([sys.executable, os.environ["RIG_TEST_RIG"], "switch", *how, "--session", "abc"], check=True)
        sys.stdout.write("Prompt blocked by plugin/rig/hooks: rig: choosing rigs.\\n")
        sys.stdout.flush()
        if os.environ.get("RIG_TEST_SWITCH_HOLD"):
            while b"/quit" not in buf:
                chunk = os.read(0, 64)
                if not chunk:
                    break
                buf += chunk
    home = os.environ.get("GROK_HOME")
    seen = {{"argv": sys.argv[1:], "home": home,
             "notice": [os.environ.get(k) for k in ("RIG_TOOL", "RIG_LAUNCHED", "RIG_LIVE")],
             "switched": os.environ.get("RIG_SWITCHED"),
             "quit": b"/quit" in buf if os.environ.get("RIG_TEST_SWITCH_HOLD") else None}}
    if home:
        home = Path(home)
        seen["config"] = (home / "config.toml").read_text()
        seen["links"] = {{e.name: e.is_symlink() for e in home.iterdir()}}
        seen["plugins"] = {{e.name: os.path.realpath(e) for e in (home / "plugins").iterdir()}}
        if os.environ.get("RIG_TEST_GROK_WRITES"):
            with open(home / "config.toml", "a") as f:
                f.write("\\n[ui]\\ncompact_mode = true\\n")
            (home / "made.json").write_text("new")
            (home / "auth.json").unlink()
            (home / "auth.json").write_text("refreshed")
        if os.environ.get("RIG_TEST_GROK_USER_EDIT"):
            user = Path(os.environ["HOME"]) / ".grok" / "config.toml"
            user.write_text(user.read_text() + "\\n# edited elsewhere\\n")
    with open(os.environ["RIG_TEST_ARGV"] + ".grok", "a") as f:
        f.write(json.dumps(seen) + "\\n")
    sys.exit(int(os.environ.get("RIG_TEST_EXIT", "0")))
    ''')

USER_GROK_CONFIG = """\
[ui]
max_thoughts_width = 120

[plugins]
enabled = [
    "user/1ae89a2d/anchor",
]
paths = ["~/my-plugins"]
"""


class Grok(RigCase):
    """GROK: launching Grok Build with a grok home of its own."""

    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        # A stand-in that records a switch and exits can outlive the live grace while the suite is busy.
        # Wait it out, so the picker-after-exit path is the one these tests drive.
        self.env["RIG_TEST_SWITCH_SETTLE"] = "2"
        self.write_installed("a@m", "b@m", "c@n")
        fake = self.bin / "grok"
        fake.write_text(FAKE_GROK.format(python=sys.executable))
        fake.chmod(0o755)
        self.grok = self.home / ".grok"
        (self.grok / "sessions").mkdir(parents=True)
        (self.grok / "auth.json").write_text("token")
        (self.grok / "config.toml").write_text(USER_GROK_CONFIG)
        self.claude_settings = self.home / ".claude" / "settings.json"
        self.claude_settings.write_text(json.dumps({"enabledPlugins": {"a@m": True}}))

    def grok_calls(self) -> list[dict]:
        path = Path(f"{self.argv_log}.grok")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def launched(self) -> dict:
        calls = self.grok_calls()
        self.assertEqual(len(calls), 1, calls)
        return calls[0]

    def test_tool_02_launches_grok_with_the_rigs(self):
        result = self.rig("grok", "use", "web", "-m", "grok-4")
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = self.launched()
        self.assertEqual(seen["argv"], ["-m", "grok-4"])
        self.assertIn('enabled = ["a", "b", "c"]', seen["config"])
        self.assertIn("rig: base + web", result.stderr)
        self.assertIn("tool: Grok Build", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_tool_02_launches_the_default_rigs_with_no_arguments(self):
        self.rig("grok")
        self.assertIn('enabled = ["a", "b"]', self.launched()["config"])

    def test_launch_18_grok_gets_what_the_launch_loaded_for_the_hook(self):
        self.rig("grok", "use", "web", "-p", "hi")
        self.assertEqual(self.launched()["notice"], ["grok", "base + web", ""])

    def test_switch_08_exit_relaunches_grok_with_the_new_rig(self):
        self.env.update(RIG_TEST_SWITCH_TO="web", RIG_TEST_RIG=str(RIG))
        status, output = self.rig_tty("grok", "-m", "grok-4", "--sandbox", "strict", "fix the bug", "-c")
        self.assertEqual(status, 0, output)
        self.assertIn("switching to base + web", output)
        self.assertNotIn("Prompt blocked", output)
        first, second = self.grok_calls()
        self.assertEqual(first["argv"], ["-m", "grok-4", "--sandbox", "strict", "fix the bug", "-c"])
        self.assertIn('enabled = ["a", "b"]', first["config"])
        self.assertEqual(second["argv"], ["-m", "grok-4", "--sandbox", "strict", "--resume", "abc"])
        self.assertIn('enabled = ["a", "b", "c"]', second["config"])
        self.assertEqual(second["switched"], "base + web")
        self.assertEqual(first["switched"], "")
        self.assertEqual(list((self.home / ".rig" / "switch").iterdir()), [])

    def test_switch_08_a_one_shot_launch_does_not_loop(self):
        self.env.update(RIG_TEST_SWITCH_TO="web", RIG_TEST_RIG=str(RIG))
        status, output = self.rig_tty("grok", "-p", "hi")
        self.assertEqual(status, 0, output)
        self.assertEqual(len(self.grok_calls()), 1)
        self.assertEqual(self.grok_calls()[0]["argv"], ["-p", "hi"])
        self.assertNotIn("switching to", output)

    def test_switch_08_carried_arguments_drop_groks_conversation_flags(self):
        rig = load_rig()
        rig.AGENT = rig.GROK
        rig._CLAUDE_HELP["grok"] = (set(), {"-m": rig.VALUE, "--model": rig.VALUE, "-s": rig.VALUE,
                                            "--session-id": rig.VALUE, "--prompt-file": rig.VALUE,
                                            "--prompt-json": rig.VALUE, "--single": rig.OPTIONAL,
                                            "-p": rig.OPTIONAL, "--resume": rig.OPTIONAL, "-r": rig.OPTIONAL,
                                            "--sandbox": rig.VALUE, "-c": rig.FLAG, "--continue": rig.FLAG})
        self.assertEqual(rig.carried_args(["-m", "grok-4", "--sandbox", "strict", "-s", "abc",
                                           "--prompt-file", "p.txt", "--prompt-json", "{}", "-p", "hi",
                                           "--resume", "old", "-c"]),
                         ["-m", "grok-4", "--sandbox", "strict"])

    def test_switch_09_cancel_resumes_the_rigs_in_use(self):
        self.env.update(RIG_TEST_SWITCH_TO="pick", RIG_TEST_RIG=str(RIG))
        status, output = self.rig_tty("grok", keys=["c"])
        self.assertEqual(status, 0, output)
        self.assertIn("switch cancelled", output)
        self.assertNotIn("launch cancelled", output)
        self.assertNotIn("Prompt blocked", output)
        first, second = self.grok_calls()
        self.assertEqual(second["argv"], ["--resume", "abc"])
        self.assertIn('enabled = ["a", "b"]', first["config"])
        self.assertIn('enabled = ["a", "b"]', second["config"])
        self.assertNotIn('"c"', second["config"])

    def test_switch_09_confirming_the_picker_relaunches_with_the_pick(self):
        self.env.update(RIG_TEST_SWITCH_TO="pick", RIG_TEST_RIG=str(RIG))
        status, output = self.rig_tty("grok", keys=["space", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("switching to base + web", output)
        self.assertNotIn("Prompt blocked", output)
        _, second = self.grok_calls()
        self.assertEqual(second["argv"], ["--resume", "abc"])
        self.assertIn('enabled = ["a", "b", "c"]', second["config"])

    def test_switch_08_a_resumed_session_drops_the_block_notice(self):
        rig = load_rig()
        home = self.home / "grok-trace"
        session = home / "sessions" / "proj" / "abc"
        session.mkdir(parents=True)
        (session / "updates.jsonl").write_text("\n".join([
            json.dumps({"params": {"update": {"sessionUpdate": "hook_annotation", "message": "rig: launched base"}}}),
            json.dumps({"params": {"update": {"sessionUpdate": "hook_execution", "event_name": "user_prompt_submit",
                                              "prompt_id": "p1", "runs": [
                                                  {"name": "plugin/rig/hooks:user_prompt_submit[0].hooks[0]",
                                                   "status": {"blocked": True}}]}}}),
            json.dumps({"params": {"update": {"sessionUpdate": "hook_annotation",
                                              "message": "⚠ Prompt blocked by plugin/rig/hooks: rig: choosing rigs."}}}),
            json.dumps({"params": {"update": {"sessionUpdate": "turn_completed", "prompt_id": "p1",
                                              "stop_reason": "cancelled", "elapsed_ms": 1600}}}),
            json.dumps({"params": {"update": {"sessionUpdate": "turn_completed", "prompt_id": "other",
                                              "stop_reason": "cancelled", "elapsed_ms": 10}}}),
        ]) + "\n")
        (session / "events.jsonl").write_text("\n".join([
            json.dumps({"type": "turn_started"}, separators=(",", ":")),
            json.dumps({"type": "turn_ended", "cancellation_category": "hook_denied",
                        "cancellation_context": {"hook_name": "plugin/rig/hooks:user_prompt_submit[0].hooks[0]"}},
                       separators=(",", ":")),
            json.dumps({"type": "turn_started"}, separators=(",", ":")),
            json.dumps({"type": "turn_ended", "outcome": "end_turn"}, separators=(",", ":")),
        ]) + "\n")
        previous = os.environ.get("GROK_HOME")
        os.environ["GROK_HOME"] = str(home)
        try:
            rig.quiet_grok_block("abc")
        finally:
            if previous is None:
                os.environ.pop("GROK_HOME", None)
            else:
                os.environ["GROK_HOME"] = previous
        updates = (session / "updates.jsonl").read_text()
        events = (session / "events.jsonl").read_text()
        records = [json.loads(line)["params"]["update"] for line in updates.splitlines()]
        self.assertIn("rig: launched base", updates)
        self.assertNotIn("Prompt blocked", updates)
        self.assertEqual(
            [item.get("prompt_id") for item in records if item.get("sessionUpdate") == "turn_completed"],
            ["other"],
        )
        self.assertTrue(any(item.get("event_name") == "user_prompt_submit" for item in records))
        self.assertNotIn("hook_denied", events)
        self.assertEqual(events.count("turn_started"), 1)
        self.assertIn("end_turn", events)

    def test_switch_07_a_session_that_stays_up_is_quit_for_you(self):
        self.env.update(RIG_TEST_SWITCH_TO="web", RIG_TEST_RIG=str(RIG), RIG_TEST_SWITCH_HOLD="1")
        status, output = self.rig_tty("grok", "-m", "grok-4")
        self.assertEqual(status, 0, output)
        self.assertIn("switching to base + web", output)
        self.assertNotIn("Prompt blocked", output)
        first, second = self.grok_calls()
        self.assertTrue(first["quit"], first)
        self.assertEqual(second["argv"], ["-m", "grok-4", "--resume", "abc"])
        self.assertFalse(second["quit"])

    def test_switch_09_the_picker_opens_before_the_session_ends(self):
        self.env.update(RIG_TEST_SWITCH_TO="pick", RIG_TEST_RIG=str(RIG), RIG_TEST_SWITCH_HOLD="1")
        status, output = self.rig_tty("grok", keys=["space", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("switching to base + web", output)
        self.assertNotIn("Prompt blocked", output)
        first, second = self.grok_calls()
        self.assertTrue(first["quit"], first)
        self.assertEqual(second["argv"], ["--resume", "abc"])
        self.assertIn('enabled = ["a", "b", "c"]', second["config"])

    def test_grok_01_the_launch_has_a_grok_home_of_its_own(self):
        self.rig("grok", "-p", "hi")
        seen = self.launched()
        home = Path(seen["home"])
        self.assertTrue(home.is_relative_to(self.home / ".rig" / "grok"), home)
        self.assertEqual(seen["links"], {"sessions": True, "auth.json": True, "config.toml": False, "plugins": False})
        self.assertFalse(home.exists())
        self.assertEqual((self.grok / "config.toml").read_text(), USER_GROK_CONFIG)

    def test_grok_01_grok_home_from_the_environment(self):
        moved = self.home / "grok-home"
        self.grok.rename(moved)
        result = self.rig("grok", "-p", "hi", env={"GROK_HOME": str(moved)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.launched()["links"]["auth.json"], True)
        self.assertEqual((moved / "config.toml").read_text(), USER_GROK_CONFIG)

    def test_grok_09_a_later_launch_reuses_the_grok_home_path(self):
        self.rig("grok", "-p", "hi")
        self.rig("grok", "-p", "hi")
        first, second = self.grok_calls()
        self.assertEqual(first["home"], second["home"])
        self.assertEqual(Path(first["home"]), self.home / ".rig" / "grok" / "1")

    def test_grok_09_a_launch_beside_a_running_one_takes_the_next_path(self):
        import fcntl
        root = self.home / ".rig" / "grok"
        root.mkdir(parents=True)
        with (root / "1.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.rig("grok", "-p", "hi")
        self.assertEqual(Path(self.launched()["home"]), root / "2")

    def test_grok_02_config_replaces_the_plugins_table(self):
        self.rig("grok", "-p", "hi")
        config = self.launched()["config"]
        self.assertIn("max_thoughts_width = 120", config)
        self.assertNotIn("anchor", config)
        self.assertNotIn("my-plugins", config)
        self.assertEqual(config.count("[plugins]"), 1)

    def test_grok_03_a_loaded_pin_is_linked_under_its_name(self):
        ckout = self.home / "src" / "b"
        (ckout / ".claude-plugin").mkdir(parents=True)
        (ckout / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "b"}))
        away = self.home / "work"
        away.mkdir()
        self.rig("pin", str(ckout))
        (self.grok / "plugins").mkdir()
        (self.grok / "plugins" / "mine").mkdir()
        result = self.rig("grok", "-p", "hi", cwd=away)
        seen = self.launched()
        self.assertEqual(seen["plugins"], {"b": str(ckout.resolve()), "mine": str((self.grok / "plugins" / "mine").resolve())})
        self.assertIn("📌 b  ~/src/b", result.stderr)

    def test_grok_04_what_the_session_wrote_comes_back(self):
        self.env["RIG_TEST_GROK_WRITES"] = "1"
        self.env["RIG_TEST_EXIT"] = "3"
        result = self.rig("grok", "-p", "hi")
        self.assertEqual(result.returncode, 3, result.stderr)
        config = (self.grok / "config.toml").read_text()
        self.assertIn("compact_mode = true", config)
        self.assertIn('"user/1ae89a2d/anchor"', config)
        self.assertNotIn('enabled = ["a", "b"]', config)
        self.assertEqual((self.grok / "made.json").read_text(), "new")
        self.assertEqual((self.grok / "auth.json").read_text(), "refreshed")
        self.assertEqual([p.name for p in (self.home / ".rig" / "grok").iterdir()], ["1.lock"])

    def test_grok_05_a_config_changed_meanwhile_is_kept(self):
        self.env["RIG_TEST_GROK_WRITES"] = "1"
        self.env["RIG_TEST_GROK_USER_EDIT"] = "1"
        result = self.rig("grok", "-p", "hi")
        self.assertIn("# edited elsewhere", (self.grok / "config.toml").read_text())
        kept = list(self.grok.glob("config.toml.rig-*"))
        self.assertEqual(len(kept), 1, list(self.grok.iterdir()))
        self.assertIn("compact_mode = true", kept[0].read_text())
        self.assertIn("changed while grok ran", result.stderr)

    def test_tool_03_a_grok_command_runs_unchanged(self):
        self.rig("grok", "plugin", "list")
        seen = self.launched()
        self.assertEqual(seen["argv"], ["plugin", "list"])
        self.assertIsNone(seen["home"])

    def test_tool_04_an_option_grok_doesnt_take_is_refused(self):
        result = self.rig("grok", "--nope")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("neither rig nor Grok Build takes it", result.stderr)
        self.assertEqual(self.grok_calls(), [])

    def test_grok_06_sandbox_is_groks_own(self):
        self.rig("grok", "--sandbox", "strict", "-p", "hi")
        self.assertEqual(self.launched()["argv"], ["--sandbox", "strict", "-p", "hi"])

    def test_grok_07_claude_settings_are_left_alone(self):
        before = self.claude_settings.read_text()
        self.rig("grok", "-p", "hi")
        self.assertEqual(self.claude_settings.read_text(), before)

    def test_grok_08_a_plugin_grok_doesnt_load_is_named(self):
        self.env["RIG_TEST_GROK_HIDES"] = "b"
        result = self.rig("grok", "-p", "hi")
        self.assertIn("not loaded by grok, which doesn't find it: b", result.stderr)
        self.assertNotIn("not loaded by grok", self.rig("grok", "-p", "hi", env={"RIG_TEST_GROK_HIDES": ""}).stderr)

    def test_tool_05_install_makes_grok_run_rig(self):
        result = self.rig("install-cli")
        self.assertEqual(result.returncode, 0, result.stderr)
        snippet = (self.home / ".zsh" / "rig.zsh").read_text()
        self.assertIn('grok() { rig grok "$@" }', snippet)
        self.assertIn('claude() { rig claude "$@" }', snippet)
        found = subprocess.run(["zsh", "-ic", "whence -w grok"], capture_output=True, text=True,
                               env=self.env, stdin=subprocess.DEVNULL)
        self.assertIn("grok: function", found.stdout)


FAKE_CODEX = textwrap.dedent('''\
    #!{python}
    import json, os, sys, tomllib
    from pathlib import Path
    HELP = """Codex CLI

    Usage: codex [OPTIONS] [PROMPT]
           codex [OPTIONS] <COMMAND> [ARGS]

    Commands:
      exec              Run Codex non-interactively [aliases: e]
      plugin            Manage Codex plugins
      resume            Resume a previous interactive session (picker by default; use --last to continue
                        the most recent)

    Arguments:
      [PROMPT]
              Optional user prompt to start the session

    Options:
      -c, --config <key=value>
              Override a configuration value
      -m, --model <MODEL>
              Model the agent should use
      -p, --profile <CONFIG_PROFILE_V2>
              Layer $CODEX_HOME/<name>.config.toml on top of the base user config
      -s, --sandbox <SANDBOX_MODE>
              Select the sandbox policy to use when executing model-generated shell commands
    """
    args = sys.argv[1:]
    if args == ["--help"]:
        print(HELP)
        sys.exit(0)
    home = Path(os.environ.get("CODEX_HOME") or Path(os.environ["HOME"]) / ".codex")
    if args[:3] == ["plugin", "list", "--json"]:
        Path(os.environ["RIG_TEST_ARGV"] + ".plugin-list").touch()
        sys.exit("unexpected marketplace lookup")
    seen = {{"argv": args, "home": os.environ.get("CODEX_HOME"), "sqlite": os.environ.get("CODEX_SQLITE_HOME"),
             "claude_env": sorted(k for k in os.environ if k.startswith("CLAUDE")), "notice": [os.environ.get(k) for k in ("RIG_TOOL", "RIG_LAUNCHED", "RIG_LIVE")]}}
    if seen["home"]:
        plugins, cache = home / "plugins", home / "plugins" / "cache"
        pins = cache / "rig-pins"
        seen["links"] = {{e.name: e.is_symlink() for e in home.iterdir()}}
        seen["plugins"] = {{e.name: e.is_symlink() for e in plugins.iterdir()}}
        seen["cache"] = {{e.name: e.is_symlink() for e in cache.iterdir()}}
        seen["pins"] = sorted(str(p.relative_to(pins)) for p in pins.rglob("*") if p.is_file()) if pins.is_dir() else []
        seen["pin_links"] = [str(p) for p in pins.rglob("*") if p.is_symlink()] if pins.is_dir() else []
        seen["pin_hooks"] = {{str(p.relative_to(pins)): json.loads(p.read_text())
                             for p in pins.rglob("hooks.json")}} if pins.is_dir() else {{}}
        if os.environ.get("RIG_TEST_CODEX_COLLIDES"):
            (cache / "codexm").unlink()
            (cache / "codexm").mkdir()
            (cache / "codexm" / "made.txt").write_text("the session's")
        if os.environ.get("RIG_TEST_CODEX_WRITES"):
            with open(home / "config.toml", "a") as f:
                f.write("\\n[tui]\\ntheme = \\"dracula\\"\\n")
            (home / "made.json").write_text("new")
            (home / "auth.json").unlink()
            (home / "auth.json").write_text("refreshed")
            (cache / "added").mkdir()
            (cache / "added" / "plugin.txt").write_text("installed in the session")
    with open(os.environ["RIG_TEST_ARGV"] + ".codex", "a") as f:
        f.write(json.dumps(seen) + "\\n")
    sys.exit(int(os.environ.get("RIG_TEST_EXIT", "0")))
    ''')

USER_CODEX_CONFIG = """\
model = "gpt-5"

[plugins."a@m"]
enabled = true
"""

def cache_codex_plugin(home: Path, plugin_id: str, *, remote: bool = False):
    name, market = plugin_id.split("@")
    plugin = home / "plugins" / "cache" / market / name
    manifest = plugin / "1.0" / ".codex-plugin" / "plugin.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"name": name}))
    if remote:
        (plugin / ".codex-remote-plugin-install.json").write_text('{"schema_version":1}')


class Codex(RigCase):
    """CODEX: launching Codex with a Codex home of its own."""

    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n")
        fake = self.bin / "codex"
        fake.write_text(FAKE_CODEX.format(python=sys.executable))
        fake.chmod(0o755)
        self.codex = self.home / ".codex"
        (self.codex / "sessions").mkdir(parents=True)
        (self.codex / "plugins" / "cache" / "codexm").mkdir(parents=True)
        (self.codex / "plugins" / "data").mkdir()
        (self.codex / "auth.json").write_text("token")
        (self.codex / "state_5.sqlite").write_text("db")
        (self.codex / "config.toml").write_text(USER_CODEX_CONFIG)
        for plugin_id in ("a@m", "b@codexm", "x@codexm"):
            cache_codex_plugin(self.codex, plugin_id)
        cache_codex_plugin(self.codex, "pages@remote", remote=True)
        self.catalog = self.codex / ".tmp/marketplaces/codexm/.agents/plugins/marketplace.json"
        self.catalog.parent.mkdir(parents=True)
        self.catalog.write_text(json.dumps({"name": "codexm", "plugins": [{"name": "c"}]}))
        self.claude_settings = self.home / ".claude" / "settings.json"
        self.claude_settings.write_text(json.dumps({"enabledPlugins": {"a@m": True}}))

    def codex_calls(self) -> list[dict]:
        path = Path(f"{self.argv_log}.codex")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def launched(self) -> dict:
        calls = self.codex_calls()
        self.assertEqual(len(calls), 1, calls)
        return calls[0]

    def states(self, seen: dict) -> dict[str, bool]:
        """The plugins the launch's `-c plugins={…}` turns on or off."""
        import tomllib
        argv = seen["argv"]
        self.assertEqual(argv[0], "-c")
        key, _, table = argv[1].partition("=")
        self.assertEqual(key, "plugins")
        return {k: v["enabled"] for k, v in tomllib.loads("p=" + table)["p"].items()}

    def checkout(self, name: str = "b") -> Path:
        ckout = self.home / "src" / name
        (ckout / ".claude-plugin").mkdir(parents=True)
        (ckout / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": name}))
        (ckout / "skills" / "go").mkdir(parents=True)
        (ckout / "skills" / "go" / "SKILL.md").write_text("go")
        return ckout

    def test_tool_02_launches_codex_with_the_rigs(self):
        result = self.rig("codex", "use", "web", "-m", "gpt-5")
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = self.launched()
        self.assertEqual(seen["argv"][2:], ["-m", "gpt-5"])
        self.assertIn("rig: base + web", result.stderr)
        self.assertIn("tool: Codex", result.stderr)
        self.assertEqual(self.claude_calls(), [])

    def test_tool_02_launches_the_default_rigs_with_no_arguments(self):
        self.rig("codex")
        self.assertEqual(self.states(self.launched()), {"a@m": True, "b@codexm": True, "x@codexm": False})

    def test_codex_03_rig_plugins_on_by_name_and_every_other_install_off(self):
        self.rig("codex", "use", "web", "hi")
        seen = self.launched()
        self.assertEqual(self.states(seen), {"a@m": True, "b@codexm": True, "x@codexm": False})
        self.assertEqual(seen["argv"][2:], ["hi"])
        self.assertEqual((self.codex / "config.toml").read_text(), USER_CODEX_CONFIG)

    def test_codex_01_the_launch_has_a_codex_home_of_its_own(self):
        self.rig("codex", "hi")
        seen = self.launched()
        home = Path(seen["home"])
        self.assertEqual(home, self.home / ".rig" / "codex" / "1")
        self.assertEqual(seen["links"], {"sessions": True, "auth.json": True, "state_5.sqlite": True,
                                         "config.toml": True, ".tmp": True, "plugins": False})
        self.assertEqual(seen["plugins"], {"cache": False, "data": True})
        self.assertEqual(seen["cache"], {"m": True, "codexm": True, "remote": True})
        self.assertEqual(seen["sqlite"], str(self.codex))
        self.assertFalse(home.exists())

    def test_codex_01_the_environments_sqlite_home_is_kept(self):
        self.rig("codex", "hi", env={"CODEX_SQLITE_HOME": "/elsewhere"})
        self.assertEqual(self.launched()["sqlite"], "/elsewhere")

    def test_codex_01_a_later_launch_reuses_the_path_and_a_running_one_takes_the_next(self):
        import fcntl
        self.rig("codex", "hi")
        root = self.home / ".rig" / "codex"
        with (root / "1.lock").open("w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.rig("codex", "hi")
        self.rig("codex", "hi")
        self.assertEqual([Path(call["home"]) for call in self.codex_calls()], [root / "1", root / "2", root / "1"])

    def test_launch_18_codex_gets_what_the_launch_loaded_for_the_hook(self):
        self.rig("codex", "use", "web", "hi")
        self.assertEqual(self.launched()["notice"], ["codex", "base + web", ""])

    def test_codex_02_a_pin_copy_leaves_claude_code_mods_out_of_its_hooks(self):
        ckout = self.checkout()
        (ckout / "hooks").mkdir()
        hooks = {"SessionStart": [{"hooks": [{"type": "command", "command": "true"}]}]}
        (ckout / "hooks" / "hooks.json").write_text(json.dumps({"hooks": hooks, "modules": ["./switch.ts"]}))
        away = self.home / "work"
        away.mkdir()
        self.rig("pin", str(ckout))
        result = self.rig("codex", "hi", cwd=away)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.launched()["pin_hooks"], {"b/local/hooks/hooks.json": {"hooks": hooks}})
        self.assertIn("modules", json.loads((ckout / "hooks" / "hooks.json").read_text()))

    def test_codex_02_a_loaded_pin_is_copied_under_rig_pins(self):
        ckout = self.checkout()
        subprocess.run(["git", "init", "-q", str(ckout)], check=True)
        (ckout / ".gitignore").write_text("scratch.txt\n")
        (ckout / "scratch.txt").write_text("ignored")
        (ckout / "linked.md").symlink_to(ckout / "skills" / "go" / "SKILL.md")
        away = self.home / "work"
        away.mkdir()
        self.rig("pin", str(ckout))
        result = self.rig("codex", "hi", cwd=away)
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = self.launched()
        self.assertEqual(seen["pins"], ["b/local/.claude-plugin/plugin.json", "b/local/.gitignore",
                                        "b/local/linked.md", "b/local/skills/go/SKILL.md"])
        self.assertEqual(seen["pin_links"], [])
        self.assertEqual(seen["cache"], {"m": True, "codexm": True, "remote": True, "rig-pins": False})
        self.assertEqual(self.states(seen), {"a@m": True, "b@codexm": False, "x@codexm": False, "b@rig-pins": True})
        self.assertIn("📌 b  ~/src/b", result.stderr)
        self.assertNotIn("not installed in Codex", result.stderr)

    def test_codex_02_a_checkout_outside_git_is_copied_whole_less_git(self):
        ckout = self.checkout()
        (ckout / ".git").mkdir()
        (ckout / ".git" / "HEAD").write_text("ref")
        away = self.home / "work"
        away.mkdir()
        self.rig("pin", str(ckout))
        self.rig("codex", "hi", cwd=away)
        self.assertEqual(self.launched()["pins"], ["b/local/.claude-plugin/plugin.json", "b/local/skills/go/SKILL.md"])

    def test_codex_03_remote_plugins_are_left_to_codex_and_named(self):
        result = self.rig("codex", "hi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("pages@remote", self.states(self.launched()))
        self.assertIn("left to Codex, which takes no override for its remote plugins: pages", result.stderr)

    def test_codex_04_incomplete_cache_entries_are_not_installs(self):
        cache = self.codex / "plugins" / "cache"
        (cache / "other" / "incomplete" / "1.0").mkdir(parents=True)
        (cache / "other" / "linked").mkdir()
        (cache / "other" / "linked" / "1.0").symlink_to(cache / "m" / "a" / "1.0")
        self.rig("codex", "hi")
        self.assertEqual(self.states(self.launched()), {"a@m": True, "b@codexm": True, "x@codexm": False})

    def test_codex_05_a_plugin_codex_hasnt_installed_is_named_with_its_install(self):
        result = self.rig("codex", "use", "web", "hi")
        self.assertIn("not installed in Codex, so not loaded: c@codexm; `codex plugin add <plugin>` installs one",
                      result.stderr)
        self.catalog.unlink()
        result = self.rig("codex", "use", "web", "hi")
        self.assertIn("not installed in Codex, so not loaded: c@n;", result.stderr)
        self.assertNotIn("not installed in Codex", self.rig("codex", "hi").stderr)

    def test_codex_06_what_the_session_wrote_comes_back(self):
        self.env["RIG_TEST_CODEX_WRITES"] = "1"
        self.env["RIG_TEST_EXIT"] = "3"
        result = self.rig("codex", "hi")
        self.assertEqual(result.returncode, 3, result.stderr)
        self.assertEqual((self.codex / "config.toml").read_text(), USER_CODEX_CONFIG + '\n[tui]\ntheme = "dracula"\n')
        self.assertEqual((self.codex / "made.json").read_text(), "new")
        self.assertEqual((self.codex / "auth.json").read_text(), "refreshed")
        self.assertEqual((self.codex / "plugins" / "cache" / "added" / "plugin.txt").read_text(), "installed in the session")
        self.assertFalse((self.codex / "plugins" / "cache" / "rig-pins").exists())
        self.assertEqual([p.name for p in (self.home / ".rig" / "codex").iterdir()], ["1.lock"])

    def test_codex_06_a_folder_both_homes_hold_stays_the_users(self):
        result = self.rig("codex", "hi", env={"RIG_TEST_CODEX_COLLIDES": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.codex / "plugins" / "cache" / "codexm" / "made.txt").exists())
        self.assertIn("made ~/.codex/plugins/cache/codexm anew in a rig launch; the user's copy is kept", result.stderr)

    def test_codex_01_codex_home_from_the_environment(self):
        moved = self.home / "codex-home"
        self.codex.rename(moved)
        result = self.rig("codex", "hi", env={"CODEX_HOME": str(moved)})
        self.assertEqual(result.returncode, 0, result.stderr)
        seen = self.launched()
        self.assertEqual(seen["sqlite"], str(moved))
        self.assertTrue(seen["links"]["auth.json"])

    def test_codex_04_an_unreadable_cache_stops_the_launch(self):
        cache = self.codex / "plugins" / "cache"
        cache.rename(cache.with_name("old-cache"))
        cache.write_text("not a directory")
        result = self.rig("codex", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("can't read Codex's local plugin cache", result.stderr)
        self.assertEqual(self.codex_calls(), [])

    def test_codex_09_launch_finds_new_installs_without_calling_plugin_list(self):
        self.rig("codex", "hi")
        cache_codex_plugin(self.codex, "c@new")
        self.rig("codex", "use", "web", "hi")
        first, second = self.codex_calls()
        self.assertNotIn("c@new", self.states(first))
        self.assertTrue(self.states(second)["c@new"])
        self.assertFalse(Path(f"{self.argv_log}.plugin-list").exists())

    def test_codex_09_empty_home_can_launch_with_a_pin(self):
        fresh = self.home / "fresh-codex"
        self.rig("pin", str(self.checkout()))
        work = self.home / "work"
        work.mkdir()
        result = self.rig("codex", "hi", env={"CODEX_HOME": str(fresh)}, cwd=work)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.states(self.launched()), {"b@rig-pins": True})
        self.assertFalse(Path(f"{self.argv_log}.plugin-list").exists())

    def test_codex_07_sandbox_is_codexs_own(self):
        self.rig("codex", "--sandbox", "read-only", "hi")
        self.assertEqual(self.launched()["argv"][2:], ["--sandbox", "read-only", "hi"])

    def test_codex_08_claude_settings_and_environment_are_left_alone(self):
        before = self.claude_settings.read_text()
        self.rig("codex", "hi")
        self.assertEqual(self.claude_settings.read_text(), before)
        self.assertEqual(self.launched()["claude_env"], [])

    def test_codex_10_picker_cancel_unchanged_and_resume(self):
        thread = "e1255af7-8eab-45a0-996c-59b1f3c9c77e"
        fake = self.bin / "codex"
        observer = fake.rename(self.bin / "observe-codex")
        self.env.update(RIG_TEST_THREAD=thread, RIG_TEST_SKILL=str(REPO / ".codex-plugin/skills/switch/SKILL.md"))
        for name in ("uv", "rig"):
            wrapper = self.bin / name
            wrapper.write_text("#!/bin/sh\nexit 99\n")
            wrapper.chmod(0o755)
        fake.write_text(f"#!{sys.executable}\n" + textwrap.dedent(f"""
            import json, os, subprocess, sys, tty
            from pathlib import Path
            args = sys.argv[1:]
            if args[:1] in (["plugin"], ["--help"]):
                os.execv({str(observer)!r}, [{str(observer)!r}, *args])
            subprocess.run([{str(observer)!r}, *args], check=True)
            assert os.get_terminal_size(0).lines == 29
            os.write(1, b"\\x1b[?2026h\\x1b[2J  >_ \\x1b[1mOpenAI Codex\\x1b[22m\\x1b[2m (v0.172.0)\\x1b[?2026l")
            if "resume" in args:
                sys.exit(0)
            tty.setraw(0)
            setting = next(a for a in args if a.startswith("shell_environment_policy.set."))
            env = dict(os.environ, RIG_CODEX_PICKER_REQUEST=json.loads(setting.split("=", 1)[1]),
                       CODEX_THREAD_ID=os.environ["RIG_TEST_THREAD"])
            skill = Path(env["RIG_TEST_SKILL"])
            command = skill.read_text().split("```sh", 1)[1].split("```", 1)[0]
            for expected, feedback in ((b"s", ""), (b"s", "Switch ignored. This session already uses base."),
                                       (b"\\x04", "")):
                result = subprocess.run(["sh", "-c", command], cwd=skill.parent, env=env,
                                        capture_output=True, text=True, check=True)
                assert result.stdout.strip() == feedback, (result.stdout, feedback)
                assert os.get_terminal_size(0).lines == 30
                assert os.read(0, 1) == expected
        """))
        fake.chmod(0o755)
        self.write_rigs("rigs:\n  base: {plugins: []}\n  web: {plugins: [b@m]}\n")
        code, output = self.rig_tty(keys=["escape", "s", "g", "s", "space", "g"],
                                    script=REPO / "dev" / "codex-switch.py")
        self.assertEqual(code, 0, output)
        first, resumed = self.codex_calls()
        self.assertEqual(output.count("Rig session · Launched base"), 2)
        self.assertEqual(output.count("Rig session · Switched to base + web"), 2)
        self.assertEqual(output.count("\x1b[?2026l\x1b7\x1b[30;1H"), 2)
        self.assertFalse(self.states(first)["b@codexm"])
        self.assertTrue(self.states(resumed)["b@codexm"])
        self.assertEqual(resumed["argv"][-2:], ["resume", thread])

    def test_tool_03_a_codex_command_runs_unchanged(self):
        self.rig("codex", "exec", "hi")
        self.rig("codex", "e", "hi")
        self.assertEqual([(call["argv"], call["home"]) for call in self.codex_calls()],
                         [(["exec", "hi"], None), (["e", "hi"], None)])

    def test_tool_04_an_option_codex_doesnt_take_is_refused(self):
        result = self.rig("codex", "--nope")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("neither rig nor Codex takes it", result.stderr)
        self.assertEqual(self.codex_calls(), [])

    def test_tool_05_install_makes_codex_run_rig(self):
        result = self.rig("install-cli")
        self.assertEqual(result.returncode, 0, result.stderr)
        snippet = (self.home / ".zsh" / "rig.zsh").read_text()
        self.assertIn('codex() { rig codex "$@" }', snippet)
        self.assertIn('claude() { rig claude "$@" }', snippet)
        found = subprocess.run(["zsh", "-ic", "whence -w codex"], capture_output=True, text=True,
                               env=self.env, stdin=subprocess.DEVNULL)
        self.assertIn("codex: function", found.stdout)
        self.assertIn("✓ claude runs rig", self.rig("doctor").stdout)


class ToolChoice(RigCase):
    """TOOL-06..10: a launch as `rig` offers the tools on PATH, and the user chooses among more than one."""

    def setUp(self):
        super().setUp()
        self.write_rigs(BASIC_RIGS)
        self.write_installed("a@m", "b@m", "c@n")
        fake = self.bin / "codex"
        fake.write_text(FAKE_CODEX.format(python=sys.executable))
        fake.chmod(0o755)
        codex = self.home / ".codex"
        (codex / "plugins" / "cache").mkdir(parents=True)
        (codex / "config.toml").write_text(USER_CODEX_CONFIG)
        cache_codex_plugin(codex, "a@m")

    def codex_calls(self) -> list[list[str]]:
        path = Path(f"{self.argv_log}.codex")
        return [json.loads(line)["argv"] for line in path.read_text().splitlines()] if path.exists() else []

    def test_tool_06_one_tool_on_path_launches_without_asking(self):
        (self.bin / "codex").unlink()
        result = self.rig("-p", "hi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.claude_calls()), 1)

    def test_tool_06_no_tool_on_path_is_refused(self):
        result = self.rig("-p", "hi", env={"PATH": str(self.home / "empty")})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("none of the tools rig launches is on PATH: claude, codex, grok", result.stderr)

    def test_tool_02_a_named_tool_launches_without_asking(self):
        result = self.rig("codex", "hi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.codex_calls()), 1)
        self.assertEqual(self.claude_calls(), [])

    def test_tool_08_more_than_one_tool_and_no_terminal_is_refused(self):
        result = self.rig("-p", "hi")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("the launch must name one: rig claude, rig codex", result.stderr)
        self.assertEqual((self.claude_calls(), self.codex_calls()), ([], []))

    def test_tool_08_none_with_more_than_one_tool_is_refused(self):
        status, output = self.rig_tty("use", "none")
        self.assertNotEqual(status, 0, output)
        self.assertIn("name it: rig claude use none, rig codex use none", output)

    def test_tool_04_an_option_only_one_tool_takes_offers_that_tool(self):
        result = self.rig("-m", "gpt-5", "hi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.codex_calls()[-1][-3:], ["-m", "gpt-5", "hi"])
        self.assertEqual(self.claude_calls(), [])

    def test_tool_04_an_option_no_tool_takes_is_refused(self):
        result = self.rig("--nope")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unknown option --nope; neither rig nor Claude Code or Codex takes it", result.stderr)

    def test_tool_03_a_command_one_tool_lists_runs_that_tool(self):
        self.rig("exec", "hi")
        self.rig("mcp", "list")
        self.assertEqual(self.codex_calls(), [["exec", "hi"]])
        self.assertEqual(self.claude_calls(), [["mcp", "list"]])

    def test_tool_10_a_command_more_than_one_tool_lists_is_refused(self):
        result = self.rig("plugin", "list")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("name the tool: rig claude plugin, rig codex plugin", result.stderr)

    def test_tool_07_the_picker_opens_to_choose_and_t_moves_to_the_next_tool(self):
        status, output = self.rig_tty("use", "web", "hi", keys=["t", "g"])
        self.assertEqual(status, 0, output)
        self.assertIn("Claude Code", output)
        self.assertEqual(self.claude_calls(), [])
        self.assertEqual(self.codex_calls()[-1][-1], "hi")

    def test_tool_07_the_picker_starts_on_the_first_tool_whatever_launched_last(self):
        self.rig("codex", "before")
        status, output = self.rig_tty("hi there", keys=["g"])
        self.assertEqual(status, 0, output)
        self.assertEqual(self.claude_calls()[-1][-1], "hi there")
        self.assertEqual(len(self.codex_calls()), 1)


if __name__ == "__main__":
    unittest.main()
