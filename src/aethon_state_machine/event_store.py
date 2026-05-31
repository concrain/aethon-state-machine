"""Redis Streams event store with optimistic concurrency control."""

from typing import Any

# Lua script: atomic version check + XADD (Gap 6 fix, Decision B).
# KEYS[1] = primary stream, KEYS[2] = optional global stream
# ARGV[1] = expected version (stream length)
# Remaining ARGV = flattened key/value pairs for the event
_APPEND_SCRIPT = """\
local current = redis.call("XLEN", KEYS[1])
if current ~= tonumber(ARGV[1]) then
    return redis.error_reply(
        "VERSION_MISMATCH:" .. tostring(current) .. ":" .. ARGV[1] .. ":" .. KEYS[1]
    )
end
redis.call("XADD", KEYS[1], "*", unpack(ARGV, 2))
if #KEYS > 1 then
    redis.call("XADD", KEYS[2], "*", unpack(ARGV, 2))
end
return current + 1
"""


class VersionMismatchError(Exception):
    """Raised when XADD expected_version does not match actual stream length."""


class EventStore:
    """Append-only event store backed by Redis Streams.

    Optimistic concurrency is enforced atomically via a Lua script that
    checks XLEN and appends in a single Redis evaluation. If a global
    stream is configured, every append dual-writes to both streams.
    """

    def __init__(self, redis_client: Any, global_stream: str | None = None) -> None:
        self._redis = redis_client
        self._global_stream = global_stream

    def append(
        self, stream_key: str, event: dict, expected_version: int
    ) -> int:
        """Append event to stream with atomic version check (Lua script).

        If global_stream is configured, dual-writes atomically to both streams.
        Raises VersionMismatchError if current stream length != expected_version.
        Returns new version.
        """
        flat_args: list[str] = [str(expected_version)]
        for k, v in event.items():
            flat_args.append(str(k))
            flat_args.append(str(v))
        try:
            num_keys = 2 if self._global_stream else 1
            keys = [stream_key, self._global_stream] if self._global_stream else [stream_key]
            result = self._redis.eval(
                _APPEND_SCRIPT, num_keys, *keys, *flat_args,
            )
        except Exception as exc:
            msg = str(exc)
            if "VERSION_MISMATCH" in msg:
                # Format: VERSION_MISMATCH:got:expected:stream:key:name
                parts = msg.split(":", 3)
                got = parts[1] if len(parts) > 1 else "?"
                expected = parts[2] if len(parts) > 2 else "?"
                key = parts[3] if len(parts) > 3 else stream_key
                raise VersionMismatchError(
                    f"Expected version {expected}, got {got} for {key}"
                ) from exc
            raise
        return int(result)

    def read_group(
        self,
        stream_key: str,
        group: str,
        consumer: str,
        count: int = 10,
    ) -> list[dict]:
        """Read pending events from consumer group.

        Returns list of parsed event dicts (message_id included under '_id').
        """
        raw = self._redis.xreadgroup(
            group, consumer, {stream_key: ">"}, count=count
        )
        if not raw:
            return []
        results = []
        for _stream, messages in raw:
            for msg_id, fields in messages:
                entry = dict(fields)
                entry["_id"] = msg_id
                results.append(entry)
        return results

    def create_group(self, stream_key: str, group: str) -> None:
        """Create consumer group, idempotent (ignores BUSYGROUP error)."""
        try:
            self._redis.xgroup_create(stream_key, group, id="0", mkstream=True)
        except Exception as exc:
            if "BUSYGROUP" not in str(exc):
                raise

    def ack(self, stream_key: str, group: str, *message_ids: str) -> None:
        """Acknowledge messages so they leave the PEL."""
        if message_ids:
            self._redis.xack(stream_key, group, *message_ids)
