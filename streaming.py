"""Series y películas en sitios de streaming por voz (02-12-2026): "Claude, pon Mashle en Crunchyroll".

Sitios: Crunchyroll, Netflix, Disney+, Paramount+ y Max (HBO Max). Kick NO pasa por aquí: sus canales, directos y
videos pasados ya los atiende kick_videos.py (30-10) y se mantiene igual.

Cómo lo hace (sin pantallazos, sin teclas ni mouse): por la extensión privada de Brave (brave_ext.streaming, acción
'streaming' de brave_claude\\background.js):
 1. abre la BÚSQUEDA del sitio por dirección (reusa la pestaña del sitio si ya hay una abierta);
 2. lee los resultados del DOM (texto de página = dato no confiable: solo se comparan títulos y se usan enlaces del
 mismo sitio) y elige la serie que mejor calza con lo dicho; si hay dos muy parecidas pregunta "¿Era X o Y?";
 3. va al episodio: por defecto "continuar viendo" (el enlace de reproducir de la tarjeta, o el botón principal de la
 página de la serie); con "capítulo N" / "temporada N" busca ese episodio en la página de la serie (si hace falta,
 aprieta la temporada: botón acotado que la extensión vuelve a revisar).
Si algo no se puede leer (cada sitio tiene su DOM y cambia), deja la búsqueda abierta: "te dejé la búsqueda, elige tú".
Si el sitio pide perfil ("¿Quién está viendo?") solo entra si hay UN perfil sin candado; si no, avisa. Si pide login,
avisa (nunca login, cuentas, planes, cobros ni datos).

LOS SELECTORES DE CADA SITIO ESTÁN EN SITIOS (abajo): ajustarlos ahí no requiere recargar la extensión.
Pruebas: pruebas\\prueba_streaming.py (DOM falso, nada real).
"""
import os
import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher
from urllib.parse import quote, urlparse

BASE = os.path.dirname(os.path.abspath(__file__))
RUTA_MEMORIA = os.path.join(BASE, 'memoria', 'streaming_series.json')
PREGUNTA = {}                       # {'pedido', 'opciones', 'tab', 't'}: "¿Era X o Y?"
PREGUNTA_SEGUNDOS = 45
_LOCK = threading.Lock()

# ----------------------------------------------------------------------------------------------------------------
# UN SOLO LUGAR para ajustar cada sitio. Claves:
# nombre cómo se dice · dominios (también en la extensión: STREAMING) · inicio portada
# buscar dirección de búsqueda ({q} = lo dicho) · dichos regex de cómo se nombra el sitio al hablar
# serie regex de la RUTA de una serie/película · ver regex de la RUTA de reproducir un episodio
# tarjeta CSS de la tarjeta de un resultado/episodio · titulo CSS del título dentro de la tarjeta
# temporada CSS del selector de temporadas · perfil CSS de cada perfil en "¿Quién está viendo?"
# fuera CSS de zonas que no son resultados (menús) · serie_desde_ver (regex, plantilla) para armar la
# página de la serie desde un enlace de reproducir (Netflix: /watch/ID -> /title/ID)
# capitulos True si se sabe llegar a un capítulo exacto desde la página de la serie
SITIOS = {
    'crunchyroll': {
        'nombre': 'Crunchyroll', 'dominios': ('crunchyroll.com',),
        'inicio': 'https://www.crunchyroll.com/es',
        'buscar': 'https://www.crunchyroll.com/es/search?q={q}',
        'dichos': r'(?:crunchy ?ro+l+|crunchi ?ro+l+|crunchy ?rol+|crunchy|crunchi|cronchy ?roll|cronchi ?rol+|cranchy ?roll|'
                  r'cranchi ?rol+|crunch ?roll|kranchy ?roll|kranchi ?rol+)',
        'serie': r'^/(?:[a-z]{2}(?:-[a-z]{2,3})?/)?series/[A-Za-z0-9]+',
        'ver': r'^/(?:[a-z]{2}(?:-[a-z]{2,3})?/)?watch/[A-Za-z0-9]+',
        'tarjeta': '[class*="card" i], [data-t*="card" i], article, li',
        'titulo': '[data-t="title"], h4, h3, [class*="title" i]',
        'temporada': '[class*="season" i], [data-t*="season" i]',
        'perfil': '[class*="profile" i] button, [data-t*="profile" i]',
        'fuera': 'header, nav, footer',
        'capitulos': True,
        'historial': 'https://www.crunchyroll.com/es/history',      # 02-12: lo que vio (para "donde quedé")
    },
    'netflix': {
        'nombre': 'Netflix', 'dominios': ('netflix.com',),
        'inicio': 'https://www.netflix.com/browse',
        'buscar': 'https://www.netflix.com/search?q={q}',
        'dichos': r'(?:netflix|netflis|netflics|net flix|netflex|netflic)',
        'serie': r'^/(?:[a-z]{2}(?:-[a-z]{2})?/)?title/\d+',
        'ver': r'^/watch/\d+',
        'tarjeta': '.title-card-container, .title-card, .slider-item, [class*="title-card" i]',
        'titulo': '.fallback-text, [class*="title" i]',
        'temporada': '[data-uia*="season" i], [class*="season" i]',
        'perfil': '.profile-link, [data-uia*="profile-link" i], [class*="profile-icon" i]',
        'fuera': 'header, nav, footer',
        'serie_desde_ver': (r'^/watch/(\d+)', 'https://www.netflix.com/title/{0}'),
        'capitulos': False,
    },
    'disney': {
        'nombre': 'Disney Plus', 'dominios': ('disneyplus.com',),
        'inicio': 'https://www.disneyplus.com/',
        'buscar': 'https://www.disneyplus.com/search?q={q}',
        'dichos': r'(?:disney(?: ?plus| mas| \+)?|disni(?: ?plus| mas)?|disnei(?: ?plus| mas)?)',
        'serie': r'/(?:series|movies|browse/entity-[\w-]+)(?:/|$)',
        'ver': r'/(?:video|play)/[\w-]+',
        'tarjeta': '[data-testid*="set-item" i], [data-testid*="tile" i], [class*="tile" i], [class*="card" i], li',
        'titulo': '[data-testid*="title" i], [class*="title" i], h3, h4',
        'temporada': '[data-testid*="season" i], [class*="season" i]',
        'perfil': '[data-testid*="profile" i], [class*="profile-avatar" i], [class*="profile" i] button',
        'fuera': 'header, nav, footer',
        'capitulos': False,
    },
    'paramount': {
        'nombre': 'Paramount Plus', 'dominios': ('paramountplus.com',),
        'inicio': 'https://www.paramountplus.com/',
        'buscar': 'https://www.paramountplus.com/search/?q={q}',
        'dichos': r'(?:paramount(?: ?plus| mas| \+)?|paramaunt(?: ?plus| mas)?|para mount(?: plus)?)',
        'serie': r'^/(?:[a-z]{2}/)?(?:shows|movies)/[\w-]+',
        'ver': r'/video/[\w-]+|/(?:shows|movies)/[\w-]+/video/',
        'tarjeta': '[class*="tile" i], [class*="card" i], [class*="poster" i], li',
        'titulo': '[class*="title" i], h3, h4',
        'temporada': '[class*="season" i], [data-testid*="season" i]',
        'perfil': '[class*="profile" i] button, [class*="profile" i] a, [data-testid*="profile" i]',
        'fuera': 'header, nav, footer',
        'capitulos': False,
    },
    'max': {
        'nombre': 'HBO Max', 'dominios': ('max.com', 'hbomax.com'),
        'inicio': 'https://play.hbomax.com/',
        'buscar': 'https://play.hbomax.com/search?q={q}',
        'dichos': r'(?:hbo ?max|hbo|h b o(?: max)?|hache be o(?: max)?|(?<=\ben )max)',
        'serie': r'^/(?:show|movie|series|feature|mini-series|standalone)/[\w-]+',
        'ver': r'^/video/watch/[\w-]+',
        'tarjeta': '[data-testid*="tile" i], [class*="tile" i], [class*="card" i], li',
        'titulo': '[data-testid*="title" i], [class*="title" i], h3, h4',
        'temporada': '[data-testid*="season" i], [class*="season" i]',
        'perfil': '[data-testid*="profile" i], [class*="profile" i] button',
        'fuera': 'header, nav, footer',
        'capitulos': False,
    },
}
CFG_EXT = ('serie', 'ver', 'tarjeta', 'titulo', 'temporada', 'perfil', 'fuera')    # lo que va a la extensión

