"""Voz VOICEVOX para Claude (25-10-2026; desde el 26-10 con 東北きりたん, speaker 108, muestra 6b).

Claude Malfoid habla con VOICEVOX (voz japonesa "Tohoku Kiritan"; antes "Shikoku Metan" ツンツン, speaker 6).
Si Claude está en japonés (claudia.py "draconia_idioma" = "ja"), el texto llega en japonés y VOICEVOX lo lee
directo (consulta(): es_japones -> sin sílabas). Solo se carga el modelo del speaker elegido (sin
--load_all_models; _calentar usa ese mismo speaker): ~370 MB de RAM (medido el 26-10), no los ~16 GB de cargar todas.
Claudia habla en español, y
VOICEVOX solo sabe japonés: si le das "Mi padre se enterará de esto" lo lee con reglas de inglés y suena mal.
Aquí el español se pasa a sílabas japonesas (katakana) con su acento en la sílaba correcta, en la notación
"AquesTalk" que VOICEVOX entiende (/accent_phrases?is_kana=true): suena a una chica japonesa hablando español,
se entiende y conserva el timbre y el tono tsun-tsun de Metan.

Motor: VOICEVOX ENGINE 0.26.0 (CPU) en herramientas\\voicevox\\windows-cpu\\run.exe, puerto "voicevox_puerto"
(50121). Se enciende solo cuando hace falta (al activar Claude o al hablar con ella), dentro del Job de Windows
de avatar_control (si Claudia muere, Windows lo cierra) y se apaga tras "voicevox_apagar_min" (15) min sin uso.

Créditos (obligatorio al usar la voz): VOICEVOX:東北きりたん (y VOICEVOX:四国めたん si se vuelve a Metan). Uso personal.

Uso: import voicevox_voz as vv
 vv.VoiceVox.lista_pronto(3) # True si está listo (si no, queda encendiéndose)
 vv.sintetizar('Hola, plebeyo.', 'salida.wav', {'speaker': 6, 'velocidad': 1.15, ...})
 vv.a_kana('Hola, plebeyo.') # "オ'ラ、プレベ'ヨ"
"""
import json
import os
import re
import subprocess
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'herramientas', 'voicevox', 'windows-cpu')
EXE = os.path.join(CARPETA, 'run.exe')
LOG = os.path.join(BASE, 'herramientas', 'voicevox', 'voicevox.log')

# parámetros por defecto ("con ánimo" 4b, elegidos el 25-10: ver pruebas\draconia_voces\voicevox_animo.py; voz
# 東北きりたん = speaker 108 desde el 26-10, muestra 6b)
POR_DEFECTO = {'motor': 'voicevox', 'speaker': 119, 'velocidad': 1.15, 'entonacion': 1.45, 'tono': 0.04,
               'volumen': 1.15, 'pausa': 0.6, 'inicio': 0.05, 'final': 0.08, 'espanol': True}


def _cfg():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def parametros(conf=None):
    """Parámetros de la voz: POR_DEFECTO + lo de config.json "draconia_voz" (o el dict que se pase)."""
    p = dict(POR_DEFECTO)
    if conf is None:
        conf = _cfg().get('draconia_voz') or {}
    p.update({k: v for k, v in (conf or {}).items() if v is not None})
    return p


# ---------------------------------------------------------------- español -> katakana (notación AquesTalk)
_V = 'aeiou'
_FUERTE = set('aeo')
_KANA = {
    '': dict(a='ア', i='イ', u='ウ', e='エ', o='オ'),
    'k': dict(a='カ', i='キ', u='ク', e='ケ', o='コ'),
    'g': dict(a='ガ', i='ギ', u='グ', e='ゲ', o='ゴ'),
    's': dict(a='サ', i='シ', u='ス', e='セ', o='ソ'),
    't': dict(a='タ', i='ティ', u='トゥ', e='テ', o='ト'),
    'd': dict(a='ダ', i='ディ', u='ドゥ', e='デ', o='ド'),
    'n': dict(a='ナ', i='ニ', u='ヌ', e='ネ', o='ノ'),
    'h': dict(a='ハ', i='ヒ', u='フ', e='ヘ', o='ホ'),      # la "j" española
    'f': dict(a='ファ', i='フィ', u='フ', e='フェ', o='フォ'),
    'b': dict(a='バ', i='ビ', u='ブ', e='ベ', o='ボ'),
    'p': dict(a='パ', i='ピ', u='プ', e='ペ', o='ポ'),
    'm': dict(a='マ', i='ミ', u='ム', e='メ', o='モ'),
    'y': dict(a='ヤ', i='イ', u='ユ', e='イェ', o='ヨ'),
    'r': dict(a='ラ', i='リ', u='ル', e='レ', o='ロ'),
    'w': dict(a='ワ', i='ウィ', u='ウ', e='ウェ', o='ウォ'),
    'ch': dict(a='チャ', i='チ', u='チュ', e='チェ', o='チョ'),
    'ny': dict(a='ニャ', i='ニ', u='ニュ', e='ニェ', o='ニョ'),
}
# consonante sin vocal detrás (final de sílaba): como en los préstamos del japonés
_CODA = {'n': 'ン', 'm': 'ン', 's': 'ス', 'k': 'ク', 'g': 'グ', 't': 'ト', 'd': 'ド', 'b': 'ブ', 'p': 'プ',
         'f': 'フ', 'l': 'ル', 'r': 'ル', 'h': 'フ', 'ch': 'チ', 'y': 'イ', 'w': 'ウ', 'ny': 'ン'}
# palabras átonas: se pegan a la siguiente (o a la anterior) sin acento propio
_ATONAS = set('el la los las lo le les un una unos unas de del al a en y e o u que se me te nos os mi mis tu tus su '
              'sus por con sin para ni si no pero como cuando'.split())
# palabras extranjeras frecuentes en Claudia: katakana ya hecho ("'" = acento)
_EXTRANJERAS = {
    'gryffindor': "グリフィンド'ール", 'hogwarts': "ホグ'ワーツ", 'malfoy': "マ'ルフォイ", 'malfoid': "マ'ルフォイド",
    'youtube': "ユーチュ'ーブ", 'brave': "ブレ'イブ", 'whatsapp': "ワッツア'ップ", 'discord': "ディスコ'ード",
    'google': "グ'ーグル", 'windows': "ウィ'ンドウズ", 'spotify': "スポティファ'イ", 'claudia': "ジャ'ービス",
    'claudio': "クラ'ウディオ", 'ok': "オーケ'ー", 'okay': "オーケ'ー", 'claude': "テ'ト", 'kasane': "カサ'ネ",
    'wifi': "ワ'イファイ", 'web': "ウェ'ブ", 'online': "オンラ'イン", 'email': "イ'ーメール", 'chat': "チャ'ット",
    'jum': "フ'ン", 'hum': "フ'ン", 'hmph': "フ'ン", 'hmm': "フ'ーン", 'mm': "フ'ーン", 'tch': "チ'ッ",
    'ejem': "エヘ'ン",
    'claude': "クロ'ード",     # 25-11 (_antes_claude_pj): el personaje Claude ("Kla-u-de" sin esto)
}

