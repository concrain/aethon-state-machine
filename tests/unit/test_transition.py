"""Unit tests for the pure transition function — no Redis, no mocks."""

import pytest

from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    transition,
)


# ---------------------------------------------------------------------------
# Global override: ESCALATE_FOUNDER short-circuits any state
# ---------------------------------------------------------------------------


def test_escalate_founder_short_circuits_in_progress():
    result = transition(
        State.In_Progress, "Worker1Completed", pass_=True, retry_count=0,
        rule_match=RuleAction.ESCALATE_FOUNDER,
    )
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


def test_escalate_founder_short_circuits_testing():
    result = transition(
        State.Testing, "Worker2Completed", pass_=True, retry_count=0,
        rule_match=RuleAction.ESCALATE_FOUNDER,
    )
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


def test_escalate_founder_short_circuits_blocked():
    result = transition(
        State.Blocked, "SomeEvent", pass_=False, retry_count=0,
        rule_match=RuleAction.ESCALATE_FOUNDER,
    )
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


def test_escalate_founder_short_circuits_open():
    result = transition(
        State.Open, "SomeEvent", pass_=False, retry_count=99,
        rule_match=RuleAction.ESCALATE_FOUNDER,
    )
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


# ---------------------------------------------------------------------------
# In_Progress rules
# ---------------------------------------------------------------------------


def test_in_progress_pass_true_goes_to_testing():
    result = transition(State.In_Progress, "Worker1Completed", pass_=True, retry_count=0)
    assert result.next_state == State.Testing
    assert result.action == Action.DispatchWorker2


def test_in_progress_pass_true_retry_nonzero_goes_to_testing():
    result = transition(State.In_Progress, "Worker1Completed", pass_=True, retry_count=2)
    assert result.next_state == State.Testing
    assert result.action == Action.DispatchWorker2


def test_in_progress_pass_false_retry_0_re_dispatches():
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=0)
    assert result.next_state == State.In_Progress
    assert result.action == Action.DispatchWorker1


def test_in_progress_pass_false_retry_2_re_dispatches():
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=2)
    assert result.next_state == State.In_Progress
    assert result.action == Action.DispatchWorker1


def test_in_progress_pass_false_retry_3_goes_to_manager_triage():
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=3)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


def test_in_progress_pass_false_retry_5_goes_to_manager_triage():
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=5)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


# ---------------------------------------------------------------------------
# Testing rules
# ---------------------------------------------------------------------------


def test_testing_pass_true_goes_to_verified():
    # DEV-169 AC-9: both pass=True AND ci_status=success required for Verified
    result = transition(
        State.Testing, "Worker2Completed", pass_=True, retry_count=0, ci_status="success"
    )
    assert result.next_state == State.Verified
    assert result.action == Action.PushAndMerge


def test_testing_pass_true_auto_advance():
    """pass=true from Testing always goes to Verified regardless of retry_count (when ci ok)."""
    result = transition(
        State.Testing, "Worker2Completed", pass_=True, retry_count=10, ci_status="success"
    )
    assert result.next_state == State.Verified
    assert result.action == Action.PushAndMerge


def test_testing_pass_false_goes_to_changes_needed():
    """Testing + pass=False always routes to Changes_Needed regardless of retry_count."""
    result = transition(State.Testing, "Worker2Completed", pass_=False, retry_count=0)
    assert result.next_state == State.Changes_Needed
    assert result.action == Action.NoOp


def test_testing_pass_false_high_retry_still_goes_to_changes_needed():
    result = transition(State.Testing, "Worker2Completed", pass_=False, retry_count=10)
    assert result.next_state == State.Changes_Needed
    assert result.action == Action.NoOp


# ---------------------------------------------------------------------------
# Changes_Needed rules (AC-7 / AC-10)
# ---------------------------------------------------------------------------


