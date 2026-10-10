"""Unit tests for execute_transition — ADR-051 Amendment 001."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from aethon_state_machine.engine import StateMachineEngine, TransitionResult
from aethon_state_machine.event_store import EventStore
from aethon_state_machine.executor import (
    _CAS_SCRIPT,
    execute_transition,
)
from aethon_state_machine.label_syncer import LabelSyncer

_STORY = "DEV-332"
_HASH_PREFIX = "state:story:"
_STREAM_PREFIX = "stream:story:"
_HASH_KEY = f"{_HASH_PREFIX}{_STORY}"
_STREAM_KEY = f"{_STREAM_PREFIX}{_STORY}"

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"
_CONTEXT_FIELDS = ("retry_count", "ci_status", "ci_build_retry_count")
_COUNTER_FIELDS = {"ReEnqueue": "retry_count", "RetriggerCI": "ci_build_retry_count"}


@pytest.fixture()
def engine() -> StateMachineEngine:
    return StateMachineEngine.from_file(_FIXTURE)


def _mock_redis(state: str = "in_progress", **extra) -> MagicMock:
    """Mock Redis with hmget returning state + counter fields."""
    fields = {
        "state": state, "retry_count": "0",
        "ci_status": "", "ci_build_retry_count": "0",
        **extra,
    }
    mock = MagicMock()
    # Decision L: _read_context uses HMGET for atomic snapshot
    mock.hmget.side_effect = lambda _key, *flds: [fields.get(f) for f in flds]
    mock.eval.return_value = 1  # CAS succeeds by default
    mock.xlen.return_value = 0
    return mock


def _mock_store() -> MagicMock:
    return MagicMock(spec=EventStore)


def _mock_syncer() -> MagicMock:
    return MagicMock(spec=LabelSyncer)


# ---------------------------------------------------------------------------
# Happy path — W1 success (in_progress → testing)
# ---------------------------------------------------------------------------


def test_success_returns_transition_result(engine):
    redis = _mock_redis("in_progress")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result is not None
    assert result.next_state == "testing"
    assert result.action == "DispatchWorker2"


def test_cas_called_with_correct_args(engine):
    redis = _mock_redis("in_progress")
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    args = redis.eval.call_args[0]
    assert args[0] == _CAS_SCRIPT
    assert args[1] == 1
    assert args[2] == _HASH_KEY
    assert args[3] == "in_progress"
    assert args[4] == "testing"
    assert args[5]  # ts — non-empty timestamp string


def test_event_appended_to_stream(engine):
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    store.append.assert_called_once()
    event = store.append.call_args[0][1]
    assert event["event_type"] == "WorkerCompleted"
    assert event["state"] == "testing"
    assert event["entity_id"] == _STORY


def test_stream_key_is_story_scoped(engine):
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert store.append.call_args[0][0] == _STREAM_KEY


def test_hash_last_action_ts_written(engine):
    redis = _mock_redis("in_progress")
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    mapping = redis.hset.call_args[1]["mapping"]
    assert "last_action_ts" in mapping


# ---------------------------------------------------------------------------
# CAS failure — returns None, no side effects
# ---------------------------------------------------------------------------


def test_cas_failure_returns_none(engine):
    redis = _mock_redis("in_progress")
    redis.eval.return_value = 0
    store = _mock_store()
    result = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result is None
    store.append.assert_not_called()


def test_cas_failure_skips_hash_write(engine):
    redis = _mock_redis("in_progress")
    redis.eval.return_value = 0
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    redis.hset.assert_not_called()


# ---------------------------------------------------------------------------
# No hash — returns None
# ---------------------------------------------------------------------------


def test_no_hash_returns_none(engine):
    redis = MagicMock()
    redis.hmget.return_value = [None, None, None, None]
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert result is None


# ---------------------------------------------------------------------------
# No-op — same state + NoOp action skips CAS and stream
# ---------------------------------------------------------------------------


def test_noop_skips_cas_and_stream(engine):
    redis = _mock_redis("verified")
    store = _mock_store()
    result = execute_transition(
        redis, store, _STORY, "SomeEvent",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert result is not None
    assert result.action == "NoOp"
    assert result.next_state == "verified"
    redis.eval.assert_not_called()
    store.append.assert_not_called()


# ---------------------------------------------------------------------------
# Extra fields — written to hash and included in event
# ---------------------------------------------------------------------------


def test_extra_fields_written_to_hash(engine):
    redis = _mock_redis("in_progress")
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True}, extra_fields={"mr_iid": "42"},
    )
    mapping = redis.hset.call_args[1]["mapping"]
    assert mapping["mr_iid"] == "42"


def test_extra_fields_included_in_event(engine):
    redis = _mock_redis("in_progress")
    store = _mock_store()
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True}, extra_fields={"mr_iid": "42"},
    )
    event = store.append.call_args[0][1]
    assert event["mr_iid"] == "42"


# ---------------------------------------------------------------------------
# Label sync — called on success, failure non-fatal
# ---------------------------------------------------------------------------


def test_label_syncer_called_on_success(engine):
    redis = _mock_redis("in_progress")
    syncer = _mock_syncer()
    execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True}, label_syncer=syncer,
    )
    syncer.sync.assert_called_once_with(_STORY, "in_progress", "testing")


def test_label_sync_failure_does_not_break_transition(engine):
    redis = _mock_redis("in_progress")
    syncer = _mock_syncer()
    syncer.sync.side_effect = ConnectionError("GitLab down")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True}, label_syncer=syncer,
    )
    assert result is not None
    assert result.next_state == "testing"


def test_no_syncer_skips_label_projection(engine):
    redis = _mock_redis("in_progress")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result is not None


# ---------------------------------------------------------------------------
# Counter increments — ReEnqueue and RetriggerCI
# ---------------------------------------------------------------------------


def test_reenqueue_increments_retry_count(engine):
    """manager_triage + pass_ → (blocked, ReEnqueue)."""
    redis = _mock_redis("manager_triage")
    result = execute_transition(
        redis, _mock_store(), _STORY, "TriageResolved",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result is not None
    assert result.action == "ReEnqueue"
    redis.hincrby.assert_any_call(_HASH_KEY, "retry_count", 1)


def test_retrigger_ci_increments_ci_build_retry_count(engine):
    """merged + ImageBuildFailed → (merged, RetriggerCI)."""
    redis = _mock_redis("merged")
    result = execute_transition(
        redis, _mock_store(), _STORY, "ImageBuildFailed",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert result is not None
    assert result.action == "RetriggerCI"
    redis.hincrby.assert_any_call(_HASH_KEY, "ci_build_retry_count", 1)


# ---------------------------------------------------------------------------
# Idempotency — second call returns None (CAS blocks)
# ---------------------------------------------------------------------------


def test_idempotent_second_call_returns_none(engine):
    """Simulate: first call CAS succeeds, second call CAS fails."""
    redis = _mock_redis("in_progress")
    store = _mock_store()
    result1 = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result1 is not None

    # Second call: CAS fails because state already moved
    redis.eval.return_value = 0
    result2 = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result2 is None


# ---------------------------------------------------------------------------
# Same-state transitions (e.g. DLQ ReEnqueue) — CAS still runs
# ---------------------------------------------------------------------------


def test_same_state_non_noop_runs_cas(engine):
    """DLQ rule_match → (current_state, ReEnqueue) — CAS runs, counter increments."""
    redis = _mock_redis("in_progress")
    store = _mock_store()
    result = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"rule_match": "DLQ"},
    )
    assert result is not None
    assert result.action == "ReEnqueue"
    assert result.next_state == "in_progress"
    redis.eval.assert_called_once()
    store.append.assert_called_once()


# ---------------------------------------------------------------------------
# Event version — uses current xlen as expected_version
# ---------------------------------------------------------------------------


def test_event_store_receives_correct_version(engine):
    redis = _mock_redis("in_progress")
    redis.xlen.return_value = 7
    store = _mock_store()
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert store.append.call_args[1]["expected_version"] == 7


# ---------------------------------------------------------------------------
# Multiple transition paths
# ---------------------------------------------------------------------------


def test_w2_approved_transitions_to_verified(engine):
    """testing + pass_ + ci_status=success → verified."""
    redis = _mock_redis("testing", ci_status="success")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerApproved",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert result is not None
    assert result.next_state == "verified"
    assert result.action == "PushAndMerge"


def test_w2_rejected_transitions_to_changes_needed(engine):
    """testing + !pass_ → changes_needed."""
    redis = _mock_redis("testing")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerRejected",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": False},
    )
    assert result is not None
    assert result.next_state == "changes_needed"


def test_merge_completed_transitions_to_merged(engine):
    """verified + MergeCompleted → merged."""
    redis = _mock_redis("verified")
    result = execute_transition(
        redis, _mock_store(), _STORY, "MergeCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert result is not None
    assert result.next_state == "merged"
