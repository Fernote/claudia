"""Cámara "viva" (02-12): Claude mira (en modo liviano) y reacciona. TODO LOCAL, 0 tokens, nunca guarda ni envía fotos.

Pedido del usuario (02-12): usar la cámara Logitech C920 para
 1. cansancio/sueño: bostezos, ojos cerrados un rato y PERCLOS (porcentaje de fotos con ojos cerrados) en una ventana
 de `camara_cansancio_ventana_min` (10) min -> frase corta con su personalidad (máx. 1 cada 45 min; de noche, desde
 las 23:00, más insistente: umbral más bajo y 1 cada 30 min);
 2. mucho rato sentado: > `camara_sentado_min` (90) min frente al PC sin pausas de >= `camara_pausa_min` (3) min ->
 pararse/estirarse/agua (máx. 1 cada 60 min);
 3. saludo al volver: ausente >= `camara_ausente_min` (15) min y vuelve -> "¡Volviste!" (+ "te guardé N avisos");
 4. reunión próxima (calendario, sin tokens): 10-15 min antes, si te ve frente al PC -> "arréglate un poco y ordena el
 escritorio" (1 vez por reunión; finde sin pega);
 5. interacción (`camara_interaccion`): sonrisa, sorpresa, otra persona en cámara, estirarse, irse y volver, gestos;
 experimentales apagadas: mirada fija a la cámara, mano en la cara, tomar algo;
 6. tapa: la C920 tiene tapa. Tapada (casi negro parejo) -> "oye, no te veo" UNA vez por tapada (se apaga para siempre
 con "no quiero cámara" / "déjala tapada"); tapada la revisa cada `camara_tapa_revisar_min` (30) min sin gastar CPU.
Este archivo es SOLO biblioteca estándar (lo importan camara.py en el venv principal y camara_vision.py en
herramientas\\camara_venv): la geometría recibe numpy/cv2 como parámetros. Detalle: docs\\HISTORIAL_TECNICO.md
"Cámara viva (02-12)".
"""
import math
import random
import re
import time
import unicodedata
from collections import deque

DEFECTOS = {
    'camara_cansancio': True,              # 1. cansancio / sueño
    'camara_sentado': True,                # 2. mucho rato sentado
    'camara_saludo': True,                 # 3. saludo al volver
    'camara_reunion': True,                # 4. comentario antes de una reunión
    'camara_interaccion': True,            # 5. reacciona a lo que ve
    'camara_avisar_tapa': True,            # 6. "oye, no te veo" (se apaga para siempre con "déjala tapada")
    'camara_cada_s': 2.5,                  # modo liviano: 1 foto cada 2,5 s
    'camara_pose_cada_s': 5.0,             # cuerpo (estirarse, manos) cada 5 s
    'camara_nombre': 'C920',               # la cámara se elige por NOMBRE (Media Foundation), no por número
    'camara_evitar': ['Iriun'],            # nunca la del celular
    'camara_tapa_revisar_min': 30,         # tapada: la revisa cada media hora (abre, 1 foto, suelta) o enseguida si le dices "ya destapé la cámara"
    'camara_cansancio_ventana_min': 10,
    'camara_cansancio_puntos': 3,          # de día
    'camara_cansancio_puntos_noche': 2,    # de noche (más insistente)
    'camara_cansancio_noche_desde': '23:00',
    'camara_cansancio_cada_min': 45,
    'camara_cansancio_cada_min_noche': 30,
    'camara_cansancio_hasta': '02:00',     # de noche la cámara sigue SOLO para el cansancio hasta esta hora
    'camara_perclos': 0.25,                # >= 25 % de fotos con ojos cerrados = 2 puntos
    'camara_sentado_min': 90,
    'camara_sentado_cada_min': 60,
    'camara_pausa_min': 3,
    'camara_ausente_min': 15,
    'camara_saludo_cada_min': 30,
    'camara_reunion_desde_min': 10,        # comentario entre 10 y 15 min antes
    'camara_reunion_hasta_min': 15,
    'camara_reunion_soltar_min': 3,        # suelta la cámara 3 min antes de una reunión (Teams/Meet la necesitan)
    'camara_reunion_compartir': False,     # 03-12: en reunión sigue mirando en modo COMPARTIDO (solo lectura), en silencio
    'camara_compartir_reintento_min': 60,  # 03-12: si compartir falla, vuelve a soltarla como antes por 60 min
    'camara_compartir_sin_imagen_s': 60,   # 03-12: compartida sin imagen tanto rato = falla (Meet apagó su cámara...)
    'camara_despues_vence_min': 120,       # 03-12: lo visto en la reunión se dice al terminar si pasó hace < 2 h
    'camara_interaccion_cada_min': 4,      # mínimo entre comentarios espontáneos
    'camara_interaccion_gestos_min': 1,    # si estás haciendo gestos (últimos 5 min), más seguido
    'camara_interaccion_max_dia': 20,
    'camara_emociones': True,              # HSEmotion (ONNX local) para sonrisa/sorpresa/tristeza
    'camara_mirada': False,                # experimental: "¿qué me miras?"
    'camara_mano_cara': False,             # experimental: cara apoyada en la mano -> "¿estás bien?"
    'camara_tomar': False,                 # experimental: mano a la boca con la cabeza atrás -> "¡salud!"
    # 02-12 (2.º pedido): "que sea inteligente": escena + bebidas
    'camara_escena_ausencia_min': 3,       # te paras y te vas >= 3 min = escena nueva (se olvida lo ya comentado)
    'camara_bebidas': True,                # taza/vaso/botella nueva -> "¿qué estás tomando?" (1 vez por escena)
    'camara_objetos_cada_s': 10,           # detector de objetos (EfficientDet-Lite2) cada 10 s
    'camara_objetos_umbral': 0.3,
    # 02-12 (ideas de companions de GitHub): la MISMA reacción se espacia cada vez más en el día (20, 40, 80 min...)
    'camara_repetir_min': 20,
    'camara_charla_espera_s': 20,          # si le acabas de hablar, lo espontáneo espera (no te interrumpe)
    # 04-12 (pedido: "si el juego no es muy pesado, que no la apague"): la cámara usa 2-4 % de UN núcleo (0,3-0,7 %
    # del procesador entero) y NADA de la tarjeta de video; solo se suelta con un juego PESADO (CargaJuego)
    'camara_juego_pausa': 'pesado',        # 'pesado' (medido o en la lista) | 'siempre' (como antes del 04-12) | 'nunca'
    'camara_juegos_pesados': ['AION2'],    # siempre pesados (nombre del juego o su .exe); también "modo_juego_rvc_pesados"
    'camara_juego_cpu_max': 85,            # procesador ENTERO promedio >= 85 % durante camara_juego_medir_s = pesado
    'camara_juego_gpu_max': 90,            # tarjeta de video promedio >= 90 % durante camara_juego_medir_s = pesado
    'camara_juego_medir_s': 120,           # ventana del promedio (2 min: una pantalla de carga no basta)
    'camara_juego_medir_cada_s': 10,       # una medida cada 10 s, solo mientras juegas (NVML: ~0,3 ms)
    'camara_juego_vuelve_min': 3,          # pesado por medida: vuelve cuando lleva 3 min 15 puntos por debajo
}


def c(cfg, k):
    try:
        v = cfg(k, None) if callable(cfg) else (cfg or {}).get(k)
    except Exception:
        v = None
    return DEFECTOS.get(k) if v is None else v


def _hm(txt, defecto='00:00'):
    try:
        h, m = str(txt).split(':')
        return int(h) * 60 + int(m)
    except Exception:
        h, m = defecto.split(':')
        return int(h) * 60 + int(m)


def minuto_del_dia(ahora):
    lt = time.localtime(ahora)
    return lt.tm_hour * 60 + lt.tm_min


