"""Modo concentración (29-10). Sin Claude ni intérprete (lo llama funciones_dia.py).

Se activa solo durante el TRABAJO del pomodoro (temporizador.py; en el descanso se quita y en el siguiente trabajo
vuelve) o a mano:
 - "modo concentración", "activa el modo concentración por 45 minutos", "necesito concentrarme (una hora)".
 - "quita el modo concentración", "desactiva el modo concentración", "ya no quiero modo concentración".
 - "¿cuánto le queda al modo concentración?", "¿estoy en modo concentración?".
Mientras está activo:
 - La extensión de Claude en Brave (brave_claude, acción 'concentracion') TAPA las pestañas de los sitios que distraen
 (config "concentracion_sitios") cuando se abren o se activan: muestra una página propia "Modo concentración:
 vuelve en X min" y al terminar devuelve cada pestaña a su dirección. Nunca cierra pestañas.
 "concentracion_permitidos" (music.youtube.com) nunca se tapa.
 - Los avisos que pueden esperar (cuidados, juegos gratis, precios, clima) se guardan para después; alarmas,
 temporizadores, pomodoro y recordatorios suenan igual.
 - La música NO se pausa salvo "concentracion_pausar_musica" (true): entonces se pausa al entrar y sigue al salir.
Estado en memoria\\concentracion.json (si Claudia se reinicia, el modo a mano sigue hasta su hora).
"""
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'concentracion.json')
SITIOS = ['youtube.com', 'kick.com', 'twitch.tv', 'tiktok.com', 'instagram.com', 'x.com', 'reddit.com',
          'facebook.com']
PERMITIDOS = ['music.youtube.com']
REENVIAR_S = 60            # mientras está activo, se le recuerda a la extensión (su service worker se duerme)

try:
    import temporizador as _T
except Exception:          # pragma: no cover
    _T = None


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_NOMBRES = re.compile(r'\b(claude|claudio|claudia|claude|claude|oye|porfa|por favor|po|ya|ahora)\b')
_MODO = r'(?:modo (?:de )?(?:concentracion|concentrado|concentrada|foco|enfoque|estudio)|concentracion)'
_QUITAR = re.compile(r'\b(?:quita\w*|desactiva\w*|apaga\w*|termina\w*|saca\w*|cancela\w*|para|deten\w*|sal|salte|'
                     r'salir|anula\w*|fin|basta|ya no quiero|no quiero|sin)\b.*\b' + _MODO + r'\b')
_ESTADO = re.compile(r'\b(?:cuanto|cuanta|queda|falta|estoy en|esta activo|esta puesto|sigue|sigo en)\b')
_ACTIVAR = re.compile(r'^(?:(?:activa\w*|pon\w*|prende\w*|enciende\w*|entra\w*|inicia\w*|empieza\w*|quiero|'
                      r'necesito|dame|un|el|al|en|a)\s+)*' + _MODO + r'\b|'
                      r'^(?:necesito|quiero|tengo que|ayudame a|me quiero|voy a)\s+(?:concentrarme|enfocarme)\b|'
                      r'^concentrame\b')


def entender(texto):
    """('activar', segundos|None) | ('quitar', None) | ('estado', None) | None."""
    n = re.sub(r'\s+', ' ', _NOMBRES.sub(' ', normalizar(texto))).strip()
    if not n or len(n.split()) > 14:
        return None
    if not re.search(_MODO + r'|concentrarme|enfocarme|concentrame', n):
        return None
    if re.search(r'\b(que es|que significa|explica|como funciona)\b', n):
        return None
    if _QUITAR.search(n):
        return ('quitar', None)
    if re.search(_MODO, n) and _ESTADO.search(n) and '?' not in n and not re.match(r'^(activa|pon|prende)', n):
        return ('estado', None)
    if _ACTIVAR.search(n):
        seg = _T.duracion(n) if _T is not None else 0
        return ('activar', seg or None)
    return None


def minutos_hablados(seg):
    m = max(1, int(round(seg / 60.0)))
    if m >= 60 and m % 60 == 0:
        h = m // 60
        return '%d hora%s' % (h, '' if h == 1 else 's')
    if _T is not None:
        return _T.duracion_hablada(m * 60)
    return '%d minutos' % m


