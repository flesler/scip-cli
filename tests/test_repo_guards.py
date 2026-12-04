"""Repository guardrails for e2e harness and fixture conventions."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from tests import e2e_harness, fixture_catalog

REPO = Path(__file__).resolve().parents[1]
COMMANDS_DIR = REPO / "scip_cli" / "commands"
TEST_FILES = sorted(p for p in REPO.glob("tests/test_*.py") if p.name != "test_repo_guards.py")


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
        if isinstance(value, tuple):
            for item in value:
                if isinstance(item, str) and (item.startswith("src/") or item.startswith("bin/")):
                    paths.add(item)
    return paths


class TestE2eHarnessGuards:
    def test_command_setup_paths_match_session_setup_imports(self):
        expected = _commands_using_session_setup()
        actual = set(e2e_harness.COMMAND_SETUP_PATHS)
        assert actual == expected, f"extra patches: {actual - expected}; missing patches: {expected - actual}"

    @pytest.mark.parametrize("path", sorted(REPO.glob("tests/test_e2e*.py")), ids=lambda p: p.name)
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

    @pytest.mark.parametrize("path", TEST_FILES, ids=lambda p: p.name)
    def test_tests_use_fixture_catalog_paths(self, path: Path):
        if path.name == "fixture_catalog.py":
            return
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
