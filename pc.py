"""pc.py - Controles locales del PC para Claudia/Claude (rápidos y sin gastar tokens).

Juegos (Steam, Riot, Epic y accesos directos), programas, carpetas, YouTube en Brave, notas,
recordatorios, captura de pantalla, bloquear el PC y modo de pantallas.
Nunca envía teclas ni clics: todo se abre con os.startfile / Start-Process / argumentos de programas.
Única excepción: teclas_pagina() (recargar y bajar/subir en YouTube) manda F5 / Av Pág / Re Pág solo a la ventana
de la app de YouTube (Brave Apps), después de traerla al frente y comprobar antes de cada tecla que es la ventana
activa. Desde el 24-10 YouTube se abre por defecto en Brave normal (config.json "youtube_en": "navegador"): ahí no se
manda ninguna tecla (teclas_pagina avisa que no se puede). Con "youtube_en": "app" todo vuelve a la app.
Lo usan claudia.py (comandos de voz) y pc_cli.py (para Claude en modo control total).
"""
import ctypes
import datetime as dt
import difflib
import glob
import json
import os
import re

import datos_trabajo as DT     # 20-11: datos del trabajo en memoria (no se suben al repositorio)
import subprocess
import threading
import time
import unicodedata

import si_no                    # sí / no a las preguntas: oka, bueno, perfecto, nel... (27-10)

BASE = os.path.dirname(os.path.abspath(__file__))
NOTAS_DIR = os.path.join(BASE, 'notas')
NOTAS = os.path.join(NOTAS_DIR, 'notas.md')
NOTAS_BORRADAS = os.path.join(NOTAS_DIR, 'borradas.md')
RECORDATORIOS = os.path.join(NOTAS_DIR, 'recordatorios.json')
CAPTURAS = os.path.join(BASE, 'capturas')
CACHE = os.path.join(BASE, 'pc_cache.json')
ESTADO = os.path.join(BASE, 'pc_estado.json')
BRAVE = r'C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe'
SIN_VENTANA = 0x08000000

STEAM_LIBRERIAS = [r'C:\Program Files (x86)\Steam\steamapps', r'D:\SteamLibrary\steamapps']
RIOT_CLIENTES = [r'C:\Riot Games\Riot Client\RiotClientServices.exe', r'D:\Riot Games\Riot Client\RiotClientServices.exe']
RIOT_JUEGOS = [('League of Legends', 'League of Legends', 'league_of_legends'),
               ('Teamfight Tactics', 'Teamfight Tactics', 'league_of_legends'),
               ('VALORANT', 'VALORANT', 'valorant')]
EPIC_MANIFIESTOS = r'C:\ProgramData\Epic\EpicGamesLauncher\Data\Manifests'
EPIC_CARPETAS = [r'D:\juegos epic', r'C:\Program Files\Epic Games', r'D:\Epic Games']
STEAM_NO_JUEGOS = re.compile(r'redistributable|runtime|proton|steamworks|dedicated server|soundtrack|\bsdk\b|'
                             r'steamvr|benchmark|demo$', re.I)
ACCESOS_NO = re.compile(r'desinstal|uninstall|readme|l[eé]ame|ayuda|help|manual|sitio web|website|support|'
                        r'soporte|license|licencia|release notes', re.I)

# nombres cortos que la gente dice -> nombre del juego
ALIAS_JUEGOS = {'lol': 'league of legends', 'league': 'league of legends', 'liga de leyendas': 'league of legends',
                'el lol': 'league of legends', 'tft': 'teamfight tactics', 'cs': 'counter strike 2',
                'counter': 'counter strike 2', 'counter strike': 'counter strike 2', 'cs2': 'counter strike 2',
                'aoe': 'age of empires', 'age of empires': 'age of empires', 'helldivers': 'helldivers 2',
                'gmod': "garry's mod", 'garrys mod': "garry's mod", 'repo': 'r e p o',
                'assassins creed': "assassin's creed", 'borderlands': 'borderlands 2', 'fortnite': 'fortnite',
                'siete dias para morir': '7daystodie', '7 days to die': '7daystodie', 'seven days to die': '7daystodie'}

# programas y sitios comunes: nombre dicho -> (nombre para decir, tipo, destino)
APPS = {
    'bloc de notas': ('el Bloc de notas', 'exe', 'notepad.exe'),
    'notepad': ('el Bloc de notas', 'exe', 'notepad.exe'),
    'block de notas': ('el Bloc de notas', 'exe', 'notepad.exe'),
    'calculadora': ('la calculadora', 'exe', 'calc.exe'),
    'explorador': ('el explorador de archivos', 'exe', 'explorer.exe'),
    'explorador de archivos': ('el explorador de archivos', 'exe', 'explorer.exe'),
    'archivos': ('el explorador de archivos', 'exe', 'explorer.exe'),
    'mis archivos': ('el explorador de archivos', 'exe', 'explorer.exe'),
    'configuracion': ('la configuración', 'archivo', 'ms-settings:'),
    'ajustes': ('la configuración', 'archivo', 'ms-settings:'),
    'configuracion de windows': ('la configuración', 'archivo', 'ms-settings:'),
    'configuracion de sonido': ('la configuración de sonido', 'archivo', 'ms-settings:sound'),
    'configuracion de pantalla': ('la configuración de pantalla', 'archivo', 'ms-settings:display'),
    'bluetooth': ('la configuración de Bluetooth', 'archivo', 'ms-settings:bluetooth'),
    'administrador de tareas': ('el administrador de tareas', 'exe', 'taskmgr.exe'),
    'paint': ('Paint', 'exe', 'mspaint.exe'),
    'terminal': ('la terminal', 'exe', 'wt.exe'),
    # 27-10: "abre el cmd" / "abre c m d" = una consola cmd sola (sin Claude); con Claude va por abrir_claude_code.
    # _limpio quita "el/del", por eso "simbolo sistema"
    'cmd': ('el símbolo del sistema', 'cmd', ''),
    'c m d': ('el símbolo del sistema', 'cmd', ''),
    'simbolo sistema': ('el símbolo del sistema', 'cmd', ''),
    'consola de comandos': ('el símbolo del sistema', 'cmd', ''),
    'brave': ('Brave', 'exe', BRAVE),
    'navegador': ('Brave', 'exe', BRAVE),
    'internet': ('Brave', 'exe', BRAVE),
    'youtube': ('YouTube', 'web', 'https://www.youtube.com'),
    'google': ('Google', 'web', 'https://www.google.com'),
    'mensajes': ('Mensajes', 'web', 'https://mail.google.com'),
    'mensaje': ('Mensajes', 'web', 'https://mail.google.com'),
    'calendario': ('Calendario', 'web', 'https://calendar.google.com'),
    'google calendar': ('Google Calendar', 'web', 'https://calendar.google.com'),
    'whatsapp': ('WhatsApp', 'web', 'https://web.whatsapp.com'),
    'chatgpt': ('ChatGPT', 'web', 'https://chatgpt.com'),
    # 27-10: "abre Claude" = consola con Claude Code en la carpeta de Claudia (abrir_claude_code); la web, con
    # "abre la página de Claude" / "abre claude.ai"
    'claude': ('Claude', 'claude_code', ''),
    'claude code': ('Claude', 'claude_code', ''),
    'consola de claude': ('Claude', 'claude_code', ''),
    'claude ai': ('Claude', 'web', 'https://claude.ai'),
    'claude web': ('Claude', 'web', 'https://claude.ai'),
    'steam': ('Steam', 'archivo', 'steam://open/main'),
    'epic': ('Epic Games', 'archivo', 'com.epicgames.launcher://store'),
    'epic games': ('Epic Games', 'archivo', 'com.epicgames.launcher://store'),
    'riot': ('el cliente de Riot', 'riot', ''),
    'cliente de riot': ('el cliente de Riot', 'riot', ''),
    'discord': ('Discord', 'buscar', 'discord'),
    'spotify': ('Spotify', 'buscar', 'spotify'),
    'kiro': ('Kiro', 'buscar', 'kiro'),
    'youtube music': ('YouTube Music', 'buscar', 'youtube music'),
    'nvidia': ('la app de NVIDIA', 'buscar', 'nvidia app'),
    'broadcast': ('NVIDIA Broadcast', 'buscar', 'nvidia broadcast'),
    'nvidia broadcast': ('NVIDIA Broadcast', 'buscar', 'nvidia broadcast'),
    'wallpaper engine': ('Wallpaper Engine', 'buscar', 'wallpaper engine'),
    'word': ('Word', 'buscar', 'word'),
    'excel': ('Excel', 'buscar', 'excel'),
    'visual studio code': ('Visual Studio Code', 'buscar', 'visual studio code'),
    'vscode': ('Visual Studio Code', 'buscar', 'visual studio code'),
}


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def _limpio(t):
    """Nombre para comparar: sin tildes, símbolos ni palabras de relleno."""
    n = normalizar(t)
    n = re.sub(r'\b(acceso directo|the|el|la|los|las|al|del|un|una|juego|videojuego|programa|aplicacion|app)\b', ' ', n)
    return re.sub(r'\s+', ' ', n).strip()


def _sin_tm(t):
    return re.sub(r'[™®©]', '', t).replace(' - Acceso directo', '').strip()


def _bonito(carpeta):
    """'LEGOStarWarsTSS' -> 'LEGO Star Wars TSS'."""
    return re.sub(r'(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])', ' ', carpeta).strip()


# ----------------------------------------------------------------- lanzar
# App de YouTube instalada desde Brave (menú Inicio > Brave Apps > YouTube). Solo se usa con config.json
# "youtube_en": "app" (desde el 24-10 lo normal es "navegador": pestañas de Brave, ver youtube_en()).
APP_PROXY = r'C:\Program Files\BraveSoftware\Brave-Browser\Application\chrome_proxy.exe'
YT_APP_ID = 'agimnkijcaahngcdmfeangaknmldooml'
YT_APP_AUMID = '_crx_agimnkijca'     # Windows lo acorta: "Brave._crx_agimnkijcamfeangaknmldooml" (ventana y sesión)
_URL_YT = re.compile(r'^https?://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)(?:[/?#]|$)', re.I)


_APP_YT = {'t': 0.0}                 # hora de la última vez que se lanzó la app (freno contra aperturas repetidas)
# (antiguo) dónde abría Claudia sus ventanas. Desde el 24-10 manda config.json -> "pantalla_youtube": 1 | 2 | "ultima"
# (ver pantalla_youtube_preferida); esta variable ya no decide nada y queda solo por compatibilidad
PANTALLA_VENTANAS = 'principal'


def app_youtube_instalada():
    carpeta = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'BraveSoftware', 'Brave-Browser', 'User Data',
                           'Default', 'Web Applications', '_crx_' + YT_APP_ID)
    return os.path.exists(APP_PROXY) and os.path.isdir(carpeta)


def _aumid_ventana(hwnd):
    """Identificador de app de Windows de la ventana ('' si no se puede leer). No toca la ventana."""
    try:
        from win32com.propsys import propsys, pscon
        ps = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        return str(ps.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or '')
    except Exception:
        return ''


def es_ventana_app_youtube(hwnd):
    return YT_APP_AUMID in _aumid_ventana(hwnd).lower()


def ventanas_app_youtube():
    """[(hwnd, título)] de las ventanas de la app de YouTube, de arriba hacia abajo."""
    return [(h, t) for h, t in _ventanas_de('brave.exe') if es_ventana_app_youtube(h)]


def _traer(hwnd):
    """Trae la ventana al frente sin teclas (la restaura si está minimizada)."""
    try:
        _al_frente(hwnd)
    except Exception:
        pass


def abrir_app_youtube(url='https://www.youtube.com'):
    """Abre la URL en la app de YouTube. La portada con la app ya abierta: solo la trae al frente. Un video: abre
 una ventana nueva de la app con ese video y cierra la anterior (que no suenen dos). Sin teclas ni clics.
 Pantalla: la dicha en la orden (pedir_pantalla_youtube) o la preferencia "pantalla_youtube"; queda maximizada."""
    pedida = _tomar_pantalla_pedida()
    viejas = [h for h, _ in ventanas_app_youtube()]
    if viejas and re.match(r'^https?://(www\.|m\.)?youtube\.com/?$', url or ''):
        if pedida:                                       # "abre YouTube en la pantalla 2" con la app ya abierta
            try:
                _colocar_yt(viejas[0], _destino_yt(pedida, viejas[0]))
            except Exception:
                pass
        _traer(viejas[0])
        return True
    # freno: una sola apertura por orden; si se pide de nuevo antes de 8 s (p. ej. la ventana tarda), no se repite
    if time.time() - _APP_YT['t'] < 8:
        return False
    _APP_YT['t'] = time.time()
    subprocess.Popen([APP_PROXY, '--profile-directory=Default', '--app-id=' + YT_APP_ID,
                      '--app-launch-url-for-shortcuts-menu-item=' + url], close_fds=True)
    nueva = None
    for _ in range(40):                                  # hasta ~10 s a que aparezca la ventana nueva
        time.sleep(0.25)
        nueva = next((h for h, _ in ventanas_app_youtube() if h not in viejas), None)
        if nueva:
            break
    if nueva:
        try:                                             # donde estaba la anterior ("ultima") o la dicha / preferida
            destino = _destino_yt(pedida, viejas[0] if viejas else None)
        except Exception:
            destino = 'principal'
        for h in viejas:
            ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)       # WM_CLOSE solo a ventanas de la app
        _traer(nueva)
        try:
            _colocar_yt(nueva, destino)                  # maximizada en esa pantalla ("pantalla_youtube")
        except Exception:
            pass
    return bool(nueva)


_RECIEN = {'sitio': '', 't': 0.0}      # 29-10: el último sitio de video que abrió Claude ("ponlo en pantalla completa")
RECIEN_SEGUNDOS = 20


def marcar_abierto(sitio_o_url):
    """29-10: anota que se acaba de abrir YouTube/Kick/Twitch... (url o nombre). La orden compuesta lo repite antes
 de cada trozo, así "abre YouTube y ponlo en pantalla completa" elige YouTube aunque otra pestaña suene."""
    s = str(sitio_o_url or '').lower()
    if '://' in s:
        s = _nombre_sitio(s).lower()
    m = _SITIO_VIDEO.search(normalizar(s.replace('.', ' ')))
    if m:
        _RECIEN.update(sitio=m.group(1).replace(' ', ''), t=time.time())
        return _RECIEN['sitio']
    return ''


def recien_abierto(segundos=None, desde=None):
    """El sitio de video abierto hace <= RECIEN_SEGUNDOS (20 s), o ''. desde = marca de tiempo: el abierto
 después de ese momento, sin importar cuánto pasó (orden compuesta)."""
    if desde is not None:
        return _RECIEN['sitio'] if _RECIEN['sitio'] and _RECIEN['t'] >= desde else ''
    if _RECIEN['sitio'] and time.time() - _RECIEN['t'] <= (segundos or RECIEN_SEGUNDOS):
        return _RECIEN['sitio']
    return ''


def _abrir_web(url):
    try:                                # 20-11 (_antes_cuenta_u2): Meet/Calendar/Almacenamiento/Docs/Mensajes con la cuenta del
        cuenta_trabajo = None
        url = cuenta_trabajo.a_cuenta(url)
    except Exception:
        pass
    try:
        marcar_abierto(url)
    except Exception:
        pass
    portada = bool(re.match(r'^https?://(www\.|m\.)?youtube\.com/?$', url or ''))
    if portada:
        olvidar_yt()                    # la portada: la lista de la última búsqueda ya no es lo que se ve
    es_yt = bool(_URL_YT.match(url or ''))
    if es_yt and youtube_en_app():      # config.json "youtube_en": "app" (y la app instalada)
        try:
            abrir_app_youtube(url)      # aunque tarde en aparecer, no se abre otra en Brave (serían dos)
            return
        except Exception:
            pass                        # si la app no se pudo lanzar, Brave normal
    pedida = _tomar_pantalla_pedida()   # "abre Kick en la pantalla 2"
    if es_yt:                           # YouTube en el navegador (24-10, "youtube_en": "navegador")
        if portada and _ir_a_pestana_yt(pedida):
            return                      # ya había una pestaña de YouTube: se va a esa (sin teclas ni clics)
        if re.search(r'[?&](?:v|list)=|youtu\.be/|/shorts/|/live/', url or ''):
            _pausar_video_brave()       # que no suenen dos videos (la app cerraba la ventana anterior)
    try:
        antes = _brave_normales()
    except Exception:
        antes = {}
    _permitir_foco()
    if os.path.exists(BRAVE):
        subprocess.Popen([BRAVE] + list(BRAVE_EXTRA) + [url], close_fds=True)
    else:
        os.startfile(url)
    _al_frente_luego(lambda: _frente_brave(antes, pedida))    # que no quede minimizada ni detrás (24-10)


BRAVE_EXTRA = []        # argumentos extra para brave.exe (solo pruebas: otro perfil, sin tocar el Brave del usuario)
BRAVE_SOLO_VENTANAS = None  # pruebas: [hwnd] de la(s) única(s) ventana(s) de Brave que se pueden tocar
USAR_EXTENSION = True       # 24-10: modo desarrollador (brave_ext.py + extensión brave_claudia); False = solo UI Automation


def _ext():
    """brave_ext si está disponible para usar (no en las pruebas que limitan a otras ventanas), o None."""
    if not USAR_EXTENSION or (BRAVE_SOLO_VENTANAS is not None and not os.environ.get('CLAUDIA_BRAVE_PIPE')):
        return None
    try:
        import brave_ext
    except Exception:
        return None
    return brave_ext if brave_ext.ACTIVO else None


# --- YouTube en el navegador (24-10): config.json -> "youtube_en": "navegador" (por defecto) | "app"
# "navegador": todo YouTube se abre como pestaña de la ventana de Brave que ya está abierta. "abre YouTube" con una
# pestaña de YouTube ya abierta va a esa (UI Automation: la selecciona, sin teclas ni clics). Los videos se resuelven
# antes (yt-dlp) y se abre su dirección directa. Recargar y bajar/subir la página (teclas) solo existen con la app.
YOUTUBE_EN = 'navegador'          # respaldo si config.json no lo dice
_TITULO_PESTANA_YT = re.compile(r'(?:^|\s-\s)YouTube(?:$|\s*[:\-–(])')


def youtube_en():
    """'navegador' | 'app' según config.json -> "youtube_en" (se lee cada vez: sirve desde pc_cli y sin reiniciar)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            v = str(json.load(f).get('youtube_en', YOUTUBE_EN)).strip().lower()
    except Exception:
        v = YOUTUBE_EN
    return 'app' if v in ('app', 'aplicacion', 'la app') else 'navegador'


def youtube_en_app():
    """True solo si se eligió la app ("youtube_en": "app") y está instalada."""
    return youtube_en() == 'app' and app_youtube_instalada()


def es_titulo_youtube(t):
    """Título de pestaña o ventana de YouTube ("Video - YouTube", "YouTube"), nunca YouTube Music."""
    t = t or ''
    return bool(_TITULO_PESTANA_YT.search(t)) and 'youtube music' not in t.lower()


def pestanas_youtube():
    """Pestañas de Brave con YouTube (de pestanas()); [] si no se pudieron leer."""
    try:
        return [p for p in pestanas() if es_titulo_youtube(p['titulo'])]
    except Exception:
        return []


def _ir_a_pestana_yt(pedida=None):
    """Va a una pestaña de YouTube ya abierta: la selecciona (SelectionItemPattern de UI Automation) y trae su
 ventana al frente (en la pantalla pedida, si se dijo). Prefiere la portada, luego la activa, luego la de la
 ventana de más arriba. True si lo logró; False: quien llama abre una pestaña nueva."""
    lista = pestanas_youtube()
    if not lista:
        return False
    p = min(lista, key=lambda p: (normalizar(p['titulo']) != 'youtube', not p['activa'], not p['frente'], p['i']))
    try:
        auto, UIA = _uia()
        tabs = _tabs_de(auto, UIA, p['hwnd'])
        e = tabs[p['i']] if p['i'] < len(tabs) and _titulo_pestana(tabs[p['i']].CurrentName) == p['titulo'] else \
            next((x for x in tabs if _titulo_pestana(x.CurrentName) == p['titulo']), None)
        if e is None:
            return False
        if not _seleccionada(UIA, e):
            sel = e.GetCurrentPattern(UIA.UIA_SelectionItemPatternId)
            sel.QueryInterface(UIA.IUIAutomationSelectionItemPattern).Select()
    except Exception:
        return False
    hwnd = p['hwnd']
    _permitir_foco()
    _al_frente_luego(lambda: _mostrar(hwnd, False, pedida))
    return True


def _pausar_video_brave():
    """Pausa el video que suena en Brave (sesión multimedia de Windows, sin teclas) y YouTube Music."""
    _pausar_youtube_music()
    try:
        v = estado_medios().get('video')
        if v and v.get('sonando'):
            _op('video', 'pausa')
    except Exception:
        pass


def _lanzar(tipo, destino):
    if tipo == 'web':
        _abrir_web(destino)
    elif tipo == 'exe':
        if isinstance(destino, (list, tuple)):
            subprocess.Popen(list(destino), close_fds=True, cwd=os.path.dirname(destino[0]) or None)
        else:
            subprocess.Popen([destino], close_fds=True)
    elif tipo == 'appid':
        subprocess.Popen(['explorer.exe', 'shell:AppsFolder\\' + destino], close_fds=True)
    elif tipo == 'claude_code':               # 27-10: consola con Claude Code (normalmente va por abrir_claude_code)
        abrir_claude_code()
    elif tipo == 'cmd':                       # 27-10: consola cmd sola, en la carpeta del usuario
        subprocess.Popen(['cmd.exe', '/k'], cwd=os.path.expanduser('~'), close_fds=True, env=entorno_consola(),
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
    elif tipo == 'riot':
        cliente = next((c for c in RIOT_CLIENTES if os.path.exists(c)), None)
        if not cliente:
            raise RuntimeError('no encontré el cliente de Riot')
        subprocess.Popen([cliente] + list(destino or []), close_fds=True, cwd=os.path.dirname(cliente))
    else:                                     # archivo, acceso directo, URL con protocolo (steam://, ms-settings:)
        os.startfile(destino)


# ----------------------------------------------------------------- índice de juegos y programas
_cache = {'juegos': None, 'apps': None, 'hora': 0.0}
_cache_lock = threading.Lock()


def _juegos_steam():
    librerias = list(STEAM_LIBRERIAS)
    vdf = os.path.join(STEAM_LIBRERIAS[0], 'libraryfolders.vdf')
    try:
        with open(vdf, encoding='utf-8', errors='replace') as f:
            for p in re.findall(r'"path"\s+"([^"]+)"', f.read()):
                librerias.append(os.path.join(p.replace('\\\\', '\\'), 'steamapps'))
    except OSError:
        pass
    vistos, juegos = set(), []
    for lib in librerias:
        if os.path.normcase(lib) in vistos:
            continue
        vistos.add(os.path.normcase(lib))
        for acf in glob.glob(os.path.join(lib, 'appmanifest_*.acf')):
            try:
                with open(acf, encoding='utf-8', errors='replace') as f:
                    txt = f.read()
                appid = re.search(r'"appid"\s+"(\d+)"', txt).group(1)
                nombre = re.search(r'"name"\s+"([^"]+)"', txt).group(1)
            except Exception:
                continue
            if STEAM_NO_JUEGOS.search(nombre) or appid in ('480', '228980'):
                continue
            juegos.append({'nombre': _sin_tm(nombre), 'origen': 'Steam', 'tipo': 'archivo',
                           'destino': 'steam://rungameid/' + appid})
    return juegos


def _juegos_riot():
    juegos = []
    if not any(os.path.exists(c) for c in RIOT_CLIENTES):
        return juegos
    for nombre, carpeta, producto in RIOT_JUEGOS:
        if any(os.path.isdir(os.path.join(r, carpeta)) for r in (r'C:\Riot Games', r'D:\Riot Games')):
            juegos.append({'nombre': nombre, 'origen': 'Riot', 'tipo': 'riot',
                           'destino': ['--launch-product=' + producto, '--launch-patchline=live']})
    return juegos


def _epic_protocolo():
    try:
        import winreg
        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, 'com.epicgames.launcher'))
        return True
    except OSError:
        return False


def _juegos_epic():
    juegos, vistos = [], set()
    for item in glob.glob(os.path.join(EPIC_MANIFIESTOS, '*.item')):
        try:
            with open(item, encoding='utf-8') as f:
                d = json.load(f)
            if d.get('bIsIncompleteInstall') or not d.get('AppName'):
                continue
            exe = os.path.join(d.get('InstallLocation', ''), d.get('LaunchExecutable', ''))
            juegos.append({'nombre': d.get('DisplayName') or d['AppName'], 'origen': 'Epic', 'tipo': 'epic',
                           'destino': d['AppName'], 'exe': exe if os.path.isfile(exe) else ''})
            vistos.add(os.path.normcase(d.get('InstallLocation', '')))
        except Exception:
            continue
    # respaldo: carpetas de juegos de Epic con .egstore (el juego base es el del manifiesto más grande)
    for raiz in EPIC_CARPETAS:
        for egstore in glob.glob(os.path.join(raiz, '*', '.egstore')):
            carpeta = os.path.dirname(egstore)
            if os.path.normcase(carpeta) in vistos:
                continue
            mejor, tam = None, -1
            for m in glob.glob(os.path.join(egstore, '*.mancpn')):
                man = m[:-7] + '.manifest'
                t = os.path.getsize(man) if os.path.exists(man) else 0
                if t > tam:
                    mejor, tam = m, t
            if not mejor:
                continue
            try:
                with open(mejor, encoding='utf-8') as f:
                    app = json.load(f).get('AppName')
            except Exception:
                continue
            if app:
                juegos.append({'nombre': _bonito(os.path.basename(carpeta)), 'origen': 'Epic', 'tipo': 'epic',
                               'destino': app, 'exe': ''})
    return juegos


def _es_url_de_juego(ruta):
    """Un .url es juego si apunta a Steam, Epic, Ubisoft, Battle.net o Riot (no páginas web)."""
    if not ruta.lower().endswith('.url'):
        return False
    try:
        with open(ruta, encoding='utf-8', errors='replace') as f:
            return bool(re.search(r'^URL=(steam|com\.epicgames|uplay|battlenet|origin|riotclient)', f.read(), re.M | re.I))
    except OSError:
        return False


def _accesos():
    """Accesos directos del escritorio y del menú Inicio (.lnk y .url)."""
    carpetas = [os.path.join(os.environ.get('APPDATA', ''), r'Microsoft\Windows\Start Menu\Programs'),
                r'C:\ProgramData\Microsoft\Windows\Start Menu\Programs', r'C:\Users\Public\Desktop',
                os.path.join(os.path.expanduser('~'), 'Desktop')]
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
            carpetas.append(os.path.expandvars(winreg.QueryValueEx(k, 'Desktop')[0]))
    except OSError:
        pass
    salida, vistos = [], set()
    for c in carpetas:
        for ext in ('*.lnk', '*.url'):
            for ruta in glob.glob(os.path.join(c, '**', ext), recursive=True):
                nombre = _sin_tm(os.path.splitext(os.path.basename(ruta))[0])
                if ACCESOS_NO.search(nombre) or 'claudia' in nombre.lower() or nombre.lower() in vistos:
                    continue
                vistos.add(nombre.lower())
                salida.append({'nombre': nombre, 'origen': 'acceso directo', 'tipo': 'archivo', 'destino': ruta,
                               'juego': _es_url_de_juego(ruta) or 'juego' in ruta.lower()})
    return salida


def _start_apps():
    """Programas del menú Inicio (incluye apps de la Tienda) con Get-StartApps; se guarda 24 h en pc_cache.json."""
    try:
        with open(CACHE, encoding='utf-8') as f:
            d = json.load(f)
        if time.time() - d.get('hora', 0) < 86400 and d.get('apps'):
            return d['apps']
    except Exception:
        pass
    apps = []
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command',
                            '[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=20,
                           creationflags=SIN_VENTANA)
        for a in json.loads(r.stdout or '[]'):
            if a.get('Name') and a.get('AppID') and not ACCESOS_NO.search(a['Name']):
                apps.append({'nombre': _sin_tm(a['Name']), 'origen': 'menú Inicio', 'tipo': 'appid',
                             'destino': a['AppID']})
        with open(CACHE, 'w', encoding='utf-8') as f:
            json.dump({'hora': time.time(), 'apps': apps}, f, ensure_ascii=False)
    except Exception:
        pass
    return apps


def indice(forzar=False):
    """(juegos, programas). Se rehace cada 10 minutos o con forzar=True."""
    with _cache_lock:
        if forzar or _cache['juegos'] is None or time.time() - _cache['hora'] > 600:
            juegos = []
            for f in (_juegos_riot, _juegos_steam, _juegos_epic):
                try:
                    juegos += f()
                except Exception:
                    pass
            accesos = _accesos()
            nombres = {_limpio(j['nombre']) for j in juegos}
            juegos += [a for a in accesos if a['juego'] and _limpio(a['nombre']) not in nombres]
            if forzar:
                try:
                    os.remove(CACHE)
                except OSError:
                    pass
            apps = [a for a in accesos if not a['juego']] + _start_apps()
            _cache.update(juegos=juegos, apps=apps, hora=time.time())
        return _cache['juegos'], _cache['apps']


def precargar():
    threading.Thread(target=indice, daemon=True).start()


def _puntaje(q, nombre):
    n = _limpio(nombre)
    if not q or not n:
        return 0.0
    if q == n or q.replace(' ', '') == n.replace(' ', ''):
        return 1.0
    palabras = n.split()
    sigla = ''.join(p[0] for p in palabras if p)
    if len(q) >= 2 and q.replace(' ', '') == sigla:
        return 0.9
    qp = q.split()
    if all(any(p.startswith(x) for p in palabras) for x in qp) and len(q) >= 3:
        return 0.86 + 0.1 * min(1.0, len(q) / max(1, len(n)))
    if len(q) >= 4 and (n.startswith(q) or (' ' + q) in (' ' + n)):
        return 0.85
    mejor = difflib.SequenceMatcher(None, q, n).ratio()
    k = len(qp)
    for i in range(max(1, len(palabras) - k + 1)):         # comparar con trozos del mismo largo
        trozo = ' '.join(palabras[i:i + k])
        mejor = max(mejor, difflib.SequenceMatcher(None, q, trozo).ratio() * 0.95)
    return mejor


def mejor_coincidencia(consulta, items, minimo=0.72):
    q = _limpio(consulta)
    q = ALIAS_JUEGOS.get(q, q)
    puntos = sorted(((_puntaje(q, it['nombre']), i) for i, it in enumerate(items)), reverse=True)
    if puntos and puntos[0][0] >= minimo:
        return items[puntos[0][1]], puntos[0][0]
    return None, (puntos[0][0] if puntos else 0.0)


# ----------------------------------------------------------------- juegos y programas
def lista_juegos():
    juegos, _ = indice()
    return sorted({j['nombre']: j['origen'] for j in juegos}.items(), key=lambda x: x[0].lower())


def _abrir_juego_item(j):
    _tomar_pantalla_pedida()            # los juegos no se mueven de pantalla: que no le quede a otra ventana (24-10)
    if j['tipo'] == 'epic':
        if _epic_protocolo():
            os.startfile('com.epicgames.launcher://apps/%s?action=launch&silent=true' % j['destino'])
        elif j.get('exe'):
            subprocess.Popen([j['exe']], cwd=os.path.dirname(j['exe']), close_fds=True)
        else:
            return ('%s es de Epic Games, pero el launcher de Epic no está instalado, así que no puedo abrirlo.'
                    % j['nombre'])
    else:
        _lanzar(j['tipo'], j['destino'])
    return 'Abriendo %s.' % j['nombre']


def buscar_juego(nombre):
    juegos, _ = indice()
    j, _p = mejor_coincidencia(nombre, juegos)
    if j is None and time.time() - _cache['hora'] > 60:          # quizá se instaló algo nuevo
        juegos, _ = indice(forzar=True)
        j, _p = mejor_coincidencia(nombre, juegos)
    return j


def abrir_juego(nombre):
    """'Abriendo X.' o None si no encontró ningún juego parecido."""
    j = buscar_juego(nombre)
    return _abrir_juego_item(j) if j else None


def buscar_app(nombre):
    q = _limpio(nombre)
    conocida = q in APPS
    if conocida:
        decir, tipo, destino = APPS[q]
        if tipo != 'buscar':
            return {'nombre': decir, 'tipo': tipo, 'destino': destino}
        q = destino
    juegos, apps = indice()
    a, _p = mejor_coincidencia(q, apps, minimo=0.75)
    if a is None and conocida:
        # 26-11 (_antes_errores): una app conocida que solo vive en Steam (Wallpaper Engine: no está en el menú
        # Inicio) no se hallaba ("no pude abrir Wallpaper Engine", claudia.log 21-11): se busca también en el índice
        # de Steam/Epic, con un parecido alto para no abrir otro juego.
        a, _p = mejor_coincidencia(q, juegos, minimo=0.85)
    return a


# ----------------------------------------------------------------- Claude Code en una consola (27-10)
# "Claude, abre Claude" = consola nueva (cmd en Windows Terminal; si no hay, cmd solo) en la carpeta de Claudia con Claude
# Code interactivo normal: sin --dangerously-skip-permissions ni bypass (pide permiso como siempre). La web sigue con
# "abre la página de Claude" / "abre claude.ai" / "abre Claude en Brave". Whisper a veces escribe Claude como
# "Cloud", "Clod" o "Claudio" ("abre Claudio" = esto; desde el 04-11 "Claudio" ya NO sirve para llamarla).
_CLAUDE = r'(?:claude|claud|clod|clode|cloud|claudio)(?:\s+(?:code|cod|coud|cloud))?'
_CLAUDE_OBJETIVO = (r'(?:a |el |la |al |mi |una |un )?(?:(?:programa|app|aplicacion)\s+(?:de\s+)?)?'
                    r'(?:(?:nueva |otra )?(?:consola|terminal|ventana)(?: nueva)?\s+(?:de |con |del )?(?:el )?)?'
                    + _CLAUDE + r'(?:\s+(?:en|con)\s+(?:la |una |el )?(?:consola|terminal)(?: nueva)?)?'
                    r'(?:\s+(?:en|de|para)\s+(?:la )?(?:carpeta\s+(?:de\s+)?)?(?:claudia|claude))?')
_VERBO_CLAUDE = r'^(?:abre|abreme|abrir|abri|inicia|iniciar|lanza|ejecuta|prende|enciende)\s+'
_CLAUDE_CODE = re.compile(_VERBO_CLAUDE + _CLAUDE_OBJETIVO + r'$')
# 12-11: "abre el Claude Code de trabajo / de el trabajo / de la chamba" = la misma consola, pero en la carpeta del
# trabajo (CARPETA_TRABAJO). Solo la abre: Claudia no lee ni toca nada de esa carpeta (es otro proyecto).
CARPETA_TRABAJO = os.path.join(os.path.dirname(BASE), 'PROYECTOS', 'proyecto')
_TRABAJO = (r'(?:\s+(?:de|del|para|en|en la carpeta de|en la carpeta del)\s+(?:la |el |mi |las |mis )?'
            r'(?:trabajo|pega|pegas|chamba|chambas|oficina|proyecto|proyecto|carpeta del trabajo))')
_CLAUDE_TRABAJO = re.compile(_VERBO_CLAUDE + _CLAUDE_OBJETIVO + _TRABAJO + r'$')
# 25-11 (_antes_claude_pega_20261125): "abre el Claude de el trabajo" ya NO abre directo proyecto: Claude pregunta
# "¿Cuál proyecto?" con la lista de carpetas de la carpeta de proyectos leída en el momento (como el atajo de Claude Code
# abre-claude-de-la-pega). Si el proyecto viene en la frase ("abre el claude de el trabajo de Proyecto Alfa", "abre el claude
# de proyecto", "abre claude code del proyecto alfa") abre directo. Excluidas: las que dicen "claudia",
# las de config "claude_pega_excluir" (personales y basura) y las carpetas vacías.
CARPETA_PROYECTOS = os.path.dirname(BASE)            # la carpeta de proyectos
CLAUDE_PEGA_EXCLUIR = ['ProyectoDemo', 'LoL voces japonesas', 'proyecto personal', 'Nueva carpeta', 'herramientas_ia']  # 09-12: herramientas_ia = imágenes/ComfyUI (personal)
# 25-11 (_antes_entender_claude): también sin "de" antes del proyecto: "abre Claude Code de el trabajo, proyecto alfa"
# (la coma se va al normalizar) y "abre claude code 9001" (claudia.log 15:01: abría en la carpeta de Claudia o
# preguntaba). Sigue exigiendo que TODO lo dicho sea de un proyecto (elegir_proyecto con numeros=False).
_CLAUDE_PROYECTO = re.compile(_VERBO_CLAUDE + _CLAUDE_OBJETIVO + r'(?:' + _TRABAJO + r')?'
                              r'\s+(?:(?:de|del|para|en)\s+)?(?:la |el |mi |los |las )?'
                              r'(?:(?:proyecto|carpeta)s?\s+(?:de |del )?(?:la |el )?)?(?P<x>.+)$')
_CLAUDE_TRABAJO_MAS = re.compile(_VERBO_CLAUDE + _CLAUDE_OBJETIVO + _TRABAJO + r'\s+(?:de|del|para|en)\s+\S.*$')
_PALABRAS_VACIAS = {'de', 'del', 'el', 'la', 'los', 'las', 'mi', 'en', 'para', 'proyecto', 'carpeta', 'que', 'y',
                    'a', 'al', 'ese', 'esa', 'numero', 'opcion', 'claude', 'code', 'abre', 'abreme', 'porfa',
                    'por', 'favor', 'ya', 'ok', 'uno', 'una', 'un'}
_NUMEROS = {'uno': 1, 'una': 1, 'primero': 1, 'primera': 1, 'dos': 2, 'segundo': 2, 'segunda': 2, 'tres': 3,
            'tercero': 3, 'tercera': 3, 'cuatro': 4, 'cuarto': 4, 'cuarta': 4, 'cinco': 5, 'quinto': 5, 'quinta': 5,
            'seis': 6, 'sexto': 6, 'sexta': 6, 'siete': 7, 'septimo': 7, 'septima': 7, 'ocho': 8, 'octavo': 8,
            'octava': 8, 'nueve': 9, 'noveno': 9, 'novena': 9, 'diez': 10, 'decimo': 10, 'decima': 10, 'once': 11,
            'doce': 12, 'trece': 13, 'catorce': 14, 'quince': 15}


def _excluir_pega():
    """config.json -> "claude_pega_excluir" (se lee cada vez); si falta, CLAUDE_PEGA_EXCLUIR."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            v = json.load(f).get('claude_pega_excluir')
        if isinstance(v, list):
            return v
    except Exception:
        pass
    return list(CLAUDE_PEGA_EXCLUIR)


