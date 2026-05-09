"""RetryPolicy — pure function mapping state+pass+retry to a dispatch Command."""

from dataclasses import dataclass

from aethon_state_machine.transition import Action, RuleAction, State, transition

_DISPATCH_ACTIONS = frozenset(
    {Action.DispatchWorker1, Action.DispatchWorker2, Action.ReEnqueue}
)


@dataclass(frozen=True)
class Command:
    """A dispatchable command produced by RetryPolicy.next()."""

    command_type: str
    expected_version: int


class RetryPolicy:
    """Maps (state, pass_, retry_count, rule_match) → Command | None.

    Returns None when the transition yields an escalation or terminal action
    (Triage, Escalate, PushAndMerge, NoOp). Returns a Command for actions
    that require dispatching a worker (DispatchWorker1, DispatchWorker2,
    ReEnqueue).
    """

    @staticmethod
    def next(
        state: State,
        pass_: bool,
        retry_count: int,
        rule_match: RuleAction | None = None,
        expected_version: int = 0,
    ) -> "Command | None":
        """Compute the next dispatch command, or None if escalation is required."""
        result = transition(
            current_state=state,
            event_type="",
            pass_=pass_,
            retry_count=retry_count,
            rule_match=rule_match,
        )
        if result.action not in _DISPATCH_ACTIONS:
            return None
        return Command(command_type=result.action.value, expected_version=expected_version)
