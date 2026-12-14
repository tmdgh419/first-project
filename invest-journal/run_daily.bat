@echo off
rem Daily investment journal - run by Windows Task Scheduler after market close
chcp 65001 >nul
set PYTHONUTF8=1
cd /d "%~dp0"
if not exist logs mkdir logs
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set TODAY=%%i

python scripts\collect.py --date %TODAY% > logs\%TODAY%_collect.log 2>&1
if errorlevel 2 (
  echo %TODAY% market closed or no price data>> logs\holidays.log
  exit /b 0
)
if errorlevel 1 exit /b 1

claude -p "Today is %TODAY%. Write today's investment journal following CLAUDE.md. data/daily/%TODAY%.json is already prepared. Answer and write in Korean." > logs\%TODAY%_claude.log 2>&1
