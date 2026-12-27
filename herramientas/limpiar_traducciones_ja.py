"""Limpia la caché de traducciones de Claude (memoria\\traducciones_ja.json) con la lista revisada del 02-12.

La lista está en informes\\Voz y audio\\limpieza_traducciones_ja_20261202.json:
 - "borrar": entradas mal traducidas o que ya tienen japonés fijo (traducciones_ja_fijas.json manda sobre la caché).
 - "corregir": entradas con su japonés nuevo (casual, como habla Claude).

OJO: Claudia tiene la caché en memoria y la reescribe completa cada vez que guarda una traducción nueva, así que esto
se aplica SOLO con Claudia apagado (si lo encuentra prendido, no hace nada).

 venv\\Scripts\\python.exe herramientas\\limpiar_traducciones_ja.py -> solo muestra qué haría
 venv\\Scripts\\python.exe herramientas\\limpiar_traducciones_ja.py --aplicar -> respalda y aplica

Respaldo: respaldos\\traducciones_ja_antes_limpieza_<fecha_hora>.json (para deshacer, copiarlo de vuelta a
memoria\\traducciones_ja.json con Claudia apagado).
"""
import datetime as dt
import json
import os
import shutil
import subprocess
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import archivo_seguro  # noqa: E402

CACHE = os.path.join(BASE, 'memoria', 'traducciones_ja.json')
LISTA = os.path.join(BASE, 'informes', 'Voz y audio', 'limpieza_traducciones_ja_20261202.json')


def claudia_prendido():
    """True si hay un proceso con claudia.py corriendo (sin abrir ventanas)."""
    cmd = ['powershell', '-NoProfile', '-Command',
           "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'claudia\\.py' -and "
           "$_.ProcessId -ne $PID } | Select-Object -ExpandProperty ProcessId"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception as e:
        print('No pude revisar si Claudia está prendido (%s): por seguridad no hago nada.' % e)
        return True
    pids = [x for x in r.stdout.split() if x.strip().isdigit()]
    return bool(pids)


def main():
    aplicar = '--aplicar' in sys.argv
    with open(LISTA, encoding='utf-8') as f:
        lista = json.load(f)
    with open(CACHE, encoding='utf-8') as f:
        cache = json.load(f)
    borrar = [x['es'] for x in lista.get('borrar') or [] if x['es'] in cache]
    corregir = [x for x in lista.get('corregir') or [] if x['es'] in cache]
    print('Caché: %d frases. Para borrar: %d (de %d en la lista). Para corregir: %d (de %d).' % (
        len(cache), len(borrar), len(lista.get('borrar') or []), len(corregir), len(lista.get('corregir') or [])))
    if not aplicar:
        print('Solo revisé. Para aplicar (con Claudia apagado): agrega --aplicar')
        return 0
    if claudia_prendido():
        print('Claudia está prendido: no toco nada (él reescribe la caché). Apágalo y vuelve a correr esto.')
        return 1
    os.makedirs(os.path.join(BASE, 'respaldos'), exist_ok=True)
    resp = os.path.join(BASE, 'respaldos', 'traducciones_ja_antes_limpieza_%s.json' %
                        dt.datetime.now().strftime('%Y%m%d_%H%M'))
    shutil.copy2(CACHE, resp)
    for k in borrar:
        cache.pop(k, None)
    for x in corregir:
        cache[x['es']] = x['ja_nuevo']
    archivo_seguro.escribir_json(CACHE, cache, ensure_ascii=False, indent=0)
    print('Listo: borré %d y corregí %d. Quedan %d frases. Respaldo: %s' % (len(borrar), len(corregir), len(cache),
                                                                          resp))
    return 0


if __name__ == '__main__':
    sys.exit(main())