def proyectos_pega(base=None):
    """25-11: carpetas de proyectos leídas AHORA (orden alfabético). Sin archivos, sin las que dicen "claudia", sin las
 de "claude_pega_excluir" (también "Nueva carpeta (2)") y sin carpetas vacías. Sin base: la carpeta de proyectos\\PROYECTOS más
 lo suelto en la carpeta de proyectos (sin la carpeta PROYECTOS, sin repetir). Con base: solo esa carpeta, como antes."""
    fuera = {normalizar(x) for x in _excluir_pega()}
    bases = [base] if base else [os.path.join(CARPETA_PROYECTOS, 'PROYECTOS'), CARPETA_PROYECTOS]
    res, vistos = [], set()
    for b in bases:
        try:
            nombres = os.listdir(b)
        except OSError:
            continue
        for nom in nombres:
            if not base and b == CARPETA_PROYECTOS and nom.lower() == 'proyectos':
                continue                              # la carpeta contenedora no es un proyecto
            if nom.lower() in vistos:
                continue
            ruta = os.path.join(b, nom)
            nn = normalizar(nom)
            if not os.path.isdir(ruta) or nom.startswith(('.', '$')) or 'claudia' in nn or nn in fuera or \
                    re.sub(r'\s*\(\d+\)$', '', nn) in fuera:
                continue
            try:
                if not os.listdir(ruta):              # vacía = basura ("Nueva carpeta")
                    continue
            except OSError:
                continue
            vistos.add(nom.lower())
            res.append(nom)
    return sorted(res, key=lambda x: x.lower())


def ruta_proyecto(nom):
    """27-12: la carpeta de proyectos\\PROYECTOS\\<nom> si esa carpeta existe; si no, la carpeta de proyectos\\<nom>."""
    ruta = os.path.join(CARPETA_PROYECTOS, 'PROYECTOS', nom)
    return ruta if os.path.isdir(ruta) else os.path.join(CARPETA_PROYECTOS, nom)


def _tokens_proyecto(t):
    return [x for x in re.split(r'[\s\-_]+', normalizar(t)) if x]


def elegir_proyecto(dicho, lista, numeros=True):
    """25-11: el proyecto de "lista" que nombra "dicho" ("el de proyecto alfa", "proyecto beta", "el 3", "tercero",
 "proyecto") o None (nada o empate). numeros=False: no acepta números sueltos (la frase "abre el claude de X")."""
    import difflib
    n = normalizar(dicho or '')
    if not n or not lista:
        return None
    pal = [x for x in re.split(r'[\s\-_]+', n) if x]
    if numeros:
        num = [int(x) for x in pal if x.isdigit()] or [_NUMEROS[x] for x in pal if x in _NUMEROS]
        # "el 3" / "tres" / "el tercero" (solo si lo demás son palabras de relleno: "iso 27001" es un nombre)
        if len(num) == 1 and all(x.isdigit() or x in _NUMEROS or x in _PALABRAS_VACIAS for x in pal) and \
                1 <= num[0] <= len(lista):
            return lista[num[0] - 1]
    junto = re.sub(r'[\s\-_]+', '', n)
    for p in lista:                                    # "proyecto", "proyecto beta" tal cual
        if re.sub(r'[\s\-_]+', '', normalizar(p)) in (junto, re.sub(r'^(?:el|la|de|del)+', '', junto)):
            return p
    clave = [x for x in pal if x not in _PALABRAS_VACIAS]
    if not clave:
        return None
    mejores, top = [], (0, 0.0)
    for p in lista:
        tp = _tokens_proyecto(p)
        hits = sum(1 for x in clave if x in tp or (len(x) >= 4 and difflib.get_close_matches(x, tp, 1, 0.8)))
        # en la frase de abrir, TODO lo dicho debe ser del proyecto; en la respuesta, al menos la mitad
        # ("pon música de Chile" no abre proyecto)
        if hits == 0 or (not numeros and hits < len(clave)) or hits * 2 < len(clave):
            continue
        puntaje = (hits, hits / float(len(tp)))
        if puntaje > top:
            mejores, top = [p], puntaje
        elif puntaje == top:
            mejores.append(p)
    return mejores[0] if len(mejores) == 1 else None


def nombre_corto_proyecto(nom, largo=False):
    """Para decirlo: 'calendario-proyecto' -> 'calendario proyecto'; con muchos (largo=True), 2 palabras."""
    t = re.sub(r'[\-_]+', ' ', nom).strip()
    return ' '.join(t.split()[:2]) if largo else t


def _orden_claude_proyecto(n):
    """25-11: 'abre el claude de el trabajo de proyecto alfa' -> 'proyecto:Proyecto Alfa'; None si la frase no nombra
 (con seguridad) un proyecto de la carpeta de proyectos. "de claudia"/"de el trabajo" solos no son proyecto."""
    m = _CLAUDE_PROYECTO.match(n or '')
    if not m:
        return None
    x = m.group('x').strip()
    if re.match(r'^(?:claudia|claude|trabajo|pega|pegas|chamba|chambas|oficina)$', x):
        return None
    p = elegir_proyecto(x, proyectos_pega(), numeros=False)
    return ('proyecto:' + p) if p else None


def pregunta_proyectos(lista):
    """'¿Cuál proyecto? Tengo: 1, Proyecto Alfa; 2, Proyecto Beta; ... Dime el número o el nombre.' (con "; " el globo,
 el historial y el celular la muestran numerada, un proyecto por línea: listas_texto.py)."""
    # 09-12 (_antes_lista_proyectos): nombre completo siempre (antes 2 palabras con más de 6); la voz no lee la
    # lista (PREGUNTA_PROYECTOS_VOZ) y el globo ya muestra listas largas enteras (globo.html 'lista larga').
    items = '; '.join('%d, %s' % (i + 1, nombre_corto_proyecto(p)) for i, p in enumerate(lista))
    return '¿Cuál proyecto? Tengo: %s. Dime el número o el nombre.' % items


# 25-11 (_antes_pega_corta_20261125): por VOZ ya no nombra las carpetas; solo esto. La lista numerada de
# pregunta_proyectos se sigue VIENDO en el globo/historial/celular (claudia.py registrar_lista_aparte).
PREGUNTA_PROYECTOS_VOZ = '¿Cuál proyecto? Te dejo la lista en pantalla.'
_CLAUDE_WEB = re.compile(_VERBO_CLAUDE + r'(?:a |el |la |al )?' + _CLAUDE +
                         r'\s+(?:en|con)\s+(?:el )?(?:brave|navegador|internet)$')
# 27-10: "cmd" como lo escribe Whisper (ya normalizado: "C.M.D."/"c-m-d" -> "c m d"). Siempre entre \b ("cm" de
# centímetros no calza). Claude Code ya abre en cmd: nombrarlo solo se quita para reconocer la orden.
_CMD = (r'(?:cmd|c m d|ce eme de|se eme de|c eme de|ce m de|cemede|simbolo del sistema|consola de comandos|'
        r'linea de comandos)')
_CMD_ANTES = r'(?:(?:la |una |el |un )?(?:(?:consola|ventana|terminal)\s+(?:nueva\s+)?(?:de |del )?(?:el )?)?)'
_CMD_DESPUES = re.compile(r'\s+(?:en|desde|con|por|de|del|usando)\s+' + _CMD_ANTES + r'\b' + _CMD + r'\b(?: nueva)?')
_CMD_PRIMERO = re.compile(r'^(' + _VERBO_CLAUDE[1:] + r')?' + _CMD_ANTES + r'\b' + _CMD +
                          r'\s+(?:y\s+(?:abre|abreme|inicia|lanza|ejecuta)\s+|con\s+|de\s+|para\s+|y\s+)')
_SOLO_CMD = re.compile(_VERBO_CLAUDE + r'(?:el |la |un |una |mi )?(?:(?:consola|ventana|terminal)\s+(?:nueva\s+)?'
                       r'(?:de |del )?(?:el )?)?\b' + _CMD + r'\b(?: nueva)?$')


def quitar_cmd(n):
    """'abre claude en el cmd' -> 'abre claude'; 'abre el c m d con claude' -> 'abre claude'. Sin cmd: igual."""
    n = (n or '').strip()
    if not re.search(r'\b' + _CMD + r'\b', n):
        return n
    return re.sub(r'\s+', ' ', _CMD_PRIMERO.sub(r'\1', _CMD_DESPUES.sub('', n))).strip()


def es_claude_code(n):
    """n = lo que se pide abrir, normalizado ("claude", "la consola de claude", "claude code", "claude en cmd")."""
    return bool(re.match(r'^' + _CLAUDE_OBJETIVO + r'$', quitar_cmd(n)))


def _claude_exe():
    c = os.path.expanduser(r'~\.local\bin\claude.exe')       # igual que claudia.py
    if os.path.exists(c):
        return c
    import shutil
    return shutil.which('claude') or 'claude'


def es_claude_trabajo(n):
    """12-11: "claude code de el trabajo", "el claude de trabajo" (lo que se pide abrir, normalizado)."""
    return bool(re.match(r'^' + _CLAUDE_OBJETIVO + _TRABAJO + r'$', quitar_cmd(n)))


def comando_claude_code(donde=None):
    """(argumentos, exe de la ventana) para abrir la consola. No abre nada (lo usan las pruebas).
 donde='trabajo' (12-11) = en CARPETA_TRABAJO en vez de la carpeta de Claudia."""
    import shutil
    if str(donde or '').startswith('proyecto:'):        # 25-11: un proyecto de la carpeta de proyectos elegido por voz
        nom = donde.split(':', 1)[1]
        carpeta, titulo = ruta_proyecto(nom), 'Claude Code (%s)' % nom
    else:
        carpeta, titulo = (CARPETA_TRABAJO, 'Claude Code (trabajo)') if donde == 'trabajo' else \
            (BASE, 'Claude Code (Claudia)')
    exe = _claude_exe()
    # 27-10: en cmd (antes PowerShell). "cmd /k" queda abierto al salir de Claude, ya en la carpeta de Claudia
    con = ['cmd.exe', '/k', exe]
    wt = shutil.which('wt.exe') or os.path.join(os.environ.get('LOCALAPPDATA', ''), 'Microsoft', 'WindowsApps',
                                                 'wt.exe')
    if wt and os.path.exists(wt):
        return [wt, '-w', 'new', 'new-tab', '-d', carpeta, '--title', titulo] + con, \
            'windowsterminal.exe'
    return con, 'cmd.exe'


def entorno_consola():
    """Entorno para las consolas que abre Claudia, sin lo que hereda si lo reinició Claude Code (27-10: NO_COLOR=1
 dejaba Claude y el cmd sin colores)."""
    quitar = ('NO_COLOR', 'FORCE_COLOR', 'GIT_TERMINAL_PROMPT')
    return {k: v for k, v in os.environ.items()
            if k.upper() not in quitar and not k.upper().startswith(('CLAUDECODE', 'CLAUDE_CODE_'))}


def abrir_claude_code(donde=None):
    """Abre la consola con Claude Code en la carpeta de Claudia y la deja a la vista (en la pantalla pedida, si se
 dijo "en la pantalla 2"; si no, donde la ponga Windows).
 25-11: donde='trabajo' = NO abre: devuelve "¿Cuál proyecto? ..." (claudia.py deja la pregunta pendiente; pc_cli
 la devuelve tal cual); si hay un solo proyecto, lo abre. donde='proyecto:<carpeta>' = ese proyecto de la carpeta de proyectos
 (solo si está en proyectos_pega(): nunca una ruta cualquiera ni Claudia)."""
    nom = None
    if donde == 'trabajo':
        lista = proyectos_pega()
        if not lista:
            return 'No encontré proyectos en %s.' % CARPETA_PROYECTOS
        if len(lista) > 1:
            return pregunta_proyectos(lista)
        nom = lista[0]
    elif str(donde or '').startswith('proyecto:'):
        nom = donde.split(':', 1)[1]
        if nom not in proyectos_pega():
            return 'No encontré el proyecto %s.' % nom
    carpeta = ruta_proyecto(nom) if nom else BASE
    args, exe = comando_claude_code('proyecto:' + nom if nom else None)
    entorno = entorno_consola()
    pedida = _tomar_pantalla_pedida()
    antes = _normales_dict()
    _permitir_foco()
    subprocess.Popen(args, cwd=carpeta, env=entorno, close_fds=True,
                     creationflags=0 if exe == 'windowsterminal.exe' else subprocess.CREATE_NEW_CONSOLE)
    _al_frente_luego(lambda: _frente_app(antes, exe, False, pedida))
    return ('Abriendo Claude en %s.' % nombre_corto_proyecto(nom)) if nom else \
        'Abriendo Claude en la carpeta de Claudia.'


def abrir_app(nombre):
    """'Abriendo X.' o None si no encontró el programa."""
    b = interpretar_brave('abre ' + normalizar(nombre))    # "pestaña nueva", "ventana nueva de Brave" (24-10)
    if b:
        return ejecutar(*b)
    o = _orden_claude_proyecto('abre ' + quitar_cmd(normalizar(nombre)))     # 25-11: "claude de proyecto alfa"
    if o:
        return abrir_claude_code(o)
    if es_claude_trabajo(normalizar(nombre)):        # 12-11: "claude code de el trabajo" (25-11: pregunta cuál)
        return abrir_claude_code('trabajo')
    if es_claude_code(normalizar(nombre)):
        return abrir_claude_code()
    a = buscar_app(nombre)
    if a is None:
        return None
    if a['tipo'] == 'claude_code':
        return abrir_claude_code()
    if _es_brave(a):                    # Brave ya abierto: su ventana, no una nueva (24-10)
        return brave_al_frente()
    _lanzar_app_al_frente(a['tipo'], a['destino'], a['nombre'])     # que quede a la vista (24-10)
    return 'Abriendo %s.' % a['nombre']


def abrir(nombre):
    """Carpeta, programa o juego (lo que mejor calce). None si nada se parece."""
    q = _limpio(nombre)
    if q in APPS or interpretar_brave('abre ' + normalizar(nombre)) or es_claude_code(normalizar(nombre)) or \
            es_claude_trabajo(normalizar(nombre)):
        # apps conocidas antes que carpetas (24-10); Claude Code (27-10)
        return abrir_app(nombre)
    if _ruta_carpeta(nombre, letra_sola=False):
        return abrir_carpeta(nombre)
    juegos, apps = indice()
    j, pj = mejor_coincidencia(q, juegos)
    a, pa = mejor_coincidencia(q if q not in APPS else APPS[q][2], apps, minimo=0.75)
    if j and (not a or pj >= pa):
        return _abrir_juego_item(j)
    if a:
        if _es_brave(a):
            return brave_al_frente()
        _lanzar_app_al_frente(a['tipo'], a['destino'], a['nombre'])
        return 'Abriendo %s.' % a['nombre']
    return abrir_juego(nombre)


# ----------------------------------------------------------------- carpetas
def _carpetas_usuario():
    rutas = {}
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders') as k:
            for clave, nombre in (('Personal', 'documentos'), ('{374DE290-123F-4565-9164-39C4925E467B}', 'descargas'),
                                  ('Desktop', 'escritorio'), ('My Pictures', 'imagenes'), ('My Video', 'videos'),
                                  ('My Music', 'musica')):
                try:
                    rutas[nombre] = os.path.expandvars(winreg.QueryValueEx(k, clave)[0])
                except OSError:
                    pass
    except OSError:
        pass
    casa = os.path.expanduser('~')
    rutas.setdefault('descargas', os.path.join(casa, 'Downloads'))
    rutas.setdefault('documentos', os.path.join(casa, 'Documents'))
    rutas.setdefault('escritorio', os.path.join(casa, 'Desktop'))
    rutas.setdefault('imagenes', os.path.join(casa, 'Pictures'))
    rutas.setdefault('videos', os.path.join(casa, 'Videos'))
    rutas.setdefault('musica', os.path.join(casa, 'Music'))
    rutas['fotos'] = rutas['imagenes']
    rutas['videos nvidia'] = os.path.join(rutas['videos'], 'NVIDIA')
    rutas['clips'] = rutas['videos nvidia']
    rutas['grabaciones'] = rutas['videos nvidia']
    rutas['capturas'] = CAPTURAS
    rutas['pantallazos'] = CAPTURAS
    rutas['notas'] = NOTAS_DIR
    rutas['claudia'] = BASE
    rutas['claude'] = BASE
    rutas['disco d'] = 'D:\\'
    rutas['disco c'] = 'C:\\'
    rutas['juegos epic'] = r'D:\juegos epic'
    rutas['juegos de steam'] = r'D:\SteamLibrary\steamapps\common'
    rutas['usuario'] = casa
    return rutas


def _ruta_carpeta(nombre, letra_sola=True):
    """letra_sola: una letra sola ("d") es unidad solo si la pidieron como carpeta ("abre la carpeta D"); en
 "abre D" (letra_sola=False) no. Las unidades nunca salen por parecido ("discord" ya no es "disco d", 24-10)."""
    nombre = (nombre or '').strip().strip('"')
    if re.match(r'^[a-zA-Z]:[\\/]', nombre) and os.path.isdir(nombre):
        return nombre
    q = normalizar(nombre)
    q = re.sub(r'^(la |el |los |las |mi |mis )?(carpeta )?(de |del |de la |de los |de mis |de las )?', '', q).strip()
    q = re.sub(r'\b(de|la|el|los|las|mis)\b', ' ', q)
    q = re.sub(r'\s+', ' ', q).strip()
    q = re.sub(r'^(?:unidad|disco) ([a-z])$', r'disco \1', q)
    if letra_sola and re.fullmatch(r'[a-z]', q):
        q = 'disco ' + q
    q = {'videos de nvidia': 'videos nvidia', 'nvidia': 'videos nvidia',
         'downloads': 'descargas', 'desktop': 'escritorio'}.get(q, q)
    m = re.fullmatch(r'disco ([a-z])', q)
    if m:
        unidad = m.group(1).upper() + ':\\'
        return unidad if os.path.isdir(unidad) else None
    rutas = _carpetas_usuario()
    if q in rutas:
        return rutas[q]
    m = difflib.get_close_matches(q, [k for k in rutas if not k.startswith('disco ')], n=1, cutoff=0.8)
    return rutas[m[0]] if m else None


def abrir_carpeta(nombre):
    ruta = _ruta_carpeta(nombre)
    if not ruta:
        return None
    os.makedirs(ruta, exist_ok=True) if ruta.startswith(BASE) else None
    if not os.path.isdir(ruta):
        return 'No encontré la carpeta %s.' % nombre
    pedida = _tomar_pantalla_pedida()
    try:
        antes = _carpetas_abiertas()
    except Exception:
        antes = {}
    _permitir_foco()
    os.startfile(ruta)

    def frente():                       # que la carpeta quede a la vista, no detrás (24-10)
        hwnd, nueva = _esperar_ventana(_carpetas_abiertas, antes, 5.0)
        if hwnd:
            _mostrar(hwnd, nueva, pedida, maximizar_nueva=False)
    _al_frente_luego(frente)
    return 'Abriendo la carpeta %s.' % (os.path.basename(ruta.rstrip('\\/')) or ruta)


# ----------------------------------------------------------------- YouTube
def _limpiar_busqueda(q):
    q = re.sub(r'^(?:el |un |los |unos )?(?:video|videos|clip)s?(?: de| del| sobre)?\s+', '', q.strip(), flags=re.I)
    return q.strip(' .,;!?¿¡"')


# --- memoria de la última búsqueda (para "el segundo video", "otro", "abre el canal de ese video")
YT_CTX = {'t': 0.0, 'consulta': '', 'lista': [], 'actual': -1, 'pagina': ''}
YT_CTX_SEGUNDOS = 600


def _elemento_lista(e):
    """Entrada de yt-dlp de un Mix (id "RD...") o una playlist ("PL...", "OL"...) -> elemento de la lista, o None.
 Un Mix se abre como watch?v=<primer video>&list=RD<id>; sin primer video, playlist?list=<id>."""
    lid = e.get('id') or ''
    if not re.match(r'^(RD|PL|OL|UU|FL|LL)[\w-]{8,}$', lid):
        return None                                      # canales (UC...) y otras cosas no cuentan
    mix = lid.startswith('RD')
    primer = lid[2:] if mix and re.match(r'^[\w-]{11}$', lid[2:]) else ''
    url = ('https://www.youtube.com/watch?v=%s&list=%s' % (primer, lid) if primer
           else 'https://www.youtube.com/playlist?list=' + lid)
    return {'id': primer or lid, 'lista': lid, 'tipo': 'mix' if mix else 'playlist',
            'titulo': e.get('title') or ('Mix' if mix else 'Lista'),
            'canal': e.get('channel') or e.get('uploader') or '', 'canal_url': e.get('channel_url') or '', 'url': url}


def _como_mix(v):
    """Video -> su Mix (la lista RD<id> que YouTube arma con ese video de primero)."""
    if v.get('tipo') in ('mix', 'playlist') or not re.match(r'^[\w-]{11}$', v.get('id') or ''):
        return v
    return dict(v, tipo='mix', lista='RD' + v['id'], titulo='Mix - ' + v['titulo'],
                url='https://www.youtube.com/watch?v=%s&list=RD%s' % (v['id'], v['id']))


def buscar_videos(consulta, n=8, con_listas=False):
    """Lista de videos [{id, titulo, canal, canal_url, url}] de YouTube para la búsqueda (yt-dlp, sin abrir nada).
 con_listas=True: lee la página de resultados tal como la ve el usuario, con los Mix y playlists en su lugar
 (tipo 'mix' / 'playlist', con 'lista' = id de la lista), para que "pon el 3er video" cuente igual que él."""
    import yt_dlp
    info = {}
    with yt_dlp.YoutubeDL({'quiet': True, 'skip_download': True, 'extract_flat': True, 'noprogress': True,
                           'no_warnings': True, 'playlistend': n}) as y:
        if con_listas:
            from urllib.parse import quote_plus
            try:
                info = y.extract_info('https://www.youtube.com/results?search_query=' + quote_plus(consulta),
                                      download=False)
            except Exception:
                info = {}
        if not info.get('entries'):
            info = y.extract_info('ytsearch%d:%s' % (n, consulta), download=False)
    lista = []
    for e in (info.get('entries') or [])[:n]:
        if not e or not e.get('id'):
            continue
        if e.get('ie_key') == 'YoutubeTab' or not re.match(r'^[\w-]{11}$', e['id']):
            el = _elemento_lista(e) if con_listas else None
            if el:
                lista.append(el)
            continue
        canal_url = e.get('channel_url') or e.get('uploader_url') or (
            'https://www.youtube.com/channel/' + e['channel_id'] if e.get('channel_id') else '')
        lista.append({'id': e['id'], 'titulo': e.get('title') or consulta,
                      'canal': e.get('channel') or e.get('uploader') or '', 'canal_url': canal_url,
                      'url': 'https://www.youtube.com/watch?v=' + e['id']})
    return lista


def _guardar_ctx(consulta, lista, actual=-1, pagina=''):
    # pagina (01-12): dirección de la página de YouTube de donde se leyó la lista (extensión); '' = búsqueda de Claude
    YT_CTX.update(t=time.time(), consulta=consulta, lista=list(lista), actual=actual, pagina=pagina)


def yt_ctx_vigente():
    return bool(YT_CTX['lista']) and time.time() - YT_CTX['t'] < YT_CTX_SEGUNDOS


def olvidar_yt():
    """Se abrió la portada de YouTube (o algo nuevo): la lista anterior ya no es lo que se ve."""
    YT_CTX.update(t=time.time(), consulta='', lista=[], actual=-1, pagina='')


def buscar_video(consulta):
    """(titulo, url) del primer video de YouTube para la búsqueda, o (None, None). Guarda la lista de resultados."""
    consulta = _limpiar_busqueda(consulta)
    try:
        lista = buscar_videos(consulta)
        if lista:
            _guardar_ctx(consulta, lista, 0)
            return lista[0]['titulo'], lista[0]['url']
    except Exception:
        pass
    try:
        from ytmusicapi import YTMusic
        r = YTMusic(location='CL').search(consulta, filter='videos', limit=1)
        if r and r[0].get('videoId'):
            return r[0].get('title') or consulta, 'https://www.youtube.com/watch?v=' + r[0]['videoId']
    except Exception:
        pass
    return None, None


def _pausar_youtube_music():
    """Si YouTube Music está sonando en Brave, lo pausa por la sesión multimedia de Windows (sin teclas)."""
    try:
        import musica
        i = musica.info_actual()
        if i and i.get('sonando'):
            musica._run(musica._accion('pause'))       # solo la sesión multimedia: nunca teclas
    except Exception:
        pass


def youtube(consulta, abrir_video=True):
    titulo, url = buscar_video(consulta)
    if not url:
        return 'No encontré videos de %s en YouTube.' % _limpiar_busqueda(consulta)
    if not abrir_video:
        return titulo
    _pausar_youtube_music()
    _abrir_web(url)
    return 'Te pongo en YouTube: %s.' % titulo


def youtube_buscar(consulta, abrir=True):
    """Abre la página de resultados y, en paralelo, guarda la lista (para "pon el segundo")."""
    from urllib.parse import quote_plus
    consulta = _limpiar_busqueda(consulta)

    def lista():
        try:
            _guardar_ctx(consulta, buscar_videos(consulta, con_listas=True), -1)
        except Exception:
            pass
    if not abrir:
        lista()
        return YT_CTX['lista']
    olvidar_yt()
    threading.Thread(target=lista, daemon=True).start()
    _abrir_web('https://www.youtube.com/results?search_query=' + quote_plus(consulta))
    return 'Busqué %s en YouTube.' % consulta


# --- seguimiento: "el segundo video", "otro", "abre el canal de ese video"
_ORDINALES = {'primer': 1, 'primero': 1, 'primera': 1, 'segundo': 2, 'segunda': 2, 'tercer': 3, 'tercero': 3,
              'tercera': 3, 'cuarto': 4, 'cuarta': 4, 'quinto': 5, 'quinta': 5, 'sexto': 6, 'sexta': 6,
              'septimo': 7, 'septima': 7, 'octavo': 8, 'octava': 8, 'ultimo': -1, 'ultima': -1,
              'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8}
_ORDINALES_YT = _ORDINALES     # 26-10: más abajo las pestañas redefinen _ORDINALES (sin 'ultimo': "el último video"
# se caía con KeyError); YouTube usa esta copia
_ORD = r'(primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|sext[oa]|septim[oa]|octav[oa]|ultim[oa]|[1-8]|uno|dos|' \
       r'tres|cuatro|cinco|seis|siete|ocho)(?:(?<=\d)(?:er|ro|ra|do|da|to|ta|vo|va|mo|ma|no|na))?'
# ("3er", "2do", "1ro": el número con su terminación, como lo escribe a veces el reconocimiento de voz)
_VERBO_YT = r'(?:y |mejor |ahora )?(?:pon(?:me|le)?|abre(?:me)?|reproduce|dale(?: al?)?|quiero(?: ver)?|ve al?|' \
            r'muestrame|elige|el)?\s*'
YT_NUMERO = re.compile(r'^' + _VERBO_YT + r'(?:el |la |al )?(?:video |resultado |opcion |numero |mix )*(?:numero |n )?' + _ORD +
                       r'(?: video| resultado| mix| de la lista| de los resultados| de ahi| que salio)*$')
YT_ARRIBA = re.compile(r'^(?:y |mejor |ahora )?(?:(?:pon(?:me|le)?|abre(?:me)?|reproduce|dale(?: al?)?) (?:el|al) (?:video )?|'
                       r'(?:el|al) video )(?:de (?:mas )?arriba|que esta (?:mas )?arriba)$')
YT_NUMERO_SUELTO = re.compile(r'\b(?:numero|n)\s+' + _ORD + r'\b|'
                              r'\b(primer[oa]?|segund[oa]|tercer[oa]?|cuart[oa]|quint[oa]|sext[oa]|septim[oa]|'
                              r'octav[oa]|ultim[oa]|[1-8](?:er|ro|ra|do|da|to|ta|vo|va|mo|ma|no|na))\s+'
                              r'(?:video|lista|playlist|resultado|mix)\b|'
                              r'\b(?:video|lista|playlist|resultado|mix)\s+' + _ORD + r'\b')


def _num_yt(g):
    """'3' | '3er' | 'tercer' -> 3 ('ultimo' -> -1)."""
    return int(g[0]) if g[0].isdigit() else _ORDINALES_YT[g]
YT_OTRO = re.compile(r'^(?:y )?(?:pon(?:me)? )?(?:otro|otro video|el siguiente video|siguiente video|el proximo video|'
                     r'el que sigue|pon el siguiente|cambia de video|otro distinto)$')
YT_CANAL = re.compile(r'\b(?:abre|abreme|pon|muestrame|ve a|llevame a|entra a|el)?\s*(?:al |el )?canal (?:de ese|de este|'
                      r'del|de el|de aquel)(?: video| youtuber| tipo| wn| loco)?\b|\b(?:abre|muestrame|ve a) su canal\b')
YT_MAS_CANAL = re.compile(r'\b(?:otro|otros|mas) (?:videos? )?(?:de ese|de este|del mismo) (?:canal|youtuber|tipo|creador)\b|'
                          r'\bmas de ese (?:canal|youtuber|tipo|creador)\b')


def interpretar_seguimiento_yt(n):
    """Frase normalizada -> ('yt_numero', i) | ('yt_otro', None) | ('yt_canal', None) | ('yt_mas_canal', None) | None.
 No mira si hay lista: eso lo decide quien llama (si no hay, se mira la pantalla)."""
    if interpretar_canal(n):
        return None                    # 26-10: "pon el último video de CanalDeEjemplo" es su canal, no la lista
    m = YT_NUMERO.match(n)
    if m:
        g = m.group(1)
        solo_numero = g.isdigit() or g in ('uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho')
        # "dos" a secas puede ser cualquier cosa: el número solo vale con "pon el 2", "el video 2", etc.
        if not solo_numero or re.search(r'\b(video|resultado|opcion|lista|numero|pon|ponme|el|abre|reproduce|mix)\b', n):
            return ('yt_numero', _num_yt(g))
    if YT_ARRIBA.match(n):
        return ('yt_numero', 1)        # 01-12: "pon el de arriba", "el video de más arriba"
    # frase larga con el número metido: "pon la playlist de youtube ... que sería el número 3", "el video 3"
    m = YT_NUMERO_SUELTO.search(n)
    if m and not re.search(r'\b(youtube music|musica|cancion|canciones|tema|temas)\b', n) and (
            re.search(r'\b(videos?|resultados?)\b', n) or (re.search(r'\b(lista|playlist)\b', n) and 'youtube' in n)):
        g = next(x for x in m.groups() if x)
        return ('yt_numero', _num_yt(g))
    if YT_OTRO.match(n):
        return ('yt_otro', None)
    if YT_MAS_CANAL.search(n):
        return ('yt_mas_canal', None)
    if YT_CANAL.search(n):
        return ('yt_canal', None)
    return None


def _hablable(t):
    """Sin emojis ni símbolos raros (la voz los leería)."""
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s\-.,:;!?¿¡\'"()/&+]', ' ', t or '')).strip()


def _abrir_video(i):
    v = YT_CTX['lista'][i]
    YT_CTX.update(actual=i, t=time.time())
    _pausar_youtube_music()
    _abrir_web(v['url'])
    if v.get('tipo') in ('mix', 'playlist'):
        nombre = _hablable(re.sub(r'^\s*(?:mix|lista|playlist)\s*[:\-–]\s*', '', v['titulo'], flags=re.I))
        if v['tipo'] == 'mix':
            return 'Pongo el Mix de %s.' % nombre
        return 'Pongo la lista %s%s.' % (nombre, ', de ' + _hablable(v['canal']) if v['canal'] else '')
    return 'Te pongo %s%s.' % (_hablable(v['titulo']), ', de ' + _hablable(v['canal']) if v['canal'] else '')


def seguimiento_yt(accion, arg=None, abrir=True):
    """Resuelve el seguimiento con la última lista. Devuelve (frase, url) o (None, None) si no hay lista vigente.
 abrir=False: solo dice qué abriría (para pruebas)."""
    if not yt_ctx_vigente():
        return None, None
    lista, actual = YT_CTX['lista'], YT_CTX['actual']
    if accion == 'yt_numero':
        i = len(lista) - 1 if arg == -1 else int(arg) - 1
        if not 0 <= i < len(lista):
            if YT_CTX.get('pagina'):
                return 'Solo veo %d videos en esa página.' % len(lista), None
            return 'Solo tengo %d videos de esa búsqueda.' % len(lista), None
    elif accion == 'yt_otro':
        i = actual + 1 if actual + 1 < len(lista) else 0
    elif accion in ('yt_canal', 'yt_mas_canal'):
        v = lista[actual if actual >= 0 else 0]
        if not v.get('canal_url'):
            return 'No sé cuál es el canal de ese video.', None
        url = v['canal_url'].rstrip('/') + ('/videos' if accion == 'yt_mas_canal' else '')
        if abrir:
            _abrir_web(url)
        return ('Abro el canal de %s.' % (v['canal'] or 'ese video')), url
    else:
        return None, None
    if not abrir:
        return 'Abriría %s.' % _hablable(lista[i]['titulo']), lista[i]['url']
    return _abrir_video(i), lista[i]['url']


# --- 01-12: "pon el primer video" con lo que SE VE en la pestaña de YouTube (extensión de Brave, solo lectura).
# Antes, sin lista de búsqueda, Claude miraba una foto reducida de la pantalla y Haiku a veces leía mal (pidió "Mi Mix"
# y abrió un video de un celular). Ahora la extensión encargo los videos visibles en orden (arriba->abajo,
# izquierda->derecha) y se abre el N-ésimo por su dirección. Si la extensión no responde o no hay videos, lo de
# siempre (la foto). Nunca clics ni teclas: el video se abre con _abrir_web, como todos.
YT_PAGINA_EXT = True           # False = apagado (vuelve a la foto). claudia.py exige que sea True (no un falso)
_URL_VIDEO_YT = re.compile(r'^https?://(?:www\.|m\.)?youtube\.com/(?:watch\?(?:.*&)?v=|shorts/)([\w-]{11})', re.I)


def _video_de_pagina(v):
    """Elemento de la extensión -> elemento de la lista (la dirección se arma aquí: el texto de la página no es
 de confianza), o None."""
    vid, lid = str(v.get('id') or ''), str(v.get('lista') or '')
    if not re.match(r'^[\w-]{11}$', vid):
        return None
    if not re.match(r'^[\w-]{2,80}$', lid):
        lid = ''
    titulo = _hablable(str(v.get('titulo') or ''))[:200]
    if not titulo:
        return None
    canal_url = str(v.get('canal_url') or '')
    if not re.match(r'^https://(?:www\.|m\.)?youtube\.com/(?:@|channel/|c/|user/)[^\s"<>]{1,200}$', canal_url):
        canal_url = ''
    el = {'id': vid, 'titulo': titulo, 'canal': _hablable(str(v.get('canal') or ''))[:100], 'canal_url': canal_url}
    if lid:
        el.update(lista=lid, tipo='mix' if lid.startswith('RD') else 'playlist',
                  url='https://www.youtube.com/watch?v=%s&list=%s' % (vid, lid))
    elif v.get('tipo') == 'short':
        el['url'] = 'https://www.youtube.com/shorts/' + vid
    else:
        el['url'] = 'https://www.youtube.com/watch?v=' + vid
    return el


def videos_pagina_yt(maximo=30):
    """Lo que muestra la pestaña activa de Brave: {'youtube': bool, 'url', 'videos': [...]} o None si no se pudo
 preguntar (sin extensión, extensión sin recargar, sin respuesta)."""
    if not YT_PAGINA_EXT:
        return None
    ext = _ext()
    if ext is None or not hasattr(ext, 'yt_videos'):
        return None
    try:
        r = ext.yt_videos(maximo)
    except Exception:
        return None
    if not isinstance(r, dict):
        return None
    url = str(((r.get('pestana') or {}).get('url')) or r.get('url') or '')
    if not r.get('ok'):
        if r.get('error') == 'no_youtube':
            return {'youtube': False, 'url': url, 'videos': []}
        return None                      # 'accion_desconocida' (falta recargar la extensión), prohibido, sin respuesta
    lista, vistos = [], set()
    for v in r.get('videos') or []:
        el = _video_de_pagina(v) if isinstance(v, dict) else None
        if el and el['url'] not in vistos:
            vistos.add(el['url'])
            lista.append(el)
    return {'youtube': True, 'url': str(r.get('url') or url), 'videos': lista}


def _consulta_de_url(url):
    from urllib.parse import urlparse, parse_qs
    try:
        p = urlparse(url)
        if p.path.rstrip('/') != '/results':
            return None
        return (parse_qs(p.query).get('search_query') or [''])[0]
    except Exception:
        return None


