"""aethon-state-machine: pure state machine + Redis Streams event infrastructure."""

from aethon_state_machine.delegation_channel import (
    DelegationChannel,
    DelegationRequest,
    DelegationResponse,
    build_delegation_request,
    check_delegation_timeouts,
    parse_delegation_response,
)
from aethon_state_machine.deploy_targets import (
    DeployTargetsRegistry,
    compute_image_required,
    load_default_registry,
)
from aethon_state_machine.dispatcher import CommandDispatcher
from aethon_state_machine.event_store import (
    GLOBAL_PIPELINE_STREAM,
    EventStore,
    VersionMismatchError,
)
from aethon_state_machine.executor import execute_transition
from aethon_state_machine.label_syncer import (
    LABEL_MAP,
    GitLabLabelSyncer,
    UnmappedStateError,
    to_label,
)
from aethon_state_machine.projector import Projector
from aethon_state_machine.queue_manager import (
    ACTIVE_THRESHOLD,
    PRIORITY_MULTIPLIER,
    STATE_PRIORITY,
    QueueManager,
)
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
    "ACTIVE_THRESHOLD",
    "DeployTargetsRegistry",
    "compute_image_required",
    "load_default_registry",
    "Action",
    "DelegationChannel",
    "DelegationRequest",
    "DelegationResponse",
    "build_delegation_request",
    "check_delegation_timeouts",
    "parse_delegation_response",
    "Command",
    "CommandDispatcher",
    "DECLARED_FIELDS",
    "DESCRIPTION_CAP",
    "EventStore",
    "execute_transition",
    "GLOBAL_PIPELINE_STREAM",
    "GitLabLabelSyncer",
    "LABEL_MAP",
    "MR_DIFF_CAP",
    "PRIORITY_MULTIPLIER",
    "Projector",
    "QueueManager",
    "RetryPolicy",
    "STATE_PRIORITY",
    "RuleAction",
    "State",
    "StoryHash",
    "StoryHashFieldError",
    "TransitionResult",
    "UnmappedStateError",
    "to_label",
    "VersionMismatchError",
    "append_escalation_history",
    "close_story",
    "initial_hash",
    "transition",
    "truncate_field",
    "validate_fields",
]
