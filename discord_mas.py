"""Discord por voz, 2.ª parte (12-11; respaldos _antes_discordvoz2_20261112; historial "Discord por voz: canales y
encuesta"). Todo LOCAL (sin intérprete ni Claude), llamado desde claudia.py `_entender_y_hacer` ANTES de
discord_claude.entender:

- El BOT de Claude entra/sale de canales de voz por pedido hablado ("Claude, únete al canal X", "entra a la llamada de X",
 "vente a mi canal", "sal de la llamada"). Usa la VozDiscord de discord_voz.py (config "discord_voz"); si está
 apagada (config false) esas frases vuelven a lo de antes: entras TÚ con el botón Unirse (discord_claude 'voz_entrar').
 Nunca la enciende.
- Moverte a TI (tu cuenta) sigue por el camino de antes: "llévame al canal de voz X" / "muéveme al canal X" = discord_claude 'voz_entrar' (botón
 "Unirse" de la app por UI Automation, sin teclas ni mouse). Discord RPC local (puerto 6463 / pipe discord-ipc,
 SELECT_VOICE_CHANNEL con el scope rpc.voice.write) NO se usa: ver el historial.
- Idea 83: encuesta "¿quién juega hoy?" en el canal `discord_encuesta_canal` (poll nativo de Discord; si no se puede,
 mensaje con reacciones) y "¿quién se apuntó?". Publicar = delicado: siempre "¿La publico?".
Lo que escriben otras personas (nombres) es dato NO confiable: solo se lee en voz alta (recordar=False)."""
import datetime as dt
import json
import os
import re
import threading
import time

import si_no

try:
    import discord_claude as DM
except Exception:                       # pruebas sin discord.py: igual se entienden las frases
    DM = None

BASE = os.path.dirname(os.path.abspath(__file__))
ENCUESTAS = os.path.join(BASE, 'memoria', 'discord_encuestas.json')
OPCIONES = [('🎮', 'Yo juego'), ('🤔', 'Quizás, más tarde'), ('❌', 'Hoy no')]


def normalizar(t):
    if DM is not None:
        return DM.normalizar(t)
    import unicodedata
    t = unicodedata.normalize('NFKD', str(t or '').lower())
    t = ''.join(c for c in t if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s:]', ' ', t)).strip()


def _simple(t):
    return DM.nombre_simple(t) if DM is not None else normalizar(t)


# ------------------------------------------------------------------ frases
_PREFIJO = r'^(?:(?:oye|claude|claudia|ya|ahora|porfa|por favor|puedes|podrias|quiero que|necesito que)\s+)*'
_DC = r'\b(?:discord|discor|diskord|el dis)\b'
_LUGAR_VOZ = r'\b(?:canal|canales|llamada|call|chat de voz|voz|discord|discor)\b'
# el BOT entra (le hablas a Claude: "únete", "entra", "vente"); "llévame / úneme / conéctame" = TÚ (discord_claude)
_BOT_ENTRA = re.compile(_PREFIJO + r'(?:unete|entra|entres|metete|conectate|ven|vente|venga|anda|pasate|unirte|entrar)'
                        r'\s+(?:tu\s+)?(?:a|al|a la|en|en el|en la|para)\s+(?P<resto>.+)$')
_BOT_SALE = re.compile(_PREFIJO + r'(?:sal|salte|salir|vete|andate|anda te|desconectate|chao)\s+(?:tu\s+)?(?:de|del)\s+'
                       r'(?:la |el |mi |tu )?(?:llamada|canal|call|chat de voz|voz|discord|discor)\b(?P<resto>.*)$')
_MOVERME = re.compile(_PREFIJO + r'(?:mueveme|muevame|pasame|cambiame|mandame|traeme)\s+(?:a|al|a la)\s+(?P<resto>.+)$')
_ENCUESTA_RES = re.compile(r'\b(?:quien(?:es)? (?:se )?(?:apunto|apuntaron|anoto|anotaron|sumo|sumaron)|'
                           r'quien(?:es)? (?:voto|votaron|respondio|respondieron)|cuantos se (?:apuntaron|anotaron)|'
                           r'(?:como va|que dice|que dicen|resultados? de|lee(?:me)?) (?:la )?encuesta|'
                           r'(?:quien|quienes) (?:va|van) a jugar (?:al final|entonces))\b')
