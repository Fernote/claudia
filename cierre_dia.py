"""Cierre del día (12-11, idea 35; TODO LOCAL: 0 tokens).

Al terminar la jornada (fin de `horas_laboral`, solo días hábiles, una vez al día, si trabajaste >= 30 min, con el PC
en uso y sin juego / transmisión / reunión) Claude ofrece: "Terminó tu jornada. ¿Hacemos el cierre del día?".
Por voz cualquier momento: "Claude, cierra mi día", "cierre del día", "¿cómo me fue hoy en el trabajo?".
El cierre dice (máx. ~5 frases; el detalle va al globo/historial y al celular):
 - qué hiciste: horas de trabajo de hoy por proyecto (horas.py);
 - qué quedó: encargos pendientes de los próximos 7 días (las mismas de encargos / dia_a_dia);
 - reuniones del próximo día hábil (calendario.py, solo lectura);
 - "¿Cuál es tu primera tarea mañana?" -> la guarda (memoria\\cierre_dia.json) y se la recuerda en el resumen de la
 mañana del próximo día hábil (funciones_dia: aviso diario de encargos o "buenos días"; si no hubo resumen, sola
 desde las 10:30 cuando Claude esté libre).
Config "cierre_dia" (true), "cierre_dia_hasta_min" (120: minutos tras el fin de jornada en que se ofrece).
Engancha con funciones_dia.py: _cierre_dia (voz), responder (pc_pendiente 'cierre_dia'), tick y frase_manana.
Detalle: docs\\HISTORIAL_TECNICO.md "Cierre del día (12-11)".
"""
import datetime as dt
import json
import os
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
ARCHIVO = os.path.join(BASE, 'memoria', 'cierre_dia.json')
VENTANA_RESP_S = 120                 # segundos para contestar "¿Hacemos el cierre?" / "¿Cuál es tu primera tarea?"
MIN_TRABAJO_S = 1800                 # para ofrecerlo solo: al menos 30 min de trabajo registrados hoy
INACTIVO_MAX_S = 300                 # PC "en uso": tocado en los últimos 5 min
DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
LABORAL_DEF = {'dias': [0, 1, 2, 3, 4], 'desde': '09:00', 'hasta': '18:00'}

OFRECER = 'Terminó tu jornada. ¿Hacemos el cierre del día?'
TXT_APAGADO = 'El cierre del día está apagado en la configuración.'


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')      # ñ -> n
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ voz
_VOZ = re.compile(
    r'\b(?:'
    r'(?:cierra|cierrame|cerremos|cerrar|cierre|cierro) (?:mi|el|la) (?:dia|jornada)(?: de (?:hoy|trabajo))?|'
    r'(?:cierra|cierrame|cerremos|cerrar|cierro) jornada|'          # 26-11: "cierra jornada" (Whisper sin "la")
    r'(?:hagamos |haz |hacer |dame |quiero )?(?:el |mi )?cierre (?:del|de mi|de la|de) (?:dia|jornada)|'
    r'como me (?:fue|ha ido) (?:hoy )?en (?:el trabajo|la pega)(?: hoy)?|'
    r'como me fue (?:hoy )?trabajando(?: hoy)?'
    r')\b')


def entender(t):
    """True si pide el cierre del día. No toma "resumen de mi día" (mi_dia.py), "cierra el historial", "¿cómo me fue
 este mes?" (wrapped) ni "cierra Discord"."""
    n = normalizar(t)
    n = re.sub(r'^(?:oye |hey )?claude\s+', '', n)
    if not n or len(n.split()) > 14:
        return False
    return bool(_VOZ.search(n))


# ------------------------------------------------------------------ respuesta a "¿Cuál es tu primera tarea mañana?"
_NO_TAREA = re.compile(r'^(?:no|nop|no se|no lo se|nada|ninguna|todavia no (?:se|lo se)|aun no (?:se|lo se)|'
                       r'despues te digo|despues|luego|mas tarde|manana veo|manana lo veo|ni idea|no tengo|'
                       r'no gracias|dejalo|olvidalo|cancela|no importa|nada todavia|ninguna todavia)$')
