"""Unit tests for RetryPolicy — pure Command-or-None dispatch logic (AC-5)."""

from pathlib import Path

import pytest

from aethon_state_machine.engine import StateMachineEngine
from aethon_state_machine.retry_policy import Command, RetryPolicy

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"


@pytest.fixture()
def policy() -> RetryPolicy:
    engine = StateMachineEngine.from_file(_FIXTURE)
    return RetryPolicy(engine)


# ---------------------------------------------------------------------------
# Below ceiling → Command(DispatchWorker1)
# ---------------------------------------------------------------------------


def test_below_ceiling_returns_dispatch_worker1_command(policy):
    cmd = policy.next("in_progress", pass_=False, retry_count=0)
    assert isinstance(cmd, Command)
    assert cmd.command_type == "DispatchWorker1"


def test_below_ceiling_retry_2_returns_dispatch_worker1(policy):
    cmd = policy.next("in_progress", pass_=False, retry_count=2)
    assert isinstance(cmd, Command)
    assert cmd.command_type == "DispatchWorker1"


def test_pass_true_from_in_progress_returns_dispatch_worker2(policy):
    """Testing path: In_Progress + pass=True → Testing → DispatchWorker2."""
    cmd = policy.next("in_progress", pass_=True, retry_count=0)
    assert isinstance(cmd, Command)
    assert cmd.command_type == "DispatchWorker2"


# ---------------------------------------------------------------------------
# At ceiling → None (escalation)
# ---------------------------------------------------------------------------


def test_at_ceiling_returns_none(policy):
    """retry_count == RETRY_CEILING (3) → Manager_Triage → None."""
    cmd = policy.next("in_progress", pass_=False, retry_count=3)
    assert cmd is None


def test_above_ceiling_returns_none(policy):
    cmd = policy.next("in_progress", pass_=False, retry_count=5)
    assert cmd is None


# ---------------------------------------------------------------------------
# ESCALATE_FOUNDER rule_match → None
# ---------------------------------------------------------------------------


def test_escalate_founder_rule_match_returns_none(policy):
    """rule_match=ESCALATE_FOUNDER short-circuits to Founder_Escalated → None."""
    cmd = policy.next(
        "in_progress", pass_=True, retry_count=0,
        rule_match="ESCALATE_FOUNDER",
    )
    assert cmd is None


def test_escalate_founder_from_testing_returns_none(policy):
    cmd = policy.next(
        "testing", pass_=True, retry_count=0,
        rule_match="ESCALATE_FOUNDER",
    )
    assert cmd is None


# ---------------------------------------------------------------------------
# Terminal/escalation states → None
# ---------------------------------------------------------------------------


def test_testing_pass_false_changes_needed_returns_none(policy):
    """Testing + pass=False → Changes_Needed + NoOp → None."""
    cmd = policy.next("testing", pass_=False, retry_count=0)
    assert cmd is None


def test_testing_pass_true_verified_push_and_merge_returns_none(policy):
    """Testing + pass=True → Verified + PushAndMerge → None (handled by MANAGER)."""
    cmd = policy.next("testing", pass_=True, retry_count=0)
    assert cmd is None


def test_blocked_returns_none(policy):
    """Blocked → Manager_Triage → None."""
    cmd = policy.next("blocked", pass_=False, retry_count=0)
    assert cmd is None


def test_open_state_returns_none(policy):
    cmd = policy.next("open", pass_=False, retry_count=0)
    assert cmd is None


# ---------------------------------------------------------------------------
# Changes_Needed auto-advance → Command(DispatchWorker1)
# ---------------------------------------------------------------------------


def test_changes_needed_auto_advance_returns_dispatch_worker1(policy):
    """Changes_Needed always auto-advances to In_Progress+DispatchWorker1."""
    cmd = policy.next("changes_needed", pass_=False, retry_count=0)
    assert isinstance(cmd, Command)
    assert cmd.command_type == "DispatchWorker1"


# ---------------------------------------------------------------------------
# expected_version is propagated
# ---------------------------------------------------------------------------


def test_expected_version_propagated_to_command(policy):
    cmd = policy.next("in_progress", pass_=False, retry_count=0, expected_version=7)
    assert cmd is not None
    assert cmd.expected_version == 7


def test_expected_version_defaults_to_zero(policy):
    cmd = policy.next("in_progress", pass_=False, retry_count=0)
    assert cmd is not None
    assert cmd.expected_version == 0
