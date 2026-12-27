"""Canales de YouTube por nombre dicho (26-10-2026).

"Claude, abre el canal de CanalDeEjemplo" -> Whisper escribe "Celendus", "Silent Dust"... Este módulo:
 1. mira primero lo aprendido (memoria\\canales_aprendidos.json: "celendus" -> @CanalDeEjemplo), por nombre y por
 una clave fonética simple español/inglés (z/c/s, v/b, ll/y, e/i, o/u, letras dobles...);
 2. si no, busca CANALES (no videos) en la página de resultados de YouTube con el filtro de canales
 (sp=EgIQAg==), leída con requests, sin cuenta (yt-dlp de respaldo);
 3. compara lo dicho con cada nombre y @handle (rapidfuzz, normal y fonético), suma un poco por el orden de
 YouTube y por suscriptores, y abre youtube.com/@handle en Brave por la vía normal de Claudia (pc._abrir_web);
 4. si duda: "¿Abro el canal X?" (PREGUNTA, respuesta con responder(si)); lo confirmado con "sí" se aprende.
Pestañas: '' (inicio del canal), 'videos' ("abre los videos de X"), 'ultimo' ("pon el último video de X": abre
ese video directo; si no se puede, la pestaña Videos). Nunca teclas ni clics.
"""
import json
import math
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA_APRENDIDOS = os.path.join(BASE, 'memoria', 'canales_aprendidos.json')
FILTRO_CANALES = 'EgIQAg=='          # filtro "Canales" de la búsqueda de YouTube
PREGUNTA = {}                        # {'dicho', 'pestana', 'candidatos': [canal...], 'i', 't'}
PREGUNTA_SEGUNDOS = 40
_LOCK = threading.Lock()

# lo que ya se sabe (también queda escrito en memoria\canales_aprendidos.json la primera vez)
BASE_APRENDIDOS = {
    'canales': {'@CanalDeEjemplo': {'nombre': 'CanalDeEjemplo', 'url': 'https://www.youtube.com/@CanalDeEjemplo'}},
    'dichos': {d: '@CanalDeEjemplo' for d in (
        'CanalDeEjemplo', 'zellen dust', 'zelendust', 'zelen dust', 'celendus', 'celendust', 'celen dust', 'selendust',
        'selen dust', 'sellen dust', 'silent dust', 'silentdust', 'cellendust', 'cellen dust', 'zellen', 'zelen')},
}


# ------------------------------------------------------------------ texto
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def fonetica(t):
    """Clave fonética simple (español/inglés): 'CanalDeEjemplo', 'Celendus' y 'Silent Dust' quedan parecidas."""
    s = normalizar(t).replace(' ', '')
    for a, b in (('ph', 'f'), ('sh', 's'), ('ch', 'x'), ('ck', 'k'), ('qu', 'k'), ('ll', 'l'), ('gue', 'ge'),
                 ('gui', 'gi'), ('ñ', 'ni')):
        s = s.replace(a, b)
    s = re.sub(r'c(?=[ei])', 's', s)
    s = re.sub(r'g(?=[ei])', 'j', s)
    s = s.replace('c', 'k').replace('q', 'k').replace('z', 's').replace('x', 'ks').replace('v', 'b') \
        .replace('w', 'u').replace('h', '').replace('y', 'i')
    s = s.replace('e', 'i').replace('d', 't')                           # e/i y d/t se confunden al oído
    s = re.sub(r'(.)\1+', r'\1', s)                                     # letras dobles
    return re.sub(r'(?<=s)t$', '', s)                                   # "dust" ~ "dus"


def _ratio(a, b):
    if not a or not b:
        return 0.0
    try:
        from rapidfuzz import fuzz
        return float(fuzz.ratio(a, b))
    except Exception:
        import difflib
        return 100.0 * difflib.SequenceMatcher(None, a, b).ratio()


def _limpio_nombre(nombre):
    """'Silent Dust: Tema' / 'ZellenDos - CanalDeEjemplo en versión...' -> parte principal para comparar."""
    n = re.sub(r'\s*[:\-–|(\[].*$', '', nombre or '').strip()
    return n or (nombre or '')


def parecido(dicho, canal):
    """0-100: lo dicho contra el nombre del canal y su @handle, normal y fonético."""
    d, df = normalizar(dicho), fonetica(dicho)
    mejor = 0.0
    for c in (canal.get('nombre') or '', _limpio_nombre(canal.get('nombre') or ''),
              (canal.get('handle') or '').lstrip('@')):
        if not c:
            continue
        cn = normalizar(c)
        cn_junto = cn.replace(' ', '')
        mejor = max(mejor, _ratio(d, cn), _ratio(d.replace(' ', ''), cn_junto), 0.97 * _ratio(df, fonetica(c)))
        if len(d) >= 4 and cn_junto.startswith(d.replace(' ', '')):
            mejor = max(mejor, 88.0)            # "dross" -> "DrossRotzank": el nombre empieza con lo dicho
    return mejor


