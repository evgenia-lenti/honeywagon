"""The chain of steps of one audit: read, detect, map, check, classify."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

from honeywagon.capability import Analysis, analyse, capability_map
from honeywagon.checks import Check, Hit, ModelCheck, load_checks
from honeywagon.classify import confidence_of, propose_verdict
from honeywagon.datafiles import load_texts
from honeywagon.deps.manifests import Dependency
from honeywagon.deps.osv import Lookup
from honeywagon.detect import detect
from honeywagon.files import load_project
from honeywagon.guard.redact import safe_evidence
from honeywagon.model_findings import (
    CheckerRun,
    VerifiedFinding,
    built_checkers,
    checks_of,
    verify,
)
from honeywagon.models import (
    CHECKERS,
    SCHEMA_VERSION,
    SEVERITIES,
    CapabilityMap,
    Finding,
    NotChecked,
    Origin,
    RiskMap,
    RunResult,
    Verdict,
    finding_id,
)
from honeywagon.triage import risk_map

LAYER = "deterministic"
# What this layer never covers, or does not cover yet. Always reported.
NOT_COVERED = (
    "dangerous_combination",
    "model_checkers",
    "dynamic_tester",
)
# Reported only when the project has tools written in code.
NOT_COVERED_IN_CODE = ("called_functions",)
# Data scopes that leave SQL of a tool unread.
SQL_NOT_READ = ("partial", "unknown")


def _finding(
    check: Check | ModelCheck,
    hit: Hit,
    seen: Counter[str],
    origin: Origin,
    verification: str | None = None,
) -> Finding:
    """Build a finding the same way for both layers.

    Title, consequence and severity come from the data files, by check id, so
    a finding of a model reads and weighs like one of code.
    """
    text = load_texts()["checks"][check.check_id]
    evidence = safe_evidence(hit.evidence)
    identifier = finding_id(check.check_id, hit.file, evidence)
    seen[identifier] += 1
    if seen[identifier] > 1:
        identifier = f"{identifier}-{seen[identifier]}"
    values = {key: safe_evidence(value) for key, value in (hit.values or {}).items()}
    return Finding(
        id=identifier,
        check_id=check.check_id,
        title=text["title"],
        file=hit.file,
        line=hit.line,
        evidence=evidence,
        consequence=text["consequence"].format(**values),
        severity=hit.severity or check.severity,
        confidence=confidence_of(origin, verification),
        fix_effort=check.fix_effort,
        suggestion=safe_evidence(hit.suggestion) if hit.suggestion else None,
        origin=origin,
        verification=verification,
    )


def _sorted(findings: list[Finding]) -> tuple[Finding, ...]:
    return tuple(
        sorted(
            findings,
            key=lambda f: (SEVERITIES.index(f.severity), f.file, f.line, f.check_id),
        )
    )


def _not_covered(key: str) -> NotChecked:
    return NotChecked(load_texts()["not_checked_items"][key], key)


def _dependencies_not_checked(analysis: Analysis) -> list[NotChecked]:
    """Say which dependencies were not looked up, and why."""
    if not analysis.dependencies:
        return []
    pinned = [d for d in analysis.dependencies if d.version]
    not_checked = []

    def entry(dependencies: list[Dependency], reason: str) -> None:
        labels = dict.fromkeys(safe_evidence(d.label) for d in dependencies)
        if labels:
            not_checked.append(NotChecked(", ".join(labels), reason))

    entry([d for d in analysis.dependencies if not d.version], "dependency_not_pinned")
    if not analysis.looked_up:
        entry(pinned, "dependency_lookup_off")
    else:
        failed = [d for d in pinned if analysis.advisories.get(d.package) is None]
        entry(failed, "dependency_lookup_failed")
    not_checked.append(_not_covered("indirect_dependencies"))
    return not_checked


def run_audit(root: Path, lookup: Lookup | None = None) -> RunResult:
    """Audit one project folder with the deterministic layer.

    The lookup asks a public database about known security problems of the
    dependencies. Without it the audit sends nothing anywhere.
    """
    texts = load_texts()
    project = load_project(root)
    kinds, not_parsed = detect(project)
    not_checked = [*project.not_read, *not_parsed]
    findings: list[Finding] = []
    checks_ran: list[str] = []
    capabilities = CapabilityMap()
    risks = RiskMap()
    looked_up: tuple[str, ...] = ()
    verdict_key = "nothing_to_audit"
    triggered_by: tuple[str, ...] = ()

    if not kinds:
        not_checked.insert(0, _not_covered("no_agentic_artifact"))
    else:
        analysis = analyse(project, lookup)
        looked_up = tuple(
            safe_evidence(" ".join(package)) for package in analysis.advisories
        )
        capabilities = capability_map(analysis)
        not_checked.extend(analysis.not_checked)
        seen: Counter[str] = Counter()
        for check in load_checks():
            if not check.kinds.intersection(kinds):
                continue
            checks_ran.append(check.check_id)
            origin = Origin(layer=LAYER, source=check.source)
            for hit in check.function(analysis, check.options):
                findings.append(_finding(check, hit, seen, origin))
        findings = list(_sorted(findings))
        risks = risk_map(capabilities, findings)
        verdict_key, triggered_by = propose_verdict(findings)
        if analysis.tools:
            not_checked.extend(_not_covered(key) for key in NOT_COVERED_IN_CODE)
        sql_not_read = [
            capability.name
            for capability in capabilities.capabilities
            if capability.kind == "tool"
            and capability.data_scope.status in SQL_NOT_READ
        ]
        if sql_not_read:
            not_checked.append(NotChecked(", ".join(sql_not_read), "sql_not_read"))
        not_checked.extend(_dependencies_not_checked(analysis))
        remote = [server.name for server in capabilities.mcp_servers if server.remote]
        if remote:
            what = safe_evidence(", ".join(remote))
            not_checked.append(NotChecked(what, "remote_server_authentication"))
        not_checked.extend(_not_covered(key) for key in NOT_COVERED)

    return RunResult(
        schema_version=SCHEMA_VERSION,
        tool_version=version("honeywagon"),
        project_kinds=kinds,
        layers_ran=(LAYER,) if kinds else (),
        checks_ran=tuple(checks_ran),
        looked_up=looked_up,
        capability_map=capabilities,
        risk_map=risks,
        findings=tuple(findings),
        verdict=Verdict(
            key=verdict_key,
            text=texts["verdict"][verdict_key],
            partial=bool(kinds),
            triggered_by=triggered_by,
        ),
        not_checked=tuple(not_checked),
    )


def finalize_audit(root: Path, runs: Mapping[str, CheckerRun]) -> RunResult:
    """Join what the checkers with a model found to the deterministic audit.

    Everything a checker sent is verified again here, whether or not it went
    through `audit validate` before: the report must not depend on the session
    that ran the checkers having done each step. A finding the verifier
    rejected is dropped. One it did not confirm stays, with low confidence.
    The risk map is built again, so that a confirmed finding moves its part.
    Dependencies are never looked up here; that needs its own request.
    """
    result = run_audit(root)
    if not result.project_kinds:
        return result
    texts = load_texts()
    project = load_project(root)
    kinds = result.project_kinds
    findings = list(result.findings)
    checks_ran = list(result.checks_ran)
    gained: list[NotChecked] = []
    seen: Counter[str] = Counter()
    completed = set()

    for checker in built_checkers():
        label = texts["checkers"][checker]
        run = runs.get(checker)
        if run is None or run.status != "completed":
            gained.append(NotChecked(label, "checker_did_not_complete"))
            continue
        completed.add(checker)
        checks_ran.extend(checks_of(checker, kinds))
        verified, rejected = verify(project, kinds, checker, run.findings)
        for item in _unique(verified):
            if item.verification == "rejected":
                continue
            hit = Hit(item.file, item.line, item.evidence)
            origin = Origin(layer="model", source=item.check.source)
            finding = _finding(item.check, hit, seen, origin, item.verification)
            findings.append(replace(finding, zombies=item.zombies))
        if rejected:
            gained.append(
                NotChecked(f"{label}: {len(rejected)}", "model_findings_unverified")
            )
    gained.extend(
        NotChecked(texts["checkers"][checker], "checker_not_built")
        for checker in CHECKERS
        if checker not in built_checkers()
    )

    replaced = {"model_checkers"}
    if "access" in completed:
        replaced.add("dangerous_combination")
    not_checked = [item for item in result.not_checked if item.reason not in replaced]
    ordered = _sorted(findings)
    verdict_key, triggered_by = propose_verdict(ordered)
    return replace(
        result,
        layers_ran=(LAYER, "model") if completed else result.layers_ran,
        checks_ran=tuple(checks_ran),
        risk_map=risk_map(result.capability_map, ordered),
        findings=ordered,
        verdict=replace(
            result.verdict,
            key=verdict_key,
            text=texts["verdict"][verdict_key],
            triggered_by=triggered_by,
        ),
        not_checked=(*not_checked, *gained),
    )


def _unique(findings: list[VerifiedFinding]) -> list[VerifiedFinding]:
    """Drop a finding that a checker reported twice for the same check and line.

    Of the copies, the one the verifier judged most favourably is kept, so a
    confirmed copy is not lost to an uncertain one.
    """
    rank = {"confirmed": 0, "uncertain": 1, None: 2, "rejected": 3}
    kept: dict[tuple[str, str, int], VerifiedFinding] = {}
    for finding in sorted(findings, key=lambda f: rank[f.verification]):
        kept.setdefault((finding.check.check_id, finding.file, finding.line), finding)
    return list(kept.values())
