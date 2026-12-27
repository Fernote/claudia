"""
musica.py - Control de YouTube Music (en Brave) para Claudia.

Todas las funciones publicas devuelven un texto corto en espanol para decir en voz alta.

 pausar_reanudar(), pausar(), reanudar(), siguiente(), anterior()
 subir_volumen(pasos=5), bajar_volumen(pasos=5), silenciar(), poner_volumen(porcentaje), volumen_actual()
 poner(consulta)
 que_suena()

Control de reproduccion: usa la sesion multimedia de Windows (winrt) apuntando a Brave;
si no hay sesion de Brave, envia las teclas multimedia globales.
Volumen: pycaw (volumen maestro del sistema, en %). Si pycaw falla, teclas de volumen.
Busqueda: ytmusicapi (sin login); respaldo yt-dlp "ytsearch1:".
"""
import asyncio
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import subprocess
import time

BRAVE = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"

user32 = ctypes.windll.user32

VK_MEDIA_PLAY_PAUSE = 0xB3
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
KEYEVENTF_EXTENDEDKEY = 0x1
KEYEVENTF_KEYUP = 0x2


# ---------------------------------------------------------------- utilidades
def _tecla(vk, veces=1):
    for _ in range(veces):
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


# ---------------------------------------------------------------- sesión multimedia sin trabas (25-10-2026)
# Antes cada consulta hacía asyncio.run + Manager.request_async() NUEVO (cada 3 s desde el planificador de
# claudia.py). Tras 15 h el servicio de Windows NPSMSvc colapsó (26-72 % de CPU, miles de hilos de Claudia en
# espera "LpcReply") y Claudia quedó colgado. Ahora: UN hilo propio con su loop asyncio permanente para todas las
# llamadas winrt, UN administrador de sesiones reutilizado (se recrea si falla o cada 5 min), tiempo límite en
# cada llamada (TIEMPO_LIMITE) y, si Windows no responde varias veces seguidas, una pausa sin preguntar
# (60 s, creciendo hasta 10 min) anotada una vez en claudia.log (vía musica.registrar, que pone claudia.py).
import concurrent.futures
import threading

TIEMPO_LIMITE = 2.0             # s: tope de espera por consulta a la sesión multimedia de Windows
FALLOS_PARA_PAUSA = 3           # fallos seguidos (sin respuesta / error de Windows) antes de dejar de preguntar
PAUSA_INICIAL, PAUSA_MAX = 60.0, 600.0
MANAGER_MAX_EDAD = 300.0        # s: el administrador se renueva cada 5 min por si Windows reinició el servicio
HILO_PEGADO = 10.0              # s: si el hilo de medios lleva esto en una sola llamada, se abandona y se crea otro
MAX_HILOS_ABANDONADOS = 3
registrar = None                # función(texto) para anotar en claudia.log (la pone claudia.py)


class MediosNoResponde(Exception):
    """La sesión multimedia de Windows (NPSMSvc) no respondió a tiempo, o está en pausa por fallos seguidos."""


_SM = {"hilo": None, "loop": None, "manager": None, "manager_t": 0.0, "ocupado": 0.0, "fallos": 0,
       "pausa": 0.0, "pausa_hasta": 0.0, "avisado": False, "abandonados": 0, "llamadas": 0, "recreados": 0}
_SM_LOCK = threading.Lock()


def _anotar(texto):
    try:
        if registrar is not None:
            registrar(texto)
    except Exception:
        pass


def _loop_medios():
    """El loop asyncio permanente del hilo "sesion_multimedia" (lo crea la primera vez o si se abandonó)."""
    with _SM_LOCK:
        if _SM["loop"] is None or _SM["hilo"] is None or not _SM["hilo"].is_alive():
            loop = asyncio.new_event_loop()

            def correr():
                asyncio.set_event_loop(loop)
                try:
                    loop.run_forever()
                finally:                         # solo si se abandonó (hilo pegado que despertó): cerrar ordenado
                    try:
                        pend = asyncio.all_tasks(loop)
                        for t in pend:
                            t.cancel()
                        if pend:
                            loop.run_until_complete(asyncio.gather(*pend, return_exceptions=True))
                        loop.close()
                    except Exception:
                        pass
            hilo = threading.Thread(target=correr, name="sesion_multimedia", daemon=True)
            hilo.start()
            _SM.update(hilo=hilo, loop=loop, manager=None, ocupado=0.0)
        return _SM["loop"]


async def _manager():
    """El administrador de sesiones multimedia de Windows, creado una vez y reutilizado."""
    m = _SM["manager"]
    if m is None or time.time() - _SM["manager_t"] > MANAGER_MAX_EDAD:
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager)
        m = await Manager.request_async()
        _SM.update(manager=m, manager_t=time.time(), recreados=_SM["recreados"] + 1)
    return m


async def _vigilado(coro, loop):
    if _SM["loop"] is loop:
        _SM["ocupado"] = time.time()
    try:
        return await coro
    finally:
        if _SM["loop"] is loop:
            _SM["ocupado"] = 0.0


def _fallo(motivo):
    msg = None
    with _SM_LOCK:
        ahora = time.time()
        _SM["manager"] = None                    # la próxima vez, un administrador nuevo
        _SM["fallos"] += 1
        viejo = _SM["loop"]
        if (viejo is not None and _SM["ocupado"] and ahora - _SM["ocupado"] > HILO_PEGADO
                and _SM["abandonados"] < MAX_HILOS_ABANDONADOS):
            # el hilo quedó pegado dentro de una llamada de Windows: se deja (se cierra solo si despierta)
            _SM.update(loop=None, ocupado=0.0, abandonados=_SM["abandonados"] + 1)
            try:
                viejo.call_soon_threadsafe(viejo.stop)
            except Exception:
                pass
        if _SM["fallos"] >= FALLOS_PARA_PAUSA:
            _SM["pausa"] = min(PAUSA_MAX, _SM["pausa"] * 2 if _SM["pausa"] else PAUSA_INICIAL)
            _SM.update(pausa_hasta=ahora + _SM["pausa"], fallos=0, avisado=True)
            msg = ("Sesión multimedia de Windows (NPSMSvc) no responde (%s): dejo de preguntarle %d s"
                   % (motivo, _SM["pausa"]))
    if msg:
        _anotar(msg)


def _exito():
    msg = None
    with _SM_LOCK:
        if _SM["avisado"]:
            msg = "Sesión multimedia de Windows: volvió a responder"
        _SM.update(fallos=0, pausa=0.0, avisado=False)
    if msg:
        _anotar(msg)


def _run(coro, tiempo=None):
    """Ejecuta la corrutina winrt en el hilo de medios y espera como máximo `tiempo` s (TIEMPO_LIMITE).
 Si Windows no responde lanza MediosNoResponde (las funciones públicas lo atrapan y dicen "no sé")."""
    tiempo = tiempo or TIEMPO_LIMITE
    if time.time() < _SM["pausa_hasta"]:
        coro.close()
        raise MediosNoResponde("en pausa: Windows no respondía")
    if _SM["hilo"] is not None and threading.current_thread() is _SM["hilo"]:
        # llamada anidada desde el propio hilo de medios (no debería pasar): aparte, con el mismo tope
        ex = concurrent.futures.ThreadPoolExecutor(1)
        try:
            return ex.submit(asyncio.run, coro).result(tiempo)
        except concurrent.futures.TimeoutError:
            raise MediosNoResponde("sin respuesta en %.0f s" % tiempo)
        finally:
            ex.shutdown(wait=False)
    loop = _loop_medios()
    _SM["llamadas"] += 1
    fut = asyncio.run_coroutine_threadsafe(_vigilado(coro, loop), loop)
    try:
        r = fut.result(tiempo)
    except concurrent.futures.TimeoutError:
        fut.cancel()
        _fallo("sin respuesta en %.0f s" % tiempo)
        raise MediosNoResponde("sin respuesta en %.0f s" % tiempo)
    except OSError as e:                         # error de Windows (RPC_E_CALL_CANCELED, servicio caído...)
        _fallo("error %s" % (getattr(e, "winerror", None) or e))
        raise
    _exito()
    return r


def estado_sesion_multimedia():
    """Para pruebas y diagnóstico: contadores del hilo de medios (sin objetos de Windows)."""
    return {k: _SM[k] for k in ("fallos", "pausa", "pausa_hasta", "abandonados", "llamadas", "recreados")}


async def _sesion_brave():
    m = await _manager()
    sesiones = list(m.get_sessions())
    brave = [s for s in sesiones if "brave" in (s.source_app_user_model_id or "").lower()]
    if not brave:
        return None
    if len(brave) > 1:  # varias pestanas con audio: preferir la de YouTube Music
        app = [s for s in brave if "_crx_cinhimbnk" in (s.source_app_user_model_id or "").lower()]
        if app:  # la app de YouTube Music (los videos de YouTube en Brave son otra sesion: ver pc.py)
            return app[0]
        t = _titulo_ventana_ytmusic()
        if t:
            for s in brave:
                p = await s.try_get_media_properties_async()
                if p.title and p.title in t:
                    return s
    actual = m.get_current_session()
    for s in brave:  # preferir la que Windows considera actual
        if actual and s.source_app_user_model_id == actual.source_app_user_model_id:
            return s
    return brave[0]


async def _info():
    s = await _sesion_brave()
    if s is None:
        return None
    p = await s.try_get_media_properties_async()
    estado = int(s.get_playback_info().playback_status)  # 4 = sonando, 5 = en pausa
    return {"titulo": p.title or "", "artista": p.artist or "", "album": p.album_title or "",
            "sonando": estado == 4, "estado": estado}


async def _accion(nombre):
    s = await _sesion_brave()
    if s is None:
        return False
    metodo = {"toggle": s.try_toggle_play_pause_async, "play": s.try_play_async,
              "pause": s.try_pause_async, "next": s.try_skip_next_async,
              "prev": s.try_skip_previous_async}[nombre]
    return bool(await metodo())


def info_actual():
    """Diccionario con titulo, artista, album, sonando (o None si no hay sesion de Brave)."""
    try:
        return _run(_info())
    except Exception:
        return None


def _accion_o_tecla(nombre, vk):
    try:
        if _run(_accion(nombre)):
            return True
    except Exception:
        pass
    if vk:
        _tecla(vk)
        return True
    return False


def _describir(i):
    if not i or not i["titulo"]:
        return ""
    return f"{i['titulo']} de {i['artista']}" if i["artista"] else i["titulo"]


# ---------------------------------------------------------------- reproduccion
def pausar_reanudar():
    antes = info_actual()
    _accion_o_tecla("toggle", VK_MEDIA_PLAY_PAUSE)
    if antes is None:
        return "Listo."
    return "Pausado." if antes["sonando"] else "Reanudando la música."


def pausar():
    i = info_actual()
    if i and not i["sonando"]:
        return "La música ya está en pausa."
    _accion_o_tecla("pause", VK_MEDIA_PLAY_PAUSE)
    return "Pausado."


def reanudar():
    i = info_actual()
    if i and i["sonando"]:
        return "La música ya está sonando."
    _accion_o_tecla("play", VK_MEDIA_PLAY_PAUSE)
    return "Reanudando la música."


def _cambio_tema(nombre, vk, texto):
    antes = _describir(info_actual())
    _accion_o_tecla(nombre, vk)
    previo = None
    for _ in range(20):  # esperar hasta 4 s a que cambie el tema y se estabilice
        time.sleep(0.2)
        ahora = _describir(info_actual())
        if ahora and ahora != antes and ahora == previo:
            return f"{texto}: {ahora}."
        previo = ahora
    return f"{texto}."


def siguiente():
    return _cambio_tema("next", VK_MEDIA_NEXT_TRACK, "Siguiente canción")


def anterior():
    return _cambio_tema("prev", VK_MEDIA_PREV_TRACK, "Canción anterior")


_APPS = {"spotify": "Spotify", "brave": "Brave", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox",
         "vlc": "VLC", "zunemusic": "Reproductor multimedia", "microsoft.media": "Reproductor multimedia",
         "applemusic": "Apple Music", "itunes": "iTunes", "discord": "Discord", "deezer": "Deezer",
         "tidal": "Tidal", "foobar": "foobar2000", "aimp": "AIMP", "musicbee": "MusicBee", "steam": "Steam"}


def _nombre_app(aumid):
    a = (aumid or "").lower()
    for clave, nombre in _APPS.items():
        if clave in a:
            return nombre
    base = re.split(r"[\\/!]", aumid or "")[-1]
    return re.sub(r"\.exe$", "", base, flags=re.I) or "otro programa"


async def _todas():
    m = await _manager()
    res = []
    for s in m.get_sessions():
        try:
            p = await s.try_get_media_properties_async()
            titulo, artista = p.title or "", p.artist or ""
        except Exception:
            titulo, artista = "", ""
        res.append({"app": _nombre_app(s.source_app_user_model_id), "titulo": titulo, "artista": artista,
                    "brave": "brave" in (s.source_app_user_model_id or "").lower(),
                    "sonando": int(s.get_playback_info().playback_status) == 4})
    return res


def medios_de_windows():
    """Todo lo que suena o está en pausa en Windows (cualquier programa): [{app, titulo, artista, brave, sonando}]."""
    try:
        return _run(_todas())
    except Exception:
        return []


# 29-10 (chibi canta con la música): programas que solo ponen MÚSICA (el Reproductor multimedia de Windows no: también
# pone videos). Solo mira si suenan (sin títulos): tan liviano como pc.medios_sonando().
_APPS_SOLO_MUSICA = ("spotify", "deezer", "tidal", "applemusic", "itunes", "foobar", "aimp", "musicbee")


async def _otra_app_musica():
    m = await _manager()
    for s in m.get_sessions():
        a = (s.source_app_user_model_id or "").lower()
        if any(k in a for k in _APPS_SOLO_MUSICA) and int(s.get_playback_info().playback_status) == 4:
            return True
    return False


def musica_en_otra_app():
    """True si suena música en Spotify, Deezer, Tidal, Apple Music, foobar2000, AIMP o MusicBee (no Brave)."""
    try:
        return bool(_run(_otra_app_musica()))
    except Exception:
        return False


