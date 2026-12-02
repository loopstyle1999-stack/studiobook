@echo off
rem ---------------------------------------------------------------------------
rem  StudioBook - double-click to start.
rem
rem    start.bat            this computer only
rem    start-lan.bat        same Wi-Fi: phones and other computers can connect
rem
rem  The first run creates .venv and installs Flask + segno, so it needs a
rem  moment and an internet connection. Later runs start straight away.
rem
rem  Nothing here needs a command line: the app opens in its own window.
rem ---------------------------------------------------------------------------
setlocal EnableExtensions
cd /d "%~dp0"
title StudioBook - close this window to stop

set "MODE=%~1"
set "STUDIOBOOK_DB=%~dp0studiobook.db"
set "LAUNCH="

if /i "%MODE%"=="lan" (
  set "STUDIOBOOK_HOST=0.0.0.0"
  set "LAUNCH=--lan"
) else (
  if not defined STUDIOBOOK_HOST set "STUDIOBOOK_HOST=127.0.0.1"
)
if defined PORT set "LAUNCH=%LAUNCH% --port %PORT%"
if defined STUDIOBOOK_NO_BROWSER set "LAUNCH=%LAUNCH% --no-window"

echo.
echo   StudioBook
echo   ----------

rem ---- 1. make sure there is a Python to build the environment with ----------
if exist ".venv\Scripts\python.exe" goto deps

rem Pick a Python 3.10+. "python" usually points at the newest install; the py
rem launcher often still defaults to an older one, so it is only a fallback and
rem every candidate has to prove its version first.
set "BOOTSTRAP="
set "CHECK=import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)"

python -c "%CHECK%" >nul 2>&1
if %errorlevel%==0 set "BOOTSTRAP=python"

if not defined BOOTSTRAP (
  for %%v in (3.13 3.12 3.11 3.10) do (
    if not defined BOOTSTRAP (
      py -%%v -c "%CHECK%" >nul 2>&1
      if not errorlevel 1 set "BOOTSTRAP=py -%%v"
    )
  )
)

if not defined BOOTSTRAP (
  py -3 -c "%CHECK%" >nul 2>&1
  if not errorlevel 1 set "BOOTSTRAP=py -3"
)

if not defined BOOTSTRAP (
  echo   Python 3.10 or newer is required, and the Python found on this PC is
  echo   older than that.
  echo.
  echo   Install 3.10+ from https://www.python.org/downloads/ and tick
  echo   "Add python.exe to PATH" during setup, then run this file again.
  echo.
  pause
  exit /b 1
)

echo   First run: creating a private environment in .venv ...
%BOOTSTRAP% -m venv .venv
if not exist ".venv\Scripts\python.exe" (
  echo   Could not create .venv with "%BOOTSTRAP%".
  pause
  exit /b 1
)

:deps
rem ---- 2. install the app the first time, or when a dependency is missing ----
".venv\Scripts\python.exe" -c "import flask, segno" >nul 2>&1
if %errorlevel%==0 goto firewall

echo   Installing dependencies ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -e .
if errorlevel 1 (
  echo.
  echo   Dependency install failed.
  echo   If the message above mentions a Python version, install Python 3.10+
  echo   from https://www.python.org/downloads/ and delete the .venv folder,
  echo   then run this file again. Otherwise check the internet connection.
  pause
  exit /b 1
)

:firewall
rem ---- 3. LAN mode: Windows must allow incoming connections, once ----------
if /i not "%MODE%"=="lan" goto run
if defined STUDIOBOOK_NO_FIREWALL goto run
netsh advfirewall firewall show rule name="StudioBook LAN" >nul 2>&1
if not errorlevel 1 goto run
echo   Windows will now ask once for permission to accept connections from
echo   this Wi-Fi. Choose Yes; the rule is remembered.
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~dp0allow-lan.bat' -Verb RunAs -Wait" >nul 2>&1

:run
echo.
echo   Starting StudioBook ...
echo.
".venv\Scripts\python.exe" -m studiobook.desktop %LAUNCH%

echo.
echo   StudioBook stopped.
pause
exit /b 0
