"""Luces RGB de la tarjeta gráfica (MSI GeForce RTX 3070 Gaming X Trio) con OpenRGB, sin Claude (28-10-2026).

Lo usan claudia.py (voz: "Claude, pon la gráfica en rojo", botones del celular), pc_cli.py ("luces <color|modo>") y
el arranque de Claudia ("luces_al_iniciar": vuelve a poner el último color, en segundo plano y con retraso).

Cómo funciona:
- OpenRGB 1.1 portable (config "openrgb_exe"). La gráfica va por NvAPI I2C: no necesita PawnIO ni administrador.
- Usa su PROPIA carpeta de ajustes de OpenRGB (openrgb_claudia\\, con "--config") donde solo está activo el detector
 de la gráfica: tarda ~0,3 s en vez de ~8 s (el receptor del mouse Logitech y el teclado EVision tardaban). La
 configuración normal de OpenRGB (%APPDATA%\\OpenRGB) no se toca.
- OpenRGB escribe sus errores en la consola de quien lo abre (AttachConsole) y siempre sale con código 0. Por eso se
 corre a través de este mismo archivo ("python luces.py --consola <salida> <OpenRGB...>") con CREATE_NO_WINDOW
 (consola sin ventana: nada aparece en pantalla) y se lee lo que escribió: "Error: ..." = no se aplicó.
- Modos reales de la gráfica (OpenRGB --list-detailed, 28-10): Direct Rainbow Raindrop Magic Patrolling Streaming
 Lightning Wave Meteor Stack Rhythm Flowing Whirling Twisting Laminating Fadein Breathing Flashing Doubleflashing
 Off. No existe "static": el color fijo es "Direct". LEDs: 'Color 1' 'Color 2' 'Color 3'.
- Los ventiladores del gabinete van a la fuente con control remoto: NO se pueden controlar desde el PC.
"""
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(BASE, 'config.json')
CARPETA_OPENRGB = os.path.join(BASE, 'openrgb_claudia')           # ajustes propios de OpenRGB (solo la gráfica)
OPENRGB_EXE = r'C:\Herramientas\OpenRGB\OpenRGB Windows 64-bit\OpenRGB.exe'
DISPOSITIVO = 'MSI GeForce RTX 3070 Gaming X Trio'               # por nombre: si no la detecta, OpenRGB da error
DETECTOR = 'MSI GeForce RTX 3070 Gaming X Trio'
N_LEDS = 3
TOPE_S = 25                                                      # tope de tiempo por cambio
CREATE_NO_WINDOW = 0x08000000

# colores en español -> RGB (orden: los nombres largos primero)
COLORES = [
    ('turquesa', '39C5BB', (r'color (?:de )?claude', r'verde agua', r'aguamarina', r'turquesa', r'turquesas',
                            r'turqueza', r'color claude')),
    ('celeste', '7FD4FF', (r'celeste', r'celestes', r'azul cielo', r'azul claro', r'calipso')),
    ('azul', '0000FF', (r'azul', r'azules')),
    ('rojo', 'FF0000', (r'rojo', r'roja', r'rojos', r'rojas', r'colorado')),
    ('rosado', 'FF3FA0', (r'rosado', r'rosada', r'rosa', r'rosados', r'rosadas', r'rosas', r'fucsia', r'fuxia', r'magenta')),
    ('morado', '8A2BE2', (r'morado', r'morada', r'violeta', r'purpura', r'lila', r'morados', r'moradas', r'violetas')),
    ('verde', '00FF00', (r'verde', r'verdes')),
    ('amarillo', 'FFC800', (r'amarillo', r'amarilla', r'amarillos', r'amarillas', r'dorado')),
    ('naranjo', 'FF6400', (r'naranjo', r'naranja', r'anaranjado', r'naranjos', r'naranjas')),
    ('blanco', 'FFFFFF', (r'blanco', r'blanca', r'blancos', r'blancas')),
]
NOMBRE_DE_HEX = {h: n for n, h, _ in COLORES}
_ALIAS = sorted(((a, n) for n, _h, alias in COLORES for a in alias), key=lambda x: -len(x[0]))
_RE_COLOR = re.compile(r'\b(' + '|'.join(a for a, _ in _ALIAS) + r')\b')
_ALIAS_A_NOMBRE = {a.replace('(?:de )?', ''): n for a, n in _ALIAS}

