"""Servidor local de conversion de voz (RVC) con el modelo propio de Claudia.

Claudia (la app) le manda un audio (la frase dicha por una voz de Microsoft) y recibe el mismo audio con el
timbre del modelo RVC que puso la persona en rvc\\modelos\\claudia.pth (con un .index opcional al lado).
Escucha solo en 127.0.0.1:5055.

POST /convertir {"entrada": ruta, "salida": ruta}  ->  {"ok": true}
  Campo opcional "efecto": true/false (si falta, se usa el efecto sintetizador cuando estado.json dice
  personalidad tsundere).
POST /cantar {"consulta": "nombre de la cancion"}  ->  {"ok": true, "archivo", "titulo", "segundos", "tono"}
  (ver cantar.py). Campo opcional "voces": "claudia" (si falta) o "duo" (si se agrega una segunda voz).
  Campo opcional "trabajo": id que pone Claudia (lo devuelve /cantar/estado).
GET /cantar/estado  ->  {"etapa": "buscando|descargando|separando|convirtiendo|mezclando|listo|error|cancelado|inactivo", ...}
POST /cancelar_canto {"trabajo": id}  ->  {"ok": true, "cancelado": true|false, "etapa": ...}
GET /  ->  {"ok": true, "modelo": ...} cuando la voz ya esta lista; 503 mientras carga (o si falta el modelo).

Sin modelo (rvc\\modelos\\claudia.pth) el servidor NO se cae: avisa y responde 503; Claudia usa su voz de
respaldo. Solo carga modelos de confianza (el .pth es de la propia persona).
"""
import glob
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class _ConHora:
    """Cada linea que se imprime (va a rvc\\servidor.log) empieza con la hora "HH:MM:SS"."""

    def __init__(self, f):
        self._f, self._inicio, self._lock = f, True, threading.Lock()

    def write(self, s):
        if not s:
            return 0
        with self._lock:
            partes = []
            for linea in s.splitlines(True):
                if self._inicio:
                    partes.append(time.strftime('%H:%M:%S '))
                partes.append(linea)
                self._inicio = linea.endswith(('\n', '\r'))
            self._f.write(''.join(partes))
        return len(s)

    def flush(self):
        self._f.flush()

    def __getattr__(self, nombre):
        return getattr(self._f, nombre)


if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    sys.stdout = _ConHora(sys.stdout)

_T_INICIO = time.time()

BASE = os.path.dirname(os.path.abspath(__file__))
MODELOS_DIR = os.path.join(BASE, 'modelos')
MODELO_PTH = os.path.join(MODELOS_DIR, 'claudia.pth')
MODELO_INDEX = os.path.join(MODELOS_DIR, 'claudia.index')
PUERTO = int(os.environ.get('RVC_PUERTO', '5055'))       # Claudia usa 5055
try:
    TONO = int(os.environ.get('RVC_TONO', '0'))          # semitonos sobre la voz original (0 = natural)
except ValueError:
    TONO = 0

# efecto "sintetizador" (voz de software hablando, tipo talkloid) para la voz hablada.
CLAUDIA_DIR = os.path.dirname(BASE)                        # carpeta de la app (la de arriba de rvc)
ESTADO = os.path.join(CLAUDIA_DIR, 'estado.json')
HABLA_PERSONALIDADES = ('tsundere',)   # personalidades que llevan el efecto
HABLA_SR = 24000                       # frecuencia a la que se analiza y resintetiza
HABLA_FRAME_MS = 6.0                   # analisis WORLD cada 6 ms
HABLA_ATRACCION = 0.6                  # 0 = tono natural, 1 = tono pegado al semitono (robot)
HABLA_TRANSICION_MS = 35.0             # tiempo de paso de un semitono a otro
HABLA_VIBRATO_MS = 60.0                # ventana que alisa el tono
HABLA_FORMANTES = 1.04                 # >1 = timbre algo mas juvenil/sintetico
HABLA_MENOS_AIRE = 1.25                # exponente sobre la aperiodicidad donde hay voz
HABLA_BRILLO_DB = 2.0                  # realce de agudos sobre ~2,5 kHz
HABLA_MEZCLA = 0.5                     # parte sintetica (0 = solo voz RVC natural, 1 = solo sintetizada)
HABLA_HILOS = 3                        # trozos en paralelo

