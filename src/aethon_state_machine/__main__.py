"""`aethon-machine step FILE STATE EVENT [k=v ...]` evaluates one transition of a table and prints `NEXT ACTION`; `rows FILE` prints every row's `source trigger dest action`."""

from __future__ import annotations

import sys

from aethon_state_machine.engine import StateMachineEngine


def _value(raw: str):
    low = raw.lower()
    if low in ("true", "false"):
        return low == "true"
    if low == "none":
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) >= 4 and args[0] == "step":
        engine = StateMachineEngine.from_file(args[1])
        ctx = {k: _value(v) for k, v in (a.split("=", 1) for a in args[4:] if "=" in a)}
        result = engine.transition(args[2], args[3], ctx)
        print(f"{result.next_state} {result.action}")
        return 0
    if len(args) == 2 and args[0] == "rows":
        engine = StateMachineEngine.from_file(args[1])
        for rule in engine.schema.transitions:
            print(f"{rule.source} {rule.trigger} {rule.dest} {rule.action}")
        return 0
    print("usage: aethon-machine step FILE STATE EVENT [k=v ...] | rows FILE", file=sys.stderr)
    return 0 if args[:1] == ["--help"] else 2


if __name__ == "__main__":
    sys.exit(main())