# modo -> (modo de OpenRGB, usa colores, cómo se dice)
MODOS = {
    'fijo': ('direct', True, 'fija'),
    'respirando': ('breathing', True, 'respirando'),
    'parpadeo': ('flashing', True, 'parpadeando'),
    'arcoiris': ('rainbow', False, 'en arcoíris'),
    'ola': ('wave', False, 'en ola de colores'),
    'apagado': ('off', False, 'apagada'),
}
POR_DEFECTO = {'modo': 'fijo', 'colores': ['39C5BB', '7FD4FF'], 'nombre': 'turquesa y celeste'}

_LOCK = threading.Lock()
ultimo_error = ''
ultimo_guardado = None                                           # lo último aplicado (para guardar_config de Claudia)


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


# ----------------------------------------------------------------- entender frases
_OBJETO = r'(grafica|graficas|tarjeta de video|tarjeta grafica|tarjeta de la grafica|gpu|rgb|luces|luz|leds?|' \
          r'iluminacion|lucecitas|colores de la grafica)'
_RE_OBJETO = re.compile(r'\b' + _OBJETO + r'\b')
_RE_OTROS = re.compile(r'\b(ventilador|ventiladores|gabinete|case|fans?|teclado|mouse|raton|audifonos|fuente)\b')
_RE_APAGAR = re.compile(r'\b(apaga|apagar|apagame|apagues|apague|apagala|apagalas|quita|quitale|saca)\b')
_RE_PRENDER = re.compile(r'\b(prende|prender|prendeme|enciende|encender|enciendeme|prendela|prendelas|enciendelas|'
                         r'vuelve a prender|vuelve a encender)\b')
_RE_PREGUNTA = re.compile(r'\b(de que color|que color|como (?:esta|estan|tienes)|cual es el color|que modo)\b')
_RE_MODO = [
    ('arcoiris', re.compile(r'\b(arcoiris|arco iris|arcoíris|rainbow|todos los colores|multicolor)\b')),
    ('respirando', re.compile(r'\b(respirando|respira|respiracion|respirar|breathing|latiendo|que respire)\b')),
    ('parpadeo', re.compile(r'\b(parpadeando|parpadeo|parpadea|parpadear|intermitente|flash)\b')),
    ('ola', re.compile(r'\b(ola|olas|onda|ondas|wave)\b')),
    ('fijo', re.compile(r'\b(fijo|fija|fijos|quieto|quieta|sin efecto|sin efectos)\b')),
]
# "hazme una gráfica de barras roja", "la luz nocturna", "apaga la pantalla": no son las luces
_RE_NO = re.compile(r'\b(hazme|haz una|haz un|crea|dibuja|grafico|graficos|de barras|de torta|de lineas|excel|'
                    r'nocturna|del sol|de la luz electrica|cuenta de la luz|boleta|pantalla|monitor|celular|'
                    r'semaforo|youtube|video de|cancion|musica)\b')


def colores_en(n):
    """Lista de (nombre, hex) en el orden en que se dicen (sin repetir)."""
    vistos, salida = set(), []
    for m in _RE_COLOR.finditer(n):
        nombre = _ALIAS_A_NOMBRE.get(m.group(1)) or next((x for a, x in _ALIAS if re.fullmatch(a, m.group(1))), None)
        if nombre and nombre not in vistos:
            vistos.add(nombre)
            salida.append((nombre, next(h for x, h, _ in COLORES if x == nombre)))
    return salida[:N_LEDS]


def _nombre(colores):
    nombres = [NOMBRE_DE_HEX.get(h, '#' + h) for h in colores]
    return nombres[0] if len(nombres) == 1 else ', '.join(nombres[:-1]) + ' y ' + nombres[-1]


