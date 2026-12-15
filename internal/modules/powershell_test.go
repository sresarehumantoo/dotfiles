package modules

import (
	"os"
	"regexp"
	"testing"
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
