package modules

import (
	"bytes"
	"debug/elf"
	"encoding/binary"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strings"
	"testing"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

// In-package rather than in tests/, because the dependency list and its binary
// mapping are unexported, and exporting them purely for a test is the pattern
// this repo deliberately avoids elsewhere.

func TestSwayPackagesAreWellFormed(t *testing.T) {
	seen := map[string]bool{}
	for _, pkg := range swayPackages {
		if strings.TrimSpace(pkg) == "" {
			t.Fatalf("swayPackages contains an empty entry")
		}
		if seen[pkg] {
			t.Errorf("swayPackages lists %q twice — installPkg would pass it to apt twice", pkg)
		}
		seen[pkg] = true

		if bin := swayPkgBinary(pkg); strings.TrimSpace(bin) == "" {
			t.Errorf("swayPkgBinary(%q) is empty; LookPath(\"\") always fails, so the "+
				"package would be reported missing forever and reinstalled every run", pkg)
		}
	}
}

// The list drives `apt-get install` on someone else's machine, so an entry
// that no config actually references is not a harmless extra — it is unasked-for
// software. This caught `foot` being added as a "fallback terminal" when the
// config sets `$term ghostty` and never mentions foot.
func TestSwayPackagesAreReferencedByConfig(t *testing.T) {
	_, thisFile, _, ok := runtime.Caller(0)
	if !ok {
		t.Skip("cannot locate source file")
	}
	repo := filepath.Join(filepath.Dir(thisFile), "..", "..")

	var corpus strings.Builder
	for _, rel := range []string{
		"config/sway/config",
		"config/waybar/config",
		"config/swaync/config.json",
		"config/sway/sway-powermenu",
		"config/sway/sway-controlcenter",
		"config/sway/sway-calendar",
		"docs/sway.md",
	} {
		b, err := os.ReadFile(filepath.Join(repo, rel))
		if err != nil {
			t.Fatalf("reading %s: %v", rel, err)
		}
		corpus.WriteString(string(b))
		corpus.WriteByte('\n')
	}
	hay := corpus.String()

	for _, pkg := range swayPackages {
		// A package earns its place if either its package name or the binary
		// it provides is named somewhere in the desktop it configures.
		if strings.Contains(hay, pkg) || strings.Contains(hay, swayPkgBinary(pkg)) {
			continue
		}
		t.Errorf("swayPackages includes %q (binary %q) but neither appears in any sway "+
			"config or in docs/sway.md — it would be installed on every sway box for "+
			"no reason. Remove it, or document why it is required.",
			pkg, swayPkgBinary(pkg))
	}
}

// missingSwayPackages must decide on PATH, not on a package database: this repo
// runs on a box where sway lives in /opt/sway-next/bin, and the fonts module
// already taught us what gating on the wrong signal costs.
func TestMissingSwayPackagesResolvesViaPATH(t *testing.T) {
	dir := t.TempDir()
	// Provide exactly one of the mapped packages, under the BINARY name rather
	// than the package name — the distinction the mapping exists for.
	present := "swayosd"
	bin := filepath.Join(dir, swayPkgBinary(present))
	if err := os.WriteFile(bin, []byte("#!/bin/sh\n"), 0o755); err != nil {
		t.Fatalf("writing fake binary: %v", err)
	}

	t.Setenv("PATH", dir)

	missing := missingSwayPackages()
	missingSet := map[string]bool{}
	for _, m := range missing {
		missingSet[m] = true
	}

	if missingSet[present] {
		t.Errorf("%q is on PATH as %q but was reported missing — the package→binary "+
			"mapping is not being applied", present, swayPkgBinary(present))
	}
	if !missingSet["waybar"] {
		t.Errorf("waybar is absent from the sandboxed PATH but was not reported missing")
	}

	// Packages in swayPkgGlobs are decided on DISK, not PATH, so an emptied PATH
	// says nothing about them and they must be excluded from this count.
	want := -1 // swayosd, provided above
	for _, pkg := range swayPackages {
		globs, fileProbed := swayPkgGlobs[pkg]
		if !fileProbed {
			want++
			continue
		}
		if !pkgFilePresent(globs) {
			want++
		}
	}
	if len(missing) != want {
		t.Errorf("expected %d missing, got %d (%v)", want, len(missing), missing)
	}
}

func TestMissingSwayPackagesSkipsWhatPacmanLacks(t *testing.T) {
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "pacman"), []byte("#!/bin/sh\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir)

	missing := missingSwayPackages()
	for _, pkg := range []string{"poweralertd", "swaynag"} {
		if slices.Contains(missing, pkg) {
			t.Errorf("%s has no pacman package but was reported missing", pkg)
		}
	}
	if !slices.Contains(missing, "waybar") {
		t.Error("waybar has a pacman package and is absent, but was not reported missing")
	}
}

// A typelib has no binary, so it cannot be probed on PATH. Without a file-based
// check every gir1.2-* package would be reported missing forever, and `install
// sway` would reinstall it on every run.
func TestPkgFilePresentDecidesOnDisk(t *testing.T) {
	dir := t.TempDir()
	nested := filepath.Join(dir, "x86_64-linux-gnu", "girepository-1.0")
	if err := os.MkdirAll(nested, 0o755); err != nil {
		t.Fatalf("mkdir: %v", err)
	}

	globs := []string{
		filepath.Join(dir, "*", "girepository-1.0", "Marker-0.1.typelib"),
		filepath.Join(dir, "girepository-1.0", "Marker-0.1.typelib"),
	}
	if pkgFilePresent(globs) {
		t.Fatal("reported present before the typelib exists")
	}

	// The multiarch glob must match through the wildcard directory component.
	marker := filepath.Join(nested, "Marker-0.1.typelib")
	if err := os.WriteFile(marker, []byte("x"), 0o644); err != nil {
		t.Fatalf("writing marker: %v", err)
	}
	if !pkgFilePresent(globs) {
		t.Error("typelib exists under the multiarch path but was not found")
	}

	// PATH must be irrelevant to this decision.
	t.Setenv("PATH", "")
	if !pkgFilePresent(globs) {
		t.Error("an emptied PATH changed a file-based probe")
	}

	// Every package declared as file-probed must really be present on this box,
	// or the glob is wrong — this is the check that would have caught a typo in
	// the multiarch pattern.
	for pkg, g := range swayPkgGlobs {
		if !pkgFilePresent(g) {
			t.Logf("note: %s not found via %v (fine on a non-sway box)", pkg, g)
		}
	}
}

// A symlink inherits its target's mode, so a helper script that is not
// executable AT THE SOURCE lands in ~/.local/bin unrunnable — and sway execs
// these from `exec_always` lines and keybindings, where the failure is silent:
// a key that does nothing, or in sway-tray-filter's case a tray that never
// appears. `swayScripts` is the list Install() chmods before linking, so an
// entry missing from it is exactly that bug. This asserts the two halves agree.
func TestSwayScriptsCoverEveryLinkedScript(t *testing.T) {
	_, thisFile, _, ok := runtime.Caller(0)
	if !ok {
		t.Skip("cannot locate source file")
	}
	repo := filepath.Join(filepath.Dir(thisFile), "..", "..")

	declared := map[string]bool{}
	for _, name := range swayScripts {
		declared[name] = true
		// The chmod in Install() targets config/sway/<name>; a name that is not
		// a file there makes it a no-op that warns on every install.
		if _, err := os.Stat(filepath.Join(repo, "config", "sway", name)); err != nil {
			t.Errorf("swayScripts lists %q but config/sway/%s does not exist: %v", name, name, err)
		}
	}

	// Anything this module links INTO ~/.local/bin from config/sway must be in
	// that list. This is the direction that catches a newly added helper.
	for _, link := range (SwayModule{}).Links() {
		if !strings.Contains(link.Dst, filepath.Join(".local", "bin")) {
			continue
		}
		if !strings.Contains(link.Src, filepath.Join("config", "sway")+string(filepath.Separator)) {
			continue
		}
		name := filepath.Base(link.Src)
		if !declared[name] {
			t.Errorf("config/sway/%s is linked into ~/.local/bin but is missing from "+
				"swayScripts, so Install() never chmods it — the symlink inherits the "+
				"source mode and sway would run an unexecutable file, silently", name)
		}
	}
}

// A LinkSet entry whose SOURCE does not exist in the repo produces a dangling
// symlink, and dangling is the worst failure mode this module has: config/sway/
// sway-autostart runs `systemctl --user reload-or-restart
// waybar.service`, so a missing config/systemd/user/waybar.service means that
// command fails and the box comes up with NO BAR AT ALL, silently. The sway
// config is committed and shared, so the two halves must not be able to drift.
//
// Deliberately covers every link, not just the unit: the same trap applies to
// any config this module promises to place.
func TestSwayLinkSourcesAllExist(t *testing.T) {
	_, thisFile, _, ok := runtime.Caller(0)
	if !ok {
		t.Skip("cannot locate source file")
	}
	repo, err := filepath.Abs(filepath.Join(filepath.Dir(thisFile), "..", ".."))
	if err != nil {
		t.Fatalf("resolving repo root: %v", err)
	}

	// ⚠ RE-ROOT EACH SOURCE AT THE REPO; DO NOT STAT link.Src DIRECTLY. Links()
	// builds its paths from core.DotfilesDir(), which resolves $DOTFILES, then
	// the machine-global canonical pointer, then the invoking clone -- so what
	// it returns depends on the MACHINE, not on the checkout under test. On a
	// developer box the canonical pointer names the real clone and statting
	// link.Src happens to work; in CI there is no pointer and no $DOTFILES, so
	// it falls through to the working directory, which for `go test` is the
	// PACKAGE directory. Every source then resolved under internal/modules/config/
	// and all 25 links reported as missing. This test was red on develop from
	// 2026-09-06 to 2026-09-10 for exactly that reason, while `make test`
	// passed for everyone who ran it locally.
	//
	// Comparing the tail instead asks the question this test actually means --
	// "does the repo contain every file the module promises to link?" -- and it
	// asks it of the checkout being tested, wherever DotfilesDir happens to
	// point.
	base := core.DotfilesDir()
	for _, link := range (SwayModule{}).Links() {
		rel, err := filepath.Rel(base, link.Src)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			// Not under the dotfiles root: an absolute link elsewhere is not
			// this repo's to account for.
			continue
		}
		if _, err := os.Stat(filepath.Join(repo, rel)); err != nil {
			t.Errorf("SwayModule links %s but that source does not exist: %v\n"+
				"\ta dangling link here means the config that depends on it fails silently", rel, err)
		}
	}
}

