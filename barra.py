"""Ocultar la barra de tareas automaticamente (activar, desactivar, consultar) y mantenerla oculta.

Usa SHAppBarMessage: el cambio es inmediato y no reinicia el Explorador.
Uso: python barra.py [ocultar|mostrar|estado|alternar]

29-11 (respaldos\\barra_antes_barra_20261129.py; historial "Barra oculta tras cambiar pantallas (29-11)"):
cuando cambian las pantallas (Win+P, pc.pantallas, apagar/prender un monitor) o se reinicia el Explorador, Windows
recrea la barra y le quita el "ocultar automaticamente". Claude recuerda lo que el usuario quiere
(memoria\\barra_preferencia.json: {"oculta": true|false}; sin archivo = oculta) y la vuelve a ocultar sola.
- ejecutar('ocultar'|'mostrar'|'alternar') (voz o pc_cli) anota la preferencia.
- Vigilante.revisar() (Claudia lo llama cada ~5 s, casi gratis): si la preferencia es oculta y la barra quedo fija
 justo despues de un cambio de pantallas o de un Explorador nuevo, la reoculta. Si queda fija sin ningun cambio
 (el usuario la fijo a mano en la configuracion de Windows) lo respeta y anota la preferencia "fija".
- reocultar_tras_cambio(): lo llama pc.py despues de cambiar el modo de pantallas.
config.json "barra_mantener_oculta" (true por defecto) apaga todo esto si es false.
"""
import ctypes
import json
import os
import sys
import threading
import time
from ctypes import wintypes

ABM_GETSTATE = 0x4
ABM_SETSTATE = 0xA
ABS_AUTOHIDE = 0x1
ABS_ALWAYSONTOP = 0x2

BASE = os.path.dirname(os.path.abspath(__file__))
PREFERENCIA = os.path.join(BASE, 'memoria', 'barra_preferencia.json')
CONFIG = os.path.join(BASE, 'config.json')
VENTANA_CAMBIO = 60          # s despues de un cambio de pantallas / Explorador en que se reoculta sin preguntar
MAX_REOCULTAR = 4            # tope de reocultadas en 10 min (anti-bucle: si Windows pelea, se rinde y lo anota)


class APPBARDATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uCallbackMessage", wintypes.UINT),
        ("uEdge", wintypes.UINT),
        ("rc", wintypes.RECT),
        ("lParam", wintypes.LPARAM),
    ]


_shell32 = ctypes.windll.shell32
_shell32.SHAppBarMessage.argtypes = [wintypes.DWORD, ctypes.POINTER(APPBARDATA)]
_shell32.SHAppBarMessage.restype = ctypes.c_size_t
_user32 = ctypes.windll.user32
_user32.FindWindowW.restype = wintypes.HWND


def _barra_hwnd():
    return _user32.FindWindowW("Shell_TrayWnd", None) or 0


def _datos():
    d = APPBARDATA()
    d.cbSize = ctypes.sizeof(APPBARDATA)
    d.hWnd = _barra_hwnd()
    return d


def oculta():
    """True si la barra se oculta sola."""
    return bool(_shell32.SHAppBarMessage(ABM_GETSTATE, ctypes.byref(_datos())) & ABS_AUTOHIDE)


def poner(ocultar):
    d = _datos()
    d.lParam = ABS_AUTOHIDE if ocultar else ABS_ALWAYSONTOP
    _shell32.SHAppBarMessage(ABM_SETSTATE, ctypes.byref(d))
    return oculta() == ocultar


def firma_pantallas():
    """Cantidad de pantallas + rectangulo virtual + tamano de la principal (GetSystemMetrics: casi gratis)."""
    g = _user32.GetSystemMetrics
    return (g(80), g(76), g(77), g(78), g(79), g(0), g(1))   # SM_CMONITORS, SM_[XY]VIRTUALSCREEN, SM_C[XY]..., SM_C[XY]SCREEN


# --- preferencia del usuario
def preferencia_oculta(ruta=None):
    try:
        with open(ruta or PREFERENCIA, encoding='utf-8') as f:
            return bool(json.load(f).get('oculta', True))
    except Exception:
        return True                     # por defecto: el usuario la usa oculta


def guardar_preferencia(ocultar, motivo='', ruta=None):
    datos = {'oculta': bool(ocultar), 'desde': time.strftime('%Y-%m-%d %H:%M:%S'), 'motivo': motivo}
    try:
        import archivo_seguro
        os.makedirs(os.path.dirname(ruta or PREFERENCIA), exist_ok=True)
        archivo_seguro.escribir_json(ruta or PREFERENCIA, datos, indent=2)
    except Exception:
        pass


def mantener_activo():
    """config.json "barra_mantener_oculta" (true si falta)."""
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return bool(json.load(f).get('barra_mantener_oculta', True))
    except Exception:
        return True


