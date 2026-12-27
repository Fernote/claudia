"""Con video o anime sonando, Claude es estricta (02-12, respaldos _antes_anime_fondo_20261202).

Caso real (02-12 18:04-18:11): el usuario veía Mashle en Crunchyroll (Brave, audio japonés). El detector de "Claude"
disparaba decenas de veces y Whisper inventaba frases: "Canta Senbonzakura con Claude Claude." (la última oración de su
texto guía, VOZ_PROMPT), "¿Qué pasa? ¿Qué pasa?", "¡Suscríbete al canal!", "Jangan lupa like, share, dan subscribe",
"No, no, no, no". Tres "Tú: Claudia." falsos (respondió "¿Sí? Dime.", oyó 30 s de anime y mandó basura a Claude) y a las
18:10:03 empezó a preparar Senbonzakura. En TODOS "Mi voz" midió parecido -0,03..0,07 (ignoraría), pero
`solo_mi_voz` está en "anotar" (pasivo).

Reglas (lógica pura; la usa claudia.py; cada una con su clave de config, todas encendidas por defecto):
 - hay_video(): suena un video (tmp\\musica.json: sonando y no es música) o hay una app a pantalla completa (sin juego).
 Claude cantando no cuenta. Claves: `video_estricto` (interruptor general), `video_estricto_pantalla_completa`.
 - juzgar(): con video sonando, cada despertar o frase por voz se mide con tu voz (como "De noche", noche_mi_voz.py):
 * parecido < `video_solo_mi_voz_umbral` (0,15) -> se ignora ("no es tu voz"). Clave `video_solo_mi_voz`.
 Tu voz real dio 0,18-0,82 (mediana ~0,5; claudia.log 01/02-12); la tele/video 18:04-18:11: -0,03..0,12.
 * frase típica inventada por Whisper o copia de una oración del texto guía -> se ignora salvo que la voz sea
 claramente la tuya (>= `solo_mi_voz_umbral`, 0,45). Clave `video_descartar_inventadas`.
 * solo el nombre ("Claudia.", "Claude") o "Claude" oído a mitad/al final de otra voz (vía 'segunda'), demasiado
 corto para medir -> se ignora (hay que reconocerte). Clave `video_nombre_solo_tu_voz`.
 * sin huella de tu voz -> todo igual que antes.
 - FrenoSegunda: con video, tras `video_segunda_max` (3) "2.ª revisiones" en `video_segunda_ventana_s` (60) s, la
 2.ª revisión descansa `video_segunda_pausa_s` (30) s (menos trabajo para la tarjeta de video). La pista de
 openWakeWord y "Claude, ..." al comienzo de la frase siguen igual. Clave `video_pausa_segunda`.
 - 03-12 (modo anime estricto): con el "modo anime" puesto a mano juzgar(anime=True) pide parecido >= 0,30
 (`modo_anime_umbral`) y >= 0,40 para solo el nombre o "Claude" encima de otra voz (`modo_anime_umbral_nombre`);
 "Claudia." suelto (comienzo del texto guía) se ignora con cualquier video salvo voz clara (`video_claudia_suelto`);
 varias oraciones todas copiadas del guía = copia.
 - 04-12 (puerta_whisper): con video sonando, ANTES de Whisper (1.ª pasada y 2.ª revisión) se mide tu voz en ese
 audio: parecido < `video_whisper_umbral` (= el de video, 0,15) o, con pista de openWakeWord, < 0,05 -> la frase
 no pasa por Whisper ni pone a la chibi "escuchando". Clave `video_whisper_solo_tu_voz` (true).
Fuera de video: todo igual que antes.
"""
import json
import re
import time
import unicodedata

UMBRAL = 0.15
UMBRAL_CLARO = 0.45
# 03-12 21:05 ("en el modo anime sigue escuchando el anime"; historial "Modo anime estricto"): con el modo anime
# puesto a mano el umbral sube. Evidencia (claudia.log 02/03-12): tus órdenes reales midieron 0,35-0,64 ("prende la
# luz" 0,35, "Abre, LoL, puta" 0,39, "modo acostado" 0,42, "abre Cloud Code" 0,50-0,64); TODOS los despertares
# atendidos con video entre 0,15 y 0,31 fueron el anime (tras cada uno solo siguió anime, nunca una orden tuya).
UMBRAL_ANIME = 0.30          # frase con orden, en modo anime
UMBRAL_ANIME_NOMBRE = 0.40   # solo el nombre / "Claude" oído encima de otra voz, en modo anime
MIN_S = 0.5
SEGUNDA_MAX = 3
SEGUNDA_VENTANA_S = 60.0
SEGUNDA_PAUSA_S = 30.0
FRESCO_S = 120.0          # tmp\musica.json se reescribe al cambiar y al menos cada 60 s
CACHE_S = 3.0


