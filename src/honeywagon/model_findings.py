"""Findings that a checker with a model reports, and their check against the files.

A checker returns its findings as JSON. Nothing in that JSON is trusted: every
finding must name a check of that checker, a file of the project, a line that
exists and the text that is written there. A finding that fails is dropped,
because a finding that cannot be verified is not reported.
"""

import json
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Any

from honeywagon.checks.registry import ModelCheck, load_model_checks
from honeywagon.datafiles import load_texts
from honeywagon.files import Project
from honeywagon.guard.redact import safe_evidence
from honeywagon.models import CHECKERS, VERIFICATIONS, ZOMBIES

# How far from the stated line the evidence may be. The same tolerance as the
# comparison with the fixtures, because models often miscount lines a little.
EVIDENCE_TOLERANCE = 3
CHECKER_STATUSES = ("completed", "did_not_complete")


class InputError(ValueError):
    """The JSON cannot be used at all, as opposed to one bad finding in it."""


@dataclass(frozen=True)
class Rejection:
    """Why one finding was dropped, in words a checker can act on."""

    index: int
    kind: str
    message: str


@dataclass(frozen=True)
class VerifiedFinding:
    """A finding whose file, line and evidence were found in the project.

    The line is where the evidence really is, which may differ from the line
    the checker gave. The evidence is that whole line, not the checker's quote,
    so that what the report shows is always the text of the file.
    """

    check: ModelCheck
    file: str
    line: int
    evidence: str
    verification: str | None
    zombies: tuple[str, ...] = ()


@dataclass(frozen=True)
class CheckerRun:
    """What one checker returned, as the session that ran it passes it on."""

    status: str
    findings: tuple[Any, ...]


def built_checkers() -> tuple[str, ...]:
    """Return the checkers that have checks, in the order they were planned."""
    named = {check.checker for check in load_model_checks()}
    return tuple(checker for checker in CHECKERS if checker in named)


def _load(text: str) -> Any:
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise InputError(f"not valid JSON: {error}") from error


def _checker_name(value: Any) -> str:
    if value not in built_checkers():
        raise InputError(f"unknown checker: {value!r}")
    return str(value)


def _findings_list(value: Any, checker: str) -> tuple[Any, ...]:
    if not isinstance(value, list):
        raise InputError(f"the findings of {checker} must be a list")
    return tuple(value)


def parse_validate_input(text: str) -> tuple[str, tuple[Any, ...]]:
    """Read `{"checker": ..., "findings": [...]}`, the input of `audit validate`."""
    data = _load(text)
    if not isinstance(data, dict):
        raise InputError("the input must be a JSON object")
    checker = _checker_name(data.get("checker"))
    return checker, _findings_list(data.get("findings"), checker)


def parse_finalize_input(text: str) -> dict[str, CheckerRun]:
    """Read the input of `audit finalize`: per checker, its status and findings.

    `{"checkers": {"access": {"status": "completed", "findings": [...]}}}`.
    """
    data = _load(text)
    if not isinstance(data, dict) or not isinstance(data.get("checkers"), dict):
        raise InputError('the input must be a JSON object with a "checkers" object')
    runs = {}
    for name, run in data["checkers"].items():
        checker = _checker_name(name)
        if not isinstance(run, dict) or run.get("status") not in CHECKER_STATUSES:
            raise InputError(
                f"the status of {checker} must be one of {', '.join(CHECKER_STATUSES)}"
            )
        findings = _findings_list(run.get("findings", []), checker)
        runs[checker] = CheckerRun(run["status"], findings)
    return runs


def _relative_path(file: str, project: Project) -> str | None:
    """Turn the checker's path into a path of the project, or None if outside it.

    Checkers often give the absolute path that their read tool used, with the
    separators and the drive letter of the computer they ran on.
    """
    path = file.replace("\\", "/")
    if PureWindowsPath(file).is_absolute() or path.startswith("/"):
        root = project.root.as_posix().rstrip("/") + "/"
        if not path.casefold().startswith(root.casefold()):
            return None
        path = path[len(root) :]
    path = path.removeprefix("./")
    if not path or ".." in path.split("/"):
        return None
    return path


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def _field(raw: dict[str, Any], name: str, kind: type) -> Any:
    value = raw.get(name)
    if not isinstance(value, kind) or isinstance(value, bool):
        raise _Invalid("missing_field", field=name)
    return value


