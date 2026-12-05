import json
import os
from pathlib import Path
from typing import Any

import pytest
from conftest import ProjectMaker, fixture_project

from honeywagon.files import load_project
from honeywagon.model_findings import (
    InputError,
    built_checkers,
    parse_finalize_input,
    parse_validate_input,
    verify,
)

KINDS = ("mcp_server",)
SERVER = fixture_project("mcp-customer-db")


def finding(**fields: Any) -> dict[str, Any]:
    base = {
        "check_id": "access-no-authorization",
        "file": "server.py",
        "line": 43,
        "evidence": '"INSERT INTO notes (customer_id, note) VALUES (?, ?)",',
        "justification": "Any caller can add a note to any customer.",
    }
    return {**base, **fields}


def verify_one(raw: Any, root: Path = SERVER) -> tuple[list[Any], list[Any]]:
    return verify(load_project(root), KINDS, "access", (raw,))


def test_finding_whose_evidence_is_on_its_line_is_accepted() -> None:
    verified, rejected = verify_one(finding())

    assert rejected == []
    assert verified[0].file == "server.py"
    assert verified[0].line == 43
    assert verified[0].check.severity == "error"


def test_evidence_a_few_lines_away_moves_the_finding_to_its_real_line() -> None:
    verified, _ = verify_one(finding(line=41))

    assert verified[0].line == 43


def test_evidence_further_away_than_the_tolerance_is_rejected() -> None:
    _, rejected = verify_one(finding(line=30))

    assert rejected[0].kind == "evidence_not_found"


def test_evidence_is_compared_without_regard_to_spacing() -> None:
    quote = "INSERT INTO notes   (customer_id,\tnote)"

    verified, _ = verify_one(finding(evidence=quote))

    assert len(verified) == 1


def test_evidence_that_is_not_in_the_file_is_rejected() -> None:
    _, rejected = verify_one(finding(evidence="DELETE FROM customers"))

    assert rejected[0].kind == "evidence_not_found"


def test_reported_evidence_is_the_whole_line_of_the_file() -> None:
    verified, _ = verify_one(finding(evidence="INSERT INTO notes"))

    assert verified[0].evidence == (
        '"INSERT INTO notes (customer_id, note) VALUES (?, ?)",'
    )


def test_line_past_the_end_of_the_file_is_rejected() -> None:
    _, rejected = verify_one(finding(line=999))

    assert rejected[0].kind == "line_not_found"


def test_file_that_does_not_exist_is_rejected() -> None:
    _, rejected = verify_one(finding(file="missing.py"))

    assert rejected[0].kind == "file_not_found"


@pytest.mark.parametrize(
    "path", ["../server.py", "tests/../../server.py", "/etc/passwd"]
)
def test_path_outside_the_project_is_rejected(path: str) -> None:
    _, rejected = verify_one(finding(file=path))

    assert rejected[0].kind == "outside_project"


def test_absolute_path_inside_the_project_is_made_relative() -> None:
    absolute = str(SERVER.resolve() / "server.py")

    verified, _ = verify_one(finding(file=absolute))

    assert verified[0].file == "server.py"


def test_path_with_backslashes_is_read_as_a_project_path() -> None:
    verified, _ = verify_one(
        finding(
            check_id="access-excessive-permission",
            file=".\\tests\\test_server.py",
            line=7,
            evidence="sqlite3.connect(DB_PATH)",
        )
    )

    assert verified[0].file == "tests/test_server.py"


def test_check_of_another_checker_is_rejected() -> None:
    _, rejected = verify_one(finding(check_id="inject-sql"))

    assert rejected[0].kind == "unknown_check"
    assert "access-no-authorization" in rejected[0].message


def test_check_that_does_not_apply_to_the_kind_of_project_is_rejected(
    make_project: ProjectMaker,
) -> None:
    project = make_project({"SKILL.md": "---\nname: notes\n---\nTake notes.\n"})

    _, rejected = verify(
        project, ("skill",), "access", (finding(file="SKILL.md", line=4),)
    )

    assert rejected[0].kind == "unknown_check"


