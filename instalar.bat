@echo off
chcp 65001 >nul
title Install Claudia
cd /d "%~dp0"
setlocal

echo ============================================================
echo   Claudia installer
echo ============================================================
echo.

rem ---- 1) Find Python 3.12 (or whatever is available) -----
set "PY="
py -3.12 --version >nul 2>&1 && set "PY=py -3.12"
if not defined PY ( py -3 --version >nul 2>&1 && set "PY=py -3" )
if not defined PY ( python --version >nul 2>&1 && set "PY=python" )
if not defined PY (
  echo Python not found. Install Python 3.12 from https://www.python.org/downloads/
  echo and run this installer again.
  goto :fin
)
echo Python: %PY%

rem ---- 2) Create the virtual environment (venv) if missing ----
if exist "venv\Scripts\python.exe" (
  echo venv already exists: using it.
) else (
  echo Creating the virtual environment (venv)...
  %PY% -m venv venv
  if errorlevel 1 (
    echo Could not create the venv.
    goto :fin
  )
)

set "VPY=%~dp0venv\Scripts\python.exe"
if not exist "%VPY%" (
  echo Could not find "%VPY%". Something failed while creating the venv.
  goto :fin
)

rem ---- 3) Install dependencies ----
echo.
echo Updating pip and installing dependencies (this may take a while)...
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Warning: some dependency did not install. Check the message above.
  echo You can install only the ones you use and try again.
)

rem ---- 3b) On-screen character (Node.js + Electron) ----
where npm >nul 2>&1
if errorlevel 1 (
  echo Node.js is missing: install the LTS version from https://nodejs.org/ and run this installer again.
) else (
  pushd avatar3d
  call npm install --no-audit --no-fund
  rem npm may block the Electron download: run it by hand
  if not exist "node_modules\electron\dist\electron.exe" call node node_modules\electron\install.js
  popd
  "%VPY%" "%~dp0herramientas\preparar_electron.py"
)

rem ---- 3c) VOICEVOX engine (Japanese voice, optional) ----
echo.
echo --- VOICEVOX (Claudia's Japanese voice) ---
echo Not required: without VOICEVOX, Claudia uses another voice (edge-tts).
echo It is downloaded from the official GitHub release (~1.8 GB) into
echo herramientas\voicevox\windows-cpu. NO administrator permissions needed.
choice /c yn /n /m "Download and install VOICEVOX now? (y/n): "
if errorlevel 2 goto :sin_voicevox
echo.
"%VPY%" "%~dp0herramientas\instalar_voicevox.py" --si
if errorlevel 1 (
  echo.
  echo Warning: VOICEVOX could not be installed automatically. Follow the instructions
  echo above to install it by hand whenever you want (it is optional).
)
:sin_voicevox

rem ---- 4) Create config.json from the sample if missing ----
if exist "config.json" (
  echo config.json already exists: leaving it untouched.
) else (
  copy /y "config.ejemplo.json" "config.json" >nul
  echo Created config.json from config.ejemplo.json.
)

rem ---- 5) First start: basic questions ----
echo.
"%VPY%" "%~dp0primer_arranque.py"

echo.
echo ============================================================
echo   Done. To start Claudia, run Claudia.bat
echo   (or double-click Claudia.bat).
echo ============================================================

:fin
echo.
pause
endlocal
