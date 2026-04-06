@echo off
setlocal
cd /d "%~dp0"

REM Build standalone EXE with PyInstaller (Windows)
set NAME=RoboOBManager

if not exist ".venv\Scripts\python.exe" (
  echo [build] Creating venv...
  py -3 -m venv .venv
)

echo [build] Installing deps (showing output)...
".venv\Scripts\python.exe" -m pip install --upgrade pip wheel setuptools
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pip install -r requirements.txt pyinstaller
if errorlevel 1 goto :fail

echo [build] Cleaning previous dist/build...
if exist build rd /s /q build
if exist dist rd /s /q dist

set ICON=assets\robo_opcoes_binarias.ico
set ICONARG=
if exist "%ICON%" set ICONARG=--icon "%ICON%"

echo [build] Running PyInstaller...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --onefile --name "%NAME%" %ICONARG% ^
  --hidden-import websocket ^
  --hidden-import pysher ^
  --hidden-import mss ^
  --hidden-import numpy ^
  --hidden-import cv2 ^
  --hidden-import pytesseract ^
  --hidden-import requests ^
  --add-data "config.toml;." ^
  app_entry.py
if errorlevel 1 goto :fail

echo [build] Done. Output: dist\%NAME%.exe
echo Leve o arquivo dist\%NAME%.exe para o cliente.
endlocal
exit /b 0

:fail
echo.
echo [build] Falhou. Veja as mensagens acima. Se persistir:
echo   1) Apague a pasta .venv
echo   2) Rode novamente este script
echo   3) Ou rode manualmente:
echo      .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --windowed --name "%NAME%" %ICONARG% run_ui.pyw
endlocal
exit /b 1
