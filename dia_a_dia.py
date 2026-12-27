"""Día a día de las entregas (05-11, TODO LOCAL: 0 tokens). Lo usan entregas.py y funciones_dia.py.

1. Resumen de la mañana (`resumen`): UNA intervención con lo que vence, dentro de la rutina "buenos días" y del aviso
 diario tras la revisión automática de las 8 (lo que diga primero marca lo dicho; el otro solo agrega lo nuevo):
 - 1.er día hábil de la semana (lunes, o martes si el lunes es feriado): lo que vence esta semana POR PROYECTO.
 - Los demás días hábiles: hoy, mañana y el resto de la semana. Fin de semana y feriados: solo hoy y mañana.
 - Jueves y viernes: además lo del LUNES y MARTES de la semana siguiente.
 - Avisos escalonados a 7, 3 y 1 días de cada entrega, cada uno UNA vez (claves "d7"/"d3"/"d1" en
 memoria\\entregas_avisos.json, el mismo archivo de los avisos de entregas.py).
2. Por voz (`entender`): "abre el TDR de Proyecto Alfa", "abre la carta Gantt de Proyecto Beta", "abre la carpeta de Proyecto Gamma",
 "abre el cronograma de Proyecto Delta" (proyecto por nombre aproximado o palabra propia; si hay varios archivos, el
 más nuevo), "¿qué vence esta semana?", "¿qué entrego el lunes?".
Respaldo/detalle: docs\\HISTORIAL_TECNICO.md "Día a día de entregas (05-11)".
"""
import datetime as dt
import os
import re

import entregas as E

EA = None

NIVELES = (1, 3, 7)                                 # avisos escalonados: días antes de la entrega
MAX_ITEMS = 8                                       # máximo de entregas nombradas por bloque (el resto: "y N más")
EXTS = ('.pdf', '.docx', '.doc', '.xlsx', '.xls', '.xlsm', '.pptx', '.ppt', '.odt', '.ods', '.mpp', '.csv')

# Feriados de Chile: desde el 21-11 viven en feriados_cl.py (una sola fuente para dia_a_dia, horas, entregas_auto y
# entregas_cambios). Aquí se re-exportan con los mismos nombres de antes (dia_a_dia.es_feriado/es_habil/moviles/_FIJOS/
# _MOVILES...). Más días con config "feriados_extra": ["AAAA-MM-DD", ...]
from feriados_cl import (_FIJOS, _MOVILES, _MOVILES_CALC, _lunes_cercano, _pascua, es_feriado, es_habil,  # noqa: F401
                         moviles, solsticio_invierno, sumar_habiles)


def lunes_de(f):
    return f - dt.timedelta(days=f.weekday())


def primer_habil_semana(f, extra=()):
    """1.er día hábil de la semana de f (lunes a viernes), o None si toda la semana es feriado."""
    lun = lunes_de(f)
    for i in range(5):
        d = lun + dt.timedelta(days=i)
        if es_habil(d, extra):
            return d
    return None


# ------------------------------------------------------------------ textos
def _corto(t, maximo=70):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    if len(t) <= maximo:
        return t
    t = t[:maximo].rsplit(' ', 1)[0].rstrip(' ,;:-+')
    return t + '...'


def _f(e):
    return dt.date.fromisoformat(e['fecha'])


def _orden(e):
    return (e['fecha'], e.get('hora') or '', e.get('proyecto') or '')


def nombre(e, con_proyecto=True):
    """Entregable acortado + ' de <proyecto>' (el proyecto nunca se corta)."""
    ent = _corto(e.get('entregable'), 60)
    if not con_proyecto or E.normalizar(e.get('proyecto')) in E.normalizar(e.get('entregable')):
        return ent
    return '%s de %s' % (ent, e.get('proyecto') or '')


def item(e, hoy, con_proyecto=True):
    t = '%s, %s' % (nombre(e, con_proyecto), E.fecha_hablada(_f(e), hoy))
    if e.get('hora'):
        t += ' a las %s' % e['hora']
    return t