_ORDEN_NUEVA = re.compile(r'^(?:abre|cierra|apaga|prende|pon(?:me)? (?:musica|la cancion|un video|youtube)|'
                          r'reproduce|busca|pausa|detente|para|sube|baja|silencia|minimiza|maximiza|'
                          r'que hora|cuantas horas)\b')
_PREF_TAREA = re.compile(
    r'(?i)^\s*(?:(?:mi |la )?primera tarea(?: de)?(?: ma[nñ]ana| del? \w+)?\s*(?:va a ser|ser[aá]|es)|'
    r'lo primero(?: que (?:voy a hacer|har[eé]))?\s*(?:va a ser|ser[aá]|es)|'
    r'primero\s*(?:voy a|tengo que|debo|quiero)?|ma[nñ]ana\s*(?:voy a|tengo que|debo|quiero)?|'
    r'voy a|tengo que|debo|quiero|anota(?:lo)?(?: que)?)\s*[:,.]?\s*')


def respuesta_tarea(texto):
    """('no', None) | ('tarea', texto) | ('otra', None) = era otra orden."""
    n = normalizar(texto)
    n = re.sub(r'^(?:claude|claudia)\s+', '', n)
    if not n:
        return ('no', None)
    if _NO_TAREA.match(n):
        return ('no', None)
    if _ORDEN_NUEVA.match(n):
        return ('otra', None)
    tarea = re.sub(r'(?i)^\s*(?:claude|claudia)[,\s]+', '', str(texto or '')).strip()
    for _ in range(2):
        tarea = _PREF_TAREA.sub('', tarea, count=1).strip(' .,:;¡!¿?"\'')
    if len(normalizar(tarea)) < 3:
        return ('no', None)
    return ('tarea', tarea[:1].upper() + tarea[1:150])


# ------------------------------------------------------------------ fechas
def _hm(s, d):
    try:
        h, m = str(s).split(':')
        return int(h) * 60 + int(m)
    except Exception:
        return d


def es_laboral(f, laboral=None, feriados=()):
    lab = dict(LABORAL_DEF, **(laboral or {}))
    if f.weekday() not in set(lab.get('dias') or []):
        return False
    try:
        import dia_a_dia
        return not dia_a_dia.es_feriado(f, feriados)
    except Exception:
        return True


def siguiente_habil(hoy, laboral=None, feriados=()):
    f = hoy + dt.timedelta(days=1)
    for _ in range(14):
        if es_laboral(f, laboral, feriados):
            return f
        f += dt.timedelta(days=1)
    return hoy + dt.timedelta(days=1)


def dia_dicho(f, hoy):
    if f == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el %s' % DIAS[f.weekday()]


# ------------------------------------------------------------------ armar (puro: lo usan las pruebas)
def _s(n):
    return '' if n == 1 else 's'


def _lista_es(partes):
    partes = [p for p in partes if p]
    if not partes:
        return ''
    return partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' y ' + partes[-1]


def dur(seg):
    """Duración redondeada para decirla: '25 minutos', '1 hora', '2 horas y media'."""
    seg = float(seg or 0)
    if seg < 55 * 60:
        m = max(5, int(round(seg / 300.0)) * 5)
        return '%d minutos' % m
    medias = int(round(seg / 1800.0))
    h, media = divmod(medias, 2)
    t = '%d hora%s' % (h, _s(h))
    return t + ' y media' if media else t


def _corto(t, maximo=50):
    t = re.sub(r'\s+', ' ', str(t or '')).strip()
    if len(t) <= maximo:
        return t
    return t[:maximo].rsplit(' ', 1)[0].rstrip(' ,;:-+') + '...'


def encargos_proximas(encargos, hoy, dias=7):
    """Pendientes desde hace 3 días (atrasadas) hasta hoy + dias, en orden."""
    out = []
    for e in encargos or []:
        if not isinstance(e, dict) or e.get('estado', 'pendiente') != 'pendiente':
            continue
        try:
            f = dt.date.fromisoformat(str(e.get('fecha'))[:10])
        except Exception:
            continue
        if hoy - dt.timedelta(days=3) <= f <= hoy + dt.timedelta(days=dias):
            out.append((f, e))
    out.sort(key=lambda x: (x[0], x[1].get('hora') or '', x[1].get('proyecto') or ''))
    return out


