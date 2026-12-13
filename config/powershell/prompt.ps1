$omp = Join-Path $env:LOCALAPPDATA dotfiles bin oh-my-posh.exe
if (Test-Path $omp) {
    & $omp init pwsh --config (Join-Path $PSScriptRoot prompt.omp.json) | Invoke-Expression
} else {
    Write-Host "Oh My Posh is not installed at $omp; run bootstrap/windows-setup.ps1" -ForegroundColor Yellow
}
Remove-Variable omp
