"""Dos (o tres) órdenes en una frase, sin Claude (28-10-2026).

"pausa la música y abre Discord", "abre el séptimo video y ponlo en pantalla completa", "sube el volumen y pon la
siguiente". claudia.py llama `separar(n, reconoce)` con la frase normalizada y una función que SOLO reconoce (no
ejecuta) si un trozo es una orden local; si TODOS los trozos lo son, devuelve [(trozo, tipo), ...]. Si no, None y
la frase sigue como siempre (intérprete / Claude).

Frenos (para no romper nombres con "y"):
- cada trozo empieza con un verbo de orden ("Wisin y Yandel", "Simon y Garfunkel", "pon Tren al sur y Llueve sobre
 la ciudad" no se separan: el 2.º trozo no empieza con verbo);
- cada trozo tiene al menos 2 palabras ("pon sube y baja" es una canción);
- nada de dictados ni mensajes (anota, recuérdame, dile, escribe, manda, WhatsApp...): ahí la "y" es parte del
 texto (Discord/WhatsApp con mensaje ya los atiende antes su propio módulo).
Prueba: pruebas\\prueba_reescribir.py (sección 6).
"""
import re

# "y", "y luego", "y después (de eso)", "y también", "luego", "después de eso"
SEPARADOR = re.compile(r'\s+(?:y (?:luego|despues|tambien|ademas|enseguida|al tiro)(?: de eso)?|'
                       r'(?:luego|despues) de eso|y)\s+')

# 28-10: Whisper escribe a veces la 1.ª persona ("abro el segundo video y ponle pantalla completa" se fue a Claude)
VERBO = re.compile(r'^(?:ahora |tambien |porfa |por favor )?(?:pon|ponme|ponle|ponlo|ponla|ponte|pone|coloca\w*|abre\w*|abro|'
                   r'cierro|subo|pauso|quito|'
                   r'cierra\w*|sube\w*|baja\w*|pausa\w*|reanuda\w*|canta\w*|busca\w*|muestra\w*|adelanta\w*|'
                   r'retrocede\w*|salta\w*|dale|silencia\w*|saca\w*|toma\w*|cambia\w*|reproduce\w*|minimiza\w*|'
                   r'maximiza\w*|pasa\w*|mueve\w*|lleva\w*|deja\w*|quita\w*|sigue|continua|baila\w*|hazte|'
                   r'entra|ve|anda|vuelve|regresa|recarga\w*|apaga\w*|prende\w*|enciende\w*|para|detene?|'
                   r'siguiente|anterior|repite|agranda\w*|achica\w*|dime|que hora)\b')

# la "y" es parte de un texto dictado: nunca separar
DICTADO = re.compile(r'\b(?:anota\w*|apunta\w*|recuerda\w*|avisa\w*|escribe\w*|dile|diles|dictado|mensaje|whatsapp|'
                     r'mensaje|envia\w*|manda\w*)\b')

MAX_PARTES = 3

# segundos de espera antes del trozo siguiente, según lo que hizo el anterior
ESPERAS = {'abre': 3.0, 'video': 2.0, 'musica': 2.5, 'canto': 2.0, 'ventana': 2.0, 'tareas': 2.5}
ESPERA_NORMAL = 1.5


def partes(n):
    """Trozos de la frase normalizada (sin decidir si son órdenes)."""
    return [p.strip() for p in SEPARADOR.split(n or '') if p.strip()]


def separar(n, reconoce):
    """n = frase normalizada. reconoce(trozo) -> tipo (str) o None, sin ejecutar nada.
 Devuelve [(trozo, tipo), ...] (2 o más) o None."""
    n = re.sub(r'\s+', ' ', n or '').strip()
    if not n or DICTADO.search(n):
        return None
    ps = partes(n)
    if len(ps) < 2 or len(ps) > MAX_PARTES:
        return None
    res = []
    for p in ps:
        if len(p.split()) < 2 or not VERBO.match(p):
            return None
        p = re.sub(r'^(?:ahora|tambien|porfa|por favor) ', '', p)
        try:
            tipo = reconoce(p)
        except Exception:
            tipo = None
        if not tipo:
            return None
        res.append((p, tipo))
    return res


def espera(tipo):
    return ESPERAS.get(tipo, ESPERA_NORMAL)
