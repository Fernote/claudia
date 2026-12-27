"""Conversación más natural con Claude (02-12, pedido "TODO lo que se te ocurra para que sea más una conversación natural";
historial "Conversación natural 2 (02-12)"). Solo lógica, 0 tokens, sin dependencias de claudia.py (lo prueba
pruebas\\prueba_conversa.py).

Lo medido (memoria\\historial_chat.jsonl 11-11 a 02-12 + claudia.log de 2 días):
 1. Respuesta DOBLE en japonés: Haiku a veces escribe la idea en español suelto y además la línea "japonés｜español"
 ("¡Chao! Cuídate mucho." + "またね、気をつけて！｜¡Nos vemos, cuídate!"): Claude decía 2 veces lo mismo (6 de 22
 respuestas de Claude en 2 días). `es_repetida` detecta el par (una línea suelta + una bilingüe que dicen lo
 mismo) y Claudia no dice la segunda.
 2. Frases fijas que se repetían igualitas: "No te entendí, ¿me lo repites?" (21 veces), "No estaba haciendo nada."
 (13), "Listo, lo dejé." (12). `variar` rota sinónimos por personalidad (nunca la misma 2 veces seguidas), todas
 con su japonés fijo (traducciones_ja_fijas.json) y pre-grabadas (pregrabar.py).
 3. Ánimo del usuario: "estoy reventado", "qué rabia", "por fin terminé" llegaban a Claude sin pista. `emocion` lo
 detecta local y `linea_emocion` deja 1 línea corta (~20 tokens, solo cuando se nota) para que responda acorde.
 4. Retomar lo que contó: "voy a terminar el informe" / "tengo que llamar a Ana" -> más tarde (>= 1 h, mismo
 día), por iniciativa: "Oye, ¿y al final pudiste terminar el informe?" (`pendientes_del_dia`, `pregunta_retomar`).
 5. Despedidas según la hora y el día ("¡Buenas noches! Que duermas rico." de noche, "buen fin de semana" el viernes).
"""
import hashlib
import random
import re
import time
import unicodedata

_RE_JA = re.compile(r'[぀-ヿ㐀-鿿ｦ-ﾟ]')


def _norm(t):
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


# ------------------------------------------------------------------ 1. líneas repetidas en una respuesta (japonés)
_VACIAS = set((
    'que como cuando donde para pero porque por con sin los las les una uno unos unas del al mas muy ese esa eso este '
    'esta esto aqui ahi asi bien mmm hmm aja ah eh oh uy ya si no te me se le lo la el de en y o a tu mi su sus tus '
    'mis yo nos es son era fue ser estar esta estoy hay muy tan senor senora amo claude sama arinsu jeje jaja bueno '
    'vale ok claro pues entonces tambien solo algo nada todo').split())


def _palabras(es):
    return {w[:5] for w in _norm(es).split() if len(w) >= 3 and w not in _VACIAS and not w.isdigit()}


def lado_es(linea):
    """(español de la línea, ¿era bilingüe "japonés｜español"?)."""
    t = str(linea or '').strip()
    if re.search(r'[｜|]', t):
        izq, der = [x.strip() for x in re.split(r'[｜|]', t, 1)]
        if _RE_JA.search(izq):
            return der, True
        if _RE_JA.search(der):
            return izq, True
        return der or izq, False
    return t, bool(_RE_JA.search(t))


def es_repetida(linea, previas, minimo=0.25):
    """True si `linea` (de una respuesta de Claude con el personaje en japonés) dice lo mismo que alguna de `previas`
 (las líneas ya dichas de ESA respuesta): SOLO el caso de una línea suelta en español + una bilingüe (el error de
 formato de Haiku), con al menos 1 palabra de contenido en común y >= `minimo` de la más corta. Dos líneas
 bilingües nunca se tratan como repetidas (son oraciones distintas). Las marcas [ ... ] nunca."""
    es, bil = lado_es(linea)
    if not es or '[' in str(linea):
        return False
    a = _palabras(es)
    if not a:
        return False
    for p in previas or ():
        es_p, bil_p = lado_es(p)
        if bil_p == bil or not es_p or '[' in str(p):
            continue
        b = _palabras(es_p)
        if not b:
            continue
        comun = a & b
        if comun and len(comun) / float(min(len(a), len(b))) >= minimo:
            return True
    return False


