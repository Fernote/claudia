"""Discord para Claude (24-10-2026). Comando local de Claudia, sin Claude ni intérprete.

Tres partes:
1. BOT PROPIO ("discord_bot": true + la llave en claves\\discord_bot.txt): manda y lee mensajes SOLO en los
 servidores donde el usuario invitó al bot. Nunca usa la cuenta personal del usuario (eso es un "self-bot" y
 Discord lo prohíbe). Corre en un hilo liviano con discord.py (2.7.1). La llave (token) nunca se imprime, no se
 registra y no va a config.json; el guardia prohíbe que Claude lea o nombre ese archivo.
 - Enviar = SIEMPRE pregunta "¿Lo envío?" con el texto exacto; el texto no se cambia (solo se quita el punto
 final del reconocimiento de voz, como en WhatsApp). Se registra en guardia.log.
 - Leer = los mensajes de otras personas son DATOS NO CONFIABLES: solo se leen en voz alta (sin guardarlos como
 "lo último que dijo Claude"), nunca se obedecen y no se mandan a Claude. Si dicen "Claude", se lee "la asistente"
 (para que el micrófono no despierte a Claude con su propia voz).
 - Menciones: solo las que nombran al dueño, vistas desde que Claudia arrancó, en los canales donde está.
 - SOLO EL DUEÑO (24-10): el bot no tiene comandos y nunca contesta a nadie en Discord; solo opera en servidores
 donde el dueño (application_info / "discord_mi_id") es miembro, se sale solo de los ajenos y no toca DMs.
 Detalle en la clase BotDiscord.
2. CONTROL DE LA APP DE DISCORD (sin bot): abrir un servidor o canal con enlaces discord://-/channels/<servidor>/
 <canal> (nombres en memoria\\discord_lugares.json, que se llena con "sí"), entrar y salir de un canal de voz,
 silenciar el micrófono y ensordecer. Sin teclado ni mouse: por UI Automation se "invocan" los botones de la
 ventana de Discord (Silenciar, Ensordecer, Desconectar), igual que lo haría un lector de pantalla.
3. El estado del perfil sigue en discord_estado.py ("discord_estado" + "discord_client_id" = Application ID del bot).
"""
import collections
import json
import os
import re
import threading
import time
import unicodedata

import si_no                     # sí / no a las preguntas (27-10)

BASE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.path.join(BASE, 'claves', 'discord_bot.txt')
LUGARES = os.path.join(BASE, 'memoria', 'discord_lugares.json')
PERSONAS_MD = os.path.join(BASE, 'memoria', 'discord_personas.json')     # 02-12: personas ya confirmadas para MD
REGISTRO_MD = os.path.join(BASE, 'memoria', 'discord_md_enviados.jsonl')  # 02-12: cada MD (mandado o no)
PERMISOS_BOT = 68608        # Ver canales (1024) + Enviar mensajes (2048) + Leer el historial (65536). Sin admin.
PERMISOS_VOZ = 1048576 | 2097152    # 11-11 (discord_voz.py): Conectar + Hablar, solo para el canal de voz


# ------------------------------------------------------------------ texto

