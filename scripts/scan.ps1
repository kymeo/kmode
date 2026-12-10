#Requires -Version 7
<#
.SYNOPSIS
  kmode v5 机械快扫与审码定档脚本（输出 ASCII JSON）。
#>
[CmdletBinding()]
param(
    [string]$ProjectRoot = '.',
    [string]$Base = '',
    [int]$LineThreshold = 80,
    [int]$FileThreshold = 4
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
Push-Location -LiteralPath $root
try {
    if (-not $Base) {
        $cfgPath = Join-Path $root '.k\config.json'
        if (Test-Path -LiteralPath $cfgPath) {
            try {
                $cfg = Get-Content -LiteralPath $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json
                if ($cfg.PSObject.Properties['base_branch'] -and $cfg.base_branch) { $Base = [string]$cfg.base_branch }
                elseif ($cfg.PSObject.Properties['base'] -and $cfg.base) { $Base = [string]$cfg.base }
            } catch {}
        }
        if (-not $Base) { $Base = 'HEAD' }
    }

    # 验证 base ref 存在，否则回退 HEAD；优先取 merge-base 分叉点防上游新提交污染 diff
    $null = & git rev-parse --verify $Base 2>$null
    if ($LASTEXITCODE -ne 0) { $Base = 'HEAD' }
    $diffBase = $Base
    if ($Base -ne 'HEAD') {
        $mb = (& git merge-base $Base HEAD 2>$null)
        if ($LASTEXITCODE -eq 0 -and $mb) { $diffBase = [string]$mb }
    }

    function Test-IsTestFile([string]$Path) {
        return ($Path -match '(^|[/\\])(test|tests|__tests__)([/\\]|$)') -or
               ($Path -match '(Test|Tests|Spec|IT)\.(java|kt|ts|tsx|js|jsx|py|go)$') -or
               ($Path -match '(\.test|\.spec|_test)\.(ts|tsx|js|jsx|py|go)$') -or
               ($Path -match '(^|[/\\])test_[^/\\]+\.py$')
    }

    function Test-IsNonCodeFile([string]$Path) {
        return ($Path -match '(^|[/\\])(\.k|\.agent|\.claude|\.codex|\.gemini)([/\\]|$)') -or
               ($Path -match '\.(md|txt|png|jpg|jpeg|gif|svg|pdf|lock|sum)$')
    }

    function Test-IsGateOrContractFile([string]$Path) {
        return ($Path -match '(^|[/\\])(\.github|\.k[/\\]scripts|pom\.xml|build\.gradle|flyway|liquibase|migration|schema\.sql|ddl)') -or
               ($Path -match '(\.sql$|checkstyle|spotbugs|eslint|tsconfig)')
    }

    $statusLines = @(& git -c core.quotepath=false status --porcelain)
    $untracked = @(& git -c core.quotepath=false ls-files --others --exclude-standard)
    $numstat = @(& git -c core.quotepath=false diff --numstat $diffBase)

    $prodFiles = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $testFiles = [System.Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
    $prodLines = 0
    $gateFiles = @()

    foreach ($line in $numstat) {
        if (-not $line) { continue }
        $parts = $line -split "`t"
        if ($parts.Count -lt 3) { continue }
        $added = if ($parts[0] -eq '-') { 0 } else { [int]$parts[0] }
        $deleted = if ($parts[1] -eq '-') { 0 } else { [int]$parts[1] }
        $fp = $parts[2]
        if (Test-IsGateOrContractFile $fp) { $gateFiles += $fp }
        if (Test-IsNonCodeFile $fp) { continue }
        if (Test-IsTestFile $fp) {
            [void]$testFiles.Add($fp)
        } else {
            [void]$prodFiles.Add($fp)
            $prodLines += ($added + $deleted)
        }
    }

    foreach ($u in $untracked) {
        if (-not $u -or -not (Test-Path -LiteralPath $u -PathType Leaf)) { continue }
        if (Test-IsGateOrContractFile $u) { $gateFiles += $u }
        if (Test-IsNonCodeFile $u) { continue }
        if (Test-IsTestFile $u) {
            [void]$testFiles.Add($u)
        } else {
            [void]$prodFiles.Add($u)
            $lc = @(Get-Content -LiteralPath $u -Encoding UTF8 -ErrorAction SilentlyContinue).Count
            $prodLines += $lc
        }
    }

    # 1. 机械底线正则（仅扫新增行与未跟踪新文件）
    $pat = '\[DEBUG-[A-Za-z0-9_-]+\]|@SuppressWarnings\s*\(\s*"all"\s*\)|\bNOSONAR\b|CHECKSTYLE:OFF|@ts-ignore|@ts-nocheck|eslint-disable|nosemgrep|gitleaks:allow|#\s*nosec|pragma:\s*no cover|istanbul ignore|@Disabled\b|@Ignore\b|@pytest\.mark\.skip|\.(skip|todo)\(|\b(float|double|Float|Double)\s+\w*(amount|price|money|balance|fee|cost|yuan|cent)\w*|\b(password|passwd|api_key|secret_key|access_token|private_key)\s*[:=]\s*["''][^"''\s]{8,}["'']|-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----|AKIA[0-9A-Z]{16}|sk_live_[0-9a-zA-Z]{16,}|whsec_[0-9a-zA-Z]{16,}|glpat-[0-9a-zA-Z_-]{20}'
    $sqlInjectPat = '\$\{[^}\s]+\}'
    $riskPat = '\b(BigDecimal|amount|balance|price|fee|refund|pay|charge|coin|point|@Transactional|RLock|ReentrantLock|synchronized|tryLock|ALTER\s+TABLE|DROP\s+TABLE|@PreAuthorize|idempotent)\b'

    $patternHits = @()
    $highRiskHits = @()
    $testWeakening = @()

    # 检查被删除的测试文件
    foreach ($sl in $statusLines) {
        if ($sl -match '^\s*D\s+(.+)$') {
            $delPath = $Matches[1].Trim('"')
            if (Test-IsTestFile $delPath) {
                $testWeakening += "deleted_test_file:$delPath"
            }
        }
    }

    $diffRaw = @(& git -c core.quotepath=false diff -U0 --no-color $diffBase)
    $curFile = ''
    $testAnnoRemoved = @{}
    $testAnnoAdded = @{}

    foreach ($dl in $diffRaw) {
        if ($dl -match '^\+\+\+\s+/dev/null$') {
            $curFile = ''
            continue
        }
        if ($dl -match '^\+\+\+\s+b/(.+)$') {
            $curFile = $Matches[1]
            continue
        }
        if ($dl -match '^-(?!--\s)(.*)$') {
            $rem = $Matches[1]
            if ((Test-IsTestFile $curFile) -and ($rem -match '@Test\b|\bdef test_|\bit\s*\(')) {
                $testAnnoRemoved[$curFile] = [int]($testAnnoRemoved[$curFile]) + 1
            }
            continue
        }
        if ($dl -match '^\+(?!\+\+\s)(.*)$') {
            $add = $Matches[1]
            if ((Test-IsTestFile $curFile) -and ($add -match '@Test\b|\bdef test_|\bit\s*\(')) {
                $testAnnoAdded[$curFile] = [int]($testAnnoAdded[$curFile]) + 1
            }
            if ((Test-IsTestFile $curFile) -and ($add -match '@Disabled\b|@Ignore\b|\.(skip|todo)\(|@pytest\.mark\.skip')) {
                $testWeakening += "disabled_test:$curFile"
            }
            if ($add -match $pat) {
                $patternHits += "${curFile}:$($add.Trim())"
            }
            if (($curFile -match '\.(xml|java)$') -and ($add -match $sqlInjectPat) -and ($add -notmatch '@Value')) {
                $patternHits += "${curFile}(sql_interp):$($add.Trim())"
            }
            if ((-not (Test-IsTestFile $curFile)) -and (-not (Test-IsNonCodeFile $curFile)) -and ($add -match $riskPat)) {
                $highRiskHits += "${curFile}:$($Matches[1])"
            }
        }
    }

    foreach ($tf in $testAnnoRemoved.Keys) {
        $r = [int]$testAnnoRemoved[$tf]
        $a = if ($testAnnoAdded.ContainsKey($tf)) { [int]$testAnnoAdded[$tf] } else { 0 }
        if ($r -gt $a) {
            $testWeakening += "removed_test_cases:${tf}(-$r/+$a)"
        }
    }

    foreach ($u in $untracked) {
        if (-not $u -or (Test-IsNonCodeFile $u) -or -not (Test-Path -LiteralPath $u -PathType Leaf)) { continue }
        $uLines = @(Get-Content -LiteralPath $u -Encoding UTF8 -ErrorAction SilentlyContinue)
        for ($i = 0; $i -lt $uLines.Count; $i++) {
            $ul = $uLines[$i]
            if ($ul -match $pat) { $patternHits += "${u}:$($i+1):$($ul.Trim())" }
            if ((-not (Test-IsTestFile $u)) -and ($ul -match $riskPat)) { $highRiskHits += "${u}:$($Matches[1])" }
        }
    }

    # 2. 跨行空 catch 检查
    $emptyCatches = @()
    $changedCodeFiles = @(& git -c core.quotepath=false diff --name-only $diffBase) + $untracked | Select-Object -Unique
    foreach ($cf in $changedCodeFiles) {
        if (-not $cf -or -not (Test-Path -LiteralPath $cf -PathType Leaf)) { continue }
        if ($cf -notmatch '\.(java|kt|ts|tsx|js|jsx|py)$') { continue }
        $txt = Get-Content -LiteralPath $cf -Raw -Encoding UTF8 -ErrorAction SilentlyContinue
        if (-not $txt) { continue }
        if (($cf -match '\.py$' -and $txt -match 'except[^:\r\n]*:\s*\r?\n\s*pass\b') -or
            ($cf -notmatch '\.py$' -and $txt -match 'catch\s*\([^)]*\)\s*\{\s*\}')) {
            $emptyCatches += $cf
        }
    }

    # 3. 换行符翻转检查
    $crlfFlips = @()
    $modFiles = @(& git -c core.quotepath=false diff --name-only --diff-filter=M $diffBase)
    foreach ($mf in $modFiles) {
        if (-not $mf) { continue }
        $a = @((& git diff --numstat $diffBase -- $mf) -split '\s+')
        $b = @((& git diff --numstat --ignore-cr-at-eol $diffBase -- $mf) -split '\s+')
        if ($a.Count -lt 1 -or $a[0] -eq '-') { continue }
        $na = [int]$a[0]
        $nb = if ($b.Count -ge 1 -and $b[0] -and $b[0] -ne '-') { [int]$b[0] } else { 0 }
        if ($na -gt $nb) { $crlfFlips += "${mf}(+$na/noCR:+$nb)" }
    }

    # 4. 自动判定轻审 / 深审（含活期 plan.md 标注 [高]）
    $planHighRisk = @()
    $activeDir = Join-Path $root '.k\active'
    if (Test-Path -LiteralPath $activeDir) {
        foreach ($pf in (Get-ChildItem -LiteralPath $activeDir -Filter 'plan.md' -Recurse -File -ErrorAction SilentlyContinue)) {
            $ptxt = [System.IO.File]::ReadAllText($pf.FullName, [System.Text.Encoding]::UTF8)
            if ($ptxt -match '\[高\]') { $planHighRisk += $pf.Directory.Name }
        }
    }

    $reasons = @()
    if ($prodLines -gt $LineThreshold) { $reasons += "prod_lines($prodLines)>$LineThreshold" }
    if ($prodFiles.Count -gt $FileThreshold) { $reasons += "prod_files($($prodFiles.Count))>$FileThreshold" }
    if ($highRiskHits.Count -gt 0) { $reasons += "high_risk_domain($($highRiskHits.Count))" }
    if ($testWeakening.Count -gt 0) { $reasons += "test_weakening($($testWeakening.Count))" }
    if ($gateFiles.Count -gt 0) { $reasons += "gate_or_contract_files($($gateFiles.Count))" }
    if ($planHighRisk.Count -gt 0) { $reasons += "plan_marked_high($($planHighRisk -join ','))" }

    $tier = if ($reasons.Count -gt 0) { 'DEEP' } else { 'LIGHT' }

    $result = [ordered]@{
        base            = $Base
        diff_base       = $diffBase
        tier            = $tier
        reasons         = @($reasons)
        prod_files      = $prodFiles.Count
        prod_lines      = $prodLines
        test_files      = $testFiles.Count
        gate_files      = @($gateFiles | Select-Object -Unique)
        test_weakening  = @($testWeakening | Select-Object -Unique)
        high_risk_hits  = @($highRiskHits | Select-Object -Unique | Select-Object -First 20)
        pattern_hits    = @($patternHits | Select-Object -Unique | Select-Object -First 20)
        empty_catches   = @($emptyCatches | Select-Object -Unique)
        crlf_flips      = @($crlfFlips | Select-Object -Unique)
        untracked_count = $untracked.Count
    }

    $result | ConvertTo-Json -Depth 5
} finally {
    Pop-Location
}
