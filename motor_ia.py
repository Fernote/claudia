"""Cerebro de Claude (08-12): OpenCode como motor PRINCIPAL de la charla y del intérprete; Claude queda para el trabajo.

08-12 noche (decisión del usuario, respaldos _antes_motor_opencode_20261208): config `motor_claude`:
 - "opencode" (por defecto): la charla de Claude (modo conversar y charla aparte) y el intérprete van por
 `opencode run --format json` (modelo `opencode_modelo`, por defecto opencode/deepseek-v4.1-flash-free, gratis y
 sin cuenta) con un agente "claude" SIN herramientas (todo denegado) y SIN AGENTS.md/opencode.json del proyecto ni
 los CLAUDE.md (servidor privado --standalone + OPENCODE_DISABLE_PROJECT_CONFIG + OPENCODE_DISABLE_CLAUDE_CODE;
 la config propia se escribe en tmp\\opencode_claude\\). Si OpenCode falla (sin internet, cupo gratis agotado,
 modelo retirado), conversa el modelo local (llama.cpp) y Claude avisa una vez "Estoy usando mi cerebro de
 respaldo". Claude NO es respaldo de Claude. El modo consulta/total y lo de el trabajo siguen con Claude.
 - "claude": exactamente como antes (todo por claude -p, sin respaldo).

Lo de abajo (respaldo si Claude falla) se usa ahora solo con "opencode", para lo que sigue en Claude (modo
consulta/total, Chat, mensaje...): si Claude no responde, Claude dice en simple que sin Claude no puede.

Texto original (08-12 tarde): Claude sigue usando `claude -p` (Haiku) mientras funcione. Si Claude falla (sin cupo, límite alcanzado, cuenta cerrada,
sesión vencida o el mismo error 2 veces seguidas), la CHARLA (modo conversar o pedido aparte 'charla', ambos sin
herramientas) pasa sola a un cerebro de respaldo y Claude avisa una vez: "Estoy usando mi cerebro de respaldo". Cada
`motor_respaldo_reintentar_min` minutos se vuelve a probar Claude; si responde, todo vuelve a Claude.

El modo consulta/total (herramientas que manejan el PC) NUNCA usa el respaldo: el guardia solo protege a claude -p.
El respaldo tampoco ejecuta [ACCION: ...] (Claudia las descarta): solo conversa.

Proveedores (config `motor_respaldo_orden`, por defecto ["groq", "local"]):
 - "groq": API compatible con OpenAI (modelo `motor_groq_modelo`, por defecto openai/gpt-oss-20b), respuesta por
 partes (stream) para que Claude hable mientras piensa. Llave en claves\\groq_llave.txt, leída SOLO con secretos.py
 (Claudia la cifra con DPAPI al arrancar). Sin llave, se salta. Sin paquetes nuevos: urllib de Python.
 - "local": llama.cpp ya instalado (charla_local.Cerebro, Qwen GGUF de herramientas\\llm_local\\modelos), SOLO en el
 procesador (-ngl 0, prioridad baja): no toca la tarjeta de video (Whisper + RVC). Se carga solo cuando se
 necesita y se apaga solo tras 20 min sin uso. Prompt corto del personaje (el modelo chico se enreda con el largo).

Config: `motor_respaldo` "auto" (por defecto) | "no" (apagado: todo exactamente como antes);
`motor_respaldo_orden`; `motor_respaldo_reintentar_min` (5). Opcionales: `motor_groq_modelo`, `motor_local_modelo`,
`motor_local_hilos` (4), `motor_respaldo_limite_s` (25).
Prueba: pruebas\\prueba_motor_ia.py (simula la falla, sin red ni tokens).
"""
import json
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
LLAVE_GROQ = os.path.join(BASE, 'claves', 'groq_llave.txt')
GROQ_URL = 'https://api.groq.com/openai/v1/chat/completions'
GROQ_MODELO = 'openai/gpt-oss-20b'
AVISO = 'Estoy usando mi cerebro de respaldo.'
OPENCODE_MODELO = 'opencode/deepseek-v4.1-flash-free'
CARPETA_OC = os.path.join(BASE, 'tmp', 'opencode_claude')
TRABAJO = os.path.join(BASE, 'trabajo')
SIN_PC = 'Sin Claude no puedo manejar el PC por ahora. Si quieres, conversamos igual.'
SIN_NADA = 'Ahora no puedo pensar bien: ni mi cerebro de siempre ni el de respaldo me responden. Probemos en un rato.'
NOTA_RESPALDO = ('En esta charla no tienes herramientas, internet ni acciones de '
                 'Claudia. Si te piden algo del PC, de internet o datos de hoy, di en una frase corta que eso ahora no '
                 'puedes hacerlo. Nunca digas que hiciste algo. No uses la marca [ACCION: ...]: aquí no hace nada.')