def lista(items, hoy, maximo=MAX_ITEMS):
    items = sorted(items, key=_orden)
    t = '; '.join(item(e, hoy) for e in items[:maximo])
    if len(items) > maximo:
        t += '; y %d más' % (len(items) - maximo)
    return t


def por_proyecto(items, hoy, maximo=MAX_ITEMS):
    """'Proyecto Alfa: Certificación, hoy. Proyecto Beta: Hito 1, mañana; Hito 2, el viernes 13.' (proyectos por su 1.ª fecha)."""
    items = sorted(items, key=_orden)
    grupos = {}
    for e in items[:maximo]:
        grupos.setdefault(e.get('proyecto') or 'Sin proyecto', []).append(e)
    partes = ['%s: %s' % (p, '; '.join(item(e, hoy, con_proyecto=False) for e in es)) for p, es in grupos.items()]
    t = '. '.join(partes)
    if len(items) > maximo:
        t += '. Y %d más' % (len(items) - maximo)
    return t


def _s(n):
    return '' if n == 1 else 's'


# ------------------------------------------------------------------ 1. resumen de la mañana
def _nivel(diff):
    for n in NIVELES:
        if 1 <= diff <= n:
            return n
    return None


def _claves_de(e, hoy, clave, dias):
    """Claves que quedan 'dichas' al nombrar la entrega e hoy."""
    diff = (_f(e) - hoy).days
    if diff == 0:
        return [clave(e, 'hoy')]
    out = [clave(e, 'd%d' % n) for n in NIVELES if 1 <= diff <= n]
    if 1 <= diff <= max(1, int(dias)):
        out.append(clave(e, 'antes'))                # así el aviso suelto de entregas.py no lo repite
    return out


def clave_bloque(tipo, f):
    return '%s||%s|resumen' % (tipo, f.isoformat())      # misma forma que entregas.clave (fecha en el 3.er campo)


def armar_resumen(ent, hoy, hechos, clave, dias=2, feriados=()):
    """(texto, claves) con lo que vence, SIN repetir lo ya dicho (hechos = claves ya marcadas). Puro (pruebas)."""
    pend = sorted([e for e in ent if isinstance(e, dict) and e.get('estado') == 'pendiente' and 'fecha' in e and
                   _f(e) >= hoy], key=_orden)
    dicho_ids, claves, partes = set(), [], []
    lm_libre = False

    def nombrar(es):
        for e in es:
            dicho_ids.add(id(e))
            claves.extend(_claves_de(e, hoy, clave, dias))

    domingo = hoy + dt.timedelta(days=6 - hoy.weekday())
    habil = es_habil(hoy, feriados)
    primero = primer_habil_semana(hoy, feriados)
    k_sem = clave_bloque('semana', lunes_de(hoy))
    # (a) resumen de la semana por proyecto: el 1.er día hábil (o el siguiente si ese día Claude no estuvo)
    if habil and primero is not None and hoy >= primero and k_sem not in hechos:
        claves.append(k_sem)
        claves.append(clave_bloque('resto', hoy))
        sem = [e for e in pend if _f(e) <= domingo]
        if sem:
            partes.append('Esta semana vence%s, por proyecto. %s.' % ('n' if len(sem) > 1 else '',
                                                                     por_proyecto(sem, hoy)))
            nombrar(sem)
    # (b) hoy y mañana (cada día, también fin de semana y feriados)
    hoy_l = [e for e in pend if _f(e) == hoy and id(e) not in dicho_ids and clave(e, 'hoy') not in hechos]
    man_l = [e for e in pend if (_f(e) - hoy).days == 1 and id(e) not in dicho_ids and clave(e, 'd1') not in hechos]
    if hoy_l:
        partes.append('Hoy vence%s: %s.' % ('n' if len(hoy_l) > 1 else '', lista(hoy_l, hoy)))
        nombrar(hoy_l)
    if man_l:
        partes.append('Mañana vence%s: %s.' % ('n' if len(man_l) > 1 else '', lista(man_l, hoy)))
        nombrar(man_l)
    # (c) el resto de esta semana (días hábiles; 1 vez al día)
    k_resto = clave_bloque('resto', hoy)
    if habil and k_resto not in hechos and k_resto not in claves:
        claves.append(k_resto)
        resto = [e for e in pend if 2 <= (_f(e) - hoy).days and _f(e) <= domingo and id(e) not in dicho_ids]
        if resto:
            partes.append('Más adelante esta semana: %s.' % lista(resto, hoy))
            nombrar(resto)
    # (d) jueves y viernes: lunes y martes de la semana siguiente
    if hoy.weekday() in (3, 4):
        k_lm = clave_bloque('lunmar', hoy)
        if k_lm not in hechos:
            claves.append(k_lm)
            lun = lunes_de(hoy) + dt.timedelta(days=7)
            lm = [e for e in pend if lun <= _f(e) <= lun + dt.timedelta(days=1) and id(e) not in dicho_ids]
            if lm:
                partes.append('Para el lunes y martes que vienen: %s.' % lista(lm, hoy))
                nombrar(lm)
            else:
                lm_libre = True                  # se dice al final, solo si hay algo más que decir (no pesado)
    # (e) avisos escalonados 7/3/1 días antes (lo que todavía no se nombró en ese nivel)
    esc = []
    for e in pend:
        diff = (_f(e) - hoy).days
        n = _nivel(diff)
        if n is None or id(e) in dicho_ids:
            continue
        if clave(e, 'd%d' % n) in hechos:
            if 1 <= diff <= max(1, int(dias)) and clave(e, 'antes') not in hechos:
                claves.append(clave(e, 'antes'))    # ya avisada en su nivel: el aviso suelto tampoco la repite
            continue
        esc.append(e)
    if esc:
        trozos = []
        for e in sorted(esc, key=_orden)[:MAX_ITEMS]:
            diff = (_f(e) - hoy).days
            trozos.append('%s (%s), en %d día%s' % (nombre(e), E.fecha_hablada(_f(e), hoy).replace(
                'el ', '', 1), diff, _s(diff)))
        t = 'Ojo, se acerca%s: %s' % ('n' if len(esc) > 1 else '', '; '.join(trozos))
        if len(esc) > MAX_ITEMS:
            t += '; y %d más' % (len(esc) - MAX_ITEMS)
        partes.append(t + '.')
        nombrar(esc)
    if lm_libre and partes:
        partes.append('El lunes y martes que vienen no tienes entregas.')
    return ' '.join(partes), list(dict.fromkeys(claves))


