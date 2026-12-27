"""Modo charla seguida (12-11-2026): conversar con Claude sin repetir "Claude" a cada rato.

Solo lógica (sin audio ni claudia): claudia.py la usa así
 - frases: `entender(n, activa)` -> 'on' | 'off' | None (n = texto normalizado, como claudia.normalizar)
 - `es_relleno(n)`: "eh", "mm", "ah"... (ruido corto: se ignora sin intérprete ni Claude)
 - estado: CHARLA (una sola instancia): encender(), apagar(motivo), activa(), vencida(cfg), minutos()
 - ventana tras cada respuesta: `ventana(cfg, bloqueo)` -> (segundos, motivo_pausa)
 bloqueo = '' (nada suena) o el motivo por el que NO se escucha sin nombre ('música', 'video', 'llamada de
 Discord', 'juego'); claudia.py lo calcula con `bloqueo_actual(...)`.
Config (config.json): charla_seguida_silencio_s (20), charla_seguida_max_min (10), charla_seguida_siempre (false),
charla_seguida_ventana_s (8), charla_seguida_mi_voz (true), charla_seguida (true = se puede encender por voz).
Detalle: docs\\HISTORIAL_TECNICO.md, sección "Charla seguida".
"""
import json
import os
import re
import threading
import time

# nombre al comienzo ("Claude, conversemos" a veces llega con el nombre) y palabras de relleno al final
_NOMBRE = re.compile(r'^(?:(?:hey|oye|ya|bueno|ay)\s+)?(?:claude|claude|claudia|claude|claude|claude|claude)\b\s*')
_COLA = (r'(?:\s+(?:un rato|un ratito|un poco|po|porfa|por favor|claude|claude|ahora|conmigo|tu y yo|nomas|no mas|'
         r'mejor|entonces|de nuevo|otra vez|ya))*$')

_ENCENDER = re.compile(
    r'^(?:(?:ya|bueno|oye|dale|ya po|ahora|mejor|ven|ok|oka|okey)\s+)*'
    r'(?:conversemos|charlemos|platiquemos|hablemos un rato|conversemos un rato|charlemos un rato|'
    r'(?:(?:activa|enciende|prende|pon|ponte en|entra en|entra al|pasate al|cambia al?)\s+)?(?:el\s+)?modo (?:de )?'
    r'charla(?: seguida| continua| libre)?|charla seguida|'
    r'sigamos (?:conversando|charlando|platicando|hablando)|'
    r'quiero (?:conversar|charlar|platicar)(?: contigo| un rato)?|conversa conmigo|charla conmigo|'
    r'escuchame sin (?:que te diga|decir) (?:tu nombre|claude))' + _COLA)

# apagar SIEMPRE (nombran la charla o el escuchar): si no estaba activa, Claude lo dice
_APAGAR_CLARO = re.compile(
    r'^(?:(?:ya|bueno|ok|oka|okey|listo)\s+)*'
    r'(?:(?:desactiva|apaga|quita|termina|sal del|salte del|cierra|para|deten|saca|sin)\s+(?:el\s+)?modo (?:de )?'
    r'charla(?: seguida| continua| libre)?|deja de escuchar(?:me)?|ya no me escuches|no me escuches mas|'
    r'termina(?:mos)? (?:la|de) charla(?:r)?|terminemos (?:la charla|de charlar|de conversar)|fin de la charla|'
    r'(?:ya )?no (?:sigas|sigamos) (?:conversando|charlando))' + _COLA)

# apagar SOLO si está activa (si no, son charla social normal: "chao", "ya, gracias")
_APAGAR_SUAVE = re.compile(
    r'^(?:(?:ya|bueno|ok|oka|okey|listo|perfecto|genial|vale)\s+)+(?:muchas\s+)?gracias' + _COLA + '|'
    r'^(?:(?:ya|bueno|ok|listo)\s+)*(?:eso (?:es|seria|era) todo|eso seria|por ahora es todo|es todo por ahora|'
    r'nada mas|eso nomas|eso no mas)(?:\s+(?:gracias|muchas gracias))?' + _COLA + '|'
    r'^(?:(?:ya|bueno|ok|listo|gracias)\s+)*(?:chao|chau|chaito|bye|nos vemos|hasta luego|hasta pronto|'
    r'ya hablamos|hablamos (?:despues|luego|mas rato)|me voy)' + _COLA)

# ruido corto: interjecciones sin contenido (se repiten: "eh eh", "mm mm")
_RELLENO_PAL = re.compile(r'^(?:e+h*|e+m+|e+h+m+|m+|h+m+|a+h*|a+h+a+|u+h*|u+h*m+|o+h*|hu+m+|ah+a|aja|este+|o+|i+|'
                          r'mhm+|ajam|eeh+|ehm+)$')


def _limpio(n):
    n = re.sub(r'[^\w\s]', ' ', str(n or '').lower())
    n = re.sub(r'\s+', ' ', n).strip()
    return _NOMBRE.sub('', n).strip()


def entender(n, activa=False):
    """'on' (encender), 'off' (apagar) o None. `activa`: si la charla está encendida ("chao", "ya, gracias" y "eso
 es todo" solo apagan entonces; si no, siguen siendo charla social)."""
    s = _limpio(n)
    if not s or len(s.split()) > 10:
        return None
    if _APAGAR_CLARO.match(s):
        return 'off'
    if _ENCENDER.match(s):
        return 'on'
    if activa and _APAGAR_SUAVE.match(s):
        return 'off'
    return None


