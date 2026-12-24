package tests

import (
	"encoding/json"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"syscall"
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

// swaySession runs the ordered start command of config/sway/config as sway does
// at login and on a reload. systemctl and the programs it starts are stubs; the
// process checks are real, and see only this test's SWAYSOCK.
type swaySession struct {
	t       *testing.T
	path    string
	command string
	env     []string
}

func newSwaySession(t *testing.T, unit string) *swaySession {
	t.Helper()
	if runtime.GOOS != "linux" {
		t.Skip("reads /proc")
	}
	config := readRepoFile(t, "config", "sway", "config")
	lock := firstMatch(t, config, `(?m)^set \$lock\s+(.*)$`)
	command := firstMatch(t, config, `(?ms)^exec_always (sh -c ' \\\n.*?[^\\])$`)

	path := stubPath(t, map[string]string{
		"dbus-update-activation-environment": `echo "dbus-update $*" >>"$LOG"`,
		"swayidle":                           `printf "%s\n" "$@" >>"$LOG.args"; /bin/sleep 20`,
		"xdg-desktop-por":                    `/bin/sleep 20`,
		"systemctl": `echo "$*" >>"$LOG"
[ "$*" = "--user start swayidle.service" ] || exit 0
case $UNIT in
up) swayidle unit & ;;
missing) exit 5 ;;
esac`,
	})
	for _, tool := range []string{"pgrep", "grep", "sleep"} {
		real, err := exec.LookPath(tool)
		if err != nil {
			t.Skip(err)
		}
		if err := os.Symlink(real, filepath.Join(path, tool)); err != nil {
			t.Fatal(err)
		}
	}
	s := &swaySession{
		t: t, path: path,
		command: strings.ReplaceAll(strings.ReplaceAll(command, "\\\n", " "), "$lock", lock),
		env: []string{"PATH=" + path, "LOG=" + filepath.Join(path, "log"),
			"SWAYSOCK=" + filepath.Join(path, "sock"), "UNIT=" + unit},
	}
	t.Cleanup(func() {
		for _, pid := range append(s.running("swayidle"), s.running("xdg-desktop-por")...) {
			syscall.Kill(pid, syscall.SIGKILL)
		}
	})
	return s
}

func (s *swaySession) start(command string, env ...string) {
	s.t.Helper()
	cmd := exec.Command("/bin/sh", "-c", command)
	cmd.Env = append(slices.Clone(s.env), env...)
	if err := cmd.Run(); err != nil {
		s.t.Logf("%v", err)
	}
}

// load runs the command and waits out the background check for swayidle.
func (s *swaySession) load() string {
	s.t.Helper()
	os.Remove(filepath.Join(s.path, "log"))
	s.start(s.command)
	time.Sleep(3 * time.Second)
	return readLog(s.t, s.path)
}

func (s *swaySession) running(name string) []int {
	s.t.Helper()
	out, _ := exec.Command("pgrep", "-x", name).Output()
	var pids []int
	for _, field := range strings.Fields(string(out)) {
		env, _ := os.ReadFile(filepath.Join("/proc", field, "environ"))
		if strings.Contains("\x00"+string(env), "\x00SWAYSOCK="+s.path) {
			pid, err := strconv.Atoi(field)
			if err != nil {
				s.t.Fatal(err)
			}
			pids = append(pids, pid)
		}
	}
	return pids
}

func TestOneSwayidlePerSession(t *testing.T) {
	for _, unit := range []string{"up", "missing", "failing"} {
		t.Run("unit "+unit, func(t *testing.T) {
			t.Parallel()
			s := newSwaySession(t, unit)
			calls := s.load()
			locker := s.running("swayidle")
			if len(locker) != 1 {
				t.Fatalf("%d swayidle processes after login, want 1", len(locker))
			}
			if stopped := strings.Contains(calls, "--user stop swayidle.service"); stopped != (unit != "up") {
				t.Errorf("unit stopped: %v", stopped)
			}
			s.load()
			if got := s.running("swayidle"); !slices.Equal(got, locker) {
				t.Errorf("swayidle was %v, is %v after a reload", locker, got)
			}
		})
	}
	t.Run("already running", func(t *testing.T) {
		t.Parallel()
		s := newSwaySession(t, "up")
		s.start("swayidle old &")
		time.Sleep(200 * time.Millisecond)
		if calls := s.load(); strings.Contains(calls, "swayidle.service") {
			t.Errorf("unit touched beside a running swayidle:\n%s", calls)
		}
		if n := len(s.running("swayidle")); n != 1 {
			t.Errorf("%d swayidle processes, want 1", n)
		}
	})
}

func TestSwayidleUnitMatchesFallback(t *testing.T) {
	s := newSwaySession(t, "missing")
	s.load()
	fallback, err := os.ReadFile(filepath.Join(s.path, "log.args"))
	if err != nil {
		t.Fatal(err)
	}

	unit := firstMatch(t, readRepoFile(t, "config", "systemd", "user", "swayidle.service"), `(?ms)^ExecStart=/usr/bin/env (swayidle .*?[^\\])$`)
	path := stubPath(t, map[string]string{"swayidle": `printf "%s\n" "$@" >"$LOG"`})
	runStubbed(t, path, unit)
	if got := readLog(t, path); got != string(fallback) {
		t.Errorf("swayidle.service runs swayidle with:\n%s\nconfig/sway/config with:\n%s", got, fallback)
	}
}

func TestSessionStartOrder(t *testing.T) {
	s := newSwaySession(t, "up")
	steps := []string{
		"--user import-environment DISPLAY WAYLAND_DISPLAY SWAYSOCK XDG_CURRENT_DESKTOP",
		"dbus-update --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP=sway",
		"--user stop xdg-desktop-portal.service xdg-desktop-portal-*.service",
		"--user reset-failed xdg-desktop-portal*",
		"--user reset-failed waybar.service",
		"--user reload-or-restart waybar.service",
	}
	// swayidle starts in the background, so its calls fall anywhere in between.
	calls := func() []string {
		return slices.DeleteFunc(strings.Split(strings.TrimSpace(s.load()), "\n"), func(call string) bool {
			return strings.Contains(call, "swayidle.service")
		})
	}

	s.start("xdg-desktop-por &", "SWAYSOCK="+filepath.Join(s.path, "earlier-session"))
	if got := calls(); !slices.Equal(got, steps) {
		t.Errorf("login:\n%s\nwant:\n%s", strings.Join(got, "\n"), strings.Join(steps, "\n"))
	}

	s.start("xdg-desktop-por &")
	time.Sleep(200 * time.Millisecond)
	steps = slices.Delete(steps, 2, 4)
	if got := calls(); !slices.Equal(got, steps) {
		t.Errorf("reload:\n%s\nwant:\n%s", strings.Join(got, "\n"), strings.Join(steps, "\n"))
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
			if d := time.Since(start); d > 4*time.Second {
				t.Errorf("after-resume blocked for %s", d)
			}
			if got := readLog(t, path); got != "output * power on\n" {
				t.Errorf("swaymsg calls before returning: %q", got)
			}
		})
	}
}
