"""The CLI steps a table and lists its rows."""

from pathlib import Path

from aethon_state_machine.__main__ import main

_FIXTURE = str(Path(__file__).parent.parent / "fixtures" / "pipeline-transitions.yaml")


def test_step_prints_next_and_action(capsys):
    assert main(["step", _FIXTURE, "in_progress", "WorkerCompleted", "pass=true"]) == 0
    assert capsys.readouterr().out.strip() == "testing DispatchWorker2"


def test_rows_lists_every_transition(capsys):
    assert main(["rows", _FIXTURE]) == 0
    assert "in_progress WorkerCompleted testing DispatchWorker2" in capsys.readouterr().out


def test_usage(capsys):
    assert main(["--help"]) == 0
    assert main([]) == 2
