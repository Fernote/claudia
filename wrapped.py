# -*- coding: utf-8 -*-
"""Claude Wrapped del mes (12-11). TODO LOCAL, 0 tokens.

Resumen del mes estilo "Spotify Wrapped", contado con la personalidad del personaje. Solo usa datos que Claude YA guarda
(si algo no está, no se dice; nunca inventa):
 - horas.py (memoria\\horas\\AAAA-MM.jsonl): horas de trabajo, extra, proyectos, días trabajados, juegos (y LoL)
 y ocio (filas k/w, sin títulos de ventanas).
 - diario_claude eventos (memoria\\diario_claude\\eventos.jsonl, solo guarda 14 días): canciones que sonaron, partidas
 del LoL ganadas/perdidas, toques y celebraciones. Por eso este módulo los va CONSOLIDANDO cada día en
 memoria\\wrapped\\AAAA-MM.json (conteos del mes, sin frases), para no perder el mes entero.
 - palabras japonesas: la del día (memoria\\palabra_dia.json, se anota cada día en el mismo AAAA-MM.json) y las que
 quedaron escritas en el diario de Claude ("Palabra japonesa del día: kana (romaji)").
 - encargos cumplidas: memoria\\encargos_manual.json (correcciones tipo "entregado" del mes).
 - diario de Claude: cuántas páginas escribió ese mes. Charla: cuántas veces le hablaste (historial_chat.jsonl, rol
 "tu"; solo se cuentan, nunca se copian frases).
Voz (funciones_dia._wrapped_voz): "Claude, mi resumen del mes", "¿cómo me fue este mes?", "Claude wrapped",
"... del mes pasado"; "muéstramelo" / "muéstrame mi resumen del mes" abre la página (nunca transmitiendo).
Página: informes\\wrapped_AAAA-MM.html (local, sin librerías externas). Automático: el día 1 (hasta el día
"wrapped_auto_hasta_dia") tras la primera charla ofrece "¿Te cuento tu resumen del mes?" (1 vez por mes).
Config: "wrapped" (true), "wrapped_auto" (true). Detalle: docs\\HISTORIAL_TECNICO.md "Claude Wrapped del mes (12-11)".
"""
import datetime as dt
import html
import json
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria', 'wrapped')
INFORMES = os.path.join(BASE, 'informes')
_lock = threading.Lock()

MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']
SENOR = {'claude', 'claude'}
SEP = '␟'                     # separa título y artista en las claves de canciones


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _leer_json(ruta, defecto=None):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def _guardar_json(ruta, d):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    import archivo_seguro               # 26-11: guardado seguro
    archivo_seguro.escribir_json(ruta, d, ensure_ascii=False, indent=1)


# ------------------------------------------------------------------ meses
def clave_mes(y, m):
    return '%04d-%02d' % (y, m)


def mes_anterior(hoy):
    p = hoy.replace(day=1) - dt.timedelta(days=1)
    return p.year, p.month


