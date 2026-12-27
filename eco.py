"""Cancelación de eco (29-10, respaldos *_antes_eco_20261029; LEEME "CANCELACION DE ECO").

Para qué: que lo que Claude dice (y la canción que ella canta) no llegue al detector de "Claude" como si fueras tú. Así no
se despierta ni se interrumpe sola por oírse por los parlantes, y "Claude, para" dicho encima de su voz se distingue mejor.

Cómo: Claudia sabe exactamente qué está sonando (Voz._reproducir le pasa cada frase y Voz._cancion la canción). Eso es
la "referencia". En Microfono._cb, a cada bloque del micrófono (80 ms) se le resta el eco de esa referencia con un
cancelador adaptativo (aprende el camino parlante -> pieza -> micrófono). La música de YouTube/Spotify NO es
referencia (no la reproduce Claudia): solo la voz y el canto de Claude.

Solo trabaja mientras suena Claude (y ~0,8 s de cola, por la reverberación): en silencio el bloque pasa TAL CUAL (el
mismo objeto, sin copiar ni filtrar), así el camino normal queda idéntico al de antes.

Retardo: entre que pygame manda el audio y que vuelve por el micrófono pasan 100-500 ms (búfer de Windows, parlante
Samsung por HDMI, búfer MME del micrófono). Se mide solo con correlación (GCC-PHAT) sobre ~3 s de cada frase de Claude,
en un hilo aparte; la medida se guarda en memoria\\eco_retardo.json para el próximo arranque.

Motores ("cancelar_eco_motor"):
 "webrtc" -> AEC3 de WebRTC (el de Chrome), paquete pywebrtc-audio 0.2.0 (Apache 2.0, 1,3 MB, rueda lista para
 Windows/Python 3.12, solo numpy). Ya estaba instalado desde el 28-10.
 "nlms" -> filtro adaptativo propio en numpy (NLMS por bloques en frecuencia, 160 ms de memoria). Sin paquetes.
 "speex" -> speexdsp NO tiene versión lista para Windows en pip (hay que compilar): se usa "webrtc" en su lugar.
 "kalman" -> (02-12) filtro de Kalman por bloques en frecuencia + supresor de eco residual, solo numpy, y cada
 frase de Claude se alinea sola (pygame la hace sonar 0-23 ms después de play()). Desde el 02-12 el
 Control inteligente de aplicaciones de Windows (Smart App Control) bloquea el .pyd de pywebrtc-audio
 (sin firma y sin reputación): "kalman" no usa ninguna DLL nueva y queda como motor por defecto.
Si webrtc no carga, cae a `cancelar_eco_reserva` ("kalman"); si algo falla en el bloque, devuelve el bloque crudo
(nunca traba el micro).

Config (config.json; si faltan valen estos): "cancelar_eco" (false), "cancelar_eco_motor" ("kalman"),
"cancelar_eco_retardo_ms" (0 = el medido/guardado), "cancelar_eco_cola_s" (0,8), "cancelar_eco_reserva" ("kalman"),
"cancelar_eco_alinear" ("auto" = sí salvo con webrtc), "cancelar_eco_alinear_s" (0,3), "cancelar_eco_supresor" (true),
"cancelar_eco_supresor_db" (-18).
02-12 (ecotele, "Claude se escucha a sí misma con el audio por la tele"): "cancelar_eco_particiones" (40 = 400 ms de eco que
aprende kalman), "cancelar_eco_por_salida" (true: retardo y camino aprendido por salida de audio, en
memoria\\eco_retardo.json "salidas" y memoria\\eco_filtro\\), "cancelar_eco_recordar_filtro" (true: al arrancar parte con
lo aprendido). `sono_desde(t)` le dice al detector de "Claude" si la voz de Claude sonó (claudia.py
"wakeword_pista_con_claude").
02-12 (_antes_eco_arranque): "cancelar_eco_medida_segura" (true) y "cancelar_eco_nitidez_nueva" (12): sin retardo sabido
una medida con nitidez < 12 no se guarda hasta que llegue otra parecida (±20 ms).
02-12 (_antes_retardo_dudoso): lo mismo con retardo ya sabido; se guarda la nitidez y un retardo guardado sin ella (o
floja sin confirmar) no se usa: se mide de nuevo con la voz de Claude y se reemplaza.
Prueba offline con números: pruebas\\prueba_eco.py (--tele: tele con retardo grande, reverberación larga y fuerte).
"""
import json
import os
import threading
import time

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
RATE = 16000
TROZO = RATE // 100              # 10 ms (lo que procesa AEC3 por vez)
RUTA_RETARDO = os.path.join(BASE, 'memoria', 'eco_retardo.json')
CARPETA_FILTRO = os.path.join(BASE, 'memoria', 'eco_filtro')     # 02-12 (ecotele): camino aprendido por salida
PARTICIONES = 40                 # kalman: 40 x 10 ms de eco que aprende ("cancelar_eco_particiones"; 24 hasta 02-12)


def _archivo_filtro(salida):
    import hashlib
    clave = hashlib.md5((salida or 'predeterminada').encode('utf-8')).hexdigest()[:10]
    return os.path.join(CARPETA_FILTRO, 'filtro_%s.npz' % clave)


def _salida_ahora():
    """Nombre de la salida por la que suena Claude: config "salida" (fija) o la predeterminada de Windows."""
    fija = str(_cfg().get('salida') or '').strip()
    if fija:
        return fija
    import salida_pc
    for s in salida_pc.listar():
        if s.get('actual'):
            return str(s.get('nombre') or '')
    return ''


def _cfg():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def activo(cfg=None):
    return bool((cfg if cfg is not None else _cfg()).get('cancelar_eco', False))