_ENCUESTA = re.compile(r'\b(?:pregunta(?:les|le)?|preguntale|haz|has|hazme|crea|arma|publica|lanza|manda|pon|haga)\b'
                       r'.*\b(?:encuesta|quien(?:es)? (?:juega|juegan|jugara|jugaran|va a jugar|van a jugar|se conecta|'
                       r'se conectan|se suma|se suman|se apunta|se apuntan))\b')
_NUM = {'una': 1, 'uno': 1, 'dos': 2, 'tres': 3, 'cuatro': 4, 'cinco': 5, 'seis': 6, 'siete': 7, 'ocho': 8,
        'nueve': 9, 'diez': 10, 'once': 11, 'doce': 12, 'veinte': 20, 'veintiuna': 21, 'veintiuno': 21,
        'veintidos': 22, 'veintitres': 23}


def _limpiar_lugar(resto):
    r = ' ' + (resto or '') + ' '
    r = re.sub(r'\s(?:de|del|en|en el|por)\s(?:el\s)?(?:discord|discor|diskord|dis)\s', ' ', r)
    r = re.sub(r'\s(?:discord|discor|diskord)\s', ' ', r)
    r = r.strip()
    r = re.sub(r'^(?:el |la |los |las )?(?:canal de voz|chat de voz|canal|llamada|call|voz)\b\s*', '', r)
    r = re.sub(r'^(?:de |del |llamad[oa] |que se llama |con )', '', r).strip()
    r = re.sub(r'\s+(?:porfa|por favor|ahora|ya)$', '', r).strip(' .,!?')
    return r


def hora_de(n):
    """'a las 21', 'a las 9 de la noche', 'a las nueve' -> (21, 0). None si no dice hora. Sin "de la mañana",
 una hora de 1 a 11 se toma como de la tarde/noche (es para jugar)."""
    m = re.search(r'\ba las (\d{1,2})(?:(?::| y | )(\d{2}))?\b', n)
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
    else:
        m = re.search(r'\ba las (' + '|'.join(sorted(_NUM, key=len, reverse=True)) + r')\b(?: y (media|cuarto))?', n)
        if not m:
            return None
        h, mi = _NUM[m.group(1)], {'media': 30, 'cuarto': 15}.get(m.group(2) or '', 0)
    if h > 23 or mi > 59:
        return None
    if 1 <= h <= 11 and not re.search(r'\bde la manana\b', n):
        h += 12
    return h, mi


def entender(texto):
    """(accion, datos) o None. Acciones: bot_entrar {lugar, mio}, bot_salir {}, mover_usuario {lugar},
 encuesta {hora, canal}, encuesta_resultados {}."""
    n = normalizar(texto)
    if not n:
        return None
    n = re.sub(r'^(?:(?:oye|claude|claudio|claudia)\s+)+', '', n)
    if re.search(r'\b(?:whats ?app|wsp|chat|mensaje|telegram|instagram|teams|zoom|meet)\b', n):
        return None
    if _ENCUESTA_RES.search(n) and (re.search(r'\bencuesta\b', n) or re.search(_DC, n) or
                                    re.search(r'\b(?:apunto|apuntaron|anoto|anotaron|van a jugar)\b', n)):
        return 'encuesta_resultados', {}
    if _ENCUESTA.search(n) and (re.search(_DC, n) or re.search(r'\bencuesta\b', n)) \
            and not re.search(r'\b(?:whatsapp|grupo de whats)\b', n):
        canal = None
        mc = re.search(r'\ben (?:el )?canal (?:de )?(?P<c>[\w-]+(?: [\w-]+)?)', n)
        if mc and not re.match(r'(?:de )?(?:voz|discord)\b', mc.group('c')):
            canal = re.sub(r'\s+(?:de|del|en|quien\w*|que|si)$', '', mc.group('c')).strip() or None
            if canal and re.match(r'^(?:quien|que|si)\b', canal):
                canal = None
        return 'encuesta', {'hora': hora_de(n), 'canal': canal}
    m = _BOT_SALE.match(n)
    if m and not re.search(r'\b(?:whats|zoom|meet|teams)\b', m.group('resto')):
        return 'bot_salir', {}
    m = _MOVERME.match(n)
    if m and re.search(_LUGAR_VOZ, m.group('resto')):
        return 'mover_usuario', {'lugar': _limpiar_lugar(m.group('resto'))}
    m = _BOT_ENTRA.match(n)
    if m:
        resto = m.group('resto').strip()
        if not re.search(_LUGAR_VOZ, resto):
            return None                    # "entra a YouTube", "ven a la pantalla 2": no es Discord
        if re.search(r'\b(?:pantalla|monitor|youtube|kick|twitch|pagina|brave)\b', resto):
            return None
        if re.match(r'^(?:mi|mis|donde (?:yo )?estoy|conmigo)\b', resto) or \
                re.match(r'^(?:el |la )?(?:canal|llamada|call|voz)(?: de voz)? (?:mio|mia|donde (?:yo )?estoy|'
                         r'en que estoy|en el que estoy)\b', resto):
            return 'bot_entrar', {'lugar': '', 'mio': True}
        lugar = _limpiar_lugar(resto)
        if lugar in ('', 'voz', 'de voz') or re.match(r'^(?:mi|mio|mia)\b', lugar):
            return 'bot_entrar', {'lugar': '', 'mio': True}
        return 'bot_entrar', {'lugar': lugar, 'mio': False}
    return None


