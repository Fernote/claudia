"""Preparar la semana (11-11, TODO LOCAL: 0 tokens).

El 1.er día hábil de la semana (lunes, o martes si el lunes es feriado), justo después del resumen de la mañana, Claude
da un resumen corto de la semana (máx. ~5 frases):
 - reuniones de la semana (calendario.py): cuántas, el día más cargado y las importantes;
 - entregas de la semana (entregas.Entregas.datos(), las mismas de dia_a_dia.py);
 - proyectos en rojo/amarillo (semaforo.py);
 - horas de la semana pasada (horas.py): total de trabajo y extras.
El detalle (reuniones por día, todas las entregas, motivos del semáforo) va al globo/historial y al celular.
Por voz cualquier día: "Claude, ¿cómo viene mi semana?", "prepara mi semana", "resumen de la semana".
Sábado y domingo, la voz habla de la semana que viene. Config "semana_resumen" (true).
Lo usa funciones_dia.py (_semana_voz, _vuelta_semana). Detalle: docs\\HISTORIAL_TECNICO.md "Preparar la semana (11-11)".
"""
import datetime as dt
import json
import os
import re
import unicodedata

DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MAX_IMPORTANTES = 3
# palabras que hacen "importante" una reunión (además del nombre de un proyecto con entrega esta semana o en rojo)
_IMPORTANTE = re.compile(r'\b(?:cliente|comite|directorio|presentacion|revision|entrega|hito|kick ?off|inicio|'
                         r'cierre|contraparte|mandante|organismo|ministerio|seremi|evaluacion|consejo|directiva|'
                         r'gerencia|gerente|jefatura|validacion|aprobacion|licitacion|propuesta)\b')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ voz
_VOZ = re.compile(
    r'\b(?:'
    r'como (?:viene|se viene|va a estar|esta|estara|pinta|se ve) (?:mi|la|esta) semana|'
    r'como (?:viene|se viene|pinta) la semana que viene|'
    r'(?:prepara\w*|organiza\w*|planifica\w*) (?:mi|la|esta) semana|'
    r'(?:resumen|panorama|balance) (?:de |de la |de mi |de esta )?semana(?:l)?|'
    r'resumen semanal|'
    r'que me espera (?:esta|la) semana'
    r')\b')
_NO = re.compile(r'\bhoras?\b|\bpasada\b|\bjuga\w*\b|\bjuegos?\b|\bgratis\b|\bvence\w*\b|\bentregas?\b|'
                 r'\breuniones?\b|\bmusica\b|\bcanciones?\b')


def entender(t):
    """True si pide el resumen de la semana. No toma 'resumen de mis horas de la semana' (horas.py), 'qué vence
 esta semana' (entregas), 'qué reuniones tengo esta semana' (calendario) ni 'semáforo'."""
    n = normalizar(t)
    n = re.sub(r'^(?:oye |hey )?claude\s+', '', n)
    if not n or len(n.split()) > 14:
        return False
    return bool(_VOZ.search(n)) and not _NO.search(n)


# ------------------------------------------------------------------ fechas
def rango_semana(hoy):
    """(desde, hasta, cuando): de hoy al domingo; sábado y domingo = la semana que viene (lunes a domingo)."""
    if hoy.weekday() >= 5:
        lun = hoy + dt.timedelta(days=7 - hoy.weekday())
        return lun, lun + dt.timedelta(days=6), 'la semana que viene'
    return hoy, hoy + dt.timedelta(days=6 - hoy.weekday()), 'esta semana'


def semana_pasada(hoy):
    lun = hoy - dt.timedelta(days=hoy.weekday() + 7)
    return lun, lun + dt.timedelta(days=6)


def clave_semana(f):
    return '%d-S%02d' % f.isocalendar()[:2]


MAX_DIAS_TODO_DIA = 400            # 26-11: tope de días por evento "todo el día" (el rango pedido es mucho menor)


def _dias_todo_el_dia(e, f, desde, hasta):
    """Días (date) que cubre un evento de todo el día dentro de [desde, hasta]. Sin fin válido = solo su día."""
    fin = e.get('fin')
    if isinstance(fin, dt.datetime):
        fin = fin.date()
    elif not isinstance(fin, dt.date):
        try:
            fin = dt.date.fromisoformat(str(fin)[:10])
        except (TypeError, ValueError):
            fin = None
    if fin is None or fin <= f:
        fin = f + dt.timedelta(days=1)
    out, d = [], max(f, desde)
    while d < fin and d <= hasta and len(out) < MAX_DIAS_TODO_DIA:
        out.append(d)
        d += dt.timedelta(days=1)
    return out


def _fecha_ev(e):
    i = e.get('inicio')
    if isinstance(i, dt.datetime):
        return i.date()
    if isinstance(i, dt.date):
        return i
    try:
        return dt.date.fromisoformat(str(i)[:10])
    except Exception:
        return None


def _hora(e):
    i = e.get('inicio')
    if isinstance(i, dt.datetime):
        return i.hour, i.minute
    try:
        h, m = str(e.get('hora_inicio') or '').split(':')[:2]
        return int(h), int(m)
    except Exception:
        return None


def hora_hablada(e):
    hm = _hora(e)
    if not hm:
        return ''
    h, m = hm
    base = 'a la una' if h == 1 else 'a las %d' % h
    if m == 0:
        return base
    if m == 30:
        return base + ' y media'
    return '%s:%02d' % (base, m)


def _minutos(e):
    i, f = e.get('inicio'), e.get('fin')
    if isinstance(i, dt.datetime) and isinstance(f, dt.datetime):
        return (f - i).total_seconds() / 60.0
    return 0


def _s(n):
    return '' if n == 1 else 's'


def _lista_es(partes):
    partes = [p for p in partes if p]
    if not partes:
        return ''
    return partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' y ' + partes[-1]


def _corto(t, maximo=50):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    if len(t) <= maximo:
        return t
    return t[:maximo].rsplit(' ', 1)[0].rstrip(' ,;:-+') + '...'


def _horas(seg):
    h = seg / 3600.0
    if h < 1:
        return 'menos de una hora' if seg >= 60 else 'nada'
    hh = int(round(h))
    return '%d hora%s' % (hh, _s(hh))


# ------------------------------------------------------------------ armar (puro: lo usan las pruebas)
def reuniones_de(eventos, desde, hasta):
    """Reuniones con hora (no canceladas) entre desde y hasta (fechas incluidas), en orden."""
    out = []
    for e in eventos or []:
        if not isinstance(e, dict) or e.get('todo_el_dia') or e.get('cancelado'):
            continue
        f = _fecha_ev(e)
        if f and desde <= f <= hasta:
            out.append(e)
    out.sort(key=lambda e: (_fecha_ev(e), _hora(e) or (0, 0)))
    return out


def es_importante(e, proyectos=()):
    tit = normalizar(e.get('titulo'))
    if _IMPORTANTE.search(tit) or _minutos(e) >= 120:
        return True
    for p in proyectos or ():
        np_ = normalizar(p)
        if np_ and len(np_) >= 3 and re.search(r'\b%s\b' % re.escape(np_), tit):
            return True
    return False


def entregas_de(entregas, desde, hasta):
    out = []
    for e in entregas or []:
        if not isinstance(e, dict) or e.get('estado') != 'pendiente':
            continue
        try:
            f = dt.date.fromisoformat(str(e.get('fecha'))[:10])
        except Exception:
            continue
        if desde <= f <= hasta:
            out.append(e)
    out.sort(key=lambda e: (e['fecha'], e.get('hora') or '', e.get('proyecto') or ''))
    return out


def _nombre_entrega(e, corto_f=None):
    p = e.get('proyecto') or ''
    pc = corto_f(p) if (corto_f and p) else p
    ent = _corto(e.get('entregable'), 45)
    if not pc or normalizar(pc) in normalizar(ent):
        return ent
    return '%s de %s' % (ent, pc)


def _dia_txt(f, hoy):
    if f == hoy:
        return 'hoy'
    if f == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el %s' % DIAS[f.weekday()]


def armar(hoy, eventos=None, entregas=None, semaforo_lista=None, horas_tot=None, corto_f=None, cal_ok=True):
    """{'voz': ~5 frases, 'detalle': texto largo (globo/historial/celular), 'vacio': bool}.
 eventos: los de calendario (dicts con inicio/fin/titulo/todo_el_dia); entregas: las de Entregas.datos();
 semaforo_lista: semaforo.calcular(); horas_tot: horas.Registro.totales(semana pasada) o None;
 corto_f(proyecto) -> nombre corto; cal_ok False = no hay calendario conectado."""
    desde, hasta, cuando = rango_semana(hoy)
    voz, det = [], []
    titulo = 'Tu semana' if cuando == 'esta semana' else 'La semana que viene'
    det.append('%s (%s a %s %d/%d)' % (titulo.upper(), DIAS[desde.weekday()], DIAS[hasta.weekday()],
                                      hasta.day, hasta.month))
    # --- entregas (antes que las reuniones: sirven para marcar reuniones importantes)
    ents = entregas_de(entregas, desde, hasta)
    rojos = [r for r in (semaforo_lista or []) if r.get('color') == 'rojo']
    amarillos = [r for r in (semaforo_lista or []) if r.get('color') == 'amarillo']
    proys = set()
    for e in ents:
        proys.add(e.get('proyecto') or '')
        if corto_f:
            proys.add(corto_f(e.get('proyecto') or ''))
    for r in rojos:
        proys.add(r.get('proyecto') or '')
        if corto_f:
            proys.add(corto_f(r.get('proyecto') or ''))
    proys.discard('')
    # --- reuniones
    if eventos is None or not cal_ok:
        det.append('Reuniones: no tengo tu calendario conectado.')
    else:
        reus = reuniones_de(eventos, desde, hasta)
        if not reus:
            voz.append('%s no tienes reuniones.' % cuando.capitalize())
            det.append('Reuniones: ninguna.')
        else:
            por_dia = {}
            for e in reus:
                por_dia.setdefault(_fecha_ev(e), []).append(e)
            imp = [e for e in reus if es_importante(e, proys)]
            t = '%s tienes %s' % (cuando.capitalize(), 'una reunión' if len(reus) == 1 else '%d reuniones' % len(reus))
            if len(por_dia) > 1:
                dia_max = max(sorted(por_dia), key=lambda f: len(por_dia[f]))
                if len(por_dia[dia_max]) >= 2:
                    t += '; el día más cargado es %s, con %d' % (_dia_txt(dia_max, hoy), len(por_dia[dia_max]))
            voz.append(t + '.')
            if imp:
                partes = ['%s %s %s' % (_corto(e.get('titulo'), 40), _dia_txt(_fecha_ev(e), hoy), hora_hablada(e))
                          for e in imp[:MAX_IMPORTANTES]]
                t = 'Importante%s: %s' % (_s(len(imp)), _lista_es([p.strip() for p in partes]))
                if len(imp) > MAX_IMPORTANTES:
                    t += ', y %d más' % (len(imp) - MAX_IMPORTANTES)
                voz.append(t + '.')
            det.append('Reuniones (%d):' % len(reus))
            for f in sorted(por_dia):
                det.append('  %s %d: %s' % (DIAS[f.weekday()].capitalize(), f.day, '; '.join(
                    '%s %s%s' % ('%02d:%02d' % _hora(e) if _hora(e) else '', _corto(e.get('titulo'), 60),
                                 ' (importante)' if e in imp else '') for e in por_dia[f])))
    # --- entregas
    if ents:
        t = '%s entrega%s %s' % ('Una' if len(ents) == 1 else str(len(ents)), _s(len(ents)), cuando)
        f0 = dt.date.fromisoformat(ents[0]['fecha'][:10])
        t += (': %s, %s' if len(ents) == 1 else '; la primera, %s, %s') % (_nombre_entrega(ents[0], corto_f),
                                                                           _dia_txt(f0, hoy))
        voz.append(t + '.')
        det.append('Entregas (%d):' % len(ents))
        for e in ents:
            f = dt.date.fromisoformat(e['fecha'][:10])
            det.append('  %s %d/%d%s: %s' % (DIAS[f.weekday()].capitalize(), f.day, f.month,
                                             ' %s' % e['hora'] if e.get('hora') else '', _nombre_entrega(e, corto_f)))
    else:
        voz.append('Sin entregas %s.' % cuando)
        det.append('Entregas: ninguna.')
    # --- semáforo
    if semaforo_lista is not None:
        nom = lambda r: corto_f(r.get('proyecto') or '') if corto_f else (r.get('proyecto') or '')
        partes = []
        if rojos:
            partes.append('en rojo %s' % _lista_es(list(dict.fromkeys(nom(r) for r in rojos))[:4]))
        if amarillos:
            partes.append('en amarillo %s' % _lista_es(list(dict.fromkeys(nom(r) for r in amarillos))[:4]))
        if partes:
            voz.append('Proyectos ' + ' y '.join(partes) + '.')
        elif semaforo_lista:
            voz.append('Tus proyectos van en verde.')
        det.append('Semáforo: ' + ('; '.join('%s %s (%s)' % (nom(r), r.get('color'), r.get('motivo'))
                                             for r in rojos + amarillos) or 'todo en verde') + '.')
    # --- horas de la semana pasada
    if horas_tot is not None:
        trab = float(horas_tot.get('trabajo') or 0)
        ext = float(horas_tot.get('extra') or 0)
        if trab >= 60:
            t = 'La semana pasada trabajaste %s' % _horas(trab)
            t += ', de ellas %s extra' % _horas(ext) if ext >= 1800 else ', sin horas extra'
            voz.append(t + '.')
            pr = sorted((horas_tot.get('proyectos') or {}).items(), key=lambda x: -x[1])
            det.append('Semana pasada: %s de trabajo, %s extra%s' % (
                _horas(trab), _horas(ext), ('. Por proyecto: ' + ', '.join(
                    '%s %s' % (p, _horas(s)) for p, s in pr[:6] if s >= 60)) if pr else ''))
        else:
            det.append('Semana pasada: no registré horas de trabajo.')
    vacio = not ents and not rojos and not amarillos and all('no tienes reuniones' in v or v.startswith('Sin ')
                                                           for v in voz)
    return {'voz': ' '.join(voz[:6]), 'detalle': '\n'.join(det), 'vacio': vacio, 'cuando': cuando}


# ------------------------------------------------------------------ cuándo decirlo solo
def toca_auto(ahora, hechas, feriados=(), hora_min=8, listo_manana=True, hora_tope=12):
    """True si toca el resumen automático: 1.er día hábil de la semana, desde hora_min, una vez por semana
 (clave en hechas), y después del resumen de la mañana (listo_manana) o, si este no llega, desde las 10."""
    try:
        import dia_a_dia as D
        primero = D.primer_habil_semana(ahora.date(), feriados)
    except Exception:
        primero = ahora.date() - dt.timedelta(days=ahora.weekday())
    if primero != ahora.date():
        return False
    if clave_semana(ahora.date()) in (hechas or ()):
        return False
    if not (hora_min <= ahora.hour < hora_tope):
        return False
    return bool(listo_manana) or ahora.hour >= 10


