#Requires -Version 7
<#
.SYNOPSIS
  一次性将旧 .agent/ 目录干净迁移为 kmode v5 的 .k/ 目录，先备份至 %TEMP%，再更新 .git/info/exclude，绝不共存。
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [Parameter(Mandatory = $true)]
    [string]$ProjectRoot,
    [string]$BackupRoot = (Join-Path $env:TEMP 'kmode-migration-backup'),
    [switch]$KeepOldAgent
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$oldDir = Join-Path $root '.agent'
$newDir = Join-Path $root '.k'
$dryRun = [bool]$WhatIfPreference

if (-not (Test-Path -LiteralPath $oldDir)) {
    [ordered]@{ project = $root; status = 'no_old_agent'; migrated = 0 } | ConvertTo-Json
    exit 0
}

$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$leaf = (Split-Path -Leaf $root) -replace '[^a-zA-Z0-9_-]', '_'
$parentLeaf = (Split-Path -Leaf (Split-Path -Parent $root)) -replace '[^a-zA-Z0-9_-]', '_'
$backupDir = Join-Path $BackupRoot "${parentLeaf}_${leaf}_$ts"

$migrated = @()
if (-not $dryRun) {
    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    Copy-Item -LiteralPath $oldDir -Destination (Join-Path $backupDir '.agent') -Recurse -Force
    New-Item -ItemType Directory -Path $newDir -Force | Out-Null
    foreach ($sub in @('active', 'archive', 'lore', 'templates')) {
        New-Item -ItemType Directory -Path (Join-Path $newDir $sub) -Force | Out-Null
    }
}

# 1. config.json 升级
$oldCfgPath = Join-Path $oldDir 'config.json'
$newCfgPath = Join-Path $newDir 'config.json'
$repoRoot = Split-Path -Parent $PSScriptRoot
$schemaCfg = Get-Content -LiteralPath (Join-Path $repoRoot 'defaults\config.schema.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if (Test-Path -LiteralPath $oldCfgPath) {
    $oldCfg = Get-Content -LiteralPath $oldCfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($oldCfg.PSObject.Properties['base'] -and $oldCfg.base) { $schemaCfg.base_branch = [string]$oldCfg.base }
    if ($oldCfg.PSObject.Properties['base_branch'] -and $oldCfg.base_branch) { $schemaCfg.base_branch = [string]$oldCfg.base_branch }
    if ($oldCfg.PSObject.Properties['test_cmd'] -and $oldCfg.test_cmd) {
        $schemaCfg.test_cmd = ([string]$oldCfg.test_cmd) -replace '\.agent([/\\])', '.k$1'
        $schemaCfg.unit_test_cmd = $schemaCfg.test_cmd
    }
    if ($oldCfg.PSObject.Properties['quality_gate_cmd'] -and $oldCfg.quality_gate_cmd) {
        $schemaCfg.quality_gate_cmd = ([string]$oldCfg.quality_gate_cmd) -replace '\.agent([/\\])', '.k$1'
    }
    $migrated += 'config.json'
}
if (-not $dryRun) {
    Set-Content -LiteralPath $newCfgPath -Value (($schemaCfg | ConvertTo-Json -Depth 8) + "`n") -Encoding utf8NoBOM
}

# 2. glossary.md
$oldGloss = Join-Path $oldDir 'glossary.md'
if (Test-Path -LiteralPath $oldGloss) {
    if (-not $dryRun) { Copy-Item -LiteralPath $oldGloss -Destination (Join-Path $newDir 'glossary.md') -Force }
    $migrated += 'glossary.md'
}

# 3. solutions/ -> lore/
$oldSol = Join-Path $oldDir 'solutions'
if (Test-Path -LiteralPath $oldSol) {
    foreach ($f in (Get-ChildItem -LiteralPath $oldSol -File -Force)) {
        if (-not $dryRun) { Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $newDir "lore\$($f.Name)") -Force }
        $migrated += "lore/$($f.Name)"
    }
}

# 4. templates/ -> templates/ (去掉 doc- 前缀)
$oldTpl = Join-Path $oldDir 'templates'
if (Test-Path -LiteralPath $oldTpl) {
    foreach ($f in (Get-ChildItem -LiteralPath $oldTpl -File -Force)) {
        $newName = $f.Name -replace '^doc-', ''
        if (-not $dryRun) { Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $newDir "templates\$newName") -Force }
        $migrated += "templates/$newName"
    }
}

# 5. context/ -> context/ (保留业务背景资料)
$oldCtx = Join-Path $oldDir 'context'
if (Test-Path -LiteralPath $oldCtx) {
    if (-not $dryRun) {
        $dstCtx = Join-Path $newDir 'context'
        New-Item -ItemType Directory -Path $dstCtx -Force | Out-Null
        Copy-Item -Path (Join-Path $oldCtx '*') -Destination $dstCtx -Recurse -Force
    }
    foreach ($f in (Get-ChildItem -LiteralPath $oldCtx -File -Recurse -Force)) { $migrated += "context/$($f.Name)" }
}

