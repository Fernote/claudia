"""Claude rápida mientras juegas (28-10).

Jugando (LoL, AION2...) la tarjeta de video está ocupada y faster-whisper en la GPU tardaba 10-110 s por frase.
Este módulo envuelve los modelos de Whisper de Claudia (`WhisperConmutable`, misma forma de usar: .transcribe) y,
SOLO mientras dura un juego (modo juego), puede entender con un Whisper chico en el procesador (CPU):

 config.json "juego_whisper_cpu":
 "auto" (por defecto) -> sigue en la GPU, pero si una frase tarda más de "juego_whisper_cpu_umbral_s" (4 s),
 esa frase se entiende enseguida con la CPU (la GPU termina sola en segundo plano y se
 bota); tras "juego_whisper_cpu_lentas" (2) frases lentas seguidas, pasa a la CPU hasta
 que termine el juego.
 "siempre" -> jugando, siempre CPU.
 "no" / false -> como antes (siempre GPU).
 "juego_whisper_cpu_modelo" ("base"), "juego_whisper_cpu_hilos" (2: deja 4 de los 6 núcleos al juego).
 Medido 28-10 en el i5-9400, solo CPU, frases de 2-4 s con ruido (tmp\\juego_cpu\\medir.py): base ~0,9 s (4 hilos)
 / ~1,2 s (2 hilos), entiende 92 % parecido; small ~2,8 s, 96 %; large-v3-turbo ~11 s (inservible en CPU).

Fuera del juego no cambia nada (llama directo al modelo de la GPU, sin hilos). Los cambios quedan en claudia.log.
"""
import os
import threading
import time


class EstadoJuego:
    """Lo compartido entre el modelo bueno y el chico: modelo de CPU, contador de lentas y si ya se pasó a CPU."""

    def __init__(self, cfg, en_juego, log=None, base_modelos=None, cargar_cpu=None):
        self.cfg = cfg                      # dict de config (se lee cada vez: el menú puede cambiarlo)
        self.en_juego = en_juego            # función -> (activo, nombre del juego)
        self._log = log or (lambda *a, **k: None)
        self.base_modelos = base_modelos
        self._cargar = cargar_cpu           # para las pruebas: función(nombre, hilos) -> modelo falso
        self.cpu = None
        self.cpu_nombre = ''
        self._lock = threading.Lock()
        self._lock_cuenta = threading.Lock()
        self.usando_cpu = False             # ya se pasó a la CPU (hasta que termine el juego)
        self.lentas = 0                     # frases lentas seguidas en la GPU
        self.gpu_ocupada = 0                # llamadas a la GPU abandonadas que aún corren
        self.ultimo = {}                    # última transcripción: {'donde', 'segundos'} (para pruebas y registro)

    # --- ajustes
    def modo(self):
        v = self.cfg.get('juego_whisper_cpu', 'auto')
        if v is True:
            return 'auto'
        if v in (False, None, '', 'no', 'off'):
            return 'no'
        return 'siempre' if str(v).lower() == 'siempre' else 'auto'

    def umbral(self):
        return max(0.5, float(self.cfg.get('juego_whisper_cpu_umbral_s', 4) or 4))

    def lentas_max(self):
        return max(1, int(self.cfg.get('juego_whisper_cpu_lentas', 2) or 2))

    def log(self, texto):
        try:
            self._log(texto, 'a')
        except Exception:
            pass

    def jugando(self):
        try:
            activo, juego = self.en_juego()
        except Exception:
            return False, ''
        return bool(activo), juego or ''

    # --- modelo de la CPU
    def modelo_cpu(self):
        nombre = str(self.cfg.get('juego_whisper_cpu_modelo', 'base') or 'base')
        with self._lock:
            if self.cpu is not None and self.cpu_nombre == nombre:
                return self.cpu
            hilos = int(self.cfg.get('juego_whisper_cpu_hilos', 2) or 2)
            try:                             # 21-11: el Whisper de reserva (gpu_trabada) ya es este: no cargar 2
                res = self.reserva() if getattr(self, 'reserva', None) else None
                if res is not None and self.reserva_nombre() == nombre:
                    self.cpu, self.cpu_nombre = res, nombre
                    return res
            except Exception:
                pass
            t0 = time.time()
            if self._cargar is not None:
                m = self._cargar(nombre, hilos)
            else:
                from faster_whisper import WhisperModel
                import numpy as np
                m = WhisperModel(nombre, device='cpu', compute_type='int8', cpu_threads=hilos,
                                 download_root=self.base_modelos)
                m.transcribe(np.zeros(16000, dtype=np.float32), language='es')     # calentar
            self.cpu, self.cpu_nombre = m, nombre
            self.log('Whisper en el procesador listo (%s, %d hilos, %.1f s)' % (nombre, hilos, time.time() - t0))
            return m

    def precargar(self):
        """Al empezar un juego: deja listo el modelo de CPU en segundo plano (~1 s), para no esperar después."""
        if self.modo() == 'no':
            return
        threading.Thread(target=self._precargar, daemon=True, name='whisper_cpu').start()

    def _precargar(self):
        try:
            self.modelo_cpu()
        except Exception as e:
            self.log('No pude cargar Whisper en el procesador (%s); sigo con la tarjeta de video' % e)

    def fin_juego(self):
        """Terminó el juego: vuelve a la GPU y suelta el modelo de CPU (memoria)."""
        if self.usando_cpu:
            self.log('Whisper: terminó el juego; vuelvo a entender con la tarjeta de video')
        self.usando_cpu, self.lentas = False, 0
        with self._lock:
            self.cpu, self.cpu_nombre = None, ''

    def pasar_a_cpu(self, motivo):
        if not self.usando_cpu:
            self.usando_cpu = True
            _, juego = self.jugando()
            self.log('Whisper: %s jugando %s; paso a entender con el procesador (%s) hasta que termine el juego'
                     % (motivo, juego or 'un juego', self.cfg.get('juego_whisper_cpu_modelo', 'base')))


