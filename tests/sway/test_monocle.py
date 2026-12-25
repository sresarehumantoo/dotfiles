import fcntl
import os
import re
from types import SimpleNamespace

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
CONFIG_BINDS = {
    "Mod4+h": "focus left",
    "Mod4+Right": "focus right",
    "Mod4+Shift+h": "move left",
}
AREA = {"x": 10, "y": 52, "width": 1900, "height": 1138}
TILE = {"x": 10, "y": 52, "width": 950, "height": 1138}
DIALOG = {"x": 600, "y": 400, "width": 500, "height": 300}


class FakeSway:
    """Two workspaces on one output, with sway's own rules for the commands monocle sends."""

    def __init__(self):
        self.windows = {}
        self.workspace = "1"
        self.focus = None
        self.mode = "default"
        self.modes = {"default": dict(CONFIG_BINDS), "passthrough": {}}
        self.commands = []
        self.rule = None
        self.answers = True
        self.queries_until_no_output = None
        self.commands_until_killed = None
        self.raised = []        # floating windows, bottom to top

    def open(self, cid, ws=None, floating=False):
        ws = ws or self.workspace
        self.windows[cid] = {"ws": ws, "floating": floating, "sticky": False,
                             "rect": dict(DIALOG if floating else TILE)}
        if ws == self.workspace:
            self.focus = cid

    def close(self, cid):
        del self.windows[cid]
        if self.focus == cid:
            self.focus = next((c for c, w in self.windows.items()
                               if w["ws"] == self.workspace), None)

    def move(self, cid, ws):
        self.windows[cid]["ws"] = ws

    @property
    def binds(self):
        return self.modes["default"]

    def float_and_stick(self, cid):
        """`for_window [...] floating enable, sticky enable`"""
        self("[con_id=%d]" % cid, "floating enable, sticky enable")

    def float_and_stick_after(self, queries, cid):
        self.rule = [queries, cid]
        self._run_due_rule()

    def _run_due_rule(self):
        if self.rule and self.rule[0] == 0:
            cid, self.rule = self.rule[1], None
            self.float_and_stick(cid)

    def visit(self, ws, cid):
        self.workspace, self.focus = ws, cid

    def floating(self):
        return {c for c, w in self.windows.items() if w["floating"]}

    def rect(self, cid):
        return self.windows[cid]["rect"]

    def _raise(self, cid):
        self.raised = [c for c in self.raised if c != cid] + [cid]

    def _height(self, cid):
        return self.raised.index(cid) if cid in self.raised else -1

    def _node(self, cid, w):
        return {"id": cid, "type": "con", "pid": 1, "app_id": "app", "focused": cid == self.focus,
                "sticky": w["sticky"], "rect": dict(w["rect"]), "nodes": [], "floating_nodes": []}

    def _tree(self):
        workspaces = [
            {"type": "workspace", "name": name,
             "nodes": [self._node(c, w) for c, w in self.windows.items()
                       if w["ws"] == name and not w["floating"]],
             "floating_nodes": [self._node(c, self.windows[c])
                                for c in sorted(self.floating(), key=self._height)
                                if self.windows[c]["ws"] == name]}
            for name in ("1", "2")]
        outputs = [{"type": "output", "name": "__i3", "nodes": [], "floating_nodes": []}]
        if self.queries_until_no_output != 0:
            outputs.append({"type": "output", "name": "HEADLESS-1", "nodes": workspaces,
                            "floating_nodes": []})
        return {"type": "root", "nodes": outputs, "floating_nodes": []}

    def __call__(self, *args, parse=True):
        if not self.answers:
            return None
        if self.commands_until_killed is not None and args[0] != "-t":
            if self.commands_until_killed == 0:
                self.commands_until_killed = None
                raise SystemExit(0)
            self.commands_until_killed -= 1
        reply = self._reply(*args)
        if args[0] == "-t" and self.queries_until_no_output:
            self.queries_until_no_output -= 1
        return reply

    def _reply(self, *args):
        if args[:2] == ("-t", "get_workspaces"):
            if self.queries_until_no_output == 0:
                return []
            return [{"name": n, "focused": n == self.workspace, "visible": n == self.workspace,
                     "rect": dict(AREA)} for n in ("1", "2")]
        if args[:2] == ("-t", "get_version"):
            return {"variant": "sway"}
        if args[:2] == ("-t", "get_config"):
            return {"config": CONFIG}
        if args[:2] == ("-t", "get_tree"):
            tree = self._tree()
            if self.rule:
                self.rule[0] -= 1
                self._run_due_rule()
            return tree

        command = " ".join(str(a) for a in args)
        self.commands.append(command)
        mode = self.mode
        if args[0] == "mode" and len(args) > 2:
            mode, args = args[1], args[2:]
        if args[0] == "bindsym":
            self.modes[mode][args[1]] = " ".join(args[2:])
            return ""
        match = re.match(r"\[con_id=(\d+)\]\s*(.*)", command)
        if not match or int(match[1]) not in self.windows:
            return None
        if self.queries_until_no_output == 0:       # sway refuses these with no output
            return None
        cid = int(match[1])
        window = self.windows[cid]
        for part in (p.strip() for p in match[2].split(",")):
            if part == "floating enable":
                if not window["floating"]:      # sway gives it the client's own size
                    window.update(floating=True, rect=dict(DIALOG))
                    self._raise(cid)
            elif part == "sticky enable":
                window["sticky"] = True
            elif part == "floating disable":
                window["floating"] = False
            elif part == "focus":
                self.focus, self.workspace = cid, window["ws"]
                self._raise(cid)
            elif part.startswith("resize"):
                w, h = re.findall(r"(\d+) px", part)
                window["rect"].update(width=int(w), height=int(h))
            elif part.startswith("move absolute"):
                if not window["floating"]:
                    return None
                x, y = re.findall(r"(\d+) px", part)
                window["rect"].update(x=int(x), y=int(y))
                # sway re-homes a placed window on whatever workspace the output shows.
                window["ws"] = self.workspace
        return ""


