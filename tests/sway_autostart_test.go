package tests

import (
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"testing"
	"time"
)

// swayHost is one login's runtime directory and stub programs, shared by every
// session on it. The process, socket and lock checks are the real ones.
type swayHost struct {
	path, runtime, home string
}

func newSwayHost(t *testing.T) *swayHost {
	t.Helper()
	if runtime.GOOS != "linux" {
		t.Skip("reads /proc")
	}
	h := &swayHost{
		path: stubPath(t, map[string]string{
			"swayidle":        `: >"$SWAYSOCK.started"; while :; do /bin/sleep 0.1; done`,
			"xdg-desktop-por": `while :; do /bin/sleep 0.1; done`,
			"busctl":          `[ ! -e "$SWAYSOCK.nologind" ]`,
			"systemctl": `echo "$*" >>"$LOG"
case $* in *" stop "*) [ -z "$STUCK" ] || exec /bin/sleep 20 ;; esac`,
			"dbus-update-activation-environment": `echo "dbus-update $*" >>"$LOG"`,
		}),
		home: t.TempDir(),
	}
	for _, tool := range []string{"awk", "cat", "date", "dirname", "flock", "grep", "pgrep", "ps", "readlink", "rm", "sed", "sleep", "stat", "timeout", "tr"} {
		real, err := exec.LookPath(tool)
		if err != nil {
			t.Skip(err)
		}
		if err := os.Symlink(real, filepath.Join(h.path, tool)); err != nil {
			t.Fatal(err)
		}
	}
	// Not t.TempDir: a socket path has to stay under 108 characters.
	dir, err := os.MkdirTemp("", "sway")
	if err != nil {
		t.Fatal(err)
	}
	h.runtime = dir

	repo, err := filepath.Abs("..")
	if err != nil {
		t.Fatal(err)
	}
	config := filepath.Join(h.home, ".config", "sway", "config")
	if err := os.MkdirAll(filepath.Dir(config), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(filepath.Join(repo, "config", "sway", "config"), config); err != nil {
		t.Fatal(err)
	}
	t.Cleanup(func() {
		for _, name := range []string{"sway-autostart", "swayidle", "xdg-desktop-por"} {
			for _, pid := range processesWith(name, "XDG_RUNTIME_DIR="+dir) {
				syscall.Kill(pid, syscall.SIGKILL)
			}
		}
		os.RemoveAll(dir)
	})
	return h
}

// processesWith returns the processes called name that have env in their
// environment.
func processesWith(name, env string) []int {
	out, _ := exec.Command("pgrep", "-x", name).Output()
	var pids []int
	for _, field := range strings.Fields(string(out)) {
		environ, _ := os.ReadFile(filepath.Join("/proc", field, "environ"))
		if pid, err := strconv.Atoi(field); err == nil && slices.Contains(strings.Split(string(environ), "\x00"), env) {
			pids = append(pids, pid)
		}
	}
	return pids
}

// swaySession stands in for a compositor: the two sockets it listens on.
type swaySession struct {
	*swayHost
	t             *testing.T
	sock, display string
	listeners     []net.Listener
}

func (h *swayHost) compositor(t *testing.T, name, display string) *swaySession {
	t.Helper()
	s := &swaySession{swayHost: h, t: t, sock: filepath.Join(h.runtime, name+".sock"), display: display}
	for _, path := range []string{s.sock, filepath.Join(h.runtime, display)} {
		os.Remove(path)
		l, err := net.Listen("unix", path)
		if err != nil {
			t.Fatal(err)
		}
		l.(*net.UnixListener).SetUnlinkOnClose(false)
		s.listeners = append(s.listeners, l)
	}
	t.Cleanup(s.crash)
	return s
}

func (s *swaySession) env(extra ...string) []string {
	return append([]string{"PATH=" + s.path, "LOG=" + filepath.Join(s.path, "log"), "HOME=" + s.home,
		"XDG_RUNTIME_DIR=" + s.runtime, "SWAYSOCK=" + s.sock, "WAYLAND_DISPLAY=" + s.display}, extra...)
}

func (s *swaySession) run(command string, extra ...string) {
	s.t.Helper()
	cmd := exec.Command("/bin/sh", "-c", command)
	cmd.Env = s.env(extra...)
	if err := cmd.Run(); err != nil {
		s.t.Logf("%s: %v", command, err)
	}
}

// load runs the config's own line, as sway does at login and on a reload.
func (s *swaySession) load(extra ...string) {
	s.t.Helper()
	s.run(firstMatch(s.t, readRepoFile(s.t, "config", "sway", "config"), `(?m)^exec_always (sh -c .*sway-autostart.*)$`), extra...)
}

// crash closes the sockets and ends the programs that lose their connection.
func (s *swaySession) crash() {
	for _, l := range s.listeners {
		l.Close()
	}
	for _, pid := range s.lockers() {
		syscall.Kill(pid, syscall.SIGKILL)
	}
}

func (s *swaySession) lockers() []int {
	return processesWith("swayidle", "SWAYSOCK="+s.sock)
}

// locker waits for the session to have a swayidle and fails if it has two.
func (s *swaySession) locker() int {
	s.t.Helper()
	for deadline := time.Now().Add(10 * time.Second); time.Now().Before(deadline); time.Sleep(50 * time.Millisecond) {
		if len(s.lockers()) > 0 {
			break
		}
	}
	time.Sleep(300 * time.Millisecond)
	pids := s.lockers()
	if len(pids) != 1 {
		s.t.Fatalf("%d swayidle processes, want 1", len(pids))
	}
	return pids[0]
}

func (s *swaySession) ended() {
	s.t.Helper()
	for deadline := time.Now().Add(10 * time.Second); time.Now().Before(deadline); time.Sleep(50 * time.Millisecond) {
		if len(processesWith("sway-autostart", "SWAYSOCK="+s.sock)) == 0 {
			break
		}
	}
	if n := len(processesWith("sway-autostart", "SWAYSOCK="+s.sock)) + len(s.lockers()); n != 0 {
		s.t.Errorf("%d processes left after the compositor is gone", n)
	}
}

func TestSwayidleLastsAsLongAsTheSession(t *testing.T) {
	t.Parallel()
	s := newSwayHost(t).compositor(t, "a", "wayland-1")
	s.load()
	first := s.locker()

	fds, err := os.ReadDir(filepath.Join("/proc", strconv.Itoa(first), "fd"))
	if err != nil {
		t.Fatal(err)
	}
	for _, fd := range fds {
		if target, _ := os.Readlink(filepath.Join("/proc", strconv.Itoa(first), "fd", fd.Name())); strings.HasSuffix(target, ".idle") {
			t.Error("swayidle, and so swaylock, holds the session's lock file")
		}
	}

	for range 3 {
		s.load()
	}
	if got := s.locker(); got != first {
		t.Errorf("swayidle was %d, is %d after reloads", first, got)
	}

	syscall.Kill(first, syscall.SIGKILL)
	time.Sleep(200 * time.Millisecond)
	s.load()
	time.Sleep(2500 * time.Millisecond) // past the pause before a restart
	if got := s.locker(); got == first {
		t.Error("killed swayidle still listed")
	}

	killScript := func() {
		for _, pid := range processesWith("sway-autostart", "SWAYSOCK="+s.sock) {
			syscall.Kill(pid, syscall.SIGKILL)
		}
	}
	syscall.Kill(s.locker(), syscall.SIGKILL)
	time.Sleep(300 * time.Millisecond)
	killScript()
	s.load() // the killed script's pause must not hold the lock
	s.locker()

	noLogind := s.sock + ".nologind"
	if err := os.WriteFile(noLogind, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	syscall.Kill(s.locker(), syscall.SIGKILL)
	time.Sleep(3 * time.Second)
	if n := len(s.lockers()); n != 0 {
		t.Errorf("%d swayidle processes before logind is back, want 0", n)
	}
	killScript()
	s.load() // nor its wait for logind
	s.locker()
	os.Remove(noLogind)

	s.crash()
	s.ended()
	if left, _ := filepath.Glob(s.sock + "*.idle"); len(left) > 0 {
		t.Errorf("left behind: %v", left)
	}
}

func TestSessionsDoNotShareSwayidle(t *testing.T) {
	t.Parallel()
	h := newSwayHost(t)
	first, second := h.compositor(t, "a", "wayland-1"), h.compositor(t, "b", "wayland-2")
	first.load()
	kept := first.locker()
	second.load()
	second.locker()

	second.crash()
	second.ended()
	if got := first.locker(); got != kept {
		t.Errorf("first session's swayidle was %d, is %d after the second ended", kept, got)
	}
	syscall.Kill(kept, syscall.SIGKILL)
	time.Sleep(200 * time.Millisecond)
	first.locker()
}

// A crashed compositor's name in WAYLAND_DISPLAY goes to the next one, so an old
// session must not start swayidle again.
func TestCrashAndLoginAtOnce(t *testing.T) {
	t.Parallel()
	h := newSwayHost(t)
	var old []*swaySession
	for _, name := range []string{"a", "b", "c"} {
		s := h.compositor(t, name, "wayland-1")
		s.load()
		s.locker()
		s.crash()
		old = append(old, s)
	}
	last := h.compositor(t, "d", "wayland-1")
	last.load()
	last.locker()
	for _, s := range old {
		s.ended()
	}
	if n := len(processesWith("swayidle", "XDG_RUNTIME_DIR="+h.runtime)); n != 1 {
		t.Errorf("%d swayidle processes, want 1", n)
	}
}

// sway takes the last session's SWAYSOCK again when the name is free, but its
// WAYLAND_DISPLAY can differ.
func TestLoginAtOnceWithTheSameSocketName(t *testing.T) {
	t.Parallel()
	h := newSwayHost(t)
	old := h.compositor(t, "a", "wayland-2")
	old.load()
	old.locker()
	old.crash()

	s := h.compositor(t, "a", "wayland-1")
	s.load()
	time.Sleep(2500 * time.Millisecond) // past the old script's pause
	s.load()
	if pid := s.locker(); !slices.Contains(processesWith("swayidle", "WAYLAND_DISPLAY="+s.display), pid) {
		t.Error("swayidle runs on the last session's display")
	}
	if n := len(processesWith("sway-autostart", "XDG_RUNTIME_DIR="+h.runtime)); n != 1 {
		t.Errorf("%d sway-autostart processes, want 1", n)
	}
}

func TestSwayidleStartsWithoutFlock(t *testing.T) {
	t.Parallel()
	s := newSwayHost(t).compositor(t, "a", "wayland-1")
	if err := os.Remove(filepath.Join(s.path, "flock")); err != nil {
		t.Fatal(err)
	}
	s.load()
	first := s.locker()
	s.load()
	if got := s.locker(); got != first {
		t.Errorf("swayidle was %d, is %d after a reload", first, got)
	}
}

func TestSwayidleStartsWithoutASessionID(t *testing.T) {
	t.Parallel()
	s := newSwayHost(t).compositor(t, "a", "wayland-1")
	if err := os.Remove(filepath.Join(s.path, "awk")); err != nil {
		t.Fatal(err)
	}
	s.load()
	first := s.locker()
	s.load()
	if got := s.locker(); got != first {
		t.Errorf("swayidle was %d, is %d after a reload", first, got)
	}
	s.crash()
	s.ended()
}

func TestSwayidleOfAnEarlierSessionDoesNotCount(t *testing.T) {
	t.Parallel()
	h := newSwayHost(t)
	old := h.compositor(t, "a", "wayland-2")
	old.run("swayidle &")
	old.locker()
	time.Sleep(2100 * time.Millisecond)

	s := h.compositor(t, "a", "wayland-1")
	s.load()
	time.Sleep(time.Second)
	if n := len(s.lockers()); n != 2 {
		t.Errorf("%d swayidle processes, want the old one and a new one", n)
	}
}

func TestExistingSwayidleIsKept(t *testing.T) {
	t.Parallel()
	s := newSwayHost(t).compositor(t, "a", "wayland-1")
	s.run("swayidle &")
	kept := s.locker()
	s.load()
	time.Sleep(time.Second)
	if got := s.locker(); got != kept {
		t.Errorf("swayidle was %d, is %d", kept, got)
	}
}

func TestSessionStartOrder(t *testing.T) {
	t.Parallel()
	h := newSwayHost(t)
	s := h.compositor(t, "a", "wayland-1")
	log := filepath.Join(h.path, "log")
	const kill = "--user kill -s KILL xdg-desktop-portal.service xdg-desktop-portal-*.service"
	steps := []string{
		"--user import-environment DISPLAY WAYLAND_DISPLAY SWAYSOCK XDG_CURRENT_DESKTOP",
		"dbus-update --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP=sway",
		"--user stop xdg-desktop-portal.service xdg-desktop-portal-*.service",
		kill,
		"--user reset-failed waybar.service xdg-desktop-portal*",
		"--user reload-or-restart waybar.service",
	}
	check := func(name string, skip []string, env ...string) {
		t.Helper()
		os.Remove(log)
		s.load(env...)
		want := slices.DeleteFunc(slices.Clone(steps), func(step string) bool { return slices.Contains(skip, step) })
		if got := strings.Split(strings.TrimSpace(readLog(t, h.path)), "\n"); !slices.Equal(got, want) {
			t.Errorf("%s:\n%s\nwant:\n%s", name, strings.Join(got, "\n"), strings.Join(want, "\n"))
		}
	}

	s.run("xdg-desktop-por &", "SWAYSOCK="+filepath.Join(h.runtime, "gone.sock"))
	start := time.Now()
	check("login with a stuck portal", nil, "STUCK=1")
	if d := time.Since(start); d > 8*time.Second {
		t.Errorf("a stuck portal held waybar for %s", d)
	}
	if info, err := os.Stat(s.sock + ".started"); err != nil {
		t.Error(err)
	} else if d := info.ModTime().Sub(start); d > 2*time.Second {
		t.Errorf("a stuck portal held swayidle for %s", d)
	}
	check("login", []string{kill})

	// The user manager keeps SWAYSOCK, and sway takes the name if it is free.
	s.run("xdg-desktop-por &")
	time.Sleep(2100 * time.Millisecond)
	s.crash()
	s.ended()
	s = h.compositor(t, "a", "wayland-1")
	check("login with the last session's socket name", []string{kill})

	other := h.compositor(t, "b", "wayland-2")
	other.run("xdg-desktop-por &")
	time.Sleep(200 * time.Millisecond)
	check("a portal of a live session", steps[2:4])
}

func TestAutostartUsesTheConfiguredLock(t *testing.T) {
	lock := firstMatch(t, readRepoFile(t, "config", "sway", "config"), `(?m)^set \$lock\s+(.*)$`)
	if got := firstMatch(t, readRepoFile(t, "config", "sway", "sway-autostart"), `(?m)^lock='(.*)'$`); got != lock {
		t.Errorf("sway-autostart locks with %q, the config with %q", got, lock)
	}
}