def ejecutar(orden):
    """Devuelve una frase para decir en voz alta. ocultar/mostrar anotan la preferencia."""
    orden = (orden or "estado").lower()
    if orden == "alternar":
        orden = "mostrar" if oculta() else "ocultar"
    if orden == "ocultar":
        guardar_preferencia(True, 'pedido')
        if oculta():
            return "La barra de tareas ya se oculta sola."
        return "Listo, la barra de tareas ahora se oculta sola." if poner(True) else "No pude cambiar la barra de tareas."
    if orden == "mostrar":
        guardar_preferencia(False, 'pedido')
        if not oculta():
            return "La barra de tareas ya está siempre visible."
        return "Listo, la barra de tareas queda siempre visible." if poner(False) else "No pude cambiar la barra de tareas."
    return "La barra de tareas se oculta sola." if oculta() else "La barra de tareas está siempre visible."


class Vigilante:
    """Revisa cada pocos segundos (Claudia lo llama). Todo lo de Windows se puede cambiar para las pruebas:
 leer_oculta, poner, firma, hwnd, preferencia, guardar_pref, activo, reloj."""

    def __init__(self, log=None, leer_oculta=oculta, poner=poner, firma=firma_pantallas, hwnd=_barra_hwnd,
                 preferencia=preferencia_oculta, guardar_pref=guardar_preferencia, activo=mantener_activo,
                 reloj=time.time):
        self.log = log or (lambda m: None)
        self._oculta, self._poner, self._firma, self._hwnd = leer_oculta, poner, firma, hwnd
        self._pref, self._guardar, self._activo, self._reloj = preferencia, guardar_pref, activo, reloj
        self.ult_firma = None
        self.ult_hwnd = None
        self.ult_oculta = None
        self.t_cambio = 0.0
        self.motivo_cambio = ''
        self.reocultadas = []            # momentos de cada reocultada (anti-bucle)
        self.rendido_hasta = 0.0

    def revisar(self):
        """Una vuelta. Devuelve 'reoculta' | 'respeta_fija' | 'respeta_oculta' | 'rendido' | None."""
        ahora = self._reloj()
        h = self._hwnd()
        if not h:                        # Explorador cerrado o reiniciandose: esperar
            self.ult_hwnd = 0
            return None
        firma = self._firma()
        if self.ult_firma is not None and firma != self.ult_firma:
            self.t_cambio, self.motivo_cambio = ahora, 'cambio de pantallas'
        if self.ult_hwnd is not None and h != self.ult_hwnd:
            self.t_cambio, self.motivo_cambio = ahora, 'Explorador reiniciado'
        self.ult_firma, self.ult_hwnd = firma, h
        viva = self._oculta()
        antes, self.ult_oculta = self.ult_oculta, viva
        if not self._activo():
            return None
        pref = self._pref()
        reciente = self.t_cambio and ahora - self.t_cambio <= VENTANA_CAMBIO
        if viva == pref:
            return None
        if pref and not viva:
            if reciente or antes is None:
                # tras un cambio de pantallas/Explorador, o al arrancar Claudia (no se sabe quien la fijo: se
                # vuelve a ocultar como el usuario la quiere; si la fija a mano despues, se respeta)
                if ahora < self.rendido_hasta:
                    return 'rendido'
                self.reocultadas = [t for t in self.reocultadas if ahora - t < 600] + [ahora]
                if len(self.reocultadas) > MAX_REOCULTAR:
                    self.rendido_hasta = ahora + 600
                    self.log('Barra: Windows la sigue dejando fija; dejo de reocultarla por 10 min')
                    return 'rendido'
                ok = self._poner(True)
                self.ult_oculta = ok or viva
                motivo = self.motivo_cambio if reciente else 'al arrancar'
                self.log('Barra: la volví a ocultar (%s)%s' % (motivo, '' if ok else ' -- no resultó, reintento'))
                return 'reoculta'
            if antes:                    # estaba oculta y quedo fija sin ningun cambio: la fijo el usuario
                self._guardar(False, 'fijada a mano')
                self.log('Barra: la dejaste fija a mano; lo respeto y ya no la reoculto')
                return 'respeta_fija'
            return None
        if viva and antes is False and not reciente:   # preferencia fija pero el usuario la oculto a mano
            self._guardar(True, 'ocultada a mano')
            self.log('Barra: la ocultaste a mano; desde ahora la mantengo oculta')
            return 'respeta_oculta'
        return None


def reocultar_tras_cambio(log=None, esperas=(2, 3, 5)):
    """Despues de cambiar el modo de pantallas (pc._aplicar_pantallas): en un hilo aparte, a los 2, 5 y 10 s,
 si el usuario la quiere oculta y quedo fija, la vuelve a ocultar."""
    if not mantener_activo() or not preferencia_oculta():
        return

    def _trabajo():
        for s in esperas:
            time.sleep(s)
            try:
                if _barra_hwnd() and not oculta():
                    ok = poner(True)
                    if log:
                        log('Barra: la volví a ocultar (tras cambiar las pantallas)%s' % ('' if ok else ' -- no resultó'))
            except Exception:
                pass

    threading.Thread(target=_trabajo, daemon=True, name='barra_tras_pantallas').start()


if __name__ == "__main__":
    print(ejecutar(sys.argv[1] if len(sys.argv) > 1 else "estado"))
