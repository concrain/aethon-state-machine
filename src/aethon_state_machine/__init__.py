"""aethon-state-machine: pure state machine + Redis Streams event infrastructure."""

from aethon_state_machine.dispatcher import CommandDispatcher
from aethon_state_machine.event_store import EventStore, VersionMismatchError
from aethon_state_machine.label_syncer import GitLabLabelSyncer, UnmappedStateError
from aethon_state_machine.projector import Projector
from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)

__all__ = [
    "Action",
    "CommandDispatcher",
    "EventStore",
    "GitLabLabelSyncer",
    "Projector",
    "RuleAction",
    "State",
    "TransitionResult",
    "UnmappedStateError",
    "VersionMismatchError",
    "transition",
]
