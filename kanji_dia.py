"""Kanji del día con el orden de trazos (12-11, idea 8). TODO LOCAL, 0 tokens.

Un kanji de nivel intermedio por día (JLPT antiguo nivel 2 ≈ N2-N3, con significado en español), distinto cada día
y, si se puede, el kanji principal de la palabra japonesa del día. Claude dice su significado y lectura kun (21-11: sin la on) y
en una ventanita junto a ella se dibuja trazo por trazo (avatar3d\\kanji.html; main.js la abre al cambiar
tmp\\kanji_trazos.json).

Voz: "Claude, kanji del día", "otro kanji", "repite el kanji del día", "¿cómo se escribe 参?",
 "¿cómo se escribe kizuna?" (busca la palabra y dibuja sus kanji, hasta 4), "orden de trazos de 参",
 "no me digas el kanji del día" / "activa el kanji del día" (config "kanji_dia").
Datos: herramientas\\japones\\japones.sqlite (tabla kanji: KanjiVG CC BY-SA 3.0 + KANJIDIC2 CC BY-SA 4.0).
"""
import datetime
import json
import os
import random
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'kanji_dia.json')
TRAZOS = os.path.join(BASE, 'tmp', 'kanji_trazos.json')

INTRO_DIA = 'El kanji del día es:'
INTRO_OTRO = 'Otro kanji:'
INTRO_REPETIR = 'Te lo repito. El kanji del día es:'
INTRO_RUTINA = 'Y el kanji de hoy es:'
INTRO_ESCRIBE = 'Así se escribe:'
FRASE_ENCENDIDO = 'Listo, te muestro un kanji cada día, después de la palabra del día.'
FRASE_APAGADO = 'Listo, ya no te muestro el kanji del día solo. Si lo quieres, pídemelo.'
FRASE_SIN_DATOS = 'No tengo instalados los datos de los kanji.'
FRASE_NO_ESTA = 'No encontré cómo se escribe «%s» con kanji.'

_RE_KANJI = re.compile(r'[㐀-鿿]')
_RE_JA = re.compile(r'[぀-ヿ㐀-鿿々]')


def _db():
    try:
        import ejemplos_ja
        return ejemplos_ja._db()
    except Exception:
        return None


def hay_datos():
    db = _db()
    try:
        return bool(db is not None and db.execute('SELECT 1 FROM kanji LIMIT 1').fetchone())
    except Exception:
        return False


def _hoy(ahora=None):
    """19-11 (_antes_palabra_noche): el día cambia a las 05:00, como la palabra del día (las 00:30 = noche anterior)."""
    return datetime.date.fromtimestamp((ahora or time.time()) - 5 * 3600).isoformat()


def _romaji(kana):
    try:
        import lectura_ja
        return re.sub(r'\s+', '', lectura_ja.romaji(kana) or '').lower()
    except Exception:
        return ''


def _lecturas(txt, n=3):
    """'まい.る、さん' -> 'まいる、さん' (sin el punto de okurigana ni guiones; hasta n)."""
    out = []
    for x in str(txt or '').split('、'):
        x = x.replace('.', '').replace('-', '').strip()
        if x and x not in out:
            out.append(x)
    return out[:n]


def info(k):
    """-> dict del kanji (trazos, números, significado en español, lecturas con romaji) o None."""
    db = _db()
    if db is None or not k:
        return None
    try:
        f = db.execute('SELECT k, trazos, nums, on_, kun, es, en, jlpt, grado, n FROM kanji WHERE k = ?', (k,)).fetchone()
    except Exception:
        return None
    if not f:
        return None
    es = [x.strip() for x in (f[5] or '').split(';') if x.strip()][:3]
    en = [x.strip() for x in (f[6] or '').split(';') if x.strip()][:3]
    on, kun = _lecturas(f[3]), _lecturas(f[4])
    return {'k': f[0], 'trazos': json.loads(f[1]), 'nums': json.loads(f[2] or '[]'), 'es': ', '.join(es),
            'en': ', '.join(en), 'on': '、'.join(on), 'kun': '、'.join(kun),
            'ro_on': ', '.join(_romaji(x) for x in on), 'ro_kun': ', '.join(_romaji(x) for x in kun),
            'jlpt': f[7], 'grado': f[8], 'n': f[9]}


def candidatos():
    """Los kanji del día posibles: nivel intermedio (JLPT antiguo 2), con significado en español y 4+ trazos."""
    db = _db()
    if db is None:
        return []
    try:
        return [k for (k,) in db.execute("SELECT k FROM kanji WHERE jlpt = 2 AND es <> '' AND n >= 4 ORDER BY k")]
    except Exception:
        return []


def palabra_con(k):
    """Una palabra común que use el kanji (del banco de frases): (palabra, romaji) o ('', '')."""
    db = _db()
    if db is None:
        return '', ''
    try:
        f = db.execute("SELECT cab FROM lecturas WHERE cab LIKE ? AND cab <> ? AND length(cab) BETWEEN 2 AND 4 "
                       "ORDER BY n DESC LIMIT 1", ('%' + k + '%', k)).fetchone()
    except Exception:
        f = None
    return (f[0], _romaji_palabra(f[0])) if f else ('', '')


