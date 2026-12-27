"""Elige QUÉ video cantar: solo canciones (24-10-2026, pedido del usuario: "que la voz solo cante canciones, no
tutoriales ni videos").

Antes (cantar.buscar): el primer resultado de "ytsearch5:" que durara 30 s a 8,5 min. Así "la canción de Simon de
Expedition 33" terminó en una guía ("Localización y como derrotar a Simon - Logro / Trofeo").

Ahora:
  1. Busca en YouTube Music las CANCIONES (filtro "songs") y los videos (filtro "videos"); si YouTube Music falla,
     en YouTube con yt-dlp. Pedidos de juegos/anime ("la intro de X", "el tema de <jefe> de X") buscan también
     "X main theme / opening / OST".
  2. Descarta lo que no es canción por el título (tutorial, guía, cómo, walkthrough, gameplay, logro/trofeo,
     boss fight, localización, review, reacción, tráiler, explicación, teoría, parte N, "1 hour"...) y lo que dura
     menos de 1 min o más de ~10 min.
  3. Puntaje: cuántas palabras del pedido aparecen (título, artista y álbum; parecido difuso), canción de YouTube
     Music > video con señas de música (OST, Official Audio, Lyrics, Cover, Vocaloid, "- Topic"...) > video
     cualquiera; resta a karaoke/instrumental/piano/nightcore/remix (la voz no tiene voz que copiar) salvo que se pidan.
  4. seguro=True solo si calza casi todo el pedido. Si no: seguro=False con el mejor candidato (cantar.py pregunta
     "¿Te sirve Y?") o None (no encontró nada que sea canción).

  5. (25-10) Obras conocidas (OBRAS: Expedition 33 / Clair Obscur...): si el pedido nombra la obra se busca
     "<tema> <obra>" y "<tema> <compositor>", +20 a lo que es de la obra o de sus autores y -25 (nunca "seguro")
     a artistas ajenos que solo coinciden en el nombre. cantada_de() da un tema CON voz de la obra (cantar.py lo
     ofrece si el elegido resulta instrumental).

Funciona en el venv de RVC y en el de Claudia (ytmusicapi, rapidfuzz y yt_dlp; sin GPU). Prueba:
venv\\Scripts\\python.exe prueba_buscar_cancion.py
"""
import re
import unicodedata

MIN_SEG = 60            # menos: no es una canción entera (short, jingle)
MIN_SEG_BUENO = 85      # entre MIN_SEG y esto: resta un poco
MAX_SEG = 10 * 60 + 30  # OST de jefe largos llegan a ~10 min
MAX_SEG_BUENO = 8 * 60 + 30


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w]+', ' ', s)).strip()


try:
    from rapidfuzz import fuzz as _fuzz

    def _ratio(a, b):
        return _fuzz.ratio(a, b)

    def _tset(a, b):
        return _fuzz.token_set_ratio(a, b)
except Exception:                      # sin rapidfuzz: difflib (más lento, mismo uso)
    import difflib

    def _ratio(a, b):
        return 100 * difflib.SequenceMatcher(None, a, b).ratio()

    def _tset(a, b):
        return _ratio(' '.join(sorted(set(a.split()))), ' '.join(sorted(set(b.split()))))


