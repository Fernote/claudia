# Muestras extra con las voces Piper locales (modelos\voces_piper), con variaciones de velocidad y ruido.
# Correr con el venv de Claudia (tiene piper-tts). Uso: generar_piper.py claude|claude
import os, sys, glob, random, wave
import numpy as np
from scipy.signal import resample_poly
from scipy.io import wavfile
from piper import PiperVoice, SynthesisConfig
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
AQUI = os.path.dirname(os.path.abspath(__file__))
que = sys.argv[1]
TEXTOS = {'claude': ['Claude.', '¡Claude!', '¿Claude?', 'Claude,', 'Mícu.', 'Mikú.', 'Oye, Claude.'],
          'claude': ['Claude.', '¡Claude!', '¿Claude?', 'Claude,', 'Dracónia.']}[que]
sal = os.path.join(AQUI, 'datos', 'pos_' + que)
os.makedirs(sal, exist_ok=True)
random.seed(5)
for ruta in glob.glob(os.path.join(BASE, 'modelos', 'voces_piper', '*.onnx')):
    voz = PiperVoice.load(ruta, use_cuda=False)
    nom = os.path.basename(ruta)[:-5]
    for i in range(40):
        t = random.choice(TEXTOS)
        cfg = SynthesisConfig(length_scale=random.uniform(0.8, 1.35), noise_scale=random.uniform(0.4, 1.0),
                              noise_w_scale=random.uniform(0.5, 1.2))
        tmp = os.path.join(BASE, 'tmp', 'ww_piper.wav')
        with wave.open(tmp, 'wb') as wf:
            voz.synthesize_wav(t, wf, syn_config=cfg)
        sr, a = wavfile.read(tmp)
        a = a.astype(np.float32) / 32768.0
        if sr != 16000:
            a = resample_poly(a, 16000, sr)
        wavfile.write(os.path.join(sal, 'piper_%s_%d.wav' % (nom, i)), 16000,
                      np.clip(a * 32767, -32768, 32767).astype(np.int16))
    print(nom, 'listo', flush=True)
