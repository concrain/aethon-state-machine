"""DEV-174: ImageBuild event path — State.merged → Imaged transition.

AC-8/AC-10 (DEV-174): ImageBuildCompleted moves Merged → Imaged.
ImageBuildFailed below CI_BUILD_RETRY_CEILING retriggers; at ceiling escalates to Blocked.
Projector writes image_sha/image_status/last_action_ts on Completed;
image_status/ci_build_retry_count on Failed.
Dispatcher reads ci_build_retry_count from Redis and increments on RetriggerCI.
"""

from unittest.mock import MagicMock, call

import pytest

from aethon_state_machine.dispatcher import CommandDispatcher
from aethon_state_machine.event_store import EventStore
from aethon_state_machine.projector import Projector
from aethon_state_machine.transition import (
    Action,
    CI_BUILD_RETRY_CEILING,
    State,
    TransitionResult,
    transition,
)


# ---------------------------------------------------------------------------
# transition() unit tests
# ---------------------------------------------------------------------------


class TestMergedTransition:
    def test_image_build_completed_goes_to_imaged(self) -> None:
        """ImageBuildCompleted from Merged → Imaged + NoOp."""
        result = transition(
            State.merged, "ImageBuildCompleted", pass_=False, retry_count=0
        )
        assert result == TransitionResult(State.imaged, Action.NoOp)

    def test_image_build_failed_below_ceiling_retriggers(self) -> None:
        """ImageBuildFailed below CI_BUILD_RETRY_CEILING → RetriggerCI, stay Merged."""
        result = transition(
            State.merged,
            "ImageBuildFailed",
            pass_=False,
            retry_count=0,
            ci_build_retry_count=CI_BUILD_RETRY_CEILING - 1,
        )
        assert result == TransitionResult(State.merged, Action.RetriggerCI)

    def test_image_build_failed_at_ceiling_escalates(self) -> None:
        """ImageBuildFailed at CI_BUILD_RETRY_CEILING → Blocked + Escalate."""
        result = transition(
            State.merged,
            "ImageBuildFailed",
            pass_=False,
            retry_count=0,
            ci_build_retry_count=CI_BUILD_RETRY_CEILING,
        )
        assert result == TransitionResult(State.blocked, Action.Escalate)

    def test_merged_unknown_event_is_noop(self) -> None:
        """Any other event from Merged → Merged + NoOp."""
        result = transition(State.merged, "UnknownEvent", pass_=False, retry_count=0)
        assert result == TransitionResult(State.merged, Action.NoOp)


# ---------------------------------------------------------------------------
# Projector unit tests
# ---------------------------------------------------------------------------


def _make_projector(old_state: str | None = None) -> tuple[Projector, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = old_state
    store = MagicMock(spec=EventStore)
    return Projector(redis_client=redis, event_store=store), redis


class TestProjectorImageBuild:
    def test_image_build_completed_writes_fields(self) -> None:
        """ImageBuildCompleted writes image_sha, image_status=success, last_action_ts."""
        projector, redis = _make_projector()
        event = {
            "event_type": "ImageBuildCompleted",
            "image_sha": "abc123",
            "ts": "2026-05-10T12:00:00Z",
        }
        projector.apply("DEV-174", event)
        redis.hset.assert_called_once_with(
            "state:story:DEV-174",
            mapping={
                "image_sha": "abc123",
                "image_status": "success",
                "last_action_ts": "2026-05-10T12:00:00Z",
            },
        )

    def test_image_build_failed_writes_status_and_increments_counter(self) -> None:
        """ImageBuildFailed writes image_status=failed and increments ci_build_retry_count."""
        projector, redis = _make_projector()
        event = {"event_type": "ImageBuildFailed"}
        projector.apply("DEV-174", event)
        redis.hset.assert_called_once_with(
            "state:story:DEV-174", mapping={"image_status": "failed"}
        )
        redis.hincrby.assert_called_once_with(
            "state:story:DEV-174", "ci_build_retry_count", 1
        )

    def test_image_build_completed_does_not_call_hincrby(self) -> None:
        """ImageBuildCompleted must not increment ci_build_retry_count."""
        projector, redis = _make_projector()
        event = {"event_type": "ImageBuildCompleted", "image_sha": "x", "ts": "t"}
        projector.apply("DEV-174", event)
        redis.hincrby.assert_not_called()

    def test_image_build_completed_returns_early_no_label_sync(self) -> None:
        """ImageBuildCompleted exits before label sync even when syncer is wired."""
        syncer = MagicMock()
        redis = MagicMock()
        redis.hget.return_value = None
        store = MagicMock(spec=EventStore)
        projector = Projector(redis_client=redis, event_store=store, syncer=syncer)
        event = {"event_type": "ImageBuildCompleted", "image_sha": "x", "ts": "t"}
        projector.apply("DEV-174", event)
        syncer.sync.assert_not_called()


# ---------------------------------------------------------------------------
# Dispatcher unit tests
# ---------------------------------------------------------------------------


def _make_dispatcher(
    retry_count: int = 0,
    ci_status: str = "",
    ci_build_retry_count: int = 0,
) -> tuple[CommandDispatcher, MagicMock]:
    redis = MagicMock()

    def _hget(key: str, field: str) -> object:
        if field == "retry_count":
            return retry_count
        if field == "ci_status":
            return ci_status.encode() if ci_status else None
        if field == "ci_build_retry_count":
            return ci_build_retry_count
        return None

    redis.hget.side_effect = _hget
    store = MagicMock(spec=EventStore)
    return CommandDispatcher(redis_client=redis, event_store=store), redis


class TestDispatcherImageBuild:
    def test_dispatch_image_build_completed_routes_to_imaged(self) -> None:
        """Dispatcher routes ImageBuildCompleted from Merged to Imaged."""
        dispatcher, _ = _make_dispatcher()
        event = {"state": "merged", "type": "ImageBuildCompleted", "pass": "false"}
        result = dispatcher.dispatch("DEV-174", event)
        assert result == TransitionResult(State.imaged, Action.NoOp)

    def test_dispatch_image_build_failed_below_ceiling_retriggers(self) -> None:
        """Dispatcher routes ImageBuildFailed (below ceiling) to RetriggerCI."""
        dispatcher, redis = _make_dispatcher(ci_build_retry_count=0)
        event = {"state": "merged", "type": "ImageBuildFailed", "pass": "false"}
        result = dispatcher.dispatch("DEV-174", event)
        assert result == TransitionResult(State.merged, Action.RetriggerCI)
        redis.hincrby.assert_called_once_with(
            "state:story:DEV-174", "ci_build_retry_count", 1
        )

    def test_dispatch_image_build_failed_at_ceiling_escalates(self) -> None:
        """Dispatcher routes ImageBuildFailed (at ceiling) to Blocked + Escalate."""
        dispatcher, redis = _make_dispatcher(ci_build_retry_count=CI_BUILD_RETRY_CEILING)
        event = {"state": "merged", "type": "ImageBuildFailed", "pass": "false"}
        result = dispatcher.dispatch("DEV-174", event)
        assert result == TransitionResult(State.blocked, Action.Escalate)
        redis.hincrby.assert_not_called()

    def test_dispatcher_reads_ci_build_retry_count_from_redis(self) -> None:
        """Dispatcher must call hget for ci_build_retry_count field."""
        dispatcher, redis = _make_dispatcher()
        event = {"state": "merged", "type": "ImageBuildCompleted", "pass": "false"}
        dispatcher.dispatch("DEV-174", event)
        redis.hget.assert_any_call("state:story:DEV-174", "ci_build_retry_count")
