"""Envolvente de la voz cantada para que la Miku chibi "reaccione" a la canción ("canta X", 24-10-2026).

Mientras suena una canción hecha por rvc\\cantar.py, Claudia publica en tmp\\estado_vivo.json:
  "nivel"       0..1  volumen de la VOZ cantada en ese momento (no de la música): la chibi abre la boca / pone pose de
                      nota alta cuando la voz va fuerte, y se calma en silencios y partes instrumentales
  "canta_ahora" miku | teto | ambas  (solo a dúo): quién canta ese tramo (mismo reparto que cantar.partes_duo)
  "canto_env"   1     hay envolvente (si falta, la chibi cambia de pose sola, como antes)
  "canto_instr" guitarra | teclado | ...  (27-11) tramo sin voz: la chibi toca ese instrumento (si tiene sus cuadros)

De dónde sale: la voz original ya separada por Demucs (canciones\\separadas\\<video>\\voz.flac, la misma línea de
tiempo que la canción final). Si la canción no está guardada, se usa el mp3 final (voz + música: menos preciso).
Se calcula una vez al empezar la canción (~0,5-1,5 s, en un hilo; sin librosa ni soundfile: pygame lee FLAC y MP3).
"""
import json
import os

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
CANCIONES = os.path.join(BASE, 'canciones')
CACHE = os.path.join(CANCIONES, 'cache.json')
SEPARADAS = os.path.join(CANCIONES, 'separadas')
PASO = 0.05                     # s por valor publicado (20 por segundo)
# igual que rvc\cantar.py (partes_duo): si allá cambian, cambiar aquí
DUO_SILENCIO_MS = 350
DUO_FRASE_MIN_S = 2.0
DUO_FRASE_MAX_S = 12.0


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


