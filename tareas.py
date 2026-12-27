"""Administrador de tareas de Claude (24-10-2026): cerrar programas y ver cuánto consumen, SIN Claude ni teclas.

 entender(n) frase normalizada -> ('listar', None) | ('consumo', None) | ('consumo_de', 'discord') |
 ('cerrar', (['discord', 'spotify'], forzar)) | ('cerrar_todo', None) | None
 pedir_cerrar(consultas, forzar=False) -> {'texto', 'hacer'|'pendiente'|'brave'|'nada'}: busca, revisa niveles
 ejecutar(datos) cierra lo de 'hacer' o lo confirmado -> {'texto', 'pendiente' (¿lo fuerzo?)}
 listar() / consumo() / consumo_de(q) -> frase corta para decir
 clasificar_cli(args) nivel para el guardia de "pc_cli.py cerrar|cerrar_forzar|programas|consumo ..."
 motivo_pid(pid) por qué un proceso no se puede cerrar (o None): el guardia lo usa con Stop-Process -Id

Cerrar = como la X: WM_CLOSE a sus ventanas (Steam: "steam.exe -shutdown") y se revisa en unos segundos. Si no se
cierra (o se esconde junto al reloj), Claude pregunta "¿Lo fuerzo?" y solo con "sí" termina el proceso y sus hijos.
Niveles (como el guardia; todo queda en guardia.log con "Tareas"):
 normal listar y consumo; cerrar normal un programa nombrado sin riesgo (Discord, Spotify, Steam, el juego...)
 delicada (1 "sí") programas con documentos (Word, Excel, editores, Photoshop...), varios a la vez, "esa ventana",
 nombre dudoso y forzar el cierre
 prohibida Windows y sus procesos, antivirus, NVIDIA (Broadcast es el micrófono de Claudia), Claudia/Claude/voz/
 intérprete (python, electron), Claude Code y las consolas donde corre, OneDrive, procesos de otros usuarios
"""
import ctypes
import ctypes.wintypes as w
import json
import os
import re
import struct
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
WM_CLOSE = 0x0010
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x80
GW_OWNER = 4
ESPERA_CIERRE = 6.0             # s para ver si cerró como con la X
ESPERA_FORZAR = 5.0
YTM_AUMID = '_crx_cinhimbnk'    # app de YouTube Music instalada desde Brave (igual que pc.YTM_AUMID)
YT_APP_AUMID = '_crx_agimnkijca'

# ----------------------------------------------------------------- listas
# procesos de Windows (nunca se cierran; las carpetas abiertas sí, como ventanas, sin tocar explorer.exe)
SISTEMA = {
    'system', 'idle', 'registry', 'smss.exe', 'csrss.exe', 'wininit.exe', 'winlogon.exe', 'services.exe', 'lsass.exe',
    'lsaiso.exe', 'svchost.exe', 'dwm.exe', 'explorer.exe', 'fontdrvhost.exe', 'sihost.exe', 'ctfmon.exe',
    'taskhostw.exe', 'runtimebroker.exe', 'searchhost.exe', 'searchindexer.exe', 'searchapp.exe',
    'startmenuexperiencehost.exe', 'shellexperiencehost.exe', 'shellhost.exe', 'textinputhost.exe', 'lockapp.exe',
    'audiodg.exe', 'spoolsv.exe', 'dllhost.exe', 'wudfhost.exe', 'memcompression', 'memory compression',
    'wmiprvse.exe', 'sgrmbroker.exe', 'userinit.exe', 'logonui.exe', 'consent.exe', 'applicationframehost.exe',
    'systemsettingsbroker.exe', 'widgets.exe', 'widgetservice.exe', 'phoneexperiencehost.exe', 'crossdeviceresume.exe',
    'secure system', 'vmmem', 'vmcompute.exe', 'wlanext.exe', 'unsecapp.exe', 'msdtc.exe', 'dashost.exe',
    'useroobebroker.exe', 'gamebar.exe', 'gamebarftserver.exe', 'gamebarpresencewriter.exe', 'backgroundtaskhost.exe',
}
ANTIVIRUS = re.compile(r'^(msmpeng|nissrv|mpdefendercoreservice|mpcmdrun|msseces|securityhealth\w*|smartscreen|'
                       r'avast\w*|avg\w*|avp|avpui|ekrn|egui|bdagent|bdservicehost|vsserv|mbam\w*|mcafee\w*|mcshield|'
                       r'norton\w*|ns|nortonsecurity|kav\w*|wrsa|sophos\w*|360\w*)\.exe$')
NVIDIA = re.compile(r'^(nvidia\b.*|nv(container|display\.container|sphelper64|cplui|backend|osc|telemetry\w*|'
                    r'broadcast\w*|tmru|_auto|compatsvc|\w*\.container)|nvbroadcast\w*)(\.exe)?$')
CLAUDIA = {'python.exe', 'pythonw.exe', 'electron.exe', 'py.exe', 'pyw.exe'}
CLAUDE = {'claude.exe'}
TERMINALES = {'windowsterminal.exe', 'openconsole.exe', 'conhost.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe', 'wt.exe',
              'bash.exe', 'mintty.exe'}
ONEDRIVE = {'onedrive.exe', 'onedrive.sync.service.exe', 'filecoauth.exe'}
# procesos ayudantes que van con su programa padre (no son un programa aparte)
AYUDANTES = {'msedgewebview2.exe', 'crashpad_handler.exe', 'cefsharp.browsersubprocess.exe', 'qtwebengineprocess.exe',
             'webview2.exe'}
# varios .exe que son UN programa
MISMO = {'steamwebhelper.exe': 'steam.exe', 'whatsapp.root.exe': 'whatsapp.exe',
         'leagueclientux.exe': 'leagueclient.exe', 'leagueclientuxrender.exe': 'leagueclient.exe',
         'riotclientux.exe': 'riotclientservices.exe', 'riotclientuxrender.exe': 'riotclientservices.exe',
         'riotclientcrashhandler.exe': 'riotclientservices.exe', 'epicwebhelper.exe': 'epicgameslauncher.exe',
         'spotifywebhelper.exe': 'spotify.exe', 'ms-teams.exe': 'teams.exe', 'discord_clips.exe': 'discord.exe'}
MOTIVOS = {
    'sistema': 'es parte de Windows',
    'otro_usuario': 'es de Windows o de otro usuario',
    'antivirus': 'es el antivirus y eso no lo toco',
    'nvidia': 'es de NVIDIA, y ahí va NVIDIA Broadcast, mi micrófono',
    'claudia': 'soy yo. Para cerrarme di: apágate',
    'claude': 'es Claude Code',
    'consola': 'ahí está corriendo Claude Code o la consola de Claude',
    'onedrive': 'OneDrive puede estar sincronizando; ciérralo tú desde su ícono junto al reloj',
}
# programas que pueden tener cosas sin guardar (cerrar = delicada)
DOCUMENTOS = re.compile(r'^(winword|excel|powerpnt|outlook|onenote|msaccess|mspub|visio|notepad|notepad\+\+|code|'
                        r'code - insiders|kiro|cursor|windsurf|devenv|sublime_text|idea64|pycharm64|webstorm64|rider64|'
                        r'photoshop|illustrator|afterfx|indesign|adobe premiere pro|lightroom|gimp[\w.-]*|krita|blender|'
                        r'mspaint|paintdotnet|audacity|obs64|obs32|soffice[\w.]*|swriter|scalc|simpress|wps|et|wpp|'
                        r'resolve|clipstudiopaint|aseprite|fl64|fl|ableton[\w ]*|reaper|unity|godot[\w.]*|unrealeditor|'
                        r'acrobat|wordpad|write|notion|obsidian|figma)\.exe$')
