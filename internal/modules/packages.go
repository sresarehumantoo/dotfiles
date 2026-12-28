package modules

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"time"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

// aptUpdateAttempts and aptUpdateBackoff control retry behavior for
// `<apt> update`. Mirror failures and DNS hiccups during fresh provisioning
// (especially WSL) are usually transient.
var (
	aptUpdateAttempts = 3
	aptUpdateBackoff  = 2 * time.Second
)

// aptUpdateWithRetry runs `<apt-bin> update` with exponential backoff on
// failure. Returns nil on first success; otherwise the last error after all
// attempts are exhausted.
func aptUpdateWithRetry(ctx context.Context) error {
	bin := core.AptBin()
	if bin == "" {
		return fmt.Errorf("no apt binary found on PATH")
	}

	var lastErr error
	for attempt := 1; attempt <= aptUpdateAttempts; attempt++ {
		err := runCmd(ctx, "sudo", bin, "update")
		if err == nil {
			return nil
		}
		lastErr = err
		if attempt < aptUpdateAttempts {
			wait := time.Duration(attempt) * aptUpdateBackoff
			core.Warn("%s update failed (attempt %d/%d): %v, retrying in %s", bin, attempt, aptUpdateAttempts, err, wait)
			time.Sleep(wait)
		}
	}
	return lastErr
}

// pacmanNames maps canonical (apt) package names to pacman equivalents.
// Empty string means the package is not needed on Arch (bundled with another).
var pacmanNames = map[string]string{
	"fd-find":                 "fd",
	"build-essential":         "base-devel",
	"golang":                  "go",
	"python3-pip":             "python-pip",
	"python3-gi":              "python-gobject",
	"locales":                 "", // glibc provides locales on Arch
	"python3-venv":            "", // part of python on Arch
	"pipx":                    "python-pipx",
	"bat":                     "bat",
	"tealdeer":                "tealdeer",
	"neovim":                  "neovim",
	"nodejs":                  "nodejs",
	"npm":                     "npm",
	"xclip":                   "xclip",
	"zsh-syntax-highlighting": "zsh-syntax-highlighting",
	"docker-ce":               "docker",
	"docker-ce-cli":           "",
	"containerd.io":           "",
	"docker-buildx-plugin":    "docker-buildx",
	"docker-compose-plugin":   "docker-compose",
	"gh":                      "github-cli",

	"sway-notification-center": "swaync",
	"mako-notifier":            "mako",
	"poweralertd":              "", // only in the AUR, and pacman installs nothing when one name is unknown
	"xwayland":                 "xorg-xwayland",
	"swaynag":                  "",                       // part of sway on Arch
	"network-manager-gnome":    "network-manager-applet", // depends on nm-connection-editor
	"pipewire-bin":             "pipewire",
	"gir1.2-gtklayershell-0.1": "gtk-layer-shell",
	"python3-gi-cairo":         "python-cairo",
}

// brewNames maps canonical (apt) package names to Homebrew formulae.
// Empty string means macOS or another formula already provides it.
var brewNames = map[string]string{
	"fd-find":         "fd",
	"build-essential": "", // Xcode Command Line Tools, a bootstrap prerequisite
	"golang":          "go",
	"cargo":           "rust",
	"nodejs":          "node",
	"npm":             "", // ships with node
	"python3-pip":     "", // ships with python
	"python3-venv":    "",
	"locales":         "", // macOS ships en_US.UTF-8
	"xclip":           "", // pbcopy/pbpaste are built in
	"wl-clipboard":    "",
	"fontconfig":      "", // macOS registers fonts in ~/Library/Fonts without it
}

// macGNUFormulae replace macOS's BSD userland, bash 3.2, make 3.81 and openrsync
// with what the Linux machines run. Checked by formula rather than by binary,
// since Apple already ships a sed, a bash and an rsync under the same names.
// The unprefixed GNU names come from each keg's libexec/gnubin, which
// config/shell/profile and path.zsh put ahead of /usr/bin; that list must
// stay in step with this one.
var macGNUFormulae = []string{
	"coreutils", "findutils", "gnu-sed", "grep", "gawk", "gnu-tar", "make",
	"diffutils", "bash", "rsync",
}

