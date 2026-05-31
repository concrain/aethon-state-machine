"""Unit tests for CommandDispatcher retry_count Redis integration and rule registry wiring."""

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from aethon_rule_registry.models import RuleAction as RegistryRuleAction, RuleMatch
from aethon_state_machine.dispatcher import CommandDispatcher
from aethon_state_machine.engine import StateMachineEngine, TransitionResult

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"
_HASH_PREFIX = "state:story:"


@pytest.fixture()
def engine() -> StateMachineEngine:
    return StateMachineEngine.from_file(_FIXTURE)


# ---------------------------------------------------------------------------
# Helper: build a minimal dispatcher with mocked Redis and EventStore
# ---------------------------------------------------------------------------


def _make_dispatcher(engine, hget_return: int = 0) -> tuple[CommandDispatcher, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = hget_return
    store = MagicMock()
    return CommandDispatcher(redis_client=redis, event_store=store, engine=engine, hash_prefix=_HASH_PREFIX), redis


# ---------------------------------------------------------------------------
# CommandDispatcher.dispatch — retry_count sourced from Redis
# ---------------------------------------------------------------------------


def test_dispatch_reads_retry_count_from_redis(engine) -> None:
    """retry_count comes from Redis state hash, not from the event payload."""
    dispatcher, redis = _make_dispatcher(engine, hget_return=0)
    event = {"state": "in_progress", "pass": "true", "type": "Worker1Completed"}
    dispatcher.dispatch("DEV-155", event)
    # dispatcher now reads both retry_count and ci_status from Redis (DEV-169 AC-9)
    redis.hget.assert_any_call("state:story:DEV-155", "retry_count")


def test_dispatch_re_enqueue_does_not_increment_counter(engine) -> None:
    """Decision K: Dispatcher never increments counters — Executor is single writer."""
    dispatcher, redis = _make_dispatcher(engine, hget_return=0)
    event = {"state": "manager_triage", "pass": "true", "type": "TriageResolved"}
    result = dispatcher.dispatch("DEV-155", event)
    assert result.action == "ReEnqueue"
    redis.hincrby.assert_not_called()


def test_dispatch_non_retry_does_not_increment(engine) -> None:
    """Non-retry actions also do not call hincrby (unchanged)."""
    dispatcher, redis = _make_dispatcher(engine, hget_return=0)
    event = {"state": "in_progress", "pass": "true", "type": "Worker1Completed"}
    result = dispatcher.dispatch("DEV-155", event)
    assert result.action == "DispatchWorker2"
    redis.hincrby.assert_not_called()


# ---------------------------------------------------------------------------
# CommandDispatcher — rule registry wiring (AC-3)
# ---------------------------------------------------------------------------


def _make_dispatcher_with_registry(
    engine, registry: MagicMock, hget_return: int = 0
) -> tuple[CommandDispatcher, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = hget_return
    store = MagicMock()
    return CommandDispatcher(redis_client=redis, event_store=store, engine=engine, hash_prefix=_HASH_PREFIX, registry=registry), redis


def test_registry_escalate_founder_short_circuits(engine) -> None:
    """credit_balance reason_code → registry returns ESCALATE_FOUNDER → Founder_Escalated."""
    registry = MagicMock()
    registry.match.return_value = RuleMatch(
        action=RegistryRuleAction.ESCALATE_FOUNDER,
        retry_allowed=False,
        description="credit balance low",
    )
    dispatcher, _ = _make_dispatcher_with_registry(engine, registry)
    event = {
        "state": "in_progress",
        "pass": "false",
        "type": "Worker1Completed",
        "reason_code": "credit_balance_low",
        "details": "API quota exhausted",
    }
    result = dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("credit_balance_low", "API quota exhausted")
    assert result.next_state == "founder_escalated"
    assert result.action == "Escalate"


def test_registry_escalate_manager_passed_to_transition(engine) -> None:
    """merge_conflict reason_code → registry returns ESCALATE_MANAGER → passed to transition."""
    registry = MagicMock()
    registry.match.return_value = RuleMatch(
        action=RegistryRuleAction.ESCALATE_MANAGER,
        retry_allowed=False,
        description="merge conflict detected",
    )
    dispatcher, _ = _make_dispatcher_with_registry(engine, registry)
    event = {
        "state": "in_progress",
        "pass": "false",
        "type": "Worker1Completed",
        "reason_code": "merge_conflict",
        "details": "conflict in src/main.py",
    }
    dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("merge_conflict", "conflict in src/main.py")


def test_registry_no_match_passes_none_to_transition(engine) -> None:
    """Unknown reason_code → registry returns None → rule_match=None → state logic runs."""
    registry = MagicMock()
    registry.match.return_value = None
    dispatcher, _ = _make_dispatcher_with_registry(engine, registry)
    event = {
        "state": "in_progress",
        "pass": "true",
        "type": "Worker1Completed",
        "reason_code": "unknown",
        "details": "",
    }
    result = dispatcher.dispatch("DEV-156", event)
    registry.match.assert_called_once_with("unknown", "")
    # No rule match → state machine applies In_Progress + pass=True → DispatchWorker2
    assert result.action == "DispatchWorker2"
