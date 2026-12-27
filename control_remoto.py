"""Teclado y mouse desde la app del celular (02-12, pedido explícito del usuario; QUINTA excepción de CLAUDE.md).

El usuario usa el celular como touchpad y teclado inalámbrico del PC, por la red de la casa o por Tailscale. Es ÉL
quien mueve y escribe: Claude solo transmite lo que llega de la app. Claude/Claude NUNCA usa esto (el guardia prohíbe a
todo `claude -p` tocar este módulo, SendInput, keybd_event y mouse_event).

Cómo funciona:
 1. La app abre una SESIÓN (POST /control/abrir, firmado con la clave HMAC del celular). Si el celular tiene la
 huella registrada en el PC (huella_celular.py), se abre con un desafío de huella de un solo uso verificado aquí;
 si no, con la huella/PIN propio de la app (como las Consolas) y SOLO desde el Wi-Fi de la casa. Desde fuera de la
 casa (Tailscale) siempre hace falta la huella registrada.
 2. Con la sesión abierta, la app se conecta por WebSocket (GET /control/ws, firmado) y manda lo que hace el dedo,
 agrupado (~60 por segundo como mucho): {"m": [dx, dy]} mover, {"c": "izq|der|medio", "a": "clic|doble|abajo|
 arriba"} clic, {"r": n, "h": n} rueda, {"t": "texto"} escribir (Unicode: ñ, tildes, japonés), {"k": "enter"}
 tecla, {"x": "ctrl+c"} combinación, {"p": 1} sigo aquí, {"fin": 1} terminar.
 3. Aquí se inyecta con SendInput (user32): mouse relativo, botones, rueda, texto con KEYEVENTF_UNICODE y teclas de
 una lista fija. Nada de Ctrl+Alt+Supr (Windows no lo deja) ni combinaciones fuera de la lista.
 4. La sesión se cierra sola tras INACTIVIDAD_S (5 min) sin usarla, con "Terminar" en la app o si se abre un JUEGO
 (antitrampas: Vanguard, NCGuard de AION2, EasyAntiCheat, BattlEye... detectan el mouse simulado; 28-10).

Registro: informes\\control_remoto.log, SOLO inicio/fin, quién, desde dónde y cuántos movimientos/clics/teclas
(nunca lo que se escribió, por privacidad).
Config: `control_remoto_celular` (true) y `control_remoto_fuera_casa` (true).
Detalle: docs\\HISTORIAL_TECNICO.md "Teclado y mouse desde el celular (02-12, app 1.34)".
Prueba: pruebas\\prueba_control_remoto.py (SendInput simulado: nunca mueve el mouse real).
"""
import os
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(BASE, 'informes', 'control_remoto.log')
LOG_MAX = 512 * 1024
INACTIVIDAD_S = 300            # sin usarla 5 min -> se cierra (hay que volver a confirmar)
JUEGO_CADA_S = 5               # cada cuánto se vuelve a mirar si hay un juego abierto (con la sesión viva)
MOVER_MAX = 1500               # px por mensaje como mucho (un dedo rápido no pasa de unos cientos)
RUEDA_MAX = 15                 # "muescas" por mensaje
TEXTO_MAX = 500                # caracteres por mensaje
MENSAJES_POR_S = 150           # tope de mensajes por segundo (lo demás se descarta)
# Control remoto: exige PIN o huella de la app (no se usa sin clave). Sin bloqueo por juego.
# control_remoto_sin_clave false = siempre pide PIN/huella.
DEFECTOS = {'control_remoto_celular': True, 'control_remoto_fuera_casa': True,
            'control_remoto_bloquea_juego': False, 'control_remoto_sin_clave': False}

MSG_JUEGO = 'Con un juego abierto no puedo mover el mouse (el antitrampas lo detecta).'

# antitrampas que solo corren con el juego abierto (Vanguard "vgc" corre siempre y no sirve para saberlo)
ANTITRAMPAS = re.compile(r'^(easyanticheat(_eos)?|eac_?launcher|beservice(_x64)?|ncguard\w*|gameguard\w*|gamemon(64)?|'
                         r'xigncode\w*|x3|ace-?base|sguard(64)?|anticheatexpert\w*)$', re.I)

