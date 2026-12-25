"""The calendar's window."""
import calendar
import datetime as dt
import locale
import os
import sys

from panels import layer_shell  # first: it pins the GTK version
from gi.repository import Gdk, GLib, Gtk

from panels.layer_shell import EDGE_MARGIN, FOCUS_ARM_MS, GAP

APP_ID = "sway-calendar"

# md-chevron_left / md-chevron_right. Written as escapes, not raw bytes: every
# Nerd Font icon is in Plane 15, and config/waybar/config records how easily a
# non-UTF-8-clean tool strips those characters invisibly. Escapes survive that.
CHEVRON_LEFT = "\U000f0141"
CHEVRON_RIGHT = "\U000f0142"

WEEKS = 6  # fixed row count, so flipping months never resizes the window

# ⚠ THIS PANEL IS THE ONE PLACE ON THIS DESKTOP THAT IS NOT IosevkaTerm, and
# that is deliberate. Everything else here (bar, swaync, terminal) is monospace
# because it shows aligned columns of data; a calendar is UI chrome, and set in a
# terminal face it reads as a printout — cramped weekday headings, typewriter
# digits, a month name that looks like log output. Cantarell is the desktop's
# actual UI font (`gsettings get org.gnome.desktop.interface font-name` ->
# 'Cantarell 11') and is what GNOME's own shell calendar uses, which is the thing
# this is modelled on.
#
# Alignment does not suffer: Cantarell carries `tnum` (verified in its GSUB), so
# the digits are tabular and the columns line up despite the face being
# proportional. Each cell is also a fixed-width button with centerd text, so
# glyph advance is not load-bearing anyway.
#
# ⚠ GTK3 CSS FONT-FEATURE SYNTAX IS NOT THE WEB'S. Measured against the real
# parser:
#     font-feature-settings: "tnum" 1;      REJECTED — "Junk at end of value"
#     font-feature-settings: "tnum";        OK
#     font-variant-numeric: tabular-nums;   REJECTED — not a valid property
# And remember one bad property discards the WHOLE stylesheet, so verify with
# Gtk.CssProvider().load_from_data() — which RAISES GError, it does not merely
# emit parsing-error — before shipping any change here.
#
# ⚠ button.nav KEEPS THE NERD FONT. The chevrons are md-chevron_left/right in
# Plane 15 and Cantarell does not have them (verified against its cmap); without
# an explicit family the arrows would fall through to whatever fontconfig picks.
CSS = b"""
/* !! THE WINDOW IS TRANSPARENT AND THE PANEL CARRIES THE BACKGROUND. The surface
   spans the whole usable area so that clicks landing outside the panel reach us
   and can dismiss it (see _on_button_press) -- a window background would paint
   the entire screen instead. The visible box is box.calendar; that is the one
   that must be opaque.
   Two syntax notes, both of which discard the WHOLE stylesheet if broken:
   GTK3 CSS comments are C-style, so a `#` line here is a parse error; and this
   literal is a Python BYTES string, so it must stay pure ASCII -- a stray warning
   glyph here fails at import with "bytes can only contain ASCII literal
   characters". Keep prose outside the literal. */
window { background-color: transparent; }
/* The panel body. Same dark pigment and lit edge as the bar's pills and the
   swaync panel -- see config/waybar/style.css. It was #1e1e2e flat, which is a
   different material from everything it sits next to.
   Alpha is high for the same reason swaync's is: this surface is NOT reliably
   blurred (a layer_effects rule exists for it, but blur on a panel-sized
   surface spills past its edge -- measured on swaync), so anything showing
   through arrives sharp.
   !! THE ROUNDING IS THIS border-radius, NOT the compositor. `layer_effects`
   for the "sway-calendar" namespace carries a corner_radius, but it applies to
   the SURFACE, which spans the whole usable area and is transparent -- so it
   rounds nothing anyone can see. 16px to match fuzzel's `radius=16` and the
   waybar pills; the panel sits directly under the clock pill and read as a
   different material with square corners. */
box.calendar {
    background-color: rgba(11, 11, 17, 0.94);
    border-radius: 16px;
    /* !! THE DROP SHADOWS HAVE TO COME FROM HERE, because the compositor's are
       disabled for this namespace -- see config/sway/sway-fx. SwayFX shadows the
       layer SURFACE, and this one spans the WHOLE USABLE AREA (so a click
       outside the panel can dismiss it), so its shadow landed as a full-width
       band under the bar rather than around the calendar. Same numbers as
       swaync, which has the same surface-vs-panel mismatch.
       The first entry is the lit top hairline and must stay FIRST and inset;
       the rest are the drop shadow. */
    box-shadow: inset 0 1px 0 rgba(205, 214, 244, 0.10),
                0 1px 2px rgba(17, 17, 27, 0.55),
                0 0 10px rgba(17, 17, 27, 0.65),
                0 12px 36px rgba(17, 17, 27, 0.60);
    padding: 10px 12px 12px 12px;
}

/* Header ------------------------------------------------------------------ */
box.header { margin-bottom: 6px; }
button.nav {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #a6adc8; padding: 2px 8px;
    border-radius: 8px; min-width: 28px;
    font-family: "IosevkaTerm Nerd Font", monospace; font-size: 16px;
}
button.nav:hover { background-color: rgba(205, 214, 244, 0.07); color: #cdd6f4; }
button.title {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #cdd6f4; font-weight: bold;
    font-family: Cantarell, sans-serif; font-size: 15px;
    border-radius: 8px; padding: 3px 12px;
}
button.title:hover { background-color: rgba(205, 214, 244, 0.07); }

/* Grid -------------------------------------------------------------------- */
label.weekday {
    color: #6c7086; font-size: 11px; font-weight: bold;
    font-family: Cantarell, sans-serif;
    letter-spacing: 0.06em;
    padding-bottom: 6px;
}
button.day {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #cdd6f4;
    font-family: Cantarell, sans-serif; font-size: 14px;
    font-feature-settings: "tnum";
    min-width: 34px; min-height: 32px; padding: 0;
    border-radius: 16px;
}
button.day:hover { background-color: rgba(205, 214, 244, 0.07); }
/* Days belonging to the neighbouring month: present, but clearly not this
   month. GNOME shows these rather than leaving holes, which keeps the grid a
   stable 6x7 and makes the month boundary readable. */
button.day.dim { color: #45475a; }
/* Today and the selection are both EDGE cues now, which is what lets them show
   at once without one hiding the other.
   !! Today was a solid #89b4fa fill. That is the saturated fill Apple's Liquid
   Glass guidance warns against -- a tint should modulate the material rather
   than paint over it -- and it was the last blue left on this desktop after the
   bar dropped its accent. It is now the same dark pigment + lit hairline as the
   bar's focused workspace chip, so the two read as one system.
   Today is FILLED pigment plus a full ring; selected is a ring only. */
button.day.today {
    background-color: rgba(17, 17, 27, 0.55);
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.30);
    color: #cdd6f4; font-weight: bold;
}
button.day.today:hover { background-color: rgba(17, 17, 27, 0.75); }
button.day.selected { box-shadow: inset 0 0 0 2px rgba(205, 214, 244, 0.55); }
/* Both at once: the selection ring wins on the outside, today's fill stays. */
button.day.today.selected {
    box-shadow: inset 0 0 0 2px rgba(205, 214, 244, 0.55);
}

/* Footer ------------------------------------------------------------------ */
label.footer {
    color: #a6adc8; font-size: 12px;
    font-family: Cantarell, sans-serif;
    font-feature-settings: "tnum";
    padding-top: 10px;
}
"""


