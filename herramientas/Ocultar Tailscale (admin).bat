@echo off
rem Oculta Tailscale (28-10): saca su acceso del menu Inicio y del arranque con Windows. La conexion sigue.
rem Pide permiso de administrador (Windows pregunta "Desea permitir...": responder Si).
echo Pidiendo permiso de administrador para ocultar Tailscale...
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -NoExit -ExecutionPolicy Bypass -File %~dp0ocultar_tailscale.ps1'"
