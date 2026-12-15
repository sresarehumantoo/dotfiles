# Loaded by the one-line stub bootstrap/windows-setup.ps1 writes to $PROFILE on
# Windows, and linked in as $PROFILE by dfinstall's powershell module elsewhere.

# Only for a console someone types at. pwsh skips PSReadLine for -Command, -File
# and ssh with a command, but loads it for piped stdin (echo x | pwsh), where
# the prompt and cursor escapes would land in the output.
if (-not (Get-Module PSReadLine) -or [Console]::IsInputRedirected) { return }

# Oh My Posh, from bootstrap/windows-setup.ps1 on Windows and dfinstall
# elsewhere. A macOS GUI terminal starts pwsh with only /usr/bin:/bin on PATH.
$bin = if ($IsWindows) { Join-Path $env:LOCALAPPDATA dotfiles bin } else { Join-Path $HOME .local bin }
$env:PATH = $bin + [IO.Path]::PathSeparator + $env:PATH

# dfinstall links this file in as $PROFILE, and pwsh does not resolve the link.
$here = Split-Path (Get-Item -LiteralPath $PSCommandPath).ResolvedTarget
. (Join-Path $here 'readline.ps1')
. (Join-Path $here 'aliases.ps1')
. (Join-Path $here 'prompt.ps1')
Remove-Variable bin, here

$localProfile = Join-Path (Split-Path $PROFILE) 'profile.local.ps1'
if (Test-Path $localProfile) { . $localProfile }
Remove-Variable localProfile