NOMBRES = {
    'discord.exe': 'Discord', 'spotify.exe': 'Spotify', 'steam.exe': 'Steam', 'brave.exe': 'Brave',
    'chrome.exe': 'Chrome', 'msedge.exe': 'Edge', 'firefox.exe': 'Firefox', 'opera.exe': 'Opera',
    'winword.exe': 'Word', 'excel.exe': 'Excel', 'powerpnt.exe': 'PowerPoint', 'outlook.exe': 'Outlook',
    'onenote.exe': 'OneNote', 'notepad.exe': 'el Bloc de notas', 'notepad++.exe': 'Notepad++',
    'calculatorapp.exe': 'la Calculadora', 'calc.exe': 'la Calculadora', 'code.exe': 'Visual Studio Code',
    'kiro.exe': 'Kiro', 'cursor.exe': 'Cursor', 'obs64.exe': 'OBS', 'whatsapp.exe': 'WhatsApp', 'slack.exe': 'Slack',
    'windowsterminal.exe': 'la Terminal', 'cmd.exe': 'el Símbolo del sistema', 'powershell.exe': 'PowerShell',
    'pwsh.exe': 'PowerShell', 'photoshop.exe': 'Photoshop', 'mspaint.exe': 'Paint', 'vlc.exe': 'VLC',
    'epicgameslauncher.exe': 'Epic Games', 'riotclientservices.exe': 'Riot Client',
    'leagueclient.exe': 'el cliente de League of Legends', 'battle.net.exe': 'Battle.net', 'zoom.exe': 'Zoom',
    'teams.exe': 'Teams', 'telegram.exe': 'Telegram', 'obsidian.exe': 'Obsidian', 'notion.exe': 'Notion',
    'acrobat.exe': 'Acrobat', 'acrord32.exe': 'Acrobat Reader', 'audacity.exe': 'Audacity', 'blender.exe': 'Blender',
    'krita.exe': 'Krita', 'devenv.exe': 'Visual Studio', 'wallpaper32.exe': 'Wallpaper Engine',
    'wallpaper64.exe': 'Wallpaper Engine', 'taskmgr.exe': 'el Administrador de tareas',
    'systemsettings.exe': 'la Configuración', 'msedgewebview2.exe': 'Edge WebView', 'onedrive.exe': 'OneDrive',
    'claude.exe': 'Claude Code', 'python.exe': 'Python', 'pythonw.exe': 'Python', 'electron.exe': 'Claude 3D',
    'nvidia broadcast.exe': 'NVIDIA Broadcast', 'nvidia overlay.exe': 'NVIDIA Overlay',
    'explorer.exe': 'el Explorador de Windows', 'gimp-2.10.exe': 'GIMP', 'paintdotnet.exe': 'Paint.NET',
    'thunderbird.exe': 'Thunderbird', 'qbittorrent.exe': 'qBittorrent', 'anydesk.exe': 'AnyDesk',
    'medal.exe': 'Medal', 'overwolf.exe': 'Overwolf', 'ubisoftconnect.exe': 'Ubisoft Connect',
    'eadesktop.exe': 'EA app', 'goggalaxy.exe': 'GOG Galaxy', 'parsecd.exe': 'Parsec', 'soffice.bin': 'LibreOffice',
}
# lo que se dice -> .exe (el primero que esté abierto)
ALIAS = [
    (r'calculadora|calculator|calcu', {'calculatorapp.exe', 'calc.exe'}),
    (r'notepad (?:plus|mas|\+\+)|notepad\+\+', {'notepad++.exe'}),
    (r'bloc de notas|block de notas|blog de notas|bloc|notepad', {'notepad.exe'}),
    (r'word|guord', {'winword.exe'}), (r'excel|exel', {'excel.exe'}), (r'power ?point', {'powerpnt.exe'}),
    (r'outlook', {'outlook.exe'}), (r'one ?note', {'onenote.exe'}),
    (r'visual studio code|vs ?code|visual code|el code|code', {'code.exe'}), (r'visual studio', {'devenv.exe'}),
    (r'discord|discor|discort|el discord', {'discord.exe'}),
    (r'steam|estim|stim|estin', {'steam.exe'}),
    (r'spotify|spoti|espotify|spotifai', {'spotify.exe'}),
    (r'whatsapp|wasap|guasap|whatsap|wsp|watsap', {'whatsapp.exe'}),
    (r'google chrome|chrome|crome|crom', {'chrome.exe'}), (r'microsoft edge|edge', {'msedge.exe'}),
    (r'firefox|fire fox', {'firefox.exe'}), (r'opera', {'opera.exe'}),
    (r'obs|o b s', {'obs64.exe', 'obs32.exe'}), (r'slack|eslack', {'slack.exe'}),
    (r'epic games|epic|el epic', {'epicgameslauncher.exe'}), (r'riot client|riot|cliente de riot', {'riotclientservices.exe'}),
    (r'cliente del lol|cliente de league of legends|cliente del league', {'leagueclient.exe'}),
    (r'battle ?net|blizzard', {'battle.net.exe'}),
    (r'terminal|consola|cmd|c m d|ce eme de|se eme de|simbolo del sistema|powershell|power shell|ventana negra|linea de comandos',
     {'windowsterminal.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe', 'conhost.exe', 'openconsole.exe'}),
    (r'paint', {'mspaint.exe'}), (r'photoshop|fotoshop', {'photoshop.exe'}), (r'zoom', {'zoom.exe'}),
    (r'teams', {'teams.exe'}), (r'telegram', {'telegram.exe'}), (r'vlc', {'vlc.exe'}), (r'kiro', {'kiro.exe'}),
    (r'cursor', {'cursor.exe'}), (r'obsidian', {'obsidian.exe'}), (r'notion', {'notion.exe'}),
    (r'configuracion|ajustes de windows|ajustes', {'systemsettings.exe'}),
    (r'administrador de tareas|task manager', {'taskmgr.exe'}), (r'wallpaper engine|wallpaper', {'wallpaper64.exe', 'wallpaper32.exe'}),
    (r'medal', {'medal.exe'}), (r'overwolf', {'overwolf.exe'}), (r'anydesk', {'anydesk.exe'}),
    (r'ubisoft|uplay', {'ubisoftconnect.exe'}), (r'ea app|origin', {'eadesktop.exe'}),
    (r'acrobat|adobe reader|lector de pdf', {'acrobat.exe', 'acrord32.exe'}), (r'audacity', {'audacity.exe'}),
    (r'blender', {'blender.exe'}), (r'gimp', {'gimp-2.10.exe'}), (r'krita', {'krita.exe'}),
]
# lo que se dice y nunca se cierra (aunque no esté abierto): se responde con el motivo
PROHIBIDO_DICHO = [
    (r'\b(windows|el sistema|explorer exe|explorer\.exe|la barra de tareas|el escritorio|svchost|lsass|csrss|winlogon|dwm|'
     r'servicios? de windows|procesos? del sistema|el menu inicio)\b', 'sistema'),
    (r'\b(antivirus|defender|windows defender|seguridad de windows|avast|kaspersky|norton|mcafee|malwarebytes|eset|'
     r'bitdefender)\b', 'antivirus'),
    (r'\b(nvidia|broadcast|geforce|controlador(es)? de (video|la tarjeta)|drivers?|el driver)\b', 'nvidia'),
    (r'\b(claude|claudia|claudio|tu voz|servidor de voz|rvc|interprete|avatar|python|electron|la burbuja)\b', 'claudia'),
    (r'\b(claude|claude code|cloud code|consola de claude)\b', 'claude'),
    (r'\bone ?almacenamiento\b', 'onedrive'),
]
REFERENCIA = re.compile(r'^(esa|ese|eso|esta|este|esto|la ventana|esa ventana|esta ventana|ese programa|este programa|'
                        r'esa app|esta app|esa aplicacion|esta aplicacion|lo que tengo al frente|lo que tengo adelante|'
                        r'la de adelante|la ventana de adelante|lo de adelante|la que estoy usando|el que estoy usando|'
                        r'la que tengo abierta|lo que estoy viendo)$')
JUEGO = re.compile(r'^(el |este |ese |mi )?(juego|videojuego|la partida|el game)( que (estoy jugando|tengo abierto|'
                   r'esta abierto))?$')
CARPETAS = re.compile(r'^(el )?(explorador( de archivos)?|explorer|las carpetas|la carpeta|carpetas|el administrador de '
                      r'archivos|archivos|todas las carpetas)$')
YTM = re.compile(r'^(la )?(app de )?(youtube music|yt music|youtube musica|la musica de youtube)$')
MUSICA_APPS = {'spotify.exe'}


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ+ ]+', ' ', t)).strip()


def _limpiar(q):
    q = normalizar(q)
    q = re.sub(r'\s+(?:por favor|porfa|po|ya|altiro|al tiro|ahora|ahora mismo|rapido|de una vez)$', '', q)
    q = re.sub(r'^(?:el |la |los |las |un |una |mi |mis |tu )?(?:programa |aplicacion |app |proceso |ventana )?'
               r'(?:(?:del|de la|de los|de|al) )?', '', q)
    return q.strip()


# ----------------------------------------------------------------- frases
_VERBO = (r'(?:cierra(?:me|la|lo|las|los)?|cerra|cerrar|cierre|cierrenme|cierrame|mata(?:me|la|lo)?|matar|termina|'
          r'terminar|finaliza|finalizar|apaga el programa|sal(?:te)? de|salgamos de)')
_FORZAR = re.compile(r'\s*\b(?:a la fuerza|forzad[oa]|forzando|a lo bruto|del todo|por completo|completamente|'
                     r'de verdad|entero|entera)\b\s*')
