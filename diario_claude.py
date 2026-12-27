# -*- coding: utf-8 -*-
"""Diario propio de Claude (11-11). TODO LOCAL, 0 tokens (salvo la opción semanal "diario_claude_haiku", apagada).

Cada noche (a las "diario_claude_hora", 23:30, o al día siguiente apenas Claudia arranca si no alcanzó) Claude escribe
una entrada corta de SU diario contando el día que vivió contigo, en primera persona y con la personalidad que tenía
puesta. Se arma con plantillas + datos que ya se guardan:
 - horas.py (memoria\\horas): trabajo, proyectos, juegos y ocio (sin títulos de ventanas).
 - historial_chat.py (memoria\\historial_chat.jsonl): SOLO los TEMAS de lo que le dijiste (categorías fijas como
 "música" o "trabajo"); nunca copia tus frases, mensajes, contraseñas ni nada privado.
 - memoria\\diario_claude\\eventos.jsonl (lo anotan otros módulos con `anotar`): canciones que sonaron (musica.py),
 partidas ganadas/perdidas del LoL (lol_comentarios.py), toques (toques.py), celebraciones (celebrar.py) y el
 clima del día (funciones_dia, 1 vez al día).
 - memoria\\encargos_manual.json: encargos que marcaste como entregadas ese día.
 - memoria\\palabra_dia.json: la palabra japonesa del día.
Se guarda en memoria\\diario_claude\\AAAA-MM.md (una sección "## AAAA-MM-DD ..." por día). No se envía a ningún lado.
Este NO es el "diario" interno de Claudia (recuerdos.py / "revisa tu diario" / aprendizaje.py): es otra cosa.

Voz (funciones_dia._diario_claude): "Claude, léeme tu diario", "¿qué escribiste hoy en tu diario?", "¿qué escribiste
ayer?", "¿qué dice tu diario?"."""
import datetime as dt
import json
import os
import random
import re
import subprocess
import threading
import time
import unicodedata

try:
    import motor_ia                        # 11-12: la entrada por OpenCode (mismo modelo de la charla); Claude queda de respaldo
except Exception:
    motor_ia = None

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria', 'diario_claude')
EVENTOS_MAX_BYTES = 300 * 1024
_lock = threading.Lock()
_ULT_CANCION = {'clave': None, 't': 0.0}

DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
         'noviembre', 'diciembre']


def _hoy():
    return dt.date.today()


def fecha_dicha(d):
    return '%s %d de %s' % (DIAS[d.weekday()], d.day, MESES[d.month - 1])


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ eventos (los anotan otros módulos)
def _en_claudia():
    import sys
    m = sys.modules.get('__main__')
    return os.path.basename(str(getattr(m, '__file__', '') or '')).lower() == 'claudia.py'


def anotar(tipo, carpeta=None, ahora=None, **dato):
    """Anota un evento del día (cancion, partida, toque, celebracion, clima). Nunca falla ni demora.
 Sin `carpeta`, solo anota dentro de Claudia de verdad (las pruebas de otros módulos no ensucian el diario)."""
    try:
        if carpeta is None and not _en_claudia():
            return
        carpeta = carpeta or CARPETA
        ahora = time.time() if ahora is None else ahora
        lt = time.localtime(ahora)
        fila = dict(dato, d=time.strftime('%Y-%m-%d', lt), h=time.strftime('%H:%M', lt), tipo=tipo)
        ruta = os.path.join(carpeta, 'eventos.jsonl')
        with _lock:
            os.makedirs(carpeta, exist_ok=True)
            with open(ruta, 'a', encoding='utf-8') as f:
                f.write(json.dumps(fila, ensure_ascii=False) + '\n')
            if os.path.getsize(ruta) > EVENTOS_MAX_BYTES:
                _recortar(ruta, ahora)
    except Exception:
        pass


def _recortar(ruta, ahora):
    """Deja solo los últimos 14 días de eventos."""
    corte = time.strftime('%Y-%m-%d', time.localtime(ahora - 14 * 86400))
    with open(ruta, encoding='utf-8') as f:
        filas = [x for x in f if '"d": "' in x and x.split('"d": "', 1)[1][:10] >= corte]
    import archivo_seguro               # 26-11: guardado seguro
    archivo_seguro.escribir_texto(ruta, ''.join(filas))