def que_suena(todas_las_apps=True):
    """Qué canción suena. Primero YouTube Music / Brave (como siempre); con todas_las_apps, si en Brave no suena
 nada, mira cualquier programa con controles multimedia de Windows (Spotify, VLC, Discord, juegos...)."""
    i = info_actual()
    if todas_las_apps and not (i and i["sonando"] and i["titulo"]):
        otros = [x for x in medios_de_windows() if x["titulo"] and not x["brave"]]
        x = next((x for x in otros if x["sonando"]), None)
        if x is None and i is None and otros:
            x = otros[0]
        if x is not None:
            d = _describir(x)
            return (f"Está sonando {d} en {x['app']}." if x["sonando"] else f"En {x['app']} está en pausa: {d}.")
    if i is None:
        t = _titulo_ventana_ytmusic()
        if t:
            return f"En YouTube Music: {t}."
        return "No encuentro música sonando en Brave."
    if not i["titulo"]:
        return "YouTube Music está abierto, pero no veo qué canción es."
    d = _describir(i)
    return f"Está sonando {d}." if i["sonando"] else f"Está en pausa: {d}."


# ---------------------------------------------------------------- volumen
def _endpoint():
    from pycaw.pycaw import AudioUtilities
    dev = AudioUtilities.GetSpeakers()
    ev = getattr(dev, "EndpointVolume", None)  # pycaw nuevo
    if ev is not None:
        return ev
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return iface.QueryInterface(IAudioEndpointVolume)   # no ctypes.cast: liberaba dos veces el objeto COM


def volumen_actual():
    """Volumen maestro en % (entero) o None si no se puede leer."""
    try:
        return round(_endpoint().GetMasterVolumeLevelScalar() * 100)
    except Exception:
        return None


def poner_volumen(porcentaje):
    try:
        p = max(0, min(100, int(porcentaje)))
        ev = _endpoint()
        ev.SetMasterVolumeLevelScalar(p / 100.0, None)
        if p > 0:
            ev.SetMute(0, None)
        return f"Volumen al {p} por ciento."
    except Exception:
        return "No pude cambiar el volumen."


