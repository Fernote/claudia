"""Respuestas de sí / no a las preguntas de Claude (27-10).

Una sola lista de sinónimos para todos los lugares donde Claude pregunta algo de sí/no ("¿Lo envío?", "¿Pongo X?",
"¿Cierro Word?"...). Cada lugar conserva sus palabras propias ("ponla", "ciérralo", "envíalo"...) y suma estas.

- es_si(texto): "sí", "oka", "bueno", "perfecto", "genial", "ya ", "oka bueno", "bueno dale"... Las muletillas y
 adjetivos ("ya", "bueno", "ok", "perfecto"...) valen solo si TODA la respuesta son palabras de sí o de relleno
 ("perfecto, gracias"); "bueno, pon otra canción" NO es un sí. Las palabras firmes ("sí", "claro", "dale",
 "hazlo"...) valen aunque siga algo corto ("sí, ponla"), hasta max_palabras.
- es_no(texto): "no", "nop", "nel", "mejor no", "ya no", "bueno no", "perfecto pero no", "paso", "ni loco"...
- hay_negacion(texto): si la frase trae una negación clara, nunca cuenta como sí ("bueno no", "ok no", "ya no").
- si(...) / no(...): lo mismo, sumando las palabras propias del lugar.

Todo trabaja sobre texto que se limpia aquí mismo (minúsculas, sin tildes ni signos, espacios simples): se le puede
pasar lo que dijo el usuario tal cual o ya normalizado. Prueba: pruebas\\prueba_si_no.py.
"""
import re
import unicodedata

# --- SÍ firmes: valen aunque siga algo corto ("sí, ponla", "claro, ábrelo")
SI_FUERTE = (
    r'si+', r'sip+', r'sipo', r'si po', r'simon', r'claro(?: que si)?', r'obvio(?: que si)?',
    r'por supuesto(?: que si)?', r'de una', r'hazlo', r'hagamoslo', r'hagale(?: pues)?', r'adelante', r'procede',
    r'correcto', r'exacto', r'efectivamente', r'afirmativo', r'dale+', r'confirmo', r'confirmado',
)

# --- SÍ suaves (muletillas y adjetivos de aprobación): valen solo si toda la respuesta es de sí / relleno
SI_SUAVE = (
    # ok y sus formas (Whisper escribe "Oca" por "oka")
    r'oka+s?', r'oki+s?', r'ok', r'okey', r'okay', r'okei', r'oke', r'oca', r'okidoki', r'oki doki', r'okey dokey',
    r'vale', r'va', r'ya+', r'ya po', r'yapo', r'ya dale', r'bueno', r'buena', r'buena idea', r'que bueno',
    r'seguro(?: que si)?', r'eso(?: es| mismo)?', r'listo', r'esta bien', r'ta bien', r'muy bien', r'bien',
    r'me parece(?: bien)?', r'de acuerdo', r'sale', r'venga', r'aja+', r'ajam', r'aha', r'uhum', r'uh huh',
    r'mhm+', r'mjm', r'mm hmm',
    # adjetivos de aprobación
    r'perfect[oa]', r'genial', r'excelente', r'buenisim[oa]', r'super', r'ideal', r'estupend[oa]',
    r'fantastic[oa]', r'maravillos[oa]', r'increible', r'bacan', r'bakan', r'bkn', r'filete', r'la raja',
    r'de lujo', r'impeque', r'impecable', r'joya', r'me encanta', r'me gusta',
    # con "no" adentro pero son sí (solo como respuesta entera; ver _SI_CON_NO)
    r'por que no', r'porque no', r'como no', r'no hay problema', r'no hay drama', r'sin problema',
)

# --- relleno: no es sí ni no, pero puede acompañar ("perfecto, gracias", "ya , Claude", "sí, por favor")
RELLENO = (
    r'po', r'pues', r'entonces', r'nomas', r'gracias', r'muchas gracias', r'por favor', r'porfa', r'porfis',
    r'altiro', r'al tiro', r'claude', r'claudio', r'claudia', r'ahora', r'ahora mismo', r'amiga', r'mira', r'oye',
    r'eh+', r'ah+', r'm+', r'hm+', r'igual', r'tambien', r'esa', r'ese', r'eso', r'esa misma', r'ese mismo',
    r'mismo', r'y',
)

# --- NO (al comienzo de la respuesta, o después de muletillas: "ya no", "bueno no", "perfecto pero no")
NO_FRASES = (
    r'no+', r'nop', r'nope', r'nopo', r'no po', r'nones', r'nel', r'nanai', r'nah', r'na$', r'negativo',
    r'para nada', r'ni hablar', r'ni loc[oa]', r'ni cagando', r'ni de broma', r'ni en suenos', r'jamas',
    r'nunca', r'tampoco', r'mejor no', r'mejor que no', r'todavia no', r'aun no', r'ahora no', r'hoy no',
    r'creo que no', r'claro que no', r'obvio que no', r'seguro que no', r'por supuesto que no',
    r'paso(?: po| gracias)?$', r'dejal[oa]s?(?! asi)', r'olvidal[oa]s?', r'olvidate', r'cancel\w*',
)

# antes del "no" pueden ir muletillas y conectores: "ya no", "bueno no", "perfecto pero no", "mmm no"
_PREFIJO_NO = SI_FUERTE + SI_SUAVE + RELLENO + (r'pero', r'o sea', r'la verdad', r'pensandolo bien',
                                                 r'sabes que', r'pucha', r'uy', r'ay', r'oh')

# negación clara en cualquier parte: entonces no es sí
NEGACION = re.compile(r'\b(?:no+|nop|nope|nopo|nones|nel|nanai|nah|negativo|nunca|jamas|tampoco|ni hablar|'
                      r'para nada|ni loc[oa]|ni cagando|ni de broma|cancel\w*|olvidal[oa]s?|'
                      r'dejal[oa]s?(?! asi))\b')

