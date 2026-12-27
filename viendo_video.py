"""Modo "viendo anime": con un video o serie sonando, Claude guarda sus avisos automáticos (02-12).

Pedido del usuario (02-12): mientras ve anime/series (detección de video_mi_voz.py: tmp\\musica.json con un video
sonando, o una app a pantalla completa sin juego), Claude NO interrumpe con sus avisos automáticos (preparar reunión,
Chat, clima, precios, juegos gratis, aires, productos, actualizaciones...). Los guarda en la MISMA espera de los
avisos postergados (Voz._avisos, "Prioridad de la voz", 02-12: no hay otra cola) y, cuando el video lleva
`viendo_video_pausa_s` (20) s sin sonar o le dices "Claude, ¿qué me perdí?" / "dime los avisos", los dice juntos y
resumidos: "Mientras veías te guardé 2 avisos. Para la reunión de las 19:00... Además, ...".

Siguen sonando enseguida: lo que tú pides, alarmas y temporizadores (no son avisos), avisos de seguridad (no son avisos),
y los avisos urgentes: reunión que empieza en <= `viendo_video_urgente_min` (10) min, o con "urgente"/"alerta"/
"peligro"/"emergencia" en el texto, o marcados urgentes (decir_aviso(..., urgente=True)).
Lo que caduca ("en 5 minutos" que ya pasaron, "a las 15:00" que ya pasó) se descarta al decirlos (queda en el log).
Tope `viendo_video_tope` (15): si se llena, el más viejo sale con una línea en el log (nada se pierde en silencio).

Lógica pura (sin reloj ni video reales: todo recibe `ahora` y el resultado de la detección). La usan claudia.py (clase
Voz y Asistente.viendo_video_retener) y funciones_dia.py (_libre, iniciativa, "¿qué me perdí?").
"""
import datetime as dt
import re
import time
import unicodedata

DEFECTOS = {
    'viendo_video_guardar_avisos': True,   # interruptor general
    'viendo_video_pausa_s': 20,            # segundos sin video para soltar los avisos guardados
    'viendo_video_tope': 15,               # máximo de avisos guardados
    'viendo_video_urgente_min': 10,        # reunión que empieza en <= N min = suena enseguida
    'viendo_video_vence_s': 3600,          # un aviso guardado vence a la hora (en vez de voz_avisos_vence_s)
    'viendo_video_resumen_max': 160,       # largo máximo de cada aviso dentro del resumen
    'viendo_video_pantalla_completa': True,  # una app a pantalla completa (sin juego) cuenta como video
    # 03-12 ("modo anime" a mano, clase Manual): tope y apagado solo
    'viendo_video_manual_max_h': 3,        # el modo anime puesto a mano se apaga solo a las N horas
    'viendo_video_manual_fin_min': 15,     # ...o si se vio un video y lleva N min sin sonar (lo cerraste)
}


def c(cfg, k):
    v = (cfg or {}).get(k)
    return DEFECTOS.get(k) if v is None else v


def _num(v, d):
    try:
        return float(v)
    except Exception:
        return float(d)


def encendido(cfg):
    v = c(cfg, 'viendo_video_guardar_avisos')
    if isinstance(v, str):
        return v.strip().lower() not in ('', 'false', 'no', '0', 'off')
    return bool(v)


def norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ ¿estás viendo un video?
class Guarda:
    """Recuerda cuándo se vio sonar un video por última vez. retener() = True mientras suena y hasta
 `viendo_video_pausa_s` s después (pausa corta, cambio de capítulo: no suelta los avisos)."""

    def __init__(self):
        self.t_visto = -1e18
        self.viendo = False

    def retener(self, video, ahora, cfg=None, log=None):
        if not encendido(cfg):
            return False
        if video:
            if not self.viendo and log:
                log('Viendo video: guardo tus avisos automáticos hasta que lo pauses o termine')
            self.viendo = True
            self.t_visto = ahora
            return True
        ret = ahora - self.t_visto < _num(c(cfg, 'viendo_video_pausa_s'), 20)
        if not ret and self.viendo:
            self.viendo = False
            if log:
                log('Viendo video: el video lleva %d s sin sonar; vuelvo a decir los avisos'
                    % round(_num(c(cfg, 'viendo_video_pausa_s'), 20)))
        return ret