_cfg = {}
_configurado = [False]
_log = None
_lock = threading.RLock()
_estado = {'caido': False, 'desde': 0.0, 'ultimo_intento': 0.0, 'fallas_seguidas': 0, 'aviso_dado': False,
           'motivo': '', 'proveedor': ''}
_vetados = {}            # proveedor -> hasta cuándo no se usa (429 = cupo del día, 401 = llave mala)
_historial = []          # [(hora, usuario, respuesta)] de la charla con el respaldo (solo para el respaldo)
_sesion_oc = {'id': None, 't': 0.0, 'turnos': 0}     # conversación de OpenCode (modo conversar)

# Fallas "duras": Claude no va a responder por un rato (cupo, cuenta, sesión). Texto en inglés de Claude Code/API;
# no aparece en una charla normal en español.
_FALLA_DURA = re.compile(
    r'usage limit|hit your (?:usage |session |weekly )?limit|limit reached|reached your (?:usage |session |weekly )?'
    r'limit|rate[ _-]?limit|too many requests|\b429\b|credit balance|out of (?:extra )?usage|quota|'
    r'invalid api key|invalid x-api-key|please run /login|run /login|not logged in|log ?in again|'
    r'authentication[_ ]error|unauthori[sz]ed|\b401\b|\b403\b|permission[_ ]error|oauth token|token (?:has )?expired|'
    r'organization (?:has been )?disabled|account (?:has been )?(?:disabled|suspended|deactivated)|'
    r'subscription (?:has )?(?:expired|ended|cancel)|no active subscription|billing|payment required|\b402\b',
    re.I)
# Fallas "blandas": error de la API o de Claude Code; cuenta 1 (con 2 seguidas = caído)
_FALLA_BLANDA = re.compile(r'api error|overloaded|\b5\d\d\b|internal server error|service unavailable|'
                           r'connection (?:error|refused|reset)|econnrefused|enotfound|network|timed? ?out|'
                           r'request failed|unexpected error', re.I)


def configurar(cfg=None, log=None):
    """Claudia le pasa su CFG (el mismo dict: los cambios del menú se ven enseguida) y su log."""
    global _cfg, _log
    if cfg is not None:
        _cfg = cfg
        _configurado[0] = True
    if log is not None:
        _log = log


def _l(msg, color='g'):
    try:
        if _log:
            _log(msg, color)
    except Exception:
        pass


def _c(clave, defecto, cfg=None):
    c = cfg if cfg is not None else _cfg
    try:
        v = c.get(clave, defecto)
    except Exception:
        v = defecto
    return defecto if v is None else v


def motor_claude(cfg=None):
    """'opencode' (por defecto desde el 08-12 noche) o 'claude' (todo como antes)."""
    v = str(_c('motor_claude', 'opencode', cfg)).strip().lower()
    return 'claude' if v in ('claude', 'no', 'false', '0', '') else 'opencode'


def activo(cfg=None):
    """¿Claude usa su propio motor (OpenCode + respaldo local)? Con "motor_claude": "claude", no: todo como antes."""
    if cfg is None and not _configurado[0]:
        return False                 # nadie lo configuró (pruebas sueltas de interprete.py): como antes
    return motor_claude(cfg) == 'opencode'


def reintentar_s(cfg=None):
    try:
        return max(0.5, float(_c('motor_respaldo_reintentar_min', 5, cfg))) * 60
    except (TypeError, ValueError):
        return 300.0


# ---------------------------------------------------------------- estado de Claude
def es_falla(texto):
    """Texto de error de Claude -> 'dura' | 'blanda' | None."""
    t = str(texto or '')
    if not t.strip():
        return None
    if _FALLA_DURA.search(t):
        return 'dura'
    if _FALLA_BLANDA.search(t):
        return 'blanda'
    return None


def caido():
    return bool(_estado['caido'])


def saltar_claude(cfg=None):
    """True = no vale la pena llamar a Claude ahora (está caído y aún no toca reintentar). Con el respaldo apagado,
 siempre False (como antes)."""
    if not activo(cfg):
        return False
    with _lock:
        if not _estado['caido']:
            return False
        if time.time() - _estado['ultimo_intento'] >= reintentar_s(cfg):
            _estado['ultimo_intento'] = time.time()      # este pedido es el reintento (los demás siguen saltando)
            _l('Cerebro de respaldo: vuelvo a probar Claude (%s)' % (_estado['motivo'] or 'reintento'), 'g')
            return False
        return True


