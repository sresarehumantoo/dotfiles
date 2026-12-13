if (Get-Command oh-my-posh -CommandType Application -ErrorAction Ignore) {
    oh-my-posh init pwsh --config (Join-Path $PSScriptRoot prompt.omp.json) | Invoke-Expression
} else {
    Write-Host 'Oh My Posh is not installed; run bootstrap/windows-setup.ps1' -ForegroundColor Yellow
}
