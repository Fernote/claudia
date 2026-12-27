"""Modo "voy a jugar" y "modo trabajo" (11-11, sin tokens). Lo llama claudia.py (_comando_modo_jugar).

"Claude, voy a jugar" / "modo juego" / "voy a jugar LoL":
 1. Cierra los programas del TRABAJO que estén abiertos (Chat, Teams, Outlook, Word, Excel, PowerPoint, OneNote,
 AnyDesk, Zoom, Acrobat y las carpetas de proyectos). Con el cierre amable de tareas.py (como con la X); si
 alguno no se cierra, NO se fuerza. Nunca toca lo protegido de tareas.py (Windows, antivirus, NVIDIA,
 Claudia/Claude, Claude Code, consolas, OneDrive) ni Discord, Brave (ni sus pestañas), la música o los juegos.
 2. Lo que tenga cambios sin guardar (título con "*", "●", "sin guardar", o "Documento1"/"Libro1" nuevos) NO se
 cierra: se avisa.
 3. La primera vez dice la lista y pregunta sí/no; con "sí" guarda la lista aprobada en config
 "modo_juego_cerrar" (claves de TRABAJO) y desde ahí cierra sin preguntar.
 4. Baja el brillo de las pantallas a "modo_juego_brillo" (%; 0/false = no tocar) SOLO si el monitor acepta
 control de brillo (DDC/CI por dxva2 de Windows); si no, se omite. Guarda el brillo de antes en
 memoria\\modo_jugar.json para volverlo en el modo trabajo.
 5. Si no suena nada, pone música: "modo_juego_playlist" (o "rutina_playlist") de tus playlists, o si no hay,
 una lista animada (musica.cambiar_animo: respeta la lista negra). "modo_juego_musica": false = no poner.
 6. Si nombró un juego, lo abre (pc.abrir_juego).
"Claude, modo trabajo" / "voy a trabajar": abre "modo_trabajo_abrir" (por defecto lo más usado en horario laboral
según horas.py, máx. 4), pausa la música ("modo_trabajo_musica": "pausar" | "nada") y vuelve el brillo de antes.
Nada de teclado ni mouse. Pruebas: pruebas\\prueba_modo_juego.py."""
import ctypes
import datetime as dt
import json
import os
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'modo_jugar.json')
HORAS_DIR = os.path.join(BASE, 'memoria', 'horas')

# clave (como la anota horas.py en 'a') -> (ejecutables, nombre para decir y para abrir)
TRABAJO = {
    'slack': ({'slack.exe'}, 'Slack'),
    'teams': ({'ms-teams.exe', 'teams.exe', 'msteams.exe'}, 'Teams'),
    'outlook': ({'outlook.exe', 'olk.exe'}, 'Outlook'),
    'word': ({'winword.exe'}, 'Word'),
    'excel': ({'excel.exe'}, 'Excel'),
    'powerpoint': ({'powerpnt.exe'}, 'PowerPoint'),
    'onenote': ({'onenote.exe'}, 'OneNote'),
    'anydesk': ({'anydesk.exe'}, 'AnyDesk'),
    'zoom': ({'zoom.exe'}, 'Zoom'),
    'acrobat': ({'acrobat.exe', 'acrord32.exe'}, 'Acrobat'),
    'proyectos': (set(), 'las carpetas de proyectos'),     # ventanas del Explorador con un proyecto en el título
}
CERRAR_DEF = list(TRABAJO)
# nunca se cierran aunque alguien los ponga en la lista (además de lo protegido de tareas.py)
NUNCA_EXE = {'discord.exe', 'brave.exe', 'chrome.exe', 'msedge.exe', 'firefox.exe', 'opera.exe', 'spotify.exe',
             'onedrive.exe', 'claude.exe', 'explorer.exe'}
# título de una ventana con cambios sin guardar
SIN_GUARDAR = re.compile(r'^\s*\*|\*\s*(-|$)|●|\b(sin guardar|no guardado|unsaved|modified|modificado)\b|'
                         r'^(documento|libro|presentaci[oó]n|document|book|presentation)\s?\d+\b', re.I)


# ----------------------------------------------------------------- entender la frase
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