def a_16k(audio, frec):
    """int16/float (n,) o (n, canales) a frec -> float32 mono 16 kHz en -1..1."""
    x = np.asarray(audio)
    escala = 32768.0 if x.dtype == np.int16 else 1.0
    x = x.astype(np.float32)
    if x.ndim > 1:
        x = x.mean(axis=1)
    x = x / escala
    frec = int(frec or RATE)
    if frec != RATE:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(RATE, frec)
        x = resample_poly(x, RATE // g, frec // g).astype(np.float32)
    return x


# ------------------------------------------------------------------ referencia (lo que suena)
class Referencia:
    """Línea de tiempo de lo que Claude hace sonar (tiempos de time.monotonic(), o de un reloj de prueba)."""

    def __init__(self):
        self.lock = threading.Lock()
        self.voces = []                   # [t0, audio 16 kHz float32, t_corte o None, alineada]
        self.cancion = None               # (audio 16 kHz float32, pos(t) -> segundo de la canción o None)

    def voz(self, audio16k, t0):
        """Empezó a sonar una frase (audio a 16 kHz) en el instante t0."""
        with self.lock:
            # [t0, audio, t_corte, ya alineada] (02-12: el cancelador corrige t0 de cada frase, ver _alinear)
            self.voces.append([t0, np.asarray(audio16k, np.float32), None, False])
            if len(self.voces) > 200:                     # tope por si nadie consulta (no debería pasar)
                self.voces = self.voces[-200:]

    def cortar_voz(self, t):
        """Se calló a la mitad (callar): lo que quedaba de las frases desde t ya no suena."""
        with self.lock:
            for v in self.voces:
                if v[0] + len(v[1]) / RATE > t and (v[2] is None or v[2] > t):
                    v[2] = t

    def sin_alinear(self):
        """Frases que el cancelador todavía no alinea (lista de las mismas entradas: puede corregir su t0)."""
        with self.lock:
            return [v for v in self.voces if not v[3]]

    def poner_cancion(self, audio16k, pos):
        with self.lock:
            self.cancion = (np.asarray(audio16k, np.float32), pos)

    def quitar_cancion(self):
        with self.lock:
            self.cancion = None

    def tramo(self, t_ini, n):
        """(n muestras de lo que sonaba desde t_ini, True si algo sonaba en ese tramo)."""
        out, hay = None, False
        t_fin = t_ini + n / RATE
        with self.lock:
            if self.voces and self.voces[0][0] + len(self.voces[0][1]) / RATE < t_ini - 5.0:
                # las frases que terminaron hace más de 5 s ya no sirven (el micrófono pregunta siempre hacia adelante)
                self.voces = [v for v in self.voces if v[0] + len(v[1]) / RATE >= t_ini - 5.0]
            voces, cancion = list(self.voces), self.cancion
        for t0, a, corte, _ in voces:
            fin = t0 + len(a) / RATE
            if corte is not None:
                fin = min(fin, corte)
            if fin <= t_ini or t0 >= t_fin:
                continue
            i0 = int(round((t_ini - t0) * RATE))          # índice en la frase del primer elemento del tramo
            j0, j1 = max(0, -i0), min(n, int(round((fin - t0) * RATE)) - i0)
            if j1 <= j0:
                continue
            if out is None:
                out = np.zeros(n, np.float32)
            out[j0:j1] += a[i0 + j0:i0 + j1]
            hay = True
        if cancion is not None:
            a, pos = cancion
            try:
                p = pos(t_ini)
            except Exception:
                p = None
            if p is not None:
                i0 = int(round(p * RATE))
                j0, j1 = max(0, -i0), min(n, len(a) - i0)
                if j1 > j0:
                    if out is None:
                        out = np.zeros(n, np.float32)
                    out[j0:j1] += a[i0 + j0:i0 + j1]
                    hay = True
        if out is None:
            out = np.zeros(n, np.float32)
        return out, hay


# ------------------------------------------------------------------ motores
class _Webrtc:
    nombre = 'webrtc'

    def __init__(self):
        import pywebrtc_audio
        self.ec = pywebrtc_audio.EchoCanceller(RATE, 1, 0)

    def process(self, mic_i16, ref_i16, adaptar=True):
        return np.asarray(self.ec.process(mic_i16, ref_i16), dtype=np.int16)

    def reset(self):
        self.ec.reset()


class _Nlms:
    """NLMS por bloques en frecuencia (PBFDAF, solapar-guardar): bloques de 10 ms, P particiones (P*10 ms de eco que
 aprende). Paso variable: si lo que sobra es mucho más que el eco estimado (hablas encima o aún no aprende),
 adapta más lento, para no "desaprender" con tu voz. Solo resta (lineal): no aplasta tu voz."""
    nombre = 'nlms'

    def __init__(self, particiones=16, mu=0.5):
        self.L, self.P, self.mu = TROZO, int(particiones), float(mu)
        self.reset()

    def reset(self):
        L, P = self.L, self.P
        self.W = np.zeros((P, L + 1), np.complex128)
        self.X = np.zeros((P, L + 1), np.complex128)
        self.x_prev = np.zeros(L)
        self.pot = np.full(L + 1, 1e-6)
        self.pot_e, self.pot_y = 1e-6, 1e-6

    def _trozo(self, d, x, adaptar=True):
        L = self.L
        Xk = np.fft.rfft(np.concatenate([self.x_prev, x]))
        self.x_prev = x
        self.X = np.roll(self.X, 1, axis=0)
        self.X[0] = Xk
        Y = (self.W * self.X).sum(axis=0)
        y = np.fft.irfft(Y)[L:]
        e = d - y
        self.pot = 0.9 * self.pot + 0.1 * (np.abs(Xk) ** 2)
        pe, py = float(e @ e), float(y @ y)
        self.pot_e = 0.7 * self.pot_e + 0.3 * pe
        self.pot_y = 0.7 * self.pot_y + 0.3 * py
        if adaptar and float(x @ x) > 1e-7 * L:                       # sin referencia no se aprende nada
            mu = self.mu * min(1.0, max(0.1, 2.0 * self.pot_y / (self.pot_e + 1e-9)))
            E = np.fft.rfft(np.concatenate([np.zeros(L), e]))
            G = (mu / (self.P * self.pot + 1e-6)) * np.conj(self.X) * E
            g = np.fft.irfft(G, axis=1)[:, :L]            # restricción del gradiente (filtro lineal, no circular)
            self.W += np.fft.rfft(np.concatenate([g, np.zeros_like(g)], axis=1), axis=1)
        return e

    def process(self, mic_i16, ref_i16, adaptar=True):
        return _por_trozos(self, mic_i16, ref_i16, adaptar)

    def respuesta(self):
        """Camino parlante -> micrófono aprendido (respuesta al impulso en el tiempo, 16 kHz)."""
        return np.fft.irfft(self.W, axis=1)[:, :self.L].ravel()


def _por_trozos(motor, mic_i16, ref_i16, adaptar):
    d = mic_i16.astype(np.float64) / 32768.0
    x = ref_i16.astype(np.float64) / 32768.0
    out = np.empty_like(d)
    L = motor.L
    for i in range(0, len(d) - L + 1, L):
        out[i:i + L] = motor._trozo(d[i:i + L], x[i:i + L], adaptar)
    resto = len(d) % L
    if resto:
        out[len(d) - resto:] = d[len(d) - resto:]
    return (np.clip(out, -1, 1) * 32767).astype(np.int16)


class _Kalman:
    """02-12 (Smart App Control bloquea la DLL de webrtc): filtro de Kalman por bloques en frecuencia (PFDKF,
 Enzner/Vary y Kuech et al.), solo numpy, sin archivos .pyd/.dll nuevos. Bloques de 10 ms, P particiones
 (P*10 ms de eco). El paso lo decide la incertidumbre de cada frecuencia: aprende rápido al principio y se frena
 solo cuando hablas encima (tu voz sube el "ruido de observación"). Después, un supresor de eco residual suave
 (coherencia entre lo que sobra y el eco estimado, piso `cancelar_eco_supresor_db`): baja el resto de eco que el
 filtro lineal no alcanza (saturación del parlante), casi sin tocar tu voz."""
    nombre = 'kalman'

    def __init__(self, particiones=24, A=0.9995, p0=1.0, supresor=True, piso_db=-18.0, sobre=2.0):
        self.L, self.P_n, self.A2, self.p0 = TROZO, int(particiones), A * A, float(p0)
        self.supresor, self.piso, self.sobre = bool(supresor), 10 ** (float(piso_db) / 20), float(sobre)
        self.ventana = np.sqrt(np.hanning(2 * TROZO + 1)[:2 * TROZO])
        self.reset()

    def reset(self):
        L, P = self.L, self.P_n
        self.H = np.zeros((P, L + 1), np.complex128)
        self.X = np.zeros((P, L + 1), np.complex128)
        self.Pk = np.full((P, L + 1), self.p0)
        self.x_prev = np.zeros(L)
        self.psi = np.full(L + 1, 1e-4)
        self.se, self.sy = np.full(L + 1, 1e-12), np.full(L + 1, 1e-12)
        self.ey = np.zeros(L + 1, np.complex128)
        self.g_prev = np.ones(L + 1)
        self.e_prev, self.y_prev, self.ola = np.zeros(L), np.zeros(L), np.zeros(L)

    def _trozo(self, d, x, adaptar=True):
        L = self.L
        Xk = np.fft.rfft(np.concatenate([self.x_prev, x]))
        self.x_prev = x
        self.X = np.roll(self.X, 1, axis=0)
        self.X[0] = Xk
        y = np.fft.irfft((self.H * self.X).sum(axis=0))[L:]
        e = d - y
        if adaptar:
            E = np.fft.rfft(np.concatenate([np.zeros(L), e]))
            X2 = np.abs(self.X) ** 2
            self.psi = 0.5 * self.psi + 0.5 * np.abs(E) ** 2          # lo que no es eco (tu voz, ruido, error)
            mu = self.Pk / ((self.Pk * X2).sum(axis=0) + self.psi + 1e-10)
            g = np.fft.irfft(mu * np.conj(self.X) * E, axis=1)[:, :L]  # restricción: filtro lineal, no circular
            self.H += np.fft.rfft(np.concatenate([g, np.zeros_like(g)], axis=1), axis=1)
            self.Pk = np.maximum(self.A2 * (1 - 0.5 * mu * X2) * self.Pk + (1 - self.A2) * np.abs(self.H) ** 2,
                                 1e-8)
        return self._suprimir(e, y) if self.supresor else e

    def _suprimir(self, e, y):
        L = self.L
        Ef = np.fft.rfft(np.concatenate([self.e_prev, e]) * self.ventana)
        Yf = np.fft.rfft(np.concatenate([self.y_prev, y]) * self.ventana)
        self.e_prev, self.y_prev = e, y
        a = 0.85
        self.se = a * self.se + (1 - a) * np.abs(Ef) ** 2
        self.sy = a * self.sy + (1 - a) * np.abs(Yf) ** 2
        self.ey = a * self.ey + (1 - a) * Ef * np.conj(Yf)
        coh = np.abs(self.ey) ** 2 / (self.se * self.sy + 1e-20)      # 0..1: cuánto de lo que sobra es eco
        g = np.clip(1 - self.sobre * coh, self.piso, 1.0)
        g = np.maximum(g, 0.6 * self.g_prev)                         # suelta despacio (sin "ruido musical")
        self.g_prev = g
        out = np.fft.irfft(Ef * g) * self.ventana
        r = self.ola + out[:L]
        self.ola = out[L:]
        return r

    def process(self, mic_i16, ref_i16, adaptar=True):
        return _por_trozos(self, mic_i16, ref_i16, adaptar)

    def respuesta(self):
        return np.fft.irfft(self.H, axis=1)[:, :self.L].ravel()

    def cargar(self, H):
        """02-12 (ecotele): parte con un camino ya aprendido (el del arranque anterior con la misma salida). La
 incertidumbre queda alta (p0): si el camino cambió, lo vuelve a aprender igual de rápido que desde cero."""
        self.reset()
        self.H = np.array(H, np.complex128)


def crear_motor(nombre, cfg=None):
    """(motor, nombre real). speex no existe en Windows sin compilar -> webrtc.
 02-12: "kalman" = motor propio en numpy (no necesita DLL nueva: el Control inteligente de aplicaciones de Windows
 no tiene nada que bloquear). Si webrtc no carga (desde el 02-12 Windows bloquea su .pyd), la reserva es
 `cancelar_eco_reserva` ("kalman"; "nlms" = la de antes, mucho peor con voz)."""
    cfg = cfg or {}
    nombre = str(nombre or 'kalman').lower()

    def kalman():
        return _Kalman(particiones=int(cfg.get('cancelar_eco_particiones', PARTICIONES) or PARTICIONES),
                       supresor=bool(cfg.get('cancelar_eco_supresor', True)),
                       piso_db=float(cfg.get('cancelar_eco_supresor_db', -18))), 'kalman'
    if nombre in ('kalman', 'pfdkf', 'propio'):
        return kalman()
    if nombre in ('speex', 'speexdsp'):
        try:
            import speexdsp  # noqa: F401 (no hay rueda para Windows: casi siempre falla)
        except Exception:
            nombre = 'webrtc'
    if nombre in ('webrtc', 'pywebrtc', 'aec3', 'livekit'):
        try:
            return _Webrtc(), 'webrtc'
        except Exception:
            pass
        if str(cfg.get('cancelar_eco_reserva', 'kalman')).lower() != 'nlms':
            return kalman()
    return _Nlms(), 'nlms'


# ------------------------------------------------------------------ retardo (GCC-PHAT)
def medir_retardo(mic, ref, max_ms=1000):
    """(retardo en ms, nitidez) de ref -> mic con GCC-PHAT; nitidez = pico / media del resto (>= 8 = confiable)."""
    n = len(mic)
    nfft = 1 << int(np.ceil(np.log2(2 * n)))
    M = np.fft.rfft(mic, nfft)
    R_ = np.fft.rfft(ref, nfft)
    C = M * np.conj(R_)
    C /= np.abs(C) + 1e-12
    cc = np.fft.irfft(C, nfft)
    max_lag = int(max_ms / 1000 * RATE)
    zona = np.abs(cc[:max_lag])
    k = int(np.argmax(zona))
    resto = np.delete(zona, range(max(0, k - 8), min(len(zona), k + 9)))
    nitidez = float(zona[k] / (np.mean(resto) + 1e-12))
    return k * 1000.0 / RATE, nitidez


# ------------------------------------------------------------------ cancelador
class Cancelador:
    """procesar(bloque int16, t_fin) -> bloque sin el eco de Claude. Sin Claude sonando devuelve el MISMO bloque."""

    MARGEN_MS = 40               # el eco se busca desde un poco antes del retardo medido (AEC3/NLMS lo afinan)
    TOL_NUEVA_MS = 20            # 02-12: 2 medidas flojas "parecidas" = a menos de 20 ms

    def __init__(self, ref=None, motor=None, retardo_ms=None, cola_s=None, guardar=True, cfg=None):
        cfg = _cfg() if cfg is None else cfg
        self.ref = ref if ref is not None else Referencia()
        self.motor, self.nombre_motor = crear_motor(motor or cfg.get('cancelar_eco_motor', 'kalman'), cfg)
        # 02-12: alinear cada frase (pygame la hace sonar 0-23 ms después de play(), distinto cada vez; AEC3 lo
        # absorbe solo, un filtro lineal no). Con webrtc no hace falta.
        al = cfg.get('cancelar_eco_alinear', 'auto')
        self.alinear = (self.nombre_motor != 'webrtc') if str(al).lower() == 'auto' else bool(al)
        self.alinear_s = float(cfg.get('cancelar_eco_alinear_s', 0.3))
        self.anillo = []                  # [(t_ini, bloque float32)] últimos ~2 s de micrófono mientras suena Claude
        self.alineadas, self.ajustes = 0, []
        self.alin_motor = 0               # frases alineadas desde el último reset del filtro
        self.cola_s = float(cfg.get('cancelar_eco_cola_s', 0.8) if cola_s is None else cola_s)
        self.whisper = str(cfg.get('cancelar_eco_whisper', 'crudo')).lower()      # qué audio transcribe Whisper
        self.guardar = guardar
        fijo = float(cfg.get('cancelar_eco_retardo_ms', 0) or 0) if retardo_ms is None else float(retardo_ms)
        self.retardo_fijo = fijo > 0
        # guardar=False (pruebas): ni lee ni escribe memoria\eco_retardo.json
        self.retardo_ms = fijo if fijo > 0 else (self._leer_retardo() if guardar else None)
        # 02-12 (ecotele): retardo y camino aprendido POR SALIDA (tele, audífonos...): al cambiar la salida de Windows
        # (modo acostado/escritorio) se usa lo de esa salida en vez de lo de la otra; al arrancar, el filtro parte con
        # lo aprendido la vez anterior (antes partía en cero y la 1.ª frase, "En línea", se oía casi entera)
        self.por_salida = bool(cfg.get('cancelar_eco_por_salida', True)) and guardar
        self.recordar = bool(cfg.get('cancelar_eco_recordar_filtro', True)) and guardar
        self.salida = str(self._leer_datos().get('salida') or '') if guardar else ''
        self.salida_nueva = None          # la prepara el hilo de _revisar_salida; se aplica en procesar, en silencio
        self.t_filtro_guardado = 0.0
        self.aviso = ''                   # para el log de iniciar ("filtro recordado")
        self.activo_wall = 0.0            # time.time() del último bloque con Claude sonando (o su cola): sono_desde
        self.particiones = int(getattr(self.motor, 'P_n', 0) or 0)
        self.medidas = []                 # últimas medidas (ms) aceptadas
        self.n_medidas = 0
        # 02-12 (_antes_eco_arranque): sin retardo sabido (salida nueva, 1.ª vez) una sola medida floja ya no se
        # guarda: hace falta nitidez >= `cancelar_eco_nitidez_nueva` (12) o 2 medidas parecidas (±20 ms). Mientras,
        # sigue lo de antes (sin retardo = el filtro busca desde 0 ms). `cancelar_eco_medida_segura` false = como antes
        self.medida_segura = bool(cfg.get('cancelar_eco_medida_segura', True))
        try:
            self.nitidez_nueva = float(cfg.get('cancelar_eco_nitidez_nueva', 12))
        except (TypeError, ValueError):
            self.nitidez_nueva = 12.0
        self.candidata = None             # (ms, nitidez) medida floja que espera otra parecida
        # 02-12 (_antes_retardo_dudoso): un retardo guardado SIN nitidez (de antes de la medida segura) o con nitidez
        # < 12 y sin confirmar no es confiable ("Altavoces (Realtek)" quedó con 563 ms medidos con nitidez 8-9): se
        # parte sin retardo (ni su camino aprendido) y la próxima medida segura lo reemplaza. Se guarda la nitidez.
        self.retardo_dudoso = None        # ms del retardo guardado que no se usó por no ser confiable
        self.nit_ultima, self.confirmada = None, False
        if guardar and not self.retardo_fijo and self.retardo_ms and self.medida_segura:
            datos = self._leer_datos()
            dato = (datos.get('salidas') or {}).get(self.salida) if self.salida else None
            if not self._confiable(dato if isinstance(dato, dict) else datos):
                self.retardo_dudoso, self.retardo_ms = self.retardo_ms, None
                self.aviso = 'el retardo guardado (%.0f ms) no es confiable: se mide de nuevo' % self.retardo_dudoso
        self.hist_mic, self.hist_ref = [], []
        self.hist_n, self.nuevas = 0, 0
        self.midiendo = False
        self.ultimo_activo = -1e9
        self.activo = False               # ahora mismo está restando eco (para claudia.log / burbuja)
        self.bloques, self.seg_cpu = 0, 0.0
        self.base, self.muestras, self.ventana = None, 0, None     # reloj del micrófono (ver _reloj)
        self.corr_ms = None               # corrimiento que se usa ahora (solo cambia entre frases, ver procesar)
        self.corr_medido = False
        self.errores = 0
        self.log = None                   # función log(texto, color) de Claudia (la pone iniciar)
        if self.recordar and self.retardo_ms:
            self._poner_filtro(self._leer_filtro(self.salida, self.retardo_ms))

    # --- retardo guardado
    @staticmethod
    def _leer_datos():
        try:
            with open(RUTA_RETARDO, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    @classmethod
    def _leer_retardo(cls):
        try:
            return float(cls._leer_datos().get('retardo_ms', 0)) or None
        except (TypeError, ValueError):
            return None

    def _confiable(self, dato):
        """¿El retardo guardado (dict de una salida o el de arriba) se midió bien? Nitidez >= `cancelar_eco_nitidez_nueva`
 o confirmado por 2 medidas parecidas. Sin nitidez guardada (medidas de antes del 02-12 tarde) = no."""
        if not isinstance(dato, dict):
            return False
        if dato.get('confirmada'):
            return True
        try:
            return float(dato.get('nitidez')) >= self.nitidez_nueva
        except (TypeError, ValueError):
            return False

    def _guardar_retardo(self):
        if not self.guardar:
            return
        try:
            datos = self._leer_datos()
            salidas = datos.get('salidas') if isinstance(datos.get('salidas'), dict) else {}
            calidad = {}                                     # 02-12 (_antes_retardo_dudoso): con qué nitidez se midió
            if self.nit_ultima is not None:
                calidad['nitidez'] = round(float(self.nit_ultima), 1)
            if self.confirmada:
                calidad['confirmada'] = True
            if self.salida:                                  # 02-12 (ecotele): cada salida con su retardo
                salidas[self.salida] = dict({'retardo_ms': round(self.retardo_ms, 1),
                                             'fecha': time.strftime('%Y-%m-%d %H:%M')}, **calidad)
            os.makedirs(os.path.dirname(RUTA_RETARDO), exist_ok=True)
            tmp = RUTA_RETARDO + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(dict({'retardo_ms': round(self.retardo_ms, 1), 'motor': self.nombre_motor,
                                'fecha': time.strftime('%Y-%m-%d %H:%M'), 'salida': self.salida,
                                'salidas': salidas}, **calidad), f, ensure_ascii=False)
            os.replace(tmp, RUTA_RETARDO)
        except Exception:
            pass

    # --- camino aprendido por salida (02-12, ecotele)
    def _leer_filtro(self, salida, retardo_ms):
        """{'H', 'corr_ms'} guardado para esa salida si sirve con este motor, estas particiones y este retardo."""
        if not (self.recordar and hasattr(self.motor, 'cargar') and retardo_ms):
            return None
        try:
            with np.load(_archivo_filtro(salida), allow_pickle=False) as z:
                H, corr = np.array(z['H']), float(z['corr_ms'])
                motor, sal = str(z['motor']), str(z['salida'])
            if motor != self.nombre_motor or sal != (salida or '') or H.shape != self.motor.H.shape:
                return None
            if not np.isfinite(H).all() or abs(max(0.0, retardo_ms - self.MARGEN_MS) - corr) > 1:
                return None
            return {'H': H, 'corr_ms': corr}
        except Exception:
            return None

    def _poner_filtro(self, f):
        if not f:
            return False
        self.motor.cargar(f['H'])
        # alin_motor 4 = cada frase se alinea guiada por ESTE camino (igual que cuando se aprendió); con 0 se alineaba
        # por el retardo medido y el camino recordado quedaba corrido unos ms (casi no servía: prueba_eco --tele)
        self.corr_ms, self.corr_medido, self.alin_motor = f['corr_ms'], True, 4
        self.aviso = 'camino aprendido recordado'
        return True

    def _tal_vez_guardar_filtro(self):
        """Al terminar de sonar Claude: guarda lo aprendido (cada >= 30 s, solo si ya alineó 3+ frases)."""
        if not (self.recordar and hasattr(self.motor, 'cargar') and self.alin_motor >= 3 and self.corr_ms is not None):
            return
        ahora = time.monotonic()
        if ahora - self.t_filtro_guardado < 30:
            return
        H = np.array(self.motor.H)
        if not np.isfinite(H).all():
            return
        self.t_filtro_guardado = ahora
        datos = dict(H=H, corr_ms=float(self.corr_ms), retardo_ms=float(self.retardo_ms or 0),
                     motor=self.nombre_motor, salida=self.salida or '')

        def escribir():
            try:
                os.makedirs(CARPETA_FILTRO, exist_ok=True)
                ruta = _archivo_filtro(datos['salida'])
                tmp = ruta[:-4] + '_tmp.npz'
                np.savez(tmp, **datos)
                os.replace(tmp, ruta)
            except Exception:
                pass
        threading.Thread(target=escribir, daemon=True, name='eco_filtro').start()

    def revisar_salida(self):
        """Hilo aparte (lo lanza sonando_voz cada >= 15 s): ¿Claude suena por otra salida? Deja preparado lo de esa
 salida (retardo y camino guardados) y procesar lo aplica cuando no está sonando nada."""
        try:
            nombre = _salida_ahora()
        except Exception:
            return
        if not nombre or nombre == self.salida:
            return
        if not self.salida:                  # 1.ª vez (antes no se anotaba la salida): lo guardado era de esta
            self.salida = nombre
            return
        dato = {} if self.retardo_fijo else (self._leer_datos().get('salidas') or {}).get(nombre, {})
        dato = dato if isinstance(dato, dict) else {}
        try:
            r = float(dato.get('retardo_ms')) if dato.get('retardo_ms') else None
        except (TypeError, ValueError):
            r = None
        dudoso = None
        if r and self.medida_segura and not self._confiable(dato):    # 02-12 (_antes_retardo_dudoso)
            dudoso, r = r, None
        self.salida_nueva = {'salida': nombre, 'retardo_ms': r, 'dudoso': dudoso,
                             'filtro': self._leer_filtro(nombre, r if r else self.retardo_ms)}

    def _cambiar_salida(self, n):
        viejo = self.salida
        self.salida = n['salida']
        if not self.retardo_fijo:
            self.retardo_ms = n['retardo_ms']               # None = se mide de nuevo con las próximas frases
            self.medidas, self.n_medidas = [], 0
            self.candidata = None
            self.retardo_dudoso = n.get('dudoso')
        self.motor.reset()
        self.alin_motor, self.corr_ms, self.corr_medido = 0, None, False
        self.hist_mic, self.hist_ref, self.hist_n = [], [], 0
        recordado = self._poner_filtro(n['filtro']) if self.retardo_ms else False
        if self.log:
            self.log('Cancelación de eco: Claude suena ahora por "%s" (antes "%s"): retardo %s%s%s' % (
                self.salida, viejo, '%.0f ms' % self.retardo_ms if self.retardo_ms else 'se mide de nuevo',
                ' (el guardado, %.0f ms, no es confiable)' % self.retardo_dudoso
                if self.retardo_dudoso and not self.retardo_ms else '',
                ', camino aprendido recordado' if recordado else ''), 'g')

    def _medir(self, mic, ref):
        try:
            ms, nit = medir_retardo(mic, ref)
            if nit < 8:
                return
            confirmada = False
            if self.medida_segura and nit < self.nitidez_nueva:
                # 02-12 (_antes_eco_arranque): "Altavoces (Realtek)" guardó 302 ms con nitidez 8 (ruido casi seguro).
                # 02-12 (_antes_retardo_dudoso): también con un retardo ya sabido: medidas flojas sueltas (192, 368,
                # 396 ms, nitidez 8-12) lo movieron de 302 a 563 ms. Ahora toda medida floja espera otra parecida.
                cand = self.candidata
                if cand is None or abs(ms - cand[0]) > self.TOL_NUEVA_MS:
                    self.candidata = (ms, nit)
                    if self.log and self.retardo_ms is None:
                        self.log('Cancelación de eco: medida dudosa %.0f ms (nitidez %.0f): espero otra parecida '
                                 'antes de guardarla' % (ms, nit), 'g')
                    return
                ms = (ms + cand[0]) / 2.0                # 2 medidas parecidas: vale el promedio
                nit, confirmada = max(nit, cand[1]), True
            self.candidata = None
            self.nit_ultima, self.confirmada = nit, confirmada
            self.medidas = (self.medidas + [ms])[-3:]
            self.n_medidas += 1
            if self.retardo_ms is None:
                nuevo = ms
            elif len(self.medidas) < 3 and (self.alinear or self.n_medidas > 3):
                # 02-12 (ecotele): con un retardo ya sabido, una medida suelta (el registro tiene "936 ms, nitidez
                # 11" sueltos) ya no lo mueve: la mediana de 3
                return
            elif len(self.medidas) == 1:
                nuevo = ms
            else:
                nuevo = float(np.median(self.medidas))      # un salto suelto no mueve nada: la mediana de 3
            # con alinear (02-12) cada frase se corrige sola: el retardo base solo se mueve con un cambio real (> 25 ms)
            if self.retardo_ms is None or abs(nuevo - self.retardo_ms) > (
                    25 if self.alinear and (self.n_medidas > 3 or self.corr_medido) else 5):
                self.retardo_ms = nuevo
                self._guardar_retardo()
                if self.log:
                    self.log('Cancelación de eco: retardo parlante -> micrófono %.0f ms (nitidez %.0f%s; %s, %.2f ms '
                             'por bloque)%s' % (nuevo, nit, ', 2 medidas parecidas' if confirmada else '',
                                                self.nombre_motor, 1000 * self.seg_cpu / max(1, self.bloques),
                                                ' (reemplaza los %.0f ms guardados, que no eran confiables)'
                                                % self.retardo_dudoso if self.retardo_dudoso else ''), 'g')
                self.retardo_dudoso = None
        finally:
            self.midiendo = False

    def _historial(self, mic, ref_crudo):
        """Guarda ~3 s de micrófono y referencia SIN correr (mientras suena Claude) y cada ~2 s mide el retardo."""
        if self.retardo_fijo:
            return
        self.hist_mic.append(mic.astype(np.float32))
        self.hist_ref.append(ref_crudo)
        self.hist_n += len(mic)
        self.nuevas += len(mic)
        while self.hist_n - len(self.hist_mic[0]) >= 3 * RATE:
            self.hist_n -= len(self.hist_mic.pop(0))
            self.hist_ref.pop(0)
        if self.nuevas >= 2 * RATE and self.hist_n >= 3 * RATE and not self.midiendo:
            r = np.concatenate(self.hist_ref)
            if float(np.mean(r ** 2)) > 1e-6:                # algo de voz de Claude (no solo silencio entre frases)
                self.nuevas = 0
                self.midiendo = True
                threading.Thread(target=self._medir, args=(np.concatenate(self.hist_mic), r),
                                 daemon=True, name='eco_retardo').start()

    def reiniciar_reloj(self):
        """El micrófono se reabrió (cambio, suspensión): el contador de muestras empieza de nuevo."""
        self.base, self.muestras, self.ventana = None, 0, None

    def _reloj(self, n, t_llega):
        """Hora en que terminó de grabarse el bloque, por el contador de muestras (los bloques MME llegan a
 tirones, así que la hora de llegada sola salta varios ms). base = la llegada más temprana vista. Mientras
 Claude suena la base NO se mueve (un salto de 1 ms ya desalinea el eco), salvo un salto grande (> 20 ms,
 se perdieron bloques); en silencio sigue la deriva entre el reloj del micrófono y el del PC (cada 2 s)."""
        self.muestras += n
        off = t_llega - self.muestras / RATE
        if self.base is None:
            self.base, self.ventana = off, [off, n]
            return self.base + self.muestras / RATE
        v = self.ventana
        v[0], v[1] = min(v[0], off), v[1] + n
        tolera = 0.02 if self.activo else 0.0             # sonando Claude: solo saltos grandes (> 20 ms)
        if off < self.base - tolera:
            self.base = off
        if v[1] >= 2 * RATE:                              # cada 2 s: ¿la llegada más temprana quedó más tarde?
            if v[0] > self.base + (0.02 if self.activo else 0.002):
                self.base = v[0]                          # deriva entre relojes (o se perdieron bloques)
            self.ventana = [float('inf'), 0]
        return self.base + self.muestras / RATE

    VENTANA_S = 0.05             # alinear frase: se busca su eco ±50 ms alrededor del retardo medido
    NITIDEZ_FRASE = 5.0          # pico mínimo de la correlación para creerle (con 0,3 s de voz)

    def _mic_entre(self, ini, fin):
        """Micrófono (float32) entre los instantes ini y fin, del anillo; None si no alcanza."""
        if not self.anillo:
            return None
        t_a = self.anillo[0][0]
        todo = np.concatenate([b for _, b in self.anillo]).astype(np.float32) / 32768.0
        i0, i1 = int(round((ini - t_a) * RATE)), int(round((fin - t_a) * RATE))
        if i0 < 0 or i1 > len(todo) or i1 - i0 < RATE // 10:
            return None
        return todo[i0:i1]

    def _alinear(self, bloque, t_ini, t_fin, corr):
        """02-12. Cada frase suena 0-23 ms después de lo anotado (búfer de pygame, distinto en cada play()): un
 filtro lineal (kalman/nlms) aprende el camino de UNA alineación y con la siguiente frase ya no sirve (eco
 quitado ~1 dB). Aquí, tras los primeros `cancelar_eco_alinear_s` de cada frase, se mide con GCC-PHAT dónde
 cayó su eco (±50 ms del retardo) y se corrige el t0 de esa frase en la Referencia: todas quedan con el mismo
 retardo y lo aprendido sirve. Mientras una frase no está alineada el filtro resta pero NO aprende (si no,
 se desarma). -> True = congelar el aprendizaje en este bloque."""
        self.anillo.append((t_ini, bloque))
        while self.anillo and self.anillo[0][0] < t_fin - 2.0:
            self.anillo.pop(0)
        D, V = self.retardo_ms / 1000.0, self.VENTANA_S
        congelar = False
        h = None
        if self.alin_motor >= 4 and hasattr(self.motor, "respuesta"):
            h = self.motor.respuesta()                # el camino que ya aprendió: guía más fina que el audio solo
            if not np.isfinite(h).all() or float(h @ h) < 1e-4:
                h = None
        for v in self.ref.sin_alinear():
            t0, a, corte = v[0], v[1], v[2]
            dur = len(a) / RATE if corte is None else min(len(a) / RATE, corte - t0)
            if dur < 0.1:
                v[3] = True
                continue
            if t_ini - corr < t0:                     # su referencia todavía no entra al filtro
                continue
            congelar = True
            w = min(self.alinear_s, dur)
            base = t0 + (corr if h is not None else D)     # dónde debería empezar su eco
            if t_fin < base + w + V:                  # aún no llega todo el tramo que se mide
                if t_fin > t0 + D + dur + 2.0:        # (no debería pasar) se quedó atrás: se deja como está
                    v[3] = True
                continue
            v[3] = True
            m = self._mic_entre(base - V, base + w + V)
            if m is None:
                continue
            k = min(len(a), int(w * RATE))
            guia = a[:k] if h is None else np.convolve(a[:k], h)[:k]
            r = np.zeros(len(m), np.float32)
            k = min(k, len(m))
            r[:k] = guia[:k]                          # lag V = justo donde se esperaba (la ventana parte en base - V)
            if float(np.mean(r ** 2)) < 1e-9:
                continue
            lag_ms, nit = medir_retardo(m, r, max_ms=2000 * V)
            if nit >= self.NITIDEZ_FRASE and abs(lag_ms / 1000.0 - V) < V - 0.004:     # en el borde = dudoso
                aj = lag_ms / 1000.0 - V
                v[0] = t0 + aj
                self.alineadas += 1
                self.alin_motor += 1
                self.ajustes = (self.ajustes + [round(aj * 1000, 1)])[-20:]
        return congelar

    def procesar(self, bloque, t_llega=None):
        n = len(bloque)
        t_fin = self._reloj(n, time.monotonic() if t_llega is None else t_llega)
        t_ini = t_fin - n / RATE
        nueva = self.salida_nueva
        if nueva is not None and not self.activo:            # 02-12 (ecotele): otra salida (tele <-> audífonos)
            self.salida_nueva = None
            try:
                self._cambiar_salida(nueva)
            except Exception:
                self.errores += 1
        # el corrimiento cambia solo entre frases (un salto a mitad de frase desarma lo aprendido), salvo la 1.ª
        # medida (antes de medir no hay nada aprendido que cuidar)
        deseado = max(0.0, (self.retardo_ms or 0.0) - self.MARGEN_MS)
        if self.corr_ms is None or not self.activo or (not self.corr_medido and self.retardo_ms):
            # 02-12 (ecotele): antes solo se reiniciaba si cambiaba MIENTRAS sonaba; entre frases el camino aprendido
            # quedaba corrido en el tiempo (p. ej. tras pasar de los audífonos a la tele)
            if self.corr_ms is not None and abs(deseado - self.corr_ms) > 1:
                self.motor.reset()
                self.alin_motor = 0
            self.corr_ms, self.corr_medido = deseado, bool(self.retardo_ms)
        corr = self.corr_ms / 1000.0
        congelar = False
        if self.alinear and self.retardo_ms:
            try:
                congelar = self._alinear(bloque, t_ini, t_fin, corr)
            except Exception:
                self.errores += 1
        ref, hay = self.ref.tramo(t_ini - corr, n)
        if hay:
            self.ultimo_activo = t_fin
        elif t_fin - self.ultimo_activo > self.cola_s:
            if self.activo:
                self.activo = False
                self.hist_mic, self.hist_ref, self.hist_n = [], [], 0
                self._tal_vez_guardar_filtro()                # 02-12 (ecotele): para el próximo arranque
            return bloque                                     # sin Claude sonando: el mismo bloque, sin tocar
        self.activo = True
        self.activo_wall = time.time()
        t0 = time.perf_counter()
        try:
            ref_crudo, hay_crudo = self.ref.tramo(t_ini, n) if corr else (ref, hay)
            if hay_crudo or hay:
                self._historial(bloque, ref_crudo)
            limpio = self.motor.process(np.ascontiguousarray(bloque, dtype=np.int16),
                                        (np.clip(ref, -1, 1) * 32767).astype(np.int16), adaptar=not congelar)
        except Exception:
            self.errores += 1
            return bloque
        self.seg_cpu += time.perf_counter() - t0
        self.bloques += 1
        return limpio

    def resumen(self):
        return {'motor': self.nombre_motor, 'retardo_ms': self.retardo_ms, 'bloques': self.bloques,
                'ms_por_bloque': round(1000 * self.seg_cpu / max(1, self.bloques), 3), 'errores': self.errores,
                'frases_alineadas': self.alineadas}


# ------------------------------------------------------------------ lo que usa Claudia
REF = Referencia()
_CANCELADOR = None


def iniciar(cfg=None, log=None):
    """Lo llama Microfono al abrirse si "cancelar_eco" está activo. Devuelve el cancelador o None."""
    global _CANCELADOR
    if _CANCELADOR is None:
        try:
            _CANCELADOR = Cancelador(REF, cfg=cfg)
            _CANCELADOR.log = log
            if log:
                log('Cancelación de eco: activa (%s; retardo %s%s%s)' % (
                    _CANCELADOR.nombre_motor,
                    '%.0f ms' % _CANCELADOR.retardo_ms if _CANCELADOR.retardo_ms else 'se mide con la 1.ª frase',
                    '; salida "%s"' % _CANCELADOR.salida if _CANCELADOR.salida else '',
                    '; ' + _CANCELADOR.aviso if _CANCELADOR.aviso else ''))
        except Exception as e:
            if log:
                log('Cancelación de eco: no pude iniciarla (%s)' % e, 'a')
            return None
    return _CANCELADOR


class BloqueLimpio(np.ndarray):
    """Bloque sin eco que además lleva el crudo (.crudo): el detector de voz usa el limpio y DetectorNombre guarda el
 crudo para Whisper (modo "cancelar_eco_whisper": "crudo")."""
    crudo = None


def con_crudo(limpio, crudo):
    b = np.asarray(limpio).view(BloqueLimpio)
    b.crudo = crudo
    return b


def limpiar(bloque):
    """Gancho de Microfono._cb: sin cancelador (apagado), sin Claude sonando o con cualquier error, el bloque tal cual."""
    c = _CANCELADOR
    if c is None:
        return bloque
    try:
        limpio = c.procesar(bloque)
        if limpio is bloque or c.whisper != 'crudo':
            return limpio
        return con_crudo(limpio, bloque)
    except Exception:
        return bloque


def sonando_voz(sonido, frec, t0=None):
    """Voz._reproducir: la frase (pygame.mixer.Sound) empezó a sonar en t0 (time.monotonic(); None = ahora)."""
    if _CANCELADOR is None:
        return
    try:
        import pygame.sndarray
        t0 = time.monotonic() if t0 is None else t0
        REF.voz(a_16k(pygame.sndarray.array(sonido), frec), t0)
    except Exception:
        pass
    _revisar_salida()


_REVISION = {'t': -1e9, 'hilo': None}


def _revisar_salida():
    """02-12 (ecotele): cada >= 15 s de frases, en un hilo, mira si Claude suena por otra salida (tele <-> audífonos)."""
    c = _CANCELADOR
    if c is None or not c.por_salida:
        return
    ahora = time.monotonic()
    h = _REVISION['hilo']
    if ahora - _REVISION['t'] < 15 or (h is not None and h.is_alive()):
        return
    _REVISION['t'] = ahora
    _REVISION['hilo'] = threading.Thread(target=c.revisar_salida, daemon=True, name='eco_salida')
    _REVISION['hilo'].start()


def sono_desde(t_wall):
    """02-12 (ecotele): True si la voz o el canto de Claude (o su cola de eco, `cancelar_eco_cola_s`) sonó en el
 micrófono desde t_wall (time.time()). Lo usa el detector de "Claude" para no creerle a openWakeWord con su voz."""
    c = _CANCELADOR
    return c is not None and c.activo_wall >= t_wall


def callada():
    """Voz.callar_voz / frase cortada: lo que faltaba ya no suena."""
    if _CANCELADOR is not None:
        REF.cortar_voz(time.monotonic())


def cancion(ruta, pos):
    """Voz._cancion: la canción de Claude (pos(t) -> segundo que suena en el instante t, o None en pausa). Se decodifica
 en un hilo (~1 s); mientras, esa parte no se cancela."""
    if _CANCELADOR is None:
        return

    def cargar():
        try:
            import pygame
            import pygame.sndarray
            frec = (pygame.mixer.get_init() or (44100,))[0]
            REF.poner_cancion(a_16k(pygame.sndarray.array(pygame.mixer.Sound(ruta)), frec), pos)
        except Exception:
            pass
    threading.Thread(target=cargar, daemon=True, name='eco_cancion').start()


def sin_cancion():
    if _CANCELADOR is not None:
        REF.quitar_cancion()


def resumen():
    return _CANCELADOR.resumen() if _CANCELADOR is not None else None
# (el prototipo de loopback del 28-10, FuenteLoopback, quedó en respaldos\eco_antes_eco_20261029.py)
