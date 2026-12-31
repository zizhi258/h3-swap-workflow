<#
.SYNOPSIS
  Pull latest edited skills from local ~/.gemini/config/skills back into this Git repo (excluding __pycache__ and sanitizing user paths).
.EXAMPLE
  .\scripts\sync-from-local.ps1
#>
param(
    [string]$SourceSkillsDir = "$env:USERPROFILE\.gemini\config\skills"
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SkillsDst = Join-Path $RepoRoot 'skills'
$SkillNames = @('minimax-h3-tela-swap', 'h3-ref-asset-prompts', 'dsh-operations')
$UserHomeEsc = [Regex]::Escape($env:USERPROFILE)
$UserHomeFwd = [Regex]::Escape(($env:USERPROFILE -replace '\\', '/'))

foreach ($name in $SkillNames) {
    $src = Join-Path $SourceSkillsDir $name
    $dst = Join-Path $SkillsDst $name
    if (-not (Test-Path $src)) {
        Write-Warning "Skipping missing skill: $src"
        continue
    }
    if (Test-Path $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
    Copy-Item -Path $src -Destination $dst -Recurse -Force

    # Clean __pycache__ and .pyc
    Get-ChildItem -Path $dst -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
    Get-ChildItem -Path $dst -Recurse -File -Include '*.pyc','*.pyo' | Remove-Item -Force -ErrorAction SilentlyContinue

    # Sanitize local user profile path to portable %USERPROFILE%
    Get-ChildItem -Path $dst -Recurse -File -Include '*.md','*.yml','*.yaml','*.py' | ForEach-Object {
        $raw = Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8
        $clean = $raw -replace $UserHomeEsc, '%USERPROFILE%' -replace $UserHomeFwd, '%USERPROFILE%'
        if ($clean -ne $raw) {
            [System.IO.File]::WriteAllText($_.FullName, $clean, (New-Object System.Text.UTF8Encoding($false)))
        }
    }
    Write-Host "[SYNCED] $name -> $dst" -ForegroundColor Green
}

Write-Host "`nDone! Run 'git status' and 'git diff' before committing." -ForegroundColor Cyan