_INICIO = r'^(?:(?:oye|hey|claude|claudia|claude|ya|bueno|ahora|listo|ok|okey|y|bien|weno|pucha)\s+)*'
_FIN = r'(?:\s+(?:claude|po|porfa|por favor|ahora|ya|altiro|al tiro|ahora ya))*$'
# "gaming"/"gamer" y como lo escribe Whisper (11-11 tarde): gaming, gamin, gaiming, gueming, geiming, gueiming, gamer,
# gueimer, geimer (con o sin la g final; también "game"/"gueim")
_GAMING = r'(?:g(?:a|ai|ue|e|uei|ei)min[g]?|g(?:a|ue|e|uei|ei)mer|game|gueim|geim)'
_MODO_JUEGO = re.compile(_INICIO + r'(?:activa |activame |pon |ponme |ponte en |entra en |entra al |pasa a |'
                         r'pasate a |cambia a |cambiate a )?(?:el |al )?modo (?:juego|jugar|de juego|' + _GAMING
                         + r')' + _FIN)
_VOY_A_JUGAR = re.compile(_INICIO + r'(?:me )?(?:voy a jugar|me pongo a jugar|hora de jugar)'
                          r'(?:\s+(?:un rato|un ratito|un poco|harto))?(?:\s+(?P<j>.+?))?' + _FIN)
_NO_ES_JUEGO = re.compile(r'^(?:(?:solo |solamente )?(?:una|1|otra) (?:partida |partidita )?mas|mas tarde|despues|'
                          r'luego|en un rato|en la noche|manana|el (?:sabado|domingo|finde|fin de semana)|'
                          r'cuando termine|tranquilo|en paz)\b')
_MODO_TRABAJO = re.compile(_INICIO + r'(?:(?:activa |activame |pon |ponme |ponte en |entra en |entra al |pasa a |'
                           r'pasate a |cambia a |cambiate a |vuelve al |volvamos al |vuelvo al )?(?:el |al )?modo '
                           r'(?:de )?trabajo|(?:me )?voy a trabajar|me pongo a trabajar|hora de trabajar|'
                           r'a trabajar|vuelvo (?:al trabajo|a trabajar)|de vuelta al trabajo)' + _FIN)


def entender(texto):
    """-> ('jugar', juego o None) | ('trabajar', None) | None. Solo frases cortas y completas."""
    n = normalizar(texto)
    if not n or len(n.split()) > 10:
        return None
    if _MODO_JUEGO.match(n):
        return ('jugar', None)
    m = _voy_a_jugar(n)
    if m is not None:
        return m
    if _MODO_TRABAJO.match(n):
        return ('trabajar', None)
    return None


def _voy_a_jugar(n):
    m = _VOY_A_JUGAR.match(n)
    if not m:
        return None
    j = (m.group('j') or '').strip()
    if j and _NO_ES_JUEGO.match(j):
        return None                     # "voy a jugar una más" (una_mas.py), "voy a jugar más tarde"
    j = re.sub(r'^(?:al |a la |a |el |la |un |una |de |del )', '', j).strip()
    if not j or re.match(r'^(?:con |contigo|algo|un juego|juegos|videojuegos)\b', j):
        j = None
    return ('jugar', j)


# ----------------------------------------------------------------- qué es trabajo (horas.py)
def uso_laboral(dias=14, hoy=None, carpeta=HORAS_DIR):
    """{clave de horas.py: segundos} trabajados en horario laboral (no extra) en los últimos `dias`."""
    hoy = hoy or dt.date.today()
    desde = hoy - dt.timedelta(days=dias)
    meses = {desde.strftime('%Y-%m'), hoy.strftime('%Y-%m')}
    uso = {}
    for mes in meses:
        try:
            with open(os.path.join(carpeta, mes + '.jsonl'), encoding='utf-8') as f:
                lineas = f.readlines()
        except OSError:
            continue
        for linea in lineas:
            try:
                b = json.loads(linea)
                f_ = dt.datetime.strptime(b['i'], '%Y-%m-%d %H:%M:%S').date()
            except Exception:
                continue
            if f_ < desde or b.get('c') != 't' or b.get('x') or b.get('v'):
                continue
            a = str(b.get('a') or '').lower()
            uso[a] = uso.get(a, 0) + int(b.get('s') or 0)
    return uso


def apps_trabajo(cfg, uso=None):
    """Lo que abre el modo trabajo: config "modo_trabajo_abrir" o lo más usado en horario laboral (máx. 4)."""
    fija = cfg('modo_trabajo_abrir', None)
    if fija:
        return [str(x) for x in fija][:8]
    uso = uso_laboral() if uso is None else uso
    lista = sorted(((s, k) for k, s in uso.items() if k in TRABAJO and k != 'proyectos' and s >= 15 * 60),
                   reverse=True)
    return [TRABAJO[k][1] for _, k in lista[:4]]


def lista_cerrar(cfg):
    """(claves, aprobada): la lista guardada ("modo_juego_cerrar") o la de por defecto (falta aprobarla)."""
    guardada = cfg('modo_juego_cerrar', None)
    if isinstance(guardada, list):
        return [str(k).lower() for k in guardada], True
    return list(CERRAR_DEF), False


