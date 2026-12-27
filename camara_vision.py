"""Proceso de la cámara de Claude (12-11, ideas 54 y 69; 02-12 cámara viva). Corre con herramientas\\camara_venv
(opencv + mediapipe), lo abre y lo cierra camara.py (Claudia), dentro del Job de Windows y con prioridad baja.

Saca fotos a baja resolución, las pasa por MediaPipe (Pose / Gesture Recognizer / Face Landmarker, en CPU) y
HSEmotion (ONNX con cv2.dnn) y escribe por stdout SOLO NÚMEROS y nombres, una línea JSON por evento:
 {"tipo":"pose","ok":true,"cuello":0.71,"cara":0.12,"hombros":0.31} (cada --cada_postura s)
 {"tipo":"gesto","gesto":"pulgar"|"palma"|"saludo"|"v"}
 {"tipo":"cara","ok":true,"n":1,"ojos":0.1,"ear":0.3,"boca":0.0,"sonrisa":0.2,...,"emo":"neutral"} (vida, cada 2,5 s)
 {"tipo":"cuerpo","ok":true,"brazos_arriba":false,"mano_cara":false,"mano_boca":false} (vida, cada 5 s)
 {"tipo":"bostezo"} / {"tipo":"ojos_cerrados"} (confirmados con una ráfaga corta de fotos)
 {"tipo":"objetos","bebidas":[[0.4,0.7,0.8,"cup"]]} (vida, cada --objetos_cada s: taza/vaso/botella)
 {"tipo":"camara","estado":"no_abre"|"blanca"|"sin_fotos"|"no_encontrada"} (y se cierra: camara.py espera y reintenta)
 {"tipo":"camara","estado":"tapada"|"destapada","pedida":bool} (02-12: la C920 tiene tapa; tapada la suelta y la
 revisa cada --tapa_min min o con la orden "revisar")
 {"tipo":"info","camara":"HD Pro Webcam C920","indice":1}
 {"tipo":"uso","cpu":3.2,"mb":180,"ms_pose":25,"ms_gesto":14,"ms_cara":12,"ms_emo":22} (cada 60 s)
Las fotos NUNCA se guardan ni se envían: solo existen en la memoria de este proceso mientras se analizan.
Órdenes (archivo --ordenes, tmp\\camara_orden.txt): "calibrar" | "revisar" (¿sigue tapada? enseguida) | "salir" |
"estirar" (02-12, estiramientos.py: 4 min con el cuerpo en cada foto de vida, para ver si estiras sentado).
"cuerpo" trae además (02-12) inclina, nariz_x, nariz_y, ancho, mano_alta, codo_alto, manos_nuca (camara_vida.cuerpo_de).
Sin gestos ni vida, la cámara se abre solo para cada foto de postura y se suelta enseguida.
02-12: la cámara se elige por NOMBRE (--nombre C920, --evitar Iriun) con Media Foundation; el índice 0 era la del
celular (Iriun). MSMF sin "hardware transforms": abre en 0,5 s en vez de 9 s (medido con la C920).
03-12: --compartida 1 = en reunión, lee la cámara en modo "solo lectura compartida" de Windows (camara_compartida.py,
WinRT SharedReadOnly): Meet/Teams siguen siendo los dueños. Sin imagen mucho rato o sin poder abrir -> "no_abre" /
"sin_fotos" y se cierra (camara.py vuelve a soltar la cámara como antes).
Uso: camara_venv\\Scripts\\python.exe -I camara_vision.py --padre PID [--postura 1] [--gestos 1] [--vida 1] ...
"""
import argparse
import ctypes
import json
import os
import sys
import threading
import time

os.environ.setdefault('OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS', '0')   # 02-12: abre en 0,5 s (antes 9 s)

ORDENES = []
SALIR = threading.Event()


def emitir(d):
    try:
        # 03-12: ASCII (é...): la tubería sale en cp1252 y camara.py lee UTF-8 (una tilde cortaba la lectura)
        sys.stdout.write(json.dumps(d, ensure_ascii=True) + '\n')
        sys.stdout.flush()
    except Exception as e:
        print('emitir: %r' % e, file=sys.stderr)
        SALIR.set()


