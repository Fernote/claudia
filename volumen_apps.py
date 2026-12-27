"""Volumen por programa (29-10): el mezclador de volumen de Windows por voz, sin Claude ni intérprete.

 - "baja Discord (a 30)", "sube el juego", "baja un poco Brave", "pon Discord al 50", "deja el juego en 40",
 "baja el volumen de Discord", "sube mucho Spotify".
 - "silencia Brave", "mutea Discord", "quita el sonido a Steam".
 - "quita el silencio a Discord", "desmutea Brave", "devuélvele el sonido a Discord".
 - "¿cuánto volumen tiene Discord?", "¿a cuánto está Brave?".
"El juego" = el juego abierto (modo_juego.juegos_abiertos). Los nombres se comparan "difuso" (rapidfuzz, como
tareas.py) contra los programas que tienen sonido abierto ahora (sesiones de audio de Windows).
NUNCA toca a Claudia/Claude (python, electron, voicevox y todo lo que viva en la carpeta del proyecto): "tu volumen" y
"baja la música / el volumen" siguen yendo a las órdenes de siempre (musica.py, volumen maestro).
Usa pycaw: AudioUtilities.GetAllSessions() + ISimpleAudioVolume (SetMasterVolume / SetMute), en un hilo con COM.
Sin teclas ni mouse.
"""
import os
import re
import threading
import unicodedata

try:
    from rapidfuzz import fuzz
except Exception:                                  # pragma: no cover
    fuzz = None

BASE = os.path.dirname(os.path.abspath(__file__))
PASO = 15

# alias dichos -> ejecutables (sin ".exe", minúsculas)
ALIAS = {
    'discord': ('discord',), 'brave': ('brave',), 'el navegador': ('brave', 'chrome', 'msedge', 'firefox'),
    'navegador': ('brave', 'chrome', 'msedge', 'firefox'), 'chrome': ('chrome',), 'google chrome': ('chrome',),
    'edge': ('msedge',), 'firefox': ('firefox',), 'steam': ('steam', 'steamwebhelper'), 'spotify': ('spotify',),
    'vlc': ('vlc',), 'obs': ('obs64', 'obs32', 'obs'), 'zoom': ('zoom',), 'teams': ('ms-teams', 'teams'),
    'whatsapp': ('whatsapp', 'whatsapp.root'), 'telegram': ('telegram',),
    'lol': ('league of legends',), 'league of legends': ('league of legends',), 'el lol': ('league of legends',),
    'sonidos del sistema': ('__sistema__',), 'sonidos de windows': ('__sistema__',),
}
NOMBRES = {'brave': 'Brave', 'discord': 'Discord', 'chrome': 'Chrome', 'msedge': 'Edge', 'firefox': 'Firefox',
           'steam': 'Steam', 'steamwebhelper': 'Steam', 'spotify': 'Spotify', 'vlc': 'VLC', 'obs64': 'OBS',
           'obs32': 'OBS', 'league of legends': 'League of Legends', 'whatsapp': 'WhatsApp', 'telegram': 'Telegram',
           'zoom': 'Zoom', 'ms-teams': 'Teams', '__sistema__': 'los sonidos del sistema'}
JUEGO = re.compile(r'^(?:el |mi |este |ese )?(?:juego|juegito|videojuego)$')
# lo que NO es un programa (sigue a las órdenes de siempre)
GENERICOS = re.compile(
    r'^(?:el |la |lo |los |las |un |una |mi |tu )?(?:volumen|musica|cancion|canciones|tema|sonido|audio|todo|sistema|'
    r'pc|computador|compu|equipo|general|youtube music|yt music|music|tu voz|voz|tuyo|tuya|claude|claudia|claudio|'
    r'claude|video|videos|eso|esto|esa|ese|ahi|aqui|poco|mucho|radio|parlantes?|audifonos|microfono|mic|'
    r'volumen general|del todo|de todo|maximo|minimo|tope|mitad|cero|nada|full)$')
_NOMBRES = re.compile(r'\b(claude|claudio|claudia|claude|claude|oye|porfa|por favor|po)\b')
_NUM = re.compile(r'\s+(?:al?|en|hasta(?: el)?|hasta)\s+(\d{1,3})(?:\s*%| por ciento)?$')
_CANTIDAD = re.compile(r'\s+(un poquito|un poco|poquito|mucho|harto|bastante|full)$|^(un poquito|un poco|mucho|harto) ')
_V_BAJAR = r'(?:baja|bajale|bajar|bajen|disminuye|disminuyele|reduce|reducele)'
_V_SUBIR = r'(?:sube|subele|subir|suban|aumenta|aumentale)'
_V_PONER = r'(?:pon|ponle|pone|deja|dejale|ajusta|cambia)'
_DEL = r'(?:(?:el |al )?(?:volumen|sonido|audio)\s+)?(?:(?:del?|de la|de los|al?|a la|a los|le|para)\s+)?'
_SILENCIAR = re.compile(r'^(?:silencia\w*|mutea\w*|mutear|pon en silencio|(?:quita|quitale|saca|sacale|apaga|apagale)'
                        r' el (?:sonido|audio)(?: (?:a|al|de|del|a la|de la))?)\s+(.+)$')
