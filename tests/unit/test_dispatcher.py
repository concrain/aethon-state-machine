"""Unit tests for CommandDispatcher retry_count Redis integration and rule registry wiring."""

from unittest.mock import MagicMock

import pytest

from aethon_rule_registry.models import RuleAction as RegistryRuleAction, RuleMatch
from aethon_state_machine.dispatcher import (
    CommandDispatcher,
    _increment_retry_count,
    _retry_count_from_redis,
)
from aethon_state_machine.transition import Action, State


# ---------------------------------------------------------------------------
# Helper: build a minimal dispatcher with mocked Redis and EventStore
# ---------------------------------------------------------------------------


def _make_dispatcher(hget_return: int = 0) -> tuple[CommandDispatcher, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = hget_return
    store = MagicMock()
    return CommandDispatcher(redis_client=redis, event_store=store), redis


# ---------------------------------------------------------------------------
# _retry_count_from_redis
# ---------------------------------------------------------------------------


def test_retry_count_from_redis_returns_int() -> None:
    redis = MagicMock()
    redis.hget.return_value = 2
    assert _retry_count_from_redis(redis, "DEV-155") == 2
    redis.hget.assert_called_once_with("state:story:DEV-155", "retry_count")


def test_retry_count_from_redis_absent_returns_zero() -> None:
    redis = MagicMock()
    redis.hget.return_value = None
    assert _retry_count_from_redis(redis, "DEV-155") == 0


# ---------------------------------------------------------------------------
# _increment_retry_count
# ---------------------------------------------------------------------------


def test_increment_retry_count_calls_hincrby() -> None:
    redis = MagicMock()
    _increment_retry_count(redis, "DEV-155")
    redis.hincrby.assert_called_once_with("state:story:DEV-155", "retry_count", 1)


# ---------------------------------------------------------------------------
# CommandDispatcher.dispatch — retry_count sourced from Redis
# ---------------------------------------------------------------------------


def test_dispatch_reads_retry_count_from_redis() -> None:
    """retry_count comes from Redis state hash, not from the event payload."""
    dispatcher, redis = _make_dispatcher(hget_return=0)
    event = {"state": "In_Progress", "pass": "true", "type": "Worker1Completed"}
    dispatcher.dispatch("DEV-155", event)
    # dispatcher now reads both retry_count and ci_status from Redis (DEV-169 AC-9)
    redis.hget.assert_any_call("state:story:DEV-155", "retry_count")


def test_dispatch_re_enqueue_increments_redis_counter() -> None:
    """ReEnqueue action triggers hincrby on the retry_count field."""
    dispatcher, redis = _make_dispatcher(hget_return=0)
    # Manager_Triage + pass=True → ReEnqueue
    event = {"state": "Manager_Triage", "pass": "true", "type": "TriageResolved"}
    result = dispatcher.dispatch("DEV-155", event)
    assert result.action == Action.ReEnqueue
    redis.hincrby.assert_called_once_with("state:story:DEV-155", "retry_count", 1)


def test_dispatch_no_re_enqueue_does_not_increment() -> None:
    """Non-ReEnqueue actions must not call hincrby."""
    dispatcher, redis = _make_dispatcher(hget_return=0)
    event = {"state": "In_Progress", "pass": "true", "type": "Worker1Completed"}
    result = dispatcher.dispatch("DEV-155", event)
    assert result.action == Action.DispatchWorker2
    redis.hincrby.assert_not_called()


# ---------------------------------------------------------------------------
# CommandDispatcher — rule registry wiring (AC-3)
# ---------------------------------------------------------------------------


def _make_dispatcher_with_registry(
    registry: MagicMock, hget_return: int = 0
) -> tuple[CommandDispatcher, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = hget_return
    store = MagicMock()
    return CommandDispatcher(redis_client=redis, event_store=store, registry=registry), redis


def test_registry_escalate_founder_short_circuits() -> None:
    """credit_balance reason_code → registry returns ESCALATE_FOUNDER → Founder_Escalated."""
    registry = MagicMock()
    registry.match.return_value = RuleMatch(
        action=RegistryRuleAction.ESCALATE_FOUNDER,
        retry_allowed=False,
        description="credit balance low",
    )
    dispatcher, _ = _make_dispatcher_with_registry(registry)
    event = {
        "state": "In_Progress",
        "pass": "false",
        "type": "Worker1Completed",
        "reason_code": "credit_balance_low",
        "details": "API quota exhausted",
    }
    result = dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("credit_balance_low", "API quota exhausted")
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


def test_registry_escalate_manager_passed_to_transition() -> None:
    """merge_conflict reason_code → registry returns ESCALATE_MANAGER → passed to transition."""
    registry = MagicMock()
    registry.match.return_value = RuleMatch(
        action=RegistryRuleAction.ESCALATE_MANAGER,
        retry_allowed=False,
        description="merge conflict detected",
    )
    dispatcher, _ = _make_dispatcher_with_registry(registry)
    event = {
        "state": "In_Progress",
        "pass": "false",
        "type": "Worker1Completed",
        "reason_code": "merge_conflict",
        "details": "conflict in src/main.py",
    }
    dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("merge_conflict", "conflict in src/main.py")


def test_registry_no_match_passes_none_to_transition() -> None:
    """Unknown reason_code → registry returns None → rule_match=None → state logic runs."""
    registry = MagicMock()
    registry.match.return_value = None
    dispatcher, _ = _make_dispatcher_with_registry(registry)
    event = {
        "state": "In_Progress",
        "pass": "true",
        "type": "Worker1Completed",
        "reason_code": "unknown",
        "details": "",
    }
    result = dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("unknown", "")
    # No rule match → state machine applies In_Progress + pass=True → DispatchWorker2
    assert result.action == Action.DispatchWorker2