def reportar_falla(texto, tipo=None, cfg=None):
    """Claude falló. tipo 'dura' = caído enseguida; 'blanda'/None = cuenta 1 (2 seguidas = caído).
 Devuelve True si Claude queda (o sigue) caído."""
    if not activo(cfg):
        return False
    tipo = tipo or es_falla(texto) or 'blanda'
    with _lock:
        _estado['fallas_seguidas'] += 1
        _estado['ultimo_intento'] = time.time()
        if _estado['caido']:
            return True
        if tipo == 'dura' or _estado['fallas_seguidas'] >= 2:
            _estado.update(caido=True, desde=time.time(), aviso_dado=False,
                           motivo=re.sub(r'\s+', ' ', str(texto or ''))[:160])
            _l('Cerebro de respaldo: Claude no responde (%s); la charla pasa al respaldo y reintento Claude cada %d '
               'min' % (_estado['motivo'] or tipo, round(reintentar_s(cfg) / 60)), 'a')
            return True
        return False


def reportar_ok():
    """Claude respondió bien. Devuelve True si estaba caído (volvió)."""
    with _lock:
        estaba = _estado['caido']
        _estado.update(caido=False, fallas_seguidas=0, aviso_dado=False, motivo='')
    if estaba:
        _l('Cerebro de respaldo: Claude volvió a responder; dejo el respaldo', 'g')
        del _historial[:]
    return estaba


def tomar_aviso():
    """True solo la primera vez por caída (para decir "Estoy usando mi cerebro de respaldo")."""
    with _lock:
        if _estado['caido'] and not _estado['aviso_dado']:
            _estado['aviso_dado'] = True
            return True
        return False


def estado():
    with _lock:
        return dict(_estado)


def reiniciar():
    """Para las pruebas: todo limpio."""
    with _lock:
        _estado.update(caido=False, desde=0.0, ultimo_intento=0.0, fallas_seguidas=0, aviso_dado=False, motivo='',
                       proveedor='')
        _vetados.clear()
        del _historial[:]
        _estado['avisos_resp'] = set()
        _sesion_oc.update(id=None, t=0.0, turnos=0)


# ---------------------------------------------------------------- proveedores
def llave_groq():
    """La llave de Groq (claves\\groq_llave.txt, cifrada con DPAPI por Claudia) o '' si no está."""
    try:
        import secretos
        t = secretos.leer_texto(LLAVE_GROQ)
    except Exception:
        t = None
    t = str(t or '').strip()
    m = re.search(r'gsk_[A-Za-z0-9]+', t)      # por si el archivo trae una línea extra o "GROQ_API_KEY="
    return m.group(0) if m else (t.splitlines()[0].strip() if t else '')


def _vetado(nombre):
    hasta = _vetados.get(nombre, 0)
    return hasta and time.time() < hasta


def _vetar(nombre, segundos, motivo):
    _vetados[nombre] = time.time() + segundos
    _l('Cerebro de respaldo: dejo de usar %s por %d min (%s)' % (nombre, round(segundos / 60), motivo), 'a')


def orden(cfg=None):
    """Cadena de cerebros de la charla: OpenCode primero y después los de respaldo (`motor_respaldo_orden`, por
 defecto ["local"]; "groq" es opcional, con llave). "motor_respaldo": "no" = sin respaldo."""
    o = _c('motor_respaldo_orden', ['local'], cfg)
    if isinstance(o, str):
        o = [x.strip() for x in o.split(',')]
    resp = [str(x).strip().lower() for x in (o or []) if str(x).strip().lower() in ('groq', 'local')]
    if str(_c('motor_respaldo', 'local', cfg)).strip().lower() in ('no', 'false', '0', 'apagado', 'off', 'nunca'):
        resp = []
    # 08-12 noche: Claude (solo "lo que sobre" de el trabajo) va antes que el local, si el uso semanal está bajo el tope
    return ['opencode', 'claude'] + [x for x in resp if x not in ('opencode', 'claude')]


USO_PLAN = os.path.join(os.path.expanduser('~'), '.claude', 'avance', 'uso_plan.json')
AVISO_CLAUDE = 'Mi cerebro de siempre no responde; por ahora te contesto con Claude.'
SIN_PC_TOPE = 'Ahora no puedo manejar el PC: estoy guardando a Claude para tu trabajo. Si quieres, conversamos.'


