"""Claude acceso a consola (25-11, historial "### Claude acceso a consola (25-11)").

"Claude, dile a la consola: revisa los errores" / "escríbele a Claude Code: ..." / "acceso a consola" (sin texto =
"¿Qué le digo a la consola?") MANDA ese texto como mensaje a una sesión INTERACTIVA de Claude Code abierta en el PC
(la del usuario), sin abrir ni mostrar ventanas y sin teclas simuladas.

Cómo se encargo: Claude Code tiene mensajes entre sesiones del mismo PC (herramienta SendMessage; cada sesión viva
se anota en ~\\.claude\\sessions\\<pid>.json con un pipe propio y `claude agents --json` las lista). Claudia lanza UNA
`claude -p` corta (Haiku, solo la herramienta SendMessage, sin MCP, cwd trabajo\\, ajustes-claude-p.json con el
guardia) cuya única tarea es llamar SendMessage(to=<sesión>, message=<texto>). El guardia solo la deja pasar con la
firma CLAUDIA_CONSOLA_ENVIO (destino + huella del texto, HMAC, 2 min, un solo uso) que Claudia pone tras el "sí".

Límites (en CLAUDE, no en la consola): nunca desde el celular/Discord/tareas automáticas, nunca por iniciativa propia,
solo texto que el usuario dijo en este turno, siempre "¿Lo mando?" + "sí", y un filtro local de palabras peligrosas
(`consola_claude_bloqueadas`) que hace que Claude diga "Eso no lo mando yo: escríbelo tú en la consola".
Registro de todo (enviado, bloqueado, cancelado, falló, remoto) en informes\\consola_claude.log.
"""
import json
import os
import re
import subprocess
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
TRABAJO = os.path.join(BASE, 'trabajo')
AJUSTES = os.path.join(BASE, 'ajustes-claude-p.json')
MCP_VACIO = os.path.join(BASE, 'mcp-vacio.json')
LOG = os.path.join(BASE, 'informes', 'consola_claude.log')
SESIONES = os.path.join(os.path.expanduser('~'), '.claude', 'sessions')
LOG_MAX = 512 * 1024
VIGENCIA_S = 60                 # s para contestar "¿Lo mando?" o dictar el texto
ESPERA_ENVIO_S = 90             # s máximo de la claude -p mensajera
TEXTO_MAX = 1500                # caracteres del mensaje

FRASE_PEDIR = '¿Qué le digo a la consola?'
FRASE_PREGUNTA = 'Le mando a la consola%s: «%s». ¿Lo mando?'
FRASE_BLOQUEADA = 'Eso no lo mando yo: escríbelo tú en la consola.'
FRASE_REMOTO = 'Eso hazlo desde el PC.'
FRASE_NINGUNA = 'No hay ninguna consola abierta.'
FRASE_NO_ESA = 'No encontré abierta la consola de %s.'
FRASE_NO = 'Ok, no lo mando.'
FRASE_NADA = 'Ok, no le digo nada.'
FRASE_OK = 'Listo, se lo mandé a la consola.'
FRASE_FALLO = 'No pude mandárselo a la consola.'
FRASE_APAGADO = 'Lo de mandarle mensajes a la consola está apagado.'
FRASE_SIN_DICTADO = 'No te escuché el mensaje. ¿Qué le digo a la consola?'
PREFIJO_ENCARGO = '[Dictado por voz a Claude] '

# destinos con nombre: clave -> (cómo se dice, textos a buscar en el nombre o la carpeta de la sesión)
DESTINOS = {
    'claudia': (r'claudia|claude', ('claudia',)),
    'trabajo': (r'(?:el\s+|la\s+)?(?:trabajo|pega|chamba)|chile\s+emprende', ('proyecto', 'chile-emprende')),
    'iso': (r'(?:la\s+)?iso(?:\s+27001)?', ('iso',)),
    'calendario': (r'(?:el\s+)?calendario(?:\s+proyecto)?', ('calendario',)),
}

