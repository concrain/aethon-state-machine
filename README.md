---
module: infra/sidecar/state-machine
type: library
owner: god-node
depends: [infra/sidecar/rule-registry, infra/sidecar/circuit-breaker]
consumers: [infra/sidecar/chassis]
related: [brain:rule:internal-state-identifiers, brain:arch:distributed-patterns]
last-verified: 2026-10-10T03:20:51Z
---

# aethon-state-machine

Generic schema-driven state machine engine backed by Redis. Provides atomic state
mutations via CAS (Compare-And-Swap) Lua scripts, event sourcing via Redis Streams,
and configurable label sync, priority queuing, and event projection.

The engine is application-agnostic. States, actions, transition rules, and all
configuration are defined in a YAML or JSON schema. The consuming service owns
the schema; the engine interprets it.

## How does it work?

```mermaid
flowchart TD
    A["execute_transition(entity_id, event)"] --> B["HMGET hash: state + context_fields"]
    B --> C{state exists?}
    C -- No --> D["return None"]
    C -- Yes --> E["engine.transition(state, event, context)"]
    E --> F{NoOp?}
    F -- Yes --> G["return TransitionResult (no write)"]
    F -- No --> H["CAS Lua script (atomic)"]

    subgraph LUA_CAS ["Lua CAS (single Redis eval)"]
        H --> I{"HGET state == expected?"}
        I -- Mismatch --> J["return 0"]
        I -- Match --> K["HSET state + updated_at (atomic)"]
        K --> L["return 1"]
    end

    J --> M["return None (another writer won)"]
    L --> N["HSET extra_fields"]
    N --> O["HINCRBY counter if action in counter_fields"]

    subgraph LUA_APPEND ["EventStore Lua (single Redis eval)"]
        O --> P{"XLEN == expected_version?"}
        P -- Mismatch --> Q["raise VersionMismatchError"]
        P -- Match --> R["XADD entity stream"]
        R --> S["XADD global stream (if configured)"]
    end

    S --> T["LabelSyncer.sync (fire-and-forget)"]
    T --> U["return TransitionResult"]
```

## How do I use it?

### 1. Define a schema

```yaml
# my-transitions.yaml

states:
  - pending
  - active
  - review
  - done
  - failed

terminal_states:
  - done
  - failed

actions:
  - Activate
  - RequestReview
  - Approve
  - Reject
  - Retry
  - Fail

config:
  max_retries: 3

# Global overrides — evaluated before state-specific rules.
# First match wins. "unless" skips terminal states.
global_overrides:
  - event: ForceClose
    dest: done
    action: Approve
    unless: [done, failed]

  - events: [Timeout, SystemError]
    dest: failed
    action: Fail
    unless: [done, failed]

# State-specific transition rules — flat table, first match wins.
# "conditions" are evaluated against a context dict passed at runtime.
transitions:
  # pending
  - source: pending
    trigger: Start
    dest: active
    action: Activate

  - source: pending
    trigger: "*"
    dest: pending
    action: NoOp

  # active — success or retry
  - source: active
    trigger: "*"
    dest: review
    action: RequestReview
    conditions:
      - {field: pass, op: eq, value: true}

  - source: active
    trigger: "*"
    dest: active
    action: Retry
    conditions:
      - {field: retry_count, op: lt, value: 3}

  - source: active
    trigger: "*"
    dest: failed
    action: Fail

  # review
  - source: review
    trigger: "*"
    dest: done
    action: Approve
    conditions:
      - {field: approved, op: eq, value: true}

  - source: review
    trigger: "*"
    dest: active
    action: Reject
```

### 2. Load the engine and evaluate transitions

