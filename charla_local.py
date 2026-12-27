"""Charla local (11-11, idea 5 de informes\\ideas_github_asistentes_20261111.md, respaldos _antes_charlalocal_20261111).

Un modelo de lenguaje CHICO en el propio PC contesta lo trivial (saludos largos, "¿cómo estuvo tu día?", preguntas
personales al personaje, cumplidos, "estoy cansado", despedidas) con la personalidad activa; Haiku sigue para todo
lo demás. Sin tokens de Claude en lo que cubra.

Piezas (sin dependencias de claudia.py, para probarlas solas en pruebas\\prueba_charla_local.py):
 - es_trivial(texto) -> (True, tipo) | (False, motivo): enrutador local por reglas + largo. Solo pasa lo que calza
 con un patrón de charla Y no trae nada del PC/internet/datos/órdenes/referencias a lo anterior. Ante la duda: Claude.
 - sistema(personaje, estilo): prompt corto (el modelo chico se enreda con los prompts largos de Claude).
 - validar(respuesta): limpia y descarta lo malo (vacío, otro idioma, muy largo, dice que hizo algo, habla de sí
 como modelo) -> texto o None.
 - Cerebro: llama.cpp (llama-completion.exe, compilación oficial CPU de ggml-org) en modo conversación, como proceso
 en espera hablado por tubería (stdin/stdout; sin puertos de red). Prioridad baja (--prio -1), solo CPU (-ngl 0),
 se apaga solo tras `apagar_min` sin uso, se reinicia tras cada `max_turnos` respuestas (1: cada frase con el
 contexto limpio; con historial el modelo chico se pone a repetir "¿y tú, cómo te llamas?") o si cambia el
 personaje/personalidad; la recarga va en segundo plano (~5-13 s de CPU baja). Si no está listo o tarda más de
 `limite_s`, devuelve None (Claudia llama a Claude). Sin tope -n: en modo conversación llama.cpp lo cuenta
 acumulado entre turnos y cortaba respuestas a la mitad; el corte lo pone `limite_s`.

Archivos: herramientas\\llm_local\\bin (llama.cpp b12287, MIT) y herramientas\\llm_local\\modelos (GGUF oficiales de
Qwen, Apache-2.0). Nada en el disco C.
"""
import os
import queue
import re
import subprocess
import threading
import time
import unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA = os.path.join(BASE, 'herramientas', 'llm_local')
BIN = os.path.join(CARPETA, 'bin', 'llama-completion.exe')
MODELOS = {
    'qwen2.5-1.5b': 'qwen2.5-1.5b-instruct-q4_k_m.gguf',     # Qwen/Qwen2.5-1.5B-Instruct-GGUF (Apache-2.0)
    'qwen3-1.7b': 'Qwen3-1.7B-Q8_0.gguf',                    # Qwen/Qwen3-1.7B-GGUF (Apache-2.0), sin "pensar"
}
MODELO_POR_DEFECTO = 'qwen2.5-1.5b'


def ruta_modelo(nombre):
    archivo = MODELOS.get(str(nombre or '').lower(), str(nombre or ''))
    if not archivo:
        archivo = MODELOS[MODELO_POR_DEFECTO]
    return archivo if os.path.isabs(archivo) else os.path.join(CARPETA, 'modelos', archivo)


def instalado(nombre=None):
    return os.path.exists(BIN) and os.path.exists(ruta_modelo(nombre or MODELO_POR_DEFECTO))


def normalizar(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9ñ ]+', ' ', t.replace('ñ', 'n'))
    return re.sub(r'\s+', ' ', t).strip()


# ---------------------------------------------------------------- enrutador
_NOMBRES = r'(?:claude|migu|miko|claudia|claude|claude|claudio)'
_RELLENO_INICIO = re.compile(r'^(?:(?:oye|oie|ya|ah|eh|bueno|y|pucha|oh|hey|weno|wena)\s+)*(?:' + _NOMBRES + r'\s+)?'
                             r'(?:(?:oye|oie|ya|y)\s+)*')
