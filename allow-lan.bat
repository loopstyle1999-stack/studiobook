@echo off
rem ---------------------------------------------------------------------------
rem  Allow StudioBook through the Windows firewall (private networks only).
rem
rem  start-lan.bat runs this automatically the first time. Run it by hand only
rem  if phones still cannot connect and you said No to the Windows prompt.
rem ---------------------------------------------------------------------------
cd /d "%~dp0"

net session >nul 2>&1
if errorlevel 1 (
  echo   Asking Windows for administrator permission ...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs -WorkingDirectory '%~dp0'"
  exit /b
)

echo.
echo   Allowing StudioBook on private networks ...
netsh advfirewall firewall delete rule name="StudioBook LAN" >nul 2>&1
netsh advfirewall firewall add rule name="StudioBook LAN" dir=in action=allow program="%~dp0.venv\Scripts\python.exe" profile=private enable=yes >nul
if errorlevel 1 (
  echo   Could not add the rule. Add it by hand in Windows Security ^> Firewall.
) else (
  echo   Done. Phones on the same Wi-Fi can connect now.
)
echo.
timeout /t 4 >nul
