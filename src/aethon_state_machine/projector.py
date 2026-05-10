"""Projector: applies events from cg:projector to the Redis state hash."""

from typing import Any

from aethon_state_machine.deploy_targets import DeployTargetsRegistry, compute_merged_fields
from aethon_state_machine.event_store import EventStore
from aethon_state_machine.label_syncer import GitLabLabelSyncer
from aethon_state_machine.story_hash import validate_fields

_PROJECTOR_GROUP = "cg:projector"
_PROJECTOR_CONSUMER = "projector-worker"

# Fields in each event that map directly to the state hash (AC-6: must be
# a subset of StoryHash DECLARED_FIELDS — validate_fields() enforces this).
_DIRECT_FIELDS = (
    "state",
    "version",
    "last_action_ts",
    "retry_count",
    "pass",            # WorkerVerdict outcome; "pass" is the Redis key name
    "last_reason_code",
    "work_completed",       # AC-9: WorkerVerdict evidence block
    "problems_outstanding", # AC-9: WorkerVerdict evidence block
    "graphify_ref",         # AC-9: WorkerVerdict evidence block
    "branch_name",
    "mr_iid",
    "ci_status",  # AC-8: CIPipelineCompleted/Failed projection (DEV-169)
)

# event_type values that map to ci_status values (AC-8, DEV-169)
_CI_EVENT_STATUS: dict[str, str] = {
    "CIPipelineCompleted": "success",
    "CIPipelineFailed": "failed",
}

# Image build event handlers (AC-6/AC-7, DEV-174)
_IMAGE_BUILD_EVENTS = frozenset({"ImageBuildCompleted", "ImageBuildFailed"})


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
        registry: DeployTargetsRegistry | None = None,
    ) -> None:
        self._redis = redis_client
        self._store = event_store
        self._syncer = syncer
        self._registry = registry

    def _apply_worker_verdict_malformed(self, hash_key: str) -> None:
        """Mark story as malformed verdict — sets pass=false and last_reason_code."""
        self._redis.hset(hash_key, mapping={
            "pass": "false",
            "last_reason_code": "malformed_verdict",
        })

    def _apply_ci_event(self, hash_key: str, event_type: str) -> None:
        """Project a CIPipeline* event to ci_status field (AC-8)."""
        self._redis.hset(hash_key, mapping={"ci_status": _CI_EVENT_STATUS[event_type]})

    def _apply_image_build(self, hash_key: str, event_type: str, event: dict) -> None:
        """Project ImageBuild* events to image_sha / image_status fields (DEV-174)."""
        if event_type == "ImageBuildCompleted":
            self._redis.hset(hash_key, mapping={
                "image_sha": str(event.get("image_sha", "")),
                "image_status": "success",
                "last_action_ts": str(event.get("ts", "")),
            })
        else:
            self._redis.hset(hash_key, mapping={"image_status": "failed"})
            self._redis.hincrby(hash_key, "ci_build_retry_count", 1)

    def _apply_state_update(
        self, hash_key: str, story_id: str, event: dict, old_state: str | None
    ) -> None:
        """Apply direct-field updates, Merged compute, and label sync."""
        update = {k: event[k] for k in _DIRECT_FIELDS if k in event}
        if update:
            validate_fields(update)
            self._redis.hset(hash_key, mapping=update)
        new_state = event.get("state")
        if new_state == "Merged":
            merged = compute_merged_fields(self._redis, hash_key, self._registry)
            if merged:
                validate_fields(merged)
                self._redis.hset(hash_key, mapping=merged)
        if self._syncer is not None and new_state is not None:
            self._syncer.sync(story_id, old_state, str(new_state))

    def apply(self, story_id: str, event: dict) -> None:
        """Apply a single event to state:story:{story_id}.

        Dispatches to per-event-type helpers. Only known fields are written.
        WorkerVerdictMalformed sets pass=false + last_reason_code=malformed_verdict (AC-7).
        """
        hash_key = f"state:story:{story_id}"
        old_state_raw = self._redis.hget(hash_key, "state")
        old_state = old_state_raw.decode() if isinstance(old_state_raw, bytes) else old_state_raw
        event_type = event.get("event_type", "")
        if event_type == "WorkerVerdictMalformed":
            self._apply_worker_verdict_malformed(hash_key)
        elif event_type in _CI_EVENT_STATUS:
            self._apply_ci_event(hash_key, event_type)
        elif event_type in _IMAGE_BUILD_EVENTS:
            self._apply_image_build(hash_key, event_type, event)
        else:
            self._apply_state_update(hash_key, story_id, event, old_state)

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
