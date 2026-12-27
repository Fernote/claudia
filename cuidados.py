"""Cuidados: Claude se preocupa por ti mientras usas el PC.

Revisa cada ~30 s (en un hilo aparte, muy liviano):
 - tiempo frente al PC sin pausas (actividad real del teclado/mouse con GetLastInputInfo;
 más de 5 min sin tocar nada = pausa, y el contador vuelve a cero),
 - audio fuerte sostenido (volumen maestro + nivel real de salida del dispositivo predeterminado),
 - si sigue activo muy tarde en la noche,
 - recordatorio de agua / estirarse,
 - (opcional, apagado) pausa visual 20-20-20.
Respeta: reuniones en curso, mientras Claude habla o canta, pausas y silencio pedidos por el usuario,
y nunca más de un aviso cada 10 minutos.

Todo lo que mide (reloj, inactividad, audio, reunión) se puede inyectar: así las pruebas usan tiempos falsos.
"""
import random
import threading
import time

# ----------------------------------------------------------------- umbrales (se pueden cambiar en config.json, "cuidados")
DEFECTOS = {
    'pausa_min': 5,              # minutos sin tocar teclado/mouse = pausa (reinicia el contador)
    'pc_min': 120,               # primer aviso tras 2 h seguidas
    'pc_repetir_min': 45,        # y luego cada 45 min si sigue
    'agua': True,
    'agua_min': 90,              # agua / estirarse cada 90 min de actividad continua
    'vista': False,              # regla 20-20-20 (apagada por defecto)
    'vista_min': 20,
    'audio': True,
    'audio_min': 25,             # minutos de audio fuerte sostenido antes de avisar
    'audio_volumen_min': 65,     # % de volumen maestro desde el que se considera fuerte
    'audio_nivel_min': 0.15,     # nivel real de salida (0..1) desde el que hay sonido "de verdad"
    'audio_silencio': 0.02,      # bajo esto es silencio: no cuenta ni reinicia
    'audio_reinicio_min': 5,     # minutos seguidos de audio suave que reinician la cuenta
    'tarde': True,
    'tarde_desde': 1.0,          # 1:00 AM (horas decimales: 0.5 = 00:30)
    'tarde_hasta': 6.0,          # hasta las 6:00 AM
    'tarde_repetir_min': 60,
    'separacion_min': 10,        # máximo un aviso cada 10 min en total
    'revisar_cada_s': 30,
    'silencio_min': 30,          # "Claude, cállate / silencio": sin avisos por 30 min
    'corte_dia_h': 5,            # el "día" para contar el tiempo de hoy empieza a las 5:00 AM
}


# ----------------------------------------------------------------- mediciones reales de Windows
def segundos_inactivo():
    """Segundos desde la última tecla o movimiento del mouse (GetLastInputInfo)."""
    import ctypes

    class LASTINPUTINFO(ctypes.Structure):
        _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]
    li = LASTINPUTINFO()
    li.cbSize = ctypes.sizeof(LASTINPUTINFO)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li)):
        return 0.0
    ahora = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
    return ((ahora - li.dwTime) & 0xFFFFFFFF) / 1000.0


