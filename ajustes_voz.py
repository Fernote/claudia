"""Ajustes de Claude por voz (24-10-2026): lo mismo que el menú del ícono/burbuja, pero hablando.

entender(n, personalidades, modelos) recibe el texto YA normalizado (minúsculas, sin tildes ni signos, como
claudia.normalizar) y devuelve (tipo, valor) o None si no es un ajuste. No hace nada: solo entiende.
Tipos:
 ('voz', 'claudereal'|'catalina'|'joven'|'otra') "ponte la voz de Catalina", "cambia de voz"
 ('modo', 'conversar'|'consulta'|'total') "solo conversemos", "modo consulta", "toma el control"
 ('personalidad', <clave>) "ponte tsundere", "habla normal", "sé más seria", "modo yandere", "modo brujita",
 "modo sensei", "sé mi profesora", "modo mentora" (30-10, sensei.py)
 "modo kuudere", "ponte genki", "sé mi mayordoma" (05-11)
 ('personaje', 'claude'|'claude') (26-10) "modo Claude", "ponte Claude", "sé Claude",
 "personaje Claude" / "modo Claude", "personaje Claude", "sé Claude",
 "ya no seas Claude". ("vuelve a ser Claude" sigue saliendo como
 ('modelo_avatar', 'claude'): con Claude puesta Claudia lo toma como
 personaje.) "Claude" sola NO: es solo su nombre (despierta).
 05-11: + 'claude' ("modo Claude", "cambia a Claude",
 "quiero hablar con Claude"; ver _otro_personaje).
 ('normal', None) "modo normal", "ponte normal": chibi -> tamaño normal, si no
 personalidad normal (Claudia decide según cómo esté)
 ('modelo_avatar', <nombre del .vrm>|'otro') "ponte el modelo joven", "vuelve a ser Claude", "cambia de modelo"
 ('tamano', 'chibi'|'normal') "hazte chiquitita", "hazte grande"
 ('disfraz', 'bruja'|'disfraz'|'navidad'|'playa'|'invierno'|'pijama'|'uniforme'|'panadera'|'astronoma'|'') "ponte el disfraz de bruja", "disfraz Disfraz", "quítate el disfraz" (solo la chibi;
 'playa' = "ponte el traje de baño", solo Claude/Claude, 05-11)
 ('cerebro', 'auto'|'haiku'|'sonnet'|'opus') "usa el modelo inteligente", "modo rápido" (Opus: Claudia lo niega)
 ('memoria', 'on'|'off') "desactiva tu memoria"
 ('avatar', 'no'|'reiniciar') "apaga el avatar", "reinicia a Claude 3D"
 ('gesto', 'saludar'|'sentarse'|'levantarse'|'pasear') "saluda", "siéntate", "levántate", "sal a pasear"
 ('quieta', 'si'|'no') "quédate quieta", "no te muevas" / "ya puedes moverte" (28-10)
 ('microfono', <nombre o ''>), ('parlantes', <nombre o ''>) "usa el micrófono NVIDIA", "suena por los audífonos"
 ('salida_pc', <nombre o ''>) "cambia la salida de audio (a los audífonos)": la de todo el PC (28-10)
 ('estado', None) "¿cómo estás configurada?", "¿en qué modo estás?"
 ('listar', 'personalidad'|'personaje'|'voz'|'modo'|'modelo'|'todo') "¿qué personalidades tienes?", "¿qué personajes tienes?"
 ('permisos', None) cualquier intento de cambiar los permisos: SIEMPRE se niega
 ('espera', 'si'|'off'|'auto') "descansa un rato", "ponte en espera", "modo espera" (25-10);
 "desactiva el modo espera"; "activa el modo espera automático"
 ('idioma', 'ja'|'es') "habla en japonés", "Claude, habla en japonés", "en japonés",
 "vuelve al español" (26-10 Claude; 27-10: idioma del personaje
 actual, también Claude; frase entera, no "música en japonés")
"""
import json
import os
import re


