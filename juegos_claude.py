# -*- coding: utf-8 -*-
"""Juegos simples con Claude (12-11-2026, idea 23 de informes\\pendientes_ideas_20261112.md; respaldos
_antes_juegos_claude_20261112; docs\\HISTORIAL_TECNICO.md "Juegos con Claude"). 0 tokens, todo local.

 - Piedra, papel o tijera ("cachipún"): "Claude, juguemos piedra, papel o tijera" -> la chibi hace el jan-ken
 (juegos\\preparando) y Claude dice "¡Piedra, papel o tijera...!" y escucha SIN nombre (pc_pendiente, la misma
 ventana de "escuchar tras una pregunta"). Tú dices "piedra" / "papel" / "tijera": ella YA había elegido la suya
 antes de oírte (al azar; queda en claudia.log), la muestra (juegos\\piedra|papel|tijera), luego gana / pierde /
 empate y una emoción (emociones\\...) según el personaje y la personalidad, con la frase y el marcador
 ("Voy ganando 2 a 1"). "otra" / "sí" = otra ronda; o di directo tu jugada. "ya no juguemos" / "no" = fin.
 - Adivina el número: "Claude, juguemos a adivinar el número" -> piensa un número del 1 al 100
 (juegos\\pensando_numero); tú dices números y ella contesta "más alto" / "más bajo" (juegos\\adivina_mal) hasta
 que aciertas (juegos\\adivina_bien + emoción). "me rindo" = te lo dice.
 - "Claude, juguemos algo" = "¿Cachipún o adivina el número?".

La chibi recibe la animación por estado_vivo (evento "anim|<carpeta>/<nombre>:<segundos>[*]|..."; '*' = saltito al
empezar ese paso) y la pinta avatar3d\\juegos_chibi.js con las imágenes de chibi\\[<pj>\\]juegos|emociones|saludo\\
(si a un personaje le falta una, una cara que ya tiene). Frases "japonés｜español" (como celebrar.py).
Config: "juegos_claude" (true). Prueba: pruebas\\prueba_juegos_claude.py y pruebas\\juegos_claude\\simular.mjs.
"""
import random
import re
import time
import unicodedata

SEP_JA = '｜'
JUGADAS = ('piedra', 'papel', 'tijera')
GANA_A = {'piedra': 'tijera', 'papel': 'piedra', 'tijera': 'papel'}      # la clave le gana al valor
JA_JUGADA = {'piedra': 'グー', 'papel': 'パー', 'tijera': 'チョキ'}
VENCE_S = 180.0              # sin jugar este rato, la partida se olvida
NUM_MAX = 100

# ------------------------------------------------------------------------------------------------ frases
# Cada frase "japonés｜español". {mia}/{mia_ja} = su jugada, {tuya} = la tuya, {n} número, {k} intentos,
# {marcador}/{marcador_ja}. Faltantes: la personalidad normal del personaje y, si no, Claude normal (por clave).
FRASES = {
    'claude': {    # 25-11 (_antes_claude_pj)
        'normal': {
            'menu': ['何して遊ぶ？じゃんけん？数当て？｜¿A qué jugamos? ¿Cachipún o adivinar el número?'],
            'inicio_ppt': ['じゃんけん…ちゃんと考えて出すよ！｜Piedra, papel o tijera... ¡esta vez lo pienso bien!'],
            'gano': ['{mia_ja}！クロードの勝ち！読み通りだね。｜¡{mia}! ¡Gané yo! Lo tenía calculado.'],
            'perdi': ['{mia_ja}…負けちゃった！もう一回！｜{mia}... ¡perdí! ¡Otra!'],
            'empate': ['{mia_ja}！あいこだね。考えることは同じかな？｜¡{mia}! Empate. ¿Pensamos igual?'],
            'otra': ['もう一回やる？｜¿Otra?'],
            'final_gano': ['クロードの勝ち！いい勝負だったね。｜¡Gané yo! Buena partida.'],
            'final_perdi': ['あなたの勝ち！おめでとう！｜¡Ganaste tú! Felicitaciones.'],
            'inicio_num': ['1から100の数を考えたよ。ヒントは出すから当ててみて！｜Pensé un número del 1 al 100. ¡Adivínalo, te doy pistas!'],
            'acierto': ['正解！{n}だったよ！いい推理！｜¡Correcto! Era el {n}. ¡Buen razonamiento!'],
        },
    },
}

