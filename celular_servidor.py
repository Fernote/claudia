"""App de Claudia/Claude para el celular (28-10, LEEME "APP DEL CELULAR"; contrato en informes\\celular_contrato.md).

Servidor HTTP (aiohttp) en un hilo propio que arranca Claudia si config.json "celular" es true, en 0.0.0.0:
"celular_puerto" (5060). Solo acepta conexiones de la red de la casa (192.168.x, 10.x, 172.16-31.x), de Tailscale
(100.64.0.0/10) y del mismo PC; al resto le corta la conexión sin responder.

- Emparejar: Claudia pide un código de 6 dígitos (3 min, 5 intentos) y la app lo manda a POST /emparejar; recibe su
 id y su clave (32 bytes). Los celulares quedan en claves\\celular_dispositivos.json (el guardia prohíbe a Claude
 leerlo). Después la clave NUNCA vuelve a viajar: cada pedido va firmado con HMAC-SHA256 (cabeceras X-Claude-*),
 con la hora (±120 s) y un número al azar que no se puede repetir (10 min).
- Lo que el celular escribe o dice entra a Claudia igual que "Escribirle a Claude" (api.texto); lo que Claude dice se
 publica como eventos (/eventos, espera larga de hasta 25 s) y, si el turno vino del celular, con su audio
 (misma voz, RVC incluido) convertido a OGG Opus (o MP3) con ffmpeg, guardado 10 min para /audio/<id>.
- Imágenes de la chibi: /chibi/estado dice qué cuadros mostrar (rutas relativas a avatar3d\\chibi\\, la app trae
 las mismas en WebP) y /chibi/img/<ruta> las achica (Pillow) como respaldo, en caché en tmp\\celular_chibi\\.
 Nunca nada del modelo 3D (VRM: su licencia prohíbe redistribuirlo).

Este módulo no importa claudia.py: Claudia le pasa un objeto `api` con lo que necesita (ver Servidor).
"""
import asyncio
import base64
import collections
import glob
import hashlib
import hmac
import ipaddress
import json
import os
import random
import re
import secrets
import shutil
import socket
import subprocess
import threading
import time
import uuid

BASE = os.path.dirname(os.path.abspath(__file__))
DISPOSITIVOS = os.path.join(BASE, 'claves', 'celular_dispositivos.json')
TMP = os.path.join(BASE, 'tmp')
TMP_AUDIO = os.path.join(TMP, 'celular_audio')
TMP_CHIBI = os.path.join(TMP, 'celular_chibi')
CHIBI = os.path.join(BASE, 'avatar3d', 'chibi')
VERSION = 25                 # 2 (05-11, app 1.4): GET /trabajo · 3 (11-11, app 1.6): GET /ofertas + actualizar
# 4 (12-11, enlaces_remotos.py): POST /enlace {"url"} = abrir un enlace en el PC
# 5 (13-11): GET /comandos = chuleta de comandos de voz (HTML; ?formato=md)
# 6 (14-11, app 1.8): evento "tele" {accion} + POST /tele/resultado {accion, ok, motivo}
# 7 (15-11 tarde, app 1.11): GET /buzon = botón Buzón (buzon_celular.datos_app) + evento
# "buzon" {id, titulo, n_enlaces}
# 8 (15-11, app 1.12): ventilador por infrarrojo: GET /ventilador, POST /ventilador/orden
# {orden}, POST /ventilador/resultado; eventos "ventilador" {accion, frecuencia, patron,
# veces, pausa_ms, busqueda} y "ventilador_estado" {busqueda}
# 9 (16-11, app 1.13): GET /pc = pestaña PC (resumen_pc: uso, discos/SSD, qué suena,
# volumen, estado de Claudia; solo lectura, 0 tokens)
# + POST /ventilador/guardar {control, origen, fecha, botones, sin_confirmar}: la señal
# del ventilador encontrada DENTRO de la app (búsqueda sin el PC) -> memoria\ventilador_ir.json
# 10 (16-11, app 1.13): "Mis productos" en Ofertas: GET /ofertas trae "productos";
# GET /ofertas/productos y POST /ofertas/productos {accion: agregar|modificar|eliminar|
# buscar, id, nombre, precio_max, categoria, pausado} (mis_productos.py)
# 11 (19-11, app 1.14): Calendario: GET /calendario?desde=AAAA-MM-DD&hasta=AAAA-MM-DD
# (semana.calendario_app, 0 tokens, máx. 62 días) y POST /semana/tarea {id, hecha, fecha}
# (o {id, fecha, mover: true}); evento "calendario" {desde, hasta, titulo}
# 12 (21-11, app 1.17): resumen de una reunión del calendario como en la ventana del PC
# (reunion_resumen.py): GET /calendario/reunion?fecha=&id= (0 tokens) y "Preparar con
# más detalle": POST /calendario/reunion/detalle {fecha, id} (1 Haiku, su tope
# calendario_detalle_max_dia; corre aparte y responde "preparando") + GET
# /calendario/reunion/detalle?id= (estado) + evento "calendario_reunion" {id, estado}
# 13 (28-11, app 1.23): tarjeta Aire (aire_celular.py): GET /aire (estado; lee el aparato
# a lo más cada 15 s) y POST /aire/orden {orden: prender|apagar|temp|modo|velocidad|
# apagar_en|quitar_timer|noche|auto, valor}; lo que no cambiaría nada no se manda
# (29-11: + orden "rapido" = Enfriar rápido, valor = minutos opcional; sin botón aún)
# 14 (29-11, app 1.24): Consolas de Claude Code (consolas_celular.py): GET /consolas,
# GET /consolas/ver?id=&desde=, GET /consolas/pantalla?id=, GET /consolas/foto?id=,
# POST /consolas/escribir {id, texto, modo: teclado|mensaje}, POST /consolas/tecla
# {id, tecla}; api.consolas_cfg() da los ajustes (sin ella = 404 "reinícialo")
# 15 (30-11, app 1.25): GET /consolas/estado?id= (pestaña "📋 Estado": consolas_celular.
# estado) + GET /consolas trae huella_entrar (sin huella al entrar por defecto)
# 16 (30-11, app 1.27): GET /consolas/proyectos y POST /consolas/abrir {proyecto}
# ("➕ Abrir consola": consolas_celular.proyectos_abrir/abrir; solo nombres de la lista)
# 17 (30-11, app 1.28): colores de la consola: GET /consolas/pantalla trae además `tramos`
# (por línea [[texto, fg, bg]], índices ANSI 0-15, paleta Campbell) y GET /consolas/ver
# trae `estados` {u: ok|error} + `nombre`/`estado` en los items de herramienta
# 18 (02-12, app 1.30): preguntas con opciones (AskUserQuestion) en GET /consolas/ver:
# items tipo "pregunta" (+ `preguntas` [{pregunta, encabezado, multi, opciones}]) y
# "respuesta", `pregunta_abierta` (u de la que espera); POST /consolas/tecla + espacio
# 19 (02-12, app 1.31): temporizador del aire: GET /aire (y el `estado` de POST /aire/orden)
# trae además `apagar_a` (epoch), `apagar_hora` "HH:MM", `timer_min`/`timer_max`
# (aire_celular.py); el PC quita el temporizador si apagan el aire a mano antes
# 20 (02-12 tarde, app 1.32): GET /aire trae `timer_al_apagar` ("avisar"|"apagar"|"nada",
# config `aire_timer_al_apagar`): el temporizador lo cumple el PC (el aire no tiene uno
# propio por wifi); la app explica qué pasa si se apaga el PC
# 21 (02-12, app 1.33): HUELLA del celular para lo muy delicado (huella_celular.py): evento
# "huella_desafio" {id, clase, accion, monto, vence, vigencia}; GET /huella (estado de
# este celular), GET /huella/pendiente, POST /huella/registrar {llave, prueba} (solo
# desde la casa, se confirma en el PC), POST /huella/responder {id, ok, firma, accion,
# monto}, POST /huella/borrar; evento "huella_registrada" {disp}
# 22 (02-12, app 1.34): TECLADO Y MOUSE desde el celular (control_remoto.py): GET /control
# (estado), POST /control/abrir (huella registrada = desafío de huella "control"; si no,
# huella/PIN de la app y solo desde la casa), POST /control/cerrar, GET /control/ws
# (WebSocket firmado en el saludo; mensajes m/c/r/t/k/x/p/fin). Sin juego abierto.
# 23 (02-12 noche, app 1.35): /control/ws manda ping cada 15 s (la app da por muerta la
# conexión a los 40 s sin nada) y "casa reciente": un pedido firmado que llega por
# Tailscale cuenta como "de la casa" si ESE celular se vio por el Wi-Fi de la casa hace
# menos de CASA_RECIENTE_S (Tailscale "siempre activa" en Android hace que la app salga
# a ratos por Tailscale estando en la casa). Se usa en /huella/registrar y /control*.
# 24 (04-12, app 1.36): pestaña DIETA (dieta.py): GET /dieta (solo lee: calorías de hoy,
# meta, comidas, últimos 7 días, plan guardado y peso; con `dieta_activa` false solo
# {activa: false, mensaje}) y POST /dieta/anotar {texto} (lo ÚNICO que escribe: una
# comida en memoria\dieta\diario.json; apagada = 409 sin guardar nada)
# 25 (09-12, app 1.38): PASAR ARCHIVOS (archivos_celular.py, `celular_archivos`):
# GET /archivos (lista de ~\Downloads\Para el celular + si hace falta huella),
# POST /archivos/permiso (fuera de casa: desafío de huella "archivos" = pase de 10 min),
# POST /archivos/subir?nombre= (cuerpo = el archivo; se guarda en ~\Downloads\Del
# celular sin pisar), GET /archivos/bajar?nombre= (solo de "Para el celular"). Tope
# `celular_archivos_max_mb`; el resto de las rutas sigue con el tope de VOZ_MAX_BYTES.
COMANDOS_HTML = os.path.join(BASE, 'informes', 'comandos_de_voz.html')    # 13-11: herramientas\chuleta_comandos.py
COMANDOS_MD = os.path.join(BASE, 'informes', 'comandos_de_voz.md')
OFERTAS_CATEGORIAS = ('aires', 'pc', 'steam')
# 11-11: espera mínima entre dos "Actualizar" de la misma categoría. Aires usa Haiku (gasta): 10 min; el resto
# (SoloTodo, Steam/Epic) no gasta tokens pero tampoco conviene martillar las páginas: 2 min.
OFERTAS_ESPERA_S = {'aires': 600, 'pc': 120, 'steam': 120}
OFERTAS_MAX_S = 600           # si una actualización se cuelga, a los 10 min deja de marcarse "actualizando"

REDES = [ipaddress.ip_network(r) for r in ('192.168.0.0/16', '10.0.0.0/8', '172.16.0.0/12', '100.64.0.0/10')]
TAILSCALE = ipaddress.ip_network('100.64.0.0/10')

CODIGO_SEG = 180              # el código de emparejar vale 3 minutos
CODIGO_INTENTOS = 5           # después se cierra la ventana
RELOJ_MAX = 120               # s de diferencia aceptada entre el reloj del celular y el del PC
NONCE_SEG = 600               # nonces recordados 10 min
CASA_RECIENTE_S = 600         # 02-12 (VERSION 23): visto por el Wi-Fi de la casa hace < 10 min = sigue en la casa
WS_PING_S = 15                # 02-12 (VERSION 23): ping del WebSocket de teclado y mouse (la app corta a los 40 s)
AUDIO_SEG = 600               # audios de Claude guardados 10 min
ESPERA_EVENTOS = 25           # espera larga de /eventos
EVENTOS_MAX = 400
ESCUCHA_SEG = 40              # un celular "escucha" si pidió /eventos hace menos de esto (o está esperando ahora)
VOZ_MAX_BYTES = 2 * 1024 * 1024
EMPAREJAR_MAX_BYTES = 4096                  # /emparejar no lleva firma: solo un código y un nombre
VOZ_MAX_SEG = 30
TEXTO_MAX = 2000
CHIBI_W, CHIBI_W_MAX = 360, 512
ARCHIVOS_TOPE_BYTES = 2048 * 1024 * 1024   # 09-12 (VERSION 25): techo duro del cuerpo de /archivos/subir
ARCHIVOS_PASE_S = 600                      # fuera de casa: la huella vale 10 min para mandar y bajar archivos
CONSOLAS_PASE_S = 600                      # 14-12: la clave del celular levanta 10 min los límites de las consolas
CONSOLAS_INTENTOS = 5                      # 14-12: 5 claves incorrectas seguidas por celular = bloqueo
CONSOLAS_BLOQUEO_S = 900                   # 14-12: el bloqueo por clave dura 15 min
TIPOS_VOZ = ('audio/ogg', 'audio/opus', 'audio/mp4', 'audio/aac', 'audio/m4a', 'audio/x-m4a', 'audio/mpeg',
             'audio/webm', 'audio/3gpp', 'audio/amr', 'audio/wav', 'audio/x-wav', 'application/octet-stream')


def _nada(*a, **k):
    pass


# ----------------------------------------------------------------- redes permitidas
def red_permitida(ip):
    """True si la dirección es de la casa (privada), de Tailscale o del mismo PC. Lo demás se rechaza."""
    try:
        d = ipaddress.ip_address(str(ip or '').split('%')[0])
    except ValueError:
        return False
    if d.version == 6 and d.ipv4_mapped is not None:
        d = d.ipv4_mapped
    if d.is_loopback:
        return True
    if d.version != 4:
        return False
    return any(d in r for r in REDES)


def en_casa(ip):
    """02-12 (huella): True si el pedido viene de la red de la CASA (o del mismo PC), no de Tailscale ni de afuera."""
    try:
        d = ipaddress.ip_address(str(ip or '').split('%')[0])
    except ValueError:
        return False
    if d.version == 6 and d.ipv4_mapped is not None:
        d = d.ipv4_mapped
    if d.is_loopback:
        return True
    return d.version == 4 and d not in TAILSCALE and red_permitida(str(d))


def _leer_bytes(ruta):
    """13-11 (GET /comandos): lee un archivo fijo entero."""
    with open(ruta, 'rb') as f:
        return f.read()


def en_casa_o_reciente(ip, visto_casa_t, ahora=None, ventana=None):
    """02-12 (VERSION 23): en_casa(ip), o un pedido por TAILSCALE de un celular que se vio por el Wi-Fi de la casa
 hace menos de `ventana` s (visto_casa_t = hora de esa última vez, o None). Tailscale "VPN siempre activa" en Android
 hace que la app salga a ratos por Tailscale estando en la casa. Solo Tailscale (nunca otra red) y solo para el
 MISMO celular ya autenticado con su firma: no debilita la firma, el desafío ni la huella."""
    if en_casa(ip):
        return True
    if not visto_casa_t:
        return False
    try:
        d = ipaddress.ip_address(str(ip or '').split('%')[0])
    except ValueError:
        return False
    if d.version == 6 and d.ipv4_mapped is not None:
        d = d.ipv4_mapped
    if d.version != 4 or d not in TAILSCALE:
        return False
    ahora = time.time() if ahora is None else ahora
    return 0 <= ahora - visto_casa_t < (CASA_RECIENTE_S if ventana is None else ventana)


