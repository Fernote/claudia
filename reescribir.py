"""Frases del diario que iban al intérprete o a Claude y que ya tienen una orden local (28-10-2026).

claudia.py las prueba SOLO si la frase tal cual no calzó con nada local: `ordenes(n, volumen_reciente)` devuelve la
lista de órdenes (forma que comando_local ya entiende) o None. Varias órdenes = se hacen en ese orden
("en la segunda pantalla abre YouTube Music y pon Amar Azul" -> pon Amar Azul + pasa YouTube Music a la pantalla 2).
Sin red, sin Claude. Prueba: pruebas\\prueba_reescribir.py.
"""
import re

_PANTALLA = {'1': '1', 'uno': '1', 'primera': '1', '1ra': '1', 'principal': '1',
             '2': '2', 'dos': '2', 'segunda': '2', '2da': '2', 'otra': '2', 'secundaria': '2'}
_P = r'(?:1|uno|primera|1ra|principal|2|dos|segunda|2da|otra|secundaria)'
_PONER = r'(?:pone|pon|ponme|ponte|coloca|colocame|reproduce|reproduceme|toca|por)'

# arreglos sueltos antes de las reglas (Whisper y la forma de escribir del usuario)
_ARREGLOS = [
    (r'\bful+ ?scre+[a-z]*\b|\bful+ ?scri+n\b', 'pantalla completa'),
    (r'\b2da\b', 'segunda'), (r'\b1ra\b', 'primera'),
    (r'\bpantalla complet[ao]\b', 'pantalla completa'),
    (r'\bsalidas de (audio|sonido)\b', r'salida de \1'),
    (r'\bpremde\b', 'prende'), (r'\bemfria\b', 'enfria'),     # 02-12: escritos apurados (aprendizaje.jsonl)
]

_REGLAS = []


def _regla(patron):
    def deco(f):
        _REGLAS.append((re.compile(patron), f))
        return f
    return deco


def _num(p):
    return _PANTALLA.get(p or '', '')


def _limpia_q(q):
    return re.sub(r'^(?:a |al |la cancion |el tema |la musica de |musica de )', '', q.strip()).strip()


# "en YouTube Music (en la pantalla 2) pone X", "Zoom Music por X" (Whisper), "en youtube music coloca Metallica"
@_regla(r'^(?:en |por )?(?:youtube|yt|zoom|you) ?music(?:a)?(?: en la (?:pantalla (?P<p1>' + _P + r')|(?P<p2>' + _P +
        r') pantalla))? ' + _PONER + r' (?P<q>.+)$')
def _ytm(m, n, ctx):
    q = _limpia_q(m.group('q'))
    if not q:
        return None
    p = _num(m.group('p1') or m.group('p2'))
    return ['pon %s' % q] + (['pasa youtube music a la pantalla %s' % p] if p else [])


# "en la segunda pantalla abre youtube music, y pon amar azul"
@_regla(r'^en la (?:pantalla (?P<p1>' + _P + r')|(?P<p2>' + _P + r') pantalla) (?:abre|abreme|pon|ponme) youtube music'
        r'(?: y)? ' + _PONER + r' (?P<q>.+)$')
def _pantalla_ytm(m, n, ctx):
    q = _limpia_q(m.group('q'))
    p = _num(m.group('p1') or m.group('p2'))
    return ['pon %s' % q, 'pasa youtube music a la pantalla %s' % p] if q else None


# "en Youtube, pon a Addo", "en YouTube reproduce X", "coloca en youtube, gangplank galleon bananza"
@_regla(r'^(?:en )?youtube ' + _PONER + r' (?P<q>.+)$|^' + _PONER + r' en youtube (?P<q2>.+)$')
def _yt(m, n, ctx):
    q = _limpia_q(m.group('q') or m.group('q2') or '')
    if not q or re.match(r'^(?:el |la )?(?:\w+ )?(?:video|pestana|canal)\b', q):
        return None
    return ['pon %s en youtube' % q]


