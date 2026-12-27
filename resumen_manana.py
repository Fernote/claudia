# -*- coding: utf-8 -*-
"""Resumen de la mañana automático (26-11-2026; 0 tokens, todo local; historial "Resumen de la mañana automático (26-11)").

NO duplica el "buenos días": usa la misma rutina (funciones_dia._rutina_manana: clima de hoy, aviso de lluvia/calor/frío,
reuniones de hoy, recordatorios, entregas + atrasadas + pendientes de información + "primera tarea" del cierre del día)
y le suma:
 - Que salga SOLO una vez al día, en la ventana `resumen_manana_desde` (05:00) - `resumen_manana_hasta` (12:00), con
 el primero de estos momentos:
 'luz' = terminó el amanecer de la luz despertador (luces_pieza.py; se lee su estado, no se toca nada), un
 minuto después de la hora de la alarma (`resumen_manana_luz`);
 'claude' = la primera orden a Claude de la mañana (`resumen_manana_claude`): lo dice cuando termina esa orden;
 'pc' = te sentaste al PC por primera vez en el día: volviste a tocar teclado/mouse tras >=
 `resumen_manana_ausencia_min` (120) min sin uso, o Claudia arrancó hoy de madrugada/mañana (PC recién
 prendido) (`resumen_manana_pc`).
 "buenos días" o "¿qué tengo hoy?" dichos antes también cuentan como el resumen del día (no se repite).
 - Corto: máx. `resumen_manana_max_palabras` (95 ≈ 35 s hablado); lo que no cabe va completo al historial/globo.
 04-12 versión corta (`resumen_manana_compacto`, true): lo HABLADO es clima en 1 frase + solo las reuniones que
 quedan (títulos cortos, máx. 3) + entregas contadas por día + primera tarea (~55-70 palabras); el texto de
 siempre va entero al historial. Prueba: pruebas\\prueba_resumen_dia.py.
 - Saludo según el personaje y la personalidad actual (Claude, Claude, Claude, tsundere, yandere...).
 - Fin de semana (finde_sin_pega.py): sin reuniones ni pega (salvo entrega el lunes, como siempre), solo clima,
 recordatorios y una frase personal.
 - Voz: "Claude, resumen del día", "¿qué tengo hoy?", "¿qué tengo para hoy?", "¿cómo viene mi día?", "resumen de la
 mañana" (rutina.entender -> 'resumen'). "resumen de mi día" sigue siendo mi_dia.py (lo que hiciste).
Config `resumen_manana` (true) apaga solo lo automático; las frases por voz siguen andando.
Frenos: nunca jugando, transmitiendo, en reunión, con el celular a distancia, en modo concentración ni con una pregunta
pendiente; si Claude duerme (modo espera) la despierta solo con 'luz' o 'pc'. Si en 45 min no hubo momento, se olvida
(y otro momento de la misma mañana puede volver a intentarlo).
Archivo: memoria\\resumen_manana.json {"dia": "AAAA-MM-DD", "como": "..."}. Prueba: pruebas\\prueba_resumen_manana.py.
"""
import datetime as dt
import json
import os
import random
import re
import time

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'resumen_manana.json')
PEND_VENCE_S = 45 * 60
ESPERA_S = {'luz': 60, 'claude': 4, 'pc': 15}       # segundos tras el momento antes de hablar
MAX_PALABRAS = 95

