"""Executor: the single SSOT function for all pipeline state transitions.

ADR-051 Amendment 001. Every state change in the pipeline flows through
execute_transition(). No other code writes to the 'state' field of a
story hash.
"""

import logging
import time
from dataclasses import dataclass
from typing import Any

from aethon_state_machine.event_store import EventStore
from aethon_state_machine.label_syncer import GitLabLabelSyncer
from aethon_state_machine.story_hash import validate_fields
from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)

logger = logging.getLogger(__name__)

_STATE_HASH_PREFIX = "state:story:"
_STREAM_PREFIX = "stream:story:"

# Lua CAS: swap state only if current value matches expected.
# Returns 1 on success, 0 on mismatch (state already moved).
_CAS_SCRIPT = """\
local current = redis.call("HGET", KEYS[1], "state")
if current == ARGV[1] then
    redis.call("HSET", KEYS[1], "state", ARGV[2])
    return 1
end
return 0
"""


@dataclass(frozen=True, slots=True)
class _Context:
    """Snapshot of story state read from Redis before transition."""

    state: State
    state_str: str
    retry_count: int
    ci_status: str
    ci_build_retry_count: int


def execute_transition(
    redis_client: Any,
    event_store: EventStore,
    story_id: str,
    event_type: str,
    *,
    pass_: bool = False,
    extra_fields: dict[str, str] | None = None,
    label_syncer: GitLabLabelSyncer | None = None,
    rule_match: RuleAction | None = None,
) -> TransitionResult | None:
    """Execute a state transition: CAS -> hash write -> stream -> label sync.

    Returns TransitionResult on success, None if CAS failed (state moved).
    Callers use result.action to decide dispatch (DispatchWorker1, etc.).
    """
    hash_key = f"{_STATE_HASH_PREFIX}{story_id}"
    ctx = _read_context(redis_client, hash_key)
    if ctx is None:
        return None

    result = transition(
        current_state=ctx.state,
        event_type=event_type,
        pass_=pass_,
        retry_count=ctx.retry_count,
        rule_match=rule_match,
        ci_status=ctx.ci_status,
        ci_build_retry_count=ctx.ci_build_retry_count,
    )

    if result.next_state == ctx.state and result.action == Action.NoOp:
        return result

    if not _cas_state(redis_client, hash_key, ctx.state_str, result.next_state.value):
        return None

    stream_key = f"{_STREAM_PREFIX}{story_id}"
    _commit(
        redis_client, event_store, hash_key, stream_key,
        story_id, result, event_type, pass_, extra_fields,
    )
    _sync_labels(label_syncer, story_id, ctx.state_str, result.next_state.value)

    logger.info(
        "execute_transition %s: %s -> %s (action=%s)",
        story_id, ctx.state_str, result.next_state.value, result.action.value,
    )
    return result


def _read_context(redis_client: Any, hash_key: str) -> _Context | None:
    """Read state + counters from Redis hash. Returns None if no hash."""
    raw = redis_client.hget(hash_key, "state")
    if raw is None:
        logger.error("execute_transition: no state hash for %s", hash_key)
        return None
    state_str = raw.decode() if isinstance(raw, bytes) else str(raw)
    return _Context(
        state=State(state_str),
        state_str=state_str,
        retry_count=_read_int(redis_client, hash_key, "retry_count"),
        ci_status=_read_str(redis_client, hash_key, "ci_status"),
        ci_build_retry_count=_read_int(redis_client, hash_key, "ci_build_retry_count"),
    )


def _cas_state(
    redis_client: Any, hash_key: str, expected: str, new: str,
) -> bool:
    """Atomic CAS on state field. Returns True on success."""
    ok = redis_client.eval(_CAS_SCRIPT, 1, hash_key, expected, new)
    if not ok:
        logger.info("CAS failed for %s: expected %s", hash_key, expected)
    return bool(ok)


def _commit(
    redis_client: Any,
    event_store: EventStore,
    hash_key: str,
    stream_key: str,
    story_id: str,
    result: TransitionResult,
    event_type: str,
    pass_: bool,
    extra_fields: dict[str, str] | None,
) -> None:
    """Write extra fields, increment counters, append event to stream."""
    ts = str(int(time.time()))
    _write_hash_fields(redis_client, hash_key, result.action, ts, extra_fields)
    event = _build_event(story_id, event_type, result.next_state.value, pass_, ts, extra_fields)
    version = redis_client.xlen(stream_key)
    event_store.append(stream_key, event, expected_version=version)


def _write_hash_fields(
    redis_client: Any,
    hash_key: str,
    action: Action,
    ts: str,
    extra_fields: dict[str, str] | None,
) -> None:
    """Write timestamp + extra fields; increment counters for retries."""
    update: dict[str, str] = {"last_action_ts": ts}
    if extra_fields:
        update.update(extra_fields)
    validate_fields(update)
    redis_client.hset(hash_key, mapping=update)
    if action == Action.ReEnqueue:
        redis_client.hincrby(hash_key, "retry_count", 1)
    if action == Action.RetriggerCI:
        redis_client.hincrby(hash_key, "ci_build_retry_count", 1)


def _build_event(
    story_id: str,
    event_type: str,
    new_state: str,
    pass_: bool,
    ts: str,
    extra_fields: dict[str, str] | None,
) -> dict[str, str]:
    """Build event dict for stream append."""
    event: dict[str, str] = {
        "event_type": event_type,
        "state": new_state,
        "story_id": story_id,
        "pass": str(pass_).lower(),
        "ts": ts,
    }
    if extra_fields:
        event.update(extra_fields)
    return event


def _sync_labels(
    syncer: GitLabLabelSyncer | None,
    story_id: str,
    old_state: str,
    new_state: str,
) -> None:
    """Fire-and-forget label projection. Non-fatal."""
    if syncer is None:
        return
    try:
        syncer.sync(story_id, old_state, new_state)
    except Exception:
        logger.exception(
            "Label sync failed for %s (%s -> %s); transition committed",
            story_id, old_state, new_state,
        )


def _read_int(redis_client: Any, hash_key: str, field: str) -> int:
    """Read integer field from hash, default 0."""
    raw = redis_client.hget(hash_key, field)
    return int(raw) if raw is not None else 0


def _read_str(redis_client: Any, hash_key: str, field: str) -> str:
    """Read string field from hash, default empty."""
    raw = redis_client.hget(hash_key, field)
    if raw is None:
        return ""
    return raw.decode() if isinstance(raw, bytes) else str(raw)
