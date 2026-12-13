#Requires -Version 5.1

<#
.SYNOPSIS
    Set up the terminal side of these dotfiles on native Windows.

.DESCRIPTION
    Installs, for the current user and without admin rights:
    - IosevkaTerm Nerd Font (pinned release, sha256-verified) and the vendored
      MesloLGS NF fallback, as per-user fonts
    - Oh My Posh and eza (pinned releases, sha256-verified) into
      %LOCALAPPDATA%\dotfiles\bin, which the profile puts on PATH
    - a one-line PowerShell 7 profile that loads config\powershell\profile.ps1
      from this checkout, so a pull updates it
    - a Windows Terminal fragment with the color scheme and font for the
      PowerShell 7 profile

    Run it from a checkout of this repo. Re-running is safe: anything already
    in place is left alone. Packages (git, nvim, fzf, ...) are out of scope.

.PARAMETER Force
    Replace an existing PowerShell 7 profile that is not this repo's stub. The
    old file is kept beside it as Microsoft.PowerShell_profile.ps1.bak-<time>.
    Without -Force such a profile is left alone and reported.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\bootstrap\windows-setup.ps1
    pwsh -File .\bootstrap\windows-setup.ps1 -WhatIf
#>

[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'

$RepoRoot = Split-Path -Parent $PSScriptRoot

$NerdFontsTag = 'v3.4.0'
$IosevkaZip = @{
    Name   = 'IosevkaTerm.zip'
    Sha256 = 'd4010247459253898a160fc494c6671f523788f8562f23f599cf881b2e3ac241'
}
# Only the four canonical faces of the default (non-Mono, non-Propo) build;
# .claude/notes/fonts.md has why. Hashes are of the extracted files.
$IosevkaFaces = @(
    @{ File = 'IosevkaTermNerdFont-Regular.ttf'; Name = 'IosevkaTerm NF (TrueType)'; Sha256 = 'd5116846a175ef4a988f61241dd3572d6a9dd3e09d4d168c67954b10783a7880' }
    @{ File = 'IosevkaTermNerdFont-Bold.ttf'; Name = 'IosevkaTerm NF Bold (TrueType)'; Sha256 = 'c45c75bd4d882f1392bdaed15069faacac07219f5f5fcfd2766e5da592678102' }
    @{ File = 'IosevkaTermNerdFont-Italic.ttf'; Name = 'IosevkaTerm NF Italic (TrueType)'; Sha256 = 'ca1a17dec79796d8425550c98300707f189e839cf22c8ae8ad59a9c5344ce8e9' }
    @{ File = 'IosevkaTermNerdFont-BoldItalic.ttf'; Name = 'IosevkaTerm NF Bold Italic (TrueType)'; Sha256 = '28d0303c85fc382216070374a9ff3778774a868bf41085c15105562cb3dae7a8' }
)
$MesloFace = @{ File = 'MesloLGS NF Regular.ttf'; Name = 'MesloLGS NF Regular (TrueType)' }

$OhMyPoshTag = 'v33.4.2'
$OhMyPoshSha256 = @{
    AMD64 = '7b1b5ad40df59c2fe39eb87edb44b335f5d006634d521ad02d17886f585c4aa4'
    ARM64 = 'dab388f1832bae1d0eb3d0d67a609ffa12e6125bd847f464dc16c5e66eefa70b'
}

# eza ships only an x86_64 Windows build; Windows 11 on ARM runs it emulated.
$EzaTag = 'v0.23.5'
$EzaZip = @{
    Name   = 'eza.exe_x86_64-pc-windows-gnu.zip'
    Sha256 = 'c830638c844a5b89d39ba662b5549903a71fa539018e813880f5b8afa77bac2e'
}
$EzaExeSha256 = '913881562c22e4361ff787a338bc994aac9925ba6c329283a81d1cdd1314af98'

$UserFontDir = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
$UserFontKey = 'HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Fonts'
# config\powershell\profile.ps1 puts this same directory on PATH.
$BinDir = Join-Path $env:LOCALAPPDATA 'dotfiles\bin'
$FragmentDir = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows Terminal\Fragments\dotfiles'

function Write-Step([string]$State, [string]$What) {
    $color = @{ changed = 'Green'; ok = 'DarkGray'; skipped = 'Yellow' }[$State]
    Write-Host ('{0,-8} {1}' -f $State, $What) -ForegroundColor $color
}

function Test-Sha256([string]$Path, [string]$Sha256) {
    (Test-Path -LiteralPath $Path) -and (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -eq $Sha256
}

function Save-Verified([string]$Url, [string]$Sha256, [string]$OutFile) {
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $OutFile
    $actual = (Get-FileHash -LiteralPath $OutFile -Algorithm SHA256).Hash
    if ($actual -ne $Sha256) {
        throw "sha256 mismatch for ${Url}: expected $Sha256, got $actual"
    }
}

function New-TempDir {
    $dir = Join-Path ([IO.Path]::GetTempPath()) ('dotfiles-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $dir | Out-Null
    $dir
}

function Register-UserFont {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param([string]$Source, [string]$File, [string]$Name)

    $target = Join-Path $UserFontDir $File
    $sourceHash = (Get-FileHash -LiteralPath $Source -Algorithm SHA256).Hash
    $registered = (Get-ItemProperty -Path $UserFontKey -Name $Name -ErrorAction Ignore).$Name
    if ((Test-Sha256 $target $sourceHash) -and $registered -eq $target) {
        Write-Step ok "font $File"
        return $false
    }
    if (-not $PSCmdlet.ShouldProcess($target, "install font $File")) { return $false }

    New-Item -ItemType Directory -Force -Path $UserFontDir | Out-Null
    Copy-Item -LiteralPath $Source -Destination $target -Force
    if (-not (Test-Path $UserFontKey)) { New-Item -Path $UserFontKey -Force | Out-Null }
    New-ItemProperty -Path $UserFontKey -Name $Name -Value $target -PropertyType String -Force | Out-Null
    Write-Step changed "font $File"
    $true
}

function Install-Fonts {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    $changed = $false
    $meslo = Join-Path $RepoRoot (Join-Path 'config\fonts' $MesloFace.File)
    if (Register-UserFont -Source $meslo -File $MesloFace.File -Name $MesloFace.Name) { $changed = $true }

    $current = @($IosevkaFaces | Where-Object {
            (Test-Sha256 (Join-Path $UserFontDir $_.File) $_.Sha256) -and
            (Get-ItemProperty -Path $UserFontKey -Name $_.Name -ErrorAction Ignore).($_.Name) -eq (Join-Path $UserFontDir $_.File)
        })
    if ($current.Count -eq $IosevkaFaces.Count) {
        Write-Step ok "IosevkaTerm Nerd Font $NerdFontsTag"
        return $changed
    }
    if (-not $PSCmdlet.ShouldProcess($UserFontDir, "install IosevkaTerm Nerd Font $NerdFontsTag")) { return $changed }

    $tmp = New-TempDir
    try {
        $zip = Join-Path $tmp $IosevkaZip.Name
        Save-Verified "https://github.com/ryanoasis/nerd-fonts/releases/download/$NerdFontsTag/$($IosevkaZip.Name)" $IosevkaZip.Sha256 $zip

        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            foreach ($face in $IosevkaFaces) {
                $entry = $archive.GetEntry($face.File)
                if (-not $entry) { throw "$($face.File) is not in $($IosevkaZip.Name)" }
                $out = Join-Path $tmp $face.File
                [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $out)
                if (-not (Test-Sha256 $out $face.Sha256)) { throw "sha256 mismatch for $($face.File)" }
            }
        } finally {
            $archive.Dispose()
        }
        foreach ($face in $IosevkaFaces) {
            Register-UserFont -Source (Join-Path $tmp $face.File) -File $face.File -Name $face.Name -Confirm:$false | Out-Null
        }
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force
    }
    $true
}

function Install-OhMyPosh {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    $arch = $env:PROCESSOR_ARCHITECTURE
    $sha = $OhMyPoshSha256[$arch]
    if (-not $sha) { throw "no pinned Oh My Posh build for $arch" }
    $exe = Join-Path $BinDir 'oh-my-posh.exe'
    if (Test-Sha256 $exe $sha) {
        Write-Step ok "Oh My Posh $OhMyPoshTag"
        return
    }
    if (-not $PSCmdlet.ShouldProcess($exe, "install Oh My Posh $OhMyPoshTag")) { return }

    $tmp = New-TempDir
    try {
        $download = Join-Path $tmp 'oh-my-posh.exe'
        $asset = 'posh-windows-' + $arch.ToLowerInvariant() + '.exe'
        Save-Verified "https://github.com/JanDeDobbeleer/oh-my-posh/releases/download/$OhMyPoshTag/$asset" $sha $download
        New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
        Move-Item -LiteralPath $download -Destination $exe -Force
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force
    }
    Write-Step changed "Oh My Posh $OhMyPoshTag"
}

function Install-Eza {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    $exe = Join-Path $BinDir 'eza.exe'
    if (Test-Sha256 $exe $EzaExeSha256) {
        Write-Step ok "eza $EzaTag"
        return
    }
    if (-not $PSCmdlet.ShouldProcess($exe, "install eza $EzaTag")) { return }

    $tmp = New-TempDir
    try {
        $zip = Join-Path $tmp $EzaZip.Name
        Save-Verified "https://github.com/eza-community/eza/releases/download/$EzaTag/$($EzaZip.Name)" $EzaZip.Sha256 $zip

        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $archive = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            $entry = $archive.GetEntry('eza.exe')
            if (-not $entry) { throw "eza.exe is not in $($EzaZip.Name)" }
            $out = Join-Path $tmp 'eza.exe'
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $out)
        } finally {
            $archive.Dispose()
        }
        if (-not (Test-Sha256 $out $EzaExeSha256)) { throw 'sha256 mismatch for eza.exe' }
        New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
        Move-Item -LiteralPath $out -Destination $exe -Force
    } finally {
        Remove-Item -LiteralPath $tmp -Recurse -Force
    }
    Write-Step changed "eza $EzaTag"
}

