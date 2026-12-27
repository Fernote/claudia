"""Fin de semana sin pega (21-11). Pedido del usuario: "el fin de semana, a no ser que te lo indique, o tenga una
entrega el lunes, nada de mensajes de pega".

Filtro central, 0 tokens. Los avisos que Claude da POR SU CUENTA sobre trabajo (resumen de la mañana de entregas,
avisos 7/3/1, semáforo, Slack, correos, preguntas de actas, pendientes de información, cierre del día,
vulnerabilidades, pistas de cambio de fecha, entregas de la iniciativa, plan de la semana, y desde la tarde del 21-11
también los avisos de reuniones del calendario, tema 'reuniones') preguntan aquí antes
de hablar:

 bloquear_fd(fd, tema) -> True = callar (sábado o domingo, sin excepción)

Estados del día (estado()):
 - 'normal' : lunes a viernes, o config `finde_sin_pega` false.
 - 'avisar' : finde, pero el usuario dijo "este finde avísame de el trabajo" / "hoy sí avísame del trabajo".
 - 'solo_entregas' : finde con una entrega pendiente para el próximo día hábil (el lunes) o el mismo finde: pasan
 SOLO los avisos de entregas (tema 'entregas'); lo demás sigue callado.
 - 'callar' : finde sin entrega el lunes, o el usuario dijo "no me hables de el trabajo" (gana aunque haya
 entrega el lunes).
Lo que se calla no se marca como dicho: el lunes sale solo (resumen de la mañana, vulnerabilidades guardadas...).
Lo que el usuario PREGUNTA por voz nunca pasa por aquí (se responde normal). Las tareas silenciosas (actas, Drive,
juntar TDR, etiquetas) siguen; solo no avisan.

La excepción por voz dura hasta el lunes siguiente (memoria\\finde_pega.json: {"modo": "avisar"|"callar",
"hasta": "AAAA-MM-DD"}). 04-12: "modo no pega" / "no me hables de el trabajo" dicho de lunes a viernes calla DESDE YA
hasta el próximo día hábil (viernes -> lunes); "sal del modo no pega" lo quita.
"""
import datetime as dt
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'finde_pega.json')
TEMAS_ENTREGA = ('entregas',)          # lo único que pasa con una entrega el lunes
_LOCK = threading.Lock()


# ------------------------------------------------------------------ fechas
def es_finde(f):
    return f.weekday() >= 5


def _es_feriado(f, feriados=()):
    try:
        import dia_a_dia
        return dia_a_dia.es_feriado(f, feriados)
    except Exception:
        return False


def proximo_habil(hoy, feriados=()):
    """1.er día hábil DESPUÉS de hoy (el lunes; si el lunes es feriado, el martes...)."""
    f = hoy + dt.timedelta(days=1)
    for _ in range(14):
        if f.weekday() < 5 and not _es_feriado(f, feriados):
            return f
        f += dt.timedelta(days=1)
    return f


def lunes_siguiente(hoy):
    """El lunes que viene (desde sábado = +2, domingo = +1, lunes = +7)."""
    return hoy + dt.timedelta(days=7 - hoy.weekday())


def entregas_lunes(datos, hoy, feriados=()):
    """Entregas pendientes entre hoy y el próximo día hábil (incluido). datos = Entregas.datos()."""
    hasta = proximo_habil(hoy, feriados).isoformat()
    desde = hoy.isoformat()
    out = []
    lista = (datos.get('entregas') or []) if isinstance(datos, dict) else []
    for e in lista:
        if not isinstance(e, dict) or e.get('estado', 'pendiente') != 'pendiente':
            continue
        f = str(e.get('fecha') or '')[:10]
        if desde <= f <= hasta:
            out.append(e)
    return out


# ------------------------------------------------------------------ excepción por voz
def cargar(ruta=None):
    try:
        with open(ruta or ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar(d, ruta=None):
    ruta = ruta or ARCHIVO
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        tmp = ruta + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, ruta)
        return True
    except Exception:
        return False


def modo_voz(hoy, ruta=None):
    """'avisar' | 'callar' | None (lo dicho por voz, si sigue vigente)."""
    d = cargar(ruta)
    m = d.get('modo')
    if m not in ('avisar', 'callar'):
        return None
    if hoy.isoformat() >= str(d.get('hasta') or ''):
        return None
    return m


