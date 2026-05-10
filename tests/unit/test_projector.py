"""Unit tests for Projector — HSET logic and optional label syncer wiring."""

from unittest.mock import MagicMock, call

from aethon_state_machine.label_syncer import UnmappedStateError, _to_label
from aethon_state_machine.projector import Projector
from aethon_state_machine.transition import State


# ---------------------------------------------------------------------------
# Helper: build a Projector with mocked Redis and EventStore
# ---------------------------------------------------------------------------


def _make_projector(
    old_state: str | None = None,
    syncer: MagicMock | None = None,
) -> tuple[Projector, MagicMock]:
    redis = MagicMock()
    redis.hget.return_value = old_state
    store = MagicMock()
    return Projector(redis_client=redis, event_store=store, syncer=syncer), redis


# ---------------------------------------------------------------------------
# apply() — HSET logic (existing behaviour preserved)
# ---------------------------------------------------------------------------


def test_apply_writes_known_fields_to_hash() -> None:
    projector, redis = _make_projector()
    event = {"state": "Testing", "retry_count": 1, "unknown_field": "ignored"}
    projector.apply("DEV-157", event)
    redis.hset.assert_called_once_with(
        "state:story:DEV-157",
        mapping={"state": "Testing", "retry_count": 1},
    )


def test_apply_skips_hset_when_no_known_fields() -> None:
    projector, redis = _make_projector()
    projector.apply("DEV-157", {"unknown": "only"})
    redis.hset.assert_not_called()


# ---------------------------------------------------------------------------
# apply() — syncer wiring (AC-2)
# ---------------------------------------------------------------------------


def test_apply_calls_syncer_with_old_and_new_state() -> None:
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="In_Progress", syncer=syncer)
    projector.apply("DEV-157", {"state": "Testing"})
    syncer.sync.assert_called_once_with("DEV-157", "In_Progress", "Testing")


def test_apply_no_syncer_does_not_error() -> None:
    projector, _ = _make_projector(old_state=None, syncer=None)
    projector.apply("DEV-157", {"state": "Testing"})  # no AttributeError


def test_apply_skips_syncer_when_event_has_no_state() -> None:
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="Testing", syncer=syncer)
    projector.apply("DEV-157", {"retry_count": 2})
    syncer.sync.assert_not_called()


# ---------------------------------------------------------------------------
# Changes_Needed label applied then auto-advance label applied (AC-8)
# ---------------------------------------------------------------------------


def test_testing_to_changes_needed_label_applied() -> None:
    """When Testing → Changes_Needed, syncer receives 'Changes Needed' label."""
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="Testing", syncer=syncer)
    projector.apply("DEV-157", {"state": "Changes_Needed"})
    syncer.sync.assert_called_once_with("DEV-157", "Testing", "Changes_Needed")


def test_changes_needed_to_in_progress_label_applied() -> None:
    """When Changes_Needed → In_Progress (auto-advance), syncer sees both states."""
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="Changes_Needed", syncer=syncer)
    projector.apply("DEV-157", {"state": "In_Progress"})
    syncer.sync.assert_called_once_with("DEV-157", "Changes_Needed", "In_Progress")


# ---------------------------------------------------------------------------
# _to_label() — state → label map (AC-9, AC-10)
# ---------------------------------------------------------------------------


def test_to_label_in_progress() -> None:
    assert _to_label("In_Progress") == "In Progress"


def test_to_label_changes_needed() -> None:
    assert _to_label("Changes_Needed") == "Changes Needed"


def test_to_label_closed_returns_none() -> None:
    assert _to_label("Closed") is None


def test_to_label_abandoned_returns_none() -> None:
    assert _to_label("Abandoned") is None


def test_to_label_unknown_raises_unmapped_state_error() -> None:
    try:
        _to_label("UnknownXYZ")
        assert False, "Expected UnmappedStateError"
    except UnmappedStateError as exc:
        assert "UnknownXYZ" in str(exc)


def test_all_states_are_mapped() -> None:
    """No State enum value may be missing from the label map (AC-9)."""
    for state in State:
        _to_label(state.value)  # must not raise UnmappedStateError


# ---------------------------------------------------------------------------
# WorkerVerdictMalformed handling (DEV-175 AC-7)
# ---------------------------------------------------------------------------


def test_apply_worker_verdict_malformed_sets_pass_false_and_reason_code() -> None:
    """WorkerVerdictMalformed → sets pass=false + last_reason_code=malformed_verdict."""
    projector, redis = _make_projector()
    event = {
        "event_type": "WorkerVerdictMalformed",
        "story_id": "DEV-175",
        "dlq_entry_id": "1234-0",
        "error_summary": "JSON parse error",
    }
    projector.apply("DEV-175", event)
    redis.hset.assert_called_once_with(
        "state:story:DEV-175",
        mapping={"pass": "false", "last_reason_code": "malformed_verdict"},
    )


def test_apply_worker_verdict_malformed_returns_early_no_state_change() -> None:
    """WorkerVerdictMalformed does not touch other fields or call syncer.sync."""
    syncer = MagicMock()
    projector, redis = _make_projector(syncer=syncer)
    event = {"event_type": "WorkerVerdictMalformed", "state": "Testing"}
    projector.apply("DEV-175", event)
    # Only one hset call with the two malformed fields — state field ignored
    redis.hset.assert_called_once()
    args = redis.hset.call_args
    assert args.kwargs["mapping"] == {"pass": "false", "last_reason_code": "malformed_verdict"}
    syncer.sync.assert_not_called()
