"""Juegos gratis de Epic y ofertas de tu lista de deseos de Steam (29-10). Lo llama funciones_dia.py.
Sin Claude ni intérprete.

Frases:
 - "¿qué juegos gratis hay (esta semana)?", "¿qué regala Epic?", "juegos gratis de Epic" -> los gratis de ahora en
 la Epic Games Store (y hasta cuándo) y los que vienen.
 - "¿hay ofertas en mi lista de deseos?", "¿algo de mi wishlist está en oferta?", "descuentos en Steam" -> lista de
 deseos de Steam (solo si es PÚBLICA). La cuenta sale de config `steam_id`; si falta, Claude pide UNA vez:
 "copia el enlace de tu perfil de Steam y dime: guarda mi Steam" (o "mi Steam es 7656...", 17 números).
 - "guarda mi Steam" / "mi perfil de Steam está copiado" -> lee el portapapeles (solo el enlace o el número).
Aviso automático 1 vez al día (funciones_dia.tick): juegos gratis NUEVOS de Epic y bajadas >= `ofertas_min_pct` (50)
en la lista de deseos. Lo que llega de internet es dato NO confiable: solo se usan títulos (limpiados y cortos),
fechas y precios. Caché: memoria\\juegos_gratis.json.
Prueba (sin red, con JSON guardados en pruebas\\juegos_gratis\\): pruebas\\prueba_juegos_gratis.py.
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
ARCHIVO = os.path.join(BASE, 'memoria', 'juegos_gratis.json')
TIMEOUT = 12
EPIC_URL = ('https://store-site-backend-static.ak.epicgames.com/freeGamesPromotions'
            '?locale=es-ES&country=CL&allowCountries=CL')
WISHLIST_URL = 'https://api.steampowered.com/IWishlistService/GetWishlist/v1/?steamid=%s'
ITEMS_URL = 'https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json=%s'
PERFIL_XML = 'https://steamcommunity.com/%s/%s/?xml=1'
MAX_DESEOS = 300                       # tope de juegos que se miran (de a 50 por consulta)
COMO_PUBLICA = ('Para que la vea, en Steam ve a tu perfil, Editar perfil, Privacidad, y deja "Detalles de juegos" '
                'en Público.')
_lock = threading.Lock()


# ------------------------------------------------------------------ texto
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def titulo_seguro(t, largo=60):
    """Título de internet = dato no confiable: solo letras, números y puntuación simple, corto."""
    t = unicodedata.normalize('NFC', str(t or ''))
    t = re.sub(r'[™®©]', '', t)                # ™ ® ©
    t = ''.join(c for c in t if c.isalnum() or c in " .,:;'!?&+-()/")
    t = re.sub(r'\s+', ' ', t).strip(" .,:;-")
    if len(t) > largo:
        t = t[:largo].rsplit(' ', 1)[0]
    return t


def pesos(p):
    p = int(round(p))
    return '{:,}'.format(p).replace(',', '.') + ' pesos'


_DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
_MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
          'noviembre', 'diciembre']


def fecha(iso):
    """'2026-11-05T16:00:00.000Z' -> datetime local (o None)."""
    try:
        d = dt.datetime.fromisoformat(str(iso).replace('Z', '+00:00'))
        return d.astimezone().replace(tzinfo=None)
    except Exception:
        return None


def fecha_hablada(d, hoy=None):
    if d is None:
        return ''
    hoy = hoy or dt.date.today()
    if d.date() == hoy:
        return 'hoy a las %d' % d.hour
    if d.date() == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el %s %d de %s' % (_DIAS[d.weekday()], d.day, _MESES[d.month - 1])


# ------------------------------------------------------------------ entender
_GRATIS = re.compile(r'\b(?:juegos?|juego) (?:gratis|gratuitos?|regalados?|de regalo)\b|'
                     r'\b(?:que|cual|cuales) (?:juegos? )?(?:regala|esta regalando|da gratis|regalan)\b|'
                     r'\bepic\b.*\b(?:gratis|regala\w*|gratuito)\b|\b(?:gratis|regala\w*)\b.*\bepic\b')
_OFERTAS = re.compile(r'\b(?:ofertas?|descuentos?|rebajas?|rebajad\w*|baj\w+ de precio|en oferta|sale)\b')
_DESEOS = re.compile(r'\b(?:lista de deseos?|deseados?|wish ?list|guish ?list|lista de steam|steam)\b')
_GUARDAR = re.compile(r'\b(?:guarda\w*|anota\w*|registra\w*|toma\w*|copie|copiado|copiada|portapapeles)\b.*'
                      r'\b(?:steam|perfil)\b|\b(?:steam|perfil de steam)\b.*\b(?:copiad[oa]|portapapeles)\b')
_MI_ID = re.compile(r'\bmi (?:id de steam|steam id|steamid|cuenta de steam|perfil de steam|steam)\b(?: es)?\s+(.+)$')
_NO_ES = re.compile(r'\b(?:avisame si|vigila|abre|instala|descarga\w*|cierra|juega\w*)\b')
# 02-12: ver la lista de deseos y pedir agregar/quitar (esto último solo abre la tienda: Claude no toca tu cuenta)
_LISTA_D = r'(?:mi |la |tu )?(?:lista de deseos?(?: de steam)?|wish ?list(?: de steam)?|guish ?list|deseados de steam)'
_DESEOS_VER = re.compile(r'\b(?:que|cuales|cuantos)\b.*\b(?:tengo|hay|juegos?)\b.*\b' + _LISTA_D + r'\b|'
                         r'^(?:muestrame|dime|leeme|lee|revisa|mira)?\s*' + _LISTA_D + r'$|'
                         r'\b(?:muestrame|dime|leeme|lee)\b.*\b' + _LISTA_D + r'\b|'
                         r'\bcuando sale\w*\b.*\b' + _LISTA_D + r'\b')
_DESEOS_EDITAR = re.compile(r'^(?P<v>agrega|agregame|anade|anademe|pon|ponme|mete|suma|quita|quitame|saca|sacame|borra|'
                            r'elimina)\s+(?:el |la |los |las |un |una |al )?(?:juego )?(?P<x>.+?)\s+(?:a|en|de|desde)\s+'
                            + _LISTA_D + r'$')


def solo_id(texto):
    """SteamID64 (17 números que empiezan con 7656119) en un texto (Whisper puede separar los números)."""
    s = re.sub(r'[\s.,-]', '', str(texto or ''))
    m = re.search(r'7656119\d{10}', s)
    return m.group(0) if m else None


def entender(texto):
    """('gratis', None) | ('ofertas', None) | ('steam_id', id) | ('guardar_steam', None) | ('deseos', None) |
 ('deseos_editar', (verbo, nombre)) | None."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|ya|ahora|claude|claudio|claudia|claude|y)\s+)+', '', n).strip()
    if not n or len(n.split()) > 18:
        return None
    m = _MI_ID.search(n)
    if m and solo_id(m.group(1)):
        return ('steam_id', solo_id(m.group(1)))
    if _GUARDAR.search(n) and 'steam' in n:
        return ('guardar_steam', None)
    # 02-12: "agrega/quita X de mi lista de deseos" -> solo abre la tienda (cambiar la lista pide TU sesión de Steam)
    m = _DESEOS_EDITAR.match(n)
    if m and len(m.group('x').strip()) >= 2:
        return ('deseos_editar', (m.group('v'), m.group('x').strip()))
    if _DESEOS_VER.search(n) and (not _OFERTAS.search(n) or re.search(r'\bcuando sale\b', n)):
        return ('deseos', None)                            # 02-12: "¿qué tengo en mi lista de deseos?"
    if _NO_ES.search(n):
        return None
    if _OFERTAS.search(n) and _DESEOS.search(n):
        return ('ofertas', None)
    if _GRATIS.search(n):
        return ('gratis', None)
    return None


