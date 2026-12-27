"""Primera conexión del aire de la pieza (26-11, aire_pieza.py; Klyma KÖLD 9WF con la app Smart Life). La usa el
USUARIO (o Claude Code guiándolo); Claude-Claude no puede (el guardia la prohíbe). Pasos en informes\\aire_pieza_pasos.md.

Uso (desde la carpeta del proyecto, con el aire ya agregado en la app Smart Life y en el mismo wifi):
 venv\\Scripts\\python.exe herramientas\\aire_configurar.py --escanear
 busca en la red de la casa los aparatos Tuya (unos 20 s, solo escucha sus avisos) y muestra id, IP y versión.
 No necesita llave.
 venv\\Scripts\\python.exe herramientas\\aire_configurar.py --desde-wizard <carpeta>
 toma el id, la llave Y el mapa de funciones (DP) del devices.json que deja "python -m tinytuya wizard" (el
 asistente pide el Access ID y Access Secret de la cuenta gratis de iot.tuya.com: lo corre el usuario).
 Guarda la llave en claves\\aire_tuya.json y el mapa en config.json (aire_dps, aire_modos, ...).
 venv\\Scripts\\python.exe herramientas\\aire_configurar.py --guardar
 igual, escribiendo a mano el id y la local key (la llave no se ve al escribirla).
 venv\\Scripts\\python.exe herramientas\\aire_configurar.py --estado
 lee el aire (sin cambiar nada) y muestra sus DP crudos y cómo los entiende Claude.
 venv\\Scripts\\python.exe herramientas\\aire_configurar.py --probar
 lee el estado, lo prende en modo ventilador 8 s y lo apaga (pregunta antes).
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

import aire_pieza as A      # noqa: E402

CONFIG = os.path.join(BASE, 'config.json')
CATEGORIAS_AIRE = ('kt', 'ktkzq', 'cs', 'fs', 'kj')    # aire acondicionado, control de aire, deshumidificador...
# código Tuya de cada función -> nombre en aire_pieza.DPS
CODIGOS = {'encendido': ('switch', 'power', 'switch_1'),
           'temp_obj': ('temp_set', 'temp_set_f', 'set_temp', 'temperature'),
           'temp_actual': ('temp_current', 'temp_indoor', 'current_temp', 'temp_current_f'),
           'modo': ('mode', 'work_mode'),
           'velocidad': ('fan_speed_enum', 'windspeed', 'wind_speed', 'fan_speed', 'speed')}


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
        print('No encontré ninguno. ¿El aire está enchufado, agregado en Smart Life y en el mismo wifi que el PC? '
              '(Estos aparatos usan wifi de 2,4 GHz.)')
    for x in lista:
        print('  - id %s  IP %s  versión %s' % (x['id'], x['ip'], x['version']))
    return lista


def _leer_config():
    with open(CONFIG, encoding='utf-8') as f:
        return json.load(f)


def _guardar_config(cambios):
    cfg = _leer_config()
    respaldo = os.path.join(BASE, 'respaldos', 'config_antes_aire_configurar_%s.json' % time.strftime('%Y%m%d_%H%M%S'))
    shutil.copy2(CONFIG, respaldo)
    cfg.update(cambios)
    with open(CONFIG, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def mapa_desde_wizard(mapping):
    """mapping del devices.json {dp: {code, type, values}} -> cambios de config (aire_dps, aire_modos, ...).
 Pura (la usa la prueba). Lo que no reconoce lo deja como está."""
    cambios = {}
    dps = {}
    por_codigo = {}
    for dp, info in (mapping or {}).items():
        if isinstance(info, dict) and info.get('code'):
            por_codigo[str(info['code']).lower()] = (str(dp), info)
    for nombre, codigos in CODIGOS.items():
        for c in codigos:
            if c in por_codigo:
                dps[nombre] = por_codigo[c][0]
                break
    if dps:
        cambios['aire_dps'] = dps

    def _valores(nombre):
        dp = dps.get(nombre)
        if not dp:
            return None
        info = next(i for d, i in por_codigo.values() if d == dp)
        v = info.get('values')
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except ValueError:
                v = {}
        return v if isinstance(v, dict) else {}

    v = _valores('modo')
    if v and isinstance(v.get('range'), list):
        rango = [str(x) for x in v['range']]
        modos = {}
        for nombre, alias in A._MODOS_ALIAS.items():
            hit = next((x for x in rango if x.lower() in alias), None)
            if hit:
                modos[nombre] = hit
        if modos:
            cambios['aire_modos'] = modos
        cambios['aire_calor'] = 'calor' in modos
    v = _valores('velocidad')
    if v and isinstance(v.get('range'), list):
        rango = [str(x) for x in v['range']]
        vel = {}
        for nombre, alias in A._VEL_ALIAS.items():
            hit = next((x for x in rango if x.lower() in alias), None)
            if hit:
                vel[nombre] = hit
        if vel:
            cambios['aire_velocidades'] = vel
    v = _valores('temp_obj')
    if v:
        try:
            esc = int(v.get('scale') or 0)
            cambios['aire_escala_temp'] = 10 ** esc if esc in (0, 1) else 'auto'
            lo, hi = int(v.get('min')), int(v.get('max'))
            div = 10 ** esc if esc in (0, 1) else 1
            if div:
                cambios['aire_temp_min'], cambios['aire_temp_max'] = lo // div, hi // div
        except (TypeError, ValueError):
            pass
    return cambios


def estado(datos=None):
    cfg = _leer_config()
    cfg['aire_pieza'] = True
    datos = datos or A.datos_aparato(cfg)
    if not datos.get('id') or not datos.get('local_key'):
        print('Faltan el id o la llave: primero usa --desde-wizard o --guardar.')
        return None
    print('Leyendo el aire %s (IP %s, versión %s, llave %s)...' % (
        datos['id'], datos.get('ip') or 'automática', datos.get('version') or '3.3', oculto(datos['local_key'])))
    ap = A.AparatoAire(datos, cfg)
    crudo = ap.estado()
    print('  DP crudos:', crudo)
    aire = A.Aire(lambda: cfg, aparato=ap, estado_path=os.path.join(BASE, 'tmp', 'aire_configurar_estado.json'))
    r = aire.leer()
    print('  Claude entiende:', r)
    print('  Claude diría:', aire.texto_estado(r))
    return ap


def probar(datos=None):
    try:
        ap = estado(datos)
    except Exception as e:
        print('No pude: %s' % str(e)[:150])
        print('Revisa: IP correcta, versión (prueba 3.3, 3.4 o 3.5) y que la app Smart Life esté CERRADA en el '
              'celular. Si nada sirve, la llave cambió: se cambia cada vez que se borra y vuelve a agregar el aire.')
        return False
    if ap is None:
        return False
    if not input('¿Lo prendo 8 segundos en modo ventilador para probar? (s/n): ').strip().lower().startswith('s'):
        return True
    cfg = _leer_config()
    dp = A._mapa(cfg, 'aire_dps', A.DPS)
    modos = A._mapa(cfg, 'aire_modos', A.MODOS)
    try:
        ap.poner({dp['encendido']: True, dp['modo']: modos['ventilador']})
        print('  prendido en ventilador'); time.sleep(8)
        ap.poner({dp['encendido']: False})
        print('  apagado')
        print('¡Funciona!')
        return True
    except Exception as e:
        print('No pude: %s' % str(e)[:150])
        return False


def guardar(datos, cambios_extra=None):
    """datos con id y local_key (y opcional ip/version). Completa con el escaneo, guarda y prueba."""
    if not datos.get('ip') or not datos.get('version'):
        for x in escanear():
            if x['id'] == datos['id']:
                datos['ip'] = datos.get('ip') or x['ip']
                datos['version'] = datos.get('version') or x['version']
    if not datos.get('version'):
        datos['version'] = '3.3'
    A.guardar_claves(datos)
    cambios = {'aire_dispositivo': {'id': datos['id'], 'ip': datos.get('ip') or '', 'version': datos['version']}}
    cambios.update(cambios_extra or {})
    _guardar_config(cambios)
    print('Guardado: llave en claves\\aire_tuya.json (%s), id/IP/versión en config.json.' % oculto(datos['local_key']))
    if cambios_extra:
        print('Mapa de funciones guardado en config.json:', json.dumps(cambios_extra, ensure_ascii=False))
    if probar(datos):
        if input('¿Activo el aire en Claude? (s/n): ').strip().lower().startswith('s'):
            _guardar_config({'aire_pieza': True})
            print('Activado. Reinicia a Claude ("Claude, reiníciate") para que lo use.')


def desde_wizard(carpeta):
    ruta = os.path.join(carpeta, 'devices.json')
    with open(ruta, encoding='utf-8') as f:
        aparatos = json.load(f)
    aires = [a for a in aparatos if a.get('category') in CATEGORIAS_AIRE] or aparatos
    for i, a in enumerate(aires, 1):
        print('  %d. %s (id %s, categoría %s, llave %s)' % (i, a.get('name'), a.get('id'), a.get('category'),
                                                             oculto(a.get('key'))))
    n = 1 if len(aires) == 1 else int(input('¿Cuál es el aire? (número): ').strip())
    a = aires[n - 1]
    guardar({'id': a.get('id'), 'local_key': a.get('key'), 'ip': a.get('ip') or '',
             'version': str(a.get('version') or '')}, mapa_desde_wizard(a.get('mapping') or {}))
    print('IMPORTANTE: %s y los demás archivos del wizard (tinytuya.json, snapshot.json) tienen llaves: '
          'mándalos a la papelera cuando termines.' % ruta)


def desde_nube():
    """28-11: como --desde-wizard pero sin dejar archivos con llaves: pide el Access ID y el Access Secret del
 proyecto de iot.tuya.com (el secreto no se ve al escribirlo), baja la lista de aparatos con su llave y mapa,
 y guarda solo el aire."""
    import tinytuya
    acc_id = input('Access ID del proyecto de iot.tuya.com: ').strip()
    secreto = getpass.getpass('Access Secret (no se ve al escribir): ').strip()
    region = input('Región (Enter = us): ').strip() or 'us'
    if not acc_id or not secreto:
        print('Faltan datos.')
        return
    nube = tinytuya.Cloud(apiRegion=region, apiKey=acc_id, apiSecret=secreto)
    del secreto
    if getattr(nube, 'error', None):
        print('Tuya no aceptó los datos: %s' % str(nube.error)[:200])
        return
    aparatos = nube.getdevices(include_map=True)
    if not isinstance(aparatos, list):
        print('No pude bajar la lista de aparatos: %s' % str(aparatos)[:200])
        return
    for a in aparatos:
        print('  - %s (id %s, categoría %s)' % (a.get('name'), a.get('id'), a.get('category')))
    aires = [a for a in aparatos if a.get('category') in CATEGORIAS_AIRE]
    if not aires:
        aires = [a for a in aparatos if a.get('category') != 'dd']     # dd = las luces de la pieza
    if not aires:
        print('No veo el aire en el proyecto. Revisa en iot.tuya.com > Devices que la cuenta de Smart Life esté '
              'vinculada y que el aire aparezca ahí.')
        return
    for i, a in enumerate(aires, 1):
        print('  %d. %s (id %s, categoría %s, llave %s)' % (i, a.get('name'), a.get('id'), a.get('category'),
                                                             oculto(a.get('key'))))
    n = 1 if len(aires) == 1 else int(input('¿Cuál es el aire? (número): ').strip())
    a = aires[n - 1]
    guardar({'id': a.get('id'), 'local_key': a.get('key'), 'ip': '', 'version': ''},
            mapa_desde_wizard(a.get('mapping') or {}))


def main(args):
    if '--desde-nube' in args:
        desde_nube()
    elif '--escanear' in args:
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
    elif '--estado' in args:
        try:
            estado()
        except Exception as e:
            print('No pude: %s' % str(e)[:150])
    elif '--probar' in args:
        probar()
    else:
        print(__doc__)


if __name__ == '__main__':
    main(sys.argv[1:])