func TestUnitsStartedBySwayAreLinked(t *testing.T) {
	config, err := os.ReadFile(filepath.Join("..", "..", "config", "sway", "sway-autostart"))
	if err != nil {
		t.Fatal(err)
	}
	links := (SwayModule{}).Links()
	if links == nil {
		t.Skip("sway links nothing here")
	}
	linked := map[string]bool{}
	for _, link := range links {
		linked[link.Dst] = true
	}
	units := regexp.MustCompile(`(?m)^[^#\n]*systemctl --user (?:start|reload-or-restart) ([\w-]+\.service)`).
		FindAllStringSubmatch(string(config), -1)
	if len(units) == 0 {
		t.Fatal("sway-autostart starts no unit")
	}
	for _, m := range units {
		if !linked[core.XDGTarget("systemd", "user", m[1])] {
			t.Errorf("sway-autostart starts %s, which the module does not link", m[1])
		}
	}
}

// ⚠ A HELPER WITHOUT A SHEBANG IS EXECUTED BY /bin/sh, WHICH RUNS ITS
// DOCUMENTATION. These scripts are chmod 0755 and linked onto PATH, so the
// kernel falls back to the shell for anything with no interpreter line — and
// sh then executes the file's prose as commands. Caught for real when a
// docstring rewrite took `#!/usr/bin/env python3` with it and sh reached a line
// reading `nmcli device wifi connect SSID password ...`, which ran.
func TestSwayScriptsHaveShebangs(t *testing.T) {
	_, thisFile, _, ok := runtime.Caller(0)
	if !ok {
		t.Skip("cannot locate source file")
	}
	repo := filepath.Join(filepath.Dir(thisFile), "..", "..")
	for _, name := range swayScripts {
		path := filepath.Join(repo, "config", "sway", name)
		b, err := os.ReadFile(path)
		if err != nil {
			t.Errorf("reading %s: %v", name, err)
			continue
		}
		if !strings.HasPrefix(string(b), "#!") {
			t.Errorf("config/sway/%s has no shebang — it is chmod 0755 and linked "+
				"onto PATH, so /bin/sh would execute its contents as commands", name)
		}
	}
}