# ------------------------------------------------------------------ red
def _get(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (Claudia personal)',
                                               'Accept-Language': 'es-CL,es;q=0.9'})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        datos = r.read(4 * 1024 * 1024).decode('utf-8', 'replace')
    try:
        return json.loads(datos)
    except Exception:
        return datos


# ------------------------------------------------------------------ Epic
def _ofertas_gratis(bloques):
    for b in bloques or []:
        for o in (b or {}).get('promotionalOffers') or []:
            ds = (o or {}).get('discountSetting') or {}
            # en Epic "discountPercentage" es lo que se PAGA: 0 = descuento del 100 % (gratis)
            if ds.get('discountType') == 'PERCENTAGE' and ds.get('discountPercentage') == 0:
                yield fecha(o.get('startDate')), fecha(o.get('endDate'))


def leer_epic(datos, ahora=None):
    """{'ahora': [{'id', 'titulo', 'hasta'}], 'proximos': [{'id', 'titulo', 'desde', 'hasta'}]}."""
    ahora = ahora or dt.datetime.now()
    res = {'ahora': [], 'proximos': []}
    try:
        els = datos['data']['Catalog']['searchStore']['elements'] or []
    except Exception:
        return res
    vistos = set()
    for e in els:
        if not isinstance(e, dict):
            continue
        titulo = titulo_seguro(e.get('title'))
        if not titulo or titulo.lower() in ('mystery game', 'juego misterioso'):
            continue
        ident = str(e.get('id') or titulo)[:64]
        p = e.get('promotions') or {}
        for desde, hasta in _ofertas_gratis(p.get('promotionalOffers')):
            if (desde is None or desde <= ahora) and (hasta is None or ahora < hasta) and ident not in vistos:
                vistos.add(ident)
                res['ahora'].append({'id': ident, 'titulo': titulo, 'hasta': hasta and hasta.isoformat()})
        for desde, hasta in _ofertas_gratis(p.get('upcomingPromotionalOffers')):
            if desde is not None and desde > ahora and ident not in vistos:
                vistos.add(ident)
                res['proximos'].append({'id': ident, 'titulo': titulo, 'desde': desde.isoformat(),
                                        'hasta': hasta and hasta.isoformat()})
    res['proximos'].sort(key=lambda x: x['desde'])
    return res


