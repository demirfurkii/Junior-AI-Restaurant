@echo off
chcp 65001 >nul
title Junior AI Restaurant setup
if exist "%~dp0install.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
) else (
  echo Extract the zip to a folder first, then open Install.cmd in that folder.
)
pause
