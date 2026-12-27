"""Rutina de la mañana y de la noche (29-10). Sin Claude ni intérprete (lo llama funciones_dia.py).

 - "buenos días (Claude)", "buen día", "rutina de la mañana" -> saludo + clima de hoy + reuniones de hoy + recordatorios
 pendientes de hoy + "¿Te pongo tu playlist?" (o pone la de config "rutina_playlist" si está puesta).
 - "buenas noches (Claude)", "me voy a dormir", "me voy a acostar", "hasta mañana", "rutina de la noche" -> 1.ª reunión
 de mañana, recordatorios y alarmas de mañana, pausa música/video, baja el volumen y pasa a modo espera.
"Hola" / "buenas" / "buenas tardes" siguen siendo saludos sueltos (Asistente._frase_social).
Aviso de clima (29-10, "aviso_clima"): en ambas rutinas una frase "Ojo: ..." si hay >= 50 % de lluvia, máxima >= 30 °C
o mínima <= 3 °C (hoy en la mañana, mañana en la noche; umbrales "aviso_clima_lluvia_pct/calor/frio"). Y
funciones_dia.py avisa solo, 1 vez al día entre las 21 y las 23 h, si mañana llueve (frase_aviso_clima solo_lluvia).

Este módulo solo entiende y arma las frases; lo que toca el PC (pausar, volumen, espera, música) lo hace
funciones_dia.py con las funciones que Claudia ya tenía.
"""
import datetime as dt
import re
import unicodedata

_RELLENO = r'(?:(?:oye|hola|ya|bueno|ok|y|eh|ah|claude|claudio|claudia|claude|claude|po|porfa|por favor|amor|' \
           r'linda|mi reina|querida|chiquita)\s+)*'
_FIN = r'(?:\s+(?:claude|claudio|claudia|claude|claude|po|porfa|por favor|amor|linda|querida|a todos|' \
       r'que tal|como estas|como amaneciste))*'
MANANA = re.compile(r'^' + _RELLENO + r'(?:buenos dias|buen dia|buenas dias|wenos dias|rutina de (?:la )?manana|'
                    r'(?:empecemos|empieza|comencemos) (?:el|mi) dia|mi rutina de (?:la )?manana)' + _FIN + r'$')
NOCHE = re.compile(r'^' + _RELLENO + r'(?:buenas noches|wenas noches|rutina de (?:la )?noche|mi rutina de (?:la )?noche|'
                   r'(?:ya )?me voy a (?:dormir|acostar|la cama|mimir)|(?:ya )?me (?:voy|fui) a acostar|'
                   r'hasta manana|nos vemos manana)' + _FIN + r'$')
# 26-11 (resumen_manana.py): "resumen del día" / "¿qué tengo hoy?" = el mismo resumen de la mañana, sin la playlist.
# No toma "resumen de mi día" (mi_dia.py: lo que hiciste), "¿qué tengo hoy en el calendario?" ni "qué tengo que entregar".
RESUMEN = re.compile(r'^' + _RELLENO + r'(?:(?:dame |hazme |quiero |quiero el |dime )?(?:el |un |mi )?'
                     r'resumen (?:del dia|de hoy|de la manana|matinal|del dia de hoy)|'
                     r'(?:que|ke) (?:tengo|hay|me toca) (?:para )?hoy(?: dia)?|'
                     r'como (?:viene|se viene|pinta|esta) (?:mi|el) dia(?: de hoy)?|'
                     r'que me espera hoy(?: dia)?)' + _FIN + r'$')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def entender(texto):
    """'manana' | 'noche' | None."""
    n = normalizar(texto)
    if not n or len(n.split()) > 10:
        return None
    if MANANA.match(n):
        return 'manana'
    if NOCHE.match(n):
        return 'noche'
    if RESUMEN.match(n):                  # 26-11: "resumen del día" / "¿qué tengo hoy?"
        return 'resumen'
    return None


def saludo_manana(hora):
    if hora < 5:
        return '¡Buenos días! Aunque todavía es de madrugada.'
    if hora >= 13:
        return '¡Buenos días! Bueno, ya es más de mediodía, pero igual.'
    return '¡Buenos días!'


def recordatorios_de(lista, dia, ahora=None):
    """Recordatorios no avisados (pc.py) cuyo día es `dia` (date): [(datetime, texto)] ordenados."""
    out = []
    for r in lista or []:
        try:
            if r.get('avisado'):
                continue
            cuando = dt.datetime.fromtimestamp(float(r.get('cuando', 0)))
            if cuando.date() == dia and (ahora is None or cuando.timestamp() >= ahora - 60):
                out.append((cuando, str(r.get('texto') or '').rstrip('.')))
        except Exception:
            continue
    return sorted(out)


def _hora(d):
    return ('a la una' if d.hour in (1, 13) else 'a las %d' % d.hour) + (':%02d' % d.minute if d.minute else '')


