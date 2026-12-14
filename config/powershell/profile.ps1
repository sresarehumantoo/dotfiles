# Loaded by the one-line stub bootstrap/windows-setup.ps1 writes to $PROFILE.

# Only for a console someone types at. pwsh skips PSReadLine for -Command, -File
# and ssh with a command, but loads it for piped stdin (echo x | pwsh), where
# the prompt and cursor escapes would land in the output.
if (-not (Get-Module PSReadLine) -or [Console]::IsInputRedirected) { return }

# Oh My Posh and eza, from bootstrap/windows-setup.ps1.
$env:PATH = (Join-Path $env:LOCALAPPDATA dotfiles bin) + [IO.Path]::PathSeparator + $env:PATH

. (Join-Path $PSScriptRoot 'readline.ps1')
. (Join-Path $PSScriptRoot 'aliases.ps1')
. (Join-Path $PSScriptRoot 'prompt.ps1')

$localProfile = Join-Path (Split-Path $PROFILE) 'profile.local.ps1'
if (Test-Path $localProfile) { . $localProfile }
Remove-Variable localProfile