def leer_ordenes(ruta):
    """Órdenes de Claudia en un archivo (tmp\\camara_orden.txt: "calibrar" / "revisar" / "salir", una por línea; se
 borra al leerlo). No se usa stdin: en Windows, un hilo esperando stdin (pipe) traba la carga de numpy/mediapipe."""
    if not ruta or not os.path.exists(ruta):
        return
    try:
        with open(ruta, encoding='utf-8') as f:
            lineas = [x.strip() for x in f if x.strip()]
        os.remove(ruta)
    except OSError:
        return
    for o in lineas:
        if o == 'salir':
            SALIR.set()
        else:
            ORDENES.append(o)


def _padre_vivo(h):
    if not h:
        return True
    return ctypes.windll.kernel32.WaitForSingleObject(h, 0) != 0      # 0 = terminó


def _memoria_mb():
    class PMC(ctypes.Structure):
        _fields_ = [('cb', ctypes.c_ulong), ('PageFaultCount', ctypes.c_ulong), ('PeakWorkingSetSize', ctypes.c_size_t),
                    ('WorkingSetSize', ctypes.c_size_t), ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaPagedPoolUsage', ctypes.c_size_t), ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
                    ('QuotaNonPagedPoolUsage', ctypes.c_size_t), ('PagefileUsage', ctypes.c_size_t),
                    ('PeakPagefileUsage', ctypes.c_size_t)]
    try:
        c = PMC()
        c.cb = ctypes.sizeof(c)
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(c), c.cb)
        return int(c.WorkingSetSize / 1048576)
    except Exception:
        return 0


# ------------------------------------------------------------------ 02-12: elegir la cámara por nombre (Media Foundation)
def camaras_mf():
    """Nombres de las cámaras en el orden de Media Foundation (= el índice de OpenCV con CAP_MSMF). Solo ctypes."""
    import uuid
    from ctypes import POINTER, byref, c_void_p, wintypes

    class GUID(ctypes.Structure):
        _fields_ = [('d1', ctypes.c_ulong), ('d2', ctypes.c_ushort), ('d3', ctypes.c_ushort), ('d4', ctypes.c_ubyte * 8)]

    def guid(s):
        u = uuid.UUID(s)
        return GUID(u.time_low, u.time_mid, u.time_hi_version, (ctypes.c_ubyte * 8)(*u.bytes[8:]))

    mfplat, mf, ole = ctypes.WinDLL('mfplat'), ctypes.WinDLL('mf'), ctypes.WinDLL('ole32')
    ole.CoInitializeEx(None, 0)
    mfplat.MFStartup(0x20070, 0)
    out = []
    attr = c_void_p()
    if mfplat.MFCreateAttributes(byref(attr), 1) != 0 or not attr:
        return out
    vt = ctypes.cast(attr, POINTER(POINTER(c_void_p))).contents
    ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, POINTER(GUID), POINTER(GUID))(vt[24])(          # SetGUID
        attr, byref(guid('c60ac5fe-252a-478f-a0ef-bc8fa5f7cad3')), byref(guid('8ac3587a-4ae7-42d8-99e0-0a6013eef90f')))
    arr, n = POINTER(c_void_p)(), ctypes.c_uint32()
    if mf.MFEnumDeviceSources(attr, byref(arr), byref(n)) != 0:
        return out
    for i in range(n.value):
        a = arr[i]
        vt = ctypes.cast(a, POINTER(POINTER(c_void_p))).contents
        s, ln = wintypes.LPWSTR(), ctypes.c_uint32()
        ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, POINTER(GUID), POINTER(wintypes.LPWSTR), POINTER(ctypes.c_uint32))(
            vt[13])(a, byref(guid('60d0e559-52f8-4fa2-bbce-acdb34a8ec01')), byref(s), byref(ln))   # GetAllocatedString
        out.append(s.value or '')
        ole.CoTaskMemFree(s)
        ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(vt[2])(a)                                  # Release
    ole.CoTaskMemFree(arr)
    return out


def elegir_indice(nombres, nombre, evitar, indice):
    """Índice de la cámara cuyo nombre contiene `nombre` (sin mayúsculas). Si no está: el `indice` pedido solo si su
 nombre no está en `evitar`; si no, la primera que no se evita. None = ninguna sirve."""
    low = [x.lower() for x in nombres]
    evita = lambda i: any(e and e.lower() in low[i] for e in evitar)
    if nombre:
        for i, x in enumerate(low):
            if nombre.lower() in x and not evita(i):
                return i
    if 0 <= indice < len(low) and not evita(indice):
        return indice
    for i in range(len(low)):
        if not evita(i):
            return i
    return None if nombres else indice


