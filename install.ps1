#Requires -Version 7
<#
.SYNOPSIS
  kmode v5 安装、卸载、本机体检（-Check）与新机全局规则初始化（-InitRules）。
.EXAMPLE
  pwsh -File .\install.ps1 -Tool all
  pwsh -File .\install.ps1 -Check
  pwsh -File .\install.ps1 -InitRules
  pwsh -File .\install.ps1 -Tool all -Uninstall
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet('claude', 'codex', 'agy', 'all')]
    [string]$Tool = 'claude',
    [switch]$Uninstall,
    [switch]$Check,
    [switch]$InitRules,
    [string]$TargetRoot = (Join-Path $HOME '.claude\skills'),
    [string]$CodexSkillsRoot,
    [string]$AgyConfigDir = (Join-Path $HOME '.gemini\config')
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$skillsSrc = Join-Path $PSScriptRoot 'skills'
$coreSrc = Join-Path $PSScriptRoot 'core'
if (-not (Test-Path -LiteralPath $skillsSrc)) {
    throw "未找到技能源目录：$skillsSrc"
}
$skillDirs = Get-ChildItem -LiteralPath $skillsSrc -Directory | Sort-Object Name
$dryRun = [bool]$WhatIfPreference

if (-not $CodexSkillsRoot) {
    $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $CodexSkillsRoot = Join-Path $codexHome 'skills'
}

$legacyNames = @(
    'know-how', 'research', 'codify',
    'audit', 'build', 'data', 'deliver', 'diagnose', 'dispatch', 'grill',
    'handoff', 'how', 'redline', 'retro', 'rules', 'spec', 'tdd'
)

function Write-Plan([string]$Message) { Write-Host "[预演] $Message" }

function Test-OwnedByKmode([string]$TargetPath) {
    if (-not $TargetPath) { return $false }
    $normT = $TargetPath.TrimEnd('\', '/')
    $normSrc = $skillsSrc.TrimEnd('\', '/')
    return $normT.StartsWith($normSrc, [StringComparison]::OrdinalIgnoreCase) -or
           ($normT -match '(?i)[\\/]kmode[\\/]skills([\\/]|$)')
}

function Remove-ReparseDir([string]$Path, [switch]$OnlyOwnedByKmode) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        if ($OnlyOwnedByKmode) {
            $curTarget = [string]($item.Target | Select-Object -First 1)
            if (-not (Test-OwnedByKmode $curTarget)) {
                return $false
            }
        }
        if ($dryRun) { Write-Plan "将删除链接目录：$Path"; return $true }
        [IO.Directory]::Delete($Path)
        return $true
    }
    return $false
}

function Test-GlobalRulesHardlinks {
    $canonical = Join-Path $HOME '.agents\global-rules.md'
    $targets = @(
        $canonical,
        (Join-Path $HOME '.claude\CLAUDE.md'),
        (Join-Path $HOME '.gemini\GEMINI.md'),
        (Join-Path $HOME '.codex\AGENTS.md')
    )
    if (-not (Test-Path -LiteralPath $canonical)) {
        return [ordered]@{ ok = $false; reason = "missing:$canonical"; links = @() }
    }
    $rawLinks = @(& fsutil hardlink list $canonical 2>$null | ForEach-Object { $_.Trim() } | Where-Object { $_ })
    $missing = @()
    foreach ($t in $targets) {
        $tail = $t.Substring(2) # 去掉盘符 C:
        if (-not ($rawLinks | Where-Object { $_ -ieq $tail })) {
            $missing += $t
        }
    }
    $bytes = (Get-Item -LiteralPath $canonical).Length
    return [ordered]@{
        ok      = ($missing.Count -eq 0)
        bytes   = $bytes
        links   = $rawLinks
        missing = $missing
    }
}

function Invoke-InitRules {
    $canonical = Join-Path $HOME '.agents\global-rules.md'
    $tpl = Join-Path $coreSrc 'global-rules-template.md'
    $peers = @(
        (Join-Path $HOME '.claude\CLAUDE.md'),
        (Join-Path $HOME '.gemini\GEMINI.md'),
        (Join-Path $HOME '.codex\AGENTS.md')
    )
    if (-not (Test-Path -LiteralPath $canonical)) {
        if ($dryRun) {
            Write-Plan "将从模板创建全局规则：$canonical"
        } else {
            New-Item -ItemType Directory -Path (Split-Path -Parent $canonical) -Force | Out-Null
            Copy-Item -LiteralPath $tpl -Destination $canonical -Force
            Write-Host "已初始化全局规则：$canonical"
        }
    } else {
        Write-Host "全局规则已存在（保留本机定制，不覆盖）：$canonical"
    }

    $hl = Test-GlobalRulesHardlinks
    foreach ($p in $peers) {
        if (Test-Path -LiteralPath $p) {
            $tail = $p.Substring(2)
            if ($hl.links -and ($hl.links | Where-Object { $_ -ieq $tail })) {
                continue
            }
            Write-Warning "路径已存在但未与全局规则硬链接（请手工核对后重链）：$p"
            continue
        }
        if ($dryRun) {
            Write-Plan "将创建硬链接：$p -> $canonical"
        } else {
            New-Item -ItemType Directory -Path (Split-Path -Parent $p) -Force | Out-Null
            New-Item -ItemType HardLink -Path $p -Target $canonical | Out-Null
            Write-Host "已建硬链接：$p -> $canonical"
        }
    }
}

