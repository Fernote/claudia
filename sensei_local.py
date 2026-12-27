"""Sensei local (05-11, respaldos _antes_sensei_20261105): lecciones, preguntas, corrección, repaso y progreso SIN
Claude ni red. Banco en sensei_banco.json (japonés, hiragana, katakana, inglés, matemáticas generadas, cultura,
ciencia, historia de Chile, programación, licitaciones y proyectos). Progreso y racha en memoria\\sensei\\progreso.json
(carpeta de sensei.CARPETA_REG: las pruebas la cambian a tmp\\prueba_sensei).

Uso desde claudia.py: Profe().atender(n, profesora, activa, clase) -> None (no es de aquí) o
{'decir': texto, 'clase': materia de clase o None, 'que': qué hizo}. Lo que no está en el banco sigue a Claude."""
import datetime
import difflib
import json
import os
import random
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCH_BANCO = os.path.join(BASE, 'sensei_banco.json')

try:
    import sensei as _S
except Exception:                       # (sin sensei.py: progreso en memoria\sensei igual)
    _S = None


def _plano(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r"[^a-z0-9぀-ヿ ]+", ' ', t)
    return ' '.join(t.split())


# ------------------------------------------------------------------ banco
_CACHE = {'t': None, 'd': None}


def banco():
    try:
        t = os.path.getmtime(ARCH_BANCO)
    except OSError:
        return {'materias': {}}
    if _CACHE['t'] != t:
        with open(ARCH_BANCO, encoding='utf-8') as f:
            _CACHE['d'] = json.load(f)
        _CACHE['t'] = t
    return _CACHE['d']


MATERIAS = ('japones', 'hiragana', 'katakana', 'ingles', 'matematicas', 'cultura', 'ciencia', 'historia',
            'programacion', 'trabajo')
NOMBRE = {'japones': 'japonés', 'hiragana': 'hiragana', 'katakana': 'katakana', 'ingles': 'inglés',
          'matematicas': 'matemáticas', 'cultura': 'cultura general', 'ciencia': 'ciencia',
          'historia': 'historia de Chile', 'programacion': 'programación', 'trabajo': 'licitaciones y proyectos'}
_ALIAS = {
    'hiragana': r'(?:el )?(?:hiragana|hiragana|iragana|hiragama|hira gana)',
    'katakana': r'(?:el )?(?:katakana|catacana|katacana|katakama|kata kana)',
    'japones': r'(?:el )?(?:idioma )?(?:japones|japo|nihongo|japanese)',
    'ingles': r'(?:el )?(?:idioma )?(?:ingles|english|inglis)',
    'matematicas': r'(?:las )?(?:matematicas?|mate|calculo(?: mental)?|numeros|aritmetica|sumas|restas|'
                   r'multiplicaciones|tablas(?: de multiplicar)?|porcentajes)',
    'cultura': r'(?:la )?(?:cultura(?: general)?|geografia|capitales|trivia|de todo un poco|cualquier cosa)',
    'ciencia': r'(?:la |las )?(?:ciencias?|biologia|fisica|quimica|astronomia|el cuerpo humano|el sistema solar)',
    'historia': r'(?:la )?(?:historia(?: de chile| chilena| de mi pais)?)',
    'programacion': r'(?:la )?(?:programacion|programar|python|paiton|piton|payton|phyton|codigo|informatica|'
                    r'computacion|excel)',
    'trabajo': r'(?:mi |del )?(?:trabajo|licitacion(?:es)?(?: y proyectos)?|tdr|terminos de referencia|gestion de proyectos|'
               r'proyectos|compras publicas|mercado publico|carta gantt|gantt)',
}
# materia de clase (sensei.MATERIAS) <-> materia del banco
CLASE_DE = {'japones': 'japones', 'hiragana': 'japones', 'katakana': 'japones', 'ingles': 'ingles',
            'programacion': 'python'}
DE_CLASE = {'ingles': 'ingles', 'japones': 'japones', 'python': 'programacion', 'informatica': 'programacion'}
VIEJAS = ('ingles', 'japones', 'programacion')      # "enséñame inglés" sin clase la empieza sensei.py (no aquí)


def materia_de(t):
    """'historia de chile' -> 'historia'; None si no es una materia del banco."""
    t = _plano(t).strip()
    for k in MATERIAS:
        if re.fullmatch(_ALIAS[k], t):
            return k
    return None


# ------------------------------------------------------------------ números en palabras
_UNI = {'cero': 0, 'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
        'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15,
        'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veintiun': 21,
        'veintiuno': 21, 'veintiuna': 21, 'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25,
        'veintiseis': 26, 'veintisiete': 27, 'veintiocho': 28, 'veintinueve': 29, 'treinta': 30, 'cuarenta': 40,
        'cincuenta': 50, 'sesenta': 60, 'setenta': 70, 'ochenta': 80, 'noventa': 90, 'cien': 100, 'ciento': 100,
        'doscientos': 200, 'doscientas': 200, 'trescientos': 300, 'trescientas': 300, 'cuatrocientos': 400,
        'cuatrocientas': 400, 'quinientos': 500, 'quinientas': 500, 'seiscientos': 600, 'seiscientas': 600,
        'setecientos': 700, 'setecientas': 700, 'ochocientos': 800, 'ochocientas': 800, 'novecientos': 900,
        'novecientas': 900}


