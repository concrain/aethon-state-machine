"""Race condition + idempotency tests — ADR-051 Amendment 001, Phase 5.

Proves execute_transition() correctness under:
- W1/W2 guard state visibility
- Double-delivery (CAS blocks second transition)
- Concurrent transitions (exactly one wins)
- Label projection failure (transition still committed)
- Full lifecycle traversal
"""

from pathlib import Path
from unittest.mock import MagicMock

from aethon_state_machine.engine import StateMachineEngine, TransitionResult
from aethon_state_machine.event_store import EventStore
from aethon_state_machine.executor import execute_transition
from aethon_state_machine.label_syncer import LabelSyncer

_STORY = "DEV-369"
_HASH_PREFIX = "state:story:"
_STREAM_PREFIX = "stream:story:"

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"
_CONTEXT_FIELDS = ("retry_count", "ci_status", "ci_build_retry_count")
_COUNTER_FIELDS = {"ReEnqueue": "retry_count", "RetriggerCI": "ci_build_retry_count"}

import pytest


@pytest.fixture()
def engine() -> StateMachineEngine:
    return StateMachineEngine.from_file(_FIXTURE)


def _mock_redis(state: str, **extra) -> MagicMock:
    """Mock Redis with HMGET for atomic snapshot and CAS support."""
    fields = {
        "state": state, "retry_count": "0",
        "ci_status": "", "ci_build_retry_count": "0",
        **extra,
    }
    mock = MagicMock()
    mock.hmget.side_effect = lambda _key, *flds: [fields.get(f) for f in flds]
    mock.eval.return_value = 1
    mock.xlen.return_value = 0
    return mock


def _mock_store() -> MagicMock:
    return MagicMock(spec=EventStore)


# ---------------------------------------------------------------------------
# W1 success → W2 guard sees correct state
# ---------------------------------------------------------------------------


def test_w1_success_state_is_testing_for_w2_guard(engine):
    """After W1 succeeds, CAS sets state to testing. W2 guard reads testing."""
    redis = _mock_redis("in_progress")
    result = execute_transition(
        redis, _mock_store(), _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )

    assert result is not None
    assert result.next_state == "testing"

    # CAS was called to set state to "testing"
    cas_args = redis.eval.call_args[0]
    assert cas_args[3] == "in_progress"  # expected current
    assert cas_args[4] == "testing"      # new state


# ---------------------------------------------------------------------------
# W2 success → merge guard sees correct state
# ---------------------------------------------------------------------------


def test_w2_success_state_is_verified_for_merge_guard(engine):
    """After W2 approves, CAS sets state to verified. Merge guard reads verified."""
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


