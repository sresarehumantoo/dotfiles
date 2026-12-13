if (Get-Command oh-my-posh -CommandType Application -ErrorAction Ignore) {
    # Keep the right prompt off the last column, as zsh does for p10k's, so the
    # terminal never wraps the line.
    $env:POSH_MAX_COLUMNS_LESS = 1
    oh-my-posh init pwsh --config (Join-Path $PSScriptRoot prompt.omp.json) | Invoke-Expression
} else {
    Write-Host 'Oh My Posh is not installed; run bootstrap/windows-setup.ps1' -ForegroundColor Yellow
}
