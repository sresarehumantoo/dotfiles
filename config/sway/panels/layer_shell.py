"""What both panels need from GTK, layer-shell and the main loop."""
import os
import signal
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
# Gdk MUST be pinned too. Without this line Gdk resolves first, loads GTK 4, and
# the Gtk 3.0 requirement then fails at import. py_compile does not catch it.
gi.require_version("Gdk", "3.0")
from gi.repository import GLib, Gdk, Gtk, GtkLayerShell  # noqa: E402

# GAP IS MEASURED FROM THE USABLE AREA AND ZERO IS CORRECT -- not a missing
# setting. A layer surface anchored to TOP with exclusive_zone 0 has its margins
# resolved against the area left AFTER waybar's exclusive zone, so there is no
# bar arithmetic to do. usable_area.y is 52 here and a tiled window starts at
# exactly 52 (`gaps top -8` cancels `gaps inner 8`), so GAP 0 lines this panel's
# top edge up with the window beside it.
#
# Do not recompute this from the bar's parts. waybar's zone is height 40 +
# margin-top 6 + margin-BOTTOM 6 = 52, and the margin-bottom is the term that
# keeps getting dropped -- sway-calendar shipped at GAP 6 (landing on y58) and
# swaync at control-center-margin-top 5 (y57) from exactly that error. Measure:
#   swaymsg -t get_outputs | jq '.[0].rect, .[0].layer_shell_surfaces'
GAP = 0
EDGE_MARGIN = 10   # waybar's own margin-left/right, for the left/right anchors

# How long to ignore focus events after mapping. A layer surface emits a
# spurious focus-in -> focus-out pair within milliseconds of mapping, so an
# unguarded close-on-focus-loss handler dismisses the panel before the first
# frame -- the process exits 0 with no window and no error. Gating on "have we
# ever been focused" does not help, because that spurious focus-in already set
# it. sway-calendar carries the same guard and the full trace.
FOCUS_ARM_MS = 500

# ⚠ A LAYER SURFACE DIES WITH ITS OUTPUT, AND THAT USED TO TAKE THE SERVER
# WITH IT. gtk-layer-shell turns the compositor's `closed` event into a window
# destroy, so the plain `connect("destroy", Gtk.main_quit)` this used to carry
# meant that unplugging the dock -- or closing the lid -- while this panel
# happened to be OPEN on that output ended the resident server outright.
# Measured on sway-calendar: `swaymsg output eDP-1 disable` with the panel
# showing there killed a server that had been up for 3h43m. It self-healed,
# because a click that finds no server falls through and becomes one, but that
# click then pays the full ~366ms GTK start instead of ~35ms -- which is the
# entire reason the server exists.
#
# So a destroy in server mode is not a reason to exit, it is a reason to come
# back. `execv` closes the server lock and the fresh image takes it again. If a
# click got there first, that process is the server now and this one exits. It
# comes up HIDDEN, which is right -- the surface it had been showing was on an
# output that no longer exists.
#
# ⚠ THIS CANNOT LOOP. `--server` maps no surface at all until the first
# SIGUSR1, so immediately after a respawn there is nothing for the compositor
# to close and nothing to re-trigger it.
_respawn = None      # argv that brings this server back, set by run()
_quitting = False    # SIGTERM -- a deliberate exit, not a lost output


def _on_window_destroy(_w):
    """Come back rather than exit, unless this is a real shutdown."""
    if _quitting:
        Gtk.main_quit()
        return
    # exec resets a handled signal to its default but keeps an ignored one, so a
    # click during the respawn cannot kill it.
    signal.signal(signal.SIGUSR1, signal.SIG_IGN)
    try:
        os.execv(sys.executable, _respawn)
    except OSError:
        Gtk.main_quit()  # nothing left to try; the next click rebuilds us


def _on_sigterm(*_a):
    """Quit for real. Sets the flag _on_window_destroy checks, so teardown of
    the window on the way out is not mistaken for a lost output."""
    global _quitting
    _quitting = True
    Gtk.main_quit()
    return False


def parse_anchor(args, default):
    """The edge named by --anchor, or None once the mistake has been reported."""
    if "--anchor" not in args:
        return default
    i = args.index("--anchor")
    if i + 1 >= len(args) or args[i + 1] not in ("left", "center", "right"):
        print("--anchor takes one of: left, center, right", file=sys.stderr)
        return None
    return args[i + 1]


def load_css(css):
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def init_layer(win, app_id):
    # init_for_window MUST precede the first map -- it is what makes this a
    # zwlr_layer_surface_v1 rather than an xdg_toplevel, and a surface's role
    # cannot change once it is committed. That role is the whole reason a panel
    # appears already positioned instead of being placed mid-screen and then
    # dragged under the bar a frame later; sway-calendar carries the full
    # account of trying it the other way.
    GtkLayerShell.init_for_window(win)
    # The namespace, and the ONLY thing that sets it -- prgname does NOT, which
    # was measured the first time a layer_effects rule needed it. Must stay in
    # step with config/sway/sway-fx.
    GtkLayerShell.set_namespace(win, app_id)
    # OVERLAY, not TOP: TOP is waybar's own layer, so stacking against the bar
    # would be arbitrary.
    GtkLayerShell.set_layer(win, GtkLayerShell.Layer.OVERLAY)
    # ON_DEMAND, not EXCLUSIVE. The panels need keys, but EXCLUSIVE would hold
    # the whole session's keyboard for as long as one is open.
    GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.ON_DEMAND)
    # 0, not -1: "reserve nothing, but respect what others reserved", which is
    # what makes GAP measure from below waybar rather than from the screen edge.
    GtkLayerShell.set_exclusive_zone(win, 0)
    # Anchored on all four edges so the surface fills the usable area and a
    # click outside the panel still reaches us -- see _on_button_press. Margins
    # stay zero here on purpose: with the surface full-bleed they would inset
    # the clickable region rather than the panel.
    for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                 GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
        GtkLayerShell.set_anchor(win, edge, True)


def run(win, launcher, anchor):
    """Serve win until SIGTERM. launcher is the script to start again when the
    window is lost with its output."""
    global _respawn
    # Resolved now, not at destroy time: a resident server outlives the shell
    # that launched it, and a relative path would not.
    _respawn = [sys.executable, os.path.realpath(launcher),
                "--server", "--anchor", anchor]
    win.connect("destroy", _on_window_destroy)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGUSR1,
                         lambda *_a: (win.toggle_visible(), True)[1])
    # unix_signal_add defers to the main loop rather than running Python inside a
    # signal handler.
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, _on_sigterm)
    Gtk.main()