def en_ventana(ahora, desde, hasta):
    """True si la hora cae entre desde y hasta (texto "HH:MM"; cruza la medianoche si desde > hasta)."""
    a, b, m = _hm(desde), _hm(hasta), minuto_del_dia(ahora)
    return (a <= m or m < b) if a > b else (a <= m < b)


def es_noche_cansancio(cfg, ahora):
    """Desde `camara_cansancio_noche_desde` (23:00) hasta las 07:00: avisos de cansancio más insistentes."""
    return en_ventana(ahora, c(cfg, 'camara_cansancio_noche_desde'), '07:00')


# ================================================================== geometría (camara_vision.py, cuadro a cuadro)
OJO_IZQ = (33, 160, 158, 133, 153, 144)       # FaceMesh: esquina, arriba x2, esquina, abajo x2 (EAR de Soukupová 2016)
OJO_DER = (362, 385, 387, 263, 373, 380)


def _dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def ear(pts):
    """Eye Aspect Ratio promedio de los 2 ojos (pts en píxeles). Abierto ~0,25-0,35; cerrado < ~0,15."""
    vals = []
    for o in (OJO_IZQ, OJO_DER):
        p = [pts[i] for i in o]
        h = _dist(p[0], p[3])
        if h <= 0:
            continue
        vals.append((_dist(p[1], p[5]) + _dist(p[2], p[4])) / (2.0 * h))
    return sum(vals) / len(vals) if vals else 0.3


def cabeza(m):
    """(pitch, yaw) en grados desde la matriz 4x4 de MediaPipe (pitch > 0 = cabeza hacia atrás/arriba)."""
    try:
        pitch = math.degrees(math.atan2(-m[1][2], m[2][2]))
        yaw = math.degrees(math.asin(max(-1.0, min(1.0, m[0][2]))))
        return round(pitch, 1), round(yaw, 1)
    except Exception:
        return 0.0, 0.0


EMOCIONES = ('enojo', 'desprecio', 'asco', 'miedo', 'alegria', 'neutral', 'tristeza', 'sorpresa')   # HSEmotion 8


def emocion_de_cara(net, rgb, pts01, np, cv2):
    """HSEmotion enet_b0_8_best_vgaf (Savchenko, Apache-2.0) con cv2.dnn: recorta la cara (puntos 0..1 de
 MediaPipe, margen 10 %), 224x224, normaliza como ImageNet -> 8 probabilidades (EMOCIONES)."""
    h, w = rgb.shape[:2]
    xs = [p[0] * w for p in pts01]
    ys = [p[1] * h for p in pts01]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    lado = max(x1 - x0, y1 - y0) * 1.2
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    a, b = int(max(0, cx - lado / 2)), int(max(0, cy - lado / 2))
    cara = rgb[b:int(min(h, cy + lado / 2)), a:int(min(w, cx + lado / 2))]
    if cara.size == 0 or cara.shape[0] < 20 or cara.shape[1] < 20:
        return None
    x = cv2.resize(cara, (224, 224)).astype('float32') / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], dtype='float32')) / np.array([0.229, 0.224, 0.225], dtype='float32')
    net.setInput(x.transpose(2, 0, 1)[None])
    z = net.forward()[0].astype('float64')
    z = np.exp(z - z.max())
    return [float(v) for v in z / z.sum()]


def resumen_cara(bs, pts_px, n, matriz=None, emo=None):
    """Una foto -> SOLO números: {'ok','n','ojos','ear','boca','sonrisa','cejas','abiertos','mirada','pitch','yaw',
 'emo','emo_p'}. bs = blendshapes {nombre: puntaje}."""
    g = lambda k: float(bs.get(k, 0.0) or 0.0)
    pitch, yaw = cabeza(matriz) if matriz is not None else (0.0, 0.0)
    d = {'tipo': 'cara', 'ok': True, 'n': int(n),
         'ojos': round((g('eyeBlinkLeft') + g('eyeBlinkRight')) / 2, 3),
         'ear': round(ear(pts_px), 3) if pts_px else 0.3,
         'boca': round(g('jawOpen'), 3),
         'sonrisa': round((g('mouthSmileLeft') + g('mouthSmileRight')) / 2, 3),
         'cejas': round(g('browInnerUp'), 3),
         'abiertos': round((g('eyeWideLeft') + g('eyeWideRight')) / 2, 3),
         'mirada': round(max((g('eyeLookDownLeft') + g('eyeLookDownRight')) / 2, (g('eyeLookUpLeft') + g('eyeLookUpRight')) / 2,
                             (g('eyeLookInLeft') + g('eyeLookOutRight')) / 2, (g('eyeLookOutLeft') + g('eyeLookInRight')) / 2), 3),
         'pitch': pitch, 'yaw': yaw}
    if emo:
        i = max(range(len(emo)), key=lambda k: emo[k])
        d['emo'], d['emo_p'] = EMOCIONES[i], round(emo[i], 3)
    return d


def ojos_cerrados(d):
    """Ojos cerrados en esta foto: párpados (blendshape) >= 0,45 sin sonrisa grande (al reír se achinan) o EAR < 0,15.
 Con la cabeza muy girada o inclinada (> 25°) no se cuenta (mirar el teclado no es dormirse)."""
    if not d or not d.get('ok'):
        return None
    if abs(float(d.get('pitch', 0))) > 25 or abs(float(d.get('yaw', 0))) > 30:
        return None
    # 02-12 medido con fotos públicas: EAR < 0,15 o párpados >= 0,45 encontró 3 de 4 caras con ojos cerrados sin
    # sonrisa y 0 falsos en ~30 caras con ojos abiertos; reír achina los ojos (EAR 0,11) -> con sonrisa no cuenta
    if d.get('sonrisa', 0) >= 0.5:
        return False
    return bool(d['ojos'] >= 0.45 or d.get('ear', 0.3) < 0.15)


def candidato_bostezo(d):
    return bool(d and d.get('ok') and d.get('boca', 0) >= 0.5 and d.get('sonrisa', 0) < 0.4)


def confirmar_bostezo(muestras):
    """Ráfaga de ~4 fotos en 2 s: un bostezo deja la boca muy abierta y quieta (>= 3 de 4 con boca >= 0,45);
 hablar o reír la abre y cierra."""
    ok = [m for m in muestras if m and m.get('ok')]
    return len(ok) >= 3 and sum(1 for m in ok if m['boca'] >= 0.45 and m.get('sonrisa', 0) < 0.4) >= 3


def confirmar_ojos(muestras):
    """Ráfaga de 3 fotos en ~1,2 s: los 3 con los ojos cerrados = cierre largo (un parpadeo dura 0,1-0,4 s)."""
    ok = [ojos_cerrados(m) for m in muestras if m and m.get('ok')]
    return len(ok) >= 3 and all(x is True for x in ok)