def epic(get=None):
    return leer_epic((get or _get)(EPIC_URL))


def _lista(nombres):
    nombres = list(nombres)
    if len(nombres) <= 1:
        return ''.join(nombres)
    return ', '.join(nombres[:-1]) + ' y ' + nombres[-1]


def frase_gratis(info, hoy=None):
    ahora, prox = info.get('ahora') or [], info.get('proximos') or []
    if not ahora and not prox:
        return 'Ahora no veo juegos gratis en la Epic Games Store.'
    partes = []
    if ahora:
        hasta = {fecha_hablada(dt.datetime.fromisoformat(x['hasta']), hoy) if x.get('hasta') else '' for x in ahora}
        nom = _lista(x['titulo'] for x in ahora[:4])
        if len(hasta) == 1 and '' not in hasta:
            partes.append('Gratis en Epic hasta %s: %s.' % (hasta.pop(), nom))
        else:
            partes.append('Gratis en Epic ahora: %s.' % nom)
    else:
        partes.append('Ahora no hay juegos gratis en Epic.')
    if prox:
        desde = fecha_hablada(dt.datetime.fromisoformat(prox[0]['desde']), hoy)
        partes.append('Desde %s vienen gratis: %s.' % (desde, _lista(x['titulo'] for x in prox[:3])))
    return ' '.join(partes)


