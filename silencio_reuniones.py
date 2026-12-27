"""Silencio automático en reuniones (12-11, idea 37; TODO LOCAL: 0 tokens, SOLO LECTURA).

Si Teams, Zoom, Meet (navegador), Chat, WhatsApp, Webex o una llamada de Discord están usando el MICRÓFONO,
Claude:
 - no habla en voz alta (habla "en silencio" como con "mutéate": el globo, el historial y el celular siguen);
 - pausa la música si sonaba (en Discord no, salvo config "silencio_reuniones_musica_discord") y la retoma al final;
 - no escucha sin nombre (sin "seguir hablando" ni charla seguida: hay que decir "Claude");
 - cuidados e iniciativa se callan (Asistente._en_reunion devuelve True).
Al terminar la llamada (2 lecturas seguidas sin micrófono, ~10 s) todo vuelve a la normalidad.

Cómo lo sabe (solo lee, nunca toca nada): el registro de privacidad de Windows
HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\CapabilityAccessManager\\ConsentStore\\microphone (apps de la Tienda)
y ...\\microphone\\NonPackaged (programas normales): LastUsedTimeStop = 0 = el programa tiene el micrófono abierto
AHORA. Se cruza con los procesos vivos (psutil) porque una app que se cerró de golpe deja el 0 pegado.

Voz: "Claude, no estoy en una reunión" / "puedes hablar en esta llamada" (ignora ESTA llamada hasta que suelte el
micrófono), "no te silencies en las reuniones" (apaga) / "silénciate en las reuniones" (enciende).
Al empezar la reunión, si Claude está en la pantalla principal, se pasa UNA vez a la pantalla 2 (sin bloquearla;
config "reunion_mover_pantalla2"). Desde el 12-11 Discord ya no cuenta como reunión ("silencio_reuniones_discord" false).
Config "silencio_reuniones" (true), "silencio_reuniones_discord" (false en config.json), "silencio_reuniones_musica" (true),
"silencio_reuniones_musica_discord" (false), "silencio_reuniones_apps" (familias), "silencio_reuniones_cada_s" (5).
Detalle: docs\\HISTORIAL_TECNICO.md "Silencio automático en reuniones (12-11)".
"""
import os
import re
import threading
import time
import unicodedata

CLAVE = r'Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone'
APPS_DEF = ['teams', 'zoom', 'meet', 'discord', 'slack', 'whatsapp', 'webex', 'skype']
NOMBRE = {'teams': 'Teams', 'zoom': 'Zoom', 'meet': 'una llamada en el navegador', 'discord': 'Discord',
          'slack': 'Slack', 'whatsapp': 'WhatsApp', 'webex': 'Webex', 'skype': 'Skype'}
# familia -> nombres de proceso (sin .exe) para ver si sigue vivo
PROCESOS = {'teams': ('ms-teams', 'teams', 'msteams'), 'zoom': ('zoom',), 'discord': ('discord',),
            'slack': ('slack',), 'whatsapp': ('whatsapp', 'whatsapp.root'), 'webex': ('webex', 'ciscocollabhost',
                                                                                        'atmgr'),
            'skype': ('skype',), 'meet': ('brave', 'chrome', 'msedge', 'firefox', 'opera')}
MAX_SIN_PROCESO_H = 8               # app de la Tienda sin proceso conocido: "en uso" solo si empezó hace < 8 h
SALIDAS_PARA_TERMINAR = 2           # lecturas seguidas sin micrófono para dar la llamada por terminada

# estado compartido (lo lee claudia.py: voz en silencio, escucha sin nombre, cuidados)
ESTADO = {'activo': False, 'app': '', 'desde': 0.0, 'ignorar': False, 'musica_pausada': False, 'negativos': 0}


def activo():
    """True si Claude debe quedarse callada ahora (en llamada y sin "no estoy en reunión")."""
    if time.time() < float(ESTADO.get('pregunta_hasta') or 0):
        return False        # 16-11: reuniones.py pregunta "¿Nos unimos?" con la pantalla previa abierta (aún fuera)
    return bool(ESTADO.get('activo') and not ESTADO.get('ignorar'))


