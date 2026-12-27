"""Steam sin clave (02-12): Claude LEE los archivos de Steam del PC (solo lectura, 0 tokens, sin internet).

Qué lee (nunca escribe nada de Steam, nunca abre su ventana):
 - steamapps\\libraryfolders.vdf -> dónde están las bibliotecas (C:\\Program Files (x86)\\Steam, D:\\SteamLibrary)
 - <biblioteca>\\steamapps\\appmanifest_*.acf -> juegos instalados: nombre, tamaño (SizeOnDisk), estado (StateFlags),
 última vez jugado (LastPlayed), descarga (BytesToDownload/Downloaded)
 - userdata\\<cuenta>\\config\\localconfig.vdf -> minutos jugados por juego (Playtime) y última vez (LastPlayed).
 La cuenta = steam_id (config) - 76561197960265728; si no calza, la carpeta con el localconfig más nuevo.

Frases (las atiende funciones_dia._steam_local, ANTES de mi_dia/horas y del aviso de actualizaciones de Windows):
 "¿cuántas horas llevo en Terraria?", "¿cuánto he jugado al Master Duel?", "¿a qué juego le he echado más horas?"
 "¿a qué he jugado últimamente?", "¿cuándo jugué Balatro por última vez?"
 "¿cuánto espacio ocupan mis juegos?", "¿cuánto pesa el Palworld?", "¿qué juego ocupa más espacio?"
 "¿hay actualizaciones de mis juegos?", "¿algún juego necesita actualizarse?", "¿se está descargando algo en Steam?"
 "¿cuántos juegos tengo en Steam?", "¿qué juegos tengo en Steam?"
 "avísame cuando termine de descargar X" (y "no me avises de las descargas de Steam" / "avísame de las descargas")
"abre / juega X" ya existía (pc.py: steam://rungameid/<appid>); "instala X de Steam" = claudia._comando_steam_instalar.
Aviso solo: Vigia.revisar() compara 2 miradas de los .acf y dice "Terminó de descargarse X" (descargas grandes,
juegos nuevos o los que pediste vigilar). Config: `steam_local` (true), `steam_aviso_descarga` (true),
`steam_aviso_min_mb` (300). Prueba: pruebas\\prueba_steam_local.py (archivos .vdf/.acf falsos).
"""
import datetime as dt
import difflib
import glob
import os
import re
import time
import unicodedata

RAIZ_DEFECTO = r'C:\Program Files (x86)\Steam'
BASE_STEAMID = 76561197960265728

# EAppState (StateFlags de los .acf)
F_INSTALADO = 4
F_ACTUALIZAR = 2
F_EN_CURSO = 256 | 1024 | 1048576 | 2097152 | 4194304 | 262144 | 524288     # actualizando / descargando / armando
F_PAUSADO = 512

# lo que no es un juego (herramientas, redistribuibles, demos)
NO_JUEGOS = re.compile(r'redistributable|runtime|proton|steamworks|dedicated server|soundtrack|\bsdk\b|steamvr|'
                       r'benchmark|\bdemo$|wallpaper engine|spacewar', re.I)
NO_JUEGOS_ID = {'228980', '480', '431960'}

