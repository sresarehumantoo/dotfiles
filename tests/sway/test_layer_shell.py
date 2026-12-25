import os
import re
from unittest import mock

import fake_gtk
import pytest


@pytest.fixture
def shell():
    module = fake_gtk.load("layer_shell")
    with mock.patch.object(module.signal, "signal"), \
            mock.patch.object(module.os, "execv"):
        yield module


@pytest.mark.parametrize("ui", ["controlcenter_ui", "calendar_ui"])
def test_the_drop_shadow_has_room(shell, ui):
    shadows = re.findall(rb"\b0 \d+(?:px)? (\d+)px rgba", fake_gtk.load(ui).CSS)
    blur = max(int(px) for px in shadows)
    panel = shell.LayerPanel("test", "center").panel
    for side in ("bottom", "start", "end"):
        (margin,), _ = getattr(panel, "set_margin_" + side).call_args
        assert margin >= 2 * blur


def test_a_lost_window_restarts_the_resolved_script(shell, tmp_path, monkeypatch):
    (tmp_path / "real").touch()
    (tmp_path / "link").symlink_to("real")
    monkeypatch.chdir(tmp_path)
    shell.run(mock.MagicMock(), "link", "left")
    monkeypatch.chdir("/")

    shell._on_window_destroy(None)

    argv = shell.os.execv.call_args.args[1]
    assert argv[1:] == [os.path.realpath(tmp_path / "real"),
                        "--server", "--anchor", "left"]


def test_sigterm_does_not_restart_the_server(shell):
    shell.run(mock.MagicMock(), "script", "left")
    shell._on_sigterm()
    shell._on_window_destroy(None)
    shell.os.execv.assert_not_called()


class FakeGdkWindow:
    def __init__(self, parent=None, x=0, y=0):
        self.parent = parent
        self.x = x
        self.y = y

    def coords_to_parent(self, x, y):
        return x + self.x, y + self.y

    def get_effective_parent(self):
        return self.parent


@pytest.mark.parametrize("button_at, inside", [((820, 40), True), ((100, 40), False)])
def test_a_press_is_measured_from_the_toplevel(shell, button_at, inside):
    """A press that a button does not consume keeps that button's coordinates."""
    toplevel = FakeGdkWindow()
    panel = shell.LayerPanel("test", "center")
    panel.get_window = lambda: toplevel
    panel.panel.translate_coordinates.return_value = (800, 0)
    panel.panel.get_allocation.return_value = mock.MagicMock(width=300, height=300)
    panel.show_panel()

    revealer = FakeGdkWindow(toplevel, 0, 0)
    button = FakeGdkWindow(revealer, *button_at)
    panel._on_button_press(panel, mock.MagicMock(window=button, x=5, y=5))

    assert panel.is_open() == inside
