"""Avatar de Hatsune Claude para el asistente Claudia/Claude.

Ventana chica, sin bordes, con fondo transparente de verdad (UpdateLayeredWindow con alfa por pixel),
siempre encima y arrastrable. Dibuja el modelo Live2D oficial de muestra "Hatsune Claude" (Live2D Inc.,
ilustración de Crypton Future Media) con live2d-py (Cubism SDK Native) en un contexto OpenGL oculto.

Estado: lee la carpeta del proyecto\\tmp\\estado_vivo.json ({"fase": ..., "nivel": 0..1, "t": epoch}); si no existe o
está viejo, mueve la boca con el sonido que sale del proceso de Claudia (pycaw, medidor de pico).

Uso: pythonw avatar.py (un solo avatar a la vez; si ya hay uno abierto, lo vuelve a mostrar)
"""
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import random
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'avatar')
MODELO = os.path.join(CARPETA, 'claude', 'miku_sample_t04.model3.json')
AJUSTES = os.path.join(CARPETA, 'avatar.json')
BANDERA_MOSTRAR = os.path.join(CARPETA, 'mostrar.flag')
ESTADO_VIVO = os.path.join(BASE, 'tmp', 'estado_vivo.json')
CONFIG_CLAUDIA = os.path.join(BASE, 'config.json')
ESTADO_CLAUDIA = os.path.join(BASE, 'estado.json')     # de ahí se lee la personalidad (tsundere)
REGISTRO = os.path.join(CARPETA, 'avatar.log')
ORDEN = os.path.join(CARPETA, 'orden.json')        # pruebas: {"accion": "simular_arrastre", "frase": true}
FRASES = os.path.join(CARPETA, 'frases')           # wav cortos con la voz de Claude (se dicen al zarandearla)
VEL_FRASE = 1800             # px/s (a 96 ppp): arrastre más rápido que esto = dice una frase
PAUSA_FRASE = 12.0           # s entre frases
VEL_CAMINAR = 24             # px/s (a 96 ppp) al pasear: lento
PASOS_POR_S = 1.8            # ritmo de la caminata
ALTURA_CADERA = 0.40         # sentada: fracción del alto que queda bajo el borde de la pantalla

TAMANOS = {'chico': (110, 200), 'mediano': (150, 272), 'grande': (210, 380)}   # a 96 ppp (escala 100 %)
ESTADO_VIEJO = 10.0          # s: Claudia reescribe el archivo cada 2 s en reposo; más viejo = no está corriendo
FPS_ACTIVO, FPS_REPOSO = 30, 20
SUPERMUESTREO = 2            # se dibuja al doble y se reduce: bordes suaves

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32


def log(*a):
    try:
        with open(REGISTRO, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + ' '.join(str(x) for x in a) + '\n')
    except Exception:
        pass


# ---------------------------------------------------------------- un solo avatar
def tomar_instancia():
    kernel32.CreateMutexW.restype = wt.HANDLE
    h = kernel32.CreateMutexW(None, False, 'Local\\ClaudiaAvatarMiku')
    if kernel32.GetLastError() == 183:          # ERROR_ALREADY_EXISTS: avisar al que ya está para que se muestre
        try:
            open(BANDERA_MOSTRAR, 'w').close()
        except Exception:
            pass
        return None
    return h


# ---------------------------------------------------------------- Win32: ventana en capas
class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [('BlendOp', ctypes.c_ubyte), ('BlendFlags', ctypes.c_ubyte),
                ('SourceConstantAlpha', ctypes.c_ubyte), ('AlphaFormat', ctypes.c_ubyte)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG), ('biPlanes', wt.WORD),
                ('biBitCount', wt.WORD), ('biCompression', wt.DWORD), ('biSizeImage', wt.DWORD),
                ('biXPelsPerMeter', wt.LONG), ('biYPelsPerMeter', wt.LONG), ('biClrUsed', wt.DWORD),
                ('biClrImportant', wt.DWORD)]


class SIZE(ctypes.Structure):
    _fields_ = [('cx', wt.LONG), ('cy', wt.LONG)]


class RECT(ctypes.Structure):
    _fields_ = [('l', wt.LONG), ('t', wt.LONG), ('r', wt.LONG), ('b', wt.LONG)]


gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p), wt.HANDLE, wt.DWORD]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wt.HDC]
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.UpdateLayeredWindow.argtypes = [wt.HWND, wt.HDC, ctypes.c_void_p, ctypes.POINTER(SIZE), wt.HDC,
                                       ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(BLENDFUNCTION), wt.DWORD]
user32.GetWindowLongW.restype = ctypes.c_long
user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_long]
class MONITORINFO(ctypes.Structure):
    _fields_ = [('cbSize', wt.DWORD), ('rcMonitor', RECT), ('rcWork', RECT), ('dwFlags', wt.DWORD)]


user32.MonitorFromWindow.restype = wt.HANDLE
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]
user32.MonitorFromPoint.restype = wt.HANDLE
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]


class Lienzo:
    """Mapa de bits BGRA de abajo hacia arriba (igual que glReadPixels) para UpdateLayeredWindow."""

    def __init__(self, w, h):
        import numpy as np
        self.w, self.h = w, h
        bih = BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, h, 1, 32   # alto positivo = de abajo arriba
        self.bits = ctypes.c_void_p()
        self.hdc = gdi32.CreateCompatibleDC(None)
        self.hbmp = gdi32.CreateDIBSection(self.hdc, ctypes.byref(bih), 0, ctypes.byref(self.bits), None, 0)
        self.viejo = gdi32.SelectObject(self.hdc, self.hbmp)
        self.pixeles = np.ctypeslib.as_array(ctypes.cast(self.bits, ctypes.POINTER(ctypes.c_ubyte)), shape=(h, w, 4))

    def liberar(self):
        gdi32.SelectObject(self.hdc, self.viejo)
        gdi32.DeleteObject(self.hbmp)
        gdi32.DeleteDC(self.hdc)


# ---------------------------------------------------------------- audio de Claudia
class Medidor:
    """Pico del sonido que sale de los procesos python de Claudia (pygame). El maestro solo si se pide."""

    def __init__(self):
        self.ok = False
        self.sesiones, self.revisado, self.maestro = [], 0.0, None
        self.sesiones_musica = []
        try:
            from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
            from comtypes import CLSCTX_ALL
            self.AU, self.IMI, self.CLSCTX_ALL = AudioUtilities, IAudioMeterInformation, CLSCTX_ALL
            self.ok = True
        except Exception as e:
            log('sin pycaw', e)

    def _refrescar(self):
        self.revisado = time.time()
        propio = os.getpid()
        nuevas, musica = [], []
        try:
            for s in self.AU.GetAllSessions():
                p = s.Process
                if p is None or s.ProcessId == propio:
                    continue
                n = p.name().lower()
                if n in ('python.exe', 'pythonw.exe'):
                    nuevas.append(s._ctl.QueryInterface(self.IMI))
                elif n in ('brave.exe', 'youtube music.exe', 'ytmusic.exe', 'spotify.exe'):
                    musica.append(s._ctl.QueryInterface(self.IMI))
        except Exception as e:
            log('sesiones', e)
        self.sesiones, self.sesiones_musica = nuevas, musica

    def musica(self):
        """Pico del sonido de YouTube Music / Brave (para bailar). Usa las sesiones ya buscadas."""
        v = 0.0
        for m in self.sesiones_musica:
            try:
                v = max(v, m.GetPeakValue())
            except Exception:
                self.revisado = 0
        return float(v)

    def pico(self, permitir_maestro=False):
        if not self.ok:
            return 0.0
        if time.time() - self.revisado > 2.0:
            self._refrescar()
        v = 0.0
        for m in self.sesiones:
            try:
                v = max(v, m.GetPeakValue())
            except Exception:
                self.revisado = 0
        if not self.sesiones and permitir_maestro:
            try:
                if self.maestro is None:
                    d = self.AU.GetSpeakers()
                    d = getattr(d, '_dev', d)
                    self.maestro = d.Activate(self.IMI._iid_, self.CLSCTX_ALL, None).QueryInterface(self.IMI)
                v = self.maestro.GetPeakValue()
            except Exception:
                self.maestro = None
        return float(v)


