package modules

import (
	"bytes"
	"context"
	"debug/elf"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strings"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

type SwayModule struct{}

func (SwayModule) Name() string { return "sway" }

func (SwayModule) Unsupported() string { return linuxOnly() }

func (SwayModule) Links() core.LinkSet {
	if core.IsMac() {
		return nil
	}
	return core.LinkSet{
		{Src: core.ConfigPath("sway", "config"), Dst: core.XDGTarget("sway", "config")},
		{Src: core.ConfigPath("waybar", "config"), Dst: core.XDGTarget("waybar", "config"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("waybar", "style.css"), Dst: core.XDGTarget("waybar", "style.css"), Policy: core.PolicySeed},
		// waybar's supervisor. A FULL REPLACEMENT for the packaged unit, not a
		// drop-in: the vendor unit carries Requisite=graphical-session.target,
		// that target is inactive under gdm-wayland-session + swayfx, and an
		// empty `Requisite=` in a drop-in is not honored, so every start fails.
		// It exists because waybar segfaults in libglibmm every week or two
		// (upstream Alexays/Waybar#2065) and as a bare exec_always child
		// nothing restarted it -- the bar was once gone for 21h.
		//
		// ⚠ config/sway/config's autostart calls `systemctl --user
		// reload-or-restart waybar.service`, so this link is NOT optional on a
		// sway box: without it that line fails and there is no bar at all.
		{Src: core.ConfigPath("systemd", "user", "waybar.service"),
			Dst: core.XDGTarget("systemd", "user", "waybar.service")},
		// Restarts swayidle, which locks the session. config/sway/config runs
		// swayidle itself when this link is missing.
		{Src: core.ConfigPath("systemd", "user", "swayidle.service"),
			Dst: core.XDGTarget("systemd", "user", "swayidle.service")},
		// swaync is the active notification daemon. mako stays installed and
		// managed as a one-line fallback (see the autostart block in
		// config/sway/config) — mako cannot animate, which is why it lost.
		{Src: core.ConfigPath("swaync", "config.json"), Dst: core.XDGTarget("swaync", "config.json"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("swaync", "style.css"), Dst: core.XDGTarget("swaync", "style.css"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("mako", "config"), Dst: core.XDGTarget("mako", "config"), Policy: core.PolicySeed},
		// swayosd's overlay. Linked because its upstream default colors come
		// from the system GTK theme, which renders a light pill on this dark
		// desktop. ⚠ That file is GTK4 CSS, unlike every other stylesheet this
		// module links — see its header before editing.
		{Src: core.ConfigPath("swayosd", "style.css"), Dst: core.XDGTarget("swayosd", "style.css")},
		// The launcher behind $mod+d. Unstyled until this file existed, which
		// left the one surface you summon and look straight at running on
		// upstream's Solarized defaults and the icon-less `hicolor` theme.
		{Src: core.ConfigPath("fuzzel", "fuzzel.ini"), Dst: core.XDGTarget("fuzzel", "fuzzel.ini")},
		// ⚠ GTK appearance, and it takes TWO files plus a `gsettings` line in
		// config/sway/config — none of the three covers the others. GTK3 apps
		// (pavucontrol, nm-connection-editor, blueman-manager: everything the
		// bar hands off to) read settings.ini; plain GTK4 apps read the GTK4
		// one; libadwaita apps ignore both and ask the portal, which is what
		// the gsettings line feeds. Miss one and that class of app opens white
		// against a dark desktop. Full reasoning in the files' own headers.
		//
		// Note the destination BASENAMES differ from the sources: GTK requires
		// `settings.ini` under a version-named directory, so the repo names
		// them by version to keep both readable side by side in config/gtk/.
		{Src: core.ConfigPath("gtk", "gtk3-settings.ini"), Dst: core.XDGTarget("gtk-3.0", "settings.ini"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("gtk", "gtk4-settings.ini"), Dst: core.XDGTarget("gtk-4.0", "settings.ini"), Policy: core.PolicySeed},
		// Portal routing is per-desktop and keyed on XDG_CURRENT_DESKTOP, so
		// this file only takes effect under sway and leaves GNOME's portals
		// alone. Managed here so `diff`/`status` see it like any other link.
		{Src: core.ConfigPath("sway", "sway-portals.conf"), Dst: core.XDGTarget("xdg-desktop-portal", "sway-portals.conf")},
		// Session picker behind waybar's power button. Lives in ~/.local/bin
		// like the devtools scripts so waybar can name it without a path.
		{Src: core.ConfigPath("sway", "sway-powermenu"), Dst: core.HomeTarget(".local", "bin", "sway-powermenu")},
		// Month calendar behind the clock (waybar's center module). A real
		// window, not a tooltip: waybar's clock renders {calendar} only in its
		// tooltip, which is hover-only and cannot be browsed.
		{Src: core.ConfigPath("sway", "sway-calendar"), Dst: core.HomeTarget(".local", "bin", "sway-calendar")},
		// Brightness with a floor and a 0-100 user scale, behind the
		// XF86MonBrightness keys. Not swayosd-client directly: 0.1.0 has no
		// minimum and will take the panel to black.
		{Src: core.ConfigPath("sway", "sway-brightness"), Dst: core.HomeTarget(".local", "bin", "sway-brightness")},
		// SwayFX effects, applied over IPC from an exec_always. NOT config
		// directives: the sway config is shared by all three GDM sessions and
		// plain sway fails the whole config load on an unknown command, so
		// putting `blur enable` in it would nag on every fallback login.
		{Src: core.ConfigPath("sway", "sway-fx"), Dst: core.HomeTarget(".local", "bin", "sway-fx")},
		// The animated 1-9 workspace row. A resident server feeding nine
		// `tail -F` clients, one per waybar module — waybar's own
		// sway/workspaces cannot render a traveling highlight, because it
		// derives every button's class from sway state and an intermediate
		// workspace is never "anything".
		{Src: core.ConfigPath("sway", "sway-workspaces"), Dst: core.HomeTarget(".local", "bin", "sway-workspaces")},

		// dwm-style monocle mode ($mod+m). A resident server plus the client
		// half the runtime keybindings call — sway has no monocle layout, and
		// `fullscreen` alone cannot be one because every focus command is a
		// no-op while a window is fullscreen. Measured, and written up in the
		// script.
		{Src: core.ConfigPath("sway", "sway-monocle"), Dst: core.HomeTarget(".local", "bin", "sway-monocle")},

		// The Quick Settings surface: wifi, bluetooth, sound and brightness, behind a
		// left click on the bar's network or volume glyph and $mod+i. It
		// REPLACED sway-quickpanel, whose sliders duplicated swaync's — see
		// swayLegacyScripts for the stale links that retirement leaves behind.
		// Talks to NetworkManager over D-Bus rather than shelling out to nmcli,
		// so a wifi password never reaches a command line where /proc would
		// publish it.
		{Src: core.ConfigPath("sway", "sway-controlcenter"), Dst: core.HomeTarget(".local", "bin", "sway-controlcenter")},

		// The session's StatusNotifierWatcher, so the bar can carry a tray at
		// all. waybar 0.12.0 cannot drop an individual item and nm-applet
		// publishes a permanently-Active one it must keep publishing (it is
		// NetworkManager's secret agent), so the filtering happens one layer
		// down, in the broker both of them talk to.
		{Src: core.ConfigPath("sway", "sway-tray-filter"), Dst: core.HomeTarget(".local", "bin", "sway-tray-filter")},

		// Wraps a waybar on-click so it opens on the bar the user clicked
		// rather than the previously-focused output, given the local waybar
		// build with config/sway/waybar-onclick-output.patch (which threads
		// WAYBAR_OUTPUT_NAME into on-click env). Degrades to a plain exec on
		// an unpatched waybar, so the same config works either way.
		{Src: core.ConfigPath("sway", "sway-bar-click"), Dst: core.HomeTarget(".local", "bin", "sway-bar-click")},

		// The bar's wired and offline glyph. waybar's own network module is
		// pinned to wifi, so a wired link (NetworkManager or systemd-networkd)
		// is drawn by this instead.
		{Src: core.ConfigPath("sway", "sway-network"), Dst: core.HomeTarget(".local", "bin", "sway-network")},
	}
}

// Scripts that must be executable at the source, since a symlink inherits the
// target's mode (same reason as devtools).
var swayScripts = []string{"sway-powermenu", "sway-brightness", "sway-calendar", "sway-fx", "sway-workspaces", "sway-monocle", "sway-controlcenter", "sway-tray-filter", "sway-bar-click", "sway-network"}

// swayLegacyScripts are helpers this module used to link and no longer does.
//
// ⚠ A RENAMED OR RETIRED SCRIPT LEAVES ITS OLD SYMLINK BEHIND, and nothing else
// in this codebase would ever remove it: Links() only describes what SHOULD
// exist, so a link that has dropped out of the set is simply never mentioned
// again — it keeps working, keeps pointing at a path that no longer exists in
// the repo, and keeps being found first by anything searching PATH. Same shape
// as the fonts module's legacyArtifacts, and the same fix.
//
// Only removed when it is a symlink INTO this repo. A real file, or a link
// somewhere else, is somebody else's and is left alone.
var swayLegacyScripts = []string{
	// Replaced by sway-controlcenter (2026-09-05): its volume and brightness
	// sliders duplicated swaync's, and the panel it opened is now a section.
	"sway-quickpanel",
}

// swayPackages is the desktop this repo's sway config actually describes.
//
// WHY THIS LIST EXISTS: the configs name these binaries directly — in keybinds,
// in waybar `exec`/`on-click`, in swaync's button grid — and a missing one does
// not announce itself. It produces a key that does nothing, a bar module that
// silently hides, or a panel button that no-ops. The failure is invisible, so
// the dependency has to be declared somewhere a fresh machine will read.
//
// Grouped by what breaks without it. Names are canonical (apt); resolvePkgs
// maps them for pacman, and installPkg drops anything with no candidate in the
// configured sources rather than failing the whole batch.
var swayPackages = []string{
	// Compositor and session.
	"sway",
	"swaybg",        // `output * bg` in config/sway/config
	"swayidle",      // the idle/lock timeout chain
	"swaylock",      // $lock, and the swaync panel's lock button
	"swaynag",       // the $mod+Shift+e exit confirmation
	"xwayland",      // X11 clients under sway
	"autotiling",    // splits each new window along its longer side
	"mate-polkit",   // the agent that asks for the password in GUI prompts
	"fuzzel",        // launcher
	"brightnessctl", // backlight fallback when swayosd is absent
	// ⚠ No terminal here. `set $term ghostty` in config/sway/config, and
	// ghostty is not an apt package on Debian — it has its own module. Adding
	// a "fallback" terminal such as foot would install software nobody asked
	// for on every sway box, which is the opposite of what this list is for.

	// Bar and notifications.
	"waybar",
	"sway-notification-center", // swaync — the panel and the bell
	"mako-notifier",            // documented one-line fallback for swaync
	"poweralertd",              // battery and charger notifications

	// Status-area feature set. These are what make the restrained bar work:
	// the numbers were removed from it on the understanding that swayosd
	// shows them on screen and pavucontrol/the panel handle the details.
	"swayosd",     // on-screen volume/brightness overlay driven by the media keys
	"pavucontrol", // right-click on the volume module
	"playerctl",   // mpris module + XF86Audio play/next/prev
	"pipewire-pulse",
	"wireplumber",
	// pw-dump, which is how sway-controlcenter enumerates audio OUTPUTS for
	// its Sound section.
	//
	// ⚠ SEPARATE FROM wireplumber, WHICH ONLY SHIPS wpctl. Without this the
	// device list silently comes up empty and the whole Sound section hides
	// itself — the panel would look like it simply does not have one, with
	// nothing on screen or in a log to say why. wpctl cannot substitute: it
	// has no machine-readable output, only the `wpctl status` tree.
	"pipewire-bin",

	// Screenshots ($mod+Print, and the swaync grid's two capture buttons).
	"grim",
	"slurp",
	"wl-clipboard",
	"swappy",      // screenshot annotation
	"wf-recorder", // screen recording

	// Applets the bar and panel hand off to.
	"network-manager-gnome", // nm-connection-editor
	"blueman",               // blueman-manager

	// GObject-introspection data for gtk-layer-shell. sway-calendar and
	// sway-network both do `gi.require_version("GtkLayerShell", "0.1")` — they
	// are layer surfaces, not floating windows, which is what stops them
	// appearing mid-screen and sliding into place. Without this package they die
	// on import, and because waybar launches both from a click there is nowhere
	// for the traceback to go: the glyph would simply do nothing. See
	// swayPkgGlobs — this one ships no binary, so it cannot be probed on PATH
	// like everything else here.
	"gir1.2-gtklayershell-0.1",

	// PyGObject itself. Five helpers here are Python + GLib — sway-calendar,
	// sway-controlcenter, sway-monocle, sway-workspaces, and
	// sway-tray-filter, which is a pure D-Bus service and needs only Gio/GLib
	// (no GTK, no typelib beyond what this package carries). It went
	// undeclared for a long time because Debian pulls it in behind almost any
	// desktop package, so it is always already there and its absence would
	// present as a helper that silently does nothing. Also globbed below: it
	// ships no binary either.
	"python3-gi",

	// Lets PyGObject pass a cairo context to a draw handler. Without it the
	// signal icon in sway-controlcenter never draws. python3-gi does not depend on it.
	"python3-gi-cairo",
}

// swayPkgGlobs covers packages that ship NO binary, where the PATH probe below
// cannot see them. The value is a set of globs; the package counts as present if
// any of them matches. GObject-introspection data forced this: a typelib is a
// hard runtime dependency of sway-calendar and sway-network with nothing on PATH
// to look for.
//
// Two globs because Debian installs typelibs under a multiarch directory
// (/usr/lib/x86_64-linux-gnu/girepository-1.0) while other distros use the plain
// one — matching on the arch triplet directly would make this host-specific.
var swayPkgGlobs = map[string][]string{
	"gir1.2-gtklayershell-0.1": {
		"/usr/lib/*/girepository-1.0/GtkLayerShell-0.1.typelib",
		"/usr/lib/girepository-1.0/GtkLayerShell-0.1.typelib",
	},
	// Debian puts PyGObject in dist-packages, Arch and most others in
	// site-packages under a versioned python3.N directory.
	"python3-gi": {
		"/usr/lib/python3/dist-packages/gi/__init__.py",
		"/usr/lib/python3*/site-packages/gi/__init__.py",
	},
	"python3-gi-cairo": {
		"/usr/lib/python3/dist-packages/gi/_gi_cairo*.so",
		"/usr/lib/python3*/site-packages/gi/_gi_cairo*.so",
	},
	// The agent is started by path and is not on PATH: libexec on Debian,
	// lib/mate-polkit on Arch.
	"mate-polkit": {
		"/usr/libexec/polkit-mate-authentication-agent-1",
		"/usr/lib/mate-polkit/polkit-mate-authentication-agent-1",
	},
}

// pkgFilePresent reports whether any of a package's marker globs matches.
func pkgFilePresent(globs []string) bool {
	for _, pattern := range globs {
		if matches, err := filepath.Glob(pattern); err == nil && len(matches) > 0 {
			return true
		}
	}
	return false
}

// AppInstalled reports whether this machine has sway, so diff leaves the
// links of a desktop it does not run out of its report.
func (SwayModule) AppInstalled() bool { return swayInstalled() }

func swayInstalled() bool {
	_, err := exec.LookPath("sway")
	return err == nil
}

// missingSwayPackages returns the subset of swayPackages whose marker binary is
// absent from PATH.
//
// Deliberately probes BINARIES rather than asking dpkg/pacman. A package query
// answers "is this package installed" per package manager, which differs across
// distros and says nothing on a box where sway was built from source or
// installed to /opt — which is exactly this machine's case (sway lives in
// /opt/sway-next/bin). What the configs actually require is the command being
// callable, so that is what gets checked. Same lesson as the fonts module,
// where gating on `fc-list` rather than the module's own artifact meant the
// install silently never ran.
func missingSwayPackages() []string {
	var missing []string
	for _, pkg := range swayPackages {
		// Packages with no binary of their own are checked by file — see
		// swayPkgGlobs. LookPath would report every one of them missing forever.
		if globs, ok := swayPkgGlobs[pkg]; ok {
			if !pkgFilePresent(globs) {
				missing = append(missing, pkg)
			}
			continue
		}
		if _, err := exec.LookPath(swayPkgBinary(pkg)); err != nil {
			missing = append(missing, pkg)
		}
	}
	return missing
}

// swayPkgBinary maps a package name to the command it provides, for the cases
// where they differ. Anything not listed provides a binary of the same name.
func swayPkgBinary(pkg string) string {
	switch pkg {
	case "sway-notification-center":
		return "swaync"
	case "mako-notifier":
		return "mako"
	case "network-manager-gnome":
		return "nm-connection-editor"
	case "blueman":
		return "blueman-manager"
	case "swayosd":
		return "swayosd-server"
	case "pipewire-pulse":
		return "pipewire-pulse"
	case "wireplumber":
		return "wireplumber"
	case "pipewire-bin":
		return "pw-dump"
	case "wl-clipboard":
		return "wl-copy"
	case "xwayland":
		return "Xwayland"
	}
	return pkg
}

func (m SwayModule) Install(ctx context.Context) error {
	if core.IsMac() {
		core.Ok("sway is Linux only, skipping")
		return nil
	}
	// A compositor config is meaningless on WSL and on any box without sway;
	// follow ghostty's precedent and no-op rather than littering ~/.config.
	//
	// ⚠ The `InstallingAll` half is what keeps that promise while still making
	// `dfinstall install sway` able to build the desktop from nothing. Asking
	// for sway by name is a request to set it up; `install all` on a WSL box
	// or a server is not, and must never start apt-getting a compositor.
	if !swayInstalled() && core.InstallingAll {
		core.Debug("sway not installed, skipping config")
		return nil
	}

	if missing := missingSwayPackages(); len(missing) > 0 {
		if core.DryRun {
			core.Status("Would install %d missing sway package(s): %s",
				len(missing), strings.Join(missing, ", "))
		} else {
			core.Info("Installing %d missing sway package(s)...", len(missing))
			if err := installPkg(ctx, missing...); err != nil {
				// Not fatal. The configs are still worth linking — a box
				// missing pavucontrol should not also be left without a bar —
				// and Status() reports the gap either way.
				core.AlwaysWarn("some sway packages failed to install: %v", err)
			}
		}
	}

	core.Info("Linking sway + waybar config...")
	for _, name := range swayScripts {
		core.EnsureExecutable(core.ConfigPath("sway", name))
	}
	if err := m.Links().Apply(); err != nil {
		return err
	}
	m.removeLegacyScripts()
	ensureEmptyFiles(swayUserFiles())
	m.reloadUserSystemd(ctx)
	core.Ok("sway config done")
	return nil
}

// localPatch is a patch in config/sway and text found only in a build that has
// it: a string literal in .rodata, or a function name in .strtab.
type localPatch struct {
	file, section, marker string
}

// localBuilds are the programs built with those patches into /usr/local/bin.
var localBuilds = map[string][]localPatch{
	"swaync": {
		{"swaync-system-stats.patch", ".rodata", "system-stats"},
		// Not cc_is_open, which the optimizer may inline away: a callback's
		// address is taken, so it always keeps its symbol.
		{"swaync-cc-fade.patch", ".strtab", "control_center_cc_fade_value_cb"},
		{"swaync-cc-per-output.patch", ".rodata", "layer-shell-cover-other-outputs"},
	},
	"swayosd-server": {
		{"swayosd-fade.patch", ".strtab", "SwayosdWindow4fade"},
	},
	"waybar": {
		// forkExec(const string&, const string&); upstream's takes one argument.
		{"waybar-onclick-output.patch", ".strtab",
			"_ZN6waybar4util7command8forkExecERKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEES9_"},
	},
}

// lostPatches returns the patches missing from the local builds in dir. A
// program not in dir runs from its distro package and needs none.
func lostPatches(dir string) []string {
	var lost []string
	for program, patches := range localBuilds {
		f, err := elf.Open(filepath.Join(dir, program))
		if err != nil {
			continue
		}
		for _, p := range patches {
			section := f.Section(p.section)
			if section == nil {
				continue // strip removes .strtab, so the patch may still be there
			}
			if data, err := section.Data(); err == nil && !bytes.Contains(data, []byte(p.marker)) {
				lost = append(lost, p.file)
			}
		}
		f.Close()
	}
	slices.Sort(lost)
	return lost
}

// swayUserFiles are the machine-local files fuzzel.ini and swayosd's style.css
// load last. Both programs log an error on every start when one is missing.
func swayUserFiles() []string {
	return []string{
		// fuzzel's include takes only an absolute or ~/ path, so it names
		// ~/.config literally rather than XDG_CONFIG_HOME.
		core.HomeTarget(".config", "fuzzel", "fuzzel.user.ini"),
		// A relative @import resolves next to the style.css link.
		core.XDGTarget("swayosd", "style.user.css"),
	}
}

// ensureEmptyFiles creates each file empty when absent. One that exists is the
// user's and is never rewritten.
func ensureEmptyFiles(paths []string) {
	for _, p := range paths {
		if err := core.CheckTarget(p); err != nil {
			core.Warn("not creating %q: %v", p, err)
			continue
		}
		if _, err := os.Lstat(p); !os.IsNotExist(err) {
			continue
		}
		if core.DryRun {
			core.Changed("would create empty %s", p)
			continue
		}
		if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
			core.Warn("could not create %s: %v", p, err)
			continue
		}
		f, err := os.OpenFile(p, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o644)
		if err != nil {
			core.Warn("could not create %s: %v", p, err)
			continue
		}
		f.Close()
		core.Changed("created empty %s", p)
	}
}

// removeEmptyFiles undoes ensureEmptyFiles, keeping any file with content.
func removeEmptyFiles(paths []string) {
	for _, p := range paths {
		if err := core.CheckTarget(p); err != nil {
			core.Warn("not removing %q: %v", p, err)
			continue
		}
		info, err := os.Lstat(p)
		if err != nil || !info.Mode().IsRegular() || info.Size() > 0 {
			continue
		}
		if core.DryRun {
			core.Changed("would remove empty %s", p)
			continue
		}
		if err := os.Remove(p); err != nil {
			core.Warn("could not remove %s: %v", p, err)
			continue
		}
		core.Changed("removed empty %s", p)
	}
}

// reloadUserSystemd makes systemd notice our units being linked or removed.
//
// Best-effort and never fatal, deliberately: this runs on boxes where there is
// no user manager to talk to at all (a container, a chroot, an install done
// over SSH before the graphical session exists). A failure there means "nothing
// to reload yet", not a broken install -- the unit is on disk and the next
// login picks it up.
func (m SwayModule) reloadUserSystemd(ctx context.Context) {
	if !systemdAvailable() {
		core.Debug("systemctl not found -- skipping user daemon-reload")
		return
	}
	if core.DryRun {
		core.Status("Would run: systemctl --user daemon-reload")
		return
	}
	if err := runCmd(ctx, "systemctl", "--user", "daemon-reload"); err != nil {
		core.Debug("user daemon-reload failed (no user manager?): %v", err)
	}
}

// removeLegacyScripts drops symlinks this module used to create. See
// swayLegacyScripts for why nothing else would ever remove them.
//
// Best-effort and never fatal: a helper that could not be removed is clutter,
// not a broken install, and failing the whole module over it would be worse
// than leaving it.
func (m SwayModule) removeLegacyScripts() {
	for _, name := range swayLegacyScripts {
		path := core.HomeTarget(".local", "bin", name)
		if path == "" {
			continue
		}
		// ⚠ Lstat, not Stat: Stat follows the link, so a stale link pointing at
		// a script this repo has deleted reports ErrNotExist and would be
		// skipped — which is exactly the case this exists to clean up.
		info, err := os.Lstat(path)
		if err != nil || info.Mode()&os.ModeSymlink == 0 {
			continue // absent, or a real file that is not ours to delete
		}
		dest, err := os.Readlink(path)
		if err != nil || !strings.HasPrefix(dest, core.DotfilesDir()) {
			continue // points somewhere else; leave it alone
		}
		if core.DryRun {
			core.Status("Would remove retired helper %s", path)
			continue
		}
		if err := os.Remove(path); err != nil {
			core.Warn("could not remove retired helper %s: %v", path, err)
		} else {
			core.Info("removed retired helper %s", path)
		}
	}
}

func (m SwayModule) Uninstall(ctx context.Context) error {
	if err := m.Links().Remove(); err != nil {
		return err
	}
	removeEmptyFiles(swayUserFiles())
	m.reloadUserSystemd(ctx)
	core.Ok("sway config uninstalled")
	return nil
}

func (m SwayModule) Status() core.ModuleStatus {
	// Report nothing rather than "missing" when sway isn't installed —
	// Install skips it, so it isn't a gap.
	if !swayInstalled() {
		return core.ModuleStatus{Name: "sway"}
	}
	st := m.Links().Status("sway")
	// Surface absent dependencies here, because nothing else will: a missing
	// swayosd or pavucontrol leaves the links fully healthy while a media key
	// or a right-click quietly does nothing.
	var gaps []string
	if missing := missingSwayPackages(); len(missing) > 0 {
		gaps = append(gaps, fmt.Sprintf("%d package(s) missing: %s",
			len(missing), strings.Join(missing, ", ")))
	}
	if lost := lostPatches("/usr/local/bin"); len(lost) > 0 {
		gaps = append(gaps, "local build without its patch: "+strings.Join(lost, ", "))
	}
	st.Extra = strings.Join(gaps, "; ")
	return st
}
