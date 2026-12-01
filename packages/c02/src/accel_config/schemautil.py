"""Small helpers over a module's config schema (JSON Schema 2020-12).

Used to read defaults, to type environment overrides, to find secret
settings and to validate a merged section. Messages never repeat a value.
"""

from __future__ import annotations

import copy
import json
import math
import re
from typing import Any, Iterable, Mapping

from accel_contracts import registry as contracts_registry
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError, ValidationError

_TRUE = frozenset({"true", "1", "yes", "on"})
_FALSE = frozenset({"false", "0", "no", "off"})
_INTEGER = re.compile(r"^[+-]?[0-9]+\Z")
_MAX_REF_DEPTH = 32

Schema = Mapping[str, Any]


def deref(schema: Any, root: Schema) -> Schema:
    """Follow local ``$ref``s (``#/...``). Other references are left in place."""
    for _ in range(_MAX_REF_DEPTH):
        if not isinstance(schema, Mapping):
            return {}
        ref = schema.get("$ref")
        if not isinstance(ref, str) or not ref.startswith("#"):
            return schema
        target: Any = root
        for part in ref[1:].split("/")[1:]:
            part = part.replace("~1", "/").replace("~0", "~")
            target = target.get(part) if isinstance(target, Mapping) else None
        if not isinstance(target, Mapping):
            return {}
        schema = {**target, **{k: v for k, v in schema.items() if k != "$ref"}}
    return {}


def schema_types(schema: Schema) -> tuple[str, ...]:
    """Declared JSON types of a schema. A ``SecretRef`` counts as a string; an enum reports ``enum``."""
    declared =schema.get("type")
    if isinstance(declared, str):
        return (declared,)
    if isinstance(declared, list):
        return tuple(t for t in declared if isinstance(t, str))
    ref = schema.get("$ref")
    if isinstance(ref, str) and ref.endswith("/SecretRef"):
        return ("string",)
    if "enum" in schema:
        return ("enum",)
    return ()


def is_secret_schema(schema: Schema) -> bool:
    """A setting is secret when its schema says ``x-secret: true``, ``writeOnly: true``
    or references the C01 ``SecretRef`` definition."""
    ref = schema.get("$ref")
    return (schema.get("x-secret") is True or schema.get("writeOnly") is True
            or (isinstance(ref, str) and ref.endswith("/SecretRef")))


def defaults_from_schema(schema: Schema, root: Schema | None = None) -> dict[str, Any]:
    """Collect ``default`` keywords of an object schema, recursing into object properties."""
    root = schema if root is None else root
    schema = deref(schema, root)
    out: dict[str, Any] = {}
    properties = schema.get("properties")
    if not isinstance(properties, Mapping):
        return out
    for name in sorted(properties):
        prop = deref(properties[name], root)
        if "default" in prop:
            out[name] = copy.deepcopy(prop["default"])
        elif "object" in schema_types(prop):
            nested = defaults_from_schema(prop, root)
            if nested:
                out[name] = nested
    return out


def property_schema(schema: Schema, root: Schema, key: str) -> Schema:
    """Schema that applies to member ``key`` of an object (empty if undeclared)."""
    schema = deref(schema, root)
    properties = schema.get("properties")
    if isinstance(properties, Mapping) and key in properties:
        return deref(properties[key], root)
    patterns = schema.get("patternProperties")
    if isinstance(patterns, Mapping):
        for pattern in sorted(patterns):
            if re.search(pattern, key):
                return deref(patterns[pattern], root)
    additional = schema.get("additionalProperties")
    return deref(additional, root) if isinstance(additional, Mapping) else {}


def items_schema(schema: Schema, root: Schema) -> Schema:
    """Schema of the items of an array schema; empty when the schema does not declare one."""
    items =deref(schema, root).get("items")
    return deref(items, root) if isinstance(items, Mapping) else {}


def normalise(name: str) -> str:
    """Form used to match environment segments: upper case, ``_`` for other characters."""
    return re.sub(r"[^A-Z0-9]+", "_", name.upper())


