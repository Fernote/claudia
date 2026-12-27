"""¿Era para Claude? (04-11, ahorro de tokens; informes\\consumo_tokens_20261104.md)

Desde el 30-10 ~78 % de lo que iba a Claude era ruido, otra conversación o una activación falsa: frases que
llegaron por la 2.ª revisión ("Claude" oída a mitad o al final de otra voz), por un seguimiento sin nombre tras una
respuesta, o con Whisper poco seguro ("Y tuve una conversación con Ana", "cierro el agua", "Le di ya la
reunión, que no...", "dentro de la reunión nos habíais comentado...").

Regla CONSERVADORA (ante la duda, SÍ era para Claude), solo para frases DUDOSAS (vía 2.ª revisión / seguimiento sin
nombre / "Claude" sola y luego la frase, o Whisper poco seguro). Claudia la mira DESPUÉS de las órdenes locales, del
ruido y nunca con una pregunta de Claude reciente o algo pendiente:
 - antes del intérprete (`no_era_para_mi`): se descarta si NO parece orden (verbo de orden en cualquier parte,
 "en YouTube Music..."), NO es una pregunta clara, NO nombra a Claude y además parece relato o charla con otra
 persona ("me dijo", "tuve una", "la reunión", "tonto"...; o empieza con "que/pero/porque/es que/tuve/estaba...").
 Solo por la 2.ª revisión: también si empieza con artículo/preposición ("con los componentes de...", "el
 Claudio...") o es larga (≥ `largo` palabras) sin orden ni pregunta.
 - después del intérprete (`tras_interprete`): si igual iba a terminar en Claude (el intérprete no la convirtió en
 orden ni preguntó "¿Te refieres a...?") y no es orden ni pregunta clara, se descarta (sin Claude).
Sin dependencias de claudia.py: lo usan Asistente._no_era_para_mi y pruebas\\prueba_ahorro_tokens.py.
"""
import re

# verbos de orden (imperativo, con o sin pronombre pegado: "ponla", "revísala", "déjalo") en cualquier parte
_RAICES = (r'pon|ponte|pone|coloca|pausa|abre|abri|cierra|sube|baja|reanuda|canta|cante|canten|anota|apunta|recuerda|'
           r'avisa|busca|oculta|esconde|muestra|mustra|muestre|adelanta|retrocede|salta|silencia|bloquea|saca|lee|'
           r'cambia|reproduce|inicia|juega|recarga|desliza|calla|callate|detente|deten|minimiza|maximiza|desinstala|'
           r'instala|revisa|reviza|apaga|reinicia|duerme|deja|pasa|mueve|muevete|lleva|manda|escribe|mata|termina|'
           r'finaliza|fuerza|explica|dime|dame|cuentame|traduce|resume|calcula|haz|ayuda|mira|anda|vuelve|activa|'
           r'desactiva|conecta|desconecta|llama|contesta|acepta|rechaza|agenda|guarda|borra|quita|agrega|configura|'
           r'ajusta|sigue|continua|repite|parale|muteate|desmuteate|habla|responde|ensena|prepara|elige|escoge|'
           r'selecciona|descarga|actualiza|limpia|libera|crea|genera|investiga|compara|planifica|manten|fijate|'
           r'ensename|siguiente|anterior|silencio|basta')
VERBO = re.compile(r'\b(?:' + _RAICES + r')(?:me|te|le|lo|la|los|las|nos|melo|mela|selo|sela)?\b')
# pedidos con forma de pregunta o de deseo ("necesito que...", "¿puedes...?")
PEDIDO = re.compile(r'\b(?:necesito|quiero|quisiera|puedes|podrias|podras|me ayudas|ayudame|te pido|pideme)\b')
# "en YouTube Music pone X", "en Brave abre Y": la orden viene después del sitio
EN_SITIO = re.compile(r'^en (?:el |la )?(?:youtube(?: music)?|yt music|brave|kick|twitch|spotify|discord|steam|'
                      r'whatsapp|la pantalla|el navegador|google)\b')
MULETILLA = re.compile(r'^(?:(?:y|ya|oye|eh|ah|bueno|entonces|a ver|haber|ok|oka|dale|ahora|porfa|por favor|'
                       r'claude|claudia|claude|amigo|amiga|hey|hola)\s+)+')
PREGUNTA_INICIO = re.compile(r'^(?:que|cual|cuales|cuanto|cuanta|cuantos|cuantas|como|cuando|donde|adonde|quien|'
                             r'quienes|por que|para que|sabes|puedes|podrias|tienes|hay|me (?:puedes|podrias|dices)|'
                             r'es verdad|en serio|de verdad|cierto)\b')
PREGUNTA_SEGURA = re.compile(r'^(?:cual|cuales|cuanto|cuanta|cuantos|cuantas|quien|quienes|sabes|puedes|podrias|'
                             r'tienes|me (?:puedes|podrias|dices))\b')
