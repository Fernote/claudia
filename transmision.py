"""transmision.py (29-10): modo transmisión automático.

Detecta que el usuario transmite o comparte pantalla y, mientras dure:
 - Claude (avatar3d, opción "Pantalla de Claude") pasa a la pantalla 2 si estaba en la 1 o en "ambas"; la burbuja y
 las ventanas propias de Claudia que estén en la principal pasan a la 2 (SetWindowPos, sin teclas).
 - pc.py (Claudia y pc_cli de Claude) lee tmp\\transmision_estado.json: las ventanas que abre Claude sin pantalla
 dicha van a la 2 (_tomar_pantalla_pedida); "en la pantalla 1" dicho igual manda. Las capturas se niegan
 (captura) y "mira mi pantalla" no fotografía la principal (captura_contexto).
 - No lee en voz alta mensajes de Discord (leer / menciones).
 - Avisa una vez "Modo transmisión activado" y al terminar "desactivado"; todo vuelve como estaba.

Cómo detecta (revisión liviana cada "transmision_cada_s" = 12 s, en un hilo aparte):
 - OBS (obs64.exe / Streamlabs): si obs-websocket responde (127.0.0.1:"obs_websocket_puerto" 4455, clave en
 "obs_websocket_clave" si tiene) usa el estado real (transmitiendo / grabando). Si no responde: con
 "transmision_obs_solo_proceso" (true) basta con que OBS esté abierto (OBS no deja ver si transmite sin websocket).
 - Reuniones: ventanas de Brave/Chrome/Edge "está compartiendo tu pantalla" (Meet y cualquier página), Teams
 ("Barra de control de uso compartido" / "Sharing control bar") y Zoom (barra de compartir). Heurística por
 título y clase de ventana ("transmision_reuniones", true).
 - Discord "En directo" (opcional, "transmision_discord" false): busca por UI Automation (solo lectura) el botón
 "Dejar de transmitir" / "Stop Streaming" en la ventana de Discord (si está minimizada no se ve).
 - Manual por voz: "estoy transmitiendo" (lo prende hasta que digas "ya no estoy transmitiendo").
Config: "modo_transmision_auto" (true). Prueba sin procesos reales: pruebas\\prueba_transmision.py.

03-12 (_antes_transmision_20261203) CLAUDE INVISIBLE EN CAPTURAS: el 03-12 el usuario tuvo que apagar Claudia para
que Claude no saliera en una reunión de Teams (cerró a Claude 9 s después de abrir Teams, antes de compartir: ninguna
detección alcanzaba; además Claude ya estaba en la pantalla 2 y mover no sirve si se comparte esa). Ahora Claudia
escribe tmp\\claude_invisible.json y avatar3d\\main.js pone setContentProtection (WDA_EXCLUDEFROMCAPTURE) a todas las
ventanas de Claude: el usuario la sigue viendo, pero NO sale en lo que se comparte (Teams, Meet, Zoom, Discord, OBS)
ni en capturas. Config "claude_invisible_capturas": "reunion" (por defecto: en modo transmisión, en una reunión del
calendario o con Teams/Zoom/Meet/Discord/WhatsApp... usando el micrófono = en llamada) | "transmision" (solo en
modo transmisión) | "siempre" | "nunca".
"""
import base64
import ctypes
import hashlib
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ESTADO = os.path.join(BASE, 'tmp', 'transmision_estado.json')
INVISIBLE = os.path.join(BASE, 'tmp', 'claude_invisible.json')      # 03-12: lo lee avatar3d\main.js cada 1 s
MODOS_INVISIBLE = ('reunion', 'transmision', 'siempre', 'nunca')
AJUSTES_AVATAR = os.path.join(BASE, 'avatar3d', 'ajustes.json')
VIGENCIA_S = 90            # el archivo de estado vale 90 s (si Claudia se cae, se apaga solo)
APAGAR_TRAS = 2            # revisiones seguidas sin transmisión para apagar (evita parpadeos)

