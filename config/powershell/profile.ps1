# Loaded by the one-line stub bootstrap/windows-setup.ps1 writes to $PROFILE.

# pwsh imports PSReadLine only for an interactive console, so its absence means
# -Command, -File, a redirected stdin or ssh with a command: none of this applies.
if (-not (Get-Module PSReadLine)) { return }

# Oh My Posh and eza, from bootstrap/windows-setup.ps1.
$env:PATH = (Join-Path $env:LOCALAPPDATA dotfiles bin) + [IO.Path]::PathSeparator + $env:PATH

. (Join-Path $PSScriptRoot 'readline.ps1')
. (Join-Path $PSScriptRoot 'aliases.ps1')
. (Join-Path $PSScriptRoot 'prompt.ps1')

$localProfile = Join-Path (Split-Path $PROFILE) 'profile.local.ps1'
if (Test-Path $localProfile) { . $localProfile }
Remove-Variable localProfile
