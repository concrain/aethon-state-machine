# Changelog

All notable changes to `aethon-state-machine` are documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Versioning follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [2.0.2] — 2026-12-21

system-refactor: README links on the renamed keys


## [2.0.1] — 2026-12-15

phase 5: the event store's second key by presence


## [2.0.0] — 2026-12-15

### Removed

- The pipeline domain leaves the lib: `CommandDispatcher`, `QueueManager`, `Projector`, `LabelSyncer`/`to_label`, the `transition` shim, and the `aethon-rule-registry`/`aethon-circuit-breaker` dependencies. `execute_transition` takes `after=` (a callable) in place of `label_syncer=`.

### Added

- `aethon-machine step FILE STATE EVENT [k=v...]`: the engine as a CLI; prints `NEXT ACTION`.

## [1.0.0] - 2026-05-31

### Changed

- **BREAKING:** Schema-driven engine is now the only transition evaluator. All
  pipeline-specific hardcoded logic removed (ARCH-056, HANDOFF-11). Consumers
  must supply a transition schema (YAML/JSON) at construction time.
- Promote to 1.0.0 to signal stable public API after schema extraction.

## [0.23.1] - 2026-05-31

### Fixed

- Add `aethon-state-machine` as editable dependency in `pixi.toml` so
  `pixi run python` resolves imports without manual PYTHONPATH.

## [0.23.0] - 2026-05-31

### Added

- `StateMachineEngine`: generic schema-driven engine loaded from YAML/JSON
  configuration. Replaces hardcoded `transition()` function (ARCH-056).
- `Schema`, `TransitionRule`, `GlobalOverride`, `Condition` frozen dataclasses
  for validated schema representation.
- Schema validation at construction time (unknown states/actions rejected).
- `from_file()` and `from_dict()` factory methods on `StateMachineEngine`.

### Removed

- All pipeline-specific state names, action names, and transition logic from
  the engine module. These now live in the consumer's schema file.

## [0.22.0] - 2026-05-26

### Added

- Failure event types (`DispatchFailed`, `MergeFailed`, `NackTimeout`,
  `AlertDispatchFailed`) for fire-and-forget paths (ARCH-056, ADR-057).
- Race condition, idempotency, and full lifecycle unit tests (DEV-369).
- `pytest-cov ==7.1.0` pinned with 95% coverage floor (DEV-389).

### Changed

- Version SSOT moved to `pyproject.toml` only; removed from `pixi.toml`
  (DEV-383).

### Fixed

- Replace broken `release.sh` symlink with thin wrapper (ADR-055).
