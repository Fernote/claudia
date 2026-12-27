"""Consolas en la app del celular (29-11, historial "Consolas en la app del celular (29-11)").

Desde la app de Claude el usuario VE las sesiones de Claude Code abiertas en el PC (las "consolas"), entra a una, lee la
conversación limpia (sus mensajes, lo que dice Claude y cada herramienta en una línea), ve la PANTALLA de esa consola
(texto que hay en su ventana, o una foto de la ventana) y le ESCRIBE.

Escribir (dos caminos):
 - teclado (excepción a "no simular teclado" autorizada por el usuario el 29-11): las teclas se escriben DIRECTO en
 el buffer de entrada de la consola del claude.exe de ESA sesión (herramientas\\consola_puente.py, proceso aparte,
 AttachConsole + WriteConsoleInputW). No mueve el foco ni pasa por la ventana del frente: no puede caer en otra
 ventana. Sirve para contestar las preguntas de permiso (1/2/3, Esc) y comandos con "/". Se niega con un juego
 abierto, en modo transmisión, con `consolas_teclado` false, y fuera de la casa si `consolas_teclado_solo_casa`.
 - mensaje: el mismo SendMessage firmado de consola_claude.py (la sesión lo recibe como mensaje de otra sesión).
Todo con la firma HMAC de la app (celular_servidor.py rechaza lo no firmado) + huella/PIN dentro de la app para cada
envío o tecla. Para ENTRAR ya no se pide desde el 30-11 (clave consolas_huella_entrar para volverla a pedir).
Pestaña "📋 Estado" (30-11): estado(). "➕ Abrir consola" (30-11): proyectos_abrir() + abrir(). Cada envío
queda en informes\\consolas_celular.log (hora, modo, resultado, consola, ip, celular, texto). Del texto mostrado se
tapan las cosas con pinta de clave (`tapar_claves`).
"""
import glob
import json
import os
import re
import subprocess
import sys
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
TRABAJO = os.path.join(BASE, 'trabajo')
CLAUDE_DIR = os.path.join(os.path.expanduser('~'), '.claude')
SESIONES = os.path.join(CLAUDE_DIR, 'sessions')
PROYECTOS = os.path.join(CLAUDE_DIR, 'projects')
PUENTE = os.path.join(BASE, 'herramientas', 'consola_puente.py')
PY_VENV = os.path.join(BASE, 'venv', 'Scripts', 'python.exe')
LOG = os.path.join(BASE, 'informes', 'consolas_celular.log')
TMP = os.path.join(BASE, 'tmp', 'consolas_celular')
LOG_MAX = 512 * 1024
TEXTO_MAX = 1500                 # caracteres de un envío
ITEM_MAX = 50000                 # 1.40: caracteres de cada mensaje mostrado (mensajes largos enteros; la app los colapsa con "Ver más")
ITEMS_MAX = 400                  # mensajes que se mandan a la app (la app muestra hasta 400)
COLA_BYTES = 200000000           # 26-12: cuánto del final del .jsonl se lee la primera vez (las imágenes pesan)
ENVIOS_POR_MIN = 20
PREFIJO_MENSAJE = '[Escrito desde la app del celular] '
TECLAS = ('1', '2', '3', 'esc', 'enter', 'arriba', 'abajo', 'tab', 'espacio')   # 02-12: + espacio (marcar varias)
UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
APODOS = {'claudia': 'Claude (Claudia)', 'claudiacelular': 'App de Claude (celular)', 'proyecto': 'Proyecto',
          'calendario-proyecto': 'Calendario PROYECTO', 'iso 27001': 'ISO 27001'}

AVANCE_DIR = os.path.join(CLAUDE_DIR, 'avance')            # 30-11: lista de avance de cada sesión (<sid>.json)
USO_PLAN = os.path.join(AVANCE_DIR, 'uso_plan.json')       # 30-11: uso del plan (statusline.js)
AYUDANTES_MAX = 15

# 30-11 (_antes_consolas_estado_20261130): consolas_huella_entrar = pedir huella/PIN también para ENTRAR (antes
# siempre; ahora no por defecto). Para ESCRIBIR o mandar teclas la app pide huella siempre (condición de la
# excepción de teclado del 29-11). La firma de la app se exige siempre.
DEFECTOS = {'consolas_celular': True, 'consolas_teclado': True, 'consolas_teclado_solo_casa': False,
            'consolas_mensaje': True, 'consolas_huella_entrar': False, 'consolas_abrir': True,
            'consolas_abrir_con_juego': True}   # 14-12: el usuario autorizó abrir consolas aunque haya un juego

# ------------------------------------------------------------------------------------------- tapar claves
_CLAVES = [
    re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|$)', re.S),
    re.compile(r'\bsk-ant-[A-Za-z0-9_\-]{8,}'),
    re.compile(r'\bsk-(?:proj-)?[A-Za-z0-9_\-]{16,}'),
    re.compile(r'\bgh[pousr]_[A-Za-z0-9]{20,}'),
    re.compile(r'\bgithub_pat_[A-Za-z0-9_]{20,}'),
    re.compile(r'\bxox[abposr]-[A-Za-z0-9\-]{10,}'),
    re.compile(r'\bAKIA[0-9A-Z]{16}\b'),
    re.compile(r'\bAIza[0-9A-Za-z_\-]{30,}'),
    re.compile(r'\bya29\.[0-9A-Za-z_\-]{20,}'),
    re.compile(r'\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}'),
    re.compile(r'\b[MN][A-Za-z\d_\-]{23,27}\.[\w\-]{6}\.[\w\-]{27,}'),             # llave de bot de Discord
    re.compile(r'(?i)\b(?:Bearer|Bot)\s+[A-Za-z0-9._\-+/=]{20,}'),
]
_CLAVE_IGUAL = re.compile(
    r'(?i)(\b(?:api[_\-]?key|apikey|token|access[_\-]?token|refresh[_\-]?token|secret|client[_\-]?secret|password|'
    r'passwd|pwd|contrase[ñn]a|clave|local[_\-]?key|access[_\-]?key|private[_\-]?key|auth|authorization|'
    r'peertoken|cookie)\b["\']?\s*[:=]\s*["\']?)([^\s"\'&,;<>]{6,})')
_LARGO = re.compile(r'(?<![A-Za-z0-9_\-])[A-Za-z0-9_\-+/]{32,}={0,2}(?![A-Za-z0-9_\-])')
TAPADO = '••••(oculto)'


def _pinta_aleatoria(s):
    """Texto largo sin espacios con mayúsculas, minúsculas y números mezclados (no rutas, no uuid, no hex)."""
    if '/' in s and s.count('/') > 2:
        return False                                      # ruta o enlace
    if re.fullmatch(r'[0-9a-fA-F\-]+', s):
        return False                                      # hex / uuid / huella
    return bool(re.search(r'[A-Z]', s) and re.search(r'[a-z]', s) and re.search(r'\d', s))


def tapar_claves(texto):
    t = str(texto or '')
    for p in _CLAVES:
        t = p.sub(TAPADO, t)
    t = _CLAVE_IGUAL.sub(lambda m: m.group(1) + TAPADO, t)
    t = _LARGO.sub(lambda m: TAPADO if _pinta_aleatoria(m.group(0)) else m.group(0), t)
    return t


