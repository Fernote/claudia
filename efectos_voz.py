"""Efectos de voz (24-10-2026): que Claude HAGA los sonidos que antes se quitaban (tch, grrr, *suspira*, zzz,
*bosteza*, snif, besito, corazón...) sin que la voz los deletree. Viene del prototipo pruebas_efectos_voz\\prototipo.py
(informe: informes\\informe_efectos_voz.txt). Se usa desde Voz._sintetizar de claudia.py con "efectos_voz": true.

Cómo funciona:
 1. separar(texto, voz, turno): corta la frase en tramos voz -> efecto -> voz. Algunas expresiones se cambian por
 una palabra que la voz sí dice bien ("Jeje", "Ejem", "Lalala"). Máximo 2 sonidos por turno y nunca el mismo
 dos veces seguidas. Devuelve None si la frase no trae nada especial (entonces Claudia hace todo como antes).
 2. sintetizar(): los tramos de voz se piden a edge-tts TODOS A LA VEZ; se arma UNA pista con huecos en silencio
 del largo de cada sonido; Claude real: esa pista pasa UNA vez por RVC (igual que antes); después se pega cada
 sonido en su hueco.
 3. Los sonidos son clips guardados en cache_voz\\efectos\\<voz>_<clave>\\ (hechos una sola vez, en segundo plano al
 arrancar o la 1.ª vez que se usan). Hechos con matemática (numpy, sin grabaciones ni descargas) o con la voz
 de edge-tts lenta; los "de garganta" (gruñido, suspiro, bostezo, "ay") de Claude real pasan una vez por RVC.
El globo y la burbuja siguen mostrando el texto original: esto solo cambia el audio.
01-11 ("_antes_filtro_todo"): filtro=callable(x, sr, solo_con_voz=) (filtro_vocaloid.aplicar) = los clips y la voz
sin RVC llevan el filtro vocaloid; los clips con filtro van en otra carpeta (<voz>_sint_<clave>), los de antes quedan.
"""
import asyncio
import hashlib
import os
import re
import threading
import time
import wave

import numpy as np

import habla_natural


# 25-11 (_antes_optim8): scipy.signal se importa recién al usarlo (o solo, de fondo, 30 s después de abrir Claudia):
# importarlo al inicio sumaba ~1,1 s (40 % de "import claudia") antes de encender la voz y abrir a Claude.
def _signal():
    import scipy.signal
    return scipy.signal


def lfilter(*a, **k):
    return _signal().lfilter(*a, **k)


def butter(*a, **k):
    return _signal().butter(*a, **k)


def sosfilt(*a, **k):
    return _signal().sosfilt(*a, **k)


def resample_poly(*a, **k):
    return _signal().resample_poly(*a, **k)


def _precargar_scipy():
    try:
        _signal()
    except Exception:
        pass


_t_scipy = threading.Timer(30, _precargar_scipy)
_t_scipy.daemon = True
_t_scipy.start()

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'cache_voz', 'efectos')
VERSION = 1                     # subir si cambia alguna receta: los clips se rehacen solos
MAX_EFECTOS = 2                 # por turno: más que eso cansa

# cara que pone Claude (campo "emocion" de estado_vivo.json) mientras suena una frase con ese sonido
CARA = {'chasquido': 'enojada', 'tsk': 'enojada', 'grunido': 'enojada', 'suspiro': 'relajada',
        'bostezo': 'relajada', 'ronquido': 'relajada', 'sorbo': 'triste', 'beso': 'feliz', 'suspirito': 'feliz'}

# --- receta de cada sonido: cómo se hace y qué tan fuerte suena junto a la voz
# ('sint', función) matemática (numpy), ver la sección "síntesis" más abajo
# ('edge', texto, rate) edge-tts con esa misma voz, lento
# rvc=True: en Claude real el clip pasa (una vez) por RVC; False: va tal cual (los clics y el aire RVC los ensucia)
# nivel: volumen (RMS) relativo a la voz en dB ; pico: tope relativo al pico de la voz
RECETAS = {
    'chasquido': dict(fuente=('sint', 'chasquido'), rvc=False, nivel=-4, pico=0.55),
    'tsk':       dict(fuente=('sint', 'tsk'), rvc=False, nivel=-6, pico=0.5),
    'grunido':   dict(fuente=('sint', 'grunido'), rvc=True, nivel=-3, pico=0.8),
    'suspiro':   dict(fuente=('mezcla_suspiro',), rvc=True, nivel=-7, pico=0.6),
    'suspirito': dict(fuente=('edge', 'Ay...', '-30%'), rvc=True, nivel=-8, pico=0.5),   # ♡ / <3 al final
    'bostezo':   dict(fuente=('edge', 'Uaaah.', '-50%'), rvc=True, nivel=-3, pico=0.85),
    'ronquido':  dict(fuente=('sint', 'ronquido'), rvc=False, nivel=-12, pico=0.4),
    'beso':      dict(fuente=('sint', 'beso'), rvc=False, nivel=-6, pico=0.5),
    'sorbo':     dict(fuente=('sint', 'sorbo'), rvc=False, nivel=-10, pico=0.45),
}

