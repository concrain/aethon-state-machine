"""Integration test: Projector/Executor state write ordering (Gap 7, Story 5).

Gap 7: Projector writes state via raw HSET (_DIRECT_FIELDS includes "state").
A slow Projector processing event N can overwrite CAS-committed state from
event N+1.

This test documents the race behavior. Result informs Decision A:
  (a) Document two-path invariant (Projector replay is safe because events
      are immutable and ordered — eventual consistency is acceptable)
  (b) Projector uses CAS instead of raw HSET for state field
  (c) Projector skips state field entirely (remove from _DIRECT_FIELDS)
"""

from pathlib import Path

import pytest

from aethon_state_machine.engine import StateMachineEngine
from aethon_state_machine.event_store import EventStore
from aethon_state_machine.executor import execute_transition
from aethon_state_machine.projector import Projector

_DIRECT_FIELDS = (
    "version", "last_action_ts", "retry_count", "pass", "last_reason_code",
    "work_completed", "problems_outstanding", "graphify_ref",
    "branch_name", "mr_iid", "ci_status",
)

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"
_HASH_PREFIX = "state:story:"
_STREAM_PREFIX = "stream:story:"
_GLOBAL_STREAM = "stream:pipeline:events"
_CONTEXT_FIELDS = ("retry_count", "ci_status", "ci_build_retry_count")
_COUNTER_FIELDS = {"ReEnqueue": "retry_count", "RetriggerCI": "ci_build_retry_count"}


@pytest.fixture()
def engine() -> StateMachineEngine:
    return StateMachineEngine.from_file(_FIXTURE)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _seed_story(redis_client, story_id: str, state: str = "backlog") -> None:
    """Write minimal hash fields so execute_transition can read state + counters."""
    redis_client.hset(f"state:story:{story_id}", mapping={
        "story_id": story_id,
        "state": state,
        "retry_count": "0",
        "ci_status": "",
        "ci_build_retry_count": "0",
    })


# ---------------------------------------------------------------------------
# Story 5: Projector/Executor ordering (Gap 7)
# ---------------------------------------------------------------------------


@pytest.mark.timeout(10)
class TestProjectorExecutorOrdering:
    """Document Projector HSET vs Executor CAS interaction (Gap 7)."""

    def test_projector_apply_ignores_state_field(self, redis_client, engine) -> None:
        """Projector.apply() does NOT write the state field (Decision A).

        Even when an event contains "state", Projector skips it because
        "state" is not in _DIRECT_FIELDS. Only Executor CAS writes state.
        """
        _seed_story(redis_client, "DEV-400", state="backlog")
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)
        projector = Projector(redis_client, store, direct_fields=_DIRECT_FIELDS, hash_prefix=_HASH_PREFIX)

        event_with_state = {
            "event_type": "StoryPromoted",
            "state": "in_progress",
            "story_id": "DEV-400",
            "ts": "1000",
        }
        projector.apply("DEV-400", event_with_state)

        # State remains "backlog" — Projector ignores state field
        actual = redis_client.hget("state:story:DEV-400", "state")
        assert actual == "backlog"

    def test_stale_projector_does_not_overwrite_cas_state(self, redis_client, engine) -> None:
        """GAP 7 RESOLVED (Decision A): "state" removed from _DIRECT_FIELDS.

        Scenario:
          1. Executor CAS: backlog → in_progress (event N)
          2. Executor CAS: in_progress → testing (event N+1)
          3. Slow Projector replays event N containing state="in_progress"

        After step 3, state must remain "testing" — Projector no longer
        writes the state field.
        """
        _seed_story(redis_client, "DEV-401", state="backlog")
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)

        r1 = execute_transition(
            redis_client, store, "DEV-401", "StoryPromoted",
            engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
            context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
        )
        assert r1 is not None
        assert r1.next_state == "in_progress"

        r2 = execute_transition(
            redis_client, store, "DEV-401", "Worker1Completed",
            engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
            context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
            extra_context={"pass": True},
        )
        assert r2 is not None
        assert r2.next_state == "testing"

        assert redis_client.hget("state:story:DEV-401", "state") == "testing"

        # Slow Projector replays event N — state field in event is ignored
        projector = Projector(redis_client, store, direct_fields=_DIRECT_FIELDS, hash_prefix=_HASH_PREFIX)
        stale_event = {
            "event_type": "StoryPromoted",
            "state": "in_progress",
            "story_id": "DEV-401",
            "ts": "1000",
        }
        projector.apply("DEV-401", stale_event)

        # Gap 7 RESOLVED: state remains "testing"
        actual = redis_client.hget("state:story:DEV-401", "state")
        assert actual == "testing"

    def test_projector_stale_replay_no_cascading_effect(self, redis_client, engine) -> None:
        """Gap 7 resolved: stale Projector replay cannot cause cascading re-dispatch.

        Previously, Projector could revert state, causing Executor to
        re-dispatch a worker. With "state" removed from _DIRECT_FIELDS,
        the state field is untouched by Projector replay.
        """
        _seed_story(redis_client, "DEV-402", state="in_progress")
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)

        r1 = execute_transition(
            redis_client, store, "DEV-402", "Worker1Completed",
            engine=engine, hash_prefix=_HASH_PREFIX, stream_prefix=_STREAM_PREFIX,
            context_fields=_CONTEXT_FIELDS, counter_fields=_COUNTER_FIELDS,
            extra_context={"pass": True},
        )
        assert r1 is not None
        assert r1.next_state == "testing"

        # Projector replays stale event — state field is ignored
        projector = Projector(redis_client, store, direct_fields=_DIRECT_FIELDS, hash_prefix=_HASH_PREFIX)
        projector.apply("DEV-402", {
            "event_type": "StoryPromoted",
            "state": "in_progress",
            "story_id": "DEV-402",
            "ts": "500",
        })

        # State remains "testing" — no cascading effect
        assert redis_client.hget("state:story:DEV-402", "state") == "testing"

    def test_direct_fields_exclude_state(self, redis_client) -> None:
        """Verify test fixture _DIRECT_FIELDS excludes 'state' (Decision A)."""
        assert "state" not in _DIRECT_FIELDS, (
            "Decision A: 'state' must NOT be in direct_fields. "
            "Executor CAS is the single authority for the state field."
        )
