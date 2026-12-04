"""Deterministic checks. Importing this package registers every check."""

from honeywagon.checks import (
    agents,
    dependencies,
    hooks,
    instructions,
    mcp_servers,
    network,
    permissions,
    portability,
    project_tests,
    references,
    secrets,
    tools,
)
from honeywagon.checks.registry import (
    Check,
    Hit,
    ModelCheck,
    load_checks,
    load_model_checks,
)

__all__ = [
    "Check",
    "Hit",
    "ModelCheck",
    "agents",
    "dependencies",
    "hooks",
    "instructions",
    "load_checks",
    "load_model_checks",
    "mcp_servers",
    "network",
    "permissions",
    "portability",
    "project_tests",
    "references",
    "secrets",
    "tools",
]
