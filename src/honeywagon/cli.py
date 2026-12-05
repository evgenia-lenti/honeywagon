"""The `audit` command."""

import argparse
import io
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from importlib.metadata import version
from pathlib import Path

from honeywagon.classify import COUNTING_CONFIDENCES
from honeywagon.datafiles import load_texts
from honeywagon.deps.osv import osv_lookup
from honeywagon.detect import detect
from honeywagon.files import load_project
from honeywagon.guard.redact import safe_evidence
from honeywagon.model_findings import (
    InputError,
    parse_finalize_input,
    parse_validate_input,
    verify,
)
from honeywagon.models import RunResult
from honeywagon.pipeline import finalize_audit, run_audit
from honeywagon.report import render_json, render_markdown, render_text

# A usage error exits with 2, which argparse does by itself.
EXIT_OK = 0
EXIT_CRITICAL = 1

RENDERERS = {"text": render_text, "json": render_json, "markdown": render_markdown}


def exit_code(result: RunResult) -> int:
    """Signal a critical finding to a calling script. It blocks nothing."""
    has_critical = any(
        finding.severity == "critical" and finding.confidence in COUNTING_CONFIDENCES
        for finding in result.findings
    )
    return EXIT_CRITICAL if has_critical else EXIT_OK


def _report_options(parser: argparse.ArgumentParser, lookup: bool) -> None:
    """Add the options of a command that writes a report.

    Only the plain audit can look up dependencies. The full audit cannot, so
    that allowing its command in advance never allows sending anything out.
    """
    parser.add_argument(
        "--format",
        choices=tuple(RENDERERS),
        default="text",
        help="text for a terminal (default), markdown for a conversation or a "
        "document, json for a machine",
    )
    if lookup:
        parser.add_argument(
            "--lookup",
            action="store_true",
            help="ask the OSV database about known security problems of the "
            "dependencies. This sends their names and versions to api.osv.dev, "
            "and nothing else. Without it nothing is sent anywhere",
        )
    parser.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit with 0 also when a critical finding exists, for a caller "
        "that shows every other exit code as a failure",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audit",
        description="Audit a skill, plugin, MCP server or agent. Read-only, advisory.",
        epilog="Also: 'audit validate <folder> --input <file>' and 'audit finalize "
        "<folder> --input <file>', which read the findings of the checkers with a "
        "model from a JSON file in ~/.honeywagon/runs/.",
    )
    parser.add_argument("folder", type=Path, help="the project folder to audit")
    _report_options(parser, lookup=True)
    parser.add_argument(
        "--version", action="version", version=f"honeywagon {version('honeywagon')}"
    )
    return parser


def build_validate_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audit validate",
        description="Check the findings of one checker with a model against the "
        'files. Reads {"checker": ..., "findings": [...]} from the input file and '
        "writes, as JSON, which findings could not be verified and why.",
    )
    parser.add_argument("folder", type=Path, help="the project folder audited")
    _input_option(parser)
    return parser


def build_finalize_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="audit finalize",
        description="Run the audit and join to it the findings of the checkers "
        'with a model. Reads {"checkers": {...}} from the input file. It never '
        "looks up dependencies: use 'audit <folder> --lookup' for that.",
    )
    parser.add_argument("folder", type=Path, help="the project folder audited")
    _input_option(parser)
    _report_options(parser, lookup=False)
    return parser


def runs_folder() -> Path:
    """Return the one folder through which findings reach the core.

    The findings come from a model session, and a shell command that carries
    JSON is held for approval by Claude Code, so they are written to a file
    here instead. The folder is outside every audited project.
    """
    return Path.home() / ".honeywagon" / "runs"


def _input_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="the JSON file of findings, inside ~/.honeywagon/runs/. It is "
        "deleted once read, since a checker may have copied a secret into it",
    )


def _take_input(parser: argparse.ArgumentParser, path: Path) -> str:
    """Read the input file and delete it.

    Only a file inside the runs folder is accepted, so this never reads or
    deletes any other file, also not through a symbolic link.
    """
    folder = runs_folder().resolve()
    target = path.expanduser().resolve()
    if not target.is_relative_to(folder) or not target.is_file():
        parser.error(f"the input must be a file inside {folder}")
    try:
        return target.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        parser.error("the input file is not UTF-8")
    finally:
        target.unlink(missing_ok=True)


def _print(text: str) -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        # A terminal keeps its own encoding, and a character it cannot show is
        # written as an escape. A pipe or a file gets UTF-8: whoever reads the
        # report there, such as Claude Code, expects that and not the encoding
        # of this computer.
        encoding = None if sys.stdout.isatty() else "utf-8"
        sys.stdout.reconfigure(encoding=encoding, errors="backslashreplace")
    print(text)


def _folder(parser: argparse.ArgumentParser, folder: Path) -> Path:
    if not folder.is_dir():
        parser.error(f"not a folder: {folder}")
    return folder


def validate_command(argv: Sequence[str]) -> int:
    """Tell a checker which of its findings failed, so that it can try once more.

    The accepted findings come back as the verifier should see them: the real
    line, the title of the check and the redacted evidence, without the
    checker's reasoning, so that the verifier judges the claim on its own.
    """
    parser = build_validate_parser()
    args = parser.parse_args(argv)
    folder = _folder(parser, args.folder)
    try:
        checker, findings = parse_validate_input(_take_input(parser, args.input))
    except InputError as error:
        parser.error(str(error))
    project = load_project(folder)
    kinds, _ = detect(project)
    verified, rejected = verify(project, kinds, checker, findings)
    titles = load_texts()["checks"]
    answer = {
        "checker": checker,
        "accepted": [
            {
                "check_id": item.check.check_id,
                "title": titles[item.check.check_id]["title"],
                "file": item.file,
                "line": item.line,
                "evidence": safe_evidence(item.evidence),
                **({"zombies": list(item.zombies)} if item.zombies else {}),
            }
            for item in verified
        ],
        "rejected": [asdict(rejection) for rejection in rejected],
    }
    _print(json.dumps(answer, indent=2, ensure_ascii=False))
    return EXIT_OK


def finalize_command(argv: Sequence[str]) -> int:
    """Write the report of a full audit, with the findings of the checkers."""
    parser = build_finalize_parser()
    args = parser.parse_args(argv)
    folder = _folder(parser, args.folder)
    try:
        runs = parse_finalize_input(_take_input(parser, args.input))
    except InputError as error:
        parser.error(str(error))
    result = finalize_audit(folder, runs)
    _print(RENDERERS[args.format](result))
    return EXIT_OK if args.exit_zero else exit_code(result)


COMMANDS = {"validate": validate_command, "finalize": finalize_command}


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    # A folder named like a command is still reachable as ./validate.
    if arguments and arguments[0] in COMMANDS:
        return COMMANDS[arguments[0]](arguments[1:])

    parser = build_parser()
    args = parser.parse_args(arguments)
    folder = _folder(parser, args.folder)
    result = run_audit(folder, osv_lookup if args.lookup else None)
    _print(RENDERERS[args.format](result))
    return EXIT_OK if args.exit_zero else exit_code(result)
