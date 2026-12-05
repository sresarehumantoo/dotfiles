package modules

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"strings"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
	"golang.org/x/term"
)

type DefaultShellModule struct{}

func (DefaultShellModule) Name() string { return "defaultshell" }

func (DefaultShellModule) Install(ctx context.Context) error {
	zshPath, err := loginZsh()
	if err != nil {
		core.Warn("zsh not found; install it first")
		return nil
	}

	if accountShell(ctx) == zshPath {
		core.Ok("Default shell is already zsh")
		noticeStaleSession()
		return nil
	}

	if core.DryRun {
		core.Info("would change default shell to %s", zshPath)
		return nil
	}

	core.Info("Changing default shell to zsh...")
	if !changeShell(ctx, zshPath) {
		return fmt.Errorf("could not change the login shell; run: sudo %s", strings.Join(chshArgs(zshPath), " "))
	}
	core.Changed("default shell set to %s", zshPath)
	noticeStaleSession()
	return nil
}

func changeShell(ctx context.Context, zshPath string) bool {
	tty := core.Interactive && term.IsTerminal(int(os.Stdin.Fd()))

	// Plain chsh needs no root: it asks for the user's own password. That
	// needs a terminal.
	if tty {
		cmd := exec.CommandContext(ctx, "chsh", "-s", zshPath)
		cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
		core.PauseSpinner()
		err := cmd.Run()
		core.ResumeSpinner()
		if err == nil {
			return true
		}
	}

	// chsh refused (a wrong password, or an account with no password yet, as
	// during bootstrap): sudo. With a terminal that may ask for the sudo
	// password, as apt does; without one, only where sudo needs no prompt.
	if tty && !core.IsMac() {
		return runCmd(ctx, "sudo", chshArgs(zshPath)...) == nil
	}
	if _, err := runProbe(ctx, "sudo", "-n", "true"); err == nil {
		return runCmd(ctx, "sudo", chshArgs(zshPath)...) == nil
	}
	return false
}

// chshArgs names the user when $USER is set; without it (a container started
// with docker run -u, for one) chsh changes the caller's own shell.
func chshArgs(zshPath string) []string {
	args := []string{"chsh", "-s", zshPath}
	if user := os.Getenv("USER"); user != "" {
		args = append(args, user)
	}
	return args
}

// noticeStaleSession says when the running login session predates the change.
// Terminals start $SHELL, which the session inherited at login, so a desktop
// that was already up keeps opening the old shell (and so no tmux, which
// starts from .zshrc) until the user logs out and back in.
func noticeStaleSession() {
	if s := staleSessionShell(); s != "" {
		core.Notice("This login session started with SHELL=%s, so terminals opened from it still run that shell. Log out and back in to get zsh.", s)
	}
}

// staleSessionShell is $SHELL when it is set and is not zsh, else "".
func staleSessionShell() string {
	if s := os.Getenv("SHELL"); s != "" && filepath.Base(s) != "zsh" {
		return s
	}
	return ""
}

func (DefaultShellModule) Status() core.ModuleStatus {
	s := core.ModuleStatus{Name: "defaultshell"}
	zshPath, err := loginZsh()
	if err != nil {
		s.Missing = 1
		s.Extra = "zsh not found"
		return s
	}
	// Status has no context to inherit; ProbeTimeout bounds the lookup.
	if shell := accountShell(context.Background()); shell == zshPath {
		s.Linked = 1
		s.Extra = "zsh"
	} else {
		s.Missing = 1
		s.Extra = shell
	}
	return s
}

// accountShell is the login shell recorded for the current user. Not $SHELL,
// which only changes at the next login, so after a successful chsh every run
// in the same session would change it (and ask for the password) again.
func accountShell(ctx context.Context) string {
	user := os.Getenv("USER")
	if user != "" {
		if core.IsMac() {
			// "UserShell: /bin/zsh"
			if out, err := runProbe(ctx, "dscl", ".", "-read", "/Users/"+user, "UserShell"); err == nil {
				if _, shell, ok := strings.Cut(strings.TrimSpace(string(out)), ": "); ok {
					return shell
				}
			}
		} else if out, err := runProbe(ctx, "getent", "passwd", user); err == nil {
			if fields := strings.Split(strings.TrimSpace(string(out)), ":"); len(fields) == 7 {
				return fields[6]
			}
		}
	}
	return os.Getenv("SHELL")
}

// loginZsh is the zsh to make the login shell. On macOS that is the system
// /bin/zsh: brew's zsh wins a PATH lookup but is not in /etc/shells, so chsh
// refuses it.
func loginZsh() (string, error) {
	if core.IsMac() {
		return "/bin/zsh", nil
	}
	return exec.LookPath("zsh")
}
