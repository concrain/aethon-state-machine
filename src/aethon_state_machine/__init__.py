"""aethon-state-machine: generic schema-driven state machine engine."""

from aethon_state_machine.engine import (
    SchemaValidationError,
    StateMachineEngine,
    TransitionResult,
)
from aethon_state_machine.event_store import (
    EventStore,
    VersionMismatchError,
)
from aethon_state_machine.executor import execute_transition
from aethon_state_machine.retry_policy import Command, RetryPolicy

__all__ = [
    "Command",
    "EventStore",
    "RetryPolicy",
    "SchemaValidationError",
    "StateMachineEngine",
    "TransitionResult",
    "VersionMismatchError",
    "execute_transition",
]
