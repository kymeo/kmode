#Requires -Version 7
<#
.SYNOPSIS
  kmode v5 发版/提测 git 补丁核对脚本（输出 ASCII JSON）。
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = '.',
    [string]$Base = '',
    [string]$PrevRef = '',
    [switch]$Fetch
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
Push-Location -LiteralPath $root
try {
    if ($Fetch) {
        & git fetch --prune 2>$null
    }

    if (-not $Base) {
        $cfgPath = Join-Path $root '.k\config.json'
        if (Test-Path -LiteralPath $cfgPath) {
            try {
                $cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($cfg.PSObject.Properties['base_branch'] -and $cfg.base_branch) { $Base = [string]$cfg.base_branch }
                elseif ($cfg.PSObject.Properties['base'] -and $cfg.base) { $Base = [string]$cfg.base }
            } catch {}
        }
        if (-not $Base) { $Base = 'origin/main' }
    }

    $null = & git rev-parse --verify $Base 2>$null
    if ($LASTEXITCODE -ne 0) {
        throw "Invalid base ref: '$Base' does not exist in $root."
    }

    $branch = (& git branch --show-current)
    $headSha = (& git rev-parse --short HEAD)
    $dirty = @(& git -c core.quotepath=false status --porcelain)
    $cherry = @(& git cherry -v $Base HEAD)
    if ($LASTEXITCODE -ne 0) { throw "git cherry failed for base '$Base'." }
    $merges = @(& git log --merges --oneline "${Base}..HEAD")
    $stat = @(& git diff --stat "${Base}...HEAD")
    $rangeDiff = @()
    if ($PrevRef) {
        $rangeDiff = @(& git range-diff "${Base}..${PrevRef}" "${Base}..HEAD")
    }

    $res = [ordered]@{
        branch       = [string]$branch
        head_sha     = [string]$headSha
        base         = $Base
        dirty_files  = @($dirty)
        cherry_count = $cherry.Count
        cherry       = @($cherry)
        merge_commits = @($merges)
        diff_stat    = @($stat)
        range_diff   = @($rangeDiff)
    }
    $res | ConvertTo-Json -Depth 4
} finally {
    Pop-Location
}