# ------------------------------------------------------------------ elegir canales (sin Discord: se prueba solo)
def parecido(a, b):
    a, b = _simple(a), _simple(b)
    if not a or not b:
        return 0
    if a == b:
        return 100
    try:
        from rapidfuzz import fuzz
        s = fuzz.ratio(a, b)
    except Exception:
        import difflib
        s = difflib.SequenceMatcher(None, a, b).ratio() * 100
    if set(a.split()) <= set(b.split()):
        s = max(s, 90)                  # "cementerio" calza con "「👻」Cementerio Acuenta"
    return s


def elegir(nombres, lugar, minimo=80):
    """Índice del nombre que mejor calza con lo dicho (o None)."""
    mejor, puntaje = None, 0
    for i, nom in enumerate(nombres):
        s = parecido(lugar, nom)
        if s > puntaje:
            mejor, puntaje = i, s
    return mejor if puntaje >= minimo else None


async def _canales_voz(bot):
    import discord
    out = []
    for g in bot.client.guilds:
        if g.id not in bot.permitidos:                 # solo servidores del dueño
            continue
        for c in g.channels:
            if isinstance(c, (discord.VoiceChannel, discord.StageChannel)):
                out.append(c)
    return out


def _gente(c):
    return list((getattr(c, 'voice_states', None) or {}).keys())


def _nombre_miembro(g, uid):
    m = g.get_member(int(uid)) if g is not None else None
    if m is None:
        return []
    return [x for x in (getattr(m, 'display_name', ''), getattr(m, 'global_name', ''), getattr(m, 'name', '')) if x]


async def buscar_y_unir(bot, voz, lugar='', mio=False, guardados=None):
    """En el loop del bot. {'r': hecho|ya|no_estas|no_encontre|fallo, 'canal': nombre, 'nombres': [...]}"""
    canales = await _canales_voz(bot)
    duenos = set(int(d) for d in (bot.duenos or set()))
    yo = getattr(getattr(bot, 'client', None), 'user', None)
    if mio or not lugar:
        del_dueno = [c for c in canales if any(int(u) in duenos for u in _gente(c))]
        if not del_dueno:
            return {'r': 'no_estas'}
        c = del_dueno[0]
    else:
        c = None
        # 1) un canal de voz guardado con ese nombre (discord_lugares.json)
        for nombre, v in (guardados or {}).items():
            if v.get('tipo') == 'voz' and v.get('canal') and parecido(lugar, nombre) >= 90:
                c = next((x for x in canales if str(x.id) == str(v['canal'])), None)
                if c is not None:
                    break
        # 2) por el nombre del canal
        if c is None:
            i = elegir([x.name for x in canales], lugar)
            c = canales[i] if i is not None else None
        # 3) "la llamada de Fernote": el canal donde está esa persona
        if c is None:
            mejor, puntaje = None, 0
            for x in canales:
                for uid in _gente(x):
                    if yo is not None and int(uid) == yo.id:
                        continue
                    for nom in _nombre_miembro(x.guild, uid):
                        s = parecido(lugar, nom)
                        if s > puntaje:
                            mejor, puntaje = x, s
            c = mejor if puntaje >= 80 else None
        if c is None:
            return {'r': 'no_encontre', 'nombres': [x.name for x in canales][:6]}
    voz.bot = bot                     # sin esto recibir() no sabe quién es el dueño (no hubo evento de voz aún)
    if voz.conectada() and voz.vc.channel is not None and voz.vc.channel.id == c.id:
        return {'r': 'ya', 'canal': c.name}
    ok = await voz.unirse(c, 'me lo pediste por voz')
    return {'r': 'hecho' if ok else 'fallo', 'canal': c.name}


