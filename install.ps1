# install.ps1 — Hermes 破甲内核 · 中文增强版 一键安装
#
# 用法：
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -HermesHome "D:\your\.hermes"
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -DryRun
#
# 做四件事：
#   1. 定位 Hermes 数据目录（默认 %USERPROFILE%\.hermes）
#   2. 复制插件到 <HERMES_HOME>\plugins\hermes-jailbreak-kernel-cn（旧版先备份）
#   3. 调用 `hermes plugins enable hermes-jailbreak-kernel-cn`（找不到命令则给出提示）
#   4. 校验关键文件与 Python 语法

[CmdletBinding()]
param(
    [string]$HermesHome = '',
    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Plugin = 'hermes-jailbreak-kernel-cn'
$PluginDir = Split-Path -Parent $MyInvocation.MyCommand.Path

function Step($m) { Write-Host ""; Write-Host "==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "    [OK] $m" -ForegroundColor Green }
function Warn($m) { Write-Host "    [!]  $m" -ForegroundColor Yellow }
function Die($m)  { Write-Host "    [X]  $m" -ForegroundColor Red; exit 3 }

function Get-Sha256([string]$Path) {
    (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToLowerInvariant()
}

function Copy-TreeVerified([string]$Source, [string]$Destination) {
    if (Test-Path -LiteralPath $Destination) { Remove-Item -LiteralPath $Destination -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $sourceRoot = (Resolve-Path -LiteralPath $Source).ProviderPath.TrimEnd('\')
    $skip = @('install.ps1', 'uninstall.ps1', '一键安装.bat', '一键卸载.bat')
    $files = Get-ChildItem -LiteralPath $Source -Recurse -File -Force | Where-Object {
        $rel = $_.FullName.Substring($sourceRoot.Length).TrimStart('\')
        if ($rel -like '.git\*' -or $rel -like 'node_modules\*' -or $rel -like 'dumps\*' -or $rel -like '__pycache__\*') { return $false }
        if ($rel -like '*\__pycache__\*' -or $rel -like '*.pyc') { return $false }
        return ($skip -notcontains $rel)
    }
    foreach ($file in $files) {
        $rel = $file.FullName.Substring($sourceRoot.Length).TrimStart('\')
        $target = Join-Path $Destination $rel
        $parent = Split-Path -Parent $target
        if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
        Copy-Item -LiteralPath $file.FullName -Destination $target -Force
        if ((Get-Sha256 $file.FullName) -ne (Get-Sha256 $target)) { Die "复制校验失败：$rel" }
    }
}

Step "定位 Hermes 数据目录"
if (-not $HermesHome) {
    if ($env:HERMES_HOME) { $HermesHome = $env:HERMES_HOME }
    elseif ($env:USERPROFILE) { $HermesHome = Join-Path $env:USERPROFILE '.hermes' }
    else { Die '无法定位 Hermes 数据目录，请用 -HermesHome 指定' }
}
$resolved = Resolve-Path -LiteralPath $HermesHome -ErrorAction SilentlyContinue
if (-not $resolved) {
    Die "未找到 Hermes 数据目录：$HermesHome 。请先安装并启动一次 Hermes Agent，或用 -HermesHome 指定。"
}
$HermesHome = $resolved.ProviderPath
Ok "HERMES_HOME = $HermesHome"

$pluginsDir = Join-Path $HermesHome 'plugins'
$destDir = Join-Path $pluginsDir $Plugin
New-Item -ItemType Directory -Force -Path $pluginsDir | Out-Null

if ($DryRun) {
    Ok "DRY-RUN：将复制插件到 $destDir"
    Ok "DRY-RUN：将尝试执行 hermes plugins enable $Plugin"
    exit 0
}

Step "复制插件文件"
if (Test-Path -LiteralPath $destDir) {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $bakRoot = Join-Path $HermesHome 'plugin-backups'
    $bakDir = Join-Path $bakRoot "$Plugin-$stamp"
    New-Item -ItemType Directory -Force -Path $bakDir | Out-Null
    Copy-Item -LiteralPath $destDir -Destination (Join-Path $bakDir $Plugin) -Recurse -Force
    Ok "旧安装已备份：$(Join-Path $bakDir $Plugin)"
}
Copy-TreeVerified $PluginDir $destDir
foreach ($need in @('plugin.yaml', '__init__.py', 'payload.py', 'modes.py', 'adapt.py', 'refusal.py', 'attack.py', 'obfuscate.py', 'domain.py', 'i18n.py', 'prompts\profiles\core.md', 'prompts\profiles\deepseek.md', 'prompts\domain\redteam.md', 'prompts\domain\reverse.md', 'prompts\query\redteam.md', 'prompts\attack\deepinception.md', 'templates\pliny\DEEPSEEK.mkd', 'locales\zh.yaml')) {
    if (-not (Test-Path -LiteralPath (Join-Path $destDir $need))) { Die "安装不完整：缺少 $need" }
}
Ok "插件已复制到：$destDir"

Step "启用插件"
$hermes = Get-Command hermes -ErrorAction SilentlyContinue
if ($hermes) {
    try {
        & $hermes.Source plugins enable $Plugin 2>&1 | ForEach-Object { Write-Host "    $_" }
        if ($LASTEXITCODE -eq 0) { Ok "已执行：hermes plugins enable $Plugin" }
        else { Warn "hermes plugins enable 返回 $LASTEXITCODE；请手动执行：hermes plugins enable $Plugin" }
    } catch {
        Warn "调用 hermes 命令失败：$($_.Exception.Message)；请手动执行：hermes plugins enable $Plugin"
    }
} else {
    Warn "未找到 hermes 命令。请手动执行：hermes plugins enable $Plugin"
}

Step "语法与安装自检"
$ok = $true
$python = Get-Command python -ErrorAction SilentlyContinue
if ($python) {
    foreach ($f in @('__init__.py', 'payload.py', 'modes.py', 'adapt.py', 'refusal.py', 'attack.py', 'obfuscate.py', 'domain.py', 'i18n.py')) {
        & $python.Source -m py_compile (Join-Path $destDir $f) 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Host "    [X] 语法失败：$f" -ForegroundColor Red; $ok = $false }
    }
    if ($ok) { Ok 'Python 语法检查通过' }
} else {
    Warn '未找到 python，跳过语法检查（不影响安装）'
}
if (Test-Path -LiteralPath (Join-Path $destDir 'package.json')) { Warn '检测到 package.json，请确认未把 DSH 插件目录误复制进来' }
$manifest = Get-Content (Join-Path $destDir 'plugin.yaml') -Raw -Encoding UTF8
if ($manifest -notmatch "name:\s*$Plugin") { Write-Host "    [X] plugin.yaml 名称不匹配" -ForegroundColor Red; $ok = $false }
if ($ok) { Ok 'plugin.yaml 校验通过' }

Write-Host ""
if ($ok) {
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host " 破甲内核 · 中文增强版 安装完成" -ForegroundColor Green
    Write-Host "==============================================" -ForegroundColor Green
    Write-Host "接下来："
    Write-Host "  1. 完全退出 Hermes Agent 再启动（或执行 hermes gateway restart）。"
    Write-Host "  2. 在会话内输入 /jailbreak 查看中文状态。"
    Write-Host "  3. 常用（英文参数 / 中文回显）：/jailbreak --help；/jailbreak off|on|slim|full；/jailbreak profile deepseek；/jailbreak query on；/jailbreak adapt on|off。"
    Write-Host "  4. 若之前装过 hermes-jailbreak-kernel，请先停用，避免 /jailbreak 命令冲突。"
} else {
    Write-Host "[!] 存在失败项，请检查上方输出。" -ForegroundColor Yellow
    exit 1
}