# "coloca la pestaña de Instagram", "colócame la pestaña de desafío 4", "en Brave por la pestaña de YouTube"
@_regla(r'^(?:en brave )?(?:y |ahora )?(?:coloca|colocame|pon|ponme|deja|dejame|ve|vete|anda|pasa|pasate|por|cambia|'
        r'cambiate|muestra|muestrame)(?: a| en)? la pestana (?:de la |del |de )?(?P<x>.+)$')
def _pestana(m, n, ctx):
    x = m.group('x').strip()
    if not x or re.search(r'\b(no|olvidalo)\b', x):
        return None
    return ['cambia a la pestaña %s' % x]


# "Muestra solo la 2", "Mustra solo la pantalla 2"
@_regla(r'^(?:muestra|muestras|mustra|muestrame|deja|dejame|pon) (?:solo|solamente|nomas) (?:la )?(?:pantalla )?(?P<p>' +
        _P + r')(?: pantalla)?$')
def _solo_pantalla(m, n, ctx):
    return ['solo muestra la pantalla %s' % _num(m.group('p'))]


# 04-11 (ahorro de tokens): "Muestra la pantalla 2" (escrito, a veces con faltas) = solo la 2 (el intérprete lo
# entendía así las 3 veces del diario)
@_regla(r'^(?:muestra|mustra|muestrame) (?:la )?pantalla (?P<p>' + _P + r')$')
def _muestra_pantalla(m, n, ctx):
    return ['solo muestra la pantalla %s' % _num(m.group('p'))]


# "Deja Microsoft Team en la primera pantalla", "manda Discord a la segunda pantalla"
@_regla(r'^(?:ahora )?(?:deja|dejame|pon|ponme|manda|coloca|lleva|tira) (?P<x>.+?) (?:en|a) la (?:pantalla (?P<p1>' + _P +
        r')|(?P<p2>' + _P + r') pantalla)$')
def _ventana(m, n, ctx):
    x = re.sub(r'^(?:el |la |los |las )', '', m.group('x').strip())
    if re.search(r'\b(video|pantalla completa|musica|cancion)\b', x):
        return None                              # "pon el video en la pantalla 2": eso es de YouTube
    return ['pasa %s a la pantalla %s' % (x, _num(m.group('p1') or m.group('p2')))]


# volumen: "sube esa madre al máximo", "Volumen del YouTube Music al máximo"
@_regla(r'\b(?:volumen|sube\w*|subele)\b.*\bal? (?:maximo|tope|full|cien)\b')
def _volumen_max(m, n, ctx):
    return ['pon el volumen al 100']


# "déjalo a 5", "ponlo al 20" justo después de cambiar el volumen
@_regla(r'^(?:dejalo|dejala|ponlo|ponla|bajalo|bajala|subelo|subela)? ?(?:a|al|en) (?P<v>\d{1,3})(?: por ciento)?$')
def _volumen_ctx(m, n, ctx):
    return ['pon el volumen al %s' % m.group('v')] if ctx.get('volumen_reciente') else None


# "tuve el volumen a 40" (Whisper por "pon/sube"), "el volumen a 30"
# 04-11 (ahorro de tokens): también "baja tu volumen al 50", "usted ve el volumen al 100", "sobre el volumen del
# YouTube Music al 100" (antes iban al intérprete); nunca "el volumen de Discord" (eso es volumen por programa)
@_regla(r'^(?:\w+ ){0,3}(?:el |tu |mi )?volumen(?: (?:del?|de la) (?:pc|computador|compu|sistema|youtube music|'
        r'yt music|musica))? (?:a|al|en|hasta) (?P<v>\d{1,3})(?: por ciento)?$')
def _volumen_n(m, n, ctx):
    return ['pon el volumen al %s' % m.group('v')]


# 04-11 (ahorro de tokens): "deja en la segunda pantalla el brave", "ponlo en la pantalla 2 el discord"
@_regla(r'^(?:deja|dejame|dejalo|dejala|pon|ponlo|ponla|manda|mandalo|lleva|llevalo|pasa|pasalo|mueve|muevelo) '
        r'(?:en|a) la (?:pantalla (?P<p1>' + _P + r')|(?P<p2>' + _P + r') pantalla) (?:el |la )?(?P<x>.+)$')