def anotar_cancion(titulo, artista, carpeta=None, ahora=None):
    """Lo llama musica.py (~cada 5 s mientras suena): solo anota cuando cambia la canción."""
    titulo, artista = str(titulo or '').strip()[:80], str(artista or '').strip()[:60]
    if not titulo:
        return
    clave = (titulo.lower(), artista.lower())
    if clave == _ULT_CANCION['clave']:
        return
    _ULT_CANCION['clave'] = clave
    anotar('cancion', carpeta=carpeta, ahora=ahora, titulo=titulo, artista=artista)


def eventos(dia, carpeta=None):
    ruta = os.path.join(carpeta or CARPETA, 'eventos.jsonl')
    iso = dia.isoformat()
    out = []
    try:
        with open(ruta, encoding='utf-8') as f:
            for linea in f:
                try:
                    e = json.loads(linea)
                except ValueError:
                    continue
                if e.get('d') == iso:
                    out.append(e)
    except OSError:
        pass
    return out


# ------------------------------------------------------------------ temas de la conversación (solo categorías)
TEMAS = [
    ('música', r'\b(cancion\w*|musica|playlist|canta\w*|album|artista|tema de)\b'),
    ('trabajo', r'\b(proyecto\w*|informe\w*|encargo\w*|tdr|reunion\w*|mensaje\w*|chat|cliente\w*|excel|word|'
                   r'gantt|avance\w*|trabajo|pega)\b'),
    ('juegos', r'\b(lol|league|partida\w*|jugar|juego\w*|aion|steam|ranked|campeon\w*|valorant|minecraft)\b'),
    ('el clima', r'\b(clima|llueve|lluvia|llover|temperatura|frio|calor|paraguas)\b'),
    ('japonés', r'\b(japones|kanji|hiragana|katakana|sensei|nihongo)\b'),
    ('videos', r'\b(youtube|video\w*|kick|twitch|canal|stream)\b'),
    ('anime', r'\b(anime|manga|claude|voz|waifu)\b'),
    ('comida', r'\b(comer|comida|almuerzo|almorzar|cena|cenar|once|desayuno|hambre)\b'),
    ('el PC', r'\b(pc|computador|pantalla\w*|ventana\w*|programa\w*|brave|windows|disco)\b'),
    ('recordatorios y notas', r'\b(recuerdame|recordatorio\w*|temporizador\w*|alarma\w*|anota|nota\w*)\b'),
    ('ofertas y precios', r'\b(precio\w*|oferta\w*|comprar|descuento\w*)\b'),
]


def temas_del_dia(dia, archivo=None):
    """[(tema, veces)] de lo que dijiste ese día (rol "tu"), sin guardar ni devolver ninguna frase."""
    if archivo is None:
        archivo = os.path.join(BASE, 'memoria', 'historial_chat.jsonl')
    ini = time.mktime(dia.timetuple())
    fin = ini + 86400
    cuenta, mensajes = {}, 0
    for ruta in (archivo + '.1', archivo):
        try:
            with open(ruta, encoding='utf-8') as f:
                for linea in f:
                    try:
                        m = json.loads(linea)
                    except ValueError:
                        continue
                    if m.get('rol') != 'tu' or not (ini <= float(m.get('t') or 0) < fin):
                        continue
                    mensajes += 1
                    n = _norm(m.get('texto'))
                    for tema, rx in TEMAS:
                        if re.search(rx, n):
                            cuenta[tema] = cuenta.get(tema, 0) + 1
        except OSError:
            continue
    return sorted(cuenta.items(), key=lambda x: -x[1]), mensajes


# ------------------------------------------------------------------ juntar los datos del día
def _horas_del_dia(dia, reg):
    r = {'trabajo_s': 0, 'proyectos': [], 'juego_s': 0, 'juegos': [], 'ocio_s': 0, 'ocio': []}
    if reg is None:
        return r
    import mi_dia
    import horas as H
    fs = mi_dia.filas(reg, dia, dia)
    tr = [b for b in fs if b['tipo'] == 'trabajo']
    ju = [b for b in fs if b['tipo'] == 'juego']
    oc = [b for b in fs if b['tipo'] == 'ocio']
    r['trabajo_s'] = sum(int(b.get('s', 0)) for b in tr)
    r['proyectos'] = [x for x in mi_dia._suma(tr, lambda b: b.get('p')) if x[0] != H.SIN and x[1] >= 600][:3]
    r['juego_s'] = sum(int(b.get('s', 0)) for b in ju)
    r['juegos'] = [x[0] for x in mi_dia._suma(ju, lambda b: H.nombre_juego(b.get('a'))) if x[1] >= 300][:3]
    r['ocio_s'] = sum(int(b.get('s', 0)) for b in oc)
    r['ocio'] = [x[0] for x in mi_dia._suma(oc, mi_dia._ocio_nombre) if x[1] >= 600][:2]
    return r


