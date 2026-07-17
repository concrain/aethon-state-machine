"""Unit tests for QueueManager — sorted set, capacity gate, and promotion (AC-9)."""

from unittest.mock import MagicMock, call

from aethon_state_machine.queue_manager import (
    ACTIVE_THRESHOLD,
    PRIORITY_MULTIPLIER,
    QueueManager,
)

_STORY = "DEV-168"
_STORY_B = "DEV-169"
_TS = 100  # controlled small timestamp so scores stay within expected ranges

# Test fixture: pipeline priority ordering (matches canonical schema)
_PRIORITY = {
    "blocked": 7,
    "manager_triage": 6,
    "verified": 5,
    "testing": 4,
    "changes_needed": 3,
    "in_progress": 2,
    "backlog": 1,
}


def _make_qm(
    *,
    zcount: int = 0,
    backlog_member: str | None = None,
) -> tuple[QueueManager, MagicMock]:
    """Return (qm, mock_redis) with a controlled clock and optional Backlog entry."""
    redis = MagicMock()
    redis.zcount.return_value = zcount
    if backlog_member is not None:
        redis.zrevrangebyscore.return_value = [backlog_member.encode()]
    else:
        redis.zrevrangebyscore.return_value = []
    return QueueManager(redis, _PRIORITY, queue_key="entity:queue", _now=lambda: _TS), redis


def _score(state: str, ts: int) -> int:
    """Mirror the QueueManager score formula for test assertions."""
    return _PRIORITY.get(state, 1) * PRIORITY_MULTIPLIER + ts


# ---------------------------------------------------------------------------
# Score formula — AC-1, AC-2
# ---------------------------------------------------------------------------


def test_score_formula_backlog():
    assert _score("backlog", _TS) == _PRIORITY["backlog"] * PRIORITY_MULTIPLIER + _TS


def test_score_formula_in_progress():
    assert _score("in_progress", _TS) == _PRIORITY["in_progress"] * PRIORITY_MULTIPLIER + _TS


def test_backlog_score_below_active_threshold():
    """Core invariant: Backlog score must be < ACTIVE_THRESHOLD for any reasonable ts."""
    max_ts_year_2100 = 4_102_444_800  # ~year 2100 Unix timestamp
    assert _score("backlog", max_ts_year_2100) < ACTIVE_THRESHOLD


def test_in_progress_score_above_active_threshold_at_ts_zero():
    assert _score("in_progress", 0) >= ACTIVE_THRESHOLD


def test_state_priorities_ordered():
    """Higher-priority states must produce higher scores at the same timestamp."""
    ordered = ["backlog", "in_progress", "changes_needed", "testing",
               "verified", "manager_triage", "blocked"]
    scores = [_score(s, 0) for s in ordered]
    assert scores == sorted(scores)


def test_active_threshold_equals_in_progress_base():
    assert ACTIVE_THRESHOLD == _PRIORITY["in_progress"] * PRIORITY_MULTIPLIER


# ---------------------------------------------------------------------------
# enqueue — AC-3
# ---------------------------------------------------------------------------


def test_enqueue_non_terminal_calls_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "in_progress")
    expected_score = _score("in_progress", _TS)
    redis.zadd.assert_called_once_with("entity:queue", {_STORY: expected_score})


def test_enqueue_backlog_calls_zadd_with_backlog_score():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "backlog")
    expected_score = _score("backlog", _TS)
    redis.zadd.assert_called_once_with("entity:queue", {_STORY: expected_score})


def test_enqueue_all_non_terminal_states_call_zadd():
    non_terminal = ["backlog", "in_progress", "changes_needed", "testing",
                    "verified", "blocked", "manager_triage"]
    for state in non_terminal:
        qm, redis = _make_qm()
        qm.enqueue(_STORY, state)
        redis.zadd.assert_called_once()


# ---------------------------------------------------------------------------
# Terminal states → ZREM (AC-4)
# ---------------------------------------------------------------------------


def test_enqueue_closed_calls_zrem_not_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "closed")
    redis.zrem.assert_any_call("entity:queue", _STORY)
    redis.zadd.assert_not_called()