def test_changes_needed_auto_advances_to_in_progress():
    """Changes_Needed auto-advances to In_Progress + DispatchWorker1 on any event."""
    result = transition(State.Changes_Needed, "ChangesNeededEntry", pass_=False, retry_count=0)
    assert result.next_state == State.In_Progress
    assert result.action == Action.DispatchWorker1


def test_changes_needed_auto_advance_pass_true():
    """Auto-advance fires regardless of pass value."""
    result = transition(State.Changes_Needed, "ChangesNeededEntry", pass_=True, retry_count=0)
    assert result.next_state == State.In_Progress
    assert result.action == Action.DispatchWorker1


# ---------------------------------------------------------------------------
# Blocked rule
# ---------------------------------------------------------------------------


def test_blocked_pass_true_goes_to_manager_triage():
    result = transition(State.Blocked, "Unblocked", pass_=True, retry_count=0)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


def test_blocked_pass_false_goes_to_manager_triage():
    result = transition(State.Blocked, "StillBlocked", pass_=False, retry_count=0)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


# ---------------------------------------------------------------------------
# Manager_Triage rules
# ---------------------------------------------------------------------------


def test_manager_triage_pass_true_re_enqueues():
    result = transition(State.Manager_Triage, "TriageResolved", pass_=True, retry_count=0)
    assert result.next_state == State.Blocked
    assert result.action == Action.ReEnqueue


def test_manager_triage_pass_false_escalates_to_architect():
    result = transition(State.Manager_Triage, "TriageFailed", pass_=False, retry_count=0)
    assert result.next_state == State.Architect_Delegated
    assert result.action == Action.Escalate


# ---------------------------------------------------------------------------
# Architect_Delegated rules
# ---------------------------------------------------------------------------


def test_architect_delegated_pass_true_re_enqueues():
    result = transition(State.Architect_Delegated, "ArchitectResolved", pass_=True, retry_count=0)
    assert result.next_state == State.Blocked
    assert result.action == Action.ReEnqueue


def test_architect_delegated_pass_false_escalates_to_founder():
    result = transition(State.Architect_Delegated, "ArchitectFailed", pass_=False, retry_count=0)
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


# ---------------------------------------------------------------------------
# Default fallthrough
# ---------------------------------------------------------------------------


def test_open_state_returns_noop():
    result = transition(State.Open, "SomeEvent", pass_=True, retry_count=0)
    assert result.next_state == State.Open
    assert result.action == Action.NoOp


def test_backlog_state_returns_noop():
    result = transition(State.Backlog, "SomeEvent", pass_=False, retry_count=0)
    assert result.next_state == State.Backlog
    assert result.action == Action.NoOp


def test_verified_state_returns_noop():
    result = transition(State.Verified, "SomeEvent", pass_=True, retry_count=0)
    assert result.next_state == State.Verified
    assert result.action == Action.NoOp


def test_merged_state_returns_noop():
    result = transition(State.Merged, "SomeEvent", pass_=True, retry_count=0)
    assert result.next_state == State.Merged
    assert result.action == Action.NoOp


def test_closed_state_returns_noop():
    result = transition(State.Closed, "SomeEvent", pass_=False, retry_count=0)
    assert result.next_state == State.Closed
    assert result.action == Action.NoOp


def test_founder_escalated_state_returns_noop():
    result = transition(
        State.Founder_Escalated, "SomeEvent", pass_=False, retry_count=0
    )
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.NoOp


def test_no_rule_match_does_not_override():
    """Passing rule_match=None should not trigger the ESCALATE_FOUNDER path."""
    result = transition(
        State.In_Progress, "Worker1Completed", pass_=True, retry_count=0,
        rule_match=None,
    )
    assert result.next_state == State.Testing
    assert result.action == Action.DispatchWorker2


# ---------------------------------------------------------------------------
# Configurable RETRY_CEILING
# ---------------------------------------------------------------------------


