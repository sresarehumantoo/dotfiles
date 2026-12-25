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


class FakeWindow:
    visible = False

    def show(self):
        self.visible = True

    show_all = show

    def hide(self):
        self.visible = False

    def get_visible(self):
        return self.visible


def load(name):
    """A fresh copy of panels.<name>, built on the fakes above."""
    gtk = mock.MagicMock(Window=FakeWindow)
    gtk.Box = type("Box", (), {})
    gtk.DrawingArea = type("DrawingArea", (), {})
    repository = mock.MagicMock(GLib=FakeGLib(), Gtk=gtk)
    repository.Gdk.ModifierType.SHIFT_MASK = 1
    with mock.patch.dict(
            sys.modules, {"gi": mock.MagicMock(), "gi.repository": repository}), \
            mock.patch.object(sys, "path", [str(SWAY), *sys.path]):
        return importlib.import_module("panels." + name)
