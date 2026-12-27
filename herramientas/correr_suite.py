r"""27-11: corre las pruebas de pruebas\ que faltan de una suite a medias, una por una, con prioridad baja.

Uso (desde la carpeta del proyecto):
 venv\\Scripts\\python.exe herramientas\\correr_suite.py <carpeta_registros> [--rehacer prueba1.py ...]
- Lee <carpeta>\\final\\final.json (lo ya corrido) y <carpeta>\\antes.json (las "omitida" con su motivo:
 pruebas que abren ventanas, Brave real o cargan la tarjeta de video; esas NO se corren).
- Corre lo que falta + las de --rehacer, guarda la salida en <carpeta>\\final\\<nombre>.txt y actualiza final.json
 tras cada prueba (si se corta, se retoma donde quedó). Prioridad "Bajo lo normal" (no traba el mouse).
- Nunca pasa argumentos (`real`, `--abrir`...): solo la variante normal de cada prueba.
"""
import json
import os
import subprocess
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import archivo_seguro  # noqa: E402

TOPE_S = {'prueba_choques.py': 1500}   # 03-12: con prioridad baja tardó 849 s (antes tope 900: casi falsa falla)
TOPE_DEFECTO = 600


def main():
    carpeta = os.path.abspath(sys.argv[1])
    rehacer = sys.argv[sys.argv.index('--rehacer') + 1:] if '--rehacer' in sys.argv else []
    dfinal = os.path.join(carpeta, 'final')
    os.makedirs(dfinal, exist_ok=True)
    ruta_final = os.path.join(dfinal, 'final.json')
    final = json.load(open(ruta_final, encoding='utf-8')) if os.path.exists(ruta_final) else {}
    antes = json.load(open(os.path.join(carpeta, 'antes.json'), encoding='utf-8'))
    omitir = {k: v.get('motivo', '') for k, v in antes.items() if v.get('estado') == 'omitida'}

    dp = os.path.join(BASE, 'pruebas')
    todas = []
    for raiz, dirs, archivos in os.walk(dp):
        dirs[:] = [d for d in dirs if not d.startswith(('_', '.')) and d != '__pycache__']
        for a in archivos:
            if a.startswith('prueba_') and a.endswith('.py'):
                todas.append(os.path.relpath(os.path.join(raiz, a), dp).replace('\\', '/'))
    todas.sort()
    faltan = [t for t in todas if (t not in final or t in rehacer)]
    print(f'{len(todas)} pruebas; {len(final)} ya corridas; faltan {len(faltan)}', flush=True)

    flags = 0x00004000 | 0x08000000  # BELOW_NORMAL_PRIORITY_CLASS | CREATE_NO_WINDOW
    py = os.path.join(BASE, 'venv', 'Scripts', 'python.exe')
    for i, t in enumerate(faltan, 1):
        if t in omitir:
            final[t] = {'estado': 'omitida', 'motivo': omitir[t]}
            print(f'[{i}/{len(faltan)}] {t} omitida', flush=True)
        else:
            tope = TOPE_S.get(os.path.basename(t), TOPE_DEFECTO)
            ini = time.time()
            # 27-11: cada prueba con su entorno (venv o rvc\venv) y los argumentos seguros ya revisados en antes.json
            info = antes.get(t, {})
            pyt = os.path.join(BASE, 'rvc', 'venv', 'Scripts', 'python.exe') if info.get('venv') == 'rvc' else py
            env = dict(os.environ, PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
            try:
                r = subprocess.run([pyt, os.path.join(dp, t)] + list(info.get('args') or []), cwd=BASE,
                                   capture_output=True, text=True, env=env,
                                   encoding='utf-8', errors='replace', timeout=tope,
                                   # prueba_optimizar5 mide prioridades: necesita partir en "Normal" (0x20)
                                   creationflags=(0x20 | 0x08000000) if 'optimizar5' in t else flags)
                salida, codigo = (r.stdout or '') + (r.stderr or ''), r.returncode
                estado = 'pasa' if codigo == 0 else 'falla'
                if 'OMITIDA' in salida[-400:] and codigo == 0:
                    estado = 'omitida'
            except subprocess.TimeoutExpired as e:
                salida, codigo, estado = str(e.stdout or '')[-4000:], None, 'falla'
                salida += f'\n[corredor] tope de {tope} s'
            seg = round(time.time() - ini, 1)
            final[t] = {'estado': estado, 'codigo': codigo, 'segundos': seg}
            archivo_seguro.escribir_texto(os.path.join(dfinal, t.replace('/', '__')[:-3] + '.txt'), salida)
            print(f'[{i}/{len(faltan)}] {t} {estado} ({seg} s)', flush=True)
        archivo_seguro.escribir_json(ruta_final, final)
    from collections import Counter
    print('FIN', dict(Counter(v['estado'] for v in final.values())), flush=True)
    print('Fallas:', [k for k, v in final.items() if v['estado'] == 'falla'], flush=True)


if __name__ == '__main__':
    main()
