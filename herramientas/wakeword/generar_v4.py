# 13-11 (v4): más muestras sintéticas para el detector de "Claude" y negativas difíciles.
# - pos_miku_v4: edge-tts (español/japonés, prosodia más variada) con "Claude" suelto, "oye Claude", "Claude, pon música"
# (cortado 50-350 ms tras "Claude"), y VOICEVOX (muchos estilos, velocidad/tono/entonación) "ミク", "ねえミク", "ミク、..."
# - neg_v4: Nico, Niko, mico, migo, Miko, "mi cuh"... en edge-tts y VOICEVOX (ミコ, ニコ, ミキ...)
# - neg_musica: trozos de 4 s de música (instrumentales que ya hay en el PC)
# El ruido de fondo, eco/reverberación, filtro de micrófono y velocidad los agrega entrenar.py al armar los lienzos.
# Uso: herramientas\wakeword\venv\Scripts\python.exe generar_v4.py [edge|voicevox|musica] [puerto_voicevox]
import os, sys, asyncio, random, io, json, glob, urllib.request, urllib.parse
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
import edge_tts

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(os.path.dirname(AQUI))
DATOS = os.path.join(AQUI, 'datos')
POS = os.path.join(DATOS, 'pos_miku_v4')
NEG = os.path.join(DATOS, 'neg_v4')
MUS = os.path.join(DATOS, 'neg_musica')
for c in (POS, NEG, MUS):
    os.makedirs(c, exist_ok=True)
random.seed(1311)

ORDENES = ['pon música', 'qué hora es', 'abre YouTube', 'sube el volumen', 'para', 'cómo estás', 'apaga eso',
           'cuéntame algo', 'pon la siguiente', 'cierra eso', 'ven', 'mira esto', 'baja el volumen', 'ayúdame',
           'qué tiempo hace', 'pon algo de Ado', 'busca un video', 'modo escritorio', 'te tengo una pregunta']
CABEZAS = ['Claude', 'Claude', 'Oye Claude', 'Oye, Claude', 'Hola Claude', 'Ya, Claude', 'Claude', 'Hey Claude']
DIFICILES = ['Nico', 'Niko', 'mico', 'migo', 'Miko', 'mi cuh', 'mi cu', 'Mika', 'Miki', 'Mike', 'Mickey', 'Nicolás',
             'mi cuenta', 'mi culpa', 'Kiku', 'pico', 'biku', 'mimo', 'Mimi', 'mi cuadro', 'nicotina', 'mi cumple',
             'oye Nico', 'Nico, ven', 'el mico', 'conmigo', 'contigo', 'amigo', 'Miko, pon música', 'mi cuh, ya']
ORD_JA = ['音楽かけて', '今何時', 'ちょっと来て', '元気？', '聞いて', 'ねえ聞いて']
DIF_JA = ['ミコ', 'ニコ', 'ミキ', 'ミカ', 'ミルク', 'ニク', 'ピク', 'みかん', 'ミカン', 'みこちゃん', 'ニコニコ', '見て', 'ミント', 'いく']


def a16(buf):
    a, sr = sf.read(io.BytesIO(buf), dtype='float32')
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr == 24000:
        a = resample_poly(a, 2, 3)
    elif sr != 16000:
        a = resample_poly(a, 16000, sr)
    return a.astype(np.float32)


def prosodia():
    return ('%+d%%' % random.choice([-30, -20, -10, 0, 0, 10, 20, 35]),
            '%+dHz' % random.choice([-20, -12, -5, 0, 0, 6, 12, 20, 30]))


async def edge_uno(texto, voz, ruta, sem, cortar=False):
    if os.path.exists(ruta):
        return
    r, p = prosodia()
    async with sem:
        for intento in range(3):
            try:
                c = edge_tts.Communicate(texto, voz, rate=r, pitch=p, boundary='WordBoundary')
                buf, fin = b'', None
                async for ch in c.stream():
                    if ch['type'] == 'audio':
                        buf += ch['data']
                    elif ch['type'] == 'WordBoundary' and fin is None and ch.get('text', '').lower().strip('¡¿,.!? ').startswith(('mik', 'ミク')):
                        fin = (ch['offset'] + ch['duration']) / 1e7
                if not buf:
                    return
                a = a16(buf)
                if cortar:
                    if fin is None:
                        return
                    a = a[:int((fin + random.uniform(0.05, 0.35)) * 16000)]
                sf.write(ruta, a, 16000, subtype='PCM_16')
                return
            except Exception:
                await asyncio.sleep(1.5 * (intento + 1))


