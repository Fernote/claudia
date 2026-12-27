"""Guardar frases de un anime (12-11, idea 13, _antes_frases_anime; 0 tokens).

Mientras ves anime en Brave (Crunchyroll, Netflix, YouTube, AnimeFLV...): "Claude, guarda esta frase" guarda la frase
japonesa que acabas de oír con el anime, el capítulo y el minuto en memoria\\frases_anime.jsonl. Fuentes, en orden:
 (a) subtítulos japoneses visibles en la página (extensión de Brave, acción de solo lectura 'subtitulo');
 (b) la frase oída: Whisper (el de Claudia; jugando pasa solo a la CPU) en japonés sobre los últimos ~16 s de lo que
 sonó en los parlantes (oido_anime.py, WASAPI loopback, solo mientras suena un video);
 (c) la última lectura de "¿qué dice esto?" (que_dice.py), si fue hace poco.
Título y capítulo: del título del video/pestaña (parse simple, estilo Anitomy). Romaji con lectura_ja.py y
traducción con el traductor gratis de traducir_ja.py (si el subtítulo visible está en español, ese se guarda aparte).
Por voz: "¿qué frases guardé?", "léeme una frase guardada", "repásame las frases de <anime>", "borra la última frase".
Config "frases_anime" (true). Lo usa funciones_dia.py (_frases_anime*). Prueba: pruebas\\prueba_frases_anime.py.
"""
import datetime as dt
import difflib
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'frases_anime.jsonl')
BORRADAS = os.path.join(BASE, 'memoria', 'frases_anime_borradas.jsonl')
CARPETA_OIDO = os.path.join(BASE, 'tmp', 'frases_anime')
MUSICA_VIVA = os.path.join(BASE, 'tmp', 'musica.json')
OIDO_PY = os.path.join(BASE, 'oido_anime.py')

AUDIO_S = 16.0             # cuánto audio se pide al oído
MARGEN_ORDEN_S = 3.0       # lo que empezó en los últimos 3 s antes de la orden sonó mientras le hablabas: no cuenta
MAX_FRASE_S = 9.0          # tope del trozo guardado
QUE_DICE_VALE_S = 600      # (c) una lectura de "¿qué dice esto?" vale 10 min
OIDO_CERRAR_S = 180        # sin video sonando 3 min: el oído se cierra

FRASE_APAGADA = 'Guardar frases del anime está apagado en la configuración.'
FRASE_DISTANCIA = 'Eso es del anime que suena en el PC: pídemelo desde el PC.'
FRASE_SIN_FRASE = ('No alcancé a sacar una frase en japonés: no vi subtítulos japoneses ni entendí lo que sonó. '
                   'Pídemelo justo después de la frase.')
FRASE_SIN_OIDO = ('No vi subtítulos japoneses y todavía no estaba escuchando el anime (empiezo cuando suena un video '
                  'en Brave). Desde ahora escucho: pídemelo de nuevo en la próxima frase.')
FRASE_NINGUNA = 'Todavía no guardas frases de anime. Mientras ves uno, dime "Claude, guarda esta frase".'