def _consumir(resultado):
    """faster-whisper devuelve los segmentos como generador (se calculan al recorrerlos): se recorren aquí."""
    segs, info = resultado
    return list(segs), info


class WhisperConmutable:
    """Se usa igual que un WhisperModel (.transcribe). Fuera del juego = el de la GPU tal cual."""

    def __init__(self, gpu, estado):
        self.gpu = gpu
        self.estado = estado

    def __getattr__(self, nombre):            # cualquier otra cosa del modelo, la del de la GPU
        if nombre in ('gpu', 'estado'):
            raise AttributeError(nombre)
        return getattr(self.gpu, nombre)

    def transcribe(self, audio, **kw):
        e = self.estado
        activo, _ = e.jugando()
        modo = e.modo()
        if not activo or modo == 'no':
            if e.usando_cpu or e.cpu is not None:
                e.fin_juego()                   # el juego terminó (por si _revisar_modo_juego no avisó)
            r = self._por_trabada(audio, kw)    # 21-11: tarjeta trabada (fuera del juego) = Whisper de reserva
            if r is not None:
                return r
            return self.gpu.transcribe(audio, **kw)
        if e.gpu_ocupada == 0 and not e.usando_cpu:
            r = self._por_trabada(audio, kw)    # 21-11: también jugando, si el detector ya vio la tarjeta trabada
            if r is not None:
                return r
        if modo == 'siempre':
            e.pasar_a_cpu('modo "siempre"')
        if e.usando_cpu:
            return self._en_cpu(audio, kw)
        if e.gpu_ocupada:                      # una frase anterior sigue pegada en la GPU: no hacer fila
            self._lenta('la tarjeta de video sigue ocupada con una frase anterior')
            return self._en_cpu(audio, kw)
        return self._carrera(audio, kw)

    def _por_trabada(self, audio, kw):
        """21-11 ("_antes_pegada", gpu_trabada.py): si Claudia dice que la tarjeta de video está trabada y el modelo
 de reserva del procesador YA está cargado, entiende con él en este mismo hilo (sin crear hilos: con la
 tarjeta trabada Windows no deja). None = seguir como siempre."""
        e = self.estado
        trabada, reserva = getattr(e, 'trabada', None), getattr(e, 'reserva', None)
        if trabada is None or reserva is None:
            return None
        try:
            if not trabada():
                e.avisada_trabada = False
                return None
            m = reserva()
        except Exception:
            return None
        if m is None:
            return None
        if not getattr(e, 'avisada_trabada', False):
            e.avisada_trabada = True
            e.log('Whisper: la tarjeta de video está trabada; entiendo lo que dices con el procesador')
        t0 = time.time()
        if 'temperature' not in kw:
            kw = dict(kw, temperature=0.0)
        r = _consumir(m.transcribe(audio, **kw))
        e.ultimo = {'donde': 'reserva', 'segundos': time.time() - t0}
        return r

    def _en_cpu(self, audio, kw):
        t0 = time.time()
        try:
            m = self.estado.modelo_cpu()
        except Exception as ex:
            self.estado.log('No pude cargar Whisper en el procesador (%s); uso la tarjeta de video' % ex)
            self.estado.usando_cpu = False
            self.estado.cfg['juego_whisper_cpu'] = 'no'          # solo en memoria: no insistir en este juego
            return self.gpu.transcribe(audio, **kw)
        if self.estado.cfg.get('juego_whisper_cpu_sin_reintentos', True) and 'temperature' not in kw:
            # revisión 30-10: con LoL abierto una frase tardó 30 s en la CPU (14:32 del 29-10): faster-whisper
            # reintenta hasta 6 veces con otras "temperaturas" si duda. En la CPU jugando, una sola pasada.
            kw = dict(kw, temperature=0.0)
        r = _consumir(m.transcribe(audio, **kw))
        self.estado.ultimo = {'donde': 'cpu', 'segundos': time.time() - t0}
        return r

    def _lenta(self, motivo):
        e = self.estado
        e.lentas += 1
        if e.lentas >= e.lentas_max():
            e.pasar_a_cpu('%s (%d veces seguidas)' % (motivo, e.lentas))

    def _carrera(self, audio, kw):
        """GPU en un hilo; si no termina en el umbral, esta frase va por la CPU y la GPU se bota al terminar."""
        e = self.estado
        listo = threading.Event()
        caja = {}
        candado = threading.Lock()

        def correr():
            try:
                caja['r'] = _consumir(self.gpu.transcribe(audio, **kw))
            except BaseException as ex:      # noqa: B902 (se re-lanza en el hilo que espera)
                caja['error'] = ex
            finally:
                with candado:
                    caja['fin'] = True
                    abandonada = caja.get('abandonada')
                if abandonada:
                    with e._lock_cuenta:
                        e.gpu_ocupada = max(0, e.gpu_ocupada - 1)
                    e.log('Whisper: la tarjeta de video terminó la frase abandonada en %.1f s'
                          % (time.time() - t0))
                listo.set()

        t0 = time.time()
        threading.Thread(target=correr, daemon=True, name='whisper_gpu').start()
        umbral = e.umbral()
        listo.wait(umbral)
        with candado:
            fin = caja.get('fin', False)
            if not fin:
                caja['abandonada'] = True
        if fin:
            listo.wait()
            if 'error' in caja:
                raise caja['error']
            e.lentas = 0
            e.ultimo = {'donde': 'gpu', 'segundos': time.time() - t0}
            return caja['r']
        with e._lock_cuenta:
            e.gpu_ocupada += 1
        e.log('Whisper: la tarjeta de video lleva más de %.0f s con una frase; la entiendo con el procesador'
              % umbral)
        self._lenta('la tarjeta de video tardó más de %.0f s' % umbral)
        return self._en_cpu(audio, kw)