@pytest.fixture
def monocle(load_script):
    return load_script("sway-monocle")


@pytest.fixture
def sway(monocle, monkeypatch):
    fake = FakeSway()
    monkeypatch.setattr(monocle, "swaymsg", fake)
    return fake


@pytest.fixture
def serve(monocle, monkeypatch):
    """Run the daemon over a list of events. A callable changes the fake between two of
    them, and a list holds events that arrive together."""
    def run(*steps):
        def batches(_):
            for step in steps:
                if callable(step):
                    step()
                else:
                    yield step if isinstance(step, list) else [step]
        monkeypatch.setattr(monocle, "batches", batches)
        monkeypatch.setattr(monocle, "subprocess", SimpleNamespace(
            PIPE=-1, Popen=lambda *a, **k: SimpleNamespace(stdout=None)))
        return monocle.serve()
    return run


def window(change, cid):
    return {"change": change, "container": {"id": cid}}


def key(command):
    return {"change": "run", "binding": {"command": command}}


def shadowed(sway):
    return sway.binds == {keys: f"nop sway-monocle {command}"
                          for keys, command in CONFIG_BINDS.items()}


def test_config_bindings_expands_variables_and_skips_flagged_lines(monocle, sway):
    assert monocle.config_bindings() == [
        ("Mod4+h", "focus", "left"),
        ("Mod4+Right", "focus", "right"),
        ("Mod4+Shift+h", "move", "left"),
    ]


def test_stepping_and_leaving_do_not_touch_a_window_that_was_already_floating(monocle, sway):
    sway.open(9, floating=True)
    sway.open(1)
    sway.open(2)
    monocle.enable("1")
    shown = []
    for _ in range(3):
        monocle.step("right")
        shown.append(sway.focus)
    monocle.disable("1")
    assert shown == [1, 2, 1]
    assert sway.rect(9) == DIALOG
    assert sway.floating() == {9}