# 04-12: frases célebres de animes conocidos (japonés intermedio-avanzado, nada básico). Mismo formato que las
# guardadas (ja, romaji, es, anime) + quien. Se usan solo si todavía no guardas frases propias ("léeme una frase",
# "repásame las frases"); nunca se mezclan con memoria\frases_anime.jsonl. Ver clasica().
FRASES_CLASICAS = [
    {'ja': '人は何かの犠牲なしに何も得ることはできない。何かを得るためには、同等の代価が必要になる。',
     'romaji': 'Hito wa nanika no gisei nashi ni nani mo eru koto wa dekinai. Nanika wo eru tame ni wa, '
               'doutou no daika ga hitsuyou ni naru.',
     'es': 'Nadie puede obtener nada sin sacrificar algo. Para obtener algo, hay que pagar un precio equivalente.',
     'anime': 'Fullmetal Alchemist: Brotherhood', 'quien': 'Alphonse Elric'},
    {'ja': 'まっすぐ自分の言葉は曲げねぇ。それがオレの忍道だ！',
     'romaji': 'Massugu jibun no kotoba wa magenee. Sore ga ore no nindou da!',
     'es': 'Nunca me retracto de lo que digo. ¡Ese es mi camino ninja!',
     'anime': 'Naruto', 'quien': 'Naruto Uzumaki'},
    {'ja': 'この世界は残酷だ。そして…とても美しい。',
     'romaji': 'Kono sekai wa zankoku da. Soshite... totemo utsukushii.',
     'es': 'Este mundo es cruel. Y aun así... es muy hermoso.',
     'anime': 'Shingeki no Kyojin', 'quien': 'Mikasa Ackerman'},
    {'ja': '人間の寿命は短いってわかっていたのに…なんでもっと知ろうと思わなかったんだろう。',
     'romaji': 'Ningen no jumyou wa mijikai tte wakatte ita no ni... nande motto shirou to omowanakatta n darou.',
     'es': 'Sabía que la vida de los humanos es corta... ¿por qué no quise conocerlo mejor?',
     'anime': 'Sousou no Frieren', 'quien': 'Frieren'},
    {'ja': '美しく最期を飾りつける暇があるなら、最後まで美しく生きようじゃねーか。',
     'romaji': 'Utsukushiku saigo wo kazaritsukeru hima ga aru nara, saigo made utsukushiku ikiyou ja nee ka.',
     'es': 'Si tienes tiempo para adornar un final hermoso, mejor vive con belleza hasta el final.',
     'anime': 'Gintama', 'quien': 'Gintoki Sakata'},
    {'ja': '歌はいいね。歌は心を潤してくれる。リリンの生み出した文化の極みだよ。',
     'romaji': 'Uta wa ii ne. Uta wa kokoro wo uruoshite kureru. Ririn no umidashita bunka no kiwami da yo.',
     'es': 'Las canciones son buenas. Le dan vida al corazón. Son la cumbre de la cultura que crearon los lilim.',
     'anime': 'Neon Genesis Evangelion', 'quien': 'Kaworu Nagisa'},
    {'ja': '道草を楽しめ。大いにな。ほしいものより大切なものが、きっとそっちに転がってる。',
     'romaji': 'Michikusa wo tanoshime. Ooi ni na. Hoshii mono yori taisetsu na mono ga, kitto socchi ni '
               'korogatteru.',
     'es': 'Disfruta los desvíos del camino. Y harto. Ahí seguro hay cosas más importantes que lo que andas buscando.',
     'anime': 'Hunter x Hunter', 'quien': 'Ging Freecss'},
    {'ja': '人はいつ死ぬと思う？…人に忘れられた時さ。',
     'romaji': 'Hito wa itsu shinu to omou? ... Hito ni wasurareta toki sa.',
     'es': '¿Cuándo crees que muere una persona? ...Cuando la gente la olvida.',
     'anime': 'One Piece', 'quien': 'Dr. Hiluluk'},
    {'ja': 'これも運命石の扉（シュタインズ・ゲート）の選択だ。',
     'romaji': 'Kore mo Shutainzu Geeto no sentaku da.',
     'es': 'Esto también es la elección de la Steins;Gate.',
     'anime': 'Steins;Gate', 'quien': 'Rintarou Okabe'},
    {'ja': '俺が信じるお前でもない。お前が信じる俺でもない。お前が信じる…お前を信じろ！',
     'romaji': 'Ore ga shinjiru omae demo nai. Omae ga shinjiru ore demo nai. Omae ga shinjiru... omae wo shinjiro!',
     'es': 'No creas en el tú en que yo creo, ni en el yo en que tú crees. ¡Cree en el tú... en que tú crees!',
     'anime': 'Tengen Toppa Gurren Lagann', 'quien': 'Kamina'},
]

_SITIOS = (r'crunchyroll|netflix|youtube|animeflv|jkanime|anime ?av1|monoschinos|tioanime|latanime|animelatinohd|'
           r'prime video|amazon|disney\+?|hidive|bilibili|niconico|nicovideo|max|hbo max|star\+?|pluto ?tv|'
           r'brave|google chrome|ver online|online gratis|sub espa[nñ]ol|subtitulado|hd')


# ------------------------------------------------------------------ texto
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    t = re.sub(r'^(?:(?:oye|hey|ya)\s+)?(?:claude|claudia|claude|claude|claude)\b\s*', '', t.strip())
    t = re.sub(r'\b(?:por favor|porfa|porfis)\b', ' ', t)
    t = re.sub(r'\s+(?:claude)$', '', t.strip())
    return re.sub(r'\s+', ' ', t).strip()


