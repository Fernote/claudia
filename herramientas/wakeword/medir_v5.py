# 26-11: mide varios modelos del detector sobre lo MISMO y NO visto al entrenar:
# - "Claude" reales reservados (lista .json de nombres de datos\voz_real): puntaje máx. hasta 0,6 s tras "Claude".
# - lo que el usuario dijo DESPUÉS de "Claude" en esas mismas frases (su voz sin el nombre) = falsas.
# - validación oficial de openWakeWord (2.ª mitad), ACAV (últimas ~21 h) y las negativas de prueba de la caché
# rasgos_miku.npz (voz de Claude, anime, frases TTS... el 20 % que ni v3b ni v5 vieron).
# Uso (venv del detector): venv\Scripts\python.exe medir_v5.py reserva.json salida.json modelos\a.onnx modelos\b.onnx ...
import os, sys, json
import numpy as np
import onnxruntime as ort

AQUI = os.path.dirname(os.path.abspath(__file__))
BASE = os.path.dirname(os.path.dirname(AQUI))
DATOS = os.path.join(AQUI, 'datos')
RES = os.path.join(BASE, 'venv', 'Lib', 'site-packages', 'openwakeword', 'resources', 'models')
RATE = 16000
from openwakeword.utils import AudioFeatures
F = AudioFeatures(melspec_model_path=os.path.join(RES, 'melspectrogram.onnx'),
                  embedding_model_path=os.path.join(RES, 'embedding_model.onnx'), inference_framework='onnx', ncpu=2)
UMBRALES = (0.5, 0.6, 0.7, 0.8)
rng = np.random.default_rng(5)


def a16(x):
    return np.clip(x * 32767, -32768, 32767).astype(np.int16)


def ventanas(a):
    a = np.concatenate([rng.standard_normal(RATE).astype(np.float32) * 3e-4, a,
                        rng.standard_normal(RATE).astype(np.float32) * 3e-4])
    e = F._get_embeddings(a16(a))
    if len(e) < 16:
        return np.zeros((0, 16, 96), np.float32)
    return e[np.arange(16)[None, :] + np.arange(len(e) - 15)[:, None]].astype(np.float32)


def eventos(p, u):
    n, ult = 0, -999
    for i in np.where(p >= u)[0]:
        if i - ult > 12:
            n += 1
        ult = i
    return n


reserva = json.load(open(sys.argv[1], encoding='utf-8'))
marcas = {r['archivo']: r for r in json.load(open(os.path.join(DATOS, 'reales.json'), encoding='utf-8'))}
pos, colas = [], []
for n in reserva:
    r = marcas[n]
    a = np.load(os.path.join(DATOS, 'voz_real', n)).astype(np.float32)
    mk = [p for p in r['palabras'] if p[0].lower().strip('¡¿,.!? ').startswith('mik')]
    if not mk:
        if not n.endswith(('_ww.npy', '_wwp.npy')) and not any(
                p[0].lower().strip('¡¿,.!? ').startswith('dracon') for p in r['palabras']):
            colas.append((n, ventanas(a)))      # frase real entera sin el nombre
        continue
    ini, fin = float(mk[0][1]), float(mk[0][2])
    X = ventanas(a)
    hasta = max(1, int((1.0 + fin + 0.6 - 1.96) / 0.08) + 1)
    pos.append((n, X[:hasta]))
    otra = any(p[0].lower().strip('¡¿,.!? ').startswith(('mik', 'dracon')) for p in r['palabras'] if float(p[1]) > fin)
    resto = a[int((fin + 0.5) * RATE):]
    if len(resto) >= int(0.8 * RATE) and not otra:
        colas.append((n, ventanas(resto)))
seg_colas = sum(len(x) for _, x in colas) * 0.08
print('reserva: %d "Claude" reales, %d colas sin el nombre (%.1f min de su voz)' % (len(pos), len(colas), seg_colas / 60), flush=True)

val = np.load(os.path.join(DATOS, 'validation_set_features.npy'), mmap_mode='r')
val_pru = np.lib.stride_tricks.sliding_window_view(np.asarray(val[len(val) // 2:], dtype=np.float32), (16, 96))[:, 0]
ruta_acav = os.path.join(DATOS, 'acav_parcial.bin')
acav = np.memmap(ruta_acav, dtype=np.float16, mode='r', offset=128, shape=((os.path.getsize(ruta_acav) - 128) // 3072, 16, 96))
acav_pru = np.asarray(acav[acav.shape[0] - 60000:], dtype=np.float32)
C = np.load(os.path.join(DATOS, 'rasgos_miku.npz'))
propios = {k[2:]: np.asarray(C[k], dtype=np.float32) for k in C.files if k.startswith('t_')}


def correr(s, n, X, lote):
    if len(X) == 0:
        return np.zeros(0)
    if lote == 1:
        return np.array([float(s.run(None, {n: X[i:i + 1]})[0].reshape(-1)[0]) for i in range(len(X))])
    return np.concatenate([s.run(None, {n: X[i:i + lote]})[0].reshape(-1) for i in range(0, len(X), lote)])


salida = {'reserva_miku': len(pos), 'reserva_colas': len(colas), 'minutos_colas': round(seg_colas / 60, 1),
          'horas_validacion': round(len(val_pru) * 0.08 / 3600, 1), 'horas_acav': round(60000 * 1.28 / 3600, 1),
          'modelos': {}}
for m in sys.argv[3:]:
    s = ort.InferenceSession(m, providers=['CPUExecutionProvider'])
    n = s.get_inputs()[0].name
    dim = s.get_inputs()[0].shape[0]
    lote = 1 if isinstance(dim, int) and dim == 1 else 2048
    mp = {k: float(correr(s, n, X, lote).max()) if len(X) else 0.0 for k, X in pos}
    mc = {k: correr(s, n, X, lote) for k, X in colas}
    pv = correr(s, n, val_pru, lote)
    pa = correr(s, n, acav_pru, lote)
    pp = {k: correr(s, n, X, lote) for k, X in propios.items()}
    res = {}
    for u in UMBRALES:
        ac = sum(v >= u for v in mp.values())
        fc = sum(eventos(p, u) for p in mc.values())
        res[str(u)] = {
            'aciertos_reales': '%d/%d (%.0f %%)' % (ac, len(mp), 100 * ac / max(1, len(mp))),
            'colas_con_falsa': '%d/%d' % (sum(1 for p in mc.values() if len(p) and p.max() >= u), len(mc)),
            'falsas_su_voz_por_hora': round(fc / max(1e-9, seg_colas / 3600), 1),
            'validacion_por_hora': round(eventos(pv, u) / (len(pv) * 0.08 / 3600), 2),
            'acav_por_hora': round(int((pa >= u).sum()) / (60000 * 1.28 / 3600), 2),
            'propios_por_hora': {k: round(eventos(p, u) / max(1e-9, len(p) * 0.08 / 3600), 1) for k, p in pp.items()},
        }
    salida['modelos'][os.path.basename(m)] = {'umbrales': res, 'puntajes_reales': {k: round(v, 2) for k, v in mp.items()}}
    print(os.path.basename(m), json.dumps(res, ensure_ascii=False), flush=True)
json.dump(salida, open(sys.argv[2], 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('guardado', sys.argv[2])