_NO_ES = re.compile(r'\b(pestana|pestanas|tab|sesion|claudia|claude|claudio|burbuja|puerta|ventanilla|boca|ojos|llave|'
                    r'cortina|cuenta|tema|conversacion|pico|computador|computadora|equipo|notebook|pantalla completa|'
                    r'la pantalla|el pc|pc|el video|video|cancion|musica|el ojo|los ojos|la luz|tu boca|el hocico|'
                    r'el chat|la llamada|la reunion|el modo)\b')


def _normalizar_con_comas(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'\s*,\s*', ' , ', re.sub(r'[^a-z0-9ñ+, ]+', ' ', t))
    return re.sub(r'\s+', ' ', t).strip(' ,')


def entender(n):
    """n = la frase (sin el nombre de Claude; mejor sin normalizar, para separar "Discord, Steam y Spotify" por las
 comas). -> tupla o None (no es del administrador de tareas)."""
    con = _normalizar_con_comas(n)
    con = re.sub(r'^(?:(?:y|ahora|ya|oye|mejor|porfa|por favor|puedes|podrias|me puedes|quiero que)(?:\s*,)?\s+)+', '',
                 con)
    con = re.sub(r'(?:\s*,)?\s+(?:por favor|porfa|po|ya)$', '', con).strip(' ,')
    n = re.sub(r'\s+', ' ', con.replace(',', ' ')).strip()          # sin comas, para todo lo demás
    if not n:
        return None
    # --- consumo de uno: "¿cuánta memoria usa Discord?", "¿cuánto consume Brave?"
    m = re.match(r'^(?:y )?cuant[oa]s?\s+(?:memoria |ram |cpu |procesador |recursos )?(?:de (?:memoria|ram|cpu) )?'
                 r'(?:consume|usa|gasta|ocupa|come|tiene|se come|esta (?:usando|consumiendo|gastando|ocupando|comiendo))\s+'
                 r'(?:de (?:memoria|ram|cpu)\s+)?(.+)$', n)
    if m and not re.match(r'^(el pc|el computador|la memoria|todo|en total|mi pc)$', m.group(1)):
        return ('consumo_de', _limpiar(m.group(1)))
    # --- lo que más consume
    if (re.search(r'\b(que|cual|cuales|quien)\b', n) and re.search(r'\b(consum\w*|gasta\w*|ocupa\w*|usa\w*|come\w*|'
                                                                     r'chupa\w*|carga\w*|pega\w*)\b', n)
            and re.search(r'\b(mas|harto|tanto|tanta|memoria|ram|cpu|procesador|recursos)\b', n)
            and not re.search(r'\b(dato|datos|bateria|luz|internet|megas|gigas del celular|plata|dinero|cancion)\b', n)):
        return ('consumo', None)
    if re.search(r'\bpor ?que (?:esta|anda|va) (?:tan |muy |re )?lent[oa]\b.*\b(pc|computador|compu|equipo|notebook)\b|'
                 r'\b(pc|computador|compu|equipo|notebook) (?:esta|anda|va) (?:tan |muy |re )?lent[oa]\b', n):
        return ('consumo', None)
    # --- qué programas tengo abiertos
    if re.search(r'\b(que|cuales|cuantos|cuantas)\s+(programas|aplicaciones|apps|ventanas|procesos)\s+'
                 r'(tengo|hay|estan|quedan|tienes|tenemos)(\s+(abiert[oa]s|corriendo|funcionando|prendid[oa]s|activ[oa]s|'
                 r'en uso|ahora))?\b', n) or re.match(r'^que (tengo|hay) abierto( ahora)?$', n):
        return ('listar', None)
    # --- cerrar
    forzar = False
    m = re.match(r'^(?:fuerza|forza|forzar|fuerzame)\s+(?:el cierre (?:de |del )?|a cerrar(?:se)? |el )?(.+)$', con)
    if m:
        forzar, resto = True, m.group(1)
    else:
        m = re.match(r'^' + _VERBO + r'\s+(.+)$', con)
        if not m:
            return None
        resto = m.group(1)
        if re.match(r'^(?:a la fuerza|forzad[oa])\s', resto):
            forzar = True
        if _FORZAR.search(resto):
            forzar = True
        resto = _FORZAR.sub(' ', resto).strip()
    resto = re.sub(r'\s+(?:a cerrarse|a cerrar)$', '', resto).strip(' ,')
    plano = re.sub(r'\s+', ' ', resto.replace(',', ' ')).strip()
    if not plano or re.match(r'^(youtube|el youtube|brave|el navegador|navegador|internet)$', plano):
        return None                                # lo atiende el control de Brave / YouTube
    if _NO_ES.search(plano) and not YTM.match(plano):
        return None
    if re.match(r'^(todo|todos|todas|todo lo demas|todos los programas|todas las (?:apps|aplicaciones|ventanas)|'
                r'(?:todo |todos )?(?:lo|los programas|las apps|las aplicaciones|las ventanas|los que|las que) que no '
                r'(?:uso|use|estoy usando|ocupo|ocupe|estoy ocupando|necesito)|todo lo que no (?:uso|use|estoy usando|'
                r'ocupo|necesito))$', plano):
        return ('cerrar_todo', forzar)
    partes = [_limpiar(p) for p in re.split(r'\s*,\s*|\s+y\s+(?:tambien\s+)?(?:el |la )?|\s+e\s+', resto) if p.strip()]
    partes = [p for p in partes if p]
    if not partes or len(partes) > 6:
        return None
    return ('cerrar', (partes, forzar))


# ----------------------------------------------------------------- procesos y ventanas
def _psutil():
    import psutil
    return psutil


def _usuario():
    try:
        return _psutil().Process(os.getpid()).username()
    except Exception:
        return None


def _procesos(memoria=False):
    """{pid: {pid, ppid, name, exe, user, mem, ctime}} de todos los procesos (los ajenos quedan con user None).
 El padre sale de UNA foto (ppid_map): pedirlo proceso por proceso tardaba ~3 s. La memoria solo si se pide."""
    ps = _psutil()
    try:
        padres = ps._ppid_map()                  # psutil 7: una sola llamada para todos los procesos
    except Exception:
        padres = {}
        for p in ps.process_iter(['ppid']):
            padres[p.pid] = p.info.get('ppid') or 0
    campos = ['pid', 'name', 'exe', 'username', 'create_time'] + (['memory_info'] if memoria else [])
    res = {}
    for p in ps.process_iter(campos):
        i = p.info
        mi = i.get('memory_info')
        res[i['pid']] = {'pid': i['pid'], 'ppid': padres.get(i['pid']) or 0, 'name': (i.get('name') or '').lower(),
                         'exe': i.get('exe') or '', 'user': i.get('username'), 'mem': mi.rss if mi else 0,
                         'ctime': i.get('create_time') or 0, 'proc': p}
    return res


def _hijos(procs):
    h = {}
    for pid, p in procs.items():
        if p['ppid'] in procs and p['ppid'] != pid:
            h.setdefault(p['ppid'], []).append(pid)
    return h


def _descendientes(pid, hijos, vistos=None):
    vistos = vistos if vistos is not None else set()
    for c in hijos.get(pid, ()):
        if c not in vistos:
            vistos.add(c)
            _descendientes(c, hijos, vistos)
    return vistos


def _ancestros(pid, procs):
    res, vistos = [], set()
    while pid in procs and pid not in vistos:
        vistos.add(pid)
        pid = procs[pid]['ppid']
        if pid in procs:
            res.append(pid)
    return res


def _motivo_nombre(nombre):
    """Motivo por el nombre del .exe (o None)."""
    n = (nombre or '').lower()
    if n in SISTEMA or n.endswith('.sys'):
        return 'sistema'
    if ANTIVIRUS.match(n):
        return 'antivirus'
    if NVIDIA.match(n):
        return 'nvidia'
    if n in CLAUDIA:
        return 'claudia'
    if n in CLAUDE:
        return 'claude'
    if n in ONEDRIVE:
        return 'onedrive'
    return None


def _motivo_proceso(p, procs, yo, propios):
    if p['pid'] in propios:
        return 'claudia'
    m = _motivo_nombre(p['name'])
    if m:
        return m
    if p['exe'] and os.path.normcase(p['exe']).startswith(os.path.normcase(BASE) + os.sep):
        return 'claudia'
    if yo and p['user'] != yo:
        return 'otro_usuario'
    if p['pid'] in (0, 4):
        return 'sistema'
    return None


# lo que Claudia lanza y es parte de él (Claude 3D, la voz RVC, el intérprete, cada "claude -p" y lo que este corre).
# Los programas que Claude abre por pedido ("abre el bloc de notas") NO: esos son del usuario y se pueden cerrar.
PIEZAS_CLAUDIA = CLAUDIA | CLAUDE | {'conhost.exe', 'cmd.exe', 'powershell.exe', 'pwsh.exe', 'bash.exe', 'node.exe',
                                   'sh.exe', 'git.exe', 'rg.exe'}


