"""The baseline rule (C02): capabilities every solution must have an enabled provider for.

The floor is code, not configuration. ``FLOOR`` is a constant tuple of frozen
records and nothing reads it from a file or the environment. Configuration
(``C02.baseline_capabilities``) can only **add** capabilities to the floor; it
cannot remove one. ``assembly.plan_assembly`` is the one place that applies the
rule, so ``assemble`` and ``assemble --check`` cannot differ.

Table of the manual (section 'Baseline rule'):

=====  ======================  ==============================================
Module Capability              Condition
=====  ======================  ==============================================
C01    ``contracts.core``      always
C03    ``identity.authn``      always
C04    ``authz.policy``        always
C09    ``audit.sink``          always
E01    ``telemetry.core``      always
E05    ``governance.devsecops`` always
A07    ``ai.guardrails``       only when an enabled module provides ``llm.gateway``
=====  ======================  ==============================================
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

LLM_GATEWAY = "llm.gateway"


@dataclass(frozen=True)
class BaselineRule:
    """One row of the floor: the capability, the module the manual names for it, and an optional condition."""

    capability: str
    module: str  # the module the manual names as the provider
    when: str | None = None  # capability whose enabled provider makes the rule apply


FLOOR: tuple[BaselineRule, ...] = (
    BaselineRule("contracts.core", "C01"),
    BaselineRule("identity.authn", "C03"),
    BaselineRule("authz.policy", "C04"),
    BaselineRule("audit.sink", "C09"),
    BaselineRule("telemetry.core", "E01"),
    BaselineRule("governance.devsecops", "E05"),
    BaselineRule("ai.guardrails", "A07", when=LLM_GATEWAY),
)

CONFIGURED_REASON = "added by configuration (C02.baseline_capabilities)"


@dataclass(frozen=True)
class BaselineRequirement:
    """One capability the solution must provide, and why."""

    capability: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {"capability": self.capability, "reason": self.reason}


def unconditional_floor() -> tuple[str, ...]:
    """Capabilities required in every solution (``ai.guardrails`` excluded)."""
    return tuple(rule.capability for rule in FLOOR if rule.when is None)


def baseline_requirements(providers: Mapping[str, str], enabled: Mapping[str, bool],
                          configured: Iterable[str] = ()) -> tuple[BaselineRequirement, ...]:
    """The capabilities this solution must provide, in floor order, then configured ones.

    ``providers`` maps capability to the module that provides it (disabled
    modules included); ``enabled`` maps module id to its enablement. A
    conditional rule applies only when its condition capability has an
    *enabled* provider.
    """
    required: dict[str, str] = {}
    for rule in FLOOR:
        if rule.when is None:
            required[rule.capability] = f"baseline floor: {rule.module} must provide it"
            continue
        owner = providers.get(rule.when)
        if owner is not None and enabled.get(owner, False):
            required[rule.capability] = (f"required because {rule.when} is present "
                                         f"(provided by {owner})")
    # setdefault keeps the floor's reason when configuration names a capability the floor already
    # requires. Configuration can add to the floor only, so nothing above is ever dropped here.
    for capability in configured:
        required.setdefault(capability, CONFIGURED_REASON)
    return tuple(BaselineRequirement(capability, reason)
                 for capability, reason in required.items())
