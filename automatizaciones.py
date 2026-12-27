"""Tareas automáticas por voz (12-11, idea 32): "Claude, cada lunes a las 9 dime mis encargos de la semana",
"todos los días a las 18 recuérdame registrar horas", "cada viernes revisa los precios".

- Se entiende LOCAL (sin tokens): repetición (todos los días, de lunes a viernes, cada lunes y jueves, los fines de
 semana, el día 5 de cada mes), hora (reusa agendar._RE_HORA / decidir_hora: "a las 9", "a las 6 de la tarde",
 "a las 18:30", "al mediodía", "en la mañana") y la acción (lo que queda).
- Se guarda en memoria\\automatizaciones.json. Tipos: 'aviso' ("recuérdame X" = Claude lo dice, 0 tokens), 'orden' (una
 orden que Claudia ya hace local: se ejecuta como si la escribieras, por el mismo camino de siempre = mismos filtros y
 guardia, 0 tokens) y 'claude' (algo que iría a Claude: al crearla avisa que gastará tokens y pide "sí").
- Lo delicado (borrar, apagar el PC, permisos, enviar mensajes, cancelar...) NUNCA se programa: necesita tu "sí" en el
 momento.
- Jugando, transmitiendo o en reunión no se ejecuta: espera hasta 30 min; si sigue ocupado se la salta y lo avisa.
 16-11: un 'aviso' llega al celular (importante) A LA HORA aunque Claude espere; "de lunes a viernes / días hábiles"
 (`habiles`) se salta los feriados de Chile; `frase` opcional = el texto exacto que se dice (si no, "Te recuerdo: X.").
- Voz: "¿qué tareas automáticas tengo?", "borra la del lunes", "borra la tarea de los precios", "pausa la del viernes",
 "reanuda las tareas automáticas", "borra todas las tareas automáticas" (pide sí). Config "automatizaciones".
Enganche: funciones_dia (entender / reconoce / responder / tick), como cierre_dia.py."""
import datetime as dt
import json
import os
import re
import time

try:
    import agendar as _A
except Exception:                         # pragma: no cover
    _A = None

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'automatizaciones.json')
VENTANA_S = 30 * 60                       # jugando/transmitiendo/en reunión: espera hasta 30 min y luego la salta
VENTANA_RESP_S = 90                       # para contestar "¿La programo igual?" / "¿Las borro todas?"
CADA_S = 20                               # cada cuánto mira el tick
MAX_TAREAS = 30
HORA_DEF = '10:00'

DIAS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']
DIAS_TILDE = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
TXT_APAGADO = 'Las tareas automáticas están apagadas en la configuración.'
TXT_DELICADA = ('Eso no lo dejo programado: es delicado y necesito tu "sí" en el momento. Pídemelo cuando quieras.')


# ------------------------------------------------------------------ texto
def normalizar(t):
    t = re.sub(r'(\d)[.h](\d\d)\b', r'\1:\2', str(t or ''))          # "18.30" / "18h30" -> 18:30
    if _A is not None:
        return _A.normalizar(t)
    import unicodedata
    t = unicodedata.normalize('NFD', t.lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9:/ ]+', ' ', t)).strip()


def _palabras(texto):
    """[(original, normalizada)] palabra a palabra (para devolver la acción con sus tildes)."""
    texto = re.sub(r'(\d)[.h](\d\d)\b', r'\1:\2', str(texto or ''))
    if _A is not None:
        return _A._palabras(texto)
    return [(w, normalizar(w)) for w in texto.split() if normalizar(w)]


_D = '(?:' + '|'.join(DIAS) + ')'
_RE_TODOS = re.compile(r'\b(?:todos los dias|todos los santos dias|cada dia|cada un dia|diariamente|a diario|'
                       r'todas las (manana|tarde|noche)s|cada (manana|tarde|noche))\b')
_RE_HABILES = re.compile(r'\b(?:de lunes a viernes|(?:todos )?los dias habiles|cada dia habil|(?:todos )?los dias de '
                         r'semana|entre semana|(?:todos )?los dias laborales)\b')
_RE_FINDE = re.compile(r'\b(?:(?:todos )?los fines de semana|cada fin de semana|los findes|cada finde)\b')
_RE_DIAS = re.compile(r'\b(cada|todos los|todas las|los)\s+(' + _D + r'(?:\s*(?:y|e)?\s*(?:los\s+)?' + _D + r')*)\b')
_RE_SEMANA = re.compile(r'\b(?:cada semana|todas las semanas|semanalmente)\b')
_RE_MES = re.compile(r'\b(?:(?:el|los)\s+(?:dia\s+)?(\d{1,2}|primero)\s+de\s+cada\s+mes|cada mes(?:\s+el(?:\s+dia)?\s+'
                     r'(\d{1,2}|primero))?|todos los meses(?:\s+el(?:\s+dia)?\s+(\d{1,2}|primero))?|mensualmente)\b')