def first_weekday():
    """calendar.MONDAY or calendar.SUNDAY. See the warning in sway-calendar."""
    env = os.environ.get("SWAY_CALENDAR_FIRST_WEEKDAY", "").strip().lower()
    if env in ("monday", "mon", "1"):
        return calendar.MONDAY
    if env in ("sunday", "sun", "0", "7"):
        return calendar.SUNDAY
    return calendar.SUNDAY  # en_US, the locale this desktop runs


def add_months(d, n):
    """Shift a date by n months, clamping the day to the target month's length.

    Naive arithmetic on the day number is what produces 31 February. Jan 31
    plus one month is Feb 28/29 here, and that is also what makes arrow-key
    navigation across a month boundary land somewhere sane.
    """
    total = (d.year * 12 + (d.month - 1)) + n
    year, month = divmod(total, 12)
    month += 1
    return d.replace(year=year, month=month,
                     day=min(d.day, calendar.monthrange(year, month)[1]))


def month_weeks(year, month, firstweekday):
    """A fixed WEEKS x 7 matrix of dates covering `month`, plus its edges.

    `monthdatescalendar` returns only as many whole weeks as the month spans
    (4 to 6), so the window would change height as you flip. Pad to WEEKS.
    """
    weeks = calendar.Calendar(firstweekday).monthdatescalendar(year, month)
    while len(weeks) < WEEKS:
        nxt = weeks[-1][-1] + dt.timedelta(days=1)
        weeks.append([nxt + dt.timedelta(days=i) for i in range(7)])
    return weeks[:WEEKS]


