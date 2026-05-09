"""Redis Streams event store with optimistic concurrency control."""

from typing import Any

GLOBAL_PIPELINE_STREAM = "stream:pipeline:events"


class VersionMismatchError(Exception):
    """Raised when XADD expected_version does not match actual stream length."""


class EventStore:
    """Append-only event store backed by Redis Streams.

    Optimistic concurrency is enforced via XLEN before every XADD.
    Every append dual-writes atomically to the per-story stream and the
    global pipeline stream (GLOBAL_PIPELINE_STREAM) via a Redis pipeline.
    """

    def __init__(self, redis_client: Any) -> None:
        self._redis = redis_client

    def append(
        self, stream_key: str, event: dict, expected_version: int
    ) -> int:
        """Append event to stream with optimistic concurrency check.

        Dual-writes atomically to stream_key AND GLOBAL_PIPELINE_STREAM via
        a Redis pipeline (MULTI/EXEC equivalent). Raises VersionMismatchError
        if current stream length != expected_version. Returns new version.
        """
        current = self._redis.xlen(stream_key)
        if current != expected_version:
            raise VersionMismatchError(
                f"Expected version {expected_version}, got {current} for {stream_key}"
            )
        pipe = self._redis.pipeline()
        pipe.xadd(stream_key, event)
        pipe.xadd(GLOBAL_PIPELINE_STREAM, event)
        pipe.execute()
        return current + 1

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
