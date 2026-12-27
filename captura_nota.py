"""Captura con nota (11-11, local, 0 tokens).
"Claude, guarda esto" / "guarda este momento" / "guarda esto con la nota revisar el error": saca una captura de la
pantalla donde está la ventana activa y la guarda en capturas\\ como guardado_<fecha>_<hora>[_<nota corta>].png, con un
.json al lado (fecha, hora, nota completa, programa activo; el título de la ventana solo si no es privado).
Transmitiendo (modo transmisión): NUNCA la pantalla principal; usa la 2.ª o se niega con aviso.
"¿Qué guardé hoy?" lee lo de hoy. "Muéstrame lo último que guardé" abre la imagen (en la 2.ª pantalla si hay).
entender() es puro (solo mira la frase). Config "captura_nota" (true)."""
import datetime as dt
import glob
import json
import os
import re
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CAPTURAS = os.path.join(BASE, 'capturas')
PREFIJO = 'guardado_'

# programas cuyo título puede tener cosas privadas (pestañas, chats, mensajes): no se guarda el título
_EXE_PRIVADOS = ('brave.exe', 'chrome.exe', 'msedge.exe', 'firefox.exe', 'opera.exe', 'whatsapp.exe', 'discord.exe',
                 'slack.exe', 'telegram.exe', 'outlook.exe', 'olk.exe', 'thunderbird.exe', 'signal.exe',
                 'keepass.exe', 'bitwarden.exe', '1password.exe', 'explorer.exe')
_TITULO_PRIVADO = re.compile(r'(?i)incognit|privad|inprivate|banco|contrase|password|clave|login|iniciar sesi|'
                             r'mensaje|mensajes|mail|whatsapp|chat|mensaje')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ entender (puro)
_NOMBRE = r'(?:(?:oye|hey|ya)\s+)?(?:claude|claudia|claude|claude|claude)\s*'
_GUARDA = (r'(?:guarda|guardame|guardate|guardar|guardemos|captura|capturame)\s+'
           r'(?:esto|eso|este momento|el momento|esta pantalla|la pantalla|lo que (?:estoy viendo|veo|hay en '
           r'(?:la )?pantalla))')
_RE_GUARDA = re.compile(r'^(?:puedes |podrias )?' + _GUARDA + r'(?:\s+(?:por favor|porfa))?'
                        r'(?:\s+(?:con (?:la |una )?nota|y (?:ponle|anota|pon) (?:la nota|de nota|como nota)?|'
                        r'nota|ponle|que diga|con el texto|anotando)\s*(?P<nota>.*))?$')
_RE_GUARDA_ORIG = re.compile(r'(?i)(?:con (?:la |una )?nota|ponle(?: de nota| la nota| como nota)?|nota|que diga|'
                             r'con el texto|anotando)\s*[:,.]?\s*(?P<nota>.+)$')
_RE_HOY = re.compile(r'^(?:que|cuales|cuantas|cuantos)\s+(?:cosas\s+|capturas\s+|momentos\s+)?'
                     r'(?:guarde|he guardado|guardaste|me guardaste|te pedi guardar|te pedi que guardaras)'
                     r'(?:\s+(?:hoy|ahora|en el dia|el dia de hoy))?$|'
                     r'^(?:dime|lee|leeme)\s+(?:lo|las cosas|las capturas|los momentos)\s+que\s+(?:guarde|he guardado)'
                     r'(?:\s+hoy)?$')
_RE_ULTIMA = re.compile(r'^(?:muestrame|muestra|abre|abreme|ensename|ensena|pasame|ver)\s+'
                        r'(?:lo ultimo que (?:guarde|te pedi guardar|guardaste)|el ultimo momento (?:que )?guardado|'
                        r'(?:la )?ultima captura(?: (?:que )?guardada| que guarde| con nota)?|lo que guarde(?: hoy)?|'
                        r'(?:las |mis )?capturas guardadas|lo ultimo guardado)$')


def _limpiar(n):
    n = re.sub(r'^' + _NOMBRE, '', n).strip()
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n).strip()
    return n