def toca_semaforo(hoy, hechos, feriados=()):
    """06-11: el semáforo de proyectos va en el resumen del 1.er día hábil de la semana y los jueves y viernes
 (1 vez al día, clave semaforo||<hoy>|resumen)."""
    k = clave_bloque('semaforo', hoy)
    if k in hechos:
        return None
    if hoy.weekday() in (3, 4) or (es_habil(hoy, feriados) and primer_habil_semana(hoy, feriados) == hoy) or \
            (es_habil(hoy, feriados) and clave_bloque('semana', lunes_de(hoy)) not in hechos):
        return k
    return None


def _cfg_real():
    """config.json (para las casillas de actas y pendientes de información); {} si no se puede."""
    try:
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as f:
            c = json.load(f)
        return c if isinstance(c, dict) else {}
    except Exception:
        return {}


def resumen(obj, ahora=None, dias=2, feriados=(), semaforo_f=None, extras=True):
    # 21-11 (finde_sin_pega.py): extras=False = solo entregas (finde con entrega el lunes): sin faltantes del Drive,
    # actas sin subir, pendientes de información ni datos de actas.
    """Para Entregas (entregas.py): (texto, claves). Quien lo diga marca las claves (obj.marcar). Incluye las
 atrasadas como antes ("Tienes N entregas atrasadas", 1 vez al día). 06-11: semaforo_f(ahora) -> frase del
 semáforo de proyectos (semaforo.py), solo el 1.er día hábil de la semana y los jueves y viernes."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    d = obj.datos(ahora)
    if not d:
        return '', []
    hechos = obj._avisos_hechos()
    ent = [e for e in d.get('entregas') or [] if isinstance(e, dict) and 'fecha' in e]
    texto, claves = armar_resumen(ent, hoy, hechos, obj.clave, dias, feriados)
    try:                       # 05-11 (drive_proyectos.py): "Para el Hito 1 de X (vence ...) falta subir a Drive: ..."
        drive_proyectos = None
        t2, c2 = drive_proyectos.aviso_faltantes(ent, hoy, hechos, obj.clave)
        if t2:
            texto = (texto + ' ' if texto else '') + t2
        claves += c2
    except Exception:
        pass
    # 19-11 (actas_proyectos.py / pendientes_info.py): actas hechas que no están en el Drive y la información que
    # esperas de otros (lo que vence hoy/mañana o venció + UNA pregunta). Solo con las entregas reales (o si el objeto
    # lo pide con avisos_extra=True y sus rutas de prueba): las pruebas con entregas falsas no leen memoria\.
    extra = getattr(obj, 'avisos_extra', None)
    if extra is None:
        extra = os.path.normcase(os.path.abspath(getattr(obj, 'archivo', '') or '')) == \
            os.path.normcase(os.path.abspath(E.ARCHIVO))
    if extra and extras:
        cfg = getattr(obj, 'cfg_extra', None) or _cfg_real()
        for mod, ruta in (('actas_proyectos', getattr(obj, 'actasp_ruta', None)),
                          ('pendientes_info', getattr(obj, 'pinfo_ruta', None)),
                          ('actas_datos', getattr(obj, 'adatos_ruta', None))):     # 20-11: datos que le faltan a actas
            try:
                m = __import__(mod)
                kw = {'est_drive': getattr(obj, 'actasp_drive', None)} if mod == 'actas_proyectos' else {}
                t2, c2 = m.aviso_manana(hoy, hechos, feriados, ruta=ruta, cfg=cfg, **kw)
                if t2:
                    texto = (texto + ' ' if texto else '') + t2
                claves += c2
            except Exception:
                pass
    atr =E.atrasadas(ent, hoy) if obj.clave_atrasadas(hoy) not in hechos else []
    if atr:
        texto = (texto + ' ' if texto else '') + 'Tienes %d entrega%s atrasada%s.' % (len(atr), _s(len(atr)),
                                                                                         _s(len(atr)))
        claves.append(obj.clave_atrasadas(hoy))
    if semaforo_f is not None:
        k_sf = toca_semaforo(hoy, hechos, feriados)
        if k_sf:
            try:
                t3 = semaforo_f(ahora) or ''
            except Exception:
                t3 = ''
            claves.append(k_sf)
            if t3:
                texto = (texto + ' ' if texto else '') + t3
    if not texto:             # nada que decir: los bloques igual quedan marcados (no se re-evalúan hoy)
        return '', claves
    return texto, claves


# ------------------------------------------------------------------ 2. por voz
_PRE = E._PRE
_DOC = (r'(?P<doc>tdrs?|t d r|terminos de referencia|bases tecnicas|cartas? gantt|cartas? gant|gantt|gant|'
        r'cronogramas?|propuestas?(?: tecnicas?)?|carpeta|archivos?|documentos?)')
_ABRIR = re.compile(_PRE + r'(?:abre\w*|abri\w*|muestra\w*|ensena\w*|pasa\w*|busca\w* y abre\w*)\s+'
                    r'(?:el |la |los |las |mi |mis |tu )?' + _DOC +
                    r'\s+(?:de |del |de la |para el |para la )(?:proyecto |los |las |la |el )?(?P<proy>.+)$')
_DIA_N = {'lunes': 0, 'martes': 1, 'miercoles': 2, 'jueves': 3, 'viernes': 4, 'sabado': 5, 'domingo': 6}
_PIDE = re.compile(_PRE + r'(?:y\s+)?(?:que|cuales?|cuantas?|cual)\s+(?:cosas?\s+|entregas?\s+|entregables?\s+)?'
                   r'(?:vence\w*|entrego|entregamos|tengo que entregar|hay que entregar|me toca entregar|'
                   r'tengo de entrega|(?:entregas?|entregables?) (?:tengo|hay))\b(?P<resto>.*)$')
_TIEMPO = re.compile(r'\b(?:hoy|manana|semana|mes|lunes|martes|miercoles|jueves|viernes|sabado|domingo)\b')


def tipo_doc(pal):
    p = E.normalizar(pal)
    if re.match(r'(?:tdr|t d r|terminos|bases)', p):
        return 'tdr'
    if re.match(r'(?:carta|gant|cronograma)', p):
        return 'gantt'
    if p.startswith('propuesta'):
        return 'propuesta'
    if p.startswith('carpeta'):
        return 'carpeta'
    return 'archivo'


def entender(n, proyectos=None, hoy=None, crudo=None):
    """n = frase normalizada (entregas.normalizar). ('abrir', {'tipo', 'proyecto'}) | ('vence', rango) |
 ('dia', 'AAAA-MM-DD' o nombre del día) | None. "abre la carpeta de X" solo si X se parece a un proyecto
 (así "abre la carpeta de descargas" sigue siendo de pc.py). crudo = frase sin normalizar (para "4/12");
 hoy = fecha de hoy (pruebas)."""
    m = _ABRIR.match(n)
    if m:
        tipo = tipo_doc(m.group('doc'))
        proy = E._cola(re.sub(r'\b(?:en la pantalla \w+|por favor)\b', ' ', m.group('proy')))
        if not proy or re.fullmatch(r'(?:proyectos?|claude|entregas|tdrs?|cartas gantt)', proy):
            return None
        if tipo in ('carpeta', 'archivo'):
            if not buscar_proyecto(proy, proyectos if proyectos is not None else listar_proyectos()):
                return None
        return ('abrir', {'tipo': tipo, 'proyecto': proy})
    m = _PIDE.match(n)
    if m:
        resto = m.group('resto')
        f = fecha_exacta(crudo if crudo and '/' in crudo else resto, hoy)   # 15-11: manda sobre el nombre del día
        if f:
            return ('dia', f.isoformat())
        if not _TIEMPO.search(resto) and not re.search(r'\bvence', n):
            return None
        for dia, num in _DIA_N.items():
            if re.search(r'\b%s\b' % dia, resto):
                prox = bool(re.search(r'\b(?:proximo|que viene|siguiente|de la proxima semana|otro)\b', resto))
                return ('dia', '%s%s' % (dia, '+' if prox else ''))
        if not re.search(r'\bvence', n):       # "¿qué entregas tengo esta semana?" sigue en entregas.py ('lista')
            return None
        return ('vence', E.rango_de(resto) if _TIEMPO.search(resto) else 'semana')
    return None


def fecha_de_dia(dato, hoy):
    """'lunes' = el próximo lunes (hoy si hoy es lunes); 'lunes+' = el de la semana que viene; 'AAAA-MM-DD' = esa."""
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', dato):     # 15-11: fecha exacta ("¿qué entregas tengo el 4 de diciembre?")
        try:
            return dt.date.fromisoformat(dato)
        except ValueError:
            pass
    prox = dato.endswith('+')
    num = _DIA_N.get(dato.rstrip('+'), 0)
    diff = (num - hoy.weekday()) % 7
    if prox and diff == 0:
        diff = 7
    return hoy + dt.timedelta(days=diff)


# ------------------------------------------------------------------ 15-11: fecha exacta en la frase
_MESES = {'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
          'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12}
_DIAS_PAL = {'primero': 1, 'primer': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6,
             'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14,
             'quince': 15, 'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20,
             'veintiuno': 21, 'veintiun': 21, 'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24,
             'veinticinco': 25, 'veintiseis': 26, 'veintisiete': 27, 'veintiocho': 28, 'veintinueve': 29,
             'treinta': 30, 'treinta y uno': 31, 'treinta y un': 31}
for _i, _p in enumerate(['uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve'], 1):
    _DIAS_PAL['veinte y ' + _p] = 20 + _i                 # Whisper a veces lo escribe separado
_DIA_RX = r'(?:\d{1,2}|' + '|'.join(sorted((re.escape(k) for k in _DIAS_PAL), key=len, reverse=True)) + r')'
_MES_RX = r'(?:' + '|'.join(_MESES) + r')'
_SEM_RX = r'(?:lunes|martes|miercoles|jueves|viernes|sabado|domingo)'
_ANO_RX = r'(?:\s+(?:de|del)\s+(?:ano\s+)?(?P<y>\d{4}))?'
# "el (lunes) 4 de diciembre", "el día 4 de diciembre", "4 de diciembre", "primero de diciembre" (+ "del 2027")
_F_MES = re.compile(r'\b(?:(?:el|dia|' + _SEM_RX + r')\s+(?:dia\s+)?(?P<d1>' + _DIA_RX + r')\s+(?:de\s+)?(?P<m1>' +
                    _MES_RX + r')|(?P<d2>' + _DIA_RX + r')\s+de\s+(?P<m2>' + _MES_RX + r'))\b' + _ANO_RX)
# "el 4/12" (normalizado "el 4 12") y "el 4/12/2026"
_F_NUM = re.compile(r'\b(?:el|dia|' + _SEM_RX + r')\s+(?:dia\s+)?(?P<d>\d{1,2})\s+(?P<m>\d{1,2})'
                    r'(?:\s+(?P<y>\d{4}|\d{2}))?\b')
_F_BARRA = re.compile(r'(?<![\d/])(?P<d>\d{1,2})[/-](?P<m>\d{1,2})(?:[/-](?P<y>\d{4}|\d{2}))?(?![\d/])')
# solo el día: "el 4", "el día 4", "el día cuatro", "el lunes 7" (no "las próximas 4", "en 4 días", "a las 4")
_F_DIA = re.compile(r'\b(?:(?:el|' + _SEM_RX + r')\s+(?:dia\s+)?(?P<d1>\d{1,2})|dia\s+(?P<d2>' + _DIA_RX + r'))\b'
                    r'(?!\s+(?:de\s+(?!' + _MES_RX + r')|dias?\b|semanas?\b|mes(?:es)?\b|horas?\b|minutos?\b|'
                    r'entregas?\b|entregables?\b|proxim\w*|siguientes?\b|y\s+media\b))')


def _num_dia(x):
    x = (x or '').strip()
    return int(x) if x.isdigit() else _DIAS_PAL.get(x)


def _armar(d, m, y, hoy):
    try:
        if y:
            y = int(y)
            return dt.date(y + 2000 if y < 100 else y, m, d)
        f = dt.date(hoy.year, m, d)
    except (ValueError, TypeError):
        return None
    if f < hoy - dt.timedelta(days=30):             # "el 4 de enero" dicho en noviembre = el del año que viene
        try:
            f = dt.date(hoy.year + 1, m, d)
        except ValueError:
            return None
    return f


def fecha_exacta(texto, hoy=None):
    """dt.date si la frase nombra una fecha exacta ("el 4 de diciembre", "el día 4", "4/12", "el primero de
 diciembre del 2027"), o None. Acepta la frase cruda o ya normalizada. Una cantidad ("las próximas 4 entregas",
 "en 4 días", "a las 4") no es fecha: pide "el"/"día"/"de <mes>" o el formato d/m."""
    hoy = hoy or dt.date.today()
    crudo = str(texto or '')
    m = _F_BARRA.search(crudo)
    if m:
        return _armar(int(m.group('d')), int(m.group('m')), m.group('y'), hoy)
    n = E.normalizar(crudo)
    n = re.sub(r'\b(?:del?\s+)?(?:este|presente)\s+ano\b', ' ', n)
    m = _F_MES.search(n)
    if m:
        d = _num_dia(m.group('d1') or m.group('d2'))
        return _armar(d, _MESES[m.group('m1') or m.group('m2')], m.group('y'), hoy) if d else None
    m = _F_NUM.search(n)
    if m and 1 <= int(m.group('m')) <= 12:
        return _armar(int(m.group('d')), int(m.group('m')), m.group('y'), hoy)
    m = _F_DIA.search(n)
    if m:
        d = _num_dia(m.group('d1') or m.group('d2'))
        if not d or d > 31:
            return None
        mes, ano = hoy.month, hoy.year
        if d < hoy.day:                              # "el 4" dicho el 15 = el 4 del mes siguiente
            mes, ano = (1, ano + 1) if mes == 12 else (mes + 1, ano)
        try:
            return dt.date(ano, mes, d)
        except ValueError:
            return None
    return None


def responder(obj, accion, dato, ahora=None):
    """'vence' y 'dia' (los llama Entregas.responder)."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    d = obj.datos(ahora)
    if not d:
        return ('Todavía no reviso tus TDR y cartas Gantt; lo hago sola cada mañana. Si quieres ahora, dime: '
                'actualiza mis entregas.')
    pend = [e for e in d.get('entregas') or [] if isinstance(e, dict) and 'fecha' in e and E.es_pendiente(e)]
    if accion == 'dia':
        f = fecha_de_dia(str(dato or 'lunes'), hoy)
        items = [e for e in pend if _f(e) == f]
        cuando = E.fecha_hablada(f, hoy)
        cuando_m = cuando[:1].upper() + cuando[1:]
        if not items:
            t = '%s no tienes entregas.' % cuando_m
            prox = sorted((e for e in pend if _f(e) > f), key=_orden)
            if prox:
                t += ' La siguiente es %s.' % item(prox[0], hoy)
            return t
        return '%s vence%s: %s.' % (cuando_m, 'n' if len(items) > 1 else '', por_proyecto(items, hoy))
    rango = dato or 'semana'
    ini, fin = E.rango_fechas(rango, hoy)
    items = [e for e in pend if ini <= _f(e) <= fin]
    nombre = E.NOMBRE_RANGO.get(rango, 'esta semana')
    if not items:
        t = 'No vence nada %s.' % nombre
        prox = sorted((e for e in pend if _f(e) > fin), key=_orden)
        if prox and rango != 'todas':
            t += ' La siguiente es %s.' % item(prox[0], hoy)
        return t
    return '%s vence%s, por proyecto. %s.' % (nombre[:1].upper() + nombre[1:], 'n' if len(items) > 1 else '',
                                             por_proyecto(items, hoy))


