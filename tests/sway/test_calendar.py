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


def test_reopening_starts_a_fresh_scroll(cal, window):
    window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.75))
    window.toggle_visible()
    window._on_scroll(window, scroll(cal, "SMOOTH", "TOUCHPAD", 0.75))
    assert flips(window) == []


def test_reopening_restarts_the_focus_guard(cal, window):
    window.toggle_visible()
    window.toggle_visible()
    window.toggle_visible()
    assert len(cal.GLib.timers) == 1

    source, = cal.GLib.pending(window._arm_focus_close)
    _ms, arm, _args = cal.GLib.timers.pop(source)
    arm()
    assert window._focus_armed
    window.toggle_visible()
    window.toggle_visible()
    assert not window._focus_armed