def _propios(procs):
    """Claudia (este proceso), sus ancestros y sus piezas (descendientes que son Python, Electron, Claude o consolas)."""
    hijos = _hijos(procs)
    yo = os.getpid()
    s = {yo} | set(_ancestros(yo, procs))
    pendientes = [yo]
    while pendientes:
        pid = pendientes.pop()
        for c in hijos.get(pid, ()):
            if c not in s and procs[c]['name'] in PIEZAS_CLAUDIA:
                s.add(c)
                pendientes.append(c)
    return s


def _clave(pid, procs):
    p = procs[pid]
    n = p['name']
    vistos = set()
    while n in AYUDANTES and p['ppid'] in procs and p['ppid'] not in vistos:
        vistos.add(p['ppid'])
        p = procs[p['ppid']]
        n = p['name']
    return MISMO.get(n) or n


def _descripcion(ruta, _cache={}):
    """FileDescription del .exe ("Discord", "Google Chrome") o ''."""
    if not ruta:
        return ''
    if ruta in _cache:
        return _cache[ruta]
    texto = ''
    try:
        ver = ctypes.windll.version
        tam = ver.GetFileVersionInfoSizeW(ruta, None)
        if tam:
            buf = ctypes.create_string_buffer(tam)
            if ver.GetFileVersionInfoW(ruta, 0, tam, buf):
                p, largo = ctypes.c_void_p(), w.UINT()
                if ver.VerQueryValueW(buf, '\\VarFileInfo\\Translation', ctypes.byref(p), ctypes.byref(largo)) \
                        and largo.value >= 4:
                    lang, cp = struct.unpack('<HH', ctypes.string_at(p.value, 4))
                    if ver.VerQueryValueW(buf, '\\StringFileInfo\\%04x%04x\\FileDescription' % (lang, cp),
                                          ctypes.byref(p), ctypes.byref(largo)) and largo.value:
                        texto = ctypes.wstring_at(p.value, largo.value).rstrip('\0').strip()
    except Exception:
        texto = ''
    _cache[ruta] = texto
    return texto


def nombre_de(exe_nombre, ruta=''):
    n = (exe_nombre or '').lower()
    if n in NOMBRES:
        return NOMBRES[n]
    d = _descripcion(ruta)
    if d and len(d) <= 40 and not re.search(r'\b(host|helper|service|launcher stub|runtime)\b', d, re.I):
        return d
    base = os.path.splitext(exe_nombre or '')[0]
    return base[:1].upper() + base[1:] if base else 'ese programa'


def _sin_articulo(nombre):
    return re.sub(r'^(el|la|los|las) ', '', nombre or '')


def _pronombre(nombre):
    return 'la' if re.match(r'^(la|las) ', nombre or '') else 'lo'


def _aumid(hwnd):
    try:
        from win32com.propsys import propsys, pscon
        ps = propsys.SHGetPropertyStoreForWindow(int(hwnd), propsys.IID_IPropertyStore)
        return str(ps.GetValue(pscon.PKEY_AppUserModel_ID).GetValue() or '').lower()
    except Exception:
        return ''


def _clase(hwnd):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, b, 256)
    return b.value


def _titulo(hwnd):
    largo = user32.GetWindowTextLengthW(hwnd)
    b = ctypes.create_unicode_buffer(largo + 1)
    user32.GetWindowTextW(hwnd, b, largo + 1)
    return b.value


def _pid(hwnd):
    pid = w.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def _cloaked(hwnd):
    v = ctypes.c_int(0)
    try:
        ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        return False
    return bool(v.value)


def _pid_uwp(hwnd, pid_marco):
    """Proceso real de una app de la tienda (su ventana la dibuja ApplicationFrameHost)."""
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(h, _):
        p = _pid(h)
        if p and p != pid_marco:
            res.append(p)
            return False
        return True
    user32.EnumChildWindows(hwnd, cada, 0)
    return res[0] if res else None


def ventanas():
    """[(hwnd, título, pid, clase)] de las ventanas de programas (visibles o minimizadas), de arriba hacia abajo."""
    res = []

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def cada(hwnd, _):
        if not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, GW_OWNER):
            return True
        if user32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW or _cloaked(hwnd):
            return True
        if not user32.GetWindowTextLengthW(hwnd):
            return True
        clase = _clase(hwnd)
        if clase in ('Progman', 'WorkerW', 'Shell_TrayWnd', 'Shell_SecondaryTrayWnd'):
            return True
        res.append((hwnd, _titulo(hwnd), _pid(hwnd), clase))
        return True
    user32.EnumWindows(cada, 0)
    return res


def _config():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def programas(procs=None, con_ventanas=None):
    """{clave: grupo}. grupo = {clave, nombre, exes, pids {pid: ctime}, ventanas [(hwnd, título)], mem, motivo, docs,
 juego, tipo ('proceso' | 'ventanas' | 'brave'), uwp, no_forzar}."""
    procs = procs if procs is not None else _procesos()
    yo = _usuario()
    propios = _propios(procs)
    hijos = _hijos(procs)
    try:
        import modo_juego
        extra = _config().get('juegos_extra_exe') or []
    except Exception:
        modo_juego, extra = None, []
    grupos = {}

    def grupo(clave, nombre, tipo='proceso'):
        g = grupos.get(clave)
        if g is None:
            g = grupos[clave] = {'clave': clave, 'nombre': nombre, 'exes': set(), 'pids': {}, 'ventanas': [],
                                 'mem': 0, 'motivo': None, 'docs': False, 'juego': False, 'tipo': tipo, 'uwp': False,
                                 'no_forzar': None, 'rutas': set()}
        return g

    for pid, p in procs.items():
        clave = _clave(pid, procs)
        g = grupo(clave, None)
        g['exes'].add(p['name'])
        g['pids'][pid] = p['ctime']
        g['mem'] += p['mem']
        if p['exe'] and (p['name'] == clave or not g['rutas']):
            g['rutas'].add(p['exe'])
        motivo = _motivo_proceso(p, procs, yo, propios)
        if motivo == 'otro_usuario':
            g['ajenos'] = g.get('ajenos', 0) + 1        # p. ej. steamservice.exe (servicio): no protege a Steam
        elif motivo and not g['motivo']:
            g['motivo'] = motivo
        else:
            g['mios'] = g.get('mios', 0) + 1
        if modo_juego is not None and p['exe'] and modo_juego.es_juego(p['exe'], extra):
            g['juego'] = True
            g['nombre_juego'] = modo_juego._nombre(p['exe'])
    for g in grupos.values():
        if not g['motivo'] and g.get('ajenos') and not g.get('mios'):
            g['motivo'] = 'otro_usuario'
    # consolas y programas donde corre Claude, Claudia o la consola de Claude (VS Code con Claude adentro, etc.)
    for g in grupos.values():
        if g['motivo']:
            continue
        for pid in list(g['pids']):
            for d in _descendientes(pid, hijos):
                if _motivo_proceso(procs[d], procs, yo, propios) in ('claudia', 'claude'):
                    g['motivo'] = 'consola'
                    break
            if g['motivo']:
                break
    # las consolas de Windows (Terminal, cmd, PowerShell): Windows las abre "por encargo" y no quedan como padres de lo
    # que corre adentro, así que se protegen todas si hay un Claude Code o un Python que no es de Claudia corriendo, o
    # si Claudia mismo corre en una consola (Claudia.bat, para depurar)
    hay_consola = any(p['name'] in ('claude.exe', 'python.exe', 'node.exe') and p['pid'] not in propios and
                      (not yo or p['user'] == yo) for p in procs.values()) or \
        any(procs[a]['name'] in TERMINALES for a in _ancestros(os.getpid(), procs))
    if hay_consola:
        for g in grupos.values():
            if g['clave'] in TERMINALES and not g['motivo']:
                g['motivo'] = 'consola'
    # ventanas -> grupo (las apps de Brave y las carpetas son grupos aparte: solo se cierran sus ventanas)
    for hwnd, titulo, pid, clase in (con_ventanas if con_ventanas is not None else ventanas()):
        p = procs.get(pid)
        if p is None:
            continue
        if p['name'] == 'applicationframehost.exe':
            real = _pid_uwp(hwnd, pid)
            if not real or real not in procs:
                continue                        # app de la tienda suspendida: la ventana es un marco vacío
            p, pid = procs[real], real
            grupos[_clave(pid, procs)]['uwp'] = True
        clave = _clave(pid, procs)
        if p['name'] == 'brave.exe':
            a = _aumid(hwnd)
            if YTM_AUMID in a:
                g = grupo('youtube music', 'YouTube Music', 'ventanas')
                g['no_forzar'] = 'YouTube Music vive dentro de Brave: forzarla cerraría Brave entero'
            elif YT_APP_AUMID in a:
                g = grupo('app youtube', 'la app de YouTube', 'ventanas')
                g['no_forzar'] = 'la app de YouTube vive dentro de Brave'
            elif '_crx_' in a:
                g = grupo('app brave ' + titulo, 'la app %s' % titulo.split(' - ')[0][:40], 'ventanas')
                g['no_forzar'] = 'esa app vive dentro de Brave'
            else:
                g = grupos[clave]
                g['tipo'] = 'brave'
                g['no_forzar'] = 'a Brave no lo fuerzo; ciérralo con la X si se queda pegado'
            g['ventanas'].append((hwnd, titulo))
            g['exes'].add('brave.exe')
            continue
        if p['name'] == 'explorer.exe':
            if clase == 'CabinetWClass':
                g = grupo('carpetas', 'el Explorador de archivos', 'ventanas')
                g['no_forzar'] = 'el Explorador es parte de Windows'
                g['ventanas'].append((hwnd, titulo))
            continue
        grupos[clave]['ventanas'].append((hwnd, titulo))
    for g in grupos.values():
        if g['nombre'] is None:
            ruta = next(iter(g['rutas']), '')
            exe = g['clave'] if (g['clave'] in g['exes'] or g['clave'] in NOMBRES) else next(iter(g['exes']), g['clave'])
            g['nombre'] = g.get('nombre_juego') if g['juego'] else nombre_de(exe, ruta)
        g['docs'] = bool(DOCUMENTOS.match(g['clave'])) or any(DOCUMENTOS.match(e) for e in g['exes'])
    return grupos