def sin_guardar(titulo):
    return bool(SIN_GUARDAR.search(str(titulo or '')))


def _es_de_proyecto(titulo, proyectos):
    t = normalizar(titulo)
    if not t:
        return False
    if re.search(r'\b(proyectos|sin clasificar)\b', t):
        return True
    try:
        import horas
        return bool(horas.buscar_proyecto(titulo, proyectos))
    except Exception:
        return False


def plan_cerrar(claves, grupos=None, proyectos=None):
    """-> {'objetivos': [para tareas.ejecutar], 'nombres': [...], 'sin_guardar': [nombres]} de lo ABIERTO."""
    import tareas
    if grupos is None:
        grupos = tareas.programas()
    if proyectos is None:
        try:
            import horas
            proyectos = horas.proyectos()
        except Exception:
            proyectos = []
    exes = {}
    for k in claves:
        for e in TRABAJO.get(k, (set(), ''))[0]:
            exes[e] = k
    objetivos, nombres, guardar = [], [], []
    for g in grupos.values():
        if g.get('motivo') or g.get('juego') or g.get('tipo') == 'brave':
            continue                                             # lo protegido de tareas.py, juegos y Brave
        if g['clave'] == 'carpetas':
            if 'proyectos' not in claves:
                continue
            vent = [h for h, t in g['ventanas'] if _es_de_proyecto(t, proyectos)]
            if vent:
                o = tareas._objetivo({'grupo': g, 'ventanas': vent})
                o['nombre'] = TRABAJO['proyectos'][1]
                objetivos.append(o)
                nombres.append(o['nombre'])
            continue
        todos = set(g['exes']) | {g['clave']}
        if todos & NUNCA_EXE or g['clave'] in tareas.TERMINALES or g['tipo'] != 'proceso':
            continue
        k = next((exes[e] for e in todos if e in exes), None)
        if not k:
            continue
        nombre = TRABAJO[k][1]
        if any(sin_guardar(t) for _, t in g['ventanas']):
            guardar.append(nombre)
            continue
        o = tareas._objetivo({'grupo': g, 'ventanas': None})
        o['nombre'] = nombre
        objetivos.append(o)
        nombres.append(nombre)
    return {'objetivos': objetivos, 'nombres': nombres, 'sin_guardar': guardar}


def cerrar(objetivos):
    """Cierre amable (tareas.ejecutar, como con la X). Nunca fuerza: si algo no se cierra, solo se avisa."""
    if not objetivos:
        return ''
    import tareas
    r = tareas.ejecutar({'accion': 'cerrar', 'objetivos': objetivos, 't': time.time(), 'confirmado': True})
    texto = r.get('texto') or ''
    if r.get('pendiente'):                     # tareas pregunta "¿Lo fuerzo?": aquí no se fuerza nada
        texto = re.sub(r'\s*¿[^?]*\?\s*(Ojo:[^.]*\.)?\s*$', '', texto).strip()
    return texto


# ----------------------------------------------------------------- brillo (DDC/CI por dxva2; si no hay, nada)
def _monitores():
    """[(arreglo PHYSICAL_MONITOR, cantidad)] de cada pantalla. Hay que soltarlos con _soltar."""
    from ctypes import wintypes

    class PHYSICAL_MONITOR(ctypes.Structure):
        _fields_ = [('h', wintypes.HANDLE), ('desc', ctypes.c_wchar * 128)]
    user32, dxva2 = ctypes.windll.user32, ctypes.windll.dxva2
    hmons = []
    PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HMONITOR, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                              wintypes.LPARAM)
    cb = PROC(lambda h, hdc, r, l: hmons.append(h) or True)
    user32.EnumDisplayMonitors(None, None, cb, 0)
    dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, ctypes.POINTER(wintypes.DWORD)]
    dxva2.GetPhysicalMonitorsFromHMONITOR.argtypes = [wintypes.HMONITOR, wintypes.DWORD, ctypes.c_void_p]
    out = []
    for h in hmons:
        n = wintypes.DWORD()
        if not dxva2.GetNumberOfPhysicalMonitorsFromHMONITOR(h, ctypes.byref(n)) or not n.value:
            continue
        arr = (PHYSICAL_MONITOR * n.value)()
        if dxva2.GetPhysicalMonitorsFromHMONITOR(h, n.value, arr):
            out.append((arr, n.value))
    return out


def _soltar(mons):
    try:
        dxva2 = ctypes.windll.dxva2
        dxva2.DestroyPhysicalMonitors.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
        for arr, n in mons:
            dxva2.DestroyPhysicalMonitors(n, arr)
    except Exception:
        pass