def _sin_tildes(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    return re.sub(r'\s+', ' ', ''.join(c for c in s if not unicodedata.combining(c))).strip()


def ctx_es_lo_que_se_ve(url):
    """¿La lista vigente sigue siendo lo que muestra esta pestaña de YouTube? Sí si: es la página de resultados de
 esa búsqueda, es la misma página de donde se leyó, o es un video (/watch, /shorts: lo abrió Claude de la lista o
 vino solo después; ahí "el tercero" sigue siendo de la lista, no de la barra lateral). No si es otra página de
 listado (la portada, otra búsqueda, un canal...)."""
    url = str(url or '')
    if _URL_VIDEO_YT.match(url):
        return True
    if YT_CTX.get('pagina'):
        return url.split('#')[0].rstrip('/') == YT_CTX['pagina'].split('#')[0].rstrip('/')
    q = _consulta_de_url(url)
    return q is not None and _sin_tildes(q) == _sin_tildes(YT_CTX.get('consulta'))


def yt_numero_pagina(arg, solo_si_otra=False, abrir=True):
    """"pon el N video" con los videos que se ven en la pestaña activa de YouTube. Devuelve la frase, o None para
 seguir como antes (con la lista vigente o, sin lista, mirando la foto de la pantalla).
 solo_si_otra=True (hay lista vigente): solo si la pestaña ya muestra otra cosa (portada, otra página)."""
    d = videos_pagina_yt()
    if not d or not d['youtube']:
        return None                      # sin extensión o la pestaña activa no es YouTube: como antes
    if solo_si_otra and yt_ctx_vigente() and ctx_es_lo_que_se_ve(d['url']):
        return None                      # la lista vigente es lo que se ve (el caso normal "busca X" -> "el 2")
    if not d['videos']:
        return None
    _guardar_ctx('la página de YouTube', d['videos'], -1, pagina=d['url'])
    return seguimiento_yt('yt_numero', arg, abrir=abrir)[0]


def youtube_abrir_exacto(titulo):
    """Abre el video cuyo título se parece más a 'titulo' (lo que Claude leyó en la pantalla)."""
    # "Mix: Gogol Bordello - Wonderlust King (Official Video)" no da resultados tal cual: se busca sin el "Mix:"
    # y, si no aparece, solo con lo de antes del paréntesis. Si era un Mix, se abre el Mix de ese video
    # (watch?v=<id>&list=RD<id>, lo mismo que arma YouTube); si era una lista, se busca esa lista primero.
    pref = re.match(r'^\s*(mix|lista|playlist)\s*[:\-–]\s*', titulo or '', flags=re.I)
    es_mix = bool(pref) and pref.group(1).lower() == 'mix'
    titulo = re.sub(r'^\s*(?:mix|lista|playlist)\s*[:\-–]\s*', '', titulo or '', flags=re.I).strip()
    if pref and not es_mix and titulo:
        try:
            listas = [v for v in buscar_videos(titulo, 8, con_listas=True) if v.get('tipo') == 'playlist']
        except Exception:
            listas = []
        q = normalizar(titulo)
        if listas:
            k = max(range(len(listas)), key=lambda k: difflib.SequenceMatcher(None, q, normalizar(listas[k]['titulo'])).ratio())
            if difflib.SequenceMatcher(None, q, normalizar(listas[k]['titulo'])).ratio() >= 0.6:
                _guardar_ctx(titulo, listas, k)
                return _abrir_video(k)
    # (si la búsqueda calza con un artista, YouTube muestra su ficha y la lista sale vacía: por eso se prueba
    # también solo con el nombre de la canción, lo de después del " - ")
    corto = re.sub(r'\s*[\(\[].*$', '', titulo).strip()
    lista = []
    for q in (titulo, corto, corto.rsplit(' - ', 1)[-1].strip() if ' - ' in corto else ''):
        try:
            lista = buscar_videos(q, 5) if q else []
        except Exception:
            lista = []
        if lista:
            break
    if not lista:
        try:
            from ytmusicapi import YTMusic
            r = YTMusic(location='CL').search(titulo, filter='videos', limit=3)
            lista = [{'id': v['videoId'], 'titulo': v.get('title') or titulo,
                      'canal': ', '.join(a.get('name', '') for a in v.get('artists') or []), 'canal_url': '',
                      'url': 'https://www.youtube.com/watch?v=' + v['videoId']} for v in r if v.get('videoId')]
        except Exception:
            lista = []
    if not lista:
        return 'No encontré ese video en YouTube.'
    q = normalizar(titulo)
    mejor = max(range(len(lista)), key=lambda k: difflib.SequenceMatcher(None, q, normalizar(lista[k]['titulo'])).ratio())
    if es_mix:
        lista = [_como_mix(v) for v in lista]
    _guardar_ctx(titulo, lista, mejor)
    return _abrir_video(mejor)


def youtube_canal(nombre):
    """Abre el canal de YouTube con ese nombre (busca videos y toma el canal que coincide)."""
    lista = buscar_videos(nombre, 8)
    q = normalizar(nombre)
    con_canal = [v for v in lista if v.get('canal_url')]
    if not con_canal:
        return 'No encontré el canal %s.' % nombre
    v = max(con_canal, key=lambda v: difflib.SequenceMatcher(None, q, normalizar(v['canal'])).ratio())
    _guardar_ctx(nombre, lista, lista.index(v))
    _abrir_web(v['canal_url'])
    return 'Abro el canal de %s.' % (v['canal'] or nombre)


# ----------------------------------------------------------------- control del video (sesión multimedia de Windows)
# Pausa, play, adelantar/retroceder y "siguiente" van por la sesión multimedia de Windows (como la música), y la
# pantalla completa abre el video en una ventana de app de Brave maximizada. Nunca teclas ni clics.
YTM_AUMID = '_crx_cinhimbnk'                  # app de YouTube Music instalada desde Brave
PROPIO_AUMID = ('brave.127.0.0.1', 'brave.www.youtube.com_')   # ventanas de app que abre Claude (pantalla completa)
_ID_YT = re.compile(r'(?:[?&]v=|youtu\.be/|/embed/|/shorts/|/live/)([A-Za-z0-9_-]{11})')


def _ventanas_de(exe):
    """[(hwnd, título)] de las ventanas visibles con título de ese programa, de arriba hacia abajo."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd) and _exe_de_ventana(hwnd) == exe:
            res.append((hwnd, _titulo(hwnd)))
        return True
    u.EnumWindows(cada, 0)
    return res


def _run(coro):
    import musica
    return musica._run(coro)


async def _medios():
    """Sesiones multimedia de Brave: [{s, aumid, titulo, tipo 'video'|'musica', youtube, propio, sonando}]."""
    import musica
    m = await musica._manager()                   # administrador reutilizado (25-10: NPSMSvc colapsaba)
    titulos = [t for _, t in _ventanas_de('brave.exe')]
    res = []
    for s in m.get_sessions():
        aumid = s.source_app_user_model_id or ''
        a = aumid.lower()
        if 'brave' not in a:
            continue
        try:
            p = await s.try_get_media_properties_async()
            titulo, artista = p.title or '', p.artist or ''
        except Exception:
            titulo, artista = '', ''
        musica_ = YTM_AUMID in a or bool(titulo and any('YouTube Music' in t and titulo in t for t in titulos))
        propio = a.startswith(PROPIO_AUMID)
        app = YT_APP_AUMID in a                          # la app de YouTube
        youtube = propio or app or bool(titulo and any(titulo in t and re.search(r' - YouTube( - Brave)?$', t)
                                                for t in titulos))
        res.append({'s': s, 'aumid': aumid, 'titulo': titulo, 'artista': artista,
                    'tipo': 'musica' if musica_ else 'video', 'youtube': youtube, 'propio': propio, 'app': app,
                    'sonando': int(s.get_playback_info().playback_status) == 4})
    return res


_ULTIMA = {'video': None, 'musica': None}     # (aumid, título) de la última sesión que controló Claude


def _mejor(lista, tipo):
    """La sesión de ese tipo que conviene controlar: la que suena, luego la de pantalla completa, luego la última
 que tocó Claude (p. ej. la que pausó), luego una de YouTube."""
    c = [x for x in lista if x['tipo'] == tipo]
    ult = _ULTIMA.get(tipo)
    if not c:
        return None
    return max(c, key=lambda x: (x['sonando'], x['propio'], (x['aumid'], x['titulo']) == ult, x.get('app', False),
                                 x['youtube']))


def _posicion(s):
    """(segundos actuales, duración) de la sesión; la posición de Windows se corrige por el tiempo transcurrido."""
    tl = s.get_timeline_properties()
    pos, fin = tl.position.total_seconds(), tl.end_time.total_seconds()
    if int(s.get_playback_info().playback_status) == 4:
        try:
            pos += max(0.0, (dt.datetime.now(dt.timezone.utc) - tl.last_updated_time).total_seconds())
        except Exception:
            pass
    return (min(pos, fin) if fin > 0 else pos), fin


async def _alguno_sonando():
    import musica
    m = await musica._manager()
    return any('brave' in (s.source_app_user_model_id or '').lower()
               and int(s.get_playback_info().playback_status) == 4 for s in m.get_sessions())


def medios_sonando():
    """True si alguna sesión multimedia de Brave (música o video) está sonando. Versión liviana de estado_medios()
 para revisar seguido: sin listar ventanas ni leer títulos."""
    try:
        return bool(_run(_alguno_sonando()))
    except Exception:
        return False


def estado_medios():
    """{'video': {...} o None, 'musica': {...} o None} con titulo y sonando (sin objetos de Windows)."""
    try:
        lista = _run(_medios())
    except Exception:
        return {'video': None, 'musica': None}
    out = {}
    for tipo in ('video', 'musica'):
        x = _mejor(lista, tipo)
        out[tipo] = {k: x[k] for k in ('aumid', 'titulo', 'sonando', 'youtube', 'propio')} if x else None
    return out


def objetivo_medios(orden, ultimo=None, estado=None):
    """A quién va "pausa" / "play" / "adelanta" sin decir qué: 'video', 'musica' o None (no hay nada).
 Pausa y mover: a lo que suena ahora; si suenan ambos, a lo último que pidió (ultimo = 'video' | 'musica').
 Play: a lo que está en pausa; si están ambos en pausa, a lo último que pidió."""
    e = estado if estado is not None else estado_medios()
    v, m = e['video'], e['musica']
    pref = 'video' if ultimo == 'video' else 'musica'
    if orden == 'play':
        vp, mp = bool(v and not v['sonando']), bool(m and not m['sonando'])
        if vp and mp:
            return pref
        if vp and not (m and m['sonando'] and pref == 'musica'):
            return 'video'
        return 'musica' if m else ('video' if v else None)
    vs, ms = bool(v and v['sonando']), bool(m and m['sonando'])
    if vs and ms:
        return pref
    if vs or ms:
        return 'video' if vs else 'musica'
    if orden == 'pausa':
        return None
    return pref if (v if pref == 'video' else m) else ('video' if v else 'musica' if m else None)


async def _operar(tipo, orden, seg=0.0, aumid=None, titulo=None):
    """Hace la orden en la mejor sesión del tipo (o en la indicada por aumid/título). Devuelve un dict o None."""
    lista = await _medios()
    if aumid is not None:
        x = next((y for y in lista if y['aumid'] == aumid and (not titulo or y['titulo'] == titulo)), None)
    else:
        x = _mejor(lista, tipo)
    if x is None:
        return None
    s = x['s']
    if orden != 'posicion':
        _ULTIMA[x['tipo']] = (x['aumid'], x['titulo'])
    r = {'titulo': x['titulo'], 'sonando': x['sonando'], 'aumid': x['aumid'], 'propio': x['propio'], 'ok': False}
    c = s.get_playback_info().controls
    if orden == 'pausa':
        r['ok'] = bool(await s.try_pause_async())
    elif orden == 'play':
        r['ok'] = bool(await s.try_play_async())
    elif orden in ('mover', 'ir'):
        if not c.is_playback_position_enabled:
            r['no_permite'] = True
            return r
        pos, fin = _posicion(s)
        destino = pos + seg if orden == 'mover' else seg
        destino = max(0.0, min(destino, fin - 1)) if fin > 1 else max(0.0, destino)
        r['ok'] = bool(await s.try_change_playback_position_async(int(destino * 10_000_000)))
        r.update(desde=pos, destino=destino, fin=fin)
    elif orden == 'siguiente':
        if not c.is_next_enabled:
            r['no_permite'] = True
            return r
        r['ok'] = bool(await s.try_skip_next_async())
    elif orden == 'anterior':
        if not c.is_previous_enabled:
            r['no_permite'] = True
            return r
        r['ok'] = bool(await s.try_skip_previous_async())
    elif orden == 'posicion':
        r['pos'], r['fin'] = _posicion(s)
        r['ok'] = True
    return r


def _op(tipo, orden, seg=0.0, **k):
    try:
        return _run(_operar(tipo, orden, seg, **k))
    except Exception:
        return None


def _dur(s):
    s = int(round(abs(s)))
    if s < 60:
        return 'un segundo' if s == 1 else '%d segundos' % s
    m, r = divmod(s, 60)
    t = 'un minuto' if m == 1 else '%d minutos' % m
    return t + (' y medio' if r == 30 else ' y %d segundos' % r if r else '')


NO_HAY_VIDEO = 'No encuentro un video de YouTube abierto.'


def video_pausar():
    r = _op('video', 'pausa')
    if r is None:
        return NO_HAY_VIDEO
    if not r['sonando']:
        return 'El video ya está en pausa.'
    return 'Video en pausa.' if r['ok'] else 'No pude pausar el video.'


def video_play():
    e = estado_medios()
    if e['video'] is None:
        return NO_HAY_VIDEO
    if e['musica'] and e['musica']['sonando']:
        _op('musica', 'pausa')                       # que no suenen dos a la vez
    r = _op('video', 'play')                     # siempre se pide play: Windows tarda un poco en avisar la pausa
    return 'Sigue el video.' if r and r['ok'] else 'No pude reanudar el video.'


def mover_medio(tipo, segundos):
    """Adelanta (segundos > 0) o retrocede (segundos < 0) el video o la canción."""
    r = _op(tipo, 'mover', float(segundos))
    if r is None:
        return NO_HAY_VIDEO if tipo == 'video' else 'No encuentro música sonando en Brave.'
    if r.get('no_permite'):
        return 'Ese %s no me deja moverlo.' % ('video' if tipo == 'video' else 'tema')
    if not r['ok']:
        return 'No pude moverlo.'
    if r['destino'] <= 0.5 and segundos < 0:
        return 'Lo dejé al principio.'
    return '%s %s.' % ('Adelanté' if segundos > 0 else 'Retrocedí', _dur(segundos))


def video_adelantar(segundos=10):
    return mover_medio('video', abs(float(segundos)))


def video_retroceder(segundos=10):
    return mover_medio('video', -abs(float(segundos)))


def _reloj(s):
    h, r = divmod(int(s), 3600)
    return '%d:%02d:%02d' % (h, r // 60, r % 60) if h else '%d:%02d' % divmod(int(s), 60)


def _duracion_hablada(s):
    """30-10: 12000 -> '3 horas y 20 minutos' (para "Ese video dura ...")."""
    s = int(round(s))
    h, r = divmod(s, 3600)
    m = r // 60
    partes = []
    if h:
        partes.append('una hora' if h == 1 else '%d horas' % h)
    if m or not h:
        partes.append('un minuto' if m == 1 else '%d minutos' % m)
    return ' y '.join(partes)


def _sesion_del_sitio(sitio):
    """30-10: (aumid, título) de la sesión de video de Brave cuya ventana es de ese sitio ("kick": título
 "... on KICK - Brave"), o (None, None)."""
    s = re.sub(r'[^a-z0-9]', '', (sitio or '').lower())
    if not s:
        return None, None
    try:
        lista = _run(_medios())
        titulos = [t.lower() for _, t in _ventanas_de('brave.exe')]
    except Exception:
        return None, None
    for x in sorted(lista, key=lambda y: not y['sonando']):
        if x['tipo'] != 'video' or not x['titulo']:
            continue
        cabeza = x['titulo'][:25].lower()
        if any(t.startswith(cabeza) and s in re.sub(r'[^a-z0-9]', '', t) for t in titulos):
            return x['aumid'], x['titulo']
    return None, None


def _video_ir_ext(segundos, sitio):
    """30-10: respaldo con la extensión de Claude (acción fija 'video_ir': video.currentTime en la pestaña con video:
 el sitio nombrado, la que suena o la activa). dict de la extensión o None si no está."""
    ext = _ext()
    if ext is None or not ext.disponible():
        return None
    try:
        return ext.pedir('video_ir', {'segundos': float(segundos), 'sitio': sitio or '', 'estricto': bool(sitio)},
                         espera=8.0)
    except Exception:
        return None


def video_ir(segundos, sitio=None):
    """Lleva el video a ese segundo (sesión multimedia de Windows; si no deja o falla, la extensión de Brave). Si el
 momento pasa el final: "Ese video dura X" (no lo mueve)."""
    segundos = float(segundos)
    if sitio is None and time.time() - _FRASE_IR['t'] < 15:
        sitio = _FRASE_IR['sitio'] or None
    k = {}
    if sitio:
        aumid, titulo = _sesion_del_sitio(sitio)
        if aumid is not None:
            k = {'aumid': aumid, 'titulo': titulo}
    pos = _op('video', 'posicion', **k)
    if pos and pos.get('fin', 0) > 1 and segundos >= pos['fin']:
        return 'Ese video dura %s; no llega a ese momento.' % _duracion_hablada(pos['fin'])
    if pos and not k:
        k = {'aumid': pos['aumid'], 'titulo': pos['titulo']}
    r = _op('video', 'ir', segundos, **k)
    if r is None or r.get('no_permite') or not r['ok']:
        e = _video_ir_ext(segundos, sitio)         # Kick u otro sitio que no deja moverlo por Windows
        if e and e.get('ok'):
            return 'Lo dejé al principio.' if segundos <= 0 else 'Lo dejé en el %s.' % _reloj(e.get('destino', segundos))
        if e and e.get('error') == 'pasa_el_final' and e.get('duracion'):
            return 'Ese video dura %s; no llega a ese momento.' % _duracion_hablada(e['duracion'])
        if r is None:
            return NO_HAY_VIDEO
        return 'Ese video no me deja moverlo.' if r.get('no_permite') else 'No pude moverlo.'
    return 'Lo dejé al principio.' if segundos <= 0 else 'Lo dejé en el %s.' % _reloj(r['destino'])


def video_reiniciar():
    r = _op('video', 'ir', 0.0)
    if r is None:
        return NO_HAY_VIDEO
    if r.get('no_permite') or not r['ok']:
        return 'No pude volver al principio de ese video.'
    if not r['sonando']:
        _op('video', 'play')
    return 'Desde el principio.'


def video_siguiente():
    r = _op('video', 'siguiente')
    if r is None:
        return NO_HAY_VIDEO
    if r.get('no_permite'):
        return 'Este video no tiene un siguiente en la lista.'
    return 'Siguiente video.' if r['ok'] else 'No pude pasar al siguiente.'


def video_anterior():
    r = _op('video', 'anterior')
    if r is None:
        return NO_HAY_VIDEO
    if r.get('no_permite'):
        return 'Este video no tiene uno anterior en la lista.'
    return 'Video anterior.' if r['ok'] else 'No pude volver al video anterior.'


def que_video():
    """Título del video de YouTube abierto en Brave (o None si no hay ninguno: quien llama mira la pantalla)."""
    v = estado_medios().get('video')
    if not v or not v.get('titulo'):
        return None
    t = _hablable(v['titulo'])
    return ('Estás viendo %s.' if v['sonando'] else 'Tienes en pausa %s.') % t


# --- teclas para la página (recargar, bajar, subir): SOLO a la ventana de la app de YouTube (o, si la app no está
# instalada, a una ventana de Brave cuya pestaña activa es YouTube).
# Antes de cada tecla se trae Brave al frente y se vuelve a revisar que la ventana activa sea esa misma, de Brave y
# con YouTube; si no, no se manda nada. Nunca se escribe texto. Teclas: F5, Av Pág y Re Pág (nada de espacio,
# flechas, números, Inicio ni Fin: en YouTube esas mueven o pausan el video).
_TITULO_YT = re.compile(r'(?:^|\s-\s)YouTube - Brave$')
VK_F5, VK_PAGEDOWN, VK_PAGEUP = 0x74, 0x22, 0x21
_TECLAS_PAGINA = {'recargar': (VK_F5, False), 'bajar': (VK_PAGEDOWN, True), 'subir': (VK_PAGEUP, True)}
_MODIFICADORAS = (0x10, 0x11, 0x12, 0x5B, 0x5C)              # Shift, Ctrl, Alt, Windows izq. y der.
NO_HAY_YOUTUBE = 'No encontré Brave con YouTube abierto, así que no hice nada.'
NO_TECLAS_NAVEGADOR = ('Con YouTube en el navegador no puedo recargar ni mover la página, porque ahí no aprieto '
                       'teclas. Hazlo tú con la rueda del mouse o con F5.')


def _es_ventana_youtube(hwnd):
    """Con la app de YouTube instalada: solo una ventana de ESA app (por su identificador de Windows). Sin la app
 (respaldo): una ventana normal de Brave con YouTube en la pestaña activa. Nunca YouTube Music ni la ventana de
 pantalla completa que abre Claude."""
    if not hwnd or not _ventana_viva(hwnd):
        return False
    if app_youtube_instalada():
        return es_ventana_app_youtube(hwnd)
    t = _titulo(hwnd)
    return bool(_TITULO_YT.search(t)) and 'YouTube Music' not in t


def _ventana_youtube():
    """La ventana de YouTube a controlar: la del video que suena (por título) o la más arriba."""
    cands = [(h, t) for h, t in _ventanas_de('brave.exe') if _es_ventana_youtube(h)]
    if not cands:
        return None
    v = (estado_medios().get('video') or {})
    if v.get('titulo'):
        for h, t in cands:
            if v['titulo'] in t:
                return h
    return cands[0][0]


def _primer_plano():
    u = ctypes.windll.user32
    u.GetForegroundWindow.restype = ctypes.c_void_p
    return u.GetForegroundWindow() or 0


def _al_frente(hwnd):
    """Trae la ventana al frente (sin teclas). True si quedó como ventana activa."""
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)                                    # SW_RESTORE
    if _primer_plano() == hwnd:
        return True
    _permitir_foco()
    for intento in range(2):
        mio = k.GetCurrentThreadId()
        otro = u.GetWindowThreadProcessId(_primer_plano(), None)
        unido = bool(otro and otro != mio and u.AttachThreadInput(mio, otro, True))
        try:
            if intento:     # 2.º intento (24-10): encima de todo un instante y de vuelta a normal (Claude y la burbuja,
                sin = 0x0001 | 0x0002 | 0x0040              # que son "siempre encima", siguen arriba). NOSIZE|NOMOVE|SHOW
                u.SetWindowPos(hwnd, ctypes.c_void_p(-1), 0, 0, 0, 0, sin)          # HWND_TOPMOST
                u.SetWindowPos(hwnd, ctypes.c_void_p(-2), 0, 0, 0, 0, sin)          # HWND_NOTOPMOST
            u.BringWindowToTop(hwnd)
            u.SetForegroundWindow(hwnd)
        finally:
            if unido:
                u.AttachThreadInput(mio, otro, False)
        for _ in range(10):
            time.sleep(0.05)
            if _primer_plano() == hwnd:
                return True
    return False


# ----------------------------------------------------------------- lo que se abre queda a la vista (24-10)
# Claudia corre en pythonw (sin ventana): Windows no deja que lo que abre pase al frente (queda detrás o parpadeando
# en la barra) y, si Brave estaba minimizado, la pestaña nueva se abre dentro de esa ventana minimizada. Después de
# abrir se busca la ventana (hasta ~5 s), se restaura si está minimizada y se trae al frente. Sin teclas ni clics.
ESPERAR_FRENTE = False          # True: espera a que termine (pruebas); False: en otro hilo (no frena la respuesta)
_FRENTE = {'hilo': None, 'ultimo': None}       # 'ultimo': (hwnd, nueva) de la última ventana mostrada (pruebas)


def _permitir_foco():
    """Deja que cualquier proceso tome el primer plano (solo sirve si Claudia lo tiene; no molesta si no)."""
    try:
        ctypes.windll.user32.AllowSetForegroundWindow(-1)        # ASFW_ANY
    except Exception:
        pass


def _brave_normales():
    """{hwnd: título} de las ventanas normales de Brave (sin las apps de YouTube ni YouTube Music)."""
    return {h: t for h, t in _ventanas_de('brave.exe') if '_crx_' not in _aumid_ventana(h).lower()}


def _ventanas_ytm():
    return {h: t for h, t in _ventanas_de('brave.exe') if YTM_AUMID in _aumid_ventana(h).lower()}


def _carpetas_abiertas():
    return {h: t for h, t in _ventanas_de('explorer.exe') if _clase(h) == 'CabinetWClass'}


def _normales_dict():
    return {h: (t, e) for h, t, e in _ventanas_normales()}


def _esperar_ventana(listar, antes, segundos=5.0, titulo=True):
    """(hwnd, nueva) de la ventana que apareció (o cuyo título cambió: la pestaña o carpeta nueva) o (None, False)."""
    fin = time.time() + segundos
    while time.time() < fin:
        time.sleep(0.2)
        try:
            ahora = listar()
        except Exception:
            continue
        nuevas = [h for h in ahora if h not in antes]
        if nuevas:
            return nuevas[0], True
        if titulo:
            cambiadas = [h for h, t in ahora.items() if antes.get(h) != t]
            if cambiadas:
                return cambiadas[0], False
    return None, False


def _mostrar(hwnd, nueva, pedida=None, maximizar_nueva=True):
    """Restaura (si está minimizada), deja en la pantalla pedida ('principal' | 'secundaria' | 'otra', maximizada
 ahí) y trae al frente. Una ventana que ya estaba vuelve a su estado (maximizada si lo estaba); una nueva se
 maximiza (si maximizar_nueva). Brave a veces reacomoda la ventana al terminar de cargar: se revisa a los 1,2 s."""
    u = ctypes.windll.user32
    if not hwnd or not u.IsWindow(hwnd):
        return False
    _FRENTE['ultimo'] = (hwnd, nueva)
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)                                    # SW_RESTORE (vuelve maximizada si lo estaba)
    destino = None
    if pedida:
        actual = _pantalla_de(hwnd) or 'principal'
        destino = pedida if pedida in ('principal', 'secundaria') else \
            ('principal' if actual == 'secundaria' else 'secundaria')
        if destino == 'secundaria' and len(_monitores()) < 2:
            destino = 'principal'
        _colocar(hwnd, destino)
    elif nueva and maximizar_nueva and not u.IsZoomed(hwnd):
        u.ShowWindow(hwnd, 3)                                    # SW_MAXIMIZE
    ok = _al_frente(hwnd)
    time.sleep(1.2)
    if u.IsWindow(hwnd):
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
        if destino and (_pantalla_de(hwnd) != destino or not u.IsZoomed(hwnd)):
            _colocar(hwnd, destino)
        elif not destino and nueva and maximizar_nueva and not u.IsZoomed(hwnd):
            u.ShowWindow(hwnd, 3)
        if _primer_plano() != hwnd:
            ok = _al_frente(hwnd)
    return ok


def _al_frente_luego(trabajo):
    """Corre trabajo() en otro hilo (o aquí mismo si ESPERAR_FRENTE). Nunca lanza errores."""
    def correr():
        try:
            trabajo()
        except Exception:
            pass
    if ESPERAR_FRENTE:
        correr()
        return
    h = threading.Thread(target=correr, daemon=True)
    _FRENTE['hilo'] = h
    h.start()


def _frente_brave(antes, pedida):
    hwnd, nueva = _esperar_ventana(_brave_normales, antes, 5.0)
    if not hwnd:                    # no se notó el cambio: la ventana de Brave de más arriba (ahí cae la pestaña)
        ahora = _brave_normales()
        hwnd = next(iter(ahora), None)
    _mostrar(hwnd, nueva, pedida)


# ----------------------------------------------------------------- "abre Brave" = la ventana que ya está (24-10)
# Lanzar brave.exe sin dirección abre SIEMPRE una ventana nueva. Ahora "abre Brave / el navegador" trae al frente la
# ventana de Brave que ya estaba (la última usada; se restaura si estaba minimizada), sin lanzar nada. Si Brave está
# cerrado, lo abre. Pestaña nueva solo si se pide ("abre una pestaña nueva"): brave.exe <dirección> con Brave abierto
# la abre como pestaña de la última ventana usada (probado con un perfil aparte: una dirección https o about:blank
# cae en la misma ventana; about:newtab y brave://newtab abren otra ventana, por eso se usa la página de Google, el
# buscador del usuario). Ventana nueva solo con "abre una ventana nueva de Brave" (--new-window). Sin teclas ni clics.
BRAVE_PESTANA_NUEVA = 'https://www.google.com/'
_NAVEGADOR = r'(?:brave|navegador|internet)'


def _brave_principales():
    """[hwnd] de las ventanas normales de Brave (sin apps ni las ventanas grandes de video que abre Claude), de arriba
 hacia abajo: la primera es la última usada."""
    return [h for h in _brave_normales() if not _aumid_ventana(h).lower().startswith(PROPIO_AUMID)]


def _ultima_brave(lista):
    """La ventana de Brave que el usuario usó último: la de más arriba que no esté minimizada; si todas lo están, la
 última minimizada (Windows manda al fondo la ventana que se minimiza)."""
    u = ctypes.windll.user32
    visibles = [h for h in lista if not u.IsIconic(h)]
    return visibles[0] if visibles else (lista[-1] if lista else None)


def _es_brave(a):
    """True si lo encontrado para "abre X" es el navegador Brave (APPS o el acceso del menú Inicio)."""
    if not a:
        return False
    d = a.get('destino')
    d = d[0] if isinstance(d, (list, tuple)) and d else d
    return normalizar(a.get('nombre', '')) in ('brave', 'brave browser') or \
        os.path.basename(str(d or '')).lower() == 'brave.exe'


def brave_al_frente():
    """"Abre Brave": la ventana que ya está, al frente (no abre otra). Si no hay ninguna, abre Brave."""
    pedida = _tomar_pantalla_pedida()
    try:
        hwnd = _ultima_brave(_brave_principales())
    except Exception:
        hwnd = None
    if not hwnd:
        antes = {}
        _permitir_foco()
        if os.path.exists(BRAVE):
            subprocess.Popen([BRAVE] + list(BRAVE_EXTRA), close_fds=True)
        else:
            os.startfile('https://www.google.com')
        _al_frente_luego(lambda: _frente_brave(antes, pedida))
        return 'Abriendo Brave.'
    _permitir_foco()
    _al_frente_luego(lambda: _mostrar(hwnd, False, pedida))
    return 'Ahí tienes Brave.'


def brave_pestana_nueva(url=None):
    """"Abre una pestaña nueva": pestaña en la ventana de Brave que ya está (o Brave nuevo si estaba cerrado)."""
    _abrir_web(url or BRAVE_PESTANA_NUEVA)
    return 'Listo, abrí una pestaña nueva en Brave.'


def brave_ventana_nueva():
    """"Abre una ventana nueva de Brave" (solo si se pide así)."""
    pedida = _tomar_pantalla_pedida()
    try:
        antes = _brave_normales()
    except Exception:
        antes = {}
    _permitir_foco()
    subprocess.Popen([BRAVE] + list(BRAVE_EXTRA) + ['--new-window'], close_fds=True)
    _al_frente_luego(lambda: _frente_brave(antes, pedida))
    return 'Listo, abrí una ventana nueva de Brave.'


def interpretar_brave(n):
    """Frase normalizada -> ('brave', 'frente' | 'pestana' | 'ventana') | ('pagina', sitio) | None.
 "abre Brave / el navegador / muéstrame Brave" = la ventana que ya está; "abre una pestaña nueva (con X)";
 "abre X en una pestaña nueva"; "abre una ventana nueva de Brave"."""
    n = re.sub(r'\s+(?:por favor|porfa)$', '', (n or '').strip())
    verbo = r'(?:abre|abreme|abrir|abri|abras|inicia|lanza|pon|ponme|muestra|muestrame|trae|traeme|crea|creame|agrega|' \
            r'agregame|quiero|necesito|dame)'
    pestana = r'(?:(?:una |otra |un |otro )?(?:nueva pestana|pestana nueva|nuevo tab|tab nuevo|pestana en blanco)|' \
              r'otra pestana|otro tab)'
    sufijo = r'(?:\s+(?:en|de|del)\s+(?:el )?' + _NAVEGADOR + r')?'
    if re.match(r'^(?:' + verbo + r'\s+)?' + pestana + sufijo + r'$', n):      # también "pestaña nueva" a secas
        return ('brave', 'pestana')
    m = re.match(r'^' + verbo + r'\s+' + pestana + sufijo + r'\s+(?:con|de|para|en)\s+(?:la pagina de |el sitio de )?'
                 r'(?:la |el )?(.+)$', n)
    if m:
        return ('pagina', m.group(1).strip())
    m = re.match(r'^' + verbo + r'\s+(?:la pagina de |el sitio de )?(?:la |el )?(.+?)\s+(?:en|con)\s+' + pestana +
                 sufijo + r'$', n)
    if m:
        return ('pagina', m.group(1).strip())
    if re.match(r'^' + verbo + r'\s+(?:una |otra |un |otro )?(?:nueva ventana|ventana nueva|otra ventana)\s+'
                r'(?:de |del |en )?(?:el )?' + _NAVEGADOR + r'$', n) or \
            re.match(r'^' + verbo + r'\s+(?:el |otro )?' + _NAVEGADOR + r'\s+en\s+(?:una |otra )?(?:nueva ventana|'
                     r'ventana nueva|otra ventana)$', n):
        return ('brave', 'ventana')
    if re.match(r'^(?:' + verbo + r'|ve a|anda a|vuelve a|cambia a|cambiate a|pasate a|llevame a|vamos a)\s+'
                r'(?:el |mi |al )?(?:navegador(?: brave)?|brave|internet)$', n):
        return ('brave', 'frente')
    return None


def _frente_app(antes, exe, ytm, pedida):
    """App recién abierta: su ventana nueva (la del mismo programa primero) o, si ya estaba abierta, la que tenía."""
    if ytm:
        hwnd, nueva = _esperar_ventana(_ventanas_ytm, antes, 10.0, titulo=False)
        hwnd = hwnd or next(iter(_ventanas_ytm()), None)
        return _mostrar(hwnd, nueva, pedida, maximizar_nueva=False)
    fin = time.time() + 10.0
    hwnd = None
    while time.time() < fin and not hwnd:
        time.sleep(0.25)
        nuevas = [(h, e) for h, (t, e) in _normales_dict().items() if h not in antes]
        hwnd = next((h for h, e in nuevas if exe and e == exe), None) or (nuevas[0][0] if nuevas else None)
    nueva = bool(hwnd)
    if not hwnd and exe and exe != 'explorer.exe':               # ya estaba abierta (Discord, Spotify...)
        hwnd = next((h for h, (t, e) in _normales_dict().items() if e == exe), None)
    if hwnd:
        _mostrar(hwnd, nueva, pedida, maximizar_nueva=False)     # cada programa abre con el tamaño que recuerda


def _exe_destino(tipo, destino):
    if tipo == 'exe':
        d = destino[0] if isinstance(destino, (list, tuple)) else destino
        return os.path.basename(str(d)).lower()
    if tipo == 'archivo' and str(destino).lower().endswith('.exe'):
        return os.path.basename(str(destino)).lower()
    if tipo == 'cmd':
        return 'cmd.exe'
    return None


def _lanzar_app_al_frente(tipo, destino, nombre=''):
    """Lanza un programa (no juegos) y deja su ventana a la vista."""
    if tipo == 'web':
        _lanzar(tipo, destino)              # _abrir_web ya se encarga
        return
    pedida = _tomar_pantalla_pedida()
    ytm = 'youtube music' in normalizar(nombre or '')
    antes = _ventanas_ytm() if ytm else _normales_dict()
    _permitir_foco()
    _lanzar(tipo, destino)
    exe = _exe_destino(tipo, destino)
    _al_frente_luego(lambda: _frente_app(antes, exe, ytm, pedida))


def _modificadora_apretada():
    u = ctypes.windll.user32
    return any(u.GetAsyncKeyState(vk) & 0x8000 for vk in _MODIFICADORAS)


def _pulsar(vk, extendida):
    """Una pulsación de una tecla (bajar y soltar). Av/Re Pág van como teclas extendidas (si no, con Bloq Num
 serían el 3 y el 9 del teclado numérico)."""
    u = ctypes.windll.user32
    sc = u.MapVirtualKeyW(vk, 0)
    f = 0x1 if extendida else 0
    u.keybd_event(vk, sc, f, 0)
    u.keybd_event(vk, sc, f | 0x2, 0)


def teclas_pagina(accion, veces=1):
    """accion: 'recargar' | 'bajar' | 'subir'. Manda la tecla solo si la ventana activa es Brave con YouTube."""
    if accion not in _TECLAS_PAGINA:
        return 'No sé hacer eso en la página.'
    if not youtube_en_app():
        # YouTube en el navegador (24-10): la excepción de teclas es SOLO para la app verificada; a Brave nunca
        return NO_TECLAS_NAVEGADOR
    vk, ext = _TECLAS_PAGINA[accion]
    veces = 1 if accion == 'recargar' else max(1, min(int(veces or 1), 6))
    hwnd = _ventana_youtube()
    if not hwnd and app_youtube_instalada():
        # a propósito NO se abre la app aquí: si no se reconoció la ventana, abrirla de nuevo llenaría de ventanas
        return 'No encontré la app de YouTube abierta, así que no hice nada. Di "abre YouTube" para abrirla.'
    if not hwnd:
        return NO_HAY_YOUTUBE
    if not _al_frente(hwnd):
        return 'No pude traer YouTube al frente, así que no hice nada.'
    hechas = 0
    for _ in range(veces):
        # revisión justo antes de cada tecla: la ventana activa tiene que seguir siendo Brave con YouTube
        if _primer_plano() != hwnd or not _es_ventana_youtube(hwnd):
            break
        if _modificadora_apretada():
            return 'Tienes apretada una tecla como Control o Mayúscula; suéltala y me lo pides de nuevo.'
        _pulsar(vk, ext)
        hechas += 1
        time.sleep(0.15)
    if not hechas:
        return 'La ventana activa ya no era YouTube, así que no hice nada.'
    if accion == 'recargar':
        return 'Recargué la página de YouTube.'
    return 'Bajé en la página.' if accion == 'bajar' else 'Subí en la página.'


def video_permite_siguiente():
    try:
        async def ver():
            x = _mejor(await _medios(), 'video')
            return bool(x and x['s'].get_playback_info().controls.is_next_enabled)
        return _run(ver())
    except Exception:
        return False


# --- pantalla completa: ventana de app de Brave (sin barras) maximizada en la pantalla pedida
_SERVIDOR = {'puerto': None}


def _servidor_video():
    """Puerto de un servidor local mínimo (solo 127.0.0.1) que redirige al reproductor de YouTube. Hace falta
 porque YouTube no deja abrir /embed/ sin una página de origen (error 153); con la redirección sí, y como la
 página final es youtube.com el video arranca con sonido. Solo acepta /v/<id de 11 letras>/<segundos>."""
    if _SERVIDOR['puerto']:
        return _SERVIDOR['puerto']
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Pedido(BaseHTTPRequestHandler):
        def do_GET(self):
            m = re.match(r'^/v/([A-Za-z0-9_-]{11})/(\d{1,6})$', self.path)
            if not m:
                self.send_response(404)
                self.end_headers()
                return
            destino = 'https://www.youtube.com/embed/%s?autoplay=1&start=%s&rel=0' % m.groups()
            html = ('<!doctype html><meta charset="utf-8"><title>Video</title><body style="background:#000">'
                    '<script>location.replace("%s")</script>' % destino).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Referrer-Policy', 'strict-origin-when-cross-origin')
            self.end_headers()
            self.wfile.write(html)

        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(('127.0.0.1', 0), Pedido)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _SERVIDOR['puerto'] = srv.server_address[1]
    return _SERVIDOR['puerto']


def _id_video(x):
    """Id de YouTube del video de la sesión x: estado de la pantalla completa, URL de la pestaña (UI Automation),
 la lista de Claude o, al final, buscando el título."""
    pc_ = _leer_estado().get('pantalla_completa') or {}
    if x and x.get('propio') and pc_.get('id'):
        return pc_['id']
    titulo = (x or {}).get('titulo') or ''
    if titulo:
        try:
            ctypes.windll.ole32.CoInitializeEx(None, 0)       # multihilo (como todo Claudia: evita caídas de COM)
        except Exception:
            pass
        for h, t in _ventanas_de('brave.exe'):
            if titulo in t:
                m = _ID_YT.search(_url_brave(h) or '')
                if m:
                    return m.group(1)
    if YT_CTX['lista'] and YT_CTX['actual'] >= 0:
        v = YT_CTX['lista'][YT_CTX['actual']]
        if not titulo or difflib.SequenceMatcher(None, normalizar(titulo), normalizar(v['titulo'])).ratio() >= 0.6:
            return v['id']
    if titulo:
        try:
            lista = buscar_videos(titulo, 3)
            q = normalizar(titulo)
            mejor = max(lista, key=lambda v: difflib.SequenceMatcher(None, q, normalizar(v['titulo'])).ratio())
            if difflib.SequenceMatcher(None, q, normalizar(mejor['titulo'])).ratio() >= 0.75:
                return mejor['id']
        except Exception:
            pass
    return None


def _ventana_viva(hwnd):
    return bool(hwnd) and bool(ctypes.windll.user32.IsWindow(hwnd)) and _exe_de_ventana(hwnd) == 'brave.exe'


def _abrir_app(url, espera=15):
    """Abre brave.exe --app=<url> y devuelve el hwnd de la ventana nueva (o None)."""
    antes = {h for h, _ in _ventanas_de('brave.exe')}
    subprocess.Popen([BRAVE, '--app=' + url], close_fds=True)
    fin = time.time() + espera
    while time.time() < fin:
        time.sleep(0.25)
        nuevas = [h for h, _ in _ventanas_de('brave.exe') if h not in antes]
        if nuevas:
            return nuevas[0]
    return None


def _cerrar(hwnd):
    if _ventana_viva(hwnd):
        ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)        # WM_CLOSE solo a la ventana que abrió Claude


def _colocar(hwnd, pantalla):
    """Maximiza la ventana en la pantalla pedida ('principal' | 'secundaria'). Devuelve la pantalla donde quedó
 (o None si no quedó maximizada donde se pidió)."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32

    def hacer():
        mons = _monitores()
        elegido = next((m for m in mons if m[4] == (pantalla != 'secundaria')), None) or \
            next((m for m in mons if m[4]), mons[0] if mons else None)
        if elegido is None:
            u.ShowWindow(hwnd, 3)
            return 'principal'
        izq, arr, der, aba, principal = elegido
        u.ShowWindow(hwnd, 9)                                        # SW_RESTORE
        u.SetWindowPos(hwnd, 0, izq, arr, der - izq, aba - arr, 0x0004)   # NOZORDER
        u.ShowWindow(hwnd, 3)                                        # SW_MAXIMIZE en esa pantalla
        try:
            u.SetForegroundWindow(hwnd)
        except Exception:
            pass
        r = w.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        ok = izq <= cx < der and arr <= cy < aba and bool(u.IsZoomed(hwnd))
        return ('principal' if principal else 'secundaria') if ok else None
    return _con_dpi_real(hacer)


def _espera_propio_sonando(segundos=10):
    fin = time.time() + segundos
    while time.time() < fin:
        time.sleep(0.5)
        try:
            if any(x['propio'] and x['sonando'] for x in _run(_medios())):
                return True
        except Exception:
            pass
    return False


_SITIO_VIDEO = re.compile(r'\b(kick|twitch|youtube|vimeo|dailymotion|netflix|crunchyroll|tiktok|rumble|bilibili|'
                          r'niconico|disney|prime video)\b')
_NOMBRE_SITIO = {'youtube.com': 'YouTube', 'youtu.be': 'YouTube', 'kick.com': 'Kick', 'twitch.tv': 'Twitch',
                 'vimeo.com': 'Vimeo', 'netflix.com': 'Netflix', 'crunchyroll.com': 'Crunchyroll', 'tiktok.com': 'TikTok'}
_FRASE_PC = {'n': '', 't': 0.0}         # última frase de "pantalla completa" (interpretar_video): de ahí sale el sitio
_PC_EXT_AVISO = {'hecho': False}


def _sitio_pedido(texto):
    """'kick' | 'twitch' | 'youtube'... si la frase nombra un sitio de video, o ''."""
    m = _SITIO_VIDEO.search(normalizar(texto or ''))
    return m.group(1).replace(' ', '') if m else ''


def _nombre_sitio(url):
    h = re.sub(r'^www\.|^m\.', '', (re.match(r'^[a-z]+://([^/:?#]+)', (url or '').lower()) or [None, ''])[1])
    for dom, nombre in _NOMBRE_SITIO.items():
        if h == dom or h.endswith('.' + dom):
            return nombre
    return h


def _es_del_sitio(pestana, sitio):
    """29-10: ¿la pestaña (url/título) es del sitio pedido? (youtube, kick, twitch...)."""
    s = re.sub(r'[^a-z0-9]', '', (sitio or '').lower())
    if not s:
        return True
    host = _nombre_sitio((pestana or {}).get('url', '')).lower().replace(' ', '')
    titulo = re.sub(r'\s+', '', ((pestana or {}).get('titulo') or '').lower())
    return s in host or s in titulo or (s == 'youtube' and 'youtu' in host)


def _hwnd_de_pestana(titulo, segundos=1.5):
    """Ventana de Brave cuya pestaña activa tiene ese título (el título de la ventana es "<pestaña> - Brave")."""
    titulo = (titulo or '').strip()
    if not titulo:
        return None
    fin = time.time() + segundos
    while True:
        for h, t in _ventanas_de('brave.exe'):
            if t == titulo or t.startswith(titulo + ' - ') or (len(titulo) > 12 and titulo in t):
                return h
        if time.time() >= fin:
            return None
        time.sleep(0.2)


def _pantalla_completa_ext(pantalla, sitio, aviso):
    """28-10: pantalla completa DE VERDAD con la extensión de Claude (cualquier sitio: YouTube, Kick, Twitch...): elige
 la pestaña con video (el sitio nombrado, la que suena o la activa), mueve su ventana a la pantalla pedida
 (SetWindowPos) y la extensión estira el video a toda la ventana y pone Brave en pantalla completa
 (chrome.windows; sin teclas). Frase, o None si no hay extensión o video (sigue el camino de antes)."""
    ext = _ext()
    if ext is None or not ext.disponible():
        return None
    # 29-10 "estricto": con sitio (nombrado o recién abierto) la extensión solo mira pestañas de ese sitio; una
    # extensión sin recargar lo ignora, por eso abajo se revisa igual que la pestaña elegida sea de ese sitio
    r = ext.pedir('video_completa', {'que': 'preparar', 'sitio': sitio or '', 'estricto': bool(sitio)}, espera=10.0)
    if not r.get('ok'):
        if r.get('error') == 'accion_desconocida' and not _PC_EXT_AVISO['hecho']:
            _PC_EXT_AVISO['hecho'] = True              # extensión vieja: hay que recargarla en brave://extensions
            _PC_EXT_AVISO['texto'] = (' Para la pantalla completa de verdad, recarga la extensión de Claude en '
                                      'brave://extensions.')
        return None
    p = r.get('pestana') or {}
    if sitio and not _es_del_sitio(p, sitio):
        return None                                     # eligió otra (p. ej. Kick sonando): no ponerla en grande
    nombre = _nombre_sitio(p.get('url', ''))
    hwnd = _hwnd_de_pestana(p.get('titulo', ''))
    usada, movida = None, True
    if hwnd:
        actual = _pantalla_de(hwnd)
        if actual != pantalla and len(_monitores()) > 1:
            if r.get('ventana_estado') == 'fullscreen':   # salir del modo pantalla completa para poder moverla
                ext.pedir('video_completa', {'que': 'ventana', 'ventana': p.get('ventana'), 'estado': 'maximized'})
                time.sleep(0.6)
            usada = _colocar(hwnd, pantalla)
            movida = usada == pantalla
        else:
            usada = actual
    elif pantalla == 'secundaria':
        movida = False
    previo = _leer_estado().get('pantalla_completa_ext') or {}
    e = ext.pedir('video_completa', {'que': 'entrar', 'tab': p.get('id'), 'previo': previo.get('previo', '')
                                     if previo.get('ventana') == p.get('ventana') else ''}, espera=10.0)
    if e.get('error') == 'prohibido':
        return 'Eso no lo hago: esa página está prohibida por seguridad.'
    if not e.get('ok'):
        return None
    _guardar_estado(pantalla_completa_ext={'tab': p.get('id'), 'ventana': p.get('ventana'), 'previo': e.get('previo'),
                                           'pantalla': usada or pantalla, 'sitio': nombre, 't': time.time()})
    try:
        ext._registrar('pasa', 'normal', 'pantalla completa del video en %s' % nombre)
    except Exception:
        pass
    que = ('el video de %s' % nombre) if nombre else 'el video'
    if not movida:
        return 'Listo, %s en pantalla completa, pero no pude pasarlo a la otra pantalla.%s' % (que, aviso)
    if usada:
        donde = 'en la segunda pantalla' if usada == 'secundaria' else 'en la pantalla principal'
        return 'Listo, %s en pantalla completa %s.%s' % (que, donde, aviso)
    return 'Listo, %s en pantalla completa.%s' % (que, aviso)


def pantalla_completa(pantalla='principal', sitio=None):
    """Pone el video actual en pantalla completa. 28-10: primero con la extensión de Claude (pantalla completa de verdad
 de la pestaña con video, cualquier sitio). Sin extensión, como antes: pausa el original y lo abre desde el mismo
 segundo en una ventana de app de Brave maximizada en la pantalla pedida (si no se deja incrustar, la página
 normal del video)."""
    pantalla = 'secundaria' if pantalla == 'secundaria' else 'principal'
    aviso = ''
    if pantalla == 'secundaria' and len(_monitores()) < 2:
        pantalla, aviso = 'principal', ' Solo hay una pantalla activa, así que quedó en la principal.'
    previo = _leer_estado().get('pantalla_completa') or {}
    if _ventana_viva(previo.get('hwnd')):                           # ya está en grande: solo cambiar de pantalla
        usada = _colocar(previo['hwnd'], pantalla)
        _guardar_estado(pantalla_completa=dict(previo, pantalla=usada or pantalla))
        return 'Ya está en grande, en la pantalla %s.%s' % (usada or pantalla, aviso)
    if sitio is None and time.time() - _FRASE_PC['t'] < 20:
        sitio = _sitio_pedido(_FRASE_PC['n'])
    if not sitio:
        # 29-10: "abre YouTube y ponlo en pantalla completa" puso el Kick que sonaba: sin sitio nombrado, lo que Claude
        # acaba de abrir (<= 20 s; la orden compuesta lo renueva antes de cada trozo) manda sobre lo que suena
        sitio = recien_abierto() or sitio
    try:
        r = _pantalla_completa_ext(pantalla, sitio, aviso)
    except Exception:
        r = None
    if r:
        return r
    aviso += _PC_EXT_AVISO.pop('texto', '')
    try:
        lista = _run(_medios())
    except Exception:
        lista = []
    if sitio == 'youtube':                    # 29-10: YouTube pedido (o recién abierto): nunca el Kick que suena
        lista = [s for s in lista if s.get('youtube')]
    x = _mejor(lista, 'video')
    vid = _id_video(x)
    if not vid and sitio and sitio != 'youtube':                    # "pon el Kick en pantalla completa" sin extensión
        return 'No pude poner el video de %s en pantalla completa: para eso necesito la extensión de Claude en Brave.%s' % (
            sitio[:1].upper() + sitio[1:], aviso)
    if not vid:
        # sin video sonando (p. ej. la portada): "agranda YouTube" maximiza la ventana de la app en esa pantalla
        apps = ventanas_app_youtube() if youtube_en_app() else []
        h_yt = apps[0][0] if apps else (None if youtube_en_app() else _ventana_brave_yt())
        if h_yt:                        # (navegador: la ventana de Brave con YouTube; solo se maximiza, sin teclas)
            usada = _colocar(h_yt, pantalla)
            return 'Listo, agrandé la ventana de YouTube en la pantalla %s.%s' % (usada or pantalla, aviso)
        return 'No encuentro qué video poner en pantalla completa.'
    pos = 0
    if x:
        try:
            pos = int(_posicion(x['s'])[0])
        except Exception:
            pos = 0
    sonaba = bool(x and x['sonando'])
    original = {'aumid': x['aumid'], 'titulo': x['titulo']} if x else None
    if sonaba:
        _op('video', 'pausa', aumid=x['aumid'], titulo=x['titulo'])
    _pausar_youtube_music()
    modo, hwnd = 'embed', None
    try:
        hwnd = _abrir_app('http://127.0.0.1:%d/v/%s/%d' % (_servidor_video(), vid, pos))
    except Exception:
        hwnd = None
    if hwnd:
        _colocar(hwnd, pantalla)
    if not hwnd or not _espera_propio_sonando(10):
        _cerrar(hwnd)                                               # no se deja incrustar: la página normal
        modo = 'watch'
        hwnd = _abrir_app('https://www.youtube.com/watch?v=%s&t=%ds' % (vid, pos))
        if not hwnd:
            if sonaba:
                _op('video', 'play', aumid=original['aumid'], titulo=original['titulo'])
            return 'No pude abrir la ventana del video.'
        _colocar(hwnd, pantalla)
        time.sleep(1.0)
    usada = _colocar(hwnd, pantalla)                                # otra vez: Brave a veces la mueve al cargar
    _guardar_estado(pantalla_completa={'hwnd': int(hwnd), 'id': vid, 'modo': modo, 'pantalla': usada or pantalla,
                                       'original': original, 'reanudar': sonaba})
    donde = 'en la segunda pantalla' if (usada or pantalla) == 'secundaria' else 'en la pantalla principal'
    if modo == 'watch':
        return 'Este video no se deja poner solo, así que abrí su página en grande %s.%s' % (donde, aviso)
    return 'Listo, el video en grande %s.%s' % (donde, aviso)


def _salir_pantalla_completa_ext():
    """28-10: deja la pantalla completa que puso la extensión (video a su lugar y la ventana como estaba).
 True si había algo, False si no, None si no hay extensión."""
    ext = _ext()
    if ext is None or not ext.disponible():
        return None
    x = _leer_estado().get('pantalla_completa_ext') or {}
    r = ext.pedir('video_completa', {'que': 'salir', 'tab': x.get('tab'), 'previo': x.get('previo', '')}, espera=8.0)
    if r.get('ok') and not r.get('habia') and x.get('tab'):        # la pestaña ya no está: las ventanas en grande
        r = ext.pedir('video_completa', {'que': 'salir'}, espera=8.0)
    _guardar_estado(pantalla_completa_ext=None)
    if not r.get('ok'):
        return None
    return bool(r.get('habia'))


def salir_pantalla_completa():
    """Cierra la ventana de pantalla completa que abrió Claude y sigue el video original desde donde iba (28-10: o
 deja la pantalla completa que puso la extensión)."""
    e = _leer_estado().get('pantalla_completa') or {}
    hwnd = e.get('hwnd')
    if not _ventana_viva(hwnd):
        _guardar_estado(pantalla_completa=None)
        try:
            ext = _salir_pantalla_completa_ext()
        except Exception:
            ext = None
        if ext:
            return 'Listo, salí de la pantalla completa.'
        return 'No hay ningún video en pantalla completa.'
    info = None                                    # dónde iba y si sonaba (la sesión de la ventana propia)
    try:
        propio = [y for y in _run(_medios()) if y['propio']]
        if propio:
            p = max(propio, key=lambda y: y['sonando'])
            info = {'sonando': p['sonando'], 'pos': _posicion(p['s'])[0]}
    except Exception:
        pass
    _cerrar(hwnd)
    _guardar_estado(pantalla_completa=None)
    o = e.get('original')
    if not o:
        return 'Cerré la pantalla completa.'
    time.sleep(0.8)
    if info and info['pos'] > 1:
        _op('video', 'ir', float(info['pos']), aumid=o['aumid'], titulo=o['titulo'])
    if info is not None and not info['sonando']:
        return 'Cerré la pantalla completa; el video quedó en pausa.'
    r = _op('video', 'play', aumid=o['aumid'], titulo=o['titulo'])
    if r and r['ok']:
        return 'Cerré la pantalla completa y sigue el video donde iba.'
    return 'Cerré la pantalla completa; el video original quedó en pausa.'


def _ventana_brave_yt():
    """Ventana normal de Brave con YouTube: la que lo muestra en la pestaña activa (por el título) o, si no, la que
 tiene una pestaña de YouTube. None si no hay. No toca nada."""
    try:
        normales = _brave_normales()
    except Exception:
        normales = {}
    h = next((h for h, t in normales.items() if es_titulo_youtube(re.sub(r'\s+-\s+Brave$', '', t))), None)
    if h:
        return h
    return next((p['hwnd'] for p in pestanas_youtube() if p['hwnd'] in normales), None)


def youtube_abierto():
    """True si hay YouTube abierto: la ventana grande que abrió Claude, la app de YouTube o (navegador) una pestaña
 de YouTube en Brave. No toca nada."""
    try:
        if _ventana_viva((_leer_estado().get('pantalla_completa') or {}).get('hwnd')):
            return True
        if ventanas_app_youtube():
            return True
        return not youtube_en_app() and bool(_ventana_brave_yt())
    except Exception:
        return False


def cerrar_app_youtube():
    """"Cierra YouTube": WM_CLOSE solo a ventanas verificadas (la app de YouTube por su identificador de app, y la
 ventana grande que abrió Claude). Con "youtube_en": "navegador" también cierra las pestañas de YouTube de Brave
 (botón "Cerrar" de cada pestaña por UI Automation; nunca YouTube Music). Nunca teclas ni clics."""
    hechas = 0
    pestanas_cerradas = 0
    e = _leer_estado().get('pantalla_completa') or {}
    if _ventana_viva(e.get('hwnd')):
        _cerrar(e['hwnd'])
        hechas += 1
    _guardar_estado(pantalla_completa=None)
    for i, (h, _) in enumerate(ventanas_app_youtube()):
        if i == 0:
            try:
                _anotar_pantalla_yt(_pantalla_de(h))                # "ultima": la próxima vez abre aquí
            except Exception:
                pass
        ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)          # WM_CLOSE a la ventana de la app
        hechas += 1
    if not youtube_en_app():            # navegador (24-10): las pestañas de YouTube (UI Automation, botón "Cerrar")
        tabs = pestanas_youtube()
        if tabs:
            pestanas_cerradas = cerrar_pestanas(tabs)
            hechas += pestanas_cerradas
            if not hechas:
                return 'No pude cerrar la pestaña de YouTube.'
    if hechas:
        olvidar_yt()
        return 'Listo, cerré YouTube.' + (RECUPERAR if pestanas_cerradas else '')
    return 'No veo YouTube abierto.'