# ---------------------------------------------------------------- render Live2D fuera de pantalla
class Render:
    def __init__(self):
        import glfw
        import OpenGL.GL as GL
        import live2d
        self.glfw, self.GL, self.l2d = glfw, GL, live2d
        try:
            live2d.enableLog(False)
        except Exception:
            pass
        if not glfw.init():
            raise RuntimeError('glfw no inició')
        glfw.window_hint(glfw.VISIBLE, glfw.FALSE)
        self.ventana_gl = glfw.create_window(16, 16, 'avatar-gl', None, None)
        glfw.make_context_current(self.ventana_gl)
        live2d.init()
        live2d.glInit()
        self.modelo = live2d.Model()
        self.modelo.LoadModelJson(MODELO)
        self.fbo = self.tex = self.fbo2 = self.tex2 = None
        self.w = self.h = 0

    def _fbo(self, w, h):
        GL = self.GL
        fbo = GL.glGenFramebuffers(1)
        tex = GL.glGenTextures(1)
        GL.glBindTexture(GL.GL_TEXTURE_2D, tex)
        GL.glTexImage2D(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA8, w, h, 0, GL.GL_RGBA, GL.GL_UNSIGNED_BYTE, None)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR)
        GL.glTexParameteri(GL.GL_TEXTURE_2D, GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, fbo)
        GL.glFramebufferTexture2D(GL.GL_FRAMEBUFFER, GL.GL_COLOR_ATTACHMENT0, GL.GL_TEXTURE_2D, tex, 0)
        return fbo, tex

    def tamano(self, w, h):
        GL = self.GL
        for f, t in ((self.fbo, self.tex), (self.fbo2, self.tex2)):
            if f is not None:
                GL.glDeleteFramebuffers(1, [f])
                GL.glDeleteTextures([t])
        self.w, self.h = w, h
        k = SUPERMUESTREO
        self.fbo, self.tex = self._fbo(w * k, h * k)
        self.fbo2, self.tex2 = self._fbo(w, h)
        self.modelo.Resize(w * k, h * k)
        self.modelo.SetScale(0.95)
        self.modelo.SetOffset(0.0, -0.02)

    def dibujar(self, destino):
        """Dibuja y deja el resultado (BGRA premultiplicado, de abajo arriba) en el arreglo destino."""
        GL = self.GL
        k = SUPERMUESTREO
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo)
        GL.glViewport(0, 0, self.w * k, self.h * k)
        self.l2d.clearBuffer(0.0, 0.0, 0.0, 0.0)
        self.modelo.Draw()
        GL.glBindFramebuffer(GL.GL_READ_FRAMEBUFFER, self.fbo)
        GL.glBindFramebuffer(GL.GL_DRAW_FRAMEBUFFER, self.fbo2)
        GL.glBlitFramebuffer(0, 0, self.w * k, self.h * k, 0, 0, self.w, self.h,
                             GL.GL_COLOR_BUFFER_BIT, GL.GL_LINEAR)
        GL.glBindFramebuffer(GL.GL_FRAMEBUFFER, self.fbo2)
        GL.glPixelStorei(GL.GL_PACK_ALIGNMENT, 4)
        GL.glReadPixels(0, 0, self.w, self.h, GL.GL_BGRA, GL.GL_UNSIGNED_BYTE, destino)