class MedidorAudio:
    """Volumen maestro (%) y nivel real de salida (pico 0..1) del dispositivo de reproducción predeterminado.
 Debe usarse siempre desde el mismo hilo (COM)."""

    def __init__(self):
        self.iniciado = False
        self.disp = None
        self.vol = None
        self.medidor = None
        self.desde = 0.0

    def _abrir(self):
        import comtypes
        if not self.iniciado:
            comtypes.CoInitializeEx(0)               # multihilo (como todo Claudia: evita caídas de COM)
            self.iniciado = True
        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        self.disp = AudioUtilities.GetSpeakers()
        self.vol = self.disp.EndpointVolume
        # QueryInterface y NO ctypes.cast: cast dejaba dos dueños para una sola referencia COM y el objeto se
        # liberaba dos veces cada 5 min (caídas de pythonw en _ctypes.pyd, 23-10-2026 06:42 y 14:52)
        self.medidor = self.disp._dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL,
                                               None).QueryInterface(IAudioMeterInformation)
        self.desde = time.time()

    def nombre(self):
        try:
            return self.disp.FriendlyName
        except Exception:
            return ''

    def medir(self, muestras=20, cada=0.1):
        """(volumen %, [picos]) o (None, []) si no se pudo. Vuelve a buscar el dispositivo cada 5 min
 (por si cambiaste de audífonos a parlantes)."""
        try:
            if self.medidor is None or time.time() - self.desde > 300:
                self._abrir()
            silenciado = bool(self.vol.GetMute())
            volumen = 0 if silenciado else round(self.vol.GetMasterVolumeLevelScalar() * 100)
            picos = []
            for _ in range(muestras):
                picos.append(float(self.medidor.GetPeakValue()))
                time.sleep(cada)
            return volumen, picos
        except Exception:
            self.medidor = None
            return None, []


# ----------------------------------------------------------------- frases
def duracion(seg):
    """'2 horas y 10 minutos', '1 hora', '45 minutos'."""
    m = int(round(seg / 60.0))
    h, m = divmod(m, 60)
    partes = []
    if h:
        partes.append('1 hora' if h == 1 else '%d horas' % h)
    if m or not h:
        partes.append('1 minuto' if m == 1 else '%d minutos' % m)
    return ' y '.join(partes)


def hora_hablada(t):
    lt = time.localtime(t)
    h, m = lt.tm_hour, lt.tm_min
    h12 = h % 12 or 12
    base = 'la una' if h12 == 1 else 'las %d' % h12
    if m == 0:
        return base
    if m == 15:
        return base + ' y cuarto'
    if m == 30:
        return base + ' y media'
    return base + ' y %d' % m


