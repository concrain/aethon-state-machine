"""Unit tests for EventStore using a mock Redis client."""

import pytest
from unittest.mock import MagicMock, call

from aethon_state_machine.event_store import (
    GLOBAL_PIPELINE_STREAM,
    EventStore,
    VersionMismatchError,
)

_STREAM = "stream:story:DEV-153"
_GROUP = "cg:projector"
_CONSUMER = "projector-worker"


def _make_store_with_pipeline(xlen_value: int) -> tuple[EventStore, MagicMock, MagicMock]:
    """Return (store, mock_redis, mock_pipe)."""
    mock_redis = MagicMock()
    mock_redis.xlen.return_value = xlen_value
    mock_pipe = MagicMock()
    mock_redis.pipeline.return_value = mock_pipe
    return EventStore(mock_redis), mock_redis, mock_pipe


# ---------------------------------------------------------------------------
# append — dual-write via pipeline (AC-1)
# ---------------------------------------------------------------------------


def test_append_succeeds_when_version_matches():
    store, mock_redis, mock_pipe = _make_store_with_pipeline(3)

    new_version = store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)

    mock_redis.pipeline.assert_called_once()
    assert call(_STREAM, {"type": "Worker1Completed"}) in mock_pipe.xadd.call_args_list
    assert call(GLOBAL_PIPELINE_STREAM, {"type": "Worker1Completed"}) in mock_pipe.xadd.call_args_list
    mock_pipe.execute.assert_called_once()
    assert new_version == 4


def test_append_raises_on_version_mismatch():
    store, mock_redis, mock_pipe = _make_store_with_pipeline(5)

    with pytest.raises(VersionMismatchError):
        store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)

    mock_redis.pipeline.assert_not_called()


def test_append_at_version_zero_succeeds_on_empty_stream():
    store, mock_redis, mock_pipe = _make_store_with_pipeline(0)

    new_version = store.append(_STREAM, {"type": "StoryOpened"}, expected_version=0)

    assert new_version == 1
    assert mock_pipe.xadd.call_count == 2


def test_append_dual_write_includes_global_stream():
    """AC-1: every append fans out to GLOBAL_PIPELINE_STREAM."""
    store, _, mock_pipe = _make_store_with_pipeline(0)

    store.append(_STREAM, {"type": "StoryOpened"}, expected_version=0)

    streams_written = [c.args[0] for c in mock_pipe.xadd.call_args_list]
    assert GLOBAL_PIPELINE_STREAM in streams_written


def test_version_mismatch_error_message_contains_stream_key():
    mock_redis = MagicMock()
    mock_redis.xlen.return_value = 7
    store = EventStore(mock_redis)

    with pytest.raises(VersionMismatchError, match=_STREAM):
        store.append(_STREAM, {}, expected_version=2)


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