def pausa_pregunta(segundos):
    """16-11 (reuniones.py): mientras espera el "sí/no" a "¿Nos unimos a la reunión?" Claude habla y escucha aunque la
 pantalla previa de Meet ya tenga el micrófono abierto (todavía no estás dentro). 0 = se acaba la pausa."""
    ESTADO['pregunta_hasta'] = (time.time() + max(0.0, float(segundos))) if segundos else 0.0


def familia(nombre):
    """'teams' | 'zoom' | 'meet' (navegador) | ... | '' a partir del exe, la ruta o la clave del registro."""
    n = str(nombre or '').lower().replace('#', '\\')
    base = os.path.basename(n)
    base = re.sub(r'\.exe$', '', base)
    if 'teams' in n:
        return 'teams'
    if 'zoom' in base:
        return 'zoom'
    if 'discord' in base:
        return 'discord'
    if 'slack' in n:
        return 'slack'
    if 'whatsapp' in n:
        return 'whatsapp'
    if 'webex' in n or 'ciscocollab' in n:
        return 'webex'
    if 'skype' in n:
        return 'skype'
    if base in ('brave', 'chrome', 'msedge', 'firefox', 'opera', 'vivaldi'):
        return 'meet'
    return ''


def filetime_a_epoch(v):
    try:
        v = int(v)
    except Exception:
        return 0.0
    return v / 1e7 - 11644473600.0 if v > 0 else 0.0


# ------------------------------------------------------------------ lecturas (Windows, solo lectura)
def leer_registro():
    """Lista de {'clave', 'ruta', 'empaquetada', 'inicio', 'en_uso'} del registro de privacidad del micrófono."""
    out = []
    try:
        import winreg
    except Exception:
        return out

    def valores(k):
        try:
            ini = winreg.QueryValueEx(k, 'LastUsedTimeStart')[0]
        except Exception:
            ini = 0
        try:
            fin = winreg.QueryValueEx(k, 'LastUsedTimeStop')[0]
        except Exception:
            fin = None
        return ini, fin

    def recorrer(sub, empaquetada):
        try:
            raiz = winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub)
        except Exception:
            return
        i = 0
        while True:
            try:
                nombre = winreg.EnumKey(raiz, i)
            except OSError:
                break
            i += 1
            if empaquetada and nombre == 'NonPackaged':
                continue
            try:
                with winreg.OpenKey(raiz, nombre) as k:
                    ini, fin = valores(k)
            except Exception:
                continue
            out.append({'clave': nombre, 'ruta': nombre.replace('#', '\\') if not empaquetada else '',
                        'empaquetada': empaquetada, 'inicio': filetime_a_epoch(ini),
                        'en_uso': fin == 0 and bool(ini)})
        try:
            winreg.CloseKey(raiz)
        except Exception:
            pass
    recorrer(CLAVE, True)
    recorrer(CLAVE + r'\NonPackaged', False)
    return out


def procesos_vivos():
    """(nombres sin .exe en minúsculas, rutas en minúsculas) de los procesos que corren."""
    nombres, rutas = set(), set()
    try:
        import psutil
        for p in psutil.process_iter(['name', 'exe']):
            try:
                n = (p.info.get('name') or '').lower()
                if n:
                    nombres.add(re.sub(r'\.exe$', '', n))
                e = (p.info.get('exe') or '').lower()
                if e:
                    rutas.add(e)
            except Exception:
                continue
    except Exception:
        pass
    return nombres, rutas


