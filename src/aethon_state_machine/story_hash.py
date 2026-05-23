"""StoryHash — 33-field Redis hash schema for pipeline story state.

Every component that reads or writes a story hash imports from this module.
Writing an undeclared field raises StoryHashFieldError (AC-6).
"""

import json
from typing import Any, TypedDict

# ---------------------------------------------------------------------------
# Schema declaration
# ---------------------------------------------------------------------------

DESCRIPTION_CAP = 50 * 1024   # 50 KB
MR_DIFF_CAP = 200 * 1024      # 200 KB

_QUEUE_KEY = "story:queue"
_STREAM_TRIM_MAXLEN = 10_000


class StoryHash(TypedDict, total=False):
    # Identity fields (set at intake by EnqueueStory)
    story_id: str
    type: str
    gitlab_issue_iid: int
    gitlab_project_path: str
    title: str
    description: str
    acceptance_criteria: str
    # State machine fields (Projector on every event)
    state: str
    version: int
    last_action_ts: int
    # Retry and verdict fields
    retry_count: int
    ci_build_retry_count: int
    # 'pass' is a Python keyword — stored as string key "pass" in Redis
    pass_: bool
    last_reason_code: str
    work_completed: str
    problems_outstanding: str
    graphify_ref: str
    # Git and MR fields
    branch_name: str
    mr_iid: int
    merge_commit_sha: str
    mr_diff: str
    # CI and image fields
    ci_status: str
    image_required: bool
    image_sha: str
    image_status: str
    # Deploy fields
    deploy_required: bool
    deploy_target_ip: str
    deploy_sha: str
    # Block fields
    block_reason: str   # dependency | runtime | timeout | escalation
    # Escalation fields
    escalation_history: str   # JSON list: [{ts, reason, delegated_to}, ...]
    delegation_sent_ts: int
    last_triage_resolution: str
    # Pipeline-enriched fields (written at promote, read by workers — ADR-051)
    issue_title: str
    issue_description: str
    service_repo: str
    complexity: str
    story_type: str
    # Error fields
    merge_conflict_details: str
    merged_routing_error: str


# Derived once at module load — source of truth for field validation.
# "pass_" is the TypedDict alias for the Redis key "pass" (Python keyword clash).
# Strip "pass_" and replace with "pass" so validate_fields only accepts the
# actual Redis key name, not the Python alias.
DECLARED_FIELDS: frozenset[str] = (frozenset(StoryHash.__annotations__) - {"pass_"}) | {"pass"}


class StoryHashFieldError(Exception):
    """Raised when a write targets a field not declared in StoryHash."""


# ---------------------------------------------------------------------------
# Field validation
# ---------------------------------------------------------------------------


def validate_fields(mapping: dict[str, Any]) -> None:
    """Raise StoryHashFieldError if any key in mapping is not declared."""
    unknown = set(mapping.keys()) - DECLARED_FIELDS
    if unknown:
        raise StoryHashFieldError(f"Undeclared StoryHash field(s): {sorted(unknown)}")


# ---------------------------------------------------------------------------
# Hash initialisation
# ---------------------------------------------------------------------------


def _default_fields() -> dict[str, str]:
    """Non-identity story hash fields with their initial values."""
    defaults: dict[str, str] = {
        "state": "open",
        "version": "0",
        "last_action_ts": "0",
        "retry_count": "0",
        "ci_build_retry_count": "0",
        "pass": "false",
        "mr_iid": "0",
        "image_required": "false",
        "deploy_required": "false",
        "escalation_history": "[]",
        "delegation_sent_ts": "0",
    }
    defaults.update(dict.fromkeys([
        "last_reason_code", "work_completed", "problems_outstanding", "graphify_ref",
        "branch_name", "merge_commit_sha", "mr_diff", "ci_status",
        "image_sha", "image_status", "deploy_target_ip", "deploy_sha",
        "block_reason", "last_triage_resolution", "merge_conflict_details", "merged_routing_error",
        "issue_title", "issue_description", "service_repo", "complexity", "story_type",
    ], ""))
    return defaults


def initial_hash(
    story_id: str,
    story_type: str,
    gitlab_issue_iid: int,
    gitlab_project_path: str,
    title: str,
    description: str,
    acceptance_criteria: str,
) -> dict[str, str]:
    """Return a flat str→str dict for Redis HMSET at EnqueueStory.

    All declared fields present; non-identity fields default via _default_fields().
    description is truncated at DESCRIPTION_CAP bytes if over the cap.
    """
    desc = truncate_field(description, DESCRIPTION_CAP, gitlab_issue_iid)
    return {
        "story_id": story_id,
        "type": story_type,
        "gitlab_issue_iid": str(gitlab_issue_iid),
        "gitlab_project_path": gitlab_project_path,
        "title": title,
        "description": desc,
        "acceptance_criteria": acceptance_criteria,
        **_default_fields(),
    }


# ---------------------------------------------------------------------------
# Field helpers
# ---------------------------------------------------------------------------


def truncate_field(value: str, cap: int, iid: int) -> str:
    """Truncate value to cap bytes (UTF-8) with a GitLab reference marker."""
    encoded = value.encode("utf-8")
    if len(encoded) <= cap:
        return value
    marker = f"\n[TRUNCATED — see GitLab issue {iid}]"
    truncated = encoded[:cap].decode("utf-8", errors="ignore")
    return truncated + marker


def append_escalation_history(
    current_json: str, ts: int, reason: str, delegated_to: str
) -> str:
    """Append one entry to the escalation_history JSON list and return updated JSON."""
    history: list[dict[str, Any]] = json.loads(current_json) if current_json else []
    history.append({"ts": ts, "reason": reason, "delegated_to": delegated_to})
    return json.dumps(history)


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------


def close_story(redis: Any, story_id: str) -> None:
    """Tear down all Redis state for a completed or abandoned story.

    Steps (in order, each idempotent):
      1. DEL state:story:{story_id}
      2. ZREM story:queue {story_id}
      3. XTRIM stream:story:{story_id} MAXLEN ~10000
    """
    hash_key = f"state:story:{story_id}"
    stream_key = f"stream:story:{story_id}"
    redis.delete(hash_key)
    redis.zrem(_QUEUE_KEY, story_id)
    redis.xtrim(stream_key, maxlen=_STREAM_TRIM_MAXLEN, approximate=True)
