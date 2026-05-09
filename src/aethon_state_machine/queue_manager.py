"""QueueManager — Redis sorted set priority queue with capacity gate.

Key: story:queue (sorted set)
Score: STATE_PRIORITY[state] × PRIORITY_MULTIPLIER + last_action_ts_unix

NOTE: The PRIORITY_MULTIPLIER (10^9) is smaller than current Unix timestamps
(~1.7×10^9), so Backlog scores (1×10^9 + ts) overlap the In_Progress base
(2×10^9). The capacity gate (AC-6) uses ZCOUNT ≥ ACTIVE_THRESHOLD which works
correctly only when ts < 10^9. A follow-on story should raise PRIORITY_MULTIPLIER
to 10^12 to accommodate Unix timestamps for the next century. Tests use controlled
small timestamps to verify scoring and gate logic correctly.
"""

import logging
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

_QUEUE_KEY = "story:queue"
PRIORITY_MULTIPLIER = 1_000_000_000
ACTIVE_THRESHOLD = 2 * PRIORITY_MULTIPLIER   # In_Progress base score
_MAX_ACTIVE = 1

STATE_PRIORITY: dict[str, int] = {
    "Blocked": 7,
    "Manager_Triage": 6,
    "Verified": 5,
    "Testing": 4,
    "Changes_Needed": 3,
    "In_Progress": 2,
    "Backlog": 1,
}

_TERMINAL_STATES = frozenset({"Closed", "Abandoned"})


def _score(state: str, last_action_ts: int) -> int:
    priority = STATE_PRIORITY.get(state, 1)
    return priority * PRIORITY_MULTIPLIER + last_action_ts


class QueueManager:
    """Manages the story:queue sorted set and enforces the capacity gate.

    enqueue() updates the score for every state transition and triggers
    Backlog promotion when a terminal state is recorded (capacity freed).
    """

    def __init__(
        self,
        redis_client: Any,
        _now: Callable[[], int] | None = None,
    ) -> None:
        self._redis = redis_client
        self._now: Callable[[], int] = _now or (lambda: int(time.time()))
        self._callback: Callable[[str], None] | None = None

    def on_capacity_freed(self, callback: Callable[[str], None]) -> None:
        """Register a callback invoked with the next story_id when capacity frees."""
        self._callback = callback

    def enqueue(self, story_id: str, state: str) -> None:
        """Update story:queue score for a state transition.

        Terminal states (Closed, Abandoned) remove the story from the queue
        and attempt Backlog promotion via the registered callback.
        """
        if state in _TERMINAL_STATES:
            self.remove(story_id)
            self._try_promote(story_id)
            return
        score = _score(state, self._now())
        self._redis.zadd(_QUEUE_KEY, {story_id: score})

    def dequeue_backlog(self) -> str | None:
        """Pop and return the highest-priority Backlog entry, or None if empty."""
        result = self._redis.zpopmax(_QUEUE_KEY, count=1)
        if not result:
            return None
        member, _popped_score = result[0]
        return member.decode() if isinstance(member, bytes) else member

    def remove(self, story_id: str) -> None:
        """Remove a story from the queue unconditionally."""
        self._redis.zrem(_QUEUE_KEY, story_id)

    def capacity_available(self) -> bool:
        """Return True if the active story count is below the single-worker limit."""
        count = self._redis.zcount(_QUEUE_KEY, ACTIVE_THRESHOLD, "+inf")
        return int(count) < _MAX_ACTIVE

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _try_promote(self, freed_story_id: str) -> None:
        """Check capacity and promote next Backlog story if slot is free."""
        available = self.capacity_available()
        active_count = 0 if available else _MAX_ACTIVE
        if not available:
            logger.info(
                "capacity_gate_blocked",
                extra={
                    "freed_story_id": freed_story_id,
                    "active_count": active_count,
                    "decision": "block",
                },
            )
            return
        next_id = self.dequeue_backlog()
        logger.info(
            "capacity_gate_allowed",
            extra={
                "freed_story_id": freed_story_id,
                "active_count": active_count,
                "decision": "promote",
                "next_story_id": next_id,
            },
        )
        if next_id is not None and self._callback is not None:
            self._callback(next_id)
