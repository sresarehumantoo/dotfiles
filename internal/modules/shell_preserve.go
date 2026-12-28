package modules

import (
	"bytes"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"

	tea "github.com/charmbracelet/bubbletea"
	"github.com/charmbracelet/huh"
	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

// DiscoveredFile represents a custom shell file found in $HOME.
type DiscoveredFile struct {
	// RelPath is the path relative to $HOME (e.g. ".companyrc").
	RelPath string
}

// shellGlobs are the glob patterns to search for in $HOME.
var shellGlobs = []string{
	".*rc",
	".*aliases*",
	".*functions*",
	".*_profile",
	".*_env",
	".localrc",
	".shellrc",
	".env.local",
}

// managedDestinations are the shell link destinations that dfinstall manages.
// Files matching these are excluded from the scan.
var managedDestinations map[string]bool

func init() {
	managedDestinations = make(map[string]bool)
	for _, l := range shellLinks {
		managedDestinations[l.dst] = true
	}
}

// nonShellFiles are dotfiles that match our globs but aren't shell configs.
var nonShellFiles = map[string]bool{
	".vimrc":        true,
	".npmrc":        true,
	".yarnrc":       true, // yarn v1 config (key value pairs, not shell)
	".netrc":        true,
	".wgetrc":       true,
	".curlrc":       true,
	".inputrc":      true,
	".screenrc":     true,
	".nanorc":       true,
	".editrc":       true,
	".tigrc":        true,
	".procmailrc":   true,
	".perlcriticrc": true,
	".pylintrc":     true,
	".flake8rc":     true,
	".claborc":      true,
	".dockerrc":     true,
	".gemrc":        true,
	".irbrc":        true,
	".pryrc":        true,
	".sqliterc":     true,
	".psqlrc":       true,
	".myclirc":      true,
	".pgclirc":      true,
	".lftprc":       true,
	".muttrc":       true,
	".mbsyncrc":     true,
	".dmrc":         true, // display manager session record (INI)
	".gtkrc":        true, // GTK1 config (key=value)
	".asoundrc":     true, // ALSA config
	".face":         true, // user avatar (binary)
}

// iniSectionLine matches an INI section header like [Section] or [Foo.Bar].
// Excludes shell test syntax like `[ -f foo ]` (requires no space after `[`).
var iniSectionLine = regexp.MustCompile(`^\[[a-zA-Z0-9][a-zA-Z0-9 _.-]*\]\s*$`)

// looksSourceable does a best-effort content sniff to decide whether a file
// could plausibly be sourced by a POSIX shell. Returns false for binary files,
// INI files (e.g. .dmrc), and XML files. Default-accepts on read errors so we
// fall back to the user's judgment in the menu.
func looksSourceable(path string) bool {
	f, err := os.Open(path)
	if err != nil {
		return true
	}
	defer f.Close()

	buf := make([]byte, 512)
	n, _ := f.Read(buf)
	buf = buf[:n]

	if bytes.IndexByte(buf, 0) != -1 {
		return false
	}

	for _, line := range strings.Split(string(buf), "\n") {
		line = strings.TrimSpace(line)
		if line == "" || strings.HasPrefix(line, "#") {
			continue
		}
		if iniSectionLine.MatchString(line) {
			return false
		}
		if strings.HasPrefix(line, "<?xml") || strings.HasPrefix(line, "<!DOCTYPE") {
			return false
		}
		break
	}
	return true
}

// validPreservePath matches safe relative paths (dotfiles in $HOME, no slashes, no injection).
var validPreservePath = regexp.MustCompile(`^\.[a-zA-Z0-9][a-zA-Z0-9._-]*$`)

// withMenuKeys makes ESC and q quit the form as well as Ctrl+C, except that q is
// text while a filter is typed and ESC first leaves and clears the filter.
func withMenuKeys(form *huh.Form) *huh.Form {
	km := huh.NewDefaultKeyMap()
	filter := func(_ tea.Model, msg tea.Msg) tea.Msg {
		// bubbletea does not wait for its input reader after an interrupt, and a
		// reader left behind takes a key from the next form.
		if _, ok := msg.(tea.InterruptMsg); ok && form.State == huh.StateAborted {
			return tea.QuitMsg{}
		}
		quit := []string{"ctrl+c"}
		field := form.GetFocusedField()
		if f, ok := field.(interface{ GetFiltering() bool }); !ok || !f.GetFiltering() {
			quit = append(quit, "q")
		}
		escUsed := false
		for _, b := range field.KeyBinds() {
			escUsed = escUsed || b.Enabled() && slices.Contains(b.Keys(), "esc")
		}
		if !escUsed {
			quit = append(quit, "esc")
		}
		km.Quit.SetKeys(quit...)
		return msg
	}
	// WithProgramOptions replaces huh's defaults, so the first two repeat them.
	return form.WithKeyMap(km).WithProgramOptions(tea.WithOutput(os.Stderr), tea.WithReportFocus(), tea.WithFilter(filter))
}

// ScanCustomShellFiles globs $HOME for shell-like dotfiles that aren't managed by dfinstall.
func ScanCustomShellFiles() []DiscoveredFile {
	home, err := core.HomeDir()
	if err != nil {
		return nil
	}

	seen := make(map[string]bool)
	var results []DiscoveredFile

	for _, pattern := range shellGlobs {
		matches, err := filepath.Glob(filepath.Join(home, pattern))
		if err != nil {
			continue
		}
		for _, match := range matches {
			rel, err := filepath.Rel(home, match)
			if err != nil {
				continue
			}

			// Skip duplicates
			if seen[rel] {
				continue
			}
			seen[rel] = true

			// Skip managed destinations
			if managedDestinations[rel] {
				continue
			}

			// Skip known non-shell files, and the override the managed
			// aliases file already sources
			if nonShellFiles[rel] || rel == ".aliases.local" {
				continue
			}

			fi, err := os.Lstat(match)
			if err != nil {
				continue
			}

			// Skip directories
			if fi.IsDir() {
				continue
			}

			// Skip symlinks (already managed by something)
			if fi.Mode()&os.ModeSymlink != 0 {
				continue
			}

			// Skip files > 1MB (not a shell config)
			if fi.Size() > 1<<20 {
				continue
			}

			// Skip files whose contents don't look shell-sourceable
			// (binary, INI like .dmrc, XML, etc.)
			if !looksSourceable(match) {
				continue
			}

			results = append(results, DiscoveredFile{RelPath: rel})
		}
	}

	return results
}

// SanitizePreservedFiles drops entries that no longer exist in $HOME or
// fail the shell-sourceable content sniff. Returns the cleaned slice and the
// list of dropped entries (for logging). Used to auto-heal config from
// before the sourceable sniffer existed (e.g. .dmrc previously ended up in
// preserved_files and now causes shell errors at startup).
func SanitizePreservedFiles(paths []string) (cleaned, dropped []string) {
	home, err := core.HomeDir()
	if err != nil {
		return paths, nil
	}
	for _, p := range paths {
		// Drop known non-shell files (e.g. .yarnrc captured before it was
		// added to the exclusion list) regardless of content — their syntax
		// errors at every shell start.
		if nonShellFiles[p] {
			dropped = append(dropped, p)
			continue
		}
		full := filepath.Join(home, p)
		fi, err := os.Stat(full)
		if err != nil {
			dropped = append(dropped, p)
			continue
		}
		if fi.IsDir() {
			dropped = append(dropped, p)
			continue
		}
		if !looksSourceable(full) {
			dropped = append(dropped, p)
			continue
		}
		cleaned = append(cleaned, p)
	}
	return cleaned, dropped
}

// FilterNewFiles returns only files not already in PreservedFiles or DismissedFiles.
func FilterNewFiles(discovered []DiscoveredFile) []DiscoveredFile {
	known := make(map[string]bool)
	for _, p := range core.Cfg.PreservedFiles {
		known[p] = true
	}
	for _, p := range core.Cfg.DismissedFiles {
		known[p] = true
	}

	var result []DiscoveredFile
	for _, d := range discovered {
		if !known[d.RelPath] {
			result = append(result, d)
		}
	}
	return result
}

// SourcedFiles is preserved_files minus dismissed_files. Dismissed wins, so
// listing a file there is the whole opt-out, even for one kept automatically.
func SourcedFiles() []string {
	return slices.DeleteFunc(slices.Clone(core.Cfg.PreservedFiles), func(p string) bool {
		return slices.Contains(core.Cfg.DismissedFiles, p)
	})
}

// WriteCustomSourcesFile writes the generated custom-sources.zsh sourced by zshrc.
func WriteCustomSourcesFile(paths []string) error {
	dir := core.AppConfigPath()
	if err := core.CheckTarget(dir); err != nil {
		return fmt.Errorf("dfinstall config dir: %w", err)
	}
	if err := os.MkdirAll(dir, 0755); err != nil {
		return fmt.Errorf("create dfinstall config dir: %w", err)
	}

	path := filepath.Join(dir, "custom-sources.zsh")

	// Validate paths before writing to a shell-sourced file
	for _, p := range paths {
		if !validPreservePath.MatchString(p) {
			return fmt.Errorf("invalid preserved path %q: must be a dotfile name (no slashes or special chars)", p)
		}
	}

	var sb strings.Builder
	sb.WriteString("# Generated by dfinstall — do not edit manually.\n")
	sb.WriteString("# Re-run: dfinstall install shell\n\n")

	for _, p := range paths {
		fmt.Fprintf(&sb, "[[ -f ~/%s ]] && source ~/%s\n", p, p)
	}

	if _, err := core.WriteFileIfChanged(path, []byte(sb.String()), 0644); err != nil {
		return fmt.Errorf("write custom-sources.zsh: %w", err)
	}
	return nil
}

// CustomSourcesFilePath returns the path to the generated custom-sources.zsh file.
func CustomSourcesFilePath() string {
	return core.AppConfigPath("custom-sources.zsh")
}

// MergeUnique appends additions to existing, deduplicating.
func MergeUnique(existing, additions []string) []string {
	seen := make(map[string]bool, len(existing))
	for _, s := range existing {
		seen[s] = true
	}
	result := make([]string, len(existing))
	copy(result, existing)
	for _, s := range additions {
		if !seen[s] {
			result = append(result, s)
			seen[s] = true
		}
	}
	return result
}
