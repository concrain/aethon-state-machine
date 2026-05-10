"""Pure state machine transition function — no I/O, no side effects."""

import os
from dataclasses import dataclass
from enum import Enum
from typing import Optional

RETRY_CEILING: int = int(os.environ.get("RETRY_CEILING", "3"))
CI_BUILD_RETRY_CEILING: int = int(os.environ.get("CI_BUILD_RETRY_CEILING", "2"))


class State(str, Enum):
    Open = "Open"
    Backlog = "Backlog"
    In_Progress = "In_Progress"
    Testing = "Testing"
    Changes_Needed = "Changes_Needed"
    Verified = "Verified"
    Merged = "Merged"
    Imaged = "Imaged"
    Deployed = "Deployed"
    Closed = "Closed"
    Blocked = "Blocked"
    Manager_Triage = "Manager_Triage"
    Architect_Delegated = "Architect_Delegated"
    Founder_Escalated = "Founder_Escalated"
    Abandoned = "Abandoned"


class Action(str, Enum):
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


class RuleAction(str, Enum):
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
    rule_match: Optional[RuleAction] = None,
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
        return TransitionResult(State.Founder_Escalated, Action.Escalate)
    if rule_match == RuleAction.ESCALATE_MANAGER:
        return TransitionResult(State.Manager_Triage, Action.Triage)
    if rule_match == RuleAction.ESCALATE_MONITOR:
        return TransitionResult(State.Manager_Triage, Action.MonitorEscalate)
    if rule_match == RuleAction.DLQ:
        if retry_count >= RETRY_CEILING:
            return TransitionResult(State.Manager_Triage, Action.Triage)
        return TransitionResult(current_state, Action.ReEnqueue)

    # Rule 2: state-specific routing table
    _RULES: dict[State, list[tuple[bool, bool, TransitionResult]]] = {
        # (pass_condition_required, retry_condition, result)
        # entries are checked in order; first match wins
    }

    if current_state == State.In_Progress:
        if pass_:
            return TransitionResult(State.Testing, Action.DispatchWorker2)
        if retry_count < RETRY_CEILING:
            return TransitionResult(State.In_Progress, Action.DispatchWorker1)
        return TransitionResult(State.Manager_Triage, Action.Triage)

    if current_state == State.Testing:
        # AC-9/AC-10 (DEV-169): both worker2 pass AND ci_status==success required for Verified.
        # ci_status=="" means CI signal not yet received — keep waiting (NoOp).
        if ci_status == "failed":
            return TransitionResult(State.Changes_Needed, Action.NoOp)
        if pass_ and ci_status == "success":
            return TransitionResult(State.Verified, Action.PushAndMerge)
        if pass_ and ci_status == "":
            # Worker2 approved but CI result not yet received — hold in Testing.
            return TransitionResult(State.Testing, Action.NoOp)
        return TransitionResult(State.Changes_Needed, Action.NoOp)

    if current_state == State.Changes_Needed:
        return TransitionResult(State.In_Progress, Action.DispatchWorker1)

    if current_state == State.Verified:
        # DEV-181: Verified → Merged only via MergeCompleted event (no bypass path).
        if event_type == "MergeCompleted":
            return TransitionResult(State.Merged, Action.NoOp)
        return TransitionResult(State.Verified, Action.NoOp)

    if current_state == State.Blocked:
        return TransitionResult(State.Manager_Triage, Action.Triage)

    if current_state == State.Manager_Triage:
        if pass_:
            return TransitionResult(State.Blocked, Action.ReEnqueue)
        return TransitionResult(State.Architect_Delegated, Action.Escalate)

    if current_state == State.Architect_Delegated:
        if pass_:
            return TransitionResult(State.Blocked, Action.ReEnqueue)
        return TransitionResult(State.Founder_Escalated, Action.Escalate)

    if current_state == State.Founder_Escalated:
        if event_type == "FounderClosed":
            return TransitionResult(State.Abandoned, Action.Abandon)
        if event_type == "FounderResolved":
            return TransitionResult(State.Blocked, Action.ReEnqueue)
        return TransitionResult(State.Founder_Escalated, Action.NoOp)

    if current_state == State.Merged:
        # AC-8/AC-10 (DEV-174): image-build event path.
        if event_type == "ImageBuildCompleted":
            return TransitionResult(State.Imaged, Action.NoOp)
        if event_type == "ImageBuildFailed":
            if ci_build_retry_count < CI_BUILD_RETRY_CEILING:
                return TransitionResult(State.Merged, Action.RetriggerCI)
            return TransitionResult(State.Blocked, Action.Escalate)
        return TransitionResult(State.Merged, Action.NoOp)

    if current_state == State.Imaged:
        if event_type == "SkipDeploy":
            return TransitionResult(State.Closed, Action.Close)
        if event_type == "StartDeploy":
            return TransitionResult(State.Deployed, Action.Deploy)
        return TransitionResult(State.Imaged, Action.NoOp)

    # Default fallthrough
    return TransitionResult(current_state, Action.NoOp)
