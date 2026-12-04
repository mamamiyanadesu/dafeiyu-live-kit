# 启动 Live2D 形象网页服务（端口默认 8791，仓库根为静态根目录）
#
# 用法：
#   scripts\run_avatar.ps1
#   set LIVE2D_PORT=8792 && scripts\run_avatar.ps1
#
# 打开 http://127.0.0.1:8791/avatar/index.html
# OBS 浏览器源：http://127.0.0.1:8791/avatar/index.html?obs=1&bridge=1

[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$AvatarArgs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
    Write-Host "[提示] 没找到 .venv，改用系统 Python（首次部署先跑 scripts\install.ps1）"
}

$serve = Join-Path $root "avatar\serve.py"
if (-not (Test-Path $serve)) {
    Write-Host "[错误] 缺少 avatar\serve.py —— 形象文件还没放进来（见 docs\05-Live2D形象.md）" -ForegroundColor Red
    exit 1
}

$port = "8791"
if ($env:LIVE2D_PORT) { $port = $env:LIVE2D_PORT }

Write-Host "[形象] 页面  http://127.0.0.1:$port/avatar/index.html"
Write-Host "[形象] OBS   http://127.0.0.1:$port/avatar/index.html?obs=1&bridge=1"
Write-Host "[形象] Ctrl+C 退出"

& $py "avatar\serve.py" @AvatarArgs
exit $LASTEXITCODE
