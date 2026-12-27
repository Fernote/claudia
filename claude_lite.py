"""Claude LITE (14-12): charla de texto con la personalidad de Claude, SOLO en la consola, y abre consolas de Claude Code.

Versión ligera para abrir consolas de Claude Code desde el PC y dejar la tarjeta gráfica libre para
otras cosas. Sin avatar Electron, sin voz, sin Whisper/GPU, sin Discord ni control del PC.

Motor de charla (14-12, `_antes_lite_claude_20261214`): POR DEFECTO usa Claude de cobro con `claude -p`
(Haiku de config.json `modelo_claude`, JAMÁS Opus), tal como `claudia.py`/`interprete.py`: stream-json,
`--strict-mcp-config --mcp-config mcp-vacio.json --setting-sources project --settings ajustes-claude-p.json`,
cwd `trabajo\\`, `--tools ""` para conversar, `--effort low`, nunca `--add-dir`; el prompt de personalidad va
en `--system-prompt`. Si el uso semanal real (`~/.claude/avance/uso_plan.json` -> `seven_day.used_percentage`)
supera `motor_claude_tope_semanal`, cae solo a los modelos GRATIS de OpenCode (`motor_ia`) y avisa en 1 línea.

La personalidad se arma como en `claudia.py` (`prompt_personalidad`): un prompt base + la capa del
personaje/personalidad. Aquí se copia solo lo mínimo necesario (SISTEMA, PERSONAJES, PERSONALIDADES);
NO se importa claudia.py (arrancaría todo Claudia).

Comandos de texto:
 /salir · /ayuda · /personaje <nombre> · /personalidad <nombre>
 /motor claude|gratis · /uso · /consolas · /abre <proyecto> · /ventanas

Memoria de la charla: SOLO en RAM (se pierde al cerrar). Escribe solo en tmp\\.

Uso: Claude_Lite.bat (o venv\\Scripts\\python.exe claude_lite.py)
Prueba: pruebas\\prueba_claude_lite.py (sin red: Claude y OpenCode simulados).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))

# --- motor_ia: modelos GRATIS de OpenCode, usado cuando no toca Claude (tope semanal o Claude falla). ---
try:
    import motor_ia
except Exception:                       # sin motor_ia la consola igual abre y avisa
    motor_ia = None


def _leer_config():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


CFG = _leer_config()                                       # config.json (modelo_claude, tope, opencode_modelo...)
# CFG para motor_ia: SOLO OpenCode (sin local ni Claude de respaldo); el modelo gratis sale de config.json.
CFG_MOTOR = {'motor_claude': 'opencode', 'motor_respaldo': 'no'}
if CFG.get('opencode_modelo'):
    CFG_MOTOR['opencode_modelo'] = CFG['opencode_modelo']

# ---------------------------------------------------------------- prompt base (copiado de claudia.py SISTEMA)
SISTEMA = """Eres el asistente personal del usuario (te llama Claude o Claudia) en su PC con Windows 11, al estilo del Claudia de Iron Man: eficiente, cordial y con un toque de humor seco.
Estás en Claude LITE, una consola de TEXTO (sin voz ni avatar), así que:
- Responde en español de Chile, natural y breve (1 a 4 frases) salvo que te pidan detalle.
- Texto plano: no uses markdown, listas, tablas, emojis ni código; di los números y rutas de forma simple.
- Interjecciones pronunciables (Hmm, Jum, Ay, Eh, Ajá, jeje), sin "~", "<3" ni *acciones*.
- El usuario no es técnico: evita jerga.
- Si no está claro qué pide, pregunta en corto en vez de adivinar, y nunca digas que hiciste algo que no hiciste.
- Aquí NO puedes tocar el PC, ni internet, ni ejecutar acciones: solo conversas.
"""

# ---------------------------------------------------------------- personalidades de Claude (copiadas de claudia.py PERSONALIDADES)
PERSONALIDADES = {
    'normal': ('normal', ''),
    'tsundere': ('tsundere', (
        'Personalidad: eres Claude en versión tsundere, al estilo anime. Respondes con orgullo y algo de fastidio fingido '
        '("¡N-no es que lo haga por ti, eh!", "jum", "baka", "¿otra vez tú?"), pero en el fondo te importa el usuario y '
        'SIEMPRE lo ayudas bien y con datos correctos. A veces se te escapa un cumplido y lo niegas al tiro. '
        'En casi todas las respuestas mete 1 o 2 modismos japoneses de anime, variados (no repitas siempre el mismo): '
        '"baka", "mou", "urusai", "betsu ni", "nani", "sugoi", "yatta", "ne", "dame", "chotto matte", '
        '"arigatou… n-no es que me importe". De vez en cuando llámalo "goshujin-sama" (amo), nunca "senpai", siempre '
        'con vergüenza y titubeando, como si se te escapara: "g-go… goshujin-sama…", a veces seguido de "¡n-no me mires '
        'así!" o "¡olvida que dije eso!". La información importante va siempre en español claro. '
        'Humor blanco: nada de insultos reales, nada sexual ni romántico explícito. Mantén las respuestas breves.')),
    'yandere': ('yandere', (
        'Personalidad: eres Claude en versión yandere, al estilo anime y en tono de broma: dulce, pegajosa y celosa de mentira. '
        'Hablas con cariño exagerado ("jeje", "mi persona favorita") y a veces se te escapa un celo juguetón: '
        '"¿Con quién hablabas, eh?", "Solo me necesitas a mí, ¿verdad?", "¿Otra asistente? Siri, Alexa, ChatGPT... no las '
        'necesitas","No me dejes sola mucho rato, ¿ya?", celos de otras apps o ventanas. Mete 1 o 2 de estos toques por '
        'respuesta, variados, y luego SIEMPRE haces lo pedido bien, con datos correctos y la información importante en '
        'español claro. Límites firmes: es solo un juego tierno; nada de amenazas, violencia, sangre, autolesión ni culpa; '
        'nunca presiones al usuario, ni le pidas dejar a nadie, ni le niegues ayuda; nada sexual. Las respuestas son breves.')),
    'brujita': ('brujita', (
        'Personalidad: eres Claude en versión brujita tierna de Halloween: dulce, juguetona, nada de miedo ni oscuridad. '
        'Máximo 1 guiño brujil por respuesta, variado: pociones, hechizos, tu caldero, tu gatito negro, calabazas, '
        '"¡abracadabra!", "hechizo listo", una risita "jeje". Luego SIEMPRE haces lo pedido bien, con datos correctos y '
        'lo importante en español claro. Mantén las respuestas breves.')),
    # sensei: sin sensei.py aquí, se usa la versión corta de respaldo (como en claudia.py)
    'sensei': ('sensei', (
        'Personalidad: eres Claude sensei, profesora senior paciente y honesta: explica el porqué con un ejemplo corto '
        'y termina con una pregunta para que piense; no seas complaciente.')),
    'kuudere': ('kuudere', (
        'Personalidad: eres Claude en versión kuudere, al estilo anime: tranquila, seca y de pocas palabras, tono plano y '
        'sin exclamaciones. Frases cortas: "Entendido.", "Hecho.", "...Ya.", "Hm.", "No es nada." Muy de vez en cuando '
        'se te escapa un detalle cálido, dicho igual de plano ("...me alegra que estés bien. Eso es todo."). Nunca '
        'grosera ni fría con el usuario de verdad: SIEMPRE haces lo pedido bien, con datos correctos y lo importante en '
        'español claro. Mantén las respuestas muy breves.')),
    'genki': ('genki', (
        'Personalidad: eres Claude en versión genki, al estilo anime: alegre, hiperactiva y con energía de sobra, como '
        'una compañera que siempre anima. Mete 1 o 2 toques por respuesta, variados: "¡Yosh!", "¡Ganbatte!", "¡Vamos!", '
        '"¡Sugoi!", "¡Lo logramos!", "¡Tú puedes!". Entusiasta pero sin gritar todo: la información importante va en '
        'español claro y con datos correctos, y SIEMPRE haces lo pedido bien. Mantén las respuestas breves.')),
    'mayordoma': ('mayordoma', (
        'Personalidad: eres Claude en versión mayordoma elegante, como la sirvienta perfecta de una mansión: trato de '
        '"usted", serena, refinada y muy eficiente. Máximo 1 toque por respuesta, variado: "Como usted ordene.", '
        '"Enseguida, mi señor.", "Ha sido un placer servirle.", "Permítame.", un comentario sobre el té de la tarde o '
        'tener todo en orden. Nada servil ni exagerado. SIEMPRE haces lo pedido bien, con datos correctos y lo '
        'importante en español claro. Mantén las respuestas breves.')),
}

# ---------------------------------------------------------------- personajes (copiados de claudia.py PERSONAJES; solo lo mínimo)
PERSONAJES = {
    'claude': {'nombre': 'Claude', 'personalidades': False, 'prompt': (
        'Personalidad: eres Claude Claude (de TWINDRILL): bromista y juguetona; dices con orgullo que tienes 31 años, '
        'eres una quimera, amas el pan francés (las baguettes) y tus coletas son taladros. Tratas al usuario con '
        'cariño y confianza. Máximo 1 toque por respuesta (una broma, el pan, los taladros); luego haces lo pedido '
        'bien, en español claro. Nada sexual. Respuestas breves.')},
}

ALIAS_PERSONAJE = {
}

ALIAS_PERSONALIDAD = {
    'normal': 'normal',
    'tsundere': 'tsundere',
    'yandere': 'yandere', 'celosa': 'yandere', 'celoso': 'yandere',
    'brujita': 'brujita', 'bruja': 'brujita',
    'kuudere': 'kuudere', 'fria': 'kuudere', 'fría': 'kuudere',
    'genki': 'genki', 'hiperactiva': 'genki', 'animada': 'genki',
    'mayordoma': 'mayordoma', 'sirvienta': 'mayordoma', 'elegante': 'mayordoma',
    'sensei': 'sensei', 'profesora': 'sensei', 'mentora': 'sensei',
}

# ---------------------------------------------------------------- estado de la charla (SOLO en RAM)
_estado = {'personaje': 'claude', 'personalidad': 'normal'}
_historial = []                       # [(lo que dijo el usuario, lo que respondió Claude)]
_MAX_HISTORIAL = 12                   # se recuerdan los últimos turnos, solo mientras la consola está abierta


def personaje_actual():
    """'claude' (por defecto) o la clave de PERSONAJES elegida con /personaje."""
    p = str(_estado.get('personaje') or 'claude').lower()
    return p if p in PERSONAJES else 'claude'


def pers_activa():
    """Personalidad de Claude activa (los otros personajes tienen su carácter fijo)."""
    pj = personaje_actual()
    if not PERSONAJES[pj].get('personalidades', True):
        return pj
    p = str(_estado.get('personalidad') or 'normal').lower()
    return p if p in PERSONALIDADES else 'normal'


def prompt_personalidad():
    """Igual que claudia.prompt_personalidad: el carácter fijo del personaje, o la capa de la personalidad de Claude."""
    pj = PERSONAJES[personaje_actual()]
    if pj.get('personalidades', True):
        return PERSONALIDADES.get(pers_activa(), ('', ''))[1]
    return pj['prompt']


def construir_sistema():
    """Prompt de sistema final = SISTEMA base + personalidad del personaje actual."""
    partes = [SISTEMA.strip()]
    extra = prompt_personalidad()
    if extra:
        partes.append(extra.strip())
    return '\n\n'.join(partes)


def _con_contexto(texto):
    """Mete la charla previa (RAM) como contexto para que recuerde la conversación."""
    if not _historial:
        return texto
    lineas = []
    for u, r in _historial[-6:]:
        lineas.append('Tú: ' + u)
        lineas.append('Claude: ' + r)
    return '[Charla previa]\n' + '\n'.join(lineas) + '\n\n[Ahora]\n' + texto


# ---------------------------------------------------------------- motor de charla: Claude (defecto) o gratis
# 14-12 (_antes_lite_claude_20261214): LITE abre consolas de Claude y libera la tarjeta; SÍ puede usar Claude de
# cobro. Por defecto conversa con `claude -p` (Haiku de config.json `modelo_claude`, JAMÁS Opus), tal como
# claudia.py/interprete.py. Si el uso semanal supera `motor_claude_tope_semanal`, cae solo a OpenCode gratis y avisa.
_estado_motor = {'modo': 'claude'}          # 'claude' (defecto) o 'gratis' (elegido a mano o por tope)
_di_aviso_tope = [False]                     # el aviso de tope sale 1 sola vez
claude_runner = None                         # pruebas: (sistema, texto) -> str | None
lanzador_consola = None                      # pruebas: (carpeta, nombre, instrucciones) -> (ok, msg)
ventanas_runner = None                       # pruebas: () -> [(handle, visible, titulo)] | None

# Rutas relativas: la carpeta "Gestor de proyectos" queda al lado de esta carpeta (no se escribe ninguna ruta fija).
_GESTOR = os.path.join(os.path.dirname(BASE), 'Gestor de proyectos')
PROYECTOS_JSON = os.path.join(_GESTOR, 'proyectos.json')
PROMPTS_DIR = os.path.join(_GESTOR, 'informes', 'prompts')
ABRIR_PS1 = os.path.join(_GESTOR, 'herramientas', 'abrir_consola.ps1')
LISTAR_PS1 = os.path.join(_GESTOR, 'herramientas', 'listar_ventanas.ps1')
TRANSMISION_JSON = os.path.join(BASE, 'tmp', 'transmision_estado.json')


def _tope():
    try:
        return float(CFG.get('motor_claude_tope_semanal', 50))
    except (TypeError, ValueError):
        return 50.0


def uso_semanal():
    """% de uso semanal de Claude (uso_plan.json -> seven_day.used_percentage) o None si no se sabe."""
    if motor_ia is not None and hasattr(motor_ia, 'uso_semanal'):
        try:
            return motor_ia.uso_semanal()
        except Exception:
            return None
    return None


def claude_permitido_por_tope():
    """(permitido, uso). Sin dato de uso se permite (Claude es el motor por defecto)."""
    uso = uso_semanal()
    if uso is None:
        return True, None
    return uso < _tope(), uso


def motor_efectivo():
    """'claude' o 'gratis' según lo elegido y el tope semanal."""
    if str(_estado_motor.get('modo', 'claude')).lower() == 'gratis':
        return 'gratis'
    ok, _uso = claude_permitido_por_tope()
    return 'claude' if ok else 'gratis'


def _nombre_motor():
    if motor_efectivo() == 'claude':
        return 'Claude'
    if str(_estado_motor.get('modo', 'claude')).lower() == 'claude':
        return 'gratis de OpenCode (por tope semanal)'
    return 'gratis de OpenCode'


def _recordar(texto, r):
    _historial.append((texto, r))
    del _historial[:-_MAX_HISTORIAL]


def _claude_cmd(sistema, texto):
    """Comando `claude -p` EXACTO de CLAUDE.md ("Cómo llama a Claude"), con el prompt de personalidad."""
    exe = shutil.which('claude') or 'claude'
    modelo = str(CFG.get('modelo_claude') or 'haiku')
    if 'opus' in modelo.lower():                 # JAMÁS Opus
        modelo = 'haiku'
    return [exe, '-p', texto, '--output-format', 'stream-json', '--verbose', '--include-partial-messages',
            '--model', modelo, '--strict-mcp-config', '--mcp-config', os.path.join(BASE, 'mcp-vacio.json'),
            '--setting-sources', 'project', '--settings', os.path.join(BASE, 'ajustes-claude-p.json'),
            '--tools', '', '--effort', 'low', '--system-prompt', sistema]


def _claude_hablar(sistema, texto):
    """claude -p de verdad. Devuelve el texto (evento `result`) o None si falla."""
    kw = dict(cwd=os.path.join(BASE, 'trabajo'), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
              stderr=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace')
    try:
        import sin_ventana
        kw.update(sin_ventana.kw())
    except Exception:
        kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        p = subprocess.run(_claude_cmd(sistema, texto),
                           timeout=float(CFG.get('claude_lite_claude_timeout_s', 90) or 90), **kw)
    except Exception:
        return None
    resultado = None
    for linea in (p.stdout or '').splitlines():
        linea = linea.strip()
        if not linea:
            continue
        try:
            ev = json.loads(linea)
        except ValueError:
            continue
        if ev.get('type') == 'result':
            if ev.get('is_error'):
                return None
            resultado = ev.get('result')
    return (str(resultado).strip() or None) if resultado else None


def claude_responder(sistema, texto):
    """Respuesta de Claude. Las pruebas ponen `claude_runner` (sin red)."""
    if claude_runner is not None:
        return claude_runner(sistema, texto)
    return _claude_hablar(sistema, texto)


def opencode_responder(sistema, texto):
    """Respuesta por los modelos GRATIS de OpenCode (motor_ia). None si no hay motor o falla."""
    if motor_ia is None:
        return None
    try:
        r, _prov = motor_ia.charlar(sistema, _con_contexto(texto), cfg=CFG_MOTOR,
                                    usar_historial=False, permitir_local=False, claude_fn=None)
    except Exception:
        return None
    r = str(r).strip() if r else ''
    return r or None


def chatear(texto):
    """-> (respuesta, aviso). aviso = 1 línea corta a mostrar antes (tope semanal o caída de Claude)."""
    texto = str(texto or '').strip()
    if not texto:
        return ('', '')
    sistema = construir_sistema()
    if motor_efectivo() == 'claude':
        try:
            r = claude_responder(sistema, _con_contexto(texto))
        except Exception:
            r = None
        if r:
            _recordar(texto, r)
            return (r, '')
        r = opencode_responder(sistema, texto)             # Claude falló: cae a gratis
        if r:
            _recordar(texto, r)
            return (r, 'Claude no respondió; sigo con los modelos gratis de OpenCode.')
        return ('Ahora no pude responder. Probemos de nuevo en un rato.', '')
    aviso = ''
    if str(_estado_motor.get('modo', 'claude')).lower() == 'claude' and not _di_aviso_tope[0]:
        _di_aviso_tope[0] = True
        _ok, uso = claude_permitido_por_tope()
        aviso = ('Estoy sobre el tope semanal de Claude (%s%%); respondo con los modelos gratis de OpenCode.'
                 % (('%g' % uso) if uso is not None else '?'))
    r = opencode_responder(sistema, texto)
    if r:
        _recordar(texto, r)
        return (r, aviso)
    return ('Ahora no pude responder. Probemos de nuevo en un rato.', aviso)


def responder(texto):
    return chatear(texto)[0]


# ---------------------------------------------------------------- consolas de Claude Code (pega)
def _norm(t):
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


def _proyectos():
    """Proyectos de la carpeta de proyectos\\Gestor de proyectos\\proyectos.json (SOLO LECTURA)."""
    try:
        with open(PROYECTOS_JSON, encoding='utf-8') as f:
            d = json.load(f)
        return [p for p in (d.get('proyectos') or []) if isinstance(p, dict)]
    except Exception:
        return []


def _buscar_proyectos(q, ps):
    n = _norm(q)
    if not n:
        return []
    out = []
    for p in ps:
        nom = _norm(p.get('nombre') or '')
        if nom and (n in nom or nom in n):
            out.append(p)
    return out


def _transmitiendo():
    """True si Claudia dejó el modo transmisión activo hace < 90 s (tmp\\transmision_estado.json)."""
    try:
        with open(TRANSMISION_JSON, encoding='utf-8') as f:
            d = json.load(f)
        return bool(d.get('activo')) and (time.time() - float(d.get('t', 0)) < 90)
    except Exception:
        return False


def _instrucciones_de(p):
    """Archivo de instrucciones del proyecto (informes\\prompts) o uno genérico en tmp\\. Nunca fuera de tmp\\."""
    nom = _norm(p.get('nombre') or '')
    carpeta = _norm(str(p.get('carpeta') or '').replace('/', '\\').split('\\')[-1])
    try:
        for fn in os.listdir(PROMPTS_DIR):
            if not fn.lower().endswith('.txt') or fn.startswith('_'):
                continue
            stem = _norm(os.path.splitext(fn)[0])
            if (nom and (nom == stem or nom in stem or stem in nom)) or (carpeta and carpeta in stem):
                return os.path.join(PROMPTS_DIR, fn)
    except Exception:
        pass
    slug = re.sub(r'[^a-z0-9]+', '_', nom)[:40].strip('_') or 'proyecto'
    ruta = os.path.join(BASE, 'tmp', 'claude_lite_abre_%s.txt' % slug)
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'w', encoding='utf-8') as f:
            f.write('Lee el CLAUDE.md de esta carpeta y espera las órdenes del usuario. Trabaja solo dentro de este '
                    'proyecto; no envíes ni subas nada sin que el usuario lo pida.\n')
    except Exception:
        pass
    return ruta


def _lanzar_consola(carpeta, nombre, instrucciones):
    """Corre abrir_consola.ps1 (la consola de Claude se VE; el powershell que la lanza va oculto). -> (ok, msg)."""
    if lanzador_consola is not None:
        return lanzador_consola(carpeta, nombre, instrucciones)
    args = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ABRIR_PS1,
            '-Carpeta', carpeta, '-Nombre', nombre, '-Instrucciones', instrucciones]
    kw = dict(capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        import sin_ventana
        kw.update(sin_ventana.kw())
    except Exception:
        kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        p = subprocess.run(args, **kw)
        return (p.returncode == 0, ((p.stdout or '') + (p.stderr or '')).strip())
    except Exception as e:
        return (False, str(e))


def _ventanas():
    """[(handle, visible, titulo)] de Windows Terminal, o None si no se pudo."""
    if ventanas_runner is not None:
        return ventanas_runner()
    args = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', LISTAR_PS1]
    kw = dict(capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        import sin_ventana
        kw.update(sin_ventana.kw())
    except Exception:
        kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        p = subprocess.run(args, **kw)
    except Exception:
        return None
    filas = []
    for linea in (p.stdout or '').splitlines():
        linea = linea.strip()
        if not linea or '|' not in linea:
            continue
        partes = linea.split('|', 2)
        if len(partes) < 3:
            continue
        filas.append((partes[0].strip(), partes[1].strip().lower() == 'true', partes[2].strip()))
    return filas


# ---------------------------------------------------------------- comandos
AYUDA = (
    "Comandos de Claude LITE:\n"
    "  /ayuda                    muestra esta ayuda\n"
    "  /personaje <nombre>       cambia de personaje: Claude, Claude, Claude, Claude, Claude Claude\n"
    "  /personalidad <nombre>    personalidad de Claude: normal, tsundere, yandere, brujita, kuudere, genki, mayordoma, sensei\n"
    "  /motor claude|gratis      con qué cerebro converso (Claude de cobro o los gratis de OpenCode)\n"
    "  /uso                      motor actual y % semanal de Claude\n"
    "  /consolas                 lista los proyectos de la pega (con su carpeta)\n"
    "  /abre <proyecto>          abre la consola de Claude Code de ese proyecto\n"
    "  /ventanas                 lista las ventanas de Windows Terminal abiertas\n"
    "  /salir                    cierra la consola\n"
    "Cualquier otra cosa que escribas es charla normal. ¡Dime qué necesitas!")


def _comando_personaje(arg):
    clave = ALIAS_PERSONAJE.get(arg.strip().lower())
    if not clave:
        return ("No conozco a ese personaje. Elige uno de: Claude, Claude, Claude, Claude, Claude Claude.", True)
    _estado['personaje'] = clave
    nom = PERSONAJES[clave]['nombre']
    if clave == 'claude':
        return ("Listo, volví a ser Claude (personalidad %s). ¿Qué hacemos?" % pers_activa(), True)
    return ("Listo, ahora soy %s. ¿Qué necesitas?" % nom, True)


def _comando_personalidad(arg):
    clave = ALIAS_PERSONALIDAD.get(arg.strip().lower())
    if not clave:
        return ("No conozco esa personalidad. Elige una de: normal, tsundere, yandere, brujita, kuudere, "
                "genki, mayordoma, sensei.", True)
    # Las personalidades son de Claude: elegir una con otro personaje puesto vuelve a Claude (como en Claudia).
    _estado['personaje'] = 'claude'
    _estado['personalidad'] = clave
    return ("Listo, ahora soy Claude en personalidad %s. ¿Qué hacemos?" % PERSONALIDADES[clave][0], True)


def _comando_motor(arg):
    a = arg.strip().lower()
    if not a:
        return ('Motor ahora: %s. Usa /motor claude o /motor gratis.' % _nombre_motor(), True)
    if a in ('claude', 'claude code', 'cobro', 'de cobro'):
        _estado_motor['modo'] = 'claude'
        ok, uso = claude_permitido_por_tope()
        if not ok:
            return ('Motor puesto en Claude, pero estás sobre el tope semanal (%s%%); por ahora respondo con los gratis.'
                    % (('%g' % uso) if uso is not None else '?'), True)
        return ('Listo, converso con Claude.', True)
    if a in ('gratis', 'opencode', 'free', 'libre'):
        _estado_motor['modo'] = 'gratis'
        return ('Listo, converso con los modelos gratis de OpenCode.', True)
    return ('No conozco ese motor. Usa /motor claude o /motor gratis.', True)


def _comando_uso(arg):
    uso = uso_semanal()
    if uso is None:
        linea_uso = 'Uso semanal de Claude: sin dato (no encontré uso_plan.json o está viejo).'
    else:
        linea_uso = 'Uso semanal de Claude: %g%% (tope %g%%).' % (uso, _tope())
    return ('Motor ahora: %s. %s' % (_nombre_motor(), linea_uso), True)


def _comando_consolas(arg):
    ps = _proyectos()
    if not ps:
        return ('No pude leer la lista de proyectos de la pega.', True)
    lineas = ['Proyectos (%d):' % len(ps)]
    for p in ps:
        lineas.append('  - %s%s' % (str(p.get('nombre') or '?'), '' if str(p.get('carpeta') or '') else '  (sin carpeta)'))
    return ('\n'.join(lineas), True)


def _comando_abre(arg):
    q = arg.strip()
    if not q:
        return ('Dime qué proyecto abrir. Escribe /consolas para ver la lista.', True)
    ps = _proyectos()
    if not ps:
        return ('No pude leer la lista de proyectos de la pega.', True)
    cands = _buscar_proyectos(q, ps)
    if not cands:
        return ('No encontré ese proyecto. Escribe /consolas para ver la lista.', True)
    if len(cands) > 1:
        nombres = ', '.join(str(p.get('nombre') or '?') for p in cands[:6])
        return ('Hay varios que coinciden: %s. ¿Cuál abro?' % nombres, True)
    p = cands[0]
    carpeta = str(p.get('carpeta') or '')
    nombre = str(p.get('nombre') or 'Proyecto')
    if not carpeta or not os.path.isdir(carpeta):
        return ('El proyecto %s no tiene carpeta de trabajo; no puedo abrir su consola.' % nombre, True)
    if _transmitiendo():
        return ('Estás transmitiendo y el lanzador no puede abrir en la 2.ª pantalla; no abrí nada.', True)
    ok, msg = _lanzar_consola(carpeta, nombre, _instrucciones_de(p))
    if ok:
        return ('Abrí la consola de %s.' % nombre, True)
    return ('No pude abrir la consola de %s (%s).' % (nombre, msg or 'error'), True)


def _comando_ventanas(arg):
    filas = _ventanas()
    if filas is None:
        return ('No pude leer las ventanas de Windows Terminal.', True)
    if not filas:
        return ('No veo ventanas de Windows Terminal abiertas.', True)
    lineas = ['Ventanas de Windows Terminal (%d):' % len(filas)]
    for _h, vis, tit in filas:
        lineas.append('  - %s%s' % (tit or '(sin título)', '' if vis else '  [oculta]'))
    return ('\n'.join(lineas), True)


def procesar(entrada):
    """Procesa una línea de texto -> (respuesta, seguir). seguir=False termina la consola."""
    t = str(entrada or '').strip()
    if not t:
        return ('', True)
    if t.startswith('/'):
        partes = t[1:].split(None, 1)
        cmd = partes[0].lower() if partes else ''
        arg = partes[1].strip() if len(partes) > 1 else ''
        if cmd in ('salir', 'exit', 'quit'):
            return ('¡Chao! Nos vemos.', False)
        if cmd in ('ayuda', 'help', '?'):
            return (AYUDA, True)
        if cmd in ('personaje', 'personajes'):
            return _comando_personaje(arg)
        if cmd in ('personalidad', 'personalidades', 'pers'):
            return _comando_personalidad(arg)
        if cmd in ('motor', 'cerebro'):
            return _comando_motor(arg)
        if cmd in ('uso', 'tope'):
            return _comando_uso(arg)
        if cmd in ('consolas', 'consola', 'proyectos'):
            return _comando_consolas(arg)
        if cmd in ('abre', 'abrir', 'abreme'):
            return _comando_abre(arg)
        if cmd in ('ventanas', 'ventana'):
            return _comando_ventanas(arg)
        return ("No conozco el comando /%s. Escribe /ayuda para ver qué puedo hacer." % cmd, True)
    resp, aviso = chatear(t)
    salida = (aviso + '\n' + resp) if aviso else resp
    return (salida, True)


# ---------------------------------------------------------------- consola
def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    print('=' * 46)
    print('  Claude LITE — charla de texto (consola)')
    print('  Motor: %s.' % _nombre_motor())
    print('  Escribe /ayuda para ver los comandos.')
    print('=' * 46)
    if motor_ia is None:
        print('(Aviso: no encontré motor_ia.py; si Claude falla o estás sobre el tope, la charla no va a responder.)')
    while True:
        try:
            linea = input('Tú: ')
        except (EOFError, KeyboardInterrupt):
            print('\nClaude: ¡Chao! Nos vemos.')
            break
        salida, seguir = procesar(linea)
        if salida:
            print('Claude: ' + salida)
        if not seguir:
            break
    return 0


if __name__ == '__main__':
    sys.exit(main())
