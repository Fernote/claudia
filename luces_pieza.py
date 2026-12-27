"""Luces de la pieza (25-11, _antes_luces_20261125): tira LED con el "Mini atenuador LED Tuya WiFi DC12/24V"
(AliExpress 1005008627839831, app Smart Life/Tuya). Control LOCAL con tinytuya (sin nube en el día a día). 0 tokens.

APAGADO hasta que llegue el aparato: config "luces" false -> "Las luces de la pieza aún no están conectadas."
Los datos del aparato: config "luces_dispositivo" {id, ip, version} (no secretos) + la llave local en
claves\\luces_tuya.json {"id", "ip", "local_key", "version"} (SECRETA: nunca en config.json ni en los registros; el
guardia prohíbe a Claude leer claves\\ y "luces_tuya"/"local_key"). Primera conexión: herramientas\\luces_configurar.py.

Data points (DP) típicos de estos controladores (tinytuya los llama tipo "B"): 20 encendido, 21 modo
(white/colour/scene/music), 22 brillo 10-1000, 23 temperatura 0-1000, 24 color HSV hex de 12 caracteres, 25 escena,
27 música. Los más viejos (tipo "A"): 1-5. Config "luces_formato" "B"|"A" y "luces_dps" {nombre tinytuya: "dp"} para
corregir si el aparato usa otros. "luces_tipo": rgb | rgbw | rgbcw | cct | mono (qué canales tiene la tira).

Partes:
 entender(texto) -> None | dict {'accion': ...} (pura, sin red)
 Luces -> hace la orden en un aparato (real = AparatoTuya, en pruebas uno falso); efectos "fiesta" y
 "ritmo" en un hilo con tope de envíos por segundo ("luces_ritmo_max_por_s", 2; esos son saltos a
 propósito, al golpe de la música).
 "Al ritmo" lee tmp\\ritmo.json (ritmo.py, el mismo del baile de la chibi); claudia.py abre ritmo.py mientras el
 modo ritmo está activo y suena música (ritmo_activo()).
Prueba: pruebas\\prueba_luces_pieza.py (aparato falso, sin red).

26-11 (_antes_escenas_luces_20261126, historial "Escenas de las luces de la pieza (26-11)"): escenas, 0 tokens.
 - "modo película"/"luces de película": morado-azul tenue (`luces_pelicula_brillo` 12); "quita el modo película"
 vuelve a como estaban.
 - "modo dormir"/"luces para dormir"/"apaga las luces de a poco": se atenúan en `luces_dormir_min` (10) y se apagan.
 - "despiértame con luz a las 7 [todos los días]": amanecer naranjo -> blanco cálido los `luces_amanecer_min` (10)
 previos (estado en memoria\\luces_pieza.json "amanecer"; vigilante propio; Claudia apagado = no ocurre).
 - 26-11 noche (_antes_luz_despertador_20261126, historial "Luz despertador (26-11)"): LUZ DESPERTADOR automática
 (`luces_despertador` true): el mismo amanecer, `luces_despertador_min` (15) antes de cada alarma de Claude de la
 mañana (memoria\\temporizadores.json, solo lectura) y/o a la hora fija `luces_despertador_hora` ("" = ninguna;
 "todos los días" y la hora fija solo en días hábiles salvo `luces_despertador_finde`). Mientras amanece, la
 sincronía con la pantalla queda en pausa (vuelve al terminar); cualquier orden de luces o apagarlas con la app
 cancela el amanecer. "apaga la luz despertador" / "activa la luz despertador".
 - "luces como la pantalla"/"modo ambiente" [de la pantalla 2]: color de la pantalla (GDI StretchBlt a 48x27 en
 memoria, nunca se guarda una imagen) `luces_pantalla_fps` 5 capturas/s, suavizado, máx. `luces_pantalla_max_por_s`
 (10) envíos/s; se corta sola tras `luces_pantalla_max_h` (4) h o si alguien apagó las luces (revisa cada 60 s).
 - "deja las luces"/"para la sincronización"/cualquier otra orden de luces cancela la escena o el efecto.
 - Automáticas (las llama claudia.py, nunca transmitiendo): `destello()` al ganar en LoL (`luces_lol`), y
 `concentracion(entra)` blanco frío durante el modo concentración (`luces_concentracion`, apagado por defecto).

27-11 (_antes_luces_fluidas_20261127, historial "Luces fluidas (27-11)"): cambios FLUIDOS. Todo cambio de color o
 brillo con las luces prendidas (orden de voz/celular, modos, película, personaje, juego, volver tras un efecto) es un
 fundido de `luces_fundido_s` (1 s; personaje `luces_personaje_transicion_s` 2 s) a `luces_fluido_por_s` (10)
 pasos/s, curva ease-in-out y mezcla OKLCh (sin grises). Amanecer/dormir con pasos de máx. 1 s; pantalla con
 suavizado por tiempo `luces_pantalla_suavizado_s` (0,6) y hasta `luces_pantalla_max_por_s` (10) envíos/s. El aparato
 (v3.5) no tiene fundido propio usable por DP local (DP 28 no aparece; DP 25 es escena en bucle): se hace aquí.
"""
import colorsys
import json
import math
import os
import random
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CLAVES_PATH = os.path.join(BASE, 'claves', 'luces_tuya.json')
ESTADO_PATH = os.path.join(BASE, 'memoria', 'luces_pieza.json')
RITMO_PATH = os.path.join(BASE, 'tmp', 'ritmo.json')
TEMPO_PATH = os.path.join(BASE, 'memoria', 'temporizadores.json')   # 26-11 noche: alarmas de Claude (solo lectura)

FRASE_APAGADO = 'Las luces de la pieza aún no están conectadas.'
FRASE_SIN_LLAVE = ('Las luces de la pieza están activadas, pero me faltan sus datos. Pídele a Claude Code que te '
                   'ayude a conectarlas.')
FRASE_CONECTAR = ('Para conectarlas, abre Claude Code en la carpeta de Claudia y dile: conecta las luces de la pieza. '
                  'Los pasos están en informes, luces de la pieza.')
FRASE_FALLO = 'Uy, no pude hablar con las luces de la pieza. ¿Están enchufadas y con wifi?'
FRASE_SIN_COLOR = 'Tus luces no cambian de color, solo el brillo.'
FRASE_FALTA = 'Dime un color, un brillo o un modo: relajado, lectura o fiesta.'

# ----------------------------------------------------------------- colores (nombre, hex, alias)
COLORES = [
    ('color Claude', '39C5BB', (r'color (?:de )?claude', r'color claude', r'turquesa', r'turquesas', r'turqueza',
                              r'verde agua', r'aguamarina', r'de claude')),
    ('celeste', '7FD4FF', (r'celeste', r'celestes', r'azul cielo', r'azul claro', r'calipso')),
    ('azul', '0030FF', (r'azul', r'azules')),
    ('rojo', 'FF0000', (r'rojo', r'roja', r'rojos', r'rojas', r'colorado', r'coloradas')),
    ('rosado', 'FF3FA0', (r'rosado', r'rosada', r'rosa', r'rosados', r'rosadas', r'rosas', r'fucsia', r'magenta')),
    ('morado', '8A2BE2', (r'morado', r'morada', r'morados', r'moradas', r'violeta', r'violetas', r'purpura', r'lila',
                          r'lilas')),
    ('verde', '00FF00', (r'verde', r'verdes')),
    ('amarillo', 'FFC800', (r'amarillo', r'amarilla', r'amarillos', r'amarillas', r'dorado', r'doradas')),
    ('naranjo', 'FF6400', (r'naranjo', r'naranja', r'naranjas', r'naranjos', r'anaranjado', r'anaranjadas')),
    ('morado de película', '4B2FD9', ()),          # 26-11: solo para el modo película (no se nombra)
]
# blancos: (nombre, temperatura 0 = cálido .. 100 = frío, hex de reemplazo para tiras solo RGB)
BLANCOS = [
    ('blanco cálido', 0, 'FFB46B', (r'blanco calido', r'blanca calida', r'blancas calidas', r'blancos calidos',
                                    r'luz calida', r'luces calidas', r'calidas?', r'amarillent[oa]s?')),
    ('blanco frío', 100, 'DCEBFF', (r'blanco frio', r'blanca fria', r'blancas frias', r'blancos frios', r'luz fria',
                                    r'luces frias', r'frias?')),
    ('blanco', 50, 'FFFFFF', (r'blanco', r'blanca', r'blancas', r'blancos', r'blanco neutro', r'neutr[oa]s?')),
]
_ALIAS = sorted([(a, ('c', n)) for n, _h, al in COLORES for a in al] +
                [(a, ('b', n)) for n, _t, _h, al in BLANCOS for a in al], key=lambda x: -len(x[0]))
_RE_COLOR = re.compile(r'\b(' + '|'.join('(?:%s)' % a for a, _ in _ALIAS) + r')\b')
HEX_DE = {n: h for n, h, _ in COLORES}
BLANCO_DE = {n: (t, h) for n, t, h, _ in BLANCOS}
# fiesta / ritmo: colores vivos que se van turnando
PALETA = ['39C5BB', 'FF3FA0', '8A2BE2', '0030FF', 'FF0000', 'FFC800', '00FF00', 'FF6400', '7FD4FF']

MODOS = {
    # modo: (color o blanco, brillo %, cómo se dice)
    'relajado': ('blanco cálido', 25, 'Listo, luces relajadas.'),
    'lectura': ('blanco frío', 100, 'Listo, luz para leer.'),
    'fiesta': (None, 100, '¡Modo fiesta!'),
}


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = t.replace('%', ' por ciento ')
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()


# ----------------------------------------------------------------- entender frases (pura)
_OBJETO = re.compile(r'\b(luces|luz|leds?|lucecitas|iluminacion|tira (?:led|leds|de luces|de leds?))\b'
                     # 27-11: "prende la lu" (celular, cortada) / "la lus" (mal escrita): solo al final de la frase
                     r'|\b(?:la|las) lu[sz]?\s*$')
# la gráfica, el PC y lo demás tienen su propia función (luces.py = gráfica) o no se manejan
_OTRO_APARATO = re.compile(r'\b(grafica|graficas|tarjeta|gpu|pc|computador|computadora|compu|gabinete|case|'
                           r'ventilador|ventiladores|fans?|teclado|mouse|raton|audifonos|fuente|rgb|monitor|pantalla|'
                           r'celular|telefono|linterna|tele|television|auto|bici|bicicleta|discord|obs)\b')
_NO = re.compile(r'\b(hazme|haz una|haz un|crea|dibuja|grafico|graficos|nocturna|del sol|electrica|cuenta de la luz|'
                 r'boleta|semaforo|youtube|video|a la luz de|dar a luz|dio a luz|luz verde|luz del dia|'
                 r'velocidad de la luz|ano luz|anos luz|se fue la luz|se corto la luz|corte de luz|cortaron la luz|'
                 r'volvio la luz|hay luz|sin luz|cancelar la luz|recibo|'
                 # recordatorios y tareas programadas: "recuérdame apagar las luces a las 7" no es para ahora
                 r'recuerdame|recuerda|recordatorio|avisame|anota|anotame|temporizador|alarma|cada|todos los dias|'
                 r'a las \d+|en \d+ minutos?|en una hora|mas tarde|manana)\b')
_APAGAR = re.compile(r'\b(apaga|apagar|apagame|apagues|apague|apagala|apagalas|apaguen|quita|quitale|saca)\b')
_PRENDER = re.compile(r'\b(prende|prender|prendeme|prendelas|prendela|prendan|enciende|encender|enciendeme|'
                      r'enciendelas|enciendan|vuelve a prender|vuelve a encender|activa)\b')
_RITMO = re.compile(r'\b(al ritmo|con el ritmo|a ritmo|al compas|con la musica|con mi musica|segun la musica|'
                    r'sigan la musica|siga la musica|que bailen|bailen|bailando|modo musica|sincroniza|'
                    r'sincronizalas|sincronizadas)\b')
_QUIETAS = re.compile(r'\b(quietas?|quietitas?|deja(?:n|las)? de (?:bailar|cambiar|moverse|parpadear|saltar)|'
                      r'dejen de (?:bailar|cambiar)|sin efectos?|sin ritmo|no bailen|para el efecto|paren|'
                      r'(?:apaga|quita|para|saca|detén|deten|termina) (?:el |la )?(?:ritmo|efecto|fiesta|modo fiesta|'
                      r'modo musica))\b')
_CONECTAR = re.compile(r'\b(conecta|conectar|conectame|configura|configurar|vincula|vincular|instala|instalar)'
                       r'(?: las| mis| la)? (?:luces|luz|leds?|tira)\b')
_PREGUNTA = re.compile(r'\b(de que color|que color|como estan|estan prendidas|estan encendidas|estan apagadas|'
                       r'a cuanto|que brillo|cuanto brillo|en que modo)\b')