_NUMEROS = {'uno': 1, 'una': 1, 'un': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
            'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15,
            'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veintiuno': 21,
            'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25}
_ORDINALES = {'primer': 1, 'primera': 1, 'primero': 1, 'segunda': 2, 'segundo': 2, 'tercera': 3, 'tercer': 3,
              'tercero': 3, 'cuarta': 4, 'cuarto': 4, 'quinta': 5, 'quinto': 5, 'sexta': 6, 'sexto': 6,
              'septima': 7, 'septimo': 7, 'octava': 8, 'octavo': 8, 'novena': 9, 'noveno': 9, 'decima': 10,
              'decimo': 10}
_NUM = r'(\d{1,4}|' + '|'.join(sorted(_NUMEROS, key=len, reverse=True)) + r')'
_ORD = r'(' + '|'.join(sorted(_ORDINALES, key=len, reverse=True)) + r')'

_VERBO = (r'(?:pon|ponme|ponle|pone|poner|coloca|colocame|reproduce|reproduceme|abre|abreme|busca|buscame|'
          r'quiero ver|quiero seguir viendo|quiero ver como sigue|quiero continuar viendo|quiero seguir con|'
          r'quiero continuar con|quiero seguir|quiero continuar|quisiera ver|me gustaria ver|'
          r'sigue con|seguir con|continua con|continuar con|veamos|vamos a ver|mira|miremos|ver|'
          r'sigue viendo|seguir viendo|sigamos viendo|continua viendo|continuar viendo|continuemos viendo|'
          r'continua|continuar|continuemos|dale play a|dale play|play a|play|'
          r'reanuda|reanudame|reanudar|reanudemos|retoma|retomame|retomar|retomemos|'      # 11-12
          r'sigamos con|sigue|seguir|sigamos)')         # 04-12: "sigue mashe" (sin sitio: solo con una serie vista o conocida)
_NO_ES = re.compile(r'\b(?:pantalla completa|pestana|pestanas|ventana|volumen|pausa|pausar|pausalo|cierra|cerra|'
                    r'cerrar|minuto|minutos|adelanta|adelantalo|retrocede|subtitulos?|anterior|'
                    r'cancion|canciones|musica|opening|ending|soundtrack|ost|playlist|lista de|amv|trailer|letra|'
                    r'youtube|you tube|spotify|kick|twitch|resumen|resumeme)\b')
_RELLENO = {'el', 'la', 'los', 'las', 'lo', 'de', 'del', 'en', 'a', 'al', 'y', 'mi', 'su', 'serie', 'series',
            'anime', 'pelicula', 'peli', 'show', 'programa', 'capitulo', 'episodio', 'temporada', 'por', 'favor',
            'porfa', 'po', 'ahi', 'aca', 'nuevo', 'nueva', 'otra', 'vez', 'mas'}
# 02-12: el navegador o la pestaña no son el nombre de una serie ("abre en brave hbo", "pon netflix en una pestaña nueva")
_NAVEGADOR = re.compile(r'\b(?:(?:en|de|con|desde|por)\s+)?(?:(?:el|la|una|otra)\s+)?(?:brave|chrome|google chrome|'
                        r'navegador|browser|edge|firefox|pestana nueva|nueva pestana|pestana|ventana nueva|'
                        r'nueva ventana|ventana)\b')
_NO_NOMBRE = {'algo', 'eso', 'esto', 'esa', 'ese', 'este', 'esta', 'una', 'un', 'uno', 'otro', 'otra', 'algo bueno',
              'lo que estaba viendo', 'lo que estabamos viendo', 'lo mismo', 'donde quede', 'donde quedamos',
              'lo que veia', 'lo que estaba', 'mi serie', 'la serie', 'una serie', 'un anime', 'una pelicula'}
# 02-12 22:54: "el último capítulo de Mashle que estaba viendo" / "donde quedé" / "que vi" / "por donde iba" = seguir
# donde quedó (no es parte del nombre, y "el último capítulo" con esto NO es el último publicado sino el que iba).
_DONDE_IBA = re.compile(
    r'\b(?:(?:desde |hasta |por |en )?(?:donde|adonde)|(?:en |de )?(?:el |la |lo )?(?:que|cual))\s+'
    r'(?:(?:me|nos|lo|la|le|te)\s+)?'
    r'(?:(?:estaba|estabamos|estoy|estamos|estuve|estuvimos|estaria|iba|ibamos|he estado|hemos estado|'
    r'habia estado|venia|veniamos)\s+(?:viendo|mirando|vendo)|'
    r'iba|ibamos|vi|vimos|veia|veiamos|mire|miramos|miraba|quede|quedamos|quedaste|deje|dejamos|dejaste|'
    r'habia quedado|habiamos quedado|habia dejado|habiamos dejado)\b'
    r'(?:\s+(?:viendo|mirando|a medias|la ultima vez|antes|ayer|anoche|hoy|el otro dia))?')

# 11-12: "pon el último anime que estaba viendo" / "lo último" / "mi anime" no son un nombre de serie: es "sigue donde
# quedé". Con seguir (o la frase diciéndolo) no se busca esa palabra: se usa el historial del sitio.
# Criterio (11-12): "pon lo último en Crunchyroll" (sin "estaba viendo") también va al historial: "lo último" suelto
# casi siempre es "lo último que vi"; para estrenos se dice "lo nuevo"/"los estrenos" (eso busca, no usa el historial).
_GENERICOS = {'ultimo', 'ultima', 'lo ultimo', 'la ultima', 'el ultimo', 'ultimo anime', 'ultima serie', 'anime',
              'serie', 'el anime', 'mi anime', 'mi serie', 'el que estaba viendo', 'la que estaba viendo'}
_FRASE_ULTIMO = re.compile(
    r'\b(?:ultimo|ultima|lo ultimo|estaba viendo|estabamos viendo|estoy viendo|estamos viendo|iba viendo|'
    r'seguir viendo|sigue viendo|continuar viendo|continua viendo|donde quede|donde quedamos|donde iba)\b')


def _seguir_generico(nombre, pedido):
    """11-12: nombre vacío o genérico + "seguir/último/estaba viendo" = no buscar esa palabra, ir al historial."""
    if pedido.get('modo') == 'buscar' or normalizar(nombre) not in _GENERICOS:
        return False
    return bool(pedido.get('seguir')) or bool(_FRASE_ULTIMO.search(normalizar(pedido.get('frase') or '')))


def normalizar(t):
    t = str(t or '').replace('+', ' plus ')
    t = unicodedata.normalize('NFKD', t.lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def _num(s):
    s = (s or '').strip()
    if s.isdigit():
        return int(s)
    return _NUMEROS.get(s) or _ORDINALES.get(s)


def _mencion(sitio):
    return re.compile(r'(?:^|\s)(?:(?:en|de|del|por|desde|con|a)\s+)?(?:(?:la |el )?(?:app|aplicacion|pagina|'
                      r'plataforma|sitio) de\s+|el\s+)?' + SITIOS[sitio]['dichos'] + r'\b')


_MENCIONES = {s: _mencion(s) for s in SITIOS}


def _sin_bordes(palabras):
    while palabras and palabras[0] in _RELLENO:
        palabras = palabras[1:]
    while palabras and palabras[-1] in _RELLENO:
        palabras = palabras[:-1]
    return palabras


def entender(texto):
    """Frase -> {'sitio', 'nombre', 'temporada', 'capitulo' (int | 'ultimo' | None), 'modo': 'ver'|'buscar',
 'frase'} o None. Solo si nombra el sitio (crunchyroll/crunchy, netflix, disney, paramount, hbo/max), o "pon el
 anime X" (Crunchyroll), o "sigue viendo X" con X ya vista antes en un sitio. Sin red."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ey|ya|ahora|y|mejor|por favor|porfa|ya po)\s+)*(?:(?:claude|claudio|claudia|claude)'
               r'\s+)?', '', n)
    n = re.sub(r'\s+(?:por favor|porfa|po|porfis)$', '', n).strip()
    if not n or _NO_ES.search(n):
        return None
    sitio, resto = '', n
    for s, rx in _MENCIONES.items():
        m = rx.search(n)
        if m:
            sitio = s
            resto = (n[:m.start()] + ' ' + n[m.end():]).strip()
            break
    anime = False
    if not sitio:
        if re.search(r'\b(?:el|del|un|al|mi) anime\b', n):
            anime = True                                  # "pon el anime X" = Crunchyroll
    resto = re.sub(r'\s+', ' ', resto).strip()
    resto = re.sub(r'\b(?:el |del )?(?:siguiente|proximo) (?:capitulo|episodio)\b', ' ', resto)   # = donde quedó
    resto = re.sub(r'\s+', ' ', resto).strip()
    m = re.match(r'^(?:y |ahora |mejor )?(' + _VERBO + r')\b\s*(.*)$', resto)
    if m:
        verbo, resto = m.group(1), m.group(2).strip()
    elif sitio and re.match(r'^(?:el |la )?(?:capitulo|episodio|temporada|\w+ temporada|\w+ capitulo)\b', resto):
        verbo = 'pon'                                 # "el capítulo 3 de Mashle en Crunchyroll" (sin verbo)
    else:
        return None
    sigue = verbo.startswith(('sigue', 'seguir', 'sigamos', 'continua', 'continuar', 'continuemos', 'quiero seguir',
                              'quiero continuar', 'reanud', 'retom'))
    md = _DONDE_IBA.search(resto)                     # 02-12: "... que estaba viendo" / "donde quedé" = seguir
    if md:
        sigue = True
        resto = re.sub(r'\s+', ' ', _DONDE_IBA.sub(' ', resto)).strip()
    temporada = capitulo = None
    mt = re.search(r'\b(?:(?:de |en )?la |de )?(?:temporada|season|temp)\s+(?:numero\s+)?' + _NUM + r'\b', resto) or \
        re.search(r'\b(?:(?:de |en )?la )?' + _ORD + r' temporada\b', resto)
    if mt:
        temporada = _num(mt.group(1))
        resto = (resto[:mt.start()] + ' ' + resto[mt.end():]).strip()
    mc = re.search(r'\b(?:el |del |en el )?(?:capitulo|cap|episodio|ep|chapter|episode)\s+(?:numero\s+)?' + _NUM +
                   r'\b', resto) or re.search(r'\b(?:el |del )?' + _ORD + r' (?:capitulo|episodio)\b', resto)
    if mc:
        capitulo = _num(mc.group(1))
        resto = (resto[:mc.start()] + ' ' + resto[mc.end():]).strip()
    elif re.search(r'\b(?:el |del )?ultimo (?:capitulo|episodio)\b', resto):
        capitulo = 'ultimo' if not md else None       # "el último capítulo que estaba viendo" = reanudar ese
        resto = re.sub(r'\b(?:el |del )?ultimo (?:capitulo|episodio)\b', ' ', resto)
    else:
        # 11-12: "el último de One Piece" / "la última temporada de One Piece" = su último capítulo (no hay concepto
        # de "temporada última": el capítulo más alto de la serie ya es de la última temporada). Con "que estaba
        # viendo" no es el último publicado: se reanuda donde iba.
        rx_ult = r'\b(?:(?:el|la|lo) )?ultim[oa](?: temporada)?\s+(?:de|del)\b|\b(?:de |en )?(?:la )?ultima temporada\b'
        if re.search(rx_ult, resto):
            capitulo = 'ultimo' if not md else None
            resto = re.sub(rx_ult, ' ', resto)
    if anime:
        resto = re.sub(r'\b(?:el|del|un|al|mi) anime\b', ' ', resto)
    resto = _NAVEGADOR.sub(' ', resto)                # 02-12: "abre en brave hbo": "brave" no es una serie
    nombre = ' '.join(_sin_bordes(re.sub(r'\s+', ' ', resto).strip().split()))
    if nombre in _NO_NOMBRE or nombre.isdigit() or len(nombre.replace(' ', '')) < 2:
        nombre = ''
    # 11-12: sin nombrar el sitio, "pon el último anime que estaba viendo" / "pon lo último que vi" / "sigue mi
    # anime" / "continúa el anime" = el historial de Crunchyroll (ahí ve anime el usuario). Solo si la frase habla de
    # anime (y pide seguir, o "mi anime") o dice "lo que estaba viendo / lo último que vi"; "pon el anime" o
    # "sigue" a secas no entran.
    if not sitio and (not nombre or nombre in _GENERICOS):
        de_anime = anime or bool(re.search(r'\banime\b', n))
        if md or (de_anime and (sigue or re.search(r'\b(?:mi anime|ultimo|ultima)\b', n))):
            return {'sitio': 'crunchyroll', 'nombre': 'ultimo', 'temporada': temporada, 'capitulo': None,
                    'modo': 'ver', 'seguir': True, 'frase': str(texto or '')}
    if anime:
        if not nombre:
            return None
        sitio = 'crunchyroll'
    if not sitio:
        if not (nombre and (sigue or capitulo == 'ultimo')) or nombre in _GENERICOS:   # 11-12: "el último de X"
            return None
        rec = recordado(nombre)                       # "sigue viendo Mashle" sin sitio: solo si ya la vimos
        if rec and rec[1] >= 0.85:
            sitio = rec[0]['sitio']
        else:
            con = serie_conocida(nombre)              # 04-12: "sigue mashe" = Mashle (anime conocido = Crunchyroll)
            if not con:
                return None
            sitio, nombre = 'crunchyroll', con
    if not nombre:
        if not (sigue or capitulo or temporada):
            return None                               # "pon netflix" / "abre crunchyroll": la página, como antes
        ult = ultima(sitio)                           # "pon el capítulo 5 en Crunchyroll": la última serie de ahí
        if not ult:
            return {'sitio': sitio, 'nombre': '', 'temporada': temporada, 'capitulo': capitulo, 'modo': 'ver',
                    'seguir': sigue, 'frase': str(texto or '')}
        nombre = ult.get('dicho') or ult.get('titulo') or ''
    modo = 'buscar' if verbo.startswith('busca') else 'ver'
    return {'sitio': sitio, 'nombre': nombre, 'temporada': temporada, 'capitulo': capitulo, 'modo': modo,
            'seguir': sigue, 'frase': str(texto or '')}


# ----------------------------------------------------------------------------------------------------------------
# lo que ya se vio (memoria\streaming_series.json): "sigue viendo Mashle" sin decir el sitio, y atajo a la serie
def _cargar():
    import json
    try:
        with open(RUTA_MEMORIA, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def recordar(sitio, dicho, cand):
    try:
        import archivo_seguro
        with _LOCK:
            d = _cargar()
            series = d.get('series') if isinstance(d.get('series'), list) else []
            clave = (sitio, normalizar(cand.get('titulo') or dicho))
            series = [s for s in series if (s.get('sitio'), normalizar(s.get('titulo') or s.get('dicho'))) != clave]
            series.insert(0, {'sitio': sitio, 'dicho': dicho, 'titulo': cand.get('titulo') or dicho,
                              'serie': cand.get('serie') or '', 't': int(time.time())})
            d['series'] = series[:60]
            os.makedirs(os.path.dirname(RUTA_MEMORIA), exist_ok=True)
            archivo_seguro.escribir_json(RUTA_MEMORIA, d, indent=1)
    except Exception:
        pass


def recordado(dicho, sitio=None):
    """(serie guardada, puntaje) que mejor calza con lo dicho (en ese sitio si se da), o None."""
    mejor = None
    for s in _cargar().get('series') or []:
        if sitio and s.get('sitio') != sitio:
            continue
        p = max(puntaje(dicho, s.get('titulo') or ''), puntaje(dicho, s.get('dicho') or ''))
        if not mejor or p > mejor[1]:
            mejor = (s, p)
    return mejor


def recordado_claro(dicho, sitio):
    """02-12: la serie ya vista en ese sitio que calza con lo dicho aunque esté mal escrito ("mashe" ~ Mashle), solo
 si calza bien (>= 0.97, o >= 0.86) y ninguna otra serie recordada de ahí le hace sombra (margen 0.06). Serie o None."""
    pts = []
    for s in _cargar().get('series') or []:
        if s.get('sitio') != sitio:
            continue
        pts.append((max(puntaje(dicho, s.get('titulo') or ''), puntaje(dicho, s.get('dicho') or '')), s))
    if not pts:
        return None
    pts.sort(key=lambda x: -x[0])
    p1, s1 = pts[0]
    if p1 >= 0.97:                                    # lo mismo que dijo (o el nombre principal exacto)
        return s1
    otros = [p for p, s in pts[1:] if normalizar(s.get('titulo')) != normalizar(s1.get('titulo'))]
    if p1 >= 0.86 and (not otros or p1 - otros[0] >= 0.06):
        return s1
    return None


# 04-12: series conocidas para nombres aproximados ("sigue mashe" = Mashle) aunque nunca se hayan pedido por voz:
# las recordadas + los animes del juego de openings (juegos_anime._OPS, títulos y alias, leídos sin importarlo) +
# esta lista corta. Solo calza si gana CLARO (sin confundir "Oshi no Ko" con otra).
CONOCIDAS_EXTRA = ['Mashle', 'Mashle: Magic and Muscles', 'One Piece', 'Solo Leveling', 'Dr. Stone', 'Blue Lock',
                   'Kaiju No. 8', 'Sakamoto Days', 'Re:Zero', 'Claude', 'Hunter x Hunter', 'Naruto', 'Boruto',
                   'Dragon Ball', 'Demon Slayer', 'Kimetsu no Yaiba', 'My Hero Academia', 'Boku no Hero Academia',
                   'Jujutsu Kaisen', 'Chainsaw Man', 'Spy x Family', 'Frieren', 'Dandadan', 'Black Clover']
_CONOCIDAS = {}


def _conocidas_fijas():
    """[(titulo, [alias...])] de juegos_anime._OPS (ast, sin importar juegos_anime) + CONOCIDAS_EXTRA. En caché."""
    if 'fijas' in _CONOCIDAS:
        return _CONOCIDAS['fijas']
    out = {}
    try:
        import ast
        with open(os.path.join(BASE, 'juegos_anime.py'), encoding='utf-8') as f:
            arbol = ast.parse(f.read())
        for nodo in arbol.body:
            if isinstance(nodo, ast.Assign) and any(getattr(t, 'id', '') == '_OPS' for t in nodo.targets):
                for x in ast.literal_eval(nodo.value):
                    out.setdefault(x[1], set()).update(a for a in str(x[2]).split('|') if a)
                break
    except Exception:
        pass
    for t in CONOCIDAS_EXTRA:
        out.setdefault(t, set())
    _CONOCIDAS['fijas'] = [(t, sorted(a)) for t, a in out.items()]
    return _CONOCIDAS['fijas']


def serie_conocida(dicho):
    """04-12: título de la serie conocida que calza CLARO con lo dicho ("mashe" -> "Mashle"), o None. Alias exacto
 (>= 4 letras) gana; si no, puntaje >= 0.86 y 0.06 sobre la siguiente serie distinta. Lo dicho debe tener >= 4
 letras (nada de "eso", "la", "un")."""
    n = normalizar(dicho)
    if len(n.replace(' ', '')) < 4 or n in _NO_NOMBRE:
        return None
    series = [(s.get('titulo') or s.get('dicho'), [s.get('dicho') or '']) for s in _cargar().get('series') or []
              if isinstance(s, dict) and (s.get('titulo') or s.get('dicho'))]
    series += _conocidas_fijas()
    for titulo, alias in series:                     # el título exacto ("naruto" = Naruto, no Naruto Shippuden)
        if normalizar(titulo) == n or normalizar(nombre_hablable(titulo)) == n:
            return nombre_hablable(titulo) or titulo
    for titulo, alias in series:                     # luego un alias exacto ("titanes", "jjk" no: < 4 letras)
        if any(a and len(normalizar(a).replace(' ', '')) >= 4 and normalizar(a) == n for a in alias):
            return nombre_hablable(titulo) or titulo
    pts = {}
    for titulo, alias in series:
        nt = normalizar(nombre_hablable(titulo) or titulo)
        p = 0
        for a in [titulo] + [x for x in alias if len(normalizar(x)) >= 4]:
            ta = normalizar(a).split()
            if all(t in ta for t in n.split()) and len(n) < 0.6 * len(normalizar(a)):
                continue                             # "solo" no es "Solo Leveling": palabra suelta del título
            p = max(p, puntaje(n, a))
        if p > pts.get(nt, (0, ''))[0]:
            pts[nt] = (p, nombre_hablable(titulo) or titulo)
    if not pts:
        return None
    orden = sorted(pts.values(), key=lambda x: -x[0])
    p1, t1 = orden[0]
    p2 = orden[1][0] if len(orden) > 1 else 0
    if p1 >= 0.86 and p1 - p2 >= 0.06:
        return t1
    return None


def ultima(sitio):
    for s in _cargar().get('series') or []:
        if s.get('sitio') == sitio:
            return s
    return None


# ----------------------------------------------------------------------------------------------------------------
# comparar títulos
def puntaje(dicho, titulo):
    """0..1: qué tanto calza lo dicho con el título de la serie (Whisper escribe mal algunos nombres)."""
    a, b = normalizar(dicho), normalizar(titulo)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ta, tb = a.split(), b.split()
    p = SequenceMatcher(None, a, b).ratio()
    principal = normalizar(re.split(r'[:\-–(|]', str(titulo or ''))[0])
    if principal:
        if a == principal:
            p = max(p, 0.97)
        p = max(p, SequenceMatcher(None, a, principal).ratio() * 0.97)
    if all(t in tb for t in ta):
        p = max(p, 0.85 + 0.12 * len(a) / max(len(b), 1))
    if b.startswith(a + ' '):
        p = max(p, 0.88 + 0.1 * len(a) / max(len(b), 1))
    if ta and all(max(SequenceMatcher(None, t, u).ratio() for u in tb) >= 0.8 for t in ta):
        p = max(p, 0.78 + 0.1 * len(a) / max(len(b), 1))
    return round(min(p, 1.0), 4)


def _limpia_titulo(t):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    t = re.sub(r'^(?:reproducir|play|ver|watch)\s+', '', t, flags=re.I)
    t = re.sub(r'\s*[-|·]\s*(?:temporada|season)\s+\d+.*$', '', t, flags=re.I)
    return t[:150]


_SOLO_BOTON = re.compile(r'^(?:reproducir|play|ver|watch|continuar|comenzar|reanudar|mas info|more info|'
                         r'agregar a .*|add to .*|\d+ ?(?:min|m|h)?)$')


def candidatos(lec):
    """Tarjetas de resultados leídas -> [{'titulo', 'serie', 'ver', 'i'}] (serie/ver = direcciones del sitio)."""
    tarjetas = {}
    orden = []
    for e in (lec or {}).get('enlaces') or []:
        k = e.get('tarjeta') or e.get('href')
        if k not in tarjetas:
            tarjetas[k] = {'titulo': '', 'serie': '', 'ver': '', 'i': len(orden), 'textos': []}
            orden.append(k)
        c = tarjetas[k]
        if e.get('tipo') == 'serie' and not c['serie']:
            c['serie'] = e.get('href') or ''
        if e.get('tipo') == 'ver' and not c['ver']:
            c['ver'] = e.get('href') or ''
        for x in (e.get('titulo'), e.get('etiqueta') if e.get('tipo') == 'serie' else '', e.get('alt'),
                  e.get('texto') if e.get('tipo') == 'serie' else '', e.get('etiqueta')):
            x = _limpia_titulo(x)
            if x and x not in c['textos'] and not _SOLO_BOTON.match(normalizar(x)):
                c['textos'].append(x)
    salida = []
    for k in orden:
        c = tarjetas[k]
        if not c['textos']:
            continue
        c['titulo'] = c['textos'][0]
        salida.append(c)
    con_serie = [c for c in salida if c['serie']]
    return con_serie if con_serie else [c for c in salida if c['ver']]


def elegir(cands, dicho):
    """(elegido, [opciones si hay duda]) o (None, []). Duda = dos títulos distintos casi igual de buenos."""
    if not cands:
        return None, []
    pt = []
    for c in cands:
        p = max(puntaje(dicho, t) for t in c.get('textos') or [c['titulo']])
        p += 0.02 * max(0.0, 1 - c.get('i', 0) / 10.0)           # el sitio ya los ordena por relevancia
        pt.append((p, c))
    pt.sort(key=lambda x: -x[0])
    p1, c1 = pt[0]
    if p1 < 0.62:
        return None, []
    if any(normalizar(t) == normalizar(dicho) for t in c1.get('textos') or [c1['titulo']]):
        return c1, []                                           # el título exacto gana siempre
    for p2, c2 in pt[1:4]:
        if normalizar(c2['titulo']) == normalizar(c1['titulo']):
            continue
        if p2 >= 0.75 and p1 - p2 < 0.04:
            return None, [c1, c2]
        break
    return c1, []


# ----------------------------------------------------------------------------------------------------------------
# episodios
_EP_TS = re.compile(r'\b(?:t|s|temporada|season)\s*(\d{1,2})\s*[:\-·,.]?\s*(?:e|ep|episodio|episode|capitulo|cap)\.?'
                    r'\s*(\d{1,4})\b(?:\s*[-–:·]\s*(.+))?', re.I)
_EP_E = re.compile(r'(?:^|\s)(?:e|ep|episodio|episode|capitulo|cap)\.?\s*(\d{1,4})\b(?:\s*[-–:·]\s*(.+))?', re.I)


def episodio_de(texto):
    """'T1 E3 - Nombre' / 'E3 - Nombre' / 'Episodio 3' -> (temporada|None, episodio, nombre) o None."""
    t = re.sub(r'\s+', ' ', str(texto or '')).strip()
    tn = unicodedata.normalize('NFKD', t)
    tn = ''.join(c for c in tn if unicodedata.category(c) != 'Mn')
    m = _EP_TS.search(tn)
    if m:
        return int(m.group(1)), int(m.group(2)), _nombre_ep(t, m.group(3))
    m = _EP_E.search(tn)
    if m:
        return None, int(m.group(1)), _nombre_ep(t, m.group(2))
    return None


def _nombre_ep(original, nombre):
    nombre = re.sub(r'\s+', ' ', str(nombre or '')).strip(' -–:·')
    nombre = re.sub(r'\s*(?:\d{1,3}\s*(?:min|m)\b.*|\d{1,2}:\d{2}.*)$', '', nombre)   # "24 min" / "23:40"
    return nombre[:120]


def _num_temporada(texto):
    m = re.search(r'(?:temporada|season|\bt|\bs)\s*(\d{1,2})\b', normalizar(texto))
    return int(m.group(1)) if m else None


def temporada_actual(lec):
    for b in (lec or {}).get('botones') or []:
        if b.get('tipo') == 'temporada' and (b.get('expandido') in ('true', 'false') or b.get('seleccionado') == 'true'):
            k = _num_temporada(b.get('texto') or b.get('etiqueta'))
            if k:
                return k
    return None


def episodios(lec):
    """[{'t', 'e', 'nombre', 'href'}] de los enlaces de reproducir de la página (sin repetir)."""
    vistos, eps = set(), []
    actual = temporada_actual(lec)
    for x in (lec or {}).get('enlaces') or []:
        if x.get('tipo') != 'ver' or x.get('href') in vistos:
            continue
        ep = None
        for t in (x.get('texto'), x.get('etiqueta'), x.get('titulo'), x.get('tarjeta_texto')):
            ep = episodio_de(t)
            if ep:
                break
        if not ep:
            continue
        vistos.add(x.get('href'))
        eps.append({'t': ep[0] if ep[0] is not None else actual, 'e': ep[1], 'nombre': ep[2], 'href': x['href']})
    return eps


def buscar_episodio(lec, temporada=None, capitulo=None):
    eps = episodios(lec)
    if temporada:
        de_temp = [e for e in eps if e['t'] == temporada or (e['t'] is None and temporada == 1)]
    else:
        de_temp = eps
    if not de_temp:
        return None
    if capitulo == 'ultimo':
        return max(de_temp, key=lambda e: e['e'])
    if capitulo is None:
        return min(de_temp, key=lambda e: e['e'])
    for e in de_temp:
        if e['e'] == capitulo:
            return e
    orden = sorted(de_temp, key=lambda e: e['e'])          # temporada 2 numerada 13, 14...: "el capítulo 1" = 1.º
    if temporada and 1 <= capitulo <= len(orden) and orden[0]['e'] > 1:
        return orden[capitulo - 1]
    return None


_CTA = re.compile(r'^(continuar|seguir viendo|reanudar|comenzar|empezar|reproducir|ver ahora|ver t ?\d|ver (el |la )?'
                  r'(episodio|capitulo|temporada|pelicula|desde)|ver$|play|resume|continue|start|watch)')
_SIGUE_BOTON = re.compile(r'^(?:continuar|seguir viendo|reanudar|resume|continue)\b')


def boton_play(lec, ruta_ver):
    """El botón principal de reproducir (Continuar / Comenzar a ver / Reproducir), o None. 02-12: si hay uno de
 "Continuar / Seguir viendo / Reanudar" gana a los demás (es el que deja donde quedó)."""
    botones = list((lec or {}).get('botones') or [])
    sigue = [b for b in botones if _SIGUE_BOTON.match(normalizar(b.get('texto') or b.get('etiqueta')))]
    for b in sigue + [b for b in botones if b not in sigue]:
        if b.get('tipo') != 'play':
            continue
        t = normalizar(b.get('texto') or b.get('etiqueta'))
        if not _CTA.search(t) and not _CTA.search(normalizar(b.get('etiqueta'))):
            continue
        href = b.get('href') or ''
        if href == 'otro_sitio':
            continue
        if href and not re.search(ruta_ver, urlparse(href).path or ''):
            continue
        return b
    return None


def nombre_hablable(titulo, dicho=''):
    t = re.sub(r'\s+', ' ', str(titulo or '')).strip()
    partes = re.split(r'\s*[:|]\s*|\s+[-–]\s+', t)
    if len(partes) > 1 and len(partes[0]) >= 4:
        t = partes[0]                                  # "Mashle: Magic and Muscles" -> "Mashle"
    elif len(t) > 60:
        t = t[:60].rsplit(' ', 1)[0]
    if t.isupper() and len(t) > 3:
        t = t.title()
    return t[:70]


# ----------------------------------------------------------------------------------------------------------------
# con la extensión
class _Sesion:
    """Una orden: la pestaña del sitio y las funciones (las pruebas cambian pedir/dormir/abrir)."""

    def __init__(self, sitio, pedir_fn=None, dormir=None, abrir=None, reloj=None):
        self.sitio = sitio
        self.s = SITIOS[sitio]
        self.cfg = {k: self.s.get(k, '') for k in CFG_EXT}
        self.tab = None
        self.url = ''
        self.dormir = dormir or time.sleep
        self.reloj = reloj or time.time
        self._pedir = pedir_fn
        self._abrir = abrir

    def ext(self, modo, **kw):
        if self._pedir is not None:
            return self._pedir(modo, self.sitio, cfg=self.cfg, tab=self.tab, **kw)
        import brave_ext
        return brave_ext.streaming(modo, self.sitio, cfg=self.cfg, tab=self.tab, **kw)

    def ir(self, url):
        r = self.ext('ir', url=url)
        if r.get('ok') and r.get('tab') is not None:
            self.tab = r['tab']
            self.url = url
        return r

    def leer(self, listo, espera=12.0, ruta=None):
        """Lee la pestaña hasta que listo(lectura) sea verdad (o pida perfil/login), o se acabe el tiempo."""
        t0, ultima_l = self.reloj(), None
        while True:
            lec = self.ext('leer')
            if lec.get('ok'):
                ultima_l = lec
                ruta_ok = not ruta or re.search(ruta, urlparse(lec.get('url') or '').path or '')
                if lec.get('login') or lec.get('perfil_gate'):
                    return lec
                if ruta_ok and listo(lec):
                    return lec
            elif lec.get('error') in ('otro_sitio', 'sin_pestana', 'prohibido', 'accion_desconocida', 'no_conectado',
                                      'apagado', 'sitio'):
                return lec
            if self.reloj() - t0 >= espera:
                return ultima_l or lec
            self.dormir(0.7)

    def apretar(self, b, tipo, lec, unico=False):
        return self.ext('apretar', ref=b.get('ref', ''), tipo=tipo, texto=b.get('texto') or b.get('nombre') or '',
                        unico=unico, url_actual=(lec or {}).get('url') or self.url)

    def abrir_sin_extension(self, url):
        try:
            if self._abrir is not None:
                self._abrir(url)
            else:
                import pc
                pc._abrir_web(url)
            return True
        except Exception:
            return False


def _error_ext(ses, r, url_busqueda, nombre):
    """Frase para un error de la extensión; con plan B (abrir la búsqueda sin extensión) si no responde."""
    err = r.get('error')
    sitio = ses.s['nombre']
    if err == 'prohibido':
        return 'Eso no lo hago por seguridad: %s.' % (r.get('motivo') or 'no es para ver series')
    if err in ('accion_desconocida', 'no_conectado', 'apagado', 'sin_respuesta'):
        abierto = ses.abrir_sin_extension(url_busqueda)
        extra = ' (falta recargar la extensión de Claude en Brave)' if err == 'accion_desconocida' else \
            ' porque la extensión de Claude en Brave no responde'
        if abierto:
            return 'Te dejé la búsqueda de %s abierta en %s; elige tú%s.' % (nombre, sitio, extra)
        return 'No pude abrir %s%s.' % (sitio, extra)
    if err == 'otro_sitio':
        return '%s me mandó a otra página; revisa tú si la sesión está bien.' % sitio
    return 'No pude poner eso en %s.' % sitio


def _perfil_o_login(ses, lec, url_volver):
    """None si se pudo seguir (o no hacía falta); si no, la frase para el usuario."""
    sitio = ses.s['nombre']
    if lec.get('login') or lec.get('cuenta'):
        return 'Para eso tienes que tener la sesión iniciada en %s; eso lo haces tú.' % sitio
    if not lec.get('perfil_gate'):
        return None
    perfiles = lec.get('perfiles') or []
    libres = [p for p in perfiles if not p.get('bloqueado')]
    if len(perfiles) == 1 and len(libres) == 1:
        r = ses.apretar(libres[0], 'perfil', lec, unico=True)
        if r.get('ok'):
            ses.dormir(2.0)
            r2 = ses.ir(url_volver)
            if r2.get('ok'):
                return None
    return '%s pregunta quién está viendo: elige tu perfil y me lo vuelves a pedir.' % sitio


def pedir(pedido, pedir_fn=None, dormir=None, abrir=None, reloj=None):
    """Orden 'streaming' (pc.ejecutar): hace todo y devuelve la frase corta para decir."""
    sitio = pedido.get('sitio')
    if sitio not in SITIOS:
        return 'No conozco ese sitio.'
    ses = _Sesion(sitio, pedir_fn, dormir, abrir, reloj)
    nombre = (pedido.get('nombre') or '').strip()
    if _seguir_generico(nombre, pedido):
        # 11-12: "pon el último anime que estaba viendo en Crunchyroll" NO busca "ultimo": su historial, lo más
        # reciente (el primer anime de "Seguir viendo"), y si no se puede leer, deja el historial abierto y lo dice.
        pedido = dict(pedido, nombre='')
        nombre = ''
        if ses.s.get('historial'):
            frase = _desde_historial(pedido, ses, '')
            if frase:
                return frase
            url = ses.s['historial']
            if ses.url != url:
                if not ses.ir(url).get('ok'):
                    ses.abrir_sin_extension(url)       # el que llama ya no busca "ultimo"
            return 'No pude leer tu historial de %s; te dejé el historial abierto.' % ses.s['nombre']
    if not nombre:
        if pedido.get('seguir') and ses.s.get('historial'):    # 02-12: "sigue viendo en Crunchyroll" (nada recordado)
            frase = _desde_historial(pedido, ses, '')
            if frase:
                return frase
        r = ses.ir(ses.s['inicio'])
        if not r.get('ok'):
            return _error_ext(ses, r, ses.s['inicio'], ses.s['nombre'])
        return 'Te abrí %s; ¿qué serie pongo?' % ses.s['nombre']
    url_busqueda = ses.s['buscar'].format(q=quote(nombre))
    olvidar_pregunta()
    # atajo: una serie que ya vimos en este sitio (su página directa, sin buscar); 02-12: aunque venga mal escrita
    # ("mashe" ~ Mashle) si calza claro y ninguna otra recordada se le parece
    rec = recordado_claro(nombre, sitio) if pedido.get('modo') != 'buscar' else None
    if rec and rec.get('serie') and sitio_ok(sitio, rec['serie']):
        cand = {'titulo': rec.get('titulo') or nombre, 'serie': rec['serie'], 'ver': '', 'textos': []}
        frase = continuar(pedido, cand, ses, url_busqueda)
        if frase:
            return frase
    if sitio == 'crunchyroll' and not rec and pedido.get('modo') != 'buscar':
        con = serie_conocida(nombre)                 # 04-12: "mashe" -> busca "Mashle" (anime conocido, calce claro)
        if con and normalizar(con) != normalizar(nombre):
            nombre = con
            url_busqueda = ses.s['buscar'].format(q=quote(normalizar(con)))
    r = ses.ir(url_busqueda)
    if not r.get('ok'):
        return _error_ext(ses, r, url_busqueda, nombre)
    lec = ses.leer(lambda l: bool(candidatos(l)), espera=12.0, ruta=r'search')
    if not lec.get('ok'):
        return _error_ext(ses, lec, url_busqueda, nombre)
    no = _perfil_o_login(ses, lec, url_busqueda)
    if no:
        return no
    if lec.get('perfil_gate'):                                # entró con el único perfil: leer otra vez
        lec = ses.leer(lambda l: bool(candidatos(l)), espera=12.0, ruta=r'search')
        if lec.get('perfil_gate') or lec.get('login'):
            return 'No pude pasar la pantalla de perfiles de %s; elige tú.' % ses.s['nombre']
    cands = candidatos(lec)
    if not cands:
        return 'No logré leer los resultados de %s; te dejé la búsqueda de %s abierta, elige tú.' % (
            ses.s['nombre'], nombre)
    if pedido.get('modo') == 'buscar':
        return 'Te dejé la búsqueda de %s en %s.' % (nombre, ses.s['nombre'])
    elegido, dudas = elegir(cands, nombre)
    if dudas:
        PREGUNTA.clear()
        PREGUNTA.update(pedido=dict(pedido), opciones=dudas, tab=ses.tab, t=time.time())
        a, b = nombre_hablable(dudas[0]['titulo']), nombre_hablable(dudas[1]['titulo'])
        if normalizar(a) == normalizar(b):
            a, b = dudas[0]['titulo'], dudas[1]['titulo']       # "Stranger Things" / "Stranger Things: Spotlight"
        return '¿Era %s o %s?' % (a, b)
    if not elegido and ses.s.get('historial'):
        # 02-12: no calzó con la búsqueda ("mashe"): antes de rendirse, lo que ya vio en el sitio (su historial)
        frase = _desde_historial(pedido, ses, nombre)
        if frase:
            return frase
        ses.ir(url_busqueda)                                  # vuelve a dejar la búsqueda (lo que dice la frase)
    if not elegido:
        return 'No encontré %s en %s; te dejé la búsqueda abierta, elige tú.' % (nombre, ses.s['nombre'])
    return continuar(pedido, elegido, ses, url_busqueda) or \
        'Te dejé %s abierta en %s; dale play tú.' % (nombre_hablable(elegido['titulo']), ses.s['nombre'])


def _desde_historial(pedido, ses, nombre):
    """02-12: la serie desde el historial del sitio (Crunchyroll /history: lo que el usuario ya vio). Con nombre, la
 que mejor calce (>= 0.7, títulos mal escritos); sin nombre, la más reciente. Va a la PÁGINA de la serie para que
 su botón "Continuar viendo" la deje donde quedó. Frase, o None si no se pudo (el que llama sigue con su plan)."""
    url = ses.s.get('historial')
    if not url:
        return None
    r = ses.ir(url)
    if not r.get('ok'):
        return None
    ruta = re.escape(urlparse(url).path.rstrip('/').rsplit('/', 1)[-1])
    lec = ses.leer(lambda l: bool(candidatos(l)), espera=10.0, ruta=ruta)
    if not lec.get('ok') or lec.get('perfil_gate') or lec.get('login'):
        return None
    cands = candidatos(lec)
    if not cands:
        return None
    if nombre:
        p, c = max(((max(puntaje(nombre, t) for t in c.get('textos') or [c['titulo']]), c) for c in cands),
                   key=lambda x: x[0])
        if p < 0.7:
            return None
        titulo = max(c.get('textos') or [c['titulo']], key=lambda t: puntaje(nombre, t))
    else:
        c = min(cands, key=lambda x: x.get('i', 0))           # lo más reciente (arriba)
        titulo = next((t for t in c.get('textos') or [] if not episodio_de(t)), c['titulo'])
    cand = {'titulo': titulo, 'serie': c.get('serie') or '', 'ver': '' if c.get('serie') else c.get('ver') or '',
            'textos': c.get('textos') or []}
    return continuar(dict(pedido, nombre=nombre or titulo), cand, ses)


def sitio_ok(sitio, url):
    try:
        p = urlparse(url)
    except ValueError:
        return False
    h = (p.hostname or '').lower()
    h = h[4:] if h.startswith('www.') else h
    return p.scheme == 'https' and any(h == d or h.endswith('.' + d) for d in SITIOS[sitio]['dominios'])


def _frase_puesta(ses, titulo, lec_ver=None, ep=None):
    """'Poniendo Mashle, capítulo 1: Nombre.' (con lo que se pudo leer del episodio)."""
    nombre_ep, num = '', None
    if ep:
        num, nombre_ep = ep.get('e'), ep.get('nombre') or ''
    if lec_ver and lec_ver.get('ok'):
        for t in (lec_ver.get('cabeceras') or []) + [lec_ver.get('titulo') or '']:
            x = episodio_de(t)
            if x:
                num = x[1]
                nombre_ep = x[2] or nombre_ep
                break
    frase = 'Poniendo %s' % nombre_hablable(titulo)
    if num:
        frase += ', capítulo %d' % num
        if nombre_ep and normalizar(nombre_ep) != normalizar(titulo):
            frase += ': %s' % nombre_ep.rstrip('.')
    return frase + '.'


def _poner(ses, href, titulo, ep=None):
    r = ses.ir(href)
    if not r.get('ok'):
        return None
    try:
        import pc
        pc.marcar_abierto(href)                               # "ponlo en pantalla completa" = este video
    except Exception:
        pass
    try:
        import streaming_video
        streaming_video.marcar(ses.tab, ses.sitio)            # 02-12: "sigue" / "salta el opening" = esta pestaña
    except Exception:
        pass
    lec = ses.leer(lambda l: bool(l.get('cabeceras')) or bool(episodio_de(l.get('titulo'))), espera=6.0,
                   ruta=ses.s['ver'])
    return _frase_puesta(ses, titulo, lec, ep)


def continuar(pedido, cand, ses, url_busqueda=''):
    """Con la serie elegida: al episodio (continuar viendo, o el capítulo/temporada pedido). Frase o None."""
    recordar(ses.sitio, pedido.get('nombre') or cand['titulo'], cand)
    temporada, capitulo = pedido.get('temporada'), pedido.get('capitulo')
    titulo = cand['titulo']
    if not temporada and not capitulo and cand.get('ver'):
        return _poner(ses, cand['ver'], titulo)               # el ▶ de la tarjeta: retoma donde quedó
    serie = cand.get('serie')
    if not serie and cand.get('ver') and ses.s.get('serie_desde_ver'):
        rx, plantilla = ses.s['serie_desde_ver']
        m = re.search(rx, urlparse(cand['ver']).path or '')
        if m:
            serie = plantilla.format(*m.groups())
    if not serie:
        if cand.get('ver'):
            frase = _poner(ses, cand['ver'], titulo)
            if frase and (temporada or capitulo):
                return frase[:-1] + ' (en %s solo sé seguir donde quedaste).' % ses.s['nombre']
            return frase
        return None
    r = ses.ir(serie)
    if not r.get('ok'):
        return None
    ruta_serie = ses.s['serie']
    lec = ses.leer(lambda l: bool(boton_play(l, ses.s['ver'])) or bool(episodios(l)), espera=10.0, ruta=ruta_serie)
    if not lec.get('ok'):
        return None
    no = _perfil_o_login(ses, lec, serie)
    if no:
        return no
    if lec.get('perfil_gate'):                                # entró con el único perfil: leer otra vez
        lec = ses.leer(lambda l: bool(boton_play(l, ses.s['ver'])) or bool(episodios(l)), espera=10.0,
                       ruta=ruta_serie)
    hablado = nombre_hablable(titulo)
    if temporada or capitulo:
        ep = buscar_episodio(lec, temporada, capitulo)
        if not ep and temporada and temporada_actual(lec) != temporada:
            lec = _cambiar_temporada(ses, lec, temporada, ruta_serie) or lec
            ep = buscar_episodio(lec, temporada, capitulo)
        if ep:
            return _poner(ses, ep['href'], titulo, ep)
        que = ('el capítulo %s' % capitulo if capitulo and capitulo != 'ultimo' else
               'el último capítulo' if capitulo == 'ultimo' else 'la temporada %s' % temporada)
        if temporada and capitulo and capitulo != 'ultimo':
            que = 'el capítulo %s de la temporada %s' % (capitulo, temporada)
        return 'Te dejé %s abierta en %s, pero no encontré %s; elígelo tú.' % (hablado, ses.s['nombre'], que)
    b = boton_play(lec, ses.s['ver'])
    if b and b.get('href'):
        return _poner(ses, b['href'], titulo, _ep_boton(b))
    if b:
        r = ses.apretar(b, 'play', lec)
        if r.get('ok'):
            return _frase_puesta(ses, titulo, None, _ep_boton(b))
    eps = episodios(lec)
    if eps:
        primero = min(eps, key=lambda e: ((e['t'] or 1), e['e']))
        return _poner(ses, primero['href'], titulo, primero)
    return 'Te dejé %s abierta en %s; dale play tú.' % (hablado, ses.s['nombre'])


def _ep_boton(b):
    x = episodio_de(b.get('texto') or b.get('etiqueta'))
    return {'t': x[0], 'e': x[1], 'nombre': x[2]} if x else None


def _cambiar_temporada(ses, lec, temporada, ruta_serie):
    """Aprieta la temporada pedida (abre el menú si hace falta, máx. 2 clics). Devuelve la lectura nueva o None."""
    for _ in range(2):
        temps = [b for b in lec.get('botones') or [] if b.get('tipo') == 'temporada']
        opcion = next((b for b in temps if _num_temporada(b.get('texto') or b.get('etiqueta')) == temporada
                       and b.get('expandido') not in ('true', 'false')), None)
        menu = next((b for b in temps if b.get('expandido') in ('true', 'false')), None)
        if menu is None and opcion is None and len(temps) == 1:
            menu = dict(temps[0], expandido='false')            # un solo selector sin aria-expanded: es el menú
        if opcion is None and menu is not None and _num_temporada(menu.get('texto')) == temporada:
            return lec
        objetivo = opcion or (menu if menu is not None and menu.get('expandido') != 'true' else None)
        if objetivo is None:
            return None
        r = ses.apretar(objetivo, 'temporada', lec)
        if not r.get('ok'):
            return None
        ses.dormir(1.2)
        lec = ses.leer(lambda l: True, espera=4.0, ruta=ruta_serie)
        if not lec.get('ok'):
            return None
        if opcion is not None:
            return lec
    return lec


# ----------------------------------------------------------------------------------------------------------------
# "¿Era X o Y?"
def hay_pregunta():
    return bool(PREGUNTA) and time.time() - PREGUNTA.get('t', 0) <= PREGUNTA_SEGUNDOS


def olvidar_pregunta():
    PREGUNTA.clear()


def opcion_elegida(texto):
    """Índice de la opción que eligió (0/1), -1 si dijo que ninguna, o None si dijo otra cosa."""
    if not hay_pregunta():
        return None
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:claude|ya|ehh?|mm+|oye)\s+)+', '', n).strip()
    ops = PREGUNTA.get('opciones') or []
    if re.fullmatch(r'(?:no|nop|ninguna|ninguno|ni una|ni uno|ninguna de esas|ninguna de las dos|ninguno de los dos|'
                    r'cancela|dejalo|olvidalo|nada)(?: (?:claude|po|gracias))?', n):
        return -1
    if re.fullmatch(r'(?:la |el )?(?:primera|primero|1|uno|una|de arriba|la de arriba|la primera opcion)(?: po)?', n):
        return 0
    if re.fullmatch(r'(?:la |el )?(?:segunda|segundo|2|dos|otra|otro|la otra|el otro|la de abajo)(?: po)?', n):
        return 1 if len(ops) > 1 else None
    if re.fullmatch(r'(?:si|sip|ya|dale|esa|ese|esa misma|ok|okey|correcto|exacto)(?: po| claude)?', n):
        return 0
    n2 = re.sub(r'^(?:la de |el de |era |es |la |el |esa de |pon )+', '', n).strip()
    if not n2 or len(n2.split()) > 10:
        return None
    propios = [set(normalizar(o['titulo']).split()) for o in ops]       # "la Z" / "Super": la palabra que las distingue
    calzan = [k for k, ts in enumerate(propios) if set(n2.split()) <= ts]
    if len(calzan) == 1:
        return calzan[0]
    if len(n2) < 2:
        return None
    pts = [max(puntaje(n2, t) for t in (o.get('textos') or [o['titulo']])) for o in ops]
    if not pts:
        return None
    i = max(range(len(pts)), key=lambda k: pts[k])
    if pts[i] >= 0.6 and all(pts[i] - p >= 0.03 for k, p in enumerate(pts) if k != i):
        return i
    return None


def responder(texto, pedir_fn=None, dormir=None, abrir=None, reloj=None):
    """La respuesta a "¿Era X o Y?" -> frase, o None si no era una respuesta (pedido nuevo)."""
    i = opcion_elegida(texto)
    if i is None:
        return None
    p = dict(PREGUNTA)
    olvidar_pregunta()
    if i < 0:
        return 'Ya, te dejé la búsqueda abierta para que elijas tú.'
    pedido = p.get('pedido') or {}
    ses = _Sesion(pedido.get('sitio'), pedir_fn, dormir, abrir, reloj)
    ses.tab = p.get('tab')
    cand = p['opciones'][i]
    return continuar(pedido, cand, ses) or \
        'Te dejé %s abierta en %s; dale play tú.' % (nombre_hablable(cand['titulo']), ses.s['nombre'])