def tiene_japones(t):
    return bool(re.search(r'[぀-ヿ㐀-鿿ｦ-ﾟ]', str(t or '')))


# ------------------------------------------------------------------ entender (puro)
_FRASE = r'(?:frase|linea|oracion|dialogo|cita|parte|frase del anime|frase en japones|linea del anime)'
_ESTA = r'(?:esta|esa|la|aquella|la ultima)'
_RE_GUARDAR = re.compile(
    r'^(?:puedes |podrias )?(?:guarda|guardame|guardar|guardemos|anota|anotame|apunta|apuntame|salva)\s+'
    r'(?:' + _ESTA + r'\s+' + _FRASE + r'(?:\s+(?:que (?:dijo|dijeron|acaba de decir|acaban de decir|dicen|dice)|'
    r'del anime|del capitulo|en japones))?'
    r'|lo que (?:dijo|dijeron|acaba de decir|acaban de decir|dice el anime|dijo el personaje)(?: en japones)?)$')
_RE_LISTAR = re.compile(
    r'^(?:que|cuales|cuantas)\s+frases\s+(?:del anime\s+|de anime\s+)?(?:guarde|he guardado|tengo guardadas|'
    r'me guardaste|llevo guardadas|guardamos)(?:\s+(?:hoy|del anime|de anime))?$|'
    r'^(?:mis|las)\s+frases\s+(?:guardadas|del anime|de anime)$|'
    r'^(?:dime|muestrame|lista|listame)\s+(?:mis|las)\s+frases\s+(?:guardadas|del anime|de anime|que guarde)$')
_RE_UNA = re.compile(
    r'^(?:leeme|lee|dime|recitame|repiteme|quiero oir)\s+(?:una|otra)\s+(?:de mis\s+)?frases?\s+'
    r'(?:guardadas?|del anime|de anime|de las guardadas|que guarde)$|'
    r'^(?:una|otra)\s+frase\s+(?:guardada|del anime)$')
_RE_REPASO = re.compile(
    r'^(?:repasame|repasa|repasemos|repaso de|repasar|quiero repasar|haz un repaso de|hagamos un repaso de)\s+'
    r'(?:las\s+|mis\s+)?frases(?:\s+(?:guardadas|del anime|de anime))?(?:\s+(?:de|del)\s+(?P<anime>.{2,60}))?$')
_RE_BORRAR = re.compile(
    r'^(?:borra|borrame|elimina|eliminame|quita|quitame|saca)\s+(?:la\s+)?ultima\s+frase'
    r'(?:\s+(?:guardada|que guarde|del anime|de anime))?$')


def entender(texto):
    """('guardar'|'listar'|'una'|'borrar', None) | ('repasar', anime | None) | None."""
    n = normalizar(texto)
    if not n or len(n.split()) > 16:
        return None
    if _RE_GUARDAR.match(n):
        return ('guardar', None)
    if _RE_LISTAR.match(n):
        return ('listar', None)
    if _RE_UNA.match(n):
        return ('una', None)
    m = _RE_REPASO.match(n)
    if m:
        a = (m.group('anime') or '').strip()
        a = re.sub(r'^(?:el anime|anime|la serie)\s+', '', a).strip()
        return ('repasar', a or None)
    if _RE_BORRAR.match(n):
        return ('borrar', None)
    return None


# ------------------------------------------------------------------ título y capítulo (parse simple)
_RE_SUFIJO = re.compile(r'\s*[-|–—:·]\s*(?:' + _SITIOS + r')(?:\s*[-|–—]\s*.*)?$', re.I)
_RE_EP = re.compile(
    r'(?:\b(?:episodio|episode|ep|eps|capitulo|cap[ií]tulo|cap|chapter)\.?\s*#?\s*(?P<a>\d{1,4})'
    r'|\bS(?P<s1>\d{1,2})\s*[:.]?\s*E(?P<b>\d{1,4})\b'
    r'|\bT(?P<s2>\d{1,2})\s*[:.]\s*E(?P<c>\d{1,4})\b'
    r'|第\s*(?P<d>\d{1,4})\s*[話回]'
    r'|\bE(?P<e>\d{1,4})\b'
    r'|\s[-–—]\s*(?P<f>\d{1,4})(?:v\d)?(?=\s|$|[\s\]\[(])'
    r'|#(?P<g>\d{1,4})\b)', re.I)
