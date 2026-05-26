"""Pure state machine transition function — no I/O, no side effects."""

import os
from dataclasses import dataclass
from enum import StrEnum

RETRY_CEILING: int = int(os.environ.get("RETRY_CEILING", "3"))
CI_BUILD_RETRY_CEILING: int = int(os.environ.get("CI_BUILD_RETRY_CEILING", "2"))


class State(StrEnum):
    open = "open"
    backlog = "backlog"
    in_progress = "in_progress"
    testing = "testing"
    changes_needed = "changes_needed"
    verified = "verified"
    merged = "merged"
    imaged = "imaged"
    deployed = "deployed"
    closed = "closed"
    blocked = "blocked"
    manager_triage = "manager_triage"
    architect_delegated = "architect_delegated"
    founder_escalated = "founder_escalated"
    abandoned = "abandoned"


class Action(StrEnum):
    NoOp = "NoOp"
    DispatchWorker1 = "DispatchWorker1"
    DispatchWorker2 = "DispatchWorker2"
    OpenMR = "OpenMR"
    PushAndMerge = "PushAndMerge"
    VerifyCI = "VerifyCI"
    Deploy = "Deploy"
    Escalate = "Escalate"
    Triage = "Triage"
    MonitorEscalate = "MonitorEscalate"  # DEV-164: MONITOR haiku pre-triage
    Close = "Close"
    ReEnqueue = "ReEnqueue"
    Abandon = "Abandon"
    RetriggerCI = "RetriggerCI"


class RuleAction(StrEnum):
    ESCALATE_FOUNDER = "ESCALATE_FOUNDER"
    ESCALATE_MANAGER = "ESCALATE_MANAGER"
    ESCALATE_MONITOR = "ESCALATE_MONITOR"  # DEV-164: unknown errors → MONITOR haiku pre-triage
    DLQ = "DLQ"


@dataclass
class TransitionResult:
    next_state: State
    action: Action


def transition(
    current_state: State,
    event_type: str,
    pass_: bool,
    retry_count: int,
    rule_match: RuleAction | None = None,
    ci_status: str = "",
    ci_build_retry_count: int = 0,
) -> TransitionResult:
    """Compute the next state and action from a given state and event.

    Routing rules are evaluated in priority order:
    1. rule_match overrides always fire first.
    2. State-specific rules follow.
    3. Default fallthrough returns (current_state, NoOp).
    """
    # Rule 1: global overrides — checked before any state-specific logic
    if rule_match == RuleAction.ESCALATE_FOUNDER:
        return TransitionResult(State.founder_escalated, Action.Escalate)
    if rule_match == RuleAction.ESCALATE_MANAGER:
        return TransitionResult(State.manager_triage, Action.Triage)
    if rule_match == RuleAction.ESCALATE_MONITOR:
        return TransitionResult(State.manager_triage, Action.MonitorEscalate)
    if rule_match == RuleAction.DLQ:
        if retry_count >= RETRY_CEILING:
            return TransitionResult(State.manager_triage, Action.Triage)
        return TransitionResult(current_state, Action.ReEnqueue)

    # Rule 1b: global event-type overrides (ADR-051 Amendment 001)
    _TERMINAL = (State.closed, State.abandoned)
    if event_type == "StoryBlocked" and current_state not in _TERMINAL:
        return TransitionResult(State.blocked, Action.NoOp)

    # Rule 1c: failure event overrides (ADR-057 — fire-and-forget → triage)
    _FAILURE_EVENTS = (
        "DispatchFailed",
        "MergeFailed",
        "NackTimeout",
        "AlertDispatchFailed",
    )
    if event_type in _FAILURE_EVENTS and current_state not in _TERMINAL:
        return TransitionResult(State.manager_triage, Action.Triage)

    # Rule 2: state-specific routing table
    _RULES: dict[State, list[tuple[bool, bool, TransitionResult]]] = {
        # (pass_condition_required, retry_condition, result)
        # entries are checked in order; first match wins
    }

    if current_state == State.backlog:
        if event_type == "StoryPromoted":
            return TransitionResult(State.in_progress, Action.DispatchWorker1)
        return TransitionResult(State.backlog, Action.NoOp)

    if current_state == State.in_progress:
        if pass_:
            return TransitionResult(State.testing, Action.DispatchWorker2)
        if retry_count < RETRY_CEILING:
            return TransitionResult(State.in_progress, Action.DispatchWorker1)
        return TransitionResult(State.manager_triage, Action.Triage)

    if current_state == State.testing:
        # ADR-051 Amendment 001: timeout goes to Blocked for investigation.
        if event_type == "WorkerTimedOut":
            return TransitionResult(State.blocked, Action.Escalate)
        # AC-9/AC-10 (DEV-169): both worker2 pass AND ci_status==success required for Verified.
        # ci_status=="" means CI signal not yet received — keep waiting (NoOp).
        if ci_status == "failed":
            return TransitionResult(State.changes_needed, Action.NoOp)
        if pass_ and ci_status == "success":
            return TransitionResult(State.verified, Action.PushAndMerge)
        if pass_ and ci_status == "":
            # Worker2 approved but CI result not yet received — hold in Testing.
            return TransitionResult(State.testing, Action.NoOp)
        return TransitionResult(State.changes_needed, Action.NoOp)

    if current_state == State.changes_needed:
        return TransitionResult(State.in_progress, Action.DispatchWorker1)

    if current_state == State.verified:
        # DEV-181: Verified → Merged only via MergeCompleted event (no bypass path).
        if event_type == "MergeCompleted":
            return TransitionResult(State.merged, Action.NoOp)
        return TransitionResult(State.verified, Action.NoOp)

    if current_state == State.blocked:
        if event_type == "StoryUnblocked":
            return TransitionResult(State.backlog, Action.ReEnqueue)
        return TransitionResult(State.manager_triage, Action.Triage)

    if current_state == State.manager_triage:
        if pass_:
            return TransitionResult(State.blocked, Action.ReEnqueue)
        return TransitionResult(State.architect_delegated, Action.Escalate)

    if current_state == State.architect_delegated:
        if pass_:
            return TransitionResult(State.blocked, Action.ReEnqueue)
        return TransitionResult(State.founder_escalated, Action.Escalate)

    if current_state == State.founder_escalated:
        if event_type == "FounderClosed":
            return TransitionResult(State.abandoned, Action.Abandon)
        if event_type == "FounderResolved":
            return TransitionResult(State.blocked, Action.ReEnqueue)
        return TransitionResult(State.founder_escalated, Action.NoOp)

    if current_state == State.merged:
        # AC-8/AC-10 (DEV-174): image-build event path.
        if event_type == "ImageBuildCompleted":
            return TransitionResult(State.imaged, Action.NoOp)
        if event_type == "ImageBuildFailed":
            if ci_build_retry_count < CI_BUILD_RETRY_CEILING:
                return TransitionResult(State.merged, Action.RetriggerCI)
            return TransitionResult(State.blocked, Action.Escalate)
        return TransitionResult(State.merged, Action.NoOp)

    if current_state == State.imaged:
        if event_type == "SkipDeploy":
            return TransitionResult(State.closed, Action.Close)
        if event_type == "StartDeploy":
            return TransitionResult(State.deployed, Action.Deploy)
        return TransitionResult(State.imaged, Action.NoOp)

    # Default fallthrough
    return TransitionResult(current_state, Action.NoOp)