def entender(texto):
    """None si no es de las luces de la gráfica. Si no, dict con 'tipo':
 'aplicar' (+ 'modo', 'colores' [hex], 'nombre') | 'estado' | 'no_se_puede' (+ 'texto') | 'falta' (+ 'texto')
 """
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ey|hola) )?(?:claude|claudio|claudia|claude|claude)\b ?', '', n).strip()
    if not n or len(n.split()) > 16:
        return None
    colores = colores_en(n)
    modo = next((m for m, r in _RE_MODO if r.search(n)), None)
    objeto = _RE_OBJETO.search(n)
    otros = _RE_OTROS.search(n)
    if _RE_NO.search(n) and not re.search(r'\b(luces|rgb|leds?) de la (grafica|tarjeta)\b', n):
        return None
    # ventiladores del gabinete / teclado / mouse: no se controlan desde aquí
    if otros and (objeto or colores or modo or _RE_APAGAR.search(n) or _RE_PRENDER.search(n)) and \
            not re.search(r'\b(grafica|gpu|tarjeta)\b', n):
        if re.search(r'\b(ventilador|ventiladores|gabinete|case|fans?|fuente)\b', n):
            return {'tipo': 'no_se_puede', 'texto': 'Los ventiladores del gabinete van conectados a la fuente y se '
                                                     'cambian con su control remoto: desde el PC no los puedo mover.'}
        if objeto or colores or modo:
            return {'tipo': 'no_se_puede', 'texto': 'Por ahora solo manejo las luces de la gráfica.'}
        return None
    if not objeto:
        return None
    solo_grafica = not re.search(r'\b(luces|luz|leds?|rgb|iluminacion|lucecitas|colores)\b', n)
    # "la gráfica" sola (sin "luces") necesita un color, un modo o apagar/prender: "¿cómo está la gráfica?" no es esto
    if _RE_PREGUNTA.search(n) and not colores and (not solo_grafica or re.search(r'\bcolor\b', n)):
        return {'tipo': 'estado'}
    if _RE_APAGAR.search(n) and not colores and modo in (None, 'fijo'):
        return {'tipo': 'aplicar', 'modo': 'apagado', 'colores': [], 'nombre': 'apagada'}
    if _RE_PRENDER.search(n) and not colores and not modo:
        return {'tipo': 'aplicar', 'modo': 'prender', 'colores': [], 'nombre': ''}
    if modo is None and colores:
        modo = 'fijo'
    if modo is None:
        if solo_grafica:
            return None
        if re.search(r'\b(pon|ponle|ponme|cambia|cambiale|cambiame|deja|dejala|dejalas|cambien|colorea)\b', n):
            return {'tipo': 'falta', 'texto': 'Dime un color o un efecto: turquesa y celeste, rojo, arcoíris, '
                                              'respirando... o que las apague.'}
        return None
    usa_color = MODOS[modo][1]
    hexes = [h for _, h in colores] if usa_color else []
    if usa_color and not hexes:
        hexes = list(ultimo().get('colores') or POR_DEFECTO['colores'])
    return {'tipo': 'aplicar', 'modo': modo, 'colores': hexes,
            'nombre': _nombre(hexes) if hexes else MODOS[modo][2]}


