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
# Room for the CSS drop shadow: a Gtk.Revealer clips what its child draws outside
# it. At 48 the edge of the 36px blur is visibly cut off.
SHADOW_MARGIN = 72

# How long to ignore focus events after mapping. A layer surface emits a
# spurious focus-in -> focus-out pair within milliseconds of mapping, so an
# unguarded close-on-focus-loss handler dismisses the panel before the first
# frame -- the process exits 0 with no window and no error. Gating on "have we
# ever been focused" does not help, because that spurious focus-in already set
# it.
FOCUS_ARM_MS = 500

# Open/close fade, in milliseconds. 180 and ease-out-cubic are not picked here:
# they are what config/sway/swaync-cc-fade.patch already settled for the control
# center, and two panels on the same desktop appearing at different speeds reads
# as one of them being broken. That patch's reasoning applies unchanged -- this
# fires every time the panel is opened, and 400ms of fade on something you
# opened in order to click reads as lag rather than polish; ease-out (fast
# start, gentle settle) makes it feel like it is already arriving as the click
# lands.
#
# ⚠ IT IS A Gtk.Revealer, NOT window opacity. gtk_window_set_opacity is an X11
# facility and does nothing to a Wayland surface. A revealer also honours
# `gtk-enable-animations` for free, which is the accessibility setting the
# swaync patch was careful to respect.
FADE_MS = 180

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


DEBUG = bool(os.environ.get("SWAY_CC_DEBUG"))


def dbg(fmt, *args):
    """Trace to stderr under SWAY_CC_DEBUG=1.

    Worth keeping: every interesting failure in a layer-shell panel is about
    an event that did or did not arrive (the spurious post-map focus-out, a
    click landing outside the panel box, a dismissal nobody asked for), and
    none of that is visible from a screenshot -- a hidden panel and a panel
    that was never shown look identical.
    """
    if DEBUG:
        print(GLib.get_prgname() + ": " + (fmt % args if args else fmt), file=sys.stderr,
              flush=True)


