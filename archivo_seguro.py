"""Guardado seguro de archivos .json y .txt (26-11, docs\\HISTORIAL_TECNICO.md "Guardado seguro de archivos (26-11)").

Escribe primero en un archivo temporal propio (número de proceso + hilo, así dos hilos nunca chocan) y lo pone en
su lugar con os.replace: quien lee nunca ve un archivo a medias. En Windows el reemplazo a veces se niega
("Acceso denegado") porque otro programa (el avatar main.js, el antivirus o el indexador) tiene el archivo abierto
en ese instante: se reintenta con esperas 0,05 -> 0,8 s (~1,5 s en total) y, si igual no se puede, se escribe
directo en el archivo y se borra el temporal (nunca queda un .tmp tirado). Es la misma lógica que tenían
ventanas_paseo.py y claude_lol.py desde el 26-11 (_antes_errores).

No usar para llaves ni tokens: esos van por secretos.py (DPAPI).
"""
import json
import os
import threading
import time

ESPERAS = (0.05, 0.1, 0.2, 0.4, 0.8, 0)


def _ruta_tmp(ruta):
    return '%s.%d.%d.tmp' % (ruta, os.getpid(), threading.get_ident())


def escribir_texto(ruta, texto, encoding='utf-8'):
    """Guarda `texto` en `ruta` de forma segura. Si ni el reemplazo ni la escritura directa funcionan, lanza el error
 de la escritura directa (como antes en cada módulo)."""
    ruta = os.fspath(ruta)
    tmp = _ruta_tmp(ruta)
    try:
        with open(tmp, 'w', encoding=encoding) as f:
            f.write(texto)
    except BaseException:
        _borrar(tmp)
        raise
    for espera in ESPERAS:
        try:
            os.replace(tmp, ruta)
            return
        except PermissionError:
            if espera:
                time.sleep(espera)
    try:
        with open(ruta, 'w', encoding=encoding) as f:
            f.write(texto)
    finally:
        _borrar(tmp)


def escribir_json(ruta, datos, ensure_ascii=False, indent=None, **kw):
    """Guarda `datos` como JSON en `ruta` de forma segura. Se convierte a texto ANTES de tocar el disco: si los datos no
 se pueden guardar como JSON, el error sale sin dejar nada escrito."""
    texto = json.dumps(datos, ensure_ascii=ensure_ascii, indent=indent, **kw)
    escribir_texto(ruta, texto)


def _borrar(ruta):
    try:
        os.remove(ruta)
    except OSError:
        pass
