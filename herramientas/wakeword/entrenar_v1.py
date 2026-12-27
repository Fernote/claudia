# Entrena un detector openWakeWord propio ("claude" o "claude") siguiendo el método oficial de openWakeWord
# (https://github.com/dscripka/openWakeWord, Apache-2.0): muestras sintéticas aumentadas (ruido, eco, velocidad,
# micrófono) -> rasgos del modelo de "speech embedding" congelado -> red chica (DNN) sobre 16 cuadros x 96.
# Negativas: rasgos oficiales ACAV100M (parcial, ~186 h) + voz propia de Claude (cache_voz), voces de anime,
# frases sintéticas y palabras parecidas, y "medio nombre" ("Mi..." cortado).
# Uso (venv propio, prioridad baja): venv\Scripts\python.exe entrenar.py claude
import os, sys, glob, json, random, time, math
import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly, fftconvolve, butter, sosfilt
import torch
from torch import nn

PALABRA = sys.argv[1] if len(sys.argv) > 1 else 'claude'
AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(os.path.dirname(AQUI))
DATOS = os.path.join(AQUI, 'datos')
RES = os.path.join(BASE, 'venv', 'Lib', 'site-packages', 'openwakeword', 'resources', 'models')
SAL = os.path.join(AQUI, 'modelos')
os.makedirs(SAL, exist_ok=True)
torch.set_num_threads(2)
random.seed(3)
np.random.seed(3)
RATE, LARGO = 16000, 32000           # lienzo de 2 s -> 16 cuadros de rasgos

from openwakeword.utils import AudioFeatures
F = AudioFeatures(melspec_model_path=os.path.join(RES, 'melspectrogram.onnx'),
                  embedding_model_path=os.path.join(RES, 'embedding_model.onnx'), inference_framework='onnx', ncpu=2)


def leer(ruta):
    try:
        sr, a = wavfile.read(ruta)
    except Exception:
        try:
            import soundfile as sf
            a, sr = sf.read(ruta, dtype='float32')
        except Exception:
            return None
    if a.dtype == np.int16:
        a = a.astype(np.float32) / 32768.0
    elif a.dtype == np.int32:
        a = a.astype(np.float32) / 2147483648.0
    a = a.astype(np.float32)
    if a.ndim > 1:
        a = a.mean(axis=1)
    if sr != RATE:
        g = math.gcd(int(sr), RATE)
        a = resample_poly(a, RATE // g, int(sr) // g).astype(np.float32)
    return a


def recortar(a, umbral_db=-38):
    """Quita silencio al inicio y final (energía por bloques de 10 ms)."""
    if a is None or len(a) < 1600:
        return a
    n = len(a) // 160
    e = 20 * np.log10(np.sqrt((a[:n * 160].reshape(n, 160) ** 2).mean(axis=1)) + 1e-9)
    tope = e.max()
    v = np.where(e > max(umbral_db, tope - 40))[0]
    if len(v) == 0:
        return a
    return a[max(0, v[0] * 160 - 320): min(len(a), (v[-1] + 1) * 160 + 480)]


def ruido(n, tipo=None):
    tipo = tipo or random.choice(['blanco', 'rosa', 'cafe'])
    if n > 65536:                         # audio largo: por trozos (una FFT de largo "raro" tarda muchísimo)
        return np.concatenate([ruido(min(65536, n - i), tipo) for i in range(0, n, 65536)])
    x = np.random.randn(n).astype(np.float32)
    if tipo != 'blanco':
        X = np.fft.rfft(x)
        f = np.arange(len(X)) + 1.0
        X = X / (np.sqrt(f) if tipo == 'rosa' else f)
        x = np.fft.irfft(X, n).astype(np.float32)
    return x / (np.abs(x).max() + 1e-9)


def eco(a):
    rt = random.uniform(0.1, 0.6)
    n = int(rt * RATE)
    t = np.arange(n) / RATE
    h = np.random.randn(n).astype(np.float32) * np.exp(-6.9 * t / rt)
    h[0] = 1.0
    h /= np.abs(h).sum() ** 0.5 + 1e-9
    w = fftconvolve(a, h)[:len(a)].astype(np.float32)
    mezcla = random.uniform(0.2, 0.8)
    return (1 - mezcla) * a + mezcla * w / (np.abs(w).max() + 1e-9) * (np.abs(a).max() + 1e-9)


def microfono(a):
    lo, hi = random.uniform(60, 300), random.uniform(3400, 7600)
    sos = butter(2, [lo, hi], btype='band', fs=RATE, output='sos')
    return sosfilt(sos, a).astype(np.float32)


def velocidad(a, f):
    n = max(800, int(len(a) / f))
    return np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)


