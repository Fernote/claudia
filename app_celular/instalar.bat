@echo off
rem Instala (o actualiza) la app Claudia en el celular conectado por USB.
setlocal
cd /d "%~dp0"
set ADB=%USERPROFILE%\platform-tools\adb.exe
if not exist salida\Claudia.apk (
  echo No esta salida\Claudia.apk: primero doble clic en compilar.bat
  exit /b 1
)
"%ADB%" install -r salida\Claudia.apk || goto error
"%ADB%" shell am start -n cl.claude.claudia/.MainActivity >nul
echo.
echo Listo: la app "Claudia" quedo instalada y abierta en el celular.
exit /b 0
:error
echo No se pudo instalar. Revisa que el celular este conectado por USB, con "Depuracion USB" e "Instalar via USB" activados, y acepta el aviso si sale.
exit /b 1