# ------------------------------------------------------------------ encuesta (idea 83)
def pregunta_encuesta(hora=None):
    return '¿Quién juega hoy%s?' % (' a las %d:%02d' % hora if hora else '')


def horas_encuesta(hora=None, defecto=6, ahora=None):
    """Duración del poll (Discord: 1 a 768 h): hasta 1 h después de la hora dicha (máx. 24), o `defecto`."""
    if not hora:
        try:
            return max(1, min(24, int(defecto)))
        except (TypeError, ValueError):
            return 6
    ahora = ahora or dt.datetime.now()
    fin = ahora.replace(hour=hora[0], minute=hora[1], second=0, microsecond=0)
    if fin < ahora - dt.timedelta(hours=1):
        fin += dt.timedelta(days=1)
    h = int(((fin - ahora).total_seconds() + 3599) // 3600) + 1
    return max(1, min(24, h))


async def publicar(bot, canal_id, pregunta, horas, opciones=None):
    """En el loop del bot. Poll nativo; si Discord no lo deja (permiso "Enviar encuestas"), mensaje + reacciones."""
    import discord
    opciones = opciones or OPCIONES
    ch = bot._canal_permitido(bot.client.get_channel(int(canal_id)) or await bot.client.fetch_channel(int(canal_id)))
    nada = discord.AllowedMentions.none()
    try:
        poll = discord.Poll(question=pregunta[:300], duration=dt.timedelta(hours=int(horas)))
        for e, t in opciones:
            poll.add_answer(text=t[:55], emoji=e)
        m = await ch.send(poll=poll, allowed_mentions=nada)
        return {'id': str(m.id), 'tipo': 'poll'}
    except (discord.Forbidden, discord.HTTPException, TypeError, AttributeError) as e:
        if isinstance(e, discord.Forbidden) and getattr(e, 'code', 0) != 50013:
            raise
        texto = '**%s**\n%s' % (pregunta, '\n'.join('%s %s' % (e2, t) for e2, t in opciones))
        m = await ch.send(texto, allowed_mentions=nada)
        for e2, _t in opciones:
            try:
                await m.add_reaction(e2)
            except Exception:
                pass
        return {'id': str(m.id), 'tipo': 'reacciones'}


async def leer(bot, canal_id, msg_id, tipo='poll', opciones=None):
    """En el loop del bot. [{'opcion', 'n', 'quienes'}] + cerrada."""
    opciones = opciones or OPCIONES
    ch = bot._canal_permitido(bot.client.get_channel(int(canal_id)) or await bot.client.fetch_channel(int(canal_id)))
    m = await ch.fetch_message(int(msg_id))
    yo = getattr(getattr(bot, 'client', None), 'user', None)
    res = []
    poll = getattr(m, 'poll', None)
    if poll is not None:
        for a in poll.answers:
            quienes = []
            if a.vote_count:
                try:
                    quienes = [getattr(u, 'display_name', '') or getattr(u, 'name', '')
                               async for u in a.voters(limit=25)]
                except Exception:
                    quienes = []
            res.append({'opcion': a.text, 'n': int(a.vote_count or 0), 'quienes': quienes})
        return {'res': res, 'cerrada': bool(poll.is_finalized()), 'tipo': 'poll'}
    textos = dict(opciones)
    for r in m.reactions:
        e = str(r.emoji)
        if e not in textos:
            continue
        quienes = []
        try:
            quienes = [getattr(u, 'display_name', '') or u.name async for u in r.users(limit=30)
                       if not getattr(u, 'bot', False) and (yo is None or u.id != yo.id)]
        except Exception:
            pass
        res.append({'opcion': textos[e], 'n': len(quienes), 'quienes': quienes})
    return {'res': res, 'cerrada': False, 'tipo': 'reacciones'}


def frase_resultados(r, con_nombres=True):
    """Lo que Claude dice de la encuesta. Los nombres son de otras personas: solo se leen."""
    if not r or not r.get('res'):
        return 'Nadie ha respondido la encuesta todavía.'
    partes, total = [], 0
    for x in r['res']:
        total += x['n']
        if not x['n']:
            continue
        txt = '%s: %d' % (x['opcion'], x['n'])
        if con_nombres and x.get('quienes'):
            nombres = [para_voz(q) for q in x['quienes'][:8] if q]
            txt += ' (%s)' % _lista(nombres)
        partes.append(txt)
    if not total:
        return 'Nadie ha respondido la encuesta todavía.'
    fin = ' La encuesta ya cerró.' if r.get('cerrada') else ''
    return 'En la encuesta. %s.%s' % ('. '.join(partes), fin)


def para_voz(t):
    if DM is not None:
        return DM.para_voz(t, 40)
    return re.sub(r'[^\w\s.-]', '', str(t or ''))[:40]


def _lista(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' y ' + xs[-1] if xs else ''


def cargar_encuestas(ruta=None):
    try:
        with open(ruta or ENCUESTAS, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def guardar_encuesta(datos, ruta=None):
    ruta = ruta or ENCUESTAS
    d = cargar_encuestas(ruta)
    d['ultima'] = datos
    hist = d.get('historial') or []
    hist.append(datos)
    d['historial'] = hist[-20:]
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    tmp = ruta + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, ruta)


# ------------------------------------------------------------------ el asistente (lo usa claudia.py)
APAGADA = ('Para entrar con mi bot a un canal de voz necesito la voz de Discord encendida, y ahora está apagada. '
           'Para encenderla: en config punto json pon discord_voz en true, dale a mi bot los permisos Conectar y Hablar '
           '(los pasos están en informes, discord voz pasos) y reinicia Claudia. Yo no la enciendo sola. '
           'Si quieres entrar tú, dime: muéveme al canal, y el nombre.')
NO_LISTA = ('Mi voz de Discord está encendida, pero todavía no está lista: revisa que mi bot esté conectado y tenga los '
            'permisos Conectar y Hablar. Si quieres entrar tú, dime: llévame al canal de voz, y el nombre.')
MOVERTE = ('Mover tu cuenta de Discord por dentro no puedo: Discord solo deja eso a apps aprobadas por ellos. '
           'Lo que sí hago es apretar el botón Unirse en tu Discord.')


class AsistenteMas:
    """Frases de discord_mas.entender y sus preguntas ("¿La publico?", "¿En qué canal?"). Lo de afuera se pasa
 como funciones: así las pruebas usan un bot, una voz y una configuración falsos."""

    def __init__(self, decir, log=None, cfg=None, guardar_config=None, al_pendiente=None, confirmar=None,
                 registrar=None, bot=None, voz=None, correr=None, entrar_usuario=None, salir_usuario=None,
                 transmitiendo=None, ruta_encuestas=None, guardados=None):
        self.decir = decir
        self.log = log or (lambda *a, **k: None)
        self.cfg = cfg if cfg is not None else (lambda: {})
        self.guardar_config = guardar_config or (lambda **k: None)
        self.al_pendiente = al_pendiente or (lambda etapa: None)
        self.confirmar = confirmar or (lambda: None)
        self.registrar = registrar or (lambda *a, **k: None)
        self._bot_fijo = bot
        self._voz_fija = voz
        self._correr_fijo = correr                    # pruebas: correr(coro) sin loop de verdad
        self.entrar_usuario = entrar_usuario          # discord_claude 'voz_entrar' (botón Unirse por UIA)
        self.salir_usuario = salir_usuario            # discord_claude 'voz_salir' (botón Desconectar por UIA)
        self.transmitiendo = transmitiendo or (lambda: False)
        self.ruta_encuestas = ruta_encuestas
        self._guardados = guardados
        self.pendiente = None                         # (etapa, t, datos)

    # --- utilidades
    def _bot(self, avisar=True):
        if self._bot_fijo is not None:
            b, estado = self._bot_fijo, getattr(self._bot_fijo, 'estado', 'listo')
        elif DM is None:
            b, estado = None, 'sin_libreria'
        else:
            b, estado = DM.obtener_bot(self.cfg(), self.log)
            if b is not None and estado == 'conectando':
                b.esperar_listo(8.0)
                estado = b.estado
        if b is not None and estado == 'listo':
            return b
        if avisar:
            ayuda = getattr(DM, 'AYUDA_BOT', {}) if DM is not None else {}
            self.decir(ayuda.get(estado, ayuda.get('error', 'Mi bot de Discord no está conectado.')))
        return None

    def _voz(self):
        if self._voz_fija is not None:
            return self._voz_fija if self._voz_fija.activa() else None
        try:
            import discord_voz
            v = discord_voz.voz_actual()
            return v if v is not None and v.activa() else None
        except Exception:
            return None

    def _correr(self, bot, coro, timeout=30.0):
        if self._correr_fijo is not None:
            return self._correr_fijo(coro)
        return bot._correr(coro, timeout)

    def _lugares(self):
        if self._guardados is not None:
            return self._guardados
        try:
            return DM.cargar_lugares() if DM is not None else {}
        except Exception:
            return {}

    def _pendiente(self, etapa, datos):
        self.pendiente = (etapa, time.time(), datos)
        self.al_pendiente(etapa)
        if etapa == 'publicar':
            self.confirmar()

    def _sin_pendiente(self):
        self.pendiente = None
        self.al_pendiente(None)

    def atender(self, accion, datos):
        self._sin_pendiente()
        try:
            return getattr(self, '_' + accion)(datos)
        except Exception as e:
            self.log('Discord: falló %s (%s: %s)' % (accion, type(e).__name__, str(e)[:100]), 'r')
            self.decir('Algo falló con Discord.')
            return True

    # --- canales de voz con el bot
    def _bot_entrar(self, d):
        # 12-11 (revisión final): con discord_voz APAGADO "únete a la llamada / al canal X / entra a la llamada de X"
        # vuelve a lo de antes: entras TÚ con el botón Unirse (discord_claude 'voz_entrar', UI Automation)
        if not self.cfg().get('discord_voz', False) and self.entrar_usuario is not None:
            self.log('Discord: discord_voz apagado -> entras tú (botón Unirse)', 'g')
            return self.entrar_usuario(d.get('lugar', '') or '')
        v = self._voz()
        if v is None and self.cfg().get('discord_voz', False):
            self.registrar('niega', 'normal', 'Discord', 'bot a un canal de voz', 'voz de Discord no lista')
            self.decir(NO_LISTA)
            return True
        if v is None:
            self.registrar('niega', 'normal', 'Discord', 'bot a un canal de voz', 'discord_voz apagado')
            self.decir(APAGADA)
            return True
        bot = self._bot()
        if bot is None:
            return True
        r = self._correr(bot, buscar_y_unir(bot, v, d.get('lugar', ''), d.get('mio', False), self._lugares()))
        que = r.get('r')
        self.registrar('pasa' if que in ('hecho', 'ya') else 'niega', 'normal', 'Discord',
                       'bot entra a un canal de voz (%s)' % (r.get('canal') or d.get('lugar') or 'tu canal'), que)
        if que == 'hecho':
            self.log('Discord voz: entré por voz a "%s".' % r.get('canal'), 'g')
            # al_cambio de claudia ya dice "Aquí estoy, te escucho." (y la voz pasa al canal)
            return True
        if que == 'ya':
            self.decir('Ya estoy en %s.' % para_voz(r.get('canal')))
        elif que == 'no_estas':
            self.decir('No te veo en ningún canal de voz de tus servidores. Entra tú primero, o dime a qué canal '
                       'entro: únete al canal, y el nombre.')
        elif que == 'no_encontre':
            nombres = [para_voz(x) for x in r.get('nombres') or []]
            self.decir('No encontré el canal de voz %s.%s' % (
                d.get('lugar', ''), (' Veo: %s.' % _lista(nombres)) if nombres else ''))
        else:
            pass                    # VozDiscord.unirse ya avisó (permisos o error)
        return True

    def _bot_salir(self, d):
        v = self._voz()
        if v is not None and v.conectada():
            canal = v.canal_nombre
            v.salir_desde_hilo('me lo pediste por voz')
            self.registrar('pasa', 'normal', 'Discord', 'bot sale del canal de voz %s' % canal)
            self.decir('Listo, salí de %s.' % (para_voz(canal) or 'la llamada'))
            return True
        if self.salir_usuario is not None:          # el bot no está: "sal de la llamada" = TÚ (como antes)
            return self.salir_usuario()
        self.decir('No estoy en ningún canal de voz.')
        return True

    def _mover_usuario(self, d):
        if self.entrar_usuario is not None and d.get('lugar'):
            return self.entrar_usuario(d['lugar'])
        self.decir(MOVERTE + ' Dime: muéveme al canal, y el nombre.')
        return True

    # --- encuesta
    def _canal_encuesta(self, bot, nombre=None):
        """dict de discord_claude.resolver (canal de texto) o None."""
        canales = []
        try:
            canales = bot.canales()
        except Exception as e:
            self.log('Discord: no pude ver los canales (%s)' % type(e).__name__, 'a')
        guardado = str(self.cfg().get('discord_encuesta_canal', '') or '').strip()
        if nombre is None and guardado:
            if guardado.isdigit():
                for c in canales:
                    if c.get('canal') == guardado:
                        return c
                return {'canal': guardado, 'nombre': self.cfg().get('discord_encuesta_canal_nombre', '') or 'tu canal',
                        'tipo': 'texto', 'servidor': '', 'servidor_nombre': ''}
            nombre = guardado
        if not nombre or DM is None:
            return None
        l = DM.resolver(nombre, self._lugares(), canales, tipo='texto')
        return l if l is not None and l.get('canal') and l.get('tipo') != 'voz' else None

    def _encuesta(self, d):
        bot = self._bot()
        if bot is None:
            return True
        hora = d.get('hora')
        datos = {'hora': hora, 'pregunta': pregunta_encuesta(hora),
                 'horas': horas_encuesta(hora, self.cfg().get('discord_encuesta_horas', 6))}
        l = self._canal_encuesta(bot, d.get('canal'))
        if l is None:
            if d.get('canal'):
                self.decir('No encontré un canal de texto llamado %s donde esté mi bot.' % d['canal'])
                return True
            self._pendiente('canal', datos)
            self.decir('¿En qué canal de Discord publico la encuesta? Dime el nombre del canal.')
            return True
        return self._preguntar_publicar(dict(datos, l=l))

    def _preguntar_publicar(self, datos):
        l = datos['l']
        donde = DM.describir(l) if DM is not None else l.get('nombre', '')
        self._pendiente('publicar', datos)
        self.registrar('pregunta', 'delicada', 'Discord', 'publicar encuesta en %s: %s' % (donde, datos['pregunta']))
        self.decir('En %s publico la encuesta: %s Opciones: %s. ¿La publico?' % (
            donde, datos['pregunta'], _lista([t for _e, t in OPCIONES])))
        return True

    def _encuesta_resultados(self, d):
        u = cargar_encuestas(self.ruta_encuestas).get('ultima')
        if not u:
            self.decir('No he publicado ninguna encuesta en Discord todavía.')
            return True
        bot = self._bot()
        if bot is None:
            return True
        try:
            r = self._correr(bot, leer(bot, u['canal'], u['id'], u.get('tipo', 'poll')))
        except Exception as e:
            self.decir('No pude leer la encuesta: %s.' % (DM._mensaje_error(e) if DM is not None else 'error'))
            return True
        nombres = not self.transmitiendo()
        self.registrar('pasa', 'normal', 'Discord', 'leer resultados de la encuesta')
        self.log('Discord: leí la encuesta (nombres de otras personas: NO CONFIABLES, solo se leen)', 'g')
        self.decir(frase_resultados(r, con_nombres=nombres), recordar=False)
        return True

    def resultados_luego(self, segundos, puede_hablar=None):
        """"Al rato": Claude cuenta quién se apuntó (una vez). Desde claudia tras publicar."""
        def correr():
            if puede_hablar is not None and not puede_hablar():
                self.log('Discord: no conté la encuesta (ocupada o transmitiendo).', 'g')
                return
            self._encuesta_resultados({})
        t = threading.Timer(max(30, segundos), correr)
        t.daemon = True
        t.start()
        return t

    # --- respuestas
    def responder(self, texto):
        if not self.pendiente:
            return False
        etapa, t0, d = self.pendiente
        if time.time() - t0 > (60 if etapa == 'canal' else 45):
            self._sin_pendiente()
            return False
        n = normalizar(texto)
        palabras = len(n.split())
        si = si_no.si(n, r'si|sip|dale|publicala|publicalo|mandala|hazlo|confirmo|claro|de una|por favor|porfa|obvio|'
                         r'correcto', corto=r'ya|ok|okey|bueno')
        no = si_no.no(n, r'no|nop|mejor no|cancela|cancelala|dejalo|olvidalo|nada|no importa|no la publiques',
                      max_palabras=4)
        if etapa == 'canal':
            self._sin_pendiente()
            if no:
                self.decir('Ok, no publico nada.')
                return True
            bot = self._bot()
            if bot is None:
                return True
            nombre = re.sub(r'^(?:en |el |al |a )?(?:el )?(?:canal )?(?:de )?', '', n).strip()
            l = self._canal_encuesta(bot, nombre)
            if l is None:
                if palabras > 5:
                    return False                      # habló de otra cosa
                self.decir('No encontré un canal de texto llamado %s. Pídeme la encuesta de nuevo.' % nombre)
                return True
            self.guardar_config(discord_encuesta_canal=str(l['canal']),
                                discord_encuesta_canal_nombre=l.get('nombre_en_discord') or l.get('nombre', ''))
            self.log('Discord: canal de la encuesta guardado (%s).' % l.get('nombre', ''), 'g')
            return self._preguntar_publicar(dict(d, l=l))
        if etapa == 'publicar':
            self._sin_pendiente()
            donde = DM.describir(d['l']) if DM is not None else d['l'].get('nombre', '')
            if si and palabras <= 5:
                bot = self._bot()
                if bot is None:
                    return True
                try:
                    r = self._correr(bot, publicar(bot, d['l']['canal'], d['pregunta'], d['horas']))
                except Exception as e:
                    msg = DM._mensaje_error(e) if DM is not None else 'error'
                    self.registrar('niega', 'delicada', 'Discord', 'publicar encuesta en %s' % donde, msg)
                    self.decir('No pude publicarla: %s.' % msg)
                    return True
                guardar_encuesta({'canal': str(d['l']['canal']), 'id': r['id'], 'tipo': r['tipo'],
                                  'pregunta': d['pregunta'], 't': time.time(), 'horas': d['horas'],
                                  'hora': list(d['hora']) if d.get('hora') else None}, self.ruta_encuestas)
                self.registrar('permite', 'delicada', 'Discord', 'encuesta publicada en %s (%s)' % (donde, r['tipo']),
                               'confirmado por voz')
                self.log('Discord: encuesta publicada en %s (%s)' % (donde, r['tipo']), 'v')
                self.decir('Listo, la publiqué en %s. Cuando quieras, pregúntame: ¿quién se apuntó?' % donde)
                aviso = self.cfg().get('discord_encuesta_aviso_min', 60)
                if aviso and self._correr_fijo is None:
                    try:
                        seg = float(aviso) * 60
                        if d.get('hora'):        # 15 min antes de la hora dicha, si eso es antes
                            ahora = dt.datetime.now()
                            fin = ahora.replace(hour=d['hora'][0], minute=d['hora'][1], second=0, microsecond=0)
                            antes = (fin - ahora).total_seconds() - 900
                            if 60 < antes < seg:
                                seg = antes
                        self.resultados_luego(seg, getattr(self, 'puede_hablar', None))
                    except (TypeError, ValueError):
                        pass
                return True
            self.registrar('cancela', 'delicada', 'Discord', 'publicar encuesta en %s' % donde,
                           'dijo que no' if no else 'habló de otra cosa')
            if no:
                self.decir('Ok, no la publico.')
                return True
            return False
        self._sin_pendiente()
        return False