# lo que la gente dice -> nombre (normalizado) del juego
ALIAS = {'aoe2': 'age of empires 2 definitive edition', 'aoe 2': 'age of empires 2 definitive edition',
         'age 2': 'age of empires 2 definitive edition', 'age of empires 2': 'age of empires 2 definitive edition',
         'aoe4': 'age of empires 4 anniversary edition', 'aoe 4': 'age of empires 4 anniversary edition',
         'age 4': 'age of empires 4 anniversary edition', 'age of empires 4': 'age of empires 4 anniversary edition',
         'master duel': 'yu gi oh master duel', 'yugioh': 'yu gi oh master duel', 'yu gi oh': 'yu gi oh master duel',
         'el yugi': 'yu gi oh master duel', 'yugi': 'yu gi oh master duel',
         'cs': 'counter strike 2', 'cs2': 'counter strike 2', 'counter': 'counter strike 2',
         'counter strike': 'counter strike 2', 're4': 'resident evil 4', 're 4': 'resident evil 4',
         'dark souls': 'dark souls 3', 'helldivers': 'helldivers 2', 'gmod': 'garry s mod', 'garrys mod': 'garry s mod',
         'repo': 'r e p o', 'el repo': 'r e p o', 'silksong': 'hollow knight silksong', 'isaac': 'the binding of isaac rebirth',
         'binding of isaac': 'the binding of isaac rebirth', 'last of us': 'the last of us part 1',
         'the last of us': 'the last of us part 1', 'expedition 33': 'clair obscur expedition 33',
         'clair obscur': 'clair obscur expedition 33', 'battlefront': 'star wars battlefront 2',
         'battlefront 2': 'star wars battlefront 2', 'seven days to die': '7 days to die',
         'siete dias para morir': '7 days to die', 'aion': 'aion 2', 'empire earth': 'empire earth gold edition',
         'empire earth 2': 'empire earth 2 gold edition', 'pal world': 'palworld', 'balatro': 'balatro'}

_ROMANOS = {'ii': '2', 'iii': '3', 'iv': '4', 'v': '5', 'vi': '6', 'vii': '7', 'viii': '8', 'ix': '9'}
_NUMEROS = {'uno': '1', 'dos': '2', 'tres': '3', 'cuatro': '4', 'cinco': '5', 'seis': '6', 'siete': '7', 'ocho': '8'}
_MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
          'noviembre', 'diciembre']


# ------------------------------------------------------------------ texto
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def nombre_limpio(nombre):
    """Nombre para decir: sin ™ ® © ni espacios dobles."""
    t = re.sub(r'[™®©]', '', str(nombre or ''))
    return re.sub(r'\s+', ' ', t).strip()


def clave(nombre):
    """Nombre comparable: minúsculas, sin tildes ni signos, romanos y números dichos -> cifras."""
    n = normalizar(nombre_limpio(nombre))
    return ' '.join(_ROMANOS.get(p, _NUMEROS.get(p, p)) for p in n.split())


# ------------------------------------------------------------------ VDF (formato de texto de Valve)
_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])')


def leer_vdf(texto):
    """Texto VDF -> dict anidado (claves tal cual). Tolerante: lo que no entiende lo salta."""
    raiz, pila, clave_ = {}, [], None
    actual = raiz
    for m in _TOKEN.finditer(texto or ''):
        s, llave = m.group(1), m.group(2)
        if llave == '{':
            nuevo = {}
            if clave_ is not None:
                actual[clave_] = nuevo
            pila.append(actual)
            actual, clave_ = nuevo, None
        elif llave == '}':
            actual = pila.pop() if pila else raiz
            clave_ = None
        else:
            s = s.replace('\\\\', '\\').replace('\\"', '"')
            if clave_ is None:
                clave_ = s
            else:
                actual[clave_] = s
                clave_ = None
    return raiz


def _ci(d, *ruta):
    """d['a']['b'] sin importar mayúsculas (Steam escribe "apps" o "Apps")."""
    for k in ruta:
        if not isinstance(d, dict):
            return None
        kl = k.lower()
        d = next((v for kk, v in d.items() if kk.lower() == kl), None)
    return d