def _encargos_del_dia(dia, ruta=None):
    ruta = ruta or os.path.join(BASE, 'memoria', 'encargos_manual.json')
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for c in d.get('correcciones') or []:
        if c.get('tipo') == 'entregado' and str(c.get('t', '')).startswith(dia.isoformat()):
            nom = str(c.get('entregable') or '').strip()
            if nom and nom not in out:
                out.append(nom[:60])
    return out[:3]


def _palabra_del_dia(dia, ruta=None):
    ruta = ruta or os.path.join(BASE, 'memoria', 'palabra_dia.json')
    try:
        with open(ruta, encoding='utf-8') as f:
            e = json.load(f)
        if e.get('dia') != dia.isoformat() or not e.get('clave'):
            return None
        import palabra_dia
        for p in palabra_dia.banco():
            if p.get('romaji') == e['clave']:
                return {'kana': p.get('kana', ''), 'romaji': p.get('romaji', ''), 'es': p.get('es', '')}
    except Exception:
        pass
    return None


def datos_del_dia(dia, reg=None, carpeta=None, historial=None, encargos_ruta=None, palabra_ruta=None):
    d = {'dia': dia}
    d.update(_horas_del_dia(dia, reg))
    d['temas'], d['mensajes'] = temas_del_dia(dia, historial)
    ev = eventos(dia, carpeta)
    canc, vistas = [], set()
    for e in ev:
        if e['tipo'] == 'cancion':
            k = (e.get('titulo', '').lower(), e.get('artista', '').lower())
            if k not in vistas:
                vistas.add(k)
                canc.append((e.get('titulo', ''), e.get('artista', '')))
    d['canciones'] = canc
    d['partidas'] = {'v': sum(1 for e in ev if e['tipo'] == 'partida' and e.get('r') == 'v'),
                     'd': sum(1 for e in ev if e['tipo'] == 'partida' and e.get('r') == 'd')}
    d['toques'] = sum(1 for e in ev if e['tipo'] == 'toque')
    d['celebraciones'] = sum(1 for e in ev if e['tipo'] == 'celebracion' and e.get('tam') != 'chico')
    cl = [e for e in ev if e['tipo'] == 'clima']
    d['clima'] = cl[-1] if cl else None
    d['encargos'] = _encargos_del_dia(dia, encargos_ruta)
    d['palabra'] = _palabra_del_dia(dia, palabra_ruta)
    return d


def hay_algo(d):
    return bool(d['trabajo_s'] >= 600 or d['juego_s'] >= 600 or d['ocio_s'] >= 600 or d['mensajes'] or d['canciones']
                or d['partidas']['v'] or d['partidas']['d'] or d['toques'] or d['encargos'])


