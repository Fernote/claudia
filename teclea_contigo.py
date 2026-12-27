"""Teclea contigo, estilo BongoCat (12-11, idea 67 de informes\\pendientes_ideas_20261112.md). OPCIÓN APAGADA por
defecto (config "teclea_contigo": false; casilla en la ventana "Configuración de Claude" -> Claude y avatar).

Mientras escribes, la chibi (avatar3d\\actividades.js) se pone detrás de su tecladito y teclea contigo
(teclea_1/teclea_2; teclea_rapido si escribes rápido; raton si usas el mouse; descansa_teclado al parar).

PRIVACIDAD: esto NO es un keylogger. No hay ganchos (hooks) de teclado ni de mouse. Cada ~60 ms se mira solo:
 - GetLastInputInfo: la HORA del último uso de teclado o mouse (no dice qué tecla ni qué se hizo),
 - GetCursorPos: dónde está el puntero (para saber si lo que pasó fue mover el mouse),
 - GetAsyncKeyState SOLO de los 3 botones del mouse (izquierdo, derecho, medio): nunca de las teclas.
Nada se guarda ni se anota. Jugando (antitrampas) o transmitiendo no mira NADA (el hilo solo duerme).

estado(): '' | 'teclea' | 'rapido' | 'raton' | 'descansa' (lo publica claudia.py en estado_vivo "teclado").
"""
import collections
import threading
import time

DEFECTOS = {
    'teclea_contigo': False,
    'teclea_contigo_rapido': 7.0,      # cambios de entrada por segundo para "escribe rápido"
    'teclea_contigo_salir_s': 25,      # sin escribir ni mover el mouse tanto rato: deja el teclado
}
CADA = 0.06                            # cada cuánto mira (s)
VENTANA = 1.5                          # segundos para medir el ritmo


def conf(cfg, k):
    v = (cfg or {}).get(k, DEFECTOS[k])
    return DEFECTOS[k] if v is None else v


def _win():
    import ctypes
    from ctypes import wintypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]

    u32 = ctypes.windll.user32
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    pt = wintypes.POINT()

    def leer():
        """(hora del último input (ms del sistema), (x, y) del puntero, algún botón del mouse apretado)."""
        t = li.dwTime if u32.GetLastInputInfo(ctypes.byref(li)) else 0
        pos = (pt.x, pt.y) if u32.GetCursorPos(ctypes.byref(pt)) else None
        boton = any(u32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x01, 0x02, 0x04))   # solo botones del mouse
        return int(t), pos, bool(boton)
    return leer


class Teclado:
    """Lleva la cuenta de "hubo actividad" (sin saber qué). alimentar() se puede llamar a mano en las pruebas."""

    def __init__(self, cfg=lambda: {}, bloqueado=lambda: False, leer=None, reloj=time.monotonic, log=print):
        self.cfg = cfg
        self.bloqueado = bloqueado     # () -> True jugando o transmitiendo (no mira nada)
        self.leer = leer
        self.reloj = reloj
        self.log = log
        self.teclas = collections.deque()     # horas (reloj) de cambios que NO fueron el mouse
        self.t_tecla = None
        self.t_raton = None
        self.ant = None                        # (dwTime, pos) de la vuelta anterior
        self.parar = False
        self.hilo = None

    def encendido(self):
        try:
            return bool(conf(self.cfg(), 'teclea_contigo')) and not self.bloqueado()
        except Exception:
            return False

    def olvidar(self):
        self.teclas.clear()
        self.t_tecla = self.t_raton = None
        self.ant = None

    def alimentar(self, dw, pos, boton, ahora=None):
        """Una lectura: dw = hora del último input; pos = puntero; boton = algún botón del mouse apretado."""
        ahora = self.reloj() if ahora is None else ahora
        ant, self.ant = self.ant, (dw, pos)
        if ant is None:
            return
        if dw == ant[0]:
            if boton:
                self.t_raton = ahora
            return
        if boton or (pos is not None and ant[1] is not None and pos != ant[1]):
            self.t_raton = ahora              # el puntero se movió o hay un botón apretado: fue el mouse
        else:
            self.t_tecla = ahora              # cambió la hora del último input sin mover el mouse: teclado (o rueda)
            self.teclas.append(ahora)
        while self.teclas and ahora - self.teclas[0] > VENTANA:
            self.teclas.popleft()

    def estado(self, ahora=None):
        if not self.encendido():
            return ''
        ahora = self.reloj() if ahora is None else ahora
        while self.teclas and ahora - self.teclas[0] > VENTANA:
            self.teclas.popleft()
        tt, tr = self.t_tecla, self.t_raton
        if tt is not None and ahora - tt < 0.7 and (tr is None or tt >= tr - 0.2):
            ritmo = len(self.teclas) / VENTANA
            return 'rapido' if ritmo >= float(conf(self.cfg(), 'teclea_contigo_rapido')) else 'teclea'
        if tr is not None and ahora - tr < 0.9:
            return 'raton'
        ult = max(x for x in (tt, tr, -1e9) if x is not None)
        if ahora - ult < float(conf(self.cfg(), 'teclea_contigo_salir_s')):
            return 'descansa'
        return ''

    # --- hilo
    def iniciar(self):
        if self.hilo is not None:
            return
        self.hilo = threading.Thread(target=self._bucle, name='teclea_contigo', daemon=True)
        self.hilo.start()

    def _bucle(self):
        leer = self.leer
        while not self.parar:
            if not self.encendido():
                self.olvidar()                  # apagada, jugando o transmitiendo: no mira nada
                time.sleep(1.0)
                continue
            try:
                if leer is None:
                    leer = _win()
                self.alimentar(*leer())
            except Exception as e:
                self.log('Teclea contigo: no pude mirar la actividad (%s)' % e)
                time.sleep(5)
            time.sleep(CADA)


TECLADO = None             # Teclado de Claudia (lo crea claudia.py solo si hace falta)
