"""The registry that joins each check's definition (data) with its function."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from honeywagon.capability import Analysis
from honeywagon.datafiles import load_data


@dataclass(frozen=True)
class Hit:
    """One place where a check found its mistake.

    The suggestion is the line as it should become. A check sets it only when
    it knows the exact text. A severity replaces the one of the check's
    definition, for a check whose severity depends on what it found. The
    values fill the places marked {name} in the check's consequence text.
    """

    file: str
    line: int
    evidence: str
    suggestion: str | None = None
    severity: str | None = None
    values: Mapping[str, str] | None = None


CheckFunction = Callable[[Analysis, Mapping[str, Any]], Iterable[Hit]]
DEFINITION_KEYS = frozenset({"severity", "fix_effort", "kinds"})
MODEL_LAYER = "model"


@dataclass(frozen=True)
class Check:
    check_id: str
    severity: str
    fix_effort: str
    kinds: frozenset[str]
    options: Mapping[str, Any]
    function: CheckFunction

    @property
    def source(self) -> str:
        return self.function.__module__.removeprefix("honeywagon.")


_functions: dict[str, CheckFunction] = {}


def register(check_id: str) -> Callable[[CheckFunction], CheckFunction]:
    """Mark a function as the code of the check with this id."""

    def decorator(function: CheckFunction) -> CheckFunction:
        _functions[check_id] = function
        return function

    return decorator


@dataclass(frozen=True)
class ModelCheck:
    """A check that a checker with a model makes. The core has no code for it:
    it verifies what the checker reports and gives it the severity defined here,
    so that the model never decides how serious a finding is."""

    check_id: str
    checker: str
    severity: str
    fix_effort: str
    kinds: frozenset[str]
    # The finding must name the ZOMBIES cases worth testing, as letters.
    zombies: bool = False

    @property
    def source(self) -> str:
        return f"checker.{self.checker}"


def load_checks() -> tuple[Check, ...]:
    """Return every deterministic check, each with its definition and function."""
    definitions = load_data("checks.toml")
    return tuple(
        Check(
            check_id=check_id,
            severity=definition["severity"],
            fix_effort=definition["fix_effort"],
            kinds=frozenset(definition["kinds"]),
            options={k: v for k, v in definition.items() if k not in DEFINITION_KEYS},
            function=_functions[check_id],
        )
        for check_id, definition in definitions.items()
        if definition.get("layer") != MODEL_LAYER
    )


def load_model_checks() -> tuple[ModelCheck, ...]:
    """Return the checks that the checkers with a model report.

    They live in the same data file as the deterministic checks, so that
    severity is set in one place for both layers.
    """
    definitions = load_data("checks.toml")
    return tuple(
        ModelCheck(
            check_id=check_id,
            checker=definition["checker"],
            severity=definition["severity"],
            fix_effort=definition["fix_effort"],
            kinds=frozenset(definition["kinds"]),
            zombies=definition.get("zombies", False),
        )
        for check_id, definition in definitions.items()
        if definition.get("layer") == MODEL_LAYER
    )