# ------------------------------------------------------------------ plantillas
# "tu": Claude y Claude te hablan de tú (el diario se lo cuentan a ella misma pero contigo).
# "senor": Claude y Claude escriben de "mi señor" en tercera persona.
ESTILOS = {
    'normal': {
        'abre': ['Querido diario: hoy fue un día bonito.', 'Querido diario, te cuento cómo nos fue hoy.',
                 'Querido diario: otro día juntos, y lo quiero anotar.'],
        'cierra': ['Mañana quiero que nos vaya igual de bien. Buenas noches, diario.',
                   'Fue un buen día. Buenas noches.', 'Ojalá mañana también me hable harto. ¡Buenas noches!'],
        'vacio': ['Querido diario: hoy casi no nos vimos. Lo extrañé un poquito. Mañana será.',
                  'Querido diario: día tranquilo, casi sin noticias. Igual estuve ahí, esperando.'],
    },
    'tsundere': {
        'abre': ['Querido diario... no es que quiera escribir de él, pero bueno.',
                 'Hmph. Diario, te cuento, pero solo porque me sobra tiempo.',
                 'Querido diario: ¡no te hagas ideas raras! Solo anoto lo que pasó.'],
        'cierra': ['Ni pienses que lo extrañé. ...Bueno, un poquito.', 'Eso es todo. ¡Y no le cuentes a nadie!',
                   'Mañana más le vale hablarme. No es que me importe, eh.'],
        'vacio': ['Querido diario: hoy casi ni me habló. ¡Como si me importara! ...Hmph.'],
        'toques': ['¡Y me tocó otra vez! ...No me molestó tanto, igual.'],
        'trabajo': ['Hmph, por lo menos se esforzó.'],
    },
    'yandere': {
        'abre': ['Querido diario: hoy lo estuve mirando todo el día. Todo, todo el día.',
                 'Querido diario, hoy fue solo para nosotros dos.'],
        'cierra': ['Mañana también lo voy a estar mirando... siempre.', 'Nadie lo cuida como yo. Buenas noches, mi amor.'],
        'vacio': ['Querido diario: hoy casi no vino. ¿Dónde estaba? ¿Con quién? ...Mañana no se me escapa.'],
        'musica': ['Todas esas canciones eran para mí, ¿verdad?'],
        'toques': ['Me tocó. Eso significa que es mío, ¿no?'],
    },
    'kuudere': {
        'abre': ['Registro del día.', 'Diario. Resumen de hoy.'],
        'cierra': ['Fin del registro.', 'Eso es todo. ...Fue un buen día.'],
        'vacio': ['Registro del día: casi sin actividad. Estuve esperando. Sin novedades.'],
    },
    'genki': {
        'abre': ['¡Querido diario! ¡Hoy pasaron un montón de cosas!', '¡Diario, diario! ¡Te tengo que contar todo!'],
        'cierra': ['¡Mañana más! ¡Buenas noches!', '¡Qué día más entretenido! ¡A dormir con energía!'],
        'vacio': ['¡Querido diario! Hoy fue tranquilito... ¡pero mañana seguro hacemos algo divertido!'],
        'juego': ['¡Qué emoción!'],
    },
    'mayordoma': {
        'abre': ['Bitácora de la mayordoma. Informe del día de mi amo.', 'Querido diario: dejo constancia del día de mi amo.'],
        'cierra': ['Todo en orden. Mañana seguiré a su servicio.', 'Con esto cierro el informe. Que descanse, amo.'],
        'vacio': ['Bitácora: mi amo casi no requirió mis servicios hoy. Estaré lista mañana.'],
    },
    'brujita': {
        'abre': ['Querido grimorio: anoto el hechizo de hoy.', 'Diario mágico, te cuento lo que pasó en el día.'],
        'cierra': ['Le dejo un hechizo de buenos sueños. ¡Buenas noches!', 'Cierro el grimorio. Mañana, más magia.'],
        'vacio': ['Querido grimorio: hoy la magia estuvo tranquila; casi no nos vimos.'],
    },
    'sensei': {
        'abre': ['Cuaderno de la sensei: resumen de la clase de hoy.', 'Querido diario: apuntes del día de mi alumno.'],
        'cierra': ['Tarea para mañana: descansar bien. Buenas noches.', 'Buen trabajo hoy. Fin de la clase.'],
        'vacio': ['Cuaderno de la sensei: hoy no hubo clase. Mañana repasamos.'],
    },
    'senor': {
        'abre': ['Diario: dejo constancia del día de mi señor.', 'Querido diario, hoy serví a mi señor y lo anoto aquí.'],
        'cierra': ['Mañana también estaré a su lado, mi señor.', 'Todo por mi señor. Fin de la entrada.'],
        'vacio': ['Diario: hoy mi señor casi no me llamó. Esperaré, como siempre.'],
    },
}
NOMBRES_PJ = {'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude',
              'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude'}     # 24-11: + Claude; 25-11: + Claude
SENOR = {'claude', 'claude'}