def test_dialog_opening_in_monocle_is_left_alone(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"),
          lambda: sway.open(7, floating=True), window("new", 7), window("focus", 7))
    assert sway.rect(7) == DIALOG
    assert sway.focus == 7
    monocle.disable("1")
    assert sway.floating() == {7}


def test_sticky_windows_are_never_part_of_the_stack(monocle, sway):
    for cid in (1, 2, 8, 9):
        sway.open(cid)
    sway.float_and_stick(8)
    sway.windows[9]["sticky"] = True
    monocle.enable("1")
    shown = []
    for _ in range(3):
        monocle.step("right")
        shown.append(sway.focus)
    monocle.disable("1")
    assert set(shown) == {1, 2}
    assert sway.floating() == {8}
    assert (sway.rect(8), sway.rect(9)) == (DIALOG, TILE)


@pytest.mark.parametrize("queries", range(20))
def test_window_made_sticky_by_a_rule_after_its_new_event_is_left_alone(
        monocle, sway, serve, queries):
    """The rule may run before the daemon looks, between two looks, or on a later title."""
    for cid in (1, 2, 3):
        sway.open(cid)

    def rule_has_run():
        if sway.rule:
            sway.rule[0] = 0
            sway._run_due_rule()

    serve(lambda: sway.visit("1", 2), lambda: monocle.enable("1"),
          lambda: sway.open(7), lambda: sway.float_and_stick_after(queries, 7),
          window("new", 7), window("floating", 7), rule_has_run, window("title", 7))
    assert monocle.read_state()["1"] == {"order": [1, 2, 3], "shown": 2}
    assert sway.windows[7] == {"ws": "1", "floating": True, "sticky": True, "rect": DIALOG}
    assert sway.focus == 7


def test_window_made_sticky_while_stacked_is_not_tiled_when_it_follows_you(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    serve(lambda: monocle.enable("1"), lambda: sway.float_and_stick(3),
          lambda: sway.move(3, "2"), lambda: sway.visit("2", 3), window("focus", 3))
    assert sway.windows[3] == {"ws": "2", "floating": True, "sticky": True, "rect": DIALOG}
    assert monocle.read_state()["1"]["order"] == [1, 2]


def test_dialog_does_not_keep_a_stack_of_one_alive(monocle, sway, serve):
    sway.open(9, floating=True)
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: sway.close(2), window("close", 2))
    assert monocle.read_state() == {}
    assert sway.floating() == {9}
    assert sway.binds == CONFIG_BINDS


def test_new_tiled_window_joins_the_stack_and_is_shown(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: sway.open(3), window("new", 3))
    assert monocle.read_state()["1"] == {"order": [1, 2, 3], "shown": 3}
    assert sway.floating() == {1, 2, 3}
    assert sway.rect(3) == AREA


def test_window_opening_on_another_workspace_is_ignored(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: sway.open(8, ws="2"), window("new", 8))
    assert (sway.workspace, sway.focus) == ("1", 2)
    assert (sway.windows[8]["ws"], sway.rect(8)) == ("2", TILE)
    assert sway.floating() == {1, 2}
    assert monocle.read_state()["1"] == {"order": [1, 2], "shown": 2}