async def edge():
    vs = await edge_tts.list_voices()
    es = [v['ShortName'] for v in vs if v['Locale'].startswith('es-')]
    ja = [v['ShortName'] for v in vs if v['Locale'].startswith('ja-')]
    print('voces es', len(es), 'ja', len(ja), flush=True)
    sem = asyncio.Semaphore(6)
    t = []
    for voz in es:
        for k in range(5):  # "Claude, orden" cortado tras "Claude"
            t.append(edge_uno('%s, %s.' % (random.choice(CABEZAS), random.choice(ORDENES)), voz,
                              os.path.join(POS, '%s_v4c_%d.wav' % (voz, k)), sem, cortar=True))
        for k, txt in enumerate(random.sample(['Claude', '¡Claude!', '¿Claude?', 'Oye Claude', 'Hola Claude', 'Claude...', 'Miiku'], 4)):
            t.append(edge_uno(txt, voz, os.path.join(POS, '%s_v4s_%d.wav' % (voz, k)), sem))
        for k, txt in enumerate(random.sample(DIFICILES, 10)):
            t.append(edge_uno(txt, voz, os.path.join(NEG, '%s_v4n_%d.wav' % (voz, k)), sem))
    for voz in ja:
        for k in range(6):
            t.append(edge_uno('ミク、%s' % random.choice(ORD_JA), voz, os.path.join(POS, '%s_v4c_%d.wav' % (voz, k)), sem, cortar=True))
        for k, txt in enumerate(['ミク', 'ねえ、ミク', 'ミク！', 'ミク？']):
            t.append(edge_uno(txt, voz, os.path.join(POS, '%s_v4s_%d.wav' % (voz, k)), sem))
        for k, txt in enumerate(random.sample(DIF_JA, 8)):
            t.append(edge_uno(txt, voz, os.path.join(NEG, '%s_v4n_%d.wav' % (voz, k)), sem))
    print('tareas edge', len(t), flush=True)
    for i in range(0, len(t), 60):
        await asyncio.gather(*t[i:i + 60])
        print('edge listas', min(i + 60, len(t)), flush=True)


