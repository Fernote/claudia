"""Aire de la pieza (26-11, _antes_aire_20261126): aire acondicionado portátil Klyma KÖLD 9WF (ES o PRO, 9.000 BTU,
WiFi con la app Tuya Smart Life). Control LOCAL con tinytuya, igual que las luces de la pieza (luces_pieza.py). 0 tokens.

APAGADO hasta que el usuario lo conecte: config "aire_pieza" false -> "El aire de la pieza aún no está conectado."
Datos del aparato: config "aire_dispositivo" {id, ip, version} (no secretos) + la llave local en
claves\\aire_tuya.json {"id", "ip", "local_key", "version"} (SECRETA: nunca en config.json ni en los registros; el
guardia prohíbe a Claude leer claves\\ y "aire_tuya"/"local_key"). Primera conexión: herramientas\\aire_configurar.py.

Data points (DP) de los aires Tuya (categoría "kt"); por defecto 1 encendido, 2 temperatura pedida, 3 temperatura de
la pieza, 4 modo, 5 velocidad. Cada fabricante cambia algo: se corrige en config sin tocar código:
 "aire_dps" {"encendido": "1", "temp_obj": "2", "temp_actual": "3", "modo": "4", "velocidad": "5"}
 "aire_modos" {"frio": "cold", "ventilador": "wind", "seco": "wet", "auto": "auto"} (01-12: calor nunca)
 "aire_velocidades" {"baja": "low", "media": "mid", "alta": "high", "auto": "auto"}
 "aire_escala_temp" "auto" | 1 | 10 (algunos mandan 230 = 23,0 °C; "auto" lo deduce del estado)
 "aire_temp_min"/"aire_temp_max" 16/31, "aire_calor" ya no se usa (01-12: calor bloqueado).
El temporizador ("apaga el aire en una hora") lo lleva Claude (no el aparato): memoria\\aire_pieza.json "apagar_a".
02-12 (app 1.31, _antes_temporizador_aire_20261202): si el aire se apaga A MANO antes de la hora (control remoto, Smart
Life), el temporizador se quita solo (así no lo apaga de sorpresa si después lo vuelven a prender). Mientras haya
temporizador se lee el aire cada `aire_timer_vigilar_min` (3; 0 = no vigilar) y cualquier lectura sirve (leer()).
Solo se quita si el aire estuvo prendido con el temporizador puesto ("apagar_visto_prendido").
02-12 tarde (_antes_timer_aparato_20261202): el aparato NO tiene temporizador propio por wifi (DP 1-5, 14 bloqueo,
15 sleep, 19 'c' unidad, 22 fallas, 101-104 sin cuenta regresiva) y la llave de la nube Tuya no está guardada: con el
PC (o Claudia) apagado el temporizador no se cumple. `Aire.al_apagar_pc(motivo)` + config `aire_timer_al_apagar`
("avisar" defecto | "apagar" | "nada"): al cerrar Claudia o apagar el PC con un temporizador pendiente, avisa o apaga
el aire (solo apaga). Lo llama claudia.py (`aire_al_cerrar`).

Partes:
 entender(texto, activo=False) -> None | dict {'accion': ...} (pura, sin red)
 Aire -> hace la orden en un aparato (real = AparatoAire; en pruebas uno falso).
Prueba: pruebas\\prueba_aire_pieza.py (aparato falso, sin red).
"""
import json
import os
import re
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CLAVES_PATH = os.path.join(BASE, 'claves', 'aire_tuya.json')
ESTADO_PATH = os.path.join(BASE, 'memoria', 'aire_pieza.json')

FRASE_APAGADO = ('El aire de la pieza aún no está conectado. Falta que lo agregues en la app Smart Life, con la '
                 'misma cuenta de las luces, y que después me digas: Claude, conecta el aire.')   # 26-11 aire_auto
FRASE_AUTO_NO_LISTO = 'El automático del aire se activa cuando reinicies Claudia.'
FRASE_SIN_LLAVE = ('El aire de la pieza está activado, pero me faltan sus datos. Pídele a Claude Code que te ayude '
                   'a conectarlo.')
FRASE_CONECTAR = ('Para conectarlo, abre Claude Code en la carpeta de Claudia y dile: conecta el aire de la pieza. '
                  'Los pasos están en informes, aire de la pieza.')
FRASE_FALLO = 'Uy, no pude hablar con el aire. ¿Está enchufado y con wifi?'
FRASE_FALTA = 'Dime qué hago con el aire: prenderlo, apagarlo, una temperatura o un modo.'
# 01-12 (_antes_aire_sin_calor_20261201): el usuario: "sácale la opción de calor, no existe en este aire". El modo calor
# queda FUERA siempre (ES o PRO, con o sin "aire_calor"): se entiende la frase (para no ir a Claude) pero no se manda.
FRASE_SIN_CALOR = 'Tu aire no tiene modo calor; solo frío, ventilador, deshumidificar o automático.'
MODOS_PERMITIDOS = frozenset(('frio', 'ventilador', 'seco', 'auto'))   # 'seco' además depende de aire_sin_seco
FRASE_NO_CAMBIO = 'Le mandé la orden, pero el aire no cambió. '   # 28-11 noche: el aparato ignoró los valores
# 28-11 (_antes_aire_sin_dyr_20261128): config "aire_sin_seco" true (defecto) = el modo deshumidificar ('Dyr') está
# BLOQUEADO (el usuario no quiere que junte agua). Por voz o la app se niega; aire_auto.py lo saca si lo ponen con el
# control remoto (historial "Aire sin modo deshumidificar (28-11)").
FRASE_SIN_SECO = ('Tienes bloqueado el modo deshumidificar, para que el aire no junte agua. Si quieres, lo dejo en '
                  'frío o en ventilador.')


# 02-12 (_antes_timer_aparato_20261202): temporizador pendiente al cerrar Claudia / apagar el PC (ver al_apagar_pc)
MODOS_AL_APAGAR = ('avisar', 'apagar', 'nada')
FRASE_AVISO_AL_CERRAR = ('Ojo: el aire tiene temporizador para las %s, pero con el PC apagado no lo puedo apagar. '
                         'Si quieres que se apague igual, ponle el temporizador del control remoto o una '
                         'programación en Smart Life.')
FRASE_APAGUE_AL_CERRAR = ('Apagué el aire, que tenía temporizador para las %s, porque con el PC apagado no podría '
                          'apagarlo.')


def modo_al_apagar(cfg):
    m = str((cfg or {}).get('aire_timer_al_apagar') or 'avisar').strip().lower()
    return m if m in MODOS_AL_APAGAR else 'avisar'


def modo_permitido(orden):
    """01-12: False si la orden (o la orden programada dentro) pide un modo que el aire no tiene (calor)."""
    for o in (orden or {}, (orden or {}).get('orden') or {}):
        if isinstance(o, dict) and o.get('modo') and o.get('modo') not in MODOS_PERMITIDOS:
            return False
    return True


def seco_bloqueado(cfg):
    """True si el modo deshumidificar está bloqueado (config "aire_sin_seco"; sin la clave = bloqueado)."""
    return (cfg or {}).get('aire_sin_seco') is not False


class NoCambio(RuntimeError):
    """El aire contestó, pero al releerlo no tenía lo que se le mandó (28-11: ignoraba 'wind'/'low' en silencio)."""

DPS = {'encendido': '1', 'temp_obj': '2', 'temp_actual': '3', 'modo': '4', 'velocidad': '5',
       'sleep': '15'}   # 29-11: DP 15 = SLEEP del Klyma (con él puesto el aire IGNORA los cambios de velocidad)
FRASE_RAPIDO = 'Enfriando a full; lo apago en %s.'           # 29-11 "enfría rápido"
FRASE_RAPIDO_FIN = ' Ya no lo apago solo.'                   # otra orden de aire durante el enfriado rápido
FRASE_SLEEP_ON = 'Listo, aire en modo sleep.'                 # 04-12 el sleep del aparato (DP 15)
FRASE_SLEEP_APAGADO = 'El aire está apagado. Préndelo primero y después le pongo el modo sleep.'
# 04-12 (_antes_aire_sleep2_20261204): en ventilador (o seco) el Klyma "acepta" el sleep (reporta DP 15 = True)
# pero NO lo usa (tampoco con el control remoto): no se manda y se pregunta si pasarlo a frío
FRASE_SLEEP_SIN_FRIO = 'En %s el aire no usa el modo sleep: solo funciona en frío. ¿Lo paso a frío?'
MODOS_SIN_SLEEP = ('ventilador', 'seco')
MODOS = {'frio': 'cold', 'ventilador': 'wind', 'seco': 'wet', 'auto': 'auto'}   # 01-12: sin 'calor' (ver arriba)
VELOCIDADES = {'baja': 'low', 'media': 'mid', 'alta': 'high', 'auto': 'auto'}
ORDEN_VEL = ['baja', 'media', 'alta']
# valores que mandan otros aires Tuya para lo mismo (para entender el estado aunque el config no los nombre)
_MODOS_ALIAS = {'frio': ('cold', 'cool', 'cooling', 'cold_mode'), 'ventilador': ('wind', 'fan', 'fan_only', 'air'),
                'seco': ('wet', 'dry', 'dehum', 'dehumidify'), 'calor': ('hot', 'heat', 'heating'),
                'auto': ('auto', 'smart')}
_VEL_ALIAS = {'baja': ('low', '1', 'level_1'), 'media': ('mid', 'middle', 'medium', '2', 'level_2'),
              'alta': ('high', 'strong', '3', 'level_3'), 'auto': ('auto',)}
DECIR_MODO = {'frio': 'frío', 'ventilador': 'ventilador', 'seco': 'deshumidificar', 'calor': 'calor',
              'auto': 'automático'}


