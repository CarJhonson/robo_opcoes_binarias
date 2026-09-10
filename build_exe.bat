@echo off
setlocal EnableExtensions
cd /d "%~dp0"

REM Build standalone single EXE with PyInstaller (Windows)
set "NAME=RoboOBManager"
set "PYTHON_EXE="

call :resolve_python
if errorlevel 1 goto :fail

echo [build] Using Python: "%PYTHON_EXE%"
echo [build] Installing deps...
"%PYTHON_EXE%" -m pip install --upgrade pip wheel setuptools
if errorlevel 1 goto :fail
if exist "requirements.txt" (
  "%PYTHON_EXE%" -m pip install -r requirements.txt pyinstaller
) else (
  "%PYTHON_EXE%" -m pip install pyinstaller
)
if errorlevel 1 goto :fail

echo [build] Installing iqoptionapi (no-deps; evita conflito com websocket-client)...
"%PYTHON_EXE%" -m pip install --no-deps "git+https://github.com/iqoptionapi/iqoptionapi.git"
if errorlevel 1 goto :fail
"%PYTHON_EXE%" -c "from iqoptionapi.stable_api import IQ_Option; print('[build] iqoptionapi OK')"
if errorlevel 1 goto :fail

echo [build] Cleaning previous artifacts...
if exist "build\%NAME%" rd /s /q "build\%NAME%"
if exist "dist\%NAME%" rd /s /q "dist\%NAME%"
if exist "dist\%NAME%.exe" del /f /q "dist\%NAME%.exe"

echo [build] Running PyInstaller (onefile via RoboOBManager.spec)...
"%PYTHON_EXE%" -m PyInstaller --noconfirm --clean "RoboOBManager.spec"
if errorlevel 1 goto :fail

echo [build] Done. Output file: dist\%NAME%.exe
echo [build] Copie apenas o arquivo dist\%NAME%.exe para a VPS/cliente.
endlocal
exit /b 0

:resolve_python
if exist ".venv\Scripts\python.exe" (
  for %%I in (".venv\Scripts\python.exe") do set "PYTHON_EXE=%%~fI"
  exit /b 0
)

where /q py
if not errorlevel 1 (
  echo [build] Creating venv...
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

echo [build] Python nao encontrado.
exit /b 1

:fail
echo.
echo [build] Falhou. Veja as mensagens acima.
echo [build] Se persistir, apague build\%NAME%, dist\%NAME% e dist\%NAME%.exe antes de tentar novamente.
endlocal
exit /b 1