# ------------------------------------------------------------------ saludos por personaje / personalidad
SALUDOS = {
    'normal': ['¡Buenos días! Te cuento lo de hoy.', '¡Buenos días! Aquí va tu resumen de hoy.'],
    'tsundere': ['B-buenos días... no es que te estuviera esperando. Esto es lo de hoy, baka.',
                 'Mou~, por fin. Buenos días. Escucha bien lo de hoy, que no lo repito.'],
    'yandere': ['Buenos días, mi persona favorita~. Ya te tenía todo listo, ehehe.',
                'Buenos días~. Te estuve esperando toda la noche. Esto es lo de hoy.'],
    'brujita': ['¡Buenos días! Mi bola de cristal ya vio tu día.', '¡Buenos días! Hechizo del resumen, ¡activado!'],
    'sensei': ['Buenos días. Repasemos el día antes de empezar.', 'Buenos días. Primero, el plan del día.'],
    'kuudere': ['...Buenos días. Lo de hoy.', 'Buenos días. Te resumo.'],
    'genki': ['¡Buenos díaaas! ¡Vamos con todo hoy!', '¡Arriba, arriba! ¡Buenos días! Esto es lo de hoy.'],
    'mayordoma': ['Buenos días, amo. Le traigo el resumen del día.', 'Buenos días, amo. Su día de hoy, en breve.'],
}
FINDE = {
    'normal': 'Hoy es %s: nada de pega, aprovecha de descansar.',
    'tsundere': 'Es %s, así que nada de trabajo, ¿ya? Descansa... n-no lo digo por ti.',
    'yandere': 'Es %s: hoy eres todo mío, nada de pega~.',
    'brujita': 'Es %s: día libre de hechizos de trabajo.',
    'sensei': 'Es %s: descansar también es parte de aprender.',
    'kuudere': 'Es %s. Sin trabajo. Descansa.',
    'genki': '¡Es %s! ¡Día libre, a pasarlo bien!',
    'mayordoma': 'Es %s, amo: hoy no hay pendientes de trabajo.',
}
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def saludo(pers, hora, azar=None):
    """Saludo corto del personaje/personalidad (pers = J.pers_activa(): 'normal', 'tsundere', 'claude'...)."""
    azar = azar or random
    if hora >= 13:
        return 'Esto es lo que queda de hoy.'
    return azar.choice(SALUDOS.get(pers) or SALUDOS['normal'])


def frase_finde(pers, dia):
    return (FINDE.get(pers) or FINDE['normal']) % DIAS[dia.weekday()]


# ------------------------------------------------------------------ largo máximo
_FRASE = re.compile(r'(?<=[.!?])\s+')


def palabras(t):
    return len(str(t or '').split())


def recortar(frases, max_palabras=MAX_PALABRAS):
    """(lista corta, recortado?). Mantiene el orden; de cada parte deja las primeras oraciones que quepan. El saludo
 (primera) va siempre."""
    out, total, cortado = [], 0, False
    for i, f in enumerate(frases):
        f = str(f or '').strip()
        if not f:
            continue
        if i == 0:
            out.append(f)
            total += palabras(f)
            continue
        dejar = []
        for o in _FRASE.split(f):
            n = palabras(o)
            if total + n > max_palabras:
                cortado = True
                break
            dejar.append(o)
            total += n
        if dejar:
            out.append(' '.join(dejar))
        elif f:
            cortado = True
    return out, cortado


# ------------------------------------------------------------------ versión corta (04-12, `resumen_manana_compacto`)
# El 03-12 a las 10:12 el resumen nombró 5 reuniones con su título completo (dos de las 9, ya pasadas), se le acabaron
# las 95 palabras antes de las entregas y el usuario escribió "cállate" a los 20 s. Ahora lo hablado es corto:
# clima en una frase, solo las reuniones que QUEDAN con títulos cortos, entregas contadas por día y la primera tarea;
# el texto completo de siempre va al historial. Todo puro (la prueba usa datos falsos).
_COD_TITULO = re.compile(r'^\s*[A-Z]{2,}[A-Z0-9_-]*\d[A-Z0-9_-]*\s*[:\-–]\s*')       # "ASRG26003: ..."
_PAREN = re.compile(r'\s*[(\[][^)\]]*[)\]]')
_COLA = re.compile(r'(?i)(?:\s+(?:de|del|la|las|el|los|y|e|en|con|para|a|al|por|o|u)|\s*[-–:,;/+])+\s*$')


def titulo_corto(t, max_palabras=5):
    """"ASRG26003: Informe Auditoria - Hoja de Ruta (Informe Final)" -> "Informe Auditoria"."""
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    t = _COD_TITULO.sub('', t)
    t = _PAREN.sub('', t).strip()
    if ' - ' in t or ' – ' in t:
        a = re.split(r' [-–] ', t, 1)[0].strip()
        if len(a.split()) >= 2:
            t = a
    p = t.split()
    if len(p) > max_palabras:
        t = ' '.join(p[:max_palabras])
    t = _COLA.sub('', t).strip()
    return t or '(sin título)'


def _hora_dicha(i):
    if not isinstance(i, dt.datetime):
        return ''
    h, m = i.hour, i.minute
    base = 'a la una' if h == 1 else 'a las %d' % h
    if m == 0:
        return base
    if m == 30:
        return base + ' y media'
    return '%s:%02d' % (base, m)


def _sin_zona(x):
    return x.replace(tzinfo=None) if isinstance(x, dt.datetime) and x.tzinfo else x


