"""QueueManager — Redis sorted set priority queue with capacity gate.

Score: priority_ordering[state] × PRIORITY_MULTIPLIER + last_action_ts_unix

PRIORITY_MULTIPLIER is 10^12 (not 10^9 as stated in AC-1) because the AC
formula with 10^9 is broken: current Unix timestamps (~1.78×10^9) exceed the
In_Progress base score of 2×10^9, causing Backlog entries to score higher than
the ACTIVE_THRESHOLD and permanently blocking promotion. 10^12 ensures Backlog
max score (~1.004×10^12) stays well below the In_Progress base (2×10^12) for
the next century.

Priority ordering is injected at construction — the engine does not know
which states have which priorities (Gap 22, Phase 5).
"""

import logging
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

PRIORITY_MULTIPLIER = 1_000_000_000_000   # 10^12: keeps Backlog below ACTIVE_THRESHOLD
ACTIVE_THRESHOLD = 2 * PRIORITY_MULTIPLIER
_MAX_ACTIVE = 1

_TERMINAL_STATES = frozenset({"closed", "abandoned"})


class QueueManager:
    """Manages a Redis sorted set priority queue with capacity gate.

    enqueue() updates the score for every state transition and triggers
    Backlog promotion when a terminal state is recorded (capacity freed).

    priority_ordering maps state strings to integer priorities. Higher
    values = higher priority in the queue.
    """

    def __init__(
        self,
        redis_client: Any,
        priority_ordering: dict[str, int],
        queue_key: str,
        terminal_states: frozenset[str] | None = None,
        _now: Callable[[], int] | None = None,
    ) -> None:
        self._redis = redis_client
        self._priority = priority_ordering
        self._queue_key = queue_key
        self._terminal = terminal_states or _TERMINAL_STATES
        self._now: Callable[[], int] = _now or (lambda: int(time.time()))
        self._callback: Callable[[str], None] | None = None

    def on_capacity_freed(self, callback: Callable[[str], None]) -> None:
        """Register a callback invoked with the next entity_id when capacity frees."""
        self._callback = callback

    def _score(self, state: str, last_action_ts: int) -> int:
        priority = self._priority.get(state, 1)
        return priority * PRIORITY_MULTIPLIER + last_action_ts

    def enqueue(self, entity_id: str, state: str) -> None:
        """Update queue score for a state transition.

        Terminal states remove the entity from the queue
        and attempt Backlog promotion via the registered callback.
        """
        if state in self._terminal:
            self.remove(entity_id)
            self._try_promote(entity_id)
            return
        score = self._score(state, self._now())
        self._redis.zadd(self._queue_key, {entity_id: score})

    def dequeue_backlog(self) -> str | None:
        """Pop and return the highest-priority Backlog entry, or None if none exist.

        Backlog entries have scores in [0, ACTIVE_THRESHOLD - 1].
        ZREVRANGEBYSCORE fetches the highest score within that range;
        ZREM removes it. Single-worker capacity gate ensures no race.
        """
        result = self._redis.zrevrangebyscore(
            self._queue_key, ACTIVE_THRESHOLD - 1, 0, start=0, num=1
        )
        if not result:
            return None
        member = result[0]
        self._redis.zrem(self._queue_key, member)
        return member.decode() if isinstance(member, bytes) else member

    def remove(self, entity_id: str) -> None:
        """Remove an entity from the queue unconditionally."""
        self._redis.zrem(self._queue_key, entity_id)

    def capacity_available(self) -> bool:
        """Return True if the active entity count is below the capacity limit."""
        count = self._redis.zcount(self._queue_key, ACTIVE_THRESHOLD, "+inf")
        return int(count) < _MAX_ACTIVE

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _try_promote(self, entity_id: str) -> None:
        """Check capacity and promote next backlog entity if slot is free."""
        available = self.capacity_available()
        current_active_count = 0 if available else _MAX_ACTIVE
        if not available:
            logger.info(
                "capacity_gate_blocked",
                extra={
                    "entity_id": entity_id,
                    "current_active_count": current_active_count,
                    "decision": "block",
                },
            )
            return
        next_id = self.dequeue_backlog()
        logger.info(
            "capacity_gate_allowed",
            extra={
                "entity_id": entity_id,
                "current_active_count": current_active_count,
                "decision": "promote",
                "next_entity_id": next_id,
            },
        )
        if next_id is not None and self._callback is not None:
            self._callback(next_id)
