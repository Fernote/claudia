"""Claude en un canal de voz de Discord (11-11-2026, idea 13 de informes\\ideas_github_asistentes_20261111.md; idea
tomada de AIRI, MIT: solo la idea, el código es propio).

Qué hace (config "discord_voz", apagado por defecto):
- El bot de Discord que ya existe (discord_claude.BotDiscord) entra al canal de voz donde está el DUEÑO cuando él se lo
 pide escribiendo "Claude ven" (o "Claude únete") en un canal de texto de su servidor, o sola al entrar él a un canal
 de voz si "discord_voz_unirse" = "al_entrar".
- Escucha SOLO al dueño (mismo ID que "Solo el dueño": application_info + "discord_mi_id"); el audio de los demás
 se bota sin decodificar.
- Corta lo que dice por silencios (OyenteDueno), lo pasa al Whisper de Claudia (callback transcribir) y lo encargo
 como un turno "a distancia" (igual que la app del celular: guardia más estricto, lo muy delicado = "Eso hazlo
 desde el PC"). Si hay más personas en el canal, solo atiende lo que empieza con "Claude" ("discord_voz_pedir_nombre"
 "auto").
- Lo que Claude dice (la misma voz del PC: edge-tts + RVC o VOICEVOX) se reproduce en el canal (decir_audio).
- Se va sola tras "discord_voz_inactivo_min" (10) minutos sin que el dueño hable, si él se va del canal, si él escribe
 "Claude vete" o si le dice "Claude, sal del canal".

Audio de Discord: discord-ext-voice-recv (recibir) + PyNaCl + davey (cifrado de extremo a extremo DAVE: los paquetes
del dueño se descifran aquí con la sesión DAVE de discord.py antes de decodificar el Opus) + la libopus que trae
discord.py. Para hablar no hace falta ffmpeg: el audio de Claude se convierte a PCM 48 kHz con PyAV (av).
Este archivo nunca lee la llave del bot (eso lo hace solo discord_claude.leer_token).
"""
import io
import queue
import re
import threading
import time
import unicodedata

try:
    import numpy as np
except Exception:          # pragma: no cover
    np = None

TASA_DISCORD = 48000            # Discord manda y recibe PCM 48 kHz estéreo de 16 bits
TASA_WHISPER = 16000
SILENCIO_OPUS = b'\xf8\xff\xfe'
MARCA_DAVE = b'\xfa\xfa'        # los cuadros cifrados con DAVE terminan con esta marca


