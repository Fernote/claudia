"""Semáforo de riesgo por proyecto (06-11, TODO LOCAL: 0 tokens).

Cruza las horas dedicadas a cada proyecto en los últimos 7 días (horas.py, memoria\\horas\\) con la próxima encargo
(encargos.Encargos.datos(): memoria\\encargos.json + encargos_manual.json).
- rojo: encargo en <= 3 días hábiles y menos de `semaforo_horas_min` horas (4) en los últimos 7 días,
 o encargo vencida sin marcar (atrasada, o "pasada" de hace <= `semaforo_vencida_dias` (7) días).
- amarillo: encargo en <= 7 días corridos, o fechas "por confirmar".
- verde: el resto.
Lo usan dia_a_dia.resumen (resumen de la mañana: 1.er día hábil de la semana, jueves y viernes),
funciones_dia (voz: "Claude, ¿cómo van mis proyectos?", "semáforo de proyectos") y celular_servidor (GET /trabajo).
Detalle: docs\\HISTORIAL_TECNICO.md "Semáforo de proyectos (06-11)".
"""
import datetime as dt
import re
import unicodedata

ORDEN = {'rojo': 0, 'amarillo': 1, 'verde': 2}
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _fecha(e):
    try:
        return dt.date.fromisoformat(str(e.get('fecha'))[:10])
    except Exception:
        return None


def habiles_hasta(hoy, f, feriados=()):
    """Días hábiles desde mañana hasta f (incluido). Hoy = 0."""
    try:
        import dia_a_dia as D
        es_habil = lambda d: D.es_habil(d, feriados)
    except Exception:
        es_habil = lambda d: d.weekday() < 5
    n, d = 0, hoy
    while d < f:
        d += dt.timedelta(days=1)
        if es_habil(d):
            n += 1
    return n


def _horas_de(proyecto, horas_proy, lista_alias=None):
    """Segundos dedicados al proyecto de encargos (nombre largo) según horas.py (nombre corto)."""
    np_ = normalizar(proyecto)
    nombre = None
    if lista_alias:
        try:
            import horas
            nombre = horas.buscar_proyecto(proyecto, lista_alias)
        except Exception:
            nombre = None
    total = 0
    for p, s in (horas_proy or {}).items():
        if not p or normalizar(p) in ('sin proyecto', ''):
            continue
        if (nombre and p == nombre) or normalizar(p) == np_ or (len(normalizar(p)) >= 4 and
                                                               (' %s ' % normalizar(p)) in (' %s ' % np_)):
            total += int(s or 0)
    return total


def calcular(datos, horas_proy, hoy, horas_min=4, feriados=(), vencida_dias=7, lista_alias=None):
    """Puro (pruebas). datos = dict de encargos (encargos, por_confirmar); horas_proy = {proyecto: segundos} de los
 últimos 7 días. -> lista de {proyecto, color, motivo, proxima, fecha, habiles, dias, horas, por_confirmar}."""
    datos = datos or {}
    ent = [e for e in datos.get('encargos') or [] if isinstance(e, dict) and _fecha(e)]
    pcs = [e for e in datos.get('por_confirmar') or [] if isinstance(e, dict)]
    proys = []
    for e in ent + pcs:
        p = (e.get('proyecto') or '').strip()
        if p and p not in proys:
            proys.append(p)
    out = []
    for p in proys:
        mias = [e for e in ent if e.get('proyecto') == p]
        n_pc = len([e for e in pcs if e.get('proyecto') == p])
        seg = _horas_de(p, horas_proy, lista_alias)
        h = round(seg / 3600.0, 1)
        venc = [e for e in mias if _fecha(e) < hoy and (
            e.get('estado') in ('atrasado', 'atrasada') or (e.get('estado') == 'pendiente') or
            (e.get('estado') == 'pasada' and (hoy - _fecha(e)).days <= int(vencida_dias)))]
        prox = sorted([e for e in mias if e.get('estado') == 'pendiente' and _fecha(e) >= hoy],
                      key=lambda e: (e['fecha'], e.get('hora') or ''))
        r = {'proyecto': p, 'color': 'verde', 'motivo': '', 'proxima': '', 'fecha': '', 'habiles': None,
             'dias': None, 'horas': h, 'por_confirmar': n_pc}
        if prox:
            f = _fecha(prox[0])
            r.update(proxima=str(prox[0].get('entregable') or ''), fecha=f.isoformat(),
                     habiles=habiles_hasta(hoy, f, feriados), dias=(f - hoy).days)
        if venc:
            v = sorted(venc, key=lambda e: e['fecha'])[-1]
            r.update(color='rojo', motivo='vencida', vencida=str(v.get('entregable') or ''),
                     fecha_vencida=v['fecha'][:10])
        elif prox and r['habiles'] <= 3 and h < float(horas_min):
            r.update(color='rojo', motivo='pocas_horas')
        elif prox and r['dias'] <= 7:
            r.update(color='amarillo', motivo='cerca')
        elif n_pc:
            r.update(color='amarillo', motivo='por_confirmar')
        out.append(r)
    out.sort(key=lambda r: (ORDEN[r['color']], r['dias'] if r['dias'] is not None else 999, r['proyecto']))
    return out


# ------------------------------------------------------------------ frases
def corto(p, lista_alias=None):
    """Nombre corto para decirlo ('Sistema de permisos Alfa' -> 'Alfa')."""
    if lista_alias:
        try:
            import horas
            n = horas.buscar_proyecto(p, lista_alias)
            if n:
                return n
        except Exception:
            pass
    return p


