"""Bostezos y siestas de noche (11-11). La chibi se ve con sueño de noche: bosteza, se estira, cabecea y, si nadie le
habla en un rato, se queda dormidita (sin el modo espera real: Claudia sigue escuchando "Claude").

Aquí solo se decide QUÉ mandar al avatar (estado_vivo "noche" y la ropa "pijama"); los gestos los hace chibi.js
(bloque "BOSTEZOS Y SIESTAS DE NOCHE"). Todo local, 0 tokens.

config.json:
 noche_sueno (true) encendido / apagado
 noche_desde ("23:30") desde qué hora tiene sueño
 noche_hasta ("06:00") hasta qué hora
 noche_dormir_min (20) minutos sin que le hablen para quedarse dormidita
 noche_bostezo_sonido (true) sonido de bostezo bajito (de los "sonidos de expresiones"), solo voces que lo tengan
 noche_pijama (false) ponerse pijama de noche (si el personaje lo tiene y no hay disfraz elegido a mano)
 noche_pijama_desde ("00:30")
 noche_sin_bostezo_pjs (["claude"]) 21-11: personajes que NO bostezan (Claude "tiene insomnio"); el resto de la
 noche (cabeceo, estiro, siesta, pijama) igual. Se manda "sin_bostezo" y chibi.js lo cumple.
Nunca con juego (modo juego) ni en modo transmisión: ahí no manda nada (la chibi queda como siempre).
"""
import datetime as dt
import glob
import os
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CHIBI = os.path.join(BASE, 'avatar3d', 'chibi')
EFECTOS = os.path.join(BASE, 'cache_voz', 'efectos')

DEF = {'noche_sueno': True, 'noche_desde': '23:30', 'noche_hasta': '06:00', 'noche_dormir_min': 20,
       'noche_bostezo_sonido': True, 'noche_pijama': False, 'noche_pijama_desde': '00:30'}
# personajes con pijama (carpeta chibi\pijama\ para Claude, chibi\<pj>\pijama\ para el resto); Claude no tiene
CON_PIJAMA = ('claude', 'claude', 'claude', 'claude', 'claude', 'claude')     # 24-11: + Claude; 25-11: + Claude


def _cfg(cfg, k):
    try:
        v = cfg.get(k, DEF[k]) if cfg is not None else DEF[k]
    except Exception:
        v = DEF[k]
    return DEF[k] if v is None else v


def _minutos(hhmm, defecto):
    """'23:30' -> 1410. Acepta también 23 o '23'."""
    try:
        s = str(hhmm).strip().replace('.', ':')
        h, _, m = s.partition(':')
        h, m = int(h), int(m or 0)
        if 0 <= h <= 24 and 0 <= m < 60:
            return (h * 60 + m) % 1440
    except Exception:
        pass
    return _minutos(defecto, '00:00') if defecto != hhmm else 0


def _ahora_min(ahora=None):
    a = ahora if isinstance(ahora, dt.datetime) else dt.datetime.now()
    return a.hour * 60 + a.minute


def en_rango(ahora_min, desde, hasta):
    """¿ahora_min está en [desde, hasta)? (cruza la medianoche si desde > hasta)."""
    if desde == hasta:
        return False
    if desde < hasta:
        return desde <= ahora_min < hasta
    return ahora_min >= desde or ahora_min < hasta


def es_noche(cfg=None, ahora=None):
    if not _cfg(cfg, 'noche_sueno'):
        return False
    return en_rango(_ahora_min(ahora), _minutos(_cfg(cfg, 'noche_desde'), DEF['noche_desde']),
                    _minutos(_cfg(cfg, 'noche_hasta'), DEF['noche_hasta']))


def hora_pijama(cfg=None, ahora=None):
    """Desde 'noche_pijama_desde' hasta 'noche_hasta' (con noche_pijama y noche_sueno encendidos)."""
    if not _cfg(cfg, 'noche_pijama') or not _cfg(cfg, 'noche_sueno'):
        return False
    return en_rango(_ahora_min(ahora), _minutos(_cfg(cfg, 'noche_pijama_desde'), DEF['noche_pijama_desde']),
                    _minutos(_cfg(cfg, 'noche_hasta'), DEF['noche_hasta']))


def hay_pijama(pj, chibi=None):
    if pj not in CON_PIJAMA:
        return False
    chibi = chibi or CHIBI
    carpeta = os.path.join(chibi, 'pijama') if pj == 'claude' else os.path.join(chibi, pj, 'pijama')
    return os.path.isfile(os.path.join(carpeta, 'reposo.png'))


_SON = {}


