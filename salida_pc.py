"""Salida de audio de TODO el PC (la predeterminada de Windows), 28-10.

"Claude, cambia la salida de audio (a los audífonos / al Samsung)" cambia la salida de Windows, no la de Claude
(Claude tiene la suya en config.json "salida"; esa se cambia con "suena por ..." o el menú Parlantes).
Usa pycaw (PolicyConfig de Windows, sin teclas ni mouse). Cada llamada corre en un hilo propio con COM iniciado.
"""
import re
import threading
import unicodedata

# salidas virtuales que no se nombran al listar (igual se pueden elegir por nombre)
_OCULTAS = ('steam streaming',)
_GENERICOS = ('altavoces', 'speakers', 'auriculares', 'headphones', 'audifonos', 'headset')
_SINONIMOS = {
    'audifonos': ('auricular', 'headphone', 'headset', 'audifono', 'cascos'),
    'auriculares': ('auricular', 'headphone', 'headset', 'audifono'),
    'cascos': ('auricular', 'headphone', 'headset', 'audifono'),
    'parlantes': ('altavoces', 'speakers'),
    'parlante': ('altavoces', 'speakers'),
    'altavoces': ('altavoces', 'speakers'),
    'tele': ('samsung',), 'televisor': ('samsung',), 'television': ('samsung',), 'tv': ('samsung',),
    'digital': ('digital output',), 'optica': ('digital output',),
}
_RELLENO = {'los', 'las', 'del', 'que', 'dice', 'salida', 'audio', 'sonido', 'computador', 'compu', 'equipo',
            'por', 'para', 'con', 'una', 'uno', 'esa', 'ese', 'ahora', 'porfa', 'favor', 'claude', 'cambia', 'pon',
            'ponme', 'usa', 'pasa', 'cambiala', 'cambialo'}


def _norm(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9 ]+', ' ', t)


def _en_hilo(fn, *args):
    """Corre fn en un hilo con COM iniciado (pycaw lo necesita) y devuelve su resultado o lanza su error."""
    caja = {}

    def correr():
        # cierres COM 11-11: multihilo como todo Claudia (antes STA = objetos liberados en otro hilo = access
        # violation); los objetos COM se liberan aquí (gc) antes de cerrar COM de este hilo
        import comtypes
        ini = False
        try:
            comtypes.CoInitializeEx(0)                   # COINIT_MULTITHREADED
            ini = True
        except OSError:
            pass
        try:
            caja['r'] = fn(*args)
        except Exception as e:
            caja['e'] = e.with_traceback(None)
        finally:
            try:
                import gc
                gc.collect()
            except Exception:
                pass
            if ini:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
    h = threading.Thread(target=correr, daemon=True, name='salida_pc')
    h.start()
    h.join(10)
    if 'e' in caja:
        raise caja['e']
    if 'r' not in caja:
        raise TimeoutError('Windows no respondió al listar las salidas de audio')
    return caja['r']


def _listar():
    from pycaw.utils import AudioUtilities
    from pycaw.constants import EDataFlow, DEVICE_STATE
    pred = ''
    try:
        enum = AudioUtilities.GetDeviceEnumerator()
        pred = enum.GetDefaultAudioEndpoint(EDataFlow.eRender.value, 1).GetId()   # 1 = eMultimedia
    except Exception:
        pass
    salidas = []
    for d in AudioUtilities.GetAllDevices(EDataFlow.eRender.value, DEVICE_STATE.ACTIVE.value):
        if d.FriendlyName:
            salidas.append({'id': d.id, 'nombre': d.FriendlyName, 'actual': d.id == pred})
    return salidas


def listar():
    """[{'id', 'nombre', 'actual'}] de las salidas activas del PC."""
    return _en_hilo(_listar)


def _cambiar(dev_id):
    from pycaw.utils import AudioUtilities
    from pycaw.constants import ERole
    AudioUtilities.SetDefaultDevice(dev_id, [ERole.eConsole, ERole.eMultimedia, ERole.eCommunications])
    return True


def cambiar(dev_id):
    """Deja esa salida como predeterminada de Windows (consola, multimedia y comunicaciones)."""
    return _en_hilo(_cambiar, dev_id)


def nombre_hablado(nombre):
    """'Altavoces (Realtek(R) Audio)' -> 'Altavoces Realtek'; 'SAMSUNG (NVIDIA High Definition Audio)' -> 'Samsung'."""
    m = re.match(r'^\s*(.*?)\s*\((.*)\)\s*$', nombre or '')
    base, marca = (m.group(1), m.group(2)) if m else (nombre or '', '')
    marca = re.sub(r'\(R\)|\(TM\)|High Definition Audio|\bAudio\b', '', marca).strip()
    if base.isupper() and len(base) > 3:
        base = base.capitalize()
    if _norm(base).strip() in _GENERICOS and marca:
        return '%s %s' % (base, marca)
    return base or marca


