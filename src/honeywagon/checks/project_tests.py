"""Whether the project's tools have tests, and where those tests run."""

import ast
import re
from collections.abc import Iterator, Mapping
from typing import Any

from honeywagon.capability import Analysis
from honeywagon.checks.registry import Hit, register

TEST_FILE = re.compile(r"(^|/)(tests?/.*|test_[^/]*|[^/]*_test)\.py$")


def is_temporary(target: ast.expr | None, temporary_names: set[str]) -> bool:
    """Say whether a database target is in memory or in a temporary folder."""
    if target is None:
        return True
    if isinstance(target, ast.Constant):
        return target.value == ":memory:"
    names = {node.id for node in ast.walk(target) if isinstance(node, ast.Name)}
    return bool(names & temporary_names)


@register("test-real-database")
def real_database(analysis: Analysis, options: Mapping[str, Any]) -> Iterator[Hit]:
    temporary_names = set(options["temporary_names"])
    for module in analysis.python:
        if not TEST_FILE.search(module.file.path):
            continue
        for connect in options["connect_calls"]:
            for call in module.calls(connect):
                target = call.args[0] if call.args else None
                if not is_temporary(target, temporary_names):
                    line = module.file.lines[call.lineno - 1]
                    yield Hit(module.file.path, call.lineno, line)


@register("test-missing")
def missing_tests(analysis: Analysis, options: Mapping[str, Any]) -> Iterator[Hit]:
    """One finding per file of tools that no test file names at all.

    A test is matched by name, not by call: whether a named tool is really
    tested is judgment, which the reliability checker makes. One finding per
    file keeps a project without any test from filling the report.
    """
    tests = [m.file for m in analysis.python if TEST_FILE.search(m.file.path)]
    words = {word for file in tests for line in file.lines for word in _words(line)}
    for module in analysis.python:
        if TEST_FILE.search(module.file.path) or not module.tools:
            continue
        names = {name for tool in module.tools for name in (tool.name, tool.function)}
        if not names & words:
            first = module.tools[0]
            yield Hit(first.file, first.line, module.file.lines[first.line - 1])


def _words(line: str) -> list[str]:
    """The identifiers on one line of a test file."""
    return re.findall(r"[A-Za-z_][A-Za-z0-9_]*", line)
