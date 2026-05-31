"""Schema-driven state machine engine — generic interpreter (Decision H, I, J).

The engine loads transition rules from a schema (JSON or YAML) at construction
time and evaluates them as a flat table with first-match-wins semantics.
States and actions are plain strings validated at load (Decision I).
Schema is injected via constructor (Decision J).

Pattern: pytransitions — engine interprets config, app provides schema.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class SchemaValidationError(Exception):
    """Raised when a schema is malformed or has structural issues."""


# ---------------------------------------------------------------------------
# Schema model (frozen dataclasses)
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Condition:
    """Single predicate evaluated against transition context."""
    field: str
    op: str     # eq, ne, lt, gt, le, ge, in
    value: Any


@dataclass(frozen=True, slots=True)
class TransitionRule:
    """One row in the flat transition table."""
    source: str
    trigger: str          # event type, or "*" for any
    dest: str
    action: str
    conditions: tuple[Condition, ...] = ()
    unless: tuple[str, ...] = ()     # skip if current_state in unless


@dataclass(frozen=True, slots=True)
class GlobalOverride:
    """Override evaluated before state-specific rules."""
    dest: str
    action: str
    rule_match: str | None = None     # matches context["rule_match"]
    event: str | None = None          # matches event_type
    events: tuple[str, ...] = ()      # matches event_type in set
    conditions: tuple[Condition, ...] = ()
    unless: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TransitionResult:
    """Outcome of a transition evaluation."""
    next_state: str
    action: str


@dataclass(frozen=True, slots=True)
class Schema:
    """Validated schema loaded from config."""
    states: frozenset[str]
    terminal_states: frozenset[str]
    actions: frozenset[str]
    transitions: tuple[TransitionRule, ...]
    global_overrides: tuple[GlobalOverride, ...]
    config: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Condition evaluation
# ---------------------------------------------------------------------------

_OPS = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "lt": lambda a, b: a < b,
    "gt": lambda a, b: a > b,
    "le": lambda a, b: a <= b,
    "ge": lambda a, b: a >= b,
    "in": lambda a, b: a in b,
}


def _eval_condition(cond: Condition, ctx: dict[str, Any]) -> bool:
    actual = ctx.get(cond.field)
    if actual is None:
        return False
    op_fn = _OPS.get(cond.op)
    if op_fn is None:
        raise SchemaValidationError(f"Unknown condition operator: {cond.op!r}")
    return op_fn(actual, cond.value)


def _all_conditions(conds: tuple[Condition, ...], ctx: dict[str, Any]) -> bool:
    return all(_eval_condition(c, ctx) for c in conds)


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------


class StateMachineEngine:
    """Generic state machine engine — loads schema, evaluates transitions."""

    def __init__(self, schema: Schema) -> None:
        self._schema = schema

    @property
    def schema(self) -> Schema:
        return self._schema

    @classmethod
    def from_dict(cls, config: dict[str, Any]) -> "StateMachineEngine":
        """Build engine from a config dict. Validates at construction."""
        schema = _parse_schema(config)
        return cls(schema)

    @classmethod
    def from_file(cls, path: str | Path) -> "StateMachineEngine":
        """Load schema from JSON or YAML file (extension-detected)."""
        p = Path(path)
        text = p.read_text()
        if p.suffix in (".yaml", ".yml"):
            import yaml
            config = yaml.safe_load(text)
        elif p.suffix == ".json":
            config = json.loads(text)
        else:
            raise SchemaValidationError(
                f"Unsupported schema format: {p.suffix!r} (use .json, .yaml, or .yml)"
            )
        return cls.from_dict(config)

    def transition(
        self,
        current_state: str,
        event_type: str,
        context: dict[str, Any] | None = None,
    ) -> TransitionResult:
        """Evaluate transition rules. First match wins."""
        ctx = context or {}

        # Global overrides first
        for ov in self._schema.global_overrides:
            if current_state in ov.unless:
                continue
            if ov.rule_match and ctx.get("rule_match") != ov.rule_match:
                continue
            if ov.event and event_type != ov.event:
                continue
            if ov.events and event_type not in ov.events:
                continue
            if not ov.rule_match and not ov.event and not ov.events:
                continue  # must match on something
            if not _all_conditions(ov.conditions, ctx):
                continue
            dest = current_state if ov.dest == "_current" else ov.dest
            return TransitionResult(dest, ov.action)

        # State-specific transition rules (flat table, first match wins)
        for rule in self._schema.transitions:
            if rule.source != current_state:
                continue
            if rule.trigger != "*" and rule.trigger != event_type:
                continue
            if current_state in rule.unless:
                continue
            if not _all_conditions(rule.conditions, ctx):
                continue
            return TransitionResult(rule.dest, rule.action)

        # Default: NoOp
        return TransitionResult(current_state, "NoOp")


# ---------------------------------------------------------------------------
# Schema parsing + validation
# ---------------------------------------------------------------------------


def _parse_conditions(raw: list[dict] | None) -> tuple[Condition, ...]:
    if not raw:
        return ()
    return tuple(
        Condition(field=c["field"], op=c["op"], value=c["value"])
        for c in raw
    )


def _parse_schema(config: dict[str, Any]) -> Schema:
    """Parse and validate a raw config dict into a Schema."""
    states = config.get("states")
    if not states:
        raise SchemaValidationError("Schema must declare 'states'")
    state_set = frozenset(states)

    actions = config.get("actions")
    if actions is None:
        raise SchemaValidationError("Schema must declare 'actions'")
    action_set = frozenset(actions) | frozenset({"NoOp"})

    terminal = frozenset(config.get("terminal_states", []))

    overrides = []
    for ov in config.get("global_overrides", []):
        overrides.append(GlobalOverride(
            dest=ov["dest"],
            action=ov["action"],
            rule_match=ov.get("rule_match"),
            event=ov.get("event"),
            events=tuple(ov.get("events", [])),
            conditions=_parse_conditions(ov.get("conditions")),
            unless=tuple(ov.get("unless", [])),
        ))

    rules = []
    for row in config.get("transitions", []):
        rules.append(TransitionRule(
            source=row["source"],
            trigger=row.get("trigger", "*"),
            dest=row["dest"],
            action=row["action"],
            conditions=_parse_conditions(row.get("conditions")),
            unless=tuple(row.get("unless", [])),
        ))

    _validate_references(state_set, action_set, rules, overrides)

    return Schema(
        states=state_set,
        terminal_states=terminal,
        actions=action_set,
        transitions=tuple(rules),
        global_overrides=tuple(overrides),
        config=config.get("config", {}),
    )


def _validate_references(
    states: frozenset[str],
    actions: frozenset[str],
    rules: list[TransitionRule],
    overrides: list[GlobalOverride],
) -> None:
    """Check all dest states and actions reference declared values."""
    errors: list[str] = []
    for i, r in enumerate(rules):
        if r.source not in states:
            errors.append(f"transitions[{i}]: unknown source state {r.source!r}")
        if r.dest not in states:
            errors.append(f"transitions[{i}]: unknown dest state {r.dest!r}")
        if r.action not in actions:
            errors.append(f"transitions[{i}]: unknown action {r.action!r}")
    for i, ov in enumerate(overrides):
        if ov.dest not in states and ov.dest != "_current":
            errors.append(f"global_overrides[{i}]: unknown dest state {ov.dest!r}")
        if ov.action not in actions:
            errors.append(f"global_overrides[{i}]: unknown action {ov.action!r}")
    if errors:
        raise SchemaValidationError(
            f"Schema validation failed:\n" + "\n".join(f"  - {e}" for e in errors)
        )
