"""Integration test: EventStore TOCTOU race condition (Gap 6, Story 4).

EventStore.append() has a TOCTOU race:
  1. XLEN read (outside pipeline)
  2. Version check (Python-side)
  3. XADD write (inside pipeline)

Two concurrent appenders can both pass step 2 with the same version,
then both succeed at step 3 — producing duplicate events.

This test documents the gap. Result informs Decision B:
  (a) Lua script for atomic version check + XADD
  (b) Accept duplicates + downstream dedup
"""

import threading

import pytest

from aethon_state_machine.event_store import EventStore, VersionMismatchError

_GLOBAL_STREAM = "stream:pipeline:events"


@pytest.mark.timeout(10)
class TestEventStoreTOCTOU:
    """Concurrent append() calls expose the TOCTOU window (Gap 6)."""

    def test_sequential_append_version_increments(self, redis_client) -> None:
        """Sequential appends increment version correctly."""
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)
        stream = "stream:story:DEV-300"

        v1 = store.append(stream, {"event": "e1"}, expected_version=0)
        assert v1 == 1

        v2 = store.append(stream, {"event": "e2"}, expected_version=1)
        assert v2 == 2

        assert redis_client.xlen(stream) == 2

    def test_version_mismatch_raises(self, redis_client) -> None:
        """Wrong expected_version raises VersionMismatchError."""
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)
        stream = "stream:story:DEV-301"

        store.append(stream, {"event": "e1"}, expected_version=0)

        with pytest.raises(VersionMismatchError, match="Expected version 0"):
            store.append(stream, {"event": "e2"}, expected_version=0)

    def test_concurrent_append_toctou_gap(self, redis_factory) -> None:
        """Two concurrent appends with same expected_version.

        DOCUMENTS GAP 6: At least one should fail with VersionMismatchError,
        but the TOCTOU window means both may succeed (duplicate events).
        This test records whichever outcome occurs — the result informs
        Decision B.
        """
        setup = redis_factory()
        stream = "stream:story:DEV-302"

        results = [None, None]
        errors = [None, None]
        barrier = threading.Barrier(2)

        def try_append(idx: int) -> None:
            client = redis_factory()
            store = EventStore(client, global_stream=_GLOBAL_STREAM)
            barrier.wait(timeout=5)
            try:
                results[idx] = store.append(
                    stream, {"event": f"e{idx}", "writer": str(idx)},
                    expected_version=0,
                )
            except VersionMismatchError as exc:
                errors[idx] = exc

        t1 = threading.Thread(target=try_append, args=(0,))
        t2 = threading.Thread(target=try_append, args=(1,))
        t1.start()
        t2.start()
        t1.join(timeout=5)
        t2.join(timeout=5)

        stream_len = setup.xlen(stream)
        successes = [r for r in results if r is not None]
        failures = [e for e in errors if e is not None]

        # Document actual behavior:
        # IDEAL: exactly 1 success, 1 VersionMismatchError
        # GAP 6: both may succeed (TOCTOU) → 2 events in stream
        if len(successes) == 1 and len(failures) == 1:
            # Version check caught the race — no TOCTOU in this run
            assert stream_len == 1
        elif len(successes) == 2:
            # TOCTOU gap hit — both passed version check, both appended
            assert stream_len == 2, (
                f"GAP 6 TOCTOU: both appends succeeded, "
                f"stream has {stream_len} events (expected 2)"
            )

    def test_dual_write_to_global_stream(self, redis_client) -> None:
        """Append writes to both per-story and global pipeline stream."""
        store = EventStore(redis_client, global_stream=_GLOBAL_STREAM)
        stream = "stream:story:DEV-303"

        store.append(stream, {"event": "e1", "story_id": "DEV-303"}, expected_version=0)

        assert redis_client.xlen(stream) == 1
        assert redis_client.xlen("stream:pipeline:events") == 1

        # Verify global stream has the same event
        events = redis_client.xrange("stream:pipeline:events")
        assert len(events) == 1
        _msg_id, fields = events[0]
        assert fields["story_id"] == "DEV-303"
