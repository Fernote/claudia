"""Mándamelo al celu (15-11, "_antes_mandar_celu_20261115").

"Claude, mándamelo al celu" / "mándamelos al celular" / "mándame eso al celular" / "pásamelo al celu": Claude manda a la
APP DEL CELULAR (no a Discord) lo último relevante que dijo: los enlaces (URL) de su última respuesta y, si no trae
enlaces, el texto de esa respuesta. 0 tokens: todo local.

Módulo PURO (no manda nada): claudia.py `_comando_mandar_celu` usa
- `entender(frase)` -> True | False (solo frases con verbo de mandar + "al celu/celular/teléfono").
- `elegir(ultima_resp, historial, ahora)` -> {'enlaces': [{'texto','url'}], 'texto': str, 'fuente': str} | None.
 ultima_resp = Claude.ultima_resp ({'texto','pedido','t'}); historial = historial_chat.leer() (más viejos primero).
- `extraer_enlaces(texto)` -> [{'texto','url'}] (enlaces markdown "[Tecnomas](https://...)" y URL sueltas).
- `texto_plano(contenido)` -> el mismo contenido en texto (para la app vieja y para Discord).
"""
import re
import time
import unicodedata
from urllib.parse import urlparse

ENLACES_MAX = 10
TEXTO_MAX = 3500
VENTANA_S = 6 * 3600          # solo respuestas de las últimas 6 horas
BLOQUES_ENLACES = 3           # busca enlaces en las últimas 3 respuestas (la más nueva primero)

FRASE_OK = 'Listo, te lo mandé al celu.'
FRASE_OK_VARIOS = 'Listo, te mandé los %d enlaces al celu.'
FRASE_NADA = 'No tengo nada reciente que mandarte al celu.'
FRASE_SIN_CELULAR = 'Tu celular no está conectado a mi app. ¿Te lo mando por Discord?'
FRASE_APAGADO = 'Lo de mandarte cosas al celu está apagado en los ajustes.'
FRASE_DISCORD_OK = 'Listo, te lo mandé por Discord.'
FRASE_DISCORD_FALLO = 'No pude mandarlo por Discord: %s.'
FRASE_NO = 'Ok, no lo mando.'


def _plano(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r"[^\w ]", ' ', t)).strip()


# ------------------------------------------------------------------ entender la frase
_OBJ = (r'(?:eso|esto|esos|esas|estos|estas|eso mismo|todo eso|lo ultimo|lo que me dijiste|lo que dijiste|'
        r'lo que me diste|(?:el|los|ese|esos|la|las|esa|esas|tu|tus|estos|estas) '
        r'(?:enlaces?|links?|linkes|url|urls|paginas?|lista|respuesta|datos|direcciones?|tiendas?|ofertas?|'
        r'precios?|opciones?|sitios?|web|webs))')
_VERBO = (r'(?:'
          r'(?:manda|envia|pasa|mande|envie|pase)(?:me|nos)(?:lo|los|la|las)\b'               # mandamelo, pasamelos
          r'|(?:mandar|enviar|pasar)(?:me|nos)(?:lo|los|la|las)?\b'                            # puedes mandarmelo
          r'|(?:manda|envia|pasa|mande|envie|pase)(?:me|nos)? ' + _OBJ +                       # mandame eso, manda eso
          r'|(?:mandalo|mandalos|mandala|mandalas|envialo|envialos|pasalo|pasalos)\b'
          r'|me (?:lo |los |la |las )?(?:mandas|envias|pasas|mandai|pasai|mandarias|pasarias|'
          r'(?:puedes|podrias|podis) (?:mandar|enviar|pasar))(?: ' + _OBJ + r')?'
          r')')
_DESTINO = (r'\b(?:al|a mi|en el|en mi|para el|para mi|pal|pa mi|a el) '
            r'(?:celu|celular|cel|telefono|fono|movil|smartphone)\b(?! de\b)')
_FUERA = re.compile(r'\b(?:whatsapp|wasap|wsp|guasap|discord|mensaje|mail|email|mensajes|chat|avisos?|alertas?|'
                    r'notificaciones?|prueba|cancion|musica|audio|sonido|video|llamada|foto|captura|archivo|apk)\b'
                    r'|\b(?:mandale|enviale|pasale|mandaselo|mandaselos|pasaselo|pasaselos|enviaselo)\b'
                    r'|\bno (?:me )?(?:lo |los |la |las )?(?:mandes|envies|pases|mandas)\b')
