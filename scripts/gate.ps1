# 一键门禁：本地跑完整验收链，等价于 CI 的检查面。
#
# 用法（仓库根目录）：
#   gate.bat                              全量（前端 + 后端 + 审计 + 评测 + 测试）
#   gate.bat -SkipFrontend                只跑后端
#   gate.bat -SkipPytest -SkipEval        快速档（lint + 审计 + 前端秒级检查）
#
# 退出码：0 全绿；1 有任一步骤失败（可直接用于 pre-push 钩子）。
#
# 为什么把这些串起来：CI 只在推送后才知道结果，本地零散手跑容易漏（例如只跑了
# pytest 没跑 pip-audit）。这里把「CI 会检查什么」固化成一个可重复执行的入口，
# 版本要求见 requirements-dev.txt（ruff / pip-audit 已钉版本）。
#
# 输出一律用 ASCII：中文控制台与管道捕获的编码不一致（GBK / UTF-8 混用），
# 中文字符串在重定向时会乱码。注释保留中文，仅对读代码的人有意义。
# 注：本文件带 UTF-8 BOM 且为 CRLF，Windows 5.1 宿主无 BOM 会按 ANSI 解析。

[CmdletBinding()]
param(
    [switch]$SkipFrontend,
    [switch]$SkipBackend,
    [switch]$SkipPytest,
    [switch]$SkipEval,
    [switch]$SkipAudit,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root '.venv\Scripts\python.exe'
$ruff = Join-Path $root '.venv\Scripts\ruff.exe'
$audit = Join-Path $root '.venv\Scripts\pip-audit.exe'
$web = Join-Path $root 'web'
$npm = 'npm.cmd'

$script:failed = 0
$script:skipped = 0
$script:rows = @()

function Step {
    param([string]$Name, [scriptblock]$Cmd)
    Write-Host ""
    Write-Host "== $Name ==" -ForegroundColor Cyan
    $t0 = Get-Date
    $global:LASTEXITCODE = 0
    & $Cmd
    $code = $LASTEXITCODE
    $sec = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)
    if ($code -ne 0) {
        Write-Host ("[FAIL] {0}  exit={1}  {2}s" -f $Name, $code, $sec) -ForegroundColor Red
        $script:failed = $script:failed + 1
        $script:rows += [pscustomobject]@{ Step = $Name; Result = 'FAIL'; Seconds = $sec }
    } else {
        Write-Host ("[PASS] {0}  {1}s" -f $Name, $sec) -ForegroundColor Green
        $script:rows += [pscustomobject]@{ Step = $Name; Result = 'PASS'; Seconds = $sec }
    }
}

function SkipStep {
    param([string]$Name, [string]$Reason)
    Write-Host ""
    Write-Host ("-- SKIP {0}: {1}" -f $Name, $Reason) -ForegroundColor DarkGray
    $script:skipped = $script:skipped + 1
    $script:rows += [pscustomobject]@{ Step = $Name; Result = 'SKIP'; Seconds = 0 }
}

Write-Host "repo  : $root"
Write-Host "python: $py"

if (-not (Test-Path $py)) {
    Write-Host "[ERROR] .venv\Scripts\python.exe not found." -ForegroundColor Red
    Write-Host "        python -m venv .venv"
    Write-Host "        .venv\Scripts\python.exe -m pip install -r requirements-backend.lock -r requirements-dev.txt"
    exit 1
}

# ---------- 后端 ----------
if (-not $SkipBackend) {
    if (Test-Path $ruff) {
        Step 'backend lint (ruff)' { & $ruff check app tests }
    } else {
        SkipStep 'backend lint (ruff)' 'ruff not installed: pip install -r requirements-dev.txt'
    }

    if (-not $SkipAudit) {
        if (Test-Path $audit) {
            # 豁免与 CI 保持一致（nltk 上游暂无修复版本，见 ci.yml 注释）
            Step 'backend audit (pip-audit)' { & $audit --ignore-vuln PYSEC-2026-3740 }
        } else {
            SkipStep 'backend audit (pip-audit)' 'pip-audit not installed: pip install -r requirements-dev.txt'
        }
    } else {
        SkipStep 'backend audit (pip-audit)' 'skipped by flag'
    }

    if (-not $SkipEval) {
        # 主集 40 对，F1 阈值唯一事实源是 config.EVAL_FAIL_UNDER（76）
        Step 'backend eval gate (F1)' { & $py 'evaluation/run_eval.py' }
    } else {
        SkipStep 'backend eval gate (F1)' 'skipped by flag'
    }

    if (-not $SkipPytest) {
        # --basetemp 指到仓库内：避免部分环境对系统临时目录的批量删除做拦截，
        # 也避免每次跑测试往 C 盘写几百个临时文件。
        Step 'backend tests (pytest)' { & $py -m pytest -q --basetemp=.local/pytest-tmp }
    } else {
        SkipStep 'backend tests (pytest)' 'skipped by flag'
    }
} else {
    SkipStep 'backend all' 'skipped by flag'
}

# ---------- 前端 ----------
if (-not $SkipFrontend) {
    if (-not (Test-Path (Join-Path $web 'node_modules'))) {
        Write-Host ""
        Write-Host "[ERROR] web\node_modules not found: run 'npm ci' in web/" -ForegroundColor Red
        $script:failed = $script:failed + 1
        $script:rows += [pscustomobject]@{ Step = 'frontend deps'; Result = 'FAIL'; Seconds = 0 }
    } else {
        Step 'frontend type-check' { & $npm --prefix $web run type-check }
        Step 'frontend unit test' { & $npm --prefix $web run test }
        if (-not $SkipBuild) {
            Step 'frontend build' { & $npm --prefix $web run build }
        } else {
            SkipStep 'frontend build' 'skipped by flag'
        }
    }
} else {
    SkipStep 'frontend all' 'skipped by flag'
}

# ---------- 汇总 ----------
Write-Host ""
Write-Host "================ SUMMARY ================" -ForegroundColor Cyan
$script:rows | Format-Table -AutoSize | Out-String | Write-Host
$passed = ($script:rows | Where-Object { $_.Result -eq 'PASS' }).Count
Write-Host ("passed {0} / failed {1} / skipped {2}" -f $passed, $script:failed, $script:skipped)

if ($script:failed -gt 0) {
    Write-Host "GATE FAILED - fix the steps marked FAIL before committing." -ForegroundColor Red
    exit 1
}
Write-Host "GATE PASSED" -ForegroundColor Green
exit 0
