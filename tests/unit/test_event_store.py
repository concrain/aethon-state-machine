"""Unit tests for EventStore using a mock Redis client."""

import pytest
from unittest.mock import MagicMock, call

from aethon_state_machine.event_store import (
    EventStore,
    VersionMismatchError,
)

_STREAM = "stream:story:DEV-153"
_GLOBAL_STREAM = "stream:pipeline:events"
_GROUP = "cg:test_consumer"
_CONSUMER = "projector-worker"


def _make_store(eval_return: int | None = 4) -> tuple[EventStore, MagicMock]:
    """Return (store, mock_redis). eval_return is the Lua script result."""
    mock_redis = MagicMock()
    mock_redis.eval.return_value = eval_return
    return EventStore(mock_redis, global_stream=_GLOBAL_STREAM), mock_redis


def _make_store_version_mismatch(got: int, expected: int, key: str) -> tuple[EventStore, MagicMock]:
    """Return (store, mock_redis) where eval raises VERSION_MISMATCH."""
    mock_redis = MagicMock()
    from redis.exceptions import ResponseError
    mock_redis.eval.side_effect = ResponseError(
        f"VERSION_MISMATCH:{got}:{expected}:{key}"
    )
    return EventStore(mock_redis, global_stream=_GLOBAL_STREAM), mock_redis


# ---------------------------------------------------------------------------
# append — atomic Lua script (AC-1, Decision B)
# ---------------------------------------------------------------------------


def test_append_succeeds_when_version_matches():
    store, mock_redis = _make_store(eval_return=4)

    new_version = store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)

    mock_redis.eval.assert_called_once()
    call_args = mock_redis.eval.call_args
    # the script keys: stream_key, _GLOBAL_STREAM
    assert call_args[0][1] == 2  # numkeys
    assert call_args[0][2] == _STREAM
    assert call_args[0][3] == _GLOBAL_STREAM
    # ARGV: expected_version, then key/value pairs
    assert call_args[0][4] == "3"  # expected_version
    assert "type" in call_args[0]
    assert new_version == 4


def test_append_raises_on_version_mismatch():
    store, mock_redis = _make_store_version_mismatch(got=5, expected=3, key=_STREAM)

    with pytest.raises(VersionMismatchError):
        store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)


def test_append_at_version_zero_succeeds_on_empty_stream():
    store, mock_redis = _make_store(eval_return=1)

    new_version = store.append(_STREAM, {"type": "StoryOpened"}, expected_version=0)

    assert new_version == 1
    mock_redis.eval.assert_called_once()


def test_append_dual_write_uses_both_keys():
    """AC-1: Lua script receives both per-story and global stream as its two keys."""
    store, mock_redis = _make_store(eval_return=1)

    store.append(_STREAM, {"type": "StoryOpened"}, expected_version=0)

    call_args = mock_redis.eval.call_args[0]
    keys = [call_args[2], call_args[3]]
    assert _STREAM in keys
    assert _GLOBAL_STREAM in keys


def test_version_mismatch_error_message_contains_stream_key():
    store, _ = _make_store_version_mismatch(got=7, expected=2, key=_STREAM)

    with pytest.raises(VersionMismatchError, match=_STREAM):
        store.append(_STREAM, {"type": "test"}, expected_version=2)


# ---------------------------------------------------------------------------
# read_group
# ---------------------------------------------------------------------------


def test_read_group_returns_parsed_events():
    mock_redis = MagicMock()
    raw = [
        (_STREAM, [("1-0", {"type": "W1Done", "pass": "true"})])
    ]
    mock_redis.xreadgroup.return_value = raw
    store = EventStore(mock_redis)

    events = store.read_group(_STREAM, _GROUP, _CONSUMER, count=5)

    assert len(events) == 1
    assert events[0]["type"] == "W1Done"
    assert events[0]["_id"] == "1-0"


def test_read_group_returns_empty_list_when_no_messages():
    mock_redis = MagicMock()
    mock_redis.xreadgroup.return_value = []
    store = EventStore(mock_redis)

    events = store.read_group(_STREAM, _GROUP, _CONSUMER)

    assert events == []


def test_read_group_passes_count_to_xreadgroup():
    mock_redis = MagicMock()
    mock_redis.xreadgroup.return_value = []
    store = EventStore(mock_redis)

    store.read_group(_STREAM, _GROUP, _CONSUMER, count=42)

    mock_redis.xreadgroup.assert_called_once_with(
        _GROUP, _CONSUMER, {_STREAM: ">"}, count=42
    )


# ---------------------------------------------------------------------------
# create_group
# ---------------------------------------------------------------------------


def test_create_group_calls_xgroup_create():
    mock_redis = MagicMock()
    store = EventStore(mock_redis)

    store.create_group(_STREAM, _GROUP)

    mock_redis.xgroup_create.assert_called_once_with(
        _STREAM, _GROUP, id="0", mkstream=True
    )


def test_create_group_ignores_busygroup_error():
    mock_redis = MagicMock()
    mock_redis.xgroup_create.side_effect = Exception("BUSYGROUP Consumer Group name already exists")
    store = EventStore(mock_redis)

    # Should not raise
    store.create_group(_STREAM, _GROUP)


def test_create_group_reraises_other_errors():
    mock_redis = MagicMock()
    mock_redis.xgroup_create.side_effect = ConnectionError("Redis down")
    store = EventStore(mock_redis)

    with pytest.raises(ConnectionError):
        store.create_group(_STREAM, _GROUP)


# ---------------------------------------------------------------------------
# ack
# ---------------------------------------------------------------------------


def test_ack_calls_xack_with_message_ids():
    mock_redis = MagicMock()
    store = EventStore(mock_redis)

    store.ack(_STREAM, _GROUP, "1-0", "2-0")

    mock_redis.xack.assert_called_once_with(_STREAM, _GROUP, "1-0", "2-0")


def test_ack_with_no_ids_does_not_call_xack():
    mock_redis = MagicMock()
    store = EventStore(mock_redis)

    store.ack(_STREAM, _GROUP)

    mock_redis.xack.assert_not_called()