# --- qué se detecta. ('efecto', nombre) o ('texto', palabra que sí se pronuncia bien)
_L = r'A-Za-zÁÉÍÓÚÜÑáéíóúüñ'
ACCIONES = [   # dentro de (...) o *...* (solo si es una acción de rol: empieza con un verbo de habla_natural.ACCION)
    (r'suspir', ('efecto', 'suspiro')), (r'bostez|se estira|estira', ('efecto', 'bostezo')),
    (r'chasque', ('efecto', 'chasquido')), (r'gruñ', ('efecto', 'grunido')),
    (r'ronca|duerme|dormid', ('efecto', 'ronquido')), (r'beso|besito|besa', ('efecto', 'beso')),
    (r'llora|solloz|sorbe', ('efecto', 'sorbo')),
    (r'sonroj|ruboriz|nervios', ('texto', 'Ejeje...')), (r'r[ií]e|risita|ri[eé]ndose|sonr[ií]e', ('texto', 'Jeje.')),
    (r'tose|carraspea', ('texto', 'Ejem.')), (r'tararea|canturrea', ('texto', 'Lalala.')),
    (r'puchero|cruza|infla', ('texto', 'Jum.')), (r'piensa|pensativ', ('texto', 'Hmm...')),
]
PALABRAS = [   # interjecciones sueltas (palabra completa)
    (r'(?:t+s+k+)', ('efecto', 'tsk')), (r'(?:t+c+h+|c+h+s+t*|t+s+)', ('efecto', 'chasquido')),
    (r'(?:g+r{2,}|r{3,})', ('efecto', 'grunido')), (r'z{3,}', ('efecto', 'ronquido')),
    (r'snif+(?:[ ,]+snif+)*', ('efecto', 'sorbo')), (r'chu+', ('efecto', 'beso')),
    (r'(?:hi){2,}h?|(?:ji){2,}', ('texto', 'Jeje')),        # "jijiji" en Dalia sonaba "sí, sí, sí"
    (r'u?fu(?:fu)+', ('texto', 'Ufufu')),
]
_ACC = re.compile(r'(?<!\*)\*\s*([^*\n]{2,60}?)\s*\*(?!\*)|\(\s*([^()\n]{2,60}?)\s*\)', re.I)
_ES_ACCION = re.compile(r'\s*' + habla_natural.ACCION + r'\s*$', re.I)
_PAL = re.compile(r'(?<![%s\-])(%s)(?![%s\-])' % (_L, '|'.join('(?:%s)' % p for p, _ in PALABRAS), _L), re.I)
_COR = re.compile(r'(?:<\s*3+|♡|♥|❤️?|💕|💖|💗)+')

_turno = {'id': None, 'n': 0, 'ultimo': None, 't': 0.0}
_lock_turno = threading.Lock()


def _que_es_accion(s):
    if not _ES_ACCION.match(s):              # "(en Brave)", "(serie)": no es acción, se deja como está
        return None
    for p, r in ACCIONES:
        if re.search(r'(?<![%s])(?:%s)' % (_L, p), s, re.I):
            return r
    return None


def separar(texto, voz='catalina', turno=None, maximo=MAX_EFECTOS):
    """'Tch. (suspira) Ya voy ♡' -> [('efecto','chasquido'), ('efecto','suspiro'), ('texto','Ya voy'), ...]
 None si la frase no trae ninguna expresión de estas (Claudia la dice como siempre).
 turno: identificador del turno (se cuentan los sonidos por turno: máximo "maximo", nunca el mismo seguido)."""
    if not texto:
        return None
    marcas = []
    for m in _ACC.finditer(texto):
        r = _que_es_accion(m.group(1) or m.group(2) or '')
        if r:
            marcas.append((m.start(), m.end(), r))
    for m in _PAL.finditer(texto):
        if any(a <= m.start() < b for a, b, _ in marcas):
            continue
        w = m.group(1)
        for p, r in PALABRAS:
            if re.fullmatch(p, w, re.I):
                if r[1] in ('chasquido', 'tsk') and w.isupper() and len(w) <= 3:
                    break                          # "TS", "TSK": sigla, no chasquido
                if r == ('texto', 'Ufufu') and voz == 'claudereal':
                    r = ('texto', 'Ejeje')         # "Ufufu" por RVC se deforma ("uso uso")
                marcas.append((m.start(), m.end(), r))
                break
    cor = list(_COR.finditer(texto))
    if cor and not texto[cor[-1].end():].strip(' .!¡~'):          # corazón al final de la frase
        r = ('texto', 'Ufufu.') if voz == 'joven' else ('efecto', 'suspirito')   # Salomé: "Ay" sonaba "Bye"
        marcas.append((cor[-1].start(), cor[-1].end(), r))
    if not marcas:
        return None
    marcas.sort()
    with _lock_turno:
        st = _turno
        if turno is None or turno != st['id'] or time.time() - st['t'] > 300:
            st.update(id=turno, n=0, ultimo=None)
        st['t'] = time.time()
        partes, i = [], 0
        for a, b, (tipo, val) in marcas:
            if a < i:                              # marcas encimadas: vale la primera
                continue
            partes.append(('texto', texto[i:a]))
            if tipo == 'efecto':
                if st['n'] < maximo and val != st['ultimo']:
                    partes.append(('efecto', val))
                    st['n'] += 1
                    st['ultimo'] = val
                # "Tch." al comienzo -> se come el punto que lo seguía (si no, queda una pausa extra)
                mm = re.match(r'[\s.,!?~…]*', texto[b:])           # "¿" y "¡" abren la frase siguiente: se dejan
                if mm and ''.join(v for t, v in partes if t == 'texto').strip(' .,;:!¡?¿~…') == '':
                    b += len(mm.group(0))
            else:
                partes.append(('texto', ' ' + val + ' '))
            i = b
        partes.append(('texto', texto[i:]))
        if turno is None:
            st.update(id=None, n=0, ultimo=None)
    # junta textos seguidos y limpia cada tramo para la voz
    salida = []
    for tipo, val in partes:
        if tipo == 'texto' and salida and salida[-1][0] == 'texto':
            salida[-1] = ('texto', salida[-1][1] + val)
        else:
            salida.append((tipo, val))
    final = []
    for tipo, val in salida:
        if tipo == 'texto':
            val = habla_natural.para_voz(val)
            if not val:
                continue
        final.append((tipo, val))
    return final


