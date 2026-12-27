"""Lanzar programas de consola SIN ventana (25-11-2026).

Claudia corre con pythonw.exe (sin consola). Si lanza un programa de consola (tasklist, taskkill, powershell, cmd,
python.exe, ffmpeg...) sin decirle a Windows que lo esconda, Windows le crea una consola nueva, y como la consola
por defecto es Windows Terminal, al usuario se le abre una PESTAÑA nueva por cada llamada (pasó el 25-11 21:25 con
el cierre de Almacenamiento para escritorio: ~12 pestañas).

Uso:
 import sin_ventana
 subprocess.run([...], capture_output=True, **sin_ventana.kw())
 subprocess.Popen([...], **sin_ventana.kw(0x00004000)) # se pueden sumar otras banderas (prioridad, etc.)

Detalle: docs\\HISTORIAL_TECNICO.md, "Sin ventanas de consola (25-11)". Prueba: pruebas\\prueba_sin_ventanas.py.
"""
import subprocess

CREATE_NO_WINDOW = 0x08000000
STARTF_USESHOWWINDOW = 0x00000001
SW_HIDE = 0


def startupinfo():
    """STARTUPINFO con la ventana escondida (por si el programa crea la suya igual)."""
    si = subprocess.STARTUPINFO()
    si.dwFlags |= STARTF_USESHOWWINDOW
    si.wShowWindow = SW_HIDE
    return si


def kw(flags=0):
    """Argumentos para subprocess.run/Popen: creationflags con CREATE_NO_WINDOW (+ `flags`) y startupinfo oculto."""
    return {'creationflags': int(flags) | CREATE_NO_WINDOW, 'startupinfo': startupinfo()}
