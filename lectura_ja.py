"""Ayudas de lectura para el japonés del globo (12-11, "_antes_lectura_japones_20261112").

Todo LOCAL y sin tokens, con pykakasi (GPL-3.0, uso personal; ver LICENCIAS_MODELOS.txt):
 kana(texto) -> el mismo japonés sin kanji (kanji -> hiragana; la katakana y lo demás quedan igual)
 romaji(texto) -> el japonés en letras latinas (Hepburn), con partículas は/へ/を leídas "wa"/"e"/"o"
Ambas guardan en caché lo ya convertido. Si pykakasi no está o falla, devuelven '' (quien llama muestra el
japonés normal: nunca se rompe el globo).

Lo usa claudia.py (lectura_globo) al armar tmp\\estado_vivo.json: config "globo_solo_kana", "globo_romaji",
"globo_ocultar_espanol" + "globo_espanol_retraso_s" (esta última la aplica globo.html).
"""
import re
import threading
from functools import lru_cache

_RE_JA = re.compile(r'[぀-ヿ㐀-鿿ｦ-ﾟ]')
_RE_KANJI = re.compile(r'[㐀-鿿々]')            # incluye 々
_KK = {'v': None, 'error': None}
_CANDADO = threading.Lock()
_PUNT = {'、': ',', '。': '.', '！': '!', '？': '?', '「': '“', '」': '”', '『': '“', '』': '”', '（': '(', '）': ')',
         '…': '...', '～': '~', '〜': '~', '・': ' ', '：': ':', '　': ' ', 'ー': '-'}
# partículas sueltas: pykakasi lee la letra, no la partícula
_PARTICULA = {'ha': 'wa', 'he': 'e', 'wo': 'o'}
# saludos fijos que pykakasi deja con "ha"
_FIJAS = [(re.compile(r'\b(konnichi|konban)ha\b'), r'\1wa')]


def _kakasi():
    """El conversor (se carga una vez, ~0,3 s). None si no se pudo."""
    if _KK['v'] is not None or _KK['error'] is not None:
        return _KK['v']
    with _CANDADO:
        if _KK['v'] is None and _KK['error'] is None:
            try:
                import pykakasi
                _KK['v'] = pykakasi.kakasi()
            except Exception as e:                     # sin pykakasi: el globo sigue en japonés normal
                _KK['error'] = str(e) or e.__class__.__name__
    return _KK['v']


def disponible():
    return _kakasi() is not None


def tiene_japones(texto):
    return bool(texto) and bool(_RE_JA.search(str(texto)))


@lru_cache(maxsize=512)
def _partes(texto):
    k = _kakasi()
    if k is None:
        return None
    return tuple((p.get('orig', ''), p.get('hira', ''), p.get('hepburn', '')) for p in k.convert(texto))


def kana(texto):
    """Japonés sin kanji ('' si no hay japonés o el conversor falla)."""
    texto = str(texto or '').strip()
    if not tiene_japones(texto):
        return ''
    try:
        partes = _partes(texto)
        if not partes:
            return ''
        out = ''.join(h if (_RE_KANJI.search(o) and h) else o for o, h, _ in partes)
        return out if out.strip() else ''
    except Exception:
        return ''


def _une(palabras):
    """Une las palabras con espacios, sin espacio antes de la puntuación ni después de lo que abre."""
    out = ''
    for w in palabras:
        if not w:
            continue
        if not out or out.endswith(('(', '“', ' ')) or w[0] in ',.!?:;)”~-':
            out += w
        else:
            out += ' ' + w
    return out


@lru_cache(maxsize=512)
def _romaji(texto):
    partes = _partes(texto)
    if not partes:
        return ''
    palabras = []
    for o, _, r in partes:
        o = o.strip()
        if not o:
            continue
        if o in _PUNT:
            palabras.append(_PUNT[o])
            continue
        if not _RE_JA.search(o):
            palabras.append(o)                           # latín, números: igual
            continue
        r = (r or '').strip()
        if o in ('は', 'へ', 'を'):
            r = _PARTICULA.get(r, r)
        r = ''.join(_PUNT.get(c, c) for c in r)
        if r:
            palabras.append(r)
    out = _une(palabras)
    for rx, rep in _FIJAS:
        out = rx.sub(rep, out)
    out = re.sub(r'\s+', ' ', out).strip()
    return out[:1].upper() + out[1:] if out else ''


def romaji(texto):
    """Japonés en letras latinas (Hepburn); '' si no hay japonés o el conversor falla."""
    texto = str(texto or '').strip()
    if not tiene_japones(texto):
        return ''
    try:
        return _romaji(texto)
    except Exception:
        return ''


def precalentar():
    """Carga pykakasi en un hilo (la 1.ª frase no espera los ~0,3 s)."""
    threading.Thread(target=_kakasi, daemon=True, name='lectura_ja').start()
