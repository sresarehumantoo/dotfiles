package modules

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"runtime"
	"slices"
	"strings"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

// goDownloadsURL lists the current stable Go releases, newest first, with the
// sha256 of every file. It is the checksum source go.dev itself publishes;
// there is no signed SUMS file as there is for terraform.
const goDownloadsURL = "https://go.dev/dl/?mode=json"

type goRelease struct {
	Version string   `json:"version"`
	Stable  bool     `json:"stable"`
	Files   []goFile `json:"files"`
}

type goFile struct {
	Filename string `json:"filename"`
	OS       string `json:"os"`
	Arch     string `json:"arch"`
	SHA256   string `json:"sha256"`
	Kind     string `json:"kind"`
}

// goArchiveFor returns rel's archive for goos/goarch.
func goArchiveFor(rel goRelease, goos, goarch string) (goFile, bool) {
	i := slices.IndexFunc(rel.Files, func(f goFile) bool {
		return f.Kind == "archive" && f.OS == goos && f.Arch == goarch && strings.HasSuffix(f.Filename, ".tar.gz")
	})
	if i < 0 {
		return goFile{}, false
	}
	return rel.Files[i], true
}

// latestGo returns the newest stable release from go.dev.
func latestGo(ctx context.Context) (goRelease, error) {
	out, err := runNetProbe(ctx, "curl", "-fsSL", goDownloadsURL)
	if err != nil {
		return goRelease{}, fmt.Errorf("fetch go releases: %w", err)
	}
	var rels []goRelease
	if err := json.Unmarshal(out, &rels); err != nil {
		return goRelease{}, fmt.Errorf("parse go releases: %w", err)
	}
	i := slices.IndexFunc(rels, func(r goRelease) bool { return r.Stable })
	if i < 0 {
		return goRelease{}, fmt.Errorf("go.dev lists no stable release")
	}
	return rels[i], nil
}

// goRoot is where dfinstall keeps the upstream toolchain. Distro Go lags the
// go directive of current modules (Debian 13 ships 1.24), so on Linux the
// packages module leaves it out and this tree, linked from ~/.local/bin, wins
// on PATH. macOS keeps Homebrew's go, which tracks upstream.
func goRoot() string { return core.HomeTarget(".local", "go") }

var goBins = []string{"go", "gofmt"}

// installedGo returns the version in goRoot's VERSION file, e.g. "go1.27.5",
// or "" when there is no toolchain there.
func installedGo() string {
	root := goRoot()
	if root == "" {
		return ""
	}
	b, err := os.ReadFile(filepath.Join(root, "VERSION"))
	if err != nil {
		return ""
	}
	v, _, _ := strings.Cut(string(b), "\n")
	return strings.TrimSpace(v)
}

// goLinked reports whether ~/.local/bin/go and gofmt point into goRoot.
func goLinked() bool {
	for _, b := range goBins {
		want := filepath.Join(goRoot(), "bin", b)
		if got, err := os.Readlink(core.HomeTarget(".local", "bin", b)); err != nil || got != want {
			return false
		}
	}
	return true
}

// ensureGo installs the latest stable Go into goRoot when there is none, or
// with --upgrade when a newer one is out, and links it into ~/.local/bin. A
// toolchain already in goRoot is adopted as is, whoever unpacked it.
func ensureGo(ctx context.Context) error {
	if core.IsMac() {
		return nil
	}
	have := installedGo()
	if have != "" && !core.UpgradeMode {
		if err := linkGo(); err != nil {
			return err
		}
		core.Ok("Go %s already installed", strings.TrimPrefix(have, "go"))
		return nil
	}
	rel, err := latestGo(ctx)
	if err != nil {
		if have != "" {
			core.Warn("Go upgrade check: %v", err)
			return linkGo()
		}
		return err
	}
	if have == rel.Version {
		if err := linkGo(); err != nil {
			return err
		}
		core.Ok("Go %s is the latest release", strings.TrimPrefix(have, "go"))
		return nil
	}
	if err := installGoRelease(ctx, rel); err != nil {
		return err
	}
	return linkGo()
}

// installGoRelease unpacks rel's archive into goRoot after checking it
// against go.dev's sha256. Staged beside goRoot so the swap is a rename on
// one filesystem and a failed download never leaves a half-replaced tree.
func installGoRelease(ctx context.Context, rel goRelease) error {
	f, ok := goArchiveFor(rel, runtime.GOOS, runtime.GOARCH)
	if !ok || f.SHA256 == "" {
		return fmt.Errorf("no Go %s archive for %s/%s", rel.Version, runtime.GOOS, runtime.GOARCH)
	}
	root := goRoot()
	if err := core.CheckTarget(root); err != nil {
		return err
	}
	parent := filepath.Dir(root)
	if err := os.MkdirAll(parent, 0o755); err != nil {
		return err
	}
	stage, err := os.MkdirTemp(parent, ".go-stage-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(stage)

	archive := filepath.Join(stage, f.Filename)
	core.Info("Installing Go %s...", strings.TrimPrefix(rel.Version, "go"))
	if err := runNetCmd(ctx, "curl", "-fsSL", "-o", archive, "https://dl.google.com/go/"+f.Filename); err != nil {
		return fmt.Errorf("download %s: %w", f.Filename, err)
	}
	got, err := core.FileHash(archive)
	if err != nil {
		return err
	}
	if !strings.EqualFold(got, f.SHA256) {
		return fmt.Errorf("sha256 mismatch for %s: want %s, got %s", f.Filename, f.SHA256, got)
	}
	if err := runCmd(ctx, "tar", "-xzf", archive, "-C", stage); err != nil {
		return fmt.Errorf("extract %s: %w", f.Filename, err)
	}
	if _, err := os.Stat(filepath.Join(stage, "go", "bin", "go")); err != nil {
		return fmt.Errorf("extract %s: no go/bin/go", f.Filename)
	}
	if err := core.RemoveManagedDir(root); err != nil {
		return err
	}
	if err := os.Rename(filepath.Join(stage, "go"), root); err != nil {
		return err
	}
	core.Changed("Go %s installed to %s", strings.TrimPrefix(rel.Version, "go"), root)
	return nil
}

// linkGo points ~/.local/bin/go and gofmt at goRoot. A regular file there is
// left alone rather than replaced: something else put it there.
func linkGo() error {
	for _, b := range goBins {
		link := core.HomeTarget(".local", "bin", b)
		if err := core.CheckTarget(link); err != nil {
			return err
		}
		if fi, err := os.Lstat(link); err == nil && fi.Mode()&os.ModeSymlink == 0 {
			return fmt.Errorf("%s exists and is not a symlink; move it aside to let dfinstall manage Go", link)
		}
		if err := core.LinkFile(filepath.Join(goRoot(), "bin", b), link); err != nil {
			return fmt.Errorf("link %s: %w", b, err)
		}
	}
	return nil
}
