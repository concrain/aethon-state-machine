"""Unit tests for DEV-169: CI pipeline integration in state machine.

AC-8: Projector sets ci_status from CIPipelineCompleted/CIPipelineFailed events.
AC-9/AC-10: Testing gate requires both pass=true AND ci_status=success for Verified;
             ci_status=failed → Changes_Needed; pass=true with ci pending → Testing (hold).
"""

from unittest.mock import MagicMock

import pytest

from aethon_state_machine.projector import Projector
from aethon_state_machine.transition import Action, State, transition


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_projector(
    old_state: str | None = None, syncer: MagicMock | None = None
) -> tuple[Projector, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = old_state
    store = MagicMock()
    return Projector(redis_client=redis, event_store=store, syncer=syncer), redis


# ---------------------------------------------------------------------------
# AC-8: Projector handles CI events
# ---------------------------------------------------------------------------


class TestProjectorCIEvents:
    def test_ci_pipeline_completed_sets_ci_status_success(self):
        projector, redis = _make_projector()
        event = {"event_type": "CIPipelineCompleted", "sha": "abc", "pipeline_id": "42"}
        projector.apply("DEV-169", event)
        redis.hset.assert_called_once_with(
            "state:story:DEV-169", mapping={"ci_status": "success"}
        )

    def test_ci_pipeline_failed_sets_ci_status_failed(self):
        projector, redis = _make_projector()
        event = {"event_type": "CIPipelineFailed", "sha": "def", "pipeline_id": "99"}
        projector.apply("DEV-169", event)
        redis.hset.assert_called_once_with(
            "state:story:DEV-169", mapping={"ci_status": "failed"}
        )

    def test_ci_pipeline_completed_returns_early_no_state_change(self):
        """CIPipelineCompleted only writes ci_status — does not write other fields."""
        syncer = MagicMock()
        projector, redis = _make_projector(syncer=syncer)
        event = {
            "event_type": "CIPipelineCompleted",
            "state": "testing",  # should be ignored
            "sha": "abc",
        }
        projector.apply("DEV-169", event)
        redis.hset.assert_called_once()
        args = redis.hset.call_args
        assert args.kwargs["mapping"] == {"ci_status": "success"}

    def test_ci_pipeline_completed_does_not_trigger_label_sync(self):
        syncer = MagicMock()
        projector, _ = _make_projector(syncer=syncer)
        event = {"event_type": "CIPipelineCompleted", "sha": "abc"}
        projector.apply("DEV-169", event)
        syncer.sync.assert_not_called()

    def test_ci_pipeline_failed_does_not_trigger_label_sync(self):
        syncer = MagicMock()
        projector, _ = _make_projector(syncer=syncer)
        event = {"event_type": "CIPipelineFailed", "sha": "def"}
        projector.apply("DEV-169", event)
        syncer.sync.assert_not_called()

    def test_ci_status_in_direct_fields(self):
        """ci_status is declared in _DIRECT_FIELDS so it can be written via normal event flow."""
        from aethon_state_machine.projector import _DIRECT_FIELDS

        assert "ci_status" in _DIRECT_FIELDS


# ---------------------------------------------------------------------------
# AC-9/AC-10: Testing gate dual-signal
# ---------------------------------------------------------------------------


class TestTestingGateDualSignal:
    def test_pass_true_ci_success_goes_to_verified(self):
        """Both signals present → Verified + PushAndMerge."""
        result = transition(
            State.testing, "Worker2Completed", pass_=True, retry_count=0, ci_status="success"
        )
        assert result.next_state == State.verified
        assert result.action == Action.PushAndMerge

    def test_pass_true_ci_failed_goes_to_changes_needed(self):
        """Worker2 approved but CI failed → Changes_Needed (AC-10)."""
        result = transition(
            State.testing, "Worker2Completed", pass_=True, retry_count=0, ci_status="failed"
        )
        assert result.next_state == State.changes_needed
        assert result.action == Action.NoOp

    def test_pass_true_ci_empty_holds_in_testing(self):
        """Worker2 approved but CI result not yet received → stay in Testing (hold)."""
        result = transition(
            State.testing, "Worker2Completed", pass_=True, retry_count=0, ci_status=""
        )
        assert result.next_state == State.testing
        assert result.action == Action.NoOp

    def test_pass_false_ci_success_goes_to_changes_needed(self):
        """Worker2 rejected even with CI success → Changes_Needed."""
        result = transition(
            State.testing, "Worker2Completed", pass_=False, retry_count=0, ci_status="success"
        )
        assert result.next_state == State.changes_needed
        assert result.action == Action.NoOp

    def test_pass_false_ci_failed_goes_to_changes_needed(self):
        """Both fail → Changes_Needed."""
        result = transition(
            State.testing, "Worker2Completed", pass_=False, retry_count=0, ci_status="failed"
        )
        assert result.next_state == State.changes_needed
        assert result.action == Action.NoOp

    def test_pass_false_ci_empty_goes_to_changes_needed(self):
        """Worker2 rejected, CI pending → Changes_Needed (don't wait for CI)."""
        result = transition(
            State.testing, "Worker2Completed", pass_=False, retry_count=0, ci_status=""
        )
        assert result.next_state == State.changes_needed
        assert result.action == Action.NoOp

    def test_ci_failed_overrides_pass_true(self):
        """CI failure takes priority over worker2 approval (AC-10)."""
        result = transition(
            State.testing, "CIPipelineFailed", pass_=True, retry_count=0, ci_status="failed"
        )
        assert result.next_state == State.changes_needed

    def test_no_ci_status_arg_defaults_to_empty(self):
        """Callers that don't pass ci_status default to hold behaviour (backward compat)."""
        # pass=True, ci_status defaults to "" → hold in Testing
        result = transition(State.testing, "Worker2Completed", pass_=True, retry_count=0)
        assert result.next_state == State.testing
        assert result.action == Action.NoOp

    def test_ci_status_does_not_affect_in_progress(self):
        """ci_status is only checked in Testing state."""
        result = transition(
            State.in_progress, "Worker1Completed", pass_=True, retry_count=0, ci_status="failed"
        )
        assert result.next_state == State.testing
        assert result.action == Action.DispatchWorker2


# ---------------------------------------------------------------------------
# AC-9/AC-10: Dispatcher reads ci_status from Redis
# ---------------------------------------------------------------------------


class TestDispatcherCIStatusIntegration:
    def test_dispatcher_reads_ci_status_from_redis(self):
        """CommandDispatcher reads ci_status from the story state hash."""
        from aethon_state_machine.dispatcher import CommandDispatcher

        redis = MagicMock()
        redis.hget.return_value = None  # returns None for both fields
        store = MagicMock()
        dispatcher = CommandDispatcher(redis_client=redis, event_store=store)
        event = {"state": "testing", "pass": "true", "type": "Worker2Completed"}
        dispatcher.dispatch("DEV-169", event)
        redis.hget.assert_any_call("state:story:DEV-169", "ci_status")

    def test_dispatcher_passes_ci_success_to_transition(self):
        """When Redis has ci_status=success and pass=true, dispatcher routes to Verified."""
        from aethon_state_machine.dispatcher import CommandDispatcher

        redis = MagicMock()
        # hget called for retry_count, ci_status, ci_build_retry_count
        redis.hget.side_effect = lambda key, field: (
            0 if field in ("retry_count", "ci_build_retry_count") else b"success"
        )
        store = MagicMock()
        dispatcher = CommandDispatcher(redis_client=redis, event_store=store)
        event = {"state": "testing", "pass": "true", "type": "Worker2Completed"}
        result = dispatcher.dispatch("DEV-169", event)
        assert result.next_state == State.verified

    def test_dispatcher_passes_ci_failed_to_transition(self):
        """When Redis has ci_status=failed, dispatcher routes to Changes_Needed."""
        from aethon_state_machine.dispatcher import CommandDispatcher

        redis = MagicMock()
        redis.hget.side_effect = lambda key, field: (
            0 if field in ("retry_count", "ci_build_retry_count") else b"failed"
        )
        store = MagicMock()
        dispatcher = CommandDispatcher(redis_client=redis, event_store=store)
        event = {"state": "testing", "pass": "true", "type": "Worker2Completed"}
        result = dispatcher.dispatch("DEV-169", event)
        assert result.next_state == State.changes_needed