# 6. scripts/ -> scripts/ (递归复制，同步替换脚本内 .agent 路径引用)
$oldScr = Join-Path $oldDir 'scripts'
if (Test-Path -LiteralPath $oldScr) {
    $dstScr = Join-Path $newDir 'scripts'
    foreach ($f in (Get-ChildItem -LiteralPath $oldScr -File -Recurse -Force)) {
        $rel = $f.FullName.Substring($oldScr.Length).TrimStart('\', '/')
        if (-not $dryRun) {
            $dstFile = Join-Path $dstScr $rel
            New-Item -ItemType Directory -Path (Split-Path -Parent $dstFile) -Force | Out-Null
            $txt = [System.IO.File]::ReadAllText($f.FullName, [System.Text.Encoding]::UTF8)
            $txt2 = $txt -replace '\.agent([/\\])', '.k$1'
            [System.IO.File]::WriteAllText($dstFile, $txt2, [System.Text.UTF8Encoding]::new($false))
        }
        $migrated += "scripts/$rel"
    }
}

# 7. specs/*.md -> active/<task>/{plan.md, ship.md}
$oldSpecs = Join-Path $oldDir 'specs'
if (Test-Path -LiteralPath $oldSpecs) {
    foreach ($f in (Get-ChildItem -LiteralPath $oldSpecs -File -Filter '*.md' -Force)) {
        $baseName = [IO.Path]::GetFileNameWithoutExtension($f.Name)
        if ($baseName -match '^(.+)-上线清单$') {
            $taskName = $Matches[1]
            $targetRel = "active/$taskName/ship.md"
        } else {
            $taskName = $baseName
            $targetRel = "active/$taskName/plan.md"
        }
        if (-not $dryRun) {
            $tDir = Join-Path $newDir "active\$taskName"
            New-Item -ItemType Directory -Path $tDir -Force | Out-Null
            Copy-Item -LiteralPath $f.FullName -Destination (Join-Path $newDir $targetRel) -Force
        }
        $migrated += $targetRel
    }
}

# 8. 更新 .git/info/exclude（兼容普通仓库与 linked worktree）
$excludeUpdated = $false
$gitCommon = (& git -C $root rev-parse --git-common-dir 2>$null)
if ($LASTEXITCODE -eq 0 -and $gitCommon) {
    $commonFull = if ([IO.Path]::IsPathRooted($gitCommon)) { $gitCommon } else { (Resolve-Path -LiteralPath (Join-Path $root $gitCommon)).Path }
    $excludeFile = Join-Path $commonFull 'info\exclude'
    if (Test-Path -LiteralPath $excludeFile) {
        $exTxt = Get-Content -LiteralPath $excludeFile -Raw -Encoding UTF8
        $addLines = @()
        if ($exTxt -notmatch '(?m)^/?\.k/?\s*$') { $addLines += '/.k/' }
        if ($exTxt -notmatch '(?m)^/?GEMINI\.md\s*$') { $addLines += '/GEMINI.md' }
        if ($addLines.Count -gt 0) {
            if (-not $dryRun) {
                $append = "`n# kmode v5 本地协作目录与规则（不进团队仓）`n" + ($addLines -join "`n") + "`n"
                Add-Content -LiteralPath $excludeFile -Value $append -Encoding utf8NoBOM
            }
            $excludeUpdated = $true
        }
    }
}

# 9. 检查未覆盖子目录，无遗漏才移除旧 .agent/（确保零共存）
$knownSubs = @('specs', 'solutions', 'templates', 'context', 'scripts')
$unmigratedSubs = @(Get-ChildItem -LiteralPath $oldDir -Directory -Force | Where-Object { $_.Name -notin $knownSubs } | ForEach-Object { $_.Name })
$removedOld = $false
if (-not $KeepOldAgent -and -not $dryRun) {
    if ($unmigratedSubs.Count -gt 0) {
        throw "Found unmigrated subdirectories in .agent/: $($unmigratedSubs -join ', '). Old .agent/ preserved."
    }
    if (Test-Path -LiteralPath $newCfgPath) {
        Remove-Item -LiteralPath $oldDir -Recurse -Force
        $removedOld = $true
    }
}

[ordered]@{
    project         = $root
    dry_run         = $dryRun
    backup_dir      = $backupDir
    migrated_count  = $migrated.Count
    migrated        = @($migrated)
    exclude_updated = $excludeUpdated
    removed_old     = $removedOld
} | ConvertTo-Json -Depth 4
