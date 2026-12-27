"""Postura y gestos con la cámara (12-11, ideas 54 y 69; TODO LOCAL, 0 tokens). AMBAS APAGADAS por defecto.

- Postura (`postura_camara` false): 1 foto cada `postura_cada_s` (10) a baja resolución -> MediaPipe Pose (CPU) ->
 solo NÚMEROS (alto de la cabeza sobre los hombros y tamaño de la cara). "Claude, esta es mi postura buena" guarda la
 referencia (memoria\\postura_ref.json, 3 números). Si llevas más de `postura_min` (10) min encorvado o muy cerca de la
 pantalla, aviso suave con el tono del personaje (máx. 1 cada `postura_aviso_cada_min` = 30 min).
 Sin gestos, la cámara se abre solo para cada foto y se suelta enseguida (no se la quita a otras apps).
- Gestos (`gestos_camara` false): `gestos_fps` (8) fotos por segundo, MediaPipe Gesture Recognizer:
 pulgar arriba = "sí" a la pregunta pendiente (nunca a permisos, WhatsApp, cerrar programas...), palma quieta =
 "detente" (o pausa la música), saludo (mano abierta moviéndose) = despertar a Claude, dedos en V = celebrar.
- Las dos comparten UN proceso: camara_vision.py con herramientas\\camara_venv (opencv + mediapipe; el venv principal no
 los tiene). Se cierra (y suelta la cámara) jugando, transmitiendo, en reunión, si otra app usa la cámara, de noche
 (`camara_noche`) y con todo apagado. Las imágenes nunca se guardan ni se envían: solo viven en la memoria del proceso.
- Voz: "vigila mi postura" / "deja de vigilar mi postura", "esta es mi postura buena", "¿cómo está mi postura?",
 "activa los gestos" / "apaga los gestos", "apaga la cámara" (las dos), "¿estás usando la cámara?".
Engancha con funciones_dia.py (_camara -> voz, tick) y la ventana de configuración (claudia.ajustes_menu -> poner).
Este archivo NO importa nada de fuera de la biblioteca estándar: camara_vision.py (otro venv) usa DetectorGestos.
Detalle: docs\\HISTORIAL_TECNICO.md "Postura y gestos con la cámara (12-11)".
02-12 (cámara viva, camara_vida.py; respaldos _antes_camara_vida_20261202): modo liviano ENCENDIDO por defecto
(`camara_cansancio`, `camara_sentado`, `camara_saludo`, `camara_reunion`, `camara_interaccion`): 1 foto cada 2,5 s,
cansancio, rato sentado, saludo al volver, reunión próxima, reacciones, tapa. Detalle: historial "Cámara viva (02-12)".
"""
import json
import os
import random
import re
import statistics
import subprocess
import sys
import threading
import time
import unicodedata
from collections import deque

import camara_vida                                  # 02-12: solo biblioteca estándar

BASE = os.path.dirname(os.path.abspath(__file__))
REF_ARCHIVO = os.path.join(BASE, 'memoria', 'postura_ref.json')
VISION_PY = os.path.join(BASE, 'camara_vision.py')
VENV_PY = os.path.join(BASE, 'herramientas', 'camara_venv', 'Scripts', 'python.exe')
MODELOS = os.path.join(BASE, 'herramientas', 'camara_modelos')

# ------------------------------------------------------------------ textos ("japonés｜español"; claves = iniciativa.estilo_de)
AVISO_ENCORVADO = {
    'normal': ['ねえ、ちょっと背中が丸まってるよ。伸びをしよう？｜Oye, llevas rato encorvado. ¿Estiramos la espalda?',
               '姿勢、気をつけてね。｜Ojo con la postura, ¿ya? Endereza un poquito la espalda.'],
    'tsundere': ['ちょっと、猫背になってるわよ。べ、別に心配してないけど！｜Oye, estás todo encorvado. ¡N-no es que me preocupe!'],
    'yandere': ['背中、痛くならないでね…ずっと一緒にいたいから。｜Endereza la espalda... no quiero que te duela nada.'],
    'brujita': ['猫背の呪いにかかってるよ！背筋を伸ばして！｜¡Te cayó la maldición de la joroba! Endereza la espalda.'],
    'sensei': ['姿勢を正しましょう。｜Postura, por favor: espalda derecha y hombros atrás.'],
    'kuudere': ['…背中。伸ばして。｜...Espalda. Derecha.'],
    'genki': ['背筋ピーン！一緒に伸びしよう！｜¡Espalda derechita! ¡Estirémonos juntos!'],
    'mayordoma': ['ご主人様、少し姿勢が崩れております。｜Mi señor, disculpe: su postura se ha ido encorvando.'],
    'claude': ['背中が丸くなってるよ。まっすぐのほうが頭も回るよ。｜Tu espalda se curvó. Derechito, que así se piensa mejor.'],   # 25-11
}
AVISO_CERCA = {
    'normal': ['画面に近すぎるよ。少し離れてね。｜Estás muy pegado a la pantalla. Échate un poquito hacia atrás.'],
    'tsundere': ['近すぎ！目が悪くなっても知らないんだから！｜¡Muy cerca de la pantalla! Después no te quejes de la vista.'],
    'yandere': ['そんなに近づかなくても、私はここにいるよ。｜No tienes que acercarte tanto, aquí estoy. Échate atrás un poquito.'],
    'brujita': ['画面に吸い込まれちゃうよ！｜¡Te va a tragar la pantalla! Aléjate un poquito.'],
    'sensei': ['画面から少し離れましょう。｜Aléjate un poco de la pantalla: cuida tus ojos.'],
    'kuudere': ['…近い。離れて。｜...Muy cerca. Atrás.'],
    'genki': ['近い近い！ちょっと下がろう！｜¡Muy cerca! ¡Un pasito atrás!'],
    'mayordoma': ['ご主人様、画面に近すぎます。｜Mi señor, está demasiado cerca de la pantalla.'],
    'claude': ['画面に近すぎるよ。目を大事にしてね。｜Estás muy cerca de la pantalla. Cuida tus ojos.'],
}
TXT_POSTURA_ON = ('Listo, vigilo tu postura con la cámara. Todo queda en el PC: no guardo ni envío fotos. '
                  'Siéntate derecho y dime "Claude, esta es mi postura buena".')
TXT_POSTURA_ON_REF = 'Listo, vigilo tu postura con la cámara. Todo queda en el PC: no guardo ni envío fotos.'
TXT_POSTURA_OFF = 'Ya, dejo de vigilar tu postura.'
TXT_GESTOS_ON = ('Listo, miro tus gestos: pulgar arriba es sí, la palma quieta me detiene, saludar me despierta '
                 'y la V es para celebrar. No guardo ni envío imágenes.')
TXT_GESTOS_OFF = 'Ya, no miro más tus gestos.'
TXT_CAMARA_OFF = 'Listo, apagué la cámara: ni postura ni gestos.'
TXT_SIN_VENV = 'No tengo instalado lo de la cámara (falta herramientas, camara_venv). Avísale a Claude.'
TXT_CALIBRA_SIN = 'Primero activa la postura: di "Claude, vigila mi postura".'
TXT_CALIBRA_PAUSA = 'Ahora tengo la cámara en pausa (%s). Pídemelo de nuevo en un rato.'
TXT_CALIBRA_MIRO = 'Ok, quédate así un momento...'
TXT_CALIBRA_OK = '¡Listo! Guardé tu postura buena. Si te encorvas mucho rato, te aviso.'
TXT_CALIBRA_MAL = 'No te vi bien en la cámara. Siéntate frente a ella, con los hombros a la vista, y repítemelo.'


def frase(tabla, estilo, azar=random):
    return azar.choice(tabla.get(estilo) or tabla['normal'])


def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


# ------------------------------------------------------------------ voz
_CAM = r'(?:con (?:la )?camara)'
_POST = r'(?:(?:mi |la )?postura|(?:si )?me (?:encorvo|jorobo))'
_ON = r'(?:activa|enciende|prende|pon|activame|enciendeme|prendeme)'
_OFF = r'(?:apaga|desactiva|quita|saca|apagame|desactivame)'
_FRASES = [
    ('calibrar', r'(?:esta|asi) es (?:mi )?postura (?:buena|correcta|bien)|(?:esta|asi) es (?:la )?postura (?:buena|correcta)|'
                 r'(?:guarda|graba|calibra|memoriza|aprende(?:te)?) (?:esta |mi |la )?postura(?: buena| correcta)?(?: ' + _CAM + r')?|'
                 r'asi (?:me )?(?:siento|estoy) (?:bien|derecho)(?: claude)?'),
    ('postura_off', r'(?:deja de|ya no|no) (?:vigilar|vigiles|mires|revises|revisar|cuidar|cuides) (?:mi )?postura(?: ' + _CAM + r')?|' +
                    _OFF + r' (?:la |lo de la |el aviso de |los avisos de )?postura(?: ' + _CAM + r')?|'
                    r'no me avises (?:de (?:mi )?postura|si me encorvo)'),
    ('postura_on', r'(?:vigila|cuida|revisa|mira) (?:mi )?postura(?: ' + _CAM + r')?|' +
                   _ON + r' (?:la |lo de la |el aviso de |los avisos de )?postura(?: ' + _CAM + r')?|'
                   r'avisame (?:si me encorvo|(?:cuando|si) estoy encorvado|de mi postura)'),
    ('gestos_off', _OFF + r' (?:los )?gestos(?: (?:con|de) (?:la|las) manos?)?(?: ' + _CAM + r')?|'
                   r'(?:deja de|ya no|no) (?:mirar|mires|ver|veas) (?:mis )?(?:gestos|manos)'),
    ('gestos_on', _ON + r' (?:los )?gestos(?: (?:con|de) (?:la|las) manos?)?(?: ' + _CAM + r')?|'
                  r'(?:mira|lee) mis (?:gestos|manos)|(?:te )?(?:voy a )?(?:controlar|manejar)te con (?:gestos|las manos)'),
    ('camara_off', _OFF + r' (?:la )?camara|(?:deja de|ya no|no) (?:mirarme|me mires|me veas|usar la camara|uses la camara)'),
    ('estado', r'(?:estas|esta) (?:usando|ocupando|prendida|encendida|activada) (?:la )?camara|(?:la )?camara (?:esta )?(?:prendida|encendida)|'
               r'me (?:estas )?(?:mirando|viendo)(?: por la camara)?|que (?:ves|miras) (?:con|por) la camara'),
    ('como_postura', r'como (?:esta|va|anda) mi postura|(?:estoy|ando) (?:encorvado|jorobado|bien sentado)'),
]
_FRASES = [(k, re.compile(r'^(?:' + p + r')$')) for k, p in _FRASES]