def uso_semanal(ruta=None):
    """% de uso semanal del plan de Claude (uso_plan.json -> seven_day.used_percentage) o None si no se sabe
 (archivo ausente, roto o con más de 6 h)."""
    ruta = ruta or USO_PLAN
    try:
        if time.time() - os.path.getmtime(ruta) > 6 * 3600:
            return None
        with open(ruta, encoding='utf-8') as f:
            return float(json.load(f)['seven_day']['used_percentage'])
    except Exception:
        return None


def reinicio_semanal(ruta=None):
    """Hora (epoch) en que se reinicia el plan semanal (uso_plan.json -> seven_day.resets_at) o None."""
    ruta = ruta or USO_PLAN
    try:
        with open(ruta, encoding='utf-8') as f:
            v = float(json.load(f)['seven_day']['resets_at'])
        return v / 1000.0 if v > 1e12 else v
    except Exception:
        return None


def tope_actual(cfg=None, ruta=None, ahora=None):
    """08-12 (pedido del usuario): el tope sube a medida que se acerca el reinicio del plan semanal (jueves en la
 noche / viernes de madrugada). Hay que guardar para el trabajo `motor_claude_reserva_dia` (7 %) por cada día que
 falta: tope = 100 - reserva * días_restantes, entre `motor_claude_tope_semanal` (50, el mínimo: recién
 reiniciado) y `motor_claude_tope_max` (95). `motor_claude_tope_modo` "fijo" = siempre el mínimo (como antes)."""
    def num(k, d):
        try:
            return float(_c(k, d, cfg))
        except (TypeError, ValueError):
            return float(d)
    minimo = num('motor_claude_tope_semanal', 50)
    if str(_c('motor_claude_tope_modo', 'semana', cfg)).lower() == 'fijo':
        return minimo
    reset = reinicio_semanal(ruta)
    if not reset:
        return minimo
    dias = max(0.0, (reset - (ahora or time.time())) / 86400.0)
    tope = 100.0 - num('motor_claude_reserva_dia', 7) * dias
    return max(minimo, min(num('motor_claude_tope_max', 95), tope))


def claude_permitido(para='charla', cfg=None, ruta=None, ahora=None):
    """¿Claude puede usar Claude ahora? Solo bajo el tope del día de la semana (tope_actual). Sin dato: la charla NO,
 el modo con herramientas SÍ. Con "motor_claude": "claude", siempre (como antes)."""
    if not activo(cfg):
        return True
    uso = uso_semanal(ruta)
    if uso is None:
        return para != 'charla'
    return uso < tope_actual(cfg, ruta, ahora)


def tomar_aviso_respaldo(nombre='local'):
    """True solo la 1.ª vez que la charla cae a ESTE respaldo (se vuelve a armar cuando OpenCode responde)."""
    with _lock:
        dados = _estado.setdefault('avisos_resp', set())
        if nombre not in dados:
            dados.add(nombre)
            return True
        return False


