import pytest


@pytest.fixture
def workspaces(load_script):
    return load_script("sway-workspaces")


@pytest.mark.parametrize("prev, cur, slots", [
    (9, 5, [8, 7, 6]),
    (1, 4, [2, 3]),
    (4, 5, []),
])
def test_sweep_path_covers_only_the_slots_between(workspaces, prev, cur, slots):
    assert workspaces.Row(None).path(prev, cur) == slots