# ------------------------------------------------------------------ SendInput (user32)
INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004
MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP = 0x0008, 0x0010
MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP = 0x0020, 0x0040
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x0001, 0x0002, 0x0004
WHEEL_DELTA = 120

BOTONES = {'izq': (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
           'der': (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
           'medio': (MOUSEEVENTF_MIDDLEDOWN, MOUSEEVENTF_MIDDLEUP)}

# teclas sueltas permitidas: nombre -> (código virtual, extendida)
TECLAS = {'enter': (0x0D, False), 'borrar': (0x08, False), 'suprimir': (0x2E, True), 'tab': (0x09, False),
          'esc': (0x1B, False), 'espacio': (0x20, False), 'arriba': (0x26, True), 'abajo': (0x28, True),
          'izquierda': (0x25, True), 'derecha': (0x27, True), 'inicio': (0x24, True), 'fin': (0x23, True),
          'repag': (0x21, True), 'avpag': (0x22, True), 'win': (0x5B, True), 'f5': (0x74, False),
          'f11': (0x7A, False), 'vol_mas': (0xAF, True), 'vol_menos': (0xAE, True), 'silencio': (0xAD, True),
          'play': (0xB3, True)}
MODIFICADORES = {'ctrl': (0x11, False), 'alt': (0x12, False), 'shift': (0x10, False), 'win': (0x5B, True)}
# combinaciones permitidas (nada que cierre cosas sin mirar ni Ctrl+Alt+Supr, que Windows igual no deja)
COMBOS = {'ctrl+c': ('ctrl', 'c'), 'ctrl+v': ('ctrl', 'v'), 'ctrl+x': ('ctrl', 'x'), 'ctrl+z': ('ctrl', 'z'),
          'ctrl+y': ('ctrl', 'y'), 'ctrl+a': ('ctrl', 'a'), 'ctrl+f': ('ctrl', 'f'), 'ctrl+t': ('ctrl', 't'),
          'ctrl+tab': ('ctrl', 'tab'), 'ctrl+shift+tab': ('ctrl', 'shift', 'tab'), 'alt+tab': ('alt', 'tab'),
          'alt+izquierda': ('alt', 'izquierda'), 'win+d': ('win', 'd'), 'win+l': ('win', 'l'),
          'win+tab': ('win', 'tab'), 'win+e': ('win', 'e'), 'win+v': ('win', 'v'), 'win+shift+s': ('win', 'shift', 's')}


def _vk_de(nombre):
    """(vk, extendida) de una tecla de la lista o de una letra a-z."""
    if nombre in TECLAS:
        return TECLAS[nombre]
    if nombre in MODIFICADORES:
        return MODIFICADORES[nombre]
    if len(nombre) == 1 and 'a' <= nombre <= 'z':
        return ord(nombre.upper()), False
    raise ValueError('tecla no permitida')


class SendInput:
    """Envía entradas reales con user32.SendInput. Cada entrada: ('m', dx, dy, flags, datos) o ('k', vk, scan, flags).
 Las pruebas usan otro objeto con el mismo enviar(lista) (nunca este)."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        ULONG_PTR = ctypes.c_size_t

        class KEYBDINPUT(ctypes.Structure):
            _fields_ = [('wVk', wintypes.WORD), ('wScan', wintypes.WORD), ('dwFlags', wintypes.DWORD),
                        ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]

        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [('dx', wintypes.LONG), ('dy', wintypes.LONG), ('mouseData', wintypes.DWORD),
                        ('dwFlags', wintypes.DWORD), ('time', wintypes.DWORD), ('dwExtraInfo', ULONG_PTR)]

        class HARDWAREINPUT(ctypes.Structure):
            _fields_ = [('uMsg', wintypes.DWORD), ('wParamL', wintypes.WORD), ('wParamH', wintypes.WORD)]

        class _U(ctypes.Union):
            _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT), ('hi', HARDWAREINPUT)]

        class INPUT(ctypes.Structure):
            _fields_ = [('type', wintypes.DWORD), ('u', _U)]

        self.KEYBDINPUT, self.MOUSEINPUT, self.INPUT = KEYBDINPUT, MOUSEINPUT, INPUT
        self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        self.user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
        self.user32.SendInput.restype = wintypes.UINT

    def enviar(self, entradas):
        if not entradas:
            return 0
        arr = (self.INPUT * len(entradas))()
        for i, e in enumerate(entradas):
            if e[0] == 'm':
                arr[i].type = INPUT_MOUSE
                arr[i].u.mi = self.MOUSEINPUT(int(e[1]), int(e[2]), int(e[4]) & 0xFFFFFFFF, int(e[3]), 0, 0)
            else:
                arr[i].type = INPUT_KEYBOARD
                arr[i].u.ki = self.KEYBDINPUT(int(e[1]), int(e[2]), int(e[3]), 0, 0)
        return self.user32.SendInput(len(entradas), arr, self.ctypes.sizeof(self.INPUT))


class Inyector:
    """Traduce los mensajes de la app a entradas. `enviar(lista)` = SendInput real o el simulado de las pruebas."""

    def __init__(self, enviar=None):
        self._enviar = enviar
        self.apretados = set()            # botones abajo (para soltarlos siempre al cerrar)
        self.resto_rueda = [0.0, 0.0]

    def enviar(self, entradas):
        if self._enviar is None:
            self._enviar = SendInput().enviar
        return self._enviar(entradas)

    # --- mouse
    def mover(self, dx, dy):
        dx = max(-MOVER_MAX, min(MOVER_MAX, int(round(float(dx)))))
        dy = max(-MOVER_MAX, min(MOVER_MAX, int(round(float(dy)))))
        if dx or dy:
            self.enviar([('m', dx, dy, MOUSEEVENTF_MOVE, 0)])
        return 'mov'

    def boton(self, cual, accion='clic'):
        if cual not in BOTONES:
            raise ValueError('botón no válido')
        abajo, arriba = BOTONES[cual]
        if accion == 'abajo':
            self.apretados.add(cual)
            self.enviar([('m', 0, 0, abajo, 0)])
        elif accion == 'arriba':
            self.apretados.discard(cual)
            self.enviar([('m', 0, 0, arriba, 0)])
        elif accion in ('clic', 'doble'):
            self.apretados.discard(cual)
            veces = 2 if accion == 'doble' else 1
            self.enviar([('m', 0, 0, f, 0) for _ in range(veces) for f in (abajo, arriba)])
        else:
            raise ValueError('acción de botón no válida')
        return 'clic'

    def rueda(self, v=0, h=0):
        """v/h en muescas (pueden venir con decimales: se acumulan). Positivo = arriba / derecha."""
        entradas = []
        for i, (val, flag) in enumerate(((v, MOUSEEVENTF_WHEEL), (h, MOUSEEVENTF_HWHEEL))):
            try:
                val = max(-RUEDA_MAX, min(RUEDA_MAX, float(val or 0)))
            except (TypeError, ValueError):
                val = 0.0
            self.resto_rueda[i] += val * WHEEL_DELTA
            n = int(self.resto_rueda[i])
            if n:
                self.resto_rueda[i] -= n
                entradas.append(('m', 0, 0, flag, n))
        if entradas:
            self.enviar(entradas)
        return 'rueda'

    def soltar_todo(self):
        for cual in list(self.apretados):
            try:
                self.enviar([('m', 0, 0, BOTONES[cual][1], 0)])
            except Exception:
                pass
        self.apretados.clear()

    # --- teclado
    @staticmethod
    def _tecla(vk, ext, arriba=False):
        return ('k', vk, 0, (KEYEVENTF_EXTENDEDKEY if ext else 0) | (KEYEVENTF_KEYUP if arriba else 0))

    def texto(self, t):
        t = str(t or '')[:TEXTO_MAX]
        entradas = []
        for ch in t.replace('\r\n', '\n'):
            if ch == '\n':
                entradas += [self._tecla(0x0D, False), self._tecla(0x0D, False, True)]
                continue
            if ch == '\t':
                entradas += [self._tecla(0x09, False), self._tecla(0x09, False, True)]
                continue
            if ord(ch) < 0x20 or ord(ch) == 0x7F:
                continue
            b = ch.encode('utf-16-le')               # fuera del BMP (emojis) = 2 unidades (par sustituto)
            for k in range(0, len(b), 2):
                u = b[k] | (b[k + 1] << 8)
                entradas += [('k', 0, u, KEYEVENTF_UNICODE), ('k', 0, u, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP)]
        if entradas:
            self.enviar(entradas)
        return len(t)

    def tecla(self, nombre):
        nombre = str(nombre or '').lower()
        if nombre not in TECLAS:
            raise ValueError('tecla no permitida')
        vk, ext = TECLAS[nombre]
        self.enviar([self._tecla(vk, ext), self._tecla(vk, ext, True)])
        return 'tecla'

    def combo(self, nombre):
        nombre = str(nombre or '').lower().replace(' ', '')
        if nombre not in COMBOS:
            raise ValueError('combinación no permitida')
        partes = [_vk_de(p) for p in COMBOS[nombre]]
        entradas = [self._tecla(vk, ext) for vk, ext in partes]
        entradas += [self._tecla(vk, ext, True) for vk, ext in reversed(partes)]
        self.enviar(entradas)
        return 'tecla'

    # --- un mensaje de la app
    def aplicar(self, d):
        """Aplica un mensaje {"m"|"c"|"r"|"t"|"k"|"x": ...}. Devuelve (tipo, cantidad) para los contadores."""
        if not isinstance(d, dict):
            raise ValueError('mensaje no válido')
        hecho = []
        if 'm' in d:
            m = d['m']
            if not (isinstance(m, (list, tuple)) and len(m) == 2):
                raise ValueError('movimiento no válido')
            self.mover(m[0], m[1])
            hecho.append(('movimientos', 1))
        if 'r' in d or 'h' in d:
            self.rueda(d.get('r', 0), d.get('h', 0))
            hecho.append(('rueda', 1))
        if 'c' in d:
            self.boton(str(d['c']), str(d.get('a') or 'clic'))
            hecho.append(('clics', 1))
        if 't' in d:
            hecho.append(('caracteres', self.texto(d['t'])))
        if 'k' in d:
            self.tecla(d['k'])
            hecho.append(('teclas', 1))
        if 'x' in d:
            self.combo(d['x'])
            hecho.append(('teclas', 1))
        return hecho


# ------------------------------------------------------------------ juegos
def juego_abierto(cfg=None):
    """Nombre del juego (o antitrampas) abierto, o None. Mira solo nombres/rutas de procesos (psutil)."""
    extra = list((cfg or {}).get('juegos_extra_exe') or [])
    try:
        import psutil
        import horas
        import modo_juego
    except Exception:
        return None
    for p in psutil.process_iter(['name', 'exe']):
        try:
            nombre = os.path.splitext((p.info.get('name') or '').lower())[0]
            if not nombre:
                continue
            if ANTITRAMPAS.match(nombre):
                return 'antitrampas %s' % nombre
            if horas.es_juego_exe(nombre, extra):
                return horas.nombre_juego(nombre)
            ruta = p.info.get('exe') or ''
            if ruta and modo_juego.es_juego(ruta, extra):
                return modo_juego._nombre(ruta)
        except Exception:
            continue
    return None


# ------------------------------------------------------------------ sesiones
class Gestor:
    """Una sola sesión a la vez (el celular del usuario).

 cfg() dict de config (control_remoto_celular, control_remoto_fuera_casa, juegos_extra_exe)
 juego() nombre del juego abierto o None (por defecto juego_abierto, con caché de JUEGO_CADA_S)
 inyector Inyector (las pruebas le pasan uno con SendInput simulado)
 reloj() hora (las pruebas la mueven)
 log claudia.log
 registro ruta del registro (informes\\control_remoto.log); None = no escribir
 """

    def __init__(self, cfg=None, juego=None, inyector=None, reloj=None, log=None, registro=LOG):
        self.cfg_f = cfg or (lambda: {})
        self.juego_f = juego
        self.inyector = inyector or Inyector()
        self.reloj = reloj or time.time
        self.log = log or (lambda *a, **k: None)
        self.registro = registro
        self.lock = threading.RLock()
        self.sesion = None
        self._juego_cache = (0.0, None)
        self._ventana = (0, 0)        # (segundo, mensajes en ese segundo)

    # --- config / permisos
    def cfg(self):
        try:
            c = self.cfg_f() if callable(self.cfg_f) else self.cfg_f
        except Exception:
            c = None
        return dict(DEFECTOS, **(c if isinstance(c, dict) else {}))

    def sin_clave(self):
        c = self.cfg()
        v = c.get('control_remoto_sin_clave') if isinstance(c, dict) else False
        return v is True or str(v).strip().lower() in ('1', 'true', 'si', 'sí')     # "false" como texto = no

    def juego(self, forzar=False):
        if not self.cfg().get('control_remoto_bloquea_juego'):
            self._juego_cache = (self.reloj(), None)
            return None                                  # 09-12: el juego ya no bloquea (ni se mira)
        ahora = self.reloj()
        t, j = self._juego_cache
        if not forzar and ahora - t < JUEGO_CADA_S:
            return j
        try:
            j = self.juego_f() if self.juego_f else juego_abierto(self.cfg())
        except Exception:
            j = None
        self._juego_cache = (ahora, j)
        return j

    def motivo_no(self, en_casa, forzar_juego=True):
        """'' si se puede usar ahora; si no, el motivo para mostrar en la app."""
        c = self.cfg()
        if not c.get('control_remoto_celular'):
            return 'El teclado y mouse desde el celular está apagado en el PC (control_remoto_celular).'
        if not en_casa and not c.get('control_remoto_fuera_casa'):
            return 'Fuera de la casa no se puede usar el teclado y mouse (control_remoto_fuera_casa).'
        if self.juego(forzar_juego):
            return MSG_JUEGO
        return ''

    # --- registro (sin lo escrito: solo inicio/fin y cantidades)
    def anotar(self, que, disp='', ip='', detalle=''):
        linea = '%s | %-9s | %-16s | ip %-15s | %s' % (time.strftime('%Y-%m-%d %H:%M:%S'), que, str(disp or '-')[:16],
                                                    str(ip or '-')[:15], detalle)
        try:
            if self.registro:
                os.makedirs(os.path.dirname(self.registro), exist_ok=True)
                if os.path.exists(self.registro) and os.path.getsize(self.registro) > LOG_MAX:
                    os.replace(self.registro, self.registro + '.1')
                with open(self.registro, 'a', encoding='utf-8') as f:
                    f.write(linea.rstrip() + '\n')
        except OSError:
            pass
        try:
            self.log('Teclado y mouse del celular: %s %s' % (que, detalle), 'g' if que in ('inicio', 'fin') else 'a')
        except Exception:
            pass

    # --- sesión
    def estado(self, disp=None):
        with self.lock:
            self._vencer()
            s = self.sesion
            return {'abierta': bool(s and (disp is None or s['disp'] == disp)),
                    'otro_celular': bool(s and disp is not None and s['disp'] != disp),
                    'quedan_s': int(max(0, INACTIVIDAD_S - (self.reloj() - s['ultimo']))) if s else 0,
                    'inactividad_s': INACTIVIDAD_S}

    def abrir(self, disp, nombre, ip, en_casa, via):
        """Abre la sesión (ya verificada: via = 'huella' o 'pin_app'). (código, dict)."""
        motivo = self.motivo_no(en_casa)
        if motivo:
            self.anotar('negado', nombre or disp, ip, motivo)
            return 403, {'error': motivo}
        if via == 'sin_clave' and not self.sin_clave():
            via = ''
        if via not in ('huella', 'pin_app', 'sin_clave'):
            return 403, {'error': 'Falta confirmar que eres tú.'}
        if not en_casa and via not in ('huella', 'sin_clave'):
            self.anotar('negado', nombre or disp, ip, 'fuera de la casa sin huella registrada')
            return 403, {'error': 'Fuera de la casa hace falta la huella registrada (Ajustes > Huella para lo delicado).'}
        with self.lock:
            self._vencer()
            if self.sesion is not None:
                self._cerrar('otra sesión nueva')
            ahora = self.reloj()
            self.sesion = {'disp': disp, 'nombre': nombre or disp, 'ip': ip, 'casa': bool(en_casa), 'via': via,
                           'inicio': ahora, 'ultimo': ahora, 'conexiones': 0,
                           'cuentas': {'movimientos': 0, 'clics': 0, 'rueda': 0, 'teclas': 0, 'caracteres': 0}}
        self.anotar('inicio', nombre or disp, ip, 'desde %s, confirmado con %s' % (
            'la casa' if en_casa else 'fuera (Tailscale)', {'huella': 'huella', 'sin_clave': 'solo la firma de la app (sin clave)'}.get(via, 'huella/PIN de la app')))
        return 200, {'ok': True, 'abierta': True, 'inactividad_s': INACTIVIDAD_S}

    def activa(self, disp):
        with self.lock:
            self._vencer()
            return self.sesion is not None and self.sesion['disp'] == disp

    def conectado(self, disp, ip=None):
        """El WebSocket de la sesión se (re)conectó. 02-12 noche: también anota por qué IP (casa / Tailscale)."""
        with self.lock:
            if self.sesion is not None and self.sesion['disp'] == disp:
                self.sesion['conexiones'] += 1
                if ip:
                    self.sesion.setdefault('ips', set()).add(str(ip)[:45])

    def _vencer(self):
        s = self.sesion
        if s is not None and self.reloj() - s['ultimo'] > INACTIVIDAD_S:
            self._cerrar('%d min sin usarlo' % (INACTIVIDAD_S // 60))

    def _cerrar(self, motivo):
        s, self.sesion = self.sesion, None
        try:
            self.inyector.soltar_todo()
        except Exception:
            pass
        if s is None:
            return False
        c = s['cuentas']
        ips = sorted(s.get('ips') or ())
        self.anotar('fin', s['nombre'], s['ip'], '%s | %d s | %d movimientos, %d clics, %d rueda, %d teclas, %d '
                    'caracteres | %d conexiones%s' % (motivo, int(self.reloj() - s['inicio']), c['movimientos'],
                                                      c['clics'], c['rueda'], c['teclas'], c['caracteres'],
                                                      s['conexiones'],
                                                      ' (por %s)' % ', '.join(ips) if len(ips) > 1 else ''))
        return True

    def cerrar(self, disp=None, motivo='terminada en la app'):
        with self.lock:
            if self.sesion is None or (disp is not None and self.sesion['disp'] != disp):
                return False
            return self._cerrar(motivo)

    def revisar(self):
        """Lo llama el servidor cada pocos segundos con la sesión viva: vence por inactividad y corta con juego.
 Devuelve el motivo si la cerró ('' si sigue)."""
        with self.lock:
            if self.sesion is None:
                return ''
            if self.reloj() - self.sesion['ultimo'] > INACTIVIDAD_S:
                self._cerrar('%d min sin usarlo' % (INACTIVIDAD_S // 60))
                return 'Se cerró por %d minutos sin usarlo.' % (INACTIVIDAD_S // 60)
        j = self.juego(True)
        if j:
            with self.lock:
                if self.sesion is not None:
                    self._cerrar('juego abierto (%s)' % j)
                    return MSG_JUEGO
        if not self.cfg().get('control_remoto_celular'):
            self.cerrar(None, 'apagado en config')
            return 'Se apagó en el PC (control_remoto_celular).'
        return ''

    def mensaje(self, disp, d):
        """Un mensaje de la app por el WebSocket. (ok, texto_error, cerrar)."""
        with self.lock:
            self._vencer()
            s = self.sesion
            if s is None or s['disp'] != disp:
                return False, 'La sesión se cerró. Vuelve a conectar.', True
            ahora = self.reloj()
            if isinstance(d, dict) and d.get('fin'):
                self._cerrar('terminada en la app')
                return True, '', True
            if isinstance(d, dict) and d.get('p') and len(d) == 1:
                return True, '', False                     # "sigo aquí": no cuenta como uso
            seg = int(ahora)
            n = self._ventana[1] + 1 if self._ventana[0] == seg else 1
            self._ventana = (seg, n)
            if n > MENSAJES_POR_S:
                return False, '', False                    # demasiados: se descarta en silencio
        j = self._juego_cache[1]          # solo lo ya sabido (revisar() lo actualiza fuera del bucle cada 5 s)
        if j:
            with self.lock:
                self._cerrar('juego abierto (%s)' % j)
            return False, MSG_JUEGO, True
        try:
            hecho = self.inyector.aplicar(d)
        except (ValueError, TypeError, OverflowError) as e:
            return False, 'No entendí eso (%s).' % e, False
        except OSError:
            return False, 'Windows no dejó mandar eso.', False
        with self.lock:
            if self.sesion is not None and self.sesion['disp'] == disp:
                self.sesion['ultimo'] = ahora
                for k, n in hecho:
                    self.sesion['cuentas'][k] = self.sesion['cuentas'].get(k, 0) + int(n)
        return True, '', False
