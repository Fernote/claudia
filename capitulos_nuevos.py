# -*- coding: utf-8 -*-
"""Capítulos nuevos de tus series de Crunchyroll (02-12-2026). 0 tokens, solo lectura.

Si sale un capítulo nuevo de una serie que sigues en Crunchyroll (ej. Mashle), Claude avisa:
"¡Salió el capítulo 5 de Mashle en Crunchyroll! ¿Te lo pongo?" y con "sí" / "pónmelo" / "ponlo" lo pone
(streaming.py, extensión de Brave: el último capítulo de la serie; en un estreno de temporada, "continuar viendo").
"Pónmelo" vale `aviso_capitulo_pongo_min` (5) minutos tras el aviso; el "sí" a secas, 60 s.

FUENTE: AniList (https://graphql.anilist.co, GraphQL público, gratis, sin clave ni login; solo se LEE).
Revisado el 02-12 antes de elegirla:
 - El RSS público de Crunchyroll (crunchyroll.com/rss/anime) todavía responde pero está muerto: su última
 actualización era del 22-10 y 96 de 100 entradas eran de Naruto Shippuden de septiembre. No sirve.
 - La API de Crunchyroll (/content/v2/...) responde 403 sin sesión: haría falta un token, o sea la cuenta del
 usuario. Descartada (nada de usar la sesión).
 - La extensión de Brave leyendo "Seguir viendo" exige una pestaña de Crunchyroll abierta y tocar la extensión
 (otro ayudante la está subiendo): innecesario.
 AniList trae el horario de emisión de cada capítulo (airingSchedule: capítulo + hora exacta en Japón) y el enlace
 oficial de Crunchyroll de cada anime (externalLinks), así que se sabe qué anime es el MISMO que el de Crunchyroll
 (mismo id de serie /series/GDKHZEP8W/). Crunchyroll sube el simulcast normalmente entre 0 y 1-2 h después de la
 emisión en Japón: por eso se avisa `aviso_capitulo_margen_min` (60) minutos después (contra: si Crunchyroll lo
 atrasa días, el aviso puede llegar antes de que esté).
Consultas: 1 búsqueda por serie (se guarda 24 h en memoria\\capitulos_nuevos.json) + 1 consulta del horario de
todas juntas, cada `aviso_capitulo_cada_h` (2.5) horas como máximo (y nunca jugando ni transmitiendo).

Series: las de Crunchyroll de memoria\\streaming_series.json (las que pediste por voz, de los últimos
`aviso_capitulo_series_dias` (120) días) + `aviso_capitulo_series` (lista extra de nombres, vacía por defecto).
Aviso: solo desde `aviso_capitulo_desde` ("18:00") hasta `aviso_capitulo_hasta` ("23:30"), una vez por capítulo,
nunca jugando, transmitiendo, en reunión, con video sonando, en modo concentración, dormida ni desde el celular.
"Nuevo" = salió en los últimos `aviso_capitulo_dias` (3) días. Si ya lo pusiste con Claude después de que salió, no
avisa. NO es pega: también el fin de semana.
Voz: "Claude, ¿hay capítulo nuevo de Mashle?", "¿hay capítulos nuevos?", "no me avises de los capítulos nuevos",
"avísame de los capítulos nuevos". Clave: "aviso_capitulo_nuevo" (true).
Prueba: pruebas\\prueba_capitulos_nuevos.py (sin red, datos falsos).
"""
import datetime as dt
import json
import os
import re
import threading
import time
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'capitulos_nuevos.json')
API = 'https://graphql.anilist.co'
UA = 'Claudia-Claude/1.0 (asistente personal; uso privado)'
_lock = threading.Lock()