def en_llamada(entradas, vivos, apps=None, ahora=None, discord=True):
    """La familia de la 1.ª app con el micrófono abierto AHORA y viva ('' si ninguna). Puro: lo usan las pruebas."""
    ahora = time.time() if ahora is None else ahora
    apps = set(apps or APPS_DEF)
    if not discord:
        apps.discard('discord')
    nombres, rutas = vivos if vivos is not None else (None, None)
    for e in entradas or []:
        if not e.get('en_uso'):
            continue
        fam = familia(e.get('ruta') or e.get('clave'))
        if not fam or fam not in apps:
            continue
        if nombres is None:                            # sin lista de procesos: confía en el registro
            return fam
        if not e.get('empaquetada') and e.get('ruta'):
            if e['ruta'].lower() in rutas:
                return fam
            continue                                   # programa normal que ya no corre: 0 pegado de un cierre brusco
        if any(p in nombres for p in PROCESOS.get(fam, ())):
            return fam
        if ahora - float(e.get('inicio') or 0) < MAX_SIN_PROCESO_H * 3600:
            return fam
    return ''


def leer_sesiones_mic():
    """03-12 (_antes_transmision_20261203): RESPALDO del registro. En este Windows (build 26300, PC nuevo del 18-11)
 el registro de privacidad ya NO anota LastUsedTimeStart/Stop (medido: ninguna app los tiene), así que el
 silencio en reuniones nunca se activaba. Aquí se miran las sesiones de audio ACTIVAS de los micrófonos (WASAPI,
 IAudioSessionManager2; solo lectura, nada se abre ni se toca) -> mismas entradas que leer_registro().
 Si el exe no es de una familia conocida (p. ej. msedgewebview2 de Teams) se prueba con el proceso padre."""
    out = []
    try:
        import comtypes
        import psutil
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import IMMDeviceEnumerator, IAudioSessionManager2, IAudioSessionControl2
        from pycaw.constants import CLSID_MMDeviceEnumerator
    except Exception:
        return out
    propio = os.getpid()
    vistos = set()
    # 04-12 (_antes_revision2_20261204): CoUninitialize solo si CoInitialize funcionó, y DESPUÉS de soltar todos los
    # objetos COM. Antes las variables (en, cole, mgr, se, c) se soltaban al salir de la función, ya con COM cerrado:
    # Release() sobre un objeto muerto = "access violation" que bota el proceso entero (reproducido: 2.ª lectura en
    # un hilo nuevo sin otro hilo con COM abierto). Ahora todo el trabajo COM va en recorrer(): al volver, sus
    # variables ya se soltaron.
    try:
        comtypes.CoInitialize()
        iniciado = True
    except Exception:
        iniciado = False

    def recorrer():
        try:
            en = comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator,
                                           comtypes.CLSCTX_INPROC_SERVER)
            cole = en.EnumAudioEndpoints(1, 1)            # eCapture, DEVICE_STATE_ACTIVE
            for i in range(cole.GetCount()):
                try:
                    mgr = cole.Item(i).Activate(IAudioSessionManager2._iid_, CLSCTX_ALL, None).QueryInterface(
                        IAudioSessionManager2)
                    se = mgr.GetSessionEnumerator()
                    for j in range(se.GetCount()):
                        c = se.GetSession(j).QueryInterface(IAudioSessionControl2)
                        if c.GetState() != 1:              # 1 = AudioSessionStateActive (el micrófono abierto AHORA)
                            continue
                        pid = int(c.GetProcessId() or 0)
                        if not pid or pid == propio or pid in vistos:
                            continue
                        vistos.add(pid)
                        try:
                            p = psutil.Process(pid)
                            nombre, ruta = p.name(), p.exe()
                            if not familia(nombre):
                                pp = p.parent()
                                if pp is not None and familia(pp.name()):
                                    nombre, ruta = pp.name(), pp.exe()
                        except Exception:
                            continue
                        out.append({'clave': nombre, 'ruta': str(ruta or ''), 'empaquetada': False,
                                    'inicio': time.time(), 'en_uso': True})
                except Exception:
                    continue
        except Exception:
            pass

    try:
        recorrer()
    finally:
        if iniciado:
            try:
                comtypes.CoUninitialize()
            except Exception:
                pass
    return out