def cuerpo_de(p, w=1.0, h=1.0):
    """Puntos de MediaPipe Pose (con .x .y .visibility) -> {'ok','brazos_arriba','mano_cara','mano_boca'}.
 brazos_arriba: las 2 muñecas sobre la nariz (estirarse). mano_cara: una muñeca a < 0,6 anchos de hombro de la
 barbilla. mano_boca: muñeca a < 0,35 de la boca."""
    try:
        vis = lambda q: getattr(q, 'visibility', 1.0) or 0.0
        nariz, bi, bd, hi, hd, mi, md = p[0], p[9], p[10], p[11], p[12], p[15], p[16]
        if min(vis(hi), vis(hd), vis(nariz)) < 0.5:
            return {'ok': False}
        ancho = math.hypot((hi.x - hd.x) * w, (hi.y - hd.y) * h)
        if ancho <= 1e-6:
            return {'ok': False}
        boca = ((bi.x + bd.x) / 2 * w, (bi.y + bd.y) / 2 * h)
        barbilla = (boca[0], boca[1] + 0.25 * ancho)
        manos = [m for m in (mi, md) if vis(m) >= 0.5]
        arriba = len(manos) == 2 and all(m.y < nariz.y - 0.05 for m in manos)
        cerca = lambda m, pto, f: math.hypot(m.x * w - pto[0], m.y * h - pto[1]) < f * ancho
        d = {'ok': True, 'brazos_arriba': bool(arriba),
             'mano_cara': bool(any(cerca(m, barbilla, 0.6) for m in manos)),
             'mano_boca': bool(any(cerca(m, boca, 0.35) for m in manos))}
        # 02-12 (estiramientos.py, _antes_estiramientos): números del tronco de arriba para ver estiramientos SENTADO
        # (alturas en "anchos de hombro" sobre la línea de hombros: + = más arriba que los hombros)
        try:
            cx, cy = (hi.x + hd.x) / 2 * w, (hi.y + hd.y) / 2 * h
            alto = lambda q: (cy - q.y * h) / ancho
            codos = [q for q in (p[13], p[14]) if vis(q) >= 0.5]
            d['inclina'] = round(math.degrees(math.atan2((hi.y - hd.y) * h, abs((hi.x - hd.x) * w) or 1e-6)), 1)
            d['nariz_x'] = round((nariz.x * w - cx) / ancho, 3)
            d['nariz_y'] = round(alto(nariz), 3)
            d['ancho'] = round(ancho / max(w, 1e-6), 4)
            d['mano_alta'] = round(max([alto(m) for m in manos] or [-1.0]), 3)
            d['codo_alto'] = round(max([alto(q) for q in codos] or [-1.0]), 3)
            # manos en la nuca: los 2 codos sobre los hombros y las muñecas escondidas o junto a la cabeza
            junto = all(abs(m.x - nariz.x) * w < 0.9 * ancho and alto(m) > 0.2 for m in manos)
            d['manos_nuca'] = bool(len(codos) == 2 and all(alto(q) > 0.05 for q in codos) and junto)
        except Exception:
            pass
        return d
    except Exception:
        return {'ok': False}


def imagen_tapada(media, desv):
    """'tapada' (tapa puesta: casi negro y parejo), 'oscura' (pieza a oscuras: hay ruido/variación) o ''.
 Medido el 02-12 con la C920 tapada: media 3,1 y desviación 1,5 (MSMF); 0,7 (DSHOW)."""
    if media < 12 and desv < 5:
        return 'tapada'
    if media < 35:
        return 'oscura'
    return ''


# ================================================================== cansancio
class Cansancio:
    """Ventana de `minutos`: cuenta bostezos y cierres largos de ojos (eventos confirmados por ráfaga) y el PERCLOS
 (fracción de fotos válidas con ojos cerrados; mínimo 60 fotos). puntos = bostezos + cierres + 2 si PERCLOS >=
 `perclos`. Aviso si puntos >= umbral y pasó `cada_s` del último."""

    def __init__(self, minutos=10, perclos=0.25):
        self.ventana_s = minutos * 60.0
        self.perclos_min = perclos
        self.fotos = deque()            # (t, cerrado)
        self.eventos = deque()          # (t, 'bostezo' | 'ojos')
        self.ultimo_aviso = -1e12

    def _podar(self, t):
        while self.fotos and t - self.fotos[0][0] > self.ventana_s:
            self.fotos.popleft()
        while self.eventos and t - self.eventos[0][0] > self.ventana_s:
            self.eventos.popleft()

    def muestra(self, t, d):
        x = ojos_cerrados(d)
        if x is not None:
            self.fotos.append((t, x))
        self._podar(t)

    def evento(self, t, tipo):
        self.eventos.append((t, tipo))
        self._podar(t)

    def estado(self, t):
        self._podar(t)
        n = len(self.fotos)
        cerr = sum(1 for _t, x in self.fotos if x)
        perclos = cerr / n if n else 0.0
        bost = sum(1 for _t, e in self.eventos if e == 'bostezo')
        ojos = sum(1 for _t, e in self.eventos if e == 'ojos')
        puntos = bost + ojos + (2 if n >= 60 and perclos >= self.perclos_min else 0)
        return {'fotos': n, 'perclos': round(perclos, 3), 'bostezos': bost, 'cierres': ojos, 'puntos': puntos}

    def toca(self, t, umbral, cada_s):
        e = self.estado(t)
        if e['puntos'] >= umbral and t - self.ultimo_aviso >= cada_s:
            self.ultimo_aviso = t
            self.eventos.clear()
            self.fotos.clear()
            return e
        return None

    def nivel(self, t):
        """Para "¿me veo cansado?": 'sin_datos' | 'bien' | 'algo' | 'cansado'."""
        e = self.estado(t)
        if e['fotos'] < 10 and not (e['bostezos'] or e['cierres']):
            return 'sin_datos', e
        if e['puntos'] >= 3:
            return 'cansado', e
        if e['puntos'] >= 1 or e['perclos'] >= 0.12:
            return 'algo', e
        return 'bien', e