def es_relleno(n):
    """True si la frase es solo "eh", "mm", "ah", "este"... (o nada): ruido corto, sin intérprete ni Claude."""
    s = re.sub(r'[^\w\s]', ' ', str(n or '').lower())
    palabras = s.split()
    if not palabras:
        return True
    return len(palabras) <= 3 and all(_RELLENO_PAL.match(p) for p in palabras)


def _f(cfg, clave, defecto):
    try:
        v = cfg.get(clave, defecto)
        return float(defecto if v is None else v)
    except Exception:
        return float(defecto)


class Charla:
    """Estado del modo (hilo seguro). `aviso_pausa` = ya se dijo una vez por qué no escucha sin nombre."""

    def __init__(self, reloj=time.time):
        self._lock = threading.Lock()
        self.reloj = reloj
        self.t_inicio = 0.0
        self.encendida = False
        self.aviso_pausa = ''            # motivo ya avisado (se avisa una vez por motivo hasta que deje de sonar)
        self.ultimo_motivo_fin = ''

    def encender(self):
        with self._lock:
            ya = self.encendida
            self.encendida = True
            self.t_inicio = self.reloj()
            self.aviso_pausa = ''
            return not ya

    def apagar(self, motivo=''):
        with self._lock:
            estaba = self.encendida
            self.encendida = False
            self.aviso_pausa = ''
            if estaba:
                self.ultimo_motivo_fin = motivo
            return estaba

    def activa(self):
        return self.encendida

    def minutos(self):
        return (self.reloj() - self.t_inicio) / 60.0 if self.encendida else 0.0

    def vencida(self, cfg):
        """True si pasó el tope `charla_seguida_max_min` (0 = sin tope)."""
        tope = _f(cfg, 'charla_seguida_max_min', 10)
        return bool(self.encendida and tope > 0 and self.minutos() >= tope)

    def ventana(self, cfg, bloqueo=''):
        """(segundos de escucha sin nombre tras la respuesta, aviso). aviso = texto a decir UNA vez si se pausa
 (o '' si no hay que decir nada). 0 segundos = esperar "Claude" como siempre."""
        siempre = bool(cfg.get('charla_seguida_siempre', False))
        if not self.encendida and not siempre:
            return 0.0, ''
        if bloqueo:
            if self.encendida and self.aviso_pausa != bloqueo:
                self.aviso_pausa = bloqueo
                return 0.0, AVISO_PAUSA.get(bloqueo, AVISO_PAUSA['otro'])
            return 0.0, ''
        self.aviso_pausa = ''
        if self.encendida:
            return max(3.0, _f(cfg, 'charla_seguida_silencio_s', 20)), ''
        return max(2.0, _f(cfg, 'charla_seguida_ventana_s', 8)), ''


AVISO_PAUSA = {
    'música': 'Hay música sonando: mientras suene, llámame con "Claude".',
    'video': 'Hay un video sonando: mientras suene, llámame con "Claude".',
    'llamada de Discord': 'Estás en una llamada de Discord: mientras dure, llámame con "Claude".',
    'juego': 'Estás jugando: mientras juegues, llámame con "Claude".',
    'otro': 'Ahora hay sonido de fondo: llámame con "Claude".',
}

CHARLA = Charla()


# ----------------------------------------------------------------- qué suena (para pausar la escucha sin nombre)
_CACHE_DC = {'t': 0.0, 'v': False}


def musica_o_video(ruta_musica_json, ahora=None):
    """'música' | 'video' | '' según tmp\\musica.json (lo escribe musica.py/YouTube; viejo > 120 s = nada)."""
    ahora = time.time() if ahora is None else ahora
    try:
        with open(ruta_musica_json, encoding='utf-8') as f:
            m = json.load(f)
    except Exception:
        return ''
    if not m.get('sonando') or ahora - float(m.get('t', 0) or 0) >= 120:
        return ''
    return 'música' if m.get('musica') else 'video'      # (claudia.py escribe {'sonando', 'musica', 't'})


def llamada_discord(cache_s=5.0):
    """True si Discord tiene su sesión de audio ACTIVA y sonando (llamada o canal de voz). Solo lee el mezclador de
 Windows (volumen_apps, pycaw en un hilo con COM); nunca abre ni muestra ventanas. Cacheado `cache_s` s."""
    ahora = time.time()
    if ahora - _CACHE_DC['t'] < cache_s:
        return _CACHE_DC['v']
    v = False
    try:
        import volumen_apps

        def leer():
            for exe, _ruta, s in volumen_apps._sesiones_crudas():
                if exe != 'discord':
                    continue
                try:
                    # 1 = AudioSessionStateActive: en llamada Discord mantiene su salida abierta todo el rato
                    # (fuera de llamada solo un instante, con el sonido de un aviso)
                    if int(s.State) == 1:
                        return True
                except Exception:
                    continue
            return False
        v = bool(volumen_apps._en_hilo(leer))
    except Exception:
        v = False
    _CACHE_DC.update(t=ahora, v=v)
    return v