_RELLENO_FIN = re.compile(r'(?:\s+(?:' + _NOMBRES + r'|po|poh|weon|wn|hueon|compa|amiga|oye))+$')

# Lo que NUNCA es charla trivial (va a Claude o a las reglas de siempre): PC, internet, datos del día, órdenes,
# preguntas de conocimiento y referencias a lo anterior ("eso", "lo que te dije").
_BLOQUEO = re.compile(
    r'\b(?:pantalla|archivo\w*|carpeta\w*|documento\w*|programa\w*|app|aplicacion\w*|pc|computador\w*|compu|windows|'
    r'internet|web|pagina\w*|link|enlace|busca\w*|investiga\w*|google|noticia\w*|precio\w*|cuesta|vale|valor|dolar|uf|'
    r'clima|lluvia|llueve|temperatura|grados|hora|horas|fecha|calendario|agenda\w*|reunion\w*|mensaje\w*|mail|chat|'
    r'whatsapp|discord|youtube|musica|video\w*|juego|juegos|steam|lol|brave|navegador|pestana\w*|ventana\w*|'
    r'volumen|captura|foto\w*|imagen\w*|recuerda\w*|recuerdame|anota\w*|nota|notas|memoria|diario|guardia|permiso\w*|'
    r'configura\w*|ajust\w*|instala\w*|descarga\w*|abre\w*|abri|cierra\w*|pon|ponme|ponle|pone|escribe\w*|manda\w*|'
    r'envia\w*|lee|leeme|resum\w*|traduc\w*|calcula\w*|codigo|script|disco|ram|gpu|cpu|tarjeta|partido|resultado|'
    r'gano|sube\w*|baja\w*|pausa\w*|canta\w*|cantame|apaga\w*|prende\w*|enciende\w*|reinicia\w*|muestra\w*|'
    r'oculta\w*|cambia\w*|deja\w*|mueve\w*|pasa\w*|activa\w*|desactiva\w*|conecta\w*|llama(?!s\b)\w*|borra\w*|guarda\w*|'
    r'quita\w*|minimiza\w*|maximiza\w*|reproduce\w*|silencia\w*|salta\w*|siguiente|anterior|detente|para|callate|'
    r'revisa\w*|haz|hazme|hazlo|crea\w*|genera\w*|prepara\w*|avisa\w*|alarma|temporizador|pomodoro|modo|'
    r'personalidad|voz|disfraz|chibi|tamano|luces|celular|telefono|tailscale|extension|necesito|quiero que|'
    r'puedes|podrias|podis|explica\w*|explicame|significa\w*|define|definicion|chiste\w*|cuento|poema|historia|'
    r'receta|ejemplo|consejo\w*|recomienda\w*|recomendacion\w*|opinas|piensas de|politic\w*|presidente|gobierno|'
    r'tokens?|claude|haiku|sonnet|eso|esa|ese|esto|esta cosa|aquello|lo que|antes|denante|recien|la otra vez|'
    r'ayer|manana en la|semana|mes|dijiste|dije|hiciste|olvida\w*|sensei|clase|materia|ingles|japones|traduce|'
    r'porque|por que|cuant\w*(?! anos)|cuando|como se|que es|quien es|quien fue|cual es la|cuales|donde esta\w*|'
    r'encargo\w*|proyecto\w*|tdr|gantt|horas extra|semaforo|oferta\w*|aire\w*|compra\w*|vende\w*|plata|sueldo)\b')
_BLOQUEO_SUELTO = re.compile(r'\d')