var pkgNames = map[string]map[string]string{
	"pacman": pacmanNames,
	"brew":   brewNames,
}

// ResolvePkgs translates canonical package names for the given package manager.
// Exported for testing.
func ResolvePkgs(mgr string, pkgs []string) []string {
	return resolvePkgs(mgr, pkgs)
}

// resolvePkgs translates canonical package names for the given package manager.
func resolvePkgs(mgr string, pkgs []string) []string {
	names, ok := pkgNames[mgr]
	if !ok {
		return pkgs
	}
	var out []string
	for _, p := range pkgs {
		if mapped, ok := names[p]; ok {
			if mapped == "" {
				continue // not needed with this package manager
			}
			out = append(out, mapped)
		} else {
			out = append(out, p) // no mapping — use as-is
		}
	}
	return out
}

// resolvePkg translates a single canonical package name for the given package manager.
func resolvePkg(mgr string, pkg string) string {
	result := resolvePkgs(mgr, []string{pkg})
	if len(result) == 0 {
		return ""
	}
	return result[0]
}

type PackagesModule struct{}

func (PackagesModule) Name() string { return "packages" }

// detectPkgManager returns the install command prefix for the detected package manager.
func detectPkgManager() (name string, args []string) {
	if bin := core.AptBin(); bin != "" {
		return bin, []string{"sudo", bin, "install", "-y"}
	}
	if _, err := exec.LookPath("dnf"); err == nil {
		return "dnf", []string{"sudo", "dnf", "install", "-y"}
	}
	if _, err := exec.LookPath("pacman"); err == nil {
		return "pacman", []string{"sudo", "pacman", "-S", "--noconfirm"}
	}
	if _, err := exec.LookPath("brew"); err == nil {
		return "brew", []string{"brew", "install"}
	}
	return "", nil
}

var aptUpdated bool

// repairAptSources removes corrupt DEB822 .sources files left by a prior
// dfinstall bug that wrote literal \n instead of real newlines.
func repairAptSources(ctx context.Context) {
	matches, _ := filepath.Glob("/etc/apt/sources.list.d/*.sources")
	for _, path := range matches {
		data, err := os.ReadFile(path)
		if err != nil {
			continue
		}
		// A valid DEB822 file is multiline; a corrupt one has everything on one line with literal \n
		if strings.Contains(string(data), `\nURIs:`) || strings.Contains(string(data), `\nSuites:`) {
			core.Notice("Removing corrupt apt source: %s", path)
			runCmd(ctx, "sudo", "rm", path)
		}
	}
}

func installPkg(ctx context.Context, pkgs ...string) error {
	name, args := detectPkgManager()
	if name == "" {
		core.Err("No supported package manager found. Install manually: %v", pkgs)
		return nil
	}

	// Dropped before anything runs, so a re-run whose packages are all present
	// never reaches `sudo apt update` or the install itself. Upgrading what is
	// already installed is the package manager's job, not this one's.
	pkgs = slices.DeleteFunc(slices.Clone(pkgs), pkgInstalled)
	if len(pkgs) == 0 {
		return nil
	}

	// Ensure apt cache is fresh on first use (minimal systems ship with empty lists)
	if (name == "apt-get" || name == "apt") && !aptUpdated {
		repairAptSources(ctx)
		core.Info("Refreshing package lists...")
		if err := aptUpdateWithRetry(ctx); err != nil {
			core.Warn("%s update failed after retries: %v", name, err)
		}
		aptUpdated = true
	}

	resolved := resolvePkgs(name, pkgs)
	if len(resolved) == 0 {
		return nil
	}

	// Preflight for apt: drop packages with no installation candidate so a
	// single missing one (e.g. radare2 on trixie) doesn't fail the whole
	// bulk install. Only runs for apt — pacman/dnf/brew handle this
	// differently and fail per-package already.
	if name == "apt-get" || name == "apt" {
		available, missing := filterAptAvailable(ctx, resolved)
		if len(missing) > 0 {
			core.AlwaysWarn("Skipping apt packages with no installation candidate: %s", strings.Join(missing, ", "))
		}
		resolved = available
		if len(resolved) == 0 {
			return nil
		}
	}

	core.SpinnerDetail("Installing: %s", strings.Join(resolved, ", "))
	cmdArgs := append(args, resolved...)
	if err := runCmd(ctx, cmdArgs[0], cmdArgs[1:]...); err != nil {
		return err
	}
	core.Changed("installed %s", strings.Join(resolved, ", "))
	return nil
}

