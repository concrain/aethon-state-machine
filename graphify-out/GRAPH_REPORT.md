# Graph Report - /Users/concrain/aethon/infra/api/state-machine  (2026-05-30)

## Corpus Check
- 25 files · ~0 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 796 nodes · 1398 edges · 67 communities (37 shown, 30 thin omitted)
- Extraction: 76% EXTRACTED · 24% INFERRED · 0% AMBIGUOUS · INFERRED: 333 edges (avg confidence: 0.7)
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
- [[_COMMUNITY_Community 46|Community 46]]
- [[_COMMUNITY_Community 47|Community 47]]
- [[_COMMUNITY_Community 48|Community 48]]
- [[_COMMUNITY_Community 49|Community 49]]
- [[_COMMUNITY_Community 50|Community 50]]
- [[_COMMUNITY_Community 51|Community 51]]
- [[_COMMUNITY_Community 52|Community 52]]
- [[_COMMUNITY_Community 53|Community 53]]
- [[_COMMUNITY_Community 54|Community 54]]
- [[_COMMUNITY_Community 55|Community 55]]
- [[_COMMUNITY_Community 56|Community 56]]
- [[_COMMUNITY_Community 57|Community 57]]
- [[_COMMUNITY_Community 58|Community 58]]
- [[_COMMUNITY_Community 59|Community 59]]
- [[_COMMUNITY_Community 60|Community 60]]
- [[_COMMUNITY_Community 61|Community 61]]
- [[_COMMUNITY_Community 62|Community 62]]
- [[_COMMUNITY_Community 63|Community 63]]
- [[_COMMUNITY_Community 64|Community 64]]
- [[_COMMUNITY_Community 65|Community 65]]
- [[_COMMUNITY_Community 66|Community 66]]

## God Nodes (most connected - your core abstractions)
1. `execute_transition()` - 48 edges
2. `_mock_store()` - 37 edges
3. `TransitionResult` - 36 edges
4. `_mock_redis()` - 35 edges
5. `_engine_result()` - 33 edges
6. `StateMachineEngine` - 26 edges
7. `SchemaValidationError` - 23 edges
8. `_make_qm()` - 22 edges
9. `CommandDispatcher` - 22 edges
10. `_make_projector()` - 20 edges

## Surprising Connections (you probably didn't know these)
- `test_validate_fields_passes_for_declared_key()` --calls--> `validate_fields()`  [INFERRED]
  tests/unit/test_story_hash.py → src/aethon_state_machine/story_hash.py
- `test_validate_fields_raises_for_undeclared_key()` --calls--> `validate_fields()`  [INFERRED]
  tests/unit/test_story_hash.py → src/aethon_state_machine/story_hash.py
- `test_validate_fields_raises_listing_all_bad_keys()` --calls--> `validate_fields()`  [INFERRED]
  tests/unit/test_story_hash.py → src/aethon_state_machine/story_hash.py
- `test_truncate_field_no_truncation_when_within_cap()` --calls--> `truncate_field()`  [INFERRED]
  tests/unit/test_story_hash.py → src/aethon_state_machine/story_hash.py
- `test_truncate_field_truncates_at_cap_with_marker()` --calls--> `truncate_field()`  [INFERRED]
  tests/unit/test_story_hash.py → src/aethon_state_machine/story_hash.py

## Communities (67 total, 30 thin omitted)

### Community 0 - "Executor + CAS Tests"
Cohesion: 0.05
Nodes (78): execute_transition(), Execute a state transition: CAS -> hash write -> stream -> label sync.      Retu, Integration tests: CAS Lua script + execute_transition with real Redis.  Story 2, Missing story hash returns None without crashing., NoOp transitions skip CAS and stream append., Chain of transitions: backlog -> in_progress -> testing., Exercise the actual Lua CAS script via fakeredis TcpFakeServer., CAS succeeds when current state matches expected. (+70 more)