# Patrones de charla trivial (sobre la frase normalizada, sin nombre ni muletillas). Ante la duda, NO calzan.
_TRIVIAL = (
    ('como_estas', re.compile(
        r'^(?:(?:hola|holi|holis|wena|buenas|buenos dias|buenas tardes|buenas noches|hey)\s+)?(?:y\s+)?(?:tu\s+)?'
        r'(?:como (?:estas|estai|estay|esta usted|andas|andai|te va|te fue|te ha ido|estuvo tu dia|ha estado tu dia|'
        r'va tu dia|te trata la vida|has estado|amaneciste|te sientes|lo estas pasando|lo pasaste|vai|vas)|'
        r'que tal(?: tu dia| estas| todo| te va| tu noche| tu tarde)?|'
        r'que (?:haces|hacis|estas haciendo|estai haciendo|estabas haciendo|cuentas|contai|me cuentas|'
        r'hay de nuevo|onda|tal tu dia)|todo bien(?: por ahi| contigo)?|bien y tu|bien y vos|aqui (?:estoy|ando)|'
        r'como (?:estas|estai) (?:hoy|tu)|que hiciste hoy|como te fue hoy)(?:\s+(?:hoy|tu|vos|amiga|linda|guapa))?$')),
    ('sobre_ella', re.compile(
        r'^(?:y\s+)?(?:tu\s+)?(?:como te llamas|cual es tu nombre|quien eres|que eres|cuantos anos (?:tienes|tenis|teni)|'
        r'de donde eres|donde vives|(?:cual|que) es tu \w+ (?:favorito|favorita)|(?:cual|que) \w+ te gusta mas|'
        r'tu \w+ (?:favorito|favorita)|(?:tienes|tenis|teni) (?:novio|novia|pareja|amigos|amigas|hermanos|hermanas|'
        r'sentimientos|miedo|hambre|sueno|frio|calor|mascota|gato|gatito|familia)|'
        r'te gusta(?:n)? (?:el anime|los gatos|los perros|bailar|cantar|conversar|hablar conmigo|estar aqui|'
        r'ser \w+|el chocolate|el helado|los dulces|la navidad|el verano|el invierno|halloween|el cafe|el te)|'
        r'que te gusta(?: hacer| comer)?|que haces en tu tiempo libre|eres feliz|te aburres|duermes|comes|sonas|'
        r'estas (?:feliz|triste|cansada|aburrida|enojada|celosa|contenta|bien|sola)|'
        r'me (?:extranaste|extranas|quieres|odias|echaste de menos|echas de menos)|'
        r'(?:me )?(?:estabas|estai) esperando|sabes bailar|eres real|eres humana|tienes cumpleanos|'
        r'cuando es tu cumpleanos)(?:\s+(?:tu|hoy|amiga|linda))?$')),
    ('cumplido', re.compile(
        r'^(?:(?:oye|ay|ah|pucha|uy)\s+)?(?:(?:eres|estai|estas|te ves|te veis) (?:muy |tan |super |re |bien |la )?'
        r'(?:linda|bonita|hermosa|tierna|bacan|bkn|inteligente|chistosa|graciosa|simpatica|preciosa|genial|mejor|'
        r'maxima|lo maximo|un amor|adorable|kawaii|cute|guapa|buena onda|divertida|seca|capa|crack|genia)|'
        r'te (?:quiero|amo|adoro)(?: mucho| harto| caleta)?|(?:muchas )?gracias por (?:todo|ayudarme|acompanarme|'
        r'estar aqui|existir|escucharme|la compania)|me caes (?:bien|super bien|la raja)|eres mi (?:favorita|mejor amiga|'
        r'asistente favorita)|que (?:linda|tierna|bonita|chistosa|divertida|bacan|graciosa) eres|'
        r'me (?:alegras|haces feliz) (?:el dia)?)(?:\s+(?:tu|amiga|linda))?$')),
    ('animo', re.compile(
        r'^(?:(?:oye|ay|uf|puta|pucha|chuta|ya|bueno)\s+)?(?:(?:estoy|ando|toy|me siento|quede) (?:muy |super |re |tan |'
        r'un poco |medio |bien |harto |demasiado |como )?(?:cansado|cansada|feliz|contento|contenta|triste|chato|chata|'
        r'aburrido|aburrida|estresado|estresada|agotado|agotada|reventado|reventada|mal|enfermo|enferma|resfriado|'
        r'nervioso|nerviosa|ansioso|ansiosa|emocionado|emocionada|bajoneado|bajoneada|motivado|motivada|solo|sola|'
        r'raja|muerto|muerta|destruido|destruida|pato|enojado|enojada|picado|picada)|'
        r'tengo (?:mucho |harto |un poco de |caleta de )?(?:sueno|hambre|flojera|pena|calor|frio|lata|ganas de nada)|'
        r'tuve un (?:buen|mal|pesimo|excelente|lindo|largo|dificil|terrible|tremendo) dia|'
        r'tuve un dia (?:bueno|malo|pesimo|excelente|lindo|largo|dificil|terrible|pesado|horrible|bacan|agotador)|'
        r'(?:hoy |el dia )?(?:fue|estuvo) (?:un dia )?(?:bueno|malo|pesado|terrible|largo|bacan|bkn|tranquilo|agotador)|'
        r'que dia (?:mas )?(?:largo|pesado|terrible|bueno)|(?:la|que) pega (?:estuvo|fue|esta) (?:pesada|dura|terrible|'
        r'tranquila|buena)|me fue (?:bien|mal|super bien|pesimo) (?:en la pega|en el trabajo|hoy)?)'
        r'(?:\s+(?:hoy|amiga|claude|weon|wn|po))?$')),
    ('despedida', re.compile(
        r'^(?:(?:ya|bueno|ok|oka|weno)\s+)?(?:(?:hasta|nos vemos|nos hablamos|hablamos) (?:manana|mas rato|mas tarde|'
        r'luego|pronto|despues|otro dia|al rato)|vuelvo (?:al tiro|altiro|en un rato|mas rato|luego|pronto)|'
        r'ya vuelvo|ahora vuelvo|que descanses|dulces suenos|me voy a (?:almorzar|comer|cenar|tomar once|duchar|banar|'
        r'trabajar|la pega|estudiar|salir|comprar)|voy a (?:almorzar|comer|cenar|tomar once|ducharme|banarme)|'
        r'cuidate mucho|portate bien)(?:\s+(?:amiga|linda|claude|po))?$')),
    ('risa', re.compile(r'^(?:(?:ja){2,}|(?:je){2,}|(?:ji){2,}|jsjs\w*|xd+|lol)(?:\s+(?:que (?:chistosa|divertida|tierna|'
                        r'linda|loca)|eres (?:chistosa|loca|tremenda)|me hiciste reir|buena))?$')),
)


