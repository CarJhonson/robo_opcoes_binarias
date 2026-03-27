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
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --name "%NAME%" %ICONARG% ^
  --hidden-import websocket ^
  --hidden-import mss ^
  --hidden-import numpy ^
  --hidden-import cv2 ^
  app_entry.py
if errorlevel 1 goto :fail

echo [build] Copying config.toml and helper scripts...
if exist "dist\%NAME%" (
  copy /y "config.toml" "dist\%NAME%\config.toml" >nul
  copy /y "criar_atalho_ui.vbs" "dist\%NAME%\criar_atalho_ui.vbs" >nul
)

echo [build] Done. Output: dist\%NAME%\
echo Abra o dist\%NAME%\%NAME%.exe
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