EXE_OBS = {'obs64.exe', 'obs32.exe', 'obs.exe', 'streamlabs obs.exe', 'streamlabs desktop.exe', 'xsplit.core.exe'}
EXE_NAVEGADOR = {'brave.exe', 'chrome.exe', 'msedge.exe', 'opera.exe', 'firefox.exe', 'vivaldi.exe'}
EXE_TEAMS = {'ms-teams.exe', 'teams.exe', 'msteams.exe', 'ms-teams_modulehost.exe'}
EXE_ZOOM = {'zoom.exe'}
EXE_DISCORD = {'discord.exe', 'discordptb.exe', 'discordcanary.exe'}

# título de la barrita que Chromium muestra al compartir ("meet.google.com está compartiendo tu pantalla.")
RE_NAVEGADOR = re.compile(r'(esta compartiendo (?:tu |una |la |esta )?(?:pantalla|ventana|pestana)|'
                          r'is sharing (?:your |a |this )?(?:screen|window|tab)|estas presentando|you are presenting|'
                          r'you re presenting|compartiendo pantalla|sharing your screen)')
RE_TEAMS = re.compile(r'(sharing control bar|barra de control de uso compartido|estas compartiendo|you re sharing|'
                      r'you are sharing|compartiendo (?:tu |la )?pantalla|presentando|'
                      # 03-12: Teams nuevo (barra del presentador) y otros textos posibles
                      r'presenter toolbar|barra de herramientas del (?:moderador|presentador)|you re presenting|'
                      r'you are presenting|stop sharing|dejar de compartir|detener (?:el )?uso compartido)')
RE_ZOOM = re.compile(r'(you are screen sharing|estas compartiendo (?:la )?pantalla|screen sharing|'
                     r'compartir pantalla.*detener|stop share|dejar de compartir|sharing frame)')
CLASES_ZOOM = re.compile(r'(zpsharetoolbar|zpfloattoolbar|sharingframewindow|zpshareframe|zmsharetoolbar)', re.I)
RE_DISCORD_BOTON = re.compile(r'^(dejar de transmitir|detener (?:la )?transmision|terminar (?:la )?transmision|'
                              r'stop streaming|stop stream|dejar de compartir (?:la )?pantalla|stop sharing)')


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


# ------------------------------------------------------------------ voz
_PRE = r'^(?:(?:claude|claudio|claudia|claude|oye|ya|ahora|ojo)\s+)*'
RE_OFF = re.compile(r'\b(?:ya no (?:estoy|voy a estar|sigo) (?:transmitiendo|en vivo|en directo|en stream|stremeando|'
                    r'compartiendo (?:la )?pantalla)|termine (?:de transmitir|el stream|la transmision|el directo|'
                    r'de compartir)|deje de (?:transmitir|compartir)|se acabo el (?:stream|directo|en vivo)|'
                    r'(?:desactiva|apaga|quita|saca|sal del?)(?: el)? modo transmision|corte el (?:stream|directo))\b')
RE_ON = re.compile(r'\b(?:estoy (?:transmitiendo|en vivo|en directo|en stream|stremeando|streameando|compartiendo '
                   r'(?:la |mi )?pantalla)|voy a (?:transmitir|compartir (?:la |mi )?pantalla|hacer stream|estar en vivo)|'
                   r'(?:activa|prende|pon|ponte en|entra en|entra al?)(?: el)? modo transmision|empece (?:a transmitir|'
                   r'el stream|el directo))\b')
RE_ESTADO = re.compile(r'\b(?:(?:estas|esta|sigues|estamos) (?:en )?(?:el )?modo transmision|'
                       r'(?:esta|sigue) (?:activo|prendido|activado) el modo transmision|'
                       r'(?:sabes|crees) si estoy transmitiendo|(?:detectas|ves) que estoy transmitiendo|'
                       r'como esta el modo transmision)\b')


def entender(texto):
    """'on' | 'off' | 'estado' | None."""
    n = _norm(texto)
    if not n or len(n.split()) > 14:
        return None
    if RE_ESTADO.search(n):
        return 'estado'
    if RE_OFF.search(n):
        return 'off'
    if re.search(r'\b(?:no|nunca)\s+(?:estoy|voy a)\s+(?:transmitir|transmitiendo)\b', n):
        return 'off'
    if RE_ON.search(n) and not re.search(r'\b(?:cuando|si) (?:estoy|voy)\b', n):
        return 'on'
    return None