# ------------------------------------------------------------------------------------------- sesiones
def apodo(cwd):
    """Como la barra (statusline.js): "Claude (Claudia)", "Claude (Claudia) › chibi", "Proyecto"..."""
    actual = str(cwd or '').rstrip('\\/')
    m = re.match(r'^([a-zA-Z]:[\\/]claude[\\/][^\\/]+)', actual)
    if not m:
        return os.path.basename(actual) or actual or '?'
    proyecto = m.group(1)
    base = os.path.basename(proyecto)
    txt = APODOS.get(base.lower(), base)
    if len(actual) > len(proyecto):
        txt += ' › ' + os.path.basename(actual)
    return txt


def _vivo(pid, proc_start=None):
    """El proceso existe, es claude.exe y (si se sabe) nació cuando dice la sesión (no un pid reciclado)."""
    try:
        import psutil
        p = psutil.Process(int(pid))
        if 'claude' not in (p.name() or '').lower():
            return False
        if proc_start:
            nacio = int(proc_start) / 1e7 - 11644473600          # FILETIME -> segundos desde 1970
            if abs(p.create_time() - nacio) > 5:
                return False
        return True
    except Exception:
        return False


def _de_trabajo(cwd):
    c = os.path.normcase(os.path.abspath(str(cwd or '.')))
    t = os.path.normcase(TRABAJO)
    return c == t or c.startswith(t + os.sep)


