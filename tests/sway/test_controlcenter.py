import os
import resource
import shutil
import signal
import subprocess
import sys
import time
from unittest import mock

import fake_gtk
import pytest


@pytest.fixture
def cc():
    return fake_gtk.load("controlcenter_ui")


@pytest.fixture
def backend():
    return fake_gtk.load("backend")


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
    for name in ("nm", "bt", "audio", "fade", "refresh", "render",
                 "set_expanded", "_nm_read", "_bt_read", "_saved_read",
                 "_render_sound"):
        setattr(p, name, mock.MagicMock())
    p.snap = None
    p.bt_snap = None
    p._scan_due = False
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
    assert [timer[0] for timer in cc.GLib.timers.values()] == [cc.layer_shell.FADE_MS]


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


WIFI_ON = {"ok": True, "wireless_enabled": True, "wifi_dev": {"path": "/dev/1"}}


@pytest.fixture
def live(cc, panel):
    """The panel with its real reads, whose answers a test sends itself."""
    del panel.refresh, panel.render
    panel._render_nm = mock.MagicMock()
    panel._render_bt = mock.MagicMock()
    panel._render_display = mock.MagicMock()
    panel.switch = mock.MagicMock()
    panel._nm_read = cc.Reader(panel.nm.snapshot, panel._got_nm)
    panel._bt_read = cc.Reader(panel.bt.snapshot, panel._got_bt)
    return panel


def answer(read, *result):
    """Reply to the latest call of an asynchronous read."""
    read.call_args.args[0](*result)


def test_opening_does_not_wait_for_networkmanager(live):
    live.show_panel()
    assert live.is_open()
    live._render_nm.assert_not_called()

    answer(live.nm.snapshot, WIFI_ON)
    assert live.snap is WIFI_ON
    live._render_nm.assert_called_once()


def test_opening_scans_the_device_in_the_first_answer(live):
    live.snap = dict(WIFI_ON, wifi_dev={"path": "/dev/gone"})
    live.show_panel()
    live.nm.request_scan.assert_not_called()

    answer(live.nm.snapshot, WIFI_ON)
    live.refresh()
    answer(live.nm.snapshot, WIFI_ON)
    live.nm.request_scan.assert_called_once_with("/dev/1")


def test_an_answer_after_closing_does_not_scan(live):
    live.show_panel()
    live.hide_panel()
    answer(live.nm.snapshot, WIFI_ON)
    live.nm.request_scan.assert_not_called()


def test_an_answer_from_before_the_wifi_switch_is_not_drawn(live):
    live.refresh()
    live._on_switch(live.switch, None)
    answer(live.nm.snapshot, WIFI_ON)
    live._render_nm.assert_not_called()

    answer(live.nm.snapshot, dict(WIFI_ON, wireless_enabled=False))
    live._render_nm.assert_called_once()
    assert not live.snap["wireless_enabled"]


def test_opening_draws_the_last_known_state(live):
    live.snap = WIFI_ON
    live.bt_snap = {"adapter": None}
    live.show_panel()
    live._render_nm.assert_called_once_with(WIFI_ON)
    live._render_bt.assert_called_once_with({"adapter": None})


@pytest.mark.parametrize("snap, on", [
    ({"adapter": "/hci0", "powered": False, "running": True}, True),
    ({"adapter": "/hci0", "powered": True, "running": True}, False),
])
def test_an_answer_from_before_the_bluetooth_switch_is_not_drawn(live, snap, on):
    live.bt_snap = snap
    live.refresh()
    live._on_bt_switch(mock.MagicMock(get_active=lambda: on), None)
    live._render_bt.reset_mock()
    answer(live.bt.snapshot, snap)
    live._render_bt.assert_not_called()

    answer(live.bt.snapshot, dict(snap, powered=on))
    live._render_bt.assert_called_once()


def test_an_answer_from_before_an_action_ended_is_not_drawn(live):
    live.snap = WIFI_ON
    live._begin(b"cafe", "Connecting to cafe")
    live.refresh()
    live._done(None)
    live._render_nm.reset_mock()
    live._render_bt.reset_mock()

    answer(live.nm.snapshot, WIFI_ON)
    answer(live.bt.snapshot, {"adapter": None})
    live._render_nm.assert_not_called()
    live._render_bt.assert_not_called()

    answer(live.nm.snapshot, WIFI_ON)
    answer(live.bt.snapshot, {"adapter": None})
    live._render_nm.assert_called_once()
    live._render_bt.assert_called_once()


def test_saved_profiles_are_read_again_when_networkmanager_returns(live):
    live.refresh()
    for ok in (True, False, False):
        answer(live.nm.snapshot, dict(WIFI_ON, ok=ok))
        live.refresh()
    live._saved_read.ask.assert_not_called()

    answer(live.nm.snapshot, WIFI_ON)
    live._saved_read.ask.assert_called_once()


