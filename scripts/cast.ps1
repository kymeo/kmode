<#
.SYNOPSIS
  kmode v5 统一外部顾问/CLI 派发封装（显式防自派、硬拒递归、MCP 隔离与 .k/ 哈希核验）。
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('claude', 'codex', 'agy')]
    [string]$CallerHost,

    [string]$Advisor = '',
    [string]$Effort = '',

    [ValidateSet('readonly', 'write')]
    [string]$Mode = 'readonly',

    [Parameter(Mandatory = $true)]
    [string]$BriefPath,

    [string]$ProjectRoot = '.',
    [string[]]$ExtraDirs = @(),
    [string]$OutputPath = '',
    [switch]$AllowCommands,
    [int]$TimeoutSec = 600
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

if ($env:KMODE_DISPATCH_ACTIVE -eq '1') {
    throw 'KMODE_DISPATCH_ACTIVE=1: nested external dispatch is forbidden.'
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$localAdv = Join-Path $repoRoot 'local\advisors.json'
$defaultAdv = Join-Path $repoRoot 'defaults\advisors.json'
$advPath = if (Test-Path -LiteralPath $localAdv) { $localAdv } else { $defaultAdv }
$advCfg = Get-Content -LiteralPath $advPath -Raw -Encoding UTF8 | ConvertFrom-Json

if (-not $Advisor) {
    $Advisor = [string]$advCfg.host_routing.$CallerHost.primary
}
$adv = $advCfg.advisors.$Advisor
if (-not $adv) {
    throw "Unknown advisor key: $Advisor (checked $advPath)"
}
if ([string]$adv.cli -eq $CallerHost) {
    throw "Self-dispatch blocked: CallerHost=$CallerHost cannot invoke cli=$($adv.cli)."
}

if (-not $Effort) { $Effort = [string]$adv.default_effort }
$briefFull = (Resolve-Path -LiteralPath $BriefPath).Path
$projFull = (Resolve-Path -LiteralPath $ProjectRoot).Path

function Get-DirHashMap([string]$DirPath) {
    $map = @{}
    if (-not (Test-Path -LiteralPath $DirPath)) { return $map }
    foreach ($f in (Get-ChildItem -LiteralPath $DirPath -Recurse -File -Force -ErrorAction SilentlyContinue)) {
        $rel = $f.FullName.Substring($DirPath.Length).TrimStart('\', '/')
        $map[$rel] = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash
    }
    return $map
}

function Compare-HashMap($Before, $After) {
    $changed = @()
    $keys = @(@($Before.Keys) + @($After.Keys) | Select-Object -Unique)
    foreach ($k in $keys) {
        $b = if ($Before.ContainsKey($k)) { $Before[$k] } else { $null }
        $a = if ($After.ContainsKey($k)) { $After[$k] } else { $null }
        if ($b -ne $a) { $changed += $k }
    }
    return $changed
}

$kDir = Join-Path $projFull '.k'
$kBefore = Get-DirHashMap $kDir
$isGit = Test-Path -LiteralPath (Join-Path $projFull '.git')
$gitBefore = if ($isGit) { (& git -C $projFull status --porcelain) -join "`n" } else { '' }

$ts = Get-Date -Format 'yyyyMMdd-HHmmss'
$tmpDir = Join-Path $env:TEMP "kmode-cast-$ts-$PID"
New-Item -ItemType Directory -Path $tmpDir -Force | Out-Null

$prevActive = $env:KMODE_DISPATCH_ACTIVE
$env:KMODE_DISPATCH_ACTIVE = '1'
$outFile = if ($OutputPath) { $OutputPath } else { Join-Path $tmpDir 'out.txt' }
$errFile = Join-Path $tmpDir 'err.txt'
$exitCode = -1
$actualPerm = [string]$adv.readonly_guarantee
$resolvedModel = ''

try {
    switch ([string]$adv.cli) {
        'claude' {
            if (-not (Get-Command claude -ErrorAction SilentlyContinue)) { throw 'claude CLI not found' }
            $resolvedModel = [string]$adv.model
            $emptyMcp = Join-Path $tmpDir 'empty-mcp.json'
            '{"mcpServers":{}}' | Set-Content -LiteralPath $emptyMcp -Encoding utf8NoBOM
            $args = @(
                '-p', "请用 Read 工具完整读取 $briefFull，严格按其中要求作答。",
                '--model', $resolvedModel,
                '--effort', $Effort,
                '--strict-mcp-config', '--mcp-config', $emptyMcp,
                '--permission-mode', 'dontAsk',
                '--disable-slash-commands',
                '--no-session-persistence',
                '--add-dir', (Split-Path -Parent $briefFull),
                '--add-dir', $projFull
            )
            foreach ($ed in $ExtraDirs) {
                if ($ed -and (Test-Path -LiteralPath $ed)) {
                    $args += @('--add-dir', (Resolve-Path -LiteralPath $ed).Path)
                }
            }
            if ($Mode -eq 'readonly') {
                $args += @('--tools', 'Read,Glob,Grep')
                $actualPerm = 'technical_readonly_no_mcp'
            } else {
                $actualPerm = 'write_no_mcp'
            }
            $null | & claude @args > $outFile 2> $errFile
            $exitCode = $LASTEXITCODE
        }
        'agy' {
            $agyExe = Join-Path $HOME '.gemini\bin\agy.exe'
            if (-not (Test-Path -LiteralPath $agyExe)) { throw "agy CLI not found at $agyExe" }
            $resolvedModel = "$($adv.model_prefix)-$Effort"
            $settingsPath = Join-Path $tmpDir 'agy-settings.json'
            if ($Mode -eq 'readonly' -and -not $AllowCommands) {
                '{"permissions":{"allow":["read_file(*)"]}}' | Set-Content -LiteralPath $settingsPath -Encoding utf8NoBOM
                $actualPerm = 'technical_readonly_file_only'
            } else {
                '{"permissions":{"allow":["read_file(*)","command(*)"]}}' | Set-Content -LiteralPath $settingsPath -Encoding utf8NoBOM
                $actualPerm = 'prompt_only_post_verified'
            }
            $prompt = "请用文件读取工具完整读取 $briefFull，严格按其中要求作答。"
            $null | & $agyExe -p $prompt --settings $settingsPath --model $resolvedModel --output-format text --print-timeout "${TimeoutSec}s" --disable-slash-commands --add-dir (Split-Path -Parent $briefFull) --add-dir $projFull > $outFile 2> $errFile
            $exitCode = $LASTEXITCODE
        }
        'codex' {
            if (-not (Get-Command codex -ErrorAction SilentlyContinue)) { throw 'codex CLI not found' }
            $resolvedModel = [string]$adv.model
            $actualPerm = 'prompt_only_post_verified'
            Get-Content -LiteralPath $briefFull -Raw -Encoding UTF8 | & codex exec --approve-for-me -C $projFull -m $resolvedModel -c "model_reasoning_effort=$Effort" -o $outFile - 2> $errFile
            $exitCode = $LASTEXITCODE
        }
    }

    $kAfter = Get-DirHashMap $kDir
    $kChanged = @(Compare-HashMap $kBefore $kAfter)
    $gitAfter = if ($isGit) { (& git -C $projFull status --porcelain) -join "`n" } else { '' }
    $outText = if (Test-Path -LiteralPath $outFile) { [System.IO.File]::ReadAllText($outFile, [System.Text.Encoding]::UTF8) } else { '' }
    $errText = if (Test-Path -LiteralPath $errFile) { [System.IO.File]::ReadAllText($errFile, [System.Text.Encoding]::UTF8) } else { '' }

    $summary = [ordered]@{
        display_name      = "$($adv.display_name) ($Effort)"
        cli               = [string]$adv.cli
        model             = $resolvedModel
        effort            = $Effort
        mode              = $Mode
        actual_permission = $actualPerm
        exit_code         = $exitCode
        git_unchanged     = ($gitBefore -eq $gitAfter)
        k_dir_unchanged   = ($kChanged.Count -eq 0)
        k_dir_changed     = @($kChanged)
        stderr_preview    = if ($errText.Length -gt 400) { $errText.Substring(0, 400) } else { $errText }
        output_path       = if ($OutputPath) { $OutputPath } else { '' }
        result            = if ($OutputPath) { "saved:$($outText.Length)_chars" } else { $outText }
    }
    $summary | ConvertTo-Json -Depth 4
} finally {
    if ($null -eq $prevActive) { Remove-Item Env:KMODE_DISPATCH_ACTIVE -ErrorAction SilentlyContinue }
    else { $env:KMODE_DISPATCH_ACTIVE = $prevActive }
    Remove-Item -LiteralPath $tmpDir -Recurse -Force -ErrorAction SilentlyContinue
}