# Apodos (30-10, config "salidas_apodos" {trozo del nombre real: apodo}): Claude dice el apodo y lo entiende, con
# estas formas habladas (y el apodo mismo). Nada se renombra en Windows.
_VARIANTES = {
    'tele': ('tele', 'teles', 'tv', 'teve', 'televisor', 'television', 'televisora'),
    'audifonos': ('audifonos', 'audifono', 'auriculares', 'auricular', 'cascos', 'audifon', 'headphones'),
    'nvidia': ('nvidia', 'envidia', 'nvidea', 'envidea', 'en vidia', 'n vidia', 'invidia'),
    'monitor': ('monitor', 'monitores', 'pantalla'),
}
_ARTICULO = {'tele': 'la', 'television': 'la', 'televisor': 'el', 'audifonos': 'los', 'auriculares': 'los',
             'parlantes': 'los', 'cascos': 'los', 'monitor': 'el', 'pantalla': 'la'}


def _n1(t):
    return ' '.join(_norm(t).split())


def poner_apodos(salidas, apodos):
    """Copia de salidas con 'apodo' en las que calzan con un trozo de "salidas_apodos". Si un dispositivo calza con
 varios trozos gana el más específico (el que calza con menos dispositivos; a igualdad, el más largo): así
 "nvidia" no le gana a "lc32" ni a "samsung", que también dicen NVIDIA en su nombre."""
    apodos = {_n1(k): v for k, v in (apodos or {}).items() if _n1(k) and (v or '').strip()}
    salidas = [dict(s) for s in salidas]
    cuantos = {k: sum(1 for s in salidas if k in _n1(s['nombre'])) for k in apodos}
    for s in salidas:
        ns = _n1(s['nombre'])
        cand = [k for k in apodos if k in ns]
        if cand:
            k = min(cand, key=lambda k: (cuantos[k], -len(k)))
            s['apodo'] = apodos[k].strip()
        else:
            s.pop('apodo', None)
    return salidas


def con_articulo(apodo):
    """'tele' -> 'la tele', 'audífonos' -> 'los audífonos'; un apodo desconocido (NVIDIA) va tal cual."""
    art = _ARTICULO.get(_n1(apodo))
    return '%s %s' % (art, apodo) if art else apodo


def nombre_para_decir(s):
    """Lo que Claude dice de una salida: su apodo con artículo, o el nombre corto de Windows."""
    if s.get('apodo'):
        return con_articulo(s['apodo'])
    return nombre_hablado(s['nombre'])


def _dice_apodo(n, apodo):
    """¿Lo dicho (normalizado) nombra este apodo? Palabra completa, con sus variantes habladas."""
    a = _n1(apodo)
    formas = set(_VARIANTES.get(a, ())) | {a}
    for clave, vs in _VARIANTES.items():         # "audífono" configurado en singular, etc.
        if a in vs:
            formas |= set(vs) | {clave}
    texto = ' %s ' % ' '.join(n.split())
    return any(' %s ' % f in texto for f in formas if f)


def visibles(salidas):
    return [s for s in salidas if not any(o in _norm(s['nombre']) for o in _OCULTAS)]


def elegir(dicho, salidas):
    """La salida que nombra lo dicho ("los audífonos", "el samsung", "altavoces realtek"); None si no calza o hay empate.
 "la otra"/"cámbiala" sin nombre: si hay solo 2 visibles, la que no está puesta."""
    n = _norm(dicho)
    palabras = [w for w in n.split() if len(w) > 1 and w not in _RELLENO and w != 'pc']
    if not palabras or palabras in (['la', 'otra'], ['otra'], ['el', 'otro'], ['otro']):
        vis = visibles(salidas)
        if len(vis) == 2:
            return next((s for s in vis if not s['actual']), None)
        return None
    palabras = [w for w in palabras if w not in ('la', 'el', 'al', 'de', 'a')]
    puntaje = []
    for s in salidas:
        ns = _norm(s['nombre'])
        p = sum(1 for w in palabras if (len(w) > 2 and w in ns) or any(x in ns for x in _SINONIMOS.get(w, ())))
        if s.get('apodo') and _dice_apodo(n, s['apodo']):
            p += 2                                  # 30-10: el apodo dicho ("la tele", "los audífonos") manda
        if not any(o in ns for o in _OCULTAS):
            p += 0.1                                # a igual puntaje gana la real, no la de Steam
        puntaje.append((p, s))
    puntaje.sort(key=lambda x: -x[0])
    if puntaje and puntaje[0][0] >= 1 and (len(puntaje) == 1 or puntaje[0][0] - puntaje[1][0] >= 0.5):
        return puntaje[0][1]
    return None