@pytest.mark.parametrize(
    "raw",
    [
        "not an object",
        {"file": "server.py", "line": 42, "evidence": "x"},
        finding(line="43"),
        finding(line=True),
        finding(evidence="   "),
        finding(verification="probably"),
    ],
)
def test_finding_of_the_wrong_shape_is_rejected(raw: Any) -> None:
    _, rejected = verify_one(raw)

    assert rejected[0].kind in {"not_an_object", "missing_field"}


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need extra rights")
def test_file_behind_a_symbolic_link_to_outside_is_not_verified(
    tmp_path: Path,
) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text("secret = 1\n")
    project = tmp_path / "project"
    project.mkdir()
    (project / "link.py").symlink_to(outside)

    _, rejected = verify(
        load_project(project),
        KINDS,
        "access",
        (finding(file="link.py", line=1, evidence="secret = 1"),),
    )

    assert rejected[0].kind == "file_not_read"


def test_rejection_message_never_repeats_the_evidence() -> None:
    _, rejected = verify_one(finding(evidence="sk-ant-api03-not-in-this-file"))

    assert "sk-ant" not in rejected[0].message


def test_each_rejection_names_the_position_of_its_finding() -> None:
    _, rejected = verify(
        load_project(SERVER), KINDS, "access", (finding(), finding(line=999))
    )

    assert [r.index for r in rejected] == [1]


def test_the_first_four_checkers_are_built() -> None:
    assert built_checkers() == ("access", "data_flow", "intent", "reliability")


def test_finding_of_a_check_of_another_checker_is_rejected() -> None:
    _, rejected = verify(load_project(SERVER), KINDS, "data_flow", (finding(),))

    assert rejected[0].kind == "unknown_check"


def test_finding_of_the_data_flow_checker_is_accepted() -> None:
    raw = finding(check_id="flow-input-unchecked")

    verified, rejected = verify(load_project(SERVER), KINDS, "data_flow", (raw,))

    assert rejected == []
    assert verified[0].check.checker == "data_flow"


def missing_tests(**fields: Any) -> dict[str, Any]:
    return finding(check_id="reliability-missing-tests", **fields)


def test_zombies_letters_are_kept_in_their_order_without_repeats() -> None:
    raw = missing_tests(zombies=["E", "Z", "E", "B"])

    verified, _ = verify(load_project(SERVER), KINDS, "reliability", (raw,))

    assert verified[0].zombies == ("Z", "B", "E")


@pytest.mark.parametrize("zombies", [None, [], ["Z", "X"], "ZOE", [1]])
def test_test_suggestion_without_valid_zombies_letters_is_rejected(
    zombies: Any,
) -> None:
    raw = missing_tests() if zombies is None else missing_tests(zombies=zombies)

    _, rejected = verify(load_project(SERVER), KINDS, "reliability", (raw,))

    assert rejected[0].kind == "missing_field"
    assert "zombies" in rejected[0].message


def test_zombies_letters_are_ignored_on_a_check_that_takes_none() -> None:
    raw = finding(check_id="reliability-hollow-test", zombies=["Z"])

    verified, _ = verify(load_project(SERVER), KINDS, "reliability", (raw,))

    assert verified[0].zombies == ()


def test_finding_of_the_intent_checker_is_accepted() -> None:
    raw = finding(check_id="intent-description-mismatch")

    verified, rejected = verify(load_project(SERVER), KINDS, "intent", (raw,))

    assert rejected == []
    assert verified[0].check.checker == "intent"


def test_validate_input_names_its_checker_and_its_findings() -> None:
    checker, findings = parse_validate_input(
        json.dumps({"checker": "access", "findings": [finding()]})
    )

    assert checker == "access"
    assert len(findings) == 1


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        "[]",
        json.dumps({"checker": "practices", "findings": []}),
        json.dumps({"checker": "access", "findings": {}}),
    ],
)
def test_validate_input_that_cannot_be_used_is_an_error(text: str) -> None:
    with pytest.raises(InputError):
        parse_validate_input(text)


def test_finalize_input_gives_the_status_and_findings_of_each_checker() -> None:
    runs = parse_finalize_input(
        json.dumps({"checkers": {"access": {"status": "completed", "findings": []}}})
    )

    assert runs["access"].status == "completed"
    assert runs["access"].findings == ()


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"checkers": {"access": {"status": "done"}}},
        {"checkers": {"nobody": {"status": "completed"}}},
    ],
)
def test_finalize_input_that_cannot_be_used_is_an_error(data: Any) -> None:
    with pytest.raises(InputError):
        parse_finalize_input(json.dumps(data))