def nivel(a, db):
    r = np.sqrt((a ** 2).mean()) + 1e-9
    return a * (10 ** (db / 20) / r)


def fondo_de(pool, n):
    """Trozo de largo n del audio de fondo (voces/música/ruido) o ruido."""
    if pool and random.random() < 0.6:
        b = random.choice(pool)
        if len(b) > n:
            i = random.randint(0, len(b) - n)
            return b[i:i + n].copy()
        return np.pad(b, (0, n - len(b)))
    return ruido(n)


def lienzo(palabra, pool, fin_rel=None, previo=None):
    """Pone `palabra` terminando cerca del final de 2 s, con fondo y aumentos (como el entrenamiento oficial)."""
    p = palabra
    if random.random() < 0.7:
        p = velocidad(p, random.uniform(0.85, 1.15))
    if len(p) > LARGO - 1600:
        p = p[-(LARGO - 1600):]
    p = nivel(p, random.uniform(-30, -14))
    x = np.zeros(LARGO, np.float32)
    fin = LARGO - int(RATE * (random.uniform(0.0, 0.3) if fin_rel is None else fin_rel))
    ini = max(0, fin - len(p))
    x[ini:fin] += p[len(p) - (fin - ini):]
    if previo is not None and ini > 4000 and random.random() < 0.4:     # "oye Claude": algo dicho justo antes
        fin_q = ini - random.randint(800, 3200)
        q = nivel(previo[-fin_q:], random.uniform(-32, -18))
        x[fin_q - len(q):fin_q] += q
    snr = random.uniform(3, 30)
    f = fondo_de(pool, LARGO)
    if np.abs(f).max() > 0:
        x = x + nivel(f, -20 - snr) * (1 if random.random() < 0.85 else 0)
    if random.random() < 0.5:
        x = eco(x)
    if random.random() < 0.7:
        x = microfono(x)
    x = x + ruido(LARGO, 'blanco') * 10 ** (random.uniform(-75, -50) / 20)
    pico = np.abs(x).max()
    if pico > 0.98:
        x = x / pico * 0.98
    return x


def a16(x):
    return np.clip(x * 32767, -32768, 32767).astype(np.int16)


def rasgos_lienzos(lista):
    """Lista de lienzos de 2 s -> (N, 16, 96)."""
    out = []
    for i in range(0, len(lista), 256):
        X = np.stack([a16(z) for z in lista[i:i + 256]])
        e = F.embed_clips(X, batch_size=64, ncpu=2)
        out.append(e[:, -16:, :])
    return np.concatenate(out).astype(np.float32)


def rasgos_largo(a):
    """Audio largo -> ventanas (N, 16, 96) de a 1 cuadro (80 ms)."""
    if len(a) < LARGO:
        return np.zeros((0, 16, 96), np.float32)
    e = F._get_embeddings(a16(a))
    if len(e) < 16:
        return np.zeros((0, 16, 96), np.float32)
    idx = np.arange(16)[None, :] + np.arange(len(e) - 15)[:, None]
    return e[idx].astype(np.float32)


def voz_de(ruta):
    b = os.path.basename(ruta)
    return b.split('_')[0] if not b.startswith('piper') else '_'.join(b.split('_')[:2])