_RE_MEDIODIA = re.compile(r'\b(?:al|a|a eso del)\s+medio\s?dia\b')
_RE_FRANJA = re.compile(r'\b(?:en|por|de) la (manana|tarde|noche)\b')
_LLENO = re.compile(r'^(?:(?:oye|claude|claude|claudia|claudio|por favor|porfa|ya|ahora|quiero que|necesito que|'
                    r'me gustaria que|puedes|podrias|que|y|,)\s+)+')
_COLA = re.compile(r'\s+(?:por favor|porfa|po|claude|gracias)$')

# lo delicado no se programa (necesita tu "sí" en el momento)
_DELICADO = re.compile(
    r'\b(?:permisos?|bypass|control total|modo total|borra\w*|elimina\w*|papelera|olvida\w*|formatea\w*|desinstala\w*|'
    r'instala\w*|apagate|apaga(?:r)? (?:el |mi |la )?(?:pc|computador\w*|equipo|compu|notebook)|reinicia\w*|'
    r'suspende\w*|hiberna\w*|cierra (?:claudia|claude|todo)|cierrate|enviale|envia\w*|manda(?:le|me)? (?:un |el |este )?'
    r'(?:mensaje|mensaje|mail|whatsapp|wsp)|whatsapp|wsp|publica\w*|compra\w*|paga\w*|transfier\w*|transferencia|'
    r'contrasena\w*|clave\w*|token\w*|tailscale|agenda\w*|unete|unirte)\b')
# alarmas/temporizadores siguen en temporizador.py (no se roban)
_NO_ES = re.compile(r'\b(?:despiertame|despertame|levantame|alarmas?|temporizador\w*|pomodoro|cronometro)\b')
_AVISO = re.compile(r'^(?:recuerdame|recordarme|acuerdame|me recuerdas|me recordai|avisame|me avisas|dime)\s+'
                    r'(?:que\s+|de\s+|a\s+|para\s+)?(.+)$')
_AVISO_ESTRICTO = re.compile(r'^(?:recuerdame|recordarme|acuerdame|me recuerdas|me recordai)\b|'
                             r'^(?:avisame|me avisas|dime)\s+(?:que|de|para)\b')

# voz: listar / borrar / pausar
_TAREA = r'(?:tareas? (?:automaticas?|programadas?|repetidas?)|automatizacion(?:es)?|rutinas? automaticas?)'
_RE_LISTAR = re.compile(r'\b(?:que|cuales|cuantas|mis|lista\w*|dime|muestrame|tengo|hay)\b.*\b' + _TAREA + r'\b|^'
                        + _TAREA + r'$')
_VERBO_BORRAR = r'(?:borra\w*|quita\w*|elimina\w*|saca\w*|cancela\w*|anula\w*)'
_VERBO_PAUSAR = r'(?:pausa\w*|deten\w*|desactiva\w*|suspende\w*|congela\w*)'
_VERBO_REANUDAR = r'(?:reanuda\w*|reactiva\w*|activa\w*|retoma\w*|despausa\w*|vuelve a activar)'
_RE_TODAS = re.compile(r'^(?:' + _VERBO_BORRAR + '|' + _VERBO_PAUSAR + '|' + _VERBO_REANUDAR + r')\s+(?:todas\s+)?'
                       r'(?:las|mis)\s+(?:todas\s+)?' + _TAREA + r'$')
_RE_REF = re.compile(r'^(' + _VERBO_BORRAR + '|' + _VERBO_PAUSAR + '|' + _VERBO_REANUDAR + r')\s+la\s+(?:'
                     + _TAREA + r'\s+)?(?:(?:del?|de los|de las|de la|que)\s+)?(.+)$')
_RE_REF_TAREA = re.compile(r'^(' + _VERBO_BORRAR + '|' + _VERBO_PAUSAR + '|' + _VERBO_REANUDAR + r')\s+(?:la|mi|esa)\s+'
                           + r'(' + _TAREA + r'|tarea)(?:\s+(?:del?|de los|de las|de la|que)?\s*(.+))?$')


_RE_REF_HORA = re.compile(r'^(?:a |para )?(?:las? )?(\d{1,2}(?::\d\d)?)\b(.*)$')
_RE_ULTIMA = re.compile(r'^(?:ultima|ultimo|recien creada|que acabo de crear|que creaste)$')


def _tipo_verbo(v):
    if re.match(_VERBO_BORRAR, v):
        return 'borrar'
    if re.match(_VERBO_PAUSAR, v):
        return 'pausar'
    return 'reanudar'


# ------------------------------------------------------------------ repetición y hora
def _dias_de(txt):
    return sorted({DIAS.index(d) for d in re.findall(_D, txt)})


