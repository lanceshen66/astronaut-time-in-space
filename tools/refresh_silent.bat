@echo off
chcp 65001 >nul
cd /d "%~dp0.."
where python >nul 2>&1
if errorlevel 1 (
  echo [%DATE% %TIME%] FAIL 未找到 python 命令，跳过本次刷新 >> "%~dp0..\data\refresh.log"
  exit /b 1
)
python tools\refresh_silent.py
