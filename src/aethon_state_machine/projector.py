"""Projector: applies events from cg:projector to the Redis state hash."""

from typing import Any

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.label_syncer import GitLabLabelSyncer

_PROJECTOR_GROUP = "cg:projector"
_PROJECTOR_CONSUMER = "projector-worker"

# Fields in each event that map directly to the state hash
_DIRECT_FIELDS = (
    "state",
    "retry_count",
    "last_pass",
    "last_reason_code",
    "last_action_ts",
    "branch_name",
    "mr_iid",
)


class Projector:
    """Reads events from a Redis Stream and writes them to the story state hash.

    Idempotent: replaying the same event produces the same hash state because
    HSET is a pure overwrite of named fields.
    """

    def __init__(
        self,
        redis_client: Any,
        event_store: EventStore,
        syncer: GitLabLabelSyncer | None = None,
    ) -> None:
        self._redis = redis_client
        self._store = event_store
        self._syncer = syncer

    def apply(self, story_id: str, event: dict) -> None:
        """Apply a single event to state:story:{story_id}.

        Only known fields are written; unknown keys are ignored.
        After HSET, syncs the GitLab label when a syncer is wired in.
        """
        hash_key = f"state:story:{story_id}"
        old_state_raw = self._redis.hget(hash_key, "state")
        old_state = old_state_raw.decode() if isinstance(old_state_raw, bytes) else old_state_raw
        update = {k: event[k] for k in _DIRECT_FIELDS if k in event}
        if update:
            self._redis.hset(hash_key, mapping=update)
        new_state = event.get("state")
        if self._syncer is not None and new_state is not None:
            self._syncer.sync(story_id, old_state, str(new_state))

    def run_once(self, stream_key: str, story_id: str) -> int:
        """Process one batch of pending events from cg:projector.

        Creates the consumer group on first call (idempotent).
        Returns count of events processed.
        """
        self._store.create_group(stream_key, _PROJECTOR_GROUP)
        events = self._store.read_group(
            stream_key, _PROJECTOR_GROUP, _PROJECTOR_CONSUMER
        )
        for event in events:
            self.apply(story_id, event)
            self._store.ack(stream_key, _PROJECTOR_GROUP, event["_id"])
        return len(events)