# ------------------------------------------------------------------ urgente / caduca
_PAL_NUM = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
            'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'quince': 15, 'veinte': 20,
            'treinta': 30, 'media': 30}
_EN_MIN = re.compile(r'\ben (\d{1,3}|' + '|'.join(_PAL_NUM) + r') (?:min\b|mins\b|minutos?\b)')
_A_LAS = re.compile(r'\b(?:a|de|hasta) las (\d{1,2})(?:[:.](\d{2})| y (\d{1,2}|media|cuarto))?\b')
_REUNION = re.compile(r'\b(?:reunion|reu|llamada|videollamada|meet|teams|zoom|junta|daily)\b')
_URGENTE = re.compile(r'\b(?:urgente|urgencia|alerta|peligro|emergencia|cuidado)\b')
_YA = re.compile(r'\b(?:ya empieza|empieza ya|empieza ahora|comienza ya|comienza ahora|esta empezando|'
                 r'esta comenzando|ya comenzo|ya empezo)\b')


def _minutos(m):
    v = m.group(1)
    return int(v) if v.isdigit() else _PAL_NUM.get(v, 0)


def _horas_texto(n, ahora):
    """Las horas "a las HH:MM" del texto, como timestamps de hoy (si la hora es < 12, también la de la tarde)."""
    base = dt.datetime.fromtimestamp(ahora)
    out = []
    for m in _A_LAS.finditer(n):
        h = int(m.group(1))
        mi = 0
        if m.group(2):
            mi = int(m.group(2))
        elif m.group(3):
            x = m.group(3)
            mi = 30 if x == 'media' else 15 if x == 'cuarto' else int(x)
        if h > 23 or mi > 59:
            continue
        for hh in ([h, h + 12] if h < 12 else [h]):
            if hh <= 23:
                out.append((m, base.replace(hour=hh, minute=mi, second=0, microsecond=0).timestamp()))
    return out


def urgente(texto, ahora, cfg=None):
    """True = suena enseguida aunque estés viendo un video: reunión que empieza en <= `viendo_video_urgente_min` min
 (o "ya empieza"), o "urgente"/"alerta"/"peligro"/"emergencia" en el texto."""
    n = norm(texto)
    if _URGENTE.search(n):
        return True
    if not _REUNION.search(n):
        return False
    tope = _num(c(cfg, 'viendo_video_urgente_min'), 10)
    if _YA.search(n):
        return True
    for m in _EN_MIN.finditer(n):
        if _minutos(m) <= tope:
            return True
    for _m, t in _horas_texto(n, ahora):
        if -15 * 60 <= t - ahora <= tope * 60:
            return True
    return False


def caducar(texto, t_guardado, ahora):
    """(texto, '') si sigue valiendo (con "en N minutos" corregido a lo que falta), o (None, motivo) si ya pasó."""
    texto = str(texto or '')
    n = norm(texto)
    paso_min = max(0.0, (ahora - t_guardado) / 60.0)
    m = _EN_MIN.search(n)
    if m:
        falta = _minutos(m) - paso_min
        if falta < 1:
            return None, 'decía "en %d minutos" y ya pasaron' % _minutos(m)
        if paso_min >= 1:
            nuevo = 'en %d minuto%s' % (round(falta), '' if round(falta) == 1 else 's')
            texto = re.sub(r'\ben (?:\d{1,3}|' + '|'.join(_PAL_NUM) + r') (?:min\b|mins\b|minutos?\b)', nuevo,
                           texto, count=1, flags=re.IGNORECASE)
    for mt, t in _horas_texto(n, t_guardado):
        # la hora era futura (o de recién) cuando se guardó y ahora ya pasó
        if t_guardado - 60 <= t < ahora - 60:
            otras = [t2 for _m2, t2 in _horas_texto(n, t_guardado) if t2 >= ahora - 60]
            if not otras:
                return None, 'era para las %s y ya pasó' % time.strftime('%H:%M', time.localtime(t))
    return texto, ''


