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

// fakeChsh puts zsh, getent, chsh and sudo on PATH. The account's shell is
// bash; chsh logs its arguments and succeeds only when run through sudo; sudo
// logs its arguments, answers `-n true` with sudoN, accepts -v and -k, and
// runs anything else.
func fakeChsh(t *testing.T, sudoN string) (dir, zsh string) {
	t.Helper()
	if core.IsMac() {
		t.Skip("chsh needs no sudo on macOS")
	}
	if os.Geteuid() == 0 {
		t.Skip("SudoCmd skips sudo as root")
	}
	dir = t.TempDir()
	zsh = filepath.Join(dir, "zsh")
	bins := map[string]string{
		"zsh":    "",
		"getent": "echo 'tester:x:1000:1000::/home/tester:/bin/bash'\n",
		"chsh":   "echo \"$*\" >> " + filepath.Join(dir, "chsh.log") + "\n[ -n \"$VIA_SUDO\" ]\n",
		"sudo":   "echo \"$*\" >> " + filepath.Join(dir, "sudo.log") + "\ncase \"$*\" in\n  '-n true') exit " + sudoN + " ;;\n  -v|-k) exit 0 ;;\nesac\nVIA_SUDO=1 exec \"$@\"\n",
	}
	for name, body := range bins {
		if err := os.WriteFile(filepath.Join(dir, name), []byte("#!/bin/sh\n"+body), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	t.Setenv("PATH", dir)
	t.Setenv("USER", "tester")
	t.Setenv("SHELL", "/bin/zsh")
	core.ReleaseSudo()
	t.Cleanup(core.ReleaseSudo)
	return dir, zsh
}

func setCanPrompt(t *testing.T, v bool) {
	t.Helper()
	prev := canPrompt
	canPrompt = func() bool { return v }
	t.Cleanup(func() { canPrompt = prev })
}

// A refused chsh (no password set yet, as during bootstrap) falls back to sudo
// chsh through runCmd when there is a terminal for sudo to prompt on, even
// with no cached sudo credentials.
func TestDefaultShell_FallsBackToSudoWhenChshFails(t *testing.T) {
	dir, zsh := fakeChsh(t, "1")
	setCanPrompt(t, true)
	prev := core.Interactive
	core.Interactive = true
	t.Cleanup(func() { core.Interactive = prev })

	if err := (DefaultShellModule{}).Install(context.Background()); err != nil {
		t.Fatalf("Install: %v", err)
	}
	if got, want := sudoCallsIn(t, filepath.Join(dir, "chsh.log")), "-s "+zsh+"\n-s "+zsh+" tester"; got != want {
		t.Errorf("chsh calls:\n%s\nwant plain chsh, then chsh via sudo:\n%s", got, want)
	}
	if got := sudoCallsIn(t, filepath.Join(dir, "sudo.log")); got != "-n true\n-v\nchsh -s "+zsh+" tester" {
		t.Errorf("sudo calls:\n%s\nwant the probe, the password prompt, then chsh", got)
	}
}

// Without a terminal neither chsh nor a sudo password prompt can work, so only
// sudo -n is tried, and the error names the command to run by hand.
func TestDefaultShell_NoTTYWithoutCachedSudoNamesTheCommand(t *testing.T) {
	dir, zsh := fakeChsh(t, "1")
	setCanPrompt(t, false)

	err := (DefaultShellModule{}).Install(context.Background())
	if want := "run: sudo chsh -s " + zsh + " tester"; err == nil || !strings.Contains(err.Error(), want) {
		t.Fatalf("Install error = %v, want it to contain %q", err, want)
	}
	if got := sudoCallsIn(t, filepath.Join(dir, "chsh.log")); got != "" {
		t.Errorf("chsh ran without a terminal:\n%s", got)
	}
	if got := sudoCallsIn(t, filepath.Join(dir, "sudo.log")); got != "-n true" {
		t.Errorf("sudo calls:\n%s\nwant only the -n true probe", got)
	}
}
