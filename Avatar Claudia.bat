@echo off
rem Abre el avatar de Claudia (sin consola). Si ya esta abierto, lo vuelve a mostrar.
cd /d "%~dp0"
set TMP=%~dp0tmp
set TEMP=%~dp0tmp
start "" "%~dp0venv\Scripts\pythonw.exe" "%~dp0avatar.py"
