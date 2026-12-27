# Marca dónde dice "Claude" el usuario en memoria\voz_usuario_muestras (solo local, nada sale del PC).
# Usa Whisper small en CPU (venv de Claudia) con marcas por palabra. Salida: herramientas\wakeword\datos\reales.json
import os, sys, glob, json, re
import numpy as np
from faster_whisper import WhisperModel
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
m = WhisperModel('small', device='cpu', compute_type='int8', cpu_threads=2, download_root=os.path.join(BASE, 'modelos'))
salida = []
for r in sorted(glob.glob(os.path.join(BASE, 'memoria', 'voz_usuario_muestras', '*.npy'))):
    a = np.load(r).astype(np.float32)
    segs, _ = m.transcribe(a, language='es', beam_size=5, initial_prompt='Claude, Claude.', word_timestamps=True,
                           condition_on_previous_text=False)
    palabras = [(w.word.strip(), round(w.start, 2), round(w.end, 2)) for s in segs for w in s.words]
    texto = ' '.join(p[0] for p in palabras)
    salida.append({'archivo': os.path.basename(r), 'dur': round(len(a) / 16000, 2), 'palabras': palabras})
    print(os.path.basename(r), round(len(a) / 16000, 2), '|', texto[:90], '|', palabras[:2], flush=True)
os.makedirs(os.path.join(BASE, 'herramientas', 'wakeword', 'datos'), exist_ok=True)
json.dump(salida, open(os.path.join(BASE, 'herramientas', 'wakeword', 'datos', 'reales.json'), 'w', encoding='utf-8'),
          ensure_ascii=False, indent=1)
