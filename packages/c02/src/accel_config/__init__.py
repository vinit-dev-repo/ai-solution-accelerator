"""accel_config: configuration and composition (module C02).

Public interface named by the specification: ``Config.resolve``,
``ModuleRegistry.register`` and ``assemble``.
"""

from __future__ import annotations

from .assembly import (
    Assembly,
    AssemblyPlan,
    ModuleRegistry,
    PlannedModule,
    assemble,
    load_entrypoint,
    plan_assembly,
)
from .baseline import (
    FLOOR,
    BaselineRequirement,
    BaselineRule,
    baseline_requirements,
    unconditional_floor,
)
from .capabilities import ProviderSpec, discover_providers, select_provider
from .config import Config, ConfigSnapshot, Origin
from .documents import Solution, SolutionEntry, load_solution
from .env import EnvOverride, read_environment, variable_name
from .errors import ConfigError, Problem
from .limits import Limits
from .lock import (
    DependencyLock,
    LockedModule,
    ModuleInfo,
    Resolution,
    create_lock,
    lock_drift,
    manifest_digest,
    resolve_solution,
    verify_lock,
)
from .redaction import REDACTED, REDACTED_REF, find_plaintext_secrets, is_secret_key, redact
from .scaffold import scaffold_module, scaffold_solution
from .secrets import EnvSecretResolver, SecretResolver, dev_env_var_name, is_secret_ref

__version__ = "0.1.0"

__all__ = [
    "FLOOR",
    "Assembly",
    "AssemblyPlan",
    "BaselineRequirement",
    "BaselineRule",
    "Config",
    "ConfigError",
    "ConfigSnapshot",
    "DependencyLock",
    "EnvOverride",
    "EnvSecretResolver",
    "Limits",
    "LockedModule",
    "ModuleInfo",
    "ModuleRegistry",
    "Origin",
    "PlannedModule",
    "Problem",
    "ProviderSpec",
    "REDACTED",
    "REDACTED_REF",
    "Resolution",
    "SecretResolver",
    "Solution",
    "SolutionEntry",
    "assemble",
    "baseline_requirements",
    "create_lock",
    "dev_env_var_name",
    "discover_providers",
    "find_plaintext_secrets",
    "is_secret_key",
    "is_secret_ref",
    "load_entrypoint",
    "load_solution",
    "lock_drift",
    "unconditional_floor",
    "manifest_digest",
    "plan_assembly",
    "read_environment",
    "redact",
    "resolve_solution",
    "scaffold_module",
    "scaffold_solution",
    "select_provider",
    "variable_name",
    "verify_lock",
]