POR_DEFECTO = {
    'aviso_capitulo_nuevo': True,
    'aviso_capitulo_desde': '18:00',
    'aviso_capitulo_hasta': '23:30',
    'aviso_capitulo_cada_h': 2.5,
    'aviso_capitulo_margen_min': 60,
    'aviso_capitulo_dias': 3,
    'aviso_capitulo_pongo_min': 5,
    'aviso_capitulo_series': [],
    'aviso_capitulo_series_dias': 120,
}
BUSQUEDA_VIDA_S = 24 * 3600
MAX_SERIES = 20
MAX_MEDIAS = 60

AVISO = {}            # {'item', 't'}: el último aviso (para "pónmelo" unos minutos después)

Q_BUSCAR = ('query($s:String){Page(perPage:10){media(search:$s,type:ANIME,sort:[SEARCH_MATCH]){id status '
            'title{romaji english userPreferred} synonyms nextAiringEpisode{episode airingAt} '
            'externalLinks{site url}}}}')
Q_HORARIO = ('query($ids:[Int],$d:Int,$h:Int,$p:Int){Page(page:$p,perPage:50){pageInfo{hasNextPage} '
             'airingSchedules(mediaId_in:$ids,airingAt_greater:$d,airingAt_lesser:$h,sort:TIME_DESC)'
             '{episode airingAt mediaId}}}')


def c(cfg, k):
    try:
        v = (cfg or {}).get(k)
    except Exception:
        v = None
    return POR_DEFECTO.get(k) if v is None else v


def _norm(t):
    import streaming
    return streaming.normalizar(t)


