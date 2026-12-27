"""Letra de la canción mientras Miku/Teto cantan ("canto_letra", 24-10-2026).

Para que se entienda lo que canta: la línea actual (y la siguiente, más tenue) sale en el globo de Miku, tipo
karaoke, con los colores de quien canta (Miku turquesa, Teto rojo, las dos = borde turquesa->rojo).

De dónde sale la letra (solo letras CON TIEMPOS; sin tiempos no se muestra nada):
  1. LRCLIB (https://lrclib.net, gratis y sin cuenta): /api/get (exacto: título + artista + duración) y /api/search.
  2. YouTube Music (ytmusicapi, letra del mismo video, si trae tiempos).
Se guarda en canciones\\letras\\<video>.json (uso personal; se borra sola tras "canciones_guardar_horas", 24 h sin
usarse, igual que las canciones). "No encontré" también se guarda (para no preguntar de nuevo a cada rato).

Alineación: la letra de LRCLIB está medida sobre la versión de álbum; el video de YouTube puede traer una intro más
larga. Se busca el desfase que mejor calza las líneas con los tramos donde hay voz (envolvente de
canto_envolvente.py, voz separada por Demucs) y, si la letra no calza con la voz, no se muestra.

Lo usan los dos venv (Claudia y rvc\\venv): solo biblioteca estándar + numpy (ytmusicapi es opcional).
"""
import difflib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
CANCIONES = os.path.join(BASE, 'canciones')
LETRAS = os.path.join(CANCIONES, 'letras')
ARCHIVOS = os.path.join(LETRAS, 'archivos.json')      # canción final (mp3) -> video, título, artista, segundos
CACHE_CANCIONES = os.path.join(CANCIONES, 'cache.json')
UA = 'Claudia-Miku/1.0 (asistente personal; uso privado)'
HORAS_NADA = 6                  # "no hay letra": se vuelve a preguntar después de esto
ADELANTO_S = 0.25               # la línea sale un poquito antes de que la canten (da tiempo a leerla)
MAX_CANDIDATOS = 8              # letras distintas de LRCLIB que se guardan y se comparan con la voz (25-10-2026)
CONFIANZA_MIN = 0.25            # menos que esto: la letra no calza con lo que se canta y no se muestra
_lock = threading.Lock()
_en_curso = {}