class Calendar(Gtk.Window):
    def __init__(self, anchor="center"):
        super().__init__(title="Calendar")
        self.set_resizable(False)
        self.anchor = anchor
        self._focus_armed = False
        self._scrolled = 0.0   # smooth travel not yet worth a flip
        self._notch_time = None

        self.today = dt.date.today()
        self.selected = self.today
        self.shown = self.today.replace(day=1)
        self.firstweekday = first_weekday()

        # ⚠ THE SURFACE COVERS THE WHOLE USABLE AREA; THIS BOX IS THE VISIBLE
        # PANEL. That is what makes click-outside-to-dismiss possible at all — a
        # surface sized to the panel receives only clicks that land ON the panel,
        # so a click anywhere else goes to whatever is underneath and we never hear
        # about it. Covering the area means every click arrives here and
        # _on_button_press can decide (see it for the inside/outside test).
        #
        # Consequence, and it is the intended one: while the calendar is open it is
        # modal — the dismissing click does not pass through to the window beneath.
        # GNOME's shell popovers behave the same way.
        #
        # The offsets therefore live on this widget, not on the layer surface: the
        # surface is anchored to all four edges with zero margins, and GAP /
        # EDGE_MARGIN inset the panel within it. Since the surface's top edge is
        # the usable area's top (waybar's exclusive zone already subtracted), a
        # GAP of 6 still lands the panel on y52.
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.get_style_context().add_class("calendar")
        root.set_valign(Gtk.Align.START)
        root.set_margin_top(GAP)
        if anchor == "left":
            root.set_halign(Gtk.Align.START)
            root.set_margin_start(EDGE_MARGIN)
        elif anchor == "right":
            root.set_halign(Gtk.Align.END)
            root.set_margin_end(EDGE_MARGIN)
        else:
            root.set_halign(Gtk.Align.CENTER)
        self.panel = root
        self.add(root)

        # Header: ‹  <Month Year>  ›
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        header.get_style_context().add_class("header")
        prev = Gtk.Button(label=CHEVRON_LEFT)
        nxt = Gtk.Button(label=CHEVRON_RIGHT)
        self.title = Gtk.Button()
        for w, cls in ((prev, "nav"), (self.title, "title"), (nxt, "nav")):
            w.get_style_context().add_class(cls)
            w.set_can_focus(False)  # keep the window's key handler in charge
        prev.connect("clicked", lambda _b: self.flip_month(-1))
        nxt.connect("clicked", lambda _b: self.flip_month(1))
        self.title.connect("clicked", lambda _b: self.go_today())
        header.pack_start(prev, False, False, 0)
        header.pack_start(self.title, True, True, 0)
        header.pack_start(nxt, False, False, 0)
        root.pack_start(header, False, False, 0)

        self.grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=False)
        root.pack_start(self.grid, False, False, 0)

        # Weekday headings, ordered from firstweekday. calendar.day_abbr is
        # locale-aware once setlocale has run (it formats a real date).
        for col in range(7):
            wd = (self.firstweekday + col) % 7
            lab = Gtk.Label(label=calendar.day_abbr[wd][:2])
            lab.get_style_context().add_class("weekday")
            self.grid.attach(lab, col, 0, 1, 1)

        # Day buttons are created once and relabeled on every redraw; rebuilding
        # 42 widgets per flip would show as a visible hitch.
        self.cells = []
        for row in range(WEEKS):
            for col in range(7):
                b = Gtk.Button()
                b.get_style_context().add_class("day")
                b.set_can_focus(False)
                b.connect("clicked", self._on_day_clicked)
                self.grid.attach(b, col, row + 1, 1, 1)
                self.cells.append(b)

        self.footer = Gtk.Label(xalign=0.5)
        self.footer.get_style_context().add_class("footer")
        root.pack_start(self.footer, False, False, 0)

        self.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK
                        | Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("scroll-event", self._on_scroll)
        self.connect("button-press-event", self._on_button_press)
        self.connect("key-press-event", self._on_key)
        # ⚠ CLOSE-ON-FOCUS-LOSS MUST BE ARMED ON A TIMER, and the obvious guards
        # do not work. As an xdg_toplevel a bare focus-out handler was correct
        # (an xdg_toplevel can, which is what the
        # retired sway-quickpanel relied on). On a layer surface it is not: traced
        # with signal logging, the surface emits
        #     map-event -> focus-in -> focus-out
        # within milliseconds of mapping, unprompted. So an unguarded handler
        # quits before the first frame — the script exits 0 instantly with no
        # window, no output and no error — and gating on "have we ever had focus"
        # does not help either, because that spurious focus-in already set it.
        # Hence a short arming delay: ignore focus events during the startup
        # churn, then behave normally. After the user has clicked the calendar
        # once, clicking away dismisses it as expected.
        self._focus_timer = GLib.timeout_add(FOCUS_ARM_MS, self._arm_focus_close)
        self.connect("focus-out-event", self._on_focus_out)

        self.redraw()


    # -- click outside ----------------------------------------------------
    def _on_button_press(self, _w, event):
        """Dismiss on a click that lands outside the panel box.

        Tested against the panel's ALLOCATION rather than by asking "did a child
        widget handle this?", because the panel's own padding is not a child: the
        Box has no event window of its own, so a click on the 12px border inside
        the panel arrives here exactly like a click on the wallpaper. Only the
        geometry distinguishes them, and dismissing on a click just inside your own
        border would feel broken.
        """
        alloc = self.panel.get_allocation()
        inside = (alloc.x <= event.x < alloc.x + alloc.width
                  and alloc.y <= event.y < alloc.y + alloc.height)
        if not inside:
            self.hide()
            return True
        return False  # let the day/nav buttons see it

    # -- visibility -------------------------------------------------------
    def toggle_visible(self):
        """Called from the SIGUSR1 handler when the clock is clicked."""
        if self.get_visible():
            self.hide()
            return
        # Re-open on the CURRENT month, and re-derive today: a resident server can
        # easily be running from before midnight, in which case the cached
        # self.today would highlight yesterday.
        self.go_today()
        # Re-arm the focus guard for this showing — see _arm_focus_close. Without
        # this the second and later opens would inherit an already-armed flag and
        # die on the same spurious post-map focus-out the first open dodged.
        self._focus_armed = False
        self._scrolled = 0.0
        if self._focus_timer:
            GLib.source_remove(self._focus_timer)
        self._focus_timer = GLib.timeout_add(FOCUS_ARM_MS, self._arm_focus_close)
        self.show_all()

    # -- focus ------------------------------------------------------------
    def _arm_focus_close(self):
        self._focus_timer = 0
        self._focus_armed = True
        return False  # one-shot

    def _on_focus_out(self, *_a):
        # Ignored during the startup churn described on the connect() above.
        # Until armed, closing is Escape or a second click on the clock (which the
        # pidfile toggle handles).
        if self._focus_armed:
            self.hide()  # hide, not quit — see the Escape branch in _on_key
        return False

    # -- state changes ----------------------------------------------------
    def flip_month(self, n):
        self.shown = add_months(self.shown, n)
        self.redraw()

    def flip_year(self, n):
        self.flip_month(12 * n)

    def go_today(self):
        self.today = dt.date.today()  # the window may have been open past midnight
        self.selected = self.today
        self.shown = self.today.replace(day=1)
        self.redraw()

    def select(self, d):
        self.selected = d
        # Follow the selection out of the displayed month, like GNOME does.
        if (d.year, d.month) != (self.shown.year, self.shown.month):
            self.shown = d.replace(day=1)
        self.redraw()

    # -- rendering --------------------------------------------------------
    def redraw(self):
        self.title.set_label(dt.date(self.shown.year, self.shown.month, 1)
                             .strftime("%B %Y"))
        weeks = month_weeks(self.shown.year, self.shown.month, self.firstweekday)
        flat = [d for week in weeks for d in week]
        for button, day in zip(self.cells, flat):
            button.set_label(str(day.day))
            button.day = day
            ctx = button.get_style_context()
            for cls in ("dim", "today", "selected"):
                ctx.remove_class(cls)
            if day.month != self.shown.month:
                ctx.add_class("dim")
            if day == self.today:
                ctx.add_class("today")
            if day == self.selected:
                ctx.add_class("selected")
        self.footer.set_label(self.selected.strftime("%A, %d %B %Y"))

    # -- input ------------------------------------------------------------
    def _on_day_clicked(self, button):
        self.select(button.day)

    def _on_scroll(self, _w, event):
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        direction = event.direction
        if direction == Gdk.ScrollDirection.SMOOTH:
            # GTK sends a wheel notch twice, as UP/DOWN and then as a smooth 1.5
            # with the same timestamp.
            if event.time == self._notch_time:
                self._notch_time = None
                return True
            _, _, dy = event.get_scroll_deltas()
            self._scrolled += dy
            step = int(self._scrolled)
            if not step:
                return True
            self._scrolled -= step
        elif direction == Gdk.ScrollDirection.DOWN:
            step = 1
            self._notch_time = event.time
        elif direction == Gdk.ScrollDirection.UP:
            step = -1
            self._notch_time = event.time
        else:
            return False
        self.flip_year(step) if shift else self.flip_month(step)
        return True

    def _on_key(self, _w, event):
        key = event.keyval
        shift = bool(event.state & Gdk.ModifierType.SHIFT_MASK)
        if key == Gdk.KEY_Escape:
            # HIDE, not quit — this process is the resident server, and quitting
            # would throw away the pre-built window that makes the next click
            # instant. The pidfile stays, so the next click still finds us.
            self.hide()
        elif key in (Gdk.KEY_Page_Down, Gdk.KEY_KP_Page_Down):
            self.flip_year(1) if shift else self.flip_month(1)
        elif key in (Gdk.KEY_Page_Up, Gdk.KEY_KP_Page_Up):
            self.flip_year(-1) if shift else self.flip_month(-1)
        elif key in (Gdk.KEY_t, Gdk.KEY_T, Gdk.KEY_Home):
            self.go_today()
        elif key == Gdk.KEY_Left:
            self.select(self.selected - dt.timedelta(days=1))
        elif key == Gdk.KEY_Right:
            self.select(self.selected + dt.timedelta(days=1))
        elif key == Gdk.KEY_Up:
            self.select(self.selected - dt.timedelta(days=7))
        elif key == Gdk.KEY_Down:
            self.select(self.selected + dt.timedelta(days=7))
        else:
            return False
        return True


