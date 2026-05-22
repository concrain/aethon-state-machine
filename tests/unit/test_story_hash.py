"""Unit tests for StoryHash schema helpers (AC-11, DEV-172)."""

import json
from unittest.mock import MagicMock, call

from aethon_state_machine.story_hash import (
    DECLARED_FIELDS,
    DESCRIPTION_CAP,
    MR_DIFF_CAP,
    StoryHash,
    StoryHashFieldError,
    append_escalation_history,
    close_story,
    initial_hash,
    truncate_field,
    validate_fields,
)

_IID = 42
_STORY_ID = "DEV-172"


# ---------------------------------------------------------------------------
# initial_hash — all 33 fields present, identity fields set (AC-2, AC-3)
# ---------------------------------------------------------------------------


def _make_hash(**overrides: str) -> dict[str, str]:
    kwargs = dict(
        story_id=_STORY_ID,
        story_type="DEV",
        gitlab_issue_iid=_IID,
        gitlab_project_path="concrain-system/aethon/board",
        title="Add StoryHash schema",
        description="The description text",
        acceptance_criteria="AC-1: do this",
    )
    kwargs.update(overrides)  # type: ignore[arg-type]
    return initial_hash(**kwargs)  # type: ignore[arg-type]


def test_initial_hash_has_all_declared_fields():
    h = _make_hash()
    # Resolve the TypedDict alias pass_ → pass
    declared = (DECLARED_FIELDS - {"pass_"}) | {"pass"}
    assert set(h.keys()) == declared


def test_initial_hash_identity_fields_populated():
    h = _make_hash()
    assert h["story_id"] == _STORY_ID
    assert h["gitlab_issue_iid"] == str(_IID)
    assert h["gitlab_project_path"] == "concrain-system/aethon/board"
    assert h["title"] == "Add StoryHash schema"
    assert h["description"] == "The description text"
    assert h["acceptance_criteria"] == "AC-1: do this"


def test_initial_hash_state_defaults():
    h = _make_hash()
    assert h["state"] == "open"
    assert h["version"] == "0"
    assert h["retry_count"] == "0"
    assert h["pass"] == "false"


def test_initial_hash_escalation_history_is_empty_json_list():
    h = _make_hash()
    assert json.loads(h["escalation_history"]) == []


def test_initial_hash_non_identity_fields_default_to_empty_or_zero():
    h = _make_hash()
    zero_fields = {"last_action_ts", "ci_build_retry_count", "mr_iid", "delegation_sent_ts"}
    false_fields = {"image_required", "deploy_required"}
    empty_fields = {
        "last_reason_code", "work_completed", "problems_outstanding", "graphify_ref",
        "branch_name", "merge_commit_sha", "mr_diff", "ci_status", "image_sha",
        "image_status", "deploy_target_ip", "deploy_sha", "last_triage_resolution",
        "merge_conflict_details", "merged_routing_error",
        "issue_title", "issue_description", "service_repo", "complexity", "story_type",
    }
    for f in zero_fields:
        assert h[f] == "0", f"{f} should default to '0'"
    for f in false_fields:
        assert h[f] == "false", f"{f} should default to 'false'"
    for f in empty_fields:
        assert h[f] == "", f"{f} should default to ''"


# ---------------------------------------------------------------------------
# validate_fields — undeclared key raises StoryHashFieldError (AC-6)
# ---------------------------------------------------------------------------


def test_validate_fields_passes_for_declared_key():
    validate_fields({"state": "testing"})  # no raise


def test_validate_fields_passes_for_pass_key():
    validate_fields({"pass": "true"})  # "pass" is the Redis key name — declared


def test_validate_fields_raises_for_undeclared_key():
    try:
        validate_fields({"undeclared_xyz": "value"})
        assert False, "Expected StoryHashFieldError"
    except StoryHashFieldError as exc:
        assert "undeclared_xyz" in str(exc)


def test_validate_fields_raises_for_last_pass_key():
    """'last_pass' is NOT in the schema — must raise."""
    try:
        validate_fields({"last_pass": "true"})
        assert False, "Expected StoryHashFieldError"
    except StoryHashFieldError:
        pass


def test_validate_fields_raises_listing_all_bad_keys():
    try:
        validate_fields({"state": "open", "bad1": "x", "bad2": "y"})
        assert False, "Expected StoryHashFieldError"
    except StoryHashFieldError as exc:
        assert "bad1" in str(exc)
        assert "bad2" in str(exc)


