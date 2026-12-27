"""Lanza rvc\\servidor_miku.py (el real, modificado) en el puerto 5099, mide cuÃ¡ndo queda lista la voz, convierte la
frase de prueba (tmp\\frase_medir_16k.wav, cualquier wav) 2 veces -> tmp\\medir_despues_N.wav. Nunca toca 5055.
SCRIPT_RVC=<ruta> mide otro servidor (p. ej. una copia del respaldo puesta en rvc\\). Comparar voces sin reproducir:
herramientas\\comparar_voz_rvc.py a.wav b.wav... (13-11, "Arranque del servidor de voz").
Uso: rvc\\venv\\Scripts\\python.exe herramientas\\medir_arranque_rvc.py [claude|claude] [puerto]"""
import os
import subprocess
import sys
import time
import json
import urllib.request

J = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
voz = sys.argv[1] if len(sys.argv) > 1 else 'claude'
puerto = int(sys.argv[2]) if len(sys.argv) > 2 else 5099
assert puerto != 5055
log = os.path.join(J, 'tmp', 'servidor_prueba_%d_%s.log' % (puerto, voz))
env = dict(os.environ, MIKU_PUERTO=str(puerto), MIKU_VOZ_PRIMERO='' if voz == 'claude' else voz, PYTHONIOENCODING='utf-8',
           TMP=os.path.join(J, 'tmp'), TEMP=os.path.join(J, 'tmp'))
env.pop('CLAUDIA_PID', None)
t0 = time.time()
p = subprocess.Popen([os.path.join(J, 'rvc', 'venv', 'Scripts', 'python.exe'), os.environ.get('SCRIPT_RVC') or os.path.join(J, 'rvc', 'servidor_miku.py')],
                     env=env, stdout=open(log, 'w', encoding='utf-8'), stderr=subprocess.STDOUT,
                     creationflags=subprocess.CREATE_NO_WINDOW)


def get(q=''):
    try:
        urllib.request.urlopen('http://127.0.0.1:%d/%s' % (puerto, q), timeout=2).read()
        return 200
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return None


listo = {}
try:
    while time.time() - t0 < 300 and p.poll() is None and len(listo) < (2 if voz != 'claude' else 1):
        if voz != 'claude' and voz not in listo and get('?voz=' + voz) == 200:
            listo[voz] = time.time() - t0
        if 'claude' not in listo and get() == 200:
            listo['claude'] = time.time() - t0
        time.sleep(0.1)
    print('listas:', {k: round(v, 1) for k, v in listo.items()})
    for n in (1, 2):
        sal = os.path.join(J, 'tmp', 'medir_despues_%d.wav' % n)
        cuerpo = json.dumps({'entrada': os.path.join(J, 'tmp', 'frase_medir_16k.wav'), 'salida': sal,
                             'efecto': False}).encode()
        t = time.time()
        r = urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:%d/convertir' % puerto, cuerpo,
                                                          {'Content-Type': 'application/json'}), timeout=120).read()
        print('convertir %d: %.2f s %s' % (n, time.time() - t, r.decode()[:80]))
    time.sleep(3)          # deja que importe cantar
finally:
    p.kill()
    p.wait(10)
print(open(log, encoding='utf-8', errors='replace').read())

