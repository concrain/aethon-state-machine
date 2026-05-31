"""Dispatcher: reads events from a consumer group and runs the engine transition."""

from typing import Any

from aethon_rule_registry import RuleRegistry
from aethon_rule_registry.models import RuleAction as RegistryRuleAction

from aethon_state_machine.engine import StateMachineEngine, TransitionResult
from aethon_state_machine.event_store import EventStore


def _read_int(redis_client: Any, hash_key: str, field: str) -> int:
    raw = redis_client.hget(hash_key, field)
    return int(raw) if raw is not None else 0


def _read_str(redis_client: Any, hash_key: str, field: str) -> str:
    raw = redis_client.hget(hash_key, field)
    if raw is None:
        return ""
    return raw.decode() if isinstance(raw, bytes) else str(raw)


class CommandDispatcher:
    """Reads events from a Redis Stream and returns TransitionResults.

    The dispatcher is intentionally pure: it returns actions for the caller
    to execute — it never submits actions itself.
    """

    def __init__(
        self,
        redis_client: Any,
        event_store: EventStore,
        engine: StateMachineEngine,
        hash_prefix: str,
        consumer_group: str = "cg:dispatcher",
        consumer_name: str = "dispatcher-worker",
        registry: RuleRegistry | None = None,
    ) -> None:
        self._redis = redis_client
        self._store = event_store
        self._engine = engine
        self._hash_prefix = hash_prefix
        self._group = consumer_group
        self._consumer = consumer_name
        self._registry = registry

    def _resolve_rule_match(self, event: dict) -> str | None:
        if self._registry is None:
            return None
        reason_code = str(event.get("reason_code", ""))
        details = str(event.get("details", ""))
        match = self._registry.match(reason_code, details)
        if match is not None:
            return match.action.value
        return None

    def dispatch(self, entity_id: str, event: dict) -> TransitionResult:
        """Run engine transition on the event; return TransitionResult."""
        hash_key = f"{self._hash_prefix}{entity_id}"
        current_state = str(event["state"])
        pass_ = str(event.get("pass", "false")).lower() == "true"
        retry_count = _read_int(self._redis, hash_key, "retry_count")
        ci_status = _read_str(self._redis, hash_key, "ci_status")
        ci_build_retry_count = _read_int(self._redis, hash_key, "ci_build_retry_count")

        context: dict[str, Any] = {
            "pass": pass_,
            "retry_count": retry_count,
            "ci_status": ci_status,
            "ci_build_retry_count": ci_build_retry_count,
        }
        rule_match = self._resolve_rule_match(event)
        if rule_match is not None:
            context["rule_match"] = rule_match

        return self._engine.transition(current_state, event.get("type", ""), context)

    def run_once(
        self, stream_key: str, entity_id: str
    ) -> list[TransitionResult]:
        """Process one batch from the consumer group."""
        self._store.create_group(stream_key, self._group)
        events = self._store.read_group(
            stream_key, self._group, self._consumer
        )
        results = []
        for event in events:
            result = self.dispatch(entity_id, event)
            results.append(result)
            self._store.ack(stream_key, self._group, event["_id"])
        return results
