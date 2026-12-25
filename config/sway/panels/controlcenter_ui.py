"""The control center's window."""
import sys

from panels import layer_shell  # first: it pins the GTK version
from gi.repository import Gdk, Gio, GLib, Gtk, Pango
from panels.backend import (
    ACT_ACTIVATED, ACT_ACTIVATING, BRIGHTNESS_MIN, BT_START_MS,
    DEV_STATE_ACTIVATED, DEV_STATE_UNAVAILABLE, Audio, Backlight, Bluetooth,
    NetworkManager, Reader, band_label, boottime_ms, brightness_to_user, dbg,
    friendly_error, signal_level)
from panels.layer_shell import EDGE_MARGIN, FOCUS_ARM_MS, GAP

APP_ID = "sway-controlcenter"

# -- Icons ---------------------------------------------------------------------
# Written as escapes, not raw bytes: every Nerd Font icon here is in Plane 15,
# and config/waybar/config records how easily a non-UTF-8-clean tool strips those
# invisibly. All of these were checked against the cmap of the face this desktop
# actually renders with (IosevkaTermNerdFont-Regular) before being used -- the
# battery ramp in config/waybar/config carries the same warning.
#
# Wifi strength has no glyph here: SignalIcon draws it.
ICON_LOCK = "\U000f033e"         # md-lock
ICON_ETHERNET = "\U000f0200"     # md-ethernet
ICON_VPN = "\U000f099d"          # md-shield_lock
ICON_COG = "\U000f0493"          # md-cog
ICON_EYE = "\U000f0208"          # md-eye
ICON_EYE_OFF = "\U000f0209"      # md-eye_off
ICON_REFRESH = "\U000f0450"     # md-refresh
ICON_BRIGHTNESS = "\U000f00e0"  # md-brightness_5
ICON_CHECK = "\U000f012c"       # md-check
# Volume ramp, matching config/waybar/config's pulseaudio icons.
ICON_VOL_MUTE = "\U000f075f"    # md-volume_off
ICON_VOL = ["\U000f057f", "\U000f0580", "\U000f057e"]  # low, medium, high
# Keyed by BlueZ's Device1.Icon, which it derives from the device class.
ICON_BT = "\U000f00af"          # md-bluetooth, for anything not listed
BT_ICONS = {
    "audio-headset": "\U000f02ce",     # md-headset
    "audio-headphones": "\U000f02cb",  # md-headphones
    "audio-card": "\U000f04c3",        # md-speaker
    "input-mouse": "\U000f037d",       # md-mouse
    "input-keyboard": "\U000f030c",    # md-keyboard
    "input-gaming": "\U000f0297",      # md-gamepad_variant
    "input-tablet": "\U000f04f6",      # md-tablet
    "phone": "\U000f011c",             # md-cellphone
    "computer": "\U000f0322",          # md-laptop
    "printer": "\U000f042a",           # md-printer
}

PANEL_WIDTH = 380  # matches swaync's notification-window-width
LIST_MAX_HEIGHT = 420
BT_NEAR_MAX_HEIGHT = 160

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

# Refresh cadence while the panel is VISIBLE. Nothing runs while it is hidden:
# the signal subscriptions are dropped and the tick is cancelled, so a resident
# server that nobody has opened costs zero wakeups.
TICK_MS = 2000        # safety net behind the signals
RESCAN_MS = 10000     # ask NM for a fresh scan this often while open
COALESCE_MS = 200     # debounce: a burst of signals redraws once
# Volume can be changed from the media keys or another app while the panel is
# open, so it is re-read on its own timer. Asynchronously -- see Audio.
AUDIO_POLL_MS = 1000
# How long after the last scroll tick a wheel scrub counts as finished. A scroll
# has no release event, so this timer is the only thing that ends one -- see
# SliderRow._scroll. Long enough to span the gap between ticks of one gesture,
# short enough that the number catches up the moment you stop.
SCRUB_SETTLE_MS = 400

