package tests

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strings"
	"testing"
	"time"
)

// stubPath returns a directory holding only sh and the given scripts, to be
// used as the whole PATH: a command missing from it fails instead of reaching
// the developer's own session.
func stubPath(t *testing.T, scripts map[string]string) string {
	t.Helper()
	dir := t.TempDir()
	if err := os.Symlink("/bin/sh", filepath.Join(dir, "sh")); err != nil {
		t.Fatal(err)
	}
	for name, body := range scripts {
		if err := os.WriteFile(filepath.Join(dir, name), []byte("#!/bin/sh\n"+body+"\n"), 0o755); err != nil {
			t.Fatal(err)
		}
	}
	return dir
}

func runStubbed(t *testing.T, path, command string) {
	t.Helper()
	cmd := exec.Command("/bin/sh", "-c", command)
	cmd.Env = []string{"PATH=" + path, "LOG=" + filepath.Join(path, "log")}
	if err := cmd.Run(); err != nil {
		t.Logf("%s: %v", command, err)
	}
}

func readLog(t *testing.T, path string) string {
	t.Helper()
	b, err := os.ReadFile(filepath.Join(path, "log"))
	if err != nil && !os.IsNotExist(err) {
		t.Fatal(err)
	}
	return string(b)
}

func readRepoFile(t *testing.T, elem ...string) string {
	t.Helper()
	b, err := os.ReadFile(filepath.Join(append([]string{".."}, elem...)...))
	if err != nil {
		t.Fatal(err)
	}
	return string(b)
}

func firstMatch(t *testing.T, text, pattern string) string {
	t.Helper()
	m := regexp.MustCompile(pattern).FindStringSubmatch(text)
	if m == nil {
		t.Fatalf("no match for %s", pattern)
	}
	return m[1]
}

func TestWaybarStartsAfterEnvironmentImport(t *testing.T) {
	line := firstMatch(t, readRepoFile(t, "config", "sway", "config"), `(?m)^exec_always (.*waybar\.service.*)$`)
	path := stubPath(t, map[string]string{"systemctl": `echo "$*" >>"$LOG"`})
	runStubbed(t, path, line)

	want := strings.Join([]string{
		"--user import-environment DISPLAY WAYLAND_DISPLAY SWAYSOCK XDG_CURRENT_DESKTOP",
		"--user reset-failed waybar.service",
		"--user reload-or-restart waybar.service",
		"",
	}, "\n")
	if got := readLog(t, path); got != want {
		t.Errorf("systemctl calls:\n%swant:\n%s", got, want)
	}
}

func TestRegionScreenshot(t *testing.T) {
	commands := map[string]string{
		"Print": firstMatch(t, readRepoFile(t, "config", "sway", "config"), `(?m)^bindsym Print\s+exec (.*)$`),
	}
	var swaync struct {
		WidgetConfig struct {
			ButtonsGrid struct {
				Actions []struct{ Command string }
			} `json:"buttons-grid"`
		} `json:"widget-config"`
	}
	if err := json.Unmarshal([]byte(readRepoFile(t, "config", "swaync", "config.json")), &swaync); err != nil {
		t.Fatal(err)
	}
	for _, a := range swaync.WidgetConfig.ButtonsGrid.Actions {
		// swaync pastes the command into /bin/sh -c "%s" unescaped.
		if strings.Contains(a.Command, `"`) {
			t.Errorf("double quote in swaync button command: %s", a.Command)
		}
		if strings.Contains(a.Command, "slurp") {
			commands["swaync button"] = a.Command
		}
	}
	if len(commands) != 2 {
		t.Fatal("no swaync button runs slurp")
	}

	for name, command := range commands {
		for _, tc := range []struct{ outcome, slurp, want string }{
			{"canceled", "exit 1", ""},
			{"selected", `echo "1,2 3x4"`, "copied 1,2 3x4\n"},
		} {
			t.Run(name+" "+tc.outcome, func(t *testing.T) {
				path := stubPath(t, map[string]string{
					"slurp":         tc.slurp,
					"grim":          `region=$2; [ "$region" = - ] && read -r region; echo "$region"`,
					"wl-copy":       `read -r image; echo "copied $image" >>"$LOG"`,
					"swaync-client": "",
					"sleep":         "",
				})
				runStubbed(t, path, command)
				if got := readLog(t, path); got != tc.want {
					t.Errorf("clipboard writes %q, want %q", got, tc.want)
				}
			})
		}
	}
}

// swayidle -w handles no other event until the command returns, so a slow
// after-resume would delay the lock of a second suspend.
func TestAfterResumeReturnsAtOnce(t *testing.T) {
	for _, file := range []string{"config/sway/config", "config/systemd/user/swayidle.service"} {
		t.Run(file, func(t *testing.T) {
			command := firstMatch(t, readRepoFile(t, filepath.FromSlash(file)), `after-resume\s+'([^']+)'`)
			path := stubPath(t, map[string]string{
				"swaymsg": `echo "$*" >>"$LOG"`,
				"sleep":   `exec /bin/sleep "$1"`,
			})
			start := time.Now()
			runStubbed(t, path, command)
			if d := time.Since(start); d > 2*time.Second {
				t.Errorf("after-resume blocked for %s", d)
			}
			if got := readLog(t, path); got != "output * power on\n" {
				t.Errorf("swaymsg calls before returning: %q", got)
			}
		})
	}
}
