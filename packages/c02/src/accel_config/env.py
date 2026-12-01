"""Environment overrides (C02-01) and environment validation (C02-06).

Syntax::

    ACCEL__<SECTION>__<KEY>[__<SUBKEY>...]=value

* The prefix is ``ACCEL__`` (two underscores). Segments are separated by two
  underscores, so single underscores stay part of a name.
* ``<SECTION>`` is a module id of the solution, ``POLICIES`` or ``CREDENTIALS``.
* Segments are matched case-insensitively against the property names of the
  section's schema; ``-`` and other punctuation in a property name match ``_``.
* The value is typed by the target schema: ``boolean`` (true/false/1/0/yes/
  no/on/off), ``integer``, ``number``, ``string``, ``array`` (JSON, or a
  comma-separated list) and ``object`` (JSON).
* A variable that names an unknown section or a key the schema does not
  declare is an error, as is a value of the wrong type. Messages name the
  variable, never its value.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from .errors import Problem
from .schemautil import Schema, coerce, match_segment, normalise

PREFIX = "ACCEL__"
SEPARATOR = "__"
ENV_FILE = "environment"


@dataclass(frozen=True)
class EnvOverride:
    """One override read from an ``ACCEL__`` variable: where it applies and its typed value."""

    variable: str
    section: str
    path: tuple[str, ...]
    value: Any


def variable_name(section: str, path: Iterable[str]) -> str:
    """The variable that overrides ``path`` in ``section``."""
    return PREFIX + SEPARATOR.join(normalise(part) for part in (section, *path))


def read_environment(env: Mapping[str, str], schemas: Mapping[str, Schema],
                     current: Mapping[str, Mapping[str, Any]],
                     key_hints: Iterable[str] = ()) -> tuple[list[EnvOverride], list[Problem]]:
    """Parse every ``ACCEL__`` variable.

    ``schemas`` maps section name to its schema, ``current`` maps section name
    to the values of the lower layers (used with ``key_hints`` to recover the
    spelling of free keys such as module ids).
    """
    overrides: list[EnvOverride] = []
    problems: list[Problem] = []
    hints = list(key_hints)
    sections = {normalise(name): name for name in schemas}
    for variable in sorted(env):
        if not variable.upper().startswith(PREFIX):
            continue
        segments = variable[len(PREFIX):].split(SEPARATOR)
        section = sections.get(normalise(segments[0])) if segments[0] else None
        if section is None:
            problems.append(Problem(
                "env_unknown_variable",
                f"unknown section; known sections: {', '.join(sorted(schemas))}",
                file=ENV_FILE, key=variable))
            continue
        if len(segments) < 2 or not all(segments):
            problems.append(Problem(
                "env_unknown_variable",
                f"names section {section!r} but no setting; "
                f"expected {PREFIX}{normalise(section)}__<KEY>",
                file=ENV_FILE, key=variable))
            continue
        root = schemas[section]
        schema: Schema = root
        value_here: Any = current.get(section, {})
        path: list[str] = []
        for segment in segments[1:]:
            known = list(value_here) if isinstance(value_here, Mapping) else []
            found = match_segment(schema, root, segment, known + hints)
            if found is None:
                break
            key, schema = found
            path.append(key)
            value_here = value_here.get(key) if isinstance(value_here, Mapping) else None
        else:
            # The loop did not break, so every segment matched a key of the schema and the value
            # can be typed against that schema. Type errors name the variable, never its value.
            try:
                value = coerce(env[variable], schema, root)
            except ValueError as exc:
                problems.append(Problem(
                    "env_type_error", f"{'.'.join([section, *path])}: {exc}",
                    file=ENV_FILE, key=variable))
            else:
                overrides.append(EnvOverride(variable, section, tuple(path), value))
            continue
        where = ".".join([section, *path]) or section
        problems.append(Problem(
            "env_unknown_variable",
            f"the schema of {where} declares no setting matching {segment!r}",
            file=ENV_FILE, key=variable))
    return overrides, problems