# ------------------------------------------------------------------ 2. variedad de frases fijas
# Cada grupo: la frase de siempre (BASE) y sus sinónimos por estilo. TODAS deben seguir calzando con NO_ENTENDIO de
# claudia.py las de "no_entendi" (cara de duda y diario): llevan "no te entendí", "no entendí", "no te escuché" o
# "me lo repites".
FORMALES = ('mayordoma', 'claude', 'claude', 'claude', 'sensei')
VARIANTES = {
    'no_entendi': {
        'base': 'No te entendí, ¿me lo repites?',
        'normal': ['No te entendí, ¿me lo repites?', '¿Cómo? No te entendí, ¿me lo repites?',
                   'Perdón, no te escuché bien. ¿Otra vez?', 'Uy, no te entendí. ¿Me lo dices de nuevo?',
                   '¿Me lo repites? Se me fue.'],
        'tsundere': ['¿Ah? No te entendí. Habla más claro, ¿ya?', 'Hmph, no te escuché bien. ¿Me lo repites?',
                     'No te entendí, ¿me lo repites?'],
        'kuudere': ['...No te entendí. Otra vez.', 'No te entendí, ¿me lo repites?'],
        'formal': ['Disculpe, no entendí. ¿Me lo repite, por favor?', 'Perdón, no te escuché bien. ¿Otra vez?',
                   'No te entendí, ¿me lo repites?'],
    },
    'nada_que_parar': {
        'base': 'No estaba haciendo nada.',
        'normal': ['No estaba haciendo nada.', 'Tranqui, no estaba haciendo nada.', 'Si no estaba haciendo nada.',
                   'Nada que parar: estaba quietita.'],
        'tsundere': ['¡Si no estaba haciendo nada, baka!', 'No estaba haciendo nada.'],
        'formal': ['No estaba haciendo nada.', 'Tranqui, no estaba haciendo nada.'],
    },
    'lo_deje': {
        'base': 'Listo, lo dejé.',
        'normal': ['Listo, lo dejé.', 'Ya, lo paré.', 'Ok, lo dejo hasta ahí.'],
    },
}
# japonés fijo (también en traducciones_ja_fijas.json: así suenan sin internet y se pre-graban)
JA = {
    '¿Cómo? No te entendí, ¿me lo repites?': 'え？聞き取れなかった、もう一回言って？',
    'Perdón, no te escuché bien. ¿Otra vez?': 'ごめん、よく聞こえなかった。もう一回？',
    'Uy, no te entendí. ¿Me lo dices de nuevo?': 'あれ、わからなかった。もう一度言ってくれる？',
    '¿Me lo repites? Se me fue.': 'もう一回言って？聞き逃しちゃった。',
    '¿Ah? No te entendí. Habla más claro, ¿ya?': 'はあ？わかんなかったよ。もっとはっきり言ってよね。',
    'Hmph, no te escuché bien. ¿Me lo repites?': 'ふん、よく聞こえなかった。もう一回言って？',
    '...No te entendí. Otra vez.': '…聞き取れなかった。もう一回。',
    'Disculpe, no entendí. ¿Me lo repite, por favor?': '失礼いたしました、聞き取れませんでした。もう一度おっしゃっていただけますか？',
    'Tranqui, no estaba haciendo nada.': '大丈夫、何もしてなかったよ。',
    'Si no estaba haciendo nada.': '何もしてなかったけど？',
    'Nada que parar: estaba quietita.': '止めるものはないよ。じっとしてたもん。',
    '¡Si no estaba haciendo nada, baka!': '何もしてなかったってば、バカ！',
    'Ya, lo paré.': 'うん、止めたよ。',
    'Ok, lo dejo hasta ahí.': 'わかった、そこでやめておくね。',
    '¡Buenas noches! Que duermas rico.': 'おやすみ！ぐっすり眠ってね。',
    'Chao, que descanses.': 'またね、ゆっくり休んでね。',
    '¡Chao! Que tengas buen fin de semana.': 'またね！いい週末をね。',
    'Buenas noches. Que descanse bien.': 'おやすみなさいませ。ゆっくりお休みください。',
    'Que tenga un buen fin de semana.': '良い週末をお過ごしください。',
}
_ULTIMA = {}


def _grupo_estilo(clave, estilo):
    g = VARIANTES.get(clave) or {}
    est = str(estilo or 'normal')
    if est in g and est != 'base':
        return g[est]
    if est in FORMALES and 'formal' in g:
        return g['formal']
    return g.get('normal') or [g.get('base', '')]