# --- lo que NO es una canción (sobre el título normalizado: sin tildes, minúsculas, sin signos) ---
NO_CANCION = re.compile(
    r'\b(?:tutorial(?:es)?|tuto|guia|guide|walkthrough|gameplay|playthrough|lets play|let s play|longplay|'
    r'como (?:derrotar|vencer|matar|conseguir|encontrar|llegar|desbloquear|tocar|hacer|jugar|cantar|dibujar)|'
    r'how to|logros?|trofeos?|achievements?|trophy|trophies|boss fight|boss battle gameplay|pelea contra|'
    r'jefe final (?:guia|facil)|localizacion|ubicacion|location|donde (?:esta|encontrar)|review|resena|analisis|'
    r'analysis|reaccion(?:ando)?|reaction|reacting|react|reacciono|trailer|teaser|explicacion|explicado|explained|'
    r'teoria|theory|lore|parte \d+|part \d+|ep \d+|episodio|episode|capitulo \d+|chapter \d+|en vivo jugando|'
    r'livestream|speedrun|no hit|no damage|sin dano|full combo|all perfect|expert|cutscenes?|'
    r'cinematic|cinematica|playstation|ps[345]|xbox|nintendo switch|escena|scene|ending explained|final explicado|easter eggs?|unboxing|noticias|news|'
    r'tier list|top \d+|ranking|shorts|meme|piano tutorial|sheet music|partitura|acordes|chords|tabs|leccion|'
    r'lesson|aprende a|learn to|\d+ hours?|\d+ horas?|one hour|una hora|1 hora|full ost|ost completo|full album|'
    r'album completo|all songs|todas las canciones|compilation|compilacion|mix de|playlist|podcast|entrevista|'
    r'interview|behind the scenes|making of|documental|documentary|builds|parche|patch notes|dlc|dibujando|'
    r'drawing|speedpaint|speed paint)\b')
# versiones donde la voz no tiene una voz que copiar (o no es la canción como se conoce): restan, no descartan
SIN_VOZ = re.compile(r'\b(?:karaoke|instrumental|inst|off vocal|sin voz|no vocals?|backing track|pista)\b')
OTRA_VERSION = re.compile(
    r'\b(?:piano|violin|cello|guitar(?:ra)? (?:cover|version)|strings|orchestra(?:l)?|orquesta|music box|cajita|'
    r'8 ?bit|lo ?fi|nightcore|sped up|speed up|slowed|reverb|remix|bass boosted|epic version|1 hour|loop|'
    r'extended|cover de piano|ringtone|tono de llamada|8d|live|en vivo|concierto|en directo|live at|tour)\b')
# señas de que un VIDEO es música
MUSICA = re.compile(
    r'\b(?:official (?:audio|music video|video|lyric video)|audio oficial|video oficial|videoclip|mv|pv|lyrics?|'
    r'letra|sub espanol|subtitulad[oa]|ost|soundtrack|banda sonora|theme|tema|opening|op|ending|ed|cover|'
    r'vocaloid|feat|ft|song|cancion|full version|version completa|single|bgm|music|musica|'
    r'acoustic|acustico)\b')

# relleno del pedido (no cuenta como palabra a calzar)
RELLENO = {'la', 'el', 'los', 'las', 'de', 'del', 'un', 'una', 'y', 'e', 'a', 'en', 'con', 'que', 'por', 'favor',
           'cancion', 'canciones', 'tema', 'musica', 'song', 'the', 'of', 'cantar', 'canta', 'me', 'esa', 'ese',
           'esta', 'este', 'original', 'version'}
INTRO = re.compile(r'\b(?:intro|introduccion|opening|op|tema principal|cancion principal|main theme|tema inicial|'
                   r'cancion inicial|cancion del menu|tema del menu|musica del menu)\b')
FINAL = re.compile(r'\b(?:ending|cancion final|tema final|cancion del final|creditos)\b')
JEFE = re.compile(r'\b(?:jefe|boss|pelea|batalla|combate)\b')
PALABRAS_INTRO = re.compile(r'\b(?:opening|op|main theme|tema principal|main menu|title theme|intro|prologue|'
                            r'overture|theme song)\b')
PALABRAS_FINAL = re.compile(r'\b(?:ending|ed|credits|end theme|epilogue)\b')
PALABRAS_JEFE = re.compile(r'\b(?:boss|battle|theme|fight)\b')
ORIGINAL = re.compile(r'\b(?:original soundtrack|ost|soundtrack|banda sonora)\b')