_PATRON = re.compile(_VERBO + r'(?: \w+){0,3}? ?' + _DESTINO)


def entender(frase):
    """True si la frase pide mandar lo último al celular ("mándamelo al celu", "pásame los links al celular")."""
    n = _plano(frase)
    if not n or len(n.split()) > 16:
        return False
    if _FUERA.search(n):
        return False
    return bool(_PATRON.search(n))


# ------------------------------------------------------------------ enlaces
_MD = re.compile(r'\[([^\]\n]{1,200})\]\((https?://[^\s)]+)\)')
_URL = re.compile(r'https?://[^\s<>"\'\]\[|`]+', re.I)
_SECRETO = re.compile(r'(?i)[?&](token|key|clave|password|access_token|sig|signature)=')


def url_ok(url):
    url = str(url or '').strip()
    if not url or len(url) > 2000 or _SECRETO.search(url) or re.search(r'\s', url):
        return False
    try:
        p = urlparse(url)
    except ValueError:
        return False
    return p.scheme in ('http', 'https') and bool(p.netloc)


def _limpiar_url(u):
    u = u.rstrip('.,;:!?»”"\'*_')
    while u.endswith(')') and u.count(')') > u.count('('):
        u = u[:-1].rstrip('.,;:!?')
    return u


def dominio(url):
    try:
        d = urlparse(url).netloc.lower()
    except ValueError:
        return url
    return d[4:] if d.startswith('www.') else d


def _titulo_de_linea(linea, url):
    t = linea.replace(url, ' ')
    t = re.sub(r'https?://\S+', ' ', t)
    t = re.sub(r'[*_`#>|]+', ' ', t)
    t = re.sub(r'^\s*(?:[-•·]|\d+[.)])\s*', '', t)
    t = re.sub(r'\(\s*\)|\[\s*\]', ' ', t)
    t = re.sub(r'\s+', ' ', t).strip(' :-–—,;()')
    if 2 <= len(t) <= 80:
        return t
    return dominio(url)


def extraer_enlaces(texto):
    """[{'texto', 'url'}] de un texto: primero los enlaces markdown, después las URL sueltas (sin repetir)."""
    salida, vistos = [], set()
    texto = str(texto or '')

    def sumar(titulo, url):
        url = _limpiar_url(url)
        if url in vistos or not url_ok(url):
            return
        vistos.add(url)
        salida.append({'texto': (titulo or dominio(url)).strip()[:120], 'url': url})

    for m in _MD.finditer(texto):
        sumar(re.sub(r'[*_`]+', '', m.group(1)).strip(), m.group(2))
    resto = _MD.sub(' ', texto)
    for linea in resto.splitlines():
        for m in _URL.finditer(linea):
            u = _limpiar_url(m.group(0))
            sumar(_titulo_de_linea(linea, m.group(0)), u)
    return salida[:ENLACES_MAX]


def _enlaces_de(lista):
    """Normaliza enlaces de historial_chat ({'texto','url'}, tuplas o str) a [{'texto','url'}] válidos."""
    salida = []
    for e in list(lista or []):
        if isinstance(e, dict):
            url, txt = e.get('url'), e.get('texto') or e.get('titulo')
        elif isinstance(e, (tuple, list)) and len(e) >= 2:
            txt, url = e[0], e[1]
        else:
            url, txt = e, None
        url = str(url or '').strip()
        if url_ok(url):
            t = str(txt or '').strip()
            salida.append({'texto': (t if t and t != url else dominio(url))[:120], 'url': url})
    return salida


def _juntar(*listas):
    salida, vistos = [], set()
    for lista in listas:
        for e in lista:
            if e['url'] not in vistos:
                vistos.add(e['url'])
                salida.append(e)
    return salida[:ENLACES_MAX]


_MARCAS = re.compile(r'\[\s*(?:RECORDAR|ACCI[OÓ]N|PIENS[AO]|PENSAMIENTO|CONFIRMAR|PERMISO)\b[^\]]*\]?', re.I)


def limpiar_texto(t):
    t = _MARCAS.sub(' ', str(t or '')).replace('\r', '')
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'\n{3,}', '\n\n', t).strip()
    return t[:TEXTO_MAX]


