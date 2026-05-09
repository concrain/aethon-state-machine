"""aethon-state-machine: pure state machine + Redis Streams event infrastructure."""

from aethon_state_machine.dispatcher import CommandDispatcher
from aethon_state_machine.event_store import (
    GLOBAL_PIPELINE_STREAM,
    EventStore,
    VersionMismatchError,
)
from aethon_state_machine.label_syncer import GitLabLabelSyncer, UnmappedStateError
from aethon_state_machine.projector import Projector
from aethon_state_machine.retry_policy import Command, RetryPolicy
from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)

__all__ = [
    "Action",
    "Command",
    "CommandDispatcher",
    "EventStore",
    "GLOBAL_PIPELINE_STREAM",
    "GitLabLabelSyncer",
    "Projector",
    "RetryPolicy",
    "RuleAction",
    "State",
    "TransitionResult",
    "UnmappedStateError",
    "VersionMismatchError",
    "transition",
]
