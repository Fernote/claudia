@echo off
chcp 65001 >nul
title Claude LITE
cd /d "%~dp0"
"%~dp0venv\Scripts\python.exe" "%~dp0claude_lite.py"
echo.
pause