def hay_marcas(texto, voz='catalina'):
    """True si separar() encontraría alguna expresión en la frase, SIN tocar la cuenta de sonidos del turno
 (frases pre-grabadas, 30-10: esas frases no se buscan en la caché antes de decidir la voz)."""
    if not texto:
        return False
    for m in _ACC.finditer(texto):
        if _que_es_accion(m.group(1) or m.group(2) or ''):
            return True
    for m in _PAL.finditer(texto):
        w = m.group(1)
        for p, r in PALABRAS:
            if re.fullmatch(p, w, re.I):
                if r[1] in ('chasquido', 'tsk') and w.isupper() and len(w) <= 3:
                    break
                return True
    cor = list(_COR.finditer(texto))
    return bool(cor and not texto[cor[-1].end():].strip(' .!¡~'))


def tiene_efectos(partes):
    return bool(partes) and any(t == 'efecto' for t, _ in partes)


def solo_texto(partes):
    return ' '.join(v for t, v in (partes or []) if t == 'texto').strip()


def clave(partes):
    """Texto + marcas de efecto (para la caché de frases): 'Bueno, ya voy. «suspiro» Ya voy.'"""
    return 'efv%d|' % VERSION + ' '.join(v if t == 'texto' else '«%s»' % v for t, v in partes)


def efectos_de(partes):
    return [v for t, v in (partes or []) if t == 'efecto']


# ------------------------------------------------------------------ audio
def leer(ruta, sr=None):
    """Cualquier audio (mp3/wav) -> (float32 mono, sr). sr=None: el del archivo."""
    import av
    with av.open(ruta) as c:
        sr = sr or c.streams.audio[0].rate
        rs = av.AudioResampler(format='s16', layout='mono', rate=sr)
        partes = []
        for fr in c.decode(audio=0):
            for f2 in rs.resample(fr):
                partes.append(f2.to_ndarray().reshape(-1))
        for f2 in rs.resample(None):
            partes.append(f2.to_ndarray().reshape(-1))
    x = np.concatenate(partes).astype(np.float32) / 32768.0 if partes else np.zeros(0, np.float32)
    return x, sr


def guardar(ruta, x, sr):
    x = np.clip(np.asarray(x, dtype=np.float32), -1, 1)
    tmp = ruta + '.part'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(sr))
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    os.replace(tmp, ruta)


def _recortar(x, sr, umbral=0.006, antes=0.10, despues=0.08):
    """Quita el silencio de los bordes de un tramo. Margen generoso al comienzo: con 30 ms se comía la "B" de
 "Bueno" y en Claude real Whisper oía "Voy no" (riesgo del informe)."""
    act = np.flatnonzero(np.abs(x) > umbral)
    if not len(act):
        return x[:0]
    a, b = max(0, act[0] - int(antes * sr)), min(len(x), act[-1] + int(despues * sr))
    return x[a:b]


def _rms(x):
    return float(np.sqrt((x ** 2).mean())) + 1e-9 if len(x) else 1e-9


def _carpeta_voz(voz, params, filtro=False):
    k = hashlib.md5(('%s|%s|v%d' % (voz, '|'.join(str(p) for p in params), VERSION)).encode('utf-8')).hexdigest()[:8]
    if filtro:          # 01-11: clips con el filtro vocaloid en su propia carpeta (los de antes no se mezclan)
        return os.path.join(CARPETA, '%s_sint_%s' % (voz, k))
    return os.path.join(CARPETA, '%s_%s' % (voz, k))


_locks = {}
_lock_locks = threading.Lock()


def _lock_de(k):
    with _lock_locks:
        return _locks.setdefault(k, threading.Lock())


