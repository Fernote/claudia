"""Ventilador por infrarrojo del celular (15-11, LEEME "VENTILADOR POR INFRARROJO", HISTORIAL "Ventilador por
infrarrojo del celular"; respaldos _antes_ventilador_ir_20261115).

Ventilador de torre Airolite VT04R (marca chilena; 4 velocidades, oscilación, modo, temporizador, control IR). Sus
códigos NO están publicados (se buscó en Flipper-IRDB de Lucaslhm/amec0e, probonopd/irdb, IRremoteESP8266 y el
archivo universal de ventiladores de los firmwares de Flipper: no hay "Airolite"). El celular del usuario solo
TRANSMITE infrarrojo (no aprende), así que se BUSCA la señal probando candidatos:

 1. "Claude, busquemos la señal del ventilador" (o el botón en la app): el PC manda a la app, uno cada
 `ventilador_ir_paso_s` (3) s, el botón de ENCENDIDO de cada control candidato (ventilador_ir_candidatos.json,
 armado por herramientas\\ventilador_ir\\armar_candidatos.py desde el fans.ir universal de Flipper + los
 ventiladores de Flipper-IRDB, NEC/NECext pasados a duraciones). La app lo transmite y muestra "Probando 7 de N".
 2. "ese" / "funcionó" / botón "¡Se movió!": se para y CONFIRMA (manda de nuevo el que se envió ~1,5 s antes de la
 respuesta, porque uno reacciona tarde; "no" = prueba el anterior y el siguiente; "el anterior"/"el siguiente";
 "repite").
 3. "sí" = encontrado: se guarda en memoria\\ventilador_ir.json la señal de encendido y luego se prueban los otros
 botones de ese mismo control (velocidad, giro, temporizador, modo, bajar velocidad), uno por uno con "sí"/"no".
 Lo que no se confirma queda sin usar.

Después: "prende/apaga el ventilador" (el mismo botón: alterna), "sube/baja la velocidad del ventilador", "que gire /
deja de girar el ventilador", "temporizador del ventilador", "modo del ventilador". Evento "ventilador" para la app
{accion, frecuencia, patron, veces, pausa_ms} (la app 1.12 solo transmite lo que le llega: no sabe códigos).

Este módulo no toca Claudia: `entender`, `respuesta_busqueda`, lectura de .ir, NEC -> duraciones, y `Buscador` (la
búsqueda, con funciones de afuera para enviar/decir/guardar y reloj inyectable para las pruebas)."""
import json
import os
import re
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CANDIDATOS = os.path.join(BASE, 'ventilador_ir_candidatos.json')
GUARDADO = os.path.join(BASE, 'memoria', 'ventilador_ir.json')

# --------------------------------------------------------------------------------------------- señales y archivos
# botones que se usan (nombre interno -> cómo se dice)
NOMBRES = {'power': 'encendido', 'encender': 'encender', 'apagar': 'apagar', 'velocidad': 'velocidad',
           'velocidad_baja': 'bajar velocidad', 'giro': 'giro', 'temporizador': 'temporizador', 'modo': 'modo'}
ORDEN_PRUEBA = ('velocidad', 'giro', 'temporizador', 'modo', 'velocidad_baja')
AVISO_BOTON = {'velocidad': 'Ahora el botón de velocidad: mira el ventilador.',
               'giro': 'Ahora el botón de giro: mira si empieza o deja de girar.',
               'temporizador': 'Ahora el botón del temporizador: mira la lucecita del temporizador.',
               'modo': 'Ahora el botón de modo: mira si cambia el modo o la lucecita.',
               'velocidad_baja': 'Ahora el botón de bajar la velocidad: mira el ventilador.'}
PREGUNTA_BOTON = {'velocidad': '¿Cambió la velocidad?', 'giro': '¿Empezó o dejó de girar?',
                  'temporizador': '¿Cambió el temporizador o hizo bip?', 'modo': '¿Cambió el modo?',
                  'velocidad_baja': '¿Bajó la velocidad?'}

FREC_MIN, FREC_MAX = 30000, 60000
TOTAL_MAX_US = 1900000          # Android: un transmit no puede pasar de 2 s
LARGO_MAX = 1024
NEC_CAB, NEC_ESP, NEC_PULSO, NEC_CERO, NEC_UNO, PAUSA = 9000, 4500, 560, 560, 1690, 40000
SAM_CAB = 4500


def boton_de(nombre):
    """Nombre de un botón en los archivos de Flipper -> nombre interno o None (lo que no sirve: luz, calor...)."""
    n = re.sub(r'[^a-z0-9]+', '_', str(nombre or '').lower()).strip('_')
    if n in ('power', 'on_off', 'onoff', 'power_toggle', 'pwr', 'power_on_off', 'standby', 'on_standby',
             'power_button', 'on_off_button'):      # 16-11 (app 1.13): + nombres de las fuentes nuevas
        return 'power'
    if n in ('on', 'power_on', 'turn_on'):
        return 'encender'
    if n in ('off', 'power_off', 'turn_off'):
        return 'apagar'
    if n in ('speed_dn', 'speed_down', 'fan_down', 'slower', 'speed_minus', 'speed', 'speed_up', 'fan_up', 'faster',
             'fan_speed', 'speed_plus', 'strength_up', 'wind_speed'):
        return 'velocidad_baja' if n in ('speed_dn', 'speed_down', 'fan_down', 'slower', 'speed_minus') else 'velocidad'
    if n in ('rotate', 'oscillate', 'oscillation', 'osc', 'swing', 'rotation', 'turn', 'horizontal', 'shake',
             'swing_h', 'oscillating', 'rotate_on_off', 'osc_on_off', 'oscilate', 'spin', 'swing_on_off'):
        return 'giro'
    if n in ('timer', 'timer_up', 'on_timer', 'off_timer', 'timer_plus', 'time'):
        return 'temporizador'
    if n in ('mode', 'wind', 'wind_type', 'wind_mode', 'type', 'natural_mode'):
        return 'modo'
    return None