def repeticion(n):
    """(dias [0-6] o None, dia_mes o None, franja, [spans], fuerte). fuerte=False: "los lunes" (sin "cada")."""
    m = _RE_MES.search(n)
    if m:
        d = m.group(1) or m.group(2) or m.group(3)
        dm = 1 if d in (None, 'primero') else int(d)
        if 1 <= dm <= 31:
            return None, dm, None, [m.span()], True
    m = _RE_HABILES.search(n)
    if m:
        return [0, 1, 2, 3, 4], None, None, [m.span()], True
    m = _RE_FINDE.search(n)
    if m:
        return [5, 6], None, None, [m.span()], True
    m = _RE_DIAS.search(n)
    if m:
        return _dias_de(m.group(2)), None, None, [m.span()], m.group(1) != 'los'
    m = _RE_TODOS.search(n)
    if m:
        return list(range(7)), None, m.group(1) or m.group(2), [m.span()], True
    m = _RE_SEMANA.search(n)
    if m:
        return [0], None, None, [m.span()], True
    return None, None, None, [], False


def hora(n, franja=None):
    """('HH:MM', [spans], dicha). dicha=False: no dijo hora (se usa la de la franja o HORA_DEF)."""
    if _A is not None:
        m = _A._RE_HORA.search(n)
        if m:
            r = _A._hora_de(*m.groups()[:5])
            if r:
                h, mi, per = r
                pista = 'pm' if (franja in ('tarde', 'noche')) else ('am' if franja == 'manana' else None)
                h2, mi2, amb = _A.decidir_hora(h, mi, per, pista)
                return '%02d:%02d' % (h2, mi2), [m.span()], True
    m = _RE_MEDIODIA.search(n)
    if m:
        return '12:00', [m.span()], True
    m = _RE_FRANJA.search(n)
    if m:
        return {'manana': '09:00', 'tarde': '15:00', 'noche': '21:00'}[m.group(1)], [m.span()], True
    if franja:
        return {'manana': '09:00', 'tarde': '15:00', 'noche': '21:00'}[franja], [], True
    return None, [], False


def _accion(texto, spans):
    """La acción (texto original, con tildes) sin la repetición ni la hora ni rellenos."""
    pal = _palabras(texto)
    pos, out = 0, []
    for orig, nrm in pal:
        ini, fin = pos, pos + len(nrm)
        pos = fin + 1
        if any(ini < b and fin > a for a, b in spans):
            continue
        out.append((orig, nrm))
    n = ' '.join(x[1] for x in out)
    o = ' '.join(x[0] for x in out)
    # quitar rellenos del inicio y del final (en paralelo en original y normalizado)
    while True:
        m = _LLENO.match(n + ' ')
        if not m or not m.group(0).strip():
            break
        k = len(m.group(0).strip().split())
        n = ' '.join(n.split()[k:])
        o = ' '.join(o.split()[k:])
    while True:
        m = _COLA.search(n)
        if not m:
            break
        k = len(m.group(0).split())
        n = ' '.join(n.split()[:-k])
        o = ' '.join(o.split()[:-k])
    o = o.strip(' ,.;:¿?¡!')
    return o, n.strip()


