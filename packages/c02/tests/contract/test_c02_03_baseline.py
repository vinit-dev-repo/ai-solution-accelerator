"""C02-03 baseline rule: every baseline-* case of the fixture set, checked by plan_assembly.

Assembly plans without instantiating anything, so these cases check the rule
itself. Each case folder holds solution.yaml, modules/ (manifests), a shared
config.schema.json and expected.json. Factories are the mocks shipped with C02,
so the same folders also work with ``assemble --check`` on the command line.
"""

from __future__ import annotations

import pytest

from accel_config import ConfigError, plan_assembly
from conftest import FIXTURES, load_json

pytestmark = pytest.mark.task("C02-03")

CASES_DIR = FIXTURES / "c02-03" / "cases"
BASELINE_CASES = sorted(p.name for p in CASES_DIR.iterdir() if p.name.startswith("baseline-"))


def test_baseline_fixture_set_is_complete() -> None:
    assert BASELINE_CASES == [
        "baseline-complete",
        "baseline-disabled-audit",
        "baseline-guardrails-disabled",
        "baseline-llm-gateway-disabled",
        "baseline-llm-with-guardrails",
        "baseline-llm-without-guardrails",
        "baseline-missing-devsecops",
    ]


@pytest.mark.parametrize("name", BASELINE_CASES)
def test_baseline_case(name: str) -> None:
    case = CASES_DIR / name
    expected = load_json(case / "expected.json")
    solution, modules = case / "solution.yaml", case / "modules"
    if expected["ok"]:
        plan = plan_assembly(solution, modules, env={})
        assert [r.capability for r in plan.baseline] == expected["baseline"]
        return
    with pytest.raises(ConfigError) as caught:
        plan_assembly(solution, modules, env={})
    assert caught.value.kinds() == sorted(expected["error_kinds"]), caught.value
    text = "\n".join(str(problem) for problem in caught.value.problems)
    for fragment in expected["messages"]:
        assert fragment in text, (fragment, text)
