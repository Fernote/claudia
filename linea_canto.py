"""Línea de tiempo del canto para la chibi (03-12-2026, respaldos `_antes_chibi_canto_fluido_20261203`).

Pedido del usuario mirando a la chibi mientras Miku cantaba: "le falta más fluidez, y mejor control de qué imagen usar
según la canción, ej. tiene el micro cuando no está cantando".

Antes la chibi seguía el volumen de la voz ORIGINAL separada por Kim (canto_envolvente.py). Desde el 28-11/03-12 Miku
queda MUDA en la intro y en las pausas (puerta por letra, puerta_letra.py), pero la voz original trae restos (la voz
hablada de la intro, ecos, coros de fondo, la guitarra que se cuela): la chibi creía que Miku cantaba y tenía el
micrófono en la mano mientras solo sonaba música.

Esta línea de tiempo dice, cada 50 ms, lo que de verdad se oye:
  "nivel"   0..1  volumen de la voz de MIKU (la voz separada con la MISMA puerta por letra que usó rvc\\cantar.py)
  "estado"  v = canta · p = toma el micrófono (un poquito antes de cada frase) · m = solo música (intro, pausas,
            final) · i = parte instrumental larga (toca un instrumento si tiene cuadros)
  "frases"  [[ini, fin], ...] donde canta (s)
  "golpes"  tiempos (s) de los golpes de la música (beat), "bpm", y "energia" de la música cada 0,5 s (0..1)
Se calcula una vez por canción (~1-2 s, sin tarjeta de video) y queda guardada en
canciones\\separadas\\<video>\\linea_canto_<archivo>.json (archivo_seguro): al prepararla (rvc\\cantar.py) o, en las ya
guardadas, la primera vez que se canta (claudia.py _preparar_envolvente). Si la canción no tiene la voz separada
(memes, canciones viejas sin separar), no hay línea y la chibi hace lo de antes.
Solo numpy + soundfile (rvc\\venv) o pygame (venv de Claudia) para leer el audio. Ningún sonido.
"""
import bisect
import json
import os
import re

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
CANCIONES = os.path.join(BASE, 'canciones')
CACHE = os.path.join(CANCIONES, 'cache.json')
SEPARADAS = os.path.join(CANCIONES, 'separadas')
VERSION = 1
PASO = 0.05                 # s por valor (como canto_envolvente)
UMBRAL = 0.12               # nivel bajo esto = Miku no canta
SOPLO_S = 0.3               # "voz" de menos de esto en medio de un silencio = ruido, no cuenta
HUECO_MIN_S = 1.0           # pausas más cortas que esto = respiración: sigue con el micrófono
COLA_S = 0.25               # tras la última nota, el micrófono sigue arriba esto
PREVIA_S = 0.5              # toma el micrófono esto ANTES de cada frase
MUSICA_MIN_S = 0.6          # un tramo de solo música más corto que esto no se muestra (sería un parpadeo)
INSTR_MIN_S = 6.0           # pausa larga (intro, solo, puente, final) = parte instrumental
INSTR_ENTRA_S = 0.6         # ... toca el instrumento desde este segundo de la pausa (la intro, desde el 0,3)
PISO_DB = -32.0             # nivel 0 = 32 dB bajo lo más fuerte de su canto


# ------------------------------------------------------------------ audio
def _leer_trozos(ruta, escala=1.0, trozo_s=20.0):
    """-> (sr, generador de trozos mono float32). soundfile si está (rvc\\venv); si no, pygame (venv de Claudia)."""
    try:
        import soundfile as sf
        info = sf.info(ruta)
        sr = int(info.samplerate)

        def gen():
            for b in sf.blocks(ruta, blocksize=int(sr * trozo_s), dtype='float32', always_2d=True):
                yield b.mean(axis=1) * escala
        return sr, gen()
    except ImportError:
        pass
    import pygame
    import pygame.sndarray
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    sr = pygame.mixer.get_init()[0]
    a = pygame.sndarray.array(pygame.mixer.Sound(ruta))       # int16 (n, canales) a la frecuencia del mezclador

    def gen2():
        paso = int(sr * trozo_s)
        for i in range(0, len(a), paso):
            x = a[i:i + paso].astype(np.float32)
            yield (x.mean(axis=1) if x.ndim == 2 else x) * (escala / 32768.0)
    return sr, gen2()


