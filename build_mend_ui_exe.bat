@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "NAME=MendSignalPublisherUI"
set "PYTHON_EXE="

call :resolve_python
if errorlevel 1 goto :fail

echo [build-mend-ui] Using Python: "%PYTHON_EXE%"
echo [build-mend-ui] Installing deps...
"%PYTHON_EXE%" -m pip install --upgrade pip wheel setuptools
if errorlevel 1 goto :fail
if exist "requirements.txt" (
  "%PYTHON_EXE%" -m pip install -r requirements.txt pyinstaller
) else (
  "%PYTHON_EXE%" -m pip install pyinstaller
)
if errorlevel 1 goto :fail

echo [build-mend-ui] Cleaning previous artifacts...
if exist "build\%NAME%" rd /s /q "build\%NAME%"
if exist "dist\%NAME%" rd /s /q "dist\%NAME%"
if exist "dist\%NAME%.exe" del /f /q "dist\%NAME%.exe"

echo [build-mend-ui] Running PyInstaller (onefile)...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean --windowed --onefile --name "%NAME%" ^
  --icon "assets\robo_opcoes_binarias.ico" ^
  --hidden-import robo_opcoes_binarias.mend_publisher ^
  --hidden-import robo_opcoes_binarias.mend_publisher_ui ^
  --hidden-import robo_opcoes_binarias.ui ^
  --hidden-import robo_opcoes_binarias.config ^
  --hidden-import robo_opcoes_binarias.logging_conf ^
  --hidden-import certifi ^
  --hidden-import PySide6.QtCore ^
  --hidden-import PySide6.QtGui ^
  --hidden-import PySide6.QtWidgets ^
  --collect-data certifi ^
  --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtWebEngineWidgets ^
  --exclude-module PySide6.QtWebEngineQuick ^
  --exclude-module PySide6.QtWebView ^
  --add-data "config.toml;." ^
  mend_publisher_ui_entry.py
if errorlevel 1 goto :fail

echo [build-mend-ui] Done. Output file: dist\%NAME%.exe
echo [build-mend-ui] Copie apenas o arquivo dist\%NAME%.exe para a VPS/cliente.
endlocal
exit /b 0

:resolve_python
if exist ".venv\Scripts\python.exe" (
  for %%I in (".venv\Scripts\python.exe") do set "PYTHON_EXE=%%~fI"
  exit /b 0
)

where /q py
if not errorlevel 1 (
  echo [build-mend-ui] Creating venv...
  py -3 -m venv .venv
  if not errorlevel 1 if exist ".venv\Scripts\python.exe" (
    for %%I in (".venv\Scripts\python.exe") do set "PYTHON_EXE=%%~fI"
    exit /b 0
  )
)

for /f "usebackq delims=" %%I in (`where python 2^>nul`) do (
  set "PYTHON_EXE=%%~fI"
  exit /b 0
)

echo [build-mend-ui] Python nao encontrado.
exit /b 1

:fail
echo.
echo [build-mend-ui] Falhou. Veja as mensagens acima.
echo [build-mend-ui] Se persistir, apague build\%NAME%, dist\%NAME% e dist\%NAME%.exe antes de tentar novamente.
endlocal
exit /b 1