function Install-ProfileStub {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    # PowerShell 7 reads Documents\PowerShell; Windows PowerShell 5.1 reads
    # Documents\WindowsPowerShell and is deliberately left alone. MyDocuments
    # follows a OneDrive redirect, where $HOME\Documents would not.
    $documents = [Environment]::GetFolderPath('MyDocuments')
    $profilePath = Join-Path $documents 'PowerShell\Microsoft.PowerShell_profile.ps1'
    $repoProfile = Join-Path $RepoRoot 'config\powershell\profile.ps1'
    $stub = ". '" + $repoProfile.Replace("'", "''") + "'"

    if (Test-Path -LiteralPath $profilePath) {
        $existing = [IO.File]::ReadAllText($profilePath).Trim()
        if ($existing -eq $stub) {
            Write-Step ok "profile $profilePath"
            return
        }
        if (-not $Force) {
            Write-Step skipped "profile $profilePath has other content; move it to profile.local.ps1 beside it, or re-run with -Force"
            return
        }
    }
    if (-not $PSCmdlet.ShouldProcess($profilePath, 'write the profile stub')) { return }

    if (Test-Path -LiteralPath $profilePath) {
        $backup = $profilePath + '.bak-' + (Get-Date -Format 'yyyyMMddHHmmss')
        Move-Item -LiteralPath $profilePath -Destination $backup
        Write-Step changed "kept the old profile as $backup"
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $profilePath) | Out-Null
    [IO.File]::WriteAllText($profilePath, $stub + "`r`n")
    Write-Step changed "profile $profilePath"
}

