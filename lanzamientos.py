# -*- coding: utf-8 -*-
"""Lanzamientos nuevos de tus artistas (12-11, idea 28 de informes\\pendientes_ideas_20261112.md). 0 tokens.

1 vez al día revisa si los artistas que más escuchas sacaron algo nuevo y, como mucho 1 vez al día, avisa:
"Ado sacó canción nueva: Shinka. ¿La pongo?" (sí = musica.poner la busca y la pone; no = nada).

Fuente: MusicBrainz API (https://musicbrainz.org/ws/2/, gratis y sin clave; pide un User-Agent propio y máx. 1
consulta por segundo). Elegida sobre el feed RSS del canal de YouTube porque:
 - trae solo LANZAMIENTOS (sencillo, álbum, EP) con fecha de salida, no shorts, directos, clips ni avances;
 - no hace falta averiguar el canal de cada artista (se busca el artista por nombre y se guarda su MBID);
 - probado el 12-11: Ado "Shinka" (05-11) ya estaba una semana después.
 Contra: la base la llenan voluntarios, así que algo puede aparecer con 1-3 días de atraso.
Consultas: 1 por artista nuevo (buscar su MBID, se guarda en memoria\\lanzamientos.json "mbid") + 1 por artista al
día: release-group con "arid:<MBID> AND firstreleasedate:[desde TO hoy]".

Artistas: config "lanzamientos_artistas" (lista editable; por defecto d4vd, bbno$, Ado) + los
"lanzamientos_top" (8) más escuchados según el diario de Claude (memoria\\diario_claude\\eventos.jsonl, eventos
"cancion") y Claude Wrapped (memoria\\wrapped\\AAAA-MM.json "artistas"). Nunca los de "musica_evitar_artistas".
"Nuevo" = salió en los últimos "lanzamientos_dias" (7) y no se avisó antes. Se ignoran directos, recopilaciones,
remixes y "Other". Mismo día y mismo artista = una sola (シンカ / Shinka).
Avisa solo con Claude libre: sin juego, sin transmisión, sin reunión, despierta y sin concentración.
Config: "lanzamientos" (true), "lanzamientos_artistas", "lanzamientos_top" (8), "lanzamientos_dias" (7).
Voz (funciones_dia._lanzamientos_voz): "¿hay lanzamientos nuevos?", "¿sacaron algo nuevo mis artistas?",
"no me avises de lanzamientos" / "avísame de los lanzamientos". Prueba: pruebas\\prueba_lanzamientos.py.
"""
import datetime as dt
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'memoria', 'lanzamientos.json')
API = 'https://musicbrainz.org/ws/2/'
UA = 'Claudia-Claude/1.0 (asistente personal; uso privado)'
POR_DEFECTO = ['d4vd', 'bbno$', 'Ado']
TIPOS_OK = {'single', 'album', 'ep'}
SECUNDARIOS_NO = {'live', 'compilation', 'remix', 'dj-mix', 'interview', 'spokenword', 'audiobook', 'demo',
                  'mixtape/street', 'soundtrack'}
_lock = threading.Lock()
_ULTIMA = {'t': 0.0}


def _norm(t):
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s$]', ' ', t)).strip()


def _leer(ruta, defecto):
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, type(defecto)) else defecto
    except Exception:
        return defecto


