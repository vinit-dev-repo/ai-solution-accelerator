"""C01 conformance kit run on C02 itself (module.yaml and fixtures/*/valid|invalid)."""

import pytest
from accel_contract_tools.testing import make_conformance_test

pytestmark = pytest.mark.task("C02-03")

test_contract_conformance = make_conformance_test(__file__)
