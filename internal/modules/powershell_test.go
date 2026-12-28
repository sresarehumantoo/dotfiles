package modules

import (
	"context"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"testing"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

func TestOhMyPoshPinMatchesWindows(t *testing.T) {
	data, err := os.ReadFile("../../bootstrap/windows-setup.ps1")
	if err != nil {
		t.Fatal(err)
	}
	m := regexp.MustCompile(`(?m)^\$OhMyPoshTag = '([^']+)'`).FindSubmatch(data)
	if m == nil {
		t.Fatal("no $OhMyPoshTag in bootstrap/windows-setup.ps1")
	}
	if string(m[1]) != ohMyPoshTag {
		t.Errorf("bootstrap/windows-setup.ps1 pins Oh My Posh %s, the powershell module %s", m[1], ohMyPoshTag)
	}
}

const (
	pinnedPosh  = "#!/bin/sh\necho 33.4.2\n"
	olderPosh   = "#!/bin/sh\necho 32.0.0\n"
	foreignPosh = "#!/bin/sh\necho 99.9.9\n"
)

// fakeOhMyPosh pins the fake releases above and serves download through a fake
// curl. It returns the install path, which holds existing unless that is empty.
func fakeOhMyPosh(t *testing.T, existing, download string) string {
	t.Helper()
	home, bin := t.TempDir(), t.TempDir()
	t.Setenv("HOME", home)
	t.Setenv("XDG_CONFIG_HOME", filepath.Join(home, ".config"))
	t.Setenv("PATH", bin+":/usr/bin:/bin")

	write := func(path, content string) string {
		t.Helper()
		if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(path, []byte(content), 0o755); err != nil {
			t.Fatal(err)
		}
		sum, err := core.FileHash(path)
		if err != nil {
			t.Fatal(err)
		}
		return sum
	}
	pinned := write(filepath.Join(bin, "pinned"), pinnedPosh)
	older := write(filepath.Join(bin, "older"), olderPosh)
	served := filepath.Join(bin, "served")
	write(served, download)
	write(filepath.Join(bin, "curl"), "#!/bin/sh\nwhile [ $# -gt 1 ]; do\n\t[ \"$1\" = -o ] && exec cp '"+served+"' \"$2\"\n\tshift\ndone\nexit 1\n")

	platform := runtime.GOOS + "/" + runtime.GOARCH
	saved, had := ohMyPoshSha256[platform]
	ohMyPoshSha256[platform] = []string{pinned, older}
	t.Cleanup(func() {
		if had {
			ohMyPoshSha256[platform] = saved
		} else {
			delete(ohMyPoshSha256, platform)
		}
	})

	dst := ohMyPoshPath()
	if existing != "" {
		write(dst, existing)
	}
	return dst
}

func wantFile(t *testing.T, path, want string) {
	t.Helper()
	got, err := os.ReadFile(path)
	if err != nil && !os.IsNotExist(err) {
		t.Fatal(err)
	}
	if string(got) != want {
		t.Errorf("%s holds %q, want %q", path, got, want)
	}
}

func TestEnsureOhMyPosh(t *testing.T) {
	for _, tc := range []struct {
		name, existing, download, want string
		dryRun, wantErr                bool
	}{
		{name: "installs", download: pinnedPosh, want: pinnedPosh},
		{name: "replaces an earlier pin", existing: olderPosh, download: pinnedPosh, want: pinnedPosh},
		{name: "keeps the user's own", existing: foreignPosh, download: pinnedPosh, want: foreignPosh},
		{name: "refuses a wrong checksum", download: foreignPosh, wantErr: true},
		{name: "keeps the old copy on a wrong checksum", existing: olderPosh, download: foreignPosh, want: olderPosh, wantErr: true},
		{name: "dry run", download: pinnedPosh, dryRun: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			dst := fakeOhMyPosh(t, tc.existing, tc.download)
			core.DryRun = tc.dryRun
			t.Cleanup(func() { core.DryRun = false })
			if err := ensureOhMyPosh(context.Background()); (err != nil) != tc.wantErr {
				t.Errorf("err = %v, want error %v", err, tc.wantErr)
			}
			wantFile(t, dst, tc.want)
		})
	}
}

func TestPowershellInstallAndUninstall(t *testing.T) {
	root, err := filepath.Abs("../..")
	if err != nil {
		t.Fatal(err)
	}
	t.Cleanup(core.ResetDotfilesDir)
	t.Setenv("DOTFILES", root)
	core.ResetDotfilesDir()
	dst := fakeOhMyPosh(t, "", pinnedPosh)
	pwsh := filepath.Join(filepath.SplitList(os.Getenv("PATH"))[0], "pwsh")
	if err := os.WriteFile(pwsh, []byte("#!/bin/sh\n"), 0o755); err != nil {
		t.Fatal(err)
	}
	profile := PowershellModule{}.Links()[0].Dst

	if err := (PowershellModule{}).Install(context.Background()); err != nil {
		t.Fatal(err)
	}
	wantFile(t, dst, pinnedPosh)
	if _, err := os.Lstat(profile); err != nil {
		t.Errorf("profile not linked: %v", err)
	}
	if err := (PowershellModule{}).Uninstall(context.Background()); err != nil {
		t.Fatal(err)
	}
	wantFile(t, dst, "")
	if _, err := os.Lstat(profile); !os.IsNotExist(err) {
		t.Errorf("profile link still there: %v", err)
	}
}

func TestPowershellUninstallOhMyPosh(t *testing.T) {
	for _, tc := range []struct {
		name, existing, want string
		dryRun               bool
	}{
		{name: "removes the pinned release", existing: pinnedPosh},
		{name: "removes an earlier pin", existing: olderPosh},
		{name: "keeps the user's own", existing: foreignPosh, want: foreignPosh},
		{name: "dry run", existing: pinnedPosh, want: pinnedPosh, dryRun: true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			dst := fakeOhMyPosh(t, tc.existing, "")
			core.DryRun = tc.dryRun
			t.Cleanup(func() { core.DryRun = false })
			if err := (PowershellModule{}).Uninstall(context.Background()); err != nil {
				t.Fatal(err)
			}
			wantFile(t, dst, tc.want)
		})
	}

	t.Run("keeps a link", func(t *testing.T) {
		dst := fakeOhMyPosh(t, pinnedPosh, "")
		target := dst + "-real"
		if err := os.Rename(dst, target); err != nil {
			t.Fatal(err)
		}
		if err := os.Symlink(target, dst); err != nil {
			t.Fatal(err)
		}
		if err := (PowershellModule{}).Uninstall(context.Background()); err != nil {
			t.Fatal(err)
		}
		if _, err := os.Lstat(dst); err != nil {
			t.Error(err)
		}
	})
}