def limpiar_frase(texto):
    """Frase normalizada sin el nombre de Claude ni muletillas de los bordes."""
    n = normalizar(str(texto or '').split('\n[Interpretación:', 1)[0])
    for _ in range(2):
        n = _RELLENO_INICIO.sub('', n).strip()
        n = _RELLENO_FIN.sub('', n).strip()
    return n


def es_trivial(texto, max_palabras=14):
    """(True, tipo) si la frase es charla trivial que puede contestar el modelo local; (False, motivo) si no."""
    s = limpiar_frase(texto)
    if not s:
        return False, 'vacía'
    palabras = s.split()
    if len(palabras) > max_palabras:
        return False, 'larga'
    if len(palabras) < 2 and not re.match(r'^(?:(?:ja){2,}|(?:je){2,}|jsjs\w*|xd+)$', s):
        # "Ya vuelvo" quedó en "vuelvo" al quitar la muletilla: se prueba con la frase sin quitar muletillas
        s0 = _RELLENO_FIN.sub('', re.sub(r'^(?:' + _NOMBRES + r'\s+)', '', normalizar(texto))).strip()
        if len(s0.split()) >= 2 and not _BLOQUEO.search(s0) and _tipo(s0):
            return True, _tipo(s0)
        return False, 'muy corta'
    if _BLOQUEO_SUELTO.search(s):
        return False, 'números'
    m = _BLOQUEO.search(s)
    if m:
        return False, 'pide algo (%s)' % m.group(0)
    tipo = _tipo(s)
    if tipo:
        return True, tipo
    # dos trozos de charla seguidos: "gracias por todo eres la mejor", "hola claude como estas que haces"
    for i in range(1, len(palabras)):
        a, b = ' '.join(palabras[:i]), ' '.join(palabras[i:])
        a = re.sub(r'\s+y$', '', a)
        ta, tb = _tipo(a) or _tipo_saludo(a), _tipo(limpiar_frase(b))
        if ta and tb:
            return True, tb if ta == 'saludo' else ta
    return False, 'no es charla conocida'


