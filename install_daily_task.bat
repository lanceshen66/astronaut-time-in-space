@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ============================================
echo   SPACETIME - 注册每日自动刷新任务
echo ============================================
echo.
echo   任务名 : SPACETIME_DailyRefresh
echo   时间   : 每天 09:00
echo   动作   : 静默运行 tools\refresh_silent.py
echo            日志写入 data\refresh.log
echo.
echo   注意: 定时任务在本机执行，电脑需处于开机状态。
echo         关机/休眠会漏跑，可事后双击 update_data.bat 补跑。
echo.

schtasks /Query /TN "SPACETIME_DailyRefresh" >nul 2>&1
if not errorlevel 1 (
  echo   检测到同名任务已存在，将覆盖更新。
)

schtasks /Create /TN "SPACETIME_DailyRefresh" /TR "\"%~dp0tools\refresh_silent.bat\"" /SC DAILY /ST 09:00 /F
if errorlevel 1 (
  echo.
  echo   [失败] 注册未完成。可尝试以管理员身份运行本脚本。
) else (
  echo.
  echo   [完成] 已注册。卸载请双击 uninstall_daily_task.bat
  echo          立即测试可运行: schtasks /Run /TN "SPACETIME_DailyRefresh"
)
echo.
pause
