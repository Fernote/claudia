"""Host de mensajería nativa (native messaging) de Claudia para Brave.

Brave lo abre solo (registro HKCU\\Software\\BraveSoftware\\Brave-Browser\\NativeMessagingHosts\\com.claudia.asistente ->
com.claudia.asistente.json -> claude_host.bat) cuando la extensión privada de Claudia (brave_claudia\\) se conecta, y lo cierra
cuando Brave se cierra. Solo la extensión con el ID de allowed_origins puede abrirlo.

Hace de puente: Claudia (brave_ext.py, pc_cli.py) se conecta por un PIPE CON NOMBRE de Windows (sin puertos de red)
y debe probar que conoce la clave secreta brave_clave.bin (desafío HMAC de multiprocessing.connection); si no, se
corta. Los mensajes son JSON (nunca pickle). Solo pasan las acciones de la lista ACCIONES. La guardia (niveles y
confirmaciones) está en Claudia; la extensión vuelve a revisar lo prohibido.
Registro corto (sin el texto de las páginas): tmp\\brave_host.log.
"""
import getpass
import json
import os
import re
import struct
import sys
import threading
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(AQUI)
CLAVE = os.path.join(BASE, 'brave_clave.bin')
LOG = os.path.join(BASE, 'tmp', 'brave_host.log')
ID_EXTENSION = 'cbfdgbinejbpodbkncajenkanjjjlodo'
ACCIONES = {'ping', 'estado', 'pestanas', 'navegar', 'historial', 'leer', 'buscar', 'ubicar', 'actuar', 'desplazar',
            'video_completa',      # 28-10: pantalla completa del video de la pestaña (sin teclas)
            'video_ir',            # 30-10: llevar el video a un momento (video.currentTime; respaldo de Windows)
            'ytm_playlists',       # 28-10: leer (solo leer) los nombres de tus playlists de YouTube Music
            'recargar_extension',  # 28-10 (sin consola): la extensión se recarga sola (chrome.runtime.reload)
            'encontrar_sonar',     # 28-10: "perdí mi celular" = hacerlo sonar (Encontrar mi dispositivo, fijo)
            'concentracion',       # 29-10: modo concentración (tapa pestañas de sitios que distraen; no cierra)
            'reunion_unirse',      # 30-10: unirse a Meet/Teams con micrófono y cámara apagados (solo esas direcciones)
            'unirse_reunion_silenciado',  # 16-11: con el "sí" a "¿Nos unimos?": entra en ESA pestaña, mic/cám apagados
            'subtitulo',           # 12-11: SOLO LECTURA del subtítulo visible del video (frases del anime)
            'yt_videos',           # 01-12: SOLO LECTURA de los videos que se ven en la pestaña activa de YouTube
            'mover_pestana',       # 16-11: llevar una pestaña a otra pantalla (chrome.tabs/windows, sin teclas)
            'carro_agregar',       # 02-12: compra por voz (opción B): abrir ficha, revisar y SOLO "Agregar al carro"
            'streaming',           # 02-12: series en Crunchyroll/Netflix/Disney+/Paramount+/Max (ir, leer, play)
            'video_control'}       # 02-12: pausa/play/saltar intro/siguiente capítulo... del video de esos sitios
MAX_ESPERA = 30


def nombre_pipe():
    return os.environ.get('CLAUDIA_BRAVE_PIPE') or r'\\.\pipe\claudia_brave_' + re.sub(r'\W', '', getpass.getuser().lower())


def clave():
    # 25-11: cifrada con DPAPI (secretos.py en la carpeta de Claudia; -B = sin __pycache__); si no, el claro de antes
    sys.dont_write_bytecode = True
    if BASE not in sys.path:
        sys.path.insert(0, BASE)
    import secretos
    try:
        k = secretos.leer_bytes(CLAVE)
        if k and len(k) >= 32:
            return k
    except secretos.SecretoIlegible:
        log('la clave de Brave existe pero no se pudo descifrar')
        raise OSError('clave ilegible')                  # no se pisa
    except OSError:
        pass
    k = os.urandom(32)
    secretos.escribir_bytes(CLAVE, k)
    return k


