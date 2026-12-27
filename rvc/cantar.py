"""Claudia canta: busca una canción, separa la voz de la música, cambia la voz por la de Claudia y vuelve a mezclar.

Lo usa servidor_claudia.py (endpoint POST /cantar). Todo se guarda en la carpeta canciones de la app.
"""
import copy
import gc
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata

import numpy as np
import soundfile as sf
import librosa

RVC_DIR = os.path.dirname(os.path.abspath(__file__))     # ...\rvc
CANCIONES = os.path.join(os.path.dirname(RVC_DIR), 'canciones')
TEMPORAL = os.path.join(RVC_DIR, 'tmp')       # cada canción usa aquí una carpeta propia que se borra al terminar
CACHE = os.path.join(CANCIONES, 'cache.json')
MAX_SEGUNDOS = 8 * 60 + 30          # canciones de hasta ~8 minutos
SR = 44100                          # frecuencia de trabajo para la mezcla
TROZO = 25.0                        # segundos por trozo al convertir con RVC
TONO_MIN, TONO_MAX = -6, 14

# ---------- efecto "vocaloid" (Claudia sintética, tipo voz sintetica de software) ----------
# Después de RVC: afinación dura a semitonos, resíntesis con el vocoder WORLD, formantes un poco más
# arriba, menos aire, brillo, compresión y un coro suave. Poner VOCALOID = False vuelve al sonido anterior.
VOCALOID = True
VERSION_EFECTO = 'v3-vocaloid-suave' if VOCALOID else 'v1'   # va en la clave de la caché: otra versión = se rehace
HZ_OBJETIVO = 440.0 if VOCALOID else 400.0             # altura media buscada para la voz de Claudia
VOC_FRAME_MS = 5.0                  # análisis WORLD cada 5 ms
VOC_TRANSICION_MS = 45.0            # tiempo de paso de una nota a otra (muy corto = robótico)
VOC_NOTA_MIN_MS = 90.0              # cambios de nota más cortos se tratan como vibrato/adorno y se quitan
VOC_ESCALA = True                   # ayuda a elegir nota con la escala de la canción (solo en casos dudosos)
VOC_FORMANTES = 1.05                # >1 = timbre más juvenil (1.05-1.12; más alto suena a ardilla)
VOC_MENOS_AIRE = 1.4                # exponente sobre la aperiodicidad en zonas con voz (1 = igual, 2 = mucho menos aire)
VOC_BRILLO_DB = 3.0                 # realce de agudos (sobre ~2,5 kHz)
VOC_COMPRESION = 3.0                # razón del compresor suave (1 = sin compresión)
VOC_CORO = 0.12                     # nivel del doblado/coro (0 = sin coro)
VOC_HZ_MAX = 1100.0
VOC_MEZCLA = 0.55                   # cuánto del sonido sintético (1 = solo vocoder, 0 = solo voz natural de Claudia)                 # tope de altura para que no se rompa
VOC_HILOS = max(1, min(4, (os.cpu_count() or 2) - 2))

# ---------- agudos más suaves (24-10-2026: "en los agudos el audio chilla") ----------
# Medido en Senbonzakura y Expedition 33 (pruebas_agudos\): en las notas altas (1) el estimador de altura de RVC
# (rmvpe) a veces baja una octava en notas largas y la voz se "quiebra"; (2) RVC y el efecto vocaloid suben mucho la
# energía entre 3 y 11 kHz respecto de la voz original (sibilancia/estridencia, +5 a +20 dB); (3) con "octavas", una
# voz original de altura media (~300 Hz) subía una octava entera y los agudos quedaban sobre 1000 Hz.
# "canto_suavizar_agudos": false en config.json de Claudia vuelve a como era antes. None = lo dice config.json.
SUAVIZAR_AGUDOS = None
AGUDOS_HZ_MAX = {'claudia': 880.0, 'segunda': 820.0}   # el 95 % de las notas debe quedar bajo esto al elegir la octava
# 25-10-2026: la mediana de Claudia/Segunda nunca queda bajo objetivo/TONO_PISO (Claudia 293 Hz ~ re4, Segunda 247 Hz ~ si3:
# unos 7 semitonos bajo su altura media, el borde grave de una voz femenina; más abajo los modelos suenan a hombre).
TONO_PISO = 1.5
TONO_OCTAVAS_MAX = 24               # una voz de bajo (mediana < ~146 Hz) puede subir 2 octavas
AGUDOS_MARGEN_DB = 3.0              # cuánto más brillante que la voz original se permite la voz convertida (dB)
AGUDOS_CORTE_MAX_DB = 12.0          # rebaje máximo de 3-16 kHz en un instante (de-esser)
AGUDOS_BRILLO_HZ = (450.0, 700.0)   # el realce de brillo del vocoder baja a 0 entre estas alturas
CANTO_RVC = {}                      # ajustes de RVC solo para cantar (vacío = los mismos de la voz de Claudia)
CLARIDAD_INDICE = 0.33              # "canto_claridad": true en config.json -> índice de RVC al cantar (habla: 0,66)

# ---------- segunda voz: canta sola o a dúo con Claudia (24-10-2026; licencias en LICENCIAS_MODELOS.txt) ----------
SEGUNDA_DIR = os.path.join(RVC_DIR, 'modelos', 'segunda')
SEGUNDA_MODELO = ''    # carpeta dentro de modelos\segunda; "segunda_modelo" en config.json de Claudia la cambia
HZ_SEGUNDA = 370.0                     # altura media de Segunda (algo más grave que Claudia)
SEGUNDA_FORMANTES = 1.0                # Segunda ya suena a sintetizador: sin subirle los formantes
VOCES = ('claudia', 'segunda', 'duo')
DUO_PANEO = 0.3                     # en los coros: Claudia un poco a la izquierda (-) y Segunda un poco a la derecha (+)
DUO_GANANCIA_CORO = 0.8             # en los coros cantan las dos: cada una un poco más bajo para no saturar
DUO_SILENCIO_MS = 350               # silencio que separa una frase de otra
DUO_FRASE_MIN_S = 2.0               # frases más cortas se juntan con la siguiente (no cambia de voz a cada palabra)
DUO_FRASE_MAX_S = 12.0              # frases más largas se parten en el momento más silencioso

# Canciones guardadas 24 h (24-10-2026, uso personal; antes eran temporales y se borraban al terminar):
# con "canciones_guardar_horas": 24 (config.json de Claudia) la canción queda en canciones\ con su entrada en
# cache.json, y la voz y la música ya separadas en canciones\separadas\<video>\ (así pedirla otra vez, aunque sea
# con otra voz, no vuelve a bajar ni a separar). Claudia borra lo que lleve más de 24 h sin usarse o lo más viejo si
# todo pasa de "canciones_max_gb" (canciones_guardadas.py). Con "canciones_guardar_horas": 0 vuelve a lo anterior:
# cada canción se crea en canciones\tmp y Claudia la borra apenas termina de sonar.
CANCIONES_TMP = os.path.join(CANCIONES, 'tmp')