# --- frases del video
_NUM_VIDEO = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
        'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'quince': 15, 'veinte': 20, 'veinticinco': 25, 'treinta': 30,
        'cuarenta y cinco': 45, 'cuarenta': 40, 'cincuenta': 50, 'sesenta': 60, 'noventa': 90, 'cien': 100}
_NUM_RE = '|'.join(sorted(_NUM_VIDEO, key=len, reverse=True))
_CANTIDAD = re.compile(r'\b(\d{1,4}|medio|' + _NUM_RE + r')\s*(segundos?|seg|minutos?|min)\b(\s*y medio)?')
_PALABRA_VIDEO = re.compile(r'\b(video|videos|youtube|videito)\b')
_FULL = r'full ?scre+\w*|ful ?scr[ei]+\w*|ful ?escr[ei]+\w*'     # 28-10: "full screen" (Whisper: "full screm")
_SECUNDARIA = re.compile(r'\b(segunda|secundaria|otra|chica|pequena|dos|2|2da|2a|derecha)\s+(pantalla|monitor)\b|'
                         r'\b(pantalla|monitor)\s+(secundari[oa]|dos|2|chica|pequena|de al lado|derecha)\b')
_ATRAS = re.compile(r'\b(retrocede\w*|atrasa\w*|devuelve\w*|regresa\w*|rebobina\w*|vuelve|volver|para atras|'
                    r'hacia atras|echalo atras|echa atras)\b')
_MOVER = re.compile(r'\b(adelanta\w*|avanza\w*|salta\w*|corre\w*|retrocede\w*|atrasa\w*|devuelve\w*|regresa\w*|'
                    r'rebobina\w*|vuelve|mueve\w*|para atras|para adelante|hacia atras|hacia adelante|echalo atras|'
                    r'echa atras)\b')


def _segundos_dichos(n):
    m = _CANTIDAD.search(n or '')
    if not m:
        return None
    c, unidad = m.group(1), m.group(2)
    v = 0.5 if c == 'medio' else int(c) if c.isdigit() else _NUM_VIDEO[c]
    if unidad.startswith('min'):
        return float(v * 60 + (30 if m.group(3) else 0))
    return float(v)


_NO_ES_PAGINA = re.compile(r'\b(volumen|musica|cancion|brillo|sonido|voz|celular|telefono|bip|tarjeta|saldo|'
                           r'archivo|descarga\w*|windows|programa|app|aplicacion|juego|ventana|persiana|cortina)\b')
_ABAJO = r'(?:para abajo|pa abajo|hacia abajo|mas abajo|abajo|hasta abajo)'
_ARRIBA = r'(?:para arriba|pa arriba|hacia arriba|mas arriba|arriba|hasta arriba)'
_DESLIZA = r'(?:desliza\w*|scroll\w*|scrolea\w*|scrollea\w*|muevete|mueve la pagina|baja\w*|sube\w*|ve|anda|tira)'


def _pagina_dicha(n):
    """Recargar o bajar/subir en la página de YouTube -> ('recargar' | 'bajar_pagina' | 'subir_pagina', veces, True)
 o None. "Baja el volumen", "sube la música" o "baja" a secas no son de la página."""
    if _NO_ES_PAGINA.search(n):
        return None
    if re.search(r'\b(recarga\w*|refresca\w*|f5)\b|\bactualiza\w* (la |el |esta )?(pagina|pestana|youtube|video)\b', n):
        return ('recargar', 1, True)
    veces = 4 if re.search(r'\bhasta (abajo|arriba)\b|\b(mucho|harto|bastante|full)\b', n) else 1
    abajo = re.search(r'\b%s\b.*\b%s\b|^%s$|\b(baja\w*|desliza\w*) (en |por )?(la|esta) pagina\b|'
                      r'^(desliza\w*|scroll\w*|scrolea\w*|scrollea\w*)( un poco| mas)?$' % (_DESLIZA, _ABAJO, _ABAJO), n)
    arriba = re.search(r'\b%s\b.*\b%s\b|^%s$|\b(sube\w*) (en |por )?(la|esta) pagina\b' % (_DESLIZA, _ARRIBA, _ARRIBA), n)
    if abajo and not arriba:
        return ('bajar_pagina', veces, True)
    if arriba and not abajo:
        return ('subir_pagina', veces, True)
    return None


# --- ir a un momento del video (30-10): "ve al minuto 1 hora 20", "ponlo en la hora 1 con 20", "adelántalo al minuto
# 20", "pon el kick en el minuto 20", "déjalo en 1:20:30" / "en el 20:30" (normalizado: "1 20 30"), "a la hora y
# media", "minuto 20" a secas (dijo_video=False: claudia.py lo acepta solo si se está hablando de un video)
_FRASE_IR = {'sitio': '', 't': 0.0}     # sitio nombrado en la última orden de "ir" ("pon el kick en el minuto 20")
_N_IR = r'(\d{1,3}|' + _NUM_RE + r')'
_VERBO_IR = (r'(?:ve|vamos|anda|pon\w*|lleva\w*|salta\w*|deja\w*|adelanta\w*|avanza\w*|mueve\w*|retrocede\w*|'
             r'devuelve\w*|regresa\w*|dale|cambia\w*|manda\w*|corre\w*|vuelve)')
# 11-11: "video" escrito con faltas (celular / Whisper): "pon el minuto 3 del vido" ponía la canción "2 Minutos"
_VIDEO_FALTAS = r'(?:video|vido|vidio|vidoe|viedo|videio|bideo|bidio|bido)'
_NO_ES_IR = re.compile(r'\b(alarma|temporizador|timer|volumen|recuerd\w*|avis\w*|reunion\w*|pomodoro|despiert\w*|'
                       r'luces?|brillo|agenda|calendario|clase|pantalla|monitor)\b')


def _n_ir(x):
    if x in (None, ''):
        return 0
    return int(x) if x.isdigit() else _NUM_VIDEO.get(x, 0)


def _tiempo_en(t, estricto=False):
    """Segundos de un momento dicho ("minuto 20 con 30", "hora 1 con 20", "1 20 30", "hora y media") o None.
 estricto (tras "en" / "a" a secas): "20 minutos" no vale (sería una duración), solo con "minuto"/"hora" delante
 o en forma de reloj."""
    t = re.sub(r'\s+(?:del|de este|de ese|en el|al|a este|a ese) (?:' + _VIDEO_FALTAS + r'|vod|directo|stream|kick|'
               r'youtube)$|\s+(?:por favor|porfa|po)$', '', (t or '').strip()).strip()
    N = _N_IR
    m = re.fullmatch(r'(\d{1,2}) (\d{2}) (\d{2})', t)
    if m and int(m.group(2)) < 60 and int(m.group(3)) < 60:
        return float(int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)))
    m = re.fullmatch(r'(?:el )?(\d{1,3}) (\d{2})', t)
    if m and int(m.group(2)) < 60:
        return float(int(m.group(1)) * 60 + int(m.group(2)))
    m = re.fullmatch(r'(?:la )?(?:una )?hora y (media|cuarto)', t)
    if m:
        return 3600.0 + (1800 if m.group(1) == 'media' else 900)
    m = re.fullmatch(r'(?:el )?minuto ' + N + r' horas? ' + N + r'(?: minutos?)?', t)   # "minuto 1 hora 20" = 1:20:00
    if m:
        return float(_n_ir(m.group(1)) * 3600 + _n_ir(m.group(2)) * 60)
    m = re.fullmatch(r'(?:(?:el )?minuto )?(?:la )?hora ' + N + r'(?: (?:con|y) ' + N + r')?(?: minutos?)?'
                     r'(?: (?:con|y) ' + N + r'(?: segundos?)?)?', t)
    if m:
        return float(_n_ir(m.group(1)) * 3600 + _n_ir(m.group(2)) * 60 + _n_ir(m.group(3)))
    m = re.fullmatch(N + r' horas?(?: (?:y |con )?(media|cuarto|' + N[1:-1] + r')(?: minutos?)?)?'
                     r'(?: (?:y |con )?' + N + r' segundos?)?', t)
    if m:
        extra = 1800 if m.group(2) == 'media' else 900 if m.group(2) == 'cuarto' else _n_ir(m.group(2)) * 60
        return float(_n_ir(m.group(1)) * 3600 + extra + _n_ir(m.group(3)))
    m = re.fullmatch(r'(?:el )?minuto ' + N + r'(?:(?: con| y)? (\d{1,2}|' + _NUM_RE + r')(?: segundos?)?| y medio)?', t)
    if m:
        return float(_n_ir(m.group(1)) * 60 + (30 if t.endswith('y medio') else _n_ir(m.group(2))))
    m = re.fullmatch(r'(?:el )?segundo ' + N, t)
    if m:
        return float(_n_ir(m.group(1)))
    if estricto:
        return None
    m = re.fullmatch(N + r' minutos?(?: (?:con|y) (\d{1,2}|' + _NUM_RE + r')(?: segundos?)?| y medio)?', t)
    if m:
        return float(_n_ir(m.group(1)) * 60 + (30 if t.endswith('y medio') else _n_ir(m.group(2))))
    m = re.fullmatch(N + r' segundos?', t)
    if m:
        return float(_n_ir(m.group(1)))
    return None


def _ir_dicho(n):
    """('ir', segundos, dijo_video) o None. Anota el sitio nombrado ("el kick") en _FRASE_IR."""
    if not n or _NO_ES_IR.search(n):
        return None
    m = re.match(r'^(?:y |ahora |oye )?' + _VERBO_IR + r'\s+(?:(?:el|la|ese|este)\s+)?'
                 r'(?:(?:' + _VIDEO_FALTAS + r'|vod|directo|stream|kick|kik|twitch|youtube)\s+)?'
                 r'(?:de\s+(?:kick|kik|twitch|youtube)\s+)?'
                 r'(al|a la|a las|en el|en la|hasta el|hasta la|hasta|en|a)\s+(.+)$', n)
    if m:
        s = _tiempo_en(m.group(2), estricto=m.group(1) in ('en', 'a'))
        if s is not None:
            _FRASE_IR.update(sitio=_sitio_pedido(n), t=time.time())
            return ('ir', s, True)
    # 11-11: "pon el minuto 3 del video" / "ponle el minuto 3 al vido" (sin "en"/"al" antes del minuto). Si no nombra
    # el video, dijo_video=False: claudia.py lo acepta solo si se está hablando de un video (si no, sigue como antes)
    m = re.match(r'^(?:y |ahora |oye )?' + _VERBO_IR + r'\s+(el|la)\s+((?:minuto|hora|segundo)\b.*)$', n)
    if m:
        s = _tiempo_en(m.group(1) + ' ' + m.group(2))
        if s is not None:
            dijo = bool(re.search(r'\b(?:' + _VIDEO_FALTAS + r'|vod|directo|stream|kick|kik|twitch|youtube)$', n))
            _FRASE_IR.update(sitio=_sitio_pedido(n) if dijo else '', t=time.time())
            return ('ir', s, dijo)
    m = re.match(r'^(?:y |ahora )?(?:en el |en la |al |a la |el |la )?((?:minuto|hora|segundo)\b.*)$', n)
    if m and m.group(1).strip() != 'hora':
        s = _tiempo_en(m.group(1))
        if s is not None:
            _FRASE_IR.update(sitio='', t=time.time())
            return ('ir', s, False)
    return None


def interpretar_video(n):
    """Frase normalizada -> (orden, argumento, dijo_video) o None.
 Órdenes: pausa, play, mover (+/- segundos), ir (segundo), reiniciar, siguiente, pantalla_completa
 ('principal'|'secundaria') y salir_pantalla_completa. dijo_video=False: "pausa", "play" o "adelanta 10 segundos"
 sin decir qué (quien llama decide si es el video o la música)."""
    if not n or 'youtube music' in n or re.search(r'\b(cuidados?|musica|cancion|canciones|tema)\b', n):
        return None
    video = bool(_PALABRA_VIDEO.search(n))
    pagina = _pagina_dicha(n)
    if pagina:
        return pagina
    if re.search(r'^(?:y )?(?:que|cual) (?:video )?(?:estoy viendo|es este video|video es (?:este|ese)|video esta sonando|'
                 r'video suena|video tengo (?:puesto|abierto))(?: en youtube)?$|^como se llama (?:este|el|ese) video$|'
                 r'^que video es$|^que estoy viendo en youtube$', n):
        return ('que_video', None, True)
    if re.match(r'^(?:pon |pasa |pasa al |vuelve al |ve al |anda al |dale al )?(?:el )?video anterior$|'
                r'^(?:vuelve|volver|regresa) al (?:video )?anterior(?: video)?$', n):
        return ('anterior', None, True)
    if not video and re.match(r'^(?:y )?(?:pon |pasa |pasa a |pasa al |salta a |salta al )?(?:la |el |al )?'
                              r'(siguiente|anterior|proximo)(?: po| porfa| por favor)?$', n):
        return ('anterior' if 'anterior' in n.split() else 'siguiente', None, False)
    if re.search(r'\b(sal|salir|salte|salgamos|quita\w*|cierra\w*|cerrar|saca\w*|deja de|achica\w*|vuelve)\b.*'
                 r'\b(pantalla completa|en grande|grande|' + _FULL + r')\b|^(ya )?no (mas )?(en )?(grande|pantalla completa)$|'
                 r'\bachica(lo)? el video\b', n):
        return ('salir_pantalla_completa', None, True)
    if re.search(r'\b(pantalla completa|en grande|mas grande|agrandalo|agrandar|agranda|maximiza\w*|' + _FULL + r')\b', n) \
            and not re.search(r'\b(captura|pantallazo|letra|volumen)\b', n):
        _FRASE_PC.update(n=n, t=time.time())       # "pon el kick en pantalla completa": el sitio sale de aquí
        return ('pantalla_completa', 'secundaria' if _SECUNDARIA.search(n) else 'principal', True)
    ir = _ir_dicho(n)                   # 30-10: "ve al minuto 1 hora 20", "déjalo en 1:20:30", "a la hora y media"
    if ir:
        return ir
    seg = _segundos_dichos(n)
    if _MOVER.search(n) and (seg is not None or video) and not re.search(r'\bsiguiente|proximo\b', n):
        return ('mover', -(seg or 10.0) if _ATRAS.search(n) else (seg or 10.0), video)
    if video and re.search(r'\b(reinicia\w*|de nuevo|desde el (principio|inicio|comienzo)|otra vez|desde cero|'
                           r'al (principio|inicio|comienzo))\b', n):
        return ('reiniciar', None, True)
    if re.match(r'^(?:pon |pasa |pasa al |salta al |dale al |ve al |anda al )?(?:el )?(?:siguiente|proximo) video$', n):
        return ('siguiente', None, True)
    if video and len(n.split()) <= 7:
        resto = re.sub(r'\b(al|el|este|ese|del) video\b', ' ', n)
        if re.search(r'\b(play|reanuda\w*|continua\w*|sigue|despausa\w*|quita\w* la pausa|sacale la pausa)\b', n) or \
                re.match(r'^(reproduce|dale)( de nuevo| otra vez)? (el|este|ese|al) video$', n):
            if not re.search(r'\b(de|sobre)\s+\w+', resto):          # "reproduce el video de gatos" es una búsqueda
                return ('play', None, True)
        if re.search(r'\b(pausa\w*|pon pausa|ponle pausa|dale pausa|deten\w*|para|paralo|parale|stop)\b', n):
            return ('pausa', None, True)
    if not video and len(n.split()) <= 4:
        if re.match(r'^(?:y )?(pon pausa|ponle pausa|dale pausa|pausa|pausar|pausate|pausalo|pausala|ponlo en pausa|en pausa)'
                    r'(?: po| porfa| por favor)?$', n):
            return ('pausa', None, False)
        if re.match(r'^(?:y )?(play|dale play|ponle play|pon play|hazle play|reanudar|reanuda|reanudalo|continua|'
                    r'sigue|seguir|que siga|despausa|despausalo|quita la pausa|sacale la pausa)(?: po| porfa| por favor)?$', n):
            return ('play', None, False)
    return None


def ejecutar_video(orden, arg=None):
    """Orden de video (de [ACCION: video | ...], pc_cli o la voz) -> frase a decir.
 orden: pausa | play | adelantar <s> | retroceder <s> | ir <s> | reiniciar | siguiente | anterior | que_video |
 recargar | bajar [veces] | subir [veces] | pantalla_completa [principal|secundaria] | salir_pantalla_completa
 (o una frase dicha). recargar/bajar/subir mandan F5 / Av Pág / Re Pág solo a Brave con YouTube."""
    texto = ' '.join(str(x) for x in (orden, arg) if x not in (None, '')).strip()
    partes = texto.split(None, 1)
    o = normalizar(partes[0] if partes else '').replace(' ', '_')
    a = partes[1].strip() if len(partes) > 1 else ''
    na = normalizar(a)
    if o in ('pausa', 'pausar', 'pause'):
        return video_pausar()
    if o in ('play', 'reanudar', 'seguir'):
        return video_play()
    if o in ('adelantar', 'avanzar', 'retroceder', 'atrasar', 'mover', 'ir'):
        try:
            s = float(a.replace(',', '.').rstrip('s').strip())
        except ValueError:
            s = _segundos_dichos(na)
        if o == 'ir':
            return video_ir(s or 0.0)
        if s is None:
            s = 10.0
        if o == 'mover':
            return mover_medio('video', s)
        return video_retroceder(s) if o in ('retroceder', 'atrasar') else video_adelantar(s)
    if o in ('reiniciar', 'principio'):
        return video_reiniciar()
    if o == 'siguiente':
        return video_siguiente()
    if o in ('anterior', 'previo'):
        return video_anterior()
    if o in ('que_video', 'que_suena', 'que_es', 'titulo'):
        return que_video() or NO_HAY_VIDEO
    # 24-10: recargar y bajar/subir van a pagina(): Brave por UI Automation (sin teclas); la app de YouTube al frente
    # sigue con teclas_pagina (la excepción verificada)
    if o in ('recargar', 'recarga', 'refrescar', 'actualizar'):
        return pagina('recargar')
    if o in ('bajar_pagina', 'bajar', 'abajo', 'subir_pagina', 'subir', 'arriba'):
        try:
            veces = int(float(a)) if a else 1
        except ValueError:
            veces = 4 if re.search(r'mucho|harto|bastante|hasta', na) else 1
        return pagina('bajar' if o in ('bajar_pagina', 'bajar', 'abajo') else 'subir', veces)
    if o in ('pantalla_completa', 'grande', 'completa'):
        return pantalla_completa('secundaria' if re.search(r'secundari|segunda|otra|chica|\bdos\b|\b2\b', na) or (
            pantalla_youtube_preferida() == 'secundaria' and not re.search(r'principal|primera', na)) else 'principal',
            _sitio_pedido(na) or None)
    if o in ('salir_pantalla_completa', 'salir', 'cerrar_pantalla_completa'):
        return salir_pantalla_completa()
    r = interpretar_video(normalizar(texto))
    if r:
        orden2, arg2, _ = r
        return ejecutar_video(orden2, arg2)
    return 'No entendí qué hacer con el video.'


# ----------------------------------------------------------------- pestañas de Brave (UI Automation, sin teclas ni clics)
# Lee las pestañas (TabItem) de cada ventana de Brave y cierra una invocando el botón "Cerrar" de ESA pestaña
# (si la pestaña no está activa, primero se selecciona con SelectionItemPattern y luego se vuelve a la que estaba).
_TAB_MEMORIA = re.compile(r'^Uso de memoria de (.*): [\d.,]+\s*[KMG]B$')
_TAB_SUFIJOS = re.compile(r'\s+-\s+(?:Audio en reproducción|Reproduciendo audio|Silenciada|Sonido silenciado|'
                          r'Pestaña silenciada|Playing audio|Muted)$', re.I)
# nunca se cierran salvo que las nombre: la música, el mensaje, el calendario y el trabajo (la empresa: DT.EMPRESA_CLAVE)
PESTANAS_PROTEGIDAS = (('youtube music', ('youtube music', 'music')), ('gmail', ('gmail', 'correo')),
                       ('correo', ('correo', 'gmail')), ('recibidos', ('correo', 'gmail', 'recibidos')),
                       ('calendar', ('calendar', 'calendario', 'agenda')), ('calendario', ('calendario', 'agenda')),
                       ('slack', ('slack',))) + (((DT.EMPRESA_CLAVE, (DT.EMPRESA_CLAVE,)),) if DT.EMPRESA_CLAVE else ())
RECUPERAR = ' Si fue un error, dime: abre de nuevo la pestaña que cerré.'


def _uia():
    import comtypes.client
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0)           # multihilo (como todo Claudia: evita caídas de COM)
    except Exception:
        pass
    comtypes.client.GetModule('UIAutomationCore.dll')
    from comtypes.gen import UIAutomationClient as UIA
    return comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation), UIA


def _titulo_pestana(nombre):
    m = _TAB_MEMORIA.match(nombre or '')
    t = m.group(1) if m else (nombre or '')
    return _TAB_SUFIJOS.sub('', t).strip()


def _vista_completa(auto):
    """Pedido de búsqueda sobre el árbol COMPLETO de UI Automation. Con Brave en pantalla completa (un video en
 grande) la barra de pestañas está oculta y sus pestañas no salen en la vista normal (24-10: listar decía "no veo
 pestañas" con 6 abiertas); en el árbol completo sí."""
    cr = auto.CreateCacheRequest()
    cr.TreeFilter = auto.RawViewCondition
    return cr


def _buscar_todos(auto, UIA, raiz, cond, alcance=None):
    arr = raiz.FindAllBuildCache(UIA.TreeScope_Descendants if alcance is None else alcance, cond, _vista_completa(auto))
    return [arr.GetElement(i) for i in range(arr.Length)]


def _tabs_de(auto, UIA, hwnd):
    raiz = auto.ElementFromHandle(hwnd)
    cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_TabItemControlTypeId)
    arr = raiz.FindAllBuildCache(UIA.TreeScope_Descendants, cond, _vista_completa(auto))
    # solo las pestañas del navegador (clase BraveTab / Tab), no las "pestañas" de las páginas (chips de YouTube)
    return [e for e in (arr.GetElement(i) for i in range(arr.Length)) if e.CurrentClassName in ('BraveTab', 'Tab')]


def _seleccionada(UIA, e):
    try:
        p = e.GetCurrentPattern(UIA.UIA_SelectionItemPatternId)
        return bool(p.QueryInterface(UIA.IUIAutomationSelectionItemPattern).CurrentIsSelected)
    except Exception:
        return False


