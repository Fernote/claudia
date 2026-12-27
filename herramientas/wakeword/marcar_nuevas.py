# Marca SOLO las grabaciones reales aún no marcadas y las suma a datos\reales.json (13-11).
# Lee memoria\voz_usuario_muestras y la copia permanente datos\voz_real (voz_usuario rota a 40 y se pierden).
import os, glob, json, shutil
import numpy as np
from faster_whisper import WhisperModel
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DAT = os.path.join(BASE, 'herramientas', 'wakeword', 'datos')
COPIA = os.path.join(DAT, 'voz_real')
os.makedirs(COPIA, exist_ok=True)
for r in glob.glob(os.path.join(BASE, 'memoria', 'voz_usuario_muestras', '*.npy')):
    if not os.path.exists(os.path.join(COPIA, os.path.basename(r))):
        shutil.copy2(r, COPIA)
ruta = os.path.join(DAT, 'reales.json')
salida = json.load(open(ruta, encoding='utf-8')) if os.path.exists(ruta) else []
hechos = {x['archivo'] for x in salida}
nuevos = [r for r in sorted(glob.glob(os.path.join(COPIA, '*.npy'))) if os.path.basename(r) not in hechos]
if nuevos:
    m = WhisperModel('small', device='cpu', compute_type='int8', cpu_threads=int(os.environ.get('WW_HILOS', '4')), download_root=os.path.join(BASE, 'modelos'))
for r in nuevos:
    a = np.load(r).astype(np.float32)
    segs, _ = m.transcribe(a, language='es', beam_size=5, initial_prompt='Claude, Claude.', word_timestamps=True,
                           condition_on_previous_text=False)
    palabras = [(w.word.strip(), round(w.start, 2), round(w.end, 2)) for s in segs for w in s.words]
    salida.append({'archivo': os.path.basename(r), 'dur': round(len(a) / 16000, 2), 'palabras': palabras})
    print(os.path.basename(r), '|', ' '.join(p[0] for p in palabras)[:90], flush=True)
json.dump(salida, open(ruta, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('total marcadas', len(salida), 'nuevas', len(nuevos))
