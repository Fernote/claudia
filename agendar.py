"""agendar.py (29-10): crear, borrar y mover eventos de Google Calendar por voz.

 "Claude, agéndame el dentista el martes a las 5" -> "¿Agendo 'Dentista' el martes 3 de noviembre de 17:00 a 18:00?"
 "pon una reunión mañana a las 10 de una hora" -> crear (siempre pregunta antes, si_no)
 "anota en mi calendario el cumpleaños de Ana el 3 de marzo todo el día"
 "borra el evento del dentista" / "mueve la reunión con Juan para el jueves a las 4"
 -> SOLO eventos creados por Claude (extendedProperties.private.creado_por = "claude"); los demás nunca se tocan.

Permiso aparte de la lectura: token_google_escritura.json (scope calendar.events), que se crea con
"Claude, conecta mi calendario para agendar" (sin_consola.conectar_calendario(escritura=True) -> calendario.py
--autorizar --escritura). Además config "calendario_escribir" (false por defecto; queda en true al autorizar).
La lectura de siempre (token_google.json, solo lectura) no cambia.

Desde el celular: agendar y mover sí (con la misma pregunta); borrar no ("Eso hazlo desde el PC").
Claude (claude -p) no puede usar esto: guardia.py prohíbe agendar.py, calendario_escribir y los tokens.
Sin red ni Google en las pruebas: Cliente(servicio=<de mentira>) (pruebas\\prueba_agendar.py).
"""
import datetime as dt
import os
import re
import threading
import time
import unicodedata
from zoneinfo import ZoneInfo

import secretos                     # 25-11: token de escritura cifrado con DPAPI

BASE = os.path.dirname(os.path.abspath(__file__))
ZONA = ZoneInfo('America/Santiago')
CRED_GOOGLE = os.path.join(BASE, 'credenciales_google.json')
TOKEN_ESCRITURA = os.path.join(BASE, 'token_google_escritura.json')
SCOPES_ESCRITURA = ['https://www.googleapis.com/auth/calendar.events']
MARCA_CLAVE, MARCA_VALOR = 'creado_por', 'claude'
HORA_FIN_MADRUGADA = 5          # igual que calendario.py: de madrugada, "mañana" es el día que empieza al despertar
DURACION_DEFECTO_MIN = 60
PLAZO_RESPUESTA_S = 60

DIAS = ['lunes', 'martes', 'miercoles', 'jueves', 'viernes', 'sabado', 'domingo']
DIAS_TILDE = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = {'enero': 1, 'febrero': 2, 'marzo': 3, 'abril': 4, 'mayo': 5, 'junio': 6, 'julio': 7, 'agosto': 8,
         'septiembre': 9, 'setiembre': 9, 'octubre': 10, 'noviembre': 11, 'diciembre': 12}
MESES_NOMBRE = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
                'noviembre', 'diciembre']
NUMEROS = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
           'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15,
           'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'treinta': 30,
           'cuarenta': 40, 'cincuenta': 50, 'noventa': 90, 'primero': 1}
_NUM = r'(?:\d{1,2}|' + '|'.join(sorted(NUMEROS, key=len, reverse=True)) + r')'


# ------------------------------------------------------------------ texto
def normalizar_palabra(p):
    p = unicodedata.normalize('NFD', str(p or '').lower())
    p = ''.join(c for c in p if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9:/]+', '', p)


def _palabras(texto):
    """[(original, normalizada)] sin las palabras que quedan vacías ("¿", "-")."""
    out = []
    for w in str(texto or '').replace(',', ' ').replace(';', ' ').split():
        n = normalizar_palabra(w)
        if n:
            out.append((w, n))
    return out


def normalizar(texto):
    return ' '.join(n for _, n in _palabras(texto))


def _num(x):
    x = (x or '').strip()
    if x.isdigit():
        return int(x)
    return NUMEROS.get(x)


# ------------------------------------------------------------------ fechas y horas
def ahora_chile():
    return dt.datetime.now(ZONA)


def _hoy(ahora):
    return ahora.date()


def _madrugada(ahora):
    return ahora.hour < HORA_FIN_MADRUGADA


_PRE = r'(?:(?:oye|claude|claudio|claudia|claude|por favor|porfa|ya|ahora)\s+)*'
_PARTE_DIA = r'(?:de|en|por) la (manana|tarde|noche|madrugada)'
_RE_PASADO = re.compile(r'\bpasado manana\b')
_RE_MANANA = re.compile(r'(?<!de la )(?<!en la )(?<!por la )\bmanana\b')
_RE_HOY = re.compile(r'\b(?:hoy|esta (?=tarde|noche|manana)(?:tarde|noche|manana))\b')
_RE_DIA_SEM = re.compile(r'\b(?:(?:para )?(?:el|este|esta)\s+)?(?:proximo\s+|otro\s+)?(' + '|'.join(DIAS) + r')'
                         r'(?:\s+(?:de\s+la\s+)?(proxima semana|semana que viene|que viene|siguiente))?\b')
_RE_FECHA_MES = re.compile(r'\b(?:(?:para )?el\s+)?(?:(?:' + '|'.join(DIAS) + r')\s+)?(\d{1,2}|primero)\s+de\s+(' +
                           '|'.join(MESES) + r')(?:\s+(?:de|del)\s+(\d{4}))?\b')
_RE_FECHA_BARRA = re.compile(r'\b(?:(?:para )?el\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b')
_RE_EL_N = re.compile(r'\b(?:para )?el\s+(\d{1,2}|primero)\b(?!\s*(?:de\s+(?:la|una)|horas?|minutos?|:|/))')
_RE_EN_DIAS = re.compile(r'\b(?:en|dentro de)\s+(' + _NUM + r')\s+dias\b')

_HH = r'(\d{1,2}(?::\d\d)?|' + '|'.join(sorted(NUMEROS, key=len, reverse=True)) + r')'
_MIN = r'(?:\s+y\s+(media|cuarto|\d{1,2}|quince|veinte|treinta|cuarenta y cinco|cuarenta|diez|cinco))?'
_SUF = r'(?:\s+(?:horas?|hrs|hr|en punto))?(?:\s+' + _PARTE_DIA + r'|\s+([ap])\s?m\b|\s+(am|pm)\b)?'
_RE_RANGO = re.compile(r'\b(?:de|desde)\s+(?:las?\s+)?' + _HH + _MIN + r'\s+(?:a|hasta)\s+(?:las?\s+)?' + _HH + _MIN +
                       _SUF)