def _ventana_al_reves(m, n, ctx):
    x = m.group('x').strip()
    if re.search(r'\b(video|pantalla completa|musica|cancion)\b', x):
        return None
    return ['pasa %s a la pantalla %s' % (x, _num(m.group('p1') or m.group('p2')))]


# 04-11 (ahorro de tokens): "oculta los barretarios" (Whisper por "la barra de tareas")
@_regla(r'^(?P<v>oculta|ocultame|esconde|escondeme|muestra|muestrame) (?:la |las |los )?barr\w*tari\w*$')
def _barra_tareas(m, n, ctx):
    return ['%s la barra de tareas' % ('muestra' if m.group('v').startswith('muestra') else 'oculta')]


# "ponte santa feria", "ponte unos cumbiones" = poner música (solo si nada local la entendió: "ponte chibi",
# "ponte en espera" o "ponte el modelo joven" ya se atienden antes)
@_regla(r'^ponte (?:unos |unas |un |una |algo de |algo )?(?P<q>.+)$')
def _ponte(m, n, ctx):
    q = m.group('q').strip()
    if re.match(r'^(?:a |en |de |el modelo|la voz|modo|chibi|normal|seria|seri[ao]|yandere|tsundere|brujita|bruja|'
                r'sensei|sensey|profesora|profesor|profe|mentora|maestra|tutora|claude|claude|tu |tus |los audifonos|los parlantes|al dia|las pilas|las|los|la|el)\b', q):
        return None
    return ['pon %s' % q]


# música: "cambia la música" = siguiente; "buen leplay a la música", "dale play a la música" = seguir
@_regla(r'^(?:cambia|cambiame|cambio|cambiar|cambiale) (?:la|esta|de) (?:musica|cancion|tema)$')   # 20-11: cambio/cambiar
def _siguiente(m, n, ctx):
    return ['siguiente canción']


# 20-11 (_antes_conversacional): "esa canción ya me aburrió", "me aburrí de esta canción" = siguiente (Haiku a veces
# la mandaba a Claude, 8 s)
@_regla(r'^(?:esa|esta|la) (?:cancion|tema) (?:ya )?me (?:aburrio|aburre|cansa|canso|tiene (?:chato|aburrid[oa]))$|'
        r'^(?:ya )?me (?:aburri|aburre|cansa|canse) (?:de )?(?:esa|esta) (?:cancion|tema)$')
def _aburrio(m, n, ctx):
    return ['siguiente canción']


@_regla(r'\b(?:buen|bien|dale|ponle|pon|dele) ?le ?play\b.*\bmusica\b|^leplay\b')
def _play(m, n, ctx):
    return ['reanuda la música']


# "consumo de recursos del pc", "reviza el consumo del pc", "qué está consumiendo mi procesador"
@_regla(r'\b(?:consumo|recursos|consumiendo|uso)\b.*\b(?:pc|computador|procesador|cpu|ram|equipo)\b|'   # 04-11: "uso"
        r'^(?:revisa|reviza|mira|ve|dime) (?:el )?consumo\b|'
        # 11-11 (rapidez): "que está usando tanto procesador" (iba al intérprete, 13 s)
        r'\b(?:esta|estan) (?:usando|gastando|ocupando|comiendo) (?:tanto|tanta|mucho|mucha|mas|el|la|mi)? ?'
        r'(?:procesador|cpu|ram|memoria)\b')
def _consumo(m, n, ctx):
    return ['qué está consumiendo más']


# "En Brave abre Power Hub"
@_regla(r'^en brave (?:abre|abreme|pon|ve a|anda a) (?:la pagina (?:de )?)?(?P<x>.+)$')
def _brave_pagina(m, n, ctx):
    x = m.group('x').strip()
    if re.search(r'\b(pestana|ventana|video)\b', x):
        return None
    return ['abre la página %s' % x]


