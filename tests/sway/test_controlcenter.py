import os
import signal
import subprocess
import sys
import time
import types
from pathlib import Path
from unittest import mock

import pytest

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

    def hide(self):
        self.visible = False

    def get_visible(self):
        return self.visible


@pytest.fixture
def cc():
    gtk = mock.MagicMock(Window=FakeWindow)
    gtk.Box = type("Box", (), {})
    gtk.DrawingArea = type("DrawingArea", (), {})
    repository = mock.MagicMock(GLib=FakeGLib(), Gtk=gtk)
    path = SWAY / "sway-controlcenter"
    module = types.ModuleType("sway_controlcenter")
    module.__file__ = str(path)
    with mock.patch.dict(
            sys.modules, {"gi": mock.MagicMock(), "gi.repository": repository}):
        exec(compile(path.read_text(), str(path), "exec"), module.__dict__)
    return module


def slider(cc):
    row = cc.SliderRow.__new__(cc.SliderRow)
    row._scrubbing = False
    row._settle = 0
    return row


def wifi_row(cc):
    row = cc.Row.__new__(cc.Row)
    row.entry = mock.MagicMock()
    row.eye = mock.MagicMock()
    return row


@pytest.fixture
def panel(cc):
    p = cc.Panel.__new__(cc.Panel)
    for name in ("nm", "bt", "audio", "fade", "refresh", "set_expanded",
                 "_render_bt", "_render_sound"):
        setattr(p, name, mock.MagicMock())
    p.snap = None
    p.expanded = None
    p.error = None
    p.busy = None
    p.wifi_groups = (mock.MagicMock(), mock.MagicMock())
    for box in p.wifi_groups:
        box.get_children.return_value = [wifi_row(cc)]
    p.volume_row = slider(cc)
    p.brightness_row = slider(cc)
    p._closing = False
    p._focus_armed = False
    p._bt_pending = None
    for timer in ("_tick", "_rescan", "_coalesce", "_audio_poll",
                  "_focus_timer", "_bt_start_timer"):
        setattr(p, timer, 0)
    return p


PSK = 0x100
EAP = 0x200
SAE = 0x400
OWE = 0x800
OWE_TM = 0x1000


@pytest.mark.parametrize("rsn, wpa, flags, expected", [
    (PSK, 0, 1, ("psk", "WPA2")),
    (0, PSK, 1, ("psk", "WPA")),
    (PSK | SAE, 0, 1, ("psk", "WPA2/WPA3")),
    (SAE, 0, 1, ("sae", "WPA3")),
    (EAP, 0, 1, ("enterprise", "WPA2-Enterprise")),
    (OWE, 0, 0, ("owe", "Open (encrypted)")),
    (OWE_TM, 0, 0, ("owe", "Open (encrypted)")),
    (0, 0, 1, ("enterprise", "WEP")),
    (0, 0, 0, ("open", "Open")),
])
def test_ap_security(cc, rsn, wpa, flags, expected):
    assert cc.ap_security({"rsn": rsn, "wpa": wpa, "flags": flags}) == expected


@pytest.mark.parametrize("rsn, psk, security", [
    (PSK, "hunter22", {"key-mgmt": "wpa-psk", "psk": "hunter22"}),
    (PSK | SAE, "hunter22", {"key-mgmt": "wpa-psk", "psk": "hunter22"}),
    (SAE, "hunter22", {"key-mgmt": "sae", "psk": "hunter22"}),
    (OWE, None, {"key-mgmt": "owe"}),
    (0, None, None),
])
def test_new_profile_key_management(cc, panel, rsn, psk, security):
    panel.snap = {"wifi_dev": {"path": "/dev/1"}}
    ap = {"ssid": "cafe", "ssid_raw": b"cafe", "path": "/ap/1",
          "security": cc.ap_security({"rsn": rsn, "wpa": 0, "flags": 0})}

    panel._connect_new(ap, psk)

    settings = panel.nm.add_and_activate.call_args.args[0]
    assert settings.get("802-11-wireless-security") == security