def main(launcher):
    args = sys.argv[1:]
    anchor = layer_shell.parse_anchor(args, "center")
    if anchor is None:
        return 2

    # Reaching main() at all means server.client_fast_path() declined to handle this
    # invocation, so we are becoming the resident server. Two ways in:
    #   --server     : autostarted from config/sway/config — come up HIDDEN and
    #                  wait for SIGUSR1.
    #   no --server  : a click found no server, so become one AND show, or the
    #                  click would appear to do nothing.
    # A second --server never gets here; the fast path declines it, which is also
    # why the autostart needs no `pgrep` guard — fortunate, since
    # `pgrep -f sway-calendar` matches the shell running it and would never fire
    # (the self-match trap the autotiling comment records).
    show_now = "--server" not in args

    # Month and day names come from the locale; a bare setlocale('') reads the
    # environment. Never fatal — a broken LC_TIME should not cost you a calendar.
    try:
        locale.setlocale(locale.LC_TIME, "")
    except locale.Error:
        pass

    GLib.set_prgname(APP_ID)

    layer_shell.load_css(CSS)
    win = Calendar(anchor=anchor)
    layer_shell.init_layer(win, APP_ID)
    if show_now:
        win.show_all()
    layer_shell.run(win, launcher, anchor)
    return 0