# ------------------------------------------------------------------ aprendidos
def cargar_aprendidos():
    datos = {'canales': dict(BASE_APRENDIDOS['canales']), 'dichos': dict(BASE_APRENDIDOS['dichos'])}
    try:
        with open(RUTA_APRENDIDOS, encoding='utf-8') as f:
            d = json.load(f)
        datos['canales'].update(d.get('canales') or {})
        datos['dichos'].update(d.get('dichos') or {})
    except Exception:
        pass
    return datos


def guardar_aprendidos(datos):
    try:
        os.makedirs(os.path.dirname(RUTA_APRENDIDOS), exist_ok=True)
        tmp = RUTA_APRENDIDOS + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(datos, f, ensure_ascii=False, indent=1)
        os.replace(tmp, RUTA_APRENDIDOS)
        return True
    except Exception:
        return False


def aprender(dicho, canal):
    """Guarda "lo dicho" -> canal (solo tras un "sí" o algo seguro)."""
    h = canal.get('handle') or canal.get('url')
    if not h:
        return False
    with _LOCK:
        datos = cargar_aprendidos()
        datos['canales'][h] = {'nombre': canal.get('nombre') or h, 'url': canal.get('url') or url_de(h)}
        for k in {normalizar(dicho), normalizar(canal.get('nombre')), normalizar(h.lstrip('@'))}:
            if k:
                datos['dichos'][k] = h
        return guardar_aprendidos(datos)


def url_de(handle):
    if handle.startswith('http'):
        return handle
    return 'https://www.youtube.com/' + (handle if handle.startswith(('@', 'channel/')) else '@' + handle)


def buscar_aprendido(dicho):
    """Canal aprendido para lo dicho (exacto o fonético muy parecido), o None."""
    datos = cargar_aprendidos()
    k = normalizar(dicho)
    h = datos['dichos'].get(k)
    if not h and k:
        kf = fonetica(k)
        puntos = [(_ratio(kf, fonetica(d)), hh) for d, hh in datos['dichos'].items() if len(d) >= 4]
        puntos.sort(reverse=True)
        if puntos and puntos[0][0] >= 90 and len(kf) >= 5:
            h = puntos[0][1]
    if not h:
        return None
    c = datos['canales'].get(h) or {}
    return {'nombre': c.get('nombre') or h.lstrip('@'), 'handle': h if h.startswith('@') else '',
            'url': c.get('url') or url_de(h), 'aprendido': True}


# ------------------------------------------------------------------ búsqueda en YouTube
def _subs_de(texto):
    """'2.88 millones de suscriptores' / '15,3 mil suscriptores' / '1.2M subscribers' -> número."""
    t = (texto or '').lower().replace('\xa0', ' ')
    m = re.search(r'([\d][\d.,]*)\s*(millones|millón|millon|mill|m\b|mil\b|k\b)?', t)
    if not m:
        return 0
    num = m.group(1)
    if m.group(2):
        num = num.replace(',', '.')
        if num.count('.') > 1:
            num = num.replace('.', '', num.count('.') - 1)
    else:
        num = num.replace('.', '').replace(',', '')
    try:
        v = float(num)
    except ValueError:
        return 0
    mult = {'mil': 1e3, 'k': 1e3}.get(m.group(2) or '', 1e6 if m.group(2) else 1)
    return int(v * mult)


def _texto(o):
    if not isinstance(o, dict):
        return ''
    if o.get('simpleText'):
        return o['simpleText']
    return ''.join(r.get('text', '') for r in o.get('runs') or [])


