@echo off
rem ---------------------------------------------------------------------------
rem  Put a StudioBook icon on the desktop, so the app can be started like any
rem  other program. Run once; it only creates a shortcut, it copies nothing.
rem
rem  make-shortcut.bat --quiet   no pause (used by 开始使用.bat on first run)
rem ---------------------------------------------------------------------------
cd /d "%~dp0"
set "QUIET=%~1"

if not exist "%~dp0studiobook\static\icon.ico" (
  echo   Icon file is missing. Run start.bat once first, then try again.
  if /i not "%QUIET%"=="--quiet" pause
  exit /b 1
)

rem start-lan.bat, not start.bat: the desktop icon should let phones connect
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$path = Join-Path $desktop 'StudioBook.lnk';" ^
  "$shell = New-Object -ComObject WScript.Shell;" ^
  "$link = $shell.CreateShortcut($path);" ^
  "$link.TargetPath = '%~dp0start-lan.bat';" ^
  "$link.WorkingDirectory = '%~dp0';" ^
  "$link.IconLocation = '%~dp0studiobook\static\icon.ico';" ^
  "$link.Description = 'StudioBook - studio booking';" ^
  "$link.Save();" ^
  "Write-Host ('  Desktop icon ready: ' + $path)"

if /i "%QUIET%"=="--quiet" exit /b 0
echo.
pause