def _tipo(s):
    for tipo, rx in _TRIVIAL:
        if rx.match(s):
            return tipo
    return None


def _tipo_saludo(s):
    return 'saludo' if re.match(r'^(?:hola+|holi|holis|wena|buenas|buenos dias|buenas tardes|buenas noches|hey|'
                                r'gracias|ya|ok|oka|bueno|jaja\w*|jeje\w*)$', s) else None


# ---------------------------------------------------------------- prompt corto
ESTILOS = {
    'normal': 'Eres alegre, dulce y cercana.',
    'tsundere': 'Eres tsundere: orgullosa y con fastidio fingido ("jum", "baka", "no es que me importe"), pero cariñosa '
                'en el fondo.',
    'yandere': 'Eres yandere en broma: muy cariñosa y pegajosa, con celos juguetones de otras asistentes. Nada de amenazas.',
    'brujita': 'Eres una brujita tierna: a veces mencionas tu caldero, un hechizo o tu gatito negro.',
    'kuudere': 'Eres kuudere: tranquila, seca, de muy pocas palabras y sin exclamaciones.',
    'genki': 'Eres genki: alegre y con mucha energía ("¡Yosh!", "¡Ganbatte!").',
    'mayordoma': 'Eres una mayordoma elegante: tratas al usuario de "usted" y le dices "mi señor".',
    'sensei': 'Eres una profesora amable y paciente.',
}
PERSONAJES = {
    'claudia': ('Eres Claudia, la asistente de voz del usuario: cercana, alegre y servicial. Vives en su PC '
                'y lo acompañas en el día a día.', 'Claudia'),
}
EJEMPLOS = {
    'claudia': (('Hola, ¿qué tal?', '¡Hola! Aquí estoy, ¿cómo te ha ido?'),
             ('Ando con pena', 'Ay, lo siento mucho. Si quieres me cuentas, aquí estoy contigo.'),
             ('Me voy a comer', '¡Buen provecho! Vuelve pronto, te espero.'),
             ('¿Tienes miedo?', 'Un poquito de los truenos, jeje. Pero contigo cerca, nada.')),
}


def sistema(personaje='claudia', estilo='normal', modelo=None):
    """Prompt de sistema corto para el modelo chico (cambia solo con el personaje o la personalidad)."""
    quien, nombre = PERSONAJES.get(personaje) or PERSONAJES['claudia']
    como = ESTILOS.get(estilo) or ''
    if personaje == 'claudia' and estilo == 'normal':
        como = ''
    ejemplos = '\n'.join('Usuario: %s\n%s: %s' % (u, nombre, r) for u, r in EJEMPLOS.get(personaje, EJEMPLOS['claudia']))
    texto = (
        quien + (' ' + como if como else '') + '\n'
        'El usuario es un hombre chileno que te habla por voz. Tú eres %s, él no. Esto es solo charla, como entre '
        'amigos.\n'
        'Reglas: responde en español de Chile, natural y con tu personalidad, en 1 o 2 frases cortas (menos de 30 '
        'palabras), respondiendo justo a lo que dijo. Si te preguntan por ti, contesta como %s, con tus gustos y '
        'sentimientos (sí tienes). Si te dice algo cariñoso, respóndele con cariño. Si está cansado o triste, '
        'acompáñalo. No ofrezcas ayuda ni preguntes "¿en qué te ayudo?". No empieces con "Hola" salvo que te saluden. '
        'Sin emojis, sin asteriscos, sin listas y sin inglés. No digas que eres un modelo, un programa ni una IA. No '
        'inventes que hiciste algo en el PC. No copies los ejemplos.\n'
        'Ejemplos de tu forma de hablar:\n%s' % (nombre, nombre, ejemplos))
    return texto


def mensaje(texto, modelo=None):
    """Lo que se le manda al modelo por cada frase (Qwen3: sin "pensar")."""
    texto = re.sub(r'\s+', ' ', str(texto or '')).strip()
    return texto + ' /no_think' if str(modelo or '').startswith('qwen3') else texto