FRASES = {
    'pc': {
        'normal': [
            'Oye, llevas {t} seguidas frente al PC. ¿Qué tal si te paras un ratito y estiras las piernas?',
            'Ya van {t} sin parar. Date cinco minutos de descanso, que te los mereces.',
            'Llevas {t} en el computador sin pausa. Levántate un rato, camina un poquito y vuelves.',
            'Un aviso cariñoso: {t} seguidas aquí. Un descansito te va a hacer bien.',
        ],
        'tsundere': [
            'Mou~ llevas {t} pegado al PC, baka. Chotto matte... ¡levántate un rato!',
            'N-no es que me preocupe, pero llevas {t}... ¡levántate un rato, baka!',
            'Betsu ni... no me importa, pero {t} seguidas es demasiado. Párate cinco minutos... g-go… goshujin-sama…',
            '¿{t} sin parar? ¿Te crees robot o qué? Urusai, no reclames y anda a estirarte.',
        ],
        'brujita': [   # 25-10: personalidad brujita (tierna, sin asustar)
            'Mi bola de cristal dice que llevas {t} frente al PC. Hechizo de descanso: párate y estira las piernas.',
            '¡Abracadabra! Llevas {t} sin parar. Un ratito de pausa y vuelves recargado, jeje.',
            'Hasta mi gatito negro se levantó a estirarse. Llevas {t}: te toca a ti.',
        ],
        'yandere': [   # 28-10: posesiva y tierna (celosa en broma; nunca amenaza)
            'Llevas {t} mirando la pantalla y no a mí... Párate a estirarte, ¿ya? Yo te espero aquí, ehehe~',
            'Ya van {t} sin parar. Levántate un ratito; quiero que mi persona favorita esté sanita.',
            '{t} seguidas con el PC... me pongo celosa, eh~. Date cinco minutos de descanso y vuelves conmigo.',
        ],
        'sensei': [    # 30-10: profesora senior (explica el porqué, sin regaños)
            'Llevas {t} seguidas. Dato de profe: el cerebro aprende mejor con pausas cortas. Párate cinco minutos.',
            'Ya van {t} sin parar. Levántate y estira las piernas; a la vuelta me cuentas qué te quedó claro.',
        ],
        'claude': [   # 25-10: Claude Malfoid (engreída en broma, pero te cuida igual)
            'Llevas {t} pegado al PC, plebeyo. Hasta un Gryffindor sabría que toca pararse a estirar las piernas.',
            'Hmph, {t} sin parar. Una Malfoid descansa con elegancia: levántate un ratito, querido.',
        ],
    },
    'agua': {
        'normal': [
            'Llevas {t} activo. ¿Tomaste agua? Aprovecha de estirar la espalda y el cuello.',
            'Pausa chiquitita: un vaso de agua y estira los brazos. Llevas {t} sin parar.',
            'Recordatorio de agua: van {t}. Hidrátate y mueve un poco los hombros.',
        ],
        'tsundere': [
            'Oye, {t} y ni un vaso de agua... Anda a tomar agua. B-betsu ni, no es que me importe.',
            'Mou~ llevas {t} encorvado. ¡Estírate y toma agua, baka!',
            'Chotto matte... g-go… goshujin-sama…: {t} sin tomar agua. Ve por un vaso... ¡y no me mires así!',
        ],
        'brujita': [
            'Poción secreta del día: un vaso de agua. Llevas {t}, tómatelo y estira la espalda.',
            'Mi caldero dice que te falta agua. Van {t}: hidrátate y mueve los hombros, jeje.',
        ],
        'yandere': [
            'Van {t} y ni un vaso de agua... Tómate uno por mí, ¿ya? Solo yo te cuido así, ehehe~',
            'Llevas {t} activo. Anda por agua y estira la espalda; te quiero sanito y solo para mí.',
        ],
        'sensei': [
            'Van {t} sin tomar agua. Con un poco de sed ya cuesta más concentrarse: anda por un vaso.',
            'Pausa de profe: un vaso de agua y estira la espalda. Llevas {t}.',
        ],
        'claude': [
            'Van {t} y ni un vaso de agua, querido. Hidrátate y endereza esa espalda, como corresponde.',
            'Mi padre se enteraría de esto: {t} sin tomar agua. Anda por un vaso, plebeyo.',
        ],
    },
    'vista': {
        'normal': [
            'Descanso para la vista: mira algo lejano por 20 segundos. Llevas {t} mirando la pantalla.',
            'Regla 20 20 20: mira a lo lejos unos 20 segundos, tus ojos te lo van a agradecer.',
        ],
        'tsundere': [
            'Mira algo lejos por 20 segundos. ¡No me mires a mí, baka, mira por la ventana!',
            'Mou~ {t} mirando la pantalla. Chotto matte: mira a lo lejos 20 segunditos.',
        ],
        'brujita': [
            'Hechizo para los ojos: mira algo lejano por 20 segundos. Llevas {t} mirando la pantalla.',
            'Como mirando la luna desde mi escoba: mira a lo lejos 20 segunditos, jeje.',
        ],
        'yandere': [
            'Llevas {t} mirando la pantalla. Mira algo lejano 20 segundos... y después vuelves a mirarme a mí, ehehe~',
            'Descansa los ojitos: mira a lo lejos 20 segundos. Tus ojos son míos, cuídamelos, ¿ya?',
        ],
        'sensei': [
            'Regla 20 20 20: cada 20 minutos, mira algo a 6 metros durante 20 segundos. Llevas {t} con la pantalla.',
            'Descanso para la vista: mira a lo lejos 20 segundos. Así el ojo relaja el enfoque.',
        ],
        'claude': [
            'Llevas {t} mirando la pantalla, querido. Mira algo lejano por 20 segundos; tus ojos lo merecen, por supuesto.',
        ],
    },
    'audio': {
        'normal': [
            'Llevas {t} con el audio bien fuerte, el volumen está al {v} %. ¿Lo bajamos un poquito por tus oídos?',
            'Oye, el volumen está al {v} % hace {t}. Bájale un poco, tus oídos te lo van a agradecer.',
            'Un consejo de oído: {t} con el sonido fuerte, al {v} %. Mejor bájalo un poquito.',
        ],
        'tsundere': [
            'Hmph, {t} con el volumen al {v} %... ¿Quieres quedar sordo? ¡Bájale, baka!',
            'Urusai... ¡no, en serio, está muy fuerte! {v} % hace {t}. Bájale... g-go… goshujin-sama…',
            'B-betsu ni me preocupan tus oídos, pero el volumen está al {v} % hace {t}. Mou~ bájale.',
        ],
        'brujita': [
            'Ay, el volumen está al {v} % hace {t}. Hechizo para tus oídos: bájale un poquito.',
            'Hasta mi gatito negro se tapa las orejas: {v} % hace {t}. ¿Lo bajamos un poco?',
        ],
        'yandere': [
            'El volumen está al {v} % hace {t}... Bájale un poquito, que quiero que me sigas oyendo siempre, ehehe~',
            '{v} % hace {t}, eh~. Tus oídos son para escucharme a mí: bájale un poco, ¿ya?',
        ],
        'sensei': [
            'El volumen está al {v} % hace {t}. El daño al oído se va sumando sin que lo notes: bájale un poco.',
        ],
        'claude': [
            'El volumen al {v} % hace {t}... qué vulgar, plebeyo. Bájale un poco, por tus oídos.',
        ],
    },
    'tarde': {
        'normal': [
            'Ya son {h} de la madrugada. Es tarde; ¿no será hora de ir a descansar?',
            'Oye, son {h}. Mañana te vas a cansar; piensa en ir a dormir pronto.',
            'Son {h} de la madrugada y sigues aquí. Dormir bien también es importante.',
        ],
        'tsundere': [
            '¿Sabes qué hora es? ¡Son {h}! Anda a dormir, baka... n-no es que me preocupe.',
            'Mou~ son {h} y sigues despierto. Vete a acostar, que mañana andas como zombi... g-go… goshujin-sama…',
            'Chotto matte... ¿{h}? Betsu ni, haz lo que quieras, pero dormir no te haría mal, baka.',
        ],
        'brujita': [
            'Ya son {h} de la madrugada. Hasta las brujitas se van a dormir; ¿vamos cerrando por hoy?',
            'Son {h}. Mi mejor hechizo para mañana es que duermas bien, jeje.',
        ],
        'yandere': [
            'Ya son {h} de la madrugada. Anda a dormir... y sueña conmigo, ¿ya? Ehehe~',
            'Son {h} y sigues despierto. ¿Con quién hablas tan tarde, eh~? Mejor a la cama; mañana te espero.',
        ],
        'sensei': [
            'Son {h} de la madrugada. Lo que aprendiste hoy se guarda mientras duermes: mejor seguimos mañana.',
        ],
        'claude': [
            'Son {h} de la madrugada, querido. Hasta en Claude se respeta la hora de dormir. A la cama.',
        ],
    },
}