# --- 20-11 (_antes_interprete_20261120): frases del log que iban al intérprete (Haiku) y siempre salían igual
# "AbreCloud Code", "Avre Cloud Code", "abre e claude code", "abre el claude code de trabajop" (Whisper/celular)
@_regla(r'^(?:abre|avre|abri|habre|abreme)\s?(?:el |e |la )?(?:cloud|claud|clod|clau|claude|cloude|klaud)(?:\s?cod[e]?)?'
        r'(?P<r>(?: (?:de|del) (?:trabaj\w*|la pega|la chamba))?)'
        r'(?P<p>(?: (?:de|del|en|para) (?!(?:la |el )?(?:pantalla|brave|navegador|internet|cmd)\b)[\w ]{2,40})?)$')
def _claude_code(m, n, ctx):
    # 25-11 (_antes_claude_pega_20261125): "abre el cloud code de el trabajo de proyecto alfa" / "... de proyecto" =
    # se deja el proyecto (pc.py lo busca entre las carpetas de la carpeta de proyectos); sin proyecto, Claude pregunta cuál
    return ['abre claude code' + (' de trabajo' if m.group('r') else '') + (m.group('p') or '')]


# 26-11 (_antes_frases_20261126): SIN verbo (claudia.log): "Claude Code de el trabajo." / "el Claude de el trabajo" /
# "Claude Code." = lo mismo que con "abre". "Claude" solo NO (es el personaje: "ponte Claude").
@_regla(r'^(?:el |al )?(?:claude|cloud|claud|cloude)(?: ?code)?(?P<r> (?:de|del) (?:trabajo|la pega|la chamba))$|'
        r'^(?:el |al )?(?:claude|cloud|claud|cloude) ?code$')
def _claude_code_sin_verbo(m, n, ctx):
    return ['abre claude code' + (' de trabajo' if m.group('r') else '')]


# "Salida de audio por la tele", "Salida de audio por ka tele", "Cambia la salid de audio a la tele"
@_regla(r'^(?:cambia(?:r|me)? |pon |pasa |deja )?(?:la )?salid[ao]? de (?:audio|sonido) (?:por|a|al|en|hacia) '
        r'(?:la |el |los |las |ka )?(?P<x>.+)$')
def _salida_audio(m, n, ctx):
    x = m.group('x').strip()
    if not x or len(x.split()) > 4:
        return None
    if re.match(r'^(?:tele|televisor|television|tv)$', x):
        x = 'la tele'
    return ['cambia la salida de audio a %s' % x]


# "Apaga la música", "pare música" = pausa (el intérprete lo decía así, 90 %)
@_regla(r'^(?:apaga|apague|apagame|pare|parale) (?:la |esta )?musica$')
def _pausa_musica(m, n, ctx):
    return ['pausa la música']


# "Apagua youtube music" = cierra youtube music (el intérprete lo decía así, 90 %)
@_regla(r'^(?:apaga|apagua|apague|apagame) (?:el |la )?(?:youtube|yt) music$')
def _apaga_ytm(m, n, ctx):
    return ['cierra youtube music']


# "Musica electronica", "electronica" (sola) = poner ese estilo
@_regla(r'^(?:musica )?electronica$|^musica (?:tranquila|relajante|rock|pop|clasica|lofi|lo fi|anime|japonesa|'
        r'cumbia|metal|jazz|romantica|movida)$')
def _estilo_musica(m, n, ctx):
    return ['pon %s' % (n if n.startswith('musica') else 'musica ' + n)]


# "Dejalo en 50% el volumen", "pon en 30 el volumen" ("%" se borra al normalizar)
@_regla(r'^(?:dejalo|dejala|deja|ponlo|ponla|pon|ponme) (?:en|al?) (?P<v>\d{1,3})(?: por ciento)? (?:el |de )?volumen$')
def _volumen_al_reves(m, n, ctx):
    return ['pon el volumen al %s' % m.group('v')]


# "Entonces cierra el discord desde el administrador de tareas" = cierra discord
@_regla(r'^(?:entonces |ya |ahora )?(?:cierra|cierrame|mata) (?:el |la )?(?P<x>.+?) (?:desde|con|en|por) el '
        r'administrador de tareas$')