def poner(modo, hoy=None, ruta=None, cfg=None):
    hoy = hoy or dt.date.today()
    if modo == 'callar' and not es_finde(hoy):
        # 04-12: "modo no pega" dicho de lunes a viernes = desde ya hasta el próximo día hábil (viernes -> lunes)
        hasta = proximo_habil(hoy, (cfg or {}).get('feriados_extra') or ())
    else:
        hasta = lunes_siguiente(hoy)
    with _LOCK:
        guardar({'modo': modo, 'hasta': hasta.isoformat(), 'dicho': dt.datetime.now().isoformat(timespec='seconds')},
                ruta)
    return hasta


def quitar(ruta=None):
    """04-12: "sal del modo no pega": borra lo dicho por voz (vuelve a lo normal del día)."""
    with _LOCK:
        guardar({'modo': None, 'hasta': '', 'dicho': dt.datetime.now().isoformat(timespec='seconds')}, ruta)


_DIAS = ('lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo')


def _dia_txt(hoy, hasta):
    if hasta == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el ' + _DIAS[hasta.weekday()]


# ------------------------------------------------------------------ estado
def estado(cfg, hoy, datos_f=None, ruta=None, feriados=()):
    """'normal' | 'avisar' | 'solo_entregas' | 'callar'. datos_f() -> Entregas.datos() (solo se llama en finde)."""
    if not (cfg or {}).get('finde_sin_pega', True):
        return 'normal'
    if not es_finde(hoy):
        # 04-12: "modo no pega" dicho un día de semana calla desde ya (hasta el próximo día hábil)
        return 'callar' if modo_voz(hoy, ruta) == 'callar' else 'normal'
    m = modo_voz(hoy, ruta)
    if m == 'avisar':
        return 'avisar'
    if m == 'callar':
        return 'callar'
    # 29-11 (_antes_finde_sin_entregas): el usuario pidió NADA de pega el finde, ni entregas del lunes.
    if not (cfg or {}).get('finde_avisar_entregas_lunes', False):
        return 'callar'
    try:
        datos = datos_f() if datos_f is not None else None
    except Exception:
        datos = None
    return 'solo_entregas' if entregas_lunes(datos, hoy, feriados) else 'callar'


def bloquea(est, tema='trabajo'):
    return est == 'callar' or (est == 'solo_entregas' and tema not in TEMAS_ENTREGA)


def _cfg_de(fd):
    J = getattr(fd, 'J', None)
    c = getattr(J, 'CFG', None)
    if isinstance(c, dict):
        return c
    c = getattr(fd, 'cfg_dict', None)
    return c if isinstance(c, dict) else {}


def estado_fd(fd, ahora=None):
    """Estado para FuncionesDia (o un objeto parecido). Caché de 1 minuto. En pruebas (J.EN_PRUEBA) siempre
 'normal' salvo que el objeto tenga finde_en_prueba = True (así las pruebas viejas no cambian en finde)."""
    J = getattr(fd, 'J', None)
    if getattr(J, 'EN_PRUEBA', False) and not getattr(fd, 'finde_en_prueba', False):
        return 'normal'
    if isinstance(ahora, (int, float)):
        ahora_dt = dt.datetime.fromtimestamp(ahora)
    else:
        ahora_dt = ahora or dt.datetime.now()
    hoy = ahora_dt.date()
    cfg = _cfg_de(fd)
    if not cfg.get('finde_sin_pega', True):
        return 'normal'
    clave = (hoy.isoformat(), ahora_dt.strftime('%H%M'))
    c = getattr(fd, '_finde_cache', None)
    if c and c[0] == clave and not getattr(fd, 'finde_en_prueba', False):
        return c[1]
    # 04-12: de lunes a viernes solo cuenta el "modo no pega" por voz (lee un json chico, 1 vez por minuto)

    def datos():
        ent = getattr(fd, '_ent', None)
        o = ent() if callable(ent) else None
        return o.datos(ahora_dt) if o is not None else None
    est = estado(cfg, hoy, datos, ruta=getattr(fd, 'finde_ruta', None), feriados=cfg.get('feriados_extra') or [])
    try:
        fd._finde_cache = (clave, est)
    except Exception:
        pass
    ant = getattr(fd, '_finde_ultimo', None)
    if ant != (hoy, est) and (est != 'normal' or es_finde(hoy)):     # 04-12: sin anotar "normal" cada día hábil
        try:
            fd._finde_ultimo = (hoy, est)
            # 26-12: se quitaron los mensajes "Finde sin pega: ..." del registro (sin ruido).
        except Exception:
            pass
    return est


