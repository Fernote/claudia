# Genera muestras sintéticas para entrenar el detector openWakeWord de "Claude" (y "Claude").
# Igual que el método oficial de openWakeWord (muchas voces sintéticas + variaciones), pero con edge-tts
# (voces en español de varios países, más algunas en inglés/japonés/portugués) porque el usuario dice "Claude" en español.
# Uso: venv\Scripts\python.exe generar_tts.py <palabra: claude|claude|negativas>
import os, sys, asyncio, random, io, json
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
import edge_tts

AQUI = os.path.dirname(os.path.abspath(__file__))
DATOS = os.path.join(AQUI, 'datos')
random.seed(11)

TEXTOS = {
    'claude': {'es': ['Claude', 'Claude.', '¡Claude!', '¿Claude?', 'Claude,', 'Míku', 'Mikú', 'Micu', 'Mícu', 'Miiku'],
             'en': ['Claude', 'Claude!', 'Mee-koo'], 'ja': ['ミク', 'ミク!', 'みく'], 'pt': ['Claude', 'Míku'],
             'it': ['Claude', 'Micu']},
    'claude': {'es': ['Claude', 'Claude.', '¡Claude!', '¿Claude?', 'Claude,', 'Dracónia', 'Dragonia'],
                 'en': ['Claude', 'Claude!'], 'ja': ['ドラコニア'], 'pt': ['Dracônia'], 'it': ['Claude']},
}
# palabras parecidas (negativas difíciles) y frases comunes del día a día (negativas generales)
PARECIDAS = ['mico', 'mira', 'mito', 'pico', 'Mickey', 'micro', 'mi cuenta', 'mi casa', 'mi culpa', 'aquí',
             'quizás', 'mica', 'migo', 'Nico', 'pequeño', 'mi cuarto', 'mi código', 'Kiku', 'tiku', 'mucho',
             'Miguel', 'mikado', 'mimo', 'milk', 'Mitsu', 'mi cumpleaños', 'música', 'Mimi', 'mejor', 'Miriam',
             'Dracula', 'Draco', 'drástico', 'corona', 'Macedonia', 'Patagonia', 'dragón', 'Babilonia', 'colonia',
             'Claudia', 'Claudio', 'cuando', 'audio', 'Claude', 'Claude', 'Claude']
FRASES = [
    'pon música por favor', 'qué hora es', 'abre YouTube en la otra pantalla', 'cómo va a estar el clima mañana',
    'oye, ¿viste el partido de anoche?', 'tengo que terminar el informe hoy', 'apaga la luz de la pieza',
    'cuánto está el dólar', 'mañana tengo reunión a las diez', 'no sé, la verdad no me acuerdo',
    'pásame el agua', 'ya, vamos a comer', 'estoy jugando con los cabros', 'qué lata, se cayó internet',
    'la micro venía llena', 'mi mamá me llamó recién', 'busca un video de recetas', 'sube el volumen',
    'baja un poco la música', 'pon la siguiente canción', 'quiero ver una película', 'ese juego está bueno',
    'en el trabajo me pidieron otra entrega', 'revisa mi calendario', 'cuál es la capital de Japón',
    'la mica del celular se trizó', 'mira lo que encontré', 'mi computador está lento', 'aquí estoy',
    'quizás mañana', 'nos vemos a la noche', 'cómo se dice gato en japonés', 'abre el correo', 'cierra eso',
    'oye, ¿tienes hambre?', 'el perro está ladrando', 'hoy hace mucho calor', 'pon algo de rock',
    'me voy a acostar', 'despiértame a las siete', 'qué día es hoy', 'llámame más tarde', 'estoy cansado',
    'ese mico del zoológico era chistoso', 'mi código no compila', 'qué bonito día', 'tráeme un café',
    'la reunión se cambió para el jueves', 'el jefe mandó un correo', 'gané la partida', 'perdimos otra vez',
    'Claude, cómo estás', 'Claude, qué opinas', 'hola, ¿cómo estás?', 'muchas gracias', 'de nada',
    'qué es eso', 'no entiendo nada', 'repite por favor', 'para, para', 'detente', 'espera un poco',
    'cuánto falta', 'ya llegué', 'voy saliendo', 'pon un temporizador de cinco minutos', 'recuérdame comprar pan',
    'qué noticias hay hoy', 'cuéntame un chiste', 'canta una canción', 'baila un rato', 'ponte el disfraz de bruja',
    'cómo se llama esa canción', 'cuánto cuesta un aire acondicionado', 'mi cuenta del banco', 'mira esto',
    'micro', 'nico, ven', 'mi cumpleaños es en marzo', 'te quiero mucho', 'qué rico', 'chuta, se me olvidó',
    'cachai lo que te digo', 'al tiro', 'po, obvio', 'la once está lista', 'ya po, apúrate', 'qué fome',
    'bacán', 'está la escoba', 'me tinca que sí', 'harto trabajo', 'la pega', 'el carrete del sábado',
]
FRASES_EN = ['hello how are you', 'turn on the lights', 'what time is it', 'play some music', 'nice to meet you',
             'let me check the weather', 'good morning everyone', 'that was a great game', 'subscribe to the channel',
             'hey Claudia', 'Mickey Mouse', 'I need a cookie', 'milk and cookies', 'come here']
FRASES_JA = ['こんにちは', 'ありがとうございます', 'アインズ様', 'おはようございます', 'すごいですね', 'なるほど',
             'みんな、こんにちは', 'ミルク', 'ミコ', 'いくよ']


async def voces():
    vs = await edge_tts.list_voices()
    sal = {}
    for v in vs:
        l = v['Locale'].split('-')[0]
        if l in ('es', 'en', 'ja', 'pt', 'it'):
            sal.setdefault(l, []).append(v['ShortName'])
    return sal


