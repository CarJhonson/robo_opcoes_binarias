@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onefile --name RoboOBManager --icon assets\robo_opcoes_binarias.ico --hidden-import websocket --hidden-import pysher --hidden-import mss --hidden-import numpy --hidden-import cv2 --hidden-import pytesseract --hidden-import requests --add-data "config.toml;." app_entry.py
exit /b %errorlevel%
