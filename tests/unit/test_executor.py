"""Unit tests for execute_transition — ADR-051 Amendment 001."""

from unittest.mock import MagicMock

import pytest

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.executor import (
    _CAS_SCRIPT,
    execute_transition,
)
from aethon_state_machine.label_syncer import GitLabLabelSyncer
from aethon_state_machine.transition import Action, RuleAction, State

_STORY = "DEV-332"
_HASH_KEY = f"state:story:{_STORY}"
_STREAM_KEY = f"stream:story:{_STORY}"


def _mock_redis(state: str = "in_progress", **extra) -> MagicMock:
    """Mock Redis with hget returning state + counter fields."""
    fields = {
        "state": state, "retry_count": "0",
        "ci_status": "", "ci_build_retry_count": "0",
        **extra,
    }
    mock = MagicMock()
    mock.hget.side_effect = lambda _key, field: fields.get(field)
    mock.eval.return_value = 1  # CAS succeeds by default
    mock.xlen.return_value = 0
    return mock


def _mock_store() -> MagicMock:
    return MagicMock(spec=EventStore)


def _mock_syncer() -> MagicMock:
    return MagicMock(spec=GitLabLabelSyncer)


# ---------------------------------------------------------------------------
# Happy path — W1 success (in_progress → testing)
# ---------------------------------------------------------------------------


def test_success_returns_transition_result():
    redis = _mock_redis("in_progress")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted", pass_=True,
    )
    assert result is not None
    assert result.next_state == State.testing
    assert result.action == Action.DispatchWorker2


def test_cas_called_with_correct_args():
    redis = _mock_redis("in_progress")
    execute_transition(redis, _mock_store(), _STORY, "WorkerCompleted", pass_=True)
    redis.eval.assert_called_once_with(
        _CAS_SCRIPT, 1, _HASH_KEY, "in_progress", "testing",
    )


def test_event_appended_to_stream():
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    store.append.assert_called_once()
    event = store.append.call_args[0][1]
    assert event["event_type"] == "WorkerCompleted"
    assert event["state"] == "testing"
    assert event["story_id"] == _STORY
    assert event["pass"] == "true"


def test_stream_key_is_story_scoped():
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    assert store.append.call_args[0][0] == _STREAM_KEY


def test_hash_last_action_ts_written():
    redis = _mock_redis("in_progress")
    execute_transition(redis, _mock_store(), _STORY, "WorkerCompleted", pass_=True)
    mapping = redis.hset.call_args[1]["mapping"]
    assert "last_action_ts" in mapping


# ---------------------------------------------------------------------------
# CAS failure — returns None, no side effects
# ---------------------------------------------------------------------------


def test_cas_failure_returns_none():
    redis = _mock_redis("in_progress")
    redis.eval.return_value = 0
    store = _mock_store()
    result = execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    assert result is None
    store.append.assert_not_called()


def test_cas_failure_skips_hash_write():
    redis = _mock_redis("in_progress")
    redis.eval.return_value = 0
    execute_transition(redis, _mock_store(), _STORY, "WorkerCompleted", pass_=True)
    redis.hset.assert_not_called()


# ---------------------------------------------------------------------------
# No hash — returns None
# ---------------------------------------------------------------------------


def test_no_hash_returns_none():
    redis = MagicMock()
    redis.hget.return_value = None
    result = execute_transition(redis, _mock_store(), _STORY, "WorkerCompleted")
    assert result is None


# ---------------------------------------------------------------------------
# No-op — same state + NoOp action skips CAS and stream
# ---------------------------------------------------------------------------


def test_noop_skips_cas_and_stream():
    redis = _mock_redis("verified")
    store = _mock_store()
    result = execute_transition(redis, store, _STORY, "SomeEvent")
    assert result is not None
    assert result.action == Action.NoOp
    assert result.next_state == State.verified
    redis.eval.assert_not_called()
    store.append.assert_not_called()


# ---------------------------------------------------------------------------
# Extra fields — written to hash and included in event
# ---------------------------------------------------------------------------


def test_extra_fields_written_to_hash():
    redis = _mock_redis("in_progress")
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        pass_=True, extra_fields={"mr_iid": "42"},
    )
    mapping = redis.hset.call_args[1]["mapping"]
    assert mapping["mr_iid"] == "42"


