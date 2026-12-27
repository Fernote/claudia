"""¿Qué dice esto? (12-11): lee texto japonés de un recorte de pantalla (manga, juego, cartel). Lo llama funciones_dia.py.

- "Claude, ¿qué dice esto?" / "lee esto" / "¿qué dice aquí?": Claudia abre la herramienta de recorte DE WINDOWS
 (os.startfile('ms-screenclip:'), nunca se simulan teclas) y espera hasta 30 s a que aparezca una imagen nueva en el
 portapapeles. Si hace poco (90 s) ya se copió una imagen (recorte hecho antes de pedirlo), usa esa sin abrir nada.
 "Lee lo que recorté" usa la imagen copiada directamente.
- Claude NUNCA captura la pantalla por su cuenta: solo lee lo que el usuario recortó. Transmitiendo: pregunta antes de
 abrir el recorte (se vería en la pantalla principal).
- OCR local: manga-ocr (Apache-2.0) en herramientas\\mangaocr_venv, SOLO CPU, en un proceso aparte
 (herramientas\\mangaocr\\servidor_ocr.py) que se carga al usarlo y se cierra solo tras `que_dice_liberar_min` sin uso.
 Modelo en herramientas\\mangaocr\\modelo (D:, nunca C:).
- La imagen va a tmp\\que_dice\\ y se borra al terminar.
- Traducción con 0 tokens: el traductor web gratis que ya usa traducir_ja.py (Google gtx, japonés -> español), config
 `que_dice_traductor_web`. Si falla o está apagado: "¿Te lo traduzco?" y recién con el "sí", 1 Haiku.
- "¿Qué significa X?" en los 60 s siguientes: busca X (en romaji, como lo escribe Whisper) entre las palabras del texto
 leído (lectura_ja) y la traduce con el traductor web; si no se puede, 1 Haiku.
entender()/respuesta() son puros (solo miran la frase). Config "que_dice" (true).
"""
import json
import os
import queue
import re
import subprocess
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
VENV_PY = os.path.join(BASE, 'herramientas', 'mangaocr_venv', 'Scripts', 'python.exe')
SERVIDOR = os.path.join(BASE, 'herramientas', 'mangaocr', 'servidor_ocr.py')
MODELO = os.path.join(BASE, 'herramientas', 'mangaocr', 'modelo')
TMP = os.path.join(BASE, 'tmp', 'que_dice')
ESPERA_RECORTE_S = 30           # tope para que el usuario recorte
RECIENTE_S = 90                 # una imagen copiada hace menos que esto se usa sin abrir el recorte
VENTANA_S = 60                  # "¿qué significa X?" / "tradúcelo" valen este rato después de leer
MAX_VOZ = 160                   # caracteres de japonés que se dicen en voz (el resto queda en el globo/registro)

FRASE_SIN_VENV = ('Para leer japonés de la pantalla me falta instalar el lector manga-ocr. Pídeselo a Claude Code: '
                  'va en herramientas, mangaocr_venv.')
FRASE_RECORTA = 'Recorta lo que quieres que lea.'
FRASE_SIN_RECORTE = 'No vi ningún recorte. Cuando quieras, dime de nuevo "qué dice esto".'
FRASE_SIN_JA = 'No encontré texto japonés en el recorte.'
FRASE_TRANSMITIENDO = ('Estás transmitiendo: la herramienta de recorte se verá en tu pantalla principal. '
                       '¿La abro igual?')
FRASE_PRIMERA = 'Es la primera vez: estoy bajando el lector de japonés, puede tardar unos minutos.'


# ------------------------------------------------------------------ entender (puro)
def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    t = re.sub(r'^(?:(?:oye|hey|ya)\s+)?(?:claude|claudia|claude|claude|claude)\b\s*', '', t.strip())
    t = re.sub(r'\b(?:por favor|porfa|po)\b', ' ', t)
    t = re.sub(r'\s+(?:claude)$', '', t.strip())
    return re.sub(r'\s+', ' ', t).strip()


_OBJ = (r'(?:esto|eso|aqui|aca|ahi|esta parte|este texto|este cartel|este letrero|este globo|este dialogo|'
        r'este menu|esta imagen|este pedazo|esta frase|este kanji|estos kanji|lo que recorte|el recorte|'
        r'lo que (?:te )?(?:voy a )?recort\w*|en esto|en esta imagen|en la imagen|en el recorte)')
