"""Tele por infrarrojo del celular (14-11, LEEME "TELE POR INFRARROJO", HISTORIAL "Tele por infrarrojo del celular").

"prende la tele" / "apaga la televisión" / "prende o apaga la tele" -> Claudia publica el evento "tele" con
`accion` (prender | apagar | alternar) para la app del celular (1.8), que manda la señal Samsung32 con su emisor
infrarrojo (Redmi Note 14: el mismo de Mi Remote). 0 tokens, sin Claude ni intérprete.
Ojo con los choques: "apaga la tele" no es "apágate" (cerrar Claudia) ni apagar el PC; "pasa el audio a la tele" y
"modo acostado" (salida de audio de Windows) no son esto: aquí la frase tiene que ser corta y con verbo de
prender/apagar justo antes de la tele.

Este módulo es puro (sin efectos): `entender(n)` y el cálculo del patrón Samsung32 (copia del de Tele.java, para
las pruebas)."""
import re

ACCIONES = ('prender', 'apagar', 'alternar')
CODIGOS = {'prender': 0xE0E09966, 'apagar': 0xE0E019E6, 'alternar': 0xE0E040BF}   # Samsung discretos + alternado
FRECUENCIA = 38000
CABECERA, PULSO, CERO, UNO, PAUSA = 4500, 560, 560, 1690, 40000

_TELE = r'(?:la |el |mi |la mi )?(?:tele|teles|tv|teve|tevé|television|televisor|tele samsung|samsung)'
_DONDE = r'(?: (?:samsung|del living|del dormitorio|de la pieza|de mi pieza|del comedor))?'
_PRENDER = r'(?:prende|prendeme|prender|prendela|enciende|enciendeme|encender|enciendela|prendes|enciendes|prenda|encienda)'
_APAGAR = r'(?:apaga|apagame|apagar|apagala|apagues|apagas|apague)'
_ANTES = (r'^(?:(?:oye|hey|ya|ya po|ahora|y) )?(?:(?:claude|claudia|claude|claudes|migu) )?(?:(?:oye|ya|ahora) )?'
          r'(?:(?:me |nos )?(?:puedes|podrias|podis|quieres) |por favor |porfa )?')
_DESPUES = r'(?: (?:por favor|porfa|claude|porfis|po|ahora|altiro|al tiro|ya))*$'
_RE_ALTERNAR = re.compile(_ANTES + r'(?:(?:' + _PRENDER + r' o ' + _APAGAR + r')|(?:' + _APAGAR + r' o ' + _PRENDER +
                          r')|(?:aprieta|apreta|presiona|toca) (?:el )?boton (?:de )?(?:encendido|encender|power|prender)'
                          r'(?: de)?) ' + _TELE + _DONDE + _DESPUES)
_RE_PRENDER = re.compile(_ANTES + r'(?:' + _PRENDER + r') ' + _TELE + _DONDE + _DESPUES)
_RE_APAGAR = re.compile(_ANTES + r'(?:' + _APAGAR + r') ' + _TELE + _DONDE + _DESPUES)
_NO = re.compile(r'\b(audio|sonido|salida|volumen|parlante|parlantes|musica|video|youtube|pantalla|modo|no)\b')

# 14-11 tarde (_antes_tele_volumen, app 1.9): volumen y silencio. SOLO si nombra la tele (tele/tv/televisión/
# televisor; "samsung" a secas no, que es también la salida de audio del PC): "sube/baja el volumen" a secas,
# "súbele/bájale" y "volumen de Spotify/YouTube/Discord" siguen siendo el volumen del PC (volumen_apps / ajustes).
ACCIONES_VOL = ('subir', 'bajar', 'silencio')
CODIGOS.update({'subir': 0xE0E0E01F, 'bajar': 0xE0E0D02F, 'silencio': 0xE0E0F00F})
VECES_DEF, VECES_MAX = 3, 10
_TELE_V = r'(?:la |el |mi )?(?:tele|tv|teve|television|televisor)(?: samsung)?'
_NUMS = {'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7,
         'ocho': 8, 'nueve': 9, 'diez': 10}
_NUM = r'(?P<num>\d{1,2}|un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez)'
_CUANTO = (r'(?: (?:en )?' + _NUM + r'(?: (?:veces|vez|pasos?|puntos?|rayitas?|rayas?|niveles?|numeros?))?'
           r'| (?P<poco>un poco|un poquito|poquito)| (?P<mucho>harto|mucho|bastante|un monton))?')
