"""Tarjeta de video trabada = Claude pegada (21-11, respaldos _antes_pegada_20261121).

QUÉ PASABA (volcados de claudia-errores.log del 20-11 13:52 y del 21-11 12:23): una pasada de Whisper en la tarjeta
de video (faster_whisper `encode`) quedó trabada en el controlador 54-195 s. Mientras tanto Windows NO dejaba crear
NINGÚN hilo nuevo en el proceso de Claudia: había 3 hilos "<no Python frame>" (creados pero sin arrancar) y 4 hilos
parados en `threading.Thread.start()` (el bucle principal en interprete.calentar_en_hilo, subprocess.run de
nvidia-smi y de salud_pc, silencio_reuniones). El bucle principal quedaba parado: no respondía a "Claude", ni al clic
"escuchar", ni a lo escrito ("modo escritorio" escrito 2 veces sin respuesta). El tope del detector del 13-11
(deteccion_tope_s) abandonaba la pasada, pero lo siguiente necesitaba hilos nuevos y también se trababa.

QUÉ HACE ESTE MÓDULO (todo con hilos creados ANTES, cuando la tarjeta estaba bien):
 - VigilanteHilos: cada 2 s lanza una "sonda" (_thread.start_new_thread, que no espera); si no arranca en
 `hilos_trabados_s` (3 s), Windows no está dejando crear hilos -> lo anota en claudia.log y avisa a quien
 pregunte (`trabados()`); al volver, anota cuánto duró.
 - Reserva de hilos (`lanzar`): 4 hilos fijos para lo que el bucle principal lanzaba "y seguía" (calentar el
 intérprete, encender la voz, la memoria por significado): así el bucle no se queda esperando un hilo nuevo.
 - Trabajador fijo (`TrabajadorFijo`): un hilo fijo para las pasadas del detector de "Claude" (antes uno nuevo por
 pasada).
 - Whisper de reserva en el procesador (`cargar_reserva` / `modelo_reserva`): modelo chico ("base", int8, 2 hilos)
 cargado y calentado al arrancar; mientras la tarjeta está trabada, el detector y la frase se entienden con él.
Config: "gpu_trabada_reserva_cpu" (true), "gpu_trabada_modelo" ("base"), "gpu_trabada_hilos" (2),
"hilos_trabados_s" (3).
"""
import _thread
import queue
import threading
import time


class VigilanteHilos:
    """¿Windows deja crear hilos nuevos? Se llama tick() cada ~1 s desde un hilo que YA existe (sin crear hilos)."""

    def __init__(self, umbral_s=3.0, cada_s=2.0, log=None, reloj=time.time, lanzar=None):
        self.umbral_s = float(umbral_s)
        self.cada_s = float(cada_s)
        self._log = log or (lambda *a, **k: None)
        self._reloj = reloj
        self._lanzar = lanzar or _thread.start_new_thread
        self._t_sonda = 0.0                  # cuándo se lanzó la sonda pendiente (0 = ninguna pendiente)
        self._sonda_ok = True
        self._ultima = -1e9                  # cuándo se lanzó la última sonda
        self.desde = 0.0                     # desde cuándo están trabados (0 = no)
        self.veces = 0                       # cuántas veces se trabaron (para el registro y las pruebas)
        self.al_trabar = []                  # funciones() que se llaman al trabarse / al volver (sin crear hilos)
        self.al_volver = []

    def _sonda(self, n):
        if n == self._n:
            self._sonda_ok = True

    _n = 0

    def tick(self):
        ahora = self._reloj()
        if not self._sonda_ok and self._t_sonda:
            espera = ahora - self._t_sonda
            if espera > self.umbral_s and not self.desde:
                self.desde = self._t_sonda
                self.veces += 1
                self.log('Hilos: Windows no deja crear hilos nuevos hace %.0f s (la tarjeta de video está trabada); '
                         'Claude sigue escuchando con el procesador' % espera)
                for f in self.al_trabar:
                    try:
                        f()
                    except Exception:
                        pass
            return
        if self.desde:
            duro = ahora - self.desde
            self.desde = 0.0
            self.log('Hilos: volvieron a arrancar tras %.0f s; todo normal' % duro, 'g')
            for f in self.al_volver:
                try:
                    f()
                except Exception:
                    pass
        if ahora - self._ultima < self.cada_s:
            return
        self._ultima = self._t_sonda = ahora
        self._sonda_ok = False
        VigilanteHilos._n += 1
        n = self._n = VigilanteHilos._n
        try:
            self._lanzar(self._sonda, (n,))
        except Exception:                    # sin memoria para hilos, etc.: se reintenta en la próxima vuelta
            self._sonda_ok, self._t_sonda = True, 0.0

    def trabados(self):
        return bool(self.desde)

    def segundos(self):
        return (self._reloj() - self.desde) if self.desde else 0.0

    def log(self, texto, color='a'):
        try:
            self._log(texto, color)
        except Exception:
            pass


class Reserva:
    """N hilos fijos (creados al arrancar) que hacen tareas "lanza y sigue" del bucle principal."""

    def __init__(self, n=4, nombre='reserva'):
        self.q = queue.Queue()
        self.hilos = []
        for i in range(max(1, int(n))):
            h = threading.Thread(target=self._bucle, daemon=True, name='%s_%d' % (nombre, i + 1))
            h.start()
            self.hilos.append(h)

    def _bucle(self):
        while True:
            fn, a, k = self.q.get()
            try:
                fn(*a, **k)
            except Exception:
                pass

    def lanzar(self, fn, *a, **k):
        self.q.put((fn, a, k))
        return True


