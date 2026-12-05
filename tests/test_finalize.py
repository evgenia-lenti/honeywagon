from typing import Any

from conftest import fixture_project

from honeywagon.model_findings import CheckerRun
from honeywagon.models import Finding, RunResult
from honeywagon.pipeline import finalize_audit, run_audit

SERVER = fixture_project("mcp-customer-db")
CLEAN = fixture_project("clean-plugin")


def no_auth(**fields: Any) -> dict[str, Any]:
    base = {
        "check_id": "access-no-authentication",
        "file": "server.py",
        "line": 9,
        "evidence": 'mcp = MCPServer("customer-db")',
        "justification": "Nothing asks who is calling.",
        "verification": "confirmed",
    }
    return {**base, **fields}


def finalize(*findings: Any, status: str = "completed") -> RunResult:
    return finalize_audit(SERVER, {"access": CheckerRun(status, tuple(findings))})


def model_findings(result: RunResult) -> list[Finding]:
    return [f for f in result.findings if f.origin.layer == "model"]


def reasons(result: RunResult) -> set[str]:
    return {item.reason for item in result.not_checked}


def test_confirmed_finding_has_medium_confidence_and_severity_from_its_check() -> None:
    [finding] = model_findings(finalize(no_auth()))

    assert finding.confidence == "medium"
    assert finding.severity == "critical"
    assert finding.origin.source == "checker.access"
    assert finding.verification == "confirmed"
    assert finding.title.startswith("Anyone who can reach it")


def test_confirmed_finding_counts_towards_the_verdict() -> None:
    result = finalize(no_auth())

    [finding] = model_findings(result)
    assert finding.id in result.verdict.triggered_by


def test_uncertain_finding_has_low_confidence_and_does_not_count() -> None:
    result = finalize(no_auth(verification="uncertain"))

    [finding] = model_findings(result)
    assert finding.confidence == "low"
    assert finding.id not in result.verdict.triggered_by


def test_finding_the_verifier_never_judged_has_low_confidence() -> None:
    raw = no_auth()
    del raw["verification"]

    [finding] = model_findings(finalize(raw))

    assert finding.confidence == "low"


def risk_reasons(result: RunResult, part: str) -> set[str]:
    (group,) = [g for g in result.risk_map.groups if g.name == part]
    return {reason.key for reason in group.reasons}


def test_confirmed_finding_adds_its_reason_to_the_risk_map() -> None:
    assert "no_authentication" in risk_reasons(finalize(no_auth()), "server.py")


def test_uncertain_finding_leaves_the_risk_map_as_it_was() -> None:
    result = finalize(no_auth(verification="uncertain"))

    assert result.risk_map == run_audit(SERVER).risk_map


def test_rejected_finding_is_dropped() -> None:
    assert model_findings(finalize(no_auth(verification="rejected"))) == []


def test_finding_without_evidence_in_the_file_is_dropped_and_counted() -> None:
    result = finalize(no_auth(evidence="def login(user, password):"))

    assert model_findings(result) == []
    assert "model_findings_unverified" in reasons(result)


def test_same_finding_reported_twice_appears_once_with_the_better_judgment() -> None:
    result = finalize(no_auth(verification="uncertain"), no_auth())

    [finding] = model_findings(result)
    assert finding.confidence == "medium"


def test_both_layers_ran_when_the_checker_completed() -> None:
    result = finalize(no_auth())

    assert result.layers_ran == ("deterministic", "model")
    assert "access-no-authentication" in result.checks_ran


def test_checker_that_did_not_complete_is_reported_and_its_layer_did_not_run() -> None:
    result = finalize(no_auth(), status="did_not_complete")

    assert model_findings(result) == []
    assert result.layers_ran == ("deterministic",)
    assert "checker_did_not_complete" in reasons(result)


def test_missing_checker_counts_as_not_completed() -> None:
    result = finalize_audit(SERVER, {})

    assert "checker_did_not_complete" in reasons(result)