// filterAptAvailable splits packages into those that have an installation
// candidate in the current apt sources vs. those that don't (renamed,
// obsoleted, or simply not in any configured source). Uses 'apt-cache
// madison' which exits 0 either way; non-empty stdout means available.
func filterAptAvailable(ctx context.Context, pkgs []string) (available, missing []string) {
	for _, p := range pkgs {
		if pkgAvailable(ctx, "apt-get", p) {
			available = append(available, p)
		} else {
			missing = append(missing, p)
		}
	}
	return available, missing
}

// pkgAvailable reports whether the package manager mgr (as detectPkgManager
// names it) has a candidate for pkg, asking only what it can answer without
// root. dnf reads the system cache (-C) rather than syncing a per-user one.
func pkgAvailable(ctx context.Context, mgr, pkg string) bool {
	var out []byte
	var err error
	switch mgr {
	case "apt-get", "apt":
		out, err = runProbe(ctx, "apt-cache", "madison", pkg)
	case "dnf":
		out, err = runProbe(ctx, "dnf", "-C", "-q", "repoquery", pkg)
	case "pacman":
		out, err = runProbe(ctx, "pacman", "-Si", pkg)
	case "brew":
		out, err = runProbe(ctx, "brew", "info", "--formula", pkg)
	default:
		return false
	}
	return err == nil && len(bytes.TrimSpace(out)) > 0
}

// installIfPackaged installs pkg when bin is missing and the package manager
// has it, and otherwise skips it quietly: an optional package the distro does
// not ship must not cost every re-run a sudo prompt, an apt update and a
// warning, and on dnf it must not ride in a batch it would fail. Call it after
// the required batch, whose apt update fills empty lists on a fresh system.
func installIfPackaged(ctx context.Context, bin, pkg string) {
	if _, err := exec.LookPath(bin); err == nil {
		return
	}
	mgr, _ := detectPkgManager()
	resolved := resolvePkg(mgr, pkg)
	if resolved == "" || !pkgAvailable(ctx, mgr, resolved) {
		core.Info("No %s package available; skipped", pkg)
		return
	}
	if err := installPkg(ctx, pkg); err != nil {
		core.Warn("%s: %v", pkg, err)
	}
}

// ContainsSudoInvocation scans cmd args for sudo invocations, including
// inside `bash -c` script strings (heuristic — looks for `sudo ` as a token).
// Used to make sure we pause the spinner around any potential password
// prompt, even when sudo is buried in a shell command string. Exported for
// testing.
func ContainsSudoInvocation(name string, args []string) bool {
	if name == "sudo" {
		return true
	}
	for _, a := range args {
		if a == "sudo" {
			return true
		}
		// `bash -c "... | sudo tee ..."` — match `sudo ` as a token so we
		// don't false-positive on words like "presudoku".
		if strings.Contains(a, "sudo ") {
			return true
		}
	}
	return false
}

// localBinInstalled reports whether name is on PATH or in ~/.local/bin, where
// dfinstall installs single-binary tools. The path check matters on a first
// run, before the shell config that puts ~/.local/bin on PATH has been loaded.
func localBinInstalled(name string) bool {
	if _, err := exec.LookPath(name); err == nil {
		return true
	}
	p := core.HomeTarget(".local", "bin", name)
	if p == "" {
		return false
	}
	fi, err := os.Stat(p)
	return err == nil && !fi.IsDir()
}

