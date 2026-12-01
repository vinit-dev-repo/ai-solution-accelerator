"""C04 integration: the module loads through the same entrypoints C02 uses, from its manifest.

C04 has no storage in the skeleton, so there is no database here. The test checks that the
manifest names the factory and health check, that they resolve, and that a built policy decides.
"""

from pathlib import Path

import pytest
import yaml
from accel_config.assembly import load_entrypoint

from c04_support import make_ctx, resource

MODULE_DIR = Path(__file__).parents[2]


@pytest.mark.task("C04-03")
def test_manifest_entrypoints_build_a_policy_that_decides():
    manifest = yaml.safe_load((MODULE_DIR / "module.yaml").read_text(encoding="utf-8"))
    factory = load_entrypoint(manifest["entrypoint"])
    health = load_entrypoint(manifest["health"])
    ports = {"contracts.core": object(), "identity.authn": object()}

    policy = factory({}, ports)
    assert health(policy) == {"status": "ok"}
    allowed = policy.authorize(make_ctx(), "document.read", resource("document"))
    assert allowed["status"] == "success"
    denied = policy.authorize(make_ctx("globex"), "document.read", resource("document"))
    assert denied["status"] == "failed" and denied["error"]["code"] == "auth.forbidden"