# ------------------------------------------------------------------ estado compartido (lo lee pc.py)
_CACHE = {'t': 0.0, 'v': False}


def guardar_estado(activo, fuentes=(), ruta=None):
    ruta = ruta or ESTADO
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump({'activo': bool(activo), 'fuentes': list(fuentes), 't': time.time()}, f, ensure_ascii=False)
        os.replace(tmp, ruta)
    except Exception:
        pass
    _CACHE.update(t=0.0)


def activo_guardado(ruta=None, cache_s=2.0):
    """True si Claudia dejó el modo transmisión activo hace menos de VIGENCIA_S (lo usan pc.py y pc_cli)."""
    ahora = time.time()
    if ruta is None and ahora - _CACHE['t'] < cache_s:
        return _CACHE['v']
    v = False
    try:
        with open(ruta or ESTADO, encoding='utf-8') as f:
            d = json.load(f)
        v = bool(d.get('activo')) and ahora - float(d.get('t', 0)) < VIGENCIA_S
    except Exception:
        v = False
    if ruta is None:
        _CACHE.update(t=ahora, v=v)
    return v


# ------------------------------------------------------------------ Windows (solo mirar)
def procesos():
    """Nombres (en minúscula) de los programas abiertos."""
    try:
        import psutil
        out = set()
        for p in psutil.process_iter(['name']):
            n = (p.info.get('name') or '').lower()
            if n:
                out.add(n)
        return out
    except Exception:
        return set()


def _exe_pid(pid, cache):
    if pid in cache:
        return cache[pid]
    import ctypes.wintypes as w
    k = ctypes.windll.kernel32
    exe = ''
    h = k.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if h:
        try:
            buf, tam = ctypes.create_unicode_buffer(520), w.DWORD(520)
            if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
                exe = os.path.basename(buf.value).lower()
        finally:
            k.CloseHandle(h)
    cache[pid] = exe
    return exe


def ventanas():
    """[(titulo, exe, clase, hwnd)] de las ventanas visibles de nivel superior."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    res, cache = [], {}

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(h, _):
        try:
            if not u.IsWindowVisible(h):
                return True
            largo = u.GetWindowTextLengthW(h)
            titulo = ''
            if largo:
                b = ctypes.create_unicode_buffer(largo + 1)
                u.GetWindowTextW(h, b, largo + 1)
                titulo = b.value
            c = ctypes.create_unicode_buffer(128)
            u.GetClassNameW(h, c, 128)
            pid = w.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(pid))
            res.append((titulo, _exe_pid(pid.value, cache), c.value, int(h or 0)))
        except Exception:
            pass
        return True
    try:
        u.EnumWindows(cada, 0)
    except Exception:
        pass
    return res


def monitores():
    """[{'trabajo': (l,t,r,b), 'principal': bool}] de las pantallas conectadas."""
    import ctypes.wintypes as w

    class INFO(ctypes.Structure):
        _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
    lista = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    def cada(hmon, hdc, rect, _):
        i = INFO()
        i.cbSize = ctypes.sizeof(INFO)
        if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(i)):
            r = i.rcWork
            lista.append({'trabajo': (r.left, r.top, r.right, r.bottom), 'principal': bool(i.dwFlags & 1)})
        return True
    try:
        ctypes.windll.user32.EnumDisplayMonitors(None, None, cada, 0)
    except Exception:
        pass
    lista.sort(key=lambda m: not m['principal'])
    return lista


def ventanas_propias(pid=None):
    """[(hwnd, (l,t,r,b))] de las ventanas visibles y no minimizadas de este proceso (burbuja de Claudia)."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    pid = pid or os.getpid()
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(h, _):
        try:
            p = w.DWORD()
            u.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u.IsWindowVisible(h) and not u.IsIconic(h):
                r = w.RECT()
                u.GetWindowRect(h, ctypes.byref(r))
                if r.right - r.left > 20 and r.bottom - r.top > 20:
                    res.append((int(h), (r.left, r.top, r.right, r.bottom)))
        except Exception:
            pass
        return True
    try:
        u.EnumWindows(cada, 0)
    except Exception:
        pass
    return res