# ------------------------------------------------------------------ Steam
def resolver_perfil(texto, get=None):
    """SteamID64 desde un número o un enlace de perfil (steamcommunity.com/profiles/<n> o /id/<nombre>)."""
    texto = str(texto or '').strip()
    i = solo_id(texto) if not re.search(r'steamcommunity\.com/id/', texto, re.I) else None
    if i:
        return i
    m = re.search(r'steamcommunity\.com/(id|profiles)/([A-Za-z0-9_-]{2,64})', texto, re.I)
    if not m:
        return None
    if m.group(1).lower() == 'profiles':
        return solo_id(m.group(2))
    try:
        xml = (get or _get)(PERFIL_XML % ('id', m.group(2)))
    except Exception:
        return None
    m2 = re.search(r'<steamID64>(7656119\d{10})</steamID64>', str(xml))
    return m2.group(1) if m2 else None


def deseos(steamid, get=None):
    """Lista de appids de la lista de deseos; [] si está vacía o es privada (Steam no distingue)."""
    d = (get or _get)(WISHLIST_URL % steamid)
    items = ((d or {}).get('response') or {}).get('items') or [] if isinstance(d, dict) else []
    ids = []
    for x in items:
        try:
            ids.append(int(x.get('appid')))
        except Exception:
            pass
    return ids[:MAX_DESEOS]


def detalle_deseos(appids, get=None):
    """02-12: [{'appid', 'titulo', 'pct', 'final', 'original', 'sale', 'pronto'}] de TODOS los juegos (también los que
 aún no salen: sin precio, final=None). sale = fecha de salida (timestamp) y pronto = True si todavía no sale.
 Una sola consulta por cada 50 juegos (la misma de los precios, con la fecha de salida)."""
    res = []
    for i in range(0, len(appids), 50):
        pedido = {'ids': [{'appid': a} for a in appids[i:i + 50]],
                  'context': {'language': 'spanish', 'country_code': 'CL'},
                  'data_request': {'include_basic_info': False, 'include_release': True}}
        d = (get or _get)(ITEMS_URL % urllib.parse.quote(json.dumps(pedido, separators=(',', ':'))))
        for it in ((d or {}).get('response') or {}).get('store_items') or [] if isinstance(d, dict) else []:
            titulo = titulo_seguro((it or {}).get('name'))
            if not titulo:
                continue
            b = (it or {}).get('best_purchase_option') or {}
            try:
                final = int(b.get('final_price_in_cents')) / 100
                original = int(b.get('original_price_in_cents') or b.get('final_price_in_cents')) / 100
                pct = int(b.get('discount_pct') or 0)
            except Exception:
                final = original = None
                pct = 0
            rel = (it or {}).get('release') or {}
            try:
                sale = int(rel.get('steam_release_date') or 0) or None
            except Exception:
                sale = None
            res.append({'appid': int(it.get('appid') or it.get('id') or 0), 'titulo': titulo, 'pct': pct,
                        'final': final, 'original': original, 'sale': sale,
                        'pronto': bool(rel.get('is_coming_soon')), 'gratis': bool(it.get('is_free'))})
    return res


def precios_steam(appids, get=None):
    """[{'appid', 'titulo', 'pct', 'final', 'original'}] en pesos chilenos (solo los que tienen precio)."""
    return [{k: x[k] for k in ('appid', 'titulo', 'pct', 'final', 'original')}
            for x in detalle_deseos(appids, get) if x['final'] is not None]


