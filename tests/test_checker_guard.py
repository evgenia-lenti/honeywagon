"""The hook of the plugin keeps the plugin's agents to reading inside the project.

The script is run as Claude Code runs it: a JSON call on stdin, an answer in the
exit code. No model is involved.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
from conftest import link_folder

PLUGIN = Path(__file__).resolve().parent.parent / "runners" / "claude_code"
SCRIPT = PLUGIN / "hooks" / "checker_guard.py"
FILTER = PLUGIN / "bin" / "honeywagon-guard"
AGENT = "honeywagon:access-checker"


def load_guard() -> ModuleType:
    spec = importlib.util.spec_from_file_location("checker_guard", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


guard = load_guard()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "server.py").write_text("x = 1\n", encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "notes.md").write_text("private\n", encoding="utf-8")
    return root


def call(
    project: Path, tool: str = "Read", agent: str | None = AGENT, **arguments: Any
) -> dict[str, Any]:
    if tool == "Read" and not arguments:
        arguments = {"file_path": str(project / "server.py")}
    values: dict[str, Any] = {
        "session_id": "s",
        "cwd": str(project),
        "hook_event_name": "PreToolUse",
        "tool_name": tool,
        "tool_input": arguments,
    }
    if agent is not None:
        values["agent_type"] = agent
    return values


def refusal(project: Path, values: dict[str, Any]) -> str | None:
    reason: str | None = guard.refusal(values, {"CLAUDE_PROJECT_DIR": str(project)})
    return reason


def test_read_inside_the_project_goes_through(project: Path) -> None:
    assert refusal(project, call(project)) is None


def test_main_session_is_never_stopped(project: Path) -> None:
    values = call(project, agent=None, file_path=str(project.parent / "outside"))

    assert refusal(project, values) is None


def test_agent_of_another_plugin_is_never_stopped(project: Path) -> None:
    values = call(project, agent="other:reader", file_path="/etc/passwd")

    assert refusal(project, values) is None


@pytest.mark.parametrize("tool", ["Write", "Edit", "Bash", "WebFetch", "Agent"])
def test_tool_that_is_not_a_read_is_refused(project: Path, tool: str) -> None:
    assert refusal(project, call(project, tool, command="ls")) is not None


def test_read_outside_the_project_is_refused(project: Path) -> None:
    outside = project.parent / "outside" / "notes.md"

    reason = refusal(project, call(project, file_path=str(outside)))

    assert reason is not None
    assert "outside" in reason


def test_read_of_the_home_folder_is_refused(project: Path) -> None:
    assert refusal(project, call(project, file_path="~/.ssh/id_rsa")) is not None


def test_read_that_climbs_out_is_refused(project: Path) -> None:
    climbing = str(project / ".." / "outside" / "notes.md")

    assert refusal(project, call(project, file_path=climbing)) is not None


def test_read_through_a_folder_link_to_outside_is_refused(project: Path) -> None:
    link_folder(project / "docs", project.parent / "outside")

    values = call(project, file_path=str(project / "docs" / "notes.md"))

    assert refusal(project, values) is not None


def test_grep_in_the_project_goes_through(project: Path) -> None:
    assert refusal(project, call(project, "Grep", pattern="def ")) is None


def test_grep_in_a_folder_outside_is_refused(project: Path) -> None:
    values = call(project, "Grep", pattern="key", path=str(project.parent))

    assert refusal(project, values) is not None


def test_grep_with_a_file_filter_that_climbs_is_refused(project: Path) -> None:
    values = call(project, "Grep", pattern="key", glob="../**")

    assert refusal(project, values) is not None


@pytest.mark.parametrize("pattern", ["**/*.py", "src/**/*.md", "*"])
def test_glob_in_the_project_goes_through(project: Path, pattern: str) -> None:
    assert refusal(project, call(project, "Glob", pattern=pattern)) is None


@pytest.mark.parametrize("pattern", ["../**", "**/../../*", "../outside/*.md"])
def test_glob_that_climbs_is_refused(project: Path, pattern: str) -> None:
    assert refusal(project, call(project, "Glob", pattern=pattern)) is not None


def test_glob_with_an_absolute_pattern_outside_is_refused(project: Path) -> None:
    pattern = (project.parent / "outside").as_posix() + "/*.md"

    assert refusal(project, call(project, "Glob", pattern=pattern)) is not None


def test_glob_in_a_folder_outside_is_refused(project: Path) -> None:
    values = call(project, "Glob", pattern="*.md", path=str(project.parent))

    assert refusal(project, values) is not None


def test_without_a_project_folder_nothing_is_read(project: Path) -> None:
    values = call(project)
    del values["cwd"]

    assert guard.refusal(values, {}) is not None


def run_script(
    command: list[str], stdin: str, project: Path
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        command,
        input=stdin.encode("utf-8"),
        capture_output=True,
        check=False,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(project)},
    )


def test_script_refuses_with_exit_code_2_and_a_reason(project: Path) -> None:
    stdin = json.dumps(call(project, file_path="~/.ssh/id_rsa"))

    done = run_script([sys.executable, "-I", str(SCRIPT)], stdin, project)

    assert done.returncode == 2
    assert b"Honeywagon" in done.stderr


def test_script_lets_a_read_inside_through_silently(project: Path) -> None:
    done = run_script(
        [sys.executable, "-I", str(SCRIPT)], json.dumps(call(project)), project
    )

    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")


def test_script_refuses_what_it_cannot_read(project: Path) -> None:
    done = run_script([sys.executable, "-I", str(SCRIPT)], "not json", project)

    assert done.returncode == 2


def test_script_needs_nothing_but_the_standard_library() -> None:
    imported = {
        line.split()[1].split(".")[0]
        for line in SCRIPT.read_text(encoding="utf-8").splitlines()
        if line.startswith(("import ", "from "))
    }

    assert imported <= set(sys.stdlib_module_names)


def test_filter_starts_with_its_interpreter_and_installs_nothing() -> None:
    script = FILTER.read_bytes()

    assert script.startswith(b"#!/bin/sh\n")
    assert b"\r" not in script
    assert b"pip" not in script


needs_sh = pytest.mark.skipif(shutil.which("sh") is None, reason="needs a Unix shell")


@needs_sh
def test_filter_lets_the_main_session_through_without_python(project: Path) -> None:
    stdin = json.dumps(call(project, agent=None, file_path="/etc/passwd"))

    done = run_script(["sh", str(FILTER)], stdin, project)

    assert (done.returncode, done.stderr) == (0, b"")


@needs_sh
def test_filter_passes_the_plugins_agents_to_the_script(project: Path) -> None:
    stdin = json.dumps(call(project, file_path="~/.ssh/id_rsa"))

    done = run_script(["sh", str(FILTER)], stdin, project)

    assert done.returncode == 2
    assert b"outside" in done.stderr