def _romaji_palabra(p):
    try:
        import lectura_ja
        return re.sub(r'\s+', '', lectura_ja.romaji(p) or '').lower()
    except Exception:
        return ''


class KanjiDia:
    """Estado en memoria\\kanji_dia.json {dia, k, dicho, usados}."""

    def __init__(self, archivo=None, azar=None):
        self.archivo = archivo or ARCHIVO
        self.azar = azar or random.Random()
        self.est = self._leer()

    def _leer(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.est, f, ensure_ascii=False)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    def _nuevo(self, preferidos=(), evitar=()):
        cands = candidatos()
        if not cands:
            return None
        usados = set(self.est.get('usados', []))
        libres = [k for k in cands if k not in usados and k not in evitar]
        if not libres:                                   # vuelta completa: otra vez todos (sin el de ayer)
            self.est['usados'] = []
            libres = [k for k in cands if k not in evitar] or cands
        pref = [k for k in preferidos if k in libres]
        k = pref[0] if pref else self.azar.choice(libres)
        self.est.setdefault('usados', []).append(k)
        return k

    def de_hoy(self, ahora=None, preferidos=()):
        """El kanji de hoy (el mismo todo el día). preferidos: kanji de la palabra del día (si alguno sirve, ese)."""
        hoy = _hoy(ahora)
        if self.est.get('dia') != hoy or not self.est.get('k') or info(self.est.get('k')) is None:
            ayer = self.est.get('k')
            dicho = self.est.get('dicho') if self.est.get('dia') == hoy else ''
            k = self._nuevo(preferidos, evitar=(ayer,) if ayer else ())
            if k is None:
                return None
            self.est.update({'dia': hoy, 'k': k, 'dicho': dicho})
            self._guardar()
        return info(self.est['k'])

    def otro(self):
        k = self._nuevo(evitar=(self.est.get('k'),))
        self._guardar()
        return info(k) if k else None

    def ya_dicho(self, ahora=None):
        return self.est.get('dia') == _hoy(ahora) and self.est.get('dicho') == _hoy(ahora)

    def marcar_dicho(self, ahora=None):
        self.est['dicho'] = _hoy(ahora)
        self._guardar()


def kanji_de(palabra):
    """Los kanji a dibujar para lo pedido ("参", "kizuna", "大切"): -> (palabra en japonés, [kanji con datos])."""
    w = str(palabra or '').strip()
    if not w:
        return '', []
    if not _RE_JA.search(w):
        try:
            import ejemplos_ja
            db = ejemplos_ja._db()
            cabs = ejemplos_ja._cabezas(w, db) if db is not None else []
        except Exception:
            cabs = []
        cabs = [c for c in cabs if _RE_KANJI.search(c)]
        if not cabs:
            return '', []
        w = cabs[0]
    ks = []
    for c in w:
        if _RE_KANJI.match(c) and c not in ks:
            ks.append(c)
    out = [i for i in (info(k) for k in ks[:4]) if i]
    return w, out


def escribir_trazos(kanjis, pj='', titulo='', sin_principal=False, ruta=None):
    """tmp\\kanji_trazos.json para main.js (abre la ventanita y anima los trazos). -> segundos que dura.
 21-11 (_antes_kanji): sin la lectura on (china): el usuario no la quiere; la ventanita no la necesita."""
    ruta = ruta or TRAZOS
    lista = [{k: v for k, v in i.items() if k in ('k', 'trazos', 'nums', 'es', 'kun', 'ro_kun')}
             for i in kanjis if i]
    for x, i in zip(lista, [i for i in kanjis if i]):
        if not x.get('es') and i.get('en'):
            x['es'] = i['en'] + ' (en inglés)'
    if not lista:
        return 0
    seg = sum(len(i["trazos"]) * 0.63 + 1.5 for i in lista) + 12   # 21-11: abre al decirlo (antes +9)
    datos = {'t': time.time(), 'kanji': lista, 'pj': pj or '', 'titulo': titulo or 'Orden de trazos',
             'segundos': round(min(60, seg), 1), 'sin_principal': bool(sin_principal)}
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(datos, f, ensure_ascii=False)
        os.replace(tmp, ruta)
    except Exception:
        return 0
    return datos['segundos']


VENTANITA = 'míralos en la ventanita'


