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
		// Replaces the packaged unit, whose Requisite= never holds in this session and cannot be cleared by a drop-in.
		// sway-autostart starts the bar through this unit, so without the link there is no bar.
		{Src: core.ConfigPath("systemd", "user", "waybar.service"),
			Dst: core.XDGTarget("systemd", "user", "waybar.service")},
		{Src: core.ConfigPath("sway", "sway-autostart"), Dst: core.HomeTarget(".local", "bin", "sway-autostart")},
		{Src: core.ConfigPath("swaync", "config.json"), Dst: core.XDGTarget("swaync", "config.json"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("swaync", "style.css"), Dst: core.XDGTarget("swaync", "style.css"), Policy: core.PolicySeed},
		// The fallback for swaync, see config/sway/config.
		{Src: core.ConfigPath("mako", "config"), Dst: core.XDGTarget("mako", "config"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("swayosd", "style.css"), Dst: core.XDGTarget("swayosd", "style.css")},
		{Src: core.ConfigPath("fuzzel", "fuzzel.ini"), Dst: core.XDGTarget("fuzzel", "fuzzel.ini")},
		// GTK3 reads the first file and plain GTK4 the second. libadwaita reads neither and takes the gsettings line in config/sway/config.
		{Src: core.ConfigPath("gtk", "gtk3-settings.ini"), Dst: core.XDGTarget("gtk-3.0", "settings.ini"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("gtk", "gtk4-settings.ini"), Dst: core.XDGTarget("gtk-4.0", "settings.ini"), Policy: core.PolicySeed},
		{Src: core.ConfigPath("sway", "sway-portals.conf"), Dst: core.XDGTarget("xdg-desktop-portal", "sway-portals.conf")},
		{Src: core.ConfigPath("sway", "sway-powermenu"), Dst: core.HomeTarget(".local", "bin", "sway-powermenu")},
		{Src: core.ConfigPath("sway", "sway-calendar"), Dst: core.HomeTarget(".local", "bin", "sway-calendar")},
		{Src: core.ConfigPath("sway", "sway-brightness"), Dst: core.HomeTarget(".local", "bin", "sway-brightness")},
		// Applied over IPC because plain sway rejects a config that has SwayFX commands.
		{Src: core.ConfigPath("sway", "sway-fx"), Dst: core.HomeTarget(".local", "bin", "sway-fx")},
		{Src: core.ConfigPath("sway", "sway-workspaces"), Dst: core.HomeTarget(".local", "bin", "sway-workspaces")},
		{Src: core.ConfigPath("sway", "sway-monocle"), Dst: core.HomeTarget(".local", "bin", "sway-monocle")},
		{Src: core.ConfigPath("sway", "sway-controlcenter"), Dst: core.HomeTarget(".local", "bin", "sway-controlcenter")},
		{Src: core.ConfigPath("sway", "sway-tray-filter"), Dst: core.HomeTarget(".local", "bin", "sway-tray-filter")},
		{Src: core.ConfigPath("sway", "sway-bar-click"), Dst: core.HomeTarget(".local", "bin", "sway-bar-click")},
		{Src: core.ConfigPath("sway", "sway-network"), Dst: core.HomeTarget(".local", "bin", "sway-network")},
	}
}

// Scripts that must be executable at the source, since a symlink inherits the
// target's mode (same reason as devtools).
var swayScripts = []string{"sway-autostart", "sway-powermenu", "sway-brightness", "sway-calendar", "sway-fx", "sway-workspaces", "sway-monocle", "sway-controlcenter", "sway-tray-filter", "sway-bar-click", "sway-network"}

// swayLegacyScripts are helpers this module used to link. Links() no longer names them, so nothing else would remove the old links.
var swayLegacyScripts = []string{
	"sway-quickpanel",
}

// swayPackages are the programs the sway config calls by name. A missing one shows no error, only a key or button that does nothing.
// Names are for apt: resolvePkgs maps them for pacman, and installPkg skips a package that has no candidate.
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
	// No terminal: the config uses ghostty, which has its own module.

	// Bar and notifications.
	"waybar",
	"sway-notification-center", // swaync, the panel and the bell
	"mako-notifier",            // documented one-line fallback for swaync
	"poweralertd",              // battery and charger notifications

	// Status area.
	"swayosd",     // on-screen volume/brightness overlay driven by the media keys
	"pavucontrol", // right-click on the volume module
	"playerctl",   // mpris module + XF86Audio play/next/prev
	"pipewire-pulse",
	"wireplumber",
	// pw-dump, for the list of outputs in the control center. wireplumber ships only wpctl, which has no output to parse.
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

	// Layer-shell typelib for sway-calendar and sway-controlcenter. Without it both die on import.
	"gir1.2-gtklayershell-0.1",

	// PyGObject, for the Python helpers.
	"python3-gi",

	// Without this the signal icon in the control center never draws. python3-gi does not depend on it.
	"python3-gi-cairo",
}

// swayPkgGlobs finds packages that put no program on PATH: one is present when any of its globs matches.
// The first typelib glob is for the multiarch directory of Debian.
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

// missingSwayPackages returns the swayPackages whose program is not on PATH.
// It does not ask the package manager, which knows nothing of a sway built into /opt.
// A package that this package manager cannot install does not count.
func missingSwayPackages() []string {
	mgr, _ := detectPkgManager()
	var missing []string
	for _, pkg := range swayPackages {
		if resolvePkg(mgr, pkg) == "" {
			continue
		}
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
	// Only a request for sway by name may install a desktop. `install all` on a server or WSL must not.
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
				// Not fatal: the links are still of use, and Status reports what is missing.
				core.AlwaysWarn("some sway packages failed to install: %v", err)
			}
		}
	}

	if _, err := exec.LookPath("poweralertd"); err != nil && core.IsArchBased() {
		core.Notice("poweralertd is only in the AUR: install it yourself to get battery notifications")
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
		// Not the two-argument forkExec: upstream has that since 0.15.0.
		{"waybar-onclick-output.patch", ".strtab", "waybar7AModule16setBarOutputName"},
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

// reloadUserSystemd makes systemd notice waybar.service being linked or removed.
// A failure is fine: a container or an install over SSH has no user manager, and the next login reads the unit.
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

// removeLegacyScripts removes the links of swayLegacyScripts that point into this repo.
func (m SwayModule) removeLegacyScripts() {
	for _, name := range swayLegacyScripts {
		path := core.HomeTarget(".local", "bin", name)
		if path == "" {
			continue
		}
		// Lstat, because Stat fails on a link whose script is gone, which is the case to clean up.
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
	// Install skips a machine without sway, so nothing is missing there.
	if !swayInstalled() {
		return core.ModuleStatus{Name: "sway"}
	}
	st := m.Links().Status("sway")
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
