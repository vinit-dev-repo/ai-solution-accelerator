"""Typed failures of C02.

Every failure is a ``ContractError`` (C01) carrying a list of ``Problem``s, so
a caller sees all problems at once and each one names a file and a key.
Messages never contain configuration values.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from accel_contracts import ContractError

SOURCE_MODULE = "C02"

# Problem kinds that mean "the requested capability cannot be served".
CAPABILITY_KINDS = frozenset({"capability_unsupported", "provider_unknown", "module_disabled"})


@dataclass(frozen=True)
class Problem:
    """One problem. ``file`` is the document at fault, ``key`` the setting inside it."""

    kind: str
    message: str
    file: str | None = None
    key: str | None = None

    def where(self) -> str:
        """``file key`` joined for messages; a missing part is skipped."""
        return " ".join(part for part in (self.file, self.key) if part)

    def to_dict(self) -> dict[str, Any]:
        """JSON-ready dict; fields that are None are left out."""
        data = {"kind": self.kind, "message": self.message, "file": self.file, "key": self.key}
        return {name: value for name, value in data.items() if value is not None}

    def __str__(self) -> str:
        where = self.where()
        return f"[{self.kind}] {where + ': ' if where else ''}{self.message}"


class ConfigError(ContractError):
    """A ``ContractError`` with the full list of problems in ``.problems``."""

    def __init__(self, summary: str, problems: Iterable[Problem],
                 code: str = "validation.invalid_input") -> None:
        self.summary = summary
        self.problems: list[Problem] = list(problems)
        text = summary
        if self.problems:
            text += ": " + "; ".join(str(problem) for problem in self.problems)
        extra: dict[str, Any] = {"source_module": SOURCE_MODULE}
        if self.problems:
            extra["details"] = [
                {"field": p.where(), "issue": f"[{p.kind}] {p.message}"} for p in self.problems
            ]
        super().__init__(code, text, **extra)

    def kinds(self) -> list[str]:
        """Sorted, distinct problem kinds. The CLI uses them to choose its exit code."""
        return sorted({problem.kind for problem in self.problems})


def raise_if(problems: list[Problem], summary: str) -> None:
    """Raise one ``ConfigError`` for all ``problems``; do nothing if there are none.

    The code is ``capability.unsupported`` when any problem is a capability
    problem, otherwise ``validation.invalid_input``.
    """
    if not problems:
        return
    capability = any(problem.kind in CAPABILITY_KINDS for problem in problems)
    raise ConfigError(summary, problems,
                      "capability.unsupported" if capability else "validation.invalid_input")