def _bytes_le(v):
    """'04 00 00 00' (Flipper, bytes de menor a mayor) -> 4."""
    try:
        b = [int(x, 16) for x in str(v).split()]
    except ValueError:
        return None
    return sum(x << (8 * i) for i, x in enumerate(b[:4]))


def _bits_lsb(dato, n):
    return [(dato >> i) & 1 for i in range(n)]


def nec_a_patron(direccion, comando, ext=False):
    """NEC (dirección y comando de 8 bits, con su inverso) o NECext (16 + 16 tal cual, como Flipper), bits del MENOS
 significativo al más, 38 kHz: cabecera 9000/4500, bit 560 + 560 (0) | 1690 (1), pulso final y 40 ms."""
    if ext:
        dato = (direccion & 0xFFFF) | ((comando & 0xFFFF) << 16)
    else:
        a, c = direccion & 0xFF, comando & 0xFF
        dato = a | ((~a & 0xFF) << 8) | (c << 16) | ((~c & 0xFF) << 24)
    p = [NEC_CAB, NEC_ESP]
    for b in _bits_lsb(dato, 32):
        p += [NEC_PULSO, NEC_UNO if b else NEC_CERO]
    return p + [NEC_PULSO, PAUSA]


def samsung_a_patron(direccion, comando):
    """Samsung32 (Flipper): dirección 8 bits repetida + comando + su inverso, LSB primero, cabecera 4500/4500."""
    a, c = direccion & 0xFF, comando & 0xFF
    dato = a | (a << 8) | (c << 16) | ((~c & 0xFF) << 24)
    p = [SAM_CAB, SAM_CAB]
    for b in _bits_lsb(dato, 32):
        p += [NEC_PULSO, NEC_UNO if b else NEC_CERO]
    return p + [NEC_PULSO, PAUSA]


def limpiar_patron(p):
    """Duraciones válidas para Android (enteros 1..200000, total < 1,9 s, máx. 1024; termina en pulso o pausa)."""
    out, total = [], 0
    for x in p:
        try:
            v = int(round(float(x)))
        except (TypeError, ValueError):
            return None
        if v <= 0:
            return None
        v = min(v, 200000)
        if total + v > TOTAL_MAX_US or len(out) >= LARGO_MAX:
            break
        out.append(v)
        total += v
    return out if len(out) >= 4 else None


def senal_de(e):
    """Una entrada de un .ir de Flipper ({'type','frequency','data'} o {'protocol','address','command'}) ->
 {'f': frecuencia, 'p': [duraciones]} o None (protocolos que no se usan)."""
    tipo = str(e.get('type', '')).lower()
    if tipo == 'raw':
        try:
            f = int(float(e.get('frequency', 38000)))
        except ValueError:
            return None
        if not FREC_MIN <= f <= FREC_MAX:
            return None
        p = limpiar_patron(str(e.get('data', '')).split())
        return {'f': f, 'p': p} if p else None
    if tipo == 'parsed':
        prot = str(e.get('protocol', '')).strip()
        a, c = _bytes_le(e.get('address', '')), _bytes_le(e.get('command', ''))
        if a is None or c is None:
            return None
        if prot == 'NEC':
            return {'f': 38000, 'p': nec_a_patron(a, c)}
        if prot == 'NECext':
            return {'f': 38000, 'p': nec_a_patron(a, c, ext=True)}
        if prot == 'Samsung32':
            return {'f': 38000, 'p': samsung_a_patron(a, c)}
    return None


def leer_ir(texto):
    """Texto de un .ir de Flipper -> [(nombre, señal)] en orden (lo que no se entiende se salta)."""
    entradas, cur = [], None
    for linea in str(texto or '').splitlines():
        s = linea.strip()
        if not s or s.startswith('#'):
            continue
        k, _, v = s.partition(':')
        k, v = k.strip().lower(), v.strip()
        if k == 'name':
            if cur:
                entradas.append(cur)
            cur = {'name': v}
        elif cur is not None:
            cur[k] = v
    if cur:
        entradas.append(cur)
    out = []
    for e in entradas:
        s = senal_de(e)
        if s:
            out.append((e['name'], s))
    return out


def firma(senal):
    """Huella gruesa para no repetir la misma señal (raw capturada vs NEC calculado): cada duración en 4 tramos."""
    p = (senal or {}).get('p') or []
    t = ''.join('c' if x < 900 else 'm' if x < 2000 else 'l' if x < 6000 else 'L' for x in p[:70])
    return t.rstrip('L')


def agrupar(pares, origen, prefijo):
    """[(nombre, señal)] de un archivo -> controles {'id', 'origen', 'botones': {boton: [señales]}}. Un 'Power'
 empieza un control nuevo (así vienen los archivos universales); lo demás se suma al control de arriba (si se
 repite un botón queda como variante, que se confirma igual con "sí"/"no")."""
    controles, cur = [], None
    for nombre, s in pares:
        b = boton_de(nombre)
        if not b:
            continue
        if cur is None or (b in ('power', 'encender') and (cur['botones'].get('power') or
                                                           cur['botones'].get('encender'))):
            cur = {'id': '%s%03d' % (prefijo, len(controles) + 1), 'origen': origen, 'botones': {}}
            controles.append(cur)
        lista = cur['botones'].setdefault(b, [])
        if firma(s) not in [firma(x) for x in lista]:
            lista.append(s)
    return controles


