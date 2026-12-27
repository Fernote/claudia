# -*- coding: utf-8 -*-
"""Tabla de traduccion CENTRAL de la interfaz de Claudia / Claudia.

El texto en ESPANOL es siempre la CLAVE de la tabla. Si una clave no esta en la
tabla se devuelve el texto original (nunca se rompe la interfaz).

Config: config.json -> "idioma_interfaz" = "en" (por defecto) | "es".
  - "en": todo lo que SE LEE se muestra en ingles.
  - "es": se muestra tal cual esta escrito en el codigo (espanol).

La VOZ y las ORDENES de voz NO pasan por aqui: siguen en espanol / japones.

Uso:
    import traduccion_interfaz as T
    T.t('Cerrar')                 # 'Close'  (idioma de la config)
    T.t('Cerrar', 'es')           # 'Cerrar' (forzado a espanol)
    T.t_grupos(grupos)            # traduce titulos/etiquetas de los menus de ajustes
"""
import json
import os
import re

BASE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(BASE, 'config.json')

IDIOMAS = ('en', 'es')
POR_DEFECTO = 'en'

# ---------------------------------------------------------------------------
# TABLA: {texto en espanol: texto en ingles}
# ---------------------------------------------------------------------------
TABLA = {
    # ---- ventana de configuracion (marco) ----
    'Configuración de Claude': 'Claude settings',
    'Configuración de Claudia': 'Claudia settings',
    'Los cambios se guardan y se aplican al tiro.': 'Changes are saved and applied right away.',
    'Cerrar': 'Close',
    'Abrir config.json': 'Open config.json',
    'Personaje y voz': 'Character & voice',
    'Acciones': 'Actions',

    # ---- carpetas / pestanas del menu ----
    'Claudia y avatar': 'Claudia & avatar',
    'Lo que hace sola': 'What she does on her own',
    'Japonés': 'Japanese',
    'Escucha y conversación': 'Listening & conversation',
    'Trabajo y reuniones': 'Work & meetings',
    'Música y juegos': 'Music & games',
    'Avisos y celular': 'Alerts & phone',
    'Cámara y privacidad': 'Camera & privacy',
    'Avanzado': 'Advanced',

    # ---- grupos de arriba ----
    'Personaje': 'Character',
    'Personalidad de': 'Personality of',
    'Voz': 'Voice',
    'Modo': 'Mode',
    'Muda': 'Muted',
    'Modo transmisión': 'Streaming mode',
    'Cerebro': 'Brain',
    'Micrófono': 'Microphone',
    'Parlantes / audífonos': 'Speakers / headphones',
    'Modo espera': 'Standby mode',
    'Memoria': 'Memory',
    'Avatar': 'Avatar',
    'Idioma al hablar': 'Speaking language',
    'Materia de la clase': 'Class subject',
    'Modo sensei': 'Sensei mode',
    'Disfraz de': 'Costume of',

    # ---- opciones de los grupos ----
    'Solo conversar': 'Just chat',
    'Consulta': 'Consult',
    'Control total': 'Full control',
    'Habla en voz alta': 'Speaks aloud',
    'Muda (responde solo en el globo)': 'Muted (replies only in the bubble)',
    'Sí': 'Yes',
    'No': 'No',
    'Sí (Draconia enseña)': 'Yes (Draconia teaches)',
    'Español': 'Spanish',
    'Japonés (globo con traducción)': 'Japanese (bubble shows translation)',
    'Modelo 3D': '3D model',
    'Chibi': 'Chibi',
    'Sin disfraz': 'No costume',
    'Sí (lluvia, calor o frío)': 'Yes (rain, heat or cold)',
    'Sí (según la hora y la estación)': 'Yes (by time and season)',
    'Sí (y se asoma si pasa cerca)': 'Yes (peeks if you pass by)',
    'Sí (a veces lee, dibuja o canta sola)': 'Yes (sometimes reads, draws or sings on her own)',
    'Sí: teclea cuando escribo (no guarda teclas)': 'Yes: types when I type (does not save keys)',
    'Sí (23:30 a 06:00)': 'Yes (23:30 to 06:00)',
    'Predeterminada de Windows': 'Windows default',
    'Solo cuando se lo pido': 'Only when I ask',
    'Solo cuando digo "conversemos"': 'Only when I say "let\'s chat"',
    'Encendida ahora (hasta "ya, gracias")': 'On now (until "ok, thanks")',
    'Sí (mientras hablas)': 'Yes (while you talk)',
    'Sí (habla por partes)': 'Yes (speaks in parts)',
    'Sí ("cuéntame un chiste")': 'Yes ("tell me a joke")',
    'Activados': 'On',
    'Pausar 1 hora': 'Pause for 1 hour',
    'Desactivados': 'Off',
    'Activado (frases cortas, 0 tokens)': 'On (short phrases, 0 tokens)',
    'Desactivado': 'Off',
    'Sí: máx. 2 al día en su tiempo libre': 'Yes: max 2 a day in her free time',
    'Sí (chica, arriba a la derecha)': 'Yes (small, top right)',
    'Sí (máx. 1 al día)': 'Yes (max 1 a day)',
    'Sí (al terminar la jornada)': 'Yes (at the end of the workday)',
    'Sí (días hábiles)': 'Yes (weekdays)',
    'Sí (cada mañana)': 'Yes (every morning)',
    'Sí (máx. 6 al día, solo lectura)': 'Yes (max 6 a day, read-only)',
    'Sí (1 aviso al día como máximo)': 'Yes (at most 1 alert a day)',
    'Sí, con romaji si es japonesa': 'Yes, with romaji if it is Japanese',
    'Sí (1 cada noche, con su voz japonesa)': 'Yes (1 each night, with her Japanese voice)',
    'Sí (siempre "¿Lo envío?")': 'Yes (always "Send it?")',
    'Sí, y también mensajes directos de Discord ("sí" + "confirmo")': 'Yes, and also Discord direct messages ("yes" + "confirm")',
    'Sí ("quiero comprar X": 1 búsqueda con Haiku)': 'Yes ("I want to buy X": 1 search with Haiku)',
    'Sí (página + "Agregar al carro"; el pago lo haces tú)': 'Yes (page + "Add to cart"; you do the payment)',
    'Sí (te respondo en el globo)': 'Yes (I reply in the bubble)',
    'No (hablo normal)': 'No (I speak normally)',
    'Sí (me callo en llamadas de Discord)': 'Yes (I stay quiet on Discord calls)',
    'Activada': 'On',
    'Desactivada': 'Off',
    'Abrir archivo': 'Open file',
    'No (la cámara no se usa)': 'No (camera is not used)',
    'Sí: aviso si llevo rato encorvado (local, sin guardar fotos)': 'Yes: alerts me if I stay hunched for a while (local, no photos)',
    'Sí: pulgar = sí, palma = detente, saludo = despertar, V = celebrar': 'Yes: thumb = yes, palm = stop, wave = wake, V = celebrate',
    'Sí: 1 foto cada 2,5 s, local, sin guardar fotos': 'Yes: 1 photo every 2.5 s, local, no photos saved',
    'No (la cámara no se usa).': 'No (camera is not used).',

    # ---- ordenes sueltas (Acciones y mantenimiento) ----
    'Configuración…': 'Settings…',
    'Mostrar a Claudia': 'Show Claudia',
    'Reiniciar Claudia': 'Restart Claudia',
    'Abrir el manual': 'Open the manual',
    'Abrir carpeta de Claudia': 'Open Claudia folder',
    'Conectar celular…': 'Connect phone…',
    'Abrir puerto del celular (pide permiso)…': 'Open phone port (asks permission)…',
    'Conectar Google Calendar…': 'Connect Google Calendar…',
    'Conectar calendario para agendar…': 'Connect calendar for scheduling…',
    'Conectar correo para los TDR…': 'Connect email for the TDRs…',
    'Conectar Slack para los TDR (token copiado)…': 'Connect Slack for the TDRs (pasted token)…',
    'Actualizar mis playlists': 'Update my playlists',
    'Recargar extensión de Brave': 'Reload Brave extension',
    'Ocultar Tailscale (pide permiso)…': 'Hide Tailscale (asks permission)…',
    'Mostrar Tailscale (pide permiso)…': 'Show Tailscale (asks permission)…',
    'Grabar mi voz (30 s)…': 'Record my voice (30 s)…',
    'Escuchar ahora': 'Listen now',
    'Escribirle a Claudia…  (Ctrl+Alt+K)': 'Write to Claudia…  (Ctrl+Alt+K)',
    'Ver historial de la conversación': 'View conversation history',
    'Ver mi calendario': 'View my calendar',
    'Modo espera ahora': 'Standby mode now',
    'Modo escritorio (2 pantallas + audífonos)': 'Desktop mode (2 screens + headphones)',
    'Modo acostado (pantalla 2 + tele)': 'Lying mode (screen 2 + TV)',
    'Mostrar burbuja': 'Show bubble',
    'Ocultar burbuja  (Ctrl+Alt+B la muestra)': 'Hide bubble  (Ctrl+Alt+B shows it)',
    'Apagar todo (Claudia y Claudia)': 'Shut everything down (Claudia and Claudia)',
    'Abrir menú de Claudia': 'Open Claudia menu',
    'Mostrar / ocultar burbuja': 'Show / hide bubble',
    'Cargando…': 'Loading…',

    # ---- titulos de casillas (grupos con Si/No) ----
    'Ropa según el clima': 'Clothes by weather',
    'Pijama de noche': 'Pajamas at night',
    'Fondo detrás de la chibi': 'Background behind the chibi',
    'Saludo al prender y despedida al apagar': 'Greeting on start and goodbye on shutdown',
    'Mirar el mouse y parpadear (chibi)': 'Watch the mouse and blink (chibi)',
    'Teclea conmigo (chibi)': 'Type with me (chibi)',
    'Vida propia (chibi)': 'Own life (chibi)',
    'Mascotas (gatito, murcielaguito...)': 'Pets (kitten, little bat...)',
    'Bostezos y siestas de noche': 'Yawns and naps at night',
    'Bailar al ritmo de la música': 'Dance to the music',
    'Pasear por las ventanas (pantalla 2)': 'Walk the windows (screen 2)',
    'Reaccionar cuando la toco': 'React when I touch her',
    'Pensamientos en el globo': 'Thoughts in the bubble',
    'Seguir escuchando un ratito tras charlar': 'Keep listening a bit after chatting',
    'Ver en el globo lo que entiende': 'Show in the bubble what she understands',
    'Empezar antes en respuestas largas': 'Start sooner on long answers',
    'Chistes': 'Jokes',
    '"¡Volviste!" al regresar al PC': '"You\'re back!" when returning to the PC',
    'Celebrar mis logros (confeti)': 'Celebrate my achievements (confetti)',
    'Avisar actualizaciones del PC': 'Notify PC updates',
    'Ofrecer mi resumen del mes (día 1)': 'Offer my monthly summary (day 1)',
    'Ofrecer el cierre del día': 'Offer the end-of-day wrap-up',
    '"¿Almorzaste?" a mediodía': '"Did you have lunch?" at noon',
    'Ordenar mis correos con etiquetas': 'Sort my emails with labels',
    'Consultor de proyectos ("¿qué puedo adelantar?")': 'Project advisor ("what can I get ahead on?")',
    'Avisar lanzamientos de mis artistas': 'Notify releases from my artists',
    'Comentar mis partidas de LoL': 'Comment on my LoL matches',
    'Comentarios de LoL también al celular': 'LoL comments also to the phone',
    'Claudia encima de la partida de LoL': 'Claudia over the LoL match',
    'Juegos con Claudia (cachipún, adivinar...)': 'Games with Claudia (rock-paper-scissors, guess...)',
    'Reaccionar a la música (rock, "¡esa es mía!")': 'React to music (rock, "that one\'s mine!")',
    'Marearse si agito el mouse encima': 'Get dizzy if I shake the mouse over her',
    'Hablar por su cuenta': 'Talk on her own',
    '"¡Claudia da yo~!" de vez en cuando': '"Claudia da yo~!" now and then',
    'Letra de lo que suena (globo)': 'Lyrics of what is playing (bubble)',
    'Palabra japonesa del día': 'Japanese word of the day',
    'Kanji del día (con trazos)': 'Kanji of the day (with strokes)',
    'Enseñanzas de japonés en el historial': 'Japanese lessons in the history',
    'Japonés que aprendo (palabra del día)': 'Japanese I learn (word of the day)',
    'Ayuda de lectura (japonés del globo)': 'Reading help (bubble Japanese)',
    'Ocultar el español un rato': 'Hide the Spanish for a while',
    'Hora de la palabra del día (noche)': 'Word of the day time (night)',
    'Avisos de descanso (pausas y agua)': 'Rest alerts (breaks and water)',
    'Callarme en las reuniones': 'Mute me in meetings',
    'Pasarme a la pantalla 2 en las reuniones': 'Move me to screen 2 in meetings',
    'Contar Discord como reunión': 'Count Discord as a meeting',
    'Postura con la cámara': 'Posture with the camera',
    'Gestos con la mano (cámara)': 'Hand gestures (camera)',
    'Cámara viva (cansancio, saludo, reacciones)': 'Live camera (tiredness, greeting, reactions)',
    'Buscar precios para comprar': 'Search prices to buy',
    'Comprar por voz ("cómprame X")': 'Buy by voice ("buy me X")',
    'Mensajes sin decir la app ("escríbele a X")': 'Messages without naming the app ("write to X")',
    'Tamaño de Claudia': 'Claudia size',
    'Charla seguida (sin repetir "Claudia")': 'Continuous chat (without repeating "Claudia")',

    # ---- avisos y globos principales ----
    'Aquí estoy, te escucho.': "I'm here, I'm listening.",
    'Listo, ahora hablo en japonés. El globo te muestra la traducción.':
        'Done, I now speak Japanese. The bubble shows you the translation.',

    # ---- primer arranque ----
    'Primer arranque de Claudia (Claudia). Enter = valor por defecto.':
        'First launch of Claudia (Claudia). Enter = default value.',
    'Que motor de IA vas a usar?': 'Which AI engine will you use?',
    'Claude Code (si ya lo tenes instalado y con sesion iniciada)':
        'Claude Code (if you already have it installed and signed in)',
    'Eleccion [1]: ': 'Choice [1]: ',
    'Modelo de OpenCode (Enter = el que tengas): ': 'OpenCode model (Enter = the one you have): ',
    'Modelo de Claude (haiku/sonnet/opus) [haiku]: ': 'Claude model (haiku/sonnet/opus) [haiku]: ',
    'Idioma de la VOZ:': 'VOICE language:',
    'Japones (ja)   2) Espanol (es)': 'Japanese (ja)   2) Spanish (es)',
    'Eleccion [1 = ja]: ': 'Choice [1 = ja]: ',
    'Idiomas del TEXTO en pantalla (se pueden combinar con +).':
        'TEXT languages on screen (you can combine them with +).',
    'Ejemplos: es+en  |  es  |  es+en+ja': 'Examples: es+en  |  es  |  es+en+ja',
    'Idiomas [es+en]: ': 'Languages [es+en]: ',
    'Pais para clima y feriados (codigo ISO, ej CL, AR, MX, ES) [CL]: ':
        'Country for weather and holidays (ISO code, e.g. CL, AR, MX, ES) [CL]: ',
    'Palabra para despertarlo por voz [claudia]: ': 'Word to wake it by voice [claudia]: ',
    'PIN/clave para el control remoto desde el celular (opcional).':
        'PIN/key for remote control from the phone (optional).',
    'Minimo 8 caracteres. Enter = no configurar ahora (podes hacerlo luego con':
        'At least 8 characters. Enter = do not set it now (you can do it later with',
    'herramientas\\fijar_clave_celular.py).': 'herramientas\\fijar_clave_celular.py).',
    'Con PIN, un celular sin huella registrada tiene que escribirlo (en Consolas) para usar mouse y teclado.':
        'With a PIN, a phone without a registered fingerprint has to type it (in Consoles) to use mouse and keyboard.',
    'PIN (no se muestra): ': 'PIN (not shown): ',
    'No se guardo: ': 'Not saved: ',
    'PIN guardado (cifrado).': 'PIN saved (encrypted).',
    'No pude guardar el PIN (%s). Lo podes crear luego.':
        "I couldn't save the PIN (%s). You can create it later.",
    'Listo: guarde la configuracion en config.json.':
        'Done: I saved the configuration in config.json.',
    'Podes cambiarla cuando quieras desde el menu de Claudia o editando config.json.':
        'You can change it anytime from the Claudia menu or by editing config.json.',
    'Configuracion actual:': 'Current configuration:',
    '  motor de IA        :': '  AI engine          :',
    '  idioma de la voz   :': '  voice language     :',
    '  idiomas del texto  :': '  text languages     :',
    '  pais               :': '  country            :',
    '  palabra activacion :': '  wake word          :',
    '  PIN control remoto :': '  remote PIN         :',
    '  primer arranque    :': '  first launch       :',
    'configurado': 'set',
    'no configurado': 'not set',
    '(no se pudo comprobar)': '(could not check)',
    'hecho': 'done',
    'PENDIENTE': 'PENDING',
    '(sin definir)': '(not set)',

    # ---- cerebros y opciones con valores fijos ----
    'Automático': 'Automatic',
    'Rápido (Haiku)': 'Fast (Haiku)',
    'Inteligente (Sonnet)': 'Smart (Sonnet)',
    'Claudia en pantalla': 'Claudia on screen',
    'Sin avatar': 'No avatar',
    'Sí: 5 s o clic': 'Yes: 5 s or click',
    'Sí: 10 s o clic': 'Yes: 10 s or click',
}

