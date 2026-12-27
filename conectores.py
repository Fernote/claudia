"""Lista común de conectores de claude.ai para los `claude -p` de Claudia (26-11, "Conectores justos en cada claude -p").

Por qué: cada herramienta VISIBLE en una llamada se paga en cada vuelta del modelo (su definición va en el pedido).
Los conectores que se agregan a la cuenta después (Claude_Data, Google_Docs/Sheets/Slides, Meetings...) quedaban
visibles en las llamadas que no los usan: ~30 mil tokens de más por llamada (medido el 26-11).

- `otros(*usados)`: 'mcp__claude_ai_X' de TODOS los conectores conocidos menos los usados (para --disallowedTools).
- Negadas aprendidas: `aprender(args, init)` anota lo que el "init" del stream muestra y la llamada no permite (solo si
 la llamada permite únicamente herramientas MCP); `con_aprendidas(args)` lo suma a --disallowedTools en las
 siguientes llamadas, nunca algo que esa llamada permite. Archivo memoria\\conectores_negadas_aprendidas.json
 (borrarlo = volver a aprender). Solo NIEGA: nunca agrega permisos.
"""
import json
import os
import threading

BASE = os.path.dirname(os.path.abspath(__file__))
PREFIJO = 'mcp__claude_ai_'
RUTA = os.path.join(BASE, 'memoria', 'conectores_negadas_aprendidas.json')
CONOCIDOS = ('Gmail', 'Google_Drive', 'Google_Calendar', 'Google_Docs', 'Google_Sheets', 'Google_Slides', 'Slack',
             'Claude_Docs', 'Claude_Data', 'Meetings', 'EULER',
             'LICITALAB', 'CLAY', 'Figma', 'Canva', 'Read_AI')
_CANDADO = threading.Lock()     # 26-11: aprender() lee-modifica-escribe el archivo de negadas


def _extra():
    try:
        import datos_trabajo as DT
        return [c for c in DT.CONECTORES_EXTRA if isinstance(c, str)]
    except Exception:
        return []


def otros(*usados):
    """Servidores a negar: todos los conocidos (+ conectores propios de memoria) menos `usados` (nombres cortos)."""
    usados = set(usados)
    out = []
    for s in CONOCIDOS + tuple(_extra()):
        if s not in usados and PREFIJO + s not in out:
            out.append(PREFIJO + s)
    return out


def servidor(nombre):
    """'mcp__claude_ai_Slack__slack_read_file' -> 'mcp__claude_ai_Slack' (un servidor se devuelve igual)."""
    partes = str(nombre).split('__')
    return '__'.join(partes[:2]) if len(partes) >= 2 else str(nombre)


def valor_arg(args, bandera):
    try:
        return str(args[args.index(bandera) + 1])
    except (ValueError, IndexError):
        return ''


def permitida(nombre, permitidas):
    """True si `nombre` (herramienta o servidor) está cubierto por alguna entrada de --allowedTools (o la cubre)."""
    for p in permitidas:
        if p and (nombre == p or nombre.startswith(p + '__') or p.startswith(nombre + '__')):
            return True
    return False


def _en_prueba():
    """Desde la carpeta pruebas (o con CLAUDIA_PRUEBA=1) nunca se toca el archivo real de memoria."""
    if os.environ.get('CLAUDIA_PRUEBA') == '1':
        return True
    try:
        import sys
        return (os.sep + 'pruebas' + os.sep) in os.path.normcase(os.path.abspath(sys.argv[0] or ''))
    except Exception:
        return False


def ruta_def():
    return os.path.join(BASE, 'tmp', 'conectores_negadas_prueba.json') if _en_prueba() else RUTA


def aprendidas(ruta=None):
    try:
        with open(ruta or ruta_def(), encoding='utf-8') as f:
            d = json.load(f)
        return [x for x in (d.get('negadas') or []) if isinstance(x, str) and x.startswith('mcp__')]
    except Exception:
        return []


def con_aprendidas(args, ruta=None):
    """Copia de args con las negadas aprendidas sumadas a --disallowedTools (nunca una que esta llamada permite).
 Sin --allowedTools o sin --disallowedTools: igual (no se toca una llamada que no cierra herramientas)."""
    extra = aprendidas(ruta)
    if not extra or '--disallowedTools' not in args or '--allowedTools' not in args:
        return list(args)
    permitidas = [x for x in valor_arg(args, '--allowedTools').split(',') if x]
    j = args.index('--disallowedTools')
    ya = [x for x in str(args[j + 1]).split(',') if x]
    nuevas = [x for x in extra if x not in ya and not permitida(x, permitidas)]
    if not nuevas:
        return list(args)
    args = list(args)
    args[j + 1] = ','.join(ya + nuevas)
    return args


def aprender(args, init, ruta=None):
    """Si la llamada solo permite herramientas MCP: lo visible en el init que no está permitido se anota (la
 herramienta si es de un servidor que la llamada usa; el servidor entero si no). Devuelve lo nuevo anotado."""
    permitidas = [x for x in valor_arg(args, '--allowedTools').split(',') if x]
    if not permitidas or not all(p.startswith('mcp__') for p in permitidas):
        return []
    usados = {servidor(p) for p in permitidas}
    vistas = []
    for t in (init or {}).get('tools') or []:
        if not isinstance(t, str) or not t.startswith('mcp__') or permitida(t, permitidas):
            continue
        x = t if servidor(t) in usados else servidor(t)
        if x not in vistas:
            vistas.append(x)
    if not vistas:
        return []
    ruta = ruta or ruta_def()
    with _CANDADO:          # 26-11: leer-sumar-escribir de a uno (varios claude -p pueden terminar a la vez)
        previas = aprendidas(ruta)
        nuevas = [x for x in vistas if x not in previas]
        if nuevas:
            try:
                os.makedirs(os.path.dirname(ruta), exist_ok=True)
                import archivo_seguro       # temporal por hilo + reintentos (antes: ruta + '.tmp' fijo)
                archivo_seguro.escribir_json(ruta, {'negadas': previas + nuevas, 'nota': 'aprendidas del init de los '
                                                    'claude -p con conectores (conectores.aprender); borrar este '
                                                    'archivo = volver a aprender'}, ensure_ascii=False, indent=1)
            except Exception:
                return []
    return nuevas


def visibles_de_mas(args, init):
    """Para el log: herramientas MCP visibles en el init que la llamada no permite (lista corta)."""
    permitidas = [x for x in valor_arg(args, '--allowedTools').split(',') if x]
    return [t for t in (init or {}).get('tools') or [] if isinstance(t, str) and t.startswith('mcp__')
            and not permitida(t, permitidas)]