```python
from aethon_state_machine import StateMachineEngine

# Load schema — format detected by file extension (.yaml, .yml, .json)
engine = StateMachineEngine.from_file("my-transitions.yaml")
# or: engine = StateMachineEngine.from_dict(config_dict)

# Evaluate a transition
result = engine.transition("pending", "Start")
print(result.next_state)  # "active"
print(result.action)      # "Activate"

# With context (conditions evaluated against this dict)
result = engine.transition("active", "WorkDone", context={
    "pass": True,
    "retry_count": 0,
})
print(result.next_state)  # "review"
print(result.action)      # "RequestReview"

# No matching rule → NoOp (stay in current state)
result = engine.transition("done", "AnythingElse")
print(result.next_state)  # "done"
print(result.action)      # "NoOp"
```

### 3. Wire the executor for Redis-backed atomic transitions

```python
import redis
from aethon_state_machine import (
    StateMachineEngine,
    EventStore,
    execute_transition,
)

r = redis.Redis()
engine = StateMachineEngine.from_file("my-transitions.yaml")
store = EventStore(r, global_stream="stream:all:events")

result = execute_transition(
    r, store, "entity-42", "Start",
    engine=engine,
    hash_prefix="state:entity:",     # Redis hash key: state:entity:entity-42
    stream_prefix="stream:entity:",  # Stream key: stream:entity:entity-42
    context_fields=("retry_count",), # Fields to read from hash as context
    counter_fields={"Retry": "retry_count"},  # HINCRBY on Retry action
)
if result is not None:
    print(f"{result.next_state} / {result.action}")
else:
    print("CAS failed — another writer already moved the state")
```

The executor performs these steps atomically:

1. **HMGET** — read current state + context fields from the Redis hash
2. **Engine** — evaluate `engine.transition(state, event, context)`
3. **CAS** — Lua script: compare current state, swap state + updated_at atomically if match
4. **HSET** — write extra fields to hash
5. **HINCRBY** — increment counter if action matches `counter_fields`
6. **XADD** — append event to per-entity stream (+ optional global stream)
7. **Label sync** — fire-and-forget via `LabelSyncer` (optional)

If CAS fails (another writer moved the state), returns `None` — no side effects.

### 4. Full wiring example (all components)

```python
import redis
from aethon_state_machine import (
    StateMachineEngine,
    EventStore,
    Projector,
    CommandDispatcher,
    QueueManager,
    LabelSyncer,
    execute_transition,
)

r = redis.Redis()
engine = StateMachineEngine.from_file("my-transitions.yaml")

# Event store — atomic append with optional global stream
store = EventStore(r, global_stream="stream:all:events")

# Projector — copies event fields to state hash
projector = Projector(
    r, store,
    direct_fields=("version", "last_action_ts", "retry_count"),
    hash_prefix="state:entity:",
)

# Dispatcher — reads events from a consumer group, evaluates transitions
dispatcher = CommandDispatcher(
    r, store, engine,
    hash_prefix="state:entity:",
    consumer_group="cg:dispatcher",
    consumer_name="worker-1",
)

# Queue manager — sorted set priority queue with capacity gate
queue = QueueManager(
    r,
    priority_ordering={"failed": 3, "review": 2, "active": 1, "pending": 0},
    queue_key="entity:queue",
    terminal_states=frozenset({"done", "failed"}),
)

# Label syncer — maps states to labels via caller-provided callback
def sync_labels(entity_id, old_label, new_label):
    # Your API call here (GitLab, Jira, Linear, etc.)
    ...

syncer = LabelSyncer(
    label_map={"pending": None, "active": "In Progress", "review": "Review",
               "done": None, "failed": "Blocked"},
    sync_fn=sync_labels,
)

# Execute a transition
result = execute_transition(
    r, store, "entity-42", "WorkDone",
    engine=engine,
    hash_prefix="state:entity:",
    stream_prefix="stream:entity:",
    context_fields=("retry_count",),
    counter_fields={"Retry": "retry_count"},
    extra_context={"pass": True},
    label_syncer=syncer,
)
```

## Schema reference