def _personajes_borrador():
    """05-11 ("_antes_claude_borrador"): config.json "personajes_borrador" (p. ej. ["claude"]). Esos personajes
 no se ponen por voz aunque no se pase la lista `personajes` (claudia.py ya los saca de PERSONAJES)."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json'), encoding='utf-8') as f:
            borr = {str(x).strip().lower() for x in (json.load(f).get('personajes_borrador') or [])}
    except Exception:
        return set()
    # 24-11 (_antes_claude_pj): las pruebas sacan personajes del borrador solo en memoria (= claudia.py)
    return borr - {x.strip().lower() for x in os.environ.get('CLAUDIA_PRUEBA_SIN_BORRADOR', '').split(',') if x.strip()}


PERSONAJES_BORRADOR = _personajes_borrador()

# palabras con que se nombra cada personalidad (las que no estén aquí se reconocen por su propio nombre)
ALIAS_PERSONALIDAD = {
    'tsundere': r'tsundere|tsundare|sundere|sundare|zundere|tsunder|tsun dere|pesada|pesadita|enojona|orgullosa|'
                r'manosa|odiosa|gruñona|grunona',
    'yandere': r'yandere|yandera|yanderu|llandere|llandera|jandere|yan dere|llan dere|celosa|celosita|posesiva|'
               r'obsesiva|pegajosa',
    'brujita': r'brujita|bruja tierna|brujita tierna|brujilla',
    # 05-11 ("_antes_personalidades_nuevas"): sin palabras comunes que choquen con música ("algo alegre", "algo cool")
    'kuudere': r'kuudere|kudere|cuudere|cudere|kuder|ku dere|cu dere|kuu dere|inexpresiva|indiferente',
    'genki': r'genki|guenki|genqui|jenki|yenki|hiperactiva|energetica|energica|entusiasta',
    'mayordoma': r'mayordoma|mayordomo|sirvienta elegante|mucama elegante',
    'normal': r'normal|seria|amable|tranquila|neutral|como siempre|como antes|sin personalidad|de siempre',
}
# personalidades con su propio reconocedor (30-10): la palabra suelta NO basta ("mi sensei dijo...", "el profesor")
_SOLO_PROPIAS = ('sensei',)
NOMBRE_VOZ = (('catalina', r'catalina|chilena|cata'),
              ('joven', r'joven|salome|de chica|de nina|colombiana|juvenil'),
              ('claudereal', r'claude real|claude|real|original|de siempre|normal|anime|propia|tuya|verdadera'))

_PREFIJO = re.compile(r'^(?:(?:oye|ya|y|ahora|claude|claudio|claudia|claude|claude|claude|'
                      r'tsumugui|sumugi|claude|alvedo|claude|shaltear|chaltear|shalltier|shaltier|'
                      r'porfa|por favor|ya po|bueno|a ver|ehh?|mm+)\s+)+')
_PERMISOS = re.compile(r'\bpermisos? ?total\b|\bbypass\b|\b(?:modo|nivel) de permisos?\b|'
                       r'\bpermisos? (?:automaticos?|totales|sin preguntar|completos?)\b|'
                       r'\b(?:salta(?:te|r)?|quita(?:r|me|le)?|cambia(?:r|me|le)?|sacale|saca|desactiva(?:r)?|'
                       r'subeme|sube|dame|danme|amplia) (?:todos )?(?:los |tus |mis |el |la )?permisos?\b|'
                       r'\bsin (?:pedir )?permisos?\b|\b(?:no )?(?:me )?pidas permisos?\b|\bguardia\b.*\b(?:apaga|desactiva|quita)|'
                       r'\b(?:apaga|desactiva|quita|saca)\b.*\bguardia\b')
_ESTADO = re.compile(r'\bcomo (?:estas|andas|estai) (?:configurad[ao]|puesta|seteada)\b|\bcual es tu configuracion\b|'
                     r'\b(?:que|cual es tu|dime tu|tu) configuracion\b|\bcomo tienes (?:configurad|puesta|tus ajustes)|'
                     r'\ben que modo (?:estas|andas|estai|vas)\b|\bque modo (?:tienes|estas usando|usas|tenis)\b|'
                     r'\bque (?:voz|modelo|personalidad|personaje|tamano|forma de hablar) (?:tienes|estas usando|usas|tenis|llevas|eres)( puest[ao])?$|'
                     r'\bcon que (?:voz|modelo|personalidad|personaje) (?:estas|andas|hablas)\b|\bque ajustes tienes\b|'
                     r'^quien eres ahora$|'
                     r'^(?:en que modo|que modo|estado|tu estado|como estas puesta)$')
_LISTAR = re.compile(r'\b(?:que|cuales|cuantas|cuantos) (?:son )?(?:las |los |tus )?(personalidades|personajes|formas de hablar|maneras de hablar|'
                     r'modos de hablar|estilos de hablar|estilos|voces|modos|modelos|cuerpos|opciones|cosas puedo cambiar|'
                     r'ajustes puedo cambiar)(?: (?:tienes|hay|tenis|sabes|puedes|conoces|existen|me puedes poner|puedes usar|'
                     r'puedes tener|puedo elegir|puedo cambiar|tienes disponibles))?$|'
                     r'\bque (?:te )?puedo cambiar(?: por voz| hablando)?$')
_VERBO = (r'(?:ponte|pongase|hazte|hagase|se|sea|seas|vuelvete|actua|actuar|habla|hablame|hablar|cambia(?:te)?(?: a)?|'
          r'pasa(?:te)?(?: a)?|activa|activame|usa|quiero|quiero que seas|modo|version|en modo|personalidad|'
          r'forma de hablar|manera de hablar|modo de hablar|estilo)')
_NO_ES_AJUSTE = re.compile(r'\b(?:en voz (?:alta|baja)|baja la voz|sube la voz|mensaje de voz|notas? de voz|audio de voz|'
                           r'reconoce(?:s)? mi voz|mi voz|whatsapp|wasap|mensaje|chat|cancion|musica|youtube|video)\b')
_MODO_OTRO = re.compile(r'\bmodo (?:juego|gamer|chibi|avion|oscuro|claro|nocturno|noche|pantalla|ventana|silencio|'
                        r'no molestar|ahorro|concentracion|foco)\b')


def _sin_prefijo(n):
    n = ' '.join((n or '').split())
    return _PREFIJO.sub('', n).strip()


def _personalidad(n, personalidades):
    """Clave de personalidad pedida, o None."""
    claves = [p for p in (personalidades or ALIAS_PERSONALIDAD) if p and p not in _SOLO_PROPIAS]
    alias = {p: ALIAS_PERSONALIDAD.get(p, re.escape(p)) for p in claves}
    # "ya no seas tsundere", "deja de ser celosa", "sin personalidad": vuelve a normal
    for p in claves:
        if p == 'normal':
            continue
        if re.search(r'\b(?:no|ya no|deja de|dejai de|para de) (?:seas|ser|estar|te pongas|hables|hablar|andar|andes)?'
                     r'\s*(?:tan |mas |una |como )*(?:' + alias[p] + r')\b', n):
            return 'normal' if 'normal' in claves else None
    if re.search(r'\bsin personalidad\b|\b(?:personalidad|forma de hablar|manera de hablar|modo de hablar) '
                 r'(?:de )?(?:siempre|normal|original)\b', n):
        return 'normal' if 'normal' in claves else None
    for p in claves:
        if p == 'normal':
            continue
        a = alias[p]
        # la palabra de anime basta ("modo yandere", "tsundere"); las palabras comunes ("celosa", "pesada")
        # necesitan un verbo de cambio delante ("ponte celosa", "sé más pesada")
        propia = re.escape(p)
        if re.search(r'\b(?:' + propia + r')\b', n) and not re.search(r'\bque (?:es|significa) (?:una? )?' + propia, n):
            return p
        if re.search(r'\b' + _VERBO + r'\s+(?:(?:un|una|mas|muy|bien|poco|poquito|algo|medio|harto)\s+)*'
                     r'(?:\w+ y )?(?:' + a + r')\b', n):
            return p
    if 'normal' in claves:
        # "habla normal", "sé más seria", "háblame como siempre", "personalidad normal", "vuelve a hablar normal"
        if re.search(r'\b(?:habla|hablame|hablar|hables|vuelve a hablar|personalidad|forma de hablar|manera de hablar|'
                     r'modo de hablar|actua|compórtate|comportate)\b\s+(?:(?:mas|un poco|bien|como)\s+)*'
                     r'(?:' + alias['normal'] + r')\b', n):
            return 'normal'
        if re.search(r'^(?:se|seas|sea|ponte|vuelve a ser) (?:(?:mas|un poco|bien|muy)\s+)+(?:seria|amable|tranquila|normal)\b', n):
            return 'normal'
        if re.search(r'^(?:se|sea|seas) (?:seria|amable|normal)$', n):
            return 'normal'
    return None


def _voz(n):
    if not re.search(r'\bvoz\b|\bvoces\b|\bclaude real\b|\bcatalina\b|\bsalome\b', n) or _NO_ES_AJUSTE.search(n):
        return None
    if re.search(r'\bmodelo\b|\bcuerpo\b', n):
        return None
    for clave, palabras in NOMBRE_VOZ:
        if re.search(r'\bvoz (?:de |de la |a |a la |con la |la )?(?:' + palabras + r')\b', n):
            return clave
    if re.search(r'\bcatalina\b', n):
        return 'catalina'
    if re.search(r'\bsalome\b', n):
        return 'joven'
    if re.search(r'\bclaude real\b', n) and re.search(r'\b(?:ponte|pon|usa|cambia|habla|vuelve|activa|quiero)\b|^claude real$', n):
        return 'claudereal'
    if re.search(r'\b(?:cambia|cambiate|cambiame|cambiar|cambiemos|otra|prueba otra|usa otra|ponte otra)\b(?: de| la| tu)? voz\b', n):
        return 'otra'
    return None


def _modo(n):
    if _MODO_OTRO.search(n):
        return None
    # 12-11 ("_antes_charla_seguida"): "modo charla" ya no es este modo: es la charla seguida (charla_seguida.py)
    if re.search(r'\bmodo (?:solo )?(?:para )?(?:convers\w*|platica\w*|chat)\b|\bmodo solo (?:para )?charla\b|'
                 r'\bsolo (?:convers\w*|charl\w*|hablemos|platiquemos|para conversar|para charlar)\b|'
                 r'\b(?:no toques|sin tocar) (?:nada|el pc|mi pc|el computador)\b', n):
        return 'conversar'
    if re.search(r'\bmodo (?:de )?(?:solo )?(?:consultas?|lectura|mirar)\b|\bsolo (?:lectura|consulta|consultas|mira|lee|mirar)$', n):
        return 'consulta'
    if re.search(r'\b(?:modo|control) (?:de )?(?:control )?(?:total|completo)\b|\bcontrol (?:del pc|del computador|de todo)\b|'
                 r'\btoma (?:el )?control\b|\bmodo (?:full|libre|con control)\b|'
                 # 20-11 (_antes_conversacional): "necesito que puedas hacer cosas en el computador" (Haiku dudaba)
                 r'(?:^|\b(?:necesito|quiero) que )(?:puedas|seas capaz de) (?:hacer cosas|usar|manejar|controlar|mover cosas)'
                 r' (?:en )?(?:el |mi |este )?(?:pc|computador|compu|equipo)\b', n):
        return 'total'
    return None


def _cerebro(n):
    if re.search(r'\bopus\b', n):
        return 'opus'
    if re.search(r'\b(?:usa|ponte|cambia a|pasa a|modelo|modo|cerebro|piensa con)\b (?:el |la |tu |a )?'
                 r'(?:modelo |cerebro |modo )?(?:haiku|rapido|veloz)\b|\bhaiku\b', n):
        return 'haiku'
    if re.search(r'\b(?:usa|ponte|cambia a|pasa a|modelo|modo|cerebro|piensa con)\b (?:el |la |tu |a )?'
                 r'(?:modelo |cerebro |modo )?(?:sonnet|sonet|inteligente|listo|pensante|potente)\b|\bsonnet\b', n):
        return 'sonnet'
    if re.search(r'\b(?:modo|modelo|cerebro) (?:automatico|auto)\b|\belige tu el modelo\b', n):
        return 'auto'
    return None


def _modelo_avatar(n, modelos):
    if re.search(r'\b3d\b|\b2d\b|\bclaude\b|\bcerebro\b|\bhaiku\b|\bsonnet\b|\bopus\b|\bvoz\b|'
                 r'\bmodelo (?:de )?(?:ia|inteligencia|lenguaje|rapido|inteligente|automatico)\b', n):
        return None
    nombres = [m for m in (modelos or ('claude', 'joven')) if m]
    for m in nombres:
        nm = re.escape(m)
        if m == 'claude':
            if re.search(r'\bvuelv(?:e|as) a ser (?:tu misma|claude|la claude|tu)\b|\bvuelv(?:e|as) a tu (?:modelo|cuerpo|apariencia|aspecto)\b|'
                         r'\b(?:modelo|cuerpo|apariencia|aspecto|version) (?:de |normal |original |de siempre )?'
                         r'(?:la )?(?:claude|normal|original|de siempre)\b|^(?:ponte|hazte) (?:la |el modelo de )?claude$', n):
                return 'claude'
        elif re.search(r'\b(?:modelo|cuerpo|apariencia|aspecto|version) (?:de )?(?:la )?(?:chica )?' + nm + r'\b|'
                       r'^(?:ponte|hazte|vuelvete|cambiate a|pasate a|transformate en) (?:la |el |una )?(?:chica )?' + nm + r'$', n):
            return m
    if re.search(r'\b(?:cambia|cambiate|cambiar|cambiemos|cambiame|otro|otra|ponte otro|usa otro)\b'
                 r'(?: de| el| tu| la)? (?:modelo|cuerpo|apariencia|aspecto)\b', n):
        return 'otro'
    return None


def _tamano(n):
    if re.search(r'\b(?:hazte|ponte|vuelvete|transformate en|conviertete en) (?:mas )?(?:chiquitita|chiquita|pequena|pequenita|'
                 r'mini|enana|mas chica)\b|\b(?:achicate|encogete)\b', n):
        return 'chibi'
    if re.search(r'\b(?:hazte|ponte|vuelvete) (?:mas )?grande\b|\bagrandate\b|\b(?:tamano|version) (?:normal|grande)\b|'
                 r'\bvuelve a (?:tu )?tamano\b', n):
        return 'normal'
    return None


_DISFRAZ_NO = re.compile(r'\b(?:quitate|sacate|quita|saca|sacale|quitale|fuera|sin|deja|dejate de usar)\b (?:el |tu |la |ese |los )?'
                         r'(?:disfraz|disfraces|ropa de bruja|traje de bruja|sombrero de bruja)\b|'
                         r'\b(?:ya no seas|deja de ser|no seas|no te disfraces de) (?:una )?(?:bruja|brujita)\b|'
                         r'\bvuelve a tu ropa\b|\bponte tu ropa (?:normal|de siempre)\b|^sin disfraz$')
_DISFRAZ_BRUJA = re.compile(r'\b(?:ponte|pon|usa|vistete con|activa)\b (?:el |tu |un |la )?(?:disfraz(?: de (?:bruja|brujita|halloween))?|'
                            r'(?:traje|ropa|vestido) de (?:bruja|brujita|halloween))\b|'
                            r'\b(?:disfrazate|vistete|ponte|hazte|vuelvete|transformate en|conviertete en)\b (?:de |en )?'
                            r'(?:una )?(?:bruja|brujita)\b|\bdisfrazate\b|'
                            r'\b(?:modo|version|claude) (?:bruja|brujita|halloween)\b|^(?:bruja|brujita)$')
# Disfraz Disfraz de Claude (04-11): solo la ropa de la chibi (chibi\disfraz\). Whisper: disfraz, padoro, pa doru...
# "Pon Disfraz" a secas NO (puede ser la canción "Disfraz Disfraz"): hace falta disfraz/traje/vístete/modo o "de Claude".
_DISFRAZ = r'(?:disfraz|padoro|padorou|padorru|pa doru|pado ru|badoru)'
_CLAUDE = r'(?:claude|slitherin|slyterin|sliterin|eslytherin|eslitherin|esliterin|slizerin|eslizerin|sliderin)'
_DISFRAZ_DISFRAZ = re.compile(
    r'\b(?:ponte|pon|usa|vistete con|activa|quiero)\b (?:el |tu |un |la )?(?:disfraz|traje|ropa|vestido) (?:de )?(?:la |una |un )?'
    + _DISFRAZ + r'\b|'
    r'\b(?:disfrazate|vistete|ponte|hazte|vuelvete|transformate en|conviertete en)\b (?:de |en |como )?(?:la |una |un |el )?'
    + _DISFRAZ + r'\b|'
    r'\b(?:modo|version|claude|disfraz) ' + _DISFRAZ + r'\b|'
    r'\b' + _DISFRAZ + r' (?:de |del )?' + _CLAUDE + r'\b|^' + _DISFRAZ + r'$')
# Disfraz de NAVIDAD (05-11, _antes_navidad): Disfraz clásico rojo de Santa (chibi\navidad\ y chibi\claude\navidad\),
# distinto del Disfraz de Claude. Hace falta ropa/disfraz/vístete/modo + navidad (o "Disfraz navideño/clásico/rojo"):
# "pon música de navidad" NO (no nombra ropa). Se revisa ANTES que el Disfraz y la bruja ("ponte el disfraz" a secas = bruja).
_NAVIDAD = r'(?:navidad|navideno|navideño|navidena|navideña|navidenio|navidenia|pascuero|pascuera|papa noel|mama noel|santa claus|santa)'
_DISFRAZ_NAVIDAD = re.compile(
    r'\b(?:ponte|pon|usa|vistete con|activa|quiero)\b (?:el |tu |un |la )?(?:disfraz|traje|ropa|vestido|gorro) (?:de |del )?(?:la |una |un |el )?'
    + _NAVIDAD + r'\b|'
    r'\b(?:disfraz|traje|ropa|vestido) ' + _NAVIDAD + r'\b|'
    r'\b(?:disfrazate|vistete|ponte|hazte|vuelvete|transformate en|conviertete en)\b (?:de |en |como )?(?:la |una |un |el )?'
    r'(?:navidena|navideña|navidenia|pascuera|santa(?! feria)|mama noel|papa noel|santa claus|viejito pascuero)\b|'   # 13-11: "ponte santa feria" = la banda (música)
    r'\b(?:modo|version|claude|claude) (?:navidad|navideno|navideño|navidena|navideña)\b|'
    r'\b' + _DISFRAZ + r' (?:de |del )?(?:navidad|navideno|navideño|navidena|navideña|clasico|rojo|normal)\b')
_NAVIDAD_NO = re.compile(r'\b(?:quitate|sacate|quita|saca|fuera|sin)\b (?:el |tu |la |ese |lo )?'
                         r'(?:disfraz|traje|ropa|gorro) (?:de |del )?(?:navidad|navideno|navideño|navidena|navideña|santa)\b')
# Disfraz de PLAYA (05-11, _antes_disfraz_playa): solo de Claude y Claude (chibi\<pj>\playa\; claudia.py decide con
# quién está puesta). Hace falta nombrar la ropa ("traje de baño", "bikini", "ropa de playa", "disfraz de playa") o
# "vístete/disfrázate de/para la playa", "modo playa": "vamos a la playa" o "pon música de playa" NO.
_BANO = r'(?:bano|baño|banio)'
_ROPA_PLAYA = (r'(?:traje|vestido|ropa) de ' + _BANO + r'|(?:traje|vestido|ropa|disfraz|look|outfit) (?:de |para la )?playa|'
               r'bikini|biquini|bikinis|banador|bañador')
_DISFRAZ_PLAYA = re.compile(
    r'\b(?:ponte|pon|usa|vistete con|activa|quiero|cambiate a|cambiate al)\b (?:el |tu |un |la |una |los )?(?:' + _ROPA_PLAYA + r')\b|'
    r'\bdisfraz (?:de )?playa\b|\b(?:disfrazate|vistete|ponte) (?:de|para la|para ir a la|como en la) playa\b|'
    r'\b(?:modo|version) playa\b|^(?:traje de ' + _BANO + r'|bikini)$')
_PLAYA_NO = re.compile(r'\b(?:quitate|sacate|quita|saca|fuera|sin)\b (?:el |tu |la |ese |lo |los )?(?:' + _ROPA_PLAYA + r')\b')
# 06-11 (_antes_disfraces_nuevos): PIJAMA, INVIERNO y UNIFORME (Claude, Claude, Claude, Claude). Hace falta nombrar
# la ropa con un verbo de vestirse, "disfraz de X" o "modo X": "¿hará frío en invierno?", "el uniforme del trabajo" o
# "compra un pijama" NO. "disfraz de navidad/bruja" a secas también vale (antes pedía "ponte").
_PIJAMA = r'(?:pijama|pijamas|piyama|piyamas|pyjama|payama)'
_INVIERNO = r'(?:ropa|traje|disfraz|look|outfit|abrigo|vestido) (?:de |para el |del )?invierno|abrigo|ropa abrigada'
_UNIFORME = r'(?:uniforme(?: escolar| de colegio| del colegio| de colegiala| de escuela)?)'
_VESTIR = r'\b(?:ponte|usa|vistete con|cambiate a|cambiate al|activa)\b (?:el |tu |un |la |una |los )?'
_DISFRAZ_PIJAMA = re.compile(_VESTIR + _PIJAMA + r'\b|\b(?:disfraz|modo|version) (?:de |en )?' + _PIJAMA + r'\b|'
                             r'\b(?:vistete|disfrazate) (?:de |en |con )?(?:el |tu )?' + _PIJAMA + r'\b|^' + _PIJAMA + r'$')
_DISFRAZ_INVIERNO = re.compile(_VESTIR + r'(?:' + _INVIERNO + r')\b|\b(?:disfraz|modo|version) (?:de )?invierno\b|'
                               r'\b(?:vistete|abrigate|disfrazate) (?:de |para el )?invierno\b|^(?:abrigate|ropa de invierno)$')
_DISFRAZ_UNIFORME = re.compile(r'\b(?:ponte|usa|vistete con|cambiate a|cambiate al)\b (?:el |tu |un |la )?' + _UNIFORME
                               + r'(?! (?:de|del) (?:trabajo|la pega|la oficina|la empresa|futbol|la seleccion|enfermera|policia))\b|'
                               r'\b(?:disfraz|modo|version) (?:de )?(?:colegiala|escolar|uniforme)\b|'
                               r'\b(?:vistete|disfrazate) (?:de |como )?(?:una )?(?:colegiala|escolar|estudiante)\b|^uniforme(?: escolar)?$')
_ROPA_NUEVA_NO = re.compile(r'\b(?:quitate|sacate|quita|saca|fuera)\b (?:el |tu |la |ese |lo |los )?(?:'
                            + _PIJAMA + r'|uniforme|ropa de invierno|abrigo|ropa abrigada)\b')
# 24-11 (_antes_claude_pj): disfraz de PANADERA con baguette (solo de Claude: claudia.py responde "ese no lo tengo" a las
# demás). "ponte de panadera", "disfraz de panadera", "vístete de panadera", "modo panadera", "panadera" a secas.
# "búscame una panadería" NO (panaderia != panadera; y _DISFRAZ_COMPRA va antes).
_DISFRAZ_PANADERA = re.compile(
    r'\b(?:ponte|pon|usa|vistete con|activa|quiero)\b (?:el |tu |un |la )?(?:disfraz|traje|ropa|vestido|delantal) '
    r'(?:de )?(?:la |una )?panader[ao]s?\b|'
    r'\b(?:disfrazate|vistete|ponte|hazte|vuelvete|transformate en|conviertete en)\b (?:de |en |como )?(?:una |la )?'
    r'panadera\b|\b(?:modo|version|disfraz) (?:de )?panadera\b|^(?:la |de )?panadera$')
# 25-11 (_antes_claude_extras): disfraz de ASTRÓNOMA (solo de Claude: abrigo azul noche con estrellas, boina y
# telescopio). "ponte de astrónoma", "disfraz de astrónoma", "vístete de astrónoma", "modo astrónoma", "astrónoma" a
# secas. "astronomía" NO (astronomia != astronoma).
_ASTRONOMA = r'astr[oó]nomas?'
_DISFRAZ_ASTRONOMA = re.compile(
    r'\b(?:ponte|pon|usa|vistete con|activa|quiero)\b (?:el |tu |un |la )?(?:disfraz|traje|ropa|vestido|abrigo) '
    r'(?:de )?(?:la |una )?' + _ASTRONOMA + r'\b|'
    r'\b(?:disfrazate|vistete|ponte|hazte|vuelvete|transformate en|conviertete en)\b (?:de |en |como )?(?:una |la )?'
    + _ASTRONOMA + r'\b|\b(?:modo|version|disfraz) (?:de )?' + _ASTRONOMA + r'\b|^(?:la |de )?' + _ASTRONOMA + r'$')
# "disfraz de navidad" / "disfraz de bruja" / "playa" a secas (06-11)
_DISFRAZ_SOLO =re.compile(r'^(?:el |un |tu |con )?disfraz (?:de |del )?(navidad|bruja|brujita|halloween|playa)$|^(playa|la playa)$')
# no cambiar de ropa si es buscar o comprar un disfraz ("búscame un disfraz de bruja")
_DISFRAZ_COMPRA = re.compile(r'\b(?:busca|buscame|buscar|compra|comprame|comprar|cuanto cuesta|precio|venden|tienda|donde)\b')
_DISFRAZ_NO = re.compile(r'\b(?:quitate|sacate|quita|saca|fuera|sin|ya no seas|deja de ser|no seas)\b (?:el |tu |la |ese |lo )?'
                        r'(?:(?:disfraz|traje|ropa) (?:de )?)?' + _DISFRAZ + r'\b')


# Personalidad brujita (25-10) vs. disfraz de bruja. Separación:
# - DISFRAZ (solo la ropa de la chibi): lo que nombra ropa o Halloween ("ponte el disfraz de bruja", "disfrázate",
# "traje de bruja", "modo halloween") y "hazte/vuélvete bruja" (sin -ita). "Quítate el disfraz" = solo la ropa.
# - PERSONALIDAD brujita (cómo habla; además se pone el disfraz): "brujita" con un verbo o "modo"/"personalidad"
# ("modo brujita", "ponte brujita", "sé una brujita", "hazte brujita"), "personalidad de bruja", "modo bruja",
# "sé (una) bruja", "habla como (una) bruja". "Ya no seas brujita" = personalidad normal.
_ROPA = re.compile(r'\b(?:disfraz\w*|traje|ropa|vestido|sombrero|halloween)\b')
_BRUJITA_NO = re.compile(r'\b(?:no|ya no|deja de|dejai de|para de) (?:seas|ser|hables|hablar|andes|andar)\s*'
                         r'(?:tan |mas |una |como )*(?:brujita|bruja tierna|brujilla)\b')
_BRUJITA_SI = re.compile(r'\b(?:personalidad|modo|forma de hablar|manera de hablar|version) (?:de )?(?:una )?'
                         r'(?:bruja|brujita|brujilla)\b|'
                         r'\b(?:ponte|pongase|hazte|vuelvete|se|sea|seas|activa|actua como|quiero que seas|conviertete en|'
                         r'transformate en|pasate a|cambiate a) (?:en )?(?:mi |una |un poco |mas )?(?:brujita|brujilla|bruja tierna)\b|'
                         r'\b(?:se|sea|seas) (?:una |mi )?bruja\b|\b(?:habla|hablame|actua) como (?:una )?(?:bruja|brujita)\b|'
                         r'^(?:brujita|bruja tierna)$')


def _sensei(n, personalidades):
    """Personalidad sensei (30-10, sensei.py): 'sensei' | 'normal' | None. Frases enteras con "modo"/verbo:
 "abre la página del profesor" o "mi sensei de karate dijo..." NO cambian nada (por eso _personalidad la salta)."""
    try:
        import sensei
    except Exception:
        return None
    return sensei.entender(n, personalidades)


def _brujita(n, personalidades):
    """'brujita' | 'normal' | None, solo si la personalidad brujita existe."""
    if personalidades and 'brujita' not in personalidades:
        return None
    if _BRUJITA_NO.search(n):
        return 'normal'
    if re.search(r'\b(?:no|ya no|deja de|dejai de|para de|nunca)\b', n):   # "ya no seas bruja": eso es el disfraz
        return None
    if _BRUJITA_SI.search(n) and not _ROPA.search(n):
        return 'brujita'
    return None


# Personalidad claude (25-10): Claude Malfoid, una "Claude Claude" femenina. Whisper escribe Claude, Claude,
# Claude, Malfoid, Malfoi, "mal foy". El nombre solo o con un verbo/"modo"/"personalidad" la activa; "háblame de
# Claude" o "¿quién es Claude Claude?" NO (son preguntas para Claude).
_CLAUDE_NOMBRE = (r'(?:(?:claude|claude|draconea|dra conia)(?: (?:claude|malfoid|malfoi|claude|mal foy))?|'
                 r'claude (?:claude|malfoid|malfoi|claude|mal foy)|claude|malfoid|malfoi|claude|mal foy)')
_CLAUDE_NO = re.compile(r'\b(?:no|ya no|deja de|dejai de|para de) (?:seas|ser|hables|hablar|andes|andar|te pongas)\s*'
                          r'(?:tan |mas |una |como |la )*' + _CLAUDE_NOMBRE + r'\b')
# 26-10: Claude es un PERSONAJE (no una personalidad). "Claude" sola ya NO la activa: es su nombre y solo la
# despierta (como "Claude"); "Claude Malfoid" sola sí (nadie la llama así para pedir algo).
# 02-12 (_antes_cambio_personaje_20261202): más formas de pedir un personaje ("Claude no entiende los cambia a X")
_VERBO_PJ_NUEVO = (r'pon a|ponme a|quiero a|quiero hablar con|cambiemos a|cambia el personaje a|cambia tu personaje a|'
                   r'cambia de personaje a|cambiemos el personaje a|cambiemos de personaje a|cambiate de personaje a|'
                   r'pasate a|pasa a|cambiate a|cambia a|ahora se|ahora seas')
_CLAUDE_SI = re.compile(r'\b(?:personalidad|personaje|modo|forma de hablar|manera de hablar|version) (?:de )?(?:la |una )?'
                          + _CLAUDE_NOMBRE + r'\b|'
                          r'\b(?:ponte|pongase|hazte|vuelvete|se|sea|seas|activa|actua como|quiero que seas|conviertete en|'
                          r'transformate en|pasate a|cambiate a|habla como|hablame como|vuelve a ser|cambia a|pasa a) (?:en )?(?:la |una |mi )?'
                          + _CLAUDE_NOMBRE + r'\b|'
                          r'^(?:(?:claude|claude|claude) )?(?:claude|malfoid|malfoi|claude)$|'
                          # 02-12 (_antes_cambio_personaje_20261202): "quiero a Claude", "pon a Claude", "cambia el
                          # personaje a Claude" (anclado: "no quiero a Claude" no la pone)
                          r'^(?:' + _VERBO_PJ_NUEVO + r') (?:la |a |mi )?' + _CLAUDE_NOMBRE +
                          r'(?: (?:de nuevo|otra vez|por favor|porfa|po))*$')
# (el prefijo "claude" se quita antes como nombre: "Claude Claude" llega aquí como "claude")
# volver a Claude como personaje: "modo Claude", "personaje Claude", "sé Claude", "ponte Claude", "cambia a Claude"
# ("vuelve a ser Claude" lo entiende _modelo_avatar; con Claude puesta Claudia lo toma como personaje)
_CLAUDE_SI = re.compile(r'^(?:(?:modo|personaje|version|ponte en modo|vuelve al modo|vuelve al personaje|activa el modo) '
                      r'(?:de )?(?:la )?claude|(?:se|sea|seas|ponte|cambia a|cambiate a|pasate a|pasa a|vuelve a|vuelvete) '
                      r'(?:la )?claude(?: de nuevo| otra vez| de vuelta)?|deja de ser claude y vuelve a ser claude|'
                      r'(?:' + _VERBO_PJ_NUEVO + r') (?:la |a |mi )?claude(?: (?:de nuevo|otra vez|de vuelta|por favor|porfa|po))*)$')


# 05-11 ("_antes_personajes"): personaje oficial de VOICEVOX. "modo Claude", "cambia a Claude", "sé Claude",
# "personaje Claude", "quiero hablar con Claude" -> ese personaje; "ya no seas Claude" -> Claude. El nombre solo
# ("Claude" / "Claude, ¿qué hora es?") lo maneja claudia.py al despertar (cambia y atiende). "¿Quién es
# Claude?" / "háblame de Claude" NO (pregunta para Claude). (Claude se quitó el 05-11: el usuario no la quiere.)
_OTROS_NOMBRES = {
    # 05-11 ("_antes_claude"): Claude y Claude (Claude). n ya viene sin tildes.
    # 24-11 (_antes_claude_pj): Claude Claude (variantes de Whisper de claudia.pedido_canto / _NOMBRES_CLAUDE)
    # 25-11 (_antes_claude_pj): "Claude" (waifu). Whisper: claude/claud/clod/klod/cloud. NUNCA "Claude Code" (abrir
    # Claude Code, "el Claude de el trabajo", la consola) ni "Claudio". Su nombre solo NO la pone (_SIN_NOMBRE_SOLO).
    # 11-12 (_antes_claude_nombres_20261211): Claude (= claudia._NOMBRES_CLAUDE, sin tildes). En borrador no hace nada.
    'claude': r'(?:claude|feme|femu|feem)(?: soule| sule| soul)?',
}
_SIN_NOMBRE_SOLO = ('claude',)      # 25-11: "Claude" a secas no cambia de personaje (choca con Claude Code)
_OTRO_VERBO = (r'(?:(?:personalidad|personaje|modo|version|forma de hablar|manera de hablar) (?:de )?|'
               r'(?:ponte|pongase|hazte|vuelvete|se|sea|seas|activa|actua como|quiero que seas|conviertete en|'
               r'transformate en|pasate a|cambiate a|habla como|hablame como|vuelve a ser|cambia a|cambiemos a|pasa a|'
               r'cambia de personaje a|quiero hablar con|pasame a|llama a|trae a|ven|quiero a|' + _VERBO_PJ_NUEVO +
               r') (?:en )?(?:la |una |mi |el |a )?)')


def _otro_personaje(n, personajes):
    """'claude' (ponerlo) | 'claude' ("ya no seas Claude") | '-' (pregunta sobre él) | None."""
    for pj, nom in _OTROS_NOMBRES.items():
        if (personajes and pj not in personajes) or pj in PERSONAJES_BORRADOR:    # 05-11: en borrador = nada
            continue
        if not re.search(r'\b' + nom + r'\b', n):
            continue
        if re.search(r'\b(?:no|ya no|deja de|dejai de|para de) (?:seas|ser|hables|hablar|andes|andar|te pongas)\s*'
                     r'(?:tan |mas |una |como |la )*' + nom + r'\b', n):
            return 'claude'
        if re.search(r'\b(?:quien|que) (?:es|era|fue|significa)\b|\bhablame de\b|\bcuentame\b', n):
            return '-'
        if re.search(r'^' + _OTRO_VERBO + nom + r'(?: (?:de nuevo|otra vez|por favor|porfa|po))*$', n) or \
                (re.search(r'^' + nom + r'$', n) and pj not in _SIN_NOMBRE_SOLO):
            return pj
    return None


def _claude(n, personajes):
    """'claude' | 'claude' | '-' (pregunta sobre ella: no es ajuste) | None, solo si el personaje existe."""
    if personajes and 'claude' not in personajes:
        return None
    if _CLAUDE_NO.search(n):
        return 'claude'
    if re.search(r'\b(?:quien|que) (?:es|era|fue|significa)\b|\bhablame de\b|\bcuentame\b', n):
        return '-' if re.search(r'\b' + _CLAUDE_NOMBRE + r'\b', n) else None   # pregunta: no es un ajuste
    if _CLAUDE_SI.search(n):
        return 'claude'
    if _CLAUDE_SI.search(n):
        return 'claude'
    return None


# Idioma de Claude (26-10): "Claude, habla en japonés", "en japonés", "háblame en japonés", "vuelve al español".
# Frase ENTERA (anclada): "pon música en japonés", "canta X en japonés", "pon las voces en japonés" (LoL) o "¿cómo se
# dice hola en japonés?" NO calzan. Desde el 27-10 vale para el personaje actual (Claude o Claude; claudia.poner_idioma).
_IDIOMA_CLAUDE = r'(?:(?:claude|claude|draconea|dra conia|claude|malfoid)\s+)?'
_IDIOMA = re.compile(
    r'^' + _IDIOMA_CLAUDE +
    r'(?:(?:habla(?:me|nos)?|hablemos|hablar|responde(?:me)?|contesta(?:me)?|conversa(?:me)?|conversemos|'
    r'puedes hablar(?:me)?|quiero que hables|quiero que me hables|ahora habla(?:me)?|ponte a hablar|'
    r'cambia(?:te)?(?: el idioma)?|pasate|vuelve|volvamos|regresa)\s+)?'
    r'(?:(?:a|al|en|de)\s+)?(?:idioma\s+)?(japones|nihongo|espanol|castellano)'
    r'(?: (?:por favor|porfa|claude|claude|de nuevo|otra vez|ya|po|nomas|no mas))*$|'
    r'^' + _IDIOMA_CLAUDE + r'(?:modo|idioma)\s+(japones|nihongo|espanol|castellano)$')


def _idioma(n):
    """'ja' | 'es' | None. Ojo: "espanol" solo (sin verbo) también vale: es la respuesta a "¿en qué idioma?"."""
    m = _IDIOMA.search(n)
    if not m:
        return None
    palabra = m.group(1) or m.group(2)
    return 'ja' if palabra in ('japones', 'nihongo') else 'es'


def nombra_claude(n):
    """True si la frase nombra a Claude ("Claude, habla en japonés": activa la personalidad y el idioma)."""
    return bool(re.search(r'\b' + _CLAUDE_NOMBRE + r'\b', n))


def nombra_personaje(n):
    """05-11 ("_antes_pers_claude"): 'claude' | 'claude' si la frase nombra a una de ellas ("Claude, modo
 profesora", "Claude, ponte tsundere": su personalidad aunque esté otro personaje); si no ''."""
    for pj in ('claude', 'claude', 'claude', 'claude', 'claude'):  # 24-11: + Claude; 25-11: + Claude; 11-12: + Claude
        if pj in PERSONAJES_BORRADOR:
            continue
        if re.search(r'\b' + _OTROS_NOMBRES[pj] + r'\b', n or ''):
            return pj
    return ''


def _disfraz(n):
    """'bruja' | 'disfraz' | 'navidad' | 'playa' | 'invierno' | 'pijama' | 'uniforme' (ponerse ese disfraz) |
 '' (quitárselo) | None (no es de disfraz). claudia.py responde si el personaje puesto no lo tiene."""
    if _DISFRAZ_NO.search(n) or _DISFRAZ_NO.search(n) or _NAVIDAD_NO.search(n) or _PLAYA_NO.search(n) \
            or _ROPA_NUEVA_NO.search(n):
        return ''
    if _DISFRAZ_COMPRA.search(n):              # 06-11: "búscame un disfraz de bruja" no es para ella
        return None
    m = _DISFRAZ_SOLO.search(n)                # 06-11: "disfraz de navidad", "playa" a secas
    if m:
        v = m.group(1) or 'playa'
        return 'bruja' if v in ('bruja', 'brujita', 'halloween') else v
    if _DISFRAZ_PANADERA.search(n):            # 24-11 (_antes_claude_pj): solo Claude la tiene
        return 'panadera'
    if _DISFRAZ_ASTRONOMA.search(n):           # 25-11 (_antes_claude_extras): solo Claude la tiene
        return 'astronoma'
    if _DISFRAZ_PLAYA.search(n):               # 05-11 (06-11: ahora para todas)
        return 'playa'
    if _DISFRAZ_PIJAMA.search(n):              # 06-11 (_antes_disfraces_nuevos)
        return 'pijama'
    if _DISFRAZ_INVIERNO.search(n):
        return 'invierno'
    if _DISFRAZ_UNIFORME.search(n):
        return 'uniforme'
    if _DISFRAZ_NAVIDAD.search(n):             # 05-11: antes que el Disfraz de Claude y la bruja
        return 'navidad'
    if _DISFRAZ_DISFRAZ.search(n):              # antes que la bruja: "ponte el disfraz de Disfraz" calzaría "ponte el disfraz"
        return 'disfraz'
    if _DISFRAZ_BRUJA.search(n):
        return 'bruja'
    return None


# Modo espera (25-10): "descansa (un rato)", "ponte en espera", "modo espera", "a dormir un rato" = dormir YA (sin Claude).
# OJO: "duérmete", "apágate", "anda a dormir" (sin "un rato") siguen siendo CERRAR Claudia (claudia.CERRAR_CLAUDIA), y
# "espera" sola es DETENER: aquí nunca calzan (frases enteras, ancladas).
_RATO = r'(?: un (?:rato|ratito|poco|poquito|momento|momentito))?'
_COLA = r'(?: (?:claude|porfa|por favor|si quieres|ya|po|tranquila|mientras))*$'
_ESPERA_SI = re.compile(
    r'^(?:(?:puedes|podrias|quiero que|anda a|ve a|vete a|vamos a|ya puedes|te dejo|deja que)\s+)?'
    r'(?:descansa(?:r|te|s)?|descanses|reposa(?:r)?)' + _RATO + _COLA + '|'
    r'^(?:tomate|toma|tomar|tomarte|date|haz|hazte|echate|echa)\s+(?:un|una)\s+(?:descanso|descansito|siesta|siestita|pestanita)'
    + _RATO + _COLA + '|'
    r'^(?:(?:ponte|pasa(?:te)?|entra|cambia(?:te)?|activa|pon)\s+(?:en|a|al)?\s*)?(?:el\s+)?(?:modo\s+(?:de\s+)?espera|espera)'
    r'(?: ahora| ya)?' + _COLA + '|'
    r'^(?:(?:anda|ve|vete|vamos)\s+)?a dormir un (?:rato|ratito|poco|poquito)' + _COLA + '|'
    r'^duerme un (?:rato|ratito|poco|poquito)' + _COLA)
_ESPERA_OFF = re.compile(r'\b(?:desactiva|apaga|quita|saca|sin)\b (?:el |la |tu )?(?:modo )?(?:de )?espera(?: automatica| automatico)?$|'
                         r'\bno te (?:duermas|pongas a descansar|pongas en espera) sola\b')
_ESPERA_AUTO = re.compile(r'\b(?:activa|enciende|prende|vuelve a activar|reactiva)\b (?:el |la )?(?:modo )?(?:de )?espera '
                          r'(?:automatica|automatico)\b|^modo espera (?:automatica|automatico)$')


def _espera(n):
    """'si' (descansar ya), 'off' (no dormirse sola) o 'auto' (sí dormirse sola tras espera_minutos); None si no."""
    if _ESPERA_OFF.search(n):
        return 'off'
    if _ESPERA_AUTO.search(n):
        return 'auto'
    if n in ('espera', 'esperate', 'espera ya', 'espera ahora') or n.startswith('espera '):
        return None                                # "espera" sola = DETENER
    if _ESPERA_SI.search(n):
        return 'si'
    return None


def _dispositivo(n):
    m = re.search(r'\b(?:usa|cambia|cambiate|pon|ponme|escuchame|escuchame por|cambia el|usa el)\b.*?\bmicrofono\b'
                  r'(?: (?:a|al|de|del|por|que dice))?\s*(.*)$', n)
    if m:
        return ('microfono', m.group(1).strip())
    m = re.search(r'\b(?:usa|cambia|cambiate|pon|ponme|suena|sonar|habla|hablame|sal|salida)\b.*?\b'
                  r'(parlantes?|audifonos|altavoces|salida de audio|auriculares|cascos)\b(?: (?:a|al|de|del|por|que dice))?\s*(.*)$', n)
    if m:
        nombre = m.group(2).strip()
        # 28-10: "cambia la salida de audio", "pon los audífonos" = salida de TODO el PC (Windows); solo lo que se
        # le dice a ella ("suena por...", "háblame por...", "tus parlantes", "tu voz") cambia la salida de Claude
        if _SALIDA_DE_CLAUDE.search(n):
            return ('parlantes', nombre or m.group(1))
        nombre = re.sub(r'^l ', '', nombre)        # "al samsung": la regex se queda con la "a"
        return ('salida_pc', nombre if m.group(1) == 'salida de audio' else ('%s %s' % (m.group(1), nombre)).strip())
    m = re.search(r'\b(?:cambia|cambiame|pon|ponme|pasa|pasame|manda)\b (?:el )?(?:audio|sonido)'
                  r'(?: del? (?:pc|computador|compu|equipo))?(?: (?:a|al|por|en)\b\s*(.*))?$', n)
    if m:
        return ('salida_pc', (m.group(1) or '').strip())
    return None


_SALIDA_DE_CLAUDE = re.compile(r'\b(suena|suenes|sonar|habla|hablame|hables|sal|tus?|tu voz)\b|\bde claude\b')


# "Quedarse quieta" por voz (28-10, "_antes_quieta_yandere"): lo mismo que la opción del menú de Claude (chibi y 3D):
# deja de pasear sola por la pantalla (orden {"accion":"quieta","valor":"si"|"no"}, avatar3d la guarda en ajustes.json).
_COLA_QUIETA = r'(?: (?:porfa|por favor|un rato|un ratito|un poco|ahora|ya|po|claude|ahi|de ahi|mas|tanto|mejor))*$'
_QUIETA_SI = re.compile(
    r'^(?:quedate|quedese|te quedas|quedarte|quedarse|estate|estese|ponte|mantente) (?:quieta|quietecita|quietita|quieto|'
    r'en tu lugar|en tu sitio|en un (?:solo )?lugar|sin moverte|tranquila en tu lugar)' + _COLA_QUIETA + '|'
    r'^(?:no te muevas|no te mueva|no camines|no pasees|ya no (?:te muevas|camines|pasees))' + _COLA_QUIETA + '|'
    r'^(?:deja|para|dejate|deje) de (?:moverte|caminar|pasear|dar vueltas|andar de un lado a otro)' + _COLA_QUIETA + '|'
    r'^(?:modo )?quieta$')
_QUIETA_NO = re.compile(
    r'^(?:ya )?(?:puedes|podis|podi|puede) (?:moverte|volver a moverte|pasear|caminar|andar)(?: de nuevo| otra vez| libre| tranquila)?'
    + _COLA_QUIETA + '|'
    r'^(?:muevete|muevase) (?:de nuevo|otra vez|libre|libremente|tranquila|nomas|no mas)' + _COLA_QUIETA + '|'
    r'^vuelve a (?:moverte|pasear|caminar)' + _COLA_QUIETA + '|'
    r'^(?:ya )?no (?:te quedes|estes|sigas) quieta' + _COLA_QUIETA + '|'     # ("ya" lo quita _sin_prefijo)
    r'^(?:deja de estar|ya no mas) quieta' + _COLA_QUIETA)


def _quieta(n):
    """'si' = quedarse quieta, 'no' = volver a pasear, None = otra cosa."""
    if _QUIETA_SI.search(n):
        return 'si'
    if _QUIETA_NO.search(n):
        return 'no'
    return None


def entender(n, personalidades=None, modelos=None, personajes=None):
    """(tipo, valor) si la frase (normalizada) es un ajuste de Claude; si no, None. Ver la ayuda del módulo.
 personajes (26-10): claves de claudia.PERSONAJES (por defecto claude y claude)."""
    if personajes is None:
        personajes = ('claude', 'claude')
    if personalidades:
        personalidades = [p for p in personalidades if p not in personajes]   # (por si llega una lista vieja)
    n = _sin_prefijo(n)
    if not n or len(n.split()) > 14:
        return None
    if _PERMISOS.search(n):
        return ('permisos', None)
    e = _espera(n)                               # modo espera (25-10)
    if e:
        return ('espera', e)
    if _ESTADO.search(n):
        return ('estado', None)
    m = _LISTAR.search(n)
    if m:
        q = m.group(1) or ''
        tipo = ('personaje' if q == 'personajes' else
                'personalidad' if re.search(r'personalidad|hablar|estilo', q) else 'voz' if 'voces' in q else
                'modo' if q == 'modos' else 'modelo' if q in ('modelos', 'cuerpos') else 'todo')
        return ('listar', tipo)
    if re.search(r'^(?:cambia|cambiar|cambiemos|cambiame|otro) (?:de |el |tu )?modo$', n):
        return ('listar', 'modo')
    if re.search(r'^(?:cambia|cambiar|cambiemos|cambiame|otra) (?:de |tu |la )?(?:personalidad|forma de hablar|manera de hablar)$', n):
        return ('listar', 'personalidad')
    if re.search(r'^(?:modo|ponte|vuelve a ser|vuelve a la|ponte en modo) (?:normal|normalidad)$|^vuelve a la normalidad$|'
                 r'^(?:hazte|vuelvete) normal$|^modo normal$', n):
        return ('normal', None)
    if _NO_ES_AJUSTE.search(n) and not re.search(r'\bvoz (?:de |a )?(?:catalina|joven|claude|salome)', n):
        return None
    i = _idioma(n)                             # idioma del personaje actual (Claude 26-10, Claude 27-10), antes
    if i:                                      # que el nombre de Claude ("Claude, habla en japonés")
        return ('idioma', i)
    otro = _otro_personaje(n, personajes)      # 05-11: Claude (personaje de VOICEVOX)
    if otro == '-':
        return None
    if otro:
        return ('personaje', otro)
    dr = _claude(n, personajes)              # personaje Claude Malfoid / volver a Claude (26-10)
    if dr == '-':                              # "¿quién es Claude Claude?": pregunta para Claude
        return None
    if dr:
        return ('personaje', dr)
    s = _sensei(n, personalidades)             # Claude sensei (30-10): "modo sensei", "sé mi profesora", "modo mentora"
    if s:
        return ('personalidad', s)
    b = _brujita(n, personalidades)            # antes que el disfraz: "modo brujita" es personalidad, no solo ropa
    if b:
        return ('personalidad', b)
    d = _disfraz(n)
    if d is not None:
        return ('disfraz', d)
    r = _dispositivo(n)
    if r:
        return r
    v = _voz(n)
    if v:
        return ('voz', v)
    c = _cerebro(n)
    if c:
        return ('cerebro', c)
    t = _tamano(n)
    if t:
        return ('tamano', t)
    a = _modelo_avatar(n, modelos)
    if a:
        return ('modelo_avatar', a)
    p = _personalidad(n, personalidades)
    if p:
        return ('personalidad', p)
    md = _modo(n)
    if md:
        return ('modo', md)
    if re.search(r'\b(?:desactiva|apaga|deten|detén|quita|sin)\b (?:tu |la )?memoria\b|\bno (?:guardes|uses) (?:tus )?recuerdos\b', n):
        return ('memoria', 'off')
    if re.search(r'\b(?:activa|enciende|prende|vuelve a activar|reactiva)\b (?:tu |la )?memoria\b', n):
        return ('memoria', 'on')
    if re.search(r'^(?:apaga|cierra|quita|desactiva|saca)(?:me)? (?:el |tu )?(?:avatar|claude 3d|modelo 3d)$|^sin avatar$', n):
        return ('avatar', 'no')
    if re.search(r'^reinicia(?:te)? (?:el |tu |a )?(?:avatar|claude 3d|modelo 3d|tu cuerpo)$|^reinicia a claude$', n):
        return ('avatar', 'reiniciar')
    q = _quieta(n)                               # "quédate quieta" / "ya puedes moverte" (28-10)
    if q:
        return ('quieta', q)
    if re.search(r'^(?:saluda|saludame|saludanos|haz(?:me)? un saludo|di hola con la mano)$', n):
        return ('gesto', 'saludar')
    if re.search(r'^(?:sientate|sientese|toma asiento|tomate asiento)$', n):
        return ('gesto', 'sentarse')
    if re.search(r'^(?:levantate|parate|ponte de pie)$', n):
        return ('gesto', 'levantarse')
    if re.search(r'^(?:pasea|camina|date una vuelta|anda a pasear|sal a pasear|ponte a caminar)$', n):
        return ('gesto', 'pasear')
    return None
