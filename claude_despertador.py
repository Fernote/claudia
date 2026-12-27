"""Despertador de Claude por Discord (14-12-2026).

Lanzador del PROPIO dueño del PC para encender su asistente Claudia desde el celular, sin estar frente al PC.
Corre oculto con pythonw (lo abre el acceso "Despertador Claude" de la carpeta Inicio, ver Instalar_despertador.bat).

Ideas:
- SOLO actúa cuando el proceso pythonw con claudia.py NO está en marcha (se mira con psutil, ignorando el propio
 proceso). Si Claudia ya está encendido, este programa NO abre conexiones a Discord: el bot de Claudia ya atiende.
- Cada ~15 s revisa por REST (SIN gateway) el mensaje directo entre el bot del dueño y el dueño. El ID del dueño
 sale de config.json (clave "discord_mi_id", solo lectura). La llave se pide a discord_claude.leer_token() (ya
 maneja el cifrado DPAPI). La llave NUNCA se imprime ni se registra en los logs.
- Busca mensajes NUEVOS del dueño cuyo texto normalizado sea EXACTAMENTE una de las frases de FRASES
 ("abre claude", "abrir claude", "enciende claude", "despierta claude", "claude despierta", "levanta claude").
- Al detectarlo: lanza oculto venv\\Scripts\\pythonw.exe la carpeta del proyecto\\claudia.py (cwd Claudia, con
 sin_ventana.kw() si existe), contesta en ese MD "Abriendo a Claude… te aviso cuando esté en línea" y espera hasta
 3 min a que claudia.log gane una línea nueva "Claudia: En línea". Entonces avisa "Claude en línea" o, si no llegó,
 "No pude abrirla, revisa claudia-errores.log". Cooldown 2 min entre aperturas.
- Un solo proceso (candado), log propio claude_despertador.log que rota a .1 sobre 512 KB, y estado mínimo
 (id del último mensaje visto + el id del MD para no pedirlo cada vez) en tmp\\despertador.json con
 archivo_seguro.escribir_json.

Prueba: pruebas\\prueba_despertador.py (Discord, psutil y lanzamiento simulados; nunca abre Claudia de verdad).
"""
import hmac
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, 'config.json')
CLAUDIA = os.path.join(BASE, 'claudia.py')
CLAUDIA_LOG = os.path.join(BASE, 'claudia.log')
PYTHONW = os.path.join(BASE, 'venv', 'Scripts', 'pythonw.exe')
LOG = os.path.join(BASE, 'claude_despertador.log')
ESTADO = os.path.join(BASE, 'tmp', 'despertador.json')
CANDADO = os.path.join(BASE, 'tmp', 'despertador.lock')
API = 'https://discord.com/api/v10'
UA = 'DiscordBot (https://localhost, 1.0) ClaudeDespertador'

INTERVALO = 15          # segundos entre revisiones
COOLDOWN = 120          # 2 min entre aperturas
ESPERA_CLAUDIA = 180     # 3 min esperando "Claudia: En línea"
LIMITE = 10             # mensajes que se leen del MD
LOG_MAX = 512 * 1024    # rotar claude_despertador.log a .1 sobre 512 KB
PUERTO_DEFECTO = 5061   # 18-12: botón "Encender a Claude" de la app (config.json "despertador_puerto")
CUERPO_MAX = 1024       # 18-12: cuerpo máximo del POST /despertar (1 KB)

FRASES = {'abre claude', 'abrir claude', 'enciende claude', 'despierta claude', 'claude despierta', 'levanta claude'}

_RX_EN_LINEA = re.compile(r'Claudia:\s*En\s+l[ií]nea')


# ------------------------------------------------------------------ texto
def normalizar(t):
    """'¡Abre Claude!' -> 'abre claude' (minúsculas, sin tildes, solo letras/números y espacios simples)."""
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ log propio (rota a .1 sobre 512 KB)
def log(msg):
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > LOG_MAX:
            try:
                os.replace(LOG, LOG + '.1')
            except OSError:
                pass
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + str(msg) + '\n')
    except Exception:
        pass


# ------------------------------------------------------------------ config y llave (sin exponer la llave)
def leer_dueno(ruta=None):
    """ID de Discord del dueño desde config.json ("discord_mi_id"). Solo se lee esa clave."""
    try:
        with open(ruta or CONFIG, encoding='utf-8') as f:
            return str((json.load(f) or {}).get('discord_mi_id', '') or '').strip()
    except Exception:
        return ''


