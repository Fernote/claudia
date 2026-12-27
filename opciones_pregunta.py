"""Botones de respuesta para la app del celular (30-10, "_antes_opciones_celular").

opciones(texto) mira la ÚLTIMA pregunta ("¿...?") de una frase de Claude y devuelve los botones que la app debe mostrar:
- elección "¿X o Y?", "¿X, Y o Z?", "¿A cuál: X o Y?" -> ["X", "Y", ...] (cortas, sin artículos ni "en"/"a" sobrantes,
 máx. 4; "o era otra cosa" no es botón)
- pregunta abierta ("¿Qué le digo a X?", "¿En cuántos minutos...?", "¿Sí?") -> [] (solo micrófono/teclado)
- el resto (sí/no, "responde sí o no", "¿Confirmas?" del guardia) -> ["Sí", "No"]
Función pura: sin red ni estado. Cada botón se manda tal cual por /texto, así que los textos deben ser algo que el
código que espera la respuesta entienda (lo revisa pruebas\\celular\\prueba_opciones.py).
"""
import re
import unicodedata

SI_NO = ['Sí', 'No']
MAX_OPCIONES = 4
MAX_PALABRAS = 6
MAX_LETRAS = 40

ARTICULOS = {'el', 'la', 'los', 'las', 'un', 'una', 'unos', 'unas'}
# palabras que, al empezar la última opción, marcan dónde empieza también la primera ("en Kick o en YouTube")
GUIAS = ARTICULOS | {'en', 'de', 'a', 'al', 'con', 'por', 'para', 'del', 'como', 'que', 'sin'}
SOBRAN = ARTICULOS | {'en', 'a', 'al'}           # se quitan al inicio de cada botón ("de" y "con" se quedan)
PRONOMBRES = {'la', 'lo', 'las', 'los', 'le', 'les', 'me', 'te'}
INTERROGATIVAS = {'que', 'cual', 'cuales', 'cuanto', 'cuanta', 'cuantos', 'cuantas', 'como', 'donde', 'adonde',
                  'quien', 'quienes', 'cuando', 'porque'}
PREPOSICIONES = {'a', 'de', 'en', 'con', 'para', 'por', 'desde', 'hasta', 'sobre'}
ABIERTAS = re.compile(r'^(?:me (?:repites|dices|cuentas|explicas|das)|dime|cuentame|por que)\b')
INTERJECCIONES = {'si', 'eh', 'ah', 'mmm', 'hm', 'hmm', 'que', 'aja', 'mande', 'diga', 'ajam', 'si dime'}
OTRA_COSA = re.compile(r'\b(?:otra cosa|algo mas|otra opcion|que prefieres|prefieres otra|cualquier otra)\b|'
                       r'^(?:o\s+)?(?:es|era|fue|seria|hablas de|te refieres a)\s+(?:otra|otro|algo)\b')


def norm(t):
    t = unicodedata.normalize('NFD', str(t).lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ ]+', ' ', t).split()


def ultima_pregunta(texto):
    """Lo que va entre el último "¿" y su "?" (o "？"). Sin "¿": la última oración que termina en "?"."""
    t = str(texto or '').replace('？', '?').strip()
    if '?' not in t:
        return ''
    i = t.rfind('¿')
    if i >= 0:
        seg = t[i + 1:]
        j = seg.find('?')
        return (seg[:j] if j >= 0 else seg).strip()
    antes = t[:t.rfind('?')]
    return re.split(r'[.!:;\n]\s', antes)[-1].strip()


def _limpiar(op):
    op = re.sub(r'["“”«»]', '', op).strip(' \t,.;:¡!\'')
    w = op.split()
    while len(w) > 1 and norm(w[0]) and norm(w[0])[0] in SOBRAN:
        w = w[1:]
    op = ' '.join(w).strip(' \t,.;:"“”«»\'')
    return op[:1].upper() + op[1:] if op else ''


def _partes(seg):
    """'Lo busco en Kick o en YouTube' -> ['Lo busco en Kick', 'en YouTube']; None si no es una elección."""
    if not re.search(r'\so\s', seg, re.I):
        return None
    trozos = re.split(r'\s*,?\s+o\s+', seg, flags=re.I)
    partes = []
    for k, x in enumerate(trozos):
        if k < len(trozos) - 1 and ',' in x:      # "X, Y o Z": las comas solo valen en una lista con "o"
            partes += [y for y in x.split(',')]
        else:
            partes.append(x)
    partes = [p.strip() for p in partes if p.strip()]
    return partes if len(partes) >= 2 else None


def _recortar_primera(primera, guia):
    """Deja de la primera parte solo lo que corresponde a la opción, mirando con qué palabra empieza la segunda."""
    w = primera.split()
    nw = [(norm(x) or [''])[0] for x in w]
    if guia in GUIAS:
        grupo = ARTICULOS if guia in ARTICULOS else {guia}
        for i in range(len(nw) - 1, -1, -1):
            if nw[i] in grupo and i < len(nw) - 1:
                return ' '.join(w[i:])
    return primera if len(w) <= MAX_PALABRAS else None


