"""Projector: applies events from a consumer group to a Redis state hash.

Generic event→hash copier. Copies direct_fields from each event to the hash.
Custom event handling (CI events, image builds, malformed verdicts) is injected
via the on_event hook — the projector does not know about specific event types.
"""

from collections.abc import Callable
from typing import Any

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.label_syncer import LabelSyncer

_PROJECTOR_GROUP = "cg:event_projector"
_PROJECTOR_CONSUMER = "projector-worker"

# Hook type: (redis_client, hash_key, event) -> bool
# Return True if the hook handled the event (skip direct-field copy).
# Return False to proceed with default direct-field copy.
EventHook = Callable[[Any, str, dict], bool]


class Projector:
    """Reads events from a Redis Stream and writes them to a state hash.

    Idempotent: replaying the same event produces the same hash state because
    HSET is a pure overwrite of named fields.

    direct_fields: field names to copy from events to the hash.
    on_event: optional hook called before direct-field copy. If it returns
      True, the event is considered handled and direct-field copy is skipped.
    """

    def __init__(
        self,
        redis_client: Any,
        event_store: EventStore,
        direct_fields: tuple[str, ...],
        hash_prefix: str,
        syncer: LabelSyncer | None = None,
        on_event: EventHook | None = None,
    ) -> None:
        self._redis = redis_client
        self._store = event_store
        self._direct_fields = direct_fields
        self._hash_prefix = hash_prefix
        self._syncer = syncer
        self._on_event = on_event

    def apply(self, entity_id: str, event: dict) -> None:
        """Apply a single event to the state hash."""
        hash_key = f"{self._hash_prefix}{entity_id}"
        old_state_raw = self._redis.hget(hash_key, "state")
        old_state = old_state_raw.decode() if isinstance(old_state_raw, bytes) else old_state_raw

        # Custom hook handles application-specific event types
        handled = False
        if self._on_event is not None:
            handled = self._on_event(self._redis, hash_key, event)

        # Default: copy direct fields from event to hash
        if not handled:
            update = {k: event[k] for k in self._direct_fields if k in event}
            if update:
                self._redis.hset(hash_key, mapping=update)

        # Label sync (if configured)
        new_state = event.get("state")
        if self._syncer is not None and new_state is not None:
            self._syncer.sync(entity_id, old_state, str(new_state))

    def run_once(self, stream_key: str, entity_id: str) -> int:
        """Process one batch of pending events from the consumer group."""
        self._store.create_group(stream_key, _PROJECTOR_GROUP)
        events = self._store.read_group(
            stream_key, _PROJECTOR_GROUP, _PROJECTOR_CONSUMER
        )
        for event in events:
            self.apply(entity_id, event)
            self._store.ack(stream_key, _PROJECTOR_GROUP, event["_id"])
        return len(events)