# ------------------------------------------------------------------ análisis (también lo usan las pruebas)
BEBIDAS_COCO = ('cup', 'bottle', 'wine glass')
# 03-12 (dieta.py, apagada): clases de comida de COCO; solo se piden con --comidas 1 (`dieta_activa` + `dieta_camara`)
COMIDAS_COCO = ('bowl', 'banana', 'apple', 'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut',
                'cake')

class Analizador:
    def __init__(self, modelos, postura=True, gestos=True, video=True, cara=False, emociones=False, objetos=False,
                 umbral_obj=0.3, comidas=False):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision
        self.mp = mp
        self.pose = self.gest = self.face = self.emo = self.obj = None
        self.comidas = bool(comidas)
        tfl = os.path.join(modelos, 'efficientdet_lite2.tflite')
        if objetos and os.path.exists(tfl):   # 02-12: bebidas (COCO cup/bottle/wine glass; EfficientDet-Lite2, Apache-2.0)
            permitidas = list(BEBIDAS_COCO) + (list(COMIDAS_COCO) if self.comidas else [])   # 03-12: dieta (apagada)
            self.obj = vision.ObjectDetector.create_from_options(vision.ObjectDetectorOptions(
                base_options=BaseOptions(model_asset_path=tfl), running_mode=vision.RunningMode.IMAGE,
                score_threshold=umbral_obj, max_results=8 if self.comidas else 5, category_allowlist=permitidas))
        if postura:
            self.pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=os.path.join(modelos, 'pose_landmarker_lite.task')),
                running_mode=vision.RunningMode.IMAGE, num_poses=1,
                min_pose_detection_confidence=0.5, min_pose_presence_confidence=0.5))
        if gestos:
            self.video = video
            self.gest = vision.GestureRecognizer.create_from_options(vision.GestureRecognizerOptions(
                base_options=BaseOptions(model_asset_path=os.path.join(modelos, 'gesture_recognizer.task')),
                running_mode=vision.RunningMode.VIDEO if video else vision.RunningMode.IMAGE, num_hands=1,
                min_hand_detection_confidence=0.5, min_hand_presence_confidence=0.5, min_tracking_confidence=0.5))
        if cara:       # 02-12: MediaPipe Face Landmarker (Apache-2.0): 478 puntos + 52 blendshapes + matriz de la cabeza
            self.face = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=os.path.join(modelos, 'face_landmarker.task')),
                running_mode=vision.RunningMode.IMAGE, num_faces=2, output_face_blendshapes=True,
                output_facial_transformation_matrixes=True, min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5))
            onnx = os.path.join(modelos, 'enet_b0_8_best_vgaf.onnx')
            if emociones and os.path.exists(onnx):
                import cv2
                self.emo = cv2.dnn.readNetFromONNX(onnx)     # HSEmotion (A. Savchenko, Apache-2.0), sin red
        self.ts = 0

    def _img(self, bgr):
        import cv2
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        return self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)

    def postura(self, bgr):
        """{'ok', 'cuello', 'cara', 'hombros'}: cuello = alto de la nariz sobre la línea de hombros / ancho de hombros;
 cara = distancia entre orejas / ancho de la foto; hombros = ancho de hombros / ancho de la foto."""
        h, w = bgr.shape[:2]
        r = self.pose.detect(self._img(bgr))
        if not r.pose_landmarks:
            return {'ok': False}
        p = r.pose_landmarks[0]
        nariz, oi, od, hi, hd = p[0], p[7], p[8], p[11], p[12]
        vis = lambda q: getattr(q, 'visibility', 1.0) or 0.0
        if min(vis(hi), vis(hd)) < 0.5 or vis(nariz) < 0.5:
            return {'ok': False}
        ancho = ((hi.x - hd.x) * w) ** 2 + ((hi.y - hd.y) * h) ** 2
        ancho = ancho ** 0.5
        if ancho < 8:
            return {'ok': False}
        cuello = ((hi.y + hd.y) / 2 - nariz.y) * h / ancho
        cara = (((oi.x - od.x) * w) ** 2 + ((oi.y - od.y) * h) ** 2) ** 0.5 / w
        return {'ok': True, 'cuello': round(cuello, 4), 'cara': round(cara, 4), 'hombros': round(ancho / w, 4)}

    def cuerpo(self, bgr):
        """02-12: brazos arriba / mano en la cara / mano en la boca (camara_vida.cuerpo_de)."""
        import camara_vida
        h, w = bgr.shape[:2]
        r = self.pose.detect(self._img(bgr))
        if not r.pose_landmarks:
            return {'tipo': 'cuerpo', 'ok': False}
        d = camara_vida.cuerpo_de(r.pose_landmarks[0], w, h)
        d['tipo'] = 'cuerpo'
        return d

    def objetos(self, bgr):
        """02-12: bebidas en la foto -> {'tipo': 'objetos', 'bebidas': [[x, y, puntaje, clase]]} (x, y = centro 0..1)."""
        h, w = bgr.shape[:2]
        r = self.obj.detect(self._img(bgr))
        beb, com = [], []
        for d in r.detections:
            b, c = d.bounding_box, d.categories[0]
            x = [round((b.origin_x + b.width / 2) / w, 3), round((b.origin_y + b.height / 2) / h, 3),
                 round(float(c.score), 2), c.category_name]
            (com if c.category_name in COMIDAS_COCO else beb).append(x)
        out = {'tipo': 'objetos', 'bebidas': beb}
        if self.comidas:                      # 03-12: dieta (solo con --comidas 1): pizza, sándwich, plátano...
            out['comidas'] = com
        return out

    def cara(self, bgr, emocion=True):
        """02-12: una foto -> números de la cara (camara_vida.resumen_cara) + emoción (si hay modelo)."""
        import cv2
        import numpy as np
        import camara_vida
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        r = self.face.detect(self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb))
        if not r.face_landmarks:
            return {'tipo': 'cara', 'ok': False, 'n': 0}
        h, w = rgb.shape[:2]
        lm = r.face_landmarks[0]
        bs = {c.category_name: c.score for c in r.face_blendshapes[0]} if r.face_blendshapes else {}
        mat = r.facial_transformation_matrixes[0] if r.facial_transformation_matrixes else None
        emo = None
        self.ms_emo = None
        if emocion and self.emo is not None:
            t0 = time.perf_counter()
            try:
                emo = camara_vida.emocion_de_cara(self.emo, rgb, [(p.x, p.y) for p in lm], np, cv2)
            except Exception:
                emo = None
            self.ms_emo = int((time.perf_counter() - t0) * 1000)
        return camara_vida.resumen_cara(bs, [(p.x * w, p.y * h) for p in lm], len(r.face_landmarks), mat, emo)

    def gesto(self, bgr, t_ms=None):
        """(nombre MediaPipe o None, score, x de la muñeca 0..1 o None)."""
        img = self._img(bgr)
        if self.video:
            self.ts = max(self.ts + 1, int(t_ms if t_ms is not None else time.monotonic() * 1000))
            r = self.gest.recognize_for_video(img, self.ts)
        else:
            r = self.gest.recognize(img)
        if not r.hand_landmarks:
            return None, 0.0, None
        x = r.hand_landmarks[0][0].x
        if r.gestures and r.gestures[0]:
            c = r.gestures[0][0]
            return c.category_name, float(c.score), x
        return 'None', 0.0, x


