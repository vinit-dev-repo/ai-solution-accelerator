"""Where C02's own data files live on disk.

The only module that knows the directory layout, so packaging can change
later (for example, shipping the schemas inside the wheel).
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_DIR_ENV = "ACCEL_CONFIG_DATA_DIR"

# <repo>/packages/c02/src/accel_config/paths.py -> <repo>/packages/c02
_MODULE_ROOT = Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Directory holding ``config.schema.json`` and ``policies.schema.json``."""
    override = os.environ.get(DATA_DIR_ENV)
    return Path(override).resolve() if override else _MODULE_ROOT


def own_config_schema_path() -> Path:
    """Path of C02's own config schema, inside ``data_dir()``."""
    return data_dir() / "config.schema.json"


def policies_schema_path() -> Path:
    """Path of the policies schema, inside ``data_dir()``."""
    return data_dir() / "policies.schema.json"
