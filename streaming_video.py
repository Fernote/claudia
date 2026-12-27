"""Controlar por voz el video que suena en los sitios de streaming (02-12-2026): "Claude, pausa", "sigue", "salta el
opening", "adelanta 30 segundos", "ve al minuto 12", "siguiente capítulo", "pantalla completa", "sube el volumen del
video", "pon subtítulos en español".

Sitios: Crunchyroll, Netflix, Disney+, Paramount+ y Max (los mismos de streaming.py). YouTube y Kick siguen con lo de
siempre (pc.py: sesión multimedia de Windows + acciones video_ir / video_completa de la extensión).

Cómo: acción 'video_control' de la extensión de Brave (brave_ext.video_control -> brave_claude\\background.js). Actúa
sobre el <video> de la pestaña de esos sitios (también dentro del reproductor en un iframe, como Crunchyroll): pausa,
play, mover, ir, volumen (Netflix por su propio reproductor: cambiar el tiempo a la mala lo rompe), pantalla completa
(ventana de Brave a pantalla completa + el reproductor estirado, con subtítulos) y clics SOLO en "Saltar intro" /
"Siguiente episodio" (lista blanca de textos). Nada de login, cobros ni datos; sin teclas ni mouse.

Prioridad = lo que está sonando: si no hay un video de esos sitios sonando (o en primer plano, según la orden), la
frase sigue a lo de antes (YouTube, música...). Pruebas: pruebas\\prueba_streaming_video.py y
node pruebas\\brave\\prueba_video_control_ext.js (DOM falso, nada real).
"""
import re
import time
import unicodedata

INTRO_SEGUNDOS = 85                 # sin botón "Saltar intro": adelanta lo que dura un opening de anime
PASO_VOLUMEN = 0.15                 # "sube/baja el volumen del video"
RECIENTE_SEGUNDOS = 1800            # la pestaña que tocó Claude hace poco cuenta como "la que estás viendo"
ULTIMA = {'tab': None, 't': 0.0, 'sitio': ''}

NOMBRES = {'crunchyroll': 'Crunchyroll', 'netflix': 'Netflix', 'disney': 'Disney Plus', 'paramount': 'Paramount Plus',
           'max': 'HBO Max'}

# lo que nombra el video de streaming (no "video" a secas: ese también es YouTube)
_OBJETO = (r'(?:la serie|esta serie|el anime|este anime|el capitulo|este capitulo|el cap|el episodio|este episodio|'
           r'la pelicula|esta pelicula|la peli|el monito|los monitos|el netflix|el crunchyroll|el crunchy)')
_SITIOS_DICHOS = (r'(?:crunchy ?ro+l+|crunchi ?ro+l+|crunchy|crunchi|cronchy ?roll|netflix|netflis|disney(?: ?plus)?|'
                  r'paramount(?: ?plus)?|hbo(?: ?max)?)')
_NOMBRA = re.compile(r'\b(?:serie|anime|capitulo|episodio|pelicula|peli|monitos?|' + _SITIOS_DICHOS[3:-1] + r')\b')
_FIN = r'(?:\s+(?:po|porfa|por favor|porfis|claude|ya))*$'


def normalizar(t):
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def _limpiar(n):
    n = re.sub(r'^(?:(?:oye|hey|ey|ya|ahora|y|mejor|por favor|porfa)\s+)*(?:(?:claude|claudio|claudia|claude)\s+)?', '', n)
    return re.sub(_FIN, '', n).strip()


# --- frases propias (lo que pc.interpretar_video no entiende)
_INTRO = re.compile(r'^(?:salta\w*|saltate|saltea\w*|omite|omitelo|omitir|skip\w*|skipea\w*|pasa\w*|pasate|adelanta\w*|'
                    r'quita\w*|sacale|sacate)\s+(?:el |la |los |ese |esa )?(opening|openig|openin|oppening|intro|'
                    r'introduccion|op|apertura|tema de apertura|cancion de entrada|cancion de inicio|entrada)'
                    r'(?:\s+(?:del|de la|de este|de esta|al|a la)\s+(?:anime|capitulo|episodio|video|serie|pelicula|'
                    r'peli|cap))?$')