def reuniones_corto(evs, ahora, maximo=3):
    """Frase corta con las reuniones con hora que QUEDAN hoy (ahora = datetime local). None si evs no sirve."""
    if evs is None:
        return None
    ahora = _sin_zona(ahora)
    reus = []
    for e in evs:
        if not isinstance(e, dict) or e.get('todo_el_dia') or e.get('cancelado'):
            continue
        i, f = _sin_zona(e.get('inicio')), _sin_zona(e.get('fin'))
        if not isinstance(i, dt.datetime):
            continue
        reus.append((i, f if isinstance(f, dt.datetime) else i + dt.timedelta(hours=1), e))
    reus.sort(key=lambda x: x[0])
    if not reus:
        return 'Hoy no tienes reuniones.'
    ya = [r for r in reus if r[1] <= ahora]
    ahora_en = [r for r in reus if r[0] <= ahora < r[1]]
    quedan = [r for r in reus if r[0] > ahora]
    partes = []
    if ahora_en:
        i, f, e = ahora_en[0]
        partes.append('Ahora estás en %s, hasta %s.' % (titulo_corto(e.get('titulo')), _hora_dicha(f)[2:].strip()))
    if not quedan:
        if not ahora_en:
            partes.append('Hoy ya pasaron tus reuniones.' if len(ya) > 1 else 'Hoy ya pasó tu reunión.')
        return ' '.join(partes)
    n = len(quedan)
    cab = ('Te queda%s %s' % ('' if n == 1 else 'n', 'una reunión' if n == 1 else '%d reuniones' % n)) \
        if (ya or ahora_en) else ('Hoy tienes %s' % ('una reunión' if n == 1 else '%d reuniones' % n))
    lista = '; '.join('%s %s' % (_hora_dicha(i), titulo_corto(e.get('titulo'))) for i, f, e in quedan[:maximo])
    if n > maximo:
        lista += '; y %d más' % (n - maximo)
    partes.append('%s: %s.' % (cab, lista))
    return ' '.join(partes)


def clima_corto(x, codigos=None, actual=None):
    """{'cod','max','min','prob','mm'} (clima.pronostico) -> "Hoy nublado, de 16 a 30 grados, sin lluvia."."""
    if not isinstance(x, dict) or x.get('max') is None or x.get('min') is None:
        return ''
    estado = (codigos or {}).get(x.get('cod'), '') if codigos else ''
    p = int(x.get('prob') or 0)
    mm = float(x.get('mm') or 0)
    if p >= 60 or mm >= 2:
        lluvia = 'con lluvia (%d %%): lleva paraguas' % p
    elif p >= 30:
        lluvia = 'podría llover un poco (%d %%)' % p
    else:
        lluvia = 'sin lluvia'
    t = 'Hoy %s, de %d a %d grados, %s.' % (estado or 'variable', round(x['min']), round(x['max']), lluvia)
    if actual is not None:
        t = 'Hay %d grados. ' % round(actual) + t
    return t


def _f_ent(e):
    try:
        return dt.date.fromisoformat(str(e.get('fecha'))[:10])
    except Exception:
        return None


def _lista_y(xs):
    xs = [x for x in xs if x]
    if len(xs) <= 1:
        return ''.join(xs)
    return ', '.join(xs[:-1]) + ' y ' + xs[-1]