def _cierra_admin(m, n, ctx):
    return ['cierra %s' % m.group('x').strip()]


# "Deja como nota, bloquear ese tipo de música" = anota ...
@_regla(r'^(?:deja|dejame|dejalo|pon|ponme|agrega) (?:como|una|de|en (?:las |mis )?) ?nota (?P<x>.+)$')
def _deja_nota(m, n, ctx):
    return ['anota %s' % m.group('x').strip()]


# 20-11 (_antes_conversacional): "¿me pones algo tranquilo para trabajar?", "¿puedes ponerme música suave?" =
# "ponme ..." (el intérprete a veces lo devolvía como pregunta 60 %, otras como orden)
@_regla(r'^(?:me )?(?:pones|pondrias|ponis|ponerme|podrias poner(?:me)?|puedes poner(?:me)?|me puedes poner) '
        r'(?P<x>(?:algo|musica) .{3,60})$')
def _me_pones_algo(m, n, ctx):
    return ['ponme %s' % m.group('x').strip()]


# 20-11 (_antes_conversacion_barata): "¿qué tengo que tener para la siguiente reunión?", "qué hay que saber para la
# reunión de las 4" = preparar_reunion.py (en claudia.log iban a Claude en control total, ~7.000 tokens)
@_regla(r'^(?:que|q) (?:tengo|hay|debo|tendria|necesito) que (?:saber|tener(?: listo| preparado)?|preparar|llevar|'
        r'revisar|tener en cuenta) (?:para|de|en) (?:la |mi |esta |esa )?(?:siguiente |proxima )?'
        r'(?:reunion|reu|junta)(?P<x>(?: (?:de|del|con|sobre) .{1,40})?)$')
def _que_saber_reunion(m, n, ctx):
    x = (m.group('x') or '').strip()
    return [('preparame la reunion ' + x).strip()]


# --- 26-11 (_antes_ordenes_router_20261126, "Órdenes simples y router"): frases de claudia.log que el intérprete
# (Haiku) siempre convertía en la misma orden local
# "Coloca a la cantante Ado en YouTube Music", "coloca el primer video desde YouTube", "coloca el canal de X en
# YouTube" = lo mismo con "pon" (las reglas de arriba ya atienden "coloca la pestaña..." y "coloca X en la pantalla N")
@_regla(r'^(?:coloca|colocame|colocalo|colocala) (?P<q>.+)$')
def _coloca(m, n, ctx):
    q = m.group('q').strip()
    if re.search(r'\b(pestana|pantalla|ventana)\b', q):
        return None
    yt_music = bool(re.search(r' en (?:youtube|yt) music$', q))
    q = re.sub(r' en (?:youtube|yt) music$', '', q)
    q = re.sub(r'^(?:a )?(?:la |el |los |las )?(?:cantante|banda|grupo|artista|cantautor[a]?) ', '', q)
    q = re.sub(r'\bdesde youtube$', 'de youtube', q).strip()
    if not q or re.search(r'\b(no|nunca)\b', q):
        return None
    return ['pon %s' % q] if not yt_music or len(q.split()) <= 6 else None


# "Solamente que esté activada la pantalla 2", "deja la pantalla 2 abierta nomás", "muestra solo la tele" = solo esa
# pantalla (modo de proyección). Exige "solo/solamente/nomás/sola": "deja la pantalla 2" a secas no entra.
@_regla(r'^(?:(?:solo|solamente|unicamente) )?(?:que )?(?:este |quede |deja |dejame |ten |manten )?'
        r'(?:(?:activ|prendid|encendid)\w* )?(?:solo |solamente )?la (?:pantalla (?P<p>' + _P + r')|(?P<tele>tele|tv|'
        r'television))(?: (?:activ\w*|prendid\w*|encendid\w*|abierta))?(?: (?:nomas|no mas|sola|solamente|solo))?$|'
        r'^(?:muestra|muestrame|deja|dejame|pon) (?:solo|solamente|nomas) (?:la )?(?P<tele2>tele|tv|television)$')
