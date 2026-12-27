"""Funciones del día (29-10): rutina, temporizadores/alarmas/pomodoro, portapapeles y vigilante de precios.

Une los 4 módulos (rutina.py, temporizador.py, portapapeles.py, precios.py) con Claudia con enganches mínimos en
claudia.py:
 - Asistente._dia() crea este objeto (una vez) y comando_local / _entender_y_hacer llaman a `entender(t, n)` ANTES del
 intérprete, de ruido.py y de Claude (todo local; solo traducir/resumir lo copiado usa UNA llamada a Claude sin
 herramientas).
 - _respuesta_pc_pendiente manda aquí las respuestas a ('rutina', ...) y ('precios', ...).
 - `iniciar()` arranca un hilo liviano (1 vuelta por segundo): avisa temporizadores/alarmas/pomodoro y cada
 "precios_cada_h" horas revisa SoloTodo en otro hilo (con tiempo máximo por consulta).
J = el módulo claudia (CFG, log, musica, calendario, clima, pc, pedir_espera, salir_espera, celular_aviso...).
29-10 (respaldos _antes_concentracion_volumen_20261029): modo concentración (concentracion.py: trabajo del pomodoro o
"modo concentración por N minutos"; la extensión de Brave tapa sitios que distraen y los avisos que pueden esperar
—cuidados, juegos, precios, clima— se guardan), volumen por programa (volumen_apps.py: "baja Discord a 30") y aviso
de lluvia/temperatura (rutina.frase_aviso_clima en buenos días / buenas noches + aviso automático 21-23 h).
"""
# Funciones que no vienen en esta version: quedan apagadas.
aires_ofertas = None
certiprof = None
comprar = None
consultor_proyectos = None
cuentas = None
cuentas_mes = None
lalapipi = None
letra_sonando = None
maitake = None
memes = None
mis_ofertas = None
mis_productos = None
pendientes_info = None
precios = None
preguntar_docs = None
preparar_reunion = None
import os
import re
import threading
import time
import datetime as dt

try:
    import rutina
except Exception:                          # no impedir que Claudia arranque
    rutina = None
try:
    import viendo_video                    # 02-12: viendo anime, Claude guarda sus avisos ("¿qué me perdí?")
except Exception:
    viendo_video = None
try:
    import conversa                        # 02-12: retomar lo que contaste ("¿al final pudiste terminar el informe?")
    import historial_chat as _historial_chat
except Exception:
    conversa = None
    _historial_chat = None
try:
    import temporizador
except Exception:
    temporizador = None
try:
    import portapapeles
except Exception:
    portapapeles = None
    precios = None
try:
    import juegos_gratis                   # juegos gratis de Epic y ofertas de la lista de deseos de Steam (29-10)
except Exception:
    juegos_gratis = None
    certiprof = None
try:
    import steam_local                     # 02-12: Steam sin clave (horas, últimos, espacio, actualizaciones, descargas)
except Exception:
    steam_local = None
    aires_ofertas = None
    mis_ofertas = None
    comprar = None
    mis_productos = None
try:
    import concentracion                 # modo concentración (pomodoro o a mano) + extensión de Brave (29-10)
except Exception:
    concentracion = None
try:
    import volumen_apps                    # volumen por programa: "baja Discord a 30", "silencia Brave" (29-10)
except Exception:
    volumen_apps = None
try:
    import dia_extra                       # agendar en el calendario + modo transmisión (29-10, dia_extra.py)
except Exception:
    dia_extra = None
try:
    import encargos                        # encargos de proyectos (documento de Claude Docs; 04-11)
except Exception:
    encargos = None
try:
    import encargos_auto                   # 04-11 noche: TDR y Gantt juntados solos en proyectos\ (revisión a las 8)
except Exception:
    encargos_auto = None
try:
    import encargos_cambios                # 04-11: correcciones del usuario, pistas del mensaje/Chat, fuente
except Exception:
    encargos_cambios = None
try:
    import horas                           # 05-11: registro automático de horas por proyecto (local, sin tokens)
except Exception:
    horas = None
try:
    import mi_dia                          # 11-11: "¿cuánto jugué hoy?", "¿qué estuve haciendo?" (local, sin tokens)
except Exception:
    mi_dia = None
try:
    import diario_claude                     # 11-11: diario propio de Claude (lo escribe en la noche; "léeme tu diario")
except Exception:
    diario_claude = None
try:
    import suena                           # 25-11: Claude sueña (ordena sus recuerdos de noche; "¿qué soñaste?")
except Exception:
    suena = None
try:
    import semaforo                       # 06-11: semáforo de riesgo por proyecto (horas vs encargos, local)
except Exception:
    semaforo = None
try:
    import semana                          # 11-11: "Preparar la semana" (lunes: reuniones, encargos, semáforo, horas)
except Exception:
    semana = None
try:
    import wrapped                         # 12-11: "Claude Wrapped" del mes (local, 0 tokens)
except Exception:
    wrapped = None
try:
    import comandos_voz                    # 13-11: "Claude, muéstrame los comandos" (chuleta, local, 0 tokens)
except Exception:
    comandos_voz = None
try:
    import cierre_dia                      # 12-11 (idea 35): cierre del día + "primera tarea de mañana" (local)
except Exception:
    cierre_dia = None
try:
    import resumen_manana                  # 26-11: resumen de la mañana automático (luz despertador / 1.er Claude / PC)
except Exception:
    resumen_manana = None
try:
    import finde_sin_pega                  # 21-11: el fin de semana, nada de avisos de pega (salvo encargo el lunes)
except Exception:
    finde_sin_pega = None
try:
    import silencio_reuniones             # 12-11 (idea 37): callada si Teams/Zoom/Meet/Discord usan el micrófono
except Exception:
    silencio_reuniones = None
try:
    import almuerzo                        # 12-11 (idea 53): "¿Ya almorzaste?" a las 14:30 (local)
except Exception:
    almuerzo = None
try:
    import dieta                           # 03-12 (_antes_dieta_20261203): Dieta con Claude (APAGADA: `dieta_activa`)
except Exception:
    dieta = None
    cuentas = None
    cuentas_mes = None
try:
    import registro_horas                  # 26-11 (_antes_registro_horas): borrador mensual de horas extra (0 tokens)
except Exception:
    registro_horas = None
try:
    import camara                          # 12-11 (ideas 54 y 69): postura y gestos con la cámara (apagadas, local)
except Exception:
    camara = None
try:
    import ejemplos_ja                     # 12-11 (idea 12): frases reales de ejemplo (Tatoeba local, 0 tokens)
except Exception:
    ejemplos_ja = None
try:
    import keigo                           # 12-11 (idea 14): "¿cómo digo X en keigo?" (tabla local; si no, 1 Haiku)
except Exception:
    keigo = None
try:
    import kanji_dia                       # 12-11 (idea 8): kanji del día con el orden de trazos (local, 0 tokens)
except Exception:
    kanji_dia = None
try:
    import frases_anime                    # 12-11 (idea 13): "guarda esta frase" del anime (local, 0 tokens)
except Exception:
    frases_anime = None
try:
    import japones_historial               # 16-11: las enseñanzas de japonés quedan legibles en el historial
except Exception:
    japones_historial = None

try:
    import iniciativa                      # 11-11: Claude habla por su cuenta tras un rato de silencio (local, 0 tokens)
except Exception:
    iniciativa = None
    lalapipi = None
    maitake = None
    memes = None
try:
    import palabra_dia                     # 11-11: palabra japonesa del día (local, 0 tokens)
except Exception:
    palabra_dia = None
try:
    import ropa_clima                      # 11-11: la chibi se viste según el clima (local, 0 tokens)
except Exception:
    ropa_clima = None
try:
    import avisos_celular                  # 11-11: avisos importantes al celular por MD del bot de Discord
except Exception:
    avisos_celular = None
try:
    import una_mas                         # 11-11: "una más y me acuesto" (aviso amable si es tarde, 0 tokens)
except Exception:
    una_mas = None
try:
    import nota_dia                        # 12-11: nota del día "hoy estoy cansado, sé suave" (local, 0 tokens)
except Exception:
    nota_dia = None
try:
    import chistes                         # 12-11: "cuéntame un chiste" según la personalidad (local, 0 tokens)
except Exception:
    chistes = None
try:
    import otra_forma                      # 12-11: "dilo de otra forma" / "más simple" / "más corto" (1 Haiku)
except Exception:
    otra_forma = None
try:
    import captura_nota                    # 11-11: "Claude, guarda esto" = captura con nota (local, 0 tokens)
except Exception:
    captura_nota = None
try:
    import que_dice                        # 12-11: "Claude, ¿qué dice esto?" = lee japonés de un recorte (manga-ocr local)
except Exception:
    que_dice = None
try:
    import celebrar                        # 11-11: "terminé el informe" / "lo logré" / "Claude, celebra" = confeti
except Exception:
    celebrar = None
try:
    import juegos_claude                     # 12-11: piedra, papel o tijera / adivina el número con la chibi (0 tokens)
except Exception:
    juegos_claude = None
try:
    import juegos_anime                    # 26-11: adivina el anime por la canción y trivia de anime (0 tokens)
except Exception:
    juegos_anime = None
try:
    import volviste                        # 12-11: "¡Volviste!" al desbloquear o volver al PC (saludo de la chibi)
except Exception:
    volviste = None
try:
    import automatizaciones                # 12-11: "cada lunes a las 9 dime mis encargos" (tareas automáticas, local)
except Exception:
    automatizaciones = None
    preguntar_docs = None
    consultor_proyectos = None
try:
    import vulnerabilidades                # 19-11: alertas de vulnerabilidades de las tecnologías de los proyectos
except Exception:
    vulnerabilidades = None
try:
    import resumenes_auto                      # 19-11: resumen de la reunión sola al terminar (transcripción + 1 Claude)
except Exception:
    resumenes_auto = None
try:
    import resumenes_proyectos                 # 19-11: "Resumenes por proyecto" + resumenes sin subir al Almacenamiento (local, 0 tokens)
except Exception:
    resumenes_proyectos = None
try:
    import resumenes_almacenamiento                     # 20-11: borradores de resumenes a Mi unidad\Resumenes para subir (Almacenamiento escritorio)
except Exception:
    resumenes_almacenamiento = None
    pendientes_info = None
try:
    import actualizaciones                 # 11-11: aviso de actualizaciones pendientes (Windows/NVIDIA; solo lee)
except Exception:
    actualizaciones = None
    letra_sonando = None
try:
    import lanzamientos                    # 12-11: "Ado sacó canción nueva: X. ¿La pongo?" (MusicBrainz, 0 tokens)
except Exception:
    lanzamientos = None
try:
    import capitulos_nuevos                # 02-12: "¡Salió el capítulo 5 de Mashle en Crunchyroll! ¿Te lo pongo?"
except Exception:
    capitulos_nuevos = None

try:
    import slack_pendientes               # 05-11: "¿qué tengo pendiente en Chat?" + aviso de la mañana
except Exception:
    slack_pendientes = None
try:
    import correos_resumen                 # 11-11: "¿tengo mensajes importantes?" + resumen de la mañana (días hábiles)
except Exception:
    correos_resumen = None
try:
    import correos_orden                   # 13-11: "Claude, organiza mis mensajes" + orden de la mañana (etiquetas)
except Exception:
    correos_orden = None
    preparar_reunion = None

ESPERA_PRIMERA_REVISION_S = 300          # la 1.ª revisión de precios, 5 min después de arrancar (no en el arranque)
AVISO_CLIMA = 'aviso_clima.json'          # memoria\: día del último aviso automático de lluvia (29-10)


class FuncionesDia:
    def __init__(self, j, J):
        self.j, self.J = j, J
        self.tempo = None
        self.vigilante = None
        self._t_portapapeles = 0.0
        self._precio_pend = None
        self._avisos_precio = []
        self._revisando = False
        self._inicio = time.time()
        self._hilo = None
        self._prox_precios = 0.0
        self._prox_juegos = 0.0
        self._avisos_juegos = []
        self._revisando_juegos = False
        self._prox_certiprof = 0.0
        self._avisos_certiprof = []
        self._revisando_certiprof = False
        try:
            if temporizador is not None and self.cfg('temporizadores', True):
                self.tempo = temporizador.Temporizadores()
        except Exception as e:
            self.log('Temporizadores: no pude cargarlos (%s)' % e, 'a')
        try:
            if precios is not None and self.cfg('precios_vigilar', True):
                self.vigilante = precios.Vigilante()
        except Exception as e:
            self.log('Precios: no pude cargar la lista (%s)' % e, 'a')

    # ------------------------------------------------------------ ayudas
    def cfg(self, k, d=None):
        try:
            return self.J.CFG.get(k, d)
        except Exception:
            return d

    def log(self, texto, color='g'):
        try:
            self.J.log(texto, color)
        except Exception:
            pass

    def decir(self, texto, **k):
        if texto:
            if k.pop('aviso', False):
                # 02-12 (_antes_prioridad_voz; historial "Prioridad de la voz"): aviso automático -> espera a que no
                # estés hablando con Claude y va DESPUÉS de la respuesta a tu pedido (voces de mentira: decir normal)
                f = getattr(self.J, 'decir_aviso', None)
                if f is not None:
                    f(self.j.voz, texto)
                    return
                k.setdefault('recordar', False)
            self.j.voz.decir(texto, **k)

    def decir_aviso(self, texto, urgente=False):
        """02-12: aviso automático por iniciativa propia (reunión, encargos, clima, precios, juegos...).
 urgente=True (02-12, viendo video): a la fila común, suena aunque estés viendo un video (como antes)."""
        if urgente:
            self.decir(texto, recordar=False)
            return
        self.decir(texto, recordar=False, aviso=True)

    def _en_hilo(self, funcion, *args):
        return self.j._decir_en_hilo(funcion, *args)

    def _sin_pega(self, tema='trabajo', ahora=None):
        """21-11 (finde_sin_pega.py): True = sábado/domingo y este aviso de pega por iniciativa propia se calla
 (salvo "este finde avísame de el trabajo" o, para tema 'encargos', una encargo el lunes)."""
        if finde_sin_pega is None:
            return False
        return finde_sin_pega.bloquear_fd(self, tema, ahora)

    def _finde_pega_voz(self, t):
        """21-11: "este finde avísame de el trabajo" / "hoy sí avísame del trabajo" / "no me hables de el trabajo"."""
        return finde_sin_pega is not None and finde_sin_pega.hacer_voz(self, t)

    def _a_distancia(self):
        try:
            return bool(self.J.turno_a_distancia())
        except Exception:
            return False

    def _en_juego(self):
        try:
            return bool(self.J.MODO_JUEGO.get('activo'))
        except Exception:
            return False

    def _durmiendo(self):
        try:
            return bool(self.J.espera_activa())
        except Exception:
            return False

    def _libre(self, video=True):
        """Claude sin hablar ni conversar, sin juego, despierta y sin modo concentración (para avisos que pueden esperar:
 precios, juegos gratis, clima; en modo concentración quedan guardados para después).
 02-12 (viendo_video.py): tampoco mientras ves un video o serie (y 20 s después), salvo video=False."""
        try:
            ocupada = self.j._ocupado_para_cuidados()
        except Exception:
            ocupada = False
        return (not ocupada and not self._en_juego() and not self._durmiendo()
                and not self.concentrado() and not (video and self._viendo_video()))

    def _callate_reciente(self):
        """03-12: True si dijiste "cállate" hace poco (claudia.callate_reciente; J de mentira = False)."""
        f = getattr(self.J, 'callate_reciente', None)
        try:
            return callable(f) and f() is True
        except Exception:
            return False

    def _viendo_video(self):
        """02-12: True si estás viendo un video/serie (Asistente.viendo_video_retener; Claudia de mentira = False)."""
        f = getattr(self.j, 'viendo_video_retener', None)
        try:
            return callable(f) and f() is True
        except Exception:
            return False

    def _libre_aviso(self):
        """02-12: libre para un aviso que va por decir_aviso: aunque estés viendo un video, entra a la espera de la voz
 (ahí se guarda y sale en el resumen "Mientras veías..."). Si una prueba reemplazó _libre, se usa esa."""
        try:
            return self._libre(video=False)
        except TypeError:
            return self._libre()

    # ------------------------------------------------------------ modo concentración (29-10, concentracion.py)
    def _conc(self):
        """El estado del modo concentración (se crea una vez; las pruebas no pasan por __init__)."""
        c = getattr(self, '_concentracion_obj', None)
        if c is None and concentracion is not None:
            def enviar(datos):
                be = getattr(self.J, 'brave_ext', None)
                if be is None:
                    return {'ok': False, 'error': 'sin_brave_ext'}
                return be.pedir('concentracion', datos, espera=3.0)
            try:
                if getattr(self.J, 'EN_PRUEBA', False):    # pruebas: nunca tocar la extensión ni memoria\ reales
                    import os
                    c = concentracion.Concentracion(
                        archivo=os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_concentracion',
                                             'concentracion.json'), enviar=None, cfg=self.cfg, log=self.log)
                else:
                    c = concentracion.Concentracion(enviar=enviar, cfg=self.cfg, log=self.log)
            except Exception as e:
                self.log('Concentración: no pude prepararla (%s)' % e, 'a')
                c = False
            self._concentracion_obj = c
        return c or None

    def _pomodoro(self):
        try:
            return dict(self.tempo.pomodoro) if self.tempo is not None and self.tempo.pomodoro else None
        except Exception:
            return None

    def concentrado(self):
        """True mientras corre el trabajo del pomodoro o el modo concentración a mano (silencia avisos que esperan)."""
        c = self._conc()
        try:
            return bool(c and c.activa(self._pomodoro()))
        except Exception:
            return False

    def _concentracion(self, t):
        c = self._conc()
        if c is None:
            return False
        r = concentracion.entender(t)
        if not r and temporizador is not None and temporizador._ESTADO_CORTO.match(temporizador._limpiar(t)):
            # choques 30-10: "¿cuánto le queda?" a secas con SOLO el modo concentración andando (sin temporizador,
            # alarma ni pomodoro: esos los contesta _temporizadores) iba al intérprete
            try:
                solo_conc = (c.encendido() and c.activa(self._pomodoro()) and not self._pomodoro()
                             and not (self.tempo is not None and self.tempo.activos()))
            except Exception:
                solo_conc = False
            r = ('estado', None) if solo_conc else None
        if not r:
            return False
        accion, seg = r
        self.log('Concentración: %s %s' % (accion, seg or ''), 'g')
        if not c.encendido():
            self.decir('El modo concentración está apagado en mis ajustes ("concentracion" en config).')
            return True
        pomo = self._pomodoro()
        if accion == 'estado':
            self.decir(c.frase_estado(pomo))
        elif accion == 'quitar':
            estaba = c.quitar(pomo)
            if not estaba:
                self.decir('No estabas en modo concentración.')
            else:
                self._conc_sin_aviso = True                  # ya lo dice esta respuesta: sin "terminó el modo"
                self._en_hilo(self._concentracion_cambio, None,
                              'Listo, quité el modo concentración%s.' % (
                                  ': el pomodoro sigue, pero sin tapar sitios'
                                  if pomo and pomo.get('fase') == 'trabajo' else ''))
        else:
            seg = c.activar(seg)
            self._en_hilo(self._concentracion_cambio, c.calcular(pomo),
                          'Listo, modo concentración por %s: tapo YouTube, Twitch y otros sitios que distraen, y '
                          'guardo mis avisos para después. Para quitarlo di: quita el modo concentración.'
                          % concentracion.minutos_hablados(seg))
        return True

    def _concentracion_cambio(self, cc, texto):
        """En un hilo: avisa a la extensión ya (sin esperar la vuelta del vigilante) y arma la respuesta."""
        c = self._conc()
        r = c.sincronizar(cc, forzar=True) or {}
        if cc is not None and not r.get('ok'):
            self.log('Concentración: la extensión de Brave no respondió (%s)' % (r.get('error') or '?'), 'a')
            texto += ' Ojo: la extensión de Claude en Brave no responde, así que esta vez no puedo tapar sitios.'
        return texto

    def _concentracion_vuelta(self):
        """Cada segundo (vigilante): entra/sale del modo, música y extensión."""
        c = self._conc()
        if c is None:
            return
        evento, cc = c.vuelta(self._pomodoro())
        actual = c.calcular(self._pomodoro())
        if evento:
            self.log('Concentración: %s (%s)' % ('empieza' if evento == 'entra' else 'termina',
                                                  cc[0] if cc else '?'), 'm')
            self._concentracion_musica(evento)
            f_luces = getattr(self.J, 'luces_concentracion', None)   # 26-11: luz blanca fría (luces_concentracion)
            if f_luces is not None:
                try:
                    f_luces(evento)
                except Exception as e:
                    self.log('Concentración: luces (%s)' % e, 'a')
            if evento == 'sale' and cc and cc[0] == 'manual' and not getattr(self, '_conc_sin_aviso', False):
                self.decir('Terminó el modo concentración. Ya destapé los sitios.', recordar=False)
            if evento == 'sale':
                self._conc_sin_aviso = False
        if c.necesita_envio(actual) and not getattr(self, '_conc_enviando', False):
            self._conc_enviando = True

            def enviar():
                try:
                    c.sincronizar(actual)
                finally:
                    self._conc_enviando = False
            threading.Thread(target=enviar, daemon=True, name='concentracion').start()

    def _concentracion_musica(self, evento):
        c = self._conc()
        musica = getattr(self.J, 'musica', None)
        if musica is None:
            return
        try:
            if evento == 'entra' and self.cfg('concentracion_pausar_musica', False):
                if self._algo_suena().get('musica'):
                    musica.pausar()
                    c.estado['musica_pausada'] = True
                    c._guardar()
            elif evento == 'sale' and c.estado.get('musica_pausada'):
                c.estado['musica_pausada'] = False
                c._guardar()
                musica.reanudar()
        except Exception as e:
            self.log('Concentración: música (%s)' % str(e)[:80], 'a')

    # ------------------------------------------------------------ volumen por programa (29-10, volumen_apps.py)
    def _volumen(self, t):
        if volumen_apps is None or not self.cfg('volumen_apps', True):
            return False
        p = volumen_apps.entender(t)
        if not p:
            return False
        try:
            if volumen_apps.conocida(p['app']):
                lista = None                                 # se lee en el hilo
            else:                                            # nombre raro: solo si hay un programa así sonando
                lista = volumen_apps.sesiones()
                if volumen_apps.elegir(p['app'], lista)[0] == 'nada':
                    return False
        except Exception:
            return False
        self.log('Volumen por programa: %s %s %s' % (p['accion'], p['app'], p.get('nivel') or ''), 'g')
        extra = self.cfg('juegos_extra_exe', []) or []
        self._en_hilo(lambda: volumen_apps.hacer(p, lista, extra_juegos=extra) or
                      'No encontré %s entre los programas que suenan.' % p['app'])
        return True

    def _aviso_celular(self, texto, importante=False):
        """14-11 (_antes_avisos_silencio): importante=True = la notificación del celular suena (recordatorios,
 temporizadores, encargos, reuniones); lo demás llega en silencio."""
        try:
            if importante:
                try:
                    self.J.celular_aviso(texto, importante=True)
                    return
                except TypeError:                    # J de mentira de las pruebas: celular_aviso(t)
                    pass
            self.J.celular_aviso(texto)
        except Exception:
            pass

    # --- 11-11: avisos importantes al celular por MD del bot de Discord (avisos_celular.py)
    def _avisador(self):
        if avisos_celular is None:
            return None
        try:
            return avisos_celular.iniciar(self.J)
        except Exception:
            return None

    def _aviso_importante(self, tipo, texto):
        """encargos / ofertas / respaldo: además del aviso de siempre, al celular por Discord si el PC está sin uso."""
        av = self._avisador()
        if av is not None:
            try:
                av.avisar(tipo, texto)
            except Exception as e:
                self.log('Avisos al celular: %s' % str(e)[:100], 'a')

    def _alarma_celular(self, texto):
        """Alarma / temporizador / recordatorio que sonó: al celular si nadie toca el PC (avisos_celular.alarma)."""
        av = self._avisador()
        if av is not None:
            try:
                av.alarma(texto)
            except Exception as e:
                self.log('Avisos al celular: %s' % str(e)[:100], 'a')

    def _avisos_celular(self, t):
        """Voz: "mándame los avisos al celular" / "no me mandes avisos al celular" / "mándame un aviso de prueba al
 celular" / "¿me estás mandando avisos al celular?"."""
        if avisos_celular is None:
            return False
        que = avisos_celular.entender(t)
        if not que:
            return False
        av = self._avisador()
        if av is None:
            return False
        self.log('Avisos al celular: pedido por voz (%s)' % que, 'g')
        if que == 'estado':
            self.decir(av.frase_estado())
            return True
        if que == 'prueba':
            if not av.activo():
                self.decir('Los avisos al celular están apagados. Si los quieres, dime: mándame los avisos al celular.')
                return True
            self.decir('Te mando un aviso de prueba por Discord.', recordar=False)

            def hacer():
                ok, motivo = av.prueba()
                return ('Listo, revisa tu celular: te llegó un mensaje directo de Claude en Discord.' if ok
                        else 'No pude mandarlo: %s.' % motivo)
            self._en_hilo(hacer)
            return True
        return self.avisos_celular_poner(que == 'encender', origen='voz')

    # ------------------------------------------------------------ actualizaciones pendientes (11-11, actualizaciones.py)
    def _act(self):
        """El avisador (estado en memoria\\actualizaciones.json; en pruebas, tmp\\prueba_actualizaciones)."""
        a = getattr(self, '_act_obj', None)
        if a is None and actualizaciones is not None:
            archivo = actualizaciones.ESTADO
            if getattr(self.J, 'EN_PRUEBA', False):
                archivo = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_actualizaciones',
                                       'actualizaciones.json')
            try:
                a = actualizaciones.Avisador(archivo, cfg=self.J.CFG)
            except Exception:
                a = actualizaciones.Avisador(archivo, cfg={})
            self._act_obj = a
        return a

    def _act_revisar(self, seguir=None):
        """Revisión de solo lectura (en un hilo). Pruebas: `_act_partes_prueba` = funciones falsas."""
        partes = getattr(self, '_act_partes_prueba', None)
        if partes is None and getattr(self.J, 'EN_PRUEBA', False):     # pruebas: nunca consultar el PC de verdad
            nada = (lambda: {'ok': False, 'error': 'prueba'})
            partes = {'windows': nada, 'nvidia': nada, 'programas': nada}
        res = actualizaciones.revisar(self.J.CFG, seguir=seguir, partes=partes)
        a = self._act()
        a.guardar_resultado(res)
        w, nv = res.get('windows') or {}, res.get('nvidia') or {}
        self.log('Actualizaciones: Windows %s importante(s), %s opcional(es)%s; NVIDIA %s -> %s; programas %s%s' % (
            len(w.get('importantes') or []) if w.get('ok') else '?', w.get('opcionales', '?'),
            ', REINICIO pendiente' if w.get('reinicio') else '', nv.get('instalada', '?'), nv.get('ultima') or '?',
            len((res.get('programas') or {}).get('lista') or []) if (res.get('programas') or {}).get('ok') else '?',
            '' if res.get('completa') else ' (incompleta)'), 'g')
        return res

    def _actualizaciones_voz(self, t):
        """Voz: "¿hay actualizaciones?", "¿está al día mi PC?", "¿hay driver nuevo de NVIDIA?", "instala las
 actualizaciones" (no lo hace: solo explica), "no me avises de las actualizaciones" / "activa el aviso..."."""
        if actualizaciones is None:
            return False
        que = actualizaciones.entender(t)
        if not que:
            return False
        self.log('Actualizaciones: pedido por voz (%s)' % que, 'g')
        if que == 'instalar':
            self.decir(actualizaciones.FRASE_INSTALAR)
            return True
        if que in ('apagar', 'encender'):
            on = que == 'encender'
            try:
                if getattr(self.J, 'EN_PRUEBA', False):
                    self.J.CFG['actualizaciones_aviso'] = on
                else:
                    self.J.guardar_config(actualizaciones_aviso=on)
            except Exception as e:
                self.log('Actualizaciones: no pude guardar el ajuste (%s)' % e, 'a')
            self.decir(actualizaciones.FRASE_ENCENDIDA if on else actualizaciones.FRASE_APAGADA)
            return True
        a = self._act()
        res = a.resultado()
        if res and a.edad_s() < 3 * 3600:                  # revisado hace poco: contesta enseguida
            self.decir(actualizaciones.respuesta(res, self.J.CFG))
            return True
        if getattr(self, '_act_revisando', False):
            self.decir('Estoy revisando las actualizaciones justo ahora. Pregúntame de nuevo en un minuto.', recordar=False)
            return True
        self.decir('Déjame revisar, tarda unos segundos.', recordar=False)
        self._act_revisando = True

        def hacer():
            try:
                return actualizaciones.respuesta(self._act_revisar(), self.J.CFG)
            finally:
                self._act_revisando = False
        self._en_hilo(hacer)
        return True

    def _vuelta_actualizaciones(self, ahora):
        """1 revisión al día en segundo plano (prioridad baja, nunca jugando) y 1 aviso como máximo al día, sin
 repetir lo mismo en 7 días. Solo dice el aviso con Claude libre (sin juego, despierta, sin concentración)."""
        if actualizaciones is None or not self.cfg('actualizaciones_aviso', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('actualizaciones_en_prueba', False):
            return
        if not hasattr(self, '_act_prox'):
            self._act_prox, self._act_aviso = 0.0, None
        if self._act_aviso and self._libre_aviso() and not self._a_distancia():
            texto, hs, t0 = self._act_aviso
            self._act_aviso = None
            if ahora - t0 < 8 * 3600 and dt.date.fromtimestamp(t0) == dt.date.fromtimestamp(ahora):
                self.decir_aviso(texto)                     # 02-12: después de tu pedido si estás hablando
                self._act().marcar(hs, ahora)
                self.log('Actualizaciones: avisé (%s)' % ', '.join(hs), 'g')
        if ahora < self._act_prox:
            return
        self._act_prox = ahora + 600                         # se mira cada 10 min si toca
        if (ahora - getattr(self, '_inicio', ahora) < 900 or getattr(self, '_act_revisando', False)
                or self._en_juego()):
            return
        try:
            import pc
            if pc.en_transmision():
                return
        except Exception:
            pass
        a = self._act()
        if not a.toca(ahora):
            return
        a.anotar_intento(ahora)
        self._act_revisando = True

        def correr():
            try:
                res = self._act_revisar(seguir=lambda: not self._en_juego())
                if res.get('completa'):
                    texto, hs = a.aviso(res)
                    if texto:
                        self._act_aviso = (texto, hs, time.time())
            except Exception as e:
                self.log('Actualizaciones: %s' % str(e)[:120], 'a')
            finally:
                self._act_revisando = False
        threading.Thread(target=correr, daemon=True, name='actualizaciones').start()

    # ------------------------------------------------------------ 12-11: letra de lo que suena (letra_sonando.py)
    def _guardar_cfg(self, **cambios):
        """Guarda ajustes (pruebas: solo en memoria, nunca config.json)."""
        try:
            if getattr(self.J, 'EN_PRUEBA', False):
                self.J.CFG.update(cambios)
            else:
                self.J.guardar_config(**cambios)
        except Exception as e:
            self.log('No pude guardar el ajuste %s (%s)' % (', '.join(cambios), e), 'a')

    def letra_sonando_poner(self, valor, origen='voz', hablar=True):
        """valor: 'on' | 'off' | 'romaji' (on + romaji) | 'romaji_si' | 'romaji_no'. Menú y voz."""
        v = str(valor)
        cambios = {}
        if v in ('on', 'romaji', 'encender'):
            cambios['letra_sonando'] = True
        elif v in ('off', 'apagar'):
            cambios['letra_sonando'] = False
        if v in ('romaji', 'romaji_si'):
            cambios['letra_sonando_romaji'] = True
            cambios.setdefault('letra_sonando', True)
        elif v == 'romaji_no':
            cambios['letra_sonando_romaji'] = False
        elif v == 'on':
            cambios['letra_sonando_romaji'] = False if origen == 'menú' else self.cfg('letra_sonando_romaji', True)
        ya = bool(self.cfg('letra_sonando', False))
        self._guardar_cfg(**cambios)
        self.log('Letra de lo que suena: %s (%s)' % (', '.join('%s=%s' % kv for kv in cambios.items()), origen), 'g')
        if hablar and letra_sonando is not None:
            if v in ('off', 'apagar'):
                self.decir(letra_sonando.FRASE_OFF)
            elif v == 'romaji_si':
                self.decir(letra_sonando.FRASE_ROMAJI_SI)
            elif v == 'romaji_no':
                self.decir(letra_sonando.FRASE_ROMAJI_NO)
            else:
                self.decir(letra_sonando.FRASE_ON_YA if ya else letra_sonando.FRASE_ON)
        return True

    def _letra_sonando_voz(self, t):
        """"Muéstrame la letra" / "quita la letra" / "la letra con romaji" / "sin romaji"."""
        if letra_sonando is None:
            return False
        que = letra_sonando.entender(t)
        if not que:
            return False
        return self.letra_sonando_poner(que, origen='voz')

    # ------------------------------------------------------------ 12-11: lanzamientos nuevos (lanzamientos.py)
    def _lanz_ruta(self):
        if getattr(self.J, 'EN_PRUEBA', False):
            return os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_lanzamientos', 'lanzamientos.json')
        return lanzamientos.ESTADO

    def _lanz_http(self):
        """Pruebas: `_lanz_http_prueba` = respuestas simuladas; en prueba sin eso, nunca a la red."""
        h = getattr(self, '_lanz_http_prueba', None)
        if h is None and getattr(self.J, 'EN_PRUEBA', False):
            def h(*a, **k):
                raise OSError('prueba: sin red')
        return h

    def _lanz_ocupado(self):
        """Jugando, transmitiendo o en reunión: ni revisar ni avisar."""
        if self._en_juego():
            return True
        try:
            import pc
            if pc.en_transmision():
                return True
        except Exception:
            pass
        try:
            return bool(self.j._en_reunion())
        except Exception:
            return False

    def _lanz_revisar(self):
        """Revisión de MusicBrainz (en un hilo). Devuelve el estado guardado."""
        ruta = self._lanz_ruta()
        estado = lanzamientos.cargar_estado(ruta)
        try:
            lanzamientos.revisar(self.J.CFG, estado, http=self._lanz_http(), log=self.log,
                                 seguir=lambda: not self._en_juego())
        finally:
            lanzamientos.guardar_estado(estado, ruta)
        return estado

    def _lanz_preguntar(self, item, estado):
        """Dice "X sacó canción nueva: Y. ¿La pongo?" y deja el sí/no pendiente (60 s)."""
        lanzamientos.marcar_avisado(estado, item)
        lanzamientos.guardar_estado(estado, self._lanz_ruta())
        self.j.pc_pendiente = ('lanzamientos', 'poner', time.time(), item)
        self.decir(lanzamientos.frase_aviso(item), recordar=False)
        self.log('Lanzamientos: avisé "%s" de %s (%s)' % (item.get('titulo'), item.get('artista'), item.get('fecha')),
                 'g')

    def _lanzamientos_voz(self, t):
        """"¿Hay lanzamientos nuevos?", "no me avises de lanzamientos", "avísame de los lanzamientos"."""
        if lanzamientos is None:
            return False
        que = lanzamientos.entender(t)
        if not que:
            return False
        if que in ('apagar', 'encender'):
            on = que == 'encender'
            self._guardar_cfg(lanzamientos=on)
            self.log('Lanzamientos: %s (voz)' % ('encendidos' if on else 'apagados'), 'g')
            self.decir(lanzamientos.FRASE_ON if on else lanzamientos.FRASE_OFF)
            return True
        if getattr(self, '_lanz_revisando', False):
            self.decir('Estoy revisando justo ahora. Pregúntame de nuevo en un minuto.', recordar=False)
            return True
        self.decir(lanzamientos.FRASE_REVISANDO, recordar=False)
        self._lanz_revisando = True

        def hacer():
            try:
                estado = self._lanz_revisar()
                item = lanzamientos.elegir(estado, self.J.CFG)
                if item is None:
                    return lanzamientos.FRASE_NADA
                self._lanz_preguntar(item, estado)
                return None
            except Exception as e:
                self.log('Lanzamientos: %s' % str(e)[:120], 'a')
                return 'No pude revisar los lanzamientos, parece que no hay internet.'
            finally:
                self._lanz_revisando = False
        self._en_hilo(hacer)
        return True

    def _responder_lanzamiento(self, texto):
        """Sí = musica.poner la busca y la pone; no = nada."""
        pend = self.j.pc_pendiente
        item = pend[3] if len(pend) > 3 else {}
        if time.time() - pend[2] > 60:
            self.j.pc_pendiente = None
            return False
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        es_si = si_no.si(n, r'si|sip|dale|ponla|ponlo|ponmela|ponmelo|por favor|porfa|claro|obvio|de una|a ver',
                         corto=r'ya|ok|okey|bueno|eso', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|despues|ahora no|luego|otro dia|dejalo|nada',
                                       max_palabras=5)
        if not es_si and not es_no:
            self.j.pc_pendiente = None                   # otra cosa: se atiende como pedido nuevo
            return False
        self.j.pc_pendiente = None
        if es_no:
            self.decir('Ya, otro día.', recordar=False)
            return True
        consulta = lanzamientos.consulta_musica(item)
        try:                                             # 02-12 noche 2 (noche_mi_voz): muda y sin reconocer tu voz
            if getattr(self.J, 'noche_bloquea_ruido', lambda: False)():
                self.log('Lanzamientos: de noche no pongo música sin reconocer tu voz', 'a')
                return True
        except Exception:
            pass
        self.log('Lanzamientos: sí -> pongo "%s"' % consulta, 'g')
        try:
            import musica
        except Exception:
            musica = None
        if musica is None or not consulta:
            self.decir('Uy, no pude buscarla.')
            return True
        self._en_hilo(musica.poner, consulta)
        return True

    def lanzamientos_poner(self, on, origen='menú'):
        self._guardar_cfg(lanzamientos=bool(on))
        self.log('Lanzamientos: %s (%s)' % ('encendidos' if on else 'apagados', origen), 'g')
        return True

    def _vuelta_lanzamientos(self, ahora):
        """1 revisión al día (15 min tras arrancar, nunca jugando/transmitiendo/en reunión) y máx. 1 aviso al día,
 solo con Claude libre y en el PC."""
        if lanzamientos is None or not self.cfg('lanzamientos', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('lanzamientos_en_prueba', False):
            return
        if ahora < getattr(self, '_lanz_prox', 0.0):
            return
        self._lanz_prox = ahora + 300                      # se mira cada 5 min si toca
        if ahora - getattr(self, '_inicio', ahora) < 900 or getattr(self, '_lanz_revisando', False):
            return
        if self._lanz_ocupado():
            return
        estado = lanzamientos.cargar_estado(self._lanz_ruta())
        if lanzamientos.toca_revisar(estado):
            self._lanz_revisando = True

            def correr():
                try:
                    self._lanz_revisar()
                except Exception as e:
                    self.log('Lanzamientos: %s' % str(e)[:120], 'a')
                finally:
                    self._lanz_revisando = False
            threading.Thread(target=correr, daemon=True, name='lanzamientos').start()
            return
        if not lanzamientos.toca_avisar(estado) or not self._libre() or self._a_distancia():
            return
        if self.j.pc_pendiente is not None:                # otra pregunta esperando: después
            return
        item = lanzamientos.elegir(estado, self.J.CFG)
        if item is None:
            lanzamientos.guardar_estado(estado, self._lanz_ruta())
            return
        self._lanz_preguntar(item, estado)

    # ------------------------------------------------------------ 02-12: capítulos nuevos de Crunchyroll
    # (capitulos_nuevos.py, AniList: solo lectura, 0 tokens). Historial "Capítulos nuevos de Crunchyroll (02-12)".
    def _cap_ruta(self):
        if getattr(self.J, 'EN_PRUEBA', False):
            return os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_capitulos', 'capitulos_nuevos.json')
        return capitulos_nuevos.ESTADO

    def _cap_http(self):
        """Pruebas: `_cap_http_prueba` = respuestas simuladas; en prueba sin eso, nunca a la red."""
        h = getattr(self, '_cap_http_prueba', None)
        if h is None and getattr(self.J, 'EN_PRUEBA', False):
            def h(*a, **k):
                raise OSError('prueba: sin red')
        return h

    def _cap_video(self):
        """¿Suena un video o anime (modo "viendo anime", viendo_video.py, o el detector de video_mi_voz)? Entonces no
 se avisa (este aviso NO se guarda para después: "¿te lo pongo?" con la serie ya puesta no sirve)."""
        if self._viendo_video():
            return True
        try:
            return bool(self.j._video_detector())
        except Exception:
            return False

    def _cap_avisar(self, item, estado, frase, auto=False):
        """Anota el aviso (1 vez por capítulo) y deja "sí" (60 s) / "pónmelo" (unos minutos) esperando."""
        capitulos_nuevos.marcar_avisado(estado, item)
        capitulos_nuevos.guardar_estado(estado, self._cap_ruta())
        capitulos_nuevos.poner_aviso(item)
        self.j.pc_pendiente = ('capitulo', 'poner', time.time(), item)
        self.log('Capítulos nuevos: %s "%s" capítulo %s' % ('avisé' if auto else 'respondí', item.get('titulo'),
                                                             item.get('ep')), 'g')
        if auto:
            self.decir_aviso(frase)
            return None
        return frase

    def _cap_poner(self, item):
        """Pone el capítulo en Crunchyroll (streaming.py, en un hilo)."""
        capitulos_nuevos.olvidar_aviso()
        try:                                             # de noche, muda y sin reconocer tu voz: nada (como la música)
            if getattr(self.J, 'noche_bloquea_ruido', lambda: False)():
                self.log('Capítulos nuevos: de noche no pongo videos sin reconocer tu voz', 'a')
                return True
        except Exception:
            pass
        self.log('Capítulos nuevos: pongo "%s" capítulo %s' % (item.get('titulo'), item.get('ep')), 'g')
        poner = getattr(self, '_cap_poner_prueba', None)
        if poner is None and getattr(self.J, 'EN_PRUEBA', False):
            poner = lambda it: 'Poniendo %s (prueba).' % it.get('titulo')      # noqa: E731 pruebas: nada real

        def capitulo_poner():
            if poner is not None:
                return poner(item)
            import streaming
            frase = capitulos_nuevos.poner(item)
            if streaming.hay_pregunta():                 # "¿Era X o Y?" (si tuvo que buscar)
                self.j.pc_pendiente = ('streaming', None, time.time())
            return frase
        self._en_hilo(capitulo_poner)
        return True

    def _capitulo_voz(self, t):
        """"Pónmelo" (unos minutos tras el aviso), "¿hay capítulo nuevo de Mashle?", "no me avises de los capítulos
 nuevos" / "avísame de los capítulos nuevos"."""
        if capitulos_nuevos is None:
            return False
        item = capitulos_nuevos.aviso_vigente(self.J.CFG)
        if item is not None and capitulos_nuevos.es_ponlo(t):
            if isinstance(self.j.pc_pendiente, tuple) and self.j.pc_pendiente[:1] == ('capitulo',):
                self.j.pc_pendiente = None
            return self._cap_poner(item)
        que = capitulos_nuevos.entender(t)
        if not que:
            return False
        accion, nombre = que
        if accion in ('apagar', 'encender'):
            on = accion == 'encender'
            self._guardar_cfg(aviso_capitulo_nuevo=on)
            self.log('Capítulos nuevos: avisos %s (voz)' % ('encendidos' if on else 'apagados'), 'g')
            self.decir(capitulos_nuevos.FRASE_ON if on else capitulos_nuevos.FRASE_OFF)
            return True
        if getattr(self, '_cap_revisando', False):
            self.decir('Estoy revisando justo ahora. Pregúntame de nuevo en un minuto.', recordar=False)
            return True
        self.decir(capitulos_nuevos.FRASE_REVISANDO, recordar=False)
        self._cap_revisando = True

        def capitulo_revisar():
            ruta = self._cap_ruta()
            try:
                estado = capitulos_nuevos.cargar_estado(ruta)
                frase, item = capitulos_nuevos.preguntar(self.J.CFG, estado, nombre, http=self._cap_http(),
                                                         ruta_streaming=getattr(self, '_cap_streaming_prueba', None))
                if item is not None:
                    return self._cap_avisar(item, estado, frase)
                capitulos_nuevos.guardar_estado(estado, ruta)
                return frase
            except Exception as e:
                self.log('Capítulos nuevos: %s' % str(e)[:120], 'a')
                return 'No pude revisar los capítulos, parece que no hay internet.'
            finally:
                self._cap_revisando = False
        self._en_hilo(capitulo_revisar)
        return True

    def _responder_capitulo(self, texto):
        """"¿Te lo pongo?": sí / pónmelo = lo pone; no = nada; otra cosa = pedido nuevo (y "pónmelo" sigue valiendo
 unos minutos)."""
        pend = self.j.pc_pendiente
        item = pend[3] if len(pend) > 3 else {}
        if time.time() - pend[2] > 60:
            self.j.pc_pendiente = None
            return False
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        es_si = capitulos_nuevos.es_ponlo(texto) or si_no.si(
            n, r'si|sip|dale|ponlo|ponmelo|por favor|porfa|claro|obvio|de una|a ver|veamoslo',
            corto=r'ya|ok|okey|bueno|eso', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|despues|ahora no|luego|otro dia|dejalo|nada|mas rato',
                                       max_palabras=5)
        if not es_si and not es_no:
            self.j.pc_pendiente = None
            return False
        self.j.pc_pendiente = None
        if es_no:
            capitulos_nuevos.olvidar_aviso()
            self.decir('Ya, después.', recordar=False)
            return True
        return self._cap_poner(item)

    def _vuelta_capitulos(self, ahora):
        """Revisa AniList cada 2.5 h como máximo (nunca jugando/transmitiendo/en reunión) y avisa solo desde las 18:00,
 1 vez por capítulo, con Claude libre, sin video sonando y en el PC (máx. 1 aviso cada 20 min)."""
        if capitulos_nuevos is None or not self.cfg('aviso_capitulo_nuevo', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('capitulos_en_prueba', False):
            return
        if ahora < getattr(self, '_cap_prox', 0.0):
            return
        self._cap_prox = ahora + 300                       # se mira cada 5 min si toca
        if ahora - getattr(self, '_inicio', ahora) < 600 or getattr(self, '_cap_revisando', False):
            return
        if self._lanz_ocupado():                           # jugando, transmitiendo o en reunión
            return
        cfg = self.J.CFG
        ruta = self._cap_ruta()
        estado = capitulos_nuevos.cargar_estado(ruta)
        if capitulos_nuevos.toca_revisar(estado, cfg, ahora):
            self._cap_revisando = True

            def correr():
                try:
                    capitulos_nuevos.revisar(cfg, estado, http=self._cap_http(), ahora=ahora, log=self.log,
                                             ruta_streaming=getattr(self, '_cap_streaming_prueba', None),
                                             seguir=lambda: not self._en_juego())
                except Exception as e:
                    estado['ultima_revision'] = int(ahora - 2 * 3600)     # sin red: otra vez en ~30 min
                    self.log('Capítulos nuevos: %s' % str(e)[:120], 'a')
                finally:
                    try:
                        capitulos_nuevos.guardar_estado(estado, ruta)
                    except Exception:
                        pass
                    self._cap_revisando = False
            if getattr(self, '_cap_sin_hilo', False):      # pruebas
                correr()
            else:
                threading.Thread(target=correr, daemon=True, name='capitulos_nuevos').start()
            return
        if not capitulos_nuevos.en_horario(cfg, ahora):
            return
        if not self._libre() or self._a_distancia() or self._cap_video():
            return
        if self.j.pc_pendiente is not None or ahora - getattr(self, '_cap_ultimo', 0.0) < 1200:
            return
        lista = capitulos_nuevos.nuevos(estado, cfg, ahora)
        if not lista:
            return
        self._cap_ultimo = ahora
        self._cap_avisar(lista[0], estado, capitulos_nuevos.frase_aviso(lista[0]), auto=True)

    def avisos_celular_poner(self, on, origen='voz', hablar=True):
        """Enciende o apaga los avisos al celular (config "avisos_celular")."""
        on = bool(on)
        try:
            if getattr(self.J, 'EN_PRUEBA', False):
                self.J.CFG['avisos_celular'] = on          # pruebas: solo en memoria, nunca config.json
            else:
                self.J.guardar_config(avisos_celular=on)
        except Exception as e:
            self.log('Avisos al celular: no pude guardar el ajuste (%s)' % e, 'a')
        self.log('Avisos al celular: %s (%s)' % ('encendidos' if on else 'apagados', origen), 'g')
        if hablar and avisos_celular is not None:
            self.decir(avisos_celular.FRASE_ENCENDIDA if on else avisos_celular.FRASE_APAGADA)
        return True

    def _aviso_con_enlaces(self, texto, enlaces, celular=None):
        """11-11: aviso al historial del PC (rol 'aviso', enlaces clicables [(texto, url)], de a 10) y al celular, UNA
 vez (celular_aviso también lo guardaría en el historial, pero sin enlaces: aquí no se usa)."""
        hist = getattr(self.J, 'historial_agregar', None)
        pub = getattr(self.J, 'celular_publicar', None)
        if hist is None or pub is None:
            self._aviso_celular(celular or texto)
            return
        enlaces = list(enlaces or [])
        try:
            hist('aviso', texto, enlaces=enlaces[:10])
            for i in range(10, len(enlaces), 10):
                hist('aviso', '(sigue la lista)', enlaces=enlaces[i:i + 10])
        except Exception:
            pass
        try:
            pub('aviso', texto=celular or texto)
        except Exception:
            pass

    # ------------------------------------------------------------ entender
    def entender(self, t, n):
        """True si la frase era de alguna de las 4 funciones (y ya se atendió)."""
        try:
            if self._iniciativa(t):                       # 11-11: "no me hables por tu cuenta" / "puedes hablarme..."
                return True
            if self._viendo_video_voz(t):                 # 02-12: "Claude, ¿qué me perdí?" / "dime los avisos"
                return True
            if self._finde_pega_voz(t):                   # 21-11: "este finde avísame de el trabajo" / "no me hables..."
                return True
            if self._steam_local(t):                      # 02-12: "¿cuántas horas llevo en Terraria?" (antes que mi_dia,
                return True                               # horas y las actualizaciones de Windows)
            if self._capitulo_voz(t):                     # 02-12: "pónmelo" (tras el aviso) / "¿hay capítulo nuevo de X?"
                return True
            if self._claude_da_yo_voz(t):                   # 12-11: "¿quién eres?" / "preséntate" (solo Claude)
                return True
            if self._apagalo_voz(t):                      # 26-11: "apágalo" a secas (música o pregunta qué)
                return True
            if self._memes_voz(t):                        # 26-11: "haz el beam" / "Claude, meme" (al azar) (antes que
                return True                               # el maitake, el La La La Pi Pi Pi y el canto)
            if self._maitake_voz(t):                      # 25-11: "haz el maitake" / "guru guru" (antes que el canto)
                return True
            if self._lalapipi_voz(t):                     # 24-11: "haz el la la la pi pi pi" (antes que el canto)
                return True
            if self._comandos_voz(t):                     # 13-11: "muéstrame los comandos" / "¿qué sabes hacer?"
                return True
            if self._automatizaciones(t):                 # 12-11: "cada lunes a las 9 dime mis encargos" (antes que
                return True                               # temporizadores, recordatorios y encargos)
            if self._resumenes_proy(t):                       # 19-11: "¿qué resumenes me faltan subir?" / "esa ya la subí"
                return True
            if self._resumenes(t):                            # 19-11: "haz el resumen de la última reunión" (resumenes_auto)
                return True
            if self._pendientes_info(t):                  # 19-11: "estoy esperando de Ana X" / "¿qué información
                return True                               # me falta?" (antes que el consultor)
            if self._consultor(t):                      # 19-11: "¿qué puedo adelantar?" / "¿qué le pido a Ana?"
                return True                               # (antes que documentos, encargos y trabajo)
            if self._docs_pregunta(t):                    # 12-11: "¿qué dice el TDR de X sobre los cobros?" (antes que
                return True                               # encargos; sin documentos del proyecto sigue en encargos)
            if self._letra_sonando_voz(t):                # 12-11: "muéstrame la letra" / "quita la letra"
                return True
            if self._lanzamientos_voz(t):                 # 12-11: "¿hay lanzamientos nuevos?" / "no me avises de..."
                return True
            if self._nota_dia(t):                        # 12-11: "hoy estoy cansado, sé suave" / "olvida la nota"
                return True
            if self._chistes(t):                          # 12-11: "cuéntame un chiste" (banco local por personalidad)
                return True
            if self._otra_forma(t):                       # 12-11: "dilo de otra forma" / "más simple" / "más corto"
                return True
            # 12-11 (_antes_japones_extra): ANTES de la palabra del día ("dime cómo se dice X en keigo" no es "una
            # palabra formal"); "dime una palabra en keigo" / "quiero aprender keigo" siguen siendo de palabra_dia
            if self._keigo_voz(t):                        # 12-11: "¿cómo digo 'voy mañana' en keigo?"
                return True
            if self._ejemplos_ja_voz(t):                  # 12-11: "dame un ejemplo con mairu" / "¿cómo se usa 参る?"
                return True
            if self._kanji_dia_voz(t):                    # 12-11: "kanji del día" / "¿cómo se escribe 参?"
                return True
            if self._palabra_dia_voz(t):                  # 11-11: "¿cuál es la palabra del día?" / "otra palabra en japonés"
                return True
            if self._diario_claude_voz(t):                  # 11-11: "léeme tu diario" / "¿qué escribiste ayer?"
                return True
            if self._suena_voz(t):                        # 25-11: "Claude, ¿qué soñaste?" (suena.py)
                return True
            if self._wrapped_voz(t):                      # 12-11: "mi resumen del mes" / "Claude wrapped"
                return True
            if self._cierre_dia(t):                       # 12-11: "cierra mi día" / "¿cómo me fue hoy en el trabajo?"
                return True
            if self._silencio_reuniones(t):               # 12-11: "no estoy en una reunión" / "silénciate en las reuniones"
                return True
            if self._almuerzo(t):                         # 12-11: "no me preguntes si almorcé"
                return True
            if self._cuentas(t):                          # 26-11: "anota la cuenta de la luz, vence el 5" (cuentas.py)
                return True
            if self._registro_horas(t):                   # 26-11: "arma la registro de horas extra" (antes que _horas)
                return True
            if self._camara(t):                           # 12-11: "vigila mi postura" / "activa los gestos"
                return True
            if self._dieta(t):                            # 03-12: dieta.py (solo con `dieta_activa`; apagada = nada)
                return True
            if self._una_mas(t):                       # 11-11: "una más" / "déjame jugar tranquilo"
                return True
            if self._ropa_clima_voz(t):                   # 11-11: "vístete según el clima" / "no te cambies con el clima"
                return True
            if self._avisos_celular(t):                   # 11-11: "mándame / no me mandes los avisos al celular"
                return True
            if self._actualizaciones_voz(t):              # 11-11: "¿hay actualizaciones?" / "¿está al día mi PC?"
                return True
            if self._vulnerabilidades(t):                 # 19-11: "¿hay vulnerabilidades nuevas?" / "X usa Drupal 10"
                return True
            if self._frases_anime_voz(t):                 # 12-11: "guarda esta frase" (antes que "guarda esto")
                return True
            if self._captura_nota(t):                   # 11-11: "guarda esto" / "¿qué guardé hoy?"
                return True
            if self._que_dice(t):                         # 12-11: "¿qué dice esto?" / "¿qué significa X?" (60 s)
                return True
            if self._trabajo(t):                          # 05-11: pendientes de Chat y preparar reunión
                return True
            # 04-11: "el avance 1 de X se cambió al 13 de noviembre" ANTES de agendar ("cambia ... al jueves" = mover)
            if self._encargos_cambios(t):
                return True
            if self._juego_claude(t):                       # 12-11: "juguemos piedra, papel o tijera" / "adivina el número"
                return True
            if self._celebrar(t):                         # 11-11: "terminé el informe", "lo logré", "Claude, celebra"
                return True
            if dia_extra is not None and dia_extra.entender(self, t):     # 29-10: modo transmisión y agendar
                return True
            return (self._concentracion(t) or self._mi_dia(t) or self._horas(t) or self._temporizadores(t) or self._volumen(t) or self._encargos(t)
                    or self._mis_productos(t)                          # 16-11: "agrega X a mis ofertas" / "quita X..."
                    or self._mis_ofertas(t) or self._aires(t)          # 11-11: antes de juegos y precios
                    or self._comprar(t)                                 # 12-11: "quiero comprar X" (comprar.py)
                    or self._certiprof(t) or self._juegos(t) or self._precios(t) or self._portapapeles(t)
                    or self._rutina(t))
        except Exception as e:
            self.log('Funciones del día: %s' % str(e)[:150], 'r')
            return False

    def reconoce(self, t):
        """Choques 30-10: ¿esta frase (un trozo de "pausa la música y pon un temporizador de 5 minutos") la atendería
 entender()? SOLO mira (los entender puros de cada módulo): no hace nada. Lo usa Asistente._es_orden_local
 para las órdenes compuestas (antes el temporizador se comía la frase entera y la música no se pausaba)."""
        try:
            mods = []
            if dia_extra is not None:
                mods += [getattr(dia_extra, 'transmision', None), getattr(dia_extra, 'agendar', None),
                         getattr(dia_extra, 'reuniones', None)]          # 30-10: "únete a la reu"
            mods += [concentracion, juegos_gratis, certiprof, precios, rutina, slack_pendientes]   # 05-11: Chat pendientes
            mods += [correos_resumen]                                                  # 11-11: mensajes importantes
            mods += [aires_ofertas, mis_ofertas]                                       # 11-11: aires, mis ofertas
            if self.cfg('ofertas_productos', True):
                mods += [mis_productos]                                                # 16-11: agrega/quita productos
            if self.cfg('comprar_buscar', True):
                mods += [comprar]                                                      # 12-11: "quiero comprar X"
            mods += [captura_nota]                                                     # 11-11: "guarda esto"
            mods += [viendo_video]                                                     # 02-12: "¿qué me perdí?"
            if self.cfg('nota_dia', True):
                mods += [nota_dia]                                                     # 12-11: nota del día
            if self.cfg('chistes', True):
                mods += [chistes]                                                      # 12-11: "cuéntame un chiste"
            if que_dice is not None and que_dice.entender(t):                          # 12-11: "¿qué dice esto?"
                return True
            if frases_anime is not None and frases_anime.entender(t):                  # 12-11: frases del anime
                return True
            if automatizaciones is not None and automatizaciones.reconoce(self, t):    # 12-11: tareas automáticas
                return True
            if preguntar_docs is not None and preguntar_docs.reconoce(self, t):        # 12-11: pregúntale a tus docs
                return True
            if consultor_proyectos is not None and consultor_proyectos.reconoce(self, t):   # 19-11: consultor
                return True
            if vulnerabilidades is not None and vulnerabilidades.reconoce(self, t):         # 19-11: vulnerabilidades
                return True
            if resumenes_auto is not None and resumenes_auto.reconoce(self, t):                 # 19-11: resumenes automáticas
                return True
            if resumenes_proyectos is not None and resumenes_proyectos.reconoce(self, t):       # 19-11: resumenes sin subir
                return True
            if pendientes_info is not None and pendientes_info.reconoce(self, t):       # 19-11: lo que esperas
                return True
            if self.cfg('celebrar', True):
                mods += [celebrar]                                                     # 11-11: "lo logré"
            if juegos_claude is not None and self.cfg('juegos_claude', True) and juegos_claude.entender(t):
                return True                                               # 12-11: juegos con Claude
            if semaforo is not None and semaforo.entender(t):                          # 06-11: semáforo
                return True
            if semana is not None and semana.entender(t):                              # 11-11: preparar la semana
                return True
            if semana is not None and (semana.entender_plan(t) or semana.entender_calendario_pc(t)):   # 19-11: plan
                return True
            if iniciativa is not None and iniciativa.entender(t):                      # 11-11: iniciativa
                return True
            if finde_sin_pega is not None and finde_sin_pega.entender(t):              # 21-11: finde sin pega
                return True
            if (iniciativa is not None and self.cfg('claude_da_yo', True)
                    and (iniciativa.entender_presentacion(t) or iniciativa.entender_dayo(t))
                    and self._es_claude()):                       # 12-11: "¿quién eres?" (Claude); 28-11: "Claude dayo"
                return True
            if lalapipi is not None and self.cfg('lalapipi', True) and lalapipi.entender(t):
                return True                                               # 24-11: La La La Pi Pi Pi
            if maitake is not None and self.cfg('maitake', True) and maitake.entender(t):
                return True                                               # 25-11: Maitake maitake guru guru guru
            if memes is not None and self.cfg('memes', True) and memes.entender(t):
                return True                                               # 26-11: memes nuevos
            if palabra_dia is not None and palabra_dia.entender(t):                    # 11-11: palabra del día
                return True
            if self._japones_extra_reconoce(t):            # 12-11: keigo, frases de ejemplo, kanji del día
                return True
            if diario_claude is not None and self.cfg('diario_claude', True) and diario_claude.entender(t):
                return True                                               # 11-11: diario propio de Claude
            if suena is not None and self.cfg('suena', True) and suena.entender(t):
                return True                                               # 25-11: "¿qué soñaste?"
            if wrapped is not None and self.cfg('wrapped', True) and wrapped.entender(t):
                return True                                               # 12-11: Claude Wrapped del mes
            if comandos_voz is not None and comandos_voz.entender(t):
                return True                                               # 13-11: "muéstrame los comandos"
            if cierre_dia is not None and cierre_dia.entender(t):                      # 12-11: cierre del día
                return True
            if silencio_reuniones is not None and silencio_reuniones.entender(t):      # 12-11: silencio en reuniones
                return True
            if almuerzo is not None and almuerzo.entender(t):                          # 12-11: ¿almorzaste?
                return True
            if dieta is not None and dieta.entender_activa(t, self.J.CFG):            # 03-12: dieta (si está activa)
                return True
            if cuentas is not None and cuentas.entender(t):                          # 26-11: cuentas por cancelar
                return True
            if cuentas_mes is not None and cuentas_mes.entender(t, con_ultima=False):  # 02-12: cuentas del mes
                return True
            if registro_horas is not None and registro_horas.entender(t):              # 26-11: registro horas extra
                return True
            if una_mas is not None and una_mas.entender(t, self._um_tras_aviso()):    # 11-11: una más
                return True
            if ropa_clima is not None and ropa_clima.entender(t):                      # 11-11: ropa según el clima
                return True
            if actualizaciones is not None and actualizaciones.entender(t):            # 11-11: actualizaciones
                return True
            if letra_sonando is not None and letra_sonando.entender(t):                # 12-11: letra de lo que suena
                return True
            if lanzamientos is not None and lanzamientos.entender(t):                  # 12-11: lanzamientos nuevos
                return True
            if preparar_reunion is not None and preparar_reunion.entender(t):          # 05-11: preparar reunión
                return True
            if self.cfg('encargos', True):
                mods.append(encargos)                                     # 04-11: "¿qué encargos tengo hoy?"
                mods.append(encargos_cambios)                             # 04-11: "ya entregué el informe 3 de X"
            if any(m is not None and m.entender(t) for m in mods):
                return True
            if (mi_dia is not None and horas is not None and self.cfg('mi_dia', True)
                    and mi_dia.entender(t, self._hor().lista())):
                return True                                               # 11-11: "¿cuánto jugué hoy?"
            if horas is not None and self.cfg('horas', True) and horas.entender(t, self._hor().lista()):
                return True                                               # 05-11: "¿cuántas horas llevo hoy?"
            if temporizador is not None and temporizador.entender(t, bool(self.tempo and self.tempo.activos())):
                return True
            if portapapeles is not None and portapapeles.entender(t):
                return True
            if volumen_apps is not None and self.cfg('volumen_apps', True):
                p = volumen_apps.entender(t)
                if p and volumen_apps.conocida(p['app']):
                    return True
        except Exception:
            return False
        return False

    # --- temporizadores, alarmas y pomodoro
    # --- 05-11: pendientes de Chat y preparar reuniones (slack_pendientes.py, preparar_reunion.py)
    def _chat_obj(self):
        if slack_pendientes is None:
            return None
        if getattr(self, '_chat_p', None) is None:
            self._chat_p = slack_pendientes.SlackPendientes(cfg=getattr(self.J, 'CFG', {}), log=self.log)
        return self._chat_p

    def _prep_obj(self):
        if preparar_reunion is None:
            return None
        if getattr(self, '_prep_r', None) is None:
            self._prep_r = preparar_reunion.PrepararReunion(cfg=getattr(self.J, 'CFG', {}), log=self.log,
                                                            cal=getattr(self.J, 'calendario', None))
        return self._prep_r

    def _frase_semaforo(self, ahora=None, con_verdes=False):
        """06-11 (semaforo.py): '' si no hay rojos ni amarillos (salvo con_verdes, para la voz)."""
        if semaforo is None or encargos is None:
            return ''
        reg = self._hor() if horas is not None else None
        lista, hoy, alias = semaforo.desde_objetos(self._ent(), reg, ahora, self.cfg)
        return semaforo.frase(lista, hoy, alias, con_verdes=con_verdes)

    # --- 11-11: preparar la semana (semana.py, local, 0 tokens)
    def _semana_ruta(self):
        import os
        base = os.path.dirname(os.path.abspath(__file__))
        if getattr(self.J, 'EN_PRUEBA', False):
            return os.path.join(base, 'tmp', 'prueba_semana', 'semana_resumen.json')
        return os.path.join(base, 'memoria', 'semana_resumen.json')

    def _semana_armar(self, ahora=None):
        """semana.armar() con los datos reales: calendario, encargos, semáforo y horas de la semana pasada."""
        ahora = ahora or dt.datetime.now()
        hoy = ahora.date()
        desde, hasta, _ = semana.rango_semana(hoy)
        eventos, cal_ok = None, False
        cal = getattr(self.J, 'calendario', None)
        try:
            if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                z = getattr(cal, 'ZONA', None)
                eventos = cal._eventos_rango(dt.datetime.combine(desde, dt.time.min, z),
                                             dt.datetime.combine(hasta + dt.timedelta(days=1), dt.time.min, z))
                cal_ok = True
        except Exception as e:
            self.log('Semana: calendario (%s)' % str(e)[:100], 'a')
        ents, lista_sf, alias, tot = [], None, None, None
        reg = None
        try:
            reg = self._hor() if (horas is not None and self.cfg('horas', True)) else None
        except Exception:
            reg = None
        try:
            obj = self._ent() if encargos is not None else None
            if obj is not None:
                ents = [e for e in ((obj.datos(ahora) or {}).get('encargos') or []) if isinstance(e, dict)]
                if semaforo is not None and self.cfg('semaforo_proyectos', True):
                    lista_sf, _, alias = semaforo.desde_objetos(obj, reg, ahora, self.cfg)
        except Exception as e:
            self.log('Semana: encargos/semáforo (%s)' % str(e)[:100], 'a')
        try:
            if reg is not None:
                d, h = semana.semana_pasada(hoy)
                tot = reg.totales(d, h)
                if alias is None:
                    alias = reg.lista()
        except Exception as e:
            self.log('Semana: horas (%s)' % str(e)[:100], 'a')
        corto_f = (lambda p: semaforo.corto(p, alias)) if (semaforo is not None and alias) else None
        return semana.armar(hoy, eventos, ents, lista_sf, tot, corto_f=corto_f, cal_ok=cal_ok)

    def _semana_detalle(self, r):
        """Detalle al globo/historial y al celular (la voz dice solo lo corto)."""
        texto = r['voz'] + '\n\n' + r['detalle']
        hist = getattr(self.J, 'historial_agregar', None)
        try:
            if hist is not None:
                hist('aviso', texto)
        except Exception:
            pass
        self._aviso_celular(texto)

    def _semana_voz(self, t):
        if semana is None or not semana.entender(t):
            return False
        self.log('Semana: pedido por voz', 'g')
        if not self.cfg('semana_resumen', True):
            self.decir('El resumen de la semana está apagado en la configuración.')
            return True

        def hacer():
            try:
                r = self._semana_armar()
            except Exception as e:
                self.log('Semana: %s' % str(e)[:120], 'a')
                return 'No pude armar el resumen de la semana.'
            self._semana_detalle(r)
            extra = self._plan_y_enviar(proxima=False, motivo='voz (resumen)')     # 19-11: + plan al celular
            return (r['voz'] or 'No tengo nada anotado para la semana.') + extra
        self._en_hilo(hacer)
        return True

    # --- 19-11 (idea 20): plan de la semana por día (semana.armar_plan, 0 tokens) al celular (Buzón + Calendario de la
    # app 1.14) y a informes\semana_AAAA-MM-DD.html; ventana del calendario en el PC (avatar3d\calendario.html)
    def _plan_rutas(self):
        import os
        if getattr(self.J, 'EN_PRUEBA', False):
            base = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tmp', 'prueba_semana')
            return {'planes': os.path.join(base, 'planes'), 'informes': os.path.join(base, 'informes'),
                    'buzon': os.path.join(base, 'buzon'), 'hechas': os.path.join(base, 'semana_tareas.json'),
                    'pendientes': os.path.join(base, 'pendientes_info.json')}
        return {'planes': None, 'informes': None, 'buzon': None, 'hechas': None, 'pendientes': None}

    def _plan_armar(self, desde, hasta, ahora=None):
        """semana.recolectar con lo que Claudia ya tiene (calendario, encargos, horas); en pruebas nada real."""
        ahora = ahora or dt.datetime.now()
        rutas = self._plan_rutas()
        f = {}
        cal = getattr(self.J, 'calendario', None)
        f['eventos'], f['cal_ok'] = None, False
        try:
            if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                z = getattr(cal, 'ZONA', None)
                # 19-11 tarde: desde hoy y unos días más allá (carga de reuniones para no poner tareas en días llenos)
                ini_ev = min(desde, ahora.date())
                fin_ev = max(hasta, ahora.date()) + dt.timedelta(days=getattr(semana, 'MIRAR_ADELANTE', 12) + 3)
                f['eventos'] = cal._eventos_rango(dt.datetime.combine(ini_ev, dt.time.min, z),
                                                  dt.datetime.combine(fin_ev, dt.time.min, z))
                f['cal_ok'] = True
        except Exception as e:
            self.log('Plan de la semana: calendario (%s)' % str(e)[:100], 'a')
        reg = alias = None
        try:
            reg = self._hor() if (horas is not None and self.cfg('horas', True)) else None
        except Exception:
            reg = None
        f['encargos'] = []
        try:
            obj = self._ent() if encargos is not None else None
            if obj is not None:
                dat = obj.datos(ahora) or {}
                f['encargos'] = [e for e in (dat.get('encargos') or []) if isinstance(e, dict)]
                f['por_confirmar'] = [e for e in (dat.get('por_confirmar') or []) if isinstance(e, dict)]
        except Exception as e:
            self.log('Plan de la semana: encargos (%s)' % str(e)[:100], 'a')
        f['horas_tot'] = None
        try:
            if reg is not None:
                lun = semana.lunes_de(desde) - dt.timedelta(days=7)
                f['horas_tot'] = reg.totales(lun, lun + dt.timedelta(days=6))
                alias = reg.lista()
        except Exception as e:
            self.log('Plan de la semana: horas (%s)' % str(e)[:100], 'a')
        if semaforo is not None and alias:
            f['corto_f'] = lambda p: semaforo.corto(p, alias)
        if getattr(self.J, 'EN_PRUEBA', False):
            f.update({'adelantar': [], 'almacenamiento': None, 'hechas': semana.cargar_hechas(rutas['hechas']),
                      'pendientes': semana.leer_pendientes_info(rutas['pendientes'])})
        else:
            f['chat_canales'] = 'real'     # 20-11: proyectos de su Chat (solo la caché; nunca llama a Claude)
            f['equipos'] = True             # 20-11: equipo de cada proyecto con su rol (personas_proyectos, local)
        f.update(getattr(self, 'plan_fuentes', None) or {})          # pruebas
        cfg = {'horas_laboral': self.cfg('horas_laboral', None), 'feriados_extra': self.cfg('feriados_extra', []) or []}
        return semana.recolectar(desde, hasta, fuentes=f, cfg=cfg, ahora=ahora)

    def _plan_y_enviar(self, proxima=False, motivo='voz', ahora=None):
        """Arma el plan de la semana, lo guarda (json + html) y lo manda al celular (Buzón con título "Plan de la
 semana dd-mm al dd-mm" + evento "calendario"). Devuelve el remate para la voz ('' si no se pudo)."""
        if semana is None or not self.cfg('semana_plan', True):
            return ''
        ahora = ahora or dt.datetime.now()
        try:
            desde, hasta = semana.semana_objetivo(ahora.date(), proxima)
            plan = self._plan_armar(desde, hasta, ahora)
        except Exception as e:
            self.log('Plan de la semana: no pude armarlo (%s)' % str(e)[:120], 'a')
            return ''
        self._plan_mandar(plan, motivo)
        return ' El plan completo, día por día, te lo mandé al celular.' if self.cfg('semana_plan_celular', True) else ''

    def _plan_mandar(self, plan, motivo):
        import time as _t
        rutas = self._plan_rutas()
        try:
            _, ruta_html = semana.guardar_plan(plan, rutas['planes'], rutas['informes'])
        except Exception as e:
            self.log('Plan de la semana: no pude guardarlo (%s)' % str(e)[:120], 'a')
            ruta_html = ''
        self._plan_ultimo = {'html': ruta_html, 't': _t.time(), 'desde': plan['desde']}
        enviado = False
        if self.cfg('semana_plan_celular', True):
            ruta_est = self._semana_ruta()
            est = semana.cargar(ruta_est)
            hu = semana.huella_plan(plan)
            b = est.get('buzon') or {}
            if not (b.get('huella') == hu and _t.time() - float(b.get('t') or 0) < 1800):     # el mismo plan: 1 vez
                try:
                    import buzon_celular as BZ
                    BZ.dejar(semana.texto_plan(plan)[:14000], semana.enlaces_plan(plan), carpeta=rutas['buzon'],
                             titulo=plan['titulo'][:90])
                    est['buzon'] = {'huella': hu, 't': _t.time(), 'semana': plan['desde']}
                    semana.guardar(ruta_est, est)
                    enviado = True
                except Exception as e:
                    self.log('Plan de la semana: buzón del celular (%s)' % str(e)[:120], 'a')
            try:
                self.J.celular_publicar('calendario', desde=plan['desde'], hasta=plan['hasta'], titulo=plan['titulo'])
            except Exception:
                pass
        r = plan['resumen']
        self.log('Plan de la semana (%s): %s, %d reuniones, %d encargos, %d tareas (%d hechas), %d pendientes de otros%s'
                 % (motivo, plan['titulo'], r['reuniones'], r['encargos'], r['tareas'], r['hechas'], r['pendientes'],
                    '; al buzón del celular' if enviado else ''), 'g')
        try:
            self.j.pc_pendiente = ('semana', 'listo', _t.time())          # "muéstramelo" (15 min)
        except Exception:
            pass

    def _plan_voz(self, t):
        """'arma mi semana', 'plan de la semana', '¿qué tengo la próxima semana?', '¿qué tengo el jueves?' y la ventana
 del calendario del PC ('muestra mi calendario' / 'cierra el calendario')."""
        if semana is None:
            return False
        cal = semana.entender_calendario_pc(t)
        if cal:
            self.log('Calendario del PC: %s (voz)' % cal, 'g')
            self.decir(self.calendario_pc(cal == 'abrir', 'voz'))
            return True
        que = semana.entender_plan(t)
        if not que:
            return False
        self.log('Plan de la semana: pedido por voz %s' % (que,), 'g')
        if not self.cfg('semana_plan', True):
            self.decir('El plan de la semana está apagado en la configuración.')
            return True

        def hacer():
            ahora = dt.datetime.now()
            try:
                if que[0] == 'dia':
                    f = que[1]
                    lun = semana.lunes_de(f)
                    plan = self._plan_armar(lun, lun + dt.timedelta(days=6), ahora)
                    texto = semana.voz_dia(plan, f)
                    hist = getattr(self.J, 'historial_agregar', None)
                    if hist is not None:
                        try:
                            hist('aviso', texto)
                        except Exception:
                            pass
                    return texto
                desde, hasta = semana.semana_objetivo(ahora.date(), que[1])
                plan = self._plan_armar(desde, hasta, ahora)
            except Exception as e:
                self.log('Plan de la semana: %s' % str(e)[:120], 'a')
                return 'No pude armar el plan de la semana.'
            self._plan_mandar(plan, 'voz')
            hist = getattr(self.J, 'historial_agregar', None)
            if hist is not None:
                try:
                    hist('aviso', semana.texto_plan(plan)[:6000])
                except Exception:
                    pass
            v = semana.voz_plan(plan, que[1])
            if not self.cfg('semana_plan_celular', True):
                v = v.replace(' El plan completo te lo mandé al celular, en Calendario.', ' El detalle está en el historial.')
            return v
        self._en_hilo(hacer)
        return True

    def _responder_plan(self, texto):
        """Tras el plan: "muéstramelo" abre informes\\semana_AAAA-MM-DD.html (nunca transmitiendo ni desde el celular)."""
        import time as _t
        u = getattr(self, '_plan_ultimo', None) or {}
        if not u or _t.time() - u.get('t', 0) > 900:
            self.j.pc_pendiente = None
            return False
        n = self.J.normalizar(texto)
        if not re.match(r'^(?:(?:si|ya|dale|ok|oye|porfa|por favor|y|a ver|claude)\s+)*(?:muestramelo|muestramela|'
                        r'muestrame (?:el plan|la semana|el detalle)|abrelo|abrela|ensenamelo|quiero verlo|'
                        r'ponlo en (?:la )?pantalla|abre el plan)\b', n):
            return False
        self.j.pc_pendiente = None
        self.decir(self._plan_mostrar(u.get('html') or ''), recordar=False)
        return True

    def _plan_mostrar(self, ruta):
        import os
        if not ruta or not os.path.exists(ruta):
            return 'Todavía no tengo el plan guardado para mostrártelo.'
        if self._transmitiendo():
            return 'Estás transmitiendo, así que no lo abro en pantalla. Lo tienes en el celular y en el historial.'
        if self._a_distancia():
            return 'Lo tienes en la app, en Calendario y en el Buzón; desde el celular no abro nada en el PC.'
        f = getattr(self, 'plan_abrir', None)                  # pruebas
        if f is not None or getattr(self.J, 'EN_PRUEBA', False):
            if f is not None:
                f(ruta)
            return 'Te lo muestro en la otra pantalla.'
        url = 'file:///' + ruta.replace('\\', '/')
        pc = self.J.pc
        try:
            dos = len(pc._monitores()) >= 2
        except Exception:
            dos = False
        try:
            hwnd = pc._abrir_app(url, espera=8)
            if hwnd and dos:
                pc._colocar(hwnd, 'secundaria')
            elif not hwnd:
                pc.pedir_pantalla_youtube('secundaria' if dos else None)
                pc._abrir_web(url)
        except Exception as e:
            self.log('Plan de la semana: no pude abrirlo (%s)' % str(e)[:120], 'a')
            return 'No pude abrirlo. Está en la carpeta informes, como semana.'
        return 'Te lo muestro en la otra pantalla.' if dos else 'Te lo muestro en pantalla.'

    def calendario_pc(self, abrir=True, origen='menú'):
        """Ventana del calendario en el PC (avatar3d\\calendario.html, como el recuadro de historial). Transmitiendo
 nunca va a la pantalla principal (si no hay otra, no se abre). Devuelve la frase para decir."""
        av = getattr(self.J, 'AVATAR', None)
        try:
            vivo = av is not None and av.vivo()
        except Exception:
            vivo = False
        if not abrir:
            if vivo:
                av.ordenar({'accion': 'calendario_cerrar'})
            self.log('Calendario del PC: cerrar [%s]' % origen, 'g')
            return 'Listo, cerré el calendario.'
        if not vivo:
            return 'Para ver el calendario en el PC necesito a Claude abierta. En el celular lo tienes en Calendario.'
        tr = self._transmitiendo()
        av.ordenar({'accion': 'calendario', 'sin_principal': tr})
        self.log('Calendario del PC: abrir [%s]%s' % (origen, ' (transmitiendo: nunca en la principal)' if tr else ''),
                 'g')
        return 'Te abro el calendario' + (' en la otra pantalla, porque estás transmitiendo.' if tr else '.')

    def _vuelta_semana(self, ahora):
        """Cada minuto: el 1.er día hábil de la semana, justo después del resumen de la mañana (o desde las 10 si
 este no llega), 1 vez por semana. Se dice cuando Claude esté libre; al celular por Discord si el PC está sin uso."""
        if semana is None or not self.cfg('semana_resumen', True):
            return
        if self._sin_pega('semana', ahora):                # 21-11: finde sin pega (queda para el lunes)
            return
        pend = getattr(self, '_semana_pend', None)         # se dice DESPUÉS del resumen de la mañana, con Claude libre
        if pend and pend[1] != dt.date.fromtimestamp(ahora):
            self._semana_pend = pend = None
        if pend and not getattr(self, '_avisos_encargos', None) and self._libre_aviso():
            self._semana_pend = None
            self.decir_aviso(pend[0])                       # 02-12: aviso (después de tu pedido)
        if ahora < getattr(self, '_prox_semana', 0.0):
            return
        self._prox_semana = ahora + 60
        ahora_dt = dt.datetime.fromtimestamp(ahora)
        ruta = self._semana_ruta()
        est = semana.cargar(ruta)
        try:
            listo = (getattr(self, '_encargos_dia_hecho', None) == ahora_dt.date()
                     or not self._espera_revision_diaria(ahora)) if encargos is not None else True
        except Exception:
            listo = False                                   # desde las 10 igual sale
        if not semana.toca_auto(ahora_dt, [est.get('semana')], self.cfg('feriados_extra', []) or [],
                                hora_min=int(self.cfg('semana_resumen_hora', 8) or 8), listo_manana=listo):
            return
        est['semana'] = semana.clave_semana(ahora_dt.date())
        est['dia'] = ahora_dt.date().isoformat()
        semana.guardar(ruta, est)
        r = self._semana_armar(ahora_dt)
        if r.get('vacio') or not r.get('voz'):
            self.log('Semana: resumen automático sin nada que decir', 'g')
            return
        frase = 'Te preparo la semana. ' + r['voz']
        frase += self._plan_y_enviar(proxima=False, motivo='lunes automático', ahora=ahora_dt)   # 19-11: plan al celular
        self.log('Semana: resumen automático "%s"' % frase[:160], 'g')
        self._semana_detalle(r)
        self._aviso_importante('encargos', frase + '\n\n' + r['detalle'])     # Discord si el PC está sin uso
        self._semana_pend = (frase, ahora_dt.date())

    # --- 12-11: cierre del día (35), silencio en reuniones (37) y "¿almorzaste?" (53): la lógica vive en cada módulo
    def _cierre_dia(self, t):
        return bool(cierre_dia is not None and cierre_dia.voz(self, t))

    # --- 12-11: tareas automáticas (32, automatizaciones.py) y pregúntale a tus documentos (33, preguntar_docs.py)
    def _automatizaciones(self, t):
        return bool(automatizaciones is not None and automatizaciones.voz(self, t))

    def _docs_pregunta(self, t):
        return bool(preguntar_docs is not None and preguntar_docs.voz(self, t))

    def _resumenes(self, t):                                  # 19-11: resumenes_auto.py
        return bool(resumenes_auto is not None and resumenes_auto.voz(self, t))

    def _resumenes_proy(self, t):                             # 19-11: resumenes_proyectos.py (resumenes sin subir al Almacenamiento)
        return bool(resumenes_proyectos is not None and resumenes_proyectos.voz(self, t))

    def _pendientes_info(self, t):                        # 19-11: pendientes_info.py (lo que esperas de otros)
        return bool(pendientes_info is not None and pendientes_info.voz(self, t))

    def _pinfo_tras_decir(self, texto):
        """19-11: si el aviso dicho llevaba "¿Le mandaste el mensaje a X?" / "¿Lo doy por recibido?", deja la
 respuesta sí/no pendiente (pendientes_info.responder)."""
        try:
            if pendientes_info is not None:
                pendientes_info.tras_decir(self, texto)
        except Exception as e:
            self.log('Pendientes de información: %s' % str(e)[:100], 'a')

    def _consultor(self, t):                              # 19-11: consultor_proyectos.py
        return bool(consultor_proyectos is not None and consultor_proyectos.voz(self, t))

    def _vulnerabilidades(self, t):                       # 19-11: vulnerabilidades.py (0 tokens; Haiku con tope)
        return bool(vulnerabilidades is not None and self.cfg('vulns_voz', True) and vulnerabilidades.voz(self, t))

    def _silencio_reuniones(self, t):
        return bool(silencio_reuniones is not None and silencio_reuniones.voz(self, t))

    def _almuerzo(self, t):
        return bool(almuerzo is not None and almuerzo.voz(self, t))

    def _registro_horas(self, t):                         # 26-11: borrador de la registro de horas extra (nunca envía)
        return bool(registro_horas is not None and registro_horas.voz(self, t))

    def _cuentas(self, t):                                # 26-11: cuentas por cancelar (cuentas.py, nunca paga)
        if cuentas_mes is not None and cuentas_mes.voz(self, t):   # 02-12: "paga el internet" = abrir su página
            return True
        return bool(cuentas is not None and cuentas.voz(self, t))

    def _camara(self, t):                                # 12-11 (ideas 54 y 69): camara.py
        return bool(camara is not None and camara.voz(self, t))

    def _dieta(self, t):                                 # 03-12: Dieta con Claude (dieta.py; nada si `dieta_activa` false)
        return bool(dieta is not None and dieta.voz(self, t))

    def _frase_primera_tarea(self):
        """"Tu primera tarea de hoy es X" (cierre_dia) para el resumen de la mañana ('' si no hay)."""
        try:
            return cierre_dia.frase_manana(self) if cierre_dia is not None else ''
        except Exception as e:
            self.log('Cierre del día: %s' % str(e)[:100], 'a')
            return ''

    def _vuelta_dia_1211(self, ahora):
        for nombre, mod in (('Silencio en reuniones', silencio_reuniones), ('Cierre del día', cierre_dia),
                            ('Resumen de la mañana', resumen_manana),   # 26-11: resumen_manana.py (1 vez al día)
                            ('Almuerzo', almuerzo),
                            ('Dieta', dieta),           # 03-12: dieta.py (vuelve enseguida si `dieta_activa` false)
                            ('Cuentas', cuentas),       # 26-11: aviso de cuentas por vencer (desde las 18:00)
                            ('Cuentas del mes', cuentas_mes),   # 02-12: aviso del mes + boletas del mensaje
                            ('Registro de horas extra', registro_horas),   # 26-11: último día hábil 17:30 (borrador)
                            ('Consultor de proyectos', consultor_proyectos),    # 19-11: lo pedido jugando
                            ('Resumenes', resumenes_auto),     # 19-11: resumen al terminar la reunión (resumenes_auto.py)
                            ('Resumenes por proyecto', resumenes_proyectos),    # 19-11: copia las resumenes nuevas (cada 10 min)
                            ('Resumenes a Almacenamiento', resumenes_almacenamiento)):   # 20-11: borradores a Mi unidad\Resumenes para subir
            if mod is None:
                continue
            try:
                mod.tick(self, ahora)
            except Exception as e:
                self.log('%s: %s' % (nombre, str(e)[:120]), 'a')

    def _trabajo(self, t):
        if self._plan_voz(t):                                       # 19-11: "arma mi semana", "¿qué tengo el jueves?"
            return True
        if self._semana_voz(t):                                     # 11-11: "¿cómo viene mi semana?"
            return True
        if semaforo is not None and semaforo.entender(t):           # 06-11: "¿cómo van mis proyectos?"
            self.log('Semáforo de proyectos: pedido por voz', 'g')
            if not self.cfg('semaforo_proyectos', True):
                self.decir('El semáforo de proyectos está apagado en la configuración.')
                return True
            try:
                f = self._frase_semaforo(None, con_verdes=True)
            except Exception as e:
                self.log('Semáforo de proyectos: %s' % str(e)[:120], 'a')
                f = 'No pude armar el semáforo de proyectos.'
            self.decir(f or 'No tengo proyectos con encargos para armar el semáforo.')
            return True
        if slack_pendientes is not None and self.cfg('slack_pendientes', True) and slack_pendientes.entender(t):
            self.log('Chat pendientes: pedido por voz', 'g')
            self.decir('Déjame revisar tu Chat.', recordar=False)
            self._en_hilo(lambda: self._chat_obj().frase_voz())
            return True
        if correos_orden is not None and correos_orden.entender(t):        # 13-11: "Claude, organiza mis mensajes"
            self.log('Orden de mensajes: pedido por voz', 'g')
            co = self._orden_mensajes_obj()
            if not co.activo():
                self.decir('El orden de mensajes está apagado en la configuración.')
                return True
            self.decir('Ya, ordeno tu mensaje.', recordar=False)
            self._en_hilo(lambda: co.ordenar()[0])
            return True
        if correos_resumen is not None and correos_resumen.entender(t):    # 11-11: "¿tengo mensajes importantes?"
            self.log('Mensajes importantes: pedido por voz', 'g')
            cr = self._mensajes_obj()
            forzar = correos_resumen.pide_forzar(t)
            cache = (correos_resumen.cargar(cr.ruta).get('cache') or {}) if cr.activo() else {}
            if forzar or cache.get('dia') != dt.date.today().isoformat():
                self.decir('Déjame revisar tu mensaje.', recordar=False)

            def mensajes():
                f, items = cr.frase_voz(forzar=forzar)
                self._enlaces_mensajes(items)
                return f
            self._en_hilo(mensajes)
            return True
        d = preparar_reunion.entender(t) if preparar_reunion is not None else None
        if d is not None and self.cfg('reuniones_preparar', True):
            self.log('Preparar reunión: pedido por voz (%s)' % (d['consulta'] or 'la próxima'), 'g')
            self.decir('Te preparo la reunión, dame un momento.', recordar=False)

            def hacer():
                frase = self._prep_obj().por_voz(d['consulta'])
                self._aviso_celular(frase)
                return frase
            self._en_hilo(hacer)
            return True
        return False

    # --- 11-11: mensajes importantes (correos_resumen.py)
    def _mensajes_obj(self):
        if correos_resumen is None:
            return None
        if getattr(self, '_mensajes_r', None) is None:
            self._mensajes_r = correos_resumen.CorreosResumen(cfg=getattr(self.J, 'CFG', {}), log=self.log)
        return self._mensajes_r

    def _orden_mensajes_obj(self):
        """13-11 (correos_orden.py): orden de mensajes con etiquetas."""
        if correos_orden is None:
            return None
        if getattr(self, '_orden_c', None) is None:
            self._orden_c = correos_orden.CorreosOrden(cfg=getattr(self.J, 'CFG', {}), log=self.log)
        return self._orden_c

    def _orden_mensajes_puede(self):
        """Mañana: PC en uso (< 5 min sin tocar), sin juego, transmisión ni reunión."""
        try:
            if horas is not None and horas.segundos_inactivo() > 300:
                return False
        except Exception:
            pass
        for f in (self._en_juego, self._transmitiendo, lambda: self.j._en_reunion()):
            try:
                if f():
                    return False
            except Exception:
                pass
        return True

    @staticmethod
    def _enlaces_de(items):
        """[(texto, url)] para abrir cada mensaje con un clic en el historial (solo enlaces reales de Mensajes)."""
        return [('%s: %s' % (it.get('quien', ''), it.get('asunto') or it.get('tema') or 'mensaje'), it['url'])
                for it in items or [] if str(it.get('url') or '').startswith('https://mail.google.com/')]

    def _enlaces_mensajes(self, items):
        enlaces = self._enlaces_de(items)
        hist = getattr(self.J, 'historial_agregar', None)
        if enlaces and hist is not None:
            try:
                hist('aviso', 'Los mensajes para abrir:', enlaces=enlaces[:10])
            except Exception:
                pass

    def _frase_chat_manana(self):
        """Una vez al día, dentro del aviso diario de las 8 (nunca un aviso suelto aparte)."""
        if slack_pendientes is None or not self.cfg('slack_pendientes', True):
            return ''
        try:
            return self._chat_obj().frase_manana()
        except Exception as e:
            self.log('Chat pendientes: %s' % str(e)[:120], 'a')
            return ''

    def _vuelta_trabajo(self, ahora):
        """Cada minuto: reuniones que empiezan en ~10 min -> resumen (hilo) -> celular enseguida + voz cuando esté libre.
 Sin revisión automática de encargos, el Chat de la mañana va solo (desde las 8, una vez al día)."""
        if not hasattr(self, '_avisos_trabajo'):
            self._avisos_trabajo, self._prox_trabajo = [], 0.0
        if ahora >= self._prox_trabajo and ahora - self._inicio >= 60:
            self._prox_trabajo = ahora + 60
            pr = self._prep_obj()
            # 21-11 (decisión del usuario): el finde las reuniones del calendario TAMBIÉN se callan (salvo "este finde
            # avísame de el trabajo"); ni se preparan ni se avisan
            if pr is not None and self.cfg('reuniones_preparar', True) and not self._sin_pega('reuniones', ahora):
                for ev, proy in pr.toca(ahora):
                    def hacer(ev=ev, proy=proy):
                        try:
                            frase, ruta = pr.preparar(proy, ev)
                            self.log('Preparar reunión: %s -> %s' % (proy, ruta), 'g')
                            self._aviso_celular(frase, importante=True)   # 14-11: reunión = suena
                            self._avisos_trabajo.append((frase, time.time()))
                        except Exception as e:
                            self.log('Preparar reunión: %s' % str(e)[:150], 'a')
                    threading.Thread(target=hacer, daemon=True, name='preparar_reunion').start()
                # 12-11: reuniones sin proyecto = aviso corto (antes no se avisaban: "no me notifica las reuniones")
                while getattr(pr, 'simples', None):
                    try:
                        frase = pr.frase_simple(pr.simples.pop(0))
                        self._aviso_celular(frase, importante=True)   # 14-11: reunión = suena
                        self._avisos_trabajo.append((frase, time.time()))
                    except Exception as e:
                        self.log('Aviso de reunión: %s' % str(e)[:150], 'a')
            if not self._auto_activo() and dt.datetime.fromtimestamp(ahora).hour >= 8 and self._libre_aviso() \
                    and not getattr(self, '_chat_solo', False) and not self._sin_pega('chat', ahora):
                self._chat_solo = True

                def chat():
                    try:
                        f = self._frase_chat_manana()
                        if f:
                            self._aviso_celular(f)
                            self._avisos_trabajo.append((f, time.time()))
                    finally:
                        self._chat_solo = False
                threading.Thread(target=chat, daemon=True, name='slack_pendientes').start()
            # 11-11 (correos_resumen.py): mensajes que piden respuesta, 1 vez al día hábil desde mensajes_hora (08:30)
            cr = self._mensajes_obj()
            if cr is not None and not getattr(self, '_mensajes_solo', False) \
                    and not self._sin_pega('mensajes', ahora) \
                    and cr.toca_manana(dt.datetime.fromtimestamp(ahora)):
                self._mensajes_solo = True

                def mensajes():
                    try:
                        f, items = cr.frase_manana()
                        if f:
                            self._aviso_con_enlaces(f, self._enlaces_de(items))   # historial (con enlaces) + celular
                            # se dice cuando Claude esté libre; hasta ~2 h 20 min (el filtro de abajo descarta a los 20)
                            self._avisos_trabajo.append((f, time.time() + 7200))
                    except Exception as e:
                        self.log('Mensajes importantes: %s' % str(e)[:150], 'a')
                    finally:
                        self._mensajes_solo = False
                threading.Thread(target=mensajes, daemon=True, name='correos_resumen').start()
            # 13-11 (correos_orden.py): etiquetas a los mensajes sin etiqueta, 1 vez al día hábil desde mensajes_orden_hora
            co = self._orden_mensajes_obj()
            if co is not None and not getattr(self, '_orden_c_solo', False) and not getattr(self, '_mensajes_solo', False) \
                    and co.toca_manana(dt.datetime.fromtimestamp(ahora)) and self._orden_mensajes_puede():
                self._orden_c_solo = True

                def orden():
                    try:
                        f = co.manana()
                        if f and self._sin_pega('mensajes'):    # 21-11: ordena igual, pero el finde no avisa
                            f = ''
                        if f:
                            self._aviso_celular(f)
                            self._avisos_trabajo.append((f, time.time() + 3600))
                    except Exception as e:
                        self.log('Orden de mensajes: %s' % str(e)[:150], 'a')
                    finally:
                        self._orden_c_solo = False
                threading.Thread(target=orden, daemon=True, name='correos_orden').start()
        # lo que no se alcanzó a decir en 20 min se descarta (la reunión ya empezó)
        self._avisos_trabajo = [a for a in self._avisos_trabajo if ahora - a[1] < 1200]
        if self._avisos_trabajo and self._sin_pega('reuniones', ahora):   # 21-11: finde sin pega (lo encolado el
            self._avisos_trabajo = []                                     # viernes en la noche no se dice)
        if self._avisos_trabajo and self._libre_aviso():
            # 02-12 (prioridad de la voz): aviso -> si justo le hablas a Claude, tu respuesta va primero
            self.decir_aviso(self._avisos_trabajo.pop(0)[0])

    def _temporizadores(self, t):
        if self.tempo is None or temporizador is None:
            return False
        r = temporizador.entender(t, self.tempo.activos())
        if not r:
            return False
        accion, d = r
        self.log('Temporizador: %s %s' % (accion, d or ''), 'g')
        tp = self.tempo
        if accion == 'temporizador':
            texto = tp.agregar_temporizador(d['seg'], d.get('nombre') or '')
        elif accion == 'falta_duracion':
            texto = '¿De cuánto? Dime, por ejemplo: pon un temporizador de 10 minutos.'
        elif accion == 'alarma':
            texto = tp.agregar_alarma(temporizador.hora_de_alarma(d['frase'], despertar=d['despertar']),
                                      d['despertar'])
        elif accion == 'cancelar':
            texto = tp.cancelar(d['tipo'], d['todas'])
        elif accion in ('estado', 'listar'):
            texto = tp.estado()
        elif accion == 'pomodoro':
            texto = tp.iniciar_pomodoro(d.get('trabajo') and round(d['trabajo'] / 60) or
                                        int(self.cfg('pomodoro_trabajo_min', 25) or 25),
                                        int(self.cfg('pomodoro_descanso_min', 5) or 5))
            c = self._conc()                     # 29-10: el trabajo del pomodoro = modo concentración
            if c is not None and c.encendido() and self.cfg('concentracion_con_pomodoro', True):
                c.nuevo_pomodoro()
                texto += ' Mientras trabajas tapo los sitios que distraen y guardo mis avisos para el descanso.'
        elif accion == 'pomodoro_parar':
            texto = tp.parar_pomodoro()
        elif accion == 'pomodoro_estado':
            texto = tp.estado_pomodoro()
        else:
            return False
        self.decir(texto)
        return True

    # --- 26-12: CertiProf (certiprof.py): exámenes gratis y precios de informática e ISO
    def _certiprof(self, t):
        if certiprof is None or not self.cfg('certiprof', True):
            return False
        r = certiprof.entender(t)
        if not r:
            return False
        self.log('CertiProf: %s' % r, 'g')
        if r == 'revisar':
            self._en_hilo(self._revisar_certiprof, True)
        else:
            self._en_hilo(self._certiprof_ver)
        return True

    def _certiprof_ver(self):
        c = self._cache_certiprof()
        texto = certiprof.lista(c)
        try:                                        # al Buzón de la app, como herramientas\mandar_a_la_app.py
            if isinstance(c, dict):
                import buzon_celular, mandar_celu
                mandar_celu.ENLACES_MAX = 50
                enlaces = [{'titulo': e['texto'], 'url': e['url']} for e in mandar_celu.extraer_enlaces(texto)]
                buzon_celular.dejar(texto, enlaces, titulo='CertiProf')
        except Exception as e:
            self.log('CertiProf: no pude mandar la lista al buzón (%s)' % str(e)[:80], 'a')
        return certiprof.frase(c)

    def _cache_certiprof(self):
        return certiprof.cargar()

    def _revisar_certiprof(self, forzar=False):
        """En un hilo, 1 vez al día (reintento a las 6 h si falló): exámenes gratis nuevos y bajas de precio."""
        if getattr(self, '_revisando_certiprof', False):
            return
        self._revisando_certiprof = True
        try:
            c = self._cache_certiprof()
            if not forzar and not certiprof.toca_revisar(c):
                return certiprof.frase(c)
            avisos = certiprof.revisar(c)
            if not isinstance(avisos, list):
                avisos = []
            certiprof.guardar(c)
            self.log('CertiProf: revisión, %d aviso(s)' % len(avisos), 'g')
            for a in avisos:
                self._aviso_celular(a)
            if not hasattr(self, '_avisos_certiprof'):
                self._avisos_certiprof = []
            self._avisos_certiprof.extend(avisos)
            return certiprof.frase(c)
        except Exception as e:
            self.log('CertiProf: no pude revisar (%s)' % str(e)[:100], 'a')
        finally:
            self._revisando_certiprof = False

    # --- juegos gratis (Epic) y ofertas de la lista de deseos (Steam), 29-10
    def _juegos(self, t):
        if juegos_gratis is None or not self.cfg('juegos_gratis', True):
            return False
        r = juegos_gratis.entender(t)
        if not r:
            return False
        accion, d = r
        self.log('Juegos gratis: %s' % accion, 'g')
        if accion == 'gratis':
            self._en_hilo(self._juegos_epic)
        elif accion == 'ofertas':
            sid = str(self.cfg('steam_id', '') or '').strip()
            if not sid:
                self.decir('No sé cuál es tu cuenta de Steam. Copia el enlace de tu perfil de Steam y dime: '
                           'Claude, guarda mi Steam.')
            else:
                self._en_hilo(self._juegos_ofertas, sid)
        elif accion == 'deseos':                   # 02-12: "¿qué tengo en mi lista de deseos?"
            sid = str(self.cfg('steam_id', '') or '').strip()
            if not sid:
                self.decir('No sé cuál es tu cuenta de Steam. Copia el enlace de tu perfil de Steam y dime: '
                           'Claude, guarda mi Steam.')
            else:
                self._en_hilo(self._juegos_deseos, sid)
        elif accion == 'deseos_editar':            # 02-12: agregar/quitar = TU sesión: solo abre la tienda
            self._deseos_editar(*d)
        elif accion == 'steam_id':
            self._guardar_steam(d)
        elif accion == 'guardar_steam':
            if self._a_distancia():
                self.decir('El portapapeles es del PC: eso pídemelo desde el PC.')
                return True
            texto = ''
            try:
                if portapapeles is not None:
                    p = portapapeles.leer()
                    texto = p.get('texto', '') if p.get('tipo') == 'texto' else ''
            except Exception:
                texto = ''
            texto = texto.strip()[:300]
            if not re.search(r'steamcommunity\.com/(?:id|profiles)/|7656119\d{10}', texto):
                self.decir('No veo un enlace de perfil de Steam copiado. En Steam abre tu perfil, clic derecho, '
                           'Copiar dirección de la página, y me lo vuelves a pedir.')
                return True
            self._en_hilo(self._resolver_y_guardar, texto)
        return True

    # --- 02-12: Steam sin clave (steam_local.py): lee los archivos de Steam del PC, solo lectura, 0 tokens
    def _steam(self):
        s = getattr(self, '_steam_obj', None)
        if s is None and steam_local is not None:
            s = steam_local.Steam(raiz=str(self.cfg('steam_raiz', '') or '').strip() or None,
                                  steam_id=str(self.cfg('steam_id', '') or ''))
            self._steam_obj = s
        return s

    def _steam_vigia(self):
        v = getattr(self, '_steam_vigia_obj', None)
        if v is None and steam_local is not None:
            v = steam_local.Vigia(min_bytes=int(float(self.cfg('steam_aviso_min_mb', 300) or 300) * 10 ** 6))
            self._steam_vigia_obj = v
        return v

    def _steam_local(self, t):
        """02-12: horas por juego, a qué jugaste, espacio, actualizaciones y "avísame cuando termine de descargar"."""
        if steam_local is None or not self.cfg('steam_local', True):
            return False
        r = steam_local.entender(t)
        if not r:
            return False
        accion, x = r
        st = self._steam()
        if st is None or not st.instalado():
            if accion in ('horas', 'pesa', 'ultima_vez'):
                return False
            self.decir('No encontré Steam en este PC.')
            return True
        if accion in ('horas', 'pesa', 'ultima_vez'):
            hallados = steam_local.buscar(x, st.juegos())
            if not hallados and not (accion == 'horas' and re.search(r'\bjug', steam_local.normalizar(t))):
                return False                   # "¿cuántas horas llevo en Proyecto Alfa?" = horas.py; "¿cuánto pesa X?"...
        self.log('Steam local: %s%s' % (accion, (' (%s)' % str(x)[:40]) if x else ''), 'g')
        if accion == 'horas':
            self.decir(steam_local.frase_horas(st, x))
        elif accion == 'mas_horas':
            self.decir(steam_local.frase_mas_horas(st))
        elif accion == 'ultimos':
            self.decir(steam_local.frase_ultimos(st))
        elif accion == 'ultima_vez':
            self.decir(steam_local.frase_ultima_vez(st, x))
        elif accion == 'espacio':
            self.decir(steam_local.frase_espacio(st))
        elif accion == 'pesa':
            self.decir(steam_local.frase_espacio(st, x))
        elif accion == 'actualizaciones':
            self.decir(steam_local.frase_actualizaciones(st))
        elif accion == 'lista':
            self.decir(steam_local.frase_lista(st))
        elif accion == 'avisos':
            try:
                if getattr(self.J, 'EN_PRUEBA', False):
                    self.J.CFG['steam_aviso_descarga'] = bool(x)
                else:
                    self.J.guardar_config(steam_aviso_descarga=bool(x))
            except Exception as e:
                self.log('Steam local: no pude guardar el ajuste (%s)' % e, 'a')
            self.decir('Listo, te aviso cuando termine de descargarse un juego de Steam.' if x else
                       'Listo, ya no te aviso de las descargas de Steam.')
        elif accion == 'vigilar':
            v = self._steam_vigia()
            if x:
                hallados = steam_local.buscar(x, st.todos())
                if hallados:
                    j = hallados[0]
                    if steam_local.estado(j) == 'ok':
                        self.decir('%s ya está listo: no se está descargando nada de él.' % j['nombre'])
                    else:
                        v.pedir(j['appid'])
                        self.decir('Ya, te aviso cuando %s termine de descargarse.' % j['nombre'])
                    return True
            v.pedir(None)
            bajando = [j['nombre'] for j in st.todos() if steam_local.estado(j) in ('descargando', 'pausado')]
            if bajando:
                self.decir('Ya, te aviso cuando termine de descargarse %s.' % steam_local._lista(bajando[:3]))
            else:
                self.decir('Ahora no veo nada descargándose en Steam. Si empieza algo, te aviso cuando termine.')
        return True

    def _vuelta_steam(self, ahora):
        """02-12: cada `steam_vigia_s` (60) s mira los .acf (solo los cambiados) y avisa "Terminó de descargarse X"."""
        if steam_local is None or not self.cfg('steam_local', True) or not self.cfg('steam_aviso_descarga', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('steam_en_prueba', False):
            return
        if not hasattr(self, '_steam_prox'):
            self._steam_prox, self._avisos_steam = 0.0, []
        if self._avisos_steam and self._libre_aviso():
            self.decir_aviso(self._avisos_steam.pop(0))
        if ahora < self._steam_prox:
            return
        self._steam_prox = ahora + float(self.cfg('steam_vigia_s', 60) or 60)
        st = self._steam()
        if st is None or not st.instalado():
            return
        listos = self._steam_vigia().revisar(st._manifiestos(), ahora)
        for nombre in listos[:3]:
            self.log('Steam local: terminó de descargarse %s' % nombre, 'g')
            self._avisos_steam.append('Terminó de descargarse %s en Steam. Ya lo puedes jugar.' % nombre)

    def _juegos_deseos(self, sid):
        """02-12: la lista de deseos con precio u oferta, o la fecha de salida (Steam público, sin clave)."""
        c = self._cache_juegos()
        try:
            ids = juegos_gratis.deseos(sid)
            items = juegos_gratis.detalle_deseos(ids) if ids else []
        except Exception as e:
            self.log('Lista de deseos: Steam no respondió (%s)' % str(e)[:100], 'a')
            guardado = c.get('deseos_detalle')
            if guardado:
                return 'Steam no me contestó; lo último que vi: ' + juegos_gratis.frase_deseos(guardado)
            return 'No pude conectarme a Steam ahora. Prueba en un rato.'
        if not ids:
            return 'No veo juegos en tu lista de deseos: está vacía o es privada.'
        try:
            juegos_gratis.guardar_deseos(c, items)
            pronto = sorted(set(c.get('deseos_pronto') or []) | {int(x['appid']) for x in items if x.get('pronto')})
            c['deseos_pronto'] = pronto          # así el aviso de estreno sabe que estaba "por salir"
            c['deseos_n'] = len(ids)
            juegos_gratis.guardar(c)
        except Exception:
            pass
        return juegos_gratis.frase_deseos(items)

    def _deseos_editar(self, verbo, nombre):
        """02-12: "agrega/quita X de mi lista de deseos": cambiar la lista pide TU sesión de Steam; Claude solo te abre
 el juego en la tienda de Steam (la ventana sale en la pantalla principal: nunca transmitiendo)."""
        quitar = verbo.startswith(('quita', 'saca', 'borra', 'elimina'))
        nombre = nombre.title()
        if self._a_distancia():
            self.decir('Eso hazlo desde el PC: tu lista de deseos se cambia con tu sesión de Steam.')
            return True
        pc = getattr(self.J, 'pc', None)
        try:
            if pc is not None and getattr(pc, 'en_transmision', lambda: False)():
                self.decir('Estás transmitiendo: ahora no abro Steam.')
                return True
        except Exception:
            pass
        import urllib.parse
        appid = None
        try:
            c = self._cache_juegos()
            lista = (c.get('deseos_detalle') or []) if isinstance(c, dict) else []
        except Exception:
            lista = []
        for x in lista:
            if juegos_gratis.normalizar(x.get('titulo')) == juegos_gratis.normalizar(nombre):
                appid = x.get('appid')
        url = ('steam://openurl/https://store.steampowered.com/app/%d/' % int(appid) if appid else
               'steam://openurl/https://store.steampowered.com/search/?term=' + urllib.parse.quote(nombre))
        self.log('Lista de deseos: abro la tienda para que %s "%s" él mismo' % ('quite' if quitar else 'agregue',
                                                                            nombre[:60]), 'g')
        try:
            self.j._abrir_steam_url(url)
        except Exception as e:
            self.log('Lista de deseos: no pude abrir Steam (%s)' % e, 'a')
            self.decir('No pude abrir Steam.')
            return True
        self.decir('Te abrí %s en la tienda de Steam. %s tú: yo no toco tu cuenta.' % (
            nombre, 'Quítalo de la lista de deseos' if quitar else 'Aprieta "Agregar a tu lista de deseos"'))
        return True

    def _resolver_y_guardar(self, texto):
        try:
            sid = juegos_gratis.resolver_perfil(texto)
        except Exception:
            sid = None
        if not sid:
            return 'No pude sacar tu cuenta de ese enlace. Prueba copiando el enlace de tu perfil de nuevo.'
        return self._guardar_steam(sid, hablar=False)

    def _guardar_steam(self, sid, hablar=True):
        try:
            self.J.guardar_config(steam_id=sid)
        except Exception as e:
            self.log('Juegos gratis: no pude guardar steam_id (%s)' % e, 'a')
        self.log('Juegos gratis: steam_id guardado (%s)' % sid, 'g')
        texto = 'Listo, guardé tu cuenta de Steam. Ya puedes preguntarme por ofertas en tu lista de deseos.'
        if hablar:
            self.decir(texto)
            return True
        return texto

    def _cache_juegos(self):
        return juegos_gratis.cargar()

    def _juegos_epic(self):
        try:
            info = juegos_gratis.epic()
        except Exception as e:
            self.log('Juegos gratis: Epic no respondió (%s)' % str(e)[:100], 'a')
            return 'No pude conectarme a la Epic Games Store ahora. Prueba en un rato.'
        try:
            c = self._cache_juegos()
            c['epic'] = info
            juegos_gratis.guardar(c)
        except Exception:
            pass
        return juegos_gratis.frase_gratis(info)

    def _juegos_ofertas(self, sid):
        try:
            ids = juegos_gratis.deseos(sid)
        except Exception as e:
            self.log('Juegos gratis: Steam no respondió (%s)' % str(e)[:100], 'a')
            return 'No pude conectarme a Steam ahora. Prueba en un rato.'
        c = self._cache_juegos()
        if not ids:
            if not c.get('privada_avisada'):           # se explica una vez; después, corto (no insistir)
                c['privada_avisada'] = True
                try:
                    juegos_gratis.guardar(c)
                except Exception:
                    pass
                return 'No veo juegos en tu lista de deseos: está vacía o es privada. ' + juegos_gratis.COMO_PUBLICA
            return 'Tu lista de deseos sigue vacía o privada, así que no puedo ver ofertas.'
        try:
            items = juegos_gratis.precios_steam(ids)
        except Exception as e:
            self.log('Juegos gratis: precios de Steam (%s)' % str(e)[:100], 'a')
            return 'No pude ver los precios de Steam ahora.'
        try:                                       # 11-11: queda guardado para "mis ofertas" (mis_ofertas.py)
            c['deseos_n'] = len(ids)
            juegos_gratis.guardar_ofertas_steam(c, items)
            juegos_gratis.guardar(c)
        except Exception:
            pass
        return juegos_gratis.frase_ofertas(items)

    def _revisar_juegos(self, forzar=False):
        """En un hilo, 1 vez al día: juegos gratis nuevos y bajadas >= ofertas_min_pct. Celular ya, voz cuando libre.
 forzar (11-11): botón Actualizar de la app, aunque ya se haya revisado hoy."""
        if self._revisando_juegos:
            return
        self._revisando_juegos = True
        try:
            c = self._cache_juegos()
            if not forzar and not juegos_gratis.toca_revisar(c):
                return
            sil, topes = set(), {}
            try:                                   # 16-11: juegos pausados/ocultos y precio máximo en "Mis productos"
                if self._prod() is not None:
                    sil, topes = self._prod().steam_ajustes()
            except Exception:
                pass
            extra = {'silenciar': sil, 'topes': topes} if (sil or topes) else {}
            avisos = juegos_gratis.revision_diaria(c, str(self.cfg('steam_id', '') or '').strip(),
                                                   int(self.cfg('ofertas_min_pct', 50) or 50), **extra)
            juegos_gratis.guardar(c)
            self.log('Juegos gratis: revisión diaria, %d aviso(s)' % len(avisos), 'g')
            for a in avisos:
                self._aviso_celular(a)
            self._avisos_juegos.extend(avisos)
        except Exception as e:
            self.log('Juegos gratis: no pude revisar (%s)' % str(e)[:100], 'a')
        finally:
            self._revisando_juegos = False

    # --- 11-11: ofertas de aires de 9.000 BTU (aires_ofertas.py) y "mis ofertas" (mis_ofertas.py)
    def _aires_on(self):
        return aires_ofertas is not None and bool(self.cfg('aires_ofertas', True))

    def _aires(self, t):
        if not self._aires_on():
            return False
        r = aires_ofertas.entender(t)
        if not r:
            return False
        accion = r[0]
        self.log('Aires ofertas: %s' % accion, 'g')
        if accion == 'abrir':
            self._en_hilo(self._aires_abrir)
        elif accion == 'revisar':
            if getattr(self, '_revisando_aires', False):
                self.decir('Ya estoy revisando los precios de los aires; te cuento apenas termine.')
            else:
                self.decir('Reviso los precios de los aires. Me demoro uno o dos minutos.')
                self._en_hilo(self._aires_revisar, True)
        else:
            self._en_hilo(self._aires_estado)
        return True

    def _aires_buscador(self, modelos, celular=False, estado=None):
        """La búsqueda (20-11: SoloTodo SIN IA primero; Haiku solo de respaldo, config `ofertas_fuente`).
 Pruebas: el gancho `_aires_buscar_prueba` reemplaza a Haiku y `_aires_solotodo_prueba(url)` a SoloTodo; en
 EN_PRUEBA nunca hay red ni Claude de verdad (sin gancho de SoloTodo = SoloTodo "falla").
 celular (11-11, botón Actualizar de la app): claude -p con CLAUDIA_ORIGEN=celular (guardia más estricto)."""
        en_prueba = getattr(self.J, 'EN_PRUEBA', False)
        haiku = getattr(self, '_aires_buscar_prueba', None)
        if haiku is not None:
            haiku_prueba = haiku
            haiku = lambda mods: haiku_prueba()            # noqa: E731 (el gancho viejo no recibe los modelos)
        elif not en_prueba:
            exe = getattr(getattr(self.j, 'claude', None), 'claude', None) or 'claude'
            env = dict(os.environ, CLAUDIA_ORIGEN='celular') if celular else None

            def haiku(mods):
                texto, usd = aires_ofertas.buscar_haiku(exe, mods, env=env)
                self.log('Aires ofertas: Haiku respondió (US$ %.4f)' % usd, 'g')
                return texto
        get = getattr(self, '_aires_solotodo_prueba', None)
        if get is None and en_prueba:
            def get(url):
                raise RuntimeError('sin red en pruebas')
        fuente = str(self.cfg('ofertas_fuente', 'sin_ia') or 'sin_ia').strip().lower()
        if fuente == 'haiku' and haiku is None:
            return None
        estado = estado if estado is not None else {}
        faltan_d = float(self.cfg('aires_haiku_faltantes_dias', aires_ofertas.FALTANTES_DIAS) or 0)

        def buscar():
            return aires_ofertas.buscar_ofertas(modelos, estado, fuente=fuente, haiku=haiku, get=get,
                                                faltantes_dias=faltan_d, log=self.log,
                                                dormir=None if en_prueba else time.sleep)
        return buscar

    def _aires_estado(self):
        estado = aires_ofertas.cargar_estado()
        cada = float(self.cfg('aires_cada_dias', 2) or 2)
        if not estado.get('ultima_ok') or aires_ofertas.toca_revisar(estado, cada_dias=cada):
            if not getattr(self, '_revisando_aires', False):
                self.decir('No tengo precios recientes de los aires: los reviso ahora, me demoro uno o dos minutos.')
                return self._aires_revisar(True)
            return 'Estoy revisando los precios de los aires; te cuento apenas termine.'
        return aires_ofertas.frase_estado(estado)

    def _aires_revisar(self, manual=False, celular=False):
        """En un hilo: una búsqueda con Haiku, filtro local y avisos nuevos (celular + nota ya, voz cuando libre).
 celular (11-11): lo pidió el botón Actualizar de la app (claude -p con CLAUDIA_ORIGEN=celular)."""
        if getattr(self, '_revisando_aires', False):
            return 'Ya estoy revisando los precios de los aires.' if manual else ''
        self._revisando_aires = True
        nuevos = None
        try:
            # 16-11 (app 1.13): los pausados en "Mis productos" no se buscan; sin ninguno activo, no se gasta Haiku
            modelos = [m for m in aires_ofertas.cargar_lista() if not m.get('pausado')]
            estado = aires_ofertas.cargar_estado()
            if not modelos:
                estado['ultima'] = time.time()
                aires_ofertas.guardar_estado(estado)
                return 'No hay aires activos en tu lista de ofertas.' if manual else ''
            buscar = self._aires_buscador(modelos, celular, estado)
            if buscar is None:
                return 'No puedo buscar precios ahora.' if manual else ''
            tope = int(self.cfg('aires_tope_clp', aires_ofertas.TOPE) or aires_ofertas.TOPE)
            try:
                nuevos = aires_ofertas.revisar(buscar, modelos, estado, tope, log=self.log,   # 11-11: % mínimo
                                               desc_min=int(self.cfg('aires_descuento_min', 10) or 10))
            except Exception as e:
                estado['error'] = str(e)[:200]
                self.log('Aires ofertas: no pude revisar (%s)' % str(e)[:150], 'a')
            aires_ofertas.guardar_estado(estado)
        finally:
            self._revisando_aires = False
        if nuevos is None:
            return 'No pude revisar los precios de los aires ahora. Pruebo de nuevo más tarde.' if manual else ''
        textos = [aires_ofertas.frase_aviso(o) for o in nuevos[:3]]
        for o in nuevos[:5]:
            self._aviso_con_enlaces(aires_ofertas.frase_aviso(o),
                                    [('%s en %s' % (o['modelo'], o['tienda']), o['url'])],
                                    '%s\n%s' % (aires_ofertas.frase_aviso(o), o['url']))
            self._aviso_importante('ofertas', '%s %s' % (aires_ofertas.frase_aviso(o), o['url']))   # 11-11
            try:
                if not getattr(self.J, 'EN_PRUEBA', False):
                    self.J.pc.anotar('Oferta de aire: %s a %s en %s (di: Claude, abre la oferta del aire)' % (
                        o['modelo'], aires_ofertas.pesos(o['precio']), o['tienda']))
            except Exception:
                pass
        if manual:
            return ' '.join(textos) if textos else aires_ofertas.frase_estado(estado)
        if textos:
            self._avisos_aires = getattr(self, '_avisos_aires', [])
            self._avisos_aires.append(' '.join(textos))
        return ''

    def _aires_abrir(self):
        o = aires_ofertas.mejor_oferta(aires_ofertas.cargar_estado())
        if not o:
            return 'Todavía no tengo ofertas de aires guardadas. Pídeme: revisa los precios de los aires.'
        enlace = [('%s en %s' % (o['modelo'], o['tienda']), o['url'])]
        if self._a_distancia():
            self._aviso_con_enlaces(aires_ofertas.frase_aviso(o), enlace,
                                    '%s\n%s' % (aires_ofertas.frase_aviso(o), o['url']))
            return 'Te mandé el enlace al celular.'
        if self._transmitiendo():
            self._aviso_con_enlaces(aires_ofertas.frase_aviso(o), enlace,
                                    '%s\n%s' % (aires_ofertas.frase_aviso(o), o['url']))
            return 'Estás transmitiendo, así que no abro nada: te mandé el enlace al celular.'
        self.J.pc._abrir_web(o['url'])
        return 'Abriendo el %s a %s pesos en %s.' % (o['modelo'], aires_ofertas.pesos(o['precio']), o['tienda'])

    # --- 12-11: "quiero comprar X" (comprar.py): precios en tiendas de Chile (26-11: SoloTodo primero, Haiku de respaldo), solo lectura
    def _comprar(self, t):
        if comprar is None or not self.cfg('comprar_buscar', True):
            return False
        r = comprar.entender(t)
        if not r:
            return False
        accion, consulta = r
        self.log('Comprar: %s %s' % (accion, consulta or ''), 'g')
        if accion == 'mostrar':
            res = getattr(self, '_compra_ultima', None) or comprar.ultima()
            self._en_hilo(self._compra_mostrar, res)
            return True
        ocupada = getattr(self, '_comprando', None)
        if ocupada:
            self.decir('Ya estoy buscando precios de %s; te cuento apenas termine.' % ocupada)
            return True
        vago = comprar.es_vago(consulta)
        res = comprar.de_cache(consulta)
        if res is None:
            espera = comprar.ENTRE_BUSQUEDAS_S - (time.time() - getattr(self, '_compra_lanzada', 0.0))
            if espera > 0:
                self.decir('Dame %d segundos: acabo de buscar otra cosa. Pídemelo de nuevo en un ratito.'
                           % max(5, int(espera)))
                return True
            self._comprando = consulta
            self._compra_lanzada = time.time()
            self.decir('Buscando precios de %s...' % consulta)
        self._en_hilo(self._compra_buscar, consulta, vago, res)
        return True

    def _comprar_solotodo(self, consulta, vago):
        """26-11: la búsqueda en SoloTodo (0 tokens) -> función sin argumentos que da los items, o None (pruebas:
 gancho `_comprar_solotodo_prueba(consulta)`; en EN_PRUEBA sin gancho nunca va a internet)."""
        prueba = getattr(self, '_comprar_solotodo_prueba', None)
        if prueba is not None:
            return lambda: prueba(consulta)
        if getattr(self.J, 'EN_PRUEBA', False):
            return None
        return lambda: comprar.buscar_solotodo(consulta, vago)

    def _comprar_buscador(self, consulta, vago):
        """La búsqueda con Haiku, SOLO de respaldo desde el 26-11 (pruebas: el gancho `_comprar_buscar_prueba(consulta)`;
 nunca Claude de verdad en EN_PRUEBA). Desde el celular: CLAUDIA_ORIGEN=celular (el guardia es más estricto)."""
        prueba = getattr(self, '_comprar_buscar_prueba', None)
        if prueba is not None:
            return lambda: prueba(consulta)
        if getattr(self.J, 'EN_PRUEBA', False):
            return None
        claude = getattr(self.j, 'claude', None)
        exe = getattr(claude, 'claude', None) or 'claude'
        env = dict(os.environ, CLAUDIA_ORIGEN='celular') if self._a_distancia() else None

        def buscar():
            texto, usd = comprar.buscar_haiku(exe, consulta, vago, env=env)
            self.log('Comprar: Haiku respondió (US$ %.4f)' % usd, 'g')
            return texto
        return buscar

    def _compra_buscar(self, consulta, vago=False, res=None):
        """En un hilo: búsqueda (o la caché de 6 h), filtro local, historial con enlaces, página y la voz corta."""
        de_cache = res is not None
        if res is None:
            try:
                solotodo = self._comprar_solotodo(consulta, vago)
                buscar = self._comprar_buscador(consulta, vago)
                if buscar is None and solotodo is None:
                    return 'No puedo buscar precios ahora.'
                try:                                  # 26-11: SoloTodo primero (0 tokens); Haiku solo de respaldo
                    res = comprar.buscar(consulta, vago, solotodo=solotodo, haiku=buscar,
                                         fuente=self.cfg('comprar_fuente', 'sin_ia'),
                                         log=lambda t: self.log(t, 'a'))
                except Exception as e:
                    self.log('Comprar: no pude buscar (%s)' % str(e)[:150], 'a')
                    return 'No pude buscar los precios de %s ahora. Pruébame de nuevo en un rato.' % consulta
            finally:
                self._comprando = None
            comprar.anotar_historial(res, getattr(self, '_comprar_historial', None))
            comprar.guardar_cache(res, getattr(self, '_comprar_cache', None))
            self.log('Comprar: "%s": %d resultado(s) de %s, %d válido(s)%s%s' % (
                consulta, res.get('n_items', 0), res.get('fuente') or 'Haiku', len(res.get('validos') or []),
                ('; descartes: ' + ', '.join('%s (%s)' % (d['producto'][:30], d['motivo'])
                                             for d in (res.get('descartes') or [])[:6]))
                if res.get('descartes') else '', ('; ' + res['error']) if res.get('error') else ''), 'g')
        self._compra_ultima = res
        if res.get('validos'):
            self._aviso_con_enlaces(comprar.texto_historial(res), comprar.enlaces(res),
                                    comprar.texto_lista(res)[:1800])
            if not getattr(self.J, 'EN_PRUEBA', False):
                try:
                    comprar.guardar_pagina(res)
                except Exception as e:
                    self.log('Comprar: no pude guardar la página (%s)' % str(e)[:100], 'a')
            if self.j.pc_pendiente is None:          # "muéstramelo" / "avísame si baja" / "abre la más barata"
                self.j.pc_pendiente = ('comprar', 'seguir', time.time())
        return comprar.frase(res, vago, de_cache)

    def _responder_comprar(self, texto):
        pend = self.j.pc_pendiente
        if comprar is None or time.time() - pend[2] > 180:
            self.j.pc_pendiente = None
            return False
        que = comprar.seguimiento(texto)
        if not que:
            self.j.pc_pendiente = None
            return False
        self.j.pc_pendiente = None
        res = getattr(self, '_compra_ultima', None)
        self.log('Comprar: seguimiento %s' % que, 'g')
        if que == 'mostrar':
            self._en_hilo(self._compra_mostrar, res)
        elif que == 'abrir':
            self._en_hilo(self._compra_abrir, res)
        else:
            self._en_hilo(self._compra_vigilar, res)
        return True

    def _compra_mostrar(self, res):
        if not res or not res.get('validos'):
            return 'Todavía no tengo una lista de precios. Dime, por ejemplo: quiero comprar una RAM de 16 GB DDR5.'
        if self._a_distancia():
            self._aviso_con_enlaces(comprar.texto_historial(res), comprar.enlaces(res), comprar.texto_lista(res)[:1800])
            return 'Te mandé la lista al celular.'
        if self._transmitiendo():
            return 'Estás transmitiendo, así que no abro nada: la lista con los enlaces está en el historial.'
        if getattr(self.J, 'EN_PRUEBA', False):
            return 'Te muestro la lista de precios.'
        ruta = comprar.guardar_pagina(res)
        self.J.pc._abrir_web('file:///' + ruta.replace('\\', '/'))
        return 'Te muestro la lista de precios de %s.' % res.get('consulta', '')

    def _compra_abrir(self, res):
        o = comprar.mas_barata(res or {})
        if not o:
            return 'No tengo un enlace confiable para abrir.'
        if self._a_distancia() or self._transmitiendo():
            self._aviso_con_enlaces('%s en %s a $%s' % (o['producto'][:70], o['tienda'], comprar.pesos(o['precio'])),
                                    [('%s en %s' % (comprar.nombre_corto(o['producto'], 6), o['tienda']), o['url'])],
                                    '%s\n%s' % (o['producto'][:70], o['url']))
            return ('Estás transmitiendo, así que no abro nada: ' if self._transmitiendo() else '') + \
                'Te mandé el enlace al celular.'
        if not getattr(self.J, 'EN_PRUEBA', False):
            self.J.pc._abrir_web(o['url'])
        return 'Abriendo la de %s a %s pesos. Solo la abro: la compra la haces tú.' % (
            o['tienda'], comprar.pesos(o['precio']))

    def _compra_vigilar(self, res):
        """ "avísame si baja" / "guárdalo en mis ofertas" = el vigilante de precios (SoloTodo, 0 tokens) con umbral =
 el precio más bajo encontrado. Varios productos parecidos = "¿Es X?" (el mismo flujo de precios.py)."""
        if self.vigilante is None or precios is None:
            return 'El vigilante de precios está apagado, así que no puedo avisarte si baja.'
        o = comprar.mas_barata(res or {})
        if not o:
            return 'No tengo un precio confiable para vigilar.'
        umbral = int(o['precio'])
        if o.get('solotodo_id'):                      # 26-11: vino de SoloTodo = ya se sabe la ficha, sin buscarla
            # el vigilante compara con el precio de oferta de la tienda (precios.precio_actual): mismo criterio
            umbral = int(min(min(x['precio'], x.get('precio_tarjeta') or x['precio'])
                             for x in (res or {}).get('validos') or [o] if x.get('solotodo_id') == o['solotodo_id']))
            return self._agregar_precio({'id': int(o['solotodo_id']), 'nombre': o['producto'][:80], 'puntaje': 100},
                                        umbral, (res or {}).get('consulta', ''))
        cands, q = [], ''
        for q in comprar.consultas_vigilar(o, (res or {}).get('consulta', '')):
            try:
                cands = precios.buscar(q, get=self.vigilante.get)
            except Exception as e:
                self.log('Comprar: SoloTodo no respondió (%s)' % str(e)[:100], 'a')
                return 'No pude conectarme a SoloTodo para vigilarlo. Prueba de nuevo en un rato.'
            if cands:
                break
        if not cands:
            return ('No encontré %s en SoloTodo, así que no puedo vigilarlo solo. La lista quedó en el historial.'
                    % comprar.nombre_corto(o['producto'], 6))
        if len(cands) == 1:
            return self._agregar_precio(cands[0], umbral, q)
        self._precio_pend = {'cands': cands[:3], 'i': 0, 'umbral': umbral, 'consulta': q}
        self.j.pc_pendiente = ('precios', 'elegir', time.time())
        return 'Para avisarte si baja de %s pesos: ¿es %s?' % (comprar.pesos(umbral), cands[0]['nombre'])

    # ------------------------------------------------------------ 12-11: "¿Qué dice esto?" (que_dice.py, manga-ocr local)
    def _qd_reciente(self):
        return bool(getattr(self, '_qd_texto', '')) and time.time() - getattr(self, '_qd_t', 0.0) < que_dice.VENTANA_S

    def _que_dice(self, t):
        """"Claude, ¿qué dice esto?" / "lee esto": recorte de Windows -> OCR japonés local -> lo dice. Después (60 s):
 "¿qué significa X?" / "tradúcelo"."""
        if que_dice is None:
            return False
        r = que_dice.entender(t, self._qd_reciente())
        if not r:
            return False
        accion, dato = r
        if accion == 'significa_si_esta':                 # "¿qué es X?" solo si X está en lo leído
            if not que_dice.buscar_palabra(dato, self._qd_texto):
                return False
            accion = 'significa'
        if not self.cfg('que_dice', True):
            self.decir('La lectura de japonés en pantalla está apagada en la configuración.')
            return True
        if self._a_distancia():
            self.decir('Eso es de la pantalla del PC: pídemelo desde el PC.')
            return True
        self.log('¿Qué dice esto?: %s%s' % (accion, (' (%s)' % dato) if accion == 'significa' else ''), 'g')
        if accion == 'traducir':
            return self._qd_traducir_haiku_o_web()
        if accion == 'significa':
            self._en_hilo(self._qd_significa, dato)
            return True
        if not que_dice.instalado():
            self.decir(que_dice.FRASE_SIN_VENV)
            return True
        if (dato and que_dice.hay_imagen()) or que_dice.imagen_reciente():
            self._en_hilo(self._qd_leer, False)           # ya recortó antes de pedirlo: se usa esa imagen
            return True
        if self._transmitiendo():                         # el recorte se vería en la pantalla principal: preguntar
            self.j.pc_pendiente = ('que_dice', 'abrir', time.time())
            self.decir(que_dice.FRASE_TRANSMITIENDO)
            return True
        self._en_hilo(self._qd_leer, True)
        return True

    def _qd_leer(self, abrir):
        """En un hilo. abrir=True: abre el recorte de Windows y espera la imagen. Devuelve lo que se dice al final."""
        if abrir:
            seq = que_dice.secuencia()
            try:
                que_dice.abrir_recorte()
            except Exception as e:
                self.log('¿Qué dice esto?: no abrí el recorte (%s)' % str(e)[:100], 'r')
                return 'No pude abrir la herramienta de recorte de Windows.'
            self.decir(que_dice.FRASE_RECORTA, recordar=False)
            if not que_dice.esperar_recorte(seq, cancelado=lambda: getattr(self.j, 'salir', False)):
                return que_dice.FRASE_SIN_RECORTE
        ruta = que_dice.guardar_imagen()
        if not ruta:
            return 'Lo que copiaste no es una imagen que pueda leer.'
        try:
            if not que_dice.modelo_bajado():
                self.decir(que_dice.FRASE_PRIMERA, recordar=False)
            libre = float(self.cfg('que_dice_liberar_min', 5) or 5) * 60
            texto, seg = que_dice.lector(libre, self.log).leer(ruta)
        except FileNotFoundError:
            return que_dice.FRASE_SIN_VENV
        except Exception as e:
            self.log('¿Qué dice esto?: el lector falló (%s)' % str(e)[:160], 'r')
            return 'No pude leer el recorte: el lector de japonés falló.'
        finally:
            que_dice.borrar(ruta)                         # la imagen no se guarda
        texto = que_dice.limpiar_ocr(texto)
        self.log('¿Qué dice esto?: leído en %s s: %s' % (seg, texto[:200]), 'g')
        if not que_dice.tiene_japones(texto):
            return que_dice.FRASE_SIN_JA
        self._qd_texto, self._qd_t, self._qd_trad = texto, time.time(), ''
        trad = que_dice.traducir(texto) if self.cfg('que_dice_traductor_web', True) else ''
        self._qd_trad = trad
        self._qd_decir(texto, trad)
        if not trad:
            self._qd_t = time.time()
            self.j.pc_pendiente = ('que_dice', 'traducir', time.time())
            return '¿Te lo traduzco?'
        return ''

    def _qd_decir(self, texto, trad):
        """El japonés con la voz japonesa del personaje (globo: japonés + romaji según la ayuda de lectura del globo,
 y la traducción); luego la traducción en español."""
        ja = que_dice.para_voz(texto)
        try:
            import lectura_ja
            rom = lectura_ja.romaji(ja)
        except Exception:
            rom = ''
        voz = getattr(self.j, 'voz', None)
        try:
            modo_texto = (getattr(self.J, 'estado', None) or {}).get('voz') == 'texto'
        except Exception:
            modo_texto = False
        plano = 'Dice: %s%s.%s' % (ja, (' (%s)' % rom) if rom else '',
                                   (' En español: %s' % trad.rstrip('.')) if trad else '')
        if japones_historial is not None:                  # 16-11: lo leído, romaji y traducción en el historial
            self._hist_ja([trad or rom or 'Dice esto.', ('En español: %s.' % trad.rstrip('.')) if trad else '', plano],
                          japones_historial.de_que_dice(ja, trad))
        if voz is None or modo_texto or not hasattr(voz, 'textos'):
            self.decir(plano, recordar=False, traducir=False)
            return
        self._decir_ja(voz, trad or rom or 'Dice esto.', ja)
        if trad:
            self.decir('En español: %s.' % trad.rstrip('.'), recordar=False, traducir=False)

    def _qd_traducir_haiku_o_web(self):
        texto = getattr(self, '_qd_texto', '')
        if not texto:
            return False
        self._qd_t = time.time()
        trad = getattr(self, '_qd_trad', '')
        if trad:
            self.decir('En español: %s.' % trad.rstrip('.'), recordar=False, traducir=False)
            return True
        self.log('¿Qué dice esto?: traducción con Haiku', 'g')

        def trabajo():
            self.j.claude.preguntar(que_dice.pedido_traducir(texto), modelo='haiku', perfil='portapapeles')
        return self.j._leer_aparte('Déjame traducirlo.', trabajo)

    def _qd_significa(self, dicha):
        """En un hilo: "¿qué significa X?" -> palabra del texto leído + traductor web (0 tokens); si no, 1 Haiku."""
        texto = getattr(self, '_qd_texto', '')
        self._qd_t = time.time()
        pal = que_dice.buscar_palabra(dicha, texto)
        if pal and self.cfg('que_dice_traductor_web', True):
            sig = que_dice.traducir(pal)
            if sig and que_dice.normalizar(sig) != que_dice.normalizar(pal):
                try:
                    import lectura_ja
                    rom = lectura_ja.romaji(pal)
                except Exception:
                    rom = ''
                voz = getattr(self.j, 'voz', None)
                if japones_historial is not None:          # 16-11: "palabra (romaji) / Significa: ..." en el historial
                    self._hist_ja(['%s = %s' % (rom or pal, sig), '%s significa: %s.' % (rom or pal, sig.rstrip('.'))],
                                  japones_historial.de_significa(pal, sig))
                if voz is not None and hasattr(voz, 'textos'):
                    self._decir_ja(voz, '%s = %s' % (rom or pal, sig), pal)
                return '%s significa: %s.' % (rom or pal, sig.rstrip('.'))
        self.log('¿Qué dice esto?: significado con Haiku (%s)' % dicha[:30], 'g')

        def trabajo():
            self.j.claude.preguntar(que_dice.pedido_significa(pal or dicha, texto), modelo='haiku',
                                    perfil='portapapeles')
        self.j._leer_aparte('Déjame ver.', trabajo)
        return ''

    def _responder_que_dice(self, texto):
        pend = self.j.pc_pendiente
        self.j.pc_pendiente = None
        if time.time() - pend[2] > 60:
            return False
        r = que_dice.respuesta(texto)
        if r is None:
            return False                                  # era otra cosa: se atiende normal
        if r == 'no':
            self.decir('Ok.' if pend[1] == 'traducir' else 'Ok, no lo abro.', recordar=False)
            return True
        if pend[1] == 'abrir':
            self.log('¿Qué dice esto?: abre el recorte transmitiendo (con permiso)', 'g')
            self._en_hilo(self._qd_leer, True)
            return True
        return self._qd_traducir_haiku_o_web()

    # ------------------------------------------------------------ 12-11: nota del día (nota_dia.py, 0 tokens)
    def _nota_obj(self):
        """La nota compartida con claudia.py (en pruebas va a tmp\\prueba_nota_dia, nunca a memoria\\)."""
        if nota_dia is None:
            return None
        if getattr(self.J, 'EN_PRUEBA', False) and not getattr(self, '_nota_prueba', False):
            self._nota_prueba = True
            nota_dia.usar_archivo(os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_nota_dia',
                                               'nota_dia.json'))
        return nota_dia.obj()

    def nota_tipo(self):
        """Tipo de la nota del día vigente (cansado | apurado | triste | trabajo | suave) o None."""
        if nota_dia is None or not self.cfg('nota_dia', True):
            return None
        try:
            return self._nota_obj().tipo()
        except Exception:
            return None

    def _nota_dia(self, t):
        """"hoy estoy cansado, sé suave" / "hoy ando apurado" / "estoy triste" / "hoy tengo mucho trabajo" (con
 "por 2 horas" / "hasta las 6"), "¿qué nota tienes?", "olvida la nota". Apagada ("nota_dia" false): la frase
 sigue a Claude como antes."""
        if nota_dia is None:
            return False
        r = nota_dia.entender(t)
        if not r or not self.cfg('nota_dia', True):
            return False
        o = self._nota_obj()
        if r[0] == 'ver':
            self.decir(nota_dia.frase_ver(o.actual()), recordar=False)
            return True
        if r[0] == 'olvidar':
            if len(r) > 1 and r[1] == 'si_hay' and o.actual() is None:
                return False                    # "ya no estoy cansado" sin nota: sigue a la charla como antes
            habia = o.borrar()
            self.log('Nota del día: borrada (%s)' % ('había una' if habia else 'no había'), 'g')
            self.decir(nota_dia.FRASE_BORRADA if habia else nota_dia.FRASE_BORRADA_NADA, recordar=False)
            return True
        tipo, vence = r[1], r[2]
        o.poner(tipo, vence, t)
        self.log('Nota del día: %s hasta %s' % (tipo, time.strftime('%d-%m %H:%M', time.localtime(vence))), 'g')
        self.decir(nota_dia.frase_poner(tipo, vence), recordar=False)
        return True

    # ------------------------------------------------------------ 12-11: chistes según la personalidad (chistes.py)
    def _chistes(self, t):
        """"cuéntame un chiste" / "otro chiste" (y "otro" hasta 90 s después): banco local, 0 tokens. Con tema
 ("de gatos") o apagado (config "chistes" false) sigue a Claude como antes."""
        if chistes is None or not self.cfg('chistes', True):
            return False
        reciente = time.time() - float(getattr(self, '_chiste_t', 0) or 0) < chistes.OTRO_S
        if not chistes.entender(t, reciente):
            return False
        o = getattr(self, '_chistes_obj', None)
        if o is None:
            if getattr(self.J, 'EN_PRUEBA', False):
                arch = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_chistes', 'chistes.json')
            else:
                arch = chistes.ARCHIVO
            o = self._chistes_obj = chistes.Chistes(archivo=arch)
        try:
            pj, est, idi = self.J.personaje_actual(), self.J.estilo_actual(), self.J.idioma_personaje()
        except Exception:
            pj, est, idi = 'claude', 'normal', 'es'
        c = o.elegir(pj, est)
        self._chiste_t = time.time()
        self.log('Chiste (%s, cara %s): %s' % (c['id'], c['cara'], c['r'][:90]), 'g')
        self.decir(chistes.texto(c, idi), recordar=False)
        return True

    # ------------------------------------------------------------ 12-11: "dilo de otra forma" (otra_forma.py)
    def _otra_forma(self, t):
        """"dilo de otra forma" / "explícamelo más simple" / "más corto": rehace la ÚLTIMA respuesta de Claude con 1
 Haiku aparte (solo esa respuesta + la instrucción). Si lo último fue local: sin tokens (otra_forma.local)."""
        if otra_forma is None:
            return False
        tipo = otra_forma.entender(t)
        if not tipo or not self.cfg('dilo_otra_forma', True):
            return False
        cl = getattr(self.j, 'claude', None)
        ult = getattr(cl, 'ultima_resp', None) if cl is not None else None
        local_t = float(getattr(self.j, 'ultima_local_t', 0) or 0)
        ahora = time.time()
        if (isinstance(ult, dict) and str(ult.get('texto') or '').strip()
                and float(ult.get('t') or 0) >= local_t and ahora - float(ult.get('t') or 0) < otra_forma.VIGENCIA_S):
            self.log('Dilo de otra forma (%s): rehago la última respuesta de Claude (1 Haiku aparte)' % tipo, 'g')
            try:
                cl.preguntar(otra_forma.pedido(ult['texto'], tipo), modelo='haiku', perfil='charla')
            except Exception as e:
                self.log('Dilo de otra forma: %s' % str(e)[:120], 'a')
                self.decir('No pude decirlo de otra forma.', recordar=False)
            return True
        voz = getattr(self.j, 'voz', None)
        frase = str(getattr(voz, 'ultima_frase', '') or '') if local_t else ''
        self.log('Dilo de otra forma (%s): lo último fue local, sin tokens' % tipo, 'g')
        self.decir(otra_forma.local(frase, tipo), recordar=False)
        return True

    # ------------------------------------------------------------ captura con nota (11-11, captura_nota.py)
    def _captura_nota(self, t):
        """"Claude, guarda esto [con la nota X]" / "¿qué guardé hoy?" / "muéstrame lo último que guardé"."""
        if captura_nota is None:
            return False
        r = captura_nota.entender(t)
        if not r:
            return False
        if not self.cfg('captura_nota', True):
            self.decir('La captura con nota está apagada en la configuración.')
            return True
        accion, nota = r
        self.log('Captura con nota: %s%s' % (accion, ' (con nota)' if nota else ''), 'g')
        if accion == 'hoy':
            self.decir(captura_nota.frase_hoy(), recordar=False)
            return True
        if accion == 'ultima':
            self._en_hilo(self._captura_mostrar)
            return True
        try:                                              # se saca enseguida: el momento es el de ahora
            res = captura_nota.guardar(nota, transmitiendo=self._transmitiendo())
        except Exception as e:
            self.log('Captura con nota: no pude guardar (%s)' % str(e)[:120], 'r')
            self.decir('No pude sacar la captura.')
            return True
        if not res.get('ok'):
            self.decir('Estás transmitiendo y no tengo otra pantalla que capturar: tu pantalla principal no la '
                       'capturo.' if res.get('motivo') == 'transmision' else 'No encontré la pantalla para capturar.')
            return True
        extra = ' de la pantalla 2, porque estás transmitiendo' if res.get('aviso') == 'segunda' else ''
        if nota:
            self.decir('Listo, lo guardé%s con la nota: %s.' % (extra, nota.rstrip('.')), recordar=False)
            return True
        self._captura_pend = res['ruta']
        self.j.pc_pendiente = ('captura_nota', 'nota', time.time())
        self.decir('Listo, lo guardé%s. ¿Le pongo una nota?' % extra, recordar=False)
        return True

    def _responder_captura_nota(self, texto):
        ruta = getattr(self, '_captura_pend', None)
        pend = self.j.pc_pendiente
        self.j.pc_pendiente = None
        self._captura_pend = None
        if not ruta or time.time() - pend[2] > 60:
            return False
        tipo, nota = captura_nota.respuesta_nota(texto)
        if tipo == 'otra':                                # "abre Discord": era otra orden, la captura queda sin nota
            return False
        if tipo == 'borrar':
            captura_nota.borrar(ruta)
            self.decir('Ok, la borré.')
            return True
        if tipo == 'si_vacio':                            # "sí" a secas: que la diga
            self._captura_pend = ruta
            self.j.pc_pendiente = ('captura_nota', 'nota', time.time())
            self.decir('¿Qué nota le pongo?')
            return True
        if tipo == 'no':
            self.decir('Ok, quedó sin nota.')
            return True
        try:
            captura_nota.poner_nota(ruta, nota)
        except Exception as e:
            self.log('Captura con nota: no pude poner la nota (%s)' % str(e)[:120], 'r')
            self.decir('No pude ponerle la nota, pero la captura quedó guardada.')
            return True
        self.decir('Listo, le puse la nota: %s.' % nota.rstrip('.'), recordar=False)
        return True

    def _captura_mostrar(self):
        """Abre lo último guardado (visor de imágenes de Windows), en la pantalla 2 si hay. Transmitiendo con una
 sola pantalla no se abre nada (saldría en la principal)."""
        d = captura_nota.ultima()
        if not d:
            return 'Todavía no has guardado nada. Dime "guarda esto" cuando quieras guardar un momento.'
        pc = getattr(self.J, 'pc', None)
        try:
            dos = pc is not None and len(pc._monitores()) >= 2
        except Exception:
            dos = False
        if self._transmitiendo() and not dos:
            return 'Estás transmitiendo y solo hay una pantalla: te la muestro cuando termines.'
        try:
            antes = pc._normales_dict() if pc is not None else {}
        except Exception:
            antes = {}
        try:
            if pc is not None:
                pc._permitir_foco()
            os.startfile(d['_png'])
        except Exception as e:
            self.log('Captura con nota: no pude abrir la imagen (%s)' % str(e)[:120], 'r')
            return 'No pude abrir la captura. Está en la carpeta capturas.'
        if pc is not None and dos:
            def mover():
                try:
                    hwnd, nueva = pc._esperar_ventana(pc._normales_dict, antes, 6.0, titulo=False)
                    if hwnd:
                        pc._mostrar(hwnd, nueva, 'secundaria', maximizar_nueva=False)
                except Exception:
                    pass
            threading.Thread(target=mover, daemon=True).start()
        nota = (' con la nota: %s' % d['nota'].rstrip('.')) if d.get('nota') else ''
        return 'Te muestro lo que guardaste el %s a las %s%s.' % (
            'hoy' if d.get('fecha') == time.strftime('%Y-%m-%d') else d.get('fecha', ''),
            captura_nota._hora_dicha(d.get('hora', '')), nota)

    def _mis_ofertas(self, t):
        r = mis_ofertas.entender(t) if mis_ofertas is not None else None
        if not r:
            return False
        if r[0] == 'actualizar':                 # 26-11 (_antes_frases_20261126): "actualiza las ofertas"
            if getattr(self, '_actualizando_ofertas', False):
                self.decir('Ya estoy revisando tus ofertas; te cuento apenas termine.')
                return True
            self.log('Mis ofertas: actualizar (voz)', 'g')
            self.decir('Reviso de nuevo tus ofertas: aires, componentes y juegos. Me demoro uno o dos minutos.')
            self._en_hilo(self._mis_ofertas_actualizar)
            return True
        self.log('Mis ofertas: mostrar', 'g')
        self._en_hilo(self._mis_ofertas_mostrar)
        return True

    def _mis_ofertas_actualizar(self):
        """26-11: lo mismo que el botón Actualizar de la app (actualizar_ofertas, sin CLAUDIA_ORIGEN=celular) y
 después lo que hay, como "mis ofertas"."""
        self._actualizando_ofertas = True
        try:
            res = self.actualizar_ofertas(celular=False)
        finally:
            self._actualizando_ofertas = False
        fallas = [k for k, v in (res or {}).items() if v not in ('ok', 'apagado')]
        txt = self._mis_ofertas_mostrar() or ''
        if fallas:
            txt = ('No pude revisar %s. ' % ', '.join(fallas)) + txt
        return txt

    def _mis_ofertas_mostrar(self):
        """Junta lo ÚLTIMO guardado (sin buscar de nuevo): aires, componentes del PC y Steam."""
        aires = aires_ofertas.cargar_estado() if self._aires_on() else None
        comps = self.vigilante.items() if getattr(self, 'vigilante', None) is not None else None
        juegos = None
        if juegos_gratis is not None and str(self.cfg('steam_id', '') or '').strip():
            juegos = juegos_gratis.cargar()
        res = mis_ofertas.juntar(aires, comps, juegos)
        self.log('Mis ofertas: %d oferta(s) (%s)' % (len(res['ofertas']), ', '.join(
            k for k, v in res['registrados'].items() if v) or 'nada registrado'), 'g')
        self._aviso_con_enlaces(mis_ofertas.texto_historial(res), mis_ofertas.enlaces(res),
                                mis_ofertas.texto_lista(res)[:1800])
        donde = 'en el celular'
        if not getattr(self.J, 'EN_PRUEBA', False):
            try:
                ruta = mis_ofertas.guardar_pagina(res)
                if not self._a_distancia() and not self._transmitiendo():
                    self.J.pc._abrir_web('file:///' + ruta.replace('\\', '/'))
                    donde = 'en pantalla'
            except Exception as e:
                self.log('Mis ofertas: no pude mostrar la lista (%s)' % str(e)[:120], 'a')
        return mis_ofertas.frase(res, donde)

    # --- 11-11: apartado "Ofertas" de la app del celular (GET /ofertas y POST /ofertas/actualizar)
    def ofertas_app(self):
        """Todo lo vigilado (aires, componentes, Steam) leído de lo guardado: 0 tokens, sin red."""
        cfg = {k: self.cfg(k, d) for k, d in (('aires_ofertas', True), ('precios_vigilar', True),
                                               ('juegos_gratis', True), ('aires_tope_clp', 200000),
                                               ('steam_id', ''), ('ofertas_min_pct', 50))}
        cfg['aires_ofertas'] = cfg['aires_ofertas'] and aires_ofertas is not None
        cfg['precios_vigilar'] = cfg['precios_vigilar'] and getattr(self, 'vigilante', None) is not None
        cfg['juegos_gratis'] = cfg['juegos_gratis'] and juegos_gratis is not None
        r = mis_ofertas.leer_todo(cfg)
        r['revisando'] = {'aires': bool(getattr(self, '_revisando_aires', False)), 'pc': bool(self._revisando),
                          'steam': bool(self._revisando_juegos)}
        try:                                   # 16-11 (app 1.13): "Mis productos" (lista unificada, 0 tokens)
            r['productos'] = self.productos_app()
        except Exception as e:
            self.log('Mis productos: no pude armar la lista (%s)' % str(e)[:120], 'a')
        return r

    def actualizar_ofertas(self, categorias=('aires', 'pc', 'steam'), celular=True):
        """Revisa de nuevo (SÍNCRONO: celular_servidor lo corre en su propio hilo). Aires = Haiku + WebSearch con
 CLAUDIA_ORIGEN=celular; componentes = SoloTodo; Steam/Epic = revisión forzada. Devuelve {cat: 'ok'|motivo}."""
        res = {}
        if 'aires' in categorias:
            if not self._aires_on():
                res['aires'] = 'apagado'
            else:
                try:
                    self._aires_revisar(False, celular)
                    res['aires'] = 'ok'
                except Exception as e:
                    res['aires'] = str(e)[:100]
        if 'pc' in categorias:
            if getattr(self, 'vigilante', None) is None:
                res['pc'] = 'apagado'
            else:
                try:
                    self._revisar_precios(False)
                    res['pc'] = 'ok'
                except Exception as e:
                    res['pc'] = str(e)[:100]
        if 'steam' in categorias:
            if juegos_gratis is None or not self.cfg('juegos_gratis', True):
                res['steam'] = 'apagado'
            else:
                try:
                    self._revisar_juegos(forzar=True)
                    res['steam'] = 'ok'
                except Exception as e:
                    res['steam'] = str(e)[:100]
        self.log('Ofertas (celular): actualicé %s' % ', '.join('%s=%s' % kv for kv in res.items()), 'g')
        return res

    # --- 16-11 (app 1.13): "Mis productos" en Ofertas (mis_productos.py). Agregar/modificar/eliminar desde la app
    # (POST /ofertas/productos) o por voz; cada propio nuevo o renombrado se busca solo (1 Haiku + WebSearch, que
    # la 1.ª vez arma también sus reglas de filtro) y después cada `ofertas_productos_cada_dias`. Topes: 1 Haiku cada
    # 10 min contando los aires, `ofertas_productos_max_dia` al día; nunca jugando, transmitiendo ni en reunión.
    def _prod_on(self):
        return mis_productos is not None and bool(self.cfg('ofertas_productos', True))

    def _prod(self):
        """mis_productos.Productos (una vez; en pruebas, archivos en tmp\\prueba_ofertas_productos salvo que la prueba
 ponga el suyo en self._prod_obj)."""
        o = getattr(self, '_prod_obj', None)
        if o is None and mis_productos is not None:
            if getattr(self.J, 'EN_PRUEBA', False):
                carp = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_ofertas_productos', 'fd')
                o = mis_productos.Productos(
                    archivo=os.path.join(carp, 'productos.json'), historial=os.path.join(carp, 'historial.jsonl'),
                    aires_lista=os.path.join(carp, 'aires_lista.json'),
                    aires_estado=os.path.join(carp, 'aires_estado.json'),
                    aires_historial=os.path.join(carp, 'aires_historial.jsonl'),
                    vigilados=os.path.join(carp, 'vigilados.json'), juegos=os.path.join(carp, 'juegos.json'))
            else:
                o = mis_productos.Productos(vigilante=lambda: getattr(self, 'vigilante', None))
            self._prod_obj = o
        return o

    def _prod_espera(self, ahora=None):
        """Segundos hasta poder usar Haiku otra vez (contando la última revisión de aires)."""
        otras = []
        try:
            if aires_ofertas is not None:
                e = aires_ofertas.cargar_estado(getattr(self._prod(), 'aires_estado', None)) or {}
                # 20-11: desde que los aires van por SoloTodo (sin IA), solo cuenta la última vez que usaron Haiku
                otras.append(float((e.get('ultima_haiku') if 'fuente' in e else e.get('ultima')) or 0))
        except Exception:
            pass
        return self._prod().espera_haiku(ahora, otras)

    def productos_app(self):
        p = self._prod()
        if p is None or not self.cfg('ofertas_productos', True):
            return {'productos': [], 'n': 0, 'apagado': True, 'max': 40, 'categorias': ['Hogar', 'PC', 'Juegos', 'Otro']}
        return p.datos_app(cada_dias=float(self.cfg('ofertas_productos_cada_dias', 2) or 2),
                           buscando=getattr(self, '_prod_buscando', None), espera=self._prod_espera(),
                           min_pct=int(self.cfg('ofertas_min_pct', 50) or 50),
                           tope_aires=int(self.cfg('aires_tope_clp', 200000) or 200000),
                           aires_on=self._aires_on(), pc_on=getattr(self, 'vigilante', None) is not None,
                           steam_on=juegos_gratis is not None and bool(self.cfg('juegos_gratis', True)))

    def productos_cambiar(self, d):
        """POST /ofertas/productos {accion: agregar|modificar|eliminar|buscar, id, nombre, precio_max, categoria,
 pausado}. Devuelve (código HTTP, datos). Buscar de aires/pc/steam lo resuelve celular_servidor (su botón)."""
        if not self._prod_on():
            return 404, {'error': 'Mis productos está apagado en la configuración de Claudia.'}
        if not isinstance(d, dict):
            return 400, {'error': 'Pedido no válido.'}
        acc = str(d.get('accion') or '').strip().lower()
        p = self._prod()
        datos = {k: d[k] for k in ('nombre', 'precio_max', 'categoria', 'pausado') if k in d}
        if acc == 'agregar':
            ok, r = p.agregar(datos)
            if not ok:
                return 400, {'error': r}
            self.log('Mis productos: agregado "%s"%s' % (r.get('nombre', ''), ' (restaurado)' if r.get('restaurado')
                                                          else ''), 'g')
            nuevo = str(r['id']).startswith('p_') and r.get('pendiente')
            extra = self._prod_intentar(r['id'], celular=True) if nuevo else {}
            return 200, dict({'ok': True, 'id': r['id'], 'restaurado': bool(r.get('restaurado'))}, **extra)
        if acc == 'modificar':
            ok, r, renombrado = p.modificar(d.get('id'), datos)
            if not ok:
                return 400, {'error': r}
            self.log('Mis productos: modificado %s (%s)' % (d.get('id'), ', '.join(sorted(datos))), 'g')
            extra = self._prod_intentar(d['id'], celular=True) if renombrado else {}
            return 200, dict({'ok': True, 'id': d['id']}, **extra)
        if acc == 'eliminar':
            ok, r = p.eliminar(d.get('id'))
            if not ok:
                return 400, {'error': r}
            self.log('Mis productos: eliminado "%s"' % r, 'g')
            return 200, {'ok': True, 'nombre': r}
        if acc == 'buscar':
            return self.productos_buscar(d.get('id'))
        return 400, {'error': 'Acción no válida.'}

    def _prod_intentar(self, pid, manual=False, celular=False):
        """Lanza la búsqueda ya si se puede; si no, queda pendiente y la toma la vuelta. {'busca_en_s': N}."""
        if getattr(self, '_prod_buscando', None):
            return {'busca_en_s': max(60, self._prod_espera()), 'motivo': 'buscando otro'}
        espera = self._prod_espera()
        if espera > 0:
            return {'busca_en_s': espera}
        if not manual and self._lanz_ocupado():
            return {'busca_en_s': 600, 'motivo': 'ocupado'}
        if getattr(self.J, 'EN_PRUEBA', False) and getattr(self, '_prod_buscar_prueba', None) is None:
            return {'busca_en_s': 600, 'motivo': 'prueba'}      # pruebas sin gancho: nunca un hilo de búsqueda
        self._prod_lanzar(pid, celular)
        return {'busca_en_s': 0, 'buscando': True}

    def productos_buscar(self, pid):
        """Botón "Buscar ahora" de un producto propio: respeta 1 Haiku cada 10 min (429 con espera_s si toca esperar)."""
        p = self._prod()
        if not mis_productos.id_valido(pid) or not str(pid).startswith('p_') or p.propio(pid) is None:
            return 400, {'error': 'Ese producto no está en la lista.'}
        if p.propio(pid).get('pausado'):
            return 400, {'error': 'Está pausado: reanúdalo primero.'}
        if getattr(self, '_prod_buscando', None):
            return 409, {'error': 'Ya estoy buscando otro producto; espera a que termine.'}
        espera = self._prod_espera()
        if espera > 0:
            m = max(1, (espera + 59) // 60)
            return 429, {'error': 'Puedo buscar de nuevo en %d min (máximo una búsqueda con Haiku cada 10 min).' % m,
                         'espera_s': espera}
        self._prod_lanzar(pid, celular=True)
        return 202, {'ok': True, 'buscando': True}

    def _prod_fuente(self):
        """20-11: 'sin_ia' (SoloTodo primero, Haiku de respaldo) | 'solo_sin_ia' | 'haiku' (config `ofertas_fuente`)."""
        f = str(self.cfg('ofertas_fuente', 'sin_ia') or 'sin_ia').strip().lower()
        return f if f in ('sin_ia', 'solo_sin_ia', 'haiku') else 'sin_ia'

    def _prod_solotodo(self, producto):
        """(texto JSON, previos) desde SoloTodo, o (None, []) si no lo tiene. Pruebas: gancho
 `_prod_solotodo_prueba(producto)`; en EN_PRUEBA sin gancho nunca hay red (cuenta como falla)."""
        prueba = getattr(self, '_prod_solotodo_prueba', None)
        if prueba is not None:
            return prueba(producto)
        if getattr(self.J, 'EN_PRUEBA', False):
            raise RuntimeError('sin red en pruebas')
        return mis_productos.buscar_solotodo(producto)

    def _prod_lanzar(self, pid, celular=False):
        self._prod_buscando = pid
        if self._prod_fuente() == 'haiku':
            self._prod().marcar_haiku()             # el tope cuenta desde que se lanza (aunque falle)
        threading.Thread(target=self._prod_buscar_hilo, args=(pid, celular), daemon=True, name='mis_productos').start()

    def _prod_buscador(self, producto, celular=False):
        """La búsqueda con Haiku (pruebas: gancho `_prod_buscar_prueba(producto)`; nunca Claude de verdad en
 EN_PRUEBA). Devuelve el texto de Haiku."""
        prueba = getattr(self, '_prod_buscar_prueba', None)
        if prueba is not None:
            return prueba(producto)
        if getattr(self.J, 'EN_PRUEBA', False):
            raise RuntimeError('prueba sin gancho')
        exe = getattr(getattr(self.j, 'claude', None), 'claude', None) or 'claude'
        env = dict(os.environ, CLAUDIA_ORIGEN='celular') if celular else None
        texto, usd = mis_productos.buscar_haiku(exe, producto, env=env)
        self.log('Mis productos: búsqueda de "%s" con Haiku (US$ %.3f)' % (producto['nombre'][:40], usd), 'g')
        return texto

    def _prod_buscar_hilo(self, pid, celular=False):
        p = self._prod()
        avisos = []
        try:
            prod = p.propio(pid)
            if prod is None:
                return
            try:
                # 20-11: SoloTodo SIN IA primero; Haiku solo si SoloTodo falla o no lo tiene (con sus topes)
                fuente, texto, extra, de = self._prod_fuente(), None, [], 'Haiku'
                if fuente != 'haiku':
                    try:
                        texto, extra = self._prod_solotodo(dict(prod))
                    except Exception as e:
                        self.log('Mis productos: SoloTodo no respondió (%s)' % str(e)[:100], 'a')
                        texto, extra = None, []
                    if texto is not None:
                        de = 'SoloTodo'
                    elif fuente == 'solo_sin_ia':
                        raise RuntimeError('SoloTodo no tiene este producto (búsqueda con IA apagada)')
                    elif p.haiku_hoy() >= int(self.cfg('ofertas_productos_max_dia', 12) or 12) or \
                            self._prod_espera() > 0:
                        raise RuntimeError('SoloTodo no lo tiene y Haiku está en espera')
                    else:
                        self.log('Mis productos: "%s" no está en SoloTodo; uso Haiku' % prod['nombre'][:40], 'g')
                        p.marcar_haiku()
                if texto is None:
                    texto = self._prod_buscador(dict(prod), celular)
                avisos = p.aplicar(pid, texto, desc_min=int(self.cfg('ofertas_productos_descuento_min', 10) or 10),
                                   log=self.log, previos_extra=extra, fuente=de)
            except Exception as e:
                p.aplicar(pid, '', error=str(e)[:200], log=self.log)
        finally:
            self._prod_buscando = None
            try:
                pub = getattr(self.J, 'celular_publicar', None)
                if pub is not None:
                    pub('ofertas', listo=True)     # la app refresca la pestaña
            except Exception:
                pass
        for prod, o in avisos:
            frase = mis_productos.frase_aviso(prod, o)
            self._aviso_con_enlaces(frase, [('%s en %s' % (prod['nombre'][:60], o['tienda']), o['url'])],
                                    '%s\n%s' % (frase, o['url']))
            self._aviso_importante('ofertas', '%s %s' % (frase, o['url']))
        if avisos:
            self._avisos_productos = getattr(self, '_avisos_productos', [])
            self._avisos_productos.append(' '.join(mis_productos.frase_aviso(pr, o) for pr, o in avisos[:2]))

    def _vuelta_productos(self, ahora):
        """Cada minuto: si hay un propio pendiente o vencido y se puede usar Haiku (10 min, tope del día, 5 min tras
 arrancar, sin juego/transmisión/reunión; los vencidos solo de 9 a 23 h), lo busca en otro hilo."""
        if not self._prod_on():
            return
        avisos = getattr(self, '_avisos_productos', None)
        if avisos and self._libre_aviso():
            self.decir_aviso(avisos.pop(0))                 # 02-12: aviso (después de tu pedido)
        if ahora < getattr(self, '_prox_productos', 0.0):
            return
        self._prox_productos = ahora + 60
        if getattr(self.J, 'EN_PRUEBA', False) and getattr(self, '_prod_buscar_prueba', None) is None:
            return
        if ahora - self._inicio < ESPERA_PRIMERA_REVISION_S or getattr(self, '_prod_buscando', None):
            return
        if getattr(self, '_revisando_aires', False) or self._lanz_ocupado():
            return
        p = self._prod()
        if p.haiku_hoy(ahora) >= int(self.cfg('ofertas_productos_max_dia', 12) or 12):
            return
        if self._prod_espera(ahora) > 0:
            return
        sig = p.siguiente(ahora, float(self.cfg('ofertas_productos_cada_dias', 2) or 2))
        if sig is None:
            return
        hora = dt.datetime.fromtimestamp(ahora).hour
        if not sig.get('pendiente') and not 9 <= hora < 23:
            return
        self.log('Mis productos: toca buscar "%s"%s' % (sig['nombre'][:40], ' (nuevo o cambiado)'
                                                         if sig.get('pendiente') else ''), 'g')
        self._prod_lanzar(sig['id'])

    def _mis_productos(self, t):
        """Voz: "agrega X a mis ofertas" / "quita X de mis ofertas" (0 tokens; la búsqueda va sola después)."""
        if not self._prod_on():
            return False
        r = mis_productos.entender(t)
        if not r:
            return False
        que, x = r
        p = self._prod()
        if que == 'agregar':
            nombre = mis_productos.nombre_dicho(t, x)
            nombre = nombre[:1].upper() + nombre[1:]
            ok, res = p.agregar({'nombre': nombre})
            if not ok:
                self.decir(res)
                return True
            if res.get('restaurado'):
                self.decir('Listo, volví a poner %s en tus ofertas, con su historial.' % nombre)
                return True
            extra = self._prod_intentar(res['id'])
            cuando = 'Ya lo estoy buscando en las tiendas.' if extra.get('buscando') else \
                'Lo busco en las tiendas en unos %d minutos.' % max(1, (extra.get('busca_en_s', 600) + 59) // 60)
            self.decir('Listo, agregué %s a tus ofertas. %s Lo puedes editar en la app, en Ofertas.' % (nombre, cuando))
            return True
        hallado = p.buscar_por_nombre(x)
        if not hallado:
            self.decir('No encontré "%s" en tus ofertas.' % x)
            return True
        ok, res = p.eliminar(hallado[0])
        if not ok:
            self.decir(res)
            return True
        self.decir('Quité %s de tus ofertas. Si fue un error, dime: agrega %s a mis ofertas, y vuelve con su '
                   'historial.' % (res, res))
        return True

    # --- vigilante de precios
    def _precios(self, t):
        if self.vigilante is None or precios is None:
            return False
        r = precios.entender(t)
        if not r:
            return False
        accion, d = r
        self.log('Precios: %s %s' % (accion, d or ''), 'g')
        if accion == 'listar':
            self.decir(self.vigilante.frase_lista())
        elif accion == 'dejar':
            x = self.vigilante.buscar_vigilado(d or '')
            if x is None:
                nombres = ', '.join(i['nombre'] for i in self.vigilante.items()[:6])
                self.decir('No estoy vigilando %s.%s' % (d or 'eso', ' Vigilo: %s.' % nombres if nombres else ''))
            else:
                self.vigilante.quitar(x)
                self.decir('Listo, dejé de vigilar %s.' % x['nombre'])
        elif accion == 'revisar':
            self._en_hilo(self._revisar_precios, True)
        elif accion == 'vigilar':
            self._en_hilo(self._vigilar, d['consulta'], d['umbral'])
        return True

    def _vigilar(self, consulta, umbral):
        """En un hilo: busca en SoloTodo; un solo resultado = lo agrega; varios = "¿Es X?"."""
        try:
            cands = precios.buscar(consulta, get=self.vigilante.get)
        except Exception as e:
            self.log('Precios: SoloTodo no respondió (%s)' % str(e)[:100], 'a')
            return 'No pude conectarme a SoloTodo ahora. Prueba de nuevo en un rato.'
        if not cands:
            return 'No encontré %s en SoloTodo. Dímelo con el modelo, por ejemplo: Ryzen 7 5700X.' % consulta
        if len(cands) == 1:
            return self._agregar_precio(cands[0], umbral, consulta)
        self._precio_pend = {'cands': cands[:3], 'i': 0, 'umbral': umbral, 'consulta': consulta}
        self.j.pc_pendiente = ('precios', 'elegir', time.time())
        return '¿Es %s?' % cands[0]['nombre']

    def _agregar_precio(self, cand, umbral, consulta=''):
        x, nuevo = self.vigilante.agregar(cand, umbral, consulta)
        if nuevo:
            texto = 'Listo, vigilo %s bajo %s.' % (x['nombre'], precios.precio_hablado(umbral))
        else:
            texto = 'Ya vigilaba %s; ahora te aviso bajo %s.' % (x['nombre'], precios.precio_hablado(umbral))
        try:
            p = precios.precio_actual(x['ids'], get=self.vigilante.get)
        except Exception:
            p = None
        if p:
            tienda = precios.nombre_tienda(p.get('tienda_id'), get=self.vigilante.get)
            x['ultimo_precio'], x['ultima_tienda'] = int(p['precio']), tienda
            if p['precio'] < umbral:
                x['avisado'] = True
                texto += ' ¡Y ya está bajo eso! %s%s.' % (precios.precio_hablado(p['precio']),
                                                          ' en %s' % tienda if tienda else '')
            else:
                texto += ' Ahora está en %s%s.' % (precios.precio_hablado(p['precio']),
                                                   ' en %s' % tienda if tienda else '')
            self.vigilante._guardar()
        texto += ' Reviso cada %d horas.' % int(self.cfg('precios_cada_h', 6) or 6)
        return texto

    def _revisar_precios(self, manual=False):
        """En un hilo: revisa todo; los avisos van al celular ya y por voz cuando Claude esté libre."""
        if self._revisando:
            return 'Ya estoy revisando los precios.' if manual else ''
        self._revisando = True
        try:
            avisos = self.vigilante.revisar()
        except Exception as e:
            self.log('Precios: no pude revisar (%s)' % str(e)[:100], 'a')
            return 'No pude revisar los precios ahora.' if manual else ''
        finally:
            self._revisando = False
        self.log('Precios: revisé %d producto(s), %d bajada(s) nueva(s)' % (len(self.vigilante.items()), len(avisos)),
                 'g')
        for a in avisos:
            self._aviso_celular(a['texto'])
            self._aviso_importante('ofertas', a['texto'])      # 11-11: Discord si el PC está sin uso
        if manual:
            return ' '.join([a['texto'] for a in avisos] + [self.vigilante.frase_lista()])
        self._avisos_precio.extend(a['texto'] for a in avisos)
        return ''

    # --- portapapeles
    def _portapapeles(self, t):
        if portapapeles is None:
            return False
        reciente = time.time() - self._t_portapapeles < 180
        r = portapapeles.entender(t, reciente)
        if not r:
            return False
        accion, idioma = r
        self.log('Portapapeles: %s %s' % (accion, idioma), 'g')
        if self._a_distancia():
            self.decir('El portapapeles es del PC: eso pídemelo desde el PC.')
            return True
        d = portapapeles.leer()
        if d['tipo'] != 'texto':
            self.decir(portapapeles.frase_sin_texto(d['tipo']))
            return True
        self._t_portapapeles = time.time()
        texto = d['texto']
        if accion == 'leer':
            self.log('Portapapeles: leo %d caracteres' % len(texto), 'g')
            self.decir(portapapeles.frase_leer(texto), recordar=False, traducir=False)
            return True
        pedido, cortado = portapapeles.pedido_para_claude(accion, texto, idioma)
        aviso = 'Déjame traducirlo.' if accion == 'traducir' else 'Déjame leerlo.'
        if cortado:
            aviso += ' Es largo: tomo solo el comienzo.'

        def trabajo():
            self.j.claude.preguntar(pedido, modelo='haiku', perfil='portapapeles')
        return self.j._leer_aparte(aviso, trabajo)

    # --- encargos de proyectos (04-11, encargos.py)
    def _ent(self):
        """encargos.Encargos (se crea una vez; en pruebas, archivos en tmp\\prueba_encargos, nunca memoria\\)."""
        o = getattr(self, '_encargos_obj', None)
        if o is None and encargos is not None:
            import os
            if getattr(self.J, 'EN_PRUEBA', False):
                c = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_encargos')
                o = encargos.Encargos(os.path.join(c, 'encargos.json'), os.path.join(c, 'encargos_documento.md'),
                                      os.path.join(c, 'encargos_avisos.json'))
            else:
                o = encargos.Encargos()
            self._encargos_obj = o
        return o

    def _encargos(self, t):
        if encargos is None or not self.cfg('encargos', True):
            return False
        r = encargos.entender(t)
        if not r:
            return False
        accion, dato = r
        self.log('Encargos: %s %s' % (accion, dato if isinstance(dato, str) else ''), 'g')
        obj = self._ent()
        if accion == 'enlace':
            if self._a_distancia():
                self.decir('El portapapeles es del PC: eso pídemelo desde el PC.')
                return True
            texto = ''
            try:
                if portapapeles is not None:
                    p = portapapeles.leer()
                    texto = p.get('texto', '') if p.get('tipo') == 'texto' else ''
            except Exception:
                texto = ''
            doc = encargos.id_de_enlace(texto.strip()[:400])
            if not doc:
                self.decir('No veo copiado el enlace de un documento de Claude. En Claude de escritorio abre tu '
                           'documento de encargos, copia su enlace y me lo vuelves a pedir.')
                return True
            try:
                self.J.guardar_config(encargos_doc=doc)
            except Exception as e:
                self.log('Encargos: no pude guardar el enlace (%s)' % e, 'a')
            self.log('Encargos: enlace guardado (%s)' % doc, 'g')
            self.decir('Listo, guardé el enlace de tu documento de encargos. Lo leo ahora.')
            return self._actualizar_encargos(avisar=False)
        if accion == 'actualizar':
            return self._actualizar_encargos()
        if accion == 'carpeta':
            return self._abrir_carpeta_proyectos()
        if accion == 'abrir':                    # 05-11 (dia_a_dia.py): "abre el TDR de Proyecto Alfa", "abre la carpeta de X"
            import dia_a_dia
            return dia_a_dia.abrir_pedido(self, dato)
        if accion == 'tdr':
            nombre, sec = obj.seccion_tdr(dato)
            if not nombre:
                self.decir(sec)
                return True
            pedido = encargos.pedido_tdr(nombre, sec, dato.get('pregunta') or t)

            def trabajo():
                self.j.claude.preguntar(pedido, modelo='haiku', perfil='encargos_tdr')
            return self.j._leer_aparte('Déjame revisar el TDR de %s.' % nombre, trabajo)
        self.decir(obj.responder(accion, dato), recordar=False)
        return True

    # --- 04-11: cambios de fechas (encargos_cambios.py). Lo que dice el usuario MANDA; Claude nunca cambia sola una
    # fecha: las pistas del mensaje/Chat solo se preguntan.
    def _manual_ruta(self):
        o = self._ent()
        return getattr(o, 'manual', None) if o is not None else None

    def _encargos_cambios(self, t):
        if encargos_cambios is None or encargos is None or not self.cfg('encargos', True):
            return False
        r = encargos_cambios.entender(t)
        if not r:
            return False
        accion, dato = r
        obj = self._ent()
        if obj is None:
            return False
        ahora = dt.datetime.now()
        hoy = ahora.date()
        d = obj.datos(ahora)
        if accion == 'fuente':
            return self._fuente_encargo(obj, d, dato, hoy)
        self.log('Encargos (cambios): %s %s' % (accion, dato or ''), 'g')
        if not d:
            if accion == 'entregado' and celebrar is not None and self.cfg('celebrar', True):
                return self._celebrar_logro('')             # 11-11: sin lista de encargos, solo celebra
            self.decir('Todavía no tengo tus encargos: las armo sola cada mañana con tus TDR y cartas Gantt.')
            return True
        if accion == 'faltan':
            self.decir(encargos_cambios.frase_faltan(d, hoy), recordar=False)
            return True
        if accion == 'base':
            ps = encargos_cambios.proyectos_de(d)
            proy, _ = encargos_cambios.proyecto_en(dato['consulta'], ps)
            if not proy and len(ps) == 1:
                proy = ps[0]
            if not proy:
                self.decir('¿De qué proyecto? Dímelo así: la orden de compra de Proyecto Alfa fue el 20 de octubre.')
                return True
            self._aplicar_base(proy, dato['clase'], dato['nombre'], dato['fecha'], t, hoy)
            return True
        tipo = {'corregir': 'fecha', 'entregado': 'entregado', 'suspendido': 'suspendido'}[accion]
        res, x = encargos_cambios.resolver(dato['consulta'], d)
        fecha = dato.get('fecha')
        if res == 'nada':
            self.decir('No encontré "%s" entre tus encargos. Dímelo con el proyecto y el número, por ejemplo: '
                       'el avance 1 de Proyecto Alfa.' % encargos._limpiar_celda(dato['consulta'], 60))
            return True
        if res == 'proyecto':
            if tipo != 'suspendido':
                self.decir('¿Qué encargo de %s? Dímelo con el número, por ejemplo: el avance 1 de %s.' % (x, x))
                return True
            n_ent = len([e for e in (d.get('encargos') or []) + (d.get('por_confirmar') or [])
                         if encargos_cambios._del_proyecto(e, x)])
            self._pend_cambio('proyecto', {'tipo': tipo, 'fecha': None, 'dicho': t, 'i': 0,
                                           'cands': [{'proyecto': x, 'entregable': '', '_todo_proyecto': True}]})
            self.decir('¿Se suspendió todo el proyecto %s? Saco sus %d encargos.' % (x, n_ent))
            return True
        if res == 'dudas':
            self._pend_cambio('elegir', {'tipo': tipo, 'fecha': fecha, 'dicho': t, 'i': 0, 'cands': x})
            self.decir('¿Te refieres a %s?' % encargos_cambios.nombre_hablado(x[0]))
            return True
        if tipo == 'fecha' and not fecha:
            self._pend_cambio('fecha', {'tipo': tipo, 'fecha': None, 'dicho': t, 'i': 0, 'cands': [x]})
            self.decir('¿A qué fecha se cambió %s?' % encargos_cambios.nombre_hablado(x))
            return True
        self._hacer_cambio(x, tipo, fecha, t, hoy)
        return True

    # --- 11-11: Claude celebra tus logros (celebrar.py): confeti en la chibi + cara feliz + frase local (0 tokens)
    def _confeti(self, tamano='grande', motivo=''):
        f = getattr(self.J, 'celebrar_confeti', None)
        try:
            return bool(f(tamano, motivo)) if f else False
        except Exception:
            return False

    def _frase_celebrar(self):
        try:
            pj, est, idi = self.J.personaje_actual(), self.J.estilo_actual(), self.J.idioma_personaje()
        except Exception:
            pj, est, idi = 'claude', 'normal', 'es'
        return celebrar.frase(pj, est, idi)

    def _celebrar(self, t):
        if celebrar is None:
            return False
        r = celebrar.entender(t)
        if not r:
            return False
        if not self.cfg('celebrar', True):
            if r[0] == 'celebra':
                self.decir('Tengo las celebraciones apagadas. Se encienden en la configuración, en "celebrar".')
                return True
            return False
        self.log('Celebrar: %s %s' % (r[0], r[1] or ''), 'g')
        return self._celebrar_logro(r[1] or '', voz=r[0] == 'celebra')

    def _celebrar_logro(self, consulta, voz=False):
        """Confeti (si el tope lo deja) + felicitación. Si nombra UNA encargo conocida y pendiente, pregunta si la
 marca como entregada (sí/no, mismo camino que "¿Te refieres a X?" de encargos_cambios)."""
        self._confeti('grande', 'voz' if voz else 'logro')
        frase = self._frase_celebrar()
        item = None
        if consulta and encargos_cambios is not None and encargos is not None and self.cfg('encargos', True) \
                and encargos_cambios._CLAVE_RX.search(consulta):
            try:
                obj = self._ent()
                d = obj.datos() if obj is not None else None
                if d:
                    res, x = encargos_cambios.resolver(consulta, d)
                    if res == 'ok' and x.get('estado') != 'entregado':
                        item = x
            except Exception as e:
                self.log('Celebrar: no pude mirar las encargos (%s)' % str(e)[:100], 'a')
        if item is not None:
            self._pend_cambio('elegir', {'tipo': 'entregado', 'fecha': None, 'dicho': consulta, 'i': 0,
                                         'cands': [item], 'celebrar': True})
            self.decir(frase, recordar=False)             # (puede venir "japonés｜español": va sola)
            self.decir('¿Marco %s como entregado?' % encargos_cambios.nombre_hablado(item), recordar=False)
        else:
            self.decir(frase, recordar=False)
        return True

    # --- 12-11 (_antes_juegos_volviste): juegos con Claude (juegos_claude.py) y "¡Volviste!" (volviste.py), 0 tokens.
    # La chibi recibe la animación por EVENTO_VIVO "anim|..." (avatar3d\juegos_chibi.js).
    def _pj_est_idi(self):
        try:
            return self.J.personaje_actual(), self.J.estilo_actual(), self.J.idioma_personaje()
        except Exception:
            return 'claude', 'normal', 'es'

    def _anim_chibi(self, ev):
        if ev:
            try:
                self.J.EVENTO_VIVO.update(evento=ev, t_evento=time.time())
            except Exception:
                pass

    def _jm_decir(self, res):
        f, ev, sigue = res
        self._anim_chibi(ev)
        if sigue:          # una tupla nueva cada vez: la ventana sin nombre ("escuchar tras una pregunta") se abre
            self.j.pc_pendiente = ('juego_claude', self._jm.etapa, time.time())
        else:
            self._jm = None
        self.decir(f, recordar=False)
        return True

    def _juego_claude(self, t):
        """"Claude, juguemos piedra, papel o tijera" / "cachipún" / "juguemos a adivinar el número" / "juguemos algo".
 Apagado (config "juegos_claude" false) sigue a Claude como antes."""
        if juegos_claude is None or not self.cfg('juegos_claude', True):
            return False
        que = juegos_claude.entender(t)
        if not que:
            return False
        if que in ('cancion', 'trivia'):                  # 26-11: juegos de anime (juegos_anime.py)
            return self._ja_empezar(que, t)
        pj, est, idi = self._pj_est_idi()
        self._jm = juegos_claude.Partida(que, pj, est, idi, log=lambda s: self.log(s, 'g'))
        return self._jm_decir(self._jm.empezar())

    def _responder_juego_claude(self, texto):
        """La jugada, el número, "otra" o "ya no juguemos" (sin decir "Claude"). Otra orden = termina el juego y se
 atiende como siempre (False)."""
        self.j.pc_pendiente = None
        p = getattr(self, '_jm', None)
        if p is None or juegos_claude is None or p.vencida():
            self._jm = None
            return False
        if juegos_anime is not None and isinstance(p, juegos_anime.PartidaAnime):    # 26-11: juegos de anime
            return self._ja_responder(p, texto)
        r = juegos_claude.respuesta(texto, p.juego, p.etapa)
        if r is not None and r[0] == 'nuevo' and r[1] in ('cancion', 'trivia'):
            return self._ja_empezar(r[1], texto)
        res = p.responder(r) if r is not None else None
        if res is None:
            self.log('Juego con Claude: "%s" no es del juego (termina)' % str(texto)[:60], 'g')
            self._jm = None
            self._anim_chibi(juegos_claude.ANIM_FIN)
            return False
        return self._jm_decir(res)

    # --- 26-11 (_antes_juegos_anime): juegos de anime (juegos_anime.py, 0 tokens): "adivina el anime" (pone ~13 s de
    # un opening por la fila de la voz, sin ventanas) y "trivia de anime". Misma ventana sin nombre ('juego_claude').
    def _ja_empezar(self, que, t):
        if juegos_anime is None or not self.cfg('juegos_anime', True):
            return False
        pj, est, idi = self._pj_est_idi()
        archivo = None                                    # memoria\juegos_anime.json (las pruebas: tmp\, nunca el real)
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('juegos_anime_archivo_real', False):
            archivo = os.path.join(juegos_anime.BASE, 'tmp', 'prueba_juegos_anime', 'juegos_anime.json')
        self._jm = juegos_anime.PartidaAnime(que, pj, est, idi, nivel=juegos_anime.nivel(t), archivo=archivo,
                                             log=lambda s: self.log(s, 'g'))
        return self._ja_decir(self._jm.empezar())

    def _ja_responder(self, p, texto):
        que = juegos_claude.entender(texto)
        if que:                                           # otro juego (o el mismo de nuevo)
            return self._juego_claude(texto)
        r = juegos_anime.respuesta(texto, p.juego, p.etapa)
        res = p.responder(r) if r is not None else None
        if res is None:
            self.log('Juego de anime: "%s" no es del juego (termina)' % str(texto)[:60], 'g')
            p.gen += 1
            self._jm = None
            self._anim_chibi(juegos_claude.ANIM_FIN)
            return False
        return self._ja_decir(res)

    def _ja_decir(self, res):
        p = getattr(self, '_jm', None)
        f, ev, sigue = res
        self._anim_chibi(ev)
        if not sigue:
            self._jm = None
        elif p is not None and p.etapa != 'preparando':   # bajando/sonando el pedazo: aún no escucha
            self.j.pc_pendiente = ('juego_claude', p.etapa, time.time())
        self.decir(f, recordar=False)
        if sigue and p is not None and getattr(p, 'clip_pedido', None) is not None:
            op, gen = p.clip_pedido, p.gen
            p.clip_pedido = None
            if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('juegos_anime_clip_en_prueba', False):
                self.log('Juego de anime: (prueba) no bajo ni pongo el pedazo de %s' % op['id'], 'g')
            else:
                threading.Thread(target=self._ja_clip, args=(p, op, gen), name='juego_anime_clip', daemon=True).start()
        return True

    def _ja_clip(self, p, op, gen):
        """Hilo: baja/recorta el pedazo (la 1.ª vez), espera que Claude termine de hablar, lo pone por la fila de la voz
 (pygame: sin ventanas; mientras suena no se abre el micrófono) y al terminar pregunta "¿De qué anime es?"."""
        def vigente():
            return getattr(self, '_jm', None) is p and p.gen == gen
        try:
            ruta = juegos_anime.preparar_clip(op, log=lambda s: self.log(s, 'g'))
            if not vigente():
                return
            if not ruta:
                self._ja_decir(p.sin_clip())
                return
            voz = self.j.voz
            t = time.time()
            while voz.pendientes > 0 and time.time() - t < 30:
                time.sleep(0.1)
            if not vigente():
                return
            self._anim_chibi(juegos_claude.anim(('juegos/preparando', juegos_anime.CLIP_S + 1)))
            with voz.lock:
                voz.pendientes += 1
                gen_voz = voz.generacion
            voz.audios.put((gen_voz, ruta, False))
            t = time.time()
            time.sleep(0.3)
            while voz.pendientes > 0 and time.time() - t < juegos_anime.CLIP_S + 20:
                time.sleep(0.1)
            if voz.generacion != gen_voz and vigente():   # "para" / "detente" mientras sonaba: fin del juego
                self.log('Juego de anime: cortado mientras sonaba el pedazo (termina)', 'g')
                self._jm = None
                self._anim_chibi(juegos_claude.ANIM_FIN)
                return
            if vigente():
                self._ja_decir(p.clip_sonado())
        except Exception as e:
            self.log('Juego de anime: %s' % str(e)[:150], 'r')

    def _vuelta_volviste(self, ahora):
        """Cada 2 s: ¿volviste al PC (desbloqueo o tras volviste_min sin uso)? Solo lee Windows."""
        if volviste is None or ahora < getattr(self, '_prox_volviste', 0.0):
            return
        self._prox_volviste = ahora + 2.0
        if not self.cfg('volviste', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('volviste_en_prueba', False):
            return
        o = getattr(self, '_volviste_obj', None)
        if o is None:
            o = self._volviste_obj = volviste.Volviste(cfg=self.cfg, log=lambda s: self.log(s, 'g'))
        aus = o.tick(ahora, bool(volviste.bloqueado()), volviste.inactivo_s())
        if aus is not None:
            self._volviste_saludar(o, aus, ahora)

    def _volviste_saludar(self, o, aus, ahora):
        import datetime as _dt
        hora = _dt.datetime.fromtimestamp(ahora).hour
        motivo = ''
        try:
            ocupada = bool(self.j._ocupado_para_cuidados())
        except Exception:
            ocupada = False
        try:
            reunion = bool(self.j._en_reunion())
        except Exception:
            reunion = False
        if self._en_juego():
            motivo = 'jugando'
        elif self._transmitiendo():
            motivo = 'transmitiendo'
        elif reunion:
            motivo = 'en reunión'
        elif self._durmiendo() and volviste.es_noche(hora, self.cfg):
            motivo = 'dormida de noche'
        elif self.concentrado():
            motivo = 'modo concentración'
        elif self.j.pc_pendiente is not None or ocupada:
            motivo = 'ocupada'
        if not motivo and camara is not None and hasattr(camara, 'volviste_freno'):
            try:                                   # 02-12 (cámara viva): la cámara te vio = no te fuiste
                motivo = camara.volviste_freno(aus, ahora)
            except Exception:
                motivo = ''
        if motivo:
            self.log('¡Volviste!: no saludo (%s; %d min fuera)' % (motivo, aus / 60), 'g')
            return False
        if self._durmiendo():
            try:
                self.J.salir_espera('volviste')
            except Exception:
                pass
        o.saludado(ahora)
        pj, est, idi = self._pj_est_idi()
        mom = volviste.momento(aus, hora)
        self._anim_chibi(volviste.animacion(aus, hora))
        self.log('¡Volviste!: saludo (%d min fuera, %s)' % (aus / 60, mom), 'g')
        self.decir(volviste.frase(mom, pj, est, idi), recordar=False)
        return True

    def _pend_cambio(self, etapa, datos):
        self._cambio_pend = datos
        self.j.pc_pendiente = ('encargos', etapa, time.time())

    def _hacer_cambio(self, item, tipo, fecha, dicho, hoy):
        """Guarda la corrección (manda sobre TDR/Gantt) y lo confirma en una frase corta."""
        obj = self._ent()
        ruta = self._manual_ruta()
        nombre = encargos_cambios.nombre_hablado(item)
        if tipo == 'fecha' and not item.get('_sin_fecha') and item.get('fecha') == fecha:
            tipo = 'confirmada'
        encargos_cambios.anotar_correccion(ruta, item, tipo, fecha, dicho)
        self.log('Encargos (cambios): %s %s de %s %s (dicho por el usuario)' % (
            tipo, item.get('entregable'), item.get('proyecto'), fecha or ''), 'g')
        if tipo == 'fecha':
            frase = 'Listo, %s: %s.' % (nombre, encargos_cambios.fecha_larga(dt.date.fromisoformat(fecha), hoy))
        elif tipo == 'confirmada':
            frase = 'Listo, %s queda confirmado: %s.' % (
                nombre, encargos_cambios.fecha_larga(dt.date.fromisoformat(fecha), hoy))
        elif tipo == 'entregado':
            frase = 'Listo, marqué %s como entregado.' % nombre
        elif item.get('_todo_proyecto'):
            frase = 'Listo, saqué las encargos de %s: se suspendió.' % item.get('proyecto')
        else:
            frase = 'Listo, saqué %s de tus encargos.' % nombre
        try:
            d2 = obj.datos() or {}
            nuevo = next((e for e in d2.get('encargos') or [] if e.get('proyecto') == item.get('proyecto') and
                          e.get('entregable') == item.get('entregable')), None)
            if nuevo:
                obj.recordar_ultima(nuevo)
        except Exception:
            pass
        self.decir(frase, recordar=False)
        if tipo == 'entregado' and celebrar is not None and self._confeti('grande', 'encargo'):
            self.decir(self._frase_celebrar(), recordar=False)      # 11-11 (celebrar.py): confeti + felicitación

    def _aplicar_base(self, proy, clase, nombre, fecha, dicho, hoy):
        obj = self._ent()
        encargos_cambios.anotar_base(self._manual_ruta(), proy, clase, nombre, fecha, dicho)
        self.log('Encargos (cambios): %s de %s = %s (dicho por el usuario)' % (clase, proy, fecha), 'g')
        f = dt.date.fromisoformat(fecha)
        frase = 'Listo, %s de %s: %s.' % (nombre, proy, encargos_cambios.fecha_corta(f, hoy))
        d2 = obj.datos() or {}
        calc = [e for e in d2.get('encargos') or [] if (e.get('base_manual') or {}).get('clase') == clase and
                encargos_cambios._del_proyecto(e, proy)]
        if calc:
            pend = [e for e in calc if e.get('estado') == 'pendiente'] or calc
            frase += ' Con eso calculé %d fecha%s; la primera, %s.' % (
                len(calc), '' if len(calc) == 1 else 's', encargos.item_hablado(pend[0], hoy))
            obj.recordar_ultima(pend[0])
        else:
            frase += ' No tengo plazos de ese proyecto que dependan de esa fecha.'
        self.decir(frase, recordar=False)

    def _fuente_encargo(self, obj, d, dato, hoy):
        """"¿De dónde sacaste esa fecha?": SOLO cuando se pide. Sobre la encargo nombrada o la última dicha (≤ 3 min);
 sin ninguna de las dos = no es de aquí (False)."""
        if not d:
            if dato.get('consulta') and encargos_cambios._CLAVE_RX.search(dato['consulta']):
                self.decir('Todavía no tengo tus encargos: las armo sola cada mañana con tus TDR y cartas Gantt.')
                return True
            return False
        e = None
        if dato.get('consulta'):
            res, x = encargos_cambios.resolver(dato['consulta'], d, con_suspendidas=True)
            e = x if res == 'ok' else (x[0] if res == 'dudas' else None)
        if e is None:
            ult = getattr(obj, 'ultima', None)
            if not ult or time.time() - ult[1] > encargos_cambios.SEGUNDOS_ULTIMA:
                if dato.get('consulta') and encargos_cambios._CLAVE_RX.search(dato['consulta']):
                    self.decir('No encontré esa encargo.')
                    return True
                return False
            u = ult[0]
            e = next((x for x in d.get('encargos') or [] if x.get('proyecto') == u.get('proyecto') and
                      x.get('entregable') == u.get('entregable')), u)
        self.log('Encargos (cambios): fuente de %s' % e.get('entregable'), 'g')
        self.decir(encargos_cambios.frase_fuente(e, hoy), recordar=False)
        return True

    def _responder_cambio(self, texto):
        """Respuestas a "¿Te refieres a X?", "¿A qué fecha?", "¿Se suspendió todo X?" y a las pistas del mensaje."""
        pend = self.j.pc_pendiente
        etapa = pend[1] if len(pend) > 1 else ''
        d = getattr(self, '_cambio_pend', None) or {}
        if time.time() - pend[2] > 90 or not d:
            self.j.pc_pendiente = None
            return False
        hoy = dt.date.today()
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        es_pista = etapa in ('pista', 'pista_fecha')
        sentido = 'pasado' if es_pista and d.get('pista', {}).get('tipo') == 'base' else 'futuro'
        fechas, _ = encargos_cambios.buscar_fechas(texto, hoy, sentido=sentido)
        fecha = fechas[-1][0].isoformat() if fechas else None
        es_si = si_no.si(n, r'si|sip|dale|esa|ese|eso|exacto|correcto|claro|obvio|de una|cambio|se cambio|paso',
                         corto=r'ya|ok|okey|bueno', max_palabras=6)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|esa no|ese no|otra|otro|nada|sigue igual|no cambio|'
                                          r'cancela|dejalo', max_palabras=6)
        self.j.pc_pendiente = None
        if es_pista:
            return self._responder_pista(d, etapa, fecha, es_si, es_no, texto, hoy)
        cands, i = d.get('cands') or [], d.get('i', 0)
        if etapa == 'elegir':
            if es_no and not fecha:
                d['i'] = i + 1
                if d['i'] < len(cands):
                    self._pend_cambio('elegir', d)
                    self.decir('¿Entonces %s?' % encargos_cambios.nombre_hablado(cands[d['i']]))
                elif d.get('celebrar'):              # 11-11: "¿La marco como entregada?" tras "terminé X": no
                    self._cambio_pend = None
                    self.decir('Ok, no la marco.')
                else:
                    self._cambio_pend = None
                    self.decir('Ok, no cambio nada. Dímelo con el proyecto y el número, por ejemplo: el avance 1 de '
                               'Proyecto Alfa.')
                return True
            if es_si or (fecha and not es_no):
                item = cands[i]
                f = fecha or d.get('fecha')
                if d['tipo'] == 'fecha' and not f:
                    d['cands'], d['i'] = [item], 0
                    self._pend_cambio('fecha', d)
                    self.decir('¿A qué fecha se cambió %s?' % encargos_cambios.nombre_hablado(item))
                    return True
                self._cambio_pend = None
                self._hacer_cambio(item, d['tipo'], f, d.get('dicho', ''), hoy)
                return True
            self._cambio_pend = None
            return False
        if etapa == 'fecha':
            self._cambio_pend = None
            if fecha and not es_no:
                self._hacer_cambio(cands[0], 'fecha', fecha, d.get('dicho', ''), hoy)
                return True
            if es_no:
                self.decir('Ok, no cambio nada.')
                return True
            return False
        if etapa == 'proyecto':
            self._cambio_pend = None
            if es_si:
                self._hacer_cambio(cands[0], 'suspendido', None, d.get('dicho', ''), hoy)
                return True
            if es_no:
                self.decir('Ok, no saco nada.')
                return True
            return False
        self._cambio_pend = None
        return False

    def _responder_pista(self, d, etapa, fecha, es_si, es_no, texto, hoy):
        p = d.get('pista') or {}
        ruta = self._manual_ruta()
        dicho = 'respuesta a una pista del %s: %s' % (p.get('origen', 'mensaje'), str(texto)[:120])
        if es_no and not fecha:
            encargos_cambios.marcar_pista(ruta, p.get('id'), 'descartada')
            self._cambio_pend = None
            self.decir('Ok, lo dejo como está.')
            return True
        f = fecha if (fecha and not es_no) else (p.get('fecha_sugerida') if es_si and etapa == 'pista' else None)
        if not f and (es_si or etapa == 'pista_fecha') and not es_no:
            if p.get('tipo') == 'cambio' and not p.get('entregable'):
                encargos_cambios.marcar_pista(ruta, p.get('id'), 'respondida')
                self._cambio_pend = None
                self.decir('Dime cuál y a qué fecha, así: el avance 1 de %s pasó al 13 de noviembre.' % p['proyecto'])
                return True
            if etapa == 'pista':
                self._pend_cambio('pista_fecha', d)
                self.decir('¿A qué fecha?')
                return True
            self._cambio_pend = None
            return False
        if not f:
            self._cambio_pend = None
            return False                         # no respondió: la pista queda preguntada (no se repite)
        self._cambio_pend = None
        encargos_cambios.marcar_pista(ruta, p.get('id'), 'aplicada')
        if p.get('tipo') == 'base':
            self._aplicar_base(p['proyecto'], p.get('clase') or 'oc', p.get('nombre') or 'la orden de compra', f,
                               dicho, hoy)
            return True
        if not p.get('entregable'):
            self.decir('Dime cuál encargo cambió, así: el avance 1 de %s pasó al %s.' % (
                p['proyecto'], encargos_cambios.fecha_corta(dt.date.fromisoformat(f), hoy)))
            return True
        obj = self._ent()
        dd = obj.datos() or {}
        item = next((e for e in list(dd.get('encargos') or []) + [dict(x, _sin_fecha=True) for x in
                                                                    dd.get('por_confirmar') or []]
                     if e.get('proyecto') == p['proyecto'] and e.get('entregable') == p['entregable']),
                    {'proyecto': p['proyecto'], 'entregable': p['entregable']})
        self._hacer_cambio(item, 'fecha', f, dicho, hoy)
        return True

    def _buscar_pistas(self):
        """Tras la revisión: mensajes/mensajes recientes que hablan de prórrogas, nuevas fechas u órdenes de compra ->
 pistas (preguntas). Nunca cambia fechas. Solo con mensaje o Chat conectados (o en pruebas, con el gancho)."""
        if encargos_cambios is None:
            return []
        buscar = getattr(self, '_encargos_buscar_cambios', None)
        if buscar is None:
            if getattr(self.J, 'EN_PRUEBA', False) or not (self.cfg('encargos_mensajes', False) or
                                                           self.cfg('encargos_chat', False) or
                                                           self.cfg('encargos_chat_conector', True)):   # 05-11
                return []
            try:
                import encargos_fuentes
            except Exception:
                return []

            def buscar():
                return encargos_fuentes.buscar_cambios(self.log, dict(
                    encargos_mensajes=self.cfg('encargos_mensajes', False), encargos_chat=self.cfg('encargos_chat', False),
                    encargos_chat_conector=self.cfg('encargos_chat_conector', True)))
        haiku = getattr(self, '_encargos_haiku', None)
        if haiku is None and self.cfg('encargos_pistas_haiku', True) and not getattr(self.J, 'EN_PRUEBA', False):
            claude = getattr(self.j, 'claude', None)
            exe = getattr(claude, 'claude', None) or 'claude'

            def haiku(frag):
                return encargos_cambios.pedir_fecha_haiku(exe, frag)
        try:
            mensajes = buscar() or []
            obj = self._ent()
            nuevas = encargos_cambios.registrar_pistas(self._manual_ruta(), mensajes, obj.datos() or {}, haiku=haiku,
                                                       haiku_max=int(self.cfg('encargos_pistas_haiku_dia', 3) or 0),
                                                       log=self.log)
        except Exception as e:
            self.log('Encargos (cambios): no pude revisar el mensaje/Chat (%s)' % str(e)[:120], 'a')
            return []
        if nuevas:
            self.log('Encargos (cambios): %d pista%s de cambio de fecha (las pregunto, no cambio nada)' % (
                len(nuevas), '' if len(nuevas) == 1 else 's'), 'g')
        return nuevas

    def _preguntar_pista(self, ahora):
        """Una pista por vez, solo con Claude libre, de 8 a 22 h, tras la revisión del día; máx. encargos_pistas_dia."""
        if encargos_cambios is None or ahora < getattr(self, '_prox_pista', 0.0):
            return
        self._prox_pista = ahora + 60
        ahora_dt = dt.datetime.fromtimestamp(ahora)
        if not 8 <= ahora_dt.hour < 22 or self.j.pc_pendiente or getattr(self, '_avisos_encargos', None):
            return
        if self._espera_revision_diaria(ahora) or not self._libre():
            return
        ruta = self._manual_ruta()
        if not ruta or encargos_cambios.pistas_preguntadas_hoy(ruta, ahora_dt.date()) >= int(
                self.cfg('encargos_pistas_dia', encargos_cambios.PISTAS_DIA) or 0):
            return
        p = encargos_cambios.proxima_pista(ruta)
        if not p:
            return
        encargos_cambios.marcar_pista(ruta, p['id'], 'preguntada', ahora_dt)
        self._pend_cambio('pista', {'pista': p, 'tipo': 'fecha', 'cands': [], 'i': 0})
        frase = encargos_cambios.pregunta_pista(p, ahora_dt.date())
        self.log('Encargos (cambios): pregunto "%s"' % frase, 'g')
        self.decir(frase)

    # --- 04-11 noche: encargos automáticas (encargos_auto.py: proyectos\ + revisión diaria a las 8)
    def _rutas_encargos(self):
        """Rutas de encargos_auto. En pruebas: todo en tmp\\prueba_encargos (nunca memoria\\ ni proyectos\\ reales)."""
        if not getattr(self.J, 'EN_PRUEBA', False):
            return {}
        import os
        c = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_encargos')
        return {'fuentes': os.path.join(c, 'encargos_fuentes.json'), 'encargos': os.path.join(c, 'encargos.json'),
                'documento': os.path.join(c, 'encargos_documento.md'), 'compilado': os.path.join(c, 'compilado.md'),
                'doc_json': os.path.join(c, 'encargos_doc.json'), 'proyectos': os.path.join(c, 'proyectos'),
                'descargas': os.path.join(c, 'descargas')}

    def _auto_activo(self):
        if encargos_auto is None or not self.cfg('encargos', True) or not self.cfg('encargos_auto', True):
            return False
        # en pruebas solo si la prueba lo pide (así prueba_choques & co. nunca recorren carpetas reales)
        return not getattr(self.J, 'EN_PRUEBA', False) or bool(self.cfg('encargos_auto_en_prueba', False))

    def _leer_doc_escritorio(self):
        """Fuente EXTRA opcional: si hay "encargos_doc", lee el documento de Claude de escritorio y guarda lo validado
 en encargos_doc.json (lo mezcla encargos_auto). Sin enlace = nada (no se pide nada al usuario)."""
        doc = encargos.id_de_enlace(str(self.cfg('encargos_doc', '') or ''))
        claude = getattr(self.j, 'claude', None)
        if not doc or claude is None or not hasattr(claude, 'leer_doc_encargos'):
            return None
        try:
            if claude.ocupado():
                return None
            md, motivo = claude.leer_doc_encargos(doc)
        except Exception as e:
            md, motivo = '', str(e)[:120]
        if not md:
            self.log('Encargos: no pude leer el documento de escritorio (%s); sigo sin él' % motivo, 'a')
            return None
        r = encargos.leer_documento(md)
        if not r.get('tiene_tabla'):
            return None
        try:
            import json as _json
            ruta = dict(encargos_auto.RUTAS, **self._rutas_encargos())['doc_json']
            encargos_auto._escribir(ruta, _json.dumps(r, ensure_ascii=False, indent=1))
        except Exception as e:
            self.log('Encargos: no pude guardar el documento de escritorio (%s)' % e, 'a')
        return r

    def _revision_encargos(self, diaria=False):
        """Una revisión completa (en el hilo que la llama). Devuelve el resumen de encargos_auto.revisar o None."""
        claude = getattr(self.j, 'claude', None)
        exe = getattr(claude, 'claude', None) or 'claude'
        doc = self._leer_doc_escritorio()
        try:
            res = encargos_auto.revisar(self.cfg, exe, log=self.log, llamar=getattr(self, '_encargos_llamar', None),
                                        rutas=self._rutas_encargos(), doc=doc, diaria=diaria,
                                        copiar=getattr(self, '_encargos_copiar', None))
        except Exception as e:
            self.log('Encargos auto: la revisión falló (%s)' % str(e)[:150], 'r')
            return None
        self._buscar_pistas()                  # 04-11: mensajes/Chat que hablan de nuevas fechas = solo preguntas
        return res

    def _actualizar_encargos(self, avisar=True):
        """"Actualiza mis encargos": revisión YA (junta archivos nuevos, lee lo nuevo con Claude, rearma)."""
        if not self._auto_activo():                        # (en pruebas sin "encargos_auto_en_prueba": nunca)
            self.decir('No puedo revisar tus TDR ahora.')
            return True
        if getattr(self, '_revisando_encargos', False):
            self.decir('Ya estoy revisando tus TDR y cartas Gantt; te aviso al terminar.')
            return True
        self._revisando_encargos = True

        def hacer():
            try:
                if avisar:
                    self.decir('Déjame revisar tus TDR y cartas Gantt, demora un poco.')
                res = self._revision_encargos(diaria=False)
                if res is None:
                    self.decir('No pude revisar tus encargos; quedó anotado en el registro.')
                    return
                frase = encargos_auto.frase_resultado(res, forzado=True)
                if res.get('sin_clasificar'):
                    frase += ' Hay %d archivo%s que no supe de qué proyecto son: quedaron en "sin clasificar".' % (
                        len(res['sin_clasificar']), '' if len(res['sin_clasificar']) == 1 else 's')
                self.decir(frase, recordar=False)
            finally:
                self._revisando_encargos = False
        threading.Thread(target=hacer, daemon=True, name='encargos').start()
        return True

    def _abrir_carpeta_proyectos(self):
        import os
        if self._a_distancia():
            self.decir('La carpeta está en el PC: eso pídemelo desde el PC.')
            return True
        try:
            pc = getattr(self.J, 'pc', None)
            if pc is not None and pc.en_transmision():
                self.decir('Estás transmitiendo: no abro la carpeta en la pantalla principal.')
                return True
        except Exception:
            pass
        ruta = dict(encargos_auto.RUTAS if encargos_auto else {}, **self._rutas_encargos()).get('proyectos')
        if not ruta:
            return False
        try:
            os.makedirs(ruta, exist_ok=True)
            if getattr(self.J, 'EN_PRUEBA', False):
                self.log('Encargos: (prueba) abriría %s' % ruta, 'g')
            else:
                os.startfile(ruta)
        except Exception as e:
            self.log('Encargos: no pude abrir la carpeta (%s)' % e, 'a')
            self.decir('No pude abrir la carpeta de proyectos.')
            return True
        self.decir('Listo, abrí la carpeta de proyectos.', recordar=False)
        return True

    def _vuelta_encargos_auto(self, ahora):
        """Revisión automática UNA vez al día (encargos_hora_revision, 08:00; si el PC estaba apagado, la primera vez
 que Claude esté libre ese día después de esa hora) en un hilo; al terminar, UN aviso corto con lo que vence
 (voz si está libre + celular)."""
        if not self._auto_activo() or getattr(self, '_revisando_encargos', False):
            return
        if ahora < getattr(self, '_prox_ent_auto', 0.0):
            return
        self._prox_ent_auto = ahora + 30
        if ahora - self._inicio < 60:                      # que Claudia termine de arrancar
            return
        hora = self.cfg('encargos_hora_revision', encargos_auto.HORA_REVISION)
        if not encargos_auto.toca_revisar(hora, rutas=dict(encargos_auto.RUTAS, **self._rutas_encargos()),
                                          ahora=dt.datetime.fromtimestamp(ahora)):
            return
        if not self._libre():
            return
        self._revisando_encargos = True

        def hacer():
            try:
                res = self._revision_encargos(diaria=True)
                self._despues_revision_diaria(res)
            finally:
                self._revisando_encargos = False
        threading.Thread(target=hacer, daemon=True, name='encargos_auto').start()

    def _espera_revision_diaria(self, ahora):
        """True = los avisos sueltos esperan: la revisión automática de hoy todavía no se hace (su aviso diario los
 junta). Tras reiniciar Claudia el mismo día vale lo anotado en encargos_fuentes.json."""
        if not self._auto_activo():
            return False
        hoy = dt.date.fromtimestamp(ahora)
        if getattr(self, '_encargos_dia_hecho', None) == hoy:
            return False
        f = encargos_auto.cargar_fuentes(dict(encargos_auto.RUTAS, **self._rutas_encargos()))
        if f.get('ultima_revision_dia') == hoy.isoformat():
            self._encargos_dia_hecho = hoy
            return False
        return True

    def _despues_revision_diaria(self, res, ahora=None):
        """Lo nuevo encontrado + lo que vence (sin repetir lo ya dicho hoy en "buenos días"): una sola frase."""
        ahora_dt = ahora or dt.datetime.now()
        if self._sin_pega('encargos', ahora_dt):           # 21-11: finde sin pega: revisó igual, pero no avisa;
            self._encargos_dia_hecho = ahora_dt.date()      # nada se marca como dicho (el lunes sale solo)
            return ''
        finde_solo = self._sin_pega('otros', ahora_dt)     # 21-11: finde con encargo el lunes = solo las encargos
        partes = []
        if res and not finde_solo:
            nuevo = encargos_auto.frase_resultado(res, ahora_dt)
            if nuevo:
                partes.append(nuevo)
            if res.get('sin_clasificar'):
                partes.append('Hay %d archivo%s en "sin clasificar": no supe de qué proyecto son.' % (
                    len(res['sin_clasificar']), '' if len(res['sin_clasificar']) == 1 else 's'))
        obj = self._ent()
        hay_encargos = False                            # 14-11: con encargos próximas (avisos 7/3/1) el celular suena
        if obj is not None:
            texto, claves = self._resumen_encargos(obj, ahora_dt)       # 05-11: dia_a_dia.resumen
            hay_encargos = bool(texto and claves)
            if claves:
                obj.marcar(claves, ahora_dt)
            if texto:
                partes.append(texto)
            # 04-11: "Ojo: tengo N fechas por confirmar..." al FINAL del aviso diario (nunca un aviso aparte), máx.
            # 1 vez cada encargos_recordar_confirmar_dias (3)
            if partes and encargos_cambios is not None and not finde_solo:
                try:
                    ruta = self._manual_ruta()
                    extra = encargos_cambios.frase_recordar(
                        obj.datos(ahora_dt), encargos_cambios.cargar(ruta), ahora_dt.date(),
                        self.cfg('encargos_recordar_confirmar_dias', encargos_cambios.RECORDAR_DIAS))
                    if extra:
                        partes.append(extra)
                        encargos_cambios.marcar_recordado(ruta, ahora_dt.date())
                except Exception as e:
                    self.log('Encargos (cambios): %s' % str(e)[:120], 'a')
        self._encargos_dia_hecho = ahora_dt.date()
        if ahora is None and not finde_solo:            # 05-11: pendientes de Chat nuevos, dentro del mismo aviso
            chat = self._frase_chat_manana()
            if chat:
                partes.append(chat)
            if pendientes_info is not None:             # 19-11: "Ana mandó algo sobre Proyecto Alfa por Chat, ¿lo doy
                try:                                    # por recibido?" (con lo que Chat acaba de leer)
                    sug = pendientes_info.frase_sugerencia(self)
                    if sug:
                        partes.append(sug)
                except Exception as e:
                    self.log('Pendientes de información: %s' % str(e)[:100], 'a')
            tarea = self._frase_primera_tarea()        # 12-11: "primera tarea" dicha en el cierre del día
            if tarea:
                partes.append(tarea if partes else tarea.replace('Y lo que', 'Lo que', 1))
        if not partes:
            return ''
        frase = ' '.join(partes)
        self.log('Encargos: aviso diario "%s"' % frase[:160], 'g')
        self._aviso_celular(frase, importante=hay_encargos)
        self._aviso_importante('encargos', frase)          # 11-11: Discord si el PC está sin uso
        if not hasattr(self, '_avisos_encargos'):
            self._avisos_encargos, self._prox_encargos = [], 0.0
        self._avisos_encargos.append((frase, ahora_dt.date()))
        return frase

    def _vuelta_encargos(self, ahora):
        """Cada minuto: avisos de encargos (2 días antes y el mismo día, 1 vez por encargo y tipo). Celular enseguida,
 voz cuando Claude esté libre (sin juego, despierta, sin modo concentración); lo no dicho se olvida al otro día."""
        if encargos is None or not self.cfg('encargos', True):
            return
        if not hasattr(self, '_avisos_encargos'):
            self._avisos_encargos, self._prox_encargos = [], 0.0
        try:
            self._vuelta_encargos_auto(ahora)              # 04-11 noche: revisión diaria a las 8 + aviso diario
        except Exception as e:
            self.log('Encargos auto: %s' % str(e)[:120], 'a')
        # con la revisión automática, los avisos sueltos esperan a que hoy ya se haya hecho (van juntos en el aviso
        # diario; después, solo lo que aparezca nuevo durante el día)
        finde = self._sin_pega('encargos', ahora)          # 21-11: finde sin pega (sin encargo el lunes): nada se
        if finde:                                           # marca, así el lunes los avisos salen igual
            self._avisos_encargos = []
        if ahora >= self._prox_encargos and not finde and not self._espera_revision_diaria(ahora):
            self._prox_encargos = ahora + 60
            obj = self._ent()
            if obj is not None:
                dias = int(self.cfg('encargos_aviso_dias', 2) or 2)
                ahora_dt = dt.datetime.fromtimestamp(ahora)
                for texto, claves in obj.avisos_pendientes(ahora_dt, dias=dias):
                    obj.marcar(claves, ahora_dt)
                    self.log('Encargos: aviso "%s"' % texto[:120], 'g')
                    self._aviso_celular(texto, importante=True)   # 14-11: encargo próxima = suena
                    self._aviso_importante('encargos', texto)      # 11-11: Discord si el PC está sin uso
                    self._avisos_encargos.append((texto, ahora_dt.date()))
        hoy = dt.date.fromtimestamp(ahora)
        self._avisos_encargos = [a for a in self._avisos_encargos if a[1] == hoy]
        if self._avisos_encargos and self._callate_reciente():
            # 03-12 (_antes_callate): tras "cállate" (03-12 10:12 el aviso diario salió 6 s después) lo que llega en
            # ese rato no suena: ya quedó en el historial y el celular (_aviso_celular)
            for a in self._avisos_encargos:
                self.log('Cállate: no digo el aviso de encargos (me callaste hace poco): %s' % str(a[0])[:80], 'g')
            self._avisos_encargos = []
        if self._avisos_encargos and self._libre():
            dicho = self._avisos_encargos.pop(0)[0]
            self.decir(dicho, recordar=False)
            self._pinfo_tras_decir(dicho)              # 19-11: pregunta de pendientes_info -> sí/no pendiente
        try:
            if not self._sin_pega('pistas', ahora):    # 21-11: el finde no pregunta pistas de cambio de fecha
                self._preguntar_pista(ahora)          # 04-11: "Vi un mensaje de X que habla de una nueva fecha..."
        except Exception as e:
            self.log('Encargos (cambios): %s' % str(e)[:120], 'a')

    def _resumen_encargos(self, obj, ahora, rutina=False):
        """05-11 (dia_a_dia.py): UNA intervención de la mañana (lunes = semana por proyecto; cada día hoy/mañana/esta
 semana; jueves y viernes = lunes y martes que vienen; avisos 7/3/1 días sin repetir). Config
 "encargos_resumen_dia" false = lo de antes (frase_rutina / aviso_diario)."""
        dias = int(self.cfg('encargos_aviso_dias', 2) or 2)
        if self.cfg('encargos_resumen_dia', True):
            try:
                import dia_a_dia
                sf = self._frase_semaforo if (semaforo is not None and self.cfg('semaforo_proyectos', True)) else None
                extras = not self._sin_pega('otros', ahora)  # 21-11: finde con encargo el lunes = solo encargos
                if not extras:
                    sf = None
                return dia_a_dia.resumen(obj, ahora, dias=dias, feriados=self.cfg('feriados_extra', []) or [],
                                         semaforo_f=sf,           # 06-11: semáforo de proyectos (semaforo.py)
                                         extras=extras)
            except Exception as e:
                self.log('Encargos: resumen del día (%s)' % str(e)[:120], 'a')
        return obj.frase_rutina(ahora, dias=dias) if rutina else obj.aviso_diario(ahora, dias=dias)

    def _frase_encargos_rutina(self):
        if encargos is None or not self.cfg('encargos', True):
            return ''
        if self._sin_pega('encargos'):                     # 21-11: "buenos días" del finde sin pega
            return ''
        try:
            obj = self._ent()
            frase, claves = self._resumen_encargos(obj, None, rutina=True)      # 05-11: dia_a_dia.resumen
            if self._sin_pega('otros'):                    # 21-11: finde con encargo el lunes: sin "primera tarea"
                if claves:
                    obj.marcar(claves)
                return frase
            if claves:
                obj.marcar(claves)                         # ya lo dijo: el aviso suelto no se repite
            tarea = self._frase_primera_tarea()            # 12-11: "primera tarea" dicha en el cierre del día
            if tarea:
                frase = (frase + ' ' + tarea) if frase else tarea.replace('Y lo que', 'Lo que', 1)
            return frase
        except Exception as e:
            self.log('Rutina: encargos (%s)' % str(e)[:80], 'a')
            return ''

    # --- rutina
    def _rutina(self, t):
        if rutina is None or not self.cfg('rutina', True):
            return False
        cual = rutina.entender(t)
        if not cual:
            return False
        self.log('Rutina: %s' % cual, 'g')
        if cual == 'resumen':                              # 26-11: "resumen del día" / "¿qué tengo hoy?"
            threading.Thread(target=self._rutina_manana, kwargs={'modo': 'resumen'}, daemon=True,
                             name='rutina').start()
            return True
        threading.Thread(target=self._rutina_manana if cual == 'manana' else self._rutina_noche, daemon=True,
                         name='rutina').start()
        return True

    def _recordatorios(self):
        pc = getattr(self.J, 'pc', None)
        try:
            return pc._leer_recordatorios() if pc is not None else []
        except Exception:
            return []

    def _algo_suena(self):
        pc = getattr(self.J, 'pc', None)
        try:
            e = pc.estado_medios() if pc is not None else {}
            return {k: bool(v and v.get('sonando')) for k, v in (e or {}).items()}
        except Exception:
            return {}

    def _rutina_manana(self, modo='buenos_dias'):
        """modo (26-11, resumen_manana.py): 'buenos_dias' (lo de siempre) | 'resumen' ("¿qué tengo hoy?") | 'auto'
 (al terminar la luz despertador, primer "Claude" o primera vez al PC). 'resumen'/'auto': sin la playlist,
 saludo del personaje, finde sin reuniones y corto (máx. resumen_manana_max_palabras; el resto al historial)."""
        if modo != 'auto' and resumen_manana is not None:
            try:
                resumen_manana.marcar(dt.date.today(), modo, resumen_manana._ruta(self))   # ya no sale solo hoy
            except Exception:
                pass
        if modo != 'buenos_dias' and resumen_manana is not None:
            return self._resumen_manana_decir(modo)
        J = self.J
        ahora = dt.datetime.now()
        clima_txt = reuniones = ''
        try:
            if getattr(J, 'clima', None) is not None:
                clima_txt = J.clima.resumen('hoy')
        except Exception as e:
            self.log('Rutina: clima (%s)' % str(e)[:80], 'a')
        try:
            cal = getattr(J, 'calendario', None)
            if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                reuniones = cal.resumen_hablado('hoy')
        except Exception as e:
            self.log('Rutina: calendario (%s)' % str(e)[:80], 'a')
        recs = rutina.recordatorios_de(self._recordatorios(), ahora.date(), time.time())
        fija = str(self.cfg('rutina_playlist', '') or '').strip()
        suena = self._algo_suena()
        musica = getattr(J, 'musica', None)
        con_musica = musica is not None and not self._en_juego() and not any(suena.values()) \
            and not self._a_distancia()
        frases = rutina.armar_manana(ahora.hour, clima_txt, reuniones, recs, '',
                                     preguntar_playlist=con_musica and not fija,
                                     aviso_clima=self._frase_clima('hoy'),
                                     encargos=self._frase_encargos_rutina())
        self.decir(' '.join(frases))
        self._pinfo_tras_decir(' '.join(frases))      # 19-11: "¿Le mandaste el mensaje a X?" (pendientes_info)
        # 19-11 (_antes_palabra_noche): la palabra del día va en la NOCHE; en el "buenos días" solo si se pide en config
        if self.cfg('palabra_dia_en_rutina', False) and not (frases and frases[-1].rstrip().endswith('?')):
            self._palabra_dia_auto(palabra_dia.INTRO_RUTINA if palabra_dia is not None else '')   # 11-11
        if con_musica and fija:
            try:
                self.decir(musica.mis_playlists_orden({'tipo': 'nombre', 'nombre': fija}, confirmar=False))
            except Exception as e:
                self.log('Rutina: no pude poner la playlist %s (%s)' % (fija, str(e)[:80]), 'a')
        elif con_musica:
            self.j.pc_pendiente = ('rutina', 'playlist', time.time())

    def _resumen_manana_decir(self, modo, ahora=None):
        """26-11 (resumen_manana.py): el resumen corto del día (mismas partes que el "buenos días"). ahora: pruebas."""
        J = self.J
        ahora = ahora or dt.datetime.now()
        clima_txt = reuniones = ''
        try:
            if getattr(J, 'clima', None) is not None:
                clima_txt = J.clima.resumen('hoy')
        except Exception as e:
            self.log('Resumen de la mañana: clima (%s)' % str(e)[:80], 'a')
        finde = self._sin_pega('reuniones')                 # finde_sin_pega: sáb/dom sin reuniones de pega
        if not finde:
            try:
                cal = getattr(J, 'calendario', None)
                if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                    reuniones = cal.resumen_hablado('hoy')
            except Exception as e:
                self.log('Resumen de la mañana: calendario (%s)' % str(e)[:80], 'a')
        recs = rutina.recordatorios_de(self._recordatorios(), ahora.date(), time.time())
        try:
            pers = J.pers_activa()
        except Exception:
            pers = 'normal'
        encargos_txt = self._frase_encargos_rutina()       # ya respeta el finde (salvo encargo el lunes)
        ent_real = encargos_txt
        if finde and not encargos_txt:
            encargos_txt = resumen_manana.frase_finde(pers, ahora.date())
        aviso_c = self._frase_clima('hoy')
        sal = resumen_manana.saludo(pers, ahora.hour)
        frases = rutina.armar_manana(ahora.hour, clima_txt, reuniones, recs, '', preguntar_playlist=False,
                                     aviso_clima=aviso_c, encargos=encargos_txt, saludo=sal)
        try:
            tope = int(self.cfg('resumen_manana_max_palabras', resumen_manana.MAX_PALABRAS) or 95)
        except Exception:
            tope = resumen_manana.MAX_PALABRAS
        # 04-12 (_antes_resumen_dia): lo hablado en versión corta; el texto de siempre va completo al historial
        cortas_f = None
        if self.cfg('resumen_manana_compacto', True):
            try:
                cortas_f = self._resumen_manana_corto(ahora, finde, ent_real, recs, aviso_c, sal, clima_txt,
                                                      '' if ent_real else encargos_txt)
            except Exception as e:
                self.log('Resumen de la mañana: versión corta (%s)' % str(e)[:100], 'a')
        if cortas_f:
            cortas, cortado = resumen_manana.recortar(cortas_f, tope)
            texto = ' '.join(cortas)
            if resumen_manana.palabras(' '.join(frases)) > resumen_manana.palabras(texto) + 8:
                cortado = True
        else:
            cortas, cortado = resumen_manana.recortar(frases, tope)
            texto = ' '.join(cortas)
        if cortado:
            completo = ' '.join(frases)
            self.log('Resumen de la mañana (completo): %s' % completo[:600], 'g')
            texto += ' El detalle quedó en el historial.' if cortas_f else ' El resto te lo dejé escrito en el historial.'
            hist = getattr(J, 'historial_agregar', None)
            try:
                if hist is not None:
                    hist('aviso', completo)
            except Exception:
                pass
        self.log('Resumen de la mañana (%s, %d palabras%s)' % (modo, resumen_manana.palabras(texto),
                                                                ', corto' if cortas_f else ''), 'g')
        self.decir(texto)
        self._pinfo_tras_decir(texto)
        return texto

    def _resumen_manana_corto(self, ahora, finde, encargos_txt, recs, aviso_c, sal, clima_txt='', frase_finde=''):
        """04-12 (resumen_manana.py "versión corta"): [saludo, clima en 1 frase, aviso de clima, reuniones que QUEDAN
 con títulos cortos, recordatorios, encargos contadas por día, primera tarea, pregunta de pendientes]. None si
 el calendario no encargo datos (se usa el texto de siempre). encargos_txt = lo de _frase_encargos_rutina
 ('' el finde sin encargo el lunes: entonces va frase_finde)."""
        J = self.J
        cl = getattr(J, 'clima', None)
        clima_c = ''
        if cl is not None and hasattr(cl, 'pronostico'):
            clima_c = resumen_manana.clima_corto(cl.pronostico('hoy'), getattr(cl, 'CODIGOS', None))
        clima_c = clima_c or clima_txt
        reus_c = ''
        if not finde:
            cal = getattr(J, 'calendario', None)
            if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                if not hasattr(cal, 'reuniones'):
                    return None
                reus_c = resumen_manana.reuniones_corto(cal.reuniones('hoy'), ahora)
        ent_c = ''
        # hábil: encargos contadas desde los datos (aunque ya se hayan avisado); finde: solo si hay encargo el lunes
        if (encargos_txt or not finde) and encargos is not None and self.cfg('encargos', True):
            ents, corto_f = None, None
            try:
                obj = self._ent()
                if obj is not None and hasattr(obj, 'datos'):
                    ents = [e for e in ((obj.datos(ahora) or {}).get('encargos') or []) if isinstance(e, dict)]
                if horas is not None and self.cfg('horas', True):
                    alias = self._hor().lista()
                    import semaforo as _sem
                    corto_f = lambda p: _sem.corto(p, alias)
            except Exception as e:
                self.log('Resumen de la mañana: encargos cortas (%s)' % str(e)[:80], 'a')
            hasta = None
            if finde:                                       # finde con encargo el lunes: solo hasta el lunes
                hasta = ahora.date() + dt.timedelta(days=(7 - ahora.date().weekday()) % 7 or 7)
            if ents is not None:
                ent_c = resumen_manana.entregas_corto(ents, ahora.date(), corto_f, hasta=hasta)
            elif encargos_txt:
                ent_c = encargos_txt.split('. ')[0].rstrip('.') + '.'
        if finde and not encargos_txt:
            ent_c = frase_finde                             # la frase personal del finde
        tarea = resumen_manana.tarea_corta(encargos_txt)
        preg = [p.strip() for p in re.findall(r'[^.?!]*\?', encargos_txt or '') if p.strip()][:1]
        out = [sal]
        for x in [clima_c, aviso_c, reus_c, rutina.frase_recordatorios(list(recs), 'hoy'), ent_c, tarea] + preg:
            if x:
                out.append(x.strip())
        return out if len(out) > 1 else None

    def _rutina_noche(self):
        J = self.J
        pc = getattr(J, 'pc', None)
        musica = getattr(J, 'musica', None)
        pausado = False
        suena = self._algo_suena()
        try:
            if suena.get('video') and pc is not None:
                pc.ejecutar_video('pausa', None)
                pausado = True
            if suena.get('musica') and musica is not None:
                musica.pausar()
                pausado = True
        except Exception as e:
            self.log('Rutina: no pude pausar (%s)' % str(e)[:80], 'a')
        bajado = None
        try:
            objetivo = int(self.cfg('rutina_volumen_noche', 20) or 20)
            v = musica.volumen_actual() if musica is not None else None
            if v is not None and v > objetivo:
                musica.poner_volumen(objetivo)
                bajado = objetivo
        except Exception as e:
            self.log('Rutina: volumen (%s)' % str(e)[:80], 'a')
        primera = ''
        try:
            cal = getattr(J, 'calendario', None)
            if cal is not None and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                primera = J._primera_reunion_hablada('manana')
        except Exception as e:
            self.log('Rutina: calendario (%s)' % str(e)[:80], 'a')
        manana = dt.date.today() + dt.timedelta(days=1)
        if dt.datetime.now().hour < 5:                     # de madrugada, "mañana" es hoy
            manana = dt.date.today()
        recs = rutina.recordatorios_de(self._recordatorios(), manana)
        alarmas = []
        if self.tempo is not None:
            alarmas = [x['fin'] for x in self.tempo.proximas(time.time(), time.time() + 24 * 3600)]
        aviso = self._frase_clima('manana')
        if aviso:
            self._marcar_aviso_clima()                     # ya lo dijo: sin aviso automático de lluvia hoy
        frases = rutina.armar_noche(primera, recs, alarmas, pausado, bajado, aviso_clima=aviso)
        self.decir(' '.join(frases))
        try:
            J.pedir_espera('buenas noches')                # se duerme apenas termine de hablar
        except Exception as e:
            self.log('Rutina: modo espera (%s)' % str(e)[:80], 'a')

    # --- aviso de lluvia / temperatura (29-10, "aviso_clima")
    def _pronostico(self, dia):
        cl = getattr(self.J, 'clima', None)
        f = getattr(cl, 'pronostico', None) if cl is not None else None
        if f is None:
            return None
        try:
            x = f(dia)
        except Exception as e:
            self.log('Aviso de clima: %s' % str(e)[:80], 'a')
            return None
        return x if isinstance(x, dict) else None

    def _frase_clima(self, dia, solo_lluvia=False):
        """'' o "Ojo: hoy hay 70 % de probabilidad de lluvia..." (dia: 'hoy' | 'manana')."""
        if not self.cfg('aviso_clima', True) or rutina is None:
            return ''
        x = self._pronostico(dia)
        if not x:
            return ''
        return rutina.frase_aviso_clima(x, 'hoy' if dia == 'hoy' else 'mañana', rutina.umbrales(self.cfg),
                                        solo_lluvia=solo_lluvia)

    def _ruta_aviso_clima(self):
        import os
        carpeta = ('tmp', 'prueba_concentracion') if getattr(self.J, 'EN_PRUEBA', False) else ('memoria',)
        return os.path.join(getattr(self.J, 'BASE', '.'), *carpeta, AVISO_CLIMA)

    def _aviso_clima_hecho(self):
        import json
        try:
            with open(self._ruta_aviso_clima(), encoding='utf-8') as f:
                return json.load(f).get('fecha') == dt.date.today().isoformat()
        except Exception:
            return False

    def _marcar_aviso_clima(self):
        import json
        import os
        try:
            ruta = self._ruta_aviso_clima()
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta, 'w', encoding='utf-8') as f:
                json.dump({'fecha': dt.date.today().isoformat()}, f)
        except Exception:
            pass

    def _revisar_aviso_clima(self):
        """En un hilo, 1 vez al día en la ventana (21-23 h): si mañana llueve, celular ya y voz cuando Claude esté libre
 (sin juego, despierta, sin modo concentración; si no alcanza antes de las 23 h, queda solo el del celular)."""
        try:
            if self._aviso_clima_hecho():
                return
            texto = self._frase_clima('manana', solo_lluvia=True)
            self._marcar_aviso_clima()                     # revisado hoy (llueva o no): no se consulta de nuevo
            self.log('Aviso de clima: %s' % (texto or 'mañana no llueve'), 'g')
            if texto:
                self._aviso_celular(texto)
                self._avisos_clima.append((texto, self._fin_ventana_clima()))
        finally:
            self._revisando_clima = False

    def _fin_ventana_clima(self):
        hasta = int(self.cfg('aviso_clima_hasta', 23) or 23)
        hoy = dt.datetime.now().replace(minute=0, second=0, microsecond=0)
        return (hoy.replace(hour=min(23, hasta)) if hasta < 24 else hoy.replace(hour=23, minute=59)).timestamp()

    def _en_ventana_clima(self, ahora=None):
        h = dt.datetime.fromtimestamp(ahora or time.time()).hour
        desde = int(self.cfg('aviso_clima_desde', 21) or 21)
        hasta = int(self.cfg('aviso_clima_hasta', 23) or 23)
        return desde <= h < hasta

    def _vuelta_clima(self, ahora):
        if not self.cfg('aviso_clima', True) or rutina is None:
            return
        if not hasattr(self, '_avisos_clima'):
            self._avisos_clima, self._revisando_clima, self._prox_clima = [], False, 0.0
        if ahora >= self._prox_clima:
            self._prox_clima = ahora + 300                # se mira cada 5 min si toca
            if self._en_ventana_clima(ahora) and not self._revisando_clima and not self._aviso_clima_hecho():
                self._revisando_clima = True
                threading.Thread(target=self._revisar_aviso_clima, daemon=True, name='aviso_clima').start()
        while self._avisos_clima and self._avisos_clima[0][1] <= ahora:
            self.log('Aviso de clima: no alcancé a decirlo (quedó en el celular)', 'g')
            self._avisos_clima.pop(0)
        if self._avisos_clima and self._libre_aviso():
            self.decir_aviso(self._avisos_clima.pop(0)[0])  # 02-12: aviso (después de tu pedido)

    # ------------------------------------------------------------ respuestas sí / no
    def responder(self, texto):
        pend = self.j.pc_pendiente
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'lanzamientos':  # 12-11: "¿La pongo?"
            return self._responder_lanzamiento(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'capitulo':      # 02-12: "¿Te lo pongo?"
            return self._responder_capitulo(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'encargos':     # 04-11: encargos_cambios.py
            return self._responder_cambio(texto)
        if dia_extra is not None and isinstance(pend, tuple) and pend and pend[0] in ('agendar', 'reunion'):  # 29/30-10
            return bool(dia_extra.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'captura_nota':   # 11-11: "¿Le pongo una nota?"
            return self._responder_captura_nota(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'que_dice':   # 12-11: "¿Te lo traduzco?"/"¿La abro?"
            return self._responder_que_dice(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'horas':      # 11-11: borrar horas extra
            return self._responder_horas(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'wrapped':    # 12-11: "¿Te cuento...?"/"muéstramelo"
            return self._responder_wrapped(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'comprar':    # 12-11: tras contar los precios
            return self._responder_comprar(texto)
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'cierre_dia':  # 12-11: cierre del día
            return bool(cierre_dia is not None and cierre_dia.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'juego_claude':  # 12-11: jugando con Claude
            return self._responder_juego_claude(texto)
        if isinstance(pend, tuple) and len(pend) >= 4 and pend[0] == 'suena':       # 25-11: duda del sueño
            return bool(suena is not None and suena.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 4 and pend[0] == 'cuentas':     # 02-12: "¿te abro alguna?"
            return bool(cuentas_mes is not None and cuentas_mes.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'camara_bebida':   # 02-12: "¿qué estás tomando?"
            return bool(camara is not None and camara.responder_bebida(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'almuerzo':    # 12-11: "¿Ya almorzaste?"
            return bool(almuerzo is not None and almuerzo.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'dieta':       # 03-12: preguntas de la dieta
            return bool(dieta is not None and dieta.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'automatizaciones':  # 12-11: "¿La programo igual?"
            return bool(automatizaciones is not None and automatizaciones.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'resumenes':   # 19-11: "¿La reviso contigo?"
            return bool(resumenes_auto is not None and resumenes_auto.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 4 and pend[0] == 'pendientes_info':   # 19-11: "¿Le mandaste
            return bool(pendientes_info is not None and pendientes_info.responder(self, texto))   # el mensaje a X?"
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'consultor':   # 19-11: "muéstramelo"/"cópialo"
            return bool(consultor_proyectos is not None and consultor_proyectos.responder(self, texto))
        if isinstance(pend, tuple) and len(pend) >= 3 and pend[0] == 'semana':      # 19-11: plan -> "muéstramelo"
            return self._responder_plan(texto)
        if not isinstance(pend, tuple) or pend[0] not in ('rutina', 'precios'):
            return False
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        if time.time() - pend[2] > 60:
            self.j.pc_pendiente = None
            return False
        if pend[0] == 'rutina':                  # "pon Metallica" no es un sí: es otro pedido
            extra = r'si|sip|dale|ponla|ponlo|ponmela|ponmelo|por favor|porfa|claro|obvio|de una'
        else:
            extra = r'si|sip|dale|esa|ese|eso es|esa misma|ese mismo|exacto|correcto|claro|obvio|de una'
        es_si = si_no.si(n, extra, corto=r'ya|ok|okey|bueno|eso', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|esa no|ese no|otro|otra|cancela|dejalo|nada',
                                        max_palabras=4)
        if pend[0] == 'rutina':
            self.j.pc_pendiente = None
            if es_si:
                self._en_hilo(self._poner_playlist_manana)
                return True
            if es_no:
                self.decir('Ok, sin música.')
                return True
            return False
        # precios: "¿Es X?"
        d = self._precio_pend
        if not d:
            self.j.pc_pendiente = None
            return False
        if es_si:
            self.j.pc_pendiente = None
            self._precio_pend = None
            self._en_hilo(self._agregar_precio, d['cands'][d['i']], d['umbral'], d['consulta'])
            return True
        if es_no:
            d['i'] += 1
            if d['i'] < len(d['cands']):
                self.j.pc_pendiente = ('precios', 'elegir', time.time())
                self.decir('¿Entonces %s?' % d['cands'][d['i']]['nombre'])
            else:
                self.j.pc_pendiente = None
                self._precio_pend = None
                self.decir('Ok, no agrego nada. Dímelo con el modelo exacto, por ejemplo: Ryzen 7 5700X Tray.')
            return True
        self.j.pc_pendiente = None
        self._precio_pend = None
        return False

    def _poner_playlist_manana(self):
        musica = self.J.musica
        lista, error = musica.mis_playlists()
        propias = [x for x in (lista or []) if x.get('id') not in ('LM', 'SS', 'SE')]
        if len(propias) == 1:
            return musica._poner_mia(propias[0])
        return musica.mis_playlists_orden({'tipo': 'me_gusta'})

    # ------------------------------------------------------------ vigilante (1 vuelta por segundo)
    # ------------------------------------------------------------ horas por proyecto (05-11, horas.py)
    def _hor(self):
        """horas.Registro (se crea una vez; en pruebas, en tmp\\prueba_horas y sin mirar ventanas reales)."""
        o = getattr(self, '_horas_obj', None)
        if o is None and horas is not None:
            import os
            juego = self._en_juego
            if getattr(self.J, 'EN_PRUEBA', False):
                c = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_horas')
                o = horas.Registro(carpeta=c, cfg=self.cfg, ventana_f=lambda: ('', '', ''),
                                   inactivo_f=lambda: 0.0, en_juego_f=juego, log=self.log)
            else:
                o = horas.Registro(cfg=self.cfg, en_juego_f=juego, log=self.log)
            self._horas_obj = o
        return o

    def _transmitiendo(self):
        try:
            pc = getattr(self.J, 'pc', None)
            return bool(pc is not None and pc.en_transmision())
        except Exception:
            return False

    def _horas(self, t):
        if horas is None:
            return False
        reg = self._hor()
        r = horas.entender(t, reg.lista())
        if not r:
            return False
        accion, dato = r
        self.log('Horas: %s %s' % (accion, dato if isinstance(dato, (str, bool)) else dato or ''), 'g')
        if accion == 'activar':
            try:
                self.J.guardar_config(horas=bool(dato))
            except Exception:
                pass
            if not dato:
                reg.cerrar()
            self.decir('Listo, vuelvo a contar tus horas.' if dato else
                       'Listo, dejo de contar tus horas hasta que me digas "activa el registro de horas".')
            return True
        if not self.cfg('horas', True):
            self.decir('El registro de horas está apagado. Dime "activa el registro de horas" para prenderlo.')
            return True
        ahora = time.time()
        hoy = dt.date.fromtimestamp(ahora)
        if accion == 'total':
            texto = reg.frase_total(dato, hoy)
        elif accion == 'proyecto':
            texto = reg.frase_proyecto(dato[0], dato[1], hoy)
        elif accion == 'extra':
            texto = reg.frase_extra(dato, hoy)
        elif accion == 'registrar_extra':              # 11-11: bitácora "registra 5 horas extra hoy"
            try:
                origen = 'celular' if self.J.turno_a_distancia() else 'voz'
            except Exception:
                origen = 'voz'
            texto = reg.frase_registrar_extra(dato, hoy, ahora, frase=t, origen=origen)
        elif accion == 'borrar_extra':                 # 11-11: "borra las horas extra del 9 de noviembre" (sí/no)
            fecha = reg.fecha_a_borrar(dato, hoy)
            ent = reg.bitacora(fecha, fecha) if fecha else []
            if not ent:
                texto = ('No tengo horas extra anotadas el %s.' % horas.fecha_dicha(fecha) if fecha else
                         'No tengo horas extra anotadas para borrar.')
            else:
                seg = sum(int(b['s']) for b in ent)
                self._horas_borrar = fecha
                self.j.pc_pendiente = ('horas', 'borrar', time.time())
                texto = '¿Borro las %s extra del %s?' % (horas.duracion(seg), horas.fecha_dicha(fecha))
        elif accion == 'resumen':
            texto = reg.frase_semana(hoy, dato if dato in ('semana', 'semana_pasada', 'mes') else 'semana')
        elif accion == 'actual':
            texto = reg.frase_actual(ahora)
        elif accion == 'fijar':
            reg.fijar(dato, ahora)
            texto = 'Ok, cuento todo como %s hasta que digas "terminé" o por %s.' % (
                dato, horas.duracion(float(self.cfg('horas_manual_h', 2) or 2) * 3600))
        elif accion == 'soltar':
            p = reg.soltar(ahora)
            texto = ('Listo, terminé de contar %s a mano. Sigo adivinando por las ventanas.' % p if p else
                     'Ok. No tenía ningún proyecto fijado: sigo adivinando por las ventanas.')
        elif accion == 'reasignar':
            res = reg.reasignar(dato, ahora)
            if not res:
                texto = 'Hoy no tengo un rato de trabajo anotado para cambiar.'
            elif dato == horas.PERSONAL:
                texto = 'Listo, %s que tenía en %s ahora cuentan como personal.' % (horas.duracion(res[0]), res[1])
            else:
                texto = 'Listo, pasé %s de %s a %s.' % (horas.duracion(res[0]), res[1], dato)
        elif accion == 'exportar':
            try:
                ruta, cuando = reg.exportar(dato, hoy)
                import os
                texto = 'Listo, dejé tus horas de %s en informes, en el Excel %s.' % (cuando, os.path.basename(ruta))
            except Exception as e:
                self.log('Horas: no pude exportar (%s)' % e, 'r')
                texto = 'No pude armar el Excel de horas.'
        else:
            return False
        self.decir(texto, recordar=False)
        return True

    def _dm_carpeta(self):
        """Carpeta del diario de Claude (en pruebas, tmp\\prueba_diario_claude: nunca memoria\\ real)."""
        if getattr(self.J, 'EN_PRUEBA', False):
            import os
            return os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_diario_claude')
        return None

    def _suena_voz(self, t):
        """25-11 (suena.py): "Claude, ¿qué soñaste?" = lo que ordenó en sus recuerdos la última noche (local, 0 tokens)."""
        if suena is None or not self.cfg('suena', True) or not suena.entender(t):
            return False
        self.log('Sueño: "¿qué soñaste?"', 'g')
        try:
            texto = suena.respuesta_voz(suena._carpeta_fd(self))
        except Exception as e:
            self.log('Sueño: no pude leerlo (%s)' % str(e)[:150], 'r')
            texto = 'No me acuerdo de lo que soñé, perdón.'
        self.decir(texto, recordar=False)
        return True

    def _diario_claude_voz(self, t):
        """11-11 (diario_claude.py): "léeme tu diario", "¿qué escribiste hoy en tu diario?", "¿qué escribiste ayer?".
 Local, sin tokens. No es el diario interno de Claudia ("revisa tu diario" sigue yendo a lo suyo)."""
        if diario_claude is None or not self.cfg('diario_claude', True):
            return False
        cual = diario_claude.entender(t)
        if not cual:
            return False
        self.log('Diario de Claude: leer (%s)' % cual, 'g')
        try:
            reg = self._hor() if horas is not None else None
            texto = diario_claude.respuesta(cual, reg=reg, carpeta=self._dm_carpeta())
        except Exception as e:
            self.log('Diario de Claude: no pude leerlo (%s)' % str(e)[:150], 'r')
            texto = 'No pude abrir mi diario, perdón.'
        self.decir(texto, recordar=False)
        return True

    # ------------------------------------------------------------ 12-11: Claude Wrapped del mes (wrapped.py, 0 tokens)
    def _wr_rutas(self):
        """(carpeta de conteos, carpeta de la página). En pruebas: tmp\\prueba_wrapped (nunca memoria\\ ni informes\\)."""
        if getattr(self.J, 'EN_PRUEBA', False):
            c = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_wrapped')
            return c, c
        return None, None

    def _wr_armar(self, cual, hoy=None):
        """(datos, voz, ruta_html) del mes pedido ('mes' | 'este' | 'pasado'). Guarda la página (local)."""
        hoy = hoy or dt.date.today()
        y, m = wrapped.mes_pedido(cual, hoy)
        carpeta, informes = self._wr_rutas()
        reg = None
        try:
            reg = self._hor() if (horas is not None and self.cfg('horas', True)) else None
        except Exception:
            reg = None
        d = wrapped.datos_mes(y, m, hoy, reg=reg, carpeta=carpeta, ev_carpeta=self._dm_carpeta())
        pj, pers = ('claude', 'normal')
        if diario_claude is not None:
            try:
                pj, pers = diario_claude.personaje_actual()
            except Exception:
                pass
        voz = wrapped.armar_voz(d, pj, pers)
        ruta = None
        try:
            ruta = wrapped.guardar_pagina(d, voz, pj, informes)
        except Exception as e:
            self.log('Wrapped: no pude guardar la página (%s)' % str(e)[:120], 'a')
        return d, voz, ruta

    def _wr_contar(self, cual):
        """Dice el resumen (en un hilo) y deja 2 min para "muéstramelo"."""
        def hacer():
            try:
                d, voz, ruta = self._wr_armar(cual)
            except Exception as e:
                self.log('Wrapped: %s' % str(e)[:150], 'r')
                return 'No pude armar tu resumen del mes, perdón.'
            self.log('Wrapped: %s "%s"' % (d['clave'], voz[:160]), 'g')
            try:
                hist = getattr(self.J, 'historial_agregar', None)
                if hist is not None:
                    hist('aviso', voz + ('\n\nPágina: %s' % ruta if ruta else ''))
            except Exception:
                pass
            if ruta and wrapped.hay_algo(d):
                self._wr_ruta = ruta
                self.j.pc_pendiente = ('wrapped', 'mostrar', time.time(), ruta)
            return voz
        self._en_hilo(hacer)

    def _wr_mostrar(self, ruta=None, cual='mes'):
        """Abre la página en el navegador SOLO si lo pidió: nunca transmitiendo ni desde el celular."""
        if self._transmitiendo():
            return 'Estás transmitiendo, así que no lo abro en pantalla. Quedó guardado en la carpeta informes.'
        if self._a_distancia():
            return 'Te lo dejé guardado en el PC, en la carpeta informes; desde el celular no lo abro.'
        if getattr(self.J, 'EN_PRUEBA', False):
            return 'Te lo muestro en pantalla.'
        try:
            if not ruta or not os.path.exists(ruta):
                _, _, ruta = self._wr_armar(cual)
            self.J.pc._abrir_web('file:///' + ruta.replace('\\', '/'))
        except Exception as e:
            self.log('Wrapped: no pude abrir la página (%s)' % str(e)[:120], 'a')
            return 'No pude abrirlo. Está en la carpeta informes, como wrapped del mes.'
        return 'Listo, te lo muestro en pantalla.'

    # ------------------------------------------------------------ 13-11: lista de comandos (comandos_voz.py, 0 tokens)
    def _comandos_mostrar(self):
        """Abre informes\\comandos_de_voz.html en una ventana propia de Brave maximizada en la pantalla 2 (como el
 wrapped: solo si lo pidió; nunca transmitiendo ni desde el celular). Devuelve la frase a decir."""
        if self._transmitiendo():
            return comandos_voz.FRASE_TRANSMITIENDO
        if self._a_distancia():
            return comandos_voz.FRASE_CELULAR
        if not comandos_voz.existe():
            return comandos_voz.FRASE_FALTA
        if getattr(self.J, 'EN_PRUEBA', False):
            return comandos_voz.FRASE_ABRO
        url = 'file:///' + comandos_voz.PAGINA.replace('\\', '/')
        pc = self.J.pc
        try:
            dos = len(pc._monitores()) >= 2
        except Exception:
            dos = False
        try:
            hwnd = pc._abrir_app(url, espera=8)          # ventana propia: no mueve la Brave del usuario
            if hwnd:
                if dos:
                    pc._colocar(hwnd, 'secundaria')
                return comandos_voz.FRASE_ABRO if dos else comandos_voz.FRASE_UNA_PANTALLA
            pc.pedir_pantalla_youtube('secundaria' if dos else None)
            pc._abrir_web(url)                            # respaldo: pestaña de Brave (a la 2 si hay)
        except Exception as e:
            self.log('Comandos: no pude abrir la lista (%s)' % str(e)[:120], 'a')
            return 'No pude abrirla. Está en la carpeta informes, como comandos de voz.'
        return comandos_voz.FRASE_ABRO if dos else comandos_voz.FRASE_UNA_PANTALLA

    def _comandos_voz(self, t):
        """13-11: "Claude, muéstrame los comandos" / "¿qué te puedo decir?" / "¿qué sabes hacer?"."""
        if comandos_voz is None or not comandos_voz.entender(t):
            return False
        self.log('Comandos: lista pedida por voz', 'g')
        if not self.cfg('comandos_voz', True):
            self.decir(comandos_voz.FRASE_APAGADA)
            return True
        self._en_hilo(self._comandos_mostrar)
        return True

    def _wrapped_voz(self, t):
        """12-11: "Claude, mi resumen del mes", "¿cómo me fue este mes?", "Claude wrapped", "... del mes pasado",
 "muéstrame mi resumen del mes". Local, sin tokens."""
        if wrapped is None:
            return False
        que = wrapped.entender(t)
        if not que:
            return False
        self.log('Wrapped: pedido por voz (%s)' % que, 'g')
        if not self.cfg('wrapped', True):
            self.decir('El resumen del mes está apagado en la configuración.')
            return True
        if que.startswith('mostrar:'):
            cual = que.split(':', 1)[1]
            self._en_hilo(lambda: self._wr_mostrar(None, cual))
            return True
        self._wr_contar(que)
        return True

    def _responder_wrapped(self, texto):
        """Respuesta a "¿Te cuento tu resumen del mes?" (día 1) o "muéstramelo" justo después de contarlo."""
        pend = self.j.pc_pendiente
        if wrapped is None or time.time() - pend[2] > 120:
            self.j.pc_pendiente = None
            return False
        if pend[1] == 'mostrar':
            if not wrapped.es_mostrar(texto):
                self.j.pc_pendiente = None
                return False
            self.j.pc_pendiente = None
            ruta = pend[3] if len(pend) > 3 else None
            self._en_hilo(lambda: self._wr_mostrar(ruta, 'mes'))
            return True
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        es_si = si_no.si(n, r'si|sip|dale|cuentame|cuentamelo|claro|obvio|de una|ya po|bueno',
                         corto=r'ya|ok|okey|bueno', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|despues|ahora no|luego|otro dia|nada', max_palabras=5)
        self.j.pc_pendiente = None
        if es_si:
            self._wr_contar('pasado')
            return True
        if es_no:
            self.decir('Ok. Cuando quieras, dime "Claude, mi resumen del mes pasado".', recordar=False)
            return True
        return False

    def _vuelta_wrapped(self, ahora):
        """Cada 30 min consolida los eventos del día anterior (eventos.jsonl solo guarda 14 días). El día 1 del mes
 (hasta "wrapped_auto_hasta_dia"), tras la primera charla, ofrece UNA vez "¿Te cuento tu resumen del mes?"."""
        if wrapped is None or not self.cfg('wrapped', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False):
            return
        if ahora >= getattr(self, '_prox_wr_cons', 0.0):
            self._prox_wr_cons = ahora + 1800
            threading.Thread(target=lambda: wrapped.consolidar(dt.date.fromtimestamp(ahora)),
                             daemon=True, name='wrapped').start()
        if not self.cfg('wrapped_auto', True) or ahora < getattr(self, '_prox_wr', 0.0):
            return
        self._prox_wr = ahora + 30
        if ahora - getattr(self, '_inicio', 0.0) < 120:
            return
        hoy = dt.date.fromtimestamp(ahora)
        est = wrapped.cargar_estado()
        if not wrapped.toca_auto(hoy, est, self.cfg('wrapped_auto_hasta_dia', 1)):
            return
        if self.j.pc_pendiente or self._palabra_freno(ahora):
            return
        est['ofrecido'] = wrapped.clave_mes(hoy.year, hoy.month)
        wrapped.guardar_estado(est)
        try:
            y, m = wrapped.mes_anterior(hoy)
            d = wrapped.datos_mes(y, m, hoy, reg=self._hor() if horas is not None else None)
            if not wrapped.hay_algo(d):
                self.log('Wrapped: el mes pasado no tiene datos, no lo ofrezco', 'g')
                return
        except Exception as e:
            self.log('Wrapped: %s' % str(e)[:120], 'a')
            return
        pj = 'claude'
        if diario_claude is not None:
            try:
                pj = diario_claude.personaje_actual()[0]
            except Exception:
                pass
        self.log('Wrapped: ofrezco el resumen de %s' % d['clave'], 'g')
        self.j.pc_pendiente = ('wrapped', 'ofrecer', time.time())
        self.decir(wrapped.PREGUNTA_SENOR if pj in wrapped.SENOR else wrapped.PREGUNTA, recordar=False)

    def _vuelta_diario_claude(self, ahora):
        """Cada minuto: al arrancar, escribe la entrada de AYER si quedó pendiente; 1 vez al día (desde las 12) guarda el
 clima del día; desde "diario_claude_hora" (23:30) escribe la de HOY. Todo en un hilo (local; Haiku solo si
 "diario_claude_haiku" y es domingo)."""
        if diario_claude is None or not self.cfg('diario_claude', True):
            return
        if ahora < getattr(self, '_prox_dm', 0.0) or getattr(self, '_dm_ocupado', False):
            return
        self._prox_dm = ahora + 60
        carpeta = self._dm_carpeta()
        hoy = dt.date.fromtimestamp(ahora)
        lt = time.localtime(ahora)
        pend = []
        if not getattr(self, '_dm_ayer_visto', False):
            self._dm_ayer_visto = True
            ayer = hoy - dt.timedelta(days=1)
            if not diario_claude.escrito(ayer, carpeta):
                pend.append(ayer)
        try:
            hh, mm = [int(x) for x in str(self.cfg('diario_claude_hora', '23:30') or '23:30').split(':')[:2]]
        except Exception:
            hh, mm = 23, 30
        if (lt.tm_hour, lt.tm_min) >= (hh, mm) and not diario_claude.escrito(hoy, carpeta):
            pend.append(hoy)
        clima_falta = (lt.tm_hour >= 12 and getattr(self, '_dm_clima_dia', None) != hoy.isoformat()
                       and not getattr(self.J, 'EN_PRUEBA', False))
        if not pend and not clima_falta:
            return
        self._dm_ocupado = True

        def trabajar():
            try:
                if clima_falta:
                    self._dm_clima_dia = hoy.isoformat()
                    if not any(e.get('tipo') == 'clima' for e in diario_claude.eventos(hoy, carpeta)):
                        try:
                            import clima
                            x = clima.pronostico('hoy')
                            if x:
                                diario_claude.anotar('clima', carpeta=carpeta, max=x.get('max'), min=x.get('min'),
                                                   prob=x.get('prob'),
                                                   estado=clima.CODIGOS.get(x.get('cod'), 'variable'))
                        except Exception:
                            pass
                reg = self._hor() if horas is not None else None
                exe = getattr(getattr(self.j, 'claude', None), 'claude', None) or 'claude'
                puede_ia = self.cfg('diario_por_opencode', True) and not getattr(self.J, 'EN_PRUEBA', False)
                for dia in pend:
                    # 11-12: primero OpenCode (mismo modelo de la charla); si no responde y toca (domingo con
                    # "diario_claude_haiku"), claude -p Haiku como siempre; si no, queda la entrada local.
                    haiku = (self.cfg('diario_claude_haiku', False) and dia.weekday() == 6
                             and not getattr(self.J, 'EN_PRUEBA', False))
                    emb = None
                    if puede_ia or haiku:
                        def emb(txt, pj, pers, _ia=puede_ia, _h=haiku):
                            return diario_claude.embellecer_con_respaldo(txt, pj, pers, _ia, _h, exe)
                    diario_claude.escribir(dia, reg=reg, carpeta=carpeta, embellecer=emb, log=self.log)
            except Exception as e:
                self.log('Diario de Claude: no pude escribir (%s)' % str(e)[:150], 'a')
            finally:
                self._dm_ocupado = False
        threading.Thread(target=trabajar, daemon=True, name='diario_claude').start()

    def _mi_dia(self, t):
        """11-11 (mi_dia.py): "¿cuánto jugué hoy?", "¿cuánto estuve en YouTube?", "¿en qué trabajé ayer en la tarde?",
 "¿a qué hora empecé a trabajar?", "resumen de mi día". Lee lo que guarda horas.py (sin títulos), sin tokens."""
        if mi_dia is None or horas is None or not self.cfg('mi_dia', True):
            return False
        reg = self._hor()
        r = mi_dia.entender(t, reg.lista())
        if not r:
            return False
        accion, dato = r
        self.log('Mi día: %s %s' % (accion, {k: v for k, v in dato.items() if v}), 'g')
        if not self.cfg('horas', True):
            self.decir('No lo sé: el registro de horas está apagado. Dime "activa el registro de horas" para prenderlo.')
            return True
        ahora = time.time()
        try:
            texto = mi_dia.responder(reg, accion, dato, dt.date.fromtimestamp(ahora), ahora)
        except Exception as e:
            self.log('Mi día: no pude armar la respuesta (%s)' % str(e)[:150], 'r')
            texto = 'No pude revisar lo que hiciste, perdón.'
        try:                                               # 04-12 (_antes_resumen_dia): reuniones, resumenes, música, LoL
            dia = mi_dia.dia_unico(accion, dato, dt.date.fromtimestamp(ahora)) if self.cfg('mi_dia_extras', True) \
                else None
            extra = self._mi_dia_extras(dia) if dia else ''
            if extra:
                texto = ((texto or '').rstrip() + ' ' + extra).strip()
                self.log('Mi día: extras "%s"' % extra[:160], 'g')
        except Exception as e:
            self.log('Mi día: extras (%s)' % str(e)[:150], 'a')
        self.decir(texto or 'No tengo eso anotado.', recordar=False)
        return True

    def _mi_dia_extras(self, dia):
        """04-12: lo que Claude ya guarda de ese día (0 tokens): reuniones terminadas (calendario, solo lectura), resumenes
 que hizo (resumenes_auto, estado 'hechas'), canciones que sonaron y partidas del LoL (diario_claude eventos)."""
        reus, resumenes, canc, part = [], 0, [], {'v': 0, 'd': 0}
        cal = getattr(self.J, 'calendario', None)
        try:
            if cal is not None and hasattr(cal, 'reuniones') and (not hasattr(cal, 'hay_fuente') or cal.hay_fuente()):
                for e in cal.reuniones(dia) or []:
                    if not isinstance(e, dict) or e.get('todo_el_dia') or e.get('cancelado'):
                        continue
                    i, f = e.get('inicio'), e.get('fin')
                    if not isinstance(i, dt.datetime) or not isinstance(f, dt.datetime):
                        continue
                    if f <= dt.datetime.now(f.tzinfo):
                        reus.append((i, f))
        except Exception as e:
            self.log('Mi día: calendario (%s)' % str(e)[:100], 'a')
        try:
            if resumenes_auto is not None:
                hechas = (resumenes_auto._estado(self) or {}).get('hechas') or {}
                resumenes = sum(1 for h in hechas.values() if isinstance(h, dict) and h.get('t')
                            and dt.date.fromtimestamp(float(h['t'])) == dia)
        except Exception as e:
            self.log('Mi día: resumenes (%s)' % str(e)[:100], 'a')
        try:
            if diario_claude is not None:
                for e in diario_claude.eventos(dia, getattr(self, 'mi_dia_eventos_carpeta', None)):
                    if e.get('tipo') == 'cancion':
                        canc.append((e.get('titulo'), e.get('artista')))
                    elif e.get('tipo') == 'partida' and e.get('r') in ('v', 'd'):
                        part[e['r']] += 1
        except Exception as e:
            self.log('Mi día: eventos (%s)' % str(e)[:100], 'a')
        return mi_dia.frase_extras(reus, resumenes, canc, part)

    def _responder_horas(self, texto):
        """Respuesta a "¿Borro las 5 horas extra del lunes 9 de noviembre?" (11-11)."""
        pend = self.j.pc_pendiente
        fecha = getattr(self, '_horas_borrar', None)
        if time.time() - pend[2] > 60 or not fecha or horas is None:
            self.j.pc_pendiente = None
            return False
        n = self.J.normalizar(texto)
        si_no = self.J.si_no
        es_si = si_no.si(n, r'si|sip|dale|borralas|borralo|borra|claro|obvio|de una|correcto',
                         corto=r'ya|ok|okey|bueno', max_palabras=5)
        es_no = not es_si and si_no.no(n, r'no|nop|mejor no|dejalas|dejalo|cancela|nada', max_palabras=4)
        if not es_si and not es_no:
            return False
        self.j.pc_pendiente = None
        self._horas_borrar = None
        if es_si:
            seg = self._hor().borrar_extra(fecha)
            self.decir('Listo, borré las %s extra del %s.' % (horas.duracion(seg), horas.fecha_dicha(fecha))
                       if seg else 'Ya no estaban anotadas.', recordar=False)
        else:
            self.decir('Ok, las dejo como están.', recordar=False)
        return True

    def _vuelta_horas(self, ahora):
        """Cada `horas_cada_s` una mirada a la ventana activa (microsegundos: sin hilos ni procesos) y, el último día
 laboral desde `horas_resumen_hora`, el resumen semanal (voz si Claude está libre y no se transmite; celular)."""
        if horas is None or not self.cfg('horas', True):
            return
        if ahora < getattr(self, '_prox_horas', 0.0):
            return
        self._prox_horas = ahora + float(self.cfg('horas_cada_s', 30) or 30)
        reg = self._hor()
        if getattr(self.J, 'EN_PRUEBA', False) and not getattr(self, 'horas_en_prueba', False):
            return
        reg.muestra(ahora)
        if reg.toca_resumen(ahora) and self._libre() and not self._transmitiendo() \
                and not self._sin_pega('horas', ahora):    # 21-11: finde sin pega
            reg.marcar_resumen(ahora)
            texto = reg.frase_semana(dt.date.fromtimestamp(ahora))
            self.log('Horas: resumen semanal "%s"' % texto[:150], 'g')
            self._aviso_celular(texto)
            self.decir(texto, recordar=False)

    def iniciar(self):
        if self._hilo is not None:
            return
        self._envolver_cuidados()
        self._hilo = threading.Thread(target=self._bucle, daemon=True, name='funciones_dia')
        self._hilo.start()

    def _envolver_cuidados(self):
        """29-10: en modo concentración los avisos de cuidados (agua, pausa, vista, audio, hora) esperan: cuidados.py
 los deja pendientes mientras "ocupado()" sea True y los dice apenas se pueda (en el descanso o al terminar)."""
        cu = getattr(self.j, 'cuidados', None)
        if cu is None or getattr(cu, '_con_concentracion', False):
            return
        original = cu.ocupado

        def ocupado():
            return original() or self.concentrado()
        cu.ocupado = ocupado
        cu._con_concentracion = True

    def _bucle(self):
        while not getattr(self.j, 'salir', False):
            try:
                self.tick()
            except Exception as e:
                self.log('Funciones del día (vigilante): %s' % str(e)[:150], 'a')
            time.sleep(1.0)
        try:
            if getattr(self, '_horas_obj', None) is not None:
                self._horas_obj.cerrar()                   # 05-11: al apagar, anota el último bloque de horas
        except Exception:
            pass

    def tick(self, ahora=None):
        ahora = ahora or time.time()
        if que_dice is not None:                           # 12-11: ¿cuándo cambió el portapapeles? (sin abrirlo)
            try:
                que_dice.notar(ahora)
            except Exception:
                pass
        if dia_extra is not None:                          # 29-10: modo transmisión (revisa cada ~12 s en un hilo)
            try:
                dia_extra.tick(self, ahora)
            except Exception as e:
                self.log('Modo transmisión: %s' % str(e)[:120], 'a')
        if self.tempo is not None:
            for a in self.tempo.vencidos():
                self.log('Temporizador: %s' % a['frase'], 'm')
                if a.get('despertar') and self._durmiendo():
                    try:
                        self.J.salir_espera(a['tipo'])
                    except Exception:
                        pass
                if a.get('sonido'):
                    temporizador.sonar(a['tipo'])
                self.decir(a['frase'], recordar=False)
                self._aviso_celular(a["frase"], importante=True)   # 14-11: temporizador = suena
                if a.get('tipo') in ('alarma', 'temporizador') and a.get('sonido'):
                    self._alarma_celular(a['frase'])       # 11-11: por Discord si nadie toca el PC
        try:
            self._concentracion_vuelta()                   # 29-10: modo concentración (pomodoro o a mano)
        except Exception as e:
            self.log('Concentración: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_clima(ahora)                      # 29-10: aviso automático de lluvia (21-23 h)
        except Exception as e:
            self.log('Aviso de clima: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_encargos(ahora)                   # 04-11: encargos de proyectos (2 días antes y el día)
        except Exception as e:
            self.log('Encargos: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_semana(ahora)                     # 11-11: preparar la semana (1.er día hábil, semana.py)
        except Exception as e:
            self.log('Semana: %s' % str(e)[:120], 'a')
        self._vuelta_dia_1211(ahora)                       # 12-11: silencio en reuniones, cierre del día, almuerzo
        try:
            self._vuelta_volviste(ahora)                   # 12-11: "¡Volviste!" (volviste.py, cada 2 s)
        except Exception as e:
            self.log('¡Volviste!: %s' % str(e)[:120], 'a')
        for _nom, _mod in (('Tareas automáticas', automatizaciones), ('Documentos', preguntar_docs),   # 12-11
                           ('Cámara', camara),                                                       # 12-11
                           ('Vulnerabilidades', vulnerabilidades),                                   # 19-11
                           ('Sueño', suena)):                                                        # 25-11
            try:
                if _mod is not None:
                    _mod.tick(self, ahora)
            except Exception as e:
                self.log('%s: %s' % (_nom, str(e)[:120]), 'a')
        try:
            self._vuelta_trabajo(ahora)                    # 05-11: preparar reuniones (+ Chat si no hay encargos)
        except Exception as e:
            self.log('Preparar reunión: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_horas(ahora)                      # 05-11: registro de horas (1 mirada cada 30 s)
        except Exception as e:
            self.log('Horas: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_diario_claude(ahora)                # 11-11: diario propio de Claude (23:30 o al día siguiente)
        except Exception as e:
            self.log('Diario de Claude: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_frases_anime(ahora)               # 12-11: oído del anime solo mientras suena un video
        except Exception as e:
            self.log('Frases del anime: %s' % str(e)[:120], 'a')
        if self.vigilante is not None and self.cfg('precios_vigilar', True):
            if ahora >= self._prox_precios:
                self._prox_precios = ahora + 60            # se mira 1 vez por minuto si toca
                cada = float(self.cfg('precios_cada_h', 6) or 6)
                if (ahora - self._inicio >= ESPERA_PRIMERA_REVISION_S and not self._revisando
                        and self.vigilante.toca_revisar(cada)):
                    threading.Thread(target=self._revisar_precios, daemon=True, name='precios').start()
            if self._avisos_precio and self._libre_aviso():
                self.decir_aviso(self._avisos_precio.pop(0))   # 02-12: aviso (después de tu pedido)
        if juegos_gratis is not None and self.cfg('juegos_gratis', True) and hasattr(self, '_avisos_juegos'):
            if ahora >= self._prox_juegos:
                self._prox_juegos = ahora + 600           # se mira cada 10 min si ya toca la revisión del día
                if ahora - self._inicio >= ESPERA_PRIMERA_REVISION_S and not self._revisando_juegos:
                    threading.Thread(target=self._revisar_juegos, daemon=True, name='juegos_gratis').start()
            if self._avisos_juegos and self._libre_aviso():      # libre = sin hablar, sin juego y despierta
                self.decir_aviso(self._avisos_juegos.pop(0))   # 02-12: aviso (después de tu pedido)
        if certiprof is not None and self.cfg('certiprof', True) and hasattr(self, '_avisos_certiprof'):
            if ahora >= self._prox_certiprof:
                self._prox_certiprof = ahora + 600         # se mira cada 10 min si ya toca la revisión del día
                if ahora - self._inicio >= ESPERA_PRIMERA_REVISION_S and not self._revisando_certiprof:
                    threading.Thread(target=self._revisar_certiprof, daemon=True, name='certiprof').start()
            if self._avisos_certiprof and self._libre_aviso():
                self.decir_aviso(self._avisos_certiprof.pop(0))
        try:
            self._vuelta_aires(ahora)                      # 11-11: ofertas de aires (cada 2 días, Haiku)
        except Exception as e:
            self.log('Aires ofertas: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_productos(ahora)                  # 16-11: "Mis productos" (Haiku máx. 1 cada 10 min)
        except Exception as e:
            self.log('Mis productos: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_steam(ahora)                      # 02-12: "Terminó de descargarse X" (lee los .acf, 1/min)
        except Exception as e:
            self.log('Steam local: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_actualizaciones(ahora)           # 11-11: actualizaciones pendientes (1 vez al día, solo lee)
        except Exception as e:
            self.log('Actualizaciones: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_lanzamientos(ahora)               # 12-11: lanzamientos nuevos (MusicBrainz, 1 vez al día)
        except Exception as e:
            self.log('Lanzamientos: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_capitulos(ahora)                  # 02-12: capítulos nuevos de Crunchyroll (AniList, desde 18:00)
        except Exception as e:
            self.log('Capítulos nuevos: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_iniciativa(ahora)                 # 11-11: Claude habla por su cuenta (local, 0 tokens)
        except Exception as e:
            self.log('Iniciativa: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_palabra_dia(ahora)                # 11-11: palabra japonesa del día (1 vez al día, local)
        except Exception as e:
            self.log('Palabra del día: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_wrapped(ahora)                    # 12-11: Claude Wrapped (consolida y, el día 1, lo ofrece)
        except Exception as e:
            self.log('Wrapped: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_ropa_clima(ahora)                 # 11-11: la chibi se viste según el clima (local)
        except Exception as e:
            self.log('Ropa clima: %s' % str(e)[:120], 'a')
        try:
            self._vuelta_una_mas(ahora)                    # 11-11: "una más y me acuesto" (local, 0 tokens)
        except Exception as e:
            self.log('Una más: %s' % str(e)[:120], 'a')

    # ------------------------------------------------------------ 11-11: "una más y me acuesto" (una_mas.py)
    def _um(self):
        """una_mas.UnaMas (se crea una vez; en pruebas, archivo en tmp\\prueba_una_mas y sin engancharse a LoL)."""
        o = getattr(self, '_um_obj', None)
        if o is None and una_mas is not None:
            prueba = getattr(self.J, 'EN_PRUEBA', False)
            arch = (os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_una_mas', 'una_mas.json') if prueba
                    else una_mas.ARCHIVO)

            def contexto():
                try:
                    return self.J.personaje_actual(), self.J.estilo_actual(), self.J.idioma_personaje()
                except Exception:
                    return 'claude', 'normal', 'es'
            def decir_solo_pc(tx):
                # 13-11 (_antes_lolcelu): el aviso de "una más" (ligado a partidas) no va al celular
                try:
                    self.J.marcar_solo_pc(tx)
                except Exception:
                    pass
                self.decir(tx, recordar=False)
            o = self._um_obj = una_mas.UnaMas(cfg=self.cfg, decir=decir_solo_pc,
                                              contexto=contexto, libre=self._um_libre, log=self.log, archivo=arch,
                                              registrar=not prueba)
        return o

    def _um_libre(self):
        """Puede hablar aunque esté el modo juego (es justo entre partidas): como los comentarios de LoL."""
        try:
            libre = self.J._lol_libre({'claudia': self.j})
        except Exception:
            libre = False
        return libre and not self.concentrado() and not self._transmitiendo()

    def _um_tras_aviso(self):
        o = getattr(self, '_um_obj', None)
        return bool(o is not None and o.tras_aviso())

    def _una_mas(self, t):
        if una_mas is None:
            return False
        que = una_mas.entender(t, self._um_tras_aviso())
        if not que:
            return False
        o = self._um()
        self.log('Una más: %s (voz)' % que, 'g')
        if que == 'una_mas':
            self.decir(o.dijo_una_mas(), recordar=False)
        elif que == 'silencio':
            self.decir(o.silenciar_hoy(), recordar=False)
        else:
            on = que == 'activar'
            try:
                if getattr(self.J, 'EN_PRUEBA', False):
                    self.J.CFG['una_mas'] = on             # pruebas: solo en memoria
                else:
                    self.J.guardar_config(una_mas=on)
            except Exception as e:
                self.log('Una más: no pude guardar el ajuste (%s)' % e, 'a')
            if on:
                o.soltar_silencio()
            self.decir(una_mas.TXT_ACTIVAR if on else una_mas.TXT_DESACTIVAR, recordar=False)
        return True

    def _vuelta_una_mas(self, ahora):
        if una_mas is None or not self.cfg('una_mas', True):
            return
        if getattr(self.J, 'EN_PRUEBA', False) and not getattr(self, 'una_mas_en_prueba', False):
            return
        self._um().paso(ahora)

    # ------------------------------------------------------------ 11-11: ropa según el clima (ropa_clima.py)
    def _ropa(self):
        """ropa_clima.RopaClima compartida con Claudia (en pruebas claudia.py ya cambió ropa_clima.ARCHIVO a
 tmp\\prueba_ropa_clima)."""
        if ropa_clima is None:
            return None
        return ropa_clima.obj(cfg=self.cfg, log=self.log)

    def _ropa_clima_voz(self, t):
        if ropa_clima is None:
            return False
        que = ropa_clima.entender(t)
        if not que:
            return False
        return self.ropa_clima_poner(que == 'encender')

    def ropa_clima_poner(self, on, hablar=True):
        """Enciende/apaga la ropa según el clima (config "ropa_clima"). Encender también suelta la pausa del día."""
        on = bool(on)
        try:
            if getattr(self.J, 'EN_PRUEBA', False):
                self.J.CFG['ropa_clima'] = on              # pruebas: solo en memoria
            else:
                self.J.guardar_config(ropa_clima=on)
        except Exception as e:
            self.log('Ropa clima: no pude guardar el ajuste (%s)' % e, 'a')
        o = self._ropa()
        if o is not None and on:
            o.soltar_pausa()
            self._prox_ropa = 0.0                          # que mire el clima ya
        self.log('Ropa clima: %s (voz)' % ('encendida' if on else 'apagada'), 'g')
        if hablar:
            self.decir(ropa_clima.FRASE_ENCENDIDA if on else ropa_clima.FRASE_APAGADA)
        return True

    def _vuelta_ropa_clima(self, ahora):
        """Cada 10 min (encendida): mira el clima en otro hilo y actualiza la categoría (el cambio suave lo hace
 RopaClima.actualizar). Claudia la lee al publicar estado_vivo ("ropa_clima")."""
        if ropa_clima is None or not self.cfg('ropa_clima', True):
            return
        if ahora < getattr(self, '_prox_ropa', 0.0):
            return
        self._prox_ropa = ahora + 600
        if getattr(self.J, 'EN_PRUEBA', False):
            return
        h = getattr(self, '_hilo_ropa', None)
        if h is not None and h.is_alive():
            return

        def mirar():
            try:
                import clima
                self._ropa().actualizar(clima._datos(), time.time())
            except Exception as e:
                self.log('Ropa clima: no pude ver el clima (%s)' % str(e)[:100], 'a')
        self._hilo_ropa = threading.Thread(target=mirar, daemon=True, name='ropa_clima')
        self._hilo_ropa.start()

    def _vuelta_aires(self, ahora):
        """Cada 10 min mira si ya pasaron `aires_cada_dias` desde la última revisión (también tras tener el PC
 apagado); la revisión va en otro hilo, de 9 a 23 h y 5 min después de arrancar. El aviso por voz espera a
 que Claude esté libre (sin juego, despierta, sin concentración)."""
        if not self._aires_on():
            return
        if ahora >= getattr(self, '_prox_aires', 0.0):
            self._prox_aires = ahora + 600
            hora = dt.datetime.fromtimestamp(ahora).hour
            if (ahora - self._inicio >= ESPERA_PRIMERA_REVISION_S and 9 <= hora < 23
                    and not getattr(self, '_revisando_aires', False) and not getattr(self.J, 'EN_PRUEBA', False)
                    and aires_ofertas.toca_revisar(aires_ofertas.cargar_estado(), ahora,
                                                   float(self.cfg('aires_cada_dias', 2) or 2))):
                threading.Thread(target=self._aires_revisar, daemon=True, name='aires_ofertas').start()
        avisos = getattr(self, '_avisos_aires', None)
        if avisos and self._libre_aviso():
            self.decir_aviso(avisos.pop(0))                 # 02-12: aviso (después de tu pedido)

    # ------------------------------------------------------------ 11-11: palabra japonesa del día (palabra_dia.py)
    def _pal(self):
        """palabra_dia.PalabraDia (una vez; en pruebas el estado va a tmp\\prueba_palabra_dia, nunca a memoria\\)."""
        o = getattr(self, '_pal_obj', None)
        if o is None and palabra_dia is not None:
            if getattr(self.J, 'EN_PRUEBA', False):
                arch = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_palabra_dia', 'palabra_dia.json')
            else:
                arch = palabra_dia.ARCHIVO
            o = self._pal_obj = palabra_dia.PalabraDia(archivo=arch)
        return o

    def _pal_estilo(self):
        """12-11: config "palabra_dia_estilo": mezcla (día por medio) | formal | anime."""
        return palabra_dia.estilo_valido(self.cfg('palabra_dia_estilo', palabra_dia.ESTILO_DEFECTO))

    def _palabra_dia_voz(self, t):
        """Voz: "¿cuál es la palabra del día?", "otra palabra en japonés", "repite la palabra del día",
 "no me digas la palabra del día" / "activa la palabra del día" (config "palabra_dia": solo la de cada día
 sola; pedirla funciona siempre)."""
        if palabra_dia is None:
            return False
        que = palabra_dia.entender(t)
        if not que:
            return False
        if que in ('apagar', 'encender'):
            on = que == 'encender'
            try:
                if getattr(self.J, 'EN_PRUEBA', False):
                    self.J.CFG['palabra_dia'] = on         # pruebas: solo en memoria, nunca config.json
                else:
                    self.J.guardar_config(palabra_dia=on)
            except Exception as e:
                self.log('Palabra del día: no pude guardar el ajuste (%s)' % e, 'a')
            self.log('Palabra del día: %s (voz)' % ('encendida' if on else 'apagada'), 'g')
            self.decir(palabra_dia.FRASE_ENCENDIDA if on else palabra_dia.FRASE_APAGADA)
            return True
        if que.startswith('estilo:'):                      # 12-11: "palabras de anime" / "palabras formales"...
            est = palabra_dia.estilo_valido(que.split(':', 1)[1])
            try:
                if getattr(self.J, 'EN_PRUEBA', False):
                    self.J.CFG['palabra_dia_estilo'] = est  # pruebas: solo en memoria, nunca config.json
                else:
                    self.J.guardar_config(palabra_dia_estilo=est)
            except Exception as e:
                self.log('Palabra del día: no pude guardar el estilo (%s)' % e, 'a')
            self.log('Palabra del día: estilo %s (voz)' % est, 'g')
            self.decir(palabra_dia.FRASE_ESTILO[est])
            return True
        o = self._pal()
        if o is None:
            return False
        if que == 'otra':
            p, intro = o.otra(estilo=self._pal_estilo()), palabra_dia.INTRO_OTRA
        elif que == 'formal':                              # 12-11: "una palabra formal" / "enséñame algo formal"
            p, intro = o.otra(formal=True), palabra_dia.INTRO_FORMAL
        else:
            ya = o.ya_dicha()
            p = o.de_hoy(estilo=self._pal_estilo())
            intro = palabra_dia.INTRO_REPETIR if (que == 'repetir' and ya) else palabra_dia.INTRO_DIA
        if p is None:
            self.decir('No encontré mi lista de palabras japonesas.')
            return True
        if que not in ('otra', 'formal'):
            o.marcar_dicha()                               # pedida = ya no la dice sola hoy
        self.log('Palabra del día (%s): %s = %s' % (que, p['romaji'], p['es']), 'g')
        self.decir_palabra(p, intro)
        return True

    def decir_palabra(self, p, intro, recordar=True):
        """Dice la palabra por trozos: el japonés con la voz japonesa del personaje (cola de la voz con su japonés,
 como las frases "japonés｜español"; el globo muestra japonés + español) y la explicación en español. Sin voz
 (modo texto) o si algo falla: una sola frase en español con el japonés dentro."""
        voz = getattr(self.j, 'voz', None)
        try:
            texto = (getattr(self.J, 'estado', None) or {}).get('voz') == 'texto'
        except Exception:
            texto = False
        if japones_historial is not None:                  # 16-11: una entrada legible en el historial
            tit = {palabra_dia.INTRO_OTRA: 'Otra palabra en japonés',
                   palabra_dia.INTRO_FORMAL: 'Palabra en japonés formal'}.get(intro, 'Palabra japonesa del día')
            self._hist_ja([es for es, _ in palabra_dia.partes(p, intro)] + [palabra_dia.texto_plano(p, intro)],
                          japones_historial.de_palabra(p, titulo=tit))
        if voz is None or texto or not hasattr(voz, 'textos') or not self.cfg('palabra_dia_voz_ja', True):
            self.decir(palabra_dia.texto_plano(p, intro), recordar=recordar, traducir=False)
            return
        for es, ja in palabra_dia.partes(p, intro):
            if ja:
                self._decir_ja(voz, es, ja)
            else:
                self.decir(es, recordar=recordar, traducir=False)   # en español aunque el personaje hable japonés

    def _decir_ja(self, voz, es, ja):
        """Un trozo en japonés aunque el personaje esté hablando en español (Voz._sintetizar: con japonés y voz edge
 -> Nanami + RVC; con voz propia VOICEVOX -> el japonés directo; si la voz no puede, dice el español)."""
        try:
            with voz.lock:
                voz.pendientes += 1
            voz.textos.put((voz.generacion, es, None, ja, False))
            self.log('Claudia: %s  [ja] %s' % (es, ja), 'c')
        except Exception:
            self.decir(es, recordar=False, traducir=False)

    def _palabra_dia_auto(self, intro='', ahora=None, noche=False):
        """La de hoy, sola, una vez al día. 19-11: noche=True = la de la noche (frase corta del personaje + "La
 palabra japonesa de esta noche es:"); el "día" cambia a las 05:00. -> True si la dijo."""
        if palabra_dia is None or not self.cfg('palabra_dia', True):
            return False
        o = self._pal()
        if o is None or o.ya_dicha(ahora):
            return False
        p = o.de_hoy(ahora, estilo=self._pal_estilo())
        if p is None:
            return False
        o.marcar_dicha(ahora)
        self.log('Palabra del día (%s): %s = %s' % ('noche' if noche else 'sola', p['romaji'], p['es']), 'm')
        if noche:
            try:
                estilo = self._ini_estilo() if iniciativa is not None else 'normal'
            except Exception:
                estilo = 'normal'
            self.decir(palabra_dia.frase_noche(estilo), recordar=False, traducir=False)
            intro = intro or palabra_dia.INTRO_NOCHE
        self.decir_palabra(p, intro or palabra_dia.INTRO_DIA, recordar=False)
        self._kanji_dia_auto(p, rutina=bool(intro), ahora=ahora)   # 12-11: y el kanji del día (config "kanji_dia")
        self._frases_anime_repaso_auto()                 # 12-11: a veces, una frase de anime que guardaste
        return True

    def _palabra_freno(self, ahora):
        """19-11: motivo para no decirla sola ahora (o None). Ya no espera una charla: basta el PC en uso
 (≤ palabra_dia_ausente_min sin tocar nada), que no estén hablando justo ahora (≥ 20 s) y nunca con juego (espera
 a que termine), transmisión, concentración, reunión, modo espera, Claude ocupada, clase, video a pantalla
 completa, celular o muda."""
        ult = float(getattr(self.j, 'ultima_actividad', 0) or 0)
        if ahora - ult < 20:
            return 'recién hablaron'
        if iniciativa is not None:
            ctx = self._contexto_iniciativa(ahora)
            for k in ('juego', 'transmision', 'concentracion', 'reunion', 'espera', 'ocupada', 'sensei',
                      'pantalla_completa', 'viendo_video', 'celular', 'muda'):
                if ctx.get(k):
                    return k
            if float(ctx.get('inactivo_s') or 0) >= float(self.cfg('palabra_dia_ausente_min', 5) or 5) * 60:
                return 'PC sin uso'
            return None
        if self._en_juego():
            return 'juego'
        return None if self._libre() else 'ocupada'

    def _vuelta_palabra_dia(self, ahora):
        """Cada 30 s. 19-11: 1 vez por NOCHE, entre "palabra_dia_hora" (22:00) y "palabra_dia_hasta" (01:30), la
 primera vez que no hay freno; pasada la ventana sin poder, esa noche se salta (no se pasa a la mañana)."""
        if palabra_dia is None or not self.cfg('palabra_dia', True):
            return
        if ahora < getattr(self, '_prox_pal', 0.0):
            return
        self._prox_pal = ahora + 30
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('palabra_dia_en_prueba', False):
            return
        if ahora - getattr(self, '_inicio', 0.0) < 120:
            return
        o = self._pal()
        if o is None or o.ya_dicha(ahora):
            return
        if not palabra_dia.en_noche(self.cfg('palabra_dia_hora', palabra_dia.HORA_DEFECTO),
                                    self.cfg('palabra_dia_hasta', palabra_dia.HASTA_DEFECTO), ahora):
            return
        freno = self._palabra_freno(ahora)
        if freno:
            if freno != getattr(self, '_pal_freno_log', None):     # el motivo, una vez (sin llenar el registro)
                self._pal_freno_log = freno
                self.log('Palabra de la noche: espero (%s)' % freno, 'g')
            return
        self._palabra_dia_auto(ahora=ahora, noche=True)

    # ------------------------------------------------------------ 12-11: japonés extra (keigo, ejemplos, kanji)
    def _japones_extra_reconoce(self, t):
        """Solo mira (para reconoce/compuestas): ¿es de keigo, frases de ejemplo o kanji del día?"""
        try:
            if keigo is not None and keigo.entender(t):
                return True
            if ejemplos_ja is not None and ejemplos_ja.entender(t, ejemplos_ja.existe):
                return True
            if kanji_dia is not None and kanji_dia.entender(t, lambda w: bool(kanji_dia.kanji_de(w)[1])):
                return True
        except Exception:
            pass
        return False

    def _modo_texto(self):
        try:
            return (getattr(self.J, 'estado', None) or {}).get('voz') == 'texto'
        except Exception:
            return False

    def _hist_ja(self, hablados, mostrado):
        """16-11 (japones_historial.py): lo que se va a decir por trozos queda como UNA entrada legible (varias líneas)
 en el historial y el celular (claudia.registrar_mostrado; config "historial_japones"). Nunca falla."""
        if not mostrado or not self.cfg('historial_japones', True):
            return False
        f = getattr(self.J, 'registrar_mostrado', None)
        if f is None:
            return False
        try:
            return bool(f([h for h in hablados if h], mostrado))
        except Exception as e:
            self.log('Japonés en el historial: %s' % e, 'a')
            return False

    def _decir_partes_ja(self, trozos, plano, recordar=True, hist=None):
        """Trozos [(español, japonés)]: los con japonés suenan con la voz japonesa del personaje (globo: japonés +
 romaji según la ayuda de lectura + español); los otros en español. Sin voz o en modo texto: una frase.
 16-11: el historial recibe una sola entrada legible (hist, o la armada desde los trozos)."""
        if japones_historial is not None:
            try:
                mostrado = hist or japones_historial.de_trozos(trozos)
            except Exception:
                mostrado = ''
            self._hist_ja([es for es, _ in trozos] + [plano], mostrado)
        voz = getattr(self.j, 'voz', None)
        if voz is None or self._modo_texto() or not hasattr(voz, 'textos'):
            self.decir(plano, recordar=recordar, traducir=False)
            return
        for es, ja in trozos:
            if ja:
                self._decir_ja(voz, es, ja)
            else:
                self.decir(es, recordar=recordar, traducir=False)

    # ------------------------------------------------------------ 12-11 (idea 13): frases del anime (frases_anime.py)
    def _fa_oido(self):
        o = getattr(self, '_fa_oido_obj', None)
        if o is None and frases_anime is not None:
            ac = getattr(self.J, 'avatar_control', None)
            lanzar = None
            if ac is not None and hasattr(ac, 'popen_en_job'):
                lanzar = lambda args, **kw: ac.popen_en_job(args, log=lambda m: self.log('Frases del anime: ' + m, 'a'),
                                                            **kw)
            o = self._fa_oido_obj = frases_anime.Oido(lanzar=lanzar, log=self.log)
        return o

    def _vuelta_frases_anime(self, ahora):
        """Cada 5 s: el oído (oido_anime.py) escucha solo mientras suena un video en Brave (tmp\\musica.json)."""
        if frases_anime is None or ahora - getattr(self, '_fa_vuelta_t', 0.0) < 5:
            return
        self._fa_vuelta_t = ahora
        permitido = bool(self.cfg('frases_anime', True)) and bool(self.cfg('frases_anime_oido', True))
        o = getattr(self, '_fa_oido_obj', None)
        if not permitido and o is None:
            return
        hay = frases_anime.video_sonando(ahora)
        if hay and permitido:                    # 04-12 (_antes_videos): solo anime de verdad, no cualquier video
            oido = self._fa_oido()
            manual = bool(viendo_video is not None and viendo_video.MANUAL.activo)
            hay, motivo = frases_anime.anime_sonando(getattr(self.J, 'pc', None), manual=manual,
                                                     pedido=ahora < getattr(oido, 'pedido_hasta', 0.0),
                                                     solo_anime=bool(self.cfg('frases_anime_solo_anime', True)),
                                                     ahora=ahora)
            if hay != getattr(self, '_fa_anime_ant', None):
                self._fa_anime_ant = hay
                if not hay:
                    self.log('Frases del anime: suena un video que no parece anime (%s): no lo escucho' % motivo, 'g')
                else:
                    self.log('Frases del anime: suena anime (%s)' % motivo, 'g')
        self._fa_oido().vuelta(hay, permitido, ahora)

    def _frases_anime_voz(self, t):
        """"Claude, guarda esta frase" / "¿qué frases guardé?" / "léeme una frase guardada" / "repásame las frases de
 Frieren" / "borra la última frase"."""
        if frases_anime is None:
            return False
        r = frases_anime.entender(t)
        if not r:
            return False
        accion, dato = r
        if not self.cfg('frases_anime', True):
            self.decir(frases_anime.FRASE_APAGADA)
            return True
        self.log('Frases del anime: %s%s' % (accion, (' (%s)' % dato) if dato else ''), 'g')
        if accion == 'guardar':
            if self._a_distancia():
                self.decir(frases_anime.FRASE_DISTANCIA)
                return True
            t_orden = time.time()
            self._en_hilo(self._fa_guardar, t_orden)
            return True
        frases = frases_anime.todas()
        if accion == 'listar':
            texto = frases_anime.resumen(frases)
            if frases:
                u = frases[-1]
                self.decir(texto, recordar=False, traducir=False)
                self._decir_partes_ja(frases_anime.partes_frase(u, 'La última:'), frases_anime.texto_plano(u, 'La última:'),
                                      recordar=False)
            else:
                self.decir(texto)
            return True
        if accion == 'borrar':
            x = frases_anime.borrar_ultima()
            if x is None:
                self.decir(frases_anime.FRASE_NINGUNA)
            else:
                d = frases_anime.donde(x, corto=True)
                self.decir('Listo, borré la última frase%s: %s' % ((' (de %s)' % d) if d else '', x.get('ja', '')),
                           recordar=False, traducir=False)
            return True
        if not frases:
            if accion == 'una' or (accion == 'repasar' and not dato):   # 04-12: sin frases propias, una célebre
                try:
                    for i, x in enumerate(frases_anime.clasica(1 if accion == 'una' else 2)):
                        intro = frases_anime.intro_clasica(x, primera=(i == 0))
                        self._decir_partes_ja(frases_anime.partes_frase(x, intro), frases_anime.texto_plano(x, intro),
                                              recordar=False)
                    return True
                except Exception as e:
                    self.log('Frases del anime (célebres): %s' % str(e)[:120], 'a')
            self.decir(frases_anime.FRASE_NINGUNA)
            return True
        if accion == 'repasar' and dato:
            sel = frases_anime.de_anime(frases, dato)
            if not sel:
                nombres = sorted({x.get('anime') for x in frases if x.get('anime')})
                self.decir('No tengo frases guardadas de %s.%s' % (dato, (' Tengo de: %s.' % ', '.join(nombres[:5]))
                                                                    if nombres else ''))
                return True
            frases = sel
        n = 1 if accion == 'una' else max(1, min(8, int(self.cfg('frases_anime_repaso_max', 5) or 5)))
        elegidas = frases_anime.para_repasar(frases, n)
        if accion == 'repasar':
            self.decir('Repasemos %d frase%s%s.' % (len(elegidas), '' if len(elegidas) == 1 else 's',
                                                  (' de %s' % elegidas[0].get('anime')) if dato and
                                                  elegidas[0].get('anime') else ''), recordar=False)
        for x in elegidas:
            self._decir_partes_ja(frases_anime.partes_frase(x), frases_anime.texto_plano(x), recordar=False)
        try:
            frases_anime.marcar_repaso([x.get('id') for x in elegidas])
        except Exception:
            pass
        return True

    def _fa_guardar(self, t_orden):
        """En un hilo: (a) subtítulo japonés visible, (b) Whisper sobre lo que sonó, (c) último "¿qué dice esto?"."""
        F = frases_anime
        oido = self._fa_oido()
        audio, t_fin = oido.pedir_audio() if oido is not None else (None, None)   # primero: antes de que Claude hable
        pc = getattr(self.J, 'pc', None)
        ext = None
        try:
            ext = pc._ext() if pc is not None and hasattr(pc, '_ext') else None
        except Exception:
            ext = None
        p = F.leer_pestana(ext, pc)
        if p.get('necesita_recargar') and not getattr(self, '_fa_aviso_recargar', False):
            self._fa_aviso_recargar = True
            self.log('Frases del anime: la extensión de Brave no conoce "subtitulo": falta recargarla', 'a')
        ja, fuente, seg_frase, sub_es = '', '', None, ''
        sub = p.get('sub') or ''
        if sub and F.tiene_japones(sub):
            ja, fuente = sub, 'subtitulos'
            if p.get('pos') is not None:
                seg_frase = p['pos'] - max(0.0, time.time() - p['t'])
        else:
            sub_es = sub
        if not ja and audio is not None and len(audio) > 16000:
            stt = getattr(self.j, 'stt', None)
            if stt is not None:
                try:
                    t0 = time.time()
                    segs = F.transcribir(stt, audio)
                    txt, ini_abs = F.elegir_segmentos(segs, len(audio) / 16000.0, t_fin, t_orden)
                    self.log('Frases del anime: Whisper %.1f s, %d trozos -> %s' % (time.time() - t0, len(segs),
                                                                                  (txt or '-')[:80]), 'g')
                    if txt:
                        ja, fuente = txt, 'audio'
                        if p.get('pos') is not None:
                            seg_frase = p['pos'] - max(0.0, p['t'] - ini_abs)
                except Exception as e:
                    self.log('Frases del anime: Whisper falló (%s)' % str(e)[:120], 'a')
        if not ja and getattr(self, '_qd_texto', '') and time.time() - getattr(self, '_qd_t', 0.0) < F.QUE_DICE_VALE_S:
            ja, fuente = self._qd_texto, 'que_dice'
        if not ja:
            if oido is not None and not oido.vivo() and self.cfg('frases_anime_oido', True):
                try:
                    oido.abrir(pedido=True)      # 04-12: lo pediste: escucha este video aunque no parezca anime
                except TypeError:                # oído viejo/falso sin "pedido"
                    oido.abrir()
                return F.FRASE_SIN_OIDO
            return F.FRASE_SIN_FRASE
        info = F.parse_titulo(p.get('titulo') or '')
        es = (getattr(self, '_qd_trad', '') if fuente == 'que_dice' else '') or F.traducir(ja)
        x = F.nuevo_registro(ja, es=es, romaji=F.romaji(ja), anime=info['anime'], temporada=info['temporada'],
                             capitulo=info['capitulo'], seg=seg_frase, fuente=fuente, sitio=p.get('sitio', ''),
                             subtitulo_es=sub_es)
        F.guardar(x)
        self.log('Frases del anime: guardada (%s) %s | %s' % (fuente, ja[:80], F.donde(x)), 'm')
        self._decir_partes_ja(F.partes_frase(x, 'Guardada.'), F.texto_plano(x, 'Guardada:'), recordar=False)
        return ''

    def _frases_anime_repaso_auto(self):
        """Bonus: tras la palabra del día, a veces (frases_anime_repaso_prob, 0.35) repasa una frase guardada."""
        try:
            if frases_anime is None or not self.cfg('frases_anime', True):
                return False
            import random
            prob = float(self.cfg('frases_anime_repaso_prob', 0.35) or 0)
            if prob <= 0 or random.random() >= prob:
                return False
            fr = frases_anime.todas()
            if not fr:
                return False
            x = frases_anime.para_repasar(fr, 1)[0]
            intro = 'Y repasemos una frase que guardaste%s:' % ((' de %s' % x['anime']) if x.get('anime') else '')
            self._decir_partes_ja(frases_anime.partes_frase(x, intro), frases_anime.texto_plano(x, intro),
                                  recordar=False)
            frases_anime.marcar_repaso([x.get('id')])
            return True
        except Exception as e:
            self.log('Frases del anime (repaso): %s' % str(e)[:120], 'a')
            return False

    def _pj_globo(self):
        try:
            return str(self.J.personaje_actual() or '')
        except Exception:
            return ''

    def _keigo_voz(self, t):
        """"¿cómo digo 'voy mañana' en keigo?", "pásalo a formal: wakatta" (keigo.py: tabla local; si no, 1 Haiku)."""
        if keigo is None:
            return False
        w = keigo.entender(t)
        if not w:
            return False
        if not self.cfg('keigo', True):
            self.decir(keigo.FRASE_APAGADA)
            return True
        r = keigo.buscar(w)
        if r is not None:
            self.log('Keigo (local): %s -> %s' % (w[:40], r['tipo']), 'g')
            self._decir_partes_ja(keigo.partes(r, w), keigo.texto_plano(r))
            return True
        if not self.cfg('keigo_haiku', True) or getattr(self.j, 'claude', None) is None:
            self.decir(keigo.FRASE_NO_SE)
            return True
        self.log('Keigo: no está en la tabla, 1 Haiku (%s)' % w[:40], 'g')

        def trabajo():
            self.j.claude.preguntar(keigo.pedido_haiku(w), modelo='haiku', perfil='portapapeles')
        self.j._leer_aparte('Déjame pensarlo.', trabajo)
        return True

    def _ejemplos_ja_voz(self, t):
        """"dame un ejemplo con mairu", "¿cómo se usa 参る?" -> 1-3 frases reales de Tatoeba (local, sin internet)."""
        if ejemplos_ja is None:
            return False
        w = ejemplos_ja.entender(t, ejemplos_ja.existe)
        if not w:
            return False
        if not self.cfg('ejemplos_ja', True):
            self.decir(ejemplos_ja.FRASE_APAGADA)
            return True
        if not ejemplos_ja.hay_datos():
            self.decir(ejemplos_ja.FRASE_SIN_DATOS)
            return True
        try:
            n = max(1, min(3, int(self.cfg('ejemplos_ja_cuantos', 2) or 2)))
        except Exception:
            n = 2
        cab, ejs = ejemplos_ja.buscar(w, n)
        if not ejs:
            self.log('Ejemplos japonés: nada con %s' % w[:30], 'a')
            self.decir(ejemplos_ja.FRASE_NO_HAY % w)
            return True
        ro = ejemplos_ja.romaji_de(cab) if cab else ''
        if not ro and not ejemplos_ja._RE_JA.search(w):
            ro = w.lower()
        self.log('Ejemplos japonés: %s (%s) -> %s' % (cab or w, ro, ' | '.join(e['ja'] for e in ejs)), 'g')
        self._decir_partes_ja(ejemplos_ja.partes(cab or w, ro, ejs), ejemplos_ja.texto_plano(cab or w, ro, ejs))
        return True

    def _kd(self):
        """kanji_dia.KanjiDia (una vez; en pruebas el estado va a tmp\\prueba_kanji_dia, nunca a memoria\\)."""
        o = getattr(self, '_kd_obj', None)
        if o is None and kanji_dia is not None:
            if getattr(self.J, 'EN_PRUEBA', False):
                arch = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_kanji_dia', 'kanji_dia.json')
            else:
                arch = kanji_dia.ARCHIVO
            o = self._kd_obj = kanji_dia.KanjiDia(archivo=arch)
        return o

    def _kanji_trazos_ruta(self):
        if getattr(self.J, 'EN_PRUEBA', False):
            return os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_kanji_dia', 'kanji_trazos.json')
        return kanji_dia.TRAZOS

    def _kanji_ventana_ok(self):
        """21-11: ¿la ventanita del kanji se va a poder ver? No desde el celular, no sin Claude abierta y, transmitiendo,
 solo si hay otra pantalla además de la principal (main.js nunca la pone en la principal). Si no se puede ver,
 Claude no dice "míralos en la ventanita"."""
        if self._a_distancia():
            return False
        av = getattr(self.J, 'AVATAR', None)
        if av is None and not getattr(self.J, 'EN_PRUEBA', False):
            return False                                   # Claude cerrada (o avatar 2D): no hay ventanita
        try:
            if av is not None and hasattr(av, 'vivo') and not av.vivo():
                return False
        except Exception:
            pass
        if self._transmitiendo() and self._n_pantallas() < 2:
            return False
        return True

    @staticmethod
    def _n_pantallas():
        try:
            import ctypes
            return int(ctypes.windll.user32.GetSystemMetrics(80))      # SM_CMONITORS
        except Exception:
            return 1

    def _kanji_abrir_al_decir(self, hablados, kanjis, titulo):
        """21-11: la ventanita se abre JUSTO cuando Claude empieza a decir los trozos `hablados` (claudia.al_sonar), no
 al encolar la palabra + kanji (antes se cerraba sola antes de que Claude dijera "míralos en la ventanita")."""
        pj, sinp, ruta = self._pj_globo(), self._transmitiendo(), self._kanji_trazos_ruta()

        def abrir():
            kanji_dia.escribir_trazos(kanjis, pj=pj, titulo=titulo, sin_principal=sinp, ruta=ruta)
            self.log('Kanji: abro la ventanita (%s)' % ''.join(k.get('k', '') for k in kanjis if k), 'g')
        f = getattr(self.J, 'al_sonar', None)
        if f is None or not f(hablados, abrir):
            abrir()                                        # sin el enganche (Claudia viejo): como antes

    def _mostrar_kanji(self, i, intro, palabra=('', ''), titulo=''):
        """Dice el kanji (significado, lectura kun; 21-11 sin la on) y abre la ventanita con los trazos animados
 junto a Claude cuando lo dice (si se puede ver; si no, no la nombra)."""
        ventana = self._kanji_ventana_ok()
        trozos = kanji_dia.partes(i, intro, palabra, ventana=ventana)
        plano = kanji_dia.texto_plano(i, intro, palabra, ventana=ventana)
        if ventana:                                        # abre con el trozo "Significa ... míralos en la ventanita"
            clave = [es for es, _ in trozos if kanji_dia.VENTANITA in es] or [trozos[-1][0]]
            self._kanji_abrir_al_decir(clave + [plano], [i], titulo or 'Orden de trazos')
        hist = None
        if japones_historial is not None:                  # 16-11: kanji, lectura, trazos y ejemplo en el historial
            tit = {kanji_dia.INTRO_OTRO: 'Otro kanji', kanji_dia.INTRO_ESCRIBE: 'Así se escribe'}.get(
                intro, 'Kanji del día' if titulo == 'Kanji del día' else 'Kanji')
            hist = japones_historial.de_kanji(i, palabra, titulo=tit)
        self._decir_partes_ja(trozos, plano, hist=hist)

    def _kanji_preferidos(self, p=None):
        """Los kanji de la palabra del día de hoy (si sirven, el kanji del día es uno de ellos)."""
        try:
            p = p or (self._pal().de_hoy(estilo=self._pal_estilo()) if palabra_dia is not None else None)
            return [c for c in (p or {}).get('kana', '') if kanji_dia._RE_KANJI.match(c)]
        except Exception:
            return []

    def _kanji_dia_voz(self, t):
        """"kanji del día", "otro kanji", "repite el kanji del día", "¿cómo se escribe 参 / kizuna?",
 "no me muestres el kanji del día" / "activa el kanji del día" (config "kanji_dia": solo el automático)."""
        if kanji_dia is None:
            return False
        r = kanji_dia.entender(t, lambda w: bool(kanji_dia.kanji_de(w)[1]))
        if not r:
            return False
        que, dato = r
        if que in ('apagar', 'encender'):
            on = que == 'encender'
            self._guardar_cfg(kanji_dia=on)
            self.log('Kanji del día: %s (voz)' % ('encendido' if on else 'apagado'), 'g')
            self.decir(kanji_dia.FRASE_ENCENDIDO if on else kanji_dia.FRASE_APAGADO)
            return True
        if not kanji_dia.hay_datos():
            self.decir(kanji_dia.FRASE_SIN_DATOS)
            return True
        if que == 'escribe':
            pal, ks = kanji_dia.kanji_de(dato)
            if not ks:
                self.decir(kanji_dia.FRASE_NO_ESTA % dato)
                return True
            self.log('Kanji: cómo se escribe %s -> %s' % (dato[:30], ''.join(k['k'] for k in ks)), 'g')
            if len(ks) == 1:
                self._mostrar_kanji(ks[0], kanji_dia.INTRO_ESCRIBE, titulo=pal)
                return True
            ro = ejemplos_ja.romaji_de(pal) if ejemplos_ja is not None else ''
            sigs = '; '.join('%s, %s' % (k['k'], (k['es'] or k['en']).split(',')[0]) for k in ks)
            ventana = self._kanji_ventana_ok()             # 21-11: solo nombra la ventanita si se va a ver
            trozos = [('%s se escribe con %d kanji:' % (ro or pal, len(ks)), ''), (sigs, pal)]
            plano = '%s (%s) se escribe con %d kanji: %s.' % (pal, ro, len(ks), sigs)
            if ventana:
                trozos.append(('Míralos trazo por trazo en la ventanita.', ''))
                self._kanji_abrir_al_decir([sigs, plano], ks, pal)
            self._decir_partes_ja(trozos, plano)
            return True
        o = self._kd()
        if o is None:
            return False
        if que == 'otro':
            i, intro = o.otro(), kanji_dia.INTRO_OTRO
        else:
            ya = o.ya_dicho()
            i = o.de_hoy(preferidos=self._kanji_preferidos())
            intro = kanji_dia.INTRO_REPETIR if (que == 'repetir' and ya) else kanji_dia.INTRO_DIA
            if i is not None:
                o.marcar_dicho()
        if i is None:
            self.decir(kanji_dia.FRASE_SIN_DATOS)
            return True
        self.log('Kanji del día (%s): %s = %s' % (que, i['k'], i['es'] or i['en']), 'g')
        self._mostrar_kanji(i, intro, kanji_dia.palabra_con(i['k']),
                            titulo='Kanji del día' if que != 'otro' else 'Orden de trazos')
        return True

    def _kanji_dia_auto(self, p=None, rutina=False, ahora=None):
        """Tras la palabra del día dicha sola (una vez al día, desde el 19-11 en la noche; config "kanji_dia")."""
        if kanji_dia is None or not self.cfg('kanji_dia', True) or not kanji_dia.hay_datos():
            return False
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('kanji_dia_en_prueba', False):
            return False                                  # pruebas de otras funciones: no se cuela el kanji
        o = self._kd()
        if o is None or o.ya_dicho(ahora):
            return False
        i = o.de_hoy(ahora, preferidos=self._kanji_preferidos(p))
        if i is None:
            return False
        o.marcar_dicho(ahora)
        self.log('Kanji del día (solo): %s = %s' % (i['k'], i['es'] or i['en']), 'm')
        self._mostrar_kanji(i, kanji_dia.INTRO_RUTINA, kanji_dia.palabra_con(i['k']), titulo='Kanji del día')
        return True

    # ------------------------------------------------------------ 11-11: iniciativa (iniciativa.py, 0 tokens)
    def _ini(self):
        """iniciativa.Iniciativa (se crea una vez; en pruebas, archivo en tmp\\prueba_iniciativa, nunca memoria\\)."""
        o = getattr(self, '_ini_obj', None)
        if o is None and iniciativa is not None:
            if getattr(self.J, 'EN_PRUEBA', False):
                arch = os.path.join(getattr(self.J, 'BASE', '.'), 'tmp', 'prueba_iniciativa', 'iniciativa.json')
            else:
                arch = iniciativa.ARCHIVO
            o = self._ini_obj = iniciativa.Iniciativa(cfg=self.cfg, log=self.log, archivo=arch)
        return o

    def _ini_estilo(self):
        try:
            pj = self.J.personaje_actual()
        except Exception:
            pj = 'claude'
        try:
            est = self.J.estilo_actual()
        except Exception:
            est = 'normal'
        return iniciativa.estilo_de(pj, est)

    def _iniciativa(self, t):
        """Voz: "no me hables por tu cuenta" (apaga) / "puedes hablarme por tu cuenta" (enciende)."""
        if iniciativa is None:
            return False
        que = iniciativa.entender(t)
        if not que:
            return False
        return self.iniciativa_poner(que == 'encender', origen='voz')

    def iniciativa_poner(self, on, origen='voz', hablar=True):
        """Enciende o apaga la iniciativa (config "iniciativa"; también desde el menú de configuración)."""
        on = bool(on)
        try:
            if getattr(self.J, 'EN_PRUEBA', False):
                self.J.CFG['iniciativa'] = on              # pruebas: solo en memoria, nunca config.json
            else:
                self.J.guardar_config(iniciativa=on)
        except Exception as e:
            self.log('Iniciativa: no pude guardar el ajuste (%s)' % e, 'a')
        o = self._ini()
        if o is not None and on:
            o.soltar_callada()
        self.log('Iniciativa: %s (%s)' % ('encendida' if on else 'apagada', origen), 'g')
        if hablar and iniciativa is not None:
            tabla = iniciativa.FRASE_ENCENDIDA if on else iniciativa.FRASE_APAGADA
            self.decir(tabla.get(self._ini_estilo()) or tabla['normal'])
        return True

    def iniciativa_callate(self, n=''):
        """Asistente._detener al oír "cállate"/"silencio": justo tras un comentario suyo = callada hasta mañana; si no,
 `iniciativa_callate_min`. "cállate, no me hables por tu cuenta" (frase entera) = apagada."""
        o = self._ini()
        if o is None:
            return None
        if re.search(r'\bpor tu (?:propia )?cuenta\b|\bpor (?:tu )?iniciativa\b|\b(?:hables|hablar) sola\b', n or ''):
            self.iniciativa_poner(False, origen='cállate', hablar=False)
            return 'apagada'
        que = o.callate(time.time())
        self.log('Iniciativa: "cállate" -> sin comentarios %s' % (
            'hasta mañana' if que == 'hoy' else 'por %s min' % o.c('iniciativa_callate_min')), 'g')
        return que

    def _ini_laboral(self, hoy):
        lab = self.cfg('horas_laboral', None) or {}
        dias = lab.get('dias', [0, 1, 2, 3, 4]) if isinstance(lab, dict) else [0, 1, 2, 3, 4]
        if hoy.weekday() not in dias:
            return False
        try:
            import dia_a_dia
            return not dia_a_dia.es_feriado(hoy, self.cfg('feriados_extra', []) or [])
        except Exception:
            return True

    def _ini_reunion_ventana(self):
        """Ventana al frente de Teams/Zoom/Meet (horas.py la reconoce igual para el registro de horas)."""
        if horas is None:
            return False
        try:
            titulo, exe, ruta = horas.ventana_activa()
            return bool(horas.clasificar(titulo, exe, ruta).get('reunion'))
        except Exception:
            return False

    def _contexto_iniciativa(self, ahora):
        """Lo que ve Claudia ahora para los frenos de iniciativa.Iniciativa.freno (cada dato con su try)."""
        j, J = self.j, self.J

        def p(f, d=False):
            try:
                return f()
            except Exception:
                return d
        cu = getattr(j, 'cuidados', None)
        estado = getattr(J, 'estado', None) or {}
        return {
            'juego': self._en_juego(),
            'transmision': self._transmitiendo(),
            'concentracion': self.concentrado(),
            'espera': self._durmiendo(),
            'ocupada': p(lambda: bool(j._ocupado_para_cuidados() or getattr(j, 'cantando', False)
                                      or getattr(j, 'fase', 'esperando') != 'esperando'
                                      or getattr(j, 'pc_pendiente', None) is not None
                                      or getattr(j, 'confirmar_pendiente', None) is not None)),
            'sensei': p(lambda: bool(J.sensei_activa())),
            'celular': self._a_distancia(),
            'muda': bool(estado.get('muda')),
            'acostado': estado.get('modo_lugar') == 'acostado',
            'pantalla_completa': p(lambda: getattr(self, '_ini_pantalla_f', iniciativa.pantalla_completa)()),
            'viendo_video': self._viendo_video(),        # 02-12 (viendo_video.py): sin comentarios ni memes
            'reunion': p(lambda: bool(j._en_reunion())) or self._ini_reunion_ventana(),
            'inactivo_s': p(lambda: horas.segundos_inactivo() if horas is not None else 0.0, 0.0),
            'ultima_interaccion': max(float(getattr(j, 'ultima_actividad', 0) or 0),
                                      float(getattr(self, '_ini_ocupada_t', 0) or 0)),
            'ultimo_cuidado': float(getattr(cu, 'ultimo_aviso', -1e18)) if cu is not None else -1e18,
            'nota': self.nota_tipo(),                    # 12-11: nota del día (cansado/apurado = habla menos)
        }

    def _ini_fuentes(self, o, hoy, ahora, estilo, laboral):
        """{tema: función() -> (texto, clave) | None}, todas con datos ya guardados (0 tokens)."""
        ya = o.ya_dicho
        f = {}

        def env(r, tipo):
            return (iniciativa.envolver(r[0], estilo, tipo, o.azar), r[1]) if r else None
        if encargos is not None and self.cfg('encargos', True) and not self._sin_pega('encargos', ahora):   # 21-11
            f['encargo'] = lambda: env(iniciativa.fuente_encargo(self._ent().datos(), hoy, ya, laboral), 'recordar')
        if semaforo is not None and encargos is not None and self.cfg('semaforo_proyectos', True) \
                and not self._sin_pega('semaforo', ahora):        # 21-11: finde sin pega
            def sem():
                lista, h, alias = semaforo.desde_objetos(self._ent(), self._hor() if horas is not None else None,
                                                         None, self.cfg)
                return env(iniciativa.fuente_semaforo(lista, h, alias, ya), 'recordar')
            f['semaforo'] = sem
        clima = getattr(self.J, 'clima', None)
        if clima is not None:
            def cli():
                texto, clave, obs = iniciativa.fuente_clima(clima._datos(), o.e.get('clima'), hoy, ahora, ya)
                if obs:
                    o.guardar_clima(obs)
                return env((texto, clave), 'dato') if texto else None
            f['clima'] = cli
        if horas is not None and self.cfg('horas', True):
            def hrs():
                cu = getattr(self.j, 'cuidados', None)
                activos = cu is None or cu.modo() == 'activo'
                ses = cu.tiempo_sesion() if cu is not None else 0.0
                racha = int(getattr(cu, 'racha_inicio', 0) or 0) if cu is not None else None
                return env(iniciativa.fuente_horas(self._hor().totales(hoy, hoy), hoy, ya, activos, ses, racha),
                           'dato')
            f['horas'] = hrs
        mus = getattr(self.J, 'musica', None)
        if mus is not None:
            def musica_f():
                bailable = getattr(self.J, '_musica_bailable', None)
                if bailable is not None and not bailable():
                    return None
                return iniciativa.fuente_musica(mus.info_actual(), getattr(mus, '_vetado', lambda i: False),
                                                lambda c: ya(c, 12), estilo, o.azar)
            f['musica'] = musica_f
        if conversa is not None and _historial_chat is not None and o.c('conversa_retomar'):
            # 02-12 (conversa.py): "Oye, ¿y al final pudiste terminar el informe?" (lo que contaste hoy, >= 1 h)
            f['retomar'] = lambda: conversa.fuente_retomar(
                _historial_chat.leer(400), ahora, ya, o.contar_hoy('retomar', ahora),
                int(o.c('conversa_retomar_max_dia') or 0), float(o.c('conversa_retomar_espera_min') or 60),
                laboral and not self._sin_pega('trabajo', ahora), estilo, o.azar)
        f['personalidad'] = lambda: iniciativa.fuente_personalidad(estilo, o.e.get('frases') or [], o.azar)
        if nota_dia is not None and self.nota_tipo() == 'triste':      # 12-11: nota del día "triste" = ánimo
            f['personalidad'] = lambda: (nota_dia.frase_animo(o.azar, o.e.get('frases') or []),
                                         'animo|%s' % hoy.isoformat())
        # 11-11 (_antes_aburrida): llevas horas usando el PC sin hablarle (máx. aburrida_max_dia al día)
        f['aburrida'] = lambda: iniciativa.fuente_aburrida(
            o.esta_aburrida(self._charla_t(), ahora), estilo, o.e.get('frases') or [], o.aburrida_hoy(ahora),
            o.c('aburrida_max_dia'), hoy, o.azar)
        # 12-11 (_antes_claudedayo): "¡Claude da yo~!" (solo Claude, sin música/video sonando, máx. 2 al día)
        f['claudedayo'] = lambda: o.fuente_claudedayo('claude' if self._es_claude() else None, self._algo_sonando(),
                                                  ahora, hoy)
        # 24-11 (_antes_lalapipi): el meme "La La La Pi Pi Pi" por su cuenta (nada sonando, no acostada). 25-11 tarde
        # (_antes_lalapipi_claude): con Claude o Claude puestas; al azar Claude sola, Claude sola o el dúo (los que tengan audio)
        # y solo desde `lalapipi_sola_desde` ("18:00")
        if lalapipi is not None:
            f['lalapipi'] = lambda: o.fuente_lalapipi(
                self._pj_lalapipi(), self._algo_sonando(),
                (getattr(self.J, 'estado', None) or {}).get('modo_lugar') == 'acostado',
                [q for q in lalapipi.QUIENES if lalapipi.disponible(q)],
                ahora, hoy, self._charla_t())
        # 25-11 (_antes_maitake): "Maitake maitake guru guru guru" por su cuenta, SOLO desde `maitake_sola_desde` (18:00)
        if maitake is not None:
            f['maitake'] = lambda: o.fuente_maitake(
                self._pj_maitake(), self._algo_sonando(),
                (getattr(self.J, 'estado', None) or {}).get('modo_lugar') == 'acostado',
                [q for q in maitake.QUIENES if maitake.disponible(q)], ahora, hoy,
                self._charla_t())        # 26-11 (revisión): sin esto contaba "aburrida" aunque le hubieras hablado
        # 26-11 (_antes_memes): memes nuevos por su cuenta (uno al azar con su `<meme>_sola`), SOLO desde las 18:00
        if memes is not None:
            f['memes'] = lambda: o.fuente_memes(
                self._pj_lalapipi(), self._algo_sonando(),
                (getattr(self.J, 'estado', None) or {}).get('modo_lugar') == 'acostado', ahora, hoy,
                lambda k, d=True: self.cfg(k, d))
        # 25-11 (_antes_suena): la duda que quedó del sueño ("¿Sigues usando X o ya cambiaste a Y?"), 1 al día
        if suena is not None and self.cfg('suena', True) and self.cfg('suena_preguntar', True):
            f['sueno'] = lambda: suena.fuente_pregunta(hoy, self.cfg, suena._carpeta_fd(self))
        return f

    # ------------------------------------------------------------ 24-11: "La La La Pi Pi Pi" (lalapipi.py, 0 tokens)
    def _meme_sonar(self, voz, ruta, globo, nombre):
        """28-11 (_antes_meme_muda): suena el audio de un meme. En modo muda antes solo salía el globo y la chibi NO
 hacía el meme (28-11 13:05 "beam" escrito, Claude muda): ahora sale el globo y el audio corre a volumen 0
 (voz.reproducir_archivo silencio=True), así la chibi anima igual sin que se oiga nada."""
        # 30-11 (_antes_memes_celular): pedido desde la app del celular -> el audio del meme va al celular (como la
        # voz de Claude a distancia) y el PC lo hace en silencio (la chibi del PC y la del celular lo bailan igual).
        # Antes sonaba solo en el PC y en la app no se oía nada (30-11 18:21 "Meme" popipo desde el celular).
        if self._meme_al_celular(ruta, globo):
            callar_pc = True
            try:
                callar_pc = not self.cfg('celular_hablar_en_pc', False) or bool(
                    (getattr(self.J, 'estado', None) or {}).get('muda'))
            except Exception:
                pass
            try:
                voz.reproducir_archivo(ruta, silencio=callar_pc)
            except TypeError:                        # voz sin `silencio`
                voz.reproducir_archivo(ruta)
            self.log('%s: al celular%s' % (nombre, ' (en el PC sin sonido)' if callar_pc else ''), 'g')
            return 'suena'
        muda = False
        try:
            muda = bool((getattr(self.J, 'estado', None) or {}).get('muda'))
        except Exception:
            pass
        if muda:
            self.decir(globo, recordar=False, traducir=False)
            try:
                voz.reproducir_archivo(ruta, silencio=True)
            except TypeError:                        # voz sin `silencio`: nunca sonar en muda (queda solo el globo)
                return 'muda'
            self.log('%s: muda -> globo y animación sin sonido' % nombre, 'g')
            return 'muda'
        voz.reproducir_archivo(ruta)
        return 'suena'

    def _meme_al_celular(self, ruta, globo):
        """30-11: si el turno vino del celular (turno_a_distancia), manda el audio del meme a la app (evento "dice"
 con el globo y el audio en calidad de música). -> True si lo mandó."""
        try:
            if not self.J.turno_a_distancia():
                return False
            cel = getattr(self.J, 'CELULAR', None)
            if cel is None or not ruta or not os.path.exists(ruta):
                return False
            try:
                cel.dice(globo or '♪', ruta, musica=True)
            except TypeError:                        # servidor viejo sin `musica`
                cel.dice(globo or '♪', ruta)
            return True
        except Exception as e:
            self.log('Meme al celular: no pude mandarlo (%s)' % str(e)[:80], 'a')
            return False

    def _pj_lalapipi(self):
        """'claude' | 'claude' si el personaje puesto puede hacer el meme; None si no (o no se sabe)."""
        try:
            pj = self.J.personaje_actual()
        except Exception:
            return None
        return pj if pj in ('claude', 'claude') else None

    def lalapipi_hacer(self, origen='voz', quien=None):
        """Suena sonidos\\memes\\lalapipi_<claude|claude|duo>.wav por el camino de las canciones (voz.reproducir_archivo:
 "para" / "detente" lo corta; Claudia publica "lalapipi" en estado_vivo y la chibi anima). -> True si empezó.
 25-11 tarde: `quien` None = el personaje puesto (Claude o Claude); 'duo' = las dos; 'claude'/'claude' = esa (la
 iniciativa elige al azar)."""
        if lalapipi is None:
            return False
        pj = self._pj_lalapipi()
        if pj is None:
            self.decir(lalapipi.FRASE_OTRO_PJ, recordar=False)
            return False
        quien = quien if quien in lalapipi.QUIENES else pj   # 25-11 noche: + 'cuatro'
        if not lalapipi.disponible(quien):
            self.decir(lalapipi.FRASE_SIN_AUDIO, recordar=False)
            return False
        voz = getattr(self.j, 'voz', None)
        if voz is None or not hasattr(voz, 'reproducir_archivo'):
            return False
        try:
            self.j.voces_cancion = 'claude' if quien == 'cuatro' else quien   # chibi: Claude, Claude, dúo (las 4: lalapipi_4)
        except Exception:
            pass
        # 28-11: muda = globo + animación sin sonido (antes solo el globo, sin meme en la chibi)
        if self._meme_sonar(voz, lalapipi.AUDIOS[quien], lalapipi.TEXTO_GLOBO, 'La La La Pi Pi Pi') == 'muda':
            return True
        self.log('La La La Pi Pi Pi: suena %s (%s)' % (quien, origen), 'g')
        return True

    def _lalapipi_voz(self, t):
        """"Claude, haz el la la la pi pi pi" / "canta el lalala pipipi" / "haz el pi pi pi" (config `lalapipi`).
 25-11 tarde: "hagan el la la la pi pi pi juntas" / "dúo del pi pi pi" = las dos."""
        if lalapipi is None or not self.cfg('lalapipi', True):
            return False
        q = lalapipi.pedido(t)
        if q is None:
            return False
        # 25-11 noche (_antes_meme): "con todas" / "las cuatro" sueltos no se toman si Claude espera una respuesta
        if q == 'cuatro' and lalapipi.suelto_cuatro(t) and (
                getattr(self.j, 'pc_pendiente', None) or getattr(self.j, 'confirmar_pendiente', None)):
            return False
        # "meme de Claude" / "la versión de Claude" = esa ('claude'/'claude'); 'solo' = el personaje puesto
        self.lalapipi_hacer('voz', q if q in ('duo', 'cuatro', 'claude', 'claude') else None)
        return True

    # ------------------------------------------------------------ 25-11: "Maitake maitake guru guru guru" (maitake.py)
    def _pj_maitake(self):
        """'claude' | 'claude' | 'claude' si el personaje puesto tiene su versión del maitake; None si no."""
        try:
            pj = self.J.personaje_actual()
        except Exception:
            return None
        return pj if maitake is not None and pj in maitake.PERSONAJES else None

    def maitake_hacer(self, origen='voz', quien=None):
        """Suena sonidos\\memes\\maitake_<claude|claude|claude|duo>.wav por el camino de las canciones
 (voz.reproducir_archivo: "para"/"detente" lo corta; Claudia publica "maitake" en estado_vivo y la chibi gira y
 rebota con hongos alrededor). `quien` None = el personaje puesto; 'duo' = Claude + Claude. -> True si empezó."""
        if maitake is None:
            return False
        pj = self._pj_maitake()
        if pj is None:
            self.decir(maitake.FRASE_OTRO_PJ, recordar=False)
            return False
        quien = quien if quien in maitake.QUIENES else pj
        if not maitake.disponible(quien):
            self.decir(maitake.FRASE_SIN_AUDIO, recordar=False)
            return False
        voz = getattr(self.j, 'voz', None)
        if voz is None or not hasattr(voz, 'reproducir_archivo'):
            return False
        try:
            self.j.voces_cancion = {'claude': 'claude', 'duo': 'duo'}.get(quien, 'claude')   # chibi: quién (dúo = Claude al lado)
        except Exception:
            pass
        # 28-11: muda = globo + animación sin sonido (antes solo el globo, sin meme en la chibi)
        if self._meme_sonar(voz, maitake.AUDIOS[quien], maitake.TEXTO_GLOBO, 'Maitake') == 'muda':
            return True
        self.log('Maitake: suena %s (%s)' % (quien, origen), 'g')
        return True

    def _maitake_voz(self, t):
        """"haz el maitake" / "Claude, maitake" / "guru guru" / "el meme del maitake" / "hagan el maitake juntas"
 (config `maitake`). "pon maitake" / "la canción del maitake" NO (sigue a la música)."""
        if maitake is None or not self.cfg('maitake', True):
            return False
        q = maitake.pedido(t)
        if q is None:
            return False
        self.maitake_hacer('voz', q if q in maitake.QUIENES else None)
        return True

    # ------------------------------------------------------------ 26-11: memes nuevos (memes.py + meme_chibi.js)
    def memes_hacer(self, meme, variante, origen='voz'):
        """Suena sonidos\\memes\\<meme>_<variante>.wav por el camino de las canciones (voz.reproducir_archivo: "para"
 lo corta; Claudia publica "meme" en estado_vivo y la chibi anima con sus cuadros y efectos). -> True si empezó."""
        if memes is None:
            return False
        if self._pj_lalapipi() is None:
            self.decir(memes.FRASE_OTRO_PJ, recordar=False)
            return False
        if not memes.disponible(meme, variante):
            self.decir(memes.frase_falta(meme), recordar=False)
            return False
        voz = getattr(self.j, 'voz', None)
        if voz is None or not hasattr(voz, 'reproducir_archivo'):
            return False
        try:
            self.j.voces_cancion = 'duo' if variante in memes.DUOS else ('claude' if variante == 'claude' else 'claude')
        except Exception:
            pass
        # 28-11 (_antes_meme_muda): muda = globo + la chibi hace el meme SIN sonido. Antes solo salía el globo y la
        # chibi no hacía nada (28-11 13:05: "beam" escrito con Claude muda)
        if self._meme_sonar(voz, memes.audio(meme, variante), memes.CATALOGO[meme]['globo'],
                            'Meme %s %s' % (meme, variante)) == 'muda':
            self._meme_ultimo = meme
            return True
        self._meme_ultimo = meme
        self.log('Meme: suena %s %s (%s)' % (meme, variante, origen), 'g')
        return True

    def meme_pedido(self, meme, quien, origen='voz'):
        """"haz el beam" / "hagan el mesmerizer" / "Claude, el pan"...: elige la variante (quién) y lo hace."""
        pj = self._pj_lalapipi()
        if pj is None:
            self.decir(memes.FRASE_OTRO_PJ, recordar=False)
            return False
        v = memes.elegir_variante(meme, quien, pj)
        if v is None:
            # 26-11 noche: sin cuadros todavía = "Todavía no tengo las imágenes de X." (memes.frase_falta)
            self.decir(memes.frase_falta(meme), recordar=False)
            return False
        return self.memes_hacer(meme, v, origen)

    def meme_al_azar(self, quien='', origen='voz'):
        """"Claude, meme" / "haz el meme" / "otro meme": uno al azar entre TODOS los que estén listos (memes nuevos +
 La La La Pi Pi Pi + maitake si está encendido), sin repetir el último. quien 'duo' / 'claude' / 'claude' / ''."""
        import random as _r
        pj = self._pj_lalapipi()
        if pj is None:
            self.decir(memes.FRASE_OTRO_PJ, recordar=False)
            return False
        q = quien if quien in ('duo', 'claude', 'claude') else ''
        ops = [('memes', m, v) for m, v in memes.todos_listos(pj, q, lambda k, d=True: self.cfg(k, d))]
        if lalapipi is not None and self.cfg('lalapipi', True):
            lq = q or pj
            if lalapipi.disponible(lq):
                ops.append(('lalapipi', 'lalapipi', lq))
        if maitake is not None and self.cfg('maitake', True):
            mq = q or pj
            if mq in maitake.QUIENES and maitake.disponible(mq):
                ops.append(('maitake', 'maitake', mq))
        if not ops:
            self.decir('Todavía no tengo memes listos.', recordar=False)
            return False
        ult = getattr(self, '_meme_ultimo', '')
        otros = [o for o in ops if o[1] != ult] or ops
        tipo, meme, v = _r.choice(otros)
        self._meme_ultimo = meme
        if tipo == 'lalapipi':
            return self.lalapipi_hacer(origen, v)
        if tipo == 'maitake':
            return self.maitake_hacer(origen, v)
        return self.memes_hacer(meme, v, origen)

    def _memes_voz(self, t):
        """26-11: "Claude, lanza el Claude Claude Beam" / "haz el mesmerizer" / "Claude, mueve el puerro" / "Claude, el pan" /
 "haz el popipo" / "peléense el micrófono" ... (memes.pedido) y "Claude, meme" / "otro meme" = uno al azar.
 "meme todas juntas" / "con todas" siguen siendo el La La La Pi Pi Pi de las 4. Config `memes` y `<meme>`."""
        if memes is None or not self.cfg('memes', True):
            return False
        r = memes.pedido(t)
        if r is not None:
            meme, quien = r
            if not self.cfg(meme, True):
                return False
            self.meme_pedido(meme, quien, 'voz')
            return True
        if lalapipi is not None and self.cfg('memes_azar', True):
            n = memes.normalizar(t)
            if re.search(r'\bmemes?\b', n) and not re.search(r'\b(?:la|pi|lalala|pipipi|lalalapipipi)\b', n):
                q = lalapipi.pedido(t)
                if q is not None and q != 'cuatro':
                    self.meme_al_azar(q if q in ('duo', 'claude', 'claude') else '', 'voz')
                    return True
        return False

    # ------------------------------------------------------------ 12-11: "¡Claude da yo~!" (iniciativa.py, 0 tokens)
    def _es_claude(self):
        """True solo si el personaje actual es Claude (si no se puede saber: False, nunca lo dice otra)."""
        try:
            return self.J.personaje_actual() == 'claude'
        except Exception:
            return False

    def _apagalo_voz(self, t):
        """26-11 (_antes_frases_20261126): "apágalo" / "apágala" A SECAS (sin decir qué). Nunca cierra Claudia ni el
 PC: si suena música o un video = pausa (lo mismo que "pausa la música"); si no, pregunta qué apagar (0 tokens;
 antes iba al intérprete, que llegó a ofrecer "¿Te refieres a apágate?"). Lo que viene con nombre ("apaga la
 tele", "apágate") no pasa por aquí."""
        try:
            n = self.J.normalizar(t or '')
        except Exception:                        # pruebas con un J de mentira sin normalizar
            return False
        if not re.match(r'^(?:(?:ya|oye|claude|ahora|porfa|por favor)\s+)*(?:apagalo|apaguelo|apagala|apaguela)'
                        r'(?:\s+(?:porfa|por favor|ya|altiro))*$', n):
            return False
        if self._algo_sonando():
            try:
                if self.j.comando_local('pausa la música'):
                    self.log('Apágalo: suena algo -> pausa la música', 'g')
                    return True
            except Exception as e:
                self.log('Apágalo: no pude pausar (%s)' % str(e)[:80], 'a')
        self.log('Apágalo: sin nada sonando -> pregunto qué', 'g')
        self.decir('¿Qué apago? Dímelo con el nombre, por ejemplo: apaga la música, apaga la tele o apaga el '
                   'ventilador.')
        return True

    def _algo_sonando(self):
        """True si suena algo en Brave (música o video: tmp\\musica.json, lo escribe Claudia sin costo) o música en
 otra app (Spotify...). Ante la duda, False solo si no se pudo leer nada."""
        try:
            ruta = getattr(self.J, 'MUSICA_VIVA', None)
            if ruta:
                import json
                with open(ruta, encoding='utf-8') as fh:
                    if json.load(fh).get('sonando'):
                        return True
        except Exception:
            pass
        try:
            mus = getattr(self.J, 'musica', None)
            if (mus is not None and self.cfg('que_suena_todas_apps', True) and hasattr(mus, 'musica_en_otra_app')
                    and mus.musica_en_otra_app()):
                return True
        except Exception:
            pass
        return False

    def claude_da_yo_decir(self, despues=''):
        """Dice "ミクだよ〜!" con la voz japonesa de Claude (aunque hable en español; pre-grabada en cache_voz si ya
 está: suena enseguida; si el RVC arranca, la voz espera como siempre, sin voz cruda), globo "¡Claude da yo~! ♪" y
 la chibi saluda. `despues` = frase en español que sigue (la presentación)."""
        self._anim_chibi(iniciativa.ANIM_CLAUDE_DA_YO)
        voz = getattr(self.j, 'voz', None)
        try:
            solo_texto = (getattr(self.J, 'estado', None) or {}).get('voz') == 'texto'
        except Exception:
            solo_texto = False
        if voz is None or solo_texto or not hasattr(voz, 'textos'):
            self.decir(iniciativa.CLAUDE_DA_YO_ES + (' ' + despues if despues else ''), recordar=False, traducir=False)
            return
        if not self._dayo_original(voz):          # 28-11: el clip original si está; si no, la voz de Claude
            self._decir_ja(voz, iniciativa.CLAUDE_DA_YO_ES, iniciativa.CLAUDE_DA_YO_JA)
        if despues:
            self.decir(despues, recordar=False)

    def _dayo_original(self, voz):
        """28-11 (_antes_dayo_pedido): suena el AUDIO ORIGINAL "Claude dayo~" (sonidos\\memes\\claude_dayo.wav/.ogg) por
 la cola de la voz, como si fuera una frase ya grabada: globo "¡Claude da yo~! ♪" + japonés, boca de la chibi
 con el audio, muda/celular/llamada igual que una frase (volumen 0), "para" lo corta. El archivo no se borra.
 -> True si lo puso en la cola; False = no hay clip (o config `claude_da_yo_audio_original` false)."""
        ruta = iniciativa.audio_dayo(self.cfg('claude_da_yo_audio_original', True)) if hasattr(
            iniciativa, 'audio_dayo') else None
        if not ruta or not hasattr(voz, 'audios') or not hasattr(voz, 'texto_de'):
            return False
        sumado = False
        try:
            with voz.lock:
                voz.pendientes += 1
                sumado = True
            voz.texto_de[ruta] = iniciativa.CLAUDE_DA_YO_ES
            voz.__dict__.setdefault('ja_de', {})[ruta] = iniciativa.CLAUDE_DA_YO_JA
            voz.audios.put((voz.generacion, ruta, False))
        except Exception as e:
            self.log('Claude da yo: no pude poner el audio original (%s); va con su voz' % str(e)[:80], 'a')
            if sumado:
                try:
                    voz._listo()
                except Exception:
                    pass
            return False
        self.log('Claudia: %s  [ja] %s  (audio original %s)' % (iniciativa.CLAUDE_DA_YO_ES, iniciativa.CLAUDE_DA_YO_JA,
                                                                os.path.basename(ruta)), 'c')
        return True

    def _viendo_video_voz(self, t):
        """02-12 (viendo_video.py): "Claude, ¿qué me perdí?" / "dime los avisos" -> dice enseguida, como respuesta, los
 avisos guardados mientras veías un video (o postergados) en un resumen; si no hay, "No te perdiste nada"."""
        if viendo_video is None:
            return False
        if self._modo_anime_voz(t):              # 03-12: "modo anime" / "salir del modo anime" (a mano)
            return True
        if viendo_video._entender_perdi(t) is None:
            return False
        f = getattr(getattr(self.j, 'voz', None), 'avisos_guardados_resumen', None)
        texto = ''
        try:
            texto = f() if callable(f) else ''
        except Exception as e:
            self.log('Viendo video: %s' % str(e)[:120], 'a')
        if not isinstance(texto, str):
            texto = ''
        if not texto:
            self.log('Viendo video: me preguntaste qué te perdiste y no hay avisos guardados', 'g')
        self.decir(texto or viendo_video.NADA)
        return True

    def _modo_anime_voz(self, t):
        """03-12 (viendo_video.Manual; historial "Modo anime por voz"): "modo anime" / "voy a ver anime" / "modo serie"
 prende A MANO el modo viendo video (avisos guardados + solo tu voz estricto) aunque no se detecte un video;
 "salir del modo anime" / "ya terminé de ver" / "modo normal" (este solo con el modo puesto) lo apaga y dice los
 avisos guardados. Antes "modo anime" iba al intérprete, que lo tomaba como la personalidad genki (03-12 02:38)."""
        m = getattr(self.j, 'modo_anime', None)
        activo = bool(callable(m) and m())
        cual = viendo_video.entender_modo(t, activo=activo)
        if cual is None or not callable(m):
            return False
        try:
            pers = self.J.pers_activa()
        except Exception:
            pers = 'normal'
        if cual == 'on':
            ya = m(True)
            self.log('Viendo video: modo anime %s a mano ("%s")' % ('sigue puesto' if ya else 'puesto', t[:40]), 'g')
            self.decir(viendo_video.YA_ESTABA if ya else viendo_video.respuesta('on', pers))
            return True
        estaba = m(False)
        f = getattr(getattr(self.j, 'voz', None), 'avisos_guardados_resumen', None)
        texto = ''
        try:
            texto = f() if callable(f) else ''
        except Exception as e:
            self.log('Viendo video: %s' % str(e)[:120], 'a')
        if not isinstance(texto, str):
            texto = ''
        self.log('Viendo video: modo anime %s ("%s")' % ('quitado a mano' if estaba else 'no estaba puesto', t[:40]),
                 'g')
        base = viendo_video.respuesta('off', pers) if estaba else viendo_video.NO_ESTABA
        self.decir((base + ' ' + texto) if texto else base)
        return True

    def _claude_da_yo_voz(self, t):
        """"¿Quién eres?" / "preséntate" con el personaje Claude -> "¡Claude da yo~!" + presentación (0 tokens). Con otro
 personaje o con `claude_da_yo` apagado no la toma (sigue a Claude como antes)."""
        # 26-11 (_antes_frases_20261126): "Claude dayo" dicho por el usuario (claudia.log: iba al intérprete y salía
        # "¿qué día es hoy?") = Claude le contesta con su "¡Claude da yo~!", sin presentación
        # 28-11 (_antes_dayo_pedido): también pedido con verbo ("haz el Claude dayo"): iniciativa.entender_dayo
        if iniciativa is not None and self.cfg('claude_da_yo', True) and self._es_claude() and (
                iniciativa.entender_dayo(t or '') if hasattr(iniciativa, 'entender_dayo') else re.match(
                    r'^(?:(?:oye|ya|hola|claude|miko)\s+)*(?:claude|miko)?\s*da\s?yo\s*$',
                    iniciativa.normalizar(t or ''))):
            self.log('Claude da yo: me lo dijiste ("%s")' % str(t)[:40], 'g')
            self.claude_da_yo_decir()
            return True
        if iniciativa is None or not self.cfg('claude_da_yo', True) or not iniciativa.entender_presentacion(t):
            return False
        if not self._es_claude():
            return False
        try:
            est = self.J.estilo_actual()
        except Exception:
            est = 'normal'
        self.log('Claude da yo: presentación ("%s")' % str(t)[:60], 'g')
        self.claude_da_yo_decir(iniciativa.frase_presentacion(est))
        return True

    # ------------------------------------------------------------ 11-11: aburrida (iniciativa.py, 0 tokens)
    def _charla_t(self):
        """Última vez que le hablaste o la tocaste (Asistente.ultima_charla: atender y toques de la chibi)."""
        return float(getattr(self.j, 'ultima_charla', 0) or 0)

    def aburrida_visible(self):
        """Para estado_vivo "aburrida" (la chibi pone cara aburrida). Barato: solo mira lo ya calculado."""
        o = getattr(self, '_ini_obj', None)
        try:
            return bool(o is not None and o.esta_aburrida(self._charla_t()))
        except Exception:
            return False

    def _vuelta_aburrida(self, ahora):
        """Cada 30 s (desde _vuelta_iniciativa): suma el PC en uso sin hablarle; aburrida = suspiro bajito de vez en
 cuando (la frase va como tema 'aburrida' de la iniciativa)."""
        o = self._ini()
        if o is None:
            return
        try:
            inactivo = horas.segundos_inactivo() if horas is not None else 0.0
        except Exception:
            inactivo = 0.0
        en_uso = inactivo < float(o.c('iniciativa_ausente_min')) * 60
        cambio = o.contar_uso(ahora, en_uso, self._charla_t())
        if cambio == 'empezo':
            self.log('Aburrida: %g h de PC en uso sin que me hables; me aburrí' % float(o.c('aburrida_horas')), 'g')
        elif cambio == 'se_paso':
            self.log('Aburrida: se me pasó (me hablaste o me tocaste)', 'g')
        if not o.esta_aburrida(self._charla_t(), ahora) or not o.toca_suspiro(ahora):
            return
        if ahora < float(o.e.get('callada_hasta') or 0) or not o.activa():
            return
        motivo = o.freno_contexto(self._contexto_iniciativa(ahora), ahora)
        if motivo:
            self.log('Aburrida: no suspiro (%s)' % motivo, 'g')
            return
        self._aburrida_suspiro(float(o.c('aburrida_suspiro_vol') or 0.35))

    def _aburrida_suspiro(self, vol=0.35):
        """Suspiro bajito (el clip de sonidos de expresiones ya guardado en cache_voz\\efectos de la voz actual; solo
 Claude). Sin clip guardado no suena nada. -> True si sonó."""
        try:
            if self.J.personaje_actual() != 'claude':
                return False
        except Exception:
            pass
        estado = getattr(self.J, 'estado', None) or {}
        voz = str(estado.get('voz') or 'claudereal')
        if voz == 'texto' or estado.get('muda'):
            return False
        import glob
        base = os.path.join(getattr(self.J, 'BASE', '.'), 'cache_voz', 'efectos')
        rutas = [r for r in glob.glob(os.path.join(base, voz + '_*', 'suspiro.wav')) if '_sint_' not in r]
        if not rutas:
            return False
        ruta = max(rutas, key=os.path.getmtime)
        try:
            import pygame
            if not pygame.mixer.get_init():
                return False
            s = pygame.mixer.Sound(ruta)
            s.set_volume(max(0.05, min(1.0, float(vol))))
            s.play()
        except Exception as e:
            self.log('Aburrida: no pude suspirar (%s)' % str(e)[:100], 'a')
            return False
        try:
            self.J.EVENTO_VIVO.update(evento='suspiro', t_evento=time.time())     # la chibi se encoge un poco
        except Exception:
            pass
        self.log('Aburrida: suspiro', 'g')
        return True

    def _vuelta_iniciativa(self, ahora):
        """Cada 30 s: anota si Claude estuvo ocupada (el silencio cuenta desde ahí) y, si los frenos rápidos dejan
 (encendida, horario, tope, separación), arma el contexto y quizás habla en un hilo aparte."""
        if iniciativa is None:
            return
        if ahora < getattr(self, '_prox_ini', 0.0):
            return
        self._prox_ini = ahora + 30
        try:
            if self.j._ocupado_para_cuidados() or getattr(self.j, 'fase', 'esperando') != 'esperando':
                self._ini_ocupada_t = ahora
        except Exception:
            pass
        if getattr(self.J, 'EN_PRUEBA', False) and not self.cfg('iniciativa_en_prueba', False):
            return
        try:
            self._vuelta_aburrida(ahora)               # 11-11 (_antes_aburrida): horas de PC sin hablarle
        except Exception as e:
            self.log('Aburrida: %s' % str(e)[:120], 'a')
        if ahora - getattr(self, '_inicio', 0.0) < ESPERA_PRIMERA_REVISION_S:
            return
        o = self._ini()
        if o is None:
            return
        h = getattr(self, '_hilo_ini', None)
        if h is not None and h.is_alive():
            return
        # 26-11 (_antes_dayo_beam): "¡Claude da yo~!" espontáneo con su propia cita diaria (desde las 18:00)
        try:
            cita = o.claudedayo_cita(ahora)
            if cita is not None and getattr(self, '_md_cita_log', None) != round(cita):
                self._md_cita_log = round(cita)
                self.log('Claude da yo: el próximo toca desde las %s' % time.strftime('%H:%M', time.localtime(cita)),
                         'g')
            if o.claudedayo_toca(ahora):
                self._hilo_ini = threading.Thread(target=self._claudedayo_espontaneo, daemon=True, name='claudedayo')
                self._hilo_ini.start()
                return
        except Exception as e:
            self.log('Claude da yo: %s' % str(e)[:120], 'a')
        if o.freno_rapido(ahora):
            return
        self._hilo_ini = threading.Thread(target=self._iniciativa_hablar, daemon=True, name='iniciativa')
        self._hilo_ini.start()

    def _claudedayo_espontaneo(self, ahora=None, seguir=True):
        """26-11 (_antes_dayo_beam): llegó la cita del "¡Claude da yo~!" de hoy (iniciativa.claudedayo_cita, desde las
 18:00): lo dice si nada lo impide; si algo lo impide, anota el motivo en claudia.log (solo cuando cambia) y
 sigue esperando (se reintenta cada 30 s hasta `claude_da_yo_hasta`). Si no lo dijo y `seguir`, deja pasar la
 iniciativa normal en la misma vuelta. -> True si lo dijo."""
        o = self._ini()
        if o is None:
            return False
        ahora = ahora or time.time()
        try:
            pj = 'claude' if self._es_claude() else None
            dale, motivo = o.claudedayo_espontaneo(pj, self._algo_sonando(), self._contexto_iniciativa(ahora), ahora)
        except Exception as e:
            dale, motivo = False, 'error: %s' % str(e)[:80]
        if dale:
            self._md_motivo = None
            o.marcar('claudedayo', iniciativa.CLAUDE_DA_YO, o.claudedayo_clave(ahora), ahora)
            self.log('Claude da yo: espontáneo (%d de %s hoy)' % (o.contar_hoy('claudedayo', ahora),
                                                                o.c('claude_da_yo_max_dia')), 'm')
            self.claude_da_yo_decir()
            return True
        if motivo and motivo != getattr(self, '_md_motivo', None):
            self._md_motivo = motivo
            self.log('Claude da yo: me lo salto por ahora (%s); sigo esperando' % motivo, 'g')
        if seguir and not o.freno_rapido(ahora):
            self._iniciativa_hablar(ahora)
        return False

    def _iniciativa_hablar(self, ahora=None):
        """Revisa todos los frenos, elige el tema y lo dice (voz + globo + historial vía voz.decir). -> (tema, texto)
 o None."""
        o = self._ini()
        if o is None:
            return None
        ahora = ahora or time.time()
        motivo = o.freno(self._contexto_iniciativa(ahora), ahora)
        if motivo:
            if motivo != getattr(self, '_ini_motivo', None):
                self._ini_motivo = motivo
                self.log('Iniciativa: no hablo (%s)' % motivo, 'g')
            return None
        self._ini_motivo = None
        hoy = dt.date.fromtimestamp(ahora)
        laboral = self._ini_laboral(hoy)
        estilo = self._ini_estilo()
        r = o.elegir(self._ini_fuentes(o, hoy, ahora, estilo, laboral), ahora, laboral)
        if not r:
            return None
        tema, texto, clave = r
        # mientras armaba la frase pudo empezar a hablar, escuchar o abrirse un juego: se revisa otra vez
        motivo = o.freno(self._contexto_iniciativa(time.time()), ahora)
        if motivo:
            self.log('Iniciativa: me callé a último momento (%s)' % motivo, 'g')
            return None
        o.marcar(tema, texto, clave, ahora)
        self.log('Iniciativa (%s): %s' % (tema, texto.split('｜')[-1][:160]), 'm')
        if tema == 'claudedayo':                     # 12-11: siempre con la voz japonesa y la chibi saludando
            self.claude_da_yo_decir()
            return tema, texto
        if tema == 'sueno' and suena is not None:  # 25-11: duda del sueño; la respuesta la toma suena.responder
            pid = str(clave or '').split('|', 1)[-1]
            suena.marcar_hecha(pid, suena._carpeta_fd(self))
            self.decir(texto, recordar=False)
            self.j.pc_pendiente = ('suena', 'pregunta', time.time(), pid)
            return tema, texto
        if tema == 'memes' and memes is not None:  # 26-11: un meme nuevo entero (audio + cuadros + efectos), sin frase
            partes = str(clave or '').split('|')
            if len(partes) >= 5:
                self.memes_hacer(partes[3], partes[4], 'sola')
            return tema, texto
        if tema == 'maitake' and maitake is not None:   # 25-11: maitake entero (audio + giro + hongos), sin frase
            q = str(clave or '').rsplit('|', 1)[-1]
            self.maitake_hacer('sola', q if q in maitake.QUIENES else None)
            return tema, texto
        if tema == 'lalapipi':                     # 24-11: el meme entero (audio + animación), sin frase
            q = str(clave or '').rsplit('|', 1)[-1]  # 25-11 tarde: quién (claude/claude/duo) al final de la clave
            self.lalapipi_hacer('sola', q if q in lalapipi.QUIENES else None)
            return tema, texto
        self.decir(texto, recordar=False)          # voz.decir: también globo, historial y celular
        return tema, texto