_RE_TEMP = re.compile(r'\b(?:season|temporada|temp)\.?\s*(?P<a>\d{1,2})\b|\b(?P<b>\d)(?:st|nd|rd|th)\s+season\b|'
                      r'\bS(?P<c>\d{1,2})(?=\s*[:.]?\s*E\d)|\bT(?P<d>\d{1,2})(?=\s*[:.]\s*E\d)|第(?P<e>\d)期', re.I)


def _primero(m):
    return next((int(v) for k, v in m.groupdict().items() if v and not k.startswith('s')), None) if m else None


def parse_titulo(titulo):
    """'Watch Frieren: Beyond Journey's End Episode 5 - Phantoms of the Dead - Crunchyroll' ->
 {'anime': "Frieren: Beyond Journey's End", 'temporada': None, 'capitulo': 5}. Sin dependencias."""
    t = re.sub(r'^\(\d+\)\s*', '', str(titulo or '').strip())                     # (3) notificaciones
    t = re.sub(r'\s*[-–—]\s*Brave$', '', t)
    for _ in range(3):
        t2 = _RE_SUFIJO.sub('', t).strip()
        if t2 == t:
            break
        t = t2
    t = re.sub(r'^(?:watch|ver|mirar|assistir|reproducir)\s+', '', t, flags=re.I)
    t = re.sub(r'\[[^\]]*\]|【[^】]*】', ' ', t)                          # [SubsPlease] 【MAD】
    t = re.sub(r'\((?:\d{3,4}p|sub|dub|esp|lat|cast)[^)]*\)', ' ', t, flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip()
    m = _RE_EP.search(t)
    cap = _primero(m)
    temp = _primero(_RE_TEMP.search(t))
    anime = t[:m.start()] if m else t
    anime = _RE_TEMP.sub(' ', anime)
    anime = re.sub(r'\b(?:sub|dub|espa[nñ]ol|latino|castellano|online|gratis|hd|full)\b', ' ', anime, flags=re.I)
    anime = re.sub(r'\s+', ' ', anime).strip(' -–—|:·,.')
    if not anime or anime.lower() in ('netflix', 'youtube', 'crunchyroll', 'nueva pestana', 'new tab'):
        anime = ''
    return {'anime': anime[:80], 'temporada': temp, 'capitulo': cap}


def minuto_texto(seg):
    if seg is None:
        return ''
    seg = max(0, int(seg))
    h, r = divmod(seg, 3600)
    m, s = divmod(r, 60)
    return '%d:%02d:%02d' % (h, m, s) if h else '%d:%02d' % (m, s)


# ------------------------------------------------------------------ elegir la frase del audio (Whisper)
_ALUCINA = ('ご視聴ありがとうございました', 'ご視聴ありがとうございます', 'チャンネル登録', '字幕', 'お疲れ様でした',
            'ご清聴ありがとうございました', 'おやすみなさい。おやすみなさい')


def segmento_valido(texto, no_speech=0.0, logprob=0.0):
    t = str(texto or '').strip()
    if not tiene_japones(t) or len(t) < 2:
        return False
    if any(a in t for a in _ALUCINA):
        return False
    if re.search(r'(.)\1{5,}', t):                       # ああああああ / 同じ字の繰り返し
        return False
    if no_speech > 0.65 or logprob < -1.25:
        return False
    return True


def elegir_segmentos(segs, largo_audio, t_fin_audio, t_orden, margen=MARGEN_ORDEN_S, max_s=MAX_FRASE_S):
    """segs = [(inicio, fin, texto, no_speech, logprob)] relativos al audio. La frase oída justo antes de la orden:
 el último trozo válido que empezó antes de (t_orden - margen); si es corto se le pega el anterior (pausa < 1,2 s).
 -> (texto, inicio_abs) | (None, None)."""
    corte = t_orden - margen
    validos = []
    for ini, fin, txt, ns, lp in segs:
        ini_abs = t_fin_audio - (largo_audio - ini)
        if ini_abs <= corte and segmento_valido(txt, ns, lp):
            validos.append((ini, fin, txt.strip(), ini_abs))
    if not validos:
        return None, None
    ini, fin, txt, ini_abs = validos[-1]
    if len(validos) > 1 and len(re.sub(r'[、。！？!?…\s]', '', txt)) < 7:
        p_ini, p_fin, p_txt, p_abs = validos[-2]
        if ini - p_fin < 1.2 and fin - p_ini <= max_s:
            return p_txt + txt, p_abs
    return txt, ini_abs


# ------------------------------------------------------------------ guardar y leer
def _leer(ruta=None):
    ruta = ruta or ARCHIVO
    out = []
    try:
        with open(ruta, encoding='utf-8') as f:
            for linea in f:
                linea = linea.strip()
                if linea:
                    try:
                        out.append(json.loads(linea))
                    except Exception:
                        pass
    except OSError:
        pass
    return out


def _escribir_todas(frases, ruta=None):
    ruta = ruta or ARCHIVO
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    import archivo_seguro               # 26-11: guardado seguro (mismas líneas JSON de antes)
    archivo_seguro.escribir_texto(ruta, ''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in frases))