def partes(i, intro=INTRO_DIA, palabra=('', ''), ventana=True):
    """[(español, japonés para la voz)]. La voz japonesa dice la lectura kun, no el kanji suelto.
 21-11 (_antes_kanji, pedido: "quítale la lectura china"): nunca la lectura on (china). Sin kun, la voz japonesa
 dice la palabra de ejemplo (y no se repite "Por ejemplo"). ventana=False = no dice "míralos en la ventanita"
 (la ventanita no se va a ver: celular, transmitiendo sin 2.ª pantalla, Claude cerrada)."""
    lect = (_lecturas(i.get('kun'), 1) or [''])[0]
    sig = i.get('es') or (('en inglés, ' + i['en']) if i.get('en') else '')
    con_ej = bool(palabra and palabra[0])
    if lect:
        out = [(intro, ''), ('%s (%s): %s' % (i['k'], _romaji(lect) or lect, sig), lect)]
    elif con_ej:                                       # sin lectura kun: se presenta con su palabra de ejemplo
        ro = palabra[1] if len(palabra) > 1 else ''
        out = [(intro, ''), ('%s, como en %s%s: %s' % (i['k'], palabra[0], (' (%s)' % ro) if ro else '', sig),
                             palabra[0])]
    else:
        out = [(intro, ''), ('%s: %s' % (i['k'], sig), i['k'])]
    t = 'Significa %s.' % sig if sig else ''
    if i.get('ro_kun'):
        t += ' Su lectura japonesa, kun, es %s.' % ' o '.join(i['ro_kun'].split(', ')[:2])
    n = len(i.get('trazos') or [])
    if n:
        t += (' Tiene %d trazos: %s.' % (n, VENTANITA)) if ventana else (' Tiene %d trazos.' % n)
    out.append((t.strip(), ''))
    if con_ej and lect:
        out.append(('Por ejemplo: %s (%s)' % (palabra[0], palabra[1]), palabra[0]))
    return out


def texto_plano(i, intro=INTRO_DIA, palabra=('', ''), ventana=True):
    return ' '.join(es for es, _ in partes(i, intro, palabra, ventana))


# ------------------------------------------------------------------ voz
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ぀-ヿ㐀-鿿々 ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()
    return re.sub(r'^(?:oye |hey |ey )?(?:claude|claude|claudia|claude|claude)\b ?', '', t).strip()


_KDIA = r'kanji (?:del dia|de hoy|diario)'
_APAGAR = re.compile(r'\b(?:desactiva|apaga|quita|saca)r? (?:el )?' + _KDIA + r'|\bno (?:me )?(?:digas|muestres|ensenes) '
                     r'(?:mas )?(?:el )?' + _KDIA + r'|\bya no (?:quiero|me muestres) (?:el )?' + _KDIA)
_ENCENDER = re.compile(r'\b(?:activa|enciende|prende|vuelve a activar)r? (?:el )?' + _KDIA
                       + r'|\b(?:muestrame|ensename) un kanji cada dia\b')
_REPETIR = re.compile(r'\b(?:repite(?:me)?|repites|vuelve a (?:decir|mostrar)(?:me)?|muestrame de nuevo|otra vez)\b.*\b'
                      + _KDIA + r'|\b' + _KDIA + r'\b.*\b(?:otra vez|de nuevo)\b')
_OTRO = re.compile(r'\b(?:otro|nuevo) kanji\b|\b(?:ensename|muestrame|dime|dame) (?:un|1) kanji\b|\bun kanji (?:mas|nuevo)\b')
_DIA = re.compile(r'\b' + _KDIA + r'\b')
_ESCRIBE = re.compile(r'^(?:y )?(?:como se escribe|como escribo|como se dibuja|como se traza|muestrame como se escribe|'
                      r'ensename a escribir|ensename como se escribe|(?:muestrame |dame )?(?:el )?orden de (?:los )?trazos de|'
                      r'(?:muestrame |dibuja(?:me)? )?los trazos de) (?:el kanji (?:de )?|la palabra |el )?(?P<w>.+?)'
                      r'(?: en (?:kanji|japones))?(?: por favor)?$')


def entender(t, existe_fn=None):
    """-> ('apagar'|'encender'|'repetir'|'otro'|'dia', None) | ('escribe', palabra) | None (solo mira).
 "¿cómo se escribe X?" sin decir kanji/japonés solo si X tiene japonés o existe_fn(X) (palabra con kanji)."""
    n = normalizar(t)
    if not n:
        return None
    if 'kanji' in n:
        if _APAGAR.search(n):
            return ('apagar', None)
        if _ENCENDER.search(n):
            return ('encender', None)
        if _REPETIR.search(n):
            return ('repetir', None)
    m = _ESCRIBE.match(n)
    if m:
        w = m.group('w').strip()
        if w and len(w.split()) <= 3 and not re.search(r'\b(?:del dia|de hoy)\b', w):
            if _RE_JA.search(w):
                return ('escribe', w)
            try:
                import ejemplos_ja
                ok = ejemplos_ja.es_romaji(w) and not any(p in ejemplos_ja._ES for p in w.split())
            except Exception:
                ok = False
            explicito = bool(re.search(r'\bkanji\b|\ben japones\b|\btrazos\b', n))
            if ok and (explicito or (existe_fn is not None and existe_fn(w))):
                return ('escribe', w)
    if 'kanji' not in n:
        return None
    if _OTRO.search(n):
        return ('otro', None)
    if _DIA.search(n) or re.search(r'^(?:cual es |dime |muestrame |ensename )?(?:el )?kanji(?: de hoy)?$', n):
        return ('dia', None)
    return None