t0 = time.time()
# ---------- positivas sintéticas (separadas por voz: 12 % de las voces solo para probar)
pos_archivos = sorted(glob.glob(os.path.join(DATOS, 'pos_' + PALABRA, '*.wav')))
voces = sorted(set(voz_de(r) for r in pos_archivos))
random.shuffle(voces)
voces_prueba = set(voces[:max(3, len(voces) // 8)])
pos_ent = [recortar(leer(r)) for r in pos_archivos if voz_de(r) not in voces_prueba]
pos_pru = [recortar(leer(r)) for r in pos_archivos if voz_de(r) in voces_prueba]
pos_ent = [p for p in pos_ent if p is not None and len(p) > 2000]
pos_pru = [p for p in pos_pru if p is not None and len(p) > 2000]
print('positivas: %d para entrenar, %d para probar (%d voces de prueba)' % (len(pos_ent), len(pos_pru), len(voces_prueba)), flush=True)

# ---------- audio negativo propio (80 % entrenar / 20 % probar, por archivo)
fuentes = {
    'frases_tts': glob.glob(os.path.join(DATOS, 'neg_tts', '*.wav')),
    'miku_cache': glob.glob(os.path.join(BASE, 'cache_voz', '*.wav')),
    'anime_ja': glob.glob(os.path.join(BASE, 'rvc', 'entrenar', 'dataset', '*', '*.wav')),
    'muestras_habla': glob.glob(os.path.join(BASE, 'informes', 'muestras_habla', '*.wav')),
}
otra = 'claude' if PALABRA == 'claude' else 'claude'
fuentes['otro_nombre'] = glob.glob(os.path.join(DATOS, 'pos_' + otra, '*.wav'))
neg_ent, neg_pru = {}, {}
for k, lista in fuentes.items():
    lista = sorted(lista)
    random.shuffle(lista)
    corte = int(len(lista) * 0.8)
    neg_ent[k] = [a for a in (leer(r) for r in lista[:corte]) if a is not None and len(a) > 1600]
    neg_pru[k] = [a for a in (leer(r) for r in lista[corte:]) if a is not None and len(a) > 1600]
    print('negativas %s: %d / %d archivos' % (k, len(neg_ent[k]), len(neg_pru[k])), flush=True)
pool_ent = [a for k in neg_ent for a in neg_ent[k]]
pool_pru = [a for k in neg_pru for a in neg_pru[k]]

AUM = 9
lp = [lienzo(p, pool_ent, previo=random.choice(pool_ent)) for p in pos_ent for _ in range(AUM)]
Xp = rasgos_lienzos(lp)
del lp
lpt = [lienzo(p, pool_pru) for p in pos_pru for _ in range(4)]
Xpt = rasgos_lienzos(lpt)
del lpt
print('rasgos positivos', Xp.shape, Xpt.shape, '%.0f s' % (time.time() - t0), flush=True)


# negativas difíciles: medio nombre ("Mi..."), el nombre terminando muy antes (ya pasó) y el nombre empezando
def medio(p):
    c = int(len(p) * random.uniform(0.3, 0.6))
    return p[:c]


ln = [lienzo(medio(p), pool_ent) for p in pos_ent for _ in range(2)]
ln += [lienzo(p, pool_ent, fin_rel=random.uniform(0.9, 1.4)) for p in random.sample(pos_ent, min(len(pos_ent), 300))]
Xd = rasgos_lienzos(ln)
del ln
lnt = [lienzo(medio(p), pool_pru) for p in pos_pru for _ in range(2)]
Xdt = rasgos_lienzos(lnt)
del lnt


def corrido(lista, ruido_db=(-60, -35)):
    """Une los audios con pausas, agrega ruido y saca todas las ventanas."""
    random.shuffle(lista)
    trozos = []
    for a in lista:
        trozos.append(nivel(a, random.uniform(-32, -16)))
        trozos.append(np.zeros(int(RATE * random.uniform(0.1, 0.8)), np.float32))
    x = np.concatenate(trozos) if trozos else np.zeros(0, np.float32)
    x = x + ruido(len(x)) * 10 ** (random.uniform(*ruido_db) / 20)
    out = []
    paso = RATE * 120
    for i in range(0, len(x), paso):
        out.append(rasgos_largo(x[i:i + paso + LARGO]))
    return np.concatenate(out) if out else np.zeros((0, 16, 96), np.float32)


print('negativas difíciles', Xd.shape, '%.0f s' % (time.time() - t0), flush=True)
Xn_propio = corrido(list(pool_ent))
Xn_propio2 = corrido([microfono(eco(a)) for a in pool_ent])
Xn_propio = np.concatenate([Xn_propio, Xn_propio2])
del Xn_propio2
Xnt = {k: corrido(list(v)) for k, v in neg_pru.items()}
print('rasgos negativos propios', Xn_propio.shape, {k: v.shape[0] for k, v in Xnt.items()},
      '%.0f s' % (time.time() - t0), flush=True)

# ---------- negativas oficiales de openWakeWord
acav = np.memmap(os.path.join(DATOS, 'acav_parcial.bin'), dtype=np.float16, mode='r', offset=128,
                 shape=((os.path.getsize(os.path.join(DATOS, 'acav_parcial.bin')) - 128) // 3072, 16, 96))
N_ACAV = acav.shape[0]
ACAV_PRUEBA = 60000                   # las últimas ~21 h quedan solo para probar
val = np.load(os.path.join(DATOS, 'validation_set_features.npy'), mmap_mode='r')
print('ACAV parcial: %d ventanas (%.0f h); validación: %.1f h' % (N_ACAV, N_ACAV * 1.28 / 3600, len(val) * 0.08 / 3600), flush=True)


# ---------- modelo (igual al "dnn" de openWakeWord)
class Red(nn.Module):
    def __init__(self, dim=64):
        super().__init__()
        self.f = nn.Sequential(nn.Flatten(), nn.Linear(16 * 96, dim), nn.LayerNorm(dim), nn.ReLU(),
                               nn.Linear(dim, dim), nn.LayerNorm(dim), nn.ReLU(), nn.Linear(dim, 1), nn.Sigmoid())

    def forward(self, x):
        return self.f(x)


red = Red()
opt = torch.optim.AdamW(red.parameters(), lr=1e-3, weight_decay=1e-3)
Xp_t = torch.from_numpy(Xp)
Xd_t = torch.from_numpy(Xd)
Xn_t = torch.from_numpy(Xn_propio)
PASOS = int(os.environ.get('WW_PASOS', '12000'))
bce = nn.BCELoss(reduction='none')
for paso in range(PASOS):
    ip = torch.randint(0, len(Xp_t), (96,))
    idn = torch.randint(0, len(Xd_t), (48,))
    inp = torch.randint(0, len(Xn_t), (160,))
    ia = np.sort(np.random.randint(0, N_ACAV - ACAV_PRUEBA, 256))
    xa = torch.from_numpy(np.asarray(acav[ia], dtype=np.float32))
    x = torch.cat([Xp_t[ip], Xd_t[idn], Xn_t[inp], xa])
    y = torch.cat([torch.ones(96), torch.zeros(48 + 160 + 256)])
    # como el oficial: el peso de las negativas sube durante el entrenamiento (menos falsas alarmas)
    wn = 1 + 14 * min(1.0, paso / (PASOS * 0.6))
    w = torch.cat([torch.ones(96), torch.full((48 + 160 + 256,), wn)])
    if paso > PASOS * 0.75:
        for g in opt.param_groups:
            g['lr'] = 2e-4
    pred = red(x).squeeze(1)
    loss = (bce(pred, y) * w).mean()
    opt.zero_grad()
    loss.backward()
    opt.step()
    if paso % 1000 == 0:
        print('paso %d perdida %.4f (%.0f s)' % (paso, loss.item(), time.time() - t0), flush=True)
red.eval()


def puntajes(X, lote=4096):
    out = []
    with torch.no_grad():
        for i in range(0, len(X), lote):
            out.append(red(torch.from_numpy(np.asarray(X[i:i + lote], dtype=np.float32))).squeeze(1).numpy())
    return np.concatenate(out) if out else np.zeros(0)


def falsas_por_hora(s, umbral, seg_por_ventana=0.08):
    """Cuenta activaciones (con 1 s de 'enfriamiento', como en Claudia tras despertar)."""
    n, ult = 0, -999
    for i in np.where(s >= umbral)[0]:
        if i - ult > 12:
            n += 1
        ult = i
    return n, n / (len(s) * seg_por_ventana / 3600)


s_pos = puntajes(Xpt)
s_medio = puntajes(Xdt)
s_val = puntajes(np.lib.stride_tricks.sliding_window_view(val, (16, 96))[:, 0])
s_acav = puntajes(acav[N_ACAV - ACAV_PRUEBA:])
s_propios = {k: puntajes(v) for k, v in Xnt.items()}
informe = {'palabra': PALABRA, 'positivas_prueba': len(s_pos), 'umbrales': {}}
for u in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
    fa_val = falsas_por_hora(s_val, u)
    fa_acav = (int((s_acav >= u).sum()), (s_acav >= u).sum() / (ACAV_PRUEBA * 1.28 / 3600))
    informe['umbrales'][u] = {
        'aciertos_sinteticos': round(float((s_pos >= u).mean()), 3),
        'medio_nombre_falsas': round(float((s_medio >= u).mean()), 3),
        'validacion_oficial_falsas': fa_val[0], 'validacion_por_hora': round(fa_val[1], 2),
        'acav_ventanas_falsas': fa_acav[0], 'acav_por_hora_aprox': round(float(fa_acav[1]), 2),
        'propios': {k: falsas_por_hora(v, u)[0] for k, v in s_propios.items()},
    }
    print(u, informe['umbrales'][u], flush=True)
informe['horas_validacion'] = round(len(s_val) * 0.08 / 3600, 1)
informe['horas_acav_prueba'] = round(ACAV_PRUEBA * 1.28 / 3600, 1)
informe['horas_propias_prueba'] = {k: round(len(v) * 0.08 / 3600, 2) for k, v in s_propios.items()}

ruta = os.path.join(SAL, PALABRA + '.onnx')
torch.onnx.export(red, torch.zeros(1, 16, 96), ruta, input_names=['x'], output_names=['y'], opset_version=13,
                  dynamo=False)
json.dump(informe, open(os.path.join(SAL, PALABRA + '_informe.json'), 'w', encoding='utf-8'), indent=1)
print('listo', ruta, os.path.getsize(ruta), '%.0f s' % (time.time() - t0), flush=True)
