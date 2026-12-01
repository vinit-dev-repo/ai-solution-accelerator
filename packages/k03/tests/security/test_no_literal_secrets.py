import json
from pathlib import Path

from accel_contract_tools.conformance import scan_for_secrets

import pytest

pytestmark = pytest.mark.task("K03-01")


def test_config_schema_holds_no_literal_secrets():
    schema = json.loads((Path(__file__).parents[2] / "config.schema.json").read_text("utf-8"))
    assert scan_for_secrets(schema) == []