def test_hiding_stops_the_signals(panel):
    panel.show_panel()
    panel.hide_panel()
    panel.nm.unsubscribe.assert_called_once()
    panel.bt.unsubscribe.assert_called_once()


@pytest.fixture
def cold(cc):
    """A panel just built, with neither daemon heard from."""
    cc.Bluetooth.hardware = staticmethod(lambda: True)
    cc.Backlight.available = False
    return cc.Panel(mock.MagicMock())


def test_nothing_is_claimed_before_networkmanager_answers(cold):
    cold.show_panel()
    for group in ("known", "other", "eth", "vpn"):
        assert not getattr(cold, group + "_heading").visible
    assert not cold.switch.sensitive


def test_a_silent_networkmanager_does_not_read_as_wifi_off(cc, cold):
    answer(cold.nm.snapshot, cc.NetworkManager._describe(mock.MagicMock(), None))
    cold.subtitle.set_text.assert_called_once_with("")
    cold.placeholder.set_text.assert_called_once_with(
        "NetworkManager is not responding")


def test_bluetooth_is_not_called_off_before_it_is_known(cold):
    cold.show_panel()
    assert not cold.bt_switch.sensitive
    cold.bt_subtitle.set_text.assert_called_with("")

    cold.bt._vanished()
    cold._coalesced()
    assert cold.bt_switch.sensitive
    cold.bt_subtitle.set_text.assert_called_with("Off")


def test_a_running_bluetoothd_is_read_before_the_first_open(cold):
    cold.bt._appeared()
    cold.bt.bus.call.assert_called_once()


def test_the_bluetooth_switch_waits_for_a_bluetoothd_that_just_started(cold):
    cold.bt._vanished()
    cold.show_panel()
    assert cold.bt_switch.sensitive
    cold.bt._appeared()
    cold.render()
    assert not cold.bt_switch.sensitive


def test_an_action_shows_as_busy_before_any_answer(live):
    live.snap = WIFI_ON
    live._begin(b"cafe", "Connecting to cafe")
    live._render_nm.assert_called_once()


@pytest.fixture
def read(backend):
    calls, results = [], []
    reader = backend.Reader(calls.append, results.append)
    return reader, calls, results


def test_reads_do_not_overlap(read):
    reader, calls, results = read
    for _ in range(3):
        reader.ask()
    assert len(calls) == 1

    calls[0]("old")
    assert len(calls) == 2
    calls[1]("new")
    assert len(calls) == 2
    assert results == ["old", "new"]


def test_a_discarded_read_is_repeated(read):
    reader, calls, results = read
    reader.ask()
    reader.discard()
    calls[0]("stale")
    calls[1]("fresh")
    assert results == ["fresh"]


def test_discarding_with_nothing_out_reads_nothing(read):
    reader, calls, _results = read
    reader.discard()
    reader.ask()
    calls[0]("fresh")
    assert len(calls) == 1


class FakeBus:
    """Holds each asynchronous call until the test replies to it."""

    def __init__(self, error):
        self.error = error
        self.calls = []

    def call(self, *args):
        self.calls.append(args)

    def call_finish(self, res):
        if res is None:
            raise self.error()
        return mock.MagicMock(unpack=lambda: (res,))

    def reply(self, call, value):
        call[-1](self, value)


@pytest.fixture
def nm(backend):
    bus = FakeBus(backend.GLib.Error)
    backend.Gio.bus_get_sync = lambda *_args: bus
    return backend.NetworkManager()


def wifi_profile(ssid, name):
    return {"connection": {"type": "802-11-wireless", "id": name},
            "802-11-wireless": {"ssid": ssid}}


def test_saved_profiles_keep_their_order(nm):
    done = mock.MagicMock()
    nm.reload_saved(done)
    listing, = nm.bus.calls
    nm.bus.reply(listing, ["/1", "/2", "/3"])
    _listing, first, second, third = nm.bus.calls

    nm.bus.reply(third, wifi_profile(b"cafe", "cafe 2"))
    nm.bus.reply(second, None)
    done.assert_not_called()
    nm.bus.reply(first, wifi_profile(b"cafe", "cafe"))

    done.assert_called_once_with()
    assert [c["id"] for c in nm.saved_wifi[b"cafe"]] == ["cafe", "cafe 2"]


@pytest.mark.parametrize("listing", [None, []])
def test_no_saved_profiles_still_answers(nm, listing):
    nm.saved_wifi = {b"gone": []}
    done = mock.MagicMock()
    nm.reload_saved(done)
    nm.bus.reply(nm.bus.calls[0], listing)
    done.assert_called_once_with()
    assert nm.saved_wifi == {}


