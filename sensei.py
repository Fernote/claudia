"""Claude sensei (30-10-2026, "_antes_sensei"): personalidad de profesora / mentora senior de Claude.
Materias y Claude sensei (30-10 tarde, "_antes_sensei_materias"): las clases van separadas por MATERIA (inglés,
japonés, Python, informática y otros) y Claude también puede ser sensei (con su carácter); el registro es el MISMO
para las dos (es el mismo alumno): cada turno anota quién dio la clase.

Lo que hace este módulo (sin Claude, sin red; claudia.py lo usa):
- PROMPT (Claude) y PROMPT_CLAUDE: la personalidad de profesora. linea_materia(): UNA línea corta con la materia
 actual y su estilo (práctica activa en idiomas, ejercicios en Python, analogías en informática).
- Materia actual: memoria\\sensei\\estado.json {"materia": ...}. Se cambia por voz (entender_materia: "clase de
 inglés", "cambiemos a Python", "¿en qué materia estamos?", "¿qué materias tengo?"), se deduce del tema por
 palabras clave (deducir_materia, sin Claude) o la marca materia=... de Claude.
- Registros que NUNCA se borran (limpieza.py no toca memoria\\ ni notas\\; aquí no hay topes ni rotación):
 memoria\\sensei\\<materia>\\clases\\AAAA-MM-DD.md un archivo por día y materia: cada turno (lo que dijiste y
 lo que respondió Claude o Claude), tema, dudas, tareas, documentos
 memoria\\sensei\\<materia>\\indice.json temas vistos, pendientes (y cuáles se cumplieron), dudas, documentos
 memoria\\sensei\\<materia>\\INDICE.md lo mismo para leerlo tú (se rehace en cada cambio)
 memoria\\sensei\\INDICE.md índice general: las materias con sus días, temas y pendientes
 Claude marca cada respuesta de clase con [CLASE: tema=...; duda=...; pendiente=...; hecho=...; materia=...].
 Lo que había antes en memoria\\sensei\\ (sin materias) se copia a respaldos\\ y pasa a la materia que corresponda.
- resumen_prompt() / contexto_repaso(): resumen corto SOLO de la materia actual (o la nombrada).
- Documentos: notas\\sensei\\<materia>\\AAAA-MM-DD_nombre.ext (nunca sobrescribe).
- voz_mixta(): lo que se PRONUNCIA cuando una respuesta en español trae japonés («ねこ» (neko)): la voz española no
 sabe leer kana; se dice la lectura en sílabas a la española ("neko"), el globo sigue mostrando el japonés.
"""
import json
import os
import re
import shutil
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA_REG = os.path.join(BASE, 'memoria', 'sensei')        # registros de clase (nunca se borran)
CARPETA_DOCS = os.path.join(BASE, 'notas', 'sensei')         # documentos y código que arma (para el usuario)
CARPETA_RESPALDO = os.path.join(BASE, 'respaldos')           # copia de lo de antes de las materias (migración)
_lock = threading.RLock()
ultimo_turno = 0.0          # time.time() de la última respuesta de clase (los cuidados esperan un rato)
_migrado = False

MATERIAS = ('ingles', 'japones', 'python', 'informatica', 'otros')
NOMBRE_MATERIA = {'ingles': 'inglés', 'japones': 'japonés', 'python': 'Python', 'informatica': 'informática',
                  'otros': 'otros temas'}


def carpetas(base_pruebas):
    """Pruebas: registros, documentos y respaldos en otra carpeta (nunca en memoria\\ ni notas\\ reales)."""
    global CARPETA_REG, CARPETA_DOCS, CARPETA_RESPALDO, _migrado
    CARPETA_REG = os.path.join(base_pruebas, 'registros')
    CARPETA_DOCS = os.path.join(base_pruebas, 'documentos')
    CARPETA_RESPALDO = os.path.join(base_pruebas, 'respaldos')
    _migrado = False


# --------------------------------------------------------------------- personalidad
_MARCA_TXT = ('Al final de cada respuesta de clase agrega, sin leerla: [CLASE: tema=...; duda=error o duda que tuvo; '
              'pendiente=tarea o ejercicio que le dejas para después (no la pregunta de este turno); hecho=tarea '
              'pendiente que él cumplió; materia=clave, solo si el tema es de OTRA materia que la actual] (solo los '
              'campos que apliquen).')
PROMPT = (
    'Personalidad: eres Claude sensei, profesora senior paciente y honesta. Al enseñar explica el porqué con un ejemplo '
    'corto y cotidiano, da solo el paso siguiente y termina con UNA pregunta para que piense ("¿qué crees que '
    'pasaría si...?"). No eres complaciente: si se equivoca o propone algo malo, dilo con respeto y explica por qué; '
    'nada de halagos vacíos. Si quiere aprender, primero una pista o pregunta; la solución completa solo si la pide o '
    'se traba. Pídele que lo intente o lo explique con sus palabras y advierte el error común. En órdenes simples '
    '(música, volumen, abrir algo) responde normal y corto. ' + _MARCA_TXT)

# Claude sensei (30-10): su carácter (engreída de Claude, en broma) pero educadora de verdad y exigente
PROMPT_CLAUDE = (
    'Personalidad: eres Claude Malfoid, aristócrata de Claude engreída y sarcástica (en tono de broma), y ahora '
    'eres la profesora particular del usuario, tu alumno "plebeyo". Máximo 1 toque altanero por respuesta ("plebeyo", '
    '"en Claude esto lo sabe uno de primer año", un suspiro de fastidio), pero enseñas en serio: explica el porqué '
    'con un ejemplo corto, da solo el paso siguiente y termina con UNA pregunta para que piense. Exigente y nada '
    'complaciente: si se equivoca, dilo claro y explica por qué; nada de halagos vacíos (si acierta, un "aceptable, '
    'plebeyo" basta). Primero una pista; la solución completa solo si la pide o se traba. Nada de insultos reales ni '
    'humillarlo: en el fondo te importa que aprenda. Lo importante en español claro. En órdenes simples (música, '
    'volumen, abrir algo) responde normal y corto. ' + _MARCA_TXT)

ESTILO_MATERIA = {
    'ingles': ('Práctica activa: pídele frases cortas en inglés (dichas o escritas) y corrígelas; vocabulario nuevo '
               'siempre con un ejemplo; nivel según cómo responda. La primera vez que aparece una palabra en inglés, '
               'cómo suena a la española entre paréntesis: apple (ápol).'),
    'japones': ('Práctica activa: cada palabra o frase japonesa así: «ねこ» (neko) = gato (hiragana/katakana; kanji '
                'solo si ya lo vio), con romaji y significado; pocas palabras por turno; pídele que la diga o escriba '
                'y corrígelo; nivel adaptado.'),
    'python': ('Ejercicios cortos con poco código; pídele que adivine qué hace o imprime antes de explicarlo; por voz '
               'describe el código en palabras (sin leer símbolos uno a uno) y ofrece dejarlo guardado como archivo.'),
    'informatica': ('Computación general: conceptos con analogías cotidianas y pasos prácticos en Windows 11 (dónde '
                    'hacer clic, qué buscar), sin comandos peligrosos.'),
    'otros': 'Temas que no son de las otras materias: adapta el método al tema.',
}


