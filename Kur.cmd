@echo off
chcp 65001 >nul
title Junior AI Restaurant kurulumu
if exist "%~dp0kur.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kur.ps1" %*
) else (
  echo Once zip'i bir klasore cikar, sonra o klasordeki Kur.cmd dosyasini ac.
)
pause