# todo lo descargado y temporal queda dentro de rvc
os.chdir(BASE)                                          # rmvpe.pt se guarda junto a este archivo
for _var, _ruta in (('HF_HOME', os.path.join(BASE, 'hf')), ('TORCH_HOME', os.path.join(BASE, 'torch')),
                    ('TMP', os.path.join(BASE, 'tmp')), ('TEMP', os.path.join(BASE, 'tmp'))):
    os.makedirs(_ruta, exist_ok=True)
    os.environ[_var] = _ruta


def _vigilar_claudia():
    """Respaldo del Job de Windows: si la app (CLAUDIA_PID) ya no existe, el servidor se cierra solo.
    Lanzado a mano, sin CLAUDIA_PID, no hace nada."""
    try:
        pid = int(os.environ.get('CLAUDIA_PID') or 0)
    except ValueError:
        pid = 0
    if pid <= 0:
        return
    import ctypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
    k32.WaitForSingleObject.restype = ctypes.c_uint32
    k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
    h = k32.OpenProcess(0x00100000, False, pid)            # SYNCHRONIZE
    if not h:
        if ctypes.get_last_error() == 87:                    # ERROR_INVALID_PARAMETER: ese proceso ya no existe
            print('La app (proceso %d) ya no existe: me cierro' % pid, flush=True)
            os._exit(0)
        return

    def bucle():
        while True:
            if k32.WaitForSingleObject(h, 10000) == 0:
                print('La app (proceso %d) se cerro: me cierro' % pid, flush=True)
                os._exit(0)

    threading.Thread(target=bucle, name='vigilar_claudia', daemon=True).start()


_vigilar_claudia()


def _buscar_modelo():
    """(pth, index) del modelo de la persona. Prioriza rvc\\modelos\\claudia.pth (+ claudia.index opcional);
    si no esta, toma el unico .pth suelto en modelos\\ (por comodidad). None = no hay modelo."""
    pth = MODELO_PTH if os.path.isfile(MODELO_PTH) else None
    if pth is None:
        sueltos = sorted(glob.glob(os.path.join(MODELOS_DIR, '*.pth')))
        pth = sueltos[0] if len(sueltos) == 1 else None
    if pth is None:
        return None, None
    index = os.path.splitext(pth)[0] + '.index'
    if not os.path.isfile(index):
        idxs = sorted(glob.glob(os.path.join(MODELOS_DIR, '*.index')))
        index = idxs[0] if len(idxs) == 1 else None
    return pth, index


pth, index = _buscar_modelo()


def _precalentar_disco():
    """Mientras Python importa torch (~7-13 s), un hilo lee de corrido los archivos de la voz (HuBERT, RMVPE,
    el modelo y su indice) para que Windows los deje en su cache. Solo LEE. Config "rvc_precalentar_disco"
    false lo apaga."""
    try:
        with open(os.path.join(CLAUDIA_DIR, 'config.json'), encoding='utf-8') as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    if not cfg.get('rvc_precalentar_disco', True):
        return
    archivos = []
    try:
        hub = os.path.join(BASE, 'hf', 'hub', 'models--r3gm--hubert_base')
        with open(os.path.join(hub, 'refs', 'main'), encoding='utf-8') as f:
            archivos.append(os.path.join(hub, 'snapshots', f.read().strip(), 'model.safetensors'))
    except Exception:
        pass
    archivos.append(os.path.join(BASE, 'rmvpe.pt'))
    if pth:
        archivos.append(pth)
    if index:
        archivos.append(index)

    def leer():
        for ruta in archivos:
            try:
                with open(ruta, 'rb', buffering=0) as f:
                    while f.read(8 << 20):
                        pass
            except Exception:
                pass

    threading.Thread(target=leer, name='precalentar_disco', daemon=True).start()


_precalentar_disco()

import numpy as np
import soundfile as sf
import librosa
from infer_rvc_python import BaseLoader

