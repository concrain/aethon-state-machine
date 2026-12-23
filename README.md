# aethon-state-machine

A stateless, schema-driven state machine engine with an atomic Redis executor. States, events, transition rules and guards live in a YAML or JSON file your service owns; the engine evaluates it. The executor applies a transition with a compare-and-swap Lua script and appends the event to a Redis Stream, so concurrent writers cannot both win and every change is replayable.

![Python 3.13](https://img.shields.io/badge/python-3.13-blue) ![pixi](https://img.shields.io/badge/built%20with-pixi-yellow) ![MIT](https://img.shields.io/badge/license-MIT-green)

## What this solves

Workflow state scattered across `if status == "active"` checks is impossible to audit and easy to race: two workers read `pending`, both decide to activate, both write. Moving the rules into a declarative table makes the lifecycle reviewable in one file, and doing the write as a CAS in Redis means exactly one of those two workers moves the state; the other gets `None` and stops. The event stream behind it gives you the history for free.

## Install

```toml
# pixi.toml
[pypi-dependencies]
aethon-state-machine = { path = "../state-machine", editable = true }
```

Part of the [aethon sidecar family](https://github.com/concrain/aethon-chassis); the chassis README has a one-command bootstrap that clones every package into the expected layout. The engine alone has no runtime dependencies beyond PyYAML; the executor needs a Redis client.

## Quick start

A schema:

```yaml
# order.yaml
states: [pending, paid, shipped, cancelled]
terminal_states: [shipped, cancelled]
actions: [Charge, Ship, Cancel, Retry]
config: {max_retries: 3}

global_overrides:               # evaluated first, first match wins
  - event: Cancel
    dest: cancelled
    action: Cancel
    unless: [shipped, cancelled]

transitions:                    # then these, first match wins
  - {source: pending, trigger: PaymentOk,     dest: paid,    action: Charge}
  - {source: pending, trigger: PaymentFailed, dest: pending, action: Retry,
     conditions: [{field: retry_count, op: lt, value: 3}]}
  - {source: pending, trigger: PaymentFailed, dest: cancelled, action: Cancel}
  - {source: paid,    trigger: Dispatched,    dest: shipped, action: Ship}
```

Evaluate it, with no Redis involved:

```python
from aethon_state_machine import StateMachineEngine

engine = StateMachineEngine.from_file("order.yaml")
engine.transition("pending", "PaymentOk")                               # TransitionResult(next_state='paid', action='Charge')
engine.transition("pending", "PaymentFailed", context={"retry_count": 1})   # … 'pending', 'Retry'
engine.transition("shipped", "Cancel")                                  # … 'shipped', 'NoOp'  (terminal, no rule)
```

Apply it atomically in Redis:

```python
import redis
from aethon_state_machine import EventStore, execute_transition

r = redis.Redis()
store = EventStore(r, global_stream="orders:events")

result = execute_transition(
    r, store, "42", "PaymentFailed",
    engine=engine,
    hash_prefix="order:",              # state lives in hash order:42
    stream_prefix="order:events:",     # per-entity stream order:events:42
    context_fields=("retry_count",),   # read into the guard context
    counter_fields={"Retry": "retry_count"},   # HINCRBY on this action
)
if result is None:
    ...   # another writer moved the state first; nothing was written
```

## How it works

```mermaid
flowchart TD
    call["execute_transition(entity, event)"] --> read["HMGET state + context fields"]
    read --> eval["engine.transition(state, event, context)"]
    eval -- NoOp --> ret0["return · no write"]
    eval -- next_state --> cas["Lua CAS: HGET state == expected? → HSET state, updated_at"]
    cas -- mismatch --> lost[return None]
    cas -- ok --> extra["HSET extra fields · HINCRBY counter"]
    extra --> xadd["Lua: XLEN == expected version? → XADD entity stream (+ global stream)"]
    xadd --> hook["after(entity, old, new) · errors logged, never undo"]
    hook --> ret[TransitionResult]
```

Rule evaluation is a flat table: global overrides top to bottom, then transitions top to bottom, first match wins, no match means `NoOp`. Guards are `conditions` on a context dict with `eq ne lt gt le ge in`. The schema is validated on load, and `SchemaValidationError` lists every unknown state, action or destination at once rather than the first.

## API

| Symbol | Kind | Notes |
|---|---|---|
| `StateMachineEngine` | class | `from_file(path)`, `from_dict(d)`, `transition(state, event, context=None) -> TransitionResult`, `schema.config` |
| `TransitionResult` | frozen dataclass | `next_state`, `action` |
| `execute_transition(redis, store, entity_id, event, *, engine, hash_prefix, stream_prefix, context_fields=(), counter_fields={}, extra_context={}, extra_fields={}, after=None)` | function | CAS + append; `None` when the CAS loses |
| `EventStore(redis, global_stream=None)` | class | `append(stream, event, expected_version)`, versioned by `XLEN` |
| `RetryPolicy` / `Command` | class / dataclass | map state + context to a dispatch command with an expected version |
| `SchemaValidationError`, `VersionMismatchError` | exceptions | bad schema on load; stale `expected_version` on append |

## Schema reference

| Field | Required | Meaning |
|---|---|---|
| `states` | yes | all state names |
| `actions` | yes | all action names (`NoOp` is implicit) |
| `terminal_states` | no | states with no outbound rules |
| `config` | no | free-form, available as `engine.schema.config` |
| `global_overrides[]` | no | `event` or `events` or `rule_match`, plus `dest` (`_current` keeps the state), `action`, optional `conditions`, `unless` |
| `transitions[]` | no | `source`, `trigger` (`*` = any), `dest`, `action`, optional `conditions`, `unless` |

## Development

```bash
pixi install
pixi run test        # pytest against fakeredis[lua], coverage gate
pixi run lint        # ruff
pixi run typecheck   # pyright
```

## License

MIT. See [LICENSE](LICENSE).