def variar(clave, estilo='normal', esta_lista=None, azar=random):
    """Frase del grupo `clave` para este estilo, distinta de la última dicha de ese grupo. esta_lista(frase) -> True
 si ya suena enseguida (pre-grabada): se prefieren esas cuando hay al menos 2; si no, cualquiera (todas tienen
 japonés fijo: no esperan a internet)."""
    ops = [x for x in _grupo_estilo(clave, estilo) if x]
    if not ops:
        return (VARIANTES.get(clave) or {}).get('base', '')
    listas = []
    if esta_lista is not None:
        for f in ops:
            try:
                if esta_lista(f):
                    listas.append(f)
            except Exception:
                pass
    if len(listas) >= 2:
        ops = listas
    ult = _ULTIMA.get(clave)
    if len(ops) > 1 and ult in ops:
        ops = [x for x in ops if x != ult]
    f = azar.choice(ops)
    _ULTIMA[clave] = f
    return f


def para_pregrabar(pj=None, pers=None):
    """Todas las variantes (pregrabar.py las graba con la voz del personaje)."""
    out = []
    for g in VARIANTES.values():
        for k, v in g.items():
            for f in ([v] if isinstance(v, str) else v):
                if f and f not in out:
                    out.append(f)
    return out


# ------------------------------------------------------------------ 3. ánimo del usuario
_EMOCIONES = (
    ('cansado', re.compile(
        r'\b(?:estoy|ando|me siento|quede|estamos|ando como|estoy como)\s+(?:muy |super |re |tan |media |medio |'
        r'demasiado )?(?:cansad[oa]s?|agotad[oa]s?|reventad[oa]s?|muert[oa]s?|molid[oa]s?|hech[oa] bolsa|'
        r'hech[oa] pebre|raj(?:ad)?[oa]s?|sin energia|con sueno|con mucho sueno)\b|'
        r'\b(?:que|tengo|me muero de|muerto de|muerta de) (?:sueno|cansancio)\b|\bno doy mas\b|\bestoy chao\b')),
    ('estresado', re.compile(
        r'\b(?:estoy|ando|me siento)\s+(?:muy |super |re |tan )?(?:estresad[oa]|colapsad[oa]|a mil|a full|'
        r'con mucha pega|tapad[oa] de pega|saturad[oa]|ansios[oa]|nervios[oa])\b|'
        r'\btengo (?:demasiada|mucha|harta|un monton de) (?:pega|trabajo|cosas que hacer)\b|\bno me da el tiempo\b|'
        r'\bque estres\b')),
    ('frustrado', re.compile(
        r'\b(?:que rabia|me da rabia|me carga|estoy chat[oa]|estoy hart[oa]|estoy enojad[oa]|estoy choread[oa]|'
        r'me tiene chat[oa]|no funciona nada|otra vez lo mismo|puta la wea|que wea|nada me resulta|me frustra|'
        r'estoy frustrad[oa]|odio esto|que lata)\b')),
    ('triste', re.compile(
        r'\b(?:estoy|ando|me siento)\s+(?:muy |super |re |tan |medio |media )?(?:triste|bajonead[oa]|deprimid[oa]|'
        r'mal|pal piso|para el piso|sol[oa])\b|\bque pena\b|\btuve un mal dia\b|\bme fue mal\b|\bun dia de mierda\b')),
    ('contento', re.compile(
        r'\b(?:estoy|ando|me siento)\s+(?:muy |super |re |tan )?(?:feliz|content[oa]|motivad[oa]|happy|chocho|'
        r'chocha)\b|\bme fue (?:bien|super bien|la raja|excelente)\b|\b(?:lo logre|lo logramos|por fin termine|'
        r'al fin termine|termine todo|salio todo bien|que bacan|la raja|que buena noticia|me aprobaron|gane)\b')),
)
PISTA = {
    'cansado': 'suena cansado: responde suave y corto, con cariño, sin proponerle tareas',
    'estresado': 'suena estresado: responde breve y con calma, dale ánimo sin sermones',
    'frustrado': 'suena frustrado: responde breve y con calma, sin sermones ni bromas pesadas',
    'triste': 'suena triste: responde con cariño y cercanía, sin consejos largos',
    'contento': 'suena contento: alégrate con él, con energía',
}


def emocion(n):
    """Ánimo que se nota en la frase normalizada (sin tildes) o None."""
    s = _norm(n)
    if not s:
        return None
    for nombre, rx in _EMOCIONES:
        if rx.search(s):
            return nombre
    return None


def linea_emocion(n):
    """"[Ánimo del usuario: ...]\\n" (~20 tokens) o '' si no se nota nada."""
    e = emocion(n)
    return '[Ánimo del usuario (pista, no la cites): %s.]\n' % PISTA[e] if e else ''


