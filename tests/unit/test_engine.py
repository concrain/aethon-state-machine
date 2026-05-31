"""Tests for the schema-driven StateMachineEngine (Phase 4, Story 9).

Proves the engine produces correct results when loaded with the pipeline
fixture schema.
"""

from pathlib import Path

import pytest

from aethon_state_machine.engine import (
    SchemaValidationError,
    StateMachineEngine,
    TransitionResult,
)
from aethon_state_machine.transition import TransitionResult as _BackcompatTR

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"

_RETRY_CEILING = 3
_CI_BUILD_RETRY_CEILING = 2


@pytest.fixture()
def engine() -> StateMachineEngine:
    return StateMachineEngine.from_file(_FIXTURE)


# ---------------------------------------------------------------------------
# Loader tests
# ---------------------------------------------------------------------------


class TestLoader:
    def test_from_file_yaml(self) -> None:
        engine = StateMachineEngine.from_file(_FIXTURE)
        assert "backlog" in engine.schema.states
        assert "in_progress" in engine.schema.states
        assert len(engine.schema.transitions) > 0

    def test_from_dict(self) -> None:
        config = {
            "states": ["a", "b"],
            "actions": ["Go"],
            "transitions": [
                {"source": "a", "trigger": "next", "dest": "b", "action": "Go"},
            ],
        }
        engine = StateMachineEngine.from_dict(config)
        result = engine.transition("a", "next")
        assert result == TransitionResult("b", "Go")

    def test_from_file_unsupported_extension(self, tmp_path) -> None:
        f = tmp_path / "schema.toml"
        f.write_text("")
        with pytest.raises(SchemaValidationError, match="Unsupported"):
            StateMachineEngine.from_file(f)


# ---------------------------------------------------------------------------
# Validation tests
# ---------------------------------------------------------------------------


class TestBackwardCompat:
    def test_transition_module_reexports_transition_result(self) -> None:
        """transition.py re-exports TransitionResult for backward compat."""
        assert _BackcompatTR is TransitionResult


class TestValidation:
    def test_missing_states_raises(self) -> None:
        with pytest.raises(SchemaValidationError, match="states"):
            StateMachineEngine.from_dict({"actions": ["Go"]})

    def test_missing_actions_raises(self) -> None:
        with pytest.raises(SchemaValidationError, match="actions"):
            StateMachineEngine.from_dict({"states": ["a"]})

    def test_unknown_dest_state_raises(self) -> None:
        with pytest.raises(SchemaValidationError, match="unknown dest"):
            StateMachineEngine.from_dict({
                "states": ["a"],
                "actions": ["Go"],
                "transitions": [
                    {"source": "a", "trigger": "x", "dest": "z", "action": "Go"},
                ],
            })

    def test_unknown_action_raises(self) -> None:
        with pytest.raises(SchemaValidationError, match="unknown action"):
            StateMachineEngine.from_dict({
                "states": ["a", "b"],
                "actions": ["Go"],
                "transitions": [
                    {"source": "a", "trigger": "x", "dest": "b", "action": "Fly"},
                ],
            })

    def test_noop_always_valid(self) -> None:
        """NoOp is always implicitly valid — not required in actions list."""
        engine = StateMachineEngine.from_dict({
            "states": ["a"],
            "actions": [],
            "transitions": [
                {"source": "a", "trigger": "x", "dest": "a", "action": "NoOp"},
            ],
        })
        result = engine.transition("a", "x")
        assert result.action == "NoOp"


# ---------------------------------------------------------------------------
# Engine evaluation
# ---------------------------------------------------------------------------


def _engine_result(engine, state, event_type, **kwargs):
    """Call engine.transition with a context dict matching transition() args."""
    ctx = {
        "pass": kwargs.get("pass_", False),
        "retry_count": kwargs.get("retry_count", 0),
        "ci_status": kwargs.get("ci_status", ""),
        "ci_build_retry_count": kwargs.get("ci_build_retry_count", 0),
    }
    if "rule_match" in kwargs and kwargs["rule_match"] is not None:
        ctx["rule_match"] = kwargs["rule_match"]
    return engine.transition(state, event_type, ctx)