def _nombre_encargo(e, corto_f=None):
    p = e.get('proyecto') or ''
    pc = corto_f(p) if (corto_f and p) else p
    ent = _corto(e.get('entregable'), 45)
    if not pc or normalizar(pc) in normalizar(ent):
        return ent or pc
    return '%s de %s' % (ent, pc)


def _cuando_encargo(f, hoy):
    if f < hoy:
        return 'atrasada'
    if f == hoy:
        return 'hoy'
    if f == hoy + dt.timedelta(days=1):
        return 'mañana'
    return 'el %s' % DIAS[f.weekday()]


def _hora_ev(e):
    i = e.get('inicio')
    if isinstance(i, dt.datetime):
        return i.hour, i.minute
    try:
        h, m = str(e.get('hora_inicio') or '').split(':')[:2]
        return int(h), int(m)
    except Exception:
        return None


def _hora_hablada(e):
    hm = _hora_ev(e)
    if not hm:
        return ''
    h, m = hm
    base = 'a la una' if h == 1 else 'a las %d' % h
    if m == 0:
        return base
    if m == 30:
        return base + ' y media'
    return '%s:%02d' % (base, m)


def armar(hoy, tot=None, encargos=None, eventos=None, dia_sig=None, corto_f=None, cal_ok=True):
    """{'voz': frases + la pregunta, 'detalle': texto largo, 'para': fecha de la "primera tarea"}.
 tot = horas.Registro.totales(hoy, hoy) o None; encargos = Encargos.datos()['encargos']; eventos = reuniones del
 día siguiente hábil (calendario.reuniones(dia_sig)); cal_ok False = sin calendario conectado."""
    dia_sig = dia_sig or (hoy + dt.timedelta(days=1))
    cuando = dia_dicho(dia_sig, hoy)
    voz, det = [], ['CIERRE DEL DÍA (%s %d/%d)' % (DIAS[hoy.weekday()], hoy.day, hoy.month)]
    # --- qué hiciste
    if tot is not None:
        trab = float(tot.get('trabajo') or 0)
        ext = float(tot.get('extra') or 0)
        pr = sorted(((p, s) for p, s in (tot.get('proyectos') or {}).items() if s >= 60), key=lambda x: -x[1])
        if trab >= 300:
            t = 'Hoy trabajaste %s' % dur(trab)
            nombrar = [(p, s) for p, s in pr if s >= 900][:3]
            if nombrar and not (len(nombrar) == 1 and len(pr) == 1):
                t += ': ' + _lista_es(['%s en %s' % (dur(s), corto_f(p) if corto_f else p) for p, s in nombrar])
            elif nombrar:
                t += ', todo en %s' % (corto_f(nombrar[0][0]) if corto_f else nombrar[0][0])
            if ext >= 1800:
                t += '; de eso, %s fue extra' % dur(ext)
            voz.append(t + '.')
            det.append('Horas de hoy: %s de trabajo%s.' % (dur(trab), (', %s extra' % dur(ext)) if ext >= 60 else ''))
            for p, s in pr[:10]:
                det.append('  %s: %s' % (corto_f(p) if corto_f else p, dur(s)))
        else:
            voz.append('Hoy casi no registré horas de trabajo.')
            det.append('Horas de hoy: casi nada registrado.')
    # --- qué quedó
    prox = encargos_proximas(encargos, hoy)
    if encargos is not None:
        if prox:
            partes = ['%s %s' % (_nombre_encargo(e, corto_f), _cuando_encargo(f, hoy)) for f, e in prox[:2]]
            t = 'Queda pendiente: %s' % _lista_es(partes)
            if len(prox) > 2:
                t += ', y %d más en los próximos días' % (len(prox) - 2)
            voz.append(t + '.')
            det.append('Encargos próximas (%d):' % len(prox))
            for f, e in prox:
                det.append('  %s %d/%d%s: %s%s' % (DIAS[f.weekday()].capitalize(), f.day, f.month,
                                                   ' %s' % e['hora'] if e.get('hora') else '', _nombre_encargo(e, corto_f),
                                                   ' (atrasada)' if f < hoy else ''))
        else:
            voz.append('No tienes encargos en los próximos 7 días.')
            det.append('Encargos próximas: ninguna en 7 días.')
    # --- reuniones del próximo día hábil
    if eventos is None or not cal_ok:
        det.append('Reuniones de %s: no tengo tu calendario conectado.' % cuando)
    else:
        reus = [e for e in eventos if isinstance(e, dict) and not e.get('todo_el_dia') and not e.get('cancelado')]
        reus.sort(key=lambda e: _hora_ev(e) or (0, 0))
        if not reus:
            voz.append('%s no tienes reuniones.' % cuando.capitalize())
            det.append('Reuniones de %s: ninguna.' % cuando)
        else:
            partes = ['%s %s' % (_hora_hablada(e), _corto(e.get('titulo'), 40)) for e in reus[:3]]
            t = '%s tienes %s: %s' % (cuando.capitalize(), 'una reunión' if len(reus) == 1 else
                                      '%d reuniones' % len(reus), _lista_es([p.strip() for p in partes]))
            if len(reus) > 3:
                t += ', y %d más' % (len(reus) - 3)
            voz.append(t + '.')
            det.append('Reuniones de %s (%d):' % (cuando, len(reus)))
            for e in reus:
                hm = _hora_ev(e)
                det.append('  %s %s' % ('%02d:%02d' % hm if hm else '', _corto(e.get('titulo'), 70)))
    pregunta = '¿Cuál es tu primera tarea %s?' % cuando
    voz.append(pregunta)
    return {'voz': ' '.join(voz), 'detalle': '\n'.join(det), 'para': dia_sig, 'pregunta': pregunta}


