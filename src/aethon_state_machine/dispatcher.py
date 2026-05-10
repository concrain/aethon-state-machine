"""Dispatcher: reads events from cg:dispatcher and runs the transition function."""

from typing import Any

from aethon_rule_registry import RuleRegistry
from aethon_rule_registry.models import RuleAction as RegistryRuleAction

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)

_DISPATCHER_GROUP = "cg:dispatcher"
_DISPATCHER_CONSUMER = "dispatcher-worker"
_STATE_HASH_PREFIX = "state:story:"


def _to_sm_rule_action(registry_action: RegistryRuleAction) -> RuleAction:
    """Convert registry RuleAction to state-machine RuleAction (same enum values)."""
    return RuleAction(registry_action.value)


def _retry_count_from_redis(redis_client: Any, story_id: str) -> int:
    """Read retry_count from the story state hash; default 0 if absent."""
    raw = redis_client.hget(f"{_STATE_HASH_PREFIX}{story_id}", "retry_count")
    return int(raw) if raw is not None else 0


def _ci_status_from_redis(redis_client: Any, story_id: str) -> str:
    """Read ci_status from the story state hash; default empty string if absent."""
    raw = redis_client.hget(f"{_STATE_HASH_PREFIX}{story_id}", "ci_status")
    if raw is None:
        return ""
    return raw.decode() if isinstance(raw, bytes) else str(raw)


def _increment_retry_count(redis_client: Any, story_id: str) -> None:
    """Atomically increment retry_count in the story state hash."""
    redis_client.hincrby(f"{_STATE_HASH_PREFIX}{story_id}", "retry_count", 1)


def _ci_build_retry_count_from_redis(redis_client: Any, story_id: str) -> int:
    """Read ci_build_retry_count from the story state hash; default 0 if absent."""
    raw = redis_client.hget(f"{_STATE_HASH_PREFIX}{story_id}", "ci_build_retry_count")
    return int(raw) if raw is not None else 0


def _increment_ci_build_retry_count(redis_client: Any, story_id: str) -> None:
    """Atomically increment ci_build_retry_count in the story state hash."""
    redis_client.hincrby(f"{_STATE_HASH_PREFIX}{story_id}", "ci_build_retry_count", 1)


class CommandDispatcher:
    """Reads events from a Redis Stream and returns TransitionResults.

    The dispatcher is intentionally pure: it returns actions for the caller
    (orchestrator) to execute — it never submits actions itself.
    On ReEnqueue the dispatcher increments the Redis retry_count counter.
    """

    def __init__(
        self,
        redis_client: Any,
        event_store: EventStore,
        registry: RuleRegistry | None = None,
    ) -> None:
        self._redis = redis_client
        self._store = event_store
        self._registry = registry

    def dispatch(self, story_id: str, event: dict) -> TransitionResult:
        """Run transition() on the event and return the resulting TransitionResult.

        Reads retry_count from the Redis state hash, not from the event payload.
        Calls registry.match(reason_code, details) when a registry is wired in.
        Increments retry_count in Redis when the resulting action is ReEnqueue.
        """
        current_state = State(event["state"])
        pass_ = str(event.get("pass", "false")).lower() == "true"
        retry_count = _retry_count_from_redis(self._redis, story_id)
        ci_status = _ci_status_from_redis(self._redis, story_id)
        ci_build_retry_count = _ci_build_retry_count_from_redis(self._redis, story_id)
        event_type = event.get("type", "")

        rule_match: RuleAction | None = None
        if self._registry is not None:
            reason_code = str(event.get("reason_code", ""))
            details = str(event.get("details", ""))
            match = self._registry.match(reason_code, details)
            if match is not None:
                rule_match = _to_sm_rule_action(match.action)

        result = transition(
            current_state=current_state,
            event_type=event_type,
            pass_=pass_,
            retry_count=retry_count,
            rule_match=rule_match,
            ci_status=ci_status,
            ci_build_retry_count=ci_build_retry_count,
        )

        if result.action == Action.ReEnqueue:
            _increment_retry_count(self._redis, story_id)
        if result.action == Action.RetriggerCI:
            _increment_ci_build_retry_count(self._redis, story_id)

        return result

    def run_once(
        self, stream_key: str, story_id: str
    ) -> list[TransitionResult]:
        """Process one batch from cg:dispatcher.

        Creates the consumer group on first call (idempotent).
        Returns list of TransitionResults — one per event processed.
        """
        self._store.create_group(stream_key, _DISPATCHER_GROUP)
        events = self._store.read_group(
            stream_key, _DISPATCHER_GROUP, _DISPATCHER_CONSUMER
        )
        results = []
        for event in events:
            result = self.dispatch(story_id, event)
            results.append(result)
            self._store.ack(stream_key, _DISPATCHER_GROUP, event["_id"])
        return results
