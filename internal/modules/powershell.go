package modules

import (
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"slices"

	"github.com/sresarehumantoo/dotfiles/v3/internal/core"
)

// PowershellModule sets up pwsh on Linux and macOS with the profile and Oh My
// Posh theme bootstrap/windows-setup.ps1 installs on Windows.
type PowershellModule struct{}

func (PowershellModule) Name() string { return "powershell" }

// ohMyPoshTag must equal $OhMyPoshTag in bootstrap/windows-setup.ps1: both
// platforms render the same theme, and Oh My Posh has dropped theme options
// between releases before.
const ohMyPoshTag = "v33.4.2"

// ohMyPoshSha256 are the release's checksums.txt entries, pinned rather than
// read from the API so a re-uploaded asset is refused. The first is the pinned
// release's; keep the older ones after it on a bump, because a copy that matches
// none of them is treated as the user's own.
var ohMyPoshSha256 = map[string][]string{
	"linux/amd64":  {"87817a0cdc77ebb8d037784bc13544966e4a3010dd4f18ebf0ebcb306e284aa2"},
	"linux/arm64":  {"0b7624ee34f11d616d8d0f03a3762518d379b14e89d2d34928281975eccbd0f2"},
	"darwin/amd64": {"fe17794faf9bcde2ac398281253ae01a58d48d677ce0900d8cdc23a23c8d43e7"},
	"darwin/arm64": {"821f476b1f81863cbb53eeab17a1aff682aaadcc7293c04b80bac0c0f922398c"},
}

// Links is the profile alone: pwsh does not resolve a linked $PROFILE, so
// profile.ps1 finds its sibling files through the link's target.
func (PowershellModule) Links() core.LinkSet {
	return core.LinkSet{
		{Src: core.ConfigPath("powershell", "profile.ps1"), Dst: core.XDGTarget("powershell", "Microsoft.PowerShell_profile.ps1")},
	}
}

func pwshInstalled() bool {
	_, err := exec.LookPath("pwsh")
	return err == nil
}

// AppInstalled reports whether this machine has pwsh; see appModule.
func (PowershellModule) AppInstalled() bool { return pwshInstalled() }

func ohMyPoshPath() string { return core.HomeTarget(".local", "bin", "oh-my-posh") }

// ownOhMyPosh reports whether path is a copy dfinstall installed. Oh My Posh's
// own installer writes to the same path.
func ownOhMyPosh(path string) bool {
	if fi, err := os.Lstat(path); err != nil || !fi.Mode().IsRegular() {
		return false
	}
	sum, err := core.FileHash(path)
	return err == nil && slices.Contains(ohMyPoshSha256[runtime.GOOS+"/"+runtime.GOARCH], sum)
}

func (m PowershellModule) Install(ctx context.Context) error {
	if !pwshInstalled() {
		core.Debug("pwsh not installed, skipping powershell")
		return nil
	}
	core.Info("Linking PowerShell profile...")
	if err := m.Links().Apply(); err != nil {
		return err
	}
	return ensureOhMyPosh(ctx)
}

func ensureOhMyPosh(ctx context.Context) error {
	dst := ohMyPoshPath()
	if err := core.CheckTarget(dst); err != nil {
		return err
	}
	if releaseCurrent(ctx, dst, ohMyPoshTag, "version") {
		core.Ok("Oh My Posh %s", ohMyPoshTag)
		return nil
	}
	if _, err := os.Lstat(dst); err == nil && !ownOhMyPosh(dst) {
		core.Warn("%s was not installed by dfinstall, keeping it; the theme is made for %s", dst, ohMyPoshTag)
		return nil
	}
	sums := ohMyPoshSha256[runtime.GOOS+"/"+runtime.GOARCH]
	if len(sums) == 0 {
		core.Warn("no pinned Oh My Posh build for %s/%s; pwsh keeps its default prompt", runtime.GOOS, runtime.GOARCH)
		return nil
	}
	if core.DryRun {
		core.Changed("would install Oh My Posh %s to %s", ohMyPoshTag, dst)
		return nil
	}

	name := "posh-" + runtime.GOOS + "-" + runtime.GOARCH
	asset := ghAsset{
		Name:   name,
		URL:    fmt.Sprintf("https://github.com/JanDeDobbeleer/oh-my-posh/releases/download/%s/%s", ohMyPoshTag, name),
		Digest: "sha256:" + sums[0],
	}
	tmp, err := os.MkdirTemp("", "oh-my-posh-*")
	if err != nil {
		return err
	}
	defer os.RemoveAll(tmp)
	download := filepath.Join(tmp, name)
	if err := downloadVerified(ctx, asset, download); err != nil {
		return err
	}
	if err := placeFile(download, dst, 0o755); err != nil {
		return err
	}
	core.Changed("installed Oh My Posh %s to %s", ohMyPoshTag, dst)
	return nil
}

func (m PowershellModule) Uninstall(ctx context.Context) error {
	if err := m.Links().Remove(); err != nil {
		return err
	}
	dst := ohMyPoshPath()
	if _, err := os.Lstat(dst); err != nil {
		return nil
	}
	if !ownOhMyPosh(dst) {
		core.Info("keeping %s: not installed by dfinstall", dst)
		return nil
	}
	if core.DryRun {
		core.Info("would remove %s", dst)
		return nil
	}
	if err := os.Remove(dst); err == nil {
		core.Changed("removed %s", dst)
	} else {
		core.Warn("could not remove %s: %v", dst, err)
	}
	return nil
}

// Status counts only the link, so it agrees with Links(); a missing Oh My
// Posh goes in Extra.
func (m PowershellModule) Status() core.ModuleStatus {
	if !pwshInstalled() {
		return core.ModuleStatus{Name: "powershell"}
	}
	s := m.Links().Status("powershell")
	if p := ohMyPoshPath(); p != "" {
		if _, err := os.Stat(p); err != nil {
			s.Extra = "oh-my-posh not installed"
		}
	}
	return s
}