def entender(t):
    """'postura_on' | 'postura_off' | 'calibrar' | 'gestos_on' | 'gestos_off' | 'camara_off' | 'estado' | 'como_postura' | None"""
    n = _norm(t)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'^(?:por favor|porfa)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa|ahora|ya)$', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n)
    if not n or len(n.split()) > 12:
        return None
    for k, rx in _FRASES:
        if rx.match(n):
            return k
    return None


# ------------------------------------------------------------------ gestos (lo usa camara_vision.py, cuadro a cuadro)
class DetectorGestos:
    """Recibe, por cada foto, el gesto que vio MediaPipe y dónde está la muñeca, y decide cuándo es un gesto DE VERDAD.
 Ventanas por tiempo (no por cantidad de fotos): sirve igual a 6 u 10 fotos por segundo.
 pulgar / v: el mismo gesto seguido >= `sostener_s` (0,5 s).
 saludo: mano abierta que va y viene (>= 2 vueltas, recorrido >= 10 % del ancho) en los últimos 2 s.
 palma: mano abierta QUIETA (se mueve < 5 % del ancho) >= `palma_s` (1 s).
 Tras un gesto: `refractario_s` sin nada y hay que bajar la mano (o cambiar de gesto) para repetir el mismo."""
    MAPA = {'Thumb_Up': 'pulgar', 'Victory': 'v', 'Open_Palm': 'palma'}

    def __init__(self, sostener_s=0.5, palma_s=1.0, refractario_s=1.5, score_min=0.55):
        self.sostener_s, self.palma_s, self.refractario_s, self.score_min = sostener_s, palma_s, refractario_s, score_min
        self.hist = deque()
        self.bloq_hasta = 0.0
        self.ultimo = None              # último gesto emitido (hay que soltarlo antes de repetirlo)
        self.suelto_desde = None

    def _racha(self, nombre, t):
        """Segundos seguidos (hasta la foto t) con ese gesto."""
        ini = None
        for (ti, g, _x) in reversed(self.hist):
            if g != nombre:
                break
            ini = ti
        return 0.0 if ini is None else t - ini

    def _saludo(self, t):
        xs = [x for (ti, g, x) in self.hist if g == 'palma' and x is not None and t - ti <= 2.0]
        if len(xs) < 4 or max(xs) - min(xs) < 0.10:
            return False
        vueltas, sentido, ancla = 0, 0, xs[0]
        for x in xs[1:]:
            d = x - ancla
            if abs(d) < 0.035:
                continue
            s = 1 if d > 0 else -1
            if sentido and s != sentido:
                vueltas += 1
            sentido, ancla = s, x
        return vueltas >= 2

    def paso(self, t, gesto, score=1.0, x=None):
        """gesto = nombre de MediaPipe ('Thumb_Up', 'Open_Palm', 'None', ...) o None sin mano. Devuelve el evento o None."""
        g = self.MAPA.get(gesto) if (gesto and score >= self.score_min) else None
        if g is None and gesto and gesto != 'None':
            g = 'otro'
        self.hist.append((t, g, x))
        while self.hist and t - self.hist[0][0] > 3.0:
            self.hist.popleft()
        if self.ultimo:                 # rearmar: hay que soltar el gesto anterior >= 0,4 s (un parpadeo no cuenta)
            grupo = 'palma' if self.ultimo in ('palma', 'saludo') else self.ultimo
            if g != grupo:
                if self.suelto_desde is None:
                    self.suelto_desde = t
                elif t - self.suelto_desde >= 0.4:
                    self.ultimo, self.suelto_desde = None, None
            else:
                self.suelto_desde = None
        if t < self.bloq_hasta:
            return None
        ev = None
        if g == 'palma' and self.ultimo not in ('saludo', 'palma'):
            if self._saludo(t):
                ev = 'saludo'
            else:
                xs = [x for (ti, gg, x) in self.hist if gg == 'palma' and x is not None and t - ti <= self.palma_s + 0.05]
                if (self._racha('palma', t) >= self.palma_s and xs and max(xs) - min(xs) < 0.05):
                    ev = 'palma'
        elif g in ('pulgar', 'v') and g != self.ultimo and self._racha(g, t) >= self.sostener_s:
            ev = g
        if ev:
            self.ultimo = ev
            self.bloq_hasta = t + self.refractario_s
        return ev


# ------------------------------------------------------------------ postura (números que manda camara_vision.py)
def referencia_de(muestras):
    """Mediana de varias muestras válidas -> {'cuello', 'cara', 'hombros'} (o None)."""
    ok = [m for m in muestras if m and m.get('ok')]
    if len(ok) < 2:
        return None
    return {k: round(statistics.median(float(m[k]) for m in ok), 4) for k in ('cuello', 'cara', 'hombros')}


def clasificar(m, ref, tolerancia=0.18, cerca=0.25):
    """'buena' | 'encorvado' | 'cerca' | 'sin_persona'. m = muestra de camara_vision (cuello = alto de la nariz sobre
 la línea de hombros / ancho de hombros; cara = distancia entre orejas / ancho de la foto)."""
    if not m or not m.get('ok') or not ref:
        return 'sin_persona'
    if float(m['cara']) > float(ref['cara']) * (1 + cerca):
        return 'cerca'
    if float(m['cuello']) < float(ref['cuello']) * (1 - tolerancia):
        return 'encorvado'
    return 'buena'


class EvaluadorPostura:
    """Lleva la cuenta de cuánto rato llevas mal sentado. Una mala racha empieza con la 1.ª muestra mala, aguanta
 correcciones cortas (< `perdon_s` = 60 s derecho) y se corta si estás derecho más que eso o no hay nadie > 2 min.
 Aviso si la racha dura >= minutos, con >= 70 % de muestras malas, y pasó `cada_s` desde el último aviso."""

    def __init__(self, minutos=10, cada_s=1800, perdon_s=60, tolerancia=0.18, cerca=0.25):
        self.min_s, self.cada_s, self.perdon_s = minutos * 60.0, cada_s, perdon_s
        self.tolerancia, self.cerca = tolerancia, cerca
        self.inicio = None
        self.buenas_desde = None
        self.ultima_vista = 0.0
        self.cuenta = {'mala': 0, 'buena': 0}
        self.motivos = {'encorvado': 0, 'cerca': 0}
        self.ultimo_aviso = -1e12
        self.ultimo = None              # última clasificación

    def _cortar(self):
        self.inicio, self.buenas_desde = None, None
        self.cuenta = {'mala': 0, 'buena': 0}
        self.motivos = {'encorvado': 0, 'cerca': 0}

    def muestra(self, t, m, ref):
        c = clasificar(m, ref, self.tolerancia, self.cerca)
        self.ultimo = c
        if c == 'sin_persona':
            if self.inicio is not None and t - self.ultima_vista > 120:
                self._cortar()
            return c
        self.ultima_vista = t
        if c == 'buena':
            if self.inicio is not None:
                self.cuenta['buena'] += 1
                if self.buenas_desde is None:
                    self.buenas_desde = t
                elif t - self.buenas_desde >= self.perdon_s:
                    self._cortar()
            return c
        self.buenas_desde = None
        if self.inicio is None:
            self.inicio = t
        self.cuenta['mala'] += 1
        self.motivos[c] += 1
        return c

    def toca_aviso(self, t):
        """'' o 'encorvado' / 'cerca' (y deja anotado el aviso)."""
        if self.inicio is None or t - self.inicio < self.min_s or t - self.ultimo_aviso < self.cada_s:
            return ''
        total = self.cuenta['mala'] + self.cuenta['buena']
        if total < 3 or self.cuenta['mala'] < 0.7 * total:
            return ''
        motivo = 'cerca' if self.motivos['cerca'] > self.motivos['encorvado'] else 'encorvado'
        self.ultimo_aviso = t
        self._cortar()
        return motivo


def cargar_ref(ruta=None):
    try:
        with open(ruta or REF_ARCHIVO, encoding='utf-8') as f:
            d = json.load(f)
        return d if all(k in d for k in ('cuello', 'cara', 'hombros')) else None
    except Exception:
        return None


def guardar_ref(ref, ruta=None):
    ruta = ruta or REF_ARCHIVO
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    d = dict(ref)
    d['fecha'] = time.strftime('%Y-%m-%d %H:%M')
    with open(ruta + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(ruta + '.tmp', ruta)


# ------------------------------------------------------------------ ¿otra app usa la cámara? (registro de Windows)
def camara_ocupada_por_otra():
    """Nombre de la app que tiene la cámara abierta ahora (LastUsedTimeStop = 0 en CapabilityAccessManager), o ''.
 Se ignoran los python (el proceso de Claude de la cámara y sus pruebas)."""
    try:
        import winreg
    except ImportError:
        return ''
    raiz = r'Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\webcam'

    def revisar(clave, nombre):
        try:
            ini, _ = winreg.QueryValueEx(clave, 'LastUsedTimeStart')
            fin, _ = winreg.QueryValueEx(clave, 'LastUsedTimeStop')
        except OSError:
            return ''
        if ini and not fin and not re.search(r'pythonw?\.exe$', nombre, re.I):
            return nombre.split('#')[-1]
        return ''

    for hive in (winreg.HKEY_CURRENT_USER,):
        try:
            k = winreg.OpenKey(hive, raiz)
        except OSError:
            continue
        with k:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                try:
                    with winreg.OpenKey(k, sub) as ks:
                        if sub == 'NonPackaged':
                            j = 0
                            while True:
                                try:
                                    s2 = winreg.EnumKey(ks, j)
                                except OSError:
                                    break
                                j += 1
                                with winreg.OpenKey(ks, s2) as k2:
                                    r = revisar(k2, s2)
                                    if r:
                                        return r
                        else:
                            r = revisar(ks, sub)
                            if r:
                                return r
                except OSError:
                    pass
    return ''


def _de_noche(ventana, ahora=None):
    """ventana = ["23:30", "07:00"] -> True si la hora cae dentro (cruza la medianoche)."""
    try:
        a, b = [int(x.split(':')[0]) * 60 + int(x.split(':')[1]) for x in ventana]
    except Exception:
        return False
    lt = time.localtime(ahora or time.time())
    m = lt.tm_hour * 60 + lt.tm_min
    return (a <= m or m < b) if a > b else (a <= m < b)


# ------------------------------------------------------------------ el proceso de la cámara (camara_vision.py)
# pulgar arriba NUNCA contesta estas preguntas (mandan mensajes, cierran o borran cosas, conectan cuentas...)
NEGAR_PULGAR = {'whatsapp', 'discord', 'discord_mas', 'tareas', 'salud_limpiar', 'tailscale', 'celular', 'agendar',
                'cerrar_youtube', 'pestanas', 'automatizaciones', 'reunion', 'salida_pc', 'modo_jugar'}
ESPERA_GESTO = {'pulgar': 4.0, 'palma': 4.0, 'saludo': 8.0, 'v': 60.0}
VIDA_CLAVES = ('camara_cansancio', 'camara_sentado', 'camara_saludo', 'camara_reunion', 'camara_interaccion')   # 02-12
TODAS_CLAVES = ('postura_camara', 'gestos_camara') + VIDA_CLAVES

_NVML = {'dll': None, 'h': None, 'fallo': False}


def gpu_uso():
    """04-12: % de uso de la tarjeta de video NVIDIA (NVML con ctypes, ~0,3 ms, sin abrir programas) o None.
 Solo lee (nvmlDeviceGetUtilizationRates); si algo falla una vez, no lo vuelve a intentar."""
    if _NVML['fallo']:
        return None
    try:
        import ctypes

        class _Uso(ctypes.Structure):
            _fields_ = [('gpu', ctypes.c_uint), ('memoria', ctypes.c_uint)]
        if _NVML['dll'] is None:
            dll = ctypes.WinDLL('nvml.dll')
            h = ctypes.c_void_p()
            if dll.nvmlInit_v2() != 0 or dll.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(h)) != 0:
                raise OSError('NVML no inicia')
            _NVML.update(dll=dll, h=h)
        u = _Uso()
        if _NVML['dll'].nvmlDeviceGetUtilizationRates(_NVML['h'], ctypes.byref(u)) != 0:
            return None
        return float(u.gpu)
    except Exception:
        _NVML['fallo'] = True
        return None