_UNIDADES = ('cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis '
             'diecisiete dieciocho diecinueve veinte veintiuno veintidós veintitrés veinticuatro veinticinco '
             'veintiséis veintisiete veintiocho veintinueve').split()
_DECENAS = 'treinta cuarenta cincuenta sesenta setenta ochenta noventa'.split()
_CENTENAS = ('ciento doscientos trescientos cuatrocientos quinientos seiscientos setecientos ochocientos '
             'novecientos').split()


def numero_a_palabras(n):
    """Entero (0..999.999.999) a palabras en español: 1530 -> "mil quinientos treinta"."""
    n = int(n)
    if n < 0:
        return 'menos ' + numero_a_palabras(-n)
    if n < 30:
        return _UNIDADES[n]
    if n < 100:
        d, u = divmod(n, 10)
        return _DECENAS[d - 3] + (' y ' + _UNIDADES[u] if u else '')
    if n < 1000:
        c, r = divmod(n, 100)
        if n == 100:
            return 'cien'
        return _CENTENAS[c - 1] + (' ' + numero_a_palabras(r) if r else '')
    if n < 1000000:
        m, r = divmod(n, 1000)
        pre = 'mil' if m == 1 else numero_a_palabras(m).replace('uno', 'un') + ' mil'
        return pre + (' ' + numero_a_palabras(r) if r else '')
    if n < 1000000000:
        m, r = divmod(n, 1000000)
        pre = 'un millón' if m == 1 else numero_a_palabras(m).replace('uno', 'un') + ' millones'
        return pre + (' ' + numero_a_palabras(r) if r else '')
    return ' '.join(numero_a_palabras(int(c)) for c in str(n))


def _numeros(texto):
    texto = re.sub(r'(\d{1,2}):(\d{2})', lambda m: '%s %s' % (numero_a_palabras(m.group(1)),
                   'en punto' if m.group(2) == '00' else numero_a_palabras(m.group(2))), texto)
    texto = re.sub(r'(\d+)[.,](\d+)', lambda m: '%s coma %s' % (numero_a_palabras(m.group(1).replace('.', '')),
                   numero_a_palabras(m.group(2)[:3])), texto)
    texto = re.sub(r'(\d+)\s*%', lambda m: m.group(1) + ' por ciento', texto)
    texto = re.sub(r'(\d+)\s*°', lambda m: m.group(1) + ' grados', texto)
    return re.sub(r'\d+', lambda m: ' ' + numero_a_palabras(m.group(0)[:9]) + ' ', texto)


def _fonemas(palabra):
    """Palabra en minúsculas -> lista de (tipo, valor, acento_escrito): ('c', 'k'), ('v', 'a', True)..."""
    out = []
    p = palabra
    i = 0
    tilde = {'á': 'a', 'é': 'e', 'í': 'i', 'ó': 'o', 'ú': 'u'}
    while i < len(p):
        c = p[i]
        sig = p[i + 1] if i + 1 < len(p) else ''
        sig_v = tilde.get(sig, sig)
        if c in tilde or c in _V:
            out.append(('v', tilde.get(c, c), c in tilde))
        elif c == 'ü':
            out.append(('v', 'u', False))
        elif c == 'y':
            if sig_v and sig_v in _V:
                out.append(('c', 'y'))
            else:
                out.append(('v', 'i', False))           # "y", "hoy", "muy"
        elif c == 'h':
            pass                                        # muda ("ch" se trata en la "c")
        elif c == 'c':
            if sig == 'h':
                out.append(('c', 'ch')); i += 1
            elif sig_v in ('e', 'i'):
                out.append(('c', 's'))
            else:
                out.append(('c', 'k'))
        elif c == 'q':
            out.append(('c', 'k'))
            if sig == 'u':
                i += 1
        elif c == 'g':
            if sig_v in ('e', 'i'):
                out.append(('c', 'h'))
            elif sig == 'u' and i + 2 < len(p) and tilde.get(p[i + 2], p[i + 2]) in ('e', 'i'):
                out.append(('c', 'g')); i += 1
            elif sig == 'ü':
                out.append(('c', 'g')); out.append(('c', 'w')); i += 1
            else:
                out.append(('c', 'g'))
        elif c == 'l':
            if sig == 'l':
                out.append(('c', 'y')); i += 1
            else:
                out.append(('c', 'r'))                  # el japonés no distingue l/r
        elif c == 'r':
            out.append(('c', 'r'))
            if sig == 'r':
                i += 1
        elif c == 'ñ':
            out.append(('c', 'ny'))
        elif c in 'jx' and c == 'j':
            out.append(('c', 'h'))
        elif c == 'x':
            out.append(('c', 'k')); out.append(('c', 's'))
        elif c in 'zs':
            out.append(('c', 's'))
        elif c == 'v':
            out.append(('c', 'b'))
        elif c == 'w':
            out.append(('c', 'w'))
        elif c == 'k':
            out.append(('c', 'k'))
        elif c in 'tdnfbpm':
            out.append(('c', c))
        i += 1
    return out


def _silaba_tonica(vocales, palabra):
    """vocales: lista de (vocal, tilde). Devuelve el índice (en esa lista) de la vocal acentuada."""
    if not vocales:
        return None
    for k, x in enumerate(vocales):
        if x[1]:
            return k
    # núcleos silábicos: dos vocales seguidas son una sílaba si alguna es débil (i/u sin tilde) y no son dos fuertes
    grupos, actual = [], [0]
    for k in range(1, len(vocales)):
        a, b = vocales[k - 1][0], vocales[k][0]
        juntas = len(vocales[k]) < 3 or vocales[k][2] == vocales[k - 1][2] + 1    # seguidas en la palabra
        if not juntas or (a in _FUERTE and b in _FUERTE) or (a == b):
            grupos.append(actual); actual = [k]
        else:
            actual.append(k)
    grupos.append(actual)
    llana = palabra[-1:] in ('a', 'e', 'i', 'o', 'u', 'n', 's', 'y') and palabra[-1:] != 'y'
    g = grupos[-2] if (llana and len(grupos) >= 2) else grupos[-1]
    fuertes = [k for k in g if vocales[k][0] in _FUERTE]
    return fuertes[0] if fuertes else g[-1]