def test_checkers_not_built_are_named_instead_of_the_whole_model_layer() -> None:
    result = finalize(no_auth())

    not_built = [i.what for i in result.not_checked if i.reason == "checker_not_built"]
    assert "Practices" in not_built
    assert "Access" not in not_built
    assert "Data flow" not in not_built
    assert "Intent versus implementation" not in not_built
    assert "Reliability" not in not_built
    assert "model_checkers" not in reasons(result)


def test_checker_that_did_not_complete_leaves_the_other_one_counting() -> None:
    result = finalize_audit(
        SERVER,
        {
            "access": CheckerRun("completed", (no_auth(),)),
            "data_flow": CheckerRun("did_not_complete", ()),
            "intent": CheckerRun("completed", ()),
            "reliability": CheckerRun("completed", ()),
        },
    )

    [finding] = model_findings(result)
    assert finding.id in result.verdict.triggered_by
    assert result.layers_ran == ("deterministic", "model")
    assert [
        i.what for i in result.not_checked if i.reason == "checker_did_not_complete"
    ] == ["Data flow"]


def test_findings_of_every_checker_are_reported_with_their_source() -> None:
    insert = {
        "line": 43,
        "evidence": '"INSERT INTO notes (customer_id, note) VALUES (?, ?)",',
    }

    result = finalize_audit(
        SERVER,
        {
            "access": CheckerRun("completed", (no_auth(),)),
            "data_flow": CheckerRun(
                "completed", (no_auth(check_id="flow-input-unchecked", **insert),)
            ),
            "intent": CheckerRun(
                "completed",
                (no_auth(check_id="intent-description-mismatch", **insert),),
            ),
            "reliability": CheckerRun(
                "completed",
                (no_auth(check_id="reliability-swallowed-error", **insert),),
            ),
        },
    )

    assert sorted(f.origin.source for f in model_findings(result)) == [
        "checker.access",
        "checker.data_flow",
        "checker.intent",
        "checker.reliability",
    ]
    assert "checker_did_not_complete" not in reasons(result)


def test_test_suggestion_keeps_its_zombies_letters() -> None:
    suggestion = no_auth(
        check_id="reliability-missing-tests",
        line=43,
        evidence='"INSERT INTO notes (customer_id, note) VALUES (?, ?)",',
        zombies=["E", "O"],
    )

    result = finalize_audit(
        SERVER, {"reliability": CheckerRun("completed", (suggestion,))}
    )

    [finding] = model_findings(result)
    assert finding.zombies == ("O", "E")
    assert finding.severity == "suggestion"


def test_completed_access_checker_covers_the_dangerous_combination() -> None:
    assert "dangerous_combination" not in reasons(finalize())
    assert "dangerous_combination" in reasons(run_audit(SERVER))


def test_deterministic_findings_are_kept_unchanged() -> None:
    quick = run_audit(SERVER)

    full = finalize(no_auth())

    assert [f for f in full.findings if f.origin.layer == "deterministic"] == list(
        quick.findings
    )


def test_findings_stay_ordered_by_severity() -> None:
    result = finalize(
        no_auth(),
        no_auth(
            check_id="access-excessive-permission",
            line=16,
            evidence="with sqlite3.connect(DB_PATH) as conn:",
        ),
    )

    order = ["critical", "error", "warning", "suggestion", "nitpick"]
    severities = [order.index(f.severity) for f in result.findings]
    assert severities == sorted(severities)


def test_same_input_gives_the_same_result() -> None:
    assert finalize(no_auth()) == finalize(no_auth())


def test_folder_with_nothing_to_audit_ignores_the_checkers(tmp_path: Any) -> None:
    (tmp_path / "README.md").write_text("# A website")

    result = finalize_audit(tmp_path, {"access": CheckerRun("completed", (no_auth(),))})

    assert result.verdict.key == "nothing_to_audit"
    assert result.findings == ()


def test_clean_fixture_stays_clean_when_the_checker_found_nothing() -> None:
    result = finalize_audit(CLEAN, {"access": CheckerRun("completed", ())})

    assert result.findings == ()
    assert result.verdict.key == "no_reason_found"