_SUBIR = r'(?P<s>sube|subele|subir|subeme|subirle|aumenta|aumentale|subile)'
_BAJAR = r'(?P<b>baja|bajale|bajar|bajame|bajarle|disminuye|disminuyele|bajile)'
_VERBO_V = r'(?:' + _SUBIR + r'|' + _BAJAR + r')'
_RE_VOL = re.compile(_ANTES + _VERBO_V + _CUANTO.replace('P<num>', 'P<num0>').replace('P<poco>', 'P<poco0>')
                     .replace('P<mucho>', 'P<mucho0>') +
                     r' (?:(?:el )?(?:volumen|sonido) (?:de |a |del |en )?|a )?' + _TELE_V + _DONDE + _CUANTO + _DESPUES)
_RE_SIL = re.compile(_ANTES + r'(?:(?:silencia|silenciame|silenciar|mutea|muteame|mutear|desmutea|desmutear|'
                     r'(?:quita|quitale|sacale|saca) (?:el )?(?:sonido|silencio|mute)(?: a| de)?) ' + _TELE_V +
                     r'|pon(?:le)? (?:en )?(?:silencio|mute) (?:a )?' + _TELE_V +
                     r'|pon ' + _TELE_V + r' en (?:silencio|mute))' + _DONDE + _DESPUES)


def entender_volumen(n):
    """('subir'|'bajar', veces) | ('silencio', 1) | None. Solo frases cortas que nombran la tele."""
    n = re.sub(r'\s+', ' ', str(n or '')).strip(' .,!?¿¡')
    if not n or len(n.split()) > 12 or re.search(r'\b(no|nunca|spotify|youtube|discord|brave|pc|computador|juego)\b', n):
        return None
    m = _RE_SIL.match(n)
    if m:
        return ('silencio', 1)
    m = _RE_VOL.match(n)
    if not m:
        return None
    acc = 'subir' if m.group('s') else 'bajar'
    num = m.group('num') or m.group('num0')
    if num:
        veces = int(num) if num.isdigit() else _NUMS.get(num, VECES_DEF)
    elif m.group('poco') or m.group('poco0'):
        veces = 2
    elif m.group('mucho') or m.group('mucho0'):
        veces = 6
    else:
        veces = VECES_DEF
    return (acc, max(1, min(VECES_MAX, veces)))


def entender(n):
    """n = frase normalizada (minúsculas, sin tildes ni signos). 'prender' | 'apagar' | 'alternar' | 'subir' |
 'bajar' | 'silencio' | None. Para saber los pasos de volumen: entender_volumen(n)."""
    v = entender_volumen(n)
    if v:
        return v[0]
    n = re.sub(r'\s+', ' ', str(n or '')).strip(' .,!?¿¡')
    if not n or len(n.split()) > 10 or _NO.search(n):
        return None
    if _RE_ALTERNAR.match(n):
        return 'alternar'
    if _RE_PRENDER.match(n):
        return 'prender'
    if _RE_APAGAR.match(n):
        return 'apagar'
    return None


def patron(codigo):
    """Duraciones en µs (igual que Tele.patron): cabecera 4500/4500, 32 bits MSB primero (560 + 560|1690), pulso
 final 560 y pausa de 40 ms = 68 números."""
    p = [CABECERA, CABECERA]
    for b in range(31, -1, -1):
        p += [PULSO, UNO if (codigo >> b) & 1 else CERO]
    p += [PULSO, PAUSA]
    return p


def decodificar(p):
    """Al revés (para las pruebas): de un patrón saca el código de 32 bits."""
    v = 0
    for i in range(32):
        v = (v << 1) | (1 if p[3 + 2 * i] > 1000 else 0)
    return v


FRASE_OK = 'Listo, le mandé la señal desde tu celular. Apúntalo a la tele si no reacciona.'
FRASES_VOL = {'subir': 'Listo, le subí a la tele.', 'bajar': 'Listo, le bajé a la tele.',
              'silencio': 'Listo, le mandé el silencio a la tele.'}
CONSEJO = ' Apunta el celular a la tele si no reacciona.'     # solo la 1.ª vez del día o tras una falla
FRASE_SIN_CELULAR = 'Tu celular no está conectado, no puedo mandar la señal.'
FRASE_APAGADO = 'Lo de la tele está apagado en los ajustes.'
FRASE_SIN_EMISOR = 'Tu celular dice que no tiene emisor infrarrojo, así que no pude mandar la señal a la tele.'
FRASE_FALLO = 'El celular no pudo mandar la señal a la tele.'