# ---------------------------------------------------------------- efectos dibujados encima ("!" y sonrojo)
def crear_efectos(w):
    """Pequeños dibujos BGRA premultiplicados, ya dados vuelta (el lienzo va de abajo arriba)."""
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    ef = {}
    t = max(16, int(w * 0.20))
    try:
        fuente = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', t)
    except Exception:
        fuente = ImageFont.load_default()
    def a_bgra(im):
        a = np.asarray(im.convert('RGBA')).astype(np.float32)
        al = a[..., 3:4] / 255.0
        bgra = np.concatenate([a[..., 2:3] * al, a[..., 1:2] * al, a[..., 0:1] * al, a[..., 3:4]], axis=2)
        return bgra[::-1].copy()
    im = Image.new('RGBA', (int(t * 1.3), int(t * 1.4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.text((im.width // 2, im.height // 2), '!', font=fuente, anchor='mm', fill='#ff4f7b',
           stroke_width=max(2, t // 9), stroke_fill='#ffffff')
    ef['!'] = a_bgra(im)
    im = Image.new('RGBA', (int(w * 0.12), int(w * 0.05)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i in range(3):
        x0 = int(im.width * (0.12 + 0.3 * i))
        d.line([(x0 + im.width * 0.12, im.height * 0.1), (x0, im.height * 0.9)], fill=(255, 90, 120, 210),
               width=max(1, int(w * 0.012)))
    ef['///'] = a_bgra(im)
    for k, tam in (('z1', 0.11), ('z2', 0.15)):
        tz = max(9, int(w * tam))
        try:
            fz = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', tz)
        except Exception:
            fz = ImageFont.load_default()
        im = Image.new('RGBA', (int(tz * 1.1), int(tz * 1.3)), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((im.width // 2, im.height // 2), 'z', font=fz, anchor='mm', fill='#39c5bb',
                                stroke_width=max(1, tz // 10), stroke_fill='#0b0f14')
        ef[k] = a_bgra(im)
    return ef


def pegar(lienzo, sprite, x, y, opacidad):
    """Mezcla un dibujo premultiplicado en el lienzo (x, y desde arriba a la izquierda)."""
    import numpy as np
    H, W = lienzo.shape[:2]
    sh, sw = sprite.shape[:2]
    x, y = int(x), int(y)
    if opacidad <= 0.01 or x >= W or y >= H or x + sw <= 0 or y + sh <= 0:
        return
    fila0 = H - y - sh                     # de abajo arriba
    a0, a1 = max(0, fila0), min(H, fila0 + sh)
    b0, b1 = max(0, x), min(W, x + sw)
    src = sprite[a0 - fila0:a1 - fila0, b0 - x:b1 - x] * opacidad
    dst = lienzo[a0:a1, b0:b1].astype(np.float32)
    out = src + dst * (1.0 - src[..., 3:4] / 255.0)
    lienzo[a0:a1, b0:b1] = np.clip(out, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- avatar
def suave(actual, meta, k):
    return actual + (meta - actual) * k


class Avatar:
    ESTILO_MENU = dict(tearoff=0, bg='#0b0f14', fg='#39c5bb', activebackground='#39c5bb',
                       activeforeground='#0b0f14', selectcolor='#39c5bb', disabledforeground='#4f6b70',
                       relief='flat', bd=1, activeborderwidth=0, font=('Segoe UI', 10))

    def __init__(self):
        import tkinter as tk
        self.tk = tk
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)   # por monitor: coordenadas reales en las 2 pantallas
        except Exception:
            try:
                user32.SetProcessDPIAware()
            except Exception:
                pass
        self.root = tk.Tk()
        self.root.title('Avatar Claude')
        self.root.overrideredirect(True)
        self.root.attributes('-topmost', True)
        self.root.configure(bg='black')
        self.escala = min(3.0, max(1.0, self.root.winfo_fpixels('1i') / 96.0))
        self.aj = self._leer_ajustes()
        self.oculto = not self.aj.get('visible', True)
        self.render = Render()
        self.medidor = Medidor()
        self.lienzo = None
        self.w = self.h = 0
        self.hwnd = None
        self.arrastre = None
        self.fase, self.nivel_estado, self.estado_t = 'esperando', 0.0, 0.0
        self.boca = 0.0
        self.mezcla = {f: 0.0 for f in ('escuchando', 'pensando', 'hablando', 'cantando', 'cargando')}
        self.mira_x = self.mira_y = 0.0
        self.t_previo = time.perf_counter()
        self.t0 = time.time()
        self.ultimo_estado_leido = 0.0
        self.mtime_estado = None
        # arrastre: péndulo (cuelga de la mano), sorpresa y rebote al soltar
        self.agarrada = False
        self.sorpresa = 0.0
        self.theta = self.omega = 0.0          # inclinación en grados y su velocidad
        self.vx = self.vy = 0.0                # velocidad de la ventana (px/s, suavizada)
        self.pos_previa = None
        self.rebote_t = None
        self.vel_max = 0.0
        self.frases = self._cargar_frases()
        self.frase_env, self.frase_t0, self.ultima_frase = None, 0.0, 0.0
        self.boca_frase = 0.0
        self.simulacion = None
        self.proximo_parpadeo = 3.0
        self.t_agarre = 0.0
        self.gesto = None
        self.proximo_gesto = time.time() + random.uniform(12, 25)
        self.tsundere, self.tsun, self.revisado_personalidad = False, 0.0, 0.0
        self.rangos = {}
        self.cuelga_y = 0.0
        self.fase_previa = None
        self.evento_nuevo, self.t_evento = None, None
        # vida de mascota: pasear, sentarse, dormir, bailar
        self.aj.setdefault('comportamiento', 'pasear')      # 'quieta' o 'pasear'
        self.aj.setdefault('actividades', True)
        self.aj.setdefault('zona_paseo', 1.5)               # veces su ancho hacia cada lado de su esquina
        self.aj.setdefault('actividades_cada', [60, 180])   # segundos entre actividades
        self.mov = None              # movimiento en curso: {'tipo': 'caminar'|'caer'|'tween', ...}
        self.paseo = []              # puntos x por recorrer (el último es su esquina)
        self.pausa_paseo = 0.0
        self.caminando, self.dir, self.paso = False, 0, 0.0
        self.v_paseo, self.x_paseo = 0.0, None
        self.sentada, self.sent = False, 0.0
        self.sentada_hasta = None
        self.dormida_hasta, self.dorm = None, 0.0
        self.baile, self.musica_suave = 0.0, 0.0
        self.baile_prueba = 0.0
        self.proxima_actividad = time.time() + random.uniform(40, 90)
        self.cursor_previo, self.cursor_quieto_t = None, time.time()

        self.root.bind('<ButtonPress-1>', self._apretar)
        self.root.bind('<ButtonRelease-1>', self._soltar)
        self.root.bind('<ButtonPress-3>', self._menu)
        self.root.protocol('WM_DELETE_WINDOW', self.salir)

        self._aplicar_tamano(self.aj.get('tamano', 'mediano'), primera=True)
        if self.oculto:
            self.root.withdraw()
        self.mover_a = None
        self.arrastre_y = None
        self.id_cuadro = self.root.after(50, self._cuadro)

    # --- ajustes
    def _leer_ajustes(self):
        try:
            with open(AJUSTES, encoding='utf-8') as f:
                d = json.load(f)
                return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        self.aj['visible'] = not self.oculto
        try:
            self.aj['x'], self.aj['y'] = self.casa if getattr(self, 'casa', None) else self._pos()
        except Exception:
            pass
        try:
            tmp = AJUSTES + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.aj, f, ensure_ascii=False, indent=1)
            os.replace(tmp, AJUSTES)
        except Exception as e:
            log('guardar', e)

    # --- posición
    def _area_trabajo(self):
        r = RECT()
        if user32.SystemParametersInfoW(0x30, 0, ctypes.byref(r), 0):
            return r.l, r.t, r.r, r.b
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _en_pantalla(self, x, y):
        return bool(user32.MonitorFromPoint(wt.POINT(int(x), int(y)), 0))     # MONITOR_DEFAULTTONULL

    def _posicion_por_defecto(self):
        """A la izquierda de la burbuja de Claudia (abajo a la derecha de la pantalla principal)."""
        l, t, r, b = self._area_trabajo()
        try:
            with open(CONFIG_CLAUDIA, encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception:
            cfg = {}
        tb = float(cfg.get('burbuja_tamano', 0.55) or 0.55)
        bw, bh = int(200 * self.escala * tb), int(180 * self.escala * tb)
        m = int(16 * self.escala * tb)
        pos = cfg.get('burbuja_posicion')
        if isinstance(pos, list) and len(pos) == 2:
            bx, by = int(pos[0]), int(pos[1])
        else:
            bx, by = r - bw - m, b - bh - m
        x = bx - self.w - int(4 * self.escala)
        return max(l, x), self.root.winfo_screenheight() - self.h

    def _aplicar_tamano(self, nombre, primera=False):
        if nombre not in TAMANOS:
            nombre = 'chico'
        bw, bh = TAMANOS[nombre]
        w, h = int(bw * self.escala), int(bh * self.escala)
        viejo = (self.w, self.h)
        abajo_der = None
        if not primera:
            px, py = self._pos()
            abajo_der = (px + self.w, py + self.h)   # se agranda hacia arriba/izq.
        self.w, self.h = w, h
        self.aj['tamano'] = nombre
        if self.lienzo:
            self.lienzo.liberar()
        self.lienzo = Lienzo(w, h)
        self.render.tamano(w, h)
        self.efectos = crear_efectos(w)
        if primera:
            x, y = self.aj.get('x'), self.aj.get('y')
            if not (isinstance(x, int) and isinstance(y, int) and self._en_pantalla(x + w / 2, y + h / 2)):
                x, y = self._posicion_por_defecto()
            piso = self._piso_en(x + w / 2, y + h / 2, h)
            if piso is not None and abs((y + h) - (piso + h)) < 90 * self.escala:
                y = piso                       # los pies tocan el borde de abajo de la pantalla
        else:
            x, y = abajo_der[0] - w, abajo_der[1] - h
        self.root.geometry('%dx%d+%d+%d' % (w, h, x, y))
        self.root.update_idletasks()
        self.casa = (int(x), int(y))
        if self.hwnd is None:
            self.hwnd = int(self.root.wm_frame(), 16)
            ex = user32.GetWindowLongW(self.hwnd, -20)
            user32.SetWindowLongW(self.hwnd, -20, ex | 0x80000 | 0x80 | 0x8)   # LAYERED | TOOLWINDOW | TOPMOST
        if not primera and viejo != (w, h):
            self._guardar()

    # --- ratón
    def _pos(self):
        if self.mover_a is not None:
            return self.mover_a
        r = RECT()
        if self.hwnd and user32.GetWindowRect(self.hwnd, ctypes.byref(r)):
            return r.l, r.t
        return self.root.winfo_x(), self.root.winfo_y()

    def _mover(self, x, y):
        """La ventana se mueve en el mismo UpdateLayeredWindow que dibuja el cuadro: sin saltos."""
        self.mover_a = (int(x), int(y))

    def _cursor(self):
        p = wt.POINT()
        user32.GetCursorPos(ctypes.byref(p))
        return p.x, p.y

    def _apretar(self, e):
        cx, cy = self._cursor()
        x, y = self._pos()
        self.arrastre = [cx - x, cy - y, cx, cy, False]
        self.arrastre_y = cy - y
        self.mov, self.paseo, self.caminando = None, [], False
        self._despertar()
        self.agarrada = True
        self.sorpresa = 1.0                    # la sorpresa aparece al instante
        self.t_agarre = time.time()
        self.vel_max = 0.0
        self.rebote_t = None
        self._cuadro_ya()

    def _seguir_cursor(self):
        """Durante el arrastre: sigue al cursor leyendo su posición en cada cuadro (60 por segundo)."""
        if not (user32.GetAsyncKeyState(0x01) & 0x8000):        # botón ya suelto (se perdió el evento)
            self._soltar(None)
            return
        dx, dy, x0, y0, movido = self.arrastre
        cx, cy = self._cursor()
        if movido or abs(cx - x0) + abs(cy - y0) > 4:
            self.arrastre[4] = True
            self._mover(cx - dx, cy - dy)

    def _soltar(self, e):
        if self.arrastre:
            movido = self.arrastre[4]
            self.arrastre_y = self.arrastre[1]
            self.arrastre = None
            self.agarrada = False
            if movido:
                self.sentada, self.sentada_hasta = False, None
                x, y = self._pos()
                self.root.geometry('+%d+%d' % (x, y))     # Tk queda al día con la posición nueva
                piso = self._piso()
                if piso is not None and 0 < piso - y < 120 * self.escala:
                    self.mov = {'tipo': 'caer', 'y': piso, 'vy': 0.0}     # cae a sus pies
                    self.casa = (x, piso)
                else:
                    if piso is not None and y > piso:
                        y = piso
                        self._mover(x, y)
                    self.rebote_t = time.time()        # aterrizaje
                    self.casa = (x, y)
                self._guardar()
            else:                         # un toque: cabeza = vergüenza, cuerpo = susto
                rel = self.arrastre_y / max(1, self.h) if self.arrastre_y is not None else 0.5
                if rel < 0.30:
                    self._gesto('verguenza', 2.6)
                else:
                    self._gesto('susto', 1.6)
                self.sorpresa = 0.0

    def _cuadro_ya(self):
        try:
            self.root.after_cancel(self.id_cuadro)
        except Exception:
            pass
        self._cuadro()

    def _menu(self, e):
        tk = self.tk
        m = tk.Menu(self.root, **self.ESTILO_MENU)
        sub = tk.Menu(m, **self.ESTILO_MENU)
        self.var_tam = tk.StringVar(value=self.aj.get('tamano', 'mediano'))
        for n in ('chico', 'mediano', 'grande'):
            sub.add_radiobutton(label=n.capitalize(), value=n, variable=self.var_tam,
                                command=lambda n=n: self._aplicar_tamano(n))
        m.add_cascade(label='Tamaño', menu=sub)
        com = tk.Menu(m, **self.ESTILO_MENU)
        self.var_com = tk.StringVar(value=self.aj.get('comportamiento', 'pasear'))
        com.add_radiobutton(label='Quieta', value='quieta', variable=self.var_com,
                            command=lambda: self._comportamiento('quieta'))
        com.add_radiobutton(label='Pasear', value='pasear', variable=self.var_com,
                            command=lambda: self._comportamiento('pasear'))
        com.add_separator()
        self.var_act = tk.BooleanVar(value=bool(self.aj.get('actividades', True)))
        com.add_checkbutton(label='Actividades (dormir, bailar, estirarse…)', variable=self.var_act,
                            command=lambda: self._actividades(self.var_act.get()))
        m.add_cascade(label='Comportamiento', menu=com)
        if self.sentada:
            m.add_command(label='Levantarse', command=self.levantarse)
        else:
            m.add_command(label='Sentarse', command=lambda: self.sentarse(None))
        m.add_separator()
        m.add_command(label='Ocultar', command=self.ocultar)
        m.add_command(label='Salir', command=self.salir)
        try:
            user32.SetForegroundWindow(self.hwnd)
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def ocultar(self):
        self.oculto = True
        self.root.withdraw()
        self._guardar()

    def mostrar(self):
        self.oculto = False
        self.root.deiconify()
        self.root.attributes('-topmost', True)
        self._guardar()

    def salir(self):
        self._guardar()
        try:
            self.root.destroy()
        except Exception:
            pass

    # --- frases al zarandearla
    def _cargar_frases(self):
        import wave
        import numpy as np
        frases = []
        try:
            nombres = sorted(f for f in os.listdir(FRASES) if f.lower().endswith('.wav'))
        except OSError:
            return frases
        for n in nombres:
            ruta = os.path.join(FRASES, n)
            try:
                with wave.open(ruta) as w:
                    if w.getsampwidth() != 2:
                        continue
                    fr, ch = w.getframerate(), w.getnchannels()
                    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
                x = x.reshape(-1, ch).mean(axis=1)
                paso = max(1, fr // 30)
                bloques = x[:len(x) // paso * paso].reshape(-1, paso)
                rms = np.sqrt((bloques ** 2).mean(axis=1))
                env = np.clip((rms / max(1e-4, float(rms.max()))) * 1.3, 0, 1) ** 0.8
                env[rms < 0.01] = 0.0
                frases.append((ruta, [float(v) for v in env]))
            except Exception as e:
                log('frase', n, e)
        return frases

    def _decir_frase(self, fase, forzar=False):
        """Solo si Claudia está callado y no escuchando: sonido propio, mezclado por Windows, sin tocar a Claudia."""
        ahora = time.time()
        if not self.frases or self.frase_env is not None:
            return
        if not forzar and ahora - self.ultima_frase < PAUSA_FRASE:
            return
        if fase in ('escuchando', 'hablando', 'cantando', 'pensando') or self.medidor.pico() > 0.02:
            return
        ruta, env = random.choice(self.frases)
        try:
            import winsound
            winsound.PlaySound(ruta, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        except Exception as e:
            log('sonido', e)
            return
        self.ultima_frase, self.frase_t0, self.frase_env = ahora, ahora, env
        log('frase', os.path.basename(ruta), 'vel_max=%.0f' % self.vel_max)

    # --- pruebas: arrastre simulado (mueve la ventana, nunca el mouse)
    def _leer_orden(self):
        try:
            with open(ORDEN, encoding='utf-8') as f:
                d = json.load(f)
            os.remove(ORDEN)
        except Exception:
            return
        accion = d.get('accion')
        if accion == 'ocultar':
            self.ocultar()
        elif accion == 'mostrar':
            self.mostrar()
        elif accion == 'gesto':
            nombre = str(d.get('nombre', 'saludar'))
            durs = {'saltitos': 1.8, 'saludar': 2.2, 'mirar': 3.2, 'estirarse': 3.0, 'bostezar': 3.4, 'hmph': 2.6,
                    'verguenza': 2.6, 'susto': 1.6, 'feliz': 3.2, 'celebrar': 3.0}
            if nombre in durs:
                self._gesto(nombre, durs[nombre])
        elif accion == 'pasear':
            self._empezar_paseo(forzar=True)
        elif accion == 'sentarse':
            self.sentarse(d.get('segundos'))
        elif accion == 'levantarse':
            self.levantarse()
        elif accion == 'bailar':                     # prueba: baila aunque no suene música
            self.baile_prueba = time.time() + float(d.get('segundos', 8))
        elif accion == 'dormir':
            self._dormir(float(d.get('segundos', 30)))
        elif accion == 'despertar':
            self._despertar()
        elif accion == 'tamano':
            self._aplicar_tamano(str(d.get('valor', 'mediano')))
        elif accion == 'simular_arrastre' and self.simulacion is None:
            x0, y0 = self._pos()
            self.simulacion = {'x0': x0, 'y0': y0, 't0': time.time(), 'frase': bool(d.get('frase', True)),
                               'dur': float(d.get('segundos', 2.0))}
            self.agarrada, self.vel_max, self.rebote_t = True, 0.0, None
            self.ultima_frase = 0.0 if d.get('frase', True) else time.time()
            self._paso_simulacion()

    def _paso_simulacion(self):
        s = self.simulacion
        if s is None:
            return
        t = time.time() - s['t0']
        if t < s['dur']:
            amp = 240 * self.escala
            dx = amp * math.sin(t * 2 * math.pi * 1.6) * min(1.0, t * 2)        # zarandeo izquierda-derecha
            dy = -40 * self.escala * min(1.0, t * 3)                             # la levanta un poco
            self._mover(s['x0'] + dx, s['y0'] + dy)
            self.root.after(16, self._paso_simulacion)
        else:
            self._mover(s['x0'], s['y0'])
            self.root.after(100, lambda: self.root.geometry('+%d+%d' % self._pos()))
            self.agarrada = False
            self.rebote_t = time.time()
            log('simulación terminada, vel_max=%.0f' % self.vel_max)
            self.simulacion = None

    # --- estado
    def _leer_estado(self):
        try:
            mt = os.path.getmtime(ESTADO_VIVO)
        except OSError:
            self.mtime_estado = None
            return
        if mt == self.mtime_estado:
            return
        try:
            with open(ESTADO_VIVO, encoding='utf-8') as f:
                d = json.load(f)
            self.mtime_estado = mt
            self.fase = str(d.get('fase', 'esperando'))
            self.nivel_estado = max(0.0, min(1.0, float(d.get('nivel') or 0.0)))
            self.estado_t = float(d.get('t') or mt)
            te = d.get('t_evento')
            if d.get('evento') and te is not None and te != self.t_evento:
                if self.t_evento is not None or time.time() - float(te) < 5:
                    self.evento_nuevo = str(d.get('evento')).lower()
                self.t_evento = te
        except Exception:
            pass        # a medio escribir: se lee en el próximo cuadro

    def _fase_actual(self):
        if self.mtime_estado is None or time.time() - self.estado_t > ESTADO_VIEJO:
            return None
        return self.fase if self.fase in self.mezcla or self.fase == 'esperando' else 'esperando'

    # --- animación
    def _cuadro(self):
        try:
            if os.path.exists(BANDERA_MOSTRAR):
                try:
                    os.remove(BANDERA_MOSTRAR)
                except OSError:
                    pass
                self.mostrar()
            if os.path.exists(ORDEN):
                self._leer_orden()
            if self.oculto:
                self.id_cuadro = self.root.after(250, self._cuadro)
                return
            if self.arrastre:
                self._seguir_cursor()
            self._leer_estado()
            fase = self._fase_actual()
            ahora = time.perf_counter()
            dt = min(0.1, ahora - self.t_previo)
            self.t_previo = ahora
            if not self.arrastre and not self.simulacion:
                self._vida(fase, dt)
            self._animar(fase, dt)
            activo = (fase in ('escuchando', 'hablando', 'cantando') or self.boca > 0.02 or self.agarrada
                      or abs(self.theta) > 0.3 or self.rebote_t is not None or self.frase_env is not None or self.gesto)
            if self.mov or self.paseo or self.baile > 0.05:
                activo = True
            espera = 16 if (self.arrastre or self.simulacion or (self.mov and self.mov['tipo'] != 'caminar')) \
                else int(1000 / (FPS_ACTIVO if activo else FPS_REPOSO))
        except Exception as e:
            import traceback
            log('cuadro', traceback.format_exc()[-900:])
            espera = 500
        self.id_cuadro = self.root.after(espera, self._cuadro)

    # --- vida de mascota: piso, paseo, sentarse, dormir, bailar
    def _monitor(self):
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        hm = user32.MonitorFromWindow(self.hwnd, 2) if self.hwnd else None      # el más cercano
        if hm and user32.GetMonitorInfoW(hm, ctypes.byref(mi)):
            r = mi.rcMonitor
            return r.l, r.t, r.r, r.b
        return 0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight()

    def _piso_en(self, cx, cy, h):
        """y de la ventana para que los pies toquen el borde inferior de la pantalla en ese punto."""
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        hm = user32.MonitorFromPoint(wt.POINT(int(cx), int(cy)), 2)
        if hm and user32.GetMonitorInfoW(hm, ctypes.byref(mi)):
            return mi.rcMonitor.b - h
        return None

    def _piso(self):
        return self._monitor()[3] - self.h

    def _en_piso(self):
        return abs(self.casa[1] - self._piso()) < 4

    def _comportamiento(self, modo):
        self.aj['comportamiento'] = modo
        if modo == 'quieta' and self.paseo:
            self.paseo = [self.casa[0]]        # vuelve a su esquina y se queda
        self._guardar()

    def _actividades(self, si):
        self.aj['actividades'] = bool(si)
        if not si:
            self._despertar(sin_gesto=True)
        self._guardar()

    def _empezar_paseo(self, forzar=False):
        if self.sentada or self.mov or not self._en_piso():
            return False                       # solo pasea parada sobre el piso
        l, t, r, b = self._monitor()
        zona = float(self.aj.get('zona_paseo', 1.5)) * self.w
        cx = self.casa[0]
        lo, hi = max(l, int(cx - zona)), min(r - self.w, int(cx + zona))
        if hi - lo < self.w * 0.5:
            return False
        destinos = []
        for _ in range(random.randint(1, 2)):
            for _intento in range(6):
                x = random.uniform(lo, hi)
                if abs(x - (destinos[-1] if destinos else cx)) > self.w * 0.4:
                    break
            destinos.append(int(x))
        destinos.append(cx)                   # siempre vuelve a su lugar
        self.paseo = destinos
        log('paseo', destinos)
        return True

    def sentarse(self, segundos=None):
        if self.sentada or self.arrastre:
            return
        self._despertar(sin_gesto=True)
        self.paseo, self.caminando = [], False
        x, y = self._pos()
        piso = self._piso()
        destino = piso + int(self.h * ALTURA_CADERA)     # la cadera queda en el borde de la pantalla
        self.mov = {'tipo': 'tween', 'x0': x, 'y0': y, 'x1': x, 'y1': destino, 't0': time.time(),
                    'dur': 0.7 if abs(destino - y) < self.h else 1.0}
        self.sentada = True
        self.sentada_hasta = time.time() + float(segundos) if segundos else None
        log('sentada')

    def levantarse(self):
        if not self.sentada:
            return
        x, y = self._pos()
        self.sentada, self.sentada_hasta = False, None
        self.mov = {'tipo': 'tween', 'x0': x, 'y0': y, 'x1': x, 'y1': self._piso(), 't0': time.time(), 'dur': 0.6}
        self.rebote_t = time.time() + 0.6
        log('de pie')

    def _dormir(self, segundos):
        self.dormida_hasta = time.time() + segundos
        self.paseo = [self.casa[0]] if self.paseo else []
        log('dormita', int(segundos))

    def _despertar(self, sin_gesto=False):
        if self.dormida_hasta is not None:
            self.dormida_hasta = None
            if not sin_gesto:
                self._gesto('estirarse', 3.0)

    def _vida(self, fase, dt):
        """Movimiento propio (caminar, caer, sentarse) y elección de actividades. Muy barato en reposo."""
        ahora = time.time()
        ocupada = fase in ('escuchando', 'hablando', 'cantando', 'pensando')
        if ocupada:
            self._despertar(sin_gesto=True)
        # puntero: si vuelve a moverse cerca después de un rato quieto, saluda (y despierta)
        c = self._cursor()
        if self.cursor_previo is not None and c != self.cursor_previo:
            quieto = ahora - self.cursor_quieto_t
            x, y = self._pos()
            d = math.hypot(c[0] - (x + self.w / 2), c[1] - (y + self.h * 0.3))
            if quieto > 60 and d < 500 * self.escala and not ocupada:
                if self.dormida_hasta is not None:
                    self._despertar()
                elif not self.gesto:
                    self._gesto('saludar', 2.2)
            self.cursor_quieto_t = ahora
        self.cursor_previo = c
        if self.dormida_hasta is not None and ahora > self.dormida_hasta:
            self._despertar()
        if self.sentada_hasta is not None and ahora > self.sentada_hasta and not self.mov:
            self.levantarse()

        # movimiento en curso
        m = self.mov
        if m is not None:
            x, y = self._pos()
            if m['tipo'] == 'caer':
                m['vy'] += 2600.0 * self.escala * dt
                y = y + m['vy'] * dt
                if y >= m['y']:
                    y = m['y']
                    self.mov = None
                    self.rebote_t = ahora
                self._mover(x, y)
            elif m['tipo'] == 'tween':
                k = min(1.0, (ahora - m['t0']) / m['dur'])
                e = k * k * (3 - 2 * k)
                self._mover(m['x0'] + (m['x1'] - m['x0']) * e, m['y0'] + (m['y1'] - m['y0']) * e)
                if k >= 1:
                    self.mov = None
                    if not self.sentada:
                        self.rebote_t = ahora
        # paseo (se detiene si Claudia la necesita)
        self.caminando = False
        if self.paseo and self.mov is None and not ocupada and self.dormida_hasta is None:
            if ahora < self.pausa_paseo:
                self.x_paseo = None
            else:
                x, y = self._pos()
                if self.x_paseo is None or abs(self.x_paseo - x) > 2:
                    self.x_paseo = float(x)          # posición con decimales: sin tirones por redondeo
                meta = self.paseo[0]
                dist = meta - self.x_paseo
                # arranca y frena de a poco; más lento al acercarse a la meta
                objetivo = max(0.25, min(1.0, abs(dist) / (0.35 * self.w)))
                self.v_paseo = suave(self.v_paseo, objetivo, min(1.0, dt * 1.8))
                self.paso += PASOS_POR_S * (0.65 + 0.35 * self.v_paseo) * dt     # pasos (contador continuo)
                fase_pie = self.paso % 1.0
                perfil = 0.1 + 2.4 * math.cos(math.pi * fase_pie) ** 4         # avanza al apoyar, casi nada en el aire
                avance = VEL_CAMINAR * self.escala * self.v_paseo * perfil * dt
                if abs(dist) <= max(avance, 0.5):
                    self._mover(meta, y)
                    self.paseo.pop(0)
                    self.v_paseo, self.x_paseo = 0.0, None
                    self.pausa_paseo = ahora + random.uniform(1.0, 2.5)   # se detiene a mirar
                    if not self.paseo:
                        self._mover(self.casa[0], self.casa[1])
                        self._guardar()
                else:
                    self.dir = 1 if dist > 0 else -1
                    self.x_paseo += self.dir * avance
                    self._mover(round(self.x_paseo), y)
                    self.caminando = True

        # actividades al azar (cada 1 a 3 min)
        if not self.aj.get('actividades', True) or ocupada or self.mov or self.paseo or self.gesto:
            return
        if ahora < self.proxima_actividad or self.dormida_hasta is not None:
            return
        lo, hi = self.aj.get('actividades_cada', [60, 180])
        self.proxima_actividad = ahora + random.uniform(float(lo), float(hi))
        hora = time.localtime().tm_hour
        noche = hora >= 23 or hora < 6
        quieto_mucho = ahora - self.cursor_quieto_t > 300
        opciones = [('estirarse', 2), ('mirar', 2), ('saltitos', 2),
                    ('dormir', 6 if (noche or quieto_mucho) else 1)]
        if self.aj.get('comportamiento') == 'pasear' and not self.sentada and self._en_piso():
            opciones.append(('pasear', 5))
        if not self.sentada and self._en_piso():
            opciones.append(('sentarse', 2))
        if self.sentada:
            opciones.append(('levantarse', 3))
        total = sum(p for _, p in opciones)
        r = random.uniform(0, total)
        for nombre, peso in opciones:
            r -= peso
            if r <= 0:
                break
        log('actividad', nombre)
        if nombre == 'pasear':
            self._empezar_paseo()
        elif nombre == 'sentarse':
            self.sentarse(random.uniform(40, 120))
        elif nombre == 'levantarse':
            self.levantarse()
        elif nombre == 'dormir':
            self._dormir(random.uniform(30, 75))
        else:
            self._gesto(nombre, {'estirarse': 3.0, 'mirar': 3.2, 'saltitos': 1.8}[nombre])

    # --- gestos (animaciones cortas por parámetros, sobre las poses del modelo)
    def _gesto(self, nombre, dur):
        self.gesto = (nombre, time.time(), dur)
        log('gesto', nombre)

    def _gesto_al_azar(self, fase, t_reloj):
        """En reposo, cada 20 a 45 s: un gesto distinto. Si es tarde, a veces bosteza."""
        if fase not in (None, 'esperando') or self.gesto or self.arrastre or self.simulacion:
            return
        if not self.aj.get('actividades', True) or self.dormida_hasta is not None or self.mov or self.caminando:
            return
        if t_reloj < self.proximo_gesto:
            return
        self.proximo_gesto = t_reloj + random.uniform(20, 45)
        h = time.localtime().tm_hour
        tarde = h >= 23 or h < 6
        opciones = ['saludar', 'mirar', 'estirarse', 'pose', 'pose']
        if tarde:
            opciones += ['bostezar', 'bostezar']
        if self.tsundere:
            opciones += ['hmph']
        g = random.choice(opciones)
        if g == 'pose':          # uno de los 5 movimientos de gesto del modelo (Tap / Flick / FlickUp)
            grupo, n = random.choice([('Tap', 0), ('Tap', 1), ('Flick', 0), ('Flick', 1), ('FlickUp', 0)])
            try:
                self.render.modelo.StartMotion(grupo, n, 2)
                log('gesto', 'movimiento %s %d' % (grupo, n))
            except Exception:
                pass
            return
        self._gesto(g, {'saludar': 2.2, 'mirar': 3.2, 'estirarse': 3.0, 'bostezar': 3.4, 'hmph': 2.6}[g])

    def _efecto_gesto(self, t_reloj):
        """Devuelve un diccionario de ajustes {param: (valor, 'add'|'set', peso)} del gesto en curso."""
        if not self.gesto:
            return {}
        nombre, t0, dur = self.gesto
        p = (t_reloj - t0) / dur
        if p >= 1:
            self.gesto = None
            return {}
        p = max(0.0, p)
        env = max(0.0, math.sin(math.pi * min(1.0, p))) ** 0.6     # entra y sale suave
        tt = t_reloj - t0
        e = {}
        if nombre == 'saludar':           # reverencia chiquita, sonrisa y balanceo de brazos
            e['ParamAngleY'] = (-14 * math.sin(math.pi * p), 'add', 1)
            e['ParamBodyAngleY'] = (-6 * math.sin(math.pi * p), 'add', 1)
            e['ParamAngleZ'] = (8 * env, 'add', 1)
            e['ParamArmL'] = (math.sin(tt * 9) * env, 'add', 1)
            e['ParamArmR'] = (-math.sin(tt * 9) * env, 'add', 1)
            e['ojos_sonrisa'] = (env, 'set', 1)
            e['ParamMouthForm'] = (1.0, 'set', env)
            e['ParamMouthOpenY'] = (0.35, 'set', env)
            e['ParamCheek'] = (0.4, 'set', env)
        elif nombre == 'mirar':           # mira a un lado y al otro
            lado = math.sin(2 * math.pi * p)
            e['ParamAngleX'] = (28 * lado * env, 'add', 1)
            e['ParamBodyAngleX'] = (6 * lado * env, 'add', 1)
            e['ParamEyeBallX'] = (0.9 * lado * env, 'add', 1)
            e['ParamAngleY'] = (6 * env, 'add', 1)
        elif nombre == 'estirarse':       # se estira: cuerpo arriba, brazos afuera, ojos cerrados
            e['ParamBodyAngleY'] = (10 * env, 'add', 1)
            e['ParamAngleY'] = (16 * env, 'add', 1)
            e['ParamAngleZ'] = (10 * math.sin(math.pi * 2 * p) * env, 'add', 1)
            e['ParamBodyAngleZ'] = (8 * math.sin(math.pi * 2 * p) * env, 'add', 1)
            e['ParamArmL'] = (1.0, 'set', env)
            e['ParamArmR'] = (1.0, 'set', env)
            e['ojos'] = (0.0, 'set', env)
            e['ParamMouthOpenY'] = (0.25, 'set', env)
        elif nombre == 'bostezar':        # boca muy abierta, ojos cerrados, cabeza atrás
            e['ParamMouthOpenY'] = (1.0, 'set', env)
            e['ParamMouthForm'] = (-0.6, 'set', env)
            e['ojos'] = (0.0, 'set', min(1.0, env * 1.3))
            e['ParamAngleY'] = (14 * env, 'add', 1)
            e['ParamBodyAngleY'] = (5 * env, 'add', 1)
            e['ParamBrowLY'] = (-0.6, 'set', env)
            e['ParamBrowRY'] = (-0.6, 'set', env)
        elif nombre == 'hmph':            # tsundere: mira para otro lado, sonrojada
            e['ParamAngleX'] = (-26 * env, 'add', 1)
            e['ParamAngleZ'] = (-8 * env, 'add', 1)
            e['ParamEyeBallX'] = (-0.8 * env, 'add', 1)
            e['ParamCheek'] = (1.0, 'set', env)
            e['ParamMouthForm'] = (-1.0, 'set', env)
            e['cejas_enojo'] = (env, 'set', 1)
            e['ojos'] = (0.75, 'set', env)
        elif nombre == 'verguenza':       # tocada en la cabeza: sonrojo y mira al lado
            e['ParamCheek'] = (1.0, 'set', min(1.0, env * 1.5))
            e['ParamAngleX'] = (18 * env, 'add', 1)
            e['ParamAngleY'] = (-10 * env, 'add', 1)
            e['ParamAngleZ'] = (10 * env, 'add', 1)
            e['ParamEyeBallX'] = (0.7 * env, 'add', 1)
            e['ParamEyeBallY'] = (-0.6 * env, 'add', 1)
            e['ojos_sonrisa'] = (0.8 * env, 'set', 1)
            e['ParamMouthForm'] = (-0.3, 'set', env)
            e['ParamArmL'] = (-1.0, 'set', env)
            e['ParamArmR'] = (-1.0, 'set', env)
        elif nombre == 'susto':           # tocada en el cuerpo: salta de sorpresa
            golpe = math.exp(-6 * tt)
            e['ParamBodyAngleY'] = (10 * golpe, 'add', 1)
            e['ParamAngleY'] = (12 * golpe, 'add', 1)
            e['ojos'] = (1.0, 'max', env)
            e['ParamBrowLY'] = (1.0, 'set', env)
            e['ParamBrowRY'] = (1.0, 'set', env)
            e['ParamMouthOpenY'] = (0.7, 'set', env)
            e['ParamMouthForm'] = (-1.0, 'set', env)
            e['ParamArmL'] = (1.0, 'set', env)
            e['ParamArmR'] = (1.0, 'set', env)
        elif nombre == 'saltitos':        # tres saltitos en el lugar
            salto = abs(math.sin(math.pi * 3 * p))
            e['ParamBodyAngleY'] = (8 * salto, 'add', 1)
            e['ParamAngleY'] = (6 * salto, 'add', 1)
            e['ParamArmL'] = (0.8, 'set', env)
            e['ParamArmR'] = (0.8, 'set', env)
            e['ojos_sonrisa'] = (0.7 * env, 'set', 1)
            e['ParamMouthForm'] = (1.0, 'set', env)
            e['ParamMouthOpenY'] = (0.4, 'set', env)
            e['salto'] = (salto * 1.4, 'set', 1)
        elif nombre in ('feliz', 'celebrar'):   # al terminar de cantar / "gracias": saltitos y sonrisa
            saltos = 2 if nombre == 'feliz' else 3
            salto = abs(math.sin(math.pi * saltos * p))
            e['ParamBodyAngleY'] = (9 * salto * env, 'add', 1)
            e['ParamAngleY'] = (8 * salto * env, 'add', 1)
            e['ParamAngleZ'] = (9 * math.sin(math.pi * saltos * p) * env, 'add', 1)
            e['ParamBodyAngleZ'] = (5 * math.sin(math.pi * saltos * p) * env, 'add', 1)
            e['ParamArmL'] = (1.0, 'set', env)
            e['ParamArmR'] = (1.0, 'set', env)
            e['ojos_sonrisa'] = (env, 'set', 1)
            e['ParamCheek'] = (0.6, 'set', env)
            e['ParamMouthForm'] = (1.0, 'set', env)
            e['ParamMouthOpenY'] = (0.6, 'set', env)
            e['salto'] = (salto * env, 'set', 1)
        return e

    def _aplicar_gesto(self, mo, e, cara):
        """cara=False: solo cuerpo y cabeza (antes de la física). cara=True: ojos, boca, cejas, mejillas."""
        for pid, (v, modo, peso) in e.items():
            es_cara = pid in ('ojos', 'ojos_sonrisa', 'cejas_enojo') or 'Eye' in pid or 'Mouth' in pid \
                or 'Brow' in pid or pid == 'ParamCheek'
            if es_cara != cara or pid == 'salto':
                continue
            if pid == 'ojos':
                for o in ('ParamEyeLOpen', 'ParamEyeROpen'):
                    if modo == 'max':
                        mo.SetParamById(o, mo.GetParamMaxById(o), peso)
                    else:
                        mo.SetParamById(o, v, peso)
            elif pid == 'ojos_sonrisa':
                for o in ('ParamEyeLSmile', 'ParamEyeRSmile'):
                    mo.SetParamById(o, 1.0, max(0.0, min(1.0, v)))
                for o in ('ParamEyeLOpen', 'ParamEyeROpen'):
                    mo.SetParamById(o, 0.0, max(0.0, min(1.0, v)) * 0.8)
            elif pid == 'cejas_enojo':
                self._cejas_enojo(mo, v)
            elif modo == 'add':
                mo.AddParamById(pid, v)
            else:
                mo.SetParamById(pid, v, max(0.0, min(1.0, peso)))

    def _cejas_enojo(self, mo, peso):
        if peso <= 0.01:
            return
        for lado in ('L', 'R'):
            mo.SetParamById('ParamBrow%sAngle' % lado, -0.8, peso)
            mo.SetParamById('ParamBrow%sForm' % lado, -0.8, peso)
            mo.SetParamById('ParamBrow%sY' % lado, -0.4, peso)

    def _leer_personalidad(self, t_reloj):
        if t_reloj - self.revisado_personalidad < 5:
            return
        self.revisado_personalidad = t_reloj
        try:
            with open(ESTADO_CLAUDIA, encoding='utf-8') as f:
                self.tsundere = str(json.load(f).get('personalidad', '')).lower() == 'tsundere'
        except Exception:
            pass

    def _limites(self, mo, pid):
        if pid not in self.rangos:
            try:
                self.rangos[pid] = (mo.GetParamMinById(pid), mo.GetParamMaxById(pid))
            except Exception:
                self.rangos[pid] = (-30.0, 30.0)
        return self.rangos[pid]

    def _sumar(self, mo, pid, v):
        lo, hi = self._limites(mo, pid)
        actual = mo.GetParamValueById(pid)
        mo.SetParamById(pid, max(lo, min(hi, actual + v)))

    def _animar(self, fase, dt):
        mo = self.render.modelo
        ahora = time.time()
        t = ahora - self.t0
        self._leer_personalidad(ahora)

        # boca: nivel del archivo si viene (>0), si no, el sonido de Claudia
        habla = fase in ('hablando', 'cantando')
        audio = self.medidor.pico(permitir_maestro=habla)
        if fase is None and audio > 0.02:
            fase = 'hablando'          # sin archivo de estado: si Claudia suena, está hablando
            habla = True
        fuente = self.nivel_estado if (habla and self.nivel_estado > 0) else audio
        meta_boca = min(1.0, (fuente * 2.2) ** 0.7) if (habla or fase is None) and fuente > 0.01 else 0.0
        self.boca = suave(self.boca, meta_boca, 0.6 if meta_boca > self.boca else 0.35)

        # frase propia (al zarandearla): su boca sigue la envolvente del wav
        self.boca_frase = 0.0
        if self.frase_env is not None:
            i = int((ahora - self.frase_t0) * 30)
            if i < len(self.frase_env):
                self.boca_frase = self.frase_env[i]
            else:
                self.frase_env = None
        self.boca = max(self.boca, self.boca_frase)

        # cambios de fase que disparan gestos
        if self.fase_previa == 'cantando' and fase != 'cantando':
            self._gesto('feliz', 3.2)
        self.fase_previa = fase
        if self.evento_nuevo == 'gracias':
            self._gesto('celebrar', 3.0)
        self.evento_nuevo = None
        self._gesto_al_azar(fase, ahora)

        # arrastre: la ventana es "la mano"; el cuerpo cuelga con retraso (péndulo amortiguado)
        x, y = self._pos()
        if self.pos_previa is not None and dt > 0:
            vx = (x - self.pos_previa[0]) / dt
            vy = (y - self.pos_previa[1]) / dt
        else:
            vx = vy = 0.0
        self.pos_previa = (x, y)
        vx_viejo, vy_viejo = self.vx, self.vy
        self.vx = suave(self.vx, vx, 0.45)
        self.vy = suave(self.vy, vy, 0.45)
        esc_px = 1000.0 * self.escala
        ax = (self.vx - vx_viejo) / max(dt, 1e-3) / esc_px
        ay = (self.vy - vy_viejo) / max(dt, 1e-3) / esc_px
        vel = math.hypot(self.vx, self.vy) / self.escala
        if self.agarrada:
            self.vel_max = max(self.vel_max, vel)
            if vel > VEL_FRASE:
                self._decir_frase(fase)
        # equilibrio: se inclina hacia atrás del movimiento; la aceleración le da el empujón
        th_eq = max(-22.0, min(22.0, -self.vx / (40.0 * self.escala))) if self.agarrada else 0.0
        rig, amort = (45.0, 4.0) if self.agarrada else (30.0, 2.6)
        alfa = -rig * (self.theta - th_eq) - amort * self.omega - 260.0 * ax
        self.omega += alfa * dt
        self.theta = max(-30.0, min(30.0, self.theta + self.omega * dt))
        if not self.agarrada and abs(self.theta) < 0.05 and abs(self.omega) < 0.05:
            self.theta = self.omega = 0.0
        # vertical: al subir/bajar la falda y el pelo se levantan (física por BodyAngleY)
        self.cuelga_y = suave(self.cuelga_y, max(-10.0, min(10.0, self.vy / (90.0 * self.escala) + ay * 30)), 0.35)
        self.sorpresa = 1.0 if self.agarrada else suave(self.sorpresa, 0.0, min(1.0, dt * 3))
        rebote = 0.0
        if self.rebote_t is not None:
            tr = ahora - self.rebote_t
            if tr < 1.3:
                rebote = math.exp(-4.0 * tr) * math.cos(tr * 13.0)     # aterriza, se hunde y rebota
            else:
                self.rebote_t = None

        for f in self.mezcla:
            self.mezcla[f] = suave(self.mezcla[f], 1.0 if f == fase else 0.0, min(1.0, dt * 5))
        esc, pen, hab, can, car = (self.mezcla[k] for k in ('escuchando', 'pensando', 'hablando', 'cantando', 'cargando'))
        self.tsun = suave(self.tsun, 1.0 if self.tsundere else 0.0, min(1.0, dt * 2))

        if mo.IsMotionFinished():
            try:
                mo.StartRandomMotion('Idle', 1)
            except Exception:
                pass

        # mirada hacia el puntero cuando está cerca
        cxp, cyp = self._cursor()
        cx, cy = x + self.w / 2, y + self.h * 0.18
        dx, dy = (cxp - cx) / (self.w * 3), (cyp - cy) / (self.w * 3)
        cerca = math.hypot(dx, dy) < 1.5 and not self.agarrada
        mx = max(-1, min(1, dx)) if cerca else 0.0
        my = max(-1, min(1, -dy)) if cerca else 0.0
        self.mira_x = suave(self.mira_x, mx * (1 - pen), 0.15)
        self.mira_y = suave(self.mira_y, my * (1 - pen), 0.15)

        e = self._efecto_gesto(ahora)
        # pesos de las actividades (suaves)
        k5 = min(1.0, dt * 5)
        self.sent = suave(self.sent, 1.0 if self.sentada else 0.0, k5)
        self.dorm = suave(self.dorm, 1.0 if self.dormida_hasta is not None else 0.0, min(1.0, dt * 2))
        self.cam = suave(getattr(self, 'cam', 0.0), 1.0 if self.caminando else 0.0, min(1.0, dt * 6))
        musica = self.medidor.musica() if self.aj.get('actividades', True) else 0.0
        self.musica_suave = suave(self.musica_suave, musica, 0.1)
        bailar = ((self.musica_suave > 0.03 or ahora < self.baile_prueba) and fase in (None, 'esperando') and self.dormida_hasta is None
                  and not self.caminando and not self.agarrada)
        self.baile = suave(self.baile, 1.0 if bailar else 0.0, min(1.0, dt * 1.5))
        fase_paso = self.paso * math.pi                               # medio ciclo por paso
        bob = (0.5 - 0.5 * math.cos(2 * math.pi * (self.paso % 1.0))) * self.cam   # sube a mitad del paso
        bt = t * 2 * math.pi * 0.95                                    # ~114 pulsos por minuto

        # 1) movimientos del modelo
        mo.LoadParameters()
        movio = mo.UpdateMotion(dt)
        mo.SaveParameters()

        # 2) cuerpo y cabeza (antes de la física, para que el pelo, la falda y la corbata reaccionen)
        mic = self.nivel_estado if fase == 'escuchando' else 0.0
        th, sp = self.theta, self.sorpresa
        lucha = sp * math.sin(t * 13.0)             # agarrada: patalea con los brazos
        S = self._sumar
        S(mo, 'ParamAngleX', self.mira_x * 18 + max(-25, min(25, -self.vx / (55.0 * self.escala))))
        S(mo, 'ParamAngleY', self.mira_y * 12 + pen * 8 + hab * self.boca * 6 * math.sin(t * 9)
          + self.cuelga_y * 0.8 - rebote * 10)
        S(mo, 'ParamAngleZ', th * 1.3 + esc * 9 + pen * -7 + can * 9 * math.sin(t * 2.4) + car * 4 * math.sin(t * 0.8))
        S(mo, 'ParamBodyAngleX', max(-10, min(10, -self.vx / (110.0 * self.escala))) + esc * 4
          + can * 5 * math.sin(t * 2.4 + 0.6) + lucha * 3)
        S(mo, 'ParamBodyAngleY', self.cuelga_y - rebote * 10)
        S(mo, 'ParamBodyAngleZ', th * 0.9 + can * 4 * math.sin(t * 1.2) + car * 2 * math.sin(t * 0.8) - lucha * 2)
        if sp > 0.01:
            mo.SetParamById('ParamArmL', max(-1, min(1, 0.6 + 0.4 * lucha)), sp)
            mo.SetParamById('ParamArmR', max(-1, min(1, 0.6 - 0.4 * lucha)), sp)
        cam, sen, dor, bai = self.cam, self.sent, self.dorm, self.baile
        if cam > 0.01:            # caminar: cabeza y cuerpo hacia donde va, paso con balanceo y brazos
            sw = math.sin(fase_paso)                 # alterna izquierda/derecha en cada paso
            S(mo, 'ParamAngleX', 12 * self.dir * cam)
            S(mo, 'ParamBodyAngleX', 5 * self.dir * cam)
            S(mo, 'ParamBodyAngleZ', 4 * sw * cam)
            S(mo, 'ParamAngleZ', -1.5 * sw * cam)     # la cabeza compensa: queda estable
            S(mo, 'ParamBodyAngleY', -2.5 * (1 - bob) * cam)
            mo.SetParamById('ParamArmL', 0.5 * sw, cam)
            mo.SetParamById('ParamArmR', -0.5 * sw, cam)
        if sen > 0.01:            # sentada: manos al regazo, un poco inclinada, balanceo de "piernas"
            S(mo, 'ParamBodyAngleY', -4 * sen)
            S(mo, 'ParamAngleY', -5 * sen)
            S(mo, 'ParamBodyAngleZ', 1.5 * math.sin(t * 1.6) * sen)
            S(mo, 'ParamBodyAngleX', 2.0 * math.sin(t * 0.9) * sen)
            mo.SetParamById('ParamArmL', -1.0, sen)
            mo.SetParamById('ParamArmR', -1.0, sen)
        if dor > 0.01:            # dormitando: cabeza caída que cabecea, respiración lenta
            S(mo, 'ParamAngleY', (-16 + 3 * math.sin(t * 0.7)) * dor)
            S(mo, 'ParamAngleZ', 10 * dor)
            S(mo, 'ParamBodyAngleY', -3 * dor + 2 * math.sin(t * 1.1) * dor)
            mo.SetParamById('ParamArmL', -0.8, dor)
            mo.SetParamById('ParamArmR', -0.8, dor)
        if bai > 0.01:            # suena música: baila suave al ritmo
            nivel_m = min(1.0, self.musica_suave * 3)
            S(mo, 'ParamBodyAngleZ', 5 * math.sin(bt) * bai)
            S(mo, 'ParamAngleZ', 8 * math.sin(bt + 0.5) * bai)
            S(mo, 'ParamAngleX', 8 * math.sin(bt / 2) * bai)
            S(mo, 'ParamBodyAngleY', 3 * abs(math.sin(bt)) * bai * (0.5 + nivel_m))
            mo.SetParamById('ParamArmL', 0.5 * math.sin(bt), bai)
            mo.SetParamById('ParamArmR', -0.5 * math.sin(bt), bai)
        self._aplicar_gesto(mo, e, cara=False)

        # 3) respiración, parpadeo y física del modelo
        mo.UpdateBreath(dt)
        if not movio:                 # como en el SDK oficial: el parpadeo automático solo sin movimiento
            mo.UpdateBlink(dt)
        mo.UpdatePhysics(dt)
        mo.UpdatePose(dt)

        # 4) cara
        mo.AddParamById('ParamEyeBallX', self.mira_x * 0.7 + pen * -0.6)
        mo.AddParamById('ParamEyeBallY', self.mira_y * 0.6 + pen * 0.7)
        mo.AddParamById('ParamBrowLY', esc * (0.5 + mic * 0.5) + pen * -0.3)
        mo.AddParamById('ParamBrowRY', esc * (0.5 + mic * 0.5) + pen * 0.4)
        mo.SetParamById('ParamMouthOpenY', max(self.boca, esc * 0.08 + mic * 0.15))
        mo.SetParamById('ParamMouthForm', 0.4 + can * 0.4 + esc * 0.3 - pen * 0.6)
        if can > 0.01:
            mo.AddParamById('ParamEyeLSmile', can * 0.7)
            mo.AddParamById('ParamEyeRSmile', can * 0.7)
        if car > 0.01:          # cargando: ojos somnolientos
            for ojo in ('ParamEyeLOpen', 'ParamEyeROpen'):
                mo.SetParamById(ojo, mo.GetParamValueById(ojo) * (1 - car * 0.55))
        # escuchando / pensando / hablando: ojos abiertos con parpadeo propio
        atento = min(1.0, esc + pen + hab * 0.7)
        if atento > 0.01:
            if t > self.proximo_parpadeo:
                self.proximo_parpadeo = t + random.uniform(2.5, 5.0)
            abierto = 0.0 if self.proximo_parpadeo - t < 0.12 else 1.0
            for ojo in ('ParamEyeLOpen', 'ParamEyeROpen'):
                mo.SetParamById(ojo, abierto, atento)
            for s in ('ParamEyeLSmile', 'ParamEyeRSmile'):
                mo.SetParamById(s, 0.0, atento * (1 - can))
        # tsundere: cejas enojadas, mejillas rojas y trompita (más suave mientras habla)
        ts = self.tsun * (1 - sp)
        if ts > 0.01:
            self._cejas_enojo(mo, ts * 0.7)
            mo.SetParamById('ParamCheek', max(mo.GetParamValueById('ParamCheek'), 0.55), ts)
            if self.boca < 0.05:
                mo.SetParamById('ParamMouthForm', -0.5, ts * 0.8)
        if bai > 0.01:            # tararea: ojos sonrientes y boquita que se mueve con la música
            for o in ('ParamEyeLSmile', 'ParamEyeRSmile'):
                mo.SetParamById(o, 1.0, 0.7 * bai)
            if self.boca < 0.05:
                mo.SetParamById('ParamMouthOpenY', 0.12 + 0.15 * abs(math.sin(bt * 2)), bai)
                mo.SetParamById('ParamMouthForm', 1.0, bai)
        if dor > 0.01:            # dormida: ojos cerrados, boca relajada
            for o in ('ParamEyeLOpen', 'ParamEyeROpen'):
                mo.SetParamById(o, 0.0, dor)
            for o in ('ParamEyeLSmile', 'ParamEyeRSmile'):
                mo.SetParamById(o, 0.0, dor)
            mo.SetParamById('ParamMouthOpenY', 0.05, dor)
            mo.SetParamById('ParamMouthForm', 0.2, dor)
            mo.SetParamById('ParamCheek', 0.3, dor)
        if cam > 0.01:
            mo.AddParamById('ParamEyeBallX', 0.6 * self.dir * cam)
        self._aplicar_gesto(mo, e, cara=True)
        # agarrada: ojos muy abiertos, cejas arriba, boca en "o"
        if sp > 0.01:
            for ojo in ('ParamEyeLOpen', 'ParamEyeROpen'):
                mo.SetParamById(ojo, mo.GetParamMaxById(ojo), sp)
            for s in ('ParamEyeLSmile', 'ParamEyeRSmile'):
                mo.SetParamById(s, 0.0, sp)
            for lado in ('L', 'R'):
                mo.SetParamById('ParamBrow%sY' % lado, 1.0, sp)
                mo.SetParamById('ParamBrow%sAngle' % lado, 0.6, sp)
            mo.SetParamById('ParamMouthOpenY', max(1.0, self.boca), sp)
            mo.SetParamById('ParamMouthForm', -1.0, sp)
            mo.SetParamById('ParamCheek', 0.5, sp)

        # el dibujo casi no se rota: lo que se mueve es el cuerpo. Solo un saltito al aterrizar / celebrar.
        salto = e.get('salto', (0.0,))[0]
        mo.Rotate(th * 0.15)
        mo.SetOffset(0.0, -0.02 + max(0.0, rebote) * 0.025 + salto * 0.03 + bob * 0.007)
        mo.SetScale(0.95)

        self.render.dibujar(self.lienzo.pixeles)
        # "!" de sorpresa (agarrada o susto) y rayitas de sonrojo (vergüenza / hmph)
        susto = sp
        rubor = 0.0
        if self.gesto:
            nombre_g = self.gesto[0]
            if nombre_g == 'susto':
                susto = max(susto, e.get('ParamMouthOpenY', (0, 0, 0))[2])
            elif nombre_g in ('verguenza', 'hmph'):
                rubor = e.get('ParamCheek', (0, 0, 0))[2]
        if susto > 0.05:
            sal = 1.0 - min(1.0, (ahora - self.t_agarre) * 6) if self.agarrada else 0.0
            pegar(self.lienzo.pixeles, self.efectos['!'], self.w * 0.68, self.h * 0.02 - sal * 8, min(1.0, susto))
        if self.dorm > 0.3:             # zZz que suben desde la cabeza
            for i, (k, fase_z) in enumerate((('z1', 0.0), ('z2', 0.5), ('z1', 0.25))):
                ciclo = ((t * 0.45) + fase_z + i * 0.13) % 1.0
                op = math.sin(math.pi * ciclo) * self.dorm
                pegar(self.lienzo.pixeles, self.efectos[k], self.w * (0.62 + 0.18 * ciclo + 0.04 * i),
                      self.h * (0.12 - 0.12 * ciclo), op)
        if rubor > 0.05:
            ef = self.efectos['///']
            for fx in (0.39, 0.56):
                pegar(self.lienzo.pixeles, ef, self.w * fx, self.h * 0.155, min(1.0, rubor))
        self._presentar()

    def _presentar(self):
        tam = SIZE(self.w, self.h)
        origen = wt.POINT(0, 0)
        mezcla = BLENDFUNCTION(0, 0, 255, 1)          # AC_SRC_OVER, alfa por pixel
        destino = None
        if self.mover_a is not None:                   # mover y dibujar en el mismo paso
            destino = ctypes.byref(wt.POINT(*self.mover_a))
        hdc = user32.GetDC(None)
        try:
            user32.UpdateLayeredWindow(self.hwnd, hdc, destino, ctypes.byref(tam), self.lienzo.hdc,
                                       ctypes.byref(origen), 0, ctypes.byref(mezcla), 2)   # ULW_ALPHA
        finally:
            user32.ReleaseDC(None, hdc)
        self.mover_a = None


def main():
    h = tomar_instancia()
    if h is None:
        return
    try:
        a = Avatar()
        log('avatar iniciado', a.w, a.h)
        a.root.mainloop()
    except Exception as e:
        import traceback
        log('error', traceback.format_exc())
        raise


if __name__ == '__main__':
    main()
