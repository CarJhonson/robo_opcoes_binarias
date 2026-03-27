@echo off
setlocal
cd /d "%~dp0"

if not exist "dist\RoboOBManager\RoboOBManager.exe" (
  echo [installer] EXE nao encontrado. Execute primeiro build_exe.bat
  exit /b 1
)

where /q ISCC.exe
if errorlevel 1 (
  echo [installer] Inno Setup (ISCC.exe) nao encontrado no PATH.
  echo Instale: https://jrsoftware.org/isinfo.php e marque "Add to PATH".
  exit /b 1
)

ISCC.exe installer.iss
if errorlevel 1 (
  echo [installer] Falha ao gerar instalador.
  exit /b 1
)

echo [installer] OK. Arquivo gerado em dist\RoboOBInstaller.exe
endlocal