# ------------------------------------------------------------------ cuándo ofrecerlo solo
def toca_ofrecer(ahora, est, laboral=None, feriados=(), trabajo_s=0.0, hasta_min=120):
    """True si toca ofrecer el cierre: día hábil, entre el fin de la jornada y hasta_min después, una vez al día,
 con al menos MIN_TRABAJO_S de trabajo registrado hoy."""
    hoy = ahora.date()
    if not es_laboral(hoy, laboral, feriados):
        return False
    if (est or {}).get('ofrecido') == hoy.isoformat() or (est or {}).get('hecho') == hoy.isoformat():
        return False
    lab = dict(LABORAL_DEF, **(laboral or {}))
    fin = _hm(lab.get('hasta'), 1080)
    m = ahora.hour * 60 + ahora.minute
    if not (fin <= m < fin + int(hasta_min or 120)):
        return False
    return float(trabajo_s or 0) >= MIN_TRABAJO_S


def frase_tarea(est, hoy, marcar=True):
    """"Tu primera tarea de hoy..." si hay una guardada para hoy y no se dijo. marcar=True la deja como dicha."""
    t = (est or {}).get('tarea') or {}
    if not t or t.get('dicha') or t.get('para') != hoy.isoformat() or not t.get('texto'):
        return ''
    if marcar:
        t['dicha'] = True
    return 'Y lo que me dijiste en el cierre del día: tu primera tarea de hoy es %s.' % t['texto'].rstrip('.')


