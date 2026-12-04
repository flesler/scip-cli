"""Repository guardrails: CLI docs parity and e2e conventions."""

from __future__ import annotations

import argparse
import ast
import re
from pathlib import Path

import pytest

from scip_cli.__main__ import build_parser
from tests import e2e_harness, fixture_catalog

REPO = Path(__file__).resolve().parents[1]
COMMANDS_DIR = REPO / "scip_cli" / "commands"
SKILL_PATH = REPO / "scip_cli" / "SKILL.md"
README_PATH = REPO / "README.md"
# `skill` dumps this file; no separate ### section in SKILL.md
SKILL_DOC_COMMANDS_EXEMPT = frozenset({"skill"})


def _long_options(action: argparse.Action) -> set[str]:
    return {opt for opt in action.option_strings if opt.startswith("--")}


def _collect_cli_spec() -> tuple[set[str], dict[str, set[str]]]:
    parser = build_parser()
    global_flags: set[str] = set()
    for action in parser._actions:
        if action.option_strings and action.dest not in {"command", "help"}:
            global_flags |= _long_options(action)

    commands: dict[str, set[str]] = {}
    for action in parser._actions:
        if not isinstance(action, argparse._SubParsersAction):
            continue
        for name, sub in action.choices.items():
            flags: set[str] = set()
            for sub_action in sub._actions:
                if sub_action.option_strings and sub_action.dest != "help":
                    flags |= _long_options(sub_action)
            commands[name] = flags
    return global_flags, commands


def _parse_skill_usage() -> dict[str, set[str]]:
    text = SKILL_PATH.read_text(encoding="utf-8")
    usage_by_cmd: dict[str, set[str]] = {}
    for match in re.finditer(r"^### (\w+)\s*\n\n```bash\n([^\n`]+)", text, flags=re.MULTILINE):
        cmd, usage = match.group(1), match.group(2)
        usage_by_cmd[cmd] = set(re.findall(r"--[\w-]+", usage))
    return usage_by_cmd


def _readme_commands_section() -> str:
    text = README_PATH.read_text(encoding="utf-8")
    start = text.index("### Commands")
    end = text.index("### Examples", start)
    return text[start:end]


def _parse_readme_command_flags() -> dict[str, set[str]]:
    section = _readme_commands_section()
    by_cmd: dict[str, set[str]] = {}
    for line in section.splitlines():
        m = re.match(r"- `(\w+)", line)
        if not m:
            continue
        by_cmd[m.group(1)] = set(re.findall(r"--[\w-]+", line))
    return by_cmd


def _commands_using_session_setup() -> set[str]:
    paths: set[str] = set()
    for path in sorted(COMMANDS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.ImportFrom) or node.module != "session":
                continue
            if any(alias.name == "setup" for alias in node.names):
                module = f"scip_cli.commands.{path.stem}.setup"
                paths.add(module)
    return paths


def _fixture_catalog_paths() -> set[str]:
    paths: set[str] = set()
    for name, value in vars(fixture_catalog).items():
        if name.startswith("_"):
            continue
        if isinstance(value, str) and (value.startswith("src/") or value.startswith("bin/")):
            paths.add(value)
    return paths


class TestCliDocsParity:
    def test_subcommands_documented_in_skill_and_readme(self):
        _, argparse_commands = _collect_cli_spec()
        skill_commands = set(_parse_skill_usage())
        readme_commands = set(_parse_readme_command_flags())

        skill_expected = set(argparse_commands) - SKILL_DOC_COMMANDS_EXEMPT
        assert skill_commands == skill_expected, (
            f"SKILL missing commands: {skill_expected - skill_commands}; "
            f"extra in SKILL: {skill_commands - skill_expected}"
        )
        assert readme_commands == set(argparse_commands), (
            f"README missing commands: {set(argparse_commands) - readme_commands}; "
            f"extra in README: {readme_commands - set(argparse_commands)}"
        )

    def test_flags_in_skill_match_argparse(self):
        _, argparse_commands = _collect_cli_spec()
        skill_usage = _parse_skill_usage()

        missing_skill: list[str] = []
        extra_skill: list[str] = []
        for cmd, flags in sorted(argparse_commands.items()):
            if cmd in SKILL_DOC_COMMANDS_EXEMPT:
                continue
            documented = skill_usage.get(cmd, set())
            for flag in sorted(flags - documented):
                missing_skill.append(f"{cmd} {flag}")
            for flag in sorted(documented - flags):
                extra_skill.append(f"{cmd} {flag}")

        assert not missing_skill, "SKILL usage missing flags: " + ", ".join(missing_skill)
        assert not extra_skill, "SKILL usage documents unknown flags: " + ", ".join(extra_skill)

    def test_argparse_flags_covered_by_skill_or_readme(self):
        _, argparse_commands = _collect_cli_spec()
        skill_usage = _parse_skill_usage()
        readme_flags = _parse_readme_command_flags()

        missing: list[str] = []
        for cmd, flags in sorted(argparse_commands.items()):
            if cmd in SKILL_DOC_COMMANDS_EXEMPT:
                documented = readme_flags.get(cmd, set())
            else:
                documented = skill_usage.get(cmd, set()) | readme_flags.get(cmd, set())
            for flag in sorted(flags - documented):
                missing.append(f"{cmd} {flag}")

        assert not missing, "Flags missing from SKILL usage and README Commands: " + ", ".join(missing)


class TestE2eHarnessGuards:
    def test_command_setup_paths_match_session_setup_imports(self):
        expected = _commands_using_session_setup()
        actual = set(e2e_harness.COMMAND_SETUP_PATHS)
        assert actual == expected, f"extra patches: {actual - expected}; missing patches: {expected - actual}"

    @pytest.mark.parametrize(
        "path",
        sorted(REPO.glob("tests/test_e2e*.py")),
        ids=lambda p: p.name,
    )
    def test_e2e_files_avoid_subprocess_cli_and_reindex(self, path: Path):
        text = path.read_text(encoding="utf-8")
        assert "import subprocess" not in text, f"{path.name} must invoke CLI in-process (no subprocess)"
        assert "from subprocess" not in text, f"{path.name} must invoke CLI in-process (no subprocess)"
        for match in re.finditer(r"run_cli\(\s*(\[[^\]]*\])", text):
            argv = match.group(1)
            if not re.search(r"""['"]reindex['"]""", argv):
                continue
            if "--help" in argv:
                continue
            pytest.fail(f"{path.name} must not execute reindex in e2e (mutates user cache): {argv}")
        for match in re.finditer(r"""\.run\(\s*['"]reindex['"]""", text):
            pytest.fail(f"{path.name} must not execute reindex via cli.run: {match.group(0)}")

    @pytest.mark.parametrize(
        "path",
        sorted(REPO.glob("tests/test_e2e*.py")),
        ids=lambda p: p.name,
    )
    def test_e2e_files_use_fixture_catalog_paths(self, path: Path):
        catalog_paths = _fixture_catalog_paths()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if node.value not in catalog_paths:
                continue
            lineno = node.lineno or 0
            msg = f"{path.name}:{lineno} hardcodes {node.value!r}; import from tests.fixture_catalog"
            pytest.fail(msg)