_SILENCIAR_FIN = re.compile(r'^(?:pon|pone|deja)\s+(?:a |al )?(.+?)\s+en silencio$')
_DESMUTEAR = re.compile(r'^(?:desmutea\w*|desilencia\w*|(?:quita|quitale|saca|sacale) el (?:silencio|mute)|'
                        r'(?:activa|activale|prende|devuelve|devuelvele|dale|vuelve a dar(?:le)?) (?:el )?sonido)'
                        r'(?: (?:a|al|de|del|a la|de la))?\s+(.+)$')
_CONSULTA = re.compile(r'^(?:(?:cuanto|cuanta|que) volumen (?:tiene|tienen|le queda a|hay en)|'
                       r'(?:a|en) cuanto (?:esta|tiene|anda|va)(?: el volumen)?(?: (?:de|del))?|'
                       r'como esta el volumen (?:de|del)|cuanto (?:esta|tiene|suena)(?: el volumen)?(?: (?:de|del))?|'
                       r'que volumen (?:tiene|lleva))\s+(.+)$')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ% ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _app(x):
    x = re.sub(r'^(?:el|la|los|las|a|al|de|del)\s+', '', (x or '').strip())
    x = re.sub(r'\s+(?:por favor|porfa|ya|ahora|altiro|al tiro|po)$', '', x).strip()
    if not x or len(x.split()) > 4 or x[0].isdigit():
        return ''
    if GENERICOS.match(x) or GENERICOS.match('el ' + x):
        return ''
    if re.search(r'\b(microfono|mic|ensordece\w*|llamada|canal|tu|mi voz|cancion|musica)\b', x):
        return ''
    return x


def entender(texto):
    """{'accion': bajar|subir|poner|silenciar|desmutear|consultar, 'app': dicho, 'nivel': int|None,
 'paso': int|None} o None. Solo la FORMA: si el programa existe se ve en hacer()."""
    n = re.sub(r'\s+', ' ', _NOMBRES.sub(' ', normalizar(texto))).strip()
    if not n or len(n.split()) > 10:
        return None
    m = _CONSULTA.match(n)
    if m:
        app = _app(m.group(1))
        return {'accion': 'consultar', 'app': app, 'nivel': None, 'paso': None} if app else None
    for patron, accion in ((_DESMUTEAR, 'desmutear'), (_SILENCIAR, 'silenciar'), (_SILENCIAR_FIN, 'silenciar')):
        m = patron.match(n)
        if m:
            # 17-11 (_antes_discord_mute): "mutea/silencia/desmutea (el) Discord" = TU micrófono en Discord
            # (discord_claude, botón Silenciar). Para el volumen de la app: "quita el sonido a Discord",
            # "pon Discord en silencio", "quita el silencio a Discord", "devuélvele el sonido a Discord".
            if re.match(r'^(?:silencia\w*|mutea\w*|mutear|desmutea\w*|desilencia\w*)\s', n) and \
                    re.match(r'^(?:(?:el|al|a|de|del|mi|en|por)\s+)*(?:discord|discor|diskord)$', m.group(1).strip()):
                return None
            app = _app(m.group(1))
            return {'accion': accion, 'app': app, 'nivel': None, 'paso': None} if app else None
    nivel = None
    m = _NUM.search(n)
    if m:
        nivel = min(100, int(m.group(1)))
        n = n[:m.start()].strip()
    paso = PASO
    m = _CANTIDAD.search(n)
    if m:
        c = m.group(1) or m.group(2)
        paso = 5 if 'poco' in c or 'poquito' in c else 30
        n = _CANTIDAD.sub(' ', n).strip()
        n = re.sub(r'\s+', ' ', n)
    for verbo, accion in ((_V_BAJAR, 'bajar'), (_V_SUBIR, 'subir'), (_V_PONER, 'poner')):
        m = re.match(r'^' + verbo + r'\s+(?:(un poquito|un poco|mucho|harto)\s+)?' + _DEL + r'(.+)$', n)
        if not m:
            continue
        if m.group(1):
            paso = 5 if 'poco' in m.group(1) else 30
        app = _app(m.group(2))
        if not app:
            return None
        if accion == 'poner' and nivel is None:
            return None                                # "pon Discord" = abrirlo, no volumen
        return {'accion': 'poner' if nivel is not None else accion, 'app': app, 'nivel': nivel,
                'paso': paso if nivel is None else None}
    return None