// runProbe runs a short informational command and returns its stdout. Probes
// get a tight deadline: they're meant to answer a question immediately, so one
// that blocks is hung, not slow.
func runProbe(ctx context.Context, name string, args ...string) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, core.ProbeTimeout)
	defer cancel()
	out, err := exec.CommandContext(ctx, name, args...).Output()
	return out, probeErr(name, args, err)
}

// runNetProbe is runProbe for commands that talk to the network (GitHub API
// queries), which need a longer leash than a local probe.
func runNetProbe(ctx context.Context, name string, args ...string) ([]byte, error) {
	ctx, cancel := context.WithTimeout(ctx, core.NetworkTimeout)
	defer cancel()
	out, err := exec.CommandContext(ctx, name, args...).Output()
	return out, probeErr(name, args, err)
}

// probeErr attaches what the command printed on stderr to a failed probe's
// error. Cmd.Output() already captures stderr into ExitError.Stderr, but
// ExitError.Error() renders only "exit status N" — so a failed release fetch
// surfaced as a bare `exit status 22` with no hint of the cause, and curl's 22
// covers every HTTP status >= 400 alike. Probes discard stdout on error and
// nothing else replays their output, so this is the only place the reason can
// reach the user.
func probeErr(name string, args []string, err error) error {
	var ee *exec.ExitError
	if !errors.As(err, &ee) {
		return err
	}
	msg := strings.TrimSpace(string(ee.Stderr))
	if msg == "" {
		return err
	}
	lines := tailLines(msg, 3)
	return fmt.Errorf("%s %s: %w: %s",
		name, strings.Join(args, " "), err, strings.Join(lines, "; "))
}

// runCmd runs an install-class command: package installs and compiles, which
// legitimately run long.
func runCmd(ctx context.Context, name string, args ...string) error {
	return runCmdTimeout(ctx, core.InstallTimeout, name, args...)
}

// runNetCmd runs a command whose work is a network transfer, with the
// network deadline rather than the install one. A download that has stalled is
// hung long before 45 minutes have passed, and until this existed the only
// wrapper with runCmd's output routing was runCmd — so a blackholed mirror sat
// behind the spinner for the full install timeout.
func runNetCmd(ctx context.Context, name string, args ...string) error {
	return runCmdTimeout(ctx, core.NetworkTimeout, name, args...)
}

func runCmdTimeout(ctx context.Context, timeout time.Duration, name string, args ...string) error {
	// Backstop against a genuinely hung command.
	ctx, cancel := context.WithTimeout(ctx, timeout)
	defer cancel()

	cmd := exec.CommandContext(ctx, name, args...)

	directSudo := name == "sudo"
	needsTTY := ContainsSudoInvocation(name, args)

	if directSudo {
		cmd = core.SudoCmd(ctx, args...)
	} else if needsTTY {
		// sudo inside a script string never goes through SudoCmd.
		core.EnsureSudo(ctx, append([]string{name}, args...)...)
	}

	// Output routing:
	//   verbose: straight to terminal so the user sees everything live.
	//   default: capture both streams so we can replay them on failure
	//            (without -v, apt's actual error message used to vanish).
	//            For sudo, also tee stderr to the terminal so password
	//            prompts and sudo errors are visible in real time.
	var capture bytes.Buffer
	if core.Level >= core.LogVerbose {
		cmd.Stdout = os.Stdout
		cmd.Stderr = os.Stderr
	} else {
		cmd.Stdout = &capture
		if needsTTY {
			cmd.Stderr = io.MultiWriter(os.Stderr, &capture)
		} else {
			cmd.Stderr = &capture
		}
	}

	// Hold the spinner pause across the full run, not just the fork. The
	// previous Start/Resume/Wait pattern resumed the spinner while sudo
	// was still trying to prompt, overdrawing the prompt line.
	if needsTTY {
		core.PauseSpinner()
		defer core.ResumeSpinner()
	}

	err := cmd.Run()

	// On failure in default mode, surface what the command actually said.
	// Without this the user only saw stray stderr lines and had to rerun
	// with -v to find the real error.
	if err != nil && core.Level < core.LogVerbose {
		out := strings.TrimSpace(capture.String())
		if out != "" {
			if !needsTTY {
				core.PauseSpinner()
				defer core.ResumeSpinner()
			}
			core.Err("command failed: %s %s", name, strings.Join(args, " "))
			for _, line := range tailLines(out, 30) {
				fmt.Fprintf(os.Stderr, "    %s\n", line)
			}
		}
	}
	return err
}

