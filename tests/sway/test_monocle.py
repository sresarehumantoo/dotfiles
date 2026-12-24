import pytest

CONFIG = """
set $mod Mod4
set $left h
bindsym $mod+$left focus left
bindsym $mod+Right focus right
bindsym $mod+Shift+$left move left
bindsym --locked $mod+Up focus up
bindsym $mod+f fullscreen
"""


@pytest.fixture
def monocle(load_script):
    return load_script("sway-monocle")


def test_config_bindings_expands_variables_and_skips_flagged_lines(monocle, monkeypatch):
    monkeypatch.setattr(monocle, "swaymsg", lambda *a, **k: {"config": CONFIG})
    assert monocle.config_bindings() == [
        ("Mod4+h", "focus", "left"),
        ("Mod4+Right", "focus", "right"),
        ("Mod4+Shift+h", "move", "left"),
    ]
