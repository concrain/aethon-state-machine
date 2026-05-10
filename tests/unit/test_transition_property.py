"""Property-based and fuzz tests for transition() — AC-1 through AC-5."""

from hypothesis import given, settings
from hypothesis import strategies as st

from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)

# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

_states = st.sampled_from(list(State))
_rule_matches = st.one_of(st.none(), st.sampled_from(list(RuleAction)))
_retry_counts = st.integers(min_value=0, max_value=10)
_event_types = st.text(min_size=0, max_size=64)


# ---------------------------------------------------------------------------
# AC-1: transition() never raises for any valid input
# ---------------------------------------------------------------------------


@given(
    state=_states,
    event_type=_event_types,
    pass_=st.booleans(),
    retry_count=_retry_counts,
    rule_match=_rule_matches,
)
@settings(max_examples=500)
def test_transition_never_raises(
    state: State,
    event_type: str,
    pass_: bool,
    retry_count: int,
    rule_match: RuleAction | None,
) -> None:
    """Any valid input must produce a TransitionResult — never an exception."""
    result = transition(state, event_type, pass_=pass_, retry_count=retry_count,
                        rule_match=rule_match)
    assert isinstance(result, TransitionResult)
    assert isinstance(result.next_state, State)
    assert isinstance(result.action, Action)


# ---------------------------------------------------------------------------
# AC-2: transition() is deterministic — same inputs always yield same output
# ---------------------------------------------------------------------------


@given(
    state=_states,
    event_type=_event_types,
    pass_=st.booleans(),
    retry_count=_retry_counts,
    rule_match=_rule_matches,
)
@settings(max_examples=500)
def test_transition_is_deterministic(
    state: State,
    event_type: str,
    pass_: bool,
    retry_count: int,
    rule_match: RuleAction | None,
) -> None:
    """Calling transition() twice with identical args must return identical results."""
    first = transition(state, event_type, pass_=pass_, retry_count=retry_count,
                       rule_match=rule_match)
    second = transition(state, event_type, pass_=pass_, retry_count=retry_count,
                        rule_match=rule_match)
    assert first.next_state == second.next_state
    assert first.action == second.action


# ---------------------------------------------------------------------------
# AC-3: retry exhaustion — In_Progress + pass_=False ends at Manager_Triage
# ---------------------------------------------------------------------------


def test_retry_exhaustion_sequence_ends_at_manager_triage() -> None:
    """retry_count 0→3 with pass_=False from In_Progress terminates at Manager_Triage."""
    state = State.In_Progress
    for retry_count in range(3):
        result = transition(state, "Worker1Completed", pass_=False,
                            retry_count=retry_count)
        assert result.next_state == State.In_Progress, (
            f"Expected In_Progress at retry_count={retry_count}, "
            f"got {result.next_state}"
        )
        assert result.action == Action.DispatchWorker1

    result = transition(state, "Worker1Completed", pass_=False, retry_count=3)
    assert result.next_state == State.Manager_Triage
    assert result.action == Action.Triage


# ---------------------------------------------------------------------------
# AC-4: ESCALATE_FOUNDER short-circuits to Founder_Escalated from any state
# ---------------------------------------------------------------------------


@given(state=_states, retry_count=_retry_counts, event_type=_event_types)
@settings(max_examples=200)
def test_escalate_founder_from_any_state(
    state: State, retry_count: int, event_type: str
) -> None:
    """ESCALATE_FOUNDER must short-circuit to Founder_Escalated regardless of state."""
    result = transition(state, event_type, pass_=False, retry_count=retry_count,
                        rule_match=RuleAction.ESCALATE_FOUNDER)
    assert result.next_state == State.Founder_Escalated
    assert result.action == Action.Escalate


# ---------------------------------------------------------------------------
# AC-5: Fuzz — malformed verdict strings don't crash registry.match()
# ---------------------------------------------------------------------------


def test_registry_match_survives_random_bytes() -> None:
    """Random byte strings as reason_code/details must not crash registry.match()."""
    from aethon_rule_registry.registry import RuleRegistry

    registry = RuleRegistry(rules=[])
    payloads = [
        b"\x00\xff\xfe",
        b"\x80\x81\x82",
        b"",
        b"\n\r\t",
        b"\xed\xa0\x80",  # surrogate pair
    ]
    for raw in payloads:
        reason = raw.decode("utf-8", errors="replace")
        result = registry.match(reason_code=reason, details=reason)
        assert result is None


@given(
    reason=st.binary(min_size=0, max_size=128),
    details=st.binary(min_size=0, max_size=128),
)
@settings(max_examples=300)
def test_registry_match_fuzz(reason: bytes, details: bytes) -> None:
    """Hypothesis-generated binary inputs must not crash registry.match()."""
    from aethon_rule_registry.registry import RuleRegistry

    registry = RuleRegistry(rules=[])
    reason_str = reason.decode("utf-8", errors="replace")
    details_str = details.decode("utf-8", errors="replace")
    result = registry.match(reason_code=reason_str, details=details_str)
    assert result is None