def detectar(cfg=None):
    """Familia de la app en llamada ('' = nada). cfg(clave, defecto)."""
    cfg = cfg or (lambda k, d=None: d)
    entradas = leer_registro()
    if not any(e.get('en_uso') for e in entradas) and cfg('silencio_reuniones_sesiones', True):
        entradas = leer_sesiones_mic()             # 03-12: el registro ya no sirve en este Windows
    if not any(e.get('en_uso') for e in entradas):
        return ''
    return en_llamada(entradas, procesos_vivos(), cfg('silencio_reuniones_apps', None) or APPS_DEF,
                      discord=bool(cfg('silencio_reuniones_discord', True)))


# ------------------------------------------------------------------ voz
def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_IGNORAR = re.compile(r'^(?:ya )?(?:no estoy en (?:una |la |ninguna )?(?:reunion|llamada|videollamada)|'
                      r'(?:puedes|podis|ya puedes) hablar(?: normal| igual)?(?: aunque este| en (?:esta|la)| estoy en)'
                      r'(?: una| la| esta)? (?:reunion|llamada)|'
                      r'habla (?:igual|normal) en (?:esta|la) (?:reunion|llamada)|'
                      r'hablar(?: normal| igual)? en (?:esta|la) (?:reunion|llamada))$')   # sin muletillas: "puedes"
_APAGAR = re.compile(r'^(?:no te (?:silencies|calles|quedes callada) (?:en|durante) (?:las |mis )?(?:reuniones|llamadas)|'
                     r'(?:apaga|desactiva|quita) (?:el )?silencio (?:en|de) (?:las |mis )?(?:reuniones|llamadas))$')
_ENCENDER = re.compile(r'^(?:(?:silenciate|quedate callada) (?:en|durante) (?:las |mis )?'
                       r'(?:reuniones|llamadas)|'
                       r'(?:activa|enciende|prende|pon) (?:el )?silencio (?:en|de) (?:las |mis )?(?:reuniones|llamadas))$')


def entender(t):
    """'ignorar' | 'apagar' | 'encender' | None."""
    n = _norm(t)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n)
    if not n or len(n.split()) > 12:
        return None
    if _IGNORAR.match(n):
        return 'ignorar'
    if _APAGAR.match(n):
        return 'apagar'
    if _ENCENDER.match(n):
        return 'encender'
    return None


TXT_IGNORAR = 'Ok, hablo normal en esta llamada. Cuando termine, vuelvo a callarme en las reuniones.'
TXT_IGNORAR_NADA = 'Ok. Igual no te veo en ninguna llamada ahora.'
TXT_APAGAR = 'Listo: ya no me quedo callada en tus reuniones. Para volver, dime "silénciate en las reuniones".'
TXT_ENCENDER = ('Listo: cuando estés en una llamada de Teams, Zoom, Meet o Discord, me quedo callada y te respondo '
                'en el globo.')
TXT_ENTRA = 'Estás en una llamada (%s): me quedo callada y te respondo en el globo.'


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
def voz(fd, t):
    que = entender(t)
    if not que:
        return False
    fd.log('Silencio en reuniones: %s (voz)' % que, 'g')
    if que == 'ignorar':
        estaba = ESTADO.get('activo')
        ESTADO['ignorar'] = True
        if ESTADO.get('musica_pausada'):
            _reanudar(fd)
        fd.decir(TXT_IGNORAR if estaba else TXT_IGNORAR_NADA, recordar=False)
        return True
    on = que == 'encender'
    try:
        if getattr(fd.J, 'EN_PRUEBA', False):
            fd.J.CFG['silencio_reuniones'] = on
        else:
            fd.J.guardar_config(silencio_reuniones=on)
    except Exception as e:
        fd.log('Silencio en reuniones: no pude guardar el ajuste (%s)' % e, 'a')
    if not on:
        _salir(fd, aviso=False)
    else:
        ESTADO['ignorar'] = False
        fd._prox_silencio = 0.0
    fd.decir(TXT_ENCENDER if on else TXT_APAGAR, recordar=False)
    return True


MENU_CLAVES = ('silencio_reuniones', 'reunion_mover_pantalla2', 'silencio_reuniones_discord')