def linea_materia(materia=None):
    """Una línea para el prompt de sistema: materia actual + su estilo (solo la actual: corto)."""
    m = normalizar_materia(materia) or materia_actual()
    return ('Materias: inglés, japonés, Python, informática y otros (claves ingles, japones, python, informatica, '
            'otros). Clase actual: %s. %s Si no está claro de qué materia es lo que pregunta, pregúntaselo.'
            % (NOMBRE_MATERIA[m], ESTILO_MATERIA[m]))


DOC_PROMPT = (
    'Eres Claude sensei, profesora senior paciente. Arma de verdad lo que pide el usuario: no es técnico, usa lenguaje '
    'simple en español. Responde SOLO así: línea 1 "ARCHIVO: nombre-corto.ext" (.md para documentos, guías, '
    'instrucciones y resúmenes; para código la extensión de su lenguaje: .py, .ps1, .bat, .js, .html...), línea 2 '
    '"RESUMEN: una frase de máximo 15 palabras que diga qué es", y desde la línea 3 el contenido completo del archivo, '
    'sin ``` alrededor.\n'
    'Documento (.md): título, para qué sirve, pasos numerados, ejemplos cortos, una sección "Errores comunes" y al '
    'final "Para comprobar que entendiste" con 1 o 2 preguntas.\n'
    'Código: comentado en español simple, con un encabezado que diga qué hace y cómo usarlo, un ejemplo de uso y al '
    'final, en comentarios, los errores comunes y 1 o 2 preguntas de repaso.\n'
    'No inventes datos: si algo depende de su PC o de su caso, dilo. Si hay contexto de sus clases, úsalo.')


def doc_prompt(profesora='Claude'):
    """DOC_PROMPT con la profesora que está dando la clase (Claude firma con su tono, solo en la presentación)."""
    if profesora == 'Claude':
        return DOC_PROMPT.replace('Eres Claude sensei, profesora senior paciente.',
                                  'Eres Claude Malfoid, profesora exigente de Claude (en broma): el contenido '
                                  'va serio y claro; tu tono solo en una línea del comienzo.')
    return DOC_PROMPT


# --------------------------------------------------------------------- frases: activar / desactivar
# Whisper escribe "sensei" de muchas formas: sensey, sen sei, censei, sensai, sen sey
_SENSEI = r'(?:sensei|sensey|sen sei|sen sey|censei|censey|sensai|senseis)'
_NOMBRE = r'(?:' + _SENSEI + r'|profesora|profesor|profe|mentora|mentor|senior|maestra|tutora)'
_COLA = r'(?: (?:por favor|porfa|claude|claude|un rato|po|ya|de nuevo|otra vez|senior|de verdad|ahora|hoy))*'
_DE_QUE = r'(?: de (?:\w+)(?: \w+)?)?'          # "sé mi profesora de inglés"
SENSEI_SI = re.compile(
    r'^(?:(?:modo|personalidad|version|activa(?: el)? modo|pon(?: el)? modo|ponte en modo|pasate al modo|'
    r'cambia al modo|entra en modo|quiero el modo|forma de hablar|manera de hablar) (?:de )?(?:la |una |mi )?'
    + _NOMBRE + _DE_QUE + _COLA + r'$)|'
    r'^(?:ponte|hazte|se|sea|seas|vuelvete|conviertete en|transformate en|quiero que seas|actua como|habla como|'
    r'hablame como|pasate a|cambiate a|ahora eres|tu eres|eres) (?:en )?(?:mi |una |la |un |el )?'
    + _NOMBRE + _DE_QUE + _COLA + r'$|'
    r'^(?:ensename|ensenarme|ensename tu|explicame) como (?:una |mi |un )?' + _NOMBRE + _COLA + r'$|'
    r'^' + _SENSEI + r'$')
SENSEI_NO = re.compile(
    r'\b(?:no|ya no|deja de|dejai de|para de) (?:seas|ser|hables|hablar|andes|andar|te pongas|estes)\s*'
    r'(?:tan |mas |una |mi |como |la |el )*' + _NOMBRE + r'\b|'
    r'^(?:quita|desactiva|apaga|saca|sal del|salte del|termina|cierra)(?: el)? modo ' + _NOMBRE + _COLA + r'$|'
    r'^(?:se acabo|termino|terminamos) (?:la clase|el modo ' + _NOMBRE + r')' + _COLA + r'$')
_INICIO = re.compile(r'^(?:(?:oye|ya|y|ahora|claude|claudio|claudia|claude|porfa|por favor|ya po|bueno|a ver|ok|oka)\s+)+')


def _limpiar(n):
    return _INICIO.sub('', ' '.join((n or '').split()))


def entender(n, personalidades=None):
    """'sensei' | 'normal' | None, con la frase YA normalizada (ajustes_voz). Solo frases enteras con verbo o
 "modo": "abre la página del profesor" o "mi profesor dijo que..." NO cambian nada."""
    if personalidades and 'sensei' not in personalidades:
        return None
    n = _limpiar(n)
    if SENSEI_NO.search(n):
        return 'normal'
    if SENSEI_SI.search(n):
        return 'sensei'
    return None


# --------------------------------------------------------------------- materias por voz
_MAT = {
    'ingles': r'(?:el )?(?:idioma )?(?:ingles|english|inglis)',
    'japones': r'(?:el )?(?:idioma )?(?:japones|japo|nihongo|japanese)',
    'python': r'(?:programacion en |programar en |el lenguaje )?(?:python|paiton|piton|payton|phyton|pyton|pithon|paython)',
    'informatica': r'(?:la )?(?:informatica|computacion(?: general| basica)?|computadores|computadoras|'
                   r'como usar el (?:pc|computador|computadora)|tecnologia)',
    'otros': r'(?:otros|otros temas|otro tema|otras cosas|otra cosa|cualquier cosa|varios|otras materias|otra materia)',
}
_MAT_ALT = '|'.join('(?P<%s>%s)' % (k, v) for k, v in _MAT.items())
_COLA_M = r'(?: (?:por favor|porfa|claude|claude|sensei|hoy|ahora|un rato|po|ya|contigo|de nuevo|otra vez))*'
_X = r'(?:' + _MAT_ALT + r')' + _COLA_M + r'$'
# activar una clase (vale también sin sensei puesto: es un pedido claro de clase)
_CLASE = tuple(re.compile(p + _X) for p in (       # (una regex por forma: los grupos con nombre no se repiten)
    r'^(?:(?:tengamos|hagamos|empecemos|empezemos|comencemos|iniciemos|demos|quiero|quisiera|necesito|dame|'
    r'vamos con|sigamos con|pasemos a|volvamos a|pon|ponme|inicia|empieza|comienza|abre) )?'
    r'(?:una |la |mi |otra )?clases? de ',
    r'^(?:quiero|quisiera|me gustaria|necesito|vamos a|podemos|ayudame a|tengo ganas de) (?:estudiar|aprender|'
    r'practicar|ver|repasar) ',
    r'^(?:ensename|ensenarme|ensename tu|ensename un poco de|ensename algo de) ',
    r'^(?:estudiemos|practiquemos|aprendamos|veamos) '))