class _Groq:
    """Groq (API compatible con OpenAI) con respuesta por partes. abrir: urllib.request.urlopen (las pruebas lo
 reemplazan; nunca hay red en las pruebas)."""

    def __init__(self, abrir=None):
        self.abrir = abrir or urllib.request.urlopen

    def _pedido(self, llave, cuerpo):
        return urllib.request.Request(GROQ_URL, data=json.dumps(cuerpo).encode('utf-8'), method='POST', headers={
            'Authorization': 'Bearer ' + llave, 'Content-Type': 'application/json', 'User-Agent': 'claudia-claude/1.0'})

    def _cuerpo(self, mensajes, stream, max_tokens, extra=True, json_obj=False, cfg=None):
        c = {'model': str(_c('motor_groq_modelo', GROQ_MODELO, cfg)), 'messages': mensajes, 'stream': stream,
             'temperature': 0.7 if not json_obj else 0.2, 'max_completion_tokens': int(max_tokens)}
        if extra:                      # gpt-oss: que piense poco y no mande su razonamiento
            c['reasoning_effort'] = 'low'
            c['include_reasoning'] = False
        if json_obj:
            c['response_format'] = {'type': 'json_object'}
        return c

    def _abrir(self, llave, mensajes, stream, max_tokens, limite_s, json_obj=False, cfg=None):
        """-> respuesta abierta. Si la API no acepta las opciones de razonamiento (400), 1 reintento sin ellas."""
        try:
            return self.abrir(self._pedido(llave, self._cuerpo(mensajes, stream, max_tokens, True, json_obj, cfg)),
                              timeout=limite_s)
        except urllib.error.HTTPError as e:
            if e.code != 400:
                raise
        return self.abrir(self._pedido(llave, self._cuerpo(mensajes, stream, max_tokens, False, json_obj, cfg)),
                          timeout=limite_s)

    def charlar(self, mensajes, al_trozo=None, limite_s=25.0, cancelado=None, cfg=None):
        llave = llave_groq()
        if not llave:
            return None, 'sin llave (claves\\groq_llave.txt)'
        t0 = time.time()
        try:
            r = self._abrir(llave, mensajes, True, 400, min(limite_s, 15.0), cfg=cfg)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _vetar('groq', 15 * 60, 'cupo gratis agotado o muy seguido')
            elif e.code in (401, 403):
                _vetar('groq', 6 * 3600, 'llave rechazada')
            return None, 'HTTP %s' % e.code
        except Exception as e:
            return None, 'sin conexión (%s)' % e.__class__.__name__
        texto = ''
        try:
            for crudo in r:
                if cancelado and cancelado():
                    break
                if time.time() - t0 > limite_s:
                    break
                linea = crudo.decode('utf-8', 'replace').strip() if isinstance(crudo, bytes) else str(crudo).strip()
                if not linea.startswith('data:'):
                    continue
                dato = linea[5:].strip()
                if dato == '[DONE]':
                    break
                try:
                    ev = json.loads(dato)
                except ValueError:
                    continue
                for ch in ev.get('choices') or []:
                    trozo = (ch.get('delta') or {}).get('content') or ''
                    if trozo:
                        texto += trozo
                        if al_trozo:
                            al_trozo(trozo)
        except Exception as e:
            if not texto:
                return None, 'se cortó (%s)' % e.__class__.__name__
        finally:
            try:
                r.close()
            except Exception:
                pass
        return (texto.strip() or None), 'ok' if texto.strip() else 'respuesta vacía'

    def completar(self, sistema, texto, limite_s=6.0, json_obj=False, cfg=None):
        """Respuesta entera (sin partes): para el intérprete."""
        llave = llave_groq()
        if not llave or _vetado('groq'):
            return None
        mensajes = [{'role': 'system', 'content': sistema}, {'role': 'user', 'content': texto}]
        try:
            r = self._abrir(llave, mensajes, False, 300, limite_s, json_obj=json_obj, cfg=cfg)
            try:
                d = json.loads(r.read().decode('utf-8', 'replace'))
            finally:
                r.close()
            return str(((d.get('choices') or [{}])[0].get('message') or {}).get('content') or '').strip() or None
        except urllib.error.HTTPError as e:
            if e.code == 429:
                _vetar('groq', 15 * 60, 'cupo gratis agotado o muy seguido')
            elif e.code in (401, 403):
                _vetar('groq', 6 * 3600, 'llave rechazada')
            return None
        except Exception:
            return None


class _Local:
    """llama.cpp en el procesador (charla_local.Cerebro), cargado solo cuando se necesita."""

    def __init__(self, fabrica=None):
        self.fabrica = fabrica
        self.cerebro = None
        self._lock = threading.Lock()

    def _cerebro(self, cfg=None):
        with self._lock:
            if self.cerebro is None:
                if self.fabrica:
                    self.cerebro = self.fabrica()
                else:
                    import charla_local
                    modelo = str(_c('motor_local_modelo', charla_local.MODELO_POR_DEFECTO, cfg))
                    if not charla_local.instalado(modelo):
                        return None
                    self.cerebro = charla_local.Cerebro(
                        modelo=modelo, hilos=int(_c('motor_local_hilos', 4, cfg)), contexto=1024, max_tokens=90,
                        temperatura=0.6, apagar_min=20, max_turnos=1, log=_log)
            return self.cerebro

    def charlar(self, sistema_corto, texto, limite_s=25.0, cancelado=None, cfg=None):
        cer = self._cerebro(cfg)
        if cer is None:
            return None, 'no está instalado'
        fin = time.time() + max(10.0, limite_s + 35.0)        # la 1.ª vez carga el modelo (~5-15 s de CPU baja)
        while not cer.listo(sistema_corto):
            if cancelado and cancelado():
                return None, 'cancelado'
            if time.time() > fin:
                return None, 'no alcanzó a cargar'
            if not cer.lock.locked():
                if not cer.preparar(sistema_corto, esperar=True) and not cer.lock.locked() \
                        and not cer.listo(sistema_corto):
                    return None, 'no arrancó'
            else:
                time.sleep(0.2)
        r, motivo, _seg = cer.responder(texto, sistema_corto, limite_s=min(limite_s, 20.0))
        return r, motivo

    def apagar(self):
        if self.cerebro is not None:
            try:
                self.cerebro.apagar('ya no hace falta')
            except Exception:
                pass