def motivo_pid(pid):
    """Por qué no se puede cerrar ese proceso (texto) o None. Para el guardia (Stop-Process -Id, taskkill /pid)."""
    try:
        procs = _procesos()
    except Exception:
        return None
    pid = int(pid)
    if pid not in procs:
        return None
    g = programas(procs, con_ventanas=[]).get(_clave(pid, procs))
    m = g and g['motivo']
    return MOTIVOS.get(m) if m else None


# ----------------------------------------------------------------- buscar lo que se pidió
def _frente(grupos):
    """(grupo, hwnd, título) de la ventana de adelante (la de Claude y Claudia no cuentan) o (None, None, None)."""
    fg = user32.GetForegroundWindow()
    orden = []
    for g in grupos.values():
        for hwnd, t in g['ventanas']:
            orden.append((hwnd, t, g))
    por_hwnd = {h: (t, g) for h, t, g in orden}
    if fg in por_hwnd and por_hwnd[fg][1]['motivo'] != 'claudia':
        t, g = por_hwnd[fg]
        return g, fg, t
    for hwnd, titulo, _pid_, _c in ventanas():            # de arriba hacia abajo
        if hwnd in por_hwnd and not user32.IsIconic(hwnd):
            t, g = por_hwnd[hwnd]
            if g['motivo'] != 'claudia':
                return g, hwnd, t
    return None, None, None


def _puntaje(q, texto):
    try:
        from rapidfuzz import fuzz
        return fuzz.ratio(q, texto)
    except Exception:
        import difflib
        return 100 * difflib.SequenceMatcher(None, q, texto).ratio()


def _alias_exes(q):
    for patron, exes in ALIAS:
        if re.match(r'^(?:%s)$' % patron, q):
            return exes
    return None


def _prohibido_dicho(q):
    for patron, motivo in PROHIBIDO_DICHO:
        if re.search(patron, q):
            return motivo
    return None


def buscar(consulta, grupos=None):
    """-> {'grupo', 'ventanas' (subconjunto o None), 'seguro'} | {'prohibido': motivo, 'nombre'} |
 {'no_abierto': nombre} | {'no_encontre': consulta} | {'delegar': 'youtube'|'brave'}."""
    q = _limpiar(consulta)
    grupos = grupos if grupos is not None else programas()
    if not q:
        return {'no_encontre': consulta}
    if JUEGO.match(q) or q in ('juego', 'partida', 'videojuego'):
        juegos = [g for g in grupos.values() if g['juego'] and not g['motivo']]
        if not juegos:
            return {'no_abierto': 'ningún juego', 'juego': True}
        frente, _, _ = _frente(grupos)
        g = frente if frente in juegos else max(juegos, key=lambda x: (bool(x['ventanas']), x['mem']))
        return {'grupo': g, 'ventanas': None, 'seguro': True}
    if REFERENCIA.match(q) or REFERENCIA.match(normalizar(consulta)):
        g, hwnd, titulo = _frente(grupos)
        if g is None:
            return {'no_encontre': 'una ventana al frente'}
        if g['motivo']:
            return {'prohibido': g['motivo'], 'nombre': g['nombre']}
        if g['tipo'] == 'brave':
            return {'delegar': 'brave'}
        return {'grupo': g, 'ventanas': [hwnd], 'seguro': False, 'titulo': titulo}
    if YTM.match(q) or q in ('youtube music', 'yt music'):
        g = grupos.get('youtube music')
        return {'grupo': g, 'ventanas': None, 'seguro': True} if g else {'no_abierto': 'YouTube Music'}
    if q in ('youtube', 'la app de youtube'):
        return {'delegar': 'youtube'}
    if q in ('brave', 'navegador', 'el navegador', 'internet'):
        return {'delegar': 'brave'}
    if CARPETAS.match(q) or q in ('explorador', 'explorador de archivos', 'carpetas', 'explorer'):
        g = grupos.get('carpetas')
        return {'grupo': g, 'ventanas': None, 'seguro': True} if g else {'no_abierto': 'ninguna carpeta'}
    motivo = _prohibido_dicho(q)
    if motivo:
        return {'prohibido': motivo, 'nombre': consulta}
    exes = _alias_exes(q)
    if exes:
        hallados = [g for g in grupos.values() if g['exes'] & exes or g['clave'] in exes]
        hallados = [g for g in hallados if g['ventanas'] or g['tipo'] == 'proceso']
        if not hallados:
            ex = sorted(exes)[0]
            return {'no_abierto': NOMBRES.get(ex) or nombre_de(ex)}
        g = max(hallados, key=lambda x: (not x['motivo'], bool(x['ventanas']), x['mem']))
        if g['motivo']:
            return {'prohibido': g['motivo'], 'nombre': g['nombre']}
        return {'grupo': g, 'ventanas': None, 'seguro': True}
    # parecido: nombre del programa, del .exe o de un juego abierto; después el título de una ventana
    candidatos = []
    for g in grupos.values():
        if not g['ventanas'] and not g['juego'] and g['motivo'] in ('sistema', 'otro_usuario'):
            continue
        nombres = {normalizar(_sin_articulo(g['nombre'])), normalizar(os.path.splitext(g['clave'])[0])}
        if g.get('nombre_juego'):
            nombres.add(normalizar(g['nombre_juego']))
        for nom in nombres:
            if not nom:
                continue
            s = 100 if nom == q else _puntaje(q, nom)
            if len(q) >= 4 and re.search(r'\b%s\b' % re.escape(q), nom):
                s = max(s, 92)
            candidatos.append((s, g, None))
        for hwnd, t in g['ventanas']:
            nt = normalizar(t)
            partes = [normalizar(x) for x in re.split(r'\s+[-–|]\s+', t)]
            if len(q) >= 4 and (q in partes or re.search(r'\b%s\b' % re.escape(q), nt)):
                candidatos.append((90 if q in partes else 86, g, [hwnd]))
    if not candidatos:
        return {'no_encontre': consulta}
    candidatos.sort(key=lambda c: (-c[0], c[2] is not None))
    s, g, vent = candidatos[0]
    if s < 72:
        return {'no_encontre': consulta}
    if g['motivo']:
        return {'prohibido': g['motivo'], 'nombre': g['nombre']}
    if vent and len(g['ventanas']) <= 1:
        vent = None                              # la única ventana del programa: es el programa
    return {'grupo': g, 'ventanas': vent, 'seguro': s >= 85,
            'titulo': next((t for h, t in g['ventanas'] if vent and h == vent[0]), None)}


def _alias_juego(q):
    """'lol' -> 'league of legends' (pc.ALIAS_JUEGOS), sin cargar pc si no está cargado."""
    import sys
    pc = sys.modules.get('pc')
    return getattr(pc, 'ALIAS_JUEGOS', {}).get(q) if pc else None


# ----------------------------------------------------------------- registro (guardia.log)
def _registrar(decision, nivel, resumen, motivo=''):
    if _SIN_REGISTRO['activo']:
        return
    try:
        import guardia
        guardia.registrar(decision, nivel, 'Tareas', resumen, motivo)
    except Exception:
        pass


