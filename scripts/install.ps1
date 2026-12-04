# dafeiyu-live-kit 一键安装：建 .venv、装依赖、生成 secrets.toml（不填密钥）
#
# 用法（在仓库根或任意位置都行）：
#   powershell -ExecutionPolicy Bypass -File scripts\install.ps1
#   pwsh -File scripts\install.ps1 -CheckOnly     # 只检查环境并打印计划，不真装
#   pwsh -File scripts\install.ps1 -Force         # 重建 .venv
#   pwsh -File scripts\install.ps1 -UpgradePip    # 顺带把 .venv 里的 pip 升级到最新
#   pwsh -File scripts\install.ps1 -IndexUrl https://pypi.tuna.tsinghua.edu.cn/simple
#                                                  # 国内网络慢时换镜像源（可选）
#
# 注意：默认不升级 pip。venv 自带的 pip 足够新；在某些中文路径/杀毒环境下
# `pip install --upgrade pip` 会卡住或异常退出，所以把这一步做成可选。
#
# 本脚本不写死任何密钥，也不上传任何东西。

[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$Force,
    [switch]$UpgradePip,
    [string]$IndexUrl = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Fail([string]$msg) {
    Write-Host "[错误] $msg" -ForegroundColor Red
    exit 1
}

Write-Host "== dafeiyu-live-kit 安装 =="
Write-Host "仓库根: $root"

if (-not (Test-Path (Join-Path $root "bot\requirements.txt"))) {
    Fail "找不到 bot\requirements.txt，确认在仓库里执行（scripts\install.ps1）"
}

# 1) 找 Python 3.11+
$pyExe = $null
$pyArg = @()
$cmd = Get-Command python -ErrorAction SilentlyContinue
if ($cmd) {
    $pyExe = $cmd.Source
} else {
    $cmd = Get-Command py -ErrorAction SilentlyContinue
    if ($cmd) {
        $pyExe = $cmd.Source
        $pyArg = @("-3")
    } else {
        Fail "没找到 Python。先装 Python 3.11+ 并勾选 Add Python to PATH。"
    }
}

$ver = & $pyExe @pyArg -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
if ($LASTEXITCODE -ne 0 -or -not $ver) {
    Fail "Python 起不来：$pyExe。确认安装完整后重试。"
}
$ver = $ver.Trim()
$parts = $ver.Split(".")
if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11)) {
    Fail "Python $ver 太旧，需要 3.11+（低版本没有 tomllib）"
}
Write-Host "[OK] Python $ver ($pyExe)"

# 2) 建 .venv（含半残 venv 的自愈）
$venvDir = Join-Path $root ".venv"
$venvPy = Join-Path $venvDir "Scripts\python.exe"

if ($root -match '[^\x00-\x7F]') {
    Write-Host "[提示] 仓库路径含中文/非 ASCII 字符。多数机器没问题；若 .venv 建不起来，" -ForegroundColor Yellow
    Write-Host "       把仓库移到纯英文路径（如 C:\dafeiyu-live-kit）再跑一次。" -ForegroundColor Yellow
}