def pestanas():
    """[{hwnd, i, titulo, activa, frente}] de todas las ventanas normales de Brave (frente = ventana de Brave más
 arriba). Las apps (YouTube Music, pantalla completa) no tienen pestañas y no salen."""
    auto, UIA = _uia()
    res = []
    for k, (h, _) in enumerate(_ventanas_de('brave.exe')):
        if BRAVE_SOLO_VENTANAS is not None and h not in BRAVE_SOLO_VENTANAS:
            continue                                # pruebas: solo la ventana de un perfil aparte
        try:
            tabs = _tabs_de(auto, UIA, h)
        except Exception:
            continue
        for i, e in enumerate(tabs):
            res.append({'hwnd': h, 'i': i, 'titulo': _titulo_pestana(e.CurrentName),
                        'activa': _seleccionada(UIA, e), 'frente': False})
    if res:
        primera = res[0]['hwnd']                    # EnumWindows va de arriba hacia abajo
        for p in res:
            p['frente'] = p['hwnd'] == primera
    return res


def _corto(t, n=45):
    t = re.sub(r'\s+-\s+(YouTube|Brave)$', '', t or '').strip()
    return t if len(t) <= n else t[:n].rsplit(' ', 1)[0] + '...'


def listar_pestanas():
    try:
        ps = pestanas()
    except Exception:
        return 'No pude leer las pestañas de Brave.'
    if not ps:
        return 'No veo pestañas abiertas en Brave.'
    nombres = [_hablable(_corto(p['titulo'], 40)) for p in ps]
    ventanas_ = len({p['hwnd'] for p in ps})
    en = ' en %d ventanas' % ventanas_ if ventanas_ > 1 else ''
    if len(ps) == 1:
        return 'Tienes una sola pestaña: %s.' % nombres[0]
    if len(ps) <= 6:                                 # 24-10: cortas; si son muchas, cuántas y las primeras
        texto = 'Tienes %d pestañas%s: %s.' % (len(ps), en, '; '.join(nombres))
    else:
        texto = 'Tienes %d pestañas%s. Las primeras: %s.' % (len(ps), en, '; '.join(nombres[:5]))
    activa = next((p for p in ps if p['frente'] and p['activa']), None)
    if activa:
        texto += ' Estás en la %d, %s.' % (activa['i'] + 1, _hablable(_corto(activa['titulo'], 40)))
    return texto


def _protegida(titulo, consulta):
    """True si la pestaña es de música, mensaje, calendario o trabajo y la consulta no la nombra."""
    t, q = normalizar(titulo), normalizar(consulta)
    for clave, nombres in PESTANAS_PROTEGIDAS:
        if clave in t and not any(re.search(r'\b%s\b' % re.escape(x), q) for x in nombres):
            return True
    return False


def buscar_pestanas(consulta):
    """Pestañas cuyo título calza con lo dicho (sin tildes; palabras contenidas o parecido con difflib)."""
    q = normalizar(consulta)
    q = re.sub(r'^(?:la |las |el |los |de |del |que dice |con |donde esta )+', '', q).strip()
    if not q:
        return []
    palabras = [w for w in q.split() if w not in ('de', 'la', 'el', 'los', 'las', 'en', 'del', 'y', 'pagina')]
    alias = {'gmail': ('gmail', 'correo de', 'recibidos'), 'correo': ('gmail', 'correo de', 'recibidos'),
             'calendario': ('calendar', 'calendario'), 'calendar': ('calendar', 'calendario')}.get(q)
    res = []
    for p in pestanas():
        t = normalizar(p['titulo'])
        tw = t.split()
        if alias:
            if any(x in t for x in alias):
                res.append(p)
            continue

        def esta(w):
            return w in tw or (len(w) > 3 and (w in t or any(
                difflib.SequenceMatcher(None, w, x).ratio() >= 0.8 for x in tw)))
        calza = bool(palabras) and all(esta(w) for w in palabras)
        if not calza and len(q) > 4:
            calza = difflib.SequenceMatcher(None, q, t).ratio() >= 0.75 or any(
                difflib.SequenceMatcher(None, q, ' '.join(tw[k:k + len(q.split())])).ratio() >= 0.85
                for k in range(len(tw)))
        if calza and not _protegida(p['titulo'], consulta):
            res.append(p)
    return res


def _boton_cerrar(auto, UIA, e):
    hijos = _buscar_todos(auto, UIA, e, auto.CreatePropertyCondition(
        UIA.UIA_ControlTypePropertyId, UIA.UIA_ButtonControlTypeId), UIA.TreeScope_Children)
    for b in hijos:
        if (b.CurrentName or '').strip().lower() in ('cerrar', 'close', 'cerrar pestaña', 'close tab'):
            return b
    return None


def _cerrar_una(auto, UIA, p):
    """Cierra la pestaña p (dict de pestanas()) si sigue ahí con el mismo título. True si se cerró."""
    tabs = _tabs_de(auto, UIA, p['hwnd'])
    e = tabs[p['i']] if p['i'] < len(tabs) and _titulo_pestana(tabs[p['i']].CurrentName) == p['titulo'] else \
        next((x for x in tabs if _titulo_pestana(x.CurrentName) == p['titulo']), None)
    if e is None:
        return False
    antes = len(tabs)
    activa_antes = next((x for x in tabs if _seleccionada(UIA, x)), None)
    nombre_activa = _titulo_pestana(activa_antes.CurrentName) if activa_antes is not None else None
    b = _boton_cerrar(auto, UIA, e)
    if b is None:                                   # pestaña de fondo: el botón aparece al seleccionarla
        try:
            sel = e.GetCurrentPattern(UIA.UIA_SelectionItemPatternId)
            sel.QueryInterface(UIA.IUIAutomationSelectionItemPattern).Select()
        except Exception:
            return False
        for _ in range(10):
            time.sleep(0.1)
            b = _boton_cerrar(auto, UIA, e)
            if b is not None:
                break
    if b is None:
        return False
    try:
        inv = b.GetCurrentPattern(UIA.UIA_InvokePatternId)
        inv.QueryInterface(UIA.IUIAutomationInvokePattern).Invoke()
    except Exception:
        return False
    for _ in range(20):
        time.sleep(0.1)
        try:
            ahora = _tabs_de(auto, UIA, p['hwnd'])
        except Exception:
            return True                             # era la última pestaña: la ventana se cerró
        if len(ahora) < antes:
            if nombre_activa and nombre_activa != p['titulo']:     # volver a la pestaña que estaba mirando
                for x in ahora:
                    if _titulo_pestana(x.CurrentName) == nombre_activa:
                        try:
                            s_ = x.GetCurrentPattern(UIA.UIA_SelectionItemPatternId)
                            s_.QueryInterface(UIA.IUIAutomationSelectionItemPattern).Select()
                        except Exception:
                            pass
                        break
            return True
    return False


def cerrar_pestanas(lista):
    """Cierra esas pestañas (de la última a la primera, así no se corren los índices). Devuelve cuántas cerró."""
    auto, UIA = _uia()
    hechas = 0
    for p in sorted(lista, key=lambda p: (p['hwnd'], -p['i'])):
        try:
            hechas += bool(_cerrar_una(auto, UIA, p))
        except Exception:
            pass
    return hechas


def _texto_cerradas(lista, hechas):
    if not hechas:
        return 'No pude cerrar %s.' % ('esa pestaña' if len(lista) == 1 else 'esas pestañas')
    if len(lista) == 1:
        return 'Cerré la pestaña %s.%s' % (_hablable(_corto(lista[0]['titulo'])), RECUPERAR)
    falta = ' (no pude con %d)' % (len(lista) - hechas) if hechas < len(lista) else ''
    return 'Cerré %d pestañas%s.%s' % (hechas, falta, RECUPERAR.replace('.', ' (vuelven de a una).'))


def pedir_cerrar_pestana(consulta, todas=False):
    """Primer paso de "cierra la pestaña de X". Devuelve dict:
 {'texto'} si ya está hecho o no hay nada; {'texto', 'elegir': [pestañas]} si calzan varias y no dijo "todas";
 {'texto', 'confirmar': [pestañas]} si va a cerrar más de 3 o una protegida (la actual)."""
    q = normalizar(consulta)
    actual = re.match(r'^(?:esta|esa|la)?\s*(?:pestana)?\s*(?:actual|abierta|esta|esa|de ahora|que estoy viendo)?$', q)
    if not q or actual or q in ('esta', 'esa', 'actual', 'esta pestana', 'la actual'):
        try:
            p = next((x for x in pestanas() if x['frente'] and x['activa']), None)
        except Exception:
            p = None
        if p is None:
            return {'texto': 'No encuentro la pestaña activa de Brave.'}
        if _protegida(p['titulo'], ''):
            return {'texto': 'La pestaña actual es %s. ¿La cierro igual?' % _hablable(_corto(p['titulo'])),
                    'confirmar': [p]}
        return {'texto': _texto_cerradas([p], cerrar_pestanas([p]))}
    try:
        lista = buscar_pestanas(consulta)
    except Exception:
        return {'texto': 'No pude leer las pestañas de Brave.'}
    if not lista:
        return {'texto': 'No encontré ninguna pestaña de %s.' % consulta}
    if len(lista) > 1 and not todas:
        nombres = ['la %s, %s' % (_ORD_HABLADO[k] if k < len(_ORD_HABLADO) else str(k + 1),
                                  _hablable(_corto(p['titulo'], 40))) for k, p in enumerate(lista[:5])]
        return {'texto': 'Hay %d pestañas de %s: %s. ¿Cuál cierro? Dime la primera, la segunda, todas o ninguna.'
                % (len(lista), consulta, '; '.join(nombres)), 'elegir': lista}
    if len(lista) > 1:                               # 24-10 (niveles de Brave): cerrar varias = 1 "sí"
        return {'texto': '¿Cierro las %d pestañas de %s?' % (len(lista), consulta), 'confirmar': lista}
    return {'texto': _texto_cerradas(lista, cerrar_pestanas(lista))}


_ORD_HABLADO = ('primera', 'segunda', 'tercera', 'cuarta', 'quinta', 'sexta')


def responder_pestanas(pendiente, respuesta):
    """Respuesta a "¿Cuál cierro?" o "¿Cierro las N?". Devuelve (texto, nuevo pendiente o None), o None si la frase
 no era una respuesta."""
    tipo, lista = pendiente
    n = normalizar(respuesta)
    if tipo in ('ir', 'ir_elegir', 'ventana'):      # control de Brave (24-10): "¿La de X?", "¿Cuál?", "¿Cierro Brave?"
        return _responder_control(tipo, lista, n)
    if tipo in ('mover', 'mover_elegir'):           # 16-11: "¿Muevo la de X?", "¿Cuál muevo?"
        return _responder_mover(tipo, lista, n)
    if si_no.no(n, r'no|ninguna|nada|mejor no|cancela|deja|dejalas|ninguna de las dos'):
        return 'Ok, no cierro ninguna.', None
    if tipo == 'confirmar':
        if si_no.si(n, r'si|sip|dale|hazlo|confirmo|seguro|claro|cierralas|cierrala|todas',
                    corto=r'ya|ok|okey|bueno'):
            return _texto_cerradas(lista, cerrar_pestanas(lista)), None
        return None
    if re.search(r'\b(todas|todas esas|las dos|ambas|las tres)\b', n):
        if len(lista) > 3:
            return '¿Cierro las %d?' % len(lista), ('confirmar', lista)
        return _texto_cerradas(lista, cerrar_pestanas(lista)), None
    elegidas = []
    for k, o in enumerate(('primer', 'segund', 'tercer', 'cuart', 'quint', 'sext')):
        if re.search(r'\b%s[oa]?\b' % o, n) and k < len(lista):
            elegidas.append(lista[k])
    if re.search(r'\bultima\b', n):
        elegidas.append(lista[-1])
    m = re.search(r'\b(?:la|el) (?:de |del |que dice )?(.+)$', n)
    if not elegidas and m:
        q = m.group(1)
        elegidas = [p for p in lista if q in normalizar(p['titulo'])]
    if not elegidas:
        return None
    return _texto_cerradas(elegidas, cerrar_pestanas(elegidas)), None


def interpretar_pestanas(n):
    """Frase normalizada -> ('listar', None) | ('cerrar', (consulta, todas)) | None."""
    if not re.search(r'\b(pestanas?|tabs?)\b', n):
        return None
    if re.search(r'\b(que|cuales|cuantas|lista\w*|dime|nombra\w*|lee\w*)\b.*\bpestanas\b|\bpestanas (tengo )?abiertas\b',
                 n) and not re.search(r'\b(cierra\w*|cerrar|cerra|quita\w*|elimina\w*)\b', n):
        return ('listar', None)
    m = re.match(r'^(?:y |ahora |tambien )?(?:cierra(?:me|la|las)?|cerrar|cerra|quita(?:me|la|las)?|elimina(?:la|las)?|'
                 r'saca(?:me|la|las)?)\s+(.*)$', n)
    if not m:
        return None
    resto = m.group(1)
    todas = bool(re.search(r'\b(todas|todos)\b', resto))
    resto = re.sub(r'\b(todas|todos)\b', ' ', resto)
    resto = re.sub(r'\b(las?|esas?|estas?|mis|el|los)\b', ' ', resto)
    resto = re.sub(r'\b(pestanas?|tabs?)\b', ' ', resto, count=1)
    resto = re.sub(r'\ben brave\b|\bde brave\b|\bdel navegador\b', ' ', resto)
    resto = re.sub(r'^\s*(?:de|del|que dice|con|donde esta|que tienen?)\s+', '', resto.strip()).strip()
    return ('cerrar', (re.sub(r'\s+', ' ', resto), todas))


# ----------------------------------------------------------------- control de Brave por voz (24-10, sin Claude)
# Todo con UI Automation (se INVOCAN los controles de la ventana, como lo haría un lector de pantalla) y mensajes de
# ventana. NUNCA teclas ni clics del mouse.
# - pestañas: ir a una por nombre (parecido difuso con rapidfuzz; si duda pregunta "¿La de X?"), por número, la
# siguiente o la anterior (SelectionItemPattern.Select). Reabrir la última cerrada: menú de Brave > Historial >
# Pestañas recientes (ExpandCollapse + Invoke de esos menús; el menú se ve un instante).
# - ventana: cerrar con WM_CLOSE (lo mismo que la X; nunca se mata el proceso; siempre pregunta antes), minimizar,
# maximizar, restaurar (ShowWindow).
# - página: atrás / adelante / volver a cargar (botones de la barra de Brave, InvokePattern); bajar / subir
# (ScrollPattern del documento). Escribir una dirección en la barra NO navega sin apretar Enter (probado 24-10:
# ValuePattern.SetValue deja el texto y no pasa nada), así que "abre X aquí" abre X en una pestaña nueva y cierra
# la de antes (se recupera con "abre de nuevo la pestaña que cerré").
_ORDINALES = {'primera': 1, 'primer': 1, 'segunda': 2, 'tercera': 3, 'tercer': 3, 'cuarta': 4, 'quinta': 5,
              'sexta': 6, 'septima': 7, 'setima': 7, 'octava': 8, 'novena': 9, 'decima': 10, 'uno': 1, 'una': 1,
              'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8, 'nueve': 9, 'diez': 10}
_NUMERO_PESTANA = r'(\d{1,2}|primera|primer|segunda|tercera|tercer|cuarta|quinta|sexta|septima|setima|octava|novena|' \
                  r'decima|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|ultima)'
_NAV_BRAVE = r'(?:brave|el navegador|navegador|internet)'
_EN_BRAVE = r'(?:\s+(?:en|de|del)\s+' + _NAV_BRAVE + r')?'
_NOMBRES_BOTON = {'atras': ('BackForwardButton', ('volver', 'atras', 'back', 'retroceder')),
                  'adelante': ('BackForwardButton', ('adelante', 'avanzar', 'forward')),
                  'recargar': ('ReloadButton', ('volver a cargar', 'recargar', 'reload', 'actualizar'))}


def _brave_tocables():
    """[hwnd] de las ventanas normales de Brave (sin las apps ni las ventanas de video de Claude), de arriba abajo."""
    lista = _brave_principales()
    if BRAVE_SOLO_VENTANAS is not None:
        lista = [h for h in lista if h in BRAVE_SOLO_VENTANAS]
    return lista


def _brave_objetivo(lista=None):
    """La ventana de Brave a la que va la orden: la activa si es Brave; si no, la última usada."""
    lista = _brave_tocables() if lista is None else lista
    fg = _primer_plano()
    return fg if fg in lista else _ultima_brave(lista)


def _elemento_pestana(auto, UIA, p):
    tabs = _tabs_de(auto, UIA, p['hwnd'])
    if p['i'] < len(tabs) and _titulo_pestana(tabs[p['i']].CurrentName) == p['titulo']:
        return tabs[p['i']]
    return next((x for x in tabs if _titulo_pestana(x.CurrentName) == p['titulo']), None)


def _seleccionar(UIA, e):
    e.GetCurrentPattern(UIA.UIA_SelectionItemPatternId).QueryInterface(UIA.IUIAutomationSelectionItemPattern).Select()


def ir_a_pestana(p, traer=True):
    """Selecciona la pestaña p (dict de pestanas()) y, si su ventana no está al frente, la trae. Devuelve la frase."""
    try:
        auto, UIA = _uia()
        e = _elemento_pestana(auto, UIA, p)
        if e is None:
            return 'Esa pestaña ya no está.'
        if not _seleccionada(UIA, e):
            _seleccionar(UIA, e)
    except Exception:
        return 'No pude cambiar a esa pestaña.'
    hwnd = p['hwnd']
    if traer and (_primer_plano() != hwnd or ctypes.windll.user32.IsIconic(hwnd)):
        _permitir_foco()
        _al_frente_luego(lambda: _mostrar(hwnd, False))
    return 'Listo, estás en %s.' % _hablable(_corto(p['titulo']))


def _limpiar_consulta(consulta):
    q = normalizar(consulta)
    q = re.sub(r'\s+(?:en|de|del)\s+' + _NAV_BRAVE + r'$', '', q)
    q = re.sub(r'^(?:a |al )?(?:la |el |las |los )?(?:pestanas? |tabs? )?(?:de la |de los |del |de |que dice |que se llama |'
               r'con |donde esta |donde tengo |llamada )?', '', q).strip()
    return re.sub(r'^(?:la |el )', '', q).strip()


def elegir_pestana(consulta, ps=None):
    """Busca la pestaña dicha -> ('una', p) | ('dudosa', p) | ('varias', [p]) | ('ninguna', None).
 Primero palabras contenidas en el título (como buscar_pestanas, sin los frenos de cerrar); si no, parecido difuso
 (rapidfuzz: "desafío 4" encuentra "DEDSAFIO 4 DIA 16")."""
    q = _limpiar_consulta(consulta)
    ps = pestanas() if ps is None else ps
    if not q or not ps:
        return ('ninguna', None)
    alias = {'gmail': ('gmail', 'correo de', 'recibidos'), 'correo': ('gmail', 'correo de', 'recibidos'),
             'calendario': ('calendar', 'calendario'), 'calendar': ('calendar', 'calendario')}.get(q)
    palabras = [w for w in q.split() if w not in ('de', 'la', 'el', 'los', 'las', 'en', 'del', 'y', 'pagina')]
    exactas = []
    for p in ps:
        t = normalizar(p['titulo'])
        tw = t.split()
        if alias:
            ok = any(x in t for x in alias)
        else:
            ok = bool(palabras) and all(w in tw or (len(w) > 3 and w in t) for w in palabras)
        if ok:
            exactas.append(p)
    if len(exactas) == 1:
        return ('una', exactas[0])
    if len(exactas) > 1:
        return ('varias', exactas)
    try:
        from rapidfuzz import fuzz

        def puntaje(t):
            t = normalizar(t)
            return max(fuzz.token_set_ratio(q, t), fuzz.partial_ratio(q, t) if len(q) >= 4 else 0)
    except Exception:                                  # sin rapidfuzz: difflib
        def puntaje(t):
            t = normalizar(t)
            return 100 * max(difflib.SequenceMatcher(None, q, t).ratio(), max(
                (difflib.SequenceMatcher(None, q, t[k:k + len(q)]).ratio() for k in range(max(1, len(t) - len(q) + 1))),
                default=0))
    orden = sorted(((puntaje(p['titulo']), k) for k, p in enumerate(ps)), reverse=True)
    mejor, k = orden[0]
    segundo = orden[1][0] if len(orden) > 1 else 0
    if mejor >= 85 and mejor - segundo >= 8:
        return ('una', ps[k])
    if mejor >= 62:
        return ('dudosa', ps[k])
    return ('ninguna', None)


def _pestanas_de_ventana(ps, hwnd):
    return sorted([p for p in ps if p['hwnd'] == hwnd], key=lambda p: p['i'])


def ir_a_pestana_dicha(que):
    """que: nombre dicho | número (1 = la primera; -1 = la última) | 'siguiente' | 'anterior'.
 Devuelve {'texto'} o {'texto', 'pendiente': (tipo, datos)} si hay que preguntar."""
    try:
        ps = pestanas()
    except Exception:
        return {'texto': 'No pude leer las pestañas de Brave.'}
    if not ps:
        return {'texto': 'No veo pestañas abiertas en Brave.'}
    if isinstance(que, int) or que in ('siguiente', 'anterior'):
        hwnd = _brave_objetivo([h for h in _brave_tocables() if any(p['hwnd'] == h for p in ps)]) or ps[0]['hwnd']
        propias = _pestanas_de_ventana(ps, hwnd) or _pestanas_de_ventana(ps, ps[0]['hwnd'])
        if isinstance(que, int):
            k = len(propias) - 1 if que == -1 else que - 1
            if not 0 <= k < len(propias):
                return {'texto': 'Solo tienes %d pestaña%s en esa ventana.' % (len(propias), '' if len(propias) == 1
                                                                                 else 's')}
            return {'texto': ir_a_pestana(propias[k])}
        if len(propias) == 1:
            return {'texto': 'Tienes una sola pestaña.'}
        actual = next((k for k, p in enumerate(propias) if p['activa']), 0)
        k = (actual + (1 if que == 'siguiente' else -1)) % len(propias)
        return {'texto': ir_a_pestana(propias[k])}
    tipo, r = elegir_pestana(que, ps)
    if tipo == 'una':
        if r['activa'] and r['frente'] and _primer_plano() == r['hwnd']:
            return {'texto': 'Ya estás en %s.' % _hablable(_corto(r['titulo']))}
        return {'texto': ir_a_pestana(r)}
    if tipo == 'dudosa':
        return {'texto': '¿La de %s?' % _hablable(_corto(r['titulo'])), 'pendiente': ('ir', [r])}
    if tipo == 'varias':
        nombres = ['la %s, %s' % (_ORD_HABLADO[k] if k < len(_ORD_HABLADO) else str(k + 1),
                                  _hablable(_corto(p['titulo'], 40))) for k, p in enumerate(r[:5])]
        return {'texto': 'Hay %d pestañas de %s: %s. ¿A cuál voy?' % (len(r), _limpiar_consulta(que), '; '.join(nombres)),
                'pendiente': ('ir_elegir', r[:6])}
    return {'texto': 'No encontré una pestaña de %s.' % _limpiar_consulta(que)}


def _responder_control(tipo, datos, n):
    """Respuestas a "¿La de X?", "¿A cuál voy?" y "¿Cierro Brave...?" -> (texto, nuevo pendiente o None) o None."""
    si = si_no.si(n, r'si|sip|dale|hazlo|confirmo|seguro|claro|esa|esa misma|correcto|obvio|'
                     r'de una|cierralo|cierrala|cierralas|cierra', corto=r'ya|ok|okey|bueno|eso')
    no = si_no.no(n, r'no|nop|ninguna|nada|mejor no|cancela|deja|dejalo|dejala|dejalas|esa no')
    if tipo == 'ventana':
        if no:
            return 'Ok, lo dejo abierto.', None
        if si:
            return cerrar_ventanas_brave(datos), None
        return None
    if tipo == 'ir':
        if no:
            return 'Ok. Dime el nombre de otra forma o pregúntame qué pestañas tienes.', None
        if si:
            return ir_a_pestana(datos[0]), None
        return None
    if no:                                                    # 'ir_elegir'
        return 'Ok, me quedo donde estás.', None
    for k, o in enumerate(('primer', 'segund', 'tercer', 'cuart', 'quint', 'sext')):
        if re.search(r'\b%s[oa]?\b' % o, n) and k < len(datos):
            return ir_a_pestana(datos[k]), None
    if re.search(r'\bultima\b', n):
        return ir_a_pestana(datos[-1]), None
    m = re.search(r'\b(?:la|el) (?:de |del |que dice )?(.+)$', n)
    if m:
        elegidas = [p for p in datos if m.group(1) in normalizar(p['titulo'])]
        if len(elegidas) == 1:
            return ir_a_pestana(elegidas[0]), None
    return None


# --- reabrir la última pestaña cerrada: menú de Brave > Historial > Pestañas recientes (sin teclas)
def _items_menu(auto, UIA, pid):
    cond_pid = auto.CreatePropertyCondition(UIA.UIA_ProcessIdPropertyId, pid)
    cond_item = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_MenuItemControlTypeId)
    res = []
    for w_ in _buscar_todos(auto, UIA, auto.GetRootElement(), cond_pid, UIA.TreeScope_Children):
        try:
            res += _buscar_todos(auto, UIA, w_, cond_item)
        except Exception:
            pass
    return res


def _esperar_item(auto, UIA, pid, prueba, segundos=2.0):
    fin = time.time() + segundos
    while time.time() < fin:
        try:
            items = _items_menu(auto, UIA, pid)
            for k, it in enumerate(items):
                if prueba(normalizar(it.CurrentName or '')):
                    return items, k
        except Exception:
            pass
        time.sleep(0.15)
    return None, None


def _expandir(UIA, e):
    e.GetCurrentPattern(UIA.UIA_ExpandCollapsePatternId).QueryInterface(UIA.IUIAutomationExpandCollapsePattern).Expand()


def _cerrar_menu(UIA, boton):
    try:
        boton.GetCurrentPattern(UIA.UIA_ExpandCollapsePatternId).QueryInterface(
            UIA.IUIAutomationExpandCollapsePattern).Collapse()
    except Exception:
        pass


def reabrir_pestana():
    """"Abre de nuevo la pestaña que cerré": invoca el primer elemento de Pestañas recientes del menú Historial de
 Brave (si fue una ventana entera, vuelve la ventana)."""
    hwnd = _brave_objetivo()
    if not hwnd:
        return 'No veo Brave abierto. Ábrelo y me lo pides de nuevo.'
    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)
        time.sleep(0.4)
    try:
        auto, UIA = _uia()
        raiz = auto.ElementFromHandle(hwnd)
        pid = raiz.CurrentProcessId
        botones = _buscar_todos(auto, UIA, raiz, auto.CreatePropertyCondition(
            UIA.UIA_ClassNamePropertyId, 'BraveBrowserAppMenuButton'))
        if not botones:
            return 'No encontré el menú de Brave para recuperar la pestaña.'
        menu = botones[0]
        _expandir(UIA, menu)
        items, k = _esperar_item(auto, UIA, pid, lambda t: t.startswith(('historial', 'history')))
        if items is None:
            _cerrar_menu(UIA, menu)
            return 'No pude abrir el menú de Brave.'
        _expandir(UIA, items[k])
        items, k = _esperar_item(auto, UIA, pid, lambda t: t in ('pestanas recientes', 'cerradas recientemente',
                                                                 'recently closed', 'pestanas cerradas recientemente'))
        if items is None or k + 1 >= len(items):
            _cerrar_menu(UIA, menu)
            return 'No encontré pestañas cerradas para recuperar.'
        elegido = items[k + 1]
        nombre = re.sub(r'\s+(?:Ctrl|Control)\+.*$', '', elegido.CurrentName or '').strip()
        if normalizar(nombre).startswith(('tus dispositivos', 'your devices', 'no hay', 'abrir la pagina', 'mostrar')):
            _cerrar_menu(UIA, menu)
            return 'No hay pestañas cerradas recientes para recuperar.'
        elegido.GetCurrentPattern(UIA.UIA_InvokePatternId).QueryInterface(UIA.IUIAutomationInvokePattern).Invoke()
    except Exception:
        try:
            _cerrar_menu(UIA, menu)
        except Exception:
            pass
        return 'No pude recuperar la pestaña.'
    if _primer_plano() != hwnd:
        _permitir_foco()
        _al_frente_luego(lambda: _mostrar(hwnd, False))
    return 'Listo, volví a abrir %s.' % (_hablable(_corto(nombre)) if nombre else 'la pestaña')


# --- la ventana de Brave
def pedir_cerrar_brave(todas=False):
    """Primer paso de "cierra Brave": SIEMPRE pregunta ("¿Cierro Brave con sus 7 pestañas?").
 -> {'texto'} o {'texto', 'pendiente': ('ventana', [hwnd])}."""
    lista = _brave_tocables()
    if not lista:
        return {'texto': 'No veo Brave abierto.'}
    elegidas = list(lista) if todas else [_brave_objetivo(lista)]
    try:
        auto, UIA = _uia()
        n_tabs = sum(len(_tabs_de(auto, UIA, h)) for h in elegidas)
    except Exception:
        n_tabs = 0
    pest = ('con sus %d pestañas' % n_tabs) if n_tabs > 1 else ('con su pestaña' if n_tabs == 1 else '')
    if len(elegidas) > 1:
        texto = '¿Cierro las %d ventanas de Brave%s?' % (len(elegidas), (', con %d pestañas en total' % n_tabs)
                                                         if n_tabs else '')
    elif len(lista) > 1:
        texto = 'Tienes %d ventanas de Brave. ¿Cierro la de adelante%s?' % (len(lista), (', ' + pest) if pest else '')
    else:
        texto = '¿Cierro Brave%s?' % ((' ' + pest) if pest else '')
    return {'texto': texto, 'pendiente': ('ventana', elegidas)}


def _confirmar_cierre_brave(hwnd):
    """Si la ventana muestra el aviso de Brave "¿Quieres cerrar todas las pestañas?", invoca su botón "Cerrar todo".
 True si lo hizo."""
    auto, UIA = _uia()
    raiz = auto.ElementFromHandle(hwnd)
    avisos = _buscar_todos(auto, UIA, raiz, auto.CreatePropertyCondition(
        UIA.UIA_ClassNamePropertyId, 'WindowClosingConfirmDialogView'))
    if not avisos:
        return False
    w_ = auto.RawViewWalker
    caja = w_.GetParentElement(avisos[0])                      # DialogClientView: ahí están los botones
    for _ in range(2):                                          # nunca sube hasta la ventana (su X también es "Cerrar")
        botones = [b for b in _buscar_todos(auto, UIA, caja, auto.CreatePropertyCondition(
            UIA.UIA_ControlTypePropertyId, UIA.UIA_ButtonControlTypeId))
            if b.CurrentClassName == 'MdTextButton' and
            normalizar(b.CurrentName or '') in ('cerrar todo', 'cerrar todas', 'close all', 'cerrar', 'close')]
        if botones:
            botones[0].GetCurrentPattern(UIA.UIA_InvokePatternId).QueryInterface(
                UIA.IUIAutomationInvokePattern).Invoke()
            return True
        caja = w_.GetParentElement(caja)
        if not caja:
            break
    return False


def cerrar_ventanas_brave(hwnds):
    """Cierra esas ventanas de Brave como la X (WM_CLOSE; nunca se mata el proceso)."""
    u = ctypes.windll.user32
    vivas = [h for h in hwnds if u.IsWindow(h)]
    if not vivas:
        return 'Esa ventana de Brave ya estaba cerrada.'
    for h in vivas:
        u.PostMessageW(h, 0x0010, 0, 0)                       # WM_CLOSE
    # Brave pregunta "¿Quieres cerrar todas las pestañas?" (aviso de Brave, activo por defecto): el usuario ya dijo que
    # sí a Claude, así que se invoca su botón "Cerrar todo" (UI Automation, solo dentro de ESE diálogo)
    # (el botón puede no responder mientras el aviso aparece: se reintenta cada ~1 s mientras la ventana siga)
    ultimo = {}
    fin = time.time() + 6
    while time.time() < fin and any(u.IsWindow(h) for h in vivas):
        time.sleep(0.25)
        for h in vivas:
            if not u.IsWindow(h) or time.time() - ultimo.get(h, 0) < 1.0:
                continue
            try:
                if _confirmar_cierre_brave(h):
                    ultimo[h] = time.time()
            except Exception:
                pass
    quedan = [h for h in vivas if u.IsWindow(h)]
    if len(quedan) == len(vivas):
        return 'Brave no se cerró; quizás te está preguntando algo en la pantalla.'
    texto = 'Listo, cerré Brave.' if len(vivas) == 1 else 'Listo, cerré %d ventanas de Brave.' % (len(vivas) - len(quedan))
    return texto + ' Si fue un error, abre Brave y dime: abre de nuevo la pestaña que cerré.'


def ventana_brave(accion):
    """accion: minimizar | maximizar | restaurar. Sin teclas (ShowWindow)."""
    u = ctypes.windll.user32
    lista = _brave_tocables()
    if not lista:
        return 'No veo Brave abierto.'
    if accion == 'minimizar':
        visibles = [h for h in lista if not u.IsIconic(h)]
        if not visibles:
            return 'Brave ya está minimizado.'
        for h in visibles:
            u.ShowWindow(h, 6)                                  # SW_MINIMIZE
        return 'Listo, minimicé Brave.'
    hwnd = _brave_objetivo(lista)
    if accion == 'maximizar':
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
        u.ShowWindow(hwnd, 3)                                   # SW_MAXIMIZE (en la pantalla donde ya está)
        _permitir_foco()
        _al_frente_luego(lambda: _al_frente(hwnd))
        return 'Listo, Brave en grande.'
    u.ShowWindow(hwnd, 9)                                       # SW_RESTORE
    _permitir_foco()
    _al_frente_luego(lambda: _al_frente(hwnd))
    return 'Listo, dejé Brave en su tamaño normal.'


# --- la página de la pestaña activa
def _boton_barra(auto, UIA, hwnd, accion):
    clase, nombres = _NOMBRES_BOTON[accion]
    cond = auto.CreatePropertyCondition(UIA.UIA_ClassNamePropertyId, clase)
    for b in _buscar_todos(auto, UIA, auto.ElementFromHandle(hwnd), cond):
        if normalizar(b.CurrentName or '') in nombres:
            return b
    return None


def _documento(auto, UIA, hwnd):
    """El documento (la página) de la pestaña activa que se puede desplazar, con su ScrollPattern."""
    # cada pestaña cargada tiene su documento (y las de fondo no siempre salen como "fuera de pantalla"): primero el
    # que tiene el título de la ventana (= la pestaña activa)
    titulo = re.sub(r'\s+-\s+Brave$', '', _titulo(hwnd) or '').strip()
    cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_DocumentControlTypeId)
    candidatos = []
    for d in _buscar_todos(auto, UIA, auto.ElementFromHandle(hwnd), cond):
        try:
            if d.CurrentIsOffscreen:
                continue
            sp = d.GetCurrentPattern(UIA.UIA_ScrollPatternId)
            if not sp:
                continue
            sp = sp.QueryInterface(UIA.IUIAutomationScrollPattern)
            if sp.CurrentVerticallyScrollable:
                candidatos.append(((d.CurrentName or '').strip() != titulo, len(candidatos), sp))
        except Exception:
            continue
    return min(candidatos, key=lambda c: c[:2])[2] if candidatos else None


def _destino_pagina(accion):
    """(tipo, hwnd): ('teclas', None) = la app de YouTube (la excepción de teclas ya verificada) | ('uia', hwnd) |
 (None, None) si no hay Brave. Manda la ventana activa; si no es Brave, la de más arriba."""
    lista = _brave_tocables()
    fg = _primer_plano()
    if accion in ('recargar', 'bajar', 'subir') and youtube_en_app():
        apps = [h for h, _ in ventanas_app_youtube()]
        if apps and (fg in apps or (fg not in lista and (not lista or _antes_en_pila(apps[0], lista[0])))):
            return ('teclas', None)
    if fg in lista:
        return ('uia', fg)
    h = _ultima_brave(lista)
    return ('uia', h) if h else (None, None)


def _antes_en_pila(a, b):
    """True si la ventana a está más arriba que b (EnumWindows va de arriba hacia abajo)."""
    for h, _ in _ventanas_de('brave.exe'):
        if h == a:
            return True
        if h == b:
            return False
    return False


def pagina(accion, veces=1):
    """La página de la pestaña activa de Brave: atras | adelante | recargar | bajar | subir | inicio | final.
 Sin teclas (UI Automation). Con la app de YouTube al frente sigue el camino de siempre (teclas_pagina)."""
    accion = {'bajar_pagina': 'bajar', 'subir_pagina': 'subir', 'arriba': 'subir', 'abajo': 'bajar',
              'atrás': 'atras'}.get(accion, accion)
    tipo, hwnd = _destino_pagina(accion)
    if tipo == 'teclas':
        return teclas_pagina(accion, veces)
    if not hwnd:
        return 'No veo Brave abierto.'
    ext = _ext()                                     # 24-10: primero la extensión de Claude (DOM, sin teclas)
    aviso = ''
    if ext is not None:
        try:
            r = ext.pagina(accion, veces)
        except Exception:
            r = None
        if r is not None:
            return r
        aviso = ext.aviso_una_vez()                  # se cae al control de siempre: se dice una vez
    return aviso + pagina_uia(accion, hwnd, veces)


def pagina_uia(accion, hwnd, veces=1):
    """La página por UI Automation (lo de antes de la extensión)."""
    try:
        veces = max(1, min(int(veces or 1), 10))
    except (TypeError, ValueError):
        veces = 1
    try:
        auto, UIA = _uia()
        if accion in _NOMBRES_BOTON:
            b = _boton_barra(auto, UIA, hwnd, accion)
            if b is None:
                return 'No encontré el botón de %s en Brave.' % {'atras': 'volver', 'adelante': 'adelante',
                                                                  'recargar': 'volver a cargar'}[accion]
            if not b.CurrentIsEnabled:
                return {'atras': 'No hay una página anterior en esta pestaña.',
                        'adelante': 'No hay una página siguiente en esta pestaña.'}.get(accion, 'Ahora no se puede.')
            b.GetCurrentPattern(UIA.UIA_InvokePatternId).QueryInterface(UIA.IUIAutomationInvokePattern).Invoke()
            return {'atras': 'Listo, volví a la página anterior.', 'adelante': 'Listo, avancé a la página siguiente.',
                    'recargar': 'Listo, recargué la página.'}[accion]
        sp = _documento(auto, UIA, hwnd)
        if sp is None:
            return 'Esta página no se deja mover desde aquí. Bájala tú con la rueda del mouse.'
        if accion in ('inicio', 'final'):
            # SetScrollPercent no hace nada en Brave (probado 24-10): se baja/sube de a una pantalla hasta que no se mueva
            paso = UIA.ScrollAmount_LargeDecrement if accion == 'inicio' else UIA.ScrollAmount_LargeIncrement
            quieto = 0
            for _ in range(80):
                previo = sp.CurrentVerticalScrollPercent
                if (accion == 'final' and previo >= 99.9) or (accion == 'inicio' and 0 <= previo <= 0.1):
                    break
                sp.Scroll(UIA.ScrollAmount_NoAmount, paso)
                fin = time.time() + 0.6                    # el desplazamiento es suave: se espera a que se note
                while time.time() < fin and abs(sp.CurrentVerticalScrollPercent - previo) < 0.01:
                    time.sleep(0.04)
                if abs(sp.CurrentVerticalScrollPercent - previo) < 0.01:
                    quieto += 1                            # a veces se pierde un paso si el anterior seguía moviéndose
                    if quieto >= 2:
                        break                              # ya no se mueve: llegó
                else:
                    quieto = 0
            return 'Listo, al principio de la página.' if accion == 'inicio' else 'Listo, al final de la página.'
        if accion not in ('bajar', 'subir'):
            return 'No sé hacer eso en la página.'
        antes = sp.CurrentVerticalScrollPercent
        if (accion == 'bajar' and antes >= 99.5) or (accion == 'subir' and 0 <= antes <= 0.5):
            return 'Ya estás al final de la página.' if accion == 'bajar' else 'Ya estás arriba del todo.'
        paso =UIA.ScrollAmount_LargeIncrement if accion == 'bajar' else UIA.ScrollAmount_LargeDecrement
        for _ in range(veces):
            sp.Scroll(UIA.ScrollAmount_NoAmount, paso)
            time.sleep(0.12)
        fin = time.time() + 0.6
        while time.time() < fin and abs(sp.CurrentVerticalScrollPercent - antes) < 0.01:
            time.sleep(0.05)
        if abs(sp.CurrentVerticalScrollPercent - antes) < 0.01:
            return 'Ya estás al final de la página.' if accion == 'bajar' else 'Ya estás arriba del todo.'
        return 'Bajé en la página.' if accion == 'bajar' else 'Subí en la página.'
    except Exception:
        return 'No pude hacer eso en la página.'