def leer_brillo():
    """[(min, actual, max) o None por pantalla física]; [] si no hay control."""
    from ctypes import wintypes
    res = []
    mons = []
    try:
        mons = _monitores()
        f = ctypes.windll.dxva2.GetMonitorBrightness
        f.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.DWORD)] * 3
        for arr, n in mons:
            for i in range(n):
                a, b, c = wintypes.DWORD(), wintypes.DWORD(), wintypes.DWORD()
                ok = f(arr[i].h, ctypes.byref(a), ctypes.byref(b), ctypes.byref(c))
                res.append((a.value, b.value, c.value) if ok and c.value > a.value else None)
    except Exception:
        return []
    finally:
        _soltar(mons)
    return res


def poner_brillo(valores):
    """valores = [valor o None por pantalla física, en el orden de leer_brillo]. -> cuántas cambió."""
    from ctypes import wintypes
    hechos, mons, i = 0, [], 0
    try:
        mons = _monitores()
        f = ctypes.windll.dxva2.SetMonitorBrightness
        f.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        for arr, n in mons:
            for k in range(n):
                v = valores[i] if i < len(valores) else None
                i += 1
                if v is not None and f(arr[k].h, int(v)):
                    hechos += 1
    except Exception:
        pass
    finally:
        _soltar(mons)
    return hechos


def _leer_estado(ruta=ESTADO):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar_estado(datos, ruta=ESTADO):
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'w', encoding='utf-8') as f:
            json.dump(datos, f, ensure_ascii=False)
    except Exception:
        pass


def bajar_brillo(pct, leer=leer_brillo, poner=poner_brillo, ruta=ESTADO):
    """Baja a pct % las pantallas que acepten control y estén más arriba. Guarda lo de antes. -> cuántas bajó."""
    try:
        pct = int(pct or 0)
    except (TypeError, ValueError):
        pct = 0
    if pct <= 0:
        return 0
    actuales = leer()
    if not any(actuales):
        return 0
    nuevos, antes = [], []
    for x in actuales:
        if not x:
            nuevos.append(None)
            antes.append(None)
            continue
        mn, cur, mx = x
        meta = mn + (mx - mn) * min(pct, 100) // 100
        nuevos.append(meta if cur > meta else None)
        antes.append(cur if cur > meta else None)
    if not any(v is not None for v in nuevos):
        return 0
    est = _leer_estado(ruta)
    est['brillo_antes'] = antes
    est['t'] = time.time()
    _guardar_estado(est, ruta)
    return poner(nuevos)


def volver_brillo(poner=poner_brillo, ruta=ESTADO):
    """Vuelve el brillo guardado por bajar_brillo (una vez). -> cuántas pantallas cambió."""
    est = _leer_estado(ruta)
    antes = est.pop('brillo_antes', None)
    if not antes or not any(v is not None for v in antes):
        return 0
    _guardar_estado(est, ruta)
    return poner(antes)


# ----------------------------------------------------------------- texto
def lista_hablada(nombres):
    nombres = [n for n in nombres if n]
    if len(nombres) <= 1:
        return ''.join(nombres)
    return ', '.join(nombres[:-1]) + ' y ' + nombres[-1]


def pregunta_primera(plan, claves):
    """Texto de la primera vez (lista y "¿Lo hago?")."""
    todos = [TRABAJO[k][1] for k in claves if k in TRABAJO]
    ahora = plan['nombres']
    partes = []
    if ahora:
        partes.append('Para jugar cierro lo del trabajo: ahora %s.' % lista_hablada(ahora))
    else:
        partes.append('Para jugar cierro lo del trabajo; ahora no hay nada de eso abierto.')
    partes.append('Desde hoy, siempre que estén abiertos: %s. Nunca Discord, Brave, Windows ni a mí.'
                  % lista_hablada(todos))
    if plan['sin_guardar']:
        partes.append('%s tiene cambios sin guardar y no lo cierro.' % lista_hablada(plan['sin_guardar']))
    partes.append('¿Te parece?')
    return ' '.join(partes)


def ya_abierto(nombre, exes_vivos):
    """¿El programa de TRABAJO con ese nombre ya está corriendo? (exes_vivos = nombres de .exe en minúscula)."""
    n = normalizar(nombre)
    for k, (exes, dicho) in TRABAJO.items():
        if normalizar(dicho) == n or k == n:
            return bool(exes & exes_vivos)
    return False


def exes_vivos():
    try:
        import psutil
        return {(p.info.get('name') or '').lower() for p in psutil.process_iter(['name'])}
    except Exception:
        return set()