def clip(efecto, voz, params, convertir=None, filtro=None):
    """Clip del sonido para esa voz (lo hace una sola vez y lo guarda). params = (voz edge, velocidad, tono).
 convertir(entrada, salida, efecto=False): RVC (solo Claude real). Devuelve (audio float, sr).
 filtro(x, sr, solo_con_voz=True) (01-11): filtro vocaloid en la CPU encima del clip ya hecho (los ruidos sin
 voz, como el chasquido o el beso, quedan iguales); va en su propia carpeta."""
    carpeta = _carpeta_voz(voz, params, filtro is not None)
    ruta = os.path.join(carpeta, efecto + '.wav')
    if os.path.exists(ruta):
        return leer(ruta)
    with _lock_de(ruta):
        if os.path.exists(ruta):
            return leer(ruta)
        os.makedirs(carpeta, exist_ok=True)
        rec = RECETAS[efecto]
        fuente = rec['fuente']
        edge_voz, _rate, tono = params
        base = ruta[:-4] + '_base.wav'
        if fuente[0] == 'sint':
            with _lock_rng:
                _reiniciar_rng()
                x = SINTESIS[fuente[1]]()
            guardar(base, x * 0.5, SR)
        elif fuente[0] == 'edge':
            mp3 = ruta[:-4] + '_base.mp3'
            _edge(fuente[1], edge_voz, fuente[2], tono, mp3)
            x, sr = leer(mp3, 24000)
            guardar(base, _recortar(x, sr, antes=0.08), sr)
            os.remove(mp3)
        elif fuente[0] == 'mezcla_suspiro':
            # inhala (sintético) + "Aaay..." lento de la misma voz, con aire encima: suena a suspiro "de ella"
            mp3 = ruta[:-4] + '_base.mp3'
            _edge('Aaay...', edge_voz, '-45%', tono, mp3)
            v, _ = leer(mp3, SR)
            v = _recortar(v, SR, antes=0.08)
            os.remove(mp3)
            v = v / (np.abs(v).max() + 1e-9)
            with _lock_rng:
                _reiniciar_rng()
                aire = suspiro(voz=0.0, inhalar=False)[:len(v)]
                inhala = suspiro(inhalar=True)[: int(0.39 * SR)]
            aire = np.pad(aire, (0, max(0, len(v) - len(aire))))
            exhala = 0.75 * v + 0.35 * aire
            exhala *= np.linspace(1, 0.35, len(exhala)) ** 1.2
            x = np.concatenate([0.5 * inhala, exhala])
            guardar(base, 0.5 * x / (np.abs(x).max() + 1e-9), SR)
        if voz == 'claudereal' and rec['rvc'] and convertir is not None:
            convertir(base, ruta, efecto=False)          # el RVC sin efecto: el filtro (si va) se pone abajo, en la CPU
            if filtro is not None:
                x, sr = leer(ruta)
                guardar(ruta, filtro(x, sr, solo_con_voz=True), sr)
        else:
            x, sr = leer(base)
            guardar(ruta, filtro(x, sr, solo_con_voz=True) if filtro is not None else x, sr)
        try:
            os.remove(base)
        except OSError:
            pass
        return leer(ruta)


def _edge(texto, voz, rate, tono, salida):
    import edge_tts
    asyncio.run(edge_tts.Communicate(texto, voz, rate=rate, pitch=tono).save(salida))


_preparadas = set()


def preparar_en_fondo(voz, params, convertir=None, espera=0.0, log=None, filtro=None):
    """Hace (en un hilo aparte) los clips que falten para esa voz. Si ya se hizo en esta sesión, no hace nada.
 filtro (01-11): clips con el filtro vocaloid (otra carpeta)."""
    k = (voz, tuple(params), convertir is not None, filtro is not None)
    if k in _preparadas:
        return
    _preparadas.add(k)

    def _hacer():
        time.sleep(espera)
        hechos, t = 0, time.time()
        for ef in RECETAS:
            ruta = os.path.join(_carpeta_voz(voz, params, filtro is not None), ef + '.wav')
            if os.path.exists(ruta):
                continue
            try:
                clip(ef, voz, params, convertir if RECETAS[ef]['rvc'] else None, filtro=filtro)
                hechos += 1
            except Exception as e:
                if log:
                    log('Efectos de voz: no pude hacer el sonido "%s" de %s (%s); se reintenta al usarlo' % (ef, voz, e), 'a')
                _preparadas.discard(k)
        if hechos and log:
            log('Efectos de voz: %d sonidos listos para %s (%.1f s)' % (hechos, voz, time.time() - t), 'g')
    threading.Thread(target=_hacer, daemon=True).start()


async def _gather_edge(textos, params, rutas):
    import edge_tts
    voz, rate, tono = params
    await asyncio.gather(*(edge_tts.Communicate(t, voz, rate=rate, pitch=tono).save(r) for t, r in zip(textos, rutas)))