class Camara:
    def __init__(self, fd):
        self.fd = fd
        self.proc = None
        self.flags = None
        self.lock = threading.Lock()
        self.salio = 0.0                 # cuándo se cerró solo (espera antes de reabrir)
        self.espera_s = 60.0
        self.motivo = 'apagado'
        self.ultimo_motivo_log = None
        self.eval = None
        self.ref = None
        self.ref_ruta = None
        self.calibrando = None           # lista de muestras mientras calibra
        self.calibra_t = 0.0
        self.ultima_muestra = None
        self.ultimo_gesto = {}
        self.uso = None
        self.uso_log_t = 0.0
        self.prox = 0.0
        self.aviso_pend = ''
        self.ocupada_t = (0.0, '')
        self.fotos_prueba = ''
        self.aviso_t = 0.0
        self._pedido_cal = False
        # 02-12: cámara viva (camara_vida.py)
        self.cansancio = camara_vida.Cansancio()
        self.presencia = camara_vida.Presencia()
        self.reacc = camara_vida.Reacciones()
        self.tope = camara_vida.Tope()
        self.ultima_cara = None              # (t, d)
        self.tapada = False
        self.tapa_avisada = False
        self.revisar_t = 0.0                 # "ya destapé la cámara": esperando la respuesta del proceso
        self.respuesta = ''                  # lo que hay que contestar (se dice en tick)
        self.cola = []                       # comentarios por decir: {tipo, texto, anim, t, vence, aviso, espontaneo}
        self.reu = []                        # [(inicio_epoch, título)] de hoy (calendario, cada 5 min en un hilo)
        self.reu_t = -1e12
        self.reu_hilo = False
        self.reu_dicho = set()
        self.ultimo_saludo = -1e12
        self.dia_visto = ''
        self.nombre_camara = ''
        self.escena = camara_vida.Escena()     # 02-12: lo ya visto y comentado mientras sigues sentado
        # 03-12: cámara compartida en reuniones (solo lectura, en silencio)
        self.compartida = ''                 # motivo de reunión mientras mira compartida ('' = normal)
        self.compartir_fallo_t = -1e12
        self.para_despues = {}               # tipo -> (texto, anim, t): lo visto en la reunión, para después
        self.compartida_antes = False
        # 04-12: jugando solo se suelta con un juego PESADO (camara_vida.CargaJuego)
        self.carga = camara_vida.CargaJuego()
        self.juego_t = -1e12                 # última medida de carga
        self.juego_log = None                # (pesado, juego, tipo) ya anotado en claudia.log
        self._cpu_prev = None                # tiempos del procesador de la medida anterior (GetSystemTimes)

    # -- ayudas
    def cfg(self, k, d=None):
        if d is None and k in camara_vida.DEFECTOS:
            d = camara_vida.DEFECTOS[k]
        return self.fd.cfg(k, d)

    def vida_on(self):
        """02-12: ¿alguna función de la cámara viva encendida?"""
        return any(bool(self.cfg(k)) for k in VIDA_CLAVES)

    def solo_cansancio(self, ahora=None):
        """02-12: de noche (`camara_noche`) la cámara sigue SOLO para el cansancio hasta `camara_cansancio_hasta`."""
        noche = self.cfg('camara_noche', ['23:30', '07:00']) or ['23:30', '07:00']
        if not _de_noche(noche, ahora):
            return False
        return bool(self.cfg('camara_cansancio')) and camara_vida.en_ventana(
            ahora or time.time(), noche[0], self.cfg('camara_cansancio_hasta'))

    def log(self, txt, color='g'):
        self.fd.log('Cámara: ' + txt, color)

    def _ref_ruta(self):
        if getattr(self.fd.J, 'EN_PRUEBA', False):
            return os.path.join(getattr(self.fd.J, 'BASE', BASE), 'tmp', 'prueba_camara', 'postura_ref.json')
        return REF_ARCHIVO

    def referencia(self):
        r = self._ref_ruta()
        if self.ref_ruta != r:
            self.ref_ruta, self.ref = r, cargar_ref(r)
        return self.ref

    def _orden_ruta(self):
        sub = 'prueba_camara' if getattr(self.fd.J, 'EN_PRUEBA', False) else ''
        return os.path.join(getattr(self.fd.J, 'BASE', BASE), 'tmp', sub, 'camara_orden.txt')

    def _evaluador(self):
        e = self.eval
        args = (float(self.cfg('postura_min', 10) or 10), float(self.cfg('postura_aviso_cada_min', 30) or 30) * 60,
                float(self.cfg('postura_tolerancia', 0.18) or 0.18), float(self.cfg('postura_cerca', 0.25) or 0.25))
        if e is None or getattr(e, '_args', None) != args:
            e = self.eval = EvaluadorPostura(minutos=args[0], cada_s=args[1], tolerancia=args[2], cerca=args[3])
            e._args = args
        return e

    # -- reunión (03-12: cámara compartida)
    def _motivo_reunion(self, ahora=None, vida=True):
        """'' o por qué hay reunión: 'en reunión' (silencio de reuniones / Claudia), 'la usa X' (otra app tiene la
 cámara), 'reunión pronto' (faltan <= `camara_reunion_soltar_min` min para una del calendario)."""
        fd = self.fd
        try:
            import silencio_reuniones
            if silencio_reuniones.activo():
                return 'en reunión'
        except Exception:
            pass
        try:
            if fd.j._en_reunion():
                return 'en reunión'
        except Exception:
            pass
        t, otra = self.ocupada_t
        if time.time() - t > 15:
            otra = camara_ocupada_por_otra()
            self.ocupada_t = (time.time(), otra)
        if otra:
            return 'la usa %s' % otra
        # 02-12: con OpenCV (dueña) la C920 NO se comparte (medido: otra app la abre pero no recibe imagen) ->
        # se suelta `camara_reunion_soltar_min` (3) min antes de una reunión del calendario (o se pasa a compartida)
        ahora_s = ahora or time.time()
        if vida and any(0 < ini - ahora_s <= float(self.cfg('camara_reunion_soltar_min')) * 60 for ini, _t in self.reu):
            return 'reunión pronto'
        return ''

    def _compartir_ok(self, ahora=None):
        """03-12: ¿se puede mirar en modo compartido? `camara_reunion_compartir` encendida y sin falla en los últimos
 `camara_compartir_reintento_min` (60) min."""
        if not self.cfg('camara_reunion_compartir'):
            return False
        ahora = ahora or time.time()
        return ahora - self.compartir_fallo_t >= float(self.cfg('camara_compartir_reintento_min')) * 60

    def compartir_fallo(self, detalle, ahora=None):
        """03-12: compartir falló -> vuelve a lo de antes (soltar la cámara) por `camara_compartir_reintento_min`."""
        self.compartir_fallo_t = ahora or time.time()
        self.espera_s = 0.0
        self.log('no pude mirar en modo compartido en la reunión (%s): vuelvo a soltar la cámara como antes '
                 '(reintento en %d min)' % (str(detalle)[:160], int(float(self.cfg('camara_compartir_reintento_min')))),
                 'a')

    def _fin_compartida(self, ahora):
        """03-12: terminó la reunión: lo que vio en silencio se dice ahora (como aviso, con los frenos de siempre)."""
        pend, self.para_despues = self.para_despues, {}
        for tipo, (txt, anim, t) in pend.items():
            if ahora - t <= float(self.cfg('camara_despues_vence_min')) * 60:
                self.log('la reunión terminó: te digo lo que vi (%s)' % tipo, 'g')
                self._encolar(tipo, txt, anim, ahora, vence=600, aviso=True)

    # -- ¿por qué no puede usar la cámara ahora? ('' = puede)
    def por_que_no(self, ahora=None):
        fd = self.fd
        postura, gestos = bool(self.cfg('postura_camara', False)), bool(self.cfg('gestos_camara', False))
        vida = self.vida_on()
        if not postura and not gestos and not vida and not self.calibrando:
            return 'apagado'
        if not os.path.exists(VENV_PY) or not os.path.exists(VISION_PY):
            return 'falta camara_venv'
        if _de_noche(self.cfg('camara_noche', ['23:30', '07:00']) or ['23:30', '07:00'], ahora) \
                and not self.solo_cansancio(ahora):
            return 'de noche'
        try:
            # 04-12: jugando, solo se suelta con un juego PESADO (lista o medido); con uno liviano sigue mirando
            if fd._en_juego() and self._juego_pesado(ahora):
                return 'jugando'
            if fd._transmitiendo():
                return 'transmitiendo'
        except Exception:
            pass
        reu = self._motivo_reunion(ahora, vida)
        if reu:
            # 03-12: en reunión Claude puede seguir mirando en modo COMPARTIDO (solo lectura; Meet/Teams son los dueños),
            # en silencio. Si está apagado o falló hace poco: como antes, suelta la cámara.
            if vida and self._compartir_ok(ahora):
                self.compartida = reu
                return ''
            self.compartida = ''
            return reu
        self.compartida = ''
        if not gestos and not vida and not self.calibrando:
            try:
                import horas
                if horas.segundos_inactivo() > 300:
                    return 'PC sin uso'
            except Exception:
                pass
        return ''

    # -- 04-12: jugando, ¿el juego es pesado? (pedido: "si no es muy pesado el juego, que no la apague")
    def _juego_actual(self):
        """(nombre del juego, ¿está en una lista de pesados?). Pesado de lista = `camara_juegos_pesados` o el juego
 que el modo juego ya marcó pesado ("modo_juego_rvc_pesados", MODO_JUEGO['pesado'] is True)."""
        mj = getattr(self.fd.J, 'MODO_JUEGO', None) or {}
        nombre = str(mj.get('juego') or '')
        en_lista = mj.get('pesado') is True or camara_vida.es_juego_pesado(nombre, self.cfg('camara_juegos_pesados'))
        return nombre, bool(en_lista)

    def _juego_pesado(self, ahora=None):
        """True = soltar la cámara por el juego. No mide (eso lo hace _medir_juego en tick): usa lo ya medido.
 Ante cualquier error, True (como antes del 04-12)."""
        ahora = ahora or time.time()
        try:
            nombre, en_lista = self._juego_actual()
            pesado, motivo = self.carga.evaluar(ahora, self.cfg, en_lista)
        except Exception as e:
            return bool(self._log_juego(True, '', 'error', 'no pude medir el juego (%s): la suelto como antes' % e))
        tipo = 'midiendo' if motivo.startswith('midiendo') else ('pesado' if pesado else 'liviano')
        if tipo == 'midiendo':
            txt = 'jugando %s: la cámara sigue mientras mido si el juego es pesado (%s)' % (nombre or 'algo', motivo)
        elif pesado:
            txt = 'jugando %s (%s): suelto la cámara para no quitarle nada al juego' % (nombre or 'algo', motivo)
        else:
            txt = ('jugando %s (%s): sigo mirando (la cámara gasta ~0,5 %% del procesador y nada de la gráfica)'
                   % (nombre or 'algo', motivo))
        self._log_juego(pesado, nombre, tipo, txt)
        return pesado

    def _log_juego(self, pesado, nombre, tipo, txt):
        clave = (bool(pesado), nombre, tipo)
        if clave != self.juego_log:
            self.juego_log = clave
            self.log(txt, 'g')
        return pesado

    def _medir_juego(self, ahora):
        """En tick: SOLO jugando, con `camara_juego_pausa` 'pesado', una medida cada `camara_juego_medir_cada_s`:
 procesador entero (GetSystemTimes, promedio desde la medida anterior) y gráfica (NVML, ~0,3 ms; no si la
 tarjeta está trabada). Al terminar el juego se olvida todo."""
        try:
            jugando = bool(self.fd._en_juego())
        except Exception:
            jugando = False
        if not jugando:
            if self.carga.desde is not None or self.juego_log is not None:
                self.carga.reiniciar()
                self._cpu_prev, self.juego_log, self.juego_t = None, None, -1e12
            return
        if str(self.cfg('camara_juego_pausa') or 'pesado').strip().lower() != 'pesado':
            return
        if ahora - self.juego_t < float(self.cfg('camara_juego_medir_cada_s')):
            return
        self.juego_t = ahora
        cpu = self._cpu_total()
        gpu = None
        try:
            trabada = getattr(self.fd.J, 'gpu_trabada_ahora', None)
            if not (callable(trabada) and trabada()):
                gpu = gpu_uso()
        except Exception:
            gpu = None
        if cpu is not None or gpu is not None:
            self.carga.agregar(ahora, cpu, gpu, self.cfg('camara_juego_medir_s'))

    def _cpu_total(self):
        """% del procesador ENTERO usado desde la medida anterior (None la primera vez o si falla)."""
        try:
            import ctypes
            from ctypes import wintypes
            ft = [wintypes.FILETIME() for _ in range(3)]          # inactivo, núcleo (incluye inactivo), usuario
            if not ctypes.windll.kernel32.GetSystemTimes(*[ctypes.byref(f) for f in ft]):
                return None
            v = [(f.dwHighDateTime << 32) | f.dwLowDateTime for f in ft]
        except Exception:
            return None
        prev, self._cpu_prev = self._cpu_prev, v
        if prev is None:
            return None
        inactivo, total = v[0] - prev[0], (v[1] - prev[1]) + (v[2] - prev[2])
        if total <= 0:
            return None
        return max(0.0, min(100.0, 100.0 * (total - inactivo) / total))

    # -- el proceso
    def vivo(self):
        p = self.proc
        return p is not None and p.poll() is None

    def _flags(self):
        postura = bool(self.cfg('postura_camara', False)) or bool(self.calibrando)
        gestos = bool(self.cfg('gestos_camara', False))
        # 02-12: de noche (solo cansancio) nada de postura, gestos, emociones ni cuerpo
        noche = self.solo_cansancio() and _de_noche(self.cfg('camara_noche', ['23:30', '07:00']) or ['23:30', '07:00'])
        if noche:
            postura, gestos = bool(self.calibrando), False
        comp = bool(self.compartida)               # 03-12: en reunión: solo mirar (sin postura, gestos ni emociones)
        if comp:
            postura, gestos = False, False
        evitar = self.cfg('camara_evitar') or []
        return (postura, gestos, int(self.cfg('camara_indice', 0) or 0), str(self.cfg('camara_backend', 'MSMF') or 'MSMF'),
                float(self.cfg('postura_cada_s', 10) or 10), float(self.cfg('gestos_fps', 8) or 8),
                self.vida_on(), noche, bool(self.cfg('camara_emociones')) and not noche and not comp,
                float(self.cfg('camara_cada_s') or 2.5), 0.0 if noche else float(self.cfg('camara_pose_cada_s') or 5),
                str(self.cfg('camara_nombre') or ''), ';'.join(evitar if isinstance(evitar, list) else [str(evitar)]),
                float(self.cfg('camara_tapa_revisar_min') or 30),
                0.0 if (noche or comp or not self.cfg('camara_bebidas')) else float(self.cfg('camara_objetos_cada_s') or 10),
                float(self.cfg('camara_objetos_umbral') or 0.3), comp)

    def abrir(self):
        fl = self._flags()
        (postura, gestos, idx, back, cada, fps, vida, _noche, emo, cada_v, pose_v, nombre, evitar, tapa_min, obj_c, obj_u,
         comp) = fl
        args = [VENV_PY, '-I', VISION_PY, '--padre', str(os.getpid()), '--indice', str(idx), '--backend', back,
                '--postura', '1' if postura else '0', '--gestos', '1' if gestos else '0',
                '--cada_postura', str(cada), '--fps_gestos', str(fps), '--modelos', MODELOS, '--base', BASE,
                '--ordenes', self._orden_ruta(),
                '--vida', '1' if vida else '0', '--emociones', '1' if emo else '0', '--cada_vida', str(cada_v),
                '--pose_vida', str(pose_v), '--nombre', nombre, '--evitar', evitar, '--tapa_min', str(tapa_min),
                '--objetos_cada', str(obj_c), '--objetos_umbral', str(obj_u),
                '--compartida', '1' if comp else '0',
                '--sin_fotos_s', str(float(self.cfg('camara_compartir_sin_imagen_s')))]
        if obj_c > 0 and _dieta_camara(self.fd):   # 03-12: dieta.py (APAGADA por defecto): también clases de comida
            args += ['--comidas', '1']
        try:
            os.remove(self._orden_ruta())          # órdenes viejas ("salir" de la vez anterior)
        except OSError:
            pass
        if self.fotos_prueba:                      # solo pruebas: fotos en vez de la cámara
            args += ['--fotos_prueba', self.fotos_prueba]
        kw = dict(cwd=BASE, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                  creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), bufsize=1, text=True, encoding='utf-8')
        try:
            import avatar_control
            p = avatar_control.popen_en_job(args, log=lambda m: self.log(m, 'a'), **kw)
        except Exception:
            p = subprocess.Popen(args, **kw)
        self.proc, self.flags = p, fl
        threading.Thread(target=self._leer, args=(p,), daemon=True, name='camara_leer').start()
        if comp:
            self.log('miro la cámara en modo COMPARTIDO (%s): solo lectura, Meet/Teams siguen con la cámara; '
                     'en silencio' % self.compartida, 'g')
            return
        self.log('abro la cámara (%s): la luz de la C920 queda prendida mientras la uso' % ', '.join(
            x for x, on in (('postura', postura), ('gestos', gestos), ('solo cansancio, de noche' if _noche else 'vida', vida))
            if on), 'g')

    def cerrar(self, motivo=''):
        p, self.proc = self.proc, None
        if p is None:
            return
        try:
            if p.poll() is None:
                try:
                    self._escribir_orden('salir')
                    p.wait(timeout=3)
                except Exception:
                    pass
            if p.poll() is None:
                try:
                    import psutil
                    for h in psutil.Process(p.pid).children(recursive=True):
                        h.kill()
                except Exception:
                    pass
                p.kill()
        except Exception:
            pass
        self.log('suelto la cámara (%s)' % (motivo or 'listo'), 'g')

    def _escribir_orden(self, txt):
        ruta = self._orden_ruta()
        os.makedirs(os.path.dirname(ruta), exist_ok=True)
        with open(ruta, 'a', encoding='utf-8') as f:
            f.write(txt + '\n')

    def orden(self, txt):
        p = self.proc
        if p is not None and p.poll() is None:
            try:
                self._escribir_orden(txt)
                return True
            except Exception:
                pass
        return False

    def _leer(self, p):
        try:
            for linea in p.stdout:
                try:
                    d = json.loads(linea)
                except Exception:
                    continue
                try:
                    self._evento(d)
                except Exception as e:
                    self.log('evento con error (%s)' % str(e)[:100], 'a')
        except Exception:
            pass

    def _evento(self, d):
        tipo = d.get('tipo')
        if tipo == 'pose':
            self.espera_s = 60.0
            self.ultima_muestra = (time.time(), d)
            if self.calibrando is not None and d.get('calibrar'):
                self.calibrando.append(d)
            elif self.cfg('postura_camara', False):
                self._evaluador().muestra(time.time(), d, self.referencia())
        elif tipo == 'gesto':
            self.tope.gesto(time.time())
            self.gesto(d.get('gesto'))
        elif tipo in ('cara', 'cuerpo', 'bostezo', 'ojos_cerrados', 'objetos'):
            self.vida_evento(d, time.time())       # 02-12: cámara viva
        elif tipo == 'info' and d.get('compartida'):
            self.nombre_camara = str(d.get('camara') or '')
            self.log('modo compartido listo con "%s" (%s)' % (self.nombre_camara, d.get('formato') or '?'), 'g')
        elif tipo == 'info':
            self.nombre_camara = str(d.get('camara') or '')
            self.log('uso la cámara "%s" (índice %s; cámaras: %s)' % (
                self.nombre_camara, d.get('indice'), ', '.join(d.get('camaras') or []) or '?'), 'g')
        elif tipo == 'camara' and d.get('estado') in ('tapada', 'destapada'):
            self.tapa_evento(d, time.time())       # 02-12: la C920 tiene tapa
        elif tipo == 'camara' and d.get('compartida'):
            # 03-12: en reunión compartir falló (no abre / sin imagen): vuelve a lo de antes (soltar) automáticamente
            self.compartir_fallo('%s%s' % (d.get('estado'), (': ' + d['detalle']) if d.get('detalle') else ''))
        elif tipo == 'camara':
            est = d.get('estado')
            self.espera_s = 300.0                  # no pelea: vuelve a probar en 5 min
            if est == 'no_encontrada':             # 02-12: sin la C920 (desenchufada): 30 min
                self.espera_s = 1800.0
                self.log('no encontré la cámara "%s" (veo: %s): reintento en 30 min' % (
                    self.cfg('camara_nombre'), ', '.join(d.get('camaras') or []) or 'ninguna'), 'a')
                return
            self.log('la cámara no responde (%s): la dejo tranquila %d min' % (est, int(self.espera_s // 60) or 1), 'a')
        elif tipo == 'uso':
            self.uso = d
            if time.time() - self.uso_log_t > 1800:
                self.uso_log_t = time.time()
                self.log('uso: %.1f %% de 1 núcleo, %d MB, pose %s ms, gestos %s ms, cara %s ms, emoción %s ms' % (
                    d.get('cpu', 0), d.get('mb', 0), d.get('ms_pose', '-'), d.get('ms_gesto', '-'),
                    d.get('ms_cara', '-'), d.get('ms_emo', '-')), 'g')
        elif tipo == 'error':
            self.log('error en el proceso: %s' % str(d.get('texto'))[:160], 'a')

    # -- gestos
    def gesto(self, g, ahora=None):
        """Hace lo que corresponde a un gesto. Devuelve lo que hizo ('' = nada)."""
        ahora = ahora or time.time()
        if not self.cfg('gestos_camara', False) or g not in ESPERA_GESTO:
            return ''
        if ahora - self.ultimo_gesto.get(g, 0.0) < ESPERA_GESTO[g]:
            return ''
        self.ultimo_gesto[g] = ahora
        fd, J, j = self.fd, self.fd.J, self.fd.j
        hecho = ''
        try:
            if g == 'saludo':
                ocupada = j.voz.hablando() or getattr(j, 'fase', 'esperando') not in ('esperando', '')
                if J.espera_activa() or not ocupada:
                    j.despertar_a_mano('saludo con la mano (cámara)')
                    hecho = 'despertar'
                    if self.cfg('camara_interaccion') and hasattr(fd, '_anim_chibi'):   # 02-12: la chibi te saluda
                        fd._anim_chibi(camara_vida.ANIM['saludo_mano'])
            elif g == 'pulgar':
                pend = getattr(j, 'pc_pendiente', None)
                guardia = getattr(j, 'guardia_conf', None)
                if (isinstance(pend, tuple) and pend and pend[0] not in NEGAR_PULGAR
                        and getattr(j, 'confirmar_pendiente', None) is None
                        and not (guardia is not None and guardia.activa())):
                    t_preg = next((x for x in pend[1:] if isinstance(x, float) and x > 1e9), None)
                    if t_preg is None or time.time() - t_preg < 120:
                        j.escritos.put(J.TextoEscrito('sí'))
                        hecho = 'sí (%s)' % pend[0]
                elif pend is None and self.cfg('camara_interaccion'):
                    self.reaccion('pulgar_suelto', ahora)         # 02-12: pulgar sin pregunta = "¡Eso!" (si toca)
            elif g == 'palma':
                hace = []
                try:
                    hace = list(j._que_hace())
                except Exception:
                    pass
                if hace:
                    j.escritos.put(J.TextoEscrito('detente'))
                    hecho = 'detente'
                elif J._musica_para_bailar():
                    j.escritos.put(J.TextoEscrito('pausa la música'))
                    hecho = 'pausa la música'
            elif g == 'v':
                if J.celebrar_confeti('chico', 'gesto V con la mano'):
                    hecho = 'celebrar'
        except Exception as e:
            self.log('gesto %s con error (%s)' % (g, str(e)[:100]), 'a')
        self.log('gesto %s -> %s' % (g, hecho or 'nada (no correspondía)'), 'g')
        return hecho

    # -- cada vuelta de funciones_dia (~1 s)
    def tick(self, ahora):
        if ahora < self.prox:
            return
        self.prox = ahora + 5
        if self.vida_on():
            self._reuniones_refrescar(ahora)       # 02-12: para soltar la cámara antes de una reunión
        self._medir_juego(ahora)                   # 04-12: jugando, ¿el juego es pesado? (solo mide si juegas)
        motivo = self.por_que_no(ahora)
        if motivo != self.ultimo_motivo_log:
            if motivo and motivo != 'apagado' or self.ultimo_motivo_log not in (None, 'apagado'):
                self.log('en pausa (%s)' % motivo if motivo else 'activa', 'g')
            self.ultimo_motivo_log = motivo
        self.motivo = motivo
        comp = bool(self.compartida)               # 03-12: entra/sale del modo compartido (reunión)
        if comp != self.compartida_antes:
            self.compartida_antes = comp
            if not comp:
                self._fin_compartida(ahora)
        with self.lock:
            if self.proc is not None and self.proc.poll() is not None:
                fl = self.flags
                self.proc = None
                self.salio = ahora
                self.log('el proceso de la cámara se cerró solo', 'a')
                if fl and fl[-1] and self.compartir_fallo_t < ahora - 30:   # compartida y no avisó por qué
                    self.compartir_fallo('el proceso compartido se cerró', ahora)
                    motivo = self.motivo = self.por_que_no(ahora)
            if motivo:
                if self.proc is not None:
                    self.cerrar(motivo)
            elif self.proc is None:
                if ahora - self.salio >= self.espera_s:
                    self.abrir()
            elif self.flags != self._flags():
                self.cerrar('cambió el ajuste')
                self.abrir()
        self._calibracion(ahora)
        self._aviso_postura(ahora)
        try:
            self._vida(ahora)                      # 02-12: cámara viva
        except Exception as e:
            self.log('vida: %s' % str(e)[:150], 'a')

    def _calibracion(self, ahora):
        if self.calibrando is None:
            return
        ok = [m for m in self.calibrando if m.get('ok')]
        if len(ok) >= 3 or ahora - self.calibra_t > 25:
            muestras, self.calibrando = self.calibrando, None
            ref = referencia_de(muestras)
            if ref:
                guardar_ref(ref, self._ref_ruta())
                self.ref_ruta = None
                self.eval = None
                self.log('postura buena guardada (%s)' % ref, 'g')
                self.fd.decir(TXT_CALIBRA_OK, recordar=False)
            else:
                self.log('no pude calibrar (vi %d muestras buenas)' % len(ok), 'a')
                self.fd.decir(TXT_CALIBRA_MAL, recordar=False)
        elif self.vivo() and ahora - self.calibra_t > 1.5 and not getattr(self, '_pedido_cal', False):
            self._pedido_cal = self.orden('calibrar')

    def _aviso_postura(self, ahora):
        if not self.cfg('postura_camara', False) or self.eval is None or not self.referencia():
            return
        if not self.aviso_pend:
            self.aviso_pend = self.eval.toca_aviso(ahora)
            if self.aviso_pend:
                self.aviso_t = ahora
        if not self.aviso_pend:
            return
        fd = self.fd
        if ahora - self.aviso_t > 600:
            self.aviso_pend = ''                       # 10 min ocupada: se olvida
            return
        try:
            libre = (fd._libre() and not fd._transmitiendo() and not fd._a_distancia()
                     and getattr(fd.j, 'pc_pendiente', None) is None and not fd.J.estado.get('muda'))
        except Exception:
            libre = False
        if not libre:
            return
        motivo, self.aviso_pend = self.aviso_pend, ''
        txt = frase(AVISO_CERCA if motivo == 'cerca' else AVISO_ENCORVADO, _estilo(fd))
        self.log('aviso de postura (%s)' % motivo, 'g')
        fd.decir(txt, recordar=False)

    def calibrar(self):
        self.calibrando = []
        self.calibra_t = time.time()
        self._pedido_cal = False
        self.prox = 0.0

    # ============================================================== 02-12: cámara viva (camara_vida.py)
    def _ajustar(self):
        p, cz = self.presencia, self.cansancio
        p.pausa_s = float(self.cfg('camara_pausa_min')) * 60
        p.ausente_s = float(self.cfg('camara_ausente_min')) * 60
        cz.ventana_s = float(self.cfg('camara_cansancio_ventana_min')) * 60
        cz.perclos_min = float(self.cfg('camara_perclos'))
        self.escena.ausencia_s = float(self.cfg('camara_escena_ausencia_min')) * 60

    def _cuerpo_visto(self, ahora):
        u = getattr(self, 'ultimo_cuerpo', None)
        return bool(u and ahora - u[0] < 8 and u[1].get('ok'))

    def _interaccion_ok(self, ahora=None):
        return bool(self.cfg('camara_interaccion')) and not self.solo_cansancio(ahora)

    def vida_evento(self, d, ahora):
        """Lo que manda camara_vision.py en modo vida (lo llama el hilo que lee el proceso, o las pruebas)."""
        self._ajustar()
        tipo = d.get('tipo')
        if self.compartida:                        # 03-12: en reunión SOLO observa (cansancio, rato sentado), en silencio
            if tipo == 'cara':
                self.espera_s = 60.0
                self.tapada = False
                self.ultima_cara = (ahora, d)
                presente = bool(d.get('ok')) or self._cuerpo_visto(ahora)
                self.presencia.muestra(ahora, presente)
                self.escena.muestra(ahora, presente)
                if d.get('ok'):
                    self.cansancio.muestra(ahora, d)
            elif tipo == 'cuerpo':
                self.ultimo_cuerpo = (ahora, d)
            elif tipo in ('bostezo', 'ojos_cerrados'):
                self.cansancio.evento(ahora, 'bostezo' if tipo == 'bostezo' else 'ojos')
                self.log('vi %s en la reunión (cansancio: %s; no digo nada)' % (
                    'un bostezo' if tipo == 'bostezo' else 'los ojos cerrados un rato', self.cansancio.estado(ahora)), 'g')
            return
        for f in list(OBSERVADORES):               # 02-12 (estiramientos.py): mira si estiras durante la pausa
            try:
                f(d, ahora)
            except Exception:
                pass
        if tipo == 'cara':
            self.espera_s = 60.0
            if self.revisar_t and ahora - self.revisar_t < 45:     # "ya destapé la cámara" y llegó una foto buena
                self.revisar_t = 0.0
                self.respuesta = camara_vida.frase('destapada_ok', _estilo(self.fd))
            self.tapada = False
            self.ultima_cara = (ahora, d)
            presente = bool(d.get('ok')) or self._cuerpo_visto(ahora)
            volvio = self.presencia.muestra(ahora, presente)
            if self.escena.muestra(ahora, presente) and self.escena.n > 1:
                self.log('escena nueva (te fuiste y volviste): olvido lo que ya te comenté', 'g')
            if d.get('ok'):
                self.cansancio.muestra(ahora, d)
            if volvio:
                self._saludo(ahora, volvio)
            if self._interaccion_ok(ahora):
                ev = self.reacc.cara(ahora, d, self.cfg)
                if ev:
                    self.reaccion(ev, ahora)
        elif tipo == 'cuerpo':
            self.ultimo_cuerpo = (ahora, d)
            if self._interaccion_ok(ahora):
                cr = self.ultima_cara[1] if self.ultima_cara and ahora - self.ultima_cara[0] < 10 else None
                ev = self.reacc.cuerpo(ahora, d, cr, self.cfg)
                if ev:
                    self.reaccion(ev, ahora)
        elif tipo == 'objetos':
            self._bebidas_vistas(d, ahora)
            if d.get('comidas') and not self.solo_cansancio(ahora) and self.presencia.presente(ahora, 60):
                _dieta_vio(self.fd, d['comidas'], ahora)     # 03-12: dieta.py (solo si está activa)
        elif tipo in ('bostezo', 'ojos_cerrados'):
            self.cansancio.evento(ahora, 'bostezo' if tipo == 'bostezo' else 'ojos')
            self.log('vi %s (cansancio: %s)' % ('un bostezo' if tipo == 'bostezo' else 'los ojos cerrados un rato',
                                                self.cansancio.estado(ahora)), 'g')

    def tapa_evento(self, d, ahora):
        est = d.get('estado')
        pedida = bool(d.get('pedida')) or bool(self.revisar_t and ahora - self.revisar_t < 45)
        if est == 'tapada':
            if not self.tapada:
                self.log('la cámara está TAPADA: la suelto (0 CPU) y la reviso cada %d min o al tiro si me dices '
                         '"ya destapé la cámara"' % int(float(self.cfg('camara_tapa_revisar_min'))), 'g')
            self.tapada = True
            if pedida:
                self.revisar_t = 0.0
                self.respuesta = camara_vida.frase('destapada_no', _estilo(self.fd))
            elif self.compartida:                  # 03-12: en reunión no se avisa (tapada a propósito, quizás)
                pass
            elif not self.tapa_avisada and self.cfg('camara_avisar_tapa'):
                self.tapa_avisada = True               # UNA vez por tapada
                txt = camara_vida.frase('tapa', _estilo(self.fd)) + \
                    ' Si la quieres tapada, dime "déjala tapada" y no te lo vuelvo a decir.'
                self._encolar('tapa', txt, camara_vida.ANIM['tapa'], ahora, vence=600)
        else:
            if self.tapada:
                self.log('la cámara se destapó: vuelvo a mirar', 'g')
            self.tapada, self.tapa_avisada = False, False
            self.cola = [x for x in self.cola if x['tipo'] != 'tapa']
            if pedida:
                self.revisar_t = 0.0
                self.respuesta = camara_vida.frase('destapada_ok', _estilo(self.fd))

    def pedir_revision(self):
        """"Ya destapé la cámara": revisa enseguida. '' = la respuesta llega después (en tick); si no, el texto."""
        self.revisar_t = time.time()
        if self.vivo():
            if self.orden('revisar'):
                return ''
        m = self.por_que_no()
        if m == 'apagado':
            self.revisar_t = 0.0
            return 'La cámara está apagada. Si quieres que te mire, di "enciende la cámara".'
        if m:
            self.revisar_t = 0.0
            return camara_vida.TXT['sin_camara'] % m
        self.salio, self.prox = 0.0, 0.0           # se abre en la próxima vuelta y la 1.ª foto contesta
        return ''

    def _avisos_guardados(self):
        try:
            return len(self.fd.j.voz.__dict__.get('_avisos') or [])
        except Exception:
            return 0

    def _saludo(self, ahora, fuera):
        if not self.cfg('camara_saludo') or self.solo_cansancio(ahora):
            return
        fd = self.fd
        vo = getattr(fd, '_volviste_obj', None)
        if vo is not None and ahora - float(getattr(vo, 'ultimo', -1e12) or -1e12) < 300:
            self.log('volviste (%d min fuera): ya te saludé con el teclado/mouse' % (fuera // 60), 'g')
            return
        if ahora - self.ultimo_saludo < float(self.cfg('camara_saludo_cada_min')) * 60:
            return
        self.ultimo_saludo = ahora
        if vo is not None:
            try:
                vo.saludado(ahora)                 # que "¡Volviste!" (teclado/mouse) no lo repita
            except Exception:
                pass
        h = time.localtime(ahora).tm_hour
        txt, anim = '', 'anim|saludo/volviste_1:2.2'
        try:
            import volviste
            pj, est, idi = fd._pj_est_idi()
            txt = volviste.frase(volviste.momento(fuera, h), pj, est, idi)
            anim = volviste.animacion(fuera, h)
        except Exception:
            pass
        if 13 <= h < 16 and fuera >= 1800:
            txt = camara_vida.frase('saludo_almuerzo', _estilo(fd))
        if not txt:
            txt = camara_vida.frase('saludo', _estilo(fd))
        n = self._avisos_guardados()
        if n:
            txt += ' Te guardé %d aviso%s: dime "¿qué me perdí?" y te cuento.' % (n, '' if n == 1 else 's')
        self.log('volviste (te vi por la cámara tras %d min fuera)' % (fuera // 60), 'g')
        self._encolar('saludo', txt, anim, ahora, vence=90)

    def reaccion(self, ev, ahora):
        """Comentario espontáneo por algo que vio (tope `camara_interaccion_cada_min`, más seguido con gestos)."""
        if not self.cfg('camara_interaccion'):
            return False
        respuesta = ev in ('saludo_mano', 'pulgar_suelto')    # tú hiciste el gesto: eso siempre se contesta
        if not respuesta and self.escena.ya(ev):
            self.log('vi "%s" (ya te lo comenté mientras sigues aquí)' % ev, 'g')
            return False
        if not self.tope.puede(ahora, self.cfg):
            self.log('vi "%s" (no comento: hace poco que comenté algo)' % ev, 'g')
            return False
        if not respuesta and not self.tope.puede_ev(ev, ahora, self.cfg):
            self.log('vi "%s" (hoy ya lo comenté hace poco: lo espacio más)' % ev, 'g')
            return False
        if ev == 'sonrisa' and random.random() < 0.5:         # "a veces"
            self.log('vi una sonrisa (esta vez no comento)', 'g')
            return False
        if not respuesta:
            self.escena.marcar(ev)
        self.tope.marcar(ahora, ev)
        self.log('vi "%s": reacciono' % ev, 'g')
        self._encolar(ev, camara_vida.frase(ev, _estilo(self.fd)), camara_vida.ANIM.get(ev, ''), ahora, vence=20,
                      espontaneo=True)
        return True

    def _bebidas_vistas(self, d, ahora):
        """02-12: el detector de objetos vio tazas/vasos/botellas/latas. Una bebida NUEVA (confirmada en 2 fotos y que
 no estaba en esta escena) -> "¿qué estás tomando?" UNA vez por escena."""
        if not self.cfg('camara_bebidas') or self.solo_cansancio(ahora):
            return
        pts = []
        for b in d.get('bebidas') or []:
            try:
                pts.append((float(b[0]), float(b[1])))
            except Exception:
                pass
        n = self.escena.objetos(ahora, pts)
        if not n:
            return
        if not self.presencia.presente(ahora, 60):
            self.log('vi una bebida nueva, pero no te veo a ti: no pregunto', 'g')
            return
        if not self.escena.marcar('bebida'):
            self.log('vi otra bebida (ya te pregunté en esta escena)', 'g')
            return
        self.log('vi una bebida nueva en la mesa: te pregunto qué es', 'g')
        self._encolar('pregunta_bebida', camara_vida.frase('pregunta_bebida', _estilo(self.fd)),
                      camara_vida.ANIM['pregunta_bebida'], ahora, vence=120, espontaneo=True,
                      pendiente=('camara_bebida', 'pregunta'))

    def _encolar(self, tipo, texto, anim, ahora, vence=60, aviso=False, espontaneo=False, pendiente=None):
        if not texto:
            return
        if any(x['tipo'] == tipo for x in self.cola):
            return
        self.cola.append({'tipo': tipo, 'texto': texto, 'anim': anim, 't': ahora, 'vence': ahora + vence,
                          'aviso': aviso, 'espontaneo': espontaneo, 'pendiente': pendiente})
        del self.cola[:-6]

    def _decir_o_guardar(self, tipo, texto, anim, ahora):
        """03-12: fuera de reunión, a la cola como siempre; en reunión (compartida) se GUARDA para después (silencio)."""
        if self.compartida:
            self.para_despues[tipo] = (texto, anim, ahora)
            self.log('lo anoto para después de la reunión (%s): no digo nada ahora' % tipo, 'g')
            return
        self._encolar(tipo, texto, anim, ahora, vence=600, aviso=True)

    def _freno_habla(self, ahora, item):
        """'' = puede hablar. Frenos de iniciativa.py (juego, transmisión, reunión, video, ocupada, muda, celular,
 "cállate"...) + pregunta pendiente; los espontáneos además respetan "no me hables por tu cuenta"."""
        fd, j = self.fd, self.fd.j
        if item.get('espontaneo'):                 # 02-12: le acabas de hablar -> no te interrumpe (espera)
            try:
                if ahora - float(getattr(j, 'ultima_charla', 0.0) or 0.0) < float(self.cfg('camara_charla_espera_s')):
                    return 'conversando'
            except Exception:
                pass
        ini = None
        try:
            ini = fd._ini()
        except Exception:
            ini = None
        try:
            ctx = dict(fd._contexto_iniciativa(ahora))
        except Exception:
            ctx = None
        if ini is not None and ctx is not None:
            ctx['inactivo_s'] = 0.0                # la cámara te ve: estás aunque no toques el mouse
            if ahora < float(ini.e.get('callada_hasta') or 0):
                return 'callada'
            m = ini.freno_contexto(ctx, ahora)
            if m:
                return m
            if item.get('espontaneo') and not ini.activa():
                return 'no hablo por mi cuenta'
            if item['tipo'] == 'sentado' and ahora - float(ctx.get('ultimo_cuidado') or -1e18) < 600:
                return 'aviso de cuidados reciente'
            return ''
        try:                                       # sin iniciativa (pruebas o falla): los frenos básicos
            if fd._en_juego():
                return 'jugando'
            if fd._transmitiendo():
                return 'transmitiendo'
            if j._en_reunion():
                return 'en reunión'
            if fd._viendo_video():
                return 'viendo video'
            if not fd._libre() or getattr(j, 'pc_pendiente', None) is not None or fd.J.estado.get('muda'):
                return 'ocupada'
            if fd._a_distancia():
                return 'celular'
        except Exception:
            return 'no sé si puedo'
        return ''

    def _decir_cola(self, ahora):
        self.cola = [x for x in self.cola if x['vence'] >= ahora]
        if not self.cola or self.compartida:       # 03-12: en reunión (compartida) Claude no dice nada por su cuenta
            return
        item = self.cola[0]
        m = self._freno_habla(ahora, item)
        fd = self.fd
        if m:
            if m == 'viendo video' and item['aviso']:
                self.cola.pop(0)
                self.log('aviso de %s guardado (estás viendo un video)' % item['tipo'], 'g')
                fd.decir_aviso(item['texto'])      # se guarda y sale en "Mientras veías..."
            return
        self.cola.pop(0)
        if item.get('anim') and hasattr(fd, '_anim_chibi'):
            fd._anim_chibi(item['anim'])
        self.log('digo (%s): %s' % (item['tipo'], item['texto'][:80]), 'g')
        if item['aviso']:
            fd.decir_aviso(item['texto'])
        else:
            fd.decir(item['texto'], recordar=False)
        if item.get('pendiente'):                  # pregunta: la respuesta llega por funciones_dia (responder_bebida)
            try:
                fd.j.pc_pendiente = tuple(item['pendiente']) + (ahora,)
            except Exception:
                pass

    def _reuniones_refrescar(self, ahora):
        if getattr(self.fd.J, 'EN_PRUEBA', False) or self.reu_hilo or ahora - self.reu_t < 300:
            return
        self.reu_hilo, self.reu_t = True, ahora

        def hilo():
            try:
                import calendario
                lista = []
                if not hasattr(calendario, 'hay_fuente') or calendario.hay_fuente():
                    for e in calendario.reuniones('hoy', desde_ahora=True):
                        if e.get('todo_el_dia') or e.get('cancelado'):
                            continue
                        lista.append((e['inicio'].timestamp(), str(e.get('titulo') or '')))
                self.reu = lista
            except Exception as ex:
                self.log('calendario: %s' % str(ex)[:120], 'a')
            finally:
                self.reu_hilo = False
        threading.Thread(target=hilo, daemon=True, name='camara_reuniones').start()

    def _reunion_comentario(self, ahora):
        desde, hasta = float(self.cfg('camara_reunion_desde_min')) * 60, float(self.cfg('camara_reunion_hasta_min')) * 60
        for ini, titulo in list(self.reu):
            clave = '%d' % ini
            falta = ini - ahora
            if clave in self.reu_dicho or not (desde <= falta <= hasta):
                continue
            if not self.presencia.presente(ahora, 120):
                continue                           # solo si te ve frente al PC
            self.reu_dicho.add(clave)
            try:
                if self.fd._sin_pega('reuniones', ahora):
                    continue
            except Exception:
                pass
            txt = camara_vida.frase('reunion', _estilo(self.fd)) % int(round(falta / 60))
            self.log('reunión "%s" en %d min y te veo frente al PC' % (titulo[:40], falta // 60), 'g')
            self._encolar('reunion', txt, 'anim|emociones/sorpresa:2', ahora, vence=180, aviso=True)

    def _vida(self, ahora):
        if not self.vida_on():
            self.cola = []
            return
        self._ajustar()
        if self.respuesta:                         # "ya destapé la cámara" -> "¡Ahí sí te veo!" / "todavía no te veo"
            txt, self.respuesta = self.respuesta, ''
            self.fd.decir(txt, recordar=False)
        elif self.revisar_t and ahora - self.revisar_t > 45:
            self.revisar_t = 0.0
            self.fd.decir(camara_vida.frase('destapada_no', _estilo(self.fd)) if self.tapada or self.vivo()
                          else camara_vida.TXT['sin_camara'] % (self.motivo or 'un momento'), recordar=False)
        noche = self.solo_cansancio(ahora)
        if self.vivo() and not self.tapada and not self.motivo:
            if self.cfg('camara_cansancio'):
                nc = camara_vida.es_noche_cansancio(self.cfg, ahora)
                e = self.cansancio.toca(
                    ahora, int(self.cfg('camara_cansancio_puntos_noche' if nc else 'camara_cansancio_puntos')),
                    float(self.cfg('camara_cansancio_cada_min_noche' if nc else 'camara_cansancio_cada_min')) * 60)
                if e and not nc and not self.escena.marcar('cansado'):
                    self.log('te veo cansado (%s), pero ya te lo dije mientras sigues aquí' % e, 'g')
                elif e:
                    tipo = 'cansado_noche' if nc else 'cansado'
                    self.log('te veo cansado (%s)' % e, 'g')
                    self._decir_o_guardar(tipo, camara_vida.frase(tipo, _estilo(self.fd)), camara_vida.ANIM[tipo],
                                          ahora)
            if not noche and self.cfg('camara_sentado'):
                s = self.presencia.toca_sentado(ahora, float(self.cfg('camara_sentado_min')),
                                                float(self.cfg('camara_sentado_cada_min')) * 60)
                if s:
                    self.log('llevas %d min sentado' % (s // 60), 'g')
                    self._decir_o_guardar('sentado', camara_vida.frase('sentado', _estilo(self.fd)) %
                                          camara_vida.duracion(s), camara_vida.ANIM['sentado'], ahora)
            if not noche and self.cfg('camara_reunion') and not self.compartida:
                self._reunion_comentario(ahora)
        self._decir_cola(ahora)

    def texto_cansado(self, ahora=None):
        ahora = ahora or time.time()
        if not self.vida_on():
            return 'No te estoy mirando con la cámara. Si quieres, di "vigílame el cansancio".'
        if self.tapada:
            return 'No te veo: la cámara está tapada.'
        if not self.vivo():
            return camara_vida.TXT['sin_camara'] % (self.motivo if self.motivo and self.motivo != 'apagado' else 'un momento')
        nivel, e = self.cansancio.nivel(ahora)
        if nivel in ('sin_datos', 'bien'):
            return camara_vida.TXT[nivel]
        return camara_vida.TXT[nivel] % camara_vida.detalle_cansancio(e)


# ================================================================== enganche con funciones_dia (fd = FuncionesDia)
CAM = None
OBSERVADORES = []          # 02-12 (estiramientos.py): f(evento, ahora) por cada foto de vida ('cara', 'cuerpo'...)


def pedir_cuerpo_seguido():
    """02-12 (estiramientos.py): pausa de estiramientos -> 4 min con el cuerpo en cada foto. False sin cámara abierta."""
    c = CAM
    return bool(c is not None and c.orden('estirar'))


def _cam(fd):
    global CAM
    if CAM is None or CAM.fd is not fd:
        CAM = Camara(fd)
    return CAM


def _estilo(fd):
    try:
        import iniciativa
        return iniciativa.estilo_de(fd.J.personaje_actual(), fd.J.estilo_actual())
    except Exception:
        return 'normal'


def poner(fd_o_J, clave, on, origen='menú'):
    """Prende/apaga 'postura_camara' o 'gestos_camara' (menú o voz). fd_o_J = FuncionesDia o el módulo claudia."""
    J = getattr(fd_o_J, 'J', fd_o_J)
    if getattr(J, 'EN_PRUEBA', False):
        J.CFG[clave] = bool(on)                    # pruebas: solo en memoria
    else:
        J.guardar_config(**{clave: bool(on)})
    try:
        J.log('Cámara: %s %s (%s)' % (clave, 'encendida' if on else 'apagada', origen), 'g')
    except Exception:
        pass
    if CAM is not None:
        CAM.prox = 0.0                             # la próxima vuelta abre o cierra enseguida


def voz_vida(fd, que):
    """02-12: frases de la cámara viva (camara_vida.entender)."""
    cam = _cam(fd)
    fd.log('Cámara: %s (voz)' % que, 'g')
    T = camara_vida.TXT
    if que in ('cansancio_on', 'vida_on', 'interaccion_on') and not os.path.exists(VENV_PY):
        fd.decir(TXT_SIN_VENV, recordar=False)
    elif que == 'me_veo_cansado':
        fd.decir(cam.texto_cansado(), recordar=False)
    elif que in ('cansancio_on', 'cansancio_off'):
        poner(fd, 'camara_cansancio', que == 'cansancio_on', 'voz')
        fd.decir(T[que], recordar=False)
    elif que in ('sentado_on', 'sentado_off'):
        poner(fd, 'camara_sentado', que == 'sentado_on', 'voz')
        fd.decir(T[que], recordar=False)
    elif que in ('interaccion_on', 'interaccion_off'):
        poner(fd, 'camara_interaccion', que == 'interaccion_on', 'voz')
        fd.decir(T[que], recordar=False)
    elif que == 'vida_on':
        for k in VIDA_CLAVES:
            poner(fd, k, True, 'voz')
        fd.decir(T['vida_on'], recordar=False)
    elif que == 'vigilar_off':                     # "deja de vigilarme" = como "apaga la cámara"
        return voz(fd, 'apaga la cámara')
    elif que in ('tapa_off', 'tapa_on'):           # "no quiero cámara" / "déjala tapada": no lo vuelve a recordar
        poner(fd, 'camara_avisar_tapa', que == 'tapa_on', 'voz')
        cam.cola = [x for x in cam.cola if x['tipo'] != 'tapa']
        fd.decir(T[que], recordar=False)
    elif que == 'destapada':                       # "ya destapé la cámara": revisa enseguida
        txt = cam.pedir_revision() if not getattr(fd.J, 'EN_PRUEBA', False) else 'Déjame ver...'
        if txt:
            fd.decir(txt, recordar=False)
    return True


def _dieta_camara(fd):
    """03-12: ¿la dieta (dieta.py) quiere las clases de comida? Solo con `dieta_activa` y `dieta_camara` (apagadas).
 La dieta NUNCA prende la cámara: solo mira si la cámara viva ya está encendida por el usuario."""
    try:
        import dieta
        return dieta.camara_pedida(fd.J.CFG)
    except Exception:
        return False


def _dieta_vio(fd, comidas, ahora):
    try:
        import dieta
        clases = [str(x[3]) for x in comidas if isinstance(x, (list, tuple)) and len(x) >= 4]
        dieta.vio_comida(fd, clases, ahora)
    except Exception as e:
        try:
            fd.log('Dieta: cámara (%s)' % str(e)[:80], 'a')
        except Exception:
            pass


def _ruta_bebidas(fd):
    if getattr(fd.J, 'EN_PRUEBA', False):
        return os.path.join(BASE, 'tmp', 'prueba_camara', 'bebidas_dia.json')
    return os.path.join(BASE, 'memoria', 'bebidas_dia.json')


def registrar_bebida(fd, tipo, dicho=''):
    """02-12: anota la bebida del día (memoria\\bebidas_dia.json) y contesta: reto si café + energética o 2+
 energéticas (una vez por cada bebida extra), a veces felicita el agua, si no "Anotado: café"."""
    hoy = camara_vida.anotar_bebida(_ruta_bebidas(fd), tipo, time.time(), dicho)
    est = _estilo(fd)
    cam = CAM
    if cam is not None:
        cam.escena.marcar('bebida')                # ya sé qué es: no lo vuelvo a preguntar mientras sigas aquí
    fd.log('Cámara: bebida anotada: %s (hoy van %d)' % (tipo, len(hoy)), 'g')
    if camara_vida.toca_reto(hoy):
        txt, anim = camara_vida.frase('reto', est) % camara_vida.cuantas_texto(hoy), camara_vida.ANIM['reto']
    elif tipo == 'agua' and random.random() < 0.5:
        txt, anim = camara_vida.frase('agua_bien', est), camara_vida.ANIM['agua_bien']
    else:
        txt, anim = camara_vida.frase('bebida_ok', est) % camara_vida.NOMBRE_BEBIDA.get(tipo, tipo), ''
    if anim and hasattr(fd, '_anim_chibi'):
        fd._anim_chibi(anim)
    fd.decir(txt, recordar=False)
    return True


def responder_bebida(fd, texto):
    """Respuesta a "¿qué estás tomando?" (pc_pendiente ('camara_bebida', 'pregunta', t)). False = era otra cosa."""
    pend = getattr(fd.j, 'pc_pendiente', None)
    if not isinstance(pend, tuple) or len(pend) < 3 or pend[0] != 'camara_bebida':
        return False
    fd.j.pc_pendiente = None
    if time.time() - float(pend[2]) > 120:
        return False
    n = camara_vida._norm(texto)
    tipo = camara_vida.tipo_bebida(texto)
    if not tipo:
        if re.match(r'^(?:nada|no (?:es )?nada|no te importa|no|es un lapiz|es un vaso vacio|vacio|nada que ver)\b', n):
            fd.decir('Ya, no pregunto más.', recordar=False)
            return True
        return False                               # otra cosa: sigue su camino
    return registrar_bebida(fd, tipo, texto)


def voz(fd, t):
    que = entender(t)
    if not que:
        qb = camara_vida.entender_bebida(t)        # 02-12: "me traje un café", "¿cuántos cafés llevo?"
        if qb == 'cuantas_bebidas':
            fd.log('Cámara: ¿qué he tomado hoy? (voz)', 'g')
            fd.decir(camara_vida.resumen_bebidas(camara_vida.de_hoy(_ruta_bebidas(fd))), recordar=False)
            return True
        if isinstance(qb, tuple):
            return registrar_bebida(fd, qb[1], t)
        qv = camara_vida.entender(t)               # 02-12: cámara viva
        return voz_vida(fd, qv) if qv else False
    cam = _cam(fd)
    fd.log('Cámara: %s (voz)' % que, 'g')
    if que in ('postura_on', 'gestos_on') and not os.path.exists(VENV_PY):
        fd.decir(TXT_SIN_VENV, recordar=False)
        return True
    if que == 'postura_on':
        poner(fd, 'postura_camara', True, 'voz')
        fd.decir(TXT_POSTURA_ON_REF if cam.referencia() else TXT_POSTURA_ON, recordar=False)
    elif que == 'postura_off':
        poner(fd, 'postura_camara', False, 'voz')
        fd.decir(TXT_POSTURA_OFF, recordar=False)
    elif que == 'gestos_on':
        poner(fd, 'gestos_camara', True, 'voz')
        fd.decir(TXT_GESTOS_ON, recordar=False)
    elif que == 'gestos_off':
        poner(fd, 'gestos_camara', False, 'voz')
        fd.decir(TXT_GESTOS_OFF, recordar=False)
    elif que == 'camara_off':
        for k in TODAS_CLAVES:                     # 02-12: también la cámara viva
            poner(fd, k, False, 'voz')
        cam.calibrando = None
        cam.cola = []
        if not getattr(fd.J, 'EN_PRUEBA', False):
            with cam.lock:
                cam.cerrar('pedido por voz')
        fd.decir(TXT_CAMARA_OFF, recordar=False)
    elif que == 'calibrar':
        if not fd.cfg('postura_camara', False):
            fd.decir(TXT_CALIBRA_SIN, recordar=False)
            return True
        m = cam.por_que_no() if not getattr(fd.J, 'EN_PRUEBA', False) else ''
        if m and m != 'apagado':
            fd.decir(TXT_CALIBRA_PAUSA % m, recordar=False)
            return True
        cam.calibrar()
        fd.decir(TXT_CALIBRA_MIRO, recordar=False)
    elif que == 'estado':
        fd.decir(texto_estado(fd, cam), recordar=False)
    elif que == 'como_postura':
        fd.decir(texto_como_postura(fd, cam), recordar=False)
    return True


def texto_estado(fd, cam):
    on = [x for x, k in (('tu postura', 'postura_camara'), ('tus gestos', 'gestos_camara'),
                         ('si te ves cansado', 'camara_cansancio'), ('cuánto rato llevas sentado', 'camara_sentado'),
                         ('cuándo vuelves', 'camara_saludo'), ('lo que haces, para reaccionar', 'camara_interaccion'))
          if cam.cfg(k)]
    if not on:
        return 'No, la cámara está apagada. Si quieres que te mire, di "enciende la cámara".'
    que = ', '.join(on[:-1]) + (' y ' if len(on) > 1 else '') + on[-1]
    if cam.vivo() and cam.tapada:
        return ('La tengo prendida pero está tapada, así que no te veo. La reviso cada %d minutos; si la destapas, '
                'dime "ya destapé la cámara".' % int(float(cam.cfg('camara_tapa_revisar_min'))))
    if cam.vivo():
        return ('Sí, la estoy usando (por eso la lucecita de la cámara está prendida): miro %s. Todo queda en el PC: '
                'no guardo ni envío imágenes. Para apagarla di "apaga la cámara".' % que)
    m = cam.motivo if cam.motivo and cam.motivo != 'apagado' else 'un momento'
    return 'Tengo activado mirar %s, pero ahora la cámara está en pausa (%s).' % (que, m)


def texto_como_postura(fd, cam):
    if not fd.cfg('postura_camara', False):
        return 'No estoy vigilando tu postura. Si quieres, di "Claude, vigila mi postura".'
    ref = cam.referencia()
    if not ref:
        return 'Todavía no sé cuál es tu postura buena: siéntate derecho y dime "Claude, esta es mi postura buena".'
    um = cam.ultima_muestra
    if not um or time.time() - um[0] > 120:
        return 'No te he visto hace rato en la cámara.'
    c = clasificar(um[1], ref, float(fd.cfg('postura_tolerancia', 0.18) or 0.18), float(fd.cfg('postura_cerca', 0.25) or 0.25))
    return {'buena': '¡Bien! Ahora estás bien sentado.', 'encorvado': 'Ahora mismo estás un poco encorvado.',
            'cerca': 'Ahora estás muy cerca de la pantalla.'}.get(c, 'No te veo bien en la cámara ahora.')


def tick(fd, ahora):
    """Cada vuelta de funciones_dia: abre o suelta la cámara según toque y da el aviso de postura."""
    if getattr(fd.J, 'EN_PRUEBA', False):
        return
    if CAM is None and not (fd.cfg('postura_camara', False) or fd.cfg('gestos_camara', False)
                            or any(fd.cfg(k, camara_vida.DEFECTOS.get(k)) for k in VIDA_CLAVES)):
        return                                     # apagadas y nunca usadas: ni siquiera crea el objeto
    _cam(fd).tick(ahora)


def volviste_freno(aus, ahora=None):
    """02-12: para funciones_dia._volviste_saludar ("¡Volviste!" por teclado/mouse): motivo para NO saludar si la
 cámara te vio durante la "ausencia" (estabas, solo sin tocar nada) o si ya te saludó la cámara. '' = saluda."""
    cam = CAM
    if cam is None:
        return ''
    ahora = ahora or time.time()
    if ahora - cam.ultimo_saludo < 300:
        return 'ya te saludé por la cámara'
    try:
        if cam.vida_on() and cam.presencia.te_vio_entre(ahora - aus + 120, ahora - 90):
            return 'la cámara te vio (no te fuiste)'
    except Exception:
        pass
    return ''
