"""La letra guía el canto de Miku ("canto_guia_letra", 25-10-2026).

Pedido del usuario: "que busque la canción, y APARTE busque la letra, para que sepa qué cantar, y por último cómo
se pronuncia". rvc\\cantar.py lo usa así (todo esto es apoyo: si algo falla, Miku canta igual que antes):
  1. La letra se busca SIEMPRE como paso propio del canto (letras.py, en paralelo con la descarga).
  2. Verificar: Whisper escucha 2 trozos de la voz separada y se compara lo oído con la letra. Si no calza (otro
     idioma, gameplay con diálogos, otra canción), cantar.py prueba el siguiente video de la búsqueda.
  3. Dicción: se convierte un trozo con 2-3 ajustes de RVC/vocaloid y se queda con el que deja entender más
     palabras de la letra (en vez de un valor fijo).
  4. Pronunciación por idioma: idioma_de() detecta el idioma de la letra y Whisper escucha en ese idioma.

Lo usan los dos venv (Claudia y rvc\\venv): solo biblioteca estándar + numpy. Whisper corre en otro proceso
(oido_canto.py con el Python de Claudia): clase Oido. Nunca escribe la letra en archivos ni en registros.
"""
import difflib
import json
import os
import queue
import re
import subprocess
import threading
import time
import unicodedata

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
PYTHON_CLAUDIA = os.path.join(BASE, 'venv', 'Scripts', 'python.exe')
SCRIPT_OIDO = os.path.join(BASE, 'oido_canto.py')
_SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

# palabras muy comunes por idioma (para adivinar el idioma de una letra en letras latinas)
_COMUNES = {
    'es': 'que de la el en y a los se no me mi te tu lo por con para una un del las yo es como mas pero si ya '
          'cuando esta todo amor quiero corazon nada vida al su sus este eso hay sin hasta muy donde nunca porque '
          'estoy eres soy',
    'en': 'the you i and to a me my it of in is that your be on we all love don know oh can for so what never '
          'with this just like',
    'fr': 'je tu il le la les de des et un une est pas que qui dans mon ma mes ne plus pour sur toi moi nous vous '
          'au du ce l d j qu n c m t s sous avec sans ton ta tes son sa ses elle on cette mais ou tout rien jamais '
          'notre votre leur suis',
    'pt': 'eu voce nao que de o a e um uma meu minha com para tudo mais quando sem amor coracao seu sua',
    'it': 'io tu il la che di e non un una mi ti per con sono amore cuore mio mia piu come',
    'de': 'ich du und die der das nicht ein eine mein dich mich ist es zu in mit auf wir sie',
}
_COMUNES = {k: set(v.split()) for k, v in _COMUNES.items()}


