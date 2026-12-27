"""Frases reales de ejemplo en japonés (12-11, idea 12). TODO LOCAL, sin internet y 0 tokens.

"Claude, dame un ejemplo con mairu" / "¿cómo se usa 参る?" / "frase de ejemplo con kizuna" -> 1-3 oraciones REALES
del corpus Tatoeba (CC BY 2.0 FR) con su traducción (español si existe; si no, inglés y lo avisa).

Datos: herramientas\\japones\\japones.sqlite (lo arma herramientas\\japones\\construir_datos.py una vez, desde las
descargas de Tatoeba; tabla "claves" = cada palabra en forma de diccionario de las B-lines de Jim Breen, como kanji,
hiragana y romaji normalizado). Si el archivo no está, la función se apaga sola (dice que faltan los datos).

Lo usa funciones_dia.py (_ejemplos_ja). Config: "ejemplos_ja" (true), "ejemplos_ja_cuantos" (2, 1-3).
"""
import os
import random
import re
import sqlite3
import threading
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, 'herramientas', 'japones', 'japones.sqlite')

FRASE_SIN_DATOS = 'No tengo instalado el banco de frases de ejemplo en japonés.'
FRASE_NO_HAY = 'No encontré frases de ejemplo con «%s». Prueba diciéndomela de otra forma, o con el kanji.'
FRASE_APAGADA = 'Las frases de ejemplo en japonés están apagadas en la configuración.'

_RE_JA = re.compile(r'[぀-ヿ㐀-鿿々ｦ-ﾟ]')
_RE_KANJI = re.compile(r'[㐀-鿿々]')
_LOCK = threading.Lock()
_CON = {'db': None, 'ruta': None}


# ------------------------------------------------------------------ romaji y kana
def a_hira(t):
    """Katakana -> hiragana (lo demás igual)."""
    return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in str(t or ''))


def sin_tildes(t):
    t = unicodedata.normalize('NFD', str(t or ''))
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


def norm_romaji(r):
    """Romaji comparable aunque Whisper o pykakasi lo escriban distinto: minúsculas, sin macrones ni espacios,
 vocales largas juntas (ou/oo -> o, uu -> u, ii -> i, aa -> a, ee -> e), nn -> n, m antes de b/p -> n."""
    r = sin_tildes(r).lower()
    r = re.sub(r'[^a-z]', '', r)
    r = r.replace('ou', 'o').replace('oo', 'o').replace('uu', 'u').replace('aa', 'a').replace('ii', 'i')
    r = r.replace('ee', 'e').replace('nn', 'n')
    r = re.sub(r'm(?=[bp])', 'n', r)
    return r


_KANA = {}
for _fila, _cons in (('あいうえお', ''), ('かきくけこ', 'k'), ('がぎぐげご', 'g'), ('さしすせそ', 's'),
                     ('ざじずぜぞ', 'z'), ('たちつてと', 't'), ('だぢづでど', 'd'), ('なにぬねの', 'n'),
                     ('はひふへほ', 'h'), ('ばびぶべぼ', 'b'), ('ぱぴぷぺぽ', 'p'), ('まみむめも', 'm'),
                     ('らりるれろ', 'r')):
    for _v, _k in zip('aiueo', _fila):
        _KANA[_cons + _v] = _k
_KANA.update({'ya': 'や', 'yu': 'ゆ', 'yo': 'よ', 'wa': 'わ', 'wo': 'を', 'shi': 'し', 'chi': 'ち', 'tsu': 'つ',
              'fu': 'ふ', 'ji': 'じ', 'si': 'し', 'ti': 'ち', 'tu': 'つ', 'hu': 'ふ', 'zi': 'じ', 'di': 'ぢ', 'du': 'づ',
              'je': 'じぇ', 'fa': 'ふぁ', 'fi': 'ふぃ', 'fe': 'ふぇ', 'fo': 'ふぉ', 'vu': 'ゔ'})
for _c, _k in (('k', 'き'), ('g', 'ぎ'), ('n', 'に'), ('h', 'ひ'), ('b', 'び'), ('p', 'ぴ'), ('m', 'み'), ('r', 'り')):
    for _v, _p in zip('auo', 'ゃゅょ'):
        _KANA[_c + 'y' + _v] = _k + _p