function Install-JunctionSkills {
    param([string]$Root, [string]$InvokePrefix)
    if ($dryRun) { Write-Plan "将创建目录：$Root" }
    else { New-Item -ItemType Directory -Force -Path $Root | Out-Null }

    foreach ($old in $legacyNames) {
        $legacy = Join-Path $Root $old
        if (Remove-ReparseDir -Path $legacy -OnlyOwnedByKmode) {
            if (-not $dryRun) { Write-Host "已清理旧链接：$legacy" }
        }
    }

    $linked = 0; $skipped = 0
    foreach ($d in $skillDirs) {
        $skillFile = Join-Path $d.FullName 'SKILL.md'
        if (-not (Test-Path -LiteralPath $skillFile)) { continue }
        $dst = Join-Path $Root $d.Name
        if (Test-Path -LiteralPath $dst) {
            $item = Get-Item -LiteralPath $dst -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                $curTarget = ($item.Target | Select-Object -First 1)
                if ($curTarget -and (Test-Path -LiteralPath $curTarget) -and ((Resolve-Path -LiteralPath $curTarget).Path -eq $d.FullName)) {
                    $skipped++; continue
                }
                if ($dryRun) { Write-Plan "将替换旧链接：$dst" }
                else { [IO.Directory]::Delete($dst) }
            } else {
                throw "目标路径已存在真实目录，拒绝覆盖：$dst"
            }
        }
        if ($dryRun) { Write-Plan "将挂载 Junction：$InvokePrefix$($d.Name) -> $($d.FullName)" }
        else {
            New-Item -ItemType Junction -Path $dst -Target $d.FullName | Out-Null
            Write-Host "已挂载：$InvokePrefix$($d.Name) -> $($d.FullName)"
        }
        $linked++
    }
    Write-Host "完成：新增/更新 $linked 个，已就绪跳过 $skipped 个（共 $($skillDirs.Count) 个技能）。"
}

function Uninstall-JunctionSkills([string]$Root) {
    $removed = 0
    $names = @($skillDirs | ForEach-Object { $_.Name }) + $legacyNames | Select-Object -Unique
    foreach ($n in $names) {
        $dst = Join-Path $Root $n
        if (Remove-ReparseDir -Path $dst -OnlyOwnedByKmode) {
            if (-not $dryRun) { Write-Host "已卸载：$dst" }
            $removed++
        }
    }
    Write-Host "完成：共移除 $removed 个 kmode 技能链接（$Root）。"
}

function Get-AgyManifest {
    $manifestPath = Join-Path $AgyConfigDir 'skills.json'
    if (-not (Test-Path -LiteralPath $manifestPath)) { return [pscustomobject]@{ Path = $manifestPath; Doc = $null } }
    $doc = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json
    return [pscustomobject]@{ Path = $manifestPath; Doc = $doc }
}

function Get-AgyEntries($Doc) {
    if ($null -eq $Doc -or -not $Doc.PSObject.Properties['entries'] -or $null -eq $Doc.entries) { return @() }
    return @($Doc.entries)
}

function Get-EntryPath($Entry) {
    if ($null -eq $Entry) { return $null }
    if ($Entry -is [string]) { return $Entry }
    if ($Entry.PSObject.Properties['path']) { return [string]$Entry.path }
    return $null
}