def entender(texto):
    """('guardar', nota | None) | ('hoy', None) | ('ultima', None) | None."""
    n = _limpiar(normalizar(texto))
    if not n or len(n.split()) > 30:
        return None
    m = _RE_GUARDA.match(n)
    if m:
        nota = None
        if m.group('nota'):
            mo = _RE_GUARDA_ORIG.search(str(texto or ''))      # la nota tal cual se dijo (con tildes)
            nota = (mo.group('nota') if mo else m.group('nota')).strip(' .,:;¡!¿?"\'')
            nota = re.sub(r'(?i)[\s,]+(?:claude|por favor|porfa)$', '', nota).strip(' .,') or None
        return ('guardar', nota)
    if _RE_HOY.match(n):
        return ('hoy', None)
    if _RE_ULTIMA.match(n):
        return ('ultima', None)
    return None


# ------------------------------------------------------------------ respuesta a "¿Le pongo una nota?"
_NO_NOTA = re.compile(r'^(?:no|nop|no gracias|nada|sin nota|asi esta bien|asi nomas|dejalo asi|dejala asi|'
                      r'no le pongas (?:nada|nota)|ninguna|ninguna nota|no hace falta|no importa|da lo mismo|'
                      r'no (?:es )?necesario|tal cual|asi)$')
_SI_SOLO = re.compile(r'^(?:si|sip|ya|ok|okey|dale|bueno|claro|si porfa|si por favor)$')
_PREF_NOTA = re.compile(r'(?i)^\s*(?:s[ií][,.]?\s+)?(?:ponle|pon|la nota es|nota|que diga|dile|escribe|anota)\s*'
                        r'[:,.]?\s*')
_ORDEN_NUEVA = re.compile(r'^(?:abre|cierra|apaga|prende|pon(?:me)? (?:musica|la cancion|un video|youtube)|'
                          r'reproduce|busca|pausa|detente|para|cancela|sube|baja|silencia|minimiza|maximiza)\b')


def respuesta_nota(texto):
    """('no', None) | ('si_vacio', None) | ('nota', texto) | ('otra', None) = era otra orden."""
    n = _limpiar(normalizar(texto))
    if not n:
        return ('si_vacio', None)
    if _NO_NOTA.match(n):
        return ('no', None)
    if _SI_SOLO.match(n):
        return ('si_vacio', None)
    if n in ('cancela', 'olvidalo', 'dejalo'):
        return ('no', None)
    if n in ('borrala', 'borra la captura', 'no la guardes', 'mejor no la guardes', 'borra eso'):
        return ('borrar', None)
    if _ORDEN_NUEVA.match(n):
        return ('otra', None)
    nota = _PREF_NOTA.sub('', str(texto or '')).strip(' .,:;¡!¿?"\'')
    nota = re.sub(r'(?i)^(?:claude|claudia)[,\s]+', '', nota).strip(' .,')
    return ('nota', nota) if nota else ('si_vacio', None)


# ------------------------------------------------------------------ guardar
def _corto(nota, largo=40):
    s = normalizar(nota).replace(' ', '-')
    s = re.sub(r'[^a-z0-9ñ-]', '', s)[:largo].strip('-')
    return s


def _ventana_activa():
    """(hwnd, exe, título) de la ventana del frente (solo la API de Windows: GetForegroundWindow)."""
    try:
        import ctypes
        import pc
        u = ctypes.windll.user32
        hwnd = pc._primer_plano()
        if not hwnd:
            return 0, '', ''
        exe = pc._exe_de_ventana(hwnd) or ''
        largo = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(largo + 1)
        u.GetWindowTextW(hwnd, buf, largo + 1)
        return hwnd, exe, buf.value
    except Exception:
        return 0, '', ''


def _rect_monitor(hwnd):
    """(izq, arriba, der, abajo, es_principal) de la pantalla de esa ventana (rcMonitor completo), o None."""
    try:
        import ctypes
        import ctypes.wintypes as w
        u = ctypes.windll.user32

        class INFO(ctypes.Structure):
            _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
        u.MonitorFromWindow.restype = ctypes.c_void_p
        u.MonitorFromWindow.argtypes = [ctypes.c_void_p, w.DWORD]
        hmon = u.MonitorFromWindow(ctypes.c_void_p(hwnd), 2)        # MONITOR_DEFAULTTONEAREST
        i = INFO()
        i.cbSize = ctypes.sizeof(INFO)
        if hmon and u.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(i)):
            r = i.rcMonitor
            return (r.left, r.top, r.right, r.bottom, bool(i.dwFlags & 1))
    except Exception:
        pass
    return None