def _cargar_guardadas():
    """canciones_guardadas.py está en la carpeta de Claudia (lo usan los dos venv); se carga por su ruta para no
    meter la carpeta de Claudia en sys.path del servidor de voz."""
    import importlib.util
    ruta = os.path.join(os.path.dirname(RVC_DIR), 'canciones_guardadas.py')
    spec = importlib.util.spec_from_file_location('canciones_guardadas', ruta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cg = _cargar_guardadas()
SEPARADAS = cg.SEPARADAS
_modulos = {}                           # letras.py y guia_letra.py (carpeta de Claudia), cargados al primer uso


def _modulo(nombre):
    """Módulo de la carpeta de Claudia cargado por su ruta (sin meter esa carpeta en sys.path del servidor)."""
    if nombre not in _modulos:
        import importlib.util
        spec = importlib.util.spec_from_file_location(nombre, os.path.join(os.path.dirname(RVC_DIR), nombre + '.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _modulos[nombre] = mod
    return _modulos[nombre]


def _letra(vid, titulo, artista='', segundos=None, archivo=None):
    """Letra con tiempos para el globo de Claudia ("canto_letra", letras.py, 24-10-2026): sin archivo, la busca en un
    hilo aparte (no demora la canción); con archivo, anota de qué video es esa canción final (Claudia la busca así)."""
    if not vid or not _config_claudia().get('canto_letra', True):
        return
    try:
        if archivo:
            _modulo('letras').anotar_archivo(archivo, vid, titulo, artista, segundos)
        else:
            _modulo('letras').en_fondo(vid, titulo, artista, segundos)
    except Exception:
        pass


def guardar_canciones():
    try:
        return cg.guardar()
    except Exception:
        return False


def _config_claudia():
    try:
        with open(os.path.join(os.path.dirname(RVC_DIR), 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def suavizar_agudos():
    if SUAVIZAR_AGUDOS is not None:                    # pruebas: lo fija el script
        return bool(SUAVIZAR_AGUDOS)
    return bool(_config_claudia().get('canto_suavizar_agudos', True))


def version_efecto(separador=None, voces='claudia'):
    """Va en la clave de la caché: con los agudos suaves es otra canción (se rehace; la voz separada se reutiliza).
    Con el separador Kim (04-11-2026) también: las hechas con htdemucs se rehacen con Kim.
    voces: '-sinronca' solo con Claudia sola (revisión 03-12: en Segunda/dúo la entrada sin ronquera no se aplica)."""
    sep = separador or separador_elegido()
    # 27-11: '-presente' (opcional "canto_voz_presente") va ANTES de '-kim': Claudia busca las de Kim con endswith
    return VERSION_EFECTO + ('-agudos' if suavizar_agudos() else '') + (cg.SUFIJO_GRITOS if altura_estable() else '') \
        + (cg.SUFIJO_LIMPIA if altura_limpia() else '') \
        + ('-sinronca' if entrada_limpia() and voces == 'claudia' else '') \
        + ('-parejos' if agudos_parejos() else '') + ('-sineco' if voz_sin_eco() else '') \
        + ('-huecos' if rellenar_huecos() else '') + ('-presente' if voz_presente() else '') \
        + (cg.SUFIJO_KIM if sep == 'kim' else '')


# ---------- altura estable en coros (04-11-2026, "CANTAR: ALTURA ESTABLE EN COROS" del LEEME) ----------
# En coros de varias voces encimadas ("So far away" de TTFAF) rmvpe salta entre la voz principal y la armonía
# (8-12 semitonos, varias veces por segundo) y RVC canta esos saltos = "chirrido". _estabilizar_altura quita las
# excursiones cortas (<= 250 ms y > 5 semitonos de la mediana de ~310 ms): si es justo una octava la dobla, si no
# mantiene la nota; salvo que harvest oiga esa misma nota en el audio (entonces es real y se respeta).
# "canto_gritos" en config.json: "auto" (por defecto) o "no" (como antes). None = lo dice config.json.
CANTO_GRITOS = None
GRITOS_LARGO_MAX = 25            # cuadros de 10 ms: excursiones más largas son notas reales
GRITOS_UMBRAL_ST = 5.0           # semitonos lejos de la mediana local para tratarla como salto
_gritos = {}                     # cuadros cambiados (para medir)


def altura_estable():
    if CANTO_GRITOS is not None:                       # pruebas: lo fija el script
        return bool(CANTO_GRITOS)
    try:
        return cg.gritos()
    except Exception:
        return True


# ---------- altura limpia: menos "gallitos" (02-12-2026, OPCIONAL, apagada; informes\Voz y audio\
# demon_shot_mejora_20261202.md) ----------
# Después de corregir octavas y estabilizar coros, en la altura que va a cantar RVC (cuadros de 10 ms).
# v2 (03-12, el usuario al escuchar: "le falta fluidez" y "el aaaaa sale bugeado"; la v1 borraba islas y aplanaba
# con la mediana las subidas reales del rap: 453 cuadros quedaban más lejos de la original y solo 95 más cerca;
# v2: 127 / 63. Gallitos/min en DEMON'S SHOT: hoy 68,7, v1 56,2, v2 53,6; partes mudas 5,0 % -> 3,9 %):
# - islas de nota < 40 ms: sin nota SOLO si están sueltas (> 50 ms de otra voz o en otra nota); si no, se quedan;
# - huecos de <= 50 ms entre notas a < 5 semitonos: se rellenan con portamento (deslizando la altura), salvo que en
#   la voz original ahí haya silencio (oclusiva p/t/k) o una consonante sorda (s/sh/f: muchos cruces por cero);
# - picos de <= 60 ms a > 2,5 st de la mediana local SOLO si entran y salen de golpe (> 1,5 st en un cuadro: un
#   deslizamiento real del rap es gradual y se respeta); se cambian por un portamento entre los bordes, con 20 ms de
#   rampa a cada lado (sin escalones);
# - techo suave (solo Claudia): el modelo se quiebra en lo muy agudo (DEMON'S SHOT: 19 % mal a 700-800 Hz, 48 % a
#   880-950, 94 % sobre 950 Hz: octava abajo, cortes, la voz se apaga = el "aaaa" que sube y se rompe); sobre
#   LIMPIA_TECHO_HZ[0] la altura se comprime de a poco y nunca pasa LIMPIA_TECHO_HZ[1].
# Notas reales, vibrato y cambios de nota que se quedan no se tocan.
# "canto_altura_limpia" en config.json (false por defecto: el usuario decide tras escuchar las muestras A/B).
CANTO_LIMPIA = None              # pruebas: True/False lo fija el script; None = lo dice config.json
LIMPIA_ISLA_MIN = 4              # cuadros de 10 ms
LIMPIA_ISLA_SOLA = 5             # isla corta a más de esto de otra voz = suelta (se quita)
LIMPIA_HUECO_MAX = 5
LIMPIA_HUECO_ST = 5.0
LIMPIA_HUECO_DB = 25.0           # hueco más de esto bajo sus bordes = silencio real (oclusiva): no se rellena
LIMPIA_HUECO_ZCR = 0.25          # cruces por cero por muestra: más = consonante sorda (s, sh, f): no se rellena
LIMPIA_PICO_ST = 2.5
LIMPIA_PICO_LARGO = 6
LIMPIA_PICO_BORDE = 1.5          # semitonos en un cuadro: así entra o sale un gallito (de golpe)
LIMPIA_PICO_AMBOS = True         # el pico debe entrar Y salir de golpe (con "o": más gallitos menos, pero aplana
#                                  sílabas reales del rap: 03-12, medido en pruebas/canto_dificil/mejora2)
LIMPIA_RAMPA = 2                 # cuadros de portamento a cada lado del pico (20 ms)
# v4 (03-12 noche, el usuario: gallitos en el final de DEMON'S SHOT, 0:12/14/16 de la muestra, y un "corte como
# gallito" en el rap): eran NOTAS REALES de 30-80 ms (cambios de 5-8 st al pasar de sílaba, la original las canta
# igual) que _estabilizar_altura (coros) y los picos de arriba cambiaban por la mediana: Claudia cantaba otra nota o
# llegaba tarde. Con la altura limpia, una excursión que es meseta (>= LIMPIA_NOTA_MIN cuadros, se mueve <=
# LIMPIA_NOTA_RANGO st) y no es una octava se respeta. Los gallitos de 1-2 cuadros y las octavas se siguen
# arreglando. 0 = como la v3.
LIMPIA_NOTA_MIN = 3              # cuadros de 10 ms
LIMPIA_NOTA_RANGO = 2.0          # semitonos que puede moverse dentro de la meseta
# Al respetar esas notas, RVC se quedaba mudo 10-20 ms justo en el salto (cortes/min 10,5 -> 15,5): un escalón de
# > LIMPIA_ESCALON_ST st entre dos cuadros con nota se convierte en un deslizamiento de 3 cuadros (30 ms, se oye
# igual de seco). 0 = sin esto.
LIMPIA_ESCALON_ST = 3.0
LIMPIA_ESCALON_ANCHO = 1         # cuadros a cada lado del escalón (1 = 30 ms en total)
# v5 (03-12 noche 2, "siguen los mismos gallitos" entre 0:12 y 0:20 de la muestra del final): ver _octava_dudosa.
LIMPIA_OCTAVA_DUDOSA = True
LIMPIA_OCTAVA_TOL = 1.5          # semitonos de tolerancia para "una octava"
LIMPIA_OCTAVA_CONTEXTO = 10      # cuadros a cada lado para ver qué octava domina
# (desde dónde se comprime, máximo) en la altura que canta. 03-12 tarde: era (720, 880); el usuario en el "aaaa":
# "a la mitad pareciera que se ahoga": a 880 Hz el modelo aún suena con aire y cae de volumen (0:14,6-15,3:
# armónicos/ruido 11 dB, peor caída -12 dB); con (660, 800): 24 dB y -2 dB (pruebas\canto_dificil\mejora2\techo.py).
LIMPIA_TECHO_HZ = {'claudia': (660.0, 800.0)}
_limpia = {}                     # cuadros cambiados (para medir)


def altura_limpia():
    if CANTO_LIMPIA is not None:
        return bool(CANTO_LIMPIA)
    return bool(_config_claudia().get('canto_altura_limpia', False))


def _octava_dudosa(f0):
    """v5 (03-12 noche 2): donde rmvpe salta entre dos octavas de la MISMA nota dentro de una frase (voz ronca o con
    gruñido: la cantante en el final de DEMON'S SHOT; rmvpe lee -1,8 / 10,2 st cuadro por cuadro), todo ese tramo
    pasa a la octava que más se oye alrededor (+-LIMPIA_OCTAVA_CONTEXTO cuadros). Antes estabilizar elegía la de la
    mediana local y RVC cantaba un "tirón" de una octava o un deslizamiento raro = el gallito que se oía."""
    f0 = np.asarray(f0, np.float64).copy()
    n = len(f0)
    v = f0 > 0
    if v.sum() < 5:
        return f0
    st = np.where(v, 12 * np.log2(np.maximum(f0, 1) / 440.0), np.nan)
    w, tol, ctx = 4, LIMPIA_OCTAVA_TOL, LIMPIA_OCTAVA_CONTEXTO
    par = np.zeros(n, bool)                     # cuadros con una "pareja" a una octava a <= w cuadros
    for k in range(1, w + 1):
        d = st[k:] - st[:-k]
        o = ~np.isnan(d) & (np.abs(np.abs(d) - 12) < tol)
        par[k:] |= o
        par[:-k] |= o
    if par.sum() < 2:
        return f0
    idx = np.flatnonzero(par)
    grupos, g0, g1 = [], idx[0], idx[0]
    for i in idx[1:]:
        if i - g1 <= 6 and v[g1:i + 1].all():
            g1 = i
        else:
            grupos.append((g0, g1 + 1))
            g0 = g1 = i
    grupos.append((g0, g1 + 1))
    cambios = 0
    for a, b in grupos:
        seg = st[a:b]
        alto, bajo = np.nanmax(seg), np.nanmin(seg)
        if alto - bajo < 12 - tol:
            continue
        c = st[max(0, a - ctx):min(n, b + ctx)]
        c = c[~np.isnan(c)]
        n_alto = int(np.sum(np.abs(c - alto) <= 2.0))
        n_bajo = int(np.sum(np.abs(c - bajo) <= 2.0))
        meta, lejos = (alto, 12) if n_alto > n_bajo else (bajo, -12)     # lejos: lo que se suma a la otra
        # un salto de octava limpio (una sola vez, con notas largas a cada lado) es real: no se toca. Sí se toca si
        # va y vuelve (>= 2 cambios) o si la otra octava es un pedacito (<= 5 cuadros) al final o inicio de la frase
        clase = [int(s > (alto + bajo) / 2) for s in seg if not np.isnan(s)]
        vueltas = int(np.sum(np.diff(clase) != 0))
        otra = np.flatnonzero(np.abs(seg - (meta - lejos)) <= 2.0 + tol)
        borde = len(otra) and len(otra) <= 5 and (a + otra[-1] + 1 >= n or not v[a + otra[-1] + 1]
                                                   or a + otra[0] == 0 or not v[a + otra[0] - 1])
        if vueltas < 2 and not borde:
            continue
        for i in range(a, b):
            if not np.isnan(st[i]) and abs(st[i] + lejos - meta) <= 2.0 + tol and abs(st[i] - meta) > 6:
                st[i] += lejos
                cambios += 1
    _limpia['octavas'] = _limpia.get('octavas', 0) + cambios
    return np.where(v, 440.0 * 2 ** (np.nan_to_num(st) / 12), 0.0)


def _es_nota_real(seg, ref, minimo):
    """v4: la excursión seg (semitonos) frente a la mediana ref ¿es una nota real? Meseta de >= minimo cuadros que se
    mueve <= LIMPIA_NOTA_RANGO st y que no está a una octava (las octavas son error de rmvpe)."""
    seg = np.asarray(seg, float)
    if not minimo or len(seg) < minimo or np.isnan(seg).any() or np.ptp(seg) > LIMPIA_NOTA_RANGO:
        return False
    dev = seg - np.asarray(ref, float)
    k = np.round(dev / 12)
    octava = (k != 0) & (np.abs(dev - 12 * k) < 2.5)
    if octava.mean() >= 0.5:
        return False
    _limpia['notas'] = _limpia.get('notas', 0) + len(seg)
    return True


def _cuadros_audio(x, n):
    """dB y cruces por cero (por muestra) de cada cuadro de 10 ms, centrado como los de rmvpe, del audio de 16 kHz
    -> (db, zcr) de largo n, o None sin audio."""
    if x is None:
        return None
    x = np.asarray(x, np.float32).ravel()
    if len(x) < 320:
        return None
    xp = np.pad(x, (160, 160 + 160 * n))
    marcos = np.lib.stride_tricks.sliding_window_view(xp, 320)[::160][:n]
    db = 10 * np.log10(np.mean(marcos.astype(np.float64) ** 2, 1) + 1e-12)
    zcr = np.mean(np.diff(np.signbit(marcos), axis=1), 1)
    return db, zcr


def _limpiar_altura(f0, x=None, tono=0, techo=None):
    """f0 (Hz, cuadros de 10 ms, 0 = sin nota) de la voz original -> f0 sin gallitos cortos (ver arriba).
    x: audio de 16 kHz que vio rmvpe (para no rellenar silencios ni consonantes); tono: semitonos que sube RVC;
    techo: (Hz desde, Hz máximo) en la altura que se canta, o None."""
    from scipy.ndimage import median_filter
    f0 = np.asarray(f0, np.float64).copy()
    n = len(f0)
    if (f0 > 0).sum() < 5:
        return f0
    aud = _cuadros_audio(x, n)

    def tramos(v):
        d = np.diff(np.concatenate([[0], v.astype(np.int8), [0]]))
        return np.flatnonzero(d == 1), np.flatnonzero(d == -1)
    cambios = 0
    ini, fin = tramos(f0 > 0)
    for k, (a, b) in enumerate(zip(ini, fin)):               # islas cortas sueltas -> sin nota
        if b - a >= LIMPIA_ISLA_MIN:
            continue
        med = float(np.median(f0[a:b]))
        vecinas = []
        if k > 0 and a - fin[k - 1] <= LIMPIA_ISLA_SOLA:
            vecinas.append(f0[fin[k - 1] - 1])
        if k + 1 < len(ini) and ini[k + 1] - b <= LIMPIA_ISLA_SOLA:
            vecinas.append(f0[ini[k + 1]])
        if not any(c > 0 and abs(12 * np.log2(med / c)) < LIMPIA_HUECO_ST for c in vecinas):
            f0[a:b] = 0
            cambios += b - a
    ini, fin = tramos(f0 > 0)
    for k in range(len(ini) - 1):                             # huecos cortos -> portamento
        a, b = fin[k], ini[k + 1]
        if not 0 < b - a <= LIMPIA_HUECO_MAX:
            continue
        s0, s1 = np.log2(f0[a - 1]), np.log2(f0[b])
        if abs(s1 - s0) * 12 >= LIMPIA_HUECO_ST:
            continue
        if aud is not None:
            db, zcr = aud
            if db[a:b].min() < min(db[a - 1], db[b]) - LIMPIA_HUECO_DB or zcr[a:b].mean() > LIMPIA_HUECO_ZCR:
                continue                                      # silencio real o consonante sorda: se respeta
        f0[a:b] = 2 ** np.linspace(s0, s1, b - a + 2)[1:-1]
        cambios += b - a
    for a, b in zip(*tramos(f0 > 0)):                         # picos cortos que entran o salen de golpe
        if b - a < 7:
            continue
        st = 12 * np.log2(f0[a:b] / 440.0)
        ref = median_filter(st, size=min(2 * LIMPIA_PICO_LARGO + 5, (b - a) | 1), mode='nearest')
        nuevo = st.copy()
        for x0, x1 in zip(*tramos(np.abs(st - ref) > LIMPIA_PICO_ST)):
            if x1 - x0 > LIMPIA_PICO_LARGO or _es_nota_real(st[x0:x1], ref[x0:x1], LIMPIA_NOTA_MIN):
                continue
            entra =x0 > 0 and abs(st[x0] - st[x0 - 1]) > LIMPIA_PICO_BORDE
            sale = x1 < len(st) and abs(st[x1] - st[x1 - 1]) > LIMPIA_PICO_BORDE
            if not ((entra and sale) if LIMPIA_PICO_AMBOS else (entra or sale)):
                continue                                      # deslizamiento gradual: es real
            p0, p1 = max(0, x0 - LIMPIA_RAMPA), min(len(st), x1 + LIMPIA_RAMPA)
            v0 = st[p0 - 1] if p0 > 0 else ref[x0]
            v1 = st[p1] if p1 < len(st) else ref[x1 - 1]
            nuevo[p0:p1] = np.linspace(v0, v1, p1 - p0 + 2)[1:-1]
            cambios += x1 - x0
        f0[a:b] = 440.0 * 2 ** (nuevo / 12)
    if LIMPIA_ESCALON_ST:                                     # v4: escalones grandes -> deslizamiento de 30 ms
        ls = np.log2(np.maximum(f0, 1.0))
        w = max(1, int(LIMPIA_ESCALON_ANCHO))
        for j in np.flatnonzero(np.abs(np.diff(ls)) * 12 > LIMPIA_ESCALON_ST) + 1:
            if j >= w + 1 and j + w < n and (f0[j - w - 1:j + w + 1] > 0).all():
                f0[j - w:j + w] = 2 ** np.linspace(ls[j - w - 1], ls[j + w], 2 * w + 2)[1:-1]
                cambios += 2 * w
    if techo:                                               # techo suave, en la altura que se canta
        desde, maximo = techo
        s = 12 * np.log2(np.maximum(f0, 1.0) / desde) + tono  # semitonos sobre "desde", ya subido el tono
        alto = (f0 > 0) & (s > 0)
        if alto.any():
            r = 12 * np.log2(maximo / desde)
            f0[alto] *= 2 ** ((r * np.tanh(s[alto] / r) - s[alto]) / 12)
            _limpia['techo'] = _limpia.get('techo', 0) + int(alto.sum())
    _limpia['cambiados'] = _limpia.get('cambiados', 0) + int(cambios)
    _limpia['cuadros'] = _limpia.get('cuadros', 0) + n
    return f0


# ---------- filtro preferido (03-12-2026, va con "canto_altura_limpia"; informe demon_shot_mejora_20261202.md) ----
# El usuario, al escuchar DEMON'S SHOT: "le falta el filtro". La prueba de dicción había elegido "natural" (sin efecto
# vocaloid) por 28,9 % contra 28,3 % de "vocoder30": 0,6 puntos, dentro del ruido de Whisper (±4-8). Con esto, si
# "natural" gana por poco (<= FILTRO_EMPATE puntos) se canta con la variante CON filtro que más se entendió.
# "canto_filtro_preferido" en config.json lo decide aparte; si no está, sigue a "canto_altura_limpia".
CANTO_FILTRO = None              # pruebas: True/False lo fija el script; None = config.json
FILTRO_EMPATE = 4.0              # puntos de dicción (%) que se aceptan perder para conservar el filtro
FILTRO_MIN = 0.30                # efecto vocaloid mínimo si la canción es difícil y sin escala (= VOC_MEZCLA_DIFICIL)


# ---------- lo que OYE Claudia (03-12-2026 noche 4, OPCIONALES y apagadas: "canto_voz_sin_eco", "canto_rellenar_huecos") ----
# El usuario, al escuchar la voz separada del final de DEMON'S SHOT: "ese es el problema, la calidad de la voz a la
# hora de la separación, se escucha mal" y "la voz se baja por la música". Medido (pruebas\canto_dificil\mejora2,
# bajones_sep.py / sep_medir.py): Kim, BS-RoFormer, Kim FT2 bleedless y becruily dan casi la misma voz (ninguno pierde
# más de 1,5 dB frente al mejor) y los bajones de la voz casi nunca caen en golpes de la música (0-7 %): el separador
# no "agacha" la voz. Lo que sí trae la voz separada es el ECO/reverb del original (el modelo sin eco le quita ~8 dB
# de cola) y eso cambia la altura que ve rmvpe en 10-14 % de los cuadros del final: con la voz sin eco Claudia hace la
# mitad de saltos > 5 semitonos en 30 ms (final 25 -> 13, trozo 12-20: 10 -> 5).
# - "canto_voz_sin_eco": después de separar, la voz pasa por el Mel-RoFormer de-reverb de anvuew (otro proceso del
#   separador, ~2 GB de video, ~6 s por minuto de canción + ~5 s de carga) SOLO para lo que entra a RVC; la música y
#   la puerta por letra no cambian. Se guarda en canciones\separadas\<video>\voz_sin_eco.flac para no rehacerla.
# - "canto_rellenar_huecos": ganancia automática por cuadro antes de RVC: donde la voz cae > 6 dB bajo su máximo de
#   ±150 ms (sin ser silencio) se sube hasta ese nivel, tope +12 dB (RVC rinde peor con voz débil).
SIN_ECO_MODELO = 'dereverb_mel_band_roformer_anvuew_sdr_19.1729.ckpt'
CANTO_VOZ_SIN_ECO = None         # pruebas: True/False; None = config.json
CANTO_RELLENAR_HUECOS = None
HUECOS_MARGEN_DB = 6.0
HUECOS_MAX_DB = 12.0
HUECOS_REF_DB = 20.0             # 03-12 noche 5: solo dentro de frases (ver _ganancia_huecos)
HUECOS_DENSIDAD = 0.5


def voz_sin_eco():
    if CANTO_VOZ_SIN_ECO is not None:
        return bool(CANTO_VOZ_SIN_ECO)
    return bool(_config_claudia().get('canto_voz_sin_eco', False))


def rellenar_huecos():
    if CANTO_RELLENAR_HUECOS is not None:
        return bool(CANTO_RELLENAR_HUECOS)
    return bool(_config_claudia().get('canto_rellenar_huecos', False))


def _ganancia_huecos(x16):
    """Ganancia por muestra (16 kHz) que rellena los bajones cortos de la voz (ver arriba). Silencio = sin cambio."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    h = 160                                    # 10 ms
    n = len(x16) // h
    if n < 10:
        return np.ones(len(x16), np.float32)
    e = 10 * np.log10((x16[:n * h].reshape(n, h).astype(np.float64) ** 2).mean(1) + 1e-10)
    ref = uniform_filter1d(maximum_filter1d(e, 31), 9)
    techo = np.percentile(e, 99)
    g = np.clip(ref - HUECOS_MARGEN_DB - e, 0.0, HUECOS_MAX_DB)
    g[(ref < techo - 35) | (e < techo - 50)] = 0.0       # silencios y respiraciones: no se tocan
    # 03-12 noche 5 (el usuario: "al inicio toma un ritmo"): solo DENTRO de frases cantadas: cerca del canto típico
    # (máximo de ±150 ms a <= HUECOS_REF_DB del techo) y con voz en al menos la mitad de ±1 s; así no se suben
    # colas de frase, golpes sueltos ni restos de la intro
    dens = uniform_filter1d((e > techo - 25).astype(np.float64), 201)
    g[(ref < techo - HUECOS_REF_DB) | (dens < HUECOS_DENSIDAD)] = 0.0
    g = uniform_filter1d(g, 3)
    return np.interp(np.arange(len(x16)), np.arange(n) * h + h / 2, 10 ** (g / 20)).astype(np.float32)


# 03-12 noche 6 (Cry For Me x Jackpot, dos cantantes; el usuario: "cantó la letra de solo 1"): el de-reverb se comía
# la voz del 2.º cantante (susurrada / con mucho efecto: 10-17 dB menos en 8-20 s y 140-168 s). Donde la voz seca
# queda mucho más baja que la separada (más de PROTEGER_DB sobre la pérdida típica, en ~300 ms, con voz fuerte),
# se vuelve a la voz separada (mezcla suave). En DEMON'S SHOT casi no actúa (solo 202-203 s).
PROTEGER_DB = 6.0
PROTEGER_RANGO_DB = 6.0           # de PROTEGER_DB a PROTEGER_DB + esto: de 0 a 100 % de la voz separada


def _proteger_voz(voz, seca):
    """-> seca, con la voz separada de vuelta donde el de-reverb se comió voz de verdad (ver arriba)."""
    from scipy.ndimage import uniform_filter1d
    n = min(voz.shape[1], seca.shape[1])
    h = SR // 100
    m = n // h
    if m < 50:
        return seca
    pk = uniform_filter1d((voz[:, :m * h].mean(0).reshape(m, h).astype(np.float64) ** 2).mean(1), 31)
    ps = uniform_filter1d((seca[:, :m * h].mean(0).reshape(m, h).astype(np.float64) ** 2).mean(1), 31)
    ek, es = 10 * np.log10(pk + 1e-12), 10 * np.log10(ps + 1e-12)
    fuerte = ek > np.percentile(ek, 99) - 25
    if not fuerte.any():
        return seca
    rel = (ek - es) - float(np.median((ek - es)[fuerte]))
    w = np.clip((rel - PROTEGER_DB) / PROTEGER_RANGO_DB, 0.0, 1.0) * fuerte
    if not w.any():
        return seca
    w = uniform_filter1d(w, 11)
    wi = np.interp(np.arange(seca.shape[1]), np.arange(m) * h + h / 2, w).astype(np.float32)
    out = seca.copy()
    out[:, :n] = seca[:, :n] * (1 - wi[:n]) + voz[:, :n] * wi[:n]
    estado['sin_eco_protegido_s'] = round(float((w > 0.5).sum()) / 100, 1)
    return out


INTRO_DEBIL_DB = 1.0              # bajo el nivel típico del canto = resto de música (antes de la letra solo pasa canto fuerte; el zumbido de Cry For Me quedaba 5-6 dB abajo con picos más altos)
INTRO_ANTES_S = 1.0               # se deja abierto este margen antes de la primera línea de la letra
INTRO_PISO_DB = -40.0


def _callar_intro_debil(voz, primera_s):
    """voz (2, n) a SR -> (voz, segundos callados): antes de primera_s - INTRO_ANTES_S calla lo que esté
    INTRO_DEBIL_DB bajo el nivel típico del canto (medido cada 10 ms con ~300 ms de promedio)."""
    from scipy.ndimage import uniform_filter1d
    fin = float(primera_s) - INTRO_ANTES_S
    h = SR // 100
    m = voz.shape[1] // h
    k = min(m, int(fin * 100))
    if k < 200:                                       # intros de menos de 2 s: nada
        return voz, 0.0
    p = (voz[:, :m * h].mean(0).reshape(m, h).astype(np.float64) ** 2).mean(1)
    e3 = 10 * np.log10(uniform_filter1d(p, 31) + 1e-12)
    techo = np.percentile(e3, 99)
    tipico = float(np.median(e3[e3 > techo - 30]))
    debil = np.zeros(m, bool)
    debil[:k] = e3[:k] < tipico - INTRO_DEBIL_DB
    if not debil.any():
        return voz, 0.0
    g = np.where(debil, 10 ** (INTRO_PISO_DB / 20), 1.0)
    g = uniform_filter1d(g, 5)                        # rampas de ~50 ms
    gi = np.interp(np.arange(voz.shape[1]), np.arange(m) * h + h / 2, g).astype(np.float32)
    return (voz * gi[None, :]).astype(np.float32), round(float(debil.sum()) / 100, 1)


def _quitar_eco(voz, carpeta, vid=None, guardar=False):
    """voz (2, n) -> sin eco (_quitar_eco_modelo), con la voz de verdad protegida (_proteger_voz)."""
    return _proteger_voz(voz, _quitar_eco_modelo(voz, carpeta, vid, guardar))


def _quitar_eco_modelo(voz, carpeta, vid=None, guardar=False):
    """voz (2, n) a SR -> la misma voz sin eco/reverb (Mel-RoFormer de-reverb en el proceso del separador).
    Con vid y guardar, se reutiliza/guarda en canciones\\separadas\\<vid>\\voz_sin_eco.flac (firma = largo + suma)."""
    firma = '%d:%.3f' % (voz.shape[1], float(np.abs(voz).sum()))
    ruta = os.path.join(_sep_dir(vid), 'voz_sin_eco.flac') if vid else None
    if ruta and os.path.isfile(ruta):
        try:
            with open(ruta + '.json', encoding='utf-8') as f:
                meta = json.load(f)
            if meta.get('firma') == firma:
                x, sr = sf.read(ruta, dtype='float32', always_2d=True)
                if sr == SR and x.shape[0] == voz.shape[1]:
                    return (x.T * float(meta.get('escala', 1.0))).astype(np.float32)
        except Exception:
            pass
    os.makedirs(carpeta, exist_ok=True)
    wav = os.path.join(carpeta, 'voz_para_sin_eco.wav')
    sf.write(wav, voz.T, SR, subtype='FLOAT')
    try:
        seca, _ = _separar_kim(wav, voz.shape[1], carpeta, modelo=SIN_ECO_MODELO, nombre='sin_eco')
    finally:
        try:
            os.remove(wav)
        except OSError:
            pass
    if ruta and guardar:
        try:
            pico = float(np.abs(seca).max()) if seca.size else 0.0
            escala = pico / 0.99 if pico > 0.99 else 1.0
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            sf.write(ruta, (seca / escala).T, SR, subtype='PCM_16')
            cg.guardar_json(ruta + '.json', {'firma': firma, 'escala': escala, 'modelo': SIN_ECO_MODELO})   # archivo seguro
        except Exception:
            pass
    return seca


# ---------- entrada sin ronquera (03-12-2026 noche 3, OPCIONAL, apagada: "canto_entrada_limpia") ----------
# El usuario en el final de DEMON'S SHOT: "le salen gallitos, como que el programa no puede cantarlo y se satura".
# Ahí la cantante canta ronca/gruñida y RVC copia esa ronquera: la voz de Claudia se apaga o se quiebra un instante.
# Con esto, ANTES de RVC la voz separada se vuelve a sintetizar con WORLD con la misma altura (rmvpe, suavizada) y
# la misma envolvente, pero sin aire ni ronquera (aperiodicidad 0 donde hay nota); las consonantes sordas quedan
# como ruido. Medido en el final (pruebas\canto_dificil\mejora2, variante v6a): huecos 3,9 -> 2,0/s, tirones 8 -> 4,
# cortes/min 16 -> 8; el "aaaa" igual. Costo: la melodía se aleja un poco más de la original (notas malas 82 -> 110
# en toda la canción) y quizá algo de dicción. Va aparte de la altura limpia: el usuario decide al escuchar.
CANTO_ENTRADA_LIMPIA = None      # pruebas: True/False; None = config.json "canto_entrada_limpia" (false)
# Agudos parejos (misma fecha, OPCIONAL, apagada: "canto_agudos_parejos"; el usuario: "los agudos se saturan"): RVC
# da +5 dB de 4-12 kHz sobre la original en casi toda la canción y hasta 45 ráfagas/s en el final (salida cruda).
# Con esto el de-esser no deja margen (AGUDOS_MARGEN_DB 3 -> 0) y el filtro no realza agudos (VOC_BRILLO_DB 3 -> 0).
# Final: ráfagas 28 -> 21/s; con la entrada sin ronquera, 17/s.
CANTO_AGUDOS_PAREJOS = None


def agudos_parejos():
    if CANTO_AGUDOS_PAREJOS is not None:
        return bool(CANTO_AGUDOS_PAREJOS)
    return bool(_config_claudia().get('canto_agudos_parejos', False))


def _margen_agudos():
    return 0.0 if agudos_parejos() else AGUDOS_MARGEN_DB


def _brillo_db():
    return 0.0 if agudos_parejos() else VOC_BRILLO_DB


def entrada_limpia():
    if CANTO_ENTRADA_LIMPIA is not None:
        return bool(CANTO_ENTRADA_LIMPIA)
    return bool(_config_claudia().get('canto_entrada_limpia', False))


def _voz_sin_ronquera(voz16, convertidor=None, lock_gpu=None):
    """voz (16 kHz, mono) -> la misma voz re-sintetizada con WORLD sin aire ni ronquera (ver arriba). Por trozos de
    20 s. La altura sale del rmvpe que ya tiene cargado RVC (si no está, pyworld dio + stonemask)."""
    import contextlib
    import pyworld
    from scipy.ndimage import median_filter
    x16 = np.asarray(voz16, np.float32)
    rm = getattr((getattr(convertidor, 'model_vc', None) or {}).get('pipe'), 'model_rmvpe', None)
    sal = np.zeros_like(x16)
    paso = 16000 * 20
    for i0 in range(0, len(x16), paso):
        _revisar()
        x = x16[i0:i0 + paso].astype(np.float64)
        if np.abs(x).max() < 1e-4 or len(x) < 3200:
            sal[i0:i0 + len(x)] = x
            continue
        t = np.arange(int(len(x) / 80) + 1) * 0.005
        if rm is not None:
            with (lock_gpu or contextlib.nullcontext()):
                f10 = np.asarray(rm.infer_from_audio(x.astype(np.float32), 0.03), float)
            f0 = np.interp(t, np.arange(len(f10)) * 0.01, f10)
            f0[np.interp(t, np.arange(len(f10)) * 0.01, (f10 > 0).astype(float)) < 0.5] = 0
        else:
            f0, _ = pyworld.dio(x, 16000, f0_floor=70.0, f0_ceil=1100.0, frame_period=5.0)
            f0 = pyworld.stonemask(x, f0, t[:len(f0)], 16000)
            t = t[:len(f0)]
        f0 = np.where(f0 > 0, median_filter(f0, 5), 0.0)
        sp = pyworld.cheaptrick(x, f0, t, 16000)
        ap = pyworld.d4c(x, f0, t, 16000)
        ap[f0 > 0] = 0.0
        y = pyworld.synthesize(f0, sp, ap, 16000, 5.0)[:len(x)]
        sal[i0:i0 + len(y)] = y
    return sal


def filtro_preferido():
    if CANTO_FILTRO is not None:
        return bool(CANTO_FILTRO)
    c = _config_claudia()
    if 'canto_filtro_preferido' in c:
        return bool(c['canto_filtro_preferido'])
    return altura_limpia()


def _preferir_filtro(dic):
    """dic de la prueba de dicción -> el mismo, o una copia con la variante CON filtro si "natural" (mezcla 0) ganó
    por <= FILTRO_EMPATE puntos. Solo entre variantes con la misma conversión de RVC (mismo índice y ajustes)."""
    if not (isinstance(dic, dict) and dic.get('elegida') and dic.get('mezcla') == 0):
        return dic
    pct = dic.get('pct') or {}
    nat = pct.get(dic['elegida'])
    if not isinstance(nat, (int, float)):
        return dic
    cand = [v for v in GUIA_VARIANTES if v['nombre'] in pct and v.get('mezcla') != 0
            and v.get('indice') == dic.get('indice') and (v.get('rvc') or None) == (dic.get('rvc') or None)]
    if not cand:
        return dic
    mejor = max(cand, key=lambda v: pct[v['nombre']])
    if nat - pct[mejor['nombre']] > FILTRO_EMPATE:
        return dic
    nuevo = dict(dic, elegida=mejor['nombre'], mezcla=mejor.get('mezcla'), filtro_preferido=dic['elegida'])
    return nuevo


def _piso_filtro(mezcla, mezcla_base):
    """Con filtro preferido, "difícil" + "sin escala clara" (DEMON'S SHOT: electrónica sin escala) ya no apaga el
    filtro entero (VOC_MEZCLA_MUY_DIFICIL = 0): queda en FILTRO_MIN (si la elegida tenía al menos eso)."""
    if not filtro_preferido() or mezcla_base <= 0:
        return mezcla
    return max(mezcla, min(FILTRO_MIN, mezcla_base))


# ---------- filtro sin eco (03-12-2026 tarde; va con "canto_altura_limpia"; clave aparte "canto_filtro_sin_eco") ----
# El usuario: "hay mucho eco del filtro". No es una reverb (no hay): la cola tras cada frase es apenas 1,6 dB más que
# sin filtro. El "eco" es una voz doblada: la voz sintética (WORLD) tiene la misma envolvente que la natural (desfase
# 0 ms) pero la forma de onda no se parece nada (0,06): sumadas suenan como dos Claudias encimadas, y además el coro
# agrega dos copias con 14 y 19 ms de retardo (izquierda/derecha). Con esto: sin coro, y bajo ~4 kHz la voz natural
# toma el timbre de la mezcla con una ganancia suave (UNA sola voz: parecido 0,91 -> 1,00); sobre ~4 kHz (brillo y
# aire del filtro, sin tono) se suma como siempre (pruebas\canto_dificil\mejora2\eco.py y sin_eco.py).
CANTO_SIN_ECO = None             # pruebas: True/False; None = config.json


def filtro_sin_eco():
    if CANTO_SIN_ECO is not None:
        return bool(CANTO_SIN_ECO)
    c = _config_claudia()
    if 'canto_filtro_sin_eco' in c:
        return bool(c['canto_filtro_sin_eco'])
    return altura_limpia()


SIN_ECO_CORTE = (3000.0, 5000.0)   # Hz: bajo esto una sola voz; sobre esto el brillo del filtro como siempre


def _mezclar_coherente(sintetica, natural, proporcion, sr=40000):
    """Como _mezclar_natural (mismo volumen y proporción), pero sin doblar la voz: magnitudes mezcladas, fase de la
    natural. Mono (n,) float32. Por tramos de 30 s (memoria acotada)."""
    a = np.asarray(sintetica, np.float32)
    a = a.mean(0) if a.ndim == 2 and a.shape[0] == 2 else (a.mean(1) if a.ndim == 2 else a)
    b = np.asarray(natural, np.float32)
    b = b.mean(0) if b.ndim == 2 and b.shape[0] == 2 else (b.mean(1) if b.ndim == 2 else b)
    n = min(len(a), len(b))
    a, b = a[:n], b[:n]
    ra, rb = float(np.sqrt((a ** 2).mean()) or 1e-6), float(np.sqrt((b ** 2).mean()) or 1e-6)
    nfft, hop = 1024, 256
    from scipy.ndimage import uniform_filter
    tramo, solape = 30 * sr, 4096
    salida = np.zeros(n, np.float32)
    for i0 in range(0, n, tramo):
        _revisar()
        a0, b0 = max(0, i0 - solape), min(n, i0 + tramo + solape)
        A = librosa.stft(a[a0:b0], n_fft=nfft, hop_length=hop)
        B = librosa.stft(b[a0:b0], n_fft=nfft, hop_length=hop) * (ra / rb)
        # bajo ~4 kHz (donde se oye la voz doblada): la natural con una ganancia suave (9 bandas x 5 cuadros) que le
        # da el timbre de la mezcla; sobre ~4 kHz (brillo/aire del filtro, sin tono): la suma de siempre
        obj = uniform_filter((proporcion * np.abs(A)) ** 2 + ((1 - proporcion) * np.abs(B)) ** 2, (9, 5))
        # 03-12 noche 11 (_antes_cry_for_me_20261203b): uniform_filter deja negativos diminutos en los silencios ->
        # sqrt = NaN y la canción entera fallaba ("Audio buffer is not finite": La Gata y Master of Puppets con Claudia sola)
        G = np.sqrt(np.maximum(obj, 0.0) / (np.maximum(uniform_filter(np.abs(B) ** 2, (9, 5)), 0.0) + 1e-12))
        alto = np.clip((librosa.fft_frequencies(sr=sr, n_fft=nfft) - SIN_ECO_CORTE[0]) /
                       (SIN_ECO_CORTE[1] - SIN_ECO_CORTE[0]), 0.0, 1.0)[:, None]
        X = (1 - alto) * (B * G) + alto * (proporcion * A + (1 - proporcion) * B)
        y = librosa.istft(X, hop_length=hop, length=b0 - a0)
        fin = min(i0 + tramo, n)
        salida[i0:fin] = y[i0 - a0:fin - a0]
    return np.nan_to_num(salida, nan=0.0, posinf=0.0, neginf=0.0)


# ---------- separador de voz y música (04-11-2026: "Kim" = Mel-Band RoFormer de Kim, elegido por el usuario) ----------
# "canto_separador" en config.json: "kim" (por defecto) o "demucs" (htdemucs, como antes). Kim corre en un proceso
# aparte (rvc\separar_kim.py con el Python de herramientas\separador_venv): ~2 GB de memoria de video mientras
# separa, se corta matando el proceso y suelta todo al terminar. Si falla (no está el venv o el modelo, sin memoria
# de video, error) se separa con htdemucs como antes y queda anotado en servidor.log.
SEPARADOR = None                    # pruebas: 'kim' | 'demucs' fija el separador; None = lo dice config.json
KIM_VENV = os.path.join(os.path.dirname(RVC_DIR), 'herramientas', 'separador_venv')
KIM_PYTHON = os.path.join(KIM_VENV, 'Scripts', 'python.exe')
KIM_MODELO = 'vocals_mel_band_roformer.ckpt'
KIM_SCRIPT = os.path.join(RVC_DIR, 'separar_kim.py')
KIM_VRAM_MIN_MB = 2300              # pico medido 2017 MB + contexto de CUDA; con menos libre = htdemucs al tiro
KIM_MAX_S = 20 * 60                 # tope por canción (una de 8 min tarda ~1 min con la tarjeta)


def separador_elegido():
    if SEPARADOR in ('kim', 'demucs'):
        return SEPARADOR
    return cg.separador()


def _log(texto):
    try:
        print('Canto: ' + texto, flush=True)           # va a rvc\servidor.log
    except UnicodeEncodeError:                         # 04-12: salida cp1252 y título en japonés: no debe botar nada
        enc = getattr(sys.stdout, 'encoding', None) or 'ascii'
        print(('Canto: ' + texto).encode(enc, 'replace').decode(enc, 'replace'), flush=True)


def modo_tono_claudia():
    """"tono_claudia" de config.json: "octavas" (predeterminado: la voz sube o baja solo 0 o ±12 semitonos, así queda
    en la misma tonalidad que la música) o "libre" (como antes del 24-10: lo que acerque más a ~440 Hz, aunque
    quede desafinada respecto de la pista, que no se mueve)."""
    try:
        with open(os.path.join(os.path.dirname(RVC_DIR), 'config.json'), encoding='utf-8') as f:
            return str(json.load(f).get('tono_claudia', 'octavas')).lower()
    except Exception:
        return 'octavas'


def limpiar_temporales():
    """Borra lo que haya quedado de canciones a medio hacer o a medio sonar (Claudia o el servidor se cayeron)."""
    for carpeta, solo_cancion in ((CANCIONES_TMP, False), (TEMPORAL, True)):
        try:
            nombres = os.listdir(carpeta)
        except OSError:
            continue
        for a in nombres:
            if solo_cancion and not a.startswith('cancion_'):
                continue                               # en rvc\tmp solo lo de canciones (cancion_*)
            ruta = os.path.join(carpeta, a)
            try:
                if os.path.isdir(ruta):
                    shutil.rmtree(ruta)
                else:
                    os.remove(ruta)
            except OSError:
                pass                                   # p. ej. la canción que está sonando ahora


for _d in (CANCIONES, TEMPORAL, CANCIONES_TMP):
    os.makedirs(_d, exist_ok=True)
if os.environ.get('CANTAR_SIN_LIMPIAR') != '1':        # pruebas que importan cantar.py con Claudia cantando
    limpiar_temporales()                               # al arrancar el servidor de voz

import imageio_ffmpeg
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
_SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# estado visible desde GET /cantar/estado
estado = {'etapa': 'inactivo', 'consulta': None, 'titulo': None, 'detalle': '', 'inicio': None, 'tiempos': {}}
_ocupado = threading.Lock()
_demucs = None


class ErrorCanto(Exception):
    """Error con mensaje entendible para el usuario (en español)."""


# ---------- cancelar de verdad (24-10-2026: "detente" mientras prepara la canción) ----------
# POST /cancelar_canto (servidor_claudia.py) llama a cancelar(): marca la bandera y mata los procesos hijos (ffmpeg).
# cantar() la revisa entre etapas y DENTRO de las largas (cada segmento de Demucs, cada trozo de RVC y del efecto
# vocaloid, cada tramo del de-esser, la descarga de yt-dlp); al verla lanza Cancelado, borra lo a medio hacer,
# libera la tarjeta de video y queda listo para el siguiente pedido.
class Cancelado(Exception):
    """El usuario canceló la canción (no es un error)."""


_cancelar = threading.Event()
_hijos = set()                      # procesos ffmpeg en curso (se matan con su árbol al cancelar)
_hijos_lock = threading.Lock()


def _revisar():
    if _cancelar.is_set():
        raise Cancelado('cancelada')


def _matar_arbol(p):
    try:
        subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True, creationflags=_SIN_VENTANA,
                       timeout=5)
    except Exception:
        pass
    try:
        p.kill()
    except Exception:
        pass


def cancelar(trabajo=None):
    """Corta la canción en preparación. trabajo: id que mandó Claudia en /cantar (si no coincide, no corta otra)."""
    if not _ocupado.locked() or estado.get('etapa') in ('listo', 'error', 'cancelado', 'inactivo'):
        return {'ok': True, 'cancelado': False, 'etapa': estado.get('etapa'), 'detalle': 'no estaba preparando nada'}
    if trabajo and estado.get('trabajo') and trabajo != estado.get('trabajo'):
        return {'ok': True, 'cancelado': False, 'etapa': estado.get('etapa'), 'detalle': 'era otra canción'}
    etapa = estado.get('etapa')
    estado['cancelado_en'] = etapa
    estado['t_cancelar'] = time.time()
    _cancelar.set()
    with _hijos_lock:
        hijos = list(_hijos)
    for p in hijos:
        _matar_arbol(p)
    return {'ok': True, 'cancelado': True, 'etapa': etapa}


_sueltos = []                       # hilos dejados al cancelar: terminan solos en pocos s; el siguiente pedido los espera


def _cortable(f, *a, **k):
    """Corre f (trabajo largo SOLO de procesador: efecto vocaloid, mezcla) en otro hilo y espera revisando la bandera
    cada 0,1 s: al cancelar responde al tiro y deja que ese hilo termine solo (su trabajo revisa la bandera por trozos,
    así que suelta en pocos segundos). Nunca se usa para lo que ocupa la tarjeta de video."""
    _revisar()
    caja = {}

    def correr():
        try:
            caja['r'] = f(*a, **k)
        except BaseException as e:
            caja['e'] = e
    h = threading.Thread(target=correr, name='canto_cortable', daemon=True)
    h.start()
    while h.is_alive():
        h.join(0.1)
        if _cancelar.is_set() and h.is_alive():
            _sueltos.append(h)
            raise Cancelado('cancelada')
    if 'e' in caja:
        raise caja['e']
    return caja['r']


def _esperar_sueltos(maximo=20.0):
    fin = time.time() + maximo
    while _sueltos:
        _sueltos[0].join(max(0.0, fin - time.time()))
        _sueltos.pop(0)


def _etapa(nombre, detalle=''):
    _revisar()
    estado['etapa'] = nombre
    estado['detalle'] = detalle


def _clave(consulta):
    t = unicodedata.normalize('NFKD', consulta.lower()).encode('ascii', 'ignore').decode()
    return ' '.join(re.findall(r'[a-z0-9]+', t))


def _nombre_seguro(texto):
    t = unicodedata.normalize('NFKD', texto).encode('ascii', 'ignore').decode()
    t = re.sub(r'[^A-Za-z0-9 ]+', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip()[:80].strip()
    return t or 'cancion'


def _leer_cache():
    return cg.leer_json(CACHE)


def _guardar_cache(datos):
    cg.guardar_json(CACHE, datos)        # temporal propio de este proceso (Claudia también poda cache.json)


# ---------- voz y música ya separadas (canciones\separadas\<video>\), para no rehacer lo más lento ----------
def _sep_dir(vid):
    return os.path.join(SEPARADAS, re.sub(r'[^A-Za-z0-9_-]', '_', vid))


def guardar_separadas(vid, titulo, voz, musica, separador=None):
    """FLAC de 16 bits (sin pérdida a esa resolución; ~25 MB por pista de 4 min). Se escala para no recortar
    picos sobre 1 y la escala queda en info.json, con qué separador se hizo ("separador": kim | demucs)."""
    d = _sep_dir(vid)
    try:
        os.makedirs(d, exist_ok=True)
        info = {'id': vid, 'titulo': titulo, 'creada': time.time(),
                'separador': separador or estado.get('separador') or 'demucs'}
        for nombre, x in (('voz', voz), ('musica', musica)):
            pico = float(np.abs(x).max()) if x.size else 0.0
            escala = pico / 0.99 if pico > 0.99 else 1.0
            sf.write(os.path.join(d, nombre + '.flac'), (x / escala).T.astype(np.float32), SR, subtype='PCM_16')
            info['escala_' + nombre] = escala
        with open(os.path.join(d, 'info.json'), 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False)
    except Exception:
        shutil.rmtree(d, ignore_errors=True)           # a medias no sirve: que no quede


def leer_separadas(vid):
    """(voz, musica, titulo) si están guardadas; si no, None."""
    d = _sep_dir(vid)
    try:
        with open(os.path.join(d, 'info.json'), encoding='utf-8') as f:
            info = json.load(f)
        cg.renovar(d)                                  # se usó: cuenta de nuevo el plazo
        sal = []
        for nombre in ('voz', 'musica'):
            x, sr = sf.read(os.path.join(d, nombre + '.flac'), dtype='float32', always_2d=True)
            if sr != SR:
                return None
            sal.append((x.T * float(info.get('escala_' + nombre, 1.0))).astype(np.float32))
        return sal[0], sal[1], info.get('titulo')
    except Exception:
        return None


def separador_de(vid):
    """Con qué separador se guardó la voz de ese video: 'kim' | 'demucs' (sin marca = de antes del 04-11 = demucs)."""
    info = cg.leer_json(os.path.join(_sep_dir(vid), 'info.json'))
    return info.get('separador') or 'demucs' if info else None


def separada_vieja(vid):
    """True si está guardada con htdemucs y ahora toca Kim: se rehace la separación (bajando de nuevo el audio)."""
    s = separador_de(vid)
    return s is not None and separador_elegido() == 'kim' and s != 'kim'


def _separar_video(vid, titulo, carpeta, guardar, vieja=None, tiempos=None):
    """Baja el audio y lo separa -> (voz, musica, separador usado). vieja = (voz, musica, titulo) separada con
    htdemucs: si no se puede bajar de nuevo (sin internet), se usa esa y se anota. tiempos: anota descarga y
    separacion (s)."""
    tiempos = {} if tiempos is None else tiempos
    t = time.time()
    try:
        ruta = bajar(vid, carpeta)
    except ErrorCanto as e:
        if vieja is None:
            raise
        _log('no pude bajar de nuevo "%s" para separarla con Kim (%s): uso la separación vieja' % (titulo, e))
        tiempos['descarga'], tiempos['separacion'] = round(time.time() - t, 1), 0.0
        return vieja[0], vieja[1], 'demucs'
    tiempos['descarga'] = round(time.time() - t, 1)
    t = time.time()
    voz, musica = separar(ruta, carpeta)
    tiempos['separacion'] = round(time.time() - t, 1)
    usado = estado.get('separador') or 'demucs'
    try:
        os.remove(ruta)                                  # el audio bajado ya no hace falta
    except OSError:
        pass
    if guardar:
        guardar_separadas(vid, titulo, voz, musica, usado)   # completa: sirve aunque la cancelen después
    return voz, musica, usado


def medir_voz(voz, musica):
    """¿Tiene voz la canción? (25-10-2026: "Simon, The Divergent Star" de Expedition 33 es instrumental y Claudia
    "cantaba" casi silencio). Sobre lo que separó Demucs, en cuadros de 0,1 s: energía de la voz / total y fracción
    de cuadros donde la voz no está más de 6 dB bajo la música. Medido en canciones\\separadas: instrumental 0,015 y
    0,007; con voz (Blackened, Tren al Sur, Clea, Renoir...) desde 0,098 y 0,17."""
    v = np.asarray(voz, dtype=np.float32)
    m = np.asarray(musica, dtype=np.float32)
    v = v.mean(0) if v.ndim > 1 else v
    m = m.mean(0) if m.ndim > 1 else m
    hop = SR // 10
    k = min(len(v), len(m)) // hop
    if k < 10:
        return {'energia': 1.0, 'activa': 1.0, 'instrumental': False}
    rv = np.sqrt((v[:k * hop].reshape(k, hop) ** 2).mean(1) + 1e-12)
    rm = np.sqrt((m[:k * hop].reshape(k, hop) ** 2).mean(1) + 1e-12)
    energia = float((rv ** 2).sum() / ((rv ** 2).sum() + (rm ** 2).sum()))
    activa = float(((rv > 0.5 * rm) & (rv > 0.01)).mean())
    return {'energia': round(energia, 4), 'activa': round(activa, 4),
            'instrumental': bool(energia < 0.03 and activa < 0.04)}


def error_instrumental(consulta, titulo, artista=''):
    """ErrorCanto "Esa es instrumental..." con .sugerencia = un tema CON voz de la misma obra (si se conoce)."""
    import buscar_cancion
    obra = buscar_cancion.obra_de(' '.join((consulta or '', titulo or '', artista or '')))[0]
    alt = buscar_cancion.cantada_de(obra, (consulta, titulo)) if obra else None
    if not alt:
        return ErrorCanto('Esa es instrumental, no tiene letra para cantar. Pídeme una canción que tenga voz.')
    e = ErrorCanto('Esa es instrumental, no tiene letra para cantar. ¿Quieres %s, de %s?' % (
        alt['titulo'], buscar_cancion.OBRAS[obra]['nombre']))
    e.sugerencia = {'titulo': alt['titulo'], 'artista': '', 'consulta': alt['consulta'], 'instrumental': True}
    return e


def _anotar_indice(consulta, vid, titulo, artista='', segundos=None):
    try:
        ind = cg.leer_json(cg.INDICE)
        ind[_clave(consulta)] = {'id': vid, 'titulo': titulo, 't': time.time(), 'artista': artista,
                                 'segundos': segundos}
        cg.guardar_json(cg.INDICE, ind)
    except Exception:
        pass


def _ffmpeg(args):
    _revisar()
    p = subprocess.Popen([FFMPEG, '-hide_banner', '-loglevel', 'error', '-y'] + args, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=_SIN_VENTANA)
    with _hijos_lock:
        _hijos.add(p)
    try:
        err = b''
        while True:
            try:
                err = p.communicate(timeout=0.25)[1] or b''
                break
            except subprocess.TimeoutExpired:
                if _cancelar.is_set():          # cancelar() ya lo mató; por si acaso
                    _matar_arbol(p)
    finally:
        with _hijos_lock:
            _hijos.discard(p)
    _revisar()
    if p.returncode != 0:
        raise ErrorCanto('No pude procesar el audio (ffmpeg): ' + err.decode(errors='ignore')[-300:])


# ---------- 1. buscar y descargar ----------
_YDL_BASE = {'quiet': True, 'no_warnings': True, 'noplaylist': True, 'socket_timeout': 30, 'retries': 3}


def buscar_y_bajar(consulta, carpeta):
    vid, titulo = buscar(consulta)
    return bajar(vid, carpeta), titulo, vid


def buscar(consulta):
    """Busca (sin bajar nada) -> (id del video, título). Solo CANCIONES (24-10-2026): la elección está en
    buscar_cancion.py (YouTube Music, descarta tutoriales/guías/gameplay...). Si no hay una canción clara, ErrorCanto
    con .sugerencia = {'titulo', 'artista', 'consulta'} (Claudia pregunta "¿Te sirve Y?")."""
    import buscar_cancion
    _etapa('buscando', consulta)
    try:
        r = buscar_cancion.elegir(consulta, revisar=_revisar)
    except Cancelado:
        raise
    except Exception as e:
        _revisar()
        raise ErrorCanto('No pude buscar la canción en internet. ¿Hay conexión? (%s)' % str(e)[:150])
    _revisar()
    if not r or r.get('nada'):
        raise ErrorCanto('No encontré una canción de "%s". Dime el nombre exacto de la canción.' % consulta)
    titulo, artista = r['titulo_limpio'], r.get('artista_limpio') or ''
    if not r.get('seguro'):
        e = ErrorCanto('No encontré una canción clara de "%s". ¿Te sirve "%s"%s?' % (
            consulta, titulo, ' de ' + artista if artista else ''))
        e.sugerencia = {'titulo': titulo, 'artista': artista, 'consulta': buscar_cancion.consulta_de(r)}
        raise e
    estado['titulo'] = titulo
    estado['artista'] = {'trabajo': estado.get('trabajo'), 'nombre': artista}   # de ESTE pedido (Claudia lo compara)
    estado['segundos_video'] = r.get('segundos')       # para buscar la letra (letras.py)
    return r['id'], titulo


DESCARGA_INTENTOS = 3                   # 1 normal + 2 reintentos si YouTube niega la descarga (403 y parecidos)
DESCARGA_PAUSA_S = 2.0
# 2.º y 3.er intento: (clientes de YouTube o None = los de siempre, formato). Medido el 27-11 con yt-dlp 2026.10.21
# sobre E0ozmU9cJDg: los de siempre dan bestaudio (251) y m4a (140) bien; "android" da el 18 (mp4 360p con audio,
# ffmpeg lo separa igual); tv, web_safari, ios, mweb, android_vr, web_music, tv_simply y web_embedded FALLAN.
DESCARGA_VARIANTES = ((None, 'bestaudio[ext=m4a]/bestaudio/best'), (('android',), 'bestaudio/best'))
_REINTENTABLES = ('403', 'forbidden', 'unable to download video data', 'http error 429', 'timed out',
                  'connection reset', 'remote end closed', 'incompleteread', 'fragment')


def _reintentable(e):
    """¿Vale la pena reintentar la descarga? Sí con 403/429/cortes de red; no con "video no disponible", privado,
    sin internet de verdad, etc. (esos fallan igual al reintentar)."""
    t = str(e).lower()
    if 'unavailable' in t or 'private' in t or 'not available' in t or 'copyright' in t:
        return False
    return any(k in t for k in _REINTENTABLES)


def bajar(vid, carpeta):
    """Baja el audio del video a `carpeta` -> ruta del archivo."""
    import yt_dlp
    _etapa('descargando', estado.get('titulo') or vid)
    base = dict(_YDL_BASE, ffmpeg_location=FFMPEG)
    destino = os.path.join(carpeta, vid + '.%(ext)s')

    def avance(_d):                      # yt-dlp lo llama a cada trozo bajado: así se corta a la mitad
        if _cancelar.is_set():
            raise yt_dlp.utils.DownloadCancelled('cancelada')
    # 27-11 (Master of Puppets, _antes_master_puppets): YouTube a veces da "HTTP Error 403: Forbidden" al bajar el
    # audio y el MISMO video bajó bien 40 s después. Se reintenta (máx. DESCARGA_INTENTOS) con una pausa corta y,
    # desde el 2.º intento, con otros clientes de YouTube (otra dirección de descarga). Otros errores: como antes.
    ruta, ultimo = None, None
    for intento in range(DESCARGA_INTENTOS):
        opciones = dict(base, format='bestaudio/best', outtmpl=destino, progress_hooks=[avance])
        if intento:
            clientes, formato = DESCARGA_VARIANTES[min(intento, len(DESCARGA_VARIANTES)) - 1]
            opciones['format'] = formato
            if clientes:
                opciones['extractor_args'] = {'youtube': {'player_client': list(clientes)}}
        try:
            with yt_dlp.YoutubeDL(opciones) as ydl:
                info = ydl.extract_info('https://www.youtube.com/watch?v=' + vid, download=True)
                ruta = ydl.prepare_filename(info)
            break
        except BaseException as e:
            _revisar()
            if not isinstance(e, Exception):
                raise
            ultimo = e
            if not _reintentable(e) or intento == DESCARGA_INTENTOS - 1:
                raise ErrorCanto('No pude descargar la canción (%s)' % str(e)[:150])
            _log('descarga con error (%s): reintento %d de %d' % (str(e)[:90], intento + 1, DESCARGA_INTENTOS - 1))
            for f in os.listdir(carpeta):        # restos a medio bajar del intento fallido
                if f.startswith(vid + '.'):
                    try:
                        os.remove(os.path.join(carpeta, f))
                    except OSError:
                        pass
            for _ in range(int(DESCARGA_PAUSA_S * 10)):
                _revisar()
                time.sleep(0.1)
    if ruta is None:                             # (no debería pasar: el último intento lanza ErrorCanto)
        raise ErrorCanto('No pude descargar la canción (%s)' % str(ultimo)[:150])
    _revisar()
    if not os.path.exists(ruta):
        cands = [f for f in os.listdir(carpeta) if f.startswith(vid + '.') and not f.endswith('.part')]
        if not cands:
            raise ErrorCanto('La descarga terminó pero no encuentro el archivo.')
        ruta = os.path.join(carpeta, cands[0])
    return ruta


# ---------- 2. separar voz y música ----------
def _vram_libre_mb():
    """Memoria de video libre (MB) tras soltar la caché de este proceso; None si no se sabe."""
    try:
        import torch
        if not torch.cuda.is_available():
            return 0
        torch.cuda.empty_cache()
        return torch.cuda.mem_get_info()[0] / 2 ** 20
    except Exception:
        return None


_kim_precalentado = [0.0]


def precalentar_kim():
    """Lee el modelo de Kim (~0,9 GB en el disco D:, que es lento) a la memoria de Windows en segundo plano mientras
    se busca y baja la canción: así el proceso del separador lo carga en pocos segundos. Solo disco."""
    if separador_elegido() != 'kim' or time.time() - _kim_precalentado[0] < 600:
        return
    _kim_precalentado[0] = time.time()

    def leer():
        try:
            with open(os.path.join(KIM_VENV, 'modelos', KIM_MODELO), 'rb') as f:
                while f.read(8 * 2 ** 20):
                    if _cancelar.is_set():
                        return
        except Exception:
            pass
    threading.Thread(target=leer, name='canto_kim_disco', daemon=True).start()


def _separar_kim(wav, n, carpeta, modelo=None, nombre='kim'):
    """Corre rvc\\separar_kim.py en otro proceso (cancelable) -> (voz, musica) (2, n) a SR. Error = excepción."""
    if not os.path.isfile(KIM_PYTHON):
        raise RuntimeError('no está el separador (herramientas\\separador_venv)')
    if not os.path.isfile(os.path.join(KIM_VENV, 'modelos', modelo or KIM_MODELO)):
        raise RuntimeError('falta el modelo %s' % (modelo or KIM_MODELO))
    libre = _vram_libre_mb()
    if libre is not None and libre < KIM_VRAM_MIN_MB:
        raise RuntimeError('poca memoria de video libre (%d MB)' % libre)
    salida = os.path.join(carpeta, nombre)
    shutil.rmtree(salida, ignore_errors=True)
    os.makedirs(salida, exist_ok=True)
    registro = os.path.join(carpeta, nombre + '.log')
    tmp = os.path.join(os.path.dirname(RVC_DIR), 'tmp')
    env = dict(os.environ, TMP=tmp, TEMP=tmp, PYTHONIOENCODING='utf-8')
    env.pop('PYTHONPATH', None)
    env.pop('PYTHONHOME', None)
    _revisar()
    with open(registro, 'wb') as reg:
        p = subprocess.Popen([KIM_PYTHON, '-B', KIM_SCRIPT, wav, salida, '--modelo', modelo or KIM_MODELO],
                             stdin=subprocess.DEVNULL, stdout=reg, stderr=subprocess.STDOUT, env=env,
                             cwd=RVC_DIR, creationflags=_SIN_VENTANA)
        with _hijos_lock:
            _hijos.add(p)
        try:
            fin = time.time() + KIM_MAX_S
            while p.poll() is None:
                try:
                    p.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
                if _cancelar.is_set():          # cancelar() ya lo mató; por si acaso
                    _matar_arbol(p)
                    p.wait(timeout=10)
                    raise Cancelado('cancelada')
                if time.time() > fin:
                    _matar_arbol(p)
                    raise RuntimeError('tardó más de %d min' % (KIM_MAX_S // 60))
        finally:
            with _hijos_lock:
                _hijos.discard(p)
    _revisar()
    if p.returncode != 0:
        try:
            with open(registro, encoding='utf-8', errors='ignore') as f:
                cola = [x for x in f.read().splitlines() if x.strip()]
        except OSError:
            cola = []
        motivo = next((x.split('ERROR_SEPARADOR', 1)[1].strip() for x in reversed(cola) if 'ERROR_SEPARADOR' in x),
                      (cola[-1] if cola else 'sin detalle'))
        if p.returncode == 3:
            motivo = 'sin memoria de video (%s)' % motivo[:120]
        raise RuntimeError('salió con %s: %s' % (p.returncode, motivo[:250]))
    try:
        with open(os.path.join(salida, 'resultado.json'), encoding='utf-8') as f:
            estado[nombre] = json.load(f)                 # tiempos de carga y de separación (servidor.log / pruebas)
    except Exception:
        estado[nombre] = {}
    sal = []
    for nombre in ('voz', 'musica'):
        x, sr = sf.read(os.path.join(salida, nombre + '.wav'), dtype='float32', always_2d=True)
        x = x.T
        if x.shape[0] == 1:
            x = np.repeat(x, 2, axis=0)
        x = x[:2]
        if sr != SR:
            x = librosa.resample(x, orig_sr=sr, target_sr=SR).astype(np.float32)
        if x.shape[1] < n:
            x = np.pad(x, ((0, 0), (0, n - x.shape[1])))
        sal.append(np.ascontiguousarray(x[:, :n], dtype=np.float32))
    shutil.rmtree(salida, ignore_errors=True)
    if not np.isfinite(sal[0]).all() or not np.isfinite(sal[1]).all():
        raise RuntimeError('la separación trae valores inválidos')
    return sal[0], sal[1]


def separar(ruta, carpeta=TEMPORAL, separador=None):
    """-> (voz, musica) (2, n) a SR. Separador: el de "canto_separador" (Kim por defecto); si Kim falla, htdemucs.
    Cuál se usó queda en estado['separador'] (y por qué no Kim en estado['separador_error'])."""
    global _demucs
    _etapa('separando', 'separando la voz de la música')
    os.makedirs(carpeta, exist_ok=True)       # la limpieza de Claudia borra carpetas vacías: asegurarla
    wav_tmp = os.path.join(carpeta, 'mezcla.wav')
    _ffmpeg(['-i', ruta, '-vn', '-ac', '2', '-ar', str(SR), '-c:a', 'pcm_f32le', '-f', 'wav', wav_tmp])
    mezcla, _ = sf.read(wav_tmp, dtype='float32', always_2d=True)       # (n, 2)
    _revisar()
    if mezcla.shape[0] < SR * 5:
        os.remove(wav_tmp)
        raise ErrorCanto('El audio descargado es demasiado corto.')
    sep = separador or separador_elegido()
    estado['separador'], estado['separador_error'] = 'demucs', None
    if sep == 'kim':
        t = time.time()
        try:
            voz, musica = _separar_kim(wav_tmp, mezcla.shape[0], carpeta)
            estado['separador'] = 'kim'
            k = estado.get('kim') or {}
            _log('separada con Kim en %.1f s (carga %s s, separar %s s, %s s de audio)' % (
                time.time() - t, k.get('carga_s'), k.get('separar_s'), k.get('audio_s')))
            return voz, musica
        except Cancelado:
            raise
        except Exception as e:
            _revisar()
            estado['separador_error'] = str(e)[:250]
            _log('el separador Kim falló (%s): sigo con htdemucs como antes' % str(e)[:250])
        finally:
            try:
                os.remove(wav_tmp)
            except OSError:
                pass
    else:
        os.remove(wav_tmp)
    import torch
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    if _demucs is None:
        _demucs = get_model('htdemucs')
    modelo = _demucs
    disp = 'cuda' if torch.cuda.is_available() else 'cpu'
    x = torch.from_numpy(mezcla.T.copy())
    ref = x.mean(0)
    media, desv = ref.mean(), ref.std() + 1e-8
    x = (x - media) / desv
    try:
        modelo.to(disp)
        with torch.no_grad():
            # callback: Demucs lo llama en cada segmento (~8 s de audio): ahí se revisa si cancelaron
            fuentes = apply_model(modelo, x[None], device=disp, shifts=1, split=True, overlap=0.25,
                                  callback=lambda _info: _revisar())[0]
    except torch.cuda.OutOfMemoryError:
        raise ErrorCanto('La tarjeta de video se quedó sin memoria al separar la voz; cierra juegos o programas pesados y reintenta.')
    finally:
        modelo.to('cpu')                       # libera la tarjeta para la voz de Claudia
        torch.cuda.empty_cache()
    fuentes = fuentes * desv + media
    i_voz = modelo.sources.index('vocals')
    voz = fuentes[i_voz].numpy()               # (2, n)
    musica = (fuentes.sum(0) - fuentes[i_voz]).numpy()
    del fuentes, x
    gc.collect()
    return voz, musica


# ---------- 3. tono y conversión ----------
_altura = {}          # mediana y percentil 95 (Hz) de la última voz medida con calcular_tono


def elegir_tono(hz, objetivo, quien='claudia'):
    """Como tono_en_clave (solo octavas: la voz queda en la tonalidad de la música), pero mirando también las notas
    más altas: si con esa octava el 95 % de las notas pasa de AGUDOS_HZ_MAX (fuera del rango cómodo del modelo, ahí
    chilla), se baja una octava, SOLO si la mediana sigue en el rango de la cantante (>= objetivo/TONO_PISO).
    25-10-2026 ("para las dos voces da lo mismo que sean hombres, que los canten con su voz"): las dos voces nunca
    quedan cantando en rango de hombre. Antes el piso era objetivo/2,2 (Claudia 200 Hz, Segunda 168 Hz): "Tren al sur"
    (mediana 226 Hz, p95 529 Hz por unos pocos gritos) bajaba de +12 a 0 y las dos cantaban como Jorge González.
    Los agudos altos que quedan los atienden _corregir_octavas, el de-esser y VOC_HZ_MAX."""
    tono = tono_en_clave(hz, objetivo)
    if not hz:
        return tono
    piso = objetivo / TONO_PISO
    if suavizar_agudos():
        p95 = _altura.get('p95') if _altura.get('mediana') == hz else None
        tope = AGUDOS_HZ_MAX.get(quien, 880.0)
        while p95 and tono > -12 and p95 * 2 ** (tono / 12) > tope and hz * 2 ** ((tono - 12) / 12) >= piso:
            tono -= 12
    while tono < TONO_OCTAVAS_MAX and hz * 2 ** (tono / 12) < piso:
        tono += 12          # voz muy grave (bajo): hasta 2 octavas arriba, siempre en la tonalidad de la pista
    return tono


def _corregir_octavas(x, f0, sr=16000, f0_max=1100.0):
    """rmvpe a veces da la mitad de la altura real en notas altas y largas (la voz convertida baja una octava a mitad
    de la nota y suena quebrada). Prueba de subarmónicos sobre el audio de entrada: si en f0, 3·f0 y 5·f0 casi no hay
    energía pero en 2·f0, 4·f0 y 6·f0 sí, la nota real es 2·f0."""
    import pyworld
    f0 = np.asarray(f0, dtype=np.float64).copy()
    x = np.asarray(x, dtype=np.float32)
    try:
        S = np.abs(librosa.stft(x, n_fft=2048, hop_length=160, center=True))
    except Exception:
        return f0
    n = min(S.shape[1], len(f0))
    cand = np.flatnonzero((f0[:n] > 80) & (f0[:n] * 2 <= f0_max))
    _octavas['con_voz'] = _octavas.get('con_voz', 0) + int((f0[:n] > 0).sum())
    if len(cand) < 5:
        return f0
    paso = sr / 2048.0
    nb = S.shape[0]

    def amp(mult):
        b = np.rint(mult * f0[cand] / paso).astype(int)
        return np.max(np.stack([S[np.clip(b + d, 0, nb - 1), cand] for d in (-1, 0, 1)]), axis=0)
    razon = np.full(n, np.nan)
    razon[cand] = (amp(1) + amp(3) + amp(5)) / (amp(2) + amp(4) + amp(6) + 1e-9)
    # tramos de altura estable (notas): se decide por nota, no por cuadro
    m = np.where(f0[:n] > 80, 12 * np.log2(np.maximum(f0[:n], 1.0) / 440.0), np.nan)
    corte = np.flatnonzero(~(np.abs(np.diff(m)) < 0.7)) + 1          # cambia de nota o hay silencio
    for a, b in zip(np.concatenate([[0], corte]), np.concatenate([corte, [n]])):
        if b - a < 5 or np.isnan(m[a]) or not np.nanmedian(razon[a:b]) < 0.35:
            continue
        med = float(np.median(f0[a:b]))
        if med * 2 > f0_max:
            continue
        # segunda opinión (harvest, solo en esta nota): ¿la altura real está una octava más arriba?
        i0, i1 = max(0, a * 160 - 1600), min(len(x), b * 160 + 1600)
        h, _ = pyworld.harvest(x[i0:i1].astype(np.float64), sr, f0_floor=80.0, f0_ceil=1400.0, frame_period=10.0)
        h = h[(a * 160 - i0) // 160:][:b - a]
        hv = h[h > 0]
        if len(hv) >= 3 and np.mean(np.abs(12 * np.log2(hv / (2 * med))) < 1.0) > 0.5:
            f0[a:b] *= 2.0
            _octavas['corregidas'] = _octavas.get('corregidas', 0) + int(b - a)
    return f0


_octavas = {}         # cuadros corregidos (para medir)


def _estabilizar_altura(x, f0, largo_max=None, umbral=None, notas=0):
    """Altura estable en coros (04-11-2026; probado en tmp\\gritos\\g11_rvc_tramo.py, variante estab_h, aprobada por
    el usuario al escuchar). x: audio 16 kHz que ve rmvpe; f0: su altura (cuadros de 10 ms). Devuelve f0 corregida.
    notas (v4 de la altura limpia, 03-12): mesetas de >= notas cuadros que no son octava se respetan (0 = como antes)."""
    import pyworld
    from scipy.ndimage import median_filter
    largo_max = GRITOS_LARGO_MAX if largo_max is None else largo_max
    umbral = GRITOS_UMBRAL_ST if umbral is None else umbral
    f0 = np.asarray(f0, np.float64).copy()
    v = f0 > 0
    if v.sum() < 5:
        return f0
    st = np.where(v, 12 * np.log2(np.maximum(f0, 1) / 440.0), np.nan)
    idx = np.arange(len(f0))
    # tramos con voz, uniendo huecos de <= 3 cuadros
    d = np.diff(np.concatenate([[0], v.astype(np.int8), [0]]))
    runs = []
    for a, b in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
        if runs and a - runs[-1][1] <= 3:
            runs[-1][1] = b
        else:
            runs.append([a, b])
    cambiados = 0
    for a, b in runs:
        if b - a < 5:
            continue
        sv = v[a:b]
        s = np.interp(idx[a:b], idx[a:b][sv], st[a:b][sv])
        ref = median_filter(s, size=min(31, (b - a) | 1), mode='nearest')
        lejos = np.abs(s - ref) > umbral
        dd = np.diff(np.concatenate([[0], lejos.astype(np.int8), [0]]))
        for x0, x1 in zip(np.flatnonzero(dd == 1), np.flatnonzero(dd == -1)):
            if x1 - x0 > largo_max:
                continue
            if notas and _es_nota_real(st[a + x0:a + x1], ref[x0:x1], notas):
                continue               # v4: meseta que no es octava = nota real (cambio de sílaba)
            if x is not None:          # segunda opinión: si harvest oye esa misma nota en el audio, es real
                g0, g1 = a + x0, a + x1
                i0, i1 = max(0, g0 * 160 - 800), min(len(x), g1 * 160 + 800)
                if i1 - i0 > 320:
                    hh, _ = pyworld.harvest(np.asarray(x[i0:i1], np.float64), 16000, f0_floor=80.0, f0_ceil=1400.0,
                                            frame_period=10.0)
                    hh = hh[(g0 * 160 - i0) // 160:][:g1 - g0]
                    rr = st[g0:g1][:len(hh)]
                    hh = hh[:len(rr)]
                    okh = (hh > 0) & ~np.isnan(rr)
                    if okh.sum() and np.sum(np.abs(12 * np.log2(np.maximum(hh[okh], 1) / 440.0) - rr[okh]) < 1.0) \
                            >= 0.5 * (g1 - g0):
                        continue
            dev = s[x0:x1] - ref[x0:x1]
            k = np.round(dev / 12)
            ok = (k != 0) & (np.abs(dev - 12 * k) < 2.5)
            s[x0:x1] = np.where(ok, s[x0:x1] - 12 * k, ref[x0:x1])
            cambiados += int(sv[x0:x1].sum())
        f0[a:b] = np.where(sv, 440.0 * 2 ** (s / 12), 0.0)
    _gritos['cambiados'] = _gritos.get('cambiados', 0) + cambiados
    _gritos['con_voz'] = _gritos.get('con_voz', 0) + int(v.sum())
    return f0


def calcular_tono(voz16):
    import pyworld
    x = voz16.astype(np.float64)
    f0, t = pyworld.dio(x, 16000, f0_floor=70.0, f0_ceil=1100.0, frame_period=10.0)
    rms = librosa.feature.rms(y=voz16, frame_length=640, hop_length=160, center=True)[0]
    n = min(len(f0), len(rms))
    f0, rms = f0[:n], rms[:n]
    umbral = max(np.percentile(rms, 95) * 0.15, 1e-4)
    con_voz = f0[(f0 > 0) & (rms > umbral)]
    if len(con_voz) < 50:
        _altura.clear()
        return 6, None
    mediana = float(np.median(con_voz))
    _altura.update(mediana=round(mediana, 1), p95=float(np.percentile(con_voz, 95)))   # para elegir_tono
    tono = int(round(12 * np.log2(HZ_OBJETIVO / mediana)))
    return int(np.clip(tono, TONO_MIN, TONO_MAX)), round(mediana, 1)


def _cortes(audio, sr, largo):
    """Puntos de corte cerca de cada `largo` segundos, en el momento más silencioso (±3 s)."""
    hop = sr // 100
    rms = librosa.feature.rms(y=audio, frame_length=hop * 4, hop_length=hop, center=True)[0]
    cortes, pos, n = [0], 0, len(audio)
    while n - pos > (largo + 5) * sr:
        a, b = int((pos + (largo - 3) * sr) // hop), int((pos + (largo + 3) * sr) // hop)
        j = a + int(np.argmin(rms[a:b]))
        pos = j * hop
        cortes.append(pos)
    cortes.append(n)
    return cortes


_altura_conv = {}     # 03-12 (susurros): por voz ('claudia'/'segunda'), la entrada de RVC y la altura CRUDA de rmvpe


def _anotar_altura(tag, ini, n, f, total):
    """Guarda la altura cruda de rmvpe de un trozo (ini, n: muestras de 16 kHz) en la pista de la canción entera
    (100 cuadros/s). rmvpe la calcula con relleno a los lados: se toma el centro."""
    d = _altura_conv.get(tag)
    if d is None or len(d['x16']) != total:
        return
    try:
        f = np.asarray(f, np.float32).ravel()
        m = n // 160 + 1
        p = max(0, (len(f) - m) // 2)
        f = f[p:p + m]
        a = ini // 160
        b = min(len(d['f0']), a + len(f))
        d['f0'][a:b] = f[:b - a]
    except Exception:
        pass


def convertir_voz(convertidor, lock_gpu, voz16, tono, tag_base='claudia', ajustes=None, anunciar=True, respaldo16=None):
    """Convierte la voz (mono, 16 kHz, float) a la voz de Claudia por trozos. Devuelve (audio float, sr).
    ajustes: ajustes de RVC que mandan sobre los de siempre (la dicción elegida con la letra, canto_guia_letra).
    anunciar=False: no cambia la etapa visible (pruebas cortas de dicción).
    respaldo16 (04-12): la voz separada tal cual (voz16 es la entrada de la opción C): donde RVC deja casi muda la
    entrada, ese tramo se convierte de nuevo desde aquí (ver _rescatar_caidas)."""
    salida, sr_out = _convertir_voz(convertidor, lock_gpu, voz16, tono, tag_base, ajustes, anunciar)
    if respaldo16 is not None and rescatar_caidas_activo():
        try:
            salida = _rescatar_caidas(convertidor, lock_gpu, salida, sr_out, voz16, respaldo16, tono, tag_base,
                                      ajustes)
        except Cancelado:
            raise
        except Exception as e:                       # apoyo: si falla, como antes
            _log('caídas de RVC: no pude rescatarlas (%s)' % str(e)[:150])
    return salida, sr_out


# ---------- caídas de RVC (04-12, "los cry for me después de los wa wa wa no se escuchan") ----------
# Cry For Me x Jackpot: el "(cry) for me" de fondo de 50,0-51,4 s (tras los "wa wa wa", bajo el "I just hit the-" del
# rapero) y los "Slots, slots" de 140-146 s: la entrada de RVC (voz sin eco + huecos rellenos) tiene voz a -15/-20 dB,
# pero RVC devuelve -30/-38 dB (13-18 dB menos que en el resto de la canción). Con la voz separada tal cual RVC los
# canta a su volumen normal. Medido: no es la altura limpia, ni protect, ni el corte en trozos; es lo que RVC "oye" en
# esa entrada (el quitador de eco borró la banda 300-1000 Hz del "for me" y dejó el grave del rapero; en los "slots" el
# relleno de huecos subió los silencios entre sílabas). Arreglo: donde la salida cae CAIDA_DB bajo la relación típica
# salida/entrada (con voz fuerte y con forma de voz), ese tramo (+ CAIDA_CONTEXTO_S de contexto) se convierte otra vez
# desde la voz separada y se pone si queda al menos CAIDA_MEJORA_DB mejor. "canto_rescatar_caidas": false = como antes.
CAIDA_DB = 10.0                     # dB bajo la relación típica salida/entrada
CAIDA_NIVEL_DB = 15.0               # solo voz fuerte: entrada a no más de esto bajo lo más fuerte (p99)
CAIDA_MIN_S = 0.15
CAIDA_UNIR_S = 0.5                  # caídas más cerca que esto se rescatan juntas
CAIDA_CONTEXTO_S = 1.5              # RVC necesita contexto: se convierte el tramo con esto a cada lado
CAIDA_MEJORA_DB = 4.0
CAIDA_BORDE_S = 0.04                # fundido a cada lado del tramo puesto
CAIDA_FORMA_DB = 3.0                # forma de voz en la entrada (1-4 kHz sobre 5,5-8 kHz), como los susurros


def rescatar_caidas_activo():
    return bool(_config_claudia().get('canto_rescatar_caidas', True))


def _niveles_10ms(x16):
    e = librosa.feature.rms(y=np.asarray(x16, np.float32), frame_length=640, hop_length=160)[0]
    from scipy.ndimage import uniform_filter1d
    return 20 * np.log10(uniform_filter1d(e.astype(np.float64), 5) + 1e-9)


def tramos_caida(x16, sal16):
    """x16: entrada de RVC; sal16: su salida (16 kHz). -> ([(ini, fin)] s de las caídas, relación típica dB)."""
    from scipy.ndimage import uniform_filter1d, binary_closing, binary_opening
    li, lo = _niveles_10ms(x16), _niveles_10ms(sal16)
    S = np.abs(librosa.stft(np.asarray(x16, np.float32), n_fft=1024, hop_length=160)) ** 2
    fr = librosa.fft_frequencies(sr=16000, n_fft=1024)
    banda = lambda a, b: 10 * np.log10(S[(fr >= a) & (fr < b)].sum(0) + 1e-12)
    forma = uniform_filter1d(banda(1000, 4000) - banda(5500, 8000), 5)
    n = min(len(li), len(lo), len(forma))
    if n < 100:
        return [], 0.0
    li, lo, forma = li[:n], lo[:n], forma[:n]
    act = li > np.percentile(li, 99) - CAIDA_NIVEL_DB
    if act.sum() < 50:
        return [], 0.0
    rel = lo - li
    tipica = float(np.median(rel[act]))
    m = act & (rel < tipica - CAIDA_DB) & (forma > CAIDA_FORMA_DB)
    m = binary_opening(binary_closing(m, np.ones(5)), np.ones(3))
    sal = []
    for a, b in _segmentos(m):
        if b - a < int(CAIDA_MIN_S * 100):
            continue
        if sal and a - sal[-1][1] < int(CAIDA_UNIR_S * 100):
            sal[-1] = (sal[-1][0], b)
        else:
            sal.append((a, b))
    return [(a / 100.0, b / 100.0) for a, b in sal], tipica


def _rescatar_caidas(convertidor, lock_gpu, salida, sr_out, voz16, respaldo16, tono, tag_base, ajustes):
    """Pone en `salida` (RVC de voz16) los tramos caídos convertidos de nuevo desde respaldo16. -> salida nueva."""
    sal16 = librosa.resample(np.asarray(salida, np.float32), orig_sr=sr_out, target_sr=16000)
    tramos, tipica = tramos_caida(voz16, sal16)
    if not tramos:
        return salida
    salida = np.array(salida, dtype=np.float32, copy=True)
    li, lo_viejo = _niveles_10ms(voz16), _niveles_10ms(sal16)
    puestos, mejoras = [], []
    borde = int(CAIDA_BORDE_S * sr_out)
    n16 = min(len(voz16), len(respaldo16))
    for a, b in tramos:
        _revisar()
        c0 = max(0, int((a - CAIDA_CONTEXTO_S) * 16000))
        c1 = min(n16, int((b + CAIDA_CONTEXTO_S) * 16000))
        trozo = np.asarray(respaldo16[c0:c1], np.float32)
        if len(trozo) < 16000 or np.abs(trozo).max() < 2e-3:
            continue
        nuevo, sr_n = _convertir_voz(convertidor, lock_gpu, trozo, tono, tag_base, ajustes, False)
        if sr_n != sr_out:
            nuevo = librosa.resample(nuevo, orig_sr=sr_n, target_sr=sr_out)
        ln = _niveles_10ms(librosa.resample(nuevo, orig_sr=sr_out, target_sr=16000))
        ia, ib = int(a * 100), int(b * 100)
        k0 = c0 // 160
        seg_n = ln[ia - k0:ib - k0]
        m = min(len(seg_n), ib - ia, len(lo_viejo) - ia)
        if m < (ib - ia) // 2 or m <= 0:
            continue
        viejo = lo_viejo[ia:ia + m] - li[ia:ia + m]
        nuevo_rel = seg_n[:m] - li[ia:ia + m]
        # relación media en energía (no en dB: un cuadro mudo no debe pesar más que uno fuerte)
        med = lambda r: 10 * np.log10(np.mean(10 ** (r / 10)) + 1e-12)
        mejora = med(nuevo_rel) - med(viejo)
        if mejora < CAIDA_MEJORA_DB:
            continue
        sa, sb = int((a - 0.05) * sr_out), min(len(salida), int((b + 0.05) * sr_out))
        off = int(c0 * sr_out / 16000)
        pieza = nuevo[sa - off:sb - off]
        if len(pieza) < sb - sa:
            pieza = np.pad(pieza, (0, sb - sa - len(pieza)))
        w = np.ones(sb - sa, np.float32)
        if sb - sa > 2 * borde + 1:
            w[:borde] = np.linspace(0, 1, borde)
            w[-borde:] = np.linspace(1, 0, borde)
        salida[sa:sb] = salida[sa:sb] * (1 - w) + pieza.astype(np.float32) * w
        puestos.append((a, b))
        mejoras.append(mejora)
    if puestos:
        _log('caídas de RVC (%s): %d de %d tramos rescatados con la voz separada (%s)' % (
            tag_base, len(puestos), len(tramos), ', '.join('%.1f-%.1f +%.0f dB' % (a, b, m) for (a, b), m in
                                                          zip(puestos, mejoras))[:300]))
        _caidas_rvc[tag_base] = [[round(a, 2), round(b, 2), round(float(m), 1)] for (a, b), m in zip(puestos, mejoras)]
    return salida


_caidas_rvc = {}      # 04-12: tramos rescatados del último canto por voz (va a cache.json "caidas_rvc")


def _convertir_voz(convertidor, lock_gpu, voz16, tono, tag_base='claudia', ajustes=None, anunciar=True):
    """convertir_voz sin el rescate de caídas (lo de siempre)."""
    cfg = copy.deepcopy(convertidor.model_config[tag_base])
    cfg['pitch_lvl'] = tono
    cfg.pop('result', None)
    suave = suavizar_agudos()
    estable = altura_estable()          # 04-11-2026: altura estable en coros (después de corregir octavas)
    limpia = altura_limpia()            # 02-12-2026: opcional, menos gallitos (después de estabilizar)
    if tag_base == 'claudia' and _config_claudia().get('canto_claridad', True):     # medido solo con Claudia
        # dicción (24-10-2026, pruebas_letra\inteligibilidad_*.py): con menos "índice" RVC copia mejor la
        # pronunciación de la voz original (Whisper entendió 34 % de la letra vs 23,5 % con 0,66). Solo al cantar.
        cfg['index_influence'] = CLARIDAD_INDICE
    if suave:
        cfg.update(CANTO_RVC)
    if ajustes:
        cfg.update(ajustes)
    convertidor.model_config['canto'] = cfg
    cortes = _cortes(voz16, 16000, TROZO)
    if anunciar:
        _altura_conv[tag_base] = {'x16': voz16, 'f0': np.full(len(voz16) // 160 + 1, -1.0, np.float32)}
    partes, sr_out = [], None
    total = len(cortes) - 1
    for k in range(total):
        if anunciar:
            _etapa('convirtiendo', 'trozo %d de %d' % (k + 1, total))
        else:
            _revisar()
        trozo = voz16[cortes[k]:cortes[k + 1]]
        if np.abs(trozo).max() < 2e-3:             # silencio: no vale la pena convertirlo
            partes.append((None, len(trozo)))
            continue
        with lock_gpu:
            # reload=True: usa el modelo ya cargado (el mismo de /convertir) solo con otro tono
            est = getattr((getattr(convertidor, 'model_vc', None) or {}).get('pipe'), 'model_rmvpe', None) \
                if (suave or estable or limpia) else None
            if est is not None:        # solo mientras canta (dentro del candado): corrige octavas de rmvpe
                original = est.pitch_based_audio_inference

                def _altura_canto(x, thred=0.03, f0_min=50, f0_max=1100, _orig=original, _ini=cortes[k],
                                  _n=len(trozo)):
                    f = _orig(x, thred, f0_min, f0_max)
                    _anotar_altura(tag_base, _ini, _n, f, len(voz16))   # 03-12: susurros (altura cruda de rmvpe)
                    if suave:
                        f = _corregir_octavas(x, f, 16000, f0_max)
                    if limpia and LIMPIA_OCTAVA_DUDOSA:     # v5: voz ronca que rmvpe oye en 2 octavas
                        f = _octava_dudosa(f)
                    if estable:
                        f = _estabilizar_altura(x, f, notas=LIMPIA_NOTA_MIN if limpia else 0)
                    if limpia:          # 03-12: v2 mira el audio (silencios/consonantes) y el techo de la voz
                        f = _limpiar_altura(f, x, tono, LIMPIA_TECHO_HZ.get(tag_base))
                    return f
                est.pitch_based_audio_inference = _altura_canto
            try:
                res, sr_out = convertidor.generate_from_cache(audio_data=(trozo.astype(np.float32), 16000),
                                                              tag='canto', reload=True)
            finally:
                if est is not None:
                    del est.pitch_based_audio_inference      # vuelve al método normal (voz hablada igual)
        partes.append((res.astype(np.float32) / 32768.0, len(trozo)))
    sr_out = sr_out or 40000
    salida = []
    for datos, n16 in partes:
        n_out = int(round(n16 * sr_out / 16000))
        if datos is None:
            salida.append(np.zeros(n_out, np.float32))
        else:
            datos = datos[:n_out]
            if len(datos) < n_out:
                datos = np.pad(datos, (0, n_out - len(datos)))
            salida.append(datos)
    return np.concatenate(salida), sr_out


# ---------- 3b. efecto vocaloid ----------
_MAYOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])   # Krumhansl-Kessler
_MENOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _f0_trozo(x, sr):
    """Altura (Hz por frame de 5 ms, 0 = sin voz) de un trozo, analizada a 16 kHz con harvest."""
    import pyworld
    x16 = librosa.resample(x, orig_sr=sr, target_sr=16000).astype(np.float64)
    f0, _ = pyworld.harvest(x16, 16000, f0_floor=100.0, f0_ceil=1300.0, frame_period=VOC_FRAME_MS)
    hop = int(16000 * VOC_FRAME_MS / 1000)
    rms = librosa.feature.rms(y=x16.astype(np.float32), frame_length=hop * 6, hop_length=hop, center=True)[0]
    n = len(f0)
    rms = np.pad(rms, (0, max(0, n - len(rms))))[:n]
    return f0, rms


def _segmentos(mask):
    """Tramos contiguos [a, b) donde mask es verdadero."""
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def _escala(midis, musica=None, sr_musica=SR):
    """Notas (0-11) de la escala de la canción, o None si no está clara."""
    hist = np.bincount(np.round(midis).astype(int) % 12, minlength=12).astype(float)
    hist /= hist.sum() + 1e-9
    if musica is not None:
        try:
            m = musica.mean(0) if musica.ndim == 2 else musica
            croma = librosa.feature.chroma_stft(y=m[::2].astype(np.float32), sr=sr_musica // 2, hop_length=4096).mean(1)
            # el croma de librosa empieza en Do (C); el MIDI 60 también es Do
            hist = hist + croma / (croma.sum() + 1e-9)
        except Exception:
            pass
    tonos = []
    for t in range(12):
        for perfil, grados in ((_MAYOR, (0, 2, 4, 5, 7, 9, 11)), (_MENOR, (0, 2, 3, 5, 7, 8, 10, 11))):
            r = float(np.corrcoef(hist, np.roll(perfil, t))[0, 1])
            tonos.append((r, frozenset((t + g) % 12 for g in grados)))
    tonos.sort(key=lambda z: -z[0])
    mejor, conjunto = tonos[0]
    segundo = next((r for r, c in tonos[1:] if not (c <= conjunto or conjunto <= c)), 0.0)
    if mejor > 0.55 and mejor - segundo > 0.04:
        return conjunto
    return None


def _afinar(f0, voz_ok, afinacion, escala):
    """f0 corregida: cada tramo con voz se lleva a notas fijas (semitonos), sin vibrato y con pasos cortos."""
    from scipy.ndimage import median_filter, uniform_filter1d
    nuevo = np.zeros_like(f0)
    n_min = max(1, int(round(VOC_NOTA_MIN_MS / VOC_FRAME_MS)))
    n_tr = max(1, int(round(VOC_TRANSICION_MS / VOC_FRAME_MS)))
    m_max = 69 + 12 * np.log2(VOC_HZ_MAX / 440.0)
    for a, b in _segmentos(voz_ok):
        if b - a < 4:                                    # tramos de menos de 20 ms: sin voz
            continue
        m = 69 + 12 * np.log2(f0[a:b] / 440.0) - afinacion
        ms = median_filter(m, size=min(9, (b - a) | 1), mode='nearest')
        # saltos de octava del analizador: se corrigen contra la mediana local (~200 ms)
        local = median_filter(ms, size=min(41, (b - a) | 1), mode='nearest')
        ms = ms - 12 * np.round((ms - local) / 12)
        nota = np.round(ms)
        if escala is not None:
            dudosa = np.abs(ms - nota) > 0.25
            for i in np.flatnonzero(dudosa):
                if int(nota[i]) % 12 not in escala:
                    otra = nota[i] + (1 if ms[i] > nota[i] else -1)
                    if int(otra) % 12 in escala:
                        nota[i] = otra
        # quitar notas muy cortas (vibrato, adornos, ruido del analizador): se unen a la vecina más parecida
        nota = _quitar_tramos_cortos(nota, ms, n_min)
        objetivo = uniform_filter1d(nota.astype(np.float64), size=n_tr, mode='nearest')
        objetivo = np.minimum(objetivo + afinacion, m_max)
        nuevo[a:b] = 440.0 * 2 ** ((objetivo - 69) / 12)
    return nuevo


def _quitar_tramos_cortos(nota, ms, n_min):
    """Une a su vecina más parecida cada nota que dura menos de n_min frames (versión rápida, sin bucles largos)."""
    nota = nota.copy()
    for _ in range(50):
        cambios = np.flatnonzero(np.diff(nota)) + 1
        limites = np.concatenate([[0], cambios, [len(nota)]])
        largos = np.diff(limites)
        cortos = np.flatnonzero(largos < n_min)
        if len(cortos) == 0 or len(largos) == 1:
            break
        for k in cortos[np.argsort(largos[cortos])]:
            i, j = limites[k], limites[k + 1]
            vecinos = []
            if k > 0:
                vecinos.append(nota[limites[k - 1]])
            if k + 1 < len(largos):
                vecinos.append(nota[limites[k + 1]])
            centro = float(np.median(ms[i:j]))
            nota[i:j] = min(vecinos, key=lambda v: abs(v - centro))
        # se repite: al unir, cambian los tramos
    return nota


def _sintetizar(x, sr, f0, formantes=None):
    """Resíntesis WORLD de un trozo con la f0 corregida, formantes desplazados, menos aire y más brillo."""
    import pyworld
    x = x.astype(np.float64)
    t = np.arange(len(f0)) * VOC_FRAME_MS / 1000.0
    sp = pyworld.cheaptrick(x, f0, t, sr)
    ap = pyworld.d4c(x, f0, t, sr)
    k = sp.shape[1]
    # formantes hacia arriba: la envolvente en la frecuencia f pasa a estar en f*VOC_FORMANTES
    src = np.arange(k) / (formantes or VOC_FORMANTES)
    i0 = np.floor(src).astype(int)
    w = (src - i0)[None, :]
    i1 = np.minimum(i0 + 1, k - 1)
    sp = sp[:, i0] * (1 - w) + sp[:, i1] * w
    # brillo: realce suave sobre ~2,5 kHz (sp es potencia, por eso /10)
    f = np.arange(k) * sr / (2.0 * (k - 1))
    brillo = (10 ** ((_brillo_db() / (1 + np.exp(-(f - 2500.0) / 600.0))) / 10.0))[None, :]
    if suavizar_agudos():      # en notas altas el realce es lo que más chilla: baja a 0 entre 450 y 700 Hz
        lo, hi = AGUDOS_BRILLO_HZ
        w = np.where(f0 > 0, np.clip((hi - f0) / (hi - lo), 0.0, 1.0), 1.0)[:, None]
        sp *= brillo ** w
    else:
        sp *= brillo
    # menos aire/respiración donde hay voz (las consonantes, sin voz, quedan igual)
    con_voz = f0 > 0
    ap[con_voz] = ap[con_voz] ** VOC_MENOS_AIRE
    y = pyworld.synthesize(np.ascontiguousarray(f0), np.ascontiguousarray(sp),
                           np.ascontiguousarray(np.clip(ap, 0.0, 1.0)), sr, VOC_FRAME_MS)
    y = y[:len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))
    return y.astype(np.float32)


def _comprimir(y, sr):
    if VOC_COMPRESION <= 1:
        return y
    from scipy.ndimage import uniform_filter1d
    env = np.sqrt(np.maximum(uniform_filter1d(y.astype(np.float64) ** 2, size=int(sr * 0.015)), 0.0) + 1e-12)
    activo = env[env > 1e-3]
    if len(activo) < sr:
        return y
    umbral = float(np.percentile(activo, 60))
    g = np.ones_like(env)
    alto = env > umbral
    g[alto] = (env[alto] / umbral) ** (1.0 / VOC_COMPRESION - 1.0)
    g = uniform_filter1d(g, size=int(sr * 0.02))
    return (y * g).astype(np.float32)


def _coro(y, sr):
    """Doblado suave: dos copias con retardo que oscila un poco (izquierda y derecha). Devuelve (2, n)."""
    if VOC_CORO <= 0:
        return y
    n = len(y)
    t = np.arange(n) / sr
    canales = []
    for fase, base_ms in ((0.0, 14.0), (np.pi / 2, 19.0)):
        d = (base_ms + 2.5 * np.sin(2 * np.pi * 0.7 * t + fase)) * sr / 1000.0
        canales.append(y + VOC_CORO * np.interp(np.arange(n) - d, np.arange(n), y, left=0.0).astype(np.float32))
    return np.stack(canales)


def _mezclar_natural(sintetica, natural, proporcion):
    """Mezcla la voz sintética (vocoder) con la natural de Claudia para que no suene tan robótica."""
    import numpy as np
    a, b = np.asarray(sintetica, dtype=np.float32), np.asarray(natural, dtype=np.float32)
    if a.ndim == 2 and b.ndim == 1:
        b = np.stack([b, b], axis=a.shape.index(2) if 2 in a.shape else 1)
        if a.shape != b.shape and a.shape[::-1] == b.shape:
            b = b.T
    elif a.ndim == 1 and b.ndim == 2:
        b = b.mean(axis=1 if b.shape[1] <= 2 else 0)
    n = min(a.shape[0], b.shape[0])
    a, b = a[:n], b[:n]
    # igualar volumen antes de mezclar
    ra, rb = float(np.sqrt((a ** 2).mean()) or 1e-6), float(np.sqrt((b ** 2).mean()) or 1e-6)
    return proporcion * a + (1 - proporcion) * b * (ra / rb)


def efecto_vocaloid(voz, sr, musica=None, sr_musica=SR, tiempos=None, datos=None, formantes=None, anunciar=True,
                   coro=True):
    """Convierte la voz de Claudia (mono, float) en una voz tipo Vocaloid. Devuelve (2, n) o (n,) float32.
    anunciar=False: no cambia la etapa visible (pruebas cortas de dicción de la guía de letra).
    coro=False: sin el doblado (03-12, filtro sin eco)."""
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time()
    cortes = _cortes(voz, sr, TROZO)
    trozos = [(cortes[k], cortes[k + 1]) for k in range(len(cortes) - 1)]
    if anunciar:
        _etapa('convirtiendo', 'efecto vocaloid: analizando la altura de la voz')
    # pyworld suelta el GIL: varios hilos usan varios núcleos de la CPU
    with ThreadPoolExecutor(VOC_HILOS) as ex:
        analisis = list(ex.map(lambda ab: (_revisar(), _f0_trozo(voz[ab[0]:ab[1]], sr))[1], trozos))
    rms_todo = np.concatenate([r for _, r in analisis])
    umbral = max(np.percentile(rms_todo, 95) * 0.06, 1e-4)
    mascaras = [(f0 > 0) & (r > umbral) for f0, r in analisis]
    con_voz = np.concatenate([f0[m] for (f0, _), m in zip(analisis, mascaras)])
    if len(con_voz) < 100:
        return voz
    midis = 69 + 12 * np.log2(con_voz / 440.0)
    # afinación de la grabación (puede no estar en La 440 exacto): media circular de la desviación
    ang = 2 * np.pi * (midis - np.round(midis))
    afinacion = float(np.arctan2(np.sin(ang).mean(), np.cos(ang).mean()) / (2 * np.pi))
    escala = _escala(midis - afinacion, musica, sr_musica) if VOC_ESCALA else None
    f0s = [_afinar(f0, m, afinacion, escala) for (f0, _), m in zip(analisis, mascaras)]
    if tiempos is not None:
        tiempos['vocaloid_analisis'] = round(time.time() - t0, 1)
    t1 = time.time()
    if anunciar:
        _etapa('convirtiendo', 'efecto vocaloid: sintetizando la voz')
    else:
        _revisar()
    salida = np.zeros(len(voz), np.float32)

    def hacer(k):
        _revisar()                          # cancelada: los trozos que faltan no se sintetizan
        a, b = trozos[k]
        f0 = f0s[k]
        n_f = int(np.ceil((b - a) / (sr * VOC_FRAME_MS / 1000.0))) + 1
        f0 = f0[:n_f] if len(f0) >= n_f else np.pad(f0, (0, n_f - len(f0)))
        if not f0.any():
            return
        salida[a:b] = _sintetizar(voz[a:b], sr, f0, formantes)

    with ThreadPoolExecutor(VOC_HILOS) as ex:
        list(ex.map(hacer, range(len(trozos))))
    salida = _comprimir(salida, sr)
    if coro:
        salida = _coro(salida, sr)
    if tiempos is not None:
        tiempos['vocaloid_sintesis'] = round(time.time() - t1, 1)
    if datos is not None:
        datos['afinacion_semitonos'] = round(afinacion, 2)
        datos['escala'] = sorted(escala) if escala else None
    gc.collect()
    return salida


# ---------- 3c. segunda voz y dúo ----------
_segunda = {'conv': None, 'pth': None, 'nombre': None}
aligerar_indice = None                  # servidor_claudia.py la pone (índice liviano, optimización 4)


def _modelo_segunda():
    """(nombre, .pth, .index) del modelo de Segunda elegido (config.json de Claudia "segunda_modelo" o SEGUNDA_MODELO)."""
    nombre = SEGUNDA_MODELO
    try:
        with open(os.path.join(os.path.dirname(RVC_DIR), 'config.json'), encoding='utf-8') as f:
            nombre = str(json.load(f).get('segunda_modelo') or nombre)
    except Exception:
        pass
    carpeta = os.path.join(SEGUNDA_DIR, os.path.basename(nombre))
    pth = sorted(f for f in os.listdir(carpeta) if f.lower().endswith('.pth')) if os.path.isdir(carpeta) else []
    if not pth:
        raise ErrorCanto('No encuentro la voz de Segunda (falta el modelo en rvc\\modelos\\segunda\\%s).' % nombre)
    idx = sorted(f for f in os.listdir(carpeta) if f.lower().endswith('.index'))
    return nombre, os.path.join(carpeta, pth[0]), (os.path.join(carpeta, idx[0]) if idx else None)


def cargador_segunda(convertidor, lock_gpu):
    """Convertidor RVC con la voz de Segunda. Comparte HuBERT y RMVPE con el de Claudia (ya están en la tarjeta de video):
    solo suma el modelo de Segunda (~60 MB de memoria de video). Queda cargado hasta que el servidor se apague."""
    import torch
    from infer_rvc_python import BaseLoader
    nombre, pth, idx = _modelo_segunda()
    if _segunda['conv'] is not None and _segunda['pth'] == pth:
        return _segunda['conv']
    try:          # el .pth debe ser solo datos (pesos); si trae código, no se carga
        torch.load(pth, map_location='cpu', weights_only=True)
    except Exception as e:
        raise ErrorCanto('El modelo de Segunda no pasó la revisión de seguridad; no lo cargo (%s).' % str(e)[:120])
    _etapa('convirtiendo', 'cargando la voz de Segunda')
    conv = BaseLoader(only_cpu=False, hubert_path=None, rmvpe_path=os.path.join(RVC_DIR, 'rmvpe.pt'))
    conv.hu_bert_model = convertidor.hu_bert_model
    conv.model_pitch_estimator = convertidor.model_pitch_estimator
    conv.apply_conf(tag='segunda', file_model=pth, pitch_algo='rmvpe+', pitch_lvl=0, file_index=idx,
                    index_influence=0.66, respiration_median_filtering=3, envelope_ratio=0.25,
                    consonant_breath_protection=0.33)
    prueba = (np.sin(np.linspace(0, 2000, 16000)) * 0.1).astype(np.float32)
    with lock_gpu:                            # primera conversión: carga el modelo en la tarjeta de video
        conv.generate_from_cache(audio_data=(prueba, 16000), tag='segunda')
    if aligerar_indice is not None:           # optimización 4: sin la 2.ª copia del índice (la voz no cambia)
        aligerar_indice(conv, 'Segunda')
    _segunda.update(conv=conv, pth=pth, nombre=nombre)
    return conv


def tono_en_clave(hz, objetivo):
    """Transposición para llegar cerca de `objetivo` Hz, redondeada a octavas (0 o ±12): así la voz queda en la
    misma tonalidad que la música (con +2 o +5 semitonos sonaría desafinada respecto de la pista)."""
    if not hz:
        return 0
    return int(np.clip(12 * round(np.log2(objetivo / hz)), -12, 12))


def frases(voz16):
    """Frases cantadas [(a, b)] en cuadros de 10 ms, separadas por silencios."""
    hop = 160
    rms = librosa.feature.rms(y=voz16, frame_length=hop * 4, hop_length=hop, center=True)[0]
    umbral = max(np.percentile(rms, 95) * 0.08, 1e-4)
    unidas = []
    for a, b in _segmentos(rms > umbral):
        if unidas and a - unidas[-1][1] < DUO_SILENCIO_MS / 10:
            unidas[-1] = (unidas[-1][0], int(b))
        else:
            unidas.append((int(a), int(b)))
    unidas = [(a, b) for a, b in unidas if b - a >= 25]         # ruiditos de menos de 0,25 s: fuera
    minimo, maximo = int(DUO_FRASE_MIN_S * 100), int(DUO_FRASE_MAX_S * 100)
    juntas = []
    for a, b in unidas:
        if juntas and (juntas[-1][1] - juntas[-1][0] < minimo or b - a < minimo // 2) and a - juntas[-1][1] < 100:
            juntas[-1] = (juntas[-1][0], b)
        else:
            juntas.append((a, b))
    salida = []
    for a, b in juntas:                         # frases muy largas: se parten donde la voz baja más
        while b - a > maximo:
            c = a + maximo // 3 + int(np.argmin(rms[a + maximo // 3:min(b, a + maximo) - maximo // 6]))
            salida.append((a, c))
            a = c
        salida.append((a, b))
    return salida, rms


def coros(lista, rms_voz, musica):
    """Índices de las frases que parecen coro: las más fuertes de la canción (voz + música)."""
    if len(lista) < 4:
        return set()
    hop = SR // 100
    m = musica.mean(0) if musica.ndim == 2 else musica
    rms_m = librosa.feature.rms(y=m, frame_length=hop * 4, hop_length=hop, center=True)[0]
    nivel = []
    for a, b in lista:
        e = float(np.mean(rms_m[a:b] ** 2)) + float(np.mean(rms_voz[a:b] ** 2))
        nivel.append(10 * np.log10(e + 1e-12))
    nivel = np.array(nivel)
    corte = max(np.percentile(nivel, 70), np.median(nivel) + 1.5)
    return {i for i, x in enumerate(nivel) if x >= corte}


# ---------- coros a dúo por la letra (27-11-2026, _antes_duo_coros) ----------
# coros() elige las frases más FUERTES y en el metal todo suena igual de fuerte (Master of Puppets: los 3 coros
# quedaron alternados). Con la letra con tiempos se buscan los estribillos: líneas (normalizadas) que se repiten 2+
# veces. "canto_duo_coros_letra": false = solo por volumen, como antes. Solo cambia canciones nuevas o rehechas.
COROS_LETRA_MIN_PALABRAS = 3        # una línea repetida suelta ("yeah") solo cuenta si tiene 3+ palabras
COROS_LETRA_MAX = 0.60              # si lo repetido pasa del 60 % de lo cantado, se exige más repeticiones (3, 4...)
COROS_LINEA_MAX_S = 8.0             # una línea dura hasta la siguiente, máximo esto (antes de un solo de guitarra)
COROS_CUBRE_MIN = 0.5               # una frase va "a dúo" si la mitad o más cae en el estribillo


def coros_letra_activo():
    return bool(_config_claudia().get('canto_duo_coros_letra', True))


def _norm_linea(texto):
    s = unicodedata.normalize('NFKD', (texto or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return ' '.join(re.findall(r"[\w']+", s)).replace("'", '')


def tramos_coro_letra(lineas, fin_s=None):
    """lineas: [[segundo, texto], ...] ya corridas al audio. -> (tramos [(ini, fin)] en segundos donde va un
    estribillo, mínimo de repeticiones usado) o ([], 0). Nunca guarda ni registra la letra."""
    ls = sorted([float(t), _norm_linea(x)] for t, x in (lineas or []) if t is not None)
    if len(ls) < 4:
        return [], 0
    spans = []
    for i, (t, n) in enumerate(ls):
        sig = ls[i + 1][0] if i + 1 < len(ls) else (fin_s if fin_s else t + COROS_LINEA_MAX_S)
        spans.append((t, min(sig, t + COROS_LINEA_MAX_S)))
    from collections import Counter
    cuenta = Counter(n for _, n in ls if n)
    cantado = sum(b - a for (a, b), (_, n) in zip(spans, ls) if n) or 1.0

    def marcar(minimo):
        rep = [bool(n) and cuenta[n] >= minimo for _, n in ls]
        sal = []
        for i, (_, n) in enumerate(ls):
            if not rep[i]:
                continue
            vecina = (i > 0 and rep[i - 1]) or (i + 1 < len(ls) and rep[i + 1])
            if vecina or len(n.split()) >= COROS_LETRA_MIN_PALABRAS:
                sal.append(i)
        return sal

    maximo = max(cuenta.values()) if cuenta else 0
    minimo = 2
    elegidas = marcar(minimo)
    while elegidas and minimo < maximo and sum(spans[i][1] - spans[i][0] for i in elegidas) > COROS_LETRA_MAX * cantado:
        minimo += 1
        elegidas = marcar(minimo)
    tramos = []
    for i in elegidas:
        a, b = spans[i]
        if tramos and a - tramos[-1][1] < 0.5:
            tramos[-1] = (tramos[-1][0], max(tramos[-1][1], b))
        else:
            tramos.append((a, b))
    return tramos, (minimo if tramos else 0)


def _partir_en_tramos(lista, rms, mascara):
    """Parte las frases que cruzan el borde de un estribillo (así el cambio a dúo calza con la letra): corta en el
    momento más silencioso cerca del borde, si los dos lados quedan de DUO_FRASE_MIN_S o más."""
    minimo = int(DUO_FRASE_MIN_S * 100)
    sal = []
    for a, b in lista:
        tramo = mascara[a:b]
        bordes = [a + int(j) + 1 for j in np.nonzero(np.diff(tramo.astype(np.int8)))[0]]
        ini = a
        for c in bordes:
            if c - ini < minimo or b - c < minimo:
                continue
            lo, hi = max(ini + minimo // 2, c - 60), min(b - minimo // 2, c + 60)
            corte = lo + int(np.argmin(rms[lo:hi])) if hi > lo and hi <= len(rms) else c
            sal.append((ini, corte))
            ini = corte
        sal.append((ini, b))
    return sal


def coros_por_letra(lista, rms_voz, musica, lineas, desde=0.0):
    """Coros del dúo con la letra: frases que caen en un estribillo; además, por volumen (coros()), las frases donde
    la letra no tiene ninguna línea (vocalizaciones, risas). -> (lista de frases, índices coro, detalle) o None si
    la letra no muestra estribillos."""
    n = len(rms_voz)
    tramos, minimo = tramos_coro_letra(lineas, desde + n / 100.0)
    if not tramos:
        return None
    mascara = np.zeros(n, dtype=bool)
    for a, b in tramos:
        i, j = int(round((a - desde) * 100)), int(round((b - desde) * 100))
        if j > 0 and i < n:
            mascara[max(0, i):min(n, j)] = True
    if not mascara.any():
        return None
    con_letra = np.zeros(n, dtype=bool)                  # dónde hay alguna línea de letra (repetida o no)
    ls = sorted(float(t) for t, x in lineas if t is not None and _norm_linea(x))
    for k, t in enumerate(ls):
        fin = min(ls[k + 1] if k + 1 < len(ls) else t + COROS_LINEA_MAX_S, t + COROS_LINEA_MAX_S)
        i, j = int(round((t - desde) * 100)), int(round((fin - desde) * 100))
        if j > 0 and i < n:
            con_letra[max(0, i):min(n, j)] = True
    lista = _partir_en_tramos(lista, rms_voz, mascara)
    coro = {k for k, (a, b) in enumerate(lista) if b > a and mascara[a:b].mean() >= COROS_CUBRE_MIN}
    por_volumen = coros(lista, rms_voz, musica)
    extra = {k for k in por_volumen if k not in coro and not con_letra[lista[k][0]:lista[k][1]].any()}
    detalle = {'tramos': [[round(a, 1), round(b, 1)] for a, b in tramos], 'repeticiones_min': minimo,
               'por_volumen': len(extra)}
    return lista, coro | extra, detalle


# ---------- dúo por cantante (03-12-2026 noche, _antes_canto_duo2) ----------
# Pedido del usuario con Cry For Me x Jackpot (2 cantantes): "hazte un dueto con Segunda y Claudia", cada una la parte de
# UNA cantante original. Huellas de voz (ERes2Net de "solo mi voz", sherpa-onnx en el venv de Claudia:
# rvc\huellas_cantantes.py) cada 0,5 s en ventanas de 1,5 s con voz; 2 grupos (k-medias por coseno); el grupo más
# agudo canta Claudia y el otro Segunda. Los cambios se suavizan (2,5 s) y las frases que cruzan un cambio se parten en el
# momento más silencioso (_partir_en_tramos). Frase con las dos huellas mezcladas = cantan las dos. Si la canción
# parece de UNA sola cantante (grupos muy parecidos o uno muy chico), se reparte como antes (alternado + coros).
DUO_CANTANTE_VENTANA_S = 3.0         # 3 s: huellas más firmes (con 1,5 s Shallow salía 60-74 %, con 3 s 99 %)
DUO_CANTANTE_PASO_S = 0.5
DUO_CANTANTE_SUAVE = 5              # ventanas (2,5 s) del filtro de mediana que quita saltos sueltos
# Medido el 03-12 en 8 canciones (huellas ERes2Net, 3 s, suavizadas): Cry For Me y Shallow (2 cantantes) parecido
# 0,48-0,49 y 2-3 cambios/min, acierto 98-99 %; las de una cantante 0,67-0,86 (La Gata, Master of Puppets, Bad Apple...).
DUO_CANTANTE_PARECIDO_MAX = 0.58    # centros más parecidos que esto = una sola cantante
DUO_CANTANTE_CAMBIOS_MAX = 7.0      # más cambios de grupo por minuto que esto = una sola cantante (estilos)
DUO_CANTANTE_MIN = 0.15             # el grupo chico debe tener al menos esto de las ventanas
DUO_CANTANTE_JUNTAS = 0.35          # frase con >= 35 % de ventanas de cada grupo = cantan las dos
DUO_CANTANTE_MAX_S = 600            # tope de espera del proceso de huellas
HUELLAS_SCRIPT = os.path.join(RVC_DIR, 'huellas_cantantes.py')
HUELLAS_PYTHON = os.path.join(os.path.dirname(RVC_DIR), 'venv', 'Scripts', 'python.exe')


_reparto_cantantes = {}   # último reparto por cantante: centros de las huellas y cuál es Claudia (dueño de susurros)


def duo_por_cantante():
    return bool(_config_claudia().get('canto_duo_por_cantante', True))


def _huellas(voz16, ventanas):
    """Huellas (n, d) de las ventanas [(ini, fin)] s, en otro proceso (venv de Claudia, solo CPU). Error = excepción."""
    if not os.path.isfile(HUELLAS_PYTHON):
        raise RuntimeError('no está el Python de Claudia')
    tmp = os.path.join(os.path.dirname(RVC_DIR), 'tmp', 'huellas_%d_%d' % (os.getpid(), threading.get_ident()))
    os.makedirs(tmp, exist_ok=True)
    try:
        pv, pw, ps = (os.path.join(tmp, x) for x in ('voz16.npy', 'ventanas.npy', 'huellas.npy'))
        np.save(pv, np.asarray(voz16, np.float32))
        np.save(pw, np.asarray(ventanas, np.float64).reshape(-1, 2))
        env = dict(os.environ, PYTHONIOENCODING='utf-8')
        env.pop('PYTHONPATH', None)
        env.pop('PYTHONHOME', None)
        # revisión 03-12: stderr a un .log (una tubería sin leer podía trabar al hijo hasta el tope de 600 s)
        registro = os.path.join(tmp, 'huellas.log')
        with open(registro, 'wb') as flog:
            p = subprocess.Popen([HUELLAS_PYTHON, '-I', '-B', HUELLAS_SCRIPT, pv, pw, ps], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=flog, env=env, cwd=RVC_DIR,
                                 creationflags=_SIN_VENTANA)
        with _hijos_lock:
            _hijos.add(p)
        try:
            fin = time.time() + DUO_CANTANTE_MAX_S
            while p.poll() is None:
                try:
                    p.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
                if _cancelar.is_set():
                    _matar_arbol(p)
                    raise Cancelado('cancelada')
                if time.time() > fin:
                    _matar_arbol(p)
                    raise RuntimeError('las huellas tardaron demasiado')
        finally:
            with _hijos_lock:
                _hijos.discard(p)
        if p.returncode != 0:
            try:
                with open(registro, 'rb') as flog:
                    err = flog.read().decode('utf-8', 'ignore').strip().splitlines()
            except OSError:
                err = []
            raise RuntimeError('huellas: %s' % (err[-1][:200] if err else p.returncode))
        return np.load(ps)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _kmedias2(V, c, vueltas=50):
    lab = np.zeros(len(V), int)
    for k_ in range(vueltas):
        nuevo = np.argmax(V @ c.T, axis=1)
        if k_ and (nuevo == lab).all():
            break
        lab = nuevo
        for k in (0, 1):
            if (lab == k).any():
                m = V[lab == k].mean(0)
                c[k] = m / (np.linalg.norm(m) + 1e-9)
    return lab, c, float(np.sum(np.max(V @ c.T, axis=1)))


def _dos_grupos(V, suave=5, intentos=30):
    """2 grupos de huellas (V con filas de largo 1) -> (etiquetas 0/1, centros (2, d) de las huellas sin suavizar).
    Antes de agrupar cada huella se promedia con sus vecinas (suave ventanas: quien canta no cambia a cada 0,5 s) y se
    prueban varios arranques (el más distinto + al azar con semilla fija: determinista); gana el más compacto."""
    from scipy.ndimage import uniform_filter1d
    Vs = uniform_filter1d(V, max(1, int(suave)), axis=0, mode='nearest') if len(V) > suave else V.copy()
    Vs = Vs / (np.linalg.norm(Vs, axis=1, keepdims=True) + 1e-9)
    i = int(np.argmin(Vs @ Vs.mean(0)))
    j = int(np.argmin(Vs @ Vs[i]))
    rng = np.random.default_rng(0)
    arranques = [(i, j)] + [tuple(rng.choice(len(Vs), 2, replace=False)) for _ in range(max(0, intentos - 1))]
    mejor = None
    for a, b in arranques:
        if a == b:
            continue
        r = _kmedias2(Vs, np.stack([Vs[a], Vs[b]]).copy())
        if mejor is None or r[2] > mejor[2] + 1e-9:
            mejor = r
    lab = mejor[0]
    c = np.zeros((2, V.shape[1]))
    for k in (0, 1):
        if (lab == k).any():
            m = V[lab == k].mean(0)
            c[k] = m / (np.linalg.norm(m) + 1e-9)
    return lab, c


def _altura_mediana(voz16, mascara):
    """Altura mediana (semitonos de La 440) donde mascara (cuadros de 10 ms) es True; nan si no hay."""
    f0 = librosa.yin(voz16, fmin=80, fmax=1100, sr=16000, frame_length=1024, hop_length=160)
    rms = librosa.feature.rms(y=voz16, frame_length=640, hop_length=160)[0]
    n = min(len(f0), len(rms), len(mascara))
    vivo = mascara[:n] & (20 * np.log10(rms[:n] + 1e-9) > 20 * np.log10(np.percentile(rms, 99) + 1e-9) - 20)
    if not vivo.any():
        return float('nan')
    return float(np.median(12 * np.log2(f0[:n][vivo] / 440.0)))


def partes_por_cantante(voz16, lista, rms, detalle=None, huellas=None):
    """Reparte por QUIÉN canta en el original. -> (frases, quién) o None (una sola cantante o sin huellas).
    huellas(voz16, ventanas): para las pruebas (por defecto _huellas)."""
    from scipy.ndimage import median_filter
    _reparto_cantantes.clear()
    n = len(rms)
    if n < 300 or not lista:
        return None
    db = 20 * np.log10(np.asarray(rms) + 1e-9)
    vivo = db > np.percentile(db, 99) - 30
    w, h = int(DUO_CANTANTE_VENTANA_S * 100), int(DUO_CANTANTE_PASO_S * 100)
    ini = [a for a in range(0, n - w, h) if vivo[a:a + w].mean() >= 0.5]
    if len(ini) < 10:
        return None
    V = np.asarray((huellas or _huellas)(voz16, [(a / 100.0, (a + w) / 100.0) for a in ini]), np.float64)
    V = V / (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
    lab, c = _dos_grupos(V)
    parecido = float(c[0] @ c[1])
    chico = float(min(np.mean(lab == 0), np.mean(lab == 1)))
    info = {'parecido': round(parecido, 2), 'grupo_chico': round(chico, 2), 'ventanas': len(ini)}
    if detalle is not None:
        detalle['cantantes'] = info
    margen = median_filter(V @ c[1] - V @ c[0], size=DUO_CANTANTE_SUAVE, mode='nearest')   # > 0 = grupo 1
    # una cantante sola también se parte en 2 grupos (estilos de voz), pero que cambian a cada rato: 2 cantantes de
    # verdad cantan por bloques (versos/coros) -> pocos cambios por minuto
    cambios = float(np.sum((margen[1:] > 0) != (margen[:-1] > 0))) / max(len(ini) * DUO_CANTANTE_PASO_S / 60.0, 0.5)
    info['cambios_min'] = round(cambios, 1)
    if parecido > DUO_CANTANTE_PARECIDO_MAX or chico < DUO_CANTANTE_MIN or cambios > DUO_CANTANTE_CAMBIOS_MAX:
        info['motivo'] = 'una sola cantante'
        return None
    # por cuadro de 10 ms: promedio del margen de las ventanas que lo cubren
    suma, cuenta = np.zeros(n), np.zeros(n)
    for a, m in zip(ini, margen):
        suma[a:a + w] += m
        cuenta[a:a + w] += 1
    cubierto = cuenta > 0
    marca = np.zeros(n)
    marca[cubierto] = suma[cubierto] / cuenta[cubierto]
    if (~cubierto).any() and cubierto.any():         # huecos sin ventana: el valor más cercano
        idx = np.nonzero(cubierto)[0]
        pos = np.clip(np.searchsorted(idx, np.arange(n)), 1, len(idx) - 1)
        izq, der = idx[pos - 1], idx[pos]
        cerca = np.where(np.abs(np.arange(n) - izq) <= np.abs(der - np.arange(n)), izq, der)
        marca[~cubierto] = marca[cerca[~cubierto]]
    uno = marca > 0
    alt = [_altura_mediana(voz16, uno == bool(k)) for k in (0, 1)]
    claudia_es = 1 if (alt[1] >= alt[0] or np.isnan(alt[0])) else 0     # el grupo más agudo canta Claudia
    _reparto_cantantes.update(c=c, claudia_es=claudia_es)            # para el dueño de los susurros (03-12)
    info.update(altura_st=[None if np.isnan(a) else round(a, 1) for a in alt], claudia_grupo=claudia_es)
    lista = _partir_en_tramos(lista, rms, uno)
    quien = []
    for a, b in lista:
        tramo = [m for s, m in zip(ini, margen) if s + w > a and s < b]
        if tramo:
            f1 = float(np.mean(np.asarray(tramo) > 0))
        else:
            f1 = float(uno[a:b].mean()) if b > a else 0.0
        if min(f1, 1 - f1) >= DUO_CANTANTE_JUNTAS:
            quien.append('ambas')
        else:
            quien.append('claudia' if (f1 >= 0.5) == (claudia_es == 1) else 'segunda')
    info.update(frases_claudia=quien.count('claudia'), frases_segunda=quien.count('segunda'), frases_juntas=quien.count('ambas'))
    if 'claudia' not in quien or 'segunda' not in quien:
        info['motivo'] = 'quedó una sola'
        return None
    return lista, quien


def partes_duo(voz16, musica, lineas=None, desde=0.0, detalle=None):
    """Reparte la canción: frases alternadas Claudia / Segunda y los coros a dúo. Devuelve (frases, quién canta cada una).
    lineas (27-11): letra con tiempos (segundos de la canción entera; desde = dónde empieza voz16) -> los coros son
    los estribillos de la letra; sin letra (o sin estribillos) se eligen por volumen, como antes. detalle (dict):
    ahí queda cómo se eligieron ('coros_por')."""
    lista, rms = frases(voz16)
    if duo_por_cantante():                               # 03-12 noche: cada una la parte de UNA cantante original
        try:
            r = partes_por_cantante(voz16, lista, rms, detalle)
        except Cancelado:
            raise
        except Exception as e:                           # apoyo: si falla, como antes
            r = None
            _log('dúo por cantante falló (%s): reparto como antes' % str(e)[:150])
        if r:
            if detalle is not None:
                detalle['coros_por'] = 'cantante'
            return r
    _reparto_cantantes.clear()                           # sin reparto por cantante: susurros a Claudia
    coro = None
    if lineas and coros_letra_activo():
        try:
            r = coros_por_letra(lista, rms, musica, lineas, desde)
        except Exception as e:                           # la letra es apoyo: si falla, como antes
            r = None
            _log('coros por la letra fallaron (%s)' % str(e)[:100])
        if r:
            lista, coro, d = r
            if detalle is not None:
                detalle.update(coros_por='letra', coros_letra=d)
    if coro is None:
        coro = coros(lista, rms, musica)
        if detalle is not None:
            detalle['coros_por'] = 'volumen'
    quien, k = [], 0
    for i in range(len(lista)):
        if i in coro:
            quien.append('ambas')
        else:
            quien.append('claudia' if k % 2 == 0 else 'segunda')
            k += 1
    return lista, quien


def _curvas_duo(lista, quien, n_cuadros):
    """Ganancia y paneo (cuadros de 10 ms) de Claudia y de Segunda. Los cambios van a mitad del silencio entre frases."""
    from scipy.ndimage import uniform_filter1d
    gm, gt, pm, pt = (np.zeros(n_cuadros) for _ in range(4))
    for i, (a, b) in enumerate(lista):
        ini = 0 if i == 0 else (lista[i - 1][1] + a) // 2
        fin = n_cuadros if i == len(lista) - 1 else (b + lista[i + 1][0]) // 2
        q = quien[i]
        if q == 'ambas':
            gm[ini:fin], gt[ini:fin] = DUO_GANANCIA_CORO, DUO_GANANCIA_CORO
            pm[ini:fin], pt[ini:fin] = -DUO_PANEO, DUO_PANEO
        elif q == 'claudia':
            gm[ini:fin] = 1.0
        else:
            gt[ini:fin] = 1.0
    if not lista:
        gm[:] = 1.0
    return [uniform_filter1d(c, size=5, mode='nearest') for c in (gm, gt, pm, pt)]   # cruce de 50 ms


def _a_estereo(v):
    v = np.asarray(v, dtype=np.float32)
    if v.ndim == 1:
        return np.stack([v, v])
    return v if v.shape[0] == 2 else v.T


def _rms_activo(a):
    a = np.abs(np.asarray(a, dtype=np.float32)).ravel()
    a = a[a > 1e-3]
    return float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0


def juntar_duo(voz_m, voz_t, sr, lista, quien):
    """Mezcla las dos voces ya convertidas (mismo sr) siguiendo el reparto. Devuelve (2, n)."""
    m, t = _a_estereo(voz_m), _a_estereo(voz_t)
    n = min(m.shape[1], t.shape[1])
    m, t = m[:, :n], t[:, :n]
    rm, rt = _rms_activo(m), _rms_activo(t)
    if rm > 0 and rt > 0:
        t = t * min(rm / rt, 4.0)                 # Segunda al mismo volumen que Claudia
    n_c = int(np.ceil(n / sr * 100)) + 1
    gm, gt, pm, pt = _curvas_duo(lista, quien, n_c)
    x = np.arange(n) * (100.0 / sr)
    c = np.arange(n_c)
    salida = np.zeros((2, n), np.float32)
    for v, g, p in ((m, gm, pm), (t, gt, pt)):
        g, p = np.interp(x, c, g), np.interp(x, c, p)
        th = (p + 1) * np.pi / 4                  # paneo de potencia constante (centro = igual que antes)
        salida[0] += (v[0] * g * np.sqrt(2) * np.cos(th)).astype(np.float32)
        salida[1] += (v[1] * g * np.sqrt(2) * np.sin(th)).astype(np.float32)
    return salida


def solo_lo_suyo(voz, sr, lista, quien, cual):
    """Deja en silencio lo que no canta esta voz (así el efecto vocaloid trabaja menos)."""
    n_c = int(np.ceil(len(voz) / sr * 100)) + 1
    gm, gt, _, _ = _curvas_duo(lista, quien, n_c)
    g = np.interp(np.arange(len(voz)) * (100.0 / sr), np.arange(n_c), gm if cual == 'claudia' else gt)
    return (voz * (g > 1e-3)).astype(np.float32)


# ---------- 4. mezclar ----------
_BANDAS_BRILLO = ((2500.0, 5000.0), (5000.0, 8000.0), (8000.0, 16000.0))


def igualar_brillo(v, ref, sr, datos=None):
    """De-esser guiado por la voz original: en cada instante (~12 ms) y en 3 bandas (2,5-5, 5-8 y 8-16 kHz) compara
    cuánta energía alta tiene la voz convertida respecto de su cuerpo (150-2500 Hz) y cuánta tenía la cantante
    original en ese mismo instante. Si la convertida es más de AGUDOS_MARGEN_DB más brillante, se rebaja la
    diferencia (hasta AGUDOS_CORTE_MAX_DB). Así no toca lo que ya sonaba bien y sí la estridencia que agregan RVC
    y el vocoder en las notas altas. v: (c, n) o (n,); ref: (n,) mono; mismo sr."""
    from scipy.ndimage import uniform_filter1d
    v = np.asarray(v, dtype=np.float32)
    mono = v.ndim == 1
    v2 = v[None, :] if mono else v
    n = v2.shape[1]
    ref = np.asarray(ref, dtype=np.float32)[:n]
    if len(ref) < n:
        ref = np.pad(ref, (0, n - len(ref)))
    nfft, hop = 2048, 512
    fr = librosa.fft_frequencies(sr=sr, n_fft=nfft)
    cuerpo = (fr >= 150) & (fr < 2500)
    # se procesa por tramos de ~60 s (memoria acotada), con solape de 1 s que se descarta
    tramo, solape = 60 * sr, sr
    salida = np.zeros_like(v2)
    cortes_db = []
    for a in range(0, n, tramo):
        _revisar()
        a0, b0 = max(0, a - solape), min(n, a + tramo + solape)
        Vs = [librosa.stft(v2[c, a0:b0], n_fft=nfft, hop_length=hop) for c in range(v2.shape[0])]
        P = np.mean([np.abs(X) ** 2 for X in Vs], axis=0)
        R = np.abs(librosa.stft(ref[a0:b0], n_fft=nfft, hop_length=hop)) ** 2
        m = min(P.shape[1], R.shape[1])
        P, R = P[:, :m], R[:, :m]
        cp, cr = P[cuerpo].sum(0) + 1e-10, R[cuerpo].sum(0) + 1e-10
        activo = (cp > np.percentile(cp, 60) * 0.01) & (cr > np.percentile(cr, 60) * 0.01)
        centros, ganancias = [], []
        for lo, hi in _BANDAS_BRILLO:
            sel = (fr >= lo) & (fr < hi)
            exceso = 10 * np.log10((P[sel].sum(0) + 1e-12) / cp) - 10 * np.log10((R[sel].sum(0) + 1e-12) / cr)
            g = -np.clip(exceso - _margen_agudos(), 0.0, AGUDOS_CORTE_MAX_DB)
            g[~activo] = 0.0
            g = uniform_filter1d(g, size=5, mode='nearest')          # ~60 ms: sin "bombeo"
            centros.append(np.sqrt(lo * hi))
            ganancias.append(g)
            cortes_db.append(g[activo] if activo.any() else np.zeros(1))
        G = np.stack(ganancias)                                     # (bandas, cuadros) en dB
        # ganancia por frecuencia: 0 dB bajo 2 kHz, interpolada (en log f) entre los centros de banda
        lf = np.log(np.maximum(fr, 1.0))
        lc = np.log(np.array(centros))
        Gf = np.empty((len(fr), m), np.float32)
        for j in range(m):
            Gf[:, j] = np.interp(lf, np.concatenate([[np.log(2000.0)], lc]), np.concatenate([[0.0], G[:, j]]))
        Gf[fr < 2000] = 0.0
        mult = (10 ** (Gf / 20)).astype(np.float32)
        for c, X in enumerate(Vs):
            X = X[:, :m] * mult
            y = librosa.istft(X, hop_length=hop, length=b0 - a0)
            ini = a - a0
            fin = min(ini + tramo, b0 - a0)
            salida[c, a:a + (fin - ini)] = y[ini:fin]
    if datos is not None and cortes_db:
        todo = np.concatenate(cortes_db)
        datos['deesser_db_medio'] = round(float(todo.mean()), 2)
        datos['deesser_db_max'] = round(float(todo.min()), 2)
    return salida[0] if mono else salida


def terminar_mezcla(final, sr):
    """Limitador suave: los picos raros (<0,05 % del tiempo, hasta 1 dB) se rebajan solo ahí (ganancia que baja y
    vuelve en ~40 ms) en vez de bajar toda la canción por ellos; techo -1 dB, nunca satura."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    techo = 0.89
    env = np.abs(final).max(0)
    ref = float(np.percentile(env[env > 1e-4], 99.95)) if (env > 1e-4).any() else 0.0
    if ref <= 0:
        return final
    final = final * (techo / max(ref, float(env.max()) / 1.12))    # máx. 1 dB de limitación: volumen casi igual
    env = np.abs(final).max(0)
    g = np.minimum(1.0, techo / np.maximum(env, 1e-9))
    g = -maximum_filter1d(-g, size=int(sr * 0.08))           # mínimo en ±40 ms: baja antes del pico y vuelve después
    g = uniform_filter1d(g, size=int(sr * 0.01))              # bordes suaves (sin chasquidos)
    final = final * g[None, :]
    pico = float(np.abs(final).max())
    if pico > techo:                                          # por si quedó algo: recorte seguro
        final = final * (techo / pico)
    return final


# ---------- 3c. susurros (03-12-2026 noche, _antes_canto_susurro) ----------
# "los 'cry for me' de susurro no son cantados" (Cry For Me a dúo): un susurro no tiene nota; rmvpe da 0 y RVC lo
# devuelve como un siseo 6-10 dB más bajo, sin palabras. Ahora: donde la voz que oye RVC tiene voz fuerte SIN nota
# (altura cruda de rmvpe = 0) por 0,3 s o más y con forma de voz (energía de formantes 1-4 kHz sobre el siseo de
# 5,5-8 kHz), se pone un SUSURRO hecho de la voz original con WORLD sin altura (solo aire, con los formantes un poco
# más arriba para Claudia): las mismas palabras, susurradas, nunca con una nota inventada. El zumbido de la intro tiene
# nota (y ya va callado) y una consonante ("s") dura menos de 0,3 s: no cuentan. "canto_susurros": false = como antes.
SUSURRO_MIN_S = 0.3
# 03-12 noche 11 ("te faltan los cry for me", respaldos `_antes_cry_for_me_20261203b`): el "cry-" susurrado del final
# (168,9-169,1 s, la voz más fuerte de ese momento, -10 dB) dura 0,17 s tras el suavizado y quedaba fuera; RVC lo
# devolvía 17 dB más bajo (no se oía). Un tramo corto cuenta si es MUY fuerte (a <= SUSURRO_CORTO_DB de lo más fuerte);
# los bordes se alargan por los cuadros vecinos sin nota (o con "nota" de fritura) hasta SUSURRO_EXTENDER_S.
SUSURRO_CORTO_S = 0.15
SUSURRO_CORTO_DB = 12.0
SUSURRO_EXTENDER_S = 0.12
# rmvpe lee a veces una "nota" de 80-100 Hz en el aire de un susurro (fritura vocal: 165,8-165,9 s de Cry For Me) y RVC
# canta esa nota grave casi muda. Se trata como sin nota si está bajo SUSURRO_FRITURA_HZ Y bajo SUSURRO_FRITURA_REL x la
# altura mediana de la canción (un bajo de verdad, con mediana ~150 Hz, nunca cuenta).
SUSURRO_FRITURA_HZ = 110.0
SUSURRO_FRITURA_REL = 0.3
SUSURRO_NIVEL_DB = 20.0             # voz a no más de esto bajo lo más fuerte (las respiraciones quedan fuera)
SUSURRO_FORMA_DB = 3.0              # formantes (1-4 kHz) al menos esto sobre el siseo de arriba (5,5-8 kHz)
SUSURRO_FORMANTES = {'claudia': 1.08, 'segunda': SEGUNDA_FORMANTES}
SUSURRO_BORDE_S = 0.03              # fundido a cada lado


def susurros_activos():
    return bool(_config_claudia().get('canto_susurros', True))


def tramos_susurro(x16, f0):
    """x16: voz que oyó RVC (16 kHz); f0: altura cruda de rmvpe (100/s, 0 = sin nota, -1 = sin dato).
    -> [(ini, fin)] en segundos de los tramos susurrados."""
    from scipy.ndimage import uniform_filter1d, binary_closing, binary_opening
    x16 = np.asarray(x16, np.float32)
    S = np.abs(librosa.stft(x16, n_fft=1024, hop_length=160, center=True)) ** 2
    fr = librosa.fft_frequencies(sr=16000, n_fft=1024)
    banda = lambda lo, hi: 10 * np.log10(S[(fr >= lo) & (fr < hi)].sum(0) + 1e-12)
    total = 10 * np.log10(S.sum(0) + 1e-12)
    forma = banda(1000, 4000) - banda(5500, 8000)
    n = min(len(total), len(f0))
    f0 = np.asarray(f0[:n], np.float32)
    total, forma = total[:n], forma[:n]
    if n < 50 or not np.any(f0 > 0):
        return []
    f0 = f0.copy()
    fritura = (f0 > 0) & (f0 < min(SUSURRO_FRITURA_HZ, SUSURRO_FRITURA_REL * float(np.median(f0[f0 > 0]))))
    f0[fritura] = 0                                   # 03-12 noche 11: "nota" de fritura = sin nota
    techo = np.percentile(total, 99)
    sin_nota = (uniform_filter1d((f0 != 0).astype(np.float64), 15) < 0.2) & (f0 >= 0)
    m = sin_nota & (total > techo - SUSURRO_NIVEL_DB) & (forma > SUSURRO_FORMA_DB)
    m = binary_opening(binary_closing(m, np.ones(6)), np.ones(5))
    minimo, corto = int(SUSURRO_MIN_S * 100), int(SUSURRO_CORTO_S * 100)
    aire = (f0 == 0) & (total > techo - SUSURRO_NIVEL_DB)          # cuadros sin nota y con voz (para los bordes)
    ext = int(SUSURRO_EXTENDER_S * 100)
    sal = []
    for a, b in _segmentos(m):
        if b - a < minimo and not (b - a >= corto and total[a:b].max() > techo - SUSURRO_CORTO_DB):
            continue
        if ext:                                       # 03-12 noche 11: bordes por el aire vecino
            a0, b0 = a, b
            while a > max(0, a0 - ext) and aire[a - 1]:
                a -= 1
            while b < min(n, b0 + ext) and aire[b]:
                b += 1
        if sal and a <= sal[-1][1]:
            sal[-1] = (sal[-1][0], max(sal[-1][1], b))
        else:
            sal.append((a, b))
    return [(a / 100.0, b / 100.0) for a, b in sal]


def _formantes_arriba(sp, factor):
    """Envolvente espectral (WORLD) con los formantes corridos por factor (>1 = más arriba)."""
    if abs(factor - 1.0) < 1e-3:
        return sp
    k = np.arange(sp.shape[1], dtype=np.float64)
    src = np.clip(k / factor, 0, sp.shape[1] - 1)
    return np.stack([np.interp(src, k, fila) for fila in sp])


def voz_susurrada(x, sr, formantes=1.0):
    """El mismo trozo de voz, susurrado: WORLD con altura 0 en todo (solo aire), formantes corridos. Mismo largo."""
    import pyworld
    x64 = np.asarray(x, np.float64)
    if len(x64) < int(0.05 * sr):
        return np.zeros(len(x64), np.float32)
    f0, t = pyworld.dio(x64, sr, f0_floor=70.0, f0_ceil=1100.0, frame_period=5.0)
    sp = pyworld.cheaptrick(x64, f0, t, sr)
    ap = np.ones_like(sp)
    y = pyworld.synthesize(np.zeros_like(f0), _formantes_arriba(sp, formantes), ap, sr, frame_period=5.0)
    y = np.asarray(y[:len(x64)], np.float32)
    if len(y) < len(x64):
        y = np.pad(y, (0, len(x64) - len(y)))
    return y


def poner_susurros(v, sr_v, voz_orig, sr_orig, tramos, x16, f0, duenos=None):
    """Pone los susurros en la voz convertida v ((n,) o (c, n) a sr_v): en cada tramo, fundido de 30 ms al susurro
    hecho de voz_orig ((c, n) o (n,) a sr_orig). El volumen sigue la relación salida/entrada de lo cantado.
    duenos: 'claudia'/'segunda' por tramo (formantes). -> (v nueva, segundos puestos)."""
    if not tramos:
        return v, 0.0
    v = np.array(v, dtype=np.float32, copy=True)
    mono = v.ndim == 1
    v2 = v[None, :] if mono else v
    o = np.asarray(voz_orig, np.float32)
    o = o.mean(0) if o.ndim == 2 else o
    # relación salida/entrada en lo cantado (con nota): así el susurro queda al volumen que le toca
    f = np.asarray(f0, np.float32)
    e_in = librosa.feature.rms(y=np.asarray(x16, np.float32), frame_length=640, hop_length=160)[0]
    sal16 = librosa.resample(v2.mean(0), orig_sr=sr_v, target_sr=16000)
    e_out = librosa.feature.rms(y=sal16, frame_length=640, hop_length=160)[0]
    k = min(len(f), len(e_in), len(e_out))
    canta = (f[:k] > 0) & (e_in[:k] > np.percentile(e_in[:k], 90) * 0.1)
    rel = float(np.sqrt(np.mean(e_out[:k][canta] ** 2) / (np.mean(e_in[:k][canta] ** 2) + 1e-12))) if canta.any() \
        else 1.0
    rel = float(np.clip(rel, 0.25, 4.0))
    puesto = 0.0
    borde = int(SUSURRO_BORDE_S * sr_v)
    for i, (a, b) in enumerate(tramos):
        dueno = (duenos[i] if duenos and i < len(duenos) else 'claudia') or 'claudia'
        a0, b0 = max(0, int((a - 0.05) * sr_orig)), min(len(o), int((b + 0.05) * sr_orig))
        if b0 - a0 < int(0.1 * sr_orig):
            continue
        seg = o[a0:b0]
        sus = voz_susurrada(seg, sr_orig, SUSURRO_FORMANTES.get(dueno, 1.0))
        r_seg = np.sqrt(np.mean(seg ** 2)) + 1e-9
        sus = sus * (r_seg / (np.sqrt(np.mean(sus ** 2)) + 1e-9)) * rel
        if sr_orig != sr_v:
            sus = librosa.resample(sus, orig_sr=sr_orig, target_sr=sr_v)
        ia, ib = int(a * sr_v), min(v2.shape[1], int(b * sr_v))
        if ib - ia < 2 * borde + 1:
            continue
        off = ia - int(a0 * sr_v / sr_orig)
        trozo = sus[off:off + (ib - ia)]
        if len(trozo) < ib - ia:
            trozo = np.pad(trozo, (0, ib - ia - len(trozo)))
        w = np.ones(ib - ia, np.float32)
        w[:borde] = np.linspace(0, 1, borde)
        w[-borde:] = np.linspace(1, 0, borde)
        for c in range(v2.shape[0]):
            v2[c, ia:ib] = v2[c, ia:ib] * (1 - w) + trozo * w
        puesto += b - a
    return (v2[0] if mono else v2), round(puesto, 2)


# Las huellas (voz hablada) casi no reconocen un susurro: en Cry For Me los de Ironmouse se parecían 0,04-0,16 a ella y
# 0,16-0,30 al rapero. Por eso va a Segunda solo si se parece MUCHO a ella (>= 0,40) y claramente más; si no, Claudia.
SUSURRO_DUENO_MARGEN = 0.10
SUSURRO_DUENO_MIN = 0.40


def _duenos_susurro(tramos, x16, huellas=None):
    """A dúo: quién dice cada susurro. Con el reparto por cantante, la huella del susurro se compara con las dos
    cantantes; si no se distingue claro (un susurro tiene poca voz), Claudia (la voz aguda/femenina del reparto)."""
    duenos = ['claudia'] * len(tramos)
    c, claudia_es = _reparto_cantantes.get('c'), _reparto_cantantes.get('claudia_es')
    if c is None or claudia_es is None or not tramos:
        return duenos
    try:
        V = np.asarray((huellas or _huellas)(x16, [(a, max(b, a + 1.0)) for a, b in tramos]), np.float64)
        V = V / (np.linalg.norm(V, axis=1, keepdims=True) + 1e-9)
        for i, v in enumerate(V):
            marg = float(v @ c[1 - claudia_es] - v @ c[claudia_es])         # > 0 = se parece más a la de Segunda
            if marg > SUSURRO_DUENO_MARGEN and float(v @ c[1 - claudia_es]) >= SUSURRO_DUENO_MIN:
                duenos[i] = 'segunda'
    except Cancelado:
        raise
    except Exception as e:
        _log('susurros: sin huellas para el dueño (%s): Claudia' % str(e)[:100])
    return duenos


def _partes_con_susurros(partes, tramos, duenos):
    """Reparto del dúo (cuadros de 10 ms, [ini, fin, quién]) con los susurros como partes propias de su dueña
    (la chibi anima a la que susurra)."""
    cortes = [(int(round(a * 100)), int(round(b * 100)), q) for (a, b), q in zip(tramos, duenos)]
    sal = []
    for a, b, q in partes:
        trozos = [(int(a), int(b))]
        for sa, sb, _ in cortes:
            nuevos = []
            for x, y in trozos:
                if sb <= x or sa >= y:
                    nuevos.append((x, y))
                    continue
                if sa > x:
                    nuevos.append((x, sa))
                if sb < y:
                    nuevos.append((sb, y))
            trozos = nuevos
        sal += [[x, y, q] for x, y in trozos if y - x >= 5]
    sal += [[sa, sb, q] for sa, sb, q in cortes]
    return sorted(sal)


def mezclar(voz_claudia, sr_claudia, voz_orig, musica, destino, carpeta=TEMPORAL, datos=None):
    _etapa('mezclando', 'juntando la voz de Claudia con la música')
    final = _cortable(mezcla_final, voz_claudia, sr_claudia, voz_orig, musica, datos)
    n = musica.shape[1]
    os.makedirs(carpeta, exist_ok=True)       # la limpieza de Claudia borra carpetas vacías: asegurarla
    wav_tmp = os.path.join(carpeta, 'final.wav')
    sf.write(wav_tmp, final.T.astype(np.float32), SR, subtype='PCM_16')
    _ffmpeg(['-i', wav_tmp, '-codec:a', 'libmp3lame', '-b:a', '192k', destino])
    os.remove(wav_tmp)
    return n / SR


# ---------- 4b. voz presente (27-11, "Master of Puppets" a dúo; OPCIONAL, apagado) ----------
# En el metal las guitarras distorsionadas llenan los medios (0,7-5 kHz), justo donde están las consonantes. La voz
# de James Hetfield (rasposa) atraviesa esa pared; Claudia/Segunda, con el MISMO volumen, quedan tapadas: Whisper entendió
# 63 % de la letra en la mezcla original y 18 % en la de Claudia/Segunda (7 tramos de 30 s). Probado: subir solo la voz
# +4 dB no cambia nada (19 %); +8 dB llega a 36 % pero queda karaoke; "apartar" la música -6 dB en 0,7-5 kHz SOLO
# mientras canta + voz +3 dB = 30 %. No fue claramente mejor de oído (falta que el usuario escuche las muestras de
# pruebas\muestras_voz\master_puppets_20261127\): "canto_voz_presente": true en config.json de Claudia lo enciende.
PRESENTE_MUSICA_DB = 6.0           # cuánto baja la música en los medios mientras la voz canta
PRESENTE_VOZ_DB = 3.0              # cuánto sube la voz
PRESENTE_BANDA = (700.0, 5000.0)   # Hz: banda de la música que se aparta


def voz_presente():
    return bool(_config_claudia().get('canto_voz_presente', False))


def apartar_musica(musica, v, sr, db=None, banda=None):
    """Baja la música `db` dB en `banda` (Hz) solo donde la voz convertida `v` suena (ganancia suave de ~50 ms,
    sin bombeo). musica, v: (c, n) mismo sr. Por tramos de 60 s (memoria acotada)."""
    from scipy.ndimage import maximum_filter1d, uniform_filter1d
    db = PRESENTE_MUSICA_DB if db is None else db
    lo, hi = banda or PRESENTE_BANDA
    musica = np.asarray(musica, dtype=np.float32)
    ref = np.asarray(v, dtype=np.float32)
    ref = ref.mean(0) if ref.ndim == 2 else ref
    nfft, hop = 2048, 512
    fr = librosa.fft_frequencies(sr=sr, n_fft=nfft)
    sel = (fr >= lo) & (fr < hi)
    n = musica.shape[1]
    # actividad de la voz (0-1) en toda la canción, con la misma escala en todos los tramos
    # 27-11 (_antes_nan_voz_presente): el filtro deja negativos diminutos en silencios -> sqrt = NaN y música rota
    ev = np.sqrt(np.maximum(uniform_filter1d(ref.astype(np.float64) ** 2, size=hop * 2)[::hop], 0.0))
    techo = float(np.percentile(ev[ev > 1e-5], 95)) if (ev > 1e-5).any() else 0.0
    if techo <= 0:
        return musica
    act = np.clip((ev / techo - 0.05) / 0.25, 0.0, 1.0)
    act = uniform_filter1d(maximum_filter1d(act, size=9), size=9)
    g_banda = (10 ** (-db * act / 20)).astype(np.float32)          # por cuadro (hop)
    salida = np.empty_like(musica)
    tramo, solape = 60 * sr, sr
    for a in range(0, n, tramo):
        _revisar()
        a0, b0 = max(0, a - solape), min(n, a + tramo + solape)
        c0, c1 = a0 // hop, a0 // hop + (b0 - a0) // hop + 1
        g = g_banda[c0:c1]
        for c in range(musica.shape[0]):
            X = librosa.stft(musica[c, a0:b0], n_fft=nfft, hop_length=hop)
            m = X.shape[1]
            gg = np.ones(m, np.float32)
            k = min(m, len(g))
            gg[:k] = g[:k]
            X[sel] *= gg[None, :]
            y = librosa.istft(X, hop_length=hop, length=b0 - a0)
            ini = a - a0
            fin = min(ini + tramo, b0 - a0)
            salida[c, a:a + (fin - ini)] = y[ini:fin]
    return salida


def mezcla_final(voz_claudia, sr_claudia, voz_orig, musica, datos=None):
    """Voz convertida + música -> (2, n) a SR, lista para guardar."""
    v = librosa.resample(voz_claudia, orig_sr=sr_claudia, target_sr=SR)      # (n,) o (2, n) si tiene coro
    if v.ndim == 1:
        v = v[None, :]
    n = musica.shape[1]
    v = v[:, :n] if v.shape[1] >= n else np.pad(v, ((0, 0), (0, n - v.shape[1])))
    suave = suavizar_agudos()
    if suave:                                 # de-esser guiado por la voz original (agudos menos estridentes)
        t = time.time()
        v = igualar_brillo(v, voz_orig.mean(0), SR, datos)
        if datos is not None:
            datos['deesser_s'] = round(time.time() - t, 1)
    # que la voz de Claudia quede con el mismo volumen que tenía la voz original
    def rms_activo(a):
        a = np.abs(a)
        a = a[a > 1e-3]
        return float(np.sqrt(np.mean(a ** 2))) if len(a) else 0.0
    r_o, r_m = rms_activo(voz_orig.mean(0)), rms_activo(v.mean(0))
    if r_m > 0 and r_o > 0:
        v = v * min(r_o / r_m, 4.0)
    if voz_presente():                        # 27-11: opcional (metal): voz más adelante sin subir todo
        t = time.time()
        musica = apartar_musica(musica, v, SR)
        v = v * 10 ** (PRESENTE_VOZ_DB / 20)
        if datos is not None:
            datos['voz_presente'] = {'musica_db': -PRESENTE_MUSICA_DB, 'voz_db': PRESENTE_VOZ_DB,
                                     's': round(time.time() - t, 1)}
    final = musica + v
    if datos is not None:
        datos['pico_mezcla'] = round(float(np.abs(final).max()), 3)
    if suave:
        return terminar_mezcla(final, SR)     # limitador: picos raros bajo -1 dB sin bajar toda la canción
    pico = float(np.abs(final).max())
    if pico > 0:
        final = final * (0.89 / pico)        # pico a -1 dB: nunca satura
    return final


def _vocaloid(voz, sr, musica, tiempos, datos, formantes, prefijo):
    if not VOCALOID:
        return voz
    t = time.time()
    tt = {}
    datos = {} if datos is None else datos
    sintetica = _cortable(efecto_vocaloid, voz, sr, musica, SR, tt, datos, formantes)
    mezcla = VOC_MEZCLA
    # 27-11 (Master of Puppets a dúo, _antes_master_puppets): Segunda sola y el dúo no tenían la regla del 05-11 de Claudia
    # sola ("sin escala clara" -> el efecto salta entre notas: se baja a VOC_MEZCLA_DIFICIL). En el metal (riffs
    # cromáticos) no hay escala: el dúo cantó con el efecto entero. Medido en 7 tramos (informes\Voz y audio\
    # master_of_puppets_20261127.md): con 0,30 la dicción y los saltos de altura quedan IGUAL (44 % vs 43 %), así que
    # NO es claramente mejor: queda apagado. "canto_duo_mezcla_segura": true = aplicar la regla también aquí.
    if 'escala' in datos and not datos['escala'] and _config_claudia().get('canto_duo_mezcla_segura', False):
        nueva, motivo = _mezcla_segura(mezcla, None, sin_escala=True)
        if motivo:
            mezcla = nueva
            datos['vocoder_bajado'] = {'mezcla': mezcla, 'motivo': motivo}
            _log('%sbajé el efecto vocaloid a %.2f (%s)' % (prefijo.replace('_', ': ') if prefijo else '',
                                                          mezcla, motivo))
    salida = _mezclar_natural(sintetica, voz, mezcla)
    for k, v in tt.items():
        tiempos[prefijo + k] = v
    tiempos[prefijo + 'vocaloid'] = round(time.time() - t, 1)
    return salida


def _entrada_opcion_c(voz, voz16, carpeta, vid, guardar, prueba, tiempos):
    """Lo que oye RVC (opción C, 03-12): voz sin eco (con la 2.ª cantante protegida) y huecos rellenos, según
    "canto_voz_sin_eco" / "canto_rellenar_huecos". Claudia sola y, desde el 03-12 noche, también el dúo. Si algo
    falla, la voz tal cual."""
    entrada = voz16
    if voz_sin_eco():              # 03-12 noche 4, opcional: lo que oye Claudia, sin el eco del original
        te = time.time()
        _etapa('afinando', 'quitando el eco de la voz')
        try:
            estado.pop('sin_eco_protegido_s', None)
            seca = _quitar_eco(voz, carpeta, None if prueba else vid, guardar and not prueba)
            entrada = librosa.resample(seca.mean(0), orig_sr=SR, target_sr=16000).astype(np.float32)
            k = estado.get('sin_eco') or {}
            _log('voz sin eco en %.1f s (carga %s s, separar %s s, video %s MB; voz protegida %s s)' % (
                time.time() - te, k.get('carga_s'), k.get('separar_s'), k.get('gpu_pico_mb'),
                estado.get('sin_eco_protegido_s', 0)))
            del seca
        except Cancelado:
            raise
        except Exception as e:
            _log('no pude quitar el eco de la voz (%s); sigo con la voz tal cual' % str(e)[:200])
            entrada = voz16
        tiempos['sin_eco'] = round(time.time() - te, 1)
    if rellenar_huecos():          # 03-12 noche 4, opcional: sube los bajones cortos de la voz
        entrada = (entrada * _ganancia_huecos(entrada)).astype(np.float32)
    return entrada


def _cantar_segunda(convertidor, lock_gpu, voces, voz16, hz, musica, tiempos, datos_voc, lineas=None, desde=0.0,
                 al_convertir=None, entrada=None):
    """Segunda sola o el dúo. Devuelve (voz lista para mezclar, sr, tono de Claudia o Segunda, datos extra para la caché).
    Dúo: la tarjeta de video convierte de a una voz (las dos voces comparten HuBERT y RMVPE: no hace falta más
    memoria de video), pero mientras convierte a Segunda el procesador ya aplica el efecto vocaloid a Claudia.
    lineas/desde (27-11): letra con tiempos para los coros a dúo (partes_duo). al_convertir(): se llama cuando la
    tarjeta de video ya terminó de convertir (ahí se abre Whisper para medir la dicción del dúo)."""
    from concurrent.futures import ThreadPoolExecutor
    t = time.time()
    conv_in = voz16 if entrada is None else entrada   # 03-12 noche: lo que oye RVC (opción C); el reparto, voz16
    respaldo = voz16 if conv_in is not voz16 else None   # 04-12: caídas de RVC se rescatan desde la voz tal cual
    conv_t = cargador_segunda(convertidor, lock_gpu)
    tono_t = elegir_tono(hz, HZ_SEGUNDA, 'segunda')
    extra = {'tono_segunda': tono_t, 'modelo_segunda': _segunda['nombre']}
    if voces == 'segunda':
        estado['detalle'] = 'voz de Segunda, tono %+d' % tono_t
        voz_t, sr_t = convertir_voz(conv_t, lock_gpu, conv_in, tono_t, tag_base='segunda', respaldo16=respaldo)
        tiempos['conversion'] = round(time.time() - t, 1)
        return _vocaloid(voz_t, sr_t, musica, tiempos, datos_voc, SEGUNDA_FORMANTES, ''), sr_t, tono_t, extra
    tono_m = elegir_tono(hz, HZ_OBJETIVO, 'claudia')
    como = {}
    lista, quien = partes_duo(voz16, musica, lineas, desde, como)
    if como.get('coros_por') == 'letra':
        _log('coros a dúo por la letra (%d frases juntas, estribillos repetidos %d+ veces)' % (
            quien.count('ambas'), como['coros_letra']['repeticiones_min']))
    elif como.get('coros_por') == 'cantante':
        # 03-12 noche: cada una con el tono de SU cantante (la de Segunda puede ser más grave que la de Claudia)
        try:
            _, hz_m = calcular_tono(solo_lo_suyo(voz16, 16000, lista, quien, 'claudia'))
            tono_m = elegir_tono(hz_m, HZ_OBJETIVO, 'claudia') if hz_m else tono_m
            _, hz_t = calcular_tono(solo_lo_suyo(voz16, 16000, lista, quien, 'segunda'))
            tono_t = elegir_tono(hz_t, HZ_SEGUNDA, 'segunda') if hz_t else tono_t
            extra['tono_segunda'] = tono_t
            como['cantantes'].update(hz_claudia=hz_m, hz_segunda=hz_t)
        except Exception as e:
            _log('tono por cantante falló (%s)' % str(e)[:100])
        _log('dúo por cantante: Claudia %d frases, Segunda %d, juntas %d (parecido %.2f; tonos Claudia %+d, Segunda %+d)' % (
            quien.count('claudia'), quien.count('segunda'), quien.count('ambas'), como['cantantes']['parecido'], tono_m,
            tono_t))
    extra.update(como)
    extra.update(tono_claudia=tono_m, frases=len(lista), frases_claudia=quien.count('claudia'),
                 frases_segunda=quien.count('segunda'), frases_juntas=quien.count('ambas'),
                 # reparto exacto (cuadros de 10 ms): la chibi anima más a la que canta cada tramo (canto_envolvente.py)
                 partes=[[int(a), int(b), q] for (a, b), q in zip(lista, quien)])
    estado['detalle'] = 'dúo: %d frases (%d a dúo)' % (len(lista), quien.count('ambas'))
    voz_m, sr_m = convertir_voz(convertidor, lock_gpu, conv_in, tono_m, respaldo16=respaldo)
    tiempos['conversion_claudia'] = round(time.time() - t, 1)
    t = time.time()
    with ThreadPoolExecutor(1) as ex:
        futuro = ex.submit(convertir_voz, conv_t, lock_gpu, conv_in, tono_t, 'segunda', None, True, respaldo)
        voz_m = _vocaloid(solo_lo_suyo(voz_m, sr_m, lista, quien, 'claudia'), sr_m, musica, tiempos, datos_voc,
                          None, 'claudia_')
        voz_t, sr_t = futuro.result()
    tiempos['conversion_segunda'] = round(time.time() - t, 1)
    if al_convertir:
        try:
            al_convertir()
        except Exception:
            pass
    if sr_t != sr_m:
        voz_t = librosa.resample(voz_t, orig_sr=sr_t, target_sr=sr_m)
    voz_t = _vocaloid(solo_lo_suyo(voz_t, sr_m, lista, quien, 'segunda'), sr_m, musica, tiempos, {}, SEGUNDA_FORMANTES,
                      'segunda_')
    _etapa('mezclando', 'juntando las voces de las dos voces')
    return juntar_duo(voz_m, voz_t, sr_m, lista, quien), sr_m, tono_m, extra


# ---------- 2b. la letra guía el canto ("canto_guia_letra", 25-10-2026) ----------
# Pedido del usuario: "que busque la canción, y APARTE busque la letra, para que sepa qué cantar, y por último cómo
# se pronuncia". 1) la letra se busca siempre (letras.py, en paralelo con la descarga); 2) Whisper escucha 2 trozos
# de la voz separada y se compara con la letra: si no calza, se prueba el siguiente video de la búsqueda; 3) con
# Claudia sola se prueban en esos trozos 2-3 ajustes de dicción y se usa el que deja entender más palabras de la letra.
# Whisper corre en otro proceso (oido_canto.py, Python de Claudia) que vive solo durante esto. Detalle: guia_letra.py.
# Si algo falla o no hay letra, se canta como antes (nunca bloquea la canción).
GUIA_TROZOS = 2                     # trozos de voz que escucha Whisper
GUIA_TROZO_S = 20.0                 # segundos de cada trozo
GUIA_ESPERA_LETRA = 20.0            # máximo que se espera la letra después de separar la voz (s)
# ajustes de dicción que se prueban (con Claudia sola). indice = "index_influence" de RVC (menos = copia mejor la
# pronunciación original), mezcla = parte del efecto vocaloid (VOC_MEZCLA). El primero es el de siempre.
GUIA_VARIANTES = [
    {'nombre': 'actual', 'indice': None, 'mezcla': None},
    {'nombre': 'indice15', 'indice': 0.15, 'mezcla': None},
    {'nombre': 'vocoder30', 'indice': None, 'mezcla': 0.30},
    # 05-11 ("Dale Zelda Dale" enredada): voz de Claudia sin efecto vocaloid (sin "autotune"). Comparte la conversión
    # con 'actual': solo cuesta una escucha más de Whisper por trozo.
    {'nombre': 'natural', 'indice': None, 'mezcla': 0.0},
]
GUIA_MEJORA_MIN = 0.05              # otra variante solo si entiende >= 5 puntos más (y >= 2 palabras) que la actual
# 05-11: si la de siempre entiende menos de esto (%), basta con ganarle por GUIA_MEJORA_MIN_MALA palabras
GUIA_ACTUAL_MALA = 60.0
GUIA_MEJORA_MIN_MALA = 2.0
# 05-11: canción "difícil" -> se baja el efecto vocaloid al cantar la canción entera (ver _mezcla_segura)
VOC_PERDIDA_MAX = 20.0              # puntos de dicción que puede perder Claudia frente a la voz original
VOC_MEZCLA_DIFICIL = 0.30           # mezcla si pierde mucho O no hay escala
VOC_MEZCLA_MUY_DIFICIL = 0.0        # mezcla si pierde mucho Y no hay escala (voz de Claudia sin efecto)
DICCION_AVISO = 55.0                # bajo esto (%), Claudia avisa "esta me salió difícil"


def guia_activa():
    return bool(_config_claudia().get('canto_guia_letra', True))


def diccion_activa():
    """"canto_guia_diccion" (false por defecto desde la medición del 25-10: ningún ajuste ganó con claridad al de
    siempre en 6 canciones y cuesta ~24 s por canción nueva)."""
    return bool(_config_claudia().get('canto_guia_diccion', False))


class _HiloLetra:
    """letras.buscar en un hilo aparte (la letra es un paso propio del canto: se busca SIEMPRE, mientras se baja y
    separa la canción). esperar(máximo) -> letra (dict de letras.py) o None."""

    def __init__(self, vid, titulo, artista='', segundos=None):
        self.vid, self.res, self.t = vid, None, time.time()
        self.listo = threading.Event()

        def buscar_letra():
            try:
                self.res = _modulo('letras').buscar(vid, titulo, artista, segundos)
            except Exception:
                self.res = None
            self.t = round(time.time() - self.t, 1)
            self.listo.set()
        threading.Thread(target=buscar_letra, name='canto_letra', daemon=True).start()

    def esperar(self, maximo):
        fin = time.time() + maximo
        while not self.listo.is_set() and time.time() < fin:
            _revisar()
            self.listo.wait(0.2)
        return self.res if self.listo.is_set() else None


def _registrar_hijo(p):
    with _hijos_lock:
        _hijos.add(p)


def _quitar_hijo(p):
    with _hijos_lock:
        _hijos.discard(p)


def _oido():
    return _modulo('guia_letra').Oido(registrar=_registrar_hijo, quitar=_quitar_hijo)


def _precalentar_oido():
    """Lee en un hilo los archivos del modelo de Whisper de la guía (modelos\\...faster-whisper-<nombre>) para que
    queden en la memoria de Windows: al abrir oido_canto.py no espera al disco duro (25-10). Solo lectura de disco,
    nada en la tarjeta de video; si falla no pasa nada."""
    def leer():
        try:
            import glob
            cfg = _config_claudia()
            nombre = cfg.get('canto_guia_modelo') or cfg.get('modelo_voz') or 'large-v3-turbo'
            raiz = os.path.join(os.path.dirname(RVC_DIR), 'modelos')
            for ruta in glob.glob(os.path.join(raiz, 'models--*faster-whisper-%s' % nombre, 'snapshots', '*', '*')):
                with open(ruta, 'rb') as f:
                    while f.read(8 << 20):
                        if _cancelar.is_set():
                            return
        except Exception:
            pass
    threading.Thread(target=leer, name='precalentar_oido', daemon=True).start()


def _anotar_guia(vid, datos):
    """La verificación y la dicción elegida quedan en separadas\\<video>\\info.json (pedirla de nuevo, aunque sea con
    otra voz, no vuelve a escuchar). Solo números y nombres de ajustes: nunca la letra."""
    try:
        ruta = os.path.join(_sep_dir(vid), 'info.json')
        if os.path.isfile(ruta):
            info = cg.leer_json(ruta)
            if isinstance(info, dict):
                info['guia'] = datos
                cg.guardar_json(ruta, info)
    except Exception:
        pass


def _guia_guardada(vid):
    try:
        g = cg.leer_json(os.path.join(_sep_dir(vid), 'info.json')).get('guia')
        return g if isinstance(g, dict) and g.get('v') == 1 else None
    except Exception:
        return None


def verificar_letra(voz, letra, oido, carpeta, segundos=None):
    """¿La voz separada canta la letra encontrada? -> dict (sin la letra):
    {'veredicto': 'calza'|'no_calza'|'dudoso'|'sin_letra', 'puntaje', 'motivo', 'idioma', 'confianza', 'ventanas',
     'lineas' (letra corrida al audio, solo en memoria), 'oidos' (lo transcrito, solo en memoria), 'tokens'}"""
    G, L = _modulo('guia_letra'), _modulo('letras')
    dur = voz.shape[-1] / SR
    if not letra or not letra.get('lineas'):
        return {'veredicto': 'sin_letra', 'puntaje': None, 'motivo': 'no encontré la letra'}
    env = G.envolvente(voz, SR)
    elegida, desfase, conf, probadas = L._mejor_candidata(letra, env, segundos or dur)
    idioma = G.idioma_de(G.texto_de(elegida['lineas']))
    lineas = []
    if conf is not None and conf >= L.CONFIANZA_MIN:
        lineas = [[t + desfase, x] for t, x in elegida['lineas']]
    vent = G.ventanas_letra(lineas, dur, GUIA_TROZOS, GUIA_TROZO_S) if lineas else []
    if len(vent) < GUIA_TROZOS:
        vent = G.ventanas_voz(env, dur, GUIA_TROZOS, GUIA_TROZO_S)
    oidos = []
    for i, (a, b) in enumerate(vent):
        # solo el trozo a 16 kHz (25-10: antes la canción entera, ~6 s de CPU por nada)
        trozo = librosa.resample(voz[:, int(a * SR):int(b * SR)].mean(0), orig_sr=SR, target_sr=16000)
        o = oido.transcribir(trozo.astype(np.float32), carpeta, idioma=idioma, revisar=_revisar,
                             nombre='original%d' % i)
        oidos.append(o)
    if idioma is None:                  # letra en romaji u otro idioma sin detectar: el que oyó Whisper
        det = [o for o in oidos if o.get('prob', 0) >= 0.6]
        if det and G.escritura(G.texto_de(elegida['lineas'])) == 'latin' and det[0]['idioma'] not in ('ja', 'zh', 'ko'):
            idioma = det[0]['idioma']
    # todas las versiones de la letra encontradas (si una es de otra versión, igual cuenta)
    toda = ' '.join(G.texto_de(c['lineas']) for c in (letra.get('candidatos') or [elegida]) if c.get('lineas'))
    tok = G.tokens(toda, idioma)
    rs = []
    for o in oidos:
        rs.append({'idioma': o.get('idioma'), 'prob': o.get('prob'), 'calce': G.calce(G.tokens(o['texto'], idioma),
                                                                                   tok, idioma)})
    v, p, motivo = G.veredicto(rs, idioma)
    return {'veredicto': v, 'puntaje': p, 'motivo': motivo, 'idioma': idioma, 'confianza': conf,
            'ventanas': [[round(a, 1), round(b, 1)] for a, b in vent], 'lineas': lineas, 'oidos': oidos,
            'tokens': tok, 'calces': [r['calce'] for r in rs], 'candidatas': probadas}


_lock_diccion = threading.Lock()


def _ajustes_de(variante):
    ajustes = dict(variante.get('rvc') or {})
    if variante.get('indice') is not None:
        ajustes['index_influence'] = variante['indice']
    return ajustes or None


def _variantes_trozo(convertidor, lock_gpu, voz_v, mus_v, tono, variantes):
    """Un trozo de voz con cada variante de dicción, tal como sonará (sin música) -> {nombre: voz mono a 16 kHz}.
    Las variantes con los mismos ajustes de RVC comparten la conversión y el efecto vocaloid (lo lento, ~8 s por
    trozo de 20 s): cambiar solo la mezcla del vocoder cuesta casi nada."""
    v16 = librosa.resample(voz_v.mean(0), orig_sr=SR, target_sr=16000).astype(np.float32)
    hechos, sal = {}, {}
    for var in variantes:
        ajustes = _ajustes_de(var)
        clave = json.dumps(ajustes, sort_keys=True)
        if clave not in hechos:
            with _lock_diccion:         # convertir_voz deja sus ajustes en model_config['canto']: de a un trozo
                crudo, sr_c = convertir_voz(convertidor, lock_gpu, v16, tono, ajustes=ajustes, anunciar=False)
            sint = efecto_vocaloid(crudo, sr_c, mus_v, SR, None, {}, None, anunciar=False) if VOCALOID else None
            hechos[clave] = (crudo, sr_c, sint)
        crudo, sr_c, sint = hechos[clave]
        listo = crudo if sint is None else _mezclar_natural(
            sint, crudo, var['mezcla'] if var.get('mezcla') is not None else VOC_MEZCLA)
        sola = mezcla_final(listo, sr_c, voz_v, np.zeros_like(mus_v), {})
        sal[var['nombre']] = librosa.resample(sola.mean(0), orig_sr=SR, target_sr=16000).astype(np.float32)
    return sal


def afinar_diccion(convertidor, lock_gpu, voz, musica, tono, ver, oido, carpeta, variantes=None):
    """Prueba la dicción en los trozos ya escuchados y elige la variante que deja entender más palabras de la letra.
    -> {'elegida', 'indice', 'mezcla', 'pct': {variante: % de palabras entendidas}, 'original': %, 'palabras'} o None
    (sin referencia suficiente: queda la de siempre)."""
    G = _modulo('guia_letra')
    variantes = variantes or GUIA_VARIANTES
    idioma = ver.get('idioma')
    refs = []
    for i, (a, b) in enumerate(ver['ventanas']):
        if ver.get('lineas') and ver.get('veredicto') == 'calza':   # la letra corrida al audio: lo que se canta ahí
            ref = G.tokens(G.referencia(ver['lineas'], a, b), idioma)
        else:                           # sin tiempos que calcen: lo que Whisper entiende de la voz original
            ref = G.tokens(ver['oidos'][i]['texto'], idioma)
        refs.append(ref)
    total = sum(len(r) for r in refs)
    if total < 10:
        return None
    original = sum(G.acierto(r, G.tokens(o['texto'], idioma)) * len(r) for r, o in zip(refs, ver['oidos']))
    from concurrent.futures import ThreadPoolExecutor
    estado['detalle'] = 'probando %d ajustes de dicción' % len(variantes)
    # los trozos en paralelo (RVC se turna la tarjeta con lock_gpu; el efecto vocaloid usa núcleos distintos)
    with ThreadPoolExecutor(len(ver['ventanas'])) as ex:
        futuros = [ex.submit(_variantes_trozo, convertidor, lock_gpu, voz[:, int(a * SR):int(b * SR)],
                             musica[:, int(a * SR):int(b * SR)], tono, variantes) for a, b in ver['ventanas']]
        listos = [f.result() for f in futuros]
    pal = {}
    for var in variantes:
        suma = 0.0
        for i, ref in enumerate(refs):
            o = oido.transcribir(listos[i][var['nombre']], carpeta, idioma=idioma, revisar=_revisar,
                                 nombre='%s%d' % (var['nombre'], i))
            suma += G.acierto(ref, G.tokens(o['texto'], idioma)) * len(ref)
        pal[var['nombre']] = suma
    base = variantes[0]['nombre']
    mejor = max(pal, key=lambda k: (pal[k], k == base))
    margen = max(2.0, GUIA_MEJORA_MIN * total)
    if 100.0 * pal[base] / total < GUIA_ACTUAL_MALA:
        margen = GUIA_MEJORA_MIN_MALA   # 05-11: la de siempre sale muy mal: basta con ganarle por menos
    if mejor != base and (pal[mejor] - pal[base] < margen):
        mejor = base                    # diferencia chica (ruido de Whisper): se queda la de siempre
    elegida = next(v for v in variantes if v['nombre'] == mejor)
    return {'elegida': mejor, 'indice': elegida.get('indice'), 'mezcla': elegida.get('mezcla'), 'rvc': elegida.get('rvc'),
            'pct': {k: round(100 * x / total, 1) for k, x in pal.items()}, 'original': round(100 * original / total, 1),
            'palabras': total}


def _mezcla_segura(mezcla, dic, sin_escala=False):
    """05-11 ("Dale Zelda Dale": dicción 50 % vs 80,9 % de la original y sin escala -> voz enredada, tipo autotune
    fuerte). Si Claudia pierde >= VOC_PERDIDA_MAX puntos de dicción frente a la voz original, o la canción no tiene
    escala clara, se baja el efecto vocaloid: a VOC_MEZCLA_DIFICIL con una de las dos, a VOC_MEZCLA_MUY_DIFICIL con
    las dos. Nunca lo sube. -> (mezcla, motivo o None si no cambió)."""
    motivos = []
    if isinstance(dic, dict) and dic.get('elegida'):
        pct, orig = dic.get('pct') or {}, dic.get('original')
        actual = pct.get(dic['elegida'])
        if isinstance(orig, (int, float)) and isinstance(actual, (int, float)) and orig - actual >= VOC_PERDIDA_MAX:
            motivos.append('pierde %.1f puntos de dicción (%.1f %% vs %.1f %% original)' % (orig - actual, actual, orig))
    if sin_escala:
        motivos.append('sin escala clara')
    if not motivos:
        return mezcla, None
    tope = VOC_MEZCLA_MUY_DIFICIL if len(motivos) >= 2 else VOC_MEZCLA_DIFICIL
    if mezcla <= tope:
        return mezcla, None
    return tope, ' y '.join(motivos)


def _diccion_final(dic, mezcla):
    """% de palabras que se entienden con lo que quedó (la variante elegida; si después se bajó el efecto y esa
    mezcla también se midió con los mismos ajustes de RVC, esa medición). None si no se midió."""
    if not isinstance(dic, dict) or not dic.get('elegida'):
        return None
    pct = dic.get('pct') or {}
    usada = dic['mezcla'] if dic.get('mezcla') is not None else VOC_MEZCLA
    if usada != mezcla and dic.get('indice') is None and not dic.get('rvc'):
        for v in GUIA_VARIANTES:
            if v.get('indice') is None and not v.get('rvc') and v.get('mezcla') == mezcla and v['nombre'] in pct:
                return pct[v['nombre']]
    return pct.get(dic['elegida'])


def diccion_duo_activa():
    """27-11: medir la dicción del dúo (y avisar "me salió difícil" como con Claudia sola). "canto_duo_diccion"."""
    return bool(_config_claudia().get('canto_duo_diccion', True))


def _lineas_duo(ver, guia, hilo, voz, seg_video, vid, titulo, artista):
    """Letra con tiempos (segundos de la canción entera) para el dúo: la que ya corrió la guía o, si la guía venía
    guardada, la letra buscada alineada ahora con la voz. [] si no hay o no calza (nunca bloquea mucho)."""
    if ver is not None:
        return list(ver.get('lineas') or []) if ver.get('veredicto') != 'no_calza' else []
    if (guia or {}).get('veredicto') == 'no_calza':
        return []
    if hilo is None:
        hilo = _HiloLetra(vid, titulo, artista, seg_video)
    letra = hilo.esperar(GUIA_ESPERA_LETRA)
    if not letra or not letra.get('lineas'):
        return []
    G, L = _modulo('guia_letra'), _modulo('letras')
    elegida, desfase, conf, _ = L._mejor_candidata(letra, G.envolvente(voz, SR), seg_video or voz.shape[-1] / SR)
    if conf is None or conf < L.CONFIANZA_MIN:
        return []
    return [[t + desfase, x] for t, x in elegida['lineas']]


def diccion_duo(voz_duo, sr_duo, voz_orig, ver, guia, lineas, oido, carpeta, desde=0.0):
    """27-11: % de palabras de la letra que Whisper entiende en el dúo ya terminado (las dos voces juntas, sin
    música), en los mismos 2 trozos de 20 s que escuchó la guía. No convierte nada de nuevo: usa la voz del dúo
    que ya existe (solo cuesta abrir Whisper y 2 escuchas). -> {'pct', 'original', 'palabras'} o None."""
    G = _modulo('guia_letra')
    g = ver or guia or {}
    idioma = g.get('idioma')
    ventanas = g.get('ventanas') or []
    oidos = (ver or {}).get('oidos') or []
    calza = g.get('veredicto') == 'calza'
    refs, orig, trozos = [], 0.0, []
    dur = voz_orig.shape[-1] / SR
    for i, (a, b) in enumerate(ventanas):
        a, b = float(a) - desde, float(b) - desde
        if a < 0 or b > dur + 0.5:
            continue                                     # (pruebas: trozo fuera del pedazo cantado)
        if lineas and calza:
            ref = G.tokens(G.referencia([[t - desde, x] for t, x in lineas], a, b), idioma)
        elif i < len(oidos):
            ref = G.tokens(oidos[i]['texto'], idioma)
        else:
            continue
        if i < len(oidos):
            orig += G.acierto(ref, G.tokens(oidos[i]['texto'], idioma)) * len(ref)
        refs.append(ref)
        trozos.append((a, b))
    total = sum(len(r) for r in refs)
    if total < 10:
        return None
    suma = 0.0
    for k, ((a, b), ref) in enumerate(zip(trozos, refs)):
        v = voz_duo[..., int(a * sr_duo):int(b * sr_duo)]
        vo = voz_orig[:, int(a * SR):int(b * SR)]
        sola = mezcla_final(v, sr_duo, vo, np.zeros_like(vo), {})
        x16 = librosa.resample(sola.mean(0), orig_sr=SR, target_sr=16000).astype(np.float32)
        o = oido.transcribir(x16, carpeta, idioma=idioma, revisar=_revisar, nombre='duo%d' % k)
        suma += G.acierto(ref, G.tokens(o['texto'], idioma)) * len(ref)
    sal = {'pct': round(100 * suma / total, 1), 'palabras': total}
    if oidos:
        sal['original'] = round(100 * orig / total, 1)
    elif isinstance(g.get('diccion'), dict) and g['diccion'].get('original') is not None:
        sal['original'] = g['diccion']['original']
    return sal


def _anotar_dificil(sal, info):
    """05-11: pasa a la respuesta para Claudia la dicción final (%), si se bajó el efecto vocaloid y si la canción
    quedó "difícil" (dicción < DICCION_AVISO: Claudia avisa que puede sonar rara). Devuelve sal."""
    try:
        fin = (info or {}).get('diccion_final')
        if isinstance(fin, (int, float)):
            sal['diccion_final'] = fin
            sal['dificil'] = fin < DICCION_AVISO
        if (info or {}).get('vocoder_bajado'):
            sal['vocoder_bajado'] = info['vocoder_bajado']
    except Exception:
        pass
    return sal


def _otro_video(consulta, malos):
    """El siguiente video de la búsqueda (para cuando el primero no canta la letra) -> candidato o None."""
    import buscar_cancion
    try:
        r = buscar_cancion.elegir(consulta, revisar=_revisar, detalle=True)
    except Cancelado:
        raise
    except Exception:
        return None
    for c in (r or {}).get('candidatos') or []:
        if c['id'] in malos or c.get('descartado') or c.get('ajena') or c.get('sin_voz'):
            continue
        if c.get('cobertura', 0) < 0.5:
            continue
        c = dict(c)
        c['titulo_limpio'] = buscar_cancion.titulo_limpio(c['titulo'], c['artista'])
        c['artista_limpio'] = re.sub(r'\s*-\s*Topic$', '', c.get('artista') or '').strip()
        return c
    return None


# ---------- 2c. letra como APOYO: puerta por letra ("canto_letra_apoyo", 28-11-2026) ----------
# La letra NUNCA se canta con voz sintética: solo dice dónde canta la voz real. Donde no se canta, la voz separada baja
# a -40 dB antes de RVC (Claudia ya no "canta" el ruido entre frases). Prototipo 27-11: mezcla 9 % -> 24 % de palabras.
# Detalle: puerta_letra.py. Si algo falla o no calza, la voz queda tal cual (como antes).
def puerta_letra_activa():
    return bool(_config_claudia().get('canto_letra_apoyo', True))


# 03-12 noche 9 (Cry For Me x Jackpot: letra de lrclib con guía "dudoso" 0,512 < 0,55 => sin puerta; el usuario: "que
# se apoye en la letra que encontró"): "canto_letra_forzada" = lista de canciones (id del video, o título/consulta
# exactos, sin importar mayúsculas ni signos) que usan la puerta por letra aunque la guía salga "dudoso". No baja el
# umbral para las demás. Igual exige que la letra calce palabra a palabra (LETRA_FORZADA_MIN_CALCE, más que el 35 %
# normal) y las líneas que no calzan quedan abiertas enteras (puerta_letra.alinear). Nunca con "no_calza".
LETRA_FORZADA_MIN_CALCE = 0.5


def _norm_cancion(s):
    return ' '.join(re.sub(r'[^\w]+', ' ', str(s or '').lower()).split())


def letra_forzada(consulta=None, titulo=None, vid=None):
    """¿Esta canción está en "canto_letra_forzada"? (id del video exacto, o título/consulta iguales normalizados)"""
    lista = _config_claudia().get('canto_letra_forzada') or []
    if isinstance(lista, str):
        lista = [lista]
    nombres = {_norm_cancion(consulta), _norm_cancion(titulo)} - {''}
    for x in lista:
        x = str(x or '').strip()
        if not x:
            continue
        if (vid and x == vid) or _norm_cancion(x) in nombres:
            return True
    return False


# 03-12 noche 10 (el usuario: "que siempre use letras para apoyarse"): "canto_letra_siempre" (true por defecto) = TODAS
# las canciones con letra encontrada se tratan como las de "canto_letra_forzada": con guía "dudoso" igual se alinea la
# letra y se pone la puerta si calza >= LETRA_FORZADA_MIN_CALCE palabra a palabra (líneas que no calzan, abiertas).
# Nunca con "no_calza" ni sin letra; la letra nunca se canta. false = solo las de la lista.
def letra_siempre():
    return bool(_config_claudia().get('canto_letra_siempre', True))


def _puerta_guardada(vid):
    """Tramos de canto ya alineados antes (separadas\\<video>\\info.json, 'puerta_letra'): solo números."""
    try:
        p = cg.leer_json(os.path.join(_sep_dir(vid), 'info.json')).get('puerta_letra')
        return p if isinstance(p, dict) and p.get('v') == 1 and isinstance(p.get('tramos'), list) else None
    except Exception:
        return None


def _anotar_puerta(vid, tramos, forzada=False):
    try:
        ruta = os.path.join(_sep_dir(vid), 'info.json')
        if os.path.isfile(ruta):
            info = cg.leer_json(ruta)
            if isinstance(info, dict):
                info['puerta_letra'] = {'v': 1, 'tramos': tramos}
                if forzada:
                    info['puerta_letra']['forzada'] = True
                cg.guardar_json(ruta, info)
    except Exception:
        pass


def _puerta_por_letra(voz, ver, guia, oido, carpeta, vid=None, guardar=False, forzada=False, lineas_de=None):
    """-> (voz con la puerta o la misma, resumen sin letra ni tramos, o None). El resumen queda en guia['puerta'];
    los tramos (solo números) en info.json de la voz separada, así pedirla de nuevo no vuelve a escuchar.
    forzada (03-12, "canto_letra_forzada"): también con guía "dudoso"; lineas_de() da la letra con tiempos cuando la
    guía venía guardada (ver = None)."""
    P = _modulo('puerta_letra')
    info, tramos = None, None
    veredicto = (ver if ver is not None else guia or {}).get('veredicto')
    g = _puerta_guardada(vid) if (guardar and vid and guia.get('guardada')) else None
    if g and g.get('forzada') and not forzada and veredicto != 'calza':
        g = None                                         # se sacó de la lista: ya no se usa la puerta forzada
    lineas = None
    if g is None and oido is not None:
        if ver is not None and ver.get('lineas') and (veredicto == 'calza' or (forzada and veredicto == 'dudoso')):
            lineas = ver['lineas']
        elif ver is None and forzada and veredicto == 'dudoso' and lineas_de:
            lineas = lineas_de()
    if lineas:
        _etapa('escuchando', 'marcando dónde se canta con la letra')
        tope = float(_config_claudia().get('canto_letra_apoyo_max_s', 60))
        if forzada and veredicto != 'calza':
            tope = max(tope, 240.0)                      # la letra entera (canción pedida a propósito)
        info = P.alinear(voz, SR, lineas, oido, carpeta, idioma=(ver or guia).get('idioma'), revisar=_revisar,
                         tope_s=tope, G=_modulo('guia_letra'),
                         min_calce=LETRA_FORZADA_MIN_CALCE if (forzada and veredicto != 'calza') else None,
                         resamplear=lambda x, sr: librosa.resample(x, orig_sr=sr, target_sr=16000).astype(np.float32))
        tramos = info.pop('tramos', None)
        if forzada and veredicto != 'calza':
            info['forzada'] = True
            if tramos and info.get('calce', 0) < LETRA_FORZADA_MIN_CALCE:
                tramos = None
                info['motivo'] = 'letra forzada, pero calza poco palabra a palabra (%.0f %%)' % (
                    100 * info.get('calce', 0))
        if tramos and guardar and vid:
            _anotar_puerta(vid, tramos, forzada=bool(info.get('forzada')))
    elif g:
        tramos = g['tramos']                             # ya alineada antes (otra voz u otro pedido)
        info = dict(guia.get('puerta') or {}, guardada=True)
        if g.get('forzada'):
            info['forzada'] = True
    if info is None:
        return voz, None
    res = dict(info)
    if tramos:
        voz, est = P.aplicar(voz, SR, tramos)
        res.update(est, tramos=len(tramos))
    guia['puerta'] = {k: v for k, v in res.items() if k != 'guardada'}
    return voz, res


def _publico(ver):
    """Lo que se guarda/devuelve de la verificación (sin letra ni lo transcrito)."""
    return {k: ver.get(k) for k in ('veredicto', 'puntaje', 'motivo', 'idioma', 'confianza', 'ventanas', 'calces')
            if k in ver}


def _probar_otro(consulta, vid_malo, oido, carpeta, guardar):
    """El video elegido no canta la letra: prueba el siguiente de la búsqueda (baja, separa y escucha).
    -> (vid, titulo, artista, segundos, voz, musica, ver) si ESE sí calza; si no, None."""
    alt = _otro_video(consulta, {vid_malo})
    if not alt:
        return None
    vid, titulo, artista, seg = alt['id'], alt['titulo_limpio'], alt['artista_limpio'], alt.get('segundos')
    hilo = _HiloLetra(vid, titulo, artista, seg)
    sep = leer_separadas(vid) if guardar else None
    vieja = None
    if sep and separada_vieja(vid):                     # hecha con htdemucs: se rehace con Kim (04-11)
        vieja, sep = sep, None
    if sep:
        voz, musica, _ = sep
    else:
        voz, musica, _ = _separar_video(vid, titulo, carpeta, guardar, vieja)
    medida = medir_voz(voz, musica)
    if guardar:
        cg.anotar_voz(vid, medida)
    if medida['instrumental']:
        return None
    _etapa('letra', 'buscando la letra del otro video')
    letra = hilo.esperar(GUIA_ESPERA_LETRA)
    _etapa('escuchando', 'revisando el otro video')
    ver = verificar_letra(voz, letra, oido, carpeta, seg)
    if ver['veredicto'] != 'calza':
        return None
    return vid, titulo, artista, seg, voz, musica, ver


def _guiar(consulta, vid, titulo, artista, seg_video, voz, musica, hilo, carpeta, guardar, voces, oido, tiempos,
           prueba=None):
    """Pasos 2 y 3 del canto con letra: espera la letra, verifica que la voz la cante y, si no, prueba otro video.
    -> {'guia': resumen (sin letra), 'ver': verificación completa (en memoria) o None, 'aviso', 'cambio'}.
    La dicción (paso 4) la hace cantar() con Claudia sola, porque necesita el tono."""
    previa = _guia_guardada(vid) if guardar else None
    if previa and previa.get('veredicto') in ('calza', 'dudoso') and (
            voces != 'claudia' or ('diccion' in previa and (previa.get('diccion_probada') or not diccion_activa()))):
        g = dict(previa)
        g['guardada'] = True                             # ya escuchada antes (otra voz u otro pedido)
        return {'guia': g}
    oido.abrir()                                         # Whisper carga (~4 s) mientras termina de llegar la letra
    _etapa('letra', 'buscando la letra')
    t = time.time()
    letra = hilo.esperar(GUIA_ESPERA_LETRA) if hilo else None
    tiempos['guia_letra'] = round(time.time() - t, 1)
    if not letra or not letra.get('lineas'):
        oido.cerrar()
        llego = bool(hilo and hilo.listo.is_set())
        return {'guia': {'v': 1, 'veredicto': 'sin_letra',
                         'motivo': 'no encontré la letra' if llego else 'la letra no llegó a tiempo'}}
    _etapa('escuchando', 'revisando que la voz cante la letra')
    t = time.time()
    ver = verificar_letra(voz, letra, oido, carpeta, seg_video)
    tiempos['guia_verificar'] = round(time.time() - t, 1)
    if getattr(oido, 't_carga', None) is not None:
        tiempos['guia_whisper_carga'] = oido.t_carga     # desde que se abrió (25-10: ahora al empezar a preparar)
    sal = {'ver': ver}
    extra = {}
    if ver['veredicto'] == 'no_calza' and (not prueba or prueba.get('otro_video')) and \
            _config_claudia().get('canto_guia_otro_video', True):
        t = time.time()
        otro = _probar_otro(consulta, vid, oido, carpeta, guardar)
        tiempos['guia_otro_video'] = round(time.time() - t, 1)
        if otro:
            vid2, titulo2, artista2, seg2, voz2, musica2, ver2 = otro
            extra['otro_video'] = {'antes': vid, 'puntaje_antes': ver.get('puntaje')}
            sal.update(ver=ver2, cambio=(vid2, titulo2, artista2, seg2, voz2, musica2),
                       aviso='El primer video que encontré no cantaba esa letra, así que usé otro.')
            ver = ver2
            estado['titulo'] = titulo2
            estado['artista'] = {'trabajo': estado.get('trabajo'), 'nombre': artista2}
            estado['segundos_video'] = seg2
            if guardar:
                _anotar_indice(consulta, vid2, titulo2, artista2, seg2)
            vid = vid2
        else:
            # ningún otro calza: lo más probable es que la letra encontrada sea la de otra canción con el mismo
            # nombre; se canta el primero, como antes
            extra['otro_video'] = 'ninguno calzó'
    g = dict(_publico(ver), v=1, **extra)
    if guardar and voces != 'claudia' and g.get('veredicto') in ('calza', 'dudoso'):
        _anotar_guia(vid, g)                             # con Claudia sola se guarda después de elegir la dicción
    sal['guia'] = g
    return sal


# ---------- todo junto ----------
def cantar(consulta, convertidor, lock_gpu, voces='claudia', prueba=None, trabajo=None):
    """voces: 'claudia' (como siempre), 'segunda' (canta solo Segunda) o 'duo' (las dos voces se alternan; coros a dúo).
    prueba (solo para pruebas): {'desde': s, 'segundos': s, 'carpeta': ruta} = corta la canción, la deja en esa
    carpeta y no usa ni toca la caché."""
    consulta = (consulta or '').strip()
    voces = voces if voces in VOCES else 'claudia'
    if not consulta:
        return {'ok': False, 'error': 'No me dijiste qué canción quieres.'}
    # claudia / segunda / duo (y Claudia en octavas o libre) y cada versión del efecto son canciones distintas
    modo_tono = modo_tono_claudia()
    version = version_efecto(voces=voces)               # con agudos suaves: otra versión (se rehace)
    clave = cg.clave(consulta, voces, version, modo_tono)
    guardar = guardar_canciones() and not prueba       # "canciones_guardar_horas" > 0: se guarda (24 h por defecto)
    if guardar:
        c = cg.buscar_guardada(consulta, voces, modo_tono, version)   # vigente; la renueva
        if c:
            estado.update(etapa='listo', consulta=consulta, titulo=c.get('titulo'), detalle='ya la tenía guardada')
            _letra(c.get('id'), c.get('titulo'), c.get('artista', ''), c.get('segundos_video'), archivo=c['archivo'])
            _letra(c.get('id'), c.get('titulo'), c.get('artista', ''), c.get('segundos_video'))
            return _anotar_dificil(dict(ok=True, archivo=c['archivo'], titulo=c.get('titulo'),
                                        segundos=c.get('segundos'), tono=c.get('tono'), desde_cache=True,
                                        voces=voces), c)
    if not _ocupado.acquire(blocking=False):
        # la anterior se está cancelando ("detente" y al tiro otro "canta"): se espera a que termine de soltar todo
        if not (_cancelar.is_set() and _ocupado.acquire(timeout=20)):
            return {'ok': False, 'error': 'Ya estoy preparando otra canción; espera a que termine.'}
    _esperar_sueltos()                  # lo que quedó terminando de una canción cancelada (pocos segundos)
    _cancelar.clear()
    _caidas_rvc.clear()
    t0 = time.time()
    tiempos = {}
    estado.update(etapa='buscando', consulta=consulta, titulo=None, detalle='', inicio=t0, tiempos=tiempos,
                  trabajo=trabajo or ('%x' % int(t0 * 1000)), cancelado_en=None, t_cancelar=None,
                  separador=None, separador_error=None, kim=None)
    os.makedirs(CANCIONES_TMP, exist_ok=True)
    # descarga de yt-dlp y wav intermedios: carpeta propia que se borra al final (también si algo falla)
    carpeta = tempfile.mkdtemp(prefix='cancion_', dir=TEMPORAL if guardar else CANCIONES_TMP)
    destino, listo = None, False
    oido = None                                          # Whisper de la guía de letra (proceso aparte)
    try:
        t = time.time()
        cache = _leer_cache() if guardar else {}
        ind = cg.leer_json(cg.INDICE).get(_clave(consulta)) if guardar else None
        if isinstance(ind, dict) and ind.get('id') and os.path.isdir(_sep_dir(ind['id'])):
            vid, titulo = ind['id'], ind.get('titulo') or consulta      # ya la busqué antes: sin internet
            estado['titulo'] = titulo
            artista, seg_video = ind.get('artista') or '', ind.get('segundos')
        else:
            estado['segundos_video'] = None
            vid, titulo = buscar(consulta)
            artista = (estado.get('artista') or {}).get('nombre') or ''
            seg_video = estado.get('segundos_video')
            if guardar:
                _anotar_indice(consulta, vid, titulo, artista, seg_video)
        usar_guia = guia_activa() and (not prueba or prueba.get('guia'))
        hilo_letra = None
        if usar_guia:                                    # la letra es un paso propio del canto (25-10): siempre
            hilo_letra = _HiloLetra(vid, titulo, artista, seg_video)
        else:
            _letra(vid, titulo, artista, seg_video)      # la letra, en paralelo (letras.py), solo para el globo
        # otra consulta (u otro día) pudo hacer el mismo video con las mismas voces: reutilizar
        for v in cache.values():
            if (isinstance(v, dict) and v.get('id') == vid and v.get('version', 'v1') == version
                    and v.get('voces', 'claudia') == voces and not cg.instrumental(vid)
                    and (voces != 'claudia' or v.get('octavas', True) == (modo_tono != 'libre'))
                    and os.path.exists(v.get('archivo', ''))):
                cache[clave] = v
                _guardar_cache(cache)
                cg.renovar(v['archivo'])
                _letra(vid, titulo, artista, seg_video, archivo=v['archivo'])
                estado.update(etapa='listo', detalle='ya la tenía guardada')
                return _anotar_dificil(dict(ok=True, archivo=v['archivo'], titulo=v.get('titulo'),
                                            segundos=v.get('segundos'), tono=v.get('tono'), desde_cache=True,
                                            voces=voces), v)
        if usar_guia:
            # 25-10 (_antes_letra_globo): "Bailando solo" tardó 51 s en verificar la letra (debían ser ~5): Whisper
            # (oido_canto.py) cargaba su modelo de 1,6 GB desde el disco D: (disco duro) recién después de Demucs.
            # Ahora, mientras se baja y separa, el modelo se lee a la memoria de Windows (solo disco, sin tarjeta de
            # video) y Whisper carga rápido después. "canto_guia_oido_temprano" true = abrir Whisper ya (usa ~1 GB
            # de memoria de video junto con Demucs: por eso viene apagado).
            previa = _guia_guardada(vid) if guardar else None
            if not (previa and previa.get('veredicto') in ('calza', 'dudoso')):
                if _config_claudia().get('canto_guia_oido_temprano', False):
                    oido = _oido()
                    try:
                        oido.abrir()
                    except Exception:
                        oido = None
                else:
                    _precalentar_oido()
        separadas = leer_separadas(vid) if guardar else None
        vieja = None
        if separadas and separada_vieja(vid):            # separada con htdemucs y ahora toca Kim (04-11): rehacer
            vieja, separadas = separadas, None
            _log('"%s" estaba separada con htdemucs: la separo de nuevo con Kim' % titulo)
        tiempos['busqueda_y_descarga'] = round(time.time() - t, 1)
        t = time.time()
        if separadas:                                    # voz y música ya separadas: ni bajar ni separar
            voz, musica, _ = separadas
            usado = separador_de(vid) or 'demucs'
            estado['detalle'] = 'ya tenía la voz separada'
            tiempos['separacion'] = round(time.time() - t, 1)
        else:
            precalentar_kim()                            # el modelo de Kim se lee del disco mientras baja
            # baja, separa (Kim o, si falla, htdemucs) y guarda con la marca del separador
            voz, musica, usado = _separar_video(vid, titulo, carpeta, guardar, vieja, tiempos)
            tiempos['busqueda_y_descarga'] = round(time.time() - t0 - tiempos.get('separacion', 0.0), 1)
        _revisar()
        estado['separador'] = usado
        medida = medir_voz(voz, musica)                  # instrumental: no hay nada que cantar (25-10)
        estado['voz_medida'] = medida
        if guardar:
            cg.anotar_voz(vid, medida)
        if medida['instrumental'] and not prueba:
            raise error_instrumental(consulta, titulo, artista)
        # la letra guía el canto (25-10-2026): ¿la voz canta esa letra? (si no, otro video) y qué dicción usar
        guia, ver, aviso = {}, None, None
        datos_puerta = None                              # 28-11: resumen de la puerta por letra (sin letra)
        if usar_guia:
            t = time.time()
            if oido is None:
                oido = _oido()
            try:
                g = _guiar(consulta, vid, titulo, artista, seg_video, voz, musica, hilo_letra, carpeta, guardar,
                           voces, oido, tiempos, prueba)
                guia, ver, aviso = g['guia'], g.get('ver'), g.get('aviso')
                if g.get('cambio'):                      # el primer video no cantaba la letra: se usa el otro
                    vid, titulo, artista, seg_video, voz, musica = g['cambio']
            except Cancelado:
                raise
            except Exception as e:                       # la guía es apoyo: si falla, se canta como antes
                guia = {'error': str(e)[:150]}
            tiempos['guia'] = round(time.time() - t, 1)
            estado['guia'] = _publico(ver) if ver else guia
        # 28-11: letra como APOYO (puerta por letra): calla la voz separada donde la letra dice que no se canta.
        # Nunca canta la letra; si no hay letra que calce o algo falla, la voz queda tal cual (como antes).
        if usar_guia and isinstance(guia, dict) and puerta_letra_activa() and (not prueba or prueba.get('puerta', True)):
            t = time.time()
            try:
                forzada = letra_forzada(consulta, titulo, vid)     # 03-12: "canto_letra_forzada"
                forzada = forzada or letra_siempre()               # 03-12 noche 10: "canto_letra_siempre"
                voz_antes = voz
                voz, res = _puerta_por_letra(
                    voz, ver, guia, oido, carpeta, vid, guardar, forzada=forzada,
                    lineas_de=lambda: _lineas_duo(ver, guia, hilo_letra, voz_antes, seg_video, vid, titulo, artista))
                del voz_antes
                if res:
                    datos_puerta = res
                    if res.get('callado_s') is not None:
                        _log('"%s": puerta por letra%s: %s s callados de %s (%d tramos, %s/%s palabras, fuera %s dB)' % (
                            titulo, ' (letra forzada)' if res.get('forzada') else '', res.get('callado_s'),
                            res.get('total_s'), res.get('tramos', 0),
                            res.get('encontradas'), res.get('palabras'), res.get('fuera_db')))
                    else:
                        _log('"%s": sin puerta por letra (%s)' % (titulo, res.get('motivo') or 'sin tramos'))
                    if guardar and voces != 'claudia' and not guia.get('guardada'):
                        _anotar_guia(vid, guia)          # con Claudia sola se guarda más abajo, junto con la dicción
            except Cancelado:
                raise
            except Exception as e:                       # apoyo: si falla, se canta como antes
                datos_puerta = {'error': str(e)[:150]}
                _log('puerta por letra falló (%s): canto como antes' % str(e)[:100])
            tiempos['puerta_letra'] = round(time.time() - t, 1)
        # 03-12 noche 6 (Cry For Me x Jackpot, letra "dudosa" = sin puerta): la intro traía un zumbido de la música
        # (una nota fija, ~140 Hz, -25 a -33 dB) y Claudia lo "cantaba". Sin puerta, si la letra trae tiempos, antes de
        # la primera línea se calla lo DÉBIL (lo fuerte, canto de verdad, no se toca). Va con "canto_rellenar_huecos".
        # Si la guía venía guardada (ver = None), la letra se alinea ahora igual que para el dúo.
        if (voces in ('claudia', 'duo') and rellenar_huecos() and usar_guia and not prueba
                and not (datos_puerta and datos_puerta.get('callado_s') is not None)):
            try:
                lineas_intro = _lineas_duo(ver, guia, hilo_letra, voz, seg_video, vid, titulo, artista)
                primera = min(float(t) for t, _ in lineas_intro) if lineas_intro else None
                callado = 0.0
                if primera:
                    voz, callado = _callar_intro_debil(voz, primera)
                if callado:
                    _log('"%s": sin puerta: callé %.1f s débiles antes de la primera línea (%.1f s)' % (
                        titulo, callado, primera))
            except Exception as e:
                _log('no pude callar la intro (%s)' % str(e)[:120])
        voz_entera, musica_entera = voz, musica         # la dicción se prueba sobre la canción entera
        if prueba:                                       # pruebas: solo un trozo de la canción
            a = int(float(prueba.get('desde', 0)) * SR)
            b = a + int(float(prueba.get('segundos', 30)) * SR)
            voz, musica = voz[:, a:b], musica[:, a:b]
        t = time.time()
        voz16 = librosa.resample(voz.mean(0), orig_sr=SR, target_sr=16000).astype(np.float32)
        tono, hz = calcular_tono(voz16)
        datos_voc, extra = {}, {}
        if voces == 'claudia':
            if modo_tono_claudia() != 'libre':
                tono = elegir_tono(hz, HZ_OBJETIVO, 'claudia')   # en octavas: la voz queda afinada con la pista
            dic = guia.get('diccion') if 'diccion' in guia else None
            if usar_guia and ver and ver.get('veredicto') in ('calza', 'dudoso'):
                probar = bool(ver.get('oidos')) and diccion_activa()
                if probar:
                    # dicción guiada por la letra: 2-3 ajustes en los trozos ya escuchados, gana el que más se entiende
                    _etapa('afinando', 'probando la dicción con la letra')
                    td = time.time()
                    try:
                        dic = afinar_diccion(convertidor, lock_gpu, voz_entera, musica_entera, tono, ver, oido,
                                             carpeta)
                    except Cancelado:
                        raise
                    except Exception as e:
                        dic = {'error': str(e)[:150]}
                    tiempos['guia_diccion'] = round(time.time() - td, 1)
                guia['diccion'] = dic
                guia['diccion_probada'] = probar
                if guardar:
                    _anotar_guia(vid, guia)
            if oido is not None:
                oido.cerrar()                            # suelta Whisper antes de convertir la canción entera
            ajustes, mezcla_voc = None, VOC_MEZCLA
            if filtro_preferido():                       # 03-12: "le falta el filtro" (ver _preferir_filtro)
                dic2 = _preferir_filtro(dic)
                if dic2 is not dic:
                    _log('"%s": conservo el filtro vocaloid (%s %.1f %% vs natural %.1f %%: empate)' % (
                        titulo, dic2['elegida'], dic2['pct'][dic2['elegida']], dic2['pct'][dic['elegida']]))
                    dic = dic2
            if isinstance(dic, dict) and dic.get('elegida'):
                ajustes = dict(dic.get('rvc') or {})
                if dic.get('indice') is not None:
                    ajustes['index_influence'] = dic['indice']
                ajustes = ajustes or None
                if dic.get('mezcla') is not None:
                    mezcla_voc = dic['mezcla']
                datos_voc['diccion'] = dic['elegida']
            # 05-11: canción difícil (Claudia pierde mucha dicción frente a la original) -> menos efecto vocaloid
            mezcla_base = mezcla_voc
            mezcla_voc, motivo_voc = _mezcla_segura(mezcla_base, dic)
            estado['detalle'] = 'tono %+d' % tono
            t = time.time()
            entrada = _entrada_opcion_c(voz, voz16, carpeta, vid, guardar, prueba, tiempos)
            if entrada_limpia():           # 03-12 noche 3, opcional: sin ronquera antes de RVC
                # revisión 03-12: se re-sintetiza la entrada de la opción C (antes partía de voz16 y la botaba)
                try:
                    entrada = _voz_sin_ronquera(entrada, convertidor, lock_gpu)
                except Cancelado:
                    raise
                except Exception as e:
                    _log('no pude quitar la ronquera (%s); sigo con la voz tal cual' % str(e)[:200])
            voz_claudia, sr_m = convertir_voz(convertidor, lock_gpu, entrada, tono, ajustes=ajustes,
                                         respaldo16=voz16 if entrada is not voz16 else None)
            tiempos['conversion'] = round(time.time() - t, 1)
            if VOCALOID and mezcla_voc > 0:
                t = time.time()
                natural = voz_claudia
                sin_eco = filtro_sin_eco()                   # 03-12: "mucho eco del filtro" (opcional)
                sintetica = _cortable(efecto_vocaloid, voz_claudia, sr_m, musica, SR, tiempos, datos_voc, None, True,
                                      not sin_eco)
                # 05-11: sin escala clara el efecto salta entre notas: se baja (y más si además pierde dicción)
                if 'escala' in datos_voc and not datos_voc['escala']:
                    mezcla_voc, m2 = _mezcla_segura(mezcla_base, dic, sin_escala=True)
                    motivo_voc = m2 or motivo_voc
                    mezcla_voc = _piso_filtro(mezcla_voc, mezcla_base)      # 03-12: "le falta el filtro"
                voz_claudia = _mezclar_coherente(sintetica, natural, mezcla_voc, sr_m) if sin_eco else \
                    _mezclar_natural(sintetica, natural, mezcla_voc)
                tiempos['vocaloid'] = round(time.time() - t, 1)
            if motivo_voc:
                datos_voc['vocoder_bajado'] = {'mezcla': mezcla_voc, 'motivo': motivo_voc}
                _log('"%s": bajé el efecto vocaloid a %.2f (%s)' % (titulo, mezcla_voc, motivo_voc))
            fin = _diccion_final(dic, mezcla_voc)
            if fin is not None:
                datos_voc['diccion_final'] = fin
        else:
            if oido is not None:
                oido.cerrar()
            # 27-11 (_antes_duo_coros): a dúo, coros por los estribillos de la letra y dicción medida como con Claudia
            lineas, desde = [], (float(prueba.get('desde', 0)) if prueba else 0.0)
            medir = voces == 'duo' and usar_guia and diccion_duo_activa() and (ver is not None or guia.get('ventanas'))
            if voces == 'duo' and ((coros_letra_activo() and (usar_guia or _config_claudia().get('canto_letra', True)))
                                   or medir):
                t = time.time()
                try:
                    lineas = _lineas_duo(ver, guia, hilo_letra, voz_entera, seg_video, vid, titulo, artista)
                except Cancelado:
                    raise
                except Exception as e:
                    _log('sin letra para el dúo (%s)' % str(e)[:100])
                tiempos['duo_letra'] = round(time.time() - t, 1)
            oido_duo = []

            def abrir_oido_duo():                        # Whisper carga mientras el procesador hace el vocaloid
                nonlocal oido
                if medir:
                    oido = _oido()                       # uno nuevo (el de la guía ya se cerró)
                    oido_duo.append(oido)
                    oido.abrir()
            entrada = _entrada_opcion_c(voz, voz16, carpeta, vid, guardar, prueba, tiempos)   # 03-12 noche
            voz_claudia, sr_m, tono, extra = _cantar_segunda(convertidor, lock_gpu, voces, voz16, hz, musica, tiempos,
                                                       datos_voc, lineas, desde, abrir_oido_duo, entrada)
            del entrada
            if oido_duo:                                 # (si algo falla antes, el finally de cantar lo cierra)
                td = time.time()
                try:
                    _etapa('afinando', 'midiendo la dicción del dúo')
                    dd = diccion_duo(voz_claudia, sr_m, voz, ver, guia, lineas, oido, carpeta, desde)
                    if dd:
                        datos_voc['diccion_duo'] = dd
                        datos_voc['diccion_final'] = dd['pct']
                        _log('"%s": dicción del dúo %.1f %%%s' % (titulo, dd['pct'], ' (original %.1f %%)' % dd[
                            'original'] if dd.get('original') is not None else ''))
                except Cancelado:
                    raise
                except Exception as e:                   # medir es apoyo: si falla, se canta igual
                    _log('no pude medir la dicción del dúo (%s)' % str(e)[:100])
                finally:
                    oido.cerrar()
                tiempos['duo_diccion'] = round(time.time() - td, 1)
        _revisar()
        t = time.time()
        nombre = _nombre_seguro(titulo) + {'claudia': '', 'segunda': ' Segunda', 'duo': ' las dos voces'}[voces]
        nombre += ' vocaloid' if VOCALOID else ''
        destino_dir = prueba.get('carpeta', CANCIONES_TMP) if prueba else (CANCIONES if guardar else CANCIONES_TMP)
        os.makedirs(destino_dir, exist_ok=True)
        destino = os.path.join(destino_dir, nombre + '.mp3')
        if os.path.exists(destino) and not prueba:
            destino = os.path.join(destino_dir, '%s %s.mp3' % (nombre, hashlib.md5(vid.encode()).hexdigest()[:6]))
        if susurros_activos():                           # 03-12 noche: los susurros, susurrados (sin nota)
            try:
                tag = 'segunda' if voces == 'segunda' else 'claudia'
                d = _altura_conv.get(tag)
                if d is not None and (d['f0'] >= 0).any():
                    tramos = tramos_susurro(d['x16'], d['f0'])
                    duenos = [tag] * len(tramos)
                    if voces == 'duo' and tramos:
                        duenos = _duenos_susurro(tramos, d['x16'])
                        if extra.get('partes'):
                            extra['partes'] = _partes_con_susurros(extra['partes'], tramos, duenos)
                    voz_claudia, puesto = poner_susurros(voz_claudia, sr_m, voz, SR, tramos, d['x16'], d['f0'], duenos)
                    if puesto:
                        datos_voc['susurros'] = [[round(a, 2), round(b, 2), q] for (a, b), q in zip(tramos, duenos)]
                        _log('"%s": %d susurros (%.1f s) dichos susurrando: %s' % (
                            titulo, len(tramos), puesto, ', '.join('%.1f-%.1f %s' % (a, b, q) for (a, b), q in
                                                                    zip(tramos, duenos))[:300]))
            except Cancelado:
                raise
            except Exception as e:                       # apoyo: si falla, como antes
                _log('susurros: no pude (%s)' % str(e)[:150])
        _altura_conv.clear()
        if _caidas_rvc:                                  # 04-12: tramos que RVC dejaba mudos, rescatados
            datos_voc['caidas_rvc'] = dict(_caidas_rvc)
        segundos = mezclar(voz_claudia, sr_m, voz, musica, destino, carpeta, datos_voc)
        _revisar()                                       # último punto: después ya queda en cache.json
        del voz, musica, voz_claudia
        tiempos['mezcla'] = round(time.time() - t, 1)
        tiempos['total'] = round(time.time() - t0, 1)
        usado = (separador_de(vid) if guardar else None) or estado.get('separador') or 'demucs'
        if usado != 'kim' and separador_elegido() == 'kim':
            # Kim falló y se hizo con htdemucs: se guarda como versión sin Kim, así la próxima vez se rehace con Kim
            version = version_efecto('demucs', voces)
            clave = cg.clave(consulta, voces, version, modo_tono)
        info = dict(archivo=destino, titulo=titulo, segundos=round(segundos, 1), tono=tono, hz_original=hz,
                    id=vid, tiempos=tiempos, version=version, creada=time.time(), artista=artista,
                    segundos_video=seg_video, separador=usado, **datos_voc)
        if voces != 'claudia':
            info.update(voces=voces, **extra)
        else:
            info['octavas'] = modo_tono != 'libre'
        if guia:
            info['guia'] = guia                          # solo números y nombres (nunca la letra)
        if datos_puerta:
            info['puerta_letra'] = datos_puerta          # 28-11: segundos callados, palabras halladas (sin letra)
        if guardar:
            cache = _leer_cache()
            cache[clave] = info
            _guardar_cache(cache)
            # 03-12 (_antes_chibi_canto_fluido): línea de tiempo de la chibi (linea_canto.py: dónde canta Claudia de verdad,
            # dónde solo hay música y los golpes), en un hilo aparte (~1-2 s, solo procesador): no demora la canción.
            # Si falla, Claudia la calcula la primera vez que la cante.
            if _config_claudia().get('canto_linea_tiempo', True):
                def _linea(ruta=destino, datos=dict(info)):
                    try:
                        _modulo('linea_canto').obtener(ruta, datos)
                    except Exception as e:
                        _log('línea de tiempo de la chibi: no pude (%s)' % str(e)[:100])
                threading.Thread(target=_linea, daemon=True).start()
        if not prueba:
            _letra(vid, titulo, artista, seg_video, archivo=destino)
        estado.update(etapa='listo', detalle='')
        listo = True
        sal = dict(ok=True, archivo=destino, titulo=titulo, segundos=round(segundos, 1), tono=tono,
                   desde_cache=False, tiempos=tiempos, voces=voces, temporal=not guardar, separador=usado, **extra)
        if estado.get('separador_error'):
            sal['separador_error'] = estado['separador_error']
        if guia:
            sal['guia'] = guia
        if aviso:
            sal['aviso'] = aviso                         # Claudia lo dice antes de cantar (p. ej. "usé otro video")
        _anotar_dificil(sal, info)
        return sal
    except Cancelado:
        en = estado.get('cancelado_en') or estado.get('etapa')
        estado.update(etapa='cancelado', detalle='cancelada en la etapa %s' % en)
        return {'ok': False, 'cancelado': True, 'etapa': en, 'error': 'Cancelaste la canción.'}
    except ErrorCanto as e:
        if _cancelar.is_set():                           # p. ej. ffmpeg muerto al cancelar
            estado.update(etapa='cancelado', detalle='cancelada')
            return {'ok': False, 'cancelado': True, 'etapa': estado.get('cancelado_en'), 'error': 'Cancelaste la canción.'}
        estado.update(etapa='error', detalle=str(e))
        if getattr(e, 'sugerencia', None):               # buscar(): "¿Te sirve Y?" (solo canciones, 24-10)
            return {'ok': False, 'error': str(e), 'sugerencia': e.sugerencia}
        return {'ok': False, 'error': str(e)}
    except Exception as e:
        if _cancelar.is_set():
            estado.update(etapa='cancelado', detalle='cancelada')
            return {'ok': False, 'cancelado': True, 'etapa': estado.get('cancelado_en'), 'error': 'Cancelaste la canción.'}
        estado.update(etapa='error', detalle=str(e))
        return {'ok': False, 'error': 'Algo falló al preparar la canción: %s' % str(e)[:200]}
    finally:
        estado['tiempos'] = tiempos
        _altura_conv.clear()                             # revisión 03-12: también si falla o se cancela (voz 16 kHz)
        if oido is not None:
            oido.cerrar()                                # Whisper de la guía: nunca queda vivo
        shutil.rmtree(carpeta, ignore_errors=True)       # nada intermedio queda en el disco, ni con error
        if not listo and destino and os.path.exists(destino):
            try:
                os.remove(destino)                       # falló a medio mezclar: tampoco queda el final
            except OSError:
                pass
        _liberar_demucs()
        if _cancelar.is_set():                           # cancelada: soltar también la memoria de video que quedó
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
            if estado.get('t_cancelar'):
                estado['segundos_en_parar'] = round(time.time() - estado['t_cancelar'], 2)
        _ultimo[0] = time.time()
        _ocupado.release()
        gc.collect()


_ultimo = [0.0]                         # hora en que terminó el último canto (0 = no ha cantado)


def ultimo_canto():
    return _ultimo[0] or time.time()


def soltar_canto(lock_gpu):
    """Optimización 4 (24-10): suelta la voz de Segunda (modelo en la tarjeta de video + su índice en RAM) si nadie
    canta; la próxima canción con Segunda la carga de nuevo (~2-4 s). Devuelve qué soltó ('' = nada)."""
    if _segunda['conv'] is None or _ocupado.locked():
        return ''
    if not _ocupado.acquire(blocking=False):
        return ''
    try:
        with lock_gpu:
            conv = _segunda['conv']
            _segunda.update(conv=None, pth=None, nombre=None)
            try:
                conv.model_vc = {}
                conv.hu_bert_model = None             # compartido con Claudia: solo se suelta la referencia
                conv.model_pitch_estimator = None
            except Exception:
                pass
            del conv
            gc.collect()
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
        return 'la voz de Segunda'
    finally:
        _ocupado.release()


def _liberar_demucs():
    """Suelta el modelo que separa voz y música (RAM y tarjeta de video); la próxima canción lo vuelve a cargar
    en pocos segundos. Para dejarlo cargado: variable de entorno CLAUDIA_GUARDAR_DEMUCS=1."""
    global _demucs
    if _demucs is None or (os.environ.get('CLAUDIA_GUARDAR_DEMUCS') == '1' and not _cancelar.is_set()):
        return
    _demucs = None
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:
        pass