def subir_volumen(pasos=5):
    """Sube 'pasos' puntos porcentuales (5 por defecto)."""
    v = volumen_actual()
    if v is None:
        _tecla(VK_VOLUME_UP, max(1, pasos // 2))
        return "Subí el volumen."
    return poner_volumen(v + pasos)


def bajar_volumen(pasos=5):
    v = volumen_actual()
    if v is None:
        _tecla(VK_VOLUME_DOWN, max(1, pasos // 2))
        return "Bajé el volumen."
    return poner_volumen(v - pasos)


def silenciado():
    """17-11 (_antes_discord_mute): True si el sonido de Windows está silenciado, None si no se sabe."""
    try:
        return bool(_endpoint().GetMute())
    except Exception:
        return None


def poner_silencio(si):
    """17-11: silencia (si=True) o devuelve (False) el sonido de Windows SIN alternar. Devuelve el texto a decir."""
    try:
        ev = _endpoint()
        ya = bool(ev.GetMute())
        if ya == bool(si):
            return ("El PC ya estaba silenciado. Di 'activa el sonido' para volver." if si else
                    'El sonido del PC ya estaba activo.')
        ev.SetMute(1 if si else 0, None)
        return ("Silencié todo el PC. Di 'activa el sonido' para volver." if si else 'Listo, volvió el sonido del PC.')
    except Exception:
        return silenciar()


def silenciar():
    """Alterna silencio del sistema."""
    try:
        ev = _endpoint()
        mudo = not bool(ev.GetMute())
        ev.SetMute(1 if mudo else 0, None)
        return "Sonido silenciado." if mudo else "Sonido activado."
    except Exception:
        _tecla(VK_VOLUME_MUTE)
        return "Listo."


# ---------------------------------------------------------------- buscar y poner
# Cómo se elige la canción (24-10-2026, "pone cualquier wea"):
# 1. limpiar_consulta: saca relleno y garabatos ("pon", "en YouTube Music", "porfa", "la hueá"...).
# 2. _partes: separa "<título> de <artista>" en todas las formas posibles ("La voz dormida de Mägo de Oz").
# 3. Busca en YouTube Music con el filtro de canciones y también la búsqueda general (videos oficiales).
# 4. _puntaje: parecido difuso del título y del artista (rapidfuzz), prefiere el tema original
# (canción o video oficial) y castiga en vivo / covers / karaoke / slowed... salvo que se pidan.
# 5. Si el mejor puntaje es bajo, prueba la corrección del propio buscador ("invencible" -> "invincible").
# 6. Si aun así queda en duda, poner() pregunta "¿Pongo X de Y?" en vez de poner cualquier cosa;
# lo confirmado se recuerda en memoria\musica_aprendida.json para la próxima vez.

# relleno y garabatos que se cuelan al dictar y estropean la búsqueda (en cualquier parte de la frase)
_RELLENO = re.compile(
    r"\b(puta|la hue[aá]|hue[aá]|weon|we[oó]n|wn|we[aá]|conchetumare|ctm|culiao|culia[oó]|po|pu|porfa|por favor|"
    r"altiro|al tiro|plis|please|"
    r"(?:en|de|por|con) (?:la app de )?youtube music|en youtube|de youtube|youtube music)\b", re.I)
# lo que va delante del nombre: "oye, ponme la canción de ...", "quiero escuchar algo de ..." (solo al principio,
# para no comerse títulos como "Hoy toca ser feliz" o "Dale Zelda Dale")
_PREFIJO = re.compile(
    r"^\s*(?:oye|ya|ahora|y|ok|porfa|por favor|"
    r"pon(?:me|e|le|ga|gas|melo|mela)?|p[oó]nmela|reproduce(?:me)?|toca(?:me)?|dale|busca(?:me)?|"
    r"quiero escuchar|quiero o[ií]r|me gustar[ií]a escuchar|escuchar|"
    r"(?:la|una|el|un|esa|esta) (?:canci[oó]n|tema|temazo|m[uú]sica)(?: que se llama| llamada| llamado)?(?: de| del)?|"
    r"(?:canci[oó]n|tema|m[uú]sica|algo|un poco|cualquier canci[oó]n) (?:de|del)|"
    r"(?:a )?(?:la|el|al|una|un) (?:cantante|artista)(?: japonesa| japon[eé]s| chilena| chileno)?)"
    r"\b[\s,]*", re.I)

# versiones que casi nunca se quieren si no se piden
_VERSIONES = re.compile(
    r"\b(karaoke|cover|covers|instrumental|8d|slowed|sped up|speed up|nightcore|remix|reverb|en vivo|live|"
    r"acustic[oa]|acoustic|mashup|tribute|tributo|made popular|tutorial|reacci[oó]n|reaction|flashmob|"
    r"ultra slowed|bass boosted|a capella|acapella|loop|1 hour|1 hora|piano version|lofi)\b")
_EVITAR = ("karaoke", "cover", "instrumental", "8d", "slowed", "sped up", "remix", "en vivo", "live",
           "tutorial", "reacci", "reaction", "letra", "lyrics")   # (se mantiene para quien lo use desde fuera)

# palabras vacías para contar coincidencias
_VACIAS = {"de", "la", "el", "los", "las", "y", "con", "the", "a", "en", "del", "feat", "ft", "and", "un", "una"}

# nombres que Whisper escribe mal (solo se usan para comparar el artista; no cambian la búsqueda)
_ALIAS_ARTISTA = {"david": "d4vd", "de cuatro v d": "d4vd", "baby no money": "bbno", "bbno money": "bbno",
                  "iron mouse": "ironmouse", "mago de oso": "mago de oz", "mago de os": "mago de oz",
                  "gogol bordelo": "gogol bordello", "gogo bordello": "gogol bordello",
                  "google bordello": "gogol bordello", "gogol bordel": "gogol bordello",
                  "gogol gordello": "gogol bordello",
                  # Ado, la cantante japonesa (Usseewa, Odo, Show...): Whisper la escribe "A2", "a do", "hado"...
                  "a2": "ado", "a 2": "ado", "a do": "ado", "hado": "ado", "addo": "ado", "a d o": "ado",
                  # K/DA, el grupo del LoL (04-11)
                  "kda": "k da", "k d a": "k da"}

# Ado (24-10): si lo pedido es solo el nombre mal escrito, o "<canción> de <nombre mal escrito>", se busca "ado".
# "a dos" solo no se toca aquí (puede ser una canción "A dos"); correcciones.json lo arregla con contexto
# ("la cantante a dos", "canción de a dos"). "adoro" no cambia (palabra completa).
_ADO = re.compile(r"(^|\bde )(?:a ?2|a do|hado|addo|a d o)$")

# K/DA (04-11, "_antes_escucha_kda"): el grupo virtual del LoL (Pop/Stars, More, The Baddest, Villain, Drum Go Dum).
# YouTube Music con "kda" trae a otro artista (el DJ "KDA"); con "k da" (= "K/DA" sin la raya) trae el grupo.
# Whisper: "KDA", "K-D-A", "kei di ei", "Kadea" ("cada", "que de a" los arregla correcciones.json solo en pedidos de
# música, nunca aquí: "cada" es palabra normal)
_KDA = re.compile(r"\b(?:kda|k d a|kei di ei|kadea)\b")

# reguetón (24-10): el usuario solo escucha el old school (Yandel, Wisin & Yandel, Daddy Yankee, Don Omar...);
# el urbano/trap actual está en la lista negra. Si pide el género a secas, se busca el old school.
_REGUETON = re.compile(r"\b(?:reg+u?[ei]?t+o+n+|reg+a+e?t+o+n+|perreo)\b")
_OLD_SCHOOL = re.compile(r"\b(?:old ?school|antiguo|antigua|clasico|clasicos|viejo|vieja|de antes|2000s?|dosmil)\b")
# trap (24-10, lista_negra2): el usuario no escucha trap urbano (ni argentino ni latino). Si pide el género
# ("pon trap", "pon trap argentino", "pon algo de trap"), Claude dice que eso no lo pone.
_TRAP = re.compile(r"\btrap(?:eo|ero|eros|s)?\b")
_RELLENO_GENERO = {"de", "del", "musica", "algo", "un", "una", "cancion", "canciones", "tema", "temas", "temazo",
                   "el", "la", "lo", "bueno", "buen", "poco", "argentino", "argentina", "latino", "latina", "urbano",
                   "urbana", "chileno", "chilena", "espanol", "en", "nuevo", "nueva", "actual", "mix", "y", "rap"}
# urbano chileno actual / "flaite" (11-11: "pon el minuto 3 del vido" puso "2 Minutos" de El Vitoko Ma y el usuario
# pidió bloquear ese tipo de música, "tipo Jere Klein"). Pedir el estilo a secas ("pon música flaite", "pon urbano
# chileno", "pon reguetón chileno", "pon drill") no pone nada. El reguetón old school, Nicky Jam y Ñengo Flow siguen.
_URBANO = re.compile(r"\b(?:flaite\w*|urban[oa]s?|drill|malianteo|maleanteo|rkt|perreo chileno)\b")
_REGUETON_ACTUAL = re.compile(r"\b(?:chilen[oa]s?|actual|actuales|nuevo|nueva|nuevos|nuevas|de ahora|2020s?)\b")
# música árabe / india y parecidas (16-11, "_antes_musica_movida"): "ponte música más movida" puso la lista
# "Feelin' Good: Bollywood" (búsqueda "happy upbeat music") y el usuario pidió no ponerle nunca música árabe, india
# "o de esa índole". _LEJANO = palabras del pedido o del título de una playlist; _LEJANO_PISTA = palabras de una
# canción (sin "india"/"oriental": hay canciones y artistas normales con esas palabras, ej. India Martínez);
# _ESCRITURA_LEJANA = letras árabes o de la India (devanagari, gurmukhi, tamil, bengalí...) en título o artista.
_LEJANO = re.compile(r"\b(?:arabe?s?|arabic|arabian|arabig[oa]s?|arab[ei]sc[oa]s?|bollywood|tollywood|hindi|hindu|"
                     r"punjabi|panyabi|bhangra|desi|indi[ao]s?|indian|oriental(?:es)?|middle east(?:ern)?|"
                     r"medio oriente|belly ?dance|danza del vientre|khaleeji|qawwali|tamil|telugu|bengali|"
                     r"pakistan[ia]?|sufi|dabke|mahraganat)\b")
_LEJANO_PISTA = re.compile(r"\b(?:bollywood|tollywood|hindi|punjabi|bhangra|desi|arabic|khaleeji|qawwali|tamil|"
                           r"telugu|bengali|dabke|mahraganat)\b")
_ESCRITURA_LEJANA = re.compile("[؀-ۿݐ-ݿࢠ-ࣿﭐ-﷿ﹰ-﻿ऀ-෿]")


def _es_lejano(texto_norm, solo_estilo=True):
    """True si texto_norm (ya con _norm) pide música árabe/india. solo_estilo: el resto deben ser palabras de
 relleno, de género, de ánimo o de país ("pon música árabe relajante" sí; "pon India Martínez" no)."""
    if not _LEJANO.search(texto_norm or ""):
        return False
    if not solo_estilo:
        return True
    resto = set(_LEJANO.sub(" ", texto_norm).split()) - _RELLENO_GENERO
    try:
        resto -= _RELLENO_LISTA | set(_IX_GENERO) | set(_IX_ANIMO) | set(_IX_MOD)
    except NameError:                                   # (las tablas se definen más abajo; al importar ya están)
        pass
    return not resto


def _estilo_vetado(q, solo_genero=True):
    """"el trap" / "la música urbana actual" / "el reguetón actual" si q pide un estilo vetado, si no None.
 solo_genero: solo si no dice nada más que el estilo ("pon trap argentino" sí; "pon Trap Queen de Fetty Wap" no)."""
    resto = lambda rx: not solo_genero or not set(rx.sub(" ", q).split()) - _RELLENO_GENERO
    if _TRAP.search(q) and resto(_TRAP):
        return "el trap"
    if _URBANO.search(q) and not _OLD_SCHOOL.search(q) and resto(_URBANO):
        return "la música urbana actual"
    if (_REGUETON.search(q) and _REGUETON_ACTUAL.search(q) and not _OLD_SCHOOL.search(q)
            and (not solo_genero or not set(_REGUETON_ACTUAL.sub(" ", _REGUETON.sub(" ", q)).split()) - _RELLENO_GENERO)):
        return "el reguetón actual"
    if _es_lejano(q):                                   # 16-11: "pon música árabe/india/bollywood": nunca
        return "la música árabe o india"
    return None

# artistas que el usuario escucha (para "pon algo" sin decir qué); config.json "musica_favoritos" los reemplaza
# 26-11: Gogol Bordello sale de aquí: solo "Wonderlust King" ("musica_artista_solo_cancion", ver _solo_cancion)
_FAVORITOS = ["d4vd", "Mägo de Oz", "bbno$", "Ironmouse", "Ado"]

_APRENDIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria", "musica_aprendida.json")
_ULTIMO_ARTISTA = {}     # artista pedido solo -> (n.º de su canción que se puso, cuándo): "otra vez" = la siguiente

# canciones que Whisper escribe mal (28-10): se cambia en la búsqueda. "Gampangali" = Gangplank Galleon (DK)
_ALIAS_CANCION = [
    (re.compile(r"\b(?:gam|gan|gun|gang|gum)\s?(?:p|pl|bl)\w*\s?(?:k\s)?(?:gal+[ei]?on|gal+eon|gali|galli|galeo|"
                r"gal+i?on|g?ali)\b"), "gangplank galleon"),
    (re.compile(r"\bdonkey kong (?:balanza|banana|bonanza|bananas)\b"), "donkey kong bananza"),
    # 26-11: Wonderlust King (Gogol Bordello): "wanderlust king", "wonder lust king", "wonderlust kings"
    (re.compile(r"\bw[ao]nd[ae]r\s?l[ua]st\s?kings?\b"), "wonderlust king"),
]


def limpiar_consulta(consulta):
    t = re.sub(r"[¿?¡!.,;:\"“”«»]", " ", consulta or "")
    t = _RELLENO.sub(" ", t)
    t = re.sub(r"[^\w\s'&$-]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    for _ in range(6):                           # "oye ponme la canción de ..." -> "..."
        nuevo = _PREFIJO.sub("", t, count=1)
        if nuevo == t or not nuevo.strip():
            break
        t = nuevo.strip()
    return re.sub(r"\s+(?:de|la|el|y|con)$", "", t).strip()


def _norm(t):
    import unicodedata
    t = unicodedata.normalize("NFD", (t or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    t = re.sub(r"[^\w\s]", " ", t.replace("$", ""))
    return " ".join(t.replace("_", " ").split())


def _config():
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _evitados():
    """Artistas que el usuario nunca quiere escuchar (config.json "musica_evitar_artistas")."""
    return [_norm(a) for a in _config().get("musica_evitar_artistas", [])]


def _vetado(r):
    crudo = (r.get("artista", "") or "") + " " + (r.get("titulo", "") or "")
    texto = " %s " % _norm(crudo)
    if _ESCRITURA_LEJANA.search(crudo) or _LEJANO_PISTA.search(texto):
        return True                              # 16-11: música árabe / india (bollywood, punjabi...): nunca
    return any(a and (" %s " % a) in texto for a in _evitados())


# ---------------------------------------------------------------------------------------------------------------
# Artista de una sola canción (26-11, "_antes_gogol_20261126"): "me gusta mucho Wonderlust King, pero es la única
# del artista; no me recomiendes más música de él". config.json "musica_artista_solo_cancion" = {artista: [canciones]}.
# Claude nunca elige ni recomienda por su cuenta otras canciones de ese artista (favoritos, "elige tú", ánimo/playlists,
# lanzamientos, más escuchados) y "musica_saltar_vetados" salta las demás de la radio/autoplay; la(s) canción(es) de
# la lista nunca se saltan y Claude sí puede elegirlas como favoritas. Si el usuario pide otra explícitamente
# ("pon Start Wearing Purple") se pone y esa queda permitida unas horas (_PERMISO_SOLO), sin recomendar más.
_SOLO_CANCION_DEF = {"gogol bordello": ["wonderlust king"]}
_PERMISO_SOLO = {}           # título normalizado pedido explícitamente -> cuándo (no se salta en la radio por 4 h)
_PERMISO_SOLO_S = 4 * 3600


def _solo_cancion(cfg=None):
    """{artista normalizado: [canciones normalizadas]} de "musica_artista_solo_cancion" (o el de fábrica)."""
    cfg = _config() if cfg is None else cfg
    d = cfg.get("musica_artista_solo_cancion")
    if not isinstance(d, dict):
        d = _SOLO_CANCION_DEF
    out = {}
    for a, cs in d.items():
        if isinstance(cs, str):
            cs = [cs]
        na = _norm(a)
        if na:
            out[na] = [_norm(c) for c in (cs or []) if _norm(c)]
    return out


def _solo_artista(r, cfg=None):
    """El artista "de una sola canción" de este resultado ({titulo, artista}) o None."""
    crudo = (r.get("artista", "") or "") + " " + (r.get("titulo", "") or "")
    texto = " %s " % _norm(crudo)
    junto = texto.replace(" ", "")
    for a in _solo_cancion(cfg):
        if (" %s " % a) in texto or (len(a) >= 8 and a.replace(" ", "") in junto):
            return a
    return None


def _cancion_de_lista(titulo, canciones):
    t = _norm(re.sub(r"\bw[ao]nd[ae]r ?l[ua]st\b", "wonderlust", titulo or "", flags=re.I))
    return any(c and (c in t or (len(c) >= 6 and _parcial(c, t) >= 90)) for c in canciones)


def _no_recomendar(r, cfg=None):
    """True si r es OTRA canción de un artista de una sola canción (Claude no la elige ni la deja sonar sola).
 Nunca la(s) canción(es) permitida(s) ni lo pedido explícitamente hace poco."""
    a = _solo_artista(r, cfg)
    if not a:
        return False
    titulo = r.get("titulo", "") or ""
    if _cancion_de_lista(titulo, _solo_cancion(cfg).get(a, [])):
        return False
    t = _norm(titulo)
    ahora = time.time()
    for k, cuando in list(_PERMISO_SOLO.items()):
        if ahora - cuando > _PERMISO_SOLO_S:
            _PERMISO_SOLO.pop(k, None)
        elif k and (k in t or t in k):
            return False
    return True


def _permitir_explicita(r):
    """El usuario pidió esta canción (otra de un artista de una sola canción): no se salta en la radio por 4 h."""
    try:
        if r and r.get("titulo") and _no_recomendar(r):
            _PERMISO_SOLO[_titulo_limpio(r.get("titulo"), r.get("artista", "")) or _norm(r["titulo"])] = time.time()
    except Exception:
        pass


def canciones_solo(cfg=None):
    """Consultas de las canciones permitidas para que Claude las elija como favoritas: ["wonderlust king gogol bordello"]."""
    return ["%s %s" % (c, a) for a, cs in _solo_cancion(cfg).items() for c in cs]


# --- parecido difuso (rapidfuzz si está; si no, difflib)
try:
    from rapidfuzz import fuzz as _fuzz

    def _ratio(a, b):
        return _fuzz.ratio(a, b)

    def _orden(a, b):
        return _fuzz.token_sort_ratio(a, b)

    def _parcial(a, b):
        return _fuzz.partial_ratio(a, b)
except Exception:                                    # pragma: no cover
    from difflib import SequenceMatcher as _SM

    def _ratio(a, b):
        return 100.0 * _SM(None, a, b).ratio()

    def _orden(a, b):
        return _ratio(" ".join(sorted(a.split())), " ".join(sorted(b.split())))

    def _parcial(a, b):
        corto, largo = (a, b) if len(a) <= len(b) else (b, a)
        if not corto:
            return 0.0
        n = len(corto)
        return max(_ratio(corto, largo[i:i + n]) for i in range(max(1, len(largo) - n + 1)))


def _palabra_en(w, palabras):
    return w in palabras or (len(w) > 3 and any(_ratio(w, x) >= 80 for x in palabras))


def _cobertura(pedido, texto):
    """Fracción de las palabras pedidas (sin las vacías) que aparecen en el texto (igual o casi igual)."""
    pw = [w for w in pedido.split() if w not in _VACIAS] or pedido.split()
    tw = set(texto.split())
    return sum(1 for w in pw if _palabra_en(w, tw)) / max(1, len(pw))


def _titulo_limpio(titulo, artistas):
    """Sin "(Official Video)", "[Letra]", "- Topic" ni "Artista - " delante."""
    t = re.sub(r"[\(\[\{].*?[\)\]\}]", " ", titulo or "")
    t = re.sub(r"(?i)\b(official( music)? video|video oficial|official audio|audio oficial|lyrics?|letra|hd|4k|"
               r"remaster(ed|izado)?( \d{4})?|visualizer)\b", " ", t)
    if " - " in t:
        izq, der = t.split(" - ", 1)
        na = _norm(artistas)
        if _norm(izq) and (_norm(izq) in na or _parcial(_norm(izq), na) >= 85 or len(_norm(der)) > 0):
            t = der if _norm(der) else izq
    return _norm(t)


def _partes(q):
    """Formas de leer el pedido: [(título, artista)], la primera sin artista."""
    w = q.split()
    out = [(q, "")]
    for i, x in enumerate(w):
        if x in ("de", "by", "del") and 0 < i < len(w) - 1:
            out.append((" ".join(w[:i]), " ".join(w[i + 1:])))
    return out


def _sim_artista(art, c):
    """0..100: el artista pedido contra los artistas del resultado (y su álbum y título, para videos y bandas sonoras)."""
    variantes = {art, _ALIAS_ARTISTA.get(art, art)}
    variantes |= {re.sub(r"^(?:los|las|the|el|la)\s+", "", v) for v in variantes}
    mejor = 0.0
    for v in variantes:
        if not v:
            continue
        for campo, peso in ((c["n_artista"], 1.0), (c["n_titulo"], 0.9), (c["n_album"], 0.85)):
            if not campo:
                continue
            s = max(_ratio(v, campo), _orden(v, campo))
            if len(v) >= 4:
                s = max(s, _parcial(v, campo) - 4)
            mejor = max(mejor, s * peso)
    return mejor


_CONOCIDOS = {"t": 0.0, "lista": []}


def _conocidos():
    """Artistas que el usuario escucha: config.json "musica_favoritos" (o _FAVORITOS) y los ya confirmados."""
    if time.time() - _CONOCIDOS["t"] > 60:
        lista = {_norm(a) for a in (_config().get("musica_favoritos") or _FAVORITOS)}
        lista |= set(_solo_cancion())            # 26-11: se reconocen al buscar aunque no se recomienden
        for r in _aprendidas().values():
            lista |= {_norm(a) for a in (r.get("artista") or "").split(",")}
        _CONOCIDOS.update(t=time.time(), lista=[a for a in lista if a])
    return _CONOCIDOS["lista"]


def _puntaje(q, c, pistas=()):
    """0..~110: qué tan seguro es que el resultado c sea la canción pedida q."""
    tl = c["n_limpio"]
    completo = (c["n_titulo"] + " " + c["n_artista"]).strip()
    mejor, sim_art, titulo_exacto = 0.0, None, False
    for tit, art in _partes(q):
        st = max(_ratio(tit, tl), _orden(tit, tl))
        titulo_exacto = titulo_exacto or st >= 92
        if art:
            sa = _sim_artista(art, c)
            s = 0.55 * st + 0.45 * sa
            sim_art = max(sim_art or 0.0, sa)
        else:
            # sin artista: el pedido completo puede traer el artista pegado ("numb linkin park")
            s = max(st, 0.85 * _orden(tit, completo), 100 * _cobertura(tit, completo) - 8)
            s = 0.8 * s + 0.2 * 100 * _cobertura(tit, completo)
        mejor = max(mejor, s)
    c["pista"] = bool(pistas and any(x and x in c["n_artista"] for x in pistas))
    # para decidir si preguntar: lo mejor que calzó el artista dicho y cuántas palabras pedidas aparecen
    if sim_art is not None:
        c["sim_artista"] = max(c.get("sim_artista") or 0.0, sim_art)
    c["cobertura"] = max(c.get("cobertura", 0.0), _cobertura(q, completo + " " + c["n_album"]))
    p = mejor
    if c["tipo"] == "song":
        p += 6
    elif c.get("video_tipo") == "MUSIC_VIDEO_TYPE_OMV":
        p += 3                                  # video oficial del artista
    else:
        p -= 8                                  # video subido por cualquiera
    p += max(0.0, 6 - 1.5 * c["puesto"]) if c["fuente"] == "songs" else (4 if c["puesto"] == 0 else 0)
    if c["pista"]:
        p += 8                                  # el artista que el buscador mismo propone
    if titulo_exacto and any(f and (" %s " % f) in (" %s " % c["n_artista"]) for f in _conocidos()):
        p += 15                                 # mismo título: gana el artista que el usuario escucha
    if _VERSIONES.search(c["n_titulo"]) and not _VERSIONES.search(q):
        p -= 30
    return p


def _a_candidato(r, fuente, puesto):
    artistas = ", ".join(a["name"] for a in (r.get("artists") or []) if a.get("name"))
    album = (r.get("album") or {}).get("name", "") if isinstance(r.get("album"), dict) else (r.get("album") or "")
    titulo = r.get("title", "") or ""
    return {"id": r["videoId"], "titulo": titulo, "artista": artistas, "tipo": r.get("resultType"),
            "video_tipo": r.get("videoType"), "album": album, "puesto": puesto, "fuente": fuente,
            "n_titulo": _norm(titulo), "n_artista": _norm(artistas), "n_album": _norm(album),
            "n_limpio": _titulo_limpio(titulo, artistas)}


def _buscar_en(yt, consulta, cands, pistas):
    """Agrega a cands las canciones (filtro "songs") y los temas/videos de la búsqueda general."""
    vistos = {c["id"] for c in cands}
    try:
        canciones = yt.search(consulta, filter="songs", limit=10) or []
    except Exception:
        canciones = []
    try:
        general = yt.search(consulta, limit=8) or []
    except Exception:
        general = []
    for fuente, res in (("songs", canciones), ("general", general)):
        puesto = 0
        for r in res:
            if fuente == "general" and r.get("category") == "Top result" and r.get("artists"):
                # el "mejor resultado" (aunque sea un álbum) dice qué artista cree el buscador que se pidió
                tc = _norm(r.get("title") or "")
                if tc and _cobertura(tc, _norm(consulta)) >= 0.6:
                    pistas.update(_norm(a["name"]) for a in r["artists"] if a.get("name"))
            if r.get("videoId") and r.get("resultType") in ("song", "video"):
                if r["videoId"] not in vistos:
                    vistos.add(r["videoId"])
                    cands.append(_a_candidato(r, fuente, puesto))
                puesto += 1


def _aprendidas():
    try:
        with open(_APRENDIDA, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def aprender(consulta, r):
    """Recuerda que <consulta> era <r> (lo confirmó el usuario)."""
    try:
        d = _aprendidas()
        d[_norm(limpiar_consulta(consulta) or consulta)] = {"id": r["id"], "titulo": r.get("titulo", ""),
                                                            "artista": r.get("artista", ""),
                                                            "fecha": time.strftime("%Y-%m-%d %H:%M")}
        os.makedirs(os.path.dirname(_APRENDIDA), exist_ok=True)
        tmp = _APRENDIDA + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, _APRENDIDA)
    except Exception:
        pass


SEGURO = 78          # desde este puntaje se pone sin preguntar


def _es_seguro(c):
    """Puntaje alto y, si se dijo "de <artista>", que el artista calce (o que el buscador mismo lo proponga,
 o que todas las palabras pedidas estén en el título/artista/álbum: "De música ligera de Soda Stereo")."""
    if c.get("puntaje", 0) < SEGURO:
        return False
    sa = c.get("sim_artista")
    return sa is None or sa >= 60 or c.get("cobertura", 0) >= 0.9 or (c.get("pista") and c["puntaje"] >= SEGURO + 5)


def _falta_palabra(q, c):
    """True si una palabra larga y rara de lo pedido no aparece en el resultado (28-10: "el remix de Gampangali de
 Donkey Kong Bananza" ponía "DK Island Swing (Remix)" sin preguntar: calzaban el juego y "remix", no el tema)."""
    texto = set((c.get("n_titulo", "") + " " + c.get("n_artista", "") + " " + c.get("n_album", "")).split())
    if not texto:
        return False
    raras = [w for w in q.split() if len(w) >= 6 and w not in _VACIAS and not _VERSIONES.search(w)
             and w not in ("cancion", "musica", "version", "original", "oficial", "official")]
    return any(not _palabra_en(w, texto) and not any(t.startswith(w[:5]) for t in texto) for w in raras)


def buscar(consulta, alternativas=False):
    """La canción que más se parece a lo pedido: dict {id, titulo, artista, tipo, seguro, puntaje} o None
 ({"vetado": True, "artista": ...} si es de la lista negra). Solo consulta: no reproduce nada.
 Con alternativas=True agrega "otras": los siguientes mejores (para preguntar "¿o era...?")."""
    q = _norm(limpiar_consulta(consulta) or consulta)
    if not q:
        return None
    q = _ADO.sub(lambda m: m.group(1) + "ado", q)               # "a2", "hado", "usseewa de a do" -> Ado
    q = _KDA.sub("k da", q)                                     # "kda", "k-d-a" -> K/DA (04-11)
    for patron, bien in _ALIAS_CANCION:                         # "gampangali" -> "gangplank galleon" (28-10)
        q = patron.sub(bien, q)
    if (_REGUETON.search(q) and not _OLD_SCHOOL.search(q)
            and not set(_REGUETON.sub(" ", q).split()) - {"de", "del", "musica", "algo", "un", "una", "cancion",
                                                          "tema", "temazo", "el", "la", "bueno", "buen", "poco"}):
        q = "reggaeton old school"                               # "pon reguetón" (el género a secas) -> old school
    estilo = _estilo_vetado(q)                   # "pon trap (argentino)", "pon música flaite" (11-11): no se pone
    if estilo:
        return {"vetado": True, "genero": estilo, "artista": estilo.capitalize()}
    for a in _evitados():                        # si el pedido nombra a un artista vetado, no se pone nada
        if a and (" %s " % a) in (" %s " % q):
            return {"vetado": True, "artista": a.title()}
    # 26-11: "pon música de Gogol Bordello" (el artista a secas, de una sola canción) = su canción permitida
    # (Wonderlust King), no su lista de éxitos; "pon Start Wearing Purple de Gogol Bordello" sigue buscando esa
    solo_q = _ALIAS_ARTISTA.get(q, q)
    solo = _solo_cancion()
    es_solo = bool(solo.get(solo_q))
    if es_solo:
        import random
        q = "%s %s" % (random.choice(solo[solo_q]), solo_q)
    ya = _aprendidas().get(q)
    if ya and ya.get("id"):
        return dict(ya, seguro=True, puntaje=100, tipo="aprendida")
    try:
        from ytmusicapi import YTMusic
        yt = YTMusic(location="CL")  # ojo: language="es" rompe el filtro de canciones
    except Exception:
        yt = None
    if yt is not None:
        try:
            # solo un artista ("pon algo de d4vd", "pon música de Gogol Bordello"): su canción más popular
            if len(q.split()) <= 4 and not es_solo:
                art = None
                try:
                    art = (yt.search(q, filter="artists", limit=1) or [None])[0]
                except Exception:
                    pass
                nombre = _norm((art or {}).get("artist") or (art or {}).get("title") or "")
                if not (art and art.get("browseId") and nombre
                        and max(_ratio(nombre, q), _ratio(nombre, _ALIAS_ARTISTA.get(q, q))) >= 88):
                    art = None
                else:
                    # ojo: "la voz dormida" también es una banda; si el mejor resultado es una canción con ese
                    # mismo título, se pidió la canción (de Mägo de Oz), no la banda
                    try:
                        top = next((r for r in (yt.search(q, limit=3) or []) if r.get("category") == "Top result"), None)
                    except Exception:
                        top = None
                    if (top and top.get("resultType") in ("song", "video")
                            and _ratio(_titulo_limpio(top.get("title"), ""), q) >= 90
                            and _norm(", ".join(a.get("name", "") for a in top.get("artists") or [])) != nombre):
                        art = None
                if art:
                    if nombre in _evitados():
                        return {"vetado": True, "artista": art.get("artist") or art.get("title")}
                    datos_art = yt.get_artist(art["browseId"]) or {}
                    canciones = (datos_art.get("songs") or {}).get("results") or []
                    # (lista_negra2) se salta la canción si va con un invitado de la lista negra
                    # ("pon Nicky Jam" no debe poner una con J Balvin)
                    validas = [x for x in canciones if x.get("videoId") and not _VERSIONES.search(_norm(x.get("title")))
                               and not _vetado({"titulo": x.get("title") or "",
                                                "artista": ", ".join(a.get("name", "") for a in x.get("artists") or [])})]
                    # 28-10: solo canciones donde ESE artista canta ("Amar Azul" traía un "Cumbia Mix" de Gilda y
                    # otros), y si se pide el mismo artista otra vez en 3 h, la siguiente (no siempre la misma)
                    suyas = [x for x in validas
                             if any(_ratio(_norm(a.get("name", "")), nombre) >= 85 or _norm(a.get("name", "")) == nombre
                                    for a in x.get("artists") or [])] or validas
                    if suyas:
                        previa = _ULTIMO_ARTISTA.get(nombre)
                        i = 0
                        if previa and time.time() - previa[1] < 3 * 3600:
                            i = (previa[0] + 1) % min(len(suyas), 5)
                        _ULTIMO_ARTISTA[nombre] = (i, time.time())
                        c = suyas[i]
                        artistas = ", ".join(a["name"] for a in (c.get("artists") or []) if a.get("name"))
                        lista = (datos_art.get("songs") or {}).get("browseId") or ""
                        r = {"id": c["videoId"], "titulo": c.get("title", ""), "seguro": True, "puntaje": 100,
                             "artista": artistas or art.get("artist") or art.get("title") or q, "tipo": "artista"}
                        if lista.startswith("VL"):
                            r["lista"] = lista[2:]          # sigue con las canciones más escuchadas del artista
                        return r
            cands, pistas = [], set()
            consultas = [q]
            _buscar_en(yt, q, cands, pistas)
            sin_de = " ".join(w for w in q.split() if w not in ("de", "by"))

            def ranking():
                vivos = [c for c in cands if not _vetado(c)]
                for c in vivos:
                    c.pop("sim_artista", None)
                    c.pop("cobertura", None)
                    c["puntaje"] = max(_puntaje(x, c, pistas) for x in consultas)
                return sorted(vivos, key=lambda c: -c["puntaje"])

            orden = ranking()
            if not orden or not _es_seguro(orden[0]):
                # quizás Whisper escuchó mal el nombre: la corrección del propio buscador
                sugs = []
                for base in dict.fromkeys((q, sin_de)):
                    try:
                        sugs += [s for s in (yt.get_search_suggestions(base) or []) if isinstance(s, str)]
                    except Exception:
                        pass
                for s in list(dict.fromkeys(_norm(s) for s in sugs))[:2]:
                    if s and s not in consultas and _ratio(s, sin_de) >= 70 and not _VERSIONES.search(s):
                        consultas.append(s)
                        _buscar_en(yt, s, cands, pistas)
                if sin_de != q and len(consultas) == 1:
                    _buscar_en(yt, sin_de, cands, pistas)
                orden = ranking()
            if orden:
                mejor = dict(orden[0])
                mejor["seguro"] = _es_seguro(mejor) and not all(_falta_palabra(x, mejor) for x in consultas)
                if alternativas:
                    mejor["otras"] = [dict(c) for c in orden[1:4]]
                return mejor
        except Exception:
            pass
    try:
        import yt_dlp
        with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "extract_flat": True,
                               "no_warnings": True}) as y:
            d = y.extract_info("ytsearch1:" + q, download=False)
        e = (d.get("entries") or [None])[0]
        if e:
            return {"id": e["id"], "titulo": e.get("title", ""), "seguro": False, "puntaje": 0,
                    "artista": e.get("channel") or e.get("uploader") or ""}
    except Exception:
        pass
    return None


def _ventanas_brave():
    import psutil
    res = []

    def cb(h, _):
        if user32.IsWindowVisible(h):
            n = user32.GetWindowTextLengthW(h)
            if n:
                pid = wt.DWORD()
                user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
                try:
                    nombre = psutil.Process(pid.value).name().lower()
                except Exception:
                    nombre = ""
                if nombre == "brave.exe":
                    b = ctypes.create_unicode_buffer(n + 1)
                    user32.GetWindowTextW(h, b, n + 1)
                    res.append((h, b.value))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)(cb), 0)
    return res


def _titulo_ventana_ytmusic():
    for _, t in _ventanas_brave():
        if "YouTube Music" in t:
            t = t.replace(" - Brave", "")
            for suf in (" | YouTube Music", " - YouTube Music"):
                t = t.replace(suf, "")
            t = t.strip()
            return "" if t == "YouTube Music" else t
    return ""


def abrir_en_brave(url):
    """Abre la URL en Brave lanzando brave.exe con la URL como argumento (pestana nueva).
 A proposito NO se simulan teclas ni clics: escribir en ventanas es peligroso
 (el texto puede terminar en otro campo que el usuario este editando)."""
    if os.path.exists(BRAVE):
        subprocess.Popen([BRAVE, url])
    else:
        os.startfile(url)


# App de YouTube Music instalada desde Brave (la del acceso directo de la barra de tareas)
APP_PROXY = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\chrome_proxy.exe"
APP_ID = "cinhimbnkkaeohfgghhklpknlkffjgod"


def _ventanas_app():
    """Ventanas de la app de YouTube Music (no las de Brave normal, que terminan en "- Brave")."""
    import ctypes
    from ctypes import wintypes
    u = ctypes.windll.user32
    hallazgos = []

    def cb(h, _l):
        if u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(300)
            u.GetWindowTextW(h, b, 300)
            t = b.value
            if t.startswith("YouTube Music") and not t.endswith("- Brave"):
                hallazgos.append(h)
        return True
    u.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return hallazgos


def abrir_en_app(url):
    """Abre la URL en la app de YouTube Music y cierra la ventana anterior de la app (sin teclas ni clics)."""
    if not os.path.exists(APP_PROXY):
        return abrir_en_brave(url)
    import ctypes
    viejas = _ventanas_app()
    subprocess.Popen([APP_PROXY, "--profile-directory=Default", "--app-id=" + APP_ID,
                      "--app-launch-url-for-shortcuts-menu-item=" + url])
    for _ in range(40):                      # esperar a que aparezca la ventana nueva (máx. ~10 s)
        time.sleep(0.25)
        if any(h not in viejas for h in _ventanas_app()):
            break
    for h in viejas:                         # cerrar la anterior para que no se acumulen ni suenen dos
        ctypes.windll.user32.PostMessageW(h, 0x0010, 0, 0)       # WM_CLOSE


def _nombre(r):
    return f"{r['titulo']} de {r['artista']}" if r.get("artista") else r["titulo"]


# "¿Pongo X de Y?": lo que espera un sí o un no (claudia.py lo atiende con hay_pregunta() / responder())
_PREGUNTA = {"r": None, "consulta": "", "otras": [], "t": 0.0}


def hay_pregunta(segundos=40):
    return _PREGUNTA["r"] is not None and time.time() - _PREGUNTA["t"] < segundos


def olvidar_pregunta():
    _PREGUNTA.update(r=None, consulta="", otras=[], t=0.0)


def _reproducir(r):
    try:
        pausar()                             # que no suenen dos a la vez (p. ej. la pestaña de Brave)
    except Exception:
        pass
    # 28-10: con "lista" (playlist de un género o las canciones de un artista) sigue con esa lista, no con la radio
    lista = f"&list={r['lista']}" if r.get("lista") else ""
    _permitir_explicita(r)          # 26-11: otra de Gogol Bordello pedida a propósito: que la radio no la salte
    if not r.get("id") and r.get("lista"):          # tu playlist (28-10): la lista desde el principio
        abrir_en_app(f"https://music.youtube.com/watch?list={r['lista']}")
        return
    abrir_en_app(f"https://music.youtube.com/watch?v={r['id']}{lista}")


def responder(si):
    """Respuesta a "¿Pongo X de Y?". si=True: la pone y la recuerda; si=False: ofrece la siguiente opción."""
    r, consulta, otras = _PREGUNTA["r"], _PREGUNTA["consulta"], _PREGUNTA["otras"]
    if r is None:
        return None
    if si:
        olvidar_pregunta()
        if r.get("tipo") == "mi_playlist":           # "¿Pongo tu playlist X?" (28-10)
            _reproducir(r)
            return f"Poniendo tu playlist {r['titulo']}."
        aprender(consulta, r)
        _reproducir(r)
        return f"Poniendo {_nombre(r)}."
    otras = [o for o in otras if o.get("puntaje", 0) >= 55]
    if otras:
        siguiente = otras.pop(0)
        _PREGUNTA.update(r=siguiente, otras=otras, t=time.time())
        return f"¿Y {_nombre(siguiente)}?"
    olvidar_pregunta()
    return "Ya. Dime el nombre otra vez, con el artista."


def poner(consulta, confirmar=True):
    """Busca y pone la canción. Si no está segura y confirmar=True, no pone nada: pregunta "¿Pongo X de Y?"
 (la respuesta llega por responder()). Con confirmar=False (musica_cli, Claude) pone la más parecida y avisa."""
    consulta = (consulta or "").strip()
    olvidar_pregunta()
    if not consulta:
        return "¿Qué quieres que ponga?"
    p = pedido_mis_playlists(consulta)           # 28-10: "mi playlist Gaming", "mis me gusta" (tu cuenta)
    if not p and _SOLO_ME_GUSTA.match(_norm(consulta)):
        p = {"tipo": "me_gusta"}                 # 23-11: "me gusta" nunca se busca como canción: es tu lista LM
    if p:
        return mis_playlists_orden(p, confirmar=confirmar)
    g = pedido_genero(consulta)                  # 28-10: "cumbia", "música de fondo animada" = una playlist
    if g:
        return poner_genero(g)
    r = buscar(consulta, alternativas=confirmar)
    if r and r.get("vetado") and r.get("genero"):
        return f"Mm, no: {r['genero']} no lo pongo, está en tu lista de música que nunca quieres escuchar."
    if r and r.get("vetado"):
        return f"Mm, no: {r['artista']} está en tu lista de música que nunca quieres escuchar."
    if not r:
        return f"No encontré {consulta} en YouTube Music."
    if not r.get("seguro", True):
        if confirmar:
            _PREGUNTA.update(r=r, consulta=consulta, otras=r.get("otras") or [], t=time.time())
            return f"¿Pongo {_nombre(r)}?"
        _reproducir(r)
        return f"No estoy segura de haberte entendido; puse {_nombre(r)}. Si no era, dime el nombre otra vez, con el artista."
    _reproducir(r)
    return f"Poniendo {_nombre(r)}."


def poner_algo():
    """"Pon algo" / "reproduce algo" sin decir qué: si hay música en pausa la reanuda; si no, un tema de un
 artista que el usuario escucha (config.json "musica_favoritos")."""
    i = info_actual()
    if i and i.get("titulo") and not i.get("sonando"):
        return reanudar()
    if i and i.get("sonando"):
        return "Ya está sonando música. Dime qué canción quieres."
    import random
    cfg = _config()
    # 18-12: "pon música/musiquita" = un MIX con sus gustos (sus me gusta, una playlist suya o un género), no un
    # cantante. Solo si eso falla cae al artista de antes.
    try:
        for tipo, x in [o for o in elegir_musica_propia() if o[0] in ("me_gusta", "playlist", "genero")][:3]:
            if tipo == "me_gusta":
                r = mis_playlists_orden({"tipo": "me_gusta"})
            elif tipo == "playlist":
                r = _poner_mia(x)
            else:
                r = poner_genero(x)
            if r and r.startswith("Poniendo"):
                return "Te pongo un mix con tu música." if tipo == "me_gusta" else r
    except Exception:
        pass
    # 26-11: nunca un artista "de una sola canción" entero; su canción permitida sí (Wonderlust King)
    favoritos = [a for a in (cfg.get("musica_favoritos") or _FAVORITOS) if _norm(a) not in _solo_cancion(cfg)]
    favoritos += canciones_solo(cfg)
    return poner(random.choice(favoritos or _FAVORITOS), confirmar=False)


# ---------------------------------------------------------------------------------------------------------------
# "Elige tú" (17-11, "_antes_elige_tu"): a "¿Qué música te pongo?" el usuario contesta "elige tú", "lo que quieras",
# "sorpréndeme", "da igual"... Antes eso iba al intérprete/Claude (preguntaba otra cosa o abría Claude Code). Ahora
# Claude elige sola, sin tokens: tus me gusta, una playlist tuya, un artista que te gusta (favoritos +
# "lanzamientos_artistas" + los más escuchados), voz, o algo tranquilo si es de noche. Nunca la lista negra
# ("musica_evitar_artistas") ni estilos vetados (trap, urbano actual, árabe/india) ni tus playlists de reguetón.
_ELIGE_TU = re.compile(
    r"^(?:(?:ya|bueno|mmm?|eh|oye|no se|nose|ah|mm|pucha|entonces|claude|tu sabes|ehh)\s+)*"
    r"(?:"
    r"(?:elige|elije|eligela|elijela|eligelo|elijelo|escoge|escogela|escogelo|decide|decidelo|decidela|"
    r"pon|ponme|ponla|ponlo|dale con|tira)(?:\s+tu|\s+vos)(?:\s+(?:misma|nomas|no mas|po|que quieras|cual))?|"
    r"tu (?:elige|elije|eligela|elijela|escoge|decide|decides|eliges|escoges|sabras|sabes|veras|ves)(?:\s+(?:po|nomas))?|"
    r"(?:pon(?:me|le)?\s+)?(?:lo|la|el) que (?:tu )?(?:quieras|prefieras|te guste|tu elijas|elijas|se te ocurra|sea)|"
    r"(?:lo|la|el) que (?:tu )?(?:quieras|prefieras|te guste|elijas) (?:tu|vos)|"
    r"sorprendeme|sorprendeme tu|cualquiera|cualquier cosa|cualquier cancion|da igual|me da igual|me da lo mismo|"
    r"da lo mismo|lo mismo da|me es indiferente|no importa|no me importa|"
    r"(?:pon(?:me|le)?\s+)?algo que (?:a ti )?te guste(?: a ti)?|(?:pon(?:me|le)?\s+)?lo que sea|"
    r"(?:a tu|tu) (?:gusto|eleccion|criterio)|como tu quieras|como quieras|lo que tu digas|"
    r"(?:pon(?:me|le)?\s+)?(?:una|la) que te guste(?: a ti)?|(?:pon(?:me|le)?\s+)?tu favorita"
    r")"
    r"(?:\s+(?:po|porfa|por favor|nomas|no mas|claude|mejor|ya|entonces))*$")
# "pon música, elige tú" en una sola frase
_ELIGE_TU_JUNTO = re.compile(
    r"^(?:(?:oye|ya|ahora|y|claude|porfa|por favor)\s+)*"
    r"(?:pon(?:me|le|e)?|coloca(?:me)?|reproduce|quiero escuchar|quiero oir)\s+"
    r"(?:algo de |alguna |una )?(?:musica|cancion|canciones|algo|temas)\s+(?:y\s+)?(?P<r>.+)$")
_ELIGE_TU_MUSICA = re.compile(       # "elige tú la música", "elige tú qué ponemos", "sorpréndeme con la música"
    r"^(?:(?:oye|ya|ahora|claude)\s+)*(?:(?:elige|escoge|decide)(?:\s+tu)?|tu (?:elige|escoge|decide)|sorprendeme)\s+"
    r"(?:con\s+)?(?:la musica|que (?:musica|cancion)?\s*(?:pongo|ponemos|escuchamos|suena|poner)|una cancion|"
    r"que escuchamos|que ponemos|la cancion|algo para escuchar)(?:\s+(?:po|porfa|por favor|claude))*$")


def es_elige_tu(texto):
    """True si la RESPUESTA (a "¿Qué música te pongo?") deja que Claude elija: "elige tú", "lo que quieras",
 "sorpréndeme", "da igual", "pon lo que sea"... (sin red)."""
    n = _norm(texto)
    return bool(n) and len(n.split()) <= 9 and bool(_ELIGE_TU.match(n))


def pedido_elige_tu(texto):
    """True si UNA frase pide música y que Claude elija: "pon música, elige tú", "ponme algo, lo que quieras",
 "elige tú la música" (sin red)."""
    n = _norm(texto)
    if not n or len(n.split()) > 12:
        return False
    if _ELIGE_TU_MUSICA.match(n):
        return True
    m = _ELIGE_TU_JUNTO.match(n)
    return bool(m and _ELIGE_TU.match(m.group("r")))


_ELECCION_ULTIMAS = []        # lo último que eligió (para variar)
_ELECCION_DICHO = {           # cómo lo dice según la personalidad (la clave es pers_activa() de claudia.py)
    "normal": "Entonces elijo yo:",
    "tsundere": "Hmph, ya que no te decides, elijo yo:",
    "yandere": "Yo sé lo que te gusta, mi amor. Elijo yo:",
    "brujita": "Je, je, dejo que la magia elija:",
    "sensei": "Muy bien, elijo yo:",
    "kuudere": "Elijo yo.",
    "genki": "¡Yay, elijo yo!",
    "mayordoma": "Con gusto elijo por usted, mi señor:",
    "claude": "Lo pensé un poco y elijo esta:",
}


def _artista_permitido(a):
    n = _norm(a)
    return (bool(n) and not _vetado({"artista": a}) and not _estilo_vetado(n, solo_genero=False)
            and not _solo_artista({"artista": a}))      # 26-11: Gogol Bordello entero no (solo Wonderlust King)


def elegir_musica_propia(hora=None, azar=None, cfg=None, escuchados=None, playlists=None):
    """Arma la lista de opciones (en orden de prueba) para "elige tú", sin red. Cada opción es
 ("artista", nombre) | ("me_gusta", None) | ("playlist", {nombre, id}) | ("genero", consulta) |
 ("cancion", "wonderlust king gogol bordello") (26-11: la canción permitida de un artista de una sola canción).
 Varía al azar y deja al final lo que eligió hace poco."""
    import random
    rnd = azar or random
    cfg = _config() if cfg is None else cfg
    h = time.localtime().tm_hour if hora is None else int(hora)
    noche = h >= 23 or h < 7
    # artistas: favoritos + "lanzamientos_artistas" + más escuchados (diario de Claude / Wrapped)
    artistas = list(cfg.get("musica_favoritos") or _FAVORITOS)
    artistas += [a for a in (cfg.get("lanzamientos_artistas") or []) if isinstance(a, str)]
    if escuchados is None:
        try:
            import lanzamientos
            escuchados = lanzamientos.mas_escuchados(8)
        except Exception:
            escuchados = []
    artistas += list(escuchados or [])
    vistos, permitidos = set(), []
    for a in artistas:
        c = _norm(a)
        if c and c not in vistos and _artista_permitido(a):
            vistos.add(c)
            permitidos.append(str(a).strip())
    # tus playlists guardadas (nunca las de reguetón/trap ni la de "Música que te gustó", que va aparte)
    if playlists is None:
        playlists = _guardadas()["playlists"]
    mias = [p for p in (playlists or []) if isinstance(p, dict) and p.get("id") not in ("LM", "SS", "SE")
            and p.get("nombre") and not re.search(r"regg?a?eton|reguet|trap|urbano|perreo|flaite",
                                                  _norm(p["nombre"]))
            and not _vetado({"titulo": p["nombre"]})]
    # pesos: artista 5, me gusta 2, playlist tuya 1, voz 1, de noche algo tranquilo 3
    bolsa = [("artista", a) for a in permitidos]
    peso = {"artista": 5.0 / max(1, len(permitidos)), "me_gusta": 2.0, "playlist": 1.0 / max(1, len(mias)),
            "genero": 1.0}
    bolsa += [("me_gusta", None)] + [("playlist", p) for p in mias] + [("genero", "voz")]
    # 26-11: canciones sueltas de artistas "de una sola canción" (Wonderlust King): de vez en cuando
    canciones = canciones_solo(cfg)
    bolsa += [("cancion", c) for c in canciones]
    peso["cancion"] = 0.6 / max(1, len(canciones))
    if noche:
        bolsa.append(("genero", "musica tranquila"))
        peso_noche = 3.0
    else:
        peso_noche = 0.0
    ultimas = [str(x) for x in _ELECCION_ULTIMAS[-3:]]

    def clave(o):
        return "%s:%s" % (o[0], o[1]["nombre"] if isinstance(o[1], dict) else o[1])

    def w(o):
        if o == ("genero", "musica tranquila"):
            return peso_noche
        return peso[o[0]]
    # orden ponderado al azar (Efraimidis-Spirakis), lo reciente al final
    orden = sorted(bolsa, key=lambda o: -(rnd.random() ** (1.0 / max(w(o), 1e-6))))
    orden.sort(key=lambda o: clave(o) in ultimas)
    return orden


def poner_eleccion_propia(personalidad=None):
    """"Elige tú": Claude elige y pone la música sin volver a preguntar. Devuelve la frase a decir."""
    olvidar_pregunta()
    pre = _ELECCION_DICHO.get(str(personalidad or "normal"), _ELECCION_DICHO["normal"])
    ultimo = None
    for o in elegir_musica_propia()[:4]:
        tipo, x = o
        try:
            if tipo in ("artista", "cancion"):             # 26-11: "cancion" = Wonderlust King y parecidas
                r = poner(x, confirmar=False)
            elif tipo == "me_gusta":
                r = mis_playlists_orden({"tipo": "me_gusta"})
            elif tipo == "playlist":
                r = _poner_mia(x)
            else:
                r = poner_genero(x)
        except Exception as e:                            # pragma: no cover (sin internet, etc.)
            r = "No pude: %s" % str(e)[:80]
        ultimo = r
        if r and r.startswith("Poniendo"):
            _ELECCION_ULTIMAS.append("%s:%s" % (tipo, x["nombre"] if isinstance(x, dict) else x))
            del _ELECCION_ULTIMAS[:-6]
            d = "te pongo" + r[len("Poniendo"):]              # "Poniendo X de Y." -> "te pongo X de Y."
            if not pre.endswith(":"):
                d = d[0].upper() + d[1:]
            return "%s %s" % (pre, d)
    return ultimo or "No encontré nada para poner. Dime un artista o una canción."


# ---------------------------------------------------------------------------------------------------------------
# Cambio de ánimo (11-11, "_antes_energia"): "quiero algo con más energía", "algo más movido", "sube la energía",
# "algo más tranquilo", "baja la energía", "algo para entrenar". Antes "quiero algo con más energía" iba al
# intérprete (Haiku), que a veces solo preguntaba. Ahora es local: pone una playlist de ese ánimo (la misma búsqueda
# que "pon música animada"), suene o no algo. Respeta la lista negra igual que poner_genero (_LISTA_EVITAR quita
# trap/reguetón/urbano de las listas y "musica_saltar_vetados" salta lo vetado de la radio).
_ANIMO_SUBE = (r"(?:energia|energica|energico|energeticas?|energeticos?|movid[oa]s?|animad[oa]s?|prendid[oa]s?|"
               r"alegres?|arriba|power|intens[oa]s?|rapid[oa]s?|bailable|ritmo|buena onda)")
_ANIMO_BAJA = r"(?:tranquil[oa]s?|relajad[oa]s?|calmad[oa]s?|lent[oa]s?|chill|relax|suave)"
_ANIMO_GYM = r"(?:entrenar|el gym|el gimnasio|gym|gimnasio|hacer ejercicio|ejercicio|correr|hacer pesas|pesas|el entrenamiento)"
_ANIMO_INICIO = (r"^(?:(?:oye|ya|ahora|y|claude|porfa|por favor|mejor|pucha|no se|onda)\s+)*"
                 r"(?:(?:quiero|quisiera|necesito|dame|ponme|pon|pone|ponle|ponte|me pones|me pongai|puedes poner|"
                 r"podrias poner|me puedes poner|cambia a|cambiala a|cambia la musica a|cambia por|tirate|tira|"
                 r"pasa a|pasate a)\s+)?")
# 26-11 (_antes_ordenes_router_20261126): "pon música de fondo un poco más animada" (iba al intérprete)
_ANIMO_COSA = (r"(?:(?:algo|musica|una cancion|canciones|temas|otra cosa|otra musica|una playlist|una lista)"
               r"(?:\s+de fondo)?\s+)")
_ANIMO_FIN = r"(?:\s+(?:po|porfa|por favor|pls|ahora|ya|mejor))*$"
_PEDIDO_ANIMO = (
    ("animada", re.compile(_ANIMO_INICIO + _ANIMO_COSA + r"?(?:con\s+)?(?:un poco\s+|un poquito\s+)?(?:mas|harta)\s+"
                           + _ANIMO_SUBE + _ANIMO_FIN)),
    ("animada", re.compile(r"^(?:(?:oye|ya|ahora|claude)\s+)*(?:sube|subele|subamos|aumenta|levanta|levantale)\s+"
                           r"(?:un poco\s+)?(?:la\s+)?(?:energia|onda|vibra|animo)(?:\s+de la musica)?" + _ANIMO_FIN)),
    # 16-11: sin "más": "pon algo movido", "ponme música alegre", "algo con energía", "algo bien prendido"
    ("animada", re.compile(_ANIMO_INICIO + _ANIMO_COSA + r"(?:bien\s+|harto\s+)?(?:con\s+(?:harta\s+)?energia|"
                           r"movid[oa]s?|animad[oa]s?|alegres?|energic[oa]s?|prendid[oa]s?|bailables?)" + _ANIMO_FIN)),
    # 16-11: "pon música para despertar", "algo para despertarme", "música pa arrancar el día"
    ("animada", re.compile(_ANIMO_INICIO + _ANIMO_COSA + r"?(?:para|pa)\s+(?:despertar(?:me|nos|se)?|"
                           r"despabilar(?:me|nos)?|levantar(?:me|nos)|arrancar el dia|empezar el dia|partir el dia)"
                           + _ANIMO_FIN)),
    ("tranquila", re.compile(_ANIMO_INICIO + _ANIMO_COSA + r"(?:un poco\s+|un poquito\s+)?mas\s+" + _ANIMO_BAJA
                             + _ANIMO_FIN)),
    ("tranquila", re.compile(r"^(?:(?:oye|ya|ahora|claude)\s+)*(?:baja|bajale|bajemos|calma)\s+(?:un poco\s+)?"
                             r"(?:la\s+)?(?:energia|onda|vibra)(?:\s+de la musica)?" + _ANIMO_FIN)),
    ("gym", re.compile(_ANIMO_INICIO + _ANIMO_COSA + r"?(?:para|pa|pal)\s+" + _ANIMO_GYM + _ANIMO_FIN)),
    ("gym", re.compile(r"^(?:(?:oye|ya|ahora|claude)\s+)*(?:voy a|me voy a|vamos a)\s+(?:entrenar|hacer ejercicio|"
                       r"correr|ir al gym)\s+(?:pon|ponme|dame)\s+" + _ANIMO_COSA + r"?(?:musica|algo)?" + _ANIMO_FIN)),
)
# lo que se busca y cómo se dice
_ANIMO_PEDIDO = {"animada": ("musica electronica", "algo con más energía"),   # 16-11: ver _ANIMO_MOVIDO
                 "tranquila": ("musica tranquila", "algo más tranquilo"),
                 "gym": ("musica para entrenar", "algo para entrenar")}


def pedido_animo(texto):
    """'animada' | 'tranquila' | 'gym' si la frase pide cambiar el ánimo de la música; si no, None (sin red)."""
    n = _norm(texto)
    if not n:
        return None
    for animo, rx in _PEDIDO_ANIMO:
        if rx.match(n):
            return animo
    return None


# 16-11 ("_antes_musica_movida"): "movido / con energía / alegre / para despertar" = electrónica, cumbia o rock
# (lo dijo el usuario), variando entre esos. Antes buscaba "happy upbeat music" y salió "Feelin' Good: Bollywood".
_ANIMO_MOVIDO = (("musica electronica", "algo con más energía, electrónica"),
                 ("cumbia", "algo con más energía, cumbia"),
                 ("rock", "algo con más energía, rock"))
_ANIMO_ULTIMO = {}


def opciones_animo(animo, al_azar=True):
    """Lista de (búsqueda, cómo se dice) a probar en orden para ese ánimo. 'animada' = electrónica, cumbia y rock
 revueltos, con el último que sonó al final (así varía)."""
    if animo != "animada":
        return [_ANIMO_PEDIDO.get(animo, _ANIMO_PEDIDO["tranquila"])]
    ops = list(_ANIMO_MOVIDO)
    if al_azar:
        import random
        random.shuffle(ops)
        ultimo = _ANIMO_ULTIMO.get(animo)
        ops.sort(key=lambda o: o[0] == ultimo)
    return ops


def cambiar_animo(animo):
    """Pone una playlist del ánimo pedido (haya o no música sonando)."""
    r = None
    for busca, dicho in opciones_animo(animo):
        r = poner_genero(busca)
        if r and r.startswith("Poniendo la lista"):
            _ANIMO_ULTIMO[animo] = busca
            return f"Va, {dicho}. {r}"
        if not (r and r.startswith("No encontré")):
            return r
    return r


# ---------------------------------------------------------------------------------------------------------------
# Géneros, estados de ánimo y playlists (28-10, "el entendimiento de música"): "ponte unos cumbiones", "pon música
# de fondo un poco más animada", "mejores temas de cumbia orientados a argentina y chile, una playlist", "pon algo
# tranquilo". Antes se buscaba una CANCIÓN con ese nombre ("Fondo" de Lbenj, "animada" de hvccg, "Un Cumbión
# Dolido"); ahora se pone una playlist de YouTube Music de ese género/ánimo (la oficial de YouTube Music si calza).
# Solo si TODAS las palabras son de género/ánimo/país/época/relleno: "Cumbia con la luna" sigue siendo una canción.

# grupo -> (palabras dichas, claves para comparar con el título de la playlist)
_GENEROS = {
    "cumbia": ("cumbia cumbias cumbion cumbiones cumbiaton cumbiecita cumbiecitas cumbiera cumbieras", "cumbia"),
    "salsa": ("salsa salsas salsita salsitas salsera", "salsa"),
    "bachata": ("bachata bachatas", "bachata"),
    "merengue": ("merengue merengues", "merengue"),
    "rock": ("rock rocks rockcito rockero rockera rockeras rockeros", "rock"),
    "metal": ("metal metalero metalera heavy", "metal heavy"),
    "pop": ("pop", "pop"),
    "jazz": ("jazz", "jazz"),
    "blues": ("blues", "blues"),
    "lofi": ("lofi", "lofi lo-fi"),
    "electronica": ("electronica electronico electro edm techno house", "electr edm techno house dance"),
    "clasica": ("clasica", "classical clasica"),
    "tango": ("tango tangos", "tango"),
    "cueca": ("cueca cuecas", "cueca"),
    "bolero": ("bolero boleros", "bolero"),
    "ranchera": ("ranchera rancheras mariachi mariachis", "ranchera mariachi mexican"),
    "balada": ("balada baladas", "balada ballad"),
    "punk": ("punk", "punk"),
    "indie": ("indie", "indie"),
    "folk": ("folk", "folk"),
    "reggae": ("reggae", "reggae"),
    "ska": ("ska", "ska"),
    "anime": ("anime", "anime"),
    "voz": ("voz", "voz claude"),
    "kpop": ("kpop", "k-pop kpop"),
    "jpop": ("jpop", "j-pop jpop japanese"),
    "synthwave": ("synthwave", "synthwave synth retrowave"),
    "disco": ("disco", "disco"),
    "funk": ("funk", "funk"),
    "rap": ("rap", "rap hip"),
    "hiphop": ("hiphop", "hip hop hiphop"),
    "tropical": ("tropical tropicales", "tropical"),
    "sonidera": ("sonidera sonideras", "sonider"),
    "grunge": ("grunge", "grunge"),
    "flamenco": ("flamenco", "flamenco"),
    "reggaeton": ("reggaeton regueton reguetton reggeaton perreo", "reggaeton regueton"),
    "soundtrack": ("soundtrack soundtracks ost videojuegos", "soundtrack ost game"),
}
# estados de ánimo: palabras dichas, búsqueda (en inglés: en castellano YouTube Music devuelve listas brasileñas o
# infantiles) y claves del título
_ANIMOS = {
    "animada": ("animado animada animados animadas alegre alegres movido movida movidos movidas feliz felices prendido "
                "prendida prendidas energia energica energico energeticas energetica bailable bailables upbeat happy "
                "arriba animo", "happy upbeat", "happy upbeat feel alegre animad energ party fiesta good"),
    "tranquila": ("tranquilo tranquila tranquilos tranquilas relajado relajada relajados relajadas relajante relajantes "
                  "suave suaves calma calmado calmada calmadas chill relax lenta lentas", "chill relaxing",
                  "chill relax calm tranquil relaj soft mellow acoustic"),
    "estudiar": ("estudiar concentrarme concentrarse concentracion trabajar focus leer programar", "focus study",
                 "focus study estudi concentr lofi deep reading"),
    "dormir": ("dormir sueno dormirme", "sleep", "sleep dormir calm"),
    "triste": ("triste tristes sad melancolica melancolicas despecho bajon", "sad songs",
               "sad triste heartbreak despecho melanc"),
    "romantica": ("romantica romanticas romantico romanticos amor enamorados enamorarse", "romantic love songs",
                  "romant love amor"),
    "fiesta": ("fiesta fiestas carrete carretear previa bailar party fiestera fiesteras perrear", "party hits",
               "party fiesta previa dance bailar carrete"),
    "epica": ("epica epicas epico epicos", "epic", "epic epica"),
    "gym": ("gym gimnasio entrenar ejercicio correr workout pesas", "workout", "workout gym training entren motiv"),
    "fondo": ("fondo ambiente background", "background", "background fondo ambient instrumental focus chill"),
}
# país, época y estilo: se agregan a la búsqueda y cuentan al comparar títulos
_MODIFICADORES = {
    "argentina": ("argentina argentino argentinas argentinos", "argentin"),
    "chile": ("chile chilena chileno chilenas chilenos nacional", "chile"),
    "latina": ("latina latino latinas latinos latinoamericana", "latin"),
    "mexicana": ("mexicana mexicano mexicanas mexicanos mexico", "mexic"),
    "peruana": ("peruana peruano peruanas peruanos peru", "peru"),
    "colombiana": ("colombiana colombiano colombianas colombianos colombia", "colombia"),
    "espanol": ("espanol espanola espanolas", "espanol spanish"),
    "ingles": ("ingles", "ingles english"),
    "japonesa": ("japonesa japones japonesas japan", "japan japon"),
    "coreana": ("coreana coreano corea", "korea corea"),
    "60": ("60 60s sesenta sesentas", "60"),
    "70": ("70 70s setenta setentas setentera", "70"),
    "80": ("80 80s ochenta ochentas ochentera ochenteras", "80"),
    "90": ("90 90s noventa noventas noventera noventeras", "90"),
    "2000": ("2000 2000s dosmil", "2000"),
    "antiguas": ("antigua antiguas antiguo antiguos vieja viejas viejo viejos viejita viejitas clasicos clasicas "
                 "retro oldschool recuerdo", "antigu viej clasic classic old recuerdo retro"),
    "nuevas": ("nueva nuevas nuevo nuevos actual actuales 2024 2025 2026 moda", "2025 2026 nuev new hits actual"),
    "villera": ("villera villeras", "villera"),
    "santafesina": ("santafesina santafesinas", "santafesin"),
    "instrumental": ("instrumental instrumentales", "instrumental"),
    "acustica": ("acustica acusticas acustico", "acoustic acustic"),
    "envivo": ("vivo", "vivo live"),
}
# palabras que no cambian la búsqueda ("ponte unos buenos temas de ... una playlist")
_RELLENO_LISTA = set((
    "pon ponme ponte pone ponle coloca colocame reproduce reproduceme toca tocame dale quiero escuchar oir "
    "unos unas un una algo de del la el los las lo y e con para por que sea sean a al en sus mis esas esos esa ese "
    "musica musicas cancion canciones tema temas temazo temazos playlist playlists lista listas mix mixes enganchado "
    "enganchados exitos hits mejores mejor buena buenas buenos buen top poco mas bien harto onda estilo tipo orientado "
    "orientados orientada orientadas variada variadas variado seleccion recopilacion genero rico ricos weno po porfa "
    "favor ahora otra otro bonita bonitas lindas lindo linda pa pal hacia bacan bacanes").split())
_PALABRAS_LISTA = {"musica", "musicas", "canciones", "temas", "temazos", "playlist", "playlists", "lista", "listas",
                   "mix", "mixes", "enganchado", "enganchados", "exitos", "hits"}
_EXPLICITA = {"playlist", "playlists", "mix", "mixes", "enganchado", "enganchados", "lista", "listas"}


def _indice(tabla):
    return {w: k for k, v in tabla.items() for w in v[0].split()}


_IX_GENERO, _IX_ANIMO, _IX_MOD = _indice(_GENEROS), _indice(_ANIMOS), _indice(_MODIFICADORES)
# títulos de playlists que nunca convienen si no se piden
_LISTA_EVITAR = re.compile(r"\b(?:infantil(?:es)?|kids|children|ninos|cristian[ao]s?|alabanzas?|gospel|louvor(?:es)?|"
                           r"karaoke|trap|reggaeton|regueton|urbano|tiktok|8d|slowed|nightcore)\b")


def pedido_genero(texto):
    """Si lo pedido es un género / ánimo / playlist (no una canción ni un artista): dict con la búsqueda
 {"q", "grupos": [[claves]...], "nombre", "explicita"}; si no, None. Sin red: solo mira las palabras."""
    n = _norm(texto)
    n = re.sub(r"\blo ?-? ?fi\b", "lofi", n)
    n = re.sub(r"\bk ?-? ?pop\b", "kpop", n)
    n = re.sub(r"\bj ?-? ?pop\b", "jpop", n)
    n = re.sub(r"\bhip ?-? ?hop\b", "hiphop", n)
    n = re.sub(r"\bold ?school\b", "oldschool", n)
    n = re.sub(r"\bde (?:los )?(\d0)s?\b", r"\1", n)
    n = re.sub(r"\bpor favor\b|\ben youtube music\b|\bde youtube music\b|\byoutube music\b", " ", n)
    w = n.split()
    if not w:
        return None
    generos, animos, mods, desconocidas = [], [], [], []
    for x in w:
        if x in _IX_GENERO:
            generos.append(_IX_GENERO[x]) if _IX_GENERO[x] not in generos else None
        elif x in _IX_ANIMO:
            animos.append(_IX_ANIMO[x]) if _IX_ANIMO[x] not in animos else None
        elif x in _IX_MOD:
            mods.append(_IX_MOD[x]) if _IX_MOD[x] not in mods else None
        elif x in _RELLENO_LISTA:
            continue
        else:
            desconocidas.append(x)
    explicita = bool(_EXPLICITA & set(w))
    lista = bool(_PALABRAS_LISTA & set(w))
    if "trap" in desconocidas:
        return None                                   # buscar() lo niega (lista negra)
    if desconocidas:
        # "una playlist de Santaferia", "mix de Mägo de Oz": playlist explícita de algo con nombre
        if not explicita or len(desconocidas) > 5:
            return None
        nombre = " ".join(x for x in w if x not in _RELLENO_LISTA or x in ("de", "y"))
        nombre = re.sub(r"^(?:de |y )+|(?: de| y)+$", "", nombre).strip()
        return {"q": " ".join(desconocidas + generos + mods),
                "grupos": [[x] for x in desconocidas] + [_GENEROS[g][1].split() for g in generos],
                "nombre": nombre, "explicita": True, "con_nombre": True}
    if not generos and not animos and not (lista and mods):
        return None                                   # "pon algo", "pon música": eso es poner_algo()
    if "reggaeton" in generos and "antiguas" not in mods:
        mods.append("antiguas")                       # el usuario solo escucha el reguetón old school
    partes = []
    for g in generos:
        partes.append({"reggaeton": "reggaeton old school", "kpop": "k-pop", "jpop": "j-pop",
                       "hiphop": "hip hop", "soundtrack": "video game soundtrack"}.get(g, g))
    animos.sort(key=lambda a: a == "fondo")           # "fondo" al final: "happy upbeat background music"
    if generos:
        partes += [a for a in animos]                 # "cumbia romántica", "rock tranquilo": en castellano
    elif animos:
        partes += [_ANIMOS[a][1] for a in animos]     # "música de fondo animada" -> "happy upbeat background"
    else:                                             # "música chilena", "éxitos de los 90": en castellano
        partes.append("musica")
    for m in mods:
        if m == "antiguas":
            partes.append("old hits" if animos and not generos else "clasicos")
        elif m == "nuevas":
            partes.append("2026")
        elif m == "envivo":
            partes.append("en vivo")
        elif m.isdigit() and m != "2000" and not generos and not animos:
            partes.append("de los %s" % m)
        else:
            partes.append(m)
    q = " ".join(partes)
    if animos and not generos and not re.search(r"\b(songs|hits|music)\b", q):
        q += " music"
    grupos = ([_GENEROS[g][1].split() for g in generos] + [_ANIMOS[a][2].split() for a in animos] +
              [_MODIFICADORES[m][1].split() for m in mods if m not in ("antiguas", "nuevas")])
    nombre = " ".join(x for x in w if x not in _RELLENO_LISTA or x in ("de", "y"))
    nombre = re.sub(r"^(?:de |y )+|(?: de| y)+$", "", nombre).strip()
    # 28-10 (2.º pedido): "ponte unos cumbiones" = cumbia en general (lista amplia, no "Cumbia Santafesina");
    # con algo más ("cumbia argentina", "de los 90", "santafesina", "romántica") se respeta eso
    amplio = bool(generos) and not animos and not mods
    return {"q": q, "grupos": grupos, "nombre": nombre or q, "explicita": explicita, "amplio": amplio}


def _clave_en(k, palabras):
    return any(p.startswith(k) or (len(k) >= 5 and _ratio(p[:len(k) + 2], k) >= 85) for p in palabras)


def _puntaje_lista(g, r, puesto, oficial):
    tw = _norm(r.get("title") or "").split()
    if not tw:
        return -100.0
    grupos = g.get("grupos") or []
    cubre = sum(1 for claves in grupos if any(_clave_en(k, tw) for k in claves)) / max(1, len(grupos))
    p = 100.0 * cubre + (12 if oficial else 0) - 2 * puesto
    t = " ".join(tw)
    if _LISTA_EVITAR.search(t) and not _LISTA_EVITAR.search(_norm(g.get("q", "") + " " + g.get("nombre", ""))):
        p -= 50
    if any(a and (" %s " % a) in (" %s " % t) for a in _evitados()):
        p -= 60
    if (_LEJANO.search(t) or _ESCRITURA_LEJANA.search(r.get("title") or "")) and not _LEJANO.search(
            _norm(g.get("q", "") + " " + g.get("nombre", ""))):
        p -= 200                                         # 16-11: "Feelin' Good: Bollywood", listas árabes: nunca
    if g.get("amplio"):
        # género a secas: castiga cada palabra que lo achica ("Santafesina", "Villera", "Argentina", "Romántica")
        claves = [k for c in grupos for k in c]
        extra = [w for w in tw if not w.isdigit() and w not in _GENERICAS and not _clave_en_lista(w, claves)]
        p -= min(60, 25 * len(extra))
        # un año o una década también la achica ("Cumbia Hits 2024" trae urbano de ese año): prefiere las de siempre
        p -= min(16, 8 * len([w for w in tw if w.isdigit() or re.match(r"^\d0s$", w)]))
    return p


# palabras de títulos de playlists que no achican el género ("Cumbia Hits", "Lo mejor de la cumbia", "Rock Classics")
_GENERICAS = set(("hits hit classics classic clasicos clasicas clasico exitos exito mix mixes top best lo mejor mejores "
                  "de del la las los el the of essentials esenciales esencial todos todas tiempos all time songs "
                  "canciones playlist en y and grandes greatest bailables bailable para pa siempre puros pura puras "
                  "enganchados enganchado temas temazos s megamix variado variados variadas mas sonadas "
                  "escuchadas populares").split())


def _clave_en_lista(w, claves):
    return any(w.startswith(k) or k.startswith(w) for k in claves if k)


def buscar_lista(g, al_azar=True):
    """La mejor playlist para el pedido g (de pedido_genero): {"lista", "titulo", "autor", "id" (1.ª canción),
 "puntaje"} o None. Solo consulta: no reproduce nada. Salta listas con muchos artistas de la lista negra."""
    try:
        from ytmusicapi import YTMusic
        yt = YTMusic(location="CL")
    except Exception:
        return None
    cands, vistos = [], set()
    busquedas = [(g["q"], "featured_playlists", True), (g["q"], "community_playlists", False)]
    if g.get("amplio"):                                 # género a secas: también "<género> éxitos" (listas amplias)
        busquedas.append((g["q"] + " exitos", "featured_playlists", True))
    for consulta, filtro, oficial in busquedas:
        try:
            res = yt.search(consulta, filter=filtro, limit=8) or []
        except Exception:
            res = []
        for i, r in enumerate(res[:8]):
            bid = r.get("browseId") or ""
            lid = r.get("playlistId") or (bid[2:] if bid.startswith("VL") else bid)
            if lid and lid not in vistos:
                vistos.add(lid)
                cands.append({"lista": lid, "titulo": r.get("title") or "", "autor": r.get("author") or "",
                              "oficial": oficial, "puntaje": _puntaje_lista(g, r, i, oficial)})
    cands.sort(key=lambda c: -c["puntaje"])
    if not cands or cands[0]["puntaje"] < 30:
        return None
    import random
    mejor = cands[0]["puntaje"]
    cerca = [c for c in cands[:3] if c["puntaje"] >= mejor - 8]
    if al_azar and len(cerca) > 1:                      # "pon cumbia" dos veces no da siempre la misma lista
        random.shuffle(cerca)
    amplio = g.get("amplio")
    elegidas = []                                       # (cuántas de la lista negra, desempate, c, buenas)
    for c in cerca + [c for c in cands if c not in cerca][:3]:
        if c["puntaje"] < 30 or (amplio and (len(elegidas) >= 3 or c["puntaje"] < mejor - 20)):
            break
        try:
            pistas = (yt.get_playlist(c["lista"], limit=100 if amplio else 30) or {}).get("tracks") or []
        except Exception:
            pistas = []
        buenas, malas = [], 0
        for t in pistas:
            if not t.get("videoId"):
                continue
            r = {"titulo": t.get("title") or "", "artista": ", ".join(a.get("name", "") for a in t.get("artists") or [])}
            if _vetado(r):
                malas += 1
            elif not _no_recomendar(r):                 # 26-11: ni otras de Gogol Bordello para partir
                buenas.append(t)
        if not buenas or malas > 0.35 * (malas + len(buenas)):
            continue                                    # vacía o llena de la lista negra: la siguiente
        if amplio:
            # género a secas: de las listas parecidas, la con menos artistas de la lista negra (la "Cumbia Hits
            # 2025" trae urbano actual), y parte en una canción al azar de toda la lista (variado)
            elegidas.append((malas / (malas + len(buenas)), random.random() if al_azar else 0, c, buenas))
            continue
        primera = random.choice(buenas[:5]) if al_azar else buenas[0]
        return dict(c, id=primera["videoId"], primera=primera.get("title") or "")
    if elegidas:
        elegidas.sort(key=lambda x: (round(x[0], 2), -round(x[2]["puntaje"] / 4), x[1]))
        _, _, c, buenas = elegidas[0]
        primera = random.choice(buenas) if al_azar else buenas[0]
        return dict(c, id=primera["videoId"], primera=primera.get("title") or "")
    return None


def poner_genero(texto):
    """"pon cumbia", "música de fondo animada", "una playlist de cumbia argentina": pone una playlist."""
    g = pedido_genero(texto) if isinstance(texto, str) else texto
    if not g:
        return poner(texto)
    estilo = _estilo_vetado(_norm(g["q"]), solo_genero=False)   # trap; urbano/"flaite" y reguetón actual (11-11)
    if estilo:
        return f"Mm, no: {estilo} no lo pongo, está en tu lista de música que nunca quieres escuchar."
    olvidar_pregunta()
    if g.get("explicita"):                              # "pon la playlist Gaming": si tienes una así, la tuya
        mia = mi_playlist_con_nombre(g.get("nombre") or "")
        if mia:
            return _poner_mia(mia)
    r = buscar_lista(g)
    if not r:
        if g.get("con_nombre"):
            return poner(g["nombre"])                   # "playlist de Santaferia" sin lista: sus canciones
        return f"No encontré una lista de {g['nombre']} en YouTube Music."
    _reproducir(r)
    return f"Poniendo la lista {r['titulo']}."


# ---------------------------------------------------------------------------------------------------------------
# TUS playlists de YouTube Music (28-10): "pon mi playlist Gaming", "pon mis me gusta", "¿qué playlists tengo?".
# Sin credenciales: la extensión de Claude en Brave (brave_claude, acción "ytm_playlists", SOLO LECTURA y dirección fija)
# abre music.youtube.com/library/playlists en una pestaña de fondo con la sesión que Brave ya tiene, lee nombre + id
# de cada lista y la cierra. Aquí se guarda solo eso (nombre e id; nada de cookies) en memoria\playlists_ytm.json.
# Nunca crea, borra ni cambia playlists. Para poner una: la app de YouTube Music con watch?list=<id>.
_MIS_PLAYLISTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "memoria", "playlists_ytm.json")
MIS_PLAYLISTS_HORAS = 12          # se vuelven a leer si la copia guardada es más vieja (o si no aparece la pedida)
_ME_GUSTA = {"nombre": "Música que te gustó", "id": "LM"}

_V = r"(?:pon(?:me|le|e|te)?|coloca(?:me)?|reproduce(?:me)?|toca(?:me)?|dale|quiero escuchar|quiero oir|escuchar|abre)"
_MIS_LISTAR = re.compile(
    r"^(?:y )?(?:(?:que|cuales|cuantas) (?:son )?(?:las )?(?:playlists?|listas?)(?: de reproduccion)?(?: de youtube music)?"
    r" (?:tengo|hay en mi cuenta|tengo en youtube music)|(?:dime|muestrame|leeme|nombrame|lee) (?:las |cuales son )?"
    r"(?:mis|tus) playlists?|(?:cuales|que) son (?:mis|tus) playlists?|(?:mis|tus) playlists?)(?: de youtube music)?$")
_MIS_ACTUALIZAR = re.compile(r"^(?:actualiza|revisa|lee|carga|busca|vuelve a leer)(?: de nuevo)? (?:mis|tus) "
                             r"(?:playlists?|listas)(?: de youtube music)?(?: de nuevo)?$")
_MIS_ME_GUSTA = re.compile(
    # 23-11 (_antes_megusta): "megusta" pegado, "me gustas", "sus/si me gusta" (Whisper oye "si" por "mis"; "si"
    # y "sus" solo tras un verbo, para que el "sí, me gusta" de una charla no ponga la lista)
    r"^(?:" + _V + r" (?:la |las |los |mis |tus |sus |si |el |mi )?|(?:la |las |los |mis |tus )?)"
    r"(?:me ?gustas?|likes?|"
    r"(?:musica|canciones|temas) que me (?:gusto|gustaron|gustan|gusta|gustaba|gustaban)|"
    r"(?:mis |tus )?(?:canciones |temas )?(?:favoritas|favoritos)(?: de youtube music)?|lista de me gusta|"
    r"playlist de me gusta|playlist de (?:mis )?favoritas)(?: de youtube music| de mi cuenta)?$")
# 23-11 (_antes_megusta): regla de seguridad de poner(): si la consulta de canción es solo "me gusta" (+ artículos
# o posesivos), va a tu lista Me gusta (LM); nunca se busca una canción llamada "Me Gusta"
_SOLO_ME_GUSTA = re.compile(r"^(?:(?:la|las|los|el|mi|mis|tu|tus|su|sus|si)\s+)*me ?gustas?"
                            r"(?:\s+(?:de|en)\s+(?:youtube music|youtube|mi cuenta))?$")
_MIS_NOMBRE = re.compile(
    r"^(?:" + _V + r" )?(?:la |una )?(?:mi|mis|tu|tus) (?:playlist|lista|lista de reproduccion)"
    r"(?: de youtube music| de mi cuenta)?(?: que se llama| llamada| de nombre| de| del)? (?P<x>.+)$|"
    r"^(?:" + _V + r" )?(?:la )?(?:playlist|lista) (?P<y>.+?) (?:mia|que tengo|que hice|que arme|de mi cuenta|"
    r"de mi biblioteca|que tengo guardada)$")


def pedido_mis_playlists(texto):
    """Sin red: {"tipo": "listar" | "actualizar" | "me_gusta" | "nombre", "nombre"} si habla de SUS playlists."""
    n = _norm(texto)
    n = re.sub(r"^(?:oye|ya|ahora|porfa|por favor|claude)\s+", "", n).strip()
    n = re.sub(r"\s+(?:po|porfa|por favor|en youtube music|de youtube music)$", "", n).strip()
    if not n:
        return None
    if _MIS_LISTAR.match(n) or re.match(r"^(?:" + _V + r" )?(?:la |una |alguna |una de )?(?:mi|mis|tu|tus) "
                                       r"(?:playlists?|listas?)$", n):
        return {"tipo": "listar"}                   # "pon mi playlist" (sin decir cuál): dice cuáles hay
    if _MIS_ACTUALIZAR.match(n):
        return {"tipo": "actualizar"}
    if _MIS_ME_GUSTA.match(n):
        return {"tipo": "me_gusta"}
    m = _MIS_NOMBRE.match(n)
    if m:
        x = (m.group("x") or m.group("y") or "").strip()
        x = re.sub(r"^(?:que se llama|llamada|de nombre)\s+", "", x).strip()
        if x in ("me gusta", "megusta", "me gustas", "megustas", "favoritas", "favoritos", "likes"):
            return {"tipo": "me_gusta"}
        return {"tipo": "nombre", "nombre": x} if x else {"tipo": "listar"}
    return None


def _guardadas():
    try:
        with open(_MIS_PLAYLISTS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d.get("playlists"), list) else {"t": 0, "playlists": []}
    except Exception:
        return {"t": 0, "playlists": []}


def leer_mis_playlists():
    """Lee tu biblioteca con la extensión de Brave y guarda nombre + id. (lista, None) o (None, frase de error)."""
    try:
        import brave_ext
    except Exception:
        return None, "No tengo la extensión de Brave para leer tus playlists."
    if not brave_ext.disponible():
        return None, ("Para ver tus playlists necesito Brave abierto con la extensión de Claude, y no responde.")
    r = brave_ext.pedir("ytm_playlists", espera=30.0)
    if not r.get("ok"):
        if r.get("error") == "sin_sesion" or r.get("sesion") is False:
            return None, "Brave no tiene tu sesión de YouTube Music abierta; entra tú una vez y vuelve a pedírmelo."
        if r.get("error") == "accion_desconocida":
            return None, "La extensión de Claude en Brave es antigua: recárgala en brave://extensions y pídemelo de nuevo."
        return None, "No pude leer tus playlists de YouTube Music."
    lista = [{"nombre": str(p.get("nombre") or "")[:150], "id": str(p.get("id") or "")}
             for p in r.get("playlists") or []
             if p.get("id") and p.get("nombre") and re.match(r"^[A-Za-z0-9_-]{2,80}$", str(p.get("id")))
             and str(p.get("id")) not in ("SE",)]                      # "Episodios para después" (podcasts): no
    if not lista and r.get("sesion") is False:
        return None, "Brave no tiene tu sesión de YouTube Music abierta; entra tú una vez y vuelve a pedírmelo."
    try:
        os.makedirs(os.path.dirname(_MIS_PLAYLISTS), exist_ok=True)
        tmp = _MIS_PLAYLISTS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "fecha": time.strftime("%Y-%m-%d %H:%M"), "playlists": lista}, f,
                      ensure_ascii=False, indent=1)
        os.replace(tmp, _MIS_PLAYLISTS)
    except Exception:
        pass
    _anotar("Música: leí %d playlists tuyas de YouTube Music (solo nombres)" % len(lista))
    return lista, None