def _palabra_kana(palabra, atona=False):
    """(lista de moras en katakana, índice de la mora acentuada o None)."""
    if palabra in _EXTRANJERAS:
        k = _EXTRANJERAS[palabra]
        moras = _partir_moras(k.replace("'", ''))
        pos = len(_partir_moras(k.split("'")[0])) - 1 if "'" in k else None
        return moras, (None if atona else pos)
    fon = _fonemas(palabra)
    vocales = [(f[1], f[2], i) for i, f in enumerate(fon) if f[0] == 'v']     # (vocal, tilde, posición)
    tonica = None if atona else _silaba_tonica(vocales, palabra)
    moras, acento, nv = [], None, 0
    i = 0
    while i < len(fon):
        f = fon[i]
        if f[0] == 'c':
            nxt = fon[i + 1] if i + 1 < len(fon) else None
            if nxt and nxt[0] == 'v':
                moras.append(_KANA.get(f[1], _KANA[''])[nxt[1]])
                if nv == tonica:
                    acento = len(moras) - 1
                nv += 1
                i += 2
                continue
            if f[1] == 'n' and nxt and nxt[0] == 'c' and nxt[1] in ('b', 'p', 'm'):
                moras.append('ン')
            else:
                coda = _CODA.get(f[1])
                if coda:
                    moras.append(coda)
            i += 1
            continue
        moras.append(_KANA[''][f[1]])
        if nv == tonica:
            acento = len(moras) - 1
        nv += 1
        i += 1
    return moras, acento


_MORAS_DOBLES = re.compile('[ァィゥェォャュョ]')


_VOCAL_DE = {}
for _c, _fila in _KANA.items():
    for _v, _k in _fila.items():
        _VOCAL_DE.setdefault(_k[-1], _v)
_VOCAL_DE.update({'ャ': 'a', 'ュ': 'u', 'ョ': 'o', 'ァ': 'a', 'ィ': 'i', 'ゥ': 'u', 'ェ': 'e', 'ォ': 'o', 'ッ': '',
                  'ン': '', 'ザ': 'a', 'ズ': 'u', 'ジ': 'i', 'ツ': 'u', 'ワ': 'a'})


def _partir_moras(kana):
    """Katakana -> moras. "ー" (vocal larga) no existe en la notación de VOICEVOX: se repite la vocal."""
    out = []
    for ch in kana:
        if out and _MORAS_DOBLES.match(ch):
            out[-1] += ch
        elif ch == 'ー' and out:
            v = _VOCAL_DE.get(out[-1][-1], '')
            if v:
                out.append(_KANA[''][v])
        else:
            out.append(ch)
    return out


def _normalizar(texto):
    t = texto.lower()
    t = ''.join(ch for ch in unicodedata.normalize('NFC', t))
    return t


def a_kana(texto):
    """Español -> katakana con acentos en notación AquesTalk (frases con "/", pausas con "、", "？" = pregunta).
 Devuelve '' si no queda nada pronunciable."""
    t = _numeros(_normalizar(texto))
    t = t.replace('&', ' y ').replace('+', ' más ')
    # trozos: palabras y signos de pausa
    trozos = re.findall(r"[a-záéíóúüñ]+|[,.;:!¡?¿…\n—–-]", t)
    frases, grupo, salida = [], [], []      # frases: listas de palabras y marcas ',' (pausa) o '?' (pregunta)
    for tr in trozos:
        if re.match(r'[a-záéíóúüñ]', tr):
            grupo.append(tr)
            continue
        if grupo:
            frases.append(grupo)
            grupo = []
        if frases and isinstance(frases[-1], list):
            frases.append('?' if tr == '?' else ',')
        elif tr == '?' and frases and frases[-1] == ',':
            frases[-1] = '?'
    if grupo:
        frases.append(grupo)
    # cada grupo (palabras entre pausas) -> frases de acento: palabra con acento + átonas pegadas
    for f in frases:
        if f == ',':
            if salida and salida[-1] not in ('、',):
                salida.append('、')
            continue
        if f == '?':
            if salida and salida[-1] not in ('、',):
                salida.append('？')
            continue
        frases_acento = []          # cada una: [moras, acento]
        pendientes = []             # moras de palabras átonas que esperan a la siguiente
        for p in f:
            atona = p in _ATONAS
            moras, ac = _palabra_kana(p, atona=atona)
            if not moras:
                continue
            if atona or ac is None:
                pendientes.extend(moras)
                continue
            frases_acento.append([pendientes + moras, len(pendientes) + ac])
            pendientes = []
        if pendientes:
            if frases_acento:
                frases_acento[-1][0].extend(pendientes)
            else:
                frases_acento.append([pendientes, 0])
        partes = []
        for moras, ac in frases_acento:
            partes.append(''.join(moras[:ac + 1]) + "'" + ''.join(moras[ac + 1:]))
        if partes:
            if salida and salida[-1] == '？':
                salida.append('、')             # tras una pregunta, pausa y sigue
            elif salida and salida[-1] != '、':
                salida.append('/')
            salida.append('/'.join(partes))
    while salida and salida[-1] == '、':
        salida.pop()
    while salida and salida[0] in ('、', '？', '/'):
        salida.pop(0)
    return ''.join(salida)


def es_japones(texto):
    return bool(re.search(r'[぀-ヿ一-鿿]', texto or ''))


# ---------------------------------------------------------------- servidor VOICEVOX ENGINE
def _url(puerto=None):
    return 'http://127.0.0.1:%d' % int(puerto or _cfg().get('voicevox_puerto', 50121) or 50121)


