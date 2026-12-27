"""Claude aprende de su diario, sin gastar tokens y sin aplicar nada sola.

Qué anota (memoria\\aprendizaje.jsonl, solo frases que le dijiste a Claude; máximo ~1000 líneas):
 - 'claude': pedido que fue a Claude, y las acciones [ACCION: ...] que Claude devolvió (si hubo).
 - 'local': pedido que se resolvió con un comando local.
Qué propone ("Claude, revisa tu diario", o "¿cuántas automejoras tienes?"; desde el 24-10 ya no avisa sola al abrir:
toca_aviso() queda solo para las pruebas):
 - nombre: una palabra parecida a Claude/Claudio/Claudia que no reconoció 3 o más veces (diario 'casi_nombre').
 Nunca propone palabras comunes ni nombres de personas reales (ej. "mikel", "miguel", "cuando").
 - atajo: la misma frase fue a Claude 3 o más veces y Claude siempre pidió la misma acción segura
 (música, clima, calendario, abrir un juego...): la próxima vez se hace sin Claude.
 - correccion: dijiste A, fue a Claude, y antes de 40 s dijiste B (parecida) que sí funcionó, 2 o más veces:
 se agrega "A -> B" a correcciones.json.
Cada propuesta se aplica solo si el usuario dice "sí"; si dice "no", no se vuelve a proponer.
Lo aprendido queda en memoria\\aprendido.json (nombres_extra, atajos, rechazadas)."""
import datetime as dt
import difflib
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'memoria')
RUTA_CORRECCIONES = os.path.join(BASE, 'correcciones.json')   # las pruebas lo cambian
_lock = threading.Lock()

MIN_NOMBRE = 3          # veces que debe repetirse una casi_nombre para proponerla
MIN_ATAJO = 3           # veces que la misma frase debe ir a Claude con la misma acción
MIN_CORRECCION = 2      # veces que debe repetirse el par "lo oído mal -> lo que funcionó"
DIAS = 30               # solo mira lo de los últimos 30 días
AVISO_DIAS = 7          # aviso semanal

# acciones que se pueden volver atajo (las que piden confirmación o cambian cosas delicadas, no)
SEGURAS = {'musica', 'play', 'pausa', 'siguiente', 'anterior', 'volumen', 'clima', 'calendario', 'juego', 'abrir',
           'pagina', 'youtube', 'barra', 'captura'}
# palabras que nunca se proponen como nombre: comunes en castellano o nombres de personas reales. Si Claude
# despertara con ellas, se activaría hablando de otra cosa o con otra persona ("Mikel, pásame eso").
NUNCA_NOMBRE = set('''cuando cuanto cuantos claro clara claros mira miro mire misma mismo mismos chico chica cuidado
jardin jarro jarra jarras para pari parece veis ves vez jai hay ahi ay hoy muy mucho mucha micro mica mico
mika mike mikel miguel micaela michel michael nicolas nicole nicol nico niko quico kiko claudia claudio
marvin mario marcos martin javier xavier jaime julio lucio cuidado comida quieto quieta
aqui asi casi dime dice digo mijo mija mijito mi mis milo mimo mike micky miki mikki'''.split())


def _ruta(nombre):
    return os.path.join(CARPETA, nombre)


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return ' '.join(re.sub(r'[^a-z0-9ñ ]+', ' ', t).split())


def _quitar_interpretacion(frase):
    return re.sub(r'\s*\[Interpretaci[oó]n:.*$', '', frase or '', flags=re.S).strip()


# ----------------------------------------------------------------- lo aprendido
def cargar():
    try:
        with open(_ruta('aprendido.json'), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    d.setdefault('nombres_extra', [])
    d.setdefault('atajos', {})
    d.setdefault('atajos_orden', {})          # frase -> orden local que el intérprete (Haiku) siempre le daba
    d.setdefault('rechazadas', [])
    d.setdefault('ultimo_aviso', '')
    return d


def guardar(d):
    with _lock:
        os.makedirs(CARPETA, exist_ok=True)
        tmp = _ruta('aprendido.json.tmp')
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _ruta('aprendido.json'))