def mis_playlists(refrescar=False):
    """(lista, error). Usa la copia guardada si tiene menos de MIS_PLAYLISTS_HORAS."""
    d = _guardadas()
    if not refrescar and d["playlists"] and time.time() - float(d.get("t") or 0) < MIS_PLAYLISTS_HORAS * 3600:
        return d["playlists"], None
    lista, error = leer_mis_playlists()
    if lista is None and d["playlists"]:
        return d["playlists"], None                 # sin extensión: la copia vieja sirve igual
    return lista, error


def _parecido_playlist(pedido, nombre):
    a, b = _norm(pedido), _norm(nombre)
    if not a or not b:
        return 0.0
    if a == b:
        return 100.0
    s = max(_ratio(a, b), _orden(a, b))
    if len(a) >= 4 and len(b) >= 4:
        s = max(s, _parcial(a, b) - 6)
    try:
        from rapidfuzz import fuzz as _f
        s = max(s, _f.token_set_ratio(a, b) - 4)
    except Exception:
        pass
    return s


def elegir_mi_playlist(pedido, lista):
    """[(parecido, playlist)] de mejor a peor."""
    return sorted(((_parecido_playlist(pedido, p["nombre"]), p) for p in lista), key=lambda x: -x[0])


def _poner_mia(p, nombre=None):
    _reproducir({"lista": p["id"], "titulo": p["nombre"]})
    return f"Poniendo tu playlist {nombre or p['nombre']}."


