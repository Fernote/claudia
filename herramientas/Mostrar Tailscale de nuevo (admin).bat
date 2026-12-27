@echo off
rem Devuelve los accesos de Tailscale (menu Inicio y arranque con Windows) que quito "Ocultar Tailscale (admin).bat".
echo Pidiendo permiso de administrador para devolver Tailscale...
powershell -NoProfile -Command "Start-Process powershell -Verb RunAs -ArgumentList '-NoProfile -NoExit -ExecutionPolicy Bypass -File %~dp0ocultar_tailscale.ps1 -Devolver'"
