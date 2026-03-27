@echo off
setlocal
cd /d "%~dp0"

set "PYW=%~dp0.venv\Scripts\pythonw.exe"
if exist "%PYW%" goto run
set "PYW=pyw"
:check_pyw
where /q "%PYW%"
if %errorlevel%==0 goto run
set "PYW=pythonw"

:run
start "" "%PYW%" "%~dp0run_ui.pyw"
endlocal
