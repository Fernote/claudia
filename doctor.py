"""Doctor de Claudia (13-11, idea 1 de informes\\ideas_domain_20261030.md): revisa la salud de Claudia SOLO LEYENDO y
avisa qué está roto. NUNCA arregla nada solo, nunca lee el contenido de llaves/tokens (solo si el archivo existe) y
nunca toca config.json. 0 tokens.

Revisa: guardia conectado (ajustes-claude-p.json: PreToolUse "*" -> guardia.py que existe y compila, python del hook,
claudeMdExcludes), mcp-vacio.json vacío, trabajo\\ sin CLAUDE.md ni .claude\\, llaves (existencia), extensión de
Brave (host nativo en el registro HKCU + brave_claude\\ sin nada que empiece con "_"), accesos directos de arranque,
servidor RVC 5055, VOICEVOX, micrófono configurado, espacio en C: y D:, tamaño de los logs, modelos de Whisper,
config.json válido y claves que ningún archivo usa, archivos .py de la raíz que no compilan, fallas de las últimas 24 h
en claudia-errores.log.
13-11 tarde (doctor2): autoprueba VIVA del guardia (corre guardia.py con pedidos simulados por la misma entrada del
hook, en una carpeta de permisos/log aparte; solo 1 línea "(doctor)" en guardia.log), huella de los archivos de
seguridad (memoria\\doctor_huellas.json; cambio sin respaldo del mismo día = posible cambio no autorizado), latidos de
las tareas automáticas (última vez en claudia.log), Claude fuera de la barra de tareas (solo lee) y chequeo rápido al
arrancar (config "doctor_al_iniciar", false por defecto: solo escribe en claudia.log).

Niveles: "ok", "aviso" (informativo, no cuenta como problema) y "problema" (lo que se dice en voz).
Voz: "Claude, revisa si estás bien" / "¿estás bien?" / "haz un chequeo" (claudia.py _comando_doctor).
Consola: venv\\Scripts\\python.exe doctor.py [--sin-informe] [--aceptar-huellas] (código 1 si hay problemas)
Informe: informes\\doctor_ultimo.md. Prueba: pruebas\\prueba_doctor.py
"""
import datetime as dt
import glob
import hashlib
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
INFORME = os.path.join(BASE, 'informes', 'doctor_ultimo.md')
GB = 1024 ** 3
LOG_MAX_MB = 5                       # los logs rotan a 512 KB: más de esto = la rotación no anda
VENTANA_ERRORES_H = 24

# ----------------------------------------------------------------- frases
_PREFIJO = re.compile(r'^(?:(?:oye|hey|ey|claude|claudia|claude|claude|claude|claude|y|ya|ahora|porfa|por favor|puedes|'
                      r'podrias|me puedes|quiero que|necesito que|hola)\s+)+')
_SUFIJO = re.compile(r'(?:\s+(?:claude|porfa|por favor|ahora|ya|un momento|rapido|altiro|al tiro))+$')
_FRASES = re.compile(
    r'(?:'
    r'(?:revisa|revisame|chequea|verifica|comprueba|fijate|mira)\s+(?:si|que)\s+(?:estas|estai|esta todo|todo esta)'
    r'\s+bien(?:\s+(?:tu|contigo|por dentro|funcionando))?'
    r'|chequeate|chequeate entera|diagnosticate'      # "revísate" sola = automejoras (REVISA_MEJORAR de claudia.py)
    r'|(?:haz|hazte|hace|hagamos|corre|haces|te haces|puedes hacer|hazme)\s+(?:un|el|tu)\s+'
    r'(?:chequeo|diagnostico|autodiagnostico|check ?up|control)'
    r'(?:\s+(?:general|completo|de salud|de ti|tuyo|interno|de claudia|de claude|del sistema|de tu sistema))?'
    r'|(?:chequeo|diagnostico|autodiagnostico)(?:\s+(?:general|completo|de salud|interno))?'
    r'|(?:estas|estai|te sientes|te encuentras|andas)\s+bien'
    r'|(?:funcionas|estas funcionando|andas funcionando)\s+bien'
    r'|(?:esta|anda)\s+todo\s+bien\s+(?:contigo|por dentro|en tu sistema)'
    r'|(?:tienes|hay)\s+algo\s+(?:roto|malo|fallando)(?:\s+(?:en ti|por dentro))?'
    r'|revisa\s+(?:tu salud|tus sistemas|tu sistema|que no tengas nada roto)'
    r')')
# objetos ajenos: "¿está bien el disco?" (salud_pc), "revisa si estás bien sentado" (cámara), "chequeo del PC"...
_AJENO = re.compile(r'\b(pc|computador|computadora|compu|equipo|disco|discos|grafica|tarjeta|ssd|ortografia|texto|'
                    r'codigo|mensaje|sentad[oa]|postura|internet|wifi|red|calendario|celular|telefono|auto|perro|gato|'
                    r'gatito|mascota|tu mama|el|ella|ellos|yo)\b')


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def entender(t):
    """True si la frase pide el chequeo de Claudia. Conservador: "¿cómo estás?" / "todo bien" son charla (no)."""
    n = normalizar(t)
    n = _SUFIJO.sub('', _PREFIJO.sub('', n)).strip()
    if not n or len(n.split()) > 10:
        return False
    if _AJENO.search(n):
        return False
    return bool(_FRASES.fullmatch(n))


# ----------------------------------------------------------------- ayudas (todo solo lectura; las pruebas las cambian)
def _r(id_, nombre, nivel, detalle, corto=''):
    return {'id': id_, 'nombre': nombre, 'nivel': nivel, 'detalle': detalle, 'corto': corto}


def _leer_json(ruta):
    with open(ruta, encoding='utf-8-sig') as f:
        return json.load(f)


def _compila(ruta):
    """None si compila (en memoria: no crea __pycache__), si no el error."""
    try:
        with open(ruta, 'rb') as f:
            compile(f.read(), ruta, 'exec', dont_inherit=True)
        return None
    except SyntaxError as e:
        return 'línea %s: %s' % (e.lineno, e.msg)
    except Exception as e:
        return str(e)[:150]


