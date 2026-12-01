"""C04 authorization: default-deny policy, project boundaries and scope filters.

Provider ``default`` is the only provider. It has no storage and no network in the skeleton.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .policy import Authorizer

__version__ = "0.1.0"
__all__ = ["create", "health", "__version__"]


def create(config: Mapping[str, Any], ports: Mapping[str, Any]) -> Authorizer:
    """Entrypoint named in module.yaml: ``(config_section, ports) -> instance``."""
    return Authorizer()


def health(policy: Authorizer) -> dict[str, str]:
    """Health entry: always ``ok``. The default provider has no storage or network to check."""
    return {"status": "ok"}