function Install-TerminalFragment {
    [CmdletBinding(SupportsShouldProcess = $true)]
    param()

    $source = Join-Path $RepoRoot 'config\windows-terminal\dotfiles.json'
    $target = Join-Path $FragmentDir 'dotfiles.json'
    if (Test-Sha256 $target (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash) {
        Write-Step ok "Windows Terminal fragment"
        return
    }
    if (-not $PSCmdlet.ShouldProcess($target, 'install the Windows Terminal fragment')) { return }

    New-Item -ItemType Directory -Force -Path $FragmentDir | Out-Null
    Copy-Item -LiteralPath $source -Destination $target -Force
    Write-Step changed "Windows Terminal fragment"
}

function Main {
    if ($PSVersionTable.PSEdition -eq 'Core' -and -not $IsWindows) {
        throw 'windows-setup.ps1 is for Windows; Linux and macOS use dfinstall'
    }
    if (-not (Test-Path (Join-Path $RepoRoot 'config\powershell\profile.ps1'))) {
        throw "$RepoRoot is not a dotfiles checkout; run this script from inside one"
    }

    $fontsChanged = Install-Fonts
    Install-OhMyPosh
    Install-Eza
    Install-ProfileStub
    Install-TerminalFragment

    if (-not (Get-Command pwsh -ErrorAction Ignore)) {
        Write-Step skipped 'PowerShell 7 (pwsh) is not on PATH; the profile only loads there'
    }
    if ($fontsChanged) {
        Write-Host 'Close every Windows Terminal window so it picks up the new fonts.'
    }
}

# Dot-sourcing defines the functions without running anything, so a single
# step can be exercised on its own.
if ($MyInvocation.InvocationName -ne '.') { Main }