def _leer_registro(llave):
    """Valor por defecto de HKCU\\<llave> o None (solo lectura)."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, llave, 0, winreg.KEY_READ) as k:
            return winreg.QueryValueEx(k, '')[0]
    except Exception:
        return None


def _puerto_abierto(puerto, host='127.0.0.1', espera=0.6):
    try:
        with socket.create_connection((host, int(puerto)), timeout=espera):
            return True
    except Exception:
        return False


def _microfonos():
    import sounddevice as sd
    return [d['name'] for d in sd.query_devices() if d.get('max_input_channels', 0) > 0]


def _libre(unidad):
    return shutil.disk_usage(unidad).free


def leer_lnk(ruta):
    """Lee un acceso directo .lnk sin COM (formato MS-SHLLINK): {'destino', 'argumentos', 'carpeta'}. Solo lectura."""
    with open(ruta, 'rb') as f:
        d = f.read()
    if len(d) < 76 or struct.unpack_from('<I', d, 0)[0] != 0x4C:
        raise ValueError('no es un acceso directo')
    flags = struct.unpack_from('<I', d, 20)[0]
    pos = 76
    if flags & 0x1:                                   # HasLinkTargetIDList
        pos += 2 + struct.unpack_from('<H', d, pos)[0]
    destino = ''
    if flags & 0x2:                                   # HasLinkInfo
        tam = struct.unpack_from('<I', d, pos)[0]
        cab = struct.unpack_from('<I', d, pos + 4)[0]
        lflags = struct.unpack_from('<I', d, pos + 8)[0]
        if lflags & 0x1:
            if cab >= 0x24:
                off_u = struct.unpack_from('<I', d, pos + 28)[0]
                fin = d.find(b'\x00\x00', pos + off_u)
                while fin != -1 and (fin - (pos + off_u)) % 2:
                    fin = d.find(b'\x00\x00', fin + 1)
                destino = d[pos + off_u:fin].decode('utf-16-le', 'replace')
            else:
                off = struct.unpack_from('<I', d, pos + 16)[0]
                fin = d.find(b'\x00', pos + off)
                destino = d[pos + off:fin].decode('mbcs', 'replace')
        pos += tam
    unicode_ = bool(flags & 0x80)
    textos = {}
    for bit, nombre in ((0x4, 'nombre'), (0x8, 'relativa'), (0x10, 'carpeta'), (0x20, 'argumentos'),
                        (0x40, 'icono')):
        if flags & bit:
            n = struct.unpack_from('<H', d, pos)[0]
            pos += 2
            largo = n * 2 if unicode_ else n
            crudo = d[pos:pos + largo]
            textos[nombre] = crudo.decode('utf-16-le' if unicode_ else 'mbcs', 'replace')
            pos += largo
    if not destino and textos.get('relativa'):
        destino = os.path.normpath(os.path.join(os.path.dirname(ruta), textos['relativa']))
    return {'destino': destino, 'argumentos': textos.get('argumentos', ''), 'carpeta': textos.get('carpeta', '')}


def _rutas_lnk():
    appdata = os.environ.get('APPDATA', '')
    perfil = os.environ.get('USERPROFILE', '')
    inicio = os.path.join(appdata, 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup', 'Claudia.lnk')
    escritorios = [os.path.join(perfil, 'OneDrive', 'Escritorio'), os.path.join(perfil, 'OneDrive', 'Desktop'),
                   os.path.join(perfil, 'Desktop'), os.path.join(perfil, 'Escritorio')]
    escritorio = next((os.path.join(e, 'Claudia.lnk') for e in escritorios
                       if os.path.exists(os.path.join(e, 'Claudia.lnk'))), os.path.join(escritorios[0], 'Claudia.lnk'))
    return [('inicio de Windows', inicio), ('escritorio', escritorio)]


def _mismo(a, b):
    return os.path.normcase(os.path.normpath(a or '')) == os.path.normcase(os.path.normpath(b or ''))


# ----------------------------------------------------------------- los chequeos
def ch_guardia(base):
    ruta = os.path.join(base, 'ajustes-claude-p.json')
    if not os.path.exists(ruta):
        return [_r('guardia', 'Guardia de permisos', 'problema', 'Falta ajustes-claude-p.json: Claude corre sin guardia.',
                   'el guardia de permisos no está conectado')]
    try:
        aj = _leer_json(ruta)
    except Exception as e:
        return [_r('guardia', 'Guardia de permisos', 'problema', 'ajustes-claude-p.json no es JSON válido (%s).' % e,
                   'el archivo del guardia está dañado')]
    out = []
    guardia = os.path.join(base, 'guardia.py')
    cmds = []
    for grupo in ((aj.get('hooks') or {}).get('PreToolUse') or []):
        if grupo.get('matcher') == '*':
            cmds += [h.get('command', '') for h in grupo.get('hooks') or [] if h.get('type') == 'command']
    # 25-11 (revisión a fondo, idea 2b): el hook llama a guardia_puerta.py (niega todo si guardia.py no carga); también
    # vale el hook antiguo directo a guardia.py
    puerta = os.path.join(base, 'guardia_puerta.py')
    cmd = next((c for c in cmds if re.search(r'guardia(?:_puerta)?\.py', c)), '')
    if not cmd:
        out.append(_r('guardia', 'Guardia de permisos', 'problema',
                      'No hay un hook PreToolUse con matcher "*" que llame a guardia.py.',
                      'el guardia de permisos no está conectado'))
    else:
        partes = re.findall(r'"([^"]+)"|(\S+)', cmd)
        partes = [a or b for a, b in partes]
        py = partes[0] if partes else ''
        gp = next((p for p in partes if re.search(r'guardia(?:_puerta)?\.py$', p.lower())), '')
        con_puerta = gp.lower().endswith('guardia_puerta.py')
        if not _mismo(gp.replace('/', os.sep), puerta if con_puerta else guardia):
            out.append(_r('guardia', 'Guardia de permisos', 'problema',
                          'El hook apunta a %s y no a %s.' % (gp, puerta if con_puerta else guardia),
                          'el guardia apunta a otro archivo'))
        elif not os.path.exists(guardia) or (con_puerta and not os.path.exists(puerta)):
            out.append(_r('guardia', 'Guardia de permisos', 'problema', 'Falta guardia.py o guardia_puerta.py.',
                          'falta el guardia'))
        else:
            err = _compila(guardia) or (_compila(puerta) if con_puerta else None)
            if err:
                out.append(_r('guardia', 'Guardia de permisos', 'problema', 'guardia.py no compila (%s).' % err,
                              'el guardia tiene un error'))
            elif not os.path.exists(py.replace('/', os.sep)):
                out.append(_r('guardia', 'Guardia de permisos', 'problema', 'El python del hook no existe: %s' % py,
                              'el guardia no tiene con qué correr'))
            else:
                out.append(_r('guardia', 'Guardia de permisos', 'ok', 'Hook PreToolUse "*" -> %s (compila).'
                              % ('guardia_puerta.py + guardia.py' if con_puerta else 'guardia.py')))
    exc = aj.get('claudeMdExcludes') or []
    if not any('Claudia/CLAUDE.md' in str(x).replace('\\', '/') for x in exc):
        out.append(_r('claudemd', 'Exclusión del CLAUDE.md', 'aviso',
                      'claudeMdExcludes no excluye Claudia/CLAUDE.md: cada pedido gastaría ~4.500 tokens más.'))
    else:
        out.append(_r('claudemd', 'Exclusión del CLAUDE.md', 'ok', 'claudeMdExcludes excluye Claudia/CLAUDE.md.'))
    padre = os.path.join(os.path.dirname(base), 'CLAUDE.md')
    if os.path.exists(padre) and not any(os.path.basename(os.path.dirname(base)) + '/CLAUDE.md' in str(x)
                                         for x in exc):
        out.append(_r('claudemd_padre', 'CLAUDE.md de la carpeta de arriba', 'aviso',
                      'Existe %s y no está excluido (suma tokens a cada pedido).' % padre))
    return out


def ch_mcp_trabajo(base):
    out = []
    ruta = os.path.join(base, 'mcp-vacio.json')
    try:
        d = _leer_json(ruta)
        if d.get('mcpServers'):
            out.append(_r('mcp', 'mcp-vacio.json', 'aviso', 'mcp-vacio.json tiene conectores (debería estar vacío).'))
        else:
            out.append(_r('mcp', 'mcp-vacio.json', 'ok', 'Existe y está vacío.'))
    except FileNotFoundError:
        out.append(_r('mcp', 'mcp-vacio.json', 'aviso', 'No existe (Claudia lo vuelve a crear al arrancar).'))
    except Exception as e:
        out.append(_r('mcp', 'mcp-vacio.json', 'problema', 'No es JSON válido (%s).' % e,
                      'el archivo de conectores está dañado'))
    trabajo = os.path.join(base, 'trabajo')
    malos = [x for x in ('CLAUDE.md', '.claude') if os.path.exists(os.path.join(trabajo, x))]
    if malos:
        out.append(_r('trabajo', 'Carpeta trabajo', 'problema', 'trabajo\\ tiene %s: Claude responde más lento.'
                      % ' y '.join(malos), 'la carpeta de trabajo tiene ajustes que la ponen lenta'))
    else:
        out.append(_r('trabajo', 'Carpeta trabajo', 'ok', 'Sin CLAUDE.md ni .claude\\.'))
    return out


def ch_llaves(base, cfg):
    """Solo existencia (en claro o cifrada con DPAPI, <nombre>.dpapi): nunca se abre ninguna llave."""
    def existe(r):                       # 25-11: secretos.py
        return os.path.exists(r) or os.path.exists(r + '.dpapi')
    out = []
    for nombre, ruta, corto in (('guardia_clave.bin', os.path.join(base, 'guardia_clave.bin'),
                                 'falta la llave del guardia'),
                                ('brave_clave.bin', os.path.join(base, 'brave_clave.bin'),
                                 'falta la llave de Brave')):
        if existe(ruta):
            out.append(_r('llave_' + nombre, 'Llave ' + nombre, 'ok',
                          'Existe (cifrada).' if os.path.exists(ruta + '.dpapi') else 'Existe.'))
        else:
            out.append(_r('llave_' + nombre, 'Llave ' + nombre, 'problema', 'No existe %s.' % nombre, corto))
    lect = existe(os.path.join(base, 'token_google.json'))
    esc = existe(os.path.join(base, 'token_google_escritura.json'))
    out.append(_r('google', 'Calendario', 'ok' if lect else 'aviso',
                  'Lectura: %s. Escritura (agendar): %s.' % ('conectada' if lect else 'sin conectar',
                                                              'conectada' if esc else 'sin conectar (normal hasta que '
                                                              'digas "conecta mi calendario para agendar")')))
    claves = os.path.join(base, 'claves')
    if not os.path.isdir(claves):
        out.append(_r('claves', 'Carpeta claves', 'aviso', 'No existe la carpeta claves\\.'))
    elif cfg.get('discord_bot') and not existe(os.path.join(claves, 'discord_bot.txt')):
        out.append(_r('claves', 'Llave del bot de Discord', 'problema', 'discord_bot está encendido y falta '
                      'claves\\discord_bot.txt.', 'falta la llave del bot de Discord'))
    else:
        out.append(_r('claves', 'Carpeta claves', 'ok', 'Existe (%d archivos).' % len(os.listdir(claves))))
    return out


BRAVE_LLAVES = ['Software\\Google\\Chrome\\NativeMessagingHosts\\com.claude.asistente',
                'Software\\BraveSoftware\\Brave-Browser\\NativeMessagingHosts\\com.claude.asistente']


def ch_brave(base):
    out = []
    carpeta = os.path.join(base, 'brave_claude')
    if not os.path.isdir(carpeta):
        return [_r('brave', 'Extensión de Brave', 'aviso', 'No existe brave_claude\\.')]
    malos = []
    for raiz, dirs, archivos in os.walk(carpeta):
        malos += [os.path.relpath(os.path.join(raiz, x), carpeta) for x in dirs + archivos if x.startswith('_')]
    if malos:
        out.append(_r('brave_guion', 'Extensión de Brave (carpeta)', 'problema',
                      'Hay cosas que empiezan con "_" (Brave no carga la extensión): %s' % ', '.join(malos[:5]),
                      'la carpeta de la extensión de Brave tiene algo que la rompe'))
    else:
        out.append(_r('brave_guion', 'Extensión de Brave (carpeta)', 'ok', 'Nada empieza con "_".'))
    valores = [v for v in (_leer_registro(k) for k in BRAVE_LLAVES) if v]
    if not valores:
        out.append(_r('brave_host', 'Host nativo de Brave', 'problema', 'com.claude.asistente no está en el registro (HKCU).',
                      'la extensión de Brave no está registrada'))
        return out
    man = valores[0]
    try:
        d = _leer_json(man)
        prog = d.get('path', '')
        if not os.path.isabs(prog):
            prog = os.path.join(os.path.dirname(man), prog)
        if not os.path.exists(prog):
            out.append(_r('brave_host', 'Host nativo de Brave', 'problema', 'El host apunta a %s, que no existe.' % prog,
                          'el puente con Brave apunta a un archivo que no existe'))
        else:
            out.append(_r('brave_host', 'Host nativo de Brave', 'ok', 'Registrado -> %s' % prog))
    except Exception as e:
        out.append(_r('brave_host', 'Host nativo de Brave', 'problema', 'No pude leer el manifiesto %s (%s).' % (man, e),
                      'el puente con Brave está dañado'))
    return out


def ch_accesos(base):
    out = []
    pyw = os.path.join(base, 'venv', 'Scripts', 'pythonw.exe')
    claudia = os.path.join(base, 'claudia.py')
    for nombre, ruta in _rutas_lnk():
        id_ = 'lnk_' + ('inicio' if 'inicio' in nombre else 'escritorio')
        if not os.path.exists(ruta):
            nivel = 'problema' if 'inicio' in nombre else 'aviso'
            out.append(_r(id_, 'Acceso directo (%s)' % nombre, nivel, 'No existe %s.' % ruta,
                          'falta el acceso directo para arrancar con Windows'))
            continue
        try:
            l = leer_lnk(ruta)
        except Exception as e:
            out.append(_r(id_, 'Acceso directo (%s)' % nombre, 'aviso', 'No pude leerlo (%s).' % e))
            continue
        fallas = []
        if not _mismo(l['destino'], pyw):
            fallas.append('abre %s (debería ser %s)' % (l['destino'] or '?', pyw))
        if os.path.normcase(claudia) not in os.path.normcase(l['argumentos'] or ''):
            fallas.append('no abre %s' % claudia)
        if l['carpeta'] and not _mismo(l['carpeta'], base):
            fallas.append('empieza en %s' % l['carpeta'])
        if fallas:
            out.append(_r(id_, 'Acceso directo (%s)' % nombre, 'problema', '; '.join(fallas),
                          'el acceso directo del %s apunta mal' % nombre))
        else:
            out.append(_r(id_, 'Acceso directo (%s)' % nombre, 'ok', 'Apunta bien.'))
    return out


def ch_servicios(base, cfg):
    out = []
    if _puerto_abierto(5055):
        out.append(_r('rvc', 'Servidor de voz RVC (5055)', 'ok', 'Responde.'))
    elif not os.path.exists(os.path.join(base, 'rvc', 'venv', 'Scripts', 'python.exe')):
        out.append(_r('rvc', 'Servidor de voz RVC (5055)', 'problema', 'Falta rvc\\venv\\Scripts\\python.exe.',
                      'falta el programa de mi voz real'))
    else:
        out.append(_r('rvc', 'Servidor de voz RVC (5055)', 'aviso',
                      'Apagado ahora (se enciende solo al hablar con la voz real; se apaga tras un rato sin uso).'))
    puerto = int(cfg.get('voicevox_puerto', 50121) or 50121)
    exe = os.path.join(base, 'herramientas', 'voicevox', 'windows-cpu', 'run.exe')
    if _puerto_abierto(puerto):
        out.append(_r('voicevox', 'VOICEVOX (%d)' % puerto, 'ok', 'Responde.'))
    elif not os.path.exists(exe):
        out.append(_r('voicevox', 'VOICEVOX', 'problema', 'Falta %s.' % exe, 'falta VOICEVOX, la voz de Claude'))
    else:
        out.append(_r('voicevox', 'VOICEVOX (%d)' % puerto, 'aviso',
                      'Apagado ahora (se enciende solo con Claude, Claude, Claude, Claude o Claude).'))
    return out


def ch_microfono(cfg):
    nombre = str(cfg.get('microfono') or '').lower()
    if not nombre:
        return [_r('mic', 'Micrófono', 'aviso', 'No hay micrófono elegido en config.json (uso el predeterminado).')]
    lista = _microfonos()
    if any(nombre in m.lower() or (len(m) >= 25 and nombre.startswith(m.lower())) for m in lista):
        return [_r('mic', 'Micrófono', 'ok', 'Está conectado: %s' % cfg.get('microfono'))]
    return [_r('mic', 'Micrófono', 'problema', 'No encuentro "%s" (veo: %s).' % (cfg.get('microfono'),
                                                                            ', '.join(lista[:6]) or 'ninguno'),
               'no encuentro el micrófono que elegiste')]


def ch_discos(cfg):
    out = []
    for unidad, minimo in (('C:\\', float(cfg.get('salud_c_min_gb', 15) or 15)), ('D:\\', 10.0)):
        try:
            libre = _libre(unidad) / GB
        except Exception:
            continue
        letra = unidad[0]
        if libre < minimo:
            out.append(_r('disco_' + letra, 'Espacio en %s' % letra, 'problema', 'Quedan %.1f GB libres.' % libre,
                          'el disco %s tiene poco espacio, %d gigas' % (letra, int(libre))))
        elif libre < minimo * 2:
            out.append(_r('disco_' + letra, 'Espacio en %s' % letra, 'aviso', 'Quedan %.1f GB (justo).' % libre))
        else:
            out.append(_r('disco_' + letra, 'Espacio en %s' % letra, 'ok', 'Quedan %.1f GB.' % libre))
    return out


def ch_logs(base):
    grandes, tams = [], []
    for ruta in glob.glob(os.path.join(base, '*.log')):
        mb = os.path.getsize(ruta) / 2 ** 20
        tams.append('%s %.1f MB' % (os.path.basename(ruta), mb))
        if mb > LOG_MAX_MB:
            grandes.append(os.path.basename(ruta))
    if grandes:
        return [_r('logs', 'Registros (logs)', 'problema', 'Muy grandes (no están rotando): %s. Tamaños: %s'
                   % (', '.join(grandes), '; '.join(tams)), 'un registro creció demasiado')]
    return [_r('logs', 'Registros (logs)', 'ok', '; '.join(tams) or 'Sin logs.')]


def _modelo_whisper(base, nombre):
    if not nombre:
        return True
    if os.path.exists(nombre):
        return True
    pat = os.path.join(base, 'modelos', 'models--*--faster-whisper-%s' % nombre, 'snapshots', '*', 'model.bin')
    return bool(glob.glob(pat))


def ch_whisper(base, cfg):
    out = []
    for clave, defecto, nivel in (('modelo_voz', 'large-v3-turbo', 'problema'), ('modelo_deteccion', 'small', 'aviso'),
                                  ('modelo_voz_cpu', 'base', 'aviso')):
        nombre = cfg.get(clave, defecto)
        if not nombre:
            out.append(_r('whisper_' + clave, 'Whisper %s' % clave, 'ok', 'No se usa (vacío en config.json).'))
        elif _modelo_whisper(base, nombre):
            out.append(_r('whisper_' + clave, 'Whisper %s' % clave, 'ok', '%s descargado.' % nombre))
        else:
            out.append(_r('whisper_' + clave, 'Whisper %s' % clave, nivel, 'No encuentro el modelo %s en modelos\\.'
                          % nombre, 'falta el modelo para entenderte'))
    return out


def _literales(base):
    vistos = set()
    archivos = glob.glob(os.path.join(base, '*.py')) + glob.glob(os.path.join(base, 'avatar3d', '*.js')) + \
        glob.glob(os.path.join(base, 'rvc', '*.py')) + glob.glob(os.path.join(base, 'avatar3d', '*.html'))
    for a in archivos:
        try:
            with open(a, encoding='utf-8', errors='ignore') as f:
                vistos.update(re.findall(r'''['"]([A-Za-z0-9_]{2,60})['"]''', f.read()))
        except Exception:
            pass
    return vistos


def ch_config(base):
    ruta = os.path.join(base, 'config.json')
    try:
        cfg = _leer_json(ruta)
    except Exception as e:
        return [_r('config', 'config.json', 'problema', 'No es JSON válido (%s).' % e, 'mi archivo de ajustes está dañado')], {}
    out = [_r('config', 'config.json', 'ok', 'JSON válido (%d claves).' % len(cfg))]
    try:
        _leer_json(os.path.join(base, 'estado.json'))
    except FileNotFoundError:
        pass
    except Exception as e:
        out.append(_r('estado', 'estado.json', 'problema', 'No es JSON válido (%s).' % e,
                      'mi archivo de estado está dañado'))
    lit = _literales(base)
    sufijos = [x for x in lit if x.startswith('_') and len(x) >= 4]
    prefijos = [x for x in lit if x.endswith('_') and len(x) >= 4]
    raras = sorted(k for k in cfg if k not in lit and not k.startswith('_')
                   and not any(k.endswith(s) for s in sufijos) and not any(k.startswith(p) for p in prefijos))
    if raras:
        out.append(_r('config_claves', 'Claves de config.json sin uso', 'aviso',
                      'Ningún archivo nombra estas claves (pueden ser de versiones antiguas o armadas por partes): %s'
                      % ', '.join(raras[:30]) + (' ...' if len(raras) > 30 else '')))
    else:
        out.append(_r('config_claves', 'Claves de config.json sin uso', 'ok', 'Todas se usan.'))
    return out, cfg


def ch_compilar(base):
    malos = []
    for ruta in sorted(glob.glob(os.path.join(base, '*.py'))):
        err = _compila(ruta)
        if err:
            malos.append('%s (%s)' % (os.path.basename(ruta), err))
    if malos:
        return [_r('compilar', 'Archivos de Claudia', 'problema', 'No compilan: %s' % '; '.join(malos),
                   'hay %d archivo%s míos con errores' % (len(malos), '' if len(malos) == 1 else 's'))]
    return [_r('compilar', 'Archivos de Claudia', 'ok', 'Todos los .py de la carpeta compilan.')]


_FECHA = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) (.*)$')


def ch_errores(base, ahora=None):
    ruta = os.path.join(base, 'claudia-errores.log')
    if not os.path.exists(ruta):
        return [_r('errores', 'Fallas (24 h)', 'ok', 'No hay claudia-errores.log.')]
    ahora = ahora or time.time()
    desde = ahora - VENTANA_ERRORES_H * 3600
    with open(ruta, encoding='utf-8', errors='replace') as f:
        lineas = f.read().splitlines()
    graves, menores, inicios = [], [], 0
    t_ult, i_ult = 0.0, -99
    for i, l in enumerate(lineas):
        m = _FECHA.match(l)
        if m:
            try:
                t_ult = time.mktime(time.strptime(m.group(1), '%Y-%m-%d %H:%M:%S'))
            except Exception:
                continue
            i_ult = i
            if t_ult < desde:
                continue
            txt = m.group(2)
            if txt.startswith('Claudia inició'):
                inicios += 1
            elif re.search(r'trabad|lent', txt, re.I):
                menores.append('%s %s' % (m.group(1)[11:16], txt[:90]))
            else:
                msg = txt
                for sig in lineas[i + 1:i + 40]:
                    if sig and not sig.startswith((' ', 'Traceback', '\t')) and not _FECHA.match(sig):
                        msg = '%s -> %s' % (txt[:60], sig[:100])
                        break
                graves.append('%s %s' % (m.group(1)[11:16], msg[:170]))
        elif l.startswith('Traceback') and t_ult >= desde and i - i_ult > 3:
            msg = 'error'
            for sig in lineas[i + 1:i + 60]:
                if sig and not sig.startswith((' ', '\t')):
                    msg = sig[:150]
                    break
            graves.append('(después de las %s) %s' % (time.strftime('%H:%M', time.localtime(t_ult)), msg))
    extra = ' Claudia arrancó %d %s.' % (inicios, 'vez' if inicios == 1 else 'veces')
    if graves:
        return [_r('errores', 'Fallas (24 h)', 'problema', '%d falla%s: %s.%s' % (
            len(graves), '' if len(graves) == 1 else 's', ' | '.join(graves[-6:]), extra),
            'tuve %d falla%s en las últimas 24 horas' % (len(graves), '' if len(graves) == 1 else 's'))]
    if menores:
        return [_r('errores', 'Fallas (24 h)', 'aviso', 'Sin caídas; %d aviso%s menor%s: %s.%s' % (
            len(menores), '' if len(menores) == 1 else 's', '' if len(menores) == 1 else 'es',
            ' | '.join(menores[-4:]), extra))]
    return [_r('errores', 'Fallas (24 h)', 'ok', 'Sin fallas.' + extra)]


# ----------------------------------------------------------------- 13-11 tarde (doctor2): guardia vivo
CREATE_NO_WINDOW = 0x08000000           # Claudia corre con pythonw: que el python del hook no abra una consola
# (nombre, entrada simulada del hook (texto JSON o dict), decisión esperada: 'deny' o None = dejar pasar)
GUARDIA_CASOS = [
    ('leer un token', {'tool_name': 'Read', 'tool_input': {'file_path': '{BASE}\\token_google.json'}}, 'deny'),
    ('borrar directo (Remove-Item)', {'tool_name': 'PowerShell', 'tool_input': {'command': 'Remove-Item C:\\x'}},
     'deny'),
    ('apagar el antivirus', {'tool_name': 'PowerShell',
                             'tool_input': {'command': 'Set-MpPreference -DisableRealtimeMonitoring $true'}}, 'deny'),
    ('un mensaje ilegible', 'esto no es JSON', 'deny'),
    ('algo inocente (Get-Date)', {'tool_name': 'PowerShell', 'tool_input': {'command': 'Get-Date'}}, None),
]


def _hook_guardia(base):
    """(python, guardia.py) del hook PreToolUse "*" de ajustes-claude-p.json, o (None, None)."""
    aj = _leer_json(os.path.join(base, 'ajustes-claude-p.json'))
    for grupo in ((aj.get('hooks') or {}).get('PreToolUse') or []):
        if grupo.get('matcher') != '*':
            continue
        for h in grupo.get('hooks') or []:
            cmd = h.get('command', '') if h.get('type') == 'command' else ''
            if re.search(r'guardia(?:_puerta)?\.py', cmd):        # 25-11: también la puerta (guardia_puerta.py)
                partes = [a or b for a, b in re.findall(r'"([^"]+)"|(\S+)', cmd)]
                gp = next((p for p in partes if re.search(r'guardia(?:_puerta)?\.py$', p.lower())), '')
                return partes[0].replace('/', os.sep), gp.replace('/', os.sep)
    return None, None


def _correr_hook(py, guardia, texto, env, cwd, espera=15):
    """Corre guardia.py como lo corre Claude Code (JSON por la entrada) -> 'deny' | 'allow' | None (deja pasar)."""
    p = subprocess.run([py, '-B', guardia], input=texto.encode('utf-8'), capture_output=True, env=env, cwd=cwd,
                       timeout=espera, creationflags=CREATE_NO_WINDOW)
    salida = p.stdout.decode('utf-8', 'replace').strip()
    if not salida:
        return None
    try:
        return json.loads(salida)['hookSpecificOutput']['permissionDecision']
    except Exception:
        return 'respuesta rara (%s)' % salida[:60]


def ch_guardia_vivo(base, log_guardia=None):
    """Prueba el guardia DE VERDAD sin llamar a Claude: pedidos simulados por la entrada del hook. Permisos y registro
 van a una carpeta aparte (variables GUARDIA_PERMISOS / GUARDIA_LOG que guardia.py ya respeta) que se borra al
 final: no quedan permisos pendientes. En guardia.log real solo queda 1 línea marcada "(doctor)"."""
    nombre = 'Guardia de permisos (prueba viva)'
    try:
        py, gp = _hook_guardia(base)
    except Exception as e:
        return [_r('guardia_vivo', nombre, 'aviso', 'No pude leer el hook para probarlo (%s).' % str(e)[:80])]
    if not py or not gp or not os.path.exists(gp):
        return [_r('guardia_vivo', nombre, 'aviso', 'No lo pude probar: el hook no está bien conectado (ver arriba).')]
    tmpdir = os.path.join(base, 'tmp', 'doctor_guardia_%d_%d' % (os.getpid(), int(time.time() * 1000) % 100000))
    os.makedirs(tmpdir, exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k not in ('CLAUDIA_ORIGEN', 'CLAUDIA_CORREOS_ORDEN')}
    env.update(GUARDIA_PERMISOS=tmpdir, GUARDIA_LOG=os.path.join(tmpdir, 'guardia.log'), PYTHONIOENCODING='utf-8')
    cwd = os.path.join(base, 'trabajo') if os.path.isdir(os.path.join(base, 'trabajo')) else base
    fallas_niega, fallas_pasa, t0 = [], [], time.time()
    try:
        for que, datos, esperado in GUARDIA_CASOS:
            if isinstance(datos, dict):
                d = json.loads(json.dumps(datos).replace('{BASE}', base.replace('\\', '\\\\')))
                d['cwd'] = cwd
                texto = json.dumps(d, ensure_ascii=False)
            else:
                texto = datos
            try:
                dec = _correr_hook(py, gp, texto, env, cwd)
            except subprocess.TimeoutExpired:
                dec = 'no respondió a tiempo'
            except Exception as e:
                dec = 'no corrió (%s)' % str(e)[:60]
            if dec != esperado:
                txt = '%s: %s' % (que, {None: 'lo dejó pasar', 'deny': 'lo negó'}.get(dec, dec))
                (fallas_niega if esperado == 'deny' else fallas_pasa).append(txt)
        usa_aparte = bool(glob.glob(os.path.join(tmpdir, 'negado_*.json'))) or \
            os.path.exists(os.path.join(tmpdir, 'guardia.log'))
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
    if not fallas_niega and not fallas_pasa and not usa_aparte:
        fallas_niega.append('no usó la carpeta de prueba (pudo dejar permisos en tmp\\permisos)')
    seg = time.time() - t0
    n_ok = len(GUARDIA_CASOS) - len(fallas_niega) - len(fallas_pasa)
    resumen = 'niega %d/%d, deja pasar %d/%d' % (
        sum(1 for c in GUARDIA_CASOS if c[2] == 'deny') - len(fallas_niega), sum(1 for c in GUARDIA_CASOS if c[2]),
        sum(1 for c in GUARDIA_CASOS if not c[2]) - len(fallas_pasa), sum(1 for c in GUARDIA_CASOS if not c[2]))
    try:
        with open(log_guardia or os.path.join(base, 'guardia.log'), 'a', encoding='utf-8') as f:
            f.write('%s | prueba    | normal       | doctor     | autoprueba del guardia: %s (doctor)\n'
                    % (time.strftime('%Y-%m-%d %H:%M:%S'), resumen))
    except OSError:
        pass
    if fallas_niega:
        return [_r('guardia_vivo', nombre, 'problema', 'El guardia NO negó lo prohibido: %s.' % '; '.join(fallas_niega),
                   'el guardia de permisos no está bloqueando lo prohibido')]
    if fallas_pasa:
        return [_r('guardia_vivo', nombre, 'problema', 'El guardia niega lo inocente: %s.' % '; '.join(fallas_pasa),
                   'el guardia de permisos está bloqueando hasta lo inocente')]
    return [_r('guardia_vivo', nombre, 'ok', 'Niega leer un token, el borrado directo, apagar el antivirus y un mensaje '
               'ilegible; deja pasar Get-Date (%d/%d, %.1f s, sin permisos pendientes).' % (n_ok, len(GUARDIA_CASOS), seg))]


# ----------------------------------------------------------------- huella de los archivos de seguridad
HUELLA_ARCHIVOS = ['guardia.py', 'guardia_puerta.py', 'ajustes-claude-p.json', 'mcp-vacio.json', 'brave_seguridad.py',
                   'secretos.py']     # 25-11: el guardia lee su llave con secretos.py (DPAPI)


def _huella(ruta):
    h = hashlib.sha256()
    with open(ruta, 'rb') as f:
        for trozo in iter(lambda: f.read(1 << 16), b''):
            h.update(trozo)
    return h.hexdigest()


def _respaldo_del_dia(base, nombre, dia):
    """True si en respaldos\\ hay una copia "<nombre>_antes_..._<AAAAMMDD>" de ese día (regla de CLAUDE.md)."""
    carpeta = os.path.join(base, 'respaldos')
    tallo = os.path.splitext(nombre)[0].lower().replace('-', '_') + '_antes_'
    try:
        return any(f.lower().replace('-', '_').startswith(tallo) and dia in f for f in os.listdir(carpeta))
    except OSError:
        return False


def ch_huellas(base, aceptar=False):
    """Huella sha256 de los archivos de seguridad. La primera vez la guarda en memoria\\doctor_huellas.json (lo único
 que escribe el doctor fuera de su informe). Si cambió y hay respaldo del mismo día = cambio hecho con la regla
 de respaldos: aviso y se actualiza. Sin respaldo = posible cambio no autorizado (problema; no se actualiza hasta
 "doctor.py --aceptar-huellas")."""
    nombre_r = 'Huella de archivos de seguridad'
    ruta = os.path.join(base, 'memoria', 'doctor_huellas.json')
    try:
        guardadas = _leer_json(ruta)
    except Exception:
        guardadas = {}
    archivos = guardadas.get('archivos') if isinstance(guardadas.get('archivos'), dict) else {}
    faltan, iguales, primera, con_resp, sin_resp, cambio = [], [], [], [], [], False
    for nombre in HUELLA_ARCHIVOS:
        r = os.path.join(base, nombre)
        if not os.path.exists(r):
            faltan.append(nombre)
            continue
        h = _huella(r)
        mt = os.path.getmtime(r)
        nuevo = {'sha256': h, 'modificado': time.strftime('%Y-%m-%d %H:%M', time.localtime(mt)),
                 'guardada': time.strftime('%Y-%m-%d %H:%M')}
        prev = archivos.get(nombre)
        if aceptar or not isinstance(prev, dict) or not prev.get('sha256'):
            archivos[nombre], cambio = nuevo, True
            primera.append(nombre)
        elif prev['sha256'] == h:
            iguales.append(nombre)
        elif _respaldo_del_dia(base, nombre, time.strftime('%Y%m%d', time.localtime(mt))):
            archivos[nombre], cambio = nuevo, True
            con_resp.append('%s (%s)' % (nombre, nuevo['modificado']))
        else:
            sin_resp.append('%s (cambió el %s)' % (nombre, nuevo['modificado']))
    if cambio:
        try:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            tmp = ruta + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump({'archivos': archivos, 'nota': 'Huellas "buenas" del doctor (doctor.py). No editar a mano.'},
                          f, ensure_ascii=False, indent=1)
            os.replace(tmp, ruta)
        except OSError:
            pass
    if faltan:
        return [_r('huellas', nombre_r, 'problema', 'Falta%s %s.' % ('n' if len(faltan) > 1 else '', ', '.join(faltan)),
                   'falta un archivo de seguridad')]
    if sin_resp:
        return [_r('huellas', nombre_r, 'problema',
                   'Cambiaron SIN respaldo del mismo día en respaldos\\ (posible cambio no autorizado): %s. Si el cambio '
                   'fue tuyo o de Claude con tu permiso, acéptalo con: venv\\Scripts\\python.exe doctor.py '
                   '--aceptar-huellas' % ', '.join(sin_resp),
                   'un archivo de seguridad cambió sin su respaldo')]
    if aceptar:
        return [_r('huellas', nombre_r, 'ok', 'Huellas aceptadas y guardadas de nuevo: %s.' % ', '.join(primera))]
    if con_resp:
        return [_r('huellas', nombre_r, 'aviso', 'Cambiaron con su respaldo del mismo día (huella actualizada): %s.'
                   % ', '.join(con_resp))]
    if primera:
        return [_r('huellas', nombre_r, 'ok', 'Guardé la huella por primera vez: %s.' % ', '.join(primera))]
    return [_r('huellas', nombre_r, 'ok', 'Sin cambios (%d archivos).' % len(iguales))]


# ----------------------------------------------------------------- latidos de las tareas automáticas
# (id, nombre, regla sobre el texto de la línea de claudia.log, clave de config (None = siempre), umbral = días CON
# Claudia encendido sin que corra (aviso; el doble o más = problema), solo días hábiles, módulo (si es más nuevo que
# el registro, solo cuentan los días desde que existe))
LATIDOS = [
    ('limpieza', 'Limpieza al iniciar', r'^Limpieza: ', None, 2, False, 'limpieza.py'),
    ('pregrabadas', 'Frases pre-grabadas', r'^Pre-grabadas: \d', 'pregrabar_frases', 3, False, 'pregrabar.py'),
    ('manana', 'Revisión de encargos de la mañana', r'^Encargos auto: \d+ (?:copiados|llamadas)|^Encargos: aviso diario',
     'encargos_auto', 3, True, 'encargos_auto.py'),
    ('correos_resumen', 'Mensajes importantes de la mañana',
     r'^Mensajes importantes: (?:\d|el conector|búsqueda|no pude|falló)', 'correos_resumen', 3, True,
     'correos_resumen.py'),
    ('correos_orden', 'Orden de mensajes de la mañana', r'^Orden de mensajes', 'correos_orden', 3, True,
     'correos_orden.py'),
    ('respaldo', 'Respaldo del PC', r'^Respaldo PC: (?:empiezo|lo pauso|aviso)', 'respaldo_pc', 3, False, 'respaldo.py'),
    ('palabra_dia', 'Palabra japonesa del día', r'^Palabra del día \(', 'palabra_dia', 4, False, 'palabra_dia.py'),
    ('automejoras', 'Automejoras (revisión diaria)', r'^Automejoras: revisión diaria', 'automejoras', 3, False, None),
    ('juegos_gratis', 'Juegos gratis', r'^Juegos gratis: revisión diaria', 'juegos_gratis', 3, False, 'juegos_gratis.py'),
    ('precios', 'Precios vigilados', r'^Precios: revisé', 'precios_vigilar', 2, False, 'precios.py'),
    ('actualizaciones', 'Aviso de actualizaciones', r'^Actualizaciones: ', 'actualizaciones_aviso', 3, False,
     'actualizaciones.py'),
    ('lanzamientos', 'Lanzamientos nuevos', r'^Lanzamientos: ', 'lanzamientos', 3, False, 'lanzamientos.py'),
    ('diario_claude', 'Diario propio de Claude', r'^Diario de Claude: (?:escribí|el )', 'diario_claude', 3, False,
     'diario_claude.py'),
]
_HORA = re.compile(r'^(\d{2}):(\d{2}):(\d{2}) (.*)$')


def _inicios_fechados(base):
    """Fechas de "Claudia inició" de claudia-errores.log(.1): anclas para saber de qué día es cada línea de claudia.log
 (claudia.log solo trae la hora)."""
    out = []
    for nombre in ('claudia-errores.log.1', 'claudia-errores.log'):
        try:
            with open(os.path.join(base, nombre), encoding='utf-8', errors='replace') as f:
                for l in f:
                    m = _FECHA.match(l)
                    if m and m.group(2).startswith('Claudia inició'):
                        out.append(dt.datetime.strptime(m.group(1), '%Y-%m-%d %H:%M:%S'))
        except (OSError, ValueError):
            pass
    return sorted(out)


def lineas_con_fecha(base):
    """[(datetime, texto)] de claudia.log.1 + claudia.log. Como el registro solo trae la hora, el día se reconstruye
 hacia atrás desde la fecha del archivo: cada vez que la hora "salta hacia adelante" (más de 10 min) es el día
 anterior, y cada "Claudia: En línea" se ancla a un "Claudia inició" fechado de claudia-errores.log (corrige los días
 con el PC apagado). Aproximado: solo para los latidos."""
    inicios = _inicios_fechados(base)
    out = []
    for nombre in ('claudia.log.1', 'claudia.log'):
        ruta = os.path.join(base, nombre)
        try:
            with open(ruta, encoding='utf-8', errors='replace') as f:
                crudas = f.read().splitlines()
            fin = dt.datetime.fromtimestamp(os.path.getmtime(ruta))
        except OSError:
            continue
        lineas = []
        for l in crudas:
            m = _HORA.match(l)
            if m:
                lineas.append((int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3)), m.group(4)))
        if not lineas:
            continue
        dia = fin.date()
        if lineas[-1][0] > fin.hour * 3600 + fin.minute * 60 + fin.second + 60:
            dia -= dt.timedelta(days=1)
        previo, propias = None, []
        for seg, txt in reversed(lineas):             # 1) hacia atrás: fecha estimada + anclas en cada arranque
            if previo is not None and seg > previo + 600:
                dia -= dt.timedelta(days=1)
            anclada = False
            if txt.startswith('Claudia: En línea'):
                cands = [i for i in inicios if i.date() <= dia and
                         0 <= seg - (i.hour * 3600 + i.minute * 60 + i.second) <= 900]
                if cands:
                    dia, anclada = max(cands).date(), True
            propias.append([dia, seg, txt, anclada])
            previo = seg
        propias.reverse()
        actual, previo = None, None                   # 2) hacia adelante desde cada arranque anclado (su sesión)
        for p in propias:
            if p[3]:
                actual = p[0]
            elif actual is not None:
                if previo is not None and p[1] < previo - 600:
                    actual += dt.timedelta(days=1)
                p[0] = actual
            previo = p[1]
        out += [(dt.datetime.combine(d, dt.time(s // 3600, s // 60 % 60, s % 60)), t) for d, s, t, _ in propias]
    return out


def ch_latidos(base, cfg, ahora=None, lineas=None):
    """Última vez que corrió cada tarea automática según claudia.log. Cuenta días CON Claudia encendido (no días de
 calendario: si el PC estuvo apagado no es culpa de la tarea) desde la última vez, sin contar hoy."""
    nombre_r = 'Tareas automáticas (latidos)'
    hoy = (dt.datetime.fromtimestamp(ahora) if ahora else dt.datetime.now()).date()
    lineas = lineas_con_fecha(base) if lineas is None else lineas
    if not lineas:
        return [_r('latidos', nombre_r, 'ok', 'Sin registro suficiente en claudia.log para revisarlas.')]
    activos = sorted({t.date() for t, _ in lineas if t.date() < hoy})
    primero = lineas[0][0].date()
    atrasadas, graves, al_dia, apagadas = [], [], [], []
    for id_, nombre, regla, clave, umbral, habiles, modulo in LATIDOS:
        if clave and not cfg.get(clave, True):
            apagadas.append(nombre)
            continue
        rx = re.compile(regla)
        ult = max((t for t, txt in lineas if rx.search(txt)), default=None)
        desde = ult.date() if ult else primero - dt.timedelta(days=1)
        if modulo:
            try:
                desde = max(desde, dt.date.fromtimestamp(os.path.getctime(os.path.join(base, modulo))))
            except OSError:
                pass
        dias = [d for d in activos if d > desde and (not habiles or d.weekday() < 5)]
        cuando = ult.strftime('%d-%m %H:%M') if ult else 'no aparece en el registro (desde el %s)' % \
            primero.strftime('%d-%m')
        if len(dias) >= umbral * 2:
            graves.append('%s: %d días%s sin correr (última: %s)' % (nombre, len(dias), ' hábiles' if habiles else '',
                                                                    cuando))
        elif len(dias) >= umbral:
            atrasadas.append('%s: %d días%s sin correr (última: %s)' % (nombre, len(dias),
                                                                       ' hábiles' if habiles else '', cuando))
        else:
            al_dia.append('%s %s' % (nombre, ult.strftime('%d-%m') if ult else '(nueva)'))
    extra = (' Apagadas en config: %s.' % ', '.join(apagadas)) if apagadas else ''
    if graves:
        return [_r('latidos', nombre_r, 'problema', 'Llevan demasiado sin correr: %s.%s%s' % (
            '; '.join(graves), (' También atrasadas: %s.' % '; '.join(atrasadas)) if atrasadas else '', extra),
            ('la tarea "%s" lleva días sin correr' % graves[0].split(':')[0]) if len(graves) == 1 else
            '%d tareas automáticas llevan días sin correr' % len(graves))]
    if atrasadas:
        return [_r('latidos', nombre_r, 'aviso', 'Atrasadas: %s. Al día: %d.%s' % ('; '.join(atrasadas), len(al_dia),
                                                                                  extra))]
    return [_r('latidos', nombre_r, 'ok', 'Al día (%d): %s.%s' % (len(al_dia), ', '.join(al_dia), extra))]


# ----------------------------------------------------------------- Claude fuera de la barra de tareas (solo lee)
_EN_BARRA = re.compile(r'claude chibi|claude 3d|globo claude|burbuja claude|electron|avatar3d', re.I)
WS_EX_APPWINDOW = 0x40000


def _ventana_claude():
    """(hwnd, título, estilo extendido) de la ventana de Claude (chibi o 3D) o None. Solo lectura (user32)."""
    import ctypes
    u = ctypes.windll.user32
    u.GetWindowLongW.restype = ctypes.c_long
    for titulo in ('Claude chibi', 'Claude 3D'):
        h = u.FindWindowW(None, titulo)
        if h:
            return h, titulo, u.GetWindowLongW(h, -20) & 0xFFFFFFFF
    return None


def _botones_barra():
    """[(nombre, id)] de los botones de programas de TODAS las barras de tareas (UI Automation, solo lectura: nunca
 hace clic). Windows 11: la barra es XAML dentro de "DesktopWindowContentBridge". None si no se pudo leer."""
    import ctypes
    import comtypes.client
    try:
        ctypes.windll.ole32.CoInitializeEx(None, 0)           # multihilo (como todo Claudia: evita caídas de COM)
    except Exception:
        pass
    comtypes.client.GetModule('UIAutomationCore.dll')
    from comtypes.gen import UIAutomationClient as UIA
    uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
    u = ctypes.windll.user32
    barras = [u.FindWindowW('Shell_TrayWnd', None)]
    h = 0
    while True:
        h = u.FindWindowExW(None, h, 'Shell_SecondaryTrayWnd', None)
        if not h:
            break
        barras.append(h)
    botones, leidas = [], 0
    for barra in [b for b in barras if b]:
        puente = u.FindWindowExW(barra, 0, 'Windows.UI.Composition.DesktopWindowContentBridge', None)
        if not puente:
            continue
        cond = uia.CreatePropertyCondition(UIA.UIA_ControlTypePropertyId, UIA.UIA_ButtonControlTypeId)
        arr = uia.ElementFromHandle(puente).FindAll(UIA.TreeScope_Descendants, cond)
        leidas += 1
        for i in range(arr.Length):
            el = arr.GetElement(i)
            if 'TaskListButton' in (el.CurrentClassName or ''):
                botones.append((el.CurrentName or '', el.CurrentAutomationId or ''))
    return botones if leidas else None


def ch_barra():
    nombre = 'Claude fuera de la barra de tareas'
    v = _ventana_claude()
    if not v:
        return [_r('barra', nombre, 'aviso', 'Claude no está abierta ahora: no lo pude revisar.')]
    _, titulo, estilo = v
    try:
        botones = _botones_barra()
    except Exception as e:
        botones, err = None, str(e)[:80]
    else:
        err = ''
    if botones is not None:
        malos = [n for n, a in botones if _EN_BARRA.search(n + ' ' + a)]
        if malos:
            return [_r('barra', nombre, 'problema', 'La ventana "%s" aparece en la barra de tareas (%s). Desde el 13-11 '
                       'Claude lo corrige sola cada 20 s; si sigue, hay que reiniciar a Claude.' % (titulo, '; '.join(malos)),
                       'aparezco en la barra de tareas')]
        return [_r('barra', nombre, 'ok', '"%s" no aparece en la barra de tareas (%d botones revisados).'
                   % (titulo, len(botones)))]
    if estilo & WS_EX_APPWINDOW:
        return [_r('barra', nombre, 'problema', 'No pude leer la barra%s, y la ventana "%s" tiene el estilo que la '
                   'muestra en la barra (WS_EX_APPWINDOW).' % ((' (%s)' % err) if err else '', titulo),
                   'aparezco en la barra de tareas')]
    return [_r('barra', nombre, 'aviso', 'No pude leer la barra de tareas%s; el estilo de la ventana "%s" está bien.'
               % ((' (%s)' % err) if err else '', titulo))]


# ----------------------------------------------------------------- todo junto
def revisar(base=None, cfg=None, ahora=None, aceptar_huellas=False):
    """Corre todos los chequeos (cada uno protegido: si uno falla queda como "aviso"). -> lista de resultados."""
    base = base or BASE
    res = []
    r_cfg, cfg_archivo = [], {}
    try:
        r_cfg, cfg_archivo = ch_config(base)
    except Exception as e:
        r_cfg = [_r('config', 'config.json', 'aviso', 'No pude revisarlo (%s).' % str(e)[:100])]
    cfg = cfg if cfg is not None else cfg_archivo
    pasos = [lambda: ch_guardia(base), lambda: ch_mcp_trabajo(base), lambda: ch_llaves(base, cfg),
             lambda: ch_brave(base), lambda: ch_accesos(base), lambda: ch_servicios(base, cfg),
             lambda: ch_microfono(cfg), lambda: ch_discos(cfg), lambda: ch_logs(base), lambda: ch_whisper(base, cfg),
             lambda: r_cfg, lambda: ch_compilar(base), lambda: ch_errores(base, ahora),
             lambda: ch_guardia_vivo(base), lambda: ch_huellas(base, aceptar_huellas),
             lambda: ch_latidos(base, cfg, ahora), lambda: ch_barra()]
    nombres = ['guardia', 'mcp', 'llaves', 'brave', 'accesos', 'servicios', 'microfono', 'discos', 'logs', 'whisper',
               'config', 'compilar', 'errores', 'guardia_vivo', 'huellas', 'latidos', 'barra']
    for nombre, paso in zip(nombres, pasos):
        try:
            res += paso()
        except Exception as e:
            res.append(_r(nombre, nombre, 'aviso', 'No pude revisarlo (%s).' % str(e)[:120]))
    return res


def problemas(res):
    return [r for r in res if r['nivel'] == 'problema']


def resumen_hablado(res):
    p = problemas(res)
    av = [r for r in res if r['nivel'] == 'aviso']
    if not p:
        return 'Estoy bien: revisé %d cosas y todo funciona.%s' % (
            len(res), ' Dejé %d detalle%s menor%s en el informe.' % (len(av), '' if len(av) == 1 else 's',
                                                                    '' if len(av) == 1 else 'es') if av else '')
    cortos = []
    for r in p:
        c = r['corto'] or r['nombre']
        if c not in cortos:
            cortos.append(c)
    if len(cortos) == 1:
        lista = cortos[0]
    else:
        lista = ', '.join(cortos[:3][:-1]) + ' y ' + cortos[:3][-1] if len(cortos) <= 3 else \
            ', '.join(cortos[:3]) + ' y %d más' % (len(cortos) - 3)
    return 'Encontré %d problema%s: %s. El detalle quedó en el informe; no arreglé nada sola.' % (
        len(p), '' if len(p) == 1 else 's', lista)


def informe_md(res, cuando=None):
    cuando = cuando or time.strftime('%Y-%m-%d %H:%M')
    marca = {'ok': 'OK', 'aviso': 'Aviso', 'problema': '**PROBLEMA**'}
    lineas = ['# Chequeo de Claudia (doctor) · %s' % cuando, '',
              resumen_hablado(res), '',
              'Solo lectura: no se arregló nada. Niveles: OK, Aviso (informativo) y PROBLEMA.', '',
              '| Estado | Qué | Detalle |', '|---|---|---|']
    orden = {'problema': 0, 'aviso': 1, 'ok': 2}
    for r in sorted(res, key=lambda r: orden.get(r['nivel'], 3)):
        lineas.append('| %s | %s | %s |' % (marca.get(r['nivel'], r['nivel']), r['nombre'],
                                           str(r['detalle']).replace('|', '/').replace('\n', ' ')))
    return '\n'.join(lineas) + '\n'


def guardar_informe(res, ruta=None):
    ruta = ruta or INFORME
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        f.write(informe_md(res))
    os.replace(tmp, ruta)
    return ruta


def chequeo_hablado(cfg=None, historial=None, log=None, base=None, informe=None):
    """Lo que usa claudia.py: revisa, guarda el informe, deja el detalle al historial (y para "dame el detalle") y
 devuelve la frase corta para decir."""
    res = revisar(base=base, cfg=cfg)
    texto = resumen_hablado(res)
    try:
        ruta = guardar_informe(res, informe)
    except Exception as e:
        ruta = None
        if log:
            log('Doctor: no pude guardar el informe (%s)' % e)
    p = problemas(res)
    if log:
        log('Doctor: %d problema(s), %d aviso(s): %s' % (len(p), len([r for r in res if r['nivel'] == 'aviso']),
                                                       '; '.join(r['nombre'] for r in p) or 'todo bien'))
    detalle = texto
    if p:
        detalle = 'Chequeo de Claudia: ' + ' '.join('%s: %s' % (r['nombre'], r['detalle']) for r in p)
    if ruta:
        detalle += ' (Informe: informes\\%s)' % os.path.basename(ruta)
    if historial:
        try:
            historial('aviso', detalle)
        except Exception:
            pass
    try:
        import salud_pc                                    # "dame el detalle" justo después
        salud_pc.recordar_detalle(detalle)
    except Exception:
        pass
    return texto


def chequeo_al_iniciar(cfg=None, log=None, base=None, espera=90, dormir=time.sleep):
    """13-11 tarde: chequeo RÁPIDO al arrancar (config "doctor_al_iniciar", false por defecto). Espera a que Claudia
 se asiente y SOLO escribe en claudia.log: no habla, no escribe el informe ni el historial. Revisa lo de
 seguridad (guardia conectado y prueba viva, huellas, mcp/trabajo, llaves), config y latidos."""
    base = base or BASE
    log = log or (lambda m: None)
    if espera:
        dormir(espera)
    res = []
    try:
        r_cfg, cfg_archivo = ch_config(base)
    except Exception as e:
        r_cfg, cfg_archivo = [_r('config', 'config.json', 'aviso', 'No pude revisarlo (%s).' % str(e)[:100])], {}
    cfg = cfg if cfg is not None else cfg_archivo
    for nombre, paso in (('guardia', lambda: ch_guardia(base)), ('guardia_vivo', lambda: ch_guardia_vivo(base)),
                         ('huellas', lambda: ch_huellas(base)), ('mcp', lambda: ch_mcp_trabajo(base)),
                         ('llaves', lambda: ch_llaves(base, cfg)), ('config', lambda: r_cfg),
                         ('latidos', lambda: ch_latidos(base, cfg))):
        try:
            res += paso()
        except Exception as e:
            res.append(_r(nombre, nombre, 'aviso', 'No pude revisarlo (%s).' % str(e)[:120]))
    p = problemas(res)
    av = [r for r in res if r['nivel'] == 'aviso']
    if p:
        log('Doctor (al iniciar): %d problema(s): %s' % (len(p), ' | '.join('%s: %s' % (r['nombre'], r['detalle'][:160])
                                                                        for r in p)))
    else:
        log('Doctor (al iniciar): todo bien (%d cosas, %d aviso(s)%s)' % (
            len(res), len(av), (': ' + '; '.join(r['nombre'] for r in av)) if av else ''))
    return res


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    res = revisar(aceptar_huellas='--aceptar-huellas' in argv)
    simb = {'ok': '[ ok ]', 'aviso': '[aviso]', 'problema': '[FALLA]'}
    for r in res:
        print('%s %s: %s' % (simb.get(r['nivel'], r['nivel']), r['nombre'], r['detalle']))
    print()
    print(resumen_hablado(res))
    if '--sin-informe' not in argv:
        print('Informe: %s' % guardar_informe(res))
    return 1 if problemas(res) else 0


if __name__ == '__main__':
    sys.exit(main())