# ------------------------------------------------------------------ abrir TDR / Gantt / carpeta de un proyecto
def dir_proyectos():
    return (EA.RUTAS.get('proyectos') if EA is not None else None) or os.path.join(E.BASE, 'proyectos')


def listar_proyectos(dir_proy=None):
    dir_proy = dir_proy or dir_proyectos()
    if EA is not None:
        return EA.proyectos_existentes(dir_proy)
    try:
        return sorted(x.name for x in os.scandir(dir_proy) if x.is_dir())
    except OSError:
        return []


def _tokens(t):
    if EA is not None:
        return EA.tokens_propios(t)
    return {x for x in re.findall(r'[a-z0-9]+', E.normalizar(t)) if len(x) >= 3}


def puntaje(consulta, carpeta):
    c = E.normalizar(consulta)
    if not c:
        return 0
    if c == E.normalizar(carpeta):
        return 101
    pal = {x for x in re.findall(r'[a-z0-9]+', c) if len(x) >= 3}
    pal |= {a + b for a, b in zip(c.split(), c.split()[1:])}          # "san pedro" = "sanpedro"
    propias = _tokens(carpeta)
    if pal & propias:
        return 100
    if EA is not None:
        try:
            if EA.comunes(consulta, carpeta):        # "alfa" ~ "proyectoalfa"
                return 95
        except Exception:
            pass
    return E.parecido(consulta, carpeta)