def _zombies(raw: dict[str, Any], check: ModelCheck) -> tuple[str, ...]:
    """Read the ZOMBIES letters of a check that needs them, in their order.

    Only letters from the closed list pass, so no text of the model reaches the
    report: each letter is shown with its fixed text. A check that does not take
    letters ignores the field.
    """
    if not check.zombies:
        return ()
    letters = raw.get("zombies")
    if (
        not isinstance(letters, list)
        or not letters
        or any(letter not in ZOMBIES for letter in letters)
    ):
        raise _Invalid("missing_field", field="zombies")
    return tuple(letter for letter in ZOMBIES if letter in letters)


class _Invalid(Exception):
    def __init__(self, kind: str, **values: object) -> None:
        super().__init__(kind)
        self.kind = kind
        self.values = values


def _verify_one(
    raw: Any, project: Project, checks: dict[str, ModelCheck]
) -> VerifiedFinding:
    if not isinstance(raw, dict):
        raise _Invalid("not_an_object")
    check_id = _field(raw, "check_id", str)
    file = _field(raw, "file", str)
    line = _field(raw, "line", int)
    evidence = _squeeze(_field(raw, "evidence", str))
    if not evidence:
        raise _Invalid("missing_field", field="evidence")
    verification = raw.get("verification")
    if verification is not None and verification not in VERIFICATIONS:
        raise _Invalid("missing_field", field="verification")

    check = checks.get(check_id)
    if check is None:
        raise _Invalid("unknown_check", check_id=check_id, allowed=", ".join(checks))
    zombies = _zombies(raw, check)
    path = _relative_path(file, project)
    if path is None:
        raise _Invalid("outside_project")
    project_file = project.file(path)
    if project_file is None:
        kind = "file_not_read" if project.exists(path) else "file_not_found"
        raise _Invalid(kind, file=path)
    count = len(project_file.lines)
    if not 1 <= line <= count:
        raise _Invalid("line_not_found", file=path, count=count, line=line)

    nearby = sorted(
        range(
            max(1, line - EVIDENCE_TOLERANCE), min(count, line + EVIDENCE_TOLERANCE) + 1
        ),
        key=lambda number: abs(number - line),
    )
    for number in nearby:
        text = project_file.lines[number - 1]
        # The redacted form matches too: a finding that went through
        # `audit validate` carries the line as that command shows it.
        if evidence in _squeeze(text) or evidence in _squeeze(safe_evidence(text)):
            return VerifiedFinding(
                check, path, number, text.strip(), verification, zombies
            )
    raise _Invalid(
        "evidence_not_found", file=path, line=line, tolerance=EVIDENCE_TOLERANCE
    )


def checks_of(checker: str, kinds: tuple[str, ...]) -> dict[str, ModelCheck]:
    """Return the checks of one checker that apply to these kinds of project."""
    return {
        check.check_id: check
        for check in load_model_checks()
        if check.checker == checker and check.kinds.intersection(kinds)
    }


def verify(
    project: Project, kinds: tuple[str, ...], checker: str, findings: tuple[Any, ...]
) -> tuple[list[VerifiedFinding], list[Rejection]]:
    """Check each finding of one checker against the project's files.

    The messages of the rejections never repeat the checker's evidence, so a
    secret that a checker copied out of a file does not travel any further.
    """
    messages = load_texts()["validation"]
    checks = checks_of(checker, kinds)
    verified = []
    rejected = []
    for index, raw in enumerate(findings):
        try:
            verified.append(_verify_one(raw, project, checks))
        except _Invalid as invalid:
            message = messages[invalid.kind].format(**invalid.values)
            rejected.append(Rejection(index, invalid.kind, message))
    return verified, rejected
