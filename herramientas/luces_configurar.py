"""Primera conexión de las luces de la pieza (25-11, luces_pieza.py). La usa el USUARIO (o Claude Code guiándolo);
Claude-Claude no puede (el guardia la prohíbe). Pasos en informes\\luces_pieza_pasos.md.

Uso (desde la carpeta del proyecto, con el aparato ya agregado en la app Smart Life y en el mismo wifi):
 venv\\Scripts\\python.exe herramientas\\luces_configurar.py --escanear
 busca en la red de la casa los aparatos Tuya (unos 20 s) y muestra su id, IP y versión. No necesita llave.
 venv\\Scripts\\python.exe herramientas\\luces_configurar.py --guardar
 pide el id y la "local key" (la llave no se ve al escribirla), completa IP y versión con el escaneo, guarda
 la llave en claves\\luces_tuya.json (nunca en config.json), prueba prender/color Claude/apagar y pregunta si
 activa las luces en Claude (config "luces" true).
 venv\\Scripts\\python.exe herramientas\\luces_configurar.py --desde-wizard <carpeta>
 lo mismo, pero toma el id y la llave del devices.json que deja "python -m tinytuya wizard" (el asistente de
 tinytuya pide el Access ID y Access Secret de la cuenta gratis de iot.tuya.com: lo corre el usuario).
 venv\\Scripts\\python.exe herramientas\\luces_configurar.py --probar
 prende, pone color Claude, baja el brillo y apaga, con lo ya guardado.
La llave nunca se muestra entera (solo las 3 primeras letras)."""
import getpass
import json
import os
import shutil
import sys
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
os.environ['TEMP'] = os.environ['TMP'] = os.path.join(BASE, 'tmp')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import luces_pieza as L      # noqa: E402

CONFIG = os.path.join(BASE, 'config.json')
CATEGORIAS_LUZ = ('dj', 'dd', 'fwd', 'xdd', 'dc', 'tgq', 'tgkg', 'fsd', 'gyd')   # luces/tiras/atenuadores en Tuya


def oculto(k):
    k = str(k or '')
    return (k[:3] + '•' * max(0, len(k) - 3)) if k else '(vacía)'


def escanear(segundos=18):
    import tinytuya
    print('Buscando aparatos Tuya en la red de la casa (unos %d s)...' % segundos)
    try:
        encontrados = tinytuya.deviceScan(verbose=False, maxretry=segundos, color=False, poll=False)
    except TypeError:
        encontrados = tinytuya.deviceScan(False, segundos)
    lista = []
    for ip, d in (encontrados or {}).items():
        lista.append({'ip': d.get('ip') or ip, 'id': d.get('gwId') or d.get('id') or '',
                      'version': str(d.get('version') or ''), 'producto': d.get('productKey') or ''})
    if not lista:
        print('No encontré ninguno. ¿El controlador está enchufado, agregado en Smart Life y en el mismo wifi '
              'que el PC? (Los de 5 GHz no sirven: estos aparatos usan wifi de 2,4 GHz.)')
    for x in lista:
        print('  - id %s  IP %s  versión %s' % (x['id'], x['ip'], x['version']))
    return lista


def _leer_config():
    with open(CONFIG, encoding='utf-8') as f:
        return json.load(f)


def _guardar_config(cambios):
    cfg = _leer_config()
    respaldo = os.path.join(BASE, 'respaldos', 'config_antes_luces_configurar_%s.json' % time.strftime('%Y%m%d_%H%M%S'))
    shutil.copy2(CONFIG, respaldo)
    cfg.update(cambios)
    with open(CONFIG, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def probar(datos=None):
    cfg = _leer_config()
    datos = datos or L.datos_aparato(cfg)
    if not datos.get('id') or not datos.get('local_key'):
        print('Faltan el id o la llave: primero usa --guardar.')
        return False
    print('Probando el aparato %s (IP %s, versión %s, llave %s)...' % (
        datos['id'], datos.get('ip') or 'automática', datos.get('version') or '3.3', oculto(datos['local_key'])))
    try:
        ap = L.AparatoTuya(datos, cfg)
        print('  estado:', {k: v for k, v in (ap.estado().get('dps') or {}).items()})
        ap.prender()
        print('  prendí'); time.sleep(2)
        h, s, _v = L.hex_a_hsv('39C5BB')
        ap.color(h, s, 0.8)
        print('  color Claude'); time.sleep(2)
        ap.color(h, s, 0.2)
        print('  brillo bajo'); time.sleep(2)
        ap.apagar()
        print('  apagué')
        print('¡Funciona!')
        return True
    except Exception as e:
        print('No pude: %s' % str(e)[:150])
        print('Revisa: IP correcta, versión (prueba 3.3, 3.4 o 3.5) y que la app Smart Life esté CERRADA en el '
              'celular (a veces ocupa la conexión). Si nada sirve, la llave puede haber cambiado: se cambia cada vez '
              'que se borra y vuelve a agregar el aparato en la app.')
        return False


def guardar(datos):
    """datos con id y local_key (y opcional ip/version). Completa con el escaneo, guarda y prueba."""
    if not datos.get('ip') or not datos.get('version'):
        for x in escanear():
            if x['id'] == datos['id']:
                datos['ip'] = datos.get('ip') or x['ip']
                datos['version'] = datos.get('version') or x['version']
    if not datos.get('version'):
        datos['version'] = '3.3'
    L.guardar_claves(datos)
    _guardar_config({'luces_dispositivo': {'id': datos['id'], 'ip': datos.get('ip') or '',
                                           'version': datos['version']}})
    print('Guardado: llave en claves\\luces_tuya.json (%s), id/IP/versión en config.json.' % oculto(datos['local_key']))
    if probar(datos):
        r = input('¿Activo las luces en Claude? (s/n): ').strip().lower()
        if r.startswith('s'):
            _guardar_config({'luces': True})
            print('Activadas. Reinicia a Claude ("Claude, reiníciate") para que las use.')


def desde_wizard(carpeta):
    ruta = os.path.join(carpeta, 'devices.json')
    with open(ruta, encoding='utf-8') as f:
        aparatos = json.load(f)
    luces = [a for a in aparatos if a.get('category') in CATEGORIAS_LUZ] or aparatos
    for i, a in enumerate(luces, 1):
        print('  %d. %s (id %s, categoría %s, llave %s)' % (i, a.get('name'), a.get('id'), a.get('category'),
                                                             oculto(a.get('key'))))
    n = 1 if len(luces) == 1 else int(input('¿Cuál es el controlador de las luces? (número): ').strip())
    a = luces[n - 1]
    guardar({'id': a.get('id'), 'local_key': a.get('key'), 'ip': a.get('ip') or '',
             'version': str(a.get('version') or '')})
    print('IMPORTANTE: %s y los demás archivos del wizard (tinytuya.json, snapshot.json) tienen llaves: '
          'mándalos a la papelera cuando termines.' % ruta)


def main(args):
    if '--escanear' in args:
        escanear()
    elif '--guardar' in args:
        id_ = input('id del aparato (Device ID): ').strip()
        key = getpass.getpass('local key (no se ve al escribir): ').strip()
        ip = input('IP (Enter = la busco yo): ').strip()
        if not id_ or not key:
            print('Faltan datos.')
            return
        guardar({'id': id_, 'local_key': key, 'ip': ip, 'version': ''})
    elif '--desde-wizard' in args:
        i = args.index('--desde-wizard')
        desde_wizard(args[i + 1] if len(args) > i + 1 else os.getcwd())
    elif '--probar' in args:
        probar()
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
