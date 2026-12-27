# Hace los recursos chicos de la app: res\raw\pitido.wav (sonido de respaldo de la alarma)
# y res\drawable-nodpi\widget_claudia.webp (imagen del widget, sacada de assets\chibi\00_reposo.webp).
import math
import os
import struct
import wave

from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# pitido: dos tonos alternados, 1 s, 16 kHz, 16 bits mono
sr = 16000
muestras = []
for i in range(sr):
    t = i / sr
    tramo = int(t * 8)
    f = 1760 if tramo % 2 == 0 else 1320
    env = 0.0 if (t * 8) % 1 > 0.85 else 1.0
    muestras.append(int(30000 * env * math.sin(2 * math.pi * f * t)))
os.makedirs(os.path.join(BASE, 'res', 'raw'), exist_ok=True)
with wave.open(os.path.join(BASE, 'res', 'raw', 'pitido.wav'), 'wb') as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(sr)
    w.writeframes(struct.pack('<%dh' % len(muestras), *muestras))

os.makedirs(os.path.join(BASE, 'res', 'drawable-nodpi'), exist_ok=True)
im = Image.open(os.path.join(BASE, 'assets', 'chibi', 'claude', 'reposo.webp')).convert('RGBA')
im.thumbnail((256, 256))
im.save(os.path.join(BASE, 'res', 'drawable-nodpi', 'widget_claudia.webp'), 'WEBP', quality=85)
print('listo')