def _leer(ruta):
    try:
        with open(ruta, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def _int(x, d=0):
    try:
        return int(str(x).strip())
    except Exception:
        return d


def raiz_steam():
    """Carpeta de Steam (registro de Windows, si no la de siempre)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k:
            p = winreg.QueryValueEx(k, 'SteamPath')[0]
        if p and os.path.isdir(p):
            return os.path.normpath(p)
    except Exception:
        pass
    return RAIZ_DEFECTO


# ------------------------------------------------------------------ lectura
class Steam:
    """Lee los archivos de Steam (con caché corta). Nunca escribe."""

    def __init__(self, raiz=None, steam_id='', cache_s=30):
        self.raiz = raiz or raiz_steam()
        self.steam_id = str(steam_id or '').strip()
        self.cache_s = cache_s
        self._cache = {}

    def _cacheado(self, k, f):
        c = self._cache.get(k)
        if c and time.time() - c[0] < self.cache_s:
            return c[1]
        v = f()
        self._cache[k] = (time.time(), v)
        return v

    def instalado(self):
        return os.path.isdir(os.path.join(self.raiz, 'steamapps'))

    def bibliotecas(self):
        libs = [os.path.join(self.raiz, 'steamapps')]
        d = leer_vdf(_leer(os.path.join(self.raiz, 'steamapps', 'libraryfolders.vdf')))
        carpetas = _ci(d, 'libraryfolders') or {}
        for v in carpetas.values():
            p = _ci(v, 'path') if isinstance(v, dict) else (v if isinstance(v, str) and ('\\' in v or '/' in v) else None)
            if p:
                libs.append(os.path.join(os.path.normpath(p), 'steamapps'))
        vistos, res = set(), []
        for lib in libs:
            k = os.path.normcase(os.path.normpath(lib))
            if k not in vistos and os.path.isdir(lib):
                vistos.add(k)
                res.append(lib)
        return res

    def _manifiestos(self):
        juegos = []
        memo = self._cache.setdefault('_acf', {})          # ruta -> (fecha de cambio, AppState): solo relee lo cambiado
        for lib in self.bibliotecas():
            for acf in glob.glob(os.path.join(lib, 'appmanifest_*.acf')):
                try:
                    mt = os.path.getmtime(acf)
                except OSError:
                    continue
                if acf in memo and memo[acf][0] == mt:
                    st = memo[acf][1]
                else:
                    st = _ci(leer_vdf(_leer(acf)), 'AppState')
                    memo[acf] = (mt, st)
                if not isinstance(st, dict):
                    continue
                appid = str(_ci(st, 'appid') or '').strip()
                nombre = nombre_limpio(_ci(st, 'name') or '')
                if not appid or not nombre:
                    continue
                juegos.append({
                    'appid': appid, 'nombre': nombre, 'clave': clave(nombre),
                    'flags': _int(_ci(st, 'StateFlags')), 'tamano': _int(_ci(st, 'SizeOnDisk')),
                    'ultima': _int(_ci(st, 'LastPlayed')), 'actualizado': _int(_ci(st, 'LastUpdated')),
                    'bajar': _int(_ci(st, 'BytesToDownload')), 'bajado': _int(_ci(st, 'BytesDownloaded')),
                    'build': str(_ci(st, 'buildid') or ''), 'build_meta': str(_ci(st, 'TargetBuildID') or ''),
                    'biblioteca': os.path.dirname(lib),
                    'es_juego': not (NO_JUEGOS.search(nombre) or appid in NO_JUEGOS_ID)})
        return juegos

    def todos(self):
        """Todo lo instalado (juegos y herramientas), con minutos jugados de localconfig."""
        def hacer():
            js = self._manifiestos()
            t = self.tiempos()
            for j in js:
                m, u = t.get(j['appid'], (None, 0))
                j['minutos'] = m
                j['ultima'] = max(j['ultima'], u)
            return js
        return self._cacheado('todos', hacer)

    def juegos(self):
        return [j for j in self.todos() if j['es_juego']]

    def carpeta_cuenta(self):
        base = os.path.join(self.raiz, 'userdata')
        if self.steam_id.isdigit() and int(self.steam_id) > BASE_STEAMID:
            c = os.path.join(base, str(int(self.steam_id) - BASE_STEAMID))
            if os.path.isfile(os.path.join(c, 'config', 'localconfig.vdf')):
                return c
        mejores = sorted(glob.glob(os.path.join(base, '*', 'config', 'localconfig.vdf')),
                         key=lambda p: os.path.getmtime(p), reverse=True)
        return os.path.dirname(os.path.dirname(mejores[0])) if mejores else None

    def tiempos(self):
        """{appid: (minutos | None, última vez jugado)} de localconfig.vdf (Playtime en minutos)."""
        def hacer():
            c = self.carpeta_cuenta()
            if not c:
                return {}
            d = leer_vdf(_leer(os.path.join(c, 'config', 'localconfig.vdf')))
            apps = _ci(d, 'UserLocalConfigStore', 'Software', 'Valve', 'Steam', 'apps') or {}
            res = {}
            for appid, v in apps.items():
                if isinstance(v, dict):
                    pt = _ci(v, 'Playtime')
                    res[str(appid)] = (_int(pt) if pt is not None else None, _int(_ci(v, 'LastPlayed')))
            return res
        return self._cacheado('tiempos', hacer)


# ------------------------------------------------------------------ buscar por nombre
_ARTICULOS = re.compile(r'^(?:(?:el|la|los|las|al|a|del|de|mi|mis|un|una|juego|videojuego|en|con|steam)\s+)+')


def _limpiar_consulta(q):
    q = clave(q)
    q = re.sub(r'\b(?:de steam|en steam|por favor|porfa|claude|po|en total|total|ahora)\b', ' ', q)
    q = _ARTICULOS.sub('', re.sub(r'\s+', ' ', q).strip())
    q = re.sub(r'\s+(?:de steam|en steam)$', '', q).strip()
    return ALIAS.get(q, q)


def _puntaje(q, n):
    if not q or not n:
        return 0.0
    if q == n or q.replace(' ', '') == n.replace(' ', ''):
        return 1.0
    pal = n.split()
    qp = q.split()
    if len(q) >= 2 and q.replace(' ', '') == ''.join(p[0] for p in pal if p):
        return 0.9                                              # sigla: "re4" no, "lop" = lies of p
    if len(q) >= 3 and all(any(p.startswith(x) for p in pal) for x in qp):
        return 0.86 + 0.1 * min(1.0, len(q) / max(1, len(n)))
    if len(q) >= 4 and (' ' + q) in (' ' + n):
        return 0.85
    mejor = difflib.SequenceMatcher(None, q, n).ratio()
    k = len(qp)
    for i in range(max(1, len(pal) - k + 1)):
        mejor = max(mejor, difflib.SequenceMatcher(None, q, ' '.join(pal[i:i + k])).ratio() * 0.95)
    return mejor


def buscar(consulta, juegos, minimo=0.78):
    """Los juegos que calzan con lo dicho (los empatados arriba: "resident evil" = RE2, RE4...). [] si nada."""
    q = _limpiar_consulta(consulta)
    if len(q) < 2:
        return []
    puntos = sorted(((_puntaje(q, j['clave']), i) for i, j in enumerate(juegos)), reverse=True)
    if not puntos or puntos[0][0] < minimo:
        return []
    top = puntos[0][0]
    res = [juegos[i] for p, i in puntos if p >= max(minimo, top - 0.02)][:5]
    return sorted(res, key=lambda j: j['clave']) if len(res) > 1 else res


# ------------------------------------------------------------------ frases (formato hablado)
def _lista(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' y ' + xs[-1] if xs else ''


def horas_habladas(minutos):
    m = int(minutos or 0)
    if m < 60:
        return '%d minuto%s' % (m, '' if m == 1 else 's')
    h, r = divmod(m, 60)
    if h < 10:
        if r >= 50:
            return '%d horas' % (h + 1) if h + 1 > 1 else '1 hora'
        if r >= 20 and r <= 40:
            return '%s y media' % ('1 hora' if h == 1 else '%d horas' % h)
        return '1 hora' if h == 1 else '%d horas' % h
    return '%d horas' % int(round(m / 60.0))


def gigas(b):
    g = (b or 0) / 1e9
    if g >= 1000:
        return ('%.1f teras' % (g / 1000)).replace('.', ',')
    if g >= 10:
        return '%d gigas' % round(g)
    if g >= 1:
        return ('%.1f gigas' % g).replace('.', ',').replace(',0 ', ' ')
    return '%d megas' % max(1, round((b or 0) / 1e6))


def cuando_hablado(ts, hoy=None):
    if not ts:
        return ''
    d = dt.date.fromtimestamp(ts)
    hoy = hoy or dt.date.today()
    dias = (hoy - d).days
    if dias <= 0:
        return 'hoy'
    if dias == 1:
        return 'ayer'
    if dias < 7:
        return 'hace %d días' % dias
    if dias < 60:
        s = round(dias / 7.0)
        return 'hace %d semana%s' % (s, '' if s == 1 else 's')
    txt = 'el %d de %s' % (d.day, _MESES[d.month - 1])
    return txt + (' de %d' % d.year if d.year != hoy.year else '')


def estado(j):
    """'descargando' | 'pausado' | 'pendiente' | 'ok'."""
    f = j.get('flags', 0)
    falta = j.get('bajar', 0) > j.get('bajado', 0)
    if f & F_PAUSADO:
        return 'pausado'
    if f & F_EN_CURSO:
        return 'descargando'
    if f & F_ACTUALIZAR or (falta and not f & F_INSTALADO) or \
            (j.get('build_meta') not in ('', '0') and j.get('build') and j['build_meta'] != j['build']):
        return 'pendiente'
    return 'ok'


def frase_horas(st, consulta, hoy=None):
    js = st.juegos()
    if not js:
        return 'No encontré juegos de Steam instalados en este PC.'
    hallados = buscar(consulta, js)
    if not hallados:
        return ('No encontré "%s" entre tus juegos de Steam instalados. Las horas de los que no están instalados las '
                'veo solo con la clave de Steam (te dejé la guía).' % nombre_limpio(consulta)[:40])
    partes = []
    for j in hallados[:4]:
        if j.get('minutos') is None:
            if j.get('ultima'):
                partes.append('de %s Steam no guarda las horas en este PC (lo jugaste por última vez %s)'
                              % (j['nombre'], cuando_hablado(j['ultima'], hoy)))
            else:
                partes.append('a %s no lo has jugado en este PC' % j['nombre'])
        else:
            partes.append('a %s le llevas %s' % (j['nombre'], horas_habladas(j['minutos'])))
    t = '; '.join(partes)
    return t[0].upper() + t[1:] + '.'


def frase_mas_horas(st, n=5):
    js = sorted([j for j in st.juegos() if j.get('minutos')], key=lambda j: -j['minutos'])
    if not js:
        return 'No veo horas de juego guardadas en este PC.'
    top = js[:n]
    return 'El que más has jugado es %s, con %s. Le siguen %s.' % (
        top[0]['nombre'], horas_habladas(top[0]['minutos']),
        _lista('%s (%s)' % (j['nombre'], horas_habladas(j['minutos'])) for j in top[1:]) or 'nada más')


def frase_ultimos(st, n=5, hoy=None):
    js = sorted([j for j in st.juegos() if j.get('ultima')], key=lambda j: -j['ultima'])[:n]
    if not js:
        return 'No veo que hayas jugado nada de Steam en este PC.'
    return 'Lo último que jugaste en Steam: %s.' % _lista(
        '%s %s' % (j['nombre'], cuando_hablado(j['ultima'], hoy)) for j in js)


def frase_ultima_vez(st, consulta, hoy=None):
    hallados = buscar(consulta, st.juegos())
    if not hallados:
        return 'No encontré "%s" entre tus juegos de Steam instalados.' % nombre_limpio(consulta)[:40]
    j = hallados[0]
    if not j.get('ultima'):
        return 'No veo que hayas jugado %s en este PC.' % j['nombre']
    return 'Jugaste %s por última vez %s.' % (j['nombre'], cuando_hablado(j['ultima'], hoy))


def frase_espacio(st, consulta=None):
    js = st.juegos()
    if not js:
        return 'No encontré juegos de Steam instalados en este PC.'
    if consulta:
        hallados = buscar(consulta, js)
        if not hallados:
            return 'No encontré "%s" entre tus juegos de Steam instalados.' % nombre_limpio(consulta)[:40]
        return _lista('%s ocupa %s' % (j['nombre'], gigas(j['tamano'])) for j in hallados[:4]) + '.'
    total = sum(j['tamano'] for j in js)
    por_disco = {}
    for j in js:
        d = os.path.splitdrive(j['biblioteca'])[0].upper() or '?'
        por_disco[d] = por_disco.get(d, 0) + j['tamano']
    grandes = sorted(js, key=lambda j: -j['tamano'])[:3]
    discos = _lista('%s en el disco %s' % (gigas(b), d.rstrip(':')) for d, b in sorted(por_disco.items()))
    return ('Tus %d juegos de Steam ocupan %s (%s). Los más pesados: %s.'
            % (len(js), gigas(total), discos, _lista('%s con %s' % (j['nombre'], gigas(j['tamano'])) for j in grandes)))


def frase_actualizaciones(st):
    js = st.todos()
    if not js:
        return 'No encontré juegos de Steam instalados en este PC.'
    bajando = [j for j in js if estado(j) == 'descargando']
    pausados = [j for j in js if estado(j) == 'pausado']
    pend = [j for j in js if estado(j) == 'pendiente' and j['es_juego']]
    if not (bajando or pausados or pend):
        return 'Tus juegos de Steam están al día: no veo actualizaciones pendientes.'
    partes = []
    if bajando:
        partes.append('Se está descargando %s' % _lista(
            '%s%s' % (j['nombre'], (' (va en %d %%)' % int(100 * j['bajado'] / j['bajar'])) if j['bajar'] else '')
            for j in bajando[:3]))
    if pausados:
        partes.append('en pausa %s' % _lista(j['nombre'] for j in pausados[:3]))
    if pend:
        partes.append('%s actualización pendiente: %s' % (
            'tiene' if len(pend) == 1 else 'tienen', _lista(j['nombre'] for j in pend[:5])))
    t = '. '.join(partes)
    t = t[0].upper() + t[1:] + '.'
    if pend and not bajando:
        t += ' Steam las baja solo cuando abras el juego o en su horario.'
    return t


def frase_lista(st):
    js = sorted(st.juegos(), key=lambda j: j['nombre'].lower())
    if not js:
        return 'No encontré juegos de Steam instalados en este PC.'
    return 'Tienes %d juegos de Steam instalados: %s.' % (len(js), ', '.join(j['nombre'] for j in js))


# ------------------------------------------------------------------ entender (puro)
_PERIODO = re.compile(r'\b(hoy|ayer|anteayer|anoche|semana|mes|manana|tarde|noche|lunes|martes|miercoles|jueves|'
                      r'viernes|sabado|domingo|rato|sesion)\b')
_HORAS = re.compile(r'^(?:y |oye |dime |sabes )*(?:cuantas horas|cuanto tiempo|cuanto)\s+'
                    r'(?:de juego |jugadas? )?(?:le )?(?:llevo|tengo|he jugado|le he echado|le he dedicado|le eche|'
                    r'le llevo|llevo jugando|he jugado a|juegue|jugue)\s+(?:en |a |al |jugando |jugando al |jugando a |con |de )?'
                    r'(?P<x>.+?)$')
_HORAS2 = re.compile(r'^(?:y |oye |dime )*(?:cuantas |mis )?horas (?:tengo |llevo )?(?:de juego |jugadas )?'
                     r'(?:en|de|del|al) (?P<x>.+?)$')
_MAS_HORAS = re.compile(r'\b(?:a que juego|que juego|cual (?:es el )?juego|cual es mi juego)\b.*\b(?:mas horas|mas he '
                        r'jugado|mas jugado|mas tiempo|mas juego)\b|\bmis juegos mas jugados\b|\bjuego mas jugado\b')
_ULTIMOS = re.compile(r'\b(?:a que|que) (?:juegos? )?(?:he jugado|jugue|estuve jugando|he estado jugando)\s+'
                      r'(?:ultimamente|ultimo|hace poco|estos dias|estos ultimos dias|en steam)\b|'
                      r'\bultimos juegos (?:que )?(?:jugue|he jugado)\b|\bcual (?:fue )?(?:el )?ultimo juego (?:que )?'
                      r'(?:jugue|abri)\b|\bque (?:he )?jugado ultimamente\b')
_ULTIMA_VEZ = re.compile(r'\bcuando (?:fue )?(?:la ultima vez que )?(?:jugue|abri)\s+(?:a |al |el |la )?(?P<x>.+?)'
                         r'(?: por ultima vez)?$')
_ESPACIO = re.compile(r'\b(?:cuanto|cuantos gigas|cuantas gigas|cuanto espacio|cuanto disco)\b.*\b(?:ocupan|pesan|usan|'
                      r'gastan|ocupa|pesa)\b.*\bjuegos\b|\bespacio (?:de|que ocupan) (?:mis )?juegos\b|'
                      r'\bque juegos? (?:ocupa|pesa|ocupan|pesan) mas\b|\bjuegos? mas pesados?\b')
_PESA = re.compile(r'^(?:y )?(?:cuanto|cuantos gigas|cuantas gigas|cuanto espacio)\s+(?:pesa|ocupa|usa)\s+(?P<x>.+?)$')
_ACT = re.compile(r'\b(?:actualizaciones?|updates?|parches?|actualizar\w*|descargando|descargas?|bajando)\b')
_ACT_JUEGOS = re.compile(r'\b(?:juegos?|steam)\b')
_ACT_PREG = re.compile(r'\b(?:hay|tengo|tiene|tienen|algun|alguno|que|cuales|cual|pendientes?|necesita|necesitan|esta|'
                       r'estan|se esta|revisa|falta|faltan|queda|quedan)\b')
_CUANTOS = re.compile(r'\b(?:cuantos juegos tengo(?: instalados)?(?: en steam)?|que juegos tengo (?:en|de) steam|'
                      r'que juegos de steam tengo|cuales son mis juegos de steam|mis juegos de steam)\b')
_AVISA_BAJADA = re.compile(r'\b(?:avisame|me avisas|avisa|dime)\b.*\b(?:cuando|apenas|si)\b.*\b(?:termine|terminen|'
                           r'acabe|se baje|se descargue|este listo|este lista|baje|descargue)\b'
                           r'(?:\s+de\s+(?:descargar(?:se)?|bajar(?:se)?|actualizar(?:se)?|instalar(?:se)?))?'
                           r'(?:\s+(?P<x>.+?))?$')
_AVISOS_ONOFF = re.compile(r'\b(?:avis\w*)\b.*\b(?:descargas|actualizaciones) (?:de|en) steam\b')


def entender(texto):
    """(accion, dato) o None. Puro: no lee archivos."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|claude|claudia|claude|y|ya|ahora|porfa|por favor|sabes|dime)\s+)+', '', n).strip()
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n).strip()
    if not n or len(n.split()) > 18:
        return None
    if _AVISOS_ONOFF.search(n) and not re.search(r'\b(?:cuando|apenas|termine|terminen)\b', n):
        return ('avisos', not re.search(r'\b(?:no me avises|deja de avisarme|ya no me avises|desactiva|apaga|'
                                        r'no quiero que me avises)\b', n))
    m = _AVISA_BAJADA.search(n)
    if m and (re.search(r'\b(?:descarg|baj|actualiz|instal)', n)):
        x = (m.group('x') or '').strip()
        x = re.sub(r'^(?:de )?(?:descargar(?:se)?|bajar(?:se)?|actualizar(?:se)?|instalar(?:se)?)\s*', '', x).strip()
        x = re.sub(r'\s+(?:de|en) steam$', '', x).strip()
        if re.fullmatch(r'(?:el |la |los )?(?:juegos?|steam|eso|la descarga|la actualizacion|todo)?', x):
            x = ''
        return ('vigilar', x or None)
    if _CUANTOS.search(n):
        return ('lista', None)
    if _MAS_HORAS.search(n):
        return ('mas_horas', None)
    if _ULTIMOS.search(n):
        return ('ultimos', None)
    m = _ULTIMA_VEZ.search(n)
    if m and not _PERIODO.search(m.group('x')):
        return ('ultima_vez', m.group('x'))
    if _ESPACIO.search(n):
        return ('espacio', None)
    m = _PESA.match(n)
    if m:
        return ('pesa', m.group('x'))                      # solo si x calza con un juego (lo decide quien atiende)
    if _ACT.search(n) and _ACT_JUEGOS.search(n) and _ACT_PREG.search(n) and \
            not re.search(r'\b(?:windows|nvidia|driver|drivers|pc|computador|lol|league|riot|valorant|epic|'
                          r'app|aplicacion|celular|extension|instala|instalame|descargame|bajame)\b', n):
        return ('actualizaciones', None)
    m = _HORAS.match(n) or _HORAS2.match(n)
    if m and not _PERIODO.search(n) and not re.search(r'\b(?:trabaj\w*|proyecto|extras?|pega|oficina)\b', n):
        x = m.group('x').strip()
        if x and x not in ('jugando', 'hoy', 'en total', 'total'):
            return ('horas', x)                            # "en X" puede no ser un juego: lo decide quien atiende
    return None