def vv_post(puerto, ruta, params, cuerpo=None):
    url = 'http://127.0.0.1:%d%s?%s' % (puerto, ruta, urllib.parse.urlencode(params))
    data = json.dumps(cuerpo).encode('utf-8') if cuerpo is not None else b''
    req = urllib.request.Request(url, data=data, method='POST', headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def fin_miku(q):
    """Segundos hasta el fin de la mora ク que sigue a ミ (según la consulta de VOICEVOX)."""
    t = q.get('prePhonemeLength', 0.1)
    prev = ''
    for ap in q['accent_phrases']:
        for m in ap['moras']:
            t += (m.get('consonant_length') or 0) + (m.get('vowel_length') or 0)
            if m['text'] == 'ク' and prev == 'ミ':
                return t / q['speedScale']
            prev = m['text']
        if ap.get('pause_mora'):
            t += ap['pause_mora'].get('vowel_length') or 0
    return None


def voicevox(puerto):
    sp = json.loads(urllib.request.urlopen('http://127.0.0.1:%d/speakers' % puerto, timeout=30).read())
    estilos = [(s['name'], st['id']) for s in sp for st in s['styles'] if 'talk' in st.get('type', 'talk')]
    random.shuffle(estilos)
    estilos = estilos[:40]
    print('estilos VOICEVOX', len(estilos), flush=True)
    hechos = 0
    for nombre, sid in estilos:
        voz = 'vv%d' % sid  # sin "_": entrenar.py separa la voz por el primer "_"
        trabajos = [('ミク', POS, 's0', False), ('ミク！', POS, 's1', False), ('ねえ、ミク', POS, 's2', False),
                    ('ミク？', POS, 's3', False)]
        trabajos += [('ミク、' + random.choice(ORD_JA), POS, 'c%d' % k, True) for k in range(3)]
        trabajos += [(w, NEG, 'n%d' % k, False) for k, w in enumerate(random.sample(DIF_JA, 6))]
        for texto, carpeta, et, cortar in trabajos:
            ruta = os.path.join(carpeta, '%s_v4%s.wav' % (voz, et))
            if os.path.exists(ruta):
                continue
            try:
                q = json.loads(vv_post(puerto, '/audio_query', {'text': texto, 'speaker': sid}))
                q['speedScale'] = random.choice([0.8, 0.9, 1.0, 1.1, 1.25, 1.4])
                q['pitchScale'] = random.choice([-0.08, -0.04, 0.0, 0.0, 0.04, 0.08])
                q['intonationScale'] = random.choice([0.7, 1.0, 1.0, 1.3, 1.6])
                q['volumeScale'] = 1.0
                a = a16(vv_post(puerto, '/synthesis', {'speaker': sid}, q))
                if cortar:
                    f = fin_miku(q)
                    if f is None:
                        continue
                    a = a[:int((f + random.uniform(0.05, 0.35)) * 16000)]
                sf.write(ruta, a, 16000, subtype='PCM_16')
                hechos += 1
            except Exception as e:
                print('falló', sid, texto, e, flush=True)
        print('voicevox', voz, nombre, 'total', hechos, flush=True)


def musica():
    fuentes = [r for r in glob.glob(os.path.join(BASE, 'rvc', 'entrenar', 'dudosos_kim', '*', 'musica.wav'))]
    fuentes += sys.argv[2:]
    n = 0
    for r in fuentes:
        try:
            a, sr = sf.read(r, dtype='float32')
        except Exception:
            continue
        if a.ndim > 1:
            a = a.mean(axis=1)
        if sr != 16000:
            a = resample_poly(a, 16000, sr).astype(np.float32)
        for i in range(0, len(a) - 64000, 64000):
            sf.write(os.path.join(MUS, 'musica-%d_%d.wav' % (n, i // 64000)), a[i:i + 64000], 16000, subtype='PCM_16')
        n += 1
    # casi no hay música guardada en el PC: se suman 200 trozos de "música sintética" (acordes con armónicos,
    # melodía, bombo/caja/platillo). La música real ya viene en las negativas oficiales (ACAV100M).
    rng = np.random.default_rng(7)
    t = np.arange(64000) / 16000
    for k in range(200):
        x = np.zeros(64000, np.float32)
        bpm = rng.uniform(70, 170)
        golpe = int(16000 * 60 / bpm)
        raiz = 110 * 2 ** (rng.integers(0, 24) / 12)
        for j, ini in enumerate(range(0, 64000, golpe * 2)):
            acorde = raiz * 2 ** (np.array([0, rng.choice([3, 4]), 7, rng.choice([10, 11, 12])]) / 12)
            seg = slice(ini, min(64000, ini + golpe * 2))
            for f in acorde:
                for h in range(1, 5):
                    x[seg] += (0.12 / h) * np.sin(2 * np.pi * f * h * t[seg] + rng.uniform(0, 6))
            nota = raiz * 4 * 2 ** (rng.choice([0, 2, 4, 5, 7, 9, 11, 12]) / 12)
            x[seg] += 0.15 * np.sign(np.sin(2 * np.pi * nota * t[seg])) * rng.uniform(0.2, 1)
        for ini in range(0, 64000 - 4000, golpe):
            env = np.exp(-np.arange(4000) / rng.uniform(300, 900))
            x[ini:ini + 4000] += (0.6 * np.sin(2 * np.pi * 55 * np.arange(4000) / 16000) + 0.3 * rng.standard_normal(4000)) * env
        x = x / (np.abs(x).max() + 1e-6) * 0.7
        sf.write(os.path.join(MUS, 'musicasint-%d_0.wav' % k), x.astype(np.float32), 16000, subtype='PCM_16')
    print('música: fuentes', n, 'trozos', len(os.listdir(MUS)), flush=True)


if __name__ == '__main__':
    que = sys.argv[1] if len(sys.argv) > 1 else 'edge'
    if que == 'edge':
        asyncio.run(edge())
    elif que == 'voicevox':
        voicevox(int(sys.argv[2]) if len(sys.argv) > 2 else 50321)
    else:
        musica()