# --- obras conocidas (juegos, anime, películas) (25-10-2026, queja: "canta Clea de Expedition 33" cantó a otra
# artista llamada Clea). Si el pedido nombra la obra, se busca "<tema> <obra>", se prefieren resultados de la obra o
# de sus autores y se castiga a artistas ajenos que solo coinciden en el nombre. 'alias' = como lo escribe Whisper
# (normalizado: sin tildes ni signos). 'cantadas' = temas CON voz, para ofrecer uno si el pedido es instrumental.
OBRAS = {
    'expedition 33': {
        'nombre': 'Clair Obscur: Expedition 33',
        'buscar': 'Clair Obscur Expedition 33',
        'alias': ['clair obscur expedition 33', 'clair obscure expedition 33', 'expedition 33', 'expedition33',
                  'expedicion 33', 'expedition treinta y tres', 'expedicion treinta y tres', 'expedition thirty three',
                  'clair obscur', 'clair obscure', 'claire obscure', 'claire obscur', 'clear obscure', 'clair oscur',
                  'e33'],
        'autores': ['lorien testard', 'alice duport percier'],
        'voces': ['alice duport percier', 'victor borba', 'ben starr', 'axelle verner'],
        'cantadas': ['Lumière', 'Alicia', "Une vie à t'aimer", 'Sciel', 'Lune', 'Maelle', 'Clea', 'Renoir',
                     'Paintress', 'Clair-Obscur'],
        # pedido -> tema cantado del mismo personaje ("Simon, The Divergent Star" es instrumental; la fase 2 de
        # Simon, "We Lost", tiene voz)
        'cantada_para': {'simon': 'We Lost'},
    },
}
_OBRA_RELLENO = re.compile(r'\b(?:de|del) (?:el |la |los )?(?:video ?juego|juego|game|anime|pelicula|peli|serie)\b')


def obra_de(texto):
    """Texto (pedido, título o artista) -> (clave de OBRAS, alias encontrado) o (None, '')."""
    t = _norm(texto)
    mejor = (None, '')
    for clave, o in OBRAS.items():
        for a in o['alias'] + o['autores']:
            if re.search(r'\b%s\b' % re.escape(a), t) and len(a) > len(mejor[1]):
                mejor = (clave, a)
    return mejor


def tema_sin_obra(nucleo, alias):
    """"clea de expedition 33" -> "clea"; "simon del juego clair obscur ost" -> "simon"."""
    q = _OBRA_RELLENO.sub(lambda m: m.group(0).split()[0], nucleo)
    q = re.sub(r'\b%s\b' % re.escape(alias), ' ', q)
    q = re.sub(r'\b(?:ost|soundtrack|banda sonora|original)\b', ' ', q)
    q = re.sub(r'\s+', ' ', q).strip()
    q = re.sub(r'(?:^| )(?:de|del|from|by)$', '', q).strip()
    q = re.sub(r'^(?:(?:la|el|de|del) )+', '', q).strip()
    return q


def cantada_de(clave, excluir=()):
    """Un tema CON voz de la obra que no sea el pedido -> {'titulo', 'consulta'} o None."""
    o = OBRAS.get(clave)
    if not o:
        return None
    fuera = {_norm(x) for x in excluir if x}
    propias = [t for k, t in o.get('cantada_para', {}).items()
               if any(re.search(r'\b%s\b' % re.escape(k), f) for f in fuera)]
    for t in propias + o['cantadas']:
        nt = _norm(t)
        if not any(nt == f or re.search(r'\b%s\b' % re.escape(nt), f) for f in fuera):
            return {'titulo': t, 'consulta': '%s de %s' % (t, o['nombre'])}
    return None


def _de_la_obra(c, clave):
    """True si el candidato es de la obra (título, álbum o artista la nombran, o es de sus autores)."""
    o = OBRAS[clave]
    todo = _norm(' '.join(str(c.get(k) or '') for k in ('titulo', 'artista', 'album')))
    return any(re.search(r'\b%s\b' % re.escape(a), todo) for a in o['alias'] + o['autores'])

# limpiar el título para decirlo ("Voy a cantar 'X'")
_ADORNOS = re.compile(
    r'\s*[\(\[【「](?:[^\)\]】」]*?(?:official|oficial|audio|video|lyric|letra|mv|pv|hd|hq|4k|1080p|720p|remaster|'
    r'visualizer|sub\.?|subtitulad|color coded|romaji|eng|español|espanol)[^\)\]】」]*)[\)\]】」]', re.I)