class LayerPanel(Gtk.Window):
    """A box under the bar that fades in, and goes away on a click outside it, on
    losing focus, or on the next click on the bar."""

    def __init__(self, title, anchor):
        super().__init__(title=title)
        self._focus_armed = False
        self._focus_timer = 0
        self._closing = False
        self.set_resizable(False)

        # The surface covers the whole usable area so a click outside the panel
        # reaches us and can dismiss it, so the OFFSETS live on this box rather
        # than on the layer surface. See init_layer. That click does not pass
        # through to the window beneath, as with GNOME's shell popovers.
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.set_valign(Gtk.Align.START)
        root.set_margin_top(GAP)
        root.set_margin_bottom(SHADOW_MARGIN)
        root.set_margin_start(SHADOW_MARGIN)
        root.set_margin_end(SHADOW_MARGIN)
        if anchor == "left":
            root.set_halign(Gtk.Align.START)
            root.set_margin_start(EDGE_MARGIN)
        elif anchor == "center":
            root.set_halign(Gtk.Align.CENTER)
        else:
            root.set_halign(Gtk.Align.END)
            root.set_margin_end(EDGE_MARGIN)
        self.panel = root
        # The revealer wraps the PANEL, not the window: the surface spans the
        # whole usable area and is transparent, so fading the panel box fades
        # exactly the part anyone can see.
        self.fade = Gtk.Revealer()
        self.fade.set_transition_type(Gtk.RevealerTransitionType.CROSSFADE)
        self.fade.set_transition_duration(FADE_MS)
        self.fade.set_valign(Gtk.Align.START)
        self.fade.set_halign(root.get_halign())
        self.fade.add(root)
        self.add(self.fade)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_button_press)
        self.connect("focus-out-event", self._on_focus_out)

    def is_open(self):
        """Mapped AND not on its way out -- see hide_panel."""
        return self.get_visible() and not self._closing

    def toggle_visible(self):
        if self.is_open():
            self.hide_panel()
        else:
            self.show_panel()

    def show_panel(self):
        # Re-arm the focus guard on EVERY open, not just the first: the spurious
        # post-map focus-in/focus-out pair happens on every map, so a flag left
        # armed from the previous showing dismisses this one instantly.
        self._focus_armed = False
        self._focus_timer = GLib.timeout_add(FOCUS_ARM_MS, self._arm_focus_close)
        self._closing = False
        self.show()
        self.fade.set_reveal_child(True)

    def hide_panel(self):
        # ⚠ THE WINDOW STAYS MAPPED FOR THE LENGTH OF THE FADE, so `get_visible`
        # cannot answer "is the panel open?" on its own -- a toggle pressed
        # mid-fade-out would compute "it is open, so close it", and the click
        # would appear to do nothing. `_closing` is what the toggle actually
        # tests. The swaync control-center fade patch carries the same guard for
        # the same reason; this is not a new lesson, it is a borrowed one.
        if self._closing:
            return
        self._closing = True
        self.fade.set_reveal_child(False)
        GLib.timeout_add(FADE_MS, self._finish_hide)
        if self._focus_timer:
            GLib.source_remove(self._focus_timer)
            self._focus_timer = 0

    def _finish_hide(self):
        if self._closing:
            self.hide()
            self._closing = False
        return False  # one-shot

    # -- focus and dismissal -------------------------------------------------
    def _arm_focus_close(self):
        self._focus_timer = 0
        self._focus_armed = True
        return False

    def _on_focus_out(self, *_a):
        dbg("focus-out armed=%s open=%s", self._focus_armed, self.is_open())
        if self._focus_armed and self.is_open():
            self.hide_panel()
        return False

    def _on_button_press(self, _w, event):
        """Dismiss on a click outside the panel box.

        Hit-tested geometrically, not by asking whether a child handled the
        click: the panel's own padding is not a child widget (a Gtk.Box has no
        event window), so a click on the 6px border arrives here exactly like a
        click on the wallpaper.

        ⚠ THE RECTANGLE MUST BE TRANSLATED INTO THIS WINDOW'S COORDINATES, AND
        `self.panel.get_allocation()` IS NOT IN THEM. The panel is wrapped in
        `self.fade` for the fade-in, and a Gtk.Revealer OWNS A GdkWindow
        (`get_has_window()` is True, unlike the Gtk.Box it contains) -- so the
        panel's allocation is expressed relative to the revealer's window and
        reads x=0, y=0 wherever on screen the panel actually is, while these
        events arrive in the toplevel's space. Comparing the two made EVERY
        click on the panel test as outside and dismiss it: measured, a press on
        the sound slider arrived at (1859, 197) against panel=(0, 0 380x371).
        The size was right and the origin was not, which is why this looked
        like a slider bug rather than a hit-test bug -- widgets that consume
        their own press (buttons, rows, the switch) never reach here and went
        on working, so only the scale and the labels beside it dismissed.
        """
        alloc = self.panel.get_allocation()
        # ⚠ PyGObject returns a 2-TUPLE here, or None on failure -- NOT the
        # (ok, x, y) triple the C signature's out-params suggest. Unpacking
        # three raised ValueError inside the handler, and a handler that raises
        # returns None, i.e. False, i.e. "propagate" -- so the panel stopped
        # dismissing on ANY click and looked fixed while being broken the other
        # way round.
        origin = self.panel.translate_coordinates(self, 0, 0)
        if origin is None:
            # Not realized or not in this hierarchy: no rectangle to test
            # against. Propagate rather than guess -- a wrong dismissal is the
            # failure this whole comment is about.
            return False
        px, py = origin
        # A press no button consumed (right, middle, double) still has its
        # coordinates in that button's window.
        win, x, y = event.window, event.x, event.y
        while win != self.get_window():
            x, y = win.coords_to_parent(x, y)
            win = win.get_effective_parent()
        inside = (px <= x < px + alloc.width
                  and py <= y < py + alloc.height)
        dbg("window press b%d at (%.0f,%.0f) panel=(%d,%d %dx%d) inside=%s",
            event.button, x, y,
            px, py, alloc.width, alloc.height, inside)
        if not inside:
            self.hide_panel()
            return True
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