_SIGUIENTE = re.compile(r'^(?:(?:pon|ponme|ponle|pasa|pasate|pasemos|salta|saltate|ve|vamos|anda|dale|cambia|sigue|'
                        r'seguimos|siguiente)\s+)?(?:(?:a|al|el|la|con el|con la|a la)\s+)?(?:siguiente|proximo|otro)\s+'
                        r'(?:capitulo|episodio|cap|ep)$')
_VOLUMEN = re.compile(r'^(sube\w*|aumenta\w*|baja\w*|disminuye\w*|pon\w*|deja\w*)\s+(?:un poco |mas |harto |un poquito )?'
                      r'(?:el\s+)?volumen\s+(?:del|de la|de el|al|a la|en el|en la|de)\s+(video|serie|anime|capitulo|'
                      r'episodio|pelicula|peli|' + _SITIOS_DICHOS[3:-1] + r')'
                      r'(?:\s+(?:al|a|en)\s+(\d{1,3})(?:\s*(?:por ciento|porciento|%))?)?(?:\s+(?:un poco|mas|harto))?$')
_SUBS = re.compile(r'^(?:pon\w*|activa\w*|cambia\w*|deja\w*|quiero)\s+(?:los |el |las |unos )?(?:subtitulos?|subs|'
                   r'subtitulado)\s+(?:en |a |al )?(espanol|castellano|latino)'
                   r'(?:\s+(?:al|a la|en el|en la|del|de la|en)\s+(?:video|serie|anime|capitulo|episodio|pelicula|'
                   r'peli|' + _SITIOS_DICHOS[3:-1] + r'))?$|^subtitulos? en (espanol|castellano)$')
# lo que se cambia por "el video" antes de pasar por pc.interpretar_video ("pausa la serie" = "pausa el video")
_A_VIDEO = re.compile(r'\b(?:(a|al|de|del|en) )?(?:la |el |este |esta |ese |esa |los )?(?:serie|anime|capitulo|'
                      r'episodio|pelicula|peli|monitos?|cap|' + _SITIOS_DICHOS[3:-1] + r')\b')
_PRE_VIDEO = {'a': 'al video', 'al': 'al video', 'de': 'del video', 'del': 'del video', 'en': 'en el video'}


def _a_video(n):
    return re.sub(r'\s+', ' ', _A_VIDEO.sub(lambda m: ' %s ' % _PRE_VIDEO.get(m.group(1), 'el video'), n)).strip()