def titulo_limpio(titulo, artista=''):
    t = _ADORNOS.sub('', str(titulo or '')).strip()
    t = re.sub(r'\s*[|｜]\s*.*$', '', t).strip() or t           # "X | canal | otra cosa"
    t = re.sub(r'\s+', ' ', t).strip(' -–—·')
    a = str(artista or '').strip()
    if a and t.lower().startswith(a.lower() + ' - '):            # "Metallica - Enter Sandman" -> "Enter Sandman"
        t = t[len(a) + 3:].strip()
    return t or str(titulo or '')


def es_cancion(titulo):
    """False si el título es de un video que no es canción (guía, tutorial, gameplay...)."""
    return not NO_CANCION.search(_norm(titulo))


def preparar_consulta(consulta):
    """Pedido -> (núcleo para buscar, palabras a calzar, intención: 'intro'|'final'|'jefe'|'')."""
    q = _norm(consulta)
    q = _OBRA_RELLENO.sub(lambda m: m.group(0).split()[0], q)     # "simon del juego X" -> "simon del X"
    q = re.sub(r'^(?:la |el |una |un )?(?:cancion|tema|musica|ost|soundtrack|banda sonora)(?: principal)? '
               r'(?:de |del )(?:la |el )?', '', q).strip() or q
    intencion = 'intro' if INTRO.search(q) else 'final' if FINAL.search(q) else 'jefe' if JEFE.search(q) else ''
    nucleo = q
    if intencion == 'intro':
        nucleo = INTRO.sub(' ', q)
    elif intencion == 'final':
        nucleo = FINAL.sub(' ', q)
    nucleo = re.sub(r'^(?:(?:la|el|de|del) )+', '', re.sub(r'\s+', ' ', nucleo).strip()).strip() or q
    palabras = [w for w in nucleo.split() if w not in RELLENO]
    if not palabras:
        palabras = nucleo.split()
    return nucleo, palabras, intencion


def partes(nucleo):
    """"gurenge de demon slayer" -> (['gurenge'], ['demon', 'slayer']): canción y contexto (artista, juego, anime).
    Sin " de ": (palabras, [])."""
    m = re.match(r'^(.+?) (?:de|del|by|from) (.+)$', nucleo)
    if not m:
        return [w for w in nucleo.split() if w not in RELLENO], []
    can = [w for w in m.group(1).split() if w not in RELLENO]
    ctx = [w for w in m.group(2).split() if w not in RELLENO]
    return (can, ctx) if can and ctx else ([w for w in nucleo.split() if w not in RELLENO], [])


def _calza(palabra, tokens):
    if palabra in tokens:
        return True
    if len(palabra) >= 5:
        return any(len(t) >= 4 and _ratio(palabra, t) >= 82 for t in tokens)
    return False


def _cobertura(palabras, texto):
    if not palabras:
        return 0.0
    tokens = set(texto.split())
    return sum(1 for w in palabras if _calza(w, tokens)) / len(palabras)