def _lista_hablada(nombres):
    nombres = [n for n in nombres if n]
    if len(nombres) <= 1:
        return ''.join(nombres)
    return ', '.join(nombres[:-1]) + ' y ' + nombres[-1]


def _objetivo(r):
    g = r['grupo']
    vent = r.get('ventanas')
    hwnds = list(vent) if vent else [h for h, _ in g['ventanas']]
    nombre = g['nombre']
    if vent and r.get('titulo') and g['tipo'] != 'ventanas':
        nombre = '%s (%s)' % (g['nombre'], r['titulo'][:50])
    return {'clave': g['clave'], 'nombre': nombre, 'tipo': g['tipo'], 'pids': dict(g['pids']), 'ventanas': hwnds,
            'subset': bool(vent), 'docs': g['docs'], 'uwp': g['uwp'], 'exes': sorted(g['exes']),
            'no_forzar': g['no_forzar'], 'rutas': sorted(g['rutas']), 'juego': g['juego']}


_SIN_REGISTRO = {'activo': False}


def pedir_cerrar(consultas, forzar=False, registrar=True):
    """(registrar=False: solo clasificar, para el guardia; no anota nada en guardia.log)"""
    _SIN_REGISTRO['activo'] = not registrar
    try:
        return _pedir_cerrar(consultas, forzar)
    finally:
        _SIN_REGISTRO['activo'] = False


def _pedir_cerrar(consultas, forzar=False):
    """Primer paso de "cierra X": busca y decide el nivel.
 -> {'texto', 'hacer': datos} (normal: ya se puede cerrar; 'texto' vacío)
 {'texto', 'pendiente': datos} (delicada: pregunta; con "sí" -> ejecutar(datos))
 {'texto'} (prohibido, no abierto, nada que hacer)
 {'nada': True} (no parece un programa: que lo vea otro)
 {'delegar': 'brave'|'youtube'}"""
    if isinstance(consultas, str):
        consultas = [consultas]
    grupos = programas()
    objetivos, avisos, dudosos, no_encontre = [], [], [], []
    for c in consultas:
        q = _limpiar(c)
        aj = _alias_juego(q)
        r = buscar(c, grupos)
        if aj and 'no_encontre' in r:
            r = buscar(aj, grupos)
        if 'delegar' in r:
            if len(consultas) == 1:
                return {'delegar': r['delegar']}
            avisos.append('%s ciérralo aparte (dime: cierra %s)' % (('Brave', 'Brave') if r['delegar'] == 'brave'
                                                                   else ('YouTube', 'YouTube')))
            continue
        if 'prohibido' in r:
            motivo = MOTIVOS.get(r['prohibido'], r['prohibido'])
            _registrar('niega', 'prohibida', 'cerrar %s' % r['nombre'], motivo)
            avisos.append('No cierro %s: %s.' % (_sin_articulo(r['nombre']) if r['prohibido'] != 'claudia'
                                                 else 'eso', motivo))
            continue
        if 'no_abierto' in r:
            avisos.append('No veo %s abierto.' % r['no_abierto'] if not r.get('juego') else 'No veo ningún juego abierto.')
            continue
        if 'no_encontre' in r:
            no_encontre.append(c)
            continue
        o = _objetivo(r)
        if any(x['clave'] == o['clave'] and x['ventanas'] == o['ventanas'] for x in objetivos):
            continue
        objetivos.append(o)
        if not r.get('seguro'):
            dudosos.append(o)
    if not objetivos:
        if no_encontre and not avisos:
            if len(no_encontre) == 1 and not _parece_programa(no_encontre[0]):
                return {'nada': True}
            return {'texto': 'No encontré %s abierto.' % _lista_hablada(no_encontre)}
        if no_encontre:
            avisos.append('Y no encontré %s.' % _lista_hablada(no_encontre))
        return {'texto': ' '.join(avisos)}
    extra = ' '.join(avisos + (['No encontré %s.' % _lista_hablada(no_encontre)] if no_encontre else []))
    datos = {'accion': 'forzar' if forzar else 'cerrar', 'objetivos': objetivos, 't': time.time()}
    nombres = _lista_hablada([o['nombre'] for o in objetivos])
    docs = [o for o in objetivos if o['docs']]
    resumen = '%s %s' % ('forzar el cierre de' if forzar else 'cerrar', nombres)
    if forzar:
        nf = [o for o in objetivos if o['no_forzar']]
        if nf:
            return {'texto': (extra + ' ' if extra else '') + 'No lo fuerzo: %s.' % nf[0]['no_forzar']}
        pregunta = '¿Cierro %s a la fuerza? Si tiene algo sin guardar, se pierde.' % nombres
        nivel = 'delicada'
    elif len(objetivos) > 1:
        pregunta = '¿Cierro %s?%s' % (nombres, _ojo_docs(docs))
        nivel = 'delicada'
    elif docs:
        pregunta = '¿Cierro %s? Puede tener cosas sin guardar.' % nombres
        nivel = 'delicada'
    elif dudosos:
        pregunta = '¿Cierro %s?' % nombres
        nivel = 'delicada'
    else:
        _registrar('pasa', 'normal', resumen + ' (como con la X)')
        return {'texto': extra, 'hacer': datos}
    _registrar('pregunta', nivel, resumen)
    return {'texto': (extra + ' ' if extra else '') + pregunta, 'pendiente': datos}


def _parece_programa(c):
    """¿Lo que se nombró suena a programa instalado? (si no, "cierra la puerta" no es para mí)."""
    q = _limpiar(c)
    if _alias_exes(q) or _alias_juego(q):
        return True
    import sys
    pc = sys.modules.get('pc')
    try:
        return bool(pc and (pc.buscar_app(q) or pc.buscar_juego(q)))
    except Exception:
        return False


def preguntar_todo(forzar=False):
    """"Cierra todo lo que no uso": los programas con ventana, menos el de adelante, la música, Brave, las consolas y
 lo protegido. Siempre pregunta con la lista."""
    grupos = programas()
    frente, _, _ = _frente(grupos)
    lista = []
    for g in grupos.values():
        if not g['ventanas'] or g['motivo'] or g is frente or g['tipo'] == 'brave' or g['clave'] in MUSICA_APPS \
                or g['clave'] in ('youtube music', 'carpetas') or g['clave'] in TERMINALES:
            continue
        lista.append({'grupo': g, 'ventanas': None, 'seguro': True})
    if not lista:
        return {'texto': 'No veo nada más que cerrar: lo que queda abierto lo estás usando o no lo puedo tocar.'}
    objetivos = [_objetivo(r) for r in lista]
    nombres = _lista_hablada([o['nombre'] for o in objetivos])
    docs = [o['nombre'] for o in objetivos if o['docs']]
    datos = {'accion': 'cerrar', 'objetivos': objetivos, 't': time.time()}
    _registrar('pregunta', 'delicada', 'cerrar lo que no se usa: %s' % nombres)
    return {'texto': '¿Cierro %s?%s Dejo lo que tienes adelante, la música y Brave.' % (
        nombres, _ojo_docs([o for o in objetivos if o['docs']])), 'pendiente': datos}


def _ojo_docs(docs):
    if not docs:
        return ''
    return ' Ojo: %s %s tener cosas sin guardar.' % (_lista_hablada([o['nombre'] for o in docs]),
                                                     'puede' if len(docs) == 1 else 'pueden')


# ----------------------------------------------------------------- cerrar de verdad
def _vivos(pids):
    """Los pids que siguen vivos (y son el mismo proceso: misma hora de inicio)."""
    ps = _psutil()
    res = []
    for pid, ctime in pids.items():
        try:
            p = ps.Process(pid)
            if abs(p.create_time() - ctime) < 1 and p.status() != ps.STATUS_ZOMBIE:
                res.append(pid)
        except Exception:
            pass
    return res


def _ventanas_vivas(hwnds):
    return [h for h in hwnds if user32.IsWindow(h) and user32.IsWindowVisible(h)]