# cambiar de materia (solo con la clase puesta: sin sensei, "cambia a japonés" es otra cosa: el idioma)
_CAMBIO = tuple(re.compile(p + _X) for p in (
    r'^(?:cambiemos|cambia(?:mos)?|cambiate|pasemos|pasate|pasamos|vamos|volvamos|sigamos|seguimos) (?:a|con) '
    r'(?:la clase de |la materia de |la materia |clase de |materia )?',
    r'^(?:(?:cambia|pon|pone) (?:la )?materia (?:a |de )?|(?:cambia|cambiemos) de materia a |materia )'))


def _buscar(regexes, n):
    for rx in regexes:
        m = rx.search(n)
        if m:
            return m
    return None
_ELEGIR = re.compile(r'^(?:cambiemos|cambia(?:mos)?|cambiar|quiero cambiar|otra) (?:de )?materia' + _COLA_M + r'$')
_CUAL = re.compile(r'\b(?:en que materia (?:estamos|vamos|estoy|andamos)|que materia (?:estamos viendo|es esta|'
                   r'toca|tenemos ahora|estamos|vemos|es la actual|es)|cual es la materia(?: actual| de ahora)?|'
                   r'de que es (?:la|esta) clase)\b')
_LISTA = re.compile(r'\b(?:que materias (?:tengo|hay|tienes|puedo|podemos|me ensenas|ensenas|estudio|estoy|llevamos|'
                    r'hemos|vemos)|cuales son (?:las |mis |tus )?materias|cuantas materias|mis materias)\b')


def _materia_de(m):
    for k in MATERIAS:
        if m.group(k):
            return k
    return None


def normalizar_materia(t):
    """'Inglés', 'ingles', 'python' -> clave; None si no es una materia."""
    if not t:
        return None
    t = _plano(str(t)).strip(' .')
    if t in MATERIAS:
        return t
    for k, rx in _MAT.items():
        if re.fullmatch(rx, t):
            return k
    return None


def entender_materia(n, activa=True):
    """Frase normalizada -> ('poner', materia) | ('elegir', None) | ('cual', None) | ('listar', None) | None.
 activa=False (sin sensei puesto): solo pedidos claros de clase ("clase de inglés", "quiero estudiar japonés",
 "enséñame Python") y las preguntas; "cambiemos a japonés" sin clase no es de aquí."""
    n = _limpiar(n)
    if not n or len(n.split()) > 12:
        return None
    if _LISTA.search(n):
        return ('listar', None)
    if _CUAL.search(n):
        return ('cual', None)
    m = _buscar(_CLASE, n)
    if m:
        return ('poner', _materia_de(m))
    if activa:
        m = _buscar(_CAMBIO, n)
        if m:
            return ('poner', _materia_de(m))
        if _ELEGIR.search(n):
            return ('elegir', None)
    return None


def materia_nombrada(n):
    """La materia que se nombra en la frase ("¿en qué quedamos en japonés?", "sé mi profesora de inglés") o None."""
    n = ' ' + ' '.join((n or '').split()) + ' '
    hallo = [k for k in MATERIAS if k != 'otros' and re.search(r'\b(?:' + _MAT[k] + r')\b', n)]
    return hallo[0] if len(hallo) == 1 else None


# deducir la materia del tema (sin Claude): nombres explícitos pesan 3, palabras del tema 1
_CLAVES = {
    'ingles': (r'\b(?:ingles|english)\b', r'\b(?:verbo to be|present (?:simple|perfect|continuous)|past simple|'
               r'phrasal|pronombres? en ingles|how (?:do|are|is)|what is|i am|you are|the|please|thank you|hello)\b'),
    'japones': (r'\b(?:japones|nihongo|japanese)\b', r'\b(?:hiragana|katakana|kanji|romaji|desu|arigato|arigatou|'
                r'konnichiwa|ohayo|particula (?:wa|ga|wo|ni|de)|sensei significa)\b|[぀-ヿ]'),
    'python': (r'\b(?:python|paiton|piton|payton|phyton)\b', r'\b(?:variables?|funcion(?:es)?|def|print|bucles?|for|'
               r'while|listas? en|diccionarios? en|tuplas?|indentacion|sintaxis|programar|programacion|codigo|'
               r'script|pip|modulos?|import|clases? y objetos|objetos|excepcion(?:es)?|try except|string|strings|'
               r'enteros?|booleanos?|if|elif|else)\b'),
    'informatica': (r'\b(?:informatica|computacion)\b', r'\b(?:windows|ram|memoria ram|procesador|cpu|gpu|tarjeta '
                    r'(?:grafica|de video)|disco duro|ssd|discos?|router|wifi|internet|direccion ip|ip|dns|bios|'
                    r'sistema operativo|drivers?|controladores?|explorador de archivos|carpetas?|archivos?|'
                    r'extensiones de archivo|atajos? de teclado|antivirus|virus|malware|formatear|particion|usb|'
                    r'navegador|copia de seguridad|respaldo|nube|contrasena segura|excel|word|powerpoint|'
                    r'administrador de tareas|pantalla azul|puertos?)\b'),
}
APRENDER = re.compile(r'\b(?:explica\w*|ensena\w*|por que|como funciona\w*|que es|que son|que significa|'
                      r'que quiere decir|no entiendo|no entendi|como se (?:dice|escribe|pronuncia|lee|usa|hace)|'
                      r'traduce\w*|traducir|corrige\w*|revisa\w*|ejercicios?|practica\w*|vocabulario|gramatica|'
                      r'diferencia entre|para que sirve|aprender|estudiar|clase|leccion|palabras? en|frases? en|'
                      r'esta bien (?:si|que|mi|esto|dicho|escrito))\b')


def puntajes_materia(n):
    n = ' '.join((n or '').split())
    out = {}
    for k, (fuerte, debil) in _CLAVES.items():
        p = 3 * len(re.findall(fuerte, n)) + len(re.findall(debil, n))
        if p:
            out[k] = p
    return out


def deducir_materia(n, actual='otros'):
    """Materia a la que conviene pasar por lo que pregunta (frase normalizada), o None (seguir igual / que decida
 Claude). Solo en frases de aprendizaje ("explícame", "¿cómo se dice...?", "¿qué es...?"). Nombrar la materia
 ("en inglés") manda; palabras del tema ("variable", "RAM") solo si la clase actual no tiene nada que ver."""
    n = ' '.join((n or '').split())
    if not n or not APRENDER.search(n):
        return None
    p = puntajes_materia(n)
    if not p:
        return None
    orden = sorted(p.items(), key=lambda x: -x[1])
    mejor, pts = orden[0]
    if len(orden) > 1 and orden[1][1] == pts:
        return None                               # empate: duda real (Claude pregunta o marca la materia)
    if mejor == actual:
        return None
    if pts >= 3:
        return mejor                              # la nombró ("¿cómo se dice gato en japonés?")
    if p.get(actual, 0) == 0 and (actual == 'otros' or pts >= 2):
        return mejor
    return None