def _f(v, defecto):
    try:
        return float(v)
    except Exception:
        return defecto


def _si(v, defecto=True):
    if v is None:
        return defecto
    if isinstance(v, str):
        return v.strip().lower() not in ('', 'false', 'no', '0', 'off')
    return bool(v)


def norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


# ------------------------------------------------------------------ ¿suena un video?
def pantalla_completa():
    """Igual que iniciativa.pantalla_completa (SHQueryUserNotificationState 2/3/4), sin importarla."""
    try:
        import ctypes
        estado = ctypes.c_int(0)
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(estado)) != 0:
            return False
        return estado.value in (2, 3, 4)
    except Exception:
        return False


def video_en_archivo(ruta, ahora=None):
    """tmp\\musica.json: {"sonando": bool, "musica": bool, "t": hora}. Video = suena algo que no es música."""
    ahora = ahora or time.time()
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return False
    return bool(d.get('sonando')) and not d.get('musica') and ahora - _f(d.get('t'), 0.0) < FRESCO_S


_CACHE = {'t': 0.0, 'v': ''}


def hay_video(cfg, ruta_musica, juego=False, claude_canta=False, ahora=None, pantalla=None):
    """'' si no hay video; si lo hay, el motivo ('video' | 'pantalla completa'). Con caché de CACHE_S s (el
 detector de "Claude" lo pregunta muy seguido). pantalla: función para probar (None = la de Windows)."""
    cfg = cfg or {}
    if not _si(cfg.get('video_estricto', True)) or claude_canta:
        return ''
    ahora = ahora or time.time()
    if pantalla is None and ahora - _CACHE['t'] < CACHE_S:
        return _CACHE['v']
    v = ''
    if video_en_archivo(ruta_musica, ahora):
        v = 'video'
    elif (not juego and _si(cfg.get('video_estricto_pantalla_completa', True))
          and (pantalla or pantalla_completa)()):
        v = 'pantalla completa'
    if pantalla is None:
        _CACHE.update(t=ahora, v=v)
    return v


# ------------------------------------------------------------------ frases inventadas por Whisper
_INVENTADAS = re.compile(
    r'^(?:gracias(?: por ver(?: el video)?| a todos)?|subt[ií]tulos.*|suscr[ií]bete.*|dale like.*|'
    r'jangan lupa.*|terima kasih.*|like,? share.*|thanks for watching.*|please subscribe.*|'
    r'amara\.org.*|sous-titr.*|ご視聴ありがとうございました.*|チャンネル登録.*)$', re.I)


def _repetida(n):
    """"¿Qué pasa? ¿Qué pasa?", "No, no, no, no", "¿Qué? ¿Qué? ¿Qué?": la misma palabra o par de palabras
 repetido (3+ veces una palabra, 2+ veces un par) y nada más."""
    w = n.split()
    if len(w) >= 3 and len(set(w)) == 1:
        return True
    for k in (2, 3):
        if len(w) >= 2 * k and len(w) % k == 0:
            trozo = w[:k]
            if all(w[i:i + k] == trozo for i in range(0, len(w), k)):
                return True
    return False


def _oraciones(guia):
    return [norm(p) for p in re.split(r'[.!?¿¡;]+', guia or '') if len(norm(p).split()) >= 2]


def copia_guia(texto, guia):
    """True si la frase es (casi) igual a UNA oración del texto guía de Whisper o su comienzo ("Canta
 Senbonzakura." es el comienzo de "Canta Senbonzakura con Claude Claude."). ruido.eco_guia (02-12) a propósito
 NO toca una oración sola (puede ser un pedido de verdad): aquí solo se usa con video sonando y si tu voz no se
 reconoce claro."""
    n = norm(texto)
    if not n or len(n.split()) < 2:
        return False
    # 03-12: "Canta Senbonzakura con Claude Claude. Canta Senbonzakura con Claude Claude." (17:01:27, atendida con 0,27):
    # varias oraciones y TODAS copias del guía = copia
    partes = [p for p in re.split(r'[.!?¿¡;]+', str(texto or '')) if len(norm(p).split()) >= 2]
    if len(partes) >= 2 and all(copia_guia(p, guia) for p in partes):
        return True
    for o in _oraciones(guia):
        if n == o or (o.startswith(n + ' ') and len(n.split()) >= 2):
            return True
        try:
            from rapidfuzz import fuzz
            if len(n.split()) >= 3 and fuzz.ratio(n, o) >= 90:
                return True
        except Exception:
            pass
    return False