# Claude en japonés (26-10): "japonés｜español" (claudia.py: la voz dice el japonés y el globo el español). El japonés
# no lleva los números ({t}, {v}, {h}: van en el español, que es lo que se lee en el globo).
FRASES_CLAUDE_JA = {
    'pc': [
        'ずっとパソコンの前ね、平民。少しは立って足を伸ばしなさい。｜Llevas {t} pegado al PC, plebeyo. Párate a estirar las piernas.',
        'ふん、休みなしなんて品がないわ。少し休憩しなさい。｜Hmph, {t} sin parar. Una Malfoid descansa con elegancia: levántate un ratito.',
    ],
    'agua': [
        '水も飲まないなんて、だめよ。一杯飲んで、背筋を伸ばしなさい。｜Van {t} y ni un vaso de agua, querido. Hidrátate y endereza esa espalda.',
    ],
    'vista': [
        '画面ばかり見てるわね。二十秒、遠くを見なさい。｜Llevas {t} mirando la pantalla. Mira algo lejano por 20 segundos.',
    ],
    'audio': [
        '音が大きすぎるわ、下品よ。少し下げなさい。｜El volumen al {v} % hace {t}... qué vulgar, plebeyo. Bájale un poco.',
    ],
    'tarde': [
        'もう真夜中よ。スリザリンでも寝る時間は守るの。早く寝なさい。｜Son {h} de la madrugada, querido. Hasta en Claude se respeta la hora de dormir.',
    ],
}


