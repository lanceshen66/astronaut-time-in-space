@echo off
chcp 65001 >nul
echo ============================================
echo   SPACETIME - 卸载每日自动刷新任务
echo ============================================
echo.
schtasks /Delete /TN "SPACETIME_DailyRefresh" /F
if errorlevel 1 (
  echo   未找到任务，或删除失败（可手动在「任务计划程序」里删除）。
) else (
  echo   [完成] 已卸载每日刷新任务。
)
echo.
pause