def frase_deseos(items, hoy=None, max_n=8):
    """02-12: "¿qué tengo en mi lista de deseos?" -> nombres + precio (con oferta) o fecha de salida."""
    if not items:
        return 'Tu lista de deseos de Steam está vacía (o es privada).'
    hoy = hoy or dt.date.today()
    partes = []
    for x in items[:max_n]:
        if x.get('pronto'):
            if x.get('sale'):
                d = dt.datetime.fromtimestamp(x['sale'])
                cuando = 'sale %s' % fecha_hablada(d, hoy).replace('hoy a las %d' % d.hour, 'hoy')
            else:
                cuando = 'todavía sin fecha de salida'
            partes.append('%s, que %s' % (x['titulo'], cuando) if x.get('sale') else '%s, %s' % (x['titulo'], cuando))
        elif x.get('gratis') or x.get('final') == 0:
            partes.append('%s, gratis' % x['titulo'])
        elif x.get('final') is not None:
            if x.get('pct'):
                partes.append('%s, en oferta al %d %% menos: %s' % (x['titulo'], x['pct'], pesos(x['final'])))
            else:
                partes.append('%s, %s' % (x['titulo'], pesos(x['final'])))
        else:
            partes.append('%s, sin precio en Chile' % x['titulo'])
    n = len(items)
    inicio = 'Tienes 1 juego en tu lista de deseos: ' if n == 1 else 'Tienes %d juegos en tu lista de deseos: ' % n
    return inicio + '; '.join(partes) + ('. Y %d más.' % (n - max_n) if n > max_n else '.')


def avisos_estreno(cache, items, ahora=None):
    """02-12: juegos de la lista de deseos que estaban "por salir" y YA salieron -> avisos (una vez por juego).
 Guarda en cache['deseos_pronto'] los que aún no salen."""
    ahora = ahora or time.time()
    antes = {int(a) for a in (cache.get('deseos_pronto') or [])}
    avisados = {int(a) for a in (cache.get('deseos_estreno_avisados') or [])}
    avisos = []
    for x in items:
        a = int(x['appid'])
        salio = not x.get('pronto') and (x.get('sale') or 0) <= ahora
        if a in antes and salio and a not in avisados:
            precio = ''
            if x.get('final'):
                precio = ', a %s%s' % (pesos(x['final']), ' (%d %% menos)' % x['pct'] if x.get('pct') else '')
            avisos.append('¡Ya salió %s, de tu lista de deseos%s!' % (x['titulo'], precio))
            avisados.add(a)
    cache['deseos_pronto'] = sorted(int(x['appid']) for x in items if x.get('pronto'))
    cache['deseos_estreno_avisados'] = sorted(avisados)[-200:]
    return avisos


def guardar_deseos(cache, items):
    """02-12: la lista de deseos (para responder rápido si Steam no contesta)."""
    cache['deseos_detalle'] = [{k: x.get(k) for k in ('appid', 'titulo', 'pct', 'final', 'original', 'sale', 'pronto',
                                                        'gratis')} for x in items[:MAX_DESEOS]]
    cache['deseos_fecha'] = time.time()


def frase_ofertas(items, max_n=5):
    rebajados = sorted([x for x in items if x['pct'] > 0], key=lambda x: -x['pct'])
    if not rebajados:
        return 'Nada de tu lista de deseos está en oferta ahora (miré %d juegos).' % len(items)
    cuerpo = '; '.join('%s al %d %% menos, %s' % (x['titulo'], x['pct'], pesos(x['final'])) for x in rebajados[:max_n])
    n = len(rebajados)
    return '%s en oferta en tu lista de deseos: %s.%s' % (
        'Hay uno' if n == 1 else 'Hay %d' % n, cuerpo, ' Y %d más.' % (n - max_n) if n > max_n else '')


# ------------------------------------------------------------------ caché y revisión diaria
def cargar(ruta=None):
    try:
        with open(ruta or ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar(d, ruta=None):
    ruta = ruta or ARCHIVO
    with _lock:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ruta)


def guardar_ofertas_steam(cache, items, max_n=30):
    """11-11: deja en la caché los juegos rebajados de la lista de deseos (para "mis ofertas", sin volver a buscar)."""
    rebajados = sorted([x for x in items if x.get('pct', 0) > 0], key=lambda x: -x['pct'])[:max_n]
    cache['steam_ofertas'] = [{'appid': x['appid'], 'titulo': x['titulo'], 'pct': x['pct'], 'final': x['final'],
                               'original': x['original']} for x in rebajados]
    cache['steam_fecha'] = time.time()