def _monitores_completos():
    """[(izq, arriba, der, abajo, es_principal)] de cada pantalla (rcMonitor)."""
    try:
        import ctypes
        import ctypes.wintypes as w
        u = ctypes.windll.user32

        class INFO(ctypes.Structure):
            _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
        lista = []

        @ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
        def cada(hmon, hdc, rect, _):
            i = INFO()
            i.cbSize = ctypes.sizeof(INFO)
            if u.GetMonitorInfoW(hmon, ctypes.byref(i)):
                r = i.rcMonitor
                lista.append((r.left, r.top, r.right, r.bottom, bool(i.dwFlags & 1)))
            return True
        u.EnumDisplayMonitors(None, None, cada, 0)
        return lista
    except Exception:
        return []


def elegir_pantalla(rect_activa, monitores, transmitiendo):
    """(caja | None, aviso) -> caja = (izq, arriba, der, abajo) a capturar. Puro (para la prueba).
 Transmitiendo: nunca la principal (la 2.ª, o None = no se captura)."""
    if transmitiendo:
        if rect_activa and not rect_activa[4]:
            return rect_activa[:4], ''
        otra = next((m for m in monitores if not m[4]), None)
        if otra is None:
            return None, 'transmision'
        return otra[:4], 'segunda'
    if rect_activa:
        return rect_activa[:4], ''
    princ = next((m for m in monitores if m[4]), None)
    return (princ[:4] if princ else None), ''


def titulo_guardable(exe, titulo):
    """El título de la ventana solo si no puede ser privado (navegadores, chats, mensaje, contraseñas: nunca)."""
    if not titulo or (exe or '').lower() in _EXE_PRIVADOS or _TITULO_PRIVADO.search(titulo):
        return ''
    return titulo[:120]


def _nombre_programa(exe):
    e = (exe or '').lower().replace('.exe', '')
    return {'brave': 'Brave', 'chrome': 'Chrome', 'msedge': 'Edge', 'code': 'Visual Studio Code', 'winword': 'Word',
            'excel': 'Excel', 'powerpnt': 'PowerPoint', 'explorer': 'el explorador', 'discord': 'Discord',
            'slack': 'Slack', 'whatsapp': 'WhatsApp', 'steam': 'Steam', 'leagueclientux': 'el LoL',
            'league of legends': 'el LoL', 'electron': 'Claude', 'pythonw': 'Claudia', 'python': 'Claudia'}.get(e, e)


