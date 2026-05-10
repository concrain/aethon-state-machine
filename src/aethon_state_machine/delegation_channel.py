"""ARCHITECT delegation channel — MANAGER→ARCHITECT delegations via Redis Streams.

Streams:
  aethon:architect_delegations  — MANAGER publishes DelegationRequest messages
  aethon:manager_responses      — ARCHITECT publishes DelegationResponse messages

DelegationRequest is built entirely from the Redis story hash — no live GitLab calls.
"""

import os
import time
from typing import Any

from typing_extensions import TypedDict

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

DELEGATION_STREAM = "aethon:architect_delegations"
RESPONSE_STREAM = "aethon:manager_responses"
RESPONSE_CONSUMER_GROUP = "cg:delegation_responder"

DELEGATION_TIMEOUT_MIN: int = int(os.environ.get("DELEGATION_TIMEOUT_MIN", "120"))

_VALID_RESOLUTIONS = frozenset({"actionable", "cannot_resolve"})

# ---------------------------------------------------------------------------
# Data contracts
# ---------------------------------------------------------------------------


class DelegationRequest(TypedDict):
    story_id: str
    title: str
    description: str
    acceptance_criteria: str
    state: str
    escalation_reason: str
    retry_count: str
    last_reason_code: str
    work_completed: str
    problems_outstanding: str
    escalation_history: str
    last_triage_resolution: str
    branch_name: str
    mr_iid: str


class DelegationResponse(TypedDict):
    story_id: str
    resolution: str   # "actionable" | "cannot_resolve"
    action_description: str


# ---------------------------------------------------------------------------
# Pure builders
# ---------------------------------------------------------------------------


def build_delegation_request(story_hash: dict[str, Any]) -> DelegationRequest:
    """Populate DelegationRequest from a Redis hash dict.

    Pure function — no Redis calls, no GitLab calls.
    """
    return DelegationRequest(
        story_id=str(story_hash.get("story_id", "")),
        title=str(story_hash.get("title", "")),
        description=str(story_hash.get("description", "")),
        acceptance_criteria=str(story_hash.get("acceptance_criteria", "")),
        state=str(story_hash.get("state", "")),
        escalation_reason=str(story_hash.get("last_reason_code", "")),
        retry_count=str(story_hash.get("retry_count", "0")),
        last_reason_code=str(story_hash.get("last_reason_code", "")),
        work_completed=str(story_hash.get("work_completed", "")),
        problems_outstanding=str(story_hash.get("problems_outstanding", "")),
        escalation_history=str(story_hash.get("escalation_history", "[]")),
        last_triage_resolution=str(story_hash.get("last_triage_resolution", "")),
        branch_name=str(story_hash.get("branch_name", "")),
        mr_iid=str(story_hash.get("mr_iid", "0")),
    )


def parse_delegation_response(raw: dict[str, Any]) -> DelegationResponse:
    """Parse a raw Redis Stream message into a DelegationResponse.

    Raises ValueError if resolution is not "actionable" or "cannot_resolve".
    """
    resolution = str(raw.get("resolution", ""))
    if resolution not in _VALID_RESOLUTIONS:
        raise ValueError(
            f"Invalid resolution {resolution!r}. "
            f"Must be one of: {sorted(_VALID_RESOLUTIONS)}"
        )
    return DelegationResponse(
        story_id=str(raw.get("story_id", "")),
        resolution=resolution,
        action_description=str(raw.get("action_description", "")),
    )


# ---------------------------------------------------------------------------
# Channel
# ---------------------------------------------------------------------------


class DelegationChannel:
    """Publish delegation requests and read ARCHITECT responses via Redis Streams."""

    def publish_request(
        self,
        redis_client: Any,
        story_id: str,
        story_hash: dict[str, Any],
    ) -> None:
        """Write DelegationRequest fields to the architect delegations stream.

        Also sets delegation_sent_ts in the story hash to the current Unix timestamp.
        """
        request = build_delegation_request(story_hash)
        fields: dict[str, str] = dict(request)
        redis_client.xadd(DELEGATION_STREAM, fields)
        ts = int(time.time())
        redis_client.hset(f"state:story:{story_id}", "delegation_sent_ts", str(ts))

    def _ensure_response_group(self, redis_client: Any, consumer_group: str) -> None:
        """Create consumer group at offset 0 if not already present (idempotent)."""
        try:
            redis_client.xgroup_create(
                RESPONSE_STREAM, consumer_group, id="0", mkstream=True
            )
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def _collect_responses(
        self, redis_client: Any, consumer_group: str, raw: list
    ) -> list[DelegationResponse]:
        """Parse raw xreadgroup entries and ack them. Returns parsed DelegationResponse list."""
        responses: list[DelegationResponse] = []
        ack_ids: list[str] = []
        for _stream, messages in raw:
            for msg_id, fields in messages:
                responses.append(parse_delegation_response(dict(fields)))
                ack_ids.append(msg_id)
        if ack_ids:
            redis_client.xack(RESPONSE_STREAM, consumer_group, *ack_ids)
        return responses

    def read_responses(
        self,
        redis_client: Any,
        consumer_group: str,
        consumer: str,
    ) -> list[DelegationResponse]:
        """Read pending responses from the manager_responses stream.

        Creates consumer group if absent (idempotent). Acknowledges messages after
        parsing so they leave the PEL.
        """
        self._ensure_response_group(redis_client, consumer_group)
        raw = redis_client.xreadgroup(
            consumer_group, consumer, {RESPONSE_STREAM: ">"}, count=10
        )
        if not raw:
            return []
        return self._collect_responses(redis_client, consumer_group, raw)


# ---------------------------------------------------------------------------
# Timeout query
# ---------------------------------------------------------------------------


def check_delegation_timeouts(
    redis_client: Any,
    story_ids: list[str],
) -> list[str]:
    """Return story IDs where delegation has timed out.

    For each story: reads delegation_sent_ts and state from the Redis hash.
    Returns story_id if state == "Architect_Delegated" AND
    now() - delegation_sent_ts > DELEGATION_TIMEOUT_MIN * 60 seconds.

    Pure query — does NOT emit events. Caller handles the timeout action.
    """
    timeout_secs = DELEGATION_TIMEOUT_MIN * 60
    now = int(time.time())
    timed_out: list[str] = []

    for story_id in story_ids:
        hash_key = f"state:story:{story_id}"
        state = redis_client.hget(hash_key, "state")
        if state != "Architect_Delegated":
            continue
        raw_ts = redis_client.hget(hash_key, "delegation_sent_ts")
        sent_ts = int(raw_ts) if raw_ts else 0
        if sent_ts > 0 and (now - sent_ts) > timeout_secs:
            timed_out.append(story_id)

    return timed_out
