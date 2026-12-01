"""C04 unit tests: the permission matrix as data, and the scope vocabulary it uses."""

from accel_c04.matrix import MATRIX, ACTION_PATTERN, validate_matrix


def test_matrix_covers_the_slice_actions_with_the_scopes_the_design_names():
    expected = {
        "document.ingest": ("document", "knowledge:write"),
        "document.delete": ("document", "knowledge:write"),
        "document.read": ("document", "knowledge:read"),
        "conversation.send": ("conversation", "knowledge:read"),
        "conversation.read": ("conversation", "knowledge:read"),
    }
    assert {rule.action: (rule.resource_type, rule.scope) for rule in MATRIX} == expected


def test_matrix_is_valid_and_actions_follow_the_naming_rule():
    validate_matrix(MATRIX)
    assert all(ACTION_PATTERN.fullmatch(rule.action) for rule in MATRIX)
    assert len({rule.action for rule in MATRIX}) == len(MATRIX)