def poner_menu(J, fd, clave, on):
    """12-11 (_antes_opcion_silencio): ventana "Configuración de Claude". Guarda el ajuste (CFG enseguida: tick lo lee en
 cada vuelta) y, si se apaga "callarme" (o Discord estando en una llamada de Discord) en plena reunión, Claude vuelve
 a hablar enseguida (y retoma la música que pausó). fd puede ser None (sin funciones_dia: solo se limpia el estado)."""
    if clave not in MENU_CLAVES:
        return False
    on = bool(on)
    try:
        if getattr(J, 'EN_PRUEBA', False):
            J.CFG[clave] = on
        else:
            J.guardar_config(**{clave: on})
    except Exception as e:
        try:
            J.log('Silencio en reuniones: no pude guardar %s (%s)' % (clave, e), 'a')
        except Exception:
            pass
        return False
    try:
        J.log('Silencio en reuniones: %s = %s (menú)' % (clave, 'sí' if on else 'no'), 'g')
    except Exception:
        pass
    soltar = (not on and (clave == 'silencio_reuniones'
                          or (clave == 'silencio_reuniones_discord' and ESTADO.get('app') == 'discord')))
    if soltar and (ESTADO.get('activo') or ESTADO.get('musica_pausada')):
        if fd is not None:
            _salir(fd, aviso=False)
        else:
            ESTADO.update(activo=False, app='', desde=0.0, ignorar=False, negativos=0, musica_pausada=False)
    if on and clave == 'silencio_reuniones' and fd is not None:
        ESTADO['ignorar'] = False
        fd._prox_silencio = 0.0                       # mira el micrófono en la próxima vuelta
    return True


def _algo_musica(fd):
    try:
        return bool(fd._algo_suena().get('musica'))
    except Exception:
        return False


def _pausar(fd, app):
    if not fd.cfg('silencio_reuniones_musica', True):
        return
    if app == 'discord' and not fd.cfg('silencio_reuniones_musica_discord', False):
        return
    musica = getattr(fd.J, 'musica', None)
    if musica is None or not _algo_musica(fd):
        return
    try:
        musica.pausar()
        ESTADO['musica_pausada'] = True
        fd.log('Silencio en reuniones: pausé la música', 'g')
    except Exception as e:
        fd.log('Silencio en reuniones: música (%s)' % str(e)[:80], 'a')


def _reanudar(fd):
    ESTADO['musica_pausada'] = False
    musica = getattr(fd.J, 'musica', None)
    if musica is None:
        return
    try:
        musica.reanudar()
        fd.log('Silencio en reuniones: retomé la música', 'g')
    except Exception as e:
        fd.log('Silencio en reuniones: música (%s)' % str(e)[:80], 'a')


def _entrar(fd, app, ahora):
    ESTADO.update(activo=True, app=app, desde=ahora, ignorar=False, negativos=0)
    fd.log('Silencio en reuniones: empieza (%s usa el micrófono)' % NOMBRE.get(app, app), 'm')
    _pausar(fd, app)
    try:
        fd.J.EVENTO_VIVO.update(evento='silencio_reunion', t_evento=time.time())
    except Exception:
        pass
    _mover_pantalla2(fd)
    if fd.cfg('silencio_reuniones_aviso', True):
        fd.decir(TXT_ENTRA % NOMBRE.get(app, app), recordar=False)    # ya en silencio: solo globo / celular