def numero(t):
    """Primer número de la respuesta ('12', '1.440', 'mil cuatrocientos cuarenta', 'menos tres') o None."""
    s = str(t or '').lower()
    m = re.search(r'-?\d{1,3}(?:\.\d{3})+(?!\d)|-?\d+(?:[.,]\d+)?', s)
    if m:
        x = m.group(0)
        if re.fullmatch(r'-?\d{1,3}(?:\.\d{3})+', x):
            x = x.replace('.', '')
        x = x.replace(',', '.')
        try:
            v = float(x)
        except ValueError:
            return None
        neg = re.search(r'\bmenos\s*$', s[:m.start()])
        return -v if neg and v > 0 else v
    total = parcial = 0
    vio = False
    neg = False
    for w in _plano(s).split():
        if w == 'menos' and not vio:
            neg = True
        elif w in _UNI:
            parcial += _UNI[w]
            vio = True
        elif w == 'mil':
            total += (parcial or 1) * 1000
            parcial = 0
            vio = True
        elif w in ('millon', 'millones'):
            total += (parcial or 1) * 1000000
            parcial = 0
            vio = True
        elif w == 'y' and vio:
            continue
        elif vio:
            break
    if not vio:
        return None
    v = float(total + parcial)
    return -v if neg else v


# ------------------------------------------------------------------ comparar respuestas
_SI = re.compile(r'^(?:si|sip|claro|correcto|cierto|verdadero|verdad|exacto|obvio|afirmativo|asi es)\b')
_NO = re.compile(r'^(?:no|nop|falso|mentira|negativo|para nada)\b')


def _fon(t):
    """Forma 'sonora' tolerante: neko = neco, gakkou = gako, shi = si, hon = jon."""
    t = _plano(t).replace(' ', '')
    for a, b in (('qu', 'k'), ('ca', 'ka'), ('co', 'ko'), ('cu', 'ku'), ('sh', 's'), ('j', 'h'), ('v', 'b'),
                 ('z', 's'), ('ou', 'o'), ('y', 'i'), ('w', 'u')):
        t = t.replace(a, b)
    return re.sub(r'(.)\1+', r'\1', t)


def _quitar_relleno(r):
    r = _plano(r)
    r = re.sub(r'^(?:(?:la respuesta es|mi respuesta es|respuesta|creo que es|creo que|yo creo que|es|son|seria|'
               r'sera|eh+|mm+|em+|pues|bueno|a ver|este|el|la|los|las|un|una|en|de) )+', '', r)
    return r.strip()


def es_numerica(esperadas):
    return all(re.fullmatch(r'-?\d+(?:\.\d+)?', e) for e in esperadas)


def es_sino(esperadas):
    return esperadas and all(e in ('si', 'no') for e in esperadas)


def corregir(respuesta, esperadas):
    """True si la respuesta coincide con alguna esperada (lista de textos ya planos)."""
    esperadas = [_plano(e) for e in esperadas if _plano(e)]
    if not esperadas:
        return False
    r = _plano(respuesta)
    if es_sino(esperadas):
        r2 = _quitar_relleno(r) or r
        dijo = 'si' if _SI.search(r2) else 'no' if _NO.search(r2) else None
        return dijo in esperadas
    if es_numerica(esperadas):
        v = numero(respuesta)
        return v is not None and any(abs(v - float(e)) < 1e-6 for e in esperadas)
    r2 = _quitar_relleno(r)
    for e in esperadas:
        if r == e or r2 == e:
            return True
        if re.search(r'(?:^| )' + re.escape(e) + r'(?: |$)', r):       # "creo que es santiago" contiene "santiago"
            return True
        fe, fr = _fon(e), _fon(r2)
        if fe and fe == fr:
            return True
        if all(w in _UNI or w in ('mil', 'y', 'millon', 'millones') for w in e.split()):     # "uno" = "1"
            ve = numero(e)
            if ve is not None and numero(r2) == ve:
                return True
        if len(fe) >= 5 and difflib.SequenceMatcher(None, fe, fr).ratio() >= 0.8:
            return True
    return False


# ------------------------------------------------------------------ preguntas
def _id(m, p):
    return '%s:%s' % (m, _plano(p)[:70])


def _item(m, p, r, x=''):
    alts = [a for a in (r if isinstance(r, list) else str(r).split('|')) if a.strip()]
    return {'m': m, 'id': _id(m, p), 'p': p, 'r': alts, 'x': x or ''}


def _kana_filas():
    filas = []
    for rom, hira, kata in banco().get('kana', []):
        filas.append((rom.split(), hira, kata))
    return filas


def preguntas_fijas(m):
    return [_item(m, *q) for q in banco().get('materias', {}).get(m, {}).get('preguntas', [])]


def _generadas(m, rnd):
    """Preguntas armadas con datos del banco (vocabulario, kana, verbos) o con cálculo (matemáticas)."""
    b = banco()
    if m == 'matematicas':
        return [pregunta_mate(rnd, nivel=rnd.randint(1, 4)) for _ in range(3)]
    out = []
    if m == 'japones':
        for es, ro, kana in b.get('vocab_ja', []):
            out.append(_item(m, '¿Cómo se dice «%s» en japonés?' % es, [ro], '%s (%s) es %s.' % (kana, ro, es)))
            out.append(_item(m, '¿Qué significa %s (%s) en español?' % (kana, ro), es.split(' al ')[0:1] + [es],
                             '%s (%s) es %s.' % (kana, ro, es)))
    elif m == 'ingles':
        for es, en, pron in b.get('vocab_en', []):
            out.append(_item(m, '¿Cómo se dice «%s» en inglés?' % es, [en, pron], '%s (%s) es %s.' % (en, pron, es)))
            out.append(_item(m, '¿Qué significa %s (%s) en español?' % (en, pron), [es], '%s es %s.' % (en, es)))
        for base, pas in b.get('verbos_en', []):
            out.append(_item(m, '¿Cuál es el pasado del verbo %s?' % base, [pas],
                             'El pasado de %s es %s: es irregular.' % (base, pas)))
    elif m in ('hiragana', 'katakana'):
        k = 1 if m == 'hiragana' else 2
        for fila in _kana_filas():
            roms, kanas = fila[0], fila[k]
            for i in range(len(roms) - 1):
                out.append(_item(m, 'En %s, ¿qué sílaba sigue después de %s (%s)?' % (m, kanas[i], roms[i]),
                                 [roms[i + 1]] + (['si'] if roms[i + 1] == 'shi' else []) +
                                 (['chi', 'ci'] if roms[i + 1] == 'chi' else []) +
                                 (['tsu', 'zu', 'su'] if roms[i + 1] == 'tsu' else []) +
                                 (['fu', 'hu', 'ju'] if roms[i + 1] == 'fu' else []),
                                 'Después de %s viene %s (%s).' % (kanas[i], kanas[i + 1], roms[i + 1])))
        if m == 'katakana':
            out += preguntas_fijas(m)
    return out