def energia_10ms(ruta, escala=1.0):
    """Energía media (x²) de cada bloque de 10 ms (mono)."""
    sr, trozos = _leer_trozos(ruta, escala)
    hop = max(1, sr // 100)
    partes, resto = [], np.zeros(0, dtype=np.float32)
    for x in trozos:
        x = np.concatenate([resto, x]) if len(resto) else x
        n = len(x) // hop
        if n:
            partes.append((x[:n * hop].astype(np.float64).reshape(n, hop) ** 2).mean(axis=1))
        resto = x[n * hop:]
    return np.concatenate(partes) if partes else np.zeros(0)


def _flujo_musica(ruta, escala=1.0):
    """-> (inicio de golpes cada 10 ms, energía cada 10 ms) de la música: flujo espectral en 3 zonas (como ritmo.py)."""
    sr, trozos = _leer_trozos(ruta, escala)
    q = max(1, int(round(sr / 11025.0)))
    dsr = sr / q
    hop = max(1, int(round(dsr * 0.01)))
    nfft = 512
    ven = np.hanning(nfft).astype(np.float32)
    frec = np.fft.rfftfreq(nfft, 1.0 / dsr)
    zonas = [(frec < 200), (frec >= 200) & (frec < 2000), (frec >= 2000)]
    pesos = (1.0, 0.6, 0.3)
    flujo, energia = [], []
    previo, resto = None, np.zeros(0, dtype=np.float32)
    for x in trozos:
        n = len(x) // q
        d = x[:n * q].reshape(n, q).mean(axis=1).astype(np.float32) if q > 1 else x.astype(np.float32)
        d = np.concatenate([resto, d]) if len(resto) else d
        m = (len(d) - nfft) // hop + 1
        if m <= 0:
            resto = d
            continue
        idx = np.arange(nfft)[None, :] + hop * np.arange(m)[:, None]
        cuadros = d[idx]
        energia.append((cuadros[:, :hop].astype(np.float64) ** 2).mean(axis=1))
        S = np.log1p(10 * np.abs(np.fft.rfft(cuadros * ven, axis=1)))
        ant = np.vstack([previo if previo is not None else S[:1], S[:-1]])
        dif = np.maximum(S - ant, 0)
        flujo.append(np.stack([dif[:, z].sum(axis=1) for z in zonas], axis=1))
        previo = S[-1:]
        resto = d[m * hop:]
    if not flujo:
        return np.zeros(0), np.zeros(0)
    F = np.concatenate(flujo)
    F = F / (F.mean(axis=0, keepdims=True) + 1e-9)
    o = (F * np.array(pesos)).sum(axis=1)
    return o, np.concatenate(energia)


def golpes_de(o, fps=100.0):
    """Golpes (beats) de la envolvente de inicios `o` (cada 1/fps s): tempo por autocorrelación (60-200 BPM, centrado
    en 120) y golpes con programación dinámica (Ellis 2007). -> (bpm, [s...], confianza 0..1); bpm 0 = sin pulso."""
    o = np.asarray(o, dtype=np.float64)
    if len(o) < fps * 6:
        return 0.0, [], 0.0
    k = int(0.4 * fps)
    media = np.convolve(o, np.ones(k) / k, mode='same')
    o = np.maximum(o - media, 0)
    if o.std() < 1e-6:
        return 0.0, [], 0.0
    o = o / o.std()
    n = len(o)
    f = np.fft.rfft(o - o.mean(), 2 * n)
    ac = np.fft.irfft(f * np.conj(f))[:n]
    ac = ac / (ac[0] + 1e-9)
    lmin, lmax = int(fps * 60 / 200), int(fps * 60 / 60)
    lags = np.arange(lmin, lmax + 1)
    peso = np.exp(-0.5 * (np.log2(lags / (fps * 0.5)) / 0.9) ** 2)
    doble = np.array([ac[2 * l] if 2 * l < n else 0 for l in lags])
    puntos = (ac[lags] + 0.5 * doble) * peso
    i = int(np.argmax(puntos))
    lag = float(lags[i])
    if 0 < i < len(lags) - 1:
        a, b, c = puntos[i - 1], puntos[i], puntos[i + 1]
        den = a - 2 * b + c
        if abs(den) > 1e-12:
            lag += 0.5 * (a - c) / den
    conf = float(max(0.0, ac[int(round(lag))]))
    if conf < 0.08:
        return 0.0, [], conf
    periodo = lag
    # programación dinámica: puntaje = inicio + mejor golpe anterior a ~1 periodo (penaliza cambiar el tempo)
    alfa = 100.0
    puntaje = o.copy()
    atras = np.full(n, -1, dtype=np.int64)
    ini, fin = int(round(periodo / 2)), int(round(periodo * 2))
    desp = np.arange(-fin, -ini + 1)
    castigo = -alfa * np.log(-desp / periodo) ** 2
    for t in range(ini, n):
        cand = t + desp
        ok = cand >= 0
        if not ok.any():
            continue
        c = cand[ok]
        v = puntaje[c] + castigo[ok]
        j = int(np.argmax(v))
        if v[j] > 0:
            puntaje[t] = o[t] + v[j]
            atras[t] = c[j]
    # último golpe: el mejor puntaje en el último periodo
    t = int(n - periodo + np.argmax(puntaje[int(n - periodo):])) if n > periodo else int(np.argmax(puntaje))
    sal = []
    while t >= 0:
        sal.append(t)
        t = int(atras[t])
    sal = sorted(sal)
    return round(60 * fps / periodo, 1), [round(s / fps, 2) for s in sal], round(conf, 3)


# ------------------------------------------------------------------ voz de Miku
def _runs(mask):
    d = np.diff(np.concatenate([[0], np.asarray(mask, dtype=np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()))


def nivel_de_energia(e10, mascara=None):
    """Energía cada 10 ms (+ puerta por cuadro de 10 ms) -> nivel 0..1 cada PASO. Fuera de la puerta = 0 (Miku muda)."""
    e10 = np.asarray(e10, dtype=np.float64)
    if mascara is not None:
        m = np.zeros(len(e10), dtype=bool)
        m[:min(len(m), len(mascara))] = np.asarray(mascara[:len(m)], dtype=bool)
        e10 = np.where(m, e10, e10 * 1e-4)                    # -40 dB, como la puerta
    k = int(round(PASO * 100))
    n5 = len(e10) // k
    if not n5:
        return np.zeros(0, dtype=np.float32)
    rms5 = np.sqrt(e10[:n5 * k].reshape(-1, k).mean(axis=1))
    vivos = rms5[rms5 > 1e-5]
    ref = float(np.percentile(vivos, 95)) if len(vivos) else 1.0
    db = 20 * np.log10(np.maximum(rms5, 1e-7) / max(ref, 1e-7))
    nivel = np.clip((db - PISO_DB) / -PISO_DB, 0, 1)
    con_voz = nivel > UMBRAL
    if np.count_nonzero(con_voz) > 40:                        # como canto_envolvente: p20 -> 0,25, p85 -> 0,90
        p20, p85 = np.percentile(nivel[con_voz], [20, 85])
        if p85 - p20 > 0.02:
            nivel = np.where(con_voz, np.clip(0.25 + (nivel - p20) / (p85 - p20) * 0.65, 0.13, 1.0), nivel)
    return nivel.astype(np.float32)


def estados(nivel, paso=PASO, instr_min=INSTR_MIN_S):
    """nivel 0..1 por paso -> (texto con un estado por paso: v/p/m/i, frases [[ini, fin]] en s)."""
    nivel = np.asarray(nivel, dtype=np.float32)
    n = len(nivel)
    if not n:
        return '', []
    v = nivel > UMBRAL
    k = max(1, int(round(SOPLO_S / paso)))
    for a, b in _runs(v):                                     # golpecitos sueltos = silencio
        if b - a < k:
            v[a:b] = False
    frases = []
    for a, b in _runs(v):                                     # respiraciones (< HUECO_MIN_S) = misma frase
        if frases and (a - frases[-1][1]) * paso < HUECO_MIN_S:
            frases[-1][1] = b
        else:
            frases.append([a, b])
    est = np.full(n, 'm', dtype='<U1')
    cola, previa = int(round(COLA_S / paso)), int(round(PREVIA_S / paso))
    for a, b in frases:
        est[a:b] = 'v'
    # huecos entre frases (y antes de la primera / después de la última)
    bordes = [(0, frases[0][0] if frases else n, True)]     # (inicio, fin, ¿es la intro?)
    for i in range(len(frases) - 1):
        bordes.append((frases[i][1], frases[i + 1][0], False))
    if frases:
        bordes.append((frases[-1][1], n, False))
    for a, b, intro in bordes:
        if b <= a:
            continue
        hay_sig = b < n
        ini = a if intro else min(b, a + cola)
        fin = max(ini, b - previa) if hay_sig else b
        if not intro:
            est[a:ini] = 'v'                                  # la última nota se apaga con el micrófono arriba
        if hay_sig:
            est[fin:b] = 'p'                                  # toma el micrófono un poquito antes
        if (fin - ini) * paso < MUSICA_MIN_S:                 # sería un parpadeo: sigue con el micrófono
            est[ini:fin] = 'p' if hay_sig else 'v'
            continue
        if (b - a) * paso >= instr_min:
            entra = ini + int(round((0.3 if intro else INSTR_ENTRA_S) / paso))
            if fin - entra >= int(round(1.0 / paso)):
                est[entra:fin] = 'i'
    return ''.join(est.tolist()), [[round(a * paso, 2), round(b * paso, 2)] for a, b in frases]


def energia_musica(e10, o, cada=0.5):
    """Energía de la música 0..1 cada `cada` s: volumen relativo (60 %) + cuánto golpea (40 %)."""
    k = int(round(cada * 100))
    n = min(len(e10), len(o)) // k
    if not n:
        return []
    rms = np.sqrt(np.asarray(e10[:n * k], dtype=np.float64).reshape(n, k).mean(axis=1))
    vivos = rms[rms > 1e-5]
    ref = float(np.percentile(vivos, 95)) if len(vivos) else 1.0
    vol = np.clip((20 * np.log10(np.maximum(rms, 1e-7) / max(ref, 1e-7)) + 24) / 24, 0, 1)
    gol = np.asarray(o[:n * k], dtype=np.float64).reshape(n, k)
    gol = np.percentile(gol, 90, axis=1)
    g90 = float(np.percentile(gol, 90)) or 1.0
    gol = np.clip(gol / g90, 0, 1)
    en = 0.6 * vol + 0.4 * gol
    en = np.convolve(np.pad(en, (2, 2), mode='edge'), np.ones(5) / 5, mode='valid')   # sin saltos (2,5 s)
    return [round(float(x), 2) for x in en]


# ------------------------------------------------------------------ caché
def _leer_json(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _entrada_cache(ruta):
    r = os.path.normcase(os.path.abspath(ruta))
    for v in _leer_json(CACHE).values():
        if isinstance(v, dict) and os.path.normcase(os.path.abspath(v.get('archivo', '') or '.')) == r:
            return v
    return None


def _sep_dir(vid):
    return os.path.join(SEPARADAS, re.sub(r'[^A-Za-z0-9_-]', '_', str(vid or '')))


def ruta_guardada(ruta, vid):
    nombre = re.sub(r'[^A-Za-z0-9_-]+', '_', os.path.splitext(os.path.basename(ruta))[0])[:80]
    return os.path.join(_sep_dir(vid), 'linea_canto_%s.json' % nombre)


def _firma(ruta, info):
    try:
        tam = os.path.getsize(ruta)
    except OSError:
        tam = 0
    p = info.get('puerta_letra') if isinstance(info.get('puerta_letra'), dict) else {}
    return {'v': VERSION, 'tam': tam, 'version': str(info.get('version') or ''), 'puerta': bool(p.get('tramos'))}


def _guardar(ruta_json, datos):
    try:
        import archivo_seguro
    except ImportError:
        import importlib.util
        spec = importlib.util.spec_from_file_location('archivo_seguro', os.path.join(BASE, 'archivo_seguro.py'))
        archivo_seguro = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(archivo_seguro)
    archivo_seguro.escribir_json(ruta_json, datos)


def _puerta():
    try:
        import puerta_letra
    except ImportError:
        import importlib.util
        spec = importlib.util.spec_from_file_location('puerta_letra', os.path.join(BASE, 'puerta_letra.py'))
        puerta_letra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(puerta_letra)
    return puerta_letra


def calcular(ruta, info=None):
    """Línea de tiempo de la canción `ruta` (mp3 de canciones\\). None si no tiene la voz separada guardada."""
    info = info if info is not None else (_entrada_cache(ruta) or {})
    vid = info.get('id')
    sep = _sep_dir(vid)
    ruta_voz = os.path.join(sep, 'voz.flac')
    if not vid or not os.path.isfile(ruta_voz):
        return None
    si = _leer_json(os.path.join(sep, 'info.json'))
    e10 = energia_10ms(ruta_voz, float(si.get('escala_voz', 1.0) or 1.0))
    mascara, fuente = None, 'voz'
    pl = si.get('puerta_letra')
    if (isinstance(info.get('puerta_letra'), dict) and info['puerta_letra'].get('tramos')
            and isinstance(pl, dict) and pl.get('v') == 1 and pl.get('tramos')):
        mascara, _ = _puerta().mascara_rms(np.sqrt(e10), pl['tramos'])     # la MISMA puerta que usó cantar.py
        fuente = 'puerta'
    nivel = nivel_de_energia(e10, mascara)
    est, frases = estados(nivel)
    bpm, golpes, conf, energia = 0.0, [], 0.0, []
    ruta_mus = os.path.join(sep, 'musica.flac')
    if os.path.isfile(ruta_mus):
        try:
            o, em = _flujo_musica(ruta_mus, float(si.get('escala_musica', 1.0) or 1.0))
            bpm, golpes, conf = golpes_de(o)
            energia = energia_musica(em, o)
        except Exception:
            pass
    return {'v': VERSION, 'paso': PASO, 'fuente': fuente, 'nivel': [round(float(x), 2) for x in nivel],
            'estado': est, 'frases': frases, 'bpm': bpm, 'golpes': golpes, 'confianza': conf,
            'energia': energia, 'energia_paso': 0.5, 'firma': _firma(ruta, info)}


def obtener(ruta, info=None, guardar=True):
    """La línea guardada (si la firma calza) o la calcula y la guarda. None si la canción no tiene voz separada."""
    info = info if info is not None else (_entrada_cache(ruta) or {})
    if not info.get('id'):
        return None
    destino = ruta_guardada(ruta, info['id'])
    previa = _leer_json(destino) if os.path.isfile(destino) else {}
    if previa and previa.get('firma') == _firma(ruta, info):
        return previa
    datos = calcular(ruta, info)
    if datos and guardar:
        _guardar(destino, datos)
    return datos


# ------------------------------------------------------------------ consultas (claudia.py, cada ~0,1 s)
def en(linea, pos):
    """(nivel 0..1, estado v/p/m/i) en el segundo pos; (0, '') fuera."""
    if not linea:
        return 0.0, ''
    i = int(pos / linea.get('paso', PASO))
    niv, est = linea.get('nivel') or [], linea.get('estado') or ''
    if i < 0 or i >= len(niv) or i >= len(est):
        return 0.0, ''
    return float(niv[i]), est[i]


def fase(linea, pos):
    """'voz' (canta o toma el micrófono), 'musica' (solo música) o '' (sin línea)."""
    est = en(linea, pos)[1]
    return '' if not est else 'musica' if est in 'mi' else 'voz'


def instrumental(linea, pos):
    return en(linea, pos)[1] == 'i'


def tramos_instrumentales(linea):
    """[(ini, fin)] de los tramos 'i' (para canto_envolvente.instrumental)."""
    est, paso = (linea or {}).get('estado') or '', (linea or {}).get('paso', PASO)
    return [(round(a * paso, 2), round(b * paso, 2)) for a, b in _runs(np.frombuffer(est.encode(), dtype=np.uint8) == ord('i'))] if est else []


def golpe(linea, pos):
    """(periodo s, segundos desde el último golpe, número de ese golpe) en pos, o None sin pulso."""
    g = (linea or {}).get('golpes') or []
    if len(g) < 4:
        return None
    i = bisect.bisect_right(g, pos) - 1
    if i < 0:
        periodo = g[1] - g[0]
        k = int(np.floor((pos - g[0]) / periodo))
        return periodo, pos - (g[0] + k * periodo), k
    j = min(i, len(g) - 2)
    periodo = g[j + 1] - g[j]
    if periodo <= 0.2 or periodo > 1.5:
        periodo = 60.0 / max(1.0, float(linea.get('bpm') or 120))
    return periodo, pos - g[i], i


def energia_en(linea, pos):
    en_ = (linea or {}).get('energia') or []
    if not en_:
        return None
    i = int(pos / float(linea.get('energia_paso', 0.5)))
    return float(en_[max(0, min(len(en_) - 1, i))])


if __name__ == '__main__':          # venv\Scripts\python.exe linea_canto.py <canción.mp3>  (no guarda; solo muestra)
    import sys
    import time
    t = time.time()
    d = calcular(sys.argv[1])
    if not d:
        print('sin voz separada: no hay línea')
        sys.exit(0)
    print('fuente %s · %d pasos · %.1f s de cálculo · bpm %s (conf %s, %d golpes)' % (
        d['fuente'], len(d['nivel']), time.time() - t, d['bpm'], d['confianza'], len(d['golpes'])))
    est = d['estado']
    print('canta %.0f %% · toma micro %.0f %% · música %.0f %% · instrumental %.0f %%' % tuple(
        100 * est.count(c) / max(1, len(est)) for c in 'vpmi'))
    print('frases:', d['frases'][:12])
    for i in range(0, min(len(est), 1200), 200):
        print('%5.0f s %s' % (i * PASO, est[i:i + 200]))
