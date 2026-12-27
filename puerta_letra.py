"""Letra como APOYO al cantar: "puerta por letra" ("canto_letra_apoyo", 28-11-2026).

La letra NUNCA se canta ni se lee con voz sintética: solo sirve para saber DÓNDE canta la voz real de la canción.
Prototipo del 27-11 (herramientas\\canto_letra_apoyo\\, informes\\Voz y audio\\canto_letra_apoyo_20261127.md): en el
coro de Master of Puppets, palabras entendibles en la mezcla con música 9 % -> 24 %.

Cómo (rvc\\cantar.py lo usa con la guía de letra ya hecha, veredicto "calza"):
  1. alinear(): Whisper (el mismo oído de la guía, oido_canto.py) escucha la voz separada línea por línea con el texto
     de esa línea como pista y entrega el tiempo de cada palabra; se emparejan con las palabras de la letra.
     -> tramos [[inicio, fin], ...] donde se canta (solo números: la letra no se guarda en ninguna parte).
  2. aplicar(): fuera de esos tramos la voz separada baja a -40 dB (rampas suaves) ANTES de RVC, así Miku no
     "canta" el ruido/guitarra que quedó entre frases. Cada tramo se alarga mientras la voz real siga sonando (colas
     de notas largas) y lo que suene fuerte fuera de la letra (coros, "yeah" que la letra no trae) NO se calla.
Si algo no calza (pocas palabras encontradas, sin letra, error) no se toca nada: Miku canta como antes.
Solo biblioteca estándar + numpy (lo usan rvc\\venv y las pruebas del venv de Claudia).
"""
import difflib
import time

import numpy as np

PRE, POST, PUENTE = 0.08, 0.15, 0.30   # márgenes alrededor de cada palabra y huecos que se unen (s)
PISO_DB = -40.0                         # cuánto baja la voz donde no se canta
RAMPA_S = 0.03                          # rampas de 30 ms (sin chasquidos)
COLA_MAX_S, INICIO_MAX_S = 0.6, 0.3     # cuánto se alarga cada tramo mientras la voz real siga sonando
LINEA_MAX_S = 8.0                       # una línea dura hasta la siguiente, máximo esto (antes de un solo)
LINEA_MIN_CALCE = 0.4                   # con menos palabras encontradas, la línea queda abierta entera
GLOBAL_MIN_CALCE = 0.35                 # con menos palabras encontradas en toda la canción, no hay puerta
FUERTE_DB = 12.0                        # fuera de la letra: voz a menos de esto del canto típico = canto real
FUERTE_MIN_S = 0.25                     # ... sostenida al menos esto
CUADRO = 0.01                           # análisis cada 10 ms


def _tokens(G, texto, idioma):
    return G.tokens(texto, idioma)


def alinear_linea(G, lin_tokens, oidas, t0, t1, idioma):
    """lin_tokens: palabras de la línea (normalizadas); oidas: [[palabra, ini, fin]] (tiempos de la canción).
    -> (tramos de esa línea, encontradas)."""
    h_tok, h_t = [], []
    for w, s, e in oidas:
        for tk in _tokens(G, w, idioma):
            h_tok.append(tk)
            h_t.append((float(s), float(e)))
    n = len(lin_tokens)
    if not n:
        return [], 0
    tiempos = [None] * n
    sm = difflib.SequenceMatcher(a=lin_tokens, b=h_tok, autojunk=False)
    for blk in sm.get_matching_blocks():
        for j in range(blk.size):
            s, e = h_t[blk.b + j]
            if t0 - 0.6 <= s <= t1 + 0.2:
                tiempos[blk.a + j] = (s, min(e, t1 + 0.4))
    hallados = [k for k in range(n) if tiempos[k]]
    enc = len(hallados)
    if enc < max(1, LINEA_MIN_CALCE * n):
        return [[max(0.0, t0 - 0.3), t1 + 0.2]], enc         # dudosa: la línea entera queda abierta (seguro)
    tramos = []
    primero, ultimo = hallados[0], hallados[-1]
    if primero > 0:                                          # palabras antes de la primera oída: desde el inicio
        tramos.append([max(t0 - 0.3, tiempos[primero][0] - 1.5), tiempos[primero][0]])
    for a, b in zip(hallados, hallados[1:]):
        tramos.append(list(tiempos[a]))
        if b - a > 1:                                        # palabras no oídas entre medio: el hueco queda abierto
            tramos.append([tiempos[a][1], tiempos[b][0]])
    tramos.append(list(tiempos[ultimo]))
    if ultimo < n - 1:                                       # palabras después de la última oída
        tramos.append([tiempos[ultimo][1], min(t1 + 0.2, tiempos[ultimo][1] + 1.5)])
    return tramos, enc