def test_a_silent_networkmanager_is_reported(nm):
    done = mock.MagicMock()
    nm.snapshot(done)
    nm.bus.reply(nm.bus.calls[0], None)
    snap, = done.call_args.args
    assert not snap["ok"]


@pytest.fixture
def bt(backend):
    return backend.Bluetooth(FakeBus(backend.GLib.Error), mock.MagicMock())


def test_bluetooth_answers_at_once_while_bluetoothd_is_down(bt):
    done = mock.MagicMock()
    bt.snapshot(done)
    snap, = done.call_args.args
    assert snap["adapter"] is None
    assert bt.bus.calls == []


def test_bluetoothd_exiting_during_a_read(bt):
    done = mock.MagicMock()
    bt._appeared()
    bt.snapshot(done)
    bt._vanished()
    bt.bus.reply(bt.bus.calls[0], None)
    snap, = done.call_args.args
    assert not snap["running"]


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
def test_ap_security(backend, rsn, wpa, flags, expected):
    assert backend.ap_security({"rsn": rsn, "wpa": wpa, "flags": flags}) == expected


@pytest.mark.parametrize("rsn, psk, security", [
    (PSK, "hunter22", {"key-mgmt": "wpa-psk", "psk": "hunter22"}),
    (PSK | SAE, "hunter22", {"key-mgmt": "wpa-psk", "psk": "hunter22"}),
    (SAE, "hunter22", {"key-mgmt": "sae", "psk": "hunter22"}),
    (OWE, None, {"key-mgmt": "owe"}),
    (0, None, None),
])
def test_new_profile_key_management(backend, panel, rsn, psk, security):
    panel.snap = {"wifi_dev": {"path": "/dev/1"}}
    ap = {"ssid": "cafe", "ssid_raw": b"cafe", "path": "/ap/1",
          "security": backend.ap_security({"rsn": rsn, "wpa": 0, "flags": 0})}

    panel._connect_new(ap, psk)

    settings = panel.nm.add_and_activate.call_args.args[0]
    assert settings.get("802-11-wireless-security") == security


@pytest.fixture
def commands(backend):
    """Every command spawned, paired with a function that ends it."""
    spawned = []

    def spawn(argv, _flags):
        proc = mock.MagicMock()
        proc.wait_async = lambda _cancel, done, *args: spawned.append(
            (argv, lambda: done(proc, None, *args)))
        return proc

    backend.Gio.Subprocess.new = spawn
    return spawned


def drain(commands):
    """The wpctl arguments of each command, in the order they ran."""
    ran = []
    for argv, finish in commands:
        ran.append(argv[argv.index("wpctl") + 1:])
        finish()
    return ran


def test_mute_and_output_switch_survive_a_volume_drag(backend, commands):
    audio = backend.Audio()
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


def test_mute_is_absolute(backend, commands):
    audio = backend.Audio()
    audio.set_volume(0.5)
    audio.toggle_mute()
    audio.toggle_mute()
    assert drain(commands)[1:] == [["set-mute", "@DEFAULT_AUDIO_SINK@", "0"]]


def test_a_hung_wpctl_is_killed(backend, commands, tmp_path):
    hung = tmp_path / "wpctl"
    hung.write_text("#!/bin/sh\nexec sleep 60\n")
    hung.chmod(0o755)
    backend.Audio().set_volume(0.5)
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
            [sys.executable, str(run.script), *args], env=env, **options)
        procs.append(proc)
        return proc

    def wait_until_importing_gtk(count=1):
        deadline = time.monotonic() + 10
        while not started.exists() or len(started.read_text()) < count:
            assert time.monotonic() < deadline
            time.sleep(0.01)

    run.name = request.param
    run.env = env
    run.script = fake_gtk.SWAY / request.param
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


def test_a_panel_starts_with_a_safe_path(launch):
    launch.env["PYTHONSAFEPATH"] = "1"
    launch("--server")
    launch.wait_until_importing_gtk()


def test_a_packaged_panel_starts_from_its_link(launch, tmp_path):
    """Packages link one script into a content directory nothing can write to."""
    content = tmp_path / "content"
    shutil.copytree(fake_gtk.SWAY, content,
                    ignore=shutil.ignore_patterns("__pycache__"))
    link = tmp_path / "bin" / launch.name
    link.parent.mkdir()
    link.symlink_to(content / launch.name)
    launch.script = link
    launch.env.pop("PYTHONDONTWRITEBYTECODE", None)
    (content / "panels").chmod(0o555)
    try:
        server = launch("--server")
        launch.wait_until_importing_gtk()
        assert launch().wait(timeout=5) == 0
        assert server.poll() is None
        assert launch.started.read_text() == "x"
    finally:
        (content / "panels").chmod(0o755)