# ------------------------------------------------------------------ vigía de descargas
class Vigia:
    """Compara 2 miradas de los .acf: avisa cuando algo que se descargaba quedó instalado.
 Avisa si: lo pediste ("avísame cuando termine X"), es un juego nuevo (no estaba en la 1.ª mirada) o la descarga
 era de al menos `min_bytes`. La 1.ª mirada solo anota (al arrancar Claudia no avisa nada)."""

    def __init__(self, min_bytes=300 * 10 ** 6):
        self.min_bytes = min_bytes
        self.antes = None                 # {appid: {'estado', 'bajar', 'nombre'}}
        self.pedidos = set()              # appids que pidió vigilar
        self.pedido_todo = 0.0            # "avísame cuando termine la descarga" (sin nombre): hasta esta hora

    def pedir(self, appid=None, ahora=None):
        if appid:
            self.pedidos.add(str(appid))
        else:
            self.pedido_todo = (ahora or time.time()) + 12 * 3600

    def revisar(self, juegos, ahora=None):
        ahora = ahora or time.time()
        nuevo = {j['appid']: {'estado': estado(j), 'bajar': j.get('bajar', 0), 'nombre': j['nombre'],
                              'es_juego': j.get('es_juego', True)} for j in juegos}
        listos = []
        if self.antes is not None:
            for appid, v in nuevo.items():
                a = self.antes.get(appid)
                if v['estado'] != 'ok':
                    continue
                if a is None:                              # apareció ya instalado entre 2 miradas
                    if v['es_juego']:
                        listos.append(v['nombre'])
                    continue
                if a['estado'] in ('descargando', 'pausado') or (a['estado'] == 'pendiente' and appid in self.pedidos):
                    grande = max(a['bajar'], v['bajar']) >= self.min_bytes
                    if appid in self.pedidos or grande or ahora < self.pedido_todo:
                        listos.append(v['nombre'])
                    self.pedidos.discard(appid)
        self.antes = nuevo
        return listos

    def descargando(self):
        return [v['nombre'] for v in (self.antes or {}).values() if v['estado'] in ('descargando', 'pausado')]