_RE_HORA = re.compile(r'\b(?:a|para|tipo|como a|desde)\s+las?\s+' + _HH + _MIN + _SUF)
_RE_MEDIODIA = re.compile(r'\b(?:al|a|para el|a eso del)\s+medio\s?dia\b')
_RE_MEDIANOCHE = re.compile(r'\b(?:a|a la|para la)\s+media\s?noche\b')
_RE_TODO_DIA = re.compile(r'\b(?:todo el dia|el dia completo|dia completo|todo el santo dia)\b')
_RE_DURACION = re.compile(r'\b(?:de|por|durante|que dure|con duracion de)\s+(?:(una|un|' + _NUM + r')\s+)?'
                          r'(hora|horas|hrs|minutos|minuto|min|media hora)(?:\s+y\s+media)?\b|'
                          r'\b(?:de|por|durante)\s+(hora y media|media hora)\b')
_RE_FRANJA = re.compile(r'\b(?:en|por|de) la (manana|tarde|noche)\b')

PISTA_PM = re.compile(r'\b(cena|comida|once|carrete|fiesta|after|pichanga|partido|noche)\b')
PISTA_AM = re.compile(r'\b(desayuno|temprano|madrugada)\b')


def _hora_de(h_txt, min_txt, parte, ap, ampm):
    """(hora, minuto, periodo) desde los grupos de la regex. periodo: 'am' | 'pm' | None."""
    h_txt = h_txt or ''
    mi = 0
    if ':' in h_txt:
        a, b = h_txt.split(':', 1)
        h, mi = int(a), int(b)
    else:
        h = _num(h_txt)
    if h is None:
        return None
    if min_txt:
        mi = {'media': 30, 'cuarto': 15, 'cuarenta y cinco': 45}.get(min_txt)
        if mi is None:
            mi = _num(min_txt) or 0
    per = None
    if parte in ('manana', 'madrugada') or ap == 'a' or ampm == 'am':
        per = 'am'
    elif parte in ('tarde', 'noche') or ap == 'p' or ampm == 'pm':
        per = 'pm'
    if h > 23 or mi > 59:
        return None
    return h, mi, per


def decidir_hora(h, mi, per, pista=None):
    """(hora 0-23, minuto, ambigua). "a las 5" = 17:00 (hora de oficina razonable); 8-11 = mañana; 7 sin pista =
 ambigua (se pregunta). pista: 'am' | 'pm' | None (palabras como "cena", "desayuno" o "en la tarde")."""
    if per == 'am':
        return (0 if h == 12 else h), mi, False
    if per == 'pm':
        return (h + 12 if h < 12 else h), mi, False
    if h >= 13 or h == 0:
        return h, mi, False
    if h == 12:
        return 12, mi, False
    if pista == 'pm':
        return h + 12, mi, False
    if pista == 'am':
        return h, mi, False
    if 1 <= h <= 6:
        return h + 12, mi, False
    if 8 <= h <= 11:
        return h, mi, False
    return h, mi, True                      # las 7: ¿mañana o tarde?


def _duracion_min(m):
    if m is None:
        return None
    g = m.groups()
    if g[2]:
        return 90 if g[2] == 'hora y media' else 30
    cant, unidad = g[0], g[1]
    if unidad == 'media hora':
        return 30
    c = _num(cant) if cant else 1
    if c is None:
        return None
    y_media = m.group(0).endswith('y media')
    if unidad.startswith('h'):
        return int(c * 60 + (30 if y_media else 0))
    return int(c)


class Fecha:
    """Lo que dijo de fecha/hora: fecha (date o None), hora (h, m) o None, fin (h, m) o None, duracion_min,
 todo_el_dia, ambigua (la hora puede ser AM o PM), hora_cruda (para preguntar), quitar (spans de texto usados)."""

    def __init__(self):
        self.fecha = None
        self.dia_relativo = ''
        self.hora = None
        self.fin = None
        self.duracion_min = None
        self.todo_el_dia = False
        self.ambigua = False
        self.hora_cruda = None
        self.franja = None
        self.quitar = []

    def algo(self):
        return bool(self.fecha or self.hora or self.todo_el_dia or self.duracion_min)

    def __repr__(self):
        return 'Fecha(%s, hora=%s, fin=%s, dur=%s, todo=%s, ambigua=%s)' % (
            self.fecha, self.hora, self.fin, self.duracion_min, self.todo_el_dia, self.ambigua)


def _proxima_fecha(dia, mes, anio, hoy):
    try:
        f = dt.date(anio or hoy.year, mes, dia)
    except ValueError:
        return None
    if anio is None and f < hoy:
        try:
            f = dt.date(hoy.year + 1, mes, dia)
        except ValueError:
            return None
    return f