def _dentro(rect, area):
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    return area[0] <= cx < area[2] and area[1] <= cy < area[3]


def posicion_en_secundaria(rect, mons):
    """(x, y) para llevar una ventana de la principal a la secundaria (misma posición relativa), o None."""
    prin = next((m for m in mons if m['principal']), None)
    sec = next((m for m in mons if not m['principal']), None)
    if prin is None or sec is None or not _dentro(rect, prin['trabajo']):
        return None
    pl, pt, pr, pb = prin['trabajo']
    sl, st, sr, sb = sec['trabajo']
    ancho, alto = rect[2] - rect[0], rect[3] - rect[1]
    fx = (rect[0] - pl) / max(1, (pr - pl) - ancho) if (pr - pl) > ancho else 0.0
    fy = (rect[1] - pt) / max(1, (pb - pt) - alto) if (pb - pt) > alto else 0.0
    fx, fy = min(max(fx, 0.0), 1.0), min(max(fy, 0.0), 1.0)
    x = sl + int(fx * max(0, (sr - sl) - ancho))
    y = st + int(fy * max(0, (sb - st) - alto))
    return x, y


def mover_ventana(hwnd, x, y):
    # SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_ASYNCWINDOWPOS (no espera al hilo de la burbuja)
    try:
        return bool(ctypes.windll.user32.SetWindowPos(hwnd, 0, int(x), int(y), 0, 0, 0x0001 | 0x0004 | 0x0010 | 0x4000))
    except Exception:
        return False


# ------------------------------------------------------------------ OBS por obs-websocket (v5)
def _obs_auth(clave, salt, challenge):
    secreto = base64.b64encode(hashlib.sha256((clave + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secreto + challenge).encode()).digest()).decode()


def obs_estado(puerto=4455, clave='', espera=2.0):
    """{'stream': bool, 'graba': bool} si obs-websocket respondió; 'clave' si pide una clave que no tengo; None si
 no responde (websocket apagado u OBS cerrado)."""
    import asyncio
    try:
        import aiohttp
    except Exception:
        return None

    async def pedir():
        tiempo = aiohttp.ClientTimeout(total=espera)
        async with aiohttp.ClientSession(timeout=tiempo) as s:
            async with s.ws_connect('ws://127.0.0.1:%d' % int(puerto), protocols=('obswebsocket.json',),
                                    timeout=espera) as ws:
                hola = json.loads((await ws.receive(timeout=espera)).data)
                ident = {'rpcVersion': 1, 'eventSubscriptions': 0}
                auth = (hola.get('d') or {}).get('authentication')
                if auth:
                    if not clave:
                        return 'clave'
                    ident['authentication'] = _obs_auth(clave, auth['salt'], auth['challenge'])
                await ws.send_str(json.dumps({'op': 1, 'd': ident}))
                r = await ws.receive(timeout=espera)
                if r.type != aiohttp.WSMsgType.TEXT or json.loads(r.data).get('op') != 2:
                    return 'clave'
                out = {}
                for i, tipo in enumerate(('GetStreamStatus', 'GetRecordStatus')):
                    await ws.send_str(json.dumps({'op': 6, 'd': {'requestType': tipo, 'requestId': str(i)}}))
                    while True:
                        m = json.loads((await ws.receive(timeout=espera)).data)
                        if m.get('op') == 7 and m['d'].get('requestId') == str(i):
                            out['stream' if i == 0 else 'graba'] = bool(
                                (m['d'].get('responseData') or {}).get('outputActive'))
                            break
                return out
    try:
        return asyncio.run(asyncio.wait_for(pedir(), espera + 1.0))
    except Exception:
        return None


def discord_en_directo():
    """True si la ventana de Discord muestra "Dejar de transmitir" (UI Automation, solo lectura)."""
    try:
        import discord_claude
        app = discord_claude.AppDiscord()
        hwnd = app.ventana()
        if not hwnd or app._minimizada(hwnd):
            return False
        return any(RE_DISCORD_BOTON.match(nom or '') for nom, _ in app._botones(hwnd, intentos=1))
    except Exception:
        return False