def abrir_aqui(nombre):
    """"Abre X aquí": X en una pestaña nueva y se cierra la que estaba (la barra de direcciones no navega sin Enter).
 No se cierra la de antes si es de música, mensaje, calendario o trabajo, ni si la nueva no cayó en esa ventana."""
    decir, url = sitio(nombre)
    if not url:
        return 'No encontré la página de %s.' % (nombre or 'eso')
    ext = _ext()
    if ext is not None:                              # 24-10: con la extensión SÍ se navega en la misma pestaña
        try:
            p = ext.pestana_activa() if ext.disponible() else None
            if p and not _protegida(p.get('titulo') or '', ''):
                r = ext.navegar(url, decir, nombrado=True)
                if r is not None:
                    return r
        except Exception:
            pass
    hwnd = _brave_objetivo()
    actual, antes = None, 0
    if hwnd:
        try:
            ps = [p for p in pestanas() if p['hwnd'] == hwnd]
            actual = next((p for p in ps if p['activa']), None)
            antes = len(ps)
        except Exception:
            pass
    _abrir_web(url)
    if not actual or _protegida(actual['titulo'], ''):
        return 'Abriendo %s.' % decir
    try:
        auto, UIA = _uia()
        fin = time.time() + 6
        while time.time() < fin:
            time.sleep(0.3)
            if len(_tabs_de(auto, UIA, hwnd)) > antes:
                cerrar_pestanas([actual])
                return 'Listo, abrí %s aquí.' % decir
    except Exception:
        pass
    return 'Abriendo %s.' % decir


def ve_a_sitio(nombre):
    """"Ve a Mensajes": si ya hay una pestaña de eso, va a esa; si no, la abre en una pestaña nueva."""
    decir, url = sitio(nombre)
    if not url:
        return {'texto': 'No encontré la página de %s.' % nombre}
    if not _URL_YT.match(url):                           # YouTube ya tiene su camino (pestaña existente o la app)
        try:
            tipo, p = elegir_pestana(decir if len(normalizar(decir)) > 2 else nombre)
        except Exception:
            tipo, p = 'ninguna', None
        if tipo == 'una':
            return {'texto': ir_a_pestana(p)}
        ext = _ext()                                 # 24-10: sin pestaña de eso -> en la misma pestaña (extensión),
        if ext is not None:                          # salvo que la actual sea música, mensaje, calendario o trabajo
            try:
                act = ext.pestana_activa() if ext.disponible() else None
                if act and not _protegida(act.get('titulo') or '', '') and not _URL_YT.match(act.get('url') or ''):
                    r = ext.navegar(url, decir, nombrado=True)
                    if r is not None:
                        return {'texto': r}
            except Exception:
                pass
    _abrir_web(url)
    return {'texto': 'Abriendo %s.' % decir}


def _sitio_conocido(nombre):
    """True si el nombre es una página que Claude conoce sin buscar en internet (o una dirección dicha)."""
    n = normalizar(nombre)
    n = re.sub(r'^(?:la |el )?(?:pagina |sitio )?(?:web )?(?:de |del )?', '', n).strip()
    return bool(n) and (n in SITIOS or _limpio(n) in SITIOS or bool(_direccion_dicha(nombre, n)))


def interpretar_control_brave(n):
    """Frase normalizada -> (orden, arg) o None. Órdenes:
 ('ir', nombre) | ('ir', número; -1 = la última) | ('ir', 'siguiente'|'anterior') | ('reabrir', None) |
 ('ventana', 'cerrar'|'cerrar_todas'|'minimizar'|'maximizar'|'restaurar') | ('pagina', 'atras'|'adelante'|
 'inicio'|'final') | ('aqui', sitio) | ('ve_a', sitio).
 Recargar y bajar/subir la página las entiende interpretar_video (y van a pagina())."""
    n = re.sub(r'\s+(?:por favor|porfa|po|porfis)$', '', (n or '').strip())
    n = re.sub(r'^(?:y |ahora |oye |ya |a ver |porfa )+', '', n)
    if not n:
        return None
    # --- 16-11: mover una pestaña a otra pantalla (antes que "pasa a la pestaña X" y "pon X aquí")
    mp = interpretar_mover_pestana(n)
    if mp:
        return ('mover_pestana', (mp[1], mp[2]))
    # --- reabrir la pestaña cerrada (antes que cerrar: "abre de nuevo la pestaña que cerré")
    if re.search(r'\b(recupera\w*|reabre\w*|vuelve a abrir\w*|vuelve a poner\w*|devuelve\w*|abre\w* (?:de nuevo|otra vez|'
                 r'nuevamente)|abre\w*)\b.*\b(pestanas?|tabs?|lo que|la que|las que)\b.*\b(cerre|cerraste|cerramos|cerro|'
                 r'cerrada|cerradas|cerre recien|se cerro)\b', n) or \
            re.match(r'^(?:recupera\w*|reabre)\s+(?:la |esa |esta )?(?:ultima )?(?:pestana|tab)(?: cerrada)?' + _EN_BRAVE
                     + r'$', n):
        return ('reabrir', None)
    # --- la ventana de Brave
    m = re.match(r'^(?:cierra(?:me|lo)?|cerrar|cerra|cierre|sal de|salte de|apaga)\s+(?:todo |todas |el |la |las )*'
                 r'(?:ventanas? )?(?:de |del )?(?:el )?(brave|navegador)( entero| completo| enterito| todo)?$', n)
    if m:
        todas = bool(m.group(2)) or bool(re.search(r'\b(todas|todo|ventanas)\b', n))
        return ('ventana', 'cerrar_todas' if todas else 'cerrar')
    if re.match(r'^(?:minimiza(?:me|lo)?|minimizar|esconde(?:me)?|oculta(?:me)?)\s+(?:el |la ventana de |la ventana del |'
                r'las ventanas de )?(?:el )?(?:brave|navegador)$', n):
        return ('ventana', 'minimizar')
    if re.match(r'^(?:maximiza(?:me|lo)?|maximizar|agranda(?:me|lo)?|agrandar)\s+(?:el |la ventana de |la ventana del )?'
                r'(?:el )?(?:brave|navegador)$|^pon(?:me)? (?:el )?(?:brave|navegador) (?:en grande|maximizado|grande)$', n):
        return ('ventana', 'maximizar')
    if re.match(r'^(?:restaura(?:me|lo)?|restaurar|achica(?:me|lo)?|desmaximiza\w*)\s+(?:el |la ventana de |'
                r'la ventana del )?(?:el )?(?:brave|navegador)$', n):
        return ('ventana', 'restaurar')
    # --- pestañas: ir a una
    verbo = r'(?:cambia(?:te|me)?|cambiar|pasa(?:te|me)?|pasar|ve|anda|vamos|vuelve|volver|regresa|llevame|muestra(?:me)?|' \
            r'pon(?:me)?|abre(?:me)?|salta|ir|selecciona|elige|trae(?:me)?)'
    # "otra pestaña" a secas o "abre otra pestaña" es una pestaña NUEVA (interpretar_brave): aquí solo con cambiar/pasar
    if re.match(r'^(?:cambia(?:te|me)?|cambiar|pasa(?:te|me)?|pasar|ve|anda|salta)\s+(?:a |al )?(?:la )?otra pestana' +
                _EN_BRAVE + r'$', n) or re.match(r'^cambia(?:te|me)? de pestana' + _EN_BRAVE + r'$', n):
        return ('ir', 'siguiente')
    m = re.match(r'^(?:' + verbo + r'\s+)?(?:a |al |hacia )?(?:la )?(?:pestana|tab)\s+(siguiente|anterior|proxima|de al lado|'
                 r'de la derecha|de la izquierda)' + _EN_BRAVE + r'$', n) or \
        re.match(r'^(?:' + verbo + r'\s+)?(?:a |al |hacia )?(?:la )?(siguiente|anterior|proxima) (?:pestana|tab)' +
                 _EN_BRAVE + r'$', n)
    if m:
        return ('ir', 'anterior' if m.group(1) in ('anterior', 'de la izquierda') else 'siguiente')
    m = re.match(r'^(?:' + verbo + r'\s+)?(?:a |al |hacia )?(?:la )?(?:pestana|tab)\s+(?:numero |n )?' + _NUMERO_PESTANA +
                 _EN_BRAVE + r'$', n) or \
        re.match(r'^(?:' + verbo + r'\s+)?(?:a |al |hacia )?(?:la )?' + _NUMERO_PESTANA + r' (?:pestana|tab)' +
                 _EN_BRAVE + r'$', n)
    if m:
        x = m.group(1)
        return ('ir', -1 if x == 'ultima' else int(x) if x.isdigit() else _ORDINALES[x])
    m = re.match(r'^' + verbo + r'\s+(?:a |al |hacia )?(?:la |esa )?(?:pestana|tab)\s+(.+)$', n)
    if m and not re.match(r'^(?:nueva|en blanco)\b', m.group(1)):
        resto = re.sub(r'\s+(?:en|de|del)\s+' + _NAV_BRAVE + r'$', '', m.group(1)).strip()
        if resto:
            return ('ir', resto)
    # --- la página
    if re.match(r'^(?:ve |anda |vuelve |volver |regresa |devuelvete |pa |para |hacia |echate )*(?:para |pa |hacia )?'
                r'atras(?:\s+(?:en|de)\s+(?:la pagina|esta pagina|brave|el navegador|la pestana))?$', n) or \
            re.match(r'^(?:vuelve|volver|regresa|ve|anda)(?: a| al)? (?:la )?pagina anterior' + _EN_BRAVE + r'$', n) or \
            re.match(r'^(?:vuelve|regresa|retrocede)(?: una pagina| en (?:brave|el navegador))$', n):
        return ('pagina', 'atras')
    if re.match(r'^(?:ve|anda|avanza|pasa|sigue)\s+(?:para |pa |hacia )?adelante(?:\s+(?:en|de)\s+(?:la pagina|esta pagina|'
                r'brave|el navegador|la pestana))?$', n) or \
            re.match(r'^adelante\s+(?:en|de)\s+(?:la pagina|esta pagina|brave|el navegador|la pestana)$', n) or \
            re.match(r'^(?:avanza|ve|anda)(?: a| al)? (?:la )?pagina siguiente' + _EN_BRAVE + r'$|^avanza una pagina$', n):
        return ('pagina', 'adelante')
    if re.match(r'^(?:ve|anda|vuelve|sube|subete|llevame)\s+(?:al|hasta el) (?:principio|inicio|comienzo|tope) de (?:la|esta) '
                r'pagina$', n):
        return ('pagina', 'inicio')
    if re.match(r'^(?:ve|anda|baja|bajate|llevame)\s+(?:al|hasta el) (?:final|fondo) de (?:la|esta) pagina$', n):
        return ('pagina', 'final')
    # --- navegar: "abre X aquí" (en esta pestaña) / "ve a X"
    m = re.match(r'^(?:abre(?:me)?|pon(?:me)?|carga(?:me)?|ve a|anda a|llevame a|navega a|cambia a)\s+(?:la pagina de |'
                 r'el sitio de |la pagina |la web de )?(.+?)\s+(?:aqui|aca|en esta pestana|en esta misma pestana|'
                 r'en la misma pestana|en la pestana actual|en esta misma|en la misma)$', n)
    if m and not re.search(r'\b(pestana nueva|nueva pestana|otra pestana)\b', n):
        return ('aqui', m.group(1).strip())
    m = re.match(r'^(?:ve|anda|vamos|llevame|navega|vete|cambiate)\s+a\s+(?:la pagina de |el sitio de |la web de )?(.+)$', n)
    if m and _sitio_conocido(m.group(1)) and not re.match(r'^(?:la )?(?:brave|navegador|internet)$', m.group(1)) and \
            not re.search(r'\b(youtube music|music)\b', m.group(1)):
        return ('ve_a', m.group(1).strip())
    return None


def control_brave(orden, arg=None):
    """Ejecuta una orden de interpretar_control_brave -> {'texto'} o {'texto', 'pendiente': (tipo, datos)}."""
    if orden == 'ir':
        return ir_a_pestana_dicha(arg)
    if orden == 'reabrir':
        return {'texto': reabrir_pestana()}
    if orden == 'ventana':
        if arg in ('cerrar', 'cerrar_todas'):
            return pedir_cerrar_brave(todas=arg == 'cerrar_todas')
        return {'texto': ventana_brave(arg)}
    if orden == 'pagina':
        return {'texto': pagina(arg)}
    if orden == 'aqui':
        return {'texto': abrir_aqui(arg)}
    if orden == 've_a':
        return ve_a_sitio(arg)
    if orden == 'mover_pestana':                    # 16-11: (consulta, destino)
        consulta, destino = arg if isinstance(arg, (tuple, list)) and len(arg) == 2 else ('', 'otra')
        return mover_pestana(consulta, destino)
    return {'texto': 'No sé hacer eso con Brave.'}


# ----------------------------------------------------------------- mirar la pantalla (solo lectura, sin clics)
PANTALLA_PNG = os.path.join(BASE, 'tmp', 'pantalla_ctx.png')


def _titulo(hwnd):
    u = ctypes.windll.user32
    largo = u.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(largo + 1)
    u.GetWindowTextW(hwnd, buf, largo + 1)
    return buf.value


def _ventana_brave():
    """La ventana de Brave más arriba (la última usada), o None."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    halladas = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        if u.IsWindowVisible(hwnd) and not u.IsIconic(hwnd) and u.GetWindowTextLengthW(hwnd) and \
                _exe_de_ventana(hwnd) == 'brave.exe':
            halladas.append(hwnd)
            return False                              # EnumWindows va de arriba hacia abajo: basta la primera
        return True
    u.EnumWindows(cada, 0)
    return halladas[0] if halladas else None


def _url_brave(hwnd):
    """URL de la barra de direcciones leyendo la accesibilidad de Windows (UI Automation): sin teclas ni clics.
 None si no se pudo."""
    try:
        import comtypes.client
        comtypes.client.GetModule('UIAutomationCore.dll')
        from comtypes.gen import UIAutomationClient as UIA
        auto = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
        raiz = auto.ElementFromHandle(hwnd)
        cond = auto.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_EditControlTypeId)
        e = raiz.FindFirst(UIA.TreeScope_Descendants, cond)
        if not e:
            return None
        patron = e.GetCurrentPattern(UIA.UIA_ValuePatternId)
        valor = patron.QueryInterface(UIA.IUIAutomationValuePattern).CurrentValue
        if valor and '.' in valor and ' ' not in valor.strip():
            return valor if valor.startswith('http') else 'https://' + valor
    except Exception:
        return None
    return None


def captura_contexto(ruta=PANTALLA_PNG, ancho_max=1280):
    """Foto de la pantalla donde está la ventana activa (si es Brave) o de la última ventana de Brave; si no hay
 Brave, la pantalla de la ventana activa. Reducida a ~1280 px. Devuelve (ruta, titulo, url o None)."""
    from PIL import ImageGrab

    def hacer():
        import ctypes.wintypes as w
        u = ctypes.windll.user32
        activa = u.GetForegroundWindow()
        hwnd = activa if activa and _exe_de_ventana(activa) == 'brave.exe' else (_ventana_brave() or activa)
        titulo = _titulo(hwnd) if hwnd else ''
        url = _url_brave(hwnd) if hwnd and _exe_de_ventana(hwnd) == 'brave.exe' else None
        r = w.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r)) if hwnd else None
        cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
        caja = None
        for izq, arr, der, aba, _ in _monitores():
            if izq <= cx < der and arr <= cy < aba:
                caja = (izq, arr, der, aba)
        if caja is None:
            m = next((m for m in _monitores() if m[4]), None)
            caja = m[:4] if m else None
        if en_transmision():        # 29-10: transmitiendo, nunca una foto de la pantalla principal
            prin = next((m[:4] for m in _monitores() if m[4]), None)
            if caja is None or caja == prin:
                raise RuntimeError('estás transmitiendo y eso está en tu pantalla principal; no la fotografío')
        img = ImageGrab.grab(bbox=caja, all_screens=True)
        if img.width > ancho_max:
            img = img.resize((ancho_max, round(img.height * ancho_max / img.width)))
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        img.save(ruta)
        return ruta, titulo, url
    return _con_dpi_real(hacer)


# ----------------------------------------------------------------- páginas web (en Brave, pestaña nueva)
# nombre dicho -> (nombre para decir, url)
SITIOS = {
    'kick': ('Kick', 'https://kick.com'), 'twitch': ('Twitch', 'https://www.twitch.tv'),
    'youtube': ('YouTube', 'https://www.youtube.com'), 'youtube music': ('YouTube Music', 'https://music.youtube.com'),
    'netflix': ('Netflix', 'https://www.netflix.com'), 'crunchyroll': ('Crunchyroll', 'https://www.crunchyroll.com'),
    'disney': ('Disney Plus', 'https://www.disneyplus.com'), 'disney plus': ('Disney Plus', 'https://www.disneyplus.com'),
    'disneyplus': ('Disney Plus', 'https://www.disneyplus.com'),
    'prime video': ('Prime Video', 'https://www.primevideo.com'), 'prime': ('Prime Video', 'https://www.primevideo.com'),
    'amazon prime': ('Prime Video', 'https://www.primevideo.com'), 'max': ('Max', 'https://www.max.com'),
    'hbo': ('Max', 'https://www.max.com'), 'hbo max': ('Max', 'https://www.max.com'),
    'chatgpt': ('ChatGPT', 'https://chatgpt.com'), 'chat gpt': ('ChatGPT', 'https://chatgpt.com'),
    'claude': ('Claude', 'https://claude.ai'), 'gemini': ('Gemini', 'https://gemini.google.com'),
    'google': ('Google', 'https://www.google.com'),
    'mensajes': ('Mensajes', 'https://mail.google.com'), 'mensaje': ('Mensajes', 'https://mail.google.com'),
    'mi mensaje': ('Mensajes', 'https://mail.google.com'), 'almacenamiento': ('Almacenamiento', 'https://drive.google.com'),
    'google drive': ('Google Drive', 'https://drive.google.com'),
    'calendario': ('Calendario', 'https://calendar.google.com'),
    'google calendar': ('Google Calendar', 'https://calendar.google.com'),
    'maps': ('Google Maps', 'https://maps.google.com'), 'google maps': ('Google Maps', 'https://maps.google.com'),
    'traductor': ('el traductor de Google', 'https://translate.google.com'),
    'github': ('GitHub', 'https://github.com'), 'git hub': ('GitHub', 'https://github.com'),
    'steam': ('la tienda de Steam', 'https://store.steampowered.com'),
    'tienda de steam': ('la tienda de Steam', 'https://store.steampowered.com'),
    'epic': ('la tienda de Epic', 'https://store.epicgames.com'), 'epic games': ('la tienda de Epic', 'https://store.epicgames.com'),
    'op gg': ('OP.GG', 'https://www.op.gg'), 'opgg': ('OP.GG', 'https://www.op.gg'),
    'u gg': ('U.GG', 'https://u.gg'), 'ugg': ('U.GG', 'https://u.gg'),
    'league of legends': ('League of Legends', 'https://www.leagueoflegends.com/es-es/'),
    'lol': ('League of Legends', 'https://www.leagueoflegends.com/es-es/'),
    'reddit': ('Reddit', 'https://www.reddit.com'), 'x': ('X', 'https://x.com'), 'twitter': ('X', 'https://x.com'),
    'instagram': ('Instagram', 'https://www.instagram.com'), 'facebook': ('Facebook', 'https://www.facebook.com'),
    'tiktok': ('TikTok', 'https://www.tiktok.com'), 'tik tok': ('TikTok', 'https://www.tiktok.com'),
    'whatsapp': ('WhatsApp Web', 'https://web.whatsapp.com'), 'whatsapp web': ('WhatsApp Web', 'https://web.whatsapp.com'),
    'mercado libre': ('Mercado Libre', 'https://www.mercadolibre.cl'),
    'mercadolibre': ('Mercado Libre', 'https://www.mercadolibre.cl'),
    'sii': ('el SII', 'https://www.sii.cl'), 'servicio de impuestos internos': ('el SII', 'https://www.sii.cl'),
    'discord': ('Discord', 'https://discord.com/app'), 'spotify': ('Spotify', 'https://open.spotify.com'),
    'wikipedia': ('Wikipedia', 'https://es.wikipedia.org'), 'linkedin': ('LinkedIn', 'https://www.linkedin.com'),
    'outlook': ('Outlook', 'https://outlook.live.com'), 'amazon': ('Amazon', 'https://www.amazon.com'),
    'aliexpress': ('AliExpress', 'https://es.aliexpress.com'), 'falabella': ('Falabella', 'https://www.falabella.com/falabella-cl'),
    'banco estado': ('BancoEstado', 'https://www.bancoestado.cl'), 'bancoestado': ('BancoEstado', 'https://www.bancoestado.cl'),
    'clave unica': ('ClaveÚnica', 'https://claveunica.gob.cl'), 'chile atiende': ('ChileAtiende', 'https://www.chileatiende.gob.cl'),
    'pinterest': ('Pinterest', 'https://www.pinterest.com'), 'canva': ('Canva', 'https://www.canva.com'),
}
# canales: "el canal de xqc en kick" -> kick.com/xqc
CANALES = {'kick': 'https://kick.com/%s', 'twitch': 'https://www.twitch.tv/%s', 'youtube': 'https://www.youtube.com/@%s',
           'tiktok': 'https://www.tiktok.com/@%s', 'instagram': 'https://www.instagram.com/%s', 'x': 'https://x.com/%s',
           'twitter': 'https://x.com/%s'}
_TLD = r'(?:com|cl|tv|gg|ai|org|net|io|app|es|me|co|dev|gob\.cl|info)'
_DIRECCION = re.compile(r'\b((?:https?://)?(?:[a-z0-9-]+\.)+' + _TLD + r'(?:/[^\s]*)?)(?=[\s,.!?]*$|\s)', re.I)
_NO_OFICIAL = re.compile(r'wikipedia|youtube\.com|facebook\.com|instagram\.com|x\.com|twitter\.com|reddit\.com|'
                         r'tiktok\.com|linkedin\.com|duckduckgo|google\.|bing\.|fandom|apps\.apple|play\.google', re.I)


def _direccion_dicha(orig, n):
    """'kick.com/xqc' o 'kick punto com' dicho -> url completa, o None."""
    m = _DIRECCION.search(orig or '')
    if m:
        d = m.group(1).rstrip('.,!?')
        return d if d.lower().startswith('http') else 'https://' + d
    m = re.search(r'\b([a-z0-9]+(?: [a-z0-9]+)?) punto (com|cl|tv|gg|ai|org|net|io)\b', n or '')
    if m:
        return 'https://%s.%s' % (m.group(1).replace(' ', ''), m.group(2))
    return None


def _enlaces_busqueda(consulta):
    """Enlaces de resultados (DuckDuckGo html; si limita las consultas, Bing). Solo lee la búsqueda: no abre nada."""
    import base64
    import urllib.parse
    import urllib.request
    ua = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
                        'Chrome/124.0 Safari/537.36', 'Accept-Language': 'es-CL,es;q=0.9'}
    try:
        datos = urllib.parse.urlencode({'q': consulta, 'kl': 'cl-es'}).encode()
        with urllib.request.urlopen(urllib.request.Request('https://html.duckduckgo.com/html/', data=datos,
                                                           headers=ua), timeout=8) as r:
            html = r.read().decode('utf-8', 'replace')
        enlaces = re.findall(r'class="result__a"[^>]*href="([^"]+)"', html) + re.findall(r'uddg=([^&"\']+)', html)
        if enlaces:
            return [urllib.parse.unquote(e) for e in enlaces]
    except Exception:
        pass
    try:
        url = 'https://www.bing.com/search?cc=CL&setlang=es&q=' + urllib.parse.quote_plus(consulta)
        with urllib.request.urlopen(urllib.request.Request(url, headers=ua), timeout=8) as r:
            html = r.read().decode('utf-8', 'replace')
        enlaces = []
        for e in re.findall(r'<li class="b_algo"[^>]*>.*?<a[^>]+href="(https?://[^"]+)"', html):
            m = re.search(r'[?&;]u=a1([A-Za-z0-9_-]+)', e)
            if m:                                 # enlace de Bing: la dirección real va en base64
                try:
                    enlaces.append(base64.urlsafe_b64decode(m.group(1) + '=' * (-len(m.group(1)) % 4)).decode())
                except Exception:
                    pass
            else:
                enlaces.append(e)
        return enlaces
    except Exception:
        return []


def buscar_sitio_oficial(nombre):
    """Busca '<nombre> sitio oficial' sin abrir nada -> (dominio, url) del primer sitio oficial, o (None, None)."""
    import urllib.parse
    for enc in _enlaces_busqueda('%s sitio oficial' % nombre):
        destino = urllib.parse.unquote(enc)
        if destino.startswith('//'):
            destino = 'https:' + destino
        p = urllib.parse.urlparse(destino)
        if p.scheme.startswith('http') and p.netloc and not _NO_OFICIAL.search(p.netloc):
            return p.netloc.replace('www.', ''), '%s://%s' % (p.scheme, p.netloc)
    return None, None


def sitio(nombre):
    """Nombre o dirección dicha -> (nombre para decir, url) o (None, None). No abre nada."""
    orig = (nombre or '').strip()
    n = normalizar(orig)
    n = re.sub(r'^(?:la |el |una |un )?(?:pagina web|pagina|sitio web|sitio|web)(?: oficial)?(?: de la| del| de)?\s+', '', n)
    n = re.sub(r'^(?:la |el |los |las |mi |mis )', '', n).strip()
    d = _direccion_dicha(orig, n)
    if d:
        return re.sub(r'^https?://(www\.)?', '', d).rstrip('/'), d
    m = re.match(r'^(?:el )?(?:canal|perfil|stream|directo|live|cuenta) (?:de |del )?(.+?) en (kick|twitch|youtube|tiktok|'
                 r'instagram|x|twitter)$', n)
    if m:
        usuario = m.group(1).replace(' ', '')
        return 'el canal de %s en %s' % (m.group(1), m.group(2).capitalize()), CANALES[m.group(2)] % usuario
    if n in SITIOS:
        return SITIOS[n]
    q = _limpio(n)
    if q in SITIOS:
        return SITIOS[q]
    if not n:
        return None, None
    dominio, url = buscar_sitio_oficial(n)
    return (dominio, url) if url else (None, None)


def abrir_pagina(nombre):
    """Abre la página en Brave (pestaña nueva). Devuelve la frase a decir."""
    decir, url = sitio(nombre)
    if not url:
        return 'No encontré la página de %s.' % (nombre or 'eso')
    _abrir_web(url)
    return 'Abriendo %s.' % decir


# ----------------------------------------------------------------- notas
def _fecha_hablada(d):
    hoy = dt.date.today()
    hora = '%d:%02d' % (d.hour, d.minute)
    if d.date() == hoy:
        return 'hoy a las ' + hora
    if d.date() == hoy - dt.timedelta(days=1):
        return 'ayer a las ' + hora
    return 'el %d/%d a las %s' % (d.day, d.month, hora)


def anotar(texto):
    texto = re.sub(r'\s+', ' ', (texto or '')).strip(' ,:;-')
    if not texto:
        return '¿Qué anoto? Dime, por ejemplo: anota comprar pan.'
    os.makedirs(NOTAS_DIR, exist_ok=True)
    nuevo = not os.path.exists(NOTAS)
    with open(NOTAS, 'a', encoding='utf-8') as f:
        if nuevo:
            f.write('# Notas de Claude\n\n')
        f.write('- %s · %s\n' % (time.strftime('%d-%m-%Y %H:%M'), texto))
    return 'Anotado: %s.' % texto.rstrip('.')


def _leer_lineas():
    try:
        with open(NOTAS, encoding='utf-8') as f:
            return f.readlines()
    except OSError:
        return []


def notas(n=5):
    """Lista de (fecha datetime|None, texto) de las últimas n notas, la más reciente primero."""
    salida = []
    for l in reversed(_leer_lineas()):
        m = re.match(r'^- (\d{2}-\d{2}-\d{4} \d{2}:\d{2}) · (.*)$', l.strip())
        if m:
            salida.append((dt.datetime.strptime(m.group(1), '%d-%m-%Y %H:%M'), m.group(2)))
        elif l.startswith('- '):
            salida.append((None, l[2:].strip()))
        if len(salida) >= n:
            break
    return salida


def leer_notas(n=5):
    lista = notas(n)
    if not lista:
        return 'No tienes notas todavía.'
    partes = ['%s, %s' % (_fecha_hablada(f), t.rstrip('.')) if f else t.rstrip('.') for f, t in lista]
    if len(partes) == 1:
        return 'Tu última nota, de %s.' % partes[0]
    return 'Tus últimas %d notas: %s.' % (len(partes), '; '.join(partes))


def borrar_ultima_nota():
    lineas = _leer_lineas()
    for i in range(len(lineas) - 1, -1, -1):
        if lineas[i].startswith('- '):
            borrada = lineas.pop(i)
            with open(NOTAS, 'w', encoding='utf-8') as f:
                f.writelines(lineas)
            with open(NOTAS_BORRADAS, 'a', encoding='utf-8') as f:      # copia por si fue un error
                f.write(borrada)
            texto = borrada.split(' · ', 1)[-1].strip()
            return 'Borré la última nota: %s.' % texto.rstrip('.')
    return 'No hay notas que borrar.'


# ----------------------------------------------------------------- recordatorios
NUMEROS = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
           'ocho': 8, 'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'quince': 15, 'veinte': 20, 'treinta': 30,
           'cuarenta': 40, 'media': 30, 'cuarto': 15}
_NUM = r'(\d{1,2}|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)'
HORA_RE = re.compile(r'\s*\b(?:a|para|tipo|como a|como a eso de|a eso de)\s+(?:eso de\s+)?las?\s+' + _NUM +
                     r'(?:\s*(?::|\.|h|y)\s*(\d{1,2}|media|cuarto|quince|veinte|treinta|cuarenta)\b)?'
                     r'(?:\s*(?:hrs?\.?|horas)\b)?'
                     r'(?:\s*(?:de|en|por)\s+la\s+(mañana|manana|tarde|noche)\b|\s*([ap])\.?\s?m\b\.?)?', re.I)
EN_RE = re.compile(r'\s*\b(?:en|dentro de)\s+(\d+|un|una|dos|tres|cinco|diez|quince|veinte|treinta|cuarenta|media)'
                   r'\s+(minutos?|mins?|horas?)\b', re.I)
DIA_RE = re.compile(r'\s*\b(pasado\s+ma[ñn]ana|ma[ñn]ana)\b', re.I)


def _num(x):
    x = x.lower()
    return int(x) if x.isdigit() else NUMEROS.get(x, 0)


def parsear_recordatorio(frase, ahora=None):
    """'llamar a Ana a las 5 de la tarde' -> (texto, datetime o None)."""
    ahora = ahora or dt.datetime.now()
    resto, cuando = frase, None
    m = EN_RE.search(resto)
    if m:
        cant = _num(m.group(1))
        if m.group(1).lower() == 'media':
            cant, unidad = 30, 'min'
        else:
            unidad = 'h' if m.group(2).lower().startswith('hora') else 'min'
        cuando = ahora + (dt.timedelta(hours=cant) if unidad == 'h' else dt.timedelta(minutes=cant))
        resto = resto[:m.start()] + ' ' + resto[m.end():]
    else:
        m = HORA_RE.search(resto)
        if m:
            h = _num(m.group(1))
            mi = _num(m.group(2)) if m.group(2) else 0
            per = (m.group(3) or '').lower().replace('ñ', 'n') or ({'a': 'am', 'p': 'pm'}.get((m.group(4) or '').lower(), ''))
            resto = resto[:m.start()] + ' ' + resto[m.end():]
            dias = 0
            d = DIA_RE.search(resto)
            if d:
                dias = 2 if d.group(1).lower().startswith('pasado') else 1
                resto = resto[:d.start()] + ' ' + resto[d.end():]
            if per in ('tarde', 'noche', 'pm') and h < 12:
                h += 12
            if per in ('manana', 'am') and h == 12:
                h = 0
            if h <= 23 and mi <= 59:
                base = (ahora + dt.timedelta(days=dias)).replace(hour=h, minute=mi, second=0, microsecond=0)
                if dias == 0 and base <= ahora:
                    if not per and h < 12 and base + dt.timedelta(hours=12) > ahora:
                        base += dt.timedelta(hours=12)
                    else:
                        base += dt.timedelta(days=1)
                cuando = base
    texto = re.sub(r'\s+', ' ', resto).strip(' ,.;:!?¿¡')
    texto = re.sub(r'^(?:que|de que|de|para)\s+', '', texto, flags=re.I).strip(' ,.;:')
    return texto, cuando


def _hora_dicha(cuando):
    hoy = dt.date.today()
    h = '%d:%02d' % (cuando.hour, cuando.minute)
    if cuando.date() == hoy:
        return 'a las ' + h
    if cuando.date() == hoy + dt.timedelta(days=1):
        return 'mañana a las ' + h
    return 'el %d/%d a las %s' % (cuando.day, cuando.month, h)


def _leer_recordatorios():
    try:
        with open(RECORDATORIOS, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return []


def _guardar_recordatorios(lista):
    os.makedirs(NOTAS_DIR, exist_ok=True)
    limite = time.time() - 7 * 86400
    lista = [r for r in lista if not r.get('avisado') or r.get('cuando', 0) > limite]
    tmp = RECORDATORIOS + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(lista, f, ensure_ascii=False, indent=1)
    os.replace(tmp, RECORDATORIOS)


def agregar_recordatorio(texto, cuando):
    if not texto:
        return '¿Qué te recuerdo? Dime, por ejemplo: recuérdame llamar a Ana a las 5.'
    if cuando is None:
        return '¿A qué hora te recuerdo %s? Dime, por ejemplo: recuérdame %s a las 5.' % (texto, texto)
    lista = _leer_recordatorios()
    lista.append({'id': '%x' % int(time.time() * 1000), 'texto': texto, 'cuando': cuando.timestamp(),
                  'hora': '%d:%02d' % (cuando.hour, cuando.minute), 'creado': time.time(), 'avisado': False})
    _guardar_recordatorios(lista)
    return 'Listo, te recuerdo %s: %s.' % (_hora_dicha(cuando), texto.rstrip('.'))


def recordar(frase):
    return agregar_recordatorio(*parsear_recordatorio(frase))


def recordatorios_vencidos(ahora=None):
    ahora = ahora or time.time()
    return [r for r in _leer_recordatorios() if not r.get('avisado') and r.get('cuando', 0) <= ahora]


def marcar_avisado(id_):
    lista = _leer_recordatorios()
    for r in lista:
        if r.get('id') == id_:
            r['avisado'] = True
    _guardar_recordatorios(lista)


def listar_recordatorios():
    pend = sorted((r for r in _leer_recordatorios() if not r.get('avisado')), key=lambda r: r['cuando'])
    if not pend:
        return 'No tienes recordatorios pendientes.'
    partes = ['%s, %s' % (_hora_dicha(dt.datetime.fromtimestamp(r['cuando'])), r['texto']) for r in pend[:6]]
    return 'Tienes %d recordatorio%s: %s.' % (len(pend), '' if len(pend) == 1 else 's', '; '.join(partes))


def borrar_recordatorio(id_):
    _guardar_recordatorios([r for r in _leer_recordatorios() if r.get('id') != id_])


# ----------------------------------------------------------------- captura y bloqueo
def captura_pantalla():
    from PIL import ImageGrab
    caja = None
    if en_transmision():            # 29-10: transmitiendo, nunca la pantalla principal (solo la 2, si hay)
        caja = next((m[:4] for m in _monitores() if not m[4]), None)
        if caja is None:
            raise RuntimeError('transmision')
    os.makedirs(CAPTURAS, exist_ok=True)
    ruta = os.path.join(CAPTURAS, 'pantalla_%s.png' % time.strftime('%Y-%m-%d_%H-%M-%S'))
    ImageGrab.grab(bbox=caja, all_screens=True).save(ruta)
    return ruta


def captura():
    try:
        ruta = captura_pantalla()
    except RuntimeError as e:
        if str(e) == 'transmision':
            return 'Estás transmitiendo: no saco capturas de tu pantalla principal.'
        raise
    if en_transmision():
        return 'Estás transmitiendo, así que capturé solo la pantalla 2 (%s, carpeta capturas).' % \
            os.path.basename(ruta)
    return 'Listo, guardé la captura en la carpeta capturas de Claudia (%s).' % os.path.basename(ruta)


def bloquear_pc():
    ctypes.windll.user32.LockWorkStation()
    return 'PC bloqueado.'


# ----------------------------------------------------------------- Chat (solo mirar: nunca teclas ni clics)
CHAT_APP = r'shell:AppsFolder\com.tinyspeck.slackdesktop_8yrtsj140pw4g!Slack'
CHAT_PNG = os.path.join(BASE, 'tmp', 'chat.png')


def _exe_de_ventana(hwnd):
    import ctypes.wintypes as w
    u, k = ctypes.windll.user32, ctypes.windll.kernel32
    pid = w.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = k.OpenProcess(0x1000, False, pid.value)          # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ''
    try:
        buf, tam = ctypes.create_unicode_buffer(520), w.DWORD(520)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(tam)):
            return os.path.basename(buf.value).lower()
        return ''
    finally:
        k.CloseHandle(h)


def _ventana_chat(solo_visible=True):
    """hwnd de la ventana principal de Chat (proceso chat.exe con título "... - Chat"), o None."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    halladas = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        largo = u.GetWindowTextLengthW(hwnd)
        if largo and (u.IsWindowVisible(hwnd) or not solo_visible):
            buf = ctypes.create_unicode_buffer(largo + 1)
            u.GetWindowTextW(hwnd, buf, largo + 1)
            if 'slack' in buf.value.lower() and _exe_de_ventana(hwnd) == 'slack.exe':
                halladas.append(hwnd)
        return True
    u.EnumWindows(cada, 0)
    return halladas[0] if halladas else None


