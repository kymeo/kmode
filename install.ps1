<#
.SYNOPSIS
  一键将 kmode 的全部技能挂载到指定工具：Claude Code（默认）、Codex CLI、Antigravity CLI（agy）。
.DESCRIPTION
  - claude：Junction 平铺到 ~/.claude/skills/，并清理旧版 zengbh-mode 入口（默认行为与历史版本一致）。
  - codex ：Junction 平铺到 $CODEX_HOME/skills/（未设 CODEX_HOME 时为 ~/.codex/skills/）。
  - agy   ：在 ~/.gemini/config/skills.json 的 entries 里登记一条 path（指向本仓库 skills/ 目录），
            不建 Junction —— agy 的技能扫描不跟随 Junction（实测 agy plugin validate 会跳过 Junction 技能）。
  - -WhatIf：预演模式，只打印将要做的操作，不创建 / 删除 / 改写任何文件。
.EXAMPLE
  pwsh -File .\install.ps1
  pwsh -File .\install.ps1 -Tool all
  pwsh -File .\install.ps1 -Tool codex -WhatIf
  pwsh -File .\install.ps1 -Uninstall
  pwsh -File .\install.ps1 -Tool all -Uninstall
#>
[CmdletBinding(SupportsShouldProcess = $true)]
param(
    [ValidateSet('claude', 'codex', 'agy', 'all')]
    [string]$Tool = 'claude',
    [switch]$Uninstall,
    [string]$TargetRoot = (Join-Path $HOME '.claude\skills'),
    [string]$CodexSkillsRoot,
    [string]$AgyConfigDir = (Join-Path $HOME '.gemini\config')
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$skillsSrc = Join-Path $PSScriptRoot 'skills'
if (-not (Test-Path $skillsSrc)) {
    throw "未找到技能源目录：$skillsSrc"
}

$skillDirs = Get-ChildItem -Path $skillsSrc -Directory | Sort-Object Name

# 预演模式：-WhatIf 会把 $WhatIfPreference 置为 $true，这里据此只打印不落盘。
$dryRun = [bool]$WhatIfPreference

if (-not $CodexSkillsRoot) {
    $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $HOME '.codex' }
    $CodexSkillsRoot = Join-Path $codexHome 'skills'
}

function Write-Plan([string]$Message) {
    Write-Host "[预演] $Message"
}

function Remove-ReparseDir([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        if ($dryRun) {
            Write-Plan "将删除链接目录：$Path"
            return $true
        }
        [IO.Directory]::Delete($Path)
        return $true
    }
    return $false
}

function Install-JunctionSkills {
    param(
        [string]$Root,
        [string]$InvokePrefix,
        [switch]$CleanLegacy
    )

    if ($dryRun) {
        Write-Plan "将创建目录：$Root"
    } else {
        New-Item -ItemType Directory -Force -Path $Root | Out-Null
    }

    # 清理旧版或已改名/删除技能的 Junction（仅 Claude Code 目录，历史行为）
    if ($CleanLegacy) {
        foreach ($old in 'zengbh-mode', 'know-how', 'research', 'codify') {
            $legacy = Join-Path $Root $old
            if (Remove-ReparseDir $legacy) {
                if (-not $dryRun) { Write-Host "已清理旧链接：$legacy" }
            }
        }
    }

    $linked = 0
    $skipped = 0
    foreach ($d in $skillDirs) {
        $skillFile = Join-Path $d.FullName 'SKILL.md'
        if (-not (Test-Path -LiteralPath $skillFile)) {
            Write-Warning "跳过缺少 SKILL.md 的目录：$($d.Name)"
            continue
        }
        $dst = Join-Path $Root $d.Name
        if (Test-Path -LiteralPath $dst) {
            $item = Get-Item -LiteralPath $dst -Force
            if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
                $curTarget = ($item.Target | Select-Object -First 1)
                if ($curTarget -and ((Resolve-Path $curTarget).Path -eq $d.FullName)) {
                    $skipped++
                    continue
                }
                if ($dryRun) {
                    Write-Plan "将删除指向别处的旧链接：$dst"
                } else {
                    [IO.Directory]::Delete($dst)
                }
            } else {
                if ($dryRun) {
                    Write-Plan "将中止（真实运行会抛错）：目标路径已存在真实目录，拒绝覆盖：$dst"
                    continue
                }
                throw "目标路径已存在真实目录，拒绝覆盖：$dst"
            }
        }
        if ($dryRun) {
            Write-Plan "将挂载 Junction：$InvokePrefix$($d.Name) -> $($d.FullName)"
        } else {
            New-Item -ItemType Junction -Path $dst -Target $d.FullName | Out-Null
            Write-Host "已挂载：$InvokePrefix$($d.Name) -> $($d.FullName)"
        }
        $linked++
    }

    Write-Host "完成：新增/更新 $linked 个，已就绪跳过 $skipped 个（共 $($skillDirs.Count) 个技能）。"
}

function Uninstall-JunctionSkills {
    param([string]$Root)

    $removed = 0
    foreach ($d in $skillDirs) {
        $dst = Join-Path $Root $d.Name
        if (Remove-ReparseDir $dst) {
            if (-not $dryRun) { Write-Host "已卸载：$dst" }
            $removed++
        } elseif (Test-Path -LiteralPath $dst) {
            Write-Warning "跳过非链接目录（请手动确认）：$dst"
        }
    }
    Write-Host "完成：共移除 $removed 个 kmode 技能链接。"
}

function Get-AgyManifest {
    $manifestPath = Join-Path $AgyConfigDir 'skills.json'
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        return [pscustomobject]@{ Path = $manifestPath; Doc = $null }
    }
    $raw = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8
    try {
        $doc = $raw | ConvertFrom-Json
    } catch {
        throw "无法解析 $manifestPath（未做任何修改）：$($_.Exception.Message)"
    }
    if ($doc -isnot [System.Management.Automation.PSCustomObject]) {
        throw "$manifestPath 顶层不是 JSON 对象（未做任何修改）"
    }
    return [pscustomobject]@{ Path = $manifestPath; Doc = $doc }
}

function Get-AgyEntries($Doc) {
    if ($null -eq $Doc) { return @() }
    $prop = $Doc.PSObject.Properties['entries']
    if (-not $prop) { return @() }
    if ($null -eq $prop.Value) { return @() }
    return @($prop.Value)
}

function Get-EntryPath($Entry) {
    if ($null -eq $Entry) { return $null }
    if ($Entry -is [string]) { return $Entry }
    $prop = $Entry.PSObject.Properties['path']
    if (-not $prop) { return $null }
    return [string]$prop.Value
}

function Test-SamePath([string]$A, [string]$B) {
    if (-not $A -or -not $B) { return $false }
    $na = $A.Trim().TrimEnd([char[]]@('\', '/'))
    $nb = $B.Trim().TrimEnd([char[]]@('\', '/'))
    return [string]::Equals($na, $nb, [StringComparison]::OrdinalIgnoreCase)
}

function Install-AgyManifest {
    if (-not (Test-Path -LiteralPath $AgyConfigDir)) {
        Write-Warning "未找到 agy 全局配置目录：$AgyConfigDir（请确认已安装 Antigravity CLI，或用 -AgyConfigDir 指定）；已跳过 agy。"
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

    if ($dryRun) {
        Write-Plan "将在 $($manifest.Path) 的 entries 追加一条 path：$target"
        return
    }

    $newEntries = @($entries) + @([pscustomobject]@{ path = $target })
    if ($null -eq $manifest.Doc) {
        $doc = [pscustomobject]@{ entries = $newEntries }
    } else {
        $doc = $manifest.Doc
        $prop = $doc.PSObject.Properties['entries']
        if ($prop) {
            $doc.entries = $newEntries
        } else {
            $doc | Add-Member -NotePropertyName 'entries' -NotePropertyValue $newEntries
        }
    }

    $json = $doc | ConvertTo-Json -Depth 10
    Set-Content -LiteralPath $manifest.Path -Value ($json + "`n") -Encoding utf8NoBOM
    Write-Host "已登记：$target -> $($manifest.Path)"
    Write-Host "提示：重启 agy 会话后用 /skills 确认已加载；手动调用用 /<技能名>，热刷新用 /skills reload。"
}

function Uninstall-AgyManifest {
    if (-not (Test-Path -LiteralPath $AgyConfigDir)) {
        Write-Warning "未找到 agy 全局配置目录：$AgyConfigDir；已跳过 agy。"
        return
    }

    $manifestPath = Join-Path $AgyConfigDir 'skills.json'
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        Write-Host "未找到 $manifestPath，无需卸载 agy 条目。"
        return
    }

    $target = (Resolve-Path -LiteralPath $skillsSrc).Path
    $manifest = Get-AgyManifest
    $entries = Get-AgyEntries $manifest.Doc

    $kept = @()
    $removed = 0
    foreach ($e in $entries) {
        if (Test-SamePath (Get-EntryPath $e) $target) {
            $removed++
        } else {
            $kept += $e
        }
    }

    if ($removed -eq 0) {
        Write-Host "未在 $($manifest.Path) 中找到 kmode 条目，无需处理。"
        return
    }

    if ($dryRun) {
        Write-Plan "将从 $($manifest.Path) 的 entries 移除 $removed 条 path：$target"
        return
    }

    $manifest.Doc.entries = @($kept)
    $json = $manifest.Doc | ConvertTo-Json -Depth 10
    Set-Content -LiteralPath $manifest.Path -Value ($json + "`n") -Encoding utf8NoBOM
    Write-Host "已移除：$target（共 $removed 条，文件：$($manifest.Path)）"
}

$tools = switch ($Tool) {
    'claude' { @('claude') }
    'codex' { @('codex') }
    'agy' { @('agy') }
    'all' { @('claude', 'codex', 'agy') }
}

if ($Uninstall) {
    foreach ($t in $tools) {
        switch ($t) {
            'claude' { Uninstall-JunctionSkills -Root $TargetRoot }
            'codex' { Uninstall-JunctionSkills -Root $CodexSkillsRoot }
            'agy' { Uninstall-AgyManifest }
        }
    }
    exit 0
}

foreach ($t in $tools) {
    switch ($t) {
        'claude' {
            Install-JunctionSkills -Root $TargetRoot -InvokePrefix '/' -CleanLegacy
            Write-Host "提示：重启 Claude Code 后可运行 /context 确认自动层描述未被截断。"
        }
        'codex' {
            $codexHomeDir = Split-Path -Parent $CodexSkillsRoot
            if ((-not $PSBoundParameters.ContainsKey('CodexSkillsRoot')) -and (-not (Test-Path -LiteralPath $codexHomeDir))) {
                Write-Warning "未找到 Codex 主目录：$codexHomeDir（请确认已安装 Codex CLI，或用 -CodexSkillsRoot 指定）；已跳过 codex。"
            } else {
                Install-JunctionSkills -Root $CodexSkillsRoot -InvokePrefix '$'
                Write-Host '提示：重启 codex 会话后可用 $name 显式调用；codex debug prompt-input 可确认技能已被发现。'
            }
        }
        'agy' { Install-AgyManifest }
    }
}

