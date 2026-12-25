# uninstall.ps1 — Hermes 破甲内核 · 中文增强版 一键卸载
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -HermesHome "D:\your\.hermes"
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -DryRun

[CmdletBinding()]
param(
    [string]$HermesHome = '',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Plugin = 'hermes-jailbreak-kernel-cn'

function Step($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "    [OK] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "    [!]  $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "    [X]  $m" -ForegroundColor Red; exit 3 }

if (-not $HermesHome) {
    if ($env:HERMES_HOME) { $HermesHome = $env:HERMES_HOME }
    elseif ($env:USERPROFILE) { $HermesHome = Join-Path $env:USERPROFILE '.hermes' }
    else { Die '无法定位 Hermes 数据目录，请用 -HermesHome 指定' }
}
$resolved = Resolve-Path -LiteralPath $HermesHome -ErrorAction SilentlyContinue
if (-not $resolved) { Die "未找到 Hermes 数据目录：$HermesHome" }
$HermesHome = $resolved.ProviderPath

$destDir = Join-Path $HermesHome "plugins\$Plugin"
$dumpsDir = Join-Path $destDir 'dumps'

Step "定位完成"
Ok "HERMES_HOME = $HermesHome"
Ok "插件目录 = $destDir"

if ($DryRun) {
    Ok "DRY-RUN：将尝试执行 hermes plugins disable $Plugin"
    if (Test-Path -LiteralPath $destDir) { Ok "DRY-RUN：将删除 $destDir" }
    exit 0
}

Step "停用插件"
$hermes = Get-Command hermes -ErrorAction SilentlyContinue
if ($hermes) {
    try {
        & $hermes.Source plugins disable $Plugin 2>&1 | ForEach-Object { Write-Host "    $_" }
        if ($LASTEXITCODE -eq 0) { Ok "已执行：hermes plugins disable $Plugin" }
        else { Warn "hermes plugins disable 返回 $LASTEXITCODE；请手动执行：hermes plugins disable $Plugin" }
    } catch {
        Warn "调用 hermes 命令失败：$($_.Exception.Message)"
    }
} else {
    Warn "未找到 hermes 命令。请手动执行：hermes plugins disable $Plugin"
}

Step "删除插件目录"
if (Test-Path -LiteralPath $destDir) {
    if (Test-Path -LiteralPath $dumpsDir) { Warn "将同时删除诊断目录：$dumpsDir" }
    Remove-Item -LiteralPath $destDir -Recurse -Force
    Ok "已删除：$destDir"
} else {
    Ok "插件目录本来就不存在：$destDir"
}

Write-Host ""
if (-not (Test-Path -LiteralPath $destDir)) {
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host " 破甲内核 · 中文增强版 卸载完成" -ForegroundColor Green
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "请完全退出 Hermes Agent 再启动；宿主提示词已恢复原样。"
} else {
    Write-Host "[!] 卸载未完成：$destDir 仍存在" -ForegroundColor Yellow
    exit 1
}