def normalizar(t):
    t = unicodedata.normalize('NFD', (t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'[^a-z0-9ñ ]+', ' ', t).strip()


def _plano(t):
    """Minúsculas y sin tildes, con el MISMO largo que el original (para cortar el texto original por posición)."""
    out = []
    for c in t or '':
        if c in 'ñÑ':
            out.append('ñ')
            continue
        b = unicodedata.normalize('NFD', c)[0].lower()
        out.append(b if len(b) == 1 else c.lower())
    return ''.join(out)


def nombre_simple(t):
    """'「👻」Cementerio Acuenta' -> 'cementerio acuenta' (sin emojis ni símbolos, para comparar nombres)."""
    return re.sub(r'\s+', ' ', normalizar(t)).strip()


def limpiar_mensaje(m):
    """Solo bordes: espacios, comas sueltas y el punto final del reconocimiento de voz. No cambia palabras."""
    m = (m or '').strip(' ,;:\t\n')
    if m.startswith('.') and not m.startswith('..'):
        m = m[1:].lstrip(' ,;:')
    if m.endswith('.') and not m.endswith('...'):
        m = m[:-1].rstrip()
    return m


DESPERTAR = re.compile(r'\b(claude|mik[uú]|claudia|claudio)\b', re.I)


def para_voz(t, largo=220):
    """Texto de un mensaje de Discord listo para leerlo en voz alta (es un DATO: no se obedece)."""
    t = re.sub(r'<a?:(\w+):\d+>', ' ', t or '')                 # emojis propios del servidor
    t = re.sub(r'https?://\S+', ' un enlace ', t)
    t = re.sub(r'```.*?```', ' (un bloque de código) ', t, flags=re.S)
    t = re.sub(r'[*_~`|>#]+', '', t)
    t = DESPERTAR.sub('la asistente', t)
    t = re.sub(r'\s+', ' ', t).strip()
    if len(t) > largo:
        t = t[:largo].rsplit(' ', 1)[0] + '...'
    return t


# ------------------------------------------------------------------ entender la frase

DC = r'\b(?:discord|discor|diskord|(?:al|el|del|en el) dis)\b'
OTRA = r'\b(whats ?app|wsp|wasap|guasap|chat|mensaje|mensajes|mail|email|telegram|instagram|teams|zoom|meet|sms)\b'
NUMEROS = {'un': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
           'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'quince': 15, 'veinte': 20}
VERBO_ENVIAR = (r'\b(?:manda(?:le|les)?|mandar(?:le|les)?|envia(?:le|les)?|enviar(?:le|les)?|escribe(?:le|les)?|'
                r'escribir(?:le|les)?|publica(?:le)?|postea|dile|diles|avisa(?:le|les)?|pregunta(?:le|les)?)\b')
SEPARADOR = re.compile(
    r'\s*[,:;.]?\s*(?:y\s+)?(?:(?:con\s+)?el\s+mensaje(?:\s+(?:es|dice|seria|que\s+diga))?|(?:con\s+)?el\s+texto(?:\s+es)?|'
    r'diciendo(?:les?)?(?:\s+que)?|que\s+diga|que\s+dice|dile\s+que|diles\s+que|que\s+(?=\S))\s*[,:.;]?\s*')
QUITAR_DC = r'\s*\b(?:por|en|al|del|de|con|via|a)\s+(?:el\s+|mi\s+)?(?:discord|discor|diskord|dis)\b|\b(?:discord|discor|diskord)\b'


def _tapar(rx, t, p):
    """Cambia por espacios (mismo largo) lo que calza en p, en p y en t."""
    for m in list(re.finditer(rx, p)):
        a, b = m.span()
        p = p[:a] + ' ' * (b - a) + p[b:]
        t = t[:a] + ' ' * (b - a) + t[b:]
    return t, p


def limpiar_lugar(l):
    """'el canal general de discord' -> 'general'; 'el servidor de los cabros' -> 'los cabros'."""
    l = normalizar(l)
    l = re.sub(QUITAR_DC, ' ', l)
    l = re.sub(r'\s+', ' ', l).strip()
    l = re.sub(r'^(?:a |al |en |para |de |del )?(?:el |la |mi |nuestro )?'
               r'(?:canal de (?:texto|voz) |canal |servidor |server |chat |grupo )?(?:de |del )?', '', l)
    l = re.sub(r'\s+(?:por favor|porfa|porfis|ahora|ya)$', '', l)
    return l.strip()


def _num(n):
    m = re.search(r'\b(\d{1,2})\b', n)
    if m:
        return max(1, min(15, int(m.group(1))))
    for w in n.split():
        if w in NUMEROS:
            return min(15, NUMEROS[w])
    return 5


def entender(texto, lugares=None):
    """(accion, datos) o None. Acciones: enviar, leer, menciones, abrir, voz_entrar, voz_salir, silenciar,
 activar_microfono, ensordecer, desensordecer, guardar_lugar, lugares, contestar, llamar (28-10). El mensaje sale
 del texto ORIGINAL."""
    t = texto or ''
    n = normalizar(t)
    if not n or re.search(OTRA, n):
        return None
    n = re.sub(r'^(?:(?:oye|claude|claudio|claudia|ya|ahora|porfa|por favor)\s+)+', '', n)
    dc = bool(re.search(DC, n))
    if lugares is None:
        lugares = cargar_lugares()
    conocidos = [nombre_simple(k) for k in lugares]

    def conocido(l):
        l = limpiar_lugar(l)
        return bool(l) and any(l == k or l.startswith(k + ' ') for k in conocidos if k)

    # --- mensajes directos (DM): el bot no los lee nunca. 02-12: "mándale un mensaje directo a X por Discord que..."
    # (con verbo de enviar) = MANDAR un MD a una persona (AsistenteDiscord lo permite solo con `mensaje_discord_md`)
    md_pedido = False
    if re.search(r'\b(?:dm|dms|md|mds|mensajes? (?:directos?|privados?)|(?:por|al|en el|del) (?:privado|directo|dm|md))\b', n) \
            and (dc or re.search(r'\b(?:dm|dms)\b', n)) \
            and not re.search(r'\b(?:guarda\w*|anota|graba|llam\w*|abre|abreme)\b', n):
        if not re.search(VERBO_ENVIAR, n):
            return 'directos', {}
        md_pedido = True
    # --- menciones
    if re.search(r'\bmenciones\b|\bme (?:han )?(?:mencionado|mencionaron|etiquetaron|arrobaron|pinguearon|pinearon)\b', n) \
            and not re.search(r'\b(?:canal|lee|leeme)\b.*\bmensajes\b', n):
        return 'menciones', {}
    # --- voz: ensordecer
    if re.search(r'\b(?:desensordec\w*|deja(?:me)? de ensordec\w*|quita(?:r|me)? (?:el |lo )?ensordec\w*|'
                 r'ya no (?:me )?ensordezcas|no me ensordezcas)\b', n):
        return 'desensordecer', {}
    if re.search(r'\bensordec\w*|\bensordezc\w*', n):
        return 'ensordecer', {}
    if dc and re.search(r'\b(?:vuelve a (?:oir|escuchar)|activa (?:el )?(?:sonido|audio))\b', n):
        return 'desensordecer', {}
    # --- voz: micrófono
    micro = r'\b(?:micro|microfono|mic)\b'
    # 17-11 (_antes_discord_mute): "mutea el Discord", "quítame el mute en Discord", "ponme mute en Discord",
    # "desmute en Discord" = TU micrófono (botón Silenciar de la app). Sin "Discord" no calza ("mute"/"desmutéate"
    # a secas son para Claude). Lo de sonido/volumen/notificaciones/canales/otra persona no es esto.
    no_es_mic = (re.search(r'\b(?:sonido|audio|volumen|notificacion\w*|canal|servidor|server|grupo)\b', n) or
                 re.search(r'\b(?:mutea|silencia|desmutea|desilencia)(?:lo|la|los|las|le|les)?\s+a\s+(?!mi\b)\w', n))
    if dc and not no_es_mic and re.search(
            r'\b(?:desmute\w*|des mute\w*|unmute|un mute|desilencia\w*|dessilencia\w*|'
            r'(?:quitame|sacame|sacate|quitate) (?:el |mi )?(?:mute|silencio)|'
            # 26-11 (_antes_frases_20261126): "quítale el muteo al Discord" (claudia.log) SILENCIABA en vez de activar
            # ("quita el silencio A Discord" sigue siendo el sonido de la app: volumen por programa)
            r'(?:quita|saca) (?:el |mi )?(?:mute|silencio) (?:en|de|del) (?:el )?(?:discord|discor|diskord)|'
            r'(?:quita|saca|quitale|sacale) (?:el |mi )?mute (?:al|a) (?:el )?(?:discord|discor|diskord)|'
            r'(?:ya )?no me (?:mutees|silencies)|deja(?:me)? de (?:mutearme|silenciarme))\b', n):
        return 'activar_microfono', {}
    if dc and not no_es_mic and re.search(
            r'\b(?:mutea\w*|mute|mutear\w*|silencia|silenciame|silenciar(?:me)?|'
            r'pon(?:me|e)? (?:en )?(?:mute|silencio))\b', n):
        return 'silenciar', {}
    if re.search(r'\b(?:desmutea(?:me)?|desmutear(?:me)?)\b', n) or (
            re.search(micro, n) and (dc or re.search(r'\bllamada\b', n)) and
            re.search(r'\b(?:activa(?:me)?|prende(?:me)?|enciende(?:me)?|abre(?:me)?|reactiva|quita(?:le)? el silencio|'
                      r'desilencia|desmutea)\b', n)):
        return 'activar_microfono', {}
    if re.search(r'\b(?:muteame|mutearme|silenciame en (?:discord|la llamada))\b', n) or (
            re.search(micro, n) and (dc or re.search(r'\bllamada\b', n)) and
            re.search(r'\b(?:silencia(?:me)?|mutea(?:me)?|apaga(?:me)?|desactiva(?:me)?|corta(?:me)?|cierra(?:me)?|'
                      r'calla)\b', n)):
        return 'silenciar', {}
    # --- llamada entrante (28-10): contestar / rechazar. "corta/cuelga la llamada" sigue siendo salir
    sola = re.match(r'^(?:rechazala|ignorala|contestala|aceptala)(?: (?:en|de|del) (?:el )?discord)?$', n)
    if (re.search(r'\bllamada\b', n) or sola) and not re.search(r'\bvideo\w*\b', n):
        if re.search(r'\b(?:rechaza(?:la|r|rla)?|ignora(?:la|r|rla)?|no (?:la )?contestes|no (?:la )?atiendas|'
                     r'no (?:la )?aceptes)\b', n):
            return 'contestar', {'aceptar': False}
        if re.search(r'\b(?:contesta(?:la|r|rla|me)?|acepta(?:la|r|rla)?|atiende(?:la)?|atender(?:la)?|'
                     r'responde(?:la)?|toma(?:la)?)\b', n):
            return 'contestar', {'aceptar': True}
    # --- voz: salir
    if re.search(r'^(?:cuelga|corta la llamada|cuelga la llamada)$', n) or (
            re.search(r'\b(?:sal|salte|salir|salgamos|sacame|desconecta(?:te|me)?|desconectar(?:me|te)?|cuelga|corta|'
                      r'deja)\b', n) and re.search(r'\b(?:llamada|canal de voz|chat de voz|la voz)\b', n)) or (
            dc and re.search(r'\b(?:desconecta(?:te|me)|sal de la voz|salte de la voz|sacame de la voz)\b', n)):
        return 'voz_salir', {}
    # --- voz: entrar
    m = re.search(r'\b(?:entra|entrar|entremos|unete|unirte|unirme|uneme|metete|meteme|conectate|conectame|'
                  r'llevame|ponme)\b\s+(?:a|al|en|en el|a la)\s+(?P<resto>.*)$', n)
    if m and (re.search(r'\b(?:canal de voz|llamada|chat de voz|voz)\b', m.group('resto')) or
              (dc and re.search(r'\b(?:unete|uneme|conectate|conectame)\b', n))):
        resto = m.group('resto')
        resto = re.sub(r'^(?:el |la )?(?:canal de voz|chat de voz|llamada|voz)\b\s*(?:de |del |en |llamado )?', '', resto)
        return 'voz_entrar', {'lugar': limpiar_lugar(resto)}
    # --- llamar a un grupo o MD (28-10): "llama al grupo A", "en Discord haz una llamada a Fernote". Pregunta antes
    m = re.search(r'\b(?:(?:haz|has|hace|hazme|inicia|iniciar|empieza|comienza|arma)\s+(?:una\s+)?llamada|'
                  r'llama(?:le|les)?|llamar(?:le|les)?|llamemos)\s+(?:(?:a|al|a la|con|con el|con la|en|en el)\s+)?'
                  r'(?P<l>.+)$', n)
    if m and not re.search(r'\b(?:celular|celu|cel|telefono|movil|video\w*|se llama\w*)\b', n):
        l = limpiar_lugar(m.group('l'))
        l = re.sub(r'^(?:(?:mi |el |la )?(?:md|dm|privado|mensaje directo) (?:de |con )?)', '', l).strip()
        crudo = nombre_simple(re.sub(QUITAR_DC, ' ', normalizar(m.group('l'))))
        crudo = re.sub(r'^(?:el |la |mi )', '', crudo)
        if l and (dc or conocido(l) or crudo in conocidos):
            return 'llamar', {'lugar': l}
    # --- guardar un lugar desde el enlace o el ID copiado (modo desarrollador, 28-10: también grupos y MDs)
    m = re.search(r'\b(?:guarda|guardame|anota|recuerda|agrega|graba)\b\s+(?:este|ese|el|la|esta|esa)?\s*(?:canal|servidor|'
                  r'server|enlace|link|grupo|chat|md|dm|privado|mensaje directo|conversacion|id)\b.*?\b(?:como|con el '
                  r'nombre(?: de)?)\s+(?P<nombre>.+)$', n)
    if m and (dc or re.search(r'\b(?:canal|servidor|server|grupo)\b', n)):
        # el nombre se toma del texto original (respeta mayúsculas y tildes)
        p = _plano(t)
        mo = list(re.finditer(r'\b(?:como|con el nombre(?: de)?)\s+', p))
        nombre = t[mo[-1].end():] if mo else m.group('nombre')
        nombre = re.sub(r'\s+(?:en|de|del)\s+discord\b.*$', '', nombre, flags=re.I).strip(' .,!¡¿?"\'')
        antes = n[:m.start('nombre')]
        que = ('md' if re.search(r'\b(?:grupo|chat|md|dm|privado|mensaje directo|conversacion)\b', antes) else
               'servidor' if re.search(r'\b(?:servidor|server)\b', antes) else
               'canal' if re.search(r'\bcanal\b', antes) else '')
        return 'guardar_lugar', {'nombre': nombre, 'que': que}
    # --- qué lugares conoces
    if re.search(r'\b(?:que|cuales)\s+(?:canales|servidores|lugares)\b', n) and (
            dc or re.search(r'\b(?:conoces|tienes guardad|sabes|guardaste)', n)):
        return 'lugares', {}
    # --- leer
    m = (re.search(r'\bque\s+(?:dicen|estan diciendo|escribieron|han escrito|hablan|estan hablando|hay de nuevo|'
                   r'hay|paso|ha pasado|cuentan|me dicen|me escribieron)\s+(?:en|por)\s+(?P<l>.+)$', n) or
         re.search(r'\b(?:leeme|lee|leer|leerme|dime|muestrame|revisa|revisame)\s+(?:los\s+|las\s+)?(?:ultimos?\s+|'
                   r'ultimas?\s+)?(?:\w+\s+)?(?:mensajes|msj|msjs|mensajitos|chats?)\s+(?:nuevos\s+)?'
                   r'(?:de|del|en|en el|que hay en)\s+(?P<l>.+)$', n) or
         re.search(r'\b(?:lee|leeme|revisa)\s+(?:el\s+)?canal\s+(?P<l>.+)$', n) or
         re.search(r'\bhay\s+(?:mensajes|algo)\s+(?:nuevos?\s+)?en\s+(?P<l>.+)$', n))
    if m:
        l = m.group('l')
        if dc or re.search(r'\bcanal\b', n) or conocido(l):
            lugar = limpiar_lugar(l)
            return 'leer', {'lugar': lugar, 'n': _num(n)}
    # --- enviar
    p = _plano(t)
    mv = re.search(VERBO_ENVIAR, p)
    if mv:
        resto_t, resto_p = t[mv.end():], p[mv.end():]
        resto_t, resto_p = _tapar(r'\b(?:por|via|mediante|con)\s+(?:el\s+)?(?:discord|discor|diskord)\b', resto_t, resto_p)
        if md_pedido:                                   # 02-12: "un mensaje directo", "un MD", "por privado"
            resto_t, resto_p = _tapar(r'^\s*(?:un\s+|una\s+)?(?:mensaje\s+(?:directo|privado)|md|dm)\b', resto_t, resto_p)
            resto_t, resto_p = _tapar(r'\b(?:por|al|en el|del|en)\s+(?:privado|directo|dm|md)\b', resto_t, resto_p)
        resto_t, resto_p = _tapar(r'^\s*(?:un\s+|una\s+)?(?:mensaje|mensajito|texto)\b(?!\s+(?:es|dice)\b)', resto_t, resto_p)
        md = re.match(r'^\s*[,:.;]?\s*(?:a|al|en|para|pal)\s+', resto_p)
        if md:
            rp, rt = resto_p[md.end():], resto_t[md.end():]
            # lugar conocido al comienzo (el más largo que calce)
            fin = None
            rp_simple = rp
            for nombre in sorted(lugares, key=lambda k: -len(k)):
                k = _plano(nombre).strip()
                mk = re.match(r'^\s*(?:el\s+|la\s+)?(?:canal\s+|servidor\s+)?(?:de\s+)?' + re.escape(k) + r'\b', rp_simple)
                if k and mk:
                    fin = mk.end()
                    mdc = re.match(r'\s*(?:de|en|del|por)\s+(?:el\s+)?(?:discord|discor|diskord)\b', rp[fin:])
                    if mdc:
                        fin += mdc.end()          # "al canal general de Discord": eso no es el mensaje
                    break
            ms = None
            for s in SEPARADOR.finditer(rp):
                if s.start() == 0:
                    continue
                if fin and s.start() < fin - 1:
                    continue
                if s.group(0).strip(' ,:;.') or re.search(r'[,:;]', s.group(0)):
                    ms = s
                    break
            if ms is not None:
                lugar, mensaje = rt[:ms.start()], rt[ms.end():]
            elif fin:
                lugar, mensaje = rt[:fin], rt[fin:]
            else:
                lugar, mensaje = rt, ''
            lugar_l = limpiar_lugar(lugar)
            hay_canal = bool(re.search(r'\b(?:canal|servidor|server)\b', normalizar(lugar)))
            if lugar_l and (dc or hay_canal or conocido(lugar) or md_pedido):
                # "en discord" al final del mensaje no es parte del mensaje solo si va pegado al lugar: se deja igual
                if md_pedido:
                    return 'enviar', {'lugar': lugar_l, 'mensaje': limpiar_mensaje(mensaje), 'md': True}
                return 'enviar', {'lugar': lugar_l, 'mensaje': limpiar_mensaje(mensaje)}
        if md_pedido:
            return 'directos', {}
    # --- abrir (la app, sin bot): "abre el canal general en Discord", "llévame al servidor de los cabros"
    m = re.search(r'\b(?:abre|abreme|muestrame|ve a|ve al|anda a|anda al|llevame a|llevame al|vamos a|vamos al|'
                  r'entra a|entra al|ir a|ir al|pasate a|pasate al|cambia a|cambiate a|cambiate al)\s+(?P<l>.+)$', n)
    if m:
        l = m.group('l')
        if re.search(r'\b(?:pantalla|monitor)\b', l):
            return None
        tiene_tipo = re.search(r'\b(?:canal|servidor|server)\b', l)
        sin_dc = limpiar_lugar(l)
        if re.match(r'^(?:discord|discor|diskord)\s+(?:en|y ve a|y anda a|y abre)\s+', l):
            sin_dc = limpiar_lugar(re.sub(r'^\S+\s+(?:en|y ve a|y anda a|y abre)\s+', '', l))
        if sin_dc and ((dc and (tiene_tipo or re.search(r'\b(?:en|de|del)\s+(?:discord|discor|diskord)\b', l)
                                or re.match(r'^(?:discord|discor|diskord)\s', l)))
                       or (tiene_tipo and conocido(l))):
            return 'abrir', {'lugar': sin_dc}
    return None


# ------------------------------------------------------------------ lugares guardados (memoria\discord_lugares.json)

NOTA_LUGARES = ('Lugares de Discord que Claude conoce. Formato: "nombre que dices": {"servidor": "ID", "canal": "ID", '
                '"tipo": "texto|voz|servidor|md", "nombre_en_discord": "..."}. Grupos y mensajes directos (MD): '
                '"servidor": "@me", "canal": "<ID del canal del grupo o MD>", "tipo": "md". Se llena con "sí" o a mano '
                '(IDs con el modo desarrollador: clic derecho > Copiar ID). Las claves que empiezan con "_" son notas.')


def cargar_lugares(ruta=None):
    try:
        with open(ruta or LUGARES, encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            return {}
        return {k: v for k, v in d.items() if not str(k).startswith('_') and isinstance(v, dict)
                and (re.fullmatch(r'\d{5,25}', str(v.get('servidor', '')))
                     or (str(v.get('servidor', '')) == '@me' and re.fullmatch(r'\d{5,25}', str(v.get('canal', '')))))}
    except Exception:
        return {}


def guardar_lugar(nombre, datos, ruta=None):
    ruta = ruta or LUGARES
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    d.setdefault('_nota', NOTA_LUGARES)
    limpio = {k: str(v) for k, v in datos.items() if k in ('servidor', 'canal', 'tipo', 'nombre_en_discord',
                                                              'servidor_nombre') and v}
    d[nombre.strip()] = limpio
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ruta)


# ------------------------------------------------------------------ 02-12: personas para mensajes directos
def cargar_personas(ruta=None):
    """{nombre que dices: {id, usuario, global, apodos, servidores}} de las personas ya confirmadas (solo con ID)."""
    try:
        with open(ruta or PERSONAS_MD, encoding='utf-8') as f:
            d = json.load(f)
    except Exception:
        return {}
    return {k: v for k, v in (d.items() if isinstance(d, dict) else [])
            if not str(k).startswith('_') and isinstance(v, dict) and re.fullmatch(r'\d{15,22}', str(v.get('id', '')))}


def guardar_persona(nombre, p, ruta=None):
    ruta = ruta or PERSONAS_MD
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        if not isinstance(d, dict):
            d = {}
    except Exception:
        d = {}
    d.setdefault('_nota', 'Personas de Discord a las que Claude ya mandó un mensaje directo confirmado por voz (sí + '
                          'confirmo). Se usan sin volver a buscarlas. Borrar una = que Claude la vuelva a buscar.')
    d[str(nombre).strip()] = {'id': str(p.get('id', '')), 'usuario': p.get('usuario', ''), 'global': p.get('global', ''),
                              'nombre_en_discord': (p.get('apodos') or [p.get('global') or p.get('usuario', '')])[0],
                              'servidores': list(p.get('servidores') or [])[:5]}
    try:
        import archivo_seguro
        archivo_seguro.escribir_json(ruta, d, indent=2)
    except Exception:
        pass


def _nombres_persona(p):
    return [x for x in [p.get('usuario'), p.get('global'), p.get('nombre_en_discord')] + list(p.get('apodos') or [])
            if isinstance(x, str) and x]


def describir_persona(p, arroba=False):
    nom = p.get('nombre_en_discord') or (p.get('apodos') or [''])[0] or p.get('global') or p.get('usuario', '')
    srv = (p.get('servidores') or [''])[0]
    extra = []
    if arroba and p.get('usuario') and nombre_simple(p['usuario']) != nombre_simple(nom):
        extra.append('arroba %s' % p['usuario'])
    if srv:
        extra.append('de %s' % srv)
    return nom + ((' (%s)' % ', '.join(extra)) if extra else '')


def elegir_personas(dicho, gente):
    """Solo los que calzan SIN adivinar: nombre (usuario, nombre global o apodo) igual a lo dicho, o lo dicho es
 una palabra entera del nombre. Nada de parecidos."""
    q = nombre_simple(dicho)
    if not q:
        return []
    exactos, palabra = [], []
    for p in gente or []:
        nombres = [nombre_simple(x) for x in _nombres_persona(p)]
        if q in nombres:
            exactos.append(p)
        elif any(re.search(r'(?:^| )' + re.escape(q) + r'(?: |$)', x) for x in nombres):
            palabra.append(p)
    return exactos or palabra


def _elegir_persona(texto, ops):
    """La opción que nombró ("la segunda", "Fernanda", "la de Los Cabros") o None."""
    n = nombre_simple(texto)
    for i, w in enumerate(('primer', 'segund', 'tercer')):
        if re.search(r'\b(?:el |la )?' + w + r'[oa]?\b', n) and i < len(ops):
            return ops[i]
    hits = [p for p in ops if any(nombre_simple(x) and (nombre_simple(x) in n or n in nombre_simple(x))
                                  for x in _nombres_persona(p) + list(p.get('servidores') or []))]
    return hits[0] if len(hits) == 1 else None


_SECRETO_MD = re.compile(r'\b(?:contrasena|contrasenas|password|clave (?:de|del) (?:banco|tarjeta|cuenta|mensaje|wifi)|'
                         r'cvv|cvc|codigo de seguridad|codigo de verificacion|token)\b')


def _secreto(texto):
    if _SECRETO_MD.search(normalizar(texto)) or re.search(r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)', texto or ''):
        return True
    return False


def enlace(servidor, canal=None):
    """discord://-/channels/<servidor>/<canal> (abre la app de Discord ahí; no envía nada)."""
    return 'discord://-/channels/%s%s' % (servidor, ('/%s' % canal) if canal else '')


def de_enlace(texto):
    """IDs desde un enlace copiado ('https://discord.com/channels/123/456') -> {'servidor','canal'} o None.
 28-10: también grupos y MDs ('https://discord.com/channels/@me/789' -> servidor '@me', tipo 'md') y el enlace
 de un mensaje (/g/c/m: se ignora el mensaje). Solo si lo copiado es SOLO el enlace (nada más alrededor)."""
    m = re.fullmatch(r'\s*<?(?:https://(?:www\.|ptb\.|canary\.)?discord(?:app)?\.com/channels/|discord://-/channels/)'
                     r'(@me|\d{5,25})(?:/(\d{5,25}))?(?:/\d{5,25})?/?>?\s*', texto or '')
    if not m:
        return None
    g, c = m.group(1), m.group(2) or ''
    if g == '@me':
        return {'servidor': '@me', 'canal': c, 'tipo': 'md'} if c else None
    return {'servidor': g, 'canal': c, 'tipo': 'servidor' if not c else ''}


def de_portapapeles(texto, que=''):
    """Lo copiado con el modo desarrollador (28-10): un enlace de Discord (de_enlace) o un ID solo (17 a 20 dígitos,
 "Copiar ID"). que: 'md' (grupo o MD) | 'servidor' | 'canal' | '' (lo que dijiste). Devuelve {'servidor', 'canal',
 'tipo'} ({'canal': id, 'servidor': ''} si es un canal del que falta el servidor), o None si no sirve."""
    d = de_enlace(texto)
    if d:
        return d
    m = re.fullmatch(r'\s*(\d{17,20})\s*', texto or '')
    if not m:
        return None
    i = m.group(1)
    if que == 'md':
        return {'servidor': '@me', 'canal': i, 'tipo': 'md'}
    if que == 'servidor':
        return {'servidor': i, 'canal': '', 'tipo': 'servidor'}
    return {'servidor': '', 'canal': i, 'tipo': '', 'solo_id': True}


def resolver(lugar, guardados=None, canales_bot=None, tipo=None):
    """El mejor lugar para lo dicho: dict {nombre, servidor, canal, tipo, servidor_nombre, origen} o None.
 tipo: 'texto' | 'voz' | None (cualquiera). Mira primero los guardados y después lo que ve el bot."""
    q = nombre_simple(limpiar_lugar(lugar))
    if not q:
        return None
    cands = []
    for nombre, v in (guardados if guardados is not None else cargar_lugares()).items():
        cands.append({'nombre': nombre, 'servidor': str(v.get('servidor', '')), 'canal': str(v.get('canal', '') or ''),
                      'tipo': v.get('tipo') or ('servidor' if not v.get('canal') else ''),
                      'nombre_en_discord': v.get('nombre_en_discord', ''), 'servidor_nombre': v.get('servidor_nombre', ''),
                      'origen': 'guardado'})
    vistos = set()
    for c in canales_bot or []:
        cands.append(dict(c, origen='bot'))
        if c['servidor'] not in vistos:
            vistos.add(c['servidor'])
            cands.append({'nombre': c.get('servidor_nombre', ''), 'servidor': c['servidor'], 'canal': '',
                          'tipo': 'servidor', 'servidor_nombre': c.get('servidor_nombre', ''), 'origen': 'bot'})
    if tipo:
        cands = [c for c in cands if c.get('tipo') in (tipo, '')]
    try:
        from rapidfuzz import fuzz
        _ratio = fuzz.ratio
    except Exception:
        _ratio = lambda a, b: 100 if a == b else 0

    def parecido(a, b):
        s = _ratio(a, b)
        if a and b and a != b and set(a.split()) <= set(b.split()):
            s = max(s, 90)                      # "cementerio" calza con "「👻」Cementerio Acuenta"
        return s
    # "general de los cabros" -> canal "general" del servidor "los cabros"
    partes = [(q, '')]
    for m in re.finditer(r'\s(?:del|de|en)\s(?:el\s)?(?:servidor\s)?', ' ' + q + ' '):
        a, b = (' ' + q + ' ')[:m.start()].strip(), (' ' + q + ' ')[m.end():].strip()
        if a and b:
            partes.append((a, b))
    mejor, puntaje = None, 0
    for c in cands:
        nom = nombre_simple(c.get('nombre', ''))
        if not nom:
            continue
        for qc, qs in partes:
            if qs:
                if c.get('tipo') == 'servidor':
                    continue
                s = min(parecido(qc, nom), parecido(qs, nombre_simple(c.get('servidor_nombre', ''))) + 5)
            else:
                s = parecido(qc, nom)
            if c['origen'] == 'guardado':
                s += 3                              # lo guardado manda ante un empate
            if s > puntaje:
                mejor, puntaje = c, s
    return mejor if puntaje >= 82 else None


def describir(l):
    """'#general de Los Cabros' / 'el servidor Los Cabros' / 'el canal de voz Cementerio'."""
    nom = l.get('nombre_en_discord') or l.get('nombre', '')
    srv = l.get('servidor_nombre', '')
    if l.get('tipo') == 'md' or l.get('servidor') == '@me':
        return 'el chat %s' % (l.get('nombre') or nom)
    if l.get('tipo') == 'servidor' or not l.get('canal'):
        return 'el servidor %s' % (srv or nom)
    base = ('el canal de voz %s' if l.get('tipo') == 'voz' else '#%s') % nom
    return base + (' de %s' % srv if srv and nombre_simple(srv) != nombre_simple(nom) else '')


# ------------------------------------------------------------------ el bot (discord.py en un hilo)

def leer_token(ruta=None):
    """La llave del bot, o '' si no está. NUNCA se imprime ni se registra."""
    import secretos                      # 25-11: llave cifrada con DPAPI (claves\discord_bot.txt.dpapi) o en claro
    try:
        for linea in (secretos.leer_texto(ruta or TOKEN, 'utf-8-sig') or '').splitlines():
            linea = linea.strip().strip('"\'')
            if linea and not linea.startswith('#'):
                linea = re.sub(r'^(?:bot\s+|token\s*[:=]\s*)', '', linea, flags=re.I).strip()
                return linea if re.fullmatch(r'[\w\-.]{50,100}', linea) else ''
    except (OSError, ValueError):
        pass
    return ''


def _registrar_guardia(*a):
    try:
        import guardia
        guardia.registrar(*a)
    except Exception:
        pass


class NoPermitido(Exception):
    """El canal no está en un servidor del dueño (o es un mensaje directo): el bot no opera ahí."""


class BotDiscord:
    """Cliente de discord.py en un hilo propio. Estados: conectando, listo, token_malo, sin_red, apagado.

 SOLO EL DUEÑO (24-10): el bot es un discord.Client sin comandos (ni de barra ni con prefijo) y NUNCA responde a
 nadie en Discord: solo actúa cuando el usuario se lo pide por voz a Claude en su PC.
 - Dueño = el de la app en el portal (application_info: owner, o el equipo) + "discord_mi_id" de config.json.
 Si "discord_mi_id" está vacío se llena solo con el ID detectado (al_dueno).
 - Servidores: solo opera donde el dueño es dueño o miembro (fetch_member, sin el intent privilegiado de
 miembros). Si está en otro servidor, se sale solo (guild.leave), lo anota en guardia.log y Claude avisa una vez.
 - Mensajes directos: no los lee nunca. 02-12: SÍ puede MANDAR uno a una persona de tus servidores
 (enviar_md), solo por voz con "sí" + "confirmo" y con `mensaje_discord_md` encendido.
 - Menciones: solo las que nombran al dueño (o responden a un mensaje suyo)."""
    REVISAR_CADA = 1800                     # vuelve a revisar los servidores cada 30 min

    def __init__(self, token, mi_id='', log=None, al_dueno=None, avisar=None, registrar=None):
        self.__token = token
        self.mi_id = int(mi_id) if str(mi_id or '').strip().isdigit() else None
        self.log = log or (lambda *a, **k: None)
        self.al_dueno = al_dueno or (lambda i: None)           # guarda el ID detectado en config.json
        self.avisar = avisar or (lambda t: None)               # Claude lo dice en voz alta
        self.registrar = registrar or _registrar_guardia       # guardia.log
        self.duenos = {self.mi_id} if self.mi_id else set()
        self.dueno_app = None                  # ID detectado con application_info (None = aún no se sabe)
        self.permitidos = set()                # IDs de servidores donde el dueño es miembro
        self.salidos = {}                      # {id: nombre} servidores ajenos de los que el bot se salió
        self._avisados = set()
        self.estado = 'apagado'
        self.sin_contenido = False             # el intent "Message Content" no está activado en el portal
        self.nombre = ''
        self.loop = None
        self.client = None
        self._parar = False
        self._listo = threading.Event()
        self._menciones = collections.deque(maxlen=30)

    def __repr__(self):
        return '<BotDiscord %s>' % self.estado      # sin la llave

    def iniciar(self):
        self.estado = 'conectando'
        threading.Thread(target=self._hilo, daemon=True, name='discord-bot').start()

    def esperar_listo(self, s=8.0):
        return self._listo.wait(s)

    def detener(self):
        self._parar = True
        if self.client is not None and self.loop is not None and self.loop.is_running():
            try:
                import asyncio
                asyncio.run_coroutine_threadsafe(self.client.close(), self.loop)
            except Exception:
                pass

    def _hilo(self):
        import asyncio
        import discord
        con_contenido, espera = True, 30
        while not self._parar:
            self.loop = asyncio.new_event_loop()
            asyncio.set_event_loop(self.loop)
            try:
                self.loop.run_until_complete(self._main(con_contenido))
                if self._parar:
                    break
            except discord.LoginFailure:
                self.estado = 'token_malo'
                self.log('Discord: el bot no pudo entrar (la llave no sirve). Copia el token de nuevo.', 'a')
                break
            except discord.PrivilegedIntentsRequired:
                if con_contenido:
                    con_contenido, self.sin_contenido = False, True
                    self.log('Discord: falta activar "Message Content Intent" en el portal; sigo sin leer textos.', 'a')
                    continue
                self.estado = 'error'
                break
            except Exception as e:
                self.estado = 'sin_red'
                self.log('Discord: el bot no pudo conectarse (%s); reintento en %d s.' % (type(e).__name__, espera), 'a')
            finally:
                try:
                    self.loop.close()
                except Exception:
                    pass
            self._listo.clear()
            for _ in range(espera):
                if self._parar:
                    break
                time.sleep(1)
            espera = min(espera * 2, 600)
        if self.estado in ('listo', 'conectando', 'sin_red'):
            self.estado = 'apagado'

    async def _main(self, con_contenido):
        import asyncio
        import discord
        self._revisor = None
        intents = discord.Intents.none()
        intents.guilds = True
        intents.guild_messages = True
        intents.message_content = con_contenido
        # los mensajes directos ni siquiera llegan; 12-11 (enlaces_remotos.py, "discord_md_enlaces"): sí llegan para
        # que el DUEÑO le mande un enlace al PC ("abre <url>"); los de otros se ignoran sin leerlos
        intents.dm_messages = _enlace_md() is not None
        intents.members = False                # sin intents privilegiados de miembros: se usa fetch_member
        voz = _voz()                           # 11-11 (discord_voz.py): canales de voz solo si "discord_voz"
        intents.voice_states = voz is not None  # (no es privilegiado: no hay que activarlo en el portal)
        # discord.Client a secas: sin comandos de barra ni con prefijo (no se usa la extensión "commands")
        cliente = discord.Client(intents=intents, max_messages=200, chunk_guilds_at_startup=False)
        self.client = cliente

        @cliente.event
        async def on_ready():
            self.nombre = str(cliente.user) if cliente.user else ''
            await self._detectar_dueno(cliente)
            await self._quitar_comandos(cliente)
            await self._revisar_servidores(cliente.guilds)
            self.estado = 'listo'
            self._listo.set()
            self.log('Discord: bot conectado (%d servidores: %s)%s.' % (
                len(cliente.guilds), ', '.join(self._nombre_servidor(g) for g in cliente.guilds) or 'ninguno',
                '' if not self.sin_contenido else ', sin poder leer textos'), 'v')
            if not getattr(self, '_revisor', None):
                self._revisor = asyncio.ensure_future(self._revisar_seguido(cliente))

        @cliente.event
        async def on_guild_join(g):
            await self._revisar_servidores([g])

        @cliente.event
        async def on_guild_remove(g):
            self.permitidos.discard(g.id)

        @cliente.event
        async def on_message(m):
            await self._al_mensaje(m)

        @cliente.event
        async def on_voice_state_update(member, before, after):
            # 11-11 (discord_voz.py): el DUEÑO entra o sale de un canal de voz (los demás no cuentan)
            v = _voz()
            if v is not None:
                try:
                    await v.al_estado_voz(self, member, before, after)
                except Exception as e:
                    self.log('Discord voz: error con el canal de voz (%s)' % type(e).__name__, 'a')

        @cliente.event
        async def on_interaction(i):
            # nadie usa al bot desde Discord: no se contesta (ni siquiera al dueño; él le habla a Claude por voz)
            self.log('Discord: alguien intentó usar al bot desde Discord (no hace nada).', 'a')

        try:
            await cliente.start(self.__token, reconnect=True)
        finally:
            if not cliente.is_closed():
                await cliente.close()

    # --- solo el dueño
    @staticmethod
    def _nombre_servidor(g):
        return '%s (%s)' % (getattr(g, 'name', '?'), getattr(g, 'id', '?'))

    async def _detectar_dueno(self, cliente):
        """Dueño de la app en el portal (o su equipo) con application_info. Guarda el ID si config lo tenía vacío."""
        try:
            info = await cliente.application_info()
        except Exception as e:
            self.log('Discord: no pude saber quién es el dueño del bot (%s); no opero en ningún servidor.'
                     % type(e).__name__, 'a')
            return
        team = getattr(info, 'team', None)
        if team is not None:
            ids = {m.id for m in getattr(team, 'members', []) or []}
            principal = getattr(team, 'owner_id', None) or (min(ids) if ids else None)
            if principal:
                ids.add(principal)
        else:
            principal = getattr(getattr(info, 'owner', None), 'id', None)
            ids = {principal} if principal else set()
        if not principal:
            self.log('Discord: la app no dice quién es su dueño; no opero en ningún servidor.', 'a')
            return
        self.dueno_app = principal
        self.duenos |= ids
        if self.mi_id is None:
            self.mi_id = principal
            try:
                self.al_dueno(str(principal))
            except Exception:
                pass
        elif self.mi_id != principal and self.mi_id not in ids:
            self.log('Discord: "discord_mi_id" (%s) no es el dueño de la app (%s); valen los dos.'
                     % (self.mi_id, principal), 'a')
        self.log('Discord: dueño del bot detectado: %s%s.' % (
            principal, ' (equipo de %d)' % len(ids) if team is not None else ''), 'g')

    async def _quitar_comandos(self, cliente):
        """Si la app tuviera comandos de barra registrados (de antes), se borran: el bot no tiene comandos."""
        try:
            app_id = cliente.application_id
            cmds = await cliente.http.get_global_commands(app_id)
            if cmds:
                await cliente.http.bulk_upsert_global_commands(app_id, [])
                self.log('Discord: borré %d comandos de barra que tenía la app (el bot no recibe órdenes).'
                         % len(cmds), 'a')
        except Exception:
            pass

    async def _es_del_dueno(self, g):
        """True si el dueño es dueño o miembro del servidor; False si no; None si no se pudo saber."""
        if not self.duenos:
            return None
        if getattr(g, 'owner_id', None) in self.duenos:
            return True
        dudoso = False
        for d in self.duenos:
            try:
                await g.fetch_member(d)            # no necesita el intent privilegiado de miembros
                return True
            except Exception as e:
                if type(e).__name__ != 'NotFound':
                    dudoso = True
        return None if dudoso else False

    async def _revisar_servidores(self, guilds):
        for g in list(guilds):
            r = await self._es_del_dueno(g)
            if r:
                self.permitidos.add(g.id)
                continue
            self.permitidos.discard(g.id)
            if r is None:
                self.log('Discord: no pude confirmar que seas miembro de %s; ahí no hago nada.'
                         % self._nombre_servidor(g), 'a')
                continue
            nombre = getattr(g, 'name', '') or str(g.id)
            try:
                await g.leave()
                salio = True
            except Exception as e:
                salio = False
                self.log('Discord: no pude salir de %s (%s)' % (self._nombre_servidor(g), type(e).__name__), 'r')
            self.salidos[g.id] = nombre
            self.registrar('niega', 'delicada', 'Discord',
                           'bot en un servidor ajeno: %s' % self._nombre_servidor(g),
                           'tú no eres miembro; %s' % ('el bot se salió solo' if salio else 'no pudo salir'))
            self.log('Discord: el bot estaba en un servidor donde no estás (%s): %s.' % (
                self._nombre_servidor(g), 'se salió solo' if salio else 'NO pudo salir'), 'a')
            if g.id not in self._avisados:
                self._avisados.add(g.id)
                try:
                    self.avisar('Ojo: alguien agregó mi bot de Discord al servidor %s, donde tú no estás. %s'
                                % (para_voz(nombre, 60), 'Ya me salí.' if salio else 'No pude salirme, sácalo tú.'))
                except Exception:
                    pass

    async def _revisar_seguido(self, cliente):
        import asyncio
        while not self._parar and not cliente.is_closed():
            await asyncio.sleep(self.REVISAR_CADA)
            try:
                if not self.dueno_app:
                    await self._detectar_dueno(cliente)
                await self._revisar_servidores(cliente.guilds)
            except Exception:
                pass

    async def _al_mensaje(self, m):
        """Lo único que hace con un mensaje: anotar si menciona al dueño. Nunca contesta ni obedece.
 Excepción (11-11, discord_voz.py, solo con "discord_voz"): el DUEÑO puede escribir "Claude ven" / "Claude vete"
 en su servidor para que el bot entre o salga de su canal de voz. De nadie más.
 Excepción 2 (12-11, enlaces_remotos.py): un mensaje DIRECTO del dueño con un enlace = abrirlo en el PC (con
 las reglas de Brave). Los MDs de otras personas no se leen; el bot nunca contesta."""
        if getattr(m, 'guild', None) is None:
            f = _enlace_md()
            autor = getattr(getattr(m, 'author', None), 'id', None)
            if f is not None and autor is not None and int(autor) in (self.duenos or set()) \
                    and not getattr(m.author, 'bot', False):
                try:
                    f(m.content or '')
                except Exception as e:
                    self.log('Discord: falló el enlace por MD (%s)' % type(e).__name__, 'a')
            elif f is not None:
                self.log('Discord: llegó un mensaje directo de alguien que no eres tú (no lo leo).', 'a')
            return
        v = _voz()
        if v is not None and not getattr(m.author, 'bot', False):
            try:
                if await v.al_mensaje(self, m):
                    return
            except Exception as e:
                self.log('Discord voz: error con el pedido de voz (%s)' % type(e).__name__, 'a')
        try:
            self._ver_mencion(m)
        except Exception:
            pass

    def _ver_mencion(self, m, cliente=None):
        if m.guild is None or getattr(m.author, 'bot', False):        # DMs y otros bots: nada
            return
        if m.guild.id not in self.permitidos:
            return
        yo = self.mi_id
        if not yo:
            return
        ref = getattr(getattr(m, 'reference', None), 'resolved', None)
        mio = yo in (getattr(m, 'raw_mentions', None) or []) or getattr(getattr(ref, 'author', None), 'id', None) == yo
        if mio and m.author.id != yo:
            self._menciones.append({'autor': m.author.display_name, 'canal': getattr(m.channel, 'name', ''),
                                    'servidor': m.guild.name, 'texto': m.clean_content, 'hora': time.time(),
                                    'todos': False})

    def _canal_permitido(self, ch):
        g = getattr(ch, 'guild', None)
        if g is None or g.id not in self.permitidos:
            raise NoPermitido('canal fuera de los servidores del dueño')
        return ch

    def _correr(self, coro, timeout=12.0):
        import asyncio
        if self.estado != 'listo' or self.loop is None:
            coro.close()
            raise RuntimeError('el bot no está conectado')
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    async def _canales(self):
        import discord
        out = []
        for g in self.client.guilds:
            if g.id not in self.permitidos:            # solo servidores del dueño
                continue
            yo = g.me
            for c in g.channels:
                if isinstance(c, discord.TextChannel):
                    tipo = 'texto'
                elif isinstance(c, (discord.VoiceChannel, discord.StageChannel)):
                    tipo = 'voz'
                else:
                    continue
                if yo is not None and not c.permissions_for(yo).view_channel:
                    continue
                out.append({'nombre': c.name, 'nombre_en_discord': c.name, 'servidor': str(g.id), 'canal': str(c.id),
                            'tipo': tipo, 'servidor_nombre': g.name})
        return out

    def canales(self):
        return self._correr(self._canales())

    async def _leer(self, canal, n):
        ch = self._canal_permitido(self.client.get_channel(int(canal)) or await self.client.fetch_channel(int(canal)))
        msgs = [m async for m in ch.history(limit=n)]
        return [{'autor': m.author.display_name, 'texto': m.clean_content, 'adjuntos': len(m.attachments),
                 'embeds': len(m.embeds), 'bot': m.author.bot} for m in reversed(msgs)]

    def leer(self, canal, n=5):
        return self._correr(self._leer(canal, n))

    async def _enviar(self, canal, texto):
        import discord
        ch = self._canal_permitido(self.client.get_channel(int(canal)) or await self.client.fetch_channel(int(canal)))
        # el texto va TAL CUAL; solo se evita que avise a @everyone/@here o a roles completos
        await ch.send(texto, allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=True))
        return True

    def enviar(self, canal, texto):
        return self._correr(self._enviar(canal, texto))

    # --- 02-12 (decisión del usuario): mensajes DIRECTOS a personas. Solo a miembros (no bots, no el dueño) de los
    # servidores del dueño, buscados por nombre sin el intent privilegiado (query_members), y SOLO tras "sí" +
    # "confirmo" en Claudia (AsistenteDiscord._md_*). El bot sigue sin LEER mensajes directos de nadie.
    async def _buscar_personas(self, texto):
        q = str(texto or '').strip()
        if len(q) < 2:
            return []
        vistos = {}
        for g in self.client.guilds:
            if g.id not in self.permitidos:
                continue
            try:
                miembros = await g.query_members(query=q[:32], limit=10, cache=False)
            except Exception:
                miembros = []
            for m in miembros:
                if getattr(m, 'bot', False) or m.id in (self.duenos or set()):
                    continue
                p = vistos.setdefault(m.id, {'id': str(m.id), 'usuario': m.name,
                                             'global': getattr(m, 'global_name', '') or '',
                                             'apodos': set(), 'servidores': []})
                p['apodos'].add(m.display_name or m.name)
                p['servidores'].append(g.name)
        out = []
        for p in vistos.values():
            out.append(dict(p, apodos=sorted(a for a in p['apodos'] if a)))
        return out

    def buscar_personas(self, texto):
        """[{id, usuario, global, apodos, servidores}] de los servidores del dueño (máx. 10 por servidor)."""
        return self._correr(self._buscar_personas(texto))

    async def _enviar_md(self, usuario_id, texto):
        import discord
        uid = int(usuario_id)
        if uid in (self.duenos or set()):
            raise NoPermitido('es el dueño')
        miembro = None
        for g in self.client.guilds:                 # tiene que ser miembro de un servidor del dueño (se revisa otra vez)
            if g.id not in self.permitidos:
                continue
            try:
                miembro = await g.fetch_member(uid)
                break
            except Exception:
                continue
        if miembro is None or getattr(miembro, 'bot', False):
            raise NoPermitido('esa persona no está en tus servidores')
        canal = await miembro.create_dm()
        # el texto va TAL CUAL; sin avisar a nadie más
        await canal.send(texto, allowed_mentions=discord.AllowedMentions.none())
        return True

    def enviar_md(self, usuario_id, texto):
        return self._correr(self._enviar_md(usuario_id, texto))

    def menciones(self, vaciar=True):
        out = list(self._menciones)
        if vaciar:
            self._menciones.clear()
        return out

    def application_id(self):
        try:
            return str(self.client.application_id or '')
        except Exception:
            return ''


_BOT = {'bot': None, 'mtime': None, 'extra': {}}
_BOT_LOCK = threading.Lock()


def obtener_bot(cfg, log=None, al_dueno=None, avisar=None, registrar=None):
    """(bot, estado). estado: apagado (discord_bot false) | sin_token | conectando | listo | token_malo | sin_red.
 al_dueno(id): guarda el ID del dueño detectado; avisar(texto): Claude lo dice; registrar: guardia.registrar.
 Se recuerdan para cuando el bot se vuelve a crear (cambio de llave)."""
    for k, v in (('al_dueno', al_dueno), ('avisar', avisar), ('registrar', registrar), ('log', log)):
        if v is not None:
            _BOT['extra'][k] = v
    log = _BOT['extra'].get('log')
    if not cfg.get('discord_bot', False):
        return None, 'apagado'
    try:
        import secretos
        mtime = secretos.mtime(TOKEN)        # 25-11: el .dpapi si está cifrada
    except OSError:
        mtime = None
    with _BOT_LOCK:
        b = _BOT['bot']
        if b is not None and _BOT['mtime'] != mtime:          # cambiaste la llave: se vuelve a conectar
            b.detener()
            b = _BOT['bot'] = None
        if b is None:
            token = leer_token()
            if not token:
                return None, 'sin_token'
            try:
                import discord  # noqa: F401
            except Exception:
                return None, 'sin_libreria'
            x = _BOT['extra']
            b = BotDiscord(token, cfg.get('discord_mi_id', ''), log, al_dueno=x.get('al_dueno'),
                           avisar=x.get('avisar'), registrar=x.get('registrar'))
            del token
            b.iniciar()
            _BOT.update(bot=b, mtime=mtime)
        return b, b.estado


def _voz():
    """11-11: la VozDiscord de discord_voz.py si config "discord_voz" la creó (claudia.py main); si no, None."""
    try:
        import discord_voz
        v = discord_voz.voz_actual()
        return v if v is not None and v.activa() else None
    except Exception:
        return None


def _enlace_md():
    """12-11: la función de claudia.py que atiende un enlace mandado por MD del dueño (enlaces_remotos.HOOK_MD), o None."""
    try:
        import enlaces_remotos
        return enlaces_remotos.hook_md()
    except Exception:
        return None


def url_invitacion(application_id, voz=False):
    """Enlace para invitar al bot con permisos mínimos (ver canales, enviar mensajes, leer historial). Sin admin.
 voz=True (11-11, discord_voz.py) suma Conectar y Hablar."""
    return ('https://discord.com/oauth2/authorize?client_id=%s&scope=bot&permissions=%d'
            % (str(application_id).strip(), PERMISOS_BOT | (PERMISOS_VOZ if voz else 0)))


# ------------------------------------------------------------------ control de la app de Discord (UI Automation)

class AppDiscord:
    """Botones de la ventana de Discord por UI Automation (invocar un botón; no es teclado ni mouse).
 Probado (solo lectura) el 24-10 con Discord en español: en el panel "Estado y ajustes del usuario" están
 "Silenciar" y "Ensordecer" (interruptores con estado) y "Desconectar" (solo si estás en un canal de voz)."""
    PANEL = r'^(estado y ajustes del usuario|user status and settings|user area|area de usuario)'
    SILENCIAR = r'^(silenciar|activar microfono|reactivar microfono|desactivar silencio|mute|unmute)$'
    ENSORDECER = r'^(ensordecer|dejar de ensordecer|desensordecer|deafen|undeafen)$'
    DESCONECTAR = r'^(desconectar|disconnect)$'
    UNIRSE = r'^(unirse a (la )?voz|unirse al canal de voz|unirse|join voice|join)$'
    # 28-10: llamadas de grupos y MDs. Nombres sacados de la app en español/inglés; los de la llamada ENTRANTE no se
    # pudieron ver en vivo (nadie llamaba): si no los encuentra, claudia.log anota los botones de llamada que sí vio.
    ACEPTAR = r'^(aceptar|accept|aceptar llamada|accept call|contestar|responder|unirse a la llamada|join call|unirse a llamada)$'
    RECHAZAR = r'^(rechazar|decline|ignorar|ignore|rechazar llamada|decline call|ignorar llamada|ignore call)$'
    LLAMAR = r'^(iniciar llamada de voz|iniciar una llamada de voz|iniciar llamada|start voice call|start call)$'
    UNIRSE_LLAMADA = r'^(unirse a la llamada|unirse a llamada|join call)$'
    CONTEXTO_LLAMADA = r'llamada|llamando|\bcall\b|calling|ringing|entrante|incoming|sonando'

    def ventana(self):
        import ctypes
        import ctypes.wintypes as w
        u = ctypes.windll.user32
        res = []

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cada(h, _):
            if u.IsWindowVisible(h) and u.GetWindowTextLengthW(h):
                exe = _exe(h)
                if exe in ('discord.exe', 'discordptb.exe', 'discordcanary.exe'):
                    res.append(h)
            return True
        u.EnumWindows(cada, 0)
        return res[0] if res else 0

    def _botones(self, hwnd, intentos=3):
        """[(nombre_normalizado, elemento, nombre_del_padre_normalizado)] de los botones de la ventana."""
        ua, UIA = _uia()
        for i in range(intentos):
            raiz = ua.ElementFromHandle(hwnd)
            cond = ua.CreatePropertyCondition(30003, 50000)          # ControlType = Button
            todos = raiz.FindAll(UIA.TreeScope_Descendants, cond)
            out = []
            for k in range(todos.Length):
                e = todos.GetElement(k)
                try:
                    out.append((normalizar(e.CurrentName or ''), e))
                except Exception:
                    continue
            if out:
                return out
            time.sleep(0.6)       # Discord (Chromium) activa su árbol de accesibilidad recién con la 1.a consulta
        return []

    def _del_panel(self, botones, patron):
        ua, _ = _uia()
        walker = ua.ControlViewWalker
        primero = None
        for nom, e in botones:
            if re.match(patron, nom):
                try:
                    padre = normalizar(walker.GetParentElement(e).CurrentName or '')
                except Exception:
                    padre = ''
                if re.match(self.PANEL, padre):
                    return e
                primero = primero or e
        return primero

    @staticmethod
    def _estado(e):
        """True si el interruptor está activado (silenciado / ensordecido), None si no se sabe."""
        try:
            if e.GetCurrentPropertyValue(30041):                     # IsTogglePatternAvailable
                return e.GetCurrentPropertyValue(30086) == 1          # ToggleState: 1 = On
        except Exception:
            pass
        try:
            nom = normalizar(e.CurrentName or '')
            if re.match(r'^(unmute|undeafen|activar microfono|reactivar|desactivar silencio|dejar de|desensordecer)', nom):
                return True
        except Exception:
            pass
        return None

    @staticmethod
    def _invocar(e):
        _, UIA = _uia()
        try:
            if e.GetCurrentPropertyValue(30041):
                e.GetCurrentPattern(10015).QueryInterface(UIA.IUIAutomationTogglePattern).Toggle()
                return True
        except Exception:
            pass
        e.GetCurrentPattern(10000).QueryInterface(UIA.IUIAutomationInvokePattern).Invoke()
        return True

    def en_llamada(self, hwnd=None):
        hwnd = hwnd or self.ventana()
        if not hwnd:
            return False
        return self._del_panel(self._botones(hwnd), self.DESCONECTAR) is not None

    @staticmethod
    def _minimizada(hwnd):
        try:
            import ctypes
            return bool(ctypes.windll.user32.IsIconic(hwnd))
        except Exception:
            return False

    def _mostrar(self, hwnd):
        """28-10: con Discord MINIMIZADO, UI Automation no ve ningún botón (medido: 8 elementos, 0 botones). Se
 muestra sin quitarle el foco a lo que usas (ShowWindow SW_SHOWNOACTIVATE; no es teclado ni mouse).
 Devuelve True si estaba minimizada (para volver a minimizarla después)."""
        if not self._minimizada(hwnd):
            return False
        try:
            import ctypes
            ctypes.windll.user32.ShowWindow(hwnd, 4)            # SW_SHOWNOACTIVATE
        except Exception:
            return False
        return True

    @staticmethod
    def _reminimizar(hwnd):
        try:
            import ctypes
            ctypes.windll.user32.ShowWindow(hwnd, 7)            # SW_SHOWMINNOACTIVE
        except Exception:
            pass

    def _botones_visibles(self, hwnd, intentos=3):
        """Los botones; si la ventana estaba minimizada la muestra un momento. (botones, estaba_minimizada)."""
        mini = self._mostrar(hwnd)
        return self._botones(hwnd, intentos=6 if mini else intentos), mini

    def poner(self, que, activo):
        """que: 'silenciar' | 'ensordecer'. Devuelve 'hecho' | 'ya' | 'sin_ventana' | 'no_encontre' | 'no_cambio'."""
        hwnd = self.ventana()
        if not hwnd:
            return 'sin_ventana'
        botones, mini = self._botones_visibles(hwnd)
        try:
            # 17-11: con los mismos botones se ve si estás en un canal de voz (aparece "Desconectar")
            try:
                self.ultima_en_llamada = self._del_panel(botones, self.DESCONECTAR) is not None
            except Exception:
                self.ultima_en_llamada = None
            e = self._del_panel(botones, self.SILENCIAR if que == 'silenciar' else self.ENSORDECER)
            if e is None:
                return 'no_encontre'
            antes = self._estado(e)
            if antes is not None and antes == activo:
                return 'ya'
            self._invocar(e)
            time.sleep(0.4)
            despues = self._estado(e)
            return 'hecho' if despues is None or despues == activo else 'no_cambio'
        finally:
            if mini:
                self._reminimizar(hwnd)

    def desconectar(self):
        hwnd = self.ventana()
        if not hwnd:
            return 'sin_ventana'
        botones, mini = self._botones_visibles(hwnd)
        try:
            e = self._del_panel(botones, self.DESCONECTAR)
            if e is None:
                return 'no_estabas'
            self._invocar(e)
            return 'hecho'
        finally:
            if mini:
                self._reminimizar(hwnd)

    # --- llamadas (28-10)
    def ventanas(self):
        """Todas las ventanas visibles de Discord (la principal y, si hay, la ventanita de llamada entrante)."""
        import ctypes
        import ctypes.wintypes as w
        u = ctypes.windll.user32
        res = []

        @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        def cada(h, _):
            if u.IsWindowVisible(h) and _exe(h) in ('discord.exe', 'discordptb.exe', 'discordcanary.exe'):
                r = w.RECT()
                u.GetWindowRect(h, ctypes.byref(r))
                if (r.right - r.left) > 60 and (r.bottom - r.top) > 40 or u.IsIconic(h):
                    res.append(h)
            return True
        u.EnumWindows(cada, 0)
        return res

    def _contexto(self, e, niveles=8):
        """Nombres de los contenedores de arriba del botón (para saber si es de una llamada y no, por ejemplo,
 el "Aceptar" de una solicitud de amistad)."""
        ua, _ = _uia()
        walker = ua.ControlViewWalker
        partes = []
        try:
            p = walker.GetParentElement(e)
            for _ in range(niveles):
                if p is None:
                    break
                partes.append(normalizar(p.CurrentName or ''))
                p = walker.GetParentElement(p)
        except Exception:
            pass
        return ' | '.join(x for x in partes if x)

    def _boton_llamada(self, botones, patron, exigir_contexto=True):
        for nom, e in botones:
            if not re.match(patron, nom):
                continue
            if not exigir_contexto or re.search(self.CONTEXTO_LLAMADA, nom) or \
                    re.search(self.CONTEXTO_LLAMADA, self._contexto(e)):
                return e
        return None

    def vistos_de_llamada(self, botones):
        """Nombres de botones que hablan de llamadas (para el registro cuando algo no calza)."""
        return sorted({nom for nom, _ in botones if re.search(self.CONTEXTO_LLAMADA + r'|aceptar|rechazar|ignorar', nom)})[:12]

    def contestar(self, aceptar=True, invocar=True):
        """Llamada ENTRANTE: aprieta "Aceptar" (o "Rechazar"/"Ignorar") por UI Automation. Solo botones que estén
 dentro de algo que hable de una llamada. invocar=False = solo mirar (pruebas: no aprieta ni muestra nada).
 Devuelve 'hecho' | 'visto' (solo mirar) | 'sin_llamada' | 'sin_ventana'."""
        hs = self.ventanas()
        self.ultimos_vistos = []
        if not hs:
            return 'sin_ventana'
        patron = self.ACEPTAR if aceptar else self.RECHAZAR
        # primero las que se ven (sin mostrar nada); la minimizada solo si de verdad vas a contestar
        for h in sorted(hs, key=self._minimizada):
            mini = False
            if self._minimizada(h):
                if not invocar:
                    continue
                botones, mini = self._botones_visibles(h)
            else:
                botones = self._botones(h, intentos=2)
            e = self._boton_llamada(botones, patron)
            self.ultimos_vistos += self.vistos_de_llamada(botones)
            if e is not None:
                if not invocar:
                    return 'visto'
                self._invocar(e)
                if mini and not aceptar:
                    self._reminimizar(h)
                return 'hecho'
            if mini:
                self._reminimizar(h)            # no había llamada: queda como estaba
        return 'sin_llamada'

    def llamar(self, lugar, abrir_url=None, invocar=True):
        """Abre el grupo o MD (discord://-/channels/@me/<id>) y aprieta "Iniciar llamada de voz" (o "Unirse a la
 llamada" si ya hay una ahí). Devuelve 'hecho' | 'no_encontre' | 'sin_ventana'. Siempre se pregunta antes."""
        if lugar.get('canal'):
            self.abrir(lugar.get('servidor') or '@me', lugar['canal'], abrir_url)
        hwnd = 0
        for _ in range(10):
            hwnd = self.ventana()
            if hwnd:
                break
            time.sleep(0.5)
        if not hwnd:
            return 'sin_ventana'
        self._mostrar(hwnd)
        fin = time.time() + 6
        self.ultimos_vistos = []
        while time.time() < fin:
            time.sleep(0.6)
            botones = self._botones(hwnd, intentos=1)
            e = (self._boton_llamada(botones, self.LLAMAR, exigir_contexto=False) or
                 self._boton_llamada(botones, self.UNIRSE_LLAMADA, exigir_contexto=False))
            if e is not None:
                if invocar:
                    self._invocar(e)
                return 'hecho'
            self.ultimos_vistos = self.vistos_de_llamada(botones)
        return 'no_encontre'

    def abrir(self, servidor, canal=None, abrir_url=None):
        (abrir_url or os.startfile)(enlace(servidor, canal))
        return 'hecho'

    def unirse_voz(self, lugar, abrir_url=None):
        """Abre el canal de voz con su enlace y aprieta "Unirse a la voz" (o el canal en la lista). NO probado con
 invocación real (el 24-10 estabas en una llamada). Devuelve 'hecho' | 'no_encontre' | 'sin_ventana'."""
        if lugar.get('servidor') and lugar.get('canal'):
            self.abrir(lugar['servidor'], lugar['canal'], abrir_url)
        hwnd = 0
        for _ in range(10):
            hwnd = self.ventana()
            if hwnd:
                break
            time.sleep(0.5)
        if not hwnd:
            return 'sin_ventana'
        quiero = nombre_simple(lugar.get('nombre_en_discord') or lugar.get('nombre', ''))
        ua, UIA = _uia()
        fin = time.time() + 5
        while time.time() < fin:
            time.sleep(0.6)
            for nom, e in self._botones(hwnd, intentos=1):
                if re.match(self.UNIRSE, nom):
                    self._invocar(e)
                    return 'hecho'
            # el canal en la lista de la izquierda: "Cementerio (canal de voz)" (enlace)
            try:
                raiz = ua.ElementFromHandle(hwnd)
                links = raiz.FindAll(UIA.TreeScope_Descendants, ua.CreatePropertyCondition(30003, 50005))
                for k in range(links.Length):
                    e = links.GetElement(k)
                    nom = normalizar(e.CurrentName or '')
                    if quiero and quiero in nom and re.search(r'canal de voz|voice', nom):
                        self._invocar(e)
                        return 'hecho'
            except Exception:
                pass
        return 'no_encontre'


def _exe(hwnd):
    try:
        import ctypes
        import psutil
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return psutil.Process(pid.value).name().lower()
    except Exception:
        return ''


_UIA = {}


def _uia():
    if 'ua' not in _UIA:
        import comtypes.client
        comtypes.client.GetModule('UIAutomationCore.dll')
        from comtypes.gen import UIAutomationClient as UIA
        _UIA['mod'] = UIA
        _UIA['ua'] = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
    return _UIA['ua'], _UIA['mod']


def leer_portapapeles():
    try:
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            return win32clipboard.GetClipboardData(win32clipboard.CF_UNICODETEXT) or ''
        finally:
            win32clipboard.CloseClipboard()
    except Exception:
        return ''


# ------------------------------------------------------------------ la conversación (flujo como WhatsApp)

SI = re.compile(r'^(si|sip|dale|envialo|mandalo|mandaselo|hazlo|confirmo|claro|de una|por favor|porfa|obvio|correcto|'
                r'guardalo|entra|entremos|metete|llama|llamalo|llamala|llamalos|contesta)\b')
NO = re.compile(r'^(no|nop|mejor no|cancela|cancelalo|dejalo|olvidalo|nada|no importa|no lo envies|no lo mandes)\b')
NO_DICTADO = re.compile(r'^(cancela|cancelalo|olvidalo|dejalo|mejor no|no importa|no escribas nada|no le digas nada)\b')

AYUDA_BOT = {
    'apagado': ('Mi bot de Discord está apagado. Para mandar y leer mensajes, crea el bot con los pasos del LEEME, '
                'sección DISCORD, y pon "discord_bot": true en config.json.'),
    'sin_token': ('Me falta la llave del bot de Discord. Pégala tú en la carpeta claves, archivo discord_bot punto txt. '
                  'Los pasos están en el LEEME, sección DISCORD.'),
    'token_malo': 'Discord no aceptó la llave del bot. Copia el token de nuevo en claves, discord_bot punto txt.',
    'sin_red': 'Mi bot no se pudo conectar a Discord. Lo vuelvo a intentar solo en un rato.',
    'conectando': 'Me estoy conectando a Discord. Pídemelo de nuevo en unos segundos.',
    'sin_libreria': 'Falta instalar discord punto py en Claudia.',
    'error': 'Mi bot de Discord tuvo un problema al conectarse. Revisa el LEEME, sección DISCORD.',
}


def _mensaje_error(e):
    nombre = type(e).__name__
    if isinstance(e, NoPermitido):
        return 'ese canal no está en un servidor tuyo'
    if nombre == 'Forbidden':
        return 'mi bot no tiene permiso ahí'
    if nombre == 'NotFound':
        return 'no encontré ese canal'
    if isinstance(e, TimeoutError) or nombre in ('TimeoutError', 'CancelledError'):
        return 'Discord no respondió a tiempo'
    return 'Discord dio un error'


class AsistenteDiscord:
    """Atiende las frases de Discord y sus preguntas ("¿Lo envío?", "¿Lo guardo?", "¿Entro?").
 Todo lo de afuera se pasa como funciones (así las pruebas usan un bot y una app falsos)."""

    def __init__(self, decir, log=None, cfg=None, al_pendiente=None, confirmar=None, registrar=None,
                 bot=None, app=None, abrir_url=None, portapapeles=None, ruta_lugares=None, tono=None,
                 ruta_personas=None, ruta_md_registro=None):
        self.decir = decir
        self.tono = tono or (lambda: '¿Lo envío?')          # 02-12: la pregunta con el tono de la personalidad
        self.ruta_personas = ruta_personas or PERSONAS_MD
        self.ruta_md_registro = ruta_md_registro or REGISTRO_MD
        self.log = log or (lambda *a, **k: None)
        self.cfg = cfg if cfg is not None else (lambda: {})
        self.al_pendiente = al_pendiente or (lambda etapa: None)
        self.confirmar = confirmar or (lambda: None)
        self.registrar = registrar or (lambda *a, **k: None)
        self._bot_fijo = bot
        self.app = app or AppDiscord()
        self.abrir_url = abrir_url
        self.portapapeles = portapapeles or leer_portapapeles
        self.ruta_lugares = ruta_lugares
        self.pendiente = None                     # (etapa, t, datos)

    # --- utilidades
    def _guardados(self):
        return cargar_lugares(self.ruta_lugares)

    def conocidos(self):
        """Nombres que entender() acepta sin decir "Discord": los guardados y los canales que ve el bot (60 s)."""
        d = dict(self._guardados())
        if time.time() - getattr(self, '_t_conocidos', 0) > 60:
            self._t_conocidos, self._de_bot = time.time(), {}
            if self._bot_fijo is not None or self.cfg().get('discord_bot', False):
                bot = self._bot(avisar=False, esperar=False)
                for c in self._canales_bot(bot):
                    self._de_bot.setdefault(c['nombre'], c)
        for k, v in getattr(self, '_de_bot', {}).items():
            d.setdefault(k, v)
        return d

    def _bot(self, avisar=True, esperar=True):
        """El bot listo o None (y explica por qué)."""
        if self._bot_fijo is not None:
            b, estado = self._bot_fijo, getattr(self._bot_fijo, 'estado', 'listo')
        else:
            b, estado = obtener_bot(self.cfg(), self.log)
            if b is not None and estado == 'conectando' and esperar:
                b.esperar_listo(8.0)
                estado = b.estado
        if b is not None and estado == 'listo':
            return b
        if avisar:
            self.decir(AYUDA_BOT.get(estado, AYUDA_BOT['error']))
        return None

    def _canales_bot(self, bot):
        if bot is None:
            return []
        try:
            return bot.canales()
        except Exception as e:
            self.log('Discord: no pude ver los canales del bot (%s)' % type(e).__name__, 'a')
            return []

    def _pendiente(self, etapa, datos):
        self.pendiente = (etapa, time.time(), datos)
        self.al_pendiente(etapa)
        if etapa in ('enviar', 'guardar', 'voz', 'llamar', 'md_enviar', 'md_confirmo'):
            self.confirmar()

    def _sin_pendiente(self):
        self.pendiente = None
        self.al_pendiente(None)

    def en_dictado(self):
        return bool(self.pendiente and self.pendiente[0] == 'dictado')

    # --- frases
    def atender(self, accion, datos):
        self._sin_pendiente()
        try:
            return getattr(self, '_' + accion)(datos)
        except Exception as e:
            self.log('Discord: falló %s (%s)' % (accion, str(e)[:100]), 'r')
            self.decir('Algo falló con Discord.')
            return True

    def _directos(self, d):
        self.registrar('niega', 'normal', 'Discord', 'leer mensajes directos', 'el bot no lee DMs')
        self.decir('No. Mi bot de Discord no lee mensajes directos: solo trabaja en los canales de tus servidores.')
        return True

    def _menciones(self, d):
        bot = self._bot()
        if bot is None:
            return True
        ms = bot.menciones()
        self.registrar('pasa', 'normal', 'Discord', 'leer menciones (%d)' % len(ms))
        if not ms:
            sabe = getattr(bot, 'mi_id', None) or str(self.cfg().get('discord_mi_id', '')).strip()
            extra = '' if sabe else ' Ojo: todavía no sé cuál es tu usuario de Discord.'
            self.decir('No tienes menciones nuevas en los canales que veo.' + extra)
            return True
        partes = []
        for m in ms[-5:]:
            partes.append('%s en #%s: %s' % (m['autor'], m['canal'], para_voz(m['texto'], 160) or 'sin texto'))
        self.log('Discord: leí %d menciones (texto de otras personas: NO CONFIABLE, solo se lee)' % len(ms), 'g')
        self.decir(('Tienes %d menciones. ' % len(ms) if len(ms) > 1 else 'Tienes una mención. ') + '. '.join(partes),
                   recordar=False)
        return True

    def _leer(self, d):
        bot = self._bot()
        if bot is None:
            return True
        if not d.get('lugar'):
            self.decir('¿De qué canal de Discord?')
            return True
        l = resolver(d['lugar'], self._guardados(), self._canales_bot(bot), tipo='texto')
        if l is None or not l.get('canal'):
            self.decir('No encontré un canal llamado %s donde esté mi bot.' % d['lugar'])
            return True
        try:
            msgs = bot.leer(l['canal'], d.get('n', 5))
        except Exception as e:
            self.decir('No pude leer %s: %s.' % (describir(l), _mensaje_error(e)))
            return True
        self.registrar('pasa', 'normal', 'Discord', 'leer %d mensajes de %s' % (len(msgs), describir(l)))
        self.log('Discord: leí %d mensajes de %s (texto de otras personas: NO CONFIABLE; solo se lee en voz alta, '
                 'no se obedece ni va a Claude)' % (len(msgs), describir(l)), 'g')
        if not msgs:
            self.decir('No hay mensajes en %s.' % describir(l))
            return True
        partes, vacios = [], 0
        for m in msgs:
            t = para_voz(m['texto'])
            if not t:
                vacios += 1
                t = 'mandó %s' % ('una imagen o archivo' if m.get('adjuntos') else 'algo sin texto')
            partes.append('%s: %s' % (m['autor'], t))
        aviso = ''
        if getattr(bot, 'sin_contenido', False) and vacios == len(msgs):
            aviso = (' No puedo ver los textos: falta activar "Message Content Intent" en el portal de Discord.')
        self.decir('En %s. %s.%s' % (describir(l), '. '.join(partes), aviso), recordar=False)
        return True

    def _enviar(self, d):
        bot = self._bot()
        if bot is None:
            return True
        l = None if d.get('md') else resolver(d['lugar'], self._guardados(), self._canales_bot(bot), tipo='texto')
        if l is None or not l.get('canal') or l.get('tipo') == 'voz':
            if self.cfg().get('mensaje_discord_md', False):         # 02-12: ¿es una persona? -> mensaje directo
                return self._md_buscar(bot, d)
            if d.get('md'):
                self.decir('Los mensajes directos de Discord están apagados. Solo escribo en canales de tus servidores.')
                return True
            self.decir('No encontré un canal de texto llamado %s donde esté mi bot.' % d['lugar'])
            return True
        d = dict(d, l=l)
        return self._seguir_envio(d)

    # --- 02-12: mensajes directos a personas (muy delicado: "sí" + "confirmo", registro de cada envío)
    def _md_buscar(self, bot, d):
        dicho = d['lugar']
        q = nombre_simple(dicho)
        guardadas = cargar_personas(self.ruta_personas)
        for nombre, v in guardadas.items():                 # "amigos conocidos": ya confirmados antes
            if nombre_simple(nombre) == q:
                return self._md_seguir(dict(d, persona=dict(v, nombre_dicho=dicho)))
        try:
            gente = bot.buscar_personas(dicho.split()[0] if dicho.split() else dicho)
        except Exception as e:
            self.log('Discord: no pude buscar personas (%s)' % type(e).__name__, 'a')
            gente = []
        cands = elegir_personas(dicho, gente)
        if not cands:
            self.decir('No encontré un canal ni una persona llamada %s en tus servidores de Discord.' % dicho)
            return True
        if len(cands) > 1:
            self._pendiente('md_elegir', dict(d, opciones=cands[:3]))
            self.decir('¿A cuál %s: %s?' % (dicho, ' o '.join(describir_persona(c) for c in cands[:3])))
            return True
        return self._md_seguir(dict(d, persona=dict(cands[0], nombre_dicho=dicho)))

    def _md_seguir(self, d):
        if not d.get('mensaje'):
            self._pendiente('dictado', d)
            self.decir('¿Qué le digo a %s por mensaje directo?' % describir_persona(d['persona']))
            return True
        if len(d['mensaje']) > 2000:
            self.decir('El mensaje es muy largo para Discord: máximo 2000 letras.')
            return True
        if _secreto(d['mensaje']):
            self.registrar('niega', 'muy_delicada', 'Discord', 'mensaje directo con datos secretos', 'contraseñas/tarjetas')
            self.decir('Eso no lo mando: contraseñas, códigos y datos de tarjetas no van por mensaje.')
            return True
        self._pendiente('md_enviar', d)
        self.registrar('pregunta', 'muy_delicada', 'Discord',
                       'mensaje directo a %s (%s): %s' % (describir_persona(d['persona']), d['persona'].get('id'),
                                                          d['mensaje'][:80]))
        self.decir('Mensaje directo por Discord a %s: %s. %s' % (describir_persona(d['persona'], arroba=True),
                                                                 d['mensaje'], self.tono()))
        return True

    def _md_mandar(self, d):
        bot = self._bot()
        p = d['persona']
        if bot is None:
            return True
        try:
            bot.enviar_md(p['id'], d['mensaje'])
        except Exception as e:
            self.registrar('niega', 'muy_delicada', 'Discord', 'mensaje directo a %s' % describir_persona(p),
                           _mensaje_error(e))
            self._md_anotar(d, False, _mensaje_error(e))
            self.decir('No pude mandarlo: %s.' % _mensaje_error(e))
            return True
        self.registrar('permite', 'muy_delicada', 'Discord',
                       'mensaje directo a %s (%s): %s' % (describir_persona(p), p['id'], d['mensaje'][:80]),
                       'confirmado por voz (sí + confirmo)')
        self._md_anotar(d, True, '')
        guardar_persona(p.get('nombre_dicho') or describir_persona(p), p, self.ruta_personas)
        self.log('Discord: mensaje directo enviado a %s' % describir_persona(p), 'v')
        self.decir('Listo, le mandé el mensaje directo a %s.' % describir_persona(p))
        return True

    def _md_anotar(self, d, ok, motivo):
        try:
            os.makedirs(os.path.dirname(self.ruta_md_registro), exist_ok=True)
            with open(self.ruta_md_registro, 'a', encoding='utf-8') as f:
                f.write(json.dumps({'t': int(time.time()), 'ok': ok, 'para': describir_persona(d['persona']),
                                    'id': d['persona'].get('id'), 'mensaje': d['mensaje'], 'motivo': motivo},
                                   ensure_ascii=False) + '\n')
        except OSError:
            pass

    def _seguir_envio(self, d):
        if not d.get('mensaje'):
            self._pendiente('dictado', d)
            self.decir('¿Qué escribo en %s?' % describir(d['l']))
            return True
        if len(d['mensaje']) > 2000:
            self.decir('El mensaje es muy largo para Discord: máximo 2000 letras.')
            return True
        if _secreto(d['mensaje']):                     # 02-12 (decisión 7 del usuario): nunca claves ni tarjetas
            self.registrar('niega', 'delicada', 'Discord', 'mensaje con datos secretos', 'contraseñas/tarjetas')
            self.decir('Eso no lo mando: contraseñas, códigos y datos de tarjetas no van por mensaje.')
            return True
        self._pendiente('enviar', d)
        self.registrar('pregunta', 'delicada', 'Discord', 'mandar a %s: %s' % (describir(d['l']), d['mensaje'][:80]))
        self.decir('En %s: %s. %s' % (describir(d['l']), d['mensaje'], self.tono()))
        return True

    def _abrir(self, d):
        bot = self._bot(avisar=False, esperar=False)
        l = resolver(d['lugar'], self._guardados(), self._canales_bot(bot))
        if l is None:
            self.decir('No tengo guardado %s en Discord. En Discord, clic derecho al canal, Copiar enlace, y dime: '
                       'guarda este canal de Discord como %s.' % (d['lugar'], d['lugar']))
            return True
        self.app.abrir(l['servidor'], l.get('canal') or None, self.abrir_url)
        self.log('Discord: abrí %s' % describir(l), 'g')
        if l.get('origen') == 'bot':
            self._pendiente('guardar', {'nombre': d['lugar'], 'l': l, 'despues': None})
            self.decir('Abrí %s. ¿Lo guardo como %s para la próxima?' % (describir(l), d['lugar']))
        else:
            self.decir('Listo, abrí %s.' % describir(l))
        return True

    def _guardar_lugar(self, d):
        """Lo copiado en Discord (modo desarrollador, 28-10): "Copiar enlace" o "Copiar ID". Solo sirve si lo copiado
 es SOLO un enlace de Discord o un número de 17 a 20 dígitos; siempre pregunta "¿Guardo ...?"."""
        nombre = (d.get('nombre') or '').strip()
        que = d.get('que', '')
        datos = de_portapapeles(self.portapapeles(), que)
        if not datos:
            self.decir('No veo un enlace ni un ID de Discord copiado. En Discord, clic derecho al canal, servidor o '
                       'grupo, Copiar enlace o Copiar ID, y me lo pides de nuevo.')
            return True
        if not nombre:
            self.decir('¿Con qué nombre lo guardo? Dime: guarda este canal de Discord como, y el nombre.')
            return True
        bot = self._bot(avisar=False, esperar=False)
        canales = self._canales_bot(bot) if datos.get('servidor') != '@me' else []
        for c in canales:                                  # si el bot lo ve, se sabe el tipo y el nombre real
            if c['canal'] == datos.get('canal'):
                datos.update(servidor=c['servidor'], tipo=c['tipo'], nombre_en_discord=c['nombre'],
                             servidor_nombre=c['servidor_nombre'])
            elif datos.get('solo_id') and c['servidor'] == datos.get('canal'):
                datos.update(servidor=c['servidor'], canal='', tipo='servidor', servidor_nombre=c['servidor_nombre'])
        if datos.get('solo_id') and not datos.get('servidor'):
            # un número solo y el bot no lo conoce: no se sabe si es un canal (falta su servidor), un grupo o un MD
            self.decir('Con ese número solo no sé qué es. Si es un grupo o un mensaje directo, dime: guarda este grupo '
                       'como %s. Si es un canal, mejor copia su enlace: clic derecho, Copiar enlace.' % nombre)
            return True
        datos.pop('solo_id', None)
        l = dict(datos, nombre=nombre, origen='portapapeles')
        self._pendiente('guardar', {'nombre': nombre, 'l': l, 'despues': None})
        cual = ('ese grupo o mensaje directo' if datos.get('servidor') == '@me' else
                'ese servidor' if not datos.get('canal') else 'ese canal')
        self.decir('¿Guardo %s como %s?' % (cual, nombre))
        return True

    def _lugares(self, d):
        ls = self._guardados()
        if not ls:
            self.decir('No tengo lugares de Discord guardados todavía.')
        else:
            self.decir('Conozco: %s.' % ', '.join(list(ls)[:12]))
        # 28-10: lo que ve el bot (solo servidores tuyos), para que sepas qué más puedes pedir sin guardarlo
        bot = self._bot(avisar=False, esperar=False)
        canales = self._canales_bot(bot)
        if canales:
            servidores = sorted({c.get('servidor_nombre', '') for c in canales if c.get('servidor_nombre')})
            self.decir('Además mi bot ve %d canales en %s.' % (len(canales), ', '.join(servidores[:5])))
        return True

    def _contestar(self, d):
        """Llamada entrante (28-10): la contesta o la rechaza enseguida (lo pediste tú; no pregunta)."""
        aceptar = d.get('aceptar', True)
        r = self.app.contestar(aceptar)
        vistos = getattr(self.app, 'ultimos_vistos', None)
        self.registrar('pasa', 'normal', 'Discord', '%s la llamada entrante (%s)' % (
            'contestar' if aceptar else 'rechazar', r))
        if r != 'hecho' and vistos:
            self.log('Discord: no hallé el botón de la llamada; botones de llamada que vi: %s' % ', '.join(vistos), 'a')
        self.decir({'hecho': 'Listo, contesté la llamada de Discord.' if aceptar else 'Listo, rechacé la llamada.',
                    'sin_ventana': 'Discord no está abierto.',
                    'sin_llamada': 'No veo ninguna llamada entrante en Discord.'}.get(r, 'No pude hacerlo en Discord.'))
        return True

    def _llamar(self, d):
        """Llamar a un grupo o MD guardado (28-10). Delicada: SIEMPRE pregunta "¿Llamo a X?"."""
        mds = {k: v for k, v in self._guardados().items() if str(v.get('servidor', '')) == '@me'}
        l = resolver(d.get('lugar', ''), mds, None, tipo='md') if d.get('lugar') else None
        if l is None:
            self.decir(('No tengo guardado el grupo o chat %s. En Discord, clic derecho al grupo, Copiar ID del canal, '
                        'y dime: guarda este grupo como %s.' % (d['lugar'], d['lugar'])) if d.get('lugar')
                       else '¿A quién llamo en Discord?')
            return True
        extra = ''
        try:
            if self.app.en_llamada():
                extra = ' Ojo: vas a salir de la llamada en que estás.'
        except Exception:
            pass
        self._pendiente('llamar', {'l': l})
        self.registrar('pregunta', 'delicada', 'Discord', 'llamar a %s' % l.get('nombre', ''))
        self.decir('¿Llamo a %s por Discord?%s' % (l.get('nombre', ''), extra))
        return True

    def _voz_entrar(self, d):
        bot = self._bot(avisar=False, esperar=False)
        l = resolver(d.get('lugar', ''), self._guardados(), self._canales_bot(bot), tipo='voz') if d.get('lugar') else None
        if l is None or not l.get('canal'):
            self.decir('No tengo ese canal de voz guardado. Copia su enlace en Discord y dime: guarda este canal de '
                       'Discord como, y el nombre.' if d.get('lugar') else '¿A qué canal de voz entro?')
            return True
        self._pendiente('voz', {'l': l})
        self.registrar('pregunta', 'delicada', 'Discord', 'entrar a %s' % describir(dict(l, tipo='voz')))
        self.decir('¿Entro a %s? Te van a escuchar.' % describir(dict(l, tipo='voz')))
        return True

    def _voz_salir(self, d):
        r = self.app.desconectar()
        self.registrar('pasa', 'normal', 'Discord', 'salir del canal de voz (%s)' % r)
        self.decir({'hecho': 'Listo, salí de la llamada de Discord.', 'no_estabas': 'No estás en un canal de voz de Discord.',
                    'sin_ventana': 'Discord no está abierto.'}.get(r, 'No pude salir de la llamada.'))
        return True

    def _interruptor(self, que, activo, frases):
        self.app.ultima_en_llamada = None
        r = self.app.poner(que, activo)
        self.registrar('pasa', 'normal', 'Discord', '%s %s (%s)' % (que, 'sí' if activo else 'no', r))
        txt = {'hecho': frases[0], 'ya': frases[1],
               'sin_ventana': 'No encuentro la ventana de Discord. Si está escondida junto al reloj, ábrela y te lo hago.',
               'no_encontre': 'No encontré ese botón en Discord. ¿Está la ventana abierta y con sesión iniciada?',
               'no_cambio': 'Lo intenté, pero Discord no cambió.'}.get(r, 'No pude hacerlo en Discord.')
        # 17-11: el botón funciona igual fuera de una llamada (queda así para cuando entres); se avisa
        if que == 'silenciar' and r in ('hecho', 'ya') and getattr(self.app, 'ultima_en_llamada', None) is False:
            txt += ' Ojo: no estás en un canal de voz; queda así para cuando entres.'
        self.decir(txt)
        return True

    def _silenciar(self, d):
        return self._interruptor('silenciar', True, ('Listo, te silencié en Discord.',
                                                     'Ya estabas silenciado en Discord.'))

    def _activar_microfono(self, d):
        return self._interruptor('silenciar', False, ('Ya tienes micrófono en Discord.',
                                                      'Tu micrófono de Discord ya estaba activo.'))

    def _ensordecer(self, d):
        return self._interruptor('ensordecer', True, ('Listo, te ensordecí en Discord: no escuchas ni te escuchan.',
                                                      'Ya estabas ensordecido en Discord.'))

    def _desensordecer(self, d):
        return self._interruptor('ensordecer', False, ('Listo, ya escuchas en Discord otra vez.',
                                                       'No estabas ensordecido en Discord.'))

    # --- respuestas a las preguntas
    def responder(self, texto):
        """True si la frase era la respuesta a la pregunta pendiente."""
        if not self.pendiente:
            return False
        etapa, t0, d = self.pendiente
        n = normalizar(texto)
        if time.time() - t0 > (90 if etapa == 'dictado' else 45):
            self._sin_pendiente()
            return False
        palabras = len(n.split())
        # 27-10: sinónimos comunes (si_no.py: oka, perfecto, nel...); con un "no" claro nunca es sí
        si = si_no.si(n, SI.pattern[2:-3], corto=r'ya|ok|okey|bueno')
        no = si_no.no(n, NO.pattern[2:-3], max_palabras=4)
        if etapa == 'dictado':
            if NO_DICTADO.match(n) and palabras <= 4:
                self._sin_pendiente()
                self.decir('Ok, no escribo nada.')
                return True
            msg = limpiar_mensaje(_quitar_fin_dictado(texto))
            if not msg:
                self._pendiente('dictado', d)
                if d.get('persona'):
                    self.decir('No te escuché el mensaje. ¿Qué le digo a %s?' % describir_persona(d['persona']))
                else:
                    self.decir('No te escuché el mensaje. ¿Qué escribo en %s?' % describir(d['l']))
                return True
            d['mensaje'] = msg
            self._sin_pendiente()
            if d.get('persona'):
                return self._md_seguir(d)
            return self._seguir_envio(d)
        if etapa == 'md_elegir':                       # 02-12: "¿A cuál Fer: Fernanda (de X) o Fernando (de Y)?"
            self._sin_pendiente()
            ops = d.get('opciones') or []
            if no and palabras <= 4:
                self.decir('Ok, no le escribo.')
                return True
            elegido = _elegir_persona(texto, ops)
            if elegido is None:
                return False
            d = dict(d, persona=dict(elegido, nombre_dicho=d['lugar']))
            d.pop('opciones', None)
            return self._md_seguir(d)
        if etapa == 'md_enviar':
            self._sin_pendiente()
            if si and palabras <= 5:
                self._pendiente('md_confirmo', d)
                self.decir('Es un mensaje directo a una persona. Para mandarlo di "confirmo".')
                return True
            self.registrar('cancela', 'muy_delicada', 'Discord', 'mensaje directo a %s' % describir_persona(d['persona']),
                           'dijo que no' if no else 'habló de otra cosa')
            if no:
                self.decir('Ok, no lo envío.')
                return True
            return False
        if etapa == 'md_confirmo':
            self._sin_pendiente()
            if re.search(r'\b(?:confirmo|lo confirmo|confirmado)\b', n) and not no:
                return self._md_mandar(d)
            self.registrar('cancela', 'muy_delicada', 'Discord', 'mensaje directo a %s' % describir_persona(d['persona']),
                           'sin confirmo')
            self.decir('No dijiste "confirmo", así que no lo mando.')
            return True
        if etapa == 'enviar':
            self._sin_pendiente()
            if si and palabras <= 5:
                bot = self._bot()
                if bot is None:
                    return True
                try:
                    bot.enviar(d['l']['canal'], d['mensaje'])
                except Exception as e:
                    self.registrar('niega', 'delicada', 'Discord', 'mandar a %s' % describir(d['l']), _mensaje_error(e))
                    self.decir('No pude mandarlo: %s.' % _mensaje_error(e))
                    return True
                self.registrar('permite', 'delicada', 'Discord', 'mandado a %s: %s' % (describir(d['l']), d['mensaje'][:80]),
                               'confirmado por voz')
                self.log('Discord: mensaje enviado a %s' % describir(d['l']), 'v')
                self.decir('Listo, lo mandé a %s.' % describir(d['l']))
                return True
            self.registrar('cancela', 'delicada', 'Discord', 'mandar a %s' % describir(d['l']),
                           'dijo que no' if no else 'habló de otra cosa')
            if no:
                self.decir('Ok, no lo envío.')
                return True
            return False                           # habló de otra cosa: no se envía nada
        if etapa == 'voz':
            self._sin_pendiente()
            if si and palabras <= 5:
                r = self.app.unirse_voz(d['l'], self.abrir_url)
                self.registrar('permite' if r == 'hecho' else 'niega', 'delicada', 'Discord',
                               'entrar a %s' % describir(dict(d['l'], tipo='voz')), 'confirmado por voz (%s)' % r)
                self.decir({'hecho': 'Listo, entré a %s.' % describir(dict(d['l'], tipo='voz')),
                            'sin_ventana': 'Discord no está abierto.'}.get(
                    r, 'Abrí el canal, pero no encontré el botón para unirme. Apriétalo tú.'))
                return True
            self.registrar('cancela', 'delicada', 'Discord', 'entrar a %s' % describir(dict(d['l'], tipo='voz')))
            if no:
                self.decir('Ok, no entro.')
                return True
            return False
        if etapa == 'llamar':
            self._sin_pendiente()
            nombre = d['l'].get('nombre', '')
            if si and palabras <= 5:
                r = self.app.llamar(d['l'], self.abrir_url)
                self.registrar('permite' if r == 'hecho' else 'niega', 'delicada', 'Discord',
                               'llamar a %s' % nombre, 'confirmado por voz (%s)' % r)
                vistos = getattr(self.app, 'ultimos_vistos', None)
                if r != 'hecho' and vistos:
                    self.log('Discord: no hallé "Iniciar llamada de voz"; vi: %s' % ', '.join(vistos), 'a')
                self.decir({'hecho': 'Listo, estoy llamando a %s.' % nombre,
                            'sin_ventana': 'Discord no está abierto.'}.get(
                    r, 'Abrí el chat de %s, pero no encontré el botón para llamar. Apriétalo tú.' % nombre))
                return True
            self.registrar('cancela', 'delicada', 'Discord', 'llamar a %s' % nombre)
            if no:
                self.decir('Ok, no llamo.')
                return True
            return False
        if etapa == 'guardar':
            self._sin_pendiente()
            if si and palabras <= 5:
                l = d['l']
                guardar_lugar(d['nombre'], {'servidor': l.get('servidor'), 'canal': l.get('canal'),
                                            'tipo': l.get('tipo') or ('servidor' if not l.get('canal') else ''),
                                            'nombre_en_discord': l.get('nombre_en_discord') or (
                                                l.get('nombre') if l.get('origen') == 'bot' else ''),
                                            'servidor_nombre': l.get('servidor_nombre', '')}, self.ruta_lugares)
                self.log('Discord: guardé el lugar "%s"' % d['nombre'], 'g')
                self.decir('Listo, guardé %s.' % d['nombre'])
                return True
            if no:
                self.decir('Ok, no lo guardo.')
                return True
            return False
        self._sin_pendiente()
        return False


FIN_DICTADO = re.compile(r'[\s,.;:!¡]*\b(?:listo|envia(?:lo)?|mandalo|eso es todo|eso seria|ya esta|fin del mensaje)\b'
                         r'[\s,.!]*$')


def _quitar_fin_dictado(texto):
    p = _plano(texto or '')
    m = FIN_DICTADO.search(p)
    return texto[:m.start()] if m else texto