def nombres_extra():
    return [w for w in cargar()['nombres_extra'] if re.match(r'^[a-zñ]{3,12}$', w)]


def atajo(n):
    """Frase normalizada -> (tipo, arg) si es un atajo aprendido (aceptado por el usuario), o None."""
    a = cargar()['atajos'].get(normalizar(n))
    if a and a[0] in SEGURAS:
        return a[0], a[1]
    return None


def atajo_orden(n):
    """Frase normalizada -> orden local aceptada (ej. "deja youtube en la primera pantalla" -> "pasa youtube a la
 pantalla 1"), para no esperar al intérprete. None si no hay."""
    o = cargar()['atajos_orden'].get(normalizar(n))
    return o if isinstance(o, str) and o.strip() else None


# ----------------------------------------------------------------- registro (sin tokens)
def anotar(tipo, frase, acciones=None, carpeta=None, orden=None):
    """tipo 'claude' (con las acciones que devolvió Claude), 'local' o 'interpretada' (el intérprete la convirtió en
 `orden` y funcionó, o el usuario dijo "sí" a su pregunta). carpeta: la del diario en uso (las pruebas usan una
 carpeta aparte; así nunca escriben en memoria\\aprendizaje.jsonl del usuario)."""
    frase = _quitar_interpretacion(frase)
    if not frase or tipo not in ('claude', 'local', 'interpretada'):
        return
    ev = {'t': time.strftime('%Y-%m-%d %H:%M:%S'), 'tipo': tipo, 'frase': frase[:150]}
    if acciones:
        ev['acciones'] = [[str(a), str(b)[:80]] for a, b in acciones[:4]]
    if orden:
        ev['orden'] = str(orden)[:120]
    try:
        with _lock:
            carpeta = carpeta or CARPETA
            os.makedirs(carpeta, exist_ok=True)
            ruta = os.path.join(carpeta, 'aprendizaje.jsonl')
            with open(ruta, 'a', encoding='utf-8') as f:
                f.write(json.dumps(ev, ensure_ascii=False) + '\n')
            if os.path.getsize(ruta) > 300_000:          # ~1000 líneas: deja la mitad más nueva
                with open(ruta, encoding='utf-8') as f:
                    lineas = f.readlines()
                with open(ruta, 'w', encoding='utf-8') as f:
                    f.writelines(lineas[len(lineas) // 2:])
    except OSError:
        pass


def _leer(ruta, dias=DIAS):
    limite = (dt.datetime.now() - dt.timedelta(days=dias)).strftime('%Y-%m-%d')
    res = []
    try:
        with open(ruta, encoding='utf-8', errors='replace') as f:
            for linea in f:
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                if ev.get('t', '') >= limite:
                    res.append(ev)
    except OSError:
        pass
    return res


def _t(ev):
    try:
        return time.mktime(time.strptime(ev['t'], '%Y-%m-%d %H:%M:%S'))
    except (KeyError, ValueError):
        return 0.0


# ----------------------------------------------------------------- propuestas
# 12-11 ("_antes_nico_iku"): función palabra -> True si esa palabra YA despierta a Claude (claudia.py la conecta con
# NOMBRES al cargar). Así no se vuelve a proponer como nombre algo que ya funciona (pasó con "iku").
YA_DESPIERTA = None


def propuestas(ruta_diario=None, ruta_eventos=None, ya_despierta=None):
    """Lista de propuestas nuevas (ni aplicadas ni rechazadas), las más repetidas primero.
 ya_despierta: función palabra -> bool (por defecto YA_DESPIERTA); las que ya despiertan no se proponen."""
    ya_despierta = ya_despierta or YA_DESPIERTA
    d = cargar()
    rechazadas = set(d['rechazadas'])
    res = []
    # 1) nombres casi oídos
    cuenta = {}
    for ev in _leer(ruta_diario or _ruta('diario.jsonl')):
        if ev.get('tipo') == 'casi_nombre':
            w = normalizar(ev.get('palabra', ''))
            if w:
                cuenta[w] = cuenta.get(w, 0) + 1
    for w, c in sorted(cuenta.items(), key=lambda x: -x[1]):
        if (c >= MIN_NOMBRE and w not in NUNCA_NOMBRE and w not in d['nombres_extra'] and 'nombre:' + w not in rechazadas
                and re.match(r'^[a-zñ]{3,12}$', w)
                and difflib.SequenceMatcher(None, w, 'claude').ratio() >= 0.5
                and not _ya_despierta(ya_despierta, w)):
            res.append({'tipo': 'nombre', 'palabra': w, 'veces': c})
    eventos = _leer(ruta_eventos or _ruta('aprendizaje.jsonl'))
    # 2) atajos: misma frase -> misma acción segura, 3 o más veces
    grupos = {}
    for ev in eventos:
        if ev.get('tipo') == 'claude' and ev.get('acciones') and len(ev['acciones']) == 1:
            tipo, arg = ev['acciones'][0]
            if tipo in SEGURAS:
                clave = normalizar(ev['frase'])
                grupos.setdefault(clave, {}).setdefault((tipo, arg), 0)
                grupos[clave][(tipo, arg)] += 1
    for frase, acciones in grupos.items():
        if len(acciones) != 1 or not frase or frase in d['atajos'] or 'atajo:' + frase in rechazadas:
            continue                             # Claude no siempre pidió lo mismo: no es seguro
        (tipo, arg), c = next(iter(acciones.items()))
        if c >= MIN_ATAJO and len(frase.split()) <= 12:
            res.append({'tipo': 'atajo', 'frase': frase, 'accion': [tipo, arg], 'veces': c})
    # 2b) atajos de orden: el intérprete convirtió la misma frase en la misma orden local 3 o más veces
    ordenes = {}
    for ev in eventos:
        if ev.get('tipo') == 'interpretada' and ev.get('orden'):
            clave = normalizar(ev['frase'])
            ordenes.setdefault(clave, {}).setdefault(ev['orden'], 0)
            ordenes[clave][ev['orden']] += 1
    for frase, os_ in ordenes.items():
        if (len(os_) != 1 or not frase or frase in d['atajos_orden'] or 'orden:' + frase in rechazadas
                or len(frase.split()) > 12):
            continue
        orden, c = next(iter(os_.items()))
        if c >= MIN_ATAJO and normalizar(orden) != frase and not re.search(
                r'\b(apaga|reinicia|bloquea|cierra la sesion|borra|elimina|desinstala|solo muestra|extiende|duplica)\b', normalizar(orden)):
            res.append({'tipo': 'atajo_orden', 'frase': frase, 'orden': orden, 'veces': c})
    # 3) correcciones: A fue a Claude y antes de 40 s B (parecida) funcionó local
    pares = {}
    for a, b in zip(eventos, eventos[1:]):
        if (a.get('tipo') == 'claude' and not a.get('acciones') and b.get('tipo') in ('local', 'interpretada')
                and 0 < _t(b) - _t(a) <= 40):
            na, nb = normalizar(a['frase']), normalizar(b['frase'])
            if na and nb and na != nb and len(na.split()) <= 6 and difflib.SequenceMatcher(None, na, nb).ratio() >= 0.5:
                pares.setdefault((na, nb), [0, b['frase']])
                pares[(na, nb)][0] += 1
    for (na, nb), (c, original) in pares.items():
        if c >= MIN_CORRECCION and 'corr:' + na not in rechazadas:
            res.append({'tipo': 'correccion', 'de': na, 'a': original.strip(' .'), 'veces': c})
    return sorted(res, key=lambda p: -p['veces'])


def _ya_despierta(f, w):
    try:
        return bool(f and f(w))
    except Exception:
        return False


def pregunta(p):
    """Texto hablado para proponer una regla."""
    if p['tipo'] == 'nombre':
        return ('%d veces oí "%s" al comienzo de una frase. ¿Lo tomo como si me llamaras, igual que Claude?'
                % (p['veces'], p['palabra']))
    if p['tipo'] == 'atajo':
        return ('%d veces me dijiste "%s" y Claude siempre hizo %s. ¿Lo hago sola la próxima vez, sin preguntarle?'
                % (p['veces'], p['frase'], _accion_hablada(p['accion'])))
    if p['tipo'] == 'atajo_orden':
        return ('%d veces me dijiste "%s" y era "%s". ¿Lo entiendo así al tiro la próxima vez?'
                % (p['veces'], p['frase'], p['orden']))
    return ('%d veces entendí "%s" y después lo dijiste como "%s". ¿Corrijo eso sola de ahora en adelante?'
            % (p['veces'], p['de'], p['a']))


def _accion_hablada(a):
    tipo, arg = a
    nombres = {'musica': 'poner música', 'play': 'reanudar', 'pausa': 'pausar', 'siguiente': 'pasar a la siguiente',
               'anterior': 'volver a la anterior', 'volumen': 'cambiar el volumen', 'clima': 'decirte el clima',
               'calendario': 'revisar tu calendario', 'juego': 'abrir el juego', 'abrir': 'abrir',
               'pagina': 'abrir la página', 'youtube': 'buscar en YouTube', 'barra': 'cambiar la barra de tareas',
               'captura': 'sacar una captura'}
    return nombres.get(tipo, tipo) + (' ' + arg if arg else '')


def aplicar(p):
    """Aplica una propuesta aceptada. Devuelve la frase para confirmar."""
    d = cargar()
    if p['tipo'] == 'nombre':
        if p['palabra'] not in d['nombres_extra']:
            d['nombres_extra'].append(p['palabra'])
        guardar(d)
        return 'Listo, ahora también despierto con "%s".' % p['palabra']
    if p['tipo'] == 'atajo':
        d['atajos'][p['frase']] = list(p['accion'])
        guardar(d)
        return 'Listo, la próxima vez lo hago al tiro.'
    if p['tipo'] == 'atajo_orden':
        d['atajos_orden'][p['frase']] = p['orden']
        guardar(d)
        return 'Listo, la próxima vez lo entiendo al tiro.'
    ruta = RUTA_CORRECCIONES
    with _lock:
        with open(ruta, encoding='utf-8') as f:
            c = json.load(f)
        patron = r'^\W*' + r'\W+'.join(re.escape(w) for w in p['de'].split()) + r'\W*$'
        if not any(r.get('de') == patron for r in c.get('correcciones', [])):
            c.setdefault('correcciones', []).append(
                {'de': patron, 'a': p['a'], 'ejemplo': '%s -> %s (aprendida del diario %s)'
                 % (p['de'], p['a'], time.strftime('%d-%m-%Y'))})
            tmp = ruta + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(c, f, ensure_ascii=False, indent=2)
            os.replace(tmp, ruta)
    return 'Listo, lo corrijo sola desde ahora.'


def rechazar(p):
    d = cargar()
    clave = {'nombre': 'nombre:%s', 'atajo': 'atajo:%s', 'atajo_orden': 'orden:%s', 'correccion': 'corr:%s'}[p['tipo']] % (
        p.get('palabra') or p.get('frase') or p.get('de'))
    if clave not in d['rechazadas']:
        d['rechazadas'].append(clave)
    guardar(d)


def mas_pedidos_sin_comando(ruta_diario=None, n=3):
    """Los pedidos a Claude que más se repiten (para contarle al usuario qué falta). [(frase, veces)]"""
    cuenta = {}
    for ev in _leer(ruta_diario or _ruta('diario.jsonl')):
        if ev.get('tipo') == 'fue_a_claude':
            f = _quitar_interpretacion(ev.get('frase', ''))
            clave = normalizar(f)
            if clave:
                cuenta.setdefault(clave, [f, 0])
                cuenta[clave][1] += 1
    return [(f, c) for f, c in sorted(cuenta.values(), key=lambda x: -x[1]) if c >= 2][:n]


def toca_aviso(hoy=None):
    """True una vez por semana, si hay propuestas nuevas (marca el aviso al devolver True)."""
    hoy = hoy or dt.date.today()
    d = cargar()
    try:
        ultimo = dt.date.fromisoformat(d['ultimo_aviso'])
    except ValueError:
        ultimo = None
    if ultimo and (hoy - ultimo).days < AVISO_DIAS:
        return False
    if not propuestas():
        return False
    d['ultimo_aviso'] = hoy.isoformat()
    guardar(d)
    return True
