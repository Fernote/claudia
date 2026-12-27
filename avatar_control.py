"""Claude 3D como parte de Claudia: Claudia la abre como proceso hijo, la vigila y la cierra.

- El proceso de Electron entra a un "Job Object" de Windows con KILL_ON_JOB_CLOSE: si Claudia se cierra o se cae
 por cualquier motivo, Windows cierra el avatar solo (no depende de ningún latido).
- Si el avatar se cae, se vuelve a abrir una vez (y se anota). Si pide reiniciarse, se reinicia.
- Órdenes del avatar hacia Claudia: tmp\\orden_claudia.json ({"accion": "menu" | "apagar" | "escuchar" |
 "reiniciar_avatar"}), que se lee y se borra (como avatar3d\\orden.json en el otro sentido).
- Al apagar: {"accion": "despedir"} (Claude se despide ~2 s) y luego {"accion": "salir"}; si no se cierra en 3 s,
 se cierra a la fuerza."""
import ctypes
import json
import os
import subprocess
import threading
import time
from ctypes import wintypes as w

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'avatar3d')
ELECTRON = os.path.join(CARPETA, 'node_modules', 'electron', 'dist', 'electron.exe')
ORDEN = os.path.join(CARPETA, 'orden.json')                       # Claudia -> avatar
ORDEN_CLAUDIA = os.path.join(BASE, 'tmp', 'orden_claudia.json')     # avatar -> Claudia

# "Escribirle a Claude" (26-10): lo escrito en el cuadro de Claude llega como {"accion": "texto", "texto", "t", "n", "firma"}.
# Para que otra app no pueda colar texto escribiendo tmp\orden_claudia.json, cada texto va firmado (HMAC-SHA256) con una
# clave al azar que nace con cada Claudia y SOLO se le pasa a Electron por una variable de entorno (no se guarda en disco).
# Se rechaza lo que no tenga firma, lo viejo (más de 30 s) y lo repetido.
import hashlib
import hmac
CLAVE_TEXTO = os.urandom(32).hex()
TEXTO_MAX = 2000
_firmas_vistas = {}


def firmar_texto(texto, t, n, clave=None):
    msg = ('%s|%s|%s' % (t, n, texto)).encode('utf-8')
    return hmac.new((clave or CLAVE_TEXTO).encode('utf-8'), msg, hashlib.sha256).hexdigest()


def verificar_texto(d, ahora=None):
    """(True, texto) si la orden de texto viene firmada por la Claude que abrió este Claudia; (False, motivo) si no."""
    try:
        texto, t, n, firma = str(d.get('texto') or ''), d.get('t'), d.get('n'), str(d.get('firma') or '')
        if not firma or t is None or n is None:
            return False, 'sin firma'
        if not hmac.compare_digest(firma, firmar_texto(texto, t, n)):
            return False, 'firma inválida'
        ahora = time.time() if ahora is None else ahora
        if abs(ahora - float(t)) > 30:
            return False, 'muy vieja'
        for f, cuando in list(_firmas_vistas.items()):
            if ahora - cuando > 120:
                del _firmas_vistas[f]
        if firma in _firmas_vistas:
            return False, 'repetida'
        _firmas_vistas[firma] = ahora
        return True, texto[:TEXTO_MAX]
    except Exception as e:
        return False, 'error (%s)' % e

_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_k32.CreateJobObjectW.restype = w.HANDLE
_k32.CreateJobObjectW.argtypes = (ctypes.c_void_p, w.LPCWSTR)
_k32.SetInformationJobObject.argtypes = (w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD)
_k32.AssignProcessToJobObject.argtypes = (w.HANDLE, w.HANDLE)
_k32.TerminateJobObject.argtypes = (w.HANDLE, ctypes.c_uint)


class _BASICA(ctypes.Structure):
    _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                ('LimitFlags', w.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', w.DWORD),
                ('Affinity', ctypes.c_size_t), ('PriorityClass', w.DWORD), ('SchedulingClass', w.DWORD)]


class _IO(ctypes.Structure):
    _fields_ = [(n, ctypes.c_ulonglong) for n in ('ReadOperationCount', 'WriteOperationCount', 'OtherOperationCount',
                                                  'ReadTransferCount', 'WriteTransferCount', 'OtherTransferCount')]


class _EXTENDIDA(ctypes.Structure):
    _fields_ = [('BasicLimitInformation', _BASICA), ('IoInfo', _IO), ('ProcessMemoryLimit', ctypes.c_size_t),
                ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                ('PeakJobMemoryUsed', ctypes.c_size_t)]


def crear_job():
    """Job Object que cierra todos sus procesos cuando se cierra su último handle (al morir Claudia)."""
    h = _k32.CreateJobObjectW(None, None)
    if not h:
        raise OSError('CreateJobObject falló (%d)' % ctypes.get_last_error())
    info = _EXTENDIDA()
    info.BasicLimitInformation.LimitFlags = 0x2000              # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not _k32.SetInformationJobObject(h, 9, ctypes.byref(info), ctypes.sizeof(info)):   # ExtendedLimitInformation
        raise OSError('SetInformationJobObject falló (%d)' % ctypes.get_last_error())
    return h


