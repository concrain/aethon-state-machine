"""Branch coverage tests for transition.py — fills AC-6 gaps.

Covers the two Founder_Escalated branches previously at 98% coverage:
  - FounderClosed  → Abandoned  + Abandon
  - FounderResolved → Blocked   + ReEnqueue
"""

from aethon_state_machine.transition import Action, State, transition


def test_founder_escalated_founder_closed_goes_to_abandoned() -> None:
    """FounderClosed event from Founder_Escalated → Abandoned + Abandon."""
    result = transition(State.founder_escalated, "FounderClosed", pass_=False,
                        retry_count=0)
    assert result.next_state == State.abandoned
    assert result.action == Action.Abandon


def test_founder_escalated_founder_resolved_goes_to_blocked() -> None:
    """FounderResolved event from Founder_Escalated → Blocked + ReEnqueue."""
    result = transition(State.founder_escalated, "FounderResolved", pass_=False,
                        retry_count=0)
    assert result.next_state == State.blocked
    assert result.action == Action.ReEnqueue
