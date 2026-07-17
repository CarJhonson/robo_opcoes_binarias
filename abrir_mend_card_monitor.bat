@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "CDP_PORT=9222"
set "SITE_URL=https://mendindicador.com"
set "CHROME_PROFILE=%LOCALAPDATA%\MendCardMonitorChrome"

echo.
echo === MEND Card Monitor (DOM) ===
echo.

rem --- Localiza o Chrome ---
set "CHROME_EXE="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" (
  set "CHROME_EXE=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
)
if not defined CHROME_EXE if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" (
  set "CHROME_EXE=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
)
if not defined CHROME_EXE if exist "%LocalAppData%\Google\Chrome\Application\chrome.exe" (
  set "CHROME_EXE=%LocalAppData%\Google\Chrome\Application\chrome.exe"
)
if not defined CHROME_EXE (
  echo [ERRO] Google Chrome nao encontrado.
  pause
  exit /b 1
)

rem --- Verifica se o CDP ja esta ativo ---
set "CDP_OK=0"
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 ('http://127.0.0.1:%CDP_PORT%/json/version'); if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
if %errorlevel%==0 set "CDP_OK=1"

if "%CDP_OK%"=="0" (
  echo Abrindo Chrome com raspagem DOM na porta %CDP_PORT%...
  echo Perfil dedicado: %CHROME_PROFILE%
  echo.
  echo Dica: faca login em mendindicador.com e inicie o monitoramento no site.
  echo.
  if not exist "%CHROME_PROFILE%" mkdir "%CHROME_PROFILE%" >nul 2>&1
  start "" "%CHROME_EXE%" --remote-debugging-port=%CDP_PORT% --user-data-dir="%CHROME_PROFILE%" "%SITE_URL%"
  echo Aguardando o Chrome iniciar...
  timeout /t 4 /nobreak >nul

  set "CDP_OK=0"
  powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 3 ('http://127.0.0.1:%CDP_PORT%/json/version'); if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
  if %errorlevel%==0 set "CDP_OK=1"

  if "%CDP_OK%"=="0" (
    echo.
    echo [AVISO] CDP nao respondeu na porta %CDP_PORT%.
    echo Feche janelas do Chrome do perfil Mend e execute este .bat novamente.
    echo Perfil: %CHROME_PROFILE%
    echo.
    pause
    exit /b 1
  )
) else (
  echo Chrome CDP ja ativo em http://127.0.0.1:%CDP_PORT%
  echo Abrindo/ativando aba do Mend...
  start "" "%CHROME_EXE%" --remote-debugging-port=%CDP_PORT% --user-data-dir="%CHROME_PROFILE%" "%SITE_URL%"
  timeout /t 2 /nobreak >nul
)

rem --- Localiza Python ---
set "PY=%~dp0.venv\Scripts\python.exe"
set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%PY%" set "PY=python"
if not exist "%PYW%" set "PYW=pythonw"

rem --- Garante playwright no ambiente usado pela UI ---
"%PY%" -c "import playwright" >nul 2>&1
if errorlevel 1 (
  echo Instalando playwright no ambiente Python...
  "%PY%" -m pip install "playwright>=1.44"
  if errorlevel 1 (
    echo [ERRO] Falha ao instalar playwright.
    pause
    exit /b 1
  )
)

if not exist "%PYW%" (
  set "PYW=pyw"
  where /q "%PYW%" >nul 2>&1
  if errorlevel 1 set "PYW=pythonw"
)
if not exist "%~dp0config.toml" (
  echo [ERRO] config.toml nao encontrado em %~dp0
  pause
  exit /b 1
)

echo Iniciando interface MEND Card Monitor...
start "" "%PYW%" "%~dp0mend_card_monitor_ui_entry.py"
echo.
echo Pronto. Na UI, clique em "Testar leitura DOM" ou "Iniciar".
echo.
endlocal