def guardar_tarea(est, texto, para, hoy):
    est['tarea'] = {'texto': texto, 'para': para.isoformat(), 'guardada': hoy.isoformat(), 'dicha': False}
    return est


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
    except Exception:
        pass


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
def _ruta(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return os.path.join(getattr(fd.J, 'BASE', BASE), 'tmp', 'prueba_cierre_dia', 'cierre_dia.json')
    return ARCHIVO


def _feriados(fd):
    return list(fd.cfg('feriados_extra', []) or []) + list(fd.cfg('horas_feriados', []) or [])


def datos(fd, ahora=None):
    """armar() con los datos reales: horas de hoy, encargos y calendario del próximo día hábil."""
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    dia_sig = siguiente_habil(hoy, fd.cfg('horas_laboral', None), _feriados(fd))
    tot, ents, eventos, cal_ok, alias = None, None, None, False, None
    try:
        import horas
        if fd.cfg('horas', True):
            reg = fd._hor()
            tot = reg.totales(hoy, hoy)
            alias = reg.lista()
    except Exception as e:
        fd.log('Cierre del día: horas (%s)' % str(e)[:100], 'a')
    try:
        if fd.cfg('encargos', True):
            obj = fd._ent()
            if obj is not None:
                ents = [e for e in ((obj.datos(ahora) or {}).get('encargos') or []) if isinstance(e, dict)]
    except Exception as e:
        fd.log('Cierre del día: encargos (%s)' % str(e)[:100], 'a')
    cal = getattr(fd.J, 'calendario', None)
    try:
        if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
            eventos = cal.reuniones(dia_sig)
            cal_ok = True
    except Exception as e:
        fd.log('Cierre del día: calendario (%s)' % str(e)[:100], 'a')
    corto_f = None
    if alias:
        try:
            import semaforo
            corto_f = lambda p: semaforo.corto(p, alias)
        except Exception:
            corto_f = None
    return armar(hoy, tot, ents, eventos, dia_sig, corto_f=corto_f, cal_ok=cal_ok)


def _detalle(fd, r):
    texto = r['voz'] + '\n\n' + r['detalle']
    hist = getattr(fd.J, 'historial_agregar', None)
    try:
        if hist is not None:
            hist('aviso', texto)
    except Exception:
        pass
    try:
        fd._aviso_celular(texto)
    except Exception:
        pass


def hacer_cierre(fd, ahora=None):
    """Arma el cierre, deja la pregunta pendiente y devuelve la frase (para _en_hilo, que la dice)."""
    try:
        r = datos(fd, ahora)
    except Exception as e:
        fd.log('Cierre del día: %s' % str(e)[:120], 'a')
        return 'No pude armar el cierre del día.'
    try:                                       # 02-12 (estiramientos.py): cuántos estiramientos hizo y se saltó hoy
        import estiramientos
        est = estiramientos.EST
        txt = est.texto_cierre() if est is not None else ''
        if txt:
            r['detalle'] = (r['detalle'] + '\n' + txt).strip()
            p = r.get('pregunta') or ''
            if p and r['voz'].endswith(p):
                r['voz'] = r['voz'][:-len(p)].rstrip() + ' ' + txt + ' ' + p
            else:
                r['voz'] = r['voz'] + ' ' + txt
    except Exception as e:
        fd.log('Cierre del día: estiramientos (%s)' % str(e)[:100], 'a')
    _detalle(fd, r)
    ruta = _ruta(fd)
    est = cargar(ruta)
    est['hecho'] = (ahora or dt.datetime.now()).date().isoformat()
    guardar(est, ruta)
    fd.j.pc_pendiente = ('cierre_dia', 'tarea', time.time(), r['para'].isoformat())
    fd.log('Cierre del día: "%s"' % r['voz'][:160], 'g')
    return r['voz']


def voz(fd, t):
    if not entender(t):
        return False
    fd.log('Cierre del día: pedido por voz', 'g')
    if not fd.cfg('cierre_dia', True):
        fd.decir(TXT_APAGADO)
        return True
    fd._en_hilo(lambda: hacer_cierre(fd))
    return True


def responder(fd, texto):
    """Respuesta a "¿Hacemos el cierre del día?" o "¿Cuál es tu primera tarea mañana?" (pc_pendiente 'cierre_dia')."""
    pend = getattr(fd.j, 'pc_pendiente', None)
    if not isinstance(pend, tuple) or len(pend) < 3 or pend[0] != 'cierre_dia':
        return False
    if time.time() - pend[2] > VENTANA_RESP_S:
        fd.j.pc_pendiente = None
        return False
    etapa = pend[1]
    if etapa == 'ofrecer':
        n = fd.J.normalizar(texto)
        si_no = fd.J.si_no
        es_si = si_no.si(n, r'si|sip|dale|hagamoslo|hazlo|claro|obvio|de una|ya po|bueno|cierralo|cuentame',
                         corto=r'ya|ok|okey|bueno', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|despues|ahora no|luego|otro dia|nada|hoy no',
                                       max_palabras=5)
        fd.j.pc_pendiente = None
        if es_si:
            fd._en_hilo(lambda: hacer_cierre(fd))
            return True
        if es_no:
            fd.decir('Ok. Si quieres después, dime "Claude, cierra mi día". ¡Buen descanso!', recordar=False)
            return True
        return False
    if etapa == 'tarea':
        tipo, tarea = respuesta_tarea(texto)
        if tipo == 'otra':
            fd.j.pc_pendiente = None
            return False
        fd.j.pc_pendiente = None
        if tipo == 'no':
            fd.decir('Ok, sin tarea anotada. ¡Buen descanso!', recordar=False)
            return True
        try:
            para = dt.date.fromisoformat(pend[3]) if len(pend) > 3 else dt.date.today() + dt.timedelta(days=1)
        except Exception:
            para = dt.date.today() + dt.timedelta(days=1)
        ruta = _ruta(fd)
        est = guardar_tarea(cargar(ruta), tarea, para, dt.date.today())
        guardar(est, ruta)
        fd.log('Cierre del día: primera tarea para %s = "%s"' % (para.isoformat(), tarea[:80]), 'g')
        fd.decir('Anotado: %s te recuerdo que lo primero es %s. ¡Buen descanso!'
                 % (dia_dicho(para, dt.date.today()), tarea[:1].lower() + tarea[1:].rstrip('.')), recordar=False)
        return True
    fd.j.pc_pendiente = None
    return False


def frase_manana(fd, hoy=None):
    """La "primera tarea" para el resumen de la mañana ('' si no hay); la marca como dicha."""
    if not fd.cfg('cierre_dia', True):
        return ''
    hoy = hoy or dt.date.today()
    ruta = _ruta(fd)
    est = cargar(ruta)
    f = frase_tarea(est, hoy)
    if f:
        guardar(est, ruta)
        fd.log('Cierre del día: recordé la primera tarea', 'g')
    return f


def _ocupado(fd):
    try:
        if fd._en_juego() or fd._transmitiendo() or fd._durmiendo() or fd._a_distancia():
            return True
    except Exception:
        return True
    try:
        if fd.j._en_reunion():
            return True
    except Exception:
        pass
    return False


def tick(fd, ahora):
    """Cada minuto: ofrece el cierre al terminar la jornada y, desde las 10:30, recuerda la primera tarea si el
 resumen de la mañana no lo hizo."""
    if not fd.cfg('cierre_dia', True):
        return
    if ahora < getattr(fd, '_prox_cierre', 0.0):
        return
    fd._prox_cierre = ahora + 60
    if getattr(fd.J, 'EN_PRUEBA', False) and not getattr(fd, 'cierre_en_prueba', False):
        return
    sin_pega = getattr(fd, '_sin_pega', None)           # 21-11 (finde_sin_pega.py): el finde, nada de cierre ni
    if sin_pega is not None and sin_pega('cierre_dia', ahora):     # "primera tarea" (queda para el lunes)
        return
    ahora_dt = dt.datetime.fromtimestamp(ahora)
    ruta = _ruta(fd)
    est = cargar(ruta)
    # recordatorio de respaldo (sin resumen de la mañana): desde las 10:30, una vez, con Claude libre
    if (ahora_dt.hour * 60 + ahora_dt.minute >= 630 and frase_tarea(est, ahora_dt.date(), marcar=False)
            and fd._libre() and not _ocupado(fd) and getattr(fd.j, 'pc_pendiente', None) is None):
        f = frase_manana(fd, ahora_dt.date())
        if f:
            fd.decir('Oye, ' + f[2:3].lower() + f[3:] if f.startswith('Y ') else f, recordar=False)
            return
    trabajo = 0.0
    try:
        if fd.cfg('horas', True):
            trabajo = float(fd._hor().totales(ahora_dt.date(), ahora_dt.date()).get('trabajo') or 0)
    except Exception:
        trabajo = 0.0
    if not toca_ofrecer(ahora_dt, est, fd.cfg('horas_laboral', None), _feriados(fd), trabajo,
                        fd.cfg('cierre_dia_hasta_min', 120)):
        return
    try:
        import horas
        if horas.segundos_inactivo() > INACTIVO_MAX_S:
            return
    except Exception:
        pass
    if _ocupado(fd) or not fd._libre() or getattr(fd.j, 'pc_pendiente', None) is not None:
        return
    est['ofrecido'] = ahora_dt.date().isoformat()
    guardar(est, ruta)
    fd.log('Cierre del día: lo ofrezco', 'g')
    fd.j.pc_pendiente = ('cierre_dia', 'ofrecer', time.time())
    fd.decir(OFRECER, recordar=False)