def _desde_html(html):
    m = re.search(r'var ytInitialData\s*=\s*(\{.*?\});\s*</script>', html, re.S)
    if not m:
        return []
    datos = json.loads(m.group(1))
    renders = []

    def recorrer(o):
        if isinstance(o, dict):
            if 'channelRenderer' in o:
                renders.append(o['channelRenderer'])
                return
            for v in o.values():
                recorrer(v)
        elif isinstance(o, list):
            for v in o:
                recorrer(v)
    recorrer(datos)
    res = []
    for r in renders:
        base = ((r.get('navigationEndpoint') or {}).get('browseEndpoint') or {}).get('canonicalBaseUrl') or ''
        textos = [_texto(r.get('subscriberCountText')), _texto(r.get('videoCountText'))]
        handle = next((t for t in textos if t.startswith('@')), '') or (base[1:] if base.startswith('/@') else '')
        if handle and not handle.startswith('@'):
            handle = '@' + handle
        subs = next((_subs_de(t) for t in textos if 'suscript' in t.lower() or 'subscri' in t.lower()), 0)
        url = 'https://www.youtube.com' + base if base else (
            'https://www.youtube.com/channel/' + r['channelId'] if r.get('channelId') else '')
        if not url:
            continue
        res.append({'nombre': _texto(r.get('title')), 'handle': handle, 'url': url, 'subs': subs,
                    'id': r.get('channelId') or ''})
    return res


def _con_ytdlp(consulta, n):
    import yt_dlp
    from urllib.parse import quote_plus
    with yt_dlp.YoutubeDL({'quiet': True, 'skip_download': True, 'extract_flat': True, 'noprogress': True,
                           'no_warnings': True, 'playlistend': n}) as y:
        info = y.extract_info('https://www.youtube.com/results?search_query=%s&sp=EgIQAg%%253D%%253D'
                              % quote_plus(consulta), download=False)
    res = []
    for e in info.get('entries') or []:
        url = e.get('url') or ''
        if '/@' not in url and '/channel/' not in url:
            continue
        h = re.search(r'/(@[^/?]+)', url)
        res.append({'nombre': e.get('title') or e.get('channel') or '', 'handle': h.group(1) if h else '',
                    'url': url, 'subs': int(e.get('channel_follower_count') or 0), 'id': e.get('channel_id') or ''})
    return res


def buscar_canales(consulta, n=10, timeout=8):
    """[{nombre, handle, url, subs, id}] de los canales que YouTube encuentra para la búsqueda (solo lectura)."""
    consulta = (consulta or '').strip()
    if not consulta:
        return []
    res = []
    try:
        import requests
        r = requests.get('https://www.youtube.com/results',
                         params={'search_query': consulta, 'sp': FILTRO_CANALES, 'hl': 'es', 'gl': 'CL'},
                         headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                                                '(KHTML, like Gecko) Chrome/124.0 Safari/537.36',
                                  'Accept-Language': 'es-CL,es;q=0.9'},
                         cookies={'CONSENT': 'YES+1'}, timeout=timeout)
        if r.ok:
            res = _desde_html(r.text)
    except Exception:
        res = []
    if not res:
        try:
            res = _con_ytdlp(consulta, n)
        except Exception:
            res = []
    vistos, unicos = set(), []
    for c in res:
        k = c['handle'] or c['url']
        if k not in vistos:
            vistos.add(k)
            unicos.append(c)
    return unicos[:n]


def ordenar(dicho, canales):
    """Canales con 'parecido' y 'puntaje' (parecido + un poco por el orden de YouTube y los suscriptores)."""
    res = []
    for i, c in enumerate(canales):
        p = parecido(dicho, c)
        bono = (6 if i == 0 else 3 if i == 1 else 0) + min(8.0, max(0.0, (math.log10(c.get('subs') or 1) - 3) * 2))
        res.append(dict(c, parecido=round(p, 1), puntaje=round(p + bono, 1)))
    res.sort(key=lambda c: -c['puntaje'])
    return res


def resolver(dicho, buscar=None):
    """Lo dicho -> ('directo', canal, []) | ('preguntar', canal, otros) | ('nada', None, []).
 buscar: función de búsqueda (para pruebas sin internet)."""
    dicho = re.sub(r'^(?:el |la |los |las |de |del )+', '', normalizar(dicho)).strip()
    if not dicho:
        return 'nada', None, []
    c = buscar_aprendido(dicho)
    if c:
        return 'directo', c, []
    canales = ordenar(dicho, (buscar or buscar_canales)(dicho))
    if not canales:
        return 'nada', None, []
    mejor = canales[0]
    otros = canales[1:4]
    # seguro: casi igual a lo dicho y sin otro bastante parecido con muchísimos más suscriptores ("Dross" con 1.210
    # vs "DrossRotzank" con 24 millones: se pregunta por el famoso)
    rivales = [o for o in otros if o['parecido'] >= 85 and (o.get('subs') or 0) > 50 * max(1, mejor.get('subs') or 0)]
    if rivales:
        rival = max(rivales, key=lambda o: o.get('subs') or 0)
        return 'preguntar', rival, [mejor] + [o for o in otros if o is not rival]
    if mejor['parecido'] >= 90:
        return 'directo', mejor, []
    return 'preguntar', mejor, otros               # dudoso (aunque se parezca poco, lo primero se ofrece con pregunta)