_CANDADO = threading.Lock()


def guardar(registro, ruta=None):
    ruta = ruta or ARCHIVO
    with _CANDADO:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'a', encoding='utf-8') as f:
            f.write(json.dumps(registro, ensure_ascii=False) + '\n')
    return registro


def nuevo_registro(ja, es='', romaji='', anime='', temporada=None, capitulo=None, seg=None, fuente='', sitio='',
                   subtitulo_es='', ahora=None):
    ahora = ahora or dt.datetime.now()
    return {'id': ahora.strftime('%Y%m%d%H%M%S') + '%03d' % random.randint(0, 999), 'fecha': ahora.isoformat(
        timespec='seconds'), 'ja': str(ja).strip()[:300], 'romaji': str(romaji or '')[:400], 'es': str(es or '')[:400],
        'anime': str(anime or '')[:80], 'temporada': temporada, 'capitulo': capitulo,
        'minuto': minuto_texto(seg), 'seg': None if seg is None else int(max(0, seg)), 'fuente': fuente,
        'sitio': str(sitio or '')[:60], 'subtitulo_es': str(subtitulo_es or '')[:300], 'repasos': 0}


def todas(ruta=None):
    return _leer(ruta)


def borrar_ultima(ruta=None, borradas=None):
    """Saca la última (queda en memoria\\frases_anime_borradas.jsonl por si acaso). -> la borrada o None."""
    ruta = ruta or ARCHIVO
    with _CANDADO:
        fr = _leer(ruta)
        if not fr:
            return None
        ult = fr.pop()
        _escribir_todas(fr, ruta)
    try:
        b = borradas or os.path.join(os.path.dirname(ruta), os.path.basename(BORRADAS))
        with open(b, 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(ult, borrada=dt.datetime.now().isoformat(timespec='seconds')),
                               ensure_ascii=False) + '\n')
    except Exception:
        pass
    return ult


def marcar_repaso(ids, ruta=None):
    ruta = ruta or ARCHIVO
    ids = set(ids)
    with _CANDADO:
        fr = _leer(ruta)
        for x in fr:
            if x.get('id') in ids:
                x['repasos'] = int(x.get('repasos') or 0) + 1
                x['ultimo_repaso'] = dt.date.today().isoformat()
        _escribir_todas(fr, ruta)


def de_anime(frases, nombre):
    """Las frases de ese anime (nombre dicho a voz: parecido, sin tildes)."""
    q = normalizar(nombre)
    if not q:
        return list(frases)
    out = []
    for x in frases:
        a = normalizar(x.get('anime', ''))
        if not a:
            continue
        if q in a or a in q or difflib.SequenceMatcher(None, q, a).ratio() >= 0.6 or \
                any(difflib.SequenceMatcher(None, q, w).ratio() >= 0.7 for w in a.split() if len(w) > 3):
            out.append(x)
    return out


def para_repasar(frases, n=1):
    """Las menos repasadas primero (y entre iguales, al azar)."""
    lista = list(frases)
    random.shuffle(lista)
    lista.sort(key=lambda x: int(x.get('repasos') or 0))
    return lista[:n]


_ULTIMAS_CLASICAS = []


def clasica(n=1):
    """04-12: n frases célebres de FRASES_CLASICAS al azar, sin repetir las últimas 5 dichas (copias)."""
    libres = [x for x in FRASES_CLASICAS if x['ja'] not in _ULTIMAS_CLASICAS] or list(FRASES_CLASICAS)
    sel = random.sample(libres, min(max(1, n), len(libres)))
    for x in sel:
        _ULTIMAS_CLASICAS.append(x['ja'])
    del _ULTIMAS_CLASICAS[:-5]
    return [dict(x) for x in sel]


