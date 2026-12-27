"""Minimizar ventanas por voz ("minimiza el símbolo del sistema", "minimiza Brave", "minimiza todo"), sin Claude.
Usa la API de ventanas de Windows (ShowWindow), nunca teclado ni mouse. Nunca toca a Claude 3D, la burbuja de
Claudia ni la barra de tareas."""
import ctypes
import ctypes.wintypes as w
import os
import re
import unicodedata

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
SW_MINIMIZE = 6
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
PROPIOS = {'electron.exe', 'python.exe', 'pythonw.exe'}         # Claude 3D y la burbuja de Claudia
CLASES_SISTEMA = {'Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'}

# palabras dichas -> programas (exe) o texto del título
SINONIMOS = [
    (r'simbolo del sistema|cmd|c m d|ce eme de|se eme de|consola|terminal|powershell|linea de comandos?|ventana negra',
     {'cmd.exe', 'windowsterminal.exe', 'powershell.exe', 'pwsh.exe', 'conhost.exe', 'openconsole.exe'}),
    (r'navegador|brave|internet', {'brave.exe'}),
    (r'explorador|carpetas?|archivos', {'explorer.exe'}),
    (r'steam', {'steamwebhelper.exe', 'steam.exe'}),
    (r'discord', {'discord.exe'}),
    (r'slack', {'slack.exe'}),
    (r'spotify', {'spotify.exe'}),
    (r'bloc de notas|notepad', {'notepad.exe'}),
    (r'visual studio code|vs ?code|code', {'code.exe'}),
]


def _norm(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ ]+', ' ', t).strip()


def _exe(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return '', pid.value
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = w.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower(), pid.value
    finally:
        kernel32.CloseHandle(h)
    return '', pid.value


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        return False
    return bool(v.value)


def ventanas():
    """[(hwnd, título, exe)] de las ventanas normales visibles y no minimizadas (sin Claude, Claudia ni el sistema)."""
    res = []
    propio = os.getpid()

    @ctypes.WINFUNCTYPE(ctypes.c_bool, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or user32.GetWindow(hwnd, 4):   # 4 = dueño
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW or _cloaked(hwnd):
            return True
        largo = user32.GetWindowTextLengthW(hwnd)
        if not largo:
            return True
        clase = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, clase, 256)
        if clase.value in CLASES_SISTEMA:
            return True
        titulo = ctypes.create_unicode_buffer(largo + 1)
        user32.GetWindowTextW(hwnd, titulo, largo + 1)
        exe, pid = _exe(hwnd)
        if pid == propio or exe in PROPIOS:
            return True
        res.append((hwnd, titulo.value, exe))
        return True
    user32.EnumWindows(cada, 0)
    return res


def entender(n):
    """n normalizado -> ('todo', None) | ('una', 'lo que dijo') | None."""
    m = re.match(r'^(?:y |ahora )?(?:minimiza(?:me|la|lo|las|los)?|minimizar|esconde(?:me)?|baja)\s+(.+)$', n)
    if not m:
        return None
    resto = m.group(1).strip()
    if m.group(0).startswith(('baja', 'esconde')) and not re.search(r'\bventanas?\b', resto):
        return None                             # "baja el volumen", "esconde la burbuja": no son ventanas
    resto = re.sub(r'^(?:la |el |las |los |esa |esta |)(?:ventana |ventanas |app |aplicacion |programa )?(?:de |del )?',
                   '', resto).strip()
    if re.match(r'^(todo|todas?|todos|todas las ventanas|las ventanas)$', resto) or resto in ('', 'ventanas'):
        return ('todo', None)
    if re.search(r'\b(burbuja|claude|claudia|claudio|volumen|musica|barra)\b', resto):
        return None
    return ('una', resto)


def minimizar(consulta=None):
    """Minimiza la(s) ventana(s) pedida(s) (o todas si consulta es None). Devuelve una frase."""
    lista = ventanas()
    if consulta is None:
        for hwnd, _, _ in lista:
            user32.ShowWindow(hwnd, SW_MINIMIZE)
        return 'Listo, minimicé %d ventanas.' % len(lista) if lista else 'No hay ventanas abiertas para minimizar.'
    q = _norm(consulta)
    exes = set()
    for patron, e in SINONIMOS:
        if re.search(r'\b(%s)\b' % patron, q):
            exes |= e
    elegidas = [x for x in lista if x[2] in exes] if exes else []
    if not elegidas:
        palabras = [p for p in q.split() if len(p) > 2]
        elegidas = [x for x in lista if palabras and all(p in _norm(x[1]) + ' ' + x[2] for p in palabras)]
    if not elegidas:
        return 'No encontré una ventana abierta de %s.' % consulta
    for hwnd, _, _ in elegidas:
        user32.ShowWindow(hwnd, SW_MINIMIZE)
    return 'Listo, la minimicé.' if len(elegidas) == 1 else 'Listo, minimicé %d ventanas.' % len(elegidas)
