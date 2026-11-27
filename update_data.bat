@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   SPACETIME - 更新航天员数据快照
echo ============================================
echo.
echo   正在分段下载 Supercluster ADB 全量数据...
echo   通常需要 1-2 分钟，请保持窗口打开。
echo.

where python >nul 2>&1
if errorlevel 1 (
  echo   [错误] 未找到 python 命令。
  echo          请先安装 Python 3.9+ 并勾选 "Add Python to PATH"。
  echo.
  pause
  exit /b 1
)

python tools\update_data.py
if errorlevel 1 (
  echo.
  echo   [失败] 更新未完成，已有 data.js 保持不变。
  echo   可稍后重试，或检查网络后重新运行本脚本。
) else (
  echo.
  echo   [完成] 数据已更新，请刷新看板页面。
)

echo.
pause
