"""Redaction of configuration for printing and logging (C02-06).

A value is sensitive when any of these holds:

1. **Schema annotation**: its schema (or a parent's) has ``x-secret: true`` or
   ``writeOnly: true``, or references the C01 ``SecretRef`` definition.
2. **Type**: it is a string starting with ``secret://``.
3. **Key name**: the nearest property name is, or ends with, one of the words
   the C01 conformance kit uses (``password``, ``token``, ``api_key``,
   ``secret``, ...) and the value is a string. Numbers are left alone, so
   ``max_tokens: 100`` stays readable.
4. **Value shape**: it contains a well-known credential shape (same list as
   the C01 conformance kit).

The word list and the shapes are imported from the conformance kit so both
stay in step.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Mapping

from accel_contract_tools.conformance import SECRET_PROPERTY_WORDS, SECRET_VALUE_PATTERNS

from .schemautil import Schema, deref, is_secret_schema, items_schema, property_schema
from .secrets import SECRET_REF_PREFIX, is_secret_ref

REDACTED = "***"
REDACTED_REF = SECRET_REF_PREFIX + "***"

_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")

Path = tuple[str | int, ...]


def is_secret_key(name: str) -> bool:
    """Key-name heuristic: ``apiKey``, ``DB-PASSWORD`` and ``client_secret`` all match."""
    normalised = re.sub(r"[^a-z0-9]+", "_", _CAMEL.sub("_", name).lower()).strip("_")
    return any(normalised == word or normalised.endswith("_" + word)
               for word in SECRET_PROPERTY_WORDS)


def has_secret_shape(text: str) -> bool:
    """True when the text matches a credential shape from the C01 conformance kit."""
    return any(pattern.search(text) for _, pattern in SECRET_VALUE_PATTERNS)


def _walk(value: Any, schema: Schema, root: Schema, path: Path, key: str | None,
          annotated: bool, visit: Callable[[Path, Any, bool], Any]) -> Any:
    """Visit every leaf of ``value``; ``visit`` decides what each leaf becomes."""
    schema = deref(schema, root)
    # A secret annotation on a schema covers everything below it, so it is carried down the walk.
    annotated = annotated or is_secret_schema(schema)
    if isinstance(value, Mapping):
        return {name: _walk(item, property_schema(schema, root, str(name)), root,
                            path + (str(name),), str(name), annotated, visit)
                for name, item in value.items()}
    if isinstance(value, (list, tuple)):
        item_schema = items_schema(schema, root)
        return [_walk(item, item_schema, root, path + (index,), key, annotated, visit)
                for index, item in enumerate(value)]
    if value is None or isinstance(value, bool):
        return visit(path, value, False)
    if isinstance(value, str):
        # An empty string has nothing to hide, so it is never marked sensitive.
        sensitive = (annotated or value.startswith(SECRET_REF_PREFIX) or has_secret_shape(value)
                     or (key is not None and is_secret_key(key)))
        return visit(path, value, sensitive and value != "")
    return visit(path, value, annotated)


def redact(data: Any, schema: Schema | None = None) -> Any:
    """Return a plain copy of ``data`` with every sensitive value replaced.

    A well-formed secret reference becomes ``secret://***``; anything else
    sensitive becomes ``***``.
    """
    def visit(path: Path, value: Any, sensitive: bool) -> Any:
        if not sensitive:
            return value
        return REDACTED_REF if is_secret_ref(value) else REDACTED

    schema = schema or {}
    return _walk(data, schema, schema, (), None, False, visit)


def find_plaintext_secrets(data: Any, schema: Schema | None = None) -> list[Path]:
    """Paths of sensitive string values that are not ``secret://`` references."""
    hits: list[Path] = []

    def visit(path: Path, value: Any, sensitive: bool) -> Any:
        if sensitive and isinstance(value, str) and not is_secret_ref(value):
            hits.append(path)
        return value

    schema = schema or {}
    _walk(data, schema, schema, (), None, False, visit)
    return hits