def buscar_proyecto(consulta, proyectos, minimo=75):
    """Carpetas que calzan con lo dicho, la mejor primero ([] si ninguna)."""
    pts = sorted(((puntaje(consulta, p), i, p) for i, p in enumerate(proyectos or [])), key=lambda x: (-x[0], x[1]))
    if not pts or pts[0][0] < minimo:
        return []
    tope = pts[0][0]
    return [p for s, _, p in pts if s >= max(minimo, tope - 5)]


def tipo_archivo(nombre):
    t = EA.tipo_por_nombre(nombre) if EA is not None else None
    if t == 'hitos':
        return 'gantt'
    if t:
        return t
    n = E.normalizar(os.path.splitext(nombre)[0].replace('_', ' ').replace('-', ' '))
    if re.search(r'\b(?:tdr|terminos de referencia|bases)\b', n):
        return 'tdr'
    if re.search(r'\b(?:gantt|gant|cronograma)', n):
        return 'gantt'
    if re.search(r'\bpropuesta', n):
        return 'propuesta'
    return None


def archivos_de(carpeta, profundidad=2):
    out = []

    def rec(c, nivel):
        try:
            for x in os.scandir(c):
                if x.is_dir() and nivel < profundidad and not x.name.startswith(('.', '_')):
                    rec(x.path, nivel + 1)
                elif x.is_file() and os.path.splitext(x.name)[1].lower() in EXTS and not x.name.startswith('~$'):
                    out.append(x.path)
        except OSError:
            pass
    rec(carpeta, 0)
    return out