def senal_busqueda(control):
    """La señal que se prueba en la búsqueda: encendido (o 'encender'; si no, velocidad: hay ventiladores que se
 prenden con ella)."""
    b = control.get('botones') or {}
    for k in ('power', 'encender', 'velocidad'):
        if b.get(k):
            return b[k][0]
    return None


def juntar(listas_de_controles):
    """Une controles de varias fuentes sin repetir la señal de búsqueda; las variantes de botones de un repetido se
 suman al primero."""
    out, por_firma = [], {}
    for controles in listas_de_controles:
        for c in controles:
            s = senal_busqueda(c)
            if not s:
                continue
            f = firma(s)
            if f in por_firma:
                destino = por_firma[f]
                for b, lista in c['botones'].items():
                    ya = destino['botones'].setdefault(b, [])
                    fs = [firma(x) for x in ya]
                    for x in lista:
                        if firma(x) not in fs:
                            ya.append(x)
                            fs.append(firma(x))
                continue
            por_firma[f] = c
            out.append(c)
    return out


def cargar_candidatos(ruta=None):
    try:
        with open(ruta or CANDIDATOS, encoding='utf-8') as f:
            d = json.load(f)
        cs = [c for c in d.get('controles') or [] if isinstance(c, dict) and senal_busqueda(c)]
        return cs
    except Exception:
        return []


def leer_guardado(ruta=None):
    try:
        with open(ruta or GUARDADO, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get('botones'), dict) else None
    except Exception:
        return None


BOTONES_GUARDABLES = ('power', 'encender', 'apagar') + ORDEN_PRUEBA


def senal_valida(s):
    """{'f', 'p'} que Android acepta (30-60 kHz, 4..1024 duraciones enteras de 1..200000 µs, total < 2 s) o None."""
    if not isinstance(s, dict):
        return None
    f, p = s.get('f'), s.get('p')
    if isinstance(f, bool) or not isinstance(f, int) or not FREC_MIN <= f <= FREC_MAX:
        return None
    if not isinstance(p, list) or not 4 <= len(p) <= LARGO_MAX:
        return None
    if any(isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= 200000 for x in p):
        return None
    if sum(p) > 1990000:
        return None
    return {'f': f, 'p': list(p)}


def validar_guardado(d):
    """16-11 (app 1.13): lo que manda la app tras buscar la señal SOLA (POST /ventilador/guardar) -> datos para
 escribir_guardado, o None si algo no calza. Solo botones conocidos y señales válidas; textos cortos."""
    if not isinstance(d, dict) or not isinstance(d.get('botones'), dict):
        return None
    botones = {}
    for k, s in d['botones'].items():
        if k not in BOTONES_GUARDABLES:
            continue
        v = senal_valida(s)
        if v is None:
            return None
        botones[k] = v
    if not any(k in botones for k in ('power', 'encender', 'velocidad')):
        return None
    sin = d.get('sin_confirmar') if isinstance(d.get('sin_confirmar'), list) else []
    fecha = str(d.get('fecha') or '')[:16]
    if not re.match(r'^\d{4}-\d{2}-\d{2}( \d{2}:\d{2})?$', fecha):
        fecha = time.strftime('%Y-%m-%d %H:%M')
    return {'control': str(d.get('control') or '')[:20] or None, 'origen': str(d.get('origen') or '')[:120] or None,
            'fecha': fecha, 'botones': botones,
            'sin_confirmar': [k for k in sin if k in ORDEN_PRUEBA and k not in botones],
            'desde': 'app'}


