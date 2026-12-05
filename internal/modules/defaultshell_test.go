package modules

// In-package: accountShell is unexported. It decides whether chsh runs at all,
// so reading $SHELL instead re-ran chsh, and its password prompt, every time
// until the next login.

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

func TestAccountShell_ReadsPasswdNotSHELL(t *testing.T) {
	if core.IsMac() {
		t.Skip("reads dscl on macOS")
	}
	dir := t.TempDir()
	getent := "#!/bin/sh\n[ \"$1 $2\" = \"passwd tester\" ] && echo 'tester:x:1000:1000::/home/tester:/usr/bin/zsh'\n"
	if err := os.WriteFile(filepath.Join(dir, "getent"), []byte(getent), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", dir)
	t.Setenv("USER", "tester")
	t.Setenv("SHELL", "/bin/bash")

	if got := accountShell(context.Background()); got != "/usr/bin/zsh" {
		t.Fatalf("accountShell = %q, want the passwd entry's /usr/bin/zsh", got)
	}

	t.Setenv("USER", "nobody-here")
	if got := accountShell(context.Background()); got != "/bin/bash" {
		t.Fatalf("with no passwd entry, accountShell = %q, want $SHELL", got)
	}
}

// A desktop session started before chsh keeps its old $SHELL, and every
// terminal it opens runs that, so doctor has to say a re-login is needed.
func TestCheckLoginShell_FlagsSessionStartedBeforeChange(t *testing.T) {
	if core.IsMac() {
		t.Skip("reads dscl on macOS")
	}
	dir := t.TempDir()
	getent := "#!/bin/sh\necho 'tester:x:1000:1000::/home/tester:" + filepath.Join(dir, "zsh") + "'\n"
	for name, body := range map[string]string{"getent": getent, "zsh": "#!/bin/sh\n"} {
		if err := os.WriteFile(filepath.Join(dir, name), []byte(body), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("PATH", dir)
	t.Setenv("USER", "tester")

	t.Setenv("SHELL", "/bin/bash")
	if got := checkLoginShell()(); !strings.Contains(got, "log out and back in") {
		t.Fatalf("SHELL=/bin/bash with a zsh account: got %q, want a re-login hint", got)
	}

	t.Setenv("SHELL", "/bin/zsh")
	if got := checkLoginShell()(); got != "" {
		t.Fatalf("SHELL=/bin/zsh: got %q, want no problem", got)
	}
}
