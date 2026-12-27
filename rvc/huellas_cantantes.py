"""Huellas de voz (embeddings) de trozos de una voz cantada, para saber QUIÉN canta cada parte (dúo por cantante,
03-12-2026). Corre con el Python de Claudia (venv\\Scripts\\python.exe -I -B), que tiene sherpa-onnx y el modelo
ERes2Net de "solo mi voz" (modelos\\voz_usuario); el servidor de voz (rvc\\venv) no lo tiene y lo llama aparte.
Uso: python huellas_cantantes.py <voz16.npy> <ventanas.npy> <salida.npy> [modelo.onnx]
voz16.npy: float32 mono 16 kHz. ventanas.npy: (n, 2) segundos [inicio, fin]. salida: (n, d) float32, largo 1.
Solo CPU (2 hilos), nada suena ni se guarda fuera de <salida.npy>."""
import os
import sys

import numpy as np

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODELO = '3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx'


def main():
    voz_p, vent_p, sal_p = sys.argv[1:4]
    modelo = sys.argv[4] if len(sys.argv) > 4 else MODELO
    import sherpa_onnx
    ruta = modelo if os.path.isabs(modelo) else os.path.join(BASE, 'modelos', 'voz_usuario', modelo)
    cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=ruta, num_threads=2, provider='cpu', debug=False)
    if not cfg.validate():
        raise SystemExit('modelo no válido: %s' % ruta)
    ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
    x = np.load(voz_p).astype(np.float32).ravel()
    vent = np.load(vent_p).reshape(-1, 2)
    sal = []
    for a, b in vent:
        t = x[max(0, int(a * 16000)):int(b * 16000)]
        if len(t) < 1600:
            t = np.pad(t, (0, 1600 - len(t)))
        s = ext.create_stream()
        s.accept_waveform(16000, t)
        s.input_finished()
        v = np.asarray(ext.compute(s), dtype=np.float32)
        sal.append(v / (np.linalg.norm(v) + 1e-9))
    np.save(sal_p, np.stack(sal) if sal else np.zeros((0, 1), np.float32))


if __name__ == '__main__':
    main()