_JA = r'(?:\s+(?:en japones|del japones|que esta en japones|que esta escrito))?'
_RE_LEER = re.compile(
    r'^(?:y\s+)?(?:(?:me\s+)?(?:puedes|podrias)\s+)?(?:'
    r'(?:que|que es lo que)\s+(?:dice|pone|sale|esta escrito|esta escrito en|hay escrito en)\s+' + _OBJ + _JA +
    r'|(?:lee(?:me)?|lees|leer|leerme|me lees)\s+' + _OBJ + _JA +
    r'|(?:lee(?:me)?|leer)\s+lo que dice\s+(?:aqui|aca|ahi|esto|en el recorte|en la imagen)' + _JA +
    r'|(?:lee(?:me)?|leer)\s+(?:este|esto en)\s+japones'
    r')$')
_RECORTADO = re.compile(r'\b(?:recorte|recortado|el recorte)\b')
_RE_SIGNIFICA = re.compile(r'^(?:y\s+)?(?:que|y que)\s+(?:significa|quiere decir)\s+(?:la palabra\s+)?(?P<p>.+)$|'
                           r'^(?:y\s+)?(?:significado de|que es eso de)\s+(?P<p2>.+)$')
_RE_QUE_ES = re.compile(r'^(?:y\s+)?que es\s+(?:la palabra\s+)?(?P<p>[a-z ]{2,30})$')
_RE_TRADUCIR = re.compile(r'^(?:y\s+)?(?:traducelo|traducemelo|traduceme eso|traduce eso|traducelo al espanol|'
                          r'que significa|que significa eso|que significa todo eso|que quiere decir|'
                          r'que quiere decir eso|y en espanol|en espanol|como se traduce|traducelo tu)$')


def entender(texto, reciente=False):
    """('leer', recorte: bool) | ('significa', palabra) | ('traducir', None) | None.
 reciente=True: hace poco (VENTANA_S) se leyó un recorte; entonces vale "¿qué significa X?" y "tradúcelo"."""
    n = normalizar(texto)
    if not n or len(n.split()) > 14:
        return None
    if _RE_LEER.match(n):
        return ('leer', bool(_RECORTADO.search(n)))
    if reciente:
        if _RE_TRADUCIR.match(n):
            return ('traducir', None)
        m = _RE_SIGNIFICA.match(n)
        if m:
            p = (m.group('p') or m.group('p2') or '').strip()
            if p and p not in ('eso', 'esto', 'todo eso'):
                return ('significa', p)
            return ('traducir', None)
        m = _RE_QUE_ES.match(n)
        if m:
            return ('significa_si_esta', m.group('p').strip())
    return None


def respuesta(texto):
    """'si' | 'no' | None (otra cosa) a "¿Te lo traduzco?" / "¿La abro igual?"."""
    try:
        import si_no
        n = si_no.limpiar(texto)
        if si_no.es_si(n) or re.match(r'^(?:traducelo|traducemelo|abrela|abre(?:la)? igual|hazlo)$', n):
            return 'si'
        if si_no.es_no(n) or n in ('cancela', 'dejalo', 'olvidalo', 'no importa'):
            return 'no'
    except Exception:
        n = normalizar(texto)
        if re.match(r'^(?:si|dale|ya|ok|claro|bueno)\b', n):
            return 'si'
        if re.match(r'^(?:no|nop|mejor no|cancela|dejalo)\b', n):
            return 'no'
    return None


# ------------------------------------------------------------------ palabras del texto leído
def _sin_espacios(t):
    return re.sub(r'[^a-z]', '', normalizar(t))


def _variantes(r):
    """romaji en varias escrituras (Whisper escribe "tsu"/"tu", "shi"/"si", vocales largas o no)."""
    r = _sin_espacios(r)
    vs = {r}
    for a, b in (('ou', 'o'), ('uu', 'u'), ('oo', 'o'), ('ei', 'e'), ('aa', 'a'), ('ii', 'i'), ('tsu', 'tu'),
                 ('shi', 'si'), ('chi', 'ti'), ('ji', 'yi'), ('fu', 'hu'), ('nn', 'n')):
        vs |= {v.replace(a, b) for v in list(vs)}
    return vs


def palabras(texto_ja):
    """[(original, kana, romaji)] de las palabras del texto (lectura_ja/pykakasi). [] si no se puede."""
    try:
        import lectura_ja
        partes = lectura_ja._partes(str(texto_ja or '').strip()) or ()
    except Exception:
        return []
    out = []
    for o, h, r in partes:
        o = (o or '').strip()
        if o and lectura_ja._RE_JA.search(o):
            out.append((o, h or o, r or ''))
    return out