convertidor = None
if pth:
    def _hubert_local():
        """Carpeta local de HuBERT ya bajada (hf\\hub\\models--r3gm--hubert_base\\snapshots\\<ref main>) para cargarlo
        SIN consultar internet en cada arranque. None (no esta) = por nombre, con internet."""
        try:
            raiz = os.path.join(os.environ['HF_HOME'], 'hub', 'models--r3gm--hubert_base')
            with open(os.path.join(raiz, 'refs', 'main'), encoding='utf-8') as f:
                carpeta = os.path.join(raiz, 'snapshots', f.read().strip())
            if all(os.path.isfile(os.path.join(carpeta, a)) for a in ('config.json', 'model.safetensors')):
                return carpeta
        except Exception:
            pass
        return None

    print('Cargando el modelo de voz de Claudia...', flush=True)
    convertidor = BaseLoader(only_cpu=False, hubert_path=_hubert_local(), rmvpe_path=os.path.join(BASE, 'rmvpe.pt'))
    convertidor.apply_conf(tag='claudia', file_model=pth, pitch_algo='rmvpe+', pitch_lvl=TONO, file_index=index,
                           index_influence=0.66, respiration_median_filtering=3, envelope_ratio=0.25,
                           consonant_breath_protection=0.33)
else:
    print('Aviso: no hay modelo de voz en rvc\\modelos\\claudia.pth (se puede seguir sin voz RVC).', flush=True)


lock_gpu = threading.Lock()


def efecto_pedido(pedido):
    """True si esta frase lleva el efecto sintetizador: manda el pedido; si no dice nada, la personalidad."""
    if isinstance(pedido.get('efecto'), bool):
        return pedido['efecto']
    try:
        with open(ESTADO, encoding='utf-8') as f:
            return str(json.load(f).get('personalidad', '')).lower() in HABLA_PERSONALIDADES
    except Exception:
        return False


def _tono_habla(f0, fp):
    """Acerca el tono a semitonos de forma suave, sin micro-vibrato."""
    from scipy.ndimage import median_filter, uniform_filter1d
    v = f0 > 0
    if v.sum() < 3:
        return f0
    idx = np.arange(len(f0))
    m = 69 + 12 * np.log2(np.where(v, f0, 440.0) / 440.0)
    m = np.interp(idx, idx[v], m[v])
    m = median_filter(m, size=max(3, int(HABLA_VIBRATO_MS / fp) | 1), mode='nearest')
    m = uniform_filter1d(m, size=max(1, int(round(20 / fp))), mode='nearest')
    nota = median_filter(np.round(m), size=max(3, int(80 / fp) | 1), mode='nearest')
    nota = uniform_filter1d(nota, size=max(1, int(round(HABLA_TRANSICION_MS / fp))), mode='nearest')
    m = m + HABLA_ATRACCION * (nota - m)
    return np.where(v, 440.0 * 2 ** ((m - 69) / 12), 0.0)


def _resintetizar(x, sr, f0, t, f0n, fp):
    import pyworld
    sp = pyworld.cheaptrick(x, f0, t, sr)
    ap = pyworld.d4c(x, f0, t, sr)
    v = f0 > 0
    ap[v] = ap[v] ** HABLA_MENOS_AIRE
    k = sp.shape[1]
    src = np.arange(k) / HABLA_FORMANTES
    i0 = np.floor(src).astype(int)
    w = (src - i0)[None, :]
    sp = sp[:, i0] * (1 - w) + sp[:, np.minimum(i0 + 1, k - 1)] * w
    f = np.arange(k) * sr / (2.0 * (k - 1))
    sp *= (10 ** ((HABLA_BRILLO_DB / (1 + np.exp(-(f - 2500.0) / 600.0))) / 10.0))[None, :]
    return pyworld.synthesize(np.ascontiguousarray(f0n), np.ascontiguousarray(sp),
                              np.ascontiguousarray(np.clip(ap, 0.0, 1.0)), sr, fp)