for _c, _k in (('sh', 'し'), ('ch', 'ち'), ('j', 'じ')):
    for _v, _p in zip('auo', 'ゃゅょ'):
        _KANA[_c + _v] = _k + _p
_KANA.update({'jy' + v: _KANA['j' + v] for v in 'auo'})


def romaji_a_hira(r):
    """'shouchi' -> 'しょうち', 'mairu' -> 'まいる', 'kitte' -> 'きって', 'shinbun'/'shimbun' -> 'しんぶん'.
 '' si no se puede leer entero como romaji."""
    r = sin_tildes(r).lower()
    r = re.sub(r'[^a-z]', '', r)
    out, i = '', 0
    while i < len(r):
        for largo in (3, 2, 1):
            s = r[i:i + largo]
            if s in _KANA:
                out += _KANA[s]
                i += largo
                break
        else:
            c = r[i]
            sig = r[i + 1:i + 2]
            if c == 'n' or (c == 'm' and sig in ('b', 'p', 'm')):
                out += 'ん'
                i += 1 if not (c == 'n' and sig == 'n' and r[i + 2:i + 3] not in tuple('aiueoy')) else 2
            elif sig == c or (c == 't' and sig == 'c'):
                out += 'っ'
                i += 1
            else:
                return ''
    return out


# una palabra que se puede leer como romaji Hepburn (así "excel", "discord", "temporizador" no son japonés)
_ROMAJI = re.compile(r'^(?:(?:sh|ch|ts|[kgsztdnhbpmrwjfvy])?y?[aiueo]|n|([kgstpcbdhfz])(?=\1)|t(?=ch)|m(?=[bp]))+$')
# palabras en español que también "parecen" romaji: nunca son la palabra japonesa pedida
_ES = set('''a e o u y de la el lo le los las un una uno unos unas eso esto esa ese esta este ello algo nada todo
todos toda mi mis tu tus su sus me te se yo nos ya si no mas que como cual cuando donde aqui ahi alla bien mal
nuevo nueva otra otro otros otras ese eso poder hacer tener dame dime usa uso usar usado palabra palabras frase
frases japones ejemplo ejemplos verbo verbos keigo nombre bonito bonita idea memoria hora hoy mano mesa casa gato
pero sino para pena mira mire mismo misma sola solo tema forma mejor peor nunca siempre jamas nadie alguna alguno
'''.split()) - {'keigo'}


def es_romaji(w):
    w = sin_tildes(w).lower().strip()
    return bool(w) and all(_ROMAJI.match(p) for p in w.split())


# ------------------------------------------------------------------ datos
def hay_datos(ruta=None):
    return os.path.exists(ruta or DB)


def _db(ruta=None):
    ruta = ruta or DB
    with _LOCK:
        if _CON['db'] is None or _CON['ruta'] != ruta:
            if not os.path.exists(ruta):
                return None
            _CON['db'] = sqlite3.connect('file:%s?mode=ro' % ruta.replace('\\', '/'), uri=True,
                                         check_same_thread=False)
            _CON['ruta'] = ruta
        return _CON['db']


def _cabezas(pal, db):
    """Las palabras del banco (forma de diccionario, como en las B-lines) que corresponden a lo que dijo el usuario:
 japonés tal cual o por su lectura en kana; romaji -> hiragana -> lectura (si no, romaji normalizado). Las con
 kanji primero y, entre ellas, la más usada ("mairu" -> 参る antes que マイル)."""
    pal = str(pal or '').strip()
    if _RE_JA.search(pal):
        pal = re.sub(r'\s+', '', pal)
        if db.execute('SELECT 1 FROM claves WHERE clave = ? LIMIT 1', (pal,)).fetchone():
            return [pal]
        filas = db.execute('SELECT cab, n FROM lecturas WHERE hira = ?', (a_hira(pal),)).fetchall()
    else:
        w = re.sub(r'\s+', '', sin_tildes(pal).lower())
        h = romaji_a_hira(w)
        filas = db.execute('SELECT cab, n FROM lecturas WHERE hira = ?', (h,)).fetchall() if h else []
        if not filas and norm_romaji(w):
            filas = db.execute('SELECT cab, n FROM lecturas WHERE rn = ?', (norm_romaji(w),)).fetchall()
    def nivel(cab):                                      # 0 kanji comunes (jouyou), 1 solo kana, 2 kanji raros (哩)
        ks = _RE_KANJI.findall(cab)
        if not ks:
            return 1
        for k in set(ks) - {'々'}:
            f = db.execute('SELECT grado FROM kanji WHERE k = ?', (k,)).fetchone()
            if not f or not f[0] or f[0] > 8:
                return 2
        return 0
    filas.sort(key=lambda f: (nivel(f[0]), -f[1]))
    return [f[0] for f in filas]