def entender(texto, tareas=None):
    """Puro (no hace nada). ('crear', datos) | ('listar', None) | ('borrar'|'pausar'|'reanudar', ref) |
 ('borrar_todas'|'pausar_todas'|'reanudar_todas', None) | None.
 tareas: la lista guardada; "borra la del lunes" (sin decir "tarea") solo calza si hay alguna que coincida."""
    n = normalizar(texto)
    if not n or len(n.split()) > 30:
        return None
    if _RE_LISTAR.search(n) and not re.match(_VERBO_BORRAR + '|' + _VERBO_PAUSAR + '|' + _VERBO_REANUDAR, n):
        return ('listar', None)
    sin_pre = _LLENO.sub('', n + ' ').strip() or n
    m = _RE_TODAS.match(sin_pre)
    if m:
        return (_tipo_verbo(sin_pre.split()[0]) + '_todas', None)
    m = _RE_REF_TAREA.match(sin_pre)
    if m:
        ref = (m.group(3) or '').strip()
        # "tarea" a secas ("borra la tarea de los precios"): solo si hay una tarea automática que calce
        if m.group(2) != 'tarea' or (tareas and ref and buscar(tareas, ref)):
            return (_tipo_verbo(m.group(1)), ref)
    m = _RE_REF.match(sin_pre)
    if m and tareas:
        # sin decir "tarea": solo "la del lunes", "la de las 9", "la última" (y si hay alguna que calce)
        ref = m.group(2).strip()
        # 25-11 (_antes_controles): el día debe ir AL PRINCIPIO ("la del martes"); "cancela la reunión del martes"
        # borraba una tarea de lunes a viernes porque solo se buscaba el día en cualquier parte
        if ref and (re.match(r'(?:(?:los|las|el)\s+)?' + _D + r'\b', ref) or _RE_REF_HORA.match(ref) or
                    _RE_ULTIMA.match(ref)) and \
                buscar(tareas, ref, estricto=True):
            return (_tipo_verbo(m.group(1)), ref)
    # crear
    dias, dia_mes, franja, sp_r, fuerte = repeticion(n)
    if dias is None and dia_mes is None:
        return None
    hh, sp_h, dicha = hora(n, franja)
    if not fuerte and not dicha:
        return None                       # "los lunes tengo reunión": no es una tarea automática
    accion, acc_n = _accion(texto, sp_r + sp_h)
    if not acc_n or len(acc_n.split()) < 1:
        return None
    if _NO_ES.search(acc_n):
        return None
    primera = acc_n.split()[0]
    # la acción debe empezar con un verbo de orden (imperativo) o "recuérdame"/"avísame"
    if not re.match(r'^(?:recuerdame|recordarme|acuerdame|me recuerdas|me recordai|avisame|me avisas|dime|di|'
                    r'cuentame|lee\w*|revisa\w*|mira\w*|pon\w*|abre\w*|cierra\w*|muestra\w*|busca\w*|haz\w*|'
                    r'dame|apaga\w*|prende\w*|enciende\w*|baja\w*|sube\w*|pausa\w*|para|toca\w*|canta\w*|'
                    r'actualiza\w*|guarda\w*|limpia\w*|cambia\w*|activa\w*|desactiva\w*|silencia\w*|anota\w*|'
                    r'registra\w*|resume\w*|resumeme|preguntame|hazme|ensename|repasa\w*|vigila\w*|chequea\w*|'
                    r'comprueba\w*|verifica\w*|calcula\w*|traduce\w*|borra\w*|elimina\w*|envia\w*|manda\w*|'
                    r'reinicia\w*|publica\w*|compra\w*|paga\w*|\w+ame|\w+eme|\w+ime)$', primera):
        return None
    datos = {'dias': dias, 'dia_mes': dia_mes, 'hora': hh or '', 'hora_dicha': bool(dicha),
             'accion': accion, 'accion_n': acc_n, 'dicho': str(texto or '').strip()[:200]}
    if dias == [0, 1, 2, 3, 4] and _RE_HABILES.search(n):
        datos['habiles'] = True               # 16-11: "de lunes a viernes / días hábiles" = sin feriados de Chile
    m = _AVISO.match(acc_n)
    if m and _AVISO_ESTRICTO.match(acc_n):
        # el texto del aviso con tildes: lo que sigue a "recuérdame (que|de|a)"
        k = len(acc_n.split()) - len(m.group(1).split())
        datos['aviso'] = ' '.join(accion.split()[k:]).strip(' ,.') or accion
    elif _DELICADO.search(acc_n):
        datos['delicada'] = True              # un aviso solo se dice: lo delicado es HACERLO
    return ('crear', datos)


# ------------------------------------------------------------------ frases
def _hora_dicha(hh):
    try:
        h, mi = [int(x) for x in hh.split(':')]
    except Exception:
        return ''
    if h == 12 and mi == 0:
        return 'a mediodía'
    base = 'a la 1' if h in (1, 13) else 'a las %d' % h
    return base + ('' if mi == 0 else (' y media' if mi == 30 else ':%02d' % mi))


def cuando(t):
    """'cada lunes a las 9' / 'todos los días a las 18' / 'el día 5 de cada mes a las 10'."""
    dias, dm = t.get('dias'), t.get('dia_mes')
    if dm:
        r = 'el día %d de cada mes' % dm
    elif dias == list(range(7)):
        r = 'todos los días'
    elif dias == [0, 1, 2, 3, 4]:
        r = 'los días hábiles' if t.get('habiles') else 'de lunes a viernes'
    elif dias == [5, 6]:
        r = 'los fines de semana'
    elif dias and len(dias) == 1:
        r = 'cada ' + DIAS_TILDE[dias[0]]
    elif dias:
        nom = [DIAS_TILDE[d] for d in dias]
        r = 'los ' + ', '.join(nom[:-1]) + ' y ' + nom[-1]
    else:
        r = '?'
    return '%s %s' % (r, _hora_dicha(t.get('hora') or HORA_DEF))


def que_hace(t):
    if t.get('tipo') == 'aviso':
        return 'recordarte ' + _minus(t.get('aviso') or t.get('accion') or '')
    return '"%s"' % (t.get('accion') or '')


def _minus(s):
    s = (s or '').strip()
    return s[:1].lower() + s[1:] if s else s