def rango_mes(y, m, hoy):
    """(desde, hasta, parcial): hasta = fin de mes, o hoy si es el mes en curso."""
    desde = dt.date(y, m, 1)
    fin = (desde + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    if fin >= hoy:
        return desde, hoy, True
    return desde, fin, False


def mes_pedido(cual, hoy, dias_mes_pasado=2):
    """'pasado' -> el mes anterior; 'este' -> el actual; 'mes' -> el actual, salvo los primeros días del mes
 (hasta `dias_mes_pasado`), en que "mi resumen del mes" es el que recién terminó."""
    if cual == 'pasado' or (cual == 'mes' and hoy.day <= dias_mes_pasado):
        return mes_anterior(hoy)
    return hoy.year, hoy.month


# ------------------------------------------------------------------ consolidar (eventos de 14 días -> conteos del mes)
def _vacio_mes():
    return {'dias': [], 'canciones': {}, 'artistas': {}, 'partidas': {'v': 0, 'd': 0}, 'toques': 0,
            'celebraciones': 0, 'palabras': {}}


def _ruta_mes(clave, carpeta=None):
    return os.path.join(carpeta or CARPETA, '%s.json' % clave)


def cargar_mes(clave, carpeta=None):
    d = _leer_json(_ruta_mes(clave, carpeta), None)
    base = _vacio_mes()
    if isinstance(d, dict):
        base.update(d)
    return base


def _sumar(acum, eventos_dia):
    for e in eventos_dia:
        t = e.get('tipo')
        if t == 'cancion':
            tit = str(e.get('titulo') or '').strip()[:80]
            art = str(e.get('artista') or '').strip()[:60]
            if not tit:
                continue
            k = tit + SEP + art
            acum['canciones'][k] = acum['canciones'].get(k, 0) + 1
            if art:
                acum['artistas'][art] = acum['artistas'].get(art, 0) + 1
        elif t == 'partida' and e.get('r') in ('v', 'd'):
            acum['partidas'][e['r']] = acum['partidas'].get(e['r'], 0) + 1
        elif t == 'toque':
            acum['toques'] = acum.get('toques', 0) + 1
        elif t == 'celebracion' and e.get('tam') != 'chico':      # el confeti chico es el de las victorias del LoL
            acum['celebraciones'] = acum.get('celebraciones', 0) + 1


def _eventos_por_dia(ev_carpeta=None):
    import diario_claude
    ruta = os.path.join(ev_carpeta or diario_claude.CARPETA, 'eventos.jsonl')
    por = {}
    try:
        with open(ruta, encoding='utf-8') as f:
            for linea in f:
                try:
                    e = json.loads(linea)
                except ValueError:
                    continue
                d = str(e.get('d') or '')
                if re.match(r'^\d{4}-\d{2}-\d{2}$', d):
                    por.setdefault(d, []).append(e)
    except OSError:
        pass
    return por


def consolidar(hoy=None, ev_carpeta=None, carpeta=None, palabra_ruta=None):
    """Pasa a memoria\\wrapped\\AAAA-MM.json los días ya terminados (antes de hoy) que aún no estaban, y anota la
 palabra japonesa del día. Idempotente (cada día se suma una sola vez). Devuelve cuántos días sumó."""
    hoy = hoy or dt.date.today()
    iso_hoy = hoy.isoformat()
    sumados = 0
    with _lock:
        por = _eventos_por_dia(ev_carpeta)
        meses = {}
        for d in sorted(por):
            if d >= iso_hoy:
                continue
            k = d[:7]
            if k not in meses:
                meses[k] = cargar_mes(k, carpeta)
            if d in meses[k]['dias']:
                continue
            _sumar(meses[k], por[d])
            meses[k]['dias'].append(d)
            sumados += 1
        # palabra del día (palabra_dia.json solo recuerda la de hoy: se anota cada vez que pasa por aquí)
        pal = _leer_json(palabra_ruta or os.path.join(BASE, 'memoria', 'palabra_dia.json'), {}) or {}
        dia_p, clave_p = str(pal.get('dia') or ''), str(pal.get('clave') or '')
        if re.match(r'^\d{4}-\d{2}-\d{2}$', dia_p) and clave_p and pal.get('dicha'):
            k = dia_p[:7]
            if k not in meses:
                meses[k] = cargar_mes(k, carpeta)
            if meses[k]['palabras'].get(dia_p) != clave_p:
                meses[k]['palabras'][dia_p] = clave_p
                meses[k]['_cambio'] = True
        for k, d in meses.items():
            if sumados or d.pop('_cambio', False):
                d.pop('_cambio', None)
                d['dias'] = sorted(set(d['dias']))
                _guardar_json(_ruta_mes(k, carpeta), d)
    return sumados


# ------------------------------------------------------------------ juntar los datos del mes
def _horas_mes(reg, desde, hasta):
    r = {'trabajo_s': 0, 'extra_s': 0, 'proyectos': [], 'dias_trabajo': 0, 'dia_max': None,
         'juego_s': 0, 'juegos': [], 'lol_s': 0, 'ocio_s': 0, 'ocio': []}
    if reg is None:
        return r
    import horas as H
    import mi_dia
    tot = reg.totales(desde, hasta)
    r['trabajo_s'] = int(tot.get('trabajo') or 0)
    r['extra_s'] = int(tot.get('extra') or 0)
    r['proyectos'] = [(p, s) for p, s in sorted((tot.get('proyectos') or {}).items(), key=lambda x: -x[1])
                      if p != H.SIN and s >= 600][:6]
    por_dia = {}
    for b in reg.bloques(desde, hasta):
        if b.get('c') != 'p':
            por_dia[b['fecha']] = por_dia.get(b['fecha'], 0) + int(b.get('s', 0))
    dias = {f: s for f, s in por_dia.items() if s >= 1800}
    r['dias_trabajo'] = len(dias)
    if dias:
        f = max(sorted(dias), key=lambda x: dias[x])
        r['dia_max'] = (f, dias[f])
    fs = mi_dia.filas(reg, desde, hasta)
    ju = [b for b in fs if b['tipo'] == 'juego']
    oc = [b for b in fs if b['tipo'] == 'ocio']
    r['juego_s'] = sum(int(b.get('s', 0)) for b in ju)
    r['juegos'] = [x for x in mi_dia._suma(ju, lambda b: H.nombre_juego(b.get('a'))) if x[1] >= 600][:6]
    r['lol_s'] = sum(s for n, s in mi_dia._suma(ju, lambda b: H.nombre_juego(b.get('a')))
                     if 'league' in _norm(n))
    r['ocio_s'] = sum(int(b.get('s', 0)) for b in oc)
    r['ocio'] = [x for x in mi_dia._suma(oc, mi_dia._ocio_nombre) if x[1] >= 600][:5]
    return r


def _encargos_mes(clave, ruta=None):
    d = _leer_json(ruta or os.path.join(BASE, 'memoria', 'encargos_manual.json'), {}) or {}
    out = []
    for c in d.get('correcciones') or []:
        if isinstance(c, dict) and c.get('tipo') == 'entregado' and str(c.get('t', '')).startswith(clave):
            nom = str(c.get('entregable') or '').strip()[:70]
            if nom and nom not in out:
                out.append(nom)
    return out


def _mensajes_mes(desde, hasta, archivo=None):
    archivo = archivo or os.path.join(BASE, 'memoria', 'historial_chat.jsonl')
    ini = time.mktime(desde.timetuple())
    fin = time.mktime((hasta + dt.timedelta(days=1)).timetuple())
    n, vistos = 0, set()
    for ruta in (archivo + '.1', archivo):
        try:
            with open(ruta, encoding='utf-8') as f:
                for linea in f:
                    try:
                        m = json.loads(linea)
                    except ValueError:
                        continue
                    t = float(m.get('t') or 0)
                    if m.get('rol') == 'tu' and ini <= t < fin and m.get('n') not in vistos:
                        vistos.add(m.get('n'))
                        n += 1
        except OSError:
            continue
    return n


def _diario_mes(clave, ev_carpeta=None):
    """(páginas del diario de Claude ese mes, {iso: romaji} de las palabras que quedaron escritas en él)."""
    import diario_claude
    ruta = os.path.join(ev_carpeta or diario_claude.CARPETA, '%s.md' % clave)
    try:
        with open(ruta, encoding='utf-8') as f:
            sec = diario_claude._secciones(f.read())
    except OSError:
        return 0, {}
    pal = {}
    for iso, bloque in sec.items():
        m = re.search(r'Palabra japonesa del día: [^()\n]*\(([a-zA-Z\' -]+)\)', bloque)
        if m:
            pal[iso] = m.group(1).strip()
    return len(sec), pal


def _palabras(romajis):
    """[{kana, romaji, es}] (sin repetir) a partir de los romaji, con el banco de palabra_dia."""
    try:
        import palabra_dia
        banco = {p.get('romaji'): p for p in palabra_dia.banco()}
    except Exception:
        banco = {}
    out, vistos = [], set()
    for r in romajis:
        if not r or r in vistos:
            continue
        vistos.add(r)
        p = banco.get(r) or {}
        out.append({'romaji': r, 'kana': p.get('kana', ''), 'es': p.get('es', '')})
    return out


def datos_mes(y, m, hoy=None, reg=None, carpeta=None, ev_carpeta=None, encargos_ruta=None, historial=None,
              palabra_ruta=None):
    """Todo lo del mes (y, m) que de verdad está guardado. Consolida antes los días pendientes."""
    hoy = hoy or dt.date.today()
    clave = clave_mes(y, m)
    desde, hasta, parcial = rango_mes(y, m, hoy)
    try:
        consolidar(hoy, ev_carpeta, carpeta, palabra_ruta)
    except Exception:
        pass
    acum = cargar_mes(clave, carpeta)
    # lo de hoy (y cualquier día del mes aún no consolidado) se suma al vuelo, sin guardarlo
    por = _eventos_por_dia(ev_carpeta)
    for d in sorted(por):
        if d.startswith(clave) and d not in acum['dias'] and desde.isoformat() <= d <= hasta.isoformat():
            _sumar(acum, por[d])
    d = {'y': y, 'm': m, 'clave': clave, 'mes': MESES[m - 1], 'desde': desde, 'hasta': hasta, 'parcial': parcial}
    d.update(_horas_mes(reg, desde, hasta))
    canc = sorted(acum['canciones'].items(), key=lambda x: (-x[1], x[0]))
    d['canciones'] = [(k.split(SEP)[0], (k.split(SEP) + [''])[1], n) for k, n in canc[:8]]
    d['reproducciones'] = sum(acum['canciones'].values())
    d['canciones_distintas'] = len(acum['canciones'])
    d['artistas'] = sorted(acum['artistas'].items(), key=lambda x: (-x[1], x[0]))[:6]
    d['partidas'] = {'v': int(acum['partidas'].get('v', 0)), 'd': int(acum['partidas'].get('d', 0))}
    d['toques'] = int(acum.get('toques') or 0)
    d['celebraciones'] = int(acum.get('celebraciones') or 0)
    paginas, pal_diario = _diario_mes(clave, ev_carpeta)
    d['diario_paginas'] = paginas
    pal = dict(pal_diario)
    pal.update({k: v for k, v in (acum.get('palabras') or {}).items() if k.startswith(clave)})
    d['palabras'] = _palabras([pal[k] for k in sorted(pal)])
    d['encargos'] = _encargos_mes(clave, encargos_ruta)
    d['mensajes'] = _mensajes_mes(desde, hasta, historial)
    return d


def hay_algo(d):
    return bool(d['trabajo_s'] >= 3600 or d['juego_s'] >= 3600 or d['reproducciones'] or d['palabras']
                or d['encargos'] or d['mensajes'] or d['partidas']['v'] or d['partidas']['d'])


# ------------------------------------------------------------------ voz (5-7 frases, lo más llamativo primero)
def _h(seg):
    """Horas dichas: 'unas 37 horas', '1 hora', '40 minutos'."""
    h = seg / 3600.0
    if h < 1:
        m = int(round(seg / 60.0))
        return '%d minuto%s' % (m, '' if m == 1 else 's')
    hh = int(round(h))
    return '%d hora%s' % (hh, '' if hh == 1 else 's') if hh < 10 else 'unas %d horas' % hh


def _lista(partes):
    partes = [p for p in partes if p]
    if not partes:
        return ''
    return partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' y ' + partes[-1]


def _s(n):
    return '' if n == 1 else 's'


ESTILOS = {
    'normal': {'abre': ['¡Llegó tu Claude Wrapped de {mes}!', '¡Tu resumen de {mes}, al estilo Wrapped!'],
               'cierra': ['¡Qué mes! Gracias por pasarlo conmigo.', '¡Vamos por un mes todavía mejor!']},
    'tsundere': {'abre': ['Hmph, aquí está tu resumen de {mes}. No es que lo haya contado con cariño, eh.'],
                 'cierra': ['No estuvo tan mal... para ti. ¡Hmph!', 'El próximo mes más te vale hablarme más.']},
    'yandere': {'abre': ['Anoté todo lo que hiciste en {mes}. Todo, todo.'],
                'cierra': ['El próximo mes también voy a estar mirando... siempre.', 'Nadie te conoce como yo.']},
    'kuudere': {'abre': ['Resumen de {mes}. Datos.'], 'cierra': ['Fin del resumen. ...Fue un buen mes.']},
    'genki': {'abre': ['¡¡Tu Claude Wrapped de {mes}!! ¡Prepárate!'],
              'cierra': ['¡Qué mes más increíble! ¡Por otro igual de bueno!']},
    'mayordoma': {'abre': ['Informe mensual de {mes}, amo.'],
                  'cierra': ['Eso es todo el informe. Seguiré a su servicio el próximo mes.']},
    'brujita': {'abre': ['Mi bola de cristal resumió tu {mes}...'],
                'cierra': ['Le dejo un hechizo de buena suerte para el próximo mes.']},
    'sensei': {'abre': ['Libreta de notas de {mes}. Veamos tu desempeño.'],
               'cierra': ['Buen trabajo este mes. El próximo, a seguir estudiando.']},
    'senor': {'abre': ['Mi señor, le presento el resumen de su {mes}.'],
              'cierra': ['Un mes digno de mi señor. Seguiré a su lado el próximo.']},
}


def _items(d, senor):
    """[(puntaje, frase)] de lo que hay de verdad. senor: Claude/Claude hablan de "mi señor"."""
    it = []
    tu = lambda a, b: b if senor else a
    # música
    if d['reproducciones'] >= 3:
        if d['artistas'] and d['artistas'][0][1] >= 3:
            a, n = d['artistas'][0]
            f = tu('Tu artista del mes fue %s, que sonó %d veces' % (a, n),
                   'El artista favorito de mi señor fue %s, que sonó %d veces' % (a, n))
        else:
            f = tu('Escuchamos %d canciones' % d['reproducciones'], 'Sonaron %d canciones' % d['reproducciones'])
        if d['canciones'] and d['canciones'][0][2] >= 2:
            f += ', y la que más se repitió fue «%s»' % d['canciones'][0][0]
        it.append((min(d['reproducciones'], 40) + 5, f + '.'))
    # juegos + LoL
    v, p = d['partidas']['v'], d['partidas']['d']
    if d['juego_s'] >= 3600 or v + p:
        partes = []
        if d['juego_s'] >= 3600:
            top = d['juegos'][0][0] if d['juegos'] else ''
            partes.append(tu('Jugaste %s%s' % (_h(d['juego_s']), (', sobre todo %s' % top) if top else ''),
                             'Mi señor jugó %s%s' % (_h(d['juego_s']), (', sobre todo %s' % top) if top else '')))
        if v + p:
            partes.append(tu('en el LoL ganaste %d de %d partida%s' % (v, v + p, _s(v + p)),
                             'en el LoL ganó %d de %d batalla%s' % (v, v + p, _s(v + p))))
        f = '; '.join(partes)
        f = f[0].upper() + f[1:] + '.'
        if v + p >= 3:
            f += tu(' ¡Bien jugado!' if v > p else (' El próximo mes se gana.' if p > v else ''),
                    ' ¡Digno de mi señor!' if v > p else '')
        it.append((d['juego_s'] / 3600.0 * 2 + (v + p) * 2, f))
    # trabajo
    if d['trabajo_s'] >= 3600:
        pr = (', sobre todo en %s' % d['proyectos'][0][0]) if d['proyectos'] else ''
        f = tu('Trabajaste %s%s' % (_h(d['trabajo_s']), pr), 'Mi señor trabajó %s%s' % (_h(d['trabajo_s']), pr))
        if d['extra_s'] >= 1800:
            f += tu(', y %s fueron extra' % _h(d['extra_s']), ', %s de ellas extra' % _h(d['extra_s']))
        it.append((d['trabajo_s'] / 3600.0 * 0.5 + d['extra_s'] / 3600.0, f + '.'))
    # encargos
    if d['encargos']:
        n = len(d['encargos'])
        f = tu('Cumpliste %s: «%s»' % ('una encargo' if n == 1 else '%d encargos' % n, d['encargos'][0]),
               'Cumplió %s: «%s»' % ('una encargo' if n == 1 else '%d encargos' % n, d['encargos'][0]))
        f += (', y %d más.' % (n - 1)) if n > 1 else '.'
        it.append((15 * n, f))
    # japonés
    if d['palabras']:
        n = len(d['palabras'])
        p0 = d['palabras'][-1]
        ej = (', como %s, que significa %s' % (p0['romaji'], p0['es'])) if p0.get('es') else ''
        cant = 'una palabra' if n == 1 else '%d palabras' % n
        f = tu('Aprendiste %s en japonés%s.' % (cant, ej), 'Mi señor aprendió %s en japonés%s.' % (cant, ej))
        it.append((3 * n + 4, f))
    # charla, toques, celebraciones
    if d['mensajes'] >= 5 or d['toques'] >= 3 or d['celebraciones']:
        partes = []
        if d['mensajes'] >= 5:
            partes.append(tu('me hablaste %d veces' % d['mensajes'], 'me habló %d veces' % d['mensajes']))
        if d['toques'] >= 3:
            partes.append(tu('me tocaste %d' % d['toques'], 'me tocó %d' % d['toques']))
        if d['celebraciones']:
            partes.append('celebramos %d logro%s con confeti' % (d['celebraciones'], _s(d['celebraciones'])))
        f = _lista(partes)
        it.append((d['mensajes'] / 15.0 + d['celebraciones'] * 3 + d['toques'] / 5.0, f[0].upper() + f[1:] + '.'))
    if d['diario_paginas'] >= 3:
        it.append((d['diario_paginas'] / 3.0, 'Y escribí %d páginas de mi diario.' % d['diario_paginas']))
    return it


def estilo_de(pj, pers):
    pj = (pj or 'claude').lower()
    if pj in SENOR:
        return 'senor'
    return pers if pers in ESTILOS else 'normal'


def armar_voz(d, pj='claude', pers='normal', max_items=4, azar=None):
    """Lo que dice Claude (intro + hasta `max_items` datos, de más a menos llamativo + cierre)."""
    est_k = estilo_de(pj, pers)
    est = ESTILOS[est_k]
    azar = azar or random.Random('%s|%s|%s' % (d['clave'], pj, pers))
    mes = d['mes'] + ((' (en lo que va del mes)') if d['parcial'] else '')
    if not hay_algo(d):
        return ('De %s todavía no tengo casi nada anotado: ni horas, ni música, ni partidas. '
                'Cuando pasemos más tiempo juntos, te armo un resumen bonito.' % d['mes'])
    items = sorted(_items(d, est_k == 'senor'), key=lambda x: -x[0])[:max_items]
    frases = [azar.choice(est['abre']).format(mes=mes)] + [f for _, f in items] + [azar.choice(est['cierra'])]
    return ' '.join(frases)


# ------------------------------------------------------------------ página HTML (local, sin librerías)
def _e(t):
    return html.escape(str(t), quote=True)


def _barras(titulo, filas, fmt):
    """filas [(nombre, valor)] -> barras con CSS."""
    if not filas:
        return ''
    mx = max(v for _, v in filas) or 1
    li = ''.join('<li><span class="n">%s</span><span class="b"><i style="width:%.0f%%"></i></span>'
                 '<span class="v">%s</span></li>' % (_e(n), max(4, 100.0 * v / mx), _e(fmt(v))) for n, v in filas)
    return '<section class="card"><h2>%s</h2><ul class="bars">%s</ul></section>' % (_e(titulo), li)


def _hnum(seg):
    h = seg / 3600.0
    return ('%.1f h' % h).replace('.', ',') if h < 10 else '%d h' % round(h)


def pagina(d, voz='', pj='claude'):
    nombre = {'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude',
              'claude': 'Claude'}.get(
        (pj or 'claude').lower(), 'Claude')
    titulo = '%s Wrapped · %s %d' % (nombre, d['mes'].capitalize(), d['y'])
    sub = ('Del 1 al %d de %s (mes en curso)' % (d['hasta'].day, d['mes'])) if d['parcial'] else \
        'Todo %s de %d' % (d['mes'], d['y'])
    stats = []
    if d['trabajo_s'] >= 60:
        stats.append((_hnum(d['trabajo_s']), 'de trabajo'))
    if d['extra_s'] >= 60:
        stats.append((_hnum(d['extra_s']), 'horas extra'))
    if d['juego_s'] >= 60:
        stats.append((_hnum(d['juego_s']), 'jugando'))
    if d['lol_s'] >= 60:
        stats.append((_hnum(d['lol_s']), 'de League of Legends'))
    if d['reproducciones']:
        stats.append((str(d['reproducciones']), 'canciones sonaron'))
    if d['palabras']:
        stats.append((str(len(d['palabras'])), 'palabras en japonés'))
    if d['encargos']:
        stats.append((str(len(d['encargos'])), 'encargos cumplidas'))
    if d['mensajes']:
        stats.append((str(d['mensajes']), 'veces me hablaste'))
    if d['dias_trabajo']:
        stats.append((str(d['dias_trabajo']), 'días trabajados'))
    if d['celebraciones']:
        stats.append((str(d['celebraciones']), 'celebraciones'))
    if d['toques']:
        stats.append((str(d['toques']), 'toques a la chibi'))
    if d['diario_paginas']:
        stats.append((str(d['diario_paginas']), 'páginas de mi diario'))
    cuerpo = []
    if voz:
        cuerpo.append('<section class="card bubble"><p>%s</p><small>— %s</small></section>' % (_e(voz), _e(nombre)))
    if stats:
        cuerpo.append('<section class="grid">%s</section>' % ''.join(
            '<div class="stat"><b>%s</b><span>%s</span></div>' % (_e(a), _e(b)) for a, b in stats))
    else:
        cuerpo.append('<section class="card"><p>Todavía no hay datos de este mes.</p></section>')
    cuerpo.append(_barras('Artistas más escuchados', d['artistas'], lambda v: '%d' % v))
    cuerpo.append(_barras('Canciones más repetidas',
                          [('%s%s' % (t, (' · ' + a) if a else ''), n) for t, a, n in d['canciones'][:6]],
                          lambda v: '%d' % v))
    v, p = d['partidas']['v'], d['partidas']['d']
    if v + p:
        pct = 100.0 * v / (v + p)
        cuerpo.append('<section class="card lol"><h2>Partidas de LoL</h2><div class="ring" style="--p:%.0f">'
                      '<span>%d%%</span></div><p><b>%d</b> ganadas · <b>%d</b> perdidas</p></section>'
                      % (pct, round(pct), v, p))
    cuerpo.append(_barras('Juegos', d['juegos'], _hnum))
    cuerpo.append(_barras('Proyectos', d['proyectos'], _hnum))
    cuerpo.append(_barras('Ocio', d['ocio'], _hnum))
    if d['dia_max']:
        f, s = d['dia_max']
        cuerpo.append('<section class="card"><h2>Tu día más largo de trabajo</h2><p><b>%d de %s</b>: %s</p>'
                      '</section>' % (f.day, _e(d['mes']), _e(_hnum(s))))
    if d['encargos']:
        cuerpo.append('<section class="card"><h2>Encargos cumplidas</h2><ul class="lista">%s</ul></section>'
                      % ''.join('<li>%s</li>' % _e(x) for x in d['encargos']))
    if d['palabras']:
        cuerpo.append('<section class="card"><h2>Japonés aprendido</h2><ul class="pal">%s</ul></section>' % ''.join(
            '<li><b lang="ja">%s</b><span>%s</span><em>%s</em></li>' % (_e(x['kana']), _e(x['romaji']), _e(x['es']))
            for x in d['palabras']))
    css = """
:root{--bg:#f4fbfa;--card:#ffffff;--tx:#17302e;--mut:#5b7471;--a:#1fa89f;--b:#e12885;--bar:#d9efec}
@media (prefers-color-scheme: dark){:root{--bg:#0f1918;--card:#172726;--tx:#e6f4f2;--mut:#9cb7b3;--a:#39c5bb;
--b:#ff5aa8;--bar:#24403d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:16px/1.5 system-ui,"Segoe UI",
sans-serif}main{max-width:860px;margin:0 auto;padding:24px 16px 48px}
header{background:linear-gradient(135deg,var(--a),var(--b));color:#fff;border-radius:20px;padding:28px 24px;
margin-bottom:16px}header h1{margin:0;font-size:clamp(26px,6vw,40px)}header p{margin:6px 0 0;opacity:.9}
.card{background:var(--card);border-radius:16px;padding:18px 20px;margin:14px 0;box-shadow:0 1px 3px #0002}
.card h2{margin:0 0 12px;font-size:18px}.bubble p{margin:0;font-size:17px}.bubble small{color:var(--mut)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px;margin:14px 0}
.stat{background:var(--card);border-radius:16px;padding:16px;box-shadow:0 1px 3px #0002}
.stat b{display:block;font-size:28px;color:var(--a)}.stat span{color:var(--mut);font-size:14px}
.bars{list-style:none;margin:0;padding:0}.bars li{display:grid;grid-template-columns:minmax(0,38%) 1fr auto;
gap:10px;align-items:center;margin:8px 0}.bars .n{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bars .b{background:var(--bar);border-radius:8px;height:14px;overflow:hidden}.bars i{display:block;height:100%;
background:linear-gradient(90deg,var(--a),var(--b));border-radius:8px}.bars .v{color:var(--mut);font-size:14px}
.ring{--p:50;width:120px;height:120px;border-radius:50%;margin:4px auto 10px;display:grid;place-items:center;
background:conic-gradient(var(--a) calc(var(--p)*1%),var(--bar) 0)}.ring span{background:var(--card);width:84px;
height:84px;border-radius:50%;display:grid;place-items:center;font-size:22px;font-weight:700}.lol p{text-align:center}
.lista{margin:0;padding-left:20px}.pal{list-style:none;padding:0;margin:0;display:grid;
grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}.pal li{background:var(--bar);border-radius:12px;
padding:10px 12px;display:flex;flex-direction:column}.pal b{font-size:20px}.pal span{color:var(--a)}
.pal em{color:var(--mut);font-style:normal;font-size:14px}footer{color:var(--mut);font-size:13px;margin-top:24px}
"""
    return ('<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><title>%s</title><style>%s</style></head><body><main>'
            '<header><h1>%s</h1><p>%s</p></header>%s<footer>Hecho en tu PC con lo que %s anotó (sin internet ni '
            'tokens). Generado el %s.</footer></main></body></html>'
            % (_e(titulo), css, _e(titulo), _e(sub), ''.join(cuerpo), _e(nombre),
               dt.datetime.now().strftime('%d-%m-%Y %H:%M')))


def guardar_pagina(d, voz='', pj='claude', carpeta=None):
    carpeta = carpeta or INFORMES
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, 'wrapped_%s.html' % d['clave'])
    import archivo_seguro               # 26-11: guardado seguro
    archivo_seguro.escribir_texto(ruta, pagina(d, voz, pj))
    return ruta