def entender(texto):
    """Frase -> {'op', 'segundos', 'delta', 'nivel', 'nombra', 'requiere', 'dijo'} o None. Sin red ni extensión.
 op: pausa | play | mover | ir | intro | siguiente | volumen | completa | salir_completa | subtitulos.
 requiere (qué tiene que pasar en Brave para que la orden sea del video de streaming y no de otra cosa):
 'sonando' un video de esos sitios está sonando ("pausa" a secas)
 'foco' sonando, o en pausa en la pestaña que estás viendo y sin nada más sonando ("sigue", "adelanta")
 'cualquiera' cualquier video de esos sitios (nombró la serie/el anime/el sitio)."""
    n = _limpiar(normalizar(texto))
    if not n or len(n.split()) > 14:
        return None
    nombra = bool(_NOMBRA.search(n))
    m = _INTRO.match(n)
    if m:
        palabra = 'la intro' if m.group(1).startswith('intro') or m.group(1) == 'entrada' else 'el opening'
        return _pedido('intro', nombra, palabra=palabra, segundos=INTRO_SEGUNDOS)
    if _SIGUIENTE.match(n):
        return _pedido('siguiente', False)          # "capítulo" va siempre: el que estás viendo, no uno de fondo
    m = _VOLUMEN.match(n)
    if m:
        verbo, nivel = m.group(1), m.group(3)
        if nivel is not None:
            return _pedido('volumen', m.group(2) != 'video', nivel=min(100, int(nivel)) / 100.0)
        if verbo.startswith(('pon', 'deja')):
            return None
        sube = verbo.startswith(('sube', 'aumenta'))
        mucho = bool(re.search(r'\b(harto|mucho)\b', n))
        paso = PASO_VOLUMEN * (2 if mucho else 1)
        return _pedido('volumen', m.group(2) != 'video', delta=paso if sube else -paso)
    if _SUBS.match(n):
        return _pedido('subtitulos', bool(re.search(r'\b(?:serie|anime|capitulo|episodio|pelicula|peli|' +
                                                    _SITIOS_DICHOS[3:-1] + r')\b', n)))
    # pausa / play / mover / ir / pantalla completa: las mismas frases que YouTube (pc.interpretar_video)
    n2 = _a_video(n) if nombra else n
    try:
        import pc
        r = pc.interpretar_video(n2)
    except Exception:
        r = None
    if not isinstance(r, tuple) or len(r) != 3:
        return None
    orden, arg, dijo = r
    if orden == 'pausa':
        return _pedido('pausa', nombra, dijo=dijo)
    if orden == 'play':
        return _pedido('play', nombra, dijo=dijo)
    if orden == 'mover' and isinstance(arg, (int, float)):
        return _pedido('mover', nombra, dijo=dijo, segundos=float(arg))
    if orden == 'ir' and isinstance(arg, (int, float)):
        return _pedido('ir', nombra, dijo=dijo, segundos=float(arg))
    if orden == 'pantalla_completa':
        if arg != 'principal' or re.search(r'\b(pantalla|monitor) (principal|1|uno|2|dos)\b|\b(segunda|otra|'
                                           r'primera|principal) pantalla\b', n):
            return None                       # "en la otra pantalla": lo de siempre (mueve la ventana)
        return _pedido('completa', nombra, dijo=dijo)
    if orden == 'salir_pantalla_completa':
        return _pedido('salir_completa', True, dijo=dijo)
    return None


def _pedido(op, nombra, dijo=True, **extra):
    if nombra:
        requiere = 'cualquiera'
    elif op == 'pausa' or (op == 'ir' and not dijo):
        requiere = 'sonando'                  # "pausa" / "minuto 20" a secas: solo si un video de esos sitios suena
    else:
        requiere = 'foco'
    p = {'op': op, 'nombra': bool(nombra), 'requiere': requiere, 'dijo': bool(dijo)}
    p.update(extra)
    return p


# ----------------------------------------------------------------------------------------------------------------
def marcar(tab, sitio=''):
    """La pestaña que acaba de tocar Claude (streaming.py al poner un capítulo, o una orden de aquí)."""
    if tab is not None:
        ULTIMA.update(tab=tab, t=time.time(), sitio=sitio or ULTIMA.get('sitio') or '')


def _reciente():
    return ULTIMA['tab'] if ULTIMA['tab'] is not None and time.time() - ULTIMA['t'] < RECIENTE_SEGUNDOS else None


def _dur(s):
    s = int(round(abs(s)))
    if s < 60:
        return 'un segundo' if s == 1 else '%d segundos' % s
    m, r = divmod(s, 60)
    t = 'un minuto' if m == 1 else '%d minutos' % m
    return t + (' y medio' if r == 30 else ' y %d segundos' % r if r else '')


