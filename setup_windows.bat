@echo off
:: ─────────────────────────────────────────────
::  Internet Speed Monitor — Windows Setup
:: ─────────────────────────────────────────────
setlocal EnableExtensions
set "DIR=%~dp0"

echo.
echo  Internet Speed Monitor — Windows Setup
echo  ───────────────────────────────────────

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Python not found. Install from https://python.org
  pause & exit /b 1
)
for /f "tokens=*" %%i in ('python --version') do echo [OK] %%i

:: Install dependencies
echo.
echo [INFO] Installing Python dependencies...
python -m pip install --upgrade pip -q
python -m pip install -r "%DIR%requirements.txt" -q
echo [OK] Dependencies installed

:: Ask about Task Scheduler auto-start
echo.
set /p AUTO=Auto-start monitor on Windows startup? (y/n): 
if /i "%AUTO%"=="y" (
  schtasks /create /tn "InternetSpeedMonitor" ^
    /tr "python \"%DIR%monitor.py\"" ^
    /sc onlogon /rl highest /f >nul 2>&1
  if errorlevel 1 (
    echo [WARN] Could not create scheduled task. Run as Administrator to enable auto-start.
  ) else (
    echo [OK] Auto-start configured in Task Scheduler
  )
)

echo.
echo  ───────────────────────────────────────
echo  [OK] Setup complete!
echo.
echo  To start the monitor:
echo     python "%DIR%monitor.py"
echo.
echo  Open dashboard:
echo     http://localhost:5000
echo.

set /p START=Start the monitor now? (y/n): 
if /i "%START%"=="y" (
  cd /d "%DIR%"
  python monitor.py
)
pause