// tailLines returns the last n lines of s, with an "... elided ..." marker
// if there were more.
func tailLines(s string, n int) []string {
	lines := strings.Split(s, "\n")
	if len(lines) <= n {
		return lines
	}
	out := []string{fmt.Sprintf("(... %d earlier lines elided ...)", len(lines)-n)}
	return append(out, lines[len(lines)-n:]...)
}

// minNodeMajor is what Mason's markdownlint-cli2 declares (node >= 22); it
// dies on Ubuntu 24.04's Node 18 and only happens to run on Debian trixie's 20.
const minNodeMajor = 22

var nodeVersionRe = regexp.MustCompile(`^v(\d+)\.`)

// nodeTooOld reports whether node is missing or older than minNodeMajor.
func nodeTooOld(ctx context.Context) bool {
	out, err := runProbe(ctx, "node", "--version")
	if err != nil {
		return true
	}
	m := nodeVersionRe.FindSubmatch(bytes.TrimSpace(out))
	if m == nil {
		return true
	}
	major, _ := strconv.Atoi(string(m[1]))
	return major < minNodeMajor
}

const nodeSourceList = "/etc/apt/sources.list.d/nodesource.sources"

// aptOriginPin keeps everything from a third-party apt origin at priority 100,
// below the distro's 500, so the repo can add packages but never replace one
// the distro also ships. Pins naming a package override it.
func aptOriginPin(origin string) string {
	return fmt.Sprintf("Package: *\nPin: origin %s\nPin-Priority: 100\n", origin)
}

// nodeSourcePin lets NodeSource's nodejs win over the distro's and nothing else.
var nodeSourcePin = "Package: nodejs\nPin: origin deb.nodesource.com\nPin-Priority: 600\n\n" +
	aptOriginPin("deb.nodesource.com")

func writeNodeSourcePin(ctx context.Context) error {
	if err := writeFileAsRoot(ctx, "/etc/apt/preferences.d/nodesource", []byte(nodeSourcePin), 0644); err != nil {
		return fmt.Errorf("writing apt pin: %w", err)
	}
	return nil
}

// addNodeSourceRepo mirrors what NodeSource's setup_22.x script configures,
// without piping a remote script into a root shell: the signed repo plus a pin
// so its nodejs wins over the distro's.
func addNodeSourceRepo(ctx context.Context) error {
	repo := fmt.Sprintf(`Types: deb
URIs: https://deb.nodesource.com/node_%d.x
Suites: nodistro
Components: main
Architectures: %s
Signed-By: /etc/apt/keyrings/nodesource.asc`, minNodeMajor, runtime.GOARCH)
	if err := writeNodeSourcePin(ctx); err != nil {
		return err
	}
	return addAptRepo(ctx,
		"NodeSource",
		"https://deb.nodesource.com/gpgkey/nodesource-repo.gpg.key",
		"/etc/apt/keyrings/nodesource.asc",
		repo,
		nodeSourceList,
	)
}

