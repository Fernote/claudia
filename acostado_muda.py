"""19-11 (_antes_acostado_muda_20261119; docs\\HISTORIAL_TECNICO.md "Modo escritorio y modo acostado" > Muda de noche):
en modo acostado Claude se pone MUDA (el modo muda de siempre: no suena, el globo y el celular siguen) entre las horas
de config "acostado_muda_desde" ("01:00") y "acostado_muda_hasta" ("09:00").
- Entra al acostado DENTRO de ese rato (ej. 02:00): muda enseguida hasta las 9.
- Entra FUERA (ej. 23:30): queda programada; a la 1 se pone muda sola hasta las 9.
- "acostado_muda_hasta" vacío/false = no se muta nunca. "acostado_muda_desde" vacío/false = muda enseguida siempre.

Lógica pura (sin voz ni archivos). claudia.py guarda en estado.json (ESTADO_GUARDAR_EXTRA), así sobrevive a reinicios:
 estado['muda_hasta'] segundos epoch del término de la muda puesta por el acostado (solo la pone este módulo:
 si existe, la muda es "del acostado"; mutear/desmutear a mano la borra).
 estado['muda_programada'] segundos epoch de cuándo empieza la muda (entró al acostado antes de la 1).
"""
import datetime as _dt
import re

CLAVE = 'muda_hasta'
PROG = 'muda_programada'
DESDE_DEFECTO = '01:00'
HASTA_DEFECTO = '09:00'


def _hm(v, defecto):
    if v is True:
        v = defecto
    if v is None or v is False:
        return None
    m = re.match(r'^\s*(\d{1,2})(?::(\d{2}))?\s*$', str(v))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        return None
    return h, mi


def hora_cfg(cfg):
    """(h, m) de "acostado_muda_hasta", o None si está apagado o no se entiende (= no se muta)."""
    return _hm((cfg or {}).get('acostado_muda_hasta', HASTA_DEFECTO), HASTA_DEFECTO)


def desde_cfg(cfg):
    """(h, m) de "acostado_muda_desde", o None (= muda enseguida, sin esperar)."""
    return _hm((cfg or {}).get('acostado_muda_desde', DESDE_DEFECTO), DESDE_DEFECTO)


def _siguiente(desde_dt, hm, incluir=False):
    """La primera hh:mm después de desde_dt (o igual, si incluir)."""
    c = desde_dt.replace(hour=hm[0], minute=hm[1], second=0, microsecond=0)
    if c < desde_dt or (c == desde_dt and not incluir):
        c += _dt.timedelta(days=1)
    return c


def plan(cfg, ahora=None):
    """('ya', fin) si toca muda enseguida; ('luego', inicio, fin) si empieza más tarde; None si está apagado."""
    ahora = ahora or _dt.datetime.now()
    hasta = hora_cfg(cfg)
    if not hasta:
        return None
    desde = desde_cfg(cfg)
    if not desde or desde == hasta:
        return ('ya', _siguiente(ahora, hasta))
    hoy = ahora.replace(hour=desde[0], minute=desde[1], second=0, microsecond=0)
    for ini in (hoy, hoy - _dt.timedelta(days=1)):
        fin = _siguiente(ini, hasta)
        if ini <= ahora < fin:
            return ('ya', fin)
    ini = _siguiente(ahora, desde)
    return ('luego', ini, _siguiente(ini, hasta))


def texto_hora(hm):
    return '%d' % hm[0] if hm[1] == 0 else '%d:%02d' % hm


def frase(p):
    """Frase corta según el plan: "Me quedo calladita hasta las 9." / "A la 1 me quedo calladita hasta las 9."."""
    if not p:
        return ''
    fin = p[-1]
    h = texto_hora((fin.hour, fin.minute))
    if p[0] == 'ya':
        return 'Me quedo calladita hasta las %s.' % h
    ini = p[1]
    hi = texto_hora((ini.hour, ini.minute))
    return '%s %s me quedo calladita hasta las %s.' % ('A la' if ini.hour == 1 else 'A las', hi, h)


def es_del_acostado(estado):
    return bool(estado.get('muda')) and isinstance(estado.get(CLAVE), (int, float))


def muda_a_mano(estado):
    return bool(estado.get('muda')) and not es_del_acostado(estado)


def poner(estado, cfg, ahora=None):
    """Aplica el plan al entrar al acostado. Devuelve el plan aplicado, o None si no corresponde (apagado, o ya muda a
 mano: esa muda es del usuario y no se le pone término). 'ya' = muda con término; 'luego' = queda programada."""
    p = plan(cfg, ahora)
    if not p:
        return None
    if p[0] == 'ya':
        if muda_a_mano(estado):
            return None
        estado['muda'] = True
        estado[CLAVE] = p[1].timestamp()
        estado.pop(PROG, None)
    else:
        estado[PROG] = p[1].timestamp()
    return p


def cancelar(estado):
    """El usuario tocó la muda a mano: se borra el término (la muda queda como él la dejó). True si había término."""
    return estado.pop(CLAVE, None) is not None


def quitar(estado):
    """Sale del acostado (modo escritorio): borra lo programado y, si la muda era del acostado, vuelve a hablar.
 True si la desmuteó."""
    estado.pop(PROG, None)
    if es_del_acostado(estado):
        estado['muda'] = False
        estado.pop(CLAVE, None)
        return True
    estado.pop(CLAVE, None)
    return False


def revisar(estado, cfg=None, ahora=None):
    """Llamar seguido y al arrancar. Devuelve 'vencida' (se desmuteó), 'empieza' (llegó la hora programada: muda),
 'sigue' (muda del acostado vigente) o None."""
    ahora = ahora or _dt.datetime.now()
    t = ahora.timestamp()
    prog = estado.get(PROG)
    if prog is not None and (isinstance(prog, bool) or not isinstance(prog, (int, float))):
        estado.pop(PROG, None)           # basura
        prog = None
    if prog is not None and t >= prog:
        estado.pop(PROG, None)
        ini = _dt.datetime.fromtimestamp(prog)
        hasta = hora_cfg(cfg or {}) or (9, 0)
        fin = _siguiente(ini, hasta)
        if t < fin.timestamp() and not muda_a_mano(estado):
            estado['muda'] = True
            estado[CLAVE] = fin.timestamp()
            return 'empieza'
    hasta_t = estado.get(CLAVE)
    if hasta_t is None:
        return None
    if not isinstance(hasta_t, (int, float)) or isinstance(hasta_t, bool) or not estado.get('muda'):
        estado.pop(CLAVE, None)          # basura o la muda ya se quitó por otro lado
        return None
    if t >= hasta_t:
        estado['muda'] = False
        estado.pop(CLAVE, None)
        return 'vencida'
    return 'sigue'


def hora_de(estado):
    """'9' / '9:30' del término guardado (para los avisos), o ''."""
    hasta = estado.get(CLAVE)
    if not isinstance(hasta, (int, float)):
        return ''
    d = _dt.datetime.fromtimestamp(hasta)
    return texto_hora((d.hour, d.minute))
