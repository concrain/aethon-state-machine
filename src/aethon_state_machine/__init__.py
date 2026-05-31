"""aethon-state-machine: generic schema-driven state machine engine."""

from aethon_state_machine.dispatcher import CommandDispatcher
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
from aethon_state_machine.label_syncer import (
    LabelSyncer,
    UnmappedStateError,
    to_label,
)
from aethon_state_machine.projector import Projector
from aethon_state_machine.queue_manager import (
    ACTIVE_THRESHOLD,
    PRIORITY_MULTIPLIER,
    QueueManager,
)
from aethon_state_machine.retry_policy import Command, RetryPolicy

__all__ = [
    "ACTIVE_THRESHOLD",
    "Command",
    "CommandDispatcher",
    "EventStore",
    "LabelSyncer",
    "PRIORITY_MULTIPLIER",
    "Projector",
    "QueueManager",
    "RetryPolicy",
    "SchemaValidationError",
    "StateMachineEngine",
    "TransitionResult",
    "UnmappedStateError",
    "VersionMismatchError",
    "execute_transition",
    "to_label",
]
