@echo off
chcp 65001 >nul
rem Repo root is the parent of this script's folder (avatar/).
cd /d "%~dp0.."
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8791/avatar/index.html"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" "avatar\serve.py"
) else (
    python "avatar\serve.py"
)