def elegir_archivo(carpeta, tipo):
    """El archivo más nuevo del tipo pedido (fecha de modificación), o None."""
    cands = [a for a in archivos_de(carpeta) if tipo_archivo(os.path.basename(a)) == tipo]
    if not cands:
        return None
    return max(cands, key=lambda a: (os.path.getmtime(a), a))


NOMBRE_TIPO = {'tdr': 'el TDR', 'gantt': 'la carta Gantt', 'propuesta': 'la propuesta técnica',
               'carpeta': 'la carpeta', 'archivo': 'los archivos'}


def preparar_apertura(dato, dir_proy=None):
    """(ruta o None, frase). Decide QUÉ abrir, sin abrir nada (puro salvo leer el disco)."""
    dir_proy = dir_proy or dir_proyectos()
    tipo, consulta = dato.get('tipo') or 'archivo', dato.get('proyecto') or ''
    proys = listar_proyectos(dir_proy)
    cands = buscar_proyecto(consulta, proys)
    if not cands:
        return None, 'No encontré el proyecto "%s". Tengo: %s.' % (E._limpiar_celda(consulta, 50),
                                                                  ', '.join(proys[:8]) or 'ninguno todavía')
    if tipo in ('carpeta', 'archivo'):
        p = max(cands, key=lambda c: (len(archivos_de(os.path.join(dir_proy, c))), -cands.index(c)))
        return os.path.join(dir_proy, p), 'Listo, abrí la carpeta de %s.' % p
    hallados = [(c, elegir_archivo(os.path.join(dir_proy, c), tipo)) for c in cands]
    hallados = [(c, a) for c, a in hallados if a]
    if not hallados:
        p = cands[0]
        otros = sorted({tipo_archivo(os.path.basename(a)) for a in archivos_de(os.path.join(dir_proy, p))} - {None})
        t = 'No tengo %s de %s.' % (NOMBRE_TIPO.get(tipo, 'ese archivo'), p)
        if otros:
            t += ' Sí tengo %s.' % ' y '.join(NOMBRE_TIPO.get(o, o) for o in otros)
        return None, t
    c, a = max(hallados, key=lambda x: os.path.getmtime(x[1]))
    return a, 'Listo, abrí %s de %s.' % (NOMBRE_TIPO.get(tipo, 'el archivo'), c)


def abrir_pedido(fd, dato, abridor=None):
    """Lo llama funciones_dia._entregas ('abrir'). fd = FuncionesDia. abridor inyectable (pruebas)."""
    if fd._a_distancia():
        fd.decir('Ese archivo está en el PC: eso pídemelo desde el PC.')
        return True
    try:
        pc = getattr(fd.J, 'pc', None)
        if pc is not None and pc.en_transmision():
            fd.decir('Estás transmitiendo: no abro archivos en la pantalla principal.')
            return True
    except Exception:
        pass
    ruta, frase = preparar_apertura(dato or {})
    if not ruta:
        fd.decir(frase, recordar=False)
        return True
    try:
        if abridor is not None:
            abridor(ruta)
        elif getattr(fd.J, 'EN_PRUEBA', False):
            fd.log('Entregas: (prueba) abriría %s' % ruta, 'g')
        else:
            os.startfile(ruta)
        fd.log('Entregas: abrí %s' % ruta, 'g')
    except Exception as e:
        fd.log('Entregas: no pude abrir %s (%s)' % (ruta, e), 'a')
        fd.decir('No pude abrir el archivo.')
        return True
    fd.decir(frase, recordar=False)
    return True