def entregas_corto(ent, hoy, corto_f=None, dias=7, hasta=None):
    """Entregas pendientes contadas: "Entregas: hoy 3 (Proyecto Alfa y Proyecto Beta), mañana 1 (Proyecto Gamma) y 9 más
 en los próximos 7 días." hasta = fecha tope (finde: el lunes). None si ent no sirve."""
    if ent is None:
        return None
    tope = hasta or (hoy + dt.timedelta(days=dias))
    pend = []
    for e in ent:
        if not isinstance(e, dict) or e.get('estado', 'pendiente') != 'pendiente':
            continue
        f = _f_ent(e)
        if f is not None and hoy <= f <= tope:
            pend.append((f, e))
    if not pend:
        return 'No tienes entregas en los próximos %d días.' % dias if not hasta else ''

    def proys(es):
        out = []
        for e in es:
            p = str(e.get('proyecto') or '').strip()
            p = (corto_f(p) if (corto_f and p) else p) or titulo_corto(e.get('entregable'), 4)
            if p and p not in out:
                out.append(p)
        return _lista_y(out[:2]) + (' y otros' if len(out) > 2 else '')

    h = [e for f, e in pend if f == hoy]
    m = [e for f, e in pend if (f - hoy).days == 1]
    resto = [e for f, e in pend if (f - hoy).days >= 2]
    partes = []
    if h:
        partes.append('hoy %d (%s)' % (len(h), proys(h)))
    if m:
        partes.append('mañana %d (%s)' % (len(m), proys(m)))
    if resto:
        if hasta:
            partes.append('%d el %s (%s)' % (len(resto), DIAS[tope.weekday()], proys(resto)))
        elif partes:
            partes.append('%d más en los próximos %d días' % (len(resto), dias))
        else:
            f0, e0 = min(((f, e) for f, e in pend if (f - hoy).days >= 2), key=lambda x: x[0])
            partes.append('%d en los próximos %d días; la primera, el %s (%s)' % (
                len(resto), dias, DIAS[f0.weekday()], proys([e0])))
    return 'Entregas: %s.' % _lista_y(partes)


_TAREA = re.compile(r'(?:Y )?[Ll]o que me dijiste en el cierre del día: tu primera tarea de hoy es ([^.]+)\.')


def tarea_corta(texto):
    """De la frase de entregas saca la "primera tarea" del cierre del día -> "Tu primera tarea de hoy: X." o ''."""
    m = _TAREA.search(str(texto or ''))
    return ('Tu primera tarea de hoy: %s.' % m.group(1).strip()) if m else ''


