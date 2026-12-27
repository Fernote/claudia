@echo off
rem Instalar_despertador.bat (14-12-2026)
rem Crea el acceso "Despertador Claude" en la carpeta Inicio de Windows, apuntando a claude_despertador.py con pythonw
rem (sin ventana). NO arranca el despertador: solo deja el acceso directo. El usuario lo ejecuta una vez.
rem OJO: este .bat NO lo corras desde aquí; está pensado para que el dueño lo abra con doble clic.
setlocal
set "CLAUDIA=%~dp0"
set "PYW=%CLAUDIA%venv\Scripts\pythonw.exe"
set "SCRIPT=%CLAUDIA%claude_despertador.py"
set "LNKDIR=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
set "LNK=%LNKDIR%\Despertador Claude.lnk"

if not exist "%PYW%" (
 echo No encontre pythonw en "%PYW%".
 goto :fin
)
if not exist "%SCRIPT%" (
 echo No encontre "%SCRIPT%".
 goto :fin
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%'); $s.TargetPath='%PYW%'; $s.Arguments='%SCRIPT%'; $s.WorkingDirectory='%CLAUDIA%'; $s.WindowStyle=7; $s.Description='Despertador de Claude (Claudia)'; $s.Save()"

if exist "%LNK%" (
 echo Listo: cree el acceso "Despertador Claude" en la carpeta Inicio:
 echo %LNK%
 echo Se abrira solo la proxima vez que inicies sesion en Windows.
) else (
 echo No pude crear el acceso directo. Revisa permisos de la carpeta Inicio.
)

:fin
endlocal
pause