def efecto_habla(y, sr):
    """Voz hablada con toque de sintetizador (WORLD) mezclada con la voz RVC natural."""
    import pyworld
    from concurrent.futures import ThreadPoolExecutor
    from scipy.signal import resample_poly
    fp, srw = HABLA_FRAME_MS, HABLA_SR
    y = np.asarray(y, dtype=np.float64)
    x = np.ascontiguousarray(resample_poly(y, srw, sr) if sr != srw else y)
    f0, t = pyworld.dio(x, srw, f0_floor=110.0, f0_ceil=1100.0, frame_period=fp)
    f0 = pyworld.stonemask(x, f0, t, srw)
    f0n = _tono_habla(f0, fp)
    hop = srw * fp / 1000.0
    n = len(f0)
    cortes = [0]
    for j in range(1, HABLA_HILOS):
        c = int(n * j / HABLA_HILOS)
        a0 = max(0, c - 60)
        sin_voz = np.flatnonzero(f0[a0:c + 60] == 0)
        if len(sin_voz):
            c = a0 + int(sin_voz[np.argmin(np.abs(sin_voz + a0 - c))])
        if c > cortes[-1] + 10:
            cortes.append(c)
    cortes.append(n)

    def trozo(j):
        a, b = cortes[j], cortes[j + 1]
        xa, xb = int(a * hop), min(len(x), int(b * hop) + int(hop) * 4)
        s = _resintetizar(np.ascontiguousarray(x[xa:xb]), srw, np.ascontiguousarray(f0[a:b]),
                          np.ascontiguousarray(t[a:b] - xa / srw), np.ascontiguousarray(f0n[a:b]), fp)
        return s[:int(b * hop) - xa] if j < len(cortes) - 2 else s

    with ThreadPoolExecutor(len(cortes) - 1) as ex:
        s = np.concatenate(list(ex.map(trozo, range(len(cortes) - 1))))
    if sr != srw:
        s = resample_poly(s, sr, srw)
    s = s[:len(y)] if len(s) >= len(y) else np.pad(s, (0, len(y) - len(s)))
    ra, rb = np.sqrt((s ** 2).mean()) + 1e-9, np.sqrt((y ** 2).mean()) + 1e-9
    out = HABLA_MEZCLA * s * (rb / ra) + (1 - HABLA_MEZCLA) * y
    out *= rb / (np.sqrt((out ** 2).mean()) + 1e-9)
    pico = np.abs(out).max()
    if pico > 0.98:
        out *= 0.98 / pico
    return out.astype(np.float32)


def convertir(entrada, salida, efecto=False):
    """Convierte entrada.wav a la voz de Claudia en salida.wav."""
    if convertidor is None:
        raise RuntimeError('no hay modelo de voz: pon el archivo en rvc\\modelos\\claudia.pth')
    audio, sr = librosa.load(entrada, sr=16000, mono=True)
    datos = (np.clip(audio * 32767, -32768, 32767).astype(np.int16), 16000)
    with lock_gpu:
        resultado, sr_out = convertidor.generate_from_cache(audio_data=datos, tag='claudia')
    if efecto:
        r = np.asarray(resultado)
        r = r.astype(np.float32) / 32768.0 if np.issubdtype(r.dtype, np.integer) else r.astype(np.float32)
        try:
            resultado = efecto_habla(r.mean(axis=1) if r.ndim == 2 else r, sr_out)
        except Exception as e:              # si el efecto falla, la voz sale igual (sin efecto)
            print('Aviso efecto habla:', e, flush=True)
    sf.write(salida, resultado, sr_out)


# archivo para calentar la tarjeta de video con la primera conversion
_prueba = os.path.join(BASE, '_calentar.wav')
if convertidor is not None:
    sf.write(_prueba, (np.sin(np.linspace(0, 2000, 16000)) * 0.1).astype(np.float32), 16000)


def _config(clave, defecto):
    """Una opcion de config.json de la app (se lee cada vez: se puede cambiar en caliente)."""
    try:
        with open(os.path.join(CLAUDIA_DIR, 'config.json'), encoding='utf-8') as f:
            return json.load(f).get(clave, defecto)
    except Exception:
        return defecto