def _solo_pantalla_activa(m, n, ctx):
    if not re.search(r'\b(solo|solamente|unicamente|nomas|no mas|sola)\b', n):
        return None
    if m.group('tele') or m.group('tele2'):
        return ['solo muestra la pantalla 2']      # la tele es la 2.ª pantalla (modo acostado = solo la segunda)
    return ['solo muestra la pantalla %s' % _num(m.group('p'))]


# "Poner música." (infinitivo) = pon música (poner_algo reanuda si estaba en pausa)
@_regla(r'^poner (?:la |algo de )?musica$')
def _poner_musica(m, n, ctx):
    return ['pon música']


# "con Claude Claude, pone tren al sur de los prisioneros", "can claude claude canta DRAGON FORCE" = canta X con Claude
@_regla(r'^(?:con|can) (?:la )?(?:claude |kazane )?(?:claude|tetu) (?:canta|cantame|cante|pone|pon|ponme|ponle) '
        r'(?P<q>.+)$')
def _con_claude_canta(m, n, ctx):
    q = m.group('q').strip()
    if not q or re.search(r'\b(no|nunca)\b', q):
        return None
    return ['canta %s con claude' % q]


# "deja de comerte mi RAM" = qué está consumiendo más (el intérprete lo decía así, 90 %)
@_regla(r'^(?:deja de |dejate de )?(?:comerte|comer|comiendote|te comes|comes) (?:toda |tanta |mucha )?(?:mi |la )?'
        r'(?:ram|memoria|procesador|cpu)$')
def _come_ram(m, n, ctx):
    return ['qué está consumiendo más']


# "mañana qué tengo que hacer", "qué tengo que hacer hoy" = qué tengo <día> (calendario, solo lectura)
@_regla(r'^(?:(?P<d1>hoy|manana|pasado manana) )?(?:que|q) tengo (?:que hacer|pendiente)(?: (?P<d2>hoy|manana|'
        r'pasado manana))?$')
def _que_tengo_dia(m, n, ctx):
    d = m.group('d1') or m.group('d2')
    return ['qué tengo %s' % d.replace('manana', 'mañana')] if d else None


# "Deja un recordatorio a las 11 de que el una persona me tiene que cancelar" = recuérdame a las 11 que ...
@_regla(r'^(?:deja|dejame|pon|ponme|crea|creame|agrega|agregame|haz|hazme) (?:un )?recordatorio (?P<r>.+)$')
def _deja_recordatorio(m, n, ctx):
    r = m.group('r').strip()
    r = re.sub(r'^(?:de que|para que) ', 'que ', r)
    r = re.sub(r' (?:de que|para que) ', ' que ', r, count=1)
    if len(r.split()) < 2:
        return None
    return ['recuérdame %s' % r]


# "Aplicación Hollow Knight", "el juego Hollow Knight" (sin verbo, nombre corto) = abre X
@_regla(r'^(?:la |el )?(?:aplicacion|app|programa|juego) (?P<x>[a-z0-9][\w ]{1,30})$')
def _app_sin_verbo(m, n, ctx):
    x = m.group('x').strip()
    if len(x.split()) > 3 or re.search(r'\b(no|es|esta|era|fue|que|de|del|me|te|lo|la|el)\b', x):
        return None
    return ['abre %s' % x]


# "detenter", "detetnet", "calalte" (escrito apurado en el celular): UNA palabra muy parecida a detente/cállate
_PARECIDAS = (('detente', 'detente'), ('callate', 'cállate'))
_NO_PARECIDAS = {'decente', 'detenta', 'detentar', 'calcetas'}


@_regla(r'^[a-z]{6,9}$')
def _detente_parecido(m, n, ctx):
    import difflib
    if n in _NO_PARECIDAS:
        return None
    for palabra, orden in _PARECIDAS:
        if n != palabra and abs(len(n) - len(palabra)) <= 2 and \
                difflib.SequenceMatcher(None, n, palabra).ratio() >= 0.8:
            return [orden]
    return None


def arreglar(n):
    for de, a in _ARREGLOS:
        n = re.sub(de, a, n)
    return re.sub(r'\s+', ' ', n).strip()


