"""Cámara COMPARTIDA (03-12): leer la C920 en modo "solo lectura compartida" de Windows (Frame Server).

Pedido del usuario: "cuando esté en reunión, ve cómo puedes compartir la cámara con Claude".
OpenCV (MSMF) abre la cámara como DUEÑA (control exclusivo): con Claude dueña, Meet/Teams abren la cámara pero no reciben
imagen (medido el 02-12). Windows 10/11 tiene otra forma: WinRT MediaCapture con SharingMode = SharedReadOnly. Así Claude
solo MIRA los cuadros que la cámara ya encargo a la app que la controla (Meet en Brave), sin cambiar nada de la cámara
(ni resolución, ni enfoque, ni luz). Lo usa camara_vision.py con `--compartida 1` (solo durante reuniones).

Necesita en herramientas\\camara_venv: winrt-runtime y winrt-Windows.Media.Capture(.Frames), Devices.Enumeration,
Graphics.Imaging, Storage.Streams, Foundation(.Collections), Media, Media.MediaProperties (3.2.1, instalados el 03-12).
Nunca guarda fotos. Historial: "Cámara compartida en reuniones (03-12)".
"""
import asyncio
import threading
import time


def disponible():
    """'' si se puede usar; si no, el motivo (falta un paquete)."""
    try:
        import winrt.windows.media.capture  # noqa: F401
        import winrt.windows.media.capture.frames  # noqa: F401
        import winrt.windows.graphics.imaging  # noqa: F401
        import winrt.windows.storage.streams  # noqa: F401
        return ''
    except Exception as e:                  # pragma: no cover (depende del entorno)
        return 'faltan los paquetes winrt (%s)' % e


USADOS = (   # 03-12: (módulo, clase, atributo) que usa este archivo; firmas() los revisa SIN abrir la cámara
    ('winrt.windows.media.capture', 'MediaCapture', 'initialize_with_settings_async'),
    ('winrt.windows.media.capture', 'MediaCapture', 'create_frame_reader_async'),
    ('winrt.windows.media.capture', 'MediaCapture', 'frame_sources'),
    ('winrt.windows.media.capture', 'MediaCapture', 'close'),
    ('winrt.windows.media.capture', 'MediaCaptureInitializationSettings', 'source_group'),
    ('winrt.windows.media.capture', 'MediaCaptureInitializationSettings', 'sharing_mode'),
    ('winrt.windows.media.capture', 'MediaCaptureInitializationSettings', 'memory_preference'),
    ('winrt.windows.media.capture', 'MediaCaptureInitializationSettings', 'streaming_capture_mode'),
    ('winrt.windows.media.capture', 'MediaCaptureSharingMode', 'SHARED_READ_ONLY'),
    ('winrt.windows.media.capture', 'MediaCaptureMemoryPreference', 'CPU'),
    ('winrt.windows.media.capture', 'StreamingCaptureMode', 'VIDEO'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSourceGroup', 'find_all_async'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSourceGroup', 'display_name'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSourceKind', 'COLOR'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReaderStartStatus', 'SUCCESS'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReader', 'start_async'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReader', 'stop_async'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReader', 'try_acquire_latest_frame'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReader', 'close'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReference', 'video_media_frame'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReference', 'close'),
    ('winrt.windows.media.capture.frames', 'VideoMediaFrame', 'software_bitmap'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSource', 'info'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSource', 'current_format'),
    ('winrt.windows.media.capture.frames', 'MediaFrameSourceInfo', 'source_kind'),
    ('winrt.windows.graphics.imaging', 'SoftwareBitmap', 'convert'),
    ('winrt.windows.graphics.imaging', 'SoftwareBitmap', 'copy_to_buffer'),
    ('winrt.windows.graphics.imaging', 'SoftwareBitmap', 'bitmap_pixel_format'),
    ('winrt.windows.graphics.imaging', 'SoftwareBitmap', 'pixel_width'),
    ('winrt.windows.graphics.imaging', 'SoftwareBitmap', 'pixel_height'),
    ('winrt.windows.graphics.imaging', 'BitmapPixelFormat', 'BGRA8'),
    ('winrt.windows.storage.streams', 'Buffer', 'capacity'),
    ('winrt.windows.storage.streams', 'Buffer', 'length'),
    ('winrt.windows.media.capture', 'MediaCapture', 'create_frame_reader_with_subtype_async'),
    ('winrt.windows.media.mediaproperties', 'MediaEncodingSubtypes', 'bgra8'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReader', 'acquisition_mode'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReaderAcquisitionMode', 'REALTIME'),
    ('winrt.windows.media.capture.frames', 'MediaFrameReference', 'buffer_media_frame'),
    ('winrt.windows.media.capture.frames', 'VideoMediaFrame', 'frame_reference'),
    ('winrt.windows.media.capture.frames', 'BufferMediaFrame', 'buffer'),
)