def _monitores():
    """[(izq, arriba, der, abajo, es_principal)] del área de trabajo de cada pantalla."""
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
            r = i.rcWork
            lista.append((r.left, r.top, r.right, r.bottom, bool(i.dwFlags & 1)))
        return True
    u.EnumDisplayMonitors(None, None, cada, 0)
    return lista


def _capturar_ventana(hwnd, ruta):
    """PrintWindow (PW_RENDERFULLCONTENT): sirve aunque otra ventana la tape. Si sale negra, copia la pantalla."""
    import ctypes.wintypes as w
    from PIL import Image, ImageGrab
    u, g = ctypes.windll.user32, ctypes.windll.gdi32
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    ancho, alto = r.right - r.left, r.bottom - r.top
    img = None
    if ancho > 50 and alto > 50:
        hdc_v = u.GetWindowDC(hwnd)
        hdc = g.CreateCompatibleDC(hdc_v)
        bmp = g.CreateCompatibleBitmap(hdc_v, ancho, alto)
        viejo = g.SelectObject(hdc, bmp)
        try:
            if u.PrintWindow(hwnd, hdc, 2):
                class BIH(ctypes.Structure):
                    _fields_ = [('biSize', w.DWORD), ('biWidth', w.LONG), ('biHeight', w.LONG), ('biPlanes', w.WORD),
                                ('biBitCount', w.WORD), ('biCompression', w.DWORD), ('biSizeImage', w.DWORD),
                                ('biXPelsPerMeter', w.LONG), ('biYPelsPerMeter', w.LONG), ('biClrUsed', w.DWORD),
                                ('biClrImportant', w.DWORD)]
                bih = BIH()
                bih.biSize, bih.biWidth, bih.biHeight = ctypes.sizeof(BIH), ancho, -alto
                bih.biPlanes, bih.biBitCount = 1, 32
                datos = ctypes.create_string_buffer(ancho * alto * 4)
                g.GetDIBits(hdc, bmp, 0, alto, datos, ctypes.byref(bih), 0)
                img = Image.frombuffer('RGB', (ancho, alto), datos, 'raw', 'BGRX', 0, 1)
                if img.convert('L').getextrema()[1] < 10:        # toda negra: PrintWindow no sirvió
                    img = None
        finally:
            g.SelectObject(hdc, viejo)
            g.DeleteObject(bmp)
            g.DeleteDC(hdc)
            u.ReleaseDC(hwnd, hdc_v)
    if img is None:
        img = ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom), all_screens=True)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    img.save(ruta)
    return ruta


def _chat_a_la_vista():
    """hwnd de Chat visible, en la segunda pantalla. Si ya está a la vista en la segunda pantalla (aunque otra
 ventana lo tape) no lo toca. Solo si está oculto en la bandeja lo abre con su acceso de Windows, y si está
 minimizado o en la pantalla principal lo lleva maximizado a la segunda. Devuelve (hwnd, se_movio)."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    hwnd = _ventana_chat()
    if not hwnd:
        os.startfile(CHAT_APP)                     # oculto en la bandeja (o cerrado): esto lo vuelve a mostrar
        fin = time.time() + 20
        while not hwnd and time.time() < fin:
            time.sleep(0.5)
            hwnd = _ventana_chat()
        if not hwnd:
            return None, False
        time.sleep(1.0)
    monitores = _monitores()
    secundaria = next((m for m in monitores if not m[4]), None) if len(monitores) > 1 else None
    if not secundaria:                               # una sola pantalla: queda donde está
        if u.IsIconic(hwnd):
            u.ShowWindow(hwnd, 9)
            return hwnd, True
        return hwnd, False
    izq, arr, der, aba, _ = secundaria
    r = w.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    cx, cy = (r.left + r.right) // 2, (r.top + r.bottom) // 2
    if not u.IsIconic(hwnd) and izq <= cx < der and arr <= cy < aba:
        return hwnd, False                           # ya está en la segunda pantalla: no se mueve
    u.ShowWindow(hwnd, 9)                            # SW_RESTORE (minimizada o maximizada en la principal)
    u.SetWindowPos(hwnd, 0, izq, arr, der - izq, aba - arr, 0x0004 | 0x0010)   # NOZORDER | NOACTIVATE
    u.ShowWindow(hwnd, 3)                            # SW_MAXIMIZE en esa pantalla (y ahí se queda)
    return hwnd, True


def _con_dpi_real(funcion):
    """Corre funcion() con coordenadas reales de las dos pantallas (solo en este hilo)."""
    u = ctypes.windll.user32
    viejo_dpi = None
    try:
        u.SetThreadDpiAwarenessContext.restype = ctypes.c_void_p
        u.SetThreadDpiAwarenessContext.argtypes = [ctypes.c_void_p]
        viejo_dpi = u.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    try:
        return funcion()
    finally:
        if viejo_dpi:
            try:
                u.SetThreadDpiAwarenessContext(ctypes.c_void_p(viejo_dpi))
            except Exception:
                pass


def chat_mostrar():
    """Deja Chat visible en la segunda pantalla. True si quedó a la vista."""
    return bool(_con_dpi_real(_chat_a_la_vista)[0])


def chat_captura(ruta=CHAT_PNG, espera=1.5):
    """Guarda una captura SOLO de la ventana de Chat (PrintWindow: sirve aunque otra ventana la tape) y devuelve la
 ruta, o None si Chat no apareció. Solo lo muestra/mueve si hace falta (ver _chat_a_la_vista).
 No envía teclas ni clics: nunca cambia de canal ni escribe."""
    def hacer():
        hwnd, se_movio = _chat_a_la_vista()
        if not hwnd:
            return None
        if se_movio:
            time.sleep(espera)                       # que Chat termine de dibujar
        return _capturar_ventana(hwnd, ruta)
    return _con_dpi_real(hacer)


# ----------------------------------------------------------------- ventanas entre pantallas (solo la API de Windows)
# "abre YouTube en la pantalla 2", "pasa YouTube a la otra pantalla", "mueve Discord a la pantalla 1", "pásate a la
# pantalla 2" (Claude: usa su opción "Pantalla de Claude"). Pantalla 1 = la principal de Windows; 2 = la otra.
# Nunca teclas ni clics: solo SetWindowPos / ShowWindow, y la app de YouTube se reconoce por su identificador de app.
# No confundir con pantallas() de abajo ("solo muestra la pantalla 2" cambia el modo de proyección de Windows).
PANTALLA_YOUTUBE = 'ultima'       # respaldo de config.json -> "pantalla_youtube": 1 | 2 | "ultima"
_PANTALLA_PEDIDA = {'p': None, 'hasta': 0.0}     # dicha en la orden: manda sobre la preferencia (una sola vez)
_NOMBRE_PANTALLA = {'principal': 'la pantalla 1', 'secundaria': 'la pantalla 2'}
UNA_PANTALLA = 'Solo hay una pantalla conectada, así que no hay otra pantalla adonde moverla.'
_NO_MOVER_CLASES = ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd')
_EXE_DE = {'discord': 'discord.exe', 'spotify': 'spotify.exe', 'steam': 'steamwebhelper.exe', 'chat': 'slack.exe',
           'explorador': 'explorer.exe', 'explorador de archivos': 'explorer.exe', 'archivos': 'explorer.exe',
           'terminal': 'windowsterminal.exe', 'word': 'winword.exe', 'excel': 'excel.exe', 'powerpoint': 'powerpnt.exe',
           'visual studio code': 'code.exe', 'vscode': 'code.exe', 'code': 'code.exe', 'kiro': 'kiro.exe',
           'bloc de notas': 'notepad.exe', 'notepad': 'notepad.exe', 'obs': 'obs64.exe', 'whatsapp': 'whatsapp.exe',
           'broadcast': 'nvidia broadcast.exe', 'nvidia broadcast': 'nvidia broadcast.exe'}
_NOMBRES_VENTANA = {'youtube': 'YouTube', 'video': 'el video', 'brave': 'Brave', 'discord': 'Discord',
                    'activa': 'la ventana', 'youtube music': 'YouTube Music'}


def _preferencia_yt():
    """config.json -> "pantalla_youtube" (se lee cada vez: sirve igual desde pc_cli y sin reiniciar)."""
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            v = json.load(f).get('pantalla_youtube', PANTALLA_YOUTUBE)
    except Exception:
        v = PANTALLA_YOUTUBE
    return str(v).strip().lower()


def _anotar_pantalla_yt(p):
    """Recuerda dónde quedó YouTube (para "pantalla_youtube": "ultima"). Con una sola pantalla no se anota."""
    if p in ('principal', 'secundaria'):
        try:
            if len(_monitores()) >= 2 and _leer_estado().get('pantalla_youtube_ultima') != p:
                _guardar_estado(pantalla_youtube_ultima=p)
        except Exception:
            pass


def pantalla_youtube_preferida(ref=None):
    """'principal' | 'secundaria' según "pantalla_youtube": 1, 2 o "ultima" (donde está la ventana ref de YouTube,
 o donde quedó la última vez; si nunca se anotó, la 2, como antes con "pantalla_claudia": 2)."""
    v = _preferencia_yt()
    if v in ('1', 'principal', 'primera'):
        return 'principal'
    if v in ('2', 'secundaria', 'segunda'):
        return 'secundaria'
    if ref:
        try:
            p = _pantalla_de(ref)
            if p:
                return p
        except Exception:
            pass
    return _leer_estado().get('pantalla_youtube_ultima') or 'secundaria'


def pedir_pantalla_youtube(p, segundos=30):
    """La próxima ventana de YouTube que se abra (en los próximos 30 s) va a 'principal' | 'secundaria' | 'otra'.
 None la olvida. Lo usa claudia.py con "abre YouTube en la pantalla 2"."""
    _PANTALLA_PEDIDA.update(p=p or None, hasta=time.time() + segundos if p else 0.0)


def _tomar_pantalla_pedida():
    p, hasta = _PANTALLA_PEDIDA['p'], _PANTALLA_PEDIDA['hasta']
    _PANTALLA_PEDIDA.update(p=None, hasta=0.0)
    p = p if p and time.time() < hasta else None
    if p is None and en_transmision() and len(_monitores()) >= 2:
        return 'secundaria'         # 29-10: transmitiendo, lo que se abre sin pantalla dicha va a la 2
    return p


def en_transmision():
    """29-10 (transmision.py): True si Claudia está en modo transmisión (archivo tmp\\transmision_estado.json, vale
 también para pc_cli de Claude). Transmitiendo: nada nuevo en la pantalla principal y sin capturas."""
    try:
        import transmision
        return transmision.activo_guardado()
    except Exception:
        return False


def _destino_yt(pedida=None, ref=None):
    """Pantalla para la app de YouTube: la dicha ('principal' | 'secundaria' | 'otra': la contraria de donde está
 YouTube ahora o estuvo la última vez) o, si no se dijo, la preferencia."""
    if pedida in ('principal', 'secundaria'):
        return pedida
    if pedida == 'otra':
        actual = (_pantalla_de(ref) if ref else None) or _leer_estado().get('pantalla_youtube_ultima') or \
            pantalla_youtube_preferida()
        return 'principal' if actual == 'secundaria' else 'secundaria'
    return pantalla_youtube_preferida(ref)


def _colocar_yt(hwnd, destino):
    """Maximiza la ventana de YouTube en esa pantalla (con una sola, en la principal) y anota dónde quedó. Brave a
 veces la reacomoda al terminar de cargar: se revisa otra vez a los 1,5 s, en otro hilo (no frena la respuesta)."""
    if destino == 'secundaria' and len(_monitores()) < 2:
        destino = 'principal'
    usada = _colocar(hwnd, destino)
    _anotar_pantalla_yt(usada or destino)

    def revisar():
        time.sleep(1.5)
        try:
            if _ventana_viva(hwnd) and (_pantalla_de(hwnd) != destino or not ctypes.windll.user32.IsZoomed(hwnd)):
                _colocar(hwnd, destino)
        except Exception:
            pass
    threading.Thread(target=revisar, daemon=True).start()
    return usada


def _info_monitor(hmon):
    import ctypes.wintypes as w

    class INFO(ctypes.Structure):
        _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
    i = INFO()
    i.cbSize = ctypes.sizeof(INFO)
    if not hmon or not ctypes.windll.user32.GetMonitorInfoW(ctypes.c_void_p(hmon), ctypes.byref(i)):
        return None
    m, t = i.rcMonitor, i.rcWork
    return {'completa': (m.left, m.top, m.right, m.bottom), 'trabajo': (t.left, t.top, t.right, t.bottom),
            'principal': bool(i.dwFlags & 1)}


def _pantallas_info():
    """Pantallas conectadas (EnumDisplayMonitors): la principal de Windows primero, después las otras."""
    import ctypes.wintypes as w
    lista = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HMONITOR, w.HDC, ctypes.POINTER(w.RECT), w.LPARAM)
    def cada(hmon, hdc, rect, _):
        i = _info_monitor(hmon)
        if i:
            lista.append(i)
        return True
    ctypes.windll.user32.EnumDisplayMonitors(None, None, cada, 0)
    lista.sort(key=lambda m: (not m['principal'], m['completa'][0], m['completa'][1]))
    return lista


def _monitor_de(hwnd):
    """La pantalla donde está la ventana (si está minimizada, donde vuelve al restaurarla), o None."""
    f = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint)(('MonitorFromWindow', ctypes.windll.user32))
    return _info_monitor(f(hwnd, 2))                                # MONITOR_DEFAULTTONEAREST


def _pantalla_de(hwnd):
    """'principal' | 'secundaria' | None."""
    m = _monitor_de(hwnd) if hwnd else None
    return None if m is None else ('principal' if m['principal'] else 'secundaria')


def _rect(hwnd):
    import ctypes.wintypes as w
    r = w.RECT()
    ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def _dentro(rect, area):
    cx, cy = (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2
    return area[0] <= cx < area[2] and area[1] <= cy < area[3]


def _llevar_a(hwnd, origen, mon):
    """Lleva la ventana a la pantalla mon respetando cómo estaba: maximizada (se restaura, se mueve y se vuelve a
 maximizar), en pantalla completa (vuelve a cubrir la pantalla entera) o normal (mismo tamaño y lugar relativo).
 Solo ShowWindow y SetWindowPos. True si quedó en esa pantalla."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32

    class LUGAR(ctypes.Structure):
        _fields_ = [('length', w.UINT), ('flags', w.UINT), ('showCmd', w.UINT), ('ptMinPosition', w.POINT),
                    ('ptMaxPosition', w.POINT), ('rcNormalPosition', w.RECT)]
    lugar = LUGAR()
    lugar.length = ctypes.sizeof(LUGAR)
    u.GetWindowPlacement(hwnd, ctypes.byref(lugar))
    minimizada = bool(u.IsIconic(hwnd))
    maximizada = bool(u.IsZoomed(hwnd)) or (minimizada and bool(lugar.flags & 2))     # WPF_RESTORETOMAXIMIZED
    r = _rect(hwnd)
    oc = origen['completa'] if origen else None
    # pantalla completa (video, F11): cubre la pantalla entera, también la barra de tareas
    completa = bool(oc) and not minimizada and r[0] <= oc[0] and r[1] <= oc[1] and r[2] >= oc[2] and r[3] >= oc[3] \
        and (not maximizada or origen['trabajo'] != oc)
    sin_foco = 0x0004 | 0x0010                                      # SWP_NOZORDER | SWP_NOACTIVATE
    if completa and not maximizada:
        x, y, x2, y2 = mon['completa']
        u.SetWindowPos(hwnd, 0, x, y, x2 - x, y2 - y, sin_foco)
    else:
        if minimizada or maximizada:
            u.ShowWindow(hwnd, 9)                                   # SW_RESTORE
            r = _rect(hwnd)
        ot, dt = (origen or mon)['trabajo'], mon['trabajo']
        ancho, alto = min(r[2] - r[0], dt[2] - dt[0]), min(r[3] - r[1], dt[3] - dt[1])
        x = dt[0] + max(0, min(r[0] - ot[0], dt[2] - dt[0] - ancho))
        y = dt[1] + max(0, min(r[1] - ot[1], dt[3] - dt[1] - alto))
        u.SetWindowPos(hwnd, 0, x, y, ancho, alto, sin_foco)
        if maximizada:
            u.ShowWindow(hwnd, 3)                                   # SW_MAXIMIZE, ya en la pantalla nueva
        if completa:
            x, y, x2, y2 = mon['completa']
            u.SetWindowPos(hwnd, 0, x, y, x2 - x, y2 - y, sin_foco)
    time.sleep(0.15)
    return _dentro(_rect(hwnd), mon['completa'])


def _clase(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    ctypes.windll.user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _escondida(hwnd):
    """Ventanas que Windows tiene "escondidas" (apps suspendidas): la API dice visibles, pero no se ven."""
    v = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v))   # DWMWA_CLOAKED
    except Exception:
        return False
    return bool(v.value)


def _ventanas_normales():
    """[(hwnd, título, exe)] de las ventanas de programas que se ven, de arriba hacia abajo. Sin el escritorio, la
 barra de tareas, ventanas de herramientas ni las de Claudia y Claude (python / electron)."""
    import ctypes.wintypes as w
    u = ctypes.windll.user32
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        if u.IsWindowVisible(hwnd) and u.GetWindowTextLengthW(hwnd) and not u.GetWindow(hwnd, 4) \
                and not (u.GetWindowLongW(hwnd, -20) & 0x80) and _clase(hwnd) not in _NO_MOVER_CLASES \
                and not _escondida(hwnd):                           # GW_OWNER, WS_EX_TOOLWINDOW
            exe = _exe_de_ventana(hwnd)
            if exe not in ('python.exe', 'pythonw.exe', 'electron.exe'):
                res.append((hwnd, _titulo(hwnd), exe))
        return True
    u.EnumWindows(cada, 0)
    return res


def _ventana_para(que):
    """(hwnd o None, nombre para decir) de la ventana que se quiere mover."""
    q = normalizar(que or '')
    nombre = _NOMBRES_VENTANA.get(q) or (q[:1].upper() + q[1:])
    grande = (_leer_estado().get('pantalla_completa') or {}).get('hwnd')
    grande = grande if _ventana_viva(grande) else None
    if q in ('youtube', 'video'):
        apps = [h for h, _ in ventanas_app_youtube()]
        if not apps and not youtube_en_app():           # navegador (24-10): la ventana de Brave con YouTube
            h_yt = _ventana_brave_yt()
            apps = [h_yt] if h_yt else []
        orden = ([grande] if grande else []) + apps if q == 'video' else apps + ([grande] if grande else [])
        return (orden[0] if orden else None), nombre
    if q == 'youtube music':
        return next((h for h, _ in _ventanas_de('brave.exe') if YTM_AUMID in _aumid_ventana(h).lower()), None), nombre
    if q in ('brave', 'navegador', 'internet'):
        for h, _ in _ventanas_de('brave.exe'):
            a = _aumid_ventana(h).lower()
            if h != grande and '_crx_' not in a and not any(p in a for p in PROPIO_AUMID):
                return h, 'Brave'
        return None, 'Brave'
    normales = _ventanas_normales()
    if q == 'activa':                       # la ventana activa; si es la burbuja o el escritorio, la de más arriba
        frente = _primer_plano()
        h = next((h for h, _, _ in normales if h == frente), None) or (normales[0][0] if normales else None)
        return h, nombre
    exe = _EXE_DE.get(q) or _EXE_DE.get(_limpio(q))
    if exe:
        return next((h for h, _, e in normales if e == exe), None), nombre
    clave = _limpio(q)
    if len(clave.replace(' ', '')) < 3:
        return None, nombre
    h = next((h for h, _, e in normales if e[:-4].replace(' ', '').startswith(clave.replace(' ', ''))), None) or \
        next((h for h, t, _ in normales if clave in normalizar(t)), None)
    return h, nombre


def mover_ventana(que, destino):
    """"Pasa YouTube / el video / Brave / Discord / esta ventana / <programa> a la pantalla 1 | 2 | la otra" -> frase.
 destino: 'principal' | 'secundaria' | 'otra' (alterna). Respeta maximizada y pantalla completa. Sin teclas."""
    return _con_dpi_real(lambda: _mover_ventana(que, destino))


def _mover_ventana(que, destino):
    mons = _pantallas_info()
    if len(mons) < 2:
        return UNA_PANTALLA
    hwnd, nombre = _ventana_para(que)
    if not hwnd:
        q_ = normalizar(que or '')
        if q_ not in ('youtube', 'video', 'activa', 'eso', 'brave', 'navegador', 'internet', 'youtube music', 'discord') \
                and not _EXE_DE.get(q_) and not _EXE_DE.get(_limpio(q_)):
            t = _mover_pestana_si_hay(q_, destino)          # 16-11: "pasa Mensajes a la otra pantalla" = su pestaña
            if t:
                return t
        if normalizar(que or '') in ('youtube', 'video'):
            return 'No veo YouTube abierto.'
        return 'No encuentro qué ventana mover.' if normalizar(que or '') == 'activa' else \
            'No encuentro %s abierto.' % nombre
    grande = (_leer_estado().get('pantalla_completa') or {})
    es_yt = es_ventana_app_youtube(hwnd) or grande.get('hwnd') == hwnd or normalizar(que or '') in ('youtube', 'video')
    origen = _monitor_de(hwnd)
    actual = None if origen is None else ('principal' if origen['principal'] else 'secundaria')
    if destino not in ('principal', 'secundaria'):
        destino = 'principal' if actual == 'secundaria' else 'secundaria'
    mon = mons[0] if destino == 'principal' else mons[1]
    donde = _NOMBRE_PANTALLA[destino]
    if actual == destino and not ctypes.windll.user32.IsIconic(hwnd):
        if es_yt:
            _anotar_pantalla_yt(destino)
        return '%s ya está en %s.' % (nombre[:1].upper() + nombre[1:], donde)
    ok = _llevar_a(hwnd, origen, mon) or _llevar_a(hwnd, _monitor_de(hwnd), mon)
    if not ok:
        return 'No pude mover %s; quedó donde estaba.' % nombre
    if es_yt:
        _anotar_pantalla_yt(destino)
        if grande.get('hwnd') == hwnd:
            _guardar_estado(pantalla_completa=dict(grande, pantalla=destino))
    return 'Listo, pasé %s a %s.' % (nombre, donde)


# --- frases: mover ventanas y a Claude entre pantallas, y "abre YouTube en la pantalla 2"
_DESTINO = (r'(?:la |el )?(?:(?:pantalla|monitor) (?:numero |n )?(?:1|uno|principal|primera|grande|2|dos|secundaria|segunda|'
            r'chica|pequena|de al lado|del lado|otra|otro)|(?:primera|primer|segunda|segundo|otra|otro) (?:pantalla|monitor))|'
            r'(?:la |el )(?:otra|otro)|(?:la |el )(?:1|2|uno|dos|principal|secundaria)')
_VERBO_MOVER = (r'pasa|pasame|pasala|pasalo|mueve|mueveme|muevela|muevelo|lleva|llevame|llevala|llevalo|manda|'
                r'mandame|mandala|mandalo|tira|tirame|tirala|tiralo|cambia|cambiame|cambiala|cambialo')
_VERBO_PONER = r'pon|ponme|ponla|ponlo|deja|dejame|dejala|dejalo'
_MOVER_A = re.compile(r'^(?:y |ahora |mejor )?(' + _VERBO_MOVER + '|' + _VERBO_PONER + r')\s+(?:(.+?)\s+)?'
                      r'(?:a|al|en|para|hacia|pa)\s+(' + _DESTINO + r')$')
_CAMBIA_DE = re.compile(r'^(?:y |ahora )?(?:' + _VERBO_MOVER + r')\s+(?:(.+?)\s+)?de (?:pantalla|monitor)$|'
                        r'^(?:y |ahora )?cambia de (?:pantalla|monitor)\s+(?:a |al )?(.+)$')
_CLAUDE_VERBO = (r'pasate|muevete|ponte|vete|anda|andate|cambiate|ven|quedate|cambiate')
_CLAUDE_A = re.compile(r'^(?:y |ahora )?(?:' + _CLAUDE_VERBO + r')\s+(?:a|al|en|para|hacia|pa)\s+(' + _DESTINO +
                     r'|(?:las )?dos pantallas|ambas pantallas|ambas)$|^(?:y )?cambiate de (?:pantalla|monitor)$')
_PANTALLA_DE_CLAUDE = re.compile(r'^(?:cambia|pon|pasa|mueve|deja)\s+(?:la )?pantalla de claude\s+(?:a|en)\s+(?:la |las )?'
                               r'(1|2|uno|dos|principal|secundaria|primera|segunda|otra|ambas|dos pantallas)$')
_NO_ES_MOVER = re.compile(r'\b(solo|solamente|unicamente|duplica\w*|extiend\w*|extender|proyect\w*|pantalla completa|'
                          r'en grande|captura|pantallazo|brillo|configuracion|bloquea\w*)\b')
_NO_ES_VENTANA = re.compile(r'\b(musica|cancion|canciones|volumen|pausa|foto|archivo|carpeta|nota|notas|recordatorio|'
                            r'todo|todas|todos|pantallas|modo|burbuja|letra|fondo)\b')


def _destino_dicho(d):
    if re.search(r'\b(1|uno|principal|primera|primer|grande)\b', d):
        return 'principal'
    if re.search(r'\b(2|dos|secundaria|segunda|segundo|chica|pequena)\b', d):
        return 'secundaria'
    return 'otra'


def _valor_claude(d):
    if re.search(r'\b(ambas|dos pantallas)\b', d):
        return 'ambas'
    return {'principal': '1', 'secundaria': '2'}.get(_destino_dicho(d), 'otra')


def _que_dicho(x, verbo):
    """Lo que se quiere mover -> 'claude' | 'youtube' | 'video' | 'youtube music' | 'brave' | 'discord' | 'activa' |
 'eso' (sin decir qué) | nombre de programa | None (no es mover una ventana)."""
    x = re.sub(r'^(?:a |al )', '', (x or '').strip()).strip()
    if not x or x in ('lo', 'la', 'eso', 'esto', 'aquello'):
        return 'eso'
    if re.search(r'\b(claude|avatar|claude)\b', x):
        return 'claude'
    if 'youtube music' in x:
        return 'youtube music'
    if re.search(r'\b(video|videito)\b', x):
        return 'video'
    if re.search(r'\byoutube\b', x):
        return None if re.match(r'^(pon|ponme)$', verbo) else 'youtube'      # "pon YouTube en la 2" = abrirlo ahí
    if re.search(r'\b(brave|navegador|internet)\b', x):
        return 'brave'
    if re.search(r'\bdiscord\b', x):
        return 'discord'
    if re.search(r'\b(ventana|esto|eso|esta|este)\b', x):
        return 'activa'
    if _NO_ES_VENTANA.search(x) or len(x.split()) > 4 or re.match(r'^(' + _VERBO_PONER + r')$', verbo):
        return None
    return _limpio(x) or None


def interpretar_ventana(n):
    """Frase normalizada -> ('mover_ventana', qué, 'principal' | 'secundaria' | 'otra') |
 ('avatar_pantalla', None, '1' | '2' | 'ambas' | 'otra') | None. qué: ver _que_dicho ('eso' = sin decir qué:
 quien llama decide si es YouTube o la ventana activa)."""
    n = re.sub(r'\s+(?:por favor|porfa|po)$', '', _PREFIJOS.sub('', (n or '').strip()))
    if not n or _NO_ES_MOVER.search(n):
        return None
    if interpretar_mover_pestana(n):
        return None                          # 16-11: "pasa esta pestaña a la otra pantalla" = la PESTAÑA (Brave)
    m = _PANTALLA_DE_CLAUDE.match(n)
    if m:
        return ('avatar_pantalla', None, _valor_claude(m.group(1)))
    m = _CLAUDE_A.match(n)
    if m:
        return ('avatar_pantalla', None, _valor_claude(m.group(1) or 'otra'))
    if re.match(r'^(?:' + _VERBO_MOVER + '|' + _VERBO_PONER + r')\s+(?:a |al )?(?:claude|avatar)\s+(?:a|en)\s+'
                r'(?:las dos pantallas|ambas pantallas|ambas)$', n):
        return ('avatar_pantalla', None, 'ambas')        # (antes que "las dos pantallas" = extender)
    m = _MOVER_A.match(n)
    if m:
        verbo, x, d = m.group(1), m.group(2), m.group(3)
        que = _que_dicho(x, verbo)
        if que is None or (que == 'eso' and not re.search(r'\b(pantalla|monitor)\b', d)):
            return None                      # "pasa a la otra" a secas puede ser la otra canción: no es una ventana
        if que == 'claude':
            return ('avatar_pantalla', None, _valor_claude(d))
        return ('mover_ventana', que, _destino_dicho(d))
    m = _CAMBIA_DE.match(n)
    if m:
        que = _que_dicho(m.group(1) or m.group(2), 'cambia')
        if que == 'claude':
            return ('avatar_pantalla', None, 'otra')
        return ('mover_ventana', que, 'otra') if que else None
    return None


# ----------------------------------------------------------------- mover PESTAÑAS de Brave entre pantallas (16-11)
# "deja la pestaña de YouTube en esta pantalla", "mueve la pestaña de Mensajes a la otra pantalla / a la 2 / a la
# principal", "pasa esta pestaña a la otra pantalla", "trae la pestaña de Kick acá". Con la extensión de Claude
# (acción mover_pestana: chrome.tabs.move a una ventana de Brave que ya esté en esa pantalla, o chrome.windows.create
# con la pestaña, maximizada). Nunca teclas ni mouse. "esta pantalla" = donde está el puntero del mouse (solo se LEE
# GetCursorPos; si no se puede, la principal); "la otra" = la que no tiene la pestaña; "la de Claude" = la pantalla
# del avatar (avatar3d\ajustes.json). Transmitiendo: nunca a la pantalla principal.
_VERBO_PESTANA = (r'deja|dejame|dejala|dejamela|pon|ponme|ponla|ponmela|pasa|pasame|pasala|pasamela|mueve|mueveme|'
                  r'muevela|muevemela|lleva|llevame|llevala|llevamela|manda|mandame|mandala|mandamela|tira|tirame|'
                  r'tirala|trae|traeme|traela|traemela|saca|sacame|sacala|cambia|cambiame|cambiala|coloca|colocame|'
                  r'colocala')
_AQUI_PANTALLA = (r'(?:esta|este|esa|ese) (?:pantalla|monitor)|aqui|aca|(?:la |el )?(?:pantalla|monitor) (?:donde|en (?:la|el)'
                  r' que) (?:estoy|miro|estoy mirando|tengo el mouse|esta el mouse)')
_CLAUDE_PANTALLA = (r'(?:la |el )?(?:pantalla|monitor) de (?:claude|la claude)|(?:la )?de claude|(?:la |el )?(?:pantalla|monitor) '
                  r'(?:donde|en (?:la|el) que) (?:esta|estas) (?:claude|tu)|(?:tu|la tuya|tu pantalla)')
_PREP_PESTANA = r'(?:a|al|en|para|hacia|pa|hasta)'
_MOVER_PESTANA_RE = None
NO_PRINCIPAL_TRANSMITIENDO = 'Estás transmitiendo la pantalla, así que no pongo nada en la pantalla principal.'


def _re_mover_pestana():
    global _MOVER_PESTANA_RE
    if _MOVER_PESTANA_RE is None:
        _MOVER_PESTANA_RE = re.compile(
            r'^(?:y |ahora |mejor |porfa |oye )*(' + _VERBO_PESTANA + r')\s+(.*?\b(?:pestanas?|tabs?)\b.*?)'
            r'(?:\s+' + _PREP_PESTANA + r')?\s+(' + _AQUI_PANTALLA + '|' + _CLAUDE_PANTALLA + '|' + _DESTINO + r')$')
    return _MOVER_PESTANA_RE


def interpretar_mover_pestana(n):
    """Frase normalizada -> ('mover_pestana', consulta, destino) o None. consulta: '' = la pestaña activa ("esta
 pestaña"), '*todas*' = la ventana de Brave entera, o lo dicho ("youtube", "mensajes"). destino: 'aqui' (la pantalla
 del mouse) | 'claude' | 'principal' | 'secundaria' | 'otra'. Solo lee la frase."""
    n = re.sub(r'\s+(?:por favor|porfa|po|porfis)$', '', (n or '').strip())
    n = re.sub(r'^(?:claude|claude|claudia)\b[\s,]*', '', n)
    if not n or not re.search(r'\b(pestanas?|tabs?)\b', n) or re.search(r'\bpantalla completa\b|' + _FULL, n):
        return None
    m = _re_mover_pestana().match(n)
    if not m:
        return None
    obj, d = m.group(2).strip(), m.group(3).strip()
    if re.match(r'^(?:a|al|hacia)\b', obj) or re.search(r'\b(nueva|nuevas|en blanco|incognito|privada)\b', obj):
        return None                       # "pasa a la pestaña 2" = ir a esa pestaña; "pon una pestaña nueva" = abrir
    if re.search(r'\b(todas|todos)\b', obj):
        q = '*todas*'
    else:
        q = re.sub(r'\b(?:pestanas?|tabs?)\b', ' ', obj, count=1)
        q = re.sub(r'\s+(?:de|en|del)\s+(?:brave|el navegador|navegador|internet)\s*$', ' ', q + ' ')
        anterior = None
        while anterior != q:
            anterior = q
            q = re.sub(r'^\s*(?:la|las|el|los|esta|esa|este|ese|mi|una|un|de|del|con|que dice|donde dice|donde esta|'
                       r'donde sale|que tiene)\s+', ' ', q + ' ').strip()
        q = re.sub(r'\s+', ' ', q).strip()
        if q in ('', 'actual', 'activa', 'abierta', 'que estoy viendo', 'que estoy mirando', 'donde estoy', 'que veo',
                 'esta', 'esa', 'misma'):
            q = ''
        if len(q.split()) > 6:
            return None
    if re.fullmatch(_AQUI_PANTALLA, d):
        destino = 'aqui'
    elif re.fullmatch(_CLAUDE_PANTALLA, d):
        destino = 'claude'
    else:
        destino = _destino_dicho(d)
    return ('mover_pestana', q, destino)


def _pantalla_cursor():
    """'principal' | 'secundaria' | None: la pantalla donde está el puntero del mouse (solo LEE GetCursorPos)."""
    def leer():
        import ctypes.wintypes as w
        u = ctypes.windll.user32
        pt = w.POINT()
        if not u.GetCursorPos(ctypes.byref(pt)):
            return None
        f = ctypes.WINFUNCTYPE(ctypes.c_void_p, w.POINT, ctypes.c_uint)(('MonitorFromPoint', u))
        m = _info_monitor(f(pt, 2))                                 # MONITOR_DEFAULTTONEAREST
        return None if m is None else ('principal' if m['principal'] else 'secundaria')
    try:
        return _con_dpi_real(leer)
    except Exception:
        return None


def _pantalla_claude():
    """La pantalla del avatar (avatar3d\\ajustes.json "pantalla": '1' -> principal; '2' o 'ambas' -> secundaria)."""
    try:
        with open(os.path.join(BASE, 'avatar3d', 'ajustes.json'), encoding='utf-8') as f:
            v = str(json.load(f).get('pantalla') or '2')
    except Exception:
        v = '2'
    return 'principal' if v == '1' else 'secundaria'


def destino_pestana(destino):
    """'aqui' | 'claude' | 'principal' | 'secundaria' | 'otra' -> 'principal' | 'secundaria' | 'otra'."""
    if destino == 'aqui':
        return _pantalla_cursor() or 'principal'
    if destino == 'claude':
        return _pantalla_claude()
    return destino if destino in ('principal', 'secundaria') else 'otra'


def _elegir_pestana_ext(consulta, ps):
    """Como elegir_pestana, sobre la lista de la extensión (con id). Si no calza por título, prueba título + sitio
 ("mensajes" -> mail.google.com). Entre varias que calzan, si solo una está activa en su ventana, esa."""
    ps = [dict(p, titulo=p.get('titulo') or '') for p in ps or [] if re.match(r'^https?:', p.get('url') or '')]
    tipo, r = elegir_pestana(consulta, ps)
    if tipo == 'ninguna':
        try:
            import brave_seguridad as seg_
            ps2 = [dict(p, titulo='%s %s' % (p['titulo'], seg_.host_de(p.get('url') or '').replace('.', ' '))) for p in ps]
        except Exception:
            ps2 = []
        tipo, r = elegir_pestana(consulta, ps2) if ps2 else ('ninguna', None)
        por_id = {p.get('id'): p for p in ps}
        if isinstance(r, list):
            r = [por_id.get(p.get('id'), p) for p in r]
        elif isinstance(r, dict):
            r = por_id.get(r.get('id'), r)
    if tipo == 'varias':
        activas = [p for p in r if p.get('activa')]
        if len(activas) == 1:
            return ('una', activas[0])
    return tipo, r


def _hacer_mover_pestana(p, destino, nombre=''):
    """Mueve la pestaña p (dict de la extensión; None = la activa) a destino ya resuelto -> frase."""
    ext = _ext()
    if ext is None:
        return 'Para mover pestañas necesito la extensión de Claude en Brave, y no responde.'
    transmitiendo = en_transmision()
    if transmitiendo and destino == 'principal':
        return NO_PRINCIPAL_TRANSMITIENDO
    r = ext.mover_pestana((p or {}).get('id'), destino, no_principal=transmitiendo)
    titulo = _hablable(_corto((r.get('pestana') or {}).get('titulo') or (p or {}).get('titulo') or '', 40))
    nombre = ('la pestaña de %s' % nombre) if nombre else ('la pestaña %s' % titulo if titulo else 'la pestaña')
    if r.get('ok'):
        donde = _NOMBRE_PANTALLA.get(r.get('pantalla'), 'la otra pantalla')
        if r.get('modo') == 'ya_estaba':
            return '%s ya está en %s; te la dejé al frente.' % (nombre[:1].upper() + nombre[1:], donde)
        return 'Listo, dejé %s en %s.' % (nombre, donde)
    e = r.get('error')
    if e == 'una_pantalla':
        return 'Solo hay una pantalla conectada, así que no hay otra pantalla adonde mover la pestaña.'
    if e == 'transmision':
        return NO_PRINCIPAL_TRANSMITIENDO
    if e == 'prohibido':
        return 'Esa pestaña es una página interna de Brave; esas no las muevo.'
    if e == 'sin_pestana':
        return 'Esa pestaña ya no está abierta.'
    if e == 'accion_desconocida':
        return 'La extensión de Brave todavía no sabe mover pestañas: se pone al día sola cuando reinicies Claudia.'
    if e in ('no_conectado', 'apagado', 'sin_respuesta'):
        return 'Para mover pestañas necesito la extensión de Claude en Brave, y no responde.'
    return 'No pude mover %s.' % nombre