# ------------------------------------------------------------------ elegir qué mandar
def _bloques(historial, ahora, pedido_actual=True):
    """Agrupa el historial en respuestas: lo que dijo Claude (y los avisos) entre dos frases tuyas.
 -> lista (más viejas primero) de {'t_tu', 't_sig', 't', 'textos', 'enlaces', 'saltar'}."""
    regs = [d for d in list(historial or []) if isinstance(d, dict)]
    # quita el pedido actual ("mándamelo al celu", recién guardado en el historial) y lo que venga después
    if pedido_actual:
        for i in range(len(regs) - 1, -1, -1):
            d = regs[i]
            if d.get('rol') == 'tu':
                if entender(d.get('texto')) and ahora - float(d.get('t') or 0) < 120:
                    regs = regs[:i]
                break
    bloques, actual = [], None
    t_tu, saltar = 0.0, False
    for d in regs:
        t = float(d.get('t') or 0)
        if d.get('rol') == 'tu':
            if actual is not None:
                actual['t_sig'] = t
            actual = None
            t_tu, saltar = t, entender(d.get('texto'))   # tras un "mándamelo" viejo: su "Listo..." no cuenta
            continue
        if d.get('rol') not in ('claude', 'aviso'):
            continue
        if actual is None:
            actual = {'t_tu': t_tu, 't_sig': float('inf'), 't': t, 'textos': [], 'enlaces': [], 'saltar': saltar}
            bloques.append(actual)
        txt = str(d.get('texto') or '').strip()
        if txt:
            actual['textos'].append(txt)
        actual['enlaces'] = _juntar(actual['enlaces'], _enlaces_de(d.get('enlaces')), extraer_enlaces(txt))
        actual['t_fin'] = t
    return bloques


def elegir(ultima_resp, historial, ahora=None):
    """Lo último relevante para mandar al celular, o None si no hay nada reciente.
 Busca enlaces en las últimas BLOQUES_ENLACES respuestas (la más nueva primero); si ninguna trae, manda el texto de
 la última respuesta. La respuesta de Claude (ultima_resp, con el texto COMPLETO y sus URL) reemplaza a sus frases
 del historial (allí van ya partidas y sin enlaces)."""
    ahora = time.time() if ahora is None else float(ahora)
    bloques = _bloques(historial, ahora)
    if isinstance(ultima_resp, dict) and str(ultima_resp.get('texto') or '').strip():
        tc = float(ultima_resp.get('t') or 0)
        texto_c = limpiar_texto(ultima_resp.get('texto'))
        enl_c = extraer_enlaces(ultima_resp.get('texto'))
        suyo = None
        for b in bloques:
            if b['t_tu'] <= tc < b['t_sig']:
                suyo = b
        if suyo is not None:
            suyo.update(textos=[texto_c], enlaces=_juntar(enl_c, suyo['enlaces']), claude=True, saltar=False)
            suyo['t'] = min(suyo['t'], tc)
        else:
            bloques.append({'t_tu': tc, 't_sig': float('inf'), 't': tc, 't_fin': tc, 'textos': [texto_c],
                            'enlaces': enl_c, 'saltar': False, 'claude': True})
            bloques.sort(key=lambda b: b['t'])
    vivos = [b for b in bloques if not b['saltar'] and ahora - float(b.get('t_fin', b['t'])) < VENTANA_S
             and (b['textos'] or b['enlaces'])]
    if not vivos:
        return None
    vivos.reverse()                                   # la más nueva primero
    for b in vivos[:BLOQUES_ENLACES]:
        if b['enlaces']:
            return {'enlaces': b['enlaces'], 'texto': _texto_enlaces(b['enlaces']),
                    'fuente': 'claude' if b.get('claude') else 'historial'}
    b = vivos[0]
    texto = limpiar_texto('\n'.join(b['textos']))
    if not texto:
        return None
    return {'enlaces': [], 'texto': texto, 'fuente': 'claude' if b.get('claude') else 'historial'}


def _texto_enlaces(enlaces):
    return 'El enlace que te di:' if len(enlaces) == 1 else 'Los %d enlaces que te di:' % len(enlaces)


def texto_plano(contenido):
    """Todo en texto (app vieja sin el evento "enlaces" y Discord): título y URL por línea."""
    if not contenido:
        return ''
    enl = contenido.get('enlaces') or []
    if not enl:
        return str(contenido.get('texto') or '')
    lineas = [str(contenido.get('texto') or 'Enlaces de Claude:')]
    for e in enl:
        t = e.get('texto') or ''
        lineas.append('%s: %s' % (t, e['url']) if t and t != e['url'] else e['url'])
    return '\n'.join(lineas)


def frase_ok(contenido):
    n = len((contenido or {}).get('enlaces') or [])
    return FRASE_OK_VARIOS % n if n > 1 else FRASE_OK