def intro_clasica(x, primera=True):
    """'Todavía no guardas frases tuyas. Te leo una célebre, de Kamina:'."""
    q = (', de %s' % x['quien']) if x.get('quien') else ''
    return ('Todavía no guardas frases tuyas. Te leo una célebre%s:' % q) if primera else ('Otra, de %s:' % x['quien']
                                                                                           if x.get('quien') else 'Otra:')


def donde(x, corto=False):
    """'Frieren, capítulo 5, minuto 12:34' (lo que se sepa)."""
    p = []
    if x.get('anime'):
        p.append(x['anime'])
    if x.get('capitulo') is not None:
        p.append(('cap. %s' if corto else 'capítulo %s') % x['capitulo'])
    if x.get('minuto') and not corto:
        p.append('minuto %s' % x['minuto'])
    return ', '.join(p)


def resumen(frases):
    if not frases:
        return FRASE_NINGUNA
    cuenta = {}
    for x in frases:
        k = (x.get('anime') or 'sin nombre').split(': ')[0].strip() or 'sin nombre'   # "Frieren: Beyond..." = Frieren
        cuenta[k] = cuenta.get(k, 0) + 1
    top = sorted(cuenta.items(), key=lambda kv: -kv[1])[:4]
    det = ', '.join('%d de %s' % (n, a) for a, n in top)
    n = len(frases)
    return 'Tienes %d frase%s guardada%s: %s.' % (n, '' if n == 1 else 's', '' if n == 1 else 's', det)


def partes_frase(x, intro=''):
    """[(español, japonés)] para _decir_partes_ja: el japonés suena con la voz japonesa (globo: japonés + romaji +
 español) y lo demás en español."""
    out = []
    if intro:
        out.append((intro, ''))
    es = x.get('es') or x.get('romaji') or 'Esta frase.'
    out.append(('«%s»' % es.rstrip('.') if x.get('es') else es, x.get('ja', '')))
    d = donde(x)
    if d:
        out.append(('De %s.' % d, ''))
    return out


def texto_plano(x, intro=''):
    s = (intro + ' ') if intro else ''
    s += '%s' % x.get('ja', '')
    if x.get('romaji'):
        s += ' (%s)' % x['romaji']
    if x.get('es'):
        s += ': «%s»' % x['es'].rstrip('.')
    d = donde(x)
    return s + ('. De %s.' % d if d else '.')


# ------------------------------------------------------------------ romaji y traducción (0 tokens)
def romaji(ja):
    try:
        import lectura_ja
        return lectura_ja.romaji(ja) or ''
    except Exception:
        return ''


def traducir(ja):
    try:
        import que_dice
        return que_dice.traducir(ja) or ''
    except Exception:
        return ''