# Ayudas de la ventana de configuracion: la clave (en espanol) ya vive en
# ventana_config.AYUDA; aqui solo se guarda su version en ingles.
AYUDA_EN = {
    'Personaje': 'Who accompanies you. Each one has her own voice and way of speaking.',
    'Personalidad de': 'How she talks to you (tender, tsundere, sensei...).',
    'Voz': 'Which voice she uses to talk to you.',
    'Modo': 'Chat = just talk · Consult = she can look things up · Full control = she can use the PC.',
    'Muda': 'Muted: she does not speak aloud, only writes in the bubble.',
    'Modo transmisión': 'While streaming or sharing screen: nothing on the main screen.',
    'Modo sensei': 'Claudia gives you classes.',
    'Materia de la clase': 'What the sensei class is about.',
    'Idioma al hablar': 'In Japanese the bubble shows the Spanish translation.',
    'Japonés que aprendo (palabra del día)': 'What kind of words she teaches you each day.',
    'Ayuda de lectura (japonés del globo)': 'Romaji or kana under the bubble Japanese.',
    'Ocultar el español un rato': 'To practice: the Spanish appears later (or on click).',
    'Hora de la palabra del día (noche)': 'From what time at night she gives the word and kanji (until 01:30).',
    'Palabra japonesa del día': 'An intermediate or advanced word every night (asking for it works anytime).',
    'Kanji del día (con trazos)': 'Shows how a kanji is written, stroke by stroke.',
    'Enseñanzas de japonés en el historial': 'Kanji, words and Japanese phrases stay in the history, with romaji.',
    'Tamaño de Claudia': '3D model or the drawn Claudia chibi.',
    'Disfraz de': 'The chibi clothes.',
    'Ropa según el clima': 'She wears rain, beach or winter clothes according to the weather.',
    'Pijama de noche': 'At night she puts on pajamas.',
    'Fondo detrás de la chibi': 'A background piece behind her, by time and season.',
    'Avatar': 'Show or hide Claudia on screen 2.',
    'Hablar por su cuenta': 'Sometimes she says something on her own after a while of silence (no tokens).',
    '"¡Claudia da yo~!" de vez en cuando': 'Only with Claudia: max 2 times a day.',
    'Teclea conmigo (chibi)': 'The chibi types when you type (does not save what you type).',
    'Vida propia (chibi)': 'When you are not talking to her: she reads, draws, sings silently or stretches.',
    'Mascotas (gatito, murcielaguito...)': 'Her pet appears now and then.',
    'Bostezos y siestas de noche': 'At night she yawns and may fall asleep.',
    'Bailar al ritmo de la música': 'She dances to the beat of what is playing.',
    'Pasear por las ventanas (pantalla 2)': 'She climbs and sits on the windows of screen 2.',
    'Reaccionar cuando la toco': 'She makes faces and says something when you click her.',
    'Pensamientos en el globo': 'Sometimes she shows what she "thinks" in a cloud.',
    'Mirar el mouse y parpadear (chibi)': 'Still, looks toward the mouse and blinks; never while playing or streaming.',
    'Marearse si agito el mouse encima': 'If you move the mouse fast over her, she gets dizzy (with a cap).',
    'Saludo al prender y despedida al apagar': 'She greets you when you turn on the PC and waves goodbye when you turn it off.',
    'Reaccionar a la música (rock, "¡esa es mía!")': 'With rock she moves her head more; with one of her songs she says "that one\'s mine!".',
    'Micrófono': 'Which microphone listens to you.',
    'Parlantes / audífonos': 'Where her voice comes out.',
    'Modo espera': 'She falls asleep on her own after a while unused; you wake her saying "Claudia".',
    'Charla seguida (sin repetir "Claudia")': 'To chat for a long time without saying "Claudia" each time.',
    'Seguir escuchando un ratito tras charlar': 'After a chat she listens for a few seconds without the name.',
    'Ver en el globo lo que entiende': 'Shows in the bubble what she is understanding while you talk.',
    'Empezar antes en respuestas largas': 'She starts speaking with the first part, without waiting for everything.',
    'Chistes': 'Jokes by personality, without spending tokens.',
    'Callarme en las reuniones': 'In Teams/Zoom/Meet with a microphone: she replies only in the bubble.',
    'Pasarme a la pantalla 2 en las reuniones': 'When a meeting starts, Claudia goes to screen 2.',
    'Contar Discord como reunión': 'If you say yes, she also stays quiet on Discord calls.',
    'Ofrecer el cierre del día': 'At the end of the day she offers you a summary of the day.',
    '"¿Almorzaste?" a mediodía': 'She asks if you had lunch (weekdays).',
    'Ordenar mis mensajes con etiquetas': 'Each morning she labels new messages (never deletes or replies).',
    'Consultor de proyectos ("¿qué puedo adelantar?")': 'Answers "what can I get ahead on?" and "what do I ask X for?" '
                                                         'with TDR, Storage and dates (read-only; never sends).',
    'Letra de lo que suena (globo)': 'Shows the line that is playing from the song.',
    'Avisar lanzamientos de mis artistas': 'Tells you when your artists release something new.',
    'Comentar mis partidas de LoL': 'Short phrases during your matches (no tokens).',
    'Comentarios de LoL también al celular': 'If you say yes, those comments also reach the phone.',
    'Claudia encima de la partida de LoL': 'A small Claudia in the corner while you play LoL.',
    'Juegos con Claudia (cachipún, adivinar...)': '"Let\'s play rock-paper-scissors" or "guess the number".',
    'Avisos de descanso (pausas y agua)': 'She reminds you to take breaks and drink water.',
    '"¡Volviste!" al regresar al PC': 'She greets you when you come back after a while.',
    'Celebrar mis logros (confeti)': '"I finished the report" = confetti and a phrase.',
    'Avisar actualizaciones del PC': 'Tells you if there are Windows or NVIDIA updates (installs nothing).',
    'Ofrecer mi resumen del mes (día 1)': 'On day 1 she offers your monthly "Claudia Wrapped".',
    'Buscar precios para comprar': '"I want to buy X": searches prices (1 search with Haiku).',
    'Comprar por voz ("cómprame X")': '"Buy me X": opens the page and only clicks "Add to cart" (yes + confirm). '
                                      'You handle cancelling.',
    'Mensajes sin decir la app ("escríbele a X")': '"Write to X that...": picks WhatsApp, Discord, message or Chat and '
                                                   'always asks first. The text is not changed.',
    'Postura con la cámara': 'Uses the camera only if you say yes; never saves photos.',
    'Gestos con la mano (cámara)': 'Uses the camera only if you say yes; never saves photos.',
    'Cámara viva (cansancio, saludo, reacciones)': 'Tiredness, sitting long, greeting on return and reactions; local, '
                                                   'no photos saved. Covered it spends nothing.',
    'Memoria': 'What Claudia remembers about you between conversations.',
    'Cerebro': 'Which Claude model she uses (Haiku spends less).',
}