def _cuando(r, hoy):
    d = r['dias']
    if d == 0:
        return 'vence hoy'
    if d == 1:
        return 'vence mañana'
    f = dt.date.fromisoformat(r['fecha'])
    return 'vence el %s %d' % (DIAS[f.weekday()], f.day) if d <= 7 else 'vence el %d/%d' % (f.day, f.month)


def _horas_txt(h):
    if h <= 0:
        return 'no le has dedicado horas esta semana'
    if h < 1:
        return 'le dedicaste menos de una hora esta semana'
    hh = int(round(h))
    return 'le dedicaste %d hora%s esta semana' % (hh, '' if hh == 1 else 's')


def frase_proyecto(r, hoy, lista_alias=None):
    p = corto(r['proyecto'], lista_alias)
    if r['motivo'] == 'vencida':
        f = dt.date.fromisoformat(r['fecha_vencida'])
        t = '%s en rojo: tiene una encargo vencida el %d/%d sin marcar' % (p, f.day, f.month)
        if r.get('dias') is not None and r['dias'] <= 7:
            t += ', y la siguiente %s' % _cuando(r, hoy)
        return t
    if r['motivo'] == 'pocas_horas':
        return '%s en rojo: %s y %s' % (p, _cuando(r, hoy), _horas_txt(r['horas']))
    if r['motivo'] == 'cerca':
        return '%s en amarillo: %s' % (p, _cuando(r, hoy))
    if r['motivo'] == 'por_confirmar':
        n = r['por_confirmar']
        return '%s en amarillo: tiene %d fecha%s por confirmar' % (p, n, '' if n == 1 else 's')
    return '%s en verde' % p


def frase(lista, hoy, lista_alias=None, maximo=6, con_verdes=False):
    """'Semáforo de proyectos. Proyecto Alfa en rojo: ...; Proyecto Beta en amarillo: ....' ('' si no hay rojos ni amarillos y
 con_verdes es False)."""
    malos = [r for r in lista if r['color'] in ('rojo', 'amarillo')]
    if not malos:
        if not con_verdes:
            return ''
        return 'Tus proyectos van en verde: ninguno tiene encargos cerca ni vencidas.' if lista else \
            'No tengo proyectos con encargos para armar el semáforo.'
    fuertes = [r for r in malos if r['motivo'] != 'por_confirmar']
    pc = [corto(r['proyecto'], lista_alias) for r in malos if r['motivo'] == 'por_confirmar']
    partes = [frase_proyecto(r, hoy, lista_alias) for r in fuertes[:maximo]]
    if len(fuertes) > maximo:
        partes.append('Y %d más' % (len(fuertes) - maximo))
    if pc:                          # juntas en una sola frase corta
        partes.append('En amarillo por fechas por confirmar: %s' % (
            pc[0] if len(pc) == 1 else ', '.join(pc[:-1]) + ' y ' + pc[-1]))
    # 16-11 (listas_texto.py): "; " entre proyectos = en el globo/historial/celular se ve uno por línea
    t = 'Semáforo de proyectos. ' + '; '.join(partes)
    verdes = len(lista) - len(malos)
    if con_verdes and verdes:
        t += '. %d en verde' % verdes
    return t + '.'


def para_celular(lista, hoy, lista_alias=None):
    return [{'proyecto': corto(r['proyecto'], lista_alias), 'proyecto_largo': r['proyecto'], 'color': r['color'],
             'motivo': r['motivo'], 'texto': frase_proyecto(r, hoy, lista_alias), 'horas_semana': r['horas'],
             'proxima': r['proxima'], 'fecha': r['fecha'], 'dias_habiles': r['habiles']} for r in lista]


# ------------------------------------------------------------------ con los objetos reales
def horas_7_dias(reg, hoy):
    try:
        return (reg.totales(hoy - dt.timedelta(days=6), hoy) or {}).get('proyectos') or {}
    except Exception:
        return {}


def desde_objetos(obj_encargos, reg_horas, ahora=None, cfg=None):
    """(lista, hoy, lista_alias) con Encargos y horas.Registro reales. cfg(clave, defecto)."""
    cfg = cfg or (lambda k, d=None: d)
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date() if isinstance(ahora, dt.datetime) else ahora
    datos = obj_encargos.datos(ahora if isinstance(ahora, dt.datetime) else None) if obj_encargos else {}
    alias = None
    hp = {}
    if reg_horas is not None:
        hp = horas_7_dias(reg_horas, hoy)
        try:
            alias = reg_horas.lista()
        except Exception:
            alias = None
    lista = calcular(datos or {}, hp, hoy, horas_min=float(cfg('semaforo_horas_min', 4) or 4),
                     feriados=cfg('feriados_extra', []) or [], vencida_dias=int(cfg('semaforo_vencida_dias', 7) or 7),
                     lista_alias=alias)
    return lista, hoy, alias


# ------------------------------------------------------------------ voz
_VOZ = re.compile(r'\b(?:semaforo (?:de |del |de mis |de los )?proyectos?|semaforo de riesgo|'
                  r'como (?:van|vamos|voy|andan|estan|ando)(?: con)? (?:mis|los|con mis|con los) proyectos|'
                  r'(?:que|cual(?:es)?) proyectos? (?:esta|estan|va|van) (?:en riesgo|en rojo|atrasados?|atrasado)|'
                  r'riesgo de (?:mis |los )?proyectos)\b')


def entender(t):
    return bool(_VOZ.search(normalizar(t)))
