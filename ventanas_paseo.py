"""Claude camina por la 2.ª pantalla y se sienta en las ventanas (12-11, idea 13 de
informes\\ideas_github_asistentes_20261112.md, estilo Shimeji; docs\\HISTORIAL_TECNICO.md "Claude pasea por las ventanas").

Este módulo SOLO LEE la posición y el tamaño de las ventanas abiertas (EnumWindows + DwmGetWindowAttribute): nunca
las mueve, nunca les manda mensajes, nunca toca el teclado ni el mouse. Un hilo de Claudia escribe cada ~0,7 s
tmp\\ventanas_paseo.json con las ventanas que están en una pantalla que NO es la principal:

 {"t": 1731400000.0, "cada_min": 15, "ventanas": [{"id": hwnd, "x", "y", "w", "h", "s0", "s1"}, ...],
 "completa": false} (todo en píxeles físicos; main.js los pasa a los de Electron con screenToDipRect)
 {"t": ..., "pausa": "jugando"} (apagado, jugando, transmitiendo, concentración o modo espera: no lee nada)

s0..s1 = el tramo del borde de arriba que se ve (sin otras ventanas encima). "completa" = hay una ventana a pantalla
completa en la 2.ª pantalla (video, juego): la chibi no sale de paseo. Solo se reescribe si cambió algo (y cada 5 s
para que se sepa que sigue vivo). Config: "ventanas_paseo" (true), "ventanas_paseo_cada_min" (15).
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import threading
import time

import archivo_seguro

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
try:
    dwmapi = ctypes.windll.dwmapi
except Exception:                       # pragma: no cover
    dwmapi = None

GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
WS_EX_TRANSPARENT = 0x20                # capas que dejan pasar el mouse (overlays de NVIDIA, Claude...): no tapan
DWMWA_EXTENDED_FRAME_BOUNDS = 9         # el rectángulo que se VE (sin bordes invisibles), en píxeles físicos
DWMWA_CLOAKED = 14
MONITORINFOF_PRIMARY = 1
MONITOR_DEFAULTTONEAREST = 2

PROPIOS = {'electron.exe', 'python.exe', 'pythonw.exe'}          # Claude, la burbuja y las ventanas de Claudia
CLASES_FUERA = {'Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'}
MIN_ANCHO, MIN_ALTO = 220, 120          # ventanas más chicas no sirven para sentarse (físicos)
MIN_TRAMO = 160                          # tramo visible mínimo del borde de arriba (físicos)
PERIODO_S = 0.7
LATIDO_S = 5.0
ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tmp', 'ventanas_paseo.json')


class _MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]


def _marco(hwnd):
    """(izq, arriba, der, abajo) de lo que se ve de la ventana, en píxeles físicos."""
    r = w.RECT()
    if dwmapi is not None:
        try:
            if dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(r), ctypes.sizeof(r)) == 0:
                return r.left, r.top, r.right, r.bottom
        except Exception:
            pass
    if user32.GetWindowRect(hwnd, ctypes.byref(r)):
        return r.left, r.top, r.right, r.bottom
    return None


def _oculta(hwnd):
    if dwmapi is None:
        return False
    v = ctypes.c_int(0)
    try:
        dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        return False
    return bool(v.value)


def _exe(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION (solo leer)
    if not h:
        return '', pid.value
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = w.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.lower(), pid.value
    finally:
        kernel32.CloseHandle(h)
    return '', pid.value


def _monitor(hwnd, cache):
    """(es_principal, (izq, arriba, der, abajo) del monitor) de la pantalla donde está la ventana."""
    hm = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
    if hm in cache:
        return cache[hm]
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(mi)
    res = (True, None)
    if user32.GetMonitorInfoW(hm, ctypes.byref(mi)):
        m = mi.rcMonitor
        res = (bool(mi.dwFlags & MONITORINFOF_PRIMARY), (m.left, m.top, m.right, m.bottom))
    cache[hm] = res
    return res


def tramo_visible(x0, x1, y, encima):
    """El tramo más largo de [x0, x1] a la altura y que no tapa ninguna ventana de `encima` [(l, t, r, b)]."""
    libres = [(x0, x1)]
    for (l, t, r, b) in encima:
        if not (t <= y < b) or r <= x0 or l >= x1:
            continue
        nuevos = []
        for (a, c) in libres:
            if r <= a or l >= c:
                nuevos.append((a, c))
                continue
            if l > a:
                nuevos.append((a, l))
            if r < c:
                nuevos.append((r, c))
        libres = nuevos
        if not libres:
            return None
    mejor = max(libres, key=lambda s: s[1] - s[0])
    return mejor if mejor[1] - mejor[0] > 0 else None


def elegir(ventanas_z):
    """De una lista en orden Z (la de más arriba primero) de dicts {id, l, t, r, b, principal, monitor, propia,
 tapa, candidata}, arma la lista para la chibi y si hay alguna a pantalla completa. Separado para probarlo sin
 ventanas reales."""
    encima, lista, completa = [], [], False
    for v in ventanas_z:
        l, t, r, b = v['l'], v['t'], v['r'], v['b']
        if v.get('candidata') and not v.get('principal'):
            m = v.get('monitor')
            if m and l <= m[0] + 2 and t <= m[1] + 2 and r >= m[2] - 2 and b >= m[3] - 2:
                completa = True              # video, juego o algo a pantalla completa en la 2.ª: no sale
            elif r - l >= MIN_ANCHO and b - t >= MIN_ALTO:
                s = tramo_visible(l, r, t + 2, encima)
                if s and s[1] - s[0] >= MIN_TRAMO:
                    lista.append({'id': int(v['id']), 'x': l, 'y': t, 'w': r - l, 'h': b - t, 's0': s[0], 's1': s[1]})
        if v.get('tapa'):
            encima.append((l, t, r, b))
    return lista, completa


def leer_ventanas():
    """[(dict)] de las ventanas de Windows en orden Z (solo lectura). Las de la pantalla principal se marcan
 'principal' y nunca se ofrecen a la chibi (pero sí cuentan como "tapan" si cruzan a la otra)."""
    propio = os.getpid()
    res, cache = [], {}

    @ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or _oculta(hwnd):
                return True
            clase = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(hwnd, clase, 256)
            if clase.value in CLASES_FUERA:
                return True
            m = _marco(hwnd)
            if not m or m[2] - m[0] < 8 or m[3] - m[1] < 8:
                return True
            ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if ex & WS_EX_TRANSPARENT:
                return True
            exe, pid = _exe(hwnd)
            propia = pid == propio or os.path.basename(exe) in PROPIOS or '\\avatar3d\\' in exe
            if propia:
                return True                  # Claude, su globo, la burbuja: ni se ofrecen ni tapan
            principal, mon = _monitor(hwnd, cache)
            herramienta = bool(ex & WS_EX_TOOLWINDOW)
            candidata = (not herramienta and not user32.GetWindow(hwnd, 4)          # 4 = GW_OWNER: sin diálogos
                         and user32.GetWindowTextLengthW(hwnd) > 0)
            res.append({'id': int(hwnd or 0), 'l': m[0], 't': m[1], 'r': m[2], 'b': m[3], 'principal': principal,
                        'monitor': mon, 'candidata': candidata, 'tapa': not herramienta})
        except Exception:
            pass
        return True
    user32.EnumWindows(cada, 0)
    return res


def _escribir(archivo, datos):
    # 19-11 (_antes_optimizacion7): Windows niega el reemplazo si el avatar (main.js) está leyendo el archivo justo
    # en ese instante ("Acceso denegado", 76 veces en el registro): se reintenta 4 veces con 50 ms entre medio.
    # 26-11 (_antes_errores): seguía fallando (72 veces en 5 días, rachas de 4 min): el antivirus/indexador revisa el
    # .tmp recién escrito y lo tiene abierto más de 200 ms. Ahora espera más entre intentos (~1,5 s en total) y, si
    # igual no se puede, escribe directo en el archivo (main.js tolera un archivo a medio escribir: leerJson -> null
    # por 1 s) y no deja el .tmp tirado.
    # 26-11 (_antes_archivo_seguro): esa misma lógica vive ahora en archivo_seguro.py (un solo lugar para todos).
    archivo_seguro.escribir_json(archivo, datos)


def cada_min(cfg):
    try:
        return max(2.0, min(240.0, float(cfg.get('ventanas_paseo_cada_min', 15))))
    except Exception:
        return 15.0


def motivo_pausa(cfg, jugando=False, transmitiendo=False, concentrado=False, espera=False):
    """'' = puede pasear; si no, por qué no (lo que va en "pausa")."""
    if not cfg.get('ventanas_paseo', True):
        return 'apagado'
    if jugando:
        return 'jugando'
    if transmitiendo:
        return 'transmitiendo'
    if concentrado:
        return 'concentracion'
    if espera:
        return 'espera'
    return ''


class Vigia:
    """Hilo que escribe tmp\\ventanas_paseo.json. `motivo()` -> '' o el motivo de pausa; `cfg()` -> config."""

    def __init__(self, motivo, cfg, log=None, archivo=ARCHIVO, leer=leer_ventanas):
        self.motivo, self.cfg, self.log, self.archivo, self.leer = motivo, cfg, log, archivo, leer
        self.ultimo, self.ultimo_t, self.parar = None, 0.0, False
        self.motivo_ant = None

    def paso(self, ahora=None):
        ahora = time.time() if ahora is None else ahora
        try:
            mot = self.motivo() or ''
        except Exception:
            mot = 'error'
        if mot:
            datos = {'pausa': mot}
        else:
            lista, completa = elegir(self.leer())
            datos = {'cada_min': cada_min(self.cfg()), 'ventanas': lista}
            if completa:
                datos['completa'] = True
        if mot != self.motivo_ant:
            self.motivo_ant = mot
            if self.log:
                self.log('Ventanas de paseo: ' + ('en pausa (%s)' % mot if mot else 'leyendo las ventanas de la 2.ª pantalla'), 'g')
        if datos != self.ultimo or ahora - self.ultimo_t >= LATIDO_S:
            self.ultimo, self.ultimo_t = datos, ahora
            _escribir(self.archivo, dict(datos, t=round(ahora, 2)))
            return True
        return False

    def correr(self):
        try:      # este hilo en "por monitor": las medidas siempre en píxeles físicos (Windows 10 1607+)
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            pass
        errores = 0
        while not self.parar:
            try:
                self.paso()
                errores = 0
            except Exception as e:
                errores += 1
                if self.log and errores in (1, 50):
                    self.log('Ventanas de paseo: error (%s)' % str(e)[:80], 'a')
            pausa = bool(self.ultimo and self.ultimo.get('pausa'))
            time.sleep(2.0 if pausa else PERIODO_S)


def iniciar(motivo, cfg, log=None):
    v = Vigia(motivo, cfg, log)
    threading.Thread(target=v.correr, name='ventanas_paseo', daemon=True).start()
    return v