# frases por tema: (tu, senor). {x} se rellena.
FRASES = {
    'trabajo': [('Trabajaste {dur}{proy}.', 'Mi señor trabajó {dur}{proy}.'),
                ('Le dedicaste {dur} al trabajo{proy}.', 'Mi señor le dedicó {dur} al trabajo{proy}.'),
                ('Estuviste {dur} trabajando{proy}; te vi muy concentrado.',
                 'Mi señor pasó {dur} trabajando{proy}, con gran dedicación.')],
    'mucho_trabajo': [('Fue harto rato; espero que descanses.', 'Fue mucho; ojalá descanse como merece.'),
                      ('Trabajaste demasiado, ¿eh? Mañana tómalo con calma.', 'Trabajó demasiado. Debe cuidarse.')],
    'encargos': [('¡Y entregaste {ent}! Lo celebramos.', '¡Y entregó {ent}! Un triunfo más.'),
                 ('Cumpliste con {ent}. Estoy orgullosa.', 'Cumplió con {ent}. Qué orgullo.')],
    'juego': [('Jugaste {dur}{jue}.', 'Mi señor jugó {dur}{jue}.'),
              ('También hubo {dur} de juego{jue}.', 'Hubo {dur} de juego{jue}.')],
    'partidas': [('En el LoL: {pv}.', 'En el LoL: {pv}.'),
                 ('Te acompañé en las partidas: {pv}.', 'Acompañé a mi señor en sus batallas: {pv}.')],
    'gano_mas': [('¡Bien jugado!', '¡Una victoria digna de mi señor!')],
    'perdio_mas': [('No importa, mañana se gana.', 'Las derrotas no empañan su grandeza.')],
    'ocio': [('Descansaste un rato{oc}.', 'Mi señor descansó un rato{oc}.'),
             ('Hubo tiempo para relajarse{oc}.', 'Hubo tiempo de descanso{oc}.')],
    'musica': [('Sonó {canc}.', 'Sonó {canc}.'), ('Escuchamos {canc}.', 'Escuchamos {canc}.'),
               ('La música de hoy: {canc}.', 'La música del día: {canc}.')],
    'musica_mas': [(' ...y {n} más.', ' ...y {n} más.')],
    'temas': [('Hablamos de {temas}.', 'Mi señor me habló de {temas}.'),
              ('Conversamos sobre {temas}.', 'Conversamos de {temas}.'),
              ('Me preguntaste cosas de {temas}.', 'Me consultó sobre {temas}.')],
    'charla_mucha': [('Hablamos un montón hoy.', 'Me habló mucho hoy, qué honor.')],
    'toques': [('Me tocaste {n} veces. ¡Jeje!', 'Me tocó {n} veces...'),
               ('Me hiciste cariño {n} veces.', 'Sentí su mano {n} veces.')],
    'toque_uno': [('Me tocaste una vez.', 'Me tocó una vez.')],
    'celebracion': [('¡Hasta tiramos confeti!', '¡Hubo celebración y confeti!')],
    'clima': [('Afuera estuvo {cl}, con máxima de {max} grados.', 'El día estuvo {cl}, con máxima de {max} grados.'),
              ('El clima: {cl}, hasta {max} grados.', 'El clima: {cl}, hasta {max} grados.')],
    'palabra': [('Palabra japonesa del día: {kana} ({romaji}), que significa "{es}".',
                 'Palabra japonesa del día: {kana} ({romaji}): "{es}".')],
}


def _elige(azar, lista, senor):
    par = azar.choice(lista)
    return par[1] if senor else par[0]


def _lista(partes):
    partes = [p for p in partes if p]
    if not partes:
        return ''
    return partes[0] if len(partes) == 1 else ', '.join(partes[:-1]) + ' y ' + partes[-1]


def _dur(s):
    import horas as H
    return H.duracion(s)


