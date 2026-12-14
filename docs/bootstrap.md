# Bootstrapping a Fresh Machine

The bootstrap scripts take a machine with nothing on it to a full `dfinstall install all`. They install what dfinstall itself needs first (a distro, Homebrew, Ghostty), then dfinstall from its package channel, then run it.

- [WSL from PowerShell](#wsl-from-powershell)
- [Native Windows](#native-windows)
- [macOS](#macos)
  - [Which Homebrew](#which-homebrew)
  - [Company-managed Macs](#company-managed-macs)
  - [TLS-inspecting proxies](#tls-inspecting-proxies)

## WSL from PowerShell

`bootstrap/wsl-bootstrap.ps1` sets up a WSL Debian distro from nothing: it creates a user, installs packages, builds Neovim, installs Ghostty, installs dfinstall from its apt repository, and runs the full dotfiles install with the configs the package ships. No clone is made inside the distro unless asked for.

```powershell
git clone https://github.com/sresarehumantoo/dotfiles
cd dotfiles
powershell -ExecutionPolicy Bypass -File .\bootstrap\wsl-bootstrap.ps1
```

Windows refuses to run scripts by default (execution policy `Restricted`), so a plain `.\bootstrap\wsl-bootstrap.ps1` fails before doing anything. `-ExecutionPolicy Bypass` applies to that one PowerShell process and changes no setting on the machine.

The wizard prompts for a distro and a username. These flags skip the prompts or trim the scope:

| Flag | Effect |
|------|--------|
| `-Distro Debian -Username <name>` | Skip the prompts |
| `-SkipNeovim` | Skip the Neovim build |
| `-SkipGhostty` | Skip the Ghostty install |
| `-SkipDotfiles` | Core tools only |
| `-Branch <name>` | Use another branch, building dfinstall from source |
| `-Clone` | Keep the dotfiles in a git clone at `~/dotfiles`, copied from the repo the script runs from |
| `-FromSource` | Build dfinstall from a clone even on `main` (implies `-Clone`) |
| `-CorpCert <path>` | Install a corporate root CA (PEM or DER) into the distro's trust store before any network step, for a TLS-inspecting network |
| `-PreHook <path>` | Run a script inside the distro after root setup, before Neovim and Ghostty (proxy or repository setup, say) |
| `-PostHook <path>` | Run a script inside the distro as the last step |

The flags combine: `-SkipDotfiles -SkipNeovim -SkipGhostty` is the bare minimum.

The released dfinstall is used only on `main`, which releases are cut from. Another branch's configs may need code no release has yet, so on any other branch (or with `-FromSource`) the bootstrap copies the clone into the distro and builds dfinstall from it with Go. It does the same when the apt repository cannot be reached. Set `DFINSTALL_APT_URL` in the distro to install from a mirror of the repository instead.

## Native Windows

`bootstrap/windows-setup.ps1` sets up the terminal on Windows itself, for PowerShell 7 in Windows Terminal. dfinstall does not run on Windows, so this script is the whole install. Everything goes into the current user's profile and nothing needs admin rights:

| What | Where |
|------|-------|
| IosevkaTerm Nerd Font (pinned release, sha256-verified, the same four faces as Linux) and the vendored MesloLGS NF | `%LOCALAPPDATA%\Microsoft\Windows\Fonts`, registered under `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts` |
| Oh My Posh and eza (pinned releases, sha256-verified) | `%LOCALAPPDATA%\dotfiles\bin`, which the profile puts on PATH |
| A one-line profile that dot-sources `config\powershell\profile.ps1` from the checkout | `Documents\PowerShell\Microsoft.PowerShell_profile.ps1` |
| A fragment that gives the PowerShell 7 profile the color scheme, font and opacity | `%LOCALAPPDATA%\Microsoft\Windows Terminal\Fragments\dotfiles\dotfiles.json` |

```powershell
git clone https://github.com/sresarehumantoo/dotfiles
cd dotfiles
powershell -ExecutionPolicy Bypass -File .\bootstrap\windows-setup.ps1
```

Without git, a zip of the repository works too, but unblock it after extracting if a browser downloaded it. Windows marks browser downloads as coming from the internet, and PowerShell 7's default execution policy (RemoteSigned) then refuses to load the unsigned profile from that folder, so every new shell starts with an error. `Get-ChildItem -Recurse .\dotfiles | Unblock-File` clears the mark. A git clone is never marked.

`-WhatIf` shows what would change and changes nothing. Re-running is safe: anything already in place is reported as `ok` and left alone. After fonts are installed, close every Windows Terminal window; a running Terminal does not see new fonts.

Windows Terminal opens Windows PowerShell 5.1 by default, and a fragment cannot change that. Set it once by hand: in Terminal's Settings, under Startup, pick PowerShell (not Windows PowerShell) as the Default profile and save. Until then none of this shows unless you open a PowerShell tab from the new-tab menu. PowerShell 7 itself is not installed by the script (`winget install Microsoft.PowerShell` installs it).

An existing PowerShell 7 profile is not overwritten. Move its contents to `profile.local.ps1` in the same directory, which the dotfiles profile loads last (the counterpart of `~/.zshrc.local`), then re-run; or pass `-Force`, which keeps the old file beside it as `Microsoft.PowerShell_profile.ps1.bak-<time>`. Windows PowerShell 5.1 has its own profile and is not touched.

Because the profile is loaded from the checkout, `git pull` updates it. If the checkout moves, re-run the script from its new place, which points the stub there. The fragment is a copy (Windows Terminal rewrites `settings.json` itself, and symlinks need Developer Mode), so after a pull that changes it, or one that bumps a pinned version, re-run the script.

What the profile carries over from zsh:

| zsh | PowerShell |
|-----|------------|
| Powerlevel10k | Oh My Posh with `config\powershell\prompt.omp.json`: the same one-line layout, icons, colors and git states, plus user@host when elevated or over SSH. p10k's tool-specific right-side segments (Python environments, cloud and Kubernetes contexts) are not ported. It is a port of `config/shell/p10k.zsh`, so a change to one belongs in the other |
| zsh-autosuggestions, syntax highlighting | PSReadLine's inline history predictions and its own coloring |
| `set -o vi`, `^A`/`^E`, block cursor per mode | PSReadLine vi mode with the same bindings and cursor shapes |
| `HIST_IGNORE_ALL_DUPS`, unbounded history | `HistoryNoDuplicates`; PSReadLine caps history at 32767 entries |
| `..`, `...`, `q`, `vim` | The same names |
| `ll`, `la` with eza's file icons | The same, through eza. It prints text, so pipe `Get-ChildItem` (`ls`, `dir`) when you want objects |
| oh-my-zsh git aliases (`gst`, `gco`, `gd`, ...) | The same names, except `gc`, `gcb`, `gl` and `gp`: those stay PowerShell's built-in aliases (`Get-Content`, `Get-Clipboard`, `Get-Location`, `Get-ItemProperty`), which scripts rely on |

The profile returns straight away unless someone is typing at the console, so `pwsh -Command`, scripts, ssh commands and piped input (`... | pwsh`) are unaffected.

To remove it all, delete the four locations in the table, and the font values under the registry key.

## macOS

`bootstrap/macos-setup.sh` installs the Xcode Command Line Tools, Homebrew and Ghostty, then dfinstall from the Homebrew tap. It runs `dfinstall init`, which uses the configs the formula ships (no clone, no git), and `dfinstall install all`.

```bash
curl -fsSL https://raw.githubusercontent.com/sresarehumantoo/dotfiles/main/bootstrap/macos-setup.sh | bash
```

Run from an existing clone (`./bootstrap/macos-setup.sh`), it uses that clone instead. `--clone` clones to `~/dotfiles`.

| Flag or variable | Effect |
|------------------|--------|
| `--skip-ghostty`, `--skip-dotfiles` | Trim the scope |
| `--clone`, `--dir <path>` | Keep the dotfiles in a git clone (`~/dotfiles`, or the path given) |
| `--from-source` | Clone, install Go and build dfinstall from the clone (`make install`) |
| `--brew-prefix <path>` | Install a separate Homebrew this account owns ([below](#which-homebrew)) |
| `--yes` | Answer every prompt |
| `DFINSTALL_TAP_URL` | Clone the tap from a mirror |
| `HOMEBREW_ARTIFACT_DOMAIN` | Homebrew's own setting, to mirror the downloads |

On a branch other than `main`, or when the tap cannot be reached, it clones and builds from source as `--from-source` does.

The bootstrap shows its plan and asks before every step that changes the machine. Declining stops there with nothing further changed, and re-running picks up where it left off. Linux-only modules (konsole, sway, wsl, vmguest, windev) skip themselves on macOS.

When Ghostty's download site is blocked, so `brew install --cask ghostty` fails, the bootstrap offers Ghostty's nightly build from GitHub instead (GitHub carries no stable release of it), checked against GitHub's sha256.

### Which Homebrew

The Homebrew to use is discovered, not assumed. The bootstrap takes the first one this account can write to, checking in order:

1. one recorded by an earlier run,
2. the `brew` on `PATH`,
3. `/opt/homebrew`, `/usr/local` and `~/homebrew`.

It records the choice in `~/.config/dfinstall/brew-prefix`, which `~/.profile` and dfinstall read first, so a read-only Homebrew (an IT-owned `/opt/homebrew`, say) never shadows yours. With none usable it offers Homebrew's official installer at its default prefix. If that cannot finish, it stops and lists the options rather than picking a path for you.

`--brew-prefix <path>` installs a separate Homebrew. The prefix length matters:

- **13 characters or fewer** (as long as `/opt/homebrew`): installed through the official installer, and every prebuilt bottle works.
- **Longer**, like `~/homebrew`: installed from Homebrew's release tarball. Bottles that are not relocatable (coreutils, gawk, make, bash, node, neovim, wget, openssl and a few more) compile from source on first install.

### Company-managed Macs

Nothing past the bootstrap needs admin. The bootstrap checks up front and reports what it found: whether the account is an admin, which Homebrew is usable, and whether Santa is in Lockdown mode, which blocks an unsigned `dfinstall`.

- Apps go to `~/Applications` when `/Applications` is not writable, including casks installed by hand (through `HOMEBREW_CASK_OPTS`).
- `install all` creates no login items. Only `install sketchybar`, `install alttab`, `install mackeys` and AeroSpace's own setting do.
- Rust comes from Homebrew's rustup rather than `curl | sh`.
- An SSH agent that is already running is kept.

The bootstrap ends by saving `dfinstall doctor` output to `~/Library/Logs/`. Doctor reports admin status, Homebrew ownership, the app folder, MDM enrollment, Santa, TLS trust and Gatekeeper; run `dfinstall doctor` again any time to see the same.

### TLS-inspecting proxies

The bootstrap detects interception by who issued the certificates a few hosts present: if none chains to Apple's public roots, something re-signed them. It then points every tool at a bundle of Apple's public roots plus the System keychain's certificates, through `~/.config/dfinstall/ca.sh`, which `~/.profile` sources.

On current macOS most tools already trust the keychain, which is where MDM installs the proxy's root. Measured on macOS 26, Apple's curl, git and Python, Homebrew, pip and Go all do. Node and npm carry their own CA list, and they are what the bundle fixes. `SSL_CERT_FILE` is left alone, because setting it would turn off Go's keychain verification.

After the proxy's root CA changes, re-run the bootstrap with `--skip-ghostty --skip-dotfiles`. `dfinstall doctor` flags a bundle that is missing a keychain certificate.

On an older macOS whose `curl` does not trust the keychain, the very first download can fail with a certificate error. Fetch the script with the keychain's certificates instead:

```bash
security find-certificate -a -p /System/Library/Keychains/SystemRootCertificates.keychain /Library/Keychains/System.keychain > /tmp/ca.pem
curl --cacert /tmp/ca.pem -fsSL https://raw.githubusercontent.com/sresarehumantoo/dotfiles/main/bootstrap/macos-setup.sh | bash
```
