@echo off
rem Abre el avatar 3D de Claudia (sin consola). Si ya esta abierto, lo vuelve a mostrar.
cd /d "%~dp0avatar3d"
set TMP=%~dp0tmp
set TEMP=%~dp0tmp
start "" "%~dp0avatar3d\node_modules\electron\dist\electron.exe" "%~dp0avatar3d"