# ------------------------------------------------------------------ entender (puro)
_PIDE = re.compile(
    r'\b(?:'
    r'(?:mi|el|tu) (?:claude )?(?:wrapped|wrap|rapt|recap)\b|'
    r'(?:claude|claude|claude|claude|claude) (?:wrapped|wrap|rapt|recap)\b|'
    r'(?:wrapped|recap) del mes|'
    r'resumen (?:de |del )?(?:mi |este |el )?mes\b|'
    r'resumen mensual\b|'
    r'como me (?:fue|ha ido|a ido|esta yendo) (?:este|el|en el|en este|durante el) mes|'
    r'como (?:estuvo|fue) (?:mi|este|el) mes'
    r')')
_NO = re.compile(r'\b(?:horas?|gastos?|encargos?|reuniones?|mensajes?|calendario|semana|cuentas?|banco|tarjeta|'
                 r'boleta|factura|sueldo|clima|lluvia)\b')
_MOSTRAR = re.compile(r'^(?:(?:si|ya|dale|ok|oye|porfa|por favor|y)\s+)*(?:muestramelo|muestralo|mostrarmelo|'
                      r'abrelo|abremelo|ponlo en pantalla|muestrame la pagina|abre la pagina|quiero verlo|'
                      r'dejame verlo|a ver muestramelo)(?:\s+(?:porfa|por favor|claude))?$')