def mover_pestana(consulta='', destino='otra'):
    """"Deja la pestaña X en esta pantalla" -> {'texto'} o {'texto', 'pendiente': ('mover'|'mover_elegir', datos)}.
 consulta '' = la pestaña activa; '*todas*' = la ventana de Brave entera (mover_ventana)."""
    destino = destino_pestana(destino)
    transmitiendo = en_transmision()
    if transmitiendo and destino == 'principal':
        return {'texto': NO_PRINCIPAL_TRANSMITIENDO}
    if consulta == '*todas*':
        if transmitiendo and destino == 'otra':
            destino = 'secundaria'
        return {'texto': mover_ventana('brave', destino)}
    ext = _ext()
    if ext is None or not ext.disponible():
        return {'texto': 'Para mover pestañas necesito la extensión de Claude en Brave, y no responde. Sin ella no '
                         'puedo, porque no uso el teclado ni el mouse.'}
    if not consulta:
        return {'texto': _hacer_mover_pestana(None, destino)}
    ps = ext.lista_pestanas()
    if ps is None:
        return {'texto': 'No pude leer las pestañas de Brave.'}
    tipo, r = _elegir_pestana_ext(consulta, ps)
    q = _limpiar_consulta(consulta)
    if tipo == 'una':
        return {'texto': _hacer_mover_pestana(r, destino, q)}
    if tipo == 'dudosa':
        return {'texto': '¿Muevo la de %s?' % _hablable(_corto(r['titulo'])),
                'pendiente': ('mover', {'ps': [r], 'destino': destino})}
    if tipo == 'varias':
        nombres = ['la %s, %s' % (_ORD_HABLADO[k] if k < len(_ORD_HABLADO) else str(k + 1),
                                  _hablable(_corto(p['titulo'], 40))) for k, p in enumerate(r[:5])]
        return {'texto': 'Hay %d pestañas de %s: %s. ¿Cuál muevo?' % (len(r), q, '; '.join(nombres)),
                'pendiente': ('mover_elegir', {'ps': r[:6], 'destino': destino})}
    return {'texto': 'No encontré una pestaña de %s.' % q}


def _responder_mover(tipo, datos, n):
    """Respuestas a "¿Muevo la de X?" y "¿Cuál muevo?" -> (texto, None) o None si no era respuesta."""
    si = si_no.si(n, r'si|sip|dale|hazlo|muevela|esa|esa misma|correcto|claro|obvio|de una', corto=r'ya|ok|okey|bueno|eso')
    no = si_no.no(n, r'no|nop|ninguna|nada|mejor no|cancela|deja|dejala|esa no')
    ps, destino = datos.get('ps') or [], datos.get('destino') or 'otra'
    if no:
        return 'Ok, no muevo ninguna.', None
    if tipo == 'mover':
        return (_hacer_mover_pestana(ps[0], destino), None) if si and ps else None
    for k, o in enumerate(('primer', 'segund', 'tercer', 'cuart', 'quint', 'sext')):
        if re.search(r'\b%s[oa]?\b' % o, n) and k < len(ps):
            return _hacer_mover_pestana(ps[k], destino), None
    if re.search(r'\bultima\b', n) and ps:
        return _hacer_mover_pestana(ps[-1], destino), None
    m = re.search(r'\b(?:la|el) (?:de |del |que dice )?(.+)$', n)
    if m:
        elegidas = [p for p in ps if m.group(1) in normalizar(p['titulo'])]
        if len(elegidas) == 1:
            return _hacer_mover_pestana(elegidas[0], destino), None
    return None


def _mover_pestana_si_hay(que, destino):
    """"Pasa Mensajes a la otra pantalla" sin una ventana llamada así: si hay UNA pestaña de Brave que calza, la mueve
 (con la extensión). None si no (sigue el "No encuentro X abierto" de siempre)."""
    ext = _ext()
    if ext is None or not que or len(_limpio(que).replace(' ', '')) < 3:
        return None
    try:
        if not ext.disponible():
            return None
        tipo, r = _elegir_pestana_ext(que, ext.lista_pestanas() or [])
    except Exception:
        return None
    if tipo != 'una':
        return None
    destino = destino_pestana(destino)
    if en_transmision() and destino == 'principal':
        return NO_PRINCIPAL_TRANSMITIENDO
    return _hacer_mover_pestana(r, destino, _limpiar_consulta(que))


_EN_PANTALLA_FIN = re.compile(r'^(.+?)[\s,]+(?:en|a|para)\s+(' + _DESTINO + r')$')
_EN_PANTALLA_INICIO = re.compile(r'^(?:en|a)\s+(' + _DESTINO + r')[\s,]+(.+)$')


def separar_pantalla(n):
    """"abre YouTube en la pantalla 2" -> ('abre youtube', 'secundaria'); "pon X en YouTube en la otra pantalla" ->
 ('pon x en youtube', 'otra'); "pon el 3er video en la pantalla principal" -> ('pon el 3er video', 'principal').
 Solo órdenes de YouTube; si no, (n, None). No abre nada (eso lo hace quien llama, con pedir_pantalla_youtube)."""
    n = (n or '').strip()
    if not n or _NO_ES_MOVER.search(n):
        return n, None
    m = _EN_PANTALLA_FIN.match(n)
    resto, d = (m.group(1), m.group(2)) if m else (None, None)
    if not m:
        m = _EN_PANTALLA_INICIO.match(n)
        resto, d = (m.group(2), m.group(1)) if m else (None, None)
    if not resto or not re.search(r'\b(pantalla|monitor)\b', d):
        return n, None
    # 24-10: también "abre Kick / la carpeta descargas / Discord / YouTube Music en la pantalla 2" (páginas, carpetas
    # y programas; la ventana se lleva ahí al abrirla, ver _mostrar). Los juegos no.
    if re.match(r'^(?:y )?(?:abre|abreme|abrir|entra|entrar|ve|anda|llevame|metete|muestrame|inicia|iniciar|lanza|'
                r'ejecuta)\s', resto) and not re.search(r'\b(youtube|videos?)\b', resto.replace('youtube music', '')):
        try:
            orden = interpretar(resto)
        except Exception:
            orden = None
        if orden and orden[0] in ('pagina', 'carpeta', 'abrir'):
            return resto, _destino_dicho(d)
    if 'youtube music' in resto:
        return n, None
    if not (re.search(r'\b(youtube|videos?|resultados?|mix|playlist)\b', resto) or interpretar_seguimiento_yt(resto)):
        return n, None
    if re.match(r'^(?:y )?(?:pon|ponme|abre|abreme|abrir|muestra|muestrame)\s+(?:el |la app de )?youtube$', resto):
        resto = 'abre youtube'              # "pon YouTube" a secas sería una canción: es abrir la app
    return resto, _destino_dicho(d)


# ----------------------------------------------------------------- pantallas
MODOS_PANTALLA = {'solo_principal': (1, '/internal', 'solo la pantalla principal'),
                  'duplicar': (2, '/clone', 'las pantallas duplicadas'),
                  'extender': (4, '/extend', 'las dos pantallas extendidas'),
                  'solo_secundaria': (8, '/external', 'solo la segunda pantalla')}
_TOPO_A_MODO = {v[0]: k for k, v in MODOS_PANTALLA.items()}


def _leer_estado():
    try:
        with open(ESTADO, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar_estado(**cambios):
    d = _leer_estado()
    for k, v in cambios.items():
        if v is None:
            d.pop(k, None)
        else:
            d[k] = v
    tmp = ESTADO + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, ESTADO)


def cantidad_pantallas():
    return ctypes.windll.user32.GetSystemMetrics(80)          # SM_CMONITORS


def modo_pantallas():
    """'extender', 'duplicar', 'solo_principal' o 'solo_secundaria' (según Windows), o None."""
    u = ctypes.windll.user32
    np_, nm = ctypes.c_uint32(), ctypes.c_uint32()
    if u.GetDisplayConfigBufferSizes(4, ctypes.byref(np_), ctypes.byref(nm)) != 0:     # QDC_DATABASE_CURRENT
        return None
    caminos = (ctypes.c_byte * (72 * max(1, np_.value)))()
    modos = (ctypes.c_byte * (64 * max(1, nm.value)))()
    topo = ctypes.c_uint32()
    if u.QueryDisplayConfig(4, ctypes.byref(np_), caminos, ctypes.byref(nm), modos, ctypes.byref(topo)) != 0:
        return None
    return _TOPO_A_MODO.get(topo.value)


def _aplicar_pantallas(modo):
    flag, arg, _ = MODOS_PANTALLA[modo]
    r = ctypes.windll.user32.SetDisplayConfig(0, None, 0, None, 0x80 | flag)    # SDC_APPLY | SDC_TOPOLOGY_*
    if r != 0:                                                                   # respaldo: DisplaySwitch
        subprocess.run([r'C:\Windows\System32\DisplaySwitch.exe', arg], timeout=15, creationflags=SIN_VENTANA)
    ok = False
    for _ in range(20):
        time.sleep(0.25)
        if modo_pantallas() == modo:
            ok = True
            break
    ok = ok or modo_pantallas() == modo
    # 29-11 (_antes_barra): Windows recrea la barra al cambiar las pantallas y le quita el "ocultar
    # automáticamente"; si el usuario la quiere oculta, barra.py la vuelve a ocultar (a los 2, 5 y 10 s, hilo aparte)
    try:
        import barra
        barra.reocultar_tras_cambio()
    except Exception:
        pass
    return ok


def pantallas(modo, segundos_revertir=None):
    """Cambia el modo de pantallas. Con segundos_revertir deja un cambio 'a prueba': si nadie llama a
 confirmar_pantallas() antes de ese plazo, vigilar_pantallas() vuelve solo al modo anterior.
 Devuelve (cambió: bool, texto)."""
    if modo not in MODOS_PANTALLA:
        return False, 'No conozco ese modo de pantallas.'
    anterior = modo_pantallas()
    if anterior == modo:
        return False, 'Ya tienes %s.' % MODOS_PANTALLA[modo][2]
    if anterior:
        _guardar_estado(pantallas_anterior=anterior)
    if segundos_revertir and anterior:
        _guardar_estado(pantallas_pendiente={'hasta': time.time() + segundos_revertir, 'volver_a': anterior})
    if not _aplicar_pantallas(modo):
        if anterior:
            _aplicar_pantallas(anterior)
        _guardar_estado(pantallas_pendiente=None)
        return False, 'No pude cambiar las pantallas; quedaron como estaban.'
    return True, 'Listo, dejé %s.' % MODOS_PANTALLA[modo][2]


def plazo_pantallas(segundos):
    """Reinicia el plazo de prueba (por ejemplo, cuando Claude termina de preguntar '¿Lo dejo así?')."""
    p = _leer_estado().get('pantallas_pendiente')
    if p:
        p['hasta'] = time.time() + segundos
        _guardar_estado(pantallas_pendiente=p)


def pantallas_pendiente():
    return _leer_estado().get('pantallas_pendiente')


def confirmar_pantallas():
    _guardar_estado(pantallas_pendiente=None)
    return 'Listo, lo dejo así.'


def volver_pantallas():
    d = _leer_estado()
    volver = (d.get('pantallas_pendiente') or {}).get('volver_a') or d.get('pantallas_anterior')
    _guardar_estado(pantallas_pendiente=None)
    if not volver:
        return 'No sé cómo estaban antes; si quieres di: extiende las pantallas.'
    if modo_pantallas() == volver:
        return 'Las pantallas ya están como antes.'
    ok = _aplicar_pantallas(volver)
    return ('Volví como estaba: %s.' % MODOS_PANTALLA[volver][2]) if ok else 'No pude volver al modo anterior.'


def vigilar_pantallas(cada=0.5):
    """Espera hasta que se confirme o venza el plazo. True si revirtió solo."""
    while True:
        p = pantallas_pendiente()
        if not p:
            return False
        if time.time() >= p.get('hasta', 0):
            _guardar_estado(pantallas_pendiente=None)
            if modo_pantallas() != p['volver_a']:
                _aplicar_pantallas(p['volver_a'])
            return True
        time.sleep(cada)


# ----------------------------------------------------------------- modos de lugar (11-11)
# "Modo escritorio" = las dos pantallas extendidas + el sonido de Windows por los audífonos.
# "Modo acostado" = solo la segunda pantalla + el sonido de Windows por la tele.
# La salida se busca por su APODO (config "salidas_apodos": samsung=tele, "altavoces realtek"=audífonos); se puede
# cambiar con config "modo_escritorio_salida" / "modo_acostado_salida". La voz de Claude (config "salida") no se toca.
MODOS_LUGAR = {'escritorio': ('extender', 'audífonos', 'dos pantallas'),
               'acostado': ('solo_secundaria', 'tele', 'solo la segunda pantalla')}
_ML_RELLENO = r'(?:(?:oye|hola|ya|bueno|ok|okey|y|eh|ah|claude|claudio|claudia|claude|claude|porfa|por favor|amor|' \
              r'linda|ahora|listo|vale|dale)\s+)*'
_ML_VERBO = r'(?:(?:pon(?:me|lo)?|ponte|activa(?:me)?|cambia(?:te)?|pasa(?:te)?|pasemos|entra|deja(?:me)?|' \
            r'quiero|usa|vamos|inicia)\s+(?:(?:en|a|al)\s+)?)?'
_ML_FIN = r'(?:\s+(?:claude|porfa|por favor|po|ahora|ya|gracias|todo|completo|entero))*$'   # 20-11: "Modo acostado. Todo."
_ML_ESCRITORIO = re.compile(
    r'^' + _ML_RELLENO + r'(?:' + _ML_VERBO + r'(?:el\s+)?modo\s+(?:de\s+)?escritorio|'
    r'(?:ya\s+)?(?:estoy|volvi|llegue)\s+(?:en|al|a)\s+(?:el\s+|mi\s+)?escritorio)' + _ML_FIN)
_ML_ACOSTADO = re.compile(
    r'^' + _ML_RELLENO + r'(?:' + _ML_VERBO + r'(?:el\s+)?modo\s+(?:de\s+)?(?:acostad[oa]|a\s?costad[oa]|acostar(?:se|me)?|'
    r'cama)|(?:ya\s+)?me\s+(?:voy|fui)\s+a\s+acostar|(?:ya\s+)?estoy\s+acostad[oa]|(?:ya\s+)?me\s+acoste|'
    # 20-11 (_antes_conversacional): "hora de acostarse" (el intérprete lo tomó como "apágate") y "acostarse" solo
    r'(?:(?:ya\s+)?(?:es\s+)?(?:hora\s+de\s+|a\s+))?a\s?costar(?:se|me|nos))' + _ML_FIN)


def interpretar_modo_lugar(texto):
    """'escritorio' | 'acostado' | None. Solo frases cortas y completas ("modo escritorio", "pon el modo acostado",
 "me voy a acostar"); "me voy a dormir" / "buenas noches" siguen siendo la rutina de la noche."""
    n = ' '.join(normalizar(texto or '').split())
    if not n or len(n.split()) > 9:
        return None
    if _ML_ESCRITORIO.match(n):
        return 'escritorio'
    if _ML_ACOSTADO.match(n):
        return 'acostado'
    return None


def _salida_por_apodo(apodo, apodos):
    """Pone la salida predeterminada de Windows (la de todo el PC) en la que tiene ese apodo.
 Devuelve (ok, nombre para decir)."""
    import salida_pc
    salidas = salida_pc.poner_apodos(salida_pc.listar(), apodos or {})
    elegida = salida_pc.elegir(apodo, salidas)
    if not elegida:
        return False, salida_pc.con_articulo(apodo)
    nombre = salida_pc.nombre_para_decir(elegida)
    if not elegida.get('actual'):
        salida_pc.cambiar(elegida['id'])
    return True, nombre


def modo_lugar(cual, apodos=None, salida=None):
    """Aplica "modo escritorio" o "modo acostado": pantallas + salida de audio de Windows. Si una parte falla, la otra
 igual se hace. Devuelve (pantallas_ok, audio_ok, texto corto para decir)."""
    if cual not in MODOS_LUGAR:
        return False, False, 'No conozco ese modo.'
    modo_pant, apodo_def, txt_pant = MODOS_LUGAR[cual]
    apodo = salida or apodo_def
    try:
        cambio, texto = pantallas(modo_pant)
        ok_p = bool(cambio) or str(texto).startswith('Ya tienes')
    except Exception:
        ok_p = False
    try:
        ok_a, nombre = _salida_por_apodo(apodo, apodos)
    except Exception:
        ok_a, nombre = False, apodo
        try:
            import salida_pc
            nombre = salida_pc.con_articulo(apodo)
        except Exception:
            pass
    if ok_p and ok_a:
        return True, True, 'Listo, modo %s: %s y %s.' % (cual, txt_pant, nombre)
    if ok_p:
        return True, False, 'Modo %s: dejé %s, pero no pude pasar el audio a %s.' % (cual, txt_pant, nombre)
    if ok_a:
        return False, True, 'Modo %s: el audio ya va por %s, pero no pude cambiar las pantallas.' % (cual, nombre)
    return False, False, 'No pude poner el modo %s: fallaron las pantallas y el audio.' % cual


# ----------------------------------------------------------------- frases en español -> acción
_PREFIJOS = re.compile(r'^(?:(?:por favor|oye|puedes|podrias|me puedes|me podrias|quiero que|necesito que|ahora)\s+)+')
_PREFIJOS_ORIG = re.compile(r'^[\W_]*(?:(?:por favor|oye|puedes|podr[ií]as|me puedes|me podr[ií]as|quiero que|'
                            r'necesito que|ahora)[\s,]+)+', re.I)
_ANOTAR = re.compile(r'^[\W_]*(?:an[oó]ta(?:me|lo)?|ap[uú]nta(?:me|lo)?|t[oó]ma(?:me)?\s+(?:una\s+)?nota|'
                     r'agrega\s+a\s+(?:mis|las)\s+notas|guarda\s+(?:una\s+nota|en\s+(?:mis|las)\s+notas))\b'
                     r'[\s,:;.\-]*(?:(?:de\s+que|que|de|esto)\b[\s,:;.\-]*)?(.*)$', re.I | re.S)
_RECORDAR = re.compile(r'^[\W_]*(?:recu[eé]rdame|recordarme|av[ií]same|recu[eé]rdale\s+a\s+(?:mi|m[ií]))\b[\s,:]*(.*)$',
                       re.I | re.S)
_NOMBRES = re.compile(r'^[\W_]*(?:(?:oye|hey|ey|hola)\W+)?(?:claude|claudio|claudia)\b[\s,.!?¡¿:;-]*', re.I)


# "la página que estás nombrando", "ese video", "el que se muestra en pantalla": se refiere a algo anterior o a la
# pantalla, no es un nombre que buscar (eso lo resuelve Claude, que tiene el contexto y puede mirar la pantalla)
_REFERENCIA = re.compile(r'^(?:que |esa\b|ese\b|eso\b|esta\b|este\b|la que |lo que |el que |la misma\b|el mismo\b)|'
                         r'\b(?:que se (?:muestra|ve)|que (?:esta|aparece|sale)s? en (?:la )?pantalla|'
                         r'(?:de|en) (?:la )?pantalla|que (?:estas|estabas) (?:nombrando|diciendo)|que dijiste|'
                         r'que nombraste|que mencionaste)\b')


# --- canales de YouTube por nombre (26-10, canales_yt.py): "abre el canal de CanalDeEjemplo", "coloca el canal de X en
# YouTube", "busca el canal de X en youtube" (lo que devuelve el intérprete), "pon el último video de X", "abre los
# videos de X". Busca CANALES (no videos) con nombre difuso y fonético; si duda pregunta "¿Abro el canal X?".
_VERBO_CANAL = (r'^(?:y |mejor |ahora )?(?:abre|abreme|abrir|pon|ponme|ponle|coloca|colocame|coloque|ve|vamos|anda|'
                r'llevame|muestrame|entra|entrar|metete|busca|buscame|buscar|ir|quiero ver|mira)\s+(?:a |al |en )?')
_CANAL_OTRA_WEB = r'(?:kick|twitch|tiktok|instagram|x|twitter|facebook|discord|telegram|whatsapp|chat|television|tv)'
_NO_ES_CANAL = re.compile(r'^(?:ese|este|esa|esta|aquel|aquella|eso|el|la|los|un|una|mi|su|tu)?\s*(?:video|videos|lista|'
                          r'busqueda|resultados?|pantalla|canal|youtuber|tipo|youtube|ahi|aqui|arriba|abajo|antes|'
                          r'nvidia|musica)\b|^(?:ese|este|esa|esta|aquel|aquella|eso)\b')


def interpretar_canal(n):
    """Frase normalizada -> ('canal' | 'canal_videos' | 'canal_ultimo', nombre dicho) o None."""
    n = re.sub(r'\s+(?:por favor|porfa)$', '', n or '').strip()
    # 03-12 noche: "en YouTube pon el último video de Farfadox" (YouTube al comienzo; antes se iba a Claude)
    n = re.sub(r'^(?:(?:en|de|por) )?(?:youtube|you tube|yutub) (?=(?:y |mejor |ahora )?(?:abre|abreme|pon|ponme|'
               r'ponle|coloca|colocame|busca|buscame|muestrame)\b)', '', n)
    m = re.match(_VERBO_CANAL + r'(?:el |su |un )?canal\s+(?:de youtube\s+|en youtube\s+)?(?:de |del |de la |de los )?'
                 r'(.+?)(?:\s+(?:en|de)\s+(youtube|' + _CANAL_OTRA_WEB + r'))?$', n)
    if m:
        if m.group(2) and m.group(2) != 'youtube':
            return None                                  # "el canal de xqc en kick": página (pc.abrir_pagina)
        nombre = m.group(1).strip()
        if _NO_ES_CANAL.search(nombre) or _REFERENCIA.search(nombre) or len(nombre) < 2:
            return None
        return ('canal', nombre)
    m = re.match(_VERBO_CANAL + r'(?:el |su )?(?:(?:ultimo|mas nuevo|nuevo|mas reciente) video|video (?:mas nuevo|'
                 r'mas reciente|nuevo))\s+(?:de |del |que subio )'
                 r'(?:canal de )?(.+?)(?:\s+en youtube)?$', n)
    if m and not _NO_ES_CANAL.search(m.group(1)) and not _REFERENCIA.search(m.group(1)):
        return ('canal_ultimo', m.group(1).strip())
    m = re.match(_VERBO_CANAL + r'(?:los|sus) (?:ultimos )?videos\s+(?:de |del )(?:canal de )?(.+?)(?:\s+en youtube)?$', n)
    if m and not _NO_ES_CANAL.search(m.group(1)) and not _REFERENCIA.search(m.group(1)):
        return ('canal_videos', m.group(1).strip())
    return None


def interpretar_kick(n):
    """30-10 (kick_videos.py): "en Kick pon a Farfadox, dedsafio 4 día 20", "pon el directo de X en Kick", "abre el
 canal de X en Kick", y "busca X" hasta 3 min después de abrir Kick -> ('kick', pedido) o None. Sin red."""
    try:
        kick_videos = None
        p = kick_videos.entender(n, recien=recien_abierto(kick_videos.RECIEN_SEGUNDOS))
    except Exception:
        return None
    return ('kick', p) if p else None


def abrir_kick(pedido):
    """Orden 'kick': retirado en la copia pública."""
    return 'Eso no está disponible.'


def interpretar_streaming(n):
    """02-12 (streaming.py): "pon Mashle en Crunchyroll", "pon el capítulo 3 de X en Netflix", "pon el anime X",
 "sigue viendo X" (ya vista) -> ('streaming', pedido) o None. Sin red. Kick sigue en interpretar_kick."""
    try:
        import streaming
        p = streaming.entender(n)
    except Exception:
        return None
    return ('streaming', p) if p else None


def abrir_streaming(pedido):
    """Orden 'streaming': busca la serie en el sitio y la pone (extensión de Brave). Devuelve la frase."""
    import streaming
    return streaming.pedir(pedido)


def _recordar_youtube(nombre):
    """03-12 noche (plataforma_creador.py): pidió los videos de un creador de Kick conocido en YouTube -> se recuerda
 YouTube para él ("el último video de X" sin decir dónde ya no va a Kick)."""
    try:
        kick_videos = None
        import plataforma_creador
        c = kick_videos.buscar_aprendido(nombre)
        if c:
            plataforma_creador.recordar(c.get('slug') or nombre, 'youtube')
    except Exception:
        pass


def abrir_canal_youtube(nombre, pestana=''):
    """Orden 'canal': abre el canal de YouTube por nombre dicho (canales_yt.pedir). Devuelve la frase."""
    import canales_yt
    return canales_yt.pedir(nombre, pestana)


def interpretar(texto):
    """Frase dicha -> (acción, argumento) o None si no es un comando del PC.
 Acciones: juego, juegos, abrir, carpeta, youtube, youtube_buscar, anotar, leer_notas, borrar_nota,
 recordar, recordatorios, captura, bloquear, pantallas, pantallas_volver."""
    orig = _PREFIJOS_ORIG.sub('', _NOMBRES.sub('', texto or '')).strip()
    n = _PREFIJOS.sub('', normalizar(orig)).strip()
    n = re.sub(r'\s+(?:por favor|porfa)$', '', n)
    if not n:
        return None

    # --- pantallas
    if re.match(r'^(?:vuelve|volver|deja|dejalas?|ponlas?|devuelve|regresa)\s+(?:las pantallas\s+)?(?:todo\s+)?'
                r'(?:a\s+)?(?:como|a como)\s+(?:estaba|estaban|antes)', n):
        return ('pantallas_volver', None)
    if re.search(r'\b(pantallas?|monitor(?:es)?)\b', n) and not re.search(r'\b(captura|pantallazo|bloquea|brillo|'
                                                                            r'configuracion)\b', n):
        if re.search(r'\bduplic', n):
            return ('pantallas', 'duplicar')
        if re.search(r'\b(extiend\w*|extender|usa (las|ambas) (dos )?pantallas|ambas pantallas|las dos pantallas|'
                     r'activa la segunda|prende la segunda|enciende la segunda)\b', n):
            return ('pantallas', 'extender')
        # "solo muestra la pantalla 2" antes se iba a Claude (~7 s)
        if re.search(r'\b(solo|solamente|unicamente)\b.*\b(segunda|secundaria|otra|chica|pequena|derecha|'
                     r'(?:pantalla|monitor) (?:2|dos))\b', n):
            return ('pantallas', 'solo_secundaria')
        if re.search(r'\b(solo|solamente|unicamente)\b.*\b(una|principal|grande|primera|(?:pantalla|monitor) (?:1|uno))\b|'
                     r'\buna sola pantalla\b|'
                     r'\b(apaga|desactiva|quita) la (segunda|otra|secundaria) pantalla\b', n):
            return ('pantallas', 'solo_principal')
        if re.search(r'\bvuelve\b.*\bcomo (estaba|estaban)\b', n):
            return ('pantallas_volver', None)

    # --- captura y bloqueo
    if re.search(r'^(?:saca|sacame|toma|tomame|haz|hazme|hacer|sacar|tomar)?\s*(?:una |un )?'
                 r'(?:captura(?: de (?:la )?pantalla)?|pantallazo|screenshot)\b', n):
        return ('captura', None)
    if re.search(r'\bbloque(?:a|ar|ame)\b\s+(?:el |la |mi )?(?:pc|computador|computadora|compu|equipo|pantalla|sesion|'
                 r'notebook)\b', n):
        return ('bloquear', None)

    # --- Claude Code (27-10): "abre Claude" = consola en la carpeta de Claudia; "abre Claude en Brave" = la web
    # 14-12 (_antes_gestor_20261214): "abre el gestor de proyectos" = consola Claude de la carpeta de proyectos\Gestor de proyectos, directo
    # (no confundir con el Administrador de tareas de Windows: solo "gestor de proyectos" / "gestor de el trabajo").
    if re.search(r'\b(?:abre|abreme|abrir|prende|prendeme|lanza|inicia|muestra|muestrame)\b.*\bgestor\s+de\s+'
                 r'(?:los\s+)?(?:proyectos?|la\s+pega)\b', n):
        return ('claude_code', 'proyecto:Gestor de proyectos')
    o = _orden_claude_proyecto(quitar_cmd(n)) if re.search(r'\bc(?:lau|lo|lou)', n) else None
    if o:                                   # 25-11: "abre el claude de el trabajo de Proyecto Alfa" = ese proyecto, directo
        return ('claude_code', o)
    if _CLAUDE_TRABAJO_MAS.match(quitar_cmd(n)):    # 25-11: "de el trabajo de <algo que no está>" = pregunta cuál
        return ('claude_code', 'trabajo')
    if _CLAUDE_TRABAJO.match(n) or _CLAUDE_TRABAJO.match(quitar_cmd(n)):  # 12-11: "... de el trabajo" (25-11: pregunta)
        return ('claude_code', 'trabajo')
    if _CLAUDE_CODE.match(n) or _CLAUDE_CODE.match(quitar_cmd(n)):     # "abre Claude en el cmd" (27-10)
        return ('claude_code', None)
    if _SOLO_CMD.match(n):                  # "abre el cmd" / "abre c m d" = consola cmd sola (27-10)
        return ('abrir', 'cmd')
    if _CLAUDE_WEB.match(n):
        return ('pagina', 'claude')

    # --- Brave (24-10): "abre Brave" trae la ventana que ya está; pestaña o ventana nueva solo si se pide
    b = interpretar_brave(n)
    if b:
        return b
    try:                                # 03-12 noche: "no, en YouTube" justo después de un video de Kick de X
        kick_videos = None
        nombre_yt = kick_videos.cambio_a_youtube(n)
    except Exception:
        nombre_yt = None
    if nombre_yt:
        return ('canal_ultimo', nombre_yt)
    k = interpretar_kick(n)             # 30-10: videos pasados, directos y canales de Kick (kick_videos.py)
    if k:
        return k
    k = interpretar_streaming(n)        # 02-12: series en Crunchyroll/Netflix/Disney+/Paramount+/Max (streaming.py)
    if k:
        return k
    c = interpretar_canal(n)            # 26-10: canales de YouTube por nombre (antes que páginas y búsquedas)
    if c:
        return c
    if re.match(r'^(?:abre|abreme|abrir|entra|entrar|ve|anda|llevame|muestrame|pon|ponme)\s+\S.*\s+(?:en|con)\s+'
                r'(?:el )?(?:brave|navegador)$', n):            # "abre mensajes en Brave" = la página (pestaña), no Brave
        n = re.sub(r'\s+(?:en|con)\s+(?:el )?(?:brave|navegador)$', '', n)
        orig = re.sub(r'\s+(?:en|con)\s+(?:el\s+)?(?:brave|navegador)\s*[.!?]*$', '', orig, flags=re.I)

    # --- páginas web ("abre la página de kick", "entra a twitch", "abre kick.com/xqc", "el canal de xqc en kick")
    verbo = r'^(?:abre|abrir|abreme|entra|entrar|ve|vamos|anda|llevame|muestrame|pon|ponme|metete)\s+(?:a |en |al )?'
    m = re.match(verbo + r'(?:la |el |una |un )?(?:pagina web|pagina|sitio web|sitio|web)\b\s*(?:oficial\s+)?'
                         r'(?:de la |del |de )?(.*)$', n)
    if m and _REFERENCIA.search(m.group(1).strip()):
        return None                    # "la página que estás nombrando": lo resuelve Claude (antes abrió renca.cl)
    if m and not re.search(r'\bcarpeta\b', n):
        return ('pagina', _direccion_dicha(orig, n) or m.group(1).strip() or None)
    m = re.match(verbo + r'(?:el |su )?(?:canal|stream|directo|perfil|live) (?:de |del )?(.+?) en (kick|twitch|youtube|'
                         r'tiktok|instagram|x|twitter)$', n)
    if m:
        return ('pagina', 'canal de %s en %s' % (m.group(1), m.group(2)))
    if re.match(r'^(?:abre|abreme|abrir|entra|entrar|ve|anda|llevame|metete)\s', n):
        d = _direccion_dicha(orig, n)
        if d:
            return ('pagina', d)
    m = re.match(r'^(?:entra|entrar|metete|llevame)\s+(?:a |en |al )(?:la |el )?(.+)$', n)
    if m and not re.search(r'\b(carpeta|juego|partida|reunion|llamada|meet)\b', n) and not _REFERENCIA.search(m.group(1)):
        return ('pagina', m.group(1).strip())

    # --- YouTube (YouTube Music sigue siendo de la música)
    if 'youtube music' in n:
        return ('abrir', 'youtube music') if n in ('abre youtube music', 'abrir youtube music') else None
    m = (re.match(r'^(?:busca(?:me)?|buscar)\s+(?:en youtube\s+(.+)|(.+?)\s+en youtube)$', n))
    if m:
        return ('youtube_buscar', m.group(1) or m.group(2))
    m = re.match(r'^(?:pon(?:me|le)?|reproduce|reproduceme|abre|abreme|muestrame|quiero ver|ver|mira|veamos|busca y pon)'
                 r'\s+(?:en youtube\s+(.+)|(.+?)\s+en youtube)$', n)
    if m and not _REFERENCIA.search(m.group(1) or m.group(2)):
        return ('youtube', m.group(1) or m.group(2))
    m = re.match(r'^(?:pon(?:me|le)?|reproduce|abre|muestrame|quiero ver)\s+(?:el|un)\s+video\s+(?:de|del|sobre)\s+(.+)$', n)
    if m and _REFERENCIA.search(m.group(1)):
        return None                    # "el video de X que se muestra en pantalla": Claude mira la pantalla
    if m:
        return ('youtube', m.group(1))

    # --- notas
    if re.search(r'\b(borra|borrar|elimina|eliminar|quita|quitar)\b\s+(?:la\s+)?ultima\s+nota\b', n):
        return ('borrar_nota', None)
    if re.search(r'\b(lee|leeme|leer|dime|muestrame|cuales son|que dicen|repasa)\b\s+(?:\w+\s+)?(?:mis|las)\s+'
                 r'(?:ultimas\s+)?(?:\w+\s+)?notas\b|\bque (?:tengo anotado|anote|anotaste|apunte)\b|^mis notas$', n):
        m = re.search(r'\b(\d{1,2}|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)\b', n)
        return ('leer_notas', _num(m.group(1)) if m else 5)
    m = _ANOTAR.match(orig)
    if m and re.match(r'^(?:anota|apunta|toma nota|tomame nota|toma una nota|agrega a|guarda)', n):
        return ('anotar', m.group(1).strip())

    # --- recordatorios
    if re.search(r'\b(que|cuales|mis)\s+recordatorios\b|\btengo recordatorios\b', n):
        return ('recordatorios', None)
    m = _RECORDAR.match(orig)
    if m and re.match(r'^(?:recuerdame|recordarme|avisame|recuerdale)', n):
        return ('recordar', m.group(1).strip())

    # --- juegos
    if re.search(r'\b(que|cuales)\s+juegos\s+(?:tengo|hay)|\blista de (?:mis )?juegos\b|^mis juegos$', n):
        return ('juegos', None)
    m = (re.match(r'^(?:abre|abrir|abreme|inicia|iniciar|lanza|ejecuta|pon|ponme|prende)\s+(?:el |un |mi )?'
                  r'(?:juego|videojuego)\s+(?:de |del )?(.+)$', n)
         or re.match(r'^(?:juega|jugar|juguemos|vamos a jugar|quiero jugar|voy a jugar|juegue)\s+'
                     r'(?:un |una )?(?:(?:poco|rato|ratito|partida|partidita)\s+)?(?:de |al |a )?(.+)$', n))
    if m:
        return ('juego', m.group(1).strip())

    # --- carpetas
    m = re.match(r'^(?:abre|abrir|abreme|muestrame|ve a|vamos a)\s+(?:la |mi |mis )?carpeta\s+(.+)$', n)
    if m:
        return ('carpeta', m.group(1))
    m = re.match(r'^(?:abre|abrir|abreme|muestrame)\s+(?:mis |las |los |la |el |mi )?(descargas|documentos|escritorio|'
                 r'imagenes|fotos|videos(?: de nvidia| nvidia)?|clips(?: de nvidia)?|grabaciones|pantallazos|'
                 r'disco [cd])$', n)
    if m:
        return ('carpeta', m.group(1))
    m = re.match(r'^(?:abre|abreme)\s+([a-z]:\\.+)$', orig, re.I)
    if m:
        return ('carpeta', m.group(1))

    # --- programas (y lo que sea: carpeta, programa o juego)
    m = re.match(r'^(?:abre|abrir|abreme|inicia|iniciar|lanza|ejecuta)\s+(?:el |la |los |las |un |una |mi )?'
                 r'(?:programa |aplicacion |app )?(.+)$', n)
    if m and len(m.group(1).split()) <= 5 and not re.search(
            r'\b(burbuja|archivo|pestana|ventana|mensaje de|documento|pagina|link|enlace|sesion|y busca|y pon|'
                 r'puerta|cortina|luz)\b', m.group(1)):
        q = _limpio(m.group(1))
        if (m.group(1) in SITIOS or q in SITIOS) and q not in APPS and q not in ALIAS_JUEGOS and m.group(1) not in APPS \
                and q not in ('league of legends', 'x'):
            return ('pagina', m.group(1))          # "abre kick", "abre netflix": son páginas, no programas
        return ('abrir', m.group(1))
    return None


def ejecutar(accion, arg=None):
    """Hace la acción. Devuelve la frase a decir, o None si no encontró qué abrir.
 (bloquear y pantallas se ejecutan directo: la confirmación por voz la hace claudia.py)"""
    if accion == 'juego':
        return abrir_juego(arg)
    if accion == 'juegos':
        js = lista_juegos()
        return 'Tienes %d juegos: %s.' % (len(js), ', '.join(n for n, _ in js)) if js else 'No encontré juegos.'
    if accion == 'abrir':
        marcar_abierto(arg)             # 29-10: "abre YouTube" (solo sitios de video marcan algo)
        return abrir(arg)
    if accion == 'claude_code':
        return abrir_claude_code(arg if arg == 'trabajo' or str(arg or '').startswith('proyecto:') else None)
    if accion == 'brave':
        return brave_ventana_nueva() if arg == 'ventana' else brave_pestana_nueva() if arg == 'pestana' \
            else brave_al_frente()
    if accion == 'carpeta':
        return abrir_carpeta(arg)
    if accion in ('youtube', 'youtube_buscar', 'canal', 'canal_videos', 'canal_ultimo'):
        marcar_abierto('youtube')       # 29-10: "... y ponlo en pantalla completa" = este YouTube
    if accion == 'youtube':
        return youtube(arg)
    if accion == 'youtube_buscar':
        return youtube_buscar(arg)
    if accion in ('canal', 'canal_videos', 'canal_ultimo'):
        if accion in ('canal_videos', 'canal_ultimo'):
            _recordar_youtube(arg)      # 03-12 noche: sus videos en YouTube = desde ahora va por YouTube
        return abrir_canal_youtube(arg, {'canal_videos': 'videos', 'canal_ultimo': 'ultimo'}.get(accion, ''))
    if accion == 'kick':                # 30-10: video pasado, directo o canal de Kick (kick_videos.py)
        marcar_abierto('kick')
        return abrir_kick(arg)
    if accion == 'streaming':           # 02-12: serie en Crunchyroll/Netflix/... (streaming.py; claudia.py, en un hilo)
        return abrir_streaming(arg)
    if accion == 'pagina':
        marcar_abierto(arg)             # "abre Kick" / "abre Twitch" (otras páginas no marcan nada)
        return abrir_pagina(arg)
    if accion == 'anotar':
        return anotar(arg)
    if accion == 'leer_notas':
        return leer_notas(arg or 5)
    if accion == 'borrar_nota':
        return borrar_ultima_nota()
    if accion == 'recordar':
        return recordar(arg)
    if accion == 'recordatorios':
        return listar_recordatorios()
    if accion == 'captura':
        return captura()
    if accion == 'bloquear':
        return bloquear_pc()
    if accion == 'pantallas':
        return pantallas(arg)[1]
    if accion == 'pantallas_volver':
        return volver_pantallas()
    return None