# ------------------------------------------------------------------ sesiones de audio (pycaw, en un hilo con COM)
def _en_hilo(fn, *args):
    caja = {}

    def correr():
        # cierres COM 11-11: antes CoInitialize() = modo "un solo hilo" (STA), distinto del resto de Claudia
        # (multihilo, sys.coinit_flags = 0). Los objetos de pycaw que quedaban en ciclos los liberaba el recolector
        # en OTRO hilo cuando este ya había muerto -> "access violation" en _compointer_base.__del__.
        # Ahora: multihilo como todo Claudia, se liberan aquí mismo (gc) y se cierra COM de este hilo.
        ini = False
        try:
            import comtypes
            try:
                comtypes.CoInitializeEx(0)               # COINIT_MULTITHREADED
                ini = True
            except OSError:
                pass
        except Exception:
            pass
        try:
            caja['r'] = fn(*args)
        except Exception as e:
            caja['e'] = e.with_traceback(None)          # sin las variables del hilo (objetos COM)
        finally:
            try:
                import gc
                gc.collect()
            except Exception:
                pass
            if ini:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
    h = threading.Thread(target=correr, daemon=True, name='volumen_apps')
    h.start()
    h.join(6)
    if 'e' in caja:
        raise caja['e']
    if 'r' not in caja:
        raise TimeoutError('Windows no respondió al leer el mezclador de volumen')
    return caja['r']


def protegido(exe, ruta=''):
    """Claudia/Claude y sus piezas: nunca se tocan por aquí."""
    e = (exe or '').lower()
    r = (ruta or '').lower().replace('/', '\\')
    if e.startswith('python') or e in ('electron', 'run', 'voicevox', 'voicevox_engine', 'ffmpeg', 'ffplay'):
        return True
    return bool(r) and r.startswith(BASE.lower().rstrip('\\') + '\\')


def _sesiones_crudas():
    from pycaw.pycaw import AudioUtilities
    out = []
    for s in AudioUtilities.GetAllSessions():
        try:
            p = s.Process
            if p is None:
                exe, ruta = '__sistema__', ''
            else:
                exe = os.path.splitext(p.name())[0].lower()
                try:
                    ruta = p.exe()
                except Exception:
                    ruta = ''
            out.append((exe, ruta, s))
        except Exception:
            continue
    return out


def _listar():
    grupos = {}
    for exe, ruta, s in _sesiones_crudas():
        if protegido(exe, ruta):
            continue
        try:
            v = s.SimpleAudioVolume
            vol, mudo = round(v.GetMasterVolume() * 100), bool(v.GetMute())
        except Exception:
            continue
        g = grupos.setdefault(exe, {'exe': exe, 'nombre': NOMBRES.get(exe) or exe.capitalize(), 'vol': vol,
                                    'mudo': mudo})
        g['vol'] = max(g['vol'], vol)
        g['mudo'] = g['mudo'] and mudo
    return list(grupos.values())


def sesiones():
    """[{'exe', 'nombre', 'vol' (0-100), 'mudo'}] por programa (sin Claudia/Claude)."""
    return _en_hilo(_listar)


def _aplicar(exes, nivel, mudo):
    hechos = 0
    for exe, ruta, s in _sesiones_crudas():
        if exe not in exes or protegido(exe, ruta):
            continue
        v = s.SimpleAudioVolume
        if nivel is not None:
            v.SetMasterVolume(max(0.0, min(1.0, nivel / 100.0)), None)
        if mudo is not None:
            v.SetMute(1 if mudo else 0, None)
        hechos += 1
    return hechos


def aplicar(exes, nivel=None, mudo=None):
    """Pone el volumen (0-100) y/o el silencio a TODAS las sesiones de esos ejecutables. Devuelve cuántas tocó."""
    return _en_hilo(_aplicar, tuple(exes), nivel, mudo)


def juegos(extra=()):
    """[(nombre, exe)] de los juegos abiertos (modo_juego.py)."""
    try:
        import modo_juego
        return modo_juego.juegos_abiertos(extra)
    except Exception:
        return []