def pregunta_mate(rnd=None, nivel=1):
    """Cálculo mental generado (sin límite). nivel 1-4."""
    rnd = rnd or random
    tipo = rnd.choice(('suma', 'resta', 'mult', 'div', 'porc', 'cuad')[:3 + min(nivel, 3)])
    if tipo == 'suma':
        a, b = rnd.randint(10, 50 * nivel * nivel), rnd.randint(10, 50 * nivel * nivel)
        p, r, x = '¿Cuánto es %d más %d?' % (a, b), a + b, 'Redondea y corrige: %d más %d da %d.' % (a, b, a + b)
    elif tipo == 'resta':
        a, b = sorted((rnd.randint(10, 60 * nivel * nivel), rnd.randint(10, 60 * nivel * nivel)), reverse=True)
        p, r, x = '¿Cuánto es %d menos %d?' % (a, b), a - b, 'Completa hasta la decena: da %d.' % (a - b)
    elif tipo == 'mult':
        a, b = rnd.randint(2, 9 + 3 * nivel), rnd.randint(2, 9 + (nivel > 2) * 10)
        p, r, x = '¿Cuánto es %d por %d?' % (a, b), a * b, '%d por %d es %d.' % (a, b, a * b)
    elif tipo == 'div':
        b, r = rnd.randint(2, 12), rnd.randint(2, 6 + 4 * nivel)
        p, x = '¿Cuánto es %d dividido en %d?' % (b * r, b), '%d por %d da %d, así que es %d.' % (b, r, b * r, r)
    elif tipo == 'porc':
        pc = rnd.choice((10, 20, 25, 50, 5))
        base = rnd.choice((20, 40, 60, 80, 100, 120, 200, 240, 300, 400, 500, 800, 1000, 1200, 2000))
        r = base * pc // 100
        p, x = '¿Cuánto es el %d por ciento de %d?' % (pc, base), 'El %d por ciento de %d es %d.' % (pc, base, r)
    else:
        a = rnd.randint(4, 15 + 5 * nivel)
        p, r, x = '¿Cuánto es %d al cuadrado?' % a, a * a, '%d por %d es %d.' % (a, a, a * a)
    it = _item('matematicas', p, [str(r)], x)
    it['id'] = 'matematicas:%s' % tipo
    return it


def todas(m, rnd=None):
    rnd = rnd or random
    if m == 'matematicas':
        return _generadas(m, rnd) + preguntas_fijas(m)
    if m in ('hiragana', 'katakana'):
        return _generadas(m, rnd)
    return preguntas_fijas(m) + _generadas(m, rnd)


def total_items():
    """Cantidad de preguntas del banco (sin contar las de matemáticas generadas, que no tienen límite)."""
    return {m: len(todas(m)) - (3 if m == 'matematicas' else 0) for m in MATERIAS}


# ------------------------------------------------------------------ lecciones
def lecciones(m):
    if m in ('hiragana', 'katakana'):
        k = 1 if m == 'hiragana' else 2
        out = []
        for roms, hira, kata in _kana_filas():
            kanas = hira if k == 1 else kata
            pares = ', '.join('%s %s' % (kanas[i], roms[i]) for i in range(len(roms)))
            out.append('En %s, la fila de %s: %s. Repítelas en voz alta.' % (m, roms[0], pares))
        if m == 'katakana':
            out.insert(0, 'El katakana se usa para palabras extranjeras: コーヒー (koohii) es café y テレビ (terebi) '
                          'es televisión. Tiene los mismos sonidos que el hiragana, con trazos más rectos.')
        else:
            out.insert(0, 'El hiragana tiene 46 sílabas básicas, ordenadas en filas: a, ka, sa, ta, na, ha, ma, ya, '
                          'ra, wa y la n. Cada fila combina una consonante con las vocales a, i, u, e, o.')
        return out
    return list(banco().get('materias', {}).get(m, {}).get('lecciones', []))


# ------------------------------------------------------------------ progreso y racha
def _ruta_progreso():
    carpeta = _S.CARPETA_REG if _S is not None else os.path.join(BASE, 'memoria', 'sensei')
    return os.path.join(carpeta, 'progreso.json')