# ----------------------------------------------------------------- estado guardado (config.json "luces_grafica")
def _leer_config():
    try:
        with open(CONFIG_PATH, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def ultimo():
    d = _leer_config().get('luces_grafica')
    return d if isinstance(d, dict) and d.get('modo') in MODOS else {}


def guardar(estado):
    """Guarda en config.json sin perder las demás claves (como guardar_config de claudia.py)."""
    datos = _leer_config()
    if not datos:
        return
    datos['luces_grafica'] = estado
    with open(CONFIG_PATH, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)


def texto_estado():
    u = ultimo()
    if not u:
        return 'Todavía no le he cambiado las luces a la gráfica.'
    if u['modo'] == 'apagado':
        return 'Las luces de la gráfica están apagadas.'
    if u['modo'] == 'fijo':
        return 'La gráfica está %s.' % u.get('nombre', 'encendida')
    if MODOS[u['modo']][1] and u.get('colores'):
        return 'La gráfica está %s, %s.' % (MODOS[u['modo']][2], _nombre(u['colores']))
    return 'La gráfica está %s.' % MODOS[u['modo']][2]


# ----------------------------------------------------------------- OpenRGB
def _exe(cfg=None):
    return (cfg or {}).get('openrgb_exe') or _leer_config().get('openrgb_exe') or OPENRGB_EXE


def _python_consola():
    """Python con consola (python.exe, no pythonw): el del venv de Claudia o el que está corriendo."""
    for p in (os.path.join(BASE, 'venv', 'Scripts', 'python.exe'),
              os.path.join(os.path.dirname(sys.executable), 'python.exe'), sys.executable):
        if os.path.exists(p):
            return p
    return sys.executable


def preparar_carpeta(exe=None):
    """Crea openrgb_claudia\\OpenRGB.json (copia de la config normal con solo el detector de la gráfica). True si hay."""
    destino = os.path.join(CARPETA_OPENRGB, 'OpenRGB.json')
    if os.path.exists(destino):
        return True
    origen = os.path.join(os.environ.get('APPDATA', ''), 'OpenRGB', 'OpenRGB.json')
    try:
        with open(origen, encoding='utf-8') as f:
            j = json.load(f)
        d = j['Detectors']['detectors']
        if DETECTOR not in d:
            return False
        for k in d:
            d[k] = (k == DETECTOR)
        os.makedirs(CARPETA_OPENRGB, exist_ok=True)
        with open(destino, 'w', encoding='utf-8') as f:
            json.dump(j, f, indent=4)
        return True
    except Exception:
        return False


def _limpiar_logs(dejar=10):
    try:
        logs = sorted(glob.glob(os.path.join(CARPETA_OPENRGB, 'logs', 'OpenRGB_*.log')), key=os.path.getmtime)
        for p in logs[:-dejar]:
            os.remove(p)                       # registros propios de OpenRGB de esta carpeta (no del usuario)
    except Exception:
        pass


def argumentos(modo, colores):
    om, usa_color, _ = MODOS[modo]
    a = ['--noautoconnect', '--loglevel', '0', '--device', DISPOSITIVO, '--mode', om]
    if usa_color and colores:
        c = list(colores)
        while len(c) < N_LEDS:                 # 1 color = los 3 LEDs; 2 = alterna (1, 2, 1)
            c.append(c[len(c) % len(colores)] if len(colores) > 1 else c[0])
        a += ['--color', ','.join(c[:N_LEDS])]
    return a


def _correr(args, cfg=None, tope=TOPE_S):
    """(ok, mensaje). Corre OpenRGB sin ventana y lee lo que escribió en su consola."""
    exe = _exe(cfg)
    if not os.path.exists(exe):
        return False, 'no encontré OpenRGB (%s)' % exe
    extra = ['--config', CARPETA_OPENRGB] if preparar_carpeta(exe) else []
    os.makedirs(os.path.join(BASE, 'tmp'), exist_ok=True)
    salida = os.path.join(BASE, 'tmp', 'luces_salida_%d_%d.txt' % (os.getpid(), threading.get_ident()))
    try:
        r = subprocess.run([_python_consola(), '-B', os.path.abspath(__file__), '--consola', salida, str(tope), exe]
                           + extra + args, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=tope + 10, cwd=BASE)
        try:
            with open(salida, encoding='utf-8') as f:
                texto = f.read()
        except Exception:
            texto = ''
        if r.returncode == 3:
            return False, 'OpenRGB no terminó a tiempo'
        errores = [ln.strip() for ln in texto.splitlines() if ln.strip().startswith('Error')]
        if errores:
            return False, errores[0][:200]
        return True, ''
    except subprocess.TimeoutExpired:
        return False, 'OpenRGB no terminó a tiempo'
    except Exception as e:
        return False, str(e)[:200]
    finally:
        try:
            os.remove(salida)
        except Exception:
            pass
        _limpiar_logs()


def aplicar(modo, colores=None, nombre='', guardar_en_config=True, cfg=None):
    """Aplica y devuelve (ok, texto para decir). Uno a la vez: si hay otro en curso, espera hasta el tope."""
    global ultimo_error, ultimo_guardado
    if modo == 'prender':
        u = ultimo()
        if not u or u.get('modo') == 'apagado':
            u = dict(u.get('antes') or POR_DEFECTO) if u else dict(POR_DEFECTO)
        modo, colores, nombre = u['modo'], u.get('colores') or [], u.get('nombre') or ''
    if modo not in MODOS:
        return False, 'Ese efecto no lo tiene la gráfica.'
    colores = [c.upper().lstrip('#') for c in (colores or [])]
    if not nombre:
        nombre = _nombre(colores) if colores and MODOS[modo][1] else MODOS[modo][2]
    if not _LOCK.acquire(timeout=TOPE_S):
        return False, 'Estoy terminando de cambiar las luces, pídemelo de nuevo en un rato.'
    try:
        ok, msg = _correr(argumentos(modo, colores), cfg)
    finally:
        _LOCK.release()
    if not ok:
        ultimo_error = msg
        return False, 'No pude cambiar las luces de la gráfica.'
    ultimo_error = ''
    estado = {'modo': modo, 'colores': colores if MODOS[modo][1] else [], 'nombre': nombre, 't': int(time.time())}
    if modo == 'apagado':                      # para "prende las luces": vuelve a lo de antes
        u = ultimo()
        if u and u.get('modo') != 'apagado':
            estado['antes'] = {k: u[k] for k in ('modo', 'colores', 'nombre') if k in u}
        elif u.get('antes'):
            estado['antes'] = u['antes']
    ultimo_guardado = estado
    if guardar_en_config:
        try:
            guardar(estado)
        except Exception:
            pass
    return True, texto_listo(modo, nombre, colores)


def texto_listo(modo, nombre, colores=None):
    if modo == 'apagado':
        return 'Listo, apagué las luces de la gráfica.'
    if modo == 'fijo':
        return 'Listo, la gráfica quedó %s.' % nombre
    if MODOS[modo][1] and colores:
        return 'Listo, la gráfica quedó %s, %s.' % (MODOS[modo][2], _nombre(colores))
    return 'Listo, la gráfica quedó %s.' % MODOS[modo][2]


def hacer(orden, guardar_en_config=True, cfg=None):
    """Lo que devolvió entender() -> texto para decir."""
    if not orden:
        return ''
    if orden['tipo'] == 'estado':
        return texto_estado()
    if orden['tipo'] in ('no_se_puede', 'falta'):
        return orden['texto']
    return aplicar(orden['modo'], orden.get('colores'), orden.get('nombre', ''), guardar_en_config, cfg)[1]


def al_iniciar(cfg=None, log=None, retraso=None):
    """Al arrancar Claudia ("luces_al_iniciar"): espera y vuelve a poner el último color guardado (en un hilo)."""
    cfg = cfg or {}
    time.sleep(float(cfg.get('luces_retraso_s', 20) if retraso is None else retraso))
    u = cfg.get('luces_grafica') or ultimo()
    if not isinstance(u, dict) or u.get('modo') not in MODOS:
        return
    ok, texto = aplicar(u['modo'], u.get('colores'), u.get('nombre', ''), guardar_en_config=False, cfg=cfg)
    if log:
        log('Luces de la gráfica al iniciar: %s' % (u.get('nombre') or u['modo']) if ok else
            'Luces de la gráfica: no pude ponerlas al iniciar (%s)' % ultimo_error, 'g' if ok else 'a')


# ----------------------------------------------------------------- pc_cli
def cli(resto):
    """pc_cli.py luces <color|modo|estado>."""
    r = normalizar(resto)
    if not r or r in ('estado', 'como esta', 'color'):
        return texto_estado()
    if r in ('modos', 'efectos', 'ayuda'):
        return ('Colores: ' + ', '.join(n for n, _, _ in COLORES) + ' (hasta 3, p. ej. "turquesa y celeste"). '
                'Efectos: fijo, respirando, parpadeo, arcoiris, ola, apagar, prender.')
    o = entender('luces ' + r)
    if not o or o['tipo'] == 'estado':
        o = entender(r)
    if not o:
        return 'No entendí "%s". Usa: luces <color(es)> | arcoiris | respirando <color> | apagar | prender.' % resto
    t = hacer(o)
    return t + (' (%s)' % ultimo_error if ultimo_error and t.startswith('No pude') else '')


# ----------------------------------------------------------------- ayudante de consola (proceso aparte)
def _modo_consola(salida, tope, args):
    """Corre OpenRGB dentro de la consola sin ventana de este proceso y copia lo que escribió (AttachConsole)."""
    import ctypes
    from ctypes import wintypes

    class COORD(ctypes.Structure):
        _fields_ = [('X', ctypes.c_short), ('Y', ctypes.c_short)]
    k = ctypes.windll.kernel32
    h = k.GetStdHandle(-11)
    ancho, alto = 250, 600
    k.SetConsoleScreenBufferSize(h, COORD(ancho, alto))
    codigo = 0
    try:
        subprocess.run(args, timeout=tope, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        codigo = 3
    buf = ctypes.create_unicode_buffer(ancho * alto)
    leidos = wintypes.DWORD()
    k.ReadConsoleOutputCharacterW(h, buf, ancho * alto, COORD(0, 0), ctypes.byref(leidos))
    txt = buf.value[:leidos.value]
    lineas = [txt[i:i + ancho].rstrip() for i in range(0, len(txt), ancho)]
    with open(salida, 'w', encoding='utf-8') as f:
        f.write('\n'.join(x for x in lineas if x))
    return codigo


if __name__ == '__main__':
    if len(sys.argv) > 4 and sys.argv[1] == '--consola':
        sys.exit(_modo_consola(sys.argv[2], float(sys.argv[3]), sys.argv[4:]))
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print(cli(' '.join(sys.argv[1:])))