# ------------------------------------------------------------------ una vez al día
def cargar(ruta=None):
    try:
        with open(ruta or ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def ya_hecho(hoy, ruta=None):
    return cargar(ruta).get('dia') == hoy.isoformat()


def marcar(hoy, como, ruta=None):
    d = {'dia': hoy.isoformat(), 'como': como, 't': time.strftime('%H:%M')}
    try:
        import archivo_seguro
        archivo_seguro.escribir_json(ruta or ARCHIVO, d)
    except Exception:
        try:
            os.makedirs(os.path.dirname(ruta or ARCHIVO), exist_ok=True)
            with open(ruta or ARCHIVO, 'w', encoding='utf-8') as f:
                json.dump(d, f, ensure_ascii=False)
        except Exception:
            pass


def _hm(v, defecto):
    try:
        if isinstance(v, (int, float)):
            return int(v), 0
        h, _, m = str(v).strip().partition(':')
        return int(h), int(m or 0)
    except Exception:
        return defecto


def en_ventana(ahora_dt, cfg):
    d = _hm(cfg('resumen_manana_desde', '05:00'), (5, 0))
    h = _hm(cfg('resumen_manana_hasta', '12:00'), (12, 0))
    m = ahora_dt.hour * 60 + ahora_dt.minute
    return d[0] * 60 + d[1] <= m < h[0] * 60 + h[1]


# ------------------------------------------------------------------ momentos (puro: la prueba usa relojes falsos)
class Momentos:
    """Decide cuándo toca. observar(...) -> None | 'luz' | 'claude' | 'pc' (el primero que pase)."""

    def __init__(self, inicio=None):
        self.inicio = inicio or time.time()
        self.luz_fin = 0.0
        self.ausente = None          # None = sin decidir (primera vuelta)
        self.orden_vista = 0.0

    def observar(self, ahora, ventana, cfg, inact=None, amanecer_fin=0.0, luces_prendidas=None, t_orden=0.0):
        hoy = dt.date.fromtimestamp(ahora)
        if self.ausente is None:
            ini = dt.datetime.fromtimestamp(self.inicio)
            # Claudia arrancó hoy desde las 3 AM (PC recién prendido): la primera vez que lo uses cuenta
            self.ausente = ini.date() == hoy and ini.hour >= 3
        aus_s = float(cfg('resumen_manana_ausencia_min', 120) or 120) * 60
        if inact is not None and inact >= aus_s:
            self.ausente = True
        if amanecer_fin:
            self.luz_fin = float(amanecer_fin)
        if not ventana:
            if inact is not None and inact < 30:
                self.ausente = False
            self.luz_fin = 0.0
            self.orden_vista = max(self.orden_vista, t_orden or 0.0)
            return None
        if self.luz_fin and ahora >= self.luz_fin and cfg('resumen_manana_luz', True):
            fin, self.luz_fin = self.luz_fin, 0.0
            if luces_prendidas is not False and ahora - fin < 1800:
                return 'luz'
        if (t_orden and t_orden > self.orden_vista and dt.date.fromtimestamp(t_orden) == hoy
                and cfg('resumen_manana_claude', True)):
            self.orden_vista = t_orden
            return 'claude'
        if self.ausente and inact is not None and inact < 30 and cfg('resumen_manana_pc', True):
            self.ausente = False
            return 'pc'
        return None


# ------------------------------------------------------------------ enganche con funciones_dia (cada vuelta)
def _ocupado(fd):
    try:
        if fd._en_juego() or fd._transmitiendo() or fd._a_distancia() or fd.concentrado():
            return True
    except Exception:
        return True
    try:
        return bool(fd.j._en_reunion())
    except Exception:
        return False


def _ruta(fd):
    r = getattr(fd, 'resumen_manana_ruta', None)
    if r:
        return r
    if getattr(getattr(fd, 'J', None), 'EN_PRUEBA', False):      # pruebas (prueba_rutina...): nunca memoria\
        return os.path.join(BASE, 'tmp', 'prueba_resumen_manana', 'desde_pruebas.json')
    return ARCHIVO


def _inactivo():
    try:
        import volviste
        return volviste.inactivo_s()
    except Exception:
        return None


def tick(fd, ahora):
    """Cada ~5 s (funciones_dia._vuelta_dia_1211)."""
    if not fd.cfg('resumen_manana', True):
        return
    if ahora < getattr(fd, '_prox_resumen_m', 0.0):
        return
    fd._prox_resumen_m = ahora + 5
    if getattr(fd.J, 'EN_PRUEBA', False) and not getattr(fd, 'resumen_manana_en_prueba', False):
        return
    ahora_dt = dt.datetime.fromtimestamp(ahora)
    hoy = ahora_dt.date()
    ruta = _ruta(fd)
    if ya_hecho(hoy, ruta):
        fd._resumen_m_pend = None
        return
    mo = getattr(fd, '_resumen_m_mom', None)
    if mo is None:
        mo = fd._resumen_m_mom = Momentos(getattr(fd, '_inicio', None))
    am_fin, prendidas = 0.0, None
    lp_mod = getattr(fd.J, 'luces_pieza', None)
    lp = getattr(lp_mod, '_ACTUAL', None) if lp_mod is not None else None
    if lp is not None and getattr(lp, 'efecto', '') == 'amanecer':
        am_fin = float(getattr(lp, '_am_fin', 0.0) or 0.0)
    if lp is not None:
        prendidas = (getattr(lp, 'estado', None) or {}).get('prendida')
    try:
        t_orden = float((getattr(fd.j, 'ultima_orden', None) or ('', 0.0))[1] or 0.0)
    except Exception:
        t_orden = 0.0
    inact = getattr(fd, 'resumen_manana_inactivo', _inactivo)()
    como = mo.observar(ahora, en_ventana(ahora_dt, fd.cfg), fd.cfg, inact, am_fin, prendidas, t_orden)
    if como and not getattr(fd, '_resumen_m_pend', None):
        fd._resumen_m_pend = (como, ahora)
        fd.log('Resumen de la mañana: toca (%s)' % como, 'g')
    pend = getattr(fd, '_resumen_m_pend', None)
    if not pend:
        return
    como, t0 = pend
    if ahora - t0 > PEND_VENCE_S:
        fd.log('Resumen de la mañana: no hubo momento libre (%s), lo dejo' % como, 'g')
        fd._resumen_m_pend = None
        return
    if ahora - t0 < ESPERA_S.get(como, 10) or _ocupado(fd):
        return
    if fd._durmiendo():
        if como in ('luz', 'pc'):
            try:
                fd.J.salir_espera('resumen de la mañana')
            except Exception:
                pass
        return
    if not fd._libre() or getattr(fd.j, 'pc_pendiente', None) is not None:
        return
    fd._resumen_m_pend = None
    o = getattr(fd, '_volviste_obj', None)          # que "¡Volviste!" no salude encima
    if o is not None:
        try:
            o.saludado(ahora)
        except Exception:
            pass
    fd.log('Resumen de la mañana: lo digo (%s)' % como, 'g')
    marcar(hoy, como, ruta)
    import threading
    threading.Thread(target=fd._rutina_manana, kwargs={'modo': 'auto'}, daemon=True, name='resumen_manana').start()