def blanca_o_rara(bgr):
    """'blanca' si la foto es blanca pareja (falla conocida de la Logitech C270), 'tapada' (02-12: tapa puesta, casi
 negro parejo), 'oscura' (pieza a oscuras) o '' si sirve."""
    m, s = float(bgr.mean()), float(bgr.std())
    if m > 245 and s < 4:
        return 'blanca'
    try:
        import camara_vida
        return camara_vida.imagen_tapada(m, s)
    except Exception:
        return ''


# ------------------------------------------------------------------ cámara
class Camara:
    def __init__(self, indice, backend):
        import cv2
        self.cv2 = cv2
        self.indice, self.backend = indice, getattr(cv2, 'CAP_' + backend.upper(), cv2.CAP_ANY)
        self.cap = None

    def abrir(self):
        cv2 = self.cv2
        cap = cv2.VideoCapture(self.indice, self.backend)
        if not cap.isOpened():
            cap.release()
            return False
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        self.cap = cap
        t0 = time.time()                  # deja que la exposición automática se acomode (~0,7 s)
        while time.time() - t0 < 0.7:
            cap.read()
        return True

    def foto(self, ancho=320):
        if self.cap is None:
            return None
        ok, f = self.cap.read()
        if not ok or f is None:
            return None
        h, w = f.shape[:2]
        if w > ancho:
            f = self.cv2.resize(f, (ancho, int(h * ancho / w)), interpolation=self.cv2.INTER_AREA)
        return f

    def soltar(self):
        if self.cap is not None:
            try:
                self.cap.release()
            except Exception:
                pass
        self.cap = None