def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = t.replace('°', ' grados ').replace('º', ' grados ')
    t = re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9ñ ]+', ' ', t)).strip()
    # 28-11: "20grados" pegado y muletillas ("ponlo wn 20 grados", "pon el aire a 22") no tapan la temperatura
    t = re.sub(r'(\d)(?=grados?\b)', r'\1 ', t)
    # 29-11 (_antes_aire_programado_20261129): "por 30min", "en 1hora", "en 2hrs" pegados = un plazo
    t = re.sub(r'(\d)(?=(?:min|mins|minutos?|hrs?|horas?)\b)', r'\1 ', t)
    t = re.sub(r'\b(\d{1,3}) hrs?\b', r'\1 horas', t)
    t = re.sub(r'\b(?:wn|weon|wena|po|cachai|oe)\b', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ----------------------------------------------------------------- entender frases (pura)
# "el aire" (singular: "los aires" son las ofertas de aires_ofertas.py), "aire acondicionado", "climatizador"
_OBJETO = re.compile(r'\b(?:el|al|del|mi|tu|este) aire(?: acondicionado)?\b|\baire acondicionado\b|^aire\b|'
                     r'\b(?:el|al|del) (?:acondicionado|climatizador|klyma|klima)\b|\baire de (?:la|mi) pieza\b')
_NO = re.compile(r'\b(aires|ofertas?|precios?|descuentos?|revisa|reviza|busca|buscame|actualiza|actualizame|refresca|'
                 r'compra|comprar|compre|cotiza|cotizame|cuesta|costo|barato|baratos|tienda|vigila|vigilar|productos|'
                 r'lista|agrega|anade|freidora|calidad|contaminacion|aire libre|tomar aire|tomar el aire|respirar|'
                 r'falta el aire|corriente de aire|en el aire|al aire libre|aire fresco|'
                 # recordatorios y tareas programadas ("recuérdame apagar el aire a las 3") no son para ahora
                 r'recuerdame|recuerda|recordatorio|avisame|anota|anotame|alarma|cada|todos los dias|manana|'
                 r'a las \d+|mas tarde|nunca)\b')
_CONECTAR = re.compile(r'\b(conecta|conectar|conectame|configura|configurar|vincula|vincular|instala|instalar|'
                       r'empareja|emparejar)\b')
_APAGAR = re.compile(r'\b(apaga|apagar|apagame|apagues|apague|apagalo|apaguen|desconecta)\b')
_PRENDER = re.compile(r'\b(prende|prender|prendeme|prendelo|prendas|enciende|encender|enciendeme|enciendelo|'
                      r'vuelve a prender|vuelve a encender|activa|activame)\b')
_PREGUNTA = re.compile(r'\b(a cuanto (?:esta|tienes|tengo|quedo)|como esta|esta prendido|esta encendido|esta apagado|'
                       r'que temperatura|cuanta temperatura|cuantos grados|en que modo|que modo|cuanto marca|'
                       r'que marca|como (?:lo )?tienes)\b')
_TEMP_PAL = {'dieciseis': 16, 'diecisiete': 17, 'dieciocho': 18, 'diecinueve': 19, 'veinte': 20, 'veintiuno': 21,
             'veintiun': 21, 'veintidos': 22, 'veintitres': 23, 'veinticuatro': 24, 'veinticinco': 25,
             'veintiseis': 26, 'veintisiete': 27, 'veintiocho': 28, 'veintinueve': 29, 'treinta y uno': 31,
             'treinta y dos': 32, 'treinta': 30}
_TN = r'(\d{2}|' + '|'.join(sorted(_TEMP_PAL, key=len, reverse=True)) + r')'
_NO_PLAZO = r'(?! (?:minutos?|mins?|horas?|segundos?))'      # "en 30 minutos" es un plazo, no 30 grados
_RE_TEMP = re.compile(r'\b(?:a|en|al|con) ' + _TN + r'\b' + _NO_PLAZO + r'(?: grados?)?|\b' + _TN + r' grados?\b|'
                      r'\btemperatura (?:a |en |de )?' + _TN + r'\b' + _NO_PLAZO)
_MODO_RE = [
    ('ventilador', re.compile(r'\b(?:modo |en |de |como |a )(?:ventilador|ventilacion|ventilar|solo aire|abanico)\b|'
                              r'\bsolo (?:ventilador|ventilar|que ventile)\b|\bque (?:solo )?ventile\b')),
    ('seco', re.compile(r'\b(?:deshumidific\w*|deshumedec\w*|modo seco|en seco|quita(?:le)? la humedad|'
                        r'saca(?:le)? la humedad|modo humedad|modo deshumid\w*)\b')),
    ('calor', re.compile(r'\b(?:modo calor|en calor|a calor|modo calefaccion|calefaccion|que caliente|calentar|'
                         r'calienta|modo calefactor|calefactor|modo heat|en heat)\b')),
    # 01-12 (_antes_aire_modos_20261201): "cámbialo a frío", y como en los controles remotos "modo aire
    # (acondicionado)" / "modo cool" = FRÍO ("modo SOLO aire" sigue siendo ventilador: va antes en esta lista)
    ('frio', re.compile(r'\b(?:modo frio|en frio|al? frio|que enfrie|enfria|enfriar|modo enfriar|refrigerar|'
                        r'modo refrigeracion|modo (?:aire(?: acondicionado)?|cool|cooling|cold|enfriamiento)|'
                        r'en (?:cool|cooling))\b')),
    ('auto', re.compile(r'\b(?:modo auto|en auto)\b')),   # 26-11: "automático" = el automático de Claude (aire_auto)
]
# 01-12: respuesta SUELTA a "¿frío, calor o ventilador?" (pregunta del aire o del intérprete), con los errores
# típicos de Whisper ("Prío.", "calo"). Solo se usa con una pregunta del aire abierta (claudia.py 'aire_modo').
_RESP_MODO = [
    ('ventilador', r'(?:solo )?(?:ventilador|ventilado|ventila|ventilar|ventilacion|abanico)|solo aire'),
    ('seco', r'deshumidific\w*|deshumidificador|seco'),
    ('calor', r'calor|calo|calol|kalor|calefaccion|calefactor|caliente|heat'),
    ('frio', r'frio|frios|fria|prio|brio|frio frio|aire acondicionado|aire|cool|cooling|cold|enfriar|enfria|'
             r'refrigerar|helado'),
    ('auto', r'auto'),
    ('claude_auto', r'automatico|automatica|en automatico'),
]
_RESP_MODO_RE = re.compile(
    r'(?:(?:si|ya|ok|okey|dale|mejor|ehh?|em+|este) )*'
    r'(?:(?:ponlo|ponle|pon|ponmelo|dejalo|deja|cambialo|cambia|pasalo|en|a|al|el|la|modo|de|por favor|porfa) )*'
    r'(?P<m>' + '|'.join('(?:%s)' % p for _k, p in _RESP_MODO) + r')'
    r'(?: (?:por favor|porfa|porfis|no mas|nomas|mejor|igual|nada mas))?')


def respuesta_modo(texto):
    """01-12: "frío" / "Prío." / "en calor" / "ventilador porfa" sueltos (tras una pregunta del aire) -> la orden
 ({'accion': 'ajustar', 'modo': m} o {'accion': 'auto_on'} para "automático" = el automático de Claude); None si
 la frase es otra cosa (pedido nuevo)."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ya) )?(?:claude|migu)\b ?', '', n).strip()
    if not n or len(n.split()) > 6:
        return None
    m = _RESP_MODO_RE.fullmatch(n)
    if not m:
        return None
    w = m.group('m')
    for modo, p in _RESP_MODO:
        if re.fullmatch(p, w):
            return {'accion': 'auto_on'} if modo == 'claude_auto' else {'accion': 'ajustar', 'modo': modo}
    return None


def respuesta_sleep_frio(texto):
    """04-12: respuesta a "¿Lo paso a frío?" (tras pedir el sleep en ventilador/seco). "sí" / "dale" / "frío" ->
 la orden frío + sleep; "no" -> 'no'; otra cosa -> None (pedido nuevo)."""
    try:
        import si_no
    except ImportError:
        si_no = None
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ya) )?(?:claude|migu)\b ?', '', n).strip()
    if not n:
        return None
    orden = {'accion': 'ajustar', 'modo': 'frio', 'sleep': True}
    if si_no is not None:
        if si_no.no(n, r'no|nop|mejor no|dejalo|deja(?:lo)? asi|asi esta bien|nada'):
            return 'no'
        if si_no.si(n, r'si|sip|dale|ya|ok|okey|hazlo|pasalo|ponlo|claro|bueno|por favor|porfa', max_palabras=6):
            return orden
    elif re.match(r'^(?:si|dale|ya|ok|hazlo|pasalo|claro)\b', n):
        return orden
    elif re.match(r'^(?:no|mejor no|dejalo)\b', n):
        return 'no'
    r = respuesta_modo(n)                      # "frío" / "en frío porfa" = sí
    if r and r.get('modo') == 'frio':
        return orden
    return None
_VEL_FIJA = [
    ('alta', re.compile(r'\b(?:velocidad|ventilacion|ventilador|soplido|aire) (?:alta|maxima|al maximo|a full|fuerte)\b|'
                        r'\b(?:a|en) velocidad (?:alta|maxima)\b|\bvelocidad (?:3|tres)\b')),
    ('media', re.compile(r'\b(?:velocidad|ventilacion|ventilador) (?:media|mediana|intermedia)\b|'
                         r'\bvelocidad (?:2|dos)\b')),
    ('baja', re.compile(r'\b(?:velocidad|ventilacion|ventilador|soplido) (?:baja|minima|al minimo|suave)\b|'
                        r'\bvelocidad (?:1|uno)\b')),
    ('auto', re.compile(r'\bvelocidad (?:auto|automatica)\b')),
]
_VEL_SUBE = re.compile(r'\b(?:sube|subele|aumenta|aumentale) (?:la )?(?:velocidad|ventilacion|potencia)\b|'
                       r'\b(?:que )?(?:sople|tire) mas\b|\bmas fuerte\b|\bmas velocidad\b|\bmas rapido\b')
_VEL_BAJA = re.compile(r'\b(?:baja|bajale|disminuye|reduce) (?:la )?(?:velocidad|ventilacion|potencia)\b|'
                       r'\b(?:que )?(?:sople|tire) menos\b|\bmas (?:suave|despacio|lento|despacito)\b|'
                       r'\bmenos velocidad\b|\bmenos fuerte\b')
_SUBIR_T = re.compile(r'\b(?:sube|subele|subir|aumenta|aumentale)\b|\bmenos frio\b|\bmas (?:calor|calido|tibio)\b|'
                      r'\bmuy frio\b|\btengo frio\b')
_BAJAR_T = re.compile(r'\b(?:baja|bajale|bajar|disminuye|disminuyele)\b|\bmas (?:frio|helado|fresco|fresquito)\b|'
                      r'\btengo calor\b|\bmenos calor\b')
_NUM_MIN = {'un': 1, 'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'diez': 10,
            'quince': 15, 'veinte': 20, 'treinta': 30, 'cuarenta': 40, 'cuarenta y cinco': 45, 'noventa': 90}
_NM = r'(\d{1,3}|cuarenta y cinco|' + '|'.join(k for k in _NUM_MIN if k != 'cuarenta y cinco') + r')'
_RE_PLAZO = re.compile(r'\b(?:en|por|durante|dentro de|de) (?:una )?(media hora|hora y media|' + _NM +
                       r' (?:horas?|minutos?|mins?)|una hora)\b')
_TIMER = re.compile(r'\b(?:temporizador|timer|apagado automatico)\b')
_CANCELA = re.compile(r'\b(?:cancela|cancelale|quita|quitale|saca|sacale|borra|anula|desactiva|apaga|apagale)\b.*'
                      r'\b(?:temporizador|timer|apagado automatico)\b|\bno lo apagues\b|\bque no se apague\b')
# 02-12 (_antes_temporizador_aire_20261202): "¿cuánto falta para que se apague el aire?", "¿a qué hora se apaga el
# aire?" son PREGUNTAS (= estado, que dice "Se apaga en..."); antes se entendían como "apaga el aire" ahora.
_PREG_TIMER = re.compile(r'^(?:y )?(?:cuanto (?:tiempo |rato )?(?:le )?(?:falta|queda)|a que hora|cuando|'
                         r'en cuanto (?:tiempo|rato))\b.*\b(?:se (?:va a )?apag\w*|(?:lo )?apagas|apagaras|'
                         r'(?:lo )?vas a apagar|temporizador|timer)\b|'
                         r'^(?:y )?cuanto (?:tiempo )?(?:le )?(?:queda|falta) (?:al|del|para el) (?:aire|temporizador)\b')


# 26-11 (aire_auto.py): el automático de Claude y el modo dormir (siempre nombrando el aire)
_MODO_DORMIR = r'\bmodo (?:dormir|sueno|noche|nocturno|dormida)\b|\bpara dormir\b'
_DORMIR_OFF = re.compile(r'\b(?:quita|quitale|saca|sacale|desactiva|cancela|cancelale|apaga|apagale|termina)\b.*(?:'
                         + _MODO_DORMIR + ')')
_DORMIR = re.compile(_MODO_DORMIR)

# 04-12 (_antes_aire_sleep_20261204): el SLEEP DEL APARATO (botón SLEEP del control, DP 15). Distinto del "modo dormir"
# de Claude (aire_auto: sube 1 grado por hora y lo apaga). Whisper escribe "sleep" como "slip", "esleep", "eslip"...
# "pon el aire en modo sleep", "activa el sleep del aire", "quita el sleep"; con el aire conectado también "modo sleep",
# "pon (el) modo sleep" o "activa el sleep" sin nombrar el aire. Nunca lo prende: si está apagado, lo dice.
_SLEEP_PAL = r'(?:sleep|sleeps|slip|slips|sleap|sliip|esleep|eslip|eslipt|sleeping)'
_SLEEP = re.compile(r'\b' + _SLEEP_PAL + r'\b')
_SLEEP_OFF = re.compile(r'\b(?:quita|quitale|quitalo|saca|sacale|desactiva|desactivale|cancela|cancelale|apaga|apagale|'
                        r'sin|deja de|no|termina)\b.*\b' + _SLEEP_PAL + r'\b')
_SLEEP_SOLO = re.compile(r'(?:(?:pon|ponle|ponlo|ponme|activa|activale|activame|deja|dejalo|cambia|cambialo|pasalo|'
                         r'quita|quitale|saca|sacale|desactiva|desactivale|cancela|apaga|apagale)(?: el| en| a| al| la)* )?'
                         r'(?:(?:el )?(?:modo|funcion) )' + _SLEEP_PAL + r'|'
                         r'(?:pon|ponle|ponlo|activa|activale|quita|quitale|saca|sacale|desactiva|apaga|apagale)'
                         r'(?: el| en| a| al| la)* ' + _SLEEP_PAL)


def _orden_sleep(n):
    if not _SLEEP.search(n):
        return None
    return {'accion': 'sleep_off' if _SLEEP_OFF.search(n) else 'sleep'}
_AUTO_OFF = re.compile(r'\b(?:quita|quitale|saca|sacale|desactiva|cancela|cancelale|apaga|apagale|deja de)\b.*'
                       r'\b(?:automatico|modo auto)\b|\b(?:en|modo|a) manual\b|\bno (?:lo )?manejes\b')
_AUTO_ON = re.compile(r'\bautomatico\b|\bse maneje solo\b|\bmanejalo tu\b|\bmaneja tu\b')


# 28-11 noche (_antes_aire_noche_20261128): el automático DE NOCHE (aire_auto.py, config "aire_noche"):
# "activa/desactiva el aire automático de noche", "el aire en automático por la noche", "aire nocturno automático"
_NOCHE_PAL = r'(?:(?:de|en la|por la|para la|durante la|en las|por las) noches?|todas las noches|nocturno)'
_NOCHE = re.compile(r'\bautomatico (?:\w+ )?' + _NOCHE_PAL + r'\b|\b' + _NOCHE_PAL + r' (?:en )?(?:modo )?automatico\b|'
                    r'\bnoche automatica\b')
_RAFAGAS = re.compile(r'\b(?:en |por |a |modo )?rafagas?\b')     # 09-12 (_antes_aire_rafagas_20261209)
_NOCHE_OFF = re.compile(r'\b(?:quita|quitale|saca|sacale|desactiva|desactivame|cancela|cancelale|apaga|apagale|'
                        r'deja de|no)\b')


# 29-11 (_antes_enfriar_rapido_20261129): "enfría rápido" = todo al máximo en frío (prende, quita el sleep, frío, el
# mínimo de temperatura, velocidad alta) y lo apaga solo a los `aire_rapido_min` (15) min. No hace falta nombrar el
# aire: "enfría (la pieza) rápido", "enfriado/enfriamiento rápido", "enfría al máximo/a full", "aire a full/al máximo".
_RAP_FIN = r'(?:rapido|rapidito|al maximo|a full|a todo dar|a fondo)'
_RAPIDO = re.compile(
    r'(?:(?:pon|ponle|ponme|deja|dejalo|necesito|quiero|activa|haz|hazme|un|una|el|modo|ahora|ya) )*'
    r'(?:(?:que )?(?:enfria|en fria|enfrie|enfriame|enfrialo|enfriar|refresca|refrescame) (?:(?:la|mi) (?:pieza|habitacion|cuarto|sala) |'
    r'(?:el|al) (?:aire|ambiente) |todo |esto |aca )?' + _RAP_FIN +
    r'|(?:enfriado|enfriamiento) ' + _RAP_FIN +
    r'|(?:el |al )?aire(?: acondicionado)? (?:a full|al maximo|a todo dar|a fondo))')
# el plazo al final: "enfría rápido 20 minutos", "... por media hora", "... durante una hora"
_RAP_PLAZO = re.compile(r' (?:(?:por|durante|en|de|dentro de) )?(media hora|hora y media|una hora|' + _NM +
                        r' (?:horas?|minutos?|mins?))$')


def _orden_rapido(n):
    """{'accion': 'rapido'} (+ 'minutos' si los dijo) o None. n ya normalizado y sin "Claude"."""
    m = _RAP_PLAZO.search(n)
    base = n[:m.start()] if m else n
    if not _RAPIDO.fullmatch(base):
        return None
    o = {'accion': 'rapido'}
    if m:
        mins = _minutos('en ' + m.group(1))
        if mins:
            o['minutos'] = mins
    return o


# 29-11 (_antes_aire_programado_20261129): prender el aire MÁS TARDE: "en 30 min prende el aire y déjalo al mínimo",
# "prende el aire en una hora", "dentro de 20 minutos prende el aire a 22", "a las 19:30 prende el aire",
# "apaga el aire a las 23:30" (= temporizador hasta esa hora). "al mínimo" = lo más frío (accion 'frio_max': frío a
# `aire_temp_min`, velocidad alta, sin sleep, SIN apagado solo). "pon el aire a 22 en 30 minutos" (sin "prende") sigue
# siendo "a 22 y lo apago en 30" como antes.
_EN_PLAZO = re.compile(r'\b(?:en|dentro de|de aqui a|despues de) (?:una )?(media hora|hora y media|una hora|' + _NM +
                       r' (?:horas?|minutos?|mins?))\b')
_A_LAS = re.compile(r'\ba las (\d{1,2})(?: (\d{2})| y (media|cuarto))?(?: (?:horas?|hrs?))?'
                    r'(?: (?:de la|en la|por la) (manana|tarde|noche))?\b')
_FRIO_MAX = re.compile(r'\b(?:al|en el|a lo) minimo\b|\blo mas frio\b|\bmas frio posible\b|\bbien (?:frio|helado)\b|'
                       r'\b(?:temperatura|grados) (?:al |en el |a la )?minim[oa]\b|\bminima temperatura\b|'
                       r'\bfrio al maximo\b')
_PROG_OFF = re.compile(r'\b(?:ya )?no (?:lo |me )?(?:prendas|enciendas)\b|'
                       r'\b(?:cancela\w*|quita\w*|anula|borra|olvida)\b.*\b(?:prendido|encendido|programado|'
                       r'programacion|prender|encender|prenderlo|encenderlo)\b')
_SUB_PROG = ('prender', 'ajustar', 'frio_max', 'rapido')


def _orden_programada(n, activo):
    """{'accion': 'programar', 'minutos' N | 'a_las' 'HH:MM' (+ 'franja'), 'orden': {...}} o None."""
    m = _A_LAS.search(n)
    if m:
        h = int(m.group(1))
        mi = int(m.group(2)) if m.group(2) else {'media': 30, 'cuarto': 15}.get(m.group(3) or '', 0)
        if h > 23 or mi > 59:
            return None
        cuando = {'a_las': '%02d:%02d' % (h, mi)}
        if m.group(4):
            cuando['franja'] = m.group(4)
    else:
        m = _EN_PLAZO.search(n)
        if not m:
            return None
        ap, pr = _APAGAR.search(n), _PRENDER.search(n)
        # "apaga el aire en 30 minutos" = el temporizador de siempre; sí: "prende el aire en 30 min y apágalo en 1 h"
        if ap and not (pr and pr.start() < ap.start() and len(_EN_PLAZO.findall(n)) >= 2):
            return None
        mins = _minutos('en ' + m.group(1))
        if not mins:
            return None
        cuando = {'minutos': mins}
    resto = re.sub(r'\s+', ' ', n[:m.start()] + ' ' + n[m.end():]).strip()
    resto = re.sub(r'^(?:y|luego|despues) |(?: y)$', '', resto).strip()
    if not resto:
        return None
    if 'a_las' in cuando and _APAGAR.search(resto) and not _PRENDER.search(resto):
        sub = entender(resto, activo, _interna=True)
        if sub and sub.get('accion') == 'apagar':
            return dict(cuando, accion='programar', orden={'accion': 'apagar'})
        return None
    if 'minutos' in cuando and not _PRENDER.search(resto) and m.start() != 0:
        return None                            # "pon el aire a 22 en 30 minutos" = a 22 y lo apago en 30 (como antes)
    sub = entender(resto, activo, _interna=True)
    if not sub or sub.get('accion') not in _SUB_PROG:
        return None
    return dict(cuando, accion='programar', orden=sub)


def _orden_auto(n):
    if _RAFAGAS.search(n):                    # 09-12: "activa/desactiva el aire en ráfagas" (aire_auto.py)
        return {'accion': 'rafagas_off' if _NOCHE_OFF.search(n) else 'rafagas_on'}
    if _NOCHE.search(n):
        return {'accion': 'noche_off' if _NOCHE_OFF.search(n) else 'noche_on'}
    if _DORMIR_OFF.search(n):
        return {'accion': 'dormir_off'}
    if _DORMIR.search(n):
        o = {'accion': 'dormir'}
        mins = _minutos(n)
        if mins:
            o['horas'] = round(mins / 60.0, 2)
        return o
    if _AUTO_OFF.search(n):
        return {'accion': 'auto_off'}
    if _AUTO_ON.search(n):
        return {'accion': 'auto_on'}
    return None


def _minutos(n):
    """Plazo pedido en minutos ("en una hora" = 60, "en 30 minutos" = 30, "media hora" = 30) o None."""
    m = _RE_PLAZO.search(n)
    if not m:
        return None
    txt = m.group(1)
    if txt == 'media hora':
        return 30
    if txt == 'hora y media':
        return 90
    if txt == 'una hora':
        return 60
    v, unidad = m.group(2), txt.split()[-1]
    num = int(v) if v.isdigit() else _NUM_MIN.get(v)
    if not num:
        return None
    mins = num * 60 if unidad.startswith('hora') else num
    return mins if 1 <= mins <= 12 * 60 else None


def _temp_en(n):
    m = _RE_TEMP.search(n)
    if not m:
        return None
    v = next(g for g in m.groups() if g)
    t = int(v) if v.isdigit() else _TEMP_PAL.get(v)
    return t if t is not None and 10 <= t <= 35 else None


_PRONOMBRE = re.compile(r'^(?:ponlo|ponmelo|dejalo|dejamelo|cambialo|cambiamelo|pasalo|pasamelo|ponle|cambiale)\b')


def entender(texto, activo=False, _interna=False, reciente=False):
    """01-12 (_antes_aire_modos_20261201): reciente = hubo una orden del aire hace poco (claudia.py, ~60 s): entonces
 "ponlo en frío", "cámbialo a calor", "déjalo a 22" sin nombrar el aire también son del aire (solo modo o
 temperatura). Ver _entender para el resto."""
    o = _entender(texto, activo, _interna)
    if o is not None or not reciente or not activo:
        return o
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ya|ahora) )?(?:claude|migu)\b ?', '', n).strip()
    if not _PRONOMBRE.match(n) or len(n.split()) > 8:
        return None
    o = _entender(n + ' el aire', activo, _interna)
    if o and o.get('accion') == 'ajustar' and ('modo' in o or 'temp' in o):
        return o
    return None


def _entender(texto, activo=False, _interna=False):
    """None si no es del aire de la pieza. Si no, dict con 'accion':
 prender | apagar | ajustar (+ 'temp' N, 'delta' ±N, 'modo', 'velocidad' nombre|±1, 'apagar_en' minutos) |
 rapido (+ 'minutos'; 29-11 "enfría rápido") | frio_max (+ 'apagar_en'; 29-11 "déjalo al mínimo") |
 programar ('minutos' | 'a_las' 'HH:MM' + 'franja'; 'orden' = lo que hace a esa hora) | programar_off |
 temporizador (+ 'minutos'; 0 = cancelar) | estado | conectar | falta | sleep | sleep_off (04-12, DP 15).
 activo = el aire está conectado (config "aire_pieza" true): entonces también "modo ventilador", "modo frío",
 "deshumidifica la pieza" o "¿qué temperatura hay en la pieza?" sin nombrar el aire."""
    n = normalizar(texto)
    n = re.sub(r'^(?:(?:oye|hey|ey|hola|ya|ahora) )?(?:claude|claudio|claudia|claude|claude|migu)\b ?', '', n).strip()
    n = re.sub(r' (?:por favor|porfa|porfis|po|claude|altiro|al tiro)$', '', n).strip()
    if not n or len(n.split()) > 16:
        return None
    rap = _orden_rapido(n)                    # 29-11: "enfría rápido" (frase entera; no hace falta nombrar el aire)
    if rap:
        return rap
    if not _interna:                          # 29-11: "en 30 min prende el aire" / "a las 19:30 prende el aire"
        prog = _orden_programada(n, activo)
        if prog:
            return prog
    if not _OBJETO.search(n):
        if not activo:
            return None
        # sin nombrar el aire (solo con el aire conectado): frases cortas y claras. "modo DEL ventilador" sigue
        # siendo el ventilador de torre (ventilador_ir.py)
        # 01-12: + "pon en modo frío", "ponlo en modo calor", "modo aire (acondicionado)"/"modo cool" (= frío)
        if re.fullmatch(r'(?:(?:pon|ponle|ponme|ponlo|cambia|cambiale|cambialo|activa|deja|dejalo|pasalo)'
                        r'(?: el| en| a| al)* )?modo '
                        r'(?:ventilador|frio|seco|deshumidificar|deshumidificador|calor|calefaccion|'
                        r'aire|cool|cooling|enfriar)', n) \
                or re.fullmatch(r'(?:deshumidifica|deshumedece|quita la humedad de|saca la humedad de) '
                                r'(?:la|mi) pieza', n):
            if re.search(r'\bautomatico\b', n):
                return {'accion': 'auto_on'}            # 26-11: el automático de Claude (aire_auto.py)
            modo = next((m for m, r in _MODO_RE if r.search(n)), None)
            return {'accion': 'ajustar', 'modo': modo} if modo else None
        if re.fullmatch(r'(?:que|cuanta) temperatura (?:hay|hace|tengo) en (?:la|mi) pieza', n):
            return {'accion': 'estado'}
        if _SLEEP_SOLO.fullmatch(n):            # 04-12: "modo sleep", "activa el sleep", "quita el modo sleep"
            return _orden_sleep(n)
        return None
    if _NO.search(n):
        return None
    sl = _orden_sleep(n)                      # 04-12: el sleep del aparato (antes que apagar: "apaga el sleep del aire")
    if sl:
        return sl
    auto = _orden_auto(n)                    # 26-11: "pon el aire en automático", "modo dormir del aire"
    if auto:
        return auto
    if _CONECTAR.search(n) and not _APAGAR.search(n):
        return {'accion': 'conectar'}
    if _PREG_TIMER.search(n):                 # 02-12: pregunta por el temporizador = estado (nunca apagar ahora)
        return {'accion': 'estado'}
    if _CANCELA.search(n):
        return {'accion': 'temporizador', 'minutos': 0}
    if _PROG_OFF.search(n):                   # 29-11: "ya no prendas el aire", "cancela el prendido del aire"
        return {'accion': 'programar_off'}
    mins = _minutos(n)
    con_ajuste = _temp_en(n) is not None or any(r.search(n) for _m, r in _MODO_RE)
    if _APAGAR.search(n) and not _PRENDER.search(n) and not (mins and con_ajuste):
        if mins:
            return {'accion': 'temporizador', 'minutos': mins}
        return {'accion': 'apagar'}
    if _TIMER.search(n) and mins:
        return {'accion': 'temporizador', 'minutos': mins}
    temp = _temp_en(n)
    if _PREGUNTA.search(n) and temp is None:
        return {'accion': 'estado'}
    # 29-11: "déjalo al mínimo", "pon el aire lo más frío" = frío al mínimo de temperatura con velocidad alta (la
    # velocidad al mínimo, "velocidad/ventilador al mínimo", sigue siendo velocidad baja)
    if temp is None and _FRIO_MAX.search(n) and not any(r.search(n) for _v, r in _VEL_FIJA) and \
            not re.search(r'\b(?:velocidad|ventilacion|ventilador|soplido|potencia)\b', n) and \
            next((m for m, r in _MODO_RE if r.search(n)), 'frio') == 'frio':
        o = {'accion': 'frio_max'}
        if mins:
            o['apagar_en'] = mins
        return o
    o = {'accion': 'ajustar'}
    if temp is not None:
        o['temp'] = temp
    modo = next((m for m, r in _MODO_RE if r.search(n)), None)
    if modo:
        o['modo'] = modo
    vel = next((v for v, r in _VEL_FIJA if r.search(n)), None)
    if vel:
        o['velocidad'] = vel
    elif _VEL_SUBE.search(n):
        o['velocidad'] = 1
    elif _VEL_BAJA.search(n):
        o['velocidad'] = -1
    if temp is None and 'velocidad' not in o:
        paso = 2 if re.search(r'\b(?:dos|2|un par de) grados\b|\bharto\b|\bmucho\b', n) else 1
        if _SUBIR_T.search(n):
            o['delta'] = paso
        elif _BAJAR_T.search(n):
            o['delta'] = -paso
    if mins and _PRENDER.search(n) and re.search(r'\ben (?:una |media |\d|[a-z]+ (?:horas?|minutos?))', n) and \
            not re.search(r'\b(?:apaga|apagalo|apagar)\b', n):
        return None                   # prender MÁS TARDE ya lo tomó _orden_programada (29-11); aquí no se adivina
    if mins and (_PRENDER.search(n) or len(o) > 1):
        o['apagar_en'] = mins
    if len(o) > 1:
        return o
    if _PRENDER.search(n):
        return {'accion': 'prender'}
    if re.search(r'\b(?:pon|ponle|ponme|cambia|cambiale|deja|dejalo|programa)\b', n):
        return {'accion': 'falta'}
    return None


# ----------------------------------------------------------------- datos del aparato
def leer_claves(ruta=CLAVES_PATH):
    import secretos                  # cifrado con DPAPI (aire_tuya.json.dpapi) o en claro
    try:
        d = secretos.leer_json(ruta)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_claves(datos, ruta=CLAVES_PATH):
    import secretos
    secretos.escribir_json(ruta, {k: str(datos.get(k) or '') for k in ('id', 'ip', 'local_key', 'version')}, indent=2)


def datos_aparato(cfg, ruta=CLAVES_PATH):
    """id, ip, version de config (si no están vacíos) + todo lo de claves\\aire_tuya.json. local_key SOLO de claves."""
    d = dict(leer_claves(ruta))
    disp = cfg.get('aire_dispositivo') or {}
    if isinstance(disp, dict):
        for k in ('id', 'ip', 'version'):
            if disp.get(k):
                d[k] = str(disp[k])
    return d


def _mapa(cfg, clave, defecto):
    m = dict(defecto)
    extra = cfg.get(clave)
    if isinstance(extra, dict):
        m.update({str(k): str(v) for k, v in extra.items() if v not in (None, '')})
    return m


class AparatoAire:
    """El aire de verdad (tinytuya.Device). Lanza RuntimeError si el aparato contesta con error."""

    def __init__(self, datos, cfg):
        import tinytuya
        ip = datos.get('ip') or 'Auto'
        self.d = tinytuya.Device(datos['id'], ip, datos['local_key'],
                                 version=float(datos.get('version') or 3.3), connection_timeout=3)
        self.d.set_socketTimeout(3)
        self.d.set_socketRetryLimit(1)
        self.ip = getattr(self.d, 'address', ip)

    @staticmethod
    def _ok(r):
        if isinstance(r, dict) and r.get('Error'):
            raise RuntimeError(str(r.get('Error'))[:80])
        return r

    def poner(self, valores):
        """valores = {dp (texto): valor}. Todo en un solo envío."""
        return self._ok(self.d.set_multiple_values({str(k): v for k, v in valores.items()}))

    def estado(self):
        """{dp (texto): valor}."""
        r = self._ok(self.d.status())
        return {str(k): v for k, v in ((r or {}).get('dps') or {}).items()}


class Aire:
    """Hace las órdenes de entender(). cfg = función que devuelve el config actual (dict)."""

    def __init__(self, cfg, log=None, aparato=None, estado_path=ESTADO_PATH, claves_path=CLAVES_PATH,
                 guardar_ip=None, reloj=time.time, esperar=None):
        self.cfg = cfg
        self.esperar = esperar                # 28-11 noche: pausa antes de releer el aparato (en pruebas, nada)
        self.log = log or (lambda *a: None)
        self._aparato = aparato
        self.estado_path = estado_path
        self.claves_path = claves_path
        self.guardar_ip = guardar_ip
        self.reloj = reloj
        self.lock = threading.RLock()
        self._timer = None
        self._timer_vigila = None             # 02-12: mira si apagaron el aire a mano con temporizador puesto
        self._timer_prender = None           # 29-11: "en 30 min prende el aire" (estado 'prender_a'/'prender_orden')
        self.decir = None                     # 29-11: decir(texto) -> Claude avisa al prender a la hora (claudia.py)
        self.pregunta = None                  # 04-12: 'sleep_frio' tras "En ventilador ... ¿Lo paso a frío?"
        self.auto = None                      # 26-11: aire_auto.AireAuto (lo engancha él mismo)
        self.estado = self._leer_estado()

    # ------------------------------------------------- estado local (memoria\aire_pieza.json)
    def _leer_estado(self):
        try:
            with open(self.estado_path, encoding='utf-8') as f:
                d = json.load(f)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
        return {'prendido': None, 'temp': None, 'modo': None, 'velocidad': None, 'apagar_a': 0}

    def _guardar_estado(self):
        try:
            os.makedirs(os.path.dirname(self.estado_path), exist_ok=True)
            try:
                import archivo_seguro
                archivo_seguro.escribir_json(self.estado_path, self.estado, indent=1)
            except ImportError:
                with open(self.estado_path, 'w', encoding='utf-8') as f:
                    json.dump(self.estado, f, ensure_ascii=False, indent=1)
        except Exception:
            pass

    # ------------------------------------------------- config
    def dps(self):
        return _mapa(self.cfg(), 'aire_dps', DPS)

    def modos(self):
        return _mapa(self.cfg(), 'aire_modos', MODOS)

    def velocidades(self):
        return _mapa(self.cfg(), 'aire_velocidades', VELOCIDADES)

    def rango(self):
        c = self.cfg()
        try:
            lo, hi = int(c.get('aire_temp_min', 16) or 16), int(c.get('aire_temp_max', 31) or 31)
        except (TypeError, ValueError):
            lo, hi = 16, 31
        return (min(lo, hi), max(lo, hi))

    def escala(self, valor_crudo=None):
        e = self.cfg().get('aire_escala_temp', 'auto')
        if str(e) in ('1', '10'):
            return int(e)
        if isinstance(valor_crudo, (int, float)) and valor_crudo > 60:
            self.estado['escala'] = 10
        elif isinstance(valor_crudo, (int, float)) and 0 < valor_crudo <= 60:
            self.estado['escala'] = 1
        return int(self.estado.get('escala') or 1)

    # ------------------------------------------------- disponibilidad
    def listo(self):
        """'' si se puede usar; si no, la frase que dice Claude."""
        if not self.cfg().get('aire_pieza'):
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
            self._aparato = AparatoAire(d, self.cfg())
            ip = getattr(self._aparato, 'ip', '') or ''
            if ip and ip != 'Auto' and ip != (d.get('ip') or '') and self.guardar_ip:
                try:
                    self.guardar_ip(ip)
                except Exception:
                    pass
        return self._aparato

    def _olvidar_aparato(self):
        if isinstance(self._aparato, AparatoAire):
            self._aparato = None

    # ------------------------------------------------- leer el estado del aparato
    def leer(self, crudo=None):
        """Lee el aparato y devuelve {prendido, temp, temp_actual, modo, velocidad} (lo que se entienda)."""
        if crudo is None:
            crudo = self.aparato().estado()
        dp = self.dps()
        r = {}
        if dp['encendido'] in crudo:
            r['prendido'] = bool(crudo[dp['encendido']])
        if dp['temp_obj'] in crudo and isinstance(crudo[dp['temp_obj']], (int, float)):
            esc = self.escala(crudo[dp['temp_obj']])
            r['temp'] = round(crudo[dp['temp_obj']] / esc)
        if dp.get('temp_actual') in crudo and isinstance(crudo[dp['temp_actual']], (int, float)):
            v = crudo[dp['temp_actual']]
            r['temp_actual'] = int((v / 10.0 if v > 60 else v) + 0.5)
        if dp['modo'] in crudo:
            r['modo'] = self._nombre(str(crudo[dp['modo']]), self.modos(), _MODOS_ALIAS)
        if dp['velocidad'] in crudo:
            r['velocidad'] = self._nombre(str(crudo[dp['velocidad']]), self.velocidades(), _VEL_ALIAS)
        if dp.get('sleep') and dp['sleep'] in crudo:          # 04-12: el sleep del aparato (DP 15)
            r['sleep'] = bool(crudo[dp['sleep']])
        for k in ('prendido', 'temp', 'modo', 'velocidad', 'sleep'):
            if r.get(k) is not None:
                self.estado[k] = r[k]
        self._revisar_timer(r.get('prendido'))      # 02-12: ¿lo apagaron a mano con el temporizador puesto?
        return r

    def _revisar_timer(self, prendido):
        """02-12 (app 1.31): con temporizador puesto, una lectura "apagado" después de haberlo visto prendido = alguien
 lo apagó a mano antes de la hora -> se quita el temporizador (si no, al volver a prenderlo se apagaría solo)."""
        if not self.estado.get('apagar_a') or prendido is None:
            return
        if prendido is True:
            if not self.estado.get('apagar_visto_prendido'):
                self.estado['apagar_visto_prendido'] = True
                self._guardar_estado()
            return
        if self.estado.get('apagar_visto_prendido'):
            self.cancelar_timer()
            self.log('Aire de la pieza: lo apagaron a mano antes de la hora; quité el temporizador')

    @staticmethod
    def _nombre(valor, mapa, alias):
        for nombre, v in mapa.items():
            if v == valor:
                return nombre
        for nombre, vs in alias.items():
            if valor.lower() in vs:
                return nombre
        return None

    # ------------------------------------------------- hacer
    def hacer(self, orden):
        """Hace la orden (1-3 s: llamarla en un hilo). Devuelve la frase corta de Claude."""
        acc = (orden or {}).get('accion')
        if acc == 'conectar':
            return FRASE_CONECTAR
        if acc == 'falta':
            return FRASE_FALTA
        if not modo_permitido(orden):     # 01-12: calor (también dentro de un "préndelo a las 7 en calor"): nada
            self.log('Aire sin calor: pidieron modo calor; el aire no lo tiene, no mandé nada')
            return FRASE_SIN_CALOR
        no = self.listo()
        if no:
            return no
        if (orden or {}).get('modo') == 'seco' and seco_bloqueado(self.cfg()):     # 28-11: no se manda nada
            self.log('Aire sin seco: pidieron modo deshumidificar y está bloqueado; no mandé nada')
            return FRASE_SIN_SECO
        if acc in ('auto_on', 'auto_off', 'dormir', 'dormir_off', 'noche_on', 'noche_off', 'rafagas_on',
                   'rafagas_off'):                                  # 26-11: aire_auto.py (09-12: + ráfagas)
            if self.auto is None:
                return FRASE_AUTO_NO_LISTO
            frase = self.auto.orden(orden)
            with self.lock:
                return frase + self._cortar_rapido(acc)       # 29-11: el automático manda; fuera el apagado rápido
        self._nada = False                    # 04-12: _sleep lo marca si no mandó nada (apagado, ya estaba)
        self.pregunta = None                  # 04-12: 'sleep_frio' = preguntó "¿Lo paso a frío?" (claudia.py)
        try:
            with self.lock:
                frase = self._hacer(orden, acc)
                if self._nada:
                    return frase
                if frase not in (FRASE_SIN_CALOR, FRASE_SIN_SECO) and not frase.startswith('El aire ya está en'):
                    if acc not in ('programar', 'programar_off'):
                        frase += self._cortar_rapido(acc)   # 29-11: otra orden durante "enfría rápido" = no lo apago
                        frase += self._cortar_programado(acc)   # 29-11: y el "préndelo en 30 min" pendiente
            if self.auto is not None and frase not in (FRASE_SIN_CALOR, FRASE_SIN_SECO) and \
                    acc not in ('programar', 'programar_off'):
                try:
                    frase += self.auto.al_manual('ajustar' if acc == 'frio_max' else acc) or ''   # 2 h sin pelear
                except Exception:
                    pass
            return frase
        except NoCambio as e:
            self.log('Aire de la pieza: %s no cambió el aparato (%s)' % (acc, str(e)[:100]))
            return FRASE_NO_CAMBIO + self.texto_estado(self.estado_leido or {})
        except Exception as e:
            self.log('Aire de la pieza: falló %s (%s)' % (acc, type(e).__name__ + ': ' + str(e)[:80]))
            self._olvidar_aparato()
            return FRASE_FALLO
        finally:
            self._guardar_estado()

    def _hacer(self, orden, acc):
        dp = self.dps()
        if acc == 'estado':
            return self.texto_estado(self.leer())
        if acc == 'apagar':
            self._poner({dp['encendido']: False})
            self.estado['prendido'] = False
            self.cancelar_timer()
            return 'Aire apagado.'
        if acc == 'prender':
            self._poner({dp['encendido']: True})
            self.estado['prendido'] = True
            if self.estado.get('apagar_a'):
                self.estado['apagar_visto_prendido'] = True       # 02-12: ver _revisar_timer
            return 'Aire prendido.'
        if acc == 'temporizador':
            mins = int(orden.get('minutos') or 0)
            if mins <= 0:
                if not self.estado.get('apagar_a'):
                    if self.estado.get('prender_a'):              # 29-11: el "préndelo más tarde" también
                        self.cancelar_prender()
                        return 'Listo, ya no prendo el aire después.'
                    return 'El aire no tenía temporizador.'
                self.cancelar_timer()
                return 'Listo, quité el temporizador del aire.'
            self.programar_apagado(mins)
            return 'Listo, apago el aire en %s.' % _plazo(mins)
        if acc == 'ajustar':
            return self._ajustar(orden, dp)
        if acc in ('sleep', 'sleep_off'):
            return self._sleep(acc == 'sleep', dp)
        if acc == 'rapido':
            return self._rapido(orden, dp)
        if acc == 'frio_max':
            lo = self._todo_frio(dp)
            frase = 'Aire al mínimo: frío a %d grados con velocidad alta.' % lo
            if orden.get('apagar_en'):
                self.programar_apagado(int(orden['apagar_en']))
                frase = frase[:-1] + ', y lo apago en %s.' % _plazo(int(orden['apagar_en']))
            return frase
        if acc == 'programar':
            return self._programar(orden)
        if acc == 'programar_off':
            if not self.estado.get('prender_a'):
                return 'No tenía programado prender el aire.'
            self.cancelar_prender()
            return 'Listo, ya no prendo el aire después.'
        return FRASE_FALTA

    # ------------------------------------------------- 29-11: prender el aire más tarde
    def _cuando(self, orden):
        """Hora (epoch) en que toca: 'minutos' desde ahora o 'a_las' 'HH:MM' (la próxima vez que llegue esa hora;
 sin "de la tarde/noche", las 7 a las 18:36 = las 19:00)."""
        ahora = self.reloj()
        if orden.get('minutos'):
            return ahora + int(orden['minutos']) * 60
        h, mi = (int(x) for x in str(orden.get('a_las') or '').split(':'))
        franja = orden.get('franja')
        if franja in ('tarde', 'noche') and h < 12:
            horas = [h + 12]
        elif franja == 'manana' and h == 12:
            horas = [0]
        elif franja or h >= 12 or h == 0:
            horas = [h]
        else:
            horas = [h, h + 12]
        lt = time.localtime(ahora)
        opciones = [time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + d, hh, mi, 0, 0, 0, -1))
                    for d in (0, 1) for hh in horas]
        return min(t for t in opciones if t > ahora + 30)

    def _texto_cuando(self, orden, cuando):
        if orden.get('minutos'):
            return 'en ' + _plazo(int(orden['minutos']))
        lt, hoy = time.localtime(cuando), time.localtime(self.reloj())
        txt = 'a las %d:%02d' % (lt.tm_hour, lt.tm_min)
        return txt if lt.tm_yday == hoy.tm_yday else 'mañana ' + txt

    @staticmethod
    def _texto_sub(sub):
        acc = sub.get('accion')
        if acc == 'frio_max':
            return 'prendo el aire al mínimo'
        if acc == 'rapido':
            return 'enfrío rápido la pieza'
        partes = ['prendo el aire']
        if sub.get('modo'):
            partes.append('en ' + DECIR_MODO.get(sub['modo'], sub['modo']))
        if sub.get('temp') is not None:
            partes.append('a %d grados' % int(sub['temp']))
        if isinstance(sub.get('velocidad'), str):
            partes.append('con velocidad ' + sub['velocidad'])
        if sub.get('apagar_en'):
            partes.append('por ' + _plazo(int(sub['apagar_en'])))
        return ' '.join(partes)

    def _programar(self, orden):
        sub = dict(orden.get('orden') or {'accion': 'prender'})
        if sub.get('modo') and sub.get('modo') not in MODOS_PERMITIDOS:     # 01-12: sin calor
            return FRASE_SIN_CALOR
        if sub.get('modo') == 'seco' and seco_bloqueado(self.cfg()):
            return FRASE_SIN_SECO
        cuando = self._cuando(orden)
        cuando_txt = self._texto_cuando(orden, cuando)
        if sub.get('accion') == 'apagar':          # "apaga el aire a las 23:30" = el temporizador de siempre
            self.programar_apagado(max(1, int(round((cuando - self.reloj()) / 60.0))))
            return 'Ya, %s apago el aire.' % cuando_txt
        self.cancelar_prender(guardar=False)
        self.estado['prender_a'] = cuando
        self.estado['prender_orden'] = sub
        self._armar_prender(cuando - self.reloj())
        self._guardar_estado()
        self.log('Aire de la pieza: programado %s a las %s' % (sub.get('accion'),
                                                                 time.strftime('%H:%M', time.localtime(cuando))))
        return 'Ya, %s %s.' % (cuando_txt, self._texto_sub(sub))

    def _armar_prender(self, segundos):
        self._timer_prender = threading.Timer(max(0.0, segundos), self._prender_programado)
        self._timer_prender.daemon = True
        self._timer_prender.start()

    def cancelar_prender(self, guardar=True):
        t, self._timer_prender = self._timer_prender, None
        if t is not None:
            t.cancel()
        self.estado['prender_a'] = 0
        self.estado['prender_orden'] = None
        if guardar:
            self._guardar_estado()

    def _cortar_programado(self, acc):
        """Otra orden de aire antes de la hora: prender/ajustar/enfriar/automático = ya está como lo quería, se quita
 lo programado. "apaga el aire" NO lo quita (apagarlo ahora y prenderlo después es lógico): solo lo recuerda."""
        if not self.estado.get('prender_a'):
            return ''
        if acc in ('prender', 'ajustar', 'rapido', 'frio_max', 'auto_on', 'dormir'):
            self.cancelar_prender()
            self.log('Aire de la pieza: otra orden (%s) antes de la hora; quité el prendido programado' % acc)
            return ' Ya no lo prendo después.'
        if acc == 'apagar':
            lt = time.localtime(float(self.estado['prender_a']))
            return ' Igual lo prendo a las %d:%02d, como me pediste.' % (lt.tm_hour, lt.tm_min)
        return ''

    def _prender_programado(self):
        self._timer_prender = None
        sub = dict(self.estado.get('prender_orden') or {'accion': 'prender'})
        self.estado['prender_a'] = 0
        self.estado['prender_orden'] = None
        acc = sub.get('accion') or 'prender'
        try:
            with self.lock:
                frase = self._hacer(sub, acc)
                if acc != 'rapido':
                    self._cortar_rapido(acc)
            self.log('Aire de la pieza: prendido a la hora programada (%s)' % frase)
            if self.auto is not None:          # lo pidió él: el automático no pelea
                try:
                    self.auto.al_manual('ajustar' if acc == 'frio_max' else acc)
                except Exception:
                    pass
            if self.decir is not None:
                try:
                    self.decir('Prendí el aire, como me pediste.')
                except Exception:
                    pass
        except NoCambio as e:
            self.log('Aire de la pieza: a la hora programada el aire no cambió (%s)' % str(e)[:100])
        except Exception as e:
            self.log('Aire de la pieza: a la hora programada no pude prenderlo (%s)' % str(e)[:80])
            self._olvidar_aparato()
        self._guardar_estado()

    # ------------------------------------------------- 04-12: el sleep del aparato (DP 15)
    def _sleep(self, poner, dp):
        """Pone o quita el SLEEP del aire. Lee primero: apagado = no hace nada (nunca lo prende solo); ya estaba =
 lo dice. Relee después (_poner): si el aire no lo aceptó, lo dice claro."""
        k = dp.get('sleep')
        if not k:
            self._nada = True
            return 'No sé cómo se pone el sleep en este aire.'
        r = self.leer()
        if r.get('prendido') is False:
            self._nada = True
            self.log('Aire de la pieza: sleep pedido con el aire apagado; no mandé nada')
            return FRASE_SLEEP_APAGADO if poner else 'El aire está apagado, así que no tiene sleep.'
        if r.get('sleep') is poner:
            self._nada = True
            return 'El aire ya estaba en modo sleep.' if poner else 'El aire no tenía el sleep puesto.'
        if poner and r.get('modo') in MODOS_SIN_SLEEP:
            # 04-12 (_antes_aire_sleep2_20261204): en ventilador/seco el aire dice que sí pero no lo usa: no se manda
            self._nada = True
            self.pregunta = 'sleep_frio'          # claudia.py: un "sí" lo pasa a frío y pone el sleep
            self.log('Aire de la pieza: sleep pedido en %s; no lo mandé (solo funciona en frío), pregunto' % r['modo'])
            return FRASE_SLEEP_SIN_FRIO % DECIR_MODO[r['modo']]
        try:
            self._poner({k: poner})
        except NoCambio as e:
            self._nada = True
            self.log('Aire de la pieza: el aire no aceptó el sleep %s (%s)' % (poner, str(e)[:100]))
            return 'Le mandé el %s, pero el aire no cambió.' % ('modo sleep' if poner else 'quitar el sleep')
        self.estado['sleep'] = poner
        self.log('Aire de la pieza: sleep %s' % ('puesto' if poner else 'quitado'))
        return FRASE_SLEEP_ON if poner else 'Listo, le quité el sleep al aire.'

    # ------------------------------------------------- 29-11: "enfría rápido"
    def _todo_frio(self, dp):
        """Prende + sin sleep + frío + mínimo de temperatura; luego, en OTRO envío, velocidad alta (con el sleep
 puesto el aire ignora la velocidad). Devuelve la temperatura puesta."""
        lo, _hi = self.rango()
        v = {dp['encendido']: True, dp['modo']: self.modos().get('frio', MODOS['frio']),
             dp['temp_obj']: lo * self.escala()}
        if dp.get('sleep'):
            v[dp['sleep']] = False
        self._poner(v)
        self.estado.update(prendido=True, modo='frio', temp=lo)
        if dp.get('sleep'):
            self.estado['sleep'] = False
        if self.estado.get('apagar_a'):
            self.estado['apagar_visto_prendido'] = True       # 02-12: ver _revisar_timer
        self._poner({dp['velocidad']: self.velocidades().get('alta', VELOCIDADES['alta'])})
        self.estado['velocidad'] = 'alta'
        return lo

    def _rapido(self, orden, dp):
        """Todo al máximo en frío y apagado solo a los N min. Dos envíos: 1) prender + sin sleep + frío + mínimo de
 temperatura; 2) velocidad alta (con el sleep puesto el aire ignora la velocidad: va DESPUÉS de quitarlo).
 El apagado se programa ANTES de mandar: si algo falla a medias, igual se apaga a la hora."""
        try:
            mins = int(orden.get('minutos') or self.cfg().get('aire_rapido_min', 15) or 15)
        except (TypeError, ValueError):
            mins = 15
        mins = max(1, min(180, mins))
        self.programar_apagado(mins)
        self.estado['rapido'] = True
        lo = self._todo_frio(dp)
        self.log('Aire de la pieza: enfriado rápido (frío %d, velocidad alta, sin sleep) por %d min' % (lo, mins))
        return FRASE_RAPIDO % _plazo(mins)

    def _cortar_rapido(self, acc):
        """Si quedaba un "enfría rápido" en curso y llegó otra orden de aire: se quita su apagado programado.
 (apagar / temporizador / ajustar con plazo ya lo cambiaron ellos: cancelar_timer borra la marca)."""
        if not self.estado.get('rapido') or acc in ('estado', 'rapido', 'conectar', 'falta', None):
            return ''
        self.cancelar_timer()
        self.log('Aire de la pieza: otra orden (%s) durante el enfriado rápido; quité su apagado' % acc)
        return FRASE_RAPIDO_FIN

    def _ajustar(self, orden, dp):
        valores = {dp['encendido']: True}
        partes = []
        modo = orden.get('modo')
        # 04-12 (_antes_aire_sleep2_20261204): al pasar a frío desde ventilador/seco con el sleep marcado (el aire lo
        # reportaba pero no lo usaba) o tras el "sí" a "¿Lo paso a frío?" (orden 'sleep'), el sleep se re-aplica
        # después (quitar y poner) para que el aparato lo tome de verdad
        poner_sleep = False
        if modo == 'frio' and dp.get('sleep'):
            if orden.get('sleep'):
                poner_sleep = True
            else:
                try:
                    antes = self.leer()
                except Exception:
                    antes = dict(self.estado)
                poner_sleep = bool(antes.get('modo') in MODOS_SIN_SLEEP and antes.get('sleep'))
        if modo:
            if modo not in MODOS_PERMITIDOS:     # 01-12: calor nunca (también si alguien llama a _hacer directo)
                return FRASE_SIN_CALOR
            if modo == 'seco' and seco_bloqueado(self.cfg()):   # 28-11: también si alguien llama a _hacer directo
                return FRASE_SIN_SECO
            valores[dp['modo']] = self.modos().get(modo, MODOS[modo])
            self.estado['modo'] = modo
            partes.append('en ' + DECIR_MODO[modo])
        temp = orden.get('temp')
        if temp is None and orden.get('delta'):
            base = self.estado.get('temp')
            if base is None:
                try:
                    base = self.leer().get('temp')
                except Exception:
                    base = None
            base = base if base is not None else 24
            temp = int(base) + int(orden['delta'])
        if temp is not None:
            lo, hi = self.rango()
            pedido = int(temp)
            temp = max(lo, min(hi, pedido))
            if orden.get('delta') and temp == self.estado.get('temp') and pedido != temp:
                return 'El aire ya está en %d, %s.' % (temp, 'el mínimo' if pedido < lo else 'el máximo')
            valores[dp['temp_obj']] = temp * self.escala()
            self.estado['temp'] = temp
            partes.append('a %d grados' % temp)
            if pedido != temp:
                partes.append('(lo más que deja es entre %d y %d)' % (lo, hi))
        vel = orden.get('velocidad')
        if vel is not None:
            if isinstance(vel, int):
                actual = self.estado.get('velocidad')
                i = ORDEN_VEL.index(actual) if actual in ORDEN_VEL else 1
                vel = ORDEN_VEL[max(0, min(2, i + vel))]
            valores[dp['velocidad']] = self.velocidades().get(vel, VELOCIDADES[vel])
            self.estado['velocidad'] = vel
            partes.append('con velocidad %s' % ('automática' if vel == 'auto' else vel))
            if dp.get('sleep') and self.estado.get('sleep'):
                # 04-12: con el sleep puesto el aire ignora la velocidad: primero se quita (en OTRO envío)
                self._poner({dp['sleep']: False})
                self.estado['sleep'] = False
                partes.append('(le quité el sleep)')
                if not orden.get('sleep'):
                    poner_sleep = False          # pidió velocidad: el sleep se la comería
        self._poner(valores)
        self.estado['prendido'] = True
        if poner_sleep:
            try:
                self._poner({dp['sleep']: False})        # quitar y poner (en envíos aparte) = el aparato lo toma
                self._poner({dp['sleep']: True})
                self.estado['sleep'] = True
                partes.append('y en modo sleep')
                self.log('Aire de la pieza: pasé a frío y re-apliqué el sleep (quitar y poner)')
            except NoCambio as e:
                self.log('Aire de la pieza: en frío el sleep no quedó (%s)' % str(e)[:100])
                partes.append('(pero el sleep no lo tomó)')
        frase = 'Aire ' + ' '.join(partes) + '.' if partes else 'Aire prendido.'
        if orden.get('apagar_en'):
            self.programar_apagado(int(orden['apagar_en']))
            frase = frase[:-1] + ', y lo apago en %s.' % _plazo(int(orden['apagar_en']))
        return frase

    # ------------------------------------------------- mandar y comprobar (28-11 noche)
    estado_leido = None

    def _poner(self, valores):
        """Manda los valores y relee el aparato: si no quedaron, lanza NoCambio (y self.estado queda como lo leído).
 Si no se puede releer, se da por bueno (no se sabe). config "aire_comprobar" false = no relee."""
        ap = self.aparato()
        ap.poner(valores)
        if self.cfg().get('aire_comprobar') is False:
            return
        faltan = None
        pausa = self.esperar or (time.sleep if isinstance(ap, AparatoAire) else None)   # aparato falso: sin pausa
        for espera in (1.0, 1.5):              # el aparato tarda un poco en reflejar el cambio
            if pausa:
                pausa(espera)
            try:
                crudo = ap.estado()
            except Exception:
                return
            faltan = {k: (v, crudo.get(str(k))) for k, v in valores.items()
                      if str(k) in crudo and not self._mismo(k, v, crudo.get(str(k)))}
            if not faltan:
                return
        self.estado_leido = self.leer(crudo)
        raise NoCambio(', '.join('DP %s pedí %r y tiene %r' % (k, a, b) for k, (a, b) in faltan.items()))

    def _mismo(self, dp, pedido, actual):
        """¿El aparato tiene lo pedido? Modo y velocidad valen si significan lo mismo ('cool' = 'Cool')."""
        if _igual(pedido, actual):
            return True
        d = self.dps()
        if str(dp) == d['modo']:
            mapa, alias = self.modos(), _MODOS_ALIAS
        elif str(dp) == d['velocidad']:
            mapa, alias = self.velocidades(), _VEL_ALIAS
        else:
            return False
        a = self._nombre(str(pedido), mapa, alias)
        return a is not None and a == self._nombre(str(actual), mapa, alias)

    def texto_estado(self, r):
        if r.get('prendido') is False:
            txt = 'El aire está apagado'
        elif r.get('prendido') is None and r.get('temp') is None:
            txt = 'No sé bien cómo está el aire'
        else:
            txt = 'El aire está prendido'
            if r.get('modo'):
                txt += ' en ' + DECIR_MODO[r['modo']]
            if r.get('temp') is not None and r.get('modo') != 'ventilador':
                txt += ' a %d grados' % r['temp']
            if r.get('sleep'):
                txt += ', en modo sleep'          # 04-12
        if r.get('temp_actual') is not None:
            txt += '; en la pieza hay %d' % r['temp_actual']
        if self.estado.get('apagar_a'):
            falta = int((float(self.estado['apagar_a']) - self.reloj()) // 60)
            if falta > 0:
                txt += '. Se apaga en %s' % _plazo(falta)
        if self.estado.get('prender_a'):              # 29-11: prendido programado
            lt = time.localtime(float(self.estado['prender_a']))
            txt += '. Lo prendo a las %d:%02d' % (lt.tm_hour, lt.tm_min)
        if self.auto is not None:                 # 26-11: "Está en automático..." / "Está en modo dormir..."
            try:
                extra = self.auto.resumen()
                if extra:
                    txt += '. ' + extra
            except Exception:
                pass
        return txt + '.'

    # ------------------------------------------------- temporizador (lo lleva Claude)
    def programar_apagado(self, minutos):
        self.cancelar_timer(guardar=False)
        self.estado['apagar_a'] = self.reloj() + minutos * 60
        self.estado['apagar_visto_prendido'] = self.estado.get('prendido') is True    # 02-12: ver _revisar_timer
        self._armar(minutos * 60)
        self._guardar_estado()
        self.log('Aire de la pieza: se apaga en %d min' % minutos)

    def _armar(self, segundos):
        self._timer = threading.Timer(max(0.0, segundos), self._apagar_por_timer)
        self._timer.daemon = True
        self._timer.start()
        self._armar_vigilancia()

    # 02-12 (app 1.31): con temporizador puesto se lee el aire cada `aire_timer_vigilar_min` (leer() quita el
    # temporizador si lo apagaron a mano). Leer no cambia nada en el aparato (no pita).
    def _vigilar_cada_s(self):
        try:
            return max(0.0, float(self.cfg().get('aire_timer_vigilar_min', 3) or 0) * 60)
        except (TypeError, ValueError):
            return 180.0

    def _armar_vigilancia(self):
        v, self._timer_vigila = self._timer_vigila, None
        if v is not None:
            v.cancel()
        cada = self._vigilar_cada_s()
        if not cada or not self.estado.get('apagar_a'):
            return
        self._timer_vigila = threading.Timer(cada, self._vigilar)
        self._timer_vigila.daemon = True
        self._timer_vigila.start()

    def _vigilar(self):
        self._timer_vigila = None
        a = float(self.estado.get('apagar_a') or 0)
        if not a or a - self.reloj() < 60 or self.listo():
            return
        try:
            with self.lock:
                self.leer()
        except Exception as e:
            self.log('Aire de la pieza: no pude revisar el aire con el temporizador puesto (%s)' % str(e)[:80])
            self._olvidar_aparato()
        if self.estado.get('apagar_a'):
            self._armar_vigilancia()

    def cancelar_timer(self, guardar=True):
        t, self._timer = self._timer, None
        if t is not None:
            t.cancel()
        v, self._timer_vigila = self._timer_vigila, None
        if v is not None:
            v.cancel()
        self.estado['apagar_a'] = 0
        self.estado['apagar_visto_prendido'] = False
        self.estado['rapido'] = False          # 29-11: el apagado del "enfría rápido" era este temporizador
        if guardar:
            self._guardar_estado()

    def _apagar_por_timer(self):
        self._timer = None
        v, self._timer_vigila = self._timer_vigila, None
        if v is not None:
            v.cancel()
        self.estado['apagar_a'] = 0
        self.estado['apagar_visto_prendido'] = False
        rapido, self.estado['rapido'] = self.estado.get('rapido'), False
        try:
            with self.lock:
                self.aparato().poner({self.dps()['encendido']: False})
                self.estado['prendido'] = False
            self.log('Aire de la pieza: apagado por el temporizador%s' % (' (fin del enfriado rápido)' if rapido else ''))
            if self.auto is not None:          # 29-11: lo apagó Claude, no la mano: el automático no suma otra pausa
                try:
                    self.auto.al_apagar_timer()
                except Exception:
                    pass
        except Exception as e:
            self.log('Aire de la pieza: el temporizador no pudo apagarlo (%s)' % str(e)[:80])
            self._olvidar_aparato()
        self._guardar_estado()

    def al_apagar_pc(self, motivo='cierre'):
        """02-12 (_antes_timer_aparato_20261202): Claudia se cierra o el PC se apaga con un temporizador PENDIENTE.
 El aparato no tiene temporizador propio por wifi, así que sin el PC no se apagaría a la hora.
 config `aire_timer_al_apagar`: "avisar" (defecto) = devuelve el aviso (el temporizador queda: si Claudia vuelve
 antes de 12 h y el aire sigue prendido, al_iniciar lo apaga) · "apagar" = lo apaga YA (solo apaga, nunca prende;
 si ya estaba apagado no manda nada) y quita el temporizador · "nada". Devuelve la frase ('' = nada que decir)."""
        a = float(self.estado.get('apagar_a') or 0)
        if not a or a <= self.reloj():
            return ''
        modo = modo_al_apagar(self.cfg())
        hora = time.strftime('%H:%M', time.localtime(a))
        if modo == 'nada':
            self.log('Aire de la pieza: me cierro (%s) con temporizador para las %s; no hago nada (config)'
                     % (motivo, hora))
            return ''
        if modo == 'apagar' and not self.listo():
            try:
                with self.lock:
                    prendido = self.leer().get('prendido')
                    if prendido is not False:
                        self.aparato().poner({self.dps()['encendido']: False})
                        self.estado['prendido'] = False
                self.cancelar_timer()
                if prendido is False:
                    self.log('Aire de la pieza: me cierro (%s); el aire ya estaba apagado, quité el temporizador'
                             % motivo)
                    return ''
                self.log('Aire de la pieza: me cierro (%s) con temporizador para las %s; apagué el aire (config '
                         'aire_timer_al_apagar "apagar")' % (motivo, hora))
                return FRASE_APAGUE_AL_CERRAR % hora
            except Exception as e:
                self.log('Aire de la pieza: al cerrar (%s) no pude apagarlo (%s)' % (motivo, str(e)[:80]))
                self._olvidar_aparato()
        self.log('Aire de la pieza: me cierro (%s) con temporizador para las %s; aviso que no se cumplirá'
                 % (motivo, hora))
        return FRASE_AVISO_AL_CERRAR % hora

    def al_iniciar(self):
        """Al arrancar Claudia: si quedó un temporizador pendiente y aún no vence, se vuelve a armar."""
        self._recuperar_prender()
        a = float(self.estado.get('apagar_a') or 0)
        if not a:
            return
        resto = a - self.reloj()
        if resto > 0 and not self.listo():
            if 'apagar_visto_prendido' not in self.estado:      # 02-12: temporizador de antes de la 1.31
                self.estado['apagar_visto_prendido'] = self.estado.get('prendido') is True
            self._armar(resto)
            self.log('Aire de la pieza: temporizador recuperado (%d min)' % (resto // 60))
            return
        self.estado['apagar_a'] = 0
        self.estado['rapido'] = False
        self._guardar_estado()
        # 26-11 noche (revisión, _antes_revision_noche_20261126): venció con Claudia apagado -> si el aire sigue prendido
        # se apaga (solo conectado y si venció hace menos de `aire_timer_vencido_max_h` (12) h). En un hilo: no frena
        # el arranque (el aparato puede tardar 3 s en contestar).
        try:
            max_h = float(self.cfg().get('aire_timer_vencido_max_h', 12) or 0)
        except (TypeError, ValueError):
            max_h = 12.0
        if resto <= 0 and -resto <= max_h * 3600 and not self.listo():
            self._hilo_vencido = threading.Thread(target=self._apagar_vencido, args=(a,), daemon=True,
                                                  name='aire_vencido')
            self._hilo_vencido.start()
        elif resto <= 0:
            self.log('Aire de la pieza: temporizador vencido con Claudia apagado; no lo toco (%s)' % (
                self.listo() or 'venció hace más de %g h' % max_h))

    def _recuperar_prender(self):
        """29-11: "en 30 min prende el aire" pendiente al reiniciar Claudia: aún no toca = se vuelve a armar; venció
 hace poco (<= `aire_prender_tarde_max_min`, 15) = se hace ahora; más tarde = se descarta (no prender de
 sorpresa horas después)."""
        p = float(self.estado.get('prender_a') or 0)
        if not p:
            return
        resto = p - self.reloj()
        try:
            tope = float(self.cfg().get('aire_prender_tarde_max_min', 15) or 0) * 60
        except (TypeError, ValueError):
            tope = 900.0
        if self.listo():
            self.log('Aire de la pieza: prendido programado descartado (%s)' % self.listo()[:60])
            self.cancelar_prender()
        elif resto > 0:
            self._armar_prender(resto)
            self.log('Aire de la pieza: prendido programado recuperado (%d min)' % (resto // 60))
        elif -resto <= tope:
            self.log('Aire de la pieza: el prendido programado venció con Claudia apagado; lo hago ahora')
            self._armar_prender(0)
        else:
            self.log('Aire de la pieza: el prendido programado venció hace %d min con Claudia apagado; no lo hago'
                     % (-resto // 60))
            self.cancelar_prender()

    def _apagar_vencido(self, a):
        venc = time.strftime('%H:%M', time.localtime(a))
        try:
            with self.lock:
                prendido = self.leer().get('prendido')
                if prendido is True:
                    self.aparato().poner({self.dps()['encendido']: False})
                    self.estado['prendido'] = False
            if prendido is True:
                self.log('Aire de la pieza: el temporizador venció a las %s con Claudia apagado; seguía prendido y '
                         'lo apagué al arrancar' % venc)
            else:
                self.log('Aire de la pieza: el temporizador venció a las %s con Claudia apagado; el aire ya estaba '
                         '%s' % (venc, 'apagado' if prendido is False else 'sin estado claro (no lo toco)'))
        except Exception as e:
            self.log('Aire de la pieza: no pude revisar el temporizador vencido (%s)' % str(e)[:80])
            self._olvidar_aparato()
        self._guardar_estado()


def _igual(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) == bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.01
    return str(a) == str(b)


def _plazo(mins):
    if mins % 60 == 0:
        h = mins // 60
        return 'una hora' if h == 1 else '%d horas' % h
    if mins == 30:
        return 'media hora'
    if mins == 90:
        return 'una hora y media'
    return '%d minutos' % mins


# ----------------------------------------------------------------- una sola instancia para claudia.py
_ACTUAL = None


def obtener(cfg, log=None, guardar_ip=None):
    global _ACTUAL
    if _ACTUAL is None:
        _ACTUAL = Aire(cfg, log=log, guardar_ip=guardar_ip)
    elif guardar_ip is not None:
        _ACTUAL.guardar_ip = guardar_ip
    return _ACTUAL