# --------------------------------------------------------------------------------------------- filtro peligroso
# Sobre el texto sin tildes y en minúsculas. Editable en config "consola_claude_bloqueadas" (lista de expresiones);
# si la clave no está, se usa esta lista.
BLOQUEADAS = [
    r'\belimin\w*', r'\bborr(?:a|ar|as|e|en|es|o|ado|ada|ados|adas|ando|aste|amos|emos|alo|ala|alos|alas|arlo|'
    r'arla|arlos|arlas|ame|arme|ale|arle|ate)\b', r'\bsuprim\w*', r'\bdestru\w*', r'\bdestroy\w*',
    r'\bvaci(?:a|ar|as|e|en|es|ado|ada|ando|alo|ala|arlo|arla|ate)\b', r'\bformate\w*', r'\bformat\s+[a-z]:',
    r'\breset\w*', r'\bresete\w*', r'\brm\b', r'\brmdir\b', r'\bdel\s+/', r'\bdel\s+[a-z]:', r'remove-item',
    r'\bdelete\w*', r'\bdrop\b', r'\btruncat\w*', r'\bwipe\w*', r'\bpurg\w*', r'force[\s-]*push',
    r'push\s+(?:-f\b|--force)', r'--force', r'(?<![\w-])-(?:rf|fr)\b', r'\bdesinstal\w*', r'\buninstall\w*',
    r'\b(?:apag|reinici|suspend|hibern)\w*\s+(?:el\s+|la\s+|mi\s+|tu\s+)?(?:pc|computador\w*|computadora|'
    r'equipo|compu|maquina|windows|ordenador)\b', r'\bshutdown\b', r'restart-computer', r'stop-computer',
    r'\bpermisos_total\b', r'permisos\s+total', r'\bbypass\w*', r'dangerously', r'skip[\s-]*permissions',
    r'\bcontrasen\w*', r'\bpassword\w*', r'\bpasswd\b', r'\bclaves?\b', r'\btokens?\b', r'\bcredencial\w*',
    r'\bsecret\w*', r'api[\s_-]*keys?\b',
    r'\bpag(?:a|ar|as|ue|uen|ues|o|amos|ado|ada|alo|ala|arle|ale|aste)\b', r'\bpay(?:s|ing|ment\w*)?\b',
    r'\bcompr(?:a|ar|as|e|en|es|o|ado|ada|amos|alo|ala|arlo|arla|ame|ale)\b', r'\bbuy\w*', r'\bpurchas\w*',
    r'\btransfier\w*', r'\btransfer\w*',
    r'\b(?:envi|mand|escrib|respond|contest|reenvi|send)\w*\s+(?:\S+\s+){0,4}?(?:un\s+|el\s+|los\s+)?'
    r'(?:mensajes?|mails?|emails?|e-mails?|mensajes?|whatsapp|wsp|chat|dm|md|messages?)\b',
    r'\b(?:mensaje|mail|email|mensaje|whatsapp|chat)\w*\s+(?:a|para)\s+[a-z]', r'\bsend\s+(?:an?\s+)?(?:e-?mail|message)',
    r'\bpublic(?:a|ar|alo|ala)\b', r'\bpostea\w*', r'\btwitea\w*', r'\btuitea\w*',
]


def _sin_tildes(t):
    """Minúsculas y sin tildes, CON EL MISMO LARGO que el original (para recortar el texto original por posición)."""
    return ''.join((unicodedata.normalize('NFD', c)[:1] or c).lower() for c in str(t or ''))


def bloqueada(texto, patrones=None):
    """La primera expresión peligrosa que aparece en el texto, o None."""
    s = _sin_tildes(texto)
    for p in (BLOQUEADAS if patrones is None else patrones):
        try:
            if re.search(p, s):
                return p
        except re.error:
            continue
    return None