def listar(sesiones_dir=None, vivo=None):
    """Consolas interactivas abiertas (sin los claude -p de Claudia). Solo campos seguros (nada de pipes ni tokens)."""
    vivo = vivo or _vivo
    out = []
    for ruta in glob.glob(os.path.join(sesiones_dir or SESIONES, '*.json')):
        if not re.fullmatch(r'\d+\.json', os.path.basename(ruta)):
            continue
        try:
            with open(ruta, encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or str(d.get('kind') or '') not in ('interactive', 'bg'):     # tambien las de segundo plano
            continue
        if str(d.get('entrypoint') or '').lower().startswith('sdk') or _de_trabajo(d.get('cwd')):
            continue
        sid = str(d.get('sessionId') or '')
        if not UUID.match(sid) or not d.get('pid') or not vivo(d.get('pid'), d.get('procStart')):
            continue
        out.append({'id': sid, 'pid': int(d['pid']), 'nombre': str(d.get('name') or '')[:60],
                    'proyecto': apodo(d.get('cwd')), 'carpeta': str(d.get('cwd') or ''),
                    'estado': str(d.get('status') or ''),
                    'actualizado': round(float(d.get('updatedAt') or d.get('startedAt') or 0) / 1000.0, 1),
                    'inicio': round(float(d.get('startedAt') or 0) / 1000.0, 1)})
    out.sort(key=lambda s: -s['actualizado'])
    return out


def buscar(sid, sesiones=None):
    if not UUID.match(str(sid or '')):
        return None
    for s in (listar() if sesiones is None else sesiones):
        if s['id'] == sid:
            return s
    return None


# ------------------------------------------------------------------------------------------- conversación
_CACHE = {}
_CACHE_LOCK = threading.Lock()


def ruta_jsonl(sid, proyectos_dir=None):
    if not UUID.match(str(sid or '')):
        return None
    hallados = glob.glob(os.path.join(proyectos_dir or PROYECTOS, '*', sid + '.jsonl'))
    return max(hallados, key=os.path.getmtime) if hallados else None


def _corto(t, n=ITEM_MAX):
    t = str(t or '').strip()
    return t if len(t) <= n else t[:n - 1] + '…'


def _etiqueta(txt, nombre):
    m = re.search(r'<%s>(.*?)</%s>' % (nombre, nombre), txt, re.S)
    return m.group(1).strip() if m else ''


def resumen_herramienta(nombre, entrada):
    """'🔧 Bash: Actualizar lista de avance' (una línea, sin volcar el contenido)."""
    e = entrada if isinstance(entrada, dict) else {}
    det = ''
    for k in ('description', 'file_path', 'path', 'pattern', 'url', 'query', 'command', 'prompt', 'skill',
              'subject', 'action', 'title'):
        v = e.get(k)
        if isinstance(v, str) and v.strip():
            det = v.strip()
            break
    det = re.sub(r'\s+', ' ', det)
    return '🔧 %s%s' % (nombre or '?', (': ' + _corto(det, 140)) if det else '')


PREGUNTA_MAX = 6000              # 02-12: una pregunta con opciones se muestra entera (cabe más que un mensaje)


def preguntas_de(entrada):
    """02-12 (AskUserQuestion en la app): [{'pregunta', 'encabezado', 'multi', 'opciones': [{'label', 'desc'}]}]
 limpio (TODAS las preguntas y opciones; claves tapadas)."""
    e = entrada if isinstance(entrada, dict) else {}
    out = []
    for q in (e.get('questions') or []):
        if not isinstance(q, dict):
            continue
        ops = []
        for o in (q.get('options') or []):
            if isinstance(o, dict):
                ops.append({'label': _corto(tapar_claves(o.get('label')), 200),
                            'desc': _corto(tapar_claves(o.get('description')), 600)})
        out.append({'pregunta': _corto(tapar_claves(q.get('question')), 800),
                    'encabezado': _corto(tapar_claves(q.get('header')), 60),
                    'multi': bool(q.get('multiSelect')), 'opciones': ops})
    return out


def texto_preguntas(preguntas):
    """Las preguntas en texto plano (lo que ve una app vieja, que no conoce el tipo 'pregunta')."""
    partes = []
    for q in preguntas:
        cab = ('[%s] ' % q['encabezado']) if q.get('encabezado') else ''
        lin = ['❓ ' + cab + q.get('pregunta', '') + (' (puedes elegir varias)' if q.get('multi') else '')]
        for i, o in enumerate(q.get('opciones') or [], 1):
            lin.append('  %d. %s' % (i, o['label']) + (' — ' + o['desc'] if o.get('desc') else ''))
        lin.append('  %d. Otra respuesta (escribirla)' % (len(q.get('opciones') or []) + 1))
        partes.append('\n'.join(lin))
    return '\n\n'.join(partes)


def respuestas_de(d, b, preguntas):
    """Texto de lo que contestó el usuario a una AskUserQuestion (de toolUseResult.answers o del tool_result)."""
    if b.get('is_error'):
        return '✖ Pregunta cancelada (no se contestó).'
    tur = d.get('toolUseResult') if isinstance(d.get('toolUseResult'), dict) else {}
    resp = tur.get('answers') if isinstance(tur.get('answers'), dict) else {}
    lin = []
    for q in preguntas or []:
        r = resp.get(q.get('pregunta')) if resp else None
        if r is None:
            # la pregunta guardada puede venir acortada: se busca por el comienzo
            r = next((v for k, v in resp.items() if str(k).startswith(q.get('pregunta', '')[:60])), None)
        if r is not None:
            lin.append('%s%s' % ((q['encabezado'] + ': ') if q.get('encabezado') else '', str(r)))
    if not lin:
        for v in resp.values():
            lin.append(str(v))
    if not lin:
        t = _texto_resultado(b)
        m = re.findall(r'"[^"]*"="(.*?)"(?=[.,]\s|\s*$|\.\s)', t)
        lin = m or ([re.sub(r'\s+', ' ', t)[:400]] if t.strip() else [])
    return '✅ Respondiste: ' + ' · '.join(lin) if lin else '✅ Respondida.'


def _items_de(linea_json, pendientes, estados=None, preguntas=None):
    """Lista de items de una línea del .jsonl. `pendientes`: {tool_use_id: hora} (se va actualizando).
 30-11 (charla con colores de Claude Code): `estados` {tool_use_id: 'ok'|'error'} se llena con los resultados.
 02-12: `preguntas` {tool_use_id: [preguntas]} de las AskUserQuestion, para mostrar luego la respuesta."""
    d = linea_json
    if preguntas is None:
        preguntas = {}
    if d.get('isSidechain'):
        return []
    tipo = d.get('type')
    uid = str(d.get('uuid') or '')
    hora = str(d.get('timestamp') or '')
    msg = d.get('message') or {}
    cont = msg.get('content')
    out = []

    def item(t, txt, n=ITEM_MAX):
        txt = _corto(tapar_claves(txt), n)
        if txt:
            out.append({'u': uid + ('#%d' % len(out) if out else ''), 't': hora, 'tipo': t, 'texto': txt})

    if tipo == 'user':
        if isinstance(cont, list):
            for b in cont:
                if isinstance(b, dict) and b.get('type') == 'tool_result':
                    pendientes.pop(b.get('tool_use_id'), None)
                    if estados is not None:
                        estados[b.get('tool_use_id')] = 'error' if b.get('is_error') else 'ok'
                    if b.get('tool_use_id') in preguntas:              # 02-12: lo que contestó a la pregunta
                        item('respuesta', respuestas_de(d, b, preguntas.pop(b.get('tool_use_id'))))
        if d.get('isMeta'):
            return out                                     # 02-12: solo la respuesta a una pregunta, si la hubo
        if isinstance(cont, str):
            s = cont.strip()
            if s.startswith('<task-notification>'):
                item('aviso', '📬 ' + (_etiqueta(s, 'summary') or 'Terminó una tarea'))
            elif s.startswith('<command-name>') or '<command-name>' in s[:200]:
                item('aviso', '⌨️ ' + (_etiqueta(s, 'command-name') + ' ' + _etiqueta(s, 'command-args')).strip())
            elif s.startswith('<cross-session-message'):
                item('mensaje', '📨 ' + re.sub(r'<[^>]+>', '', s).strip())
            elif s.startswith('<'):
                return []                                  # salidas de comandos, recordatorios del sistema...
            else:
                item('usuario', s)
        elif isinstance(cont, list):
            for b in cont:
                if not isinstance(b, dict):
                    continue
                if b.get('type') == 'text' and not str(b.get('text') or '').lstrip().startswith('<'):
                    item('usuario', b.get('text'))
                elif b.get('type') == 'image':
                    item('usuario', '🖼️ (imagen)')
    elif tipo == 'assistant' and isinstance(cont, list):
        for b in cont:
            if not isinstance(b, dict):
                continue
            if b.get('type') == 'text':
                item('claude', b.get('text'))
            elif b.get('type') == 'tool_use' and b.get('name') == 'AskUserQuestion':
                # 02-12: pregunta con opciones. Antes salía solo "● AskUserQuestion" (sin la pregunta ni opciones)
                pendientes[b.get('id')] = hora
                qs = preguntas_de(b.get('input'))
                preguntas[b.get('id')] = qs
                item('pregunta', texto_preguntas(qs) or '❓ Pregunta', PREGUNTA_MAX)
                if out and out[-1]['tipo'] == 'pregunta':
                    out[-1]['preguntas'] = qs
                    out[-1]['nombre'] = 'AskUserQuestion'
                    out[-1]['_tid'] = b.get('id')
            elif b.get('type') == 'tool_use':
                pendientes[b.get('id')] = hora
                item('herramienta', resumen_herramienta(b.get('name'), b.get('input')))
                if out and out[-1]['tipo'] == 'herramienta':
                    out[-1]['nombre'] = str(b.get('name') or '?')[:60]     # 30-11: "● Nombre" en la app
                    out[-1]['_tid'] = b.get('id')
    return out


def _segundos(hora_iso):
    try:
        import datetime as dt
        return dt.datetime.fromisoformat(str(hora_iso).replace('Z', '+00:00')).timestamp()
    except (ValueError, TypeError):
        return None


_NOTIF = re.compile(r'<tool-use-id>(toolu_[A-Za-z0-9_\-]+)</tool-use-id>.{0,600}?<status>([a-z_]+)</status>', re.S)
_FIN_AYUDANTE = {'completed': 'listo', 'failed': 'fallo', 'killed': 'detenido', 'stopped': 'detenido',
                 'cancelled': 'detenido', 'error': 'fallo'}


def _texto_resultado(b):
    c = b.get('content')
    if isinstance(c, list):
        return ' '.join(str(x.get('text') or '') for x in c if isinstance(x, dict))
    return str(c or '')


def _extra_de(d, extra):
    """30-11 (pestaña Estado): modelo, nombre de cada herramienta en curso y ayudantes (Agent/Task y comandos en
 segundo plano) con su estado. `extra` = {'modelo', 'nombres': {id: resumen}, 'ayudantes': {id: {...}}}."""
    if d.get('isSidechain'):
        return
    msg = d.get('message') or {}
    cont = msg.get('content')
    hora = str(d.get('timestamp') or '')
    if d.get('type') == 'assistant':
        if msg.get('model') and not str(msg.get('model')).startswith('<'):
            extra['modelo'] = str(msg.get('model'))[:60]
        for b in cont if isinstance(cont, list) else []:
            if not isinstance(b, dict) or b.get('type') != 'tool_use':
                continue
            nombre, e = b.get('name'), b.get('input') if isinstance(b.get('input'), dict) else {}
            extra['nombres'][b.get('id')] = resumen_herramienta(nombre, e)
            if nombre in ('Agent', 'Task') or (nombre == 'Bash' and e.get('run_in_background')):
                desc = e.get('description') or e.get('command') or e.get('prompt') or nombre
                extra['ayudantes'][b.get('id')] = {
                    'tipo': 'comando' if nombre == 'Bash' else 'ayudante', 'hora': hora, 'estado': 'trabajando',
                    'texto': _corto(tapar_claves(re.sub(r'\s+', ' ', str(desc))), 120)}
    elif d.get('type') == 'user' and isinstance(cont, list):
        for b in cont:
            if not isinstance(b, dict) or b.get('type') != 'tool_result':
                continue
            a = extra['ayudantes'].get(b.get('tool_use_id'))
            if a is None or a['estado'] != 'trabajando':
                continue
            txt = _texto_resultado(b)
            if b.get('is_error'):
                extra['ayudantes'].pop(b.get('tool_use_id'), None)      # no alcanzó a partir (p. ej. un hook)
            elif a['tipo'] == 'ayudante' and not re.search(r'(?i)async|launched|background', txt[:400]):
                a['estado'] = 'listo'                                     # ayudante normal: ya respondió
            elif a['tipo'] == 'comando' and not re.search(r'(?i)background', txt[:400]):
                a['estado'] = 'listo'


_INC, _INC_LOCK = {}, threading.Lock()   # 26-12: ruta -> lo ya leído, para parsear solo lo nuevo


def _parsear(ruta, tam):
    """(items, pendientes, extra). La primera vez lee hasta COLA_BYTES del final; después solo lo agregado."""
    with _INC_LOCK:
        return _parsear_nuevo(ruta, tam)


def _recortar(items):
    """26-12: si no caben, salen primero los avisos de herramientas viejos: la conversación se conserva."""
    sobran = len(items) - ITEMS_MAX
    if sobran > 0:
        fuera = [i for i, it in enumerate(items) if it['tipo'] == 'herramienta'][:sobran]
        for i in reversed(fuera):
            del items[i]
        del items[:-ITEMS_MAX]


def _parsear_nuevo(ruta, tam):
    ant = _INC.get(ruta)
    if ant and (ant[0] > tam or ant[1] != (COLA_BYTES, ITEMS_MAX)):
        ant = None                                          # archivo reescrito o topes cambiados
    with open(ruta, 'rb') as f:
        if ant:
            f.seek(ant[0])
        elif tam > COLA_BYTES:
            f.seek(tam - COLA_BYTES)
            f.readline()                                    # primera línea cortada
        inicio = f.tell()
        crudo = f.read()
    fin = crudo.rfind(b'\n') + 1                            # una línea a medio escribir queda para la próxima
    if ant:
        items, pendientes, estados, preguntas, extra = ant[2]
    else:
        items, pendientes, estados, preguntas = [], {}, {}, {}
        extra = {'modelo': '', 'nombres': {}, 'ayudantes': {}, 'preguntas_u': {}}
    for linea in crudo[:fin].decode('utf-8', 'replace').split('\n'):
        if '<task-notification>' in linea and '<status>' in linea:
            for m in _NOTIF.finditer(linea.replace('\\n', '\n')):
                a = extra['ayudantes'].get(m.group(1))
                if a is not None and m.group(2) in _FIN_AYUDANTE:
                    a['estado'] = _FIN_AYUDANTE[m.group(2)]
        if '"user"' not in linea and '"assistant"' not in linea:
            continue                                        # api-request, snapshots, etc.: ni se leen
        try:
            d = json.loads(linea)
        except ValueError:
            continue
        if isinstance(d, dict):
            items.extend(_items_de(d, pendientes, estados, preguntas))
            try:
                _extra_de(d, extra)
            except Exception:
                pass
    _recortar(items)
    _INC.pop(ruta, None)
    while len(_INC) >= 20:
        _INC.pop(next(iter(_INC)))
    _INC[ruta] = (inicio + fin, (COLA_BYTES, ITEMS_MAX), (items, pendientes, estados, preguntas, extra))
    salida = []
    for it in items:                                    # 30-11: ok/error de cada herramienta (verde/rojo en la app)
        it = dict(it)
        tid = it.pop('_tid', None)
        if it['tipo'] == 'pregunta' and tid:
            extra['preguntas_u'][tid] = it['u']             # 02-12: para saber si sigue sin contestar
        if tid in estados:
            it['estado'] = estados[tid]
        salida.append(it)
    return salida, dict(pendientes), dict(extra, ayudantes=dict(extra['ayudantes']), nombres=dict(extra['nombres']))


def _cargar(sid, proyectos_dir=None):
    """(clave, items, pendientes, extra, stat) del .jsonl de la sesión, con caché por tamaño y fecha."""
    ruta = ruta_jsonl(sid, proyectos_dir)
    if not ruta:
        return None
    st = os.stat(ruta)
    clave = (ruta, st.st_size, st.st_mtime)
    with _CACHE_LOCK:
        c = _CACHE.get(sid)
    if not c or c[0] != clave:
        items, pend, extra = _parsear(ruta, st.st_size)
        c = (clave, items, pend, extra, st)
        with _CACHE_LOCK:
            if len(_CACHE) > 20:
                _CACHE.clear()
            _CACHE[sid] = c
    return c


def leer(sid, desde=None, proyectos_dir=None, ahora=None):
    """{'items': [...], 'completo': bool, 'ultimo': u, 'pendiente_s': segundos de la herramienta sin respuesta más
 vieja (o None)}. Con `desde` (u del último que tiene la app) solo lo nuevo, si se encuentra."""
    c = _cargar(sid, proyectos_dir)
    if c is None:
        return None
    _, items, pend, _extra, st = c
    ahora = time.time() if ahora is None else ahora
    pendiente_s = None
    for h in pend.values():
        s = _segundos(h)
        if s is not None:
            pendiente_s = max(pendiente_s or 0, round(ahora - s, 1))
    r = {'items': items, 'completo': True, 'ultimo': items[-1]['u'] if items else '', 'pendiente_s': pendiente_s,
         'actualizado': st.st_mtime}
    # 30-11 (VERSION 17): estado de las herramientas ya mostradas (la app pinta "●" verde/rojo aunque el resultado
    # llegue después de haberla recibido)
    r['estados'] = {it['u']: it['estado'] for it in items[-80:] if it.get('estado')}
    # 02-12: la pregunta con opciones (AskUserQuestion) que sigue esperando respuesta ('' si no hay)
    abiertas = [u for tid, u in (_extra.get('preguntas_u') or {}).items() if tid in pend]
    r['pregunta_abierta'] = abiertas[-1] if abiertas else ''
    if desde:
        for i, it in enumerate(items):
            if it['u'] == desde:
                r['items'] = items[i + 1:]
                r['completo'] = False
                break
    return r


# ------------------------------------------------------------------------------------------- puente (pantalla)
_PREGUNTA_1 = re.compile(r'^\s*(?:[❯>›]\s*)?1[.)]\s+\S')
_PREGUNTA_2 = re.compile(r'^\s*(?:[❯>›]\s*)?2[.)]\s+\S')
_PREGUNTA_PISTA = re.compile(r'(?i)do you want|esc to cancel|enter to (?:select|confirm)|¿quieres|would you like|'
                             r'proceed\?|allow|permit')


def esperando_respuesta(lineas):
    """¿La pantalla muestra una pregunta con opciones (permiso de Claude Code, AskUserQuestion)?"""
    ls = [str(x) for x in (lineas or [])][-30:]
    return any(_PREGUNTA_1.match(x) for x in ls) and any(_PREGUNTA_2.match(x) for x in ls) and \
        any(_PREGUNTA_PISTA.search(x) for x in ls)


def _correr_puente(args, correr=None, tope=20):
    correr = correr or subprocess.run
    import sin_ventana
    try:
        r = correr([PY_VENV if os.path.exists(PY_VENV) else sys.executable, PUENTE] + [str(a) for a in args],
                   capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=tope,
                   cwd=BASE, **sin_ventana.kw())
        return json.loads((r.stdout or '').strip().splitlines()[-1])
    except Exception as e:
        return {'ok': False, 'error': 'no pude usar el puente (%s)' % type(e).__name__}


# --- 30-11 (_antes_consolas_abrir_20261130): emojis en la pestaña Pantalla. La consola de Windows guarda UNA letra
# UTF-16 por celda: los emojis de fuera del plano básico (🔧 📬 🟢 📁 🧠, los de 2 mitades) quedan como U+FFFD en el
# buffer (medido con ReadConsoleOutputCharacterW y ReadConsoleOutputW, en Windows Terminal y en la consola clásica:
# celda guía y celda de relleno, ambas FFFD; 👩‍💻 = FFFD + ZWJ + FFFD). Los del plano básico (✅ ⏳ ➕) sí llegan. El
# emoji original NO se puede leer de la consola, así que se REPONE por contexto: el texto que lo sigue (o precede) se
# busca en la charla de esa sesión (.jsonl, donde está entero) y en lo que escribe la barra (statusline.js). Si no
# se encuentra, queda '◇' (antes se cambiaba por un espacio y "desaparecía").
HUECO = '\ufffd'
EMOJI_PERDIDO = '◇'
_RUN_HUECO = re.compile('\ufffd(?:[\u200d\ufe0f]*\ufffd)*[\u200d\ufe0f]*')
_SEPARA = r'[\s*_`~>#\-]*'
_BARRA_SEP = '    │    '
_BARRA = [(re.compile(r'^\s*Memoria\b'), '🧠'), (re.compile(r'^\s*\d+ trabajando'), '👥'),
          (re.compile(r'^\s*(?:Semana|Uso del plan)\b'), '📊'), (re.compile(r'^\s*\d{1,2}:\d{2}\b'), '🕐'),
          (re.compile(r'^\s*(?:Opus|Sonnet|Haiku|Fable|Claude|claude-)', re.I), '🤖')]
_BARRA_CLAUDE = [(re.compile(r'^\s*Claude apag'), '💤'), (re.compile(r'^\s*Claude\b'), '💙')]


def _patron_hueco(run):
    """Regex del emoji que tapó un tramo de huecos: cada FFFD = una letra de fuera del plano básico (+ FE0F)."""
    out = ''
    for ch in run:
        out += '[\U00010000-\U0010FFFF]\ufe0f?' if ch == HUECO else ('\u200d' if ch == '\u200d' else '\ufe0f?')
    return '(' + out + ')'


def _palabras(lista):
    return r'[\s*_`~]+'.join(re.escape(p) for p in lista)


def _contexto(linea, ini, fin, n=24):
    """(texto después, palabras después, palabras antes) del hueco, sin otros huecos, ~24 letras. Una palabra
 cortada por el borde (o por el "…" de la barra) no cuenta."""
    trozo = linea[fin:fin + n]
    despues = trozo.split(HUECO)[0]
    pd = despues.split()
    if pd and (despues.rstrip().endswith('\u2026') or (despues == trozo and len(linea) > fin + n and
                                                     not linea[fin + n].isspace())):
        pd = pd[:-1]
    trozo = linea[max(0, ini - n):ini]
    antes = trozo.split(HUECO)[-1]
    pa = antes.split()
    if pa and antes == trozo and ini > n and not linea[ini - n - 1].isspace():
        pa = pa[1:]
    return despues.strip(), pd[:3], pa[-3:]


def reponer_emojis(lineas, textos=()):
    """30-11: cambia los U+FFFD de la pantalla por el emoji que corresponde (ver arriba). `textos` = lo que se sabe
 que hay en esa consola (charla), el más nuevo primero."""
    corpus = '\n'.join(str(t) for t in textos if t)
    out = []
    for linea in lineas:
        linea = str(linea)
        if HUECO not in linea:
            out.append(linea)
            continue
        es_barra = _BARRA_SEP in linea
        primero = len(linea) - len(linea.lstrip())
        partes, pos = [], 0
        for m in _RUN_HUECO.finditer(linea):
            run = m.group(0)
            despues, pd, pa = _contexto(linea, m.start(), m.end())
            emoji = None
            if es_barra:
                emoji = next((e for p, e in _BARRA if p.match(despues)), None)
                if emoji is None and m.start() == primero:
                    emoji = '📁'                                    # la carpeta: primera cosa de la barra
                if emoji is None:
                    emoji = next((e for p, e in _BARRA_CLAUDE if p.match(despues)), None)
            if emoji is None and corpus:
                # se prueba con las 3 palabras que siguen, luego 2, luego 1; después con las de antes
                pat = _patron_hueco(run)
                pruebas = [(pat + _SEPARA + _palabras(pd[:k]), pd[:k]) for k in range(len(pd), 0, -1)] + \
                          [(_palabras(pa[-k:]) + _SEPARA + pat, pa[-k:]) for k in range(len(pa), 0, -1)]
                for patron, palabras in pruebas:
                    if len(re.sub(r'\W', '', ''.join(palabras))) < 3:
                        continue                                  # muy poco para saber cuál era
                    hallado = re.search(patron, corpus)
                    if hallado:
                        emoji = hallado.group(1)
                        break
            if emoji is None:
                emoji = EMOJI_PERDIDO * max(1, run.count(HUECO) - run.count('\u200d'))
            # el espacio que sigue al emoji se deja tal cual (la celda de relleno ya no viene: el puente la junta)
            partes.append(linea[pos:m.start()] + emoji)
            pos = m.end()
        out.append(''.join(partes) + linea[pos:])
    return out


def _textos_de(sid, proyectos_dir=None):
    """Textos de la charla de esa sesión (más nuevos primero) para reponer emojis. [] si no hay."""
    try:
        c = _cargar(sid, proyectos_dir)
    except OSError:
        return []
    if c is None:
        return []
    return [it.get('texto') for it in reversed(c[1])]


COLOR_NORMAL = (7, 0)                   # blanco sobre negro (lo que usa la consola si no se pinta nada)


def _color_valido(t):
    try:
        n, fg, bg = int(t[0]), int(t[1]), int(t[2])
    except (TypeError, ValueError, IndexError):
        return None
    return (n, fg, bg) if n > 0 and 0 <= fg < 16 and 0 <= bg < 16 else None


def tramos_de(original, final, colores):
    """30-11 (colores en Pantalla): reparte los colores de la línea ORIGINAL (tramos [largo, fg, bg] del puente)
 sobre la línea FINAL (con emojis repuestos y claves tapadas). Lo igual conserva su color; lo cambiado toma el
 color de la letra que reemplaza. -> [[texto, fg, bg], ...] (vacío si la línea está vacía)."""
    import difflib
    por_letra = []
    for t in colores or []:
        v = _color_valido(t)
        if v:
            por_letra += [(v[1], v[2])] * v[0]
    por_letra = (por_letra + [COLOR_NORMAL] * len(original))[:len(original)]
    nuevos = []
    if original == final:
        nuevos = por_letra
    else:
        sm = difflib.SequenceMatcher(None, original, final, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == 'equal':
                nuevos += por_letra[i1:i2]
            elif op in ('replace', 'insert'):
                c = por_letra[i1] if i1 < len(por_letra) else (por_letra[-1] if por_letra else COLOR_NORMAL)
                nuevos += [c] * (j2 - j1)
    out = []
    for ch, c in zip(final, nuevos):
        if out and (out[-1][1], out[-1][2]) == c:
            out[-1][0] += ch
        else:
            out.append([ch, c[0], c[1]])
    return out


def pantalla(sesion, correr=None, textos=None):
    """Lo que se ve en esa consola (texto), con los emojis repuestos (30-11) y las claves tapadas. 30-11 (VERSION 17):
 además `tramos` = por línea [[texto, fg, bg], ...] con los colores de la consola (índices ANSI 0-15; la app los
 pinta con la paleta Campbell de Windows Terminal). `lineas` sigue igual para la app vieja."""
    r = _correr_puente(['leer', sesion['pid']], correr)
    if not r.get('ok'):
        return {'ok': False, 'error': r.get('error') or 'No pude leer la pantalla de esa consola.'}
    originales = [str(x) for x in (r.get('lineas') or [])][:120]
    crudas = originales
    if any(HUECO in x for x in crudas):
        crudas = reponer_emojis(crudas, _textos_de(sesion.get('id')) if textos is None else textos)
    lineas = [tapar_claves(x) for x in crudas]
    while lineas and not lineas[-1].strip():
        lineas.pop()
    d = {'ok': True, 'lineas': lineas, 'cursor': r.get('cursor'), 'ancho': r.get('ancho'),
         'pregunta': esperando_respuesta(lineas), 'hora': time.strftime('%H:%M:%S')}
    colores = r.get('colores')
    if isinstance(colores, list) and colores:
        try:
            d['tramos'] = [tramos_de(originales[i], lin, colores[i] if i < len(colores) else None)
                           for i, lin in enumerate(lineas)]
        except Exception:
            pass                                     # sin colores: la app pinta `lineas` como antes
    return d


def foto(sesion, transmitiendo=False, correr=None, leer_bytes=None):
    """PNG de la ventana de esa consola (solo esa ventana). (ok, bytes|error)."""
    if transmitiendo:
        return False, 'Estás transmitiendo: no saco fotos de la pantalla.'
    os.makedirs(TMP, exist_ok=True)
    destino = os.path.join(TMP, 'foto_%s.png' % sesion['id'][:8])
    r = _correr_puente(['foto', sesion['pid'], destino], correr)
    if not r.get('ok'):
        e = r.get('error') or 'no pude sacar la foto'
        return False, e[:1].upper() + e[1:] + '. Usa "Pantalla" (texto), que siempre funciona.'
    try:
        if leer_bytes:
            return True, leer_bytes(destino)
        with open(destino, 'rb') as f:
            return True, f.read()
    except OSError:
        return False, 'No pude leer la foto.'


# ------------------------------------------------------------------------------------------- estado (30-11)
_ESTADOS_ETAPA = ('lista', 'en_curso', 'pendiente')


def _leer_json(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def lista_avance(sid, avance_dir=None):
    """La "lista de avance" de la terminal de esa sesión (~\\.claude\\avance\\<sid>.json), limpia, o None."""
    if not UUID.match(str(sid or '')):
        return None
    ruta = os.path.join(avance_dir or AVANCE_DIR, sid + '.json')
    d = _leer_json(ruta)
    if not isinstance(d, dict):
        return None
    tareas = []
    for t in (d.get('tareas') if isinstance(d.get('tareas'), list) else [])[:10]:
        if not isinstance(t, dict):
            continue
        etapas = []
        for e in (t.get('etapas') if isinstance(t.get('etapas'), list) else [])[:30]:
            if isinstance(e, dict):
                est = str(e.get('estado') or 'pendiente')
                etapas.append({'titulo': _corto(tapar_claves(e.get('titulo')), 200),
                               'estado': est if est in _ESTADOS_ETAPA else 'pendiente'})
        tareas.append({'proyecto': _corto(tapar_claves(t.get('proyecto')), 80),
                       'fase': _corto(tapar_claves(t.get('fase')), 200), 'etapas': etapas})
    try:
        avance = max(0, min(100, int(round(float(d.get('avance'))))))
    except (TypeError, ValueError):
        todas = [e for t in tareas for e in t['etapas']]
        avance = round(100 * sum(e['estado'] == 'lista' for e in todas) / len(todas)) if todas else 0
    try:
        mod = os.path.getmtime(ruta)
    except OSError:
        mod = 0
    return {'avance': avance, 'tareas': tareas, 'actualizado': round(mod, 1)}


def uso_plan(ruta=None):
    """Uso del plan de Claude (lo guarda la barra en uso_plan.json): % de 5 horas y de 7 días, o None."""
    d = _leer_json(ruta or USO_PLAN)
    if not isinstance(d, dict):
        return None
    out = {'guardado': d.get('guardado') if isinstance(d.get('guardado'), (int, float)) else None}
    for k, n in (('five_hour', 'cinco_horas'), ('seven_day', 'siete_dias')):
        v = d.get(k) if isinstance(d.get(k), dict) else {}
        pct = v.get('used_percentage')
        out[n] = {'pct': round(float(pct), 1) if isinstance(pct, (int, float)) else None,
                  'reinicia': v.get('resets_at') if isinstance(v.get('resets_at'), (int, float)) else None}
    return out


def estado(sesion, proyectos_dir=None, avance_dir=None, uso_ruta=None, ahora=None, ver_pantalla=None):
    """Todo lo de la pestaña "📋 Estado" de una consola: la sesión, si espera una respuesta, lo que hace ahora
 (herramientas en curso), sus ayudantes, la lista de avance, el modelo y el uso del plan. Solo lectura."""
    ahora = time.time() if ahora is None else ahora
    sid = sesion['id']
    r = {'consola': {k: sesion.get(k) for k in ('id', 'nombre', 'proyecto', 'carpeta', 'estado', 'actualizado',
                                                 'inicio')},
         'en_curso': [], 'ayudantes': [], 'lanzados': 0, 'terminados': 0, 'trabajando': 0, 'modelo': '',
         'pendiente_s': None, 'pregunta': False, 'charla_actualizada': None, 'hora': time.strftime('%H:%M:%S')}
    r['consola']['carpeta'] = tapar_claves(r['consola'].get('carpeta') or '')
    c = _cargar(sid, proyectos_dir)
    if c is not None:
        _, _items, pend, extra, st = c
        r['charla_actualizada'] = round(st.st_mtime, 1)
        r['modelo'] = extra.get('modelo') or ''
        curso = []
        for tid, h in pend.items():
            s = _segundos(h)
            curso.append({'texto': extra['nombres'].get(tid) or '🔧 (herramienta)',
                          'hace_s': round(ahora - s, 1) if s is not None else None})
        curso.sort(key=lambda x: -(x['hace_s'] or 0))
        r['en_curso'] = curso[:6]
        r['pendiente_s'] = curso[0]['hace_s'] if curso else None
        lista = list(extra['ayudantes'].values())
        r['lanzados'] = len(lista)
        r['trabajando'] = sum(a['estado'] == 'trabajando' for a in lista)
        r['terminados'] = r['lanzados'] - r['trabajando']
        for a in lista[-AYUDANTES_MAX:]:
            s = _segundos(a['hora'])
            r['ayudantes'].append({'tipo': a['tipo'], 'texto': a['texto'], 'estado': a['estado'],
                                   'hace_s': round(ahora - s, 1) if s is not None else None})
    # una herramienta sin respuesta hace más de 3 s puede ser una pregunta de permiso: se mira la pantalla
    if r['pendiente_s'] is not None and r['pendiente_s'] > 3:
        try:
            p = (ver_pantalla or pantalla)(sesion)
            r['pregunta'] = bool(p.get('ok') and p.get('pregunta'))
        except Exception:
            r['pregunta'] = False
    r['avance'] = lista_avance(sid, avance_dir)
    r['plan'] = uso_plan(uso_ruta)
    return r


# ------------------------------------------------------------------------------------------- escribir
_ENVIO_LOCK = threading.Lock()
_ENVIOS = []


def registrar(modo, resultado, sesion, ip, disp, texto, motivo=''):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            os.replace(LOG, LOG + '.1')
        s = sesion or {}
        consola = '%s/%s/%s' % (s.get('proyecto') or '-', s.get('nombre') or '-', str(s.get('id') or '-')[:8])
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s | %-7s | %-9s | %-40s | ip %-15s | %-14s | %s%s\n' % (
                time.strftime('%Y-%m-%d %H:%M:%S'), modo, resultado, consola[:40], str(ip or '-'),
                str(disp or '-')[:14], re.sub(r'\s+', ' ', tapar_claves(texto))[:TEXTO_MAX],
                (' | ' + motivo) if motivo else ''))
    except OSError:
        pass


def _en_casa(ip):
    """False si el pedido llegó por Tailscale (100.64.0.0/10): fuera de la casa."""
    try:
        import ipaddress
        return ipaddress.ip_address(str(ip)) not in ipaddress.ip_network('100.64.0.0/10')
    except ValueError:
        return False


def _juego_abierto():
    try:
        import psutil
        import horas
        for p in psutil.process_iter(['name']):
            nombre = os.path.splitext((p.info['name'] or '').lower())[0]
            if horas.es_juego_exe(nombre):
                return nombre
    except Exception:
        return None
    return None


def _transmitiendo():
    try:
        import transmision
        return bool(transmision.activo_guardado())
    except Exception:
        return False


def _cupo(ahora):
    with _ENVIO_LOCK:
        while _ENVIOS and ahora - _ENVIOS[0] > 60:
            _ENVIOS.pop(0)
        if len(_ENVIOS) >= ENVIOS_POR_MIN:
            return False
        _ENVIOS.append(ahora)
        return True


def permiso_teclado(cfg, ip, juego=None, transmitiendo=None, pase=False):
    """'' si se pueden escribir teclas ahora; si no, el motivo (para mostrar en la app).
 pase=True (14-12: clave del celular) solo salta la regla "hay un juego abierto"; NUNCA la de transmitir."""
    c = dict(DEFECTOS, **(cfg or {}))
    if not c.get('consolas_teclado'):
        return 'Lo de escribir con el teclado está apagado (consolas_teclado).'
    if c.get('consolas_teclado_solo_casa') and not _en_casa(ip):
        return 'Fuera de la casa no escribo en las consolas (consolas_teclado_solo_casa).'
    j = None if pase else (juego or _juego_abierto)()
    if j:
        return 'Hay un juego abierto (%s): no escribo en las consolas.' % j
    if (transmitiendo or _transmitiendo)():
        return 'Estás transmitiendo: no escribo en las consolas.'
    return ''


def escribir(sid, texto, modo, cfg, ip=None, disp=None, correr=None, enviar_msg=None, juego=None,
             transmitiendo=None, sesiones=None, ahora=None, pase=False):
    """(código, {ok, dijo}). modo 'teclado' (texto + Enter) o 'mensaje' (SendMessage firmado)."""
    c = dict(DEFECTOS, **(cfg or {}))
    texto = str(texto or '').replace('\r\n', '\n').replace('\r', '\n').strip()
    sesion = buscar(sid, sesiones)
    if not c.get('consolas_celular'):
        return 403, {'error': 'Lo de las consolas en el celular está apagado.'}
    if sesion is None:
        registrar(modo, 'sin_sesion', {'id': sid}, ip, disp, texto)
        return 404, {'error': 'Esa consola ya no está abierta.'}
    if not texto:
        return 400, {'error': 'Escribe algo primero.'}
    if len(texto) > TEXTO_MAX:
        return 400, {'error': 'Es muy largo (máximo %d letras).' % TEXTO_MAX}
    if not _cupo(time.time() if ahora is None else ahora):
        registrar(modo, 'tope', sesion, ip, disp, texto)
        return 429, {'error': 'Muchos envíos seguidos: espera un minuto.'}
    if modo == 'teclado':
        motivo = permiso_teclado(c, ip, juego, transmitiendo, pase)
        if motivo:
            registrar(modo, 'negado', sesion, ip, disp, texto, motivo)
            return 403, {'error': motivo}
        os.makedirs(TMP, exist_ok=True)
        archivo = os.path.join(TMP, 'teclas_%d.json' % int(time.time() * 1000))
        import archivo_seguro
        # 1.40: si trae saltos de línea, se pega ENTERO entre los marcadores de pegado entre corchetes
        # (bracketed paste) y recién después va UN solo Enter: las líneas quedan en el mismo mensaje.
        teclas = [['pegar', texto] if '\n' in texto else ['texto', texto], ['enter']]
        archivo_seguro.escribir_json(archivo, {'teclas': teclas, 'pausa_enter_ms': 400})
        try:
            r = _correr_puente(['teclas', sesion['pid'], archivo], correr)
        finally:
            try:
                os.remove(archivo)
            except OSError:
                pass
        ok = bool(r.get('ok'))
        registrar(modo, 'enviado' if ok else 'fallo', sesion, ip, disp, texto, '' if ok else str(r.get('error')))
        if not ok:
            return 500, {'error': 'No pude escribir en esa consola (%s).' % (r.get('error') or '?')}
        return 200, {'ok': True, 'dijo': 'Escrito en la consola.'}
    if modo == 'mensaje':
        if not c.get('consolas_mensaje'):
            return 403, {'error': 'Lo de mandar mensajes a las consolas está apagado (consolas_mensaje).'}
        if not sesion.get('nombre'):
            return 400, {'error': 'Esa consola no tiene nombre: usa el teclado.'}
        if enviar_msg is None:
            import consola_claude

            def enviar_msg(nombre, t):
                return consola_claude.enviar(nombre, t, exe=c.get('claude_exe') or 'claude',
                                           modo=str(c.get('consola_claude_modo') or 'auto'), prefijo=PREFIJO_MENSAJE)
        try:
            ok, detalle = enviar_msg(sesion['nombre'], texto)
        except Exception as e:
            ok, detalle = False, type(e).__name__
        registrar(modo, 'enviado' if ok else 'fallo', sesion, ip, disp, texto, '' if ok else str(detalle)[:200])
        if not ok:
            return 500, {'error': 'No pude mandarle el mensaje a esa consola.'}
        return 200, {'ok': True, 'dijo': 'Mensaje mandado a la consola.'}
    return 400, {'error': 'Modo desconocido.'}


def tecla(sid, nombre, cfg, ip=None, disp=None, correr=None, juego=None, transmitiendo=None, sesiones=None,
          ahora=None, pase=False):
    """Una tecla suelta (1, 2, 3, Esc, Enter, flechas, Tab) para contestar preguntas. (código, {ok, dijo})."""
    c = dict(DEFECTOS, **(cfg or {}))
    nombre = str(nombre or '').lower()
    if not c.get('consolas_celular'):
        return 403, {'error': 'Lo de las consolas en el celular está apagado.'}
    if nombre not in TECLAS:
        return 400, {'error': 'Tecla no permitida.'}
    sesion = buscar(sid, sesiones)
    if sesion is None:
        return 404, {'error': 'Esa consola ya no está abierta.'}
    if not _cupo(time.time() if ahora is None else ahora):
        registrar('tecla', 'tope', sesion, ip, disp, nombre)
        return 429, {'error': 'Muchos envíos seguidos: espera un minuto.'}
    motivo = permiso_teclado(c, ip, juego, transmitiendo, pase)
    if motivo:
        registrar('tecla', 'negado', sesion, ip, disp, nombre, motivo)
        return 403, {'error': motivo}
    os.makedirs(TMP, exist_ok=True)
    archivo = os.path.join(TMP, 'tecla_%d.json' % int(time.time() * 1000))
    import archivo_seguro
    archivo_seguro.escribir_json(archivo, {'teclas': [[nombre]], 'pausa_enter_ms': 0})
    try:
        r = _correr_puente(['teclas', sesion['pid'], archivo], correr)
    finally:
        try:
            os.remove(archivo)
        except OSError:
            pass
    ok = bool(r.get('ok'))
    registrar('tecla', 'enviado' if ok else 'fallo', sesion, ip, disp, nombre, '' if ok else str(r.get('error')))
    if not ok:
        return 500, {'error': 'No pude apretar esa tecla (%s).' % (r.get('error') or '?')}
    return 200, {'ok': True, 'dijo': 'Tecla %s.' % ('Esc' if nombre == 'esc' else nombre)}


# ------------------------------------------------------------------------------------------- abrir consolas (30-11)
# "➕ Abrir consola" en la lista de la app (_antes_consolas_abrir_20261130): la MISMA lista de "abre Claude Code de la
# pega" (pc.proyectos_pega: carpetas de la carpeta de proyectos leídas al momento, sin claude_pega_excluir ni las de Claudia) + Claude
# (Claudia) primero. Se abre con la MISMA función que por voz (pc.abrir_claude_code: Windows Terminal, cmd /k claude,
# título "Claude Code (X)"). Desde el celular solo llegan NOMBRES de esa lista (nunca rutas). Se niega con un juego
# abierto y en modo transmisión (esa función no elige pantalla: la ventana podría salir en la principal). Tope 3 por
# minuto. Queda en informes\consolas_celular.log (modo "abrir").
CARPETA_PROYECTOS = os.path.dirname(BASE)                  # la carpeta de proyectos
CLAUDIA = 'Claudia'                                          # clave de la consola de Claude (Claudia)
ABRIR_POR_MIN = 3
_ABRIR_LOCK = threading.Lock()
_ABIERTAS = []


def proyectos_abrir(pega=None):
    """[{'clave', 'nombre'}]: Claude (Claudia) + los proyectos de "abre Claude Code de el trabajo"."""
    if pega is None:
        import pc
        pega = pc.proyectos_pega()
    out = [{'clave': CLAUDIA, 'nombre': apodo(BASE)}]
    for nom in pega or []:
        nom = str(nom)
        if nom and nom != CLAUDIA and 'claudia' not in nom.lower():
            out.append({'clave': nom, 'nombre': apodo(os.path.join(CARPETA_PROYECTOS, nom))})
    return out


def permiso_abrir(cfg, juego=None, transmitiendo=None, pase=False):
    """'' si se puede abrir una consola ahora; si no, el motivo.
 pase=True (14-12: clave del celular) solo salta la regla "hay un juego abierto"; NUNCA la de transmitir."""
    c = dict(DEFECTOS, **(cfg or {}))
    if not c.get('consolas_abrir', True):
        return 'Lo de abrir consolas desde el celular está apagado (consolas_abrir).'
    j = None if (c.get('consolas_abrir_con_juego') or pase) else (juego or _juego_abierto)()
    if j:
        return 'Hay un juego abierto (%s): no abro consolas.' % j
    if (transmitiendo or _transmitiendo)():
        return 'Estás transmitiendo: la consola saldría en la pantalla principal, así que no la abro.'
    return ''


def _cupo_abrir(ahora):
    with _ABRIR_LOCK:
        while _ABIERTAS and ahora - _ABIERTAS[0] > 60:
            _ABIERTAS.pop(0)
        if len(_ABIERTAS) >= ABRIR_POR_MIN:
            return False
        _ABIERTAS.append(ahora)
        return True


def _lanzar_real(clave):
    import pc
    return pc.abrir_claude_code(None if clave == CLAUDIA else 'proyecto:' + clave)


def abrir(proyecto, cfg, ip=None, disp=None, lanzar=None, juego=None, transmitiendo=None, pega=None, ahora=None,
          pase=False):
    """Abre una consola de Claude Code nueva en un proyecto de la lista. (código, {ok, dijo})."""
    c = dict(DEFECTOS, **(cfg or {}))
    clave = str(proyecto or '').strip()[:120]
    if not c.get('consolas_celular'):
        return 403, {'error': 'Lo de las consolas en el celular está apagado.'}
    lista = proyectos_abrir(pega)
    elegido = next((p for p in lista if p['clave'] == clave), None)
    if elegido is None:
        registrar('abrir', 'negado', {'proyecto': '-'}, ip, disp, clave, 'no está en la lista')
        return 400, {'error': 'Ese proyecto no está en la lista.'}
    s = {'proyecto': elegido['nombre'], 'nombre': '', 'id': ''}
    motivo = permiso_abrir(c, juego, transmitiendo, pase)
    if motivo:
        registrar('abrir', 'negado', s, ip, disp, clave, motivo)
        return 403, {'error': motivo}
    if not _cupo_abrir(time.time() if ahora is None else ahora):
        registrar('abrir', 'tope', s, ip, disp, clave)
        return 429, {'error': 'Ya abrí varias consolas seguidas: espera un minuto.'}
    try:
        dijo = str((lanzar or _lanzar_real)(clave) or '')
    except Exception as e:
        dijo = 'error: %s' % type(e).__name__
    ok = dijo.startswith('Abriendo')
    registrar('abrir', 'abierta' if ok else 'fallo', s, ip, disp, clave, '' if ok else dijo[:200])
    if not ok:
        return 500, {'error': 'No pude abrir la consola (%s).' % (dijo or '?')}
    return 200, {'ok': True, 'dijo': 'Abriendo Claude Code en %s. Aparecerá en la lista en unos segundos.' % elegido['nombre']}
