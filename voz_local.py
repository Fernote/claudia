"""Voz local Piper (sin internet) para usarla como voz base de "Claude real" en vez de edge-tts.

 sintetizar(texto, ruta_wav) -> segundos que tardó

Voces en modelos\\voces_piper\\ (ver LICENCIAS_MODELOS.txt): es_MX-claude-high (predeterminada, la más rápida),
es_AR-daniela-high, es_MX-ald-medium. Programa: piper-tts 1.8 (GPL-3.0, uso personal), en el procesador (no usa la
tarjeta de video). Medido el 24-10: la voz se carga una vez al abrir Claudia (claude ~3,7 s y ~300-420 MB de RAM;
daniela ~6 s y ~360 MB) y luego cada frase tarda 0,1-0,3 s (claude) o 0,2-0,5 s (daniela), frente a 1,3-1,8 s
de edge-tts. Configuración en config.json (la usa claudia.py):
 "motor_voz_claude_real": "edge" (predeterminado, como siempre) o "piper"
 "piper_voz": "es_MX-claude-high" "piper_velocidad": 1.0 (más alto = más lento, p. ej. 1.1)
"""
import os
import threading
import time
import wave

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'modelos', 'voces_piper')
_VOCES = {}
_LOCK = threading.Lock()


def voces_disponibles():
    try:
        return sorted(f[:-5] for f in os.listdir(CARPETA) if f.endswith('.onnx'))
    except OSError:
        return []


def _voz(nombre):
    with _LOCK:
        v = _VOCES.get(nombre)
        if v is None:
            from piper import PiperVoice
            ruta = os.path.join(CARPETA, nombre + '.onnx')
            if not os.path.exists(ruta):
                raise FileNotFoundError('no está la voz Piper %s' % ruta)
            v = PiperVoice.load(ruta, use_cuda=False, download_dir=os.path.join(BASE, 'tmp'))
            _VOCES[nombre] = v
        return v


def sintetizar(texto, ruta_wav, nombre='es_MX-claude-high', velocidad=1.0):
    """Escribe la frase en ruta_wav (WAV mono). Devuelve los segundos que tardó."""
    from piper import SynthesisConfig
    t = time.time()
    voz = _voz(nombre)
    with wave.open(ruta_wav, 'wb') as wf:
        voz.synthesize_wav(texto, wf, syn_config=SynthesisConfig(length_scale=float(velocidad)))
    return time.time() - t


def precargar(nombre='es_MX-claude-high'):
    """Carga la voz y dice una frase de prueba (la primera frase de Piper tarda ~2 s más: así no la espera nadie)."""
    try:
        ruta = os.path.join(BASE, 'tmp', 'piper_calentar.wav')
        sintetizar('Hola.', ruta, nombre)
        os.remove(ruta)
        return True
    except Exception:
        return False
