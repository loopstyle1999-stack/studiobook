@echo off
rem ---------------------------------------------------------------------------
rem  The only file you need to double-click.
rem
rem  1. first run: creates a private environment and installs what it needs
rem     (needs internet, once)
rem  2. puts a StudioBook icon on the desktop, so next time is one double-click
rem  3. starts in LAN mode, so phones on the same Wi-Fi can book too
rem
rem  Prefer this computer only? Use start.bat instead. Nothing else is required.
rem ---------------------------------------------------------------------------
setlocal EnableExtensions
cd /d "%~dp0"
title StudioBook

set "DESKTOP=%USERPROFILE%\Desktop"
if defined OneDrive if exist "%OneDrive%\Desktop" set "DESKTOP=%OneDrive%\Desktop"

if not exist "%DESKTOP%\StudioBook.lnk" (
  call "%~dp0make-shortcut.bat" --quiet
)

call "%~dp0start-lan.bat"
