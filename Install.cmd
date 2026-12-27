@echo off
rem Opens the setup window: setup\windows.ps1
if exist "%~dp0setup\windows.ps1" (
  start "" /min conhost.exe powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0setup\windows.ps1" %*
) else (
  title Junior AI Restaurant
  echo.
  echo   Please extract the zip file first:
  echo.
  echo   1. Close this window.
  echo   2. Right-click the zip file you downloaded and choose "Extract All".
  echo   3. Open the new folder and double-click Install.
  echo.
  pause
)