def opencode_exe(cfg=None):
    """opencode.exe de verdad (el .cmd de npm necesitaría una consola). Config opcional `opencode_exe`."""
    c = str(_c('opencode_exe', '', cfg) or '')
    if c:
        return c
    exe = os.path.join(os.environ.get('APPDATA', ''), 'npm', 'node_modules', '@opencode', 'cli', 'bin', 'opencode.exe')
    return exe if os.path.exists(exe) else ''


# fallas de OpenCode que no se arreglan reintentando enseguida (cupo gratis, modelo retirado, sin crédito)
_OC_DURA = re.compile(r'free[-_ ]?limit|usage limit|limit reached|\b429\b|rate.?limit|model.{0,30}not (?:found|'
                      r'available|supported)|unknown model|no longer|deprecated|unauthori[sz]ed|\b401\b|\b402\b|'
                      r'\b403\b|insufficient|credit|quota', re.I)


class _OpenCode:
    """`opencode run --format json` con un agente propio sin herramientas. popen: subprocess.Popen (las pruebas lo
 reemplazan). Escribe su config en tmp\\opencode_claude\\<agente>.json (solo si cambió)."""

    def __init__(self, popen=None):
        self.popen = popen
        self.ultimo_error = ''
        self._lock = threading.Lock()

    def _config(self, agente, sistema):
        ruta = os.path.join(CARPETA_OC, agente + '.json')
        conf = {'$schema': 'https://opencode.ai/config.json', 'share': 'disabled', 'autoupdate': False,
                'agent': {agente: {'mode': 'primary', 'prompt': sistema, 'tools': {'*': False},
                                   'permission': {'edit': 'deny', 'bash': 'deny', 'webfetch': 'deny'}}}}
        with self._lock:
            try:
                with open(ruta, encoding='utf-8') as f:
                    if json.load(f) == conf:
                        return ruta
            except Exception:
                pass
            os.makedirs(CARPETA_OC, exist_ok=True)
            try:
                import archivo_seguro
                archivo_seguro.escribir_json(ruta, conf)
            except ImportError:
                with open(ruta, 'w', encoding='utf-8') as f:
                    json.dump(conf, f, ensure_ascii=False)
        return ruta

    def _args(self, agente, texto, sesion, cfg):
        args = [opencode_exe(cfg), 'run', '--standalone', '--archived', '--format', 'json', '--agent', agente,
                '--model', str(_c('opencode_modelo', OPENCODE_MODELO, cfg) or OPENCODE_MODELO)]
        if sesion:
            args += ['--session', sesion]
        return args + ['--', texto]

    def preguntar(self, agente, sistema, texto, al_trozo=None, limite_s=30.0, cancelado=None, sesion=None,
                  cfg=None):
        """-> (texto | None, motivo, id de sesión). al_trozo recibe cada parte de texto apenas llega."""
        if not opencode_exe(cfg) and self.popen is None:
            return None, 'no está instalado', None
        try:
            ruta = self._config(agente, sistema)
        except Exception as e:
            return None, 'no pude escribir su config (%s)' % e, None
        env = dict(os.environ, OPENCODE_CONFIG=ruta, OPENCODE_DISABLE_PROJECT_CONFIG='1',
                   OPENCODE_CONFIG_PROJECT_DISABLE='1', OPENCODE_DISABLE_CLAUDE_CODE='1',
                   OPENCODE_DISABLE_AUTOUPDATE='1')
        kw = dict(cwd=TRABAJO, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                  text=True, encoding='utf-8', errors='replace', env=env)
        try:
            import sin_ventana
            kw.update(sin_ventana.kw())
        except Exception:
            kw['creationflags'] = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        t0 = time.time()
        try:
            proc = (self.popen or subprocess.Popen)(self._args(agente, texto, sesion, cfg), **kw)
        except OSError as e:
            return None, 'no arrancó (%s)' % e, None
        partes, orden_partes, error, sesion_id = {}, [], None, None
        vigia = threading.Timer(limite_s, lambda: proc.poll() is None and proc.kill())
        vigia.daemon = True
        vigia.start()
        if cancelado is not None:
            # 11-12: OpenCode puede pasar mucho rato sin escribir (sensei, textos largos): un hilo revisa la
            # cancelación cada 0,3 s y lo mata, así "detente" corta aunque no llegue ninguna línea
            def _vigilar_cancelacion():
                while proc.poll() is None:
                    try:
                        if cancelado():
                            proc.kill()
                            return
                    except Exception:
                        return
                    time.sleep(0.3)
            threading.Thread(target=_vigilar_cancelacion, daemon=True).start()
        try:
            for linea in proc.stdout:
                if cancelado and cancelado():
                    proc.kill()
                    return None, 'cancelado', None
                try:
                    ev = json.loads(linea)
                except ValueError:
                    continue
                sesion_id = ev.get('sessionID') or sesion_id
                tipo = ev.get('type')
                parte = ev.get('part') or {}
                if tipo == 'text':
                    pid = parte.get('id') or len(orden_partes)
                    nuevo = str(parte.get('text') or '')
                    viejo = partes.get(pid, '')
                    if pid not in partes:
                        orden_partes.append(pid)
                    # la misma parte puede llegar varias veces creciendo: solo se encargo lo nuevo
                    trozo = nuevo[len(viejo):] if nuevo.startswith(viejo) else nuevo
                    partes[pid] = nuevo if nuevo.startswith(viejo) else viejo + nuevo
                    if trozo and al_trozo:
                        al_trozo(trozo)
                elif tipo == 'error':
                    e = ev.get('error') or {}
                    error = e
        finally:
            vigia.cancel()
            try:
                proc.wait(timeout=5)
            except Exception:
                pass
        if cancelado is not None:
            try:
                if cancelado():
                    return None, 'cancelado', None
            except Exception:
                pass
        texto_r = ''.join(partes[p] for p in orden_partes).strip()
        if error is not None and not texto_r:
            msg = '%s %s %s' % (error.get('type', ''), error.get('status', ''), error.get('message', ''))
            self.ultimo_error = msg.strip()
            espera = error.get('retryAfterMs')
            if _OC_DURA.search(msg):
                # 08-12 noche: no se reintenta en cada frase, pero sí cada `motor_respaldo_reintentar_min`
                _vetar('opencode', reintentar_s(cfg), msg.strip()[:120])
            return None, 'error: %s' % msg.strip()[:160], None
        if not texto_r:
            if time.time() - t0 >= limite_s - 0.5:
                return None, 'tardó más de %d s' % limite_s, None
            return None, 'respuesta vacía', None
        return texto_r, 'ok', sesion_id


