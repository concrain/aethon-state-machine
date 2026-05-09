"""Dispatcher: reads events from cg:dispatcher and runs the transition function."""

from typing import Any, Optional

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.transition import (
    RuleAction,
    State,
    TransitionResult,
    transition,
)

_DISPATCHER_GROUP = "cg:dispatcher"
_DISPATCHER_CONSUMER = "dispatcher-worker"


def _parse_rule_match(value: Optional[str]) -> Optional[RuleAction]:
    """Convert a raw string field to RuleAction, or None if absent/invalid."""
    if value is None:
        return None
    try:
        return RuleAction(value)
    except ValueError:
        return None


class CommandDispatcher:
    """Reads events from a Redis Stream and returns TransitionResults.

    The dispatcher is intentionally pure: it returns actions for the caller
    (orchestrator) to execute — it never submits actions itself.
    """

    def __init__(self, redis_client: Any, event_store: EventStore) -> None:
        self._redis = redis_client
        self._store = event_store

    def dispatch(self, story_id: str, event: dict) -> TransitionResult:
        """Run transition() on the event and return the resulting TransitionResult.

        Reads current_state from event['state'] and pass_ from event['pass'].
        """
        current_state = State(event["state"])
        pass_ = str(event.get("pass", "false")).lower() == "true"
        retry_count = int(event.get("retry_count", 0))
        event_type = event.get("type", "")
        rule_match = _parse_rule_match(event.get("rule_match"))

        return transition(
            current_state=current_state,
            event_type=event_type,
            pass_=pass_,
            retry_count=retry_count,
            rule_match=rule_match,
        )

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
