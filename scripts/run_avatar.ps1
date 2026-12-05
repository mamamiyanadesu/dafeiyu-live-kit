# 启动直播形象
#
# 默认按 config/live.json 的 avatar.renderer 走：
#   plugin = 大肥鱼桌宠插件（Cubism 5 Native，推荐；没有网页服务）
#   web    = 旧网页播放器（仅适合 Cubism 4 模型）
#
# 用法：
#   scripts\run_avatar.ps1
#   $env:LIVE2D_PORT="8792"; scripts\run_avatar.ps1   # 仅 web 模式

[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$AvatarArgs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$live = @{}
try { $live = Get-Content (Join-Path $root "config\live.json") -Raw -Encoding UTF8 | ConvertFrom-Json } catch {}
$avatar = if ($live.avatar) { $live.avatar } else { [pscustomobject]@{} }
$renderer = if ($avatar.renderer) { [string]$avatar.renderer } else { "plugin" }

if ($renderer -eq "plugin") {
    $dir = if ($avatar.plugin_dir) { [string]$avatar.plugin_dir } else { Join-Path $env:USERPROFILE "大肥鱼插件" }
    $api = if ($avatar.plugin_api) { [string]$avatar.plugin_api } else { Join-Path $dir "api.json" }
    $exe = Join-Path $dir "bin\FishPet.exe"
    Write-Host "[形象] 渲染方式：大肥鱼桌宠插件（Cubism 5）"
    if (-not (Test-Path $exe)) {
        Write-Host "[错误] 没找到 $exe" -ForegroundColor Red
        Write-Host "  先按桌宠插件自己的 AGENTS.md 安装/编译；或把 config/live.json 的 avatar.renderer 改成 web 用旧播放器。" -ForegroundColor Yellow
        exit 1
    }
    $running = Get-Process FishPet -ErrorAction SilentlyContinue
    if (-not $running) {
        Write-Host "[..] 启动桌宠：$exe"
        Start-Process -FilePath $exe -WorkingDirectory $dir
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Milliseconds 500
            if (Test-Path $api) { break }
        }
    } else {
        Write-Host "[OK] 桌宠已经在运行"
    }
    if (-not (Test-Path $api)) {
        Write-Host "[错误] 没找到 $api（桌宠启动后会生成）" -ForegroundColor Red
        exit 1
    }
    Write-Host "[OK] 接口：$api"
    Write-Host "[形象] OBS：窗口/游戏采集 FishPet 窗口，勾选透明；详见 docs\05-Live2D形象.md"
    exit 0
}

# ----- 旧网页播放器（Cubism 4 模型）-----
$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
    Write-Host "[提示] 没找到 .venv，改用系统 Python（首次部署先跑 scripts\install.ps1）"
}
$serve = Join-Path $root "avatar\serve.py"
if (-not (Test-Path $serve)) {
    Write-Host "[错误] 缺少 avatar\serve.py" -ForegroundColor Red
    exit 1
}
$port = "8791"
if ($env:LIVE2D_PORT) { $port = $env:LIVE2D_PORT }
Write-Host "[形象] 旧网页播放器：http://127.0.0.1:$port/avatar/index.html"
Write-Host "[形象] OBS：http://127.0.0.1:$port/avatar/index.html?obs=1&bridge=1"
& $py "avatar\serve.py" @AvatarArgs
exit $LASTEXITCODE