def _plano(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return re.sub(r'\s+', ' ', re.sub(r'[^\w\s]', ' ', t)).strip()


_NOMBRE = r'(?:claude|miko|claudia)'
# comandos de texto del dueño en un canal de texto de SU servidor (siempre con "Claude" al comienzo o mencionando al bot)
_VEN = re.compile(r'^(?:ven|venga|unete|entra|conectate|metete)(?: (?:aqui|aca|al canal|a mi canal|a la llamada|'
                  r'al canal de voz|a(?:l)? voz|a la voz|conmigo))?(?: por favor)?$')
_VETE = re.compile(r'^(?:vete|sal|salte|salir|desconectate|chao|adios|anda te|andate)(?: (?:del canal|de la llamada|'
                   r'de la voz|del canal de voz|de aqui|ya))?(?: por favor)?$')
# por voz dentro del canal: "Claude, sal del canal" / "Claude, vete de la llamada" (más estricto: debe nombrar el canal)
_VETE_VOZ = re.compile(r'^(?:' + _NOMBRE + r' )?(?:sal|salte|vete|desconectate|anda te|andate) '
                       r'(?:del canal|de la llamada|del canal de voz|de discord)(?: por favor)?$')


def comando_texto(texto, mencion=False):
    """'ven' | 'vete' | None para un mensaje del dueño. Exige "Claude" al comienzo (o una mención al bot)."""
    n = _plano(texto)
    m = re.match(_NOMBRE + r'\b ?', n)
    if m:
        n = n[m.end():].strip()
    elif not mencion:
        return None
    if _VEN.match(n):
        return 'ven'
    if _VETE.match(n):
        return 'vete'
    return None


def es_salir_por_voz(texto):
    return bool(_VETE_VOZ.match(_plano(texto)))


# ------------------------------------------------------------------ cortar lo que dice el dueño (sin Discord)
class OyenteDueno:
    """Junta el PCM del dueño (48 kHz estéreo int16) y lo corta en frases por silencio.
 - Fin de frase: "silencio_s" sin voz (por energía) o sin paquetes (Discord deja de mandar cuando él calla).
 - Se descarta si tuvo menos de "min_voz_s" de voz (toses, clics).
 - Corte forzado a los "max_s" segundos."""

    def __init__(self, silencio_s=0.9, umbral_rms=250, min_voz_s=0.35, max_s=30.0):
        self.silencio_s = float(silencio_s)
        self.umbral = float(umbral_rms)
        self.min_voz_s = float(min_voz_s)
        self.max_s = float(max_s)
        self._lock = threading.Lock()
        self._trozos = []
        self._voz_s = 0.0
        self._dur_s = 0.0
        self._t_voz = 0.0               # última vez que hubo voz
        self._t_ini = 0.0

    def agregar(self, pcm, ahora=None):
        """pcm = bytes int16 estéreo 48 kHz (un cuadro de 20 ms, normalmente). Devuelve una frase si se cortó por
 largo máximo; si no, None."""
        if np is None or not pcm:
            return None
        ahora = time.monotonic() if ahora is None else ahora
        x = np.frombuffer(pcm, dtype=np.int16)
        dur = len(x) / 2.0 / TASA_DISCORD
        rms = float(np.sqrt(np.mean(x.astype(np.float32) ** 2))) if len(x) else 0.0
        with self._lock:
            if rms >= self.umbral:
                if not self._trozos:
                    self._t_ini = ahora
                self._voz_s += dur
                self._t_voz = ahora
            if self._trozos or rms >= self.umbral:
                self._trozos.append(pcm)
                self._dur_s += dur
            if self._dur_s >= self.max_s:
                return self._cerrar()
        return None

    def revisar(self, ahora=None):
        """Llamar seguido (cada ~100 ms): devuelve la frase terminada (float32 16 kHz mono) o None."""
        ahora = time.monotonic() if ahora is None else ahora
        with self._lock:
            if self._trozos and ahora - self._t_voz >= self.silencio_s:
                return self._cerrar()
        return None

    def descartar(self):
        with self._lock:
            self._trozos, self._voz_s, self._dur_s = [], 0.0, 0.0

    def _cerrar(self):
        trozos, voz = self._trozos, self._voz_s
        self._trozos, self._voz_s, self._dur_s = [], 0.0, 0.0
        if voz < self.min_voz_s:
            return None
        return a_whisper(b''.join(trozos))


def a_whisper(pcm48_estereo):
    """PCM int16 estéreo 48 kHz -> float32 mono 16 kHz (lo que usa faster-whisper)."""
    x = np.frombuffer(pcm48_estereo, dtype=np.int16).astype(np.float32) / 32768.0
    if len(x) % 2:
        x = x[:-1]
    mono = x.reshape(-1, 2).mean(axis=1)
    try:
        from scipy.signal import resample_poly
        y = resample_poly(mono, 1, 3)
    except Exception:
        y = mono[: len(mono) // 3 * 3].reshape(-1, 3).mean(axis=1)
    return np.ascontiguousarray(y, dtype=np.float32)


def audio_a_pcm48(datos):
    """Archivo de audio (bytes de un wav/mp3/ogg) -> PCM int16 estéreo 48 kHz para Discord (PyAV, sin ffmpeg)."""
    import av
    salida = io.BytesIO()
    with av.open(io.BytesIO(datos)) as cont:
        flujo = next(s for s in cont.streams if s.type == 'audio')
        rs = av.AudioResampler(format='s16', layout='stereo', rate=TASA_DISCORD)
        for cuadro in cont.decode(flujo):
            for r in rs.resample(cuadro):
                salida.write(bytes(r.planes[0])[: r.samples * 4])
        for r in rs.resample(None):
            salida.write(bytes(r.planes[0])[: r.samples * 4])
    return salida.getvalue()


def davey_disponible():
    """02-12: ¿discord.py pudo cargar davey (cifrado DAVE, obligatorio en las llamadas de Discord desde marzo 2026)?
 Si el Control inteligente de aplicaciones de Windows bloquea davey.cp312-win_amd64.pyd (sin firma; pasó del
 28-11 20:18 al 29-11 03:00), discord.py lo toma como "no instalado": el bot de texto sigue igual y solo
 falla entrar a la voz. Solo lee lo que discord.py ya intentó al importarse (no carga nada nuevo)."""
    try:
        from discord import voice_state
        return bool(getattr(voice_state, 'has_dave', False))
    except Exception:
        return False


def descifrar_dave(conexion, user_id, opus):
    """Quita la capa DAVE (extremo a extremo) de un cuadro Opus. None = no se pudo (se bota el cuadro)."""
    if not opus or opus == SILENCIO_OPUS:
        return opus
    sesion = getattr(conexion, 'dave_session', None)
    version = getattr(conexion, 'dave_protocol_version', 0)
    if not opus.endswith(MARCA_DAVE):
        return opus                     # sin cifrado de extremo a extremo (o en transición)
    if not version or sesion is None:
        return None
    try:
        import davey
        return bytes(sesion.decrypt(int(user_id), davey.MediaType.audio, bytes(opus)))
    except Exception:
        return None


# ------------------------------------------------------------------ la parte que usa Discord
class VozDiscord:
    """Une al bot con los canales de voz. Se crea en claudia.py (main) y discord_claude.BotDiscord la usa si existe
 (poner_voz). Los callbacks son de Claudia:
 transcribir(audio_f32_16k, con_nombre) -> texto ('' = nada que hacer)
 entregar(texto) -> turno de Claudia (TextoDiscord)
 al_cambio(dentro, canal_nombre, motivo)
 avisar(texto) -> Claude lo dice (en el PC)"""

    def __init__(self, cfg, log=None, transcribir=None, entregar=None, al_cambio=None, avisar=None):
        self.cfg = cfg
        self.log = log or (lambda *a, **k: None)
        self.transcribir = transcribir or (lambda a, n: '')
        self.entregar = entregar or (lambda t: None)
        self.al_cambio = al_cambio or (lambda *a: None)
        self.avisar = avisar or (lambda t: None)
        self.bot = None                 # BotDiscord
        self.vc = None                  # VoiceRecvClient conectado
        self.canal_nombre = ''
        self.ultimo_habla = 0.0
        self.hablando_hasta = 0.0       # mientras Claude suena en el canal (y un poco más) no se escucha (eco)
        self.oyente = OyenteDueno(cfg.get('discord_voz_silencio_s', 0.9), cfg.get('discord_voz_umbral', 250))
        self._salida = queue.Queue()
        self._hilos = False
        self._decoders = {}
        self._lock = threading.Lock()

    # --- ajustes
    def activa(self):
        return bool(self.cfg.get('discord_voz', False))

    def modo_unirse(self):
        return str(self.cfg.get('discord_voz_unirse', 'pedido') or 'pedido')

    def inactivo_s(self):
        try:
            return max(1.0, float(self.cfg.get('discord_voz_inactivo_min', 10) or 10)) * 60
        except (TypeError, ValueError):
            return 600.0

    def conectada(self):
        vc = self.vc
        try:
            return vc is not None and vc.is_connected()
        except Exception:
            return False

    def _es_dueno(self, user_id):
        b = self.bot
        return b is not None and user_id is not None and int(user_id) in (b.duenos or set())

    def pedir_nombre(self):
        """True si solo debe atender lo que empieza con "Claude" (auto = cuando hay más gente en el canal)."""
        v = self.cfg.get('discord_voz_pedir_nombre', 'auto')
        if v is True or v is False:
            return v
        try:
            yo = self.vc.user.id if self.vc and self.vc.user else None
            otros = [u for u in (self.vc.channel.voice_states or {}) if u != yo and not self._es_dueno(u)]
            return bool(otros)
        except Exception:
            return False

    # --- hilos propios (escuchar y hablar)
    def _arrancar_hilos(self):
        if self._hilos:
            return
        self._hilos = True
        threading.Thread(target=self._bucle_oir, name='discord-voz-oir', daemon=True).start()
        threading.Thread(target=self._bucle_hablar, name='discord-voz-hablar', daemon=True).start()

    def _bucle_oir(self):
        while True:
            time.sleep(0.1)
            try:
                if not self.conectada():
                    self.oyente.descartar()
                    continue
                audio = self.oyente.revisar()
                if audio is not None:
                    threading.Thread(target=self._atender_audio, args=(audio,), daemon=True).start()
                if time.time() - self.ultimo_habla > self.inactivo_s() and time.time() > self.hablando_hasta:
                    self.salir_desde_hilo('nadie me habló en %d minutos' % round(self.inactivo_s() / 60))
            except Exception as e:
                self.log('Discord voz: error al escuchar (%s)' % type(e).__name__, 'a')

    def _atender_audio(self, audio):
        try:
            texto = (self.transcribir(audio, self.pedir_nombre()) or '').strip()
        except Exception as e:
            self.log('Discord voz: no pude transcribir (%s)' % type(e).__name__, 'a')
            return
        if not texto:
            return
        self.ultimo_habla = time.time()
        if es_salir_por_voz(texto):
            self.salir_desde_hilo('me lo pediste')
            return
        self.entregar(texto)

    def _bucle_hablar(self):
        while True:
            pcm = self._salida.get()
            vc = self.vc
            if pcm is None or not self.conectada():
                continue
            try:
                import discord
                listo = threading.Event()
                for _ in range(400):                 # espera a que termine la frase anterior (máx. ~40 s)
                    if not vc.is_playing():
                        break
                    time.sleep(0.1)
                dur = len(pcm) / 4.0 / TASA_DISCORD
                self.hablando_hasta = time.time() + dur + 0.6
                vc.play(discord.PCMAudio(io.BytesIO(pcm)), after=lambda e: listo.set())
                listo.wait(dur + 5)
                self.hablando_hasta = time.time() + 0.5
                self.oyente.descartar()                  # lo que entró mientras hablaba era eco
            except Exception as e:
                self.log('Discord voz: no pude hablar en el canal (%s)' % type(e).__name__, 'a')

    def decir_audio(self, ruta_o_bytes):
        """Desde Voz._reproducir (celular_dice): la frase de Claude al canal. Lee el archivo enseguida (después se borra)."""
        if not self.conectada():
            return False
        try:
            datos = ruta_o_bytes if isinstance(ruta_o_bytes, (bytes, bytearray)) else open(ruta_o_bytes, 'rb').read()
        except OSError:
            return False

        def convertir():
            try:
                self._salida.put(audio_a_pcm48(bytes(datos)))
            except Exception as e:
                self.log('Discord voz: no pude convertir el audio (%s)' % type(e).__name__, 'a')
        threading.Thread(target=convertir, daemon=True).start()
        return True

    def callar(self):
        try:
            while True:
                self._salida.get_nowait()
        except queue.Empty:
            pass
        try:
            if self.vc is not None and self.vc.is_playing():
                self.vc.stop()
        except Exception:
            pass

    # --- audio que llega (hilo del lector de voice_recv)
    def recibir(self, user_id, opus):
        """Un cuadro Opus (ya sin el cifrado de transporte). Solo el del dueño se descifra y decodifica."""
        if not self._es_dueno(user_id) or not opus:
            return
        if time.time() < self.hablando_hasta:
            return                              # Claude está hablando: lo que llega es eco (o se pierde)
        conexion = getattr(self.vc, '_connection', None)
        opus = descifrar_dave(conexion, user_id, opus)
        if not opus or opus == SILENCIO_OPUS:
            return
        dec = self._decoders.get(user_id)
        if dec is None:
            from discord.opus import Decoder
            dec = self._decoders[user_id] = Decoder()
        try:
            pcm = dec.decode(opus, fec=False)
        except Exception:
            return
        audio = self.oyente.agregar(pcm)
        if audio is not None:
            threading.Thread(target=self._atender_audio, args=(audio,), daemon=True).start()

    def _sink(self):
        from discord.ext import voice_recv
        voz = self

        class SinkDueno(voice_recv.AudioSink):
            def wants_opus(self):
                return True

            def write(self, user, data):
                try:
                    uid = getattr(user, 'id', None)
                    if uid is None:
                        return
                    voz.recibir(uid, data.opus)
                except Exception:
                    pass

            def cleanup(self):
                pass
        return SinkDueno()

    # --- entrar y salir (corren en el loop del bot)
    async def unirse(self, canal, motivo=''):
        if not self.activa() or canal is None:
            return False
        if self.conectada():
            if self.vc.channel and self.vc.channel.id == canal.id:
                return True
            await self.salir('cambio de canal', avisar=False)
        if self.cfg.get('discord_voz_revisar_davey', True) and not davey_disponible():
            # 02-12: aviso claro en vez de "no pude entrar" (davey bloqueado por Windows = sin voz; texto sigue)
            self.log('Discord voz: no puedo entrar a %s: falta davey (cifrado DAVE de Discord). Lo más probable: '
                     'Windows (Control inteligente de aplicaciones) bloqueó davey.cp312-win_amd64.pyd; ver visor '
                     'CodeIntegrity 3033/3077. El bot de texto sigue funcionando.' % getattr(canal, 'name', '?'), 'a')
            self.avisar('No puedo entrar al canal de voz de Discord: Windows bloqueó la pieza de cifrado que '
                        'Discord exige para las llamadas. Lo demás de Discord sigue funcionando.')
            return False
        try:
            from discord.ext import voice_recv
            yo = canal.guild.me
            p = canal.permissions_for(yo) if yo is not None else None
            if p is not None and not (p.connect and p.speak):
                self.log('Discord voz: al bot le falta el permiso "Conectar" o "Hablar" en %s.' % canal.name, 'a')
                self.avisar('No pude entrar al canal de voz de Discord: a mi bot le falta el permiso de conectarse '
                            'o hablar. Los pasos están en informes, discord voz pasos.')
                return False
            self.vc = await canal.connect(cls=voice_recv.VoiceRecvClient, self_deaf=False, self_mute=False,
                                          timeout=20.0)
            self._decoders = {}
            self.oyente.descartar()
            self.vc.listen(self._sink())
        except Exception as e:
            self.vc = None
            self.log('Discord voz: no pude entrar a %s (%s: %s)' % (getattr(canal, 'name', '?'), type(e).__name__,
                                                                     str(e)[:80]), 'a')
            self.avisar('No pude entrar al canal de voz de Discord.')
            return False
        self.canal_nombre = getattr(canal, 'name', '') or 'canal de voz'
        self.ultimo_habla = time.time()
        self._arrancar_hilos()
        self.log('Discord voz: entré a "%s" (%s).' % (self.canal_nombre, motivo or 'pedido'), 'g')
        try:
            self.al_cambio(True, self.canal_nombre, motivo)
        except Exception:
            pass
        return True

    async def salir(self, motivo='', avisar=True):
        vc, self.vc = self.vc, None
        if vc is None:
            return False
        self.callar()
        try:
            if vc.is_listening():
                vc.stop_listening()
        except Exception:
            pass
        try:
            await vc.disconnect(force=True)
        except Exception:
            pass
        self.oyente.descartar()
        self.log('Discord voz: salí de "%s" (%s).' % (self.canal_nombre, motivo or 'pedido'), 'g')
        if avisar:
            try:
                self.al_cambio(False, self.canal_nombre, motivo)
            except Exception:
                pass
        return True

    def salir_desde_hilo(self, motivo=''):
        b = self.bot
        loop = getattr(b, 'loop', None)
        if loop is None or not loop.is_running():
            self.vc = None
            return
        import asyncio
        try:
            asyncio.run_coroutine_threadsafe(self.salir(motivo), loop).result(15)
        except Exception:
            self.vc = None

    # --- eventos del bot (discord_claude.BotDiscord)
    async def al_estado_voz(self, bot, member, before, after):
        """on_voice_state_update: el dueño entra/sale de un canal de voz."""
        self.bot = bot
        if not self.activa() or not self._es_dueno(getattr(member, 'id', None)):
            return
        g = getattr(member, 'guild', None)
        if g is None or g.id not in bot.permitidos:
            return
        antes = getattr(before, 'channel', None)
        ahora = getattr(after, 'channel', None)
        mio = self.vc.channel if self.conectada() else None
        if mio is not None and antes is not None and antes.id == mio.id and (ahora is None or ahora.id != mio.id):
            await self.salir('te fuiste del canal')
            if ahora is not None and self.modo_unirse() == 'al_entrar':
                await self.unirse(ahora, 'te cambiaste de canal')
            return
        if ahora is not None and (antes is None or antes.id != ahora.id) and self.modo_unirse() == 'al_entrar':
            await self.unirse(ahora, 'entraste al canal')

    async def al_mensaje(self, bot, m):
        """Mensaje en un canal de texto de un servidor del dueño. True si era un comando de voz (ven / vete)."""
        self.bot = bot
        if not self.activa() or m.guild is None or m.guild.id not in bot.permitidos:
            return False
        if not self._es_dueno(getattr(m.author, 'id', None)):
            return False
        yo = getattr(getattr(bot, 'client', None), 'user', None)
        mencion = yo is not None and yo.id in (getattr(m, 'raw_mentions', None) or [])
        texto = re.sub(r'<@!?\d+>', ' ', m.content or '')
        cmd = comando_texto(texto, mencion)
        if cmd == 'ven':
            canal = getattr(getattr(m.author, 'voice', None), 'channel', None)
            if canal is None:
                self.log('Discord voz: me pediste entrar, pero no estás en un canal de voz.', 'a')
                return True
            await self.unirse(canal, 'me lo escribiste')
            return True
        if cmd == 'vete':
            await self.salir('me lo escribiste')
            return True
        return False


ACTUAL = {'voz': None}


def crear(cfg, **callbacks):
    """La crea claudia.py (main) si config "discord_voz"; discord_claude la toma con voz_actual()."""
    v = ACTUAL['voz'] = VozDiscord(cfg, **callbacks)
    return v


def voz_actual():
    return ACTUAL['voz']
