"""Unit tests for EventStore using a mock Redis client."""

import pytest
from unittest.mock import MagicMock

from aethon_state_machine.event_store import EventStore, VersionMismatchError

_STREAM = "stream:story:DEV-153"
_GROUP = "cg:projector"
_CONSUMER = "projector-worker"


# ---------------------------------------------------------------------------
# append
# ---------------------------------------------------------------------------


def test_append_succeeds_when_version_matches():
    mock_redis = MagicMock()
    mock_redis.xlen.return_value = 3
    store = EventStore(mock_redis)

    new_version = store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)

    mock_redis.xadd.assert_called_once_with(_STREAM, {"type": "Worker1Completed"})
    assert new_version == 4


def test_append_raises_on_version_mismatch():
    mock_redis = MagicMock()
    mock_redis.xlen.return_value = 5
    store = EventStore(mock_redis)

    with pytest.raises(VersionMismatchError):
        store.append(_STREAM, {"type": "Worker1Completed"}, expected_version=3)

    mock_redis.xadd.assert_not_called()


def test_append_at_version_zero_succeeds_on_empty_stream():
    mock_redis = MagicMock()
    mock_redis.xlen.return_value = 0
    store = EventStore(mock_redis)

    new_version = store.append(_STREAM, {"type": "StoryOpened"}, expected_version=0)

    assert new_version == 1
    mock_redis.xadd.assert_called_once()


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