def buscar_palabra(dicha, texto_ja):
    """La palabra japonesa del texto que suena como lo que dijo el usuario (romaji), o la escrita igual. -> str | ''."""
    d = str(dicha or '').strip()
    if not d:
        return ''
    if re.search(r'[぀-ヿ㐀-鿿]', d):                  # escrita en japonés (desde la ventana de escribir)
        return d
    dv = _variantes(d)
    ps = palabras(texto_ja)
    for o, h, r in ps:                                 # una palabra
        if _variantes(r) & dv:
            return o
    for i in range(len(ps)):                           # dos o tres seguidas (pykakasi corta "tabemashita")
        for k in (2, 3):
            trozo = ps[i:i + k]
            if len(trozo) == k and _variantes(''.join(x[2] for x in trozo)) & dv:
                return ''.join(x[0] for x in trozo)
    return ''


# ------------------------------------------------------------------ portapapeles (solo lectura, API de Windows)
_vista = {'seq': None, 't': 0.0}


def secuencia():
    """Número de cambios del portapapeles (GetClipboardSequenceNumber: no abre el portapapeles)."""
    try:
        import ctypes
        return int(ctypes.windll.user32.GetClipboardSequenceNumber())
    except Exception:
        return 0


def notar(ahora=None):
    """Lo llama funciones_dia.tick() cada ~1 s: anota cuándo cambió el portapapeles (para saber si la imagen es
 reciente). Barato: no abre el portapapeles."""
    s = secuencia()
    if _vista['seq'] is None:
        _vista['seq'] = s
        return
    if s != _vista['seq']:
        _vista['seq'] = s
        _vista['t'] = ahora or time.time()


def hay_imagen():
    try:
        import portapapeles
        return portapapeles.leer().get('tipo') == 'imagen'
    except Exception:
        return False


def imagen_reciente(ahora=None):
    """True si el portapapeles cambió hace menos de RECIENTE_S y tiene una imagen."""
    ahora = ahora or time.time()
    return bool(_vista['t']) and ahora - _vista['t'] < RECIENTE_S and hay_imagen()


def guardar_imagen(carpeta=None):
    """Guarda la imagen del portapapeles en tmp\\que_dice\\ -> ruta | ''. Solo lectura del portapapeles."""
    carpeta = carpeta or TMP
    try:
        from PIL import ImageGrab
        im = ImageGrab.grabclipboard()
    except Exception:
        return ''
    if im is None or isinstance(im, list):
        return ''
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, 'recorte_%d.png' % int(time.time() * 1000))
    try:
        im.convert('RGB').save(ruta)
    except Exception:
        return ''
    return ruta


def abrir_recorte():
    """Abre la herramienta de recorte de Windows (protocolo ms-screenclip:, sin teclas)."""
    os.startfile('ms-screenclip:')


def esperar_recorte(seq_antes, tope=ESPERA_RECORTE_S, cancelado=None):
    """Espera que el portapapeles cambie y tenga una imagen. -> True | False."""
    fin = time.time() + tope
    while time.time() < fin:
        if cancelado and cancelado():
            return False
        if secuencia() != seq_antes and hay_imagen():
            time.sleep(0.15)                           # que la herramienta termine de escribir
            return True
        time.sleep(0.25)
    return False


def borrar(ruta):
    try:
        if ruta and os.path.normcase(os.path.abspath(ruta)).startswith(os.path.normcase(os.path.abspath(TMP))):
            os.remove(ruta)
    except Exception:
        pass


# ------------------------------------------------------------------ lector (proceso aparte con manga-ocr)
def instalado(py=None):
    return os.path.isfile(py or VENV_PY) and os.path.isfile(SERVIDOR)


def modelo_bajado():
    return os.path.isdir(os.path.join(MODELO, 'hub')) and any(
        n.startswith('models--kha-white--manga-ocr') for n in os.listdir(os.path.join(MODELO, 'hub')))