def test_merge_completed_state_is_merged(engine):
    """After merge, CAS sets state to merged."""
    redis = _mock_redis("verified")
    result = execute_transition(
        redis, _mock_store(), _STORY, "MergeCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )

    assert result is not None
    assert result.next_state == "merged"


# ---------------------------------------------------------------------------
# Double-delivery → CAS blocks second transition
# ---------------------------------------------------------------------------


def test_double_delivery_second_call_blocked_by_cas(engine):
    """Simulates message redelivery: first CAS succeeds, second fails."""
    redis = _mock_redis("in_progress")
    store = _mock_store()

    r1 = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r1 is not None

    # Simulate: state already moved to "testing" by first call
    redis.eval.return_value = 0  # CAS fails — state no longer "in_progress"
    r2 = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r2 is None

    # Stream append only happened once (first call)
    assert store.append.call_count == 1


def test_double_block_second_call_blocked(engine):
    """Two block attempts on same story — only first succeeds."""
    redis = _mock_redis("in_progress")
    store = _mock_store()

    r1 = execute_transition(
        redis, store, _STORY, "StoryBlocked",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r1 is not None
    assert r1.next_state == "blocked"

    redis.eval.return_value = 0
    r2 = execute_transition(
        redis, store, _STORY, "StoryBlocked",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r2 is None


# ---------------------------------------------------------------------------
# Concurrent transitions → exactly one wins
# ---------------------------------------------------------------------------


def test_concurrent_w1_and_block_one_wins(engine):
    """W1 success and stall-block race on same story. CAS serializes."""
    redis = _mock_redis("in_progress")
    store = _mock_store()

    # W1 succeeds first
    r1 = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r1 is not None
    assert r1.next_state == "testing"

    # Block arrives late — CAS fails (state already moved to testing)
    redis.eval.return_value = 0
    r2 = execute_transition(
        redis, store, _STORY, "StoryBlocked",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r2 is None


def test_concurrent_w2_approve_and_timeout_one_wins(engine):
    """W2 approval and timeout race. CAS ensures exactly one wins."""
    redis = _mock_redis("testing", ci_status="success")
    store = _mock_store()

    # W2 approves first
    r1 = execute_transition(
        redis, store, _STORY, "WorkerApproved",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r1 is not None
    assert r1.next_state == "verified"

    # Timeout arrives late — CAS fails
    redis.eval.return_value = 0
    r2 = execute_transition(
        redis, store, _STORY, "WorkerTimedOut",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r2 is None


# ---------------------------------------------------------------------------
# Label projection failure → transition still committed
# ---------------------------------------------------------------------------


def test_label_failure_does_not_rollback_cas(engine):
    """Label sync raises but CAS already committed — state is correct."""
    redis = _mock_redis("in_progress")
    store = _mock_store()
    syncer = MagicMock(spec=LabelSyncer)
    syncer.sync.side_effect = ConnectionError("GitLab 502")

    result = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True}, label_syncer=syncer,
    )

    assert result is not None
    assert result.next_state == "testing"
    # CAS committed
    redis.eval.assert_called_once()
    # Stream event appended
    store.append.assert_called_once()
    # Syncer was called and failed — but transition still returned


def test_label_failure_on_block_still_commits(engine):
    """Block with label failure — state transitions to blocked anyway."""
    redis = _mock_redis("testing")
    store = _mock_store()
    syncer = MagicMock(spec=LabelSyncer)
    syncer.sync.side_effect = TimeoutError("label sync timeout")

    result = execute_transition(
        redis, store, _STORY, "StoryBlocked", label_syncer=syncer,
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )

    assert result is not None
    assert result.next_state == "blocked"


# ---------------------------------------------------------------------------
# Full lifecycle: backlog → ... → merged
# ---------------------------------------------------------------------------


def _lifecycle_redis():
    """Mock Redis that tracks state changes across CAS calls."""
    state = {"current": "backlog"}
    fields = {
        "retry_count": "0", "ci_status": "",
        "ci_build_retry_count": "0",
    }

    def hmget(_key, *flds):
        result = []
        for f in flds:
            if f == "state":
                result.append(state["current"])
            else:
                result.append(fields.get(f, ""))
        return result

    def cas_eval(_script, _numkeys, *args):
        # CAS script: numkeys=1, key, expected, new_state
        # EventStore append script: numkeys=2, key1, key2, version, ...
        if _numkeys == 1:
            _key, expected, new_state = args[0], args[1], args[2]
            if state["current"] == expected:
                state["current"] = new_state
                return 1
            return 0
        # EventStore Lua — just return version+1
        return int(args[2]) + 1

    def hset(_key_or_mapping=None, mapping=None, **kw):
        if mapping:
            fields.update(mapping)

    mock = MagicMock()
    mock.hmget.side_effect = hmget
    mock.eval.side_effect = cas_eval
    mock.hset.side_effect = hset
    mock.xlen.return_value = 0
    return mock, state


def test_full_lifecycle_backlog_to_merged(engine):
    """Walk a story through the full happy path lifecycle."""
    redis, state = _lifecycle_redis()
    store = _mock_store()

    # Backlog → In Progress
    r = execute_transition(
        redis, store, _STORY, "StoryPromoted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r is not None
    assert r.next_state == "in_progress"
    assert r.action == "DispatchWorker1"
    assert state["current"] == "in_progress"

    # In Progress → Testing (W1 success)
    r = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r.next_state == "testing"
    assert r.action == "DispatchWorker2"
    assert state["current"] == "testing"

    # Testing → Verified (W2 success + CI green)
    # Set ci_status in the mock
    redis.hset(None, mapping={"ci_status": "success"})
    r = execute_transition(
        redis, store, _STORY, "WorkerApproved",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r.next_state == "verified"
    assert r.action == "PushAndMerge"
    assert state["current"] == "verified"

    # Verified → Merged
    r = execute_transition(
        redis, store, _STORY, "MergeCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r.next_state == "merged"
    assert state["current"] == "merged"


def test_lifecycle_with_retry(engine):
    """Story fails W1, retries, then succeeds."""
    redis, state = _lifecycle_redis()
    store = _mock_store()

    # Promote
    execute_transition(
        redis, store, _STORY, "StoryPromoted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert state["current"] == "in_progress"

    # W1 fails — stays in_progress (retry)
    r = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": False},
    )
    assert r.next_state == "in_progress"
    assert r.action == "DispatchWorker1"
    assert state["current"] == "in_progress"

    # W1 succeeds on retry
    r = execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert r.next_state == "testing"
    assert state["current"] == "testing"


def test_lifecycle_block_and_unblock(engine):
    """Story gets blocked, then unblocked back to backlog."""
    redis, state = _lifecycle_redis()
    store = _mock_store()

    # Promote
    execute_transition(
        redis, store, _STORY, "StoryPromoted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert state["current"] == "in_progress"

    # Block (stall timeout)
    r = execute_transition(
        redis, store, _STORY, "StoryBlocked",
        extra_fields={"block_reason": "timeout"},
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r.next_state == "blocked"
    assert state["current"] == "blocked"

    # Unblock
    r = execute_transition(
        redis, store, _STORY, "StoryUnblocked",
        extra_fields={"block_reason": ""},
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r.next_state == "backlog"
    assert r.action == "ReEnqueue"
    assert state["current"] == "backlog"


def test_lifecycle_w2_timeout_blocks(engine):
    """W2 times out from testing → blocked."""
    redis, state = _lifecycle_redis()
    store = _mock_store()

    # Promote → W1 success → testing
    execute_transition(
        redis, store, _STORY, "StoryPromoted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    execute_transition(
        redis, store, _STORY, "WorkerCompleted",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        extra_context={"pass": True},
    )
    assert state["current"] == "testing"

    # W2 timeout
    r = execute_transition(
        redis, store, _STORY, "WorkerTimedOut",
        engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
        context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
    )
    assert r.next_state == "blocked"
    assert r.action == "Escalate"
    assert state["current"] == "blocked"