def _sin_tildes(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', s) if not unicodedata.combining(c))


def escritura(texto):
    """'ja' (kana o kanji), 'ko' (hangul), 'latin' o '' según qué letras dominan."""
    t = str(texto or '')
    kana = sum(1 for c in t if '぀' <= c <= 'ヿ')
    han = sum(1 for c in t if '一' <= c <= '鿿')
    hangul = sum(1 for c in t if '가' <= c <= '힯')
    latin = sum(1 for c in t if c.isascii() and c.isalpha()) + sum(1 for c in t if 'À' <= c <= 'ɏ')
    total = kana + han + hangul + latin
    if not total:
        return ''
    if (kana + han) / total > 0.3:
        return 'ja' if kana or not han else 'zh'
    if hangul / total > 0.3:
        return 'ko'
    return 'latin'


def idioma_de(texto):
    """Idioma de una letra -> 'ja' | 'zh' | 'ko' | 'es' | 'en' | 'fr' | 'pt' | 'it' | 'de' | None (no se sabe:
    p. ej. japonés escrito en romaji; Whisper lo detecta solo)."""
    e = escritura(texto)
    if e in ('ja', 'zh', 'ko'):
        return e
    if e != 'latin':
        return None
    ws = re.findall(r'[a-z]+', _sin_tildes(str(texto).lower()))
    if len(ws) < 8:
        return None
    cuenta = {k: sum(1 for w in ws if w in v) for k, v in _COMUNES.items()}
    mejor = max(cuenta, key=cuenta.get)
    frac = cuenta[mejor] / len(ws)
    segundo = sorted(cuenta.values())[-2]
    if frac < 0.08 or cuenta[mejor] < 4 or cuenta[mejor] < 1.3 * max(1, segundo):
        return None
    return mejor


def tokens(texto, idioma=None):
    """Palabras normalizadas (sin tildes ni signos); en japonés/chino, caracteres."""
    s = unicodedata.normalize('NFKC', str(texto or '')).lower()
    if idioma in ('ja', 'zh') or escritura(s) in ('ja', 'zh'):
        return [c for c in re.sub(r'[\W_]', '', s)]
    s = _sin_tildes(s)
    s = re.sub(r"[^\w\s']", ' ', s).replace("'", '')
    return s.split()


def texto_de(lineas):
    return ' '.join(x for _, x in lineas if x)


def acierto(ref, hip):
    """1 - WER (tasa de error por palabras), entre 0 y 1. ref, hip: listas de tokens."""
    if not ref:
        return 0.0
    d = list(range(len(hip) + 1))
    for i in range(1, len(ref) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(hip) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (ref[i - 1] != hip[j - 1]))
            prev = cur
    return max(0.0, 1.0 - d[len(hip)] / len(ref))


def palabras_en_orden(hip, letra):
    """Cuántas palabras de lo oído calzan EN ORDEN con la letra (bloques de 2 o más seguidas; no hace falta saber en
    qué parte de la canción está el trozo)."""
    if not hip or not letra:
        return 0
    m = difflib.SequenceMatcher(None, hip, letra, autojunk=False)
    return sum(b.size for b in m.get_matching_blocks() if b.size >= 2)


def calce(hip, letra, idioma=None):
    """Qué tanto lo que Whisper oyó se parece a la letra -> dict:
    'en_letra': fracción de palabras oídas (de 3+ letras) que están en la letra;
    'pares': fracción de pares de palabras seguidas oídas que están en la letra;
    'orden': fracción de lo oído que calza en orden con la letra (bloques de 2+)."""
    cjk = idioma in ('ja', 'zh')
    voc = set(letra)
    largas = [w for w in hip if cjk or len(w) >= 3]
    en = sum(1 for w in largas if w in voc or (not cjk and len(w) >= 5 and difflib.get_close_matches(
        w, voc, n=1, cutoff=0.8))) / len(largas) if largas else 0.0
    pares_l = set(zip(letra, letra[1:]))
    pares_h = list(zip(hip, hip[1:]))
    pares = sum(1 for p in pares_h if p in pares_l) / len(pares_h) if pares_h else 0.0
    orden = palabras_en_orden(hip, letra) / len(hip) if hip else 0.0
    return {'en_letra': round(en, 3), 'pares': round(pares, 3), 'orden': round(orden, 3), 'oidas': len(hip),
            'utiles': len(largas)}


# ---------- envolvente de la voz y trozos a escuchar ----------
PASO = 0.05


def envolvente(voz, sr):
    """Como canto_envolvente.preparar (fuente 'voz') pero desde el arreglo en memoria -> {'paso', 'nivel'}."""
    x = np.asarray(voz, dtype=np.float32)
    x = x.mean(0) if x.ndim > 1 else x
    hop = int(sr * PASO)
    n = len(x) // hop
    if n < 10:
        return None
    rms = np.sqrt((x[:n * hop].reshape(n, hop).astype(np.float64) ** 2).mean(1))
    ref = float(np.percentile(rms[rms > 1e-5], 95)) if np.any(rms > 1e-5) else 1.0
    db = 20 * np.log10(np.maximum(rms, 1e-7) / max(ref, 1e-7))
    nivel = np.clip((db + 32.0) / 32.0, 0, 1)
    con_voz = nivel > 0.12
    if np.count_nonzero(con_voz) > 40:
        p20, p85 = np.percentile(nivel[con_voz], [20, 85])
        if p85 - p20 > 0.02:
            nivel = np.where(con_voz, np.clip(0.25 + (nivel - p20) / (p85 - p20) * 0.65, 0.13, 1.0), nivel)
    return {'paso': PASO, 'nivel': nivel.astype(np.float32)}


def ventanas_letra(lineas, dur, n=2, largo=20.0):
    """Los n trozos de `largo` s con más palabras de letra (líneas ya corridas al audio) -> [(desde, hasta)]."""
    ini = [(t, len(x.split())) for t, x in lineas if x and 0 <= t < dur]
    cands = []
    for t, _ in ini:
        a = max(0.0, t - 0.5)
        b = min(dur, a + largo)
        if b - a < largo * 0.6:
            continue
        cands.append((sum(k for u, k in ini if a <= u < b - 1.5), a, b))
    sal = []
    for _, a, b in sorted(cands, key=lambda c: (-c[0], c[1])):
        if all(abs(a - x) >= largo for x, _ in sal):
            sal.append((a, b))
        if len(sal) == n:
            break
    return sorted(sal)


def ventanas_voz(env, dur, n=2, largo=20.0):
    """Sin letra alineada: los n trozos con más voz cantada."""
    niv = np.asarray(env['nivel']) if env else None
    if niv is None or len(niv) < 10:
        return [(0.0, min(dur, largo))]
    paso = env['paso']
    k = max(1, int(largo / paso))
    act = (niv > 0.12).astype(np.float32)
    suma = np.convolve(act, np.ones(k, np.float32), 'valid') if len(act) > k else np.array([act.sum()])
    sal = []
    for i in np.argsort(-suma, kind='stable'):
        a = float(i * paso)
        if all(abs(a - x) >= largo for x, _ in sal):
            sal.append((a, min(dur, a + largo)))
        if len(sal) == n:
            break
    return sorted(sal)


def referencia(lineas, desde, hasta):
    """Texto de la letra que se canta entre desde y hasta (líneas que empiezan dentro, con margen)."""
    return ' '.join(x for t, x in lineas if x and desde - 0.3 <= t < hasta - 1.0)


# ---------- veredicto ----------
# medido el 25-10-2026 (pruebas\guia_letra\calibrar.py, 8 canciones con letra, voz original): con su propia letra
# 'en_letra' 0,77-1,0 y 'pares' 0,23-1,0; con la letra de OTRA canción 'en_letra' 0-0,36 y 'pares' 0-0,12
UMBRAL_CALZA = 0.55             # 'en_letra' sobre esto (y 'pares' >= 0,15): es la canción
UMBRAL_NO_CALZA = 0.45          # bajo esto y 'pares' < 0,12, con suficiente voz oída: no es la canción de la letra


def veredicto(resultados, idioma_letra):
    """resultados: [{'texto', 'idioma', 'prob', 'calce': {...}}] de cada trozo escuchado.
    -> ('calza' | 'no_calza' | 'dudoso', puntaje 0..1, motivo)."""
    utiles = [r for r in resultados if r.get('calce')]
    if not utiles:
        return 'dudoso', None, 'no pude escuchar'
    oidas = sum(r['calce']['utiles'] for r in utiles)
    puntaje = sum(r['calce']['en_letra'] * r['calce']['utiles'] for r in utiles) / max(1, oidas)
    pares = sum(r['calce']['pares'] * max(1, r['calce']['oidas'] - 1) for r in utiles) / max(
        1, sum(max(1, r['calce']['oidas'] - 1) for r in utiles))
    esc_letra = 'ja' if idioma_letra in ('ja', 'zh') else 'latin'
    esc_oida = 'ja' if all(r.get('idioma') in ('ja', 'zh') for r in utiles) else 'latin'
    if idioma_letra is None and esc_oida == 'ja':
        return 'dudoso', round(puntaje, 3), 'letra en romaji u otra escritura'
    if esc_letra != esc_oida:
        return 'dudoso', round(puntaje, 3), 'escrituras distintas'
    if oidas < 6:
        return 'dudoso', round(puntaje, 3), 'casi no se oyen palabras'
    if puntaje >= UMBRAL_CALZA and pares >= 0.15:
        return 'calza', round(puntaje, 3), 'la voz canta la letra'
    if oidas >= 12 and puntaje < UMBRAL_NO_CALZA and pares < 0.12:
        return 'no_calza', round(puntaje, 3), 'lo que se canta no es esa letra'
    return 'dudoso', round(puntaje, 3), 'calza a medias'


# ---------- Whisper en otro proceso ----------
class Oido:
    """Whisper (oido_canto.py) con el Python de Claudia. registrar(p): cantar.py lo anota para matarlo al cancelar."""

    def __init__(self, registrar=None, quitar=None):
        self.p = None
        self.cola = queue.Queue()
        self.info = None
        self.registrar, self.quitar = registrar, quitar
        self.t_carga = None

    def abrir(self):
        if self.p is not None:
            return
        if not os.path.exists(PYTHON_CLAUDIA):
            raise RuntimeError('no encuentro el Python de Claudia')
        entorno = dict(os.environ)
        entorno.update(TMP=os.path.join(BASE, 'tmp'), TEMP=os.path.join(BASE, 'tmp'), PYTHONIOENCODING='utf-8')
        self.t_abrir = time.time()
        self.p = subprocess.Popen([PYTHON_CLAUDIA, '-B', SCRIPT_OIDO], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, cwd=BASE, env=entorno, creationflags=_SIN_VENTANA,
                                  text=True, encoding='utf-8', bufsize=1)
        if self.registrar:
            self.registrar(self.p)
        threading.Thread(target=self._leer, daemon=True).start()

    def _leer(self):
        try:
            for linea in self.p.stdout:
                try:
                    self.cola.put(json.loads(linea))
                except Exception:
                    pass
        except Exception:
            pass
        self.cola.put(None)

    def _esperar(self, maximo, revisar=None):
        fin = time.time() + maximo
        while time.time() < fin:
            if revisar:
                revisar()
            try:
                r = self.cola.get(timeout=0.2)
            except queue.Empty:
                continue
            if r is None:
                raise RuntimeError('el oído se cerró')
            return r
        raise RuntimeError('el oído no respondió a tiempo')

    def listo(self, maximo=60.0, revisar=None):
        self.abrir()
        if self.info is None:
            self.info = self._esperar(maximo, revisar)
            self.t_carga = round(time.time() - self.t_abrir, 1)
            if not self.info.get('listo'):
                raise RuntimeError(self.info.get('error') or 'no pude cargar Whisper')
        return self.info

    def transcribir(self, x16, carpeta, idioma=None, revisar=None, nombre='trozo', palabras=False, pista=None):
        """x16: voz mono a 16 kHz (float). -> {'texto', 'idioma', 'prob', 's'} (+ 'palabras': [[palabra, ini, fin]]
        si palabras=True; pista = texto esperado como ayuda para Whisper; 28-11, puerta_letra.py)"""
        import wave
        self.listo(revisar=revisar)
        ruta = os.path.join(carpeta, 'oido_%s_%d.wav' % (nombre, threading.get_ident()))
        y = np.clip(np.asarray(x16, dtype=np.float32), -1, 1)
        pico = float(np.abs(y).max()) if y.size else 0.0
        if 0 < pico < 0.5:                               # voz separada muy baja: se sube (no cambia lo que se oye)
            y = y * (0.5 / pico)
        with wave.open(ruta, 'wb') as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes((y * 32767).astype(np.int16).tobytes())
        try:
            pedido = {'wav': ruta, 'idioma': idioma}
            if palabras:
                pedido.update(palabras=True, pista=pista)
            self.p.stdin.write(json.dumps(pedido) + '\n')
            self.p.stdin.flush()
            r = self._esperar(60.0, revisar)
        finally:
            try:
                os.remove(ruta)
            except OSError:
                pass
        if not r.get('ok'):
            raise RuntimeError(r.get('error') or 'no pude transcribir')
        return r

    def cerrar(self):
        p, self.p = self.p, None
        if p is None:
            return
        try:
            p.stdin.write(json.dumps({'fin': True}) + '\n')
            p.stdin.flush()
            p.stdin.close()
        except Exception:
            pass
        try:
            p.wait(5)
        except Exception:
            try:
                p.kill()
            except Exception:
                pass
        if self.quitar:
            self.quitar(p)