# -- Style ---------------------------------------------------------------------
# The material is the one shared by swaync, sway-calendar and fuzzel: #0b0b11 at
# high alpha, a lit inset hairline, 16px radius, and NO accent hue in any
# resting state. See docs/sway.md ("Four surfaces share one material").
#
# The alpha is deliberately high (0.94) and must NOT be lowered to match the
# bar's 0.32/0.60. The bar is genuinely blurred, so a low alpha there reads as
# glass; this surface is NOT blurred -- blur on a panel-sized surface spills a
# visible band past its edge, measured on swaync -- so anything showing through
# arrives SHARP. At 0.86 the terminal behind was legible through the panel.
#
# THE ROUNDING IS THIS border-radius, NOT the compositor. The `layer_effects`
# rule for this namespace in config/sway/sway-fx sets a corner_radius, but that
# applies to the SURFACE, which spans the whole usable area and is transparent,
# so it rounds nothing anyone can see. Same for shadows -- see the box-shadow
# below, and the `shadows disable` in sway-fx that it replaces.
#
# Three syntax notes, each of which discards the WHOLE stylesheet if broken:
# GTK3 CSS comments are C-style (a `#` line is a parse error); this is a Python
# BYTES literal so it must stay pure ASCII; and GTK3 is not the web -- there is
# no `transform`, and `font-feature-settings: "tnum" 1` is rejected where
# `font-feature-settings: "tnum"` is fine. Gtk.CssProvider().load_from_data()
# RAISES GError rather than merely emitting parsing-error, so a bad property
# here is a hard startup failure, not a silent one.
CSS = b"""
/* The surface spans the whole usable area so a click outside the panel reaches
   us and can dismiss it, so the WINDOW must be transparent and box.panel is
   what carries the background. */
window { background-color: transparent; }

box.panel {
    background-color: rgba(11, 11, 17, 0.94);
    border-radius: 16px;
    /* First entry is the lit top hairline and must stay FIRST and inset; the
       rest are the drop shadow, which has to come from here because the
       compositor's is disabled for this namespace. */
    box-shadow: inset 0 1px 0 rgba(205, 214, 244, 0.10),
                0 1px 2px rgba(17, 17, 27, 0.55),
                0 0 10px rgba(17, 17, 27, 0.65),
                0 12px 36px rgba(17, 17, 27, 0.60);
    padding: 6px;
}

/* Header: the Wi-Fi title and its switch. -------------------------------- */
box.header { padding: 6px 8px 6px 12px; }
label.title {
    color: #cdd6f4; font-family: Cantarell, sans-serif;
    font-size: 14px; font-weight: bold;
}
label.subtitle {
    color: #6c7086; font-family: Cantarell, sans-serif; font-size: 11px;
}

/* Rows -------------------------------------------------------------------- */
/* One box, one oval: the resting padding is what the hover ring traces, so it
   is not invisible. Same lesson as the bar's status chips. */
button.row {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #cdd6f4;
    font-family: Cantarell, sans-serif; font-size: 13px;
    padding: 7px 10px; border-radius: 10px;
}
button.row:hover {
    background-color: rgba(205, 214, 244, 0.07);
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.10);
}
/* Connected is the same dark pigment + lit hairline as the bar's focused
   workspace chip, NOT a saturated blue fill. A tint should modulate the
   material rather than paint over it -- the blue fill is the thing Apple's
   Liquid Glass guidance warns against, and it is why no accent survives in a
   resting state anywhere on this desktop. */
button.row.active {
    background-color: rgba(17, 17, 27, 0.55);
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.30);
}
button.row.active:hover { background-color: rgba(17, 17, 27, 0.75); }
/* An externally-managed device is shown but not actionable. */
button.row.readonly { color: #a6adc8; }

label.rowicon {
    font-family: "IosevkaTerm Nerd Font", monospace;
    font-size: 15px; color: #cdd6f4; min-width: 22px;
}
label.rowicon.dim { color: #6c7086; }
label.rowname { color: #cdd6f4; }
label.rowmeta {
    color: #6c7086; font-size: 11px;
    font-feature-settings: "tnum";
}
label.rowlock {
    font-family: "IosevkaTerm Nerd Font", monospace;
    font-size: 11px; color: #6c7086;
}

/* The expanded half of a row: actions, and the password field. ------------- */
box.actions { padding: 2px 10px 8px 42px; }
label.detail {
    color: #a6adc8; font-size: 11px;
    font-family: Cantarell, sans-serif;
    font-feature-settings: "tnum";
    padding-bottom: 6px;
}
button.act {
    background-color: rgba(205, 214, 244, 0.07);
    background-image: none; border: none;
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.10);
    color: #cdd6f4; font-family: Cantarell, sans-serif; font-size: 12px;
    padding: 5px 14px; border-radius: 9px;
}
button.act:hover { background-color: rgba(205, 214, 244, 0.13); }
/* Forget and Disconnect are the destructive pair and are the ONLY place any
   hue survives in this panel, for the same reason waybar's urgent workspace
   keeps its fill: drain that too and nothing can interrupt. */
button.act.danger { color: #f38ba8; }
button.act.danger:hover { background-color: rgba(243, 139, 168, 0.13); }

entry.psk {
    background-color: rgba(17, 17, 27, 0.75); background-image: none;
    border: none; box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.14);
    color: #cdd6f4; font-family: Cantarell, sans-serif; font-size: 12px;
    padding: 5px 10px; border-radius: 9px; caret-color: #cdd6f4;
}
entry.psk:focus { box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.34); }
entry.psk selection { background-color: rgba(205, 214, 244, 0.20); color: #cdd6f4; }
button.reveal {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #6c7086;
    font-family: "IosevkaTerm Nerd Font", monospace; font-size: 13px;
    padding: 4px 8px; border-radius: 8px;
}
button.reveal:hover { color: #cdd6f4; background-color: rgba(205, 214, 244, 0.07); }

/* Output devices sit under the volume slider and are a secondary list, so they
   get a tighter row than a network -- four sinks at network height would make
   Sound the tallest section in the panel. */
button.row.compact { padding: 4px 10px; }

/* Sliders: volume and brightness ------------------------------------------ */
box.sliderrow { padding: 2px 10px 4px 10px; }
button.sliderglyph {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #cdd6f4;
    font-family: "IosevkaTerm Nerd Font", monospace; font-size: 15px;
    padding: 2px 6px; border-radius: 8px; min-width: 22px;
}
button.sliderglyph:hover { background-color: rgba(205, 214, 244, 0.07); }
button.sliderglyph:disabled { color: #cdd6f4; background-color: transparent; }
/* The trough and the fill are the same pigment-and-hairline material as
   everything else, so a slider does not become the one saturated thing in the
   panel -- the accent is still spent only on urgent and destructive states. */
scale.level trough {
    min-height: 6px; border-radius: 3px;
    background-color: rgba(17, 17, 27, 0.85);
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.10);
}
scale.level highlight {
    border-radius: 3px;
    background-color: rgba(205, 214, 244, 0.55);
}
/* !! NO box-shadow ON THE HANDLE. GTK re-rasterizes a shadow every frame the
   widget is redrawn, and during a scrub that is every frame. Inherited from
   sway-quickpanel, where it was measured. */
scale.level slider {
    min-width: 14px; min-height: 14px; border-radius: 50%;
    background-color: #cdd6f4; background-image: none; border: none;
    margin: -5px;
}
scale.level { padding: 0; }
label.levelvalue {
    color: #6c7086; font-family: Cantarell, sans-serif; font-size: 11px;
    font-feature-settings: "tnum";
}
/* Muted: the level is still shown, just quieter -- the glyph carries the
   state. Replacing the number with a word is what made a muted machine look
   like a broken slider. */
label.levelvalue.muted { color: #45475a; }

/* Separators and section headings ----------------------------------------- */
label.section {
    color: #6c7086; font-family: Cantarell, sans-serif;
    font-size: 10px; font-weight: bold; letter-spacing: 0.08em;
    padding: 10px 12px 4px 12px;
}
separator.rule {
    background-color: rgba(205, 214, 244, 0.08);
    min-height: 1px; margin: 4px 10px;
}

/* Footer ------------------------------------------------------------------ */
box.footer { padding: 6px 8px 4px 12px; }
/* The status line is a BUTTON (the rescan control), so these must match a
   button, not a label -- `label.status` silently stopped matching when it
   stopped being a label, and the error state went with it. The inner label
   carries no class of its own and inherits `color` from here. */
button.status {
    color: #6c7086; font-family: Cantarell, sans-serif; font-size: 11px;
    padding: 4px 8px;
}
button.status:hover { color: #cdd6f4; background-color: rgba(205, 214, 244, 0.07); }
button.status:disabled { color: #6c7086; background-color: transparent; }
button.status.error, button.status.error:disabled { color: #f38ba8; }
button.settings {
    background-color: transparent; background-image: none; border: none;
    box-shadow: none; color: #a6adc8;
    font-family: Cantarell, sans-serif; font-size: 11px;
    padding: 4px 10px; border-radius: 8px;
}
button.settings:hover { color: #cdd6f4; background-color: rgba(205, 214, 244, 0.07); }

/* The scroller must not paint its own background over the panel's. */
scrolledwindow, scrolledwindow viewport { background-color: transparent; }
scrollbar { background-color: transparent; border: none; }
scrollbar slider {
    background-color: rgba(205, 214, 244, 0.16);
    border: none; border-radius: 8px; min-width: 5px;
}
scrollbar slider:hover { background-color: rgba(205, 214, 244, 0.28); }

/* The Wi-Fi switch. GTK's default is a bright blue capsule; this is the same
   pigment-and-hairline treatment as everything else. */
switch {
    background-color: rgba(17, 17, 27, 0.75);
    background-image: none; border: none;
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.14);
    border-radius: 14px; min-width: 40px; min-height: 22px;
}
switch:checked {
    background-color: rgba(205, 214, 244, 0.22);
    box-shadow: inset 0 0 0 1px rgba(205, 214, 244, 0.34);
}
switch slider {
    background-color: #cdd6f4; background-image: none;
    border: none; border-radius: 50%;
    min-width: 18px; min-height: 18px; margin: 1px;
}
"""


# =============================================================================
#  Rows
# =============================================================================
def sync_children(container, keys, factory):
    """Reconcile `container` to exactly `keys`, in order, reusing widgets.

    WARNING: THE OBVIOUS ALTERNATIVE -- EMPTY THE BOX AND REBUILD IT ON EVERY
    REFRESH -- IS WRONG HERE, AND NOT ONLY UNTIDY. The panel refreshes on a 2 s
    tick and on every NetworkManager signal, so a rebuild would destroy an open
    password field and its contents while somebody was typing into it, and drop
    keyboard focus and the hover highlight several times a minute. Widgets are
    therefore created once per key and only reordered.
    """
    existing = {}
    for child in container.get_children():
        key = getattr(child, "sync_key", None)
        if key in keys and key not in existing:
            existing[key] = child
        else:
            child.destroy()
    out = {}
    for index, key in enumerate(keys):
        widget = existing.get(key)
        if widget is None:
            widget = factory(key)
            widget.sync_key = key
            container.pack_start(widget, False, False, 0)
        container.reorder_child(widget, index)
        out[key] = widget
    return out


class SignalIcon(Gtk.DrawingArea):
    """Signal strength as three arcs and a dot, drawn rather than set in a font.

    ⚠ THIS REPLACED THE FONT RAMP BECAUSE THE FONT RAMP CANNOT BE COUNTED, and
    that was established by rendering both rather than by argument. The four
    `md-wifi_strength_*` glyphs are one cone with a lens cut out of the top, and
    the only thing that changes between levels is how high the fill reaches
    inside it. Measured off the real panel at the size it actually draws:

        level 1 -> 64 px of ink   level 2 -> 75 px   level 3 -> 92 px

    so 1 and 2 differ by eleven pixels of fill height, and at a glance a list of
    them reads as one repeated glyph. Growing the icon does not help -- the step
    stays ~20-23% of the ink at every size, because it is a property of the
    shapes.

    What Windows 11, macOS and GNOME all do instead is draw the UNLIT part of
    the ramp as a visible ghost, so the reader sees four slots and counts how
    many are filled. That is a discrete, countable cue rather than a judgement
    about an area, and it is what this draws.

    ⚠ THE BAR STILL USES THE FONT RAMP, AND THAT IS DELIBERATE. waybar cannot
    draw, and the two surfaces are answering different questions: the bar shows
    ONE network, where "roughly how strong" is all a glyph needs to say, while a
    list exists to be compared down. Keeping the font ramp in a list was the
    original call here and it was wrong; keeping it in the bar is not.

    The color comes from the style context, so `label.rowicon`'s CSS still
    governs it and the theme stays in one place.
    """

    __gtype_name__ = "SwayNetworkSignalIcon"

    SIZE = 18

    def __init__(self):
        super().__init__()
        self.level = 0
        self.set_size_request(self.SIZE, self.SIZE)
        self.set_valign(Gtk.Align.CENTER)
        self.connect("draw", self._on_draw)

    def set_level(self, level):
        level = max(0, min(3, int(level)))
        if level != self.level:
            self.level = level
            self.queue_draw()

    def _on_draw(self, _w, cr):
        import math
        ctx = self.get_style_context()
        rgba = ctx.get_color(ctx.get_state())
        size = self.SIZE
        cx = size / 2.0
        cy = size * 0.80          # apex of the fan, near the bottom
        lw = max(1.0, size * 0.095)
        dim = 0.22                # the unlit ghost: present, clearly not lit
        cr.set_line_cap(1)        # cairo.LINE_CAP_ROUND, without the import
        cr.arc(cx, cy - lw * 0.15, lw * 0.62, 0, 2 * math.pi)
        cr.set_source_rgba(rgba.red, rgba.green, rgba.blue, rgba.alpha)
        cr.fill()
        for i in range(3):
            radius = size * (0.20 + 0.145 * i)
            lit = self.level >= i + 1
            cr.set_source_rgba(rgba.red, rgba.green, rgba.blue,
                               rgba.alpha if lit else rgba.alpha * dim)
            cr.set_line_width(lw)
            cr.arc(cx, cy, radius, math.radians(-135), math.radians(-45))
            cr.stroke()
        return False