def puntuar(c, nucleo, palabras, intencion, pedido_norm='', max_seg=MAX_SEG):
    """Pone c['puntaje'], c['cobertura'], c['descartado'] (motivo o '')."""
    t = _norm(c.get('titulo'))
    a = _norm(c.get('artista'))
    al = _norm(c.get('album'))
    todo = ' '.join(x for x in (t, a, al) if x)
    seg = c.get('segundos')
    c['descartado'] = ''
    m = NO_CANCION.search(t)
    if m and not NO_CANCION.search(pedido_norm):
        c['descartado'] = 'no es canción ("%s")' % m.group(0)
    elif not seg:
        c['descartado'] = 'no se sabe cuánto dura'
    elif seg < MIN_SEG:
        c['descartado'] = 'muy corta (%d s)' % seg
    elif seg > max_seg:
        c['descartado'] = 'muy larga (%d:%02d)' % (seg // 60, seg % 60)
    cob = _cobertura(palabras, todo)
    cob_t = _cobertura(palabras, ' '.join(x for x in (t, a) if x))
    # "Gurenge de Demon Slayer": la canción (Gurenge) pesa más que el juego/anime/artista (Demon Slayer), que el
    # original muchas veces no nombra (LiSA - "紅蓮華 - Gurenge")
    p_can, p_ctx = partes(nucleo)
    cob_can = _cobertura(p_can, todo) if p_can else cob
    # el contexto cuenta fuera de paréntesis: "Gurenge (From "Demon Slayer")" es la marca de los covers
    sin_par = _norm(' '.join(re.sub(r'[\(\[][^\)\]]*[\)\]]', ' ', x or '') for x in
                             (c.get('titulo'), c.get('artista'), c.get('album'))))
    cob_ctx = _cobertura(p_ctx, sin_par) if p_ctx else cob_can
    p = 45 * cob_can + 15 * cob_ctx + 15 * cob_t + 0.15 * _tset(nucleo, todo)
    c['cob_cancion'], c['cob_contexto'] = round(cob_can, 2), round(cob_ctx, 2)
    if c.get('tipo') == 'song':
        p += 15
    elif MUSICA.search(t) or a.endswith(' topic'):
        p += 8
    p += max(0.0, 8 - 1.5 * c.get('rango', 9))          # lo que YouTube Music pone primero suele ser el original
    if c.get('top'):
        p += 10                                           # "Top result" de YouTube Music
    entre_parentesis = _norm(' '.join(re.findall(r'[\(\[]([^\)\]]*)[\)\]]', c.get('titulo') or '')))
    if (re.search(r'\bfrom\b|\bcover\b|\bversion\b|\bver\b', t) and not re.search(r'\bcover\b|\bversion\b', pedido_norm)
            and not ORIGINAL.search(al)):
        p -= 8                                            # "X (From "Juego")", "(Cover)": casi siempre de otro
    elif p_ctx and c.get('tipo') == 'song' and _cobertura(p_ctx, entre_parentesis) >= 0.5:
        p -= 8                                            # "Gurenge (Demon Slayer Theme)": canal de covers
    if c.get('tipo') == 'song' and seg and seg < 120 and not intencion:
        p -= 4                                            # versión corta de TV (1:30)
    if ORIGINAL.search(al) or ORIGINAL.search(t) or a.endswith(' topic'):
        p += 4
    if intencion == 'intro' and PALABRAS_INTRO.search(t):
        p += 12
    elif intencion == 'final' and PALABRAS_FINAL.search(t):
        p += 12
    elif intencion == 'jefe' and PALABRAS_JEFE.search(t):
        p += 6
    sin_voz = SIN_VOZ.search(t) and not SIN_VOZ.search(pedido_norm)
    otra = OTRA_VERSION.search(t + ' ' + a) and not OTRA_VERSION.search(pedido_norm)
    if sin_voz:
        p -= 30
    elif otra:
        p -= 12
    if seg and seg < MIN_SEG_BUENO:
        p -= 6
    if seg and seg > MAX_SEG_BUENO:
        p -= 6
    c['puntaje'] = round(p, 1)
    c['cobertura'] = round(cob, 2)
    c['sin_voz'] = bool(sin_voz)
    return c


def _segundos(d):
    s = d.get('duration_seconds') or d.get('duration')
    if isinstance(s, (int, float)):
        return int(s)
    if isinstance(s, str) and re.match(r'^\d+(?::\d+){1,2}$', s):
        n = 0
        for x in s.split(':'):
            n = n * 60 + int(x)
        return n
    return None


def _ytmusic():
    from ytmusicapi import YTMusic
    return YTMusic(location='CL')          # ojo: language="es" rompe el filtro de canciones (ver musica.py)


def _buscar_ytmusic(yt, q, filtro, cands, vistos, limite=10):
    """filtro 'songs' | 'videos' | None (sin filtro: solo se usa el "Top result", que marca top=True)."""
    if filtro is None:
        for r in (yt.search(q, limit=5) or [])[:3]:
            if r.get('category') == 'Top result' and r.get('resultType') in ('song', 'video') and r.get('videoId'):
                previo = next((c for c in cands if c['id'] == r['videoId']), None)
                if previo:
                    previo['top'] = True
                    continue
                _agregar(r, 'song' if r.get('resultType') == 'song' else 'video', 0, cands, vistos, top=True)
        return
    for i, r in enumerate((yt.search(q, filter=filtro, limit=limite) or [])[:limite]):
        vid = r.get('videoId')
        if not vid:
            continue
        if vid in vistos:
            previo = next((c for c in cands if c['id'] == vid), None)
            if previo:
                previo['rango'] = min(previo.get('rango', 9), i)
            continue
        _agregar(r, 'song' if filtro == 'songs' else 'video', i, cands, vistos)


def _agregar(r, tipo, rango, cands, vistos, top=False):
    vistos.add(r['videoId'])
    cands.append({'id': r['videoId'], 'titulo': r.get('title') or '',
                  'artista': ', '.join(x.get('name', '') for x in r.get('artists') or [] if x.get('name')),
                  'album': ((r.get('album') or {}).get('name') or '') if isinstance(r.get('album'), dict) else '',
                  'segundos': _segundos(r), 'tipo': tipo, 'rango': rango, 'top': top})


def _buscar_ytdlp(q, cands, vistos, n=10):
    import yt_dlp
    with yt_dlp.YoutubeDL({'quiet': True, 'no_warnings': True, 'extract_flat': True, 'socket_timeout': 30,
                           'retries': 3}) as ydl:
        res = ydl.extract_info('ytsearch%d:%s' % (n, q), download=False)
    for i, e in enumerate((res or {}).get('entries') or []):
        if not e or not e.get('id') or e['id'] in vistos:
            continue
        vistos.add(e['id'])
        cands.append({'id': e['id'], 'titulo': e.get('title') or '', 'artista': e.get('channel') or e.get('uploader') or '',
                      'album': '', 'segundos': _segundos(e), 'tipo': 'video', 'rango': i})


def _seguro(c, palabras):
    if c.get('descartado') or c.get('sin_voz') or c.get('ajena'):
        return False                     # ajena: se pidió una obra y esto no es de ella (Clea != Clea de E33)
    falta = round((1 - c['cobertura']) * len(palabras))
    if c['cobertura'] >= 0.99 or (len(palabras) >= 4 and falta <= 1):
        return True
    # la canción calza entera y es lo que YouTube Music pone arriba (el original no nombra el anime/juego)
    return (c.get('cob_cancion', 0) >= 0.99 and c.get('cob_contexto', 0) < 0.99
            and (c.get('top') or (c.get('tipo') == 'song' and c.get('rango', 9) <= 1)))


def elegir(consulta, revisar=None, detalle=False):
    """Pedido -> dict {id, titulo, titulo_limpio, artista, segundos, tipo, puntaje, cobertura, seguro} o None si no
    hay nada que sea canción. revisar(): se llama entre búsquedas (cantar.py la usa para cancelar).
    detalle=True agrega 'candidatos' (para las pruebas). Lanza Exception si no hay internet."""
    revisar = revisar or (lambda: None)
    pedido_norm = _norm(consulta)
    nucleo, palabras, intencion = preparar_consulta(consulta)
    obra, alias = obra_de(nucleo)                    # "de Expedition 33", "del juego Clair Obscur"
    tema = tema_sin_obra(nucleo, alias) if obra else ''
    if obra and not tema and not intencion:          # "canta la canción de Expedition 33": su tema más conocido
        tema = _norm(OBRAS[obra]['cantadas'][0])
        nucleo = '%s de %s' % (tema, nucleo)
        palabras = [w for w in nucleo.split() if w not in RELLENO]
    max_seg = MAX_SEG + 60 if obra else MAX_SEG     # "Une vie à t'aimer" dura 11 min
    cands, vistos = [], set()
    errores = []
    yt = None
    try:
        yt = _ytmusic()
    except Exception as e:
        errores.append(e)

    def buscar(q, filtros=('songs', 'videos', None)):
        for f in filtros:
            if f is None and yt is None:
                continue
            if yt is not None:
                try:
                    _buscar_ytmusic(yt, q, f, cands, vistos)
                    continue
                except Exception as e:
                    errores.append(e)
            if f == 'videos' or (yt is None and f == 'songs'):
                try:
                    _buscar_ytdlp(q, cands, vistos)
                except Exception as e:
                    errores.append(e)
            revisar()

    def ranking():
        for c in cands:
            puntuar(c, nucleo, palabras, intencion, pedido_norm, max_seg)
            c['ajena'] = False
            if obra and not c['descartado']:
                if _de_la_obra(c, obra):
                    c['puntaje'] = round(c['puntaje'] + 20, 1)
                    if any(re.search(r'\b%s\b' % re.escape(v), _norm(c.get('artista')))
                           for v in OBRAS[obra].get('voces', [])):
                        c['puntaje'] = round(c['puntaje'] + 6, 1)     # tema cantado (acredita a la cantante)
                else:
                    c['puntaje'] = round(c['puntaje'] - 25, 1)        # otro artista que solo coincide en el nombre
                    c['ajena'] = True
        # el artista original suele salir nombrado en los títulos de los demás videos ("Gurenge - LiSA",
        # "Demon Slayer OP | Lisa"): +5 por cada uno (hasta +15); los canales de covers casi nunca
        titulos = [_norm(c.get('titulo')) for c in cands]
        for c in cands:
            art = _norm(re.sub(r'\s*-\s*Topic$', '', (c.get('artista') or '').split(',')[0]))
            if c['tipo'] == 'song' and len(art) >= 3 and not c['descartado']:
                n = sum(1 for t, o in zip(titulos, cands) if o is not c and re.search(r'\b%s\b' % re.escape(art), t))
                c['puntaje'] = round(c['puntaje'] + min(15, 5 * n), 1)
        return sorted(cands, key=lambda c: (bool(c['descartado']), -c['puntaje']))

    if intencion == 'intro':
        buscar(nucleo + ' main theme', ('songs',))
        buscar(nucleo + ' opening')
    elif intencion == 'final':
        buscar(nucleo + ' ending')
    elif obra and tema:
        o = OBRAS[obra]
        buscar(tema + ' ' + o['buscar'])                         # "clea clair obscur expedition 33"
        buscar(tema + ' ' + o['autores'][0], ('songs',))         # "clea lorien testard"
    else:
        buscar(nucleo)
        p_can, p_ctx = partes(nucleo)
        if p_ctx and len(' '.join(p_can)) >= 4:
            buscar(' '.join(p_can), ('songs',))      # "gurenge" a secas: trae el original (LiSA), sin el anime
    revisar()
    orden = ranking()
    if not orden or not _seguro(orden[0], palabras):
        extra = nucleo + ' ost' if intencion != 'jefe' else nucleo + ' theme'
        if intencion in ('intro', 'final'):
            extra = nucleo
        buscar(extra)
        revisar()
        orden = ranking()
    if not cands and errores:
        raise errores[-1]
    vivos = [c for c in orden if not c['descartado']]
    if not vivos:
        return {'candidatos': orden} if detalle else None
    mejor = dict(vivos[0])
    mejor['seguro'] = _seguro(mejor, palabras)
    mejor['titulo_limpio'] = titulo_limpio(mejor['titulo'], mejor['artista'])
    mejor['artista_limpio'] = re.sub(r'\s*-\s*Topic$', '', mejor.get('artista') or '').strip()
    mejor['obra'] = obra or obra_de(' '.join(str(mejor.get(k) or '') for k in ('titulo', 'artista', 'album')))[0]
    if not mejor['seguro'] and mejor['cobertura'] < 0.34:
        mejor['nada'] = True             # ni la mitad del pedido: no vale la pena ni preguntar
    if detalle:
        mejor['candidatos'] = orden
    return mejor


def consulta_de(c):
    """Consulta que vuelve a encontrar exactamente este candidato (para "sí" a "¿Te sirve Y?")."""
    return ('%s %s' % (c.get('titulo_limpio') or c.get('titulo') or '', c.get('artista_limpio') or '')).strip()