_job_comun = None


def popen_en_job(args, job=None, log=print, **kw):
    """Como subprocess.Popen, pero el proceso (y los hijos que abra) nace dentro de un Job con KILL_ON_JOB_CLOSE:
 si Claudia se cierra o se cae, Windows lo cierra solo. Sin 'job' usa uno común del módulo (p. ej. servidor RVC).
 Se crea suspendido, se mete al Job y recién ahí arranca. Si el Job falla, el proceso arranca igual."""
    global _job_comun
    if job is None:
        if _job_comun is None:
            try:
                _job_comun = crear_job()
            except Exception as e:
                log('No pude crear el Job de Windows (%s)' % e)
        job = _job_comun
    kw['creationflags'] = kw.get('creationflags', 0) | (0x4 if job else 0)       # CREATE_SUSPENDED
    proc = subprocess.Popen(args, **kw)
    if job:
        h = int(proc._handle)
        if not _k32.AssignProcessToJobObject(job, h):
            log('No pude meter el proceso %d al Job (%d)' % (proc.pid, ctypes.get_last_error()))
        ctypes.WinDLL('ntdll').NtResumeProcess(w.HANDLE(h))
    return proc


def _escribir(ruta, datos):
    import archivo_seguro               # 26-11: guardado seguro (main.js lo lee seguido)
    archivo_seguro.escribir_json(ruta, datos, ensure_ascii=False)


