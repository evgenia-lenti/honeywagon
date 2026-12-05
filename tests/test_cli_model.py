import json
from pathlib import Path
from typing import Any

import pytest
from conftest import fixture_project

from honeywagon.cli import main

SERVER = str(fixture_project("mcp-customer-db"))


def no_auth(**fields: Any) -> dict[str, Any]:
    base = {
        "check_id": "access-no-authentication",
        "file": "server.py",
        "line": 9,
        "evidence": 'mcp = MCPServer("customer-db")',
        "verification": "confirmed",
    }
    return {**base, **fields}


def checkers(*findings: Any) -> dict[str, Any]:
    return {"checkers": {"access": {"status": "completed", "findings": list(findings)}}}


@pytest.fixture
def runs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Give the core a home folder of its own, with an empty runs folder."""
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    folder = tmp_path / ".honeywagon" / "runs"
    folder.mkdir(parents=True)
    return folder


def write_input(folder: Path, data: Any) -> str:
    path = folder / "input.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_validate_lists_the_findings_that_failed_and_why(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = {"checker": "access", "findings": [no_auth(), no_auth(line=900)]}

    exit_code = main(["validate", SERVER, "--input", write_input(runs, data)])

    answer = json.loads(capsys.readouterr().out)
    assert exit_code == 0
    assert [r["index"] for r in answer["rejected"]] == [1]
    assert answer["rejected"][0]["kind"] == "line_not_found"
    [accepted] = answer["accepted"]
    assert accepted["line"] == 9
    assert accepted["title"].startswith("Anyone who can reach it")
    assert "justification" not in accepted


def test_input_file_is_deleted_once_read(runs: Path) -> None:
    path = write_input(runs, {"checker": "access", "findings": [no_auth()]})

    main(["validate", SERVER, "--input", path])

    assert not Path(path).exists()


def test_input_file_that_cannot_be_used_is_deleted_too(runs: Path) -> None:
    path = runs / "input.json"
    path.write_text("not json", encoding="utf-8")

    with pytest.raises(SystemExit) as error:
        main(["validate", SERVER, "--input", str(path)])

    assert error.value.code == 2
    assert not path.exists()


def test_input_outside_the_runs_folder_is_refused_and_left_alone(
    runs: Path, tmp_path: Path
) -> None:
    other = tmp_path / "notes.json"
    other.write_text(json.dumps({"checker": "access", "findings": []}))

    with pytest.raises(SystemExit) as error:
        main(["validate", SERVER, "--input", str(other)])

    assert error.value.code == 2
    assert other.exists()


def test_input_that_climbs_out_of_the_runs_folder_is_refused(
    runs: Path, tmp_path: Path
) -> None:
    other = tmp_path / "notes.json"
    other.write_text("{}")

    with pytest.raises(SystemExit):
        main(["validate", SERVER, "--input", str(runs / ".." / ".." / "notes.json")])

    assert other.exists()


def test_validate_hides_a_secret_and_finalize_still_accepts_the_finding(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    triage = str(fixture_project("agent-support-triage"))
    raw = {
        "check_id": "access-excessive-permission",
        "file": "agent.py",
        "line": 13,
        "evidence": "SLACK_BOT_TOKEN = ",
    }
    data = {"checker": "access", "findings": [raw]}
    main(["validate", triage, "--input", write_input(runs, data)])
    [accepted] = json.loads(capsys.readouterr().out)["accepted"]

    path = write_input(runs, checkers({**accepted, "verification": "confirmed"}))
    main(["finalize", triage, "--input", path, "--format", "json"])
    result = json.loads(capsys.readouterr().out)

    assert "REDACTED" in accepted["evidence"]
    assert "access-excessive-permission" in {f["check_id"] for f in result["findings"]}


def test_zombies_letters_pass_from_validate_to_the_report(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    raw = {
        "check_id": "reliability-missing-tests",
        "file": "server.py",
        "line": 43,
        "evidence": "INSERT INTO notes",
        "zombies": ["E", "Z"],
    }
    data = {"checker": "reliability", "findings": [raw]}
    main(["validate", SERVER, "--input", write_input(runs, data)])
    [accepted] = json.loads(capsys.readouterr().out)["accepted"]

    finding = {**accepted, "verification": "confirmed"}
    run = {"reliability": {"status": "completed", "findings": [finding]}}
    path = write_input(runs, {"checkers": run})
    main(["finalize", SERVER, "--input", path, "--format", "markdown"])
    output = capsys.readouterr().out

    assert accepted["zombies"] == ["Z", "E"]
    tests = output.index("Tests to add:")
    assert tests < output.index("- Zero: ") < output.index("- Exceptions: ")


def test_finalize_writes_the_report_with_the_checker_findings(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_input(runs, checkers(no_auth()))

    exit_code = main(
        ["finalize", SERVER, "--input", path, "--format", "markdown", "--exit-zero"]
    )

    output = capsys.readouterr().out
    assert exit_code == 0
    assert "Anyone who can reach it can use it" in output
    assert "confidence: medium" in output
    assert "deterministic, model" in output
    assert "Partial: not every check could run." in output


def test_finalize_shows_uncertain_findings_apart(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_input(runs, checkers(no_auth(verification="uncertain")))

    main(["finalize", SERVER, "--input", path, "--format", "markdown"])

    output = capsys.readouterr().out
    uncertain = output.index("## Uncertain")
    assert output.index("Anyone who can reach it") > uncertain
    assert uncertain < output.index("## Not checked")


def test_finalize_text_report_shows_uncertain_findings_apart(
    runs: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = write_input(runs, checkers(no_auth(verification="uncertain")))

    main(["finalize", SERVER, "--input", path])

    output = capsys.readouterr().out
    assert output.index("Uncertain") < output.index("Anyone who can reach it")


def test_finalize_exits_with_one_for_a_confirmed_critical_finding(
    runs: Path,
) -> None:
    path = write_input(runs, checkers(no_auth()))

    assert main(["finalize", SERVER, "--input", path, "--format", "json"]) == 1


def test_finalize_has_no_lookup(runs: Path) -> None:
    path = write_input(runs, checkers())

    with pytest.raises(SystemExit) as error:
        main(["finalize", SERVER, "--input", path, "--lookup"])

    assert error.value.code == 2


def test_quick_audit_still_says_only_code_ran(
    capsys: pytest.CaptureFixture[str],
) -> None:
    main([SERVER, "--format", "markdown"])

    output = capsys.readouterr().out
    assert "Partial: only the deterministic layer ran" in output
    assert "## Uncertain" not in output