class CamaraDeFotos(Camara):
    """Solo pruebas (--fotos_prueba "a.jpg;b.jpg"): encargo esas fotos en ronda, sin tocar la cámara de verdad.
 02-12: "negro" en la lista = foto negra pareja (cámara tapada)."""
    def __init__(self, rutas, cada=8):
        import cv2
        import numpy as np
        self.cv2, self.cap, self.i, self.cada = cv2, None, 0, cada
        self.fotos = [np.full((480, 640, 3), 3, dtype=np.uint8) if r == 'negro' else cv2.imread(r)
                      for r in rutas.split(';') if r]

    def abrir(self):
        self.cap = True
        return True

    def foto(self, ancho=320):
        if self.cap is None:
            return None
        self.i += 1
        f = self.fotos[(self.i // self.cada) % len(self.fotos)]
        return self.cv2.resize(f, (ancho, int(f.shape[0] * ancho / f.shape[1])), interpolation=self.cv2.INTER_AREA)

    def soltar(self):
        self.cap = None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fotos_prueba', default='')
    ap.add_argument('--padre', type=int, default=0)
    ap.add_argument('--postura', default='1')
    ap.add_argument('--gestos', default='0')
    ap.add_argument('--vida', default='0')                 # 02-12: cara/cansancio/presencia/interacción
    ap.add_argument('--emociones', default='1')
    ap.add_argument('--cada_vida', type=float, default=2.5)
    ap.add_argument('--pose_vida', type=float, default=5.0)   # 0 = sin cuerpo (de noche, solo cansancio)
    ap.add_argument('--tapa_min', type=float, default=30.0)
    ap.add_argument('--objetos_cada', type=float, default=0.0)   # 02-12: bebidas cada N s (0 = no)
    ap.add_argument('--objetos_umbral', type=float, default=0.3)
    ap.add_argument('--comidas', default='0')               # 03-12: dieta.py: también clases de comida (0 = no)
    ap.add_argument('--nombre', default='')
    ap.add_argument('--evitar', default='Iriun')
    ap.add_argument('--indice', type=int, default=0)
    ap.add_argument('--backend', default='MSMF')
    ap.add_argument('--cada_postura', type=float, default=10.0)
    ap.add_argument('--fps_gestos', type=float, default=8.0)
    ap.add_argument('--modelos', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'herramientas',
                                                      'camara_modelos'))
    ap.add_argument('--base', default=os.path.dirname(os.path.abspath(__file__)))
    ap.add_argument('--ordenes', default='')
    ap.add_argument('--compartida', default='0')           # 03-12: en reunión, solo lectura compartida (WinRT)
    ap.add_argument('--sin_fotos_s', type=float, default=60.0)   # compartida: tanto sin imagen = se rinde
    a = ap.parse_args()
    compartida = a.compartida == '1' and not a.fotos_prueba
    postura, gestos, vida = a.postura == '1', a.gestos == '1', a.vida == '1'
    try:
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)  # BELOW_NORMAL
    except Exception:
        pass
    padre = ctypes.windll.kernel32.OpenProcess(0x00100000, False, a.padre) if a.padre else None
    sys.path.insert(0, a.base)
    import cv2
    cv2.setNumThreads(1)
    import camara as logica                       # DetectorGestos (solo biblioteca estándar)
    import camara_vida as vl                      # 02-12: reglas de la cara (solo biblioteca estándar)
    indice = a.indice
    if not a.fotos_prueba and not compartida and a.backend.upper() == 'MSMF' and (a.nombre or a.evitar):
        try:
            nombres = camaras_mf()
        except Exception as e:
            nombres = []
            emitir({'tipo': 'error', 'texto': 'no pude listar las cámaras: %s' % e})
        i = elegir_indice(nombres, a.nombre, [x for x in a.evitar.split(';') if x], a.indice)
        if i is None:
            emitir({'tipo': 'camara', 'estado': 'no_encontrada', 'camaras': nombres})
            return 3
        indice = i
        emitir({'tipo': 'info', 'camara': nombres[i] if i < len(nombres) else '?', 'indice': i, 'camaras': nombres})
    try:
        an = Analizador(a.modelos, postura=True, gestos=gestos, cara=vida, emociones=vida and a.emociones == '1',
                        objetos=vida and a.objetos_cada > 0, umbral_obj=a.objetos_umbral,
                        comidas=a.comidas == '1')                 # 03-12: dieta (apagada por defecto)
    except Exception as e:
        emitir({'tipo': 'error', 'texto': 'no cargué los modelos: %s' % e})
        return 2
    det = logica.DetectorGestos()
    if compartida:                                 # 03-12: en reunión, sin quitarle la cámara a Meet/Teams
        import camara_compartida
        cam = camara_compartida.CamaraCompartida(a.nombre or 'C920', [x for x in a.evitar.split(';') if x],
                                                 sin_fotos_s=8.0)
        gestos, postura = False, False             # en reunión nada de gestos (palma = "detente", saludo = despertar)
    else:
        cam = CamaraDeFotos(a.fotos_prueba) if a.fotos_prueba else Camara(indice, a.backend)
    fija = gestos or vida or compartida            # con gestos o vida la cámara queda abierta; solo postura: abre y suelta
    ancho = 480 if vida else 320                   # 02-12: caras más chicas (2 personas) con 480
    if fija and not cam.abrir():
        emitir({'tipo': 'camara', 'estado': 'no_abre', 'compartida': compartida,
                'detalle': getattr(cam, 'error', '')[:200]})
        return 3
    if compartida:
        emitir({'tipo': 'info', 'camara': cam.grupo, 'indice': -1, 'compartida': True,
                'formato': '%s, lector %s' % (cam.formato, cam.lector),
                'camaras': [cam.grupo]})
    max_fallas, espera_falla = (max(5, int(a.sin_fotos_s)), 1.0) if compartida else (20, 0.2)
    prox_pose = time.time() + (1.0 if fija else 0.0)
    prox_vida = time.time()
    prox_cuerpo = time.time() + 1.0
    prox_obj = time.time() + 2.0
    cal = 0
    t_uso, cpu0 = time.time(), time.process_time()
    ms = {'ms_pose': None, 'ms_gesto': None, 'ms_cara': None, 'ms_emo': None, 'ms_obj': None}
    fallas = 0
    paso = 1.0 / max(1.0, a.fps_gestos)
    tapada, tapada_hasta = False, 0.0
    rapido_hasta = 0.0                             # 02-12 (estiramientos): orden "estirar" = cuerpo en cada foto 4 min

    def rafaga(n, cada):
        out = []
        for _ in range(n):
            SALIR.wait(cada)
            g = cam.foto(ancho)
            if g is None:
                break
            out.append(an.cara(g, emocion=False))
        return out

    while not SALIR.is_set() and _padre_vivo(padre):
        ahora = time.time()
        leer_ordenes(a.ordenes)
        if SALIR.is_set():
            break
        revisar = False
        while ORDENES:
            o = ORDENES.pop(0)
            if o == 'calibrar':
                cal, prox_pose = 3, ahora
            elif o == 'revisar':
                revisar = True
            elif o == 'estirar':                   # 02-12: pausa de estiramientos: ver el cuerpo más seguido
                rapido_hasta = ahora + 240
        if tapada:                                 # 02-12: tapada = cámara suelta, 0 CPU; se revisa cada tapa_min
            if not revisar and ahora < tapada_hasta:
                SALIR.wait(1.0)
                continue
            if not cam.abrir():
                emitir({'tipo': 'camara', 'estado': 'no_abre', 'compartida': compartida,
                        'detalle': getattr(cam, 'error', '')[:200]})
                return 3
            f = cam.foto(ancho)
            if f is not None and blanca_o_rara(f) == 'tapada':
                emitir({'tipo': 'camara', 'estado': 'tapada', 'pedida': revisar, 'revision': True})
                cam.soltar()
                tapada_hasta = time.time() + max(0.5, a.tapa_min) * 60
                continue
            tapada = False
            emitir({'tipo': 'camara', 'estado': 'destapada', 'pedida': revisar})
            if not fija:
                cam.soltar()
            prox_vida = time.time()
            continue
        toca_pose = (postura or cal) and ahora >= prox_pose
        toca_vida = vida and ahora >= prox_vida
        if not fija and not toca_pose and not revisar:
            SALIR.wait(min(1.0, max(0.05, prox_pose - ahora)))
            continue
        if fija and not gestos and not toca_vida and not toca_pose and not revisar:
            prox = min([x for x, on in ((prox_vida, vida), (prox_pose, postura or cal)) if on] or [ahora + 1.0])
            SALIR.wait(min(1.0, max(0.05, prox - ahora)))    # vida sola: no lee fotos que nadie usa
            continue
        if not fija and not cam.abrir():
            emitir({'tipo': 'camara', 'estado': 'no_abre'})
            return 3
        f = cam.foto(ancho)
        if f is None:
            fallas += 1
            if fallas >= max_fallas or not fija:
                emitir({'tipo': 'camara', 'estado': 'sin_fotos', 'compartida': compartida,
                        'detalle': getattr(cam, 'error', '')[:200]})
                cam.soltar()
                return 3
            SALIR.wait(espera_falla)
            continue
        fallas = 0
        est = blanca_o_rara(f)
        if est == 'blanca':
            emitir({'tipo': 'camara', 'estado': 'blanca'})
            cam.soltar()
            return 3
        if est == 'tapada':
            emitir({'tipo': 'camara', 'estado': 'tapada', 'pedida': revisar})
            cam.soltar()
            tapada, tapada_hasta = True, time.time() + max(0.5, a.tapa_min) * 60
            continue
        if revisar:
            emitir({'tipo': 'camara', 'estado': 'destapada', 'pedida': True})
        if gestos:
            t0 = time.perf_counter()
            g, sc, x = an.gesto(f if ancho == 320 else cv2.resize(f, (320, int(f.shape[0] * 320 / f.shape[1]))))
            ms['ms_gesto'] = int((time.perf_counter() - t0) * 1000)
            ev = det.paso(time.time(), g, sc, x)
            if ev:
                emitir({'tipo': 'gesto', 'gesto': ev})
        if toca_vida:
            prox_vida = ahora + max(0.5, a.cada_vida)
            t0 = time.perf_counter()
            d = an.cara(f, emocion=a.emociones == '1')
            ms['ms_cara'] = int((time.perf_counter() - t0) * 1000)
            ms['ms_emo'] = getattr(an, 'ms_emo', None)
            if est == 'oscura':
                d['oscura'] = True
            emitir(d)
            if d.get('ok'):
                if vl.candidato_bostezo(d):
                    if vl.confirmar_bostezo([d] + rafaga(3, 0.5)):
                        emitir({'tipo': 'bostezo'})
                elif vl.ojos_cerrados(d):
                    if vl.confirmar_ojos([d] + rafaga(2, 0.4)):
                        emitir({'tipo': 'ojos_cerrados'})
            if a.pose_vida > 0 and ahora >= prox_cuerpo:
                prox_cuerpo = ahora + (min(a.pose_vida, a.cada_vida) if ahora < rapido_hasta else a.pose_vida)
                emitir(an.cuerpo(f))
            if an.obj is not None and ahora >= prox_obj:
                prox_obj = ahora + a.objetos_cada
                t0 = time.perf_counter()
                emitir(an.objetos(f))
                ms['ms_obj'] = int((time.perf_counter() - t0) * 1000)
        if toca_pose:
            t0 = time.perf_counter()
            d = an.postura(f)
            ms['ms_pose'] = int((time.perf_counter() - t0) * 1000)
            d['tipo'] = 'pose'
            if cal:
                d['calibrar'] = True
                cal -= 1
            emitir(d)
            prox_pose = time.time() + (0.6 if cal else max(2.0, a.cada_postura))
            if not fija and not cal:
                cam.soltar()                       # solo postura: la cámara se suelta entre fotos
        if time.time() - t_uso >= 60:
            cpu1, t1 = time.process_time(), time.time()
            emitir({'tipo': 'uso', 'cpu': round((cpu1 - cpu0) / (t1 - t_uso) * 100, 1), 'mb': _memoria_mb(), **ms})
            t_uso, cpu0 = t1, cpu1
        if fija:
            espera = paso - (time.time() - ahora) if gestos else 1.0
            if vida:
                espera = min(espera, prox_vida - time.time())
            if postura or cal:
                espera = min(espera, prox_pose - time.time())
            SALIR.wait(max(0.0, min(1.0, espera)))
    cam.soltar()
    return 0


if __name__ == '__main__':
    sys.exit(main())