### Top-level fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `states` | `list[str]` | yes | All valid state names |
| `terminal_states` | `list[str]` | no | States with no outbound transitions |
| `actions` | `list[str]` | yes | All valid action names (`NoOp` is always valid) |
| `config` | `dict` | no | Arbitrary config (accessible via `engine.schema.config`) |
| `global_overrides` | `list[GlobalOverride]` | no | Overrides evaluated before state rules |
| `transitions` | `list[TransitionRule]` | no | State-specific rules (flat table) |

### GlobalOverride

| Field | Type | Description |
|-------|------|-------------|
| `dest` | `str` | Target state (`_current` = stay in current state) |
| `action` | `str` | Action to return |
| `rule_match` | `str` | Match against `context["rule_match"]` |
| `event` | `str` | Match against event_type (single event) |
| `events` | `list[str]` | Match against event_type (any of these) |
| `conditions` | `list[Condition]` | All must be true |
| `unless` | `list[str]` | Skip if current state is in this list |

At least one of `rule_match`, `event`, or `events` must be present.

### TransitionRule

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `source` | `str` | required | Current state to match |
| `trigger` | `str` | `*` | Event type to match (`*` = any) |
| `dest` | `str` | required | Target state |
| `action` | `str` | required | Action to return |
| `conditions` | `list[Condition]` | `[]` | All must be true |
| `unless` | `list[str]` | `[]` | Skip if current state is in this list |

### Condition

| Field | Type | Description |
|-------|------|-------------|
| `field` | `str` | Key in the context dict |
| `op` | `str` | Operator: `eq`, `ne`, `lt`, `gt`, `le`, `ge`, `in` |
| `value` | `any` | Value to compare against |

### Evaluation order

1. Global overrides — top to bottom, first match wins
2. Transition rules — top to bottom, first match wins
3. No match — returns `TransitionResult(current_state, "NoOp")`

## Module reference

| Module | Class/Function | Purpose |
|--------|---------------|---------|
| `engine.py` | `StateMachineEngine` | Schema loader + flat-table transition evaluator |
| `engine.py` | `TransitionResult` | Frozen dataclass: `next_state: str`, `action: str` |
| `engine.py` | `SchemaValidationError` | Raised on malformed schemas |
| `executor.py` | `execute_transition()` | Atomic CAS + event append + label sync |
| `event_store.py` | `EventStore` | Atomic Lua append with version check |
| `projector.py` | `Projector` | Event replay to state hash (direct fields + hooks) |
| `dispatcher.py` | `CommandDispatcher` | Event consumer group to transition results |
| `queue_manager.py` | `QueueManager` | Sorted set priority queue with capacity gate |
| `label_syncer.py` | `LabelSyncer` | State-to-label sync via caller-provided callback |
| `label_syncer.py` | `to_label()` | Standalone label lookup from state + label map |
| `retry_policy.py` | `RetryPolicy` | Maps state + context to dispatch commands |
| `retry_policy.py` | `Command` | Frozen dataclass: `command_type: str`, `expected_version: int` |
| `queue_manager.py` | `ACTIVE_THRESHOLD` | Score boundary between Backlog and active entries |
| `queue_manager.py` | `PRIORITY_MULTIPLIER` | Base multiplier for priority score calculation (10^12) |

## Error handling

| Exception | Trigger | Caller action |
|-----------|---------|---------------|
| `SchemaValidationError` | `from_file()` or `from_dict()` with invalid schema | Fix schema (unknown states, actions, bad references) |
| `VersionMismatchError` | `EventStore.append()` with wrong `expected_version` | Reload version from `XLEN`, retry |
| `UnmappedStateError` | `to_label()` with state not in label map | Add state to label map |
| `ConnectionError` | Redis unavailable | Catch at caller boundary, alert + retry |

## Validation at load

`StateMachineEngine.from_file()` / `.from_dict()` validates the schema at construction:

- All `dest` states in transitions and overrides must exist in `states`
- All `action` values must exist in `actions` (except `NoOp`, always valid)
- All `source` states in transitions must exist in `states`
- `SchemaValidationError` lists every violation (not just the first)


Last verified: 2026-08-24