def bloquear_fd(fd, tema='trabajo', ahora=None):
    """True = este aviso de pega se calla hoy. Nunca rompe (ante un error, deja pasar)."""
    try:
        est = estado_fd(fd, ahora)
    except Exception:
        return False
    b = bloquea(est, tema)
    if b:
        hoy = dt.date.today().isoformat()
        vistos = getattr(fd, '_finde_callados', None)
        if not isinstance(vistos, dict) or vistos.get('_dia') != hoy:
            vistos = {'_dia': hoy}
        if tema not in vistos:
            vistos[tema] = True
            try:
                fd._finde_callados = vistos
            except Exception:
                pass
    return b


# ------------------------------------------------------------------ voz
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_INI = r'^(?:(?:oye|claude|claude|claude|claude|claude|claudia|ya|ahora|porfa|por favor|mejor|y|pero|ok|oka|bueno)\s+)*'
_FIN = r'(?:\s+(?:por favor|porfa|claude|claude|claude|claude|claude|po|ya|eh|igual|tambien|nomas))*$'
_PEGA = r'(?:de |del |de la |de las |de los |sobre (?:la |el |las |los )?)?(?:pega|trabajo|chamba|pegas|proyectos)'
_CUANDO = (r'(?:este |el |esta |en el |durante el |todo el )?(?:finde|fin de semana|fin de)|hoy|hoy dia|manana|'
           r'este sabado|este domingo|el sabado|el domingo|hoy sabado|hoy domingo')
_SI = r'(?:si |igual |igual si |tambien )?'
_AVISA = (r'(?:avisame|avisarme|avisa|avises|hablame|hablarme|me hables|me avises|dime|decirme|me digas|'
          r'cuentame|contarme|me cuentes|recuerdame|recordarme|me recuerdes|comentame|mandame|mandarme|me mandes)')
_MENSAJES = r'(?:(?:los |tus )?(?:avisos|mensajes|cosas|temas))?\s*'
_PUEDE = r'(?:(?:puedes|podis|podes|quiero que|necesito que)\s+)?'

AVISAR = re.compile(
    _INI + r'(?:'
    r'(?:(?:' + _CUANDO + r')\s+)?' + _SI + _PUEDE + _AVISA + r'\s+' + _MENSAJES + _PEGA +
    r'\s+(?:' + _CUANDO + r')(?:\s+(?:tambien|igual))?'
    r'|(?:' + _CUANDO + r')\s+' + _SI + _PUEDE + _AVISA + r'\s+' + _MENSAJES + _PEGA +
    r')' + _FIN)

CALLAR = re.compile(
    _INI + r'(?:(?:' + _CUANDO + r')\s+)?(?:'
    r'(?:no|ya no|nunca)\s+' + _PUEDE + r'(?:me\s+)?(?:hables|avises|digas nada|comentes|cuentes nada|recuerdes nada|'
    r'mandes)\s+(?:nada\s+)?' + _MENSAJES + _PEGA +
    r'|(?:no|ya no)\s+quiero\s+(?:saber\s+(?:nada\s+)?|que\s+me\s+(?:hables|avises|digas nada)\s+)' + _PEGA +
    r'|nada\s+(?:de|del)\s+(?:la\s+)?(?:pega|trabajo|chamba)' +
    r')(?:\s+(?:' + _CUANDO + r'))?' + _FIN)