def cargar(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar(ruta, d):
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        import archivo_seguro           # 26-11: guardado seguro
        archivo_seguro.escribir_json(ruta, d, ensure_ascii=False, indent=1)
    except Exception:
        pass


# =====================================================================================================================
# 19-11 (idea 20): PLAN DE LA SEMANA + calendario de la app 1.14 (TODO LOCAL, 0 tokens).
# Un plan por día (lun-vie; sáb/dom solo si hay algo): reuniones del Google Calendar (solo lectura), entregas con los
# días que faltan, tareas sugeridas para adelantar cada entrega repartidas en los días previos (del último informe del
# consultor de proyectos si existe, o armadas con reglas locales), pendientes de información esperados de otros
# (memoria\pendientes_info.json si existe), horas de la semana pasada, feriados y bloques mañana/tarde según
# horas_laboral. Lo usan funciones_dia.py (voz y lunes automático) y celular_servidor.py (GET /calendario y
# POST /semana/tarea). Tareas marcadas como hechas: memoria\semana_tareas.json. Detalle: docs\HISTORIAL_TECNICO.md
# "Plan de la semana y calendario de la app (19-11)".
# =====================================================================================================================
import glob
import hashlib
import html as _html
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
MEMORIA = os.path.join(BASE, 'memoria')
INFORMES = os.path.join(BASE, 'informes')
RUTA_HECHAS = os.path.join(MEMORIA, 'semana_tareas.json')
CARPETA_PLANES = os.path.join(MEMORIA, 'semana_plan')
RUTA_PENDIENTES_INFO = os.path.join(MEMORIA, 'pendientes_info.json')
DIAS_CORTOS = ['lun', 'mar', 'mié', 'jue', 'vie', 'sáb', 'dom']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']
N_COLORES = 8                 # colores de proyecto (la app y el HTML usan la misma paleta de 8)
TAREA_MIN = 90                # lo que "ocupa" una tarea sugerida al repartirla en mañana/tarde
MAX_RANGO_DIAS = 62           # GET /calendario: como mucho ~2 meses por pedido (la vista mes pide 42 días)
MIRAR_ADELANTE = 12           # entregas hasta N días después del rango: sus tareas caen dentro del rango
DIAS_PREVIOS = 5              # las tareas de una entrega se reparten en los N días hábiles anteriores
ADELANTAR_MAX_DIAS = 14       # informe del consultor: solo si tiene menos de N días
MAX_TAREAS_ENTREGA = 6
# 19-11 tarde (calendario más simple): UNA tarea por entrega y día (con sus pasos adentro), tope por día y días
# demasiado cargados de reuniones sin sugerencias; registro grupo -> pasos para marcar/mover el grupo entero
TAREAS_DIA_MAX = 3            # tareas sugeridas (ya unificadas) por día, como máximo (si no caben, otro día con espacio)
REUNIONES_DIA_MAX_MIN = 240   # día con más de 4 h de reuniones: sin tareas sugeridas
PASOS_POR_SESION = 3          # pasos de una entrega que caben en una sesión de trabajo
SESIONES_MAX = 3              # sesiones (días) por entrega, como máximo
DIAS_EXTRA = 10               # si la ventana de 5 días está llena de reuniones, se mira hasta N hábiles antes
RUTA_GRUPOS = os.path.join(MEMORIA, 'semana_grupos.json')
EVENTOS_CACHE_S = 120
_LOCK = threading.Lock()
_EV_CACHE = {}

_ID_TAREA = re.compile(r'^[tp]_[0-9a-f]{10}$')
_LINK_MD = re.compile(r'\[([^\]]{1,200})\]\((https?://[^)\s]{1,600})\)')
_TAG = re.compile(r'\[\s*(solo t[uú]|pedir a(?:l|\s+la)?\s+[^\]]{1,60})\s*\]', re.I)
_SECRETO = re.compile(r'(?:token|key|sig|signature|password|clave|secret)=', re.I)


def _hash(*partes):
    return hashlib.sha1('|'.join(normalizar(p) for p in partes).encode('utf-8')).hexdigest()[:10]


def url_ok(u):
    u = str(u or '').strip()
    return bool(re.match(r'^https?://[^\s"\'<>\\]+$', u, re.I)) and len(u) <= 800 and not _SECRETO.search(u)


def color_proyecto(p):
    n = normalizar(p)
    return sum(n.encode('utf-8')) % N_COLORES if n else 0


def fecha_corta(f):
    return '%02d-%02d' % (f.day, f.month)


def nombre_dia(f):
    return '%s %d' % (DIAS[f.weekday()], f.day)


def lunes_de(f):
    return f - dt.timedelta(days=f.weekday())


def semana_objetivo(hoy, proxima=False):
    """(lunes, domingo) del plan: la semana de hoy (sábado y domingo = la que viene) o la próxima."""
    lun = lunes_de(hoy)
    if proxima or hoy.weekday() >= 5:
        lun += dt.timedelta(days=7)
    return lun, lun + dt.timedelta(days=6)


def titulo_plan(desde):
    return 'Plan de la semana %s al %s' % (fecha_corta(desde), fecha_corta(desde + dt.timedelta(days=4)))


def _es_feriado(f, extra=()):
    try:
        import dia_a_dia as D
        return D.es_feriado(f, extra)
    except Exception:
        return False


def _hm(s, d):
    try:
        h, m = str(s).split(':')[:2]
        return int(h) * 60 + int(m)
    except Exception:
        return d


def bloques_laborales(laboral=None):
    """{'dias': set, 'manana': (ini, fin), 'tarde': (ini, fin)} en minutos del día, desde config horas_laboral
 (lun-vie 09:00-18:00 por defecto). Almuerzo de 13 a 14 si cae dentro del horario."""
    lab = laboral if isinstance(laboral, dict) else {}
    ini, fin = _hm(lab.get('desde'), 540), _hm(lab.get('hasta'), 1080)
    if fin <= ini:
        ini, fin = 540, 1080
    dias = set(d for d in (lab.get('dias') if isinstance(lab.get('dias'), list) else [0, 1, 2, 3, 4])
               if isinstance(d, int) and 0 <= d <= 6) or {0, 1, 2, 3, 4}
    if ini < 780 and fin > 840:
        return {'dias': dias, 'manana': (ini, 780), 'tarde': (840, fin)}
    medio = (ini + fin) // 2
    return {'dias': dias, 'manana': (ini, medio), 'tarde': (medio, fin)}


def _hhmm(m):
    return '%02d:%02d' % (m // 60, m % 60)


# ------------------------------------------------------------------ voz del plan
_DIA_RX = r'(lunes|martes|miercoles|jueves|viernes|sabado|domingo)'
_PLAN_VOZ = re.compile(
    r'^(?:(?:arma|armame|armemos|haz|hazme|hagamos|dame|muestrame|prepara|preparame)\s+)?'
    r'(?:(?:mi|la|el|un)\s+)?(?:plan(?:ificacion)?\s+(?:de\s+(?:la\s+|mi\s+|esta\s+)?)?(?:proxima\s+)?semana(?:l)?|'
    r'plan semanal|semana de trabajo)'
    r'(?:\s+(?:que viene|proxima|de la proxima semana))?$'
    r'|^(?:arma|armame|armemos|planifica|planificame|planifiquemos)\s+(?:mi|la|esta)\s+semana$'
    r'|^(?:arma|armame|planifica)\s+(?:mi|la)\s+(?:proxima\s+semana|semana que viene)$')
_PROXIMA_VOZ = re.compile(
    r'^(?:(?:y|oye)\s+)?(?:que|como)\s+(?:tengo|hay|me toca|viene|se viene|pinta)\s+(?:para\s+)?'
    r'(?:la\s+)?(?:proxima\s+semana|semana que viene)$')
_DIA_VOZ = re.compile(
    r'^(?:(?:y|oye)\s+)?(?:(?:que|como)\s+(?:tengo|hay|me toca|tenemos|viene)(?:\s+(?:agendado|planeado|anotado))?|'
    r'que tal (?:viene|esta))\s+(?:para\s+)?(?:el\s+)?(proximo\s+)?' + _DIA_RX +
    r'(\s+(?:que viene|proximo|de la (?:proxima|otra) semana))?$')


def _limpiar_voz(t):
    n = normalizar(t)
    n = re.sub(r'^(?:oye |hey |ya |ok |y )?claude\s+', '', n)
    n = re.sub(r'\s+claude$', '', n)
    n = re.sub(r'\s+(?:por favor|porfa|porfis)$', '', n)
    return n.strip()


def entender_plan(t, hoy=None):
    """('plan', proxima: bool) | ('dia', fecha) | None. "arma mi semana", "plan de la semana", "¿qué tengo la
 próxima semana?", "¿qué tengo el jueves?". No toma "¿qué tengo que entregar el jueves?" (dia_a_dia), "¿qué
 reuniones tengo el jueves?" (calendario), hoy/mañana (calendario)."""
    n = _limpiar_voz(t)
    if not n or len(n.split()) > 12:
        return None
    if _PLAN_VOZ.search(n):
        return ('plan', bool(re.search(r'proxima|que viene', n)))
    if _PROXIMA_VOZ.search(n):
        return ('plan', True)
    m = _DIA_VOZ.search(n)
    if m:
        hoy = hoy or dt.date.today()
        nombres = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']
        wd = nombres.index(m.group(2))
        if m.group(3) and 'semana' in m.group(3):                  # "el jueves de la próxima semana"
            return ('dia', lunes_de(hoy) + dt.timedelta(days=7 + wd))
        if m.group(1) or m.group(3):                                 # "el próximo jueves" / "el jueves que viene"
            return ('dia', hoy + dt.timedelta(days=(wd - hoy.weekday() - 1) % 7 + 1))
        return ('dia', hoy + dt.timedelta(days=(wd - hoy.weekday()) % 7))
    return None


_CAL_ABRIR = re.compile(r'^(?:(?:ya|ok|porfa|por favor)\s+)?(?:muestra(?:me)?|abre(?:me)?|ensename|pon(?:me)?|'
                        r'quiero ver|ver)\s+(?:mi|el|tu)\s+calendario(?:\s+(?:de la semana|de claude|interactivo|'
                        r'en (?:el pc|la pantalla)))?$')
_CAL_CERRAR = re.compile(r'^(?:(?:ya|ok)\s+)?(?:cierra(?:me)?|quita(?:me)?|oculta|esconde|saca)\s+(?:mi|el|tu)\s+'
                         r'calendario$')


def entender_calendario_pc(t):
    """'abrir' / 'cerrar' / None: la ventana del calendario en el PC ("muestra mi calendario", "abre el calendario",
 "cierra el calendario"). No toma "conecta mi calendario" ni "¿qué tengo en el calendario?"."""
    n = _limpiar_voz(t)
    if _CAL_ABRIR.search(n):
        return 'abrir'
    if _CAL_CERRAR.search(n):
        return 'cerrar'
    return None


# ------------------------------------------------------------------ fuentes tolerantes
def leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return defecto


def _escribir_json(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    # 20-11 (_antes_revision): temporal propio de cada proceso/hilo. semana.py corre a la vez dentro de Claudia (voz,
    # celular) y como proceso aparte (calendario del PC, main.js): con el mismo ".tmp" dos escrituras simultáneas
    # podían mezclarse y dejar semana_tareas.json / semana_grupos.json ilegible (= se pierden las marcas).
    # 26-11: ahora con archivo_seguro (mismo temporal propio por proceso/hilo, más reintentos y nunca deja .tmp).
    import archivo_seguro
    archivo_seguro.escribir_json(ruta, d, ensure_ascii=False, indent=1)


def _primero(x, claves):
    for k in claves:
        v = x.get(k)
        if v not in (None, '', [], {}):
            return v
    return None


def _fecha_de(v):
    try:
        return dt.date.fromisoformat(str(v)[:10])
    except Exception:
        pass
    m = re.match(r'^\s*(\d{1,2})[-/](\d{1,2})(?:[-/](\d{2,4}))?', str(v or ''))
    if m:
        try:
            a = int(m.group(3)) if m.group(3) else dt.date.today().year
            return dt.date(a + 2000 if a < 100 else a, int(m.group(2)), int(m.group(1)))
        except ValueError:
            return None
    return None


_CERRADO = re.compile(r'^(?:recibid[oa]s?|listo|lista|hecho|hecha|resuelt[oa]|cerrad[oa]|entregad[oa]|ok|llego)$')


def leer_pendientes_info(ruta=None):
    """Pendientes de información que esperas de otros (memoria\\pendientes_info.json, lo arma otra función). Tolera que
 no exista y formatos parecidos: lista o {"items"|"pendientes": [...]}; campos que/texto/pide, persona/de/quien,
 proyecto, fecha_esperada/para/vence/fecha, desde/pedido, estado/recibido/hecho."""
    d = leer_json(ruta or RUTA_PENDIENTES_INFO, None)
    if isinstance(d, dict):
        d = _primero(d, ('items', 'pendientes', 'lista')) or []
    if not isinstance(d, list):
        return []
    out = []
    for x in d[:200]:
        if not isinstance(x, dict):
            continue
        if x.get('recibido') is True or x.get('hecho') is True or x.get('resuelto') is True or x.get('cerrado_el'):
            continue
        estado = normalizar(x.get('estado') or '')
        if _CERRADO.match(estado) or estado in ('descartado', 'cancelado', 'no aplica'):
            continue
        texto = _primero(x, ('que', 'texto', 'pide', 'pendiente', 'descripcion', 'detalle', 'titulo', 'asunto'))
        if not isinstance(texto, str) or not texto.strip():
            continue
        persona = _primero(x, ('persona', 'de', 'quien', 'responsable', 'a_quien', 'nombre'))
        fecha = None
        for k in ('necesito', 'fecha_esperada', 'esperado', 'vence', 'fecha_limite', 'fecha', 'cuando', 'para'):
            fecha = _fecha_de(x.get(k)) if isinstance(x.get(k), str) and re.match(r'^\s*\d', x.get(k)) else None
            if fecha:
                break
        desde = _fecha_de(_primero(x, ('pedido_el', 'desde', 'pedido', 'fecha_pedido')))
        para_que = x.get('para') if isinstance(x.get('para'), str) and not re.match(r'^\s*\d', x.get('para')) else ''
        enl = [u for u in ([x.get('url'), x.get('enlace')] + list(x.get('enlaces') or [])
                           if isinstance(x.get('enlaces') or [], list) else [x.get('url')]) if isinstance(u, str)]
        out.append({'id': 'p_' + _hash('pend', x.get('id') or '', texto, persona or ''),
                    'texto': _corto(texto, 160), 'persona': _corto(persona, 50) if isinstance(persona, str) else '',
                    'rol': _corto(_primero(x, ('rol', 'cargo', 'puesto')), 40)
                    if isinstance(_primero(x, ('rol', 'cargo', 'puesto')), str) else '',
                    'proyecto': _corto(x.get('proyecto'), 80) if isinstance(x.get('proyecto'), str) else '',
                    'fecha': fecha, 'desde': desde, 'para_que': _corto(para_que, 100),
                    'por_pedir': bool(re.match(r'^(?:por|sin|falta) pedir', estado)),
                    'nota': _corto(x.get('nota'), 160) if isinstance(x.get('nota'), str) else '',
                    'enlaces': [{'titulo': 'Enlace', 'url': u} for u in enl if url_ok(u)][:3]})
    return out


def _limpiar_md(t):
    t = _LINK_MD.sub(lambda m: m.group(1), str(t or ''))
    t = _TAG.sub('', t)
    t = re.sub(r'\*\*|__|`', '', t)
    return re.sub(r'\s+', ' ', t).strip(' -:;.')


def parse_adelantar(md):
    """Secciones '### Proyecto: entregable...' del informe del consultor -> [{titulo, tareas: [{texto, para}],
 enlaces: [{titulo, url}]}]. Tareas = viñetas bajo 'Falta / puedes adelantar' o con [solo tú]/[pedir a X]."""
    secciones, act, en_falta = [], None, False
    for linea in str(md or '').splitlines():
        if linea.startswith('### '):
            act = {'titulo': _limpiar_md(linea[4:])[:160], 'tareas': [], 'enlaces': []}
            secciones.append(act)
            en_falta = False
            continue
        if re.match(r'^#{1,2}\s', linea):
            act = None
            continue
        if act is None:
            continue
        for t, u in _LINK_MD.findall(linea):
            if url_ok(u) and all(e['url'] != u for e in act['enlaces']) and len(act['enlaces']) < 8:
                act['enlaces'].append({'titulo': _corto(_limpiar_md(t), 60) or 'Enlace', 'url': u})
        m = re.match(r'^(\s*)[-*]\s+(.*)$', linea)
        if not m:
            continue
        cuerpo = m.group(2)
        if not m.group(1):
            en_falta = bool(re.search(r'\b(?:adelantar|falta)\b', normalizar(cuerpo))) and cuerpo.rstrip().endswith(':')
            if en_falta or not _TAG.search(cuerpo):
                continue
        elif not (en_falta or _TAG.search(cuerpo)):
            continue
        for texto, para in _segmentos(cuerpo):
            if texto and len(act['tareas']) < 10 and all(t['texto'] != texto for t in act['tareas']):
                act['tareas'].append({'texto': texto, 'para': para})
    return [s for s in secciones if s['tareas'] or s['enlaces']]


_SEG = re.compile(r'([^\[\]]*?)\[\s*(solo t[uú]|pedir a(?:l|\s+la)?\s+[^\]]{1,60})\s*\]', re.I)
_MARCAS = (re.compile(r'puedes (?:ir )?adelantar(?: ya)?\s*:', re.I),
           re.compile(r'falta(?:\s*/\s*puedes adelantar ya)?\s*:', re.I))


def _segmentos(cuerpo):
    """'Puedes adelantar: A [solo tú]; B [pedir a X]' -> [(A, 'solo tú'), (B, 'pedir a X')]. Sin etiquetas: el texto
 entero como 'solo tú'."""
    txt = _LINK_MD.sub(lambda m: m.group(1), str(cuerpo or ''))
    out = []
    for m in _SEG.finditer(txt):
        seg = m.group(1)
        for rx in _MARCAS:
            mm = list(rx.finditer(seg))
            if mm:
                seg = seg[mm[-1].end():]
                break
        seg = _limpiar_md(seg).strip(' ;.,')
        para = 'solo tú'
        if normalizar(m.group(2)).startswith('pedir'):
            para = 'pedir a ' + re.sub(r'^pedir a(?:l|\s+la)?\s+', '', m.group(2).strip(), flags=re.I)
        if seg:
            out.append((_corto(seg[0].upper() + seg[1:], 170), _corto(para, 60)))
    if not out and not _TAG.search(txt):
        seg = _limpiar_md(txt)
        if seg:
            out.append((_corto(seg[0].upper() + seg[1:], 170), 'solo tú'))
    return out


def leer_adelantar(carpeta=None, ahora=None, max_dias=ADELANTAR_MAX_DIAS):
    """(secciones, nombre del informe) del informe más nuevo del consultor de proyectos (consulta_proyectos_*.md o
 que_adelantar_*.md) si tiene menos de max_dias; ([], '') si no hay."""
    carpeta = carpeta or INFORMES
    ahora = ahora or time.time()
    try:
        cands = glob.glob(os.path.join(carpeta, 'consulta_proyectos_*.md')) + \
            glob.glob(os.path.join(carpeta, 'que_adelantar_*.md'))
        cands = [c for c in cands if ahora - os.path.getmtime(c) < max_dias * 86400]
        if not cands:
            return [], ''
        ruta = max(cands, key=os.path.getmtime)
        with open(ruta, encoding='utf-8') as f:
            md = f.read(400000)
        return parse_adelantar(md), os.path.basename(ruta)
    except Exception:
        return [], ''


def _palabras(t):
    return set(w for w in normalizar(t).split() if len(w) >= 4 or w.isdigit())


def puntaje_seccion(e, s):
    """Cuánto se parece una sección del informe ('### Proyecto: entregable, dd-mm') a una entrega."""
    proy, ent = e.get('proyecto') or '', e.get('entregable') or ''
    ws = _palabras(s['titulo'])
    p = 2 * len(_palabras(proy) & ws) + len(_palabras(ent) & ws)
    compacto = normalizar(proy).replace(' ', '')
    if compacto and len(compacto) >= 5 and compacto in normalizar(s['titulo']).replace(' ', ''):
        p += 3
    f = _fecha_de(e.get('fecha'))
    if f and re.search(r'\b0?%d[-/]0?%d\b' % (f.day, f.month), s['titulo']):
        p += 3
    return p


def seccion_de(e, secciones):
    """La sección del informe que habla de esta entrega (proyecto + entregable + fecha dd-mm), o None."""
    mejor = max(secciones or [], key=lambda s: puntaje_seccion(e, s), default=None)
    return mejor if mejor is not None and puntaje_seccion(e, mejor) >= 3 else None


def asignar_secciones(ents, secciones):
    """{índice de entrega: sección}: cada sección a UNA sola entrega (la que más se parece, mín. 3 puntos)."""
    pares = sorted(((puntaje_seccion(e, s), -i, i, j) for i, e in enumerate(ents) for j, s in enumerate(secciones or [])),
                   reverse=True)
    out, usadas = {}, set()
    for p, _, i, j in pares:
        if p < 3:
            break
        if i in out or j in usadas:
            continue
        out[i] = secciones[j]
        usadas.add(j)
    return out


def cargar_hechas(ruta=None):
    d = leer_json(ruta or RUTA_HECHAS, {})
    d = d.get('tareas') if isinstance(d, dict) and isinstance(d.get('tareas'), dict) else d
    return {k: v for k, v in (d or {}).items() if isinstance(v, dict) and _ID_TAREA.match(str(k))} \
        if isinstance(d, dict) else {}


def marcar_tarea(id_, hecha, fecha=None, ruta=None, ahora=None):
    """Marca/desmarca una tarea sugerida (t_...) o un pendiente de información recibido (p_...). Devuelve
 {'id', 'hecha', 'fecha'} o lanza ValueError si el pedido no sirve. Guarda en memoria\\semana_tareas.json."""
    id_ = str(id_ or '')
    if not _ID_TAREA.match(id_) or not isinstance(hecha, bool):
        raise ValueError('Tarea no válida.')
    f = _fecha_de(fecha) if fecha else None
    if fecha and not f:
        raise ValueError('Fecha no válida.')
    ruta = ruta or RUTA_HECHAS
    with _LOCK:
        d = cargar_hechas(ruta)
        pasos = pasos_de_grupo(id_, ruta)
        herm = (not hecha and not pasos) and _con_hermanos_hechos(id_, d, ruta)   # también quita el "grupo hecho"
        for k in [id_] + pasos:                          # 19-11 tarde: un grupo marca también todos sus pasos
            viejo = d.get(k) or {}
            if hecha:
                d[k] = {'hecha': True, 't': int(ahora or time.time()),
                        'fecha': f.isoformat() if f else str(viejo.get('fecha') or '')}
                if viejo.get('movida'):
                    d[k]['movida'] = True
            elif viejo.get('movida'):            # desmarcada pero movida a mano: sigue en el día al que la moviste
                d[k] = {'hecha': False, 'movida': True, 't': int(ahora or time.time()), 'fecha': viejo.get('fecha', '')}
            elif herm and viejo.get('fecha'):
                # un paso desmarcado cuyos compañeros de tarea siguen hechos: se queda con ellos (no se separa)
                d[k] = {'hecha': False, 'fijada': True, 't': int(ahora or time.time()), 'fecha': viejo.get('fecha', '')}
            else:
                d.pop(k, None)
        _guardar_hechas(ruta, d)
    return {'id': id_, 'hecha': hecha, 'fecha': (d.get(id_) or {}).get('fecha', '')}


def _grupos_con(id_, ruta_hechas=None):
    """{grupo: pasos} de los grupos registrados que tienen este paso."""
    g = (leer_json(_ruta_grupos(ruta_hechas), {}) or {}).get('grupos') or {}
    return {k: x['pasos'] for k, x in (g.items() if isinstance(g, dict) else [])
            if isinstance(x, dict) and isinstance(x.get('pasos'), list) and id_ in x['pasos']}


def _con_hermanos_hechos(id_, hechas, ruta_hechas=None):
    """¿Algún grupo registrado tiene este paso y otro paso ya hecho? (y el grupo deja de estar "hecho entero")"""
    gs = _grupos_con(id_, ruta_hechas)
    for gid in gs:
        if (hechas.get(gid) or {}).get('hecha'):
            hechas.pop(gid, None)
    return any(any((hechas.get(s) or {}).get('hecha') for s in subs if s != id_) for subs in gs.values())


def _ruta_grupos(ruta_hechas=None):
    return os.path.join(os.path.dirname(ruta_hechas), 'semana_grupos.json') if ruta_hechas else RUTA_GRUPOS


def pasos_de_grupo(id_, ruta_hechas=None):
    """Ids de los pasos de una tarea unificada o de un "Pedir a X (N cosas)" (registro que deja recolectar)."""
    g = (leer_json(_ruta_grupos(ruta_hechas), {}) or {}).get('grupos') or {}
    x = g.get(str(id_)) if isinstance(g, dict) else None
    subs = x.get('pasos') if isinstance(x, dict) else None
    return [s for s in subs if isinstance(s, str) and _ID_TAREA.match(s) and s != id_][:60] if isinstance(subs, list) else []


def registrar_grupos(plan, ruta_hechas=None, ahora=None):
    """Guarda grupo -> pasos de lo que se mostró (memoria\\semana_grupos.json, los 800 más nuevos), para que marcar o
 mover el grupo desde la app o el PC marque/mueva cada paso (así sobrevive aunque mañana se agrupe distinto)."""
    nuevos = {}
    for dd in plan.get('dias') or []:
        for x in (dd.get('tareas') or []) + (dd.get('pendientes') or []):
            subs = [s.get('id') for s in x.get('subtareas') or [] if s.get('id') and s.get('id') != x.get('id')]
            if subs:
                nuevos[x['id']] = subs
    if not nuevos:
        return 0
    ruta = _ruta_grupos(ruta_hechas)
    t = int(ahora or time.time())
    with _LOCK:
        g = (leer_json(ruta, {}) or {}).get('grupos') or {}
        g = g if isinstance(g, dict) else {}
        cambio = False
        for k, subs in nuevos.items():
            if (g.get(k) or {}).get('pasos') != subs or t - int((g.get(k) or {}).get('t') or 0) > 86400:
                g[k] = {'pasos': subs, 't': t}
                cambio = True
        if cambio:
            if len(g) > 800:
                g = dict(sorted(g.items(), key=lambda kv: kv[1].get('t', 0))[-800:])
            _escribir_json(ruta, {'grupos': g})
    return len(nuevos)


def mover_tarea(id_, fecha, ruta=None, ahora=None):
    """Mueve una tarea SUGERIDA por Claude (t_...) a otro día (arrastrar en el calendario del PC). Nunca toca eventos
 del Google Calendar (esos son de solo lectura)."""
    id_ = str(id_ or '')
    f = _fecha_de(fecha)
    if not re.match(r'^t_[0-9a-f]{10}$', id_) or not f or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', str(fecha)):
        raise ValueError('Tarea o fecha no válida.')
    ruta = ruta or RUTA_HECHAS
    with _LOCK:
        d = cargar_hechas(ruta)
        viejo = d.get(id_) or {}
        for k in [id_] + pasos_de_grupo(id_, ruta):      # 19-11 tarde: el grupo se mueve con todos sus pasos
            v = d.get(k) or {}
            d[k] = {'hecha': bool(v.get('hecha')), 'movida': True, 't': int(ahora or time.time()),
                    'fecha': f.isoformat()}
        _guardar_hechas(ruta, d)
    return {'id': id_, 'hecha': bool(viejo.get('hecha')), 'fecha': f.isoformat()}


def _guardar_hechas(ruta, d):
    if len(d) > 600:                         # se guardan las 600 más nuevas
        d = dict(sorted(d.items(), key=lambda kv: kv[1].get('t', 0))[-600:])
    _escribir_json(ruta, {'tareas': d})


# ------------------------------------------------------------------ armar el plan (puro: lo usan las pruebas)
def _tareas_de(e, seccion):
    """[(texto, para, origen)] para adelantar una entrega."""
    if seccion and seccion.get('tareas'):
        ts = [(t['texto'], t.get('para') or 'solo tú', 'consultor') for t in seccion['tareas']]
        ts.sort(key=lambda x: 0 if x[1].startswith('pedir') else 1)        # lo que depende de otros, primero
        return ts[:MAX_TAREAS_ENTREGA]
    ent = _corto(e.get('entregable'), 60)
    out = [('Revisar qué pide el TDR para «%s»' % ent, 'solo tú', 'sugerida')]
    docs = []
    try:
        DP = None
        docs = DP.docs_esperados(e.get('entregable'))
    except Exception:
        docs = []
    for d in docs[:2]:
        out.append(('Preparar %s' % d.get('decir', 'el documento'), 'solo tú', 'sugerida'))
    if not docs:
        out.append(('Avanzar el borrador de «%s»' % ent, 'solo tú', 'sugerida'))
    if e.get('nota'):
        out.append(('Ojo: %s' % _corto(e.get('nota'), 120), 'solo tú', 'sugerida'))
    out.append(('Revisión final y envío de «%s»' % ent, 'solo tú', 'sugerida'))
    return out


def _dias_para(f_entrega, hoy, habil):
    """Días hábiles para adelantar una entrega: hasta DIAS_PREVIOS antes, desde hoy, sin el día de la entrega
 (si no queda ninguno: el mismo día si es hábil y no pasó, o hoy)."""
    dias, d = [], f_entrega - dt.timedelta(days=1)
    while len(dias) < DIAS_PREVIOS and d >= hoy:
        if habil(d):
            dias.insert(0, d)
        d -= dt.timedelta(days=1)
    if not dias:
        dias = [f_entrega if (f_entrega >= hoy and habil(f_entrega)) else hoy]
    return dias


def repartir(n, dias):
    """Índice de día para cada una de n tareas: parejas en los días disponibles, la última en el último día."""
    k = len(dias)
    if n <= 0:
        return []
    if n == 1:
        return [k - 1]
    if n <= k:
        return [round(i * (k - 1) / (n - 1)) for i in range(n)]
    return [min(k - 1, i * k // n) for i in range(n)]


def _item_reunion(e, f, proys):
    hm = _hora(e)
    dur = int(_minutos(e)) or 60
    ini = hm[0] * 60 + hm[1] if hm else None
    enl = []
    for u in [e.get('meet')] + list(e.get('enlaces') or []):
        u = u.get('url') if isinstance(u, dict) else u
        if isinstance(u, str) and url_ok(u) and all(x['url'] != u for x in enl):
            t = 'Unirse a la reunión' if re.search(r'meet\.google|zoom\.us|teams\.(?:microsoft|live)', u) else 'Enlace'
            enl.append({'titulo': t, 'url': u})
    return {'id': 'r_' + _hash(e.get('titulo'), f.isoformat(), '%s' % (hm,)), 'tipo': 'reunion',
            'titulo': _corto(e.get('titulo') or '(sin título)', 90), 'fecha': f.isoformat(),
            'hora': _hhmm(ini) if ini is not None else '', 'hora_fin': _hhmm(min(ini + dur, 1439)) if ini is not None else '',
            'ini_min': ini, 'min': dur, 'ubicacion': _corto(e.get('ubicacion'), 80) if not url_ok(e.get('ubicacion')) else '',
            'enlaces': enl[:3], 'importante': es_importante(e, proys)}


# 21-11 (pedido: "deben aparecer TODAS las reuniones del Google Calendar, no solo las de proyectos"): grupo de una
# reunión que no es de ningún proyecto, sin tokens (solo para MOSTRAR; las actas siguen con sus reglas).
GRUPOS_REUNION = ('Interna', 'Organismo', 'Sin proyecto', 'Ausencia')
_RX_INTERNA = re.compile(r'\b(?:internas?|planificacion|charlemos|conversemos|retro(?:spectiva)?|1\s*:\s*1|'
                         r'one\s+on\s+one|onboarding|induccion|all\s+hands|'
                         r'almuerzo|cumpleanos|celebracion)\b')
_RX_ORG = re.compile(r'\borganismo\b|@organismo\.cl\b')


def _dominio_empresa():
    PP = _personas_mod()
    try:
        c = normalizar(getattr(PP, 'EMPRESA_N', '') or '') if PP is not None else ''
    except Exception:
        c = ''
    return '' if not c or c == 'mi empresa' else re.sub(r'[^a-z0-9]', '', c)


def grupo_reunion(e, empresa=None):
    """'Ausencia' | 'Organismo' | 'Interna' | 'Sin proyecto' para una reunión SIN proyecto (calendario, 0 tokens)."""
    if e.get('ausencia'):
        return 'Ausencia'
    titulo = normalizar('%s %s' % (e.get('titulo') or '', e.get('ubicacion') or ''))
    inv = [str(x).lower() for x in e.get('invitados') or [] if x]
    if _RX_ORG.search(titulo) or any(_RX_ORG.search(x) for x in inv):
        return 'Organismo'
    emp = _dominio_empresa() if empresa is None else empresa
    if _RX_INTERNA.search(titulo) or (emp and emp in re.sub(r'[^a-z0-9]', '', titulo)):
        return 'Interna'
    correos = [x for x in inv if '@' in x]
    if emp and correos and all(emp in x.split('@')[-1] for x in correos):
        return 'Interna'                                  # todos los invitados son de la empresa
    return 'Sin proyecto'


def _enlaces_drive(e, drive):
    """Enlaces de Drive de la carpeta del proyecto (TDR, bases, Gantt/cronograma y el archivo de donde sale la
 fecha), solo de la lista guardada por drive_proyectos (sin conectarse)."""
    if not isinstance(drive, dict) or not drive.get('archivos'):
        return []
    try:
        DP = None
        carpeta = DP.carpeta_drive_de(e.get('proyecto'), drive.get('carpetas') or [])
    except Exception:
        return []
    if not carpeta:
        return []
    arch = [a for a in drive.get('archivos') or [] if isinstance(a, dict) and a.get('proyecto') == carpeta]
    dd = str(e.get('de_donde') or '')
    out = []

    def agregar(a, titulo):
        u = enlace_drive(a)
        if u and all(x['url'] != u for x in out):
            out.append({'titulo': titulo, 'url': u})
    for a in arch:
        if a.get('ruta') and a['ruta'] in dd:
            agregar(a, 'De donde sale: ' + _corto(a.get('nombre'), 50))
    for a in sorted(arch, key=lambda a: str(a.get('mod') or ''), reverse=True):
        nn = normalizar(a.get('nombre'))
        if re.search(r'\btdr\b|\bbases\b|terminos de referencia', nn):
            agregar(a, 'TDR: ' + _corto(a.get('nombre'), 50))
        elif re.search(r'gantt|cronograma|plan de trabajo', nn):
            agregar(a, 'Gantt: ' + _corto(a.get('nombre'), 50))
        if len(out) >= 4:
            break
    return out


def enlace_drive(a):
    fid, mime = a.get('id', ''), a.get('mime', '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{10,100}', fid or ''):
        return ''
    if mime == 'application/vnd.google-apps.document':
        return 'https://docs.google.com/document/d/%s/edit' % fid
    if mime == 'application/vnd.google-apps.spreadsheet':
        return 'https://docs.google.com/spreadsheets/d/%s/edit' % fid
    if mime == 'application/vnd.google-apps.presentation':
        return 'https://docs.google.com/presentation/d/%s/edit' % fid
    if mime == 'application/vnd.google-apps.folder':
        return 'https://drive.google.com/drive/folders/%s' % fid
    return 'https://drive.google.com/file/d/%s/view' % fid


def _urgencia(faltan):
    return 'vencida' if faltan < 0 else 'alta' if faltan <= 2 else 'media' if faltan <= 6 else 'baja'


def _cuando_txt(faltan):
    if faltan < 0:
        return 'venció hace %d día%s' % (-faltan, _s(-faltan))
    if faltan == 0:
        return 'vence hoy'
    if faltan == 1:
        return 'vence mañana'
    return 'faltan %d días' % faltan


# ------------------------------------------------------------------ 19-11 tarde: calendario más simple (unificar)
def _juntar_entrega(it0, it):
    """Dos entregas del mismo proyecto el mismo día (o la misma repetida) = una sola tarjeta con las dos adentro."""
    vistas = [normalizar(a['entregable']) for a in it0.get('agrupadas') or [{'entregable': it0['entregable']}]]
    if normalizar(it['entregable']) not in vistas:
        if not it0.get('agrupadas'):
            it0['agrupadas'] = [{'id': it0['id'], 'entregable': it0['entregable'], 'hora': it0['hora'],
                                 'pide': list(it0['pide'])}]
        it0['agrupadas'].append({'id': it['id'], 'entregable': it['entregable'], 'hora': it['hora'],
                                 'pide': list(it['pide'])})
        it0['n_entregas'] = len(it0['agrupadas'])
        it0['entregable'] = _corto('%d entregas: %s' % (it0['n_entregas'], ' · '.join(
            _corto(a['entregable'], 70) for a in it0['agrupadas'])), 220)
    for p in it['pide']:
        if p not in it0['pide'] and len(it0['pide']) < 6:
            it0['pide'].append(p)
    for x in it['enlaces']:
        if all(y['url'] != x['url'] for y in it0['enlaces']) and len(it0['enlaces']) < 8:
            it0['enlaces'].append(x)
    if it.get('nota') and it['nota'] not in (it0.get('nota') or ''):
        it0['nota'] = _corto(((it0.get('nota') or '') + ' · ' + it['nota']).strip(' ·'), 300)
    if it.get('hora') and (not it0.get('hora') or it['hora'] < it0['hora']):
        it0['hora'] = it['hora']
    it0['con_informe'] = bool(it0.get('con_informe') or it.get('con_informe'))
    it0['de_donde'] = it0.get('de_donde') or it.get('de_donde') or ''


def _minutos_reunion(eventos):
    """{fecha: minutos de reuniones} de TODOS los eventos recibidos (también los de fuera del rango que se muestra)."""
    out = {}
    for e in eventos or []:
        if not isinstance(e, dict) or e.get('cancelado') or e.get('todo_el_dia'):
            continue
        f = _fecha_ev(e)
        if f:
            out[f] = out.get(f, 0) + (int(_minutos(e)) or 60)
    return out


def _trozos(lista, k):
    """Parte una lista en k trozos seguidos y parejos."""
    n, out, i = len(lista), [], 0
    for j in range(k):
        t = n // k + (1 if j < n % k else 0)
        out.append(lista[i:i + t])
        i += t
    return [x for x in out if x]


def _ubicar_tareas(trabajos, hoy, habil, reu_min, hechas):
    """Una tarea por entrega y día con sus pasos adentro. Lo marcado o movido se queda en su día; lo demás se reparte en
 los días hábiles antes de la entrega con <= 4 h de reuniones y menos de TAREAS_DIA_MAX tareas (las entregas más
 cercanas eligen primero). Devuelve las tareas (con '_it' y '_clave' para enlazarlas a su entrega)."""
    def libre(d):
        return d >= hoy and habil(d) and reu_min.get(d, 0) <= REUNIONES_DIA_MAX_MIN
    primer = hoy
    for _ in range(15):
        if habil(primer):
            break
        primer += dt.timedelta(days=1)
    grupos, carga, orden_g = {}, {}, []

    def poner(clave, d, paso):
        k = (clave, d)
        if k not in grupos:
            grupos[k] = []
            orden_g.append(k)
            carga[d] = carga.get(d, 0) + 1
        grupos[k].append(paso)
    orden = sorted(trabajos.items(), key=lambda kv: (kv[1]['f'], kv[0][0]))
    libres = {}
    for clave, g in orden:                    # 1) lo que ya marcaste o moviste se queda en su día
        libres[clave] = []
        for p in g['pasos']:
            h = hechas.get(p['id']) or {}
            fh = _fecha_de(h.get('fecha')) if h.get('fecha') and (h.get('hecha') or h.get('movida') or h.get('fijada')) else None
            q = dict(p, hecha=bool(h.get('hecha')), movida=bool(h.get('movida')))
            if fh:
                if fh < hoy and not h.get('hecha'):
                    fh = hoy
                poner(clave, fh, q)
            else:
                libres[clave].append(q)
    for clave, g in orden:                    # 2) lo demás, en sesiones de hasta PASOS_POR_SESION pasos
        pasos = libres[clave]
        if not pasos:
            continue
        f = g['f']
        ventana = [primer] if f < hoy else _dias_para(f, hoy, habil)
        ok = [d for d in ventana if libre(d)]
        if not ok and f >= hoy and ventana:   # todo lleno de reuniones: unos días antes
            d, n = ventana[0] - dt.timedelta(days=1), 0
            while n < DIAS_EXTRA and d >= hoy and len(ok) < 2:
                if habil(d):
                    n += 1
                    if libre(d):
                        ok.insert(0, d)
                d -= dt.timedelta(days=1)
        if not ok:
            ok = [d for d in ventana if habil(d) and d >= hoy] or [primer]
        k = max(1, min(len(ok), SESIONES_MAX, -(-len(pasos) // PASOS_POR_SESION)))
        trozos = _trozos(pasos, k)
        prefer = [ok[i] for i in repartir(len(trozos), ok)]
        for trozo, pref in zip(trozos, prefer):
            cands = sorted(ok, key=lambda d: (abs((d - pref).days), d > pref))
            # el día con menos tareas (y más cerca del sugerido) que todavía tenga espacio
            elegido = min((d for d in cands if carga.get(d, 0) < TAREAS_DIA_MAX and (clave, d) not in grupos),
                          key=lambda d: (carga.get(d, 0) >= TAREAS_DIA_MAX - 1, cands.index(d)), default=None)
            if elegido is None:               # sin espacio: se suma a otra sesión de la misma entrega
                elegido = next((d for d in cands if (clave, d) in grupos), None)
            if elegido is None:
                elegido = min(cands, key=lambda d: (carga.get(d, 0), abs((d - pref).days)))
            for p in trozo:
                poner(clave, elegido, p)
    out = []
    for clave, d in orden_g:
        pasos, g = grupos[(clave, d)], trabajos[clave]
        it = g['it']
        ids = [p['id'] for p in pasos]
        if len(pasos) == 1:
            tid, texto, para, origen = ids[0], pasos[0]['texto'], pasos[0]['para'], pasos[0]['origen']
        else:
            tid = 't_' + _hash('grupo', *sorted(ids))
            ents = list(dict.fromkeys(p['entregable'] for p in pasos))
            texto = 'Avanzar: ' + (_corto(ents[0], 80) if len(ents) == 1 else
                                   '%s (%d entregas)' % (it['proyecto_corto'], len(ents)))
            quien = list(dict.fromkeys(re.sub(r'^pedir a\s+', '', p['para']) for p in pasos if p['para'].startswith('pedir')))
            para = 'solo tú' if not quien else 'incluye pedir a ' + _lista_es(quien[:2]) + (' y otros' if len(quien) > 2 else '')
            origen = 'consultor' if any(p['origen'] == 'consultor' for p in pasos) else 'sugerida'
            if (hechas.get(tid) or {}).get('hecha'):        # marcado entero (aunque falte el registro de pasos)
                pasos = [dict(p, hecha=True) for p in pasos]
        hechos = sum(1 for p in pasos if p['hecha'])
        out.append({'id': tid, 'tipo': 'tarea', 'texto': texto, 'para': para, 'origen': origen,
                    'proyecto': it['proyecto'], 'proyecto_corto': it['proyecto_corto'], 'color': it['color'],
                    '_it': it, '_clave': clave, 'entregable': it['entregable'], 'entrega_fecha': it['fecha'],
                    'faltan': g['faltan'], 'fecha': d.isoformat(), 'hecha': hechos == len(pasos),
                    'movida': any(p['movida'] for p in pasos) or bool((hechas.get(tid) or {}).get('movida')),
                    'bloque': '', 'pasos': len(pasos), 'pasos_hechos': hechos,
                    'subtareas': [{'id': p['id'], 'texto': p['texto'], 'para': p['para'], 'hecha': p['hecha']}
                                  for p in pasos]})
    return out


_PP = {'mod': None, 't': 0.0}


def _personas_mod():
    """personas_proyectos.py (rol de cada persona por proyecto) si existe; si no, None (se muestra sin rol)."""
    if _PP['mod'] is None and time.time() - _PP['t'] > 60:
        _PP['t'] = time.time()
        try:
            PP = None
            _PP['mod'] = PP
        except Exception:
            _PP['mod'] = None
    return _PP['mod']


def _clave_persona(p):
    PP = _personas_mod()
    if PP is not None and hasattr(PP, 'normalizar_persona'):
        try:
            r = PP.normalizar_persona(p or '')
            if isinstance(r, str) and r.strip():
                return normalizar(r)
        except Exception:
            pass
    return normalizar(p or '')


def rol_de(persona, proyecto):
    """'desarrollador' / 'jefe de proyecto'... de esa persona en ese proyecto (personas_proyectos.rol_de) o ''."""
    PP = _personas_mod()
    if PP is None or not persona or not hasattr(PP, 'rol_de'):
        return ''
    try:
        r = PP.rol_de(persona, proyecto or '')
    except Exception:
        return ''
    return _corto(r, 40) if isinstance(r, str) else ''


def a_quien(persona, rol=''):
    """'a Ana', 'al desarrollador Ana', 'a la jefa de proyecto Ana'."""
    persona = (persona or '').strip()
    rol = re.sub(r'\s+', ' ', (rol or '').strip())
    if not rol:
        return ('a ' + persona) if persona else ''
    rn = normalizar(rol)
    if rn.startswith('el '):
        frase = 'al ' + rol[3:]
    elif re.match(r'^(la|los|las|al) ', rn):
        frase = 'a ' + rol
    else:
        w = rn.split()[0] if rn.split() else ''
        fem = (w.endswith('a') and not w.endswith('ista')) or w in ('contraparte', 'jefatura', 'gerencia', 'coordinacion')
        frase = ('a la ' if fem else 'al ') + rol
    return frase + (' ' + persona if persona else '')


def n_cosas(p, solo_pendientes=False):
    subs = p.get('subtareas') or []
    if not subs:
        return 0 if (solo_pendientes and p.get('hecha')) else 1
    return sum(1 for s in subs if not (solo_pendientes and s.get('hecha')))


def _agrupar_pendientes(lista, hechas, corto_f=None):
    """Pendientes de información de un día: UNO por persona (y si es pedir o esperar), con las cosas por proyecto
 adentro: "Pedir a Ana (2 proyectos, 3 cosas)" y en el detalle persona -> proyecto -> cosas."""
    grupos, orden = {}, []
    for p in lista:
        k = (_clave_persona(p.get('persona')), bool(p.get('por_pedir')))
        if k not in grupos:
            grupos[k] = []
            orden.append(k)
        grupos[k].append(p)
    out = []
    for k in orden:
        ps = grupos[k]
        persona = next((p['persona'] for p in ps if p.get('persona')), '')
        por_pr, orden_pr = {}, []
        for p in ps:
            pr = p.get('proyecto') or ''
            if pr not in por_pr:
                por_pr[pr] = []
                orden_pr.append(pr)
            por_pr[pr].append(p)
        roles = {pr: (next((p.get('rol') for p in por_pr[pr] if p.get('rol')), '') or rol_de(persona, pr))
                 for pr in orden_pr}
        comun = set(roles.values())
        rol_comun = comun.pop() if len(comun) == 1 else ''
        gid = ps[0]['id'] if len(ps) == 1 else 'p_' + _hash('grupo', *sorted(p['id'] for p in ps))
        todo = bool((hechas.get(gid) or {}).get('hecha')) and len(ps) > 1
        subs = [{'id': p['id'], 'texto': p['texto'], 'proyecto': p.get('proyecto') or '', 'hecha': bool(p['hecha'] or todo),
                 'esperado': p.get('esperado') or '', 'atrasado': bool(p.get('atrasado')), 'para_que': p.get('para_que') or ''}
                for p in ps]
        nombre_pr = lambda pr: _corto((corto_f(pr) if corto_f else pr) or pr, 40) if pr else 'Sin proyecto'
        estructura = [{'proyecto': pr, 'nombre': nombre_pr(pr), 'rol': roles[pr],
                       'cosas': [s for s in subs if s['proyecto'] == pr]} for pr in orden_pr]
        n_pr = len([pr for pr in orden_pr if pr])
        if len(ps) == 1:
            x = dict(ps[0], rol=rol_comun, subtareas=subs, por_proyecto=estructura, cosas=1, grupo=False)
            x['titulo'] = '%s: %s' % (etiqueta_pend(x), x['texto'])
            out.append(x)
            continue
        esperados = sorted(p['esperado'] for p in ps if p.get('esperado'))
        desdes = sorted(p['desde'] for p in ps if p.get('desde'))
        enl = []
        for p in ps:
            for e in p.get('enlaces') or []:
                if all(y['url'] != e['url'] for y in enl) and len(enl) < 6:
                    enl.append(e)
        texto = ('%d proyectos, %d cosas' % (n_pr, len(ps))) if n_pr > 1 else '%d cosas' % len(ps)
        nota = ' · '.join('%s%s → %s' % (b['nombre'], (' (%s)' % b['rol']) if b['rol'] and not rol_comun else '',
                                          '; '.join(s['texto'] for s in b['cosas'])) for b in estructura)
        pr_comun = orden_pr[0] if len(orden_pr) == 1 else ''
        x = {'id': gid, 'tipo': 'pendiente', 'texto': texto, 'persona': persona, 'rol': rol_comun,
             'proyecto': pr_comun, 'color': color_proyecto(pr_comun) if pr_comun else -1, 'fecha': ps[0]['fecha'],
             'esperado': esperados[0] if esperados else '', 'atrasado': any(p.get('atrasado') for p in ps),
             'por_pedir': k[1], 'para_que': '', 'nota': nota, 'desde': desdes[0] if desdes else '', 'enlaces': enl,
             'hecha': all(s['hecha'] for s in subs), 'grupo': True, 'cosas': len(ps), 'proyectos': n_pr,
             'por_proyecto': estructura, 'subtareas': subs, 'sugerido': all(p.get('sugerido') for p in ps)}
        x['titulo'] = '%s (%s)' % (etiqueta_pend(x), texto)
        out.append(x)
    out.sort(key=lambda x: (x['hecha'], not x['por_pedir'], not x['atrasado'], normalizar(x.get('persona'))))
    return out


# ------------------------------------------------------------------ 20-11: proyectos según Slack (respaldos
# _antes_calendario_slack_20261120). "Faltan proyectos en el calendario, usa esa misma lógica del Slack": un proyecto es
# del usuario si es miembro de su canal de Slack (proyectos_slack.py, caché memoria\proyectos_slack.json; el calendario
# NUNCA refresca la lista: solo lee la caché). El calendario lista TODOS esos proyectos (con su próxima entrega o "sin
# fechas conocidas"), etiqueta cada reunión con su proyecto (proyectos_alias.identificar, igual que las actas; en un
# empate gana el único que está en su Slack) y deja los que no están en su Slack aparte y atenuados.
_CANAL_GENERAL = re.compile(r'^(?:general|random|anuncios?|avisos|social|off-?topic|conversemos(?:-.*)?)$')


def _pa():
    try:
        PA = None
        return PA
    except Exception:
        return None


def slack_proyectos(canales, lista):
    """canales de Slack + lista de proyectos_alias -> {'gids': {gid: {'p', 'canales'}}, 'sin_proyecto': [canal],
 'n_canales'}. gid = nombre normalizado del proyecto (proyectos_slack.proyecto_de_canal decide el cruce)."""
    out = {'gids': {}, 'sin_proyecto': [], 'n_canales': len(canales or [])}
    if not canales:
        return out
    PS = None
    if PS is None:
        return out
    for c in canales:
        p = PS.proyecto_de_canal(c, lista or [])
        if not p:
            if not _CANAL_GENERAL.match(str(c)):
                out['sin_proyecto'].append(str(c))
            continue
        g = out['gids'].setdefault(_gid(p), {'p': p, 'canales': []})
        if c not in g['canales']:
            g['canales'].append(c)
    return out


def _gid(p):
    return normalizar((p or {}).get('nombre') or (p or {}).get('local') or (p or {}).get('carpeta'))


def _entrada(nombre, lista, cache):
    """Entrada de proyectos_alias para un nombre de proyecto (como viene en entregas.json), o None."""
    if not nombre or not lista:
        return None
    if nombre in cache:
        return cache[nombre]
    PA = _pa()
    p = None
    if PA is not None:
        try:
            p = PA.buscar(nombre, lista)
            if p is None:
                r = PA.identificar(nombre, '', proyectos=lista)
                p = r.get('p') if r.get('proyecto') else None
        except Exception:
            p = None
    cache[nombre] = p
    return p


def proyecto_reunion(e, lista, mios):
    """(entrada de proyectos_alias o None, dudas) de una reunión: título + lugar + invitados, como las actas
 (actas_auto.proyecto_y_dudas); en un empate, si solo UNO de los posibles está en su Slack, es ese."""
    PA = _pa()
    if PA is None or not lista:
        return None, []
    try:
        r = PA.identificar('%s %s' % (e.get('titulo') or '', e.get('ubicacion') or ''),
                           ' '.join(str(x) for x in e.get('invitados') or []), proyectos=lista)
    except Exception:
        return None, []
    if r.get('proyecto'):
        return (r.get('p') or PA.buscar(r['proyecto'], lista) or {'nombre': r['proyecto']}), []
    dudas = list(r.get('dudas') or [])
    if dudas and mios:
        ps = [PA.buscar(d, lista) or {'nombre': d} for d in dudas]
        suyos = [p for p in ps if _gid(p) in mios]
        if len(suyos) == 1:
            return suyos[0], []
    return None, dudas


def lista_proyectos(hoy, entregas, por_confirmar, slack, lista, en_rango, reu_rango, claves):
    """Proyectos para la leyenda/filtro del calendario (todos los de su Slack + los demás que salen en lo mostrado).
 slack = slack_proyectos(...) o None (sin datos de Slack). claves = {gid: nombre que usan los ítems} (mismo color).
 Nunca inventa fechas: sin entrega con fecha = 'sin_fechas' (con cuántas hay "por confirmar")."""
    cache = {}
    info = {}

    def nodo(nombre_item):
        p = _entrada(nombre_item, lista, cache)
        g = _gid(p) if p else normalizar(nombre_item)
        if g not in info:
            info[g] = {'p': p, 'clave': claves.get(g) or nombre_item, 'proxima': None, 'atrasadas': 0, 'pendientes': 0,
                       'por_confirmar': 0, 'entregas_rango': 0, 'reuniones_rango': 0}
        return info[g]
    for e in entregas or []:
        if not isinstance(e, dict) or not e.get('proyecto'):
            continue
        estado = e.get('estado') or 'pendiente'
        if estado not in ('pendiente', 'atrasado'):
            continue
        n = nodo(str(e['proyecto']))
        f = _fecha_de(e.get('fecha'))
        if not f:
            n['por_confirmar'] += 1
            continue
        n['pendientes'] += 1
        if f < hoy:
            n['atrasadas'] += 1
        elif n['proxima'] is None or f < _fecha_de(n['proxima']['fecha']):
            n['proxima'] = {'fecha': f.isoformat(), 'entregable': _corto(e.get('entregable'), 90), 'faltan': (f - hoy).days}
    for e in por_confirmar or []:
        if isinstance(e, dict) and e.get('proyecto'):
            nodo(str(e['proyecto']))['por_confirmar'] += 1
    for nombre, k in (en_rango or {}).items():
        nodo(nombre)['entregas_rango'] += k
    for nombre, k in (reu_rango or {}).items():
        nodo(nombre)['reuniones_rango'] += k
    hay_slack = bool(slack and slack.get('n_canales'))
    gids_slack = (slack or {}).get('gids') or {}
    for g, s in gids_slack.items():
        if g not in info:
            p = s['p']
            info[g] = {'p': p, 'clave': claves.get(g) or p.get('local') or p.get('nombre') or g, 'proxima': None,
                       'atrasadas': 0, 'pendientes': 0, 'por_confirmar': 0, 'entregas_rango': 0, 'reuniones_rango': 0}
    out = []
    for g, n in info.items():
        en_slack = (g in gids_slack) if hay_slack else None
        if en_slack is False and not (n['entregas_rango'] or n['reuniones_rango']):
            continue                                    # fuera de su Slack y sin nada en estas fechas: no se lista
        if en_slack is None and not (n['pendientes'] or n['por_confirmar'] or n['entregas_rango'] or n['reuniones_rango']):
            continue
        p = n['p'] or {}
        clave = n['clave']
        if n['proxima']:
            estado = 'con_fechas'
            fp = _fecha_de(n['proxima']['fecha'])
            nota = 'Próxima entrega: %s %s%s' % (DIAS_CORTOS[fp.weekday()], fecha_corta(fp),
                                                 '-%d' % fp.year if fp.year != hoy.year else '')
        elif n['atrasadas']:
            estado, nota = 'atrasado', '%d entrega%s atrasada%s' % (n['atrasadas'], _s(n['atrasadas']), _s(n['atrasadas']))
        else:
            estado = 'sin_fechas'
            nota = 'Sin fechas conocidas' + (' (%d por confirmar)' % n['por_confirmar'] if n['por_confirmar'] else '')
        if en_slack is False:
            nota += ' · no está en tu Slack'
        out.append({'proyecto': _corto(clave, 90), 'nombre': _corto(p.get('nombre') or clave, 40),
                    'id_proyecto': str(p.get('nombre') or clave),
                    'color': color_proyecto(clave), 'en_slack': en_slack,
                    'canales': list((gids_slack.get(g) or {}).get('canales') or []), 'estado': estado, 'nota': nota,
                    'proxima': n['proxima'], 'atrasadas': n['atrasadas'], 'por_confirmar': n['por_confirmar'],
                    'entregas_rango': n['entregas_rango'], 'reuniones_rango': n['reuniones_rango']})
    out.sort(key=lambda x: (x['en_slack'] is False, normalizar(x['nombre'])))
    return out


# 20-11 (pedido: "sigues sin identificar el resto de personas de la empresa para pedir a X información, o al menos no se ve
# en el calendario"; respaldos _antes_personas_calendario_20261120): cada proyecto de la leyenda lleva su EQUIPO
# (personas_proyectos.equipo_proyecto: rol en ese proyecto o "rol por confirmar", qué se le pide normalmente y lo que
# hoy tienes por pedirle). equipos = False (nada; pruebas), True (directorio real, solo lectura) o
# {nombre del proyecto: equipo} (pruebas).
def poner_equipos(proyectos, pendientes, equipos, hoy=None, datos=None):
    if not equipos:
        return
    PP = None if isinstance(equipos, dict) else _personas_mod()
    if PP is None and not isinstance(equipos, dict):
        return
    if PP is not None and datos is None:
        try:
            datos = PP.cargar()
        except Exception:
            return
    for p in proyectos:
        n = p.get('id_proyecto') or p.get('nombre') or p.get('proyecto')
        try:
            eq = equipos.get(n) if isinstance(equipos, dict) else PP.equipo_proyecto(n, pendientes or [], datos, hoy=hoy)
        except Exception:
            eq = None
        if isinstance(eq, dict) and (eq.get('equipo') or eq.get('cliente')):
            p['equipo'] = eq.get('equipo') or []
            p['cliente'] = eq.get('cliente') or []
            p['roles_por_confirmar'] = eq.get('por_confirmar') or []


# 21-11 (pedido: "PEDIR A solo muestra a Ana, pero en los proyectos hay más personas"; respaldos
# _antes_pedir_reuniones_20261121). Causa: "Pedir a" solo leía memoria\pendientes_info.json, que tiene 11 cosas y TODAS
# de Ana (salieron de una sola consulta "¿qué le pido a Ana?"). Ahora además, sin tokens y solo leyendo:
# - Carta Gantt: tarea con responsable y fecha (personas_proyectos.pedidos_proyecto) = "Pedir a X: «tarea» · Carta
# Gantt" PEDIR_ANTES_HABILES días hábiles antes de que venza (o hoy si ya se acerca/venció hace poco);
# - consultor: pasos "[pedir a X]" de las tareas sugeridas (X = nombre o rol: "al diseñador" = el diseñador del
# proyecto según el directorio; si no se sabe quién, queda "al diseñador");
# - último acta del proyecto: lo que cada uno se comprometió = "Esperas de X" el día de la próxima reunión del proyecto.
# Solo proyectos de su Slack (o todos si no hay datos de Slack). Nunca inventa fechas.
PEDIR_ANTES_HABILES = 2
PEDIDOS_DIA_MAX = 24


def _quien_pedir(para, proyecto, PP, datos):
    """'pedir a Aarón Campos, jefe de proyecto' / 'pedir al diseñador' -> [(persona, rol)] (máx. 2)."""
    q = re.sub(r'^(?:incluye\s+)?pedir\s+a(?:l|\s+la|\s+los|\s+las)?\s+', '', str(para or ''), flags=re.I).strip()
    quien, cargo = (q.split(',', 1) + [''])[:2]
    quien, cargo = quien.strip(' .'), cargo.strip(' .')
    if len(normalizar(quien)) < 2 or normalizar(quien) in ('x', 'alguien'):
        return []
    if PP is not None and datos:
        try:
            ids = PP.buscar_personas(quien, proyecto, datos)
            if len(ids) == 1:
                P = datos['personas'][ids[0]]
                return [(P.get('corto') or P.get('nombre'), PP.rol_de(ids[0], proyecto, datos) or cargo)]
            if PP.categoria_dicha(quien):
                xs = PP.quien_es(quien, proyecto, datos)
                if xs:
                    return [(x['corto'] or x['nombre'], x['rol'] or PP.categoria_dicha(quien)) for x in xs[:2]]
                return [('', quien)]                       # "al diseñador": no sé quién es en este proyecto
        except Exception:
            pass
    return [(quien, cargo)]


def pedidos_equipo(hoy, dias, proyectos, tareas, reuniones, datos, PP=None, hechas=None):
    """Items de "Pedir a / Esperas de" sacados del directorio de personas (ver arriba). dias = {date: ...} del plan.
 Devuelve [(fecha, item)] con el mismo formato que los de pendientes_info (antes de agrupar por persona)."""
    PP = PP or _personas_mod()
    hechas = hechas or {}
    if PP is None or not datos or not hasattr(PP, 'pedidos_proyecto'):
        return []
    habiles = sorted(d for d, dd in dias.items() if dd.get('habil'))
    out, vistos = [], set()

    def antes(f):
        """PEDIR_ANTES_HABILES hábiles antes de f (nunca antes de hoy)."""
        prev = [d for d in habiles if d < f]
        d = prev[-PEDIR_ANTES_HABILES] if len(prev) >= PEDIR_ANTES_HABILES else (prev[0] if prev else f)
        return max(d, hoy)

    def poner(fecha, proyecto, color, persona, rol, texto, origen, por_pedir, esperado=None, clave=''):
        if fecha not in dias or not (persona or rol):
            return
        k = (normalizar(persona or rol), normalizar(texto)[:80], por_pedir)
        if k in vistos:
            return
        vistos.add(k)
        pid = 'p_' + _hash('equipo', proyecto, persona or rol, texto, clave)
        out.append((fecha, {
            'id': pid, 'tipo': 'pendiente', 'texto': _corto('%s · %s' % (texto, origen), 170),
            'persona': _corto(persona, 50), 'rol': _corto(rol, 40), 'proyecto': proyecto, 'color': color,
            'fecha': fecha.isoformat(), 'esperado': esperado.isoformat() if esperado else '',
            'atrasado': bool(esperado and esperado < hoy), 'por_pedir': por_pedir, 'para_que': '',
            'nota': 'Sugerido por Claude (%s)' % origen, 'desde': '', 'enlaces': [],
            'hecha': bool((hechas.get(pid) or {}).get('hecha')), 'sugerido': True, 'origen': origen}))
    # 1) Carta Gantt y último acta, por proyecto
    reu_dia = {}
    for f, rs in (reuniones or {}).items():
        for r in rs:
            for k in (r.get('proyecto'), r.get('proyecto_corto')):
                if k and f >= hoy:
                    reu_dia.setdefault(normalizar(k), []).append(f)
    for p in proyectos or []:
        if p.get('en_slack') is False:
            continue                                   # fuera de su Slack (p. ej. en espera): no se sugiere nada
        nombre = p.get('id_proyecto') or p.get('nombre') or p.get('proyecto')
        try:
            items = PP.pedidos_proyecto(nombre, hoy, dias=max(7, (max(dias) - hoy).days + PEDIR_ANTES_HABILES + 4),
                                        datos=datos, max_n=60)
        except Exception:
            continue
        prox_reu = min((f for k in (p.get('proyecto'), p.get('nombre')) for f in reu_dia.get(normalizar(k), [])),
                       default=None)
        for q in items:
            if q.get('cliente'):
                continue
            rol = q.get('rol') or ''
            if q['origen'] == 'Carta Gantt' and q.get('fecha'):
                fv = q['fecha']
                lugar = antes(fv) if fv >= hoy else hoy
                poner(lugar, p['proyecto'], p.get('color', -1), q['persona'], rol,
                      '«%s» (vence %s %s)' % (_corto(q['texto'], 110), DIAS_CORTOS[fv.weekday()], fecha_corta(fv)),
                      'Carta Gantt', True, fv)
            elif str(q['origen']).startswith('acta') and prox_reu:
                poner(prox_reu, p['proyecto'], p.get('color', -1), q['persona'], rol, _corto(q['texto'], 130),
                      q['origen'], False)
    # 2) pasos "[pedir a X]" de las tareas sugeridas (informe del consultor); nada de proyectos fuera de su Slack
    fuera = {normalizar(p.get(k)) for p in proyectos or [] if p.get('en_slack') is False
             for k in ('proyecto', 'nombre', 'id_proyecto') if p.get(k)}
    for f, ts in (tareas or {}).items():
        for t in ts:
            if normalizar(t.get('proyecto')) in fuera:
                continue
            for s in t.get('subtareas') or []:
                if not str(s.get('para') or '').startswith('pedir'):
                    continue
                for persona, rol in _quien_pedir(s['para'], t.get('proyecto') or '', PP, datos):
                    poner(f, t.get('proyecto') or '', t.get('color', -1), persona, rol, _corto(s['texto'], 130),
                          'consultor', True, _fecha_de(t.get('entrega_fecha')), clave=s.get('id') or '')
    # tope por día (lo de fecha más cercana primero)
    por_dia = {}
    for f, x in sorted(out, key=lambda fx: (fx[0], fx[1]['esperado'] or '9999')):
        if len(por_dia.setdefault(f, [])) < PEDIDOS_DIA_MAX:
            por_dia[f].append(x)
    return [(f, x) for f, xs in por_dia.items() for x in xs]


def armar_plan(hoy, desde, hasta, eventos=None, entregas=None, adelantar=None, pendientes=None, hechas=None,
               laboral=None, feriados=(), horas_tot=None, drive=None, cal_ok=True, corto_f=None, ahora=None,
               fuente_tareas='', por_confirmar=None, slack=None, alias=None, equipos=False, pedidos=False):
    """Plan por día entre desde y hasta (fechas incluidas). Todo JSON (fechas en texto). Ver docstring del bloque.
 20-11: por_confirmar (entregas sin fecha), slack (slack_proyectos(...) o None = sin datos de Slack) y alias (lista de
 proyectos_alias o None) -> 'proyectos' (leyenda: todos los de su Slack) y reuniones con su proyecto."""
    blo = bloques_laborales(laboral)
    hechas = hechas or {}
    secciones = adelantar or []
    feriados = list(feriados or [])

    def habil(f):
        return f.weekday() in blo['dias'] and not _es_feriado(f, feriados)
    dias = {}
    d = desde
    while d <= hasta:
        fer = _es_feriado(d, feriados)
        dias[d] = {'fecha': d.isoformat(), 'dia': DIAS_CORTOS[d.weekday()], 'nombre': nombre_dia(d),
                   'hoy': d == hoy, 'pasado': d < hoy, 'finde': d.weekday() >= 5, 'feriado': fer,
                   'habil': habil(d), 'reuniones': [], 'todo_dia': [], 'entregas': [], 'tareas': [],
                   'pendientes': [], 'bloques': {}}
        d += dt.timedelta(days=1)
    # --- entregas vivas (pendientes o atrasadas) que caen en el rango o poco después (sus tareas caen dentro)
    vivas = []
    for e in entregas or []:
        if not isinstance(e, dict) or (e.get('estado') or 'pendiente') not in ('pendiente', 'atrasado'):
            continue
        f = _fecha_de(e.get('fecha'))
        if not f or f > hasta + dt.timedelta(days=MIRAR_ADELANTE) or f < min(desde, hoy) - dt.timedelta(days=14):
            continue
        vivas.append((f, e))
    vivas.sort(key=lambda x: (x[0], str(x[1].get('hora') or ''), str(x[1].get('proyecto') or '')))
    proys = set()
    for f, e in vivas:
        if f <= hasta + dt.timedelta(days=3):
            proys.add(e.get('proyecto') or '')
            if corto_f:
                proys.add(corto_f(e.get('proyecto') or ''))
    proys.discard('')
    colores = {}
    entregas_items, proximas = [], []
    por_clave, trabajos = {}, {}
    asignadas = asignar_secciones([e for f, e in vivas if f >= hoy - dt.timedelta(days=3)], secciones)
    i_viva = -1
    for f, e in vivas:
        faltan = (f - hoy).days
        proyecto = str(e.get('proyecto') or 'Sin proyecto')
        colores[proyecto] = color_proyecto(proyecto)
        sec = None
        if f >= hoy - dt.timedelta(days=3):
            i_viva += 1
            sec = asignadas.get(i_viva)
        pide = []
        try:
            DP = None
            pide = [x.get('decir') for x in DP.docs_esperados(e.get('entregable')) if x.get('decir')][:4]
        except Exception:
            pide = []
        de_donde = ''
        if e.get('de_donde'):
            try:
                DP = None
                de_donde = DP.fuente_hablada(e.get('de_donde')) or ''
            except Exception:
                de_donde = ''
            de_donde = de_donde or _corto(e.get('de_donde'), 100)
        elif e.get('fuente'):
            de_donde = 'está en tu PC (carpeta proyectos)'
        enl = _enlaces_drive(e, drive) + [x for x in ((sec or {}).get('enlaces') or [])]
        vistos, enl2 = set(), []
        for x in enl:
            if x['url'] not in vistos:
                vistos.add(x['url'])
                enl2.append(x)
        it = {'id': 'e_' + _hash(proyecto, e.get('entregable'), f.isoformat()), 'tipo': 'entrega',
              'proyecto': _corto(proyecto, 90), 'proyecto_corto': _corto(corto_f(proyecto) if corto_f else proyecto, 40),
              'entregable': _corto(e.get('entregable'), 160), 'fecha': f.isoformat(),
              'hora': str(e.get('hora') or '')[:5], 'faltan': faltan, 'cuando': _cuando_txt(faltan),
              'urgencia': _urgencia(faltan), 'color': colores[proyecto], 'estado': e.get('estado') or 'pendiente',
              'pide': pide, 'nota': _corto(e.get('nota'), 200), 'de_donde': de_donde, 'enlaces': enl2[:6],
              'tareas': [], 'con_informe': bool(sec)}
        # 19-11 tarde: entregas repetidas o del mismo proyecto el mismo día = UNA sola (con las demás adentro)
        clave_e = (normalizar(proyecto), f)
        it0 = por_clave.get(clave_e)
        if it0 is not None:
            _juntar_entrega(it0, it)
            it = it0
        else:
            por_clave[clave_e] = it
            if desde <= f <= hasta:
                dias[f]['entregas'].append(it)
                entregas_items.append(it)
            elif f > hasta and len(proximas) < 6:
                proximas.append(it)
        # pasos para adelantarla (se juntan después en una tarea por entrega y día)
        if f >= hoy:
            ts = _tareas_de(e, sec)
        elif f >= hoy - dt.timedelta(days=14):
            ts = [('Ponerse al día con «%s» (venció el %s)' % (_corto(e.get('entregable'), 60), fecha_corta(f)),
                   'solo tú', 'sugerida')]
        else:
            ts = []
        grupo = trabajos.setdefault(clave_e, {'it': it, 'f': f, 'faltan': faltan, 'pasos': [], 'entregables': []})
        if ts and _corto(e.get('entregable'), 160) not in grupo['entregables']:
            grupo['entregables'].append(_corto(e.get('entregable'), 160))
        for texto, para, origen in ts:
            tid = 't_' + _hash(proyecto, e.get('entregable'), f.isoformat(), texto)
            if any(p['id'] == tid for p in grupo['pasos']):
                continue
            grupo['pasos'].append({'id': tid, 'texto': texto, 'para': para, 'origen': origen,
                                   'entregable': _corto(e.get('entregable'), 160)})
    # --- tareas: UNA por entrega y día, máx. TAREAS_DIA_MAX por día, nunca finde/feriado ni días con > 4 h de reuniones
    reu_min = _minutos_reunion(eventos)
    for t_it in _ubicar_tareas(trabajos, hoy, habil, reu_min, hechas):
        t_it['entrega_id'] = t_it['_it']['id']
        t_it.pop('_it', None)
        it = por_clave[t_it.pop('_clave')]
        it['tareas'].append(t_it['id'])
        cuando = _fecha_de(t_it['fecha'])
        if cuando in dias:
            dias[cuando]['tareas'].append(t_it)
    # --- 20-11: proyectos de su Slack (nombre que usan los ítems = el de entregas.json, así el color es el mismo)
    hay_slack = bool(slack and slack.get('n_canales'))
    mios_g = set((slack or {}).get('gids') or {})
    claves, cache_e = {}, {}
    for e in list(entregas or []) + list(por_confirmar or []):
        if isinstance(e, dict) and e.get('proyecto') and (e.get('estado') or 'pendiente') in ('pendiente', 'atrasado'):
            p_e = _entrada(str(e['proyecto']), alias, cache_e)
            claves.setdefault(_gid(p_e) if p_e else normalizar(e['proyecto']), str(e['proyecto']))
    en_rango, reu_rango = {}, {}
    for f, e in vivas:
        if desde <= f <= hasta:
            k_e = str(e.get('proyecto') or 'Sin proyecto')
            en_rango[k_e] = en_rango.get(k_e, 0) + 1
    # --- reuniones y eventos de todo el día
    avisos = []
    if eventos is None or not cal_ok:
        avisos.append('No tengo tu calendario conectado: faltan las reuniones.')
    otras = {}
    for e in eventos or []:
        if not isinstance(e, dict) or e.get('cancelado'):
            continue
        f = _fecha_ev(e)
        if f and e.get('todo_el_dia'):
            # 26-11 (como el calendario web LA EMPRESA): un "todo el día" de VARIOS días (vacaciones, semana de algo) se ve
            # en cada día que cubre dentro del rango, también si empezó antes de lo que se muestra (antes: solo el
            # primer día, y nada si ese día quedaba fuera). Fin de Google = día siguiente al último (exclusivo).
            for d_td in _dias_todo_el_dia(e, f, desde, hasta):
                if d_td in dias:
                    dias[d_td]['todo_dia'].append({'id': 'r_' + _hash(e.get('titulo'), d_td.isoformat(), 'todo'),
                                                   'tipo': 'todo_dia', 'titulo': _corto(e.get('titulo'), 90),
                                                   'fecha': d_td.isoformat()})
            continue
        if not f or f not in dias:
            continue
        r_it = _item_reunion(e, f, proys)
        if alias:                                            # 20-11: proyecto de la reunión (como las actas)
            p_r, dudas_r = proyecto_reunion(e, alias, mios_g)
            if p_r:
                k_r = claves.get(_gid(p_r)) or p_r.get('local') or p_r.get('nombre') or ''
                if k_r:
                    r_it.update(proyecto=_corto(k_r, 90), proyecto_corto=_corto(p_r.get('nombre') or k_r, 40),
                                color=color_proyecto(k_r),
                                en_slack=(_gid(p_r) in mios_g) if hay_slack else None)
                    reu_rango[k_r] = reu_rango.get(k_r, 0) + 1
            elif dudas_r:
                r_it['proyecto_dudas'] = [_corto(x, 40) for x in dudas_r[:3]]
        # 21-11: las reuniones SIN proyecto también se ven, con su grupo (Interna, Organismo, Ausencia o Sin proyecto)
        r_it['grupo'] = '' if r_it.get('proyecto') else grupo_reunion(e)
        if r_it['grupo']:
            r_it['color'] = -1
            otras[r_it['grupo']] = otras.get(r_it['grupo'], 0) + 1
        if e.get('ausencia'):
            r_it['ausencia'] = True
        dias[f]['reuniones'].append(r_it)
    # --- pendientes de información (de otros)
    # "por pedir" = hay que pedirlo: hoy (o el día que lo necesitas, si se mira otra semana); ya pedido = el día que lo
    # necesitas (si ya pasó o no tiene fecha: hoy, como atrasado)
    for p in pendientes or []:
        f = p.get('fecha')
        f_ok = isinstance(f, dt.date) and f >= hoy and f in dias
        if p.get('por_pedir'):
            lugar = hoy if hoy in dias else (f if f_ok else None)
        else:
            lugar = f if f_ok else (hoy if hoy in dias and not (isinstance(f, dt.date) and f > hasta) else None)
        if lugar is None:
            continue
        h = hechas.get(p['id']) or {}
        dias[lugar]['pendientes'].append({
            'id': p['id'], 'tipo': 'pendiente', 'texto': p['texto'], 'persona': p.get('persona') or '', 'rol': p.get('rol') or '',
            'proyecto': p.get('proyecto') or '', 'color': color_proyecto(p.get('proyecto')) if p.get('proyecto') else -1,
            'fecha': lugar.isoformat(), 'esperado': f.isoformat() if isinstance(f, dt.date) else '',
            'atrasado': bool(isinstance(f, dt.date) and f < hoy), 'por_pedir': bool(p.get('por_pedir')),
            'para_que': p.get('para_que') or '', 'nota': p.get('nota') or '',
            'desde': p['desde'].isoformat() if isinstance(p.get('desde'), dt.date) else '',
            'enlaces': p.get('enlaces') or [], 'hecha': bool(h.get('hecha'))})
    # --- 21-11: proyectos (leyenda) antes, para sumar lo que se le puede pedir a CADA persona del equipo
    proyectos = lista_proyectos(hoy, entregas, por_confirmar, slack if hay_slack else None, alias, en_rango, reu_rango,
                                claves)
    datos_pp = None
    if pedidos:
        if isinstance(pedidos, dict):
            datos_pp = pedidos                               # pruebas: directorio de mentira
        else:
            PPm = _personas_mod()
            try:
                datos_pp = PPm.cargar() if PPm is not None else None
            except Exception:
                datos_pp = None
        if datos_pp:
            ya = {(_clave_persona(x.get('persona')), normalizar(x.get('texto'))) for dd in dias.values()
                  for x in dd['pendientes']}
            for f_p, x in pedidos_equipo(hoy, dias, proyectos, {f: dd['tareas'] for f, dd in dias.items()},
                                         {f: dd['reuniones'] for f, dd in dias.items()}, datos_pp, hechas=hechas):
                if (_clave_persona(x['persona']), normalizar(x['texto'])) not in ya:
                    dias[f_p]['pendientes'].append(x)
    # --- bloques mañana/tarde: reuniones por hora, tareas donde quede más tiempo libre
    nombres_p = {p['proyecto']: p['nombre'] for p in proyectos if p.get('nombre')}

    def nombre_p(x):
        return nombres_p.get(x, x)
    for f, dd in dias.items():
        dd['pendientes'] = _agrupar_pendientes(dd['pendientes'], hechas, corto_f or nombre_p)   # 19-11 tarde: uno por persona y día
        dd['entregas'].sort(key=lambda x: (x['faltan'], x.get('hora') or '99', x['proyecto']))   # urgentes arriba
        dd['reuniones'].sort(key=lambda r: (r['ini_min'] if r['ini_min'] is not None else 9999, r['titulo']))
        libre = {}
        for b in ('manana', 'tarde'):
            ini, fin = blo[b]
            ocupado = 0
            for r in dd['reuniones']:
                if r['ini_min'] is None:
                    continue
                ocupado += max(0, min(fin, r['ini_min'] + r['min']) - max(ini, r['ini_min']))
            libre[b] = max(0, (fin - ini) - ocupado)
            dd['bloques'][b] = {'desde': _hhmm(ini), 'hasta': _hhmm(fin), 'libre_min': libre[b], 'reuniones': 0,
                                'tareas': 0}
        for r in dd['reuniones']:
            b = 'manana' if (r['ini_min'] is None or r['ini_min'] < blo['tarde'][0]) else 'tarde'
            r['bloque'] = b
            dd['bloques'][b]['reuniones'] += 1
        dd['tareas'].sort(key=lambda t: (t['hecha'], t['entrega_fecha'], 0 if t['para'].startswith('pedir') else 1))
        for t in dd['tareas']:
            b = 'manana' if libre['manana'] >= libre['tarde'] else 'tarde'
            t['bloque'] = b
            libre[b] -= TAREA_MIN
            dd['bloques'][b]['tareas'] += 1
        for b in ('manana', 'tarde'):
            dd['bloques'][b]['libre_min'] = max(0, libre[b])
            dd['bloques'][b]['lleno'] = libre[b] < 0
        for r in dd['reuniones']:
            r.pop('ini_min', None)
        dd['vacio'] = not (dd['reuniones'] or dd['todo_dia'] or dd['entregas'] or dd['tareas'] or dd['pendientes'])
        dd['mostrar'] = not dd['finde'] or not dd['vacio']
    # --- horas de la semana pasada por proyecto
    horas = None
    if isinstance(horas_tot, dict):
        pr = sorted(((p, s) for p, s in (horas_tot.get('proyectos') or {}).items() if s >= 60), key=lambda x: -x[1])
        horas = {'trabajo_h': round(float(horas_tot.get('trabajo') or 0) / 3600, 1),
                 'extra_h': round(float(horas_tot.get('extra') or 0) / 3600, 1),
                 'proyectos': [{'proyecto': _corto(p, 60), 'horas': round(s / 3600.0, 1), 'color': color_proyecto(p)}
                               for p, s in pr[:10]]}
    lista = [dias[f] for f in sorted(dias)]
    todas_t = [t for dd in lista for t in dd['tareas']]
    todos_p = [p for dd in lista for p in dd['pendientes']]
    poner_equipos(proyectos, pendientes, equipos, hoy=hoy, datos=datos_pp if equipos is True else None)
    return {'ok': True, 'version': 1,
            'proyectos': proyectos,
            'otras_reuniones': [{'grupo': g, 'n': otras[g]} for g in GRUPOS_REUNION if otras.get(g)],
            'slack': {'hay': hay_slack, 'fuente': (slack or {}).get('fuente') or '',
                      'canales': (slack or {}).get('n_canales') or 0,
                      'canales_sin_proyecto': list((slack or {}).get('sin_proyecto') or []),
                      'proyectos_tuyos': sum(1 for p in proyectos if p['en_slack']),
                      'sin_fechas': [p['nombre'] for p in proyectos if p['en_slack'] and p['estado'] == 'sin_fechas']}, 'desde': desde.isoformat(), 'hasta': hasta.isoformat(), 'hoy': hoy.isoformat(),
            'generado': (ahora or dt.datetime.now()).strftime('%Y-%m-%d %H:%M'),
            'titulo': titulo_plan(lunes_de(desde)) if (hasta - desde).days <= 7 else 'Calendario',
            'laboral': {'manana': [_hhmm(blo['manana'][0]), _hhmm(blo['manana'][1])],
                        'tarde': [_hhmm(blo['tarde'][0]), _hhmm(blo['tarde'][1])]},
            'dias': lista, 'proximas': proximas, 'horas_semana_pasada': horas, 'calendario_ok': bool(cal_ok and eventos is not None),
            'avisos': avisos, 'fuente_tareas': fuente_tareas,
            'resumen': {'reuniones': sum(len(dd['reuniones']) for dd in lista),
                        'entregas': len(entregas_items), 'tareas': len(todas_t),
                        'hechas': sum(1 for t in todas_t if t['hecha']),
                        'pendientes': sum(n_cosas(p, solo_pendientes=True) for p in todos_p),
                        'pasos': sum(len(t.get('subtareas') or []) or 1 for t in todas_t),
                        'personas': len({_clave_persona(p.get('persona')) for p in todos_p if not p['hecha']}),
                        'tope_dia': TAREAS_DIA_MAX}}


# ------------------------------------------------------------------ textos: voz, buzón y HTML
def _dia_hablado(f, hoy):
    if f == hoy:
        return 'hoy'
    if f == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el %s %d' % (DIAS[f.weekday()], f.day)


def _hora_voz(hhmm):
    try:
        h, m = [int(x) for x in hhmm.split(':')]
    except Exception:
        return ''
    return hora_hablada({'hora_inicio': '%d:%02d' % (h, m)})


def voz_plan(plan, proxima=False):
    """Resumen corto para la voz (el plan completo va al celular)."""
    hoy = _fecha_de(plan['hoy'])
    lun = _fecha_de(plan['desde'])
    cual = 'de la próxima semana' if proxima else 'de la semana'
    vienen = [dd for dd in plan['dias'] if not dd['pasado']]          # lo que queda (desde hoy)
    n_reu = sum(len(dd['reuniones']) for dd in vienen)
    n_ent = sum(len(dd['entregas']) for dd in vienen)
    pend_t = sum(1 for dd in vienen for x in dd['tareas'] if not x['hecha'])
    partes = []
    if n_reu:
        partes.append('una reunión' if n_reu == 1 else '%d reuniones' % n_reu)
    if n_ent:
        partes.append('una entrega' if n_ent == 1 else '%d entregas' % n_ent)
    if pend_t:
        partes.append('una tarea para adelantar' if pend_t == 1 else '%d tareas para adelantar' % pend_t)
    if not partes:
        t = 'La semana del lunes %d la tienes libre: sin reuniones, entregas ni tareas anotadas.' % lun.day
    else:
        t = 'Te armé el plan %s del lunes %d: %s.' % (cual, lun.day, _lista_es(partes))
    ents = [e for dd in plan['dias'] for e in dd['entregas'] if e['faltan'] >= 0]
    if ents:
        e = ents[0]
        t += ' Lo primero que vence: %s de %s, %s.' % (_corto(e['entregable'], 45), e['proyecto_corto'],
                                                        _dia_hablado(_fecha_de(e['fecha']), hoy))
    cargado = [dd for dd in plan['dias'] if len(dd['reuniones']) >= 3]
    if cargado:
        dd = max(cargado, key=lambda x: len(x['reuniones']))
        t += ' El día más cargado es %s, con %d reuniones.' % (_dia_hablado(_fecha_de(dd['fecha']), hoy),
                                                               len(dd['reuniones']))
    ps = [p for dd in plan['dias'] for p in dd['pendientes'] if not p['hecha']]
    pedir = [p for p in ps if p.get('por_pedir')]
    if pedir:
        t += ' ' + _voz_personas(pedir, True)
    esperas = [p for p in ps if not p.get('por_pedir')]
    if esperas:
        t += ' ' + _voz_personas(esperas, False)
    return t + ' El plan completo te lo mandé al celular, en Calendario.'


def _por_persona(ps):
    """Junta pendientes (ya agrupados por día) por persona: [{'persona', 'rol', 'n', 'proyectos': [nombres]}]."""
    acc, orden = {}, []
    for p in ps:
        k = _clave_persona(p.get('persona'))
        if k not in acc:
            acc[k] = {'persona': p.get('persona') or '', 'rol': p.get('rol') or '', 'n': 0, 'proyectos': []}
            orden.append(k)
        a = acc[k]
        a['n'] += n_cosas(p, True)
        if (p.get('rol') or '') != a['rol']:
            a['rol'] = ''
        bloques = p.get('por_proyecto') or [{'nombre': p.get('proyecto') or '', 'cosas': None}]
        for b in bloques:
            if b.get('nombre') and b.get('nombre') != 'Sin proyecto' and b['nombre'] not in a['proyectos'] and \
                    (b.get('cosas') is None or any(not c.get('hecha') for c in b['cosas'])):
                a['proyectos'].append(b['nombre'])
    return [acc[k] for k in orden]


def _cosas_proyectos(a):
    pr = a['proyectos']
    if len(pr) > 1:
        lst = pr[:3] + (['%d más' % (len(pr) - 3)] if len(pr) > 3 else [])
        return 'de %d proyectos: %s' % (len(pr), _lista_es(lst))
    return ('de ' + pr[0]) if pr else ''


def _voz_personas(ps, pedir):
    """'Tienes 11 cosas por pedir al desarrollador Ana, de 4 proyectos: Proyecto Alfa, Proyecto Beta y 2 más.'"""
    gs = _por_persona(ps)
    n = sum(a['n'] for a in gs)
    if not n:
        return ''
    if len(gs) == 1:
        a = gs[0]
        quien = a_quien(a['persona'], a['rol']) if a['persona'] else ''
        if pedir:
            t = 'Tienes %d cosa%s por pedir%s' % (n, _s(n), (' ' + quien) if quien else '')
        else:
            de = ('de ' + quien[2:]) if quien.startswith('a ') else ('del ' + quien[3:]) if quien.startswith('al ') else ''
            t = 'Esperas %d cosa%s%s' % (n, _s(n), (' ' + de) if de else ' de otros')
        cp = _cosas_proyectos(a)
        return t + (', ' + cp if cp else '') + '.'
    partes = []
    for a in gs[:3]:
        quien = a_quien(a['persona'], a['rol']) if a['persona'] else 'a alguien'
        if not pedir:
            quien = ('de ' + quien[2:]) if quien.startswith('a ') else ('del ' + quien[3:]) if quien.startswith('al ') else quien
        cp = (' (%d proyectos)' % len(a['proyectos'])) if len(a['proyectos']) > 1 else \
            (' (%s)' % a['proyectos'][0]) if a['proyectos'] else ''
        partes.append('%s %d%s' % (quien, a['n'], cp))
    if len(gs) > 3:
        partes.append('%d persona%s más' % (len(gs) - 3, _s(len(gs) - 3)))
    return ('Tienes %d cosas por pedir: %s.' if pedir else 'Esperas %d cosas de otros: %s.') % (n, _lista_es(partes))


def etiqueta_pend(p):
    """'Pedir a Ana' (todavía no se pide) o 'Esperas de Ana' (ya pedido)."""
    quien = p.get('persona') or ''
    rol = p.get('rol') or ''
    if p.get('por_pedir'):
        return ('Pedir ' + a_quien(quien, rol)) if (quien or rol) else 'Pedir'
    if rol:
        de = a_quien(quien, rol)[1:].strip()            # "al desarrollador X" -> "l desarrollador X"
        de = ('del ' + de[2:]) if de.startswith('l ') else ('de ' + de)
        return 'Esperas ' + de
    return 'Esperas de ' + quien if quien else 'Esperas'


def voz_dia(plan, fecha):
    """'¿Qué tengo el jueves?' con el plan de esa semana."""
    hoy = _fecha_de(plan['hoy'])
    dd = next((x for x in plan['dias'] if x['fecha'] == fecha.isoformat()), None)
    nom = _dia_hablado(fecha, hoy)
    cap = nom[0].upper() + nom[1:]
    if dd is None:
        return 'No tengo ese día en el plan.'
    partes = []
    if dd['feriado']:
        partes.append('%s es feriado' % cap)
    rs = dd['reuniones']
    if rs:
        lst = ['%s %s' % (_corto(r['titulo'], 35), _hora_voz(r['hora'])) for r in rs[:3]]
        t = ('tienes una reunión: ' if len(rs) == 1 else 'tienes %d reuniones: ' % len(rs)) + _lista_es(lst)
        if len(rs) > 3:
            t += ', y %d más' % (len(rs) - 3)
        partes.append(t)
    if dd['entregas']:
        partes.append('vence ' + _lista_es(['%s de %s' % (_corto(e['entregable'], 40), e['proyecto_corto'])
                                            for e in dd['entregas'][:3]]))
    ts = [t for t in dd['tareas'] if not t['hecha']]
    if ts:
        lst = [_corto(t['texto'], 60) for t in ts[:2]]
        t = 'te sugiero adelantar: ' + _lista_es(lst)
        if len(ts) > 2:
            t += ', y %d más' % (len(ts) - 2)
        partes.append(t)
    hechas = sum(1 for t in dd['tareas'] if t['hecha'])
    ps = [p for p in dd['pendientes'] if not p['hecha']]
    if ps:
        lst = []
        for p in ps[:2]:
            et = etiqueta_pend(p)[0].lower() + etiqueta_pend(p)[1:]
            if p.get('grupo'):
                a = _por_persona([p])[0]
                cp = _cosas_proyectos(a)
                lst.append('%s %d cosa%s%s' % (et, a['n'], _s(a['n']), (' ' + cp) if cp else ''))
            else:
                lst.append('%s: %s' % (et, _corto(p['texto'], 40)))
        t = _lista_es(lst)
        if len(ps) > 2:
            t += ', y %d más' % (len(ps) - 2)
        partes.append(t)
    if not partes or (len(partes) == 1 and dd['feriado']):
        base = partes[0] + '.' if partes else ''
        return (base + ' ' if base else '') + ('%s lo tienes libre: sin reuniones, entregas ni tareas.' % cap
                                                if not partes else 'No tienes nada anotado.')
    if dd['feriado']:
        txt = partes[0] + '; igual ' + '; '.join(partes[1:]) + '.'
    else:
        txt = cap + ' ' + '; '.join(partes) + '.'
    if hechas:
        txt += ' Ya marcaste %d tarea%s como hecha%s.' % (hechas, _s(hechas), _s(hechas))
    return txt


def _linea_tarea(t):
    n = int(t.get('pasos') or 1)
    return '%s%s%s%s' % ('✓ ' if t.get('hecha') else '', t['texto'],
                         (' (%d pasos%s)' % (n, ', %d hechos' % t['pasos_hechos'] if 0 < t.get('pasos_hechos', 0) < n else ''))
                         if n > 1 else '', ' [%s]' % t['para'] if t['para'] != 'solo tú' else '')


def _lineas_pendiente(p):
    """Buzón: '• Pedir a Ana (2 proyectos, 3 cosas)' + ' ◦ Proyecto Alfa: a; b' por proyecto."""
    if not p.get('grupo'):
        return ['• %s%s: %s%s' % ('✓ ' if p['hecha'] else '', etiqueta_pend(p), p['texto'],
                                  ' (atrasado)' if p.get('atrasado') else '')]
    out = ['• %s%s%s' % ('✓ ' if p['hecha'] else '', p.get('titulo') or etiqueta_pend(p), ' (atrasado)' if p.get('atrasado') else '')]
    for b in p.get('por_proyecto') or []:
        out.append('   ◦ %s%s: %s' % (b['nombre'], (' (%s)' % b['rol']) if b.get('rol') and not p.get('rol') else '',
                                       '; '.join(('✓ ' if c['hecha'] else '') + c['texto'] for c in b['cosas'])))
    return out


def texto_plan(plan):
    """Texto para el Buzón de la app (un día por bloque, viñetas "• "). Los enlaces van aparte."""
    hoy = _fecha_de(plan['hoy'])
    out = [plan['titulo'], '']
    for dd in plan['dias']:
        if not dd['mostrar']:
            continue
        f = _fecha_de(dd['fecha'])
        cab = '%s %d/%d' % (DIAS[f.weekday()].upper(), f.day, f.month)
        if dd['feriado']:
            cab += ' (feriado)'
        if f == hoy:
            cab += ' (hoy)'
        out.append(cab)
        for x in dd['todo_dia']:
            out.append('• Todo el día: %s' % x['titulo'])
        for e in dd['entregas']:
            out.append('• ENTREGA: %s de %s (%s)' % (e['entregable'], e['proyecto_corto'], e['cuando']))
        for b, nom in (('manana', 'Mañana'), ('tarde', 'Tarde')):
            rs = [r for r in dd['reuniones'] if r.get('bloque') == b]
            ts = [t for t in dd['tareas'] if t.get('bloque') == b]
            if not rs and not ts:
                continue
            blo = dd['bloques'].get(b) or {}
            out.append('%s (%s-%s):' % (nom, blo.get('desde', ''), blo.get('hasta', '')))
            for r in rs:
                out.append('• %s %s' % (r['hora'], r['titulo']))
            for t in ts:
                out.append('• Adelantar (%s): %s' % (t['proyecto_corto'], _linea_tarea(t)))
        for p in dd['pendientes']:
            out.extend(_lineas_pendiente(p))
        if dd['vacio']:
            out.append('• Libre')
        out.append('')
    if plan.get('proximas'):
        out.append('DESPUÉS')
        for e in plan['proximas'][:4]:
            f = _fecha_de(e['fecha'])
            out.append('• %s %d/%d: %s de %s' % (DIAS_CORTOS[f.weekday()], f.day, f.month, e['entregable'],
                                                e['proyecto_corto']))
        out.append('')
    h = plan.get('horas_semana_pasada')
    if h and h.get('trabajo_h'):
        out.append('SEMANA PASADA: %s h de trabajo (%s h extra)' % (_num(h['trabajo_h']), _num(h['extra_h'])))
        for p in h['proyectos'][:6]:
            out.append('• %s: %s h' % (p['proyecto'], _num(p['horas'])))
        out.append('')
    for a in plan.get('avisos') or []:
        out.append(a)
    out.append('Marca las tareas como hechas en la pestaña Calendario de la app.')
    return '\n'.join(out).strip()


def _num(x):
    return ('%.1f' % x).rstrip('0').rstrip('.').replace('.', ',')


def enlaces_plan(plan, maximo=40):
    out, vistos = [], set()
    for dd in plan['dias']:
        for x in dd['entregas'] + dd['reuniones'] + dd['pendientes']:
            for en in x.get('enlaces') or []:
                if en['url'] in vistos:
                    continue
                vistos.add(en['url'])
                nombre = x.get('proyecto_corto') or x.get('titulo') or x.get('texto') or ''
                out.append({'titulo': _corto('%s: %s' % (_corto(nombre, 30), en['titulo']), 80), 'url': en['url']})
    return out[:maximo]


COLORES_HTML = ['#e8618c', '#39c5bb', '#f2b84b', '#7aa2f7', '#b48ead', '#8fc97a', '#f28b54', '#5fb3d9']


def html_plan(plan):
    """Página para el PC (informes\\semana_AAAA-MM-DD.html): un día por columna, oscura, sin nada de internet."""
    e = _html.escape
    hoy = plan['hoy']
    cols = []
    for dd in plan['dias']:
        if not dd['mostrar']:
            continue
        cls = 'dia' + (' hoy' if dd['fecha'] == hoy else '') + (' fer' if dd['feriado'] else '') + \
            (' pas' if dd['pasado'] else '')
        h = ['<section class="%s"><h2>%s%s</h2>' % (cls, e(dd['nombre'].capitalize()),
                                                     ' <small>feriado</small>' if dd['feriado'] else '')]
        for x in dd['todo_dia']:
            h.append('<div class="it td">%s</div>' % e(x['titulo']))
        for en in dd['entregas']:
            links = ''.join('<a href="%s">%s</a>' % (e(l['url']), e(l['titulo'])) for l in en['enlaces'][:3])
            h.append('<div class="it ent u-%s" style="--c:%s"><b>Entrega</b> %s<br><span>%s · %s</span>%s</div>' % (
                en['urgencia'], COLORES_HTML[en['color']], e(en['entregable']), e(en['proyecto_corto']),
                e(en['cuando']), ('<div class="lk">%s</div>' % links) if links else ''))
        for b, nom in (('manana', 'Mañana'), ('tarde', 'Tarde')):
            rs = [r for r in dd['reuniones'] if r.get('bloque') == b]
            ts = [t for t in dd['tareas'] if t.get('bloque') == b]
            blo = dd['bloques'].get(b) or {}
            if not rs and not ts:
                continue
            h.append('<h3>%s <small>%s-%s</small></h3>' % (nom, blo.get('desde', ''), blo.get('hasta', '')))
            for r in rs:
                links = ''.join('<a href="%s">%s</a>' % (e(l['url']), e(l['titulo'])) for l in r['enlaces'][:2])
                h.append('<div class="it reu"><b>%s</b> %s%s</div>' % (e(r['hora']), e(r['titulo']),
                                                                       ('<div class="lk">%s</div>' % links) if links else ''))
            for t in ts:
                h.append('<div class="it tar%s" style="--c:%s"><i>%s</i> %s<br><span>%s%s</span>%s</div>' % (
                    ' ok' if t['hecha'] else '', COLORES_HTML[t['color']], '✓' if t['hecha'] else '○', e(t['texto']),
                    e(t['proyecto_corto']), (' · ' + e(t['para'])) if t['para'] != 'solo tú' else '',
                    (('<ul class="pasos">%s</ul>' % ''.join('<li%s>%s</li>' % (' class="ok"' if s['hecha'] else '', e(s['texto']))
                                                         for s in t['subtareas'])) if len(t.get('subtareas') or []) > 1 else '')))
        for p in dd['pendientes']:
            if p.get('grupo'):
                h.append('<div class="it pen%s">%s<ul class="pasos">%s</ul></div>' % (
                    ' ok' if p['hecha'] else '', e(p['titulo']), ''.join(
                        '<li><b>%s</b>%s: %s</li>' % (e(b['nombre']), e(' (%s)' % b['rol']) if b.get('rol') and not p.get('rol') else '',
                                                      e('; '.join(c['texto'] for c in b['cosas'])))
                        for b in p['por_proyecto'])))
            else:
                h.append('<div class="it pen%s">%s: %s</div>' % (' ok' if p['hecha'] else '', e(etiqueta_pend(p)),
                                                                 e(p['texto'])))
        if dd['vacio']:
            h.append('<p class="vac">Libre</p>')
        h.append('</section>')
        cols.append(''.join(h))
    extra = []
    if plan.get('proximas'):
        extra.append('<h2>Después</h2><ul>%s</ul>' % ''.join(
            '<li>%s · %s de %s</li>' % (e(x['fecha'][8:10] + '-' + x['fecha'][5:7]), e(x['entregable']),
                                        e(x['proyecto_corto'])) for x in plan['proximas']))
    hs = plan.get('horas_semana_pasada')
    if hs and hs.get('trabajo_h'):
        extra.append('<h2>Semana pasada</h2><p>%s h de trabajo, %s h extra</p><ul>%s</ul>' % (
            _num(hs['trabajo_h']), _num(hs['extra_h']), ''.join('<li>%s: %s h</li>' % (e(p['proyecto']), _num(p['horas']))
                                                               for p in hs['proyectos'][:8])))
    for a in plan.get('avisos') or []:
        extra.append('<p class="av">%s</p>' % e(a))
    r = plan['resumen']
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><title>%s</title>'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><style>'
            'body{margin:0;background:#14161c;color:#e6e8ee;font:15px/1.45 "Segoe UI",system-ui,sans-serif;padding:20px}'
            'h1{margin:0 0 4px;font-size:24px;color:#39c5bb}.sub{color:#9aa0ad;margin:0 0 18px}'
            '.sem{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}'
            '.dia{background:#1d2028;border-radius:12px;padding:12px;border:1px solid #2a2e39}'
            '.dia.hoy{border-color:#39c5bb;box-shadow:0 0 0 1px #39c5bb}.dia.fer{background:#231d28}.dia.pas{opacity:.65}'
            '.dia h2{font-size:17px;margin:0 0 8px}.dia h2 small{color:#e8618c;font-weight:400}'
            'h3{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#9aa0ad;margin:12px 0 6px}'
            'h3 small{text-transform:none;letter-spacing:0}'
            '.it{background:#262a35;border-radius:8px;padding:7px 9px;margin:5px 0;font-size:14px}'
            '.it span{color:#9aa0ad;font-size:12px}.reu b{color:#7aa2f7}.ent{border-left:4px solid var(--c)}'
            '.ent.u-alta,.ent.u-vencida{background:#3a2230}.ent.u-media{background:#33301f}'
            '.tar{border-left:3px solid var(--c)}.tar i{font-style:normal;color:var(--c)}.tar.ok{opacity:.55;text-decoration:line-through}'
            '.pen{border-left:3px dashed #f2b84b}.pen.ok{opacity:.55}.td{background:#2b2333}'
            '.lk a{display:inline-block;margin:4px 6px 0 0;color:#39c5bb;font-size:12px}.vac{color:#6d7380}'
            '.extra{margin-top:20px;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:12px}'
            '.extra>div{background:#1d2028;border-radius:12px;padding:12px}.extra h2{font-size:16px;margin:0 0 6px}'
            '.av{color:#f2b84b}.pasos{margin:4px 0 0;padding-left:18px;font-size:12px;color:#c3c8d2}.pasos li.ok{text-decoration:line-through;opacity:.6}</style></head><body><h1>%s</h1><p class="sub">%d reuniones · %d entregas · %d tareas '
            '(%d hechas) · %d pendientes de otros · armado %s, sin gastar tokens</p><div class="sem">%s</div>'
            '<div class="extra">%s</div></body></html>') % (
        e(plan['titulo']), e(plan['titulo']), r['reuniones'], r['entregas'], r['tareas'], r['hechas'], r['pendientes'],
        e(plan['generado']), ''.join(cols), ''.join('<div>%s</div>' % x for x in extra))


def guardar_plan(plan, carpeta=None, informes=None):
    """memoria\\semana_plan\\AAAA-MM-DD.json (lunes) + informes\\semana_AAAA-MM-DD.html. Devuelve (json, html)."""
    carpeta = carpeta or CARPETA_PLANES
    informes = informes or INFORMES
    r_json = os.path.join(carpeta, '%s.json' % plan['desde'])
    r_html = os.path.join(informes, 'semana_%s.html' % plan['desde'])
    _escribir_json(r_json, plan)
    os.makedirs(informes, exist_ok=True)
    pag = html_plan(plan)
    try:                                           # 20-11 (_antes_cuenta_u2): enlaces laborales con la cuenta 2
        cuenta_trabajo = None
        pag = cuenta_trabajo.en_html(pag)
    except Exception:
        pass
    import archivo_seguro                          # 26-11: guardado seguro
    archivo_seguro.escribir_texto(r_html, pag)
    return r_json, r_html


def huella_plan(plan):
    """Para no mandar dos veces el mismo plan al buzón (sin contar la hora en que se armó)."""
    d = dict(plan, generado='')
    return hashlib.sha1(json.dumps(d, sort_keys=True, ensure_ascii=False, default=str).encode('utf-8')).hexdigest()[:16]


# ------------------------------------------------------------------ datos reales (servidor del celular y voz)
def _cfg_archivo():
    return leer_json(os.path.join(BASE, 'config.json'), {}) or {}


def eventos_reales(desde, hasta, forzar=False):
    """(eventos, cal_ok) del calendario (Google, solo lectura) con caché de 2 min por rango."""
    clave = (desde.isoformat(), hasta.isoformat())
    c = _EV_CACHE.get(clave)
    if c and not forzar and time.time() - c[0] < EVENTOS_CACHE_S:
        return c[1], c[2]
    try:
        import calendario as CAL
        if not CAL.hay_fuente():
            return None, False
        z = getattr(CAL, 'ZONA', None)
        a, b = dt.datetime.combine(desde, dt.time.min, z), dt.datetime.combine(hasta + dt.timedelta(days=1), dt.time.min, z)
        try:
            ev = CAL._eventos_rango(a, b, ausencias=True)      # 21-11: también "Dentista" y otras ausencias
        except TypeError:
            ev = CAL._eventos_rango(a, b)
        res = (ev, True)
    except Exception:
        res = (None, False)
    if len(_EV_CACHE) > 20:
        _EV_CACHE.clear()
    _EV_CACHE[clave] = (time.time(), res[0], res[1])
    return res


def recolectar(desde, hasta, fuentes=None, cfg=None, ahora=None, forzar=False):
    """Arma el plan con los datos reales; fuentes = {'eventos', 'cal_ok', 'entregas', 'adelantar', 'fuente_tareas',
 'pendientes', 'hechas', 'horas_tot', 'drive', 'corto_f'} para pruebas o para pasar lo que Claudia ya tiene."""
    f = fuentes or {}
    cfg = cfg if isinstance(cfg, dict) else _cfg_archivo()
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    if 'eventos' in f:
        eventos, cal_ok = f['eventos'], f.get('cal_ok', f['eventos'] is not None)
    else:
        # 19-11 tarde: también las reuniones desde hoy y de los días siguientes (para no poner tareas en días con más de
        # 4 h de reuniones aunque queden fuera de lo que se muestra; solo se MUESTRAN las del rango)
        eventos, cal_ok = eventos_reales(min(desde, hoy), max(hasta, hoy) + dt.timedelta(days=MIRAR_ADELANTE + 2), forzar)
    por_conf = f.get('por_confirmar')
    if 'entregas' in f:
        ents = f['entregas']
    else:
        try:
            import entregas as EN
            dat = EN.Entregas().datos(ahora) or {}
            ents = dat.get('entregas') or []
            if por_conf is None:
                por_conf = dat.get('por_confirmar') or []
        except Exception:
            ents = []
    # 20-11: proyectos de su Slack. 'slack_canales': lista (pruebas), None (sin Slack) o 'real' (la caché de
    # proyectos_slack, SIN refrescar: el calendario nunca gasta tokens). Por defecto 'real' solo si las entregas
    # también son las reales (así las pruebas que pasan sus datos no leen nada del PC).
    slack_c = f.get('slack_canales', 'real' if 'entregas' not in f else None)
    alias = f.get('alias')
    slack, fuente_s = None, ''
    if slack_c == 'real':
        try:
            PS = None
            slack_c, fuente_s = PS.canales(None, refrescar=False)
        except Exception:
            slack_c, fuente_s = None, 'nada'
        if alias is None:
            PA = _pa()
            try:
                alias = PA.cargar() if PA else None
            except Exception:
                alias = None
    if slack_c and alias:
        slack = slack_proyectos(slack_c, alias)
        slack['fuente'] = fuente_s or 'prueba'
    if 'adelantar' in f:
        adel, fuente_t = f['adelantar'], f.get('fuente_tareas', '')
    else:
        adel, fuente_t = leer_adelantar()
    pend = f['pendientes'] if 'pendientes' in f else leer_pendientes_info(f.get('ruta_pendientes'))
    hechas = f['hechas'] if 'hechas' in f else cargar_hechas(f.get('ruta_hechas'))
    if 'horas_tot' in f:
        tot = f['horas_tot']
    else:
        tot = None
        try:
            import horas as H
            lun = lunes_de(desde) - dt.timedelta(days=7)
            tot = H.Registro().totales(lun, lun + dt.timedelta(days=6))
        except Exception:
            tot = None
    if 'drive' in f:
        drive = f['drive']
    else:
        try:
            DP = None
            drive = DP.cargar()
        except Exception:
            drive = None
    plan = armar_plan(hoy, desde, hasta, eventos, ents, adel, pend, hechas, laboral=cfg.get('horas_laboral'),
                      feriados=cfg.get('feriados_extra') or [], horas_tot=tot, drive=drive, cal_ok=cal_ok,
                      corto_f=f.get('corto_f'), ahora=ahora, fuente_tareas=fuente_t, por_confirmar=por_conf,
                      slack=slack, alias=alias, equipos=f.get('equipos', 'entregas' not in f),
                      pedidos=f.get('pedidos', 'entregas' not in f))
    if 'hechas' not in f or f.get('ruta_hechas'):      # grupo -> pasos (para marcar/mover el grupo entero)
        try:
            registrar_grupos(plan, f.get('ruta_hechas'))
        except Exception:
            pass
    return plan


def rango_pedido(desde_txt, hasta_txt, hoy=None):
    """GET /calendario?desde=&hasta= -> (desde, hasta) o ValueError. Sin fechas = la semana actual (lun-dom)."""
    hoy = hoy or dt.date.today()
    if not desde_txt and not hasta_txt:
        lun = lunes_de(hoy)
        return lun, lun + dt.timedelta(days=6)
    if not (re.fullmatch(r'\d{4}-\d{2}-\d{2}', desde_txt or '') and re.fullmatch(r'\d{4}-\d{2}-\d{2}', hasta_txt or '')):
        raise ValueError('Fechas no válidas (AAAA-MM-DD).')
    try:
        d, h = dt.date.fromisoformat(desde_txt), dt.date.fromisoformat(hasta_txt)
    except ValueError:
        raise ValueError('Fechas no válidas (AAAA-MM-DD).')
    if h < d or (h - d).days >= MAX_RANGO_DIAS or abs((d - hoy).days) > 800:
        raise ValueError('Rango no válido (máximo %d días).' % MAX_RANGO_DIAS)
    return d, h


def calendario_app(desde, hasta, fuentes=None, ahora=None, forzar=False):
    """Lo que entrega GET /calendario (JSON, 0 tokens)."""
    return recolectar(desde, hasta, fuentes=fuentes, ahora=ahora, forzar=forzar)


# ------------------------------------------------------------------ línea de comandos (la usa avatar3d\main.js: ventana
# del calendario en el PC, sin red ni Claudia): calendario DESDE HASTA [--forzar] | marcar ID true|false [FECHA] |
# mover ID FECHA. Responde JSON en una línea.
def _cli(argv):
    import sys
    try:
        if argv[:1] == ['calendario']:
            d, h = rango_pedido(argv[1] if len(argv) > 1 else '', argv[2] if len(argv) > 2 else '')
            r = calendario_app(d, h, forzar='--forzar' in argv)
        elif argv[:1] == ['marcar'] and len(argv) >= 3:
            r = dict(marcar_tarea(argv[1], argv[2] == 'true', argv[3] if len(argv) > 3 and argv[3] else None), ok=True)
        elif argv[:1] == ['mover'] and len(argv) >= 3:
            r = dict(mover_tarea(argv[1], argv[2]), ok=True)
        else:
            r = {'ok': False, 'error': 'Uso: semana.py calendario DESDE HASTA | marcar ID true|false [FECHA] | mover ID FECHA'}
    except ValueError as e:
        r = {'ok': False, 'error': str(e)}
    except Exception as e:
        r = {'ok': False, 'error': 'No pude armar el calendario (%s).' % str(e)[:120]}
    sys.stdout.buffer.write(json.dumps(r, ensure_ascii=False, default=str).encode('utf-8'))
    sys.stdout.flush()


if __name__ == '__main__':
    import sys
    _cli(sys.argv[1:])