GROQ = _Groq()
LOCAL = _Local()
OPENCODE = _OpenCode()


def _con_historial(sistema, texto, usar_historial):
    mensajes = [{'role': 'system', 'content': sistema}]
    if usar_historial:
        ahora = time.time()
        recientes = [h for h in _historial if ahora - h[0] < 15 * 60][-4:]
        for _t, u, r in recientes:
            mensajes += [{'role': 'user', 'content': u}, {'role': 'assistant', 'content': r}]
    mensajes.append({'role': 'user', 'content': texto})
    return mensajes


def charlar(sistema, texto, sistema_corto=None, al_trozo=None, cancelado=None, cfg=None, usar_historial=True,
            permitir_local=True, texto_corto=None, antes_respaldo=None, claude_fn=None):
    """Respuesta del cerebro de respaldo a una frase de charla. sistema = las mismas instrucciones que recibe Claude
 (para Groq); sistema_corto = prompt corto del personaje (para el modelo local). al_trozo(texto) recibe cada parte
 apenas llega (Claude habla mientras piensa). -> (respuesta, proveedor) o (None, None) si nadie respondió."""
    limite = float(_c('motor_respaldo_limite_s', 25, cfg) or 25)
    motivos = []
    for nombre in orden(cfg):
        if cancelado and cancelado():
            return None, None
        if _vetado(nombre):
            motivos.append('%s en pausa' % nombre)
            continue
        if nombre == 'claude' and (claude_fn is None or not claude_permitido('charla', cfg) or saltar_claude(cfg)):
            motivos.append('claude no ahora (tope semanal, sin dato o caído)')
            continue
        if nombre != 'opencode' and antes_respaldo is not None:
            try:
                antes_respaldo(nombre)       # Claudia avisa (una vez por respaldo) con quién contesta
            except Exception:
                pass
        t0 = time.time()
        if nombre == 'claude':
            r = claude_fn() or None          # Claude habla solo (por partes); aquí solo se recibe el texto
            motivo = 'ok' if r else 'no respondió'
        elif nombre == 'opencode':
            ses = None
            if usar_historial and _sesion_oc['id'] and time.time() - _sesion_oc['t'] < 15 * 60 \
                    and _sesion_oc['turnos'] < 12:
                ses = _sesion_oc['id']
            r, motivo, ses_id = OPENCODE.preguntar('claude', sistema, texto, al_trozo,
                                                   float(_c('opencode_limite_s', 40, cfg) or 40), cancelado, ses, cfg)
            if r:
                _estado['avisos_resp'] = set()             # OpenCode volvió: la próxima caída avisa de nuevo
                if usar_historial and ses_id:
                    _sesion_oc.update(id=ses_id, t=time.time(), turnos=(_sesion_oc['turnos'] + 1
                                                                        if ses_id == ses else 1))
        elif nombre == 'groq':
            r, motivo = GROQ.charlar(_con_historial(sistema, texto, usar_historial), al_trozo, limite, cancelado, cfg)
            if r is None and motivo.startswith('sin llave'):
                motivos.append('groq ' + motivo)
                continue
        else:
            if not permitir_local:
                motivos.append('local no ahora (jugando)')
                continue
            r, motivo = LOCAL.charlar(sistema_corto or sistema, texto_corto or texto, limite, cancelado, cfg)
            if r and al_trozo:
                al_trozo(r)
        if r and nombre == 'claude':
            _l('Cerebro de Claude: respondió claude (%.1f s)' % (time.time() - t0), 'g')
            return r, nombre
        if r:
            _estado['proveedor'] = nombre
            _l('Cerebro de Claude: respondió %s (%.1f s)' % (nombre, time.time() - t0), 'g')
            if usar_historial and nombre != 'opencode':
                _historial.append((time.time(), texto_corto or texto, r))
                del _historial[:-8]
            return r, nombre
        motivos.append('%s: %s' % (nombre, motivo))
    _l('Cerebro de Claude: nadie respondió (%s)' % ('; '.join(motivos) or 'sin proveedores'), 'a')
    return None, None


