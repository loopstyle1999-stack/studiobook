@echo off
rem ---------------------------------------------------------------------------
rem  StudioBook - start the server.
rem
rem  Double-click for this computer only. Run "start.bat lan" (or double-click
rem  start-lan.bat) to let other devices on the same Wi-Fi connect.
rem
rem  The first run creates .venv and installs Flask, so it needs a moment and
rem  an internet connection. Later runs start straight away.
rem ---------------------------------------------------------------------------
setlocal EnableExtensions
cd /d "%~dp0"

set "MODE=%~1"
set "STUDIOBOOK_DB=%~dp0studiobook.db"

if /i "%MODE%"=="lan" (
  set "STUDIOBOOK_HOST=0.0.0.0"
) else (
  if not defined STUDIOBOOK_HOST set "STUDIOBOOK_HOST=127.0.0.1"
)
if not defined PORT set "PORT=5000"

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
rem ---- 2. install the app the first time, or when Flask is missing ----------
".venv\Scripts\python.exe" -c "import flask" >nul 2>&1
if %errorlevel%==0 goto run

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

:run
echo.
echo   Sign-in page : http://127.0.0.1:%PORT%/login
if /i "%MODE%"=="lan" call :show_lan
echo.
echo   Keep this window open. Close it to stop the server.
echo.

rem open the browser once the server has had a moment to bind the port
if not defined STUDIOBOOK_NO_BROWSER start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:%PORT%/login"

".venv\Scripts\python.exe" -m studiobook.app

echo.
echo   Server stopped.
pause
exit /b 0

rem ---------------------------------------------------------------------------
:show_lan
set "LANIP="
for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -notlike '127.*' -and $_.IPAddress -notlike '169.254*' } | Select-Object -First 1).IPAddress" 2^>nul`) do set "LANIP=%%i"
if defined LANIP (
  echo   Same Wi-Fi   : http://%LANIP%:%PORT%/login
  echo.
  echo   Share that address. If others cannot open it, allow Python through
  echo   Windows Firewall for private networks when Windows asks.
) else (
  echo   Could not detect a LAN address. Run ipconfig to find this PC's IPv4.
)
exit /b 0