class TestGlobalOverrides:
    def test_escalate_founder(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "any", rule_match="ESCALATE_FOUNDER")
        assert r.next_state == "founder_escalated"
        assert r.action == "Escalate"

    def test_escalate_manager(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "any", rule_match="ESCALATE_MANAGER")
        assert r.next_state == "manager_triage"
        assert r.action == "Triage"

    def test_escalate_monitor(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "any", rule_match="ESCALATE_MONITOR")
        assert r.next_state == "manager_triage"
        assert r.action == "MonitorEscalate"

    def test_dlq_below_ceiling(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "any", rule_match="DLQ", retry_count=0)
        assert r.action == "ReEnqueue"

    def test_dlq_at_ceiling(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "any",
                        rule_match="DLQ", retry_count=_RETRY_CEILING)
        assert r.next_state == "manager_triage"
        assert r.action == "Triage"

    def test_story_blocked(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "StoryBlocked")
        assert r.next_state == "blocked"

    def test_story_blocked_from_terminal_is_noop(self, engine) -> None:
        r = _engine_result(engine, "closed", "StoryBlocked")
        assert r.next_state == "closed"
        assert r.action == "NoOp"

    def test_failure_events(self, engine) -> None:
        for evt in ("DispatchFailed", "MergeFailed", "NackTimeout", "AlertDispatchFailed"):
            r = _engine_result(engine, "in_progress", evt)
            assert r.next_state == "manager_triage"
            assert r.action == "Triage"

    def test_failure_events_terminal_noop(self, engine) -> None:
        r = _engine_result(engine, "closed", "DispatchFailed")
        assert r.next_state == "closed"
        assert r.action == "NoOp"


class TestBacklog:
    def test_promoted(self, engine) -> None:
        r = _engine_result(engine, "backlog", "StoryPromoted")
        assert r.next_state == "in_progress"
        assert r.action == "DispatchWorker1"

    def test_unknown_event_noop(self, engine) -> None:
        r = _engine_result(engine, "backlog", "SomeEvent")
        assert r.next_state == "backlog"
        assert r.action == "NoOp"


class TestInProgress:
    def test_pass_true(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "W1Done", pass_=True)
        assert r.next_state == "testing"
        assert r.action == "DispatchWorker2"

    def test_pass_false_below_ceiling(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "W1Done", pass_=False, retry_count=0)
        assert r.next_state == "in_progress"
        assert r.action == "DispatchWorker1"

    def test_pass_false_at_ceiling(self, engine) -> None:
        r = _engine_result(engine, "in_progress", "W1Done",
                        pass_=False, retry_count=_RETRY_CEILING)
        assert r.next_state == "manager_triage"
        assert r.action == "Triage"


class TestTesting:
    def test_worker_timed_out(self, engine) -> None:
        r = _engine_result(engine, "testing", "WorkerTimedOut")
        assert r.next_state == "blocked"

    def test_ci_failed(self, engine) -> None:
        r = _engine_result(engine, "testing", "W2Done", ci_status="failed")
        assert r.next_state == "changes_needed"
        assert r.action == "NoOp"

    def test_pass_and_ci_success(self, engine) -> None:
        r = _engine_result(engine, "testing", "W2Done", pass_=True, ci_status="success")
        assert r.next_state == "verified"
        assert r.action == "PushAndMerge"

    def test_pass_and_ci_pending(self, engine) -> None:
        r = _engine_result(engine, "testing", "W2Done", pass_=True, ci_status="")
        assert r.next_state == "testing"
        assert r.action == "NoOp"

    def test_pass_false(self, engine) -> None:
        r = _engine_result(engine, "testing", "W2Done", pass_=False)
        assert r.next_state == "changes_needed"
        assert r.action == "NoOp"


class TestChangesNeeded:
    def test_auto_advance(self, engine) -> None:
        r = _engine_result(engine, "changes_needed", "AnyEvent")
        assert r.next_state == "in_progress"
        assert r.action == "DispatchWorker1"