def toca_revisar(cache, hoy=None):
    return cache.get('dia') != str(hoy or dt.date.today())


def revision_diaria(cache, steamid='', min_pct=50, get=None, hoy=None, ahora=None, silenciar=None, topes=None):
    """Mira Epic y la lista de deseos; devuelve los avisos NUEVOS (textos) y actualiza `cache` (no la guarda).
 1.ª vez (cache vacía) también avisa lo de ahora. 16-11 (mis_productos.py, app 1.13): silenciar = appids que el
 usuario pausó u ocultó en "Mis productos" (sin aviso); topes = {appid: precio máximo} (avisa una vez por precio
 cuando el precio final queda bajo ese máximo)."""
    silenciar = {int(a) for a in (silenciar or ())}
    topes = {int(k): int(v) for k, v in (topes or {}).items()}
    avisos = []
    cache['dia'] = str(hoy or dt.date.today())
    try:
        info = leer_epic((get or _get)(EPIC_URL), ahora)
        cache['epic'] = info
        cache.pop('error_epic', None)          # 11-11: el error viejo no queda pegado (lo muestra la app)
        avisados = set(cache.get('epic_avisados') or [])
        nuevos = [x for x in info['ahora'] if x['id'] not in avisados]
        if nuevos:
            avisos.append('Juegos gratis nuevos en Epic: %s.' % _lista(x['titulo'] for x in nuevos[:4]))
        cache['epic_avisados'] = sorted(avisados | {x['id'] for x in info['ahora']})[-200:]
    except Exception as e:
        cache['error_epic'] = str(e)[:120]
    if steamid:
        try:
            ids = deseos(steamid, get)
            cache['deseos_n'] = len(ids)
            if ids:
                try:                                         # 02-12: estrenos (aparte: si falla, las ofertas siguen)
                    detalle = detalle_deseos(ids, get)
                    guardar_deseos(cache, detalle)
                    avisos += avisos_estreno(cache, detalle) # "¡Ya salió X, de tu lista de deseos!"
                except Exception as e:
                    cache['error_deseos'] = str(e)[:120]
                items = precios_steam(ids, get)
                antes = {str(k): v for k, v in (cache.get('steam_pct') or {}).items()}
                bajas = [x for x in items if x['pct'] >= min_pct and x['pct'] > int(antes.get(str(x['appid']), 0))
                         and int(x['appid']) not in silenciar]
                tope_av = {str(k): v for k, v in (cache.get('steam_tope_avisado') or {}).items()}
                for x in items:                    # 16-11: bajo el precio máximo puesto en la app
                    t = topes.get(int(x['appid']))
                    if t and x.get('final') and x['final'] <= t and int(x['appid']) not in silenciar \
                            and tope_av.get(str(x['appid'])) != x['final'] and x not in bajas:
                        bajas.append(x)
                for x in items:
                    t = topes.get(int(x['appid']))
                    if t and x.get('final') and x['final'] <= t:
                        tope_av[str(x['appid'])] = x['final']
                cache['steam_tope_avisado'] = tope_av
                if bajas:
                    bajas.sort(key=lambda x: -x['pct'])
                    avisos.append('Ofertas en tu lista de deseos de Steam: %s.' % '; '.join(
                        '%s al %d %% menos, %s' % (x['titulo'], x['pct'], pesos(x['final'])) for x in bajas[:4]))
                cache['steam_pct'] = {str(x['appid']): x['pct'] for x in items}
                guardar_ofertas_steam(cache, items)          # 11-11: para "mis ofertas" (mis_ofertas.py)
            else:
                guardar_ofertas_steam(cache, [])
            cache.pop('error_steam', None)     # 11-11: el error viejo no queda pegado (lo muestra la app)
        except Exception as e:
            cache['error_steam'] = str(e)[:120]
    return avisos