def firmas():
    """03-12: lista de lo que FALTA en winrt (vacía = todo existe). No abre la cámara."""
    import importlib
    falta = []
    for mod, cls, at in USADOS:
        try:
            c = getattr(importlib.import_module(mod), cls)
            if not hasattr(c, at):
                falta.append('%s.%s' % (cls, at))
        except Exception as e:
            falta.append('%s (%s)' % (cls, e))
    return falta


def decodificar_jpeg(datos, np=None):
    """Bytes JPEG -> BGR (OpenCV) o None."""
    if np is None:
        import numpy as np
    import cv2
    if not datos or datos[:2] != b'\xff\xd8':
        return None
    return cv2.imdecode(np.frombuffer(datos, dtype=np.uint8), cv2.IMREAD_COLOR)


def elegir_grupo(nombres, nombre='', evitar=()):
    """Índice del grupo de cámara a usar: el que contiene `nombre` (sin mayúsculas); si no hay nombre, el primero que
 no esté en `evitar`. None si no hay. Pura (para pruebas)."""
    ev = [e.lower() for e in evitar if e]
    for i, n in enumerate(nombres):
        nl = (n or '').lower()
        if any(e in nl for e in ev):
            continue
        if not nombre or nombre.lower() in nl:
            return i
    return None


class CamaraCompartida:
    """Misma forma que camara_vision.Camara: abrir() -> bool, foto(ancho) -> BGR numpy o None, soltar().
 `sin_fotos_s` = cuántos segundos sin cuadro nuevo cuentan como "sin imagen" (p. ej. Meet apagó su cámara)."""

    def __init__(self, nombre='C920', evitar=('Iriun',), sin_fotos_s=8.0, espera_abrir_s=10.0):
        self.nombre, self.evitar = nombre, tuple(evitar or ())
        self.sin_fotos_s, self.espera_abrir_s = sin_fotos_s, espera_abrir_s
        self.cap = None                     # "abierta" (como camara_vision.Camara)
        self.mc = self.reader = None
        self.loop = self.hilo = None
        self.error = ''
        self.grupo = ''
        self.formato = ''
        self.ult_cuadro_t = 0.0
        self.ult = None                     # último cuadro BGR (si no llegó uno nuevo se repite hasta sin_fotos_s)
        self.cuadros = 0
        self.recibidos = 0                  # cuadros que entregó Windows (con o sin imagen usable)
        self.sin_imagen = 0                 # recibidos sin imagen (ni bitmap ni JPEG)
        self.lector = ''

    # -- bucle asyncio propio (WinRT es asíncrono)
    def _correr(self, coro, timeout):
        if self.loop is None:
            self.loop = asyncio.new_event_loop()
            self.hilo = threading.Thread(target=self.loop.run_forever, daemon=True, name='camara_compartida')
            self.hilo.start()
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    async def _abrir(self):
        from winrt.windows.media.capture import (MediaCapture, MediaCaptureInitializationSettings,
                                                 MediaCaptureSharingMode, MediaCaptureMemoryPreference,
                                                 StreamingCaptureMode)
        from winrt.windows.media.capture.frames import (MediaFrameSourceGroup, MediaFrameSourceKind,
                                                        MediaFrameReaderStartStatus)
        grupos = list(await MediaFrameSourceGroup.find_all_async())
        nombres = [g.display_name for g in grupos]
        i = elegir_grupo(nombres, self.nombre, self.evitar)
        if i is None:
            self.error = 'no encontré la cámara "%s" (veo: %s)' % (self.nombre, ', '.join(nombres) or 'ninguna')
            return False
        g = grupos[i]
        self.grupo = g.display_name
        st = MediaCaptureInitializationSettings()
        st.source_group = g
        st.sharing_mode = MediaCaptureSharingMode.SHARED_READ_ONLY
        st.memory_preference = MediaCaptureMemoryPreference.CPU
        st.streaming_capture_mode = StreamingCaptureMode.VIDEO
        mc = MediaCapture()
        # 03-12: en winrt 3.x las sobrecargas tienen nombre propio: initialize_async() es SIN parámetros
        # ("Invalid parameter count" en la 1.ª prueba real); con ajustes es initialize_with_settings_async
        await mc.initialize_with_settings_async(st)
        self.mc = mc
        fuente = None
        for _k, s in mc.frame_sources.items():
            if s.info.source_kind == MediaFrameSourceKind.COLOR:
                fuente = s
                break
        if fuente is None:
            self.error = 'la cámara no tiene fuente de color'
            return False
        try:
            f = fuente.current_format
            self.formato = '%s %dx%d' % (f.subtype, f.video_format.width, f.video_format.height)
        except Exception:
            self.formato = '?'
        # 03-12 (2.ª prueba real): la C920 encargo MJPG 1280x720 y con MJPG video_media_frame.software_bitmap viene
        # None (comprimido) -> 0 fotos. Se pide el lector en BGRA8 (Media Foundation agrega el decodificador; no
        # cambia el formato de la cámara, que en SharedReadOnly no se puede). Si eso falla: lector normal y el
        # JPEG del buffer se decodifica con OpenCV (_tomar).
        # 03-12 (3.ª prueba real): con BGRA8 start_async dio 3 = OutputFormatNotSupported (SharedReadOnly no deja
        # convertir) -> orden de lectores: si la fuente es MJPG, primero el NATIVO (sin subtipo) + JPEG con OpenCV;
        # si no, BGRA8 y luego nativo. Un lector que no parte se cierra y se prueba el siguiente.
        es_mjpg = 'mjpg' in self.formato.lower() or 'mjpeg' in self.formato.lower()
        orden = ['nativo', 'BGRA8'] if es_mjpg else ['BGRA8', 'nativo']
        notas = []
        for tipo in orden:
            rd = None
            try:
                if tipo == 'BGRA8':
                    from winrt.windows.media.mediaproperties import MediaEncodingSubtypes
                    rd = await mc.create_frame_reader_with_subtype_async(fuente, MediaEncodingSubtypes.bgra8)
                else:
                    rd = await mc.create_frame_reader_async(fuente)
                try:
                    from winrt.windows.media.capture.frames import MediaFrameReaderAcquisitionMode
                    rd.acquisition_mode = MediaFrameReaderAcquisitionMode.REALTIME
                except Exception:
                    pass
                estado = await rd.start_async()
            except Exception as e:
                notas.append('%s: %s' % (tipo, str(e)[:80] or type(e).__name__))
                estado = None
            if estado == MediaFrameReaderStartStatus.SUCCESS:
                self.reader = rd
                self.lector = tipo + (' (antes: %s)' % '; '.join(notas) if notas else '')
                return True
            if estado is not None:
                notas.append('%s: no partió (%s)' % (tipo, estado))
            if rd is not None:
                try:
                    rd.close()
                except Exception:
                    pass
        self.lector = 'ninguno'
        self.error = 'el lector no partió (%s)' % '; '.join(notas)
        return False

    def abrir(self):
        self.error = ''
        falta = disponible()
        if falta:
            self.error = falta
            return False
        try:
            ok = self._correr(self._abrir(), self.espera_abrir_s)
        except Exception as e:
            self.error = 'no pude abrirla compartida: %s' % (str(e)[:200] or type(e).__name__)
            ok = False
        if not ok:
            self.soltar()
            return False
        self.cap = True
        self.ult_cuadro_t = time.time()     # plazo para el primer cuadro
        # espera el primer cuadro (hasta sin_fotos_s): si no llega, igual queda abierta; foto() dirá None
        t0 = time.time()
        while time.time() - t0 < min(3.0, self.sin_fotos_s):
            if self._tomar() is not None:
                break
            time.sleep(0.1)
        return True

    def _tomar(self):
        """Último cuadro nuevo como BGR, o None si no hay uno nuevo."""
        rd = self.reader
        if rd is None:
            return None
        fr = rd.try_acquire_latest_frame()
        if fr is None:
            return None
        try:
            self.recibidos += 1
            vf = fr.video_media_frame
            sb = vf.software_bitmap if vf is not None else None
            import numpy as np
            if sb is None:                  # comprimido (MJPG) sin decodificar: el JPEG viene en el buffer
                bgr = self._jpeg(fr, np)
                if bgr is not None:
                    self.ult, self.ult_cuadro_t = bgr, time.time()
                    self.cuadros += 1
                else:
                    self.sin_imagen += 1
                return bgr
            from winrt.windows.graphics.imaging import SoftwareBitmap, BitmapPixelFormat
            from winrt.windows.storage.streams import Buffer
            if sb.bitmap_pixel_format != BitmapPixelFormat.BGRA8:
                sb = SoftwareBitmap.convert(sb, BitmapPixelFormat.BGRA8)
            w, h = sb.pixel_width, sb.pixel_height
            buf = Buffer(w * h * 4)
            sb.copy_to_buffer(buf)
            a = np.frombuffer(memoryview(buf), dtype=np.uint8, count=w * h * 4).reshape(h, w, 4)
            bgr = np.ascontiguousarray(a[:, :, :3])
            self.ult, self.ult_cuadro_t = bgr, time.time()
            self.cuadros += 1
            return bgr
        finally:
            try:
                fr.close()
            except Exception:
                pass

    @staticmethod
    def _jpeg(fr, np):
        """MJPG sin decodificar: bytes del buffer (de video_media_frame o buffer_media_frame) -> OpenCV."""
        for obtener in (lambda: fr.video_media_frame.frame_reference.buffer_media_frame,
                        lambda: fr.buffer_media_frame):
            try:
                bm = obtener()
                b = bm.buffer if bm is not None else None
                if b is None or not b.length:
                    continue
                return decodificar_jpeg(bytes(memoryview(b))[:b.length], np)
            except Exception:
                continue
        return None

    def foto(self, ancho=320):
        if self.cap is None:
            return None
        try:
            f = self._tomar()
        except Exception as e:
            self.error = 'cuadro con error: %s' % str(e)[:160]
            f = None
        if f is None:
            if self.ult is None or time.time() - self.ult_cuadro_t > self.sin_fotos_s:
                return None
            f = self.ult
        h, w = f.shape[:2]
        if w > ancho:
            import cv2
            f = cv2.resize(f, (ancho, int(h * ancho / w)), interpolation=cv2.INTER_AREA)
        return f

    async def _cerrar(self):
        rd, mc = self.reader, self.mc
        self.reader = self.mc = None
        if rd is not None:
            try:
                await rd.stop_async()
            except Exception:
                pass
            try:
                rd.close()
            except Exception:
                pass
        if mc is not None:
            try:
                mc.close()
            except Exception:
                pass

    def soltar(self):
        self.cap = None
        self.ult = None
        if self.loop is not None:
            try:
                self._correr(self._cerrar(), 5)
            except Exception:
                pass
            try:
                self.loop.call_soon_threadsafe(self.loop.stop)
            except Exception:
                pass
            self.loop = self.hilo = None


if __name__ == '__main__':                  # prueba a mano: venv de la cámara, SOLO sin reunión
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:
        pass
    c = CamaraCompartida(sys.argv[1] if len(sys.argv) > 1 else 'C920')
    t0 = time.time()
    ok = c.abrir()
    print('abrir', ok, round(time.time() - t0, 2), 's', c.grupo, c.formato, 'lector', c.lector, c.error)
    n = 0
    for _ in range(int(float(sys.argv[2]) if len(sys.argv) > 2 else 5) * 2):
        f = c.foto(480)
        if f is not None:
            n += 1
        time.sleep(0.5)
    print('fotos', n, 'cuadros', c.cuadros, 'recibidos de Windows', c.recibidos, 'sin imagen', c.sin_imagen, 'forma', None if c.ult is None else c.ult.shape,
          'media', None if c.ult is None else round(float(c.ult.mean()), 1), c.error)
    c.soltar()