# --------------------------------------------------------------------------------------------- entender
_DEST_ALT = '|'.join('(?P<d_%s>%s)' % (k, v[0]) for k, v in DESTINOS.items())
_INICIO = r'^\s*(?:(?:oye|hey|ey|ya)\s*,?\s+)?(?:(?:claude|migu|claudia|claude)\b\s*[,.:]?\s*)?(?:por\s+favor\s*,?\s*)?'
_CONSOLA = (r'(?:la\s+|el\s+|mi\s+|tu\s+)?(?:consola(?:\s+de\s+claude(?:\s+code)?)?|'
            r'(?:claude|claudio|cloud|clod|clau)\s*code)')
_VERBO = (r'(?:(?:dile|dale|di|decile|escribele|escribe|escribile|mandale|manda|mandele|enviale|envia|pasale|'
          r'pidele|preguntale|avisale|ponle|ponele)\s+(?:a\s+|en\s+|por\s+)?' + _CONSOLA +
          r'|(?:dale\s+|dame\s+)?acceso\s+a\s+(?:la\s+)?consola)')
PATRON = re.compile(
    _INICIO + _VERBO +
    r'(?:\s+(?:de|del|en)\s+(?:la\s+carpeta\s+(?:de|del)\s+)?(?:(?:' + _DEST_ALT + r')\b|'
    r'(?P<d_otro>(?:la\s+|el\s+)?[a-z0-9][\w-]{1,30})(?=\s*[:,]|\s+que\b)))?'
    r'(?P<sep>\s*[:,;.-]+\s*|\s+que\s+|\s+esto\s*:?\s*|\s+)?(?P<msg>.*)$', re.S)
_RELLENO = re.compile(r'^(?:por\s+favor|porfa|pls|ahora|ya|nada|eso)?[\s.,;:!¡?¿-]*$')


def entender(texto):
    """None si no es para la consola. Si sí: {'accion': 'pedir'|'mandar', 'destino': clave|texto|None,
 'mensaje': texto original recortado}."""
    original = str(texto or '').strip()
    s = _sin_tildes(original)
    s = s.replace('¿', ' ').replace('¡', ' ')      # mismo largo
    m = PATRON.match(s)
    if not m:
        return None
    destino = None
    for k in DESTINOS:
        if m.group('d_' + k):
            destino = k
            break
    if destino is None and m.group('d_otro'):
        destino = re.sub(r'^(?:la|el)\s+', '', m.group('d_otro')).strip() or None
    sep = m.group('sep') or ''
    msg = original[m.start('msg'):].strip() if m.group('msg') is not None else ''
    if msg and not sep and m.group('msg') and not m.group('msg')[0].isspace() and m.start('msg') > 0 \
            and s[m.start('msg') - 1].isalnum():
        return None                                 # "consolas", "consolador"...: no era la consola
    msg = msg.strip(' "\'«»“”')
    if not msg or _RELLENO.match(_sin_tildes(msg)):
        return {'accion': 'pedir', 'destino': destino, 'mensaje': ''}
    return {'accion': 'mandar', 'destino': destino, 'mensaje': msg[:TEXTO_MAX]}


def es_pedido(texto):
    return entender(texto) is not None


def dictado(texto):
    """Lo que dictó tras "¿Qué le digo a la consola?" (sin "Claude," al comienzo)."""
    t = str(texto or '').strip()
    m = re.match(_INICIO, _sin_tildes(t))
    if m:
        t = t[m.end():]
    return t.strip(' "\'«»“”')[:TEXTO_MAX]


def dicho_por_usuario(mensaje, dicho):
    """El mensaje tiene que estar en lo que el usuario dijo en este turno (nunca texto inventado por el intérprete
 ni sacado de una página o video)."""
    a = re.sub(r'[^a-z0-9]+', ' ', _sin_tildes(mensaje)).strip()
    b = re.sub(r'[^a-z0-9]+', ' ', _sin_tildes(dicho)).strip()
    return bool(a) and a in b