class TestVerified:
    def test_merge_completed(self, engine) -> None:
        r = _engine_result(engine, "verified", "MergeCompleted")
        assert r.next_state == "merged"

    def test_other_event_noop(self, engine) -> None:
        r = _engine_result(engine, "verified", "Other")
        assert r.next_state == "verified"
        assert r.action == "NoOp"


class TestBlocked:
    def test_unblocked(self, engine) -> None:
        r = _engine_result(engine, "blocked", "StoryUnblocked")
        assert r.next_state == "backlog"
        assert r.action == "ReEnqueue"

    def test_other_event(self, engine) -> None:
        r = _engine_result(engine, "blocked", "OtherEvent")
        assert r.next_state == "manager_triage"
        assert r.action == "Triage"


class TestManagerTriage:
    def test_pass_true(self, engine) -> None:
        r = _engine_result(engine, "manager_triage", "Resolved", pass_=True)
        assert r.next_state == "blocked"
        assert r.action == "ReEnqueue"

    def test_pass_false(self, engine) -> None:
        r = _engine_result(engine, "manager_triage", "Resolved", pass_=False)
        assert r.next_state == "architect_delegated"


class TestArchitectDelegated:
    def test_pass_true(self, engine) -> None:
        r = _engine_result(engine, "architect_delegated", "Resolved", pass_=True)
        assert r.next_state == "blocked"
        assert r.action == "ReEnqueue"

    def test_pass_false(self, engine) -> None:
        r = _engine_result(engine, "architect_delegated", "Resolved", pass_=False)
        assert r.next_state == "founder_escalated"
        assert r.action == "Escalate"


class TestFounderEscalated:
    def test_founder_closed(self, engine) -> None:
        r = _engine_result(engine, "founder_escalated", "FounderClosed")
        assert r.next_state == "abandoned"

    def test_founder_resolved(self, engine) -> None:
        r = _engine_result(engine, "founder_escalated", "FounderResolved")
        assert r.next_state == "blocked"
        assert r.action == "ReEnqueue"

    def test_other_noop(self, engine) -> None:
        r = _engine_result(engine, "founder_escalated", "Other")
        assert r.next_state == "founder_escalated"
        assert r.action == "NoOp"


class TestMerged:
    def test_image_build_completed(self, engine) -> None:
        r = _engine_result(engine, "merged", "ImageBuildCompleted")
        assert r.next_state == "imaged"

    def test_image_build_failed_below_ceiling(self, engine) -> None:
        r = _engine_result(engine, "merged", "ImageBuildFailed", ci_build_retry_count=0)
        assert r.next_state == "merged"
        assert r.action == "RetriggerCI"

    def test_image_build_failed_at_ceiling(self, engine) -> None:
        r = _engine_result(engine, "merged", "ImageBuildFailed",
                        ci_build_retry_count=_CI_BUILD_RETRY_CEILING)
        assert r.next_state == "blocked"
        assert r.action == "Escalate"

    def test_other_noop(self, engine) -> None:
        r = _engine_result(engine, "merged", "Other")
        assert r.next_state == "merged"
        assert r.action == "NoOp"


class TestImaged:
    def test_skip_deploy(self, engine) -> None:
        r = _engine_result(engine, "imaged", "SkipDeploy")
        assert r.next_state == "closed"

    def test_start_deploy(self, engine) -> None:
        r = _engine_result(engine, "imaged", "StartDeploy")
        assert r.next_state == "deployed"

    def test_other_noop(self, engine) -> None:
        r = _engine_result(engine, "imaged", "Other")
        assert r.next_state == "imaged"
        assert r.action == "NoOp"


class TestDefaultFallthrough:
    def test_open_is_noop(self, engine) -> None:
        result = engine.transition("open", "SomeEvent")
        assert result == TransitionResult("open", "NoOp")

    def test_deployed_is_noop(self, engine) -> None:
        result = engine.transition("deployed", "SomeEvent")
        assert result == TransitionResult("deployed", "NoOp")
