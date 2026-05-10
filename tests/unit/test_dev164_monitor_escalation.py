"""DEV-164: MONITOR-as-diagnostic-layer — ESCALATE_MONITOR rule + MonitorEscalate action.

AC-1: ESCALATE_MONITOR is a valid RuleAction; unknown error class maps to it.
AC-5 (transition side): ESCALATE_MONITOR rule fires; transition returns MonitorEscalate action.
"""

import pytest

from aethon_state_machine import RuleAction, State, transition
from aethon_state_machine.transition import Action


class TestEscalateMonitorAction:
    def test_escalate_monitor_is_valid_rule_action(self) -> None:
        """ESCALATE_MONITOR is a valid RuleAction enum value (AC-1)."""
        assert RuleAction.ESCALATE_MONITOR == "ESCALATE_MONITOR"

    def test_monitor_escalate_is_valid_action(self) -> None:
        """MonitorEscalate is a valid Action enum value (AC-1)."""
        assert Action.MonitorEscalate == "MonitorEscalate"

    def test_escalate_monitor_transitions_to_manager_triage(self) -> None:
        """ESCALATE_MONITOR rule_match → Manager_Triage state (AC-1, AC-5)."""
        result = transition(
            current_state=State.In_Progress,
            event_type="WorkerFailed",
            pass_=False,
            retry_count=0,
            rule_match=RuleAction.ESCALATE_MONITOR,
        )
        assert result.next_state == State.Manager_Triage

    def test_escalate_monitor_returns_monitor_escalate_action(self) -> None:
        """ESCALATE_MONITOR rule_match → MonitorEscalate action (AC-1, AC-5)."""
        result = transition(
            current_state=State.In_Progress,
            event_type="WorkerFailed",
            pass_=False,
            retry_count=0,
            rule_match=RuleAction.ESCALATE_MONITOR,
        )
        assert result.action == Action.MonitorEscalate

    def test_escalate_monitor_fires_from_any_state(self) -> None:
        """ESCALATE_MONITOR overrides state-specific logic regardless of current state."""
        for state in (State.Backlog, State.Testing, State.Merged, State.Blocked):
            result = transition(
                current_state=state,
                event_type="Unknown",
                pass_=True,
                retry_count=0,
                rule_match=RuleAction.ESCALATE_MONITOR,
            )
            assert result.action == Action.MonitorEscalate, f"failed for state {state}"

    def test_escalate_monitor_does_not_conflict_with_escalate_manager(self) -> None:
        """ESCALATE_MANAGER and ESCALATE_MONITOR produce distinct actions."""
        manager_result = transition(
            State.In_Progress, "WorkerFailed", False, 0,
            rule_match=RuleAction.ESCALATE_MANAGER,
        )
        monitor_result = transition(
            State.In_Progress, "WorkerFailed", False, 0,
            rule_match=RuleAction.ESCALATE_MONITOR,
        )
        assert manager_result.action == Action.Triage
        assert monitor_result.action == Action.MonitorEscalate