# ------------------------------------------------------------------ estado (memoria\capitulos_nuevos.json)
def cargar_estado(ruta=None):
    try:
        with open(ruta or ESTADO, encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except (OSError, ValueError):
        d = {}
    d.setdefault('busquedas', {})          # nombre normalizado -> {'t', 'medias': [...]}
    d.setdefault('medias', {})             # id (texto) -> {'titulo', 'cr', 'nombre'}
    d.setdefault('emisiones', [])          # [{'id', 'ep', 't'}] recientes
    d.setdefault('avisados', [])           # ['id:ep']
    d.setdefault('ultima_revision', 0)
    return d


def guardar_estado(d, ruta=None):
    import archivo_seguro
    d['avisados'] = list(d.get('avisados') or [])[-400:]
    ruta = ruta or ESTADO
    with _lock:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        archivo_seguro.escribir_json(ruta, d, indent=1)


# ------------------------------------------------------------------ AniList (solo lectura)
def _http(query, variables, timeout=12):
    cuerpo = json.dumps({'query': query, 'variables': variables}).encode('utf-8')
    req = urllib.request.Request(API, data=cuerpo, method='POST',
                                 headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                                          'User-Agent': UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        d = json.loads(r.read().decode('utf-8'))
    if d.get('errors') and not d.get('data'):
        raise OSError('AniList: %s' % str(d['errors'])[:120])
    return d.get('data') or {}


def cr_id(url):
    """'https://www.crunchyroll.com/es/series/GDKHZEP8W/mashle' -> 'GDKHZEP8W' (o '')."""
    m = re.search(r'crunchyroll\.com/(?:[a-z]{2}(?:-[a-z]{2,3})?/)?series/([A-Za-z0-9]+)', str(url or ''))
    return m.group(1).upper() if m else ''


def _media(m):
    tit = m.get('title') or {}
    titulos = [x for x in (tit.get('english'), tit.get('romaji'), tit.get('userPreferred')) if x]
    titulos += [x for x in (m.get('synonyms') or [])[:6] if x]
    cr = ''
    for e in m.get('externalLinks') or []:
        if 'crunchyroll' in str(e.get('site') or '').lower() and cr_id(e.get('url')):
            cr = e.get('url')
            break
    prox = m.get('nextAiringEpisode') or {}
    return {'id': int(m.get('id') or 0), 'estado': m.get('status') or '', 'titulos': titulos[:9], 'cr': cr,
            'prox_ep': prox.get('episode'), 'prox_t': prox.get('airingAt')}


def buscar(nombre, http=None):
    """Animes de AniList que se llaman parecido a `nombre` -> [{'id', 'estado', 'titulos', 'cr', ...}]."""
    d = (http or _http)(Q_BUSCAR, {'s': str(nombre)[:80]})
    return [_media(m) for m in ((d.get('Page') or {}).get('media') or []) if m.get('id')]


def horario(ids, desde, hasta, http=None):
    """Capítulos emitidos entre desde y hasta (epoch) de esos animes -> [{'id', 'ep', 't'}] (más nuevo primero)."""
    ids = [int(i) for i in ids][:MAX_MEDIAS]
    if not ids:
        return []
    salida = []
    for p in (1, 2, 3):
        d = (http or _http)(Q_HORARIO, {'ids': ids, 'd': int(desde), 'h': int(hasta), 'p': p})
        pag = d.get('Page') or {}
        for a in pag.get('airingSchedules') or []:
            if a.get('mediaId') and a.get('episode') and a.get('airingAt'):
                salida.append({'id': int(a['mediaId']), 'ep': int(a['episode']), 't': int(a['airingAt'])})
        if not (pag.get('pageInfo') or {}).get('hasNextPage'):
            break
    return salida


# ------------------------------------------------------------------ qué series sigue
def series_seguidas(cfg, ruta_streaming=None, ahora=None):
    """[{'nombre', 'titulo', 'cr_id', 'visto_t'}] de Crunchyroll (memoria de streaming.py + lista extra)."""
    import streaming
    ahora = ahora or time.time()
    limite = ahora - float(c(cfg, 'aviso_capitulo_series_dias') or 120) * 86400
    try:
        with open(ruta_streaming or streaming.RUTA_MEMORIA, encoding='utf-8') as f:
            mem = json.load(f)
    except (OSError, ValueError):
        mem = {}
    salida, vistos = [], set()
    for s in (mem.get('series') if isinstance(mem, dict) else None) or []:
        if not isinstance(s, dict) or s.get('sitio') != 'crunchyroll' or (s.get('t') or 0) < limite:
            continue
        titulo = s.get('titulo') or s.get('dicho') or ''
        nombre = streaming.nombre_hablable(titulo) or s.get('dicho') or ''
        clave = cr_id(s.get('serie')) or _norm(nombre)
        if not nombre or clave in vistos:
            continue
        vistos.update({clave, _norm(nombre), _norm(s.get('dicho'))})
        salida.append({'nombre': nombre, 'titulo': titulo, 'dicho': s.get('dicho') or '', 'cr_id': cr_id(s.get('serie')),
                       'visto_t': int(s.get('t') or 0)})
    for x in c(cfg, 'aviso_capitulo_series') or []:
        x = str(x or '').strip()
        if x and _norm(x) not in vistos:
            vistos.add(_norm(x))
            salida.append({'nombre': x, 'titulo': x, 'dicho': x, 'cr_id': '', 'visto_t': 0})
    return salida[:MAX_SERIES]


def calza(serie, media):
    """¿Este anime de AniList es esa serie de Crunchyroll? Mismo id de Crunchyroll = sí; si no se sabe el id, nombre
 muy parecido Y que esté en Crunchyroll."""
    import streaming
    mid = cr_id(media.get('cr'))
    if serie.get('cr_id') and mid:
        return serie['cr_id'] == mid
    nombres = [x for x in (serie.get('nombre'), serie.get('titulo'), serie.get('dicho')) if x]
    p = max((streaming.puntaje(n, t) for n in nombres for t in media.get('titulos') or []), default=0)
    if not mid:
        # AniList no siempre tiene el enlace de Crunchyroll (One Piece no lo tiene): solo con el nombre casi exacto
        # y en emisión
        return p >= 0.95 and media.get('estado') in ('RELEASING', 'NOT_YET_RELEASED')
    return p >= 0.85


def medias_de(serie, estado, http=None, ahora=None, forzar=False):
    """Los animes de AniList de esa serie (todas sus temporadas en Crunchyroll), con caché de 24 h."""
    ahora = ahora or time.time()
    clave = serie.get('cr_id') or _norm(serie.get('nombre'))
    b = estado['busquedas'].get(clave)
    if forzar or not b or ahora - (b.get('t') or 0) > BUSQUEDA_VIDA_S:
        encontrados = []
        for q in [serie.get('nombre'), serie.get('dicho')]:
            if not q:
                continue
            encontrados = [m for m in buscar(q, http) if calza(serie, m)]
            if encontrados:
                break
        b = {'t': int(ahora), 'medias': encontrados[:8]}
        estado['busquedas'][clave] = b
    for m in b.get('medias') or []:
        estado['medias'][str(m['id'])] = {'titulo': serie.get('nombre') or (m.get('titulos') or [''])[0],
                                          'cr': m.get('cr') or '', 'nombre': serie.get('dicho') or serie.get('nombre'),
                                          'visto_t': serie.get('visto_t') or 0}
    return b.get('medias') or []


def revisar(cfg, estado, http=None, ahora=None, log=None, ruta_streaming=None, seguir=None):
    """Busca las series (con caché) y trae el horario de los últimos días. Guarda todo en `estado`."""
    ahora = ahora or time.time()
    ids, error = [], None
    for s in series_seguidas(cfg, ruta_streaming, ahora):
        if seguir is not None and not seguir():
            break
        clave = s.get('cr_id') or _norm(s.get('nombre'))
        en_cache = clave in estado['busquedas'] and ahora - (estado['busquedas'][clave].get('t') or 0) <= BUSQUEDA_VIDA_S
        try:
            ids += [m['id'] for m in medias_de(s, estado, http, ahora)]
        except Exception as e:
            error = e
            if log:
                log('Capítulos nuevos: no pude buscar "%s" (%s)' % (s.get('nombre'), str(e)[:80]), 'a')
            continue
        if not en_cache and http is None:
            time.sleep(0.8)                               # AniList: máx. ~90 consultas por minuto
    if error is not None and not ids:
        raise error
    ids = list(dict.fromkeys(ids))
    dias = float(c(cfg, 'aviso_capitulo_dias') or 3)
    estado['emisiones'] = horario(ids, ahora - (dias + 1) * 86400, ahora, http) if ids else []
    estado['ultima_revision'] = int(ahora)
    if log:
        log('Capítulos nuevos: revisé %d anime(s) en AniList, %d capítulo(s) en los últimos días'
            % (len(ids), len(estado['emisiones'])), 'g')
    return estado


def toca_revisar(estado, cfg, ahora=None):
    ahora = ahora or time.time()
    return ahora - (estado.get('ultima_revision') or 0) >= float(c(cfg, 'aviso_capitulo_cada_h') or 2.5) * 3600


def _minutos(hhmm, defecto):
    m = re.match(r'^\s*(\d{1,2})[:.](\d{2})\s*$', str(hhmm or ''))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else defecto


def en_horario(cfg, ahora=None):
    """Solo desde las 18:00 (regla del usuario: lo espontáneo, desde las 18) hasta las 23:30."""
    t = time.localtime(ahora or time.time())
    m = t.tm_hour * 60 + t.tm_min
    return _minutos(c(cfg, 'aviso_capitulo_desde'), 18 * 60) <= m < _minutos(c(cfg, 'aviso_capitulo_hasta'), 23 * 60 + 30)


def item_de(estado, e):
    info = estado['medias'].get(str(e['id'])) or {}
    return {'id': e['id'], 'ep': e['ep'], 't': e['t'], 'titulo': info.get('titulo') or 'tu serie',
            'cr': info.get('cr') or '', 'nombre': info.get('nombre') or info.get('titulo') or '',
            'visto_t': info.get('visto_t') or 0}


def nuevos(estado, cfg, ahora=None, todos=False):
    """Capítulos ya disponibles (emisión + margen) de los últimos días; sin `todos`, solo los no avisados y no vistos
 con Claude. El más antiguo primero; por serie, solo el más nuevo."""
    ahora = ahora or time.time()
    margen = float(c(cfg, 'aviso_capitulo_margen_min') or 0) * 60
    dias = float(c(cfg, 'aviso_capitulo_dias') or 3) * 86400
    avisados = set(estado.get('avisados') or [])
    por_serie = {}
    for e in estado.get('emisiones') or []:
        if not (ahora - dias <= e['t'] and e['t'] + margen <= ahora):
            continue
        it = item_de(estado, e)
        if not todos and ('%s:%s' % (e['id'], e['ep']) in avisados or it['visto_t'] >= e['t'] + margen):
            continue
        k = _norm(it['titulo'])
        if k not in por_serie or it['ep'] > por_serie[k]['ep'] or (it['ep'] == por_serie[k]['ep'] and
                                                                    it['t'] > por_serie[k]['t']):
            por_serie[k] = it
    return sorted(por_serie.values(), key=lambda x: x['t'])


def marcar_avisado(estado, item):
    clave = '%s:%s' % (item['id'], item['ep'])
    if clave not in estado['avisados']:
        estado['avisados'].append(clave)
    # todas las temporadas/ids de la misma serie con el mismo capítulo (AniList a veces repite)
    for e in estado.get('emisiones') or []:
        if e['ep'] == item['ep'] and _norm(item_de(estado, e)['titulo']) == _norm(item['titulo']):
            k = '%s:%s' % (e['id'], e['ep'])
            if k not in estado['avisados']:
                estado['avisados'].append(k)


# ------------------------------------------------------------------ frases
def frase_aviso(item):
    return '¡Salió el capítulo %d de %s en Crunchyroll! ¿Te lo pongo?' % (item['ep'], item['titulo'])


def _hace(t, ahora):
    m = int(max(0, ahora - t) // 60)
    if m < 60:
        return 'hace %d minutos' % max(m, 1)
    h = m // 60
    if h < 24:
        return 'hace %d hora%s' % (h, '' if h == 1 else 's')
    d = h // 24
    return 'hace %d día%s' % (d, '' if d == 1 else 's')


_DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def _cuando(t, ahora):
    a, b = dt.datetime.fromtimestamp(ahora), dt.datetime.fromtimestamp(t)
    hora = b.strftime('%H:%M')
    dif = (b.date() - a.date()).days
    if dif == 0:
        return 'hoy a las %s' % hora
    if dif == 1:
        return 'mañana a las %s' % hora
    if dif < 7:
        return 'el %s a las %s' % (_DIAS[b.weekday()], hora)
    return 'el %d/%d a las %s' % (b.day, b.month, hora)


def poner_aviso(item, ahora=None):
    AVISO.clear()
    AVISO.update(item=dict(item), t=ahora or time.time())


def aviso_vigente(cfg, ahora=None):
    if not AVISO:
        return None
    if (ahora or time.time()) - AVISO.get('t', 0) > float(c(cfg, 'aviso_capitulo_pongo_min') or 5) * 60:
        return None
    return AVISO.get('item')


def olvidar_aviso():
    AVISO.clear()


# ------------------------------------------------------------------ entender (sin red)
_PREFIJO = r'^(?:(?:oye|hey|ey|ya|ahora|y|mejor|por favor|porfa|ya po|si|sip|dale|bueno|ok|okey)\s+)*' \
           r'(?:(?:claude|claudio|claudia|claude)\s+)?'
_PONLO = re.compile(_PREFIJO + r'(?:si\s+|dale\s+|ya\s+)?(?:ponmelo|ponlo|ponelo|pongalo|ponla|ponmela|'
                    r'pon(?:me)? (?:ese|el|el nuevo|ese nuevo) (?:capitulo|episodio)(?: nuevo)?|'
                    r'pon(?:me)?lo (?:ahora|altiro|al tiro|ya)|veamoslo|quiero verlo|lo quiero ver|'
                    r'pon(?:me)? el capitulo nuevo|pon(?:me)?lo en crunchyroll)'
                    r'(?:\s+(?:claude|po|porfa|por favor|altiro|al tiro|ahora|ya))*$')

_CAP = r'(?:capitulos?|episodios?|caps?|eps?)'
_PREG = re.compile(
    r'^(?:(?:oye|hey|ey|y|claude|claudio|claudia|claude|sabes|sabes si|me dices si|dime si|revisa si)\s+)*'
    r'(?:ya\s+)?(?:hay|salio|salieron|sacaron|subieron|subio|tienen|tiene|llego|llegaron|esta|estan)\s+'
    r'(?:(?:el|un|una|algun|algunos|los|la|ya)\s+)?(?:nuevo\s+|nuevos\s+)?' + _CAP +
    r'(?:\s+(?:nuevo|nuevos|nueva))?(?:\s+(?:de|del|para)\s+(.+?))?(?:\s+(?:en|de) (?:crunchyroll|crunchy|crunchi))?'
    r'(?:\s+(?:claude|po|hoy|ya))*$')
_OFF = re.compile(r'\bno me (?:avises|digas|hables) (?:mas )?(?:de|cuando salgan?|sobre) (?:los |las )?'
                  r'(?:' + _CAP + r'|estrenos de anime)(?: nuevos?)?\b|\b(?:apaga|desactiva|quita) (?:el |los )?'
                  r'avisos? de (?:' + _CAP + r') nuevos?\b')
_ON = re.compile(r'^(?:claude\s+)?(?:avisame|avisame siempre|me avisas|dime|cuentame) (?:de|cuando salgan?|si salen?) '
                 r'(?:los |las )?(?:' + _CAP + r') nuevos?(?: de mis series| de crunchyroll)?(?: claude| po)?$|'
                 r'\b(?:activa|enciende|prende) (?:el |los )?avisos? de (?:' + _CAP + r') nuevos?\b')


def es_ponlo(texto):
    return bool(_PONLO.match(_norm(texto)))


def entender(texto):
    """-> ('preguntar', nombre o '') | ('apagar', None) | ('encender', None) | None. Sin red."""
    n = _norm(texto)
    if not n or len(n.split()) > 16:
        return None
    if _OFF.search(n):
        return ('apagar', None)
    if _ON.search(n):
        return ('encender', None)
    m = _PREG.match(n)
    if m:
        nombre = (m.group(1) or '').strip()
        nombre = re.sub(r'^(?:la serie|el anime|mi serie|mis series|las series|mis animes|mis anime)\s*', '', nombre)
        nombre = re.sub(r'\s+(?:en|de) (?:crunchyroll|crunchy|crunchi)$', '', nombre).strip()
        if nombre in ('mis series', 'mis animes', 'mi serie', 'mis anime', 'las series', 'algo', 'nada', 'eso',
                      'crunchyroll', 'crunchy'):
            nombre = ''
        return ('preguntar', nombre)
    return None


# ------------------------------------------------------------------ preguntar a mano
def preguntar(cfg, estado, nombre, http=None, ahora=None, ruta_streaming=None):
    """"¿Hay capítulo nuevo de X?" (o de todas si nombre=''). -> (frase, item para "¿Te lo pongo?" o None)."""
    ahora = ahora or time.time()
    margen = float(c(cfg, 'aviso_capitulo_margen_min') or 0) * 60
    if not nombre:
        if not series_seguidas(cfg, ruta_streaming, ahora):
            return ('Todavía no sé qué series sigues en Crunchyroll: pídeme una, por ejemplo "pon Mashle en '
                    'Crunchyroll", y la anoto.', None)
        revisar(cfg, estado, http, ahora, ruta_streaming=ruta_streaming)
        lista = nuevos(estado, cfg, ahora, todos=True)
        if not lista:
            return 'No hay capítulos nuevos de tus series en estos días.', None
        lista = sorted(lista, key=lambda x: -x['t'])
        partes = ['%s capítulo %d' % (x['titulo'], x['ep']) for x in lista[:4]]
        txt = partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' y ' + partes[-1]
        return 'Sí: salió %s. ¿Te pongo %s?' % (txt, lista[0]['titulo']), lista[0]
    import streaming
    seguida = None
    for s in series_seguidas(cfg, ruta_streaming, ahora):
        if max(streaming.puntaje(nombre, s['nombre']), streaming.puntaje(nombre, s['titulo'])) >= 0.85:
            seguida = s
            break
    serie = seguida or {'nombre': streaming.nombre_hablable(nombre.title()) or nombre, 'titulo': nombre,
                        'dicho': nombre, 'cr_id': '', 'visto_t': 0}
    medias = medias_de(serie, estado, http, ahora, forzar=True)
    if not medias:
        return 'No encontré %s en el calendario de estrenos de anime de Crunchyroll.' % nombre, None
    hablado = serie['nombre']
    dias = max(float(c(cfg, 'aviso_capitulo_dias') or 3), 7)
    emis = horario([m['id'] for m in medias], ahora - dias * 86400, ahora, http)
    if emis:
        e = max(emis, key=lambda x: (x['t'], x['ep']))
        for x in emis:
            estado['emisiones'] = [y for y in estado['emisiones'] if (y['id'], y['ep']) != (x['id'], x['ep'])] + [x]
        it = item_de(estado, e)
        if e['t'] + margen <= ahora:
            return ('Sí: el capítulo %d de %s salió %s. ¿Te lo pongo?' % (e['ep'], hablado, _hace(e['t'], ahora)),
                    it)
        return ('El capítulo %d de %s salió en Japón %s; a Crunchyroll suele llegar en un rato.'
                % (e['ep'], hablado, _hace(e['t'], ahora)), None)
    prox = [m for m in medias if m.get('prox_t') and m['prox_t'] > ahora]
    if prox:
        p = min(prox, key=lambda m: m['prox_t'])
        return ('Todavía no. El capítulo %d de %s sale %s.' % (p['prox_ep'], hablado, _cuando(p['prox_t'], ahora)),
                None)
    return 'No hay capítulos nuevos de %s esta semana; parece que no está en emisión.' % hablado, None


# ------------------------------------------------------------------ ponerlo (streaming.py)
def pedido_de(item):
    """El pedido para streaming.py: el último capítulo de la serie; en un estreno (capítulo 1) "continuar viendo"
 (la página de la serie suele abrir en la temporada que venías viendo)."""
    return {'sitio': 'crunchyroll', 'nombre': item.get('nombre') or item.get('titulo') or '', 'temporada': None,
            'capitulo': None if int(item.get('ep') or 0) <= 1 else 'ultimo', 'modo': 'ver',
            'frase': 'capítulo nuevo de %s' % item.get('titulo')}


def poner(item, pedir_fn=None, dormir=None, abrir=None, reloj=None):
    """Va al capítulo nuevo en Crunchyroll (extensión de Brave). Devuelve la frase para decir."""
    import streaming
    pedido = pedido_de(item)
    cr = item.get('cr') or ''
    if cr and streaming.sitio_ok('crunchyroll', cr):
        ses = streaming._Sesion('crunchyroll', pedir_fn, dormir, abrir, reloj)
        cand = {'titulo': item.get('titulo') or pedido['nombre'], 'serie': cr, 'ver': '', 'textos': []}
        frase = streaming.continuar(pedido, cand, ses)
        if frase:
            return frase
    return streaming.pedir(pedido, pedir_fn=pedir_fn, dormir=dormir, abrir=abrir, reloj=reloj)


FRASE_ON = 'Listo, te aviso cuando salgan capítulos nuevos de tus series de Crunchyroll (desde las seis de la tarde).'
FRASE_OFF = 'Listo, ya no te aviso de los capítulos nuevos.'
FRASE_REVISANDO = 'Déjame revisar.'