def sintetizar(partes, voz, salida, params, convertir=None, tts=None, filtro=None):
    """Tramos (de separar) -> wav en 'salida' con voz + sonidos. Devuelve los tiempos de cada paso (dict).
 params = (voz edge, velocidad, tono). convertir: RVC de Claude real (None en las demás voces).
 tts(textos, rutas): otra forma de hacer los tramos de voz (Piper); si falta, edge-tts todos a la vez.
 filtro (01-11): filtro vocaloid de los clips; sin convertir (voz estilo anime) también va sobre la voz
 (con convertir, la voz ya lo trae del servidor RVC: efecto=True de quien llama)."""
    tiempos = {}
    t0 = time.time()
    textos = [v for t, v in partes if t == 'texto']
    rutas = []
    if textos:
        ext = '.wav' if tts else '.mp3'
        rutas = [salida + '_tramo%d%s' % (i, ext) for i in range(len(textos))]
        if tts:
            tts(textos, rutas)
        else:
            asyncio.run(_gather_edge(textos, params, rutas))
    tiempos['voz'] = time.time() - t0
    try:
        t1 = time.time()
        sr = 24000
        voces = [leer(r, sr)[0] for r in rutas]
        voces = [_recortar(v, sr) if len(partes) > 1 else v for v in voces]
        clips = {}
        for t, v in partes:
            if t == 'efecto' and v not in clips:
                clips[v] = clip(v, voz, params, convertir if RECETAS[v]['rvc'] else None, filtro=filtro)
        # pista con huecos: [voz][pausa][hueco del sonido][pausa][voz]...
        pista, huecos, iv, pos = [], [], 0, 0
        for k, (tipo, val) in enumerate(partes):
            if tipo == 'texto':
                pista.append(voces[iv])
                pos += len(voces[iv])
                iv += 1
            else:
                c, csr = clips[val]
                largo = int(len(c) * sr / csr)
                antes = int((0.12 if k > 0 else 0.05) * sr)
                despues = int(0.16 * sr) if k < len(partes) - 1 else int(0.1 * sr)
                pista.append(np.zeros(antes + largo + despues, np.float32))
                huecos.append((pos + antes, val))
                pos += antes + largo + despues
        pista = np.concatenate(pista).astype(np.float32) if pista else np.zeros(sr // 10, np.float32)
        tiempos['armar'] = time.time() - t1
        tiempos['rvc'] = None
        sr_fin = sr
        if convertir is not None and textos:
            t3 = time.time()
            entrada = salida + '_pista.wav'
            conv = salida + '_pista_miku.wav'
            guardar(entrada, pista, sr)
            rutas += [entrada, conv]
            convertir(entrada, conv)
            pista, sr_fin = leer(conv)
            tiempos['rvc'] = time.time() - t3
        elif filtro is not None and textos:           # 01-11: voz sin RVC (estilo anime) con el filtro, en la CPU
            t3 = time.time()
            pista = filtro(pista, sr)
            tiempos['filtro'] = time.time() - t3
        t4 = time.time()
        voz_audible = pista[np.abs(pista) > 0.01]
        if len(voz_audible):
            ref_rms, ref_pico = _rms(voz_audible), float(np.abs(pista).max())
        else:                                     # frase que es SOLO un sonido: volumen típico de la voz
            ref_rms, ref_pico = 0.08, 0.6
        for inicio, val in huecos:
            c, csr = clips[val]
            if csr != sr_fin:
                c = resample_poly(c, sr_fin, csr).astype(np.float32)
            rec = RECETAS[val]
            act = c[np.abs(c) > 0.01]
            g = ref_rms * 10 ** (rec['nivel'] / 20) / (_rms(act) if len(act) else _rms(c))
            g = min(g, rec['pico'] * ref_pico / (np.abs(c).max() + 1e-9))
            a = int(inicio * sr_fin / sr)
            fin = min(len(pista), a + len(c))
            if fin > a:
                pista[a:fin] = pista[a:fin] * 0.2 + g * c[:fin - a]       # el hueco ya es (casi) silencio
        guardar(salida, pista, sr_fin)
        tiempos['mezclar'] = time.time() - t4
    finally:
        for r in rutas:
            try:
                os.remove(r)
            except OSError:
                pass
    tiempos['total'] = time.time() - t0
    tiempos['extra'] = tiempos['total'] - tiempos['voz'] - (tiempos['rvc'] or 0.0)
    return tiempos


# ------------------------------------------------------------------ risas REALES de personajes (05-11 noche)
# (_antes_shalltear_final_20261105) La risa sintetizada (VOICEVOX -> RVC) sonaba "horrible": los personajes con
# carpeta sonidos\risas\<pj>\ (hoy solo Claude: risa_01 y risa_03, aprobadas por el usuario) usan una risa real
# de la actriz, pegada a la frase DESPUÉS de RVC (no pasa por RVC). Se usa desde claudia.py (rama VOICEVOX + RVC del
# personaje, solo en japonés). Sin carpeta = como antes.
RISAS_DIR = os.path.join(BASE, 'sonidos', 'risas')
CARA['risa'] = 'feliz'
_RISA_ES = re.compile(r'[(*]\s*(?:se\s+)?r[ií]e\w*[^)*\n]{0,40}[)*]|[(*]\s*(?:risita|ri[eé]ndose|carcajada)[^)*\n]{0,40}[)*]'
                      r'|\b(?:ja){2,}j?\b|\b(?:je){2,}j?\b|\b[uk]?fu(?:fu)+\b|\b(?:a?ha){2,}h?\b', re.I)
# risa escrita en japonés: se QUITA de lo que dice VOICEVOX (la reemplaza la real)
_RISA_JA = re.compile(r'[(（]\s*笑\s*[)）]|[あうくアウク]?(?:ふ|フ){2,}[っッ]?|[あア](?:は|ハ){2,}[っッ]?|(?:ハ){3,}|(?:は){3,}')
_ultima_risa = {}


def risa_real(pj):
    """Ruta de una risa real del personaje (al azar, sin repetir la última), o None si no tiene carpeta."""
    carpeta = os.path.join(RISAS_DIR, str(pj or ''))
    try:
        risas = sorted(f for f in os.listdir(carpeta) if f.lower().endswith('.wav'))
    except OSError:
        return None
    if not pj or not risas:
        return None
    import random
    opciones = [r for r in risas if r != _ultima_risa.get(pj)] or risas
    elegida = random.choice(opciones)
    _ultima_risa[pj] = elegida
    return os.path.join(carpeta, elegida)


def pide_risa(texto, ja=''):
    """'antes' | 'despues' | None: la frase trae una risa ("(se ríe)", "jajaja", "ufufu", ふふふ, あははは...).
 'antes' si la risa está al comienzo de la frase."""
    for t, patron in ((texto or '', _RISA_ES), (ja or '', _RISA_JA)):
        m = patron.search(t)
        if m:
            return 'antes' if m.start() <= max(2, len(t) // 5) else 'despues'
    return None


def sin_risa_ja(ja):
    """El japonés sin la risa escrita (para que VOICEVOX no la diga sintetizada)."""
    limpio = _RISA_JA.sub('', ja or '')
    limpio = re.sub(r'^[\s、。,，!！?？…]+', '', limpio)
    return re.sub(r'[、,，]\s*([。!！?？])', r'\1', limpio).strip()


def _rms_voz(x, sr, ventana=0.03):
    """RMS de los tramos con voz (ventanas de 30 ms sobre -35 dB del pico): no lo bajan los silencios."""
    n = max(1, int(ventana * sr))
    k = len(x) // n
    if k < 1:
        return _rms(x)
    v = np.sqrt((x[:k * n].reshape(k, n) ** 2).mean(axis=1))
    act = v[v > v.max() * 10 ** (-35 / 20.0)]
    return float(np.sqrt((act ** 2).mean())) + 1e-9 if len(act) else _rms(x)


def unir_suave(primero, segundo, sr, crossfade_ms=70):
    """13-11 (_antes_risas_20261113): une dos tramos ya recortados SIN silencio entre medio: crossfade de igual
 lineal de crossfade_ms (tope: un tercio del tramo más corto; lineal = nunca pasa el pico de los tramos)."""
    n = int(sr * max(0, crossfade_ms) / 1000.0)
    n = min(n, len(primero) // 3, len(segundo) // 3)
    if n < 8:
        return np.concatenate([primero, segundo]).astype(np.float32)
    t = np.linspace(0, 1, n, dtype=np.float32)
    medio = primero[-n:] * (1 - t) + segundo[:n] * t
    return np.concatenate([primero[:-n], medio, segundo[n:]]).astype(np.float32)


def pegar_risa(voz_wav, risa_wav, salida, donde='despues', pausa=0.12, nivel_db=-2.0, suave=False, crossfade_ms=70):
    """Une la frase (ya convertida) con la risa real: misma frecuencia y volumen parejo (RMS de la risa = RMS de la
 voz + nivel_db, sin pasar el pico de la voz). Devuelve salida.
 13-11: suave=True (config "risa_union_suave") = sin hueco: recorta el silencio de la risa y de la frase en la
 unión (deja 15-25 ms), iguala el volumen con el RMS de los tramos con voz y une con crossfade de crossfade_ms
 (config "risa_crossfade_ms"). El tono no se toca (moverlo con resample cambiaba el timbre de la actriz)."""
    voz, sr = leer(voz_wav)
    risa, _ = leer(risa_wav, sr)
    if suave and len(risa) and len(voz):
        risa = _recortar(risa, sr, antes=0.02 if donde == 'antes' else 0.025,
                         despues=0.025 if donde == 'antes' else 0.06)
        if donde == 'antes':            # la frase pierde su silencio inicial (no el final)
            voz = _recortar(voz, sr, antes=0.025, despues=len(voz) / sr)
        else:
            voz = _recortar(voz, sr, antes=len(voz) / sr, despues=0.025)
        if len(risa) and len(voz):
            g = _rms_voz(voz, sr) * 10 ** (nivel_db / 20.0) / _rms_voz(risa, sr)
            pico_v = float(np.abs(voz).max()) or 0.9
            risa = (risa * min(g, pico_v / (float(np.abs(risa).max()) + 1e-9))).astype(np.float32)
            todo = unir_suave(risa, voz, sr, crossfade_ms) if donde == 'antes' else unir_suave(voz, risa, sr, crossfade_ms)
            guardar(salida, todo, sr)
            return salida
        voz = voz if len(voz) else leer(voz_wav)[0]
    risa = _recortar(risa, sr, antes=0.02, despues=0.05)
    if len(risa) and len(voz):
        voz_act = voz[np.abs(voz) > 0.01]
        g = (_rms(voz_act if len(voz_act) else voz) * 10 ** (nivel_db / 20.0)) / _rms(risa)
        pico_v = float(np.abs(voz).max()) or 0.9
        g = min(g, pico_v / (float(np.abs(risa).max()) + 1e-9))
        risa = risa * g
    hueco = np.zeros(int(sr * pausa), np.float32)
    partes = [risa, hueco, voz] if donde == 'antes' else [voz, hueco, risa]
    guardar(salida, np.concatenate([p.astype(np.float32) for p in partes if len(p)]), sr)
    return salida


# ------------------------------------------------------------------ exclamaciones REALES (06-11, propuesta 1)
# (_antes_exclamaciones_20261106) Feliz y sorpresa no tienen estilo propio en la voz de Claude/Claude: con esas
# emociones, en japonés y con RVC, se pega AL COMIENZO de la frase una exclamación corta real de la actriz
# (sonidos\exclamaciones\<pj>\<feliz|sorpresa>\*.wav, sacadas de rvc\entrenar\dataset_v2). Una de cada 2 o 3
# frases con esa emoción, sin repetir la misma dos veces seguidas. Se pega con pegar_risa(..., 'antes').
# Config "exclamaciones_reales": true (por defecto; solo actúa donde hay carpeta = claude y claude) | false |
# lista de personajes.
EXCLAMACIONES_DIR = os.path.join(BASE, 'sonidos', 'exclamaciones')
# 06-11 (_antes_exclam_shalltear): + 'coqueta' (claudia.emocion_exclamacion la saca de "relajada"; hoy solo
# Claude tiene carpeta coqueta\: ふふふ, ほーら, もう, risas 01/03)
EMOCIONES_EXCLAMACION = ('feliz', 'sorpresa', 'coqueta')
CARA['exclamacion_feliz'] = 'feliz'
CARA['exclamacion_sorpresa'] = 'sorpresa'
CARA['exclamacion_coqueta'] = 'relajada'
_ultima_excl = {}
_espera_excl = {}
# la frase ya empieza con una exclamación: no se pega otra
_YA_EXCLAMA = re.compile(r'^\s*(?:ええ|えっ|え[?？!！、]|まあ|まぁ|あら|ああ|あぁ|さあ|わあ|わぁ|おお|おぉ|ふーん|ふふん|すごい|いけない|やった|'
                        r'ふふ|うふ|ほら|ほーら|もう|はい|素晴らしい|すばらしい)')


def exclamaciones_activas(pj, cfg):
    """True si el personaje usa exclamaciones reales según config "exclamaciones_reales"."""
    v = (cfg or {}).get('exclamaciones_reales', True)
    if isinstance(v, (list, tuple)):
        return str(pj or '') in v
    return bool(v)


def exclamacion_real(pj, emocion, ja='', rng=None):
    """Ruta de una exclamación real (al azar, sin repetir la última) para pegar al comienzo de la frase, o None:
 sin carpeta, emoción que no es feliz/sorpresa, la frase ya empieza exclamando, o toca saltarse esta frase
 (se usa una de cada 2 o 3)."""
    if emocion not in EMOCIONES_EXCLAMACION or not pj:
        return None
    carpeta = os.path.join(EXCLAMACIONES_DIR, str(pj), emocion)
    try:
        clips = sorted(f for f in os.listdir(carpeta) if f.lower().endswith('.wav'))
    except OSError:
        return None
    if not clips or _YA_EXCLAMA.match(ja or ''):
        return None
    import random
    rng = rng or random
    if _espera_excl.get(pj, 0) > 0:
        _espera_excl[pj] -= 1
        return None
    _espera_excl[pj] = rng.choice((1, 2))          # después de una, se salta 1 o 2 frases con emoción
    opciones = [c for c in clips if c != _ultima_excl.get(pj)] or clips
    elegida = rng.choice(opciones)
    _ultima_excl[pj] = elegida
    return os.path.join(carpeta, elegida)


# ------------------------------------------------------------------ síntesis (matemática, sin grabaciones)
# Cada función devuelve float32 mono a SR (48 kHz), pico <= 1. El volumen final se ajusta al mezclar.
SR = 48000
_lock_rng = threading.Lock()
_rng = np.random.default_rng(7)          # semilla fija: el mismo sonido siempre


def _reiniciar_rng():
    global _rng
    _rng = np.random.default_rng(7)


def _reson(x, f, bw, sr=SR):
    """Resonador de 2 polos (formante) en f Hz con ancho de banda bw."""
    r = np.exp(-np.pi * bw / sr)
    c = 2 * r * np.cos(2 * np.pi * f / sr)
    return lfilter([1 - r], [1, -c, r * r], x)


def _formantes(x, fs, sr=SR):
    y = np.zeros_like(x)
    for f, bw, g in fs:
        y += g * _reson(x, f, bw, sr)
    return y


def _formantes_variables(x, f_ini, f_fin, bws, gs, trozo=480):
    """Formantes que cambian en el tiempo (vocal que se cierra), por trozos de 10 ms con estado continuo."""
    n = len(x)
    y = np.zeros(n)
    for fa, fb, bw, g in zip(f_ini, f_fin, bws, gs):
        zi = np.zeros(2)
        for a in range(0, n, trozo):
            t = a / max(1, n - 1)
            f = fa + (fb - fa) * t
            r = np.exp(-np.pi * bw / SR)
            c = 2 * r * np.cos(2 * np.pi * f / SR)
            seg, zi = lfilter([1 - r], [1, -c, r * r], x[a:a + trozo], zi=zi)
            y[a:a + trozo] += g * seg
    return y


def _pulsos(f0, jitter=0.01, apertura=0.6):
    """Fuente glotal (pulsos Rosenberg) que sigue la curva de tono f0 (un valor por muestra)."""
    fase = np.cumsum(f0 * (1 + jitter * _rng.standard_normal(len(f0))) / SR) % 1.0
    p = np.where(fase < apertura * 0.66, 0.5 * (1 - np.cos(np.pi * fase / (apertura * 0.66))),
                 np.where(fase < apertura, np.cos(np.pi / 2 * (fase - apertura * 0.66) / (apertura * 0.34)), 0))
    return np.diff(p, prepend=0)


def _env(n, ataque, caida, forma=2.0):
    e = np.ones(n)
    a, c = int(ataque * SR), int(caida * SR)
    if a:
        e[:a] = np.linspace(0, 1, a) ** forma
    if c:
        e[-c:] *= np.linspace(1, 0, c) ** forma
    return e


def _banda(x, lo, hi, orden=4):
    return sosfilt(butter(orden, [lo, hi], 'bandpass', fs=SR, output='sos'), x)


def _norm(x, pico=0.9):
    m = np.abs(x).max()
    return (x * (pico / m) if m > 0 else x).astype(np.float32)


def chasquido(con_aire=True):
    """"Tch": clic de lengua + un poquito de aire. ~0,12 s."""
    n = int(0.14 * SR)
    imp = np.zeros(n)
    imp[int(0.004 * SR)] = 1.0
    imp[int(0.004 * SR) + 3] = -0.6
    clic = _formantes(imp, [(1900, 260, 1.0), (3400, 380, 0.8), (5200, 700, 0.35)])
    clic *= np.exp(-np.arange(n) / (0.006 * SR))
    y = clic / (np.abs(clic).max() + 1e-9)
    if con_aire:
        aire = _banda(_rng.standard_normal(n), 2500, 7000) * _env(n, 0.012, 0.08, 1.5)
        aire[:int(0.008 * SR)] = 0
        y += 0.08 * aire / (np.abs(aire).max() + 1e-9)
    return _norm(y)


def tsk():
    """"Tsk": clic + "s" corta. ~0,2 s."""
    c = chasquido(False)
    n = int(0.11 * SR)
    s = _banda(_rng.standard_normal(n), 4500, 9500) * _env(n, 0.01, 0.07, 1.5)
    s = 0.18 * s / np.abs(s).max()
    return _norm(np.concatenate([c[:int(0.03 * SR)], s]))


def grunido(f0=210.0, dur=0.75):
    """"Grrr": gruñidito con la lengua vibrando (~27 Hz), voz baja y algo áspera."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    curva = f0 * (1.05 - 0.12 * t / dur)
    fuente = _pulsos(curva, jitter=0.03) + 0.35 * _pulsos(curva / 2, jitter=0.03)
    fuente += 0.04 * _rng.standard_normal(n)
    vib = 0.25 + 0.75 * np.clip(np.sin(2 * np.pi * 27 * t), 0, 1) ** 0.6
    y = _formantes(fuente * vib, [(480, 90, 1.0), (1300, 140, 0.55), (2500, 220, 0.25)])
    y *= _env(n, 0.06, 0.16)
    return _norm(y)


def suspiro(f_ini=260.0, voz=0.25, inhalar=True):
    """Suspiro: (inhala corto) + exhala "haaah" con aire y algo de voz que baja. ~1,3 s."""
    partes = []
    if inhalar:
        n = int(0.32 * SR)
        x = _formantes(_rng.standard_normal(n), [(400, 300, 0.6), (2200, 400, 0.7), (3200, 500, 0.4)])
        partes += [0.35 * _norm(x * _env(n, 0.2, 0.08, 1.2)), np.zeros(int(0.07 * SR))]
    n = int(0.95 * SR)
    t = np.arange(n) / SR
    curva = f_ini * (1 - 0.3 * t / t[-1])
    ruido = _rng.standard_normal(n)
    pulsos = _pulsos(curva, jitter=0.02) * 6
    fuente = ruido + voz * pulsos * np.linspace(1, 0.2, n)
    x = _formantes_variables(fuente, [750, 1250, 2600], [520, 1100, 2500], [160, 200, 300], [1.0, 0.6, 0.25])
    x *= _env(n, 0.09, 0.75, 1.6)
    partes.append(_norm(x))
    return _norm(np.concatenate(partes))


def ronquido():
    """"Zzz": respirar dormida: inhala con un ronquidito suave + exhala "fiuuu". ~1,7 s."""
    n1 = int(0.8 * SR)
    t = np.arange(n1) / SR
    r = sosfilt(butter(4, 900, 'lowpass', fs=SR, output='sos'), _rng.standard_normal(n1))
    r *= 0.35 + 0.65 * np.clip(np.sin(2 * np.pi * 32 * t), 0, 1)
    r = _formantes(r, [(350, 200, 1.0), (900, 300, 0.5)]) * _env(n1, 0.35, 0.2, 1.4)
    n2 = int(0.75 * SR)
    aire = _formantes(_rng.standard_normal(n2), [(350, 250, 0.7), (800, 300, 0.5), (2400, 500, 0.15)])
    silbo = 0.12 * np.sin(2 * np.pi * np.cumsum(np.linspace(1700, 1350, n2)) / SR)
    e = aire / np.abs(aire).max() + silbo
    e *= _env(n2, 0.08, 0.55, 1.6)
    return _norm(np.concatenate([0.8 * _norm(r), np.zeros(int(0.15 * SR)), 0.6 * _norm(e)]))


def beso():
    """"Chu": besito (labios que se separan) ~0,1 s."""
    n = int(0.1 * SR)
    imp = np.zeros(n)
    imp[int(0.02 * SR)] = 1.0
    x = _formantes(imp, [(900, 200, 1.0), (2300, 400, 0.5)]) * np.exp(-np.arange(n) / (0.01 * SR))
    succion = _banda(_rng.standard_normal(n), 1500, 6000) * _env(n, 0.015, 0.06)
    succion[int(0.02 * SR):] *= 0.3
    return _norm(x / np.abs(x).max() + 0.12 * succion / np.abs(succion).max())


def sorbo():
    """"Snif": dos sorbidas cortas por la nariz (llorando). ~0,45 s."""
    partes = []
    for d, g in ((0.12, 1.0), (0.16, 0.8)):
        n = int(d * SR)
        x = _formantes(_rng.standard_normal(n), [(1100, 500, 0.6), (2600, 700, 1.0), (4200, 900, 0.4)])
        partes += [g * _norm(x * _env(n, 0.03, 0.06, 1.3)), np.zeros(int(0.08 * SR))]
    return _norm(np.concatenate(partes))


SINTESIS = {'chasquido': chasquido, 'tsk': tsk, 'grunido': grunido, 'ronquido': ronquido, 'beso': beso, 'sorbo': sorbo}


if __name__ == '__main__':
    import sys
    for linea in (sys.argv[1:] or ['Tch. (suspira) Ya voy, ya voy ♡']):
        print(linea, '->', separar(linea))
