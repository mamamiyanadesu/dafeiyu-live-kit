# 启动弹幕聊天守护进程：读弹幕 -> DeepSeek -> TTS -> Live2D
#
# 用法：
#   scripts\run_chat.ps1                     # 房间/音色/音量都读 config/live.json
#   scripts\run_chat.ps1 -ChatArgs "--voice","off"        # 只记录不出声
#   scripts\run_chat.ps1 -ChatArgs "--help"               # 看全部参数
#
# 需要先跑 scripts\install.ps1，并在 secrets.toml / 环境变量里配好密钥。

[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ChatArgs
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $py = "python"
    Write-Host "[提示] 没找到 .venv，改用系统 Python（首次部署先跑 scripts\install.ps1）"
}

if (-not (Test-Path (Join-Path $root "bot\chat_daemon.py"))) {
    Write-Host "[错误] 缺少 bot\chat_daemon.py —— 确认仓库完整" -ForegroundColor Red
    exit 1
}

Write-Host "[聊天] 启动 bot\chat_daemon.py（房间里只留一个进程）"

& $py "bot\chat_daemon.py" @ChatArgs
exit $LASTEXITCODE