def test_reload_reinstalls_the_shadow_bindings(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    seen = []
    serve(lambda: monocle.enable("1"), lambda: seen.append(shadowed(sway)),
          lambda: sway.binds.update(CONFIG_BINDS), {"change": "reload"},
          lambda: seen.append(shadowed(sway)))
    assert seen == [True, True]


def test_reload_without_monocle_leaves_the_bindings_alone(sway, serve):
    serve({"change": "reload"})
    assert sway.binds == CONFIG_BINDS


def test_bindings_go_to_the_default_mode_while_another_is_active(monocle, sway):
    sway.open(1)
    sway.open(2)
    sway.mode = "passthrough"
    monocle.enable("1")
    assert all(command.startswith("exec ") for command in sway.binds.values())
    assert sway.modes["passthrough"] == {}
    monocle.disable("1")
    assert sway.binds == CONFIG_BINDS
    assert sway.modes["passthrough"] == {}


def test_restarted_daemon_puts_back_what_the_last_one_left(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    monocle.enable("1")
    sway.visit("2", None)
    sway.open(8)
    serve()
    assert monocle.read_state() == {}
    assert sway.floating() == set()
    assert sway.binds == CONFIG_BINDS
    assert (sway.workspace, sway.focus) == ("2", 8)


def test_window_moved_in_joins_without_taking_the_focus_and_floats_on_the_visit(
        monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    after_move = {}

    def move_in():
        sway.visit("2", None)
        sway.open(5)
        sway.open(6)
        sway.move(5, "1")

    def visit():
        after_move.update(focus=(sway.workspace, sway.focus), state=monocle.read_state()["1"])
        sway.visit("1", 5)

    serve(lambda: monocle.enable("1"), move_in, window("move", 5), visit, window("focus", 5))
    assert after_move == {"focus": ("2", 6), "state": {"order": [1, 2, 5], "shown": 2}}
    assert monocle.read_state()["1"] == {"order": [1, 2, 5], "shown": 5}
    assert sway.floating() == {1, 2, 5}
    assert sway.rect(5) == AREA


def test_stepping_to_a_tiled_window_floats_it(monocle, sway):
    sway.open(1)
    sway.open(2)
    monocle.enable("1")
    sway.open(5)
    sway.focus = 2
    monocle.step("right")
    assert sway.focus == 5
    assert 5 in sway.floating()
    assert sway.rect(5) == AREA


def test_window_moved_out_goes_back_to_tiling(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    serve(lambda: monocle.enable("1"), lambda: sway.move(2, "2"), window("move", 2))
    assert sway.floating() == {1, 3}
    assert monocle.read_state()["1"]["order"] == [1, 3]


def test_step_continues_from_the_window_the_user_focused(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    serve(lambda: monocle.enable("1"), lambda: sway.visit("1", 1), window("focus", 1))
    monocle.step("right")
    assert sway.focus == 2


def test_output_change_does_not_pull_windows_off_a_hidden_workspace(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: sway.visit("2", None),
          lambda: sway.rect(2).update(height=900), {"change": "unspecified"})
    assert sway.windows[2]["ws"] == "1"


@pytest.mark.parametrize("queries", range(8))
def test_losing_every_output_keeps_monocle(monocle, sway, serve, queries):
    """sway lists no windows until an output returns. The last output may go between two looks."""
    sway.open(1)
    sway.open(2)

    def output_returns():
        sway.queries_until_no_output = None
        sway.rect(2).update(DIALOG)

    serve(lambda: monocle.enable("1"),
          lambda: setattr(sway, "queries_until_no_output", queries),
          *[{"change": "unspecified"}] * 8, output_returns, {"change": "unspecified"})
    assert monocle.read_state() == {"1": {"order": [1, 2], "shown": 2}}
    assert sway.floating() == {1, 2}
    assert sway.rect(2) == AREA
    assert sway.binds != CONFIG_BINDS


@pytest.mark.parametrize("noticed", [True, False])
def test_shown_window_fills_the_area_after_every_loss_of_the_output(
        monocle, sway, serve, noticed):
    """The window comes back at its own size each time, and no later event confirms the new
    one. An output can be back before the daemon has looked."""
    sway.open(1)
    sway.open(2)
    changed = {"change": "unspecified"}
    sizes = []

    def output_goes():
        sway.queries_until_no_output = 0

    def output_returns():
        sway.queries_until_no_output = None
        sway.rect(2).update(DIALOG)

    serve(lambda: monocle.enable("1"),
          *[output_goes, *[changed] * noticed, output_returns, changed,
            lambda: sizes.append(dict(sway.rect(2)))] * 3)
    assert sizes == [AREA] * 3


def test_window_that_refuses_the_size_is_not_asked_again_on_every_event(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    asked = []

    def refuse():
        asked.append(sum("resize" in command for command in sway.commands))
        sway.rect(2).update(DIALOG)

    serve(lambda: monocle.enable("1"), refuse, *[window("focus", 2), refuse] * 4)
    assert asked[-1] - asked[0] == 1


def test_daemon_starting_without_an_output_leaves_the_state_for_the_next_one(
        monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    monocle.enable("1")
    sway.queries_until_no_output = 0
    serve({"change": "unspecified"}, lambda: setattr(sway, "queries_until_no_output", None),
          {"change": "unspecified"})
    assert monocle.read_state() == {"1": {"order": [1, 2], "shown": 2}}
    assert sway.floating() == {1, 2}


def test_unanswered_queries_keep_monocle(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: setattr(sway, "answers", False),
          {"change": "unspecified"}, window("focus", 2), lambda: setattr(sway, "answers", True),
          window("focus", 2))
    assert monocle.read_state() == {"1": {"order": [1, 2], "shown": 2}}
    assert sway.binds != CONFIG_BINDS


def test_leaving_keeps_the_focus_on_the_shown_window(monocle, sway):
    for cid in (1, 2, 3):
        sway.open(cid)
    monocle.enable("1")
    monocle.disable("1")
    assert sway.focus == 3


def test_leftover_lock_file_does_not_stop_the_daemon(monocle, sway, serve):
    with open(os.path.join(monocle.runtime_dir(), "server.lock"), "w") as f:
        f.write(str(os.getpid()))
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"), lambda: sway.open(3), window("new", 3))
    assert 3 in sway.floating()


def test_second_daemon_exits_and_leaves_the_state_alone(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    monocle.enable("1")
    with open(os.path.join(monocle.runtime_dir(), "server.lock"), "w") as held:
        fcntl.flock(held, fcntl.LOCK_EX)
        held.write("123")
        held.flush()
        assert serve() == 0
        assert open(held.name).read() == "123"
    assert monocle.read_state()["1"]["order"] == [1, 2]


def test_daemon_runs_the_command_a_shadow_key_carries(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    serve(lambda: monocle.enable("1"),
          key("nop sway-monocle focus right"), key("nop sway-monocle focus right"),
          key("exec something else"), key("nop sway-monocle move left"))
    assert sway.focus == 2
    assert monocle.read_state()["1"] == {"order": [2, 1, 3], "shown": 2}


def test_shadow_key_outside_monocle_does_what_the_config_says(monocle, sway, serve):
    serve(key("nop sway-monocle focus left"))
    assert "focus left" in sway.commands


def test_client_leaves_the_work_to_a_running_daemon(monocle, sway, serve, monkeypatch):
    sway.open(1)
    sway.open(2)
    monkeypatch.setattr(monocle.sys, "argv", ["sway-monocle", "toggle"])
    sent = []

    def client():
        monocle.main()
        sent.extend(c for c in sway.commands if "send_tick" in c)
        assert monocle.read_state() == {}

    serve(client, {"first": False, "payload": "sway-monocle toggle"})
    assert sent == ["-t send_tick sway-monocle toggle"]
    assert monocle.read_state()["1"]["order"] == [1, 2]


def test_batches_hold_everything_that_has_arrived(monocle):
    read, write = os.pipe()
    with open(read, "rb") as stream:
        batches = monocle.batches(stream)
        os.write(write, b'{"change": "new"}\n{"change": "focus"}\n{"chan')
        assert next(batches) == [{"change": "new"}, {"change": "focus"}]
        os.write(write, b'ge": "close"}\n')
        os.close(write)
        assert list(batches) == [[{"change": "close"}]]


def test_held_key_catches_up_in_one_step(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    focused = []
    serve(lambda: monocle.enable("1"), sway.commands.clear,
          [key("nop sway-monocle focus right"), window("focus", 3)] * 5,
          lambda: focused.extend(c for c in sway.commands if c.endswith("focus")))
    assert focused == ["[con_id=2] focus"]
    assert monocle.read_state()["1"]["shown"] == 2


def test_step_continues_from_a_window_focused_in_the_same_batch(monocle, sway, serve):
    for cid in (1, 2, 3):
        sway.open(cid)
    serve(lambda: monocle.enable("1"), lambda: sway.visit("1", 1),
          [window("focus", 1), key("nop sway-monocle focus right")])
    assert sway.focus == 2


@pytest.mark.parametrize("commands", range(16))
@pytest.mark.parametrize("command", ["on", "off"])
def test_daemon_stopped_half_way_leaves_keys_and_state_that_work(
        monocle, sway, serve, command, commands):
    sway.open(1)
    sway.open(2)
    try:
        serve(lambda: command == "off" and monocle.enable("1"),
              lambda: setattr(sway, "commands_until_killed", commands),
              {"payload": f"sway-monocle {command}"},
              lambda: setattr(sway, "commands_until_killed", None))
    except SystemExit:
        pass
    sway.commands_until_killed = None
    assert not any(bind.startswith("nop") for bind in sway.binds.values())
    if monocle.read_state():
        monocle.run("off")
    assert sway.floating() == set()
    assert sway.binds == CONFIG_BINDS


@pytest.mark.parametrize("commands", range(16))
@pytest.mark.parametrize("command", ["enable", "disable"])
def test_restart_finishes_what_a_killed_daemon_was_doing(
        monocle, sway, serve, command, commands):
    sway.open(1)
    sway.open(2)
    if command == "disable":
        monocle.enable("1")
    sway.commands_until_killed = commands
    try:
        getattr(monocle, command)("1")
    except SystemExit:
        pass
    sway.commands_until_killed = None
    serve()
    assert (monocle.read_state(), sway.floating()) == ({}, set())
    assert sway.binds == CONFIG_BINDS


def test_server_asks_for_a_restart_only_while_sway_runs(sway, serve):
    assert serve() == 1
    assert serve(lambda: setattr(sway, "answers", False)) == 0


def test_client_does_the_work_itself_without_a_daemon(monocle, sway, monkeypatch):
    sway.open(1)
    sway.open(2)
    for args, focus in ((["on"], 2), (["focus", "right"], 1), (["off"], 1)):
        monkeypatch.setattr(monocle.sys, "argv", ["sway-monocle", *args])
        assert monocle.main() == 0
        assert sway.focus == focus
    assert sway.floating() == set()
    assert sway.binds == CONFIG_BINDS


def test_stopping_daemon_leaves_keys_that_start_the_client(monocle, sway, serve):
    sway.open(1)
    sway.open(2)
    serve(lambda: monocle.enable("1"))
    assert sway.binds == {keys: f"exec {monocle.self_path()} {command}"
                          for keys, command in CONFIG_BINDS.items()}


def test_sessions_sharing_a_runtime_dir_each_have_a_daemon_and_a_state(
        monocle, sway, serve, monkeypatch):
    sway.open(1)
    sway.open(2)
    seen = []

    def other_session():
        monkeypatch.setenv("SWAYSOCK", "/run/user/1000/sway-ipc.1000.2.sock")
        serve(lambda: seen.append(monocle.read_state()))
        monkeypatch.setenv("SWAYSOCK", "/run/user/1000/sway-ipc.1000.1.sock")

    monkeypatch.setenv("SWAYSOCK", "/run/user/1000/sway-ipc.1000.1.sock")
    serve(lambda: monocle.enable("1"), other_session)
    assert seen == [{}]
    assert monocle.read_state()["1"]["order"] == [1, 2]


def test_state_of_an_earlier_sway_with_the_same_socket_name_is_dropped(
        monocle, sway, serve, monkeypatch, tmp_path):
    socket = tmp_path / "sway-ipc.1000.1.sock"
    socket.touch()
    monkeypatch.setenv("SWAYSOCK", str(socket))
    monocle.write_state({"1": {"order": [1, 2], "shown": 2}})
    os.utime(monocle.state_path(), (1, 1))
    sway.open(1, floating=True)
    sway.open(2, floating=True)
    serve()
    assert monocle.read_state() == {}
    assert sway.floating() == {1, 2}