def direcciones_locales(puerto):
    """Direcciones de este PC por las que el celular puede llegar: primero la de la casa, después la de Tailscale."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:                                     # la interfaz que sale a internet (sin mandar nada)
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('192.168.1.1', 9))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    casa, ts = [], []
    for ip in sorted(ips):
        try:
            d = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if d in TAILSCALE:
            ts.append(ip)
        elif not d.is_loopback and red_permitida(ip) and not ip.startswith('169.254.'):
            casa.append(ip)
    casa.sort(key=lambda x: (not x.startswith('192.168.'), x))     # la del Wi-Fi de la casa primero
    return ['%s:%d' % (ip, puerto) for ip in casa + ts]


# ----------------------------------------------------------------- firma
def firma(clave, metodo, ruta, t, n, cuerpo):
    """hex(HMAC-SHA256(clave, METODO \\n RUTA_CON_QUERY \\n T \\n N \\n hex(SHA256(cuerpo)))) (ver contrato)."""
    msg = '%s\n%s\n%s\n%s\n%s' % (metodo.upper(), ruta, t, n, hashlib.sha256(cuerpo or b'').hexdigest())
    return hmac.new(clave, msg.encode('utf-8'), hashlib.sha256).hexdigest()


def prueba_hola(clave, n, nombre_pc, dirs):
    """Prueba de que la respuesta de /hola es de este PC: hex(HMAC-SHA256(clave, "hola\\n" N "\\n" nombre_pc
 "\\n" direcciones unidas con ",")). N = el nonce X-Claude-N que mandó el celular (ver contrato)."""
    msg = 'hola\n%s\n%s\n%s' % (n, nombre_pc, ','.join(dirs))
    return hmac.new(clave, msg.encode('utf-8'), hashlib.sha256).hexdigest()


def cabeceras_firmadas(id_disp, clave_b64, metodo, ruta, cuerpo=b'', t=None, n=None):
    """Para las pruebas y emparejar_adb.py: las cabeceras que manda la app."""
    t = str(int(time.time()) if t is None else t)
    n = n or secrets.token_hex(8)
    clave = base64.b64decode(clave_b64)
    return {'X-Claude-Id': id_disp, 'X-Claude-T': t, 'X-Claude-N': n,
            'X-Claude-Firma': firma(clave, metodo, ruta, t, n, cuerpo)}


# ----------------------------------------------------------------- celulares emparejados
class Dispositivos:
    """claves\\celular_dispositivos.json: [{"id", "nombre", "clave" (base64), "fecha"}]."""

    def __init__(self, ruta=DISPOSITIVOS):
        self.ruta = ruta
        self.lock = threading.Lock()

    def _leer(self):
        import secretos                  # 25-11: cifrado con DPAPI (celular_dispositivos.json.dpapi) o en claro
        try:
            d = secretos.leer_json(self.ruta)
            return [x for x in d if isinstance(x, dict) and x.get('id') and x.get('clave')] if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def _escribir(self, lista):
        import secretos
        secretos.escribir_json(self.ruta, lista, ensure_ascii=False, indent=1)

    def lista(self):
        with self.lock:
            return [{'id': x['id'], 'nombre': x.get('nombre', ''), 'fecha': x.get('fecha', '')} for x in self._leer()]

    def crear(self, nombre):
        nombre = re.sub(r'[\x00-\x1f\x7f]', '', str(nombre or 'Celular'))[:40].strip() or 'Celular'
        d = {'id': secrets.token_hex(8), 'nombre': nombre, 'clave': base64.b64encode(os.urandom(32)).decode('ascii'),
             'fecha': time.strftime('%Y-%m-%d %H:%M')}
        with self.lock:
            lista = self._leer()
            lista.append(d)
            self._escribir(lista[-10:])          # como mucho 10 celulares
        return d

    def clave(self, id_disp):
        with self.lock:
            for x in self._leer():
                if x['id'] == id_disp:
                    try:
                        return base64.b64decode(x['clave']), x.get('nombre', '')
                    except ValueError:
                        return None, ''
        return None, ''

    def borrar(self, id_disp=None):
        """Borra uno (o todos con None). Devuelve cuántos borró."""
        with self.lock:
            lista = self._leer()
            queda = [x for x in lista if id_disp is not None and x['id'] != id_disp]
            self._escribir(queda)
            return len(lista) - len(queda)


# ----------------------------------------------------------------- eventos
class Eventos:
    def __init__(self, maximo=EVENTOS_MAX):
        self.lock = threading.Lock()
        self.lista = collections.deque(maxlen=maximo)
        self.n = 0

    def publicar(self, tipo, **datos):
        with self.lock:
            self.n += 1
            ev = dict(datos, n=self.n, t=round(time.time(), 3), tipo=tipo)
            self.lista.append(ev)
            return self.n

    def desde(self, n):
        """(ultimo, eventos con n > N, viejo): viejo=True si N es 0 o ya no hay eventos tan antiguos."""
        with self.lock:
            ultimo = self.n
            primero = self.lista[0]['n'] if self.lista else ultimo + 1
            if n <= 0 or n < primero - 1 or n > ultimo:
                return ultimo, [], True
            return ultimo, [e for e in self.lista if e['n'] > n], False


# ----------------------------------------------------------------- audio (ffmpeg)
def buscar_ffmpeg():
    """El ffmpeg de imageio-ffmpeg que trae rvc\\venv (el que usa cantar.py), o uno del PATH."""
    for patron in (os.path.join(BASE, 'rvc', 'venv', 'Lib', 'site-packages', 'imageio_ffmpeg', 'binaries', 'ffmpeg*.exe'),
                   os.path.join(BASE, 'venv', 'Lib', 'site-packages', 'imageio_ffmpeg', 'binaries', 'ffmpeg*.exe')):
        for r in sorted(glob.glob(patron)):
            return r
    return shutil.which('ffmpeg')


def _correr(args, entrada=None, tope=60):
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    p = subprocess.run(args, input=entrada, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=tope,
                       creationflags=flags)
    return p.returncode, p.stdout, p.stderr


def convertir_audio(ffmpeg, origen, destino_sin_ext, musica=False):
    """wav/mp3 de la voz de Claude -> OGG Opus 24 kbps (o MP3 si falla). Devuelve (ruta, tipo) o (None, None).
 30-11 (_antes_memes_celular): `musica` True (memes) = Opus 64 kbps estéreo en modo música (24k voip suena mal)."""
    if ffmpeg:
        ogg = destino_sin_ext + '.ogg'
        calidad = ['-ac', '2', '-c:a', 'libopus', '-b:a', '64k', '-application', 'audio'] if musica else \
            ['-ac', '1', '-c:a', 'libopus', '-b:a', '24k', '-application', 'voip']
        c, _, _ = _correr([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', origen] + calidad + [ogg])
        if c == 0 and os.path.exists(ogg) and os.path.getsize(ogg) > 0:
            return ogg, 'audio/ogg'
        mp3 = destino_sin_ext + '.mp3'
        c, _, _ = _correr([ffmpeg, '-hide_banner', '-loglevel', 'error', '-y', '-i', origen, '-ac', '1',
                           '-c:a', 'libmp3lame', '-b:a', '48k', mp3])
        if c == 0 and os.path.exists(mp3) and os.path.getsize(mp3) > 0:
            return mp3, 'audio/mpeg'
    if origen.lower().endswith('.mp3'):          # sin ffmpeg: el mp3 de edge-tts sirve tal cual
        mp3 = destino_sin_ext + '.mp3'
        shutil.copyfile(origen, mp3)
        return mp3, 'audio/mpeg'
    return None, None


def decodificar_voz(ffmpeg, datos, max_seg=VOZ_MAX_SEG):
    """Audio del celular (OGG Opus / AAC) -> muestras float32 a 16 kHz mono (lo que usa Whisper), máx. max_seg s."""
    import numpy as np
    if not ffmpeg:
        raise RuntimeError('no hay ffmpeg para leer el audio')
    os.makedirs(TMP_AUDIO, exist_ok=True)
    entrada = os.path.join(TMP_AUDIO, 'voz_%s.bin' % uuid.uuid4().hex)
    try:
        with open(entrada, 'wb') as f:           # por archivo (el MP4 necesita poder saltar dentro del archivo)
            f.write(datos)
        c, out, err = _correr([ffmpeg, '-hide_banner', '-loglevel', 'error', '-i', entrada, '-t', str(max_seg),
                               '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], tope=40)
    finally:
        try:
            os.remove(entrada)
        except OSError:
            pass
    if c != 0:
        raise RuntimeError('no pude leer el audio (%s)' % err.decode('utf-8', 'replace')[-160:].strip())
    return np.frombuffer(out, dtype=np.float32).copy()


# ----------------------------------------------------------------- chibi: qué cuadros mostrar
ARCHIVOS = {'reposo': '00_reposo.png', 'escuchando': '01_escuchando.png', 'pensando': '02_pensando.png',
            'procesando': '03_procesando.png', 'buscando': '04_buscando.png', 'leyendo': '05_leyendo.png',
            'entendi': '06_entendi.png', 'duda': '07_duda.png', 'error': '08_error.png',
            'confirmar': '09_confirmar.png', 'hablando': '10_hablando.png', 'sentada': '11_sentada.png'}
EMOCIONES_DISFRAZ = ('feliz', 'sorpresa', 'triste', 'enojada', 'relajada')
CICLO_DORMIR = (1, 2, 3, 2, 4, 2)
_lista_chibi = {'t': 0.0, 'archivos': frozenset()}


def archivos_chibi(forzar=False):
    """Rutas relativas (con /) de todos los PNG de avatar3d\\chibi\\ (sin originales\\), revisadas cada 60 s."""
    if not forzar and time.time() - _lista_chibi['t'] < 60:
        return _lista_chibi['archivos']
    out = set()
    for raiz, dirs, archivos in os.walk(CHIBI):
        dirs[:] = [d for d in dirs if d.lower() not in ('originales',)]
        for a in archivos:
            if a.lower().endswith('.png'):
                out.add(os.path.relpath(os.path.join(raiz, a), CHIBI).replace('\\', '/'))
    _lista_chibi.update(t=time.time(), archivos=frozenset(out))
    return _lista_chibi['archivos']


def _de(archivos, carpeta, clave):
    """<carpeta>/<clave>.png y <carpeta>/<clave>_N.png, ordenados."""
    pre = (carpeta + '/') if carpeta else ''
    pat = re.compile('^' + re.escape(pre) + re.escape(clave) + r'(?:_\d+)?\.png$', re.I)
    return sorted(a for a in archivos if pat.match(a))


def _carpeta(archivos, carpeta):
    pre = carpeta.rstrip('/') + '/'
    return sorted(a for a in archivos if a.startswith(pre) and '/' not in a[len(pre):])


def expresion_de(e):
    """Estado de Claudia -> expresión de la chibi (como expresion() de chibi.js, sin los tiempos finos)."""
    fase = e.get('fase') or 'esperando'
    ev = e.get('evento') or ''
    hace = time.time() - float(e.get('t_evento') or 0)
    if e.get('espera') and fase == 'esperando':
        return 'durmiendo'
    if fase == 'cantando':
        return 'cantando'
    if ev in ('duda', 'error') and hace < 3:
        return ev
    if ev in ('gracias', 'entendi', 'listo') and hace < 2.2:
        return 'entendi'
    if fase == 'hablando':
        return 'hablando'
    if fase == 'escuchando':
        return 'escuchando'
    if fase in ('pensando', 'cargando'):
        if ev in ('buscando', 'leyendo', 'procesando') and hace < 30:
            return ev
        return 'procesando' if fase == 'cargando' else 'pensando'
    if ev == 'confirmar' and hace < 30:
        return 'confirmar'
    return 'reposo'


def _existe(a, carpeta):
    pre = carpeta.rstrip('/') + '/'
    return any(x.startswith(pre) for x in a)


def _cuadros_d(a, capas, expr, emocion, listo, sin_voz=False):
    """Personajes y disfraces con los nombres de la CLAUDE (reposo, escuchando, hablando_1, feliz_1, cierrahabla...).
 `capas` = carpetas de arriba hacia abajo (p. ej. ['claude/playa', 'claude/tsundere', 'claude']): cada expresión sale
 de la primera capa que la trae (como mezclarSet de chibi.js); lo que ninguna trae = el reposo de la primera que lo tenga."""
    capas = [c for c in capas if c]
    reposo = next((_de(a, c, 'reposo')[:1] for c in capas if _de(a, c, 'reposo')), [])
    if expr == 'durmiendo':
        for c in capas:
            if c + '/durmiendo/01.png' in a:
                return listo(['%s/durmiendo/%02d.png' % (c, i) for i in CICLO_DORMIR], 0.6)
        return listo(next((_de(a, c, 'sentada')[:1] for c in capas if _de(a, c, 'sentada')), []) or reposo, 1)
    if expr == 'cantando':
        for c in (capas if sin_voz else []):     # 03-12: solo música (intro, pausas) = esperando\ (sin micrófono)
            esp = _carpeta(a, c + '/esperando')
            if esp:
                return listo(esp, 0.5)
        for c in capas:
            canto = _carpeta(a, c + '/cantando')
            if canto:
                return listo(canto, 1)
        expr = 'hablando'
    if expr == 'hablando':
        claves = ([emocion] if emocion else []) + ['hablando', 'abiertahabla', 'cierrahabla']
    else:
        claves = {'buscando': ['buscando', 'procesando'], 'leyendo': ['leyendo', 'procesando'],
                  'procesando': ['procesando', 'pensando']}.get(expr, [expr])
    for c in capas:
        for k in claves:
            lista = _de(a, c, k)
            if lista:
                if expr == 'hablando':
                    return listo(lista, 0.5)
                return listo(lista[:1] if expr == 'reposo' else lista, 1 if len(lista) > 1 else 0)
    return listo(reposo, 0)


DISFRACES_CLAUDE = {'bruja': 'halloween', 'disfraz': 'disfraz', 'navidad': 'navidad',
                  'playa': 'playa', 'invierno': 'invierno', 'pijama': 'pijama', 'uniforme': 'uniforme'}
DISFRAZ_NOMBRES_D = ('playa', 'invierno', 'pijama', 'uniforme')       # traen nombres de Claude (chibi.js)
DISFRACES_CLAUDE = ('navidad', 'playa', 'invierno', 'pijama', 'uniforme', 'bruja', 'disfraz')   # 26-11 (1.22): + bruja, disfraz
PERS_CLAUDE = ('tsundere', 'yandere', 'sensei', 'kuudere', 'genki', 'mayordoma')    # + brujita (con el disfraz de bruja)
PERS_CLAUDE = ('tsundere', 'yandere', 'brujita', 'sensei', 'kuudere', 'genki', 'mayordoma')
OTROS_PJ = ('claude', 'claude', 'claude', 'claude', 'claude')     # 24-11 (_antes_claude_pj): + Claude; 25-11: + Claude
PERS_PJ = ('tsundere', 'sensei', 'yandere', 'genki', 'kuudere', 'mayordoma', 'brujita')    # 24-11: brujita (Claude)
DISFRACES_PJ = ('playa', 'navidad', 'bruja', 'invierno', 'pijama', 'uniforme', 'disfraz', 'panadera',
                'astronoma')   # 24-11: Claude; 25-11 noche: astrónoma de Claude (la APK aún no la trae: solo anotado)


MEME_FPS_CEL = 10          # 25-11 (app 1.19, _antes_app119): cuadros por segundo del meme en el celular
MEME_ADELANTO_S = 0.6      # lo que tarda en llegar la orden + la primera imagen al celular


def _sec_meme(pj):
    """secuencia.json del meme (lalapipi.secuencia_video); None si falta."""
    try:
        lalapipi = None
        return lalapipi.secuencia_video(pj)
    except Exception:
        return None


def cuadros_meme(a, lpp, ahora=None):
    """25-11 (app 1.19): "La La La Pi Pi Pi" en el celular. `lpp` = {"quien": claude|claude|duo, "pos", "t"} (lo que manda
 claudia.celular_estado_vivo mientras suena el meme). Devuelve (cuadros, cuadros_duo) desde AHORA hasta el final,
 a MEME_FPS_CEL, siguiendo la secuencia del video cuadro a cuadro (chibi\\lalapipi_meme\\ y claude\\lalapipi_meme\\).
 Los cuadros del meme nunca van en la APK: el celular los pide al PC por /chibi/img (uso personal)."""
    quien = str(lpp.get('quien') or 'claude')
    try:
        pos = float(lpp.get('pos') or 0) + max(0.0, (time.time() if ahora is None else ahora) - float(lpp.get('t') or 0))
    except (TypeError, ValueError):
        return [], []
    pos += MEME_ADELANTO_S

    def lista(pj):
        v = _sec_meme(pj)
        carpeta = 'claude/lalapipi_meme/' if pj == 'claude' else 'lalapipi_meme/'
        if not v or not v.get('secuencia'):
            return []
        sec = v['secuencia']
        fps, desf = float(v.get('fps') or 30), float(v.get('desfase') or 0)
        fin = int(v.get('total') or 0) or (sec[-1][0] + 1)
        out, i = [], 0
        for k in range(int(40 * MEME_FPS_CEL)):          # tope 40 s
            cuadro = int((pos + k / MEME_FPS_CEL + desf) * fps)
            if cuadro >= fin:
                break
            while i + 1 < len(sec) and sec[i + 1][0] <= cuadro:
                i += 1
            ruta = carpeta + sec[i][1] + '.png'
            if ruta in a:
                out.append(ruta)
            elif out:
                out.append(out[-1])
        return out

    if quien == 'duo':
        m, t = lista('claude'), lista('claude')
        n = min(len(m), len(t))
        return (m[:n], t[:n]) if n else (m or t, [])
    return lista('claude' if quien == 'claude' else 'claude'), []


def cuadros_meme_nuevo(a, mn, ahora=None):
    """26-11 (app 1.22, _antes_app122): memes nuevos (memes.py: beam, mesmerizer, leekspin, baguette, popipo, escenas...)
 en el celular. `mn` = {"clave", "pos", "t", "meme", "centro", "lado", "dur", "pasos", "pasos_lado"} (lo que manda
 claudia.celular_estado_vivo mientras suena). Los pasos son [inicio, fin, [cuadros], fps] (fps 0 = quieto) del guion
 sonidos\\memes\\memes_tiempos.json; las imágenes son chibi\\memes\\<meme>\\<pj>\\NN.png (nunca en la APK).
 Devuelve (cuadros, cuadros_duo) desde AHORA hasta el final, a MEME_FPS_CEL. Sin efectos (rayo, brillos): solo cuadros."""
    try:
        pos = float(mn.get('pos') or 0) + max(0.0, (time.time() if ahora is None else ahora) - float(mn.get('t') or 0))
        dur = float(mn.get('dur') or 0)
    except (TypeError, ValueError):
        return [], []
    pos += MEME_ADELANTO_S
    meme = re.sub(r'[^a-z0-9_]', '', str(mn.get('meme') or ''))
    if not meme or dur <= 0:
        return [], []

    def lista(pj, pasos):
        pj = re.sub(r'[^a-z]', '', str(pj or ''))
        if not pj or not isinstance(pasos, list) or not pasos:
            return []
        out = []
        for k in range(int(min(dur, 40) * MEME_FPS_CEL)):     # tope 40 s
            t = pos + k / MEME_FPS_CEL
            if t >= dur:
                break
            paso = next((p for p in pasos if isinstance(p, (list, tuple)) and len(p) >= 3
                         and float(p[0]) <= t < float(p[1])), None)
            if paso is None:
                paso = next((p for p in reversed(pasos) if isinstance(p, (list, tuple)) and len(p) >= 3
                             and float(p[1]) <= t), None)
            if paso is None or not paso[2]:
                if out:
                    out.append(out[-1])
                continue
            cs = list(paso[2])
            fps = float(paso[3]) if len(paso) > 3 and paso[3] else 0.0
            n = int((t - float(paso[0])) * fps) % len(cs) if fps > 0 else 0
            try:
                ruta = 'memes/%s/%s/%02d.png' % (meme, pj, int(cs[n]))
            except (TypeError, ValueError):
                continue
            # 26-11 noche (_antes_suite_noche): 5.º dato del paso = cuadros de respaldo (los 01..10 de siempre) mientras
            # no existan los nuevos (11..20); igual que pasoEn/cuadroEn de avatar3d\meme_chibi.js
            resp = paso[4] if len(paso) > 4 and isinstance(paso[4], (list, tuple)) and paso[4] else None
            if ruta not in a and resp:
                try:
                    ruta = 'memes/%s/%s/%02d.png' % (meme, pj, int(resp[n % len(resp)]))
                except (TypeError, ValueError):
                    pass
            if ruta in a:
                out.append(ruta)
            elif out:
                out.append(out[-1])
        return out

    m = lista(mn.get('centro') or 'claude', mn.get('pasos'))
    lado = lista(mn.get('lado'), mn.get('pasos_lado')) if mn.get('lado') else []
    if m and lado:
        n = min(len(m), len(lado))
        return m[:n], lado[:n]
    return m, []


def cuadros_chibi(e, archivos=None):
    """{"cuadros": [rutas relativas a avatar3d\\chibi\\], "fps", "espejo", "fondo", ...} según el estado `e`
 (fase, evento, t_evento, emocion, personaje, personalidad, disfraz, espera, cantan; 06-11 también
 claude_personalidad, pj_personalidad, sensei, disfraz_pj y borrador). Lógica simplificada de avatar3d\\chibi.js:
 misma prioridad (otro personaje > disfraz > personalidad > normal) y mismas carpetas (SUBCARPETAS_CHIBI de main.js)."""
    a = archivos_chibi() if archivos is None else archivos
    expr = expresion_de(e)
    emocion = e.get('emocion') or ''
    pers = e.get('personalidad') or 'normal'
    personaje = e.get('personaje') or 'claude'
    if pers == 'claude':
        personaje = 'claude'
    disfraz = e.get('disfraz') or ''
    dz = DISFRACES_CLAUDE.get(disfraz, '')                  # 04-11: + Disfraz; 05-11: + Navidad; 06-11: + playa, invierno...
    dz = dz if dz and _existe(a, dz) else ''
    salida = {'cuadros': [], 'fps': 1, 'espejo': False, 'fondo': None, 'expresion': expr, 'personaje': personaje}
    # 03-12 (_antes_chibi_canto_fluido): cantando, en la intro/pausas/final (solo música) esperando\ = sin micrófono
    sin_voz = expr == 'cantando' and e.get('canto_fase') == 'musica'

    def listo(cuadros, fps):
        salida['cuadros'] = [c for c in cuadros if c in a] or salida['cuadros']
        salida['fps'] = fps
        return salida

    # --- 26-11 (app 1.22): memes nuevos sonando (memes.py) = sus cuadros (el que está al centro y, a dúo, el del lado)
    mn = e.get('meme_nuevo')
    if expr == 'cantando' and isinstance(mn, dict):
        meme, duo = cuadros_meme_nuevo(a, mn)
        if meme:
            r = listo(meme, MEME_FPS_CEL)
            r['una_vez'] = True
            r['meme'] = str(mn.get('meme') or 'meme')
            if duo:
                r['cuadros_duo'] = duo
            return r
    # --- 25-11 (app 1.19): meme "La La La Pi Pi Pi" sonando = sus cuadros del video (Claude, Claude o las dos)
    lpp = e.get('lalapipi')
    if expr == 'cantando' and isinstance(lpp, dict):
        meme, duo = cuadros_meme(a, lpp)
        if meme:
            r = listo(meme, MEME_FPS_CEL)
            r['una_vez'] = True                  # el celular no lo repite: al terminar queda en el último cuadro
            r['meme'] = 'lalapipi'
            if duo:
                r['cuadros_duo'] = duo
            return r
        e = dict(e, cantan='claude' if lpp.get('quien') == 'claude' else 'duo' if lpp.get('quien') == 'duo' else 'claude')

    # --- Claude, Claude y Claude (06-11): disfraz propio > personalidad activa (no en borrador) > su normal
    if personaje in OTROS_PJ and _de(a, personaje, 'reposo'):
        pdz = str(e.get('disfraz_pj') or '')
        pdz = personaje + '/' + pdz if pdz in DISFRACES_PJ and _de(a, personaje + '/' + pdz, 'reposo') else ''
        pp = str(e.get('pj_personalidad') or 'normal')
        borr = [str(x).lower() for x in ((e.get('borrador') or {}).get(personaje) or [])] \
            if isinstance(e.get('borrador'), dict) else []
        pp = personaje + '/' + pp if pp in PERS_PJ and pp not in borr and _existe(a, personaje + '/' + pp) else ''
        return _cuadros_d(a, [pdz, pp, personaje], expr, emocion, listo, sin_voz)

    # --- Claude (personaje propio): nunca una cara de Claude. Disfraz (Navidad, playa...) > sensei > personalidad
    if personaje == 'claude' and _de(a, 'claude', 'reposo'):
        dp = str(e.get('claude_personalidad') or 'normal')
        if disfraz in DISFRACES_CLAUDE and _existe(a, 'claude/' + disfraz):
            capa = 'claude/' + disfraz
        elif e.get('sensei') is True and _existe(a, 'claude/sensei'):
            capa = 'claude/sensei'
        elif dp in PERS_CLAUDE and _existe(a, 'claude/' + dp):
            capa = 'claude/' + dp
        else:
            capa = ''
        return _cuadros_d(a, [capa, 'claude'], expr, emocion, listo, sin_voz)

    # --- Claude con playa, invierno, pijama o uniforme (nombres de Claude): lo que no traen (dormir, cantar) = la normal
    if pers == 'normal' and e.get('sensei') is True:
        pers = 'sensei'
    if dz in DISFRAZ_NOMBRES_D:
        if expr in ('durmiendo', 'cantando'):
            dz = ''
        else:
            return _cuadros_d(a, [dz], expr, emocion, listo)

    # --- Claude: dormida (modo espera)
    if expr == 'durmiendo':
        clave = dz or (pers if pers in PERS_CLAUDE else '')
        cuadros = []
        for i in CICLO_DORMIR:
            propia = '%s/durmiendo/%02d.png' % (clave, i) if clave else ''
            normal = 'durmiendo/%02d.png' % i
            cuadros.append(propia if propia in a else normal)
        return listo(cuadros, 0.6)
    # --- cantando ("canta X"; cantan = claude | claude | duo)
    if expr == 'cantando':
        cantan = e.get('cantan') or 'claude'
        claude = _carpeta(a, 'claude/cantando')
        if sin_voz:                                  # 03-12: solo música = sin micrófono (si hay esperando\)
            claude = _carpeta(a, 'claude/esperando') or claude
        if cantan == 'claude' and claude:
            return listo(claude, 1)
        claude = []
        if sin_voz:
            claude = ((_carpeta(a, dz + '/esperando') if dz else [])
                    or (_carpeta(a, pers + '/esperando') if pers in PERS_CLAUDE else [])
                    or ([] if dz and dz not in DISFRAZ_NOMBRES_D else _carpeta(a, 'esperando')))
        claude = (claude or (_carpeta(a, dz + '/cantando') if dz else [])
                or (_carpeta(a, pers + '/cantando') if pers in PERS_CLAUDE else [])
                or _carpeta(a, 'cantando'))
        r = listo(claude, 1)
        if cantan == 'duo' and claude:
            r['cuadros_duo'] = claude              # Claude al lado (a dúo)
        return r
    # caras de la personalidad: chibi\tsundere\, chibi\yandere\ y, con el disfraz, halloween\brujita\
    if pers in PERS_CLAUDE and not dz:                    # 06-11: + sensei, kuudere, genki y mayordoma
        pcarp = pers
    elif dz in ('disfraz', 'navidad'):                   # 04-11: Disfraz (05-11: y Navidad) traen TODAS sus caras en <dz>\caras\
        pcarp = dz + '/caras'
    elif dz:
        pcarp = dz + '/brujita'
    else:
        pcarp = ''
    solo_emociones = bool(dz and dz not in ('disfraz', 'navidad') and pers != 'brujita')   # bruja sin la brujita: solo sus 5 emociones
    if expr == 'hablando':
        lista = []
        if pcarp and emocion and (not solo_emociones or emocion in EMOCIONES_DISFRAZ):
            lista = _de(a, pcarp, emocion)
        if not lista and pcarp and not solo_emociones:
            lista = _de(a, pcarp, 'hablando') or _de(a, pcarp, 'abierta')   # 06-11: kuudere/genki... traen abierta_N
        if not lista:
            pre = (dz + '/') if dz else ''
            lista = ([pre + ARCHIVOS['hablando']] if pre + ARCHIVOS['hablando'] in a else []) + \
                _carpeta(a, pre + 'hablando')
        return listo(lista or [((dz + '/') if dz else '') + ARCHIVOS['reposo']], 0.5)
    clave = expr
    if pers == 'brujita' and dz and expr == 'entendi' and _de(a, pcarp, 'saludo') and e.get('saludo'):
        clave = 'saludo'
    if pcarp and not solo_emociones:
        lista = _de(a, pcarp, clave)
        if lista:
            return listo(lista[:1] if expr == 'reposo' else lista, 1 if len(lista) > 1 else 0)
    pre = (dz + '/') if dz else ''
    base = pre + ARCHIVOS.get(expr, ARCHIVOS['reposo'])
    lista = [base] if base in a else []
    if not dz:
        lista += _de(a, 'variantes', expr)
    if not lista:
        lista = [pre + ARCHIVOS['reposo']] if pre + ARCHIVOS['reposo'] in a else [ARCHIVOS['reposo']]
    return listo(lista, 0.3 if len(lista) > 1 else 0)


def imagen_chibi(ruta_rel, ancho=CHIBI_W, formato='webp'):
    """PNG de avatar3d\\chibi\\<ruta_rel> achicado a `ancho` (máx. 512) -> (bytes, tipo). En caché en tmp\\celular_chibi.
 Rechaza rutas fuera de la carpeta de la chibi (y todo lo que no sea .png)."""
    rel = str(ruta_rel or '').replace('\\', '/').lstrip('/')
    if not rel.lower().endswith('.png') or '..' in rel.split('/') or ':' in rel:
        raise ValueError('imagen no válida')
    origen = os.path.normpath(os.path.join(CHIBI, rel))
    if os.path.commonpath([origen, os.path.normpath(CHIBI)]) != os.path.normpath(CHIBI) or not os.path.isfile(origen):
        raise FileNotFoundError(rel)
    ancho = max(32, min(CHIBI_W_MAX, int(ancho or CHIBI_W)))
    formato = 'png' if formato == 'png' else 'webp'
    clave = hashlib.sha1(('%s|%s|%d|%s' % (rel, os.path.getmtime(origen), ancho, formato)).encode('utf-8')).hexdigest()
    os.makedirs(TMP_CHIBI, exist_ok=True)
    cache = os.path.join(TMP_CHIBI, '%s.%s' % (clave[:20], formato))
    tipo = 'image/png' if formato == 'png' else 'image/webp'
    if os.path.exists(cache):
        with open(cache, 'rb') as f:
            return f.read(), tipo
    from PIL import Image
    with Image.open(origen) as im:
        im = im.convert('RGBA')
        if im.width > ancho:
            im = im.resize((ancho, max(1, round(im.height * ancho / im.width))), Image.LANCZOS)
        tmp = cache + '.%d.%d.tmp' % (os.getpid(), threading.get_ident())   # 26-11: 2 pedidos iguales a la vez
        if formato == 'png':
            im.save(tmp, 'PNG', optimize=True)
        else:
            im.save(tmp, 'WEBP', quality=82, method=4)
    os.replace(tmp, cache)
    with open(cache, 'rb') as f:
        return f.read(), tipo


# ----------------------------------------------------------------- servidor
# ----------------------------------------------------------------- 05-11 (app 1.4): pestaña "Trabajo"
# TODO LOCAL, 0 tokens: lee memoria\encargos.json (encargos.Encargos().datos(), con los cambios manuales), el registro
# de horas (memoria\horas\, horas.Registro solo para leer: el bloque abierto de los últimos <= 10 min no se ve) y la
# última revisión de Chat guardada (memoria\slack_pendientes.json "cache"). Nunca llama a Claude ni al conector.
_DIAS_CORTOS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def _cuando_encargo(fecha, hoy):
    import datetime as dt
    try:
        f = dt.date.fromisoformat(str(fecha)[:10])
    except ValueError:
        return ''
    d = (f - hoy).days
    if d == 0:
        return 'hoy'
    if d == 1:
        return 'mañana'
    if d == -1:
        return 'ayer'
    if 1 < d < 7:
        return '%s %d' % (_DIAS_CORTOS[f.weekday()], f.day)
    return '%s %02d-%02d' % (_DIAS_CORTOS[f.weekday()][:3], f.day, f.month)


def _fuentes_trabajo():
    """Lee los datos reales (cada parte por separado: si una falla, las otras siguen)."""
    out = {}
    try:
        import encargos
        out['encargos'] = encargos.Encargos().datos() or {}
    except Exception:
        out['encargos'] = None
    try:
        import horas
        out['horas'] = horas.Registro()
    except Exception:
        out['horas'] = None
    try:
        import slack_pendientes
        out['chat'] = slack_pendientes.cargar()
    except Exception:
        out['chat'] = None
    try:
        import almacenamiento_proyectos
        out['almacenamiento'] = almacenamiento_proyectos.cargar()
    except Exception:
        out['almacenamiento'] = None
    return out


def _item_encargo(e, hoy, almacenamiento=None):
    it = {'proyecto': str(e.get('proyecto') or '')[:80], 'entregable': str(e.get('entregable') or '')[:140],
          'fecha': str(e.get('fecha') or '')[:10], 'hora': str(e.get('hora') or '')[:5],
          'estado': str(e.get('estado') or ''), 'cuando': _cuando_encargo(e.get('fecha'), hoy), 'de_donde': '',
          'faltan': []}
    dd = e.get('de_donde') or ''
    if dd:
        try:
            import almacenamiento_proyectos
            it['de_donde'] = almacenamiento_proyectos.fuente_hablada(dd) or ''
        except Exception:
            it['de_donde'] = ''
        if not it['de_donde']:
            it['de_donde'] = str(dd)[:80]
    elif e.get('fuente'):
        it['de_donde'] = 'está en tu PC'
    if almacenamiento:
        try:
            import almacenamiento_proyectos
            f = almacenamiento_proyectos.faltantes(e, almacenamiento)
            if not f.get('motivo'):
                it['faltan'] = [str(x)[:60] for x in f.get('faltan') or []][:5]
        except Exception:
            pass
    return it


def _horas_de(reg, desde, hasta):
    try:
        r = reg.totales(desde, hasta)
    except Exception:
        return None
    proy = sorted(((p, int(s)) for p, s in (r.get('proyectos') or {}).items()), key=lambda x: -x[1])
    return {'trabajo': int(r.get('trabajo', 0)), 'extra': int(r.get('extra', 0)), 'personal': int(r.get('personal', 0)),
            'proyectos': [{'proyecto': str(p)[:80], 'segundos': s,
                           'extra': int((r.get('extra_proy') or {}).get(p, 0))} for p, s in proy[:12]]}


def resumen_trabajo(fuentes=None, ahora=None, max_proximas=8):
    """Lo que muestra la pestaña Trabajo de la app (JSON). fuentes: {'encargos': dict, 'horas': Registro (o algo con
 totales(desde, hasta)), 'chat': dict de slack_pendientes.json, 'almacenamiento': estado de almacenamiento_proyectos} (pruebas)."""
    import datetime as dt
    f = fuentes if fuentes is not None else _fuentes_trabajo()
    ahora = ahora or dt.datetime.now()
    hoy = ahora.date()
    domingo = hoy + dt.timedelta(days=6 - hoy.weekday())
    out = {'ok': True, 'fecha': hoy.isoformat(), 'hora': ahora.strftime('%H:%M')}
    # encargos
    d = f.get('encargos')
    if isinstance(d, dict):
        ents = [e for e in d.get('encargos') or [] if isinstance(e, dict) and e.get('fecha')]
        hoy_s, dom_s = hoy.isoformat(), domingo.isoformat()
        vivas = sorted([e for e in ents if (e.get('estado') or 'pendiente') == 'pendiente' and str(e['fecha'])[:10] >= hoy_s],
                       key=lambda e: (str(e['fecha']), str(e.get('hora') or '')))
        almacenamiento = f.get('almacenamiento') if isinstance(f.get('almacenamiento'), dict) else None
        lim = (hoy + dt.timedelta(days=7)).isoformat()
        def item(e):
            return _item_encargo(e, hoy, almacenamiento if str(e['fecha'])[:10] <= lim else None)
        out['encargos'] = {
            'hoy': [item(e) for e in vivas if str(e['fecha'])[:10] == hoy_s],
            'semana': [item(e) for e in vivas if hoy_s < str(e['fecha'])[:10] <= dom_s],
            'proximas': [item(e) for e in vivas if str(e['fecha'])[:10] > dom_s][:max_proximas],
            'atrasadas': sum(1 for e in ents if e.get('estado') == 'atrasado'),
            'por_confirmar': len([x for x in d.get('por_confirmar') or [] if isinstance(x, dict)]),
            'actualizado': str(d.get('actualizado') or d.get('leido') or '')[:19]}
    else:
        out['encargos'] = None
    # horas
    reg = f.get('horas')
    if reg is not None:
        lunes = hoy - dt.timedelta(days=hoy.weekday())
        out['horas'] = {'hoy': _horas_de(reg, hoy, hoy), 'semana': _horas_de(reg, lunes, hoy)}
    else:
        out['horas'] = None
    # 06-11 (semaforo.py): semáforo de riesgo por proyecto (horas de los últimos 7 días vs próxima encargo)
    out['semaforo'] = None
    try:
        import json as _js
        import os as _os
        import semaforo
        try:
            with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as fc:
                _c = _js.load(fc)
        except Exception:
            _c = {}
        if isinstance(d, dict) and _c.get('semaforo_proyectos', True):
            alias = None
            hp = {}
            if reg is not None:
                hp = semaforo.horas_7_dias(reg, hoy)
                try:
                    alias = reg.lista()
                except Exception:
                    alias = None
            lst = semaforo.calcular(d, hp, hoy, horas_min=float(_c.get('semaforo_horas_min', 4) or 4),
                                    feriados=_c.get('feriados_extra') or [],
                                    vencida_dias=int(_c.get('semaforo_vencida_dias', 7) or 7), lista_alias=alias)
            out['semaforo'] = {'proyectos': semaforo.para_celular(lst, hoy, alias),
                               'frase': semaforo.frase(lst, hoy, alias, con_verdes=True)}
    except Exception:
        out['semaforo'] = None
    # Chat (solo lo ya revisado: revisar de nuevo usa a Claude y se pide con la frase)
    s = f.get('chat')
    if isinstance(s, dict):
        cache = s.get('cache') or {}
        items = []
        for p in cache.get('items') or []:
            if not isinstance(p, dict):
                continue
            try:
                import slack_pendientes
                cuando = slack_pendientes.cuando(p.get('tiempo'), ahora)
            except Exception:
                cuando = ''
            items.append({'autor': str(p.get('autor') or 'Alguien')[:60], 'canal': str(p.get('canal') or '')[:60],
                          'pide': str(p.get('pide') or 'algo')[:140], 'cuando': cuando})
        t = float(cache.get('t') or 0)
        out['chat'] = {'items': items[:10], 'total': len(items), 'revisado': bool(t),
                        'hace_min': int((time.time() - t) / 60) if t else None}
    else:
        out['chat'] = None
    # 11-11 (correos_resumen.py): mensajes que piden respuesta, SOLO lo ya revisado hoy (0 tokens; revisar = por voz)
    try:
        import correos_resumen
        c = f.get('mensajes') if 'mensajes' in f else correos_resumen.cargar()
        out['mensajes'] = correos_resumen.para_celular(c) if isinstance(c, dict) else None
        if out['mensajes'] and out['mensajes'].get('dia') != hoy.isoformat():
            out['mensajes'] = None                     # lo de otro día no sirve
    except Exception:
        out['mensajes'] = None
    # 19-11 (pendientes_info.py): información que esperas de otros (campo nuevo; la app que no lo conoce lo ignora)
    try:
        pendientes_info = None
        pi = f.get('pendientes_info') if 'pendientes_info' in f else pendientes_info.cargar()
        out['pendientes_info'] = pendientes_info.para_celular(pi, hoy) if isinstance(pi, dict) else None
    except Exception:
        out['pendientes_info'] = None
    # 19-11 (resumenes_proyectos.py): resumenes hechas que no están en el Almacenamiento (solo lectura de lo guardado)
    try:
        import resumenes_proyectos
        ea = f.get('resumenes') if 'resumenes' in f else resumenes_proyectos.cargar()
        dr = f.get('almacenamiento') if isinstance(f.get('almacenamiento'), dict) else None
        if isinstance(ea, dict) and dr and dr.get('archivos'):
            fl = resumenes_proyectos.faltan_subir(ea, dr, hoy, min_habiles=1)
            out['resumenes_sin_subir'] = [{'resumen': resumenes_proyectos.nombre_resumen(a)[3:], 'archivo': a.get('nombre') or '',
                                       'proyecto': resumenes_proyectos.hablado(a.get('proyecto') or '')}
                                      for a in fl[:10]]
        else:
            out['resumenes_sin_subir'] = None
    except Exception:
        out['resumenes_sin_subir'] = None
    return out


# ----------------------------------------------------------------- 16-11 (app 1.13): pestaña "PC" (GET /pc)
# SOLO LECTURA y 0 tokens: uso del PC, discos (salud del SSD C: con lo mismo que salud_pc.py y respaldo.py), qué suena
# (musica.py), volumen y estado de Claudia. Nunca capturas de pantalla, títulos de ventanas, claves, tokens ni mensajes.
# La app lo pide cada 5 s solo con la pestaña a la vista: lo caro (PowerShell de los discos) va con caché.
EVIDENCIA_SSD = r'D:\Respaldo_PC\Evidencia_SSD'      # herramientas\evidencia_pc.py (tarea diaria 22:30 hasta el 18-11)
SSD_CAMBIO = '2026-11-18'                            # el día que se cambia el SSD C: (la nota se ve hasta ese día)
PC_DISCOS_CACHE_S = 600                              # salud de los discos: Get-PhysicalDisk + wevtutil cada 10 min
PC_GPU_CACHE_S = 4
_PC_CACHE = {'discos': None, 'discos_t': 0.0, 'discos_corriendo': False, 'gpu': None, 'gpu_t': 0.0,
             'cpu_base': False, 'lhm_no_hasta': 0.0}
_PC_LOCK = threading.Lock()


def _pc_cpu():
    import psutil
    if not _PC_CACHE['cpu_base']:                    # 1.ª vez: medida corta; después, el promedio desde la anterior
        _PC_CACHE['cpu_base'] = True
        return psutil.cpu_percent(interval=0.3)
    return psutil.cpu_percent(interval=None)


def _pc_ram():
    import psutil
    m = psutil.virtual_memory()
    return {'pct': round(m.percent), 'usada': int(m.total - m.available), 'total': int(m.total)}


def _pc_gpu():
    ahora = time.time()
    if ahora - _PC_CACHE['gpu_t'] < PC_GPU_CACHE_S:
        return _PC_CACHE['gpu']
    import salud_pc
    g = salud_pc.leer_gpu()                          # nvidia-smi (el mismo de "¿qué temperatura tiene la tarjeta?")
    _PC_CACHE['gpu'], _PC_CACHE['gpu_t'] = g, ahora
    return g


def _pc_cpu_temp():
    """Windows no da la temperatura real del procesador sin permiso de administrador. Si LibreHardwareMonitor (ya está
 en D:\\Herramientas) está abierto con su servidor web (127.0.0.1:8085), se lee de ahí; si no, None (sin instalar
 nada). Si no responde, no se vuelve a preguntar en 60 s. Desde el 28-11 primero se usa la tarea Claude_TempCPU
 (guardian_rendimiento.leer_temp_cpu, sin esperar)."""
    try:
        import guardian_rendimiento
        v = guardian_rendimiento.leer_temp_cpu()
        if v is not None:
            return round(v)
    except Exception:
        pass
    if time.time() < _PC_CACHE['lhm_no_hasta']:
        return None
    try:
        import urllib.request
        with urllib.request.urlopen('http://127.0.0.1:8085/data.json', timeout=0.5) as r:
            datos = json.loads(r.read(2 * 1024 * 1024).decode('utf-8', 'replace'))
    except Exception:
        _PC_CACHE['lhm_no_hasta'] = time.time() + 60
        return None
    mejor = None

    def recorrer(n, en_cpu):
        nonlocal mejor
        if not isinstance(n, dict):
            return
        txt = str(n.get('Text') or '')
        en_cpu = en_cpu or bool(re.search(r'(intel|amd|ryzen|core i\d|cpu)', txt, re.I) and 'nvidia' not in txt.lower())
        if en_cpu and re.search(r'(package|tctl|tdie|cpu total|core max)', txt, re.I):
            m = re.match(r'\s*([\d.,]+)\s*°?C', str(n.get('Value') or ''))
            if m and mejor is None:
                try:
                    mejor = round(float(m.group(1).replace(',', '.')))
                except ValueError:
                    pass
        for h in n.get('Children') or []:
            recorrer(h, en_cpu)
    recorrer(datos, False)
    return mejor


def _pc_discos_leer():
    """Salud del SSD: Get-PhysicalDisk + eventos de disco 7 días (salud_pc.py) + posibles daños del último respaldo
 (respaldo.py). Lento (PowerShell): va con caché de PC_DISCOS_CACHE_S."""
    import salud_pc
    discos = salud_pc.discos_fisicos()
    eventos = salud_pc.eventos_disco(7)
    lista = []
    for d in discos:
        lista.append({'n': d['n'], 'nombre': d['nombre'][:60], 'tipo': d['tipo'], 'letras': d['letras'],
                      'salud': d['salud'], 'salud_txt': salud_pc.SALUD.get(d['salud'].lower(), d['salud'].lower() or
                                                                            'sin dato'),
                      'tam': d['tam']})
    ev_c = [e for e in eventos if salud_pc.del_disco0(e)]
    return {'discos': lista, 'eventos_7d': len(eventos), 'eventos_c_7d': len(ev_c),
            'eventos_txt': salud_pc._resumen_eventos(ev_c) if ev_c else '', 'leido': time.time()}


def _pc_discos(leer=None, esperar=True):
    """Lo último leído (refresca en un hilo si está viejo). La 1.ª vez espera la lectura (máx. ~30 s)."""
    leer = leer or _pc_discos_leer
    with _PC_LOCK:
        viejo = time.time() - _PC_CACHE['discos_t'] > PC_DISCOS_CACHE_S
        hay = _PC_CACHE['discos'] is not None
        lanzar = viejo and not _PC_CACHE['discos_corriendo']
        if lanzar:
            _PC_CACHE['discos_corriendo'] = True

    def correr():
        try:
            r = leer()
        except Exception:
            r = None
        with _PC_LOCK:
            if r is not None:
                _PC_CACHE['discos'] = r
            _PC_CACHE['discos_t'] = time.time()     # si falló, igual espera la próxima vuelta (no martilla)
            _PC_CACHE['discos_corriendo'] = False
    if lanzar and (not hay and esperar):
        correr()
        return _PC_CACHE['discos']
    actual = _PC_CACHE['discos']                     # lo guardado (el hilo deja la lectura nueva para la próxima vez)
    if lanzar:
        threading.Thread(target=correr, name='celular_pc_discos', daemon=True).start()
    return actual


def _pc_respaldo():
    """respaldo.py (C: -> D:\\Respaldo_PC): resultado y posibles daños del último respaldo (memoria\\respaldo_estado.json)."""
    import respaldo
    e = respaldo.leer_estado() or {}
    return {'ultimo_ok': float(e.get('ultimo_ok') or 0) or None, 'resultado': str(e.get('resultado') or ''),
            'en_curso': bool(e.get('en_curso')), 'n_danados': int(e.get('n_danados') or 0),
            'ultimo_fin': float(e.get('ultimo_fin') or 0) or None}


def _pc_evidencia(carpeta=EVIDENCIA_SSD):
    """Última evidencia del cambio de SSD: la carpeta AAAA-MM-DD_HHMM más nueva (solo nombres, no lee su contenido)."""
    try:
        nombres = [n for n in os.listdir(carpeta) if re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{4}', n)
                   and os.path.isdir(os.path.join(carpeta, n))]
    except OSError:
        return None
    if not nombres:
        return None
    n = max(nombres)
    import datetime
    try:
        t = datetime.datetime.strptime(n, '%Y-%m-%d_%H%M').timestamp()
    except ValueError:
        return None
    return {'t': t, 'carpeta': n, 'completa': os.path.exists(os.path.join(carpeta, n, 'RESUMEN.html')),
            'cuantas': len(nombres)}


def _pc_volumen():
    """Volumen maestro del PC (pycaw de musica.py) en un hilo propio con COM multihilo, como el resto de Claudia."""
    caja = {}

    def correr():
        import comtypes
        ini = False
        try:
            comtypes.CoInitializeEx(0)               # COINIT_MULTITHREADED (cierres COM 11-11)
            ini = True
        except OSError:
            pass
        try:
            import musica
            ev = musica._endpoint()
            caja['r'] = {'nivel': round(ev.GetMasterVolumeLevelScalar() * 100), 'mudo': bool(ev.GetMute())}
            ev = None
        except Exception:
            caja['r'] = None
        finally:
            try:
                import gc
                gc.collect()
            except Exception:
                pass
            if ini:
                try:
                    comtypes.CoUninitialize()
                except Exception:
                    pass
    h = threading.Thread(target=correr, name='celular_pc_volumen', daemon=True)
    h.start()
    h.join(4)
    return caja.get('r')


def _pc_musica():
    """Qué suena: Brave (YouTube Music) primero (como "¿qué suena?"); si ahí no suena nada, cualquier programa con
 controles multimedia de Windows. Solo título, artista, programa y si suena."""
    import musica
    i = musica.info_actual()
    if i and i.get('titulo') and i.get('sonando'):
        return {'titulo': i['titulo'][:160], 'artista': (i.get('artista') or '')[:120], 'app': 'Brave',
                'sonando': True}
    otros = [x for x in (musica.medios_de_windows() or []) if x.get('titulo') and not x.get('brave')]
    x = next((x for x in otros if x.get('sonando')), None)
    if x is None and not (i and i.get('titulo')) and otros:
        x = otros[0]
    if x is not None:
        return {'titulo': x['titulo'][:160], 'artista': (x.get('artista') or '')[:120], 'app': x.get('app') or '',
                'sonando': bool(x.get('sonando'))}
    if i and i.get('titulo'):
        return {'titulo': i['titulo'][:160], 'artista': (i.get('artista') or '')[:120], 'app': 'Brave',
                'sonando': bool(i.get('sonando'))}
    return None


def _pc_parte(fuentes, nombre, defecto, *args):
    f = (fuentes or {}).get(nombre, defecto)
    try:
        return f(*args) if callable(f) else f
    except Exception:
        return None


def resumen_pc(info=None, estado=None, fuentes=None, ahora=None):
    """GET /pc (app 1.13). `fuentes` = {nombre: función o valor} para pruebas (cpu, ram, gpu, cpu_temp, libres,
 discos, respaldo, evidencia, musica, volumen, boot). Cada parte por separado: si una falla queda None."""
    import datetime
    import psutil
    ahora = time.time() if ahora is None else ahora
    info, estado = info or {}, estado or {}
    out = {'hora': datetime.datetime.fromtimestamp(ahora).strftime('%H:%M:%S'), 't': ahora}
    cpu = _pc_parte(fuentes, 'cpu', _pc_cpu)
    out['cpu'] = {'pct': round(cpu) if isinstance(cpu, (int, float)) else None,
                  'temp': _pc_parte(fuentes, 'cpu_temp', _pc_cpu_temp),
                  'nucleos': psutil.cpu_count() or 0}
    out['ram'] = _pc_parte(fuentes, 'ram', _pc_ram)
    out['gpu'] = _pc_parte(fuentes, 'gpu', _pc_gpu)
    boot = _pc_parte(fuentes, 'boot', psutil.boot_time)
    out['encendido_s'] = int(ahora - boot) if isinstance(boot, (int, float)) and boot > 0 else None
    # discos: espacio de C: y D: + salud
    import salud_pc
    libres = _pc_parte(fuentes, 'libres', salud_pc.libres) or {}
    out['espacio'] = [{'letra': k, 'libre': int(v[0]), 'total': int(v[1]),
                       'poco': v[0] / salud_pc.GB < 15 or v[0] / max(v[1], 1) < 0.07} for k, v in sorted(libres.items())]
    d = _pc_parte(fuentes, 'discos', _pc_discos)
    rsp = _pc_parte(fuentes, 'respaldo', _pc_respaldo)
    avisos = []
    ssd = None
    if isinstance(d, dict):
        c = next((x for x in d.get('discos') or [] if 'C' in (x.get('letras') or [])), None) or next(
            (x for x in d.get('discos') or [] if x.get('n') == 0), None)
        ssd = {'nombre': c['nombre'] if c else '', 'salud': c['salud'] if c else '',
               'salud_txt': c['salud_txt'] if c else 'sin dato', 'eventos_7d': d.get('eventos_c_7d', 0),
               'eventos_txt': d.get('eventos_txt') or '', 'leido': d.get('leido')}
        if c and c['salud'] and c['salud'].lower() != 'healthy':
            avisos.append('Windows dice que el SSD C: está %s.' % c['salud_txt'])
        if d.get('eventos_c_7d'):
            avisos.append('El SSD C: tuvo %d aviso%s de error en 7 días (%s).' % (
                d['eventos_c_7d'], '' if d['eventos_c_7d'] == 1 else 's', d.get('eventos_txt') or 'errores de disco'))
    if isinstance(rsp, dict) and rsp.get('n_danados'):
        avisos.append('El último respaldo no pudo leer %d archivo%s de C: (posible daño del disco).' % (
            rsp['n_danados'], '' if rsp['n_danados'] == 1 else 's'))
    hoy = datetime.date.fromtimestamp(ahora).isoformat()
    out['ssd'] = ssd
    out['ssd_avisos'] = avisos
    out['ssd_cambio'] = SSD_CAMBIO if hoy <= SSD_CAMBIO else None
    out['respaldo'] = rsp
    out['evidencia'] = _pc_parte(fuentes, 'evidencia', _pc_evidencia)
    # música y volumen (los botones usan las acciones que ya existen: musica_*, volumen_*, silenciar)
    out['musica'] = _pc_parte(fuentes, 'musica', _pc_musica)
    out['volumen'] = _pc_parte(fuentes, 'volumen', _pc_volumen)
    # Claudia
    out['claudia'] = {'personaje': str(info.get('personaje') or estado.get('personaje') or ''),
                     'personalidad': str(info.get('personalidad') or estado.get('personalidad') or ''),
                     'voz': str(info.get('voz') or ''), 'modo': str(info.get('modo') or ''),
                     'fase': str(estado.get('fase') or ''), 'espera': bool(estado.get('espera'))}
    return out


class Servidor:
    """api (lo pone Claudia; todo opcional, salvo texto):
 info() -> dict (personaje, personalidad, voz, modo)
 texto(texto, origen_disp) -> True si entró a la cola
 transcribir(muestras float32 16 kHz) -> texto
 estado_chibi() -> dict (fase, evento, t_evento, emocion, personaje, personalidad, disfraz, espera, cantan)
 estado_actual() -> dict del evento "estado" (para /eventos?desde=0)
 acciones() -> [{"accion", "titulo", "grupo", "icono"}]
 accion(nombre, valor) -> True/False (False = no existe)
 sonar_listo(n)
 ofertas() -> dict (11-11, GET /ofertas: lo guardado, 0 tokens; ver mis_ofertas.datos_app)
 ofertas_actualizar(categorias) -> {cat: 'ok'|motivo} (11-11, síncrono: se corre en un hilo aparte)
 buzon() -> dict (15-11 tarde, GET /buzon; si no está, buzon_celular.datos_app())
 pc() -> dict (16-11, GET /pc; si no está, resumen_pc(info(), estado_actual(), pc_fuentes))
 productos() -> dict (16-11, GET /ofertas/productos: "Mis productos", 0 tokens)
 productos_cambiar(datos) -> (código, dict) (16-11, POST /ofertas/productos; buscar de aires/pc/steam = el
 botón Actualizar de su categoría, aquí mismo)
 aire() -> dict y aire_orden(orden, valor) -> (código, dict) (28-11, app 1.23: tarjeta Aire, aire_celular.py)
 """

    def __init__(self, api, puerto=5060, host='0.0.0.0', log=None, dispositivos=None, nombre_pc=None):
        self.api = api
        self.puerto = int(puerto)
        self.host = host
        self.log = log or _nada
        self.disp = dispositivos or Dispositivos()
        self.nombre_pc = nombre_pc or socket.gethostname()
        self.eventos = Eventos()
        self.ffmpeg = buscar_ffmpeg()
        self.nonces = {}                      # nonce -> hora
        self.nonces_lock = threading.Lock()
        self.archivos_pase = {}               # 09-12 (VERSION 25): id del celular -> hasta cuándo vale su huella para archivos
        self.consolas_pase = {}               # 14-12: id del celular -> hasta cuándo su clave levanta los límites de las consolas
        self.consolas_intentos = {}           # 14-12: id del celular -> claves incorrectas seguidas
        self.consolas_bloqueo = {}            # 14-12: id del celular -> hasta cuándo está bloqueado por claves malas
        self.archivos_obj = None
        self.visto_casa = {}                  # 02-12 (VERSION 23): id del celular -> última vez que llegó por el Wi-Fi de la casa
        self.codigo = None                    # {'codigo', 'expira', 'intentos'}
        self.codigo_lock = threading.Lock()
        self.audios = {}                      # id -> (ruta, tipo, hora)
        self.audios_lock = threading.Lock()
        self.cola_dice = None                 # cola del hilo que convierte los audios (en orden)
        self.ultimo_poll = 0.0
        self.esperando = 0                    # pedidos /eventos esperando ahora mismo
        self.turnos = 0
        self.loop = None
        self.runner = None
        self.hilo = None
        self.listo = threading.Event()
        self.error = None
        self.sonar_pendiente = None           # n del último evento "sonar"
        self.control = None                   # 02-12 (VERSION 22): control_remoto.Gestor (teclado y mouse)
        self.control_inyector = None          # las pruebas ponen uno con SendInput simulado
        # 11-11: botón Actualizar del apartado Ofertas (una actualización a la vez; espera mínima por categoría)
        self.ofertas_lock = threading.Lock()
        self.ofertas_corriendo = None         # {'categorias': [...], 'inicio': t} mientras corre
        self.ofertas_ultima = {}              # categoría -> hora en que se pidió la última actualización
        self.ofertas_resultado = None         # {'fin': t, 'resultado': {...}} de la última que terminó
        self.reloj = time.time

    # --- arranque
    def iniciar(self, esperar=5.0):
        """Arranca el hilo del servidor. True si quedó escuchando (False: puerto ocupado u otro error)."""
        import queue
        # primer evento: así "ultimo" nunca es 0 y la app, tras recibir el estado, espera de verdad (sin girar)
        self.publicar('estado', **(self._llamar('estado_actual') or {}))
        self.cola_dice = queue.Queue()
        threading.Thread(target=self._hilo_dice, name='celular_audio', daemon=True).start()
        self.hilo = threading.Thread(target=self._correr, name='celular', daemon=True)
        self.hilo.start()
        self.listo.wait(esperar)
        return self.error is None and self.listo.is_set()

    def _correr(self):
        try:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            self.loop.set_exception_handler(self._error_bucle)
            self.loop.run_until_complete(self._arrancar())
        except Exception as e:
            self.error = e
            self.log('Celular: no pude abrir el puerto %d (%s)' % (self.puerto, e), 'a')
            self.listo.set()
            return
        self.listo.set()
        try:
            self.loop.run_forever()
        finally:
            try:
                self.loop.run_until_complete(self.runner.cleanup())
            except Exception:
                pass

    def _error_bucle(self, loop, ctx):
        """cierres COM 11-11: el celular corta la conexión justo cuando aiohttp empieza a leer el pedido ->
 aiohttp (3.14) ya borró su _request_factory y su tarea falla con "TypeError: 'NoneType' object is not
 callable" (salía en claudia-errores.log, 03-11). Es inofensivo: se anota corto y sin traza."""
        e = ctx.get('exception')
        if isinstance(e, TypeError) and 'NoneType' in str(e) and 'RequestHandler.start' in repr(ctx.get('future')):
            try:
                self.log('Celular: conexión cortada a medio pedido (ignorada)')
            except Exception:
                pass
            return
        loop.default_exception_handler(ctx)

    async def _arrancar(self):
        from aiohttp import web
        app = web.Application(middlewares=[self._mw_red, self._mw_firma], client_max_size=ARCHIVOS_TOPE_BYTES + 4096)
        r = app.router
        r.add_post('/emparejar', self.h_emparejar)
        r.add_get('/hola', self.h_hola)
        r.add_post('/texto', self.h_texto)
        r.add_post('/voz', self.h_voz)
        r.add_get('/eventos', self.h_eventos)
        r.add_get('/audio/{id}', self.h_audio)
        r.add_post('/accion', self.h_accion)
        r.add_get('/acciones', self.h_acciones)
        r.add_get('/chibi/estado', self.h_chibi_estado)
        r.add_get(r'/chibi/img/{ruta:.+}', self.h_chibi_img)
        r.add_post('/sonar/listo', self.h_sonar_listo)
        r.add_post('/tele/resultado', self.h_tele_resultado)   # 14-11 (app 1.8): ¿salió la señal infrarroja?
        r.add_get('/ventilador', self.h_ventilador)                    # 15-11 (app 1.12): ventilador infrarrojo
        r.add_post('/ventilador/orden', self.h_ventilador_orden)
        r.add_post('/ventilador/resultado', self.h_ventilador_resultado)
        r.add_post('/ventilador/guardar', self.h_ventilador_guardar)   # 16-11 (app 1.13): búsqueda en la app
        r.add_get('/aire', self.h_aire)                # 28-11 (app 1.23): aire de la pieza (aire_celular.py)
        r.add_post('/aire/orden', self.h_aire_orden)
        r.add_get('/consolas', self.h_consolas)        # 29-11 (app 1.24): consolas de Claude Code (consolas_celular)
        r.add_get('/consolas/ver', self.h_consola_ver)
        r.add_get('/consolas/pantalla', self.h_consola_pantalla)
        r.add_get('/consolas/foto', self.h_consola_foto)
        r.add_get('/consolas/estado', self.h_consola_estado)   # 30-11 (VERSION 15, app 1.25): pestaña Estado
        r.add_post('/consolas/escribir', self.h_consola_escribir)
        r.add_post('/consolas/tecla', self.h_consola_tecla)
        r.add_get('/consolas/proyectos', self.h_consolas_proyectos)   # 30-11 (VERSION 16, app 1.27): abrir consola
        r.add_post('/consolas/abrir', self.h_consolas_abrir)
        r.add_post('/consolas/clave', self.h_consolas_clave)          # 14-12: la clave levanta 10 min los límites
        r.add_get('/consolas/clave', self.h_consolas_clave_estado)    # 14-12: estado del pase/bloqueo/clave
        r.add_get('/huella', self.h_huella)                  # 02-12 (VERSION 21, app 1.33): huella para lo delicado
        r.add_get('/huella/pendiente', self.h_huella_pendiente)
        r.add_post('/huella/registrar', self.h_huella_registrar)
        r.add_post('/huella/responder', self.h_huella_responder)
        r.add_post('/huella/borrar', self.h_huella_borrar)
        r.add_get('/control', self.h_control)               # 02-12 (VERSION 22, app 1.34): teclado y mouse
        r.add_post('/control/abrir', self.h_control_abrir)
        r.add_post('/control/cerrar', self.h_control_cerrar)
        r.add_get('/control/ws', self.h_control_ws)
        r.add_get('/trabajo', self.h_trabajo)         # 05-11 (app 1.4): encargos, horas y Chat, sin tokens
        r.add_get('/ofertas', self.h_ofertas)          # 11-11 (app 1.6): aires, componentes y Steam, sin tokens
        r.add_post('/ofertas/actualizar', self.h_ofertas_actualizar)
        r.add_get('/ofertas/productos', self.h_productos)          # 16-11 (app 1.13): "Mis productos"
        r.add_post('/ofertas/productos', self.h_productos_cambiar)
        r.add_post('/enlace', self.h_enlace)          # 12-11 (idea 81): enlace del celular al PC
        r.add_get('/comandos', self.h_comandos)        # 13-11: chuleta de comandos de voz (solo lectura, firmado)
        r.add_get('/buzon', self.h_buzon)              # 15-11 tarde (app 1.11): botón Buzón (solo lectura, firmado)
        r.add_get('/pc', self.h_pc)                    # 16-11 (app 1.13): pestaña PC (solo lectura, firmado, 0 tokens)
        r.add_get('/dieta', self.h_dieta)              # 04-12 (VERSION 24, app 1.36): pestaña Dieta (solo lectura)
        r.add_post('/dieta/anotar', self.h_dieta_anotar)   # 04-12: anotar una comida escrita (lo único que escribe)
        r.add_get('/archivos', self.h_archivos)        # 09-12 (VERSION 25, app 1.38): pasar archivos celu <-> PC
        r.add_post('/archivos/permiso', self.h_archivos_permiso)
        r.add_post('/archivos/subir', self.h_archivos_subir)
        r.add_get('/archivos/bajar', self.h_archivos_bajar)
        r.add_get('/calendario', self.h_calendario)    # 19-11 (app 1.14): calendario (semana.py, 0 tokens, firmado)
        r.add_post('/semana/tarea', self.h_semana_tarea)   # 19-11 (app 1.14): tarea sugerida hecha / pendiente recibido
        r.add_get('/calendario/reunion', self.h_cal_reunion)              # 21-11 (app 1.17): de qué se va a hablar
        r.add_get('/calendario/reunion/detalle', self.h_cal_reunion_estado)    # 21-11: cómo va "con más detalle"
        r.add_post('/calendario/reunion/detalle', self.h_cal_reunion_detalle)  # 21-11: "Preparar con más detalle"
        self.runner = web.AppRunner(app, access_log=None)
        await self.runner.setup()
        sitio = web.TCPSite(self.runner, self.host, self.puerto, reuse_address=False)
        await sitio.start()
        self.log('Celular: servidor escuchando en el puerto %d (%s)' % (
            self.puerto, ', '.join(direcciones_locales(self.puerto)) or 'sin red de la casa'), 'g')

    def detener(self):
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self.loop.stop)

    # --- middlewares
    def _err(self, codigo, texto):
        from aiohttp import web
        return web.json_response({'error': texto}, status=codigo, dumps=lambda d: json.dumps(d, ensure_ascii=False))

    def _ok(self, datos):
        from aiohttp import web
        return web.json_response(datos, dumps=lambda d: json.dumps(d, ensure_ascii=False))

    @property
    def _mw_red(self):
        from aiohttp import web

        @web.middleware
        async def mw(request, handler):
            ip = request.remote
            if not red_permitida(ip):
                # fuera de la casa y de Tailscale: se corta sin responder
                tr = request.transport
                if tr is not None:
                    tr.abort()
                raise web.HTTPForbidden()
            return await handler(request)
        return mw

    @property
    def _mw_firma(self):
        from aiohttp import web

        @web.middleware
        async def mw(request, handler):
            if request.path == '/emparejar':             # sin firma todavía: tope chico antes de leer nada
                if request.content_length is None:
                    if hasattr(request, '_client_max_size'):
                        request._client_max_size = EMPAREJAR_MAX_BYTES
                elif request.content_length > EMPAREJAR_MAX_BYTES:
                    return self._err(413, 'Pedido demasiado grande.')
                return await handler(request)
            id_disp = request.headers.get('X-Claude-Id', '')
            t = request.headers.get('X-Claude-T', '')
            n = request.headers.get('X-Claude-N', '')
            f = request.headers.get('X-Claude-Firma', '')
            if not (id_disp and t and n and f) or not re.fullmatch(r'[0-9a-fA-F]{8,64}', n):
                return self._err(401, 'Falta la firma del pedido.')
            try:
                t_num = int(t)
            except ValueError:
                return self._err(401, 'Hora del pedido no válida.')
            if abs(time.time() - t_num) > RELOJ_MAX:
                return self._err(401, 'La hora del celular no calza con la del PC.')
            clave, nombre = self.disp.clave(id_disp)
            if clave is None:
                return self._err(401, 'Este celular no está conectado. Vuelve a emparejarlo.')
            # 09-12 (VERSION 25): el techo de la app es alto por /archivos/subir; las demás rutas siguen con el de antes
            largo = request.content_length
            if request.path == '/archivos/subir':
                if largo is None:
                    return self._err(411, 'Falta el largo del archivo.')
                if largo > self._archivos().max_bytes():
                    return self._err(413, 'El archivo pasa del tope de %d MB.' % (
                        self._archivos().max_bytes() // (1024 * 1024)))
            elif largo is not None and largo > VOZ_MAX_BYTES + 4096:
                return self._err(413, 'Pedido demasiado grande.')
            elif largo is None and hasattr(request, '_client_max_size'):
                request._client_max_size = VOZ_MAX_BYTES + 4096
            cuerpo = await request.read()
            esperado = firma(clave, request.method, request.raw_path, t, n, cuerpo)
            if not hmac.compare_digest(esperado.encode('ascii'), f.lower().encode('utf-8', 'replace')):
                return self._err(401, 'Firma no válida.')
            ahora = time.time()
            with self.nonces_lock:
                for k in [k for k, v in self.nonces.items() if ahora - v > NONCE_SEG]:
                    del self.nonces[k]
                if (id_disp, n) in self.nonces:
                    return self._err(401, 'Pedido repetido.')
                self.nonces[(id_disp, n)] = ahora
            request['disp'] = id_disp
            request['disp_nombre'] = nombre
            request['disp_clave'] = clave
            if en_casa(request.remote):
                self.visto_casa[id_disp] = ahora      # solo pedidos con firma válida (VERSION 23, "casa reciente")
            return await handler(request)
        return mw

    # --- emparejar
    def codigo_nuevo(self):
        """Abre la ventana de emparejar: (código de 6 dígitos, [direcciones])."""
        with self.codigo_lock:
            c = '%06d' % secrets.randbelow(1000000)
            self.codigo = {'codigo': c, 'expira': time.time() + CODIGO_SEG, 'intentos': 0}
        return c, direcciones_locales(self.puerto)

    def codigo_vigente(self):
        with self.codigo_lock:
            return bool(self.codigo and time.time() < self.codigo['expira'])

    async def h_emparejar(self, request):
        try:
            cuerpo = await request.read()
            if len(cuerpo) > EMPAREJAR_MAX_BYTES:
                return self._err(413, 'Pedido demasiado grande.')
            d = json.loads(cuerpo.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError, RecursionError):
            return self._err(400, 'Pedido no válido.')
        if not isinstance(d, dict):
            return self._err(400, 'Pedido no válido.')
        codigo = re.sub(r'[^0-9]', '', str(d.get('codigo') or ''))
        with self.codigo_lock:
            v = self.codigo
            if not v or time.time() > v['expira']:
                self.codigo = None
                return self._err(403, 'No hay un código vigente. Dile a Claude "conecta mi celular".')
            v['intentos'] += 1
            ok = hmac.compare_digest(codigo, v['codigo'])
            if not ok:
                if v['intentos'] >= CODIGO_INTENTOS:
                    self.codigo = None
                    return self._err(403, 'Código incorrecto. Se acabaron los intentos: pide un código nuevo.')
                return self._err(403, 'Código incorrecto.')
            self.codigo = None                   # un código sirve una vez
        nuevo = self.disp.crear(d.get('nombre'))
        self.log('Celular: emparejé "%s" (%s)' % (nuevo['nombre'], request.remote), 'g')
        self._llamar('emparejado', nuevo['nombre'])
        return self._ok({'id': nuevo['id'], 'clave': nuevo['clave'], 'nombre_pc': self.nombre_pc,
                         'direcciones': direcciones_locales(self.puerto)})

    # --- utilidades
    def _llamar(self, nombre, *args):
        f = getattr(self.api, nombre, None)
        if f is None:
            return None
        try:
            return f(*args)
        except Exception as e:
            self.log('Celular: falló %s (%s)' % (nombre, str(e)[:120]), 'a')
            return None

    async def _json(self, request):
        cuerpo = await request.read()
        if len(cuerpo) > 64 * 1024:
            raise ValueError('demasiado largo')
        d = json.loads(cuerpo.decode('utf-8') or '{}')
        if not isinstance(d, dict):
            raise ValueError('no es un objeto')
        return d

    def escuchando(self):
        """¿Hay algún celular conectado a /eventos (ahora o hace poco)?"""
        return self.esperando > 0 or time.time() - self.ultimo_poll < ESCUCHA_SEG

    def publicar(self, tipo, **datos):
        return self.eventos.publicar(tipo, **datos)

    # --- rutas
    async def h_hola(self, request):
        info = self._llamar('info') or {}
        datos = dict({'ok': True, 'nombre_pc': self.nombre_pc, 'version': VERSION}, **{
            k: info.get(k) for k in ('personaje', 'personalidad', 'voz', 'modo')})
        # 01-11: direcciones ACTUALES del PC (el router le cambia la de la casa por DHCP: .83 -> .90) para que la
        # app 1.3 actualice la suya sola. "prueba" = HMAC con la clave del celular sobre su nonce: así la app sabe
        # que la lista viene de este PC y no de otro aparato de la red. La app 1.2 ignora estas claves.
        dirs = self._direcciones_actuales()
        clave = request.get('disp_clave')
        if clave:
            datos['direcciones'] = dirs
            datos['prueba'] = prueba_hola(clave, request.headers.get('X-Claude-N', ''), self.nombre_pc, dirs)
        return self._ok(datos)

    def _direcciones_actuales(self):
        """direcciones_locales() guardada 30 s (la app la pide cada pocos minutos)."""
        ahora = time.time()
        cache = getattr(self, '_dirs_cache', None)
        if cache and ahora - cache[0] < 30:
            return list(cache[1])
        dirs = direcciones_locales(self.puerto)
        self._dirs_cache = (ahora, dirs)
        return list(dirs)

    def _entrar_texto(self, texto, request):
        texto = re.sub(r'[\x00-\x1f\x7f]', ' ', str(texto or ''))
        texto = re.sub(r'\s+', ' ', texto).strip()[:TEXTO_MAX]
        if not texto:
            return None
        if not self._llamar('texto', texto, request.get('disp_nombre') or 'celular'):
            return None
        self.turnos += 1
        return self.turnos

    async def h_texto(self, request):
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        turno = self._entrar_texto(d.get('texto'), request)
        if turno is None:
            return self._err(400, 'No llegó texto (o Claude no lo pudo recibir).')
        return self._ok({'ok': True, 'turno': turno})

    async def h_voz(self, request):
        tipo = (request.content_type or '').lower()
        if tipo not in TIPOS_VOZ:
            return self._err(415, 'Formato de audio no soportado.')
        datos = await request.read()
        if not datos:
            return self._err(400, 'No llegó audio.')
        if len(datos) > VOZ_MAX_BYTES:
            return self._err(413, 'El audio es muy largo (máximo 30 segundos).')
        loop = asyncio.get_running_loop()
        try:
            muestras = await loop.run_in_executor(None, decodificar_voz, self.ffmpeg, datos)
        except Exception as e:
            self.log('Celular: no pude leer el audio (%s)' % str(e)[:120], 'a')
            return self._err(400, 'No pude leer el audio.')
        if len(muestras) < 16000 * 0.3:
            return self._err(422, 'No escuché nada.')
        texto = await loop.run_in_executor(None, self._llamar, 'transcribir', muestras)
        if not texto or not str(texto).strip():
            return self._err(422, 'No te entendí. Inténtalo otra vez.')
        turno = self._entrar_texto(texto, request)
        if turno is None:
            return self._err(500, 'Claude no pudo recibirlo.')
        return self._ok({'ok': True, 'texto': str(texto), 'turno': turno})

    async def h_eventos(self, request):
        try:
            desde = int(request.query.get('desde', '0') or 0)
        except ValueError:
            desde = 0
        self.esperando += 1
        try:
            fin = time.time() + ESPERA_EVENTOS
            while True:
                self.ultimo_poll = time.time()
                ultimo, eventos, viejo = self.eventos.desde(desde)
                if viejo:
                    est = self._llamar('estado_actual') or {}
                    ev = dict(est, n=ultimo, t=round(time.time(), 3), tipo='estado')
                    return self._ok({'ultimo': ultimo, 'eventos': [ev]})
                if eventos or time.time() >= fin:
                    return self._ok({'ultimo': ultimo, 'eventos': eventos})
                await asyncio.sleep(0.2)
        finally:
            self.esperando -= 1
            self.ultimo_poll = time.time()

    async def h_audio(self, request):
        from aiohttp import web
        aid = request.match_info.get('id', '')
        with self.audios_lock:
            a = self.audios.get(aid)
        if not a or not os.path.exists(a[0]):
            return self._err(404, 'Ese audio ya no está (se guardan 10 minutos).')
        with open(a[0], 'rb') as f:
            return web.Response(body=f.read(), content_type=a[1])

    async def h_acciones(self, request):
        return self._ok(self._llamar('acciones') or [])

    async def h_accion(self, request):
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        nombre = str(d.get('accion') or '')
        valor = d.get('valor')
        disponibles = {a.get('accion') for a in (self._llamar('acciones') or [])}
        if nombre not in disponibles:
            return self._err(404, 'Ese botón no existe.')
        desde = self.eventos.n
        ok = self._llamar('accion', nombre, valor)
        if not ok:
            return self._err(400, 'No pude hacer eso.')
        # lo primero que Claude diga después del botón (hasta 6 s); si tarda más, llega igual por /eventos
        dijo = ''
        fin = time.time() + 6
        while time.time() < fin and not dijo:
            await asyncio.sleep(0.15)
            _, evs, _ = self.eventos.desde(desde)
            dijo = next((e.get('texto', '') for e in evs if e.get('tipo') == 'dice'), '')
        return self._ok({'ok': True, 'dijo': dijo})

    async def h_trabajo(self, request):
        """05-11: pestaña Trabajo de la app 1.4. Solo lee datos locales (0 tokens); api.trabajo() si Claudia la da."""
        loop = asyncio.get_running_loop()
        if getattr(self.api, 'trabajo', None) is not None:
            r = await loop.run_in_executor(None, self._llamar, 'trabajo')
        else:
            fuentes = getattr(self.api, 'trabajo_fuentes', None)
            try:
                r = await loop.run_in_executor(None, resumen_trabajo, fuentes)
            except Exception as e:
                self.log('Celular: falló /trabajo (%s)' % str(e)[:120], 'a')
                r = None
        if not r:
            return self._err(500, 'No pude leer tus datos de trabajo.')
        return self._ok(r)

    # --- 11-11: apartado Ofertas (app 1.6)
    def _ofertas_vencida(self):
        """Suelta la marca si una actualización lleva más de OFERTAS_MAX_S (colgada)."""
        c = self.ofertas_corriendo
        if c and self.reloj() - c['inicio'] > OFERTAS_MAX_S:
            self.ofertas_corriendo = None

    def estado_ofertas(self):
        """Lo que GET /ofertas suma a los datos: si está actualizando y cuánto falta para poder pedir otra vez."""
        ahora = self.reloj()
        with self.ofertas_lock:
            self._ofertas_vencida()
            c = self.ofertas_corriendo
            espera = {k: max(0, int(OFERTAS_ESPERA_S[k] - (ahora - self.ofertas_ultima.get(k, -1e12))))
                      for k in OFERTAS_CATEGORIAS}
            res = dict(self.ofertas_resultado) if self.ofertas_resultado else None
        return {'actualizando': bool(c), 'actualizando_cats': list(c['categorias']) if c else [],
                'espera_s': espera, 'ultima_actualizacion': res}

    def pedir_actualizar_ofertas(self, categoria='todo'):
        """(código HTTP, datos). Lanza la revisión en un hilo aparte; una a la vez y con espera mínima."""
        categoria = str(categoria or 'todo').strip().lower()
        if categoria not in ('todo',) + OFERTAS_CATEGORIAS:
            return 400, {'error': 'Categoría no válida.'}
        if getattr(self.api, 'ofertas_actualizar', None) is None:
            return 404, {'error': 'Claudia no tiene esta función todavía: reinícialo.'}
        pedidas = list(OFERTAS_CATEGORIAS) if categoria == 'todo' else [categoria]
        ahora = self.reloj()
        with self.ofertas_lock:
            self._ofertas_vencida()
            if self.ofertas_corriendo:
                return 409, {'error': 'Ya estoy actualizando; espera a que termine.', 'actualizando': True}
            omitidas = {}
            for k in pedidas:
                falta = OFERTAS_ESPERA_S[k] - (ahora - self.ofertas_ultima.get(k, -1e12))
                if falta > 0:
                    m = max(1, int((falta + 59) // 60))
                    omitidas[k] = 'Se revisó hace poco; espera %d min%s.' % (
                        m, ' (cada revisión de aires usa Haiku)' if k == 'aires' else '')
            van = [k for k in pedidas if k not in omitidas]
            if not van:
                return 429, {'error': ' '.join(omitidas.values()), 'omitidas': omitidas}
            self.ofertas_corriendo = {'categorias': van, 'inicio': ahora}
            for k in van:
                self.ofertas_ultima[k] = ahora
        threading.Thread(target=self._hilo_ofertas, args=(van,), name='celular_ofertas', daemon=True).start()
        self.log('Celular: actualizar ofertas (%s)' % ', '.join(van), 'g')
        return 202, {'ok': True, 'actualizando': True, 'categorias': van, 'omitidas': omitidas}

    def _hilo_ofertas(self, cats):
        res = None
        try:
            res = self.api.ofertas_actualizar(tuple(cats))
        except Exception as e:
            self.log('Celular: falló actualizar ofertas (%s)' % str(e)[:120], 'a')
            res = {k: 'error' for k in cats}
        finally:
            with self.ofertas_lock:
                self.ofertas_corriendo = None
                self.ofertas_resultado = {'fin': self.reloj(), 'resultado': res if isinstance(res, dict) else {}}
            self.publicar('ofertas', listo=True)

    async def h_ofertas(self, request):
        """GET /ofertas: solo lee lo guardado (0 tokens)."""
        loop = asyncio.get_running_loop()
        try:
            if getattr(self.api, 'ofertas', None) is not None:
                r = await loop.run_in_executor(None, self.api.ofertas)
            else:
                mis_ofertas = None
                r = await loop.run_in_executor(None, mis_ofertas.leer_todo)
        except Exception as e:
            self.log('Celular: falló /ofertas (%s)' % str(e)[:120], 'a')
            r = None
        if not isinstance(r, dict):
            return self._err(500, 'No pude leer las ofertas guardadas.')
        r = dict(r, **self.estado_ofertas())
        rev = r.pop('revisando', None) or {}
        extra = [k for k, v in rev.items() if v and k in OFERTAS_CATEGORIAS and k not in r['actualizando_cats']]
        if extra:                                # una revisión automática (o por voz) corriendo en el PC
            r['actualizando_cats'] = r['actualizando_cats'] + extra
            r['actualizando'] = True
        return self._ok(r)

    async def h_ofertas_actualizar(self, request):
        """POST /ofertas/actualizar {"categoria": "todo"|"aires"|"pc"|"steam"} (firmado, como todo lo demás)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        codigo, datos = self.pedir_actualizar_ofertas(d.get('categoria', 'todo'))
        from aiohttp import web
        return web.json_response(datos, status=codigo, dumps=lambda x: json.dumps(x, ensure_ascii=False))

    # --- 16-11 (app 1.13): "Mis productos" en Ofertas (mis_productos.py)
    async def h_productos(self, request):
        """GET /ofertas/productos: la lista unificada (lo guardado, 0 tokens)."""
        if getattr(self.api, 'productos', None) is None:
            return self._err(404, 'Claudia no tiene esta función todavía: reinícialo.')
        loop = asyncio.get_running_loop()
        try:
            r = await loop.run_in_executor(None, self.api.productos)
        except Exception as e:
            self.log('Celular: falló /ofertas/productos (%s)' % str(e)[:120], 'a')
            r = None
        if not isinstance(r, dict):
            return self._err(500, 'No pude leer tus productos.')
        return self._ok(r)

    def pedir_productos(self, d):
        """(código, datos) para POST /ofertas/productos. Revisa la forma del pedido; el contenido lo valida
 mis_productos. "buscar" de un aire, componente o juego = Actualizar de su categoría (mismos topes)."""
        if not isinstance(d, dict):
            return 400, {'error': 'Pedido no válido.'}
        acc = str(d.get('accion') or '').strip().lower()
        if acc not in ('agregar', 'modificar', 'eliminar', 'buscar'):
            return 400, {'error': 'Acción no válida.'}
        permitidas = {'accion', 'id', 'nombre', 'precio_max', 'categoria', 'pausado'}
        if set(d) - permitidas:
            return 400, {'error': 'Pedido no válido.'}
        for k in ('id', 'nombre', 'categoria'):
            if k in d and d[k] is not None and (not isinstance(d[k], str) or len(d[k]) > 120):
                return 400, {'error': 'Pedido no válido.'}
        if 'precio_max' in d and d['precio_max'] is not None and (
                isinstance(d['precio_max'], bool) or not isinstance(d['precio_max'], (int, float, str))
                or len(str(d['precio_max'])) > 16):
            return 400, {'error': 'Pedido no válido.'}
        if acc != 'agregar' and not re.match(r'^(?:p_[0-9a-f]{8}|aires:[a-z0-9_]{1,40}|pc:\d{1,9}|steam:\d{1,9})$',
                                             str(d.get('id') or '')):
            return 400, {'error': 'Producto no válido.'}
        if acc == 'buscar' and not str(d['id']).startswith('p_'):
            cat = str(d['id']).split(':')[0]
            return self.pedir_actualizar_ofertas(cat)
        if getattr(self.api, 'productos_cambiar', None) is None:
            return 404, {'error': 'Claudia no tiene esta función todavía: reinícialo.'}
        r = self.api.productos_cambiar(dict(d, accion=acc))
        if not (isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict)):
            return 500, {'error': 'No pude guardar el cambio.'}
        if r[0] < 300:
            self.publicar('ofertas', listo=True)
        return r

    async def h_productos_cambiar(self, request):
        """POST /ofertas/productos (firmado, como todo lo demás)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        loop = asyncio.get_running_loop()
        try:
            codigo, datos = await loop.run_in_executor(None, self.pedir_productos, d)
        except Exception as e:
            self.log('Celular: falló /ofertas/productos (%s)' % str(e)[:120], 'a')
            codigo, datos = 500, {'error': 'No pude guardar el cambio.'}
        self.log('Celular: mis productos %s -> %s' % (str(d.get('accion'))[:12] if isinstance(d, dict) else '?',
                                                      codigo), 'g')
        from aiohttp import web
        return web.json_response(datos, status=codigo, dumps=lambda x: json.dumps(x, ensure_ascii=False))

    async def h_enlace(self, request):
        """POST /enlace {"url": "https://..."} (firmado). 12-11, idea 81: Claudia lo revisa con las reglas de Brave
 (enlaces_remotos.py) y lo abre en el PC, o pregunta "¿Lo abro?" si no conoce la página. Solo http/https."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        url = str(d.get('url') or '').strip()
        if not re.match(r'^https?://', url, re.I) or len(url) > 2000:
            return self._err(400, 'Solo enlaces que empiezan con http o https.')
        if getattr(self.api, 'enlace', None) is None:
            return self._err(404, 'Claudia no tiene esta función todavía: reinícialo.')
        loop = asyncio.get_running_loop()
        try:
            r = await loop.run_in_executor(None, self.api.enlace, url)
        except Exception as e:
            self.log('Celular: falló /enlace (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude abrir el enlace.')
        if not isinstance(r, dict):
            return self._err(500, 'No pude abrir el enlace.')
        self.log('Celular: enlace recibido (%s)' % r.get('estado'), 'g')
        return self._ok(r)

    async def h_chibi_estado(self, request):
        loop = asyncio.get_running_loop()
        est = self._llamar('estado_chibi') or {}
        r = await loop.run_in_executor(None, cuadros_chibi, est)
        return self._ok(r)

    async def h_buzon(self, request):
        """15-11 tarde (app 1.11): GET /buzon = lo que llegó al buzón (memoria\\buzon_celular\\historial.json, los
 últimos 50, el más nuevo primero). Solo lee ese archivo fijo (0 tokens); firmado como todas las rutas."""
        loop = asyncio.get_running_loop()
        try:
            if getattr(self.api, 'buzon', None) is not None:
                r = await loop.run_in_executor(None, self.api.buzon)
            else:
                import buzon_celular
                r = await loop.run_in_executor(None, buzon_celular.datos_app)
        except Exception as e:
            self.log('Celular: falló /buzon (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude leer el buzón.')
        if not isinstance(r, dict):
            return self._err(500, 'No pude leer el buzón.')
        return self._ok(r)

    async def h_calendario(self, request):
        """19-11 (app 1.14): GET /calendario?desde=AAAA-MM-DD&hasta=AAAA-MM-DD[&forzar=1] = plan por día (reuniones del
 Calendario solo lectura, encargos, tareas sugeridas, pendientes de información). 0 tokens; firmado."""
        import semana
        try:
            desde, hasta = semana.rango_pedido(request.query.get('desde', ''), request.query.get('hasta', ''))
        except ValueError as e:
            return self._err(400, str(e))
        forzar = request.query.get('forzar', '') in ('1', 'true')
        loop = asyncio.get_running_loop()
        try:
            if getattr(self.api, 'calendario', None) is not None:
                r = await loop.run_in_executor(None, self.api.calendario, desde, hasta, forzar)
            else:
                r = await loop.run_in_executor(None, lambda: semana.calendario_app(
                    desde, hasta, fuentes=getattr(self.api, 'calendario_fuentes', None), forzar=forzar))
        except Exception as e:
            self.log('Celular: falló /calendario (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude armar el calendario.')
        if not isinstance(r, dict):
            return self._err(500, 'No pude armar el calendario.')
        return self._ok(r)

    async def h_semana_tarea(self, request):
        """19-11 (app 1.14): POST /semana/tarea {"id": "t_xxxxxxxxxx"|"p_...", "hecha": bool, "fecha": "AAAA-MM-DD"} =
 marcar una tarea sugerida como hecha (o un pendiente de información como recibido). Con {"mover": true, "fecha"}
 la cambia de día (solo tareas de Claude; nunca eventos del Calendario). Se guarda en
 memoria\\semana_tareas.json (Claude lo lee al armar el plan y al decir "¿qué tengo el jueves?")."""
        import semana
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        if set(d) - {'id', 'hecha', 'fecha', 'mover'}:
            return self._err(400, 'Pedido no válido.')
        ruta = getattr(self.api, 'semana_tareas_ruta', None)
        loop = asyncio.get_running_loop()
        try:
            if d.get('mover') is True:
                r = await loop.run_in_executor(None, lambda: semana.mover_tarea(d.get('id'), d.get('fecha'), ruta=ruta))
            else:
                fecha = d.get('fecha') if isinstance(d.get('fecha'), str) and len(d.get('fecha')) <= 10 else None
                r = await loop.run_in_executor(None, lambda: semana.marcar_tarea(d.get('id'), d.get('hecha'), fecha,
                                                                                ruta=ruta))
        except ValueError as e:
            return self._err(400, str(e))
        except Exception as e:
            self.log('Celular: falló /semana/tarea (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude guardar la tarea.')
        self.log('Celular: tarea %s %s' % (r['id'], 'movida al ' + r['fecha'] if d.get('mover') is True else
                                          ('hecha' if r['hecha'] else 'pendiente otra vez')), 'g')
        self.publicar('calendario', desde='', hasta='', tarea=r['id'], hecha=r['hecha'])
        return self._ok(dict(r, ok=True))

    # --- 21-11 (app 1.17): resumen de una reunión del calendario, IGUAL que la ventana del PC (avatar3d\calendario.html):
    # reunion_resumen.py "resumen" (local, 0 tokens: proyecto, asistentes, invitación, compromisos del resumen anterior,
    # encargos y pendientes) y "detalle" (botón "Preparar con más detalle" = preparar_reunion.preparar, 1 Haiku solo
    # lectura, con SU tope diario calendario_detalle_max_dia). Ambos en un proceso aparte (como main.js): el detalle
    # cambia por un momento preparar_reunion.reunion_anterior y puede tardar 1-2 min, así que nunca dentro de Claudia.
    # El detalle responde enseguida "preparando" (la app espera 25 s por pedido) y avisa con el evento "calendario_reunion".
    _REU_ID = re.compile(r'^r_[0-9a-f]{10}$')
    _REU_FECHA = re.compile(r'^\d{4}-\d{2}-\d{2}$')

    def _reunion_cli(self, accion, fecha, rid, tope):
        api = getattr(self.api, 'reunion_' + accion, None)        # pruebas: respuesta falsa sin correr nada
        if api is not None:
            return api(fecha, rid)
        py = os.path.join(BASE, 'venv', 'Scripts', 'python.exe')
        env = dict(os.environ, PYTHONIOENCODING='utf-8', TMP=TMP, TEMP=TMP)
        try:
            p = subprocess.run([py, '-X', 'utf8', os.path.join(BASE, 'reunion_resumen.py'), accion, fecha, rid],
                               cwd=BASE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=tope, env=env,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            d = json.loads(p.stdout.decode('utf-8', 'replace') or '{}')
        except subprocess.TimeoutExpired:
            return {'ok': False, 'error': 'Se demoró demasiado; prueba otra vez en un rato.'}
        except Exception:
            d = None
        return d if isinstance(d, dict) else {'ok': False, 'error': 'No pude armar el resumen en este momento.'}

    def _reunion_valida(self, fecha, rid):
        return isinstance(fecha, str) and isinstance(rid, str) and bool(self._REU_FECHA.match(fecha)) \
            and bool(self._REU_ID.match(rid))

    async def h_cal_reunion(self, request):
        """GET /calendario/reunion?fecha=AAAA-MM-DD&id=r_xxxxxxxxxx = de qué se va a hablar (0 tokens, solo lectura)."""
        fecha, rid = request.query.get('fecha', ''), request.query.get('id', '')
        if not self._reunion_valida(fecha, rid):
            return self._err(400, 'Reunión no válida.')
        loop = asyncio.get_running_loop()
        try:
            r = await loop.run_in_executor(None, self._reunion_cli, 'resumen', fecha, rid, 60)
        except Exception as e:
            self.log('Celular: falló /calendario/reunion (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude armar el resumen.')
        if not isinstance(r, dict):
            return self._err(500, 'No pude armar el resumen.')
        det = (getattr(self, '_reu_det', None) or {}).get(rid)
        if det:                                                # para que la app vea si ya se está preparando
            r = dict(r, detalle_estado=det['estado'])
        return self._ok(r)

    def _reu_estado(self, rid):
        det = (getattr(self, '_reu_det', None) or {}).get(rid)
        if not det:
            return {'ok': True, 'id': rid, 'estado': 'nada'}
        return dict({'ok': True, 'id': rid, 'estado': det['estado']}, **({'resultado': det['r']} if det.get('r') else {}))

    async def h_cal_reunion_estado(self, request):
        """GET /calendario/reunion/detalle?id=r_xxxxxxxxxx = 'nada' | 'preparando' | 'listo' (+ resultado)."""
        rid = request.query.get('id', '')
        if not self._REU_ID.match(rid):
            return self._err(400, 'Reunión no válida.')
        return self._ok(self._reu_estado(rid))

    async def h_cal_reunion_detalle(self, request):
        """POST /calendario/reunion/detalle {"fecha", "id"} = "Preparar con más detalle" (1 Haiku, tope del día en
 reunion_resumen.detalle; si ya se preparó hoy no gasta). Una a la vez; el resultado queda 30 min."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        if set(d) - {'fecha', 'id'} or not self._reunion_valida(d.get('fecha'), d.get('id')):
            return self._err(400, 'Reunión no válida.')
        fecha, rid = d['fecha'], d['id']
        if not hasattr(self, '_reu_det'):
            self._reu_det = {}
            self._reu_lock = threading.Lock()
        with self._reu_lock:
            ahora = time.time()
            for k in [k for k, v in self._reu_det.items() if v['estado'] != 'preparando' and ahora - v['t'] > 1800]:
                self._reu_det.pop(k, None)
            if any(v['estado'] == 'preparando' and ahora - v['t'] < 360 for v in self._reu_det.values()):
                if (self._reu_det.get(rid) or {}).get('estado') == 'preparando':
                    return self._ok(self._reu_estado(rid))
                return self._err(409, 'Ya estoy preparando otra reunión; espera un poquito.')
            self._reu_det[rid] = {'estado': 'preparando', 't': ahora, 'r': None}

        def correr():
            try:
                r = self._reunion_cli('detalle', fecha, rid, 300)
            except Exception as e:
                r = {'ok': False, 'error': 'No pude prepararla (%s).' % str(e)[:80]}
            with self._reu_lock:
                self._reu_det[rid] = {'estado': 'listo', 't': time.time(),
                                      'r': r if isinstance(r, dict) else {'ok': False, 'error': 'No pude prepararla.'}}
            self.log('Celular: reunión preparada con detalle (%s)' % ('ok' if (r or {}).get('ok') else 'sin éxito'), 'g')
            self.publicar('calendario_reunion', id=rid, estado='listo')
        self.log('Celular: preparo con detalle la reunión %s' % rid, 'g')
        threading.Thread(target=correr, daemon=True, name='celular-reunion-detalle').start()
        return self._ok({'ok': True, 'id': rid, 'estado': 'preparando'})

    async def h_pc(self, request):
        """16-11 (app 1.13): GET /pc = pestaña PC (uso, discos y salud del SSD, qué suena, volumen, estado de Claudia).
 Solo lectura, 0 tokens, firmado como todas las rutas; nada de capturas, ventanas, claves ni mensajes."""
        loop = asyncio.get_running_loop()
        try:
            if getattr(self.api, 'pc', None) is not None:
                r = await loop.run_in_executor(None, self.api.pc)
            else:
                info = self._llamar('info') or {}
                est = self._llamar('estado_actual') or {}
                r = await loop.run_in_executor(None, resumen_pc, info, est, getattr(self.api, 'pc_fuentes', None))
        except Exception as e:
            self.log('Celular: falló /pc (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude leer el estado del PC.')
        if not isinstance(r, dict):
            return self._err(500, 'No pude leer el estado del PC.')
        return self._ok(r)

    # --- 04-12 (VERSION 24, app 1.36): pestaña Dieta (dieta.py). Firmado por _mw_firma como todo. api.dieta() da los
    # datos (solo lectura) y api.dieta_anotar(texto, nombre) -> (código, dict) anota UNA comida escrita. Con
    # `dieta_activa` false, dieta.py devuelve {activa: false, mensaje} y 409 sin guardar nada. Sin la api = Claudia
    # viejo: 404 "reinícialo".
    async def h_dieta(self, request):
        """GET /dieta = calorías de hoy y meta, comidas anotadas, últimos 7 días, plan guardado y peso. Solo lee."""
        if getattr(self.api, 'dieta', None) is None:
            return self._err(404, 'Claudia no tiene la dieta en la app: reinícialo.')
        loop = asyncio.get_running_loop()
        r = await loop.run_in_executor(None, self._llamar, 'dieta')
        if not isinstance(r, dict):
            return self._err(500, 'No pude leer la dieta.')
        return self._ok(r)

    async def h_dieta_anotar(self, request):
        """POST /dieta/anotar {"texto": "arroz con pollo"} = anotar lo que comió (texto, máx. 200 letras)."""
        if getattr(self.api, 'dieta_anotar', None) is None:
            return self._err(404, 'Claudia no tiene la dieta en la app: reinícialo.')
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido no válido.')
        texto = d.get('texto')
        if not isinstance(texto, str):
            return self._err(400, 'Falta qué comiste.')
        texto = re.sub(r'[\x00-\x1f\x7f]', ' ', texto)
        texto = re.sub(r'\s+', ' ', texto).strip()
        if not texto:
            return self._err(400, 'Escribe qué comiste, por ejemplo "arroz con pollo".')
        if len(texto) > 200:
            return self._err(400, 'Es muy largo: escríbelo más corto (máximo 200 letras).')
        loop = asyncio.get_running_loop()
        r = await loop.run_in_executor(None, self._llamar, 'dieta_anotar', texto,
                                       request.get('disp_nombre') or 'celular')
        if not (isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict)):
            return self._err(500, 'No pude anotar la comida.')
        codigo, datos = r
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude anotar la comida.'))
        return self._ok(datos)

    async def h_comandos(self, request):
        """13-11: GET /comandos = la chuleta de comandos de voz (informes/comandos_de_voz.html, ?formato=md el .md).
 Solo lee ese archivo fijo (la ruta no viene del pedido); firmado como todas las rutas."""
        from aiohttp import web
        md = request.query.get('formato', 'html') == 'md'
        ruta = COMANDOS_MD if md else COMANDOS_HTML
        loop = asyncio.get_running_loop()
        try:
            datos = await loop.run_in_executor(None, _leer_bytes, ruta)
        except FileNotFoundError:
            return self._err(404, 'Todavía no está la lista de comandos.')
        except Exception as e:
            self.log('Celular: falló /comandos (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude leer la lista de comandos.')
        return web.Response(body=datos, content_type='text/markdown' if md else 'text/html', charset='utf-8',
                            headers={'Cache-Control': 'no-cache'})

    async def h_chibi_img(self, request):
        from aiohttp import web
        ruta = request.match_info.get('ruta', '')
        try:
            ancho = int(request.query.get('w', CHIBI_W))
        except ValueError:
            ancho = CHIBI_W
        formato = request.query.get('formato', 'webp')
        loop = asyncio.get_running_loop()
        try:
            datos, tipo = await loop.run_in_executor(None, imagen_chibi, ruta, ancho, formato)
        except (ValueError, FileNotFoundError):
            return self._err(404, 'No existe esa imagen.')
        except Exception as e:
            self.log('Celular: no pude achicar %s (%s)' % (ruta, e), 'a')
            return self._err(500, 'No pude preparar la imagen.')
        return web.Response(body=datos, content_type=tipo, headers={'Cache-Control': 'max-age=86400'})

    async def h_sonar_listo(self, request):
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            d = {}
        n = d.get('evento')
        if self.sonar_pendiente is None:
            return self._ok({'ok': True})
        self.sonar_pendiente = None
        self._llamar('sonar_listo', n)
        return self._ok({'ok': True})

    async def h_tele_resultado(self, request):
        """14-11 (app 1.8): la app cuenta si pudo mandar la señal a la tele (firmado, como todo). Claudia habla solo
 si falló (sin emisor infrarrojo o error)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        datos = {'accion': str(d.get('accion') or '')[:20], 'ok': bool(d.get('ok')),
                 'motivo': str(d.get('motivo') or '')[:80], 'evento': d.get('evento')}
        self._llamar('tele_resultado', datos)
        return self._ok({'ok': True})

    async def h_ventilador(self, request):
        """15-11 (app 1.12): GET /ventilador = señales guardadas del ventilador (memoria\ventilador_ir.json) + estado de
 la búsqueda. Solo lectura, 0 tokens; firmado como todo."""
        r = self._llamar('ventilador')
        if not isinstance(r, dict):
            return self._err(404, 'Claudia no tiene lo del ventilador: reinícialo.')
        return self._ok(r)

    async def h_ventilador_orden(self, request):
        """15-11 (app 1.12): botones de la búsqueda de la señal ("¡Se movió!", "El anterior", "Repetir", "No", "Parar",
 "Seguir", "buscar"). Solo esas palabras fijas (Claudia las revisa de nuevo)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        orden = str(d.get('orden') or '')[:20]
        if orden not in ('buscar', 'seguir', 'se_movio', 'si', 'no', 'anterior', 'siguiente', 'repite', 'parar',
                         'sigue'):
            return self._err(400, 'Orden desconocida.')
        loop = asyncio.get_running_loop()
        r = await loop.run_in_executor(None, self._llamar, 'ventilador_orden', orden)
        if not isinstance(r, dict):
            return self._err(404, 'Claudia no tiene lo del ventilador: reinícialo.')
        return self._ok(r)

    async def h_aire(self, request):
        """28-11 (app 1.23): GET /aire = cómo está el aire de la pieza (prendido, modo, temperaturas, velocidad,
 temporizador, automáticos). Solo lee (el aparato a lo más cada 15 s); firmado como todo."""
        loop = asyncio.get_running_loop()
        r = await loop.run_in_executor(None, self._llamar, 'aire')
        if not isinstance(r, dict):
            return self._err(404, 'Claudia no tiene lo del aire en la app: reinícialo.')
        return self._ok(r)

    async def h_aire_orden(self, request):
        """28-11 (app 1.23): POST /aire/orden {orden, valor}. Solo palabras fijas (aire_celular las revisa de nuevo);
 devuelve {ok, enviado, dijo, estado}. Claude no habla: la frase la muestra la app."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        orden = str(d.get('orden') or '')[:20]
        if orden not in ('prender', 'apagar', 'temp', 'modo', 'velocidad', 'apagar_en', 'quitar_timer', 'noche',
                         'auto', 'rapido', 'sleep', 'sleep_off'):   # 29-11: "rapido" = Enfriar rápido;
            # 04-12 (app 1.37): "sleep"/"sleep_off" = el sleep del aparato (botones de la app 1.37)
            return self._err(400, 'Orden desconocida.')
        valor = d.get('valor')
        if not (valor is None or isinstance(valor, (bool, int)) or (isinstance(valor, str) and len(valor) <= 20)):
            return self._err(400, 'Valor inválido.')
        loop = asyncio.get_running_loop()
        r = await loop.run_in_executor(None, self._llamar, 'aire_orden', orden, valor)
        if not (isinstance(r, tuple) and len(r) == 2 and isinstance(r[1], dict)):
            return self._err(404, 'Claudia no tiene lo del aire en la app: reinícialo.')
        codigo, datos = r
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude hacer eso.'))
        return self._ok(datos)

    # --- 29-11 (app 1.24): consolas de Claude Code (consolas_celular.py). Todo firmado por _mw_firma; la app además
    # pide huella/PIN para enviar (30-11: para entrar solo con consolas_huella_entrar). api.consolas_cfg() da los ajustes (sin ella = Claudia viejo: 404 "reinícialo").
    def _consolas_cfg(self):
        c = self._llamar('consolas_cfg')
        return c if isinstance(c, dict) else None

    def _consolas_listo(self):
        """(cfg, None) o (None, respuesta de error)."""
        cfg = self._consolas_cfg()
        if cfg is None:
            return None, self._err(404, 'Reinicia Claudia para ver las consolas aquí.')
        if not cfg.get('consolas_celular', True):
            return None, self._err(403, 'Lo de las consolas en el celular está apagado (consolas_celular).')
        return cfg, None

    async def h_consolas(self, request):
        """GET /consolas = sesiones de Claude Code abiertas + si se puede escribir con teclado ahora."""
        import consolas_celular as cc
        cfg, err = self._consolas_listo()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        try:
            lista = await loop.run_in_executor(None, cc.listar)
            motivo = await loop.run_in_executor(None, lambda: cc.permiso_teclado(
                cfg, request.remote, pase=self._consolas_pase_activo(request.get('disp'))))
        except Exception as e:
            self.log('Celular: falló /consolas (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude ver las consolas.')
        return self._ok({'consolas': [{k: s[k] for k in ('id', 'nombre', 'proyecto', 'estado', 'actualizado')}
                                      for s in lista],
                         'teclado': not motivo, 'teclado_motivo': motivo,
                         'mensaje': bool(cfg.get('consolas_mensaje', True)),
                         # 30-11 (VERSION 15): huella para ENTRAR solo si consolas_huella_entrar (para enviar, siempre)
                         'huella_entrar': bool(cfg.get('consolas_huella_entrar', False)),
                         'hora': time.strftime('%H:%M:%S')})

    async def h_consola_estado(self, request):
        """30-11 (VERSION 15, app 1.25): GET /consolas/estado?id= = pestaña "📋 Estado" de una consola (trabajando o
 esperando, pregunta pendiente, herramientas en curso, ayudantes, lista de avance, modelo y uso del plan)."""
        import consolas_celular as cc
        _, err = self._consolas_listo()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        try:
            ses = await loop.run_in_executor(None, cc.buscar, request.query.get('id', '')[:40])
            if ses is None:
                return self._err(404, 'Esa consola ya no está abierta.')
            r = await loop.run_in_executor(None, cc.estado, ses)
        except Exception as e:
            self.log('Celular: falló /consolas/estado (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude ver el estado de esa consola.')
        return self._ok(r)

    async def h_consola_ver(self, request):
        """GET /consolas/ver?id=<sesión>&desde=<u> = la conversación limpia (solo lo nuevo si se da `desde`)."""
        import consolas_celular as cc
        _, err = self._consolas_listo()
        if err is not None:
            return err
        sid = request.query.get('id', '')[:40]
        desde = request.query.get('desde', '')[:80] or None
        loop = asyncio.get_running_loop()
        try:
            ses = await loop.run_in_executor(None, cc.buscar, sid)
            if ses is None:
                return self._err(404, 'Esa consola ya no está abierta.')
            r = await loop.run_in_executor(None, cc.leer, sid, desde)
        except Exception as e:
            self.log('Celular: falló /consolas/ver (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude leer esa consola.')
        if r is None:
            r = {'items': [], 'completo': True, 'ultimo': '', 'pendiente_s': None}
        r['consola'] = {k: ses[k] for k in ('id', 'nombre', 'proyecto', 'estado', 'actualizado')}
        return self._ok(r)

    async def h_consola_pantalla(self, request):
        """GET /consolas/pantalla?id= = el texto que se ve en esa consola (con "pregunta" si espera una respuesta)."""
        import consolas_celular as cc
        _, err = self._consolas_listo()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        ses = await loop.run_in_executor(None, cc.buscar, request.query.get('id', '')[:40])
        if ses is None:
            return self._err(404, 'Esa consola ya no está abierta.')
        r = await loop.run_in_executor(None, cc.pantalla, ses)
        if not r.get('ok'):
            return self._err(500, r.get('error') or 'No pude leer la pantalla de esa consola.')
        return self._ok(r)

    async def h_consola_foto(self, request):
        """GET /consolas/foto?id= = foto SOLO de la ventana de esa consola ({png: base64}); nunca transmitiendo."""
        import consolas_celular as cc
        _, err = self._consolas_listo()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        ses = await loop.run_in_executor(None, cc.buscar, request.query.get('id', '')[:40])
        if ses is None:
            return self._err(404, 'Esa consola ya no está abierta.')
        trans = await loop.run_in_executor(None, cc._transmitiendo)
        ok, datos = await loop.run_in_executor(None, cc.foto, ses, trans)
        if not ok:
            return self._err(409, str(datos))
        return self._ok({'ok': True, 'png': base64.b64encode(datos).decode('ascii'), 'hora': time.strftime('%H:%M:%S')})

    async def h_consola_escribir(self, request):
        """POST /consolas/escribir {id, texto, modo: teclado|mensaje}. Queda en informes\\consolas_celular.log."""
        import consolas_celular as cc
        cfg, err = self._consolas_listo()
        if err is not None:
            return err
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        modo = str(d.get('modo') or 'teclado')[:10]
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: cc.escribir(
            str(d.get('id') or '')[:40], str(d.get('texto') or '')[:cc.TEXTO_MAX + 10], modo, cfg,
            ip=request.remote, disp=request.get('disp_nombre'),
            pase=self._consolas_pase_activo(request.get('disp'))))
        self.log('Celular: consola %s (%s) -> %s' % (modo, request.get('disp_nombre') or '?', codigo),
                 'g' if codigo < 400 else 'a')
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(datos)

    async def h_consola_tecla(self, request):
        """POST /consolas/tecla {id, tecla: 1|2|3|esc|enter|arriba|abajo|tab|espacio} para contestar preguntas."""
        import consolas_celular as cc
        cfg, err = self._consolas_listo()
        if err is not None:
            return err
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: cc.tecla(
            str(d.get('id') or '')[:40], str(d.get('tecla') or '')[:10], cfg, ip=request.remote,
            disp=request.get('disp_nombre'), pase=self._consolas_pase_activo(request.get('disp'))))
        self.log('Celular: consola tecla %s -> %s' % (str(d.get('tecla'))[:10], codigo), 'g' if codigo < 400 else 'a')
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(datos)

    async def h_consolas_proyectos(self, request):
        """30-11 (VERSION 16, app 1.27): GET /consolas/proyectos = lo que se puede abrir con "➕ Abrir consola" (Claude
 (Claudia) + la lista de "abre Claude Code de el trabajo") y si ahora se puede (juego / transmisión)."""
        import consolas_celular as cc
        cfg, err = self._consolas_listo()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        try:
            lista = await loop.run_in_executor(None, cc.proyectos_abrir)
            motivo = await loop.run_in_executor(None, lambda: cc.permiso_abrir(
                cfg, pase=self._consolas_pase_activo(request.get('disp'))))
        except Exception as e:
            self.log('Celular: falló /consolas/proyectos (%s)' % str(e)[:120], 'a')
            return self._err(500, 'No pude ver la lista de proyectos.')
        return self._ok({'proyectos': lista, 'abrir': not motivo, 'motivo': motivo})

    async def h_consolas_abrir(self, request):
        """30-11 (VERSION 16): POST /consolas/abrir {proyecto} = abre una consola de Claude Code nueva en el PC (igual
 que por voz). Solo nombres de la lista; con juego o transmitiendo = 403; tope 3/min = 429. Queda en el registro."""
        import consolas_celular as cc
        cfg, err = self._consolas_listo()
        if err is not None:
            return err
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: cc.abrir(
            str(d.get('proyecto') or '')[:120], cfg, ip=request.remote, disp=request.get('disp_nombre'),
            pase=self._consolas_pase_activo(request.get('disp'))))
        self.log('Celular: abrir consola %s (%s) -> %s' % (str(d.get('proyecto'))[:40], request.get('disp_nombre') or '?',
                                                          codigo), 'g' if codigo < 400 else 'a')
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(datos)

    # --- 14-12: la CLAVE del celular levanta por 10 min los límites de juego de las consolas (escribir/teclas/abrir).
    # La transmisión NUNCA se levanta (la consola saldría en la pantalla principal). La firma HMAC de _mw_firma y la
    # huella siguen igual: el pase solo reemplaza la regla "hay un juego abierto" dentro de consolas_celular (se le
    # pasa pase=True). La clave se compara con el hash PBKDF2 guardado en memoria\clave_celular.bin (clave_celular.py);
    # nunca se registra ni se imprime.
    def _consolas_pase_activo(self, disp):
        return self.consolas_pase.get(disp, 0) >= time.time()

    async def h_consolas_clave(self, request):
        """POST /consolas/clave {clave}: si es correcta, pase de 10 min para ESTE celular. 5 malas = bloqueo 15 min."""
        import clave_celular
        disp = request.get('disp') or ''
        ahora = time.time()
        hasta = self.consolas_bloqueo.get(disp, 0)
        if hasta > ahora:
            mins = int((hasta - ahora) // 60) + 1
            self.log('Celular: clave bloqueada (%s), faltan ~%d min' % (disp[:8], mins), 'a')
            return self._err(429, 'Demasiados intentos: espera %d min.' % mins)
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        if not clave_celular.hay():
            return self._err(409, 'No hay una clave configurada en el PC. Créala con fijar_clave_celular.py.')
        if not clave_celular.verificar(str(d.get('clave') or '')):
            n = self.consolas_intentos.get(disp, 0) + 1
            self.consolas_intentos[disp] = n
            self.log('Celular: clave incorrecta (%s) intento %d' % (disp[:8], n), 'a')
            if n >= CONSOLAS_INTENTOS:
                self.consolas_bloqueo[disp] = ahora + CONSOLAS_BLOQUEO_S
                self.consolas_intentos[disp] = 0
                self.log('Celular: bloqueo por clave (%s) 15 min' % disp[:8], 'a')
                return self._err(403, 'clave incorrecta. Bloqueado 15 min por %d intentos.' % CONSOLAS_INTENTOS)
            return self._err(403, 'clave incorrecta.')
        self.consolas_intentos[disp] = 0
        self.consolas_bloqueo.pop(disp, None)
        vence = ahora + CONSOLAS_PASE_S
        self.consolas_pase[disp] = vence
        self.log('Celular: clave correcta (%s), consolas por 10 min' % disp[:8], 'g')
        return self._ok({'ok': True, 'vence': vence})

    async def h_consolas_clave_estado(self, request):
        """GET /consolas/clave = {pase_activo, vence, bloqueado, hay_clave}."""
        import clave_celular
        disp = request.get('disp') or ''
        ahora = time.time()
        vence = self.consolas_pase.get(disp, 0)
        activo = vence >= ahora
        bloq = self.consolas_bloqueo.get(disp, 0)
        return self._ok({'pase_activo': activo,
                         'vence': vence if activo else 0,
                         'bloqueado': bloq > ahora,
                         'bloqueado_hasta': bloq if bloq > ahora else 0,
                         'hay_clave': clave_celular.hay()})

    # --- 02-12 (VERSION 21, app 1.33): HUELLA del celular para lo muy delicado (huella_celular.py). Todo firmado por
    # _mw_firma (HMAC del celular emparejado) y además: registrar solo desde la casa y con "sí" en el PC; responder =
    # firma de la llave del Keystore (huella en cada uso) sobre el desafío de un solo uso.
    def _huella_gestor(self):
        g = self._llamar('huella')
        if g is None:
            return None, self._err(404, 'Esto necesita que Claudia se reinicie (versión nueva).')
        return g, None

    async def h_huella(self, request):
        g, err = self._huella_gestor()
        if err is not None:
            return err
        return self._ok(g.estado(request.get('disp')))

    async def h_huella_pendiente(self, request):
        g, err = self._huella_gestor()
        if err is not None:
            return err
        return self._ok({'desafios': g.pendientes_app()})

    async def h_huella_registrar(self, request):
        g, err = self._huella_gestor()
        if err is not None:
            return err
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: g.pedir_registro(
            request.get('disp'), request.get('disp_nombre'), d.get('llave'), d.get('prueba'), self._casa(request)))
        self.log('Celular: registrar huella de %s (%s) -> %s' % (request.get('disp_nombre') or '?', request.remote,
                                                                 codigo), 'g' if codigo < 400 else 'a')
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(datos)

    async def h_huella_responder(self, request):
        g, err = self._huella_gestor()
        if err is not None:
            return err
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: g.responder(request.get('disp'), d))
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(datos)

    async def h_huella_borrar(self, request):
        g, err = self._huella_gestor()
        if err is not None:
            return err
        loop = asyncio.get_running_loop()
        codigo, datos = await loop.run_in_executor(None, lambda: g.borrar(request.get('disp')))
        return self._ok(datos) if codigo < 400 else self._err(codigo, str(datos.get('error') or 'No pude.'))

    # --- 02-12 (VERSION 22, app 1.34): TECLADO Y MOUSE desde el celular (control_remoto.py; quinta excepción de
    # CLAUDE.md). Es el usuario quien mueve y escribe desde la app; aquí solo se transmite. Todo firmado por _mw_firma.
    def _control_gestor(self):
        if self.control is not None:
            return self.control, None
        if getattr(self.api, 'control_cfg', None) is None:
            return None, self._err(404, 'Reinicia Claudia para usar el teclado y mouse desde aquí.')
        import control_remoto
        self.control = control_remoto.Gestor(cfg=lambda: self._llamar('control_cfg') or {}, log=self.log,
                                             inyector=self.control_inyector or control_remoto.Inyector())
        return self.control, None

    def _casa(self, request):
        """02-12 (VERSION 23): ¿el pedido viene de la casa? (o por Tailscale de un celular visto en la casa hace poco)"""
        return en_casa_o_reciente(request.remote, self.visto_casa.get(request.get('disp')))

    # --- 09-12 (VERSION 25, app 1.38): pasar archivos entre el celular y el PC (archivos_celular.py). Firmado por
    # _mw_firma como todo; fuera de casa además la huella registrada (pase de ARCHIVOS_PASE_S). Nunca abre lo recibido.
    def _archivos_cfg(self):
        c = self._llamar('archivos_cfg')
        return c if isinstance(c, dict) else {}

    def _archivos(self):
        if self.archivos_obj is None:
            import archivos_celular
            self.archivos_obj = archivos_celular.Archivos(
                max_mb=lambda: self._archivos_cfg().get('celular_archivos_max_mb', archivos_celular.MAX_MB_DEFECTO))
        return self.archivos_obj

    def _archivos_listo(self, request):
        """None si se puede mandar/bajar ahora; si no, la respuesta de error."""
        if getattr(self.api, 'archivos_cfg', None) is None:
            return self._err(404, 'Claudia no tiene esta función todavía: reinícialo.')
        if not self._archivos_cfg().get('celular_archivos', False):
            return self._err(403, 'Pasar archivos está apagado en el PC (celular_archivos).')
        if not self._casa(request) and self.archivos_pase.get(request.get('disp'), 0) < time.time():
            return self._err(403, 'Fuera de casa primero confirma con tu huella.')
        return None

    async def h_archivos(self, request):
        if getattr(self.api, 'archivos_cfg', None) is None:
            return self._err(404, 'Claudia no tiene esta función todavía: reinícialo.')
        cfg = self._archivos_cfg()
        a = self._archivos()
        disp = request.get('disp')
        casa = self._casa(request)
        activo = bool(cfg.get('celular_archivos', False))
        lista = await asyncio.get_running_loop().run_in_executor(None, a.lista) if activo else []
        return self._ok({'activo': activo, 'max_mb': a.max_bytes() // (1024 * 1024), 'casa': casa,
                         'huella': self._control_huella(disp) is not None,
                         'permiso': casa or self.archivos_pase.get(disp, 0) >= time.time(),
                         'carpeta_pc': 'Descargas\\Para el celular', 'lista': lista})

    async def h_archivos_permiso(self, request):
        """POST /archivos/permiso: en la casa no hace falta; fuera, desafío de huella (pase de 10 min)."""
        if getattr(self.api, 'archivos_cfg', None) is None:
            return self._err(404, 'Claudia no tiene esta función todavía: reinícialo.')
        if not self._archivos_cfg().get('celular_archivos', False):
            return self._err(403, 'Pasar archivos está apagado en el PC (celular_archivos).')
        disp = request.get('disp')
        if self._casa(request) or self.archivos_pase.get(disp, 0) >= time.time():
            return self._ok({'ok': True, 'estado': 'listo'})
        g = self._control_huella(disp)
        if g is None:
            return self._err(403, 'Fuera de casa necesitas la huella registrada en el PC (Ajustes > Huella). '
                                  'En la casa funciona sin huella.')

        def aprobado(_pub, disp=disp):
            self.archivos_pase[disp] = time.time() + ARCHIVOS_PASE_S
        d = g.pedir('archivos', 'Pasar archivos entre el celular y el PC (10 min)', al_aprobar=aprobado)
        if d is None:
            return self._err(503, 'No pude pedir la huella. Prueba de nuevo.')
        return self._ok({'ok': True, 'estado': 'huella', 'desafio': d})

    async def h_archivos_subir(self, request):
        """POST /archivos/subir?nombre=<nombre> con el archivo como cuerpo (ya leído y firmado por _mw_firma)."""
        err = self._archivos_listo(request)
        if err is not None:
            return err
        datos = await request.read()
        loop = asyncio.get_running_loop()
        codigo, r = await loop.run_in_executor(None, self._archivos().guardar, request.query.get('nombre', ''), datos)
        if codigo >= 400:
            self.log('Celular: archivo rechazado (%s)' % r.get('error'), 'a')
            return self._err(codigo, r.get('error') or 'No pude guardar el archivo.')
        self.log('Celular: llegó "%s" (%d KB) a Descargas\\Del celular' % (r['nombre'], max(1, r['tam'] // 1024)), 'g')
        self._llamar('archivo_recibido', r['nombre'])
        return self._ok(r)

    async def h_archivos_bajar(self, request):
        """GET /archivos/bajar?nombre=<nombre>: solo archivos sueltos de Downloads\\Para el celular."""
        from aiohttp import web
        err = self._archivos_listo(request)
        if err is not None:
            return err
        ruta, mal = self._archivos().ruta_para_bajar(request.query.get('nombre', ''))
        if ruta is None:
            return self._err(mal[0], mal[1])
        self.log('Celular: bajando "%s" al celular' % os.path.basename(ruta), 'g')
        return web.FileResponse(ruta, headers={'Content-Type': 'application/octet-stream',
                                               'X-Content-Type-Options': 'nosniff'})

    def _control_huella(self, disp):
        """El gestor de huella si ESTE celular tiene la huella registrada (y está encendida); si no, None."""
        g = self._llamar('huella')
        try:
            return g if g is not None and g.encendido() and g.llaves.de(disp) is not None else None
        except Exception:
            return None

    async def h_control(self, request):
        """GET /control = ¿se puede usar ahora? + si hay sesión abierta para este celular."""
        gc, err = self._control_gestor()
        if err is not None:
            return err
        casa = self._casa(request)
        loop = asyncio.get_running_loop()
        motivo = await loop.run_in_executor(None, gc.motivo_no, casa)
        huella = self._control_huella(request.get('disp')) is not None
        libre = gc.sin_clave()                       # 09-12: sin huella/PIN (decisión del usuario)
        if not motivo and not casa and not huella and not libre:
            motivo = 'Fuera de la casa hace falta la huella registrada (Ajustes > Huella para lo delicado).'
        return self._ok(dict(gc.estado(request.get('disp')), permitido=not motivo, motivo=motivo, en_casa=casa,
                             huella=huella, sin_clave=libre))

    async def h_control_abrir(self, request):
        """POST /control/abrir. Con huella registrada: devuelve un desafío de huella ("control") y la sesión se abre
 cuando la huella se verifica (POST /huella/responder). Sin huella: la app ya pidió su huella/PIN y solo vale
 desde la casa."""
        gc, err = self._control_gestor()
        if err is not None:
            return err
        disp, nombre, ip = request.get('disp'), request.get('disp_nombre'), request.remote
        casa = self._casa(request)
        loop = asyncio.get_running_loop()
        motivo = await loop.run_in_executor(None, gc.motivo_no, casa)
        if motivo:
            gc.anotar('negado', nombre or disp, ip, motivo)
            return self._err(403, motivo)
        if gc.sin_clave():                           # 09-12 "todo libre": se abre enseguida, solo con la firma de la app
            codigo, datos = await loop.run_in_executor(None, gc.abrir, disp, nombre, ip, casa, 'sin_clave')
            if codigo >= 400:
                return self._err(codigo, str(datos.get('error') or 'No pude.'))
            return self._ok(dict(datos, estado='abierta'))
        g = self._control_huella(disp)
        if g is not None:
            def aprobado(_pub, disp=disp, nombre=nombre, ip=ip, casa=casa):
                gc.abrir(disp, nombre, ip, casa, 'huella')
            d = g.pedir('control', 'Usar el celular como teclado y mouse del PC', al_aprobar=aprobado)
            if d is None:
                return self._err(503, 'No pude pedir la huella. Prueba de nuevo.')
            return self._ok({'ok': True, 'estado': 'huella', 'desafio': d})
        import clave_celular                         # sin huella: si el PC tiene PIN, hay que haberlo escrito
        if clave_celular.hay() and self.consolas_pase.get(disp or '', 0) < time.time():
            motivo = 'Escribe primero tu PIN del PC en Consolas (vale 10 minutos) y vuelve a conectar.'
            gc.anotar('negado', nombre or disp, ip, 'sin el PIN del PC')
            return self._err(403, motivo)
        codigo, datos = await loop.run_in_executor(None, gc.abrir, disp, nombre, ip, casa, 'pin_app')
        if codigo >= 400:
            return self._err(codigo, str(datos.get('error') or 'No pude.'))
        return self._ok(dict(datos, estado='abierta'))

    async def h_control_cerrar(self, request):
        gc, err = self._control_gestor()
        if err is not None:
            return err
        return self._ok({'ok': True, 'cerrada': gc.cerrar(request.get('disp'))})

    async def h_control_ws(self, request):
        """GET /control/ws: WebSocket (el saludo va firmado como cualquier pedido). Un mensaje JSON por evento."""
        from aiohttp import web, WSMsgType
        gc, err = self._control_gestor()
        if err is not None:
            return err
        disp = request.get('disp')
        if not gc.activa(disp):
            return self._err(403, 'Primero conecta (con tu huella o PIN).')
        loop = asyncio.get_running_loop()
        motivo = await loop.run_in_executor(None, gc.motivo_no, self._casa(request))
        if motivo:
            gc.cerrar(disp, motivo)
            return self._err(403, motivo)
        # VERSION 23: ping cada WS_PING_S (aiohttp corta si no llega el pong); la app da por muerta la conexión si pasan
        # 40 s sin nada del PC y reconecta sola (sin huella mientras la sesión siga viva).
        ws = web.WebSocketResponse(max_msg_size=16 * 1024, autoping=True, heartbeat=WS_PING_S)
        await ws.prepare(request)
        gc.conectado(disp, request.remote)
        await ws.send_str(json.dumps({'ok': True, 'listo': True}))

        async def vigilar():
            import control_remoto
            while not ws.closed:
                await asyncio.sleep(control_remoto.JUEGO_CADA_S)
                m = await loop.run_in_executor(None, gc.revisar)
                if m or not gc.activa(disp):
                    try:
                        await ws.send_str(json.dumps({'fin': True, 'error': m or 'La sesión se cerró.'},
                                                     ensure_ascii=False))
                        await ws.close()
                    except Exception:
                        pass
                    return
        vig = asyncio.ensure_future(vigilar())
        try:
            while True:
                try:
                    msg = await ws.receive(timeout=60)
                except asyncio.TimeoutError:
                    break                                        # la app no dio señales en 1 min: se corta el socket
                if msg.type != WSMsgType.TEXT:
                    break
                try:
                    d = json.loads(msg.data)
                except ValueError:
                    continue
                ok, error, cerrar = gc.mensaje(disp, d)
                if error:
                    await ws.send_str(json.dumps({'fin': cerrar, 'error': error}, ensure_ascii=False))
                if cerrar:
                    break
        finally:
            vig.cancel()
            try:
                gc.inyector.soltar_todo()
            except Exception:
                pass
            if not ws.closed:
                await ws.close()
        return ws

    async def h_ventilador_resultado(self, request):
        """15-11 (app 1.12): ¿salió la señal al ventilador? (Claudia habla solo si falló)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        datos = {'accion': str(d.get('accion') or '')[:20], 'ok': bool(d.get('ok')),
                 'motivo': str(d.get('motivo') or '')[:80], 'evento': d.get('evento')}
        self._llamar('ventilador_resultado', datos)
        return self._ok({'ok': True})

    async def h_ventilador_guardar(self, request):
        """16-11 (app 1.13): la app buscó la señal del ventilador SOLA (sin el PC) y manda lo encontrado para que
 memoria\\ventilador_ir.json quede igual que en el celular. Claudia revisa cada señal (ventilador_guardar)."""
        try:
            d = await self._json(request)
        except (ValueError, UnicodeDecodeError):
            return self._err(400, 'Pedido inválido.')
        r = self._llamar('ventilador_guardar', d)
        if not isinstance(r, dict):
            return self._err(404, 'Claudia no tiene lo del ventilador: reinícialo.')
        if not r.get('ok'):
            return self._err(400, r.get('texto') or 'Señal inválida.')
        return self._ok(r)

    # --- lo que Claudia publica
    def sonar(self, motivo='encontrar'):
        """Hace sonar el celular. False si ningún celular está escuchando."""
        if not self.escuchando():
            return False
        self.sonar_pendiente = self.publicar('sonar', motivo=motivo)
        return True

    def dice(self, texto, audio=None, musica=False):
        """Frase de Claude. `audio`: ruta del wav/mp3 ya sintetizado (se copia enseguida: Claudia lo borra al terminar de
 sonar) o None. Pasa por un solo hilo, así los eventos "dice" salen en el mismo orden en que habló.
 30-11: `musica` True = audio de un meme (mejor calidad y "meme": true en el evento)."""
        copia = None
        if audio and os.path.exists(audio):
            try:
                os.makedirs(TMP_AUDIO, exist_ok=True)
                copia = os.path.join(TMP_AUDIO, 'src_%s%s' % (uuid.uuid4().hex, os.path.splitext(audio)[1]))
                shutil.copyfile(audio, copia)
            except OSError as e:
                self.log('Celular: no pude copiar el audio (%s)' % e, 'a')
                copia = None
        if self.cola_dice is None:               # (sin hilo: pruebas)
            self._hacer_dice(texto, copia, musica)
        else:
            self.cola_dice.put((texto, copia, musica))

    def _hilo_dice(self):
        while True:
            texto, copia, musica = self.cola_dice.get()
            try:
                self._hacer_dice(texto, copia, musica)
            except Exception as e:
                self.log('Celular: falló una frase (%s)' % e, 'a')

    def _hacer_dice(self, texto, copia, musica=False):
        aid = None
        if copia:
            try:
                aid = uuid.uuid4().hex[:16]
                ruta, tipo = convertir_audio(self.ffmpeg, copia, os.path.join(TMP_AUDIO, 'claude_' + aid), musica)
                if ruta:
                    with self.audios_lock:
                        self.audios[aid] = (ruta, tipo, time.time())
                else:
                    aid = None
            finally:
                try:
                    os.remove(copia)
                except OSError:
                    pass
        self._limpiar_audios()
        if musica:
            self.publicar('dice', texto=texto, audio=aid, meme=True)
        else:
            self.publicar('dice', texto=texto, audio=aid)

    def _limpiar_audios(self):
        ahora = time.time()
        with self.audios_lock:
            for k in [k for k, v in self.audios.items() if ahora - v[2] > AUDIO_SEG]:
                try:
                    os.remove(self.audios[k][0])
                except OSError:
                    pass
                del self.audios[k]
        if random.random() < 0.05:               # restos de una sesión anterior (Claudia reiniciado)
            for r in glob.glob(os.path.join(TMP_AUDIO, '*')):
                try:
                    if ahora - os.path.getmtime(r) > AUDIO_SEG + 60:
                        os.remove(r)
                except OSError:
                    pass
