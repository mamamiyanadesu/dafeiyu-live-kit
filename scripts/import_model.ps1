# 导入「大肥鱼（DeepSeek-chan）」Live2D 模型（仅本地使用，不提交到仓库）
#
# 为什么不在仓库里直接带模型：作者的使用须知明确禁止重新分发完整模型文件。
# 请从作者发布页获取：
#   B 站视频 BV1KmxY66EZ3（工房 0.1 / 群公告网盘）—— 神宫凉子 发布
#   原画/拆分：神宫凉子；Live2D 建模：霓虹猫_NeonNeko
#
# 用法：
#   powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source "D:\下载\DeepSeek"
#   powershell ... -Source "C:\Users\你\大肥鱼插件\model\DeepSeek"
# 不带 -Source 时会自动找几个常见位置。
#
# 它会：
#   1. 把模型文件夹复制到 avatar\model\DaFeiYu\
#   2. 生成网页播放器用的 大肥鱼.web.model3.json（不修改原 model3.json）
#   3. 打印署名和条款摘要
#
# 本脚本不下载任何东西，也不上传任何东西。

[CmdletBinding()]
param(
    [string]$Source = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$dest = Join-Path $root "avatar\model\DaFeiYu"

if (-not $Source) {
    $candidates = @(
        (Join-Path $env:USERPROFILE "大肥鱼插件\model\DeepSeek"),
        (Join-Path $root "model_download\DeepSeek"),
        (Join-Path $root "avatar\model\_download\DeepSeek")
    )
    foreach ($c in $candidates) {
        if (Test-Path (Join-Path $c "大肥鱼.model3.json")) { $Source = $c; break }
    }
}

if (-not $Source -or -not (Test-Path $Source)) {
    Write-Host "[错误] 没找到模型文件夹。" -ForegroundColor Red
    Write-Host "  请从作者发布页下载（B 站 BV1KmxY66EZ3 / 工房 / 群公告网盘），解压后运行：" -ForegroundColor Yellow
    Write-Host "    powershell -ExecutionPolicy Bypass -File .\scripts\import_model.ps1 -Source `"解压后的模型文件夹`"" -ForegroundColor Yellow
    Write-Host "  需要文件夹里有 大肥鱼.model3.json / 大肥鱼.moc3 / 大肥鱼.4096\。" -ForegroundColor Yellow
    exit 1
}

if (-not (Test-Path (Join-Path $Source "大肥鱼.model3.json"))) {
    Write-Host "[错误] $Source 里没有 大肥鱼.model3.json，确认选的是模型文件夹而不是它的上级目录。" -ForegroundColor Red
    exit 1
}

Write-Host "[..] 从 $Source 复制模型到 $dest"
if ((Test-Path $dest) -and $Force) {
    Write-Host "[..] -Force：覆盖已有模型文件（保留 README.md / web 配置）"
}
New-Item -ItemType Directory -Force -Path $dest | Out-Null
# 只复制模型本体；README / web 配置保留仓库自己的版本
robocopy $Source $dest /E /XF "README.md" "大肥鱼.web.model3.json" /NFL /NDL /NJH /NJS /NP | Out-Null
if ($LASTEXITCODE -ge 8) {
    Write-Host "[错误] 复制失败（robocopy 退出码 $LASTEXITCODE）" -ForegroundColor Red
    exit 1
}

$py = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = "python" }
& $py "tools\make_web_model.py" --model-dir $dest
if ($LASTEXITCODE -ne 0) {
    Write-Host "[错误] 生成网页 model3.json 失败。" -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "[OK] 模型已导入：$dest" -ForegroundColor Green
Write-Host ""
Write-Host "署名（公开使用请保留）："
Write-Host "  模型：DeepSeek-chan（大肥鱼）"
Write-Host "  原画/拆分：神宫凉子"
Write-Host "  Live2D 建模：霓虹猫_NeonNeko"
Write-Host "  来源：B 站 BV1KmxY66EZ3（神宫凉子免费配布）"
Write-Host ""
Write-Host "条款摘要：允许个人直播/视频及平台收益、允许二创（需署名）；"
Write-Host "禁止二次销售、禁止重新分发完整模型文件、禁止冒充作者。"
Write-Host "模型文件只在本地，本仓库不会提交它们。"
exit 0
