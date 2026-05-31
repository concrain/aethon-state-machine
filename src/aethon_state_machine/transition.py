"""Backward compatibility — TransitionResult re-exported from engine.

The transition() function, State/Action/RuleAction enums, and all application-
specific routing logic have been removed. The engine (engine.py) is the single
transition evaluator; the schema defines the rules.
"""

from aethon_state_machine.engine import TransitionResult

__all__ = ["TransitionResult"]