def frase_recordatorios(items, cuando='hoy'):
    if not items:
        return ''
    partes = ['%s, %s' % (_hora(d), t) for d, t in items[:4]]
    extra = ' y %d más' % (len(items) - 4) if len(items) > 4 else ''
    return 'Recordatorio%s para %s: %s%s.' % ('' if len(items) == 1 else 's', cuando, '; '.join(partes), extra)


def frase_alarmas(lista):
    """lista: [timestamp] de alarmas de mañana."""
    if not lista:
        return ''
    horas = [_hora(dt.datetime.fromtimestamp(t)) for t in lista[:3]]
    if len(horas) == 1:
        return 'Tu alarma está puesta %s.' % horas[0]
    return 'Tienes alarmas %s.' % ' y '.join([', '.join(horas[:-1]), horas[-1]])


UMBRALES = {'lluvia': 50, 'calor': 30, 'frio': 3}


def umbrales(cfg=None):
    """Umbrales del aviso de clima desde config ("aviso_clima_lluvia_pct", "aviso_clima_calor", "aviso_clima_frio")."""
    cfg = cfg or (lambda k, d=None: d)
    u = dict(UMBRALES)
    for clave, k in (('lluvia', 'aviso_clima_lluvia_pct'), ('calor', 'aviso_clima_calor'), ('frio', 'aviso_clima_frio')):
        try:
            v = cfg(k, None)
            if v is not None:
                u[clave] = float(v)
        except Exception:
            pass
    return u


def llueve(x, u=None):
    """True si el pronóstico x ({'prob', 'mm'...}) llega al umbral de lluvia."""
    u = u or UMBRALES
    return bool(x) and float(x.get('prob') or 0) >= u['lluvia']


def frase_aviso_clima(x, cuando='hoy', u=None, solo_lluvia=False):
    """29-10: frase corta si hay >= 50 % de lluvia, máxima >= 30 °C o mínima <= 3 °C (umbrales en config); '' si no.
 cuando: 'hoy' | 'mañana'. x: clima.pronostico() ({'prob', 'max', 'min'})."""
    if not x:
        return ''
    u = u or UMBRALES
    dia = 'hoy' if cuando == 'hoy' else 'mañana'
    partes = []
    prob = float(x.get('prob') or 0)
    if prob >= u['lluvia']:
        partes.append('%s hay %d %% de probabilidad de lluvia, %s' % (
            dia, round(prob), 'no olvides el paraguas' if cuando == 'hoy' else 'deja el paraguas a mano'))
    if not solo_lluvia:
        mx, mn = x.get('max'), x.get('min')
        if mx is not None and float(mx) >= u['calor']:
            partes.append('%s la máxima llega a %d grados, toma harta agua' % (dia, round(float(mx))))
        if mn is not None and float(mn) <= u['frio']:
            partes.append('%s la mínima baja a %d grados, abrígate' % (dia, round(float(mn))))
    if not partes:
        return ''
    return 'Ojo: ' + '; y '.join(partes) + '.'


def armar_manana(hora, clima='', reuniones='', recordatorios=(), playlist_fija='', preguntar_playlist=True,
                 aviso_clima='', encargos='', saludo=None):
    """Frases de la rutina de la mañana (lista). La pregunta de la playlist va al final (o el aviso de que la pone).
 aviso_clima (29-10): frase_aviso_clima('hoy'), justo después del clima.
 encargos (04-11): encargos.Encargos.frase_rutina() (las de hoy y de los próximos 2 días), tras los recordatorios.
 saludo (26-11, resumen_manana.py): reemplaza a "¡Buenos días!" (saludo del personaje)."""
    frases = [saludo if saludo else saludo_manana(hora)]
    for x in (clima, aviso_clima, reuniones, frase_recordatorios(list(recordatorios), 'hoy'), encargos):
        if x:
            frases.append(x.strip())
    if playlist_fija:
        frases.append('Te pongo tu playlist %s.' % playlist_fija)
    elif preguntar_playlist:
        frases.append('¿Te pongo tu playlist?')
    return frases


def armar_noche(primera_reunion='', recordatorios=(), alarmas=(), pausado=False, volumen_bajado=None, aviso_clima=''):
    """aviso_clima (29-10): frase_aviso_clima('mañana') (lluvia, calor o frío de mañana)."""
    frases = ['Buenas noches.']
    for x in (primera_reunion, frase_recordatorios(list(recordatorios), 'mañana'), frase_alarmas(list(alarmas)),
              aviso_clima):
        if x:
            frases.append(x.strip())
    hechas = []
    if pausado:
        hechas.append('pausé lo que sonaba')
    if volumen_bajado is not None:
        hechas.append('bajé el volumen al %d' % volumen_bajado)
    if hechas:
        frases.append(('Ya ' + ' y '.join(hechas) + '.'))
    frases.append('Me pongo a descansar. ¡Que duermas bien!')
    return frases