# ------------------------------------------------------------------ abrir
def url_pestana(canal, pestana=''):
    url = (canal.get('url') or url_de(canal.get('handle') or '')).rstrip('/')
    return url + '/videos' if pestana in ('videos', 'ultimo') else url


def ultimo_video(canal):
    """(titulo, url) del video más nuevo del canal (yt-dlp, sin abrir nada) o (None, None)."""
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({'quiet': True, 'skip_download': True, 'extract_flat': True, 'noprogress': True,
                               'no_warnings': True, 'playlistend': 1}) as y:
            info = y.extract_info(url_pestana(canal, 'videos'), download=False)
        e = next((e for e in info.get('entries') or [] if e and re.match(r'^[\w-]{11}$', e.get('id') or '')), None)
        if e:
            return e.get('title') or '', 'https://www.youtube.com/watch?v=' + e['id']
    except Exception:
        pass
    return None, None


def _abrir(url):
    import pc
    pc._abrir_web(url)


def abrir_canal(canal, pestana='', abrir=True):
    """Abre el canal (o su último video). Devuelve la frase para decir."""
    nombre = canal.get('nombre') or canal.get('handle') or 'ese canal'
    if pestana == 'ultimo':
        titulo, url = ultimo_video(canal)
        if url:
            if abrir:
                try:
                    import pc
                    pc._pausar_youtube_music()       # (el video de Brave lo pausa pc._abrir_web)
                except Exception:
                    pass
                _abrir(url)
            return 'Te pongo el último video de %s: %s.' % (nombre, _hablable(titulo)) if titulo else \
                'Te pongo el último video de %s.' % nombre
    if abrir:
        _abrir(url_pestana(canal, pestana))
    if pestana in ('videos', 'ultimo'):
        return 'Abro los videos de %s.' % nombre
    return 'Abro el canal de %s.' % nombre


def _hablable(t):
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s\-.,:;!?¿¡\'"()/&+]', ' ', t or '')).strip()


def pedir(dicho, pestana='', abrir=True, buscar=None):
    """Orden completa: "abre el canal de X". Devuelve la frase. Si duda deja PREGUNTA ("¿Abro el canal X?")."""
    olvidar_pregunta()
    try:
        tipo, canal, otros = resolver(dicho, buscar=buscar)
    except Exception:
        return 'No pude buscar el canal ahora.'
    if tipo == 'nada':
        return 'No encontré un canal de YouTube que se llame %s.' % dicho
    if tipo == 'directo':
        return abrir_canal(canal, pestana, abrir=abrir)
    PREGUNTA.update(dicho=dicho, pestana=pestana, candidatos=[canal] + list(otros), i=0, t=time.time(), abrir=abrir)
    return '¿Abro el canal %s%s?' % (canal.get('nombre') or canal.get('handle'), _subs_hablados(canal))


def _subs_hablados(c):
    s = c.get('subs') or 0
    if s >= 1e6:
        return ', con %s millones de suscriptores' % ('%.1f' % (s / 1e6)).replace('.0', '').replace('.', ',')
    if s >= 1e4:
        return ', con %d mil suscriptores' % (s // 1000)
    return ''


def hay_pregunta():
    return bool(PREGUNTA) and time.time() - PREGUNTA.get('t', 0) < PREGUNTA_SEGUNDOS


def olvidar_pregunta():
    PREGUNTA.clear()


def responder(si):
    """Respuesta a "¿Abro el canal X?". sí: lo abre y lo aprende; no: ofrece el siguiente o se rinde."""
    if not hay_pregunta():
        olvidar_pregunta()
        return 'Ya no me acuerdo de qué canal era. Pídemelo de nuevo.'
    p = dict(PREGUNTA)
    canal = p['candidatos'][p['i']]
    if si:
        olvidar_pregunta()
        aprender(p['dicho'], canal)
        return abrir_canal(canal, p['pestana'], abrir=p.get('abrir', True))
    i = p['i'] + 1
    while i < len(p['candidatos']) and p['candidatos'][i].get('parecido', 0) < 40:
        i += 1
    if i < len(p['candidatos']):
        PREGUNTA.update(i=i, t=time.time())
        c = p['candidatos'][i]
        return '¿Y el canal %s%s?' % (c.get('nombre') or c.get('handle'), _subs_hablados(c))
    olvidar_pregunta()
    return 'Ok, no lo abro. Dime el nombre de otra forma, o deletréalo.'