# --------------------------------------------------------------------------------------------- sesiones
def listar_sesiones(exe='claude', correr=None):
    """Sesiones vivas de Claude Code (`claude agents --json`). Lista de dicts; [] si no hay o falla."""
    correr = correr or subprocess.run
    try:
        r = correr([exe, 'agents', '--json'], capture_output=True, text=True, encoding='utf-8', errors='replace',
                   timeout=20, cwd=TRABAJO if os.path.isdir(TRABAJO) else None,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        datos = json.loads((r.stdout or '').strip() or '[]')
    except Exception:
        return []
    sesiones = [d for d in datos if isinstance(d, dict)] if isinstance(datos, list) else []
    for d in sesiones:                    # `agents --json` no trae "entrypoint" (sdk-cli = un claude -p de Claudia)
        if 'entrypoint' not in d and d.get('pid'):
            try:
                with open(os.path.join(SESIONES, '%d.json' % int(d['pid'])), encoding='utf-8') as f:
                    d['entrypoint'] = json.load(f).get('entrypoint')
            except (OSError, ValueError, TypeError):
                pass
    return sesiones


def _interactiva_del_usuario(d):
    """Solo sesiones interactivas de la persona: fuera las de Claudia (sdk-cli, cwd trabajo\\) y las sin nombre."""
    if str(d.get('kind') or '') != 'interactive' or not str(d.get('name') or '').strip():
        return False
    if str(d.get('entrypoint') or '').lower().startswith('sdk'):
        return False
    cwd = os.path.normcase(os.path.abspath(str(d.get('cwd') or '.')))
    return not (cwd == os.path.normcase(TRABAJO) or cwd.startswith(os.path.normcase(TRABAJO) + os.sep))


def elegir(sesiones, destino=None):
    """La sesión destino (dict) o None. Sin destino (o "claudia"): la de Claudia más reciente (nombre "claudia..." o
 carpeta de Claudia). Con destino: la más reciente cuyo nombre o carpeta lo contenga."""
    vivas = [d for d in (sesiones or []) if _interactiva_del_usuario(d)]
    if destino in (None, '', 'claudia'):
        cands = [d for d in vivas if str(d.get('name')).lower().startswith('claudia')
                 or os.path.normcase(os.path.abspath(str(d.get('cwd') or '.'))) == os.path.normcase(BASE)]
    else:
        buscar = DESTINOS[destino][1] if destino in DESTINOS else (_sin_tildes(destino),)
        cands = []
        for d in vivas:
            nombre = _sin_tildes(d.get('name'))
            carpeta = _sin_tildes(os.path.basename(str(d.get('cwd') or '').rstrip('\\/')))
            if any(b in nombre or b in carpeta for b in buscar):
                cands.append(d)
    if not cands:
        return None
    return max(cands, key=lambda d: float(d.get('startedAt') or 0))


def nombre_destino(destino):
    if destino in (None, '', 'claudia'):
        return ''
    return {'trabajo': 'del trabajo', 'iso': 'de ISO', 'calendario': 'del calendario'}.get(destino, 'de %s' % destino)


# --------------------------------------------------------------------------------------------- registro
def registrar(estado, sesion, texto, motivo=''):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            os.replace(LOG, LOG + '.1')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s | %-9s | %-22s | %s%s\n' % (
                time.strftime('%Y-%m-%d %H:%M:%S'), estado, str(sesion or '-')[:40],
                re.sub(r'\s+', ' ', str(texto or ''))[:TEXTO_MAX], (' | ' + motivo) if motivo else ''))
    except OSError:
        pass


# --------------------------------------------------------------------------------------------- envío
SISTEMA = ('Eres un mensajero. Tu ÚNICA tarea: llamar UNA sola vez a la herramienta SendMessage con los valores '
           '"to" y "message" EXACTOS del JSON que te dan (sin cambiar, traducir, resumir ni agregar ni un carácter; '
           'sin "summary" ni otras opciones). No hagas nada más. Si funciona responde solo OK; si falla responde '
           'FALLO y el motivo en pocas palabras.')


