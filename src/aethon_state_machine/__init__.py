"""aethon-state-machine: pure state machine + Redis Streams event infrastructure."""

from aethon_state_machine.transition import (
    Action,
    RuleAction,
    State,
    TransitionResult,
    transition,
)
from aethon_state_machine.event_store import EventStore, VersionMismatchError
from aethon_state_machine.projector import Projector
from aethon_state_machine.dispatcher import CommandDispatcher

__all__ = [
    "Action",
    "CommandDispatcher",
    "EventStore",
    "Projector",
    "RuleAction",
    "State",
    "TransitionResult",
    "VersionMismatchError",
    "transition",
]
