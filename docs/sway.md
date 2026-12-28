# Sway Desktop

The `sway` module links a complete [sway](https://swaywm.org/) Wayland desktop:
the compositor config, a [waybar](https://github.com/Alexays/Waybar) status bar,
[swaync](https://github.com/ErikReider/SwayNotificationCenter) notifications, and
its helper scripts.

**During `install all`, the whole module no-ops when `sway` is not on `PATH`**,
including `Status()`, which reports nothing rather than "missing". Installing on
a WSL box or a headless server is therefore safe and silent: it will never
apt-get a compositor onto a machine that did not ask for one.

**Naming the module explicitly is the opt-in.** `dfinstall install sway` treats
the request as "set this desktop up" and will install any missing packages from
the list below before linking, so it bootstraps a bare machine. The two paths
are distinguished by `core.InstallingAll`, which `BeginInstall` sets from the
session options.

## Package requirements

The configs name binaries directly (in keybinds, in waybar `exec`/`on-click`,
in swaync's button grid), and **a missing one does not announce itself**. It
produces a key that does nothing, a bar module that silently hides, or a panel
button that no-ops. So the dependency set is declared as data in
`internal/modules/sway.go` (`swayPackages`) rather than living in someone's memory.

| Group | Packages | What breaks without it |
|---|---|---|
| Compositor / session | `sway` `swaybg` `swayidle` `swaylock` `swaynag` `xwayland` `autotiling` `mate-polkit` | wallpaper, idle-lock chain, `$lock`, the exit prompt, X11 clients, automatic split direction, GUI password prompts |
| Launcher / backlight | `fuzzel` `brightnessctl` | `$mod+d`; brightness keys when swayosd is absent |
| Bar / notifications | `waybar` `sway-notification-center` `mako-notifier` `poweralertd` | the bar; the panel and bell; the documented fallback daemon; battery and charger notifications |
| Status-area features | `swayosd` `pavucontrol` `playerctl` `pipewire-pulse` `wireplumber` | the on-screen volume/brightness overlay, the mixer on right-click, the mpris module and media keys |
| Screenshots | `grim` `slurp` `wl-clipboard` `swappy` `wf-recorder` | `Print` / `Shift+Print` and the panel's two capture buttons; screenshot annotation; screen recording |
| Applets | `network-manager-gnome` `blueman` | **right**-clicking the network module (left-click opens `sway-controlcenter`); Bluetooth pairing. nm-applet is also NetworkManager's secret agent, so without it wifi password prompts never appear |
| Calendar | `gir1.2-gtklayershell-0.1` | `sway-calendar` dies on import, and since waybar launches it from a click, the clock just silently does nothing |
| Python helpers | `python3-gi` | `sway-calendar` and `sway-tray-filter` both die on import. The tray one takes the whole tray with it, so every app that hides itself on close becomes unreachable |
| Cairo drawing | `python3-gi-cairo` | the wifi signal icons in `sway-controlcenter` are never drawn |

Two deliberate omissions: **no terminal** (`set $term ghostty`, which has its own
module and is not an apt package on Debian), and **no fonts** (the `fonts` module
owns `IosevkaTerm`, which every stylesheet here names).

Presence is checked by probing for each package's **binary on `PATH`**, not by
asking dpkg. A package query is per-distro and says nothing about a compositor
built from source or installed to `/opt`, which is this machine's own case
(`/opt/sway-next/bin`). What the configs require is that the command is
callable, so that is what gets tested. `dfinstall status` reports any gap after
the module's link count:

```
Installed (18)
  ✓ sway             21/21  1 package(s) missing: pavucontrol
```

The same line names any patch missing from a program built into `/usr/local/bin`
(`localBuilds` in `internal/modules/sway.go`). It looks for each patch's own
strings and function names in the binary. A stripped build keeps only the
strings, so a missing patch known by function name goes unreported there.

> [!NOTE]
> **`gir1.2-gtklayershell-0.1`, `python3-gi`, `python3-gi-cairo` and `mate-polkit`
> are the entries that are not probed on `PATH`.** They ship a GObject-introspection
> typelib, a Python package, a Python extension and an agent in `/usr/libexec`, and
> no command, so `exec.LookPath` would report them missing forever and `install sway`
> would reinstall them on every run. `swayPkgGlobs` in `internal/modules/sway.go`
> checks for a marker file instead: for the typelib, globbing both Debian's multiarch
> directory and the plain one; for PyGObject and its cairo extension, both Debian's
> `dist-packages` and everyone else's `site-packages`; for the agent, both Debian's
> `libexec` and Arch's `lib/mate-polkit`. Adding another binary-less package means
> adding a glob there.

## What gets linked

| Source | Destination |
|--------|-------------|
| `config/sway/config` | `~/.config/sway/config` |
| `config/sway/sway-portals.conf` | `~/.config/xdg-desktop-portal/sway-portals.conf` |
| `config/waybar/config` | `~/.config/waybar/config` |
| `config/waybar/style.css` | `~/.config/waybar/style.css` |
| `config/systemd/user/waybar.service` | `~/.config/systemd/user/waybar.service` |
| `config/swaync/config.json` | `~/.config/swaync/config.json` |
| `config/swaync/style.css` | `~/.config/swaync/style.css` |
| `config/mako/config` | `~/.config/mako/config` |
| `config/swayosd/style.css` | `~/.config/swayosd/style.css` |
| `config/sway/sway-autostart` | `~/.local/bin/sway-autostart` |
| `config/sway/sway-powermenu` | `~/.local/bin/sway-powermenu` |
| `config/sway/sway-brightness` | `~/.local/bin/sway-brightness` |
| `config/sway/sway-calendar` | `~/.local/bin/sway-calendar` |
| `config/fuzzel/fuzzel.ini` | `~/.config/fuzzel/fuzzel.ini` |
| `config/gtk/gtk3-settings.ini` | `~/.config/gtk-3.0/settings.ini` |
| `config/gtk/gtk4-settings.ini` | `~/.config/gtk-4.0/settings.ini` |
| `config/sway/sway-fx` | `~/.local/bin/sway-fx` |
| `config/sway/sway-workspaces` | `~/.local/bin/sway-workspaces` |
| `config/sway/sway-monocle` | `~/.local/bin/sway-monocle` |
| `config/sway/sway-controlcenter` | `~/.local/bin/sway-controlcenter` |
| `config/sway/sway-tray-filter` | `~/.local/bin/sway-tray-filter` |
| `config/sway/sway-bar-click` | `~/.local/bin/sway-bar-click` |

The scripts are `chmod 0755` at the **source** before linking, because a
symlink inherits its target's mode.

⚠ Two GTK destinations **rename**: GTK requires `settings.ini` under a
version-named directory, so the repo names the sources by version instead to
keep both readable side by side in `config/gtk/`.

⚠ **Not linked, and deliberately so:** `config/sway/swayfx-session` and
`config/sway/swayfx.desktop`. They install to `/opt/swayfx/bin/` and
`/usr/share/wayland-sessions/`, which need root and sit outside the dotfiles
model; the recipe in *SwayFX — the effects build* copies them. Same
arrangement as the three swayosd/swaync patches.

## Manual steps the module deliberately does not do

Both write outside `$HOME` and need root, so they are documented rather than
automated.

**1. Backlight permissions.** `brightnessctl` 0.5 has no logind support and
writes sysfs directly, and Debian ships no udev rule granting that access. Until
you install one, the `XF86MonBrightness*` keys silently no-op:

```bash
sudo install -m 0644 config/sway/90-backlight.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger -s backlight
sudo usermod -aG video "$USER"     # then log out and back in
```

> **Largely superseded by `swayosd`.** Its package ships
> `/usr/lib/udev/rules.d/99-swayosd.rules`, which does exactly what the rule
> above does (`chgrp video` + `chmod g+w` on `backlight/*/brightness`). If
> swayosd is installed you can skip this step, but you still need to be in the
> `video` group. The vendored copy stays for machines without swayosd, and
> because a package-managed rule can vanish on removal.
>
> Note swayosd's shipped polkit rule grants only the **`wheel`** group, which
> Debian does not use by default. That affects `swayosd-libinput-backend`
> (the caps-lock overlay) only; volume and brightness work without it.

**2. Output layout.** See below.

## Host-specific output layout

`config/sway/config` ends its Outputs section with:

```
include $HOME/.config/sway/outputs.conf
```

That file is **not tracked in this repo and not linked by the module**, because
sway matches an output by identifier (`"make model serial"`), which embeds each
panel's serial number and is therefore machine identity, not shareable config.
Copy `config/sway/outputs.conf.example` to `~/.config/sway/outputs.conf` and fill
in your own. A missing include is silently tolerated by sway, so a machine
without one simply gets default auto-placement.

Positions that depend on what is plugged in (docked vs. laptop alone) go in a
[kanshi](https://sr.ht/~emersion/kanshi/) config at `~/.config/kanshi/config`
instead, one `profile` per set of connected outputs. sway starts kanshi when
that file exists and sends it `SIGHUP` on reload. Keep the panel you use alone
at `0,0` in its profile: xfreerdp's RemoteApp mode needs a monitor at `0,0`
(see `docs/devtools.md`, xfreerdp), and a docked position left in
`outputs.conf` leaves the undocked desktop starting off-screen.

Discover your identifiers with:

```bash
swaymsg -t get_outputs | grep -E 'make|model|serial|Output'
```

> [!IMPORTANT]
> Match external displays by **identifier, not connector name**. A
> DisplayLink/evdi output's connector is assigned in attach order, so it
> enumerates as `DVI-I-1` one session and `DVI-I-2` the next, so a connector-name
> match silently stops applying after a replug. Built-in laptop panels are the
> exception: `eDP-1` is stable.

## Keybindings

> [!NOTE]
> **`$mod+q` closes the focused window**, alongside the i3 default
> `$mod+Shift+q` which stays bound for muscle memory. It is the FOCUSED window,
> not the hovered one. Hover-to-focus (`focus_follows_mouse yes`) usually makes
> them the same, but a keyboard focus change leaves them apart until the pointer
> moves.
> A keyboard binding cannot target the hovered window at all: sway exposes no
> pointer coordinates over IPC (`get_seats` carries `focus` and the device list
> and nothing else). Mouse bindings are the exception, since they act on the
> container under the pointer: `bindsym --whole-window $mod+button2 kill`.


`$mod` is **Mod4 (Super)**. See [Keybindings](keybindings.md) for the full table
and the reasoning behind the Alt reservation.

`$mod+Escape` enters the `passthrough` mode, which hands this config's keys to
the focused window, so a remote desktop gets its own Super shortcuts. Media and
brightness keys stop working in sway too. The bar shows the mode while it is on,
and the same key leaves it. sway looks up switch bindings in the current mode
only, so every `mode` block must repeat the lid binding that locks the session.

Notifications and media:

| Key | Action |
|---|---|
| `$mod+n` | Toggle the swaync control center |
| `$mod+i` | Toggle the control center (`sway-controlcenter`); see *The control center* |
| click the clock | Open the month calendar (`sway-calendar`); see *The clock is the center module* |
| click the network *or volume* glyph | The same panel, since it is the surface that operates them; swaync is on **middle**-click |
| `$mod+Shift+n` | Push the newest popup off screen (`--hide-latest`; it stays in history) |
| `XF86Audio{Raise,Lower}Volume` | Volume ±, with the swayosd overlay |
| `XF86AudioMute` / `XF86AudioMicMute` | Mute sink / source |
| `XF86MonBrightness{Up,Down}` | Brightness ±, floored; see *Brightness has a floor* |
| `XF86TouchpadToggle` | Touchpad off / on |

> The **volume** keys are written as `swayosd-client … || <fallback>`, so a
> machine without swayosd falls back to `wpctl` rather than going silent. The
> **brightness** keys go through `sway-brightness` instead, which owns the
> floor and degrades to `brightnessctl` by itself. Test the fallback by renaming `swayosd-client`, not by trusting the
> `||`. Do not drop the `sh -c` wrapper: sway tokenizes the bindsym before the
> shell sees it, so a bare `||` is parsed by sway, not `/bin/sh`.
>
> `$mod+Shift+n` is deliberately **not** `swaync-client -C` (close-all): that
> drops the notifications from history rather than dismissing the popup.

> [!WARNING]
> This config binds exactly **one** Alt key (`Mod1+space`, launcher). Sway grabs
> keys at the compositor, *before* the terminal sees them, so any further Alt
> binding silently steals a tmux binding, and `config/tmux/tmux.conf` uses
> `M-a` as prefix plus no-prefix binds on `M-1`…`M-9`, `M-n`, `M-Enter`, `M--`,
> `M-q`, `M-m`, `M-s`, `M-c`. Audit with:
> ```bash
> grep -nE '^bindsym.*(Mod1|Alt)' config/sway/config   # expect exactly one line
> ```

## Two traps worth knowing before you edit

**`~/.local/bin` is not on the session `PATH`.** A display manager starts sway
without a login shell, so a bare command name in a waybar `on-click` or a sway
`exec` **fails silently**. Write `$HOME/.local/bin/<name>`; waybar runs
`on-click` through `/bin/sh -c`, so `$HOME` expands.

**Autostart must reload in place, never kill-and-respawn.** Sway forks `exec`
lines asynchronously, so the common `exec_always pkill -x waybar` +
`exec_always waybar` pair races itself and kills the instance it just started.
The working shape is *reload the running instance, and only start one if none is
running*, which for waybar is `systemctl --user reload-or-restart waybar.service`.

**A user unit does not see the compositor's environment until it is imported**,
and separate `exec` lines have no order. So `sway-autostart` does everything that
needs an order, at login and on every reload:

1. Start swayidle, in the background (below).
2. Import the environment, for systemd and for D-Bus activation.
3. Stop the portals an earlier session left behind, so that waybar's first query
   does not wait on one. One that ignores this is killed after 3 seconds. While a
   portal belongs to a session that is still up, none is stopped, so a reload
   does not cut off a screen share.
4. `reset-failed` and start waybar. A compositor crash leaves it at its start
   limit, and systemd would refuse to start it in the next session.

The config can be newer than the links in `~/.local/bin`, so it also looks for the
script next to the file that `~/.config/sway/config` points to.

**swayidle is what locks the session**, on idle, before sleep, and on
`loginctl lock-session`. It runs with `-w`, so it handles nothing else while one
of its commands is running: keep them short, or put the slow part in the
background.

swayidle exits with status 0 when it loses D-Bus as well as at logout, so
`sway-autostart` starts it again for as long as the kernel lists the compositor's
IPC socket in `/proc/net/unix`. A frozen compositor is still listed, a crashed one
is not. A lock on `$SWAYSOCK.idle` keeps it to one per session. It is not a systemd
unit because all sessions of a user share one manager and one environment there,
and a second sway, nested or on another VT, needs a swayidle of its own. waybar
does have that limit: a second session takes over the imported environment, and
the bar stays with the first.

**`poweralertd`** gives the low battery warning, on machines that have it. It is
started only if it is not already running, because it survives a logout. Its
Debian package also has a user unit of its own; see *Notifications*.

## The bar shows almost no numbers, on purpose

The status area follows the GNOME/macOS model rather than a dashboard: **at rest
each module is a single glyph; the exact value lives in its tooltip; the
adjustable things live in the panel behind them.** Before "fixing" this by
re-adding percentages, note what each removal bought:

- **Brightness has no module at all.** It has no meaningful at-rest state
  (nobody needs telling the screen is on), and the value only matters while you
  are changing it, which is when swayosd puts it center-screen. Set it
  deliberately from the swaync panel's slider.
- **Volume is icon-only.** Same reasoning; the glyph still carries muted-or-not,
  which is the part you read at a glance.
- **Network is icon-only.** The glyph is a signal-strength ramp; SSID, address
  and dBm are one hover away, and the picker is one click away (see
  *The wifi picker*). Two modules share the job: waybar's `network`, pinned to
  `wl*`, draws wifi and hides otherwise, and `custom/network`
  (`sway-network`, sysfs and `ip` only) draws a wired link and the offline
  glyph whenever wifi has no carrier. A wired machine with no wifi adapter, or
  a docked laptop with wifi off, shows the ethernet glyph whether
  NetworkManager or systemd-networkd manages the link.
- **Battery keeps its percentage**, and the clock keeps the date. These are read
  at rest rather than adjusted, so a number earns its place.

Color is reserved to *mean* something: yellow and red are left free for warning
and critical states, and nothing at rest competes with them: the focused
workspace and the hover ring are a dark pigment plus a lit edge rather than a
hue (see *Selection and hover*), and the clock is plain `@text`. An earlier scheme gave every module its own hue, and a red
battery warning had to compete with five other colors.

Modules that hide themselves entirely when idle: `privacy` (mic/camera/
screenshare), `mpris`, `network#vpn`, and `tray`. An indicator that is always lit
is one you stop seeing.

## The tray, and the broker that makes it possible

For a long time this bar had **no tray at all**, and the write-up in
`config/waybar/config` defended that as a taste decision. It was not: it was one
unfilterable icon, and the cost was much larger than the icon.

### What the missing tray actually cost

An app that hides itself on close is **stranded** without a tray. Measured on
Discord: its close button (`swaymsg '[app_id="discord"] kill'`, which is what the
titlebar X sends) leaves **zero windows and a live process**. sway cannot help:
the client unmapped its own toplevel, so there is nothing left in the tree for
any `swaymsg` criteria to address, and no scratchpad trick reaches it. Calling
`Activate` on its `StatusNotifierItem` (exactly what a tray left-click does)
brought the window straight back. So the tray is not decoration here; it is the
**entire recovery path** for Discord, Steam and KeePassXC.

### Why the icon could not just be filtered

`nm-applet` publishes an item that is always `Active`:

```
Id 'nm-applet'   Status 'Active'   Category 'SystemServices'   IconName 'nm-signal-75'
```

and it does so with `--indicator` dropped **and** with
`gsettings set org.gnome.nm-applet show-applet false`; both retested 2026-08-12,
neither suppresses it. It also cannot simply be stopped: nm-applet is
NetworkManager's **secret agent** on this box, the thing that prompts for a wifi
password on a new network, and it does that over D-Bus whether or not an icon is
on screen. And waybar cannot drop it either: `man waybar-tray` (0.12.0) lists
only `icon-size`, `spacing`, `show-passive-items`, `reverse-direction`, `expand`
and `on-update`. The `ignore-list` people remember belongs to `wlr/taskbar`.
`show-passive-items` is no help against an item that is `Active`.

Which left it duplicating the `network` module's own essid + strength readout,
permanently, in a bar that had every other number deliberately removed.

### `sway-tray-filter`: own the watcher, not the bar

The tray protocol has three roles: **items** (apps), a **host** (waybar, which
draws them) and a **watcher**, a single session-wide broker owning the bus name
`org.kde.StatusNotifierWatcher`. `config/sway/sway-tray-filter` is that watcher,
minus nm-applet. waybar is stock.

> [!IMPORTANT]
> **waybar does not insist on being the watcher, and this was measured, not
> assumed.** With the script holding the name, waybar came up and registered
> against it as a plain host (`RegisterStatusNotifierHost` → `/StatusNotifierHost/0`)
> and drew whatever list it was handed.

**The name flags are load-bearing.** sway forks its `exec` lines asynchronously,
so there is no way to make the script reach the bus before waybar. That race is
dissolved rather than won: waybar requests the name **with `ALLOW_REPLACEMENT`**
(measured: requesting it with `REPLACE_EXISTING` against a running waybar
returned `PRIMARY_OWNER`, i.e. the steal succeeded), so the script can take it
back at any point and waybar re-syncs from the new owner.

> [!WARNING]
> **Do not add `ALLOW_REPLACEMENT` to `sway-tray-filter`.** It is what would let a
> restarted waybar take the name back and silently restore nm-applet's icon. Not
> requesting it also makes a second copy harmless: the bus puts it `IN_QUEUE`, it
> sees it is not the owner and exits 0, which is what makes `exec_always` safe
> with no pidfile, the same outcome as the pidfile guards in `sway-calendar` and
> `sway-workspaces`, for free. The failure mode is deliberately soft: if the
> process dies, waybar's own queued request makes it owner again and the tray
> comes back **unfiltered** rather than not at all.

### ⚠ The watcher must exist before the app starts

Measured in both directions:

- An app **already registered** re-registers happily when the watcher changes
  hands. Restarting the filter is safe; icons come back within a second.
- An app **launched while no watcher owns the name** never gets an icon at all,
  however long it runs. Chromium (so every Electron app, so Discord) decides
  once at tray-icon creation and falls back to X11 XEmbed, which does not exist
  under sway. libayatana clients (nm-applet) do not have this problem and retry.

Nothing reports this; the icon is simply absent. Hence the filter is autostarted
from `config/sway/config` rather than started on demand, and hence
`IsStatusNotifierHostRegistered` is answered **`true` unconditionally**: a
truthful `false` during the gap before waybar registers would cost the icon
entirely, and nothing consults that property to decide whether to *draw*, only
whether publishing is worth it.

To see what is registered and what was dropped:

```
sway-tray-filter -v                     # logs every item's Id and the decision
busctl --user get-property org.kde.StatusNotifierWatcher \
    /StatusNotifierWatcher org.kde.StatusNotifierWatcher RegisteredStatusNotifierItems
```

`--ignore ID` (repeatable) replaces the default list, which is just `nm-applet`.
`blueman-applet` registers no item at all (also measured), so it was never in
the tray and nothing changed for it.

### Where it sits, and what CSS can and cannot do to it

The tray is **last in `group/indicators`**, the self-hiding pill. It qualifies
for that group only because the filter removes the one item that would otherwise
always be there: measured with an empty registry, waybar's tray widget takes zero
width and the whole pill paints **0 pixels**. Last, because `modules-right` is
right-aligned: the further right a widget sits the less it moves, and app icons
are aim targets that should not shuffle sideways every time an `mpris` track
title changes.

> [!WARNING]
> **Padding goes on the item's *child*, not on the item, and the difference is
> the whole shape of the hover ring.** waybar wraps each item in a `GtkEventBox`,
> and an EventBox ignores the CSS box model when it asks for its size: measured,
> `padding` **and** `min-width` on `#tray > *` move nothing at all (`min-width:
> 26px` against an 18px logo left the pitch at icon-size + spacing, unchanged).
> The obvious conclusion (that the box is therefore stuck at the icon's size)
> is **wrong**: padding on the child inside it (`#tray > * > *`) *is* honored and
> the EventBox grows with it. That is the only way to get air between the logo
> and the ring. A non-inset shadow is not an alternative: waybar gives each item
> its own `GdkWindow`, so anything drawn outside the allocation is clipped.

The symptom of getting that wrong is specific and worth recognizing: **the ring
collapses to a narrow tall oval that clips the logo's sides**, against the
generous rounded rect every module chip lights. It reads as a radius problem and
is not one.

Settled geometry, all measured: `icon-size 18` + `padding: 0 7px` on the child
puts each item at **32px**, one pixel off the status chips' 31, so the two rings
read as the same object; `spacing: 1` then gives a **33.0px pitch**, matching the
status cluster's 32.5–33.5 exactly. `#tray` itself takes `padding: 0`, overriding
the shared chip rule's `0 9px`: once each item carries its own 7px that is pure
surplus at the ends of the row, and it had pushed the gap between the last module
chip and the first icon to 39px against everything else's 33 (0 brings it to
34.0). Radius is **12**, matching the chips; at 9 it read as a tighter, different
shape beside them.

Hovering lights a hairline ring and moves nothing: **ring only, no dwell
bloom**. Now that padding here is live that is a rule rather than a limitation:
the icons are a row, and growing one would shove its neighbors, which is the
bar-glitching effect the status chips were rebuilt to avoid (their bloom is
affordable only because it comes out of a margin they already reserve).
`needs-attention` gets a red ring borrowing the workspace chips' urgent language;
`-gtk-icon-effect: highlight` was the old treatment and is far too quiet to
interrupt, since it brightens a logo that is already bright.

These are the only widgets in the bar whose artwork is not ours: app-supplied
logos, usually a raw pixmap rather than a themed icon name (Discord's `IconName`
property errors outright; only `IconPixmap` answers). There is no lever to
desaturate or symbolize them: GTK3 offers `-gtk-icon-effect: dim|highlight` and
nothing else.

## The control center

`config/sway/sway-controlcenter` is the Quick Settings half of this desktop:
wifi, Bluetooth, sound and brightness in one layer-shell panel. Left-click the
bar's network *or* volume glyph, use `$mod+i`, or press the control center's wifi
or Bluetooth button.

⚠ **Windows 11 and macOS both settle on TWO surfaces**, not one: a control
surface carrying the toggles, sliders and device lists, and a notification
surface. This is the first; swaync is the second. Before this the desktop had
four overlapping panels, and the third of them, `sway-quickpanel`, is **retired**;
its volume and brightness sliders duplicated swaync's, and they are a section
here now. `modules/sway.go`'s `swayLegacyScripts` removes its stale symlink,
because `Links()` only describes what should exist and would otherwise never
mention a link that dropped out of the set.

It closed three gaps, each of which meant leaving the desktop's own surfaces:

- **Joining a wifi network** meant `nm-connection-editor`, which is a connection
  *editor*: it lists saved profiles rather than what is around you, and joining
  something new takes a dialog and six fields. nm-applet's own menu was not an
  option either: its icon is filtered out of the tray on purpose (see *The
  tray*), and the menu hangs off that icon.
- **Switching audio output** meant pavucontrol. On a docked laptop that is a
  daily action; this box has four sinks, the speaker and three HDMI/DP outputs.
- **Volume and brightness** had their own panel.

### Left-click, and what moved to make room

Left-click on the network or volume glyph opens this panel; swaync moved to
**middle**-click on those two modules. `$mod+i` is the keyboard route.

This reverses an earlier decision, and the reason it reversed is worth keeping.
The old rule sent every readout to swaync on the grounds that a *predictable*
destination beats a well-chosen one, and that was right while swaync was the only
panel there was. Once `sway-controlcenter` could actually drive the radio and the
sinks, the calculus changed: clicking the speaker and getting a notification list
is the surprising outcome, not the consistent one. Windows 11 and macOS both
answer that click with the mini menu, in place.

The rule did not go away, it changed axis; see *One destination*, below.

    network     left -> here   middle -> swaync   right -> nm-connection-editor
    pulseaudio  left -> here   middle -> swaync   right -> pavucontrol
    bluetooth   left -> here   middle -> swaync   right -> blueman-manager

⚠ **`$mod+n` was already the control center**, which is why the key is `i`.

### It talks to NetworkManager over D-Bus, not through `nmcli`

Three things that cost something if you take the shell route:

- **The password never reaches a command line.** `nmcli device wifi connect SSID
  password …` puts the PSK in `argv`, readable by any local process in
  `/proc/<pid>/cmdline` for as long as the process lives. `AddAndActivateConnection`
  carries it over the bus instead, the same route nm-applet uses.
- **One read instead of dozens.** See below.
- State arrives as **signals**, so a connection coming up redraws at once.

nm-applet is *not* replaced and must keep running: it is the session's secret
agent, which is what prompts when a saved key is rejected or an 802.1X network
needs credentials. It does that with no icon on screen.

### ⚠ One `GetManagedObjects` call, not a property read per access point

NetworkManager implements `org.freedesktop.DBus.ObjectManager` at
`/org/freedesktop`, and one call there returns the daemon, every device, every
access point and every active connection. Measured on this box:

| Read | Cost |
|---|---|
| `GetAll` per object, 4 APs | 15.8 ms |
| `GetManagedObjects`, 103 objects | 16.6 ms (78 ms cold, once) |

The first scales with the **number of access points**, so a cafe with 40 of them
costs ~110 ms per refresh; the second scales with total object count and barely
moves. It is also atomic, so the AP list and the active-connection
list can never disagree about what is connected.

**Saved profiles are the exception and are cached.** Their settings are not
properties (each needs its own `GetSettings`, ~65 ms for the 25 profiles here),
so the map is read at startup, on every open, and on `NewConnection` /
`ConnectionRemoved`.

### The panel opens before NetworkManager answers

Every read is asynchronous, BlueZ's included. A click maps the panel with the
last known state and each section is redrawn when its answer arrives. When the
reads were synchronous, the saved profiles and both snapshots had to finish
before the first frame, and a daemon that was slow to answer froze the panel for
as long, up to the 4 s D-Bus timeout per call.

Three rules keep late answers harmless, the first two in `Reader`
(`panels/backend.py`):

- **One read at a time.** Asking again while one is out repeats it afterwards, so
  answers cannot overtake each other and a slow daemon still gets drawn.
- **Flipping a switch, or an action ending, discards the read that is out.** Its
  answer predates the change: it would flip the switch back for a moment, or draw
  the network you just joined as not connected.
- **The scan on opening waits for the first answer**, which names the Wi-Fi device
  as it is now, and is skipped if the panel has closed by then.

Until a daemon has answered once, its switch is disabled and its lists stay
hidden, rather than showing a radio that is on as off. If NetworkManager was down
and comes back while the panel is open, the saved profiles are read again.

### ⚠ `DeviceType` is the only safe filter, and both obvious alternatives are wrong

This machine runs docker, so NetworkManager manages **nine bridges and eight
veths**, every one of them reporting `connected (externally)`. Two plausible ways
to keep them out of the wired section both fail:

- `nmcli -t -f TYPE device` calls a veth **`ethernet`**: filtering on nmcli's
  type word puts eight veth pairs in the list;
- every veth **also exposes the `Device.Wired` D-Bus interface** (measured: 8
  objects carry both `Device.Veth` and `Device.Wired`), so filtering on the
  presence of that interface is wrong in exactly the same way.

The `DeviceType` property separates them: veth is 20, bridge is 13, a real
ethernet port is 1. This box has **no** ethernet device at all, so the whole
wired section is correctly absent.

### VPN: what NM owns is a toggle, what it does not is read-only

Profiles of type `vpn` or `wireguard` get a real on/off row. An active `tun`
device gets a **read-only** row instead: `tailscale0` here, and openvpn's `tun0`
when an HTB box is up. NetworkManager auto-generates a `tun` profile for a device
somebody else created, so it shows up in the list, but deactivating it from here
would fight whatever actually owns it.

### An SSID is 32 arbitrary octets, not a string

It is not required to be UTF-8, and this box carries live proof that the escape
hatch gets used: two saved profiles named `/6F/77/65/6E` and `x6Fx77x65x6E`. So
rows are **keyed by the raw bytes** and the decode is lenient and never raises;
keying on the display form would merge two networks that both decode to
replacement characters and offer one's password to the other. The SSID sent in a
new profile is likewise the raw octets, not the decoded string re-encoded.

A new profile's `key-mgmt` is `wpa-psk` wherever the access point accepts a WPA2
key, including one that offers WPA3 beside it: NetworkManager documents `wpa-psk`
as WPA2 and WPA3, and `sae` as WPA3 only. `sae` is sent only when nothing else is
offered. An encrypted open network (OWE) has no password but still needs
`key-mgmt` set, to `owe`.

⚠ **One row per SSID, strongest BSS wins.** Not cosmetic: a dual-band router
publishes one AP object per band, so `32Bytes` appears twice here with nothing to
tell the rows apart, and any mesh shows it once per repeater.

### ⚠ `LastScan` is `CLOCK_BOOTTIME`, and `GLib.get_monotonic_time()` is not

NM stamps `LastScan` on `CLOCK_BOOTTIME`, which keeps counting across suspend.
`CLOCK_MONOTONIC` does not. Measured on this laptop right after a resume:

    LastScan (BOOTTIME)  904865097
    CLOCK_BOOTTIME       904890608   <- 25 s ago, correct
    CLOCK_MONOTONIC      322709482   <- 582 s adrift

so with the wrong clock every scan looks ten minutes in the future and the footer
claims a scan is in flight forever. Same suspend-versus-wall-clock shape as the
vault-agent renewal trap.

### ⚠ Rows are reconciled in place; rebuilding the list destroys a password

The panel refreshes on a 2 s tick *and* on every NetworkManager signal. Emptying
the list box and rebuilding it (the obvious implementation) would destroy an
open password field and its contents while somebody was typing into it, and drop
keyboard focus and the hover highlight several times a minute. Widgets are
created once per SSID and only reordered.

For the same reason **the open row survives its network dropping out of a scan**:
a weak AP comes and goes between scans, and without that the row you are typing
into vanishes mid-word.

Hiding the panel is the exception: it clears a typed password and turns the
reveal toggle back off, since the rows live as long as the server does.

### One click connects; it does not merely open the row

Expanding first would put a second click in front of the only thing anyone opens
this panel to do. So a row opens only when it has something to **ask** (a
password) or something to **show** (you are already on this network, here is
Disconnect). A saved profile or an open network joins on the one click.

Forget therefore needs another route, and that is **right-click**, which always
opens the row whatever its state.

`Disconnect` calls `Device.Disconnect`, not `DeactivateConnection`, because it
also stops the device autoconnecting straight back to what you just left, which
is the whole point of pressing it. `Forget` deletes **every** profile for the
SSID, not the first match: this box has `FoodArt-5GHz` and `FoodArt-5GHz 1`, and
deleting one would leave the other to autoconnect, so the network would look
forgotten and then come back.

802.1X is handed to `nm-connection-editor` rather than approximated. It needs an
identity, a method and sometimes a certificate: a form, not a password box.

### The signal indicator is drawn, not set in a font

⚠ **It started as the bar's font ramp and that was wrong**, which was settled by
rendering both rather than by argument. The four `md-wifi_strength_*` glyphs are
one cone with a lens cut out of the top, and the only thing that changes between
levels is how high the fill reaches inside it. Measured off the real panel, at
the size it actually draws:

| | level 1 | level 2 | level 3 | adjacent step |
|---|---|---|---|---|
| font glyphs | 64 px ink | 75 px | 92 px | **11 / 17 px** |
| drawn arcs | 16 px ink | 36 px | 66 px | **44 / 82 px** |

Four times the separation, and (the part the numbers understate) the arcs
change a **countable** feature. Windows 11, macOS and GNOME all draw the *unlit*
part of the ramp as a dim ghost, so the reader sees four slots and counts how
many are filled, instead of judging how full one cone is. That is why a pixel
diff is a poor proxy here: `md-signal_cellular` scores *worst* of the three font
families on adjacent-step pixels (3 px) while being the easiest of them to read,
because it is bars.

Growing the glyph was measured and does not help: the step stays ~20-23% of the
ink at **every** size, because it is a property of the shapes.

⚠ **The bar still uses the font ramp, deliberately.** waybar cannot draw, and the
two surfaces answer different questions: the bar shows *one* network, where
"roughly how strong" is all a glyph needs to say, while a list exists to be
compared down. What must stay shared is the **buckets**, not the glyphs:
`signal_level()` divides 0-100 into four exactly as `config/waybar/config` does,
so a network the bar calls three-quarters strong is three-quarters strong here.

### Sections, and a rescan you can ask for

Two patterns taken from the platforms this is modeled on:

- **macOS splits the list.** The network you are on sits at the top with no
  heading, then `KNOWN NETWORKS`, then `OTHER NETWORKS`. In a cafe the list is
  twenty entries of which one is yours, and a flat list sorted by signal buries
  it. A heading is hidden when its group is empty, since an empty `OTHER NETWORKS`
  above nothing reads as a failure to load.
- **Windows 11 shipped a refresh button** on its network list, and the footer
  count here is that button. The list is a snapshot, so a network that starts
  advertising ten seconds after you opened the panel is invisible until the next
  automatic scan, and nothing distinguishes "not there" from "not scanned yet".
  Rescanning is idempotent and NM rate-limits it, so the worst a determined
  clicker achieves is nothing. It goes insensitive while a scan is already in
  flight or the radio is off.

Rows also carry a **spinner** while an action is in flight, rather than only the
word "Connecting": all three desktops show motion on the row you acted on, and
it is the difference between "it heard me" and "did that work?".

### Sound: two tools, and they must not be mixed

The sink **list** and which one is default come from `pw-dump` (JSON, so no
output parsing); the **volume** and **mute** come from `wpctl`. That split is not
tidiness. Measured on this box with the speaker at 41% and muted:

| source | reports |
|---|---|
| `pw-dump` node 98 | `channelVolumes [1.0, 1.0]`, `mute false` |
| `wpctl get-volume 98` | `0.41 [MUTED]` |

because WirePlumber applies volume on the **device route** rather than the node,
and `pw-dump` reports the node. Reading volume from `pw-dump` would pin the
slider at 100% on a muted machine. `wpctl`'s get and set agree with each other,
whatever internal scale it uses, so it owns the number.

⚠ **`pactl` is not installed here**: this box has WirePlumber's tools only, no
PulseAudio client utilities, so nothing may reach for it.

⚠ **`pw-dump` ships in `pipewire-bin`, which is a separate package from
`wireplumber`** (that one only carries `wpctl`). It is declared in
`swayPackages` for that reason: without it the device list silently comes up
empty and the whole Sound section hides itself, with nothing on screen or in a
log to say why.

Device labels come from `node.nick` (`Speaker`, `HDMI / DisplayPort 1 Output`),
not `node.description`, which prefixes all four with the same 46 characters of
controller name.

Neither read happens on the refresh tick: `pw-dump` is 66 ms and `wpctl
get-volume` is 26 ms, and either would be a visible hitch on a panel that is
also being scrubbed. Both are async, and the sink list is read on open rather
than on a timer; a dock arriving mid-panel is rare enough to cost a reopen.

### ⚠ The slider interlock, which is what made waybar's sliders unusable

waybar's `ASlider::update()` calls `set_value()` on the very widget you are
holding, with no drag interlock: `backlight/slider` re-asserts on its poll
interval so the handle is yanked back about once a second, and
`pulseaudio/slider` is driven by PulseAudio events, so every write your own drag
causes fires an event that re-sets the handle. `src/ASlider.cpp` is unchanged
since 2024-02-15 and there is no config lever (upstream #3249, #4089). That is
why this desktop has never used the in-bar sliders, and `SliderRow._scrubbing`
is the interlock they lack: an outside update is dropped while the pointer is
down.

⚠ **A wheel or touchpad scrub emits no button events**, so a press/release-only
interlock would never engage for it; the scroll handler brackets that case too.

> [!CAUTION]
> **A scroll has no release event, so the scroll handler cannot be `_grab`
> itself, and for a while it was.** `_grab` only ever *sets* `_scrubbing`;
> `_release` is what clears it, and no button-release ever follows a wheel tick.
> So a single scroll over the scale latched the interlock True for the life of
> the panel: GTK went on driving the handle, so the slider moved and looked
> perfectly healthy, while `update()` returned early on every poll and **the
> percentage beside it froze at whatever it last read**. It stayed frozen until
> some unrelated press/release pair happened to clear the flag.
>
> That is the entire visible symptom of "the percentages aren't adjusting", and
> it is invisible in a code read, because the broken line
> (`connect("scroll-event", self._grab)`) is indistinguishable from the working
> one next to it. `_scroll` now engages the interlock and arms a
> `SCRUB_SETTLE_MS` (400 ms) timer to end it; `_grab` and `_release` both cancel
> a pending timer, so a scroll immediately followed by a drag cannot have its
> timer fire mid-drag and re-open the interlock the press just closed.
>
> ⚠ **Do not diagnose this from the bar or from `wpctl` alone.** A dead sink
> produces the same complaint from the other end (see the note below), and the
> two are easy to confuse because both leave a slider that moves and a number
> that does not.

> [!NOTE]
> **"The percentage is not adjusting" has a second, unrelated cause that is not
> a bug in this panel: no real audio sink.** When WirePlumber has the card on
> profile `off`, PipeWire substitutes `auto_null`, a sink named *Dummy Output*
> that **accepts `wpctl set-volume` and silently ignores it**, so the write
> succeeds, the readback never moves, and the panel faithfully reports a number
> that cannot change. Seen on this box 2026-09-10: the only sink was *Dummy
> Output*, and `pw-dump` offered just two profiles, `off` and `pro-audio`, with
> no analog stereo among them, while `/proc/asound/card0/` listed eight PCM
> devices and `firmware-sof-signed` was installed, i.e. ALSA was fine the whole
> time and only WirePlumber's enumeration was wrong.
> `systemctl --user restart wireplumber` re-probed the card and brought back
> four real sinks plus the proper HiFi profiles.
>
> The quick discriminator, before touching any code: run
> `wpctl status`. If the only sink is *Dummy Output*, the panel is not the
> problem. Cross-check by moving **brightness** instead: it writes sysfs and is
> independent of audio, so if the DISPLAY percentage tracks and SOUND does not,
> the fault is below the panel.

> [!CAUTION]
> **The interlock suppresses `update()`, so the NUMBER has to be painted from
> `_on_value`, not left to the poll.** With the label written only in `update()`
> it was frozen for the entire length of a drag (the interlock blocks it, by
> design, and the 1s poll is the only other thing that writes it), so the handle
> moved under the cursor while the percentage sat still and then jumped once you
> let go. A slider whose number does not move while you drag it reads as a stuck
> slider, and was reported as one. `_on_value` writes the label directly: that
> value is the user's own input, not the outside write the interlock exists to
> keep out. Both rows share `_fmt` so the live text and the polled text cannot
> drift apart.

> [!CAUTION]
> **A muted sink still shows its level.** The sound row used to render the word
> *Muted* in place of the percentage, which meant that on a muted machine the
> number could never change at all: drag the handle, watch the sink genuinely
> move (measured 0.41 → 0.65), and read the same word throughout. That is
> indistinguishable from a broken slider, and it is the second thing behind "the
> percentages aren't adjusting": the mute state was never the part in doubt.
> Mute is carried by the glyph, as it is on Windows, macOS and GNOME, and
> `label.levelvalue.muted` dims the number so the level still reads as inactive.

Writes stay off the main loop for a measured reason: `wpctl set-volume` forks in
~27 ms, and a `GtkScale` emits `value-changed` on every pixel of a drag, so
calling it synchronously blocked the loop over half the time and the slider
lagged the cursor by seconds. `AsyncCommand` keeps one process in flight and
**replaces** a queued request of the same kind, so a fast drag collapses to the
value you finished on rather than replaying every value you passed through.
Volume, mute and output switching are separate kinds, so a mute clicked right
after a drag is not dropped, and each `wpctl` runs under `timeout` so one that
hangs cannot block the rest. Brightness
writes sysfs directly (~0.1 ms against `brightnessctl`'s ~16 ms fork);
`brightnessctl` stays the fallback where logind's udev grant is absent.

⚠ **The brightness floor is written in three places**: `FLOOR` in
`config/sway/sway-brightness`, `BRIGHTNESS_MIN` here, and
`widget-config.backlight.min` in `config/swaync/config.json`. Change them
together. A floor rather than 0 because a fully dark panel is indistinguishable
from the laptop being off, with no on-screen way back.

### Both panels fade, on swaync's numbers

180 ms, ease-out, via a `Gtk.Revealer` crossfade around the panel box. The
calendar and this panel share the code (`LayerPanel` in
`panels/layer_shell.py`). None of those are new decisions;
`config/sway/swaync-cc-fade.patch` already settled them for swaync, and two
panels on one desktop appearing at different speeds reads as one of them being
broken. That patch's reasoning carries over unchanged: this fires every time the
panel opens, and 400 ms of fade on something you opened *in order to click* reads
as lag rather than polish.

⚠ **A revealer, not `set_opacity`.** Window opacity is an X11 facility and does
nothing to a Wayland surface. The revealer also honors `gtk-enable-animations`
for free, which is the accessibility setting the swaync patch went out of its way
to respect.

⚠ **The window stays mapped for the length of the fade-out, so `get_visible()`
cannot answer "is the panel open?"**: a toggle pressed mid-fade would compute
"it is open, so close it" and the click would appear to do nothing. `is_open()`
tests `_closing` as well, and a toggle during a fade-out re-opens. This is the
same guard the swaync patch carries, for the same reason; it is a borrowed
lesson, not a new one.

> [!CAUTION]
> **Inserting the revealer silently broke click-outside-to-dismiss, and it
> presented as a slider bug.** `Gtk.Revealer.get_has_window()` is **True** (it
> owns a `GdkWindow`, unlike the `Gtk.Box` it wraps), so once the panel box sat
> inside it, `self.panel.get_allocation()` began reporting coordinates relative
> to the *revealer's* window rather than the toplevel's, while the events
> reaching `_on_button_press` stayed in the toplevel's. Measured on the live
> panel: a press arrived at `(1859, 197)` against `panel=(0, 0 380x371)`. The
> **size was right and the origin was not**, which is exactly why this did not
> look like a hit-test bug: the panel was plainly at the top right of the
> screen while its allocation claimed the top left, so every click on it tested
> as *outside* and dismissed it.
>
> It read as "the sliders don't work and clicking them closes the menu" because
> the widgets that consume their own button press (buttons, rows, the switch)
> never reach that handler and went on working normally. Only the parts that
> fall through to the toplevel (the scale's surroundings, the value labels, the
> panel padding) showed it, and those are concentrated in the sound and
> brightness rows.
>
> The fix is `self.panel.translate_coordinates(self, 0, 0)`, which yields the
> panel's origin in the toplevel's space no matter what sits between them. After
> it, the same handler logs `panel=(1530, 0 380x510)`, the panel's real
> position. ⚠ **PyGObject returns a 2-tuple from that call, or `None`**, not the
> `(ok, x, y)` triple the C out-params suggest; unpacking three raises inside the
> handler, and a handler that raises returns `None`, i.e. "propagate", so the
> panel then dismisses on *nothing at all* and looks fixed while being broken in
> the opposite direction.
>
> The rule is not "use the allocation" or "use translate_coordinates"; it is
> **both sides of the comparison must be in one coordinate space**, and inserting
> any windowed widget (a `Gtk.Revealer`, a `Gtk.ScrolledWindow`, a
> `Gtk.EventBox`) above the panel changes which space its allocation is in.

⚠ **The revealer also clips to its own window, which cut off the CSS drop
shadow.** `SHADOW_MARGIN` keeps enough room inside it: at 48 the edge of the 36px
blur still showed as a line. At 72 the calendar differs from one without a
revealer by at most 4 of 255 levels, at the shadow's lower edge.

### The control center's wifi button opens this, not the editor

`config/swaync/config.json`'s buttons-grid had a wifi glyph wired to
`nm-connection-editor`, so the one button in the control center wearing a wifi
icon could not join a network. It opens the picker now. The editor is still
reachable from the picker's own *Settings* footer and from a right-click on the
bar's network glyph.

### Bluetooth, with the service off by default

`bluetooth.service` is **disabled on this box, on purpose**: the radio stays off
for battery unless something is using it. So `bluetoothd` is usually not
running, `org.bluez` is not on the bus, and `blueman-manager` (which cannot start
the daemon) had nothing to show. The swaync Bluetooth button used to open it;
both that button and the wifi one now open this panel.

The Bluetooth switch controls the **service**, not just the adapter:

- **On** calls systemd's `StartUnit` over D-Bus with interactive authorization,
  so the session's polkit agent (mate-polkit) asks for the password
  (`manage-units` is `auth_admin_keep`, so it is remembered for a few minutes).
  The daemon's arrival is tracked by watching the `org.bluez` bus name, not by
  asking systemd. With `AutoEnable` at its default the adapter powers itself on.
- **Off** sets the adapter's `Powered` to false first, which needs no password
  and is the part that actually saves battery, then calls `StopUnit` (prompts).
  Cancel that prompt and the radio is still off.

A polkit rule granting start/stop silently was considered and turned down.

⚠ **The panel hides for the password prompt and reopens after it.** Its surface
covers the whole usable area on the OVERLAY layer (that is what makes a click
outside dismiss it), so it sits above the polkit dialog and would swallow every
click aimed at the dialog.

Devices: paired ones sit directly under the header, connected first, with battery
from `org.bluez.Battery1` where the device reports it. Discovery runs **only
while the panel is open and the adapter is powered**, and its results go in a
capped "NEARBY DEVICES" scroller. Devices with no advertised `Name` are left
out, because they are nearly all BLE beacons and neighbors' phones. One click
connects a paired device, or pairs a new one (pair, then `Trusted`, then
connect: an untrusted device has every incoming connection put to the agent).
Right-click opens the row for Forget (`Adapter1.RemoveDevice`). PIN and passkey
prompts are **blueman-applet's** job: it is BlueZ's agent here, the role
nm-applet plays for wifi.

The bar shows a Bluetooth glyph in the transient indicators pill **only while
the radio is on**: the rune when powered, the rune with dots once a device is
connected (the tooltip lists them, with battery where reported). With the
service stopped there is no controller, the empty formats hide the module, and
it takes no space. Left-click opens this panel, middle opens swaync, right
opens `blueman-manager`.

### ⚠ The bar's tooltip draws over the panel, and that is an accepted trade

Clicking leaves the pointer on the network glyph, so waybar's tooltip
appears, and a GTK tooltip is its own surface, not confined to the bar's height,
so it lands over the panel's top-right and covers the Wi-Fi switch until the
pointer moves. This is the same artifact recorded for `custom/notification` in
*Where it sits, and what CSS can and cannot do to it*, where the fix was
`"tooltip": false` on the module that opens the panel.

It is **deliberately not applied here.** The tooltip is the only hover readout of
the ESSID, IP, dBm and frequency, and "the bar shows almost no numbers, they are
a hover away" is the design. The overlap is transient: it clears the moment you
move toward the panel. If it ever stops being worth it, the fix is one line on
`network` in `config/waybar/config`.

### Where the pieces live

- `config/sway/sway-controlcenter` and `config/sway/sway-calendar` only decide
  whether they are a click or the server. The rest is the `config/sway/panels`
  package:

  | Module | Holds |
  |---|---|
  | `server.py` | the lock, the pidfile and the click; standard library only |
  | `layer_shell.py` | the surface, fade, dismissal and respawn both panels share |
  | `backend.py` | NetworkManager, BlueZ, audio and backlight; no GTK |
  | `controlcenter_ui.py`, `calendar_ui.py` | the two windows |

  Only the two scripts are linked into `~/.local/bin`. Each puts the directory of
  its *resolved* path on `sys.path`, which is how a linked script finds the
  package. A packaged install keeps it in a read-only directory with no
  `__pycache__`; that costs a click a few ms.
- Resident server, started hidden from `exec_always` in `config/sway/config`.
  `--server` takes a lock on its pidfile and declines to become a second instance,
  which is what makes it safe under `swaymsg reload`. ⚠ No `pgrep` guard, for the
  same self-match reason as `sway-calendar`: `pgrep -f sway-controlcenter` matches the
  `sh -c` running the line.
- ⚠ `--anchor` **must match where the network glyph is** in
  `config/waybar/config`, because the server owns the geometry; the click path
  only delivers a signal. `network` is in `group/status` in `modules-right`, so
  `--anchor right`.
- `layer_effects` for the `sway-controlcenter` namespace lives in `config/sway/sway-fx`
  and is `shadows disable`, for the reason `sway-calendar` is: the surface spans
  the whole usable area (so a click outside can dismiss it), so a compositor
  shadow draws a full-width band under the bar rather than anything around the
  panel. The rounding and the shadow both come from CSS in `controlcenter_ui.py`.
- `SWAY_CC_DEBUG=1` traces the events a screenshot cannot show: a panel
  that hid itself and one that never mapped look identical.

## Brightness has a floor, and lies about it

**The screen can never be driven fully black**, and "all the way down" reads as
`0%` anyway, the same contract Android and GNOME offer. A dark panel is
indistinguishable from a laptop that is off, and the only way back is a key you
cannot see to find.

The hardware range is `5%..100%`; the user-facing range is `0..100` mapped onto
it:

```
real = 5 + user × 95 / 100          user = (real − 5) × 100 / 95
```

so user `0` is a real `5%`: dim but visibly lit. Both paths implement it:

| Path | Floor | Shows |
|---|---|---|
| `XF86MonBrightness{Up,Down}` → `sway-brightness` | yes | swayosd OSD, user scale |
| `sway-controlcenter` slider | yes (`BRIGHTNESS_MIN`) | user scale |
| swaync panel slider | yes (`min`) | user scale; see below |

> The floor is written in **three** places: `FLOOR` in `config/sway/sway-brightness`,
> `BRIGHTNESS_MIN` in `config/sway/panels/backend.py`, and `widget-config.backlight.min` in
> `config/swaync/config.json`. **Change one and you must change all three**, or
> the keys and the sliders will disagree about where the bottom is.

Two implementation notes worth keeping:

- **The user value is remembered in a state file, never re-derived per press.**
  This is not an optimization; deriving it caused a real bug where **brightness
  could not be taken below 91% at all**. The two scales are integer maths and
  are not mutual inverses, so they have fixed points:

  ```
  user 90 -> real 91      (5 + round(90 × 95 / 100))
  real 91 -> user 91      (round((91 − 5) × 100 / 95))
  ```

  Pressing "down" at real 91 snapped 91→90, wrote real 91, and read back 91,
  forever, with no error. `$XDG_RUNTIME_DIR/sway-brightness.state` holds
  `<user> <real>`; the recorded real is an integrity check, so if anything else
  moves the backlight (the quickpanel, a lid event) the stale user value is
  discarded and re-derived. A corrupt file is ignored.

  Steps also snap to the `STEP` grid, and a final guard forces the value to move
  at least one percent per press, so a coarse device can never produce a dead
  key.
- **swayosd is not asked to set the brightness**, only to display it.
  `sway-brightness` owns the floor and the user scale; swayosd draws the bar.
  See *swayosd is a local build* below: trixie's 0.1.0 could not draw a bar at
  an arbitrary value at all, which is why this used to be a numeric OSD.
- **`STEP` is a function of how fast a press completes, not a taste setting.**
  `repeat_rate 40` fires a press every 25ms while the key is held, and sway
  `exec`s each independently, so a press costing more than 25ms overlaps the
  next and they race on the state file. Measured, this used to cost **~80ms**:

  | | per press | effect of holding the key |
  |---|---|---|
  | `brightnessctl -m` read ×2 | 33.8ms | |
  | `brightnessctl set` | 18.5ms | |
  | `--help` capability probe | 11.0ms | |
  | `awk` fraction | 9.3ms | |
  | **before** | **~80ms** | ~12 eff. presses/s → 62%/s at STEP 5 |
  | **after** | **19.4ms** | 40 presses/s → 80%/s at STEP 2 |

  The reads and the write now go straight to sysfs (`read` builtin / `printf >`,
  fork-free, ~0.1ms), mirroring what `sway-controlcenter` does. **Lowering
  the per-press cost without lowering `STEP` makes the key worse, not better**:
  at 14ms and STEP 5 a held key crosses the whole range in half a second. The
  two numbers move together.
- **Do not reintroduce a `--help` capability probe.** Trying the modern call and
  falling back on its exit code is one spawn instead of two, and self-heals
  across an upgrade instead of caching an answer that outlives the binary it
  described. Unknown options are a hard error in both argument parsers:
  `swayosd 0.1.0` (GLib) exits 1, `0.3.2` (clap) exits 0.

### swaync's backlight widget gives the floor *and* the false zero, for free

This module briefly shipped without the widget, on the belief that swaync writes
raw sysfs with no minimum and exposes no `min` option. **That was wrong**:
`min` is in the 0.11.0 schema and in the shipped Vala:

```vala
int min = int.max (0, get_prop<int> (config, "min"));
slider.set_range (min, 100);      // src/controlCenter/widgets/backlight/backlight.vala
```

The part that isn't obvious is that this buys the *whole* contract, not just a
clamp. `min` moves the GtkAdjustment's **lower bound**, and GtkScale places its
handle at `(value − lower) / (upper − lower)`, so the track itself becomes the
user scale. Hard left is real `5%`, hard right is `100%`, linear between:
algebraically the same map as `real = 5 + user × 95 / 100`. No fork, no build.

Measured rather than assumed: force the hardware under the floor and screenshot
the panel:

```sh
brightnessctl -q set 3% && swaync-client -op && sleep 1.2 && grim /tmp/t.png
swaync-client -cp && brightnessctl -q set 100%
```

The handle clamps to `lower` and lands at **x=1501**, the exact pixel where the
volume slider (range `0..100`) sits at `0`.

The one thing left un-remapped is the **drag tooltip**, which prints the real
percent (`5..100`). Nothing else shows a number; the widget calls
`set_draw_value(false)`.

> ⚠ **Do not reach for a newer swaync for that tooltip.** Upstream `main` is
> identical here apart from the GTK4 port (`append` vs `pack_start`): same
> `min`, same raw write, same real-percent tooltip. Fixing one tooltip means
> forking Vala and carrying a build. Verified by diffing the 0.11.0 source
> (`apt-get source sway-notification-center`) against upstream `main`.

## ⚠ Local builds carry patches — read this before upgrading anything

Three packages on this box are **local builds installed to `/usr/local/bin`,
shadowing the Debian package**, and they carry patches that live in this repo.
An `apt upgrade` does not touch `/usr/local`, so it will not silently revert
them, but rebuilding from a new upstream release will, unless the patches are
re-applied.

| Patch | Applies to | What it adds |
|---|---|---|
| `config/sway/swayosd-fade.patch` | SwayOSD v0.3.2 | fade in/out for the OSD overlay |
| `config/sway/swaync-system-stats.patch` | swaync 0.11.0 | the `system-stats` widget (cpu / memory / temperature / **battery**) |
| `config/sway/swaync-cc-fade.patch` | swaync 0.11.0 | fade in/out for the control center |
| `config/sway/swaync-cc-per-output.patch` | swaync 0.11.0 | new `layer-shell-cover-other-outputs` option so the panel doesn't spawn click-catcher blank windows on OTHER outputs (keeps waybar on those outputs clickable) |
| `config/sway/waybar-onclick-output.patch` | waybar 0.16.0 | threads `WAYBAR_OUTPUT_NAME` into `on-click`/`on-scroll`/`on-update` env, so `sway-bar-click` can route a click to the bar's own output |
| `config/sway/xdg-desktop-portal-luminous-input-only-layout.patch` | xdg-desktop-portal-luminous 0.1.22 | a session that only sends input gets the whole layout, with no monitor picker |

luminous is the exception: it has no Debian package and lives in
`~/.local/libexec`, started by a systemd user unit that is not in this repo.

All six were verified to apply cleanly to a pristine upstream tree, and the
three swaync patches touch disjoint files so their order does not matter.

**Where the stock packages still matter:** all three Debian packages stay
installed. They supply `/etc/xdg/swaync/*` and `/etc/xdg/waybar/`, the D-Bus
service files and the systemd units, and they are the fallback if
`/usr/local/bin` is ever cleared.

> [!NOTE]
> **There is a sixth local build, not in this table:** SwayFX, in
> `/opt/swayfx`, as an additional GDM session. It is a fork of sway rather than
> a patched package, and its own patches are listed in *SwayFX — the effects
> build* below.

### Rebuilding

```bash
scripts/sway/build.sh swaync        # or waybar, xdg-desktop-portal-luminous
~/projects/sway-migration/staged/swaync-0.11.0/install.sh          # lists what it would replace
sudo ~/projects/sway-migration/staged/swaync-0.11.0/install.sh --apply
```

`build.sh` builds a pinned upstream commit in a `debian:trixie` container and
stages the result; it never installs. It applies every
`config/sway/<component>-*.patch` and stops if one does not apply. It then looks
for a string from each patch in the finished binary and stops if one is absent.
That check is there because a swaync rebuilt by hand for the per-output patch
left out `system-stats` and the fade, and nothing said so: swaync skips a
widget it does not know, and a missing fade is easy not to notice. A new patch
file needs an entry in the component's `markers` list, or the build refuses to
start compiling.

`BUILDINFO` in the staged directory records the source commit, the sha256 of
each patch and the version of every package in the build image. `install.sh`
refuses a tree that differs from `SHA256SUMS` and `SYMLINKS`, including files
listed in neither. It copies what it replaces to `/var/backups/sway-stack/` and
prints the command that undoes the install before it changes anything. That
command also removes the files the install added, and needs root too. For
luminous run both without `sudo`: it installs into your home directory and backs
up to `~/.local/state/sway-stack/`.

Restart the program (or log in again) to use the new build. For waybar that is
`systemctl --user restart waybar.service`: `swaymsg reload` only makes the
running process read its config again, so the old binary stays.

Not in `build.sh` yet:

```bash
# swayosd — Rust + meson, needs sassc + libgtk4-layer-shell-dev
curl -sfLO https://github.com/ErikReider/SwayOSD/archive/refs/tags/v0.3.2.tar.gz
tar xzf v0.3.2.tar.gz && cd SwayOSD-0.3.2
patch -p1 < <dotfiles>/config/sway/swayosd-fade.patch
meson setup build --prefix=/usr/local --buildtype=release && ninja -C build
sudo install -m0755 build/src/swayosd-{server,client} /usr/local/bin/
```

> [!WARNING]
> **Install to `/usr/local/bin`, never `~/.local/bin`.** sway's PATH is
> `/opt/sway-next/bin:~/.cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin`
> (GDM starts sway without a login shell, so `~/.local/bin` is absent). A binary
> installed there is invisible to every `exec_always` and every keybinding, and
> the failure is silent. This was hit for real: a `~/.local` swayosd install
> left a **0.1.0 client talking to a 0.3.2 server**, which exits 0 and draws
> nothing, so both the volume and brightness OSDs went dead with no error.
> Verify with
> `env PATH="$(tr '\0' '\n' </proc/$(pgrep -x sway)/environ | grep ^PATH= | cut -d= -f2-)" command -v <binary>`.

### swayosd is a local build (v0.3.2 vs trixie's 0.1.0)

Trixie ships **0.1.0**, which cannot draw a progress bar at an arbitrary value:
`--custom-progress` arrived in **0.2.1** and `min_brightness` in **0.3.0**. That
is why the brightness OSD used to be a bare number. `sway-brightness` calls
`--custom-progress` / `--custom-progress-text` / `--custom-icon`, all of which
exist in 0.3.2 under exactly those names.

The **fade** is a patch because upstream has none at all: `run_timeout` is a bare
`window.show()` / `window.hide()`, with no opacity or transition anywhere in the
widget. The patch animates window opacity on a frame-clock tick callback and
cancels any in-flight fade so a repeat press cannot strobe the pill. Verified by
differential: unpatched renders **2** distinct opacity levels, patched renders
**4** in a monotonic ramp.

> [!NOTE]
> `min_brightness` in 0.3.x is **not** used. swayosd never sets the brightness
> here, so it would be inert config. The floor lives in `sway-brightness`.

### swaync is a local build (0.11.0 + three patches)

To see which patches an installed binary carries (all three strings should
appear, the stock build has none):

```bash
strings /usr/local/bin/swaync | grep -oE 'system-stats|cc_is_open|layer-shell-cover-other-outputs' | sort | uniq -c
```

**`system-stats`** is the cpu/memory/temperature readout that used to be waybar's
`group/system` drawer. It exists because swaync 0.11 has no widget that can show
a *changing* value: `label` takes a static `text` and there is no
exec-and-refresh anywhere in the widget set. Three things it deliberately gets
right:

- **Polling is bound to `on_cc_visibility_change`**, so a closed panel costs
  nothing. Same contract the backlight widget uses for its sysfs monitor.
- **CPU is a delta between two `/proc/stat` samples.** A single read reports the
  cumulative average since boot, which barely moves and looks frozen.
- **Memory uses `MemAvailable`, not `MemFree`.** Free excludes reclaimable page
  cache, so it reports a machine with a warm cache as nearly full.

It reuses the stable `/sys/devices/platform/coretemp.0/hwmon` path rather than
`/sys/class/hwmon`, for the reason recorded in `config/waybar/config`.

> [!WARNING]
> **Vala has no `\U` escape** (only `\u`, four hex digits) and every Nerd Font
> icon here is in Plane 15, above the BMP, so `"\U000F0EE0"` is a *compile
> error*, not a silent fallback. The glyphs are built from codepoints via a
> `glyph(unichar)` helper, which also keeps the patch file free of raw Plane-15
> bytes that a re-encoding could eat.

**The control-center fade** reuses swaync's own `Animation` class (frame-clock
driven, has easing, and no-ops when `gtk-enable-animations` is off, so it honors
the accessibility setting for free). 180ms of `ease_out_cubic` rather than the
400ms `ANIMATION_DURATION`: this fires every time the panel opens, and 400ms
reads as lag on something you opened to click. Two non-obvious hazards:

- **`Animation.start()` no-ops when the widget is not mapped**, jumping straight
  to the end value, so starting the fade in the same turn as `set_visible(true)`
  produces no fade at all on the open path. It is deferred to an idle.
- **A closing window is still mapped**, so `visible` cannot answer "is the panel
  open?". Left alone, a toggle pressed mid-fade computes "it is open, so close
  it" and the panel refuses to reopen until the fade lands. `cc_is_open()`
  accounts for the closing state, and `on_visibility_change` uses it, which is
  also what stops `system-stats` polling at the right moment.

Verified by differential against the stock Debian binary: stock renders **2**
distinct opacity levels, patched renders **6** in and **5** out.

**Per-output cover-screen** (`layer-shell-cover-other-outputs`) exists because
`layer-shell-cover-screen: true` was doing *two* things at once. On the panel's
own output it full-bleeds a transparent ControlCenter surface so a click
anywhere outside the visible panel dismisses (the intent everyone actually
wants). On every OTHER output it also spawns a `BlankWindow` layer-shell
surface (measured on the 3-output dock: `1920x1200 @0,0` on eDP-1 +
`2560x1440 @0,0` on HDMI-A-1 while the panel rendered only on DVI-I-1), and
those blanks sit on top of the other outputs' waybars. First tap on any bar
on a screen that is not the panel's gets eaten to dismiss swaync instead of
firing the on-click. The waybar patch (`sway-bar-click`, above) never runs
because its on-click never gets invoked.

swaync 0.11 has no upstream toggle between "full-bleed on this output only"
and "full-bleed on every output"; the two are collapsed into
`layer-shell-cover-screen`, and there is no monitor-selectivity anywhere in
the source. The patch adds a new `layer-shell-cover-other-outputs` boolean
(defaults to true = current behavior). When false, `init_blank_windows` skips
creating the per-monitor blanks entirely; `show_blank_windows` then iterates
an empty array and is a no-op. The panel's own output is unaffected (its
full-bleed still comes from `layer-shell-cover-screen`), so click-outside
still dismisses on the panel's own screen. **Trade-off**: click-outside on
the OTHER screens no longer dismisses (there is no surface there to click
into). Escape, the bell button, and interacting on the panel's own screen
still all dismiss.

Four files: `src/configModel/configModel.vala` adds the property (default
true); `src/configSchema.json` declares it; `src/config.json.in` sets the
default; `src/swayncDaemon/swayncDaemon.vala` gates `init_blank_windows` on
it. 37 net added lines; verified compiling + applying cleanly to a pristine
`0.11.0` tree. `layer-shell-cover-other-outputs: false` is set in
`config/swaync/config.json`; the packaged 0.11.0 binary ignores the unknown
key, so the config is safe on either build.

### waybar is a local build (0.16.0 + on-click output routing)

trixie ships 0.12.0. The build exists to close **one gap**: a bar module's
`on-click` handler has no way to know which of the (up to nine, on this dock)
bars it fired on. waybar sets `WAYBAR_OUTPUT_NAME` for a custom module's
`exec`, but not for `on-click`, `on-scroll` or `on-update`. So a click on
eDP-1's bar and a click on DVI-I-1's bar produce identical env.

That gap is what made the calendar and control-center panels open on the
*focused* output rather than the *clicked* one. Hovering a bar moves no focus,
even with focus_follows_mouse on, so the click could not reach the routing
decision. With the env var threaded through, `sway-bar-click` reads it, focuses
that output, and the existing "opens on focused output" behavior does the right
thing.

0.15.0 gained a `forkExec` that takes an output name, so the patch no longer
carries that part. What is left:

- `include/AModule.hpp`, `src/AModule.cpp`: `setBarOutputName()`, and the three
  `forkExec` calls (`on-update`, clicks, scrolls) pass the stored name.
- `src/bar.cpp`: `Bar` sets the name on each module it creates, groups included.
  This is the one place that knows which output it is drawing on.

`setBarOutputName` is a symbol in the finished binary, which is what
`build.sh` checks for. `WAYBAR_OUTPUT_NAME` proves nothing: the stock binary
contains it too.

`config/sway/sway-bar-click` is the userspace half. It reads the env var, does
`swaymsg focus output "$WAYBAR_OUTPUT_NAME"`, and `exec "$@"`. On an unpatched
waybar the variable is unset and it reduces to a plain `exec`; the same config
works either way. Every panel-opening handler in `config/waybar/config`
(calendar, control center, swaync toggle/dismiss, powermenu) and every
workspace-number click goes through it.

`build.sh` turns `auto_features` off and names every feature it wants. With
`auto`, a missing `-dev` package drops a module from the binary and the build
still succeeds.

### xdg-desktop-portal-luminous is a local build (0.1.22 + input-only layout)

luminous serves RemoteDesktop under sway, which is how a Deskflow client moves
the pointer and types here. Most of what the first local build carried is
upstream as of 0.1.22: the `ConnectToEIS` arguments, a connected socket, the EIS
region and keymap, and starting the EIS server without a panic. One patch is left,
for a session that sends input and shares no screen:

- Upstream opens the monitor picker whenever there is more than one output. The
  answer means nothing to such a session, and an unattended client waits on it.
- Upstream sizes the pointer area to the far edge of the layout and adds the
  picked output's offset a second time. Absolute motion then lands in the wrong
  place unless both start at 0,0. The patch uses one region at 0,0 with the
  size of the whole layout.

> [!IMPORTANT]
> **0.1.22 asks before every remote session.** The build it replaces never asked.
> The dialog offers "always allow" only to a program with an app id, which a
> Deskflow started from the host usually lacks, and the unit's
> `ProtectHome=read-only` would stop luminous from saving that answer anyway.
> So allow it by hand, in `~/.config/xdg-desktop-portal-luminous/whitelist.json`:
>
> ```json
> {"remote":["","org.deskflow.deskflow"]}
> ```
>
> The empty string stands for every program without an app id, not only Deskflow.
> luminous reads the file once, at the first permission check, so write it before
> restarting the portal. Invalid JSON brings the prompt back. A program started
> from a terminal can still be asked, when the terminal's transient scope gives
> it another app id.

## SwayFX — the effects build (blur, rounded corners, animations)

In daily use, with the DisplayLink dock.

This is the sixth local build, and unlike the five above it is not a patch:
it is a **fork of sway itself**, in its own prefix, offered as a **third GDM
session**. Plain sway cannot blur or round corners at any setting; that has been
recorded elsewhere in this file as the only thing that would ever justify a
fork. SwayFX **0.6** (2026-08-05) is what made it worth doing, because it added
the other half: `animation_duration_ms` drives open/close, move/resize and
workspace-change animations. Every 0.5.x write-up you will find says SwayFX has
no animations; that stopped being true days before this was built.

| | |
|---|---|
| Prefix | `/opt/swayfx` (self-contained, 30 MB) |
| Session | `/usr/share/wayland-sessions/swayfx.desktop` → `swayfx-session` |
| Sources | `config/sway/swayfx-session`, `config/sway/swayfx.desktop` |
| Staged build | `~/projects/sway-migration/staged/swayfx-0.6.2/` + `install.sh` |
| Versions | SwayFX 0.6.2 + the two commits of #635 (sway 1.12.0 base) · wlroots 0.20.3 · scenefx 0.5 |

**Nothing is replaced.** `/usr/bin/sway` and `/opt/sway-next` are untouched, so
GDM offers three entries and a bad SwayFX session is one logout from recovery.
That is the entire reason this was affordable.

> [!IMPORTANT]
> **Six of trixie's libraries are too old for wlroots 0.20, and all six are
> built into the prefix rather than upgraded.** `PLAN.md` in the sway-migration
> repo rejected 0.20.1 in July on the grounds that it "cannot build here",
> true of a system-dependency build, **false** once wlroots' own `.wrap`
> fallbacks are used. It also under-counted: the note names two, there are six.
>
> | | trixie | wlroots 0.20.3 needs |
> |---|---|---|
> | libdrm | 2.4.124 | 2.4.129 |
> | wayland-server | 1.23.1 | 1.24.0 |
> | wayland-protocols | 1.44 | 1.47 |
> | libdisplay-info | 0.2.0 | 0.2.0 (0.3.0 in 0.20.1; still built here) |
> | pixman | 0.44.0 | 0.46.0 |
> | libxkbcommon | 1.7.0 | 1.8.0 |
>
> Upgrading these system-wide (sid pinning, or a forky dist-upgrade) was
> considered and rejected: libdrm and libwayland are the floor of the whole
> graphics stack, and that is a large permanent change to the host in exchange
> for a session you might log out of. **No apt package is touched.**

> [!CAUTION]
> **DO NOT export `LD_LIBRARY_PATH` in `swayfx-session`.** `sway-next-session`
> does, and copying that line over is the obvious move and a real bug. That
> prefix holds exactly ONE library, with a soname nothing else on the box links,
> so leaking it to children is inert; its own comment says so. `/opt/swayfx`
> holds **twelve**, six of which collide with system sonames (`libdrm.so.2`,
> `libwayland-{client,server,cursor,egl}.so.*`, `libxkbcommon.so.0`,
> `libpixman-1.so.0`). `LD_LIBRARY_PATH` is inherited by everything sway spawns,
> so it would force Firefox, Ghostty and every GTK dialog onto this prefix's
> libwayland and libxkbcommon for the whole session, while Mesa still links the
> system libdrm.
>
> The binaries instead carry an absolute **RUNPATH**, set at build time with
> `LDFLAGS`. Meson preserves it through `ninja install`. Verify:
> `readelf -d /opt/swayfx/bin/sway | grep RUNPATH`.

### Rebuilding

```bash
scripts/sway/build.sh swayfx
~/projects/sway-migration/staged/swayfx-0.6.2/install.sh           # lists what it would replace
sudo ~/projects/sway-migration/staged/swayfx-0.6.2/install.sh --apply
```

Then log out and back in; a running session keeps the old compositor. The
staged tree includes `swayfx-session` and the GDM entry. `install.sh` replaces
files one by one, so libraries of an older version stay behind in
`/opt/swayfx/lib` under their versioned names. Nothing loads them. It also gives
all of `/opt/swayfx` to root, which an undo keeps.

Everything is pinned to a commit in `build.sh`, including the libraries.
wlroots' own `.wrap` files say `revision = HEAD`, so a build that lets meson
fetch them gets whatever upstream has that day.

What the recipe has to get right, if you change it:

- **Subprojects go in the top-level `subprojects/`.** Meson does not look in
  `subprojects/wlroots/subprojects/`. When a dependency of scenefx is missing,
  meson disables scenefx and reports `Subproject "subprojects/scenefx" required
  but not found`; the real reason is a few lines further up.
- **RUNPATH comes from `LDFLAGS`.** See the CAUTION above.
- **The libdrm vendor helpers are disabled one by one.** wlroots asks for
  `auto_features=disabled` on its libdrm fallback and meson ignores it. The
  Intel one then fails to compile with GCC 14.
- **`-Werror` is off.** Sources are pinned but trixie's headers are not: an
  expat security update that deprecated a function broke wayland 1.26.
- **The build type is `debugoptimized`**, so `sway_assert` still aborts, as it
  did in the earlier `debug` builds, and a coredump has symbols.

Patches, both from sway itself and not yet in SwayFX:

| Patch | sway commit | What it fixes |
|---|---|---|
| `swayfx-lock-layer-focus.patch` | `ca71b4c8` | a panel or launcher opened while the screen is locked took the keyboard |
| `swayfx-lock-xwayland-keyboard.patch` | `be975580` | an X11 menu kept the keyboard after the screen locked |

Two patches carried for 0.6 are gone because upstream has the fixes:

- `swayfx-close-anim.patch` (abort when a window's close animation ended without
  a saved buffer, which took the session down when joining a Zoom call) is
  covered by `176cdd69`, pull request #635.
- `swayfx-ws-fade-hotplug.patch` (workspace left fully transparent after the
  dock dropped and came back) is covered by `fe392388` and by the checks in
  `arrange_output` and `workspace_destroy`.

Both were checked in a container with headless outputs. An X11 client that maps
and unmaps a window in a loop aborts stock 0.6 and does not affect this build.
Unplugging an output and creating the one its workspace is assigned to leaves
the window invisible on stock 0.6 and draws it here.

### What the fork actually adds

All of these were validated against the built binary (`sway --validate`, exit 0)
rather than taken from the README:

- `blur enable` + `blur_passes` `blur_radius` `blur_noise` `blur_brightness`
  `blur_contrast` `blur_saturation` `blur_xray`
- `corner_radius`, `smart_corner_radius`
- `shadows` + `shadow_blur_radius` `shadow_color` `shadow_inactive_color`
  `shadow_offset` `shadows_on_csd`
- `default_dim_inactive`, per-window `dim_inactive`, `dim_inactive_colors.*`
- `animation_duration_ms <0-5000>`: **one knob, no easing curve.** Upstream
  recommends 250. Do not go looking for a bezier; there isn't one.
- `layer_effects "<namespace>" { … }`: blur/shadows/corners on panels. Accepts
  `blur`, `blur_xray`, `blur_ignore_transparent`, `shadows`, `corner_radius`
  only; the blur *strength* knobs are global.

Layer namespaces on this box, read out of the installed binaries rather than
guessed: `waybar`, `swaync-control-center`, `swaync-notification-window`,
`launcher` (fuzzel), `wallpaper` (swaybg; do **not** blur that one), and
`sway-calendar`, whose `GLib.set_prgname` call already anticipates exactly this.
swayosd's namespace did not fall out of `strings`; under SwayFX it can simply be
read live, since `swaymsg -t get_outputs` gains a `layer_shell_surfaces` array
that plain sway does not have.

⚠ **Waybar tooltips will not blur.** They are separate GTK surfaces, not part of
the `waybar` layer, so `layer_effects` cannot reach them (upstream Waybar #3450,
unanswered). Keep them opaque: a half-transparent unblurred tooltip reads as
broken in a way a solid one does not. This desktop has already been bitten once
by tooltips-are-their-own-surface, in `custom/notification`.

### Turning the effects on: `config/sway/sway-fx`, not the config

**The FX directives are applied over IPC from an `exec_always`, and putting them
in `config/sway/config` is a mistake that looks correct.** That config is shared
by all three GDM sessions, and plain sway does not skip an unknown command,
as measured against `/opt/sway-next`:

```
[ERROR] Error on line 1 'blur enable': Unknown/invalid command 'blur'
[ERROR] Error(s) loading config!            # exit 1
```

That is a swaynag *"There are errors in your config file"* on every login to the
fallback session, the recovery path, which is the last place to put a banner.
An `include` of a glob matching nothing **is** silent (exit 0, no output), so a
conditional include would work, but nothing populates the directory per-session
without a wrapper and the bare **Sway** entry has none.

`sway-fx` keys on **`sway_original_version`** in `swaymsg -t get_version` (a
field plain sway does not emit) and exits 0 having sent nothing. ⚠ Do **not**
key on `variant`, which is the string `"sway"` on both. The config validates
exit 0 on SwayFX *and* on plain sway 1.11; keep it that way.

`exec_always`, not `exec`: `swaymsg reload` resets runtime effects to whatever
the config says, i.e. none, so re-running on reload is exactly what makes reload
the right way to re-apply after editing. Every value also applies live
(`swaymsg blur_passes 3`), which is how these were chosen.

> [!IMPORTANT]
> **The blur settings are a function of the wallpaper, not of taste.** Glass
> renders what is behind it. The strip under the bar on the wallpaper in place
> 2026-08-08 measures **13/255 mean luminance, 5%**, effectively black, and at
> `blur_brightness 1.0` the pills were nearly invisible. 1.25 lifts them to a
> readable frosted gray.
>
> That is **compensation for a dark backdrop, not the intended look.** Proven by
> temporarily swapping in a colorful wallpaper: at 1.0 the same settings make
> each pill tint to the color behind it, which is the whole point of the
> effect. **If the wallpaper changes, re-judge `blur_brightness`/`blur_saturation`
> first and expect to drop them.**
>
> The waybar pill alpha is the coupled half: it went 0.88 → 0.62, because blur
> is only visible through whatever the alpha leaves transparent. Raising it back
> towards opaque removes the glass *while still paying the GPU cost for it*.
> Change both together or neither.

Two settings deliberately **not** taken: `blur_xray` (it blurs only the
wallpaper, so a bar over a maximized terminal would blur something it is not in
front of; off matches macOS and GNOME) and `default_dim_inactive` (this desktop
hides the focused border, so dimming would become the only focus cue *and* would
dim the terminal you are reading the moment a dialog takes focus).

⚠ **`blur_ignore_transparent` matters most on waybar**: the bar window is fully
transparent between the three pills, and without it the compositor blurs those
gaps too: a faint full-width band where the design calls for three islands.

### ⚠ `blur_brightness` has a hard ceiling of 1.0

**The blur region is a rectangle.** It does not follow a pill's rounded corners,
and `blur_ignore_transparent` does not confine it. At `blur_brightness 1.0` that
costs nothing: the blurred area and its surroundings are the same backdrop, so
the boundary is invisible. Push it above 1.0 and the rectangle lights up: a gray
block with **square corners sitting behind a rounded pill**, which is the
straight-edge-against-a-curve mismatch this desktop has been burned by before.

Luminance of the strip just outside the pill, minus bare wallpaper:

| `blur_brightness` | delta |
|---|---|
| 1.0 | **−2.8** (invisible) |
| 1.1 | +16.3 |
| 1.25 | **+45.0** (a gray block on every pill) |

Isolated by elimination: the halo survives `shadows disable` and
`corner_radius 0`, and disappears only under `blur disable`.

> [!IMPORTANT]
> **That diagnosis was incomplete, and the follow-up matters more.** Brightness
> above 1.0 makes the blur region *lit*, but it does not create it, and on a
> **detailed** wallpaper the region is visible at 1.0 anyway, as blurred
> rectangles beside each pill, because blur shows as loss of detail whether or
> not it is brightened. The original conclusion ("invisible at 1.0") was true
> only of the near-black wallpaper it was measured on.
>
> **What creates the region is the pills' own drop shadows.** The compositor
> blurs every pixel that is not fully transparent, and a soft `0 6px 16px`
> shadow is ~16 px of barely-transparent pixels ringing the pill. Measured
> spill into the gap between the workspace and clock pills:
>
> | pill `box-shadow` | spill |
> |---|---|
> | `0 1px 2px` + `0 6px 16px` | 18 / 28 px |
> | `0 1px 3px` + `0 2px 6px` | 2 / 7 px |
> | **`0 1px 2px` only** | **2 / 0 px** |
> | none at all | 2 / 0 px |
>
> The tight shadow costs nothing over having none, so the pill still reads as
> seated. ⚠ **Never put a soft or wide shadow on a surface the compositor
> blurs.** Reducing `blur_passes`/`blur_radius` does *not* fix it: even at
> 1/1 the spill was still 13-21 px, because the region is set by the shadow's
> extent, not the blur's strength.

This was briefly set to 1.25 to compensate for a near-black wallpaper. **That
trade is not available**: it buys pill definition with a visible rectangle.
Saturation *is* safe to spend: it scales color rather than lifting the region.

> [!NOTE]
> **The wallpaper was the fix, and it was applied.** The old one measured
> **13/255** in the strip under the bar, so the glass had nothing to render at
> `blur_brightness 1.0` and the pills were nearly invisible. It was replaced
> with an ESA galaxy image measuring well above that, and the pills now
> genuinely tint to what is behind them.
>
> ⚠ **Which image is in use is deliberately NOT recorded here**: it changes,
> and four files hard-coding its name and luminance went stale the first time
> it did. `~/Pictures/wallpapers/README.md` is the single place that tracks the
> current choice, the shortlist, and each candidate's measured bar-strip
> luminance.
>
> ⚠ **A wallpaper is therefore a functional choice here, not decoration.**
> `~/Pictures/wallpapers/README.md` carries the candidates with their measured
> bar-strip luminance and the script's criterion. Anything below ~30 puts the
> glass back to invisible. Changing it means re-judging three coupled values:
> the pill `@pill` alpha and `.empty` opacity in `config/waybar/style.css`, and
> `blur_saturation` here.

### The right cluster is two pills, and `.modules-right` paints nothing

⚠ **Reading `config/waybar/config` alone will mislead you here.** Every module
sets `background-color: transparent`; the pill is painted on the *container*. So
"merge volume/network/battery into one pill" was already true; the GNOME
merged-quick-settings look came for free from `.modules-right`.

What one pill could not do is separate the two *kinds* of thing in it. Privacy,
media and the VPN shield hide themselves entirely when idle, so they grew and
shrank the surface the permanent status icons live on. GNOME keeps its privacy
indicator apart from the status pill; macOS does the same with its recording dot.
So the pill moved onto two groups:

- `group/indicators`: privacy · mpris · network#vpn. **Every member must be
  self-hiding**; an always-visible module in here pins the pill open and
  collapses the distinction it exists to draw.
- `group/status`: idle_inhibitor · pulseaudio · network · custom/network ·
  battery · custom/notification (hub still last, at the corner).

> [!WARNING]
> **`#indicators` must carry no `border` and no horizontal `padding`.** Zeroing
> padding and `min-width` takes the empty group's *content* to zero width, but
> border and padding both have intrinsic width and keep painting: the artifact
> is a single bright column beside the status pill (measured x=1676, luminance
> **46.9** against a ~6 wallpaper) that reads as a smudge rather than a widget.
> The hairline is an **inset box-shadow**, clipped to the box's own area and so
> invisible at zero width (6.1 after). Padding stays on the children, where the
> shared chip rule already puts it. Verify both states, empty *and* populated,
> the latter by temporarily borrowing an always-visible module into the group.

### Layer namespaces — read them live, do not guess

Under SwayFX, `swaymsg -t get_outputs` gains a `layer_shell_surfaces` array that
plain sway does not have. A surface only appears while it is mapped, so open the
thing first:

```bash
swaymsg -t get_outputs | jq -r '.[].layer_shell_surfaces[]?.namespace'
```

`waybar` · `swaync-control-center` · `swaync-notification-window` · `launcher`
(fuzzel) · `swayosd` · `sway-calendar` · `wallpaper` (swaybg; **never blur
this**, it is what everything else samples).

This method resolved **swayosd**, which `strings` on the binary could not find,
and corrected the calendar:

> [!WARNING]
> **prgname does NOT set a layer-shell namespace.** `config/sway/sway-calendar`
> asserted it did (*"sway derives a layer surface's namespace from prgname
> too… what any future `layer_effects`-style rule would match"*), and the first
> rule that actually needed it proved otherwise: the panel reported as the
> generic `gtk-layer-shell`. GtkLayerShell supplies its own default and never
> consults prgname. Fixed at source with `GtkLayerShell.set_namespace()`; that
> call and the rule in `sway-fx` must stay in step, or the calendar silently
> becomes the one panel with no blur.

### DisplayLink — RESOLVED, the dock works under SwayFX

> [!NOTE]
> **This section used to be the project's open go/no-go. It is settled: the dock
> drives a display under SwayFX 0.6 / wlroots 0.20.1, in daily use.** Measured on
> a live session 2026-08-29:
>
> ```
> card0 driver=i915      card1 driver=evdi      card2 driver=evdi
> card1-DVI-I-1  status=connected      <- the DisplayLink panel
> ```
>
> `swaymsg -t get_outputs` showed three active outputs: `eDP-1` (1920x1200,
> internal), `HDMI-A-1` (2560x1440, on card0/i915, direct) and **`DVI-I-1`
> (1920x1080, AOC 27G2G8) on card1, which is `evdi`**, so that one is going
> through DisplayLink. `evdi` is loaded, `/sys/devices/evdi` exists, and
> `displaylink-driver` is active.
>
> ⚠ It was also a **hot-plug**, not a boot-with-dock: an earlier `get_outputs`
> in the same session listed `eDP-1` alone, so the dock was attached to a
> running compositor and picked up. That is the stronger result of the two.
>
> ⚠ **Identify the DisplayLink output by its DRM card's driver, not by its
> connector name.** `DVI-I-1` looks like an ordinary connector, and `HDMI-A-1`
> looks like it might be the dock; the driver mapping is what actually settles
> it. `for c in /sys/class/drm/card*; do basename "$(readlink -f $c/device/driver)"; done`.

Kept for the record, since it explains why `/opt/sway-next` exists: trixie's
wlroots 0.18 could not drive the dock, 0.19 turned that abort into a fallback,
and SwayFX 0.6 moves to wlroots **0.20**. The fix is at `backend/drm/backend.c:182`
in the 0.20.1 source, and the string `falling back to scanning out from primary
GPU` is in the built `libwlroots-0.20.so`. That was necessary but not sufficient,
which is why it needed a real docked session to close.

If the dock ever regresses, the fallbacks remain: SwayFX 0.5.3 on the proven
wlroots 0.19.3 (all the glass, no animations), or picking **Sway (0.19 /
DisplayLink)** at GDM. `~/projects/sway-migration/test-displaylink.sh` is the
harness.

## Monocle: `$mod+m`, and why it is not `fullscreen`

`config/sway/sway-monocle`. One window takes over the workspace's **tiling
area** (bar and gaps untouched), the rest sit hidden behind it, and the focus
keys swap which one is showing. Per workspace, so ws1 can be in monocle while
ws2 is tiled.

sway has no monocle layout, and the obvious build is wrong twice over:

> [!CAUTION]
> **`fullscreen` takes the whole output and ignores both the bar and the gaps.**
> Measured: a fullscreen window's rect is `0,120 1920x1200` (the entire output)
> against `10,172 1900x1138` for the tiling area. It covers waybar (the bar is
> `layer: top` and sway renders fullscreen above that layer) and discards the
> 10px gaps. `$mod+f` already does that; a monocle built on it adds nothing.

> [!CAUTION]
> **Every focus command is a no-op while a window is fullscreen.** Measured with
> three tiled windows and the first fullscreened, `focus left`, `focus right`,
> `focus next`, `focus prev`, `focus next sibling`, `focus parent` and even
> `move left` all left the focused container unchanged, and the same
> `focus right` moved focus the instant fullscreen was disabled.

So the window is **floated onto the workspace's own rect**, which sway publishes
with the bar's exclusive zone and the gaps already subtracted: there is no
geometry to compute and nothing to keep in step with waybar.

### Monocle needs two windows, and it lets itself out

Below two windows there is nothing to stack and nothing to cycle, so monocle
is not a mode there; it is a lone window floating on the area it would have
tiled into anyway, with the focus keys shadowed and the tiling tree empty for
no benefit. Both ends enforce that:

* **`on`/`toggle` refuses** on a workspace with fewer than two tiled windows.
  It prints one line to stderr (the journal, since it runs from a keybinding)
  and exits `0`, so nothing pops a swaynag.
* **The daemon drops out** the moment a workspace in monocle falls to one
  window. The survivor un-floats back into the tiling and, once no workspace
  is left in monocle, the focus keys are handed back to the config's own
  bindings. Measured: survivor back at `10,172 1900x1138`, `floating: false`,
  focused, state file `{}`.

So closing down to one window and then opening another **tiles normally**:
monocle is off by then. Press `$mod+m` again to restack. That asymmetry is the
deliberate choice: the alternative (keeping the mode "armed" while dormant) was
weighed and rejected as a hidden state you cannot see on screen.

> [!CAUTION]
> **The check runs on every event, not only on `close`.** A window moved to
> another workspace emits `move`, not `close`, and a `close`-only rule leaves
> monocle stuck on there. Verified live: shown window moved to ws9, ws8's
> survivor un-floated by itself.

> [!CAUTION]
> **An empty workspace and an unanswered `swaymsg` must not look the same.**
> `swaymsg()` here never raises, so a timeout comes back as no tree, and
> flattened to `[]` that reads exactly like the last window closing, which
> would tear down a healthy monocle. `windows()` returns `None` for "no
> answer" and `live_order()` then returns the **recorded** order unchanged;
> `all_windows_on()` flattens it to `[]`, which is right for the geometry
> lookups in `show()`/`reconcile()` that only ask "where is this con_id now".
>
> **No outputs counts as no answer.** Undocking with the panel off leaves sway
> without an output for a moment, and its tree then lists only its internal
> `__i3` output and no windows. They all come back with the next output.

### Which windows belong to the stack

Only the windows monocle floated itself, which are the `order` in its state file.
A window that was already floating, or a dialog that opens later, is not stepped
to, resized or tiled, and does not count toward the two-window minimum. Neither
is a sticky window, such as a picture-in-picture one, which follows you between
workspaces and belongs to none.

A `for_window` rule that matches when the window opens has run by the time the
daemon looks. One that matches a title set later has not, so the window joins the
stack first. The daemon therefore checks on `title` events for a stacked window
that has turned sticky, takes it out and gives it back its own size. A late rule
that only floats leaves no trace, because the window is floating already, so that
window stays in the stack.

After every event the daemon compares each monocled workspace with the tree,
whether or not that workspace has the focus (the event does not say which
workspace its window is on):

- A **tiled window that appears** joins the stack. On the focused workspace it is
  floated and shown, as a new client is in dwm. On any other workspace it joins
  the order but stays tiled under the stack, and the focus stays where it is. It
  is floated when you step to it, or when you visit the workspace and sway
  focuses it.
- A **window that leaves** for another workspace is tiled there.
- A **stacked window you focus some other way** becomes the shown one, so the
  next step continues from it.

> [!CAUTION]
> **Never place a window on a workspace that is not on screen.** `move absolute
> position` re-homes a floating window onto whichever workspace its output is
> showing. Measured on sway 1.11: resizing the output while the monocled
> workspace was hidden moved its shown window onto the visible one.
> `workspace_rect()` returns `None` for a hidden workspace, and the geometry is
> corrected on the next visit.

> [!CAUTION]
> **Do not float an arrival on a workspace without the focus.** `floating enable`
> raises, and sway does not raise the window it focuses when you switch to a
> workspace. Measured: the arrival covered the window that had the keyboard.

### A daemon that dies in monocle is cleaned up after

The state file outlives the daemon, so the next one starts by tiling whatever it
still lists and handing the focus keys back. The file is written before the first
window is floated and cleared after the last one is tiled and the keys are back, so
a daemon killed half way leaves a complete record. `restore()` has to move the focus to
rebuild the row in order, and puts it back where it was at the end, which also
keeps the shown window focused when you leave with `$mod+m`.

With a daemon that is killed or crashes, the focus keys do nothing until the next
one starts, and `$mod+m` only helps on the workspace that is in monocle. The
`exec_always` line therefore runs the daemon in a loop that starts another after a
second:

- `--server` exits `0`, which ends the loop, on `SIGTERM`, when another daemon
  holds the lock, and when sway is gone. If only its event stream breaks it exits
  `1`.
- A daemon that cannot start at all is tried once a second. The loop asks
  `swaymsg` for the version after each failure, so it still ends with the session.

Only one daemon runs per sway because it holds an `flock` on `server.lock` in
`$XDG_RUNTIME_DIR/sway-monocle/<name of the sway socket>/`, next to the state file.
Two sway sessions can share `$XDG_RUNTIME_DIR`, and with one lock for both the
second would have no daemon. The directory of a session that ended stays until
`$XDG_RUNTIME_DIR` goes. sway names its socket after its pid, so in case a name
comes back, a state file older than the socket is dropped. The kernel releases the lock when the
process ends, however it ends, so the file staying behind means nothing. The pid
inside is there for a human who wants to stop it.

### Every window is floated, not just the one on show

Floating removes a window from the tiling tree, and `floating disable` reinserts
it next to whatever tiled container is focused, not where it came from. So
cycling by float-one/unfloat-one mangles the layout on every step:

```
flat    [43, 44, 45]  ->  [45, 43, 44]                      (rotated)
nested  [63,[splitv,[64,[splith,[66]]]]]
        ->  [[splith,[[splitv,[[splith,[[splitv, ...]]]]]]]] (wrappers accumulate)
```

Anchoring the reinsertion to the window's recorded left neighbor fixes the flat
case exactly and does **not** fix the nested one, and this box runs
`autotiling`, so every layout here is nested.

Monocle therefore floats **all** of the workspace's windows at once, stacked on
the same rect. The tiling tree is empty for the duration, so cycling is one
`focus` with zero tree operations, and the restore is a single deterministic
pass. ⚠ The trade, taken knowingly: **the restore is flat**: windows return as
siblings in their original left-to-right order, so a 2x2 grid comes back as four
columns.

### The geometry races, and where it had to be applied

Sizing the whole stack up front does not converge. Three increasingly careful
versions, floating four windows:

```
one call per window          1900x1138, 1004x680,  946x565, 1004x680
float-all then place-all     1900x1138, 1900x565, 1900x1138, 1004x680
all placements one message   still two wrong after four retries
```

Each `floating enable` makes sway re-tile the windows still tiled, and that
re-tile is evaluated against geometry that is still moving. Only one window is
visible at a time, so the others' sizes are not observable, so geometry is applied
**lazily, to the window being shown**, against a settled empty tiling, with a
bounded read-back check because the very first show still races the float pass.
Measured after: every cycle step exact at `10,172 1900x1138`, order preserved,
nothing left floating.

#### ⚠ Lazy geometry goes stale when the area moves, and that reads as a bar bug

Lazy is right, but it has one failure mode: if the tiling area changes **while
monocle is already on**, nothing re-measures until the next `show()`, so the
window keeps a size that no longer fits. Seen for real: a workspace whose
windows sat 80px short and 80px low, long after the surface that had reserved
that space was gone. It presents as *"the bar is pushing windows down"*, and the
bar is not involved at all: the workspace rect was correct throughout.

`reconcile()` closes it, from two triggers that are **not** interchangeable:

- **An output change** (dock plugged or unplugged, mode changed) does emit an
  IPC event (`output`, always `change: "unspecified"`, which no window or
  workspace event uses). The server reconciles **every visible workspace in
  state** on it, not just the focused one: a dock plug moves the area on every
  output at once. A hidden one is corrected by the `focus` event of its next
  visit.
- **A layer surface changing its exclusive zone** (waybar restarting taller, a
  panel appearing) emits **nothing**. There is no event to subscribe to, so
  this case is caught opportunistically on the next event of any kind.
  ⚠ "Any kind" means a real one: re-focusing the window that already has focus
  emits nothing, so `swaymsg [con_id=…] focus` at the shown window is not a way
  to trigger it. Anything that actually changes something is.

Two properties that keep it safe:

- **Only the shown window is corrected**, deliberately: the rest are behind it
  and unobservable, exactly as the lazy argument says, and each is placed
  against the current area when next shown (verified: a stale window cycled to
  comes back exact).
- **One attempt per distinct target.** `reconcile()` runs off events a `place()`
  can itself provoke, so a window that *cannot* reach the area (an XWayland
  client with size hints, or any window with a maximum size) would otherwise be
  re-placed on every event forever. A memo keyed by con_id holds the last target asked for
  and is cleared the moment the rects agree. Every `output` event clears it too: an
  output that goes and returns can leave the window at its own size with the target
  unchanged, and nothing may have confirmed the size since the last time.

Measured, one window event after a 40px zone change: old code `h=1138` against
an `h=1098` area, forever; new code `1138 -> 1098`, and `1098 -> 1138` when the
zone went away. The output-event path was confirmed on its own, with no window
event in play at all.

Two smaller facts worth keeping:

- **`floating enable` + `resize` + `move` must be ONE chained message.** Issued
  as separate messages the resize races the float and silently loses:
  `10,172 804x604` (the client's default) against `10,172 1900x1138` chained,
  with every individual command returning success.
- **`hide` must NOT be chained**, for the mirror-image reason: sway settles focus
  between messages, and the reinsertion point is decided from the focus that has
  already landed. Chained, the `floating disable` ran against the pre-focus state
  and left the window floating.

### ⚠ Float the window being shown LAST — focus and paint order are separate

`floating enable` **raises** the window it acts on. Floating the row in tree
order therefore leaves the *last* window on top, and that raise happens after
the correct window has already been focused, so focus and paint order
disagree: the right window holds input focus while a different one covers the
screen. Typing goes where you expect and the screen shows something else.

Reported as "focused the terminal, pressed `$mod+m`, and firefox went monocle".
The fix is ordering: float `shown` last so it is topmost by construction, before
any placement or focus is attempted.

> [!CAUTION]
> **A test that asserts focus and geometry cannot see this.** The original suite
> checked which window was focused and whether its rect filled the tiling area
> (both were already correct) and never checked which window was on **top**,
> which is the only thing visible. Assert the stacking order.

> [!CAUTION]
> **Two terminals do not reproduce it.** The symptom depends on the second
> window being slower to settle, so it needs a real terminal+browser pair.

Two things that will waste time when checking this by hand:

- **sway sometimes wraps a floated window in a NEW floating container**, so a
  workspace's `floating_nodes` holds wrapper ids rather than window ids.
  Comparing those to a window id silently never matches: it reported a
  correct case as broken. Walk into each floating node for the `pid`-bearing
  child instead.
- **Luminance will not tell a dark terminal from a dark browser.** Measured 38.1
  against 39.8 mean on the two states, i.e. indistinguishable. Identify the
  visible window from the tree, not from a screenshot.

### The keys are shadowed at runtime, not routed through the script

sway accepts `bindsym` and `unbindsym` over IPC (both return success), so
monocle installs its own focus/move bindings when it turns on and removes them
when it turns off. While it is off the config's own bindings are in force,
handled inside sway with no process spawned.

A shadow binding does not start a process either. It is a `nop sway-monocle focus
left`: sway publishes every binding it runs as a `binding` event, and the daemon
acts on that one. `$mod+m` and the other client commands reach it as `tick`
events. One process therefore does all the work, so no two steps race. sway
repeats a held key faster than a step takes, so the daemon handles everything that
has piled up as one batch and goes straight to the window those presses lead to.
Handled one by one, the focus kept moving for more than a second after the key was
released.

With no daemon running the client does the work itself and installs bindings that
`exec` it. A daemon told to stop in monocle switches the keys over to those on its
way out.

⚠ The shadowed bindings are read from sway, not hardcoded: `swaymsg -t
get_config` returns the raw config text, and the script shadows exactly the
`bindsym` lines whose command is `focus <dir>` or `move <dir>`, expanding
`set $var` first. Rebinding those keys in the config needs no change here.

⚠ They are sent as `mode default bindsym …`. A bare `bindsym` over IPC goes into
the binding mode that is active, so switching monocle in another mode would leave
the focus keys there and the shadows in the default one. The one-line form binds
in the named mode without entering it.

A `swaymsg reload` puts the config's own bindings back while the workspaces stay
in monocle. sway reports it as a `workspace` event with change `reload`, and the
daemon installs the shadow bindings again on it.

### `$mod+t` is the bar-preserving alternative

`layout toggle split tabbed` (note the list); with only `split` it flips
splith ↔ splitv, which is not what the key looks like it should do. One key
flips the focused container between the tiling you built and one-window-fills-it.
It keeps waybar and costs a **25px tab bar row** (sway cannot hide it; neither
`default_border none` nor `hide_edge_borders` touch it). It is not a substitute
for monocle on this box: measured at workspace level with a nested tree it showed
*two* windows at once, because a tab holding a split shows the whole split.

## The workspace row is nine custom modules, not `sway/workspaces`

`config/sway/sway-workspaces` + `custom/ws1..ws9`. Added when the row needed a
**traveling highlight**: jumping 9 → 1 sweeps back through 8,7,6…2 before
landing, without visiting those workspaces.

**Why the built-in module could not do it.** `sway/workspaces` derives every
button's CSS class from sway's own state, so an intermediate workspace is never
*anything* and nothing outside the module can light it up. That is structural,
not a missing option. GTK3 cannot fake it either: sliding one highlight across
sibling widgets needs `transform`, which GTK3 does not have, and a stray
`transform:` invalidates the **entire** stylesheet.

**Why nine widgets and not one Pango row.** A single `custom/` module rendering
markup was the smaller build, and it costs both things the row had just been
tuned for: Pango backgrounds are **rectangles** and cannot be rounded, and one
module has one `on-click`, so per-workspace clicking goes away.

> [!IMPORTANT]
> **Why a server plus `tail`, and not nine subscribers.** waybar instantiates
> every module **once per bar**, so on the dock that is 9 × 3 = **27 processes**.
> Nine independent Python subscribers was the obvious build and would cost
> ~10 MB each, **~300 MB of RSS for a status bar**. One server holds the single
> sway subscription and appends each slot's state to its own file; the clients
> are a bare `tail -F`, ~1 MB each.
>
> ⚠ **The module `exec` must stay a plain `tail`.** Anything carrying its own
> interpreter gets multiplied by 27. `-F` (not `-f`) follows by name, so it
> survives the server truncating the file and waits politely if waybar starts
> first; `-n1` replays the last line, which is what gives a freshly-started bar
> its state instead of nine blanks.

Two bugs found by measuring, both of which look correct in the source:

> [!WARNING]
> **Take the jump from the EVENT, not from polled state.** Refreshing from sway
> and then comparing silently disables the whole effect: sway emits `init`
> before `focus` when the target workspace does not exist yet, and the poll on
> that first event **already returns the new focus**. By the time `focus`
> arrives, `old == new` and the sweep never fires, which is exactly the common
> case, because an empty row is when you jump furthest. The event's own
> `old`/`current` are authoritative and immune to the ordering.

> [!WARNING]
> **The destination must stay dark until the sweep arrives.** Otherwise the
> focused chip lights the instant the key is pressed and the trail runs toward
> an already-lit target: two highlights on screen at once, which reads as a
> glitch rather than as travel. `arriving` suppresses it for the ~250 ms the
> sweep is in flight.

Other things that are deliberate: the trail is **weaker than focused and is not
grown** (giving it the focused chip's padding reflowed the row nine times per
jump, and the bar visibly convulsed); `MIN_JUMP` means an adjacent switch does
not animate, so the common case pays no latency; a sweep is abandoned as soon as
another focus change is waiting, so a burst of jumps plays only the last one
(five quick jumps settle in about 250 ms, down from 1250 ms); and the server
guards itself with a **pidfile, not `pgrep`**: `pgrep -f sway-workspaces` matches
the `sh -c` that launches it, the same self-match trap recorded at `exec
autotiling`.

Verify by capturing frames, since 52 ms/frame is fast enough to sample a 245 ms
sweep:

```sh
mkdir -p /tmp/sweep
( sleep 0.15; swaymsg workspace number 1 ) &
for i in $(seq -w 1 10); do grim -g "0,120 400x52" /tmp/sweep/$i.png; done
```

## ⚠ Two bar modules poll, and both defaulted to 60s

`network` and `battery` are **poll-only**, and waybar's default `interval` is
**60 seconds** for both. Neither failure looks like a stale readout; it looks
like the bar is broken:

- **network** appeared frozen: everything nl80211-derived (essid, signal
  strength, the icon ramp) refreshes only on that timer.
- **battery** took up to a minute to show `format-charging` after the charger
  went in, and the one moment anyone looks at the battery icon is the moment
  they plug in.

Both are now `"interval": 5`. The cost is reading a few small sysfs files.

> [!IMPORTANT]
> **There is no event-driven alternative for battery, and the binary makes it
> look like there is.** waybar links `libudev`/`libgudev` and carries the whole
> `udev_monitor` API, but that monitor belongs to the **backlight** module:
> `backlight` is the only subsystem string in the binary, and there is no
> `power_supply` string at all. `waybar-battery(5)` documents exactly one knob,
> `interval`.
>
> Nor could it be inotify-driven, which is the other instinct: **the kernel does
> not emit inotify events for sysfs *attribute* changes**, so watching
> `/sys/class/power_supply/*/status` can never work. Polling is the only
> mechanism available.

## Bar geometry is one set: gaps, margins and pill height

⚠ **These values are coupled and must be changed together and re-measured.**
The alignment is the point, not the individual numbers.

| what | where | value |
|---|---|---|
| bar height | `config/waybar/config` | 40 |
| bar margin top / bottom | `config/waybar/config` | 6 / 6 |
| bar margin left / right | `config/waybar/config` | 10 |
| pill height | `config/waybar/style.css` `min-height` | 32 (+2 border = 34) |
| inner gap | `config/sway/config` | 8 |
| outer gap | `config/sway/config` | 2 → visible 10 |
| **top** outer gap | `config/sway/config` | **−8** → visible 0 |

Measured result: every visible gap is **10 px** (window to each screen edge,
and window to the bar's pill), and a window starts at y=52 whether there is one
of them or nine.

### The three things that were wrong, none of which the raw numbers showed

**The pills were different heights.** Measured 34 / 34 / **28** for left /
center / right, with the right one also sitting 3 px lower. `.modules-left` and
`.modules-center` are direct children of the bar so GTK stretches them to the
full zone; `#status` and `#indicators` are **groups** nested inside
`.modules-right`, and a group hugs its children instead. Fixed with `min-height`
on the pill rule, *and* by moving the `margin: 3px 0` inset up to
`.modules-right`, because it was being applied a second time inside an
already-positioned container. Fixing only the first took it to 40/40/34.

**Windows did not line up with the bar.** Windows sat at x=12 while the pills
start at x=10. `gaps outer 2` puts the screen-edge gaps at 10, matching
`margin-left`.

**The top gap jumped when a second window spawned.** With one window
`smart_gaps` holds it flush to the exclusive zone, 10 px below the pill; with
two, the outer gap stacked on top of the bar's own `margin-bottom` and the
pill's CSS margin (both of which live *inside* the zone), giving 22 px. So it
visibly moved on spawn. `gaps top -8` cancels the inner gap at that edge only;
outer gaps are *in addition to* inner, and sway accepts negative values for
exactly this.

> [!NOTE]
> **`margin-bottom` is the only lever that moves where windows start.** The
> exclusive zone is `height + margin-top + margin-bottom`. The pill's own CSS
> margin cannot do it: that is inside a surface whose size sway has already
> reserved.

### `smart_gaps off`: a lone window is framed like a tiled one

**Reverted to `off` on 2026-08-09, together with `smart_corner_radius disable`.**
A lone window now gets the same 10px gaps and the same 12px rounded corners as a
tiled one, so splitting a workspace no longer restyles the window you were
already looking at. Measured live: one window → `x=10 y=172 w=1900 h=1138`, i.e.
10px on all four sides, top unchanged at y=52.

This setting has now been written up both ways; treat any earlier revision as
history, not authority.

**The old "alone = full bleed" trio is dissolved, and only two of it moved.**
`smart_corner_radius` existed for exactly one reason: a window flush to the
screen edge cannot have rounded corners without cutting visible notches out of
the display corners. Nothing is ever flush now, so the reason is gone, and
re-enabling it alone would just square a window that has room to be round. The
two must stay in step.

`hide_edge_borders --i3 smart` **stays on and is no longer part of this set.**
It drops the *border* on a lone window, which is an independent aesthetic call
(see its own comment in `config/sway/config`); gaps do not re-justify a bright
`#89b4fa` frame. Verified it still hides the border once gaps exist: the columns
just outside the lone window read wallpaper, not border.

Verified after the change: no notch at the display corners (nothing is flush),
and the swaync panel's new 16px corners still measure **0 bright leaks** on all
four (peaks 76/76/56/94) under this geometry; the lone window's right edge now
sits at x=1910, the same place the two-window case put it when that rounding was
measured.

> [!CAUTION]
> **The `swaymsg reload` that applied this killed the compositor.** Sway died
> silently at 23:47:42 (every client lost its Wayland connection at once; no
> segfault, no assert, no coredump) and GDM started a fresh session ~10s later.
> The `sway-fx: rejected: layer_effects …` lines in the journal are the
> *consequence* (`swaymsg` could no longer connect), not the cause.
>
> The settings themselves are not implicated: the replacement session read this
> exact config at startup and came up clean and stable. What is suspect is the
> **reload path** under SwayFX 0.6 on DisplayLink, where a reload also restarts
> the `exec_always` children (swaybg had just re-run when it died). Unproven:
> reproducing it costs another session. If you reload often, save your work
> first.

## Hover: what each surface does, and what GTK3 makes impossible

Two different behaviors, chosen by how many things share the pill:

| pill | on hover |
|---|---|
| clock (alone in its pill) | the **pill itself** grows, 4px a side. No oval inside it, no shadow |
| workspaces, status (many items) | the hovered item's **outline ring lights immediately** at the size the chip already is; nothing moves. **Stay on it ~200ms and it blooms** +2px wide, +4px tall, still moving no neighbor |

The split is the point. Growing a chip grows its pill, because a pill hugs its
contents: legible when the chip *is* the pill's only content, and meaningless
in a nine-item row where the chip is a fraction of what you see. Measured:
workspace and status pills do not move a pixel in any hover state, clock pill
`168 → 176` (`876..1043` → `872..1047`, symmetric about the center).

### ⚠ The expand is DWELL-GATED, and the `transition-delay` is the whole mechanism

The chips used to inflate the moment the pointer touched them: a workspace chip
went 15 → 29px painted, a status chip 23 → 31, each paying for the growth out of
its own margin so the row did not reflow. Every measurement behind that scheme
was right and it still looked wrong in use, for a reason no single-chip
measurement can show: **sweeping the pointer along the row is the ordinary way
to use it**, and a row of boxes each part-way through its own inflate/deflate
reads as the bar glitching rather than as a highlight traveling. Landing on one
chip looked good; passing over nine did not.

CSS cannot tell arriving at a chip from passing over it, which is why the
obvious fixes (shorter durations, monotonic easings, removing the bounce) only
ever changed how violent the thrash looked. **A `transition-delay` can tell them
apart**, because a transition that has not started has nothing to animate back:
leave inside the delay window and the property never moves at all. So the delay
goes on `padding`/`margin`/`min-width` and *not* on the ring:

- **ring**: instant, both directions (120ms in / 150ms out). It is the
  acknowledgement, and delaying it would make the bar feel unresponsive.
- **size**: 100ms, after a **100ms** delay. It is the reward for stopping, and
  it is deliberately quicker than the wait in front of it: the dwell is what
  makes the bloom deliberate, so the bloom itself does not also need to be slow.
  The shrink on the way out stays at 150ms with no delay; see the asymmetry
  note below.

The two numbers were walked down from `160ms / 200ms`, each verified against
both cases that matter: a pass-through must not bloom, a settle must:

```
gate     brief pass   settled     panning, lit regions (pan speed)
200ms    29 × 24      31 × 28     all 29px  (~30ms/chip)
150ms    29 × 24      31 × 28     all 29px  (~30ms/chip)
100ms    29 × 24      31 × 28     all 29px  at 8ms, 59ms and 109ms/chip
```

⚠ **The gate must outlast the pointer's dwell per chip in a normal sweep, and
that is a property of the hand rather than of the CSS.** The only evidence a
value is still safe is a measured pan in which every lit region is still the
resting width, so re-run the sweep before shortening it again, at more than one
speed. At 100ms there is real margin: a deliberate 109ms/chip pan still bloomed
nothing, because the pointer has to hold ONE chip for the whole window, not
merely cross the row slowly.

Pan across the row and nothing changes size anywhere. Settle, and the chip under
the pointer blooms.

| workspace state | padding | margin | painted |
|---|---|---|---|
| rest, `.focused`, `.urgent` | 11 | 1 | **29** |
| `:hover`, settled | 12 | 0 | **31** |
| `.trail` | 8 | 4 | 23 |

`padding + margin = 12` throughout, so the allocation is 31 for all nine chips
in every state and no bloom can move a neighbor. The status cluster does the
same at allocation 33 (`min-width 13 + padding sum 18 + margin 1` at rest,
`min-width 15 + margin 0` settled).

> [!CAUTION]
> **⚠ TWO PROPERTIES THAT COMPENSATE EACH OTHER MUST CHANGE BY THE SAME AMOUNT
> PER SIDE, OR THE PILL SHAKES.** The status bloom was first written as
> `min-width: 13 → 15` against `margin: 1 → 0`: algebraically exact
> (`13 + 18 + 1 + 1 = 15 + 18 + 0 + 0 = 33`) and wrong in motion. **GTK rounds
> each animated length to an integer independently**, and those two sweep at
> different rates (+2 across one box against −1 on each of two margins), so for
> most of the animation the rounded pair does not cancel and the allocation
> transiently gains a pixel. Because `.modules-right` is packed at the END of the
> bar, that pixel moves everything to its left: the cluster visibly shook as the
> pointer passed through it.
>
> Measured, glyph centers in the right cluster while one chip bloomed:
> ```
> rest / settled   1711.5  1756.5  1787.0  1821.5
> mid-bloom        1710.5  1755.5  1786.0  1820.5     (−1)
> mid-bloom        1709.5  1754.5  1785.0             (−2)
> ```
> Chips to the **right** of the hovered one never moved: the tell for a
> right-aligned container, not a mis-set width.
>
> The fix is the pairing the workspace row already used and which measures
> stable: **padding against margin, +1 / −1 per side.** That does mean the
> per-glyph splits are duplicated on `:hover`, accepted under one rule: **each
> hover row is its resting row + 1px on each side**, nothing else, so the sum is
> 20 and the offset is unchanged. Re-measured at ten sample times across the
> animation and on two pan speeds: **drift 0.0px on every chip**.
>
> ⚠ The resting `min-width: 13px` stays as it is, and `(min-width − 7)` must stay
> **even**: 12 made GTK's integer label centering floor, dropping every glyph
> half a pixel left.

⚠ **The resting box is no longer invisible.** It is the box the ring traces the
moment you hover, so a chip whose resting padding differs from its neighbors'
has a differently-sized oval; the "One box, one oval" discipline now applies to
the *resting* values, not just the hover ones.

Measured live, pointer walked in (an absolute warp fires no motion event and
therefore no `:hover`), grabbed at 50ms and at 2s:

```
                     brief pass                 settled 2s
ws5 hovered          x 140..168  29 x 24        x 139..169  31 x 28
battery hovered      x 1840..1870 31 x 24       x 1839..1871 33 x 28
ws1 focused, resting x  16..44   29 x 24        (same object as the ws ring)
ws1 focused + hovered                           NO CHANGED PIXELS AT ALL
clock hovered        pill 168 -> 176, no ring, no shadow
```

Both blooms are symmetric (+1px each side, +2px each end) and the whole-bar diff
touches only those columns: hovering `ws5` changes `x 139..169` and nothing
else in the bar, settled or not. Mid-sweep across all nine chips, the lit
regions measure **29px**, i.e. the gate holds: no chip in a sweep ever grows.

⚠ The unlit ring is 4px shorter than the old always-expanded one (`31 × 28` →
`31 × 24`), since that height was the margin the old hover spent unconditionally.
It is back at 28 once you settle.

> [!CAUTION]
> **`#id:hover` and `#id.focused` are the same specificity, so hovering the
> focused workspace was silently REMOVING its fill.** Both are (1 id, 1
> class-or-pseudo); GTK3 breaks the tie by source order like CSS does, and the
> generic `:hover` rule is later in the file, so its `background-color:
> transparent` beat `.focused`'s pigment: the current workspace went to
> ring-only while the pointer sat on it, i.e. hovering it made it look *less*
> selected. The same tie took the red gradient and the crust text off
> `.urgent:hover`, the one chip in the bar whose entire job is to be
> impossible to miss.
>
> This was always true; the size change masked it, since something visible
> happened either way. Removing the size change would have left it as the whole
> effect. `.focused:hover` and `.urgent:hover` now restate their own fill (1 id
> + 2, which wins outright) and set no geometry; ⚠ **do not delete them for
> "setting nothing but what the base state already sets".** Verified: hovering
> the focused chip now changes zero pixels.

> [!CAUTION]
> **Margin must never go negative, and the reason is not layout: the overflow
> is clipped on ONE SIDE ONLY.** A negative margin makes the painted box wider
> than the allocation, which lays out fine, but waybar gives each module its own
> `GdkWindow` and later siblings stack above earlier ones. So a chip paints over
> its left neighbor and is painted over by its right one: the ring comes out
> cut off down one side and off-center from its own digit. Measured at
> `padding 14 / margin -3`, which predicts a 35px box:
> ```
> ws5 hovered   ring x 142..173 = 32px   digit center 159, ring center 157.5
> ws9 hovered   ring x 258..289 = 32px   clipped at allocation end 289
> ```
> ws9 has nothing to its right and was clipped anyway, so this is the widget's
> own clip rectangle rather than a neighbor drawing over it. Both stopped
> exactly at `allocation.x + allocation.width` while overhanging freely left.

> [!CAUTION]
> **An offscreen GTK harness will not reproduce that clip.** Plain `GtkLabel`s
> have no `GdkWindow` of their own, so a probe built from them reports the full
> 35px and says the scheme works. This was measured as working offscreen and
> clipped on the real bar. The harness is still the right tool for *allocation*
> questions (it is how the padding/margin trade was found), but chip geometry
> has to be confirmed on the bar.

### ⚠ A duplicate `transition:` further down the file made the expand snap

The right-hand chips carried a second `transition` declaration, left over from
a hover underline that had since been deleted. Same specificity, later in the
file, so it won, and it listed only `background-color` and `box-shadow`,
silently dropping the `padding` and `margin` entries from the rule above. The
visible symptom was that the clock's hover expand had no motion in it at all.

Measured offscreen, painted clock width after PRELIGHT:

```
with the duplicate:   53 -> 67px between t=0 and t=20ms     (one frame; a snap)
without it:           53 -> 60 -> 64 -> 66 -> 67 over ~320ms
```

One state, one rule. This file has now been bitten three times by a later
duplicate quietly winning: this, the `#custom-notification` padding shorthand,
and a redundant second workspace `:hover` stub.

### The "slide" is asymmetric timing, because a ring cannot move between widgets

Each chip owns its own box, so there is no way to animate one outline from one
widget to another: GTK3 has no overlay to draw it in and no `transform` to
move it with. What is available is timing, and it is enough:

> GTK3 reads the transition from the style being animated **towards**, exactly
> as web CSS does. So the base rule governs hover-**out** and the `:hover` rule
> governs hover-**in**.

The ring is therefore quick to arrive (120ms) and slower to let go (150ms), so
sweeping the pointer along a row leaves the chip behind still lit as the next
one lights up, which reads as one outline traveling rather than as several
fading in and out. Verified offscreen by sampling the rendered ring's alpha over
time at in=100ms / out=400ms: entering reached full at ~150ms, leaving decayed
`255 → 191 → 126 → 62 → 0` across ~400ms.

Both halves of the *ring* are pure cross-fades (`box-shadow` and `color`, no
length), so the sweep case has no easing curve left to get wrong. The bloom is
the only length still animated on these chips, and it runs on a plain
`ease-out`: its target painted box **is** the allocation (31 on the workspaces,
33 on the status chips), so an overshoot has nowhere to go and would be clipped
on the right. The overshooting bezier survives only on the clock, which has no
neighbors and no allocation to clip against.

> [!CAUTION]
> **The exit must be monotonic, and its duration is a budget rather than a
> taste.** This shipped at 300ms using the same overshooting bezier as the
> arrival, and both were wrong: a bounce on the way *out* makes a departing chip
> spring past its resting size and settle back, and a long exit lets a fast
> pointer stack the whole row. The exit duration bounds how many chips a sweep
> can light, roughly `exit duration / time the pointer spends per chip`.
> Measured, real rings (≥15px) per frame across an identical sweep:
> ```
> 300ms bouncy exit  ->  up to 9 lit, several mid-bounce
> 150ms ease-out     ->  peak 2
> ```
> Shortening further buys nothing: 110ms measured identical on both the sweep
> and the boundary case below.

> [!CAUTION]
> **An overshooting easing on a SIZE has a hard ceiling, and it is the
> allocation.** This is why the dwell bloom uses a plain `ease-out`: it lands
> *on* the allocation, so any overshoot at all is clipped on the right, the
> same cliff the negative-margin caution describes, reached by a different
> route. When hover inflated from 15px the peak painted box was `15 + 14 * peak`
> and the budget was `peak ≤ 1.143`:
> ```
> cubic-bezier(0.34, 1.56, 0.64, 1)   peak 1.098  ->  30.4px   fits, but only just
> cubic-bezier(0.34, 1.25, 0.64, 1)   peak 1.020  ->  29.3px   <- what shipped
> ```
> 1.56 was also violent when re-triggered every few milliseconds at a chip
> boundary, which was the first hint that the *ungated* size change was the
> problem, not its tuning. The clock's pill growth keeps the 1.25 curve; it is
> one object with no neighbors and no allocation to clip against.

### ⚠ A 2px band at every chip boundary lights both neighbors, and no CSS fixes it

waybar's module event regions overlap by 2px, so a pointer in that band is
claimed by both chips at once and they trade it back and forth, each
perpetually mid-animation. Mapped from cold starts (park off the bar, walk in,
hold 1.3s), `ws2` allocation `46..76` against `ws3` allocation `77..107`:

```
x <= 74     ws2 alone, stable 29px
x = 75, 76  BOTH lit, both ~26px, oscillating
x >= 77     ws3 alone, stable 29px
```

It is deterministic rather than pointer jitter, and nothing in the stylesheet
causes it: **the event region is the full allocation regardless of the CSS
margin**: verified, `x=50` hovers `ws2` cleanly and settles at 29px even though
its resting painted box is only `54..68`. Transition duration does not touch it
either (110ms and 150ms exits measured the same spread, 21px on the thrashing
chip). GTK3 CSS has no hysteresis to add.

What the timing *does* control is how violent the trade looks, which is the
reason the exit is monotonic and short. Anything claiming to have fixed this
should be checked against the map above.

⚠ **This paragraph used to dismiss `transition-delay` here ("it would trade the
boundary case straight back for the sweep case, since it cannot tell a re-entry
from a pass-through"), and that was wrong twice over.** It does not need to tell
them apart: a delay makes *both* cases free, because neither holds the hover
state long enough to start the transition. And it costs the sweep case nothing,
because the delay is on the size only and the ring is what a sweep is for. That
one sentence is what kept the dwell gate from being tried for as long as it was.

⚠ **What the band costs is now much smaller.** The `~26px, oscillating` above is
what two chips trading the pointer looked like while an ungated size was
attached. Re-measured after the gate, walking the pointer to `x=75` and to
`x=76` and holding: **one chip lit, stable at 31px, over independent 2s and 3s
dwells**: no second ring and no oscillation in the captures. Two chips may well
still be trading the pointer underneath; what reaches the screen no longer says
so. Re-map it before believing any claim that the band itself is gone.

The lift under the status chips is a drop shadow, since `translateY` does not
exist here. ⚠ **The clock does not get one, and that is not an oversight.** A
non-inset shadow on a chip paints a dark oval just inside its pill. On a chip
that shares a pill with eight others that reads as picking one of them out, and
on the chip that *is* the pill it reads as a second pill nested 4px inside the
first. The clock's inset ring was removed for exactly that (it looked like an
inner pill, which it was); removing only the ring and keeping the shadow draws
the same nested shape in shadow instead of in light. Both or neither there. It is safe now in a way it would not have
been before `window#waybar` was tinted: the compositor's blur region is every
non-transparent pixel, the whole bar strip is already in it, and the shadow
falls well inside the strip, measured vertical extent y 12..39 against a pill
interior of y 12..40. Keep it tight anyway; a wide one would smudge across the
pill even though it can no longer leak blur.

> [!WARNING]
> **`transform` does not exist in GTK3, and a stray `transform:` invalidates
> the ENTIRE stylesheet.** Verified by feeding it to a real `CssProvider`,
> which rejects it outright. So the usual hover-scale is unavailable. What GTK3
> *does* interpolate: `padding`, `min-width`, `font-size`, `box-shadow`,
> `opacity`, `background-size`. The first three change the widget's allocation
> and therefore reflow neighbors; the last two do not.

> [!WARNING]
> **The pill CONTAINERS never receive `:hover`.** `.modules-left:hover`,
> `.modules-center:hover` and friends match nothing: they are `GtkBox`es and a
> `GtkBox` has no event window, so GTK never puts them in the prelight state.
> Measured both ways: a background color on `.modules-center:hover` produced
> **0** changed pixels, while the same property on the child painted the whole
> pill. Grow the child, never the container. (Same fact that makes a click on
> `sway-calendar`'s padding arrive at the toplevel.)

> [!CAUTION]
> **`background-color: transparent` does NOT remove the theme's hover
> highlight; `background-image: none` is the one that matters.** The GTK theme
> paints its prelight with a background *image* gradient, so setting the color
> transparent removes nothing visible; the chip still lit up by **+27**
> luminance. `config/swaync/style.css` already recorded this for Adwaita's
> buttons and it applies to waybar's chips too. This cost several rounds,
> partly because a red-background test proved our own selector *did* paint the
> chip, which made "our rule isn't reaching it" look wrong when the real
> answer was "our rule overrides the wrong property".

> [!CAUTION]
> **`cursor set` and `grim -g` DO share a coordinate space: both are global.**
> This block used to say the opposite (that the cursor commands take no output
> offset, so "the bar is at y≈26 for them"), and that is wrong. `sway-input(5)`
> is explicit: `seat <seat> cursor move|set <x> <y>` wraps "to absolute
> coordinates (**with respect to the global coordinate space**)". Re-measured
> 2026-09-19 on the three-output dock by parking the pointer and diffing
> `grim -c` against `grim`: `cursor set 960 700` put the cursor at layout
> `(959,699)` on eDP-1, and `cursor set 5000 600` at layout `(5000,599)` on
> DVI-I-1, which output-relative coordinates cannot even express, since that
> output is 1920 wide. So capturing the bar and pointing at it use the same
> numbers, offset included.
>
> ⚠ **What actually produced the bogus y≈26 reading is almost certainly
> `mouse_warping output`**, which warps the pointer to the center of an output
> on every `focus output`. It re-bit this audit: a probe that focused an output
> before each measurement kept finding the cursor at that output's center and
> reported it as the result of the `cursor set`. Do not change focus inside a
> pointer measurement, and re-locate the cursor across **every** output rather
> than the one you expect it on.
>
> ⚠ Two real traps remain here. `cursor set` returns `success: true` whatever
> you pass it, so a bad coordinate presents as "hover is broken" on a module
> whose `:hover` has worked for months. And per the same man page, **"specifying
> either value as 0 will not update that coordinate"**: `cursor set 0 700` does
> not move x to 0, it leaves x alone. `seat -` and `seat seat0` behave
> identically; that is not the variable. The command is also marked
> **deprecated** in favor of the virtual-pointer protocol.

## The battery lives in two places, on purpose

The bar shows **only a glyph**; the percentage is in the control center. Same
rule as volume and brightness: a number you are not currently changing is
noise in the bar, and the exact value is one predictable click away. It is
also in the bar's tooltip (capacity · time-to · watts).

> [!IMPORTANT]
> **The glyph ramp has ELEVEN entries and the count is the whole point.**
> waybar buckets `format-icons` by percentage at `100/len`. With the five icons
> that used to be there the buckets were `[0-19][20-39][40-59][60-79][80-100]`,
> so **everything from 80% up drew the full battery**: at 85% the glyph
> claimed a full charge. Eleven gives ~9% buckets: 85% lands on `battery_90`,
> only 91-100% draws full, and 0-9% gets the empty outline. Check codepoints
> against the installed font's cmap before adding any; all eleven were verified
> present.

The panel-side readout is part of `config/sway/swaync-system-stats.patch`.
⚠ **swaync cannot do this natively**: its widget list has no battery, and the
`label` widget is static text (`update-command` exists in the binary but
belongs to buttons-grid *toggles*, setting their active state). Extending the
local patch was the only route, so **a swaync reinstall from the Debian package
removes the percentage entirely**; put `{capacity}%` back in the bar's format
until the patch is rebuilt.

⚠ **Auto-detection skips `scope=Device` supplies.** This box exposes two
`type=Battery` power supplies (the laptop cell and a Logitech mouse on a
Powerplay mat sitting near 80% forever), so "first battery found" can report
the mouse as the laptop. `config/waybar/config` pins `bat` explicitly for the
same reason. `battery-path` overrides the heuristic.

⚠ Both surfaces compute the glyph independently (waybar from its bucket ramp,
the widget from `(pct/10)-1`), so **they must be kept in step**; verified
agreeing at 40%.

⚠ `interval` is not optional. See *Two bar modules poll* above: battery
defaulted to 60s, which meant plugging in took up to a minute to show.

## The glass tint, and where the accent went

**Four surfaces share one material now**: the bar, the swaync control center,
`sway-calendar` and the fuzzel launcher. They are all a dark pigment
(`#11111b`) plus a lit hairline, and **none of them carries an accent hue in a
resting state**. Before this the panel was on blue-gray `@surface0` tiles, the
calendar on a flat `#1e1e2e` with a solid `#89b4fa` "today", and fuzzel on
Catppuccin surfaces with a blue match color: three different materials
sitting next to each other.

**As of 2026-08-09 they also share one corner radius: 16px.** fuzzel's
`radius=16` and the waybar pills already had it; `sway-calendar` had *no*
`border-radius` at all (square body hanging under a rounded clock pill) and the
swaync panel was deliberately squared to fix a corner artifact that has since
stopped firing. Both are now 16px, so the family is consistent in pigment, edge
*and* silhouette.

> [!CAUTION]
> **On both panels, rounding AND shadow must come from CSS: the compositor
> applies both to the layer SURFACE, and neither surface is the size of the panel
> it draws.** The calendar's spans the whole usable area so click-outside can
> dismiss it; swaync's is likewise much larger.
>
> `corner_radius` is merely inert: it rounds something invisible (proven by
> elimination: the swaync panel measured square while its namespace carried
> `corner_radius 12`).
>
> **`shadows` was actively wrong.** It drew the shadow around the *surface*, so
> it landed as a ~10px **full-width dark band under the bar**, in the gap between
> waybar and the window, very obvious on an empty workspace. The giveaway was
> that both panels darkened that band by the *identical* amount (−8.30 / −9.01 /
> −5.94 across three regions) despite being completely different sizes; a panel's
> own shadow cannot do that. `shadows disable` on both namespaces takes it to
> **+0.00**, and the panels now cast from `box-shadow` in CSS, where the shape is
> the real panel.
>
> ⚠ Those CSS shadows carry a **0-offset halo that is load-bearing**: it dims the
> few pixels outside the rounded corners where a cut-out would otherwise expose
> the focused window's border. Removing the compositor shadow without adding it
> took the bottom-right corner from 0 leaked pixels to 4 (peak 130); with it, 1
> (peak 104).
>
> ⚠ **Adding that CSS shadow is what forced the calendar's blur off.** The
> compositor blurs every not-fully-transparent pixel, so a soft `0 12px 36px`
> shadow hands it a ~36px ring of them and the blur region grows to the shadow's
> whole extent: measured, the wallpaper for ~40px around the calendar went
> visibly out of focus. Nothing is lost at 0.94 opacity; this is the same trade
> already made for swaync, and the same mechanism as the bar's pills.
>
> ⚠ **`swaync-notification-window` HAS THE SAME BUG, and this section said the
> opposite for months.** The old claim (surface sized to the notification,
> measured −0.00, so it keeps `shadows enable`) rested on a measurement that
> answered a *different* question. It looked for the full-width band under the
> bar that the other two panels drew, and this surface is far too small to reach
> that band; −0.00 there says nothing about the surface's own outline. **A
> surface-shaped artifact does not have to be full-width to be one.**
>
> The surface is `notification-window-width` = **400px**; the bubble is **380**,
> inset by `.notification`'s own `margin: 8px 10px 0 10px`. So the compositor
> traced a rounded rect **10px wider on the left and 8px taller** than the
> bubble, at **radius 12** against the bubble's **14**: a ghost outline with a
> transparent gap between it and the thing it was supposed to be attached to.
> That is exactly how it reads on screen: *an outline larger than the bubble.*
>
> Measured on a live notification (surface `400x81` at `1520,52` output-local,
> compositor shadow on vs off, baseline retaken in the same run): the halo
> darkened **x1505..1520 by up to −7.4** luminance while the bubble's own left
> edge is at **x1530**, and reached **14px above** the surface top.
>
> `shadows disable` there too. The CSS pair on `.notification` then carries the
> lift, and it being clipped at the surface edge does not matter: the step across
> the clip measures **1.1** luminance (−1.13 just inside, 0.00 just outside),
> and the shadow rises to **−2.3** where it meets the bubble, which is where a
> shadow should be strongest anyway.

### The layers, and why the numbers differ

| surface | value | why |
|---|---|---|
| `window#waybar` (the strip) | `#11111b` @ **0.32** | ties the three pills into one piece of glass |
| bar pills | `#11111b` @ **0.60** | eased once the strip carried part of the job |
| swaync / calendar / fuzzel | `#11111b` @ **~0.94** | **not blurred**; see below |

> [!IMPORTANT]
> **Do not copy the bar's alpha onto the other surfaces.** The bar can sit at
> 0.60 because it is genuinely blurred, so a low alpha reads as glass. The
> panel-sized surfaces are **not** blurred, so anything showing through arrives
> **sharp**: at 0.86 the terminal behind was plainly legible through the swaync
> panel. Measured bleed-through (the same panel pixels over a text backdrop vs
> over the wallpaper): **5.93 / 2.70 / 0.73** at 0.86 / 0.94 / 0.98.
>
> **Blur was re-tested for swaync rather than assumed**, since the bar's leak
> turned out to be soft shadows: with its panel shadow tightened, blur *still*
> smeared a 60px band beside the panel (backdrop texture 20.3 → 12.9 with blur
> on, unchanged with it off). A panel-sized surface spills regardless.

> [!NOTE]
> **Tinting `window#waybar` removed the blur leak at source**, which was not
> the reason for doing it. The compositor blurs every pixel that is not fully
> transparent; with the strip transparent, only the pills and their shadows
> were blurred, so the blurred area had a hard rectangular edge sitting in
> sharp wallpaper. Tinting the whole strip makes it one uniform blur region:
> high-frequency energy in the gaps between pills went **10.2 → 1.3**. The
> trade is that the wallpaper behind the *whole* bar is blurred, not just
> behind the pills.

> [!NOTE]
> **Darkening the pill is nearly free, which is not obvious.** Across
> 0.50 → 0.82 the pill's luminance moves 48.7 → 21.6 while color retention
> only moves 0.56 → 0.51, because `blur_saturation` preserves hue independently
> of luminance. So the smoked-glass look costs almost none of the tint and buys
> a lot of legibility. What matters is not the pill's absolute darkness but its
> **separation from the strip behind it**: below roughly +20 luminance the
> pills start dissolving into the bar.


The selected and hover states are a **dark pigment plus a lit edge**, not a
color fill. Apple's Liquid Glass guidance is that a tint modulates the
*material* rather than filling the shape, and that where a tint muddies the
scene you lower saturation and **let edge cues carry the material**. A saturated
fill is the specific thing it warns against, and the old sapphire→blue gradient
on the focused workspace was exactly that: a painted chip sitting in a glass
pill.

- `@glass-tint`: a dark pigment, not a hue; it deepens the pill it sits in
- `@glass-edge`: the inset hairline that does the actual work of saying *this one*
- `@glass-veil`: the same idea at hover strength

⚠ **Legibility decides these numbers, not taste.** Apple's floor is 4.5:1 for
text over the material after blur; the focused numeral measures **12.8:1**.

**`@blue` is now unused by any resting state.** It came off the focused
workspace, the hover cue and finally the clock; one remaining blue thing reads
as a leftover rather than a decision. **Urgent deliberately keeps its saturated
fill**: drain that too and nothing in the bar can interrupt.

⚠ **Even chip spacing needs measuring, not eyeballing.** The optical corrections
center each glyph *within its own chip*, but the gap you see is ink-to-ink and
every glyph's side bearing differs: nominally identical padding measured
**22 / 27 / 25 / 31 px**. Two rounds against the ink-span script brought it to
**29 / 29 / 29 / 31**.

⚠ **…and then that tuning had to be undone, because it was written in the wrong
property.** See *One box, one oval* below. Padding is no longer available for
spacing; `margin` is.

### One box, one oval

> [!CAUTION]
> **The hover outline is an INSET ring, so it is drawn on the chip's
> padding-box edge, which means padding stopped being invisible the moment the
> oval replaced the pill-growth cue.** Every padding value in the status cluster
> is now on screen. The scheme above had padding doing two incompatible jobs at
> once (centering the glyph *and* evening the ink-to-ink gaps), plus four
> different `min-width` floors left over from an anti-reflow pass. Measured on
> the live bar:
>
> | chip | padding | min-width | oval | ink off-center |
> |---|---|---|---|---|
> | `battery` | 9 / 2 | 14 | **25 × 28** | +3.0px |
> | `idle_inhibitor` | 9 / 13 | — | **29 × 28** | +0.0px |
> | `network` | 8 / 11 | 20 | **39 × 28** | +0.5px |
> | `pulseaudio` | 12 / 9 | 20 | **41 × 28** | +2.5px |
> | `custom/notification` | 10 / 10 | 26 | **46 × 28** | +1.0px |
>
> A **21px spread** in oval width (the battery's ring barely over half the
> hub's), with the glyph up to **3px** right of the ring it is supposed to sit
> inside.

The fix is to decouple the box from the glyph:

- **`min-width: 13px` + a padding sum of `18px` on every glyph chip** → a
  uniform **31 × 24** oval, whatever the chip prints, and **33 × 28** once the
  dwell bloom fires, which adds 1px to each side (sum 20, same offsets). ⚠ The
  bloom deliberately does **not** grow `min-width`, even though that would keep
  the splits in one place; see the shake caution in *Hover*.
- the 18px is **split** per glyph by that glyph's own ink offset. Moving *N*px
  of padding from left to right pulls the content box *N*px left without
  changing the total, so the ink lands on the ring's center line and the ring
  does not move.
- **`margin`**, outside the padding box so it cannot touch the oval, is now
  the only lever for inter-chip spacing.

Result: oval width spread **0px**, ink centerd to within **±0.5px** (confirmed
twice, by ink bounding box and by luminance-weighted centroid, which agree). The
status pill is **24px narrower** (198 → 174).

> [!WARNING]
> **13, not 12, and the parity is the point.** GTK centers the label in the
> content box by an **integer** offset, so with an odd gap between the box and
> the glyph's 7px natural width it floors, and the glyph lands half a pixel
> left. At `min-width: 12px` all five chips measured
> **−0.51 · −0.11 · −0.74 · −0.53 · −1.14px**: a bias in the *same direction*
> on every one, which is the signature of a rounding rather than of a bad
> correction value. `13 − 7 = 6` divides evenly and it disappears. Keep
> `(min-width − 7)` even.

> [!CAUTION]
> **A shorthand later in the file silently beat the longhand correction.**
> `#custom-notification` carried `padding: 0 10px` in its color rule, ~100
> lines below its `padding-left`/`padding-right` correction. Same specificity,
> later wins, and a shorthand overrides both longhands, so the bell's optical
> correction was dead code for as long as both existed, with nothing on screen
> to say why the glyph sat off-center. One chip, one place for its padding.

**The chip margins are deliberately all still 1px.** With uniform boxes and
centerd glyphs the ink-to-ink gaps come out at **23 / 21 / 24 / 24 px**, a 3px
spread against the 9px that justified hand-tuning them in the first place, and
not worth closing: the volume ramp is three glyphs whose ink is **4.9 / 7.3 /
9.8px** wide, so two of those four gaps swing **±2.4px** with nothing but the
volume level. Tuning them to the pixel would be tuning to one screenshot of one
volume. The same caveat is why `pulseaudio`'s own correction is 1px rather than
an exact value: its offset is 0.00 / 0.40 / 1.62px depending on level.

End clearance inside the pill is **5px** each side (`#status` padding 4 + the
chip's 1px margin) against 2px between chips, measured symmetric (pill interior
`1736..1908`, end ovals `1741..1771` and `1873..1903`). It looks tighter than
that at 6× magnification because the pill's 16px corner radius curves away
beside the end chips; it is not clipped.

⚠ `#mpris` and `#privacy` are deliberately **out** of the uniform-box rule.
mpris prints a track title, so it can never share the 31px oval (a text chip is
legitimately wider than a glyph chip), and pinning a 31px floor on a member of
`group/indicators` argues with that pill's requirement to collapse to nothing.
privacy renders its own icon row and has no hover rule at all.

## Two GTK dialects, one desktop

This is the sharpest edge in the module. The stylesheets it links are **not all
the same language**:

| File | Toolkit | Checked with |
|---|---|---|
| `config/waybar/style.css` | GTK **3** | `Gtk 3.0` provider |
| `config/swaync/style.css` | GTK **3** | `Gtk 3.0` provider |
| `config/swayosd/style.css` | GTK **4** | `Gtk 4.0` provider |

Confirmed by linkage, not by assumption: `swayosd-server` pulls `libgtk-4.so.1`
while `waybar` and `swaync` pull `libgtk-3.so.0`. It matters because:

- GTK4 supports `var()` and custom properties; **GTK3 does not** (this is why
  most attractive swaync themes on GitHub cannot simply be copied in; a
  `tokens/variables.css` full of `var()` is the giveaway that a theme is GTK4).
- GTK3 rejects `transform`, `filter` and `text-transform` outright.
- **On an unknown property GTK3 discards the whole stylesheet** (including
  rules above the offending line), and the app falls back to raw Adwaita. GTK4
  drops only that declaration.

So validating a GTK3 file with a GTK4 parser (or the reverse) gives a confidently
wrong answer. Parse each against its own toolkit; see *Validating a change*.

## The waybar icons are fragile

`config/waybar/config` contains literal Nerd Font glyphs in the Material Design
private-use plane (U+F0000+). They are invisible in most diffs and easy to
destroy: an editor or script that is not UTF-8 clean will strip them and the
bar renders icon-less without erroring. After editing, check:

```bash
python3 -c "print(sum(1 for c in open('config/waybar/config',encoding='utf-8').read() if ord(c)>0xF0000))"
```

A healthy file reports 40+.

## Validating a change

A broken sway config leaves you at a black screen, so validate before logging in:

```bash
sway --validate -c config/sway/config
# Off a graphical session, which needs a backend hint:
env WLR_BACKENDS=headless sway --validate -c config/sway/config
```

`--validate` does more than parse: it checks that the background file actually
exists, and it reads `include`d files (errors name the included path and line).

Reload a running session without logging out:

```bash
swaymsg reload                    # sway + anything on exec_always
pkill -SIGUSR2 waybar             # waybar only
swaync-client --reload-config && swaync-client --reload-css
pkill -x swayosd-server           # restarted by exec_always on the next reload
```

**Parse a stylesheet before you ship it**, and against the right toolkit (see
*Two GTK dialects* above). A GTK3 file with one bad property renders as raw
Adwaita rather than erring, so "it still looked styled" is not evidence:

```bash
# GTK3 — waybar, swaync.  Swap 3.0 for 4.0 to check config/swayosd/style.css.
python3 - config/waybar/style.css <<'PY'
import sys, gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gio
p = Gtk.CssProvider()
p.connect("parsing-error", lambda _p, _s, e: print("ERROR:", e.message))
try:
    p.load_from_file(Gio.File.new_for_path(sys.argv[1]))
    print("parsed clean")
except Exception as exc:
    print("REJECTED —", exc)
PY
```

Under sway you can also verify the result rather than trusting it: `grim -c -g
"<x>,<y> <w>x<h>" out.png` captures a region with the cursor drawn, which is how
the tooltips and the swayosd overlay were checked. ⚠ The note that used to sit here (that `grim -g` takes
**global** coordinates while `swaymsg seat seat0 cursor set` takes
**output-relative** ones) was **wrong**, and believing it is the easy hour to
lose. Both are global; see the CAUTION block under *The hover ring* for the
man-page wording and the re-measurement.

## The clock is the center module, and the calendar is a real window

The clock sits in waybar's **`modules-center`**, where `sway/window` used to be.
Consequence, stated plainly because it has already misled two comments in
`config/sway/config`: **the window title is not displayed anywhere on this
desktop**: no titlebars, and now nothing in the bar either. Putting
`"sway/window"` back in `modules-center` restores it, and the clock then has to
move back to `modules-right`.

Left-clicking the clock opens `sway-calendar`.

### Why the calendar is a separate window and not waybar's

waybar's clock *can* render a calendar: `tooltip-format` accepts `{calendar}`,
and `actions.on-scroll-up: shift_up` flips months. That is what this used to do,
and it cannot be browsed, because **a GTK tooltip is hover-only and waybar has no
lever to open one on click or keep it open**:

- reaching for a month arrow moves the pointer off the clock, which dismisses the
  surface you are reaching into;
- scrolling to flip months works, but only while hovering; you are scrolling
  blind on something that disappears if you drift off it;
- a tooltip cannot take keyboard focus at all, so no key ever reaches it.

So it is a real surface of its own, a **layer-shell panel**, the same mechanism
waybar and swaync use, for the reasons in the next section. GNOME's shell calendar
is the model: month arrows, today picked out, adjacent months shown dimmed rather
than as blanks. It closes on Escape, on a second click of the clock, or on focus
loss once armed.

### It is a layer-shell panel, which is what stops it jumping

**First version was a plain xdg_toplevel (as the retired `sway-quickpanel` was), and that was the
wrong shape.** A Wayland client cannot position its own toplevel: there is no
`move()`; sway owns the position. So sway placed it mid-screen and a `swaymsg move
absolute position` dragged it under the clock a frame or two later, which is
**visible**: the calendar appeared in the middle of the screen and slid. That is
not tunable, only shrinkable, because the move can by definition only happen once
the surface already exists.

`zwlr_layer_shell_v1` expresses position as anchors and margins that the
compositor applies in the **initial configure**, so the first frame is already in
place. It is what waybar and swaync themselves use. Verified top edge y=**52**,
the same row as the control center, so the two line up when both are open.

It also deletes a pile of incidental machinery: no `for_window` rules, no `app_id`
criteria, no IPC round-trip, no retry loop, no output arithmetic, and no
`client.focused` border (a layer surface gets none), so the blue focus ring the
toplevel version had is simply gone.

```python
GtkLayerShell.init_for_window(win)                  # before the first map
set_layer(OVERLAY)          # not TOP — that is waybar's layer; stacking would be arbitrary
set_keyboard_mode(ON_DEMAND)  # not EXCLUSIVE, which would steal every key in the session
set_exclusive_zone(0)         # not -1: 0 respects waybar's zone, -1 slides under the bar
set_anchor(TOP, True); set_margin(TOP, GAP)
# anchoring NEITHER left nor right is what centers it; there is no "center" anchor
```

`GAP` is **0** because a layer surface's margins resolve against the **usable
area**, so waybar's 52px exclusive zone is already subtracted (no bar arithmetic),
and a tiled window starts at that same y, so any margin drops the calendar
below the window beside it. (It was 6, from a comment that put the zone at 46 by
omitting waybar's `margin-bottom`; see *Margins* above.)
`--anchor left|center|right` must match which module list holds the clock.

> [!CAUTION]
> **A layer surface fires a spurious `focus-in` → `focus-out` immediately after
> map, and a bare close-on-focus-loss handler therefore kills it before it
> draws.** Symptom: the script exits **0 instantly**: no window, no output, no
> error, nothing to grep for. The same handler is correct on an xdg_toplevel
> (an xdg_toplevel can, which is what the retired `sway-quickpanel` relied on),
> so the port to layer-shell is what broke it.
> Gating on "have we ever had focus" does **not** help: the spurious `focus-in`
> already set that. Traced with signal logging:
>
> ```
> SIGNAL: map-event
> SIGNAL: focus-in
> SIGNAL: focus-out, _had_focus= True     <- quits here
> ```
>
> Fix is a `FOCUS_ARM_MS` (500ms) arming delay: ignore focus events through the
> startup churn, then behave normally.

### It runs as a resident server, because spawn-per-click cannot feel responsive

Measured cold start of the one-shot version, exec to first pixel:

| stage | cumulative |
|---|---|
| python interpreter up | 35 ms |
| **gi imports** | **256 ms** |
| CSS + window build | 318 ms |
| first draw | **366 ms** |

**~260ms of that is fixed Python+GTK init that runs before any of the script's own
code**, so there was nothing in the calendar to optimize; a spawn-per-click design
sits permanently past the ~300ms where a click starts feeling sluggish. The window
is therefore built once by a resident server (autostarted from
`config/sway/config`, the same shape as `swayosd-server`) and a click just signals
it: **SIGUSR1 toggles visibility**.

The server costs ~55 MB RSS resident. A click costs little more than starting
Python (medians of 60 interleaved runs):

| | before the split | after |
|---|---|---|
| `python3 -c pass` | 16 ms | 16 ms |
| `sway-controlcenter` | 43 ms | 21 ms |
| `sway-calendar` | 30 ms | 22 ms |

The difference is compilation: Python never caches the bytecode of the script it
is given, so each click used to compile a whole panel in order to skip it.

> [!CAUTION]
> **The click must not import GTK.** The first version of this optimization
> reached the dispatch only after `import gi` and measured **~280ms per click**,
> i.e. no better than spawning a fresh calendar. So the scripts import nothing but
> `panels/server.py` until they know they are the server:
>
> ```python
> code = server.client_fast_path("sway-calendar", __doc__, sys.argv[1:])
> if code is None:
>     from panels import calendar_ui
>     code = calendar_ui.main(__file__)
> ```
>
> `--help` and the duplicate-`--server` decline are handled there too, so neither
> costs a GTK init.

Consequences worth knowing:

- **Escape and focus-loss hide the window, they do not quit**: quitting would throw
  away the pre-built window that makes the next click instant.
- **`show_panel()` re-derives today and re-arms the focus guard on every
  show.** A resident server easily outlives midnight, which would otherwise leave
  the cached `self.today` highlighting yesterday; and the post-map focus-out churn
  happens on *every* map, not just the first, so an un-rearmed guard would dismiss
  the second and later opens instantly.
- **`--anchor` now lives in two places.** The server owns the geometry and a
  signal cannot carry an argument, so the value in waybar's `on-click` applies
  *only* on the fallback path where no server was running. Change both together.
- **The autostart deliberately has no `pgrep` guard.** `pgrep -f sway-calendar`
  would match the `sh -c` running the line itself and never fire, the same
  self-match trap the `autotiling` comment records. The script guards itself with a
  lock instead (see *Clicking the clock again closes it*), which is what makes it
  safe under `exec_always` re-running on every reload. Verified: two consecutive
  `swaymsg reload`s leave exactly one resident server.

### The font is Cantarell, the one place here that is not IosevkaTerm

Everything else on this desktop is monospace because it shows aligned columns of
data. A calendar is UI chrome, and in a terminal face it reads as a printout:
cramped weekday headings, typewriter digits, a month name that looks like log
output. Cantarell is the desktop's actual UI font
(`gsettings get org.gnome.desktop.interface font-name` → `'Cantarell 11'`) and is
what GNOME's own shell calendar uses, which is what this is modeled on.

Alignment does not suffer: Cantarell carries `tnum` (verified in its `GSUB`), so
digits are tabular. `button.nav` keeps the Nerd Font; the chevrons are
`md-chevron_left/right` in Plane 15 and Cantarell has neither (verified against its
cmap).

> [!CAUTION]
> **GTK3's font-feature syntax is not the web's.** Measured against the real
> parser:
>
> | declaration | result |
> |---|---|
> | `font-feature-settings: "tnum" 1;` | **rejected**: `Junk at end of value` |
> | `font-feature-settings: "tnum";` | OK |
> | `font-variant-numeric: tabular-nums;` | **rejected**: not a valid property |
>
> And one bad property discards the **whole** stylesheet, so verify before
> shipping. Note `Gtk.CssProvider().load_from_data()` **raises `GError`** rather
> than merely emitting `parsing-error`, so a try/except is the check.

### Clicking anywhere off the panel dismisses it

**This required making the surface cover the whole usable area.** A layer surface
sized to the panel receives only the clicks that land *on* the panel; a click
anywhere else goes to whatever is underneath and the calendar never hears about it,
so it could not dismiss itself. The surface is therefore anchored on **all four
edges** with a transparent background, and the visible panel is a box inset within
it. Every click then arrives, and `_on_button_press` decides.

Consequences, all intended:

- **While open, the calendar is modal**: the dismissing click does not pass through
  to the window beneath. GNOME's shell popovers behave the same way.
- **The offsets moved off the surface and onto the box.** `GAP` / `EDGE_MARGIN` are
  now GTK margins on the panel widget, because surface margins would inset the
  *clickable region* instead. The surface's top edge is the usable area's top
  (waybar's zone already subtracted), so `GAP` 6 still lands the panel on y52,
  verified: visible panel top 52, allocation y 6 within the surface, therefore
  surface top 46.
- **The bar stays clickable.** `set_exclusive_zone(0)` means the surface starts at
  46, and waybar occupies 0-45, so the clock still receives its own clicks and the
  toggle keeps working. That is the number to check if the clock ever goes dead.
- **The window background must be transparent and the *box* opaque**, or the panel
  paints the entire screen. `Gdk.Screen.get_rgba_visual()` is non-null and the
  screen is composited here, so `background-color: transparent` on `window` is
  enough.

> [!CAUTION]
> **Hit-test against the panel's allocation, not "did a child handle it".** The
> panel's own 12px padding is not a child: a `Gtk.Box` has no event window, so a
> click on the padding arrives at the toplevel handler exactly like a click on the
> wallpaper. Only geometry separates them, and dismissing on a click just inside
> your own border feels broken. Single left clicks on the day and nav buttons never
> reach the handler: the buttons consume them. Right, middle and double clicks do
> reach it, in the *button's* coordinates, so the handler converts them first.

> [!NOTE]
> The `CSS` constant is a Python **bytes** literal, so it must stay pure ASCII:
> a warning glyph inside it fails at import with `bytes can only contain ASCII
> literal characters`, which `py_compile` *does* catch but only after you have
> written it. GTK3 CSS comments are also C-style: a `#` line in there is a parse
> error, and one bad token discards the whole stylesheet. Keep prose in Python
> comments outside the literal.

### Clicking the clock again closes it

**This needs an explicit single-instance check and cannot be left to focus-out.**
waybar's surface requests no keyboard focus, so clicking the clock does not
deliver a focus-out to the calendar; an early version just stacked a second
calendar on top of the first. The resident server holds an `flock` on a pidfile in
`$XDG_RUNTIME_DIR`, and a click that finds the lock taken sends the pid in it
**`SIGUSR1`**, which toggles visibility.

- **The lock says who the server is, not the pid**, so a pidfile left by a crash is
  harmless: the lock is free, and the click starts a fresh server. The file is
  never removed, because deleting a locked file would let two servers each hold a
  lock on a different one.
- **The lock is taken before GTK is imported.** Writing the pidfile only once the
  window was built left some 300 ms in which a second start did not see the first.
- **`SIGUSR1` is ignored until the real handler is installed**, and across the
  `execv` respawn. Its default action is to kill, so a click landing in either
  window would otherwise have ended the server.

Verified: open → close → open → close, and exactly one resident server across
repeated `swaymsg reload`s.

The clock's `tooltip` is now `false`. Keeping both was considered and rejected:
two calendars, one of which vanishes when you try to use it, is worse than one
that works. It also removes a second problem for free: a clock tooltip is its own
surface and overlapped the swaync panel, exactly as `custom/notification`'s did.

| Input | Action |
|---|---|
| click the arrows | previous / next month |
| scroll wheel | previous / next month, one per notch |
| touchpad scroll, or a virtual pointer that sends no notches | previous / next month, one per 1.0 of accumulated scroll delta |
| **Shift** + scroll | previous / next **year** |
| `PageUp` / `PageDown` | previous / next month |
| `Shift+PageUp/PageDown` | previous / next year |
| arrow keys | move the selected day, crossing month boundaries |
| `t`, or click the title | back to today |
| `Escape` | close |

> [!IMPORTANT]
> **First weekday is a constant, and that is not laziness.** glibc has the answer
> in `_NL_TIME_FIRST_WEEKDAY`, but Python's `locale` module cannot reach it:
> `nl_langinfo()` validates its argument against Python's own table, so the glibc
> item numbers (`(LC_TIME << 16) | 17`) do not get through: they land on
> unrelated entries and return abbreviated **month** names. Measured: item
> `0x20011` returned `'Apr'`. Do not re-derive this. The default is Sunday (this
> desktop is `en_US`); override with `SWAY_CALENDAR_FIRST_WEEKDAY=monday|sunday`.
> Day and month *names* are locale-aware, via `setlocale(LC_TIME, "")`.

> [!CAUTION]
> **`gi.require_version` must pin `Gdk` as well as `Gtk`.** Without it Gdk is
> resolved first, finds no requirement, loads the newest on the system (GTK **4**),
> and then `require_version("Gtk", "3.0")` fails with `RepositoryError: Requiring
> namespace 'Gdk' version '3.0', but '4.0' is already loaded`. `py_compile` does
> **not** catch it; this file shipped with that bug until its first real run, and
> a test harness importing the module hit the same thing from the other side.

> [!TIP]
> **Two traps when testing this from a script rather than by hand.**
> - **`pkill -f sway-calendar` kills your own shell.** `-f` matches full command
>   lines and yours contains the string. Use `swaymsg '[app_id="sway-calendar"] kill'`.
>   Same self-match trap the `autotiling` comment in `config/sway/config` records.
> - **`swaymsg -t get_tree` rects are GLOBAL; screenshots are output-local.**
>   `eDP-1` is at global y=120 here, so cropping a window's tree rect out of a
>   `grim` capture needs y−120. Getting it wrong crops a band of terminal and
>   looks like the window rendered without its header.
>
> Synthetic clicks via `swaymsg seat - cursor press button1` report
> `"success": true` but did **not** activate GTK buttons here, even with the
> pointer walked in via `cursor move`. Verify the widgets by emitting `clicked`
> and feeding `Gdk.EventKey` to the handler instead; that is what the checks in
> *Validating a change* do.

## Notifications: swaync, with mako as fallback

> [!WARNING]
> **`swaync-client` BLOCKS when no daemon is running; it does not fail.** This
> caused a real outage: the autostart line read
> `if swaync-client --reload-config; then …; else swaync; fi`, on the assumption
> that the reload fails when nothing is listening. It does not. It prints
> `Could not connect to CC service. Will wait for connection...` and waits
> forever, so the `else` is unreachable and **swaync never starts at all**,
> observed still hung 24 minutes into a fresh session. Symptom: the control
> center "stops opening" and the waybar bell does nothing, silently.
>
> The condition must be `pgrep`, never the client's exit code:
>
> ```
> exec_always sh -c 'command -v swaync >/dev/null 2>&1 || exit 0; if pgrep -x swaync >/dev/null 2>&1; then swaync-client --reload-config -sw && swaync-client --reload-css -sw; else swaync & fi'
> ```
>
> Two further traps in the same two lines:
> - **`-sw` does not start swaync.** Its help is *"Doesn't wait when swaync
>   hasn't been started"*: it opts out of the blocking wait and gives up. The
>   waybar bell's `-sw` cannot recover a dead daemon; that is the autostart's job.
> - **`-sw` must FOLLOW the action flag.** `swaync-client` takes exactly one
>   option, so `-sw --reload-config` prints its usage and exits **0**, a silent
>   no-op that looks like success. `--reload-config -sw` is correct.

swaync is the active daemon. mako stays installed and its config stays managed,
but mako 1.10 has **no fade, animation, transition or opacity option of any
kind**, so notifications can only blink out instantly, which is why it lost. To
switch back, replace the swaync line in the autostart block with:

```
exec_always makoctl reload || mako
```

> [!NOTE]
> `mako`'s built-in `default-timeout` is `0`, meaning *never expire*. With no
> mako config present at all, every notification stays on screen until clicked.
> `config/mako/config` exists primarily to fix that.

If your distro packages `mako.service` / `swaync.service` as
`WantedBy=graphical-session.target`, mask them: that target is reached by GNOME
too, so they fire and fail on every GNOME login. Sway starts the daemon itself:

```bash
systemctl --user mask mako.service swaync.service
```

Debian's `poweralertd.service` starts in GNOME sessions the same way. It works
there, so you get its battery notifications beside GNOME's own; mask it too if
you do not want both. Sway runs the program directly and does not need the unit.

⚠ **Do not mask `waybar.service`.** Sway starts the bar through that unit. The
one linked from this repo replaces the packaged one and has no `[Install]`
section, so GNOME does not start it.

## One destination: a readout left-clicks to the surface that can operate it

That is a rule, not four independent choices; keep it when adding a readout.

It began as something stricter: *every* readout ran `swaync-client -t -sw`, on the
reasoning that if the numbers live one click away (see *The bar shows almost no
numbers*), that click has to be predictable, and a cluster where each glyph opens
a different tool reintroduces the friction the restrained bar removes.

That reasoning was sound while swaync was the only panel. `sway-controlcenter`
broke the tie by being able to *act*: it carries a real volume slider, a sink
picker and the wifi picker. Sending the speaker glyph past it to a notification
list is the surprise. So the rule now splits by capability, which is just as
predictable and answers the question the click was actually asking:

**A readout with a control surface opens it. A readout with only a number opens
the panel that holds the number.**

| module | left | middle | right |
|---|---|---|---|
| `pulseaudio` | `sway-controlcenter`: slider + sink picker | swaync | `pavucontrol` |
| `network` | `sway-controlcenter`: the wifi picker | swaync | `nm-connection-editor` |
| `battery` | swaync: nothing to operate, and it holds the percentage | — | — |
| `custom/notification` | swaync: it *is* the swaync button | — | DND toggle |
| `clock` | `sway-calendar` | — | — |

Secondary buttons are still the **only** route to those tools from the bar, so
none of them is interchangeable.

Two things not to undo by accident:

- **`nm-connection-editor` moved to right-click; it was not dropped.** It is what
  justifies `network-manager-gnome` in `swayPackages`, so check there before
  deleting that line. nm-applet's *other* job (being NetworkManager's secret
  agent, i.e. the wifi password prompt) is independent of any click and comes
  from the `exec nm-applet` line in `config/sway/config`.
- **`idle_inhibitor` is deliberately exempt.** It is not a readout; it toggles a
  Wayland object it holds on waybar's own surface (see the `modules-right`
  comment), so sending it to the control center would break the one thing it does.

`battery` had no click action at all before, so nothing was displaced there.

## The control hub (what used to be "the notification bell")

`custom/notification` is the **last** entry in `modules-right` and its glyph is
`md-tune` (U+F062E, two horizontal sliders), the same shorthand macOS uses for
Control Center. It stopped being "notifications" when it took the corner: behind
it are the volume and brightness sliders, the system readouts, the session
actions and the notification list. DND swaps to `md-weather_night` (U+F0594),
the crescent macOS uses for Focus. Unread count still reads out via `{icon}{}`.

Moved *into* the panel: **power** (it was already there: swaync's buttons-grid
ran the same `sway-powermenu`, so the bar entry was a second door to one room)
and the **hardware readouts** (now the `system-stats` widget).

Deliberately **left on the bar**: `idle_inhibitor`. It is not a readout; it is
the thing that actually holds the Wayland `zwp_idle_inhibitor_v1` object on
waybar's own surface. A swaync button can only run a shell command and nothing
on `PATH` holds that object; the nearest shell equivalent (killing `swayidle`)
would also drop `before-sleep "$lock"`, so a lid-close suspend would stop locking
the screen. Correct where it is.

`custom/power` is still **defined** but out of `modules-right`; re-adding it is
one array entry, and its comment is the only written copy of the
`$HOME`-not-a-bare-name / GDM-PATH trap.

### ✅ RESOLVED: the "disjointed corners" at the top right of the panel

**There were two independent causes, and the one you actually see in normal use
was the waybar tooltip, not the window border.** Both are fixed:

| cause | fix | measured |
|---|---|---|
| waybar's `custom/notification` **tooltip** rendering over the panel's corner | `"tooltip": false` in `config/waybar/config` | tooltip px over the corner **458 → 0** |
| `client.focused`'s border/indicator exposed by the panel's **corner radius** | `border-radius: 0` (all four corners) in `config/swaync/style.css` | leaks per corner **7/3/30/0 → 0/0/18*/0** |

<sub>* the residual 18 is a 1px edge bleed, not a corner cut-out; see below.</sub>

> [!IMPORTANT]
> **The border half of this was superseded on 2026-08-09: the panel is rounded
> again at 16px** (`config/swaync/style.css`), matching fuzzel, the waybar pills
> and `sway-calendar`. The tooltip fix stands unchanged; that was always the
> cause you actually saw.
>
> Two changes since killed the border half. `hide_edge_borders --i3 smart` means
> a single-window workspace has **no border under the panel at all**, and the
> panel's drop shadow dims the ~5px band just outside its edge (precisely the
> band a radius exposes), so the border arrives in the cut-out pre-dimmed
> instead of undimmed. Re-measured with the worst case rebuilt deliberately (two
> windows so borders return, rightmost focused so `#89b4fa` runs the full height
> at x=1908-1909 under the panel edge): bright pixels per corner are **0/0/0/0
> at radius 16**, identical to squared, peaks 76/76/65/65 vs 76/78/56/56. The
> shadow does it: same column, panel open vs closed, y≤50 is untouched while
> y=54 goes (133,175,243) → (67,69,88).
>
> The measurement tables below are still correct **for the geometry they were
> taken in**: margins were `top 14 / right 8` then and are `top 5 / right 10`
> now, and `usable_area.y` is **52** (waybar `height 40 + margin-top 6 +
> margin-bottom 6`), not the 46 used below, which puts the panel top at y=57 and
> the window's top border at y=52-53, i.e. *above* the panel, not under it.
> Re-derive before reusing a number from here.
>
> ⚠ **Confirm the panel is open before believing a clean corner measurement.** A
> closed panel measures zero leaks in all four corners and is indistinguishable
> from a pass; `swaync-client --reload-css` can leave it closed. Assert
> `swaync-control-center` is in `swaymsg -t get_outputs` → `layer_shell_surfaces`
> first. That produced a false pass during this very change.

**The tooltip is the one that mattered, and it hid the real story for months.**
`custom/notification` had `"tooltip": true`, commented as showing swaync's own
text ("3 Notifications"). That field is **empty when idle**, which is most of the
time, and waybar then falls back to rendering the module's *own label*, so the
tooltip was a rounded box containing nothing but a copy of the md-tune glyph you
were already pointing at. A GTK tooltip is its own surface and is **not** confined
to waybar's 40px height: this one drew at x≈1855-1910, **y≈46-93**, straight over
the control center's top-right corner and part of "Clear all". Its rounded corners
meeting the panel's edge is precisely the "two corners that don't line up" look.

And it was not an edge case: **it was the default view of the panel.** Opening
the control center by clicking that button leaves the pointer parked on it, so the
tooltip was on screen *every time the panel was opened by hand*. It vanished only
when opening via `$mod+n` or after moving the mouse, which is exactly what every
diagnostic screenshot did, which is why the region kept measuring clean while
the artifact was plainly visible in use.

> [!TIP]
> Other modules' tooltips can overlap the panel too; the clock's lands in the
> same band. That one is left alone: it carries a real calendar, and the clock is
> not the button that opens the panel, so you have to go out of your way to see
> them together. The rule is only that **the module which opens the panel must
> not have a tooltip.**

The rest of this section is the border half. Three of the four things previously
written about it were wrong, and the corrections are the valuable part.

**The geometry, which is simple and was not.** ⚠ *The numbers in this block are
the ones in force when the border half was investigated, and both have since
changed; see the [!IMPORTANT] note at the top of this section. The zone is now
**52** (the `margin-bottom 6` term was missing), and the gaps are `outer 2` /
`top -8`, putting a window's top edge at 52.* As measured then:

```
panel top edge y  =  46 + control-center-margin-top      (linear, no clamp)
window top edge y =  46 + gaps outer 4 + gaps inner 8  =  58
```

The focused window's 2px `client.focused` border therefore occupies rows
**y=58-59**, and its right border occupies **x=1906-1907** (window rect
`x=12 w=1896`, confirmed via `swaymsg -t get_tree`).

**What was actually wrong with the panel, and what was not:**

- ❌ *"`control-center-margin-top` clamps the panel at y=58 for any value ≥14."*
  It does not clamp at all. Measured: 0→47, 2→49, 4→51, 6→53, 8→55, 10→57,
  14→61, exactly linear. The old measurement was reading **the window's border
  row at y=58**, which never moves, so every margin value looked the same.
  ⚠ **Identify the panel by its color** (`@panel` over dark content reads
  `(24,24,36)`) **and across a wide row run, not one column.** A single-column
  probe at x=1700 manufactured a *second* fake clamp later in this same work
  (margins 6 and 8 both reporting y=60); the row-wide test
  (`>300 panel-colored px across x=1500..1900`) is what gave the clean line
  above. Two different bad measurements, same wrong conclusion.
- ❌ *"At margin 8 the panel intruded into waybar's exclusive zone."* At 8 the
  panel top is y=55, well *below* the boundary at 46.
- ❌ *"14 is the right value, because it keeps the panel clear of the border
  rows so the corner radius cannot leak them."* True while a corner was rounded,
  **obsolete now that all four are square.** There is no cut-out, so the panel
  just covers the border uniformly, and covering it is *better*: at 14 a bright
  blue line sat in the gap between bar and panel (y=58 reads **177** in blue); at
  5 the panel covers it and it reads **49**. See *Margins* below for the values
  that replaced it.
- ❌ *"A straight-edged stub pokes out of the rounded corners."* That shape was
  a **GTK tooltip**; see the caution below. With the pointer parked away, row
  y=58 is continuous full-strength `#89b4fa` `(137,180,250)` across the whole
  screen, and under the open panel it is a smooth gradient (250 → 177 under the
  body, easing back to 218 at the corner) with no discontinuity anywhere.
- ✅ *"It is sway's own window decoration, not drawn by swaync."* Correct, but
  it was the **indicator**, not the border: an ~11px cream patch at
  x=1906-1907, y=60-67, peak `(204,187,185)`, i.e. `client.focused`'s
  `indicator` `#f5e0dc` on the window's right border. The left corner has no
  equivalent because the window's left border is at x=12, nowhere near the
  panel.

**The sign was backwards.** This used to be written up as "a translucent panel
with rounded corners *reveals* what is behind the cut-out". In fact `@panel` is
94% opaque and is what **conceals** that border, dimming it from
`(245,224,220)` to `(36,35,47)` everywhere it covers it. The radius leaves the
first few rows uncovered, and those are the tick. Which is why **both margin
levers make it worse, measured**:

| change | cream px in corner | peak |
|---|---|---|
| `margin-top 14`, `margin-right 8` | 11 | 204 |
| `margin-right` 14 / 16 / 20 | 60 | 218 / 221 / 224 |
| `margin-top 26` | indicator exposed 15px instead of 7 | — |

Squaring covers those rows instead of moving them, which is why it works, and it
had to be applied to **all four** corners, not just the top two.

**Squaring only the top was an incomplete fix.** The first pass reasoned that the
bottom corners were far from any border, on the assumption that the panel is
`control-center-height` tall. It is not:

> [!IMPORTANT]
> **`control-center-height` is inert while `fit-to-screen: true`.** Measured at
> 300, 600 and 900: the panel is **1130px** every time (y=61..1190), filling the
> output minus the margins. So `"control-center-height": 600` describes nothing;
> do not reason about the panel's extent from it.

At 1130px the panel's bottom edge (y=1190) sits just past the window's bottom
border (y=1186-1187), so the bottom corners clipped it under exactly the same
geometry as the top. That exposure was measured, judged "faint enough to keep the
rounding", and it was still plainly visible in use as a bright block welded to a
rounded corner. **The mismatch is what the eye catches, not the brightness**: a
straight bright segment against a curve reads as a defect at a fraction of the
contrast that the same segment needs to be noticed against a straight edge. Pixel
counts are the wrong metric for deciding whether to keep a radius.

Bright pixels strictly inside the panel, per corner:

| `border-radius` | top-right | bottom-right | bottom-left | top-left |
|---|---|---|---|---|
| `18px` (original) | 7 | 3 | 30 | 0 |
| `0 0 18px 18px` (first pass) | 0 | 3 | 30 | 0 |
| **`0`** (shipped) | **0** | **0** | **18** | **0** |

The bottom-left residue of 18 is **not** a corner cut-out: it is the border
bleeding through the panel's own `1px solid @surface0` edge at x=1443, a 1px-wide
effect no radius change can reach. Every actual cut-out leak is zero.

At full height against the screen's corner the squared panel read as a docked
sidebar, and inner elements kept their own radius so it still felt soft. *(That
was the shipped look until 2026-08-09; the outer edge is now rounded at 16px
again; see the note at the top of this section.)*

> [!TIP]
> **Parse the stylesheet with the real GTK engine before trusting a reload.** One
> bad property discards the *entire* file (see the header of
> `config/swaync/style.css`), so a radius edit that silently broke something else
> would present as "the panel looks like a stock GTK dialog", not as an error.
> The one-liner in that header returns `NONE` for the shipped file; `swaync-client
> --reload-css` then confirms `CSS reload success: true`.

### Margins: the panel is a sibling of the bar island, and both values are derived

Squaring the corners removed the constraint that had pinned `margin-top` at 14,
which freed the panel to sit where it belongs relative to the bar. It had been
hanging **17px** below the island with the window's bright blue border line
stranded in the gap. Both margins are now derived from the bar's own geometry in
`config/waybar/config`; **re-derive them if that changes**:

**Superseded 2026-08-09: the margins are now zero-ish, and that is the fix, not
a regression.** The panel is aligned to the *tiled window*, edge for edge:

| value | why |
|---|---|
| `control-center-margin-top: 0` | Panel top y=**52** = the window's top edge. `usable_area.y` is already 52 and a tiled window starts at exactly 52 (`gaps top -8` cancels `gaps inner 8`), so any margin here is pure surplus that drops the panel *below* the window beside it. |
| `control-center-margin-bottom: 10` | Panel last row y=**1189** = the window's last row; matches the 10px screen-edge gap windows get. |
| `control-center-margin-right: 10` | Right edge x=**1909** = the window's right edge, and 10 *is* waybar's `margin-right`. One shared inset. |

`panel top y = usable_area.y + margin-top`, linear, no clamp.

> [!WARNING]
> **The old derivation on this page was arithmetically stale, and that is why
> both panels sat low.** It read `panel top y = 47 + margin-top` (table 0→47,
> 2→49 … 14→61) and picked 5 to land on y=52. The real zone is **52**: waybar's
> exclusive zone is `height 40 + margin-top 6 + margin-bottom 6`, and the
> **margin-bottom was the term left out**. So 5 landed the panel on y=57, five
> pixels below the window. `sway-calendar` carried the identical error with the
> identical cause (`GAP = 6`, comment claiming "waybar's 46px (height 40 +
> margin-top 6)", landing on y=58); it is now `GAP = 0`.
>
> **Measure the usable area; do not recompute it from the bar's parts.** The
> exclusive zone includes *both* waybar margins, which is the term that keeps
> getting dropped. Verified after the fix: window top, swaync top and calendar
> top all read **y=52**, and swaync's last row is **y=1189**, the window's.

> [!WARNING]
> **Do not reach for the margins to fix a corner artifact while any corner is
> rounded.** `@panel` is 94% opaque and is what *hides* the window border, so
> moving the panel off it restores the border to full strength. With `18px`
> corners, `margin-right` 14/16/20 took the top-right corner from 11 cream pixels
> to **60**, and `margin-bottom: 20` took the bottom-right from 3 to **60**.
> Square the corner instead; then the margins are free for layout.

### The window border itself: `hide_edge_borders --i3 smart`

Squaring the corners stopped the border *leaking through* the panel, but the
border was still there: a bright `#89b4fa` frame around the whole screen,
**2876 pixels along the top edge alone**, and against a panel whose outer edge was
deliberately quiet it was the loudest thing on screen. It kept reading
as an outline attached to the panel. `hide_edge_borders --i3 smart` in
`config/sway/config` takes it to **0**, verified with the panel both open and
closed, and `sway --validate` exits 0.

> [!IMPORTANT]
> **This did NOT need a patched sway, and that was the first instinct.** Before
> reaching for a source build, check whether a config directive already does it,
> measured live with `swaymsg` (which applies at runtime and is reverted by
> `swaymsg reload`, so it costs nothing to try):
>
> | setting | border px, top / bottom / left |
> |---|---|
> | baseline | 2876 / 2876 / 2260 |
> | `hide_edge_borders --i3 smart` | **0 / 0 / 0** |
> | `default_border none` | 0 / 0 / 0 |
>
> A fork would have meant carrying a fourth local build and re-patching it on
> every upstream release, for what one directive does. **The one thing here that
> genuinely cannot be done in config is rounding the window's own corners or
> blurring behind it**: plain sway has neither at any setting, and that needs
> **swayfx** (a fork, not a patch to sway). That is the only reason to build.

⚠ **`--i3` matters**, and `smart_no_gaps` is the wrong value: it additionally
requires gaps to be zero, and `gaps inner 8` / `outer 4` mean it would never
trigger. What it costs is recorded at the directive itself: with one window per
output on multi-monitor there is now no border anywhere, so it can no longer tell
you which *screen* has focus. Chosen knowingly over the two alternatives below.

Levers **not** taken, in case the call is ever revisited:

- **Dim the border instead of hiding it**: recolor `client.focused`'s border
  and indicator to a dark surface tone (`#313244`). Quiets the frame without
  hiding anything, so the multi-monitor focus cue survives. This is the
  non-destructive fallback if losing that cue turns out to matter.
- **Match the indicator to the border**: `client.focused` indicator
  `#f5e0dc` → `#89b4fa`. Was the minimal fix for the *corner tick* specifically,
  back when the corners were still rounded; superseded by squaring them.
- `default_border none`: no borders in any layout, including while tiling.

> [!CAUTION]
> **Control the cursor position deliberately when screenshotting the bar, and
> take shots BOTH ways.** Parking it away isolates the compositing question, but
> it also removes the tooltip, i.e. the thing the user is actually complaining
> about. Every diagnostic shot in this investigation was taken cursor-parked, so
> the tooltip never appeared in any of them and got written off as a measurement
> artifact rather than the defect. A shot that does not reproduce the user's view
> is not evidence about the user's view. Park with
> `swaymsg "seat - cursor set 960 600"`; reproduce with the cursor on the button.

> [!CAUTION]
> **`cursor set` does not reliably produce GTK `:hover` or a tooltip; walk the
> pointer in with `cursor move`.** After waybar reloads on `SIGUSR2` its new
> widgets do not pick up a pointer that has not moved since, so an absolute warp
> lands the cursor on a button that never enters the hover state. This produced a
> **false pass** on the tooltip fix: zero tooltip pixels, because no enter event
> ever fired. The reliable recipe, and the proof it worked:
>
> ```sh
> swaymsg "seat - cursor set 1884 60"                       # below the target
> for i in $(seq 7); do swaymsg "seat - cursor move 0 -5"; sleep 0.12; done
> sleep 2.5                                                 # past the tooltip delay
> ```
>
> ⚠ **`cursor set` and `grim -g` DO NOT USE THE SAME COORDINATE SPACE, and the
> numbers above are right; do not "correct" them.** `grim -g` takes GLOBAL
> coordinates, so capturing the bar needs the output's offset (`0,120` here);
> the cursor commands do NOT take that offset, so the bar is at y≈26 for them.
> Adding the offset to a `cursor set` puts the pointer 120 px below the bar,
> where it hovers nothing, and the failure is silent, because `cursor set`
> still returns `success: true`. Cost real time here: it looked exactly like
> "hover is broken", including on modules whose `:hover` had worked for months,
> and briefly implicated `seat -` (which is fine; `seat -` and `seat seat0`
> behave identically). Sweep y and watch for the reaction if in doubt.
>
> **Always assert the hover state itself**, or you cannot tell "tooltip
> suppressed" from "pointer never arrived": count waybar's blue `:hover`
> underline inside the pill (y=34-41, `B > 120 and B > R + 40`). It must be
> non-zero. Hovering a module with a *known-good* tooltip (the clock) is the
> control that proves tooltips work at all in that session.

> [!CAUTION]
> **Do not measure this with an exact RGB match.** That is what produced a wrong
> "artifact is gone" conclusion during this work. The panel's `box-shadow`
> alpha-blends whatever is behind it, so counting pixels equal to exactly
> `#89b4fa` reads **0** while the line is plainly on screen. Compare crops, or
> match on hue/ratio, not equality. The check that finally worked was "warm
> pixels in the corner box": `R > 150 and R > B` over x=1898-1913, y=58-95;
> it separates the cream indicator from both the blue border and the panel.

> [!TIP]
> **`grim -g` coordinates are NOT screenshot coordinates.** `eDP-1` is at
> **y=120** in the global space, so a region captured with `grim -g` is the
> screenshot's y **+120**. Getting this wrong silently captures a different row
> and looks like the panel moved between shots; it cost real time here. Take a
> full-screen `grim` and crop in Python instead; check with
> `swaymsg -t get_outputs`.
