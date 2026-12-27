# -*- coding: utf-8 -*-
"""¡Volviste! (12-11-2026, idea 59 de informes\\pendientes_ideas_20261112.md; respaldos _antes_volviste_20261112;
docs\\HISTORIAL_TECNICO.md "¡Volviste!"). 0 tokens, todo local y SOLO lectura de Windows.

Cuando vuelves al PC la chibi te saluda con una animación de chibi\\[<pj>\\]saludo\\ (volviste_1/2, salta_alegre,
brazos_abiertos, te_extrane, abrazo_aire, asoma_feliz, guino, saludo_tarde, saludo_noche: según cuánto estuviste
fuera y la hora) y una frase corta según personaje/personalidad ("japonés｜español" si habla japonés).
Se nota que volviste de dos formas:
 - Desbloqueaste el PC: el escritorio de entrada deja de ser el de bloqueo (OpenInputDesktop + nombre del
 escritorio, solo lectura; bloqueado = no se puede abrir o se llama "Winlogon"). Bloqueado al menos
 `volviste_bloqueo_min` (3) minutos.
 - Volviste a tocar el teclado/mouse tras >= `volviste_min` (15) minutos sin uso (GetLastInputInfo).
Frenos: config "volviste" (true), máx. 1 cada `volviste_tope_min` (30), nunca jugando, transmitiendo, en reunión,
con Claude ocupada (hablando, pensando, con una pregunta pendiente) ni dormida de noche (modo espera entre
`volviste_noche` 23-7 h). Dormida de día la despierta. Prueba: pruebas\\prueba_volviste.py.
"""
import ctypes
import random
import time

SEP_JA = '｜'

# frases por momento: corto (< 60 min fuera), largo (>= 60), tarde, noche. "japonés｜español".
FRASES = {
    'claude': {    # 25-11 (_antes_claude_pj)
        'normal': {
            'corto': ['おかえり！何か面白いことあった？｜¡Volviste! ¿Pasó algo interesante?'],
            'largo': ['おかえり！待ってる間、いろいろ考えてたよ。｜¡Volviste! Mientras esperaba, pensé en muchas cosas.'],
        },
    },
}


def frase(momento, pj='claude', estilo='normal', idioma='es', azar=None):
    azar = azar or random
    pj = pj if pj in FRASES else 'claude'
    est = 'normal' if estilo in (None, '', pj, 'claude') else estilo
    claves = [momento] + (['corto'] if momento != 'corto' else [])
    opciones = None
    for cl in claves:
        for p, e in ((pj, est), (pj, 'normal'), ('claude', est if pj == 'claude' else 'normal'), ('claude', 'normal')):
            opciones = ((FRASES.get(p) or {}).get(e) or {}).get(cl)
            if opciones:
                break
        if opciones:
            break
    elegida = azar.choice(opciones)
    return elegida if idioma == 'ja' else elegida.split(SEP_JA, 1)[-1].strip()


def momento(ausente_s, hora):
    """'noche' (20-6 h) | 'largo' (>= 60 min fuera) | 'tarde' (14-20 h, a veces) | 'corto'."""
    if hora >= 20 or hora < 6:
        return 'noche'
    if ausente_s >= 3600:
        return 'largo'
    if 14 <= hora < 20:
        return 'tarde'
    return 'corto'


def animacion(ausente_s, hora, azar=None):
    """Evento de estado_vivo para la chibi ('anim|saludo/...'), según tiempo fuera y hora."""
    azar = azar or random
    if hora >= 20 or hora < 6:
        pasos = [('saludo/saludo_noche', 2.6), ('saludo/' + azar.choice(['volviste_1', 'guino']), 2.0)]
    elif ausente_s >= 2 * 3600:
        pasos = [('saludo/te_extrane', 2.2), ('saludo/' + azar.choice(['brazos_abiertos', 'abrazo_aire']), 2.4, True)]
    elif ausente_s >= 3600:
        pasos = [('saludo/salta_alegre', 2.0, True), ('saludo/brazos_abiertos', 2.4)]
    elif 14 <= hora < 20 and azar.random() < 0.5:
        pasos = [('saludo/saludo_tarde', 2.4), ('saludo/volviste_2', 2.0)]
    else:
        pasos = [('saludo/' + azar.choice(['volviste_1', 'volviste_2', 'asoma_feliz']), 2.2),
                 ('saludo/' + azar.choice(['guino', 'salta_alegre']), 2.0, True)]
    out = []
    for p in pasos:
        out.append('%s:%s%s' % (p[0], ('%.1f' % p[1]).rstrip('0').rstrip('.'), '*' if len(p) > 2 and p[2] else ''))
    return 'anim|' + '|'.join(out)