# ------------------------------------------------------------------ ¿suena un video? (tmp\musica.json de Claudia)
def video_sonando(ahora=None, ruta=None):
    ahora = ahora or time.time()
    try:
        with open(ruta or MUSICA_VIVA, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return False
    return bool(d.get('sonando')) and not d.get('musica') and ahora - float(d.get('t') or 0) < 120


# ------------------------------------------------------------------ 04-12: ¿el video que suena es anime?
# Queja 04-12 02:30 ("sigue escuchando videos"): el oído se abría con CUALQUIER video (un YouTube en español) y en
# claudia.log salía "Frases del anime: escucho el video". Ahora solo con anime de verdad: sitio de anime (Crunchyroll,
# AnimeFLV, JKAnime...) en el título del video o de las ventanas de Brave, título con japonés, el "modo anime" puesto
# a mano, o justo después de pedir "guarda esta frase" (OIDO_PEDIDO_S). Clave `frases_anime_solo_anime` (true).
_ANIME_SITIOS = re.compile(r'crunchyroll|animeflv|jkanime|anime ?av1|monoschinos|tioanime|latanime|animelatinohd|'
                           r'hidive|animeonegai|ani-?one|muse asia|アニメ', re.I)
ANIME_CACHE_S = 20.0
OIDO_PEDIDO_S = 1800.0     # tras "guarda esta frase" sin oído: escucha cualquier video 30 min
_ANIME = {'t': 0.0, 'v': (False, '')}


def parece_anime(titulos):
    """(bool, motivo) según los títulos (video que suena + ventanas de Brave). Puro."""
    for t in titulos or []:
        t = str(t or '')
        if not t:
            continue
        m = _ANIME_SITIOS.search(t)
        if m:
            return True, 'sitio de anime (%s)' % m.group(0)
        if tiene_japones(t):
            return True, 'título en japonés'
    return False, 'no parece anime'


def titulos_video(pc):
    """Título del video que suena (sesión multimedia de Windows) + títulos de las ventanas de Brave."""
    out = []
    if pc is None:
        return out
    try:
        e = pc.estado_medios() or {}
        v = e.get('video') or {}
        if v.get('titulo'):
            out.append(v['titulo'])
    except Exception:
        pass
    try:
        out += [t for _, t in pc._ventanas_de('brave.exe')]
    except Exception:
        pass
    return out


def anime_sonando(pc=None, manual=False, pedido=False, solo_anime=True, ahora=None, titulos=None):
    """(bool, motivo): ¿el video que suena merece abrir el oído? Con caché de ANIME_CACHE_S (lee títulos de Windows).
 titulos: lista para pruebas (sin caché)."""
    if not solo_anime:
        return True, 'cualquier video (frases_anime_solo_anime apagado)'
    if manual:
        return True, 'modo anime puesto'
    if pedido:
        return True, 'pediste guardar una frase'
    if titulos is not None:
        return parece_anime(titulos)
    ahora = ahora or time.time()
    if ahora - _ANIME['t'] < ANIME_CACHE_S:
        return _ANIME['v']
    v = parece_anime(titulos_video(pc))
    _ANIME.update(t=ahora, v=v)
    return v


# ------------------------------------------------------------------ el oído (proceso oido_anime.py)
class Oido:
    """Abre oido_anime.py mientras suena un video (y lo cierra tras OIDO_CERRAR_S sin video). pedir_audio() saca los
 últimos ~16 s como numpy float32 16 kHz."""

    def __init__(self, carpeta=CARPETA_OIDO, lanzar=None, log=None):
        self.carpeta = carpeta
        self.proc = None
        self.lanzar = lanzar
        self.log = log or (lambda m, c='g': None)
        self.ultimo_video = 0.0
        self.salio = 0.0
        self.inicio = 0.0
        self._n = int(time.time())

    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    def _abrir(self):
        os.makedirs(self.carpeta, exist_ok=True)
        args = [sys.executable, OIDO_PY, '--carpeta', self.carpeta, '--padre', str(os.getpid())]
        kw = dict(cwd=BASE, stdout=open(os.path.join(self.carpeta, 'oido.log'), 'w', encoding='utf-8'),
                  stderr=subprocess.STDOUT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if self.lanzar is not None:
            return self.lanzar(args, **kw)
        return subprocess.Popen(args, **kw)

    pedido_hasta = 0.0         # 04-12: tras "guarda esta frase" escucha cualquier video un rato (OIDO_PEDIDO_S)

    def abrir(self, pedido=False):
        if pedido:
            self.pedido_hasta = time.time() + OIDO_PEDIDO_S
        if self.vivo():
            return True
        if time.time() - self.salio < 60:
            return False
        try:
            self.proc = self._abrir()
            self.inicio = time.time()
            self.log('Frases del anime: escucho el video para poder guardar frases', 'g')
            return True
        except Exception as e:
            self.salio = time.time()
            self.log('Frases del anime: no pude abrir el oído (%s)' % str(e)[:120], 'a')
            return False

    def cerrar(self, motivo=''):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            if p.poll() is None:
                try:
                    import psutil
                    for h in psutil.Process(p.pid).children(recursive=True):
                        h.kill()
                except Exception:
                    pass
                p.terminate()
                try:
                    p.wait(timeout=2)
                except Exception:
                    pass
        except Exception:
            pass
        self.log('Frases del anime: dejo de escuchar (%s)' % motivo, 'g')

    def vuelta(self, hay_video, permitido=True, ahora=None):
        """Desde el tick: abre o cierra según haya video."""
        ahora = ahora or time.time()
        if self.proc is not None and self.proc.poll() is not None:
            self.proc = None
            self.salio = ahora
            self.log('Frases del anime: el oído se cerró solo (ver tmp\\frases_anime\\oido.log)', 'a')
        if not permitido:
            if self.vivo():
                self.cerrar('apagado')
            return
        if hay_video:
            self.ultimo_video = ahora
            if not self.vivo():
                self.abrir()
        elif self.vivo() and ahora - self.ultimo_video > OIDO_CERRAR_S:
            self.cerrar('sin video')

    def pedir_audio(self, segundos=AUDIO_S, espera=2.0):
        """-> (audio numpy, t_fin) o (None, None). El archivo de audio se borra al leerlo."""
        if not self.vivo():
            return None, None
        import numpy as np
        self._n += 1
        pid = self._n
        tmp = os.path.join(self.carpeta, 'pedido.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'id': pid, 's': segundos}, f)
        os.replace(tmp, os.path.join(self.carpeta, 'pedido.json'))
        fin = time.time() + espera
        while time.time() < fin:
            try:
                with open(os.path.join(self.carpeta, 'respuesta.json'), encoding='utf-8') as f:
                    r = json.load(f)
                if r.get('id') == pid:
                    ruta = r['ruta']
                    try:
                        audio = np.load(ruta)
                    finally:
                        try:
                            os.remove(ruta)
                        except OSError:
                            pass
                    return audio, float(r.get('t_fin') or time.time())
            except Exception:
                pass
            time.sleep(0.05)
        return None, None


def transcribir(stt, audio, rate=16000):
    """Whisper (el de Claudia) en japonés -> [(inicio, fin, texto, no_speech, logprob)]."""
    segs, _info = stt.transcribe(audio, language='ja', beam_size=5, vad_filter=True,
                                 condition_on_previous_text=False, temperature=0.0)
    out = []
    for s in segs:
        out.append((float(s.start), float(s.end), str(s.text or '').strip(),
                    float(getattr(s, 'no_speech_prob', 0.0) or 0.0), float(getattr(s, 'avg_logprob', 0.0) or 0.0)))
    return out


# ------------------------------------------------------------------ la pestaña / el video (Brave)
def leer_pestana(ext=None, pc=None):
    """{'sub', 'titulo', 'pos', 'sitio', 'necesita_recargar'} con lo que se pueda: 1) acción 'subtitulo' de la
 extensión (solo lectura); 2) sin ella: sesión multimedia de Windows (título y posición) + título de Brave."""
    r = {'sub': '', 'titulo': '', 'pos': None, 'sitio': '', 'necesita_recargar': False, 't': time.time()}
    if ext is not None:
        try:
            if ext.disponible():
                d = ext.pedir('subtitulo', {}, espera=4.0) or {}
                r['t'] = time.time()
                if d.get('ok'):
                    r['sub'] = str(d.get('sub') or '').strip()[:300]
                    r['titulo'] = str(d.get('titulo_video') or d.get('titulo') or '').strip()
                    if d.get('pos') is not None:
                        r['pos'] = float(d['pos'])
                    url = ((d.get('pestana') or {}).get('url') or '')
                    m = re.match(r'https?://(?:www\.)?([^/]+)', url)
                    r['sitio'] = m.group(1) if m else ''
                    if d.get('titulo_video') and d.get('titulo') and d['titulo_video'] != d['titulo']:
                        r['titulo_pestana'] = d['titulo']
                elif d.get('error') == 'accion_desconocida':
                    r['necesita_recargar'] = True
        except Exception:
            pass
    if pc is not None and (not r['titulo'] or r['pos'] is None):
        try:
            async def _v():
                lista = await pc._medios()
                x = pc._mejor(lista, 'video')
                if not x:
                    return None
                return x['titulo'], pc._posicion(x['s'])[0]
            v = pc._run(_v())
            if v:
                if not r['titulo']:
                    r['titulo'] = v[0] or ''
                if r['pos'] is None:
                    r['pos'] = float(v[1])
                    r['t'] = time.time()
        except Exception:
            pass
        if not r['titulo'] or not parse_titulo(r['titulo'])['capitulo']:
            try:                       # el título de la ventana de Brave (pestaña activa) trae el capítulo
                for _, t in pc._ventanas_de('brave.exe'):
                    if t and parse_titulo(t)['capitulo']:
                        r['titulo'] = t
                        break
            except Exception:
                pass
    return r