def escribir_guardado(datos, ruta=None):
    ruta = ruta or GUARDADO
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(datos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


# --------------------------------------------------------------------------------------------- frases por voz
_VENT = r'(?:el |al |mi |del |este )?(?:ventilador|ventila|ventilado|abanico)(?: de torre| airolite)?'
_ANTES = (r'^(?:(?:oye|hey|ya|ahora|y) )?(?:(?:claude|claudia|claude|migu) )?(?:(?:oye|ya|ahora) )?'
          r'(?:(?:me |nos )?(?:puedes|podrias|podis|quieres) |por favor |porfa )?')
_DESPUES = r'(?: (?:por favor|porfa|claude|porfis|po|ahora|altiro|al tiro|ya))*$'
_PRENDER = r'(?:prende|prendeme|prender|prendelo|enciende|enciendeme|encender|enciendelo|prendes|enciendes|prenda|encienda)'
_APAGAR = r'(?:apaga|apagame|apagar|apagalo|apagues|apagas|apague|para|deten|detén)'
_NUM = r'(?P<num>\d{1,2}|un|uno|una|dos|tres|cuatro|cinco|seis|siete|ocho)'
_NUMS = {'un': 1, 'uno': 1, 'una': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8}
_VECES = r'(?: (?:en )?' + _NUM + r'(?: (?:veces|vez|pasos?|niveles?|velocidades?|horas?))?)?'
_NO_ES = re.compile(r'\b(pc|computador|computadora|cpu|grafica|tarjeta|gpu|procesador|notebook|laptop|cooler|'
                    r'gabinete|comprar|compra|cotiza|cotizame|precio|precios|barato|cuesta|tienda|oferta|ofertas|'
                    r'temperatura|nunca)\b')

_RE = [
    ('seguir', re.compile(_ANTES + r'(?:sigue|sigamos|continua|continuemos|vuelve a) (?:buscando|probando|buscar|'
                          r'probar|con) (?:(?:la |las |el |los )?(?:senal|senales|codigo|codigos)(?: del| de)? |la busqueda'
                          r'(?: del| de)? )?' + _VENT + _DESPUES)),
    ('buscar',re.compile(_ANTES + r'(?:busquemos|busca|buscar|buscame|buscale|encuentra|encontremos|encontrar|'
                          r'configura|configuremos|configurar|aprende|aprendamos|conecta|conectemos|conectar|'
                          r'empareja|sincroniza|vamos a buscar|hay que buscar|quiero buscar)'
                          r' (?:(?:la |las |el |los )?(?:senal|senales|codigo|codigos|control)(?: del| de| para el| para)? )?'
                          + _VENT + r'(?: (?:de nuevo|otra vez|denuevo))?' + _DESPUES)),
    ('olvidar', re.compile(_ANTES + r'(?:olvida|olvidate de|borra|elimina) (?:(?:la |las |el |los )?(?:senal|senales|codigo|'
                           r'codigos|control)(?: del| de)? )?' + _VENT + _DESPUES)),
    ('alternar', re.compile(_ANTES + r'(?:' + _PRENDER + r' o ' + _APAGAR + r'|' + _APAGAR + r' o ' + _PRENDER +
                            r'|(?:aprieta|apreta|presiona|toca) (?:el )?boton (?:de )?(?:encendido|encender|power|'
                            r'prender)(?: de| del)?) ' + _VENT + _DESPUES)),
    ('prender', re.compile(_ANTES + _PRENDER + r' ' + _VENT + _DESPUES)),
    ('apagar', re.compile(_ANTES + _APAGAR + r' ' + _VENT + _DESPUES)),
    ('no_girar', re.compile(_ANTES + r'(?:(?:que )?(?:' + _VENT + r' )?(?:deje de girar|no gire|pare de girar|'
                            r'deje de moverse|no se mueva)(?: ' + _VENT + r')?|(?:deja|para) de girar(?: ' + _VENT +
                            r')?|(?:para|deten|quita|quitale|apaga|saca|desactiva) (?:el giro|la oscilacion|el movimiento)'
                            r'(?: del| al| de)? ' + _VENT + r')' + _DESPUES)),
    ('girar', re.compile(_ANTES + r'(?:(?:que )?(?:' + _VENT + r' )?(?:gire|empiece a girar|se mueva|oscile)'
                         r'(?: ' + _VENT + r')?|(?:haz|hace|pon a) girar ' + _VENT + r'|gira ' + _VENT +
                         r'|(?:pon|activa|prende|enciende|ponle) (?:el giro|la oscilacion|el movimiento)(?: del| al| de)? '
                         + _VENT + r')' + _DESPUES)),
    ('velocidad_baja', re.compile(_ANTES + r'(?:(?:baja|bajale|bajar|disminuye|disminuyele|reduce|reducele)'
                                  r'(?: la velocidad)?(?: del| al| de| a)? ' + _VENT +
                                  r'|(?:pon )?' + _VENT + r' mas (?:suave|lento|despacio|bajo)'
                                  r'|(?:pon )?mas (?:suave|lento|despacio) ' + _VENT + r')' + _VECES + _DESPUES)),
    ('velocidad', re.compile(_ANTES + r'(?:(?:sube|subele|subir|aumenta|aumentale|cambia|cambiale|cambiar)'
                             r'(?: la velocidad)?(?: del| al| de| a)? ' + _VENT +
                             r'|(?:pon )?' + _VENT + r' mas (?:fuerte|rapido|alto)'
                             r'|(?:pon )?mas (?:fuerte|rapido) ' + _VENT +
                             r'|velocidad (?:del|al) ventilador)' + _VECES + _DESPUES)),
    ('temporizador', re.compile(_ANTES + r'(?:(?:pon|ponle|activa|programa|aprieta|cambia|cambiale)(?: el)? )?'
                                r'(?:temporizador|timer)(?: del| al| de| para el)? ' + _VENT + _VECES + _DESPUES)),
    ('modo', re.compile(_ANTES + r'(?:(?:cambia|cambiale|pon|ponle|aprieta)(?: el)? )?modo(?: del| al| de)? '
                        + _VENT + _VECES + _DESPUES)),
]
ACCIONES = ('prender', 'apagar', 'alternar', 'velocidad', 'velocidad_baja', 'girar', 'no_girar', 'temporizador', 'modo')
VECES_MAX = 6


def entender(n):
    """n = frase normalizada (minúsculas, sin tildes ni signos) -> (accion, veces) | None. accion: buscar | olvidar |
 prender | apagar | alternar | velocidad | velocidad_baja | girar | no_girar | temporizador | modo."""
    n = re.sub(r'\s+', ' ', str(n or '')).strip(' .,!?¿¡')
    if not n or 'ventila' not in n and 'abanico' not in n:
        return None
    if len(n.split()) > 14 or _NO_ES.search(n) or re.match(r'^(?:no|nunca) ', n):
        return None
    for accion, rx in _RE:
        m = rx.match(n)
        if m:
            veces = 1
            num = m.groupdict().get('num')
            if num:
                veces = int(num) if num.isdigit() else _NUMS.get(num, 1)
            return accion, max(1, min(VECES_MAX, veces))
    return None


# respuestas durante la búsqueda (frase corta; con o sin "Claude")
_LIMPIA = re.compile(r'^(?:(?:oye|ey|hey|ah|eh|ay|claude|claudia|claude|migu)\s+)*|(?:\s+(?:claude|po|porfa|por favor|'
                     r'ya))*$')
_R = [
    ('parar', r'(?:para|parale|pare|detente|deten|stop|alto|basta|ya basta|cancela|cancelalo|termina|terminemos|'
              r'dejalo|deja de buscar|para de buscar|para la busqueda|no busques mas|ya no busques|olvidalo|'
              r'mejor no|mejor despues)(?: la busqueda| de buscar)?'),
    ('anterior', r'(?:(?:era )?(?:el|la) (?:anterior|de antes|que estaba antes)|anterior|uno antes|una antes|atras|'
                 r'vuelve(?: atras)?|retrocede|era antes|antes|el otro de antes)'),
    ('siguiente', r'(?:(?:el|la) (?:siguiente|que sigue|proximo|proxima)|siguiente|uno despues|el de despues|'
                  r'adelante)'),
    ('repite', r'(?:repite|repitela|repitelo|otra vez|de nuevo|denuevo|una vez mas|mandala de nuevo|'
               r'mandala otra vez|no vi|no alcance a ver|no me fije|repitemela)'),
    ('sigue', r'(?:sigue|sigamos|continua|continuemos|sigue buscando|sigamos buscando|sigue probando|dale|'
              r'busca otro|prueba otro)'),
    ('no', r'(?:no|nop|nada|tampoco|no paso nada|no se movio|no funciono|no hizo nada|no reacciono|no cambio|'
           r'ninguno|no sirvio|no es|no era|no era ese|no es ese|no fue)'),
    ('si', r'(?:si|sip|ese|esa|esse|este|esta|ese es|esa es|este es|esta es|ese era|esa era|eso|ahi|ahi esta|ahi si|ese mismo|funciono|se movio|'
           r'se prendio|se apago|se encendio|reacciono|cambio|hizo bip|sono|pito|giro|empezo a girar|dejo de girar|'
           r'listo|bien|perfecto|exacto|correcto|ya esta|si funciono|si cambio|si se movio|si se prendio|'
           r'si se apago|si reacciono|ahi se movio|ahora|ya)'),
]
_R = [(k, re.compile(r'^(?:' + v + r')(?: (?:' + v + r'))?$')) for k, v in _R]


def respuesta_busqueda(n):
    """'si' | 'no' | 'anterior' | 'siguiente' | 'repite' | 'sigue' | 'parar' | None. Frase corta (≤ 7 palabras)."""
    n = re.sub(r'\s+', ' ', str(n or '')).strip(' .,!?¿¡')
    n = _LIMPIA.sub('', n).strip(' ,')
    n = re.sub(r'^si,? ', 'si ', n)
    if not n or len(n.split()) > 7:
        return None
    for k, rx in _R:
        if rx.match(n):
            return k
    return None


# --------------------------------------------------------------------------------------------- búsqueda
# las preguntas NO usan palabras de respuesta ("reaccionó", "se movió"): si el micrófono capta la voz de Claude,
# su eco no cuenta como "sí"
PREGUNTA_CONFIRMAR = '¿Hizo algo el ventilador?'
FRASE_SIN_CELULAR = 'Tu celular no está conectado, no puedo mandar la señal al ventilador.'
FRASE_APAGADO = 'Lo del ventilador está apagado en los ajustes.'
FRASE_PRIMERO = 'Primero busquemos la señal: di "busquemos la señal del ventilador".'
FRASE_SIN_CANDIDATOS = 'No tengo la lista de señales de ventiladores para probar.'
FRASE_SIN_EMISOR = 'Tu celular dice que no tiene emisor infrarrojo, así que no pude mandar la señal al ventilador.'
FRASE_FALLO = 'El celular no pudo mandar la señal al ventilador.'
FRASE_OLVIDE = 'Listo, olvidé la señal del ventilador. Para buscarla de nuevo di "busquemos la señal del ventilador".'
FRASE_NADA_QUE_OLVIDAR = 'No tenía guardada ninguna señal del ventilador.'
FRASES_OK = {'prender': 'Listo, le mandé el botón de encendido al ventilador.',
             'apagar': 'Listo, le mandé el botón de apagado al ventilador.',
             'alternar': 'Listo, le apreté el botón de encendido al ventilador.',
             'velocidad': 'Listo, le cambié la velocidad al ventilador.',
             'velocidad_baja': 'Listo, le bajé la velocidad al ventilador.',
             'girar': 'Listo, le apreté el botón de giro.', 'no_girar': 'Listo, le apreté el botón de giro.',
             'temporizador': 'Listo, le apreté el temporizador al ventilador.',
             'modo': 'Listo, le cambié el modo al ventilador.'}
NOTA_MISMO = {'prender': ' Es el mismo botón para prender y apagar.', 'apagar': ' Es el mismo botón para prender y apagar.',
              'girar': ' Es el mismo botón para girar y para dejar de girar.',
              'no_girar': ' Es el mismo botón para girar y para dejar de girar.'}
CONSEJO = ' Apunta el celular al ventilador si no reacciona.'
BOTON_DE_ACCION = {'velocidad': 'velocidad', 'velocidad_baja': 'velocidad_baja', 'girar': 'giro', 'no_girar': 'giro',
                   'temporizador': 'temporizador', 'modo': 'modo'}


def boton_para(accion, botones):
    """(boton, nota) para una orden con lo guardado; boton None si ese control no lo tiene."""
    botones = botones or {}
    if accion in ('prender', 'apagar', 'alternar'):
        discreto = {'prender': 'encender', 'apagar': 'apagar'}.get(accion)
        if discreto and botones.get(discreto):
            return discreto, ''
        if botones.get('power'):
            return 'power', NOTA_MISMO.get(accion, '')
        if accion == 'alternar' and botones.get('encender'):
            return 'encender', ''
        return None, ''
    b = BOTON_DE_ACCION.get(accion)
    if b and botones.get(b):
        return b, NOTA_MISMO.get(accion, '')
    return None, ''


def frase_sin_boton(accion, botones):
    if accion == 'velocidad_baja' and (botones or {}).get('velocidad'):
        return ('Tu control no tiene botón para bajar la velocidad: el de velocidad va pasando por todas. '
                'Di "sube la velocidad del ventilador" hasta llegar a la que quieras.')
    nombre = {'girar': 'giro', 'no_girar': 'giro', 'velocidad': 'velocidad', 'velocidad_baja': 'bajar la velocidad',
              'temporizador': 'temporizador', 'modo': 'modo'}.get(accion, 'encendido')
    return ('No encontré el botón de %s en tu control. Si quieres, buscamos de nuevo: di "busquemos la señal del '
            'ventilador".' % nombre)


class Buscador:
    """La búsqueda de la señal. `enviar(senal, accion, info)` manda a la app (devuelve False si no hay celular);
 `decir(frase)`; `esperar_voz()` bloquea hasta que Claude calle; `guardar(datos)`; `log(texto)`. `ahora` y
 `dormir` se pueden cambiar en las pruebas. Todo lo largo corre en hilos propios (`_gen` cancela lo viejo)."""

    def __init__(self, enviar, decir, guardar=None, esperar_voz=None, log=None, candidatos=None, paso_s=3.0,
                 inicio_s=1.5, retraso_voz_s=1.5, retraso_boton_s=0.6, ahora=None, dormir=None, hilos=True,
                 max_variantes=5):
        self.max_variantes = max(1, int(max_variantes))
        self.enviar = enviar
        self.decir = decir
        self.guardar = guardar or (lambda d: None)
        self.esperar_voz = esperar_voz or (lambda: None)
        self.log = log or (lambda t: None)
        self._candidatos = candidatos
        self.paso_s, self.inicio_s = float(paso_s), float(inicio_s)
        self.retraso_voz_s, self.retraso_boton_s = float(retraso_voz_s), float(retraso_boton_s)
        self.ahora = ahora or time.time
        self.dormir = dormir or time.sleep
        self.hilos = hilos
        self._lock = threading.RLock()
        self._gen = 0
        self.etapa = None          # None | 'buscando' | 'confirmar' | 'prendido' | 'boton' | 'pausa'
        self.lista = []
        self.i = -1                # último candidato enviado
        self.enviados = []         # [(t, i)]
        self.probar = []           # candidatos a confirmar (índices)
        self.conf = None
        self.control = None
        self.botones_ok = {}
        self.pendientes = []       # botones por probar [(boton, [señales])]
        self.boton = None
        self.variante = 0
        self.t_cambio = 0.0

    # --- estado
    def activa(self):
        return self.etapa in ('buscando', 'confirmar', 'prendido', 'boton')

    def candidatos(self):
        if self._candidatos is None:
            self._candidatos = cargar_candidatos()
        return self._candidatos

    def info(self, texto=''):
        """Lo que ve la app (pantalla de búsqueda)."""
        d = {'activa': self.activa(), 'etapa': self.etapa or '', 'i': self.i + 1, 'total': len(self.lista),
             'texto': texto}
        if self.etapa == 'confirmar' and self.conf is not None:
            d['probando'] = self.conf + 1
        if self.etapa == 'boton' and self.boton:
            d['boton'] = NOMBRES.get(self.boton, self.boton)
        return d

    def _correr(self, fn, *args):
        with self._lock:
            self._gen += 1
            gen = self._gen
        if self.hilos:
            threading.Thread(target=fn, args=(gen,) + args, daemon=True, name='ventilador_ir').start()
        else:
            fn(gen, *args)
        return gen

    def _vigente(self, gen):
        return gen == self._gen

    def _mandar(self, senal, accion, texto=''):
        try:
            return self.enviar(senal, accion, self.info(texto)) is not False
        except Exception as e:
            self.log('Ventilador: no pude mandar la señal (%s)' % e)
            return False

    # --- empezar / parar
    def empezar(self, desde=0):
        cs = self.candidatos()
        if not cs:
            return FRASE_SIN_CANDIDATOS
        if desde >= len(cs):
            desde = 0                      # ya se probaron todas: de nuevo desde la primera
        with self._lock:
            self.lista = cs
            self.i = max(-1, desde - 1)
            self.enviados, self.probar, self.conf, self._tope = [], [], None, -1
            self.control, self.botones_ok, self.pendientes, self.boton = None, {}, [], None
            self.etapa = 'buscando'
        restan = len(cs) - (self.i + 1)
        minutos = max(1, int(round(restan * self.paso_s / 60.0)))
        self.log('Ventilador: busco la señal (%d candidatos, desde el %d)' % (len(cs), self.i + 2))
        self._correr(self._bucle, self.inicio_s)
        return ('Vamos. Deja el ventilador enchufado y apagado, y apunta el celular hacia él. Voy a probar %d señales,'
                ' una cada %d segundos (unos %d minutos). Cuando el ventilador se prenda o haga bip, di "ese" o aprieta'
                ' "¡Se movió!" en la app. Para terminar, di "para".'
                % (restan, int(round(self.paso_s)), minutos))

    def parar(self, decir=True):
        with self._lock:
            self._gen += 1
            antes, self.etapa = self.etapa, ('pausa' if self.etapa == 'buscando' or self.etapa == 'confirmar'
                                             else None)
        self.log('Ventilador: búsqueda parada (iba en %d de %d)' % (self.i + 1, len(self.lista)))
        if antes in ('prendido', 'boton'):
            return self._terminar(decir=decir, gen=None)
        if decir:
            return ('Listo, paré la búsqueda en la señal %d de %d. Para seguir donde quedé, di "sigue buscando la señal'
                    ' del ventilador".' % (self.i + 1, len(self.lista)))
        return ''

    # --- la búsqueda
    def _bucle(self, gen, espera):
        self.dormir(0.5)            # que alcance a encolarse la frase de inicio...
        self.esperar_voz()          # ...y que Claude termine de decirla antes de la 1.ª señal
        self.dormir(espera)
        while self._vigente(gen) and self.etapa == 'buscando':
            with self._lock:
                if not self._vigente(gen):
                    return
                self.i += 1
                if self.i >= len(self.lista):
                    self.etapa = 'pausa'
                    self.i = len(self.lista) - 1
                    fin = True
                else:
                    fin = False
                    self.enviados.append((self.ahora(), self.i))
                    self.enviados = self.enviados[-12:]
            if fin:
                self.log('Ventilador: probé los %d candidatos sin respuesta' % len(self.lista))
                self.decir('Probé las %d señales y el ventilador no reaccionó con ninguna. Si quieres, probamos de '
                           'nuevo más cerca: di "busquemos la señal del ventilador".' % len(self.lista))
                self.enviar_estado('Terminé sin encontrarla')
                return
            if not self._mandar(senal_busqueda(self.lista[self.i]), 'buscar',
                                'Probando %d de %d' % (self.i + 1, len(self.lista))):
                with self._lock:
                    self.etapa = 'pausa'
                    self.i -= 1
                self.decir('Se cortó la conexión con tu celular: paré la búsqueda. Cuando vuelva, di "sigue buscando '
                           'la señal del ventilador".')
                return
            self.dormir(self.paso_s)

    def enviar_estado(self, texto=''):
        try:
            self.enviar(None, 'estado', self.info(texto))
        except Exception:
            pass

    def _elegir(self, retraso):
        """El candidato que probablemente movió al ventilador: el último enviado `retraso` s antes de la respuesta."""
        t = self.ahora() - retraso
        previos = [i for (ti, i) in self.enviados if ti <= t]
        if previos:
            return previos[-1]
        return self.enviados[0][1] if self.enviados else max(0, self.i)

    # --- respuestas
    def responder(self, que, desde_app=False):
        """que = 'si'|'no'|'anterior'|'siguiente'|'repite'|'sigue'|'parar'. Devuelve la frase a decir ('' = nada),
 o None si no corresponde ahora."""
        if que == 'parar':
            return self.parar() if (self.activa() or self.etapa == 'pausa') else None
        if self.etapa == 'buscando':
            if que in ('si', 'anterior', 'repite'):
                c = self._elegir(self.retraso_boton_s if desde_app else self.retraso_voz_s)
                if que == 'anterior':
                    c = max(0, c - 1)
                self._a_confirmar(c)
                return ''
            if que in ('no', 'siguiente', 'sigue'):
                return ''
            return None
        if self.etapa == 'pausa':
            if que == 'sigue':
                return self.empezar(self.i + 1)
            return None
        if self.etapa == 'confirmar':
            if que == 'si':
                self._encontrado()
                return ''
            if que == 'repite':
                self._correr(self._probar_uno, self.conf, False)
                return ''
            if que in ('anterior', 'siguiente'):
                c = self.conf + (-1 if que == 'anterior' else 1)
                if 0 <= c < len(self.lista):
                    self.conf = c
                    self._correr(self._probar_uno, c, True)
                    return ''
                return 'No hay otra señal para ese lado.'
            if que in ('no', 'sigue'):
                return self._siguiente_a_confirmar()
            return None
        if self.etapa == 'prendido':
            if que == 'si':
                self._correr(self._probar_botones)
                return ''
            if que == 'no':
                self._correr(self._prender_y_seguir)
                return ''
            if que in ('sigue', 'siguiente'):
                self._correr(self._probar_botones)
                return ''
            return None
        if self.etapa == 'boton':
            if que == 'si':
                self._boton_ok()
                return ''
            if que in ('no', 'siguiente', 'sigue'):
                self._boton_no()
                return ''
            if que == 'repite':
                self._correr(self._mandar_boton, False)
                return ''
            return None
        return None

    def _a_confirmar(self, c):
        with self._lock:
            self.etapa = 'confirmar'
            vistos = []
            for k in (c, c - 1, c + 1, c - 2):
                if 0 <= k < len(self.lista) and k not in vistos:
                    vistos.append(k)
            self._tope = max(vistos + [c])     # al seguir buscando, desde el que sigue a lo ya confirmado
            self.conf = vistos.pop(0) if vistos else c
            self.probar = vistos
        self.log('Ventilador: dijiste "ese": confirmo el candidato %d (%s)' % (self.conf + 1,
                                                                             self.lista[self.conf].get('id')))
        self._correr(self._probar_uno, self.conf, True)

    def _siguiente_a_confirmar(self):
        with self._lock:
            if self.probar:
                self.conf = self.probar.pop(0)
                c = self.conf
            else:
                c = None
        if c is not None:
            self._correr(self._probar_uno, c, True)
            return ''
        hasta = max(self.i, self.conf or 0, getattr(self, '_tope', -1))
        with self._lock:
            self.etapa = 'buscando'
            self.i = hasta
            self.enviados = []
        self._correr(self._bucle, 4.0)
        return 'Ok, sigo buscando desde la señal %d.' % (hasta + 2)

    def _probar_uno(self, gen, c, avisar):
        if avisar:
            self.decir('Para confirmar, mando otra vez la señal %d: mira el ventilador.' % (c + 1))
        else:
            self.decir('Va de nuevo.')
        self.esperar_voz()
        self.dormir(0.6)
        if not self._vigente(gen):
            return
        if not self._mandar(senal_busqueda(self.lista[c]), 'buscar', 'Confirmando la señal %d' % (c + 1)):
            self.decir(FRASE_SIN_CELULAR)
            return
        self.dormir(1.5)
        if self._vigente(gen):
            self.decir(PREGUNTA_CONFIRMAR)

    def _encontrado(self):
        c = self.lista[self.conf]
        with self._lock:
            self.control = c
            b = c.get('botones') or {}
            clave = 'power' if b.get('power') else 'encender' if b.get('encender') else 'velocidad'
            self.botones_ok = {clave: senal_busqueda(c)}
            if b.get('apagar'):
                self.botones_ok['apagar'] = b['apagar'][0]
            self.pendientes = [(k, list(b[k])[:self.max_variantes]) for k in ORDEN_PRUEBA
                               if b.get(k) and k not in self.botones_ok]
            self.etapa = 'prendido' if self.pendientes else None
        self._guardar()
        self.log('Ventilador: ¡encontrada! control %s (%s); botones por probar: %s'
                 % (c.get('id'), c.get('origen'), ', '.join(k for k, _ in self.pendientes) or 'ninguno'))
        if self.pendientes:
            self.decir('¡Encontré la señal del ventilador! Ahora pruebo los otros botones de ese control. '
                       '¿El ventilador quedó prendido?')
            self.enviar_estado('¡Encontrada!')
        else:
            self._terminar()

    def _prender_y_seguir(self, gen):
        self.decir('Lo prendo.')
        self.esperar_voz()
        if not self._vigente(gen):
            return
        clave = 'power' if 'power' in self.botones_ok else next(iter(self.botones_ok))
        self._mandar(self.botones_ok[clave], 'prender', 'Prendiendo')
        self.dormir(2.0)
        if self._vigente(gen):
            self._probar_botones(gen)

    def _probar_botones(self, gen):
        with self._lock:
            if not self._vigente(gen):
                return
            if not self.pendientes:
                self.etapa = None
                fin = True
            else:
                fin = False
                self.boton, lista = self.pendientes[0]
                self.variante = 0
                self.etapa = 'boton'
        if fin:
            self._terminar()
            return
        self.decir(AVISO_BOTON.get(self.boton, 'Ahora otro botón.'))
        self._mandar_boton(gen, True)

    def _mandar_boton(self, gen, primera=True):
        if not primera:
            self.decir('Va de nuevo.')
        self.esperar_voz()
        self.dormir(0.6)
        if not self._vigente(gen) or self.etapa != 'boton' or not self.pendientes:
            return
        boton, lista = self.pendientes[0]
        s = lista[min(self.variante, len(lista) - 1)]
        if not self._mandar(s, 'probar', 'Probando: %s' % NOMBRES.get(boton, boton)):
            self.decir(FRASE_SIN_CELULAR)
            return
        self.dormir(1.5)
        if self._vigente(gen):
            self.decir(PREGUNTA_BOTON.get(boton, '¿Funcionó?'))

    def _boton_ok(self):
        with self._lock:
            boton, lista = self.pendientes.pop(0)
            self.botones_ok[boton] = lista[min(self.variante, len(lista) - 1)]
        self._guardar()
        self.log('Ventilador: botón %s confirmado' % boton)
        self._correr(self._probar_botones)

    def _boton_no(self):
        with self._lock:
            boton, lista = self.pendientes[0]
            self.variante += 1
            otra = self.variante < len(lista)
            if not otra:
                self.pendientes.pop(0)
        if otra:
            self.log('Ventilador: botón %s, pruebo la variante %d' % (boton, self.variante + 1))
            self.decir('Pruebo otra señal para ese botón.')
            self._correr(self._mandar_boton, True)
        else:
            self.log('Ventilador: botón %s sin confirmar (queda sin usar)' % boton)
            self._correr(self._probar_botones)

    def _guardar(self):
        c = self.control or {}
        datos = {'control': c.get('id'), 'origen': c.get('origen'), 'fecha': time.strftime('%Y-%m-%d %H:%M'),
                 'botones': dict(self.botones_ok),
                 'sin_confirmar': [k for k in ORDEN_PRUEBA if (c.get('botones') or {}).get(k)
                                   and k not in self.botones_ok]}
        try:
            self.guardar(datos)
        except Exception as e:
            self.log('Ventilador: no pude guardar (%s)' % e)

    def _terminar(self, decir=True, gen=None):
        with self._lock:
            self.etapa = None
            self.boton = None
            self.pendientes = []
        self._guardar()
        nombres = {'velocidad': 'cambiar la velocidad', 'giro': 'hacerlo girar', 'temporizador': 'el temporizador',
                   'modo': 'cambiar el modo', 'velocidad_baja': 'bajar la velocidad'}
        hay = [nombres[k] for k in ORDEN_PRUEBA if k in self.botones_ok]
        frase = 'Listo, guardé el control del ventilador: ya puedo prenderlo y apagarlo'
        frase += (', ' + ', '.join(hay[:-1]) + (' y ' if len(hay) > 1 else '') + hay[-1]) if hay else ''
        frase += '. Dime por ejemplo "prende el ventilador" o "sube la velocidad del ventilador".'
        self.enviar_estado('Guardado')
        if decir:
            self.decir(frase)
        return ''
