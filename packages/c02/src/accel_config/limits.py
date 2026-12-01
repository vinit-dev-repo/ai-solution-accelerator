"""Runtime limits read from the solution policies (C02-07).

Limits are static in v0.1: they are read once when the configuration is
resolved. Every policy whose name starts with ``max_`` is a limit and must be
a non-negative integer (``policies.schema.json`` enforces this).
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any, Iterator, Mapping

from accel_contracts import ContractError

from .errors import ConfigError, Problem

LIMIT_PREFIX = "max_"


class Limits(Mapping[str, int]):
    """Read-only mapping of limit name to value, with ``enforce``."""

    def __init__(self, values: Mapping[str, int]) -> None:
        # Checked here as well as by the policies schema, because a Limits can be built from any dict.
        problems =[Problem("limit_invalid", "a limit must be a non-negative integer",
                            key=f"policies.{name}")
                    for name, value in values.items()
                    if isinstance(value, bool) or not isinstance(value, int) or value < 0]
        if problems:
            raise ConfigError("invalid runtime limits", problems)
        self._values: Mapping[str, int] = MappingProxyType(dict(sorted(values.items())))

    @classmethod
    def from_policies(cls, policies: Mapping[str, Any]) -> "Limits":
        """Limits from every ``max_`` entry of a policies mapping; other entries are ignored."""
        return cls({name: value for name, value in policies.items()
                    if name.startswith(LIMIT_PREFIX)})

    def __getitem__(self, name: str) -> int:
        return self._values[name]

    def __iter__(self) -> Iterator[str]:
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)

    def __repr__(self) -> str:
        return f"Limits({dict(self._values)!r})"

    def enforce(self, name: str, value: int) -> int:
        """Check ``value`` (for example the step about to run) against limit ``name``.

        Returns what is left (``limit - value``). Raises ``budget.exceeded``
        when ``value`` is above the limit. An unknown limit fails closed with
        ``validation.invalid_input``: a limit that is not configured cannot
        be enforced.
        """
        if name not in self._values:
            raise ConfigError("unknown runtime limit", [Problem(
                "limit_unknown", f"no limit named {name!r}; "
                f"known limits: {', '.join(self._values) or 'none'}", key=f"policies.{name}")])
        if isinstance(value, bool) or not isinstance(value, int):
            raise ConfigError("invalid value for a runtime limit", [Problem(
                "limit_invalid", "the value to check must be an integer", key=f"policies.{name}")])
        limit = self._values[name]
        if value > limit:
            raise ContractError(
                "budget.exceeded", f"limit {name} exceeded: {value} > {limit}",
                source_module="C02",
                details=[{"field": f"policies.{name}", "issue": f"limit is {limit}"}])
        return limit - value