# ---------- utilidades ----------
def _leer(ruta):
    try:
        with open(ruta, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _guardar(ruta, datos):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.%d.tmp' % threading.get_ident()
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(tmp, ruta)


def _nombre(vid):
    return os.path.join(LETRAS, re.sub(r'[^A-Za-z0-9_-]', '_', str(vid)) + '.json')


def _horas():
    try:
        h = float(_leer(os.path.join(BASE, 'config.json')).get('canciones_guardar_horas', 24))
    except Exception:
        h = 24.0
    return h if h > 0 else 24.0


def _norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', s)).strip()


def limpiar_titulo(t):
    """'[1080P Full風] 千本桜 Senbonzakura "One..." - Hatsune Miku (Official Video)' -> lo esencial."""
    t = str(t or '')
    t = re.sub(r'[\[【(（][^\]】)）]*[\]】)）]', ' ', t)                 # [..] (..) 【..】
    t = re.sub(r'(?i)\b(official|oficial|music|lyric[s]?|video|audio|mv|pv|hd|4k|1080p|letra|visualizer|'
               r'full|ver\.?|version|versión|remastered|remaster)\b', ' ', t)
    t = re.sub(r'(?i)\b(feat|ft)\.?\s.*$', ' ', t)
    t = re.sub(r'["“”]', ' ', t)
    return re.sub(r'\s+', ' ', t).strip(' -|·:')


def _parecido(a, b):
    a, b = _norm(a), _norm(b)
    if not a or not b:
        return 0.0
    ta, tb = a.split(), b.split()
    # cuántas palabras del nombre de la pista aparecen en el título del video (el video trae más palabras)
    cub = sum(1 for w in ta if w in tb) / len(ta)
    return max(cub, difflib.SequenceMatcher(None, a, b).ratio())


def _http(url, params, timeout=8):
    req = urllib.request.Request(url + '?' + urllib.parse.urlencode(params), headers={'User-Agent': UA})
    for intento in range(3):                             # LRCLIB a veces responde 503 (ocupado): se reintenta
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code < 500 or intento == 2:
                raise
        except (urllib.error.URLError, TimeoutError, OSError):
            if intento == 2:
                raise
        time.sleep(1.0 + intento)


# ---------- letra con tiempos ----------
_TAG = re.compile(r'\[(\d+):(\d+(?:[.:]\d+)?)\]')


def parsear_lrc(lrc):
    """'[01:02.50] texto' -> [[62.5, 'texto'], ...] ordenado (líneas vacías = pausa: se apaga el globo)."""
    sal = []
    for linea in str(lrc or '').splitlines():
        tags = _TAG.findall(linea)
        if not tags:
            continue
        texto = _TAG.sub('', linea).strip()
        for m, s in tags:
            sal.append([round(int(m) * 60 + float(s.replace(':', '.')), 2), texto])
    sal.sort(key=lambda x: x[0])
    return sal


def _puntaje_lrclib(c, titulo, artista, segundos, min_artista=0.0):
    """Qué tan bien calza una letra de LRCLIB con el pedido (título, artista, duración) -> número o None."""
    if not c.get('syncedLyrics') or c.get('instrumental'):
        return None
    p_t = _parecido(c.get('trackName'), titulo)
    if p_t < 0.6:
        return None
    p_a = _parecido(c.get('artistName'), artista) if artista else _parecido(c.get('artistName'), titulo)
    if p_a < min_artista:
        return None
    p = p_t + 0.6 * p_a
    if segundos and c.get('duration'):
        dif = abs(float(c['duration']) - float(segundos))
        p += 0.5 if dif <= 3 else 0.25 if dif <= 10 else 0.0 if dif <= 40 else -1.0
    return p


def _elegir_lrclib(lista, titulo, artista, segundos, min_artista=0.0):
    mejor, pmejor = None, 0.0
    for c in lista or []:
        p = _puntaje_lrclib(c, titulo, artista, segundos, min_artista)
        if p is not None and p > pmejor:
            mejor, pmejor = c, p
    return mejor


def _artista_corto(artista):
    return re.sub(r'\s*-\s*Topic$', '', artista or '').split(',')[0].strip()


def _candidatos_lrclib(titulo, artista, segundos, maximo=None):
    """Varias letras de LRCLIB de la canción (25-10-2026): LRCLIB tiene muchas subidas de la misma canción, con
    tiempos de otras versiones o mal medidos, y covers de otros artistas. Se juntan las de todas las consultas,
    ordenadas por parecido (título, artista, duración), sin repetidas -> [(puntaje, registro), ...]. Cuál se usa lo
    decide después la voz cantada (para_cancion: la que mejor calza)."""
    maximo = maximo or MAX_CANDIDATOS
    t = limpiar_titulo(titulo) or titulo
    a = _artista_corto(artista)
    base = 'https://lrclib.net/api/'
    vistos, errores, ok = {}, [], [False]

    def pedir(url, q):
        try:
            r = _http(url, q)
            ok[0] = True
            return r
        except Exception as e:                           # una consulta caída no tapa a las otras
            errores.append(e)
            return None

    def sumar(lista, tit, art, min_artista=0.0, extra=0.0):
        for c in lista or []:
            p = _puntaje_lrclib(c, tit, art, segundos, min_artista)
            if p is None:
                continue
            k = c.get('id') or id(c)
            if k not in vistos or vistos[k][0] < p + extra:
                vistos[k] = (p + extra, c)

    if a and segundos:                                   # exacto: título + artista + duración (±2 s)
        r = pedir(base + 'get', {'track_name': t, 'artist_name': a, 'duration': int(round(segundos))})
        if r and r.get('syncedLyrics'):
            sumar([r], t, a, extra=0.3)
    consultas = []
    if a:
        consultas.append({'track_name': t, 'artist_name': a})
        consultas.append({'q': '%s %s' % (t, a)})
    consultas.append({'q': t})
    if not a and ' - ' in t:                             # "Artista - Canción" en el título del video
        x, y = t.split(' - ', 1)
        consultas += [{'track_name': y, 'artist_name': x}, {'track_name': x, 'artist_name': y}]
    for q in consultas:
        sumar(pedir(base + 'search', q), t if 'q' in q else q.get('track_name', t), a or t)
    # "Clair Obscur: Expedition 33 (Original Soundtrack) 118 - Clea" (25-10-2026): cada lado del guion por separado,
    # solo si la duración calza (±5 s; con artista conocido, también el artista)
    if not vistos and segundos and ' - ' in t:
        for parte in reversed([x.strip() for x in t.split(' - ') if len(_norm(x)) >= 3]):
            qs = ([{'track_name': parte, 'artist_name': a}, {'q': '%s %s' % (parte, a)}] if a else []) + [{'q': parte}]
            for q in qs:
                lista = [c for c in (pedir(base + 'search', q) or [])
                         if c.get('duration') and abs(float(c['duration']) - float(segundos)) <= 5]
                sumar(lista, parte, a or parte, min_artista=0.5 if a else 0.0)
                if vistos:
                    break
            if vistos:
                break
    # títulos largos de video ("千本桜 Senbonzakura One Thousand Cherry Trees - 初音ミク..."): con trozos más cortos,
    # pero solo si la duración calza (±10 s) para no traer otra canción
    if not vistos and segundos:
        palabras = re.split(r'\s+', t.split(' - ')[0].strip())
        sueltas = []
        for k in (3, 2, 1):
            if len(palabras) > k:
                sueltas.append(' '.join(palabras[:k]))
        for q in dict.fromkeys(sueltas):
            if len(_norm(q)) < 4:
                continue
            lista = [c for c in (pedir(base + 'search', {'q': q}) or [])
                     if c.get('duration') and abs(float(c['duration']) - float(segundos)) <= 10]
            sumar(lista, t, a or t, min_artista=0.5)      # y el artista también debe calzar
            if vistos:
                break
    if not ok[0] and errores:                            # ninguna respondió (sin internet): que se sepa
        raise errores[-1]
    sal, firmas = [], set()
    for p, c in sorted(vistos.values(), key=lambda x: -x[0]):
        lineas = parsear_lrc(c.get('syncedLyrics'))
        cantadas = [x[0] for x in lineas if x[1]]
        if not cantadas:
            continue
        firma = (len(cantadas), round(cantadas[0]), round(cantadas[-1]))    # misma letra subida dos veces
        if firma in firmas:
            continue
        firmas.add(firma)
        sal.append((p, c))
        if len(sal) >= maximo:
            break
    return sal


def _lrclib(titulo, artista, segundos):
    """La letra de LRCLIB que mejor calza por nombre y duración (sin mirar la voz). La usan las pruebas."""
    lista = _candidatos_lrclib(titulo, artista, segundos, maximo=1)
    return lista[0][1] if lista else None


def _seg_de(texto):
    try:
        s = 0
        for x in str(texto).split(':'):
            s = s * 60 + int(x)
        return s or None
    except Exception:
        return None


def _ytmusic_info(vid):
    """YouTube Music del MISMO video: artista, duración y letra con tiempos (si tiene) -> dict (vacío si nada)."""
    try:
        from ytmusicapi import YTMusic
    except Exception:
        return {}
    yt = YTMusic()
    w = yt.get_watch_playlist(videoId=vid, limit=1) or {}
    info = {}
    pista = next((x for x in w.get('tracks') or [] if x.get('videoId') == vid), None)
    if pista:
        nombres = [x.get('name') for x in pista.get('artists') or [] if x.get('name')]
        if nombres:
            info['artista'] = nombres[0]
        info['segundos'] = _seg_de(pista.get('length'))
    bid = w.get('lyrics')
    if bid:
        r = yt.get_lyrics(bid, timestamps=True)
        if r and r.get('hasTimestamps'):
            lineas = [[round(x.start_time / 1000.0, 2), (x.text or '').strip()] for x in r.get('lyrics') or []]
            if lineas:
                info['lineas'] = lineas
    return info


def _ytmusic(vid):
    return _ytmusic_info(vid).get('lineas')


def buscar(vid, titulo, artista='', segundos=None, forzar=False):
    """Busca (o lee de la caché) la letra con tiempos del video -> dict o None. No lanza errores."""
    if not vid:
        return None
    ruta = _nombre(vid)
    d = _leer(ruta)
    if d and not forzar:
        vigente = time.time() - os.path.getmtime(ruta) < (HORAS_NADA if d.get('nada') else _horas()) * 3600
        if vigente:
            if not d.get('nada'):
                renovar(vid)
            return None if d.get('nada') else d
    with _lock:
        ev = _en_curso.get(vid)
        propio = ev is None
        if propio:
            ev = _en_curso[vid] = threading.Event()
    if not propio:                                       # otro hilo ya la está buscando
        ev.wait(20)
        d = _leer(ruta)
        return None if not d or d.get('nada') else d
    try:
        # 25-10-2026: el artista y la duración del video elegido salen de YouTube Music si cantar.py no los trae
        # (canciones buscadas antes: sin artista, LRCLIB traía la letra de OTRO artista) y se guardan varias
        # letras candidatas; para_cancion se queda con la que mejor calza con la voz cantada.
        try:
            ytm = _ytmusic_info(vid)
        except Exception:
            ytm = {}
        art = artista or ytm.get('artista') or ''
        seg = segundos or ytm.get('segundos')
        candidatos, error = [], None
        try:
            for p, c in _candidatos_lrclib(titulo, art, seg):
                candidatos.append({'fuente': 'lrclib', 'pista': '%s - %s' % (c.get('artistName'), c.get('trackName')),
                                   'duracion': c.get('duration'), 'lineas': parsear_lrc(c.get('syncedLyrics')),
                                   'artista_ok': bool(art) and _parecido(c.get('artistName'), art) >= 0.6})
        except Exception as e:
            error = str(e)[:120]
        if ytm.get('lineas'):                            # letra del mismo video (sin duración: se busca el desfase)
            candidatos.append({'fuente': 'ytmusic', 'pista': titulo, 'duracion': None, 'lineas': ytm['lineas'],
                               'artista_ok': True})
        if not candidatos:
            if not error:                                # sin internet o LRCLIB caído: no se anota "no hay"
                _guardar(ruta, {'id': vid, 'titulo': titulo, 'nada': True, 't': time.time()})
            return None
        datos = dict(candidatos[0])                      # la primera, como antes (si no hay voz para comparar)
        datos.update(candidatos=candidatos, v=2, id=vid, titulo=titulo, artista=art, segundos=seg, t=time.time())
        _guardar(ruta, datos)
        podar()
        return datos
    finally:
        with _lock:
            _en_curso.pop(vid, None)
        ev.set()


def en_fondo(vid, titulo, artista='', segundos=None):
    """Busca la letra en un hilo aparte (no demora la preparación de la canción)."""
    threading.Thread(target=buscar, args=(vid, titulo, artista, segundos), daemon=True).start()


def renovar(vid):
    try:
        os.utime(_nombre(vid), None)
    except OSError:
        pass


def podar():
    """Borra las letras sin usar hace más de "canciones_guardar_horas" (24 h)."""
    plazo = _horas() * 3600
    try:
        for a in os.listdir(LETRAS):
            r = os.path.join(LETRAS, a)
            if a.endswith('.json') and a != 'archivos.json' and time.time() - os.path.getmtime(r) > plazo:
                os.remove(r)
        m = _leer(ARCHIVOS)
        vivos = {k: v for k, v in m.items() if os.path.exists(k)}
        if len(vivos) != len(m):
            _guardar(ARCHIVOS, vivos)
    except OSError:
        pass


def anotar_archivo(archivo, vid, titulo, artista='', segundos=None):
    """cantar.py: esta canción final (mp3) es de este video (Claudia la busca así al tocarla)."""
    if not archivo or not vid:
        return
    with _lock:
        try:
            m = _leer(ARCHIVOS)
            m[os.path.normcase(os.path.abspath(archivo))] = {'id': vid, 'titulo': titulo, 'artista': artista or '',
                                                            'segundos': segundos, 't': time.time()}
            if len(m) > 80:
                m = dict(sorted(m.items(), key=lambda kv: kv[1].get('t', 0))[-80:])
            _guardar(ARCHIVOS, m)
        except Exception:
            pass


def _info_de(ruta):
    r = os.path.normcase(os.path.abspath(ruta))
    v = _leer(ARCHIVOS).get(r)
    if v:
        return v
    for v in _leer(CACHE_CANCIONES).values():
        if isinstance(v, dict) and os.path.normcase(os.path.abspath(v.get('archivo', '') or '.')) == r:
            return v
    return None


# ---------- alineación con la voz ----------
def _actividad(lineas, n, paso):
    import numpy as np
    act = np.zeros(n, dtype=np.float32)
    for i, (t, txt) in enumerate(lineas):
        if not txt:
            continue
        sig = lineas[i + 1][0] if i + 1 < len(lineas) else t + 6
        fin = min(sig, t + max(2.0, 0.45 * len(txt.split()) + 1.5))
        a, b = int(t / paso), int(fin / paso)
        if b > 0 and a < n:
            act[max(a, 0):min(b, n)] = 1
    return act


def alinear(letra, env, segundos=None, amplio=False):
    """Desfase (s) que mejor calza la letra con la voz cantada, y la confianza (0..1). Sin envolvente: (0, None).
    amplio=True: busca el desfase hasta ±60 s aunque la duración sea la misma."""
    import numpy as np
    if not env or env.get('nivel') is None or len(env['nivel']) < 200:
        return 0.0, None
    paso = float(env['paso'])
    voz = (np.asarray(env['nivel']) > 0.12).astype(np.float32)
    n = len(voz)
    lineas = [x for x in letra['lineas'] if x[0] >= 0]
    dur_l = letra.get('duracion') or (lineas[-1][0] + 5 if lineas else 0)
    dur_c = segundos or n * paso
    # misma duración (±4 s) = casi seguro el mismo audio: solo un ajuste fino. Si no (video con intro), se busca
    # hasta ±60 s. Ojo: las canciones con ritmo parejo "calzan" también corridas un compás (~2 s); por eso con la
    # misma duración no se busca lejos.
    parecidas = not amplio and dur_l and abs(float(dur_l) - float(dur_c)) <= 4
    pasos = int(60.0 / paso)
    lyr = _actividad(lineas, n + 2 * pasos, paso)        # letra en [0, n + 2*pasos)
    v = voz - voz.mean()

    def corr(k):                                         # desfase k*paso: la línea en t suena en t + k*paso
        if k >= 0:
            l = np.concatenate([np.zeros(k, np.float32), lyr[:n - k]]) if k < n else np.zeros(n, np.float32)
        else:
            l = lyr[-k:-k + n]
            if len(l) < n:
                l = np.pad(l, (0, n - len(l)))
        lc = l - l.mean()
        den = float(np.sqrt((lc * lc).sum() * (v * v).sum())) or 1.0
        return float((lc * v).sum()) / den

    k0 = 0
    if not parecidas:
        mejores = [(corr(k), k) for k in range(-pasos, pasos + 1)]
        c, k = max(mejores)
        if c - corr(0) >= 0.03:                          # casi igual sin mover: no se mueve
            k0 = k
        # ancla: la primera línea cantada empieza donde la voz arranca de verdad (≥ 1 s de voz en 2 s). Si calza casi
        # igual de bien que el mejor desfase, se prefiere (el mejor puede estar corrido un compás)
        primera = next((t for t, x in lineas if x), None)
        sostenida = (np.convolve(voz, np.ones(40, np.float32), 'valid') >= 20) & (voz[:n - 39] > 0)
        if primera is not None and sostenida.any():
            ka = int(np.argmax(sostenida)) - int(round(primera / paso))
            if abs(ka) <= pasos and corr(ka) >= corr(k0) - 0.05:
                k0 = ka
    # ajuste fino (±1 s): cada línea debería empezar donde la voz arranca (más voz después que justo antes)
    niv = np.asarray(env['nivel'], dtype=np.float32)
    inicios = [t for t, x in lineas if x]

    def arranque(k):
        s = []
        for t in inicios:
            i = int(t / paso) + k
            if 12 <= i < n - 8:
                s.append(niv[i:i + 8].mean() - niv[i - 12:i - 2].mean())
        return float(np.mean(s)) if s else 0.0
    fino = int(1.0 / paso)
    base_a = arranque(k0)
    a, k = max((arranque(k0 + j), k0 + j) for j in range(-fino, fino + 1))
    if a - base_a >= 0.05:
        k0 = k
    return round(k0 * paso, 2), round(corr(k0), 3)


def para_cancion(ruta, env=None, segundos=None):
    """Claudia, al empezar a sonar una canción: -> {'lineas', 'desfase', 'confianza', 'fuente', 'pista'} o None."""
    info = _info_de(ruta)
    if not info or not info.get('id'):
        return None
    args = (info['id'], info.get('titulo') or '', info.get('artista') or '', info.get('segundos') or segundos)
    letra = buscar(*args)
    if not letra or not letra.get('lineas'):
        return None
    seg = info.get('segundos') or letra.get('segundos') or segundos
    elegida, desfase, conf, probadas = _mejor_candidata(letra, env, seg)
    if conf is not None and conf < CONFIANZA_MIN and not letra.get('candidatos'):
        # guardada con la búsqueda antigua (una sola letra, quizás de otro artista): se busca de nuevo, una vez
        nueva = buscar(*args, forzar=True)
        if nueva and nueva.get('candidatos'):
            e2, d2, c2, p2 = _mejor_candidata(nueva, env, seg)
            if c2 is not None and c2 > conf:
                elegida, desfase, conf, probadas = e2, d2, c2, p2
    if conf is not None and conf < CONFIANZA_MIN:       # la letra no calza con lo que se canta: mejor nada
        return {'lineas': [], 'desfase': desfase, 'confianza': conf, 'fuente': elegida.get('fuente'),
                'pista': elegida.get('pista'), 'descartada': True, 'probadas': probadas}
    import bisect
    lineas = [[t + desfase, txt] for t, txt in elegida['lineas']]
    return {'lineas': lineas, 'inicios': [x[0] for x in lineas], 'desfase': desfase, 'confianza': conf,
            'fuente': elegida.get('fuente'), 'pista': elegida.get('pista'), '_bisect': bisect, 'probadas': probadas}


def _mejor_candidata(letra, env, segundos):
    """De las letras candidatas, la que mejor calza con la voz cantada (25-10-2026) -> (letra, desfase, confianza,
    cuántas probó). A confianza casi igual se prefiere la de duración parecida y del artista del video. Si la mejor
    calza poco, se prueba también un desfase grande (video con intro, letra medida en otra versión)."""
    cands = [c for c in (letra.get('candidatos') or [letra]) if c.get('lineas')] or [letra]
    mejor = None
    for i, c in enumerate(cands):
        desfase, conf = alinear(c, env, segundos)
        if conf is None:                                 # sin voz para comparar: la primera, como antes
            return cands[0], desfase, None, 0
        dur = c.get('duracion')
        if conf < 0.45 and dur and segundos and abs(float(dur) - float(segundos)) <= 4:
            d2, c2 = alinear(c, env, segundos, amplio=True)
            if c2 is not None and c2 >= conf + 0.05:
                desfase, conf = d2, c2
        extra = 0.0
        if dur and segundos and abs(float(dur) - float(segundos)) <= 5:
            extra += 0.03
        if c.get('artista_ok'):
            extra += 0.02
        clave = (conf + extra, -i)
        if mejor is None or clave > mejor[0]:
            mejor = (clave, c, desfase, conf)
    return mejor[1], mejor[2], mejor[3], len(cands)


def linea_en(datos, pos):
    """(línea actual, siguiente, segundo "medio" de la línea) en el segundo pos de la canción; ('', '', 0) en pausas
    e instrumentales. El segundo medio sirve a dúo para saber quién canta esa línea."""
    if not datos or not datos.get('lineas'):
        return '', '', 0.0
    lineas, inicios = datos['lineas'], datos['inicios']
    i = datos['_bisect'].bisect_right(inicios, pos + ADELANTO_S) - 1
    if i < 0:
        return '', '', 0.0
    t, txt = lineas[i]
    if not txt:
        return '', '', 0.0
    sig_t = lineas[i + 1][0] if i + 1 < len(lineas) else t + 8
    largo = max(3.0, 0.5 * len(txt.split()) + 2.5)
    if pos > t + largo and sig_t - t > largo + 2:        # ya la cantó y viene un instrumental largo: se apaga
        return '', '', 0.0
    sig = lineas[i + 1][1] if i + 1 < len(lineas) and sig_t - pos < 12 else ''
    return txt, sig, t + min(1.5, max(0.3, (min(sig_t, t + largo) - t) / 2))


def proxima(datos, pos):
    """(segundo, texto) de la próxima línea CON texto después de pos; (None, '') si ya no quedan (25-10: el globo
    avisa la línea que viene en la intro y en los instrumentales, así se ve que la letra está lista)."""
    if not datos or not datos.get('lineas'):
        return None, ''
    lineas, inicios = datos['lineas'], datos['inicios']
    i = datos['_bisect'].bisect_right(inicios, pos + ADELANTO_S)
    while i < len(lineas):
        if lineas[i][1]:
            return lineas[i][0], lineas[i][1]
        i += 1
    return None, ''


if __name__ == '__main__':      # prueba: venv\Scripts\python.exe letras.py "<título>" ["<artista>"] [segundos]
    import sys
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    a = sys.argv[1:]
    t0 = time.time()
    c = _lrclib(a[0], a[1] if len(a) > 1 else '', float(a[2]) if len(a) > 2 else None)
    if c:
        ln = parsear_lrc(c.get('syncedLyrics'))
        print('LRCLIB: %s - %s (%.0f s), %d líneas, %.1f s' % (c.get('artistName'), c.get('trackName'),
                                                             c.get('duration') or 0, len(ln), time.time() - t0))
    else:
        print('LRCLIB: nada (%.1f s)' % (time.time() - t0))
