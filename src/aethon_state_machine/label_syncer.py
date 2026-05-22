"""GitLabLabelSyncer — projects state transitions to GitLab issue labels.

Uses the aethon/infra/api/circuit-breaker ApiClient base for the
mutate → read-back → verify handshake (ADR-031, §25).
"""

from typing import Any

from aethon.circuit_breaker import ApiClient
from aethon.circuit_breaker.circuit_breaker import CircuitBreaker

from aethon_state_machine.transition import State

_STATE_HASH_PREFIX = "state:story:"

# Maps every pipeline state to its GitLab label (None = no label to apply).
# Public — canonical SSOT for state-to-label mapping (§22, DEV-301).
LABEL_MAP: dict[State, str | None] = {
    State.open: None,
    State.backlog: "Backlog",
    State.in_progress: "In Progress",
    State.testing: "Testing",
    State.changes_needed: "Changes Needed",
    State.verified: "Verified",
    State.merged: "Merged",
    State.imaged: "Imaged",
    State.deployed: "Deployed",
    State.blocked: "Blocked",
    State.manager_triage: "Manager Triage",
    State.architect_delegated: "Architect Delegated",
    State.founder_escalated: "Founder Escalated",
    State.closed: None,
    State.abandoned: None,
}


class UnmappedStateError(ValueError):
    """Raised when a state has no entry in the label map."""


def to_label(state: State | str) -> str | None:
    """Return the GitLab label for a pipeline state (enum or string).

    Raises UnmappedStateError for unknown states.
    """
    try:
        key = state if isinstance(state, State) else State(state)
        return LABEL_MAP[key]
    except (ValueError, KeyError):
        raise UnmappedStateError(f"No label mapping for state: {state!r}")


class GitLabLabelSyncer(ApiClient):
    """Applies GitLab label changes as a handshake-verified mutation.

    The gitlab_client must implement:
      sync_labels(project_path, issue_iid, remove_label, add_label) -> None
      get_labels(project_path, issue_iid) -> list[str]

    Labels for terminal states (Closed, Abandoned, Open) are None — sync
    removes the old label only and does not add a new one.
    """

    def __init__(
        self,
        gitlab_client: Any,
        redis_client: Any,
        circuit_breaker: CircuitBreaker | None = None,
    ) -> None:
        super().__init__(circuit_breaker)
        self._gitlab = gitlab_client
        self._redis = redis_client

    def sync(self, story_id: str, old_state: str | None, new_state: str) -> None:
        """Apply new_state label and remove old_state label; read-back verify.

        No-op when both old and new labels resolve to None (e.g. Closed → Abandoned).
        Idempotent: replaying the same event leaves labels unchanged.
        """
        new_label = to_label(new_state)
        old_label = to_label(old_state) if old_state else None
        if new_label is None and old_label is None:
            return

        project_path = self._redis.hget(f"{_STATE_HASH_PREFIX}{story_id}", "gitlab_project_path")
        issue_iid = int(self._redis.hget(f"{_STATE_HASH_PREFIX}{story_id}", "gitlab_issue_iid"))

        self._mutate_and_verify(
            mutate=lambda: self._gitlab.sync_labels(project_path, issue_iid, old_label, new_label),
            read=lambda: self._gitlab.get_labels(project_path, issue_iid),
            expected=lambda labels: (
                (new_label is None or new_label in labels)
                and (old_label is None or old_label not in labels)
            ),
            context=f"label sync {story_id}: {old_state!r} → {new_state!r}",
        )
