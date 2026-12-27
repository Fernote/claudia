# -*- coding: utf-8 -*-
"""Prueba de la voz de punta a punta, SIN microfono ni parlantes:
  1) sintetiza una frase a un archivo (VOICEVOX si responde en localhost; si no, edge-tts),
  2) transcribe ese archivo con faster-whisper (modelo local de la carpeta modelos\\),
  3) pasa la transcripcion por el detector de la palabra "claudia" de claudia.py (NOMBRES).

No suena nada: edge-tts solo escribe un .mp3 y faster-whisper solo lee el archivo. Si no hay red
(edge-tts) o no hay modelo local, la prueba se SALTA con un mensaje claro (no falla).

    venv\\Scripts\\python.exe -m unittest tests.test_voz -v
"""
import asyncio
import glob
import os
import sys
import tempfile
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

TEXTO = 'Claudia, ¿qué hora es?'


def _sintetizar_a_mp3(ruta):
    """VOICEVOX si esta; si no, edge-tts. Devuelve (motor, ok)."""
    try:                                            # VOICEVOX (motor local opcional)
        import json
        import urllib.request
        with urllib.request.urlopen('http://127.0.0.1:50021/version', timeout=2) as r:
            r.read()
        # (síntesis VOICEVOX completa se omite aquí; en la app la hace voicevox_voz.py)
        return ('voicevox', False)
    except Exception:
        pass
    try:
        import edge_tts

        async def _go():
            await edge_tts.Communicate(TEXTO, 'es-MX-DaliaNeural').save(ruta)
        asyncio.run(_go())
        return ('edge-tts', os.path.isfile(ruta) and os.path.getsize(ruta) > 1000)
    except Exception as e:
        return ('edge-tts', False)


def _ruta_modelo(nombre):
    for c in glob.glob(os.path.join(BASE, 'modelos', 'models--*--faster-whisper-%s' % nombre, 'snapshots', '*')):
        if os.path.isfile(os.path.join(c, 'model.bin')):
            return c
    return None


class VozTest(unittest.TestCase):

    def test_detector_palabra_claudia(self):
        """El detector (regex NOMBRES de claudia) reconoce 'claudia' (y variantes) y no se dispara con otras frases."""
        import claudia
        positivas = ['claudia, ¿qué hora es?', 'Claudia pon música', 'oye claudia abre youtube',
                     'hola claudia', 'claudia prende la luz']
        for f in positivas:
            self.assertTrue(claudia.NOMBRES.match(f), 'no deberia fallar el nombre en %r' % f)
        negativas = ['hoy hace calor', 'pon música tranquila', 'la reunión es a las tres',
                     '¿cuánto es dos más dos?']
        for f in negativas:
            self.assertFalse(claudia.NOMBRES.match(f), 'no deberia activarse con %r' % f)

    def test_sintetiza_transcribe_detecta(self):
        modelo_dir = _ruta_modelo('base') or _ruta_modelo('small')
        if not modelo_dir:
            self.skipTest('no hay modelo faster-whisper en modelos\\ (se salta)')
        tmp = tempfile.mkdtemp()
        mp3 = os.path.join(tmp, 'voz.mp3')
        motor, ok = _sintetizar_a_mp3(mp3)
        if not ok:
            self.skipTest('no se pudo sintetizar a archivo (%s; ¿sin red?) (se salta)' % motor)

        import numpy as np
        import soundfile as sf
        from faster_whisper import WhisperModel

        # Decodificamos con soundfile y pasamos un array a 16 kHz: evita PyAV/av.open (la version de 'av'
        # instalada es mas nueva que la que espera faster-whisper y rompe con 'metadata_errors').
        data, sr = sf.read(mp3, dtype='float32', always_2d=False)
        if getattr(data, 'ndim', 1) > 1:
            data = data.mean(axis=1)
        if sr != 16000:
            n = int(len(data) * 16000 / sr)
            data = np.interp(np.linspace(0, len(data), n, endpoint=False),
                             np.arange(len(data)), data).astype('float32')

        modelo = WhisperModel(modelo_dir, device='cpu', compute_type='int8')
        segs, _ = modelo.transcribe(data, language='es', vad_filter=False)
        texto = ' '.join(s.text.strip() for s in segs).strip()
        self.assertTrue(texto, 'la transcripcion salio vacia')

        import claudia
        self.assertTrue(claudia.NOMBRES.match(texto),
                        'no se detecto la palabra "claudia" en la transcripcion %r' % texto)


if __name__ == '__main__':
    unittest.main(verbosity=2)
