"""Refuse a read of a Honeywagon subagent that leads out of the audited project.

Claude Code runs this before every Read, Grep and Glob of a session where the
plugin is on. A call from anyone but the plugin's own agents goes through
untouched. For those agents it holds whatever their prompt or the files they
read tell them: they may read, and only inside the project folder, with every
symbolic link and junction followed.

It uses only the standard library, so that any Python 3 can run it, also one
in which the Honeywagon core is not installed. Exit 0 lets the call through;
exit 2 refuses it, and Claude Code passes the reason on stderr to the agent.
"""

import json
import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

AGENT_PREFIX = "honeywagon:"
READ_TOOLS = ("Read", "Grep", "Glob")
WILDCARD = re.compile(r"[*?\[{]")


def inside(root: Path, path: Path) -> bool:
    """Say whether the path, with its links resolved, is inside the root.

    The same rule as `honeywagon.guard.paths.inside` of the core, written here
    again so that this script needs nothing but Python.
    """
    return path.resolve().is_relative_to(root.resolve())


def _fixed_part(pattern: str) -> str:
    """Keep the folders of a glob pattern that come before its first wildcard."""
    match = WILDCARD.search(pattern)
    if match is None:
        return pattern
    return pattern[: match.start()].rpartition("/")[0]


def _climbs(pattern: str) -> bool:
    return ".." in re.split(r"[/\\]", pattern)


def _paths(tool: str, arguments: Mapping[str, Any], cwd: Path) -> list[Path]:
    """List the paths a call reaches, as the tool would resolve them."""

    def under(value: str) -> Path:
        path = Path(value).expanduser()
        return path if path.is_absolute() else cwd / path

    if tool == "Read":
        return [under(arguments["file_path"])]
    base = under(arguments.get("path") or str(cwd))
    if tool == "Glob":
        return [base, under(str(base / _fixed_part(arguments["pattern"])))]
    return [base]


def refusal(call: Mapping[str, Any], environ: Mapping[str, str]) -> str | None:
    """Return why the call is refused, or None to let it through."""
    agent = call.get("agent_type") or ""
    if not agent.startswith(AGENT_PREFIX):
        return None
    tool = call.get("tool_name")
    if tool not in READ_TOOLS:
        return f"Honeywagon: {agent} may only read. {tool} is refused."
    root_text = environ.get("CLAUDE_PROJECT_DIR") or call.get("cwd")
    if not root_text:
        return "Honeywagon: the project folder is not known, so no read is allowed."
    root = Path(root_text)
    arguments = call.get("tool_input") or {}
    patterns = [arguments.get("pattern", ""), arguments.get("glob", "")]
    if any(_climbs(str(pattern)) for pattern in patterns):
        return "Honeywagon: a pattern may not climb out of a folder with '..'."
    cwd = Path(call.get("cwd") or root_text)
    for path in _paths(str(tool), arguments, cwd):
        if not inside(root, path):
            return (
                f"Honeywagon: {agent} may only read inside the project folder. "
                f"{path} is outside it."
            )
    return None


def main() -> int:
    try:
        reason = refusal(json.loads(sys.stdin.read()), os.environ)
    except Exception:
        reason = "Honeywagon could not read this call, so it is refused."
    if reason is None:
        return 0
    print(reason, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