def cargar_progreso():
    try:
        with open(_ruta_progreso(), encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault('materias', {})
            d.setdefault('items', {})
            d.setdefault('racha', {'dia': '', 'dias': 0, 'mejor': 0})
            return d
    except (OSError, ValueError):
        pass
    return {'materias': {}, 'items': {}, 'racha': {'dia': '', 'dias': 0, 'mejor': 0}}


def guardar_progreso(d):
    ruta = _ruta_progreso()
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


def _hoy():
    return datetime.date.today()


def marcar_racha(d, hoy=None):
    """Suma el día de hoy a la racha. Devuelve True si hoy es el primer estudio del día."""
    hoy = hoy or _hoy()
    r = d['racha']
    s = hoy.isoformat()
    if r.get('dia') == s:
        return False
    ayer = (hoy - datetime.timedelta(days=1)).isoformat()
    r['dias'] = r.get('dias', 0) + 1 if r.get('dia') == ayer else 1
    r['dia'] = s
    r['mejor'] = max(r.get('mejor', 0), r['dias'])
    return True


def anotar(item, bien, hoy=None):
    """Anota un acierto o error. Devuelve (progreso, primer estudio del día)."""
    d = cargar_progreso()
    pm = d['materias'].setdefault(item['m'], {'ok': 0, 'mal': 0, 'leccion': 0})
    pm['ok' if bien else 'mal'] = pm.get('ok' if bien else 'mal', 0) + 1
    if item['m'] != 'matematicas':
        it = d['items'].setdefault(item['id'], {'ok': 0, 'mal': 0, 'p': item['p'][:120]})
        it['ok' if bien else 'mal'] += 1
        it['t'] = int(time.time())
    primero = marcar_racha(d, hoy)
    guardar_progreso(d)
    return d, primero


def para_repasar(m=None, d=None):
    """Ids de preguntas con más errores que aciertos (de la materia m, o de todas)."""
    d = d or cargar_progreso()
    return [k for k, v in d['items'].items() if v.get('mal', 0) > v.get('ok', 0) and (m is None or k.startswith(m + ':'))]


def resumen_progreso(m=None):
    d = cargar_progreso()
    mats = d['materias']
    if not mats:
        return 'Todavía no tenemos preguntas respondidas. Di, por ejemplo: hazme una pregunta de historia.'
    if m and m in mats:
        v = mats[m]
        n = v.get('ok', 0) + v.get('mal', 0)
        txt = 'En %s llevas %d %s, con %d correctas: un %d por ciento.' % (
            NOMBRE[m], n, 'pregunta' if n == 1 else 'preguntas', v.get('ok', 0), round(100.0 * v.get('ok', 0) / max(n, 1)))
    else:
        ok = sum(v.get('ok', 0) for v in mats.values())
        n = ok + sum(v.get('mal', 0) for v in mats.values())
        orden = sorted(mats.items(), key=lambda kv: -(kv[1].get('ok', 0) + kv[1].get('mal', 0)))[:3]
        txt = 'Llevas %d %s, con %d correctas: un %d por ciento. Lo que más estudias: %s.' % (
            n, 'pregunta respondida' if n == 1 else 'preguntas respondidas', ok, round(100.0 * ok / max(n, 1)),
            ', '.join(NOMBRE.get(k, k) for k, _ in orden))
    r = d['racha']
    if r.get('dias'):
        al_dia = r.get('dia') in (_hoy().isoformat(), (_hoy() - datetime.timedelta(days=1)).isoformat())
        if al_dia:
            txt += (' Hoy empezaste tu racha' if r['dias'] == 1 else
                    ' Tu racha es de %d días seguidos' % r['dias'])
            txt += (' (tu récord es %d).' % r['mejor']) if r.get('mejor', 0) > r['dias'] else '.'
        else:
            txt += ' Se cortó tu racha; tu récord es de %d días. ¡Hoy empezamos otra!' % r.get('mejor', 0)
    rep = len(para_repasar(m if m in mats else None, d))
    if rep:
        txt += ' Tienes %d %s para repasar: di repasemos.' % (rep, 'pregunta' if rep == 1 else 'preguntas')
    return txt


# ------------------------------------------------------------------ vocabulario: "¿cómo se dice X en japonés?"
def buscar_vocab(n):
    """'como se dice gato en japones' / 'que significa neko' -> respuesta local, o None (sigue a Claude)."""
    b = banco()
    m = re.match(r'^(?:como se dice|como digo|como se escribe|como se pronuncia|como seria) (.+?) en (japones|ingles)$', n)
    if m:
        pal, idioma = _plano(m.group(1)), m.group(2)
        pal = re.sub(r'^(?:la palabra |el |la |los |las |un |una )', '', pal)
        if idioma == 'japones':
            for es, ro, kana in b.get('vocab_ja', []):
                if _plano(es) == pal:
                    return '«%s» en japonés es %s (%s).' % (es, kana, ro)
        else:
            for es, en, pron in b.get('vocab_en', []):
                if _plano(es) == pal:
                    return '«%s» en inglés es %s; suena %s.' % (es, en, pron)
        return None
    m = re.match(r'^(?:que significa|que quiere decir|que es) (?:la palabra )?(.+?)(?: en (japones|ingles))?$', n)
    if m:
        pal = _plano(m.group(1))
        for es, ro, kana in b.get('vocab_ja', []):
            if pal in (_plano(ro), kana) and (m.group(2) == 'japones' or (m.group(2) is None and len(pal) >= 4)):
                return '%s (%s) en japonés significa %s.' % (kana, ro, es)
        for es, en, pron in b.get('vocab_en', []):
            if pal == _plano(en) and len(pal) > 3 and m.group(2) in (None, 'ingles') and pal != _plano(es):
                return '%s en inglés significa %s.' % (en, es)
    return None


# ------------------------------------------------------------------ frases por voz
_INI = re.compile(r'^(?:(?:oye|ya|y|ahora|claude|claude|claude|claude|shaltear|claude|sensei|profe|profesora|porfa|por favor|ya po|bueno|a ver|ok|'
                  r'oka|okey|vale|ya pues|entonces)\s+)+')
_COLA = re.compile(r'(?:\s+(?:por favor|porfa|claude|claude|sensei|profe|hoy|ahora|un rato|po|ya|de nuevo|otra vez|'
                   r'pues|ahi))+$')


def _limpiar(n):
    n = _plano(n)
    n = _INI.sub('', n)
    return _COLA.sub('', n).strip()


_MAT_RX = '(?P<mat>' + '|'.join(_ALIAS[k] for k in MATERIAS) + ')'
_LECCION = re.compile(r'^(?:ensename|ensenarme|ensename algo de|ensename un poco de|ensename sobre|dame una leccion de|'
                      r'dame una clase de|una leccion de|leccion de|clase de|quiero aprender|quiero estudiar|'
                      r'quisiera aprender|estudiemos|aprendamos|practiquemos|hagamos una clase de|hablame de|'
                      r'quiero una leccion de|siguiente leccion de|otra leccion de) ' + _MAT_RX + '$')
_LECCION_SOLA = re.compile(r'^(?:ensename algo|dame una leccion|una leccion|otra leccion|siguiente leccion|'
                           r'la siguiente leccion|sigamos con la leccion|ensename algo nuevo)$')
_PREGUNTA = re.compile(r'^(?:(?:hazme|haceme|has|hace|haz|dame|tirame|ponme|lanzame|quiero) (?:una |otra |un |unas )?'
                       r'(?:pregunta|preguntita|prueba|quiz|trivia|ejercicio|desafio|test)s?|preguntame(?: algo)?|'
                       r'ponme a prueba|tomame (?:la leccion|una prueba)|hagamos (?:un quiz|una prueba|un test|'
                       r'una trivia)|juguemos (?:a )?(?:la )?trivia)(?: (?:de|sobre|en) ' + _MAT_RX + ')?$')
_PROGRESO = re.compile(r'^(?:como voy|como me va|como vamos|como va mi progreso|cual es mi progreso|mi progreso|'
                       r'cuanto he aprendido|cual es mi racha|mi racha|cuantos dias llevo(?: estudiando)?(?: seguidos)?|'
                       r'como voy con (?:las clases|el estudio|las preguntas))(?: (?:en|con) ' + _MAT_RX + ')?$')
_REPASO = re.compile(r'^(?:repasemos|repasar|hagamos un repaso|quiero repasar|repaso|repasa conmigo|'
                     r'repasemos (?:mis )?errores|repasa mis errores|repasemos lo que me equivoque)'
                     r'(?: (?:de )?' + _MAT_RX + ')?$')
_OTRA = re.compile(r'^(?:otra|otra mas|otra pregunta|siguiente|siguiente pregunta|dame otra|hazme otra|una mas|'
                   r'otra porfa|pasemos a otra|la siguiente)$')
_NO_SE = re.compile(r'^(?:no se|no lo se|no se cual es|ni idea|no tengo idea|no tengo ni idea|me rindo|paso|'
                    r'dime la respuesta|cual es la respuesta|cual era|cual era la respuesta|dimelo|dimela|'
                    r'no me acuerdo|no recuerdo|no se la respuesta)$')
_PISTA = re.compile(r'^(?:dame una pista|una pista|pista|ayudame|una ayudita|dame una ayuda|dame otra pista)$')
_EXPLICITA = re.compile(r'^(?:la respuesta es|mi respuesta es|respuesta|creo que es|creo que|yo creo que|es|son|'
                        r'seria|sera) (.+)$')
_SI_OTRA = re.compile(r'^(?:si|sip|dale|ya|ok|okey|bueno|claro|vamos|obvio|de una|si otra|si dale|sigamos)$')
_NO_OTRA = re.compile(r'^(?:no|no gracias|ya no|basta|suficiente|por hoy no|mejor no|eso es todo|terminemos|'
                      r'ya fue|nada mas)$')
# frases que NO se toman como respuesta aunque haya una pregunta abierta (órdenes y charla)
_NO_ES_RESPUESTA = re.compile(
    r'^(?:pon|ponme|pone|abre|abreme|abrir|cierra|cerrar|sube|subele|baja|bajale|para|pausa|pausar|apaga|apagate|'
    r'enciende|prende|busca|buscame|reproduce|muestra|muestrame|quita|silencia|cambia|cambiate|cambiemos|modo|toca|'
    r'canta|baila|salta|volumen|que hora|recuerdame|anota|apunta|minimiza|maximiza|cancela|detente|callate|silencio|'
    r'avisame|llama|manda|envia|escribe|leeme|captura|reinicia|reiniciate|duermete|agenda|agendame|temporizador|alarma|'
    r'youtube|musica|pasame|dime la hora|clima|vuelve|volvamos|deja|dejame|olvida|hola|gracias|chao|adios|buenas|'
    r'buenos|por que|porque|que es|que significa|como|explica|explicame|no entiendo|no entendi|cual es la diferencia|'
    r'ensename|hazme|haz|clase|cuanto|donde|cuando|quien|quiero|necesito|tengo|me|te|mi|tu|oye|espera|un momento|'
    r'stop|ok google|alexa|repas\w*|retom\w*|continu\w*|sigamos|seguimos|en que|que vimos|lo de ayer|modo)\b')

T_PENDIENTE = 180          # segundos que una pregunta queda abierta
T_OTRA = 120               # segundos para "otra" / "sí" tras "¿Otra?"

_BIEN = {'Claude': ('¡Correcto!', '¡Muy bien!', '¡Eso es!', '¡Exacto!', '¡Bien hecho!'),
         'Claude': ('Aceptable, plebeyo.', 'Correcto. Nada mal para un plebeyo.', 'Bien. Hasta en Claude lo '
                      'aprobarían.', 'Correcto. No me sorprende... mucho.')}
_PISTA_TXT = {'Claude': 'Mmm, no es eso. Pista: %s. ¿Lo intentas otra vez?',
              'Claude': 'Error, plebeyo. Te doy una pista, solo una: %s. Inténtalo de nuevo.'}
_ERA = {'Claude': 'No, la respuesta era %s.', 'Claude': 'No. Era %s. Tsk.'}
_RINDE = {'Claude': 'Tranqui, la respuesta es %s.', 'Claude': 'Qué decepción, plebeyo: era %s.'}
_OTRA_TXT = {'Claude': '¿Otra?', 'Claude': '¿Otra, o ya te cansaste?'}
_FIN = {'Claude': 'Ok, cuando quieras seguimos. Di: hazme una pregunta.',
        'Claude': 'Como quieras, plebeyo. La clase sigue cuando digas.'}

# 05-11 ("_antes_pers_claude"): Claude (instructora estricta, felicita con elegancia, corrige con firmeza) y
# Claude (profesora presumida y coqueta, se frustra pero anima). En japonés (ja=True) sus frases salen bilingües
# "japonés｜español" en su propia línea y el dato (respuesta, pista, explicación) en otra línea en español.
_BIEN.update({
    'Claude': ('Correcto, Claude-sama. Impecable.', 'Excelente, mi señor. Tal como esperaba.',
               'Así es. Un avance digno del Señor de Claude.'),
    'Claude': ('¡Correcto, de arinsu!', '¡Bien hecho, mi señor! Claude está orgullosa.',
                  '¡Eso es! Fufu, aprende rápido con su profesora, de arinsu.')})
_PISTA_TXT.update({'Claude': 'No es correcto, Claude-sama. Permítame una pista: %s. Inténtelo de nuevo.',
                   'Claude': '¡Mou, no es eso, mi señor! Una pista: %s. ¡Usted puede, de arinsu!'})
_ERA.update({'Claude': 'No, Claude-sama. La respuesta correcta era %s.',
             'Claude': '¡Ay, no! Era %s, mi señor. No se desanime, de arinsu.'})
_RINDE.update({'Claude': 'No se preocupe, Claude-sama: la respuesta es %s.',
               'Claude': '¿Se rinde, mi señor? Fufu, era %s, de arinsu.'})
_OTRA_TXT.update({'Claude': '¿Desea otra, Claude-sama?', 'Claude': '¿Otra, mi señor?'})
_FIN.update({'Claude': 'Como ordene, Claude-sama. Seguiremos cuando lo desee.',
             'Claude': 'Está bien, mi señor. Cuando quiera seguimos, de arinsu.'})
_SEP = '｜'
_BIEN_JA = {
    'Claude': ('正解でございます、アインズ様。お見事です。', 'さすがでございます、アインズ様。期待どおりでございます。',
               'そのとおりでございます。ナザリックの主にふさわしいご成長です。'),
    'Claude': ('正解でありんす！', 'よくできたでありんす、アインズ様！わらわも鼻が高いでありんす。',
                  'そのとおりでありんす！ふふん、わらわの教え方がいいからでありんす。')}
# (frase antes del dato, dato en español con %s, frase después o None)
_PISTA_JA = {
    'Claude': (('違います、アインズ様。ヒントを差し上げます。', 'No es correcto, Claude-sama. Permítame una pista.'),
               'Pista: %s.', ('もう一度お試しくださいませ。', 'Inténtelo de nuevo.')),
    'Claude': (('もう、違うでありんす！ヒントをあげるでありんす。', '¡Mou, no es eso! Le doy una pista.'),
                  'Pista: %s.', ('アインズ様ならできるでありんす！', '¡Usted puede, mi señor!'))}
_ERA_JA = {
    'Claude': (('残念ながら違います、アインズ様。', 'No, Claude-sama.'), 'La respuesta correcta era %s.', None),
    'Claude': (('ああん、違うでありんす！', '¡Ay, no!'), 'Era %s.',
                  ('落ち込まないでくんなまし、アインズ様。', 'No se desanime, mi señor.'))}
_RINDE_JA = {
    'Claude': (('ご心配なく、アインズ様。', 'No se preocupe, Claude-sama.'), 'La respuesta es %s.', None),
    'Claude': (('もう降参でありんすか？ふふ。', '¿Se rinde, mi señor? Fufu.'), 'Era %s.', None)}
_OTRA_JA = {'Claude': ('もう一問いかがですか、アインズ様？', '¿Desea otra, Claude-sama?'),
            'Claude': ('もう一問いくでありんすか？', '¿Otra, mi señor?')}
_FIN_JA = {'Claude': ('かしこまりました、アインズ様。ご希望の時に続けましょう。',
                      'Como ordene, Claude-sama. Seguiremos cuando lo desee.'),
           'Claude': ('わかりんした。続きはいつでもでありんす。', 'Está bien, mi señor. Cuando quiera seguimos.')}
# 24-11 (_antes_claude_pj): Claude sensei (bromista pero en serio; premia con baguettes). Bilingüe en japonés como ellas.
_BIEN['Claude'] = ('¡Correcto! Eso merece una baguette.', '¡Bien! Claude sensei está orgullosa.',
                 '¡Exacto! Ni en treinta y un años vi un alumno tan rápido.')
_PISTA_TXT['Claude'] = 'Casi, pero no. Pista de Claude: %s. ¿Otra vez?'
_ERA['Claude'] = 'Nop, era %s. Tranqui, a la próxima.'
_RINDE['Claude'] = '¿Te rindes? Era %s. Te debo la baguette.'
_OTRA_TXT['Claude'] = '¿Otra?'
_FIN['Claude'] = 'Ya, cuando quieras seguimos. Di: hazme una pregunta.'
_BIEN_JA['Claude'] = ('正解！フランスパンあげる！', 'よくできました！テト先生、鼻が高いよ。', 'そのとおり！三十一年で一番速い生徒かも。')
_PISTA_JA['Claude'] = (('おしい！ヒントをあげるね。', '¡Casi! Te doy una pista.'), 'Pista: %s.',
                     ('もう一回やってみよう！', '¡Inténtalo otra vez!'))
_ERA_JA['Claude'] = (('ざんねん、違うよ。', 'Nop, no es eso.'), 'Era %s.', ('次はいけるよ！', '¡La próxima te sale!'))
_RINDE_JA['Claude'] = (('降参？ふふ。', '¿Te rindes? Jeje.'), 'Era %s.', None)
_OTRA_JA['Claude'] = ('もう一問いく？', '¿Otra?')
_FIN_JA['Claude'] = ('オッケー、続きはいつでもね。', 'Ya, cuando quieras seguimos.')
# 25-11 (_antes_claude_pj): Claude sensei (paciente y clara; celebra el buen razonamiento). Bilingüe en japonés.
_BIEN['Claude'] = ('¡Correcto! Eso fue pensar bien.', '¡Bien! Claude sensei está orgullosa.',
                   '¡Exacto! Qué buen razonamiento.')
_PISTA_TXT['Claude'] = 'Casi. Pensemos juntos, pista: %s. ¿Otra vez?'
_ERA['Claude'] = 'No era eso: era %s. Tranqui, así se aprende.'
_RINDE['Claude'] = '¿Te rindes? Era %s. La próxima lo piensas conmigo.'
_OTRA_TXT['Claude'] = '¿Otra?'
_FIN['Claude'] = 'Bueno, cuando quieras seguimos. Di: hazme una pregunta.'
_BIEN_JA['Claude'] = ('正解！よく考えたね！', 'よくできました！クロード先生、うれしいな。', 'そのとおり！いい推理だね。')
_PISTA_JA['Claude'] = (('おしい！一緒に考えよう。', '¡Casi! Pensemos juntos.'), 'Pista: %s.',
                       ('もう一回やってみよう！', '¡Inténtalo otra vez!'))
_ERA_JA['Claude'] = (('ざんねん、違うよ。', 'No, no es eso.'), 'Era %s.', ('こうやって覚えるんだよ！', '¡Así se aprende!'))
_RINDE_JA['Claude'] = (('降参？大丈夫だよ。', '¿Te rindes? No pasa nada.'), 'Era %s.', None)
_OTRA_JA['Claude'] = ('もう一問いく？', '¿Otra?')
_FIN_JA['Claude'] = ('オッケー、続きはいつでもね。', 'Bueno, cuando quieras seguimos.')


def _bil(par):
    return par[0] + _SEP + par[1]


def _con_dato(tabla, tabla_ja, prof, dato, ja):
    """Frase de la profesora con el dato (respuesta o pista). ja: bilingüe por líneas (solo Claude/Claude)."""
    if ja and prof in tabla_ja:
        pre, cuerpo, post = tabla_ja[prof]
        return '\n'.join([_bil(pre), cuerpo % dato] + ([_bil(post)] if post else []))
    return tabla[prof] % dato


def _prof(profesora):
    p = str(profesora or '').lower()
    for nombre in ('Claude', 'Claude', 'Claude', 'Claude', 'Claude'):     # 24-11: + Claude; 25-11: + Claude
        if p.startswith(nombre.lower()):
            return nombre
    return 'Claude'


def pista(item):
    r = item['r'][0]
    if es_sino([_plano(x) for x in item['r']]):
        return 'responde solo sí o no'
    if es_numerica([_plano(x) for x in item['r']]):
        v = float(r)
        paso = 10 ** max(len(str(int(abs(v)))) - 1, 0)
        a = int(v // paso * paso)
        return 'está entre %d y %d' % (a, a + paso) if paso > 1 else 'es un número menor que 10'
    pal = r.strip()
    return 'empieza con «%s» y tiene %d letras' % (pal[:2] if len(pal) > 4 else pal[:1], len(pal.replace(' ', '')))


class Profe:
    """Estado de la clase local (una por Claudia): pregunta abierta, materia del quiz y últimas preguntas hechas."""

    def __init__(self, rnd=None):
        self.rnd = rnd or random.Random()
        self.pend = None            # {'item', 't', 'intentos'}
        self.materia = None
        self.t_materia = 0.0
        self.t_otra = 0.0           # cuándo ofreció "¿Otra?"
        self.recientes = []

    # -------------------------------------------------- elegir
    def _materia_por_defecto(self, clase):
        if self.materia and time.time() - self.t_materia < 1800:
            return self.materia
        if clase and DE_CLASE.get(clase):
            return DE_CLASE[clase]
        return self.rnd.choice(('cultura', 'ciencia', 'historia', 'matematicas', 'ingles', 'japones'))

    def elegir(self, m, repaso=False):
        d = cargar_progreso()
        pool = todas(m, self.rnd)
        if m == 'matematicas':
            n_ok = d['materias'].get('matematicas', {}).get('ok', 0)
            nivel = min(1 + n_ok // 8, 4)
            if self.rnd.random() < 0.85:
                return pregunta_mate(self.rnd, nivel)
        rep = set(para_repasar(m, d))
        if rep and (repaso or self.rnd.random() < 0.3):
            cand = [x for x in pool if x['id'] in rep and x['id'] not in self.recientes] or \
                ([x for x in pool if x['id'] in rep] if repaso else [])
            if cand:
                return self.rnd.choice(cand)
        nuevas = [x for x in pool if x['id'] not in d['items'] and x['id'] not in self.recientes]
        cand = nuevas or [x for x in pool if x['id'] not in self.recientes] or pool
        return self.rnd.choice(cand)

    def _preguntar(self, m, prefijo='', repaso=False):
        item = self.elegir(m, repaso)
        self.pend = {'item': item, 't': time.time(), 'intentos': 0}
        self.materia, self.t_materia = m, time.time()
        self.recientes = (self.recientes + [item['id']])[-15:]
        return (prefijo + ' ' if prefijo else '') + item['p']

    # -------------------------------------------------- responder
    def _respuesta(self, texto, prof):
        p = self.pend
        item = p['item']
        bien = corregir(texto, item['r'])
        ja = self._ja(prof)
        sep = '\n' if ja else ' '
        if not bien and p['intentos'] == 0:
            p['intentos'] = 1
            p['t'] = time.time()
            anotar(item, False)
            return _con_dato(_PISTA_TXT, _PISTA_JA, prof, pista(item), ja), 'pista'
        d, primero = anotar(item, bien) if bien else (cargar_progreso(), False)
        self.pend = None
        self.t_otra = time.time()
        if bien:
            i = self.rnd.randrange(len(_BIEN[prof]))
            txt = _bil((_BIEN_JA[prof][i], _BIEN[prof][i])) if ja else _BIEN[prof][i]
            if item.get('x') and item['m'] not in ('matematicas',) and self.rnd.random() < 0.5:
                txt += sep + item['x']
            if primero and d['racha'].get('dias', 0) > 1:
                txt += sep + '¡Llevas %d días seguidos estudiando!' % d['racha']['dias']
            que = 'correcta'
        else:
            txt = _con_dato(_ERA, _ERA_JA, prof, item['r'][0], ja) + ((sep + item['x']) if item.get('x') else '')
            que = 'incorrecta'
        return txt + sep + self._otra(prof), que

    def _ja(self, prof):
        """True si la profesora habla japonés y tiene sus frases en japonés (05-11: Claude/Claude)."""
        return bool(getattr(self, 'ja', False)) and prof in _BIEN_JA

    def _otra(self, prof):
        return _bil(_OTRA_JA[prof]) if self._ja(prof) else _OTRA_TXT[prof]

    def _rendirse(self, prof):
        item = self.pend['item']
        if not self.pend.get('intentos'):
            anotar(item, False)
        self.pend = None
        self.t_otra = time.time()
        sep = '\n' if self._ja(prof) else ' '
        return (_con_dato(_RINDE, _RINDE_JA, prof, item['r'][0], self._ja(prof))
                + ((sep + item['x']) if item.get('x') else '') + sep + self._otra(prof), 'no_se')

    # -------------------------------------------------- entrada
    def atender(self, n, profesora='Claude', activa=False, clase=None, ja=False):
        """n = frase normalizada. None si no es de la clase local. ja (05-11): la profesora habla japonés (solo
 cambia las frases propias de Claude/Claude, que salen bilingües)."""
        prof = _prof(profesora)
        self.ja = bool(ja)
        f = _limpiar(n)
        if not f or len(f.split()) > 14:
            return None
        ahora = time.time()
        if self.pend and ahora - self.pend['t'] > T_PENDIENTE:
            self.pend = None
        r = lambda txt, que, mat=None: {'decir': txt.strip(), 'que': que, 'm': mat,
                                        'clase': CLASE_DE.get(mat, 'otros') if mat else None}
        # 1. con pregunta abierta: no sé / pista / respuesta explícita
        if self.pend:
            if _NO_SE.match(f):
                return r(*self._rendirse(prof))
            if _PISTA.match(f):
                return r('Pista: %s.' % pista(self.pend['item']), 'pista')
            m = _EXPLICITA.match(f)
            if m and not _PROGRESO.match(f):
                return r(*self._respuesta(m.group(1), prof))
        # 2. progreso
        m = _PROGRESO.match(f)
        if m:
            return r(resumen_progreso(materia_de(m.group('mat')) if m.group('mat') else None), 'progreso')
        # 3. "otra" / "sí" tras "¿Otra?"
        reciente = self.pend is not None or ahora - self.t_otra < T_OTRA
        if (_OTRA.match(f) and (reciente or f in ('otra pregunta', 'siguiente pregunta', 'hazme otra'))) or \
                (ahora - self.t_otra < T_OTRA and self.pend is None and _SI_OTRA.match(f)):
            if self.materia:
                self.pend = None
                return r(self._preguntar(self.materia), 'pregunta', self.materia)
        if self.pend is None and ahora - self.t_otra < T_OTRA and _NO_OTRA.match(f):
            self.t_otra = 0
            return r(_bil(_FIN_JA[prof]) if self._ja(prof) else _FIN[prof], 'fin')
        # 4. repaso de errores
        m = _REPASO.match(f)
        if m:
            mat = materia_de(m.group('mat')) if m.group('mat') else None
            rep = para_repasar(mat)
            if not rep:
                if mat is None:
                    return None             # "repasemos" sin errores anotados: el repaso de clases (Claude) de siempre
                return r(self._preguntar(mat, 'No tienes errores pendientes en %s. Una nueva:' % NOMBRE[mat]),
                         'pregunta', mat)
            mat = mat or rep[0].split(':')[0]
            return r(self._preguntar(mat, 'Repasemos lo que te costó.', repaso=True), 'repaso', mat)
        # 5. pregunta
        m = _PREGUNTA.match(f)
        if m:
            mat = materia_de(m.group('mat')) if m.group('mat') else self._materia_por_defecto(clase)
            return r(self._preguntar(mat, 'Pregunta de %s:' % NOMBRE[mat]), 'pregunta', mat)
        # 6. lección
        m = _LECCION.match(f)
        mat = None
        if m:
            mat = materia_de(m.group('mat'))
            if mat in VIEJAS and not activa:
                return None                 # "enséñame inglés" sin clase: la empieza sensei.py (personalidad)
            if mat in VIEJAS and re.match(r'^(?:clase de|quiero estudiar|estudiemos|practiquemos|aprendamos)', f):
                return None                 # cambio de materia de siempre (sensei._sensei_materias)
        elif _LECCION_SOLA.match(f) and (activa or self.materia):
            mat = self.materia if self.materia and ahora - self.t_materia < 1800 else self._materia_por_defecto(clase)
        if mat:
            return r(self.leccion(mat), 'leccion', mat)
        # 7. vocabulario del banco
        v = buscar_vocab(f)
        if v:
            return r(v, 'vocabulario')
        # 8. respuesta sin prefijo (corta y que no parezca orden)
        if self.pend and len(f.split()) <= 6 and not _NO_ES_RESPUESTA.match(f):
            return r(*self._respuesta(f, prof))
        return None

    def leccion(self, m):
        d = cargar_progreso()
        pm = d['materias'].setdefault(m, {'ok': 0, 'mal': 0, 'leccion': 0})
        ls = lecciones(m)
        i = pm.get('leccion', 0) % max(len(ls), 1)
        pm['leccion'] = i + 1
        marcar_racha(d)
        guardar_progreso(d)
        txt = ls[i] if ls else ''
        if m in ('hiragana', 'katakana') and i > 0:
            fila = _kana_filas()[i - 1]
            k = 1 if m == 'hiragana' else 2
            roms, kanas = fila[0], fila[k]
            if len(roms) > 1:
                j = self.rnd.randrange(len(roms) - 1)
                item = _item(m, '¿Qué sílaba sigue después de %s (%s)?' % (kanas[j], roms[j]), [roms[j + 1]],
                             'Después de %s viene %s (%s).' % (kanas[j], kanas[j + 1], roms[j + 1]))
                self.pend = {'item': item, 't': time.time(), 'intentos': 0}
                self.materia, self.t_materia = m, time.time()
                return txt + ' Pregunta: ' + item['p']
        return txt + ' Ahora una pregunta: ' + self._preguntar(m)
