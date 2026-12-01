"""Secret references (``secret://...``) and the resolver port.

C02 recognises secret references and refuses plaintext credentials. It does
not resolve secrets: that is C05's job. ``SecretResolver`` is the port C05 will
implement; ``EnvSecretResolver`` is a DEVELOPMENT-ONLY fake.
"""

from __future__ import annotations

import os
import re
from typing import Any, Mapping, Protocol, runtime_checkable

from accel_contracts import ContractError, is_valid

SECRET_REF_PREFIX = "secret://"
SECRET_REF_SCHEMA = "common#/$defs/SecretRef"
DEV_ENV_PREFIX = "ACCEL_SECRET_"


def is_secret_ref(value: Any) -> bool:
    """True if ``value`` is a well-formed ``secret://`` reference (C01 ``SecretRef``)."""
    return isinstance(value, str) and is_valid(SECRET_REF_SCHEMA, value)


@runtime_checkable
class SecretResolver(Protocol):
    """Port: turn a secret reference into its value. Implemented by C05."""

    def resolve(self, ref: str) -> str:
        """Return the plaintext value behind ``ref``. Implementations must not log it."""
        ...


def dev_env_var_name(ref: str) -> str:
    """``secret://a/b`` -> ``ACCEL_SECRET_A_B`` (every non-alphanumeric becomes ``_``)."""
    if not is_secret_ref(ref):
        raise ContractError("validation.invalid_input", "not a secret:// reference",
                            source_module="C02")
    return DEV_ENV_PREFIX + re.sub(r"[^A-Za-z0-9]", "_", ref[len(SECRET_REF_PREFIX):]).upper()


class EnvSecretResolver:
    """DEV ONLY. Reads ``secret://a/b`` from the environment variable ``ACCEL_SECRET_A_B``.

    Refuses to be built for the ``production`` environment. Error messages
    name the variable, never the value.
    """

    def __init__(self, environment: str, env: Mapping[str, str] | None = None) -> None:
        # Refused at construction, so the fake cannot be wired into production even if resolve() is never called.
        if environment == "production":
            raise ContractError(
                "policy.blocked",
                "EnvSecretResolver is a development fake and must not be used in production",
                source_module="C02")
        self._env = os.environ if env is None else env

    def resolve(self, ref: str) -> str:
        """Value of ``ref`` from its dev environment variable. An empty variable counts as unset."""
        name = dev_env_var_name(ref)
        value = self._env.get(name)
        if value is None or value == "":
            raise ContractError("resource.not_found",
                                f"secret not found: environment variable {name} is not set",
                                source_module="C02")
        return value

    def __repr__(self) -> str:
        # The repr names no environment values, because the environment may hold real secrets.
        return "EnvSecretResolver(dev-only)"