# ------------------------------------------------------------------ 4. retomar lo que contó en el día
# solo verbos "de cosas que se hacen" (así nunca pregunta "¿al final pudiste ver?" o "¿pudiste apagar?")
_VERBOS = ('terminar', 'entregar', 'mandar', 'enviar', 'revisar', 'llamar', 'preparar', 'estudiar', 'arreglar',
           'comprar', 'limpiar', 'ordenar', 'cocinar', 'almorzar', 'cenar', 'dormir', 'descansar', 'banar', 'duchar',
           'hablar con', 'escribir', 'cancelar', 'avanzar', 'presentar', 'rendir', 'juntarme con', 'reunirme con',
           'hacer el', 'hacer la', 'hacer los', 'hacer las', 'hacer un', 'hacer una', 'hacer mi', 'hacer mis',
           'ir al medico', 'ir al doctor', 'ir al dentista', 'ir al banco', 'ir al super', 'ir a la feria',
           'ir al gimnasio', 'ir al gym', 'ir a la oficina', 'ir a comprar', 'salir a', 'cortarme el pelo',
           'lavar', 'tender', 'planchar', 'subir', 'cerrar el', 'cerrar la', 'responder', 'contestar', 'aprobar',
           'firmar', 'retirar', 'buscar a', 'ir a buscar')
_INTRO = re.compile(r'\b(?:voy a|tengo que|me toca|debo|necesito|hoy tengo que|despues voy a|despues tengo que|'
                    r'mas rato voy a|mas rato tengo que|en un rato voy a|ahora voy a)\s+(.+)$')
_CORTE = re.compile(r'\s+(?:y despues|y luego|y tambien|pero|porque|para que|asi que|y ahi|y eso|o sea|mientras)\b'
                    r'|\s+y\s+(?=\w+(?:ar|er|ir)\b)')
_ORDEN_A_CLAUDE = re.compile(r'\b(?:claude|claudia|claude|claude|claude|claude|puedes|podrias|recuerdame|recordame|'
                           r'avisame|anota|anotame|agenda|pon|ponme|abre|abreme|cierra|apaga|prende|busca)\b')
TRABAJO = re.compile(r'\b(?:informe|resumen|reunion|encargo|proyecto|pega|mensaje|cliente|jefe|oficina|tdr|gantt|'
                     r'presentacion|propuesta|licitacion|registro|horas extra|minuta|contrato|ana)\b')


def _a_segunda_persona(s):
    """"terminar mi informe" -> "terminar tu informe"; "bañarme" -> "bañarte"; "conmigo" -> "contigo"."""
    s = re.sub(r'\bmis\b', 'tus', s, flags=re.I)
    s = re.sub(r'\bmi\b', 'tu', s, flags=re.I)
    s = re.sub(r'\bconmigo\b', 'contigo', s, flags=re.I)
    s = re.sub(r'\bme\b', 'te', s, flags=re.I)
    s = re.sub(r'\b(\w+(?:ar|er|ir))me\b', r'\1te', s)
    return s


def extraer_pendiente(texto):
    """De lo que dijo el usuario, la cosa que va a hacer en infinitivo ("terminar el informe") o ''."""
    crudo = str(texto or '').split('\n[', 1)[0]
    if '?' in crudo or '¿' in crudo:
        return ''
    ow = re.sub(r'[^\w\s]', ' ', crudo).split()      # palabras originales (con tildes, ñ y mayúsculas)
    nw = [_norm(w) or w for w in ow]                          # las mismas, sin tildes (1 a 1)
    s = ' '.join(nw)
    if not s or len(nw) > 25:
        return ''
    m = _INTRO.search(s)
    if not m:
        return ''
    resto = m.group(1)
    resto = _CORTE.split(resto, 1)[0].strip()
    i0 = len(s[:m.start(1)].split())
    original = ' '.join(ow[i0:i0 + len(resto.split())])
    if _ORDEN_A_CLAUDE.search(resto):
        return ''
    if not any(resto == v or resto.startswith(v + ' ') or resto.startswith(v + 'me') for v in _VERBOS):
        return ''
    pal = resto.split()
    if len(pal) > 8:
        return ''
    if len(pal) == 1 and pal[0] in ('terminar', 'revisar', 'mandar', 'enviar', 'entregar', 'preparar', 'subir',
                                    'responder', 'contestar', 'aprobar', 'firmar', 'retirar', 'presentar'):
        return ''          # "tengo que terminar" sin decir qué: la pregunta quedaría vacía
    return _a_segunda_persona(original or resto)


def _hecho_despues(inf, textos_despues):
    """¿Más tarde contó que ya lo hizo? ("ya terminé", "terminé el informe", "lo mandé")."""
    v = _norm(inf).split()[0]
    v = re.sub(r'((?:a|e|i)r)(?:te|se|me)$', r'\1', v)
    raiz = v[:-2] if v.endswith(('ar', 'er', 'ir')) else v
    if len(raiz) < 3:
        return False
    rx = re.compile(r'\b(?:ya )?(?:lo |la |los |las )?%s(?:e|i|amos|imos|ado|ido)\b' % re.escape(raiz))
    return any(rx.search(_norm(t)) for t in textos_despues)


