"""Oído de Miku al cantar ("canto_guia_letra", 25-10-2026): transcribe trozos de voz cantada con Whisper.

Lo lanza rvc\\cantar.py (servidor de voz) como proceso aparte con el Python de Claudia (venv\\Scripts\\python.exe),
porque faster-whisper está instalado en el venv de Claudia y no en el del servidor. Vive solo mientras se prepara una
canción: carga Whisper una vez, transcribe lo que le pidan y se cierra (suelta la tarjeta de video).

Protocolo (una línea JSON por pedido, por stdin/stdout):
  -> {"wav": "<ruta .wav mono>", "idioma": "es" | null}
  <- {"ok": true, "texto": "...", "idioma": "es", "prob": 0.98, "s": 0.8}
  -> {"fin": true}   (o cerrar stdin)  -> se cierra
Primera línea que escribe al arrancar: {"listo": true, "modelo": ..., "equipo": "cuda"|"cpu", "s": <carga>}.
Nunca escribe la letra ni lo transcrito en archivos (solo lo devuelve a cantar.py).
"""
import glob
import json
import os
import sys
import time
import wave

BASE = os.path.dirname(os.path.abspath(__file__))
for _var in ('TMP', 'TEMP'):                    # nada temporal en el disco C
    os.environ[_var] = os.path.join(BASE, 'tmp')
os.environ.setdefault('HF_HUB_OFFLINE', '1')    # los modelos ya están en modelos\: no preguntar a internet
for _d in glob.glob(os.path.join(sys.prefix, 'Lib', 'site-packages', 'nvidia', '*', 'bin')):   # cuBLAS (como Claudia)
    try:
        os.add_dll_directory(_d)
    except OSError:
        pass
    os.environ['PATH'] = _d + os.pathsep + os.environ.get('PATH', '')

import numpy as np  # noqa: E402


def _salida(d):
    sys.stdout.write(json.dumps(d, ensure_ascii=False) + '\n')
    sys.stdout.flush()


def _leer_wav(ruta):
    with wave.open(ruta) as w:                   # PCM 16 bits mono 16 kHz (lo escribe cantar.py)
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    if sr != 16000:
        from scipy.signal import resample_poly
        x = resample_poly(x, 16000, sr).astype(np.float32)
    return x


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stdin.reconfigure(encoding='utf-8')
    except Exception:
        pass
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            cfg = json.load(f)
    except Exception:
        cfg = {}
    nombre = cfg.get('canto_guia_modelo') or cfg.get('modelo_voz') or 'large-v3-turbo'
    t0 = time.time()
    from faster_whisper import WhisperModel
    modelo, equipo = None, 'cuda'
    try:
        modelo = WhisperModel(nombre, device='cuda', compute_type=cfg.get('calculo_voz', 'int8_float16'),
                              download_root=os.path.join(BASE, 'modelos'))
    except Exception as e:
        if not cfg.get('canto_guia_cpu', False):
            _salida({'listo': False, 'error': 'sin tarjeta de video: %s' % str(e)[:150]})
            return
        equipo = 'cpu'
        modelo = WhisperModel(cfg.get('modelo_voz_cpu', 'base'), device='cpu', compute_type='int8',
                              download_root=os.path.join(BASE, 'modelos'))
    _salida({'listo': True, 'modelo': nombre, 'equipo': equipo, 's': round(time.time() - t0, 2)})
    for linea in sys.stdin:
        linea = linea.strip()
        if not linea:
            continue
        try:
            p = json.loads(linea)
        except Exception:
            continue
        if p.get('fin'):
            break
        t = time.time()
        try:
            x = _leer_wav(p['wav'])
            # 28-11 (puerta_letra.py, "canto_letra_apoyo"): con "palabras" devuelve el tiempo de cada palabra y usa
            # "pista" (el texto de esa línea) como ayuda; sin ellos, igual que antes
            con_palabras = bool(p.get('palabras'))
            extra = {'word_timestamps': True, 'initial_prompt': p.get('pista') or None} if con_palabras else {}
            segs, info = modelo.transcribe(x, language=p.get('idioma') or None, beam_size=5,
                                           condition_on_previous_text=False, vad_filter=False, temperature=0.0,
                                           **extra)
            segs = list(segs)
            texto = ' '.join(s.text.strip() for s in segs)
            sal = {'ok': True, 'texto': texto, 'idioma': info.language,
                   'prob': round(float(info.language_probability or 0), 3)}
            if con_palabras:
                sal['palabras'] = [[w.word, round(float(w.start), 2), round(float(w.end), 2)]
                                   for s in segs for w in (s.words or [])]
            sal['s'] = round(time.time() - t, 2)
            _salida(sal)
        except Exception as e:
            _salida({'ok': False, 'error': str(e)[:200]})


if __name__ == '__main__':
    main()