def _bloques(ruta, escala=1.0):
    """Energía media (x²) de cada bloque de 10 ms, mono. Lee con pygame (FLAC, MP3, WAV)."""
    import pygame
    import pygame.sndarray
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    sr = pygame.mixer.get_init()[0]
    a = pygame.sndarray.array(pygame.mixer.Sound(ruta))       # int16 (n, canales) a la frecuencia del mezclador
    hop = sr // 100
    n = len(a) // hop
    e = np.zeros(n, dtype=np.float64)
    trozo = hop * 3000                                         # de a 30 s: poca memoria
    for i in range(0, n * hop, trozo):
        x = a[i:min(i + trozo, n * hop)].astype(np.float32)
        x = (x.mean(axis=1) if x.ndim == 2 else x) * (escala / 32768.0)
        e[i // hop:i // hop + len(x) // hop] = (x[:len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1)
    del a
    return e


def _rms_centrado(e):
    """Como librosa.feature.rms(frame_length=4*hop, hop_length=hop, center=True): ventana de 4 bloques centrada."""
    p = np.concatenate([[0, 0], e, [0, 0]])
    c = np.cumsum(p)
    s = c[4:] - c[:-4]                     # suma de bloques i-2 .. i+1
    return np.sqrt(np.maximum(s[:len(e)] / 4, 0))


def _segmentos(mask):
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def frases(rms):
    """Copia de cantar.frases (cuadros de 10 ms)."""
    umbral = max(np.percentile(rms, 95) * 0.08, 1e-4)
    unidas = []
    for a, b in _segmentos(rms > umbral):
        if unidas and a - unidas[-1][1] < DUO_SILENCIO_MS / 10:
            unidas[-1] = (unidas[-1][0], int(b))
        else:
            unidas.append((int(a), int(b)))
    unidas = [(a, b) for a, b in unidas if b - a >= 25]
    minimo, maximo = int(DUO_FRASE_MIN_S * 100), int(DUO_FRASE_MAX_S * 100)
    juntas = []
    for a, b in unidas:
        if juntas and (juntas[-1][1] - juntas[-1][0] < minimo or b - a < minimo // 2) and a - juntas[-1][1] < 100:
            juntas[-1] = (juntas[-1][0], b)
        else:
            juntas.append((a, b))
    salida = []
    for a, b in juntas:
        while b - a > maximo:
            c = a + maximo // 3 + int(np.argmin(rms[a + maximo // 3:min(b, a + maximo) - maximo // 6]))
            salida.append((a, c))
            a = c
        salida.append((a, b))
    return salida


def coros(lista, rms_voz, rms_m):
    """Copia de cantar.coros."""
    if len(lista) < 4:
        return set()
    nivel = []
    for a, b in lista:
        e = float(np.mean(rms_m[a:b] ** 2)) + float(np.mean(rms_voz[a:b] ** 2))
        nivel.append(10 * np.log10(e + 1e-12))
    nivel = np.array(nivel)
    corte = max(np.percentile(nivel, 70), np.median(nivel) + 1.5)
    return {i for i, x in enumerate(nivel) if x >= corte}


def quien_duo(lista, coro, n):
    """'m' / 't' / 'a' por cuadro de 10 ms (los cambios a mitad del silencio, como cantar._curvas_duo)."""
    q, k = [], 0
    for i in range(len(lista)):
        if i in coro:
            q.append('a')
        else:
            q.append('m' if k % 2 == 0 else 't')
            k += 1
    sal = np.full(n, 'm', dtype='<U1')
    for i, (a, b) in enumerate(lista):
        ini = 0 if i == 0 else (lista[i - 1][1] + a) // 2
        fin = n if i == len(lista) - 1 else (b + lista[i + 1][0]) // 2
        sal[ini:fin] = q[i]
    return sal


def preparar(ruta, voces='miku'):
    """-> {'paso': 0.05, 'nivel': [0..1 por paso], 'quien': 'mmtta...' (o '' si no es dúo), 'fuente': 'voz'|'mezcla'}"""
    info = _entrada_cache(ruta) or {}
    voces = info.get('voces') or voces or 'miku'
    sep = os.path.join(SEPARADAS, str(info.get('id') or '-'))
    ruta_voz, escala_v, fuente = ruta, 1.0, 'mezcla'
    if info.get('id') and os.path.exists(os.path.join(sep, 'voz.flac')):
        si = _leer_json(os.path.join(sep, 'info.json'))
        ruta_voz, escala_v, fuente = os.path.join(sep, 'voz.flac'), float(si.get('escala_voz', 1.0) or 1.0), 'voz'
    e = _bloques(ruta_voz, escala_v)
    rms = _rms_centrado(e)
    # nivel para la chibi: cada 50 ms, en dB relativo a lo más fuerte de la canción (0 = silencio, 1 = a todo)
    k = int(round(PASO * 100))
    n5 = len(e) // k
    rms5 = np.sqrt(e[:n5 * k].reshape(-1, k).mean(axis=1))
    ref = float(np.percentile(rms5[rms5 > 1e-5], 95)) if np.any(rms5 > 1e-5) else 1.0
    db = 20 * np.log10(np.maximum(rms5, 1e-7) / max(ref, 1e-7))
    piso = -32.0 if fuente == 'voz' else -18.0            # la mezcla nunca baja tanto (siempre hay música)
    nivel = np.clip((db - piso) / -piso, 0, 1)
    # la voz cantada varía poco (~10 dB): se estira por canción para que "fuerte" sea ~el 25 % más fuerte de lo
    # cantado (p20 -> 0,25 y p85 -> 0,90); los silencios (< 0,12) quedan igual
    con_voz = nivel > 0.12
    if np.count_nonzero(con_voz) > 40:
        p20, p85 = np.percentile(nivel[con_voz], [20, 85])
        if p85 - p20 > 0.02:
            nivel = np.where(con_voz, np.clip(0.25 + (nivel - p20) / (p85 - p20) * 0.65, 0.13, 1.0), nivel)
    quien = ''
    partes = info.get('partes')            # reparto exacto que guardó cantar.py (canciones nuevas desde el 24-10)
    if voces == 'duo' and isinstance(partes, list) and partes:
        try:
            lista = [(int(a), int(b)) for a, b, _ in partes]
            letra = {'miku': 'm', 'teto': 't', 'ambas': 'a'}
            q10 = np.full(len(rms), 'm', dtype='<U1')
            for i, (a, b, q) in enumerate(partes):
                ini = 0 if i == 0 else (lista[i - 1][1] + int(a)) // 2
                fin = len(rms) if i == len(lista) - 1 else (int(b) + lista[i + 1][0]) // 2
                q10[ini:fin] = letra.get(q, 'm')
            quien = ''.join(q10[::k][:n5])
        except Exception:
            partes = None
    if voces == 'duo' and fuente == 'voz' and not quien:
        lista = frases(rms)
        coro = set()
        if os.path.exists(os.path.join(sep, 'musica.flac')):
            si = _leer_json(os.path.join(sep, 'info.json'))
            rms_m = _rms_centrado(_bloques(os.path.join(sep, 'musica.flac'), float(si.get('escala_musica', 1.0) or 1.0)))
            rms_m = np.pad(rms_m, (0, max(0, len(rms) - len(rms_m))))[:len(rms)]
            coro = coros(lista, rms, rms_m)
        q10 = quien_duo(lista, coro, len(rms))
        quien = ''.join(q10[::k][:n5])
    elif voces == 'teto':
        quien = ''
    nivel = np.round(nivel, 3).astype(np.float32)
    # 27-11 (_antes_instrumentos): tramos sin voz (intro, solos, puentes, final) -> la chibi toca un instrumento.
    # Solo con la voz separada (con la mezcla siempre suena música y no se distingue bien).
    instr = tramos_instrumentales(nivel, PASO) if fuente == 'voz' else []
    return {'paso': PASO, 'nivel': nivel, 'quien': quien, 'fuente': fuente,
            'voces': voces, 'instr': instr, 'titulo': str(info.get('titulo') or ''),
            'artista': str(info.get('artista') or '')}


# ------------------------------------------------------------------ instrumentos (27-11, _antes_instrumentos)
INSTR_UMBRAL = 0.12        # nivel bajo esto = sin voz (igual que el "silencio" del estirado de arriba)
INSTR_ENTRA_S = 2.0        # entra a tocar recién tras 2 s sin voz (no a cada respiración)
INSTR_ANTES_S = 0.3        # vuelve al micrófono 0,3 s ANTES de que vuelva la voz (la envolvente se conoce entera)
INSTR_MIN_S = 1.0          # un tramo de instrumento de menos de 1 s no se muestra (sería un parpadeo)
INSTR_SOPLO_S = 0.3        # "voz" de menos de 0,3 s en medio de un silencio = ruido de la separación, se ignora


def tramos_instrumentales(nivel, paso=PASO, umbral=INSTR_UMBRAL, entra=INSTR_ENTRA_S, antes=INSTR_ANTES_S,
                          minimo=INSTR_MIN_S, soplo=INSTR_SOPLO_S):
    """[(ini_s, fin_s), ...] donde la chibi toca un instrumento: silencios de la voz cantada. La intro (desde el
    segundo 0) entra al tiro; los demás silencios, tras `entra` s sin voz. Todos terminan `antes` s antes de que
    vuelva la voz (el final de la canción, hasta el final)."""
    v = np.asarray(nivel, dtype=np.float32) > umbral
    n = len(v)
    if not n:
        return []
    k = max(1, int(round(soplo / paso)))
    for a, b in _segmentos(v):                     # golpecitos sueltos de "voz" (< soplo) = silencio
        if b - a < k:
            v[a:b] = False
    salida = []
    for a, b in _segmentos(~v):
        ini = a * paso + (0.3 if a == 0 else entra)
        fin = n * paso if b >= n else b * paso - antes
        if fin - ini >= minimo:
            salida.append((round(float(ini), 2), round(float(fin), 2)))
    return salida


def instrumental(env, pos):
    """¿En el segundo pos de la canción la chibi toca un instrumento (tramo sin voz)?"""
    for a, b in (env or {}).get('instr') or []:
        if a <= pos < b:
            return True
    return False


ROCK = ('metal', 'rock', 'punk', 'grunge', 'metallica', 'iron maiden', 'slayer', 'megadeth', 'ac/dc', 'acdc',
        'guns n', 'nirvana', 'linkin park', 'slipknot', 'system of a down', 'babymetal', 'x japan', 'one ok rock',
        'led zeppelin', 'black sabbath', 'judas priest', 'pantera', 'avenged sevenfold', 'dragonforce',
        'scorpions', 'bon jovi', 'foo fighters', 'green day', 'the offspring', 'my chemical romance', 'evanescence',
        'nightwish', 'sabaton', 'rammstein', 'deep purple', 'motorhead', 'motörhead', 'guitar', 'guitarra')


def elegir_instrumento(titulo='', artista='', defecto='guitarra'):
    """Instrumento para los tramos sin voz: metal/rock = guitarra; otra canción con título o artista conocido =
    teclado; sin datos = `defecto`. (Si la chibi no tiene cuadros de ese instrumento, usa otro que tenga.)"""
    t = ('%s %s' % (titulo or '', artista or '')).lower()
    if any(p in t for p in ROCK):
        return 'guitarra'
    return 'teclado' if t.strip() else (defecto or 'guitarra')


def en(env, pos):
    """(nivel, quien) en el segundo pos de la canción. quien: 'miku' | 'teto' | 'ambas' | ''."""
    if not env:
        return 0.0, ''
    i = int(pos / env['paso'])
    niv = env['nivel']
    if i < 0 or i >= len(niv):
        return 0.0, ''
    q = env['quien'][i] if env['quien'] and i < len(env['quien']) else ''
    return float(niv[i]), {'m': 'miku', 't': 'teto', 'a': 'ambas'}.get(q, '')


if __name__ == '__main__':                      # prueba: venv\Scripts\python.exe canto_envolvente.py <canción.mp3>
    import sys
    import time
    t = time.time()
    r = preparar(sys.argv[1])
    niv = r['nivel']
    print('fuente %s · %d valores (%.0f s) · %.2f s de cálculo' % (r['fuente'], len(niv), len(niv) * PASO, time.time() - t))
    print('silencio (<0,08): %.0f %% · suave: %.0f %% · fuerte (>0,55): %.0f %%' % (
        100 * np.mean(niv < 0.08), 100 * np.mean((niv >= 0.08) & (niv <= 0.55)), 100 * np.mean(niv > 0.55)))
    if r['quien']:
        print('reparto: miku %.0f %% · teto %.0f %% · ambas %.0f %%' % tuple(
            100 * r['quien'].count(c) / len(r['quien']) for c in 'mta'))
    print(''.join(' .:-=+*#%@'[min(9, int(v * 10))] for v in niv[200:440]))
    print(r['quien'][200:440])