_MODO_RE = [
    ('fiesta', re.compile(r'\b(fiesta|fiestas|carrete|party|disco|discoteca|arcoiris|arco iris|multicolor|'
                          r'todos los colores|de colores)\b')),
    ('relajado', re.compile(r'\b(relajad[oa]s?|relax|relajante|tranquil[oa]s?|suaves?|modo noche|'
                            r'romantic[oa]s?|tenues?)\b')),
    ('lectura', re.compile(r'\b(lectura|para leer|leer|estudiar|para trabajar|modo trabajo|concentracion)\b')),
]
_SUBIR = re.compile(r'\b(sube|subir|subele|subelas|subeles|aumenta|mas fuerte|mas fuertes|mas brillo|mas luz|'
                    r'mas brillantes?|mas claras?|ilumina mas)\b')
_BAJAR = re.compile(r'\b(baja|bajar|bajale|bajalas|bajales|disminuye|atenua|mas tenues?|mas oscur[oa]s?|menos brillo|'
                    r'menos luz|mas suaves?|mas despacito|bajito)\b')
_NUM_PAL = {'diez': 10, 'quince': 15, 'veinte': 20, 'veinticinco': 25, 'treinta': 30, 'cuarenta': 40,
            'cincuenta': 50, 'sesenta': 60, 'setenta': 70, 'setenta y cinco': 75, 'ochenta': 80, 'noventa': 90,
            'cien': 100, 'ciento': 100, 'cinco': 5}
_N = r'(\d{1,3}|setenta y cinco|' + '|'.join(k for k in _NUM_PAL if k != 'setenta y cinco') + r')'
_RE_NUM = re.compile(r'\b(?:al|en|brillo(?: al| a| en)?) ' + _N + r'\b|\b' + _N + r' (?:por ciento|porciento)\b')


def colores_en(n):
    """Primer color o blanco nombrado: ('c', nombre) | ('b', nombre) | None."""
    m = _RE_COLOR.search(n)
    if not m:
        return None
    txt = m.group(1)
    for a, val in _ALIAS:
        if re.fullmatch(a, txt):
            return val
    return None


def _brillo_en(n):
    """Brillo pedido: ('fijo', N) | ('delta', ±N) | None."""
    if re.search(r'\b(al maximo|a full|a tope|al cien|todo el brillo|maximo brillo|brillo maximo)\b', n):
        return ('fijo', 100)
    if re.search(r'\b(al minimo|minimo brillo|brillo minimo|lo mas bajo)\b', n):
        return ('fijo', 1)
    if re.search(r'\b(a la mitad|a medias|medio brillo)\b', n):
        return ('fijo', 50)
    # número: "luces al 50", "brillo 30", "al 70 por ciento" (no "a las 7": eso es una hora)
    m = _RE_NUM.search(n)
    if m:
        v = next(g for g in m.groups() if g)
        num = int(v) if v.isdigit() else _NUM_PAL.get(v)
        if num is not None:
            return ('fijo', max(1, min(100, num)))
    paso = 10 if re.search(r'\b(un poco|un poquito|poquito|levemente)\b', n) else \
        35 if re.search(r'\b(mucho|harto|caleta|bastante)\b', n) else 20
    if _SUBIR.search(n):
        return ('delta', paso)
    if _BAJAR.search(n):
        return ('delta', -paso)
    return None


# ----------------------------------------------------------------- escenas (26-11)
_LUZ = r'(?:luces|luz|leds?|lucecitas)'
_ESC_NO = re.compile(r'\b(recuerdame|recordatorio|anota|anotame|grafica|graficas|tarjeta|gpu|gabinete|tele|'
                     r'television|ventilador|aire)\b')
_ESC_PELI = re.compile(r'\b(?:modo|ambiente) (?:de )?(?:pelicula|peli|cine)\b|'
                       r'\b' + _LUZ + r'\b.{0,25}\b(?:de|para|en modo|modo|como en el|como de) (?:ver (?:una )?)?'
                       r'(?:pelicula|peli|cine)\b')
_ESC_DORMIR = re.compile(r'\bmodo (?:dormir|para dormir|sueno)\b|'
                         r'\b' + _LUZ + r'\b.{0,25}\b(?:para dormir|de dormir|para irme a dormir|para acostarme)\b')
_DE_A_POCO = re.compile(r'\b(?:de a poco|de apoco|poco a poco|despacito|lentamente|suavemente|de a poquito)\b')
_ESC_PANTALLA = re.compile(
    r'\bmodo (?:ambiente|ambilight|ambi light|ambilait|ambilai)\b|\bambilight\b|'
    r'\b' + _LUZ + r'\b.{0,30}\b(?:como|igual que|segun|con|al color de|del color de|sincronizadas? con|siguiendo|'
    r'que sigan|sigan|sigue|siguen) (?:lo que (?:se ve|sale|hay) en )?(?:la |mi |el )?(?:pantalla|monitor)\b|'
    r'\bsincroniz\w* (?:las |mis )?' + _LUZ + r' (?:con|a) (?:la |mi |el )?(?:pantalla|monitor)\b|'
    r'\b' + _LUZ + r' (?:de|con) (?:la |mi )?pantalla\b')
_ESC_PARAR = re.compile(
    r'^(?:deja|dejen|dejame|dejalas)(?: las| mis)? (?:luces|luz)(?: asi| como estan| tranquilas| en paz| ahi)?$|'
    r'^dejalas(?: asi| como estan| tranquilas)?$|'
    r'\b(?:para|paren|deten|termina|quita|quitame|saca|apaga|cancela|corta|sal del)(?: la| el| de la)? '
    r'(?:sincronizacion|modo ambiente|ambilight|modo pelicula|modo cine|modo dormir)\b|'
    r'\bdeja(?:n)? de sincronizar\b|\bya no (?:sincronices|sigan la pantalla)\b|\bdesincroniza\w*\b')
_ESC_AMANECER = re.compile(
    r'\b(?:despiertame|despiertenme|despertarme|despiertes|despiertas|despierta)\b.{0,40}'
    r'\bcon (?:la |las |un |una )?(?:luz|luces|amanecer|lucecita)\b|'
    r'\bamanecer (?:de luces|con luces|con las luces|artificial|de luz)\b|\b' + _LUZ + r' (?:de|como un|como) amanecer\b')
_AM_CANCELA = re.compile(r'\b(?:cancela|quita|quitame|borra|saca|anula|ya no|no me)\b.{0,25}'
                         r'\b(?:amanecer|despiert\w*)\b')
_AM_PREGUNTA = re.compile(r'\b(?:a que hora|cuando|tienes|esta puesto|esta programado)\b')
# 26-11 noche: "luz despertador" (la automática antes de las alarmas)
_DESP = re.compile(r'\b(?:luz|luces|lucecita) (?:de |del |con )?despertador\b|'
                   r'\bdespertador (?:de|con) (?:la |las )?(?:luz|luces)\b')
_DESP_OFF = re.compile(r'\b(?:apaga|apagame|apagala|desactiva|desactivame|quita|quitame|saca|cancela|anula|elimina|'
                       r'deshabilita|no quiero|ya no quiero|sin)\b')
_DESP_ON = re.compile(r'\b(?:activa|activame|prende|enciende|pon|ponme|habilita|reactiva|vuelve a activar|quiero|'
                      r'usa)\b')