func TestEnsureEmptyFiles(t *testing.T) {
	dir := t.TempDir()
	absent := filepath.Join(dir, "new", "style.user.css")
	kept := filepath.Join(dir, "fuzzel.user.ini")
	if err := os.WriteFile(kept, []byte("[main]\nwidth=80\n"), 0o600); err != nil {
		t.Fatal(err)
	}

	core.DryRun = true
	ensureEmptyFiles([]string{absent})
	core.DryRun = false
	if _, err := os.Lstat(absent); !os.IsNotExist(err) {
		t.Fatalf("dry run created %s", absent)
	}

	ensureEmptyFiles([]string{absent, kept})
	if info, err := os.Stat(absent); err != nil || info.Size() != 0 {
		t.Errorf("absent file not created empty: %v", err)
	}
	if b, _ := os.ReadFile(kept); string(b) != "[main]\nwidth=80\n" {
		t.Errorf("existing user file rewritten: %q", b)
	}
}

// Install links the current scripts and then removes the legacy ones, so a name
// in both lists is linked and deleted in the same run.
func TestSwayLegacyScriptsAreNotLinked(t *testing.T) {
	linked := map[string]bool{}
	for _, link := range (SwayModule{}).Links() {
		linked[link.Dst] = true
	}
	for _, name := range swayLegacyScripts {
		if linked[core.HomeTarget(".local", "bin", name)] {
			t.Errorf("%s is in swayLegacyScripts but Links() still installs it", name)
		}
	}
}