func (PackagesModule) Install(ctx context.Context) error {
	if core.DryRun {
		core.Info("would install packages: git, zsh, curl, wget, htop, rsync, gh, ...")
		return nil
	}

	core.Info("Installing core packages...")

	// binary → package(s) mapping; only install what's missing
	wanted := []struct {
		bin  string
		pkgs []string
	}{
		{"git", []string{"git"}},
		{"zsh", []string{"zsh"}},
		{"curl", []string{"curl"}},
		{"wget", []string{"wget"}},
		{"htop", []string{"htop"}},
		// fc-list/fc-cache. The fonts module degrades without them, but a box
		// with no fontconfig also can't register the fonts it installs, so the
		// terminal silently falls back. Pulled in transitively by Ghostty's deb
		// (gtk4 -> pango -> fontconfig) on the usual path; named here so the
		// headless, container and --skip-ghostty paths get it too.
		{"fc-list", []string{"fontconfig"}},
		{"rsync", []string{"rsync"}},
		// nvim is intentionally omitted — apt's neovim is too old (Debian
		// stable ships 0.7–0.10, telescope.nvim requires >= 0.11). The nvim
		// module installs the official prebuilt tarball instead.
		{"tmux", []string{"tmux"}},
		{"node", []string{"nodejs", "npm"}},
		{"python3", []string{"python3"}},
		{"go", []string{"golang"}},
		// config/git/gitconfig's github.com credential helper is
		// `gh auth git-credential`; without gh, https pushes prompt for a
		// password GitHub no longer accepts.
		{"gh", []string{"gh"}},
	}

	var pkgs []string
	for _, w := range wanted {
		// Distro Go lags the go directive of current modules (Debian 13
		// ships 1.24), so on Linux the extras module installs the upstream
		// toolchain instead (golang.go). Homebrew's go tracks upstream.
		if w.bin == "go" && !core.IsMac() {
			continue
		}
		if _, err := exec.LookPath(w.bin); err != nil {
			pkgs = append(pkgs, w.pkgs...)
		}
	}
	// locales has no binary to check — ensure the package is present
	if !pkgInstalled("locales") {
		pkgs = append(pkgs, "locales")
	}

	// Distro Node is too old for Mason's markdownlint-cli2 on Debian-family
	// systems, so it comes from NodeSource there. Its nodejs bundles npm and
	// conflicts with the distro npm, which apt then removes.
	// Machines that added the repo before the catch-all pin existed get it
	// here, since a current node never reaches addNodeSourceRepo.
	if _, err := os.Stat(nodeSourceList); err == nil {
		if err := writeNodeSourcePin(ctx); err != nil {
			core.Warn("NodeSource: %v", err)
		}
	}
	if core.AptBin() != "" && nodeTooOld(ctx) {
		if err := addNodeSourceRepo(ctx); err != nil {
			core.Warn("NodeSource repo: %v, keeping the distro Node.js", err)
		} else {
			pkgs = slices.DeleteFunc(pkgs, func(p string) bool { return p == "nodejs" || p == "npm" })
			pkgs = append(pkgs, "nodejs")
		}
	}

	if len(pkgs) == 0 {
		core.Ok("All core packages already installed")
	} else {
		core.Info("Installing: %s", strings.Join(pkgs, ", "))
		if err := installPkg(ctx, pkgs...); err != nil {
			core.Warn("Some packages may have failed to install: %v", err)
		}
	}

	if core.IsMac() {
		var missing []string
		for _, f := range macGNUFormulae {
			if !brewInstalled(f) {
				missing = append(missing, f)
			}
		}
		if len(missing) > 0 {
			core.Info("Installing GNU userland: %s", strings.Join(missing, ", "))
			if err := installPkg(ctx, missing...); err != nil {
				core.Warn("Some GNU tools may have failed to install: %v", err)
			}
		}
	}

	// zsh-syntax-highlighting
	syntaxHL := []string{"/usr/share/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh"}
	if prefix := brewPrefix(); prefix != "" {
		syntaxHL = append(syntaxHL, filepath.Join(prefix, "share", "zsh-syntax-highlighting", "zsh-syntax-highlighting.zsh"))
	}
	if !slices.ContainsFunc(syntaxHL, func(p string) bool { _, err := os.Stat(p); return err == nil }) {
		if err := installPkg(ctx, "zsh-syntax-highlighting"); err != nil {
			core.Warn("Install zsh-syntax-highlighting manually")
		}
	}

	core.Ok("Core packages done")
	return nil
}

func (PackagesModule) Status() core.ModuleStatus {
	s := core.ModuleStatus{Name: "packages"}
	tools := []string{"git", "zsh", "curl", "wget", "htop", "rsync", "nvim", "tmux", "node", "python3", "go", "gh"}
	for _, t := range tools {
		if _, err := exec.LookPath(t); err == nil {
			s.Linked++
		} else {
			s.Missing++
		}
	}
	return s
}
