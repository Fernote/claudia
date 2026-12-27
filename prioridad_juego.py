"""Optimización 5 (29-10): prioridad baja para las piezas de Claude mientras juegas.

Mientras hay un juego abierto (modo juego), los procesos HIJOS de Claudia (Claude 3D/chibi = electron, servidor de voz
RVC, VOICEVOX, el `claude -p` del intérprete, ffmpeg...) pasan a prioridad "por debajo de lo normal"
(BELOW_NORMAL): si el juego aprieta la CPU, Windows le da el turno al juego primero. Claudia mismo (el que escucha
"Claude") NO se toca, ni ningún proceso ajeno. Al terminar el juego se les devuelve "normal" a los que se bajaron.

config.json "modo_juego_prioridad_baja": true (por defecto, cualquier juego) | "pesados" (solo con los juegos de
"modo_juego_rvc_pesados") | false (como antes). Se revisa cada 15 s desde _revisar_modo_juego, así los procesos que
nacen durante el juego también se bajan.
"""
import os

_BAJADOS = {}          # pid -> create_time de los procesos que bajamos (para devolverlos)


def _hijos(pid_raiz=None):
    import psutil
    try:
        return psutil.Process(pid_raiz or os.getpid()).children(recursive=True)
    except Exception:
        return []


def bajar(log=None, pid_raiz=None):
    """Baja a BELOW_NORMAL los hijos que estén en NORMAL. Devuelve cuántos bajó en esta vuelta."""
    import psutil
    n = 0
    for p in _hijos(pid_raiz):
        try:
            if p.pid in _BAJADOS and _BAJADOS[p.pid] == p.create_time():
                continue
            if p.nice() != psutil.NORMAL_PRIORITY_CLASS:
                continue                       # alguien la puso a mano en otra: no se toca
            p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
            _BAJADOS[p.pid] = p.create_time()
            n += 1
        except Exception:
            continue
    if n and log:
        log('Modo juego: bajé la prioridad de %d procesos de Claude (el juego va primero)' % n)
    return n


def devolver(log=None):
    """Devuelve NORMAL a los que bajamos (si siguen vivos, son los mismos y siguen en BELOW_NORMAL)."""
    import psutil
    n = 0
    for pid, creado in list(_BAJADOS.items()):
        try:
            p = psutil.Process(pid)
            if p.create_time() == creado and p.nice() == psutil.BELOW_NORMAL_PRIORITY_CLASS:
                p.nice(psutil.NORMAL_PRIORITY_CLASS)
                n += 1
        except Exception:
            pass
        _BAJADOS.pop(pid, None)
    if n and log:
        log('Modo juego: devolví la prioridad normal a %d procesos de Claude' % n)
    return n


_BAJADOS_GUARDIAN = {}   # 27-11 (guardian_rendimiento.py): pid -> create_time de lo que bajó el guardián (NO se devuelven)


def bajar_uno(pid, creado=None):
    """27-11: baja UN proceso a BELOW_NORMAL si hoy está en NORMAL (nunca sube prioridades ni toca otras). Lo usa el
 guardián de rendimiento. True si lo bajó. A diferencia de bajar(), esto no se devuelve al terminar el juego."""
    import psutil
    try:
        p = psutil.Process(pid)
        c = p.create_time()
        if creado is not None and abs(c - creado) > 1:
            return False                       # el pid lo tomó otro proceso
        if _BAJADOS_GUARDIAN.get(pid) == c or p.nice() != psutil.NORMAL_PRIORITY_CLASS:
            return False
        p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        _BAJADOS_GUARDIAN[pid] = c
        return True
    except Exception:
        return False


def modo(cfg):
    v = cfg.get('modo_juego_prioridad_baja', True)
    if v in (False, None, '', 'no', 'off', 0):
        return 'no'
    return 'pesados' if str(v).lower() == 'pesados' else 'todos'


def revisar(cfg, activo, pesado, log=None, pid_raiz=None):
    """Una vuelta (cada 15 s): baja si corresponde, devuelve si no."""
    m = modo(cfg)
    toca = activo and (m == 'todos' or (m == 'pesados' and pesado))
    if toca:
        return bajar(log, pid_raiz)
    if _BAJADOS:
        devolver(log)
    return 0
