"""De noche / muda: solo despierta con TU voz (02-12, respaldos _antes_noche_voz_20261202).

Caso real (02-12 02:42, modo acostado = muda de 01:00 a 09:00): un video sonaba cerca del micrófono, Whisper oyó
"Claudia." al final de otra voz (2.ª revisión), "Mi voz" midió parecido 0,04 (ignoraría) pero como `solo_mi_voz` es
"anotar" igual respondió; luego el video dijo "Canta. Canta." y Claude cantó a las 02:45.

Regla (lógica pura, sin audio; la usa claudia.py):
 - rige(cfg, estado): mientras Claude está muda (acostado 01-09, "mutéate", menú) y `noche_solo_mi_voz` (true).
 - Un despertar o una frase dicha por voz solo se atiende si el parecido con tu voz llega al umbral de la noche
 (`noche_solo_mi_voz_umbral`, 0,22, nunca más duro que `solo_mi_voz_umbral`). "Claude" oído a mitad o al final de
 otra voz (vía 'segunda': tele, video...) exige el umbral normal (`solo_mi_voz_umbral`, 0,45) = voz muy clara.
 - Frase muy corta para medir: se atiende (salvo vía 'segunda'), pero queda "sin verificar": cantar, música,
 videos, memes y cosas ruidosas NO se hacen (doble seguro: es_ruidoso / bloquear_ruido).
 - Sin huella de tu voz no se puede revisar: se atiende, pero tampoco hace cosas ruidosas (02-12 noche 2).
 - Interrupción (02-12 noche 2): "Claude" dicho MIENTRAS ella habla, canta o piensa se juzga igual (juzgar, con el
 audio de esa frase, que trae la canción encima). Voz ajena = no se calla ni pausa la canción y la orden se ignora.
 "Para"/"detente" siempre. Muy corta para medir = SÍ se calla/pausa (eso deja todo más callado: es lo seguro) y lo
 que pida después queda "sin verificar" (nada ruidoso).
Ctrl+Alt+J, la app del celular y lo escrito no pasan por aquí (no son voz del micrófono).
"""
import re
import unicodedata

UMBRAL_NOCHE = 0.22       # 02-12: tu voz real dio 0,19-0,82 (mediana ~0,49); la tele/video de esa noche 0,04-0,18
MIN_S = 0.5               # de noche se mide desde 0,5 s de voz (de día 0,8: `solo_mi_voz_min_s`)


def _f(v, defecto):
    try:
        return float(v)
    except Exception:
        return defecto


def _si(v):
    if isinstance(v, str):
        return v.strip().lower() not in ('', 'false', 'no', '0', 'off')
    return bool(v)


def rige(cfg, estado):
    """True si hay que exigir tu voz: Claude muda (acostado, a mano o menú) y `noche_solo_mi_voz` encendido."""
    cfg = cfg or {}
    return _si(cfg.get('noche_solo_mi_voz', True)) and bool((estado or {}).get('muda'))


def umbral(cfg, via=''):
    """Parecido mínimo. Vía 'segunda' ("Claude" encima de otra voz) = el normal de "Solo mi voz" (voz muy clara)."""
    cfg = cfg or {}
    base = _f(cfg.get('solo_mi_voz_umbral', 0.45), 0.45)
    if via == 'segunda':
        return base
    return min(_f(cfg.get('noche_solo_mi_voz_umbral', UMBRAL_NOCHE), UMBRAL_NOCHE), base)


def min_s(cfg):
    return _f((cfg or {}).get('noche_solo_mi_voz_min_s', MIN_S), MIN_S)


def juzgar(parecido, via, cfg, hay_huella=True):
    """-> (atender, estado, motivo). estado: 'tuya' | 'otra' | 'sin_medir' | 'sin_huella'."""
    if not hay_huella:
        return True, 'sin_huella', 'sin huella de tu voz'
    if parecido is None:
        if via == 'segunda':
            return False, 'sin_medir', '"Claude" encima de otra voz y muy corto para reconocerte'
        return True, 'sin_medir', 'muy corta para medir'
    u = umbral(cfg, via)
    p = ('%.2f' % parecido).replace('.', ',')
    if parecido >= u:
        return True, 'tuya', 'tu voz, parecido %s' % p
    extra = ', "Claude" encima de otra voz' if via == 'segunda' else ''
    return False, 'otra', 'no es tu voz, parecido %s < %s%s' % (p, ('%.2f' % u).replace('.', ','), extra)


def norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


RUIDOSO = re.compile(
    r'\b(?:cant\w*|cancion\w*|musica\w*|karaoke|duo|meme\w*|baila\w*|video\w*|youtube|reproduc\w*|radio|'
    r'playlist|spotify|tema|temazo|rola|claude da yo|lalapipi|grit\w*|chiste\w*|sube(?:le)? (?:el )?volumen|'
    r'subele|volumen al maximo|mas fuerte|tocala|tocame|ponme algo|pon algo|fiesta|celebr\w*)\b')
QUIETO = re.compile(
    r'^(?:(?:claude|claudia|oye|ya|ey|hey) )*(?:pausa\w*|para(?:la|le)?|pare|deten\w*|apaga\w*|baja\w*|silencio|'
    r'calla\w*|stop|cancela\w*|quita\w*|mute\w*)\b|\bdeja de (?:cantar|bailar|sonar|tocar)\b|'
    r'\bno (?:cantes|pongas|bailes)\b')


def es_ruidoso(texto):
    """¿Pide algo que suena (cantar, música, video, meme, baile, volumen arriba)? "para la música" no cuenta."""
    n = norm(texto)
    return bool(n) and bool(RUIDOSO.search(n)) and not QUIETO.search(n)


SIN_VERIFICAR = ('sin_medir', 'sin_huella')   # 02-12 noche 2: también sin huella (no se puede saber si eres tú)


def bloquear_ruido(estado_turno, texto=None):
    """True si este turno (frase por voz de noche sin verificar: muy corta o sin huella de tu voz) no puede hacer
 cosas ruidosas. texto None = la orden ya se sabe ruidosa (p. ej. al ir a cantar)."""
    if estado_turno not in SIN_VERIFICAR:
        return False
    return True if texto is None else es_ruidoso(texto)