def frase_lista(tareas):
    if not tareas:
        return ('No tienes tareas automáticas. Por ejemplo: "Claude, cada lunes a las 9 dime mis encargos de la '
                'semana".')
    partes = []
    for t in tareas[:8]:
        partes.append('%s, %s%s' % (cuando(t), que_hace(t), ' (pausada)' if not t.get('activa', True) else ''))
    n = len(tareas)
    r = 'Tienes %d tarea%s automática%s: %s.' % (n, '' if n == 1 else 's', '' if n == 1 else 's', '; '.join(partes))
    if n > 8:
        r += ' Y %d más.' % (n - 8)
    return r


def frase_creada(t):
    extra = ''
    if not t.get('hora_dicha'):
        extra = ' Como no me dijiste la hora, puse %s; si quieres otra, bórrala y dímela con hora.' % \
            _hora_dicha(t['hora'])
    if t.get('tipo') == 'aviso':
        return 'Listo: %s te voy a recordar %s.%s' % (cuando(t), _minus(t.get('aviso') or t['accion']), extra)
    gasto = ' Cada vez gastará tokens de Claude.' if t.get('tipo') == 'claude' else ''
    return 'Listo: %s haré esto: %s.%s%s Para verlas: "¿qué tareas automáticas tengo?".' % (
        cuando(t), t['accion'], gasto, extra)


# ------------------------------------------------------------------ archivo
def cargar(ruta=None):
    try:
        with open(ruta or ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get('tareas'), list) else {'tareas': []}
    except Exception:
        return {'tareas': []}


def guardar(d, ruta=None):
    ruta = ruta or ARCHIVO
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        import archivo_seguro           # 26-11: guardado seguro
        archivo_seguro.escribir_json(ruta, d, ensure_ascii=False, indent=1)
        return True
    except Exception:
        return False


def nueva(datos, tipo, ahora=None):
    ahora = ahora or dt.datetime.now()
    t = {'id': ahora.strftime('%Y%m%d%H%M%S%f')[:17], 'tipo': tipo, 'accion': datos['accion'],
         'dias': datos.get('dias'), 'dia_mes': datos.get('dia_mes'), 'hora': datos.get('hora') or HORA_DEF,
         'hora_dicha': bool(datos.get('hora_dicha')), 'dicho': datos.get('dicho', ''), 'activa': True,
         'creada': ahora.isoformat(timespec='seconds'),
         # la de hoy (si ya pasó) no corre: se marca como hecha
         'ultima': ahora.isoformat(timespec='seconds')}
    if tipo == 'aviso':
        t['aviso'] = datos.get('aviso') or datos['accion']
    if datos.get('habiles'):
        t['habiles'] = True
    return t


def buscar(tareas, ref, estricto=False):
    """Las tareas que calzan con "del lunes", "de las 9", "de los precios", "última"."""
    ref = normalizar(ref)
    ref = re.sub(r'^(?:la|el|los|las|de|del|que|tarea|automatica)\s+', '', ref).strip()
    if not ref:
        return []
    if _RE_ULTIMA.match(ref):
        return tareas[-1:] if tareas else []
    dias = _dias_de(ref)
    if dias:
        return [t for t in tareas if t.get('dias') and set(dias) <= set(t['dias']) and len(t['dias']) < 7]
    if re.search(r'\btodos los dias\b|\bdiaria\b', ref):
        return [t for t in tareas if t.get('dias') == list(range(7))]
    mh = _RE_REF_HORA.match(ref)
    hh, _, dicha = hora('a las ' + mh.group(1) + mh.group(2)) if mh else (None, [], False)
    if dicha and hh:
        h = int(hh[:2])
        return [t for t in tareas if t.get('hora') in (hh, '%02d:%s' % ((h + 12) % 24, hh[3:]),
                                                       '%02d:%s' % ((h - 12) % 24, hh[3:]))]
    palabras = [w for w in ref.split() if len(w) >= 4]
    if not palabras:
        return []
    out = []
    for t in tareas:
        txt = normalizar((t.get('accion') or '') + ' ' + (t.get('aviso') or ''))
        if all(any(w[:5] in x for x in txt.split()) for w in palabras):
            out.append(t)
    if out or estricto:
        return out
    try:
        from rapidfuzz import fuzz
        return [t for t in tareas if fuzz.partial_ratio(ref, normalizar(t.get('accion') or '')) >= 75]
    except Exception:
        return []


def _hm(s):
    try:
        h, m = [int(x) for x in (s or HORA_DEF).split(':')]
        return h, m
    except Exception:
        return 10, 0


def es_feriado(d, feriados=()):
    """16-11: feriados de Chile (dia_a_dia._FIJOS/_MOVILES) + config "feriados_extra"/"horas_feriados"."""
    try:
        import dia_a_dia
        return dia_a_dia.es_feriado(d, feriados)
    except Exception:
        return d.isoformat() in set(feriados or ())


