"""Puerta del guardia de permisos (25-11, idea 2b de informes\\ideas_domain_20261030.md: "fallar cerrado").

Claude Code llama a ESTE archivo antes de cada herramienta de los `claude -p` de Claudia (hook PreToolUse "*" de
ajustes-claude-p.json). Solo carga guardia.py y le pasa la llamada. Si guardia.py no carga (error de sintaxis tras un
cambio, archivo faltante) o se cae, NIEGA la herramienta (sale con código 2, que Claude Code toma como bloqueo, y
escribe el motivo). Antes, un guardia roto = Claude Code seguía sin freno ("permisos_total" bypass).

Además no usa código ya compilado (__pycache__): siempre lee guardia.py, tareas.py y brave_seguridad.py desde el
fuente (igual que antes, cuando el hook corría guardia.py directo), así un .pyc cambiado no puede reemplazar al guardia.
Pocas líneas y solo la biblioteca estándar: que no tenga cómo fallar. Claude no puede tocarla (guardia.py la prohíbe).
Prueba: pruebas\\prueba_guardia_puerta.py
"""
import json
import os
import sys
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
TOPE_S = 10.0                    # 26-11: más que esto = niega (el hook de Claude Code corta a los 15 s)


def _negar(motivo):
    texto = ('GUARDIA DE CLAUDIA: el guardia de permisos no pudo revisar esta llamada (%s), así que la niega por '
             'seguridad. No la reintentes ni busques otra forma: dile al usuario que el guardia tiene un problema.'
             % motivo)
    try:
        with open(os.environ.get('GUARDIA_LOG') or os.path.join(BASE, 'guardia.log'), 'a', encoding='utf-8') as f:
            f.write('%s | niega | prohibida | puerta | %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), motivo))
    except Exception:
        pass
    try:
        sys.stderr.write(texto + '\n')
        sys.stderr.flush()
    except Exception:
        pass
    return 2                     # código 2 = Claude Code bloquea la herramienta y le muestra el motivo a Claude


def main():
    sys.dont_write_bytecode = True
    # sin .pyc: una carpeta de caché que no existe (dentro de tmp\permisos, que Claude no puede tocar)
    sys.pycache_prefix = os.path.join(BASE, 'tmp', 'permisos', 'sin_pyc_puerta')
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    # 26-11 (revisión de seguridad, propuesta 2 del 25-11): el guardia corre en un hilo con tope TOPE_S. Si se cuelga
    # (disco trabado, archivo bloqueado...), se NIEGA antes de que venza el tiempo del hook de Claude Code (15 s),
    # que dejaría a Claude sin respuesta del guardia.
    res = {}

    def correr():
        try:
            import guardia
        except BaseException as e:   # noqa: B902 (también SyntaxError, SystemExit, etc.)
            res['r'] = _negar('guardia.py no cargó: %s' % type(e).__name__)
            return
        try:
            res['r'] = int(guardia.main_hook() or 0)
        except BaseException as e:   # noqa: B902
            res['r'] = _negar('guardia.py falló: %s' % type(e).__name__)

    h = threading.Thread(target=correr, name='guardia', daemon=True)
    h.start()
    h.join(_tope())
    if h.is_alive() or 'r' not in res:
        codigo = _negar('guardia.py tardó más de %.0f s' % _tope())
        try:
            sys.stdout.flush()
        except Exception:
            pass
        os._exit(codigo)             # sin esperar al hilo colgado
    return res['r']


def _tope():
    try:
        return max(1.0, min(TOPE_S, float(os.environ.get('GUARDIA_PUERTA_TOPE') or TOPE_S)))   # (las pruebas lo bajan)
    except ValueError:
        return TOPE_S


if __name__ == '__main__':
    sys.exit(main())