def alinear(voz, sr, lineas, oido, carpeta, idioma=None, revisar=None, tope_s=60.0, G=None, resamplear=None,
            min_calce=None):
    """voz: (c, n) voz separada; lineas: [[inicio, texto]] ya corridas al audio (guía "calza").
    min_calce (03-12 noche 10, "canto_letra_siempre"): si ya es IMPOSIBLE llegar a ese calce aunque se hallaran todas
    las palabras que faltan, deja de escuchar (el resultado sería el mismo: sin puerta) y ahorra Whisper.
    -> {'tramos', 'lineas', 'lineas_abiertas', 'palabras', 'encontradas', 's'} o {'motivo': ...} si no sirve."""
    t_ini = time.time()
    mono = voz.mean(0) if voz.ndim == 2 else voz
    dur = len(mono) / sr
    ls = [(float(t), str(x)) for t, x in (lineas or []) if str(x or '').strip()]
    if not ls:
        return {'motivo': 'sin líneas de letra'}
    todas = sorted(float(t) for t, _ in (lineas or []))
    tramos, total, enc, abiertas, fallas = [], 0, 0, 0, 0
    total_todo = sum(len(_tokens(G, x, idioma)) for t, x in ls if t < dur) if min_calce else 0
    for k, (t0, txt) in enumerate(ls):
        if t0 >= dur:
            break
        if min_calce and total_todo and enc + (total_todo - total) < min_calce * total_todo:
            calce = enc / total_todo
            return {'lineas': len(ls), 'lineas_abiertas': abiertas, 'palabras': total_todo, 'encontradas': enc,
                    'calce': round(calce, 3), 's': round(time.time() - t_ini, 1), 'cortada': k,
                    'motivo': 'la letra no calza palabra a palabra (%.0f %%, no alcanza el %.0f %%)' % (
                        100 * calce, 100 * min_calce)}
        sig = [t for t in todas if t > t0 + 1e-6]
        t1 = min(sig[0] if sig else t0 + 6.0, t0 + LINEA_MAX_S, dur)
        tok = _tokens(G, txt, idioma)
        if not tok:
            continue
        total += len(tok)
        la, lb = max(0.0, t0 - 0.6), min(dur, t1 + 0.4)
        if lb - la < 0.3 or time.time() - t_ini > tope_s or fallas >= 3:
            # muy corta, se acabó el tiempo o el oído no responde: la línea queda abierta entera (seguro)
            tramos.append([max(0.0, t0 - 0.3), t1 + 0.2])
            abiertas += 1
            continue
        if revisar:
            revisar()
        trozo = mono[int(la * sr):int(lb * sr)]
        x16 = resamplear(trozo, sr) if resamplear else trozo
        try:
            r = oido.transcribir(x16, carpeta, idioma=idioma, revisar=revisar, nombre='puerta',
                                 palabras=True, pista=txt)
            oidas = [[w, la + float(s), la + float(e)] for w, s, e in (r.get('palabras') or [])]
            fallas = 0
        except Exception as e:
            if type(e).__name__ == 'Cancelado':
                raise
            oidas = []
            fallas += 1
        tr, n_enc = alinear_linea(G, tok, oidas, t0, t1, idioma)
        if n_enc < max(1, LINEA_MIN_CALCE * len(tok)):
            abiertas += 1
        enc += n_enc
        tramos.extend(tr)
    if not total:
        return {'motivo': 'sin palabras en la letra'}
    calce = enc / total
    sal = {'lineas': len(ls), 'lineas_abiertas': abiertas, 'palabras': total, 'encontradas': enc,
           'calce': round(calce, 3), 's': round(time.time() - t_ini, 1)}
    if calce < GLOBAL_MIN_CALCE:
        sal['motivo'] = 'la letra no calza palabra a palabra (%.0f %%)' % (100 * calce)
        return sal
    sal['tramos'] = [[round(a, 2), round(b, 2)] for a, b in sorted(tramos) if b > a]
    return sal


