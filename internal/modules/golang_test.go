package modules

// In-package: archive selection and the adopt-an-existing-tree checks behind
// ensureGo are unexported.

import (
	"encoding/json"
	"os"
	"path/filepath"
	"testing"
)

// Trimmed from go.dev/dl/?mode=json: the source, installer and archive files
// share os/arch, so selection must key on kind and suffix too.
const goReleasesFixture = `[{"version":"go1.27.5","stable":true,"files":[
{"filename":"go1.27.5.src.tar.gz","os":"","arch":"","sha256":"aa","kind":"source"},
{"filename":"go1.27.5.darwin-arm64.pkg","os":"darwin","arch":"arm64","sha256":"bb","kind":"installer"},
{"filename":"go1.27.5.darwin-arm64.tar.gz","os":"darwin","arch":"arm64","sha256":"cc","kind":"archive"},
{"filename":"go1.27.5.linux-amd64.tar.gz","os":"linux","arch":"amd64","sha256":"174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91","kind":"archive"},
{"filename":"go1.27.5.windows-amd64.zip","os":"windows","arch":"amd64","sha256":"dd","kind":"archive"}]}]`

func TestGoArchiveFor(t *testing.T) {
	var rels []goRelease
	if err := json.Unmarshal([]byte(goReleasesFixture), &rels); err != nil {
		t.Fatal(err)
	}
	rel := rels[0]
	for _, tc := range []struct{ goos, goarch, want string }{
		{"linux", "amd64", "go1.27.5.linux-amd64.tar.gz"},
		{"darwin", "arm64", "go1.27.5.darwin-arm64.tar.gz"},
	} {
		if f, ok := goArchiveFor(rel, tc.goos, tc.goarch); !ok || f.Filename != tc.want {
			t.Errorf("%s/%s: got %q, %v; want %q", tc.goos, tc.goarch, f.Filename, ok, tc.want)
		}
	}
	if f, ok := goArchiveFor(rel, "windows", "amd64"); ok {
		t.Errorf("windows ships a zip, not a tar.gz, but got %q", f.Filename)
	}
	if f, ok := goArchiveFor(rel, "linux", "arm64"); ok {
		t.Errorf("linux/arm64 is not in the fixture but got %q", f.Filename)
	}
}

func TestInstalledGoAndLinks(t *testing.T) {
	home := t.TempDir()
	t.Setenv("HOME", home)
	if got := installedGo(); got != "" {
		t.Fatalf("no toolchain yet, got %q", got)
	}

	// A tree unpacked by hand, as on a machine that had Go before dfinstall
	// managed it, is adopted rather than reinstalled.
	bin := filepath.Join(home, ".local", "go", "bin")
	if err := os.MkdirAll(bin, 0o755); err != nil {
		t.Fatal(err)
	}
	for _, b := range goBins {
		if err := os.WriteFile(filepath.Join(bin, b), []byte("#!/bin/sh\n"), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(home, ".local", "go", "VERSION"), []byte("go1.27.4\ntime 2026-11-01T00:00:00Z\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	if got := installedGo(); got != "go1.27.4" {
		t.Fatalf("installedGo = %q, want go1.27.4", got)
	}
	if goLinked() {
		t.Fatal("goLinked before any link exists")
	}
	if err := linkGo(); err != nil {
		t.Fatal(err)
	}
	if !goLinked() {
		t.Fatal("goLinked false after linkGo")
	}

	// A regular file in ~/.local/bin is someone else's and is not replaced.
	gofmt := filepath.Join(home, ".local", "bin", "gofmt")
	os.Remove(gofmt)
	if err := os.WriteFile(gofmt, []byte("other"), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := linkGo(); err == nil {
		t.Fatal("linkGo replaced a regular file")
	}
}