function Test-SamePath([string]$A, [string]$B) {
    if (-not $A -or -not $B) { return $false }
    return [string]::Equals($A.Trim().TrimEnd('\', '/'), $B.Trim().TrimEnd('\', '/'), [StringComparison]::OrdinalIgnoreCase)
}

function Install-AgyManifest {
    if (-not (Test-Path -LiteralPath $AgyConfigDir)) {
        Write-Warning "未找到 agy 配置目录：$AgyConfigDir，已跳过。"
        return
    }
    $target = (Resolve-Path -LiteralPath $skillsSrc).Path
    $manifest = Get-AgyManifest
    $entries = Get-AgyEntries $manifest.Doc
    foreach ($e in $entries) {
        if (Test-SamePath (Get-EntryPath $e) $target) {
            Write-Host "已就绪跳过：$($manifest.Path) 已登记 $target"
            return
        }
    }
    if ($dryRun) { Write-Plan "将在 $($manifest.Path) 追加 $target"; return }
    $newEntries = @($entries) + @([pscustomobject]@{ path = $target })
    $doc = if ($null -eq $manifest.Doc) { [pscustomobject]@{ entries = $newEntries } } else { $manifest.Doc }
    if ($doc.PSObject.Properties['entries']) { $doc.entries = $newEntries }
    else { $doc | Add-Member -NotePropertyName 'entries' -NotePropertyValue $newEntries }
    Set-Content -LiteralPath $manifest.Path -Value (($doc | ConvertTo-Json -Depth 10) + "`n") -Encoding utf8NoBOM
    Write-Host "已登记：$target -> $($manifest.Path)"
}

function Uninstall-AgyManifest {
    if (-not (Test-Path -LiteralPath $AgyConfigDir)) { return }
    $manifest = Get-AgyManifest
    if ($null -eq $manifest.Doc) { return }
    $target = (Resolve-Path -LiteralPath $skillsSrc).Path
    $entries = Get-AgyEntries $manifest.Doc
    $kept = @($entries | Where-Object { -not (Test-SamePath (Get-EntryPath $_) $target) })
    $removed = $entries.Count - $kept.Count
    if ($removed -eq 0) { Write-Host "未找到 $target 登记项。"; return }
    if ($dryRun) { Write-Plan "将移除 $removed 条 agy 登记：$target"; return }
    $manifest.Doc.entries = @($kept)
    Set-Content -LiteralPath $manifest.Path -Value (($manifest.Doc | ConvertTo-Json -Depth 10) + "`n") -Encoding utf8NoBOM
    Write-Host "已移除 agy 登记：$target（$removed 条）"
}

function Invoke-HealthCheck {
    $expectedCore = Join-Path $HOME '.agents\kmode\core'
    $coreFiles = @('worker.md', 'redline.md', 'tactics.md', 'align.md', 'call-protocol.md', 'ablation.md', 'global-rules-template.md')
    $missingCore = @($coreFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $expectedCore $_)) })
    $hl = Test-GlobalRulesHardlinks
    $agyTarget = (Resolve-Path -LiteralPath $skillsSrc).Path
    $agyOk = $false
    if (Test-Path -LiteralPath (Join-Path $AgyConfigDir 'skills.json')) {
        $m = Get-AgyManifest
        foreach ($e in (Get-AgyEntries $m.Doc)) {
            if (Test-SamePath (Get-EntryPath $e) $agyTarget) { $agyOk = $true }
        }
    }

    function Count-Mounted([string]$Root) {
        if (-not (Test-Path -LiteralPath $Root)) { return @{ mounted = 0; legacy = @() } }
        $m = 0
        foreach ($d in $skillDirs) {
            $p = Join-Path $Root $d.Name
            if (Test-Path -LiteralPath $p) { $m++ }
        }
        $leg = @($legacyNames | Where-Object {
            $lp = Join-Path $Root $_
            if (-not (Test-Path -LiteralPath $lp)) { return $false }
            $it = Get-Item -LiteralPath $lp -Force
            ($it.Attributes -band [IO.FileAttributes]::ReparsePoint) -and (Test-OwnedByKmode ([string]($it.Target | Select-Object -First 1)))
        })
        return @{ mounted = $m; legacy = $leg }
    }

    $cStat = Count-Mounted $TargetRoot
    $xStat = Count-Mounted $CodexSkillsRoot
    $report = [ordered]@{
        repo_root          = $PSScriptRoot
        skills_expected    = $skillDirs.Count
        core_path          = $expectedCore
        core_missing       = $missingCore
        global_rules_ok    = $hl.ok
        global_rules_bytes = $hl.bytes
        global_rules_miss  = $hl.missing
        claude_mounted     = $cStat.mounted
        claude_legacy      = $cStat.legacy
        codex_mounted      = $xStat.mounted
        codex_legacy       = $xStat.legacy
        agy_registered     = $agyOk
        cli_claude         = [bool](Get-Command claude -ErrorAction SilentlyContinue)
        cli_codex          = [bool](Get-Command codex -ErrorAction SilentlyContinue)
        cli_agy            = (Test-Path -LiteralPath (Join-Path $HOME '.gemini\bin\agy.exe'))
    }
    $report | ConvertTo-Json -Depth 4
}

if ($InitRules) { Invoke-InitRules }
if ($Check) { Invoke-HealthCheck; exit 0 }

$tools = switch ($Tool) {
    'claude' { @('claude') }
    'codex'  { @('codex') }
    'agy'    { @('agy') }
    'all'    { @('claude', 'codex', 'agy') }
}

if ($Uninstall) {
    foreach ($t in $tools) {
        switch ($t) {
            'claude' { Uninstall-JunctionSkills -Root $TargetRoot }
            'codex'  { Uninstall-JunctionSkills -Root $CodexSkillsRoot }
            'agy'    { Uninstall-AgyManifest }
        }
    }
    exit 0
}

foreach ($t in $tools) {
    switch ($t) {
        'claude' { Install-JunctionSkills -Root $TargetRoot -InvokePrefix '/' }
        'codex'  {
            $codexHomeDir = Split-Path -Parent $CodexSkillsRoot
            if ((-not $PSBoundParameters.ContainsKey('CodexSkillsRoot')) -and (-not (Test-Path -LiteralPath $codexHomeDir))) {
                Write-Warning "未找到 Codex 主目录：$codexHomeDir，已跳过。"
            } else {
                Install-JunctionSkills -Root $CodexSkillsRoot -InvokePrefix '$'
            }
        }
        'agy' { Install-AgyManifest }
    }
}
