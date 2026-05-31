"""LabelSyncer — projects state transitions to issue tracker labels.

Uses the aethon/infra/api/circuit-breaker ApiClient base for the
mutate → read-back → verify handshake (ADR-031, §25).

Generic: the engine does not know which issue tracker is used. The caller
provides mutate/read/verify callbacks via the sync_fn constructor parameter.
"""

from collections.abc import Callable
from typing import Any

from aethon.circuit_breaker import ApiClient
from aethon.circuit_breaker.circuit_breaker import CircuitBreaker


class UnmappedStateError(ValueError):
    """Raised when a state has no entry in the label map."""


def to_label(state: str, label_map: dict[str, str | None]) -> str | None:
    """Return the label for a state using the provided label map.

    Raises UnmappedStateError for unknown states.
    """
    if state not in label_map:
        raise UnmappedStateError(f"No label mapping for state: {state!r}")
    return label_map[state]


# Callback type: (entity_id, old_label, new_label) -> None
# The caller implements the actual API mutation + verification.
SyncFn = Callable[[str, str | None, str | None], None]


class LabelSyncer(ApiClient):
    """Applies label changes via a caller-provided sync function.

    label_map maps state strings to label strings (None = no label).
    sync_fn performs the actual mutation: (entity_id, old_label, new_label).
    """

    def __init__(
        self,
        label_map: dict[str, str | None],
        sync_fn: SyncFn,
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        super().__init__(circuit_breaker)
        self._label_map = label_map
        self._sync_fn = sync_fn

    def sync(self, entity_id: str, old_state: str | None, new_state: str) -> None:
        """Apply new_state label and remove old_state label.

        No-op when both old and new labels resolve to None.
        Idempotent: replaying the same event leaves labels unchanged.
        """
        new_label = to_label(new_state, self._label_map)
        old_label = to_label(old_state, self._label_map) if old_state else None
        if new_label is None and old_label is None:
            return
        self._sync_fn(entity_id, old_label, new_label)
