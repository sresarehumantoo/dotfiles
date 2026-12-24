if (Get-Command oh-my-posh -CommandType Application -ErrorAction Ignore) {
    # Keep the right prompt off the last column, as zsh does for p10k's, so the
    # terminal never wraps the line.
    $env:POSH_MAX_COLUMNS_LESS = 1
    oh-my-posh init pwsh --config (Join-Path $PSScriptRoot prompt.omp.json) | Invoke-Expression
} else {
    $fix = if ($IsWindows) { 'bootstrap/windows-setup.ps1' } else { 'dfinstall install powershell' }
    Write-Host "Oh My Posh is not installed; run $fix" -ForegroundColor Yellow
    Remove-Variable fix
}