# ------------------------------------------------------------------ elegir y hacer
def conocida(app):
    return bool(JUEGO.match(app or '')) or (app or '') in ALIAS or (
        fuzz is not None and any(len(k) >= 4 and fuzz.ratio(app, k) >= 88 for k in ALIAS))


def _alias(app):
    if app in ALIAS:
        return ALIAS[app]
    if fuzz is not None:
        mejor = max(((fuzz.ratio(app, k), k) for k in ALIAS if len(k) >= 4), default=(0, ''))
        if mejor[0] >= 88:
            return ALIAS[mejor[1]]
    return None


def elegir(app, lista, lista_juegos=()):
    """('ok', [grupos]) | ('sin_sonido', nombre) | ('sin_juego', None) | ('nada', None)."""
    if JUEGO.match(app):
        if not lista_juegos:
            return ('sin_juego', None)
        exes = {e for _, e in lista_juegos}
        gs = [g for g in lista if g['exe'] in exes]
        if not gs:
            return ('sin_sonido', lista_juegos[0][0])
        for g in gs:
            g['nombre'] = next((nom for nom, e in lista_juegos if e == g['exe']), g['nombre'])
        return ('ok', gs)
    exes = _alias(app)
    if exes:
        gs = [g for g in lista if g['exe'] in exes]
        if gs:
            return ('ok', gs)
        return ('sin_sonido', NOMBRES.get(exes[0]) or app.capitalize())
    if fuzz is None or not lista:
        return ('nada', None)
    puntajes = []
    for g in lista:
        nom = normalizar(g['nombre'])
        p = max(fuzz.WRatio(app, nom), fuzz.ratio(app, g['exe']), 100 if app == g['exe'] else 0)
        if len(app) >= 4 and (app in g['exe'] or app in nom):
            p = max(p, 90)
        puntajes.append((p, g))
    puntajes.sort(key=lambda x: -x[0])
    if puntajes[0][0] >= 82 and (len(puntajes) == 1 or puntajes[0][0] - puntajes[1][0] >= 8):
        return ('ok', [puntajes[0][1]])
    return ('nada', None)


def _nombre(gs):
    nombres = []
    for g in gs:
        if g['nombre'] not in nombres:
            nombres.append(g['nombre'])
    return ' y '.join(nombres)


def hacer(pedido, lista=None, lista_juegos=None, extra_juegos=()):
    """Texto para decir, o None si el programa no existe y no es un nombre conocido (no era para aquí)."""
    app = pedido['app']
    try:
        if lista is None:
            lista = sesiones()
        if lista_juegos is None:
            lista_juegos = juegos(extra_juegos) if JUEGO.match(app) else []
    except Exception:
        if conocida(app):
            return 'No pude leer el mezclador de volumen de Windows ahora.'
        return None
    estado, gs = elegir(app, lista, lista_juegos)
    if estado == 'nada':
        return None
    if estado == 'sin_juego':
        return 'No veo ningún juego abierto.'
    if estado == 'sin_sonido':
        return '%s no está usando el sonido ahora, así que no tengo de dónde %s.' % (
            gs, 'leer el volumen' if pedido['accion'] == 'consultar' else 'ajustarlo')
    nombre = _nombre(gs)
    exes = [g['exe'] for g in gs]
    vol = max(g['vol'] for g in gs)
    mudo = all(g['mudo'] for g in gs)
    acc = pedido['accion']
    try:
        if acc == 'consultar':
            return '%s está al %d por ciento%s.' % (nombre, vol, ', pero silenciado' if mudo else '')
        if acc == 'silenciar':
            if mudo:
                return '%s ya estaba silenciado.' % nombre
            aplicar(exes, mudo=True)
            return 'Silencié %s. Para devolverle el sonido di: quita el silencio a %s.' % (nombre, nombre)
        if acc == 'desmutear':
            nuevo = None if vol > 0 else 50
            aplicar(exes, nivel=nuevo, mudo=False)
            return 'Listo, %s vuelve a sonar, al %d por ciento.' % (nombre, nuevo or vol)
        if acc == 'poner':
            nivel = pedido['nivel']
        elif acc == 'subir':
            nivel = min(100, vol + (pedido.get('paso') or PASO))
            if vol >= 100 and not mudo:
                return '%s ya está al máximo. Si quieres más, sube el volumen general.' % nombre
        else:
            nivel = max(0, vol - (pedido.get('paso') or PASO))
            if vol <= 0:
                return '%s ya está en cero.' % nombre
        aplicar(exes, nivel=nivel, mudo=False if nivel > 0 else None)
        return '%s al %d por ciento.' % (nombre, nivel)
    except Exception:
        return 'No pude cambiar el volumen de %s.' % nombre