def pendientes_del_dia(mensajes, ahora=None, espera_min=60, max_horas=10):
    """[(t, infinitivo, clave)] de lo que el usuario dijo HOY que iba a hacer, con >= `espera_min` minutos y <=
 `max_horas` horas, que no volvió a contar como hecho. `mensajes` = historial_chat.leer() (roles 'tu', 'claude')."""
    ahora = time.time() if ahora is None else float(ahora)
    hoy = time.localtime(ahora)[:3]
    tus = [m for m in (mensajes or []) if isinstance(m, dict) and m.get('rol') == 'tu']
    out = []
    vistos = set()
    for i, m in enumerate(tus):
        t = float(m.get('t') or 0)
        if time.localtime(t)[:3] != hoy:
            continue
        edad = ahora - t
        if edad < espera_min * 60 or edad > max_horas * 3600:
            continue
        inf = extraer_pendiente(m.get('texto'))
        if not inf or inf in vistos:
            continue
        if _hecho_despues(inf, [x.get('texto') for x in tus[i + 1:]]):
            continue
        vistos.add(inf)
        clave = 'retomar|%s|%s' % (time.strftime('%Y-%m-%d', time.localtime(t)),
                                   hashlib.md5(inf.encode('utf-8')).hexdigest()[:8])
        out.append((t, inf, clave))
    return out


_PREGUNTAS = {
    'normal': ('Oye, ¿y al final pudiste {x}?', 'Oye, ¿cómo te fue? ¿Pudiste {x}?', '¿Y? ¿Alcanzaste a {x}?'),
    'tsundere': ('Oye... ¿al final pudiste {x}? N-no es que me importe.', '¿Y? ¿Pudiste {x} o no?'),
    'yandere': ('Oye, ¿al final pudiste {x}? Me quedé pensando en ti.',),
    'kuudere': ('...¿Pudiste {x}?',),
    'genki': ('¡Oye! ¿Al final pudiste {x}?',),
    'formal': ('Disculpe, ¿al final pudo {x}?',),
}


def pregunta_retomar(inf, estilo='normal', azar=random):
    est = str(estilo or 'normal')
    if est in FORMALES:
        inf = re.sub(r'\btus\b', 'sus', re.sub(r'\btu\b', 'su', inf))
        inf = re.sub(r'\b(\w+(?:ar|er|ir))te\b', r'\1se', re.sub(r'\bte\b', 'se', inf))
        inf = re.sub(r'\bcontigo\b', 'con usted', inf)
        ops = _PREGUNTAS['formal']
    else:
        ops = _PREGUNTAS.get(est) or _PREGUNTAS['normal']
    return azar.choice(ops).format(x=inf)


def fuente_retomar(mensajes, ahora, ya_dicho, n_hoy, maximo=2, espera_min=60, laboral=True, estilo='normal',
                   azar=random):
    """Para iniciativa.py: (texto, clave) con la pregunta de lo más antiguo pendiente, o None. Una vez por cosa
 (`ya_dicho(clave)`), máximo `maximo` al día; el fin de semana nada de pega (TRABAJO)."""
    if n_hoy >= maximo:
        return None
    for _t, inf, clave in pendientes_del_dia(mensajes, ahora, espera_min):
        try:
            if ya_dicho(clave):
                continue
        except Exception:
            continue
        if not laboral and TRABAJO.search(inf):
            continue
        return pregunta_retomar(inf, estilo, azar), clave
    return None


# ------------------------------------------------------------------ 5. despedidas según hora y día
def despedida(estilo='normal', ahora=None, azar=random):
    """Despedida que toma en cuenta la hora (de noche "que duermas rico") y el viernes/sábado tarde ("buen fin de
 semana"), o None para usar las de siempre."""
    lt = time.localtime(time.time() if ahora is None else ahora)
    h, dow = lt.tm_hour, lt.tm_wday
    formal = str(estilo or '') in FORMALES
    if h >= 22 or h < 5:
        return 'Buenas noches. Que descanse bien.' if formal else azar.choice(
            ('¡Buenas noches! Que duermas rico.', 'Chao, que descanses.'))
    if dow == 4 and h >= 16:
        return 'Que tenga un buen fin de semana.' if formal else '¡Chao! Que tengas buen fin de semana.'
    return None


FRASES_FIJAS = tuple(JA.keys())