class TrabajadorFijo:
    """Un hilo fijo que corre funciones en orden (las pasadas del detector). enviar() nunca crea hilos."""

    def __init__(self, nombre='detector_whisper'):
        self.q = queue.Queue()
        self.ocupado = False
        self.hilo = threading.Thread(target=self._bucle, daemon=True, name=nombre)
        self.hilo.start()

    def _bucle(self):
        while True:
            fn = self.q.get()
            self.ocupado = True
            try:
                fn()
            except BaseException:            # noqa: B902 (fn guarda su propio error)
                pass
            finally:
                self.ocupado = False

    def enviar(self, fn):
        self.q.put(fn)


# ---------------------------------------------------------------- lo que usa claudia.py
VIGILANTE = None          # VigilanteHilos
_RESERVA = None           # Reserva
_TRABAJADOR = None        # TrabajadorFijo
_TRABAJADOR_RESERVA = None  # 26-11 (_antes_atrasos): TrabajadorFijo del Whisper de reserva (carrera con la tarjeta)
_MODELO = {'m': None, 'nombre': '', 'cargando': False}


def iniciar(cfg=None, log=None):
    """Al arrancar Claudia (con la tarjeta bien): crea los hilos fijos y el vigilante. Se puede llamar 2 veces."""
    global VIGILANTE, _RESERVA, _TRABAJADOR, _TRABAJADOR_RESERVA
    cfg = cfg or {}
    if _RESERVA is None:
        _RESERVA = Reserva(int(cfg.get('gpu_trabada_reserva_hilos', 4) or 4))
    if _TRABAJADOR is None:
        _TRABAJADOR = TrabajadorFijo()
    if _TRABAJADOR_RESERVA is None:
        _TRABAJADOR_RESERVA = TrabajadorFijo('whisper_reserva_fijo')
    if VIGILANTE is None:
        VIGILANTE = VigilanteHilos(float(cfg.get('hilos_trabados_s', 3) or 3), log=log)
    return VIGILANTE


def lanzar(fn, *a, **k):
    """Como threading.Thread(target=fn).start() pero con un hilo de la reserva (no espera a Windows)."""
    if _RESERVA is not None:
        return _RESERVA.lanzar(fn, *a, **k)
    threading.Thread(target=fn, args=a, kwargs=k, daemon=True).start()
    return True


def enviar_detector(fn):
    """Corre fn en el hilo fijo del detector (o en uno nuevo si no se inició, como antes)."""
    if _TRABAJADOR is not None:
        _TRABAJADOR.enviar(fn)
    else:
        threading.Thread(target=fn, daemon=True, name='detector_whisper').start()


def enviar_reserva(fn):
    """26-11 (_antes_atrasos): corre fn en el hilo fijo del Whisper de reserva. False si no se inició o si ese hilo
 sigue ocupado con una frase anterior (entonces el detector la corre él mismo, como antes). Nunca crea hilos."""
    t = _TRABAJADOR_RESERVA
    if t is None or t.ocupado or not t.q.empty():
        return False
    t.enviar(fn)
    return True


def trabados():
    return VIGILANTE is not None and VIGILANTE.trabados()


def cargar_reserva(cfg, base_modelos=None, log=None, cargar=None):
    """Carga y calienta el Whisper de reserva en el procesador (se llama en un hilo al arrancar). `cargar` = para
 las pruebas: función(nombre, hilos) -> modelo falso."""
    if not cfg.get('gpu_trabada_reserva_cpu', True) or _MODELO['m'] is not None or _MODELO['cargando']:
        return _MODELO['m']
    _MODELO['cargando'] = True
    nombre = str(cfg.get('gpu_trabada_modelo') or cfg.get('juego_whisper_cpu_modelo') or 'base')
    hilos = int(cfg.get('gpu_trabada_hilos') or cfg.get('juego_whisper_cpu_hilos') or 2)
    t0 = time.time()
    try:
        if cargar is not None:
            m = cargar(nombre, hilos)
        else:
            from faster_whisper import WhisperModel
            import numpy as np
            m = WhisperModel(nombre, device='cpu', compute_type='int8', cpu_threads=hilos,
                             download_root=base_modelos)
            list(m.transcribe(np.zeros(16000, dtype=np.float32), language='es')[0])    # calentar (hilos listos)
        _MODELO['m'], _MODELO['nombre'] = m, nombre
        if log:
            log('Whisper de reserva en el procesador listo (%s, %d hilos, %.1f s): si la tarjeta de video se traba, '
                'Claude sigue oyendo' % (nombre, hilos, time.time() - t0), 'g')
    except Exception as e:
        if log:
            log('Whisper de reserva: no pude cargarlo (%s)' % str(e)[:120], 'a')
    finally:
        _MODELO['cargando'] = False
    return _MODELO['m']


def modelo_reserva():
    """El modelo de reserva YA cargado, o None (nunca lo carga: cargarlo con la tarjeta trabada se trabaría)."""
    return _MODELO['m']


def nombre_reserva():
    return _MODELO['nombre'] if _MODELO['m'] is not None else ''