def leer_fecha(n, ahora=None, pista_texto=''):
    """Fecha y hora dichas en n (texto normalizado). ahora: datetime con zona (pruebas)."""
    ahora = ahora or ahora_chile()
    hoy = _hoy(ahora)
    mad = _madrugada(ahora)
    r = Fecha()

    def usar(m):
        r.quitar.append(m.span())

    m = _RE_TODO_DIA.search(n)
    if m:
        r.todo_el_dia = True
        usar(m)
    # --- día
    m = _RE_PASADO.search(n)
    if m:
        r.fecha, r.dia_relativo = hoy + dt.timedelta(days=1 if mad else 2), 'pasado mañana'
        usar(m)
    if r.fecha is None:
        m = _RE_FECHA_MES.search(n)
        if m:
            d = 1 if m.group(1) == 'primero' else int(m.group(1))
            r.fecha = _proxima_fecha(d, MESES[m.group(2)], int(m.group(3)) if m.group(3) else None, hoy)
            usar(m)
    if r.fecha is None:
        m = _RE_FECHA_BARRA.search(n)
        if m:
            a = int(m.group(3)) if m.group(3) else None
            if a is not None and a < 100:
                a += 2000
            r.fecha = _proxima_fecha(int(m.group(1)), int(m.group(2)), a, hoy) if 1 <= int(m.group(2)) <= 12 else None
            usar(m)
    if r.fecha is None:
        m = _RE_DIA_SEM.search(n)
        if m:
            obj = DIAS.index(m.group(1))
            delta = (obj - hoy.weekday()) % 7
            if delta == 0:
                delta = 7                       # "el martes" dicho un martes = el de la otra semana
            if m.group(2) in ('proxima semana', 'semana que viene'):
                lunes_prox = hoy + dt.timedelta(days=7 - hoy.weekday())
                r.fecha = lunes_prox + dt.timedelta(days=obj)
            else:
                r.fecha = hoy + dt.timedelta(days=delta)
            usar(m)
    if r.fecha is None:
        m = _RE_MANANA.search(n)
        if m:
            r.fecha, r.dia_relativo = hoy + dt.timedelta(days=0 if mad else 1), 'mañana'
            usar(m)
    if r.fecha is None:
        m = _RE_HOY.search(n)
        if m:
            r.fecha, r.dia_relativo = hoy, 'hoy'
            if m.group(0).startswith('esta '):
                r.franja = m.group(0).split()[-1]
            usar(m)
    if r.fecha is None:
        m = _RE_EN_DIAS.search(n)
        if m and _num(m.group(1)):
            r.fecha = hoy + dt.timedelta(days=_num(m.group(1)))
            usar(m)
    if r.fecha is None:
        m = _RE_EL_N.search(n)
        if m:
            d = 1 if m.group(1) == 'primero' else int(m.group(1))
            if 1 <= d <= 31:
                f = None
                for k in range(0, 3):
                    mes = (hoy.month - 1 + k) % 12 + 1
                    anio = hoy.year + (hoy.month - 1 + k) // 12
                    try:
                        c = dt.date(anio, mes, d)
                    except ValueError:
                        continue
                    if c >= hoy:
                        f = c
                        break
                if f:
                    r.fecha = f
                    usar(m)
    # --- franja ("en la tarde") como pista de AM/PM
    m = _RE_FRANJA.search(n)
    if m and r.franja is None:
        r.franja = m.group(1)
    pista = None
    if r.franja in ('tarde', 'noche'):
        pista = 'pm'
    elif r.franja == 'manana':
        pista = 'am'
    elif PISTA_PM.search(pista_texto or n):
        pista = 'pm'
    elif PISTA_AM.search(pista_texto or n):
        pista = 'am'
    # --- hora
    m = _RE_RANGO.search(n)
    if m:
        a = _hora_de(m.group(1), m.group(2), None, None, None)
        b = _hora_de(m.group(3), m.group(4), m.group(5), m.group(6), m.group(7))
        if a and b:
            per = b[2]
            ha, ma, amb_a = decidir_hora(a[0], a[1], per, pista)
            hb, mb, amb_b = decidir_hora(b[0], b[1], per, pista)
            if hb * 60 + mb <= ha * 60 + ma and hb < 12:          # "de 11 a 1" = 11:00 a 13:00
                hb += 12
            r.hora, r.fin = (ha, ma), (hb, mb)
            r.ambigua = amb_a
            r.hora_cruda = (a[0], a[1])
            usar(m)
    if r.hora is None:
        m = _RE_HORA.search(n)
        if m:
            a = _hora_de(m.group(1), m.group(2), m.group(3), m.group(4), m.group(5))
            if a:
                h, mi, amb = decidir_hora(a[0], a[1], a[2], pista)
                r.hora, r.ambigua, r.hora_cruda = (h, mi), amb, (a[0], a[1])
                usar(m)
    if r.hora is None:
        m = _RE_MEDIODIA.search(n)
        if m:
            r.hora = (12, 0)
            usar(m)
    if r.hora is None:
        m = _RE_MEDIANOCHE.search(n)
        if m:
            r.hora = (0, 0)
            usar(m)
    m = _RE_DURACION.search(n)
    if m:
        d = _duracion_min(m)
        if d and 5 <= d <= 24 * 60:
            r.duracion_min = d
            usar(m)
    m = _RE_FRANJA.search(n)
    if m and r.hora is not None:
        usar(m)
    return r


def armar(f, ahora=None):
    """Fecha -> (inicio, fin, todo_el_dia) con zona, o None si falta algo. inicio/fin son date si es todo el día."""
    ahora = ahora or ahora_chile()
    if f.todo_el_dia:
        dia = f.fecha or _hoy(ahora)
        return dia, dia + dt.timedelta(days=1), True
    if f.hora is None:
        return None
    dia = f.fecha
    if dia is None:                                      # solo la hora: hoy si aún no pasa, si no mañana
        dia = _hoy(ahora)
        if dt.datetime.combine(dia, dt.time(*f.hora), ZONA) <= ahora:
            dia += dt.timedelta(days=1)
    ini = dt.datetime.combine(dia, dt.time(*f.hora), ZONA)
    if f.fin is not None:
        fin = dt.datetime.combine(dia, dt.time(*f.fin), ZONA)
        if fin <= ini:
            fin += dt.timedelta(days=1)
    else:
        fin = ini + dt.timedelta(minutes=f.duracion_min or DURACION_DEFECTO_MIN)
    return ini, fin, False


# ------------------------------------------------------------------ hablar fechas
def fecha_hablada(d, ahora=None):
    ahora = ahora or ahora_chile()
    hoy = _hoy(ahora)
    base = '%s %d de %s' % (DIAS_TILDE[d.weekday()], d.day, MESES_NOMBRE[d.month - 1])
    if d.year != hoy.year:
        base += ' de %d' % d.year
    if d == hoy and not _madrugada(ahora):
        return 'hoy ' + base
    if d == hoy + dt.timedelta(days=1) and not _madrugada(ahora):
        return 'mañana ' + base
    return 'el ' + base


def cuando_hablado(ini, fin, todo, ahora=None):
    """"el martes 3 de noviembre de 17:00 a 18:00" / "el jueves 3 de marzo, todo el día"."""
    if todo:
        dias = (fin - ini).days
        if dias > 1:
            return '%s, todo el día (%d días)' % (fecha_hablada(ini, ahora), dias)
        return '%s, todo el día' % fecha_hablada(ini, ahora)
    t = '%s de %s a %s' % (fecha_hablada(ini.date(), ahora), ini.strftime('%H:%M'), fin.strftime('%H:%M'))
    if fin.date() != ini.date():
        t = '%s desde las %s hasta el %s a las %s' % (fecha_hablada(ini.date(), ahora), ini.strftime('%H:%M'),
                                                     fecha_hablada(fin.date(), ahora).replace('el ', '', 1),
                                                     fin.strftime('%H:%M'))
    return t