_CACHE = {'mtime': None, 'idioma': POR_DEFECTO}


def _cfg():
    try:
        with open(CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def idioma():
    """Idioma de la interfaz segun config.json ("idioma_interfaz"); 'en' por defecto."""
    try:
        mtime = os.path.getmtime(CONFIG)
    except Exception:
        mtime = None
    if mtime is not None and mtime == _CACHE.get('mtime'):
        return _CACHE['idioma']
    v = str(_cfg().get('idioma_interfaz') or POR_DEFECTO).strip().lower()
    if v not in IDIOMAS:
        v = POR_DEFECTO
    _CACHE['mtime'], _CACHE['idioma'] = mtime, v
    return v


def t(texto, idioma_destino=None):
    """Traduce `texto` (clave en espanol) al idioma pedido (o el de config). Si no esta, lo deja igual."""
    if not texto:
        return texto
    idi = idioma_destino or idioma()
    if str(idi).lower() != 'en':
        return texto
    return TABLA.get(texto, texto)


tr = t

# Etiquetas dinamicas que llevan un valor adentro (no sirven de clave fija):
# "Automático (tras 10 min sin uso)", "Siempre: 8 s tras cada respuesta", "Desde las 22:00"...
_PATRONES_EN = (
    (re.compile(r'^Automático \(tras (\d+) min sin uso\)$'),
     lambda m: 'Automatic (after %s min unused)' % m.group(1)),
    (re.compile(r'^Siempre: (\d+) s tras cada respuesta$'),
     lambda m: 'Always: %s s after each reply' % m.group(1)),
    (re.compile(r'^Sí \((\d+) s sin decir "Claudia"\)$'),
     lambda m: 'Yes (%s s without saying "Claudia")' % m.group(1)),
    (re.compile(r'^Desde las (\d{1,2}:\d{2})$'),
     lambda m: 'From %s' % m.group(1)),
)


def _dinamico(texto):
    """Traduce una etiqueta con valor adentro (numero, hora); None si ningun patron calza."""
    for rx, fn in _PATRONES_EN:
        m = rx.match(texto)
        if m:
            return fn(m)
    return None


def _tt(texto):
    """Como t() pero ademas traduce los prefijos dinamicos ("Personalidad de X", "Disfraz de X")
    y las etiquetas con valores ("Automático (tras N min sin uso)", "Siempre: N s...")."""
    if not texto:
        return texto
    if idioma() != 'en':
        return texto
    if texto in TABLA:
        return TABLA[texto]
    d = _dinamico(texto)
    if d is not None:
        return d
    for pref in ('Personalidad de ', 'Disfraz de '):
        if texto.startswith(pref) and TABLA.get(pref.strip(), pref.strip()) != pref.strip():
            return TABLA[pref.strip()] + ' ' + texto[len(pref):]
    return texto


def t_grupos(grupos):
    """Traduce (copia) los grupos de ajustes_menu/menu_icono sin tocar valores ni acciones.
    Acepta (titulo, [(valor, etiqueta)], actual, accion), (titulo, [elementos]) y ('orden', etiqueta, fn)."""
    out = []
    for g in grupos or []:
        if g is None:
            out.append(None)
            continue
        if len(g) == 2:
            out.append((_tt(g[0]), t_grupos(g[1])))
        elif len(g) == 3 and g[0] == 'orden':
            out.append(('orden', _tt(g[1]), g[2]))
        elif len(g) == 4:
            titulo, opciones, actual, accion = g
            out.append((_tt(titulo), [(v, _tt(e)) for v, e in opciones], actual, accion))
        else:
            out.append(g)
    return out


def t_ordenes(ordenes):
    """Traduce las etiquetas de una lista de ordenes ('orden', etiqueta, fn)."""
    out = []
    for o in ordenes or []:
        if o and len(o) == 3 and o[0] == 'orden':
            out.append(('orden', _tt(o[1]), o[2]))
        else:
            out.append(o)
    return out


def ayuda(texto):
    """Version en el idioma actual de una linea de ayuda (por su clave en espanol); '' si no hay."""
    if not texto:
        return ''
    if idioma() != 'en':
        return texto
    return AYUDA_EN.get(texto, texto)