def ultimo_turno(t, ahora, feriados=()):
    """El último momento programado <= ahora (datetime) o None (busca hasta 40 días atrás).
 16-11: t['habiles'] = se salta los feriados (el turno de un feriado no existe)."""
    h, m = _hm(t.get('hora'))
    for k in range(0, 40):
        d = (ahora - dt.timedelta(days=k)).date()
        cand = dt.datetime.combine(d, dt.time(h, m))
        if cand > ahora:
            continue
        if t.get('habiles') and es_feriado(d, feriados):
            continue
        if t.get('dia_mes'):
            if d.day == t['dia_mes']:
                return cand
        elif t.get('dias') and d.weekday() in t['dias']:
            return cand
    return None


def toca(t, ahora, feriados=()):
    """(turno, edad_s) si hay un turno sin hacer; None si no."""
    if not t.get('activa', True):
        return None
    turno = ultimo_turno(t, ahora, feriados)
    if turno is None:
        return None
    try:
        ult = dt.datetime.fromisoformat(t.get('ultima') or '2000-01-01T00:00:00')
    except Exception:
        ult = dt.datetime(2000, 1, 1)
    if turno <= ult:
        return None
    return turno, (ahora - turno).total_seconds()


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
def _ruta(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return os.path.join(getattr(fd.J, 'BASE', BASE), 'tmp', 'prueba_automatizaciones', 'automatizaciones.json')
    return ARCHIVO


def _lista(fd):
    return cargar(_ruta(fd))['tareas']


def es_local(fd, accion):
    """¿La acción la hace Claudia local (sin Claude)? Usa los mismos intérpretes puros que las órdenes compuestas."""
    f = getattr(fd, 'automatizaciones_es_local', None)          # pruebas
    if f is not None:
        return bool(f(accion))
    try:
        n = fd.J.normalizar(accion)
        el = getattr(fd.j, '_es_orden_local', None)
        if el is not None and el(n):
            return True
        return bool(fd.reconoce(accion))
    except Exception:
        return False


def reconoce(fd, t):
    try:
        return bool(entender(t, _lista(fd)))
    except Exception:
        return False


def voz(fd, t):
    try:
        lista = _lista(fd)
    except Exception:
        lista = []
    r = entender(t, lista)
    if not r:
        return False
    accion, dato = r
    fd.log('Tareas automáticas: %s' % accion, 'g')
    if not fd.cfg('automatizaciones', True):
        fd.decir(TXT_APAGADO)
        return True
    ruta = _ruta(fd)
    d = cargar(ruta)
    if accion == 'listar':
        fd.decir(frase_lista(d['tareas']), recordar=False)
        return True
    if accion.endswith('_todas'):
        if not d['tareas']:
            fd.decir('No tienes tareas automáticas.')
            return True
        if accion == 'borrar_todas':
            fd.j.pc_pendiente = ('automatizaciones', 'borrar_todas', time.time())
            fd.decir('¿Borro tus %d tareas automáticas?' % len(d['tareas']))
            return True
        on = accion == 'reanudar_todas'
        for x in d['tareas']:
            x['activa'] = on
            if on:
                x['ultima'] = dt.datetime.now().isoformat(timespec='seconds')   # no recupera las que se saltó
        guardar(d, ruta)
        fd.decir('Listo, %s tus tareas automáticas.' % ('reanudé' if on else 'pausé'))
        return True
    if accion in ('borrar', 'pausar', 'reanudar'):
        cands = buscar(d['tareas'], dato) if dato else list(d['tareas'])
        if not cands:
            fd.decir('No encontré esa tarea automática. ' + frase_lista(d['tareas']), recordar=False)
            return True
        if len(cands) > 1:
            fd.decir('Tengo %d que calzan: %s. Dime cuál, por ejemplo "%s la tarea de %s".' % (
                len(cands), '; '.join('%s, %s' % (cuando(x), que_hace(x)) for x in cands[:4]),
                {'borrar': 'borra', 'pausar': 'pausa', 'reanudar': 'reanuda'}[accion],
                (cands[0].get('accion') or '').split()[-1] if cands[0].get('accion') else 'X'), recordar=False)
            return True
        x = cands[0]
        if accion == 'borrar':
            d['tareas'] = [y for y in d['tareas'] if y.get('id') != x.get('id')]
            txt = 'Listo, borré la tarea automática: %s, %s.' % (cuando(x), que_hace(x))
        else:
            for y in d['tareas']:
                if y.get('id') == x.get('id'):
                    y['activa'] = accion == 'reanudar'
                    if y['activa']:
                        y['ultima'] = dt.datetime.now().isoformat(timespec='seconds')
            txt = 'Listo, %s la tarea automática: %s, %s.' % ('reanudé' if accion == 'reanudar' else 'pausé',
                                                              cuando(x), que_hace(x))
        guardar(d, ruta)
        fd.log('Tareas automáticas: %s %s' % (accion, x.get('accion')), 'g')
        fd.decir(txt, recordar=False)
        return True
    # crear
    if dato.get('delicada'):
        fd.log('Tareas automáticas: no programo algo delicado ("%s")' % dato['accion'][:80], 'a')
        fd.decir(TXT_DELICADA)
        return True
    if len(d['tareas']) >= int(fd.cfg('automatizaciones_max', MAX_TAREAS) or MAX_TAREAS):
        fd.decir('Ya tienes muchas tareas automáticas. Borra alguna primero.')
        return True
    if not dato.get('hora'):
        dato['hora'] = str(fd.cfg('automatizaciones_hora', HORA_DEF) or HORA_DEF)
    if dato.get('aviso'):
        tipo = 'aviso'
    elif es_local(fd, dato['accion']):
        tipo = 'orden'
    else:
        fd.j.pc_pendiente = ('automatizaciones', 'claude', time.time(), dato)
        fd.decir('Eso no lo sé hacer sola: cada vez se lo pediría a Claude y gastaría tokens. ¿La programo igual?')
        return True
    return _crear(fd, d, ruta, dato, tipo)


def _crear(fd, d, ruta, dato, tipo):
    t = nueva(dato, tipo)
    d['tareas'].append(t)
    if not guardar(d, ruta):
        fd.decir('No pude guardar la tarea automática.')
        return True
    fd.log('Tareas automáticas: nueva (%s) %s -> %s' % (tipo, cuando(t), t['accion'][:80]), 'g')
    fd.decir(frase_creada(t), recordar=False)
    return True


def responder(fd, texto):
    pend = getattr(fd.j, 'pc_pendiente', None)
    if not isinstance(pend, tuple) or len(pend) < 3 or pend[0] != 'automatizaciones':
        return False
    if time.time() - pend[2] > VENTANA_RESP_S:
        fd.j.pc_pendiente = None
        return False
    n = fd.J.normalizar(texto)
    si_no = fd.J.si_no
    es_si = si_no.si(n, r'si|sip|dale|hazlo|programala|borralas|claro|obvio|de una|bueno|ya po|confirmo',
                     corto=r'ya|ok|okey|bueno', max_palabras=5)
    es_no = not es_si and si_no.no(n, r'no|nop|mejor no|dejalo|cancela|nada|olvidalo', max_palabras=5)
    fd.j.pc_pendiente = None
    if not es_si and not es_no:
        return False
    if not es_si:
        fd.decir('Ok, no hago nada.')
        return True
    ruta = _ruta(fd)
    d = cargar(ruta)
    if pend[1] == 'borrar_todas':
        n_b = len(d['tareas'])
        d['tareas'] = []
        guardar(d, ruta)
        fd.log('Tareas automáticas: borré todas (%d)' % n_b, 'g')
        fd.decir('Listo, borré tus tareas automáticas.')
        return True
    if pend[1] == 'claude' and len(pend) > 3 and isinstance(pend[3], dict):
        return _crear(fd, d, ruta, pend[3], 'claude')
    return False


# ------------------------------------------------------------------ ejecutar
def _motivo_ocupado(fd):
    try:
        if fd._en_juego():
            return 'estabas jugando'
        if fd._transmitiendo():
            return 'estabas transmitiendo'
    except Exception:
        return 'estabas ocupado'
    try:
        if fd.j._en_reunion():
            return 'estabas en una reunión'
    except Exception:
        pass
    return ''


def _claude_ocupada(fd):
    try:
        if getattr(fd.j, 'pc_pendiente', None) is not None:
            return True
        return bool(fd.j._ocupado_para_cuidados())
    except Exception:
        return False


def texto_aviso(t):
    """Lo que se dice: t['frase'] tal cual (16-11, p. ej. "Son las 5: acuérdate de sacar la basura.")
 o "Te recuerdo: X."."""
    fr = (t.get('frase') or '').strip()
    if fr:
        return fr
    return 'Te recuerdo: %s.' % (t.get('aviso') or t.get('accion') or '').rstrip('.')


def celular(fd, t):
    """El aviso al celular como IMPORTANTE (suena), aunque estés en el PC."""
    txt = texto_aviso(t)
    try:
        try:
            fd._aviso_celular(txt, importante=True)     # 14-11: recordatorio pedido = el celular suena
        except TypeError:                               # funciones de mentira de las pruebas
            fd._aviso_celular(txt)
    except Exception:
        pass


def ejecutar(fd, t, con_celular=True):
    """Hace la tarea: aviso = Claude lo dice; orden/claude = como si el usuario lo escribiera (mismo camino, filtros y
 guardia de siempre). con_celular=False: el aviso ya se mandó al celular a la hora (tick)."""
    f = getattr(fd, 'automatizaciones_ejecutar', None)          # pruebas
    if f is not None:
        return f(t)
    if t.get('tipo') == 'aviso':
        fd.decir(texto_aviso(t), recordar=False)
        if con_celular:
            celular(fd, t)
        return True
    if getattr(fd.J, 'EN_PRUEBA', False):
        fd.log('Tareas automáticas: (prueba) haría "%s"' % t.get('accion'), 'g')
        return True
    if t.get('tipo') == 'orden' and not es_local(fd, t.get('accion') or ''):
        fd.log('Tareas automáticas: "%s" ya no es una orden local; no la mando a Claude sin tu sí' % t.get('accion'), 'a')
        fd.decir('Tenía que hacer "%s", pero ya no sé hacerlo sola. Bórrala o dímela de nuevo.' % t.get('accion'))
        return False
    clase = getattr(fd.J, 'TextoEscrito', str)
    try:
        Auto = type('TextoAutomatico', (clase,), {})
        fd.j.escritos.put(Auto(t.get('accion') or ''))
    except Exception as e:
        fd.log('Tareas automáticas: no pude mandarla (%s)' % str(e)[:100], 'a')
        return False
    return True


def tick(fd, ahora):
    if not fd.cfg('automatizaciones', True):
        return
    if ahora < getattr(fd, '_prox_auto', 0.0):
        return
    fd._prox_auto = ahora + CADA_S
    if getattr(fd.J, 'EN_PRUEBA', False) and not getattr(fd, 'auto_en_prueba', False):
        return
    avisos = getattr(fd, '_auto_avisos', None)
    if avisos is None:
        avisos = fd._auto_avisos = []
    ruta = _ruta(fd)
    d = cargar(ruta)
    if not d['tareas'] and not avisos:
        return
    ahora_dt = dt.datetime.fromtimestamp(ahora)
    feriados = list(fd.cfg('feriados_extra', []) or []) + list(fd.cfg('horas_feriados', []) or [])
    cambio = False
    for t in d['tareas']:
        r = toca(t, ahora_dt, feriados)
        if not r:
            continue
        turno, edad = r
        primera_vista = t.get('_visto') != turno.isoformat()
        if edad > VENTANA_S:
            motivo = t.get('_motivo') or ''
            cel = t.get('_cel') == turno.isoformat()
            t['ultima'] = turno.isoformat(timespec='seconds')
            t.pop('_motivo', None)
            t.pop('_visto', None)
            t.pop('_cel', None)
            cambio = True
            if motivo:
                avisos.append('Me salté tu tarea automática de %s (%s) porque %s.%s' % (
                    _hora_dicha(t.get('hora')), que_hace(t), motivo,
                    ' Te llegó al celular.' if cel else ''))
                fd.log('Tareas automáticas: saltada "%s" (%s)' % (t.get('accion'), motivo), 'a')
            else:
                fd.log('Tareas automáticas: "%s" quedó sin hacer (Claudia apagado u ocupado)' % t.get('accion'), 'g')
            continue
        t['_visto'] = turno.isoformat()
        if t.get('tipo') == 'aviso' and t.get('_cel') != turno.isoformat():
            # 16-11: el recordatorio llega al celular A LA HORA (importante, suena), aunque Claude espere por
            # juego / transmisión / reunión o esté hablando; la voz va después (o se salta) como siempre.
            t['_cel'] = turno.isoformat()
            cambio = True
            guardar(d, ruta)              # antes de mandar: si algo se cae, no se repite
            fd.log('Tareas automáticas: al celular "%s"' % (t.get('aviso') or t.get('accion')), 'g')
            celular(fd, t)
        motivo = _motivo_ocupado(fd)
        if motivo:
            if t.get('_motivo') != motivo:
                fd.log('Tareas automáticas: "%s" espera (%s, hasta 30 min)' % (t.get('accion'), motivo), 'g')
                t['_motivo'] = motivo
                cambio = True
            continue
        if _claude_ocupada(fd):
            if primera_vista:
                cambio = True
            continue                      # Claude habla o espera una respuesta: al rato
        cel = t.get('_cel') == turno.isoformat()
        t['ultima'] = turno.isoformat(timespec='seconds')
        t.pop('_motivo', None)
        t.pop('_visto', None)
        t.pop('_cel', None)
        cambio = True
        fd.log('Tareas automáticas: ahora "%s" (%s)' % (t.get('accion'), t.get('tipo')), 'g')
        guardar(d, ruta)                  # antes de ejecutar: si algo se cae, no se repite
        try:
            ejecutar(fd, t, con_celular=not cel)
        except Exception as e:
            fd.log('Tareas automáticas: %s' % str(e)[:120], 'a')
        return                            # una por vuelta (la siguiente espera a que termine)
    if cambio:
        guardar(d, ruta)
    if avisos and not _motivo_ocupado(fd) and not _claude_ocupada(fd):
        try:
            libre = fd._libre()
        except Exception:
            libre = True
        if libre:
            fd.decir(' '.join(avisos[:3]), recordar=False)
            del avisos[:]
