from unittest import mock

import fake_gtk
import pytest


@pytest.fixture
def cal():
    return fake_gtk.load("calendar_ui")


@pytest.fixture
def window(cal):
    w = cal.Calendar.__new__(cal.Calendar)
    w.redraw = mock.MagicMock()
    w.flip_month = mock.MagicMock()
    w.fade = mock.MagicMock()
    w.panel = mock.MagicMock()
    w._closing = False
    w._focus_armed = False
    w._focus_timer = 0
    w._scrolled = 0.0
    w._notch_time = None
    return w


def scroll(cal, direction, source, dy=0.0, state=0, time=0):
    event = mock.MagicMock(
        direction=getattr(cal.Gdk.ScrollDirection, direction), state=state,
        time=time)
    event.get_scroll_deltas.return_value = (True, 0.0, dy)
    event.get_source_device().get_source.return_value = getattr(
        cal.Gdk.InputSource, source)
    return event


def flips(window):
    return [call.args[0] for call in window.flip_month.call_args_list]


def test_touchpad_flips_once_per_unit(cal, window):
    for _ in range(9):
        window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.25))
    assert flips(window) == [1, 1]


def test_touchpad_scrolls_back(cal, window):
    for _ in range(4):
        window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", -0.25))
    assert flips(window) == [-1]


def test_shift_scroll_flips_years(cal, window):
    for _ in range(4):
        window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.25, state=1))
    assert flips(window) == [12]


def test_wheel_notch_flips_one_month(cal, window):
    # What GTK3 delivers for each notch under sway, measured.
    for time in (100, 200):
        window._on_scroll(window, scroll(cal, "DOWN", "MOUSE", time=time))
        window._on_scroll(window, scroll(cal, "SMOOTH", "MOUSE", 1.5, time=time))
    assert flips(window) == [1, 1]


def test_virtual_pointer_without_notches_scrolls(cal, window):
    # A virtual pointer that names no axis source is reported as a mouse too.
    for time in (100, 200):
        window._on_scroll(window, scroll(cal, "SMOOTH", "MOUSE", 1.5, time=time))
    assert flips(window) == [1, 2]


def close(cal, window):
    """Close it and let the fade finish."""
    window.toggle_visible()
    source, = cal.GLib.pending(window._finish_hide)
    _ms, finish, _args = cal.GLib.timers.pop(source)
    finish()


def test_reopening_starts_a_fresh_scroll(cal, window):
    window.toggle_visible()
    window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.75))
    close(cal, window)
    window.toggle_visible()
    window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.75))
    assert flips(window) == []


def test_closing_fades_out_before_hiding(cal, window):
    window.toggle_visible()
    window.fade.set_reveal_child.assert_called_with(True)

    window.toggle_visible()
    window.fade.set_reveal_child.assert_called_with(False)
    assert window.get_visible()
    (ms, finish, _args), = cal.GLib.timers.values()
    assert ms == 180

    finish()
    assert not window.get_visible()


def test_a_click_during_the_fade_out_reopens(cal, window):
    window.toggle_visible()
    window.toggle_visible()
    source, = cal.GLib.pending(window._finish_hide)
    window.toggle_visible()
    cal.GLib.timers.pop(source)[1]()
    assert window.is_open()
    window.fade.set_reveal_child.assert_called_with(True)


@pytest.mark.parametrize("x, open_after", [(850, True), (100, False)])
def test_only_a_click_outside_dismisses(cal, window, x, open_after):
    # The panel's own allocation is relative to the revealer, so it says 0, 0.
    window.panel.get_allocation.return_value = mock.MagicMock(
        x=0, y=0, width=300, height=300)
    window.panel.translate_coordinates.return_value = (800, 0)
    window.toggle_visible()
    window.get_window = mock.MagicMock()
    window._on_button_press(
        window, mock.MagicMock(window=window.get_window(), x=x, y=50))
    assert window.is_open() == open_after


def test_reopening_restarts_the_focus_guard(cal, window):
    window.toggle_visible()
    close(cal, window)
    window.toggle_visible()
    assert len(cal.GLib.timers) == 1

    source, = cal.GLib.pending(window._arm_focus_close)
    _ms, arm, _args = cal.GLib.timers.pop(source)
    arm()
    assert window._focus_armed
    close(cal, window)
    window.toggle_visible()
    assert not window._focus_armed