def llamada_real():
    """03-12: familia de la app de llamadas con el micrófono abierto ('' = ninguna), Discord incluido (para esconder a
 Claude de lo que se comparte basta con estar en llamada). Usa silencio_reuniones (registro + sesiones WASAPI)."""
    try:
        import silencio_reuniones as S
        entradas = S.leer_registro()
        if not any(e.get('en_uso') for e in entradas):
            entradas = S.leer_sesiones_mic()
        if not any(e.get('en_uso') for e in entradas):
            return ''
        return S.en_llamada(entradas, S.procesos_vivos(), discord=True)
    except Exception:
        return ''


def guardar_invisible(activo, motivo='', ruta=None):
    """03-12: tmp\\claude_invisible.json -> avatar3d\\main.js (setContentProtection en todas las ventanas de Claude)."""
    ruta = ruta or INVISIBLE
    try:
        import archivo_seguro
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        archivo_seguro.escribir_json(ruta, {'activo': bool(activo), 'motivo': str(motivo or '')[:120],
                                            't': time.time()})
        return True
    except Exception:
        return False


def afinidad_propias(invisible):
    """03-12: las ventanas de ESTE proceso (burbuja Tk de Claudia) fuera de capturas: SetWindowDisplayAffinity
 WDA_EXCLUDEFROMCAPTURE (0x11) / WDA_NONE (0). Solo ventanas propias (Windows no deja tocar las de otro)."""
    n = 0
    for hwnd, _rect in ventanas_propias():
        try:
            if ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x11 if invisible else 0):
                n += 1
        except Exception:
            pass
    return n


def invisible_guardado(ruta=None):
    try:
        with open(ruta or INVISIBLE, encoding='utf-8') as f:
            return bool(json.load(f).get('activo'))
    except Exception:
        return False


# ------------------------------------------------------------------ detector
class Detector:
    """Junta las señales. Todas las funciones se pueden cambiar por otras de mentira (pruebas)."""

    def __init__(self, cfg=None, procesos_f=None, ventanas_f=None, obs_f=None, discord_f=None, llamada_f=None):
        self.cfg = cfg or (lambda k, d=None: d)
        self.procesos_f = procesos_f or procesos
        self.ventanas_f = ventanas_f or ventanas
        self.obs_f = obs_f or obs_estado
        self.discord_f = discord_f or discord_en_directo
        # 03-12: ¿qué app de llamadas tiene el micrófono abierto? (incluye Discord). Con procesos de mentira (pruebas)
        # nunca se lee el micrófono real.
        self.llamada_f = llamada_f or (llamada_real if procesos_f is None else (lambda: ''))
        self.aviso_clave = False

    def revisar_llamada(self):
        """'' o la familia ('teams', 'meet', 'discord'...) de la app que usa el micrófono AHORA."""
        try:
            return str(self.llamada_f() or '')
        except Exception:
            return ''

    def revisar(self):
        """Lista de fuentes que indican transmisión ([] = no transmite)."""
        fuentes = []
        procs = self.procesos_f()
        if procs & EXE_OBS and self.cfg('transmision_obs', True):
            e = self.obs_f(int(self.cfg('obs_websocket_puerto', 4455) or 4455),
                           str(self.cfg('obs_websocket_clave', '') or ''))
            if isinstance(e, dict):
                if e.get('stream'):
                    fuentes.append('OBS transmitiendo')
                if e.get('graba') and self.cfg('transmision_obs_grabando', True):
                    fuentes.append('OBS grabando')
            else:
                if e == 'clave':
                    self.aviso_clave = True
                if self.cfg('transmision_obs_solo_proceso', True):
                    fuentes.append('OBS abierto')
        if self.cfg('transmision_reuniones', True):
            for titulo, exe, clase, _ in self.ventanas_f():
                t = _norm(titulo)
                if exe in EXE_NAVEGADOR and t and RE_NAVEGADOR.search(t):
                    fuentes.append('compartiendo pantalla en el navegador')
                    break
                # 03-12: en Teams nuevo algunas ventanas pueden ser del msedgewebview2 que lo dibuja
                if t and RE_TEAMS.search(t) and (exe in EXE_TEAMS or (exe == 'msedgewebview2.exe' and 'teams' in t)):
                    fuentes.append('compartiendo pantalla en Teams')
                    break
                if exe in EXE_ZOOM and ((t and RE_ZOOM.search(t)) or CLASES_ZOOM.search(clase or '')):
                    fuentes.append('compartiendo pantalla en Zoom')
                    break
        if self.cfg('transmision_discord', False) and procs & EXE_DISCORD and self.discord_f():
            fuentes.append('en directo en Discord')
        return fuentes