def mis_playlists_orden(p, confirmar=True):
    """Hace lo pedido por pedido_mis_playlists() y devuelve la frase."""
    olvidar_pregunta()
    if p["tipo"] == "me_gusta":
        _reproducir({"lista": "LM", "titulo": _ME_GUSTA["nombre"]})
        return "Poniendo tu música que te gustó."
    refrescar = p["tipo"] == "actualizar"
    lista, error = mis_playlists(refrescar=refrescar)
    if lista is None:
        return error
    propias = [x for x in lista if x["id"] not in ("LM", "SS", "SE")]
    if p["tipo"] in ("listar", "actualizar"):
        if not propias:
            return "No veo playlists en tu cuenta de YouTube Music (solo tus me gusta)."
        nombres = [x["nombre"] for x in propias]
        lista_txt = ", ".join(nombres[:15]) + (" y %d más" % (len(nombres) - 15) if len(nombres) > 15 else "")
        return ("Leí de nuevo tus playlists. " if refrescar else "") + \
            "Tienes %d playlists: %s." % (len(nombres), lista_txt)
    orden = elegir_mi_playlist(p["nombre"], lista)
    if (not orden or orden[0][0] < 85) and not refrescar:
        nuevas, _ = leer_mis_playlists() if _guardadas()["playlists"] else (None, None)   # ¿una lista nueva?
        if nuevas:
            orden = elegir_mi_playlist(p["nombre"], nuevas)
    if not orden or orden[0][0] < 55:
        sugerencia = ", ".join(x["nombre"] for x in propias[:6])
        return f"No encontré una playlist tuya que se llame {p['nombre']}." + (
            f" Tienes, por ejemplo: {sugerencia}." if sugerencia else "")
    s, mejor = orden[0]
    otra = orden[1][0] if len(orden) > 1 else 0
    if s >= 85 and (s - otra >= 6 or _norm(mejor["nombre"]) == _norm(p["nombre"])):
        return _poner_mia(mejor)
    if not confirmar:
        return _poner_mia(mejor) + " (era la más parecida)"
    r = {"lista": mejor["id"], "titulo": mejor["nombre"], "artista": "", "tipo": "mi_playlist", "puntaje": s}
    otras = [{"lista": x["id"], "titulo": x["nombre"], "artista": "", "tipo": "mi_playlist", "puntaje": sc}
             for sc, x in orden[1:3] if sc >= 55]
    _PREGUNTA.update(r=r, consulta=p["nombre"], otras=otras, t=time.time())
    return f"¿Pongo tu playlist {mejor['nombre']}?"