# ---------------------------------------------------------------------------
# truncate_field — AC-10
# ---------------------------------------------------------------------------


def test_truncate_field_no_truncation_when_within_cap():
    short = "hello"
    assert truncate_field(short, DESCRIPTION_CAP, _IID) == short


def test_truncate_field_truncates_at_cap_with_marker():
    over = "x" * (DESCRIPTION_CAP + 100)
    result = truncate_field(over, DESCRIPTION_CAP, _IID)
    assert f"[TRUNCATED — see GitLab issue {_IID}]" in result
    # Resulting bytes should not exceed cap + marker length
    assert len(result.encode("utf-8")) < DESCRIPTION_CAP + 200


def test_truncate_field_exactly_at_cap_is_not_truncated():
    exact = "a" * DESCRIPTION_CAP
    result = truncate_field(exact, DESCRIPTION_CAP, _IID)
    assert "[TRUNCATED" not in result


def test_truncate_description_cap():
    long_desc = "d" * (DESCRIPTION_CAP + 1)
    result = truncate_field(long_desc, DESCRIPTION_CAP, _IID)
    assert "[TRUNCATED" in result


def test_truncate_mr_diff_cap():
    long_diff = "d" * (MR_DIFF_CAP + 1)
    result = truncate_field(long_diff, MR_DIFF_CAP, _IID)
    assert "[TRUNCATED" in result


def test_initial_hash_applies_description_truncation():
    long_desc = "x" * (DESCRIPTION_CAP + 500)
    h = initial_hash(
        story_id=_STORY_ID,
        story_type="DEV",
        gitlab_issue_iid=_IID,
        gitlab_project_path="path",
        title="t",
        description=long_desc,
        acceptance_criteria="",
    )
    assert "[TRUNCATED" in h["description"]


# ---------------------------------------------------------------------------
# append_escalation_history — AC-8
# ---------------------------------------------------------------------------


def test_append_escalation_history_on_empty_list():
    result = append_escalation_history("[]", ts=1000, reason="retry ceiling", delegated_to="manager")
    entries = json.loads(result)
    assert len(entries) == 1
    assert entries[0] == {"ts": 1000, "reason": "retry ceiling", "delegated_to": "manager"}


def test_append_escalation_history_preserves_existing_entries():
    initial = json.dumps([{"ts": 100, "reason": "first", "delegated_to": "manager"}])
    result = append_escalation_history(initial, ts=200, reason="second", delegated_to="architect")
    entries = json.loads(result)
    assert len(entries) == 2
    assert entries[1]["reason"] == "second"


def test_append_escalation_history_is_valid_json():
    result = append_escalation_history("[]", ts=0, reason="x", delegated_to="y")
    json.loads(result)  # must not raise


# ---------------------------------------------------------------------------
# close_story — AC-7: DEL → ZREM → XTRIM in order
# ---------------------------------------------------------------------------


def test_close_story_fires_all_three_steps():
    redis = MagicMock()
    close_story(redis, _STORY_ID)

    redis.delete.assert_called_once_with(f"state:story:{_STORY_ID}")
    redis.zrem.assert_called_once_with("story:queue", _STORY_ID)
    redis.xtrim.assert_called_once_with(
        f"stream:story:{_STORY_ID}", maxlen=10_000, approximate=True
    )


def test_close_story_steps_in_order():
    redis = MagicMock()
    manager = MagicMock()
    manager.attach_mock(redis.delete, "delete")
    manager.attach_mock(redis.zrem, "zrem")
    manager.attach_mock(redis.xtrim, "xtrim")

    close_story(redis, _STORY_ID)

    names = [c[0] for c in manager.mock_calls]
    assert names == ["delete", "zrem", "xtrim"]


# ---------------------------------------------------------------------------
# DECLARED_FIELDS completeness — all StoryHash annotations covered
# ---------------------------------------------------------------------------


def test_declared_fields_includes_pass_redis_key():
    """The Redis key 'pass' must be declared (TypedDict uses pass_ alias)."""
    assert "pass" in DECLARED_FIELDS


def test_all_story_hash_annotations_reachable():
    """Every TypedDict annotation must be derivable from the declared set."""
    for annotation in StoryHash.__annotations__:
        redis_key = "pass" if annotation == "pass_" else annotation
        assert redis_key in DECLARED_FIELDS, f"Missing: {annotation} (redis key: {redis_key})"