# ------------------------------------------------------------------ resumen
def acortar(texto, maximo=160):
    """Un aviso corto para el resumen: si es largo, su primera oración; si aún es largo, cortado en una palabra."""
    t = re.sub(r'\s+', ' ', str(texto or '')).strip()
    maximo = int(maximo or 160)
    if len(t) <= maximo:
        return t
    m = re.match(r'(.+?[.!?])(?:\s|$)', t)
    if m and len(m.group(1)) <= maximo and len(m.group(1)) >= 20:
        return m.group(1)
    corte = t[:maximo].rsplit(' ', 1)[0].rstrip(',;:')
    return corte + '...'


def _punto(t):
    t = t.strip()
    return t if t[-1:] in '.!?…' else t + '.'


def _minuscula(t):
    return t[0].lower() + t[1:] if len(t) > 1 and t[0].isupper() and not t[1].isupper() else t


def resumir(textos, cfg=None):
    """Los avisos guardados en una sola frase: "Mientras veías: X." o "Mientras veías te guardé N avisos. X.
 Además, y. Y por último, z." ('' si no hay)."""
    mx = _num(c(cfg, 'viendo_video_resumen_max'), 160)
    items = [_punto(acortar(t, mx)) for t in textos if str(t or '').strip()]
    if not items:
        return ''
    if len(items) == 1:
        return 'Mientras veías: ' + _minuscula(items[0])
    partes = ['Mientras veías te guardé %d avisos.' % len(items), items[0]]
    for i, x in enumerate(items[1:], 1):
        partes.append(('Y por último, ' if i == len(items) - 1 else 'Además, ') + _minuscula(x))
    return ' '.join(partes)


def juntar(regs, ahora, cfg=None, log=None):
    """Registros de avisos guardados (dict 'texto', 't', 'ja', 'trad') -> (texto del resumen, n dichos, traducir).
 Descarta los caducados (con línea en el log)."""
    textos = []
    trad = False
    for r in regs:
        t, motivo = caducar(r.get('texto'), float(r.get('t') or ahora), ahora)
        if t is None:
            if log:
                log('Viendo video: descarto un aviso guardado (%s): %s' % (motivo, str(r.get('texto'))[:80]))
            continue
        textos.append(t)
        trad = trad or bool(r.get('trad') or r.get('ja'))
    return resumir(textos, cfg), len(textos), trad


# ------------------------------------------------------------------ "Claude, ¿qué me perdí?"
_PEDIR = re.compile(
    r'^(?:(?:oye|ya|ey|hola|y|ahora|bueno|ok|okey)\s+)*(?:(?:claude|claudia|claude|claude)\s+)?(?:(?:oye|y)\s+)?'
    r'(?:que me perdi|que me he perdido|me perdi (?:de )?algo|(?:que|cuales) avisos (?:me )?(?:guardaste|tienes|'
    r'hay|tenias)|(?:hay|tienes) avisos(?: guardados| pendientes)?|'
    r'(?:dime|di|cuentame|repasame|pasame|lee(?:me)?) (?:los|mis|tus) avisos(?: guardados| pendientes| que guardaste)?|'
    r'(?:dime|cuentame) (?:lo )?que me perdi)'
    r'(?:\s+(?:claude|claudia|por favor|porfa|mientras veia\w*(?: (?:el|la) (?:video|serie|anime|capitulo))?))*$')


