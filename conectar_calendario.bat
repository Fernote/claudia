@echo off
chcp 65001 >nul
title Conectar calendario de Claudia
cd /d "%~dp0"
echo.
echo === Conectar Google Calendar con Claudia (solo lectura) ===
echo.
rem 25-11: puede estar cifrado con DPAPI (credenciales_google.json.dpapi, secretos.py)
if exist "%~dp0credenciales_google.json.dpapi" goto :hay_credenciales
if not exist "%~dp0credenciales_google.json" (
 echo Falta el archivo credenciales_google.json en esta carpeta:
 echo %~dp0
 echo.
 echo Descárgalo desde Google Cloud Console: APIs y servicios, Credenciales,
 echo ID de cliente OAuth de tipo "App de escritorio", botón Descargar JSON.
 echo Guárdalo aquí con el nombre credenciales_google.json y vuelve a abrir este archivo.
 echo.
 echo Presiona una tecla para salir.
 pause >nul
 exit /b 1
)
:hay_credenciales
echo Se abrirá Google: elige tu cuenta del trabajo y aprieta Permitir.
echo Si aparece "Google no verificó esta app", aprieta Continuar.
echo Cuando el navegador diga "Listo", vuelve a esta ventana.
echo.
"%~dp0venv\Scripts\python.exe" "%~dp0calendario.py" --autorizar
if errorlevel 1 (
 echo.
 echo No se completó la conexión. Puedes intentarlo de nuevo abriendo este archivo otra vez.
) else (
 echo.
 echo Calendario conectado. Ya puedes preguntarle a Claudia por tus reuniones.
)
echo.
echo Presiona una tecla para salir.
pause >nul