class SliderRow(Gtk.Box):
    """A glyph button plus a scale: volume, brightness.

    ⚠ THE SCALE MUST NOT BE WRITTEN TO WHILE IT IS BEING DRAGGED, and that is
    what made waybar's own sliders unusable and cost this desktop a separate
    panel for years. waybar's ASlider::update() calls set_value() on the very
    widget you are holding, with no drag interlock: backlight/slider re-asserts
    on its poll interval so the handle is yanked back about once a second, and
    pulseaudio/slider is driven by PulseAudio events, so every write your own
    drag causes fires an event that re-sets the handle. src/ASlider.cpp is
    unchanged since 2024-02-15 and there is no config lever for it (upstream
    #3249, #4089). `_scrubbing` below is that missing interlock.
    """

    @staticmethod
    def _fmt(value):
        return "%d%%" % round(value)

    def __init__(self, glyph, on_change, on_glyph=None, lower=0):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.get_style_context().add_class("sliderrow")
        self._scrubbing = False
        self._settle = 0
        self._on_change = on_change

        self.button = Gtk.Button(label=glyph)
        self.button.get_style_context().add_class("sliderglyph")
        self.button.set_sensitive(on_glyph is not None)
        if on_glyph is not None:
            self.button.connect("clicked", lambda _b: on_glyph())

        self.scale = Gtk.Scale.new_with_range(
            Gtk.Orientation.HORIZONTAL, lower, 100, 1)
        self.scale.set_draw_value(False)
        self.scale.set_hexpand(True)
        self.scale.get_style_context().add_class("level")
        self.scale.connect("value-changed", self._on_value)
        self.scale.connect("button-press-event", self._grab)
        self.scale.connect("button-release-event", self._release)
        # A touchpad/wheel scrub emits no button events at all, so the interlock
        # would never engage for it; _scroll brackets that case on a timer.
        self.scale.connect("scroll-event", self._scroll)

        self.value = Gtk.Label(xalign=1.0)
        self.value.get_style_context().add_class("levelvalue")
        self.value.set_width_chars(4)

        self.pack_start(self.button, False, False, 0)
        self.pack_start(self.scale, True, True, 0)
        self.pack_start(self.value, False, False, 0)

    def _grab(self, *_a):
        self._cancel_settle()
        self._scrubbing = True
        return False

    def _release(self, *_a):
        self._cancel_settle()
        self._scrubbing = False
        return False

    def _scroll(self, *_a):
        """A wheel/touchpad scrub, which ENDS ON A TIMER because it has no
        release event.

        ⚠ THIS CANNOT REUSE `_grab`, AND IT USED TO. `_grab` only ever sets the
        flag; `_release` clears it, and a scroll never produces a
        button-release -- so one wheel tick over the scale latched
        `_scrubbing` True for the life of the panel. GTK still drove the handle,
        so the slider moved and looked healthy while `update()` returned early
        every tick, freezing the percentage beside it at whatever it last read.
        It stayed frozen until some later press/release pair happened to clear
        the flag. That is the whole "the percentages aren't adjusting" symptom,
        and it is invisible in a code read because the broken line looks exactly
        like the working one.
        """
        self._cancel_settle()
        self._scrubbing = True
        self._settle = GLib.timeout_add(SCRUB_SETTLE_MS, self._settled)
        return False

    def _settled(self):
        self._settle = 0
        self._scrubbing = False
        return False

    def _cancel_settle(self):
        """Drop a pending settle timer.

        Called from both button handlers so a scroll immediately followed by a
        press cannot have its timer fire mid-drag and re-open the interlock the
        press just closed.
        """
        if self._settle:
            GLib.source_remove(self._settle)
            self._settle = 0

    def _on_value(self, scale):
        """Write the new value out, and paint it immediately.

        ⚠ THE LABEL MUST BE WRITTEN HERE, NOT LEFT TO `update()`. `update()` is
        suppressed for the whole scrub -- that is the entire point of the
        interlock -- and it is otherwise driven by a 1s poll, so with the label
        written only there the number stayed frozen for as long as you held the
        handle and then jumped once you let go. Dragging a slider whose number
        does not move reads as a stuck slider, which is exactly how this was
        reported. This value is the user's OWN input, so painting it is not the
        outside write the interlock exists to keep out.
        """
        value = scale.get_value()
        self.value.set_text(self._fmt(value))
        self._on_change(value)

    def set_glyph(self, glyph):
        if self.button.get_label() != glyph:
            self.button.set_label(glyph)

    def set_muted(self, muted):
        """Dim the level without hiding it. See the note in _render_sound."""
        ctx = self.value.get_style_context()
        if muted:
            ctx.add_class("muted")
        else:
            ctx.remove_class("muted")

    def update(self, percent, text=None):
        """Reflect the outside world -- but never while the user is holding it."""
        if self._scrubbing:
            return
        if abs(self.scale.get_value() - percent) >= 1:
            self.scale.handler_block_by_func(self._on_value)
            self.scale.set_value(percent)
            self.scale.handler_unblock_by_func(self._on_value)
        self.value.set_text(text if text is not None else self._fmt(percent))