# 04-11 ("_antes_escucha_kda"): pregunta SIN "?" (Whisper a menudo no lo pone): "que entregables tengo esta semana",
# "qué reuniones tengo mañana", "qué hora es", "cuándo es la reunión". Palabra de pregunta + verbo de dato a <= 3
# palabras ("tengo que..." no: eso es relato)
PREGUNTA_SIN_SIGNO = re.compile(
    r'^(?:que|cual|cuales|cuanto|cuanta|cuantos|cuantas|como|cuando|donde|a que hora)(?:\s+\w+){0,3}?\s+'
    r'(?:tengo|tenemos|tiene|hay|es|son|esta|estan|queda|quedan|falta|faltan|toca|significa|cuesta|vale|dura)\b'
    r'(?!\s+que\b)')
# 12-11 (fluidez, _antes_fluidez_20261112): también "Claude" mal oído a mitad de frase (claudia.log 12-11 17:14: "Así de,
# oye Migu, tengo calor" se botaba) y los otros personajes cuando se les HABLA ("oye Claude, ...", al comienzo)
NOMBRA = re.compile(r'\b(?:claude|claude|claudia|migu|miigu|miiku|claudeu|mi ku)\b|'
                    r'(?:^|\b(?:oye|hey|ey|ya|ay|hola|mira)\s+)(?:claude|shaltear|chaltier|claude|claude|claude|claude claude|miko|micu)\b')
# relato o charla con otra persona en cualquier parte
RELATO = re.compile(r'\b(?:me dijo|le dije|me dijeron|nos dijo|nos habiais|nos habian|tuve una|tuvimos|'
                    r'estabamos|estaban hablando|estamos hablando|la reunion|una reunion|entrevista|mi pega|'
                    r'el otro dia|mi jefe|mi amigo|un amigo|mi mama|mi papa|weon|wea|guey|wey)\b')
# ...o empieza como continuación de algo que no se le dijo a Claude
RELATO_INICIO = re.compile(r'^(?:que|pero|porque|pq|o sea|osea|es que|me dijo|dijo|dijeron|tuve|tenia|tengo|'
                           r'estaba|estabamos|estamos|estaban|era|eran|fue|fuimos|fueron|habia|iba|ibamos|'
                           r'el otro dia|ese dia|mientras|aunque|ademas|nosotros|ellos|ellas|ustedes|cierro|le di|'
                           r'le dije|me hizo|nos)\b')
# solo para la 2.ª revisión (lo más dudoso): artículo o preposición al comienzo = trozo de otra frase
TROZO_INICIO = re.compile(r'^(?:con|en la|en el|en mi|de|del|al|le|les|lo|la|los|las|el|ella|un|una|unos|unas|mi|'
                          r'mis|su|sus|por)\b')


def _limpia(n):
    n = re.sub(r'\s+', ' ', (n or '').strip())
    return MULETILLA.sub('', n).strip()


def parece_orden(n):
    """True si la frase (normalizada) trae un verbo de orden ("pon", "revísala", "déjalo"...) en cualquier parte, un
 pedido ("necesito que...", "¿puedes...?") o empieza con "en YouTube Music/Brave...". Ante la duda, True."""
    s = _limpia(n)
    if not s:
        return False
    return bool(VERBO.search(s) or PEDIDO.search(s) or EN_SITIO.match(s))


def pregunta_clara(n, texto=''):
    """Pregunta de al menos 3 palabras ("¿qué hora es en Japón?", "y cuánto cuesta eso?"). "¿Qué?" o "verdad?" no."""
    s = _limpia(n)
    if len(s.split()) < 3:
        return False
    con_signo = '?' in (texto or '') or '？' in (texto or '')
    if PREGUNTA_SEGURA.match(s):
        return True
    if PREGUNTA_SIN_SIGNO.match(s) and not RELATO.search(s):     # 04-11: sin "?" de Whisper
        return True
    # "que/como/cuando/donde..." también abren relatos ("que me transcriba la wea..."): solo con "?" de Whisper
    return con_signo and (bool(PREGUNTA_INICIO.match(s)) or not RELATO.search(s))


def no_era_para_mi(n, texto='', via='', largo=10):
    """Motivo (texto corto para claudia.log) si la frase DUDOSA no era para Claude, o None (ante la duda: None).
 n = texto normalizado (sin tildes ni signos), texto = original (para ver el "?"), via = cómo llegó."""
    s = _limpia(n)
    if not s:
        return None
    if parece_orden(n) or pregunta_clara(n, texto) or NOMBRA.search(n or ''):
        return None
    if RELATO.search(s):
        return 'relato o charla con otra persona'
    if RELATO_INICIO.match(s):
        return 'empieza como charla con otra persona'
    if via == 'segunda':
        if TROZO_INICIO.match(s):
            return 'trozo de otra frase (2.ª revisión)'
        if len(s.split()) >= int(largo):
            return 'frase larga sin orden ni pregunta (2.ª revisión)'
    return None


def tras_interprete(n, texto='', tipo='', confianza=0.0):
    """Después del intérprete, para una frase que IBA a Claude (ya no era orden segura ni "¿Te refieres a...?"):
 motivo si no es orden ni pregunta clara ni nombra a Claude; None si sí debe ir a Claude."""
    if parece_orden(n) or pregunta_clara(n, texto) or NOMBRA.search(n or ''):
        return None
    return 'el intérprete no vio una orden (%s %d %%)' % (tipo or '?', round(float(confianza or 0) * 100))