def _puntaje(largo, es, ver):
    """Prefiere frases de nivel intermedio: con traducción al español, revisadas y de largo medio (12-28 letras)."""
    p = 100 if es else 0
    p += 15 if ver else 0
    if largo < 7:
        p -= 45
    elif largo < 12:
        p -= (12 - largo) * 4
    elif largo > 28:
        p -= (largo - 28) * 3
    return p


def buscar(pal, n=2, azar=None, ruta=None):
    """-> (palabra en japonés como está en el banco, [{'id', 'ja', 'es', 'en'}]) con hasta n frases elegidas al azar
 entre las 15 mejores ('' si no hay traducción en ese idioma). ('', []) si no hay."""
    db = _db(ruta)
    if db is None:
        return '', []
    filas, cab = [], ''
    for cab in _cabezas(pal, db)[:3]:
        filas = db.execute('SELECT f.id, f.ja, f.es, f.en, f.largo, f.ver FROM claves c JOIN frases f ON f.id = c.frase '
                           'WHERE c.clave = ?', (cab,)).fetchall()
        if filas:
            break
    if not filas:
        cab = ''
        q = re.sub(r'\s+', '', str(pal or ''))
        if _RE_JA.search(q) and len(q) >= 2:            # una forma conjugada o una expresión: dentro del texto
            filas = db.execute('SELECT id, ja, es, en, largo, ver FROM frases WHERE ja LIKE ? LIMIT 400',
                               ('%' + q + '%',)).fetchall()
            cab = q if filas else ''
    if not filas:
        return '', []
    filas = sorted(set(filas), key=lambda f: -_puntaje(f[4], f[2], f[5]))
    mejores = filas[:15]
    con_es = [f for f in mejores if f[2]]
    if len(con_es) >= max(1, int(n)):
        mejores = con_es                                 # con traducción al español si alcanzan
    rnd = azar or random
    elegidas = rnd.sample(mejores, min(max(1, int(n)), len(mejores)))
    elegidas.sort(key=lambda f: f[4])                    # la más corta primero
    return cab, [{'id': f[0], 'ja': f[1], 'es': f[2], 'en': f[3]} for f in elegidas]


def existe(pal, ruta=None):
    """¿Hay al menos una frase con esa palabra? (para aceptar "¿cómo se usa X?" sin "en japonés")."""
    db = _db(ruta)
    return bool(db is not None and _cabezas(pal, db))


def romaji_de(pal):
    """Romaji para mostrar junto a la palabra (minúsculas)."""
    try:
        import lectura_ja
        return re.sub(r'\s+', '', (lectura_ja.romaji(pal) or '').lower())
    except Exception:
        return ''