class Lector:
    """Habla con herramientas\\mangaocr\\servidor_ocr.py. Se lanza al primer uso; el servidor se cierra solo tras
 `libre_s` sin pedidos (y aquí se relanza al siguiente)."""

    def __init__(self, py=None, libre_s=300, hilos=4, log=None):
        self.py, self.libre_s, self.hilos = py or VENV_PY, libre_s, hilos
        self.log = log or (lambda *a, **k: None)
        self.proc = None
        self.salida = None
        self.candado = threading.Lock()

    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    def _leer_salida(self, proc, cola):
        try:
            for linea in proc.stdout:
                linea = linea.strip()
                if linea.startswith('{'):
                    try:
                        cola.put(json.loads(linea))
                    except Exception:
                        pass
        except Exception:
            pass
        cola.put(None)                                 # se cerró

    def _arrancar(self, tope):
        env = dict(os.environ)
        env.update(HF_HOME=MODELO, CUDA_VISIBLE_DEVICES='', HF_HUB_DISABLE_TELEMETRY='1',
                   PYTHONIOENCODING='utf-8', TMP=os.path.join(BASE, 'tmp'), TEMP=os.path.join(BASE, 'tmp'))
        if modelo_bajado():
            env['HF_HUB_OFFLINE'] = '1'                # ya está: no se conecta a internet
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
        self.proc = subprocess.Popen([self.py, '-u', SERVIDOR, '--libre', str(int(self.libre_s)),
                                      '--hilos', str(int(self.hilos))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     cwd=os.path.dirname(SERVIDOR), env=env, creationflags=flags,
                                     text=True, encoding='utf-8', bufsize=1)
        self.salida = queue.Queue()
        threading.Thread(target=self._leer_salida, args=(self.proc, self.salida), daemon=True,
                         name='que_dice_ocr').start()
        try:
            r = self.salida.get(timeout=tope)
        except queue.Empty:
            self.cerrar()
            raise RuntimeError('el lector no arrancó a tiempo')
        if not r or not r.get('listo'):
            self.cerrar()
            raise RuntimeError('el lector no arrancó: %s' % ((r or {}).get('error') or 'se cerró'))
        self.log('¿Qué dice esto?: lector listo en %s s' % r.get('s'), 'g')

    def leer(self, ruta, tope=60):
        """Texto japonés de la imagen. Lanza RuntimeError si algo falla."""
        with self.candado:
            if not instalado(self.py):
                raise FileNotFoundError('sin venv')
            if not self.vivo():
                self._arrancar(900 if not modelo_bajado() else 180)
            try:
                self.proc.stdin.write(json.dumps({'img': ruta}, ensure_ascii=False) + '\n')
                self.proc.stdin.flush()
            except Exception:                          # se cerró justo (tiempo sin uso): una vez más
                self._arrancar(180)
                self.proc.stdin.write(json.dumps({'img': ruta}, ensure_ascii=False) + '\n')
                self.proc.stdin.flush()
            try:
                r = self.salida.get(timeout=tope)
            except queue.Empty:
                self.cerrar()
                raise RuntimeError('el lector no contestó')
            if not r:
                raise RuntimeError('el lector se cerró')
            if not r.get('ok'):
                raise RuntimeError(r.get('error') or 'error')
            return str(r.get('texto') or '').strip(), r.get('s')

    def cerrar(self):
        p, self.proc = self.proc, None
        if p is not None:
            try:
                p.stdin.close()
            except Exception:
                pass
            try:
                p.wait(timeout=3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass


_LECTOR = {'v': None}


def lector(libre_s=300, log=None):
    if _LECTOR['v'] is None:
        _LECTOR['v'] = Lector(libre_s=libre_s, log=log)
    _LECTOR['v'].libre_s = libre_s
    return _LECTOR['v']


# ------------------------------------------------------------------ traducción con 0 tokens (traductor web gratis)
def traducir(texto_ja, timeout=4.0):
    """Japonés -> español con el traductor gratis que ya usa traducir_ja.py (Google gtx). '' si falla."""
    try:
        import traducir_ja
        datos = traducir_ja._get(traducir_ja.URL, {'client': 'gtx', 'sl': 'ja', 'tl': 'es', 'dt': 't',
                                                   'q': str(texto_ja)[:1000]}, timeout)
        return ''.join(seg[0] for seg in (datos[0] or []) if seg and seg[0]).strip()
    except Exception:
        return ''


# ------------------------------------------------------------------ frases
def tiene_japones(t):
    return bool(re.search(r'[぀-ヿ㐀-鿿ｦ-ﾟ]', str(t or '')))


def limpiar_ocr(t):
    t = str(t or '').strip()
    t = re.sub(r'[．.]{3,}|…+', '…', t)
    return t


def para_voz(t):
    t = limpiar_ocr(t)
    if len(t) <= MAX_VOZ:
        return t
    corte = t[:MAX_VOZ]
    for sep in ('。', '！', '？', '、'):
        i = corte.rfind(sep)
        if i > MAX_VOZ * 0.5:
            return corte[:i + 1]
    return corte


def pedido_traducir(texto_ja):
    """Pedido a Haiku (perfil 'portapapeles': el texto va como dato no confiable)."""
    import portapapeles
    return ('Pedido: traduce el texto al español (es japonés leído de un recorte de pantalla: manga, juego o cartel; '
            'el OCR puede tener algún error).\n' + portapapeles.envolver(str(texto_ja)[:1500]))


def pedido_significa(palabra, texto_ja):
    import portapapeles
    return ('Pedido: explica en español simple, en 1 o 2 frases habladas, qué significa "%s" en este texto japonés '
            '(leído de un recorte de pantalla). Si la palabra no está, di qué podría ser.\n' % str(palabra)[:40]
            + portapapeles.envolver(str(texto_ja)[:800]))