_MOSTRAR_VERBO = re.compile(r'\b(?:muestrame|muestra|abre|abreme|ensename|mostrar|ver)\b')


def entender(texto):
    """'mes' | 'pasado' | 'este' | 'mostrar:mes' | 'mostrar:pasado' | 'mostrar:este' | None (solo mira)."""
    n = _norm(texto)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claude|claude|claude|claude)\s+(?!wrapped|wrap|rapt|recap)', '', n)
    n = re.sub(r'\s+(?:claude|porfa|por favor|po)$', '', n).strip()
    if not n or len(n.split()) > 14:
        return None
    if not _PIDE.search(n) and not re.match(r'^(?:claude )?(?:wrapped|recap)$', n):
        return None
    if _NO.search(n):
        return None
    cual = 'pasado' if re.search(r'\b(?:mes pasado|ultimo mes|mes anterior)\b', n) else (
        'este' if re.search(r'\beste mes\b', n) else 'mes')
    if _MOSTRAR_VERBO.search(n) and re.search(r'\b(?:pagina|pantalla|muestrame|ensename|abre|abreme)\b', n):
        return 'mostrar:' + cual
    return cual


def es_mostrar(texto):
    """"muéstramelo" / "ábrelo" (solo vale justo después de contar el resumen)."""
    return bool(_MOSTRAR.match(_norm(texto)))


# ------------------------------------------------------------------ automático (día 1 del mes)
def cargar_estado(carpeta=None):
    return _leer_json(os.path.join(carpeta or CARPETA, 'estado.json'), {}) or {}


def guardar_estado(e, carpeta=None):
    _guardar_json(os.path.join(carpeta or CARPETA, 'estado.json'), e)


def toca_auto(hoy, estado, hasta_dia=1):
    """True si toca ofrecer el resumen del mes que terminó: del día 1 al `hasta_dia`, una vez por mes."""
    if hoy.day > max(1, int(hasta_dia or 1)):
        return False
    return (estado or {}).get('ofrecido') != clave_mes(hoy.year, hoy.month)


PREGUNTA = '¿Te cuento tu resumen del mes?'
PREGUNTA_SENOR = 'Mi señor, terminó el mes. ¿Le cuento su resumen?'