def guardar(nota=None, transmitiendo=False, carpeta=None, grab=None, activa=None, rect=None, monitores=None,
            ahora=None):
    """Saca y guarda la captura. Devuelve dict(ok, ruta, json, aviso) o dict(ok=False, motivo).
 grab/activa (hwnd, exe, título)/rect (pantalla de la activa)/monitores se cambian en las pruebas (sin capturar)."""
    carpeta = carpeta or CAPTURAS
    ahora = ahora or dt.datetime.now()
    hwnd, exe, titulo = activa if activa is not None else _ventana_activa()
    mons = monitores if monitores is not None else _monitores_completos()
    if rect is None and hwnd and activa is None:
        rect = _rect_monitor(hwnd)
    caja, aviso = elegir_pantalla(rect, mons, transmitiendo)
    if caja is None:
        return {'ok': False, 'motivo': aviso or 'sin_pantalla'}
    os.makedirs(carpeta, exist_ok=True)
    base = PREFIJO + ahora.strftime('%Y-%m-%d_%H-%M-%S')
    corto = _corto(nota) if nota else ''
    nombre = base + ('_' + corto if corto else '')
    ruta = os.path.join(carpeta, nombre + '.png')
    if grab is None:
        from PIL import ImageGrab
        ImageGrab.grab(bbox=caja, all_screens=True).save(ruta)
    else:
        grab(caja, ruta)
    datos = {'fecha': ahora.strftime('%Y-%m-%d'), 'hora': ahora.strftime('%H:%M:%S'), 'nota': nota or '',
             'programa': _nombre_programa(exe), 'exe': (exe or '').lower(), 'titulo': titulo_guardable(exe, titulo),
             'imagen': os.path.basename(ruta), 'transmitiendo': bool(transmitiendo)}
    rj = os.path.join(carpeta, nombre + '.json')
    with open(rj, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    return {'ok': True, 'ruta': ruta, 'json': rj, 'aviso': aviso, 'datos': datos}


def poner_nota(ruta_png, nota):
    """Agrega la nota a una captura ya guardada: renombra (png + json) con la nota corta y guarda la completa."""
    carpeta, nombre = os.path.split(ruta_png)
    base = re.match(r'(' + PREFIJO + r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d)', nombre)
    base = base.group(1) if base else os.path.splitext(nombre)[0]
    viejo_json = os.path.splitext(ruta_png)[0] + '.json'
    nuevo = base + ('_' + _corto(nota) if _corto(nota) else '')
    nueva_png = os.path.join(carpeta, nuevo + '.png')
    nuevo_json = os.path.join(carpeta, nuevo + '.json')
    datos = {}
    try:
        with open(viejo_json, encoding='utf-8') as f:
            datos = json.load(f)
    except Exception:
        pass
    if os.path.exists(ruta_png) and ruta_png != nueva_png:
        os.replace(ruta_png, nueva_png)
    datos.update(nota=nota, imagen=os.path.basename(nueva_png))
    with open(nuevo_json, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    if os.path.exists(viejo_json) and viejo_json != nuevo_json:
        os.remove(viejo_json)
    return nueva_png


def borrar(ruta_png):
    """"Cancela" justo tras guardar: se quita la captura recién sacada (es de Claude, recién creada)."""
    for r in (ruta_png, os.path.splitext(ruta_png)[0] + '.json'):
        try:
            os.remove(r)
        except Exception:
            pass


# ------------------------------------------------------------------ leer
def lista(carpeta=None, dia=None):
    """[datos] de lo guardado (más viejo primero). dia = 'YYYY-MM-DD' para filtrar."""
    carpeta = carpeta or CAPTURAS
    res = []
    for rj in sorted(glob.glob(os.path.join(carpeta, PREFIJO + '*.json'))):
        try:
            with open(rj, encoding='utf-8') as f:
                d = json.load(f)
        except Exception:
            continue
        if dia and d.get('fecha') != dia:
            continue
        d['_png'] = os.path.join(carpeta, d.get('imagen') or os.path.basename(rj)[:-5] + '.png')
        res.append(d)
    return res


def _hora_dicha(hhmmss):
    try:
        h, m = int(hhmmss[:2]), int(hhmmss[3:5])
        return '%d:%02d' % (h, m)
    except Exception:
        return hhmmss


def frase_hoy(carpeta=None, ahora=None):
    ahora = ahora or dt.datetime.now()
    hoy = lista(carpeta, ahora.strftime('%Y-%m-%d'))
    if not hoy:
        return 'Hoy no has guardado nada. Dime "guarda esto" cuando quieras guardar un momento.'
    partes = []
    for d in hoy[-6:]:
        que = ('"%s"' % d['nota']) if d.get('nota') else ('sin nota, en %s' % d['programa'] if d.get('programa')
                                                            else 'sin nota')
        partes.append('a las %s, %s' % (_hora_dicha(d.get('hora', '')), que))
    n = len(hoy)
    texto = 'Hoy guardaste %d cosa%s: %s.' % (n, '' if n == 1 else 's', '; '.join(partes))
    if n > 6:
        texto += ' Te dije las últimas 6; el resto está en la carpeta capturas.'
    return texto


def ultima(carpeta=None):
    """datos de lo último guardado (con '_png') o None."""
    todo = [d for d in lista(carpeta) if os.path.exists(d['_png'])]
    return todo[-1] if todo else None