def _reloj(s):
    h, r = divmod(int(s), 3600)
    return '%d:%02d:%02d' % (h, r // 60, r % 60) if h else '%d:%02d' % divmod(int(s), 60)


def _duracion(s):
    s = int(round(s))
    h, m = s // 3600, (s % 3600) // 60
    partes = []
    if h:
        partes.append('una hora' if h == 1 else '%d horas' % h)
    if m or not h:
        partes.append('un minuto' if m == 1 else '%d minutos' % m)
    return ' y '.join(partes)


# errores de la extensión que significan "no hay video de streaming para esta orden": la frase sigue a lo de antes
NO_ES_MIO = ('sin_video', 'no_suena', 'no_completa', 'no_conectado', 'apagado', 'sin_respuesta', 'accion_desconocida',
             'prohibido')


def hacer(p, pedir_fn=None):
    """Hace la orden si hay un video de streaming que calce. {'hecho': bool, 'frase': str, 'r': dict}.
 hecho False = la frase NO era para el video de streaming (sigue a lo de antes)."""
    if not p:
        return {'hecho': False, 'frase': '', 'r': {}}
    if pedir_fn is None:
        import brave_ext
        pedir_fn = brave_ext.video_control
    datos = {'op': p['op'], 'requiere': p.get('requiere', 'sonando'), 'reciente': _reciente()}
    for k in ('segundos', 'delta', 'nivel'):
        if p.get(k) is not None:
            datos[k] = p[k]
    try:
        r = pedir_fn(**datos)
    except Exception as e:
        r = {'ok': False, 'error': 'sin_respuesta', 'detalle': str(e)[:80]}
    if not isinstance(r, dict):
        return {'hecho': False, 'frase': '', 'r': {}}
    if not r.get('ok') and r.get('error') in NO_ES_MIO:
        return {'hecho': False, 'frase': '', 'r': r}
    if r.get('tab') is not None:
        marcar(r.get('tab'), r.get('sitio'))
    return {'hecho': True, 'frase': frase(p, r), 'r': r}


def frase(p, r):
    """Frase corta para decir (las de éxito empiezan como dice respuesta_al_tiro._EXITO)."""
    op, sitio = p['op'], NOMBRES.get(r.get('sitio') or '', 'ese sitio')
    err = r.get('error') or ''
    if op == 'pausa':
        if r.get('ok'):
            return 'Pausado.' if r.get('antes_sonando', True) else 'Ya estaba en pausa.'
        return 'No pude pausarlo.'
    if op == 'play':
        return 'Reanudando.' if r.get('ok') else 'No pude reanudarlo.'
    if op in ('mover', 'ir', 'intro') and not r.get('ok'):
        if err == 'pasa_el_final' and r.get('duracion'):
            return 'Ese capítulo dura %s; no llega a ese momento.' % _duracion(r['duracion'])
        if err == 'netflix_api':
            return 'Netflix no me dejó moverlo.'
        return 'No pude moverlo.'
    if op == 'intro':
        if r.get('boton'):
            return 'Saltando %s.' % p.get('palabra', 'el opening')
        return 'Adelanté %s.' % _dur(p.get('segundos') or INTRO_SEGUNDOS)
    if op == 'mover':
        seg = float(p.get('segundos') or 0)
        if seg < 0 and float(r.get('destino', 1) or 0) <= 0.5:
            return 'Lo dejé al principio.'
        return '%s %s.' % ('Adelanté' if seg > 0 else 'Retrocedí', _dur(seg))
    if op == 'ir':
        d = float(r.get('destino', p.get('segundos') or 0) or 0)
        return 'Lo dejé al principio.' if d <= 0.5 else 'Lo dejé en el %s.' % _reloj(d)
    if op == 'siguiente':
        if r.get('ok'):
            return 'Siguiente capítulo.'
        return 'No veo el botón de siguiente capítulo en %s; ponlo tú o dime "pon el capítulo N de la serie".' % sitio
    if op == 'completa':
        return 'Pantalla completa.' if r.get('ok') else 'No pude poner %s en pantalla completa.' % sitio
    if op == 'salir_completa':
        return 'Salí de pantalla completa.' if r.get('ok') else 'No pude salir de pantalla completa.'
    if op == 'volumen':
        if r.get('ok'):
            return 'Volumen del video al %d por ciento.' % int(round(float(r.get('nivel') or 0) * 100))
        return 'No pude cambiar el volumen del video.'
    if op == 'subtitulos':
        if r.get('ok'):
            return 'Subtítulos en español.'
        if err == 'sin_subtitulos':
            return 'Este capítulo no tiene subtítulos en español.'
        return 'En %s los subtítulos se eligen en el menú del reproductor; eso hazlo tú.' % sitio
    return 'Listo.' if r.get('ok') else 'No pude.'
