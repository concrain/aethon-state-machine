"""Unit tests for Projector — HSET logic and optional label syncer wiring."""

from pathlib import Path
from unittest.mock import MagicMock, call

from aethon_state_machine.engine import StateMachineEngine
from aethon_state_machine.label_syncer import UnmappedStateError, to_label
from aethon_state_machine.projector import Projector

_FIXTURE = Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml"
_HASH_PREFIX = "state:story:"

# Test fixture: pipeline direct fields (matches canonical schema)
_DIRECT_FIELDS = (
    "version", "last_action_ts", "retry_count", "pass", "last_reason_code",
    "work_completed", "problems_outstanding", "graphify_ref",
    "branch_name", "mr_iid", "ci_status",
)

# Test fixture: pipeline label map (matches canonical schema)
_LABEL_MAP: dict[str, str | None] = {
    "open": None, "backlog": "Backlog", "in_progress": "In Progress",
    "testing": "Testing", "changes_needed": "Changes Needed",
    "verified": "Verified", "merged": "Merged", "imaged": "Imaged",
    "deployed": "Deployed", "blocked": "Blocked",
    "manager_triage": "Manager Triage",
    "architect_delegated": "Architect Delegated",
    "founder_escalated": "Founder Escalated",
    "closed": None, "abandoned": None,
}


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
    return Projector(
        redis_client=redis, event_store=store,
        direct_fields=_DIRECT_FIELDS, hash_prefix=_HASH_PREFIX, syncer=syncer,
    ), redis


# ---------------------------------------------------------------------------
# apply() — HSET logic (existing behaviour preserved)
# ---------------------------------------------------------------------------


def test_apply_writes_known_fields_to_hash() -> None:
    projector, redis = _make_projector()
    event = {"state": "testing", "retry_count": 1, "unknown_field": "ignored"}
    projector.apply("DEV-157", event)
    # "state" is NOT in _DIRECT_FIELDS (Decision A) — only retry_count written
    redis.hset.assert_called_once_with(
        "state:story:DEV-157",
        mapping={"retry_count": 1},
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
    projector, _ = _make_projector(old_state="in_progress", syncer=syncer)
    projector.apply("DEV-157", {"state": "testing"})
    syncer.sync.assert_called_once_with("DEV-157", "in_progress", "testing")


def test_apply_no_syncer_does_not_error() -> None:
    projector, _ = _make_projector(old_state=None, syncer=None)
    projector.apply("DEV-157", {"state": "testing"})  # no AttributeError


def test_apply_skips_syncer_when_event_has_no_state() -> None:
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="testing", syncer=syncer)
    projector.apply("DEV-157", {"retry_count": 2})
    syncer.sync.assert_not_called()


# ---------------------------------------------------------------------------
# Changes_Needed label applied then auto-advance label applied (AC-8)
# ---------------------------------------------------------------------------


def test_testing_to_changes_needed_label_applied() -> None:
    """When Testing → Changes_Needed, syncer receives 'Changes Needed' label."""
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="testing", syncer=syncer)
    projector.apply("DEV-157", {"state": "changes_needed"})
    syncer.sync.assert_called_once_with("DEV-157", "testing", "changes_needed")


def test_changes_needed_to_in_progress_label_applied() -> None:
    """When Changes_Needed → In_Progress (auto-advance), syncer sees both states."""
    syncer = MagicMock()
    projector, _ = _make_projector(old_state="changes_needed", syncer=syncer)
    projector.apply("DEV-157", {"state": "in_progress"})
    syncer.sync.assert_called_once_with("DEV-157", "changes_needed", "in_progress")


# ---------------------------------------------------------------------------
# to_label() — state → label map (AC-9, AC-10)
# ---------------------------------------------------------------------------


def testto_label_in_progress() -> None:
    assert to_label("in_progress", _LABEL_MAP) == "In Progress"


def testto_label_changes_needed() -> None:
    assert to_label("changes_needed", _LABEL_MAP) == "Changes Needed"


def testto_label_closed_returns_none() -> None:
    assert to_label("closed", _LABEL_MAP) is None


def testto_label_abandoned_returns_none() -> None:
    assert to_label("abandoned", _LABEL_MAP) is None


def testto_label_unknown_raises_unmapped_state_error() -> None:
    try:
        to_label("UnknownXYZ", _LABEL_MAP)
        assert False, "Expected UnmappedStateError"
    except UnmappedStateError as exc:
        assert "UnknownXYZ" in str(exc)


def test_all_states_are_mapped() -> None:
    """No state in the schema may be missing from the label map (AC-9)."""
    engine = StateMachineEngine.from_file(_FIXTURE)
    for state in engine.schema.states:
        to_label(state, _LABEL_MAP)  # must not raise UnmappedStateError