async def sintetizar(texto, voz, rate, pitch, ruta, sem):
    if os.path.exists(ruta):
        return
    async with sem:
        for intento in range(3):
            try:
                c = edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch)
                buf = b''
                async for ch in c.stream():
                    if ch['type'] == 'audio':
                        buf += ch['data']
                if not buf:
                    return
                a, sr = sf.read(io.BytesIO(buf), dtype='float32')
                if a.ndim > 1:
                    a = a.mean(axis=1)
                if sr == 24000:
                    a = resample_poly(a, 2, 3)
                elif sr != 16000:
                    a = resample_poly(a, 16000, sr)
                sf.write(ruta, a.astype(np.float32), 16000, subtype='PCM_16')
                return
            except Exception as e:
                await asyncio.sleep(1.5 * (intento + 1))


def prosodia():
    return '%+d%%' % random.choice([-25, -15, -5, 0, 0, 10, 20]), '%+dHz' % random.choice([-12, -6, 0, 0, 5, 10, 18])


ORDENES = ['pon música', 'qué hora es', 'abre YouTube', 'sube el volumen', 'para', 'cómo estás', 'ponte el disfraz',
           'tengo calor', 'apaga la luz', 'cuéntame algo', 'pon la siguiente', 'cierra eso', 'abre el aire',
           'cambia la salida de audio', 'puedes buscar', 'ven', 'mira esto', 'baja el volumen']


async def corrido_uno(nombre, voz, texto, rate, pitch, ruta, sem):
    """'Claude, pon música' cortado entre 50 y 350 ms después del fin de 'Claude' (como cuando lo dices de corrido)."""
    if os.path.exists(ruta):
        return
    async with sem:
        for intento in range(3):
            try:
                c = edge_tts.Communicate(texto, voz, rate=rate, pitch=pitch, boundary='WordBoundary')
                buf, fin = b'', None
                async for ch in c.stream():
                    if ch['type'] == 'audio':
                        buf += ch['data']
                    elif ch['type'] == 'WordBoundary' and fin is None:
                        fin = (ch['offset'] + ch['duration']) / 1e7
                if not buf or fin is None:
                    return
                a, sr = sf.read(io.BytesIO(buf), dtype='float32')
                if a.ndim > 1:
                    a = a.mean(axis=1)
                a = resample_poly(a, 2, 3) if sr == 24000 else resample_poly(a, 16000, sr)
                corte = int((fin + random.uniform(0.05, 0.35)) * 16000)
                sf.write(ruta, a[:corte].astype(np.float32), 16000, subtype='PCM_16')
                return
            except Exception:
                await asyncio.sleep(1.5 * (intento + 1))


async def main(que):
    if que.endswith('_corrido'):
        nombre = que.split('_')[0]
        vs = await voces()
        carpeta = os.path.join(DATOS, 'pos_' + nombre)
        sem = asyncio.Semaphore(4)
        tareas = []
        cab = {'claude': ['Claude', 'Claude', 'Oye Claude', 'Claude'], 'claude': ['Claude', 'Oye Claude']}[nombre]
        for voz in vs.get('es', []):
            for k in range(8):
                t = '%s, %s.' % (random.choice(cab), random.choice(ORDENES))
                r, p = prosodia()
                tareas.append(corrido_uno(nombre, voz, t, r, p,
                                          os.path.join(carpeta, '%s_corrido_%d.wav' % (voz, k)), sem))
        for i in range(0, len(tareas), 40):
            await asyncio.gather(*tareas[i:i + 40])
            print('listas', i + 40, flush=True)
        return
    vs = await voces()
    print({k: len(v) for k, v in vs.items()}, flush=True)
    sem = asyncio.Semaphore(4)
    tareas = []
    if que in TEXTOS:
        carpeta = os.path.join(DATOS, 'pos_' + que)
        os.makedirs(carpeta, exist_ok=True)
        for lang, textos in TEXTOS[que].items():
            lista = vs.get(lang, [])
            if lang == 'en':
                lista = [v for v in lista if v.startswith(('en-US', 'en-GB', 'en-AU'))]
            rep = 4 if lang == 'es' else 2
            for voz in lista:
                for t in random.sample(textos, min(len(textos), rep + (2 if lang == 'es' else 0))):
                    r, p = prosodia()
                    ruta = os.path.join(carpeta, '%s_%s_%d.wav' % (voz, abs(hash(t + r + p)) % 10 ** 6, len(tareas)))
                    tareas.append(sintetizar(t, voz, r, p, ruta, sem))
    else:
        carpeta = os.path.join(DATOS, 'neg_tts')
        os.makedirs(carpeta, exist_ok=True)
        for voz in vs.get('es', []):
            for t in random.sample(FRASES, 14) + random.sample(PARECIDAS, 8):
                r, p = prosodia()
                tareas.append(sintetizar(t, voz, r, p, os.path.join(carpeta, '%s_%d.wav' % (voz, len(tareas))), sem))
        for lang, fr in (('en', FRASES_EN), ('ja', FRASES_JA)):
            for voz in vs.get(lang, [])[:12]:
                for t in random.sample(fr, 5):
                    r, p = prosodia()
                    tareas.append(sintetizar(t, voz, r, p, os.path.join(carpeta, '%s_%d.wav' % (voz, len(tareas))), sem))
    print('tareas', len(tareas), flush=True)
    hechas = 0
    for i in range(0, len(tareas), 40):
        await asyncio.gather(*tareas[i:i + 40])
        hechas += len(tareas[i:i + 40])
        print('listas', hechas, flush=True)


if __name__ == '__main__':
    asyncio.run(main(sys.argv[1]))