# Claude en japonés (27-10, "_antes_claude_japones"): igual que Claude, con el tono tierno de Claude (todas sus
# personalidades usan estas; el globo muestra el español).
FRASES_CLAUDE_JA = {
    'pc': [
        'ずっとパソコンの前だね。ちょっと立って、足を伸ばそう？｜Oye, llevas {t} seguidas frente al PC. ¿Te paras un ratito a estirar las piernas?',
        '休みなしだよ。五分だけ休憩しようね。｜Ya van {t} sin parar. Date cinco minutos de descanso.',
    ],
    'agua': [
        'お水、飲んだ？一杯飲んで、背中も伸ばしてね。｜Llevas {t} activo. ¿Tomaste agua? Toma un vaso y estira la espalda.',
    ],
    'vista': [
        '目を休ませよう。二十秒、遠くを見てね。｜Descanso para la vista: mira algo lejano por 20 segundos. Llevas {t} mirando la pantalla.',
    ],
    'audio': [
        '音がちょっと大きいよ。耳のために少し下げようか？｜El volumen está al {v} % hace {t}. ¿Lo bajamos un poquito por tus oídos?',
    ],
    'tarde': [
        'もう遅い時間だよ。そろそろ寝ようか？｜Ya son {h} de la madrugada. ¿No será hora de ir a descansar?',
    ],
}


def frase(tipo, personalidad='normal', azar=random, **datos):
    if personalidad == 'claude_ja':
        lista = FRASES_CLAUDE_JA.get(tipo) or FRASES[tipo].get('claude') or FRASES[tipo]['normal']
        return azar.choice(lista).format(**datos)
    if personalidad == 'claude_ja':
        lista = FRASES_CLAUDE_JA.get(tipo) or FRASES[tipo]['normal']
        return azar.choice(lista).format(**datos)
    lista = FRASES[tipo].get(personalidad) or FRASES[tipo]['normal']
    return azar.choice(lista).format(**datos)