def log(texto):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        if os.path.exists(LOG) and os.path.getsize(LOG) > 256 * 1024:
            os.replace(LOG, LOG + '.1')
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write('%s [%d] %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), os.getpid(), texto))
    except OSError:
        pass


_salida = threading.Lock()
_numero = threading.Lock()
_pendientes = {}
_estado = {'version': None, 'n': 0}


def a_extension(obj):
    datos = json.dumps(obj, ensure_ascii=False).encode('utf-8')
    with _salida:
        sys.stdout.buffer.write(struct.pack('<I', len(datos)) + datos)
        sys.stdout.buffer.flush()


def leer_extension():
    entrada = sys.stdin.buffer
    while True:
        cab = entrada.read(4)
        if len(cab) < 4:
            log('Brave cerró la conexión: salgo')
            os._exit(0)
        n = struct.unpack('<I', cab)[0]
        try:
            msg = json.loads(entrada.read(n).decode('utf-8'))
        except ValueError:
            continue
        if not isinstance(msg, dict):        # 26-11: un mensaje que no es objeto ya no cae el hilo principal
            continue
        if msg.get('tipo') == 'hola':
            _estado['version'] = msg.get('version')
            log('extensión conectada (versión %s)' % msg.get('version'))
        elif msg.get('tipo') == 'respuesta':
            p = _pendientes.get(msg.get('id'))
            if p:
                p[1] = msg
                p[0].set()


def pedir_extension(accion, datos, espera):
    with _numero:                            # 26-11: dos conexiones a la vez podían sacar el mismo número de pedido
        _estado['n'] += 1
        ident = '%d-%d' % (os.getpid(), _estado['n'])
    ev = threading.Event()
    _pendientes[ident] = [ev, None]
    try:
        a_extension({'tipo': 'pedido', 'id': ident, 'accion': accion, 'datos': datos})
        if not ev.wait(espera):
            return {'ok': False, 'error': 'sin_respuesta'}
        r = dict(_pendientes[ident][1] or {})
        r.pop('tipo', None)
        r.pop('id', None)
        return r
    finally:
        _pendientes.pop(ident, None)


def atender(con):
    try:
        while True:
            try:
                crudo = con.recv_bytes(1_000_000)
            except (EOFError, OSError):
                return
            try:
                pedido = json.loads(crudo.decode('utf-8'))
                accion = str(pedido.get('accion') or '')
                datos = pedido.get('datos') or {}
                espera = min(float(pedido.get('espera') or 10), MAX_ESPERA)
            except (ValueError, AttributeError, TypeError):
                pedido, accion, datos, espera = {}, '', {}, 10
            if accion == 'ping_host':
                r = {'ok': True, 'host': True, 'extension': _estado['version'], 'pid': os.getpid()}
            elif accion not in ACCIONES or not isinstance(datos, dict):
                r = {'ok': False, 'error': 'accion_desconocida'}
            else:
                t0 = time.time()
                r = pedir_extension(accion, datos, espera)
                log('%s %s -> %s (%.2f s)' % (accion, datos.get('que') or datos.get('tipo') or datos.get('dir') or '',
                                              'ok' if r.get('ok') else r.get('error'), time.time() - t0))
            con.send_bytes(json.dumps(r, ensure_ascii=False).encode('utf-8'))
    finally:
        try:
            con.close()
        except OSError:
            pass


def servir():
    from multiprocessing.connection import Listener
    try:
        from multiprocessing import AuthenticationError
    except ImportError:
        AuthenticationError = Exception
    base = nombre_pipe()
    escucha = None
    for k in range(4):                       # si quedó otro host viejo con el nombre, el siguiente (_2, _3, _4)
        nombre = base if k == 0 else '%s_%d' % (base, k + 1)
        try:
            escucha = Listener(nombre, family='AF_PIPE', authkey=clave())
            break
        except OSError:
            continue
    if escucha is None:
        log('no pude abrir el pipe %s: salgo' % base)
        os._exit(1)
    log('escuchando en %s' % nombre)
    while True:
        try:
            con = escucha.accept()
        except AuthenticationError:
            log('conexión RECHAZADA: no tenía la clave')
            continue
        except (OSError, EOFError):
            time.sleep(0.2)
            continue
        threading.Thread(target=atender, args=(con,), daemon=True).start()


def main():
    origen = sys.argv[1] if len(sys.argv) > 1 else ''
    if origen.rstrip('/') != 'chrome-extension://' + ID_EXTENSION:
        log('origen no permitido: %r' % origen[:120])
        return 1
    try:
        import msvcrt
        msvcrt.setmode(sys.stdin.fileno(), os.O_BINARY)
        msvcrt.setmode(sys.stdout.fileno(), os.O_BINARY)
    except Exception:
        pass
    threading.Thread(target=servir, daemon=True).start()
    leer_extension()
    return 0


if __name__ == '__main__':
    sys.exit(main())
