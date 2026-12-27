@echo off
rem Host de mensajeria nativa de Claudia (lo abre Brave solo; no lo abras a mano).
rem -B: sin __pycache__ (Brave no carga extensiones con carpetas que empiezan con "_")
"%~dp0..\venv\Scripts\python.exe" -B -X utf8 "%~dp0claudia_host.py" %*