# emociones (carpeta emociones\) por resultado: personaje/personalidad -> lista (al azar)
EMO = {
    'gano': {'normal': ['alegria_1', 'alegria_2', 'emocionada'], 'tsundere': ['orgullosa'], 'kuudere': ['orgullosa'],
             'sensei': ['orgullosa'], 'brujita': ['orgullosa', 'emocionada'], 'genki': ['emocionada'],
             'mayordoma': ['verguenza'], 'yandere': ['alegria_2'],
             'claude': ['alegria_2', 'orgullosa']},
    'perdi': {'normal': ['tristeza_1', 'tristeza_2'], 'tsundere': ['enojo'], 'kuudere': ['tristeza_1'],
              'genki': ['tristeza_2', 'enojo'], 'mayordoma': ['alegria_1'], 'yandere': ['verguenza'],
              'claude': ['sorpresa', 'tristeza_1']},
    'empate': {'normal': ['sorpresa']},
    'final_gano': {'normal': ['orgullosa']},
    'final_perdi': {'normal': ['tristeza_2'], 'tsundere': ['enojo'], 'claude': ['emocionada'], 'mayordoma': ['alegria_1'],
                    'claude': ['enojo']},
    'final_empate': {'normal': ['alegria_2']},
    'final_nada': {'normal': ['aburrida_juego']},
    'acierto': {'normal': ['sorpresa', 'alegria_1'], 'claude': ['emocionada'], 'tsundere': ['verguenza']},
    'rindo': {'normal': ['orgullosa']},
}
CON_SALTO = {'alegria_1', 'alegria_2', 'emocionada', 'orgullosa'}


def _clave_est(pj, estilo):
    return 'normal' if estilo in (None, '', pj, 'claude') else estilo


def frase(clave, pj='claude', estilo='normal', idioma='es', azar=None, **vals):
    """La frase `clave` del personaje/personalidad ("japonés｜español" si idioma == 'ja'; si no, el español),
 con {mia}, {n}... ya puestos."""
    azar = azar or random
    pj = pj if pj in FRASES else 'claude'
    est = _clave_est(pj, estilo)
    opciones = None
    for p, e in ((pj, est), (pj, 'normal'), ('claude', est if pj == 'claude' else 'normal'), ('claude', 'normal')):
        opciones = ((FRASES.get(p) or {}).get(e) or {}).get(clave)
        if opciones:
            break
    elegida = azar.choice(opciones)
    ja, es = elegida.split(SEP_JA, 1) if SEP_JA in elegida else ('', elegida)
    es = es.format(**vals)
    if idioma == 'ja' and ja:
        return ja.format(**vals) + SEP_JA + es
    return es.strip()


def emocion(clave, pj='claude', estilo='normal', azar=None):
    azar = azar or random
    t = EMO.get(clave) or {}
    est = _clave_est(pj, estilo)
    ops = (t.get(est) if pj == 'claude' else None) or t.get(pj) or t.get(est) or t.get('normal') or ['alegria_1']
    return azar.choice(ops)


def marcador(u, m, idioma='es', final=False):
    """"Voy ganando 2 a 1" (o "Quedó 2 a 1." al terminar). u = tus puntos, m = los de Claude. 0 a 0 = ''."""
    if not u and not m:
        return ''
    if final:
        es, ja = 'Quedó %d a %d.' % (max(u, m), min(u, m)), '%d対%dでした。' % (max(u, m), min(u, m))
    elif u == m:
        es, ja = 'Vamos empatados, %d a %d.' % (u, m), '%d対%dで同点だね。' % (u, m)
    elif u > m:
        es, ja = 'Vas ganando %d a %d.' % (u, m), '%d対%dであなたのリード。' % (u, m)
    else:
        es, ja = 'Voy ganando %d a %d.' % (m, u), '%d対%dで私のリード。' % (m, u)
    return (ja + SEP_JA + es) if idioma == 'ja' else es


def juntar(*partes, idioma='es'):
    """Une frases "ja｜es" en una sola "ja ja｜es es" (decir lee el japonés y muestra el español)."""
    partes = [p for p in partes if p]
    if idioma != 'ja':
        return ' '.join(p.split(SEP_JA, 1)[-1].strip() for p in partes)
    ja = ' '.join(p.split(SEP_JA, 1)[0].strip() for p in partes if SEP_JA in p)
    es = ' '.join(p.split(SEP_JA, 1)[-1].strip() for p in partes)
    return ja + SEP_JA + es