def test_extra_fields_included_in_event():
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        pass_=True, extra_fields={"mr_iid": "42"},
    )
    event = store.append.call_args[0][1]
    assert event["mr_iid"] == "42"


# ---------------------------------------------------------------------------
# Label sync — called on success, failure non-fatal
# ---------------------------------------------------------------------------


def test_label_syncer_called_on_success():
    redis = _mock_redis("in_progress")
    syncer = _mock_syncer()
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        pass_=True, label_syncer=syncer,
    )
    syncer.sync.assert_called_once_with(_STORY, "in_progress", "testing")


def test_label_sync_failure_does_not_break_transition():
    redis = _mock_redis("in_progress")
    syncer = _mock_syncer()
    syncer.sync.side_effect = ConnectionError("GitLab down")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        pass_=True, label_syncer=syncer,
    )
    assert result is not None
    assert result.next_state == State.testing


def test_no_syncer_skips_label_projection():
    redis = _mock_redis("in_progress")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted", pass_=True,
    )
    assert result is not None


# ---------------------------------------------------------------------------
# Counter increments — ReEnqueue and RetriggerCI
# ---------------------------------------------------------------------------


def test_reenqueue_increments_retry_count():
    """manager_triage + pass_ → (blocked, ReEnqueue)."""
    redis = _mock_redis("manager_triage")
    result = execute_transition(
        redis, _mock_store(), _STORY, "TriageResolved", pass_=True,
    )
    assert result is not None
    assert result.action == Action.ReEnqueue
    redis.hincrby.assert_any_call(_HASH_KEY, "retry_count", 1)


def test_retrigger_ci_increments_ci_build_retry_count():
    """merged + ImageBuildFailed → (merged, RetriggerCI)."""
    redis = _mock_redis("merged")
    result = execute_transition(redis, _mock_store(), _STORY, "ImageBuildFailed")
    assert result is not None
    assert result.action == Action.RetriggerCI
    redis.hincrby.assert_any_call(_HASH_KEY, "ci_build_retry_count", 1)


# ---------------------------------------------------------------------------
# Idempotency — second call returns None (CAS blocks)
# ---------------------------------------------------------------------------


def test_idempotent_second_call_returns_none():
    """Simulate: first call CAS succeeds, second call CAS fails."""
    redis = _mock_redis("in_progress")
    store = _mock_store()
    result1 = execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    assert result1 is not None

    # Second call: CAS fails because state already moved
    redis.eval.return_value = 0
    result2 = execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    assert result2 is None


# ---------------------------------------------------------------------------
# Same-state transitions (e.g. DLQ ReEnqueue) — CAS still runs
# ---------------------------------------------------------------------------


def test_same_state_non_noop_runs_cas():
    """DLQ rule_match → (current_state, ReEnqueue) — CAS runs, counter increments."""
    redis = _mock_redis("in_progress")
    store = _mock_store()
    result = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        rule_match=RuleAction.DLQ,
    )
    assert result is not None
    assert result.action == Action.ReEnqueue
    assert result.next_state == State.in_progress
    redis.eval.assert_called_once()
    store.append.assert_called_once()


# ---------------------------------------------------------------------------
# Event version — uses current xlen as expected_version
# ---------------------------------------------------------------------------


def test_event_store_receives_correct_version():
    redis = _mock_redis("in_progress")
    redis.xlen.return_value = 7
    store = _mock_store()
    execute_transition(redis, store, _STORY, "WorkerCompleted", pass_=True)
    assert store.append.call_args[1]["expected_version"] == 7


# ---------------------------------------------------------------------------
# Multiple transition paths
# ---------------------------------------------------------------------------


def test_w2_approved_transitions_to_verified():
    """testing + pass_ + ci_status=success → verified."""
    redis = _mock_redis("testing", ci_status="success")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerApproved", pass_=True,
    )
    assert result is not None
    assert result.next_state == State.verified
    assert result.action == Action.PushAndMerge


def test_w2_rejected_transitions_to_changes_needed():
    """testing + !pass_ → changes_needed."""
    redis = _mock_redis("testing")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerRejected", pass_=False,
    )
    assert result is not None
    assert result.next_state == State.changes_needed


def test_merge_completed_transitions_to_merged():
    """verified + MergeCompleted → merged."""
    redis = _mock_redis("verified")
    result = execute_transition(
        redis, _mock_store(), _STORY, "MergeCompleted",
    )
    assert result is not None
    assert result.next_state == State.merged
