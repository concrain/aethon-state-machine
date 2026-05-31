"""RetryPolicy — pure function mapping state+pass+retry to a dispatch Command."""

from dataclasses import dataclass

from aethon_state_machine.engine import StateMachineEngine

_DISPATCH_ACTIONS = frozenset(
    {"DispatchWorker1", "DispatchWorker2", "ReEnqueue"}
)


@dataclass(frozen=True)
class Command:
    """A dispatchable command produced by RetryPolicy.next()."""

    command_type: str
    expected_version: int


class RetryPolicy:
    """Maps (state, pass_, retry_count, rule_match) -> Command | None.

    Returns None when the transition yields an escalation or terminal action
    (Triage, Escalate, PushAndMerge, NoOp). Returns a Command for actions
    that require dispatching a worker.
    """

    def __init__(self, engine: StateMachineEngine) -> None:
        self._engine = engine

    def next(
        self,
        state: str,
        pass_: bool,
        retry_count: int,
        rule_match: str | None = None,
        expected_version: int = 0,
    ) -> "Command | None":
        """Compute the next dispatch command, or None if escalation is required."""
        context: dict = {"pass": pass_, "retry_count": retry_count}
        if rule_match is not None:
            context["rule_match"] = rule_match
        result = self._engine.transition(state, "", context)
        if result.action not in _DISPATCH_ACTIONS:
            return None
        return Command(command_type=result.action, expected_version=expected_version)