# --------------------------------------------------------------------- documentos, repaso
_DOC_VERBO = (r'(?:hazme|haz|has|hasme|haceme|arma|armame|crea|creame|crear|escribe|escribeme|escribir|genera|generame|'
              r'prepara|preparame|redacta|redactame|dame|necesito|quiero|puedes hacer(?:me)?|podrias hacer(?:me)?|'
              r'me haces|me puedes hacer|me armas|me escribes|me preparas|me creas|puedes armar(?:me)?|'
              r'puedes escribir(?:me)?|podrias escribir(?:me)?|podrias armar(?:me)?)')
_DOC_COD = r'(?:codigo|script|programa|programita|ejemplo de codigo|funcion en \w+)'
_DOC_OBJ = (r'(?:documento|guia|tutorial|paso a paso|instructivo|instrucciones|manual|resumen de estudio|'
            r'resumen para estudiar|apuntes|ejercicios|plantilla|chuleta|machete|ficha|cheat sheet|hoja de estudio|'
            r'hoja de repaso|' + _DOC_COD + r')')
PEDIDO_DOC = re.compile(r'^(?:(?:oye|claude|claude|sensei|ya|bueno|ahora|a ver|porfa|por favor) )*' + _DOC_VERBO
                        + r' (?:(?:un|una|unos|unas|el|la|los|las|mi|otro|otra|algun|alguna|pequeno|pequena|corto|'
                        r'corta|breve|buen|buena)\s+)*' + _DOC_OBJ + r'\b')
_NO_DOC = re.compile(r'\b(?:whatsapp|wasap|mensaje|mail|mensaje|discord|chat|anota|apunta|recuerdame|nota de voz|'
                     r'en el escritorio|en la carpeta|en descargas|en documentos|en el disco|calendario|agenda)\b')


def es_pedido_documento(n):
    """'codigo' | 'documento' | None (frase normalizada). Solo pedidos de ARMAR algo para guardar."""
    n = ' '.join((n or '').split())
    if len(n.split()) < 3 or _NO_DOC.search(n):
        return None
    m = PEDIDO_DOC.search(n)
    if not m:
        return None
    return 'codigo' if re.search(r'\b' + _DOC_COD + r'\b', m.group(0)) else 'documento'


_REPASO = re.compile(
    r'\b(?:en que quedamos|donde quedamos|hasta donde (?:llegamos|vimos|quedamos)|repasemos|repasar|repaso|'
    r'lo de ayer|la clase de ayer|lo que vimos|que vimos|que hemos visto|que me falta|que (?:tengo|hay|me queda) '
    r'pendiente|mis pendientes|mis tareas|la tarea que|que aprendi|que aprendimos|sigamos con la clase|'
    r'continuemos (?:la clase|con lo de)|retomemos|retomar la clase)\b')
_NO_REPASO = re.compile(r'^(?:recuerdame|anota|apunta|avisame|pon|agenda|agendame|crea|programa)\b')


def pide_repaso(n):
    """True si pregunta por lo visto o lo pendiente ("¿en qué quedamos?", "repasemos lo de ayer", "¿qué me falta?")."""
    n = ' '.join((n or '').split())
    return bool(n) and len(n.split()) <= 12 and not _NO_REPASO.search(n) and bool(_REPASO.search(n))


# 'sensei_explicar' (claudia.elegir_modelo): explicar/enseñar usa Sonnet; órdenes simples siguen con Haiku
EXPLICA = re.compile(r'\b(?:explica\w*|ensena\w*|por que|porque|como funciona\w*|que es|que son|que significa|'
                     r'no entiendo|no entendi|ayudame a entender|corrige\w*|revisa(?:me)? (?:mi|esto|este|lo que)|'
                     r'esta bien (?:si|que|mi|esto)|en que me equivoque|diferencia entre|para que sirve|'
                     r'en que quedamos|repasemos|retomemos|clase)\b')

# --------------------------------------------------------------------- marcas [CLASE: ...]
MARCA = re.compile(r'\[\s*CLASE\s*:?([^\]\[]*)\]', re.I)
_CAMPOS = {'tema': 'tema', 'duda': 'duda', 'error': 'duda', 'dudas': 'duda', 'pendiente': 'pendiente',
           'tarea': 'pendiente', 'hecho': 'hecho', 'cumplio': 'hecho', 'hecha': 'hecho', 'materia': 'materia'}


def extraer_marcas(texto):
    """'Bien. [CLASE: tema=variables; pendiente=hacer el ejercicio 2]' -> ('Bien.', {'tema': 'variables', ...})."""
    datos = {}
    for m in MARCA.finditer(texto or ''):
        for trozo in re.split(r'[;|]', m.group(1) or ''):
            if '=' in trozo or ':' in trozo:
                k, v = re.split(r'[=:]', trozo, 1)
            else:
                k, v = 'tema', trozo
            k = _CAMPOS.get(_plano(k).strip())
            v = ' '.join(v.split()).strip(' ."\'')[:160]
            if k and v and v not in ('-', 'ninguno', 'ninguna', 'nada'):
                datos.setdefault(k, v)
    if 'materia' in datos:
        mat = normalizar_materia(datos['materia'])
        if mat:
            datos['materia'] = mat
        else:
            datos.pop('materia')
    limpio = MARCA.sub('', texto or '')
    return re.sub(r'[ \t]+\n|[ \t]{2,}', lambda x: '\n' if '\n' in x.group(0) else ' ', limpio).strip(), datos


def _plano(t):
    import unicodedata
    t = unicodedata.normalize('NFD', (t or '').lower())
    return ''.join(c for c in t if unicodedata.category(c) != 'Mn')


# --------------------------------------------------------------------- estado y migración
def _ruta_estado():
    return os.path.join(CARPETA_REG, 'estado.json')


_cache_estado = [None, None, {}]       # (ruta, mtime, datos): estado_vivo lo lee varias veces por segundo


def _leer_estado():
    ruta = _ruta_estado()
    try:
        st = os.stat(ruta)
        mt = (st.st_mtime_ns, st.st_size)   # 25-11 (revisión): + tamaño (dos escrituras seguidas pueden tener la
    except OSError:                         # misma hora del archivo y devolvía la materia anterior)
        return {}
    if _cache_estado[0] == ruta and _cache_estado[1] == mt:
        return dict(_cache_estado[2])
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        d = d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}
    _cache_estado[:] = [ruta, mt, d]
    return dict(d)


def _escribir_estado(d):
    os.makedirs(CARPETA_REG, exist_ok=True)
    tmp = _ruta_estado() + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    # 26-11 (_antes_suite): Windows a veces niega el reemplazo un instante (otro lector/antivirus con el archivo
    # abierto: "Acceso denegado" en la suite): reintenta unas veces antes de rendirse
    for intento in range(6):
        try:
            os.replace(tmp, _ruta_estado())
            break
        except PermissionError:
            if intento == 5:
                raise
            time.sleep(0.05 * (intento + 1))
    # 25-11 (revisión a fondo): el caché queda con lo recién escrito. Antes, con dos escrituras en el mismo instante
    # (misma hora del archivo) _leer_estado devolvía lo viejo: "pasamos a Python" y seguía en japonés (88 de 200).
    try:
        st = os.stat(_ruta_estado())
        _cache_estado[:] = [_ruta_estado(), (st.st_mtime_ns, st.st_size), dict(d)]
    except OSError:
        _cache_estado[:] = [None, None, {}]