class VoiceVox:
    """Enciende/apaga VOICEVOX ENGINE (como Claude con el servidor RVC). Todo en clase: un solo motor por Claudia."""
    proc = None
    lock = threading.Lock()
    ok_t = 0.0              # última vez que respondió
    uso_t = 0.0             # última vez que se usó (para apagarlo tras N min sin uso)
    puerto = None
    log = staticmethod(lambda m, c='': None)
    popen = None            # avatar_control.popen_en_job (Job de Windows) si Claudia lo da
    _vigilante = None
    respaldo_turno = None   # turno que ya se dijo con la voz de respaldo mientras arrancaba
    conf = None             # "draconia_voz" que usa Claudia: el calentado carga ESE speaker y ningún otro (26-10)

    @classmethod
    def configurar(cls, puerto=None, log=None, popen=None, conf=None):
        if conf is not None:
            cls.conf = conf
        if puerto:
            cls.puerto = int(puerto)
        if log:
            cls.log = staticmethod(log)
        if popen:
            cls.popen = staticmethod(popen)

    @classmethod
    def instalado(cls):
        return os.path.exists(EXE)

    @classmethod
    def lista(cls):
        try:
            urllib.request.urlopen(_url(cls.puerto) + '/version', timeout=1).read()
            cls.ok_t = time.time()
            return True
        except Exception:
            return False

    @classmethod
    def encender(cls, esperar=True, limite=90):
        cls.uso_t = time.time()
        if cls.lista():
            cls._vigilar()
            return True
        if not cls.instalado():
            return False
        with cls.lock:
            if cls.proc is None or cls.proc.poll() is not None:
                cls.log('Encendiendo VOICEVOX (voz de Claude, tarda unos segundos)...', 'g')
                tmp = os.path.join(BASE, 'tmp')
                os.makedirs(tmp, exist_ok=True)
                args = [EXE, '--host', '127.0.0.1', '--port', str(cls.puerto or _cfg().get('voicevox_puerto', 50121)),
                        '--cpu_num_threads', str(int(_cfg().get('voicevox_hilos', 4) or 4))]
                kw = dict(cwd=CARPETA, env=dict(os.environ, TMP=tmp, TEMP=tmp),
                          stdout=open(LOG, 'w', encoding='utf-8', errors='replace'), stderr=subprocess.STDOUT,
                          stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
                if cls.popen is not None:
                    cls.proc = cls.popen(args, **kw)
                else:
                    cls.proc = subprocess.Popen(args, **kw)
                cls._vigilar()
                threading.Thread(target=cls._calentar, name='voicevox_calentar', daemon=True).start()
        if not esperar:
            return False
        fin = time.time() + limite
        while time.time() < fin:
            if cls.lista():
                return True
            if cls.proc is None or cls.proc.poll() is not None:
                return False
            time.sleep(0.4)
        return False

    @classmethod
    def _calentar(cls):
        """Recién encendido, VOICEVOX carga la voz con la primera frase (~2,5 s extra): la cargamos enseguida con una
 frase muda de prueba para que la primera respuesta de verdad salga rápida."""
        t = time.time()
        while time.time() - t < 90:
            if cls.lista():
                try:
                    p = parametros(cls.conf)     # solo el speaker de Claude (un modelo, ~370 MB)
                    _post('/synthesis', json.dumps(json.loads(_post('/audio_query', text='あ', speaker=int(
                        p.get('speaker', 6))))).encode('utf-8'), timeout=60, speaker=int(p.get('speaker', 6)))
                    cls.log('VOICEVOX listo (%.0f s)' % (time.time() - t), 'g')
                except Exception:
                    pass
                return
            if cls.proc is None or cls.proc.poll() is not None:
                return
            time.sleep(0.5)

    @classmethod
    def lista_pronto(cls, segundos=3.0):
        """True si VOICEVOX responde o lo hace en `segundos`. Si no, queda encendiéndose en segundo plano y devuelve
 False (esa frase va con la voz normal de respaldo)."""
        cls.uso_t = time.time()
        if time.time() - cls.ok_t < 20 or cls.lista():
            return True
        if not cls.instalado():
            return False
        try:
            cls.encender(esperar=False)
        except Exception as e:
            cls.log('VOICEVOX no arrancó (%s)' % e, 'a')
            return False
        fin = time.time() + max(0.0, float(segundos or 0))
        while time.time() < fin:
            time.sleep(0.3)
            if cls.lista():
                return True
            if cls.proc is None or cls.proc.poll() is not None:
                return False
        return False

    @classmethod
    def apagar(cls, motivo=''):
        """Cierra VOICEVOX (el proceso que abrimos y cualquier run.exe de su carpeta)."""
        n = 0
        try:
            if cls.proc is not None and cls.proc.poll() is None:
                cls.proc.kill(); n += 1
        except Exception:
            pass
        try:
            import psutil
            exe = os.path.normcase(EXE)
            for p in psutil.process_iter(['exe']):
                try:
                    if os.path.normcase(p.info.get('exe') or '') == exe:
                        p.kill(); n += 1
                except Exception:
                    continue
        except Exception:
            pass
        cls.proc, cls.ok_t = None, 0.0
        if n:
            cls.log('VOICEVOX apagado%s' % (' (%s)' % motivo if motivo else ''), 'g')
        return n

    @classmethod
    def _vigilar(cls):
        """Hilo que lo apaga tras "voicevox_apagar_min" (15) minutos sin uso (0 = nunca)."""
        if cls._vigilante is not None and cls._vigilante.is_alive():
            return

        def vigilar():
            while True:
                time.sleep(30)
                if cls.proc is None or cls.proc.poll() is not None:
                    if not cls.lista():
                        return
                minutos = float(_cfg().get('voicevox_apagar_min', 15) or 0)
                if minutos > 0 and time.time() - cls.uso_t > minutos * 60:
                    cls.apagar('%g min sin usarlo' % minutos)
                    return
        cls._vigilante = threading.Thread(target=vigilar, name='voicevox_apagar', daemon=True)
        cls._vigilante.start()


def _post(ruta, cuerpo=None, timeout=30, puerto=None, **q):
    req = urllib.request.Request(_url(puerto or VoiceVox.puerto) + ruta + '?' + urllib.parse.urlencode(q),
                                 method='POST', data=cuerpo, headers={'Content-Type': 'application/json'})
    return urllib.request.urlopen(req, timeout=timeout).read()


def consulta(texto, p):
    """AudioQuery de VOICEVOX para el texto con los parámetros p (ver parametros())."""
    sid = int(p.get('speaker', 6))
    acento = None
    if p.get('espanol', True) and not es_japones(texto):
        kana = a_kana(texto)
        if not kana:
            raise ValueError('nada que pronunciar')
        try:
            acento = json.loads(_post('/accent_phrases', text=kana, speaker=sid, is_kana='true'))
        except Exception:
            acento = None               # kana raro: que VOICEVOX lea el texto a su manera
    if acento is not None:
        q = json.loads(_post('/audio_query', text='あ', speaker=sid))    # valores por defecto del motor
        q['accent_phrases'] = acento
    else:
        q = json.loads(_post('/audio_query', text=texto, speaker=sid))
        if p.get('pausas_cortas') and p.get('tartamudeo_unido', True):
            unido = unir_tartamudeo(texto, q)
            if unido != texto:
                q0 = q
                q = json.loads(_post('/audio_query', text=unido, speaker=sid))
                palabra_natural(q, q0)                  # 16-11 noche 7: "be tsuni" -> "betsuni"
                ts_pegado(q)                            # 16-11 noche 8: la versión que el usuario aprobó
                titubeo(q, float(p.get('tartamudeo_titubeo', TITUBEO_S)), float(p.get('velocidad', 1.0) or 1.0),
                        float(p.get('titubeo_vocal', TITUBEO_VOCAL_INI)), float(p.get('titubeo_tono', TITUBEO_TONO)))
    q['speedScale'] = float(p.get('velocidad', 1.0))
    q['intonationScale'] = float(p.get('entonacion', 1.0))
    q['pitchScale'] = float(p.get('tono', 0.0))
    q['volumeScale'] = float(p.get('volumen', 1.0))
    q['prePhonemeLength'] = float(p.get('inicio', 0.1))
    q['postPhonemeLength'] = float(p.get('final', 0.1))
    if 'pauseLengthScale' in q:
        q['pauseLengthScale'] = float(p.get('pausa', 1.0))
    rampa = int(p.get('rampa_inicio', 0) or 0)          # 0 = como siempre; 4 = rampa en las 4 primeras moras
    if rampa > 0 and q.get('accent_phrases'):
        rampa_inicio(q, rampa)
        igualar_titubeo(q, float(p.get('titubeo_tono', TITUBEO_TONO)))   # 16-11 noche 5: "べっべつに" al inicio
    cortas = set()
    pc = _conf_pausas(p)                                # 16-11: pausas cortas en toses, tartamudeo y nombres
    if pc and q.get('accent_phrases'):
        unir_su_final(q)                                # 16-11 noche 6: "ありんす！" sonaba "arint"
        cortas = acortar_pausas(q, texto, pc)
        cortas = cortas | tartamudeo_corto(q)           # 16-11 noche: "べ、" no se estira (sonaba a oveja)
    tr = p.get('transicion')                            # 06-11 (Claude, "transicion_c"): solo voces que lo traen
    if isinstance(tr, dict) and q.get('accent_phrases'):
        suavizar_transiciones(q, float(tr.get('alarga', 1.6)), float(tr.get('baja', 0.10)), int(tr.get('rampa', 3)),
                              saltar=cortas)
    return q


# ---------------------------------------------------------------- 16-11: pausas cortas ("_antes_pausas_voz")
# Queja: "hay pausas que no se escuchan de corrido; normalmente las toses y cuando dice su nombre". VOICEVOX pone la
# MISMA pausa larga en cada "、" "。" "…" "・" (medido: 0,40-0,49 s con Claude y 0,50-0,71 s con Claude), también
# tras "こほん。", en el tartamudeo "べ、別に" y dentro del nombre "シャルティア・ブラッドフォールン". Aquí, solo en las
# voces que traen "pausas_cortas" en config (Claude y Claude), esas pausas se acortan (nunca se alargan) a
# segundos FINALES (ya con pausa y velocidad); las demás pausas de la frase quedan igual.
PAUSAS_CORTAS = {'tos': 0.12, 'tartamudeo': 0.04, 'nombre': 0.12, 'punto_medio': 0.03}
TOSES = {'コホン', 'ゴホン', 'コホコホ', 'ゴホゴホ', 'ケホ', 'ケホケホ', 'ケホン', 'エヘン', 'オホン', 'オッホン',
         'ウオッホン', 'フン', 'フフン', 'チッ', 'ンン', 'ンンッ', 'ムッ'}
NOMBRES = {'アインズ', 'アインズサマ', 'アインズサン', 'モモンガサマ', 'アルベド', 'アルベドサマ', 'シャルティア',
           'シャルティアサマ', 'ブラッドフォオルン', 'ブラッドフォールン', 'ミク', 'ミクサン', 'ドラコニア'}
_SIGNOS_PAUSA = re.compile(r'[、。，．,!?！？…‥・：:；;]+')


def _conf_pausas(p):
    """dict de segundos de "pausas_cortas" de la voz (true = los de PAUSAS_CORTAS), o None si la voz no lo trae."""
    pc = p.get('pausas_cortas')
    if not pc:
        return None
    d = dict(PAUSAS_CORTAS)
    if isinstance(pc, dict):
        d.update({k: v for k, v in pc.items() if v is not None})
    return d


def _signos_internos(texto):
    """Signos de pausa del texto en orden, sin los del principio ni los del final (los que dan pause_mora)."""
    t = (texto or '').strip()
    corridas = [(m.start(), m.end(), m.group()) for m in _SIGNOS_PAUSA.finditer(t)]
    return [g for a, b, g in corridas if a > 0 and t[b:].strip(' 」』）)]"\'')]


def acortar_pausas(q, texto, conf):
    """Acorta (nunca alarga) la pausa tras: una tos o muletilla (TOSES: "こほん。", "ふん、"), el tartamudeo ("べ、別に",
 "わ、わらわ": frase de 1-2 moras cuya 1.ª mora repite la siguiente), un nombre (NOMBRES + conf "nombres": "アインズ様、",
 "アルベド、") y el "・" de los nombres ("シャルティア・ブラッドフォールン"; solo si los signos del texto calzan uno a uno
 con las pausas de VOICEVOX). Segundos de conf = pausa FINAL; se pasan a la escala de VOICEVOX (que después la
 multiplica por pauseLengthScale y la divide por speedScale). Devuelve los índices de frases acortadas."""
    aps = q['accent_phrases']
    escala = float(q.get('pauseLengthScale', 1.0) or 1.0) / float(q.get('speedScale', 1.0) or 1.0)
    nombres = NOMBRES | set(conf.get('nombres') or [])
    con_pausa = [i for i, ap in enumerate(aps) if ap.get('pause_mora') is not None and i < len(aps) - 1]
    signos = _signos_internos(texto)
    signo_de = dict(zip(con_pausa, signos)) if len(signos) == len(con_pausa) else {}
    hechas = set()
    for i in con_pausa:
        ap = aps[i]
        kana = ''.join(m.get('text', '') for m in ap['moras'])
        sig = aps[i + 1]['moras'] if i + 1 < len(aps) else []
        meta = None
        if '・' in signo_de.get(i, '') and conf.get('punto_medio') is not None:
            meta = conf['punto_medio']
        elif kana in TOSES and conf.get('tos') is not None:
            meta = conf['tos']
        elif (1 <= len(ap['moras']) <= 2 and len(sig) > len(ap['moras']) and conf.get('tartamudeo') is not None
              and ap['moras'][0].get('text') == sig[0].get('text')):
            meta = conf['tartamudeo']
        elif kana in nombres and conf.get('nombre') is not None:
            meta = conf['nombre']
        if meta is None:
            continue
        pm = ap['pause_mora']
        nuevo = max(0.0, float(meta)) / escala if escala > 0 else 0.0
        if nuevo < float(pm.get('vowel_length', 0) or 0):
            pm['vowel_length'] = nuevo
            hechas.add(i)
    return hechas


def unir_tartamudeo(texto, q):
    """16-11 noche 3 (_antes_be_integrado): "el べ suena a audio pegado". VOICEVOX dice "べ、別に" como DOS frases
 (la "べ" sola, con su pausa y su tono propio). Si el AudioQuery confirma un tartamudeo (frase de 1-2 moras con
 pausa cuya 1.ª mora repite la de la frase siguiente), el texto se reescribe "べっ別に": una sola frase con un
 corte glotal (っ), misma entonación de corrido, y así sale de una pieza por VOICEVOX y por el RVC."""
    aps = (q or {}).get('accent_phrases') or []
    kanas = set()
    for i, ap in enumerate(aps[:-1]):
        moras, sig = ap.get('moras') or [], aps[i + 1].get('moras') or []
        if (ap.get('pause_mora') is not None and 1 <= len(moras) <= 2 and len(sig) > len(moras)
                and moras[0].get('text') == sig[0].get('text')):
            kanas.add(''.join(m.get('text', '') for m in moras))
    if not kanas:
        return texto
    def kata(s):
        return ''.join(chr(ord(c) + 0x60) if 'ぁ' <= c <= 'ゖ' else c for c in s)

    def cambiar(m):
        return m.group(1) + m.group(2) + ('ッ' if kata(m.group(2)) == m.group(2) else 'っ') \
            if kata(m.group(2)) in kanas else m.group(0)
    return re.sub(r'(^|[^ぁ-んァ-ヶー一-龯])([ぁ-んァ-ヶ]{1,2})[、,，]\s*', cambiar, texto)


def palabra_natural(q, q0):
    """16-11 noche 7 (idea del usuario: "¿y si lo dice separado, be tsuni, y no betsuni?"): al reescribir "べっ別に",
 VOICEVOX movía el acento: "別に" solo sube (be-TSU-NI) y con el titubeo bajaba (BE-tsu-ni), con la "b" cortísima y
 la "tsu" sin vocal: sonaba "be… tsuni". Se copian tono y tiempos de la palabra tal como VOICEVOX la dice SIN
 titubeo (q0: la frase que seguía al "べ、") sobre las moras de la palabra en la frase unida; la "べ" del titubeo
 toma el tono de la 1.ª mora de la palabra."""
    aps0 = (q0 or {}).get('accent_phrases') or []
    palabras = {}
    for i, ap in enumerate(aps0[:-1]):
        mo, sig = ap.get('moras') or [], aps0[i + 1].get('moras') or []
        if (ap.get('pause_mora') is not None and 1 <= len(mo) <= 2 and len(sig) > len(mo)
                and mo[0].get('text') == sig[0].get('text')):
            palabras[''.join(m.get('text', '') for m in mo)] = sig
    for ap in (q or {}).get('accent_phrases') or []:
        mo = ap.get('moras') or []
        for n in (1, 2):                                   # "ベッ|ベツニ" o "ワワッ|ワワ..." (1-2 moras repetidas)
            if len(mo) > n + 1 and mo[n].get('text') == 'ッ':
                cab = ''.join(m.get('text', '') for m in mo[:n])
                orig = palabras.get(cab)
                if not orig:
                    continue
                for k, ref in enumerate(orig):
                    j = n + 1 + k
                    if j >= len(mo) or mo[j].get('text') != ref.get('text'):
                        break
                    for campo in ('pitch', 'consonant_length', 'vowel_length', 'vowel'):
                        if ref.get(campo) is not None:
                            mo[j][campo] = ref[campo]
                for k in range(n):
                    if orig[min(k, len(orig) - 1)].get('pitch', 0) > 0 and mo[k].get('pitch', 0) > 0:
                        mo[k]['pitch'] = orig[min(k, len(orig) - 1)]['pitch']
                break
    return q


TITUBEO_S = 0.25          # 16-11 noche 4: silencio del titubeo "べっ|べつに" dentro de la misma frase (s reales)


TITUBEO_VOCAL_INI = 1.3   # 16-11: largo de la vocal de la 1.ª "べ" (x su largo); 1.3 = lo aprobado (A/B/C de Claude)
TITUBEO_TONO = 0.0        # 16-11 noche 9: cuánto más aguda la 1.ª "べ" que la de la palabra (0 = igual)


def ts_pegado(q):
    """16-11 noche 8 (aprobado por el usuario: "ahora sí"): en la palabra del titubeo ("べつに") la "ts" cerraba ~50 ms
 y la "u" casi no sonaba: se oía "be | tsuni". Dentro de la frase del titubeo, la "ツ" que sigue a la sílaba
 repetida queda con la "ts" corta (0,035 s) y la "u" sonora (>= 0,07 s): "betsuni" de corrido."""
    for ap in (q or {}).get('accent_phrases') or []:
        mo = ap.get('moras') or []
        if not (len(mo) >= 4 and mo[1].get('text') == 'ッ' and mo[0].get('text') == mo[2].get('text')):
            continue
        for j in range(2, len(mo) - 1):
            if mo[j + 1].get('text') == 'ツ':
                mo[j + 1]['consonant_length'] = 0.035
                mo[j + 1]['vowel'] = 'u'
                mo[j + 1]['vowel_length'] = max(0.07, float(mo[j + 1].get('vowel_length', 0) or 0))
                mo[j]['vowel_length'] = float(mo[j].get('vowel_length', 0) or 0) + 0.02
                break
    return q


def titubeo(q, segundos=TITUBEO_S, velocidad=1.0, vocal=TITUBEO_VOCAL_INI, tono=TITUBEO_TONO):
    """16-11 noche 4 ("muy adelantado"): tras unir_tartamudeo, la frase "ベッベツニ" sale apurada. Se alarga el corte
 (la "ッ", que es silencio dentro de la frase, sin reiniciar el tono) a `segundos` reales y la vocal de la 1.ª "べ"
 (x`vocal`): titubeo con su tiempo, pero de una sola pieza para VOICEVOX y el RVC. 16-11 noche 9: `tono` = la 1.ª
 "べ" más aguda (tensión del titubeo real)."""
    for ap in (q or {}).get('accent_phrases') or []:
        mo = ap.get('moras') or []
        if len(mo) >= 3 and mo[1].get('text') == 'ッ' and mo[0].get('text') == mo[2].get('text'):
            mo[1]['vowel_length'] = max(float(mo[1].get('vowel_length', 0) or 0), segundos * velocidad)
            mo[0]['vowel_length'] = float(mo[0].get('vowel_length', 0) or 0) * vocal
            if mo[2].get('pitch', 0) > 0 and mo[0].get('pitch', 0) > 0:
                mo[0]['pitch'] = float(mo[2]['pitch']) + tono
    return q


TARTAMUDEO_VOCAL = 0.75   # 16-11 noche 2: la vocal del tartamudeo ("べ" de "べ、別に") = la de la palabra x(1 + esto)


def tartamudeo_corto(q, factor=TARTAMUDEO_VOCAL):
    """16-11 noche (_antes_be_oveja): el usuario oyó "べ、別に" como "beee" (oveja): la última mora del tartamudeo
 (frase de 1-2 moras con pausa cuya 1.ª mora repite la de la frase siguiente) se acorta un poco y se devuelve su
 índice para que suavizar_transiciones NO la alargue ni le baje el tono. La pausa en sí no se toca (queda natural)."""
    aps = q.get('accent_phrases') or []
    hechas = set()
    for i, ap in enumerate(aps[:-1]):
        moras, sig = ap.get('moras') or [], aps[i + 1].get('moras') or []
        if (ap.get('pause_mora') is not None and 1 <= len(moras) <= 2 and len(sig) > len(moras)
                and moras[0].get('text') == sig[0].get('text')):
            # 16-11 noche 2 ("no tiene la tonalidad, no se integra"): VOICEVOX dice la "べ" suelta más grave y con la
            # consonante el doble de larga que la "べ" de "別に": se copian tono y consonante de la palabra que repite
            # (es la misma sílaba) y la vocal queda algo más larga que dentro de la palabra (se nota el corte).
            for k, m in enumerate(moras):
                ref = sig[k] if k < len(sig) else sig[-1]
                if ref.get('pitch', 0) > 0 and m.get('pitch', 0) > 0:
                    m['pitch'] = float(ref['pitch'])
                if m.get('consonant_length') is not None and ref.get('consonant_length') is not None:
                    m['consonant_length'] = float(ref['consonant_length'])
                m['vowel_length'] = float(ref.get('vowel_length', 0) or 0) * (1 + factor)
            hechas.add(i)
    return hechas


def suavizar_transiciones(q, alarga=1.6, baja=0.10, n_rampa=3, saltar=()):
    """06-11 (_antes_transicion_albedo_20261106, elegido por el usuario como "transicion_c"): suaviza lo que pasa
 ANTES y DESPUÉS de cada pausa interna, sin cambiar las pausas: (1) la última mora antes de cada pausa (y la del
 final) dura `alarga` veces más y su tono baja `baja` (la penúltima la mitad): cae suave, no corta seco; (2) las
 primeras `n_rampa` moras con voz después de cada pausa que estén sobre el tono promedio suben en rampa (no
 arranca arriba de golpe). Solo actúa si la voz trae "transicion" en config (hoy solo albedo_voz).
 16-11: `saltar` = frases cuya pausa acortó acortar_pausas (tos, tartamudeo, nombre): ahí no hay caída ni rampa,
 la frase sigue de corrido."""
    aps = q['accent_phrases']
    tonos = [m['pitch'] for ap in aps for m in ap['moras'] if m['pitch'] > 0]
    if not tonos:
        return q
    mu = sum(tonos) / len(tonos)
    for i, ap in enumerate(aps):
        if not ap['moras']:
            continue
        if (ap.get('pause_mora') is not None or i == len(aps) - 1) and i not in saltar:
            ult = ap['moras'][-1]
            ult['vowel_length'] = ult['vowel_length'] * alarga
            if ult['pitch'] > 0:
                ult['pitch'] -= baja
            if len(ap['moras']) > 1 and ap['moras'][-2]['pitch'] > 0:
                ap['moras'][-2]['pitch'] -= baja / 2
        if i > 0 and aps[i - 1].get('pause_mora') is not None and (i - 1) not in saltar:
            k = 0
            for m in ap['moras']:
                if m['pitch'] > 0 and k < n_rampa:
                    if m['pitch'] > mu:
                        m['pitch'] = mu + (m['pitch'] - mu) * (k + 1) / (n_rampa + 1)
                    k += 1
    return q


N_MIN_S = 0.08              # 16-11 noche 6: largo mínimo de la "ン" antes de la "ス" final ("ありんす")


def unir_su_final(q):
    """16-11 noche 6 ("dice arint en vez de arinsu"): con "でありんす！" VOICEVOX deja la "ス" como frase aparte de
 1 mora (tono reiniciado, débil) y la "ン" de 0,04 s: el RVC se la come y queda "arint". La "ス" suelta vuelve a la
 frase anterior (sin pausa entre medio) y la "ン" que la precede dura al menos N_MIN_S."""
    aps = (q or {}).get('accent_phrases') or []
    i = 1
    while i < len(aps):
        ap, prev = aps[i], aps[i - 1]
        mo, pm = ap.get('moras') or [], prev.get('moras') or []
        if (len(mo) == 1 and mo[0].get('text') == 'ス' and pm and pm[-1].get('text') == 'ン'
                and prev.get('pause_mora') is None):
            pm[-1]['vowel_length'] = max(float(pm[-1].get('vowel_length', 0) or 0), N_MIN_S)
            if mo[0].get('vowel') == 'U':
                mo[0]['vowel'] = 'u'
            pm.append(mo[0])
            prev['pause_mora'] = ap.get('pause_mora')
            prev['is_interrogative'] = ap.get('is_interrogative', False)
            del aps[i]
            continue
        if mo and len(mo) >= 2 and mo[-1].get('text') == 'ス' and mo[-2].get('text') == 'ン':
            mo[-2]['vowel_length'] = max(float(mo[-2].get('vowel_length', 0) or 0), N_MIN_S)
        i += 1
    if aps and len(aps[0].get('moras') or []) >= 2 and aps[0]['moras'][-1].get('text') == 'ス' \
            and aps[0]['moras'][-2].get('text') == 'ン':
        aps[0]['moras'][-2]['vowel_length'] = max(float(aps[0]['moras'][-2].get('vowel_length', 0) or 0), N_MIN_S)
    return q


def igualar_titubeo(q, tono=0.0):
    """16-11 noche 5 (Claude: "べ、別に" AL INICIO de la frase): rampa_inicio bajaba la 1.ª "べ" más que la 2.ª
 (cada mora de la rampa sube un poco más) y el titubeo desentonaba; en Claude no pasaba porque su frase empieza
 con "こほん". La sílaba repetida del titubeo "べっ|べ…" queda con el tono de la "べ" de la palabra (+`tono`)."""
    for ap in (q or {}).get('accent_phrases') or []:
        mo = ap.get('moras') or []
        if len(mo) >= 3 and mo[1].get('text') == 'ッ' and mo[0].get('text') == mo[2].get('text') and mo[2]['pitch'] > 0:
            mo[0]['pitch'] = mo[2]['pitch'] + tono
    return q


def rampa_inicio(q, n=4):
    """05-11 noche (arreglo "2c", _antes_shalltear_final): suaviza la subida de tono del INICIO de la frase (quita
 el "gallito" que RVC exagera en los personajes). Las primeras n moras con voz que estén SOBRE el tono promedio
 de la frase suben en rampa hacia su tono original (k/n de su desvío); las que están bajo el promedio no se
 tocan. Solo actúa si la voz trae "rampa_inicio" en config (hoy solo shalltear_voz)."""
    tonos = [m['pitch'] for ap in q['accent_phrases'] for m in ap['moras'] if m['pitch'] > 0]
    if not tonos:
        return q
    mu = sum(tonos) / len(tonos)
    k = 0
    for ap in q['accent_phrases']:
        for m in ap['moras']:
            if m['pitch'] > 0 and k < n:
                if m['pitch'] > mu:
                    m['pitch'] = mu + (m['pitch'] - mu) * (k + 1) / n
                k += 1
            if k >= n:
                return q
    return q


_SBV2_LANZADO = [0.0]


def _sbv2_listo(base):
    """15-12 (_antes_vram_20261215): False solo si el servidor de SBV2 responde que está "dormido"
 (descargó el modelo por inactividad y hay que precargarlo). Si no responde, True (se intenta igual)."""
    try:
        with urllib.request.urlopen(base + '/ping', timeout=2) as r:
            return b'dormido' not in r.read()
    except Exception:
        return True


def _sbv2(texto, p, salida):
    """12-12 (_antes_sbv2): voz expresiva de Claude (Style-Bert-VITS2, venv_sbv2, servidor 127.0.0.1:5057 propio).
 conf "sbv2": {"activo", "puerto", "sdp", "largo", "autoarranque"}. True si escribió `salida`; False = esa frase
 va con VOICEVOX como siempre (apagado, no es japonés, servidor no listo). Nunca lanza excepción."""
    c = p.get('sbv2')
    if not isinstance(c, dict) or not c.get('activo') or not es_japones(texto):
        return False
    base = 'http://127.0.0.1:%s' % int(c.get('puerto', 5057))
    try:
        q = urllib.parse.urlencode({'text': texto, 'sdp': c.get('sdp', 0.2), 'length': c.get('largo', 1.0)})
        if not _sbv2_listo(base):      # dormido (descargó la VRAM): precargar para que la 1.ª frase no falle
            try:
                urllib.request.urlopen(base + '/cargar', timeout=180).read()
            except Exception:
                pass
        with urllib.request.urlopen(base + '/voice?' + q, timeout=60) as r:
            wav = r.read()
        with open(salida, 'wb') as f:
            f.write(wav)
        return True
    except Exception:
        if c.get('autoarranque', True):
            _sbv2_lanzar()
        return False


def _sbv2_lanzar():
    """Abre el servidor de la voz de Claude (máximo 1 intento cada 2 minutos)."""
    if time.time() - _SBV2_LANZADO[0] <= 120:
        return
    _SBV2_LANZADO[0] = time.time()
    try:
        fe = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'rvc', 'entrenar', 'femme_expresiva')
        py = os.path.join(fe, 'venv_sbv2', 'Scripts', 'python.exe')
        if os.path.exists(py):
            env = dict(os.environ, USE_LIBUV='0', PYTHONUTF8='1')
            subprocess.Popen([py, '-B', os.path.join(fe, 'servidor_femme_sbv2.py')], cwd=fe, env=env,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except Exception:
        pass


def sbv2_personaje(es_femme, conf=None):
    """26-12: al cambiar de personaje. Claude = abre su servidor de voz; otro = lo cierra. No bloquea ni lanza."""
    c = (conf or {}).get('sbv2') or {}
    if not c.get('activo'):
        return

    def correr():
        if es_femme:
            if c.get('autoarranque', True):
                _sbv2_lanzar()
            return
        try:
            urllib.request.urlopen('http://127.0.0.1:%s/salir' % int(c.get('puerto', 5057)), timeout=5).read()
            _SBV2_LANZADO[0] = 0.0       # si vuelves a Claude enseguida, se abre sin esperar
        except Exception:
            pass                         # no estaba abierto
    threading.Thread(target=correr, daemon=True, name='femme_sbv2_cambio').start()


def sintetizar(texto, salida, conf=None):
    """Dice `texto` con VOICEVOX y lo guarda en `salida` (.wav). Lanza excepción si VOICEVOX no responde."""
    p = parametros(conf)
    if _sbv2(texto, p, salida):
        return salida
    VoiceVox.uso_t = time.time()
    q = consulta(texto, p)
    wav = _post('/synthesis', json.dumps(q).encode('utf-8'), timeout=60, speaker=int(p.get('speaker', 6)))
    with open(salida, 'wb') as f:
        f.write(wav)
    VoiceVox.uso_t = time.time()
    return salida


def clave_cache(conf=None):
    """Texto que identifica la voz para cache_voz (motor + parámetros): si cambias algo, las frases se rehacen."""
    p = parametros(conf)
    clave = 'voicevox|%s|%s|%s|%s|%s|%s|%s|%s|%s' % (p.get('speaker'), p.get('velocidad'), p.get('entonacion'),
                                                    p.get('tono'), p.get('volumen'), p.get('pausa'), p.get('inicio'),
                                                    p.get('final'), 'es2' if p.get('espanol', True) else 'ja')
    sb = p.get('sbv2')
    if isinstance(sb, dict) and sb.get('activo'):    # 12-12: voz expresiva SBV2: las frases viejas se rehacen
        clave += '|sbv2-%s-%s' % (sb.get('sdp', 0.2), sb.get('largo', 1.0))
    if p.get('rampa_inicio'):                 # 05-11 noche: solo voces con rampa (Claude y las demás no cambian)
        clave += '|rampa%s' % p.get('rampa_inicio')
    tr = p.get('transicion')
    if isinstance(tr, dict):                  # 06-11: solo voces con transición suave (Claude)
        clave += '|tr%s,%s,%s' % (tr.get('alarga', 1.6), tr.get('baja', 0.10), tr.get('rampa', 3))
    pc = _conf_pausas(p)
    if pc:                                    # 16-11: solo voces con pausas cortas (Claude y Claude)
        clave += '|pc%s,%s,%s,%s|tv9-%s-%s-%s-%s' % (pc.get('tos'), pc.get('tartamudeo'), pc.get('nombre'), pc.get('punto_medio'),
                                             TARTAMUDEO_VOCAL, p.get('tartamudeo_titubeo', TITUBEO_S),
                                             p.get('titubeo_vocal', TITUBEO_VOCAL_INI), p.get('titubeo_tono', TITUBEO_TONO))
    return clave


if __name__ == '__main__':
    import sys
    for linea in sys.argv[1:] or ['Jum, plebeyo. Ya está hecho, por supuesto. ¿Algo más? Mi padre se enterará de esto.']:
        sys.stdout.buffer.write((a_kana(linea) + '\n').encode('utf-8'))