def inicio_hablado(ini, todo, ahora=None):
    if todo:
        return fecha_hablada(ini, ahora)
    return '%s a las %s' % (fecha_hablada(ini.date(), ahora), ini.strftime('%H:%M'))


# ------------------------------------------------------------------ entender
_VERBO_CREAR = (r'(?:agendame|agendamelo|agendamela|agendalo|agendala|agendar|agendes|agendemos|agenda|'
                r'ponme|pon|creame|crea|crear|agregame|agrega|agregar|anademe|anade|anotame|anota|anotar|'
                r'programame|programa|programar|mete|meteme|apuntame|apunta|registra|registrame|bloquea|bloqueame|'
                r'reservame|reserva)')
_EN_CAL = r'(?:en|a|al)\s+(?:mi|el|tu|la)?\s*(?:calendario|agenda|google calendar|calendar)'
_COSA = r'(?:reunion|reuniones|cita|evento|junta|llamada|videollamada|meet|hora (?:al|con|en|para) |turno|control)'
_RE_CREAR_AGENDA = re.compile(r'^' + _PRE + r'(?:agendame|agendamelo|agendamela|agendalo|agendala|agendar|agendes|'
                              r'agendemos|me agendas|puedes agendar(?:me)?|agenda(?!\s+(?:de|del)\b|\s*$))\b')
_RE_CREAR_CAL = re.compile(r'\b' + _VERBO_CREAR + r'\b.*\b' + _EN_CAL + r'\b|\b' + _EN_CAL + r'\b.*\b' +
                           _VERBO_CREAR + r'\b')
_RE_CREAR_COSA = re.compile(r'^' + _PRE + r'(?:ponme|pon|creame|crea|agregame|agrega|programame|programa|agendame|'
                            r'agenda|anotame|anota)\s+(?:una|un|otra|otro|la|el)\s+' + _COSA)
_RE_PREGUNTA = re.compile(r'^' + _PRE + r'(?:que|cual|cuales|cuando|cuantas?|cuantos?|tengo|hay|a que hora|como|'
                          r'donde|quien|sabes)\b')
_RE_BORRAR = re.compile(r'^' + _PRE + r'(?:borra(?:me)?|borrar|elimina(?:me)?|eliminar|cancela(?:me)?|cancelar|'
                        r'quita(?:me)?|quitar|saca(?:me)?|sacar|desagenda(?:me)?|anula)\b')
_RE_MOVER = re.compile(r'^' + _PRE + r'(?:mueve(?:me)?|mover|cambia(?:me)?|cambiar|pasa(?:me)?|corre(?:me)?|correr|'
                       r'posterga(?:me)?|postergar|adelanta(?:me)?|adelantar|atrasa(?:me)?|reprograma(?:me)?|'
                       r'reagenda(?:me)?|traslada)\b')
_RE_COSA_CAL = re.compile(r'\b(?:evento|eventos|reunion|cita|junta|llamada|calendario|agenda|agendado|agendada|'
                          r'agendaste|agende)\b')
_RE_DESACTIVAR = re.compile(r'\b(?:desactiva|apaga|quita|deshabilita)\b.{0,20}\b(?:agendar|el agendar|'
                            r'la escritura del calendario|permiso (?:de|para) agendar)\b|^' + _PRE +
                            r'(?:ya )?no (?:me )?agendes (?:mas|nada)\b')
_RE_ACTIVAR = re.compile(r'\b(?:activa|habilita|permite|prende|enciende)\b.{0,20}\b(?:agendar|el agendar|'
                         r'la escritura del calendario)\b|\b(?:puedes|podrias) agendar en mi calendario\b')

# palabras que se quitan del título además de fecha y hora
_RE_LIMPIAR_INICIO = re.compile(r'^' + _PRE + r'(?:' + _VERBO_CREAR + r'|me agendas|puedes agendar(?:me)?)'
                                r'(?:\s+(?:me|lo|la|nos|te))?\b')
_RE_LIMPIAR_EN_CAL = re.compile(r'\b' + _EN_CAL + r'\b')
_RELLENO_INI = {'un', 'una', 'el', 'la', 'los', 'las', 'mi', 'me', 'lo', 'que', 'para', 'por', 'de', 'del', 'a', 'al',
                'y', 'favor', 'porfa', 'evento', 'nuevo', 'nueva', 'en'}
_RELLENO_FIN = {'el', 'la', 'los', 'las', 'de', 'del', 'para', 'a', 'al', 'en', 'y', 'que', 'con', 'por', 'favor',
                'porfa', 'claude', 'porfavor', 'mi', 'calendario', 'agenda', 'nos', 'vemos', 'hoy'}


def _quitar_spans(palabras, spans):
    """Quita de [(orig, norm)] las palabras cuyos caracteres (en ' '.join(norm)) caen dentro de algún span."""
    out, pos = [], 0
    for o, nrm in palabras:
        ini, fin = pos, pos + len(nrm)
        pos = fin + 1
        if any(a <= ini and fin <= b for a, b in spans):
            continue
        out.append((o, nrm))
    return out


def _limpiar_titulo(palabras):
    while palabras and palabras[0][1] in _RELLENO_INI:
        palabras = palabras[1:]
    while palabras and palabras[-1][1] in _RELLENO_FIN:
        palabras = palabras[:-1]
    t = ' '.join(re.sub(r'^[¿¡"\'(«]+|[?!."\')»:]+$', '', o) for o, _ in palabras).strip()
    t = re.sub(r'\s+', ' ', t)
    if t:
        t = t[0].upper() + t[1:]
    return t[:120]


def titulo_de(texto, f=None, inicio_regex=_RE_LIMPIAR_INICIO):
    palabras = _palabras(texto)
    n = ' '.join(w for _, w in palabras)
    spans = list(f.quitar) if f is not None else []
    m = inicio_regex.search(n) if inicio_regex is not None else None
    if m:
        spans.append(m.span())
    for m in _RE_LIMPIAR_EN_CAL.finditer(n):
        spans.append(m.span())
    return _limpiar_titulo(_quitar_spans(palabras, spans))


