# Graph Report - state-machine  (2026-07-17)

## Corpus Check
- 27 files · ~13,443 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 966 nodes · 1872 edges · 57 communities (37 shown, 20 thin omitted)
- Extraction: 80% EXTRACTED · 20% INFERRED · 0% AMBIGUOUS · INFERRED: 373 edges (avg confidence: 0.7)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- [[_COMMUNITY_Executor + CAS Tests|Executor + CAS Tests]]
- [[_COMMUNITY_Queue Manager|Queue Manager]]
- [[_COMMUNITY_Delegation Channel|Delegation Channel]]
- [[_COMMUNITY_Story Hash (legacy)|Story Hash (legacy)]]
- [[_COMMUNITY_Transition Compat|Transition Compat]]
- [[_COMMUNITY_Dispatcher Internals|Dispatcher Internals]]
- [[_COMMUNITY_Label Syncer + Projector Tests|Label Syncer + Projector Tests]]
- [[_COMMUNITY_Deploy Targets (legacy)|Deploy Targets (legacy)]]
- [[_COMMUNITY_Dispatcher Tests|Dispatcher Tests]]
- [[_COMMUNITY_Retry Policy Tests|Retry Policy Tests]]
- [[_COMMUNITY_Monitor Escalation Tests (legacy)|Monitor Escalation Tests (legacy)]]
- [[_COMMUNITY_Engine Schema Model|Engine Schema Model]]
- [[_COMMUNITY_Projector Internals (legacy)|Projector Internals (legacy)]]
- [[_COMMUNITY_Event Store|Event Store]]
- [[_COMMUNITY_Dispatcher + CI Gate|Dispatcher + CI Gate]]
- [[_COMMUNITY_Engine Tests|Engine Tests]]
- [[_COMMUNITY_Property-Based Tests (legacy)|Property-Based Tests (legacy)]]
- [[_COMMUNITY_Integration Test Fixtures|Integration Test Fixtures]]
- [[_COMMUNITY_Engine Founder Escalation|Engine Founder Escalation]]
- [[_COMMUNITY_Label Syncer API|Label Syncer API]]
- [[_COMMUNITY_Community 20|Community 20]]
- [[_COMMUNITY_Community 21|Community 21]]
- [[_COMMUNITY_Community 22|Community 22]]
- [[_COMMUNITY_Community 23|Community 23]]
- [[_COMMUNITY_Community 24|Community 24]]
- [[_COMMUNITY_Community 25|Community 25]]
- [[_COMMUNITY_Community 26|Community 26]]
- [[_COMMUNITY_Community 27|Community 27]]
- [[_COMMUNITY_Community 28|Community 28]]
- [[_COMMUNITY_Community 29|Community 29]]
- [[_COMMUNITY_Community 30|Community 30]]
- [[_COMMUNITY_Community 31|Community 31]]
- [[_COMMUNITY_Community 32|Community 32]]
- [[_COMMUNITY_Community 33|Community 33]]
- [[_COMMUNITY_Community 34|Community 34]]
- [[_COMMUNITY_Community 35|Community 35]]
- [[_COMMUNITY_Community 36|Community 36]]
- [[_COMMUNITY_Community 37|Community 37]]
- [[_COMMUNITY_Community 38|Community 38]]
- [[_COMMUNITY_Community 39|Community 39]]
- [[_COMMUNITY_Community 40|Community 40]]
- [[_COMMUNITY_Community 41|Community 41]]
- [[_COMMUNITY_Community 42|Community 42]]
- [[_COMMUNITY_Community 43|Community 43]]
- [[_COMMUNITY_Community 44|Community 44]]
- [[_COMMUNITY_Community 45|Community 45]]
- [[_COMMUNITY_Community 49|Community 49]]
- [[_COMMUNITY_Community 50|Community 50]]
- [[_COMMUNITY_Community 53|Community 53]]
- [[_COMMUNITY_Community 54|Community 54]]
- [[_COMMUNITY_Community 55|Community 55]]
- [[_COMMUNITY_Community 56|Community 56]]

## God Nodes (most connected - your core abstractions)
1. `execute_transition()` - 52 edges
2. `_engine_result()` - 41 edges
3. `TransitionResult` - 39 edges
4. `_mock_store()` - 38 edges
5. `_mock_redis()` - 37 edges
6. `EventStore` - 35 edges
7. `StateMachineEngine` - 33 edges
8. `_make_qm()` - 27 edges
9. `CommandDispatcher` - 27 edges
10. `SchemaValidationError` - 25 edges

