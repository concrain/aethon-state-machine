# aethon-state-machine

## What breaks without this?

Without a single authoritative state machine, MANAGER must hard-code routing logic inline
across every invoker, event handler, and recovery path. The logic drifts. Two invokers
disagree on retry thresholds. A new escalation path gets added in one place and missed in
another. The board label becomes stale because the transition was defined differently in the
webhook consumer than in the heartbeat poll. `aethon-state-machine` gives the entire system
one pure function (`transition`) and one event log (Redis Streams) that every consumer reads
from — so routing is defined once and drift is structurally impossible.

## How do I use it?

```python
from aethon_state_machine import transition, State, RuleAction

# Basic usage — Worker1 succeeded on first try
result = transition(
    current_state=State.In_Progress,
    event_type="Worker1Completed",
    pass_=True,
    retry_count=0,
)
print(result.next_state)  # State.Testing
print(result.action)      # Action.DispatchWorker2

# Global override — escalate to founder regardless of state
result = transition(
    current_state=State.In_Progress,
    event_type="Worker1Completed",
    pass_=True,
    retry_count=0,
    rule_match=RuleAction.ESCALATE_FOUNDER,
)
print(result.next_state)  # State.Founder_Escalated

# Event store — append with optimistic concurrency
import redis
from aethon_state_machine import EventStore

r = redis.Redis()
store = EventStore(r)
store.create_group("stream:story:DEV-153", "cg:projector")
version = store.append("stream:story:DEV-153", {"type": "Worker1Completed", "pass": "true"}, expected_version=0)

# Projector — apply events to state hash
from aethon_state_machine import Projector
projector = Projector(r, store)
projector.run_once("stream:story:DEV-153", "DEV-153")

# Dispatcher — compute transition results from stream events
from aethon_state_machine import CommandDispatcher
dispatcher = CommandDispatcher(r, store)
results = dispatcher.run_once("stream:story:DEV-153", "DEV-153")
for r in results:
    print(r.next_state, r.action)
```

## How does it work?

```mermaid
stateDiagram-v2
    [*] --> Open
    Open --> Backlog : triaged
    Backlog --> In_Progress : sprint assigned

    In_Progress --> Testing : Worker1 pass=true
    In_Progress --> In_Progress : Worker1 pass=false, retry < 3
    In_Progress --> Manager_Triage : Worker1 pass=false, retry >= 3

    Testing --> Verified : Worker2 pass=true (auto PushAndMerge)
    Testing --> In_Progress : Worker2 pass=false, retry < 3
    Testing --> Manager_Triage : Worker2 pass=false, retry >= 3

    Blocked --> Manager_Triage : any event

    Manager_Triage --> Blocked : pass=true (ReEnqueue)
    Manager_Triage --> Architect_Delegated : pass=false

    Architect_Delegated --> Blocked : pass=true (ReEnqueue)
    Architect_Delegated --> Founder_Escalated : pass=false

    Verified --> Merged : MergeCompleted event only (DEV-181)
    Merged --> Imaged : CI image job
    Imaged --> Closed : label-imaged-job

    note right of Founder_Escalated
        ESCALATE_FOUNDER rule_match
        short-circuits ANY state
    end note
    note right of Verified
        Merged only via transition()
        No direct add_labels bypass (DEV-181)
    end note
```

### Lifecycle label enforcement (DEV-181)

**All lifecycle label mutations must go through `transition()`** — direct `add_labels` calls
with lifecycle labels (`Testing`, `Verified`, `Merged`, `Blocked`, etc.) are a §22 SSOT violation.

```python
# Correct — route through transition() to get next label
result = transition(State.In_Progress, "WorkerCompleted", pass_=True, retry_count=0)
label = result.next_state.value  # → "Testing"

# Wrong — bypass creates a second mutation path
add_labels = "Testing"  # direct label write, never do this
```

Every invoker that applies a lifecycle label calls `transition()` first and uses
`result.next_state.value` as the label to apply. The state machine is the single authority
on what label comes next — not the invoker's internal logic.

### Internal component flow

```mermaid
graph LR
    subgraph "MANAGER invoker"
        INV[Invoker]
    end

    subgraph "aethon-state-machine"
        TF[transition.py\npure function]
        ES[event_store.py\nRedis Streams]
        PR[projector.py\ncg:projector]
        DI[dispatcher.py\ncg:dispatcher]
    end

    subgraph "Redis"
        RS[(Streams)]
        RH[(State Hash)]
    end

    INV -->|append event| ES
    ES -->|XADD| RS
    PR -->|XREADGROUP cg:projector| RS
    PR -->|HSET state:story:*| RH
    DI -->|XREADGROUP cg:dispatcher| RS
    DI -->|calls| TF
    DI -->|TransitionResult| INV
    INV -->|execute action| INV
```

## Error handling

| Exception | Trigger | Caller action |
|-----------|---------|---------------|
| `VersionMismatchError` | `append()` called with wrong `expected_version` | Reload current version from `XLEN`, retry append |
| `ConnectionError` (redis-py) | Redis unavailable | Catch at invoker boundary, alert + log |

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `redis_client` | (injected) | Standard `redis.Redis` instance — callers inject it |
| `count` (read_group) | `10` | Events per `XREADGROUP` batch |

## Schema references

- Event schema: `infra/api/schemas/worker-verdict/v1/schema.json`
- ADR: `brain/architecture/decisions/ADR-034-redis-state-machine.md`
- Story: DEV-153

<!-- graphify-out/GRAPH_REPORT.md: not yet generated — run /graphify after first structural change -->