def armar_args(exe, modelo='haiku', modo='auto'):
    args = [exe, '-p', '--output-format', 'stream-json', '--verbose', '--model', modelo, '--system-prompt', SISTEMA,
            '--strict-mcp-config', '--mcp-config', MCP_VACIO, '--setting-sources', 'project',
            '--tools', 'SendMessage', '--allowedTools', 'SendMessage', '--permission-mode', modo,
            '--no-session-persistence', '--max-turns', '3', '--effort', 'low']
    if os.path.exists(AJUSTES):
        args += ['--settings', AJUSTES]
    return args


def texto_encargo(mensaje, prefijo=None):
    return (PREFIJO_ENCARGO if prefijo is None else prefijo) + str(mensaje or '').strip()


def _resultado(eventos):
    """(ok, detalle) mirando el tool_result de SendMessage."""
    ids = set()
    for ev in eventos:
        if ev.get('type') == 'assistant':
            for b in (ev.get('message') or {}).get('content') or []:
                if isinstance(b, dict) and b.get('type') == 'tool_use' and b.get('name') == 'SendMessage':
                    ids.add(b.get('id'))
    for ev in eventos:
        if ev.get('type') != 'user':
            continue
        for b in (ev.get('message') or {}).get('content') or []:
            if not isinstance(b, dict) or b.get('type') != 'tool_result' or b.get('tool_use_id') not in ids:
                continue
            c = b.get('content')
            txt = c if isinstance(c, str) else ' '.join(str(x.get('text') or '') for x in (c or [])
                                                        if isinstance(x, dict))
            if b.get('is_error') or re.search(r'GUARDIA DE CLAUDIA|hook error|permission\s+denied|not\s+listed|'
                                              r'no (?:live )?(?:agent|session)', txt, re.I):
                return False, txt[:300]
            return True, txt[:300]
    if not ids:
        return False, 'la mensajera no llamó a SendMessage'
    return False, 'SendMessage sin respuesta'


def enviar(sesion, mensaje, exe='claude', firmar=None, modelo='haiku', modo='auto', popen=None,
           espera=ESPERA_ENVIO_S, prefijo=None):
    """Manda el mensaje a la sesión (nombre). firmar(destino, texto) -> firma del guardia. Devuelve (ok, detalle).
 29-11: `prefijo` (consolas_celular.py: "[Escrito desde la app del celular] "); None = el de la voz."""
    popen = popen or subprocess.Popen
    texto = texto_encargo(mensaje, prefijo)
    env = dict(os.environ)
    env.pop('CLAUDIA_ORIGEN', None)
    if firmar is None:
        import guardia
        firmar = guardia.firmar_consola
    env['CLAUDIA_CONSOLA_ENVIO'] = firmar(sesion, texto)
    pedido = json.dumps({'to': sesion, 'message': texto}, ensure_ascii=False)
    try:
        p = popen(armar_args(exe, modelo, modo), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                  stderr=subprocess.DEVNULL, cwd=TRABAJO, env=env, text=True, encoding='utf-8', errors='replace',
                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except OSError as e:
        return False, 'no pude lanzar Claude (%s)' % type(e).__name__
    vigia = threading.Timer(espera, p.kill)
    vigia.daemon = True
    vigia.start()
    eventos = []
    try:
        try:
            p.stdin.write(pedido)
            p.stdin.close()
        except OSError:
            pass
        for linea in p.stdout:
            linea = linea.strip()
            if linea.startswith('{'):
                try:
                    eventos.append(json.loads(linea))
                except ValueError:
                    pass
        p.wait(timeout=10)
    except Exception as e:
        return False, 'falló la mensajera (%s)' % type(e).__name__
    finally:
        vigia.cancel()
    return _resultado(eventos)