### Community 1 - "Queue Manager"
Cohesion: 0.06
Nodes (47): QueueManager — Redis sorted set priority queue with capacity gate.  Key: story:q, Check capacity and promote next Backlog story if slot is free., Manages a Redis sorted set priority queue with capacity gate.      enqueue() upd, Manages the story:queue sorted set and enforces the capacity gate.      enqueue(, Register a callback invoked with the next story_id when capacity frees., Update queue score for a state transition.          Terminal states remove the e, Update story:queue score for a state transition.          Terminal states (Close, Pop and return the highest-priority Backlog entry, or None if none exist. (+39 more)

### Community 2 - "Delegation Channel"
Cohesion: 0.06
Nodes (42): build_delegation_request(), check_delegation_timeouts(), DelegationRequest, DelegationResponse, parse_delegation_response(), ARCHITECT delegation channel — MANAGER→ARCHITECT delegations via Redis Streams., Publish delegation requests and read ARCHITECT responses via Redis Streams., Write DelegationRequest fields to the architect delegations stream.          Als (+34 more)

### Community 3 - "Story Hash (legacy)"
Cohesion: 0.07
Nodes (43): append_escalation_history(), close_story(), _default_fields(), initial_hash(), StoryHash — 33-field Redis hash schema for pipeline story state.  Every componen, Non-identity story hash fields with their initial values., Return a flat str→str dict for Redis HMSET at EnqueueStory.      All declared fi, Truncate value to cap bytes (UTF-8) with a GitLab reference marker. (+35 more)

### Community 4 - "Transition Compat"
Cohesion: 0.09
Nodes (37): Evaluate transition rules. First match wins., Pure state machine transition function — no I/O, no side effects., Compute the next state and action from a given state and event.      Routing rul, Unit tests for the pure transition function — no Redis, no mocks., Auto-advance fires regardless of pass value., Below RETRY_CEILING the transition re-dispatches Worker1., Default RETRY_CEILING is 3 (no env override)., ESCALATE_FOUNDER fires before ESCALATE_MANAGER (order preserved). (+29 more)

### Community 5 - "Dispatcher Internals"
Cohesion: 0.07
Nodes (32): _ci_build_retry_count_from_redis(), _ci_status_from_redis(), _increment_ci_build_retry_count(), _increment_retry_count(), Dispatcher: reads events from cg:dispatcher and runs the transition function., Convert registry RuleAction to state-machine RuleAction (same enum values)., Read ci_status from the story state hash; default empty string if absent., Atomically increment retry_count in the story state hash. (+24 more)

### Community 6 - "Label Syncer + Projector Tests"
Cohesion: 0.08
Nodes (28): Return the label for a state using the provided label map.      Raises UnmappedS, Return the GitLab label for a pipeline state (enum or string).      Raises Unmap, to_label(), CIPipelineCompleted only writes ci_status — does not write other fields., ImageBuildCompleted must not increment ci_build_retry_count., ImageBuildFailed writes image_status=failed and increments ci_build_retry_count., _make_projector(), Unit tests for Projector — HSET logic and optional label syncer wiring. (+20 more)

### Community 7 - "Deploy Targets (legacy)"
Cohesion: 0.09
Nodes (30): _compute_deploy_fields(), compute_image_required(), compute_merged_fields(), _decode(), DeployTargetsRegistry, from_yaml(), load_default_registry(), Deploy-targets registry: YAML-based lookup for image and deploy routing at Merge (+22 more)

### Community 8 - "Dispatcher Tests"
Cohesion: 0.08
Nodes (27): Read retry_count from the story state hash; default 0 if absent., _retry_count_from_redis(), Dispatcher routes ImageBuildCompleted from Merged to Imaged., Dispatcher routes ImageBuildFailed (below ceiling) to RetriggerCI., Dispatcher routes ImageBuildFailed (at ceiling) to Blocked + Escalate., Dispatcher must call hget for ci_build_retry_count field., _make_dispatcher(), _make_dispatcher_with_registry() (+19 more)

### Community 9 - "Retry Policy Tests"
Cohesion: 0.09
Nodes (16): policy(), Unit tests for RetryPolicy — pure Command-or-None dispatch logic (AC-5)., Changes_Needed always auto-advances to In_Progress+DispatchWorker1., Testing path: In_Progress + pass=True → Testing → DispatchWorker2., retry_count == RETRY_CEILING (3) → Manager_Triage → None., rule_match=ESCALATE_FOUNDER short-circuits to Founder_Escalated → None., Testing + pass=False → Changes_Needed + NoOp → None., Testing + pass=True → Verified + PushAndMerge → None (handled by MANAGER). (+8 more)

### Community 10 - "Monitor Escalation Tests (legacy)"
Cohesion: 0.13
Nodes (7): DEV-164: MONITOR-as-diagnostic-layer — ESCALATE_MONITOR rule + MonitorEscalate a, ESCALATE_MONITOR is a valid RuleAction enum value (AC-1)., MonitorEscalate is a valid Action enum value (AC-1)., _engine_result(), Call engine.transition with a context dict matching transition() args., TestGlobalOverrides, TestTesting

### Community 11 - "Engine Schema Model"
Cohesion: 0.16
Nodes (20): _all_conditions(), Condition, _eval_condition(), from_dict(), from_file(), GlobalOverride, _parse_conditions(), _parse_schema() (+12 more)

### Community 12 - "Projector Internals (legacy)"
Cohesion: 0.14
Nodes (12): Process one batch from cg:dispatcher.          Creates the consumer group on fir, Process one batch from the consumer group., Projector: applies events from cg:projector to the Redis state hash., Apply a single event to state:story:{story_id}.          Dispatches to per-event, Process one batch of pending events from cg:projector.          Creates the cons, Reads events from a Redis Stream and writes them to a state hash.      Idempoten, Reads events from a Redis Stream and writes them to the story state hash.      I, Apply a single event to the state hash. (+4 more)

### Community 13 - "Event Store"
Cohesion: 0.2
Nodes (15): Redis Streams event store with optimistic concurrency control., Append-only event store backed by Redis Streams.      Optimistic concurrency is, _make_store_version_mismatch(), Unit tests for EventStore using a mock Redis client., Return (store, mock_redis) where eval raises VERSION_MISMATCH., test_ack_calls_xack_with_message_ids(), test_ack_with_no_ids_does_not_call_xack(), test_append_raises_on_version_mismatch() (+7 more)

### Community 14 - "Dispatcher + CI Gate"
Cohesion: 0.19
Nodes (11): CommandDispatcher, Reads events from a Redis Stream and returns TransitionResults.      The dispatc, Action, Unit tests for DEV-169: CI pipeline integration in state machine.  AC-8: Project, CommandDispatcher reads ci_status from the story state hash., When Redis has ci_status=success and pass=true, dispatcher routes to Verified., When Redis has ci_status=failed, dispatcher routes to Changes_Needed., ci_status is declared in _DIRECT_FIELDS so it can be written via normal event fl (+3 more)

### Community 15 - "Engine Tests"
Cohesion: 0.14
Nodes (7): Tests for the schema-driven StateMachineEngine (Phase 4, Story 9).  Proves the e, transition.py re-exports TransitionResult for backward compat., TestBacklog, TestBackwardCompat, TestBlocked, TestChangesNeeded, TestVerified

### Community 16 - "Property-Based Tests (legacy)"
Cohesion: 0.14
Nodes (13): Property-based and fuzz tests for transition() — AC-1 through AC-5., ESCALATE_FOUNDER must short-circuit to Founder_Escalated regardless of state., Random byte strings as reason_code/details must not crash registry.match()., Hypothesis-generated binary inputs must not crash registry.match()., Any valid input must produce a TransitionResult — never an exception., Calling transition() twice with identical args must return identical results., retry_count 0→3 with pass_=False from In_Progress terminates at Manager_Triage., test_escalate_founder_from_any_state() (+5 more)

### Community 17 - "Integration Test Fixtures"
Cohesion: 0.19
Nodes (8): Write minimal hash fields so execute_transition can read state + counters., _seed_story(), Integration test: Projector/Executor state write ordering (Gap 7, Story 5).  Gap, Gap 7 resolved: stale Projector replay cannot cause cascading re-dispatch., Verify test fixture _DIRECT_FIELDS excludes 'state' (Decision A)., Document Projector HSET vs Executor CAS interaction (Gap 7)., Projector.apply() does NOT write the state field (Decision A).          Even whe, GAP 7 RESOLVED (Decision A): "state" removed from _DIRECT_FIELDS.          Scena

### Community 18 - "Engine Founder Escalation"
Cohesion: 0.15
Nodes (5): ImageBuildFailed below CI_BUILD_RETRY_CEILING → RetriggerCI, stay Merged., ImageBuildCompleted writes image_sha, image_status=success, last_action_ts., TestFounderEscalated, TestImaged, TestMerged

### Community 19 - "Label Syncer API"
Cohesion: 0.24
Nodes (9): GitLabLabelSyncer, GitLabLabelSyncer — projects state transitions to GitLab issue labels.  Uses the, Applies label changes via a caller-provided sync function.      label_map maps s, Raised when a state has no entry in the label map., Applies GitLab label changes as a handshake-verified mutation.      The gitlab_c, Apply new_state label and remove old_state label; read-back verify.          No-, UnmappedStateError, ApiClient (+1 more)

### Community 20 - "Community 20"
Cohesion: 0.2
Nodes (6): In_Progress and Testing may never jump directly to Merged., In_Progress + pass=True → Testing (never Merged). DEV-181 AC regression guard., In_Progress + pass=False → In_Progress or Manager_Triage (never Merged)., Testing + Worker2 approved + CI success → Verified (never Merged). DEV-181 AC., Testing + pass=False → Changes_Needed (never Merged)., TestNoBypassToMerged

### Community 21 - "Community 21"
Cohesion: 0.22
Nodes (7): Factory for creating per-thread Redis clients (concurrency tests)., redis_factory(), Two threads race to transition the same story — exactly one wins., Two threads both try backlog -> in_progress. One succeeds, one gets None., Two threads transition different stories — both succeed., TestConcurrentTransitions, Two concurrent appends with same expected_version.          DOCUMENTS GAP 6: At

### Community 22 - "Community 22"
Cohesion: 0.2
Nodes (6): DEV-174: ImageBuild event path — State.merged → Imaged transition.  AC-8/AC-10 (, ImageBuildCompleted exits before label sync even when syncer is wired., ImageBuildCompleted from Merged → Imaged + NoOp., Any other event from Merged → Merged + NoOp., TestMergedTransition, TestProjectorImageBuild

### Community 23 - "Community 23"
Cohesion: 0.27
Nodes (8): Generic state machine engine — loads schema, evaluates transitions., StateMachineEngine, Command, next(), RetryPolicy — pure function mapping state+pass+retry to a dispatch Command., A dispatchable command produced by RetryPolicy.next()., Maps (state, pass_, retry_count, rule_match) → Command | None.      Returns None, Compute the next dispatch command, or None if escalation is required.

### Community 24 - "Community 24"
Cohesion: 0.22
Nodes (5): Integration test: EventStore TOCTOU race condition (Gap 6, Story 4).  EventStore, Append writes to both per-story and global pipeline stream., Concurrent append() calls expose the TOCTOU window (Gap 6)., Sequential appends increment version correctly., Wrong expected_version raises VersionMismatchError.

### Community 25 - "Community 25"
Cohesion: 0.28
Nodes (9): _make_store(), _make_store_with_pipeline(), Return (store, mock_redis, mock_pipe)., AC-1: every append fans out to GLOBAL_PIPELINE_STREAM., AC-1: Lua script receives both per-story and global stream as KEYS., test_append_at_version_zero_succeeds_on_empty_stream(), test_append_dual_write_includes_global_stream(), test_append_dual_write_uses_both_keys() (+1 more)

### Community 26 - "Community 26"
Cohesion: 0.31
Nodes (4): Outcome of a transition evaluation., TransitionResult, TestDefaultFallthrough, TestLoader

### Community 27 - "Community 27"
Cohesion: 0.14
Nodes (4): ESCALATE_MONITOR rule_match → Manager_Triage state (AC-1, AC-5)., ESCALATE_MANAGER and ESCALATE_MONITOR produce distinct actions., Both fail → Changes_Needed., CI failure takes priority over worker2 approval (AC-10).

### Community 28 - "Community 28"
Cohesion: 0.25
Nodes (5): DEV-181: State machine enforced as SSOT — no bypass paths to lifecycle labels., Verified → Merged only via MergeCompleted event (DEV-181)., Verified + MergeCompleted → Merged. This is the only valid Merged path., Verified + unknown event → Verified (NoOp). No unintended escapes., TestVerifiedToMerged

### Community 29 - "Community 29"
Cohesion: 0.43
Nodes (7): Unit tests for PipelineRegistry., test_get_repo_unknown_returns_none(), test_load_returns_registry_with_all_repos(), test_produces_image_false_for_state_machine(), test_produces_image_true_for_manager(), test_produces_image_unknown_repo_returns_false(), _write_pipeline_yaml()

### Community 30 - "Community 30"
Cohesion: 0.25
Nodes (5): Worker2 approved but CI result not yet received → stay in Testing (hold)., Worker2 rejected even with CI success → Changes_Needed., Worker2 rejected, CI pending → Changes_Needed (don't wait for CI)., Both signals present → Verified + PushAndMerge., TestTestingGateDualSignal

### Community 31 - "Community 31"
Cohesion: 0.25
Nodes (4): Pipeline registry: YAML-based lookup for repo pipeline steps., In-memory registry loaded from pipeline.yml.      Schema per entry:         repo, Return the entry for repo, or None if not found., Return True if the repo's steps include 'image-build' (§12).

### Community 32 - "Community 32"
Cohesion: 0.29
Nodes (6): fake_redis_server(), Shared fixtures for integration tests — TcpFakeServer with Lua support., Session-scoped TcpFakeServer bound to an auto-assigned port., Per-test Redis client. Flushes DB after each test for isolation., redis_client(), Extend the aethon namespace package to include aethon-circuit-breaker.  On this

### Community 33 - "Community 33"
Cohesion: 0.29
Nodes (5): Append event to stream with optimistic concurrency check.          Dual-writes a, Append event to stream with atomic version check (Lua script).          If globa, Read pending events from consumer group.          Returns list of parsed event d, Raised when XADD expected_version does not match actual stream length., VersionMismatchError

### Community 34 - "Community 34"
Cohesion: 0.38
Nodes (7): _Context, Read state + counters from Redis hash. Returns None if no hash., Snapshot of story state read from Redis before transition., _read_context(), RuleAction, State, StrEnum

### Community 35 - "Community 35"
Cohesion: 0.33
Nodes (3): TestArchitectDelegated, TestInProgress, TestManagerTriage

### Community 37 - "Community 37"
Cohesion: 0.33
Nodes (5): Branch coverage tests for transition.py — fills AC-6 gaps.  Covers the two Found, FounderClosed event from Founder_Escalated → Abandoned + Abandon., FounderResolved event from Founder_Escalated → Blocked + ReEnqueue., test_founder_escalated_founder_closed_goes_to_abandoned(), test_founder_escalated_founder_resolved_goes_to_blocked()

## Knowledge Gaps
- **298 isolated node(s):** `Extend the aethon namespace package to include aethon-circuit-breaker.  On this`, `Unit tests for StoryHash schema helpers (AC-11, DEV-172).`, `last_pass' is NOT in the schema — must raise.`, `The Redis key 'pass' must be declared (TypedDict uses pass_ alias).`, `Every TypedDict annotation must be derivable from the declared set.` (+293 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **30 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `execute_transition()` connect `Executor + CAS Tests` to `Integration Test Fixtures`, `Community 34`, `Transition Compat`, `Dispatcher Internals`?**
  _High betweenness centrality (0.171) - this node is a cross-community bridge._
- **Why does `StateMachineEngine` connect `Community 23` to `Executor + CAS Tests`, `Community 35`, `Transition Compat`, `Community 36`, `Monitor Escalation Tests (legacy)`, `Engine Schema Model`, `Dispatcher + CI Gate`, `Engine Tests`, `Integration Test Fixtures`, `Engine Founder Escalation`, `Community 21`, `Community 26`?**
  _High betweenness centrality (0.121) - this node is a cross-community bridge._
- **Why does `State` connect `Community 34` to `Transition Compat`, `Dispatcher Internals`, `Label Syncer + Projector Tests`, `Dispatcher + CI Gate`, `Label Syncer API`, `Community 22`, `Community 23`, `Community 30`?**
  _High betweenness centrality (0.114) - this node is a cross-community bridge._
- **Are the 41 inferred relationships involving `execute_transition()` (e.g. with `test_w1_success_state_is_testing_for_w2_guard()` and `test_w2_success_state_is_verified_for_merge_guard()`) actually correct?**
  _`execute_transition()` has 41 INFERRED edges - model-reasoned connections that need verification._
- **Are the 33 inferred relationships involving `TransitionResult` (e.g. with `TestMergedTransition` and `.test_image_build_completed_goes_to_imaged()`) actually correct?**
  _`TransitionResult` has 33 INFERRED edges - model-reasoned connections that need verification._
- **What connects `Extend the aethon namespace package to include aethon-circuit-breaker.  On this`, `Unit tests for StoryHash schema helpers (AC-11, DEV-172).`, `last_pass' is NOT in the schema — must raise.` to the rest of the system?**
  _298 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Executor + CAS Tests` be split into smaller, more focused modules?**
  _Cohesion score 0.05 - nodes in this community are weakly interconnected._