def match_segment(schema: Schema, root: Schema, segment: str,
                  known_keys: Iterable[str]) -> tuple[str, Schema] | None:
    """Find the member an environment segment names.

    Declared properties are matched case-insensitively. For free keys
    (``patternProperties`` / ``additionalProperties`` with a schema) the real
    spelling is taken from ``known_keys`` when one matches, else the segment
    is lower-cased. Returns ``None`` when the schema does not declare the key.
    """
    schema = deref(schema, root)
    wanted = normalise(segment)
    properties = schema.get("properties")
    if isinstance(properties, Mapping):
        for name in sorted(properties):
            if normalise(name) == wanted:
                return name, deref(properties[name], root)
    key = next((k for k in sorted(known_keys) if normalise(k) == wanted), segment.lower())
    patterns = schema.get("patternProperties")
    if isinstance(patterns, Mapping):
        for pattern in sorted(patterns):
            if re.search(pattern, key):
                return key, deref(patterns[pattern], root)
    additional = schema.get("additionalProperties")
    if isinstance(additional, Mapping):
        return key, deref(additional, root)
    return None


def coerce(text: str, schema: Schema, root: Schema) -> Any:
    """Turn the text of an environment variable into the type the schema declares.

    Raises ``ValueError`` with a message that names the expected type only.
    """
    schema = deref(schema, root)
    types = schema_types(schema)
    if not types:
        raise ValueError("the schema declares no type for this setting")
    lowered = text.strip().lower()
    if "null" in types and lowered == "null":
        return None
    if "boolean" in types and lowered in _TRUE | _FALSE:
        return lowered in _TRUE
    if "integer" in types and _INTEGER.match(text.strip()):
        return int(text.strip())
    if "number" in types:
        try:
            number = float(text.strip())
        except ValueError:
            number = math.nan
        if math.isfinite(number):
            return number
    if "array" in types or "object" in types:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if "array" in types and isinstance(parsed, list):
            return parsed
        if "object" in types and isinstance(parsed, dict):
            return parsed
        if "array" in types and parsed is None and not text.lstrip().startswith(("[", "{")):
            item = items_schema(schema, root)
            parts = [part.strip() for part in text.split(",") if part.strip()]
            return [coerce(part, item, root) if schema_types(item) else part for part in parts]
    if "enum" in types:
        for option in schema["enum"]:
            if isinstance(option, str) and option == text:
                return option
    if "string" in types:
        return text
    raise ValueError("expected " + " or ".join(
        "one of the allowed values" if t == "enum" else t for t in types))


# ---------------------------------------------------------------------- validation

def check_schema(schema: Any) -> str | None:
    """Return a description of what is wrong with a config schema, or ``None``."""
    if not isinstance(schema, Mapping):
        return "a config schema must be a JSON object"
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        return "not a valid JSON Schema: " + " ".join(str(exc.message).split())[:200]
    return None


def _rule(error: ValidationError) -> str:
    keyword, expected = str(error.validator), error.validator_value
    if keyword == "type":
        wanted = expected if isinstance(expected, str) else " or ".join(expected)
        return f"must be of type {wanted}"
    if keyword == "enum":
        return f"must be one of {json.dumps(expected)}"
    if keyword == "additionalProperties" and isinstance(error.instance, Mapping):
        declared = set(error.schema.get("properties", {}))
        extra = sorted(str(k) for k in error.instance if k not in declared)
        return f"unknown setting(s): {', '.join(extra)}"
    if keyword in ("pattern", "const", "minimum", "maximum", "exclusiveMinimum",
                   "exclusiveMaximum", "minLength", "maxLength", "minItems", "maxItems",
                   "uniqueItems", "minProperties", "maxProperties", "multipleOf", "format"):
        return f"must satisfy {keyword} {json.dumps(expected)}"
    return f"must satisfy {keyword}"


def validate_section(schema: Schema, data: Any) -> list[tuple[tuple[str | int, ...], str, str]]:
    """Validate ``data``; return ``(path, keyword, message)`` for every violation.

    A missing required property yields one entry per property, with the path
    of the missing property itself. C01 schemas can be referenced by their
    absolute ``$id``.
    """
    validator = Draft202012Validator(dict(schema), registry=contracts_registry())
    found: list[tuple[tuple[str | int, ...], str, str]] = []
    # Sorted and de-duplicated, so the same input always gives the same messages in the same order.
    for error in validator.iter_errors(data):
        path = tuple(error.absolute_path)
        if error.validator == "required" and isinstance(error.instance, Mapping):
            for name in error.validator_value:
                if name not in error.instance:
                    found.append((path + (name,), "required", "required setting is missing"))
        else:
            found.append((path, str(error.validator), _rule(error)))
    return sorted(set(found), key=lambda item: ([str(p) for p in item[0]], item[1], item[2]))