def _guardar(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.%d.tmp' % threading.get_ident()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def cargar_estado(ruta=None):
    d = _leer(ruta or ESTADO, {})
    d.setdefault('mbid', {})
    d.setdefault('avisados', [])
    d.setdefault('pendientes', [])
    return d


def guardar_estado(d, ruta=None):
    d['avisados'] = d.get('avisados', [])[-300:]
    with _lock:
        _guardar(ruta or ESTADO, d)


# ------------------------------------------------------------------ red (MusicBrainz)
def _http(ruta, params, timeout=10):
    """GET a MusicBrainz respetando 1 consulta por segundo. Lanza error si no hay red."""
    espera = 1.1 - (time.time() - _ULTIMA['t'])
    if espera > 0:
        time.sleep(espera)
    q = dict(params, fmt='json')
    req = urllib.request.Request(API + ruta + '?' + urllib.parse.urlencode(q), headers={'User-Agent': UA})
    for intento in range(3):
        _ULTIMA['t'] = time.time()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (503, 429) and intento < 2:      # MusicBrainz ocupado o muy seguido: se espera y reintenta
                time.sleep(2.0 + 2 * intento)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if intento == 2:
                raise
            time.sleep(1.5)
    return None


def buscar_mbid(nombre, http=None):
    """MBID del artista (el de nombre igual con mejor puntaje), o None."""
    http = http or _http
    r = http('artist/', {'query': 'artist:"%s"' % nombre.replace('"', ''), 'limit': 5}) or {}
    n = _norm(nombre)
    mejor = None
    for a in r.get('artists') or []:
        iguales = _norm(a.get('name')) == n or any(_norm(x.get('name')) == n for x in a.get('aliases') or [])
        if not iguales:
            continue
        p = int(a.get('score') or 0)
        if mejor is None or p > mejor[0]:
            mejor = (p, a.get('id'))
    return mejor[1] if mejor and mejor[0] >= 80 else None


def lanzamientos_de(mbid, desde, hasta, http=None):
    """[{id, titulo, fecha, tipo}] del artista con fecha de salida entre desde y hasta (ISO)."""
    http = http or _http
    q = 'arid:%s AND firstreleasedate:[%s TO %s]' % (mbid, desde, hasta)
    r = http('release-group/', {'query': q, 'limit': 25}) or {}
    out = []
    for g in r.get('release-groups') or []:
        tipo = str(g.get('primary-type') or '').lower()
        sec = {str(x).lower() for x in g.get('secondary-types') or []}
        fecha = str(g.get('first-release-date') or '')
        if tipo not in TIPOS_OK or sec & SECUNDARIOS_NO or not re.match(r'^\d{4}-\d{2}-\d{2}$', fecha):
            continue
        if not (desde <= fecha <= hasta):
            continue
        out.append({'id': g.get('id'), 'titulo': str(g.get('title') or '').strip(), 'fecha': fecha, 'tipo': tipo})
    # mismo día = el mismo lanzamiento con otro nombre (シンカ / Shinka): queda el primero (el original)
    vistos, unicos = set(), []
    for x in sorted(out, key=lambda y: y['fecha']):
        if x['fecha'] in vistos or not x['titulo']:
            continue
        vistos.add(x['fecha'])
        unicos.append(x)
    return unicos


# ------------------------------------------------------------------ qué artistas
def _partir(artista):
    partes = re.split(r'\s*(?:,|&| y | x | feat\.?| ft\.?| with )\s*', str(artista or ''), flags=re.I)
    return [re.sub(r'\s*-\s*Topic$', '', p).strip() for p in partes if p and p.strip()]


def mas_escuchados(n=8, ev_ruta=None, wrapped_dir=None):
    """Los n artistas que más sonaron (diario de Claude + Wrapped), más escuchado primero."""
    cuenta, nombre = {}, {}

    def sumar(art, k=1):
        for a in _partir(art):
            c = _norm(a)
            if not c:
                continue
            cuenta[c] = cuenta.get(c, 0) + k
            nombre.setdefault(c, a)
    ev = ev_ruta or os.path.join(BASE, 'memoria', 'diario_claude', 'eventos.jsonl')
    try:
        with open(ev, encoding='utf-8') as f:
            for linea in f:
                try:
                    e = json.loads(linea)
                except ValueError:
                    continue
                if e.get('tipo') == 'cancion' and e.get('artista'):
                    sumar(e['artista'])
    except OSError:
        pass
    wd = wrapped_dir or os.path.join(BASE, 'memoria', 'wrapped')
    try:
        for a in sorted(os.listdir(wd))[-3:]:              # los últimos 3 meses
            if a.endswith('.json'):
                for art, k in (_leer(os.path.join(wd, a), {}).get('artistas') or {}).items():
                    sumar(art, int(k or 0))
    except OSError:
        pass
    orden = sorted(cuenta, key=lambda c: -cuenta[c])
    return [nombre[c] for c in orden[:max(0, int(n))]]


def vetado(nombre, cfg):
    t = ' %s ' % _norm(nombre)
    if any(a and (' %s ' % _norm(a)) in t for a in cfg.get('musica_evitar_artistas', []) or []):
        return True
    # 26-11: artistas "de una sola canción" (config "musica_artista_solo_cancion", p. ej. Gogol Bordello: solo
    # Wonderlust King): un lanzamiento suyo es OTRA canción, así que nunca se revisa ni se avisa
    solo = cfg.get('musica_artista_solo_cancion')
    if not isinstance(solo, dict):
        solo = {'gogol bordello': ['wonderlust king']}
    return any(a and (' %s ' % _norm(a)) in t for a in solo)


def artistas(cfg, ev_ruta=None, wrapped_dir=None):
    """Lista final: los de "lanzamientos_artistas" primero, luego los más escuchados; sin repetidos ni vetados."""
    base = cfg.get('lanzamientos_artistas')
    base = list(base) if isinstance(base, list) else list(POR_DEFECTO)
    top = mas_escuchados(int(cfg.get('lanzamientos_top', 8) or 0), ev_ruta, wrapped_dir)
    out, vistos = [], set()
    for a in base + top:
        c = _norm(a)
        if not c or c in vistos or vetado(a, cfg):
            continue
        vistos.add(c)
        out.append(str(a).strip())
    return out


# ------------------------------------------------------------------ revisión del día
def revisar(cfg, estado, hoy=None, http=None, log=None, seguir=None):
    """Busca lo nuevo de cada artista y lo agrega a estado['pendientes']. Devuelve la lista de nuevos.
 seguir(): False = parar (p. ej. empezó un juego). Anota estado['dia_revision'] solo si terminó."""
    log = log or (lambda m, c='g': None)
    hoy = hoy or dt.date.today()
    dias = max(1, int(cfg.get('lanzamientos_dias', 7) or 7))
    desde, hasta = (hoy - dt.timedelta(days=dias)).isoformat(), hoy.isoformat()
    avisados = set(estado.get('avisados') or [])
    pend_ids = {p['id'] for p in estado.get('pendientes') or []}
    nuevos, errores = [], 0
    lista = artistas(cfg)
    for orden, nombre in enumerate(lista):
        if seguir is not None and not seguir():
            log('Lanzamientos: revisión cortada (juego/transmisión)', 'g')
            return nuevos
        clave = _norm(nombre)
        try:
            mbid = estado['mbid'].get(clave)
            if mbid is None:
                mbid = buscar_mbid(nombre, http) or ''
                estado['mbid'][clave] = mbid
            if not mbid:
                continue
            for x in lanzamientos_de(mbid, desde, hasta, http):
                if x['id'] in avisados or x['id'] in pend_ids:
                    continue
                x.update(artista=nombre, orden=orden)
                nuevos.append(x)
                pend_ids.add(x['id'])
        except Exception as e:
            errores += 1
            log('Lanzamientos: %s falló (%s)' % (nombre, str(e)[:80]), 'a')
            if errores >= 3:
                return nuevos                              # sin red: se intenta otro día
    estado['pendientes'] = [p for p in (estado.get('pendientes') or []) + nuevos if p.get('fecha', '') >= desde]
    estado['dia_revision'] = hoy.isoformat()
    log('Lanzamientos: revisé %d artista(s), %d nuevo(s)' % (len(lista), len(nuevos)), 'g')
    return nuevos


def toca_revisar(estado, hoy=None):
    hoy = hoy or dt.date.today()
    return estado.get('dia_revision') != hoy.isoformat()


def toca_avisar(estado, hoy=None):
    hoy = hoy or dt.date.today()
    return estado.get('dia_aviso') != hoy.isoformat() and bool(estado.get('pendientes'))


def elegir(estado, cfg=None, hoy=None):
    """El pendiente a avisar hoy (el del artista más arriba en la lista; a igual, el más reciente) o None.
 Quita de pendientes los vencidos y los de artistas vetados."""
    cfg = cfg or {}
    hoy = hoy or dt.date.today()
    dias = max(1, int(cfg.get('lanzamientos_dias', 7) or 7))
    desde = (hoy - dt.timedelta(days=dias)).isoformat()
    vivos = [p for p in estado.get('pendientes') or [] if p.get('fecha', '') >= desde
             and not vetado(p.get('artista', ''), cfg) and not vetado(p.get('titulo', ''), cfg)]
    estado['pendientes'] = vivos
    if not vivos:
        return None
    return sorted(vivos, key=lambda p: (p.get('orden', 99), [-ord(c) for c in p.get('fecha', '')]))[0]


def marcar_avisado(estado, item, hoy=None):
    hoy = hoy or dt.date.today()
    estado['dia_aviso'] = hoy.isoformat()
    estado.setdefault('avisados', []).append(item['id'])
    estado['pendientes'] = [p for p in estado.get('pendientes') or [] if p['id'] != item['id']]


def frase_aviso(item):
    a, t = item.get('artista') or 'Uno de tus artistas', item.get('titulo') or ''
    if item.get('tipo') == 'album':
        return '%s sacó un álbum nuevo: %s. ¿Lo pongo?' % (a, t)
    if item.get('tipo') == 'ep':
        return '%s sacó un EP nuevo: %s. ¿Lo pongo?' % (a, t)
    return '%s sacó canción nueva: %s. ¿La pongo?' % (a, t)


def consulta_musica(item):
    """Lo que se le pide a musica.poner (título + artista)."""
    return ('%s %s' % (item.get('titulo') or '', item.get('artista') or '')).strip()


# ------------------------------------------------------------------ voz
def entender(texto):
    """'consultar' | 'apagar' | 'encender' | None."""
    n = _norm(texto)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claude|claudia)\b ?', '', n).strip()
    if not re.search(r'\b(?:lanzamientos?|estrenos?|novedades musicales|(?:cancion|canciones|musica|temas?|album|'
                     r'algo) nuev[oa]s?)\b', n):
        return None
    if re.search(r'\b(?:pon|ponme|reproduce|toca|busca(?:me)?)\b', n):
        return None                                        # "pon algo nuevo de Ado" = música, no esto
    if re.search(r'^(?:ya )?no (?:me )?avises\b|^(?:apaga|desactiva|quita)\b.*\b(?:avisos?|aviso)\b', n):
        return 'apagar' if re.search(r'\blanzamientos?|estrenos?\b', n) else None
    if re.search(r'^(?:avisame|activa|enciende)\b.*\b(?:lanzamientos?|estrenos?)\b', n):
        return 'encender'
    if re.search(r'\b(?:hay|sacaron|saco|salio|salieron|tienen|hubo|que)\b', n) and \
            re.search(r'\b(?:lanzamientos?|estrenos?|nuev[oa]s?)\b', n) and \
            re.search(r'\b(?:lanzamientos?|estrenos?|mis artistas|artistas?|cantantes?|ado|d4vd|bbno|'
                      r'cancion(?:es)? nuevas?|musica nueva|novedades musicales)\b', n):
        return 'consultar'
    return None


FRASE_ON = 'Listo, te aviso cuando tus artistas saquen algo nuevo.'
FRASE_OFF = 'Listo, ya no te aviso de lanzamientos nuevos.'
FRASE_NADA = 'Revisé y tus artistas no han sacado nada nuevo esta semana.'
FRASE_REVISANDO = 'Déjame revisar, tarda unos segundos.'