def entender(t):
    """'perdi' si la frase pide los avisos guardados ("Claude, ¿qué me perdí?", "dime los avisos", "¿me perdí algo?",
 "¿qué avisos me guardaste?"); None si no. Nunca con celular/Discord (eso es avisos_celular.py)."""
    n = re.sub(r'[^\w\s]', ' ', norm(t))
    n = re.sub(r'\s+', ' ', n).strip()
    if not n or re.search(r'\b(?:celular|celu|telefono|discord|mensaje|whatsapp)\b', n):
        return None
    return 'perdi' if _PEDIR.match(n) else None


NADA = 'No te perdiste nada: no tengo avisos guardados.'


# ------------------------------------------------------------------ "modo anime" a mano (03-12)
# Caso real (claudia.log 03-12 02:38:51): escribió "modo anime" y el intérprete lo tomó como "¿Te pongo genki, tipo
# anime?". Ahora "modo anime" / "voy a ver anime" / "modo serie" prende A MANO este modo (avisos guardados + solo tu
# voz estricto, aunque la detección automática no vea un video: tele, celular, otra pantalla) y "salir del modo
# anime" / "ya terminé de ver" lo apaga y dice los avisos guardados. "modo genki" sigue siendo la personalidad.
_PRE = (r'^(?:(?:oye|ya|ey|hola|y|ahora|bueno|ok|okey|listo)\s+)*'
        r'(?:(?:claude|claudia|claude|claude|claude|claude|claude)\s+)?(?:(?:oye|y|ya|por favor|porfa)\s+)*')
_POST = r'(?:\s+(?:claude|claudia|por favor|porfa|po|ya|ahora|ahorita|altiro|al tiro))*$'
_QUE = (r'(?:anime|animes|animu|serie|series|video|videos|pelicula|peliculas|peli|pelis|cine|tele|monas|'
        r'crunchyroll|netflix)')
# "modo película" / "modo cine" son de las luces (luces_pieza.py, 26-11): no se toman aquí (claudia.py los suma al
# modo anime cuando las luces los atienden)
_QUE_MODO = r'(?:anime|animes|animu|serie|series|video|videos|tele|monas|crunchyroll|netflix)'
_MODO = (r'(?:el |al |en el |en )?modo (?:de )?(?:viendo |ver |mirar |mirando )?(?:un |una |el |la )?' + _QUE_MODO)
_ON = re.compile(
    _PRE + r'(?:(?:activa|activame|activar|pon|ponte|ponme|poner|prende|prendeme|enciende|entra|entremos|'
    r'cambia|cambiate|pasa|pasate|vamos|quiero)(?: (?:a|al|en|el|con))? )?' + _MODO + _POST + '|' +
    _PRE + r'(?:voy a|vamos a|me voy a poner a|me pongo a|quiero) (?:ver|mirar) (?:un |una |el |la |unos |unas |'
    r'mi |mis |un poco de |un rato )?' + _QUE +
    r'(?: (?:un rato|un ratito|ahora|ahorita|ya|tranquilo|tranquila|en la tele|en el celular|en el celu|'
    r'en crunchyroll|en netflix|en la otra pantalla|en el pc|en el computador))*' + _POST + '|' +
    _PRE + r'(?:estoy|estamos) (?:viendo|mirando) (?:un |una |el |la )?' + _QUE + _POST)
_OFF = re.compile(
    _PRE + r'(?:sal|salte|salir|salgamos|sacame|saca|quita|quitame|quitar|desactiva|desactivame|desactivar|apaga|'
    r'apagame|termina|terminar|cancela|corta|para|deten)(?: (?:de|del|el|al|la|con))? ' + _MODO + _POST + '|' +
    _PRE + r'(?:ya )?(?:termine|acabe|terminamos|acabamos|deje) de (?:ver|mirar)(?: (?:el|la|los|las|mi|mis|un|una))?'
    r'(?: (?:' + _QUE + r'|capitulo|capitulos|episodio))?' + _POST + '|' +
    _PRE + r'ya no (?:estoy|estamos) (?:viendo|mirando)(?: (?:el |la |un |una )?' + _QUE + r')?' + _POST + '|' +
    _PRE + r'(?:se )?(?:acabo|termino) (?:el|la|mi) (?:' + _QUE + r'|capitulo|episodio)' + _POST)