# ================================================================== presencia (sentado / ausente / volvió)
class Presencia:
    """Con las fotos (cara o cuerpo = presente). Una pausa de >= `pausa_s` reinicia el "sentado". Si no llegan fotos
 (cámara en pausa o tapada) por más de `pausa_s`, no se sabe: no cuenta como ausencia ni como sentado."""

    def __init__(self, pausa_s=180, ausente_s=900):
        self.pausa_s, self.ausente_s = pausa_s, ausente_s
        self.ultima_foto = None
        self.ultima_vista = None
        self.sentado_desde = None
        self.ausente_desde = None
        self.ultimo_sentado = -1e12
        self.minutos = deque()          # minutos (int) en que te vio, últimas 6 h

    def muestra(self, t, presente):
        """-> segundos fuera si VOLVISTE tras >= ausente_s (si no, None)."""
        volvio = None
        if self.ultima_foto is not None and t - self.ultima_foto > self.pausa_s:
            self.sentado_desde = None   # hueco sin fotos: no sé qué pasó
            self.ausente_desde = None
            self.ultima_vista = None
        self.ultima_foto = t
        if presente:
            if self.ausente_desde is not None and self.ultima_vista is not None:
                fuera = t - self.ultima_vista
                if fuera >= self.ausente_s:
                    volvio = fuera
            if self.ultima_vista is None or t - self.ultima_vista >= self.pausa_s or self.sentado_desde is None:
                self.sentado_desde = t
            self.ultima_vista = t
            self.ausente_desde = None
            m = int(t // 60)
            if not self.minutos or self.minutos[-1] != m:
                self.minutos.append(m)
                while self.minutos and m - self.minutos[0] > 360:
                    self.minutos.popleft()
        else:
            if self.ultima_vista is not None and self.ausente_desde is None:
                self.ausente_desde = t
            if self.ultima_vista is not None and t - self.ultima_vista >= self.pausa_s:
                self.sentado_desde = None
        return volvio

    def presente(self, t, margen=60):
        return self.ultima_vista is not None and t - self.ultima_vista <= margen

    def sentado_s(self, t):
        if self.sentado_desde is None or not self.presente(t, self.pausa_s):
            return 0.0
        return t - self.sentado_desde

    def te_vio_entre(self, t0, t1):
        """¿Te vio la cámara en algún minuto entre t0 y t1? (para no decir "¡Volviste!" si solo no tocabas el mouse)."""
        a, b = int(t0 // 60), int(t1 // 60)
        return any(a <= m <= b for m in self.minutos)

    def toca_sentado(self, t, minutos, cada_s):
        s = self.sentado_s(t)
        if s >= minutos * 60 and t - self.ultimo_sentado >= cada_s:
            self.ultimo_sentado = t
            self.sentado_desde = t          # cuenta de nuevo (si se para, mejor)
            return s
        return None


# ================================================================== interacción (eventos sostenidos desde las fotos)
class Reacciones:
    """Convierte las fotos en eventos de interacción (cada uno con su propio enfriamiento):
 sonrisa: sonrisa >= 0,6 (o HSEmotion 'alegria' >= 0,6) en 2 fotos seguidas (~5 s);
 sorpresa: (HSEmotion 'sorpresa' >= 0,6, o cejas >= 0,45 + ojos muy abiertos >= 0,25) + boca abierta >= 0,2;
 dos_caras: 2 caras en 2 fotos seguidas;
 triste: HSEmotion 'tristeza' >= 0,6 en 3 fotos seguidas (+ "¿estás bien?");
 estirarse: brazos arriba (Pose) en 1 foto;
 mirada (experimental): cabeza derecha (< 8°) y ojos al centro (mirada < 0,15) en 6 fotos seguidas (~15 s);
 mano_cara (experimental): mano en la barbilla en >= 10 de las últimas 12 fotos de cuerpo (~1 min);
 tomar (experimental): mano en la boca con la cabeza hacia atrás (pitch >= 12°)."""
    ENFRIAR_S = {'sonrisa': 1800, 'sorpresa': 1200, 'dos_caras': 1800, 'triste': 2700, 'estirarse': 1800,
                 'mirada': 1800, 'mano_cara': 2700, 'tomar': 3600, 'saludo_mano': 120, 'pulgar_suelto': 300}

    def __init__(self):
        self.caras = deque(maxlen=8)
        self.cuerpos = deque(maxlen=12)
        self.ultimo = {}

    def _listo(self, k, t):
        return t - self.ultimo.get(k, -1e12) >= self.ENFRIAR_S.get(k, 600)

    def _marcar(self, k, t):
        self.ultimo[k] = t
        return k

    def cara(self, t, d, cfg=None):
        self.caras.append(d if d and d.get('ok') else {'ok': False, 'n': int((d or {}).get('n', 0))})
        u = list(self.caras)
        ok2 = len(u) >= 2 and all(x.get('ok') for x in u[-2:])
        emo = lambda x, nom, p: x.get('emo') == nom and float(x.get('emo_p', 0)) >= p
        if ok2 and all(x.get('n', 0) >= 2 for x in u[-2:]) and self._listo('dos_caras', t):
            return self._marcar('dos_caras', t)
        if not d or not d.get('ok'):
            return None
        # 02-12: HSEmotion 'sorpresa' >= 0,6 sola dio 2 falsos en ~30 caras neutras; + boca abierta >= 0,2 = 0 falsos
        if (emo(d, 'sorpresa', 0.6) or (d.get('cejas', 0) >= 0.45 and d.get('abiertos', 0) >= 0.25)) \
                and d.get('boca', 0) >= 0.2 and self._listo('sorpresa', t):
            return self._marcar('sorpresa', t)
        if ok2 and all(x.get('sonrisa', 0) >= 0.6 or emo(x, 'alegria', 0.6) for x in u[-2:]) and self._listo('sonrisa', t):
            return self._marcar('sonrisa', t)
        if len(u) >= 3 and all(x.get('ok') and emo(x, 'tristeza', 0.6) and not ojos_cerrados(x) for x in u[-3:]) and self._listo('triste', t):
            return self._marcar('triste', t)
        if c(cfg, 'camara_mirada') and len(u) >= 6 and all(
                x.get('ok') and abs(x.get('pitch', 0)) < 8 and abs(x.get('yaw', 0)) < 8 and x.get('mirada', 1) < 0.15
                for x in u[-6:]) and self._listo('mirada', t):
            return self._marcar('mirada', t)
        return None

    def cuerpo(self, t, d, cara_reciente=None, cfg=None):
        self.cuerpos.append(d if d and d.get('ok') else {'ok': False})
        if not d or not d.get('ok'):
            return None
        if d.get('brazos_arriba') and self._listo('estirarse', t):
            return self._marcar('estirarse', t)
        if c(cfg, 'camara_tomar') and d.get('mano_boca') and cara_reciente and cara_reciente.get('pitch', 0) >= 12 \
                and self._listo('tomar', t):
            return self._marcar('tomar', t)
        u = list(self.cuerpos)
        if c(cfg, 'camara_mano_cara') and len(u) >= 12 and sum(1 for x in u if x.get('mano_cara')) >= 10 \
                and self._listo('mano_cara', t):
            return self._marcar('mano_cara', t)
        return None


class Tope:
    """Mínimo entre comentarios espontáneos (`camara_interaccion_cada_min`, 4; 1 si estás haciendo gestos hace < 5 min)
 y máximo por día."""

    def __init__(self):
        self.ultimo = -1e12
        self.gesto_t = -1e12
        self.dia, self.n = '', 0
        self.dia_ev, self.por_ev = '', {}     # reacción -> (veces hoy, última hora)

    def gesto(self, t):
        self.gesto_t = t

    def puede(self, t, cfg=None):
        dia = time.strftime('%Y-%m-%d', time.localtime(t))
        if dia != self.dia:
            self.dia, self.n = dia, 0
        if self.n >= int(c(cfg, 'camara_interaccion_max_dia')):
            return False
        cada = float(c(cfg, 'camara_interaccion_gestos_min') if t - self.gesto_t < 300 else c(cfg, 'camara_interaccion_cada_min'))
        return t - self.ultimo >= cada * 60

    def marcar(self, t, ev=None):
        self.ultimo = t
        self.n += 1
        if ev:
            dia = time.strftime('%Y-%m-%d', time.localtime(t))
            if dia != self.dia_ev:
                self.dia_ev, self.por_ev = dia, {}
            n, _ = self.por_ev.get(ev, (0, 0.0))
            self.por_ev[ev] = (n + 1, t)

    def puede_ev(self, ev, t, cfg=None):
        """Habituación (02-12, "adaptive cooldown" de los companions de GitHub): la misma reacción se espacia cada vez
 más en el día: 1.ª libre, 2.ª tras `camara_repetir_min` (20), 3.ª tras 40, 4.ª tras 80..."""
        dia = time.strftime('%Y-%m-%d', time.localtime(t))
        if dia != self.dia_ev:
            self.dia_ev, self.por_ev = dia, {}
        n, ult = self.por_ev.get(ev, (0, 0.0))
        if not n:
            return True
        return t - ult >= float(c(cfg, 'camara_repetir_min')) * 60 * (2 ** (n - 1))


# ================================================================== frases (español: si el personaje habla japonés,
# Claudia las traduce como al resto de sus frases). Claves = iniciativa.estilo_de.
F = {
    'cansado': {
        'normal': ['Te veo cansado. ¿Y si descansas un ratito?', 'Andas bostezando harto. Tómate una pausa, ¿ya?'],
        'tsundere': ['¡Ya, te estás quedando dormido! N-no es que me importe, pero descansa.'],
        'yandere': ['Te ves cansadito... descansa, yo te cuido.'],
        'brujita': ['Te cayó el hechizo del sueño. ¡Ve a descansar antes de que te convierta en sapo!'],
        'sensei': ['Se nota el cansancio. Una pausa corta te va a ayudar a rendir más.'],
        'kuudere': ['...Te ves cansado. Descansa.'],
        'genki': ['¡Uy, mucho bostezo! ¡Recarguemos energía con una pausa!'],
        'mayordoma': ['Mi señor, se le ve fatigado. Le sugiero un descanso.'],
        'claude': ['Se te ve cansado. Una pausa corta te va a ayudar más que seguir así.'],
    },
    'cansado_noche': {
        'normal': ['Te veo cansado y ya es tarde. Anda a dormir, ¿ya?', 'Ya bostezas un montón... a la cama, porfa.'],
        'tsundere': ['¡Es tarde y te estás durmiendo! Anda a acostarte, baka.'],
        'yandere': ['Ya es tarde... vete a dormir, yo te espero aquí. Siempre.'],
        'brujita': ['¡Medianoche y con sueño! Hora de la poción de dormir: ¡a la cama!'],
        'sensei': ['Es tarde y se nota el cansancio. Dormir bien es parte de estudiar y trabajar bien.'],
        'kuudere': ['...Tarde. Duerme.'],
        'genki': ['¡Ya es tarde! Mañana seguimos con todo, ¡a dormir!'],
        'mayordoma': ['Mi señor, ya es tarde y se le ve cansado. Su cama lo espera.'],
        'claude': ['Ya es tarde y se te nota el sueño. Lo que queda puede esperar a mañana.'],
    },
    'sentado': {
        'normal': ['Llevas %s sentado. ¿Te paras un poquito, estiras y tomas agua?'],
        'tsundere': ['¡Llevas %s pegado a la silla! Párate un rato, ¿ya? No es por ti, es por la silla.'],
        'yandere': ['Llevas %s sin moverte... estírate un poquito, no quiero que te duela nada.'],
        'brujita': ['¡%s sentado! Te vas a convertir en silla. Párate y estírate.'],
        'sensei': ['Llevas %s sentado. Párate dos minutos, estira y toma agua.'],
        'kuudere': ['...%s sentado. Estírate. Agua.'],
        'genki': ['¡Llevas %s sentado! ¡Arriba, a estirarse y tomar agüita!'],
        'mayordoma': ['Mi señor, lleva %s sentado. Le recomiendo estirarse y beber agua.'],
        'claude': ['Llevas %s sentado. Pararte un par de minutos y tomar agua ayuda bastante.'],
    },
    'saludo': {
        'normal': ['¡Volviste!', '¡Hola de nuevo!'], 'tsundere': ['Ah, volviste. N-no te estaba esperando.'],
        'yandere': ['Volviste... te estaba mirando la silla todo el rato.'], 'kuudere': ['...Volviste.'],
        'genki': ['¡Volvisteee!'], 'mayordoma': ['Bienvenido de vuelta, mi señor.'], 'claude': ['Volviste.'],
        'claude': ['¡Volviste!'],
    },
    'saludo_almuerzo': {
        'normal': ['¡Volviste! ¿Qué tal el almuerzo?'], 'tsundere': ['Volviste. ¿Comiste bien, al menos?'],
        'genki': ['¡Volviste! ¿Estaba rico el almuerzo?'], 'claude': ['¡Volviste! ¿Almorzaste pan? Dime que sí.'],
    },
    'saludo_manana': {
        'normal': ['¡Buenos días! Qué bueno verte.'], 'tsundere': ['Buenos días... llegaste, por fin.'],
        'genki': ['¡Buenos díaaas!'], 'kuudere': ['...Buenos días.'], 'mayordoma': ['Buenos días, mi señor.'],
    },
    'reunion': {
        'normal': ['Tienes reunión en %d minutos. Arréglate un poquito y ordena el escritorio.'],
        'tsundere': ['¡Reunión en %d minutos! Arréglate ese pelo y ordena ese desastre de escritorio, ¿ya?'],
        'yandere': ['Reunión en %d minutos... arréglate, pero no te pongas tan lindo para ellos.'],
        'brujita': ['¡Reunión en %d minutos! Hechizo de orden: arréglate y despeja el escritorio.'],
        'sensei': ['Reunión en %d minutos: arréglate un poco y deja el escritorio despejado.'],
        'kuudere': ['...Reunión en %d minutos. Arréglate.'],
        'genki': ['¡Reunión en %d minutos! ¡Peinadito y escritorio ordenado!'],
        'mayordoma': ['Mi señor, su reunión es en %d minutos. Permítame sugerirle arreglarse y ordenar el escritorio.'],
        'claude': ['Tienes reunión en %d minutos. Buen momento para arreglarte y despejar el escritorio.'],
    },
    'tapa': {
        'normal': ['Oye, no te veo: la cámara está tapada.'], 'tsundere': ['¡Oye, tapaste la cámara! N-no es que quiera verte...'],
        'yandere': ['No te veo... ¿por qué me tapaste?'], 'kuudere': ['...No te veo.'], 'genki': ['¡Eh, todo negro! ¡No te veo!'],
        'mayordoma': ['Mi señor, la cámara está tapada: no lo veo.'], 'claude': ['No te veo, humano. ¿Me tapaste los ojos?'],
    },
    'destapada_ok': {
        'normal': ['¡Ahí sí te veo!'], 'tsundere': ['Ah, ahí sí te veo. No es que me alegre.'], 'yandere': ['Ahí estás... por fin te veo.'],
        'kuudere': ['...Te veo.'], 'genki': ['¡Ahí sí! ¡Hola!'], 'claude': ['¡Te veo! Hola, hola.'],
    },
    'destapada_no': {'normal': ['Mmm, todavía no te veo.'], 'tsundere': ['Mmm, todavía no te veo, ¿eh?'], 'kuudere': ['...Aún nada.']},
    'sonrisa': {
        'normal': ['¿De qué te ríes? Cuéntame.', 'Qué linda esa sonrisa.'], 'tsundere': ['¿Y tú de qué te ríes? ¡Cuéntame, po!'],
        'yandere': ['Sonríes... ¿por mí, cierto?'], 'kuudere': ['...Sonreíste.'], 'genki': ['¡Esa sonrisa! ¿Qué pasó?'],
        'claude': ['¡Te reíste! ¿Fue por mí?'],
    },
    'sorpresa': {
        'normal': ['¡Uy! ¿Qué pasó?'], 'tsundere': ['¿Q-qué? ¿Qué viste?'], 'kuudere': ['...¿Qué pasó?'], 'genki': ['¡Wow! ¿Qué pasó?'],
    },
    'dos_caras': {
        'normal': ['Eh... ¿hay alguien más ahí? Hola...', '¿Quién es? Me da un poquito de vergüenza.'],
        'tsundere': ['¿Y ese quién es? ¡Avisa antes que llegue gente!'], 'yandere': ['¿Quién es esa persona...?'],
        'kuudere': ['...¿Visitas?'], 'genki': ['¡Hola, hola! ¿Quién es?'], 'mayordoma': ['Bienvenido. ¿Es una visita, mi señor?'],
    },
    'triste': {'normal': ['Te veo medio decaído. ¿Estás bien?'], 'tsundere': ['Oye... ¿estás bien? Te ves medio bajoneado.'],
               'yandere': ['¿Estás triste? Yo estoy aquí, siempre.'], 'kuudere': ['...¿Estás bien?']},
    'estirarse': {'normal': ['¡Buena estirada!'], 'tsundere': ['Así me gusta, estírate.'], 'genki': ['¡Estiradita! ¡Bien!'],
                  'kuudere': ['...Bien.']},
    'mirada': {'normal': ['¿Qué me miras? Me da vergüenza.'], 'tsundere': ['¿¡Q-qué me miras tanto!?'],
               'yandere': ['Me miras... yo también te miro. Siempre.'], 'kuudere': ['...¿Qué?']},
    'mano_cara': {'normal': ['Te veo pensativo. ¿Estás bien?'], 'tsundere': ['¿Por qué esa cara? ¿Estás bien?'],
                  'kuudere': ['...¿Todo bien?']},
    'tomar': {'normal': ['¡Salud!'], 'genki': ['¡Salud! ¡Hidratación!'], 'kuudere': ['...Salud.']},
    'saludo_mano': {'normal': ['¡Hola!'], 'tsundere': ['H-hola...'], 'genki': ['¡Holaaa!'], 'kuudere': ['...Hola.']},
    'pulgar_suelto': {'normal': ['¡Eso!'], 'genki': ['¡Bien ahí!'], 'tsundere': ['Hmph, bien.']},
}
ANIM = {   # chibi: solo carpetas emociones/ y saludo/ (juegos_chibi.js)
    'sonrisa': 'anim|emociones/alegria_1:2.2', 'sorpresa': 'anim|emociones/sorpresa:2', 'dos_caras': 'anim|emociones/verguenza:2.6',
    'triste': 'anim|emociones/tristeza_1:2.2', 'mano_cara': 'anim|emociones/tristeza_1:2.2', 'estirarse': 'anim|emociones/emocionada:2*',
    'mirada': 'anim|emociones/verguenza:2.4', 'tomar': 'anim|emociones/alegria_2:2', 'tapa': 'anim|emociones/tristeza_2:2.2',
    'destapada_ok': 'anim|saludo/asoma_feliz:2.2', 'saludo_mano': 'anim|saludo/volviste_1:2', 'pulgar_suelto': 'anim|emociones/orgullosa:2',
    'cansado': 'anim|emociones/tristeza_2:2', 'cansado_noche': 'anim|saludo/saludo_noche:2.4', 'sentado': 'anim|emociones/emocionada:2',
}


_ULTIMAS = {}   # (tipo, estilo) -> últimas frases dichas (para no repetir la misma seguida)


def frase(tipo, estilo, azar=random):
    """Elige una frase evitando las últimas dichas de ese tipo (idea de "variedad" de los companions de GitHub:
 con 2+ opciones nunca repite la anterior; con 3+ tampoco la penúltima)."""
    t = F.get(tipo) or {}
    ops = t.get(estilo) or t.get('normal') or ['']
    k = (tipo, estilo)
    ult = _ULTIMAS.get(k, [])
    libres = [x for x in ops if x not in ult[-(len(ops) - 1):]] if len(ops) > 1 else ops
    x = azar.choice(libres or ops)
    _ULTIMAS[k] = (ult + [x])[-3:]
    return x


def duracion(s):
    m = int(s // 60)
    h, m = divmod(m, 60)
    if h and m >= 10:
        return '%d hora%s y %d minutos' % (h, '' if h == 1 else 's', m)
    if h:
        return 'una hora' if h == 1 else '%d horas' % h
    return '%d minutos' % m


# ================================================================== voz
def _norm(t):
    t = unicodedata.normalize('NFD', str(t or '').lower())
    t = ''.join(ch for ch in t if unicodedata.category(ch) != 'Mn')
    t = re.sub(r'[^a-z0-9 ]+', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


_CAMV = r'(?:la )?(?:camara|camarita)'
_FRASES_V = [
    ('me_veo_cansado', r'(?:me veo|me ves|estoy|parezco|tengo cara de|se me ve|me notas) (?:muy |medio |un poco )?'
                       r'(?:cansado|cansada|con sueno|sueno|agotado|agotada|trasnochado)'),
    ('cansancio_on', r'(?:vigilame|vigila|cuida|cuidame|revisa|mira) (?:el |mi )?(?:cansancio|sueno)|'
                     r'avisame (?:si|cuando) (?:me ves|estoy|me veo|tengo) (?:cansado|cansada|con sueno|sueno)'),
    ('cansancio_off', r'(?:deja de|ya no|no) (?:vigilar|vigiles|mirar|mires|revisar|revises) (?:el |mi )?(?:cansancio|sueno)|'
                      r'no me avises (?:si|cuando) (?:me ves|estoy|me veo|tengo) (?:cansado|cansada|con sueno|sueno)'),
    ('vigilar_off', r'(?:deja de|ya no|no) (?:vigilarme|me vigiles|espiarme|me espies)'),
    ('vida_on', r'(?:enciende|prende|activa|vuelve a (?:usar|prender|encender)|puedes usar) ' + _CAMV + r'|'
                r'(?:vuelve a mirarme|ya puedes mirarme|vigilame con ' + _CAMV + r')'),
    ('tapa_off', r'no quiero (?:tener )?(?:la )?camara|dejala tapada|(?:la )?camara (?:la )?dejo tapada|'
                 r'no me (?:recuerdes|avises|digas|hables) (?:de |lo de |que esta tapada )?' + _CAMV + r'(?: tapada)?|'
                 r'(?:la )?tape (?:la camara )?a proposito|no quiero que me veas'),
    ('tapa_on', r'avisame (?:si|cuando) ' + _CAMV + r' (?:esta )?tapada|recuerdame (?:si|cuando) ' + _CAMV + r' (?:esta )?tapada'),
    ('destapada', r'(?:' + _CAMV + r' )?ya (?:esta )?(?:activada|destapada|abierta)(?: ' + _CAMV + r')?|'
                  r'(?:ya )?(?:destape|abri|active) ' + _CAMV + r'|(?:ya )?te destape|(?:ya )?(?:puedes )?(?:verme|mirarme)|'
                  r'(?:ahora|ya) (?:me ves|me puedes ver)'),
    ('sentado_on', r'avisame (?:si|cuando) llevo mucho (?:rato )?sentado|vigila cuanto (?:rato )?llevo sentado'),
    ('sentado_off', r'no me avises (?:si|cuando|de) (?:llevo mucho (?:rato )?sentado|estar sentado)'),
    ('interaccion_on', r'reacciona a lo que ves|(?:comenta|comentame) lo que ves|interactua (?:conmigo )?(?:con|por) ' + _CAMV),
    ('interaccion_off', r'no (?:comentes|reacciones a) lo que ves|deja de (?:comentar|reaccionar a) lo que ves'),
]
_FRASES_V = [(k, re.compile(r'^(?:' + p + r')$')) for k, p in _FRASES_V]


def entender(t):
    """'me_veo_cansado' | 'cansancio_on' | 'cansancio_off' | 'vigilar_off' | 'vida_on' | 'tapa_off' | 'tapa_on' |
 'destapada' | 'sentado_on' | 'sentado_off' | 'interaccion_on' | 'interaccion_off' | None"""
    n = _norm(t)
    n = re.sub(r'^(?:oye |hey |ya )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'^(?:oye|ah|bueno|mira|por favor|porfa)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa|ahora|ya|po|oye)$', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa)$', '', n)
    if not n or len(n.split()) > 12:
        return None
    for k, rx in _FRASES_V:
        if rx.match(n):
            return k
    return None


TXT = {
    'cansancio_on': 'Listo, te vigilo el cansancio con la cámara. Todo queda en el PC: no guardo ni envío fotos.',
    'cansancio_off': 'Ya, no te vigilo más el cansancio.',
    'vida_on': 'Listo, vuelvo a mirarte con la cámara (cansancio, rato sentado, saludo y lo que vea). No guardo ni envío fotos.',
    'tapa_off': 'Ya, no te la vuelvo a pedir. Si algún día quieres que te avise, di "avísame si la cámara está tapada".',
    'tapa_on': 'Listo, si la cámara está tapada te aviso una vez.',
    'sentado_on': 'Listo, te aviso si llevas mucho rato sentado.',
    'sentado_off': 'Ya, no te aviso más de estar sentado.',
    'interaccion_on': 'Listo, voy a reaccionar a lo que vea por la cámara. No guardo ni envío fotos.',
    'interaccion_off': 'Ya, no comento más lo que veo.',
    'sin_camara': 'Ahora no estoy mirando por la cámara (%s).',
    'sin_datos': 'Todavía no te he visto lo suficiente para saberlo.',
    'bien': 'No, te veo bien despierto.',
    'algo': 'Un poquito: te vi %s.',
    'cansado': 'Sí, te veo cansado: %s. ¿Y si descansas un rato?',
}


def detalle_cansancio(e):
    partes = []
    if e.get('bostezos'):
        partes.append('%d bostezo%s' % (e['bostezos'], '' if e['bostezos'] == 1 else 's'))
    if e.get('cierres'):
        partes.append('los ojos cerrados %d vez%s' % (e['cierres'], '' if e['cierres'] == 1 else 'es'))
    if e.get('perclos', 0) >= 0.12:
        partes.append('los ojos medio cerrados un %d %% del rato' % round(e['perclos'] * 100))
    if not partes:
        return 'nada raro'
    return ', '.join(partes[:-1]) + (' y ' if len(partes) > 1 else '') + partes[-1] + ' en los últimos 10 minutos'


# ================================================================== 02-12 (2.º pedido): escena y bebidas
class Escena:
    """Lo que Claude ya vio y comentó MIENTRAS sigues sentado. Se reinicia cuando la cámara VE que te fuiste
 >= `ausencia_s` (3 min) y vuelves; un hueco sin fotos (cámara en pausa o tapada) no la reinicia.
 Nada se comenta dos veces en la misma escena (la misma taza, la misma visita, el mismo cansancio...)."""

    def __init__(self, ausencia_s=180):
        self.ausencia_s = ausencia_s
        self.n = 0
        self.inicio = None
        self.ausente_desde = None
        self.hechos = set()
        self.bebidas = []           # [(x, y)] confirmadas en esta escena
        self.cand = []              # [(t, x, y)] vistas 1 vez (se confirman con una 2.ª vista cerca)

    def _nueva(self, t):
        self.n += 1
        self.inicio, self.hechos, self.bebidas, self.cand = t, set(), [], []

    def muestra(self, t, presente):
        """-> True si empezó una escena nueva."""
        if presente:
            nueva = self.inicio is None or (self.ausente_desde is not None and t - self.ausente_desde >= self.ausencia_s)
            self.ausente_desde = None
            if nueva:
                self._nueva(t)
            return nueva
        if self.inicio is not None and self.ausente_desde is None:
            self.ausente_desde = t
        return False

    def ya(self, k):
        return k in self.hechos

    def marcar(self, k):
        """True si es la primera vez en esta escena (y la deja anotada)."""
        if k in self.hechos:
            return False
        self.hechos.add(k)
        return True

    def objetos(self, t, puntos, cerca=0.15):
        """puntos = [(x, y)] de bebidas (0..1) en esta foto. -> cuántas bebidas NUEVAS se confirmaron (vistas 2 veces
 seguidas, a < `cerca` de la vez anterior, y lejos de las que ya estaban en la escena)."""
        nuevas = 0
        d = lambda a, b: math.hypot(a[0] - b[0], a[1] - b[1])
        cand2 = []
        for p in puntos:
            if any(d(p, b) < cerca for b in self.bebidas):
                self.bebidas = [p if d(p, b) < cerca else b for b in self.bebidas]   # se movió un poco: la sigue
                continue
            if any(d(p, (x, y)) < cerca and t - tc <= 40 for tc, x, y in self.cand):
                self.bebidas.append(p)
                nuevas += 1
            else:
                cand2.append((t, p[0], p[1]))
        self.cand = cand2
        return nuevas


BEBIDAS = (   # (tipo, palabras): el usuario manda (COCO no distingue una lata de una taza)
    ('energetica', r'energeticas?|monster|red ?bull|redbull|rockstar|burn|score|bebida energetica|energizante'),
    ('cafe', r'cafes?|cafecito|cortado|capuccino|cappuccino|latte|expreso|espresso|nescafe|americano'),
    ('agua', r'agua|aguita|agua mineral'),
    ('te', r'(?:un|una taza de|taza de|tacita de) te|tecito|te (?:verde|negro|rojo|helado)|mate|infusion|agua de hierbas'),
    ('bebida', r'bebida|coca(?: cola)?|cola|pepsi|sprite|fanta|gaseosa|jugo|juguito|bebestible'),
    ('leche', r'leche|chocolate|cola cao|milo'),
)
NOMBRE_BEBIDA = {'energetica': 'energética', 'cafe': 'café', 'agua': 'agua', 'te': 'té', 'bebida': 'bebida',
                 'leche': 'leche', 'otra': 'otra cosa'}


def tipo_bebida(t):
    """'café', 'una monster', 'red bull'... -> 'cafe' | 'energetica' | 'agua' | 'te' | 'bebida' | 'leche' | None."""
    n = _norm(t)
    if n in ('te', 'un te'):                 # "té" suelto (como respuesta); "te" dentro de una frase es pronombre
        return 'te'
    for k, rx in BEBIDAS:
        if re.search(r'\b(?:' + rx + r')\b', n):
            return k
    return None


def leer_bebidas(ruta):
    import json
    try:
        with open(ruta, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def anotar_bebida(ruta, tipo, ahora=None, dicho=''):
    """Suma una bebida al registro del día (memoria\\bebidas_dia.json; guarda 7 días). -> lista de hoy."""
    ahora = ahora or time.time()
    d = leer_bebidas(ruta)
    hoy = time.strftime('%Y-%m-%d', time.localtime(ahora))
    d.setdefault(hoy, []).append({'hora': time.strftime('%H:%M', time.localtime(ahora)), 'tipo': tipo,
                                  'dicho': str(dicho)[:60]})
    for k in sorted(d)[:-7]:
        d.pop(k, None)
    import os
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    try:
        import archivo_seguro
        archivo_seguro.escribir_json(ruta, d)
    except ImportError:
        import json
        with open(ruta + '.tmp', 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(ruta + '.tmp', ruta)
    return d[hoy]


def de_hoy(ruta, ahora=None):
    return leer_bebidas(ruta).get(time.strftime('%Y-%m-%d', time.localtime(ahora or time.time())), [])


def toca_reto(lista):
    """Tras anotar la última: café + energética el mismo día, o 2+ energéticas -> reto (una vez por cada bebida extra:
 solo se evalúa cuando la última es café o energética)."""
    if not lista or lista[-1]['tipo'] not in ('cafe', 'energetica'):
        return False
    c = sum(1 for x in lista if x['tipo'] == 'cafe')
    e = sum(1 for x in lista if x['tipo'] == 'energetica')
    return (c >= 1 and e >= 1) or e >= 2


def cuantas_texto(lista):
    """"2 cafés y 1 energética" (para el reto)."""
    c = sum(1 for x in lista if x['tipo'] == 'cafe')
    e = sum(1 for x in lista if x['tipo'] == 'energetica')
    partes = []
    if c:
        partes.append('%d café%s' % (c, '' if c == 1 else 's'))
    if e:
        partes.append('%d energética%s' % (e, '' if e == 1 else 's'))
    return ' y '.join(partes)


def resumen_bebidas(lista):
    if not lista:
        return 'Hoy no tengo anotado nada de lo que has tomado.'
    cuenta = {}
    for x in lista:
        cuenta[x['tipo']] = cuenta.get(x['tipo'], 0) + 1
    partes = []
    for k, n in sorted(cuenta.items(), key=lambda kv: -kv[1]):
        if k == 'cafe':
            partes.append('%d café%s' % (n, '' if n == 1 else 's'))
        elif k == 'te':
            partes.append('%d té%s' % (n, '' if n == 1 else 's'))
        elif k == 'energetica':
            partes.append('%d energética%s' % (n, '' if n == 1 else 's'))
        elif k == 'agua':
            partes.append('agua %d vez%s' % (n, '' if n == 1 else 'es'))
        else:
            partes.append('%s (%d)' % (NOMBRE_BEBIDA.get(k, k), n))
    return 'Hoy llevas: %s.' % (', '.join(partes[:-1]) + (' y ' if len(partes) > 1 else '') + partes[-1])


F.update({
    'pregunta_bebida': {
        'normal': ['¿Qué estás tomando?', 'Oye, ¿qué traes ahí para tomar?'],
        'tsundere': ['¿Y eso qué es? ¿Qué estás tomando? N-no es que me importe.'],
        'yandere': ['¿Qué estás tomando...? Quiero saber todo lo que tomas.'],
        'brujita': ['¿Qué poción traes ahí?'], 'sensei': ['¿Qué estás tomando? Cuéntame.'],
        'kuudere': ['...¿Qué tomas?'], 'genki': ['¡Uy! ¿Qué estás tomando?'],
        'mayordoma': ['Mi señor, ¿qué está bebiendo?'], 'claude': ['¿Qué elixir bebes, humano?'],
    },
    'bebida_ok': {'normal': ['Anotado: %s.'], 'tsundere': ['Hmph, %s. Anotado.'], 'kuudere': ['...%s. Anotado.'],
                  'genki': ['¡%s! ¡Anotado!'], 'mayordoma': ['Anotado, mi señor: %s.']},
    'reto': {
        'normal': ['Oye, ya van %s hoy. Es mucha cafeína junta, ¿ya? Mejor un poco de agua.'],
        'tsundere': ['¿¡Otra más!? Ya van %s hoy. ¡Baka, te vas a quedar sin dormir! ...Toma agua.'],
        'yandere': ['Ya van %s hoy... no quiero que nada te haga daño. Ni siquiera la cafeína.'],
        'brujita': ['¡%s hoy! Esa poción de cafeína ya es demasiado fuerte.'],
        'sensei': ['Ya llevas %s hoy. Café y energética juntos no es buena idea: cambia a agua.'],
        'kuudere': ['...%s hoy. Demasiado. Agua.'],
        'genki': ['¡Ya van %s! ¡Mucha energía artificial! Pásate al agüita.'],
        'mayordoma': ['Mi señor, ya lleva %s hoy. Con todo respeto: es demasiado.'],
        'claude': ['Ya van %s hoy. Café y energética juntos es mucha cafeína: mejor agua.'],
    },
    'agua_bien': {'normal': ['¡Bien, agüita! Así me gusta.'], 'tsundere': ['Agua... bien. Por fin algo sano.'],
                  'genki': ['¡Agüita! ¡Bien ahí!'], 'kuudere': ['...Agua. Bien.'],
                  'claude': ['Excelente elección, Claude-sama.']},
})
ANIM.update({'pregunta_bebida': 'anim|emociones/sorpresa:2', 'reto': 'anim|emociones/enojo:2.4',
             'agua_bien': 'anim|emociones/alegria_1:2'})

_FRASES_B = [
    ('cuantas_bebidas', r'(?:cuantos|cuantas) (?:cafes|tazas(?: de cafe)?|energeticas|monster|tes|bebidas|vasos de agua) '
                        r'(?:llevo|me he tomado|he tomado|tome)(?: hoy)?|que (?:he tomado|me he tomado|tome) hoy|'
                        r'que llevo tomado hoy'),
    ('bebida_dicha', r'(?:me traje|me servi|me prepare|me hice|estoy tomando|me estoy tomando|traje|voy a tomar|'
                     r'me voy a tomar) (?:un |una |mi |el |la |otro |otra )?(?:tacita de |taza de |vaso de |lata de |'
                     r'botella de )?[a-z ]{2,30}'),
]
_FRASES_B = [(k, re.compile(r'^(?:' + p + r')$')) for k, p in _FRASES_B]


def entender_bebida(t):
    """'cuantas_bebidas' | ('bebida_dicha', tipo) | None. "Me traje un café" / "¿cuántos cafés llevo?"."""
    n = _norm(t)
    n = re.sub(r'^(?:oye |hey )?(?:claude|claudia)\s+', '', n)
    n = re.sub(r'\s+(?:claude|por favor|porfa|po)$', '', n)
    if not n or len(n.split()) > 10:
        return None
    for k, rx in _FRASES_B:
        if rx.match(n):
            if k == 'bebida_dicha':
                tb = tipo_bebida(n)
                return ('bebida_dicha', tb) if tb else None
            return k
    return None


# ------------------------------------------------------------------ 04-12: ¿el juego es PESADO para la cámara?
def es_juego_pesado(nombre, lista):
    """¿`nombre` (juego o .exe, con o sin ".exe") está en `lista`? Sin mayúsculas; "*" = todos."""
    nom = (nombre or '').strip().lower()
    if nom.endswith('.exe'):
        nom = nom[:-4]
    if isinstance(lista, str):
        lista = [lista]
    claves = set()
    for p in lista or []:
        p = str(p).strip().lower()
        if p:
            claves.add(p[:-4] if p.endswith('.exe') else p)
    return bool(nom) and ('*' in claves or nom in claves)


class CargaJuego:
    """04-12 (pedido: "si no es muy pesado el juego, que no la apague"). Decide si, jugando, la cámara se suelta.

 Medido: la cámara viva gasta 1,6-3,9 % de UN núcleo (claudia.log "Cámara: uso", 02/04-12) = 0,3-0,7 % del
 procesador entero (i5-9400, 6 núcleos), 140-300 MB de RAM y CERO tarjeta de video (MediaPipe y OpenCV en el
 procesador). Con TFT el PC anda en 55-90 % de procesador y 21-36 % de gráfica (informes, carpeta
 "PC y casa", lag_mouse_20261127.md): liviano. Pesado = en la lista (`camara_juegos_pesados` o el `pesado` del modo juego) o
 MEDIDO: promedio de `camara_juego_medir_s` con el procesador >= `camara_juego_cpu_max` o la gráfica >=
 `camara_juego_gpu_max`. Si fue pesado por medida, vuelve a liviano tras `camara_juego_vuelve_min` con los dos
 promedios 15 puntos por debajo (sin ir y venir). La VRAM no cuenta: la cámara no usa memoria de video.
 Sin datos suficientes (recién empezó el juego) = liviano: la cámara sigue (cuesta casi nada)."""

    MARGEN = 15.0

    def __init__(self):
        self.reiniciar()

    def reiniciar(self):
        self.muestras = deque()          # (t, cpu %, gpu % o None)
        self.pesado_medido = False
        self.bajo_desde = None
        self.desde = None                # cuándo empezó a medir este juego

    def agregar(self, ahora, cpu, gpu, ventana_s):
        if self.desde is None:
            self.desde = ahora
        self.muestras.append((ahora, cpu, gpu))
        while self.muestras and self.muestras[0][0] < ahora - float(ventana_s):
            self.muestras.popleft()

    def promedios(self):
        cpus = [m[1] for m in self.muestras if m[1] is not None]
        gpus = [m[2] for m in self.muestras if m[2] is not None]
        return (sum(cpus) / len(cpus) if cpus else None, sum(gpus) / len(gpus) if gpus else None)

    def evaluar(self, ahora, cfg, en_lista=False):
        """(pesado, motivo). cfg = función o dict (con DEFECTOS). No mide: usa las muestras guardadas."""
        modo = str(c(cfg, 'camara_juego_pausa') or 'pesado').strip().lower()
        if modo == 'siempre':
            return True, 'siempre la suelto jugando (camara_juego_pausa)'
        if modo == 'nunca':
            return False, 'nunca la suelto jugando (camara_juego_pausa)'
        if en_lista:
            return True, 'juego pesado de la lista'
        cpu, gpu = self.promedios()
        cmax, gmax = float(c(cfg, 'camara_juego_cpu_max')), float(c(cfg, 'camara_juego_gpu_max'))
        ventana = float(c(cfg, 'camara_juego_medir_s'))
        txt = 'procesador %s, gráfica %s' % ('%.0f %%' % cpu if cpu is not None else '?',
                                              '%.0f %%' % gpu if gpu is not None else '?')
        lleno = self.desde is not None and ahora - self.desde >= ventana * 0.9 and len(self.muestras) >= 3
        if not lleno:
            return self.pesado_medido, 'midiendo (%s)' % txt
        alto = (cpu is not None and cpu >= cmax) or (gpu is not None and gpu >= gmax)
        if alto:
            self.pesado_medido, self.bajo_desde = True, None
            return True, 'juego pesado: %s' % txt
        if self.pesado_medido:
            bajo = ((cpu is None or cpu < cmax - self.MARGEN) and (gpu is None or gpu < gmax - self.MARGEN))
            if not bajo:
                self.bajo_desde = None
                return True, 'sigue pesado: %s' % txt
            if self.bajo_desde is None:
                self.bajo_desde = ahora
            if ahora - self.bajo_desde < float(c(cfg, 'camara_juego_vuelve_min')) * 60:
                return True, 'bajando: %s' % txt
            self.pesado_medido, self.bajo_desde = False, None
        return False, 'juego liviano: %s' % txt