# ------------------------------------------------------------------------------------------------ animación
def anim(*pasos):
    """Evento de estado_vivo para la chibi: anim('juegos/piedra', 2.0) ... -> 'anim|juegos/piedra:2|...'.
 Cada paso (nombre, segundos[, salto])."""
    out = []
    for p in pasos:
        n, s = p[0], p[1]
        out.append('%s:%s%s' % (n, ('%.1f' % s).rstrip('0').rstrip('.'), '*' if len(p) > 2 and p[2] else ''))
    return 'anim|' + '|'.join(out)


ANIM_FIN = 'anim|fin'


# ------------------------------------------------------------------------------------------------ entender
def _n(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_PRE = re.compile(r'^(?:(?:oye|hey|ey|hola|mira|ya|bueno|ok|oka|okey|dale)\s+)*'
                  r'(?:(?:claude|claude|claudia|claude|claude|claude)\s+)?(?:oye\s+)?')
_JUGAR = r'(?:juguemos|jugamos|jugemos|juegas|juega|jugar|vamos a jugar|quiero jugar|podemos jugar|hagamos)'
_PPT = (r'(?:(?:un|una|al|a la|a|el)\s+)?(?:cachipun|cachipum|cachipu|ca chi pun|piedra\s+papel\s+(?:o|y|e|or)?\s*'
        r'tijeras?|piedra papel tijeras?|jan\s*ken(?:\s*pon|\s*po)?|yankenpo|janken)')
_NUM = (r'(?:a\s+)?(?:adivinar|adivina|adivinemos|achuntar(?:le)?)\s+(?:(?:el|un|tu|al)\s+)?(?:numero|numerito)'
        r'(?:\s+(?:del|de)\s+(?:1|uno)\s+(?:al|a)\s+(?:100|cien))?')
_COLA = r'(?:\s+(?:conmigo|un rato|claude|po|ya|ahora|por favor|porfa|otra vez|de nuevo))*$'
RX_PPT = re.compile(r'^(?:' + _JUGAR + r'\s+(?:a\s+)?(?:un\s+)?)?' + _PPT + _COLA)
RX_PPT2 = re.compile(r'^' + _JUGAR + r'\s+' + _PPT + _COLA)
RX_NUM = re.compile(r'^(?:' + _JUGAR + r'\s+)?' + _NUM + _COLA)
RX_NUM2 = re.compile(r'^(?:piensa|piensate|elige)\s+(?:en\s+)?un\s+numero\s+(?:del|de)\s+(?:1|uno)\s+(?:al|a)\s+'
                     r'(?:100|cien)(?:\s+y\s+(?:yo\s+)?(?:lo\s+)?adivino)?' + _COLA)
RX_MENU = re.compile(r'^(?:juguemos|jugamos|vamos a jugar|quiero jugar|podemos jugar|juega conmigo|juguemos algo|'
                     r'quieres jugar)\s*(?:a\s+)?(?:algo|un juego|un jueguito|conmigo|algun juego|un rato)?' + _COLA)


def entender(texto):
    """'ppt' | 'num' | 'menu' | 'cancion' | 'trivia' | None (empezar un juego). Preguntas sueltas ("¿cómo se
 juega...?") -> None. 26-11 (_antes_juegos_anime): 'cancion' / 'trivia' = juegos de anime (juegos_anime.py)."""
    try:
        import juegos_anime
        que = juegos_anime.entender(texto)
        if que:
            return que
    except Exception:
        pass
    crudo = str(texto or '')
    n = _PRE.sub('', _n(crudo)).strip()
    if not n or len(n.split()) > 12:
        return None
    if re.search(r'\b(?:como se|reglas|que es|quien invento|historia)\b', n):
        return None
    if RX_PPT2.match(n) or RX_PPT.match(n):
        return 'ppt'
    if RX_NUM.match(n) or RX_NUM2.match(n):
        return 'num'
    if RX_MENU.match(n) and not re.search(r'\b(?:lol|league|valorant|minecraft|aion|steam)\b', n):
        return 'menu'
    return None


_VARIANTES = {
    'piedra': r'piedra|piedras|piedrita|pierda|pie dra|gu|guu|goo|roca|puno|la piedra',
    'papel': r'papel|papeles|papelito|pa pel|papa|pape|pa|paa|hoja|el papel',
    'tijera': r'tijera|tijeras|tijerita|ti jera|ti jeras|tejera|tejeras|chijera|chiquera|choki|chokki|tixera|la tijera|las tijeras',
}
_RX_JUG = {k: re.compile(r'(?:^|\s)(?:' + v + r')(?:\s|$)') for k, v in _VARIANTES.items()}
_YO = r'(?:(?:yo|saco|elijo|y yo|pues|entonces|mmm|em|eh|este|ehh)\s+)*'


def jugada(texto):
    """'piedra' | 'papel' | 'tijera' | None ("¡Tijera!", "yo saco papel", "piedra piedra")."""
    n = _PRE.sub('', _n(texto)).strip()
    if not n or len(n.split()) > 5:
        return None
    n2 = re.sub(r'^' + _YO, '', n).strip()
    hay = [k for k, rx in _RX_JUG.items() if rx.search(' ' + n2 + ' ')]
    if len(hay) == 1:
        return hay[0]
    if not hay and len(n2.split()) == 1:            # parecido (Whisper): "tijerra", "piedr"
        import difflib
        m = difflib.get_close_matches(n2, list(JUGADAS), n=1, cutoff=0.75)
        return m[0] if m else None
    return None


_UNI = {'cero': 0, 'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6,
        'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14,
        'quince': 15, 'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20,
        'veintiuno': 21, 'veintiun': 21, 'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25,
        'veintiseis': 26, 'veintisiete': 27, 'veintiocho': 28, 'veintinueve': 29, 'cien': 100, 'ciento': 100}
_DEC = {'treinta': 30, 'cuarenta': 40, 'cincuenta': 50, 'sesenta': 60, 'setenta': 70, 'ochenta': 80, 'noventa': 90}


def numero(texto):
    """El número dicho ("42", "el cuarenta y dos", "creo que 7", "¿es el 50?") o None."""
    n = _n(texto)
    if not n or len(n.split()) > 8:
        return None
    m = re.findall(r'\b(\d{1,3})\b', n)
    if len(m) == 1:
        return int(m[0])
    if len(m) > 1:
        return None
    pal = n.split()
    for i, w in enumerate(pal):
        if w in _DEC:
            v = _DEC[w]
            if i + 2 < len(pal) and pal[i + 1] == 'y' and pal[i + 2] in _UNI and _UNI[pal[i + 2]] < 10:
                v += _UNI[pal[i + 2]]
            return v
        if w in _UNI and w not in ('un', 'una') or (w in ('un', 'una', 'uno') and len(pal) <= 2):
            return _UNI[w]
    return None


RX_OTRA = re.compile(r'^(?:si|sip|dale|ya|ok|okey|bueno|claro|obvio|de una|vamos|va|otra|otra vez|otra mas|una mas|'
                     r'de nuevo|otra ronda|otra partida|revancha|quiero la revancha|juguemos otra|otra po|'
                     r'si otra|si dale|dale otra|ya otra|vamos otra|bueno otra|sigamos|sigamos jugando)'
                     r'(?:\s+(?:claude|po|vez|por favor|porfa|ronda))*$')
RX_FIN = re.compile(r'^(?:no|nop|nel|mejor no|no gracias|no mas|ya no|basta|suficiente|termina|terminemos|'
                    r'ya no juguemos|no juguemos|no juguemos mas|ya no quiero jugar|no quiero jugar|no quiero jugar mas|'
                    r'no sigamos|dejemos(?:lo)?(?: hasta aqui| ahi)?|'
                    r'para|paremos|me aburri|ya me aburri|no quiero mas|ya estuvo|ya fue|chao|eso es todo|'
                    r'fin del juego|se acabo|salir del juego|sal del juego|deja de jugar|dejemos de jugar|'
                    r'ya no mas|otro dia|despues|mas rato|luego)(?:\s+(?:claude|po|gracias|por ahora|jugar|ya|'
                    r'mas|por hoy|de jugar))*$')
RX_RINDO = re.compile(r'^(?:me rindo|ya me rindo|me rendi|dime(?:lo)?|dime el numero|cual era|cual es|no se|'
                      r'no tengo idea|no lo se|ni idea|me doy por vencido|me doy por vencida)(?:\s+(?:claude|po|ya))*$')


def respuesta(texto, juego, etapa):
    """Lo que dijo el usuario durante el juego -> ('jugada', x) | ('numero', n) | ('otra', None) | ('fin', None) |
 ('rindo', None) | ('nuevo', 'ppt'|'num') | ('cambiar', None) | ('raro', None) (corto, no se entendió) |
 None (otra orden: se atiende como siempre y el juego termina)."""
    n = _PRE.sub('', _n(texto)).strip()
    nuevo = entender(texto)
    if nuevo in ('ppt', 'num', 'cancion', 'trivia'):      # 26-11: + juegos de anime (los empieza funciones_dia)
        return ('nuevo', nuevo)
    if not n:
        return ('raro', None)
    if RX_FIN.match(n):
        return ('fin', None)
    if juego == 'menu':
        if re.search(r'\b(?:trivia|preguntas?|quiz)\b', n):                     # 26-11: juegos de anime
            return ('nuevo', 'trivia')
        if re.search(r'\b(?:anime|animes|opening|openings|cancion|canciones)\b', n):
            return ('nuevo', 'cancion')
        if re.search(r'\b(?:cachipun|cachipum|piedra|papel|tijeras?|jan ?ken)\b', n) or n in ('el primero', 'el uno', 'la primera'):
            return ('nuevo', 'ppt')
        if re.search(r'\b(?:numero|adivin\w*|el segundo|la segunda|el dos)\b', n):
            return ('nuevo', 'num')
        return ('raro', None) if len(n.split()) <= 1 else None
    if juego == 'ppt':
        j = jugada(texto)
        if j:
            return ('jugada', j)
        if RX_OTRA.match(n):
            return ('otra', None)
    if juego == 'num':
        if etapa == 'otra' and RX_OTRA.match(n):
            return ('otra', None)
        if RX_RINDO.match(n):
            return ('rindo', None) if etapa != 'otra' else ('fin', None)
        x = numero(texto)
        if x is not None and etapa != 'otra':
            return ('numero', x)
        if RX_OTRA.match(n):
            return ('otra', None)
    if len(n.split()) <= 1:                         # una palabra suelta que no se entendió ("pie", "eh")
        return ('raro', None)
    return None


# ------------------------------------------------------------------------------------------------ partida
class Partida:
    """Estado de un juego. Nada de hablar aquí: devuelve (frase, evento_anim, sigue_pendiente)."""

    def __init__(self, juego, pj='claude', estilo='normal', idioma='es', azar=None, ahora=None, log=None):
        self.juego = juego                       # 'ppt' | 'num' | 'menu'
        self.pj, self.estilo, self.idioma = pj, estilo, idioma
        self.azar = azar or random.Random()
        self.log = log or (lambda *a, **k: None)
        self.t = time.time() if ahora is None else ahora
        self.u = self.m = self.e = 0             # puntos tuyos, de Claude, empates
        self.rondas = 0
        self.etapa = 'jugar'                     # 'jugar' | 'otra'
        self.mia = None
        self.secreto = None
        self.intentos = 0
        self.raros = 0

    def _f(self, clave, **v):
        return frase(clave, self.pj, self.estilo, self.idioma, self.azar, **v)

    def vencida(self, ahora=None):
        return (time.time() if ahora is None else ahora) - self.t > VENCE_S

    # ---- empezar
    def empezar(self, otra=False):
        self.etapa, self.raros = 'jugar', 0
        if self.juego == 'menu':
            return self._f('menu'), anim(('juegos/preparando', 2.5)), True
        if self.juego == 'ppt':
            self.mia = self.azar.choice(JUGADAS)          # elige ANTES de oírte (honesto)
            self.log('Juego con Claude: piedra, papel o tijera (ronda %d; Claude ya eligió %s)' % (self.rondas + 1, self.mia))
            clave = 'otra_ronda' if otra else 'inicio_ppt'
            return self._f(clave), anim(('juegos/preparando', 30)), True
        self.secreto, self.intentos = self.azar.randint(1, NUM_MAX), 0
        self.log('Juego con Claude: adivina el número (pensó el %d)' % self.secreto)
        return self._f('num_otra' if otra else 'inicio_num'), anim(('juegos/pensando_numero', 60)), True

    # ---- una respuesta
    def responder(self, r, ahora=None):
        """r = respuesta(...). -> (frase, evento, sigue) o None si no era para el juego."""
        self.t = time.time() if ahora is None else ahora
        tipo, x = r
        if tipo == 'fin':
            return self.terminar()
        if tipo == 'nuevo':
            if x not in ('ppt', 'num', 'menu'):          # 26-11: los de anime los empieza funciones_dia
                return None
            self.juego = x
            self.u = self.m = self.e = self.rondas = 0
            return self.empezar()
        if tipo == 'otra':
            if self.juego == 'ppt' and self.etapa == 'jugar':
                return self._f('no_entendi'), anim(('juegos/preparando', 30)), True
            return self.empezar(otra=True)
        if tipo == 'raro':
            self.raros += 1
            if self.raros > 2:
                return self.terminar()
            if self.juego == 'ppt' and self.etapa == 'jugar':
                return self._f('no_entendi'), anim(('juegos/preparando', 30)), True
            if self.juego == 'num' and self.etapa == 'jugar':
                return self._f('no_numero'), anim(('juegos/pensando_numero', 60)), True
            if self.juego == 'menu':
                return self._f('menu'), anim(('juegos/preparando', 2.5)), True
            return self._f('otra'), '', True
        if tipo == 'jugada' and self.juego == 'ppt':
            return self._ppt(x)
        if tipo == 'numero' and self.juego == 'num':
            return self._num(x)
        if tipo == 'rindo' and self.juego == 'num':
            self.etapa, self.m = 'otra', self.m + 1
            emo = emocion('rindo', self.pj, self.estilo, self.azar)
            f = juntar(self._f('rindo', n=self.secreto), self._f('otra'), idioma=self.idioma)
            return f, anim(('juegos/adivina_bien', 2.0), ('emociones/' + emo, 2.6, emo in CON_SALTO)), True
        return None

    def _ppt(self, tuya):
        if self.mia is None:                         # "piedra" directo tras "¿otra?": elige ya
            self.mia = self.azar.choice(JUGADAS)
        mia, self.mia = self.mia, None
        self.rondas += 1
        if GANA_A[mia] == tuya:
            res, img, self.m = 'gano', 'gana', self.m + 1
        elif GANA_A[tuya] == mia:
            res, img, self.u = 'perdi', 'pierde', self.u + 1
        else:
            res, img, self.e = 'empate', 'empate', self.e + 1
        self.etapa = 'otra'
        emo = emocion(res, self.pj, self.estilo, self.azar)
        self.log('Juego con Claude: tú %s, Claude %s -> %s (tú %d, Claude %d)' % (tuya, mia, res, self.u, self.m))
        f = juntar(self._f(res, mia=mia.capitalize(), mia_ja=JA_JUGADA[mia]),
                   marcador(self.u, self.m, self.idioma),
                   self._f('otra'), idioma=self.idioma)
        ev = anim(('juegos/' + mia, 1.8), ('juegos/' + img, 2.2, res == 'gano'), ('emociones/' + emo, 2.6, emo in CON_SALTO))
        return f, ev, True

    def _num(self, x):
        if not 1 <= x <= NUM_MAX:
            return self._f('fuera_rango'), anim(('juegos/pensando_numero', 60)), True
        self.intentos += 1
        if x == self.secreto:
            self.etapa, self.u = 'otra', self.u + 1
            emo = emocion('acierto', self.pj, self.estilo, self.azar)
            clave = 'acierto_1' if self.intentos == 1 else 'acierto'
            f = juntar(self._f(clave, n=x, k=self.intentos), self._f('otra'), idioma=self.idioma)
            self.log('Juego con Claude: adivinaste el %d en %d intentos' % (x, self.intentos))
            return f, anim(('juegos/adivina_bien', 2.2, True), ('emociones/' + emo, 2.6, emo in CON_SALTO)), True
        f = self._f('mas_alto' if x < self.secreto else 'mas_bajo')
        return f, anim(('juegos/adivina_mal', 1.6), ('juegos/pensando_numero', 60)), True

    def terminar(self):
        if self.juego == 'menu' or self.rondas == 0 and self.u == 0 and self.m == 0:
            clave = 'final_nada'
        elif self.u == self.m:
            clave = 'final_empate'
        else:
            clave = 'final_perdi' if self.u > self.m else 'final_gano'
        emo = emocion(clave, self.pj, self.estilo, self.azar)
        extra = marcador(self.u, self.m, self.idioma, final=True) if clave != 'final_nada' and self.juego == 'ppt' else ''
        f = juntar(self._f(clave), extra, idioma=self.idioma)
        self.log('Juego con Claude: fin (%s; tú %d, Claude %d, empates %d)' % (self.juego, self.u, self.m, self.e))
        return f, anim(('emociones/' + emo, 2.6, emo in CON_SALTO)), False