_DESP_PREGUNTA = re.compile(r'\b(?:a que hora|cuando|tengo|tienes|esta|estan|como esta|funciona)\b')
_NUM_HORA = {'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
             'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12}
_RE_HORA = re.compile(r'\ba las? (\d{1,2}|' + '|'.join(_NUM_HORA) + r')(?: (?:y )?(\d{1,2})| y (media|cuarto|quince|'
                      r'treinta|cuarenta y cinco))?\b')


# 26-11 tarde: color por personaje (config "luces_color_personaje" = {pj: hex o nombre de color}; manda sobre esto)
# 26-11 noche: colores por juego si config.json no trae "luces_juegos" (el resto de juegos: sincronía con la pantalla)
COLOR_JUEGO = {'League of Legends': ['C8AA6E', '0AC8B9'], 'AION2': ['4B6BFF', '9B4DFF'],
               'VALORANT': ['FF4655', 'ECE8E1'], 'Counter-Strike 2': ['FFA500', '4A90E2'],
               'Age of Empires IV': ['D4AF37', '2E8B3A'], 'AoE2DE': ['D4AF37', '2E8B3A']}
COLOR_PERSONAJE = {'claude': '39C5BB', 'claude': 'E0102F', 'claude': '1FB04A', 'claude': 'C8B4FF',
                   'claude': '7A1040', 'claude': 'FF7A1A', 'claude': 'FFB000'}
NOMBRE_PJ = {'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude', 'claude': 'Claude',
             'claude': 'Claude', 'claude': 'Claude'}
_PJ = r'(?:(?:claude|kazane|casane) )?(claude|claude|claude|claude|claude|shaltear|claude|claude)'     # Claude ya es "color Claude"
_ESC_PJ = re.compile(r'\b(?:luz|luces|color|leds?) (?:de|del personaje de|como|color|al color de|del color de|como la de) '
                     + _PJ + r'\b')
_ESC_PJ_ACTUAL = re.compile(r'\b(?:luz|luces|color) (?:del|de mi) personaje\b')
_ESC_PJ_NO = re.compile(r'\b(?:deja de|dejen de|no|ya no|para de|sin)\b.{0,15}\bcambi\w*\b.{0,30}\bpersonajes?\b|'
                        r'\b(?:luz|luces)\b.{0,20}\bsin (?:el |los )?personajes?\b')
_ESC_PJ_SI = re.compile(r'\bcambi\w* (?:la luz|las luces|el color)\b.{0,20}\b(?:con|segun|por|de) (?:el |cada |los )?'
                        r'personajes?\b|\b(?:luz|luces)\b.{0,15}\b(?:sigan|siga|segun|con) (?:al |el |cada |los )?'
                        r'personajes?\b')


def hora_en(n):
    """(h, m) de "a las 7", "a las 7 30", "a las siete y media", "a las 8 de la tarde" | None."""
    m = _RE_HORA.search(n)
    if not m:
        return None
    h = int(m.group(1)) if m.group(1).isdigit() else _NUM_HORA[m.group(1)]
    mi = int(m.group(2)) if m.group(2) else {'media': 30, 'treinta': 30, 'cuarto': 15, 'quince': 15,
                                             'cuarenta y cinco': 45}.get(m.group(3) or '', 0)
    if h > 23 or mi > 59:
        return None
    if h < 12 and re.search(r'\b(de la tarde|de la noche|pm|p m)\b', n):
        h += 12
    return h, mi


def _monitor_en(n):
    if re.search(r'\b(?:pantalla|monitor) (?:2|dos|secundaria|segunda|de la derecha|de al lado|chica)\b|'
                 r'\b(?:segunda|otra) (?:pantalla|monitor)\b', n):
        return 2
    if re.search(r'\b(?:pantalla|monitor) (?:1|uno|principal|grande)\b|\bprimera pantalla\b', n):
        return 1
    return None


def _escena(n):
    """Escenas y su cancelación (26-11). None si no es una."""
    if _ESC_NO.search(n):
        return None
    if _ESC_PJ_NO.search(n):
        return {'accion': 'personaje_auto', 'activar': False}
    if _ESC_PJ_SI.search(n):
        return {'accion': 'personaje_auto', 'activar': True}
    m = _ESC_PJ.search(n)
    if m:
        pj = {'claude': 'claude', 'shaltear': 'claude'}.get(m.group(1), m.group(1))
        return {'accion': 'personaje', 'pj': pj}
    if _ESC_PJ_ACTUAL.search(n):
        return {'accion': 'personaje', 'pj': None}
    if _DESP.search(n):                                   # 26-11 noche: luz despertador
        hora = hora_en(n)
        if _DESP_OFF.search(n):
            return {'accion': 'despertador', 'activar': False}
        if hora:
            return {'accion': 'amanecer', 'hora': hora,
                    'diario': bool(re.search(r'\b(todos los dias|cada dia|cada manana|todas las mananas|siempre|'
                                             r'de lunes a viernes)\b', n))}
        if _DESP_PREGUNTA.match(n) or (_DESP_PREGUNTA.search(n) and not _DESP_ON.search(n)):
            return {'accion': 'amanecer_estado'}
        return {'accion': 'despertador', 'activar': True}
    if _AM_CANCELA.search(n) and re.search(r'\bamanecer\b|\bdespiert\w* con (?:la |las )?(?:luz|luces)\b', n):
        return {'accion': 'amanecer_cancelar'}
    if _ESC_AMANECER.search(n) or (re.search(r'\bamanecer\b', n) and re.search(r'\b(despiert\w*|' + _LUZ + r')\b', n)):
        if _AM_CANCELA.search(n):
            return {'accion': 'amanecer_cancelar'}
        hora = hora_en(n)
        if not hora and _AM_PREGUNTA.search(n):
            return {'accion': 'amanecer_estado'}
        return {'accion': 'amanecer', 'hora': hora,
                'diario': bool(re.search(r'\b(todos los dias|cada dia|cada manana|todas las mananas|siempre|'
                                         r'de lunes a viernes)\b', n))}
    if _ESC_PARAR.search(n):
        return {'accion': 'quietas'}
    if _ESC_PANTALLA.search(n) and not re.search(r'\b(apaga|apagar|apagame)\b', n):
        return {'accion': 'pantalla', 'monitor': _monitor_en(n)}
    if _ESC_PELI.search(n):
        return {'accion': 'pelicula'}
    if _ESC_DORMIR.search(n) or (re.search(r'\b' + _LUZ + r'\b', n) and re.search(r'\bapag\w*\b', n)
                                 and _DE_A_POCO.search(n)):
        return {'accion': 'dormir'}
    return None


def entender(texto):
    """None si no es de las luces de la pieza. Si no, dict con 'accion':
 prender | apagar | color (+ 'color' ('c'|'b', nombre), opcional 'brillo') | brillo (+ 'brillo' (tipo, N)) |
 modo (+ 'modo') | ritmo | quietas | conectar | estado | falta |
 26-11: pelicula | dormir | pantalla (+ 'monitor') | amanecer (+ 'hora' (h, m) | None, 'diario') |
 amanecer_cancelar | amanecer_estado | despertador (+ 'activar' bool: luz despertador automática)."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ey|hola) )?(?:claude|claudio|claudia|claude|claude)\b ?', '', n).strip()
    if not n or len(n.split()) > 16:
        return None
    esc = _escena(n)
    if esc:
        return esc
    if len(n.split()) > 14:
        return None
    if not _OBJETO.search(n):
        return None
    if _OTRO_APARATO.search(n) and not re.search(r'\b(pieza|habitacion|cuarto|dormitorio|pieza mia)\b', n):
        return None
    if _NO.search(n):
        return None
    if _CONECTAR.search(n):
        return {'accion': 'conectar'}
    color = colores_en(n)
    brillo = _brillo_en(n)
    if _QUIETAS.search(n) and not color:
        return {'accion': 'quietas'}
    if _RITMO.search(n) and not re.search(r'\b(no|nunca)\b', n):
        return {'accion': 'ritmo'}
    if _PREGUNTA.search(n) and not color and not (brillo and brillo[0] == 'fijo'):
        return {'accion': 'estado'}
    if _APAGAR.search(n) and not color and not brillo:
        return {'accion': 'apagar'}
    modo = next((m for m, r in _MODO_RE if r.search(n)), None)
    # "más suaves" / "más tenue" = bajar el brillo, no el modo relajado
    if modo == 'relajado' and brillo and brillo[0] == 'delta':
        modo = None
    if modo and not color:
        return {'accion': 'modo', 'modo': modo}
    if color:
        o = {'accion': 'color', 'color': color}
        if brillo and brillo[0] == 'fijo':
            o['brillo'] = brillo
        return o
    if brillo:
        return {'accion': 'brillo', 'brillo': brillo}
    if _PRENDER.search(n):
        return {'accion': 'prender'}
    if re.search(r'\b(pon|ponle|ponme|cambia|cambiale|cambiame|deja|dejalas|colorea)\b', n) and \
            re.search(r'\b(luces|leds?|tira)\b', n):
        return {'accion': 'falta'}
    return None


# ----------------------------------------------------------------- datos del aparato
def leer_claves(ruta=CLAVES_PATH):
    import secretos                  # 25-11: cifrado con DPAPI (luces_tuya.json.dpapi) o en claro
    try:
        d = secretos.leer_json(ruta)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_claves(datos, ruta=CLAVES_PATH):
    import secretos
    secretos.escribir_json(ruta, {k: str(datos.get(k) or '') for k in ('id', 'ip', 'local_key', 'version')}, indent=2)


def datos_aparato(cfg, ruta=CLAVES_PATH):
    """id, ip, version de config (si no están vacíos) + todo lo de claves\\luces_tuya.json. local_key SOLO de claves."""
    d = dict(leer_claves(ruta))
    disp = cfg.get('luces_dispositivo') or {}
    if isinstance(disp, dict):
        for k in ('id', 'ip', 'version'):
            if disp.get(k):
                d[k] = str(disp[k])
    return d


def hex_a_hsv(h):
    r, g, b = (int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return colorsys.rgb_to_hsv(r, g, b)


class AparatoTuya:
    """El controlador de verdad (tinytuya). Cada método lanza RuntimeError si el aparato contesta con error."""

    def __init__(self, datos, cfg):
        import tinytuya
        ip = datos.get('ip') or 'Auto'
        self.d = tinytuya.BulbDevice(datos['id'], ip, datos['local_key'],
                                     version=float(datos.get('version') or 3.3), connection_timeout=3)
        self.d.set_socketTimeout(3)
        self.d.set_socketRetryLimit(1)
        mapping = cfg.get('luces_dps') or {}
        self.d.set_bulb_type(str(cfg.get('luces_formato') or 'B').upper(), mapping if isinstance(mapping, dict)
                             else None)
        self.ip = getattr(self.d, 'address', ip)

    def _ok(self, r):
        if isinstance(r, dict) and r.get('Error'):
            raise RuntimeError(str(r.get('Error'))[:80])
        return r

    def persistente(self, si):
        self.d.set_socketPersistent(bool(si))

    def prender(self):
        return self._ok(self.d.turn_on())

    def apagar(self):
        return self._ok(self.d.turn_off())

    def color(self, h, s, v, rapido=False):
        return self._ok(self.d.set_hsv(h, s, max(0.01, v), nowait=rapido))

    def blanco(self, brillo, temp, rapido=False):
        return self._ok(self.d.set_white_percentage(max(1, brillo), temp, nowait=rapido))

    def estado(self):
        return self._ok(self.d.status())

    def encendida(self):
        """26-11: True/False según el aparato (None si no se sabe). Cierra el socket persistente para no mezclar
 respuestas viejas de los envíos rápidos y lo vuelve a dejar como estaba."""
        persist = bool(getattr(self.d, 'socketPersistent', False))
        self.d.set_socketPersistent(False)
        try:
            r = self.d.status()
        finally:
            if persist:
                self.d.set_socketPersistent(True)
        dps = (r or {}).get('dps') if isinstance(r, dict) else None
        sw = str((getattr(self.d, 'dpset', {}) or {}).get('switch') or '20')
        if isinstance(dps, dict) and sw in dps:
            return bool(dps[sw])
        return None


# ----------------------------------------------------------------- color de la pantalla (26-11, "modo ambiente")
def analizar_pixeles(rgb):
    """rgb: arreglo numpy (N, 3) 0-255. Devuelve ((r, g, b) | None, luminancia 0-1). Ignora los casi negros y los
 blancos/grises claros; pesa más los colores vivos (así sale el color "dominante" y no un gris promedio)."""
    import numpy as np
    a = np.asarray(rgb, dtype=np.float32).reshape(-1, 3)
    if not len(a):
        return None, 0.0
    lum = float((a @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)).mean() / 255.0)
    mx = a.max(axis=1)
    mn = a.min(axis=1)
    sat = (mx - mn) / np.maximum(mx, 1.0)
    keep = (mx > 40) & ~((mn > 200) & (sat < 0.15)) & (sat > 0.08)
    if keep.sum() < max(3, int(0.03 * len(a))):
        return None, lum
    w = (sat[keep] + 0.15) ** 2 * (mx[keep] / 255.0)
    c = (a[keep] * w[:, None]).sum(axis=0) / max(float(w.sum()), 1e-6)
    return (float(c[0]), float(c[1]), float(c[2])), lum


def _dpi_hilo():
    """Este hilo pasa a "per monitor v2" (coordenadas reales de pantalla). Devuelve el contexto anterior."""
    import ctypes
    try:
        f = ctypes.windll.user32.SetThreadDpiAwarenessContext
        f.restype = ctypes.c_void_p
        f.argtypes = [ctypes.c_void_p]
        return f(ctypes.c_void_p(-4))
    except Exception:
        return None


def _dpi_volver(previo):
    import ctypes
    if previo:
        try:
            ctypes.windll.user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(previo))
        except Exception:
            pass


def monitores():
    """[(x, y, ancho, alto)] con la principal primero y el resto de izquierda a derecha."""
    import ctypes
    from ctypes import wintypes as w
    previo = _dpi_hilo()
    lista = []
    try:
        class MI(ctypes.Structure):
            _fields_ = [('cbSize', w.DWORD), ('rcMonitor', w.RECT), ('rcWork', w.RECT), ('dwFlags', w.DWORD)]
        Proc = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(w.RECT),
                                  ctypes.c_void_p)
        u = ctypes.windll.user32
        u.GetMonitorInfoW.argtypes = [ctypes.c_void_p, ctypes.POINTER(MI)]

        def cada(hmon, _hdc, _r, _p):
            mi = MI()
            mi.cbSize = ctypes.sizeof(MI)
            if u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcMonitor
                lista.append((bool(mi.dwFlags & 1), r.left, r.top, r.right - r.left, r.bottom - r.top))
            return 1
        u.EnumDisplayMonitors.argtypes = [ctypes.c_void_p, ctypes.c_void_p, Proc, ctypes.c_void_p]
        u.EnumDisplayMonitors(None, None, Proc(cada), None)
    finally:
        _dpi_volver(previo)
    lista.sort(key=lambda m: (not m[0], m[1]))
    return [m[1:] for m in lista]


class CapturaPantalla:
    """Color de una pantalla con GDI: StretchBlt de la pantalla a un mapa de 48x27 en memoria (nada en disco).
 Crearla y usarla en el MISMO hilo. color() -> ((r, g, b) | None, luminancia)."""
    W, H = 48, 27

    def __init__(self, monitor=1):
        import ctypes
        from ctypes import wintypes as w
        self.ct = ctypes
        _dpi_hilo()
        mons = monitores()
        if not mons:
            raise RuntimeError('sin pantallas')
        self.rect = mons[min(max(int(monitor or 1), 1), len(mons)) - 1]
        u, g = ctypes.windll.user32, ctypes.windll.gdi32
        self.u, self.g = u, g
        vp = ctypes.c_void_p
        u.GetDC.restype = vp
        u.GetDC.argtypes = [vp]
        u.ReleaseDC.argtypes = [vp, vp]
        g.CreateCompatibleDC.restype = vp
        g.CreateCompatibleDC.argtypes = [vp]
        g.CreateCompatibleBitmap.restype = vp
        g.CreateCompatibleBitmap.argtypes = [vp, ctypes.c_int, ctypes.c_int]
        g.SelectObject.restype = vp
        g.SelectObject.argtypes = [vp, vp]
        g.SetStretchBltMode.argtypes = [vp, ctypes.c_int]
        g.StretchBlt.argtypes = [vp] + [ctypes.c_int] * 4 + [vp] + [ctypes.c_int] * 4 + [w.DWORD]
        g.GetDIBits.argtypes = [vp, vp, w.UINT, w.UINT, vp, vp, w.UINT]
        g.DeleteObject.argtypes = [vp]
        g.DeleteDC.argtypes = [vp]

        class BIH(ctypes.Structure):
            _fields_ = [('biSize', w.DWORD), ('biWidth', ctypes.c_long), ('biHeight', ctypes.c_long),
                        ('biPlanes', w.WORD), ('biBitCount', w.WORD), ('biCompression', w.DWORD),
                        ('biSizeImage', w.DWORD), ('biXPelsPerMeter', ctypes.c_long),
                        ('biYPelsPerMeter', ctypes.c_long), ('biClrUsed', w.DWORD), ('biClrImportant', w.DWORD)]
        self.bih = BIH(ctypes.sizeof(BIH), self.W, -self.H, 1, 32, 0, 0, 0, 0, 0, 0)
        self.hdc = u.GetDC(None)
        self.mdc = g.CreateCompatibleDC(self.hdc)
        self.bmp = g.CreateCompatibleBitmap(self.hdc, self.W, self.H)
        self.viejo = g.SelectObject(self.mdc, self.bmp)
        g.SetStretchBltMode(self.mdc, 4)          # HALFTONE: promedia (el resultado ya es un color "resumido")
        self.buf = ctypes.create_string_buffer(self.W * self.H * 4)

    def color(self):
        import numpy as np
        x, y, ancho, alto = self.rect
        if not self.g.StretchBlt(self.mdc, 0, 0, self.W, self.H, self.hdc, x, y, ancho, alto, 0x00CC0020):
            return None, 0.0
        self.g.SelectObject(self.mdc, self.viejo)        # GetDIBits pide el mapa fuera del DC
        n = self.g.GetDIBits(self.mdc, self.bmp, 0, self.H, self.buf, self.ct.byref(self.bih), 0)
        self.g.SelectObject(self.mdc, self.bmp)
        if not n:
            return None, 0.0
        px = np.frombuffer(self.buf.raw, dtype=np.uint8).reshape(-1, 4)[:, 2::-1]   # BGRA -> RGB
        return analizar_pixeles(px)

    def cerrar(self):
        try:
            self.g.SelectObject(self.mdc, self.viejo)
            self.g.DeleteObject(self.bmp)
            self.g.DeleteDC(self.mdc)
            self.u.ReleaseDC(None, self.hdc)
        except Exception:
            pass


def _mezclar(h1, h2, f):
    """Color entre dos hex (f 0..1) -> (r, g, b) 0-1."""
    a = [int(h1[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    b = [int(h2[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    return tuple(x + (y - x) * f for x, y in zip(a, b))


# 27-11 (luces fluidas): mezcla en OKLCh (luz, intensidad y tono por el camino corto): de rojo a azul pasa por
# morado y no por un gris sucio como la mezcla RGB directa. El brillo va aparte (V del aparato).
def _rgb_de(c):
    """hex 'RRGGBB' o (h, s) 0-1 -> (r, g, b) 0-1 a todo brillo."""
    if isinstance(c, str):
        return tuple(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    return colorsys.hsv_to_rgb(c[0], c[1], 1.0)


def _a_oklab(rgb):
    lin = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in rgb]
    r, g, b = lin
    l_ = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3.0)
    m_ = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3.0)
    s_ = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3.0)
    return (0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_,
            1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_,
            0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_)


def _de_oklab(lab):
    L, a, b = lab
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    lin = (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l - 0.7034186147 * m + 1.7076926751 * s)
    lin = [max(0.0, min(1.0, x)) for x in lin]
    return tuple(12.92 * x if x <= 0.0031308 else 1.055 * x ** (1 / 2.4) - 0.055 for x in lin)


def _mezclar_hs(c1, c2, f):
    """Color entre c1 y c2 (hex o (h, s)), f 0..1, mezclado en OKLCh -> (h, s) 0-1 para el aparato."""
    f = max(0.0, min(1.0, f))
    L1, a1, b1 = _a_oklab(_rgb_de(c1))
    L2, a2, b2 = _a_oklab(_rgb_de(c2))
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    t1, t2 = math.atan2(b1, a1), math.atan2(b2, a2)
    if C1 < 0.02:                       # casi blanco: sin tono propio, toma el del otro
        t1 = t2
    if C2 < 0.02:
        t2 = t1
    d = (t2 - t1 + math.pi) % (2 * math.pi) - math.pi      # tono por el camino corto
    L, C, t = L1 + (L2 - L1) * f, C1 + (C2 - C1) * f, t1 + d * f
    h, s, _v = colorsys.rgb_to_hsv(*_de_oklab((L, C * math.cos(t), C * math.sin(t))))
    return h, s


def _suave(f):
    """Curva ease-in-out (parte y llega despacito)."""
    f = max(0.0, min(1.0, f))
    return f * f * (3 - 2 * f)


AMANECER_DE, AMANECER_A = 'FF3A00', 'FFB46B'     # naranjo intenso -> blanco cálido


class Luces:
    """Hace las órdenes de entender(). cfg = función que devuelve el config actual (dict)."""

    def __init__(self, cfg, log=None, aparato=None, estado_path=ESTADO_PATH, ritmo_path=RITMO_PATH,
                 claves_path=CLAVES_PATH, guardar_ip=None, captura=None, reloj=time.time):
        self.captura = captura or CapturaPantalla       # 26-11: fábrica (monitor) -> objeto con color()/cerrar()
        self.reloj = reloj
        self.escena = ''             # 26-11: '' | 'pelicula' | 'concentracion' (con foto para volver)
        self._foto = None
        self._monitor = 1
        self._am_fin = 0.0           # hora (epoch) en que el amanecer debe quedar completo
        self._destello_antes = ''
        self._destello_s = 5.0
        self._hilo_am = None
        self._parar_am = threading.Event()
        self.revisar_cada_s = 60.0
        # 26-11 noche (luz despertador): alarmas de Claude (claudia.py pone TEMPO_PATH; None = sin alarmas, pruebas),
        # permiso para lo automático (claudia.py: sin transmitir) y lo que el amanecer dejó en pausa ('pantalla')
        self.alarmas_path = None
        self.permitir_auto = None
        self.guardar_cfg = None
        self._am_reanudar = ''
        self._hilo_usuario = None
        self.t_usuario = 0.0        # 26-11 tarde: última orden del usuario (el color por personaje la respeta)
        self._trans = None           # 27-11: dict de la transición suave (desde, hasta, dur, estado al terminar)
        self._ult = None             # 27-11: último (h, s, v) mandado (de ahí parte el fundido siguiente)
        self._fallos = 0             # 27-11: pasos fallidos seguidos de los cambios suaves
        self.cfg = cfg
        self.log = log or (lambda *a: None)
        self._aparato = aparato
        self.estado_path = estado_path
        self.ritmo_path = ritmo_path
        self.claves_path = claves_path
        self.guardar_ip = guardar_ip
        self.lock = threading.RLock()
        self._efecto = None          # hilo del efecto (fiesta / ritmo)
        self._parar = threading.Event()
        self.efecto = ''             # '' | 'fiesta' | 'ritmo' | 26-11: 'pantalla' | 'dormir' | 'amanecer' | 'destello'
        self.envios = []             # horas de los envíos del efecto (para la prueba del tope)
        self.estado = self._leer_estado()

    # ------------------------------------------------- estado local (memoria\luces_pieza.json)
    def _leer_estado(self):
        try:
            with open(self.estado_path, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        return {'prendida': None, 'tipo': 'color', 'color': 'color Claude', 'brillo': 80, 'temp': 50}

    def _guardar_estado(self):
        # 26-11 noche (revisión, _antes_revision_noche_20261126): con archivo_seguro (temporal + reemplazo: nunca queda
        # a medias si dos hilos guardan a la vez) y sobre una COPIA del estado (otro hilo lo puede estar cambiando).
        # Sin tomar self.lock: el hilo del efecto guarda al terminar mientras quien lo para espera con el candado.
        try:
            os.makedirs(os.path.dirname(self.estado_path), exist_ok=True)
            datos = None
            for _ in range(3):
                try:
                    datos = json.loads(json.dumps(self.estado, ensure_ascii=False))
                    break
                except RuntimeError:             # "dictionary changed size during iteration": otra vuelta
                    time.sleep(0.01)
            if datos is None:
                return
            try:
                import archivo_seguro
                archivo_seguro.escribir_json(self.estado_path, datos, indent=1)
            except ImportError:
                with open(self.estado_path, 'w', encoding='utf-8') as f:
                    json.dump(datos, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    # ------------------------------------------------- disponibilidad
    def tipo_tira(self):
        t = str(self.cfg().get('luces_tipo') or 'rgb').lower()
        return t if t in ('rgb', 'rgbw', 'rgbcw', 'cct', 'mono') else 'rgb'

    def con_color(self):
        return self.tipo_tira() in ('rgb', 'rgbw', 'rgbcw')

    def con_blanco(self):
        return self.tipo_tira() in ('rgbw', 'rgbcw', 'cct', 'mono')

    def listo(self):
        """'' si se puede usar; si no, la frase que dice Claude."""
        if not self.cfg().get('luces'):
            return FRASE_APAGADO
        if self._aparato is not None:
            return ''
        d = datos_aparato(self.cfg(), self.claves_path)
        if not d.get('id') or not d.get('local_key'):
            return FRASE_SIN_LLAVE
        return ''

    def aparato(self):
        if self._aparato is None:
            d = datos_aparato(self.cfg(), self.claves_path)
            self._aparato = AparatoTuya(d, self.cfg())
            ip_antes = d.get('ip') or ''
            ip = getattr(self._aparato, 'ip', '') or ''
            if ip and ip != 'Auto' and ip != ip_antes and self.guardar_ip:
                try:
                    self.guardar_ip(ip)
                except Exception:
                    pass
        return self._aparato

    def _olvidar_aparato(self):
        """Tras un error de red con el aparato de verdad: la próxima vez se vuelve a conectar (y a buscar la IP)."""
        if isinstance(self._aparato, AparatoTuya):
            self._aparato = None

    # ------------------------------------------------- aplicar
    def _poner_color(self, nombre, brillo, rapido=False, prender=False, suave=False, desde=None):
        """nombre de COLORES o BLANCOS. Devuelve '' o la frase de por qué no.
 26-11: prender=True (órdenes del usuario) manda antes "prender": probado con el aparato real, cambiar el color
 con las luces apagadas NO las prende (y el estado guardado puede estar viejo si las apagaron con la app).
 27-11 (luces fluidas): suave=True con las luces ya prendidas = fundido de `luces_fundido_s` desde el color
 actual (o `desde` (h, s, v)) en el hilo del efecto; apagadas o `luces_fundido_s` 0 = de una."""
        ap = self.aparato()
        b = max(1, min(100, int(brillo)))
        if nombre in BLANCO_DE:
            temp, hx = BLANCO_DE[nombre]
            if self.con_blanco():
                if prender:
                    ap.prender()
                ap.blanco(b, temp, rapido=rapido)
                self._ult = None
                self.estado.update(tipo='blanco', color=nombre, brillo=b, temp=temp)
                return ''
            h, s, _v = hex_a_hsv(hx)
        else:
            if not self.con_color():
                return FRASE_SIN_COLOR
            h, s, _v = hex_a_hsv(HEX_DE.get(nombre) or nombre)
        if prender:
            ap.prender()
        if suave and not rapido and self._fundido_s() > 0 and self.estado.get('prendida') is True:
            desde = desde or self._origen()
            self.estado.update(tipo='color', color=nombre, brillo=b)
            self._fundir(h, s, b / 100.0, desde=desde)
            return ''
        self._color(h, s, b / 100.0, rapido=rapido)
        self.estado.update(tipo='color', color=nombre, brillo=b)
        return ''

    def _reponer(self, prender=False, suave=False, desde=None):
        """Vuelve a poner el color/blanco guardado (tras parar un efecto o al cambiar el brillo)."""
        nombre = self.estado.get('color') or 'color Claude'
        if not self.con_color() and nombre not in BLANCO_DE:
            nombre = 'blanco'                    # tira de un color o CCT: solo blancos
        return self._poner_color(nombre, self.estado.get('brillo') or 80, prender=prender, suave=suave, desde=desde)

    # ------------------------------------------------- 27-11: cambios fluidos (historial "Luces fluidas (27-11)")
    def _intervalo_fluido(self):
        """Segundos entre envíos de los cambios suaves: `luces_fluido_por_s` (10; medido con el aparato real el 27-11:
 20/s con socket persistente sin errores, ~50 ms ida y vuelta)."""
        return 1.0 / self._cfg_num('luces_fluido_por_s', 10, 1, 20)

    def _fundido_s(self):
        return self._cfg_num('luces_fundido_s', 1.0, 0, 10)

    def _color(self, h, s, v, rapido=False):
        """Manda un color y lo recuerda (el próximo fundido parte de aquí)."""
        v = max(0.01, min(1.0, v))
        self.aparato().color(h, s, v, rapido=rapido)
        self._ult = (h, s, v)

    def _origen(self):
        """(h, s, v) que tienen ahora: lo último mandado o, si no se sabe, el color y brillo guardados."""
        if self._ult is not None and self.estado.get('prendida') is True:
            return self._ult
        h, s, _v = hex_a_hsv(self._hex_actual())
        return (h, s, max(0.01, (self.estado.get('brillo') or 80) / 100.0))

    def _fundir(self, h, s, v, desde=None, dur=None, estado_fin=None):
        """Fundido suave al color (h, s, v) en el hilo del efecto ('transicion')."""
        self._trans = {'desde': desde or self._origen(), 'hasta': (h, s, v), 'dur': dur, 'estado': estado_fin}
        self.empezar_efecto('transicion')

    def _mandar(self, h, s, v, parar=None, final=False):
        """Un paso de un cambio suave (dentro del candado, mirando `parar`). Un paso intermedio que falla se salta
 (y se reconecta); el paso final se reintenta 3 veces. 6 fallas seguidas = error (corta el efecto).
 Devuelve False si lo pararon."""
        for intento in range(3 if final else 1):
            with self.lock:
                if parar is not None and parar.is_set():
                    return False
                try:
                    self._color(h, s, v, rapido=not final)
                    self.envios.append(time.time())
                    del self.envios[:-200]
                    self._fallos = 0
                    return True
                except Exception as e:
                    self._fallos += 1
                    self.log('Luces de la pieza: falló un paso del cambio suave (%s)' % str(e)[:60])
                    self._olvidar_aparato()
                    if self._fallos >= 6:
                        raise
            if parar is not None and parar.wait(0.3):
                return False
            try:
                self.aparato().persistente(True)
            except Exception:
                pass
        if final:
            raise RuntimeError('el aparato no tomó el color final')
        return True

    def hacer(self, orden):
        """Hace la orden (puede tardar 1-3 s: llamarla en un hilo). Devuelve la frase corta de Claude."""
        acc = (orden or {}).get('accion')
        if acc == 'conectar':
            return FRASE_CONECTAR
        if acc == 'falta':
            return FRASE_FALTA
        no = self.listo()
        if no:
            return no
        if acc not in ('estado', 'amanecer', 'amanecer_cancelar', 'amanecer_estado', 'personaje_auto', 'despertador'):
            self.t_usuario = time.time()
            if self.efecto == 'amanecer':          # 26-11 noche: el usuario tocó las luces = se acaba el amanecer
                self._am_reanudar = ''
                self.log('Luces de la pieza: amanecer cancelado (el usuario cambió las luces: %s)' % acc)
        try:
            with self.lock:
                self._hilo_usuario = threading.get_ident()
                try:
                    return self._hacer(orden, acc)
                finally:
                    self._hilo_usuario = None
        except Exception as e:
            self.log('Luces de la pieza: falló %s (%s)' % (acc, type(e).__name__ + ': ' + str(e)[:80]))
            self._olvidar_aparato()
            return FRASE_FALLO
        finally:
            self._guardar_estado()

    def _hacer(self, orden, acc):
        if acc == 'estado':
            return self.texto_estado()
        # 26-11: el amanecer se programa sin tocar cómo están ahora
        if acc == 'amanecer':
            if not orden.get('hora'):
                return '¿A qué hora te despierto? Dime, por ejemplo: despiértame con luz a las 7.'
            return self.programar_amanecer(orden['hora'], orden.get('diario'))
        if acc == 'amanecer_cancelar':
            am = self.estado.pop('amanecer', None)
            if not self._despertador_vigila():     # 26-11 noche: con la luz despertador el vigilante sigue
                self._parar_am.set()
            if self.efecto == 'amanecer':
                self._am_reanudar = ''
                self.parar_efecto()
                return 'Listo, paré el amanecer: dejo las luces así.'
            return 'Listo, ya no te despierto con luz.' if am else 'No tenía ningún despertar con luz.'
        if acc == 'despertador':                   # 26-11 noche: "apaga / activa la luz despertador"
            return self._despertador_onoff(bool(orden.get('activar')))
        if acc == 'amanecer_estado':
            am = self.estado.get('amanecer')
            if not am:
                prox = self.proximo_despertador()
                if prox:
                    return 'Te despierto con luz %s a las %s%s.' % (
                        _dia_de(prox[0], self.reloj()), _hora_txt(prox[0]),
                        ', con tu alarma' if prox[1] == 'alarma' else '')
                if not self._cfg_si('luces_despertador', True):
                    return ('La luz despertador está apagada. Para usarla di: activa la luz despertador, o '
                            'despiértame con luz a las 7.')
                return ('No tengo ningún despertar con luz. Para uno di: despiértame con luz a las 7; y si pones '
                        'una alarma de mañana, te despierto con luz antes.')
            return 'Te despierto con luz %s a las %s.' % (self._txt_diario() if am.get('diario') else
                                                           _dia_de(am['a'], self.reloj()), _hora_txt(am['a']))
        if acc == 'personaje':
            if not self.con_color():
                return FRASE_SIN_COLOR
            pj = orden.get('pj') or 'claude'
            self.escena, self._foto = '', None
            self.aparato().prender()            # 26-11: el color solo no las prende
            self.estado['prendida'] = True
            self.transicion(self.color_de(pj), 'color de %s' % NOMBRE_PJ.get(pj, pj.capitalize()))
            return 'Listo, luces de %s.' % NOMBRE_PJ.get(pj, pj.capitalize())
        if acc == 'quietas':
            if self.efecto in ('dormir', 'amanecer'):
                self.parar_efecto()
                return 'Listo, dejo las luces así.'
            if self.efecto:
                cual = self.efecto
                self.parar_efecto()
                self._reponer(suave=True)
                return 'Listo, ya no siguen la pantalla.' if cual == 'pantalla' else 'Listo, las dejo quietas.'
            if self.escena and self._foto:
                foto, self._foto, self.escena = self._foto, None, ''
                self._volver(foto)
                return 'Listo, luces como antes.'
            return 'Ya están quietas.'
        # una orden del usuario termina la escena (película / concentración); el modo película recuerda lo de antes
        foto = self._foto if (self.escena and self._foto) else self._foto_actual()
        self.escena, self._foto = '', None
        if acc == 'pantalla':
            if not self.con_color():
                return FRASE_SIN_COLOR
            try:
                n_mon = len(monitores())
            except Exception:
                n_mon = 1
            mon = int(orden.get('monitor') or self.cfg().get('luces_pantalla_monitor') or 1)
            if mon > max(1, n_mon):
                return 'No encuentro la pantalla %d.' % mon
            self._monitor = mon
            self.aparato().prender()
            self.estado['prendida'] = True
            self.empezar_efecto('pantalla')
            return ('Listo, las luces siguen los colores de la pantalla%s. Para pararlas di: deja las luces.'
                    % (' %d' % mon if orden.get('monitor') else ''))
        if acc in ('ritmo', 'fiesta') or (acc == 'modo' and orden.get('modo') == 'fiesta'):
            cual = 'ritmo' if acc == 'ritmo' else 'fiesta'
            if not self.con_color():
                return FRASE_SIN_COLOR
            self.aparato().prender()
            self.estado['prendida'] = True
            self.empezar_efecto(cual)
            return ('¡Listo, las luces bailan con la música!' if cual == 'ritmo' else MODOS['fiesta'][2])
        # cualquier otra orden corta el efecto
        self.parar_efecto()
        if acc == 'pelicula':
            nombre = 'morado de película' if self.con_color() else 'blanco cálido'
            no = self._poner_color(nombre, self._cfg_num('luces_pelicula_brillo', 12, 1, 100), prender=True,
                                   suave=True)
            if no:
                return no
            self.estado['prendida'] = True
            self.escena, self._foto = 'pelicula', foto
            return 'Listo, luces de película. Para volver a como estaban di: quita el modo película.'
        if acc == 'dormir':
            if self.estado.get('prendida') is False:
                return 'Las luces ya están apagadas.'
            minutos = self._cfg_num('luces_dormir_min', 10, 1, 120)
            self.empezar_efecto('dormir')
            return ('Listo, voy bajando las luces de a poco y en %d minutos se apagan. Para dejarlas así di: deja '
                    'las luces.' % minutos)
        if acc == 'apagar':
            self.aparato().apagar()
            self.estado['prendida'] = False
            return 'Luces apagadas.'
        if acc == 'prender':
            self.aparato().prender()
            self.estado['prendida'] = True
            return 'Luces prendidas.'
        if acc == 'modo':
            nombre, brillo, frase = MODOS[orden['modo']]
            no = self._poner_color(nombre, brillo, prender=True, suave=True)
            if no:
                return no
            self.estado['prendida'] = True
            return frase
        if acc == 'color':
            tipo, nombre = orden['color']
            br = orden.get('brillo')
            brillo = br[1] if br else (self.estado.get('brillo') or 80)
            if self.estado.get('prendida') is False and not br:
                brillo = max(brillo, 30)
            no = self._poner_color(nombre, brillo, prender=True, suave=True)
            if no:
                return no
            self.estado['prendida'] = True
            # 26-11 (revisión de código): decía `dicho` (no existía): la luz cambiaba pero salía "falló" y olvidaba el aparato
            return 'Luces %s%s.' % (nombre if nombre.startswith(('color', 'blanco')) else _plural(nombre),
                                    (' al %d %%' % brillo) if br else '')
        if acc == 'brillo':
            tipo, v = orden['brillo']
            actual = int(self.estado.get('brillo') or 80)
            nuevo = v if tipo == 'fijo' else actual + v
            nuevo = max(1, min(100, int(nuevo)))
            if tipo == 'delta' and nuevo == actual:
                return 'Ya están al máximo.' if v > 0 else 'Ya están al mínimo.'
            desde = self._origen()                  # 27-11: el fundido parte del brillo de antes
            self.estado["brillo"] = nuevo
            no = self._reponer(prender=True, suave=True, desde=desde)
            if no:
                return no
            self.estado['prendida'] = True
            return 'Luces al %d %%.' % nuevo
        return FRASE_FALTA

    def texto_estado(self):
        e = self.estado
        if self.efecto == 'ritmo':
            return 'Están bailando con la música.'
        if self.efecto == 'fiesta':
            return 'Están en modo fiesta.'
        if self.efecto == 'pantalla':
            return 'Están siguiendo los colores de la pantalla.'
        if self.efecto == 'dormir':
            return 'Se están apagando de a poco, al %d %%.' % int(e.get('brillo') or 1)
        if self.efecto == 'amanecer':
            return 'Está amaneciendo: van al %d %%.' % int(e.get('brillo') or 1)
        if self.efecto == 'juego' or self.escena == 'juego':
            return 'Están con los colores de tu juego.'
        if self.escena == 'pelicula':
            return 'Están en modo película, al %d %%.' % int(e.get('brillo') or 12)
        if e.get('prendida') is False:
            return 'Están apagadas.'
        if e.get('prendida') is None:
            return 'No sé cómo están: todavía no las he tocado.'
        color = e.get('color') or 'color Claude'
        if _es_hex(color):
            color = e.get('color_nombre') or 'un color propio'
        return 'Están en %s, al %d %%.' % (color, int(e.get('brillo') or 80))

    # ------------------------------------------------- efectos (fiesta / ritmo)
    def ritmo_activo(self):
        return self.efecto == 'ritmo' and self._efecto is not None and self._efecto.is_alive()

    def empezar_efecto(self, cual):
        # 26-11 noche: mientras amanece, la sincronía con la pantalla que pida algo AUTOMÁTICO queda en pausa (vuelve
        # al terminar el amanecer); si la pide el usuario (hacer), manda él y el amanecer se corta
        if (cual == 'pantalla' and self.efecto == 'amanecer' and self._efecto is not None
                and self._efecto is not threading.current_thread()
                and self._hilo_usuario != threading.get_ident()):
            self._am_reanudar = 'pantalla'
            self.log('Luces de la pieza: sincronía con la pantalla en pausa hasta que termine el amanecer')
            return
        self.parar_efecto()
        self._parar = threading.Event()
        self.efecto = cual
        self._efecto = threading.Thread(target=self._bucle_efecto, args=(cual, self._parar),
                                        name='luces_pieza_' + cual, daemon=True)
        self._efecto.start()
        self.log('Luces de la pieza: efecto %s' % cual)

    def parar_efecto(self):
        hilo, self._efecto = self._efecto, None
        self._parar.set()
        self.efecto = ''
        if hilo is not None and hilo is not threading.current_thread():
            hilo.join(timeout=2)
            try:
                self.aparato().persistente(False)
            except Exception:
                pass

    def _min_intervalo(self):
        try:
            tope = float(self.cfg().get('luces_ritmo_max_por_s', 2) or 2)
        except (TypeError, ValueError):
            tope = 2.0
        return 1.0 / max(0.2, min(tope, 10.0))

    def _leer_ritmo(self):
        try:
            with open(self.ritmo_path, encoding='utf-8') as f:
                d = json.load(f)
            if time.time() - float(d.get('t') or 0) > 5:
                return None
            if float(d.get('bpm') or 0) <= 0 or float(d.get('periodo') or 0) <= 0:
                return None
            return d
        except Exception:
            return None

    def _enviar(self, hx, v, parar=None):
        """26-11 noche (revisión): `parar` se mira DENTRO del candado. Antes, si el usuario pedía "luces rojas" justo
 cuando el efecto iba a mandar un color, el hilo del efecto esperaba el candado y, al soltarlo, pisaba el rojo
 con un color de la fiesta. True si mandó."""
        h, s, _ = hex_a_hsv(hx)
        with self.lock:
            if parar is not None and parar.is_set():
                return False
            self._color(h, s, max(0.05, min(1.0, v)), rapido=True)
        self.envios.append(time.time())
        del self.envios[:-200]
        return True

    def _bucle_efecto(self, cual, parar):
        """Cambia de color: fiesta = cada "luces_fiesta_cada_s"; ritmo = en los golpes de tmp\\ritmo.json (sin pulso =
 despacito cada 3 s). Nunca más de "luces_ritmo_max_por_s" envíos por segundo.
 26-11: pantalla / dormir / amanecer / destello tienen su propio bucle (mismo tope y mismo socket persistente)."""
        try:
            self.aparato().persistente(True)
        except Exception:
            pass
        propio = {'pantalla': self._bucle_pantalla, 'dormir': self._bucle_dormir, 'amanecer': self._bucle_amanecer,
                  'destello': self._bucle_destello, 'transicion': self._bucle_transicion,
                  'juego': self._bucle_juego}.get(cual)
        if propio is not None:
            try:
                propio(parar)
            except Exception as e:
                self.log('Luces de la pieza: el efecto %s se cortó (%s)' % (cual, str(e)[:80]))
                self._olvidar_aparato()
            finally:
                if self._parar is parar and not parar.is_set() and self.efecto == cual:
                    self.efecto = ''             # terminó solo (no lo cortó otra orden)
                    try:
                        self.aparato().persistente(False)
                    except Exception:
                        pass
                self._guardar_estado()
            return
        min_int = self._min_intervalo()
        i = random.randrange(len(PALETA))
        ultimo = 0.0
        fallos = 0
        base = max(0.2, (self.estado.get('brillo') or 80) / 100.0)
        while not parar.is_set():
            ahora = time.time()
            espera = None
            v = base
            if cual == 'fiesta':
                try:
                    cada = float(self.cfg().get('luces_fiesta_cada_s', 1.5) or 1.5)
                except (TypeError, ValueError):
                    cada = 1.5
                espera = max(cada, min_int) - (ahora - ultimo)
            else:
                r = self._leer_ritmo()
                if r is None:
                    espera = 3.0 - (ahora - ultimo)          # sin pulso claro: cambio lento
                    v = base * 0.6
                else:
                    periodo = float(r['periodo'])
                    # el próximo golpe que respete el tope (con golpes muy seguidos se salta algunos)
                    t0 = float(r.get('t_golpe') or ahora)
                    desde = max(ahora, ultimo + min_int) - 0.005
                    k = max(0, -int(-(desde - t0) // periodo))
                    espera = t0 + k * periodo - ahora
                    v = base * (0.35 + 0.65 * max(0.0, min(1.0, float(r.get('energia') or 0.5))))
            if espera and espera > 0:
                if parar.wait(min(espera, 1.0)):
                    break
                if espera > 1.0:
                    continue
            if time.time() - ultimo < min_int - 0.005:
                continue
            i = (i + 1) % len(PALETA)
            try:
                if not self._enviar(PALETA[i], v, parar):
                    break                                # lo pararon mientras esperaba el candado
                fallos = 0
            except Exception as e:
                fallos += 1
                self.log('Luces de la pieza: falló un cambio del efecto (%s)' % str(e)[:60])
                if fallos >= 5:
                    self.log('Luces de la pieza: corto el efecto (el aparato no responde)')
                    self.efecto = ''
                    break
                parar.wait(1.0)
            ultimo = time.time()

    # ------------------------------------------------- 26-11: escenas
    def _cfg_num(self, clave, defecto, minimo, maximo):
        try:
            v = float(self.cfg().get(clave, defecto))
        except (TypeError, ValueError):
            v = float(defecto)
        return max(minimo, min(maximo, v))

    def _foto_actual(self):
        e = self.estado
        return {'prendida': e.get('prendida'), 'tipo': e.get('tipo'), 'color': e.get('color'),
                'brillo': e.get('brillo'), 'temp': e.get('temp'), 'efecto': self.efecto}

    def _volver(self, foto):
        """Deja las luces como en la foto (apagadas, su color/brillo y su efecto si tenían uno)."""
        if not foto:
            return
        if foto.get('prendida') is False:
            self.parar_efecto()
            self.aparato().apagar()
            self.estado['prendida'] = False
            return
        for k in ('tipo', 'color', 'brillo', 'temp'):
            if foto.get(k) is not None:
                self.estado[k] = foto[k]
        self._reponer(prender=self.estado.get("prendida") is not True, suave=True)
        self.estado['prendida'] = True
        if foto.get('efecto') in ('ritmo', 'fiesta', 'pantalla'):
            self.empezar_efecto(foto['efecto'])

    def _hsv_de(self, nombre):
        if nombre in BLANCO_DE:
            return hex_a_hsv(BLANCO_DE[nombre][1])[:2]
        return hex_a_hsv(HEX_DE.get(nombre) or 'FFFFFF')[:2]

    def _esperar(self, parar, seg):
        return parar.wait(max(0.0, seg))

    def _bucle_dormir(self, parar):
        """Baja el brillo de a poco hasta 1 % en "luces_dormir_min" y apaga. Cancelado = quedan donde iban."""
        dur = self._cfg_num('luces_dormir_min', 10, 0.05, 120) * 60
        b0 = int(self.estado.get('brillo') or 80)
        nombre = self.estado.get('color') or 'color Claude'
        blanco = nombre in BLANCO_DE and self.con_blanco()
        # 27-11 (luces fluidas): el tono sale de _hex_actual (antes un color de personaje en hex quedaba blanco),
        # pasos de máx. 1 s (antes hasta 10 s = escalones) y curva "a ojo" (gamma 2,2: baja parejo hasta el final)
        h, s, _v = hex_a_hsv(self._hex_actual())
        paso = max(self._intervalo_fluido(), min(1.0, dur / 600.0))
        v0, g = b0 / 100.0, 1 / 2.2
        t0 = time.time()
        ult_v = ult_b = None
        while True:
            f = min(1.0, (time.time() - t0) / dur)
            v = ((v0 ** g) * (1 - f) + (0.01 ** g) * f) ** 2.2
            b = max(1, int(round(v * 100)))
            if blanco:
                if b != ult_b or f >= 1.0:
                    with self.lock:
                        if parar.is_set():
                            return
                        self.aparato().blanco(b, BLANCO_DE[nombre][0], rapido=True)
                    self.envios.append(time.time())
                    ult_b = b
            elif ult_v is None or abs(v - ult_v) >= 0.002 or f >= 1.0:
                if not self._mandar(h, s, v, parar, final=f >= 1.0):
                    return
                ult_v = v
            self.estado['brillo'] = b
            if f >= 1.0:
                break
            if self._esperar(parar, paso):
                return
        with self.lock:
            if parar.is_set():
                return
            self.aparato().apagar()
            self.estado.update(prendida=False, brillo=b0)    # al volver a prenderlas, con el brillo de antes
        self.log('Luces de la pieza: modo dormir terminado (apagadas)')

    def _bucle_amanecer(self, parar):
        """De naranjo al 1 % a blanco cálido al "luces_amanecer_brillo" justo a la hora pedida (self._am_fin)."""
        b_fin = int(self._cfg_num('luces_amanecer_brillo', 80, 5, 100))
        t0 = time.time()
        if self._am_fin:                         # lo que falta para la hora pedida (reloj de la clase: pruebas)
            dur = max(3.0, self._am_fin - self.reloj())
        else:
            dur = self._am_min() * 60
        paso = max(self._intervalo_fluido(), min(1.0, dur / 900.0))
        with self.lock:
            self.aparato().prender()
            self.estado['prendida'] = True
        t_rev = time.time()
        ult = None
        while True:
            # 26-11 noche: si las apagaron con la app o el botón, el amanecer se acaba (revisa cada revisar_cada_s)
            if time.time() - t_rev > self.revisar_cada_s:
                t_rev = time.time()
                enc = getattr(self.aparato(), 'encendida', None)
                prendida = None
                if enc is not None:
                    try:
                        with self.lock:
                            prendida = enc()
                    except Exception:
                        prendida = None
                if prendida is False:
                    self.estado['prendida'] = False
                    self._am_reanudar = ''
                    self.log('Luces de la pieza: las apagaron por otro lado, paro el amanecer')
                    return
            f = min(1.0, (time.time() - t0) / dur)
            # 27-11 (luces fluidas): mezcla OKLCh, brillo con decimales (el aparato tiene 1000 niveles) y pasos de
            # máx. 1 s (antes hasta 5 s); solo manda si cambió algo
            h, s = _mezclar_hs(AMANECER_DE, AMANECER_A, min(1.0, f * 1.3))
            v = max(0.01, (1 + (b_fin - 1) * (f ** 1.6)) / 100.0)
            br = max(1, int(round(v * 100)))
            if f >= 1.0 and self.con_blanco():
                with self.lock:
                    if parar.is_set():
                        return
                    self.aparato().blanco(br, 0, rapido=True)
                self.envios.append(time.time())
            elif ult is None or f >= 1.0 or _distinto((h, s, v), ult, 0.003, 0.01, 0.002):
                if not self._mandar(h, s, v, parar, final=f >= 1.0):
                    return
                ult = (h, s, v)
            self.estado.update(prendida=True, brillo=br, tipo='color',
                               color='blanco cálido' if f >= 1.0 else 'naranjo')
            if f >= 1.0:
                break
            if self._esperar(parar, paso):
                return
        self.log('Luces de la pieza: amanecer completo')
        volver, self._am_reanudar = self._am_reanudar, ''
        if volver == 'pantalla' and not parar.is_set() and self.con_color():
            self.log('Luces de la pieza: vuelve la sincronía con la pantalla (estaba en pausa por el amanecer)')
            self.empezar_efecto('pantalla')

    def _bucle_destello(self, parar):
        """Colores vivos por "_destello_s" segundos y vuelve a como estaban (y a su efecto si tenían uno)."""
        min_int = self._min_intervalo()
        fin = time.time() + self._destello_s
        i = random.randrange(len(PALETA))
        while time.time() < fin:
            i = (i + 1) % len(PALETA)
            if not self._enviar(PALETA[i], 1.0, parar):     # 26-11 noche: parar se mira dentro del candado
                return
            if self._esperar(parar, min_int):
                return
        antes = self._destello_antes
        with self.lock:
            if parar.is_set():
                return
            self._reponer()
        if antes in ('ritmo', 'fiesta', 'pantalla', 'juego'):     # 26-11 noche: 'juego' = colores del juego
            self.empezar_efecto(antes)

    def _bucle_pantalla(self, parar):
        """Color de la pantalla: "luces_pantalla_fps" capturas/s (máx. 10), suavizado, y solo manda cuando cambia
 lo suficiente, sin pasar de "luces_pantalla_max_por_s" envíos/s. Corta sola tras "luces_pantalla_max_h" o si
 las luces se apagaron por otro lado (lo revisa cada 60 s)."""
        fps = self._cfg_num('luces_pantalla_fps', 5, 1, 30)            # 29-11 (_antes_tiempo_real): tope 10 -> 30
        min_int = 1.0 / self._cfg_num('luces_pantalla_max_por_s', 10, 0.2, 30)  # tope 20 -> 30
        tau = self._cfg_num('luces_pantalla_suavizado_s', 0.6, 0, 5)
        tick = min(1.0 / fps, min_int)
        max_s = self._cfg_num('luces_pantalla_max_h', 4, 0.0001, 24) * 3600
        base = max(0.2, (self.estado.get('brillo') or 80) / 100.0)
        cap = self.captura(self._monitor)
        cur = obj = None
        cur_v = obj_v = base
        enviado = None
        t_envio = t_cap = 0.0
        t0 = t_rev = t_prev = time.time()
        try:
            while not parar.is_set():
                ahora = time.time()
                if ahora - t0 > max_s:
                    self.log('Luces de la pieza: modo pantalla terminado (tope de %.1f h)' % (max_s / 3600))
                    with self.lock:
                        if not parar.is_set():
                            self._reponer()
                    return
                if ahora - t_rev > self.revisar_cada_s:
                    t_rev = ahora
                    enc = getattr(self.aparato(), 'encendida', None)
                    if enc is not None:
                        try:
                            with self.lock:
                                prendida = enc()
                        except Exception:
                            prendida = None
                        if prendida is False:
                            self.estado['prendida'] = False
                            self.log('Luces de la pieza: las apagaron por otro lado, paro el modo pantalla')
                            return
                # 27-11 (luces fluidas): captura a `fps`, pero el color que se manda se acerca al de la pantalla en
                # cada vuelta (suavizado por tiempo `luces_pantalla_suavizado_s`) y sale hasta `max_por_s` veces/s
                # con umbrales finos: se desliza en vez de saltar
                if ahora - t_cap >= 1.0 / fps - 0.005:
                    t_cap = ahora
                    rgb, lum = cap.color()
                    if rgb is not None:
                        obj = [x / 255.0 for x in rgb]
                    obj_v = base * (0.25 + 0.75 * min(1.0, lum * 1.6))
                dt, t_prev = ahora - t_prev, ahora
                if obj is not None:
                    if cur is None:
                        cur, cur_v = list(obj), obj_v
                    else:
                        a = 1.0 - math.exp(-dt / tau) if tau > 0 else 1.0
                        cur = [c + a * (o - c) for c, o in zip(cur, obj)]
                        cur_v = cur_v + a * (obj_v - cur_v)
                if cur is not None and ahora - t_envio >= min_int - 0.005:
                    h, s, _v = colorsys.rgb_to_hsv(*cur)
                    if enviado is None or _distinto((h, s, cur_v), enviado, 0.01, 0.03, 0.02):
                        if not self._mandar(h, s, max(0.05, min(1.0, cur_v)), parar):
                            return
                        enviado = (h, s, cur_v)
                        t_envio = ahora
                if parar.wait(tick):
                    return
        finally:
            try:
                cap.cerrar()
            except Exception:
                pass

    # ------------------------------------------------- 26-11: amanecer programado
    def programar_amanecer(self, hora, diario=False, ahora=None):
        ahora = self.reloj() if ahora is None else ahora
        a = _proxima(hora, ahora)
        self.estado['amanecer'] = {'a': a, 'diario': bool(diario), 'h': hora[0], 'm': hora[1]}
        self._guardar_estado()
        self.vigilar_amanecer()
        minutos = int(round(self._am_min()))
        return ('Listo: %s a las %s te despierto con luz; parto %d minutos antes, de a poco.'
                % (self._txt_diario() if diario else _dia_de(a, ahora), _hora_txt(a), minutos))

    def vigilar_amanecer(self):
        """Arranca (si no está) el vigilante del amanecer. Lo llama claudia.py al arrancar.
 26-11 noche: también vigila la luz despertador automática (alarmas de Claude / hora fija)."""
        if not self.estado.get('amanecer') and not self._despertador_vigila():
            return
        if self._hilo_am is not None and self._hilo_am.is_alive():
            return
        self._parar_am = threading.Event()
        self._hilo_am = threading.Thread(target=self._vigilante_am, args=(self._parar_am,), daemon=True,
                                         name='luces_amanecer')
        self._hilo_am.start()

    def revisar_amanecer(self, ahora=None):
        """Una vuelta del vigilante: 'empieza' | 'vencido' | None. (Separado para la prueba con reloj falso.)"""
        am = self.estado.get('amanecer')
        if not am:
            return None
        ahora = self.reloj() if ahora is None else ahora
        a = float(am.get('a') or 0)
        dur = self._am_min() * 60
        if ahora < a - dur:
            return None
        res = 'vencido' if ahora > a + 1800 else 'empieza'
        if am.get('diario'):
            am['a'] = _proxima((am.get('h', 7), am.get('m', 0)), max(ahora, a) + 60)
        else:
            self.estado.pop('amanecer', None)
        if res == 'empieza' and am.get('diario') and not self._dia_sirve(a):
            res = 'finde'                          # 26-11 noche: "todos los días" = días hábiles (salvo config)
            self.log('Luces de la pieza: amanecer de las %s omitido (fin de semana o feriado)' % _hora_txt(a))
        if res == 'empieza':
            if self.listo():
                self.log('Luces de la pieza: amanecer omitido (%s)' % self.listo())
                res = 'omitido'
            else:
                self._empezar_amanecer(a, 'programado')
                self._marcar_hecho(a)
        elif res == 'vencido':
            self.log('Luces de la pieza: amanecer vencido (Claudia estaba apagado), se descarta')
        self._guardar_estado()
        return res

    def _vigilante_am(self, parar):
        while not parar.is_set() and (self.estado.get('amanecer') or self._despertador_vigila()):
            try:
                self.revisar_amanecer()
            except Exception as e:
                self.log('Luces de la pieza: vigilante del amanecer (%s)' % str(e)[:80])
            try:
                self.revisar_despertador()
            except Exception as e:
                self.log('Luces de la pieza: vigilante de la luz despertador (%s)' % str(e)[:80])
            if parar.wait(15):
                return

    # ------------------------------------------------- 26-11 noche: luz despertador automática
    def _cfg_si(self, clave, defecto):
        v = self.cfg().get(clave, defecto)
        return defecto if v is None else bool(v)

    def _am_min(self):
        """Minutos del amanecer: `luces_despertador_min` (15) o, si no está, el antiguo `luces_amanecer_min`."""
        c = self.cfg()
        if c.get('luces_despertador_min') is not None:
            return self._cfg_num('luces_despertador_min', 15, 0.05, 60)
        return self._cfg_num('luces_amanecer_min', 15, 0.05, 60)

    def _txt_diario(self):
        return 'todos los días' if self._cfg_si('luces_despertador_finde', False) else 'de lunes a viernes'

    def _dia_sirve(self, epoch):
        """¿Ese día va la luz despertador repetida? Días hábiles (sin sáb/dom ni feriados) salvo
 `luces_despertador_finde`."""
        if self._cfg_si('luces_despertador_finde', False):
            return True
        import datetime as _dt
        f = _dt.date.fromtimestamp(epoch)
        if f.weekday() >= 5:
            return False
        try:
            import finde_sin_pega
            return not finde_sin_pega._es_feriado(f)
        except Exception:
            return True

    def _despertador_vigila(self):
        """¿Hay algo automático que vigilar? (luz despertador activa y alarmas de Claude o hora fija)."""
        return (self._cfg_si('luces_despertador', True) and bool(self.cfg().get('luces'))
                and bool(self.alarmas_path or _hora_fija(self.cfg().get('luces_despertador_hora'))))

    def _alarmas(self):
        """[(epoch, despertar)] de las alarmas de Claude (memoria\\temporizadores.json; solo lectura)."""
        if not self.alarmas_path:
            return []
        try:
            with open(self.alarmas_path, encoding='utf-8') as f:
                d = json.load(f)
            return [(float(x['fin']), bool(x.get('despertar'))) for x in (d.get('items') or [])
                    if isinstance(x, dict) and x.get('tipo') == 'alarma' and x.get('fin')]
        except Exception:
            return []

    def despertares(self, ahora=None):
        """[(epoch, 'alarma'|'hora')] de la luz despertador automática en las próximas 24 h (ordenados)."""
        if not self._cfg_si('luces_despertador', True):
            return []
        ahora = self.reloj() if ahora is None else ahora
        out = []
        if self._cfg_si('luces_despertador_alarmas', True):
            # 27-11: el usuario eligió "solo hasta las 9:00" (`luces_despertador_hasta`, horas; 9 = hasta 9:00 incluida)
            hasta = self._cfg_num('luces_despertador_hasta', 9, 4, 12) * 60
            for fin, despertar in self._alarmas():
                lt = time.localtime(fin)
                minutos = lt.tm_hour * 60 + lt.tm_min
                # solo las de la mañana (o las de "despiértame a las..."); nunca un recordatorio de la tarde
                if ahora - 60 < fin <= ahora + 86400 and (despertar or 240 <= minutos <= hasta):
                    out.append((fin, 'alarma'))
        hf = _hora_fija(self.cfg().get('luces_despertador_hora'))
        if hf:
            a = _proxima(hf, ahora - 3600)          # incluye la de hace un rato (por si el amanecer ya corre)
            for cand in (a, _proxima(hf, a + 60)):
                if ahora - 60 < cand <= ahora + 86400 and self._dia_sirve(cand):
                    out.append((cand, 'hora'))
        return sorted(out)

    def proximo_despertador(self, ahora=None):
        ahora = self.reloj() if ahora is None else ahora
        lista = [x for x in self.despertares(ahora) if x[0] > ahora]
        am = self.estado.get('amanecer')
        if am:
            lista = [x for x in lista if abs(x[0] - float(am.get('a') or 0)) > 1800]
        return lista[0] if lista else None

    def _marcar_hecho(self, a):
        h = [x for x in (self.estado.get('despertador_hechos') or []) if isinstance(x, (int, float))]
        h.append(int(a))
        self.estado['despertador_hechos'] = h[-20:]

    def _empezar_amanecer(self, a, motivo):
        try:
            with self.lock:
                self.escena, self._foto = '', None
                self._am_fin = a
                self._am_reanudar = 'pantalla' if self.efecto == 'pantalla' else ''   # se pausa y vuelve después
                self.empezar_efecto('amanecer')
            self.log('Luces de la pieza: empieza el amanecer (%s, listo a las %s%s)' % (
                motivo, _hora_txt(a), '; sincronía con la pantalla en pausa' if self._am_reanudar else ''))
            return True
        except Exception as e:
            self.log('Luces de la pieza: no pude empezar el amanecer (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False

    def revisar_despertador(self, ahora=None):
        """Una vuelta de la luz despertador automática: 'empieza' | 'omitido' | None. Empieza `_am_min()` antes de
 la alarma (o de la hora fija); una sola vez por hora de alarma (estado "despertador_hechos")."""
        ahora = self.reloj() if ahora is None else ahora
        dur = self._am_min() * 60
        hechos = set(int(x) for x in (self.estado.get('despertador_hechos') or []) if isinstance(x, (int, float)))
        for a, origen in self.despertares(ahora):
            if int(a) in hechos or not (a - dur <= ahora < a):
                continue
            self._marcar_hecho(a)
            res = 'empieza'
            am = self.estado.get('amanecer')
            if self.efecto == 'amanecer' or (am and abs(float(am.get('a') or 0) - a) <= 1800):
                res = None                          # ya hay un amanecer (el pedido por voz manda)
            elif self.listo():
                res = 'omitido'
            elif time.time() - self.t_usuario < 30 * 60:
                self.log('Luces de la pieza: luz despertador omitida (tocaste las luces hace poco: ya estás despierto)')
                res = 'omitido'
            elif self.permitir_auto is not None and not self.permitir_auto():
                self.log('Luces de la pieza: luz despertador omitida (no se permite ahora)')
                res = 'omitido'
            elif not self._empezar_amanecer(a, 'luz despertador, ' + ('alarma' if origen == 'alarma' else 'hora fija')):
                res = 'omitido'
            self._guardar_estado()
            return res
        return None

    def _despertador_onoff(self, activar):
        """"apaga / activa la luz despertador". Si está amaneciendo, "apaga" para el amanecer y apaga las luces
 (sin cambiar la config); si no, guarda `luces_despertador` (con self.guardar_cfg, lo pone claudia.py)."""
        if not activar and self.efecto == 'amanecer':
            self._am_reanudar = ''
            self.parar_efecto()
            self.aparato().apagar()
            self.estado['prendida'] = False
            return 'Listo, paré la luz despertador y apagué las luces.'
        guardar = getattr(self, 'guardar_cfg', None)
        if guardar is not None:
            guardar(luces_despertador=activar)
        if activar:
            self.vigilar_amanecer()
            m = int(round(self._am_min()))
            return ('Listo, luz despertador activada: %d minutos antes de tus alarmas de la mañana las luces se '
                    'prenden de a poco, como un amanecer.' % m)
        am = self.estado.pop('amanecer', None)
        return 'Listo, apagué la luz despertador%s.' % (': ya no te despierto con luz' if am else '')

    # ------------------------------------------------- 26-11: automáticas (las decide claudia.py)
    def destello(self, segundos=5.0):
        """Victoria en LoL: colores vivos unos segundos y vuelve. Solo si están prendidas y sin dormir/amanecer.
 No espera: el destello corre en el hilo del efecto. True si empezó."""
        if self.listo() or self.estado.get('prendida') is not True or self.efecto in ('dormir', 'amanecer',
                                                                                        'destello'):
            return False
        if not self.con_color():
            return False
        try:
            with self.lock:
                self._destello_antes = self.efecto
                self._destello_s = max(1.0, min(30.0, float(segundos or 5)))
                self.empezar_efecto('destello')
            return True
        except Exception as e:
            self.log('Luces de la pieza: destello falló (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False

    def concentracion(self, entra):
        """Modo concentración: entra = blanco frío (si estaban prendidas, sin efecto ni escena); sale = vuelve a
 como estaban SOLO si nadie las cambió entretanto. True si cambió algo."""
        if self.listo():
            return False
        try:
            with self.lock:
                if entra:
                    if self.estado.get('prendida') is not True or self.efecto or self.escena:
                        return False
                    foto = self._foto_actual()
                    if self._poner_color('blanco frío', self._cfg_num('luces_concentracion_brillo', 100, 1, 100), suave=True):
                        return False
                    self.escena, self._foto = 'concentracion', foto
                    self.log('Luces de la pieza: blanco frío (modo concentración)')
                    return True
                if self.escena != 'concentracion':
                    return False
                foto, self._foto, self.escena = self._foto, None, ''
                if self.estado.get('color') == 'blanco frío' and not self.efecto:
                    self._volver(foto)
                    self.log('Luces de la pieza: vuelven como estaban (terminó la concentración)')
                    return True
                return False
        except Exception as e:
            self.log('Luces de la pieza: concentración falló (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False
        finally:
            self._guardar_estado()

    # ------------------------------------------------- 26-11 tarde: color por personaje
    def color_de(self, pj):
        """Hex del personaje: config "luces_color_personaje" (hex o nombre de color) o COLOR_PERSONAJE."""
        tabla = self.cfg().get('luces_color_personaje')
        v = (tabla.get(pj) if isinstance(tabla, dict) else None) or COLOR_PERSONAJE.get(pj) or '39C5BB'
        v = str(v).strip().lstrip('#')
        if _es_hex(v):
            return v.upper()
        val = colores_en(normalizar(v))
        if val and val[0] == 'c':
            return HEX_DE[val[1]]
        if val and val[0] == 'b':
            return BLANCO_DE[val[1]][1]
        return '39C5BB'

    def _hex_actual(self):
        c = self.estado.get('color') or 'color Claude'
        if c in BLANCO_DE:
            return BLANCO_DE[c][1]
        return HEX_DE.get(c) or (c if _es_hex(c) else '39C5BB')

    def transicion(self, hx, nombre):
        """Cambio suave al color hx (en el hilo del efecto, "luces_personaje_transicion_s" 2 s)."""
        hx = hx.upper()
        h, s, _v = hex_a_hsv(hx)
        self._fundir(h, s, max(0.01, (self.estado.get('brillo') or 80) / 100.0),
                     dur=self._cfg_num('luces_personaje_transicion_s', 2, 0, 10),
                     estado_fin={'tipo': 'color', 'color': hx, 'color_nombre': nombre, 'prendida': True})

    def _bucle_transicion(self, parar):
        """27-11 (luces fluidas): antes `dur / luces_ritmo_max_por_s` pasos (2 s = 4 saltos, mezcla RGB que pasaba
 por grises). Ahora `luces_fluido_por_s` (10) pasos/s, curva ease-in-out, color en OKLCh y brillo a la vez;
 los pasos van por el tiempo (si el aparato se atrasa no se alarga) y el último se reintenta."""
        t = self._trans if isinstance(self._trans, dict) else {}
        h0, s0, v0 = t.get('desde') or self._origen()
        h1, s1, v1 = t.get('hasta') or (hex_a_hsv('39C5BB')[0], hex_a_hsv('39C5BB')[1], 0.8)
        dur = t.get('dur')
        dur = self._fundido_s() if dur is None else float(dur)
        paso = self._intervalo_fluido()
        t0 = time.time()
        while True:
            f = 1.0 if dur <= 0 else min(1.0, (time.time() - t0) / dur)
            if f >= 1.0:
                h, s, v = h1, s1, v1
            else:
                e = _suave(f)
                h, s = _mezclar_hs((h0, s0), (h1, s1), e)
                v = v0 + (v1 - v0) * e
            if not self._mandar(h, s, v, parar, final=f >= 1.0):
                return
            if f >= 1.0:
                break
            if self._esperar(parar, paso):
                return
        with self.lock:
            if parar.is_set():
                return
            if t.get('estado'):
                self.estado.update(t['estado'])

    def personaje_auto(self, pj):
        """Al cambiar de personaje (lo llama claudia.py; config "luces_por_personaje"): su color con transición suave,
 solo con las luces prendidas, sin efecto/escena y si el usuario no fijó las luces hace menos de
 "luces_personaje_respeto_min" (30). True si cambió."""
        if self.listo() or not self.con_color() or self.estado.get('prendida') is not True:
            return False
        if self.efecto or self.escena:
            return False
        if time.time() - self.t_usuario < self._cfg_num('luces_personaje_respeto_min', 30, 0, 1440) * 60:
            self.log('Luces de la pieza: no cambio al color de %s (las fijaste hace poco)' % pj)
            return False
        try:
            with self.lock:
                self.transicion(self.color_de(pj), 'color de %s' % NOMBRE_PJ.get(pj, pj.capitalize()))
            self.log('Luces de la pieza: color de %s' % pj)
            return True
        except Exception as e:
            self.log('Luces de la pieza: color de personaje falló (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False

    # ------------------------------------------------- 26-11 noche: luces del juego (modo juego)
    # Lo llama claudia.py (_revisar_modo_juego) al abrirse/cerrarse un juego. Config "luces_juegos" {nombre o exe:
    # valor}; valor = "pantalla" (sincronía con la pantalla), "fiesta", un color (hex o nombre), una lista de colores
    # (pasa suave de uno a otro cada "luces_juego_cada_s") o "nada" (no tocar). Sin el juego en la tabla:
    # "luces_juegos_defecto" ("pantalla"). Al cerrar el juego vuelven a como estaban, SOLO si nadie las tocó.
    def plan_juego(self, nombre, exe=''):
        """('pantalla'|'fiesta'|'color'|'colores', dato) o None (no tocar las luces con este juego)."""
        tabla = self.cfg().get('luces_juegos', COLOR_JUEGO)
        v = None
        if isinstance(tabla, dict):
            claves = {normalizar(re.sub(r'\.exe$', '', str(k), flags=re.I)): val for k, val in tabla.items()}
            for k in (normalizar(nombre), normalizar(re.sub(r'\.exe$', '', exe or '', flags=re.I))):
                if k and k in claves:
                    v = claves[k]
                    break
        if v is None:
            v = self.cfg().get('luces_juegos_defecto', 'pantalla')
        if v is None or v is False:
            return None
        if isinstance(v, (list, tuple)):
            hx = [h for h in (_hex_de_valor(x) for x in v) if h]
            if not hx:
                return None
            return ('color', hx[0]) if len(hx) == 1 else ('colores', hx)
        t = normalizar(str(v))
        if t in ('pantalla', 'ambiente', 'modo ambiente', 'sincronia', 'como la pantalla'):
            return ('pantalla', None)
        if t == 'fiesta':
            return ('fiesta', None)
        if t in ('', 'nada', 'no', 'ninguno', 'igual', 'no tocar'):
            return None
        hx = _hex_de_valor(v)
        return ('color', hx) if hx else None

    def juego_entra(self, nombre, exe=''):
        """Se abrió un juego: sus colores. Solo con las luces prendidas, sin escena (película/concentración) ni
 efecto pedido (ritmo, fiesta, pantalla, dormir, amanecer). Si ya estaban con otro juego y nadie las tocó,
 cambian al del juego nuevo (la foto de antes se conserva). True si cambió."""
        if self.listo() or not self.con_color():
            return False
        plan = self.plan_juego(nombre, exe)
        if plan is None:
            self.log('Luces de la pieza: %s sin luces de juego ("nada" en luces_juegos)' % nombre)
            return False
        try:
            with self.lock:
                if self.escena == 'juego':
                    if self.t_usuario > getattr(self, '_juego_t', 0.0):
                        return False                 # las cambiaste durante el juego: no se pisan
                    if normalizar(getattr(self, '_juego_nombre', '')) == normalizar(nombre):
                        return False
                    foto = self._foto
                else:
                    if self.estado.get('prendida') is not True or self.escena:
                        return False
                    if self.efecto and self.efecto != 'transicion':
                        return False
                    foto = self._foto_actual()
                    foto['color_nombre'] = self.estado.get('color_nombre')
                cual, dato = plan
                if cual == 'pantalla':
                    try:
                        self._monitor = int(self.cfg().get('luces_juego_monitor') or
                                            self.cfg().get('luces_pantalla_monitor') or 1)
                    except (TypeError, ValueError):
                        self._monitor = 1
                    self.empezar_efecto('pantalla')
                elif cual == 'fiesta':
                    self.empezar_efecto('fiesta')
                elif cual == 'colores':
                    self._juego_colores = list(dato)
                    self.empezar_efecto('juego')
                else:
                    self.transicion(dato, 'luces de %s' % nombre)
                self.escena, self._foto = 'juego', foto
                self._juego_nombre, self._juego_t = nombre, time.time()
            self.log('Luces de la pieza: colores del juego %s (%s)' % (nombre, cual))
            return True
        except Exception as e:
            self.log('Luces de la pieza: luces del juego fallaron (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False
        finally:
            self._guardar_estado()

    def juego_sale(self):
        """Se cerró el juego: vuelven a como estaban antes, SOLO si siguen con los colores del juego (no las
 cambiaste por voz/celular ni las apagaste). True si volvieron."""
        if self.escena != 'juego':
            return False
        try:
            with self.lock:
                foto, self._foto, self.escena = self._foto, None, ''
                nombre = getattr(self, '_juego_nombre', '')
                if self.listo():
                    return False
                if self.t_usuario > getattr(self, '_juego_t', 0.0):
                    self.log('Luces de la pieza: terminó %s; no las vuelvo atrás (las cambiaste)' % nombre)
                    return False
                if self.estado.get('prendida') is False:
                    self.log('Luces de la pieza: terminó %s; siguen apagadas (las apagaron por otro lado)' % nombre)
                    return False
                self.parar_efecto()
                self._volver(foto)
                if foto and foto.get('color_nombre'):
                    self.estado['color_nombre'] = foto['color_nombre']
            self.log('Luces de la pieza: terminó %s; vuelven como estaban' % nombre)
            return True
        except Exception as e:
            self.log('Luces de la pieza: no pude volver las luces tras el juego (%s)' % str(e)[:80])
            self._olvidar_aparato()
            return False
        finally:
            self._guardar_estado()

    def _bucle_juego(self, parar):
        """Lista de colores del juego: cada color se queda la mitad de "luces_juego_cada_s" (8 s) y pasa suave al
 siguiente en la otra mitad. 27-11: `luces_fluido_por_s` envíos/s como tope y solo si el color cambió."""
        cols = list(getattr(self, '_juego_colores', None) or ['39C5BB'])
        cada = self._cfg_num('luces_juego_cada_s', 8, 2, 600)
        # 27-11 (luces fluidas): antes 1 envío/s con umbral grueso (saltos de ~7°); ahora `luces_fluido_por_s`,
        # curva ease-in-out y mezcla OKLCh, y solo manda si el color cambió un poquito
        paso = self._intervalo_fluido()
        b = max(0.05, min(1.0, (self.estado.get('brillo') or 80) / 100.0))
        t0 = time.time()
        enviado = None
        while not parar.is_set():
            pos = (time.time() - t0) / cada
            i = int(pos) % len(cols)
            f = pos - int(pos)
            f = 0.0 if f < 0.5 else (f - 0.5) * 2
            h, s = _mezclar_hs(cols[i], cols[(i + 1) % len(cols)], _suave(f))
            if enviado is None or _distinto((h, s, b), enviado, 0.004, 0.01, 0.01):
                if not self._mandar(h, s, b, parar):
                    return
                enviado = (h, s, b)
            if parar.wait(paso):
                return

    def al_salir(self):
        """Al cerrar Claudia: el modo dormir termina apagándolas ya; pantalla/ritmo/fiesta vuelven al color guardado.
 El amanecer en curso sigue como quedó. 26-11 noche: con luces de juego (sin tocar) vuelven a las de antes."""
        try:
            if self.escena == 'juego' and self._foto and self.t_usuario <= getattr(self, '_juego_t', 0.0):
                with self.lock:
                    foto = dict(self._foto, efecto='')       # sin reanudar efectos al cerrar
                    self.escena, self._foto = '', None
                    self.parar_efecto()
                    self._volver(foto)
                self._guardar_estado()
                return
            cual = self.efecto
            if not cual or cual == 'amanecer':
                return
            with self.lock:
                self.parar_efecto()
                if cual == 'dormir':
                    self.aparato().apagar()
                    self.estado['prendida'] = False
                else:
                    self._reponer()
            self._guardar_estado()
        except Exception:
            pass


def _es_hex(t):
    return bool(re.fullmatch(r'[0-9A-Fa-f]{6}', str(t or '')))


def _hex_de_valor(v):
    """26-11 noche (luces_juegos): hex ("#FF0000"/"ff0000") o nombre de color/blanco -> hex en mayúsculas, o ''."""
    v = str(v or '').strip().lstrip('#')
    if _es_hex(v):
        return v.upper()
    val = colores_en(normalizar(v))
    if val and val[0] == 'c':
        return HEX_DE[val[1]]
    if val and val[0] == 'b':
        return BLANCO_DE[val[1]][1]
    return ''


def _distinto(a, b, u_h=0.02, u_s=0.06, u_v=0.04):
    """(h, s, v) cambió más que los umbrales (27-11: umbrales como parámetro; los fluidos usan unos más finos)."""
    dh = abs(a[0] - b[0])
    dh = min(dh, 1.0 - dh)
    return dh > u_h or abs(a[1] - b[1]) > u_s or abs(a[2] - b[2]) > u_v


def _proxima(hora, ahora):
    """Epoch de la próxima vez que el reloj marque hora (h, m), al menos 1 minuto después de ahora."""
    import datetime as _dt
    h, m = int(hora[0]), int(hora[1])
    base = _dt.datetime.fromtimestamp(ahora)
    cand = base.replace(hour=h, minute=m, second=0, microsecond=0)
    if cand.timestamp() <= ahora + 60:
        cand += _dt.timedelta(days=1)
    return cand.timestamp()


def _hora_fija(v):
    """26-11 noche: `luces_despertador_hora` ("07:00", "7:30", "7", 7) -> (h, m) | None ("" o null = ninguna)."""
    if v is None or v == '' or v is False:
        return None
    m = re.fullmatch(r'\s*(\d{1,2})(?:[:.h](\d{2}))?\s*', str(v))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return (h, mi) if h <= 23 and mi <= 59 else None


def _hora_txt(epoch):
    t = time.localtime(epoch)
    return '%d' % t.tm_hour if t.tm_min == 0 else '%d:%02d' % (t.tm_hour, t.tm_min)


def _dia_de(epoch, ahora):
    import datetime as _dt
    d = (_dt.date.fromtimestamp(epoch) - _dt.date.fromtimestamp(ahora)).days
    return 'hoy' if d <= 0 else 'mañana' if d == 1 else 'el %s' % time.strftime('%d-%m', time.localtime(epoch))


def _plural(nombre):
    return {'rojo': 'rojas', 'morado': 'moradas', 'amarillo': 'amarillas', 'naranjo': 'naranjas',
            'rosado': 'rosadas', 'celeste': 'celestes', 'azul': 'azules', 'verde': 'verdes'}.get(nombre, nombre)


# ----------------------------------------------------------------- una sola instancia para claudia.py
_ACTUAL = None


def obtener(cfg, log=None, guardar_ip=None):
    global _ACTUAL
    if _ACTUAL is None:
        _ACTUAL = Luces(cfg, log=log, guardar_ip=guardar_ip)
    return _ACTUAL


def ritmo_activo():
    """¿Hay que escuchar el ritmo de la música para las luces? (claudia.py abre ritmo.py)."""
    return _ACTUAL is not None and _ACTUAL.ritmo_activo()
