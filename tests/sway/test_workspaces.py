import json
from types import SimpleNamespace

import pytest


@pytest.fixture
def workspaces(load_script):
    return load_script("sway-workspaces")


@pytest.fixture
def play(workspaces, monkeypatch):
    """Run the server over events that are all waiting already; return the lit slots in order."""
    def run(*events, focused):
        lit = []
        emit = workspaces.Emitter.emit

        def record(self, output, slot, text, cls):
            if output == "out" and cls in ("trail", "focused") and self.last.get(
                    (output, slot)) != {"text": text, "class": cls}:
                lit.append((slot, cls))
            emit(self, output, slot, text, cls)

        state = json.dumps([{"num": focused, "output": "out", "visible": True, "focused": True}])
        stream = [json.dumps(e) + "\n" for e in events]
        monkeypatch.setattr(workspaces.Emitter, "emit", record)
        monkeypatch.setattr(workspaces, "STEP", 0.02)
        monkeypatch.setattr(workspaces.sys, "argv", ["sway-workspaces"])
        monkeypatch.setattr(workspaces, "subprocess", SimpleNamespace(
            PIPE=-1, run=lambda *a, **k: SimpleNamespace(stdout=state),
            Popen=lambda *a, **k: SimpleNamespace(stdout=iter(stream))))
        with pytest.raises(SystemExit):
            workspaces.main()
        return lit[1:]          # the first is the paint at startup
    return run


def jump(prev, cur):
    return {"change": "focus", "old": {"num": prev}, "current": {"num": cur}}


@pytest.mark.parametrize("prev, cur, slots", [
    (9, 5, [8, 7, 6]),
    (1, 4, [2, 3]),
    (4, 5, []),
])
def test_sweep_path_covers_only_the_slots_between(workspaces, prev, cur, slots):
    assert workspaces.Row(None).path(prev, cur) == slots


def test_a_newer_jump_cuts_the_sweep_short(play):
    lit = play(jump(1, 9), jump(9, 1), jump(1, 9), jump(9, 6), focused=6)
    assert lit[-3:] == [(8, "trail"), (7, "trail"), (6, "focused")]
    assert len(lit) < 8


def test_the_event_for_the_workspace_left_empty_does_not_cut_the_sweep(play):
    lit = play({"change": "init"}, jump(9, 5), {"change": "empty"}, focused=5)
    assert lit == [(8, "trail"), (7, "trail"), (6, "trail"), (5, "focused")]
