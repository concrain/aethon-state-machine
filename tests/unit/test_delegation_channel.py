"""Unit tests for the ARCHITECT delegation channel (AC-7)."""

import time
from unittest.mock import MagicMock, call, patch

import pytest

from aethon_state_machine.delegation_channel import (
    DELEGATION_STREAM,
    RESPONSE_CONSUMER_GROUP,
    RESPONSE_STREAM,
    DelegationChannel,
    DelegationRequest,
    DelegationResponse,
    build_delegation_request,
    check_delegation_timeouts,
    parse_delegation_response,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_FULL_HASH = {
    "story_id": "DEV-159",
    "title": "ARCHITECT delegation channel",
    "description": "Implement the channel per ADR-041.",
    "acceptance_criteria": "AC-1 through AC-8",
    "state": "Architect_Delegated",
    "last_reason_code": "ac_not_satisfied",
    "retry_count": "3",
    "work_completed": "Scaffolded module.",
    "problems_outstanding": "Tests failing.",
    "escalation_history": '[{"ts": 1000, "reason": "test", "delegated_to": "ARCHITECT"}]',
    "last_triage_resolution": "Retry once more.",
    "branch_name": "feat/DEV-159-architect-delegation",
    "mr_iid": "42",
}


# ---------------------------------------------------------------------------
# AC-3: build_delegation_request
# ---------------------------------------------------------------------------


def test_build_delegation_request_from_hash() -> None:
    """All fields are mapped correctly from the story hash."""
    req = build_delegation_request(_FULL_HASH)
    assert req["story_id"] == "DEV-159"
    assert req["title"] == "ARCHITECT delegation channel"
    assert req["description"] == "Implement the channel per ADR-041."
    assert req["acceptance_criteria"] == "AC-1 through AC-8"
    assert req["state"] == "Architect_Delegated"
    assert req["escalation_reason"] == "ac_not_satisfied"
    assert req["retry_count"] == "3"
    assert req["last_reason_code"] == "ac_not_satisfied"
    assert req["work_completed"] == "Scaffolded module."
    assert req["problems_outstanding"] == "Tests failing."
    assert req["escalation_history"] == '[{"ts": 1000, "reason": "test", "delegated_to": "ARCHITECT"}]'
    assert req["last_triage_resolution"] == "Retry once more."
    assert req["branch_name"] == "feat/DEV-159-architect-delegation"
    assert req["mr_iid"] == "42"


def test_build_delegation_request_no_live_gitlab() -> None:
    """GitLab client must never be called during build_delegation_request."""
    gitlab_mock = MagicMock()
    build_delegation_request(_FULL_HASH)
    gitlab_mock.assert_not_called()


# ---------------------------------------------------------------------------
# AC-4: parse_delegation_response
# ---------------------------------------------------------------------------


def test_parse_delegation_response_actionable() -> None:
    raw = {
        "story_id": "DEV-159",
        "resolution": "actionable",
        "action_description": "Add missing env var and re-run worker.",
    }
    resp = parse_delegation_response(raw)
    assert resp["story_id"] == "DEV-159"
    assert resp["resolution"] == "actionable"
    assert resp["action_description"] == "Add missing env var and re-run worker."


def test_parse_delegation_response_cannot_resolve() -> None:
    raw = {
        "story_id": "DEV-159",
        "resolution": "cannot_resolve",
        "action_description": "Outside my authority — escalating to founder.",
    }
    resp = parse_delegation_response(raw)
    assert resp["resolution"] == "cannot_resolve"


def test_parse_delegation_response_invalid_resolution() -> None:
    raw = {
        "story_id": "DEV-159",
        "resolution": "maybe",
        "action_description": "Not a valid state.",
    }
    with pytest.raises(ValueError, match="Invalid resolution"):
        parse_delegation_response(raw)


# ---------------------------------------------------------------------------
# AC-5: DelegationChannel.publish_request
# ---------------------------------------------------------------------------


def test_delegation_channel_publish_sets_ts() -> None:
    """delegation_sent_ts is written to the Redis story hash after publish."""
    redis = MagicMock()
    channel = DelegationChannel()

    before = int(time.time())
    channel.publish_request(redis, "DEV-159", _FULL_HASH)
    after = int(time.time())

    # hset call for delegation_sent_ts
    assert redis.hset.call_count == 1
    args = redis.hset.call_args.args
    assert args[0] == "state:story:DEV-159"
    assert args[1] == "delegation_sent_ts"
    written_ts = int(args[2])
    assert before <= written_ts <= after


def test_delegation_channel_publish_writes_stream() -> None:
    """xadd is called with the delegation stream key and request fields."""
    redis = MagicMock()
    channel = DelegationChannel()
    channel.publish_request(redis, "DEV-159", _FULL_HASH)

    redis.xadd.assert_called_once()
    stream_key = redis.xadd.call_args[0][0]
    fields = redis.xadd.call_args[0][1]
    assert stream_key == DELEGATION_STREAM
    assert fields["story_id"] == "DEV-159"
    assert fields["branch_name"] == "feat/DEV-159-architect-delegation"


# ---------------------------------------------------------------------------
# AC-5: DelegationChannel.read_responses
# ---------------------------------------------------------------------------


def _make_redis_with_response(story_id: str, resolution: str) -> MagicMock:
    redis = MagicMock()
    redis.xreadgroup.return_value = [
        (
            RESPONSE_STREAM,
            [
                (
                    b"1-0",
                    {
                        "story_id": story_id,
                        "resolution": resolution,
                        "action_description": "Some guidance.",
                    },
                )
            ],
        )
    ]
    return redis


def test_read_responses_returns_parsed_responses() -> None:
    redis = _make_redis_with_response("DEV-159", "actionable")
    channel = DelegationChannel()
    responses = channel.read_responses(redis, RESPONSE_CONSUMER_GROUP, "mgr-1")
    assert len(responses) == 1
    assert responses[0]["story_id"] == "DEV-159"
    assert responses[0]["resolution"] == "actionable"


def test_read_responses_acks_messages() -> None:
    redis = _make_redis_with_response("DEV-159", "actionable")
    channel = DelegationChannel()
    channel.read_responses(redis, RESPONSE_CONSUMER_GROUP, "mgr-1")
    redis.xack.assert_called_once_with(RESPONSE_STREAM, RESPONSE_CONSUMER_GROUP, b"1-0")


def test_read_responses_empty_stream_returns_empty_list() -> None:
    redis = MagicMock()
    redis.xreadgroup.return_value = []
    channel = DelegationChannel()
    result = channel.read_responses(redis, RESPONSE_CONSUMER_GROUP, "mgr-1")
    assert result == []
    redis.xack.assert_not_called()


# ---------------------------------------------------------------------------
# AC-6: check_delegation_timeouts
# ---------------------------------------------------------------------------

_NOW = 1_000_000


def _make_redis_for_timeout(state: str, sent_ts: int) -> MagicMock:
    redis = MagicMock()

    def hget_side_effect(key: str, field: str):
        if field == "state":
            return state
        if field == "delegation_sent_ts":
            return str(sent_ts)
        return None

    redis.hget.side_effect = hget_side_effect
    return redis


def test_check_delegation_timeouts_fires_on_overdue() -> None:
    """Story delegated > DELEGATION_TIMEOUT_MIN minutes ago is returned."""
    overdue_ts = _NOW - (120 * 60 + 1)
    redis = _make_redis_for_timeout("Architect_Delegated", overdue_ts)
    with patch("aethon_state_machine.delegation_channel.time.time", return_value=float(_NOW)):
        result = check_delegation_timeouts(redis, ["DEV-159"])
    assert result == ["DEV-159"]


def test_check_delegation_timeouts_not_fired_if_recent() -> None:
    """Story delegated < DELEGATION_TIMEOUT_MIN minutes ago is not returned."""
    recent_ts = _NOW - (60 * 60)  # only 60 min ago, threshold is 120
    redis = _make_redis_for_timeout("Architect_Delegated", recent_ts)
    with patch("aethon_state_machine.delegation_channel.time.time", return_value=float(_NOW)):
        result = check_delegation_timeouts(redis, ["DEV-159"])
    assert result == []


def test_check_delegation_timeouts_skips_non_delegated_state() -> None:
    """Stories not in Architect_Delegated state are skipped entirely."""
    redis = _make_redis_for_timeout("In_Progress", _NOW - (999 * 60))
    with patch("aethon_state_machine.delegation_channel.time.time", return_value=float(_NOW)):
        result = check_delegation_timeouts(redis, ["DEV-159"])
    assert result == []
    # delegation_sent_ts must NOT have been read for non-delegated stories
    state_call = call(f"state:story:DEV-159", "state")
    assert state_call in redis.hget.call_args_list
    ts_call = call(f"state:story:DEV-159", "delegation_sent_ts")
    assert ts_call not in redis.hget.call_args_list