class ModoTransmision:
    """Estado del modo transmisión y lo que hace al entrar/salir. fd = FuncionesDia (decir, log, cfg, J)."""

    def __init__(self, fd, detector=None, mover=True, ruta_estado=None):
        self.fd = fd
        self.detector = detector or Detector(cfg=fd.cfg)
        self.mover = mover                     # False en pruebas: no toca ventanas ni el avatar
        self.ruta = ruta_estado
        self.auto = False                      # lo detectado
        self.fuentes = []
        self.manual = None                     # True = "estoy transmitiendo"; False = "ya no" (hasta que pare lo auto)
        self.activo = False
        self._negativos = 0
        self._prox = 0.0
        self._revisando = False
        self._claude_antes = None                # pantalla de Claude antes de moverla ('1' | 'ambas')
        self._ventanas_antes = {}              # hwnd -> (x, y) de la burbuja antes de moverla
        self._aviso_clave_dado = False
        # 03-12: Claude invisible en capturas (archivo junto al de estado: en pruebas va a tmp\prueba_transmision\)
        self.ruta_invisible = os.path.join(os.path.dirname(ruta_estado), 'claude_invisible.json') if ruta_estado \
            else INVISIBLE
        self.invisible = None                  # None = aún no se escribió
        self.motivo_inv = ''
        self.llamada = ''
        self._t_invisible = 0.0
        self._inv_hilo = False

    # --- 03-12: Claude invisible en capturas / pantalla compartida
    def motivo_invisible(self, llamada=None):
        """'' (visible) o por qué Claude debe quedar fuera de lo que se comparte, según "claude_invisible_capturas"."""
        modo = str(self.fd.cfg('claude_invisible_capturas', 'reunion') or 'reunion').strip().lower()
        if modo not in MODOS_INVISIBLE or modo == 'nunca':
            return ''
        if modo == 'siempre':
            return 'siempre'
        if self.activo:
            return 'modo transmisión' + (' (%s)' % ', '.join(self.fuentes) if self.fuentes else '')
        if modo != 'reunion':
            return ''
        if llamada is None:
            llamada = self.detector.revisar_llamada() if hasattr(self.detector, 'revisar_llamada') else ''
        self.llamada = llamada
        if llamada:
            return 'en llamada (%s)' % llamada
        try:
            import silencio_reuniones
            if silencio_reuniones.ESTADO.get('activo'):
                return 'en llamada (%s)' % (silencio_reuniones.ESTADO.get('app') or 'reunión')
        except Exception:
            pass
        try:
            j = getattr(self.fd, 'j', None)
            if j is not None and hasattr(j, '_en_reunion') and j._en_reunion():
                return 'reunión del calendario'
        except Exception:
            pass
        return ''

    def actualizar_invisible(self, llamada=None, ahora=None):
        """Escribe tmp\\claude_invisible.json si cambió (o cada 60 s) y lo anota en claudia.log al cambiar."""
        ahora = ahora or time.time()
        motivo = self.motivo_invisible(llamada)
        v = bool(motivo)
        if v != self.invisible or ahora - self._t_invisible > 60:
            if guardar_invisible(v, motivo, self.ruta_invisible):
                self._t_invisible = ahora
            if v != self.invisible:
                if v:
                    self.fd.log('Claude invisible en capturas: sí (%s): no sale en la pantalla compartida' % motivo, 'm')
                elif self.invisible is not None:
                    self.fd.log('Claude invisible en capturas: no (ya no hay reunión ni transmisión)', 'm')
            self.invisible = v
        self.motivo_inv = motivo
        if self.mover and (v or getattr(self, '_propias_inv', False)):
            afinidad_propias(v)                    # la burbuja de Claudia (Tk) también, cada revisión (ventanas nuevas)
            self._propias_inv = v
        return v

    def _invisible_en_hilo(self):
        if self._inv_hilo:
            return
        self._inv_hilo = True

        def correr():
            try:
                self.actualizar_invisible()
            except Exception as e:
                self.fd.log('Claude invisible en capturas: no pude revisar (%s)' % str(e)[:120], 'a')
            finally:
                self._inv_hilo = False
        threading.Thread(target=correr, daemon=True, name='claude_invisible').start()

    # --- voz
    def entender(self, texto):
        r = entender(texto)
        if not r:
            return False
        self.fd.log('Modo transmisión (voz): %s' % r, 'g')
        if r == 'estado':
            if self.activo:
                por = (' (%s)' % ', '.join(self.fuentes)) if self.fuentes and self.manual is not True else \
                    ' (me lo dijiste tú)'
                self.fd.decir('Sí, estoy en modo transmisión%s: no muestro nada en tu pantalla principal ni leo '
                              'mensajes en voz alta.' % por)
            else:
                self.fd.decir('No, no estoy en modo transmisión.' + (
                    '' if self.fd.cfg('modo_transmision_auto', True) else
                    ' La detección automática está apagada; dime "estoy transmitiendo" y lo activo.'))
            return True
        if r == 'on':
            self.manual = True
            if self.activo:
                self.fd.decir('Ya estoy en modo transmisión.')
                return True
            self._actualizar(avisar_frase='Listo, modo transmisión activado: me voy a la pantalla 2 y no abro ni '
                                          'capturo nada en la principal.')
            return True
        # off
        self.manual = False if self.auto else None
        if not self.activo:
            self.fd.decir('No estaba en modo transmisión.')
            return True
        self._actualizar(avisar_frase='Listo, modo transmisión desactivado.')
        return True

    # --- revisión automática (la llama FuncionesDia.tick cada segundo)
    def tick(self, ahora=None):
        ahora = ahora or time.time()
        if self.activo and ahora - getattr(self, '_t_guardado', 0) > 20:
            self._t_guardado = ahora
            guardar_estado(True, self.fuentes, self.ruta)          # mantener vigente el archivo para pc.py
        # 03-12: Claude invisible en capturas (reunión / llamada / transmisión), cada "claude_invisible_cada_s" (4 s), en
        # su propio hilo y aunque la detección automática esté apagada. En pruebas (mover=False) no corre solo.
        if self.mover and ahora >= getattr(self, '_prox_inv', 0.0):
            self._prox_inv = ahora + max(2.0, float(self.fd.cfg('claude_invisible_cada_s', 4) or 4))
            self._invisible_en_hilo()
        if ahora < self._prox or self._revisando:
            return
        self._prox = ahora + max(5.0, float(self.fd.cfg('transmision_cada_s', 12) or 12))
        if not self.fd.cfg('modo_transmision_auto', True):
            if self.auto:
                self.auto, self.fuentes = False, []
                self._actualizar()
            return
        self._revisando = True
        threading.Thread(target=self._revisar, daemon=True, name='transmision').start()

    def _revisar(self):
        try:
            self.revisar_ahora()
        except Exception as e:
            self.fd.log('Modo transmisión: no pude revisar (%s)' % str(e)[:120], 'a')
        finally:
            self._revisando = False

    def revisar_ahora(self):
        fuentes = self.detector.revisar()
        if getattr(self.detector, 'aviso_clave', False) and not self._aviso_clave_dado:
            self._aviso_clave_dado = True
            self.fd.log('Modo transmisión: OBS pide clave de websocket (config "obs_websocket_clave"); uso solo el '
                        'proceso', 'a')
        if fuentes:
            self._negativos = 0
            self.fuentes = fuentes
            if not self.auto:
                self.auto = True
                self.fd.log('Modo transmisión: detecté %s' % ', '.join(fuentes), 'm')
        elif self.auto:
            self._negativos += 1
            if self._negativos >= APAGAR_TRAS:
                self.auto, self.fuentes = False, []
                self.fd.log('Modo transmisión: ya no detecto transmisión', 'm')
                if self.manual is False:
                    self.manual = None                     # el "ya no" se olvida cuando lo auto también paró
        self._actualizar()

    # --- entrar / salir
    def deberia(self):
        if self.manual is True:
            return True
        if self.manual is False:
            return False
        return self.auto

    def _actualizar(self, avisar_frase=None):
        quiero = self.deberia()
        if quiero != self.activo and self.mover:
            self._prox_inv = 0.0                   # 03-12: invisible en capturas enseguida (próximo tick)
        if quiero and not self.activo:
            self.activo = True
            if self.mover:
                self.actualizar_invisible(llamada=self.llamada)       # 03-12: invisible antes de avisar
            self._entrar()
            self.fd.decir(avisar_frase or 'Modo transmisión activado: me paso a la pantalla 2 y no muestro nada en '
                                          'la principal.', recordar=False)
        elif not quiero and self.activo:
            self.activo = False
            self._salir()
            if avisar_frase or self.fd.cfg('transmision_avisar_fin', True):
                self.fd.decir(avisar_frase or 'Modo transmisión desactivado.', recordar=False)
        elif avisar_frase:
            self.fd.decir(avisar_frase, recordar=False)

    def _entrar(self):
        self.fd.log('Modo transmisión: ACTIVADO (%s)' % (', '.join(self.fuentes) or 'manual'), 'm')
        self._t_guardado = time.time()
        guardar_estado(True, self.fuentes or ['manual'], self.ruta)
        if not self.mover:
            return
        mons = monitores()
        if len(mons) < 2:
            self.fd.log('Modo transmisión: hay una sola pantalla, no muevo nada', 'a')
            return
        # Claude: la opción "Pantalla de Claude" a la 2
        try:
            with open(AJUSTES_AVATAR, encoding='utf-8') as f:
                actual = str(json.load(f).get('pantalla') or '2')
        except Exception:
            actual = '2'
        if actual in ('1', 'ambas'):
            try:
                self.fd.J.ordenar_avatar('pantalla', valor='2')
                self._claude_antes = actual
                self.fd.log('Modo transmisión: Claude a la pantalla 2 (estaba en %s)' % actual, 'g')
            except Exception as e:
                self.fd.log('Modo transmisión: no pude mover a Claude (%s)' % e, 'a')
        # burbuja y ventanas propias de Claudia que estén en la principal
        self._ventanas_antes = {}
        for hwnd, rect in ventanas_propias():
            pos = posicion_en_secundaria(rect, mons)
            if pos and mover_ventana(hwnd, *pos):
                self._ventanas_antes[hwnd] = (rect[0], rect[1])
        if self._ventanas_antes:
            self.fd.log('Modo transmisión: moví %d ventana(s) de Claudia a la pantalla 2' % len(self._ventanas_antes),
                        'g')

    def _salir(self):
        self.fd.log('Modo transmisión: desactivado', 'm')
        guardar_estado(False, [], self.ruta)
        if not self.mover:
            return
        if self._claude_antes:
            try:
                with open(AJUSTES_AVATAR, encoding='utf-8') as f:
                    actual = str(json.load(f).get('pantalla') or '2')
            except Exception:
                actual = '2'
            if actual == '2':                       # si la cambiaste a mano mientras tanto, no la toco
                try:
                    self.fd.J.ordenar_avatar('pantalla', valor=self._claude_antes)
                except Exception:
                    pass
            self._claude_antes = None
        u = ctypes.windll.user32
        for hwnd, (x, y) in self._ventanas_antes.items():
            try:
                if u.IsWindow(hwnd):
                    mover_ventana(hwnd, x, y)
            except Exception:
                pass
        self._ventanas_antes = {}

    def apagar(self):
        """Al cerrar Claudia: deja el archivo en "no" (pc_cli no se queda creyendo que transmites)."""
        if self.activo:
            guardar_estado(False, [], self.ruta)
        if self.invisible:
            guardar_invisible(False, 'Claudia cerrado', self.ruta_invisible)       # 03-12