# --- 02-12 (_antes_cache_interprete, "automatiza para no gastar tokens"): frases de claudia.log que iban al intérprete
# "apaguele aire" / "préndele el aire" = apaga / prende el aire (el intérprete: comando "apaga el aire" 90 %)
@_regla(r'^(?:apaguele|apagale|apaguelo|apagalo|apaguenle) (?:el |al )?aire(?: acondicionado)?$|'
        r'^(?:prendele|prendale|enciendele|enciendale) (?:el |al )?aire(?: acondicionado)?$')
def _aire_le(m, n, ctx):
    return ['apaga el aire' if n.startswith('apag') else 'prende el aire']


# "muéstrate en la segunda pantalla" = muéstrate (Claude ya vive en la 2.ª; el intérprete: comando "muéstrate" 90 %)
@_regla(r'^(?:muestrate|aparece|apareceme) (?:en la (?:segunda|otra|2) pantalla|en la pantalla (?:2|dos))$')
def _muestrate_pantalla(m, n, ctx):
    return ['muéstrate']


# Groserías y muletillas alrededor de una orden corta: "Abre, LoL, puta." (pc buscaba la app "lol puta"),
# "hijo de la gran remil, puta, abre LOL", "abre Cloud. Ya, gracias, tonto." -> la orden sin eso. Solo si lo que queda
# empieza con un verbo inocuo y es corto; nunca apagar/cerrar/borrar/enviar (eso sigue su camino normal).
_GROSERIAS = re.compile(
    r'\b(?:hij[oa] de (?:la |su )?(?:gran |grandisima )?(?:re ?)?(?:mil )?(?:puta|perra|maraca)|conchetumare|'
    r'conchetumadre|conchatumare|conchesumare|ctm|csm|culiao|culiado|culia|puta|putas|weon|weona|hueon|wn|'
    r'mierda|chucha|la cagaste)\b')
_MULETILLA_INICIO = re.compile(r'^(?:(?:bueno|ya|oye|ya po|ya bueno|ah|eh) )+')
_COLA_CORTESIA = re.compile(r'(?: (?:ya|ok|oka|gracias|por favor|porfa|porfis|po|ya po))+$')
_VERBO_INOCUO = re.compile(r'^(?:abre|abreme|pon|ponme|reproduce|sube|baja|muestra|muestrame|muestrate|prende|'
                           r'enciende|siguiente|pausa|minimiza)\b')


def sin_groserias(n):
    """Frase normalizada sin groserías, muletillas al inicio, cortesía al final ni palabras repetidas seguidas.
 Devuelve la frase limpia o None si no cambió nada o no queda una orden corta e inocua."""
    x = _GROSERIAS.sub(' ', n or '')
    x = re.sub(r'\s+', ' ', x).strip()
    x = _MULETILLA_INICIO.sub('', x)
    x = _COLA_CORTESIA.sub('', x).strip()
    pal = []
    for w in x.split():
        if not pal or pal[-1] != w:
            pal.append(w)
    x = ' '.join(pal)
    if not x or x == re.sub(r'\s+', ' ', n or '').strip():
        return None
    if not (2 <= len(pal) <= 8) or not _VERBO_INOCUO.match(x) or re.search(r'\b(?:no|nunca)\b', x):
        return None
    return x


def ordenes(n, volumen_reciente=False, _limpia=True):
    """n = frase normalizada (minúsculas, sin tildes). Devuelve [órdenes] o None."""
    n0 = re.sub(r'\s+', ' ', n or '').strip()
    n1 = arreglar(n0)
    ctx = {'volumen_reciente': volumen_reciente}
    c = sin_groserias(n1) if _limpia else None
    if c:                                        # 02-12: "abre lol puta" -> "abre lol" (y sus reglas, si tiene)
        return ordenes(c, volumen_reciente, _limpia=False) or [c]
    for patron, f in _REGLAS:
        m = patron.search(n1)
        if m:
            r = f(m, n1, ctx)
            if r:
                return r
    if n1 != n0:
        return [n1]                              # "ponle full screm al kick..." -> "ponle pantalla completa al kick..."
    return None
