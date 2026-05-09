"""Unit tests for QueueManager — sorted set, capacity gate, and promotion (AC-9)."""

from unittest.mock import MagicMock, call

from aethon_state_machine.queue_manager import (
    ACTIVE_THRESHOLD,
    PRIORITY_MULTIPLIER,
    STATE_PRIORITY,
    QueueManager,
    _score,
)

_STORY = "DEV-168"
_STORY_B = "DEV-169"
_TS = 100  # controlled small timestamp so scores stay within expected ranges


def _make_qm(*, zcount: int = 0, zpopmax_result: list | None = None) -> tuple[QueueManager, MagicMock]:
    redis = MagicMock()
    redis.zcount.return_value = zcount
    redis.zpopmax.return_value = zpopmax_result or []
    qm = QueueManager(redis, _now=lambda: _TS)
    return qm, redis


# ---------------------------------------------------------------------------
# Score formula — AC-1, AC-2
# ---------------------------------------------------------------------------


def test_score_formula_backlog():
    assert _score("Backlog", _TS) == STATE_PRIORITY["Backlog"] * PRIORITY_MULTIPLIER + _TS


def test_score_formula_in_progress():
    expected = STATE_PRIORITY["In_Progress"] * PRIORITY_MULTIPLIER + _TS
    assert _score("In_Progress", _TS) == expected
    assert expected >= ACTIVE_THRESHOLD + _TS


def test_state_priorities_ordered():
    """Higher-priority states must have higher scores."""
    ordered = ["Backlog", "In_Progress", "Changes_Needed", "Testing", "Verified", "Manager_Triage", "Blocked"]
    scores = [_score(s, 0) for s in ordered]
    assert scores == sorted(scores)


def test_active_threshold_is_in_progress_base():
    assert ACTIVE_THRESHOLD == STATE_PRIORITY["In_Progress"] * PRIORITY_MULTIPLIER


# ---------------------------------------------------------------------------
# enqueue — AC-3
# ---------------------------------------------------------------------------


def test_enqueue_non_terminal_calls_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "In_Progress")
    expected_score = _score("In_Progress", _TS)
    redis.zadd.assert_called_once_with("story:queue", {_STORY: expected_score})


def test_enqueue_backlog_calls_zadd_with_backlog_score():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "Backlog")
    expected_score = _score("Backlog", _TS)
    redis.zadd.assert_called_once_with("story:queue", {_STORY: expected_score})


def test_enqueue_all_non_terminal_states_call_zadd():
    non_terminal = ["Backlog", "In_Progress", "Changes_Needed", "Testing",
                    "Verified", "Blocked", "Manager_Triage"]
    for state in non_terminal:
        qm, redis = _make_qm()
        qm.enqueue(_STORY, state)
        redis.zadd.assert_called_once()


# ---------------------------------------------------------------------------
# Terminal states → ZREM (AC-4)
# ---------------------------------------------------------------------------


def test_enqueue_closed_calls_zrem_not_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "Closed")
    redis.zrem.assert_called_once_with("story:queue", _STORY)
    redis.zadd.assert_not_called()


def test_enqueue_abandoned_calls_zrem_not_zadd():
    qm, redis = _make_qm()
    qm.enqueue(_STORY, "Abandoned")
    redis.zrem.assert_called_once_with("story:queue", _STORY)
    redis.zadd.assert_not_called()


def test_remove_calls_zrem():
    qm, redis = _make_qm()
    qm.remove(_STORY)
    redis.zrem.assert_called_once_with("story:queue", _STORY)


# ---------------------------------------------------------------------------
# Capacity gate — AC-6
# ---------------------------------------------------------------------------


def test_capacity_available_returns_true_when_count_zero():
    qm, redis = _make_qm(zcount=0)
    assert qm.capacity_available() is True


def test_capacity_available_returns_false_when_count_one():
    qm, redis = _make_qm(zcount=1)
    assert qm.capacity_available() is False


def test_capacity_available_returns_false_when_count_above_one():
    qm, redis = _make_qm(zcount=3)
    assert qm.capacity_available() is False


def test_capacity_available_queries_correct_range():
    qm, redis = _make_qm()
    qm.capacity_available()
    redis.zcount.assert_called_once_with("story:queue", ACTIVE_THRESHOLD, "+inf")


# ---------------------------------------------------------------------------
# dequeue_backlog — priority ordering
# ---------------------------------------------------------------------------


def test_dequeue_backlog_returns_story_id_from_zpopmax():
    qm, redis = _make_qm(zpopmax_result=[(_STORY.encode(), 1_000_000_100)])
    result = qm.dequeue_backlog()
    assert result == _STORY
    redis.zpopmax.assert_called_once_with("story:queue", count=1)


def test_dequeue_backlog_returns_none_when_queue_empty():
    qm, redis = _make_qm(zpopmax_result=[])
    assert qm.dequeue_backlog() is None


def test_dequeue_backlog_decodes_bytes_member():
    qm, redis = _make_qm(zpopmax_result=[(b"DEV-200", 1_000_000_100)])
    assert qm.dequeue_backlog() == "DEV-200"


def test_dequeue_backlog_handles_string_member():
    qm, redis = _make_qm(zpopmax_result=[("DEV-200", 1_000_000_100)])
    assert qm.dequeue_backlog() == "DEV-200"


# ---------------------------------------------------------------------------
# Promotion on capacity-freeing events — AC-5, AC-9
# ---------------------------------------------------------------------------


def test_promotion_fires_on_story_closed():
    """AC-9: promotion fires when terminal state is enqueued (StoryClosed)."""
    callback = MagicMock()
    qm, redis = _make_qm(zcount=0, zpopmax_result=[(_STORY_B.encode(), 1_000_000_100)])
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "Closed")
    callback.assert_called_once_with(_STORY_B)


def test_promotion_fires_on_story_abandoned():
    callback = MagicMock()
    qm, redis = _make_qm(zcount=0, zpopmax_result=[(_STORY_B.encode(), 1_000_000_100)])
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "Abandoned")
    callback.assert_called_once_with(_STORY_B)


def test_promotion_does_not_fire_on_non_terminal_state():
    """AC-9: promotion must NOT fire for non-terminal state transitions."""
    callback = MagicMock()
    qm, redis = _make_qm(zcount=0)
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "In_Progress")
    callback.assert_not_called()


def test_promotion_does_not_fire_when_capacity_full():
    """AC-6: when capacity is in use, no promotion fires."""
    callback = MagicMock()
    qm, redis = _make_qm(zcount=1, zpopmax_result=[])  # active_count=1 → gate blocked
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "Closed")
    callback.assert_not_called()


def test_promotion_does_not_fire_when_backlog_empty():
    """No callback when queue is empty after capacity freed."""
    callback = MagicMock()
    qm, redis = _make_qm(zcount=0, zpopmax_result=[])
    qm.on_capacity_freed(callback)
    qm.enqueue(_STORY, "Closed")
    callback.assert_not_called()


def test_promotion_does_not_fire_without_registered_callback():
    """on_capacity_freed not called → no error, no promotion."""
    qm, redis = _make_qm(zcount=0, zpopmax_result=[(_STORY_B.encode(), 1_000_000_100)])
    # No on_capacity_freed registered
    qm.enqueue(_STORY, "Closed")  # must not raise