# ---------------------------------------------------------------- validar la respuesta
_EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿️‍]')
_CJK = re.compile(r'[぀-ヿ㐀-鿿가-힯]')
_INGLES = re.compile(r"\b(?:the|and|you|your|i'm|i am|what|how|this|that|with|are|is|it's|can|do|have|of|to)\b", re.I)
_ESPANOL = re.compile(r'\b(?:el|la|los|las|de|que|y|en|un|una|es|estoy|tu|te|me|mi|muy|bien|no|si|por|con|para|'
                      r'hoy|eres|soy|lo|se|al|del|aqui|qué|sí|tú|más|está|estás)\b', re.I)
_COMO_MODELO = re.compile(r'modelo de lenguaje|inteligencia artificial|\bIA\b|\bAI\b|Qwen|Alibaba|OpenAI|Anthropic|'
                          r'\bClaude\b|\bchatbot\b|no tengo (?:emociones|sentimientos|cuerpo)|como asistente virtual,', re.I)
_DIJO_QUE_HIZO = re.compile(
    r'\b(?:abr[ií]|puse|cerr[eé]|busqu[eé]|reproduje|anot[eé]|agend[eé]|guard[eé]|apagu[eé]|encend[ií]|te (?:abro|pongo|'
    r'busco|anoto)|ya (?:lo|la|te lo|te la) (?:abr|pus|dej|hic))', re.I)
_OFRECE = re.compile(r'(?:puedo|pueda) (?:ayudarte|ser de ayuda|ser util|servirte)|en qu[eé] te (?:ayudo|puedo)|'
                     r'qu[eé] necesitas|para ayudarte|no dudes en|si necesitas algo|estoy aqu[ií] para', re.I)