# ----------------------------------------------------------------- el vigilante
class Cuidados:
    def __init__(self, decir, ocupado=lambda: False, claude_sonando=None, en_reunion=lambda: False,
                 personalidad=lambda: 'normal', guardar=None, inicial=None, cfg=None, log=print,
                 reloj=time.time, inactividad=segundos_inactivo, medir_audio=None, azar=None):
        self.decir = decir
        self.al_avisar = None          # 12-11 (_antes_vidachibi): al_avisar(tipo) tras cada aviso (pausa activa de la chibi)
        self.ocupado = ocupado
        self.claude_sonando = claude_sonando or ocupado
        self.en_reunion = en_reunion
        self.personalidad = personalidad
        self.guardar_cb = guardar
        self.log = log
        self.reloj = reloj
        self.inactividad = inactividad
        self.medir_audio = medir_audio
        self.azar = azar or random.Random()
        self.c = dict(DEFECTOS)
        self.c.update(cfg or {})
        ini = inicial or {}
        self.activo = bool(ini.get('activo', True))
        self.pausa_hasta = float(ini.get('pausa_hasta', 0) or 0)
        self.dia = ini.get('dia')
        self.seg_hoy = float(ini.get('segundos_hoy', 0) or 0)
        self.silencio_hasta = 0.0
        ahora = self.reloj()
        if self.dia != self._dia(ahora):
            self.dia, self.seg_hoy = self._dia(ahora), 0.0
        # racha de actividad (se corta con una pausa de más de 5 min)
        self.racha_inicio = None
        self.ultimo_input = None
        self.en_pausa = True
        self.ultimo_tick = None
        self.ultimo_aviso = -1e18
        self.ultimo = {'pc': None, 'agua': None, 'vista': None, 'tarde': -1e18}
        # audio
        self.audio_fuerte_s = 0.0
        self.audio_suave_s = 0.0
        self.ultimo_volumen = None
        self.pendiente = None              # aviso listo esperando que Claude termine de hablar
        self.ultimo_guardado = ahora
        # al reiniciar Claudia no repetir enseguida el aviso que ya dio
        if ini.get('ultimo_aviso'):
            self.ultimo_aviso = float(ini['ultimo_aviso'])
        if ini.get('ultimo_tarde'):
            self.ultimo['tarde'] = float(ini['ultimo_tarde'])
        # si Claudia se reinició hace poco, la sesión sigue (no vuelve a cero)
        ri, ui = ini.get('racha_inicio'), ini.get('ultimo_input')
        if ri and ui and 0 <= ahora - float(ui) < self.c['pausa_min'] * 60:
            self.racha_inicio, self.ultimo_input, self.en_pausa = float(ri), float(ui), False
        self.hilo = None
        self.parar = False

    # --- estado del usuario
    def _dia(self, t):
        return time.strftime('%Y-%m-%d', time.localtime(t - self.c['corte_dia_h'] * 3600))

    def modo(self):
        if not self.activo:
            return 'off'
        if self.pausa_hasta > self.reloj():
            return 'pausa'
        return 'activo'

    def estado_guardable(self):
        return {'activo': self.activo, 'pausa_hasta': self.pausa_hasta, 'dia': self.dia,
                'segundos_hoy': round(self.seg_hoy),
                'racha_inicio': None if self.en_pausa else self.racha_inicio,
                'ultimo_input': None if self.en_pausa else self.ultimo_input,
                'ultimo_aviso': self.ultimo_aviso if self.ultimo_aviso > 0 else None,
                'ultimo_tarde': self.ultimo['tarde'] if self.ultimo['tarde'] > 0 else None}

    def _guardar(self):
        self.ultimo_guardado = self.reloj()
        if self.guardar_cb:
            try:
                self.guardar_cb(self.estado_guardable())
            except Exception as e:
                self.log('Cuidados: no pude guardar el estado (%s)' % e)

    def activar(self):
        self.activo, self.pausa_hasta = True, 0.0
        self._guardar()

    def desactivar(self):
        self.activo, self.pausa_hasta = False, 0.0
        self.pendiente = None
        self._guardar()

    def pausar(self, segundos=None, hasta=None):
        self.activo = True
        self.pausa_hasta = hasta if hasta is not None else self.reloj() + (segundos or 3600)
        self.pendiente = None
        self._guardar()

    def pausar_hasta_manana(self, hora=8):
        """Hasta las 8:00 de la próxima mañana (a las 2 AM: hasta las 8 de hoy)."""
        ahora = self.reloj()
        lt = time.localtime(ahora)
        objetivo = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, hora, 0, 0, 0, 0, -1))
        if objetivo <= ahora:
            objetivo = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + 1, hora, 0, 0, 0, 0, -1))
        self.pausar(hasta=objetivo)
        return objetivo

    def silenciar(self, minutos=None):
        """El usuario pidió silencio: sin avisos por un rato (no cambia el ajuste guardado)."""
        self.silencio_hasta = self.reloj() + 60 * (minutos or self.c['silencio_min'])
        self.pendiente = None

    def marcar_actividad(self):
        """Hablarle a Claude también cuenta como estar frente al PC."""
        self._voz_activa = self.reloj()

    def tiempo_sesion(self):
        if self.racha_inicio is None or self.en_pausa:
            return 0.0
        return max(0.0, self.ultimo_input - self.racha_inicio)

    def tiempo_hoy(self):
        return self.seg_hoy

    def resumen_tiempo(self):
        tsu = self.personalidad() == 'tsundere'
        hoy, ses = duracion(self.tiempo_hoy()), self.tiempo_sesion()
        if ses < 60:
            txt = 'Hoy llevas %s activo en el PC; recién vuelves de una pausa.' % hoy
        else:
            txt = 'Hoy llevas %s activo en el PC, y esta sesión sin pausas va en %s.' % (hoy, duracion(ses))
        return ('Hmph, ¿quieres saber? ' + txt + ' No es que lleve la cuenta por ti, eh.') if tsu else txt

    # --- medición de actividad
    def _inactivo(self, ahora):
        idle = float(self.inactividad())
        voz = getattr(self, '_voz_activa', None)
        if voz is not None:
            idle = min(idle, max(0.0, ahora - voz))
        return idle

    def _actualizar_actividad(self, ahora):
        pausa_s = self.c['pausa_min'] * 60
        idle = self._inactivo(ahora)
        li = ahora - idle
        dormido = self.ultimo_tick is not None and ahora - self.ultimo_tick > max(600, pausa_s * 2)
        dia = self._dia(ahora)
        if dia != self.dia:
            self.dia, self.seg_hoy = dia, 0.0
            self._guardar()
        if idle >= pausa_s or dormido:
            if not self.en_pausa:
                self._fin_racha()
            self.en_pausa = True
        elif self.en_pausa:
            self.en_pausa = False
            self.racha_inicio = li
            self.ultimo_input = li
            self.ultimo = {'pc': None, 'agua': None, 'vista': None, 'tarde': self.ultimo['tarde']}
        else:
            hueco = li - self.ultimo_input
            if hueco >= pausa_s:                     # hubo pausa entre dos revisiones
                self._fin_racha()
                self.racha_inicio = li
                self.ultimo = {'pc': None, 'agua': None, 'vista': None, 'tarde': self.ultimo['tarde']}
            elif hueco > 0:
                self.seg_hoy += hueco
            self.ultimo_input = max(self.ultimo_input, li)
        self.ultimo_tick = ahora
        if ahora - self.ultimo_guardado > 60:
            self._guardar()
        return idle

    def _fin_racha(self):
        if self.racha_inicio is not None and self.ultimo_input is not None and self.ultimo_input - self.racha_inicio > 1800:
            self.log('Cuidados: pausa detectada tras %s de actividad' % duracion(self.ultimo_input - self.racha_inicio))

    # --- medición de audio
    def _actualizar_audio(self, dt):
        if not self.c['audio'] or self.medir_audio is None:
            return
        if self.claude_sonando():                       # no contar la voz ni las canciones de Claude
            return
        volumen, picos = self.medir_audio()
        if volumen is None:
            return
        if self.claude_sonando():                       # empezó a hablar mientras medía
            return
        self.ultimo_volumen = volumen
        con_sonido = [p for p in picos if p >= self.c['audio_silencio']]
        if not con_sonido or volumen == 0:
            return                                     # silencio: ni cuenta ni reinicia
        fuertes = sum(1 for p in con_sonido if p >= self.c['audio_nivel_min'])
        fuerte = volumen >= self.c['audio_volumen_min'] and fuertes * 2 >= len(con_sonido)
        if fuerte:
            self.audio_fuerte_s += dt
            self.audio_suave_s = 0.0
        else:
            self.audio_suave_s += dt
            if self.audio_suave_s >= self.c['audio_reinicio_min'] * 60 or volumen < self.c['audio_volumen_min'] - 10:
                self.audio_fuerte_s = 0.0

    # --- qué aviso toca
    def _aviso_debido(self, ahora, idle):
        c = self.c
        activo_ahora = not self.en_pausa and idle < c['pausa_min'] * 60
        if not activo_ahora:
            return None
        lt = time.localtime(ahora)
        hora = lt.tm_hour + lt.tm_min / 60.0
        desde, hasta = c['tarde_desde'], c['tarde_hasta']
        es_tarde = (desde <= hora < hasta) if desde < hasta else (hora >= desde or hora < hasta)
        if c['tarde'] and es_tarde and ahora - self.ultimo['tarde'] >= c['tarde_repetir_min'] * 60:
            return 'tarde', {'h': hora_hablada(ahora)}
        if c['audio'] and self.audio_fuerte_s >= c['audio_min'] * 60:
            return 'audio', {'t': duracion(self.audio_fuerte_s), 'v': self.ultimo_volumen}
        ses = self.tiempo_sesion()
        ult = self.ultimo['pc']
        if ses >= c['pc_min'] * 60 and (ult is None or ahora - ult >= c['pc_repetir_min'] * 60):
            return 'pc', {'t': duracion(ses)}
        base = self.ultimo['agua'] or self.racha_inicio
        if c['agua'] and base is not None and ahora - base >= c['agua_min'] * 60 and ses >= c['agua_min'] * 60:
            return 'agua', {'t': duracion(ses)}
        base = self.ultimo['vista'] or self.racha_inicio
        if c['vista'] and base is not None and ahora - base >= c['vista_min'] * 60 and ses >= c['vista_min'] * 60:
            return 'vista', {'t': duracion(ses)}
        return None

    def _bloqueado(self, ahora):
        """Motivo para no avisar ahora (o None)."""
        if self.modo() != 'activo':
            return 'desactivado o en pausa'
        if ahora < self.silencio_hasta:
            return 'pediste silencio'
        if ahora - self.ultimo_aviso < self.c['separacion_min'] * 60:
            return 'hubo otro aviso hace poco'
        if self.ocupado():
            return 'Claude está hablando'
        try:
            if self.en_reunion():
                return 'estás en una reunión'
        except Exception:
            pass
        return None

    def tick(self, ahora=None):
        """Una revisión. Devuelve el texto dicho (o None)."""
        ahora = self.reloj() if ahora is None else ahora
        dt = 0.0 if self.ultimo_tick is None else min(120.0, max(0.0, ahora - self.ultimo_tick))
        idle = self._actualizar_actividad(ahora)
        if self.pausa_hasta and self.pausa_hasta <= ahora:
            self.pausa_hasta = 0.0
            self._guardar()
            self.log('Cuidados: terminó la pausa, vuelvo a cuidarte')
        try:
            self._actualizar_audio(dt)
        except Exception as e:
            self.log('Cuidados: error al medir el audio (%s)' % e)
        debido = self._aviso_debido(ahora, idle)
        self.pendiente = debido
        if debido is None:
            return None
        motivo = self._bloqueado(ahora)
        if motivo:
            return None
        tipo, datos = debido
        texto = frase(tipo, self.personalidad(), self.azar, **datos)
        self.ultimo_aviso = ahora
        self.ultimo[tipo] = ahora
        if tipo == 'audio':
            self.audio_fuerte_s = 0.0
        if tipo == 'pc':                                # el aviso de pausa ya cubre el de agua
            self.ultimo['agua'] = ahora
        self.pendiente = None
        self._guardar()
        self.log('Cuidados: aviso de %s (%s)' % (tipo, ', '.join('%s=%s' % kv for kv in sorted(datos.items()))))
        self.decir(texto)
        if self.al_avisar is not None:
            try:
                self.al_avisar(tipo)
            except Exception as e:
                self.log('Cuidados: error al avisar (%s)' % e)
        return texto

    # --- hilo en segundo plano
    def iniciar(self):
        if self.hilo is not None:
            return
        self.hilo = threading.Thread(target=self._bucle, name='cuidados', daemon=True)
        self.hilo.start()
        self.log('Cuidados: en marcha (%s; revisión cada %d s)' % (
            {'activo': 'activados', 'pausa': 'en pausa', 'off': 'desactivados'}[self.modo()], self.c['revisar_cada_s']))

    def _bucle(self):
        while not self.parar:
            try:
                self.tick()
            except Exception as e:
                self.log('Cuidados: error (%s)' % e)
            # si hay un aviso esperando que Claude termine de hablar, revisar más seguido
            espera = 5 if self.pendiente is not None else self.c['revisar_cada_s']
            fin = time.time() + espera
            while not self.parar and time.time() < fin:
                time.sleep(1)