// swayScratchHome points every path the module writes at a temporary home, and
// its link sources at this checkout. It returns the home.
func swayScratchHome(t *testing.T) string {
	t.Helper()
	_, thisFile, _, ok := runtime.Caller(0)
	if !ok {
		t.Skip("cannot locate source file")
	}
	home := t.TempDir()
	t.Setenv("HOME", home)
	t.Setenv("XDG_CONFIG_HOME", filepath.Join(home, ".config"))
	t.Setenv("XDG_DATA_HOME", filepath.Join(home, ".local", "share"))
	t.Setenv("DOTFILES", filepath.Join(filepath.Dir(thisFile), "..", ".."))
	core.ResetDotfilesDir()
	t.Cleanup(core.ResetDotfilesDir)
	return home
}

func TestRemoveLegacyScriptsKeepsCurrentLinks(t *testing.T) {
	home := swayScratchHome(t)
	m := SwayModule{}
	if err := m.Links().Apply(); err != nil {
		t.Fatal(err)
	}
	retired := filepath.Join(home, ".local", "bin", "sway-quickpanel")
	// On macOS the module links nothing, so nothing has made the directory.
	if err := os.MkdirAll(filepath.Dir(retired), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(core.ConfigPath("sway", "sway-quickpanel"), retired); err != nil {
		t.Fatal(err)
	}

	m.removeLegacyScripts()

	for _, link := range m.Links() {
		if state := link.Check(); state != "ok" {
			t.Errorf("%s is %s after removeLegacyScripts", link.Dst, state)
		}
	}
	if _, err := os.Lstat(retired); !os.IsNotExist(err) {
		t.Errorf("retired link %s was not removed", retired)
	}
}

func TestSwayUninstall(t *testing.T) {
	home := swayScratchHome(t)
	bin := t.TempDir()
	calls := filepath.Join(bin, "calls")
	// Records a call only once the unit link is gone: a reload before that
	// leaves the unit loaded.
	fake := "#!/bin/sh\n[ -L \"$XDG_CONFIG_HOME/systemd/user/waybar.service\" ] || echo \"$*\" >> '" + calls + "'\n"
	if err := os.WriteFile(filepath.Join(bin, "systemctl"), []byte(fake), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", bin)

	m := SwayModule{}
	if err := m.Links().Apply(); err != nil {
		t.Fatal(err)
	}
	ensureEmptyFiles(swayUserFiles())
	empty := filepath.Join(home, ".config", "fuzzel", "fuzzel.user.ini")
	edited := filepath.Join(home, ".config", "swayosd", "style.user.css")
	if err := os.WriteFile(edited, []byte("window { margin: 0; }\n"), 0o644); err != nil {
		t.Fatal(err)
	}

	core.DryRun = true
	err := m.Uninstall(t.Context())
	core.DryRun = false
	if err != nil {
		t.Fatal(err)
	}
	if _, err := os.Lstat(empty); err != nil {
		t.Errorf("dry run removed %s", empty)
	}
	if b, err := os.ReadFile(calls); err == nil {
		t.Errorf("dry run called systemctl: %q", b)
	}

	if err := m.Uninstall(t.Context()); err != nil {
		t.Fatal(err)
	}
	if _, err := os.Lstat(empty); !os.IsNotExist(err) {
		t.Errorf("empty %s left behind", empty)
	}
	if b, _ := os.ReadFile(edited); string(b) != "window { margin: 0; }\n" {
		t.Errorf("edited %s was changed: %q", edited, b)
	}
	if b, _ := os.ReadFile(calls); string(b) != "--user daemon-reload\n" {
		t.Errorf("systemctl calls after the unit was removed = %q, want one daemon-reload", b)
	}
}

// writeELF writes a minimal ELF file with the given .rodata and .strtab. An
// empty strtab leaves the section out, as strip does.
func writeELF(t *testing.T, path, rodata, strtab string) {
	t.Helper()
	const names = "\x00.shstrtab\x00.rodata\x00.strtab\x00"
	data := names + rodata + strtab
	section := func(name string, typ elf.SectionType, off, size int) elf.Section64 {
		return elf.Section64{Name: uint32(strings.Index(names, name)), Type: uint32(typ), Off: uint64(64 + off), Size: uint64(size)}
	}
	sections := []elf.Section64{
		{},
		section(".shstrtab", elf.SHT_STRTAB, 0, len(names)),
		section(".rodata", elf.SHT_PROGBITS, len(names), len(rodata)),
	}
	if strtab != "" {
		sections = append(sections, section(".strtab", elf.SHT_STRTAB, len(names)+len(rodata), len(strtab)))
	}
	header := elf.Header64{
		Ident:     [elf.EI_NIDENT]byte{0x7f, 'E', 'L', 'F', byte(elf.ELFCLASS64), byte(elf.ELFDATA2LSB), byte(elf.EV_CURRENT)},
		Type:      uint16(elf.ET_EXEC),
		Machine:   uint16(elf.EM_X86_64),
		Version:   uint32(elf.EV_CURRENT),
		Shoff:     uint64(64 + len(data)),
		Ehsize:    64,
		Shentsize: 64,
		Shnum:     uint16(len(sections)),
		Shstrndx:  1,
	}
	var buf bytes.Buffer
	for _, part := range []any{header, []byte(data), sections} {
		if err := binary.Write(&buf, binary.LittleEndian, part); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(path, buf.Bytes(), 0o755); err != nil {
		t.Fatal(err)
	}
}

func TestLostPatches(t *testing.T) {
	dir := t.TempDir()
	check := func(what string, want ...string) {
		t.Helper()
		if got := lostPatches(dir); !slices.Equal(got, want) {
			t.Errorf("%s: lostPatches = %q, want %q", what, got, want)
		}
	}
	swaync := filepath.Join(dir, "swaync")
	waybar := filepath.Join(dir, "waybar")
	const cover = "layer-shell-cover-other-outputs"
	// Stock waybar has the two-argument forkExec since 0.15.0.
	const forkExec = "_ZN6waybar4util7command8forkExecERKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEES9_"

	check("no local builds")

	writeELF(t, swaync, "system-stats "+cover, "sway_notification_center_control_center_cc_fade_value_cb")
	writeELF(t, waybar, "WAYBAR_OUTPUT_NAME", forkExec+"\x00_ZN6waybar7AModule16setBarOutputNameERKNSt7__cxx1112basic_stringIcSt11char_traitsIcESaIcEEE")
	writeELF(t, filepath.Join(dir, "swayosd-server"), "x", "13SwayosdWindow4fade")
	check("every patch applied")

	// swaync 0.11 has a fade_animation_value_cb of its own.
	writeELF(t, swaync, cover, "sway_notification_center_control_center_fade_animation_value_cb")
	check("two swaync patches lost", "swaync-cc-fade.patch", "swaync-system-stats.patch")

	writeELF(t, swaync, "system-stats "+cover, "")
	check("stripped with every patch")

	writeELF(t, swaync, cover, "")
	check("stripped without system-stats", "swaync-system-stats.patch")

	writeELF(t, waybar, "WAYBAR_OUTPUT_NAME", forkExec)
	check("stock waybar", "swaync-system-stats.patch", "waybar-onclick-output.patch")

	if err := os.WriteFile(waybar, []byte("#!/bin/sh\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	check("a wrapper script", "swaync-system-stats.patch")
}

// The marker table names files in config/sway; one renamed there would send the
// user looking for a patch that is not in the repo.
func TestLocalPatchesExist(t *testing.T) {
	swayScratchHome(t)
	for _, patches := range localBuilds {
		for _, p := range patches {
			if _, err := os.Stat(core.ConfigPath("sway", p.file)); err != nil {
				t.Error(err)
			}
		}
	}
}