# ------------------------------------------------------------------ voz
def normalizar(t):
    """Minúsculas, sin tildes ni signos; el japonés se conserva."""
    t = sin_tildes(str(t or '').lower())
    t = re.sub(r'[^a-z0-9ñ぀-ヿ㐀-鿿々ｦ-ﾟ ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'^(?:oye |hey |ey )?(?:claude|claude|claudia|claude|claude)\b ?', '', t).strip()


_PAL_DE = r'(?:la palabra |el verbo |la expresion |el kanji |la frase )?'
_FIN = r'(?: (?:en japones|en una frase|en una oracion|por favor|porfa|porfis|pls))*$'
_EJ = re.compile(r'^(?:(?:dame|dime|muestrame|pasame|ponme|quiero|necesito|me das|me dices|me pasas|tienes|hay|'
                 r'puedes darme|podrias darme|me puedes dar)\s)?(?:un|unos|algun|algunos|otro|otros|1|2|3|dos|tres)?\s?'
                 r'(?:frases? |oracion(?:es)? )?(?:de )?ejemplos?(?: real(?:es)?)?(?: de (?:frase|oracion))?'
                 r'(?: en japones)? (?:con|de|usando|para|que use|que tenga) ' + _PAL_DE + r'(?P<w>.+?)' + _FIN)
_EJ2 = re.compile(r'^(?:(?:dame|dime|muestrame|quiero)\s)?(?:una |unas )?(?:frases?|oracion(?:es)?) (?:real(?:es)? )?'
                  r'(?:de ejemplo |en japones )?(?:con|usando|que use) ' + _PAL_DE + r'(?P<w>.+?)' + _FIN)
_USA = re.compile(r'^(?:y )?como se usa ' + _PAL_DE + r'(?P<w>.+?)' + _FIN
                  + r'|^usa (?:la palabra )?(?P<w2>.+?) en una (?:frase|oracion)$')
_EXPLICITO = re.compile(r'\ben japones\b|\ben una (?:frase|oracion)\b|\b(?:la palabra|el verbo|la expresion|el kanji)\b|\bejemplos?\b')


def entender(t, existe_fn=None):
    """-> la palabra pedida (str) o None (solo mira). existe_fn(pal) -> bool: para "¿cómo se usa X?" sin decir
 "en japonés", X debe estar en el banco (así "¿cómo se usa el temporizador?" no es de aquí)."""
    n = normalizar(t)
    if not n or ('ejemplo' not in n and 'usa' not in n and 'frase' not in n and 'oracion' not in n):
        return None
    m = _EJ.match(n) or _EJ2.match(n) or _USA.match(n)
    if not m:
        return None
    w = (m.groupdict().get('w') or m.groupdict().get('w2') or '').strip()
    w = re.sub(r'^(?:el|la|los|las|un|una)\s', '', w).strip()
    if not w or len(w.split()) > 3:
        return None
    if _RE_JA.search(w):
        return w
    if not es_romaji(w) or w in _ES or any(p in _ES for p in w.split()[:1]):
        return None
    if _USA.match(n) and not _EXPLICITO.search(n):
        if existe_fn is None or not existe_fn(w):
            return None
    return w


def partes(pal_ja, pal_ro, ejemplos):
    """[(español, japonés)] para decir: intro, y cada ejemplo (japonés con la voz japonesa; el globo pone el romaji
 según la ayuda de lectura) seguido de la traducción en español."""
    nombre = ('«%s» (%s)' % (pal_ja, pal_ro)) if pal_ja and pal_ro and pal_ja != pal_ro else '«%s»' % (pal_ja or pal_ro)
    out = [(('Un ejemplo real con %s:' if len(ejemplos) == 1 else 'Ejemplos reales con %s:') % nombre, '')]
    for e in ejemplos:
        tr = e.get('es') or e.get('en') or ''
        out.append((tr or e['ja'], e['ja']))
        if e.get('es'):
            out.append(('O sea: %s' % _fin(e['es']), ''))
        elif e.get('en'):
            out.append(('Solo tengo la traducción en inglés: %s' % _fin(e['en']), ''))
    return out


def texto_plano(pal_ja, pal_ro, ejemplos):
    """Todo en una frase (modo texto, celular, sin voz japonesa)."""
    try:
        import lectura_ja
    except Exception:
        lectura_ja = None
    trozos = []
    for e in ejemplos:
        ro = lectura_ja.romaji(e['ja']) if lectura_ja else ''
        tr = e.get('es') or ('(en inglés) ' + e['en'] if e.get('en') else '')
        trozos.append('«%s»%s: %s' % (e['ja'], (' (%s)' % ro) if ro else '', _fin(tr)))
    nombre = pal_ja or pal_ro
    return 'Ejemplos con «%s»%s: %s' % (nombre, (' (%s)' % pal_ro) if pal_ja and pal_ro else '', ' '.join(trozos))


def _fin(s):
    s = (s or '').strip()
    return s if s[-1:] in ('.', '!', '?', '。') else s + '.'