def _rms_cuadros(mono, sr):
    h = max(1, int(sr * CUADRO))
    m = len(mono) // h
    if m == 0:
        return np.zeros(0)
    x = mono[:m * h].astype(np.float64).reshape(m, h)
    return np.sqrt(np.mean(x * x, axis=1))


def _runs(mask):
    """[(ini, fin)] de los tramos True (fin excluido)."""
    if not len(mask):
        return []
    d = np.diff(np.concatenate(([0], mask.astype(np.int8), [0])))
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


INTRO_FRASE_S = 1.5        # 03-12: la primera frase de verdad tiene al menos esto de letra...
INTRO_VENTANA_S = 4.0      # ... dentro de estos segundos
INTRO_MARGEN_S = 0.3       # se abre un poco antes de la primera frase (respiración, ataque)
INTRO_MIN_S = 2.0          # intros más cortas que esto no se tocan


def _inicio_primera_frase(unidos):
    """unidos: [[a, b], ...] tramos de letra (s, ordenados; pueden encimarse) -> inicio de la primera frase, o None."""
    for i, (a, _) in enumerate(unidos):
        fin = a + INTRO_VENTANA_S
        cubierto = sum(max(0.0, min(b2, fin) - max(a2, a)) for a2, b2 in unidos[i:] if a2 < fin)
        if cubierto >= INTRO_FRASE_S:
            return float(a)
    return None


def mascara(voz, sr, tramos):
    """-> (canto por cuadro de 10 ms (bool), estadísticas). Une huecos cortos, alarga colas mientras la voz suene y
    abre lo que suene fuerte y sostenido fuera de la letra."""
    mono = voz.mean(0) if voz.ndim == 2 else voz
    return mascara_rms(_rms_cuadros(mono, sr), tramos)