def entender(texto, ahora=None):
    """None o (accion, datos). accion: crear | borrar | mover | activar | desactivar."""
    palabras = _palabras(texto)
    n = ' '.join(w for _, w in palabras)
    if not n or len(n.split()) > 30:
        return None
    if _RE_DESACTIVAR.search(n):
        return ('desactivar', None)
    if _RE_ACTIVAR.search(n):
        return ('activar', None)
    if _RE_PREGUNTA.search(n) and not _RE_CREAR_AGENDA.search(n):
        return None
    if re.search(r'\b(recuerdame|recordatorio|recordarme|alarma|temporizador|despiertame)\b', n) and \
            not re.search(_EN_CAL, n):
        return None                     # eso es de recordatorios/alarmas (pc.py, temporizador.py)
    # --- borrar
    if _RE_BORRAR.search(n) and _RE_COSA_CAL.search(n):
        f = leer_fecha(n, ahora)
        cons = _consulta(texto, f, _RE_BORRAR)
        return ('borrar', {'consulta': cons, 'fecha': f.fecha})
    # --- mover
    f = leer_fecha(n, ahora) if _RE_MOVER.search(n) else None
    if f is not None and (_RE_COSA_CAL.search(n) or (
            f.fecha is not None and not re.search(r'\b(pantalla|ventana|archivo|carpeta|cancion|video|musica|'
                                                  r'pestana|volumen|youtube|brave|discord|steam)\b', n))):
        if not (f.fecha or f.hora):
            return ('mover', {'consulta': _consulta(texto, f, _RE_MOVER), 'cambio': None})
        cons = _consulta(texto, f, _RE_MOVER, cortar_en_cambio=True)
        return ('mover', {'consulta': cons, 'cambio': f})
    # --- crear
    crear = _RE_CREAR_AGENDA.search(n) or _RE_CREAR_CAL.search(n)
    f = None
    if not crear and _RE_CREAR_COSA.search(n):
        f = leer_fecha(n, ahora)
        crear = f.fecha is not None or f.hora is not None or f.todo_el_dia
    if not crear:
        return None
    f = f or leer_fecha(n, ahora)
    titulo = titulo_de(texto, f)
    return ('crear', {'titulo': titulo, 'fecha': f})


def _consulta(texto, f, verbo, cortar_en_cambio=False):
    palabras = _palabras(texto)
    n = ' '.join(w for _, w in palabras)
    spans = list(f.quitar)
    m = verbo.search(n)
    if m:
        spans.append(m.span())
    for m in re.finditer(r'\b(?:del|de mi|de la|de el|en mi|en el|el|la|mi)\s+(?:calendario|agenda)\b|'
                         r'\b(?:para|al|a)\s*$', n):
        spans.append(m.span())
    if cortar_en_cambio and f.quitar:
        corte = min(a for a, _ in f.quitar)             # "mueve la reunión con Juan PARA el jueves..."
        m2 = re.search(r'\b(?:para|al|a)\s*$', n[:corte])
        spans.append((m2.start() if m2 else corte, len(n)))
    p = _quitar_spans(palabras, spans)
    p = [(o, w) for o, w in p if w not in ('evento', 'eventos', 'que', 'agende', 'agendaste', 'agendado', 'agendada',
                                           'cree', 'creaste', 'puse', 'pusiste')]
    t = _limpiar_titulo(p)
    return t


# ------------------------------------------------------------------ Google (permiso de escritura)
class Vencido(Exception):
    """El permiso para agendar venció o se revocó."""


class NoEsDeClaudia(Exception):
    """El evento no lo creó Claude: no se toca."""


def estado(cfg_escribir):
    """'listo' | 'apagado' (config) | 'sin_token' | 'sin_credenciales'."""
    if not secretos.existe(TOKEN_ESCRITURA):
        return 'sin_token' if secretos.existe(CRED_GOOGLE) else 'sin_credenciales'
    if not cfg_escribir:
        return 'apagado'
    return 'listo'


def es_de_claudia(ev):
    try:
        return (ev.get('extendedProperties') or {}).get('private', {}).get(MARCA_CLAVE) == MARCA_VALOR
    except Exception:
        return False


def _cuerpo_tiempo(v, todo):
    if todo:
        return {'date': v.isoformat()}
    return {'dateTime': v.isoformat(), 'timeZone': 'America/Santiago'}


def _desde_google(ev):
    """Evento de Google -> (inicio, fin, todo_el_dia) en hora de Chile."""
    s, e = ev.get('start', {}), ev.get('end', {})
    if 'date' in s and 'dateTime' not in s:
        ini = dt.date.fromisoformat(s['date'])
        return ini, dt.date.fromisoformat(e.get('date', s['date'])), True
    ini = dt.datetime.fromisoformat(s['dateTime'].replace('Z', '+00:00')).astimezone(ZONA)
    fin = dt.datetime.fromisoformat(e.get('dateTime', s['dateTime']).replace('Z', '+00:00')).astimezone(ZONA)
    return ini, fin, False


