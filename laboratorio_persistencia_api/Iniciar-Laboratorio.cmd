@echo off
setlocal
cd /d "%~dp0"
if not exist "..\.venv\Scripts\python.exe" (
    python -m venv "..\.venv"
    if errorlevel 1 goto :error
)
"..\.venv\Scripts\python.exe" -c "import flask, requests, paho.mqtt.client" >nul 2>&1
if errorlevel 1 (
    "..\.venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :error
)
"..\.venv\Scripts\python.exe" iniciar_laboratorio.py
pause
exit /b
:error
echo No se pudo preparar Python. Revisa la conexion y la instalacion.
pause
exit /b 1