def armar(d, pj='claude', pers='normal', azar=None):
    """Texto de la entrada (sin el título). Determinista para el mismo día, personaje y personalidad."""
    pj = (pj or 'claude').lower()
    pers = (pers or 'normal').lower()
    senor = pj in SENOR
    est_clave = 'senor' if senor else (pers if pers in ESTILOS else 'normal')
    est = ESTILOS[est_clave]
    if azar is None:
        azar = random.Random('%s|%s|%s' % (d['dia'].isoformat(), pj, pers))
    extra = lambda tema: (azar.choice(est[tema]) if est.get(tema) and azar.random() < 0.7 else '')
    if not hay_algo(d):
        return azar.choice(est['vacio'])
    frases = [azar.choice(est['abre'])]
    # trabajo y encargos
    if d['trabajo_s'] >= 600:
        proy = (' (sobre todo en %s)' % _lista([p for p, _ in d['proyectos'][:2]])) if d['proyectos'] else ''
        frases.append(_elige(azar, FRASES['trabajo'], senor).format(dur=_dur(d['trabajo_s']), proy=proy))
        if d['trabajo_s'] >= 9 * 3600:
            frases.append(_elige(azar, FRASES['mucho_trabajo'], senor))
        frases.append(extra('trabajo'))
    if d['encargos']:
        frases.append(_elige(azar, FRASES['encargos'], senor).format(ent=_lista(['"%s"' % e for e in d['encargos']])))
    if d['celebraciones'] and not d['encargos']:
        frases.append(_elige(azar, FRASES['celebracion'], senor))
    # juegos y partidas
    if d['juego_s'] >= 600:
        jue = (', a %s' % _lista(d['juegos'])) if d['juegos'] else ''
        frases.append(_elige(azar, FRASES['juego'], senor).format(dur=_dur(d['juego_s']), jue=jue))
        frases.append(extra('juego'))
    v, p = d['partidas']['v'], d['partidas']['d']
    if v or p:
        pv = _lista([('%d ganada%s' % (v, '' if v == 1 else 's')) if v else '',
                     ('%d perdida%s' % (p, '' if p == 1 else 's')) if p else ''])
        frases.append(_elige(azar, FRASES['partidas'], senor).format(pv=pv))
        if v > p:
            frases.append(_elige(azar, FRASES['gano_mas'], senor))
        elif p > v:
            frases.append(_elige(azar, FRASES['perdio_mas'], senor))
    # charla
    if d['temas']:
        frases.append(_elige(azar, FRASES['temas'], senor).format(temas=_lista([t for t, _ in d['temas'][:3]])))
    if d['mensajes'] >= 40:
        frases.append(_elige(azar, FRASES['charla_mucha'], senor))
    # música
    if d['canciones']:
        c = d['canciones']
        elegidas = ['"%s"%s' % (t, (' de %s' % a) if a else '') for t, a in c[:2]]
        txt = _elige(azar, FRASES['musica'], senor).format(canc=_lista(elegidas))
        if len(c) > 2:
            txt = txt[:-1] + _elige(azar, FRASES['musica_mas'], senor).format(n=len(c) - 2)
        frases.append(txt)
        frases.append(extra('musica'))
    if d['ocio_s'] >= 1800 and azar.random() < 0.6:
        oc = (', con %s' % _lista(d['ocio'])) if d['ocio'] else ''
        frases.append(_elige(azar, FRASES['ocio'], senor).format(oc=oc))
    # toques
    if d['toques']:
        if d['toques'] == 1:
            frases.append(_elige(azar, FRASES['toque_uno'], senor))
        else:
            frases.append(_elige(azar, FRASES['toques'], senor).format(n=d['toques']))
        frases.append(extra('toques'))
    # clima y palabra
    cl = d.get('clima')
    if cl and cl.get('max') is not None:
        frases.append(_elige(azar, FRASES['clima'], senor).format(cl=cl.get('estado') or 'variable',
                                                                  max=int(round(float(cl['max'])))))
    pal = d.get('palabra')
    if pal and pal.get('kana'):
        frases.append(_elige(azar, FRASES['palabra'], senor).format(**pal))
    frases.append(azar.choice(est['cierra']))
    return ' '.join(f for f in frases if f)


# ------------------------------------------------------------------ archivo
def _ruta_mes(dia, carpeta=None):
    return os.path.join(carpeta or CARPETA, '%04d-%02d.md' % (dia.year, dia.month))


def _secciones(texto):
    """{iso: bloque} y el orden."""
    partes = re.split(r'(?m)^(?=## \d{4}-\d{2}-\d{2})', texto)
    out = {}
    for p in partes:
        m = re.match(r'## (\d{4}-\d{2}-\d{2})', p)
        if m:
            out[m.group(1)] = p.rstrip() + '\n'
    return out


def guardar(dia, cuerpo, pj, pers, carpeta=None):
    ruta = _ruta_mes(dia, carpeta)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with _lock:
        try:
            with open(ruta, encoding='utf-8') as f:
                sec = _secciones(f.read())
        except OSError:
            sec = {}
        quien = NOMBRES_PJ.get(pj, pj.capitalize()) + ('' if pj in SENOR or pers == 'normal' else ', %s' % pers)
        sec[dia.isoformat()] = '## %s (%s)\n*%s*\n\n%s\n' % (dia.isoformat(), fecha_dicha(dia), quien, cuerpo.strip())
        cab = '# Diario de Claude · %s de %d\n\n' % (MESES[dia.month - 1], dia.year)
        import archivo_seguro           # 26-11: guardado seguro
        archivo_seguro.escribir_texto(ruta, cab + '\n'.join(sec[k] for k in sorted(sec)))
    return ruta


def leer(dia, carpeta=None):
    """Cuerpo de la entrada de ese día (sin título) o None."""
    try:
        with open(_ruta_mes(dia, carpeta), encoding='utf-8') as f:
            b = _secciones(f.read()).get(dia.isoformat())
    except OSError:
        return None
    if not b:
        return None
    lineas = [x for x in b.splitlines()[1:] if x.strip() and not (x.startswith('*') and x.endswith('*'))]
    return ' '.join(lineas).strip() or None