def _cerrar_uno(o):
    """Cierra como con la X. -> 'cerrado' | 'bandeja' (sin ventanas pero sigue) | 'sigue' | 'sin_ventana'."""
    if o['tipo'] == 'brave':
        import pc
        pc.cerrar_ventanas_brave(o['ventanas'])
        return 'sigue' if _ventanas_vivas(o['ventanas']) else 'cerrado'
    steam = 'steam.exe' in o['exes'] and not o['subset']
    if steam:
        ruta = next((r for r in o['rutas'] if r.lower().endswith('\\steam.exe')), '')
        if ruta:
            import subprocess
            subprocess.Popen([ruta, '-shutdown'], creationflags=0x08000000)
    elif not o['ventanas']:
        return 'sin_ventana'
    else:
        for h in o['ventanas']:
            if user32.IsWindow(h):
                user32.PostMessageW(h, WM_CLOSE, 0, 0)
    solo_ventanas = o['subset'] or o['tipo'] == 'ventanas' or o['uwp']
    fin = time.time() + (15 if steam else ESPERA_CIERRE)
    sin_ventanas_desde = None
    while time.time() < fin:
        time.sleep(0.25)
        quedan_v = _ventanas_vivas(o['ventanas'])
        if solo_ventanas:
            if not quedan_v:
                return 'cerrado'
            continue
        if not _vivos(o['pids']):
            return 'cerrado'
        if not quedan_v and not steam:
            sin_ventanas_desde = sin_ventanas_desde or time.time()
            if time.time() - sin_ventanas_desde > 3.0:
                return 'bandeja'
    if solo_ventanas:
        return 'sigue'
    return 'bandeja' if not _ventanas_vivas(o['ventanas']) else 'sigue'


def _forzar_uno(o):
    """Termina el proceso y sus hijos (revisa antes que nada sea protegido). -> (ok, texto_si_no)."""
    if o.get('no_forzar'):
        return False, 'No lo fuerzo: %s.' % o['no_forzar']
    ps = _psutil()
    procs = _procesos()
    yo = _usuario()
    propios = _propios(procs)
    hijos = _hijos(procs)
    vivos = [p for p in _vivos(o['pids']) if p in procs]
    todos = set(vivos)
    for p in vivos:
        todos |= _descendientes(p, hijos)
    for pid in list(todos):
        m = _motivo_proceso(procs[pid], procs, yo, propios)
        if m == 'otro_usuario':
            todos.discard(pid)                  # un servicio de Windows del programa: no es mío, no se toca
            continue
        if m:
            _registrar('niega', 'prohibida', 'forzar %s (%s)' % (o['nombre'], procs[pid]['name']), MOTIVOS[m])
            return False, 'No lo fuerzo: %s, y ahí corre algo que no toco (%s).' % (_sin_articulo(o['nombre']),
                                                                                  MOTIVOS[m])
    if not todos:
        return True, ''
    objetos = []
    for pid in sorted(todos, key=lambda x: -len(_ancestros(x, procs))):       # primero los hijos
        try:
            pr = ps.Process(pid)
            pr.terminate()
            objetos.append(pr)
        except Exception:
            pass
    _, quedan = ps.wait_procs(objetos, timeout=ESPERA_FORZAR)
    if quedan:
        return False, 'No pude cerrar %s ni a la fuerza (quizás necesita permisos de administrador).' % \
            _sin_articulo(o['nombre'])
    return True, ''


def ejecutar(datos):
    """Hace lo pedido (ya confirmado si era delicada). -> {'texto', 'pendiente' (datos para forzar) opcional}."""
    objetivos = datos.get('objetivos') or []
    if datos.get('accion') == 'forzar':
        hechos, fallas = [], []
        for o in objetivos:
            ok, txt = _forzar_uno(o)
            (hechos if ok else fallas).append((o, txt))
        _registrar('permite', 'delicada', 'forzar el cierre de %s: %d de %d' % (
            _lista_hablada([o['nombre'] for o in objetivos]), len(hechos), len(objetivos)))
        partes = []
        if hechos:
            partes.append('Listo, cerré %s a la fuerza.' % _lista_hablada([o['nombre'] for o, _ in hechos]))
        partes += [t for _, t in fallas]
        return {'texto': ' '.join(partes)}
    cerrados, bandeja, siguen, sin_ventana = [], [], [], []
    for o in objetivos:
        if o['tipo'] != 'proceso' or o['subset'] or o['uwp']:
            o = dict(o, no_forzar=o.get('no_forzar') or ('es solo una ventana de %s' % _sin_articulo(o['nombre'])
                                                         if o['subset'] else None))
        estado = _cerrar_uno(o)
        {'cerrado': cerrados, 'bandeja': bandeja, 'sigue': siguen, 'sin_ventana': sin_ventana}[estado].append(o)
    _registrar('pasa' if not datos.get('confirmado') else 'permite', 'normal' if not datos.get('confirmado')
               else 'delicada', 'cerrar %s: cerrados %d, en la bandeja %d, siguen %d, sin ventana %d' % (
                   _lista_hablada([o['nombre'] for o in objetivos]), len(cerrados), len(bandeja), len(siguen),
                   len(sin_ventana)))
    partes = []
    if cerrados:
        partes.append('Listo, cerré %s.' % _lista_hablada([o['nombre'] for o in cerrados]))
    forzables = [o for o in bandeja + siguen + sin_ventana if not o.get('no_forzar')]
    for o in bandeja:
        partes.append('%s se escondió junto al reloj, pero sigue abierto.' % _mayuscula(o['nombre']))
    for o in sin_ventana:
        partes.append('%s no tiene ventana: está escondido junto al reloj.' % _mayuscula(o['nombre']))
    for o in siguen:
        if o['docs']:
            partes.append('%s no se cerró: puede que te esté preguntando si guardas. Míralo en la pantalla.'
                          % _mayuscula(o['nombre']))
        else:
            partes.append('%s no se quiere cerrar.' % _mayuscula(o['nombre']))
    for o in bandeja + siguen + sin_ventana:
        if o.get('no_forzar'):
            partes.append('No %s fuerzo: %s.' % (_pronombre(o['nombre']), o['no_forzar']))
    if not forzables:
        return {'texto': ' '.join(partes) or 'Listo.'}
    nombres = _lista_hablada([o['nombre'] for o in forzables])
    uno = forzables[0]['nombre'] if len(forzables) == 1 else ''
    if len(forzables) == 1 and forzables[0] in bandeja + sin_ventana:
        pregunta = '¿%s cierro del todo?' % _pronombre(uno).capitalize()
    elif len(forzables) == 1:
        pregunta = '¿%s fuerzo?' % _pronombre(uno).capitalize()
    else:
        pregunta = '¿Los fuerzo (%s)?' % nombres
    if any(o['docs'] for o in forzables):
        pregunta += ' Ojo: se pierde lo que no guardaste.'
    _registrar('pregunta', 'delicada', 'forzar el cierre de %s' % nombres)
    return {'texto': ' '.join(partes + [pregunta]),
            'pendiente': {'accion': 'forzar', 'objetivos': forzables, 't': time.time()}}


def _mayuscula(t):
    return t[:1].upper() + t[1:] if t else t


# ----------------------------------------------------------------- consumo
def _tamano(b):
    gb = b / 2 ** 30
    if gb >= 1:
        return ('%.1f GB' % gb).replace('.', ',')
    return '%d MB' % max(1, round(b / 2 ** 20))


def _con_cpu(procs, segundos=0.8):
    """Agrega 'cpu' (% del total del PC) a cada proceso, midiendo durante unos segundos."""
    ps = _psutil()
    for p in procs.values():
        try:
            p['proc'].cpu_percent(None)
        except Exception:
            pass
    time.sleep(segundos)
    nucleos = ps.cpu_count() or 1
    for p in procs.values():
        try:
            p['cpu'] = p['proc'].cpu_percent(None) / nucleos
        except Exception:
            p['cpu'] = 0.0


def _sin_trabajo_del_momento(procs, pids):
    """31-10 ("Claude usa el 27 %"): al medirse a sí misma, Claude cuenta el `claude -p` que acaba de entender la orden
 y su propio hilo midiendo. Para Claude solo cuentan las piezas fijas (Claudia, voz, avatar), no claude.exe."""
    return [p for p in pids if p in procs and not procs[p]['name'].startswith('claude')]


def _resumen_grupos(con_cpu=True):
    procs = _procesos(memoria=True)
    if con_cpu:
        _con_cpu(procs, 2.0)       # 31-10: 0,8 s exageraba cualquier momento de esfuerzo
    grupos = programas(procs)
    filas = {}
    for g in grupos.values():
        if g['tipo'] == 'ventanas':
            continue
        if g['motivo'] in ('sistema', 'otro_usuario', 'antivirus'):
            clave, nombre = 'windows', 'Windows'
        elif g['motivo'] == 'claudia':
            clave, nombre = 'claude', 'yo (Claude, con mi voz y mi oído)'
        elif g['motivo'] == 'nvidia':
            clave, nombre = 'nvidia', 'NVIDIA (con Broadcast)'
        else:
            clave, nombre = g['clave'], g['nombre']
        f = filas.setdefault(clave, {'nombre': nombre, 'mem': 0, 'cpu': 0.0, 'g': g})
        f['mem'] += g['mem']
        pids = _sin_trabajo_del_momento(procs, g['pids']) if clave == 'claude' else [p for p in g['pids'] if p in procs]
        f['cpu'] += sum(procs[p].get('cpu', 0.0) for p in pids)
    return filas, grupos