def aligerar_indice(conv, quien):
    """Optimizacion: sin la 2. copia del indice de la voz (menos RAM; la voz no cambia)."""
    if not _config('rvc_indice_liviano', True):
        return
    try:
        import indice_liviano
        mb = indice_liviano.aligerar(conv, log=lambda m: print(m, flush=True))
        if mb:
            print('Indice liviano (%s): %d MB de RAM liberados' % (quien, mb), flush=True)
    except Exception as e:
        print('Aviso indice liviano (%s): %s' % (quien, e), flush=True)


import infer_rvc_python.main as _irp

_cantar_mod = [None]     # cantar.py se importa al primer uso


def _cantar():
    """cantar.py (busca, separa, convierte y mezcla): se importa al primer uso."""
    if _cantar_mod[0] is None:
        import cantar
        cantar.aligerar_indice = aligerar_indice
        _cantar_mod[0] = cantar
    return _cantar_mod[0]


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _responder(self, codigo, datos):
        cuerpo = json.dumps(datos).encode()
        self.send_response(codigo)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_GET(self):
        if self.path.rstrip('/').startswith('/cantar/estado'):
            try:
                e = dict(_cantar().estado)
            except Exception as ex:
                self._responder(200, {'etapa': 'inactivo', 'aviso': str(ex)})
                return
            e['transcurrido'] = round(time.time() - e['inicio'], 1) if e.get('inicio') else None
            e.pop('inicio', None)
            self._responder(200, e)
            return
        if not voz_lista():
            self._responder(503, {'ok': False, 'cargando': True, 'voz': 'claudia',
                                  'listas': [] if not _LISTO['claudia'] else ['claudia']})
            return
        self._responder(200, {'ok': True, 'modelo': os.path.basename(pth) if pth else '',
                              'claudia_lista': _LISTO['claudia']})

    def do_POST(self):
        if self.path.rstrip('/') == '/cantar':
            try:
                pedido = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            except Exception:
                self._responder(400, {'ok': False, 'error': 'El pedido no se entendio (no es JSON valido).'})
                return
            try:
                r = _cantar().cantar(pedido.get('consulta', ''), convertidor, lock_gpu,
                                     voces=pedido.get('voces') or 'claudia', trabajo=pedido.get('trabajo'))
            except Exception as e:
                r = {'ok': False, 'error': str(e)}
            self._responder(200 if r.get('ok') or r.get('cancelado') else 500, r)
            return
        if self.path.rstrip('/') == '/soltar':     # semaforo de video de Claudia
            self._responder(200, soltar_por_semaforo())
            return
        if self.path.rstrip('/') == '/cancelar_canto':
            try:
                pedido = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            except Exception:
                pedido = {}
            try:
                self._responder(200, _cantar().cancelar(pedido.get('trabajo')))
            except Exception as e:
                self._responder(500, {'ok': False, 'error': str(e)})
            return
        try:
            pedido = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))
            t = time.time()
            efecto = efecto_pedido(pedido)
            convertir(pedido['entrada'], pedido['salida'], efecto)
            self._responder(200, {'ok': True, 'segundos': round(time.time() - t, 2), 'efecto': efecto,
                                  'voz': 'claudia'})
        except Exception as e:
            self._responder(500, {'ok': False, 'error': str(e)})


_ultimo_pedido = [time.time()]
_orig_get, _orig_post = Manejador.do_GET, Manejador.do_POST


def _con_hora(f):
    def envuelta(self):
        _ultimo_pedido[0] = time.time()
        try:
            return f(self)
        finally:
            _ultimo_pedido[0] = time.time()
    return envuelta


Manejador.do_GET, Manejador.do_POST = _con_hora(_orig_get), _con_hora(_orig_post)


def _minutos_para_apagar():
    """'rvc_apagar_min' de config.json de la app (0 = nunca)."""
    try:
        with open(os.path.join(CLAUDIA_DIR, 'config.json'), encoding='utf-8') as f:
            return float(json.load(f).get('rvc_apagar_min', 20))
    except Exception:
        return 20.0


_cache_vaciada = [0.0]


