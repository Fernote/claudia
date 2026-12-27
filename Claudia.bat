@echo off
chcp 65001 >nul
title Claudia
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
  echo No encontre el entorno virtual (venv).
  echo Ejecuta primero instalar.bat.
  pause >nul
  exit /b 1
)
rem Primer arranque: si falta config.json o no se configuro, pregunta lo basico.
"%~dp0venv\Scripts\python.exe" "%~dp0primer_arranque.py" --si-falta
"%~dp0venv\Scripts\python.exe" "%~dp0claudia.py"
echo.
echo Claudia se cerro. Presiona una tecla para salir.
pause >nul