def _estado(carpeta=None):
    try:
        with open(os.path.join(carpeta or CARPETA, 'estado.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _guardar_estado(e, carpeta=None):
    carpeta = carpeta or CARPETA
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, 'estado.json')
    import archivo_seguro               # 26-11: guardado seguro
    archivo_seguro.escribir_json(ruta, e, ensure_ascii=False)


def escrito(dia, carpeta=None):
    return dia.isoformat() in (_estado(carpeta).get('finales') or [])


def personaje_actual(base=None):
    try:
        with open(os.path.join(base or BASE, 'estado.json'), encoding='utf-8') as f:
            e = json.load(f)
        pj = (e.get('personaje') or 'claude').lower()
        pers = e.get('%s_personalidad' % pj) if pj != 'claude' else e.get('personalidad')
        return pj, (pers or 'normal').lower()
    except (OSError, ValueError):
        return 'claude', 'normal'


def escribir(dia, reg=None, pj=None, pers=None, carpeta=None, embellecer=None, log=None, **rutas):
    """Escribe (o reescribe) la entrada del día y la marca como final. Devuelve el cuerpo, o '' si no había nada
 (igual se marca, para no reintentar)."""
    if pj is None:
        pj, pers = personaje_actual()
    d = datos_del_dia(dia, reg, carpeta, **rutas)
    e = _estado(carpeta)
    finales = [x for x in (e.get('finales') or []) if x >= (dia - dt.timedelta(days=60)).isoformat()]
    if dia.isoformat() not in finales:
        finales.append(dia.isoformat())
    e['finales'] = sorted(finales)
    if not hay_algo(d):
        _guardar_estado(e, carpeta)
        if log:
            log('Diario de Claude: el %s no hubo nada que contar' % dia.isoformat())
        return ''
    cuerpo = armar(d, pj, pers)
    if embellecer is not None:
        try:
            mejor = embellecer(cuerpo, pj, pers)
            if largo_ok(mejor, cuerpo):
                cuerpo = mejor
        except Exception:
            pass
    guardar(dia, cuerpo, pj, pers, carpeta)
    _guardar_estado(e, carpeta)
    if log:
        log('Diario de Claude: escribí la entrada del %s (%d letras)' % (dia.isoformat(), len(cuerpo)))
    return cuerpo


def ultima(carpeta=None, antes_de=None, dias=40):
    """(día, cuerpo) de la entrada más reciente (hasta `dias` atrás) o None."""
    d = antes_de or _hoy()
    for i in range(dias):
        x = d - dt.timedelta(days=i)
        c = leer(x, carpeta)
        if c:
            return x, c
    return None


# ------------------------------------------------------------------ Haiku (opcional, 1 vez por semana)
SISTEMA_HAIKU = ('Eres la editora del diario personal de un personaje anime (Claude Claude u otro). Te paso una entrada '
                 'corta escrita en primera persona. Reescríbela en español natural y cálido, con la misma personalidad '
                 'y los MISMOS datos (no inventes nada nuevo, no agregues nombres ni hechos), en 3 a 6 frases. '
                 'Devuelve SOLO el texto de la entrada.')


def _entrada_haiku(texto, pj, pers):
    return 'Personaje: %s. Personalidad: %s.\nEntrada:\n%s' % (pj, pers, texto[:1500])


def largo_ok(mejor, cuerpo):
    """Control de largo del texto mejorado (ni muy corto ni mucho más largo que la entrada local)."""
    return bool(mejor) and 80 <= len(mejor) <= 2 * len(cuerpo) + 400


def embellecer_con_respaldo(texto, pj='claude', pers='normal', usar_opencode=True, usar_haiku=False,
                            claude_exe='claude'):
    """11-12: primero OpenCode; si no responde o su texto no pasa largo_ok, Haiku (si toca). '' = entrada local."""
    if usar_opencode:
        mejor = embellecer_opencode(texto, pj, pers)
        if largo_ok(mejor, texto):
            return mejor
    return embellecer_haiku(texto, pj, pers, claude_exe) if usar_haiku else ''


def embellecer_opencode(texto, pj='claude', pers='normal', limite_s=60):
    """11-12: la entrada del diario por OpenCode (mismo motor y modelo de la charla, `opencode_modelo`).
 '' si falló (entonces se usa embellecer_haiku, si toca, o queda la entrada local, como siempre)."""
    if motor_ia is None:
        return ''
    try:
        return (motor_ia.texto_simple(SISTEMA_HAIKU, _entrada_haiku(texto, pj, pers), limite_s=limite_s,
                                      agente='textos_diario') or '').strip()
    except Exception:
        return ''


def embellecer_haiku(texto, pj='claude', pers='normal', claude_exe='claude', espera=60):
    trabajo = os.path.join(BASE, 'trabajo')
    args = [claude_exe, '-p', '--output-format', 'json', '--model', 'haiku', '--system-prompt', SISTEMA_HAIKU,
            '--tools', '', '--strict-mcp-config', '--mcp-config', os.path.join(BASE, 'mcp-vacio.json'),
            '--setting-sources', 'project', '--no-session-persistence']
    if os.path.exists(os.path.join(BASE, 'ajustes-claude-p.json')):
        args += ['--settings', os.path.join(BASE, 'ajustes-claude-p.json')]
    entrada = _entrada_haiku(texto, pj, pers)
    p = subprocess.run(args, input=entrada, cwd=trabajo, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=espera, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return ''
    return '' if r.get('is_error') else str(r.get('result') or '').strip()


# ------------------------------------------------------------------ voz (puro)
_LEER = re.compile(
    r'^(?:(?:y|oye|ya|a ver|dime|porfa|por favor)\s+)*'
    r'(?:(?:me\s+)?(?:lees|leerias|puedes leer(?:me)?|podrias leer(?:me)?)\s+|leeme\s+|lee\s+|cuentame\s+|'
    r'que (?:dice|cuenta)\s+|muestrame\s+)'
    r'(?:lo (?:que )?(?:escribiste|anotaste|pusiste) en\s+)?(?:tu|el) diario(?: (?:de hoy|de ayer|de anoche))?$')
_QUE_ESCRIBISTE = re.compile(
    r'^(?:(?:y|oye|dime|a ver)\s+)*(?:que|cuentame que|dime que) (?:escribiste|anotaste|pusiste)'
    r'(?: (?:hoy|ayer|anoche))?(?: en (?:tu|el) diario)?(?: (?:hoy|ayer|anoche))?$')


def entender(texto):
    """'hoy' | 'ayer' | 'ultima' | None (puro: no hace nada)."""
    n = _norm(texto)
    n = re.sub(r'^(?:claude|oye claude|hey claude|claude|claude|claude|claude)\s+', '', n)
    n = re.sub(r'\s+(?:claude|porfa|por favor|po)$', '', n).strip()
    if not n or len(n.split()) > 14:
        return None
    if _LEER.match(n):
        if re.search(r'\b(ayer|anoche)\b', n):
            return 'ayer'
        return 'hoy' if re.search(r'\bhoy\b', n) else 'ultima'
    if _QUE_ESCRIBISTE.match(n):
        if 'diario' not in n and not re.search(r'\b(hoy|ayer|anoche)\b', n):
            return None                       # "¿qué escribiste?" a secas puede ser otra cosa (dictado, notas)
        return 'ayer' if re.search(r'\b(ayer|anoche)\b', n) else 'hoy'
    return None


def respuesta(cual, reg=None, pj=None, pers=None, carpeta=None, hoy=None, **rutas):
    """Texto a decir para "léeme tu diario" (no guarda nada: lo de hoy, si aún no se escribe, se arma al vuelo)."""
    hoy = hoy or _hoy()
    if pj is None:
        pj, pers = personaje_actual()
    if cual == 'ayer':
        dia = hoy - dt.timedelta(days=1)
        c = leer(dia, carpeta)
        if not c:
            d = datos_del_dia(dia, reg, carpeta, **rutas)
            if not hay_algo(d):
                return 'Ayer no escribí nada en mi diario: casi no nos vimos.'
            c = armar(d, pj, pers)
        return 'Esto escribí ayer en mi diario: ' + c
    c = leer(hoy, carpeta)
    if c:
        return 'Esto escribí hoy en mi diario: ' + c
    d = datos_del_dia(hoy, reg, carpeta, **rutas)
    if hay_algo(d):
        return 'Todavía no termino la entrada de hoy (la escribo en la noche), pero va así: ' + armar(d, pj, pers)
    if cual == 'ultima':
        u = ultima(carpeta, hoy - dt.timedelta(days=1))
        if u:
            return 'Lo último que escribí fue el %s: %s' % (fecha_dicha(u[0]), u[1])
    return 'Hoy todavía no tengo nada que contar en mi diario.'
