import pytest
from accel_contract_tools.testing import make_conformance_test

pytestmark = pytest.mark.task("K03-01")
test_contract_conformance = make_conformance_test(__file__)
