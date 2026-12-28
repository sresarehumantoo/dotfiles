package tests

import (
	"os"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"testing"
)

// sway looks up switch bindings in the current mode only, so a mode without the
// lid binding leaves the session unlocked when the lid closes.
func TestEverySwayModeLocksOnLidClose(t *testing.T) {
	b, err := os.ReadFile(filepath.Join("..", "config", "sway", "config"))
	if err != nil {
		t.Fatal(err)
	}
	config := string(b)

	lid := regexp.MustCompile(`(?m)^bindswitch .*lid:on .*$`).FindString(config)
	if lid == "" {
		t.Fatal("no lid binding in the default mode")
	}
	modes := regexp.MustCompile(`(?ms)^mode "([^"]+)" \{\n(.*?)^\}`).FindAllStringSubmatch(config, -1)
	if len(modes) == 0 {
		t.Fatal("no mode blocks found")
	}
	for _, m := range modes {
		t.Run(m[1], func(t *testing.T) {
			var lines []string
			for _, l := range strings.Split(m[2], "\n") {
				lines = append(lines, strings.TrimSpace(l))
			}
			if !slices.Contains(lines, lid) {
				t.Errorf("mode %q does not have %q", m[1], lid)
			}
		})
	}
}
