<#
.SYNOPSIS
  Install or update all 3 H3 workflow skills from this repository to local Agent skill directories.
.EXAMPLE
  .\scripts\install-skills.ps1
  .\scripts\install-skills.ps1 -Targets @("$env:USERPROFILE\.gemini\config\skills", "$env:USERPROFILE\.dsh\skills")
#>
param(
    [string[]]$Targets = @(
        "$env:USERPROFILE\.gemini\config\skills",
        "$env:USERPROFILE\.dsh\skills"
    )
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SkillsSrc = Join-Path $RepoRoot 'skills'
$SkillNames = @('minimax-h3-tela-swap', 'h3-ref-asset-prompts', 'dsh-operations')

foreach ($target in $Targets) {
    if (-not (Test-Path $target)) {
        New-Item -ItemType Directory -Force -Path $target | Out-Null
    }
    foreach ($name in $SkillNames) {
        $src = Join-Path $SkillsSrc $name
        $dst = Join-Path $target $name
        if (Test-Path $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }
        Copy-Item -Path $src -Destination $dst -Recurse -Force
        Write-Host "[OK] Installed $name -> $dst" -ForegroundColor Green
    }
}
Write-Host "`nAll 3 skills installed and synced!" -ForegroundColor Cyan