# "¿por qué no?", "cómo no", "no hay problema": sí aunque tengan "no" (solo como respuesta entera, con muletillas)
_SI_CON_NO = re.compile(r'^(?:(?:si|claro|bueno|ya|ok|oka|okey|dale|obvio|si po)\s+)*'
                        r'(?:por que no|porque no|como no|no hay problema|no hay drama|sin problema)'
                        r'(?:\s+(?:po|pues|claude|gracias))?$')


def _alt(lista):
    return '|'.join(sorted(lista, key=len, reverse=True))     # las más largas primero


_RE_FUERTE = re.compile(r'^(?:%s)(?: |$)' % _alt(SI_FUERTE))
_RE_SI_PALABRA = re.compile(r'(?:^| )(?:%s|%s)(?= |$)' % (_alt(SI_FUERTE), _alt(SI_SUAVE)))
_RE_TODO_SI = re.compile(r'^(?:(?:%s|%s|%s)(?: |$))+$' % (_alt(SI_FUERTE), _alt(SI_SUAVE), _alt(RELLENO)))
_RE_NO = re.compile(r'^(?:(?:%s) )*?(?:%s)(?: |$)' % (_alt(_PREFIJO_NO), _alt(NO_FRASES)))
_NOMBRES = re.compile(r'^(?:claude|claudio|claudia|claude)\s+')


def limpiar(texto):
    """minúsculas, sin tildes ni signos, letras repetidas de más ("siii" -> "si"), espacios simples, sin el nombre
 al comienzo ("Claude, sí" -> "si"). Sirve con texto crudo o ya normalizado."""
    t = unicodedata.normalize('NFD', (texto or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    t = re.sub(r'([a-z])\1{2,}', r'\1', t)                     # "siii" -> "si", "noooo" -> "no", "okaaa" -> "oka"
    t = re.sub(r'\s+', ' ', t).strip()
    return _NOMBRES.sub('', t)


def _sin_si_con_no(n):
    """quita los "no" que no niegan: "dale no más" (Chile: hazlo), "por qué no" al final."""
    n = re.sub(r'(?<!\bya) no mas$', '', n)                    # "dale no más" sí; "ya no más" no
    n = re.sub(r'\b(?:no hay problema|no hay drama)\b', ' ', n)
    n = re.sub(r'\b(?:por que no|porque no|como no)$', ' ', n)
    return re.sub(r'\s+', ' ', n).strip()


def hay_negacion(texto):
    """True si la respuesta trae una negación clara ("bueno no", "ok no", "ya no", "genial pero no")."""
    n = limpiar(texto)
    if _SI_CON_NO.match(n):
        return False
    return bool(NEGACION.search(_sin_si_con_no(n)))


def es_si(texto, max_palabras=6):
    """True si la respuesta es un sí. Las muletillas/adjetivos valen si toda la respuesta es de sí o relleno
 (hasta 10 palabras); las palabras firmes ("sí", "claro", "dale"...) valen con algo corto detrás (≤ max_palabras)."""
    n = limpiar(texto)
    if not n:
        return False
    if _SI_CON_NO.match(n):
        return True
    if hay_negacion(n):
        return False
    n2 = _sin_si_con_no(n)
    palabras = len(n2.split())
    if palabras <= 10 and _RE_TODO_SI.match(n2) and _RE_SI_PALABRA.search(n2):
        return True
    return bool(_RE_FUERTE.match(n2)) and (max_palabras is None or palabras <= max_palabras)


def es_no(texto, max_palabras=None):
    """True si la respuesta es un no ("no", "nop", "mejor no", "ya no", "bueno no", "perfecto pero no", "paso")."""
    n = limpiar(texto)
    if not n or _SI_CON_NO.match(n):
        return False
    if max_palabras is not None and len(n.split()) > max_palabras:
        return False
    return bool(_RE_NO.match(_sin_si_con_no(n)))


def si(texto, extra=None, corto=None, max_palabras=None, max_general=6):
    """Sí para un lugar: sus palabras propias al comienzo (`extra`, regex de alternativas, como antes; con
 `max_palabras` si el lugar tenía límite), sus muletillas (`corto`, solo en respuestas de ≤ 3 palabras) o las
 generales (es_si). Nunca si hay una negación clara."""
    n = limpiar(texto)
    if not n or hay_negacion(n):
        return False
    palabras = len(n.split())
    if extra and re.match(r'^(?:%s)\b' % extra, n) and (max_palabras is None or palabras <= max_palabras):
        return True
    if corto and re.match(r'^(?:%s)\b' % corto, n) and palabras <= 3:
        return True
    return es_si(n, max_general if max_palabras is None else min(max_general, max_palabras))


def no(texto, extra=None, max_palabras=None, max_general=5):
    """No para un lugar: sus palabras propias al comienzo (`extra`, como antes) o las generales (es_no, solo en
 respuestas cortas: ≤ max_general palabras, así "Ya, eso no hay típica, ¿verdad?" no es una respuesta)."""
    n = limpiar(texto)
    if not n:
        return False
    palabras = len(n.split())
    if max_palabras is not None and palabras > max_palabras:
        return False
    if extra and re.match(r'^(?:%s)\b' % extra, n):
        return True
    return palabras <= max_general and es_no(n)


def respuesta(texto, **kw):
    """'si' | 'no' | None. Gana el no si hay negación."""
    if no(texto, kw.get('no_extra'), kw.get('max_no')):
        return 'no'
    if si(texto, kw.get('si_extra'), kw.get('corto'), kw.get('max_si')):
        return 'si'
    return None