def vaciar_cache_cuda():
    """torch.cuda.empty_cache(). Devuelve los MB de video devueltos (0 sin CUDA)."""
    try:
        import torch
        if not torch.cuda.is_available():
            return 0
        antes = torch.cuda.memory_reserved()
        torch.cuda.empty_cache()
        return int(max(0, antes - torch.cuda.memory_reserved()) / 2 ** 20)
    except Exception:
        return 0


def soltar_por_semaforo(espera_s=8):
    """POST /soltar. Claudia ve poca memoria de video libre: devuelve la reserva de torch. Si esta convirtiendo
    o cantando y no se libera en "espera_s", no hace nada."""
    if not lock_gpu.acquire(timeout=espera_s):
        return {'ok': False, 'ocupado': True}
    try:
        mb = vaciar_cache_cuda()
        _cache_vaciada[0] = time.time()
        print('Semaforo de video: devolvi %d MB' % mb, flush=True)
        return {'ok': True, 'soltado': None, 'mb': mb}
    finally:
        lock_gpu.release()


def _apagado_automatico():
    """Libera RAM y memoria de video si nadie lo usa; Claudia lo vuelve a encender cuando haga falta."""
    while True:
        time.sleep(30)
        cantar = _cantar_mod[0]
        ocupado = lock_gpu.locked() or (cantar is not None and getattr(cantar, '_ocupado', threading.Lock()).locked())
        try:
            soltar = float(_config('rvc_soltar_canto_min', 10) or 0)
            if (cantar is not None and soltar > 0 and not ocupado
                    and time.time() - cantar.ultimo_canto() > soltar * 60):
                n = cantar.soltar_canto(lock_gpu)
                if n:
                    print('Sin cantar hace %d min: solte %s' % (soltar, n), flush=True)
        except Exception as e:
            print('Aviso al soltar lo del canto:', e, flush=True)
        try:
            vaciar_s = float(_config('rvc_vaciar_cache_s', 90) or 0)
            if (vaciar_s > 0 and not ocupado and _cache_vaciada[0] < _ultimo_pedido[0]
                    and time.time() - _ultimo_pedido[0] > vaciar_s and lock_gpu.acquire(blocking=False)):
                try:
                    mb = vaciar_cache_cuda()
                    _cache_vaciada[0] = time.time()
                    if mb >= 50:
                        print('Sin pedidos hace %d s: devolvi %d MB de memoria de video' % (vaciar_s, mb), flush=True)
                finally:
                    lock_gpu.release()
        except Exception as e:
            print('Aviso al vaciar la cache de video:', e, flush=True)
        minutos = _minutos_para_apagar()
        if minutos <= 0:
            continue
        if not ocupado and time.time() - _ultimo_pedido[0] > minutos * 60:
            print('Sin pedidos hace %d min: me apago para liberar memoria' % minutos, flush=True)
            os._exit(0)


_LISTO = {'claudia': False}
_BASE_LISTA = threading.Event()


def voz_lista(voz=None):
    """True si un pedido se puede convertir ya."""
    return bool(_LISTO['claudia'])


def _cargar_base():
    """HuBERT y RMVPE A LA VEZ (dos hilos). Llamar con lock_gpu tomado."""
    error = []

    def hubert():
        try:
            if convertidor.hu_bert_model is None:
                convertidor.hu_bert_model = _irp.load_hu_bert(convertidor.config, convertidor.hubert_path)
        except Exception as e:
            error.append(e)

    try:
        h = threading.Thread(target=hubert, name='cargar_hubert', daemon=True)
        h.start()
        try:
            convertidor._load_rmvpe()
        finally:
            h.join()
        if error:
            raise error[0]
    finally:
        _BASE_LISTA.set()


