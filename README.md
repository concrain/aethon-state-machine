---
module: infra/sidecar/state-machine
type: library
owner: god-node
depends: []
consumers: [infra/sidecar/chassis]
related: [rules:rule:internal-state-identifiers, knowledge:arch:distributed-patterns]
last-verified: 2026-12-21T12:02:49Z
---

# aethon-state-machine

Generic schema-driven state machine engine backed by Redis. Provides atomic state
mutations via CAS (Compare-And-Swap) Lua scripts, event sourcing via Redis Streams,
and configurable label sync, priority queuing, and event projection.

The engine is application-agnostic. States, actions, transition rules, and all
configuration are defined in a YAML or JSON schema. The consuming service owns
the schema; the engine interprets it.

## Install

This package is part of the aethon sidecar family. Clone it beside the other packages with the one-command bootstrap in the [aethon-chassis README](https://github.com/concrain/aethon-chassis#workspace-layout), then add it to your `pixi.toml` as a path dependency:

```toml
[pypi-dependencies]
aethon-state-machine = { path = "../state-machine", editable = true }
```

Or take it through the chassis, which re-exports every sidecar from one install:

```toml
[pypi-dependencies]
aethon-chassis = { path = "../chassis", editable = true }
```

Source: https://github.com/concrain/aethon-state-machine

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

    S --> T["after hook (the caller's projection; its failure never undoes the transition)"]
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
7. **after** — the caller's hook `(entity_id, old_state, new_state)`; its failure is logged, the transition stands

If CAS fails (another writer moved the state), returns `None` — no side effects.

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
| `executor.py` | `execute_transition()` | Atomic CAS + event append + the after hook |
| `event_store.py` | `EventStore` | Atomic Lua append with version check |
| `retry_policy.py` | `RetryPolicy` | Maps state + context to dispatch commands |
| `retry_policy.py` | `Command` | Frozen dataclass: `command_type: str`, `expected_version: int` |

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

## License

MIT. See [LICENSE](LICENSE).
