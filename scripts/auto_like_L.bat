@echo off
title Auto-Like (tecla L)
cd /d "%~dp0"
echo.
echo Clique na live em ate 3 segundos...
echo Para parar: F8 ou ESC
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0auto_like_L.ps1" %*
pause
