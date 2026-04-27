@echo off
setlocal
cd /d "%~dp0"

set NAME=MendSignalPublisher

if not exist ".venv\Scripts\python.exe" (
  echo [build-mend] Creating venv...
  py -3 -m venv .venv
)

echo [build-mend] Installing PyInstaller...
".venv\Scripts\python.exe" -m pip install --upgrade pip wheel setuptools pyinstaller
if errorlevel 1 goto :fail

echo [build-mend] Cleaning previous dist/build...
if exist build rd /s /q build
if exist dist rd /s /q dist

echo [build-mend] Running PyInstaller...
".venv\Scripts\python.exe" -m PyInstaller MendSignalPublisher.spec -y
if errorlevel 1 goto :fail

echo [build-mend] Done. Output: dist\%NAME%.exe
endlocal
exit /b 0

:fail
echo.
echo [build-mend] Falhou. Veja as mensagens acima.
endlocal
exit /b 1