def _mover_pantalla2(fd):
    """12-11 (_antes_reunion_pantalla2): al EMPEZAR la reunión, UNA sola orden a Claude (main.js "pantalla2_reunion"):
 si está en la pantalla principal (o tocándola) se va a su esquina de la pantalla 2. No la bloquea: el usuario la
 puede devolver cuando quiera y no se vuelve a mover hasta la próxima reunión. Al terminar NO vuelve (para que
 vuelva: guardar la pantalla de antes aquí y mandar ordenar_avatar('pantalla', valor=antes) en _salir).
 Nada si hay una sola pantalla o si está encima de la partida de LoL (main.js lo revisa). Config
 "reunion_mover_pantalla2" (true)."""
    if not fd.cfg('reunion_mover_pantalla2', True):
        return False
    J = fd.J
    try:
        pc = getattr(J, 'pc', None)
        if pc is not None and pc.cantidad_pantallas() < 2:
            return False
    except Exception:
        pass
    try:
        J.ordenar_avatar('pantalla2_reunion')
        fd.log('Silencio en reuniones: Claude a la pantalla 2 (si estaba en la principal)', 'g')
        return True
    except Exception as e:
        fd.log('Silencio en reuniones: no pude mover a Claude (%s)' % str(e)[:80], 'a')
        return False


def _salir(fd, aviso=True):
    if not ESTADO.get('activo') and not ESTADO.get('musica_pausada'):
        ESTADO['ignorar'] = False
        return
    mins = (time.time() - float(ESTADO.get('desde') or time.time())) / 60.0
    fd.log('Silencio en reuniones: termina (%s, %.0f min)' % (NOMBRE.get(ESTADO.get('app'), ESTADO.get('app')), mins),
           'm')
    pausada = ESTADO.get('musica_pausada')
    ESTADO.update(activo=False, app='', desde=0.0, ignorar=False, negativos=0)
    if pausada:
        _reanudar(fd)


def aplicar(fd, app, ahora=None):
    """Aplica una lectura ('' = sin llamada): entra, sigue o sale. Lo usan tick y las pruebas."""
    ahora = time.time() if ahora is None else ahora
    if app:
        ESTADO['negativos'] = 0
        if not ESTADO.get('activo'):
            _entrar(fd, app, ahora)
        elif ESTADO.get('app') != app:
            ESTADO['app'] = app
        return
    if ESTADO.get('activo'):
        ESTADO['negativos'] = int(ESTADO.get('negativos') or 0) + 1
        if ESTADO['negativos'] >= SALIDAS_PARA_TERMINAR:
            _salir(fd)


def _proceso_de_prueba():
    """True si el programa principal no es claudia.py (una prueba de pruebas\\)."""
    import sys
    m = sys.modules.get('__main__')
    return not os.path.basename(str(getattr(m, '__file__', '') or '')).lower().startswith('claudia')


def tick(fd, ahora):
    """Cada `silencio_reuniones_cada_s` s lee el registro en un hilo y aplica la lectura anterior."""
    if not fd.cfg('silencio_reuniones', True):
        if ESTADO.get('activo') or ESTADO.get('musica_pausada'):
            _salir(fd, aviso=False)
        return
    # 12-11 (revisión final): un Claudia de mentira sin EN_PRUEBA (p. ej. prueba_juegos_gratis) también es prueba si el
    # programa que corre no es claudia.py: nunca leer el micrófono REAL en una prueba (con Discord en llamada la prueba
    # decía "Estás en una llamada" y fallaba)
    if getattr(fd.J, 'EN_PRUEBA', _proceso_de_prueba()) and not getattr(fd, 'silencio_en_prueba', False):
        return
    lectura = getattr(fd, '_silencio_lectura', None)
    if lectura is not None:
        fd._silencio_lectura = None
        try:
            aplicar(fd, lectura, ahora)
        except Exception as e:
            fd.log('Silencio en reuniones: %s' % str(e)[:120], 'a')
    if ahora < getattr(fd, '_prox_silencio', 0.0):
        return
    fd._prox_silencio = ahora + max(2.0, float(fd.cfg('silencio_reuniones_cada_s', 5) or 5))
    h = getattr(fd, '_silencio_hilo', None)
    if h is not None and h.is_alive():
        return

    def leer():
        try:
            fd._silencio_lectura = detectar(fd.cfg)
        except Exception as e:
            fd.log('Silencio en reuniones: no pude leer el micrófono (%s)' % str(e)[:100], 'a')
    fd._silencio_hilo = threading.Thread(target=leer, daemon=True, name='silencio_reuniones')
    fd._silencio_hilo.start()
