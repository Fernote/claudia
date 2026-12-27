"""Feriados de Chile: UNA sola fuente para todo Claudia (21-11).

Antes vivía en dia_a_dia.py (que lo sigue exponiendo con los mismos nombres: dia_a_dia.es_feriado/es_habil/moviles/
_FIJOS/_MOVILES). Se movió aquí para que horas.py, encargos_auto.py y encargos_cambios.py lo usen sin importar
dia_a_dia (que importa encargos_auto: habría importación circular).
- Fijos: 1-1, 1-5, 21-5, 16-7 (Virgen del Carmen), 15-8, 18-9, 19-9, 1-11, 8-12, 25-12.
- Móviles calculados para cualquier año (`moviles`): Viernes y Sábado Santo, Pueblos Indígenas (solsticio, Ley 21.357),
 San Pedro y San Pablo y Encuentro de Dos Mundos (Ley 19.668), Iglesias Evangélicas (Ley 20.299), 17/20 de septiembre
 (Ley 20.215). _MOVILES = la lista escrita a mano de 2026-2027 (igual a lo calculado).
- Más días con `extra` (config "feriados_extra"/"horas_feriados": ["AAAA-MM-DD", ...]).
Sin dependencias del resto de Claudia."""
import datetime as dt
import math

_FIJOS = {(1, 1), (5, 1), (5, 21), (7, 16), (8, 15), (9, 18), (9, 19), (11, 1), (12, 8), (12, 25)}
_MOVILES = {'2026-04-03', '2026-04-04', '2026-06-21', '2026-06-29', '2026-10-12', '2026-10-31',
            '2027-03-26', '2027-03-27', '2027-06-21', '2027-06-28', '2027-10-11', '2027-10-31'}


def _pascua(anio):
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    lv = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lv) // 451
    mes = (h + lv - 7 * m + 114) // 31
    dia = (h + lv - 7 * m + 114) % 31 + 1
    return dt.date(anio, mes, dia)


def _lunes_cercano(f):
    """Ley 19.668: martes, miércoles o jueves -> lunes de ESA semana; viernes -> lunes siguiente; sábado, domingo y
 lunes no se mueven."""
    wd = f.weekday()
    if wd in (1, 2, 3):
        return f - dt.timedelta(days=wd)
    if wd == 4:
        return f + dt.timedelta(days=3)
    return f


_SOL_A = (485, 203, 199, 182, 156, 136, 77, 74, 70, 58, 52, 50, 45, 44, 29, 18, 17, 16, 14, 12, 12, 12, 9, 8)
_SOL_B = (324.96, 337.23, 342.08, 27.85, 73.14, 171.52, 222.54, 296.72, 243.58, 119.81, 297.17, 21.02, 247.54,
          325.15, 60.93, 155.12, 288.79, 198.04, 199.76, 95.39, 287.11, 320.81, 227.73, 15.45)
_SOL_C = (1934.136, 32964.467, 20.186, 445267.112, 45036.886, 22518.443, 65928.934, 3034.906, 9037.513, 33718.147,
          150.678, 2281.226, 29929.562, 31555.956, 4443.417, 67555.328, 4562.452, 62894.029, 31436.921, 14577.848,
          31931.756, 34777.259, 1222.114, 16859.074)


def solsticio_invierno(anio):
    """Día del solsticio de junio en Chile continental (UTC-4). Algoritmo de Meeus (cap. 27). Ley 21.357: el Día de
 los Pueblos Indígenas es ese día (en 2021 la ley fijó el 21-06)."""
    if anio == 2021:
        return dt.date(2021, 6, 21)
    y = (anio - 2000) / 1000
    jde = 2451716.56767 + 365241.62603 * y + 0.00325 * y ** 2 + 0.00888 * y ** 3 - 0.00030 * y ** 4
    t = (jde - 2451545.0) / 36525
    w = math.radians(35999.373 * t - 2.47)
    dl = 1 + 0.0334 * math.cos(w) + 0.0007 * math.cos(2 * w)
    s = sum(a * math.cos(math.radians(b + c * t)) for a, b, c in zip(_SOL_A, _SOL_B, _SOL_C))
    utc = dt.datetime(2000, 1, 1, 12) + dt.timedelta(days=jde + 0.00001 * s / dl - 2451545.0)
    return (utc - dt.timedelta(hours=4)).date()


_MOVILES_CALC = {}


def moviles(anio):
    """Feriados de Chile que cambian de día ese año (ISO)."""
    if anio not in _MOVILES_CALC:
        p = _pascua(anio)
        out = {p - dt.timedelta(days=2), p - dt.timedelta(days=1), solsticio_invierno(anio),
               _lunes_cercano(dt.date(anio, 6, 29)), _lunes_cercano(dt.date(anio, 10, 12))}
        ref = dt.date(anio, 10, 31)          # Iglesias Evangélicas: mar -> vie anterior, mié -> vie siguiente
        if ref.weekday() == 1:
            ref -= dt.timedelta(days=4)
        elif ref.weekday() == 2:
            ref += dt.timedelta(days=2)
        out.add(ref)
        if dt.date(anio, 9, 17).weekday() == 0:        # 18 en martes -> el lunes 17 también
            out.add(dt.date(anio, 9, 17))
        if dt.date(anio, 9, 20).weekday() == 4:        # 19 en jueves -> el viernes 20 también
            out.add(dt.date(anio, 9, 20))
        _MOVILES_CALC[anio] = {d.isoformat() for d in out}
    return _MOVILES_CALC[anio]


def _fecha(f):
    return f.date() if isinstance(f, dt.datetime) else f


def es_feriado(f, extra=()):
    """f: date o datetime. extra: días ISO "AAAA-MM-DD" que también cuentan como feriado."""
    f = _fecha(f)
    iso = f.isoformat()
    return (f.month, f.day) in _FIJOS or iso in _MOVILES or iso in moviles(f.year) or iso in set(extra or ())


def es_habil(f, extra=()):
    f = _fecha(f)
    return f.weekday() < 5 and not es_feriado(f, extra)


def sumar_habiles(base, dias, extra=()):
    """base + N días hábiles (sin sábados, domingos ni feriados de Chile). El día base no cuenta."""
    f, n = base, 0
    while n < dias:
        f += dt.timedelta(days=1)
        if es_habil(f, extra):
            n += 1
    return f