## Surprising Connections (you probably didn't know these)
- `_make_projector()` --calls--> `Projector`  [INFERRED]
  /Users/concrain/aethon/infra/api/state-machine/tests/unit/test_projector.py → src/aethon_state_machine/projector.py
- `_make_qm()` --calls--> `QueueManager`  [INFERRED]
  tests/unit/test_queue_manager.py → /Users/concrain/aethon/infra/api/state-machine/src/aethon_state_machine/queue_manager.py
- `TestProjectorCIEvents` --uses--> `CommandDispatcher`  [INFERRED]
  tests/unit/test_dev169_ci_gate.py → /Users/concrain/aethon/infra/api/state-machine/src/aethon_state_machine/dispatcher.py
- `TestTestingGateDualSignal` --uses--> `CommandDispatcher`  [INFERRED]
  tests/unit/test_dev169_ci_gate.py → /Users/concrain/aethon/infra/api/state-machine/src/aethon_state_machine/dispatcher.py
- `TestDispatcherCIStatusIntegration` --uses--> `CommandDispatcher`  [INFERRED]
  tests/unit/test_dev169_ci_gate.py → /Users/concrain/aethon/infra/api/state-machine/src/aethon_state_machine/dispatcher.py

## Communities (57 total, 20 thin omitted)

### Community 0 - "Executor + CAS Tests"
Cohesion: 0.06
Nodes (94): execute_transition(), Execute a state transition: CAS -> hash write -> stream -> label sync.      Retu, Execute a state transition: CAS -> hash write -> stream -> label sync.      Retu, engine(), _mock_redis(), _mock_store(), _mock_syncer(), Unit tests for execute_transition — ADR-051 Amendment 001. (+86 more)

### Community 1 - "Queue Manager"
Cohesion: 0.05
Nodes (63): EventStore, Redis Streams event store with optimistic concurrency control., Acknowledge messages so they leave the PEL., Append-only event store backed by Redis Streams.      Optimistic concurrency is, Raised when XADD expected_version does not match actual stream length., Append event to stream with optimistic concurrency check.          Dual-writes a, Append-only event store backed by Redis Streams.      Optimistic concurrency is, Append event to stream with atomic version check (Lua script).          If globa (+55 more)

### Community 2 - "Delegation Channel"
Cohesion: 0.06
Nodes (37): Process one batch from cg:dispatcher.          Creates the consumer group on fir, Process one batch from the consumer group., GitLabLabelSyncer, LabelSyncer, LabelSyncer — projects state transitions to issue tracker labels.  Uses the aeth, Applies label changes via a caller-provided sync function.      label_map maps s, Applies label changes via a caller-provided sync function.      label_map maps s, Apply new_state label and remove old_state label.          No-op when both old a (+29 more)

### Community 3 - "Story Hash (legacy)"
Cohesion: 0.06
Nodes (46): build_delegation_request(), check_delegation_timeouts(), DelegationRequest, DelegationResponse, parse_delegation_response(), ARCHITECT delegation channel — MANAGER→ARCHITECT delegations via Redis Streams., Publish delegation requests and read ARCHITECT responses via Redis Streams., Write DelegationRequest fields to the architect delegations stream.          Als (+38 more)