function Test-VenvPip {
    param([string]$PythonExe)
    if (-not (Test-Path $PythonExe)) { return $false }
    try {
        & $PythonExe -m pip --version *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

if ($Force -and (Test-Path $venvDir)) {
    if ($CheckOnly) {
        Write-Host "[计划] 删除旧 .venv 重建"
    } else {
        Write-Host "[..] 重建 .venv"
        Remove-Item -LiteralPath $venvDir -Recurse -Force
    }
}
if ((Test-Path $venvDir) -and -not (Test-VenvPip $venvPy)) {
    if ($CheckOnly) {
        Write-Host "[计划] .venv 不完整（没有 pip），删除后重建"
    } else {
        Write-Host "[..] 检测到 .venv 不完整（没有 pip），删除后重建"
        Remove-Item -LiteralPath $venvDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
if (-not (Test-Path $venvPy)) {
    if ($CheckOnly) {
        Write-Host "[计划] $pyExe -m venv .venv"
    } else {
        Write-Host "[..] 建 .venv（首次要几十秒）"
        & $pyExe @pyArg -m venv .venv
        if (-not (Test-VenvPip $venvPy)) {
            # 中文路径 / 杀软偶尔会让 venv launcher 复制失败，导致没 pip。
            # 回退：先建不带 pip 的 venv，再用 ensurepip 补上。
            Write-Host "[..] 首次创建不完整，回退到 --without-pip + ensurepip 重建"
            if (Test-Path $venvDir) {
                Remove-Item -LiteralPath $venvDir -Recurse -Force -ErrorAction SilentlyContinue
            }
            & $pyExe @pyArg -m venv --without-pip .venv
            & $venvPy -m ensurepip --upgrade
        }
        if (-not (Test-VenvPip $venvPy)) {
            Fail ("`.venv` 创建失败（中文路径 / 杀软拦截 / 磁盘空间）。" +
                  "把仓库移到纯英文路径（如 C:\dafeiyu-live-kit）后重试，或直接用系统 Python 装依赖。")
        }
    }
} else {
    Write-Host "[OK] .venv 已存在"
}

# pip 公共参数；国内网络慢可加 -IndexUrl https://pypi.tuna.tsinghua.edu.cn/simple
$pipCommon = @("--disable-pip-version-check", "--timeout", "30", "--retries", "3",
               "--prefer-binary", "--progress-bar", "off")
if ($IndexUrl) { $pipCommon += @("--index-url", $IndexUrl) }

# 3) 装依赖
if ($CheckOnly) {
    if ($UpgradePip) {
        Write-Host "[计划] .venv\Scripts\python.exe -m pip install --upgrade pip $($pipCommon -join ' ')"
    } else {
        Write-Host "[计划] 跳过 pip 自升级（默认；要升加 -UpgradePip）"
    }
    Write-Host "[计划] .venv\Scripts\python.exe -m pip install -r bot\requirements.txt $($pipCommon -join ' ')"
} else {
    if (-not (Test-Path $venvPy)) {
        Fail ".venv 不存在，先去掉 -CheckOnly 重新跑一次"
    }
    if ($UpgradePip) {
        Write-Host "[..] 升级 pip（可选；失败/超时都不挡后面的依赖安装）"
        & $venvPy -m pip install --upgrade pip @pipCommon
    } else {
        $pipVer = & $venvPy -m pip --version 2>$null
        Write-Host "[..] 用 .venv 自带的 pip（跳过自升级；要升加 -UpgradePip）：$pipVer"
    }
    Write-Host "[..] 安装依赖（openai / httpx / sounddevice / numpy / bilibili-api-python / aiohttp / pytest）"
    & $venvPy -m pip install -r bot\requirements.txt @pipCommon
    if ($LASTEXITCODE -ne 0) {
        Fail ("依赖安装失败，检查网络/代理后重试：.venv\Scripts\python.exe -m pip install -r bot\requirements.txt" +
              "。若报 PermissionError/拒绝访问（尤其写 AppData\Local\Temp 被拒），说明当前终端被沙箱/安全软件限制了临时目录，" +
              "换一个普通 PowerShell 窗口重跑本脚本；国内网络慢可加 -IndexUrl 换镜像。")
    }
    Write-Host "[OK] 依赖装完"
}

# 4) 生成 secrets.toml（不覆盖已有的）
$secrets = Join-Path $root "secrets.toml"
$example = Join-Path $root "config\config.example.toml"
if (Test-Path $secrets) {
    Write-Host "[OK] secrets.toml 已存在，不覆盖"
} elseif ($CheckOnly) {
    Write-Host "[计划] 复制 config\config.example.toml -> secrets.toml"
} else {
    if (-not (Test-Path $example)) {
        Fail "找不到 config\config.example.toml"
    }
    Copy-Item -LiteralPath $example -Destination $secrets
    Write-Host "[OK] 已生成 secrets.toml（下一步填密钥）"
}

Write-Host ""
Write-Host "下一步："
Write-Host "  1. 导入大肥鱼模型（必须一次）："
Write-Host "     先从 B 站 BV1KmxY66EZ3 下载并解压，再运行："
Write-Host "     powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source `"模型文件夹`""
Write-Host "     或：-Source `"$env:USERPROFILE\大肥鱼插件\model\DeepSeek`""
Write-Host "  2. 填密钥：notepad secrets.toml   （DEEPSEEK_API_KEY / DOUBAO_API_KEY，可选 B 站登录态）"
Write-Host "  3. 体检：  .venv\Scripts\python.exe scripts\check_env.py"
Write-Host "  4. 形象：  scripts\run_avatar.ps1"
Write-Host "  5. 弹幕：  scripts\run_chat.ps1"
Write-Host ""
Write-Host "提醒：画面请常驻 AI 标识，并保留真人接管能力。"

if (-not $CheckOnly) {
    Write-Host ""
    Write-Host "== 顺手做一次体检 =="
    & $venvPy scripts\check_env.py
}

exit 0