def mascara_rms(rms, tramos):
    """Lo mismo que mascara() pero desde el volumen de la voz cada 10 ms (03-12, _antes_chibi_canto_fluido: la línea
    de tiempo de la chibi, linea_canto.py, rehace la misma puerta sin leer la voz entera de nuevo)."""
    rms = np.asarray(rms, dtype=np.float64)
    m = len(rms)
    canto = np.zeros(m, dtype=bool)
    if not m:
        return canto, {}
    db = 20 * np.log10(rms + 1e-9)
    act = db > max(-45.0, float(np.percentile(db, 95)) - 30)
    unidos = []
    for a, b in sorted((float(a) - PRE, float(b) + POST) for a, b in tramos):
        if unidos and a - unidos[-1][1] < PUENTE:
            unidos[-1][1] = max(unidos[-1][1], b)
        else:
            unidos.append([a, b])
    for u in unidos:
        k = int(u[1] / CUADRO)
        lim = k + int(COLA_MAX_S / CUADRO)
        while 0 <= k < min(lim, m) and act[k]:
            k += 1
        u[1] = max(u[1], k * CUADRO)
        k = int(u[0] / CUADRO)
        lim = k - int(INICIO_MAX_S / CUADRO)
        while k > max(lim, 0) and k - 1 < m and act[k - 1]:
            k -= 1
        u[0] = min(u[0], k * CUADRO)
    for a, b in unidos:
        canto[max(0, int(a / CUADRO)):max(0, min(m, int(np.ceil(b / CUADRO))))] = True
    abiertos = 0
    dentro = db[canto & act]
    if len(dentro):
        ref = float(np.median(dentro))
        fuerte = (db > ref - FUERTE_DB) & ~canto
        # 02-12: las sílabas fuertes separadas por huecos cortos (< PUENTE) cuentan juntas: la nota final de
        # "La Gata Bajo la Lluvia" venía en trozos de 0,1-0,2 s y se callaban 0,6 s de canto real
        grupos = []
        for a, b in _runs(fuerte):
            if grupos and (a - grupos[-1][1]) * CUADRO < PUENTE:
                grupos[-1][1] = b
                grupos[-1][2] += b - a
            else:
                grupos.append([a, b, b - a])
        for a, b, n in grupos:
            if n * CUADRO >= FUERTE_MIN_S:
                canto[max(0, a - 10):min(m, b + 10)] = True     # canto que la letra no trae: no se calla
                abiertos += 1
    # 03-12 (DEMON'S SHOT, el usuario: "al inicio toma un ritmo, como que parte a cantar"): la intro antes de la
    # PRIMERA FRASE queda muda. Primera frase = el primer tramo de letra desde el cual la letra ocupa al menos
    # INTRO_FRASE_S dentro de INTRO_VENTANA_S; una palabra suelta al inicio (o lo "fuerte" abierto antes) no cuenta.
    intro_s = _inicio_primera_frase(sorted([float(a), float(b)] for a, b in tramos))   # palabras tal cual, sin colas
    if intro_s is not None and intro_s - INTRO_MARGEN_S >= INTRO_MIN_S:
        k = min(m, int((intro_s - INTRO_MARGEN_S) / CUADRO))
        if canto[:k].any():
            canto[:k] = False
    fuera = ~canto
    est = {'callado_s': round(float(fuera.sum()) * CUADRO, 1), 'total_s': round(m * CUADRO, 1),
           'abiertos_fuera_letra': abiertos}
    if intro_s is not None:
        est['intro_muda_s'] = round(max(0.0, intro_s - INTRO_MARGEN_S), 2)
    if fuera.any():
        est['fuera_db'] = round(float(20 * np.log10(np.sqrt(np.mean(rms[fuera] ** 2)) + 1e-9)), 1)
    if canto.any():
        est['dentro_db'] = round(float(20 * np.log10(np.sqrt(np.mean(rms[canto] ** 2)) + 1e-9)), 1)
    return canto, est


def aplicar(voz, sr, tramos):
    """voz (c, n) -> (voz con la puerta, estadísticas). Ganancia 1 donde se canta y PISO_DB fuera, con rampas."""
    canto, est = mascara(voz, sr, tramos)
    if not len(canto) or canto.all():
        return voz, est
    g = np.where(canto, 1.0, 10 ** (PISO_DB / 20))
    k = max(1, int(round(RAMPA_S / CUADRO)))
    g = np.convolve(np.pad(g, (k, k), mode='edge'), np.ones(k) / k, mode='same')[k:-k]
    n = voz.shape[-1]
    pos = (np.arange(len(g)) + 0.5) * CUADRO * sr
    out = np.empty_like(voz)
    blq = 60 * sr                                            # de a 60 s: memoria acotada en canciones largas
    for a in range(0, n, blq):
        b = min(n, a + blq)
        gs = np.interp(np.arange(a, b, dtype=np.float64), pos, g).astype(np.float32)
        out[..., a:b] = voz[..., a:b] * gs
    return out, est
