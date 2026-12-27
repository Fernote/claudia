r"""Comandos de voz (13-11): "Claude, muéstrame los comandos" / "¿qué te puedo decir?" / "¿qué sabes hacer?" abre la
chuleta informes\comandos_de_voz.html (la genera herramientas\chuleta_comandos.py) en la pantalla 2, NUNCA
transmitiendo ni desde el celular (allá está GET /comandos). 0 tokens. Lo atiende funciones_dia._comandos_voz.
Conservador: la frase entera tiene que ser el pedido ("¿quién eres y qué puedes hacer?" sigue siendo charla;
"muestra los comandos de git" no es esto)."""
import os
import re
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
PAGINA = os.path.join(BASE, 'informes', 'comandos_de_voz.html')

FRASE_ABRO = 'Te dejo la lista de comandos en la otra pantalla.'
FRASE_UNA_PANTALLA = 'Te dejo la lista de comandos en pantalla.'
FRASE_TRANSMITIENDO = ('Estás transmitiendo, así que no la abro. Está en la carpeta informes, '
                       'como comandos de voz.')
FRASE_CELULAR = 'Desde el celular no la abro en el PC. Está en la carpeta informes, como comandos de voz.'
FRASE_FALTA = 'No encontré la lista de comandos. Hay que generarla de nuevo.'
FRASE_APAGADA = 'La lista de comandos por voz está apagada en la configuración.'


def _norm(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_LISTA = r'(?:(?:la|una|tu)\s+)?(?:lista|chuleta|guia|listado)\s+de\s+(?:los\s+|tus\s+)?(?:comandos?|ordenes|frases)'
_COSAS = r'(?:(?:los|tus|todos\s+los|todos\s+tus)\s+)?(?:comandos?(?:\s+de\s+voz)?|ordenes(?:\s+de\s+voz)?)'
_VERBO = (r'(?:muestrame|muestra|mostrame|ensename|ensena|abre|abreme|pon|ponme|dame|quiero\s+ver|'
          r'(?:me\s+)?(?:puedes|podrias)\s+(?:mostrar|ensenar|abrir)(?:me)?|'
          r'(?:mostrar|ensenar|abrir)(?:me)?)')
_PIDE = re.compile(
    r'^(?:' + _VERBO + r'\s+(?:' + _LISTA + r'|' + _COSAS + r')(?:\s+que\s+(?:tienes|hay|entiendes|sabes))?'
    r'|' + _LISTA +
    r'|(?:que|cuales)\s+(?:son\s+)?(?:los\s+|tus\s+)?(?:comandos?|ordenes)(?:\s+de\s+voz)?\s*'
    r'(?:tienes|hay|entiendes|conoces|existen|te\s+puedo\s+decir|puedo\s+usar|puedo\s+decirte)?'
    r'|que\s+(?:cosas\s+)?(?:te|le)\s+puedo\s+(?:decir|pedir)'
    r'|que\s+(?:cosas\s+)?puedo\s+(?:decirte|pedirte)'
    r'|que\s+(?:cosas\s+)?sabes\s+hacer'
    r'|que\s+(?:cosas\s+)?puedes\s+hacer(?:\s+por\s+mi)?'
    r')$')
# cosas que NO son esto aunque se parezcan
_NO = re.compile(r'\b(?:git|linux|consola|cmd|powershell|terminal|python|excel|discord|teclado|atajos?|quien\s+eres|'
                 r'de\s+comer|cocinar|hoy|ahora|manana|en\s+japones|con\s+eso|con\s+esto)\b')


def entender(texto):
    """True si la frase pide la lista de comandos de voz (solo mira, no hace nada)."""
    n = _norm(texto)
    n = re.sub(r'^(?:oye\s+|hey\s+)?(?:claude|claude|claude|claude|claude|claudia)\s+', '', n)
    n = re.sub(r'^(?:oye|a\s+ver|y|ya|porfa|por\s+favor)\s+', '', n)
    n = re.sub(r'\s+(?:claude|porfa|por\s+favor|po|tu|ahi)$', '', n).strip()
    n = re.sub(r'\s+(?:claude|porfa|por\s+favor|po)$', '', n).strip()
    if not n or len(n.split()) > 12 or _NO.search(n):
        return False
    return bool(_PIDE.match(n))


def existe(ruta=None):
    return os.path.exists(ruta or PAGINA)