def inventada(texto, guia=''):
    """Motivo si la frase parece inventada por Whisper (con video sonando); '' si no."""
    t = ' '.join(str(texto or '').split()).strip()
    if not t:
        return ''
    if _INVENTADAS.match(t.strip(' .!¡¿?')):
        return 'frase típica que Whisper inventa'
    n = norm(t)
    if n and _repetida(n):
        return 'frase repetida típica de lo que Whisper inventa'
    if guia and copia_guia(t, guia):
        return 'copia del texto guía de Whisper'
    return ''


# ------------------------------------------------------------------ juzgar
def umbral(cfg):
    cfg = cfg or {}
    return min(_f(cfg.get('video_solo_mi_voz_umbral', UMBRAL), UMBRAL), umbral_claro(cfg))


def umbral_claro(cfg):
    return _f((cfg or {}).get('solo_mi_voz_umbral', UMBRAL_CLARO), UMBRAL_CLARO)


def min_s(cfg):
    return _f((cfg or {}).get('video_solo_mi_voz_min_s', MIN_S), MIN_S)


def _p(x):
    return ('%.2f' % x).replace('.', ',')


def umbral_anime(cfg, solo_nombre=False, via=''):
    """03-12: umbral con el modo anime puesto a mano (nunca más bajo que el de video ni más alto que el claro)."""
    cfg = cfg or {}
    u = max(umbral(cfg), _f(cfg.get('modo_anime_umbral', UMBRAL_ANIME), UMBRAL_ANIME))
    if solo_nombre or via == 'segunda':
        u = max(u, _f(cfg.get('modo_anime_umbral_nombre', UMBRAL_ANIME_NOMBRE), UMBRAL_ANIME_NOMBRE))
    return min(u, umbral_claro(cfg))


def claudia_suelto(texto):
    """03-12: "Claudia." solo (o "Claude, Claudia."): es el comienzo del texto guía de Whisper ("Claude, Claudia. ¿Qué
 reuniones..."). Con video, TODOS los "Tú: Claudia." del log fueron inventados (parecido -0,07..0,21)."""
    return norm(texto) in ('claudia', 'claude claudia', 'claudia claudia')


def juzgar(parecido, texto, via, cfg, hay_huella=True, solo_nombre=False, guia='', anime=False):
    """-> (atender, motivo). parecido None = muy corto para medir. anime=True: modo anime puesto a mano (más
 estricto: `modo_anime_umbral` 0,30, solo el nombre `modo_anime_umbral_nombre` 0,40; clave `modo_anime_estricto`)."""
    cfg = cfg or {}
    anime = bool(anime) and _si(cfg.get('modo_anime_estricto', True))
    if _si(cfg.get('video_descartar_inventadas', True)):
        inv = inventada(texto, guia)
        if inv and (parecido is None or not hay_huella or parecido < umbral_claro(cfg)):
            return False, '%s%s' % (inv, '' if parecido is None or not hay_huella
                                    else ', parecido %s' % _p(parecido))
        if (hay_huella and claudia_suelto(texto) and _si(cfg.get('video_claudia_suelto', True))
                and _si(cfg.get('video_solo_mi_voz', True))
                and (parecido is None or parecido < umbral_claro(cfg))):
            return False, '"Claudia." suelto: copia del comienzo del texto guía%s' % (
                '' if parecido is None else ', parecido %s < %s' % (_p(parecido), _p(umbral_claro(cfg))))
    if not hay_huella or not _si(cfg.get('video_solo_mi_voz', True)):
        return True, 'sin huella de tu voz' if not hay_huella else 'regla de tu voz apagada'
    if parecido is None:
        if (solo_nombre or via == 'segunda') and _si(cfg.get('video_nombre_solo_tu_voz', True)):
            return False, ('solo el nombre, muy corto para reconocer tu voz' if solo_nombre
                           else '"Claude" encima de otra voz y muy corto para reconocerte')
        return True, 'muy corta para medir'
    u = umbral_anime(cfg, solo_nombre, via) if anime else umbral(cfg)
    if parecido >= u:
        return True, 'tu voz, parecido %s' % _p(parecido)
    return False, 'no es tu voz, parecido %s < %s' % (_p(parecido), _p(u))


