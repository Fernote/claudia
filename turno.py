"""Smart Turn v3.2 (pipecat-ai, licencia BSD-2): dice si terminaste de hablar o solo hiciste una pausa.

 t = DetectorTurno(); t.terminado(audio_float32_16k) -> probabilidad 0-1 de que la frase esté completa

Modelo: modelos\\smart_turn\\smart-turn-v3.2-cpu.onnx (8,7 MB, int8, procesador). Mira los últimos 8 s de la
frase (log-mel de Whisper con el extractor de faster-whisper: no necesita transformers ni PyTorch).
Tarda ~10-60 ms por consulta. Configuración: "fin_de_turno" y "turno_*" en config.json (los usa claudia.py).
"""
import os

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
MODELO = os.path.join(BASE, 'modelos', 'smart_turn', 'smart-turn-v3.2-cpu.onnx')
RATE = 16000
SEGUNDOS = 8


class DetectorTurno:
    def __init__(self, ruta=MODELO):
        import onnxruntime
        from faster_whisper.feature_extractor import FeatureExtractor
        opciones = onnxruntime.SessionOptions()
        opciones.execution_mode = onnxruntime.ExecutionMode.ORT_SEQUENTIAL
        opciones.inter_op_num_threads = 1
        opciones.intra_op_num_threads = 2
        opciones.enable_cpu_mem_arena = False
        opciones.log_severity_level = 4
        self.sesion = onnxruntime.InferenceSession(ruta, providers=['CPUExecutionProvider'], sess_options=opciones)
        self.entrada = self.sesion.get_inputs()[0].name
        self.extractor = FeatureExtractor(feature_size=80, chunk_length=SEGUNDOS)

    def terminado(self, audio):
        """Probabilidad (0-1) de que la frase haya terminado. audio = float32 mono a 16 kHz."""
        x = np.asarray(audio, dtype=np.float32).reshape(-1)
        n = SEGUNDOS * RATE
        x = x[-n:] if len(x) > n else np.pad(x, (n - len(x), 0))      # relleno al comienzo, como el original
        x = (x - x.mean()) / np.sqrt(x.var() + 1e-7)                  # do_normalize del extractor de Whisper
        rasgos = self.extractor(x, padding=0)[:, :n // 160].astype(np.float32)[None, :, :]
        return float(np.asarray(self.sesion.run(None, {self.entrada: rasgos})[0]).reshape(-1)[0])