def sonido_bostezo(voz):
    """Ruta del bostezo de los "sonidos de expresiones" (cache_voz\\efectos\\<voz>_<huella>\\bostezo.wav) o ''."""
    voz = str(voz or '')
    if not voz or voz == 'texto':
        return ''
    t = time.time()
    if voz in _SON and t - _SON[voz][0] < 600:
        return _SON[voz][1]
    ruta = ''
    try:
        for c in sorted(glob.glob(os.path.join(EFECTOS, voz + '_*', 'bostezo.wav'))):
            if '_sint_' not in os.path.basename(os.path.dirname(c)):
                ruta = c
                break
    except Exception:
        ruta = ''
    _SON[voz] = (t, ruta)
    return ruta


BOSTEZOS_PJ = os.path.join(BASE, 'sonidos', 'bostezos')
PJS_BOSTEZO = ('claude', 'claude', 'claude', 'claude')  # 21-11: con bostezo de SU voz (herramientas\bostezos_pjs.py); 25-11 + claude (herramientas\bostezos_claude.py)
# 21-11 (_antes_bostezos_v5): Claude "tiene insomnio": NO bosteza (ni sonido ni imagen de bostezo). Lo demás de la
# noche (cabeceo, estiro, ojo, siesta, pijama) sigue igual. config `noche_sin_bostezo_pjs` (lista) lo cambia.
SIN_BOSTEZO_DEF = ['claude']


def sin_bostezo(cfg, pj):
    """¿Este personaje NO bosteza de noche? (config noche_sin_bostezo_pjs; por defecto ["claude"])."""
    try:
        v = cfg.get('noche_sin_bostezo_pjs', SIN_BOSTEZO_DEF) if cfg is not None else SIN_BOSTEZO_DEF
        if v is None:
            v = SIN_BOSTEZO_DEF
        if isinstance(v, str):
            v = [v]
        return str(pj or '').lower() in [str(x).strip().lower() for x in v]
    except Exception:
        return str(pj or '').lower() in SIN_BOSTEZO_DEF


def sonidos_bostezo_pj(pj, carpeta=None):
    """21-11 (_antes_bostezo_pjs): bostezos con la voz del personaje (sonidos\\bostezos\\<pj>\\*.wav, hechos una vez
 con herramientas\\bostezos_pjs.py: VOICEVOX + su RVC). Lista ordenada (la chibi elige uno al azar) o []."""
    if pj not in PJS_BOSTEZO:
        return []
    try:
        c = os.path.join(carpeta or BOSTEZOS_PJ, pj)
        return sorted(os.path.join(c, n) for n in os.listdir(c) if n.lower().endswith('.wav'))
    except Exception:
        return []


def estado_avatar(cfg=None, juego=False, transmision=False, pj='claude', voz='', ahora=None, callada=False):
    """Lo que va en estado_vivo "noche" ({} = de día o apagado): {"dormir_s": s, "son": ruta del bostezo,
 "sones": [rutas]}. 21-11: Claude, Claude y Claude también bostezan con SU voz ("sones", uno al azar;
 "son" = el primero, para la chibi de antes). Claude: el de los "sonidos de expresiones" de su voz, como siempre.
 callada (21-11): muda / mute / acostado / en llamada (claudia.sonidos_callados) = gestos igual, SIN sonido."""
    if juego or transmision or not es_noche(cfg, ahora):
        return {}
    try:
        mins = max(1.0, min(240.0, float(_cfg(cfg, 'noche_dormir_min'))))
    except Exception:
        mins = float(DEF['noche_dormir_min'])
    d = {'dormir_s': int(mins * 60)}
    if sin_bostezo(cfg, pj):                       # 21-11 v5: Claude (insomnio) = sin bostezo, el resto igual
        d['sin_bostezo'] = True
        return d
    if _cfg(cfg, 'noche_bostezo_sonido') and not callada:
        if pj == 'claude':
            son = sonido_bostezo(voz)
            if son:
                d['son'] = son
        elif str(voz or '') != 'texto':
            sones = sonidos_bostezo_pj(pj)
            if sones:
                d['son'] = sones[0]
                d['sones'] = sones
    return d


def pijama_para(cfg=None, pj='claude', pers_normal=True, disfraz_guardado='', pausada=False, juego=False,
                transmision=False, ahora=None, chibi=None):
    """'pijama' si corresponde ponérselo ahora, si no ''. Lo elegido a mano (disfraz guardado), otra personalidad
 o "quítate el disfraz" hoy (pausa de ropa_clima) mandan: así respeta la prioridad de ropa_clima.py."""
    if disfraz_guardado or not pers_normal or pausada or juego or transmision:
        return ''
    if not hora_pijama(cfg, ahora) or not hay_pijama(pj, chibi):
        return ''
    return 'pijama'


if __name__ == '__main__':
    print('noche ahora:', es_noche(), '| pijama ahora:', hora_pijama({'noche_pijama': True}))
