@echo off
rem Compila la app Claudia sin Gradle: aapt2 + javac + d8 + apksigner.
rem Cada persona que compila crea SU PROPIA firma la primera vez (firma\claudia.jks + firma\clave.txt).
rem Las rutas del SDK se toman de variables de entorno; si no existen, se usan valores por defecto.
rem Variables que puedes definir antes de compilar:
rem   JAVA_HOME, ANDROID_HOME (o ANDROID_SDK_ROOT),
rem   ANDROID_BUILD_TOOLS (ej. 35.0.0) y ANDROID_PLATFORM (ej. android-35).
rem Resultado: salida\Claudia.apk
setlocal enabledelayedexpansion
cd /d "%~dp0"

rem ---- Rutas del SDK por variables de entorno (con valores por defecto) ----
if "%JAVA_HOME%"=="" set "JAVA_HOME=D:\Android\jdk-17"

if "%ANDROID_HOME%"=="" if not "%ANDROID_SDK_ROOT%"=="" set "ANDROID_HOME=%ANDROID_SDK_ROOT%"
if "%ANDROID_HOME%"=="" set "ANDROID_HOME=D:\Android\sdk"
if "%ANDROID_SDK_ROOT%"=="" set "ANDROID_SDK_ROOT=%ANDROID_HOME%"

rem build-tools: usa ANDROID_BUILD_TOOLS si viene; si no, la version mas nueva instalada
if "%ANDROID_BUILD_TOOLS%"=="" (
  set "BTVER="
  for /f "delims=" %%d in ('dir /b /ad /o-n "%ANDROID_HOME%\build-tools" 2^>nul') do if not defined BTVER set "BTVER=%%d"
  if not defined BTVER set "BTVER=35.0.0"
) else set "BTVER=%ANDROID_BUILD_TOOLS%"
set "BT=%ANDROID_HOME%\build-tools\%BTVER%"

rem android.jar: usa ANDROID_PLATFORM si viene; si no, la plataforma mas nueva instalada
if "%ANDROID_PLATFORM%"=="" (
  set "PLAT="
  for /f "delims=" %%d in ('dir /b /ad /o-n "%ANDROID_HOME%\platforms" 2^>nul') do if not defined PLAT set "PLAT=%%d"
  if not defined PLAT set "PLAT=android-35"
) else set "PLAT=%ANDROID_PLATFORM%"
set "JAR=%ANDROID_HOME%\platforms\%PLAT%\android.jar"

rem temporales: usa TMP/TEMP del sistema si existen; si no, la carpeta del proyecto
if "%TMP%"=="" set "TMP=%TEMP%"
if "%TMP%"=="" set "TMP=%CD%\tmp"
if not exist "%TMP%" mkdir "%TMP%"
set "TEMP=%TMP%"
if "%ANDROID_USER_HOME%"=="" set "ANDROID_USER_HOME=%LOCALAPPDATA%\Android"
set "PATH=%JAVA_HOME%\bin;%PATH%"

rem ---- revisar que existan las herramientas ----
if not exist "%JAVA_HOME%\bin\javac.exe" goto faltan
if not exist "%BT%\aapt2.exe" goto faltan
if not exist "%JAR%" goto faltan

if exist obra rmdir /s /q obra
mkdir obra\res obra\clases obra\gen obra\dex
if not exist salida mkdir salida

rem ---- firma propia del que compila (se crea sola la primera vez) ----
if not exist firma mkdir firma
set KS=firma\claudia.jks
set CLAVEF=firma\clave.txt
if not exist "%KS%" (
  set "PW="
  for /L %%i in (1,1,4) do set "PW=!PW!!random!"
  > "%CLAVEF%" echo !PW!
  echo Creando tu firma propia en %KS% ...
  "%JAVA_HOME%\bin\keytool.exe" -genkeypair -keystore "%KS%" -alias claudia -keyalg RSA -keysize 2048 -validity 10000 -storepass !PW! -keypass !PW! -dname "CN=Claudia, O=Claudia, C=CL" || goto error
)
set /p CLAVE=<"%CLAVEF%"

"%BT%\aapt2.exe" compile --dir res -o obra\res\res.zip || goto error
"%BT%\aapt2.exe" link -o obra\sin_firmar.apk -I "%JAR%" --manifest AndroidManifest.xml --java obra\gen obra\res\res.zip || goto error
dir /s /b src\*.java obra\gen\*.java > obra\fuentes.txt
javac -encoding UTF-8 -source 11 -target 11 -nowarn -Xlint:-options -classpath "%JAR%" -d obra\clases @obra\fuentes.txt || goto error
dir /s /b obra\clases\*.class > obra\clases.txt
call "%BT%\d8.bat" --release --min-api 34 --lib "%JAR%" --output obra\dex @obra\clases.txt || goto error
pushd obra\dex
"%JAVA_HOME%\bin\jar.exe" uf ..\sin_firmar.apk classes.dex || (popd & goto error)
popd
rem aapt2 -A en Windows guarda las rutas con \ : las imagenes y la pagina se agregan con jar (usa /)
"%JAVA_HOME%\bin\jar.exe" uf obra\sin_firmar.apk assets || goto error
"%BT%\zipalign.exe" -f -p 4 obra\sin_firmar.apk obra\alineado.apk || goto error
call "%BT%\apksigner.bat" sign --ks "%KS%" --ks-pass pass:%CLAVE% --key-pass pass:%CLAVE% --out salida\Claudia.apk obra\alineado.apk || goto error
call "%BT%\apksigner.bat" verify salida\Claudia.apk || goto error
echo.
echo LISTO: %~dp0salida\Claudia.apk
exit /b 0

:faltan
echo.
echo FALTAN herramientas del SDK. Revisa estas rutas o define las variables:
echo   JAVA_HOME=%JAVA_HOME%
echo   ANDROID_HOME=%ANDROID_HOME%
echo   build-tools=%BT%
echo   android.jar=%JAR%
exit /b 1

:error
echo.
echo FALLO la compilacion.
exit /b 1