# ---------------------------------------------------------------------------------------------- Windows (lectura)
def inactivo_s():
    """Segundos desde la última tecla o movimiento del mouse (GetLastInputInfo). 0 si no se puede medir."""
    try:
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]
        li = LASTINPUTINFO()
        li.cbSize = ctypes.sizeof(LASTINPUTINFO)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
            return 0.0
        return max(0.0, ((ctypes.windll.kernel32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0)
    except Exception:
        return 0.0


def bloqueado():
    """True si el PC está bloqueado (el escritorio de entrada no es "Default"). Solo lee: abre el escritorio con
 permiso de lectura (DESKTOP_READOBJECTS) y lo cierra. None si no se puede saber."""
    try:
        u32 = ctypes.windll.user32
        u32.OpenInputDesktop.restype = ctypes.c_void_p
        h = u32.OpenInputDesktop(0, False, 0x0001)
        if not h:
            return True                                # con la pantalla de bloqueo no se puede abrir
        try:
            buf = ctypes.create_unicode_buffer(256)
            n = ctypes.c_uint(0)
            ok = u32.GetUserObjectInformationW(ctypes.c_void_p(h), 2, buf, ctypes.sizeof(buf), ctypes.byref(n))
            return bool(ok) and buf.value.lower() != 'default'
        finally:
            u32.CloseDesktop(ctypes.c_void_p(h))
    except Exception:
        return None


class Volviste:
    """Decide cuándo saludar. tick(ahora, bloq, inact) -> None | ausencia en segundos (toca saludar si los frenos
 de afuera dejan). No habla ni toca nada."""

    def __init__(self, cfg=None, log=None):
        self.cfg = cfg or (lambda k, d=None: d)
        self.log = log or (lambda *a, **k: None)
        self.bloq_desde = None
        self.ausente_desde = None
        self.ultimo = -1e9

    def c(self, k, d):
        try:
            v = self.cfg(k, d)
            return d if v is None else v
        except Exception:
            return d

    def tick(self, ahora, bloq, inact):
        if bloq:
            if self.bloq_desde is None:
                # el rato sin uso antes de bloquear también cuenta como "fuera"
                self.bloq_desde = ahora - max(0.0, float(inact or 0))
            return None
        min_s = float(self.c('volviste_min', 15)) * 60
        ausencia = None
        if self.bloq_desde is not None:                # recién desbloqueado
            fuera = ahora - self.bloq_desde
            self.bloq_desde = None
            self.ausente_desde = None
            if fuera >= float(self.c('volviste_bloqueo_min', 3)) * 60:
                ausencia = fuera
        elif inact is not None and inact >= min_s:
            if self.ausente_desde is None:
                self.ausente_desde = ahora - inact
            return None
        elif self.ausente_desde is not None and inact is not None and inact < 10:
            ausencia = ahora - self.ausente_desde - inact
            self.ausente_desde = None
            if ausencia < min_s:
                ausencia = None
        if ausencia is None:
            return None
        if ahora - self.ultimo < float(self.c('volviste_tope_min', 30)) * 60:
            self.log('¡Volviste!: no saludo (tope de %s min)' % self.c('volviste_tope_min', 30))
            return None
        return ausencia

    def saludado(self, ahora):
        self.ultimo = ahora


def es_noche(hora, cfg=None):
    """Horas de noche para "dormida de noche" (config "volviste_noche" [23, 7])."""
    try:
        a, b = (cfg('volviste_noche', [23, 7]) if cfg else [23, 7])
        a, b = int(a), int(b)
    except Exception:
        a, b = 23, 7
    return (hora >= a or hora < b) if a > b else (a <= hora < b)