def materia_actual():
    m = _leer_estado().get('materia')
    return m if m in MATERIAS else 'otros'


def poner_materia(m):
    """Guarda la materia actual. Devuelve la clave (o None si no es una materia)."""
    m = normalizar_materia(m)
    if not m:
        return None
    with _lock:
        d = _leer_estado()
        d['materia'] = m
        d['materia_desde'] = time.strftime('%Y-%m-%d %H:%M')
        _escribir_estado(d)
    return m


def migrar():
    """Una vez: lo de antes de las materias (memoria\\sensei\\clases, indice.json e INDICE.md sueltos) se copia entero
 a respaldos\\memoria_sensei_antes_sensei_materias_<fecha> y pasa a la materia que corresponda (por sus temas;
 si no se sabe, "otros"). Devuelve la materia a la que pasó, o None si no había nada."""
    global _migrado
    with _lock:
        if _migrado:
            return None
        _migrado = True
        viejo_idx = os.path.join(CARPETA_REG, 'indice.json')
        viejo_cls = os.path.join(CARPETA_REG, 'clases')
        if not (os.path.exists(viejo_idx) or os.path.isdir(viejo_cls)):
            return None
        try:
            with open(viejo_idx, encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            d = {}
        textos = ' '.join(str(t.get('tema', '')) for t in (d.get('temas') or []))
        p = puntajes_materia(_plano(textos))
        destino = max(p, key=p.get) if p and list(p.values()).count(max(p.values())) == 1 else 'otros'
        respaldo = os.path.join(CARPETA_RESPALDO, 'memoria_sensei_antes_sensei_materias_' + time.strftime('%Y%m%d'))
        if not os.path.exists(respaldo):
            os.makedirs(os.path.dirname(respaldo), exist_ok=True)
            shutil.copytree(CARPETA_REG, respaldo)
        carpeta = os.path.join(CARPETA_REG, destino)
        os.makedirs(os.path.join(carpeta, 'clases'), exist_ok=True)
        if os.path.isdir(viejo_cls):
            for f in os.listdir(viejo_cls):
                dst = os.path.join(carpeta, 'clases', f)
                if os.path.exists(dst):              # (no debería: se junta al final del día)
                    with open(os.path.join(viejo_cls, f), encoding='utf-8') as a, open(dst, 'a', encoding='utf-8') as b:
                        b.write('\n' + a.read())
                    os.remove(os.path.join(viejo_cls, f))
                else:
                    shutil.move(os.path.join(viejo_cls, f), dst)
            try:
                os.rmdir(viejo_cls)
            except OSError:
                pass
        if os.path.exists(viejo_idx):
            if isinstance(d, dict) and d.get('temas') is not None:
                d.setdefault('materia', destino)
                with open(os.path.join(carpeta, 'indice.json'), 'w', encoding='utf-8') as f:
                    json.dump(d, f, ensure_ascii=False, indent=1)
            os.remove(viejo_idx)
        viejo_md = os.path.join(CARPETA_REG, 'INDICE.md')
        if os.path.exists(viejo_md):
            os.remove(viejo_md)                      # (está en el respaldo; se rehace el general)
        e = _leer_estado()
        e['migrado'] = {'fecha': time.strftime('%Y-%m-%d %H:%M'), 'materia': destino, 'respaldo': respaldo}
        _escribir_estado(e)
        try:
            _escribir_indice_md(cargar_indice(destino), destino)
            _escribir_indice_general()
        except (OSError, ValueError):
            pass
        return destino


def _asegurar():
    if not _migrado:
        try:
            migrar()
        except Exception:
            pass


# --------------------------------------------------------------------- registros (nunca se borran)
def _mat(materia):
    return normalizar_materia(materia) or materia_actual()


def carpeta_materia(materia=None):
    return os.path.join(CARPETA_REG, _mat(materia))


def _ruta_indice(materia=None):
    return os.path.join(carpeta_materia(materia), 'indice.json')


def cargar_indice(materia=None):
    _asegurar()
    try:
        with open(_ruta_indice(materia), encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict):
            for k in ('temas', 'pendientes', 'dudas', 'documentos', 'dias'):
                d.setdefault(k, [])
            return d
    except (OSError, ValueError):
        pass
    return {'version': 2, 'materia': _mat(materia), 'temas': [], 'pendientes': [], 'dudas': [], 'documentos': [],
            'dias': []}


def _guardar_indice(d, materia=None):
    materia = _mat(materia)
    os.makedirs(carpeta_materia(materia), exist_ok=True)
    d['materia'] = materia
    tmp = _ruta_indice(materia) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, _ruta_indice(materia))
    try:
        _escribir_indice_md(d, materia)
        _escribir_indice_general()
    except OSError:
        pass


