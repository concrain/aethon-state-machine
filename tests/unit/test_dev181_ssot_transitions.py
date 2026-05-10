"""DEV-181: State machine enforced as SSOT — no bypass paths to lifecycle labels.

AC: In_Progress → Merged is not a valid direct transition.
AC: Testing → Merged (without Verified) is not a valid direct transition.
AC: Verified + MergeCompleted → Merged is the only path to Merged from Verified.
"""

import pytest

from aethon_state_machine import State, transition


class TestNoBypassToMerged:
    """In_Progress and Testing may never jump directly to Merged."""

    def test_in_progress_pass_transitions_to_testing_not_merged(self) -> None:
        """In_Progress + pass=True → Testing (never Merged). DEV-181 AC regression guard."""
        result = transition(State.In_Progress, "WorkerCompleted", pass_=True, retry_count=0)
        assert result.next_state == State.Testing
        assert result.next_state != State.Merged

    def test_in_progress_fail_never_reaches_merged(self) -> None:
        """In_Progress + pass=False → In_Progress or Manager_Triage (never Merged)."""
        for retry in range(5):
            result = transition(State.In_Progress, "WorkerFailed", pass_=False, retry_count=retry)
            assert result.next_state != State.Merged

    def test_testing_pass_transitions_to_verified_not_merged(self) -> None:
        """Testing + Worker2 approved + CI success → Verified (never Merged). DEV-181 AC."""
        result = transition(
            State.Testing, "WorkerApproved", pass_=True, retry_count=0, ci_status="success"
        )
        assert result.next_state == State.Verified
        assert result.next_state != State.Merged

    def test_testing_fail_never_reaches_merged(self) -> None:
        """Testing + pass=False → Changes_Needed (never Merged)."""
        result = transition(State.Testing, "WorkerRejected", pass_=False, retry_count=0)
        assert result.next_state != State.Merged


class TestVerifiedToMerged:
    """Verified → Merged only via MergeCompleted event (DEV-181)."""

    def test_verified_merge_completed_transitions_to_merged(self) -> None:
        """Verified + MergeCompleted → Merged. This is the only valid Merged path."""
        result = transition(State.Verified, "MergeCompleted", pass_=True, retry_count=0)
        assert result.next_state == State.Merged

    def test_verified_other_event_stays_verified(self) -> None:
        """Verified + unknown event → Verified (NoOp). No unintended escapes."""
        result = transition(State.Verified, "SomeOtherEvent", pass_=True, retry_count=0)
        assert result.next_state == State.Verified