def mi_playlist_con_nombre(nombre, minimo=90):
    """Sin red: la playlist TUYA (de la copia guardada) que se llama casi igual, o None. Para "pon la playlist
 Gaming" (sin "mi"): si tienes una que se llama así, gana la tuya."""
    lista = _guardadas()["playlists"]
    orden = elegir_mi_playlist(nombre, lista) if lista and nombre else []
    return orden[0][1] if orden and orden[0][0] >= minimo else None


async def _sesion_ytmusic():
    """La sesión multimedia de YouTube Music (la app o una pestaña de Brave con YouTube Music), o None.
 Los videos de YouTube no cuentan: esos no se saltan solos."""
    m = await _manager()
    brave = [s for s in m.get_sessions() if "brave" in (s.source_app_user_model_id or "").lower()]
    app = [s for s in brave if "_crx_cinhimbnk" in (s.source_app_user_model_id or "").lower()]
    if app:
        return app[0]
    t = _titulo_ventana_ytmusic()
    if t:
        for s in brave:
            p = await s.try_get_media_properties_async()
            if p.title and p.title in t:
                return s
    return None


async def _saltar_vetado():
    s = await _sesion_ytmusic()
    if s is None or int(s.get_playback_info().playback_status) != 4:
        return None
    p = await s.try_get_media_properties_async()
    r = {"titulo": p.title or "", "artista": p.artist or ""}
    # 26-11 (_antes_viva): lo último que sonó, para la reacción de la chibi (claude_viva.py; claudia.py lo lee sin otra
    # consulta a Windows)
    ULTIMA_SONANDO.update(titulo=r["titulo"], artista=r["artista"], album=p.album_title or "", t=time.time())
    # 26-11: también otra canción de un artista "de una sola canción" (Gogol Bordello que no sea Wonderlust King)
    saltar = bool(r["titulo"]) and (_vetado(r) or _no_recomendar(r))
    if r["titulo"] and not saltar:
        try:                                     # 11-11: diario de Claude (canciones que sonaron; solo si cambia)
            import diario_claude
            diario_claude.anotar_cancion(r["titulo"], r["artista"])
        except Exception:
            pass
    if not saltar:
        return None
    if not _vetado(r):
        r["motivo"] = "solo una canción de ese artista"
    if (r["titulo"], r["artista"]) == _SALTOS["ultimo"] and time.time() - _SALTOS["t"] < 20:
        return None                              # ya se pidió saltarla; esperar a que cambie
    if len([x for x in _SALTOS["veces"] if time.time() - x < 60]) >= 5:
        return None                              # freno: no más de 5 saltos por minuto
    if not bool(await s.try_skip_next_async()):  # solo el control de la sesión (nada de teclas)
        return None
    _SALTOS.update(ultimo=(r["titulo"], r["artista"]), t=time.time(),
                   veces=[x for x in _SALTOS["veces"] if time.time() - x < 60] + [time.time()])
    return r


_SALTOS = {"ultimo": None, "t": 0.0, "veces": []}
ULTIMA_SONANDO = {"titulo": "", "artista": "", "album": "", "t": 0.0}    # 26-11 (_antes_viva): ver _saltar_vetado


def saltar_si_vetado():
    """Radio o mix automático de YouTube Music: si lo que suena es de un artista de la lista negra
 (config.json "musica_evitar_artistas"), pasa a la siguiente. Devuelve {titulo, artista} si saltó, si no None.
 Lo llama claudia.py cada ~5 s mientras suena música ("musica_saltar_vetados": true)."""
    try:
        return _run(_saltar_vetado())
    except Exception:
        return None


if __name__ == "__main__":
    print(que_suena())
    print("Volumen:", volumen_actual())