def clave(nombre, defecto=None, cfg=None):
    """Lee una clave del CFG que Claudia le pasó a configurar() (para módulos que no reciben su propio cfg)."""
    return _c(nombre, defecto, cfg)


def texto_simple(sistema, texto, limite_s=60.0, cfg=None, agente='textos', cancelado=None):
    """11-12: un texto simple (entrada del diario, sueño, traducción al japonés, documento de sensei) por el MISMO
 motor de la charla: OpenCode con `opencode_modelo`, en un agente propio sin herramientas (uno por uso, así no
 compiten por el archivo de config). '' = no lo pudo hacer (sin motor, en pausa, error, vacío o se acabó el
 tiempo): el llamador sigue con SU camino de siempre (claude -p Haiku, internet...). Nunca lanza excepción.
 cancelado (opcional, 11-12): función sin argumentos; si da True ("detente") se mata OpenCode y devuelve ''."""
    if not str(texto or '').strip():
        return ''
    if not activo(cfg) or _vetado('opencode'):
        return ''
    try:
        limite = max(3.0, float(limite_s or 60))
    except (TypeError, ValueError):
        limite = 60.0
    t0 = time.time()
    try:
        r, motivo, _ses = OPENCODE.preguntar(agente or 'textos', str(sistema or ''), str(texto), None, limite,
                                             cancelado, None, cfg)
    except Exception as e:
        r, motivo = None, 'error: %s' % e
    if r:
        _l('Textos simples: respondió OpenCode (%.1f s)' % (time.time() - t0), 'g')
        return r
    _l('Textos simples (OpenCode): %s%s' % (motivo, '' if motivo == 'cancelado' else '; sigue el camino de siempre'),
       'a')
    return ''


def interpretar(prompt, pedido, cfg=None):
    """Intérprete por OpenCode (agente "interprete", mismo PROMPT); si OpenCode está en pausa o falla, Groq si hay
 llave y está en `motor_respaldo_orden` (el modelo local chico no sirve con el prompt largo de plantillas).
 -> texto de la respuesta (una línea JSON) o None."""
    if not activo(cfg):
        return None
    if not _vetado('opencode'):
        r, motivo, _s = OPENCODE.preguntar('interprete', prompt, pedido, None,
                                           float(_c('opencode_interprete_limite_s', 12, cfg) or 12), None, None, cfg)
        if r:
            return r
        _l('Intérprete (OpenCode): %s' % motivo, 'a')
    if 'groq' in orden(cfg):
        return GROQ.completar(prompt, pedido, limite_s=6.0, json_obj=True, cfg=cfg)
    return None
