import pytest
from accel_contract_tools.testing import make_conformance_test

# The manifest and fixture conventions of C04 (C04-01 defines the permission matrix and its fixtures).
pytestmark = pytest.mark.task("C04-01")

test_contract_conformance = make_conformance_test(__file__)