class Concentracion:
    """Estado del modo concentración. `enviar(datos)` -> dict de la extensión (brave_ext.pedir)."""

    def __init__(self, archivo=ARCHIVO, reloj=time.time, enviar=None, cfg=None, log=None):
        self.archivo = archivo
        self.reloj = reloj
        self.enviar = enviar
        self.cfg = cfg or (lambda k, d=None: d)
        self.log = log or (lambda *a, **k: None)
        self.lock = threading.RLock()
        self.estado = {'manual_hasta': 0.0, 'sin_bloqueo_pomodoro': False, 'ext_activa': False,
                       'musica_pausada': False}
        self._cargar()
        self._previo = None                  # (motivo, hasta) de la última vuelta; None = apagado
        self._t_envio = 0.0
        self._enviado = None

    # --- guardar
    def _cargar(self):
        try:
            with open(self.archivo, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                for k in self.estado:
                    if k in d:
                        self.estado[k] = d[k]
        except Exception:
            pass

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.archivo), exist_ok=True)
            tmp = self.archivo + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(self.estado, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self.archivo)
        except Exception:
            pass

    # --- ajustes
    def sitios(self):
        s = self.cfg('concentracion_sitios', None)
        return [str(x).strip().lower() for x in (s if isinstance(s, list) else SITIOS) if str(x).strip()]

    def permitidos(self):
        s = self.cfg('concentracion_permitidos', None)
        return [str(x).strip().lower() for x in (s if isinstance(s, list) else PERMITIDOS) if str(x).strip()]

    def encendido(self):
        return bool(self.cfg('concentracion', True))

    # --- cálculo
    def calcular(self, pomodoro=None):
        """(motivo 'manual'|'pomodoro', hasta) o None si no corresponde estar en modo concentración."""
        if not self.encendido():
            return None
        ahora = self.reloj()
        cands = []
        with self.lock:
            if self.estado.get('manual_hasta', 0) > ahora:
                cands.append(('manual', float(self.estado['manual_hasta'])))
            if (pomodoro and pomodoro.get('fase') == 'trabajo' and pomodoro.get('fin', 0) > ahora
                    and self.cfg('concentracion_con_pomodoro', True)
                    and not self.estado.get('sin_bloqueo_pomodoro')):
                cands.append(('pomodoro', float(pomodoro['fin'])))
        if not cands:
            return None
        return max(cands, key=lambda c: c[1])

    def activa(self, pomodoro=None):
        return self.calcular(pomodoro) is not None

    # --- órdenes
    def activar(self, segundos=None):
        seg = int(segundos or 0) or int(self.cfg('concentracion_minutos', 25) or 25) * 60
        seg = max(60, min(seg, 8 * 3600))
        with self.lock:
            self.estado['manual_hasta'] = self.reloj() + seg
            self._guardar()
        return seg

    def quitar(self, pomodoro=None):
        """Quita el modo a mano y, si viene del pomodoro, lo suspende hasta que el pomodoro termine. True si estaba."""
        estaba = self.calcular(pomodoro) is not None
        with self.lock:
            self.estado['manual_hasta'] = 0.0
            if pomodoro and pomodoro.get('fase') == 'trabajo':
                self.estado['sin_bloqueo_pomodoro'] = True
            self._guardar()
        return estaba

    def nuevo_pomodoro(self):
        """Un pomodoro nuevo vuelve a bloquear aunque el anterior se hubiera quitado."""
        with self.lock:
            if self.estado.get('sin_bloqueo_pomodoro'):
                self.estado['sin_bloqueo_pomodoro'] = False
                self._guardar()

    def frase_estado(self, pomodoro=None):
        c = self.calcular(pomodoro)
        if c is None:
            if not self.encendido():
                return 'El modo concentración está apagado en mis ajustes.'
            return 'No estás en modo concentración. Para empezarlo di: modo concentración.'
        falta = max(0, c[1] - self.reloj())
        if c[0] == 'pomodoro':
            return 'Sí, estás en modo concentración hasta el descanso del pomodoro: quedan %s.' % minutos_hablados(falta)
        return 'Sí, estás en modo concentración: quedan %s.' % minutos_hablados(falta)

    # --- extensión
    def datos_ext(self, c):
        return {'activa': c is not None, 'hasta': int((c[1] if c else 0) * 1000), 'motivo': c[0] if c else '',
                'sitios': self.sitios(), 'permitidos': self.permitidos()}

    def sincronizar(self, c, forzar=False):
        """Avisa a la extensión si cambió el estado (o cada REENVIAR_S mientras está activo). Devuelve su respuesta
 (dict) o None si no hizo falta. Se llama desde un hilo (puede tardar hasta ~3 s)."""
        if self.enviar is None:
            return None
        clave = (c[0], int(c[1])) if c else None
        ahora = self.reloj()
        if not forzar and clave == self._enviado and (c is None or ahora - self._t_envio < REENVIAR_S):
            return None
        self._t_envio = ahora
        try:
            r = self.enviar(self.datos_ext(c)) or {}
        except Exception as e:
            r = {'ok': False, 'error': str(e)[:80]}
        if r.get('ok'):
            self._enviado = clave
            with self.lock:
                if self.estado.get('ext_activa') != (c is not None):
                    self.estado['ext_activa'] = c is not None
                    self._guardar()
        else:
            self._enviado = 'falla'                     # se reintenta en la próxima vuelta
            if c is None and self.estado.get('ext_activa'):
                self._t_envio = ahora                   # apagar: reintenta cada REENVIAR_S
        return r

    def vuelta(self, pomodoro=None):
        """Lo llama el vigilante (1 vez por segundo). Devuelve (evento, c): evento 'entra' | 'sale' | None."""
        if not pomodoro:
            with self.lock:
                if self.estado.get('sin_bloqueo_pomodoro'):
                    self.estado['sin_bloqueo_pomodoro'] = False
                    self._guardar()
        c = self.calcular(pomodoro)
        evento = None
        if c is not None and self._previo is None:
            evento = 'entra'
        elif c is None and self._previo is not None:
            evento = 'sale'
        previo = self._previo
        self._previo = c
        if evento == 'sale' and previo and previo[0] == 'manual':
            with self.lock:
                if self.estado.get('manual_hasta'):
                    self.estado['manual_hasta'] = 0.0
                    self._guardar()
        return evento, (c or previo)

    def necesita_envio(self, c):
        """True si hay que hablar con la extensión en esta vuelta (cambio, apagado pendiente o recordatorio)."""
        if self.enviar is None:
            return False
        clave = (c[0], int(c[1])) if c else None
        if clave != self._enviado:
            if c is None and self._enviado is None and not self.estado.get('ext_activa'):
                return False
            if self._enviado == 'falla' and self.reloj() - self._t_envio < 15:
                return False                            # sin extensión: no insistir cada segundo
            return True
        return c is not None and self.reloj() - self._t_envio >= REENVIAR_S
