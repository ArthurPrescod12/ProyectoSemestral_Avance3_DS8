@echo off
setlocal
pushd "%~dp0" || exit /b 1

python -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if not errorlevel 1 goto usar_python
py -3 -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>&1
if not errorlevel 1 goto usar_py

echo Instala Python 3.9 o superior para iniciar el proyecto.
goto error

:usar_python
python -u iniciar.py
goto resultado

:usar_py
py -3 -u iniciar.py

:resultado
if errorlevel 1 goto error
popd
exit /b 0

:error
pause
popd
exit /b 1