def _mayuscula(op):
    return op[:1].upper() + op[1:] if op else ''


def _eleccion(seg):
    lista = None
    pron = False
    entera = False
    if re.search(r':(?!\d)', seg):                 # "¿A cuál: X o Y?", "¿Qué hago con el PC: apagarlo, ... o ...?"
        lista = _partes(re.split(r':(?!\d)', seg, 1)[1].strip())   # (no "7:30")
        if lista is None:
            return None
    else:
        partes = _partes(seg)
        if partes is None:
            return None
        guia = (norm(partes[1]) or [''])[0]
        primera = _recortar_primera(partes[0], guia)
        if primera is None:
            return []
        lista = [primera] + partes[1:]
        if guia in PRONOMBRES and primera == partes[0] and (norm(primera) or [''])[0] in PRONOMBRES:
            # "¿La oculto o la dejo fija?": "la" es pronombre, no artículo -> "La oculto" / "La dejo fija"
            pron = True
        # "¿La canto sola o con Claude también?": la 1.ª quedó entera y parte con pronombre -> no se le quita
        entera = primera == partes[0] and len(primera.split()) >= 2 and (norm(primera) or [''])[0] in PRONOMBRES
    if pron:
        ops = [_mayuscula(p.strip(' \t,.;:"“”«»\'')) for p in lista
               if p.strip() and not OTRA_COSA.search(' '.join(norm(p)))]
        if len(ops) >= 2 and all(len(o.split()) <= MAX_PALABRAS and len(o) <= MAX_LETRAS for o in ops):
            return ops[:MAX_OPCIONES]
        return [] if len(ops) >= 2 else SI_NO
    ops, vistos = [], set()
    for k, p in enumerate(lista):
        if OTRA_COSA.search(' '.join(norm(p))):
            continue
        op = _mayuscula(p.strip(' \t,.;:"“”«»\'')) if (k == 0 and entera) else _limpiar(p)
        if not op:
            continue
        if len(op.split()) > MAX_PALABRAS or len(op) > MAX_LETRAS:
            return []                              # opciones largas: mejor que conteste con sus palabras
        clave = ' '.join(norm(op))
        if clave and clave not in vistos:
            vistos.add(clave)
            ops.append(op)
    if len(ops) < 2:
        return SI_NO if ops else None              # "¿X, o era otra cosa?" = sí/no sobre X
    return _sin_cola_comun(ops)[:MAX_OPCIONES]


def _sin_cola_comun(ops):
    """'Comité A de las 10:00' / 'Comité B de las 10:00' -> 'Comité A' / 'Comité B' (la cola repetida no ayuda a
 elegir y confunde a quien compara la respuesta)."""
    ws = [o.split() for o in ops]
    n = 0
    while all(len(w) > n + 1 for w in ws) and len({w[-1 - n].lower() for w in ws}) == 1:
        n += 1
    # solo una hora repetida ("de las 10:00", "a las 3"): otras colas comunes sí importan ("la pantalla 2")
    while n and not re.match(r'^(?:de|a) las? \d', ' '.join(ws[0][-n:]), re.I):
        n -= 1
    if not n:
        return ops
    out = [' '.join(w[:-n]).rstrip(' ,') for w in ws]
    return out if all(out) and len({o.lower() for o in out}) == len(out) else ops


def opciones(texto):
    """Botones para la pregunta de la frase (ver arriba). Sin pregunta = []."""
    seg = ultima_pregunta(texto)
    if not seg:
        return []
    n = norm(seg)
    todo = ' '.join(norm(texto))
    if not n:
        return []
    if re.search(r'\bsi o no\b', todo) or re.search(r'\b(?:confirmo|confirmas)\b', todo):
        return SI_NO
    if ' '.join(n) in INTERJECCIONES:              # "¿Sí?", "¿Eh?": Claude espera que hables
        return []
    if ABIERTAS.match(' '.join(n)):
        return []
    elec = _eleccion(seg)
    if elec is not None:
        return elec
    w = list(n)
    while len(w) > 1 and w[0] in PREPOSICIONES:    # "¿En cuántos minutos...?", "¿A quién le escribo?"
        w = w[1:]
    if w and w[0] in INTERROGATIVAS:
        return []
    return SI_NO


def limpiar_lista(ops):
    """Opciones exactas que pasa quien pregunta (decir(..., opciones=[...])): textos cortos, sin repetir, máx. 4."""
    out, vistos = [], set()
    for o in ops or []:
        o = str(o).strip()
        k = ' '.join(norm(o))
        if o and k not in vistos:
            vistos.add(k)
            out.append(o[:60])
    return out[:MAX_OPCIONES]