def test_retry_ceiling_enforced_at_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    """At retry_count == RETRY_CEILING the transition escalates to Manager_Triage."""
    import sys
    t = sys.modules["aethon_state_machine.transition"]
    monkeypatch.setattr(t, "RETRY_CEILING", 2)
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=2)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


def test_retry_ceiling_not_enforced_below_boundary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Below RETRY_CEILING the transition re-dispatches Worker1."""
    import sys
    t = sys.modules["aethon_state_machine.transition"]
    monkeypatch.setattr(t, "RETRY_CEILING", 2)
    result = transition(State.In_Progress, "Worker1Completed", pass_=False, retry_count=1)
    assert result.next_state == State.In_Progress
    assert result.action == Action.DispatchWorker1


def test_retry_ceiling_env_default_is_three() -> None:
    """Default RETRY_CEILING is 3 (no env override)."""
    from aethon_state_machine.transition import RETRY_CEILING
    assert RETRY_CEILING == 3


# ---------------------------------------------------------------------------
# Imaged state transitions (DEV-173)
# ---------------------------------------------------------------------------


def test_imaged_skip_deploy_goes_to_closed() -> None:
    """SkipDeploy event from Imaged → Closed + Close."""
    result = transition(State.Imaged, "SkipDeploy", pass_=False, retry_count=0)
    assert result.next_state == State.Closed
    assert result.action == Action.Close


def test_imaged_start_deploy_goes_to_deployed() -> None:
    """StartDeploy event from Imaged → Deployed + Deploy."""
    result = transition(State.Imaged, "StartDeploy", pass_=False, retry_count=0)
    assert result.next_state == State.Deployed
    assert result.action == Action.Deploy


def test_imaged_unknown_event_is_noop() -> None:
    """Unknown event from Imaged → Imaged + NoOp (fail-open)."""
    result = transition(State.Imaged, "UnknownEvent", pass_=False, retry_count=0)
    assert result.next_state == State.Imaged
    assert result.action == Action.NoOp


# ---------------------------------------------------------------------------
# ESCALATE_MANAGER + DLQ rule_match (DEV-175)
# ---------------------------------------------------------------------------


def test_escalate_manager_short_circuits_any_state() -> None:
    """ESCALATE_MANAGER short-circuits to Manager_Triage from any state."""
    for state in [State.In_Progress, State.Testing, State.Blocked, State.Imaged]:
        result = transition(state, "AnyEvent", pass_=False, retry_count=0,
                            rule_match=RuleAction.ESCALATE_MANAGER)
        assert result.next_state == State.Manager_Triage, f"failed for state {state}"
        assert result.action == Action.Triage


def test_dlq_below_ceiling_re_enqueues() -> None:
    """DLQ rule below RETRY_CEILING → ReEnqueue in current state."""
    result = transition(State.In_Progress, "AnyEvent", pass_=False, retry_count=1,
                        rule_match=RuleAction.DLQ)
    assert result.next_state == State.In_Progress
    assert result.action == Action.ReEnqueue


def test_dlq_at_ceiling_escalates_to_manager_triage() -> None:
    """DLQ rule at RETRY_CEILING → Manager_Triage + Triage."""
    result = transition(State.In_Progress, "AnyEvent", pass_=False, retry_count=3,
                        rule_match=RuleAction.DLQ)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


def test_dlq_above_ceiling_also_escalates() -> None:
    """DLQ rule above RETRY_CEILING also escalates (boundary + 1)."""
    result = transition(State.Testing, "AnyEvent", pass_=False, retry_count=99,
                        rule_match=RuleAction.DLQ)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


def test_escalate_founder_still_takes_priority() -> None:
    """ESCALATE_FOUNDER fires before ESCALATE_MANAGER (order preserved)."""
    result = transition(State.In_Progress, "AnyEvent", pass_=False, retry_count=0,
                        rule_match=RuleAction.ESCALATE_FOUNDER)
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate
