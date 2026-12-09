<#
.SYNOPSIS
  一键将 kmode 的全部技能以 Junction 平铺挂载到 ~/.claude/skills/，并清理旧版 zengbh-mode 入口。
.EXAMPLE
  pwsh -File .\install.ps1
  pwsh -File .\install.ps1 -Uninstall
#>
[CmdletBinding()]
param(
    [switch]$Uninstall,
    [string]$TargetRoot = (Join-Path $HOME '.claude\skills')
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$skillsSrc = Join-Path $PSScriptRoot 'skills'
if (-not (Test-Path $skillsSrc)) {
    throw "未找到技能源目录：$skillsSrc"
}

$skillDirs = Get-ChildItem -Path $skillsSrc -Directory | Sort-Object Name

function Remove-ReparseDir([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $false }
    $item = Get-Item -LiteralPath $Path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
        [IO.Directory]::Delete($Path)
        return $true
    }
    return $false
}

if ($Uninstall) {
    $removed = 0
    foreach ($d in $skillDirs) {
        $dst = Join-Path $TargetRoot $d.Name
        if (Remove-ReparseDir $dst) {
            Write-Host "已卸载：$dst"
            $removed++
        } elseif (Test-Path -LiteralPath $dst) {
            Write-Warning "跳过非链接目录（请手动确认）：$dst"
        }
    }
    Write-Host "完成：共移除 $removed 个 kmode 技能链接。"
    exit 0
}

New-Item -ItemType Directory -Force -Path $TargetRoot | Out-Null

# 清理旧版或已改名/删除技能的 Junction
foreach ($old in 'zengbh-mode', 'know-how', 'research', 'codify') {
    $legacy = Join-Path $TargetRoot $old
    if (Remove-ReparseDir $legacy) {
        Write-Host "已清理旧链接：$legacy"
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
    $dst = Join-Path $TargetRoot $d.Name
    if (Test-Path -LiteralPath $dst) {
        $item = Get-Item -LiteralPath $dst -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            $curTarget = ($item.Target | Select-Object -First 1)
            if ($curTarget -and ((Resolve-Path $curTarget).Path -eq $d.FullName)) {
                $skipped++
                continue
            }
            [IO.Directory]::Delete($dst)
        } else {
            throw "目标路径已存在真实目录，拒绝覆盖：$dst"
        }
    }
    New-Item -ItemType Junction -Path $dst -Target $d.FullName | Out-Null
    Write-Host "已挂载：/$($d.Name) -> $($d.FullName)"
    $linked++
}

Write-Host "完成：新增/更新 $linked 个，已就绪跳过 $skipped 个（共 $($skillDirs.Count) 个技能）。"
Write-Host "提示：重启 Claude Code 后可运行 /context 确认自动层描述未被截断。"