def leer_puerto(ruta=None):
    """Puerto del botón web desde config.json ("despertador_puerto"); si falta o no sirve, 5061."""
    try:
        with open(ruta or CONFIG, encoding='utf-8') as f:
            v = (json.load(f) or {}).get('despertador_puerto', PUERTO_DEFECTO)
        p = int(v)
        return p if 1 <= p <= 65535 else PUERTO_DEFECTO
    except Exception:
        return PUERTO_DEFECTO


def leer_token_discord():
    """La llave del bot por discord_claude.leer_token() (DPAPI). '' si no está. Nunca se registra."""
    try:
        import discord_claude
        return discord_claude.leer_token()
    except Exception:
        return ''


# ------------------------------------------------------------------ REST de Discord (urllib, sin gateway)
def _contexto_ssl():
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _pedir(metodo, ruta, datos, llave, timeout=10):
    """(codigo, cuerpo_json). GET si datos es None. La llave no sale de acá."""
    import urllib.request
    import urllib.error
    cuerpo = json.dumps(datos).encode('utf-8') if datos is not None else None
    req = urllib.request.Request(API + ruta, data=cuerpo, method=metodo, headers={
        'Authorization': 'Bot ' + llave, 'Content-Type': 'application/json', 'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_contexto_ssl()) as r:
            return r.status, json.loads(r.read().decode('utf-8') or '{}')
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode('utf-8') or '{}')
        except Exception:
            payload = {}
        return e.code, payload
    except Exception:
        return 0, {}


def abrir_canal(dueno, llave, timeout=10):
    """Abre (o recupera) el MD entre el bot y el dueño. -> id del canal o None."""
    cod, r = _pedir('POST', '/users/@me/channels', {'recipient_id': str(dueno)}, llave, timeout)
    if cod in (200, 201) and isinstance(r, dict) and r.get('id'):
        return str(r['id'])
    return None


def leer_mensajes(canal, llave, limite=LIMITE, timeout=10):
    """Mensajes del canal, más nuevos primero. -> lista o None si falló."""
    cod, r = _pedir('GET', '/channels/%s/messages?limit=%d' % (canal, limite), None, llave, timeout)
    if cod == 200 and isinstance(r, list):
        return r
    return None


def mandar(canal, texto, llave, timeout=10):
    """Manda `texto` al canal. -> True/False. Sin mencionar a nadie."""
    cod, _ = _pedir('POST', '/channels/%s/messages' % canal,
                    {'content': str(texto), 'allowed_mentions': {'parse': []}}, llave, timeout)
    return cod in (200, 201)


# ------------------------------------------------------------------ ¿Claudia está encendido?
def claudia_corriendo(psutil_mod=None):
    """True si hay un proceso python(w).exe con claudia.py en su línea de comandos (ignora el propio proceso)."""
    if psutil_mod is None:
        try:
            import psutil as psutil_mod
        except Exception:
            return False
    yo = os.getpid()
    try:
        iterador = psutil_mod.process_iter(['pid', 'name', 'cmdline'])
    except Exception:
        return False
    for p in iterador:
        try:
            info = p.info or {}
        except Exception:
            continue
        if info.get('pid') == yo:
            continue
        nombre = str(info.get('name') or '').lower()
        cmd = info.get('cmdline') or []
        try:
            texto = ' '.join(str(c) for c in cmd).lower()
        except Exception:
            texto = ''
        if nombre.startswith('python') and 'claudia.py' in texto and 'claude_despertador' not in texto:
            return True
    return False


# ------------------------------------------------------------------ lanzar Claudia oculto
def lanzar_claudia():
    """Abre claudia.py con pythonw, sin ventana (cwd = carpeta de Claudia)."""
    import subprocess
    kw = {}
    try:
        import sin_ventana
        if hasattr(sin_ventana, 'kw'):
            kw = sin_ventana.kw()
    except Exception:
        pass
    subprocess.Popen([PYTHONW, CLAUDIA], cwd=BASE, **kw)


# ------------------------------------------------------------------ un solo proceso (candado)
def tomar_candado(ruta=None):
    """Candado de un solo proceso. -> handle de archivo (mantenerlo abierto) o None si ya hay otro."""
    ruta = ruta or CANDADO
    try:
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        f = open(ruta, 'a+')
    except Exception:
        return None
    try:
        import msvcrt
        if f.tell() == 0:
            f.write('claude_despertador\n')
            f.flush()
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        return f
    except Exception:
        try:
            f.close()
        except Exception:
            pass
        return None


# ------------------------------------------------------------------ el despertador
class Despertador:
    """Una 'vuelta' = una revisión. Dependencias inyectables para probar sin red, sin psutil y sin abrir Claudia."""

    def __init__(self, dueno=None, token=None, corriendo=None, lanzar=None, esperar=None,
                 ahora=None, dormir=None, ruta_estado=None, intervalo=INTERVALO, cooldown=COOLDOWN,
                 espera_claudia=ESPERA_CLAUDIA, limite=LIMITE, log_fn=None, marca_log=None, en_linea=None):
        self.dueno = dueno or leer_dueno
        self.token = token or leer_token_discord
        self.corriendo = corriendo or claudia_corriendo
        self.lanzar = lanzar or lanzar_claudia
        self.ahora = ahora or time.time
        self.dormir = dormir or time.sleep
        self.ruta_estado = ruta_estado or ESTADO
        self.intervalo = intervalo
        self.cooldown = cooldown
        self.espera_claudia = espera_claudia
        self.limite = limite
        self.log = log_fn or log
        self._marca_log = marca_log or _marca_claudia_log
        self._log_en_linea = en_linea or _log_en_linea
        self._esperar = esperar          # None = espera real; en pruebas se inyecta
        self._cooldown_hasta = 0.0
        self.estado = self._cargar()

    # --- estado mínimo en disco
    def _cargar(self):
        try:
            with open(self.ruta_estado, encoding='utf-8') as f:
                d = json.load(f)
            return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def _guardar(self):
        try:
            os.makedirs(os.path.dirname(self.ruta_estado), exist_ok=True)
            import archivo_seguro
            archivo_seguro.escribir_json(self.ruta_estado, self.estado, ensure_ascii=False, indent=1)
        except Exception as e:
            self.log('no pude guardar el estado (%s)' % type(e).__name__)

    # --- una revisión
    def vuelta(self):
        if self.corriendo():
            return 'claudia_encendido'                  # no se toca Discord: el bot de Claudia atiende
        ahora = self.ahora()
        if ahora < self._cooldown_hasta:
            return 'cooldown'
        dueno = str(self.dueno() or '').strip()
        if not dueno.isdigit():
            self.log('falta discord_mi_id en config.json')
            return 'sin_dueno'
        llave = self.token()
        if not llave:
            self.log('no está la llave del bot de Discord')
            return 'sin_llave'

        canal = self.estado.get('canal')
        if not canal or self.estado.get('canal_de') != dueno:
            canal = abrir_canal(dueno, llave)
            if not canal:
                self.log('no pude abrir el MD con el dueño')
                return 'sin_canal'
            self.estado['canal'] = canal
            self.estado['canal_de'] = dueno
            self._guardar()

        msgs = leer_mensajes(canal, llave, self.limite)
        if msgs is None:
            self.estado.pop('canal', None)             # por si el canal guardado ya no sirve
            self._guardar()
            self.log('no pude leer el MD del dueño')
            return 'error_lectura'
        if not msgs:
            return 'vacio'

        ids = [str(m.get('id')) for m in msgs if isinstance(m, dict) and m.get('id')]
        nuevo_mas = max(ids, key=lambda x: int(x)) if ids else None
        ultimo = self.estado.get('ultimo_id')
        if not ultimo:
            self.estado['ultimo_id'] = nuevo_mas        # primera vez: se toma de base, sin actuar
            self._guardar()
            return 'baseline'

        nuevos = [m for m in msgs if isinstance(m, dict) and m.get('id') and int(m['id']) > int(ultimo)]
        if nuevo_mas:
            self.estado['ultimo_id'] = nuevo_mas
        gatillo = None
        for m in sorted(nuevos, key=lambda x: int(x['id'])):
            autor = str((m.get('author') or {}).get('id') or '')
            if autor == dueno and normalizar(m.get('content')) in FRASES:
                gatillo = m
        if gatillo is None:
            self._guardar()
            return 'sin_novedad'

        self._guardar()
        ok, motivo = self.abrir_claude(canal, llave)
        return 'abierto' if ok else 'fallo'

    def _intentar_abrir(self, motivo):
        """Compuerta ÚNICA para abrir Claudia (la usan Discord y el botón de la app): si ya corre no hace nada;
 si está en cooldown no lanza; si no, marca el cooldown y lanza Claudia oculto.
 -> (resultado, marca), resultado en 'ya_encendida' | 'cooldown' | 'abriendo' | 'error'."""
        if self.corriendo():
            return 'ya_encendida', 0
        ahora = self.ahora()
        if ahora < self._cooldown_hasta:
            return 'cooldown', 0
        self._cooldown_hasta = ahora + self.cooldown
        marca = self._marca_log()
        self.log('abro Claudia (%s)' % motivo)
        try:
            self.lanzar()
        except Exception as e:
            self.log('no pude lanzar Claudia (%s)' % type(e).__name__)
            return 'error', marca
        return 'abriendo', marca

    def abrir_por_boton(self):
        """Botón 'Encender a Claude' de la app (POST /despertar): misma compuerta, cooldown y candado que Discord."""
        r, _ = self._intentar_abrir('botón Encender a Claude')
        return r

    def abrir_claude(self, canal, llave):
        """Lanza Claudia oculto, contesta 'Abriendo…' y espera hasta 3 min a 'Claudia: En línea'."""
        r, marca = self._intentar_abrir('mensaje del dueño')
        if r != 'abriendo':
            if r == 'error':
                self._responder(canal, llave, 'No pude abrirla, revisa claudia-errores.log')
                return False, 'lanzar'
            return False, r
        self._responder(canal, llave, 'Abriendo a Claude… te aviso cuando esté en línea')
        if self.esperar_en_linea(marca):
            self._responder(canal, llave, 'Claude en línea')
            self.log('Claudia quedó en línea')
            return True, ''
        self._responder(canal, llave, 'No pude abrirla, revisa claudia-errores.log')
        self.log('Claudia no llegó a "En línea" en %ss' % self.espera_claudia)
        return False, 'timeout'

    def esperar_en_linea(self, marca):
        """Espera hasta `espera_claudia` s a que claudia.log gane una línea 'Claudia: En línea'."""
        if self._esperar is not None:
            return self._esperar(marca)
        fin = self.ahora() + self.espera_claudia
        while self.ahora() < fin:
            self.dormir(2)
            if self._log_en_linea(marca):
                return True
        return False

    def _responder(self, canal, llave, texto):
        if not mandar(canal, texto, llave):
            self.log('no pude mandar el aviso al MD (%s)' % texto)

    # --- bucle principal
    def bucle(self):
        self.log('Despertador Claude: arrancó (revisa cada %ss)' % self.intervalo)
        while True:
            try:
                r = self.vuelta()
                if r not in ('sin_novedad', 'vacio', 'cooldown', 'claudia_encendido'):
                    self.log('vuelta: %s' % r)
            except Exception as e:
                self.log('error en la vuelta: %s' % type(e).__name__)
            self.dormir(self.intervalo)


# ------------------------------------------------------------------ helpers de claudia.log
def _marca_claudia_log():
    try:
        return os.path.getsize(CLAUDIA_LOG)
    except Exception:
        return 0


def _log_en_linea(marca):
    try:
        with open(CLAUDIA_LOG, 'rb') as f:
            f.seek(marca)
            return bool(_RX_EN_LINEA.search(f.read().decode('utf-8', 'ignore')))
    except Exception:
        return False


# ------------------------------------------------------------------ botón de la app (HTTP mínimo en un hilo)
class PuertaDespertador:
    """Reglas del servidor del botón (sin sockets, para probar fácil): solo red de la casa/Tailscale/localhost;
 GET /estado -> {"claudia": bool}; POST /despertar -> firma HMAC-SHA256 X-Claude-* (la misma de celular_servidor.py),
 cuerpo <= 1 KB, nonce irrepetible 10 min. Reutiliza red_permitida, firma y Dispositivos de celular_servidor."""

    def __init__(self, despertador, disp=None):
        import celular_servidor
        self.cs = celular_servidor
        self.desp = despertador
        self.disp = disp or celular_servidor.Dispositivos()
        self.nonces = {}
        self.lock = threading.Lock()

    def estado(self, ip):
        if not self.cs.red_permitida(ip):
            return None, {'motivo': 'ip'}                 # se corta sin responder
        return 200, {'claudia': bool(self.desp.corriendo())}

    def _firma_buena(self, cab, cuerpo):
        id_disp = str(cab.get('x-claude-id') or '').strip()
        t = str(cab.get('x-claude-t') or '').strip()
        n = str(cab.get('x-claude-n') or '').strip()
        f = str(cab.get('x-claude-firma') or '').strip().lower()
        if not (id_disp and t and n and f) or not re.fullmatch(r'[0-9a-fA-F]{8,64}', n):
            return False
        try:
            t_num = int(t)
        except ValueError:
            return False
        ahora = self.desp.ahora()
        if abs(ahora - t_num) > self.cs.RELOJ_MAX:
            return False
        clave, _ = self.disp.clave(id_disp)
        if clave is None:
            return False
        esperado = self.cs.firma(clave, 'POST', '/despertar', t, n, cuerpo)
        if not hmac.compare_digest(esperado, f):
            return False
        with self.lock:
            for k in [k for k, v in self.nonces.items() if ahora - v > self.cs.NONCE_SEG]:
                del self.nonces[k]
            if (id_disp, n) in self.nonces:
                return False
            self.nonces[(id_disp, n)] = ahora
        return True

    def despertar(self, ip, cabeceras, cuerpo=b''):
        if not self.cs.red_permitida(ip):
            return None, {'motivo': 'ip'}
        if len(cuerpo) > CUERPO_MAX:
            return 413, {'ok': False, 'error': 'Pedido demasiado grande.'}
        cab = {str(k).lower(): v for k, v in (cabeceras or {}).items()}
        if not self._firma_buena(cab, cuerpo):
            self.desp.log('botón: pedido rechazado (firma, hora, nonce o celular no reconocido)')
            return 401, {'ok': False, 'error': 'Firma no válida.'}
        r = self.desp.abrir_por_boton()
        if r == 'ya_encendida':
            return 200, {'ok': True, 'ya_encendida': True}
        if r == 'abriendo':
            return 200, {'ok': True, 'abriendo': True}
        if r == 'cooldown':
            return 429, {'ok': False, 'cooldown': True}
        return 500, {'ok': False, 'error': 'No pude abrir a Claude.'}


def crear_servidor(despertador, puerto=PUERTO_DEFECTO, disp=None, host='0.0.0.0'):
    """ThreadingHTTPServer con SOLO POST /despertar y GET /estado; lo demás 404. Devuelve (httpd, puerta)."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    puerta = PuertaDespertador(despertador, disp)

    class Manejador(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        server_version = 'ClaudeDespertador'
        sys_version = ''

        def log_message(self, fmt, *args):          # sin log por defecto (no queremos datos en consola)
            pass

        def _responder(self, codigo, obj):
            datos = json.dumps(obj, ensure_ascii=False).encode('utf-8')
            try:
                self.send_response(codigo)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Content-Length', str(len(datos)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(datos)
            except Exception:
                pass
            self.close_connection = True

        def _cortar(self):
            self.close_connection = True
            try:
                self.connection.close()
            except Exception:
                pass

        def _ruta(self):
            return self.path.split('?', 1)[0]

        def _ip(self):
            try:
                return self.client_address[0]
            except Exception:
                return ''

        def do_GET(self):
            if self._ruta() != '/estado':
                self._responder(404, {'error': 'No encontrado.'})
                return
            codigo, obj = puerta.estado(self._ip())
            if codigo is None:
                self._cortar()
                return
            self._responder(codigo, obj)

        def do_POST(self):
            if self._ruta() != '/despertar':
                self._responder(404, {'error': 'No encontrado.'})
                return
            try:
                largo = int(self.headers.get('Content-Length') or 0)
            except ValueError:
                largo = -1
            if largo < 0 or largo > CUERPO_MAX:
                if largo > 0:                           # vaciar un poco antes de cerrar (evita corte del cliente)
                    try:
                        self.rfile.read(min(largo, 65536))
                    except Exception:
                        pass
                self._responder(413, {'ok': False, 'error': 'Pedido demasiado grande.'})
                return
            try:
                cuerpo = self.rfile.read(largo) if largo else b''
            except Exception:
                cuerpo = b''
            cab = {k: v for k, v in self.headers.items()}
            codigo, obj = puerta.despertar(self._ip(), cab, cuerpo)
            if codigo is None:
                self._cortar()
                return
            self._responder(codigo, obj)

    class Servidor(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    httpd = Servidor((host, 1 if puerto == 0 else int(puerto)), Manejador)
    return httpd, puerta


def iniciar_servidor(despertador, puerto=None, disp=None, host='0.0.0.0'):
    """Crea el servidor y lo corre en un hilo aparte. -> httpd o None si el puerto está ocupado."""
    puerto = leer_puerto() if puerto is None else int(puerto)
    try:
        httpd, puerta = crear_servidor(despertador, puerto, disp, host)
    except Exception as e:
        despertador.log('botón web: no pude abrir el puerto %s (%s)' % (puerto, type(e).__name__))
        return None
    httpd.puerta = puerta
    h = threading.Thread(target=httpd.serve_forever, name='claude-despertador-web', daemon=True)
    h.start()
    despertador.log('botón web: escuchando en el puerto %d' % httpd.server_address[1])
    return httpd


# ------------------------------------------------------------------ arranque
def main():
    candado = tomar_candado()
    if candado is None:
        log('ya hay otro Despertador Claude corriendo; salgo')
        return
    try:
        d = Despertador()
        try:
            iniciar_servidor(d)
        except Exception as e:
            d.log('botón web: falló al arrancar (%s)' % type(e).__name__)
        d.bucle()
    finally:
        try:
            candado.close()
        except Exception:
            pass


if __name__ == '__main__':
    main()
