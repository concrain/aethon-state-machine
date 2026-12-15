"""Executor: atomic state transition via Redis CAS.

Every state change flows through execute_transition(). No other code
writes to the 'state' field of an entity hash.

The executor accepts a StateMachineEngine instance and delegates transition
evaluation to it. The engine loads its rules from a schema — the executor
does not know which states or actions exist.
"""

import logging
import time
from typing import Any

from aethon_state_machine.engine import StateMachineEngine, TransitionResult
from aethon_state_machine.event_store import EventStore
from collections.abc import Callable

logger = logging.getLogger(__name__)

# Lua CAS: swap state only if current value matches expected.
# Returns 1 on success, 0 on mismatch (state already moved).
_CAS_SCRIPT = """\
local current = redis.call("HGET", KEYS[1], "state")
if current == ARGV[1] then
    redis.call("HSET", KEYS[1], "state", ARGV[2], "updated_at", ARGV[3])
    return 1
end
return 0
"""


def execute_transition(
    redis_client: Any,
    event_store: EventStore,
    entity_id: str,
    event_type: str,
    *,
    engine: StateMachineEngine,
    hash_prefix: str,
    stream_prefix: str,
    context_fields: tuple[str, ...] = (),
    counter_fields: dict[str, str] | None = None,
    extra_context: dict[str, Any] | None = None,
    extra_fields: dict[str, str] | None = None,
    after: Callable[[str, str, str], None] | None = None,
) -> TransitionResult | None:
    """Execute a state transition: CAS -> hash write -> stream -> the caller's after hook.

    Returns TransitionResult on success, None if CAS failed (state moved).

    hash_prefix / stream_prefix: Redis key prefixes for hashes and streams.
    context_fields: field names to read from the hash and pass to the engine
      as transition context (e.g. ("retry_count", "ci_status")).
    extra_context: additional context key/values merged after hash reads.
    counter_fields: maps action names to hash field names for HINCRBY.
    """
    hash_key = f"{hash_prefix}{entity_id}"

    state, ctx = _read_state_and_context(redis_client, hash_key, context_fields)
    if state is None:
        return None

    if extra_context:
        ctx.update(extra_context)

    result = engine.transition(state, event_type, ctx)

    if result.next_state == state and result.action == "NoOp":
        return result

    ts = str(int(time.time()))
    if not _cas_state(redis_client, hash_key, state, result.next_state, ts):
        return None

    stream_key = f"{stream_prefix}{entity_id}"
    _commit(
        redis_client, event_store, hash_key, stream_key,
        entity_id, result, event_type, extra_fields, counter_fields or {}, ts,
    )
    _after(after, entity_id, state, result.next_state)

    logger.info(
        "execute_transition %s: %s -> %s (action=%s)",
        entity_id, state, result.next_state, result.action,
    )
    return result


def _read_state_and_context(
    redis_client: Any, hash_key: str, context_fields: tuple[str, ...],
) -> tuple[str | None, dict[str, Any]]:
    """Read state + context fields from Redis hash via single HMGET."""
    all_fields = ("state", *context_fields)
    values = redis_client.hmget(hash_key, *all_fields)
    raw_state = values[0]
    if raw_state is None:
        logger.error("execute_transition: no state hash for %s", hash_key)
        return None, {}
    state = raw_state.decode() if isinstance(raw_state, bytes) else str(raw_state)
    ctx: dict[str, Any] = {}
    for i, field in enumerate(context_fields):
        raw = values[i + 1]
        if raw is not None:
            val = raw.decode() if isinstance(raw, bytes) else str(raw)
            ctx[field] = int(val) if val.isdigit() else val
        else:
            ctx[field] = 0 if field.endswith("_count") else ""
    return state, ctx


def _cas_state(
    redis_client: Any, hash_key: str, expected: str, new: str, ts: str,
) -> bool:
    """Atomic CAS on state + updated_at fields. Returns True on success."""
    ok = redis_client.eval(_CAS_SCRIPT, 1, hash_key, expected, new, ts)
    if not ok:
        logger.info("CAS failed for %s: expected %s", hash_key, expected)
    return bool(ok)


def _commit(
    redis_client: Any,
    event_store: EventStore,
    hash_key: str,
    stream_key: str,
    entity_id: str,
    result: TransitionResult,
    event_type: str,
    extra_fields: dict[str, str] | None,
    counter_fields: dict[str, str],
    ts: str,
) -> None:
    """Write extra fields, increment counters, append event to stream."""
    _write_hash_fields(redis_client, hash_key, result.action, ts, extra_fields, counter_fields)
    event: dict[str, str] = {
        "event_type": event_type,
        "state": result.next_state,
        "entity_id": entity_id,
        "ts": ts,
    }
    if extra_fields:
        event.update(extra_fields)
    version = redis_client.xlen(stream_key)
    event_store.append(stream_key, event, expected_version=version)


def _write_hash_fields(
    redis_client: Any,
    hash_key: str,
    action: str,
    ts: str,
    extra_fields: dict[str, str] | None,
    counter_fields: dict[str, str],
) -> None:
    """Write timestamp + extra fields; increment counters for matching actions."""
    update: dict[str, str] = {"last_action_ts": ts}
    if extra_fields:
        update.update(extra_fields)
    redis_client.hset(hash_key, mapping=update)
    counter_field = counter_fields.get(action)
    if counter_field:
        redis_client.hincrby(hash_key, counter_field, 1)


def _after(
    hook: Callable[[str, str, str], None] | None,
    entity_id: str,
    old_state: str,
    new_state: str,
) -> None:
    """The caller's projection of a committed transition; its failure never undoes the transition."""
    if hook is None:
        return
    try:
        hook(entity_id, old_state, new_state)
    except Exception:
        logger.exception("after-transition hook failed for %s (%s -> %s); transition committed", entity_id, old_state, new_state)