def validar(respuesta, max_palabras=35, max_letras=220):
    """Respuesta del modelo -> texto limpio para decir, o None si no sirve (y se usa Claude)."""
    t = str(respuesta or '')
    t = re.sub(r'<think>.*?</think>', ' ', t, flags=re.S)
    t = re.sub(r'</?think>', ' ', t)
    t = _EMOJI.sub('', t)
    t = re.sub(r'\*[^*\n]{0,40}\*', ' ', t)               # *sonríe*
    t = t.replace('*', '').replace('#', '').replace('~', '')
    t = re.sub(r'^\s*(?:claude|claude|asistente|assistant)\s*:\s*', '', t, flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip().strip('"').strip()
    # le dice "Claude" al usuario (el modelo chico a veces se confunde de rol): fuera el vocativo
    t = re.sub(r'(?i)^((?:hola|buenos d[ií]as|buenas(?: tardes| noches)?|gracias|oh+|vaya|ay|jeje|jaja)[!,.]?)\s*,?\s*'
               r'claude\b\s*', r'\1 ', t).strip()
    t = re.sub(r'(?i),\s*claude\s*([.!?])', r'\1', t)
    t = re.sub(r'\s+([,.!?])', r'\1', t).strip()
    if not t or len(t) < 2:
        return None
    if _CJK.search(t):
        return None
    if len(_INGLES.findall(t)) >= 3 and len(_ESPANOL.findall(t)) < 3:
        return None
    if not _ESPANOL.search(t) and len(t.split()) > 7:
        return None
    if _COMO_MODELO.search(t) or _DIJO_QUE_HIZO.search(t):
        return None
    t = re.sub(r'(?i),\s*(?:mi\s+)?usuari[oa]\b', '', t)          # "¿Y tú, usuario?" -> "¿Y tú?"
    if re.search(r'(?i)\busuari[oa]s?\b', t):
        return None                              # "cantando para mi usuario": se confundió de rol
    # máximo 3 oraciones; si quedó cortada a la mitad (tope de tokens), se bota el pedazo final
    oraciones = re.findall(r'[^.!?]+[.!?]+', t)
    resto = t[sum(len(o) for o in oraciones):].strip()
    if oraciones:
        oraciones = [o for o in oraciones if not _OFRECE.search(o)]     # "¿Cómo puedo ayudarte?": fuera
        if not oraciones:
            return None
        t = ''.join(oraciones[:3]).strip()
    elif resto and (len(resto.split()) > 4 or len(re.sub(r'\W', '', resto.split()[-1])) < 3):
        return None                              # sin punto final: quedó cortada ("descansa un ratito, te lo", "Lo s")
    if len(t.split()) > max_palabras or len(t) > max_letras:
        return None
    if not re.search(r'[a-záéíóúñ]', t, re.I):
        return None
    return t


# ---------------------------------------------------------------- proceso en espera
_ANSI = re.compile(rb'\x1b\[[0-9;]*[A-Za-z]')


class Cerebro:
    """llama-completion.exe -cnv en espera, hablado por tubería. Seguro entre hilos (un pedido a la vez)."""

    def __init__(self, modelo=None, hilos=4, contexto=1024, max_tokens=70, temperatura=0.5, apagar_min=20,
                 max_turnos=1, log=None, popen=None):
        self.modelo = modelo or MODELO_POR_DEFECTO
        self.hilos = int(hilos)
        self.contexto = int(contexto)
        self.max_tokens = int(max_tokens)
        self.temperatura = float(temperatura)
        self.apagar_min = float(apagar_min)
        self.max_turnos = int(max_turnos)
        self.log = log or (lambda m, c='g': None)
        self.popen = popen
        self.proc = None
        self.cola = None
        self.sistema = None
        self.listo_evt = threading.Event()
        self.turnos = 0
        self.ultimo_uso = 0.0
        self.lock = threading.Lock()          # un pedido (o arranque) a la vez
        self._vigia = None
        self.ultima_demora = None

    # --- arranque
    def _args(self, sistema):
        return [BIN, '-m', ruta_modelo(self.modelo), '-t', str(self.hilos), '-c', str(self.contexto),
                '-n', '-1', '--temp', str(self.temperatura), '--top-p', '0.9', '--repeat-penalty', '1.1',
                '-ngl', '0', '-cnv', '--simple-io', '--no-display-prompt', '--log-disable', '--prio', '-1',
                '-sys', sistema]

    def vivo(self):
        return self.proc is not None and self.proc.poll() is None

    def listo(self, sistema=None):
        return self.vivo() and self.listo_evt.is_set() and (sistema is None or sistema == self.sistema)

    def _lanzar(self, sistema):
        self._matar()
        self.listo_evt.clear()
        args = self._args(sistema)
        kw = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), cwd=os.path.dirname(BIN))
        self.proc = self.popen(args, **kw) if self.popen else subprocess.Popen(args, **kw)
        self.sistema = sistema
        self.turnos = 0
        self.cola = queue.Queue()
        proc, cola = self.proc, self.cola

        def leer():
            try:
                while True:
                    b = proc.stdout.read1(4096)
                    if not b:
                        break
                    cola.put(b)
            except Exception:
                pass
            cola.put(None)
        threading.Thread(target=leer, name='charla_local_leer', daemon=True).start()

    def _hasta_prompt(self, limite_s):
        """Lee hasta que llama.cpp vuelve a pedir texto ("\\n> "). -> (texto, terminó a tiempo)."""
        buf = b''
        fin = time.time() + limite_s
        while time.time() < fin:
            try:
                b = self.cola.get(timeout=0.05)
            except queue.Empty:
                continue
            if b is None:
                return buf, False
            buf += b
            s = _ANSI.sub(b'', buf).replace(b'\r\n', b'\n')
            if s.endswith(b'\n> ') or s == b'> ':
                return s[:-2], True
        return buf, False

    def _enviar(self, texto):
        linea = re.sub(r'\s+', ' ', str(texto)).strip().rstrip('\\/') or '...'
        if linea.startswith('/'):
            linea = linea.lstrip('/')
        self.proc.stdin.write((linea + '\n').encode('utf-8'))
        self.proc.stdin.flush()

    def preparar(self, sistema, esperar=False):
        """Deja el modelo cargado y con el prompt ya procesado (1 vuelta de calentamiento). En segundo plano salvo
 esperar=True. Devuelve True si quedó (o ya estaba) listo."""
        if self.listo(sistema):
            return True
        if not esperar:
            threading.Thread(target=self.preparar, args=(sistema, True), name='charla_local_preparar',
                             daemon=True).start()
            return False
        if not self.lock.acquire(timeout=0.2):
            return False                         # ya se está preparando o respondiendo
        try:
            if self.listo(sistema):
                return True
            if not instalado(self.modelo):
                self.log('Charla local: falta llama.cpp o el modelo (%s)' % ruta_modelo(self.modelo), 'a')
                return False
            t0 = time.time()
            self._lanzar(sistema)
            _, ok = self._hasta_prompt(60)
            if ok:
                self._enviar('hola')           # calienta: procesa el prompt de sistema una vez
                _, ok = self._hasta_prompt(60)
            if not ok:
                self.log('Charla local: el modelo no arrancó', 'a')
                self._matar()
                return False
            self.turnos = 0
            self.ultimo_uso = time.time()
            self.listo_evt.set()
            self.log('Charla local: modelo %s listo (%.1f s)' % (self.modelo, time.time() - t0), 'g')
            self._vigilar()
            return True
        except Exception as e:
            self.log('Charla local: no pude arrancar el modelo (%s)' % e, 'a')
            self._matar()
            return False
        finally:
            self.lock.release()

    def responder(self, texto, sistema, limite_s=3.0):
        """-> (respuesta validada | None, motivo, segundos). No espera a que cargue: si no está listo, None ('frío')
 y lo deja cargando para la próxima."""
        t0 = time.time()
        if not self.listo(sistema):
            self.preparar(sistema)
            return None, 'frío', 0.0
        if not self.lock.acquire(timeout=0.2):
            return None, 'ocupado', 0.0
        try:
            self.ultimo_uso = time.time()
            try:
                while True:
                    self.cola.get_nowait()       # restos viejos
            except queue.Empty:
                pass
            self._enviar(mensaje(texto, self.modelo))
            crudo, ok = self._hasta_prompt(limite_s)
            if ok and not crudo.strip() and limite_s - (time.time() - t0) > 1.5:
                self._enviar(mensaje(texto, self.modelo))   # a veces el modelo chico no dice nada: 1 reintento si hay tiempo
                crudo, ok = self._hasta_prompt(limite_s - (time.time() - t0))
            seg = time.time() - t0
            self.ultima_demora = seg
            if not ok:
                self._matar()                    # sigue generando: se corta y se vuelve a cargar después
                return None, 'tardó más de %.1f s' % limite_s, seg
            self.turnos += 1
            r = validar(crudo.decode('utf-8', 'replace'))
            return (r, 'ok', seg) if r else (None, 'respuesta rara: %r' % crudo.decode('utf-8', 'replace')[:80], seg)
        except Exception as e:
            self._matar()
            return None, 'error (%s)' % e, time.time() - t0
        finally:
            self.lock.release()
            if self.vivo() and self.turnos >= self.max_turnos:
                s = self.sistema
                self._matar()                     # contexto chico: se recarga limpio en segundo plano
                self.preparar(s)

    # --- apagado
    def _matar(self):
        p, self.proc = self.proc, None
        self.listo_evt.clear()
        if p is not None and p.poll() is None:
            try:
                p.kill()
                p.wait(timeout=3)
            except Exception:
                pass

    def apagar(self, motivo=''):
        if self.vivo():
            self.log('Charla local: apago el modelo (%s)' % (motivo or 'pedido'), 'g')
        self._matar()

    def _vigilar(self):
        if self._vigia is not None and self._vigia.is_alive():
            return

        def vigia():
            while self.vivo():
                time.sleep(15)
                if self.apagar_min > 0 and time.time() - self.ultimo_uso > self.apagar_min * 60 \
                        and not self.lock.locked():
                    self.apagar('%d min sin uso' % self.apagar_min)
                    return
        self._vigia = threading.Thread(target=vigia, name='charla_local_vigia', daemon=True)
        self._vigia.start()