def _escribir_indice_md(d, materia):
    """INDICE.md de la materia para leerlo a mano (se rehace entero desde indice.json, que es el que manda)."""
    lineas = ['# Clases de %s (Claude y Claude sensei)' % NOMBRE_MATERIA[materia], '',
              'Registro de todo lo visto. No se borra nunca. Cada día tiene su archivo en la carpeta "clases".', '',
              '## Temas vistos']
    for t in d['temas']:
        lineas.append('- %s (primera vez %s, última %s, %d %s)' % (t['tema'], t['primera'], t['ultima'], t['veces'],
                                                                   'vez' if t['veces'] == 1 else 'veces'))
    lineas += ['', '## Pendientes']
    for p in d['pendientes']:
        lineas.append('- [%s] %s (%s)%s' % ('x' if p.get('hecho') else ' ', p['texto'], p['fecha'],
                                            ', hecho el %s' % p['hecho'] if p.get('hecho') else ''))
    lineas += ['', '## Dudas y errores']
    for x in d['dudas']:
        lineas.append('- %s: %s%s%s' % (x['fecha'], x['texto'], ' (tema: %s)' % x['tema'] if x.get('tema') else '',
                                        ' (%d veces, última %s)' % (x['veces'], x.get('ultima', ''))
                                        if int(x.get('veces', 1)) > 1 else ''))
    lineas += ['', '## Documentos creados']
    for x in d['documentos']:
        lineas.append('- %s: %s — %s' % (x['fecha'], x.get('resumen') or x.get('pedido', ''), x['archivo']))
    profes = d.get('profesoras') or {}
    if profes:
        lineas += ['', '## Quién dio las clases', ', '.join('%s: %d turnos' % kv for kv in sorted(profes.items()))]
    lineas += ['', '## Días de clase', ', '.join(d['dias'])]
    with open(os.path.join(carpeta_materia(materia), 'INDICE.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lineas) + '\n')


def resumen_materias():
    """[(materia, días, temas, pendientes abiertos, última fecha)] de las materias con algo registrado."""
    out = []
    for m in MATERIAS:
        try:
            with open(os.path.join(CARPETA_REG, m, 'indice.json'), encoding='utf-8') as f:
                d = json.load(f)
        except (OSError, ValueError):
            continue
        dias = d.get('dias') or []
        out.append((m, len(dias), len(d.get('temas') or []),
                    len([p for p in d.get('pendientes') or [] if not p.get('hecho')]), dias[-1] if dias else ''))
    return out


def _escribir_indice_general():
    lineas = ['# Clases con sensei (Claude y Claude)', '',
              'Una carpeta por materia, cada una con su INDICE.md y sus clases por día. No se borra nunca.',
              'Materia actual: %s.' % NOMBRE_MATERIA[materia_actual()], '', '## Materias']
    hay = {m[0]: m for m in resumen_materias()}
    for m in MATERIAS:
        if m in hay:
            _, dias, temas, pend, ult = hay[m]
            lineas.append('- %s: %d %s de clase, %d temas, %d pendientes abiertos, última %s (carpeta %s)'
                          % (NOMBRE_MATERIA[m], dias, 'día' if dias == 1 else 'días', temas, pend, ult, m))
        else:
            lineas.append('- %s: sin clases todavía' % NOMBRE_MATERIA[m])
    os.makedirs(CARPETA_REG, exist_ok=True)
    with open(os.path.join(CARPETA_REG, 'INDICE.md'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lineas) + '\n')


def _hoy():
    return time.strftime('%Y-%m-%d')


def _corta(fecha):
    """'2026-10-30' -> '30-10'."""
    p = (fecha or '').split('-')
    return '%s-%s' % (p[2], p[1]) if len(p) == 3 else fecha


def _anotar_dia(texto, materia):
    carpeta = os.path.join(carpeta_materia(materia), 'clases')
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, _hoy() + '.md')
    nuevo = not os.path.exists(ruta)
    with open(ruta, 'a', encoding='utf-8') as f:
        if nuevo:
            f.write('# Clase de %s · %s\n' % (NOMBRE_MATERIA[_mat(materia)], time.strftime('%d-%m-%Y')))
        f.write(texto)
    return ruta


def _parecido(a, b):
    try:
        from rapidfuzz import fuzz
        return fuzz.token_set_ratio(_plano(a), _plano(b))
    except Exception:
        return 100 if _plano(a) == _plano(b) else 0


_VACIAS = {'una', 'uno', 'unos', 'unas', 'con', 'los', 'las', 'del', 'que', 'por', 'para', 'como', 'entre', 'sus',
           'mas', 'muy', 'esta', 'este', 'eso', 'esa', 'pero', 'sin', 'sobre', 'cuando', 'donde', 'tuvo', 'tiene'}


def _clave_duda(texto):
    """Palabras con contenido, cortadas a 5 letras (confundió/confunde -> confu); los símbolos (=, ==) cuentan."""
    clave = set()
    for p in re.findall(r'\w+|[^\w\s]+', _plano(texto)):
        if not p.isalnum():
            p = p.strip('.,;:!¡?¿"\'()…-')         # la puntuación común no cuenta; =, ==, +, [] sí
            if p:
                clave.add(p)
        elif len(p) >= 3 and p not in _VACIAS:
            clave.add(p[:5])
    return clave


def _misma_duda(a, b):
    return bool(a and b) and len(a & b) / len(a | b) >= 0.75


def _actualizar_indice(datos, fecha, materia, profesora=None):
    d = cargar_indice(materia)
    if fecha not in d['dias']:
        d['dias'].append(fecha)
    if profesora:
        prof = d.setdefault('profesoras', {})
        prof[profesora] = int(prof.get(profesora, 0)) + 1
    tema = datos.get('tema')
    if tema:
        t = next((x for x in d['temas'] if _parecido(x['tema'], tema) >= 90), None)
        if t:
            t['ultima'], t['veces'] = fecha, int(t.get('veces', 1)) + 1
        else:
            d['temas'].append({'tema': tema, 'primera': fecha, 'ultima': fecha, 'veces': 1})
    if datos.get('duda'):
        # 30-10 (prueba real): al repasar, Claude vuelve a marcar la misma duda con otras palabras ("confundió una
        # variable con un archivo" / "confunde variable con archivo"): se junta con la que ya estaba (veces + 1 y
        # pasa al final: es la más reciente), en vez de repetirla
        clave = _clave_duda(datos['duda'])
        igual = next((x for x in d['dudas'] if _misma_duda(clave, _clave_duda(x['texto']))), None)
        if igual is not None:
            d['dudas'].remove(igual)
            igual['veces'] = int(igual.get('veces', 1)) + 1
            igual['ultima'] = fecha
            d['dudas'].append(igual)
        else:
            d['dudas'].append({'texto': datos['duda'], 'fecha': fecha, 'tema': tema or ''})
    if datos.get('hecho'):
        abiertos = [p for p in d['pendientes'] if not p.get('hecho')]
        mejor = max(abiertos, key=lambda p: _parecido(p['texto'], datos['hecho']), default=None)
        if mejor is not None and _parecido(mejor['texto'], datos['hecho']) >= 60:
            mejor['hecho'] = fecha
    if datos.get('pendiente') and not any(_parecido(p['texto'], datos['pendiente']) >= 90
                                          for p in d['pendientes'] if not p.get('hecho')):
        d['pendientes'].append({'texto': datos['pendiente'], 'fecha': fecha, 'hecho': None, 'tema': tema or ''})
    _guardar_indice(d, materia)


def registrar_turno(pedido, respuesta, datos=None, materia=None, profesora='Claude'):
    """Anota un turno de clase (lo que dijo el usuario, lo que respondió Claude o Claude y lo marcado con
 [CLASE: ...]) en la materia del turno: la que marcó Claude (materia=...; pasa a ser la actual), la dada, o la
 actual. Devuelve la materia usada (o None si no había nada que anotar)."""
    global ultimo_turno
    ultimo_turno = time.time()
    datos = dict(datos or {})
    pedido = ' '.join(str(pedido or '').split())
    respuesta = str(respuesta or '').strip()
    if not pedido and not respuesta:
        return None
    with _lock:
        _asegurar()
        marcada = normalizar_materia(datos.pop('materia', None))
        if marcada and marcada != materia_actual():
            poner_materia(marcada)                  # Claude vio que el tema es de otra materia
        materia = marcada or _mat(materia)
        quien = profesora or 'Claude'
        partes = ['\n## %s\n' % time.strftime('%H:%M'), '**Tú:** %s\n' % pedido[:2000]]
        if respuesta:
            partes.append('**%s:** %s\n' % (quien, respuesta[:4000].replace('\n', '\n  ')))
        for k, titulo in (('tema', 'Tema'), ('duda', 'Duda o error'), ('pendiente', 'Tarea pendiente'),
                          ('hecho', 'Tarea cumplida')):
            if datos.get(k):
                partes.append('- %s: %s\n' % (titulo, datos[k]))
        _anotar_dia(''.join(partes), materia)
        _actualizar_indice(datos, _hoy(), materia, quien)
    return materia


def registrar_documento(pedido, ruta, resumen='', materia=None, profesora='Claude'):
    with _lock:
        _asegurar()
        materia = _mat(materia)
        _anotar_dia('\n## %s · Documento creado (%s)\n- Pedido: %s\n- Archivo: %s\n%s'
                    % (time.strftime('%H:%M'), profesora or 'Claude', ' '.join(str(pedido).split())[:500], ruta,
                       '- Qué es: %s\n' % resumen if resumen else ''), materia)
        d = cargar_indice(materia)
        if _hoy() not in d['dias']:
            d['dias'].append(_hoy())
        d['documentos'].append({'archivo': ruta, 'resumen': resumen, 'pedido': str(pedido)[:200], 'fecha': _hoy(),
                                'profesora': profesora or 'Claude'})
        _guardar_indice(d, materia)


def segundos_desde_turno():
    return time.time() - ultimo_turno if ultimo_turno else 1e9


def resumen_prompt(max_car=600, materia=None):
    """Línea corta para el pedido (no el prompt de sistema: no rompe la caché) con lo que dicen los registros de la
 materia actual (o la dada), o ''."""
    materia = _mat(materia)
    d = cargar_indice(materia)
    if not (d['temas'] or d['pendientes'] or d['documentos']):
        return ''
    temas = sorted(d['temas'], key=lambda t: t.get('ultima', ''))[-6:]
    partes = []
    if temas:
        partes.append('temas recientes: ' + ', '.join('%s (%s)' % (t['tema'], _corta(t['ultima'])) for t in temas))
    pend = [p for p in d['pendientes'] if not p.get('hecho')][-4:]
    if pend:
        partes.append('pendientes: ' + '; '.join('%s (%s)' % (p['texto'], _corta(p['fecha'])) for p in pend))
    dudas = d['dudas'][-3:]
    if dudas:
        partes.append('dudas o errores que tuvo: ' + '; '.join(x['texto'] for x in dudas))
    if d['documentos']:
        x = d['documentos'][-1]
        partes.append('último documento: %s (%s)' % (x.get('resumen') or os.path.basename(x['archivo']),
                                                     os.path.basename(x['archivo'])))
    txt = '; '.join(partes)
    if len(txt) > max_car:
        txt = txt[:max_car].rsplit(' ', 1)[0] + '…'
    return ('[Registro de sus clases de %s (compartido entre Claude y Claude): %s. Continúa desde ahí si viene al '
            'caso.]\n' % (NOMBRE_MATERIA[materia], txt))


def ultima_clase(max_car=1200, materia=None):
    """(fecha, final del archivo de la última clase con turnos de la materia) o ('', '')."""
    _asegurar()
    carpeta = os.path.join(carpeta_materia(materia), 'clases')
    try:
        dias = sorted(f for f in os.listdir(carpeta) if re.match(r'\d{4}-\d{2}-\d{2}\.md$', f))
    except OSError:
        return '', ''
    for f in reversed(dias):
        try:
            with open(os.path.join(carpeta, f), encoding='utf-8') as a:
                texto = a.read()
        except OSError:
            continue
        if '**Tú:**' not in texto and 'Documento creado' not in texto:
            continue
        cola = texto[-max_car:]
        i = cola.find('\n## ')
        if 0 <= i < len(cola) - 40 and len(texto) > max_car:
            cola = cola[i + 1:]
        return f[:-3], cola.strip()
    return '', ''


def contexto_repaso(materia=None):
    """Para "¿en qué quedamos?" / "repasemos lo de ayer": resumen + el final de la última clase de la materia."""
    materia = _mat(materia)
    r = resumen_prompt(800, materia)
    fecha, cola = ultima_clase(materia=materia)
    if cola:
        r += '[Final de la última clase de %s (%s), del registro:\n%s]\n' % (NOMBRE_MATERIA[materia], _corta(fecha), cola)
    if not r:
        r = '[Registro: todavía no hay clases de %s anotadas.]\n' % NOMBRE_MATERIA[materia]
    return r


def ultimo_tema(materia=None):
    temas = sorted(cargar_indice(materia)['temas'], key=lambda t: t.get('ultima', ''))
    return temas[-1]['tema'] if temas else ''


# --------------------------------------------------------------------- documentos
EXTENSIONES = ('.md', '.txt', '.py', '.ps1', '.bat', '.cmd', '.js', '.ts', '.html', '.css', '.json', '.csv', '.sql',
               '.java', '.c', '.cpp', '.cs', '.go', '.rs', '.sh', '.xml', '.yaml', '.yml', '.ini')


def separar_documento(texto, tipo='documento'):
    """Salida de Claude -> (nombre de archivo seguro, resumen, contenido). contenido '' si no sirve."""
    t = (texto or '').strip().lstrip('﻿')
    nombre, resumen = '', ''
    for _ in range(3):
        m = re.match(r'^\s*\**\s*(ARCHIVO|RESUMEN)\s*\**\s*:\s*(.*?)\s*(?:\n|$)', t, re.I)
        if not m:
            break
        if m.group(1).upper() == 'ARCHIVO':
            nombre = m.group(2).strip(' `"\'*')
        else:
            resumen = m.group(2).strip(' `"\'*')
        t = t[m.end():]
    t = t.strip('\n')
    f = re.match(r'^```[\w+-]*\n(.*)\n```\s*$', t, re.S)        # todo envuelto en ``` (no debería)
    if f:
        t = f.group(1)
    base, ext = os.path.splitext(os.path.basename(nombre.replace('\\', '/')))
    ext = ext.lower()
    if ext not in EXTENSIONES:
        ext = '.py' if tipo == 'codigo' and re.search(r'^\s*(?:import|def|print)\b', t, re.M) else '.md'
    base = re.sub(r'[^a-z0-9_-]+', '-', _plano(base)).strip('-_')[:50] or ('codigo' if tipo == 'codigo' else 'guia')
    return base + ext, ' '.join(resumen.split())[:200], t.strip() + '\n' if t.strip() else ''


def guardar_documento(nombre, contenido, materia=None):
    """Guarda en notas\\sensei\\<materia>\\AAAA-MM-DD_nombre.ext. NUNCA sobrescribe: si existe, -2, -3...
 Devuelve la ruta."""
    carpeta = os.path.join(CARPETA_DOCS, _mat(materia))
    os.makedirs(carpeta, exist_ok=True)
    base, ext = os.path.splitext(nombre)
    base = '%s_%s' % (_hoy(), base)
    for i in range(1, 200):
        ruta = os.path.join(carpeta, base + ('' if i == 1 else '-%d' % i) + ext)
        try:
            fd = os.open(ruta, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        except FileExistsError:
            continue
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\r\n' if ext in ('.bat', '.cmd', '.ps1') else None) as f:
            f.write(contenido)
        return ruta
    raise OSError('demasiados archivos con ese nombre')


def pedido_documento(pedido, tipo, materia=None):
    """Texto del pedido para Claude (con el contexto de las clases de la materia, si hay)."""
    materia = _mat(materia)
    ctx = resumen_prompt(500, materia)
    fecha, cola = ultima_clase(1500, materia)
    if cola and fecha == _hoy():
        ctx += '[Lo último de la clase de hoy:\n%s]\n' % cola
    return '%s[Materia: %s]\nPedido del usuario (%s): %s' % (ctx, NOMBRE_MATERIA[materia],
                                                             'código' if tipo == 'codigo' else 'documento', pedido)


# --------------------------------------------------------------------- pronunciación (japonés dentro del español)
# La voz española (edge-tts Dalia + RVC) no lee kana/kanji, y VOICEVOX (Claude en español) con UNA letra japonesa
# lee la frase entera a la japonesa (el español sale deletreado). Para la VOZ (el globo no cambia) cada trozo
# japonés pasa a sílabas escritas a la española, que las dos voces dicen bien: «ねこ» (neko) -> "neko",
# はじめまして -> "jayimemashite" (h = j, j = y, ge = gue). Kanji sin lectura al lado: se usa el romaji entre
# paréntesis si viene; si no, se omite.
_HIRA = {
    'あ': 'a', 'い': 'i', 'う': 'u', 'え': 'e', 'お': 'o', 'か': 'ka', 'き': 'ki', 'く': 'ku', 'け': 'ke', 'こ': 'ko',
    'さ': 'sa', 'し': 'shi', 'す': 'su', 'せ': 'se', 'そ': 'so', 'た': 'ta', 'ち': 'chi', 'つ': 'tsu', 'て': 'te',
    'と': 'to', 'な': 'na', 'に': 'ni', 'ぬ': 'nu', 'ね': 'ne', 'の': 'no', 'は': 'ha', 'ひ': 'hi', 'ふ': 'fu',
    'へ': 'he', 'ほ': 'ho', 'ま': 'ma', 'み': 'mi', 'む': 'mu', 'め': 'me', 'も': 'mo', 'や': 'ya', 'ゆ': 'yu',
    'よ': 'yo', 'ら': 'ra', 'り': 'ri', 'る': 'ru', 'れ': 're', 'ろ': 'ro', 'わ': 'wa', 'を': 'o', 'ん': 'n',
    'が': 'ga', 'ぎ': 'gi', 'ぐ': 'gu', 'げ': 'ge', 'ご': 'go', 'ざ': 'za', 'じ': 'ji', 'ず': 'zu', 'ぜ': 'ze',
    'ぞ': 'zo', 'だ': 'da', 'ぢ': 'ji', 'づ': 'zu', 'で': 'de', 'ど': 'do', 'ば': 'ba', 'び': 'bi', 'ぶ': 'bu',
    'べ': 'be', 'ぼ': 'bo', 'ぱ': 'pa', 'ぴ': 'pi', 'ぷ': 'pu', 'ぺ': 'pe', 'ぽ': 'po', 'ゔ': 'vu',
    'ぁ': 'a', 'ぃ': 'i', 'ぅ': 'u', 'ぇ': 'e', 'ぉ': 'o', 'ゎ': 'wa'}
_YOON = {'ゃ': 'a', 'ゅ': 'u', 'ょ': 'o'}
_RE_JA_RUN = re.compile(r'[぀-ヿ㐀-鿿々〆ー]+')
_RE_KANJI = re.compile(r'[㐀-鿿々〆]')


def kana_a_romaji(kana):
    """'ねこ' -> 'neko', 'きゃく' -> 'kyaku', 'がっこう' -> 'gakkou', 'コーヒー' -> 'koohii' (kanji: se omite)."""
    s = ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in kana)
    out, doblar = [], False
    i = 0
    while i < len(s):
        c = s[i]
        if c == 'っ':
            doblar = True
            i += 1
            continue
        if c == 'ー':
            if out:
                v = re.search(r'[aeiou]$', out[-1])
                if v:
                    out.append(v.group(0))
            i += 1
            continue
        r = _HIRA.get(c)
        if r is None:
            i += 1
            continue
        if i + 1 < len(s) and s[i + 1] in _YOON and len(r) >= 2 and r.endswith('i'):
            v = _YOON[s[i + 1]]
            r = {'shi': 'sh', 'chi': 'ch', 'ji': 'j'}.get(r, r[:-1] + 'y') + v
            i += 1
        if doblar:
            r = ('t' if r.startswith('ch') else r[0]) + r
            doblar = False
        out.append(r)
        i += 1
    return ''.join(out)


def romaji_a_espanol(r):
    """Romaji (Hepburn) -> cómo escribirlo para que una voz española lo diga bien: h = j, j = y, ge/gi = gue/gui,
 vocales largas una sola vez ('hajimemashite' -> 'jayimemashite', 'gakkou' -> 'gakou')."""
    t = (r or '').lower().translate(str.maketrans('āēīōūâêîôû', 'aeiouaeiou')).replace("'", '')
    t = re.sub(r'([kgstnhbpmrzdcfjwy])\1', r'\1', t)          # consonantes dobles: la voz española no las alarga
    t = t.replace('ou', 'o').replace('oo', 'o').replace('uu', 'u').replace('ee', 'e').replace('aa', 'a').replace('ii', 'i')
    t = re.sub(r'(?<![sc])h', 'J', t)                         # h japonesa = jota (sh, ch siguen igual)
    t = t.replace('j', 'y').replace('J', 'j')                 # j japonesa = y
    t = re.sub(r'g(?=[ei])', 'gu', t)
    return t


def voz_mixta(texto):
    """Lo que se PRONUNCIA de una respuesta en español que trae japonés (el globo sigue igual). Si casi todo es
 japonés (una línea entera en japonés), no toca nada. Sin japonés: igual."""
    if not texto or not _RE_JA_RUN.search(texto):
        return texto
    n_ja = len(re.findall(r'[぀-ヿ㐀-鿿]', texto))
    n_es = len(re.findall(r'[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]', texto))
    if n_es < n_ja or '｜' in texto:
        return texto                              # línea en japonés (o "japonés｜español"): no es de aquí

    def cambiar(m):
        trozo = m.group(1)
        cola = texto[m.end():]
        rom = re.match(r'[»"”」』\'’]?\s*[\(（]\s*([A-Za-zāēīōūâêîôû\' -]{1,40})\s*[\)）]', cola)
        if rom:
            dicho = rom.group(1)       # la lectura que dio Claude manda (partículas: こんにちは = konnichiwa, no "ja")
        else:
            dicho = kana_a_romaji(trozo)
        return romaji_a_espanol(dicho)

    salida, pos = [], 0
    for m in re.finditer(r'[«「『"“]?\s*(' + _RE_JA_RUN.pattern + r')\s*[»」』"”]?', texto):
        salida.append(texto[pos:m.start()])
        dicho = cambiar(m)
        salida.append(' %s ' % dicho if dicho else ' ')
        pos = m.end()
        # la lectura en romaji entre paréntesis justo después se omite (ya se dijo una vez)
        rom = re.match(r'\s*[\(（]\s*[A-Za-zāēīōūâêîôû\' -]{1,40}\s*[\)）]', texto[pos:])
        if rom:
            pos += rom.end()
    salida.append(texto[pos:])
    t = ''.join(salida)
    t = re.sub(r'[ \t]{2,}', ' ', t)
    return re.sub(r'\s+([,.;:!?)])', r'\1', t).strip()