def test_enqueue_abandoned_calls_zrem_not_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "abandoned")
    redis.zrem.assert_any_call("entity:queue", _STORY)
    redis.zadd.assert_not_called()


def test_remove_calls_zrem():
    qm, redis = _make_qm()
    qm.remove(_STORY)
    redis.zrem.assert_called_once_with("entity:queue", _STORY)


# ---------------------------------------------------------------------------
# Capacity gate — AC-6
# ---------------------------------------------------------------------------


def test_capacity_available_returns_true_when_count_zero():
    qm, _ = _make_qm(zcount=0)
    assert qm.capacity_available() is True


def test_capacity_available_returns_false_when_count_one():
    qm, _ = _make_qm(zcount=1)
    assert qm.capacity_available() is False


def test_capacity_available_returns_false_when_count_above_one():
    qm, _ = _make_qm(zcount=3)
    assert qm.capacity_available() is False


def test_capacity_available_queries_correct_range():
    qm, redis = _make_qm()
    qm.capacity_available()
    redis.zcount.assert_called_once_with("entity:queue", ACTIVE_THRESHOLD, "+inf")


# ---------------------------------------------------------------------------
# dequeue_backlog — Backlog-bounded range, priority ordering (AC-5)
# ---------------------------------------------------------------------------


def test_dequeue_backlog_queries_bounded_range():
    """Must filter to [0, ACTIVE_THRESHOLD - 1] — not the full queue."""
    qm, redis = _make_qm(backlog_member=_STORY)
    qm.dequeue_backlog()
    redis.zrevrangebyscore.assert_called_once_with(
        "entity:queue", ACTIVE_THRESHOLD - 1, 0, start=0, num=1
    )


def test_dequeue_backlog_removes_popped_entry():
    qm, redis = _make_qm(backlog_member=_STORY)
    qm.dequeue_backlog()
    redis.zrem.assert_called_once_with("entity:queue", _STORY.encode())


def test_dequeue_backlog_returns_story_id():
    qm, _ = _make_qm(backlog_member=_STORY)
    assert qm.dequeue_backlog() == _STORY


def test_dequeue_backlog_returns_none_when_queue_empty():
    qm, _ = _make_qm()
    assert qm.dequeue_backlog() is None


def test_dequeue_backlog_decodes_bytes_member():
    qm, redis = _make_qm()
    redis.zrevrangebyscore.return_value = [b"DEV-200"]
    assert qm.dequeue_backlog() == "DEV-200"


# ---------------------------------------------------------------------------
# Promotion on capacity-freeing events — AC-5, AC-9
# ---------------------------------------------------------------------------


def test_promotion_fires_on_story_closed():
    """AC-9: promotion fires when terminal state (StoryClosed) is enqueued."""
    callback = MagicMock()
    qm, _ = _make_qm(zcount=0, backlog_member=_STORY_B)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "closed")
    callback.assert_called_once_with(_STORY_B)


def test_promotion_fires_on_story_abandoned():
    callback = MagicMock()
    qm, _ = _make_qm(zcount=0, backlog_member=_STORY_B)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "abandoned")
    callback.assert_called_once_with(_STORY_B)


def test_promotion_does_not_fire_on_non_terminal_state():
    """AC-9: promotion must NOT fire for non-terminal state transitions."""
    callback = MagicMock()
    qm, _ = _make_qm(zcount=0)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "in_progress")
    callback.assert_not_called()


def test_promotion_does_not_fire_when_capacity_full():
    """AC-6: when active_count >= 1, no promotion."""
    callback = MagicMock()
    qm, _ = _make_qm(zcount=1)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "closed")
    callback.assert_not_called()


def test_promotion_does_not_fire_when_backlog_empty():
    callback = MagicMock()
    qm, _ = _make_qm(zcount=0)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "closed")
    callback.assert_not_called()


def test_promotion_does_not_error_without_registered_callback():
    qm, _ = _make_qm(zcount=0, backlog_member=_STORY_B)
    qm.enqueue(_STORY, "closed")  # must not raise