def consumo():
    filas, _ = _resumen_grupos()
    ps = _psutil()
    vm = ps.virtual_memory()
    utiles = [f for k, f in filas.items() if k != 'windows']
    por_mem = sorted(utiles, key=lambda f: -f['mem'])[:4]
    por_cpu = [f for f in sorted(utiles, key=lambda f: -f['cpu']) if f['cpu'] >= 1.0][:3]
    texto = 'Tienes ocupada el %d %% de la memoria. Lo que más usa: %s.' % (
        round(vm.percent), _lista_hablada(['%s con %s' % (f['nombre'], _tamano(f['mem'])) for f in por_mem]))
    if por_cpu:
        texto += ' Del procesador: %s.' % _lista_hablada(['%s %d %%' % (f['nombre'], round(f['cpu'])) for f in por_cpu])
    else:
        texto += ' El procesador está tranquilo.'
    _registrar('pasa', 'normal', 'consumo de programas')
    # corto (30-10, "es mucho texto"): los 3 que más memoria usan, nombres cortos y números redondos; el texto de
    # arriba queda para "dame el detalle" (salud_pc.detalle)
    try:
        import salud_pc
        salud_pc.recordar_detalle(texto)
    except Exception:
        pass
    # (plantillas fijas con solo nombres de programas y números: así el japonés fijo las encuentra)
    cortos = {'yo (Claude, con mi voz y mi oído)': 'Claude', 'NVIDIA (con Broadcast)': 'NVIDIA'}
    top = [(cortos.get(f['nombre'], f['nombre']), _tamano_corto(f['mem'])) for f in por_mem[:3]]
    partes = []
    if vm.percent >= 85:
        partes.append('Ojo: la memoria está al %d %%.' % round(vm.percent))
    if len(top) >= 3:
        partes.append('Lo que más memoria usa: %s con %s, %s con %s y %s con %s.' % (
            top[0][0], top[0][1], top[1][0], top[1][1], top[2][0], top[2][1]))
    elif len(top) == 2:
        partes.append('Lo que más memoria usa: %s con %s y %s con %s.' % (top[0][0], top[0][1], top[1][0], top[1][1]))
    elif top:
        partes.append('Lo que más memoria usa: %s con %s.' % top[0])
    pesado = next((f for f in por_cpu if f['cpu'] >= 25), None)
    if pesado:
        partes.append('Y %s usa el %d %% del procesador.' % (cortos.get(pesado['nombre'], pesado['nombre']),
                                                           round(pesado['cpu'])))
    return ' '.join(partes) or texto


def _tamano_corto(b):
    """Redondo para hablar: "3,7 GB", "12 GB", "350 MB"."""
    gb = b / 2 ** 30
    return '%d GB' % round(gb) if gb >= 10 else _tamano(b).replace(',0 GB', ' GB')


def consumo_de(consulta):
    procs = _procesos(memoria=True)
    _con_cpu(procs, 0.6)
    grupos = programas(procs)
    r = buscar(consulta, grupos)
    if 'delegar' in r:                           # Brave o YouTube (pestañas de Brave): lo de Brave entero
        g = grupos.get('brave.exe')
        r = {'grupo': g} if g else {'no_abierto': 'Brave'}
    if 'grupo' not in r:
        if 'prohibido' in r and r['prohibido'] == 'claudia':
            filas, _ = _resumen_grupos(False)
            f = filas.get('claude')
            return 'Yo uso %s de memoria, contando mi voz y mi oído.' % _tamano(f['mem']) if f else 'No sé cuánto uso.'
        nombre = r.get('nombre') or r.get('no_abierto') or consulta
        if 'prohibido' in r:
            g = next((x for x in grupos.values() if x['nombre'] == r.get('nombre')), None)
            if g:
                cpu = sum(procs[p].get('cpu', 0.0) for p in g['pids'] if p in procs)
                return '%s usa %s de memoria y %d %% del procesador.' % (_mayuscula(g['nombre']), _tamano(g['mem']),
                                                                        round(cpu))
        return 'No veo %s abierto.' % nombre
    g = r['grupo']
    if g['tipo'] == 'ventanas':
        return '%s vive dentro de Brave, así que su consumo va sumado al de Brave.' % _mayuscula(g['nombre'])
    cpu = sum(procs[p].get('cpu', 0.0) for p in g['pids'] if p in procs)
    _registrar('pasa', 'normal', 'consumo de %s' % g['nombre'])
    return '%s usa %s de memoria y %d %% del procesador.' % (_mayuscula(g['nombre']), _tamano(g['mem']), round(cpu))


def listar():
    grupos = programas()
    con_v = [g for g in grupos.values() if g['ventanas'] and g['motivo'] != 'claudia']
    orden = []
    for hwnd, _t, _p, _c in ventanas():
        g = next((x for x in con_v if any(h == hwnd for h, _ in x['ventanas'])), None)
        if g is not None and g not in orden:
            orden.append(g)
    nombres = [_sin_articulo(g['nombre']) if len(orden) > 1 else g['nombre'] for g in orden]
    alias_bandeja = set().union(*[e for _, e in ALIAS if e & {'discord.exe', 'steam.exe', 'spotify.exe', 'whatsapp.exe',
                                                               'epicgameslauncher.exe', 'riotclientservices.exe',
                                                               'battle.net.exe', 'medal.exe', 'overwolf.exe'}])
    bandeja = [g['nombre'] for g in grupos.values() if not g['ventanas'] and not g['motivo'] and g['clave'] in alias_bandeja]
    _registrar('pasa', 'normal', 'listar programas abiertos')
    if not nombres:
        texto = 'No tienes programas con ventana abiertos.'
    elif len(nombres) <= 8:
        texto = 'Tienes %d programa%s abierto%s: %s.' % (len(nombres), 's' if len(nombres) > 1 else '',
                                                       's' if len(nombres) > 1 else '', _lista_hablada(nombres))
    else:
        texto = 'Tienes %d programas abiertos; los primeros: %s.' % (len(nombres), _lista_hablada(nombres[:6]))
    if bandeja:
        texto += ' Y junto al reloj: %s.' % _lista_hablada(bandeja)
    return texto


# ----------------------------------------------------------------- para el guardia (pc_cli.py)
def clasificar_cli(args):
    """args de pc_cli.py (sin la orden): -> {'nivel', 'descripcion', 'motivo'?}. Nivel igual al de la voz."""
    orden = (args[0] if args else '').lower().strip().lstrip('-')
    resto = ' '.join(args[1:]).replace('--si', '').strip()
    if orden in ('programas', 'consumo', 'tareas', 'procesos'):
        return {'nivel': 'normal', 'descripcion': 'ver los programas abiertos'}
    forzar = orden in ('cerrar_forzar', 'forzar', 'forzar_cierre')
    partes = [p for p in re.split(r'\s*,\s*|\s+y\s+', resto) if p.strip()]
    if not partes:
        return {'nivel': 'normal', 'descripcion': 'nada que cerrar'}
    if len(partes) == 1 and re.match(r'^(todo|todo lo que no uso)$', normalizar(partes[0])):
        return {'nivel': 'delicada', 'descripcion': 'cerrar todos los programas que no está usando'}
    d = pedir_cerrar(partes, forzar, registrar=False)
    if d.get('nada') or (not d.get('hacer') and not d.get('pendiente') and not d.get('delegar')):
        # prohibido o no encontrado: si hay algo prohibido, se niega aquí mismo
        if 'No cierro' in (d.get('texto') or ''):
            m = re.search(r'No cierro ([^:]+): ([^.]+)', d['texto'])
            return {'nivel': 'prohibida', 'descripcion': 'cerrar %s' % (m.group(1) if m else 'eso'),
                    'motivo': 'cerrar %s (%s)' % (m.group(1), m.group(2)) if m else 'cerrar algo protegido'}
        return {'nivel': 'normal', 'descripcion': d.get('texto') or 'nada que cerrar'}
    if d.get('hacer'):
        return {'nivel': 'normal', 'descripcion': 'cerrar %s' % _lista_hablada([o['nombre'] for o in d['hacer']['objetivos']])}
    if d.get('delegar'):
        return {'nivel': 'normal', 'descripcion': 'cerrar %s' % d['delegar']}
    objs = d['pendiente']['objetivos']
    nombres = _lista_hablada([o['nombre'] for o in objs])
    if forzar:
        desc = 'cerrar a la fuerza %s (si tiene algo sin guardar, se pierde)' % nombres
    elif any(o['docs'] for o in objs):
        desc = 'cerrar %s (puede tener cosas sin guardar)' % nombres
    else:
        desc = 'cerrar %s' % nombres
    return {'nivel': 'delicada', 'descripcion': desc}
