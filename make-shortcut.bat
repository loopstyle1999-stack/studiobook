@echo off
rem ---------------------------------------------------------------------------
rem  Put a StudioBook icon on the desktop, so the app can be started like any
rem  other program. Run once; it only creates a shortcut, it copies nothing.
rem ---------------------------------------------------------------------------
cd /d "%~dp0"

if not exist "%~dp0studiobook\static\icon.ico" (
  echo   Icon file is missing. Run start.bat once first, then try again.
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$desktop = [Environment]::GetFolderPath('Desktop');" ^
  "$path = Join-Path $desktop 'StudioBook.lnk';" ^
  "$shell = New-Object -ComObject WScript.Shell;" ^
  "$link = $shell.CreateShortcut($path);" ^
  "$link.TargetPath = '%~dp0start.bat';" ^
  "$link.WorkingDirectory = '%~dp0';" ^
  "$link.IconLocation = '%~dp0studiobook\static\icon.ico';" ^
  "$link.Description = 'StudioBook - studio booking';" ^
  "$link.Save();" ^
  "Write-Host ''; Write-Host ('  Shortcut created: ' + $path)"

echo.
pause
