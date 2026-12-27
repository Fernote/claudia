"""Detector de voz Silero VAD (v6) para Claudia, con la misma forma de uso que webrtcvad:
 vad = SileroVad(); vad.is_speech(trozo_bytes_int16, 16000) -> True / False

Usa el modelo ONNX que ya trae faster-whisper (faster_whisper/assets/silero_vad_v6.onnx, licencia MIT) con
onnxruntime en el procesador: no descarga nada ni usa la tarjeta de video. Cada ~32 ms de audio corre el modelo
una vez (~0,1-0,3 ms). Acepta trozos de cualquier largo (Claudia le pasa 30 ms): junta el audio por dentro.
Umbral con histéresis: empieza a contar como voz sobre "umbral" y deja de contar bajo "umbral - 0.15", más una
"cola" de ~100 ms (como webrtcvad) para no cortar en pausas cortas.
Configuración: "vad": "silero" o "webrtc", "vad_umbral" y "vad_cola_ms" en config.json (los usa claudia.py).
Comparación con webrtcvad: pruebas_mejoras\\evaluar_vad_turno.py y resultado_vad_turno.txt.
"""
import os

import numpy as np

TROZO = 512           # 32 ms a 16 kHz: lo que pide el modelo
CONTEXTO = 64         # muestras del trozo anterior que el modelo necesita delante


def ruta_modelo():
    import faster_whisper
    return os.path.join(os.path.dirname(faster_whisper.__file__), 'assets', 'silero_vad_v6.onnx')


_SESION = None


def _sesion():
    """Una sola sesión ONNX para todos los detectores (el estado de cada uno va aparte)."""
    global _SESION
    if _SESION is None:
        import onnxruntime
        opciones = onnxruntime.SessionOptions()
        opciones.inter_op_num_threads = 1
        opciones.intra_op_num_threads = 1
        opciones.enable_cpu_mem_arena = False
        opciones.log_severity_level = 4
        _SESION = onnxruntime.InferenceSession(ruta_modelo(), providers=['CPUExecutionProvider'],
                                               sess_options=opciones)
    return _SESION


class SileroVad:
    def __init__(self, umbral=0.5, cola_ms=100, puerta_db=None):
        self.umbral = float(umbral)
        # "vad_puerta_db" (-60): trozos más bajitos que esto son silencio y no pasan por el modelo (None = siempre)
        self.puerta_db = None if puerta_db in (None, '', 0) else float(puerta_db)
        self.silencio_n = 0
        # tras la voz, sigue contando como voz ~100 ms (como hace webrtcvad): no corta en pausas cortas
        self.cola = max(0, int(round(cola_ms / 32.0)))
        self.sesion = _sesion()
        self.reset()

    def reset(self):
        self.h = np.zeros((1, 1, 128), dtype=np.float32)
        self.c = np.zeros((1, 1, 128), dtype=np.float32)
        self.contexto = np.zeros(CONTEXTO, dtype=np.float32)
        self.pendiente = np.zeros(0, dtype=np.float32)
        self.prob = 0.0
        self.voz = self.activo = False
        self.quedan = 0

    def probabilidad(self, audio_f32):
        """Corre el modelo con todo el audio nuevo (float32 a 16 kHz) y devuelve la última probabilidad."""
        self.pendiente = np.concatenate([self.pendiente, audio_f32])
        while len(self.pendiente) >= TROZO:
            trozo, self.pendiente = self.pendiente[:TROZO], self.pendiente[TROZO:]
            entrada = np.concatenate([self.contexto, trozo])[None, :]
            salida, self.h, self.c = self.sesion.run(None, {'input': entrada, 'h': self.h, 'c': self.c})
            self.contexto = trozo[-CONTEXTO:]
            self.prob = float(np.asarray(salida).reshape(-1)[0])
            if self.prob >= self.umbral or (self.activo and self.prob >= self.umbral - 0.15):
                self.activo, self.quedan = True, self.cola
            elif self.quedan > 0:
                self.quedan -= 1
            else:
                self.activo = False
            self.voz = self.activo or self.quedan > 0
        return self.prob

    def is_speech(self, datos, rate=16000):
        """Igual que webrtcvad.Vad.is_speech: datos = bytes int16 mono a 16 kHz."""
        audio = np.frombuffer(datos, dtype=np.int16).astype(np.float32) / 32768.0
        if self.puerta_db is not None and len(audio):
            db = 20 * np.log10(float(np.sqrt(np.mean(audio * audio))) + 1e-9)
            if db < self.puerta_db:
                self.silencio_n += len(audio)
            else:
                self.silencio_n = 0
            if self.silencio_n > 8000:
                # más de 0,5 s de silencio de verdad: no se corre el modelo (ahorra CPU); cuenta como "no voz"
                # (las pausas cortas entre palabras sí pasan por el modelo, así corta las frases igual que antes)
                self.pendiente = np.zeros(0, dtype=np.float32)
                self.prob = 0.0
                if self.quedan > 0:
                    self.quedan -= 1
                else:
                    self.activo = False
                self.voz = self.activo or self.quedan > 0
                if self.silencio_n >= 16000 and not self.voz:      # 1 s callado: el modelo parte de cero
                    self.h[:] = 0
                    self.c[:] = 0
                    self.contexto[:] = 0
                return self.voz
        self.probabilidad(audio)
        return self.voz
