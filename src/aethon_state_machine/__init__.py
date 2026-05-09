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
from aethon_state_machine.story_hash import (
    DECLARED_FIELDS,
    DESCRIPTION_CAP,
    MR_DIFF_CAP,
    StoryHash,
    StoryHashFieldError,
    append_escalation_history,
    close_story,
    initial_hash,
    truncate_field,
    validate_fields,
)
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
    "DECLARED_FIELDS",
    "DESCRIPTION_CAP",
    "EventStore",
    "GLOBAL_PIPELINE_STREAM",
    "GitLabLabelSyncer",
    "MR_DIFF_CAP",
    "Projector",
    "RetryPolicy",
    "RuleAction",
    "State",
    "StoryHash",
    "StoryHashFieldError",
    "TransitionResult",
    "UnmappedStateError",
    "VersionMismatchError",
    "append_escalation_history",
    "close_story",
    "initial_hash",
    "transition",
    "truncate_field",
    "validate_fields",
]