class Cliente:
    """Acceso a Google Calendar con el permiso de escritura. servicio = uno de mentira en las pruebas."""

    def __init__(self, servicio=None):
        self._srv = servicio
        self._t = 0.0
        self._lock = threading.Lock()

    def _servicio(self):
        if self._srv is not None and (self._t == 0.0 or time.time() - self._t < 1800):
            return self._srv
        with self._lock:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request
            from google.auth.exceptions import RefreshError
            if not secretos.existe(TOKEN_ESCRITURA):
                raise Vencido('sin token')
            try:
                creds = Credentials.from_authorized_user_info(secretos.leer_json(TOKEN_ESCRITURA), SCOPES_ESCRITURA)
            except Exception as e:
                raise Vencido('token ilegible: %s' % e)
            if not creds.valid:
                if not creds.refresh_token:
                    raise Vencido('sin refresh_token')
                try:
                    creds.refresh(Request())
                except RefreshError as e:
                    raise Vencido(str(e))
                secretos.escribir_texto(TOKEN_ESCRITURA, creds.to_json())
            import httplib2
            import google_auth_httplib2
            from googleapiclient.discovery import build
            http = google_auth_httplib2.AuthorizedHttp(creds, http=httplib2.Http(timeout=15))
            self._srv = build('calendar', 'v3', http=http, cache_discovery=False)
            self._t = time.time()
            return self._srv

    def crear(self, titulo, ini, fin, todo):
        cuerpo = {'summary': titulo,
                  'start': _cuerpo_tiempo(ini, todo), 'end': _cuerpo_tiempo(fin, todo),
                  'description': 'Agendado por Claude (Claudia) a pedido tuyo.',
                  'extendedProperties': {'private': {MARCA_CLAVE: MARCA_VALOR,
                                                     'creado_t': time.strftime('%Y-%m-%d %H:%M')}}}
        return self._servicio().events().insert(calendarId='primary', body=cuerpo).execute()

    def listar(self, desde, hasta, solo_claudia=True):
        k = dict(calendarId='primary', singleEvents=True, orderBy='startTime', timeMin=desde.isoformat(),
                 timeMax=hasta.isoformat(), maxResults=250)
        if solo_claudia:
            k['privateExtendedProperty'] = '%s=%s' % (MARCA_CLAVE, MARCA_VALOR)
        items = self._servicio().events().list(**k).execute().get('items', [])
        items = [e for e in items if e.get('status') != 'cancelled']
        if solo_claudia:
            items = [e for e in items if es_de_claudia(e)]      # doble revisión: nunca uno ajeno
        return items

    def _propio(self, evento_id):
        ev = self._servicio().events().get(calendarId='primary', eventId=evento_id).execute()
        if not es_de_claudia(ev):
            raise NoEsDeClaudia(ev.get('summary', ''))
        return ev

    def borrar(self, evento_id):
        self._propio(evento_id)                     # se revisa la marca justo antes de borrar
        self._servicio().events().delete(calendarId='primary', eventId=evento_id).execute()
        return True

    def mover(self, evento_id, ini, fin, todo):
        self._propio(evento_id)
        cuerpo = {'start': _cuerpo_tiempo(ini, todo), 'end': _cuerpo_tiempo(fin, todo)}
        return self._servicio().events().patch(calendarId='primary', eventId=evento_id, body=cuerpo).execute()


def _parecido(a, b):
    a, b = normalizar(a), normalizar(b)
    if not a or not b:
        return 0
    try:
        from rapidfuzz import fuzz
        return max(fuzz.token_set_ratio(a, b), fuzz.partial_ratio(a, b) if min(len(a), len(b)) >= 4 else 0)
    except Exception:
        return 100 if a in b or b in a else 0


def elegir(eventos, consulta, minimo=70):
    """El evento que mejor calza con la consulta (el más cercano en fecha si empatan) o None."""
    if not eventos:
        return None
    if not consulta:
        return eventos[0] if len(eventos) == 1 else None
    pts = [(_parecido(consulta, e.get('summary', '')), i, e) for i, e in enumerate(eventos)]
    mejor = max(p for p, _, _ in pts)
    if mejor < minimo:
        return None
    return next(e for p, i, e in pts if p >= mejor - 3)


# ------------------------------------------------------------------ asistente (lo usa funciones_dia.py)
FRASE_SIN_PERMISO = ('Todavía no puedo agendar en tu calendario: falta darme permiso. Dime: Claude, conecta mi '
                     'calendario para agendar, y te abro Google para que lo autorices.')
FRASE_APAGADO = ('Agendar está desactivado. Dime: Claude, activa agendar, y lo prendo de nuevo.')
FRASE_SIN_CRED = ('Para agendar me falta el archivo credenciales_google.json en mi carpeta; está explicado en el '
                  'manual, en la parte del calendario.')
FRASE_VENCIDO = ('Tu permiso para agendar venció o se quitó. Dime: Claude, reconecta mi calendario para agendar.')
FRASE_RED = 'No pude conectarme a Google Calendar ahora. Prueba en un rato.'