_NORMAL = re.compile(_PRE + r'(?:(?:vuelve|volvamos|vuelvete|pasa|pasate|ponte|pon|vamos)(?: (?:a|al|en))? )?'
                     r'(?:el )?modo normal' + _POST)


# 03-12 noche (mejora 6 de informes\Ideas y planes\ideas_uso_real_20261203.md; respaldos _antes_entender_20261203):
# errores al escribir "modo anime": "modoanime", "Modo snime" (celular: iba a "¿Te pongo en modo sensei?"), "modo
# anme", "modo aime"... Solo se corrige la palabra justo después de "modo" (con "de"/"viendo"/"ver" entre medio) y solo
# si está a 1 letra de "anime" (o es "anim"); las personalidades y los otros modos nunca se tocan.
_TRAS_MODO = re.compile(r'\bmodo ((?:de |el |en )?(?:viendo |ver |mirar |mirando )?(?:un |una |el |la )?)([a-z]+)\b')
_NO_CORREGIR = {'animal', 'animales', 'anima', 'animo', 'animos', 'animar', 'genki', 'sensei', 'normal', 'tsundere',
                'yandere', 'kuudere', 'brujita', 'mayordoma', 'serie', 'series', 'video', 'videos', 'tele'}


def _dist1(a, b):
    """True si a y b están a 1 cambio (cambiar, sacar, poner o dar vuelta 2 letras seguidas)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    if len(a) == len(b):
        dif = [i for i in range(len(a)) if a[i] != b[i]]
        return len(dif) == 1 or (len(dif) == 2 and dif[1] == dif[0] + 1 and a[dif[0]] == b[dif[1]]
                                 and a[dif[1]] == b[dif[0]])
    corto, largo = (a, b) if len(a) < len(b) else (b, a)
    return any(largo[:i] + largo[i + 1:] == corto for i in range(len(largo)))


def _corregir_anime(n):
    """'modoanime' -> 'modo anime'; 'modo snime' / 'modo de anme' -> 'modo anime' / 'modo de anime'."""
    n = re.sub(r'\bmodo(?=(?:anime|animes|animu|serie|series)\b)', 'modo ', n)
    m = _TRAS_MODO.search(n)
    if not m:
        return n
    w = m.group(2)
    if w in _NO_CORREGIR or w.startswith('anime') or len(w) < 4:
        return n
    if w == 'anim' or (len(w) >= 4 and _dist1(w, 'anime')):
        return n[:m.start(2)] + 'anime' + n[m.end(2):]
    return n


def entender_modo(t, activo=False):
    """'on' ("modo anime", "voy a ver anime", "activa el modo serie"), 'off' ("salir del modo anime", "ya terminé de
 ver", "quita el modo anime"; "modo normal" SOLO si el modo anime está puesto: si no, sigue siendo lo de siempre)
 o None. "modo genki" / "ponte genki" nunca son esto (no dicen anime/serie/video).
 03-12 noche: aguanta errores al escribir ("modoanime", "modo snime", "modo anme"; _corregir_anime)."""
    n = re.sub(r'[^\w\s]', ' ', norm(t))
    n = re.sub(r'\s+', ' ', n).strip()
    if not n:
        return None
    n = _corregir_anime(n)
    if _OFF.match(n):
        return 'off'
    if _ON.match(n):
        return 'on'
    if activo and _NORMAL.match(n):
        return 'off'
    return None


_entender_perdi = entender


def entender(t):   # noqa: F811
    """"¿qué me perdí?" -> 'perdi'; "modo anime" -> 'on'; "salir del modo anime" -> 'off'; None si no
 (funciones_dia.reconoce usa esta: "modo normal" a secas no cuenta aquí)."""
    return _entender_perdi(t) or entender_modo(t)


class Manual:
    """El "modo anime" puesto a mano. vigente() lo apaga solo: a las `viendo_video_manual_max_h` (3) h, o si durante
 el modo se vio sonar un video (detección real) y ya lleva `viendo_video_manual_fin_min` (15) min sin sonar."""

    def __init__(self):
        self.activo = False
        self.t_inicio = 0.0
        self.t_video = 0.0
        self.vio_video = False

    def prender(self, ahora):
        """-> True si ya estaba puesto (vuelve a contar el tope desde ahora)."""
        ya = self.activo
        self.activo, self.t_inicio, self.t_video, self.vio_video = True, ahora, 0.0, False
        return ya

    def apagar(self):
        """-> True si estaba puesto."""
        ya = self.activo
        self.activo, self.vio_video = False, False
        return ya

    def vigente(self, video_real, ahora, cfg=None, log=None):
        if not self.activo:
            return False
        if video_real:
            self.vio_video, self.t_video = True, ahora
        max_h = _num(c(cfg, 'viendo_video_manual_max_h'), 3)
        if max_h > 0 and ahora - self.t_inicio >= max_h * 3600:
            self.apagar()
            if log:
                log('Viendo video: modo anime apagado solo (llevaba %g h: tope `viendo_video_manual_max_h`)' % max_h)
            return False
        fin = _num(c(cfg, 'viendo_video_manual_fin_min'), 15)
        if self.vio_video and not video_real and fin > 0 and ahora - self.t_video >= fin * 60:
            self.apagar()
            if log:
                log('Viendo video: modo anime apagado solo (el video lleva %d min sin sonar)' % round(fin))
            return False
        return True


MANUAL = Manual()        # el de Claudia (las pruebas crean el suyo o lo reinician)

_RESP_ON = {
    'normal': '¡Listo, modo anime! Guardo mis avisos y solo te escucho a ti. Dime "ya terminé de ver" al salir.',
    'tsundere': 'Modo anime, ya. N-no es que quiera verlo contigo... guardo los avisos y solo te escucho a ti.',
    'yandere': 'Modo anime... solo tú y yo. Nadie más me habla; guardo los avisos para ti.',
    'brujita': '¡Hechizo de modo anime lanzado! Guardo los avisos en mi caldero y solo te escucho a ti.',
    'sensei': 'Modo anime activado. Hasta las sensei descansan: guardo los avisos y solo te escucho a ti.',
    'kuudere': 'Modo anime. Guardo los avisos. Solo tu voz.',
    'genki': '¡Yosh, modo anime! ¡A disfrutar! Guardo los avisos y solo te escucho a ti.',
    'mayordoma': 'Como ordene: modo anime. Guardaré los avisos y solo atenderé su voz.',
    'claude': 'Modo anime, plebeyo. Guardaré los avisos y solo escucharé tu voz. Disfruta.',
}
_RESP_OFF = {
    'normal': 'Listo, salí del modo anime.',
    'tsundere': 'Ya, salí del modo anime. Tampoco es que lo extrañe.',
    'yandere': 'Salí del modo anime... ahora eres todo mío otra vez.',
    'brujita': 'Hechizo deshecho: salí del modo anime.',
    'sensei': 'Fin del recreo: salí del modo anime.',
    'kuudere': 'Modo anime apagado.',
    'genki': '¡Listo, salí del modo anime! ¿Qué hacemos ahora?',
    'mayordoma': 'Entendido: salí del modo anime.',
    'claude': 'Salí del modo anime, plebeyo.',
}
YA_ESTABA = 'Ya estaba en modo anime; sigo guardando los avisos.'
NO_ESTABA = 'No estaba en modo anime.'


def respuesta(cual, pers='normal'):
    """Frase corta para 'on' / 'off' según la personalidad (o el personaje con carácter fijo, como Claude)."""
    d = _RESP_ON if cual == 'on' else _RESP_OFF
    return d.get(str(pers or 'normal'), d['normal'])
