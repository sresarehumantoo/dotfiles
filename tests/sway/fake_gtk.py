"""Stands in for GTK, so the panel modules load with no display and no bus."""

import importlib
import sys
from pathlib import Path
from unittest import mock

SWAY = Path(__file__).resolve().parents[2] / "config" / "sway"


class FakeGLib:
    """Timers that fire only when a test says so."""

    PRIORITY_DEFAULT = 0
    MAXINT32 = 2**31 - 1

    class Error(Exception):
        message = "failed"

    def __init__(self):
        self.timers = {}
        self._ids = 0

    def timeout_add(self, ms, callback, *args):
        self._ids += 1
        self.timers[self._ids] = (ms, callback, args)
        return self._ids

    def source_remove(self, source):
        del self.timers[source]

    def pending(self, callback):
        return [source for source, timer in self.timers.items()
                if timer[1] == callback]

    @staticmethod
    def Variant(_signature, value):
        return value

    @staticmethod
    def unix_signal_add(_priority, _signum, _handler):
        pass


class FakeWidget:
    """Knows whether it is shown and enabled; every other call is recorded."""

    visible = True
    sensitive = True

    def __init__(self, **_properties):
        pass

    def __getattr__(self, name):
        if name.startswith("_"):
            raise AttributeError(name)
        setattr(self, name, mock.MagicMock())
        return getattr(self, name)

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def get_visible(self):
        return self.visible

    def set_visible(self, visible):
        self.visible = visible

    def set_sensitive(self, sensitive):
        self.sensitive = sensitive


class FakeWindow:
    visible = False

    def __init__(self, **_properties):
        pass

    def show(self):
        self.visible = True

    show_all = show

    def hide(self):
        self.visible = False

    def get_visible(self):
        return self.visible

    def _ignore(self, *_args):
        pass

    set_resizable = add = add_events = connect = _ignore


def load(name):
    """A fresh copy of panels.<name>, built on the fakes above."""
    gtk = mock.MagicMock(Window=FakeWindow)
    for widget in ("Box", "DrawingArea", "Label", "Switch"):
        setattr(gtk, widget, FakeWidget)
    repository = mock.MagicMock(GLib=FakeGLib(), Gtk=gtk)
    repository.Gdk.ModifierType.SHIFT_MASK = 1
    with mock.patch.dict(
            sys.modules, {"gi": mock.MagicMock(), "gi.repository": repository}), \
            mock.patch.object(sys, "path", [str(SWAY), *sys.path]):
        return importlib.import_module("panels." + name)
