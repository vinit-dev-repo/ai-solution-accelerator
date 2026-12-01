"""Permission matrix (C04-01): the scope each action needs on each resource type.

The matrix is data. It is validated when the policy starts; an invalid matrix stops the module.
Anything not in the matrix is denied (default deny).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from accel_contracts import ContractError, validate


@dataclass(frozen=True)
class Rule:
    """One row of the matrix: the action, the resource type it applies to, and the scope it needs."""

    action: str
    resource_type: str
    scope: str


MATRIX: tuple[Rule, ...] = (
    Rule("document.ingest", "document", "knowledge:write"),
    Rule("document.delete", "document", "knowledge:write"),
    Rule("document.read", "document", "knowledge:read"),
    Rule("conversation.send", "conversation", "knowledge:read"),
    Rule("conversation.read", "conversation", "knowledge:read"),
)

ACTION_PATTERN = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
RESOURCE_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,62}$")


def validate_matrix(rules: Sequence[Rule]) -> None:
    """Raise ``validation.invalid_input`` listing every problem with the matrix."""
    problems: list[str] = []
    if not rules:
        problems.append("the matrix is empty")
    seen: set[str] = set()
    for rule in rules:
        if not isinstance(rule, Rule):
            problems.append("every row must be a Rule")
            continue
        if not ACTION_PATTERN.fullmatch(rule.action):
            problems.append(f"action {rule.action!r} is not in resource.action form")
        if rule.action in seen:
            problems.append(f"action {rule.action!r} appears more than once")
        seen.add(rule.action)
        if not RESOURCE_TYPE_PATTERN.fullmatch(rule.resource_type):
            problems.append(f"resource type {rule.resource_type!r} is not a lower-case name")
        if validate("common#/$defs/Scope", rule.scope):
            problems.append(f"scope {rule.scope!r} is not a valid scope")
    if problems:
        raise ContractError("validation.invalid_input",
                            "permission matrix is invalid: " + "; ".join(problems))