def _vectores_directos(indice):
    """El "big_npy" como indice liviano DIRECTO (indice_liviano.VectoresDelIndice), sin la copia completa.
    None = no se pudo o "rvc_indice_liviano" false: se hace la copia como antes."""
    if not _config('rvc_indice_liviano', True):
        return None
    try:
        import indice_liviano
        liviano = indice_liviano.VectoresDelIndice(indice)
        prueba = np.array([[0, liviano.n - 1, liviano.n // 2, -1]])
        esperado = np.stack([indice.reconstruct(int(i) % liviano.n) for i in prueba.ravel()]).reshape(liviano[prueba].shape)
        if not np.array_equal(liviano[prueba], esperado):
            return None
        print('Indice liviano (Claudia): directo, %d MB de RAM que ya no se ocupan'
              % round(liviano.n * liviano.d * 4 / 2 ** 20), flush=True)
        return liviano
    except Exception:
        return None


def _precargar_modelo():
    """Carga el modelo y el indice SIN tomar lock_gpu (para no bloquear una frase que llegue mientras tanto).
    Al final, con el lock, lo deja puesto si nadie lo cargo entretanto. Si algo falla, el calentado de siempre
    (convertir con lock) lo carga como antes."""
    import copy
    ahora = dict(convertidor.model_config['claudia'], tag='claudia')
    if convertidor.cache_model == ahora:
        return
    mv = {}
    (mv['n_spk'], mv['tgt_sr'], mv['net_g'], mv['pipe'], mv['cpt'],
     mv['version']) = _irp.load_trained_model(ahora['file_model'], convertidor.config)
    mv['if_f0'] = mv['cpt'].get('f0', 1)
    archivo, influencia = ahora['file_index'], ahora['index_influence']
    indice = grande = None
    if archivo and os.path.isfile(archivo) and influencia != 0:
        indice = _irp.faiss.read_index(archivo)
        if indice.ntotal > 0:
            grande = _vectores_directos(indice)
            if grande is None:
                grande = indice.reconstruct_n(0, indice.ntotal)
        else:
            indice, influencia = None, 0
    else:
        influencia = 0
    mv.update(index_rate=influencia, index=indice, big_npy=grande, inp_f0=None)
    if 'rmvpe' in ahora['pitch_algo']:
        _BASE_LISTA.wait(600)
        convertidor._load_rmvpe()
        mv['pipe'].model_rmvpe = convertidor.model_pitch_estimator
    with lock_gpu:
        if convertidor.cache_model != ahora:
            convertidor.model_vc = mv
            convertidor.cache_model = copy.deepcopy(ahora)


def _arranque():
    """Carga la voz con el servidor HTTP ya escuchando. Sin modelo, solo avisa (GET / responde 503)."""
    if convertidor is None:
        print('Sin modelo de voz (rvc\\modelos\\claudia.pth): no hay nada que cargar; la app usara su respaldo.',
              flush=True)
        try:
            _cantar()
        except Exception as e:
            print('Aviso al cargar lo del canto: %s' % e, flush=True)
        return

    def precarga():
        try:
            _precargar_modelo()
        except Exception as e:
            print('Aviso al precargar el modelo (lo cargo como siempre): %s' % e, flush=True)

    hilo = threading.Thread(target=precarga, name='precargar_modelo', daemon=True)
    hilo.start()
    try:
        with lock_gpu:
            _cargar_base()
    except Exception as e:
        print('Aviso al cargar HuBERT/RMVPE (sigo como siempre): %s' % e, flush=True)
    hilo.join()
    try:
        convertir(_prueba, _prueba)
    except Exception as e:
        print('Aviso al calentar:', e, flush=True)
    try:
        aligerar_indice(convertidor, 'Claudia')
    except Exception as e:
        print('Aviso indice liviano (Claudia):', e, flush=True)
    _LISTO['claudia'] = True
    print('Voz de Claudia lista en %.1f s' % (time.time() - _T_INICIO), flush=True)
    print('Claudia lista en http://127.0.0.1:%d' % PUERTO, flush=True)
    try:
        _cantar()
    except Exception as e:
        print('Aviso al cargar lo del canto (se reintenta al cantar): %s' % e, flush=True)


threading.Thread(target=_apagado_automatico, daemon=True).start()
_servidor_http = ThreadingHTTPServer(('127.0.0.1', PUERTO), Manejador)
print('Escuchando en http://127.0.0.1:%d (cargando voces; %.1f s desde que arranque)'
      % (PUERTO, time.time() - _T_INICIO), flush=True)
threading.Thread(target=_arranque, name='arranque', daemon=True).start()
_servidor_http.serve_forever()