# 04-12 (_antes_modo_no_pega_20261204): "modo no pega" (escrito un viernes 21:25, Claude lo tomó por "modo conversar").
# Desde ahora el "callar" por voz vale CUALQUIER día (no solo sáb/dom) hasta el próximo día hábil.
_MODO_NP = r'(?:modo|el modo)\s+(?:no|sin|cero)\s+(?:pega|trabajo|chamba|pegas)'
_PONTE = (r'(?:(?:activa|activar|activame|pon|ponte|ponte en|pasate a|pasa a|cambia a|cambiate a|entra en|entra al|'
          r'quiero|quiero el|dame el)\s+)?(?:(?:el|en|al)\s+)?')
MODO_CALLAR = re.compile(_INI + _PONTE + _MODO_NP + r'(?:\s+(?:' + _CUANDO + r'|ahora|por hoy))?' + _FIN)
QUITAR = re.compile(
    _INI + r'(?:'
    r'(?:sal|salte|salir|sacame|quita|quitame|saca|desactiva|desactivar|apaga|termina|terminar|cancela|para)\s+'
    r'(?:(?:del|el|de|al)\s+)?' + _MODO_NP +
    r'|(?:vuelve|volver|volvamos|vuelve al|ponte en|pon el|activa el|activa)\s+(?:al\s+|el\s+|en\s+)?modo\s+'
    r'pega'                                       # "modo trabajo" / "modo normal" son de modo_jugar / ajustes_voz
    r'|modo\s+pega'
    r'|ya\s+puedes\s+(?:hablarme|avisarme)\s+' + _MENSAJES + _PEGA +
    r')' + _FIN)


def entender(t):
    """'avisar' | 'callar' | 'quitar' | None."""
    n = normalizar(t)
    if not n or len(n.split()) > 16:
        return None
    if QUITAR.match(n):
        return 'quitar'
    if CALLAR.match(n) or MODO_CALLAR.match(n):
        return 'callar'
    if AVISAR.match(n):
        return 'avisar'
    return None


def responder(que, hoy=None, ruta=None, cfg=None):
    """Guarda el modo y devuelve la frase."""
    hoy = hoy or dt.date.today()
    apagado = not (cfg or {}).get('finde_sin_pega', True)
    if que == 'quitar':                                   # 04-12: "sal del modo no pega"
        quitar(ruta)
        if es_finde(hoy) and not apagado:
            f = 'Ya, saqué el modo no pega. Igual es fin de semana: si quieres avisos de pega, dime "avísame de la pega".'
        else:
            f = 'Ya, salí del modo no pega. Vuelvo a avisarte de la pega.'
        return f
    hasta = poner(que, hoy, ruta, cfg)
    if que == 'callar' and not es_finde(hoy):             # 04-12: vale desde ya (antes solo para el finde)
        f = 'Ya, modo no pega: nada de pega hasta %s. Si me preguntas algo, igual te respondo.' % _dia_txt(hoy, hasta)
        if apagado:
            f += ' Ojo: el fin de semana sin pega está apagado en la configuración.'
        return f
    if que == 'avisar':
        if es_finde(hoy):
            f = 'Ya, este finde te aviso de la pega hasta el lunes.'
        else:
            f = 'Ya, este fin de semana sí te aviso de la pega.'
    else:
        if es_finde(hoy):
            f = 'Ya, nada de pega hasta el lunes, aunque haya entregas. Si me preguntas algo, igual te respondo.'
        else:
            f = 'Ya, este fin de semana nada de pega, aunque haya entregas el lunes.'
    if apagado:
        f += ' Ojo: el fin de semana sin pega está apagado en la configuración.'
    return f


def hacer_voz(fd, t):
    """Para FuncionesDia.entender: True si la frase era de aquí (y ya respondió)."""
    que = entender(t)
    if not que:
        return False
    cfg = _cfg_de(fd)
    ruta = getattr(fd, 'finde_ruta', None)
    J = getattr(fd, 'J', None)
    if ruta is None and getattr(J, 'EN_PRUEBA', False):       # pruebas: nunca memoria\ real
        ruta = os.path.join(getattr(J, 'BASE', BASE), 'tmp', 'prueba_finde_pega', 'finde_pega.json')
    frase = responder(que, dt.date.today(), ruta, cfg)
    try:
        fd._finde_cache = None
    except Exception:
        pass
    fd.decir(frase, recordar=False)
    return True