class Avatar:
    def __init__(self, log=print, al_pedir=None):
        self.log = log
        self.al_pedir = al_pedir              # función(dict) para las órdenes que manda el avatar
        self.proc = None
        self.job = None
        self.cerrando = False
        self.reinicio_pedido = False
        self.relanzos = []                    # horas de los relanzamientos automáticos
        self._lock = threading.Lock()
        threading.Thread(target=self._vigilar, name='avatar', daemon=True).start()
        threading.Thread(target=self._leer_ordenes, name='orden_claudia', daemon=True).start()

    # --- abrir / cerrar
    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    @staticmethod
    def _cerrar_sueltos():
        """Cierra un avatar 3D que haya quedado abierto de antes (con un .bat o un Claudia anterior): Electron es de
 una sola instancia y, si hay otro, el nuevo se cerraría enseguida y quedaría fuera del control de Claudia."""
        try:
            import psutil
        except Exception:
            return 0
        n = 0
        for p in psutil.process_iter(['name', 'cmdline']):
            try:
                if (p.info['name'] or '').lower() == 'electron.exe' and any(
                        'avatar3d' in (c or '').lower() for c in (p.info['cmdline'] or [])):
                    p.kill()
                    n += 1
            except Exception:
                pass
        return n

    def abrir(self):
        with self._lock:
            if self.vivo():
                return True
            if not os.path.exists(ELECTRON):
                self.log('Claude 3D no está instalada (falta %s)' % ELECTRON)
                return False
            if self._cerrar_sueltos():
                time.sleep(0.8)
            env = dict(os.environ, TMP=os.path.join(BASE, 'tmp'), TEMP=os.path.join(BASE, 'tmp'),
                       CLAUDIA_PID=str(os.getpid()), CLAUDIA_CLAVE_TEXTO=CLAVE_TEXTO)
            if self.job is None:
                try:
                    self.job = crear_job()
                except Exception as e:
                    self.log('Claude 3D: no pude crear el Job de Windows (%s)' % e)
            # se crea suspendido, se mete al Job y recién ahí arranca: así sus procesos hijos (GPU, página) nacen
            # dentro del Job y también se cierran si Claudia se cae (sin Job propio, usa el común)
            self.proc = popen_en_job([ELECTRON, CARPETA], job=self.job, log=lambda m: self.log('Claude 3D: ' + m),
                                     cwd=CARPETA, env=env, creationflags=subprocess.CREATE_NO_WINDOW)
            self.cerrando = False
            self.log('Claudia abierta (proceso %d)' % self.proc.pid)
            return True

    t_despedida = 0.0

    def ordenar(self, datos):
        if datos.get('accion') == 'despedir':
            self.t_despedida = time.time()
        try:
            _escribir(ORDEN, dict(datos, t=time.time()))
        except Exception as e:
            self.log('Claude 3D: no pude mandar la orden (%s)' % e)

    def cerrar(self, despedirse=True, espera=2.0, limite=3.0):
        """Claude se despide y se cierra; si no responde en 'limite' s, se cierra a la fuerza."""
        self.cerrando = True
        if not self.vivo():
            return
        if despedirse:
            hace = time.time() - self.t_despedida
            if hace > 10:                        # no se despidió recién (p. ej. "Salir" del ícono): ahora sí
                self.ordenar({'accion': 'despedir'})
                hace = 0.0
            falta = espera - hace                # si ya se despidió ("Claude, apágate"), solo espera lo que falte
            time.sleep(max(0.0, falta))
        self.ordenar({'accion': 'salir'})
        fin = time.time() + limite
        while time.time() < fin and self.vivo():
            time.sleep(0.1)
        if self.vivo():
            self.log('Claude 3D no se cerró sola: la cierro')
            try:
                if self.job:
                    _k32.TerminateJobObject(self.job, 0)
                else:
                    self.proc.kill()
            except Exception:
                pass

    def reiniciar(self):
        self.reinicio_pedido = True
        self.cerrar(despedirse=False)
        self.reinicio_pedido = False
        self.abrir()

    # --- vigilancia y órdenes del avatar
    # 03-12 (_antes_errores): código 15 = la tarjeta de video "murió al arrancar" (GPU_DEAD_ON_ARRIVAL de Chromium).
    # El 02-12 22:58 el driver se cayó tras cambiar de pantallas: Claude se cerró, se reabrió enseguida (la tarjeta aún
    # se estaba recuperando), se volvió a cerrar y quedó cerrada 20 min. Ahora, con ese código, se reintenta con
    # calma (a los 30 s y a los 2 min) en vez de rendirse; con otros códigos, como antes.
    CODIGO_GPU = 15
    ESPERAS_GPU = (30, 120)
    _reabrir_en = 0.0
    _reintentos_gpu = 0

    def _vigilar(self):
        while True:
            time.sleep(2)
            try:
                self._revisar_caida(time.time())
            except Exception as e:
                self.log('Claude 3D: error al vigilarla (%s)' % e)

    def _revisar_caida(self, ahora):
        if self.proc is not None:
            self._reabrir_en = 0.0                         # ya la abrieron (p. ej. se la pidieron por voz)
        elif self._reabrir_en:
            if self.cerrando or self.reinicio_pedido:
                self._reabrir_en = 0.0                     # la cerraron a propósito mientras esperaba
            elif ahora >= self._reabrir_en:
                self._reabrir_en = 0.0
                self.log('Claude 3D: la vuelvo a abrir (la tarjeta de video ya tuvo tiempo de recuperarse)')
                self.abrir()
            return
        p = self.proc
        if p is None or p.poll() is None or self.cerrando or self.reinicio_pedido:
            if p is not None and p.poll() is None and self._reintentos_gpu and ahora - max(self.relanzos or [0]) > 600:
                self._reintentos_gpu = 0                   # lleva 10 min bien: se olvidan los reintentos
            return
        if p.returncode == 75:      # 06-11 (_antes_vram): chibi sin GPU -> 3D: pide reabrirse (no cuenta como caída)
            self.log('Claude 3D pidió volver a abrirse (pasa a 3D con la tarjeta de video)')
            self.proc = None
            self.abrir()
            return
        self.relanzos = [t for t in self.relanzos if ahora - t < 600]
        if self.relanzos:
            if p.returncode == self.CODIGO_GPU and self._reintentos_gpu < len(self.ESPERAS_GPU):
                espera = self.ESPERAS_GPU[self._reintentos_gpu]
                self._reintentos_gpu += 1
                self.relanzos.append(ahora)
                self._reabrir_en = ahora + espera
                self.log('Claude 3D se cerró otra vez (código %s: falló la tarjeta de video): la vuelvo a abrir en '
                         '%d s' % (p.returncode, espera))
                self.proc = None
                return
            self.log('Claude 3D se cerró otra vez (código %s): no la vuelvo a abrir sola' % p.returncode)
            self.proc = None
            return
        self.relanzos.append(ahora)
        self.log('Claude 3D se cerró sola (código %s): la vuelvo a abrir' % p.returncode)
        self.proc = None
        self.abrir()

    def _leer_ordenes(self):
        while True:
            time.sleep(0.3)
            if not os.path.exists(ORDEN_CLAUDIA):
                continue
            try:
                with open(ORDEN_CLAUDIA, encoding='utf-8') as f:
                    d = json.load(f)
                os.remove(ORDEN_CLAUDIA)
            except Exception:
                time.sleep(0.3)                 # a medio escribir: se lee en la próxima vuelta
                try:
                    if time.time() - os.path.getmtime(ORDEN_CLAUDIA) > 5:
                        os.remove(ORDEN_CLAUDIA)
                except OSError:
                    pass
                continue
            accion = str(d.get('accion') or '')
            d.pop('firma_ok', None)               # solo lo pone verificar_texto, nunca el archivo
            if accion == 'texto':                 # "Escribirle a Claude": solo con firma válida (ver CLAVE_TEXTO)
                ok, r = verificar_texto(d)
                if not ok:
                    self.log('Claude 3D: ignoré un texto escrito sin firma válida (%s)' % r)
                    continue
                d['texto'], d['firma_ok'] = r, True
            else:
                self.log('Claude 3D pide: %s' % accion)
            if accion == 'reiniciar_avatar':
                threading.Thread(target=self.reiniciar, daemon=True).start()
            elif self.al_pedir is not None:
                try:
                    self.al_pedir(d)
                except Exception as e:
                    self.log('Claude 3D: no pude atender "%s" (%s)' % (accion, e))