### Community 4 - "Transition Compat"
Cohesion: 0.07
Nodes (46): Evaluate transition rules. First match wins., Compute the next state and action from a given state and event.      Routing rul, Unit tests for the pure transition function — no Redis, no mocks., ADR-051 Amendment 001: WorkerTimedOut from testing → blocked., pass=true from Testing always goes to Verified regardless of retry_count (when c, Auto-advance fires regardless of pass value., Passing rule_match=None should not trigger the ESCALATE_FOUNDER path., StartDeploy event from Imaged → Deployed + Deploy. (+38 more)

### Community 5 - "Dispatcher Internals"
Cohesion: 0.1
Nodes (45): _make_qm(), Unit tests for QueueManager — sorted set, capacity gate, and promotion (AC-9)., Must filter to [0, ACTIVE_THRESHOLD - 1] — not the full queue., Must filter to [0, ACTIVE_THRESHOLD - 1] — not the full queue., AC-9: promotion fires when terminal state (StoryClosed) is enqueued., AC-9: promotion fires when terminal state (StoryClosed) is enqueued., AC-9: promotion must NOT fire for non-terminal state transitions., AC-6: when active_count ≥ 1, no promotion. (+37 more)

### Community 6 - "Label Syncer + Projector Tests"
Cohesion: 0.07
Nodes (36): Return the label for a state using the provided label map.      Raises UnmappedS, Return the label for a state using the provided label map.      Raises UnmappedS, Return the GitLab label for a pipeline state (enum or string).      Raises Unmap, to_label(), Unit tests for DEV-169: CI pipeline integration in state machine.  AC-8: Project, CIPipelineCompleted only writes ci_status — does not write other fields., ci_status is declared in _DIRECT_FIELDS so it can be written via normal event fl, TestProjectorCIEvents (+28 more)

### Community 7 - "Deploy Targets (legacy)"
Cohesion: 0.07
Nodes (43): append_escalation_history(), close_story(), _default_fields(), initial_hash(), StoryHash — 33-field Redis hash schema for pipeline story state.  Every componen, Non-identity story hash fields with their initial values., Return a flat str→str dict for Redis HMSET at EnqueueStory.      All declared fi, Truncate value to cap bytes (UTF-8) with a GitLab reference marker. (+35 more)

### Community 8 - "Dispatcher Tests"
Cohesion: 0.08
Nodes (33): Read retry_count from the story state hash; default 0 if absent., _retry_count_from_redis(), DEV-174: ImageBuild event path — State.merged → Imaged transition.  AC-8/AC-10 (, Dispatcher routes ImageBuildCompleted from Merged to Imaged., Dispatcher routes ImageBuildFailed (below ceiling) to RetriggerCI., Dispatcher routes ImageBuildFailed (at ceiling) to Blocked + Escalate., Dispatcher must call hget for ci_build_retry_count field., TestDispatcherImageBuild (+25 more)

### Community 9 - "Retry Policy Tests"
Cohesion: 0.1
Nodes (29): _compute_deploy_fields(), compute_image_required(), compute_merged_fields(), _decode(), DeployTargetsRegistry, from_yaml(), load_default_registry(), Deploy-targets registry: YAML-based lookup for image and deploy routing at Merge (+21 more)

### Community 10 - "Monitor Escalation Tests (legacy)"
Cohesion: 0.11
Nodes (27): Unit tests for RetryPolicy — pure Command-or-None dispatch logic (AC-5)., Changes_Needed always auto-advances to In_Progress+DispatchWorker1., Changes_Needed always auto-advances to In_Progress+DispatchWorker1., Testing path: In_Progress + pass=True → Testing → DispatchWorker2., Testing path: In_Progress + pass=True → Testing → DispatchWorker2., retry_count == RETRY_CEILING (3) → Manager_Triage → None., rule_match=ESCALATE_FOUNDER short-circuits to Founder_Escalated → None., rule_match=ESCALATE_FOUNDER short-circuits to Founder_Escalated → None. (+19 more)

### Community 11 - "Engine Schema Model"
Cohesion: 0.13
Nodes (7): _engine_result(), Call engine.transition with a context dict matching transition() args., TestArchitectDelegated, TestGlobalOverrides, TestInProgress, TestManagerTriage, TestTesting

### Community 12 - "Projector Internals (legacy)"
Cohesion: 0.11
Nodes (24): _build_event(), _cas_state(), _commit(), _Context, Executor: atomic state transition via Redis CAS.  Every state change flows throu, Read state + counters from Redis hash. Returns None if no hash., Atomic CAS on state field. Returns True on success., Atomic CAS on state field. Returns True on success. (+16 more)

### Community 13 - "Event Store"
Cohesion: 0.12
Nodes (16): QueueManager, QueueManager — Redis sorted set priority queue with capacity gate.  Score: prior, Check capacity and promote next backlog entity if slot is free., Check capacity and promote next Backlog story if slot is free., Manages a Redis sorted set priority queue with capacity gate.      enqueue() upd, Manages the story:queue sorted set and enforces the capacity gate.      enqueue(, Register a callback invoked with the next entity_id when capacity frees., Register a callback invoked with the next story_id when capacity frees. (+8 more)

### Community 14 - "Dispatcher + CI Gate"
Cohesion: 0.2
Nodes (22): _all_conditions(), Condition, _eval_condition(), from_dict(), from_file(), GlobalOverride, _parse_conditions(), _parse_schema() (+14 more)

### Community 15 - "Engine Tests"
Cohesion: 0.1
Nodes (19): 1. Define a schema, 2. Load the engine and evaluate transitions, 3. Wire the executor for Redis-backed atomic transitions, 4. Full wiring example (all components), aethon-state-machine, code:yaml (# my-transitions.yaml), code:python (from aethon_state_machine import StateMachineEngine), code:python (import redis) (+11 more)

### Community 16 - "Property-Based Tests (legacy)"
Cohesion: 0.19
Nodes (14): Command, next(), RetryPolicy — pure function mapping state+pass+retry to a dispatch Command., A dispatchable command produced by RetryPolicy.next()., Maps (state, pass_, retry_count, rule_match) -> Command | None.      Returns Non, Compute the next dispatch command, or None if escalation is required., Compute the next dispatch command, or None if escalation is required., RetryPolicy (+6 more)

### Community 17 - "Integration Test Fixtures"
Cohesion: 0.16
Nodes (15): _ci_build_retry_count_from_redis(), _ci_status_from_redis(), _increment_ci_build_retry_count(), _increment_retry_count(), Dispatcher: reads events from a consumer group and runs the engine transition., Read ci_status from the story state hash; default empty string if absent., Atomically increment retry_count in the story state hash., Read ci_build_retry_count from the story state hash; default 0 if absent. (+7 more)

### Community 18 - "Engine Founder Escalation"
Cohesion: 0.16
Nodes (8): engine(), Tests for the schema-driven StateMachineEngine (Phase 4, Story 9).  Proves the e, transition.py re-exports TransitionResult for backward compat., TestBacklog, TestBackwardCompat, TestBlocked, TestChangesNeeded, TestVerified

### Community 19 - "Label Syncer API"
Cohesion: 0.16
Nodes (9): Outcome of a transition evaluation., TransitionResult, ImageBuildCompleted from Merged → Imaged + NoOp., ImageBuildFailed below CI_BUILD_RETRY_CEILING → RetriggerCI, stay Merged., ImageBuildFailed at CI_BUILD_RETRY_CEILING → Blocked + Escalate., Any other event from Merged → Merged + NoOp., TestMergedTransition, TestDefaultFallthrough (+1 more)

### Community 20 - "Community 20"
Cohesion: 0.11
Nodes (11): DEV-181: State machine enforced as SSOT — no bypass paths to lifecycle labels., In_Progress and Testing may never jump directly to Merged., In_Progress + pass=True → Testing (never Merged). DEV-181 AC regression guard., In_Progress + pass=False → In_Progress or Manager_Triage (never Merged)., Testing + Worker2 approved + CI success → Verified (never Merged). DEV-181 AC., Testing + pass=False → Changes_Needed (never Merged)., Verified → Merged only via MergeCompleted event (DEV-181)., Verified + MergeCompleted → Merged. This is the only valid Merged path. (+3 more)

### Community 21 - "Community 21"
Cohesion: 0.11
Nodes (10): Worker2 approved but CI failed → Changes_Needed (AC-10)., Worker2 approved but CI result not yet received → stay in Testing (hold)., Worker2 rejected even with CI success → Changes_Needed., Both fail → Changes_Needed., Worker2 rejected, CI pending → Changes_Needed (don't wait for CI)., CI failure takes priority over worker2 approval (AC-10)., Callers that don't pass ci_status default to hold behaviour (backward compat)., ci_status is only checked in Testing state. (+2 more)

### Community 22 - "Community 22"
Cohesion: 0.13
Nodes (7): DEV-164: MONITOR-as-diagnostic-layer — ESCALATE_MONITOR rule + MonitorEscalate a, ESCALATE_MONITOR is a valid RuleAction enum value (AC-1)., MonitorEscalate is a valid Action enum value (AC-1)., ESCALATE_MONITOR rule_match → Manager_Triage state (AC-1, AC-5)., ESCALATE_MONITOR rule_match → MonitorEscalate action (AC-1, AC-5)., ESCALATE_MONITOR overrides state-specific logic regardless of current state., ESCALATE_MANAGER and ESCALATE_MONITOR produce distinct actions.

### Community 23 - "Community 23"
Cohesion: 0.14
Nodes (12): [0.22.0] - 2026-05-26, [0.23.0] - 2026-05-31, [0.23.1] - 2026-05-31, [1.0.0] - 2026-05-31, Added, Added, Changed, Changed (+4 more)

### Community 24 - "Community 24"
Cohesion: 0.14
Nodes (13): Property-based and fuzz tests for transition() — AC-1 through AC-5., ESCALATE_FOUNDER must short-circuit to Founder_Escalated regardless of state., Random byte strings as reason_code/details must not crash registry.match()., Hypothesis-generated binary inputs must not crash registry.match()., Any valid input must produce a TransitionResult — never an exception., Calling transition() twice with identical args must return identical results., retry_count 0→3 with pass_=False from In_Progress terminates at Manager_Triage., test_escalate_founder_from_any_state() (+5 more)

### Community 25 - "Community 25"
Cohesion: 0.15
Nodes (4): ImageBuildCompleted writes image_sha, image_status=success, last_action_ts., TestFounderEscalated, TestImaged, TestMerged

### Community 26 - "Community 26"
Cohesion: 0.18
Nodes (7): CommandDispatcher, Reads events from a Redis Stream and returns TransitionResults.      The dispatc, Reads events from a Redis Stream and returns TransitionResults.      The dispatc, Process one batch from the consumer group., CommandDispatcher reads ci_status from the story state hash., When Redis has ci_status=success and pass=true, dispatcher routes to Verified., When Redis has ci_status=failed, dispatcher routes to Changes_Needed.

### Community 27 - "Community 27"
Cohesion: 0.29
Nodes (6): fake_redis_server(), Shared fixtures for integration tests — TcpFakeServer with Lua support., Session-scoped TcpFakeServer bound to an auto-assigned port., Per-test Redis client. Flushes DB after each test for isolation., redis_client(), Extend the aethon namespace package to include aethon-circuit-breaker.  On this

### Community 28 - "Community 28"
Cohesion: 0.43
Nodes (7): Unit tests for PipelineRegistry., test_get_repo_unknown_returns_none(), test_load_returns_registry_with_all_repos(), test_produces_image_false_for_state_machine(), test_produces_image_true_for_manager(), test_produces_image_unknown_repo_returns_false(), _write_pipeline_yaml()

### Community 30 - "Community 30"
Cohesion: 0.33
Nodes (4): Generic state machine engine — loads schema, evaluates transitions., Generic state machine engine — loads schema, evaluates transitions., Evaluate transition rules. First match wins., StateMachineEngine

### Community 31 - "Community 31"
Cohesion: 0.33
Nodes (5): Branch coverage tests for transition.py — fills AC-6 gaps.  Covers the two Found, FounderClosed event from Founder_Escalated → Abandoned + Abandon., FounderResolved event from Founder_Escalated → Blocked + ReEnqueue., test_founder_escalated_founder_closed_goes_to_abandoned(), test_founder_escalated_founder_resolved_goes_to_blocked()

### Community 32 - "Community 32"
Cohesion: 0.5
Nodes (3): Convert registry RuleAction to state-machine RuleAction (same enum values)., Look up rule match from registry if wired; return None if no match., _to_sm_rule_action()

## Knowledge Gaps
- **353 isolated node(s):** `transition.py re-exports TransitionResult for backward compat.`, `NoOp is always implicitly valid — not required in actions list.`, `Call engine.transition with a context dict matching transition() args.`, `When Testing → Changes_Needed, syncer receives 'Changes Needed' label.`, `When Changes_Needed → In_Progress (auto-advance), syncer sees both states.` (+348 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **20 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `execute_transition()` connect `Executor + CAS Tests` to `Queue Manager`, `Delegation Channel`, `Projector Internals (legacy)`, `Transition Compat`?**
  _High betweenness centrality (0.178) - this node is a cross-community bridge._
- **Why does `StateMachineEngine` connect `Community 30` to `Queue Manager`, `Delegation Channel`, `Transition Compat`, `Engine Schema Model`, `Dispatcher + CI Gate`, `Property-Based Tests (legacy)`, `Engine Founder Escalation`, `Label Syncer API`, `Community 25`, `Community 26`, `Community 29`?**
  _High betweenness centrality (0.124) - this node is a cross-community bridge._
- **Why does `State` connect `Property-Based Tests (legacy)` to `Delegation Channel`, `Story Hash (legacy)`, `Transition Compat`, `Label Syncer + Projector Tests`, `Dispatcher Tests`, `Projector Internals (legacy)`, `Integration Test Fixtures`, `Label Syncer API`, `Community 21`, `Community 26`?**
  _High betweenness centrality (0.095) - this node is a cross-community bridge._
- **Are the 43 inferred relationships involving `execute_transition()` (e.g. with `test_w1_success_state_is_testing_for_w2_guard()` and `test_w2_success_state_is_verified_for_merge_guard()`) actually correct?**
  _`execute_transition()` has 43 INFERRED edges - model-reasoned connections that need verification._
- **Are the 33 inferred relationships involving `TransitionResult` (e.g. with `.test_from_dict()` and `.test_open_is_noop()`) actually correct?**
  _`TransitionResult` has 33 INFERRED edges - model-reasoned connections that need verification._
- **What connects `transition.py re-exports TransitionResult for backward compat.`, `NoOp is always implicitly valid — not required in actions list.`, `Call engine.transition with a context dict matching transition() args.` to the rest of the system?**
  _353 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Executor + CAS Tests` be split into smaller, more focused modules?**
  _Cohesion score 0.06 - nodes in this community are weakly interconnected._