class Row(Gtk.Box):
    """A clickable line, plus a revealer holding its actions.

    One row is one SSID (or one device, or one VPN profile). The revealer is
    collapsed unless this row is the panel's expanded one.
    """

    def __init__(self, panel, key):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.panel = panel
        self.key = key

        self.button = Gtk.Button()
        self.button.get_style_context().add_class("row")
        # BUTTON_PRESS on the button itself, not on the window: the window-level
        # handler exists to catch clicks OUTSIDE the panel and must not have to
        # work out which row was hit.
        self.button.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.button.connect("button-press-event", self._on_press)
        self.button.connect("clicked", lambda _b: self.panel.on_row_activate(self))

        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        # TWO icons, one shown at a time. Wifi rows get the drawn ramp (see
        # SignalIcon); wired and VPN rows get a glyph, where there is no level
        # to show and the font is the right tool.
        self.signal = SignalIcon()
        self.signal.get_style_context().add_class("rowicon")
        self.icon = Gtk.Label()
        self.icon.get_style_context().add_class("rowicon")
        self.name = Gtk.Label(xalign=0.0)
        self.name.get_style_context().add_class("rowname")
        self.name.set_ellipsize(Pango.EllipsizeMode.END)
        self.meta = Gtk.Label(xalign=1.0)
        self.meta.get_style_context().add_class("rowmeta")
        self.lock = Gtk.Label()
        self.lock.get_style_context().add_class("rowlock")
        # A spinner, not just the word "Connecting". Every one of the three
        # desktops this panel is modelled on shows motion on the row you acted
        # on -- it is the difference between "it heard me" and "did that work?"
        self.spinner = Gtk.Spinner()
        self.spinner.set_valign(Gtk.Align.CENTER)
        line.pack_start(self.signal, False, False, 0)
        line.pack_start(self.icon, False, False, 0)
        line.pack_start(self.name, True, True, 0)
        line.pack_end(self.lock, False, False, 0)
        line.pack_end(self.meta, False, False, 0)
        line.pack_end(self.spinner, False, False, 0)
        self.button.add(line)
        self.pack_start(self.button, False, False, 0)

        self.revealer = Gtk.Revealer()
        self.revealer.set_transition_type(
            Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.revealer.set_transition_duration(140)
        self.actions = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.actions.get_style_context().add_class("actions")
        self.revealer.add(self.actions)
        self.pack_start(self.revealer, False, False, 0)

        self.detail = Gtk.Label(xalign=0.0)
        self.detail.get_style_context().add_class("detail")
        self.detail.set_line_wrap(True)
        self.actions.pack_start(self.detail, False, False, 0)

        self.entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.entry = Gtk.Entry()
        self.entry.get_style_context().add_class("psk")
        self.entry.set_visibility(False)
        self.entry.set_placeholder_text("Password")
        self.entry.set_input_purpose(Gtk.InputPurpose.PASSWORD)
        self.entry.connect("activate", lambda _e: self.panel.on_connect(self))
        self.eye = Gtk.Button(label=ICON_EYE)
        self.eye.get_style_context().add_class("reveal")
        self.eye.connect("clicked", self._toggle_visibility)
        self.entry_box.pack_start(self.entry, True, True, 0)
        self.entry_box.pack_start(self.eye, False, False, 0)
        self.actions.pack_start(self.entry_box, False, False, 0)

        self.buttons = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.actions.pack_start(self.buttons, False, False, 0)
        self.show_all()
        # ⚠ Marked AFTER show_all, or show_all would un-hide them again. Each of
        # these is shown only in the states that want it.
        for widget in (self.entry_box, self.signal, self.icon, self.spinner):
            widget.set_no_show_all(True)
        self.entry_box.hide()
        self.spinner.hide()

    def set_busy(self, busy):
        self.spinner.set_visible(busy)
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()

    def show_signal(self, level):
        self.icon.hide()
        self.signal.set_level(level)
        self.signal.show()

    def show_glyph(self, glyph):
        self.signal.hide()
        self.icon.set_text(glyph)
        self.icon.show()

    def clear_password(self):
        self.entry.set_text("")
        self.entry.set_visibility(False)
        self.eye.set_label(ICON_EYE)

    def _toggle_visibility(self, _b):
        shown = not self.entry.get_visibility()
        self.entry.set_visibility(shown)
        self.eye.set_label(ICON_EYE_OFF if shown else ICON_EYE)

    def _on_press(self, _w, event):
        # Right-click always opens the row rather than acting on it: that is how
        # Forget stays reachable on a saved network without putting an extra
        # click in front of the ordinary "click the network I want" path. See
        # Panel.on_row_activate.
        dbg("row press b%d on %r", event.button, self.key)
        if event.button == 3:
            self.panel.set_expanded(None if self.panel.expanded == self.key
                                    else self.key)
            return True
        return False

    def set_actions(self, specs):
        """specs: [(label, css_class, callback)] -- rebuilt only when changed."""
        sig = tuple((label, cls) for label, cls, _cb in specs)
        if getattr(self, "_action_sig", None) == sig:
            # Refresh the callbacks; they close over snapshot data that moved.
            for button, (_l, _c, cb) in zip(self.buttons.get_children(), specs):
                if getattr(button, "_handler", None):
                    button.disconnect(button._handler)
                button._handler = button.connect("clicked", lambda _b, f=cb: f())
            return
        self._action_sig = sig
        for child in self.buttons.get_children():
            child.destroy()
        for label, cls, cb in specs:
            button = Gtk.Button(label=label)
            ctx = button.get_style_context()
            ctx.add_class("act")
            if cls:
                ctx.add_class(cls)
            button._handler = button.connect("clicked", lambda _b, f=cb: f())
            self.buttons.pack_start(button, False, False, 0)
        self.buttons.show_all()


# =============================================================================
#  The panel
# =============================================================================
class Panel(Gtk.Window):
    def __init__(self, nm, anchor="right"):
        super().__init__(title="Control Center")
        self.nm = nm
        self.anchor = anchor
        self.snap = None
        self.audio = Audio()
        self.backlight = Backlight()
        self.expanded = None      # key of the one open row, or None
        self.busy = None          # (key, message) while an action is in flight
        self.error = None
        self._focus_armed = False
        self._closing = False
        self._tick = 0
        self._rescan = 0
        self._audio_poll = 0
        self._coalesce = 0
        self._focus_timer = 0
        self._bt_start_timer = 0
        self._scan_asked = -1
        self._scan_due = False    # scan once the next answer names the device
        self._nm_read = Reader(self.nm.snapshot, self._got_nm)
        self._saved_read = Reader(self.nm.reload_saved, self.refresh)
        self.set_resizable(False)

        # The surface covers the whole usable area so a click outside the panel
        # reaches us and can dismiss it, so the OFFSETS live on this box rather
        # than on the layer surface. See the layer-shell setup in main().
        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        root.get_style_context().add_class("panel")
        root.set_valign(Gtk.Align.START)
        root.set_size_request(PANEL_WIDTH, -1)
        root.set_margin_top(GAP)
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

        # -- header ----------------------------------------------------------
        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.get_style_context().add_class("header")
        titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        title = Gtk.Label(label="Wi-Fi", xalign=0.0)
        title.get_style_context().add_class("title")
        self.subtitle = Gtk.Label(xalign=0.0)
        self.subtitle.get_style_context().add_class("subtitle")
        self.subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        titles.pack_start(title, False, False, 0)
        titles.pack_start(self.subtitle, False, False, 0)
        self.switch = Gtk.Switch()
        self.switch.set_valign(Gtk.Align.CENTER)
        self._switch_handler = self.switch.connect("notify::active",
                                                   self._on_switch)
        header.pack_start(titles, True, True, 0)
        header.pack_end(self.switch, False, False, 0)
        root.pack_start(header, False, False, 0)

        # -- wifi list -------------------------------------------------------
        self.scroller = Gtk.ScrolledWindow()
        self.scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroller.set_propagate_natural_height(True)
        self.scroller.set_max_content_height(LIST_MAX_HEIGHT)
        # THREE GROUPS, WHICH IS THE macOS SPLIT: the network you are on sits at
        # the top with no heading, then the ones you have joined before, then
        # everything else. In a cafe the list is twenty entries of which one is
        # yours, and a flat list sorted by signal buries it -- the sections are
        # what make "mine" findable without reading names.
        wifi = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.cur_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.known_heading, self.known_box = self._section(wifi, "KNOWN NETWORKS",
                                                           first=self.cur_box)
        self.other_heading, self.other_box = self._section(wifi, "OTHER NETWORKS")
        self.wifi_groups = (self.cur_box, self.known_box, self.other_box)
        self.scroller.add(wifi)
        root.pack_start(self.scroller, False, False, 0)

        self.placeholder = Gtk.Label(xalign=0.0)
        self.placeholder.get_style_context().add_class("section")
        root.pack_start(self.placeholder, False, False, 0)

        # -- wired and VPN ---------------------------------------------------
        self.eth_heading, self.eth_box = self._section(root, "WIRED")
        self.vpn_heading, self.vpn_box = self._section(root, "VPN")

        # -- bluetooth -------------------------------------------------------
        # A second titled header rather than a small-caps section, because it
        # carries a radio switch exactly as Wi-Fi does (the macOS arrangement).
        self.bt = Bluetooth(nm.bus, self._on_bt_change)
        self._bt_read = Reader(self.bt.snapshot, self._got_bt)
        self._bt_pending = None   # "start" | "stop" while the service call runs
        self.bt_rule = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        self.bt_rule.get_style_context().add_class("rule")
        root.pack_start(self.bt_rule, False, False, 0)
        self.bt_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.bt_header.get_style_context().add_class("header")
        bt_titles = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        bt_title = Gtk.Label(label="Bluetooth", xalign=0.0)
        bt_title.get_style_context().add_class("title")
        self.bt_subtitle = Gtk.Label(xalign=0.0)
        self.bt_subtitle.get_style_context().add_class("subtitle")
        self.bt_subtitle.set_ellipsize(Pango.EllipsizeMode.END)
        bt_titles.pack_start(bt_title, False, False, 0)
        bt_titles.pack_start(self.bt_subtitle, False, False, 0)
        self.bt_switch = Gtk.Switch()
        self.bt_switch.set_valign(Gtk.Align.CENTER)
        self._bt_switch_handler = self.bt_switch.connect("notify::active",
                                                         self._on_bt_switch)
        self.bt_header.pack_start(bt_titles, True, True, 0)
        self.bt_header.pack_end(self.bt_switch, False, False, 0)
        root.pack_start(self.bt_header, False, False, 0)
        # Paired devices sit directly under the header, like the connected
        # network under Wi-Fi's; what discovery finds goes in a capped scroller,
        # since a busy room advertises dozens of things.
        self.bt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        root.pack_start(self.bt_box, False, False, 0)
        self.bt_near_heading = Gtk.Label(label="NEARBY DEVICES", xalign=0.0)
        self.bt_near_heading.get_style_context().add_class("section")
        root.pack_start(self.bt_near_heading, False, False, 0)
        self.bt_near_scroller = Gtk.ScrolledWindow()
        self.bt_near_scroller.set_policy(Gtk.PolicyType.NEVER,
                                         Gtk.PolicyType.AUTOMATIC)
        self.bt_near_scroller.set_propagate_natural_height(True)
        self.bt_near_scroller.set_max_content_height(BT_NEAR_MAX_HEIGHT)
        self.bt_near_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.bt_near_scroller.add(self.bt_near_box)
        root.pack_start(self.bt_near_scroller, False, False, 0)
        self.bt_searching = Gtk.Label(label="Searching…", xalign=0.0)
        self.bt_searching.get_style_context().add_class("subtitle")
        self.bt_searching.set_margin_start(12)
        self.bt_searching.set_margin_bottom(4)
        root.pack_start(self.bt_searching, False, False, 0)

        # -- sound -----------------------------------------------------------
        self.sound_heading, self.sound_box = self._section(root, "SOUND")
        self.volume_row = SliderRow(ICON_VOL[2], self._on_volume,
                                    on_glyph=self._toggle_mute)
        self.sound_box.pack_start(self.volume_row, False, False, 0)
        # The output list. This is the gap that justified the whole section:
        # with a dock there are four sinks here, and switching between them
        # meant opening pavucontrol. macOS puts the device list directly under
        # the Sound slider and Windows 11 puts it one chevron away; this is the
        # macOS arrangement, because there is room for it.
        self.sink_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        self.sound_box.pack_start(self.sink_box, False, False, 0)

        # -- display ---------------------------------------------------------
        self.display_heading, self.display_box = self._section(root, "DISPLAY")
        self.brightness_row = SliderRow(ICON_BRIGHTNESS, self._on_brightness)
        self.display_box.pack_start(self.brightness_row, False, False, 0)

        # -- footer ----------------------------------------------------------
        rule = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        rule.get_style_context().add_class("rule")
        root.pack_start(rule, False, False, 0)
        footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        footer.get_style_context().add_class("footer")
        # ⚠ THE STATUS LINE IS A BUTTON, AND THAT IS A BORROWED FIX. Windows 11
        # shipped a refresh control on its network list for a reason this panel
        # has too: the list is a snapshot, so a network that starts advertising
        # ten seconds after you opened the panel is invisible until the next
        # automatic scan, and the user has no way to tell "not there" from "not
        # scanned yet". Rescan is idempotent and NM rate-limits it, so the worst
        # a determined clicker achieves is nothing.
        self.status = Gtk.Button()
        self.status.get_style_context().add_class("settings")
        self.status.get_style_context().add_class("status")
        self.status.set_relief(Gtk.ReliefStyle.NONE)
        self.status_label = Gtk.Label(xalign=0.0)
        self.status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.status.add(self.status_label)
        self.status.connect("clicked", lambda _b: self._do_scan())
        settings = Gtk.Button(label=ICON_COG + "  Settings")
        settings.get_style_context().add_class("settings")
        settings.connect("clicked", self._open_settings)
        footer.pack_start(self.status, True, True, 0)
        footer.pack_end(settings, False, False, 0)
        root.pack_start(footer, False, False, 0)

        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.connect("button-press-event", self._on_button_press)
        self.connect("key-press-event", self._on_key)
        self.connect("focus-out-event", self._on_focus_out)

        # WARNING: show_all() UN-HIDES EVERYTHING, INCLUDING WIDGETS THIS PANEL
        # HIDES ON PURPOSE -- an empty VPN section, a password field on a row
        # that needs none. Every such widget is marked no_show_all, and it is
        # marked HERE, after the single show_all below, so the tree is realized
        # once and later opens use show() rather than show_all().
        self.show_all()
        for widget in (self.placeholder, self.eth_heading, self.eth_box,
                       self.vpn_heading, self.vpn_box,
                       self.bt_rule, self.bt_header, self.bt_box,
                       self.bt_near_heading, self.bt_near_scroller,
                       self.bt_searching,
                       self.known_heading, self.known_box,
                       self.other_heading, self.other_box,
                       self.sound_heading, self.sound_box,
                       self.display_heading, self.display_box):
            widget.set_no_show_all(True)
        self.hide()

        # Read now, so that the first open has something to draw.
        self._saved_read.ask()
        self.refresh()

    def _section(self, root, label, first=None):
        if first is not None:
            root.pack_start(first, False, False, 0)
        heading = Gtk.Label(label=label, xalign=0.0)
        heading.get_style_context().add_class("section")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        root.pack_start(heading, False, False, 0)
        root.pack_start(box, False, False, 0)
        return heading, box

    # -- lifecycle -----------------------------------------------------------
    def is_open(self):
        """Mapped AND not on its way out -- see hide_panel."""
        return self.get_visible() and not self._closing

    def toggle_visible(self):
        if self.is_open():
            self.hide_panel()
        else:
            self.show_panel()

    def show_panel(self):
        if self.is_open():
            self.refresh()
            return
        self.error = None
        self.busy = None
        self.set_expanded(None)
        # Saved profiles are cached (see NetworkManager.reload_saved) and can
        # have been edited from nm-connection-editor since the last open.
        self._saved_read.ask()
        self.refresh()
        self.render()  # the last known state, until those answer
        # Re-arm the focus guard on EVERY open, not just the first: the spurious
        # post-map focus-in/focus-out pair happens on every map, so a flag left
        # armed from the previous showing dismisses this one instantly.
        self._focus_armed = False
        self._focus_timer = GLib.timeout_add(FOCUS_ARM_MS, self._arm_focus_close)
        self._closing = False
        self.show()
        self.fade.set_reveal_child(True)
        # Live updates cost nothing while the panel is closed: the
        # subscriptions and both timers exist only between show and hide.
        self.nm.subscribe(self._on_nm_signal)
        self.bt.subscribe(self._on_nm_signal)
        self._tick = GLib.timeout_add(TICK_MS, self._on_tick)
        self._rescan = GLib.timeout_add(RESCAN_MS, self._on_rescan)
        self._audio_poll = GLib.timeout_add(AUDIO_POLL_MS, self._poll_audio)
        self._scan_due = True
        # The sink list changes only when hardware appears or disappears, so it
        # is read on open rather than on a timer -- a dock arriving mid-panel is
        # rare enough to cost a reopen.
        self.audio.refresh_sinks(self._render_sound)
        self.audio.refresh_volume(self._render_sound)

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
        self.nm.unsubscribe()
        self.bt.unsubscribe()
        self.bt.stop_discovery()
        for box in self.wifi_groups:
            for row in box.get_children():
                row.clear_password()
        for row in (self.volume_row, self.brightness_row):
            row._release()
        for attr in ("_tick", "_rescan", "_coalesce", "_audio_poll",
                     "_focus_timer"):
            source = getattr(self, attr)
            if source:
                GLib.source_remove(source)
                setattr(self, attr, 0)

    def _finish_hide(self):
        if self._closing:
            self.hide()
            self._closing = False
        return False  # one-shot

    def _on_tick(self):
        self.refresh()
        return True

    def _on_rescan(self):
        self._do_scan()
        return True

    def _do_scan(self):
        if not self.snap or not self.snap["wireless_enabled"]:
            return
        self._scan_asked = boottime_ms()
        dev = self._wifi_dev()
        if dev:
            self.nm.request_scan(dev)

    def _on_nm_signal(self, member):
        if member in ("NewConnection", "ConnectionRemoved"):
            self._saved_read.ask()
        # Coalesce: a single scan completing emits a PropertiesChanged per
        # access point, so an un-debounced handler would redraw the list dozens
        # of times in the same millisecond.
        if self._coalesce:
            return
        self._coalesce = GLib.timeout_add(COALESCE_MS, self._coalesced)

    def _coalesced(self):
        self._coalesce = 0
        self.refresh()
        return False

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
        inside = (px <= event.x < px + alloc.width
                  and py <= event.y < py + alloc.height)
        dbg("window press b%d at (%.0f,%.0f) panel=(%d,%d %dx%d) inside=%s",
            event.button, event.x, event.y,
            px, py, alloc.width, alloc.height, inside)
        if not inside:
            self.hide_panel()
            return True
        return False

    def _on_key(self, _w, event):
        if event.keyval == Gdk.KEY_Escape:
            # Escape backs out one level: an open row first, then the panel.
            # HIDE, never quit -- this process is the resident server, and
            # quitting would throw away the window that makes the next click
            # instant.
            if self.expanded is not None:
                self.set_expanded(None)
            else:
                self.hide_panel()
            return True
        return False

    # -- rendering -----------------------------------------------------------
    def refresh(self):
        """Read everything again. Each part is drawn when its answer arrives."""
        self._nm_read.ask()
        self._bt_read.ask()
        self._render_sound()
        self._render_display()

    def render(self):
        """Draw the last answers again, for a change made in the panel itself."""
        if self.snap:
            self._render_nm(self.snap)
        self._render_bt(self.bt_snap)

    def _got_nm(self, snap):
        self.snap = snap
        self._render_nm(snap)
        if self._scan_due and self.is_open():
            self._scan_due = False
            self._do_scan()

    def _got_bt(self, snap):
        self.bt_snap = snap
        self._render_bt(snap)

    def _render_nm(self, snap):
        # Blocked while set programmatically, or reflecting NM's state back into
        # the widget would immediately look like the user had flipped it.
        self.switch.handler_block(self._switch_handler)
        self.switch.set_active(snap["wireless_enabled"])
        self.switch.handler_unblock(self._switch_handler)
        self.switch.set_sensitive(
            snap["ok"] and snap["wireless_hw"] and snap["wifi_dev"] is not None)

        if snap["active_ssid"] and snap["active_state"] == ACT_ACTIVATED:
            wifi_dev = snap["wifi_dev"] or {}
            self.subtitle.set_text(
                "  ·  ".join(x for x in (snap["active_ssid"],
                                        (wifi_dev.get("ip") or "").split("/")[0])
                            if x))
        elif not snap["wireless_hw"]:
            self.subtitle.set_text("Blocked by the hardware switch")
        elif not snap["wireless_enabled"]:
            self.subtitle.set_text("Off")
        else:
            self.subtitle.set_text("Not connected")

        self._render_wifi(snap)
        self._render_eth(snap)
        self._render_vpn(snap)
        self._render_footer(snap)

    def _render_wifi(self, snap):
        if not snap["ok"] or snap["wifi_dev"] is None or not snap["wireless_enabled"]:
            self.scroller.hide()
            self.placeholder.set_text(
                "NetworkManager is not responding" if not snap["ok"] else
                "No Wi-Fi hardware" if snap["wifi_dev"] is None else
                "Wi-Fi is off")
            self.placeholder.show()
            return
        self.placeholder.hide()
        self.scroller.show()

        aps = list(snap["aps"])
        # KEEP THE OPEN ROW EVEN IF ITS NETWORK DROPS OUT OF THE SCAN. A weak AP
        # comes and goes between scans, and without this the row you are typing
        # a password into is destroyed underneath you mid-word.
        seen = {ap["ssid_raw"] for ap in aps}
        remembered = getattr(self, "_ap_cache", {})
        if isinstance(self.expanded, bytes) and self.expanded not in seen:
            stale = remembered.get(self.expanded)
            if stale:
                stale = dict(stale, strength=0, is_active=False)
                aps.append(stale)
        self._ap_cache = {ap["ssid_raw"]: ap for ap in aps}

        current = [a for a in aps if a["is_active"]]
        known = [a for a in aps if not a["is_active"] and a["saved"]]
        other = [a for a in aps if not a["is_active"] and not a["saved"]]
        rows = {}
        for box, group in ((self.cur_box, current), (self.known_box, known),
                           (self.other_box, other)):
            rows.update(sync_children(box, [a["ssid_raw"] for a in group],
                                      lambda key: Row(self, key)))
        # Headings appear only over a group that has something in it -- an empty
        # "OTHER NETWORKS" label above nothing reads as a failure to load.
        self.known_heading.set_visible(bool(known))
        self.known_box.set_visible(bool(known))
        self.other_heading.set_visible(bool(other))
        self.other_box.set_visible(bool(other))
        for ap in aps:
            self._update_wifi_row(rows[ap["ssid_raw"]], ap, snap)

    def _update_wifi_row(self, row, ap, snap):
        row.data = {"kind": "wifi", "ap": ap}
        kind, label = ap["security"]
        secured = kind not in ("open", "owe")
        saved = bool(ap["saved"])
        connected = ap["is_active"] and snap["active_state"] == ACT_ACTIVATED
        connecting = ap["is_active"] and not connected

        row.show_signal(signal_level(ap["strength"]))
        row.name.set_text(ap["ssid"])
        row.lock.set_text(ICON_LOCK if secured else "")
        acting = bool(self.busy and self.busy[0] == ap["ssid_raw"])
        row.set_busy(acting or connecting)
        if acting:
            row.meta.set_text(self.busy[1])
        elif connected:
            row.meta.set_text("Connected")
        elif connecting:
            row.meta.set_text("Connecting")
        elif saved:
            row.meta.set_text("Saved")
        else:
            row.meta.set_text("")
        ctx = row.button.get_style_context()
        (ctx.add_class if ap["is_active"] else ctx.remove_class)("active")

        bits = [label, band_label(ap["freq"]), "%d%%" % ap["strength"]]
        if connected:
            wifi_dev = snap["wifi_dev"] or {}
            if wifi_dev.get("ip"):
                bits.append(wifi_dev["ip"])
            if wifi_dev.get("bitrate"):
                bits.append("%d Mb/s" % (wifi_dev["bitrate"] // 1000))
        row.detail.set_text("  ·  ".join(b for b in bits if b))

        need_psk = secured and not saved and kind != "enterprise"
        row.entry_box.set_visible(need_psk)
        if not need_psk:
            row.entry.set_text("")

        actions = []
        if kind == "enterprise" and not saved:
            # 802.1X needs an identity, a method, sometimes a certificate. That
            # is a form, not a password box, and nm-applet is already this
            # session's secret agent for it -- so hand off rather than build a
            # worse version of nm-connection-editor's.
            row.detail.set_text(row.detail.get_text()
                                + "\n" + label + " needs a full profile.")
            actions.append(("Set up…", None, self._open_settings))
        elif connected or connecting:
            actions.append(("Disconnect", "danger", lambda: self._disconnect_wifi()))
        else:
            actions.append(("Connect", None, lambda r=row: self.on_connect(r)))
        if saved:
            actions.append(("Forget", "danger", lambda a=ap: self._forget(a)))
        row.set_actions(actions)
        row.revealer.set_reveal_child(self.expanded == ap["ssid_raw"])

    def _render_eth(self, snap):
        devices = snap["ethernet"]
        self.eth_heading.set_visible(bool(devices))
        self.eth_box.set_visible(bool(devices))
        if not devices:
            return
        rows = sync_children(self.eth_box, [d["path"] for d in devices],
                             lambda key: Row(self, key))
        for dev in devices:
            row = rows[dev["path"]]
            row.data = {"kind": "eth", "dev": dev}
            up = dev["state"] == DEV_STATE_ACTIVATED
            row.show_glyph(ICON_ETHERNET)
            row.name.set_text(dev["active"]["id"] if dev["active"] else dev["iface"])
            row.lock.set_text("")
            row.meta.set_text("Connected" if up else
                              "Unplugged" if dev["state"] <= DEV_STATE_UNAVAILABLE
                              else "Available")
            ctx = row.button.get_style_context()
            (ctx.add_class if up else ctx.remove_class)("active")
            row.entry_box.hide()
            row.detail.set_text("  ·  ".join(
                b for b in (dev["iface"], dev["ip"]) if b))
            if up:
                row.set_actions([("Disconnect", "danger",
                                  lambda d=dev: self._disconnect_device(d))])
            elif dev["available"]:
                row.set_actions([("Connect", None,
                                  lambda d=dev: self._connect_eth(d))])
            else:
                row.set_actions([])
            row.revealer.set_reveal_child(self.expanded == dev["path"])

    def _render_vpn(self, snap):
        entries = snap["vpn"]
        self.vpn_heading.set_visible(bool(entries))
        self.vpn_box.set_visible(bool(entries))
        if not entries:
            return
        keys = [e.get("path", "ext:" + e["id"]) for e in entries]
        rows = sync_children(self.vpn_box, keys, lambda key: Row(self, key))
        for key, entry in zip(keys, entries):
            row = rows[key]
            row.data = {"kind": "vpn", "entry": entry}
            up = entry["state"] == ACT_ACTIVATED
            row.set_busy(entry["state"] == ACT_ACTIVATING)
            external = entry["kind"] == "external"
            row.show_glyph(ICON_VPN)
            row.name.set_text(entry["id"])
            row.lock.set_text("")
            row.entry_box.hide()
            ctx = row.button.get_style_context()
            (ctx.add_class if up else ctx.remove_class)("active")
            (ctx.add_class if external else ctx.remove_class)("readonly")
            if external:
                # Not ours to switch off -- see the DEV_TUN branch of snapshot().
                row.meta.set_text("Up (external)")
                row.detail.set_text("  ·  ".join(
                    b for b in (entry.get("iface", ""), entry.get("ip") or "") if b))
                row.set_actions([])
            else:
                row.meta.set_text("Connected" if up else
                                  "Connecting" if entry["state"] == ACT_ACTIVATING
                                  else "Off")
                row.detail.set_text(entry["type"])
                row.set_actions([("Disconnect", "danger",
                                  lambda e=entry: self._vpn_down(e))] if up else
                                [("Connect", None, lambda e=entry: self._vpn_up(e))])
            row.revealer.set_reveal_child(self.expanded == key)

    def _render_bt(self, snap):
        have = snap["hardware"]
        self.bt_rule.set_visible(have)
        self.bt_header.set_visible(have)
        powered = snap["adapter"] is not None and snap["powered"]
        if self._bt_pending == "start" and snap["adapter"] is not None:
            self._bt_pending = None
            if not powered:
                # Up but unpowered: AutoEnable is off, or the adapter was
                # powered down before an earlier stop was cancelled.
                self.bt.set_powered(snap["adapter"], True)

        self.bt_switch.handler_block(self._bt_switch_handler)
        self.bt_switch.set_active(powered or self._bt_pending == "start")
        self.bt_switch.handler_unblock(self._bt_switch_handler)
        self.bt_switch.set_sensitive(self._bt_pending is None
                                     and not snap["blocked"])

        connected = [d["name"] for d in snap["devices"] if d["connected"]]
        if self._bt_pending == "start":
            self.bt_subtitle.set_text("Starting…")
        elif self._bt_pending == "stop":
            self.bt_subtitle.set_text("Stopping…")
        elif snap["blocked"]:
            self.bt_subtitle.set_text("Blocked by rfkill")
        elif not powered:
            self.bt_subtitle.set_text("Off")
        elif connected:
            self.bt_subtitle.set_text(", ".join(connected))
        else:
            self.bt_subtitle.set_text("On")

        devices = snap["devices"] if have and powered else []
        mine = sorted((d for d in devices if d["paired"]),
                      key=lambda d: (not d["connected"], d["name"].lower()))
        # Nameless devices are left out: they are almost all BLE beacons and
        # neighbours' phones, and a row reading 4C:87:5D:... cannot be chosen.
        near = sorted((d for d in devices if not d["paired"] and d["named"]),
                      key=lambda d: (-(d["rssi"] if d["rssi"] is not None
                                       else -999), d["name"].lower()))
        self.bt_box.set_visible(bool(mine))
        self.bt_near_heading.set_visible(have and powered)
        self.bt_near_scroller.set_visible(bool(near))
        self.bt_searching.set_visible(have and powered and not near)
        for box, group in ((self.bt_box, mine), (self.bt_near_box, near)):
            rows = sync_children(box, [d["path"] for d in group],
                                 lambda key: Row(self, key))
            for dev in group:
                self._update_bt_row(rows[dev["path"]], dev)

        if powered and self.is_open():
            self.bt.start_discovery(snap["adapter"])

    def _update_bt_row(self, row, dev):
        row.data = {"kind": "bt", "dev": dev}
        row.show_glyph(BT_ICONS.get(dev["icon"], ICON_BT))
        row.name.set_text(dev["name"])
        row.lock.set_text("")
        row.entry_box.hide()
        acting = bool(self.busy and self.busy[0] == dev["path"])
        row.set_busy(acting)
        battery = "%d%%" % dev["battery"] if dev["battery"] is not None else ""
        if acting:
            row.meta.set_text(self.busy[1])
        elif dev["connected"]:
            row.meta.set_text("  ·  ".join(b for b in ("Connected", battery) if b))
        else:
            row.meta.set_text("")
        ctx = row.button.get_style_context()
        (ctx.add_class if dev["connected"] else ctx.remove_class)("active")
        row.detail.set_text("  ·  ".join(
            b for b in (dev["address"], battery and "Battery " + battery) if b))
        if dev["connected"]:
            actions = [("Disconnect", "danger",
                        lambda d=dev: self._bt_disconnect(d))]
        elif dev["paired"]:
            actions = [("Connect", None, lambda d=dev: self._bt_connect(d))]
        else:
            actions = [("Pair", None, lambda d=dev: self._bt_pair(d))]
        if dev["paired"]:
            actions.append(("Forget", "danger", lambda d=dev: self._bt_forget(d)))
        row.set_actions(actions)
        row.revealer.set_reveal_child(self.expanded == dev["path"])

    def _render_sound(self):
        """Draw whatever the last async read produced -- never read here.

        `pw-dump` is 66ms and `wpctl get-volume` is 26ms; either on the refresh
        tick would be a visible hitch on a panel that is also being scrubbed.
        Both are fetched by _poll_audio and this only paints the result.
        """
        have = self.audio.ok and bool(self.audio.sinks)
        self.sound_heading.set_visible(have)
        self.sound_box.set_visible(have)
        if not have:
            return
        percent = round(self.audio.volume * 100)
        # ⚠ THE NUMBER STAYS A NUMBER WHILE MUTED. This used to render the word
        # "Muted" in place of the percentage, which meant the sound row's value
        # could never change on a muted machine -- drag the handle, watch the
        # level actually move (verified: the sink went 0.41 -> 0.65), and read
        # the same word throughout. Reported, reasonably, as "the percentages
        # aren't adjusting"; the mute state was never the thing in doubt.
        # Mute is carried by the glyph, which is how Windows, macOS and GNOME
        # all show it, and `.muted` dims the number so the level still reads as
        # inactive.
        self.volume_row.set_muted(self.audio.muted)
        if self.audio.muted:
            self.volume_row.set_glyph(ICON_VOL_MUTE)
        else:
            self.volume_row.set_glyph(ICON_VOL[min(2, percent * 3 // 100)])
        self.volume_row.update(percent)

        # One row per sink, reconciled in place like the wifi rows -- see
        # sync_children for why these are never rebuilt.
        rows = sync_children(self.sink_box, [s["id"] for s in self.audio.sinks],
                             lambda key: Row(self, key))
        for sink in self.audio.sinks:
            row = rows[sink["id"]]
            row.data = {"kind": "sink", "sink": sink}
            row.button.get_style_context().add_class("compact")
            row.show_glyph(ICON_CHECK if sink["default"] else " ")
            row.icon.get_style_context().remove_class("dim")
            if not sink["default"]:
                row.icon.get_style_context().add_class("dim")
            row.name.set_text(sink["label"])
            row.meta.set_text("")
            row.lock.set_text("")
            row.set_busy(False)
            row.entry_box.hide()
            row.set_actions([])
            ctx = row.button.get_style_context()
            (ctx.add_class if sink["default"] else ctx.remove_class)("active")
            row.revealer.set_reveal_child(False)

    def _render_display(self):
        have = self.backlight.available
        self.display_heading.set_visible(bool(have))
        self.display_box.set_visible(bool(have))
        if not have:
            return
        raw = self.backlight.get()
        self.brightness_row.update(brightness_to_user(raw))

    def _on_volume(self, value):
        self.audio.set_volume(value / 100.0)

    def _toggle_mute(self):
        self.audio.toggle_mute()
        self._render_sound()

    def _on_brightness(self, value):
        # The slider is the 0-100 USER scale; the floor is added back here, so
        # the panel can never write a value that blanks the screen.
        span = 100 - BRIGHTNESS_MIN
        self.backlight.set(BRIGHTNESS_MIN + value * span / 100.0)

    def _poll_audio(self):
        """Async refresh of volume; the sink list only when asked."""
        self.audio.refresh_volume(self._render_sound)
        return True

    def _render_footer(self, snap):
        ctx = self.status.get_style_context()
        ctx.remove_class("error")
        scanning = self._scanning(snap)
        # Only offer the rescan when it could do something.
        self.status.set_sensitive(snap["ok"] and snap["wireless_enabled"]
                                  and not scanning)
        if not snap["ok"]:
            self.status_label.set_text("NetworkManager is not responding")
            ctx.add_class("error")
        elif self.error:
            self.status_label.set_text(self.error)
            ctx.add_class("error")
        elif self.busy:
            self.status_label.set_text(self.busy[1])
        elif not snap["wireless_enabled"]:
            self.status_label.set_text("Wi-Fi is off")
        elif scanning:
            self.status_label.set_text("Scanning…")
        else:
            count = len(snap["aps"])
            self.status_label.set_text(
                "%s  %d network%s" % (ICON_REFRESH, count,
                                      "" if count == 1 else "s"))

    def _scanning(self, snap):
        """True between asking for a scan and NM reporting one finished.

        NM sets LastScan when a scan COMPLETES, so "scanning" is the window
        between our request and that timestamp moving past it. Both are
        CLOCK_BOOTTIME -- see boottime_ms for why that matters.
        """
        if self._scan_asked < 0:
            return False
        if snap["last_scan"] >= self._scan_asked:
            return False
        return boottime_ms() - self._scan_asked < 8000

    # -- interaction ---------------------------------------------------------
    def set_expanded(self, key):
        self.expanded = key
        for box in self.wifi_groups + (self.eth_box, self.vpn_box,
                                       self.bt_box, self.bt_near_box):
            for row in box.get_children():
                row.revealer.set_reveal_child(row.sync_key == key)
                if row.sync_key == key and row.entry_box.get_visible():
                    row.entry.grab_focus()

    def on_row_activate(self, row):
        """A LEFT-CLICK CONNECTS; IT DOES NOT MERELY OPEN THE ROW.

        Expanding first would put a second click in front of the only thing
        anybody opens this panel to do. So the row opens only when it has
        something to ask (a password) or something to show (you are already on
        this network, here is Disconnect). Everything else -- a saved profile,
        an open network -- joins on the one click.

        Forget therefore needs another route, and that is the right-click in
        Row._on_press, which always opens the row whatever its state.
        """
        if self.expanded == row.sync_key:
            self.set_expanded(None)
            return
        data = getattr(row, "data", None)
        if not data:
            return
        if data["kind"] == "wifi":
            ap = data["ap"]
            if ap["is_active"] or ap["security"][0] == "enterprise":
                self.set_expanded(row.sync_key)
            elif ap["saved"]:
                self._connect_saved(ap)
            elif ap["security"][0] in ("open", "owe"):
                self._connect_new(ap, None)
            else:
                self.set_expanded(row.sync_key)
        elif data["kind"] == "eth":
            dev = data["dev"]
            if dev["state"] == DEV_STATE_ACTIVATED or not dev["available"]:
                self.set_expanded(row.sync_key)
            else:
                self._connect_eth(dev)
        elif data["kind"] == "bt":
            # Same rule as wifi: one click does the likely thing, and a row
            # opens only to offer Disconnect. Forget is on the right-click.
            dev = data["dev"]
            if dev["connected"]:
                self.set_expanded(row.sync_key)
            elif dev["paired"]:
                self._bt_connect(dev)
            else:
                self._bt_pair(dev)
        elif data["kind"] == "sink":
            self.audio.set_default_sink(data["sink"])
            self._render_sound()
        elif data["kind"] == "vpn":
            entry = data["entry"]
            if entry["kind"] == "external":
                self.set_expanded(row.sync_key)
            elif entry["state"] == ACT_ACTIVATED:
                self._vpn_down(entry)
            else:
                self._vpn_up(entry)

    def on_connect(self, row):
        data = getattr(row, "data", None)
        if not data or data["kind"] != "wifi":
            return
        ap = data["ap"]
        psk = row.entry.get_text() if row.entry_box.get_visible() else ""
        if ap["saved"] and not psk:
            self._connect_saved(ap)
        else:
            self._connect_new(ap, psk or None)

    def _on_switch(self, switch, _param):
        self.error = None
        self.nm.set_wireless_enabled(switch.get_active(), self._done)
        self._nm_read.discard()  # or the old state would flip the switch back

    def _open_settings(self, *_a):
        self.hide_panel()
        # Detached, and explicitly NOT through a shell: the panel must not
        # outlive its child's stdout or keep a zombie around.
        try:
            Gio.Subprocess.new(["nm-connection-editor"],
                               Gio.SubprocessFlags.STDOUT_SILENCE
                               | Gio.SubprocessFlags.STDERR_SILENCE)
        except GLib.Error as e:
            self.error = friendly_error(e.message)

    # -- actions -------------------------------------------------------------
    def _begin(self, key, message):
        self.busy = (key, message)
        self.error = None
        self.render()

    def _done(self, err):
        self.busy = None
        self.error = friendly_error(err) if err else None
        if not err:
            self.set_expanded(None)
        self.refresh()

    def _wifi_dev(self):
        dev = (self.snap or {}).get("wifi_dev")
        return dev["path"] if dev else None

    def _connect_saved(self, ap):
        dev = self._wifi_dev()
        if not dev:
            return
        self._begin(ap["ssid_raw"], "Connecting to %s" % ap["ssid"])
        self.nm.activate(ap["saved"][0]["path"], dev, ap["path"], self._done)

    def _connect_new(self, ap, psk):
        """Create a profile and bring it up, with the key sent over the bus.

        The alternative -- shelling out to `nmcli device wifi connect SSID
        password ...` -- publishes the PSK in /proc/<pid>/cmdline for the life
        of the process, where any local process can read it.
        """
        dev = self._wifi_dev()
        if not dev:
            return
        kind = ap["security"][0]
        settings = {
            "connection": {
                "id": GLib.Variant("s", ap["ssid"]),
                "type": GLib.Variant("s", "802-11-wireless"),
            },
            "802-11-wireless": {
                # THE RAW OCTETS, NOT THE DISPLAY STRING. An SSID is 32
                # arbitrary bytes; re-encoding what ssid_str decoded would send
                # U+FFFD to the router for any SSID that is not valid UTF-8.
                "ssid": GLib.Variant("ay", ap["ssid_raw"]),
                "mode": GLib.Variant("s", "infrastructure"),
            },
        }
        if psk:
            # sae means WPA3 only; wpa-psk covers WPA2 and WPA3.
            settings["802-11-wireless-security"] = {
                "key-mgmt": GLib.Variant("s", "sae" if kind == "sae" else "wpa-psk"),
                "psk": GLib.Variant("s", psk),
            }
        elif kind == "owe":
            settings["802-11-wireless-security"] = {
                "key-mgmt": GLib.Variant("s", "owe"),
            }
        self._begin(ap["ssid_raw"], "Connecting to %s" % ap["ssid"])
        self.nm.add_and_activate(settings, dev, ap["path"], self._done)

    def _disconnect_wifi(self):
        dev = self._wifi_dev()
        if not dev:
            return
        # Device.Disconnect, not DeactivateConnection: it also stops the device
        # autoconnecting straight back to what you just left, which is the whole
        # point of pressing Disconnect.
        self._begin(None, "Disconnecting")
        self.nm.disconnect_device(dev, self._done)

    def _disconnect_device(self, dev):
        self._begin(None, "Disconnecting")
        self.nm.disconnect_device(dev["path"], self._done)

    def _connect_eth(self, dev):
        self._begin(None, "Connecting")
        self.nm.activate(dev["available"][0], dev["path"], "/", self._done)

    def _forget(self, ap):
        """Delete EVERY saved profile for this SSID, not just the first.

        One SSID can carry several, and this box has a live pair --
        'FoodArt-5GHz' and 'FoodArt-5GHz 1'. Deleting one would leave the other
        to autoconnect, so the network would look forgotten and then come back.
        """
        remaining = [c["path"] for c in ap["saved"]]
        if not remaining:
            return
        self._begin(ap["ssid_raw"], "Forgetting %s" % ap["ssid"])
        state = {"left": len(remaining), "err": None}

        def one_done(err):
            state["left"] -= 1
            state["err"] = state["err"] or err
            if state["left"] == 0:
                self._saved_read.ask()
                self._done(state["err"])

        for path in remaining:
            self.nm.delete_connection(path, one_done)

    def _on_bt_change(self):
        """org.bluez came or went. Nothing to draw while hidden."""
        if self.is_open():
            self._on_nm_signal("NameOwnerChanged")

    def _on_bt_switch(self, switch, _param):
        on = switch.get_active()
        snap = self.bt_snap
        self.error = None
        if on and snap["adapter"] is not None:
            self.bt.set_powered(snap["adapter"], True, self._done)
            return
        if not on and snap["powered"]:
            # The radio goes off first and needs no password. It is the part
            # that saves the battery, so a cancelled prompt below still leaves
            # Bluetooth off rather than on.
            self.bt.set_powered(snap["adapter"], False)
        if on != snap["running"]:
            self._bt_service(on)
        else:
            self.refresh()

    def _bt_service(self, on):
        """Start or stop bluetoothd, which puts up a polkit password prompt.

        ⚠ THE PANEL HIDES FOR THE PROMPT AND COMES BACK AFTER IT. This surface
        covers the whole usable area on the OVERLAY layer (that is how a click
        outside dismisses it), so it sits above the polkit dialog and would
        swallow every click aimed at it. Reopening afterwards shows the outcome,
        so switching Bluetooth on still lands you on the device list.
        """
        self._bt_pending = "start" if on else "stop"
        if self._bt_start_timer:
            GLib.source_remove(self._bt_start_timer)
            self._bt_start_timer = 0
        self.hide_panel()

        def done(err):
            if err or not on:
                self._bt_pending = None
            else:
                self._bt_start_timer = GLib.timeout_add(
                    BT_START_MS, self._bt_start_expired)
            self.show_panel()
            if err:
                self.error = friendly_error(err)
                self.refresh()
        self.bt.set_service(on, done)

    def _bt_start_expired(self):
        self._bt_start_timer = 0
        if self._bt_pending == "start":
            self._bt_pending = None
            self.error = "Bluetooth did not start"
            if self.is_open():
                self.refresh()
        return False

    def _bt_connect(self, dev):
        self._begin(dev["path"], "Connecting to %s" % dev["name"])
        self.bt.connect(dev["path"], self._done)

    def _bt_disconnect(self, dev):
        self._begin(dev["path"], "Disconnecting %s" % dev["name"])
        self.bt.disconnect(dev["path"], self._done)

    def _bt_pair(self, dev):
        self._begin(dev["path"], "Pairing with %s" % dev["name"])
        self.bt.pair(dev["path"], self._done)

    def _bt_forget(self, dev):
        self._begin(dev["path"], "Forgetting %s" % dev["name"])
        self.bt.forget(self.bt_snap["adapter"], dev["path"], self._done)

    def _vpn_up(self, entry):
        self._begin(None, "Connecting to %s" % entry["id"])
        self.nm.activate(entry["path"], "/", "/", self._done)

    def _vpn_down(self, entry):
        active = entry.get("active")
        if not active:
            return
        self._begin(None, "Disconnecting %s" % entry["id"])
        self.nm.deactivate(active["path"], self._done)


def main(launcher):
    args = sys.argv[1:]
    anchor = layer_shell.parse_anchor(args, "right")
    if anchor is None:
        return 2

    # Reaching main() means client_fast_path declined this invocation, so we are
    # becoming the resident server. Two ways in: `--server` (autostarted from
    # config/sway/config, come up hidden) or a click that found no server (become
    # one AND show, or the click would appear to do nothing).
    show_now = "--server" not in args

    GLib.set_prgname(APP_ID)

    try:
        nm = NetworkManager()
    except GLib.Error as e:
        print("cannot reach NetworkManager on the system bus: %s" % e.message,
              file=sys.stderr)
        return 1

    layer_shell.load_css(CSS)
    win = Panel(nm, anchor=anchor)
    layer_shell.init_layer(win, APP_ID)
    if show_now:
        win.show_panel()
    layer_shell.run(win, launcher, anchor)
    return 0
