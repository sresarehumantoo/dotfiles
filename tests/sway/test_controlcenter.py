import os
import resource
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


def test_showing_an_open_panel_only_refreshes(cc, panel):
    panel.show_panel()
    timers = dict(cc.GLib.timers)
    panel.refresh.reset_mock()

    panel.show_panel()

    assert cc.GLib.timers == timers
    panel.nm.subscribe.assert_called_once()
    panel.refresh.assert_called_once()


def test_hiding_leaves_only_the_fade_timer(cc, panel):
    panel.show_panel()
    panel.hide_panel()
    assert [timer[0] for timer in cc.GLib.timers.values()] == [cc.FADE_MS]


def test_hiding_ends_a_scrub(cc, panel):
    panel.show_panel()
    panel.volume_row._grab()
    panel.brightness_row._scroll()

    panel.hide_panel()

    assert not panel.volume_row._scrubbing
    assert not panel.brightness_row._scrubbing
    assert not cc.GLib.pending(panel.brightness_row._settled)


def test_hiding_clears_the_typed_password(cc, panel):
    panel.show_panel()
    panel.hide_panel()
    for box in panel.wifi_groups:
        for row in box.get_children():
            row.entry.set_text.assert_called_once_with("")
            row.entry.set_visibility.assert_called_once_with(False)
            row.eye.set_label.assert_called_once_with(cc.ICON_EYE)


def test_an_earlier_bluetooth_start_does_not_fail_a_later_one(cc, panel):
    panel.bt.set_service = lambda _on, done: done(None)
    panel._bt_service(True)
    panel._bt_pending = None
    panel._bt_service(False)
    assert not cc.GLib.pending(panel._bt_start_expired)

    panel._bt_service(True)
    assert len(cc.GLib.pending(panel._bt_start_expired)) == 1


def test_a_bluetooth_start_that_expired_can_be_retried(cc, panel):
    panel.bt.set_service = lambda _on, done: done(None)
    panel._bt_service(True)
    source, = cc.GLib.pending(panel._bt_start_expired)
    _ms, expire, _args = cc.GLib.timers.pop(source)
    expire()
    assert panel.error == "Bluetooth did not start"

    panel._bt_service(True)
    assert len(cc.GLib.pending(panel._bt_start_expired)) == 1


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


@pytest.fixture
def commands(cc):
    """Every command spawned, paired with a function that ends it."""
    spawned = []

    def spawn(argv, _flags):
        proc = mock.MagicMock()
        proc.wait_async = lambda _cancel, done, *args: spawned.append(
            (argv, lambda: done(proc, None, *args)))
        return proc

    cc.Gio.Subprocess.new = spawn
    return spawned


def drain(commands):
    """The wpctl arguments of each command, in the order they ran."""
    ran = []
    for argv, finish in commands:
        ran.append(argv[argv.index("wpctl") + 1:])
        finish()
    return ran


def test_mute_and_output_switch_survive_a_volume_drag(cc, commands):
    audio = cc.Audio()
    audio.sinks = [{"id": 7}, {"id": 8}]
    audio.set_volume(0.1)
    audio.set_volume(0.2)
    audio.toggle_mute()
    audio.set_default_sink(audio.sinks[1])
    audio.set_volume(0.3)
    audio.set_volume(0.4)

    assert drain(commands) == [
        ["set-volume", "@DEFAULT_AUDIO_SINK@", "10%"],
        ["set-mute", "@DEFAULT_AUDIO_SINK@", "1"],
        ["set-default", "8"],
        ["set-volume", "@DEFAULT_AUDIO_SINK@", "40%"],
    ]


def test_mute_is_absolute(cc, commands):
    audio = cc.Audio()
    audio.set_volume(0.5)
    audio.toggle_mute()
    audio.toggle_mute()
    assert drain(commands)[1:] == [["set-mute", "@DEFAULT_AUDIO_SINK@", "0"]]


def test_a_hung_wpctl_is_killed(cc, commands, tmp_path):
    hung = tmp_path / "wpctl"
    hung.write_text("#!/bin/sh\nexec sleep 60\n")
    hung.chmod(0o755)
    cc.Audio().set_volume(0.5)
    argv, _finish = commands[0]
    env = dict(os.environ, PATH="%s:%s" % (tmp_path, os.environ["PATH"]))
    assert subprocess.run(argv, env=env, timeout=10).returncode != 0


@pytest.fixture(params=["sway-controlcenter", "sway-calendar"])
def launch(request, tmp_path):
    """Start a panel whose GTK import never finishes, i.e. one still starting."""
    stub = tmp_path / "gi"
    stub.mkdir()
    (stub / "__init__.py").write_text(
        "import os, resource, time\n"
        "hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]\n"
        "resource.setrlimit(resource.RLIMIT_FSIZE, (hard, hard))\n"
        "with open(os.environ['STARTED'], 'a') as f:\n"
        "    f.write('x')\n"
        "time.sleep(60)\n")
    started = tmp_path / "started"
    env = dict(os.environ, PYTHONPATH=str(tmp_path), STARTED=str(started),
               XDG_RUNTIME_DIR=str(tmp_path))
    procs = []

    def run(*args, **options):
        proc = subprocess.Popen(
            [sys.executable, str(SWAY / request.param), *args], env=env, **options)
        procs.append(proc)
        return proc

    def wait_until_importing_gtk(count=1):
        deadline = time.monotonic() + 10
        while not started.exists() or len(started.read_text()) < count:
            assert time.monotonic() < deadline
            time.sleep(0.01)

    run.name = request.param
    run.started = started
    run.wait_until_importing_gtk = wait_until_importing_gtk
    yield run
    for proc in procs:
        proc.kill()
        proc.wait()


@pytest.mark.parametrize("args", [["--server"], []])
def test_only_one_server_starts(launch, args):
    server = launch("--server")
    launch.wait_until_importing_gtk()

    assert launch(*args).wait(timeout=5) == 0

    assert server.poll() is None
    assert launch.started.read_text() == "x"


def test_a_click_during_startup_does_not_kill_the_server(launch):
    server = launch("--server")
    launch.wait_until_importing_gtk()
    server.send_signal(signal.SIGUSR1)
    with pytest.raises(subprocess.TimeoutExpired):
        server.wait(timeout=0.5)


def test_an_unwritable_pidfile_does_not_stop_the_panel(launch):
    def no_file_writes():
        hard = resource.getrlimit(resource.RLIMIT_FSIZE)[1]
        resource.setrlimit(resource.RLIMIT_FSIZE, (0, hard))

    launch("--server", preexec_fn=no_file_writes)
    launch.wait_until_importing_gtk()

    # Nobody can signal that one, so a click has to open a panel of its own.
    launch()
    launch.wait_until_importing_gtk(count=2)


def test_a_stale_pidfile_does_not_signal_whoever_has_the_pid_now(launch, tmp_path):
    bystander = subprocess.Popen(["sleep", "60"])
    try:
        (tmp_path / (launch.name + ".pid")).write_text(str(bystander.pid))
        launch()
        launch.wait_until_importing_gtk()
        assert bystander.poll() is None
    finally:
        bystander.kill()
        bystander.wait()