# ------------------------------------------------------------------ 04-12: puerta ANTES de Whisper
# Queja 04-12 02:30 ("sigue escuchando videos"): con un video de YouTube en español cada frase del video pasaba por
# Whisper (1.ª pasada y la 2.ª revisión cada ~1,5 s de voz, que no deja rastro en claudia.log) y la chibi se ponía
# "escuchando" con cada frase. juzgar() recién actuaba DESPUÉS de Whisper. Ahora, con video sonando, antes de gastar
# la tarjeta se mide tu voz en el mismo audio (procesador, ~50-130 ms): si claramente no eres tú, no hay Whisper.
PUERTA_UMBRAL_PISTA = 0.05     # con pista de openWakeWord basta con que no sea "claramente otra voz"
PUERTA_PISTA_S = 3.5           # la pista de openWakeWord vale para la 2.ª revisión si fue hace <= 3,5 s
PUERTA_CORTE_DB = -60.0        # recorte de silencios al medir (el video llega al micrófono a -43..-52 dB)


def puerta_activa(cfg):
    cfg = cfg or {}
    return (_si(cfg.get('video_estricto', True)) and _si(cfg.get('video_solo_mi_voz', True))
            and _si(cfg.get('video_whisper_solo_tu_voz', True)))


def puerta_umbral(cfg, pista=False):
    cfg = cfg or {}
    if pista:
        return min(_f(cfg.get('video_whisper_umbral_pista', PUERTA_UMBRAL_PISTA), PUERTA_UMBRAL_PISTA * 10),
                   umbral(cfg))
    return _f(cfg.get('video_whisper_umbral', umbral(cfg)), umbral(cfg))


def puerta_whisper(parecido, cfg, pista=False, hay_huella=True):
    """-> (pasar a Whisper, motivo). parecido None = muy poca voz para medir (pasa: es barato y puede ser un "Claude"
 suelto). Sin huella o con la regla apagada, pasa todo (como antes). pista=True: openWakeWord oyó "Claude" en esta
 frase: basta con no ser claramente otra voz (`video_whisper_umbral_pista`, 0,05)."""
    cfg = cfg or {}
    if not puerta_activa(cfg):
        return True, 'puerta apagada'
    if not hay_huella:
        return True, 'sin huella de tu voz'
    if parecido is None:
        return True, 'muy poca voz para medir'
    u = puerta_umbral(cfg, pista)
    if parecido >= u:
        return True, 'parecido %s%s' % (_p(parecido), ' con pista de openWakeWord' if pista else '')
    return False, 'no es tu voz, parecido %s < %s%s' % (_p(parecido), _p(u),
                                                        ' (aun con pista de openWakeWord)' if pista else '')


# ------------------------------------------------------------------ freno de la 2.ª revisión
class FrenoSegunda:
    """Cuenta las 2.ª revisiones con video sonando; tras SEGUNDA_MAX en la ventana, pausa."""

    def __init__(self, log=None):
        self.veces = []
        self.hasta = 0.0
        self.log = log or (lambda m: None)

    def _cfg(self, cfg, k, d):
        return _f((cfg or {}).get(k, d), d)

    def registrar(self, cfg, video, ahora=None):
        """Llamar cada vez que la 2.ª revisión "oyó Claude" (a mitad o al final)."""
        ahora = ahora or time.time()
        if not video or not _si((cfg or {}).get('video_pausa_segunda', True)):
            self.veces = []
            return
        ventana = self._cfg(cfg, 'video_segunda_ventana_s', SEGUNDA_VENTANA_S)
        self.veces = [t for t in self.veces if ahora - t <= ventana] + [ahora]
        maximo = int(self._cfg(cfg, 'video_segunda_max', SEGUNDA_MAX))
        if maximo > 0 and len(self.veces) >= maximo:
            pausa = self._cfg(cfg, 'video_segunda_pausa_s', SEGUNDA_PAUSA_S)
            self.hasta = ahora + pausa
            self.veces = []
            self.log('Video sonando: pauso la 2.ª revisión de "Claude" %d s (%d avisos en %d s; menos trabajo para la '
                     'tarjeta de video; "Claude, ..." al comienzo sigue funcionando)' % (pausa, maximo, ventana))

    def en_pausa(self, video, ahora=None):
        if not video:
            return False
        return (ahora or time.time()) < self.hasta

    def reiniciar(self):
        self.veces, self.hasta = [], 0.0