class Agendar:
    """Conversación de agendar/borrar/mover. fd = FuncionesDia (decir, log, cfg, _en_hilo, _a_distancia, j, J)."""

    def __init__(self, fd, cliente=None, ahora=None):
        self.fd = fd
        self.cliente = cliente or Cliente()
        self._ahora = ahora                     # función (pruebas)
        self.pend = None                        # {'tipo': crear|borrar|mover, 'etapa': ..., ...}

    def ahora(self):
        return self._ahora() if self._ahora else ahora_chile()

    # --- ayudas
    def _estado(self):
        return estado(bool(self.fd.cfg('calendario_escribir', False)))

    def _frase_estado(self, e):
        return {'sin_token': FRASE_SIN_PERMISO, 'apagado': FRASE_APAGADO,
                'sin_credenciales': FRASE_SIN_CRED}.get(e, FRASE_SIN_PERMISO)

    def _pendiente(self, etapa):
        self.fd.j.pc_pendiente = ('agendar', etapa, time.time())

    def _sin_pendiente(self):
        self.pend = None
        p = getattr(self.fd.j, 'pc_pendiente', None)
        if isinstance(p, tuple) and p and p[0] == 'agendar':
            self.fd.j.pc_pendiente = None

    def _olvidar_cache(self):
        try:
            cal = getattr(self.fd.J, 'calendario', None)
            if cal is not None:
                cal._G_CACHE.clear()
        except Exception:
            pass

    # --- entrada
    def entender(self, texto):
        r = entender(texto, self.ahora())
        if not r:
            return False
        accion, d = r
        self.fd.log('Agendar: %s %s' % (accion, {k: v for k, v in (d or {}).items() if k != 'fecha'} if d else ''),
                    'g')
        if accion == 'desactivar':
            self.fd.J.guardar_config(calendario_escribir=False)
            self.fd.decir('Listo, desactivé agendar. Sigo leyendo tu calendario como siempre.')
            return True
        if accion == 'activar':
            if self.fd._a_distancia():
                self.fd.decir('Eso hazlo desde el PC.')
                return True
            if secretos.existe(TOKEN_ESCRITURA):
                self.fd.J.guardar_config(calendario_escribir=True)
                self.fd.decir('Listo, activé agendar en tu calendario.')
            else:
                self.fd.j.conectar_calendario('escritura')
            return True
        e = self._estado()
        if e != 'listo':
            self.fd.decir(self._frase_estado(e))
            return True
        if accion == 'crear':
            self.pend = {'tipo': 'crear', 'titulo': d['titulo'], 'fecha': d['fecha']}
            self.fd.decir(self._seguir_crear())
            return True
        if accion == 'borrar':
            if self.fd._a_distancia():
                self.fd.decir('Borrar eventos hazlo desde el PC.')
                return True
            self.fd._en_hilo(self._buscar, 'borrar', d['consulta'], d['fecha'], None)
            return True
        if accion == 'mover':
            if d['cambio'] is None:
                self.fd.decir('¿Para cuándo lo muevo? Dímelo junto con el evento, por ejemplo: mueve el dentista '
                              'para el jueves a las 4.')
                return True
            self.fd._en_hilo(self._buscar, 'mover', d['consulta'], None, d['cambio'])
            return True
        return False

    # --- crear: va pidiendo lo que falta y al final pregunta "¿Agendo...?"
    def _seguir_crear(self):
        p = self.pend
        f = p['fecha']
        if not p['titulo']:
            p['etapa'] = 'titulo'
            self._pendiente('titulo')
            return '¿Qué nombre le pongo al evento?'
        if not f.algo() or (f.hora is None and not f.todo_el_dia and f.fecha is None):
            p['etapa'] = 'cuando'
            self._pendiente('cuando')
            return '¿Para qué día y a qué hora agendo %s?' % _comillas(p['titulo'])
        if f.hora is None and not f.todo_el_dia:
            p['etapa'] = 'hora'
            self._pendiente('hora')
            return '¿A qué hora agendo %s? O dime: todo el día.' % _comillas(p['titulo'])
        if f.ambigua:
            p['etapa'] = 'ampm'
            self._pendiente('ampm')
            h, mi = f.hora_cruda
            return '¿A las %s de la mañana o de la tarde?' % (('%d:%02d' % (h, mi)) if mi else h)
        a = armar(f, self.ahora())
        if a is None:
            p['etapa'] = 'hora'
            self._pendiente('hora')
            return '¿A qué hora agendo %s?' % _comillas(p['titulo'])
        p['ini'], p['fin'], p['todo'] = a
        if not a[2] and a[0] < self.ahora() - dt.timedelta(minutes=5):
            p['etapa'] = 'cuando'
            self._pendiente('cuando')
            return 'Esa hora ya pasó. ¿Para qué día y hora agendo %s?' % _comillas(p['titulo'])
        p['etapa'] = 'confirmar'
        self._pendiente('confirmar')
        return '¿Agendo %s %s?' % (_comillas(p['titulo']), cuando_hablado(a[0], a[1], a[2], self.ahora()))

    # --- borrar / mover: busca en un hilo y pregunta
    def _buscar(self, tipo, consulta, fecha, cambio):
        ahora = self.ahora()
        if fecha:
            desde = dt.datetime.combine(fecha, dt.time.min, ZONA)
            hasta = desde + dt.timedelta(days=1)
        else:
            desde, hasta = ahora - dt.timedelta(days=1), ahora + dt.timedelta(days=120)
        try:
            propios = self.cliente.listar(desde, hasta, solo_claudia=True)
        except Vencido:
            return FRASE_VENCIDO
        except Exception as e:
            self.fd.log('Agendar: no pude buscar (%s)' % str(e)[:120], 'a')
            return FRASE_RED
        ev = elegir(propios, consulta)
        if ev is None:
            ajeno = None
            try:
                ajeno = elegir(self.cliente.listar(desde, hasta, solo_claudia=False), consulta, minimo=80)
            except Exception:
                pass
            if ajeno is not None and not es_de_claudia(ajeno):
                self.fd.log('Agendar: "%s" no es de Claude: no lo toco' % ajeno.get('summary', ''), 'a')
                return ('%s no lo agendé yo, así que no lo toco. Solo borro o muevo eventos que creé yo.'
                        % _comillas(ajeno.get('summary', 'Ese evento')))
            if not consulta:
                return '¿Cuál evento? Dime su nombre, por ejemplo: borra el evento del dentista.'
            return 'No encontré ningún evento agendado por mí que se llame %s.' % _comillas(consulta)
        ini, fin, todo = _desde_google(ev)
        nombre = ev.get('summary', '') or 'Evento'
        if tipo == 'borrar':
            self.pend = {'tipo': 'borrar', 'id': ev['id'], 'titulo': nombre, 'etapa': 'confirmar'}
            self._pendiente('confirmar')
            return '¿Borro %s, %s?' % (_comillas(nombre), inicio_hablado(ini, todo, ahora))
        # mover: lo nuevo mezcla lo dicho con lo que ya tenía
        dur = (fin - ini)
        n_fecha = cambio.fecha or (ini if todo else ini.date())
        if cambio.todo_el_dia:
            n_ini, n_fin, n_todo = n_fecha, n_fecha + dt.timedelta(days=max(1, dur.days) if todo else 1), True
        else:
            if cambio.hora is not None:
                if cambio.ambigua:              # "a las 7" al mover: se queda en la mitad del día del original
                    h = cambio.hora[0] + (12 if (not todo and ini.hour >= 12 and cambio.hora[0] < 12) else 0)
                    hora = (h, cambio.hora[1])
                else:
                    hora = cambio.hora
            elif not todo:
                hora = (ini.hour, ini.minute)
            else:
                return ('%s es de todo el día. Dime también la hora, por ejemplo: mueve %s para el jueves a las 4.'
                        % (_comillas(nombre), nombre))
            n_ini = dt.datetime.combine(n_fecha, dt.time(*hora), ZONA)
            if cambio.fin is not None:
                n_fin = dt.datetime.combine(n_fecha, dt.time(*cambio.fin), ZONA)
            elif cambio.duracion_min:
                n_fin = n_ini + dt.timedelta(minutes=cambio.duracion_min)
            else:
                n_fin = n_ini + (dur if not todo else dt.timedelta(minutes=DURACION_DEFECTO_MIN))
            n_todo = False
        self.pend = {'tipo': 'mover', 'id': ev['id'], 'titulo': nombre, 'ini': n_ini, 'fin': n_fin, 'todo': n_todo,
                     'etapa': 'confirmar'}
        self._pendiente('confirmar')
        return '¿Muevo %s para %s?' % (_comillas(nombre), cuando_hablado(n_ini, n_fin, n_todo, ahora))

    # --- respuestas
    def responder(self, texto):
        pend_j = getattr(self.fd.j, 'pc_pendiente', None)
        if not isinstance(pend_j, tuple) or not pend_j or pend_j[0] != 'agendar' or not self.pend:
            return False
        if time.time() - pend_j[2] > PLAZO_RESPUESTA_S:
            self._sin_pendiente()
            return False
        J = self.fd.J
        n = J.normalizar(texto) if hasattr(J, 'normalizar') else normalizar(texto)
        si_no = J.si_no
        p = self.pend
        etapa = p.get('etapa')
        es_no = si_no.no(n, r'no|nop|mejor no|cancela|cancelalo|dejalo|olvidalo|nada|no gracias', max_palabras=5)
        if etapa == 'confirmar':
            es_si = si_no.si(n, r'si|sip|dale|hazlo|agendalo|agendala|borralo|borrala|muevelo|muevela|correcto|'
                                r'exacto|claro|obvio|de una|por favor|porfa', corto=r'ya|ok|okey|bueno|eso',
                             max_palabras=6)
            if es_si and not re.search(r'\b(?:a|para|desde)\s+las?\b', n):
                self._sin_pendiente()
                self.fd._en_hilo(self._hacer, p)
                return True
            # "no, a las 6" / "mejor el jueves": corrige la hora/fecha y vuelve a preguntar (solo al crear)
            if p['tipo'] == 'crear':
                f2 = leer_fecha(n, self.ahora(), p.get('titulo', ''))
                if f2.fecha or f2.hora or f2.todo_el_dia or f2.duracion_min:
                    self._mezclar(p['fecha'], f2)
                    self.fd.decir(self._seguir_crear())
                    return True
            if es_no:
                self._sin_pendiente()
                self.fd.decir('Ok, no %s nada.' % {'crear': 'agendo', 'borrar': 'borro', 'mover': 'muevo'}[p['tipo']])
                return True
            self._sin_pendiente()
            return False
        if es_no and etapa != 'titulo':
            self._sin_pendiente()
            self.fd.decir('Ok, no agendo nada.')
            return True
        if etapa == 'titulo':
            t = _limpiar_titulo(_palabras(texto))
            if not t or es_no:
                self._sin_pendiente()
                self.fd.decir('Ok, no agendo nada.')
                return True
            p['titulo'] = t
            self.fd.decir(self._seguir_crear())
            return True
        if etapa == 'ampm':
            f = p['fecha']
            if re.search(r'\b(manana|am|temprano|madrugada|de dia)\b', n) and not re.search(r'\b(tarde|noche|pm)\b', n):
                per = 'am'
            elif re.search(r'\b(tarde|noche|pm)\b', n):
                per = 'pm'
            else:
                self._sin_pendiente()
                return False
            h, mi = f.hora_cruda
            hh, mm, _ = decidir_hora(h, mi, per)
            f.hora, f.ambigua = (hh, mm), False
            if f.fin is not None and f.fin[0] < hh:
                f.fin = (f.fin[0] + 12, f.fin[1]) if f.fin[0] + 12 < 24 else f.fin
            self.fd.decir(self._seguir_crear())
            return True
        if etapa in ('hora', 'cuando'):
            nn = n
            m = re.match(r'^(?:a\s+)?(?:las?\s+)?(' + _HH + r'\b.*)$', n)
            if m and not re.search(r'\b(?:a|para|desde)\s+las?\b', n) and not re.match(r'^\d{1,2}\s+de\s+(?:' + '|'.join(MESES) + r')\b', n):
                nn = 'a las ' + m.group(1)                 # "5", "las 5 de la tarde", "5 y media"
            f2 = leer_fecha(nn, self.ahora(), p.get('titulo', ''))
            if not (f2.hora or f2.todo_el_dia or f2.fecha):
                self._sin_pendiente()
                return False
            self._mezclar(p['fecha'], f2)
            self.fd.decir(self._seguir_crear())
            return True
        self._sin_pendiente()
        return False

    @staticmethod
    def _mezclar(f, f2):
        if f2.fecha:
            f.fecha = f2.fecha
        if f2.todo_el_dia:
            f.todo_el_dia, f.hora, f.fin, f.ambigua = True, None, None, False
        if f2.hora:
            f.hora, f.fin, f.ambigua, f.hora_cruda, f.todo_el_dia = f2.hora, f2.fin, f2.ambigua, f2.hora_cruda, False
        if f2.duracion_min:
            f.duracion_min = f2.duracion_min
            if not f2.fin:
                f.fin = None

    def _hacer(self, p):
        try:
            if p['tipo'] == 'crear':
                self.cliente.crear(p['titulo'], p['ini'], p['fin'], p['todo'])
                self._olvidar_cache()
                self.fd.log('Agendar: creé "%s" %s' % (p['titulo'], p['ini']), 'g')
                return 'Listo, agendé %s %s.' % (_comillas(p['titulo']), inicio_hablado(p['ini'], p['todo'],
                                                                                         self.ahora()))
            if p['tipo'] == 'borrar':
                self.cliente.borrar(p['id'])
                self._olvidar_cache()
                self.fd.log('Agendar: borré "%s"' % p['titulo'], 'g')
                return 'Listo, borré %s.' % _comillas(p['titulo'])
            if p['tipo'] == 'mover':
                self.cliente.mover(p['id'], p['ini'], p['fin'], p['todo'])
                self._olvidar_cache()
                self.fd.log('Agendar: moví "%s" a %s' % (p['titulo'], p['ini']), 'g')
                return 'Listo, moví %s para %s.' % (_comillas(p['titulo']),
                                                    inicio_hablado(p['ini'], p['todo'], self.ahora()))
        except NoEsDeClaudia:
            return 'Ese evento no lo creé yo, así que no lo toco.'
        except Vencido:
            return FRASE_VENCIDO
        except Exception as e:
            self.fd.log('Agendar: falló %s (%s)' % (p['tipo'], str(e)[:150]), 'r')
            return FRASE_RED
        return ''


def _comillas(t):
    return '"%s"' % (t or '').strip()
