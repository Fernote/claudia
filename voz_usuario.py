"""Reconocer solo la voz del usuario (verificación de hablante) · PROTOTIPO APAGADO (28-10).

Idea: el usuario graba ~30 s de su voz UNA vez -> se guarda una "huella" (vector de números) en
memoria\\voz_usuario.npz. Después, cada frase que trae "Claude" se compara con esa huella (parecido coseno, -1..1):
si se parece poco (otra persona, la tele, un video), Claudia la ignora.

Motor: sherpa-onnx (pip, Apache 2.0, trae su propio onnxruntime, ~28 MB) con el modelo ERes2Net de 3D-Speaker
entrenado en VoxCeleb (modelos\\voz_usuario\\3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx, 26 MB, Apache 2.0).
Solo procesador (CPU), 1 hilo: ~130 ms por trozo de 3 s. No usa la tarjeta de video.
Alternativa medida igual de buena y más rápida (~45 ms): nemo_en_titanet_small.onnx (40 MB, NVIDIA NeMo,
CC BY 4.0), con "solo_mi_voz_modelo". OJO: CAM++ y WeSpeaker ResNet34 de sherpa-onnx salieron MALOS con voces en
español (otra persona daba 0,5-0,75 de parecido): no usarlos. Medición: pruebas\\prueba_voz_usuario.py (28-10).

29-10 (LEEME "SOLO MI VOZ (29-10)"): Claudia ya lo usa. Inscripción PASIVA (clase Pasivo): cada orden bien entendida
dicha con "Claude" (o respuesta a una pregunta), sin Claude hablando/cantando ni música sonando, se guarda como muestra
en memoria\\voz_usuario_muestras\\ (solo la voz, float16, máx. 40, ≥ 1 s). Con ≥ 30 s de voz arma la huella sola
(descarta muestras que no se parecen al resto) y la renueva cada ~10 muestras nuevas (máx. 1 vez cada 12 h).
"graba mi voz" (manual, 30 s) sigue sirviendo y su huella no se reemplaza sola. Las muestras nunca salen del PC.

Config (config.json; si faltan, valen estos):
 "solo_mi_voz": "anotar" -> mide y anota "Mi voz: parecido 0,62 (aceptaría)" en
 claudia.log, no ignora a nadie. true/"si" = ignora voces < umbral. false = nada.
 "solo_mi_voz_aprender": false de fabrica; true -> juntar muestras y armar/renovar la huella sola (false = no guarda audio)
 "solo_mi_voz_umbral": 0.45 -> parecido mínimo para aceptar la frase (calibrar con la voz real)
 "solo_mi_voz_min_s": 0.8 -> frases con menos voz que esto no se juzgan (se aceptan: muy poca info)
 "solo_mi_voz_modelo": "" -> nombre del .onnx en modelos\\voz_usuario ("" = ERes2Net)

Uso por consola (para probar; no usa el micrófono salvo "grabar"):
 venv\\Scripts\\python.exe voz_usuario.py grabar [30] (micrófono predeterminado de Windows, 30 s)
 venv\\Scripts\\python.exe voz_usuario.py inscribir <audio1> [audio2 ...] (wav/mp3, total ~30 s)
 venv\\Scripts\\python.exe voz_usuario.py comparar <audio>
 venv\\Scripts\\python.exe voz_usuario.py estado
"""
import glob
import json
import os
import queue
import sys
import threading
import time

import numpy as np

BASE = os.path.dirname(os.path.abspath(__file__))
CARPETA_MODELOS = os.path.join(BASE, 'modelos', 'voz_usuario')
MODELO_DEFECTO = '3dspeaker_speech_eres2net_sv_en_voxceleb_16k.onnx'
PERFIL = os.path.join(BASE, 'memoria', 'voz_usuario.npz')
RATE = 16000
TROZO_S = 3.0          # la huella se arma con trozos de ~3 s (lo que dura una orden típica)
CARPETA_MUESTRAS = os.path.join(BASE, 'memoria', 'voz_usuario_muestras')   # audio del usuario: NUNCA sale del PC
MUESTRAS_MAX = 40
MUESTRA_MIN_S = 1.0    # muestras con menos voz que esto no se guardan
MUESTRA_MAX_S = 10.0   # de cada frase se guarda como mucho esto (un dictado largo no llena todo)
INSCRIBIR_MIN_S = 30.0
RENOVAR_CADA = 10      # muestras nuevas para renovar una huella armada sola
RENOVAR_HORAS = 12.0
JUZGAR_MAX_S = 6.0     # para decidir "¿es tu voz?" basta con los primeros 6 s de voz (~150-250 ms de CPU)


def _cfg():
    try:
        with open(os.path.join(BASE, 'config.json'), encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def leer_audio(ruta):
    """Cualquier wav/mp3 -> float32 mono 16 kHz (PyAV, que ya viene con faster-whisper; su decode_audio no
 sirve con av 19: pide un argumento que ya no existe)."""
    import av
    partes = []
    with av.open(ruta) as cont:
        rs = av.AudioResampler(format='s16', layout='mono', rate=RATE)
        for marco in cont.decode(audio=0):
            for m in rs.resample(marco):
                partes.append(m.to_ndarray().reshape(-1))
        for m in rs.resample(None):
            partes.append(m.to_ndarray().reshape(-1))
    return (np.concatenate(partes).astype(np.float32) / 32768.0) if partes else np.zeros(0, np.float32)


def recortar_silencios(audio, trozo=480, umbral_db=-45.0):
    """Quita los tramos casi mudos (por energía; sin VAD, para no depender de Claudia)."""
    n = len(audio) // trozo
    if n == 0:
        return audio
    x = audio[:n * trozo].reshape(n, trozo)
    db = 20 * np.log10(np.sqrt(np.mean(x ** 2, axis=1)) + 1e-9)
    vivo = db > max(umbral_db, db.max() - 40)
    return x[vivo].reshape(-1) if vivo.any() else audio


class Verificador:
    def __init__(self, modelo=None, hilos=1):
        import sherpa_onnx
        nombre = modelo or _cfg().get('solo_mi_voz_modelo') or MODELO_DEFECTO
        ruta = nombre if os.path.isabs(nombre) else os.path.join(CARPETA_MODELOS, nombre)
        cfg = sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=ruta, num_threads=int(hilos), provider='cpu',
                                                          debug=False)
        if not cfg.validate():
            raise RuntimeError('modelo de voz no válido: %s' % ruta)
        self.ext = sherpa_onnx.SpeakerEmbeddingExtractor(cfg)
        self.modelo = os.path.basename(ruta)
        self.lock = threading.Lock()
        self.perfil = None
        self.cargar()

    # ---------------------------------------------------------------- huellas
    def huella(self, audio):
        """Vector normalizado (largo 1) de un audio float32 16 kHz."""
        if audio.dtype != np.float32:
            audio = audio.astype(np.float32) / (32768.0 if audio.dtype == np.int16 else 1.0)
        with self.lock:
            s = self.ext.create_stream()
            s.accept_waveform(RATE, audio)
            s.input_finished()
            v = np.asarray(self.ext.compute(s), dtype=np.float32)
        return v / (np.linalg.norm(v) + 1e-9)

    def inscribir(self, audios, guardar=True, extra=None):
        """Arma la huella del usuario con ~30 s de su voz (uno o varios audios). Devuelve un resumen.
 `extra` (dict) se suma al resumen guardado (p. ej. {'origen': 'pasiva', 'muestras': 25})."""
        if isinstance(audios, np.ndarray):
            audios = [audios]
        voz = np.concatenate([recortar_silencios(a) for a in audios])
        largo = int(TROZO_S * RATE)
        trozos = [voz[i:i + largo] for i in range(0, len(voz) - largo // 2, largo)]
        if len(trozos) < 3:
            raise ValueError('muy poca voz (%.1f s): hacen falta ~15-30 s' % (len(voz) / RATE))
        vs = np.stack([self.huella(t) for t in trozos])
        media = vs.mean(axis=0)
        media /= np.linalg.norm(media) + 1e-9
        propios = vs @ media                       # cuánto se parece cada trozo a la huella (dispersión propia)
        self.perfil = media
        info = {'segundos_voz': round(len(voz) / RATE, 1), 'trozos': len(trozos), 'modelo': self.modelo,
                'parecido_propio_min': round(float(propios.min()), 3),
                'parecido_propio_medio': round(float(propios.mean()), 3), 'fecha': time.strftime('%Y-%m-%d %H:%M'),
                't': time.time()}
        info.update(extra or {})
        if guardar:
            os.makedirs(os.path.dirname(PERFIL), exist_ok=True)
            np.savez(PERFIL, huella=media, info=json.dumps(info))
        return info

    def cargar(self):
        try:
            d = np.load(PERFIL)
            info = json.loads(str(d['info']))
            if info.get('modelo') == self.modelo:
                self.perfil = d['huella'].astype(np.float32)
        except Exception:
            self.perfil = None
        return self.perfil is not None

    # ---------------------------------------------------------------- decisión
    def parecido(self, audio):
        if self.perfil is None:
            return None
        return float(self.huella(audio) @ self.perfil)

    def es_usuario(self, audio, umbral=None):
        """(sí/no, parecido, motivo). Sin huella o con muy poca voz -> se acepta (no bloquear al dueño)."""
        cfg = _cfg()
        if self.perfil is None:
            return True, None, 'sin huella'
        voz = recortar_silencios(audio if audio.dtype == np.float32 else audio.astype(np.float32) / 32768.0)
        if len(voz) / RATE < float(cfg.get('solo_mi_voz_min_s', 0.8)):
            return True, None, 'muy corta'
        p = self.parecido(voz)
        u = float(umbral if umbral is not None else cfg.get('solo_mi_voz_umbral', 0.45))
        return p >= u, p, ('ok' if p >= u else 'otra voz')


_VERIFICADOR = None


def verificador():
    """Uno solo por proceso, cargado la primera vez que se pide (~0,3 s)."""
    global _VERIFICADOR
    if _VERIFICADOR is None:
        _VERIFICADOR = Verificador()
    return _VERIFICADOR


def modo():
    """'no' (false, de fábrica), 'anotar' (mide y lo deja en el registro, pero no ignora a nadie) o 'si' (true).
 Sin la clave en config.json vale 'no'."""
    v = _cfg().get('solo_mi_voz', False)
    if isinstance(v, str):
        return 'anotar' if v.strip().lower() == 'anotar' else ('si' if v.strip().lower() in ('si', 'sí', 'true') else 'no')
    return 'si' if v else 'no'


def activo():
    return modo() != 'no'


def aceptar_frase(audio, anotar=None):
    """Gancho para Claudia: True si hay que atender la frase. Apagado (o con cualquier error) = True siempre.
 `anotar(texto)`: función para el registro (p. ej. log de claudia.py) con el parecido medido."""
    m = modo()
    if m == 'no':
        return True
    try:
        ok, p, motivo = verificador().es_usuario(audio)
    except Exception as e:
        if anotar:
            anotar('Solo mi voz: no pude revisar (%s)' % str(e)[:80])
        return True
    if anotar and p is not None:
        anotar('Solo mi voz: parecido %.2f (%s%s)' % (p, motivo, ', solo anotado' if m == 'anotar' and not ok else ''))
    return ok or m == 'anotar'


# ----------------------------------------------------------------- inscripción pasiva (29-10)
def aprender_activo():
    return bool(_cfg().get('solo_mi_voz_aprender', False))


def a_float(audio):
    audio = np.asarray(audio)
    if audio.dtype == np.int16:
        return audio.astype(np.float32) / 32768.0
    return audio.astype(np.float32, copy=False)


def info_perfil():
    """Resumen de la huella guardada (dict) o None. Sin 'origen' = la grabó el usuario ("graba mi voz")."""
    try:
        with np.load(PERFIL) as d:
            return json.loads(str(d['info']))
    except Exception:
        return None


def listar_muestras(carpeta=None):
    return sorted(glob.glob(os.path.join(carpeta or CARPETA_MUESTRAS, '*.npy')))


def cargar_muestras(carpeta=None):
    out = []
    for r in listar_muestras(carpeta):
        try:
            out.append(np.load(r).astype(np.float32))
        except Exception:
            pass
    return out


def segundos_muestras(carpeta=None):
    return sum(len(a) for a in cargar_muestras(carpeta)) / RATE


def guardar_muestra(audio, carpeta=None, maximo=MUESTRAS_MAX):
    """Guarda SOLO la voz (sin silencios, máx. MUESTRA_MAX_S) de una frase. Devuelve los segundos guardados
 (0 = no se guardó: muy poca voz). Deja como mucho `maximo` muestras (borra las más viejas, solo de esta carpeta)."""
    carpeta = carpeta or CARPETA_MUESTRAS
    voz = recortar_silencios(a_float(audio))[:int(MUESTRA_MAX_S * RATE)]
    s = len(voz) / RATE
    if s < MUESTRA_MIN_S:
        return 0.0
    os.makedirs(carpeta, exist_ok=True)
    nombre = time.strftime('%Y%m%d_%H%M%S') + '_%03d.npy' % int((time.time() % 1) * 1000)
    np.save(os.path.join(carpeta, nombre), voz.astype(np.float16))
    viejas = listar_muestras(carpeta)
    for r in viejas[:max(0, len(viejas) - int(maximo))]:
        try:
            os.remove(r)
        except OSError:
            pass
    return s


def inscribir_muestras(carpeta=None, guardar=True, verif=None):
    """Arma la huella con las muestras guardadas. Primero descarta las que no se parecen al resto (si una vez se
 coló otra voz con "Claude"). ValueError si hay menos de INSCRIBIR_MIN_S s de voz."""
    audios = cargar_muestras(carpeta)
    total = sum(len(a) for a in audios) / RATE
    if total < INSCRIBIR_MIN_S:
        raise ValueError('muy poca voz guardada (%.1f s de %.0f)' % (total, INSCRIBIR_MIN_S))
    v = verif or verificador()
    hs = np.stack([v.huella(a) for a in audios])
    media = hs.mean(axis=0)
    media /= np.linalg.norm(media) + 1e-9
    sims = hs @ media
    corte = max(0.30, float(np.median(sims)) - 0.25)
    buenas = [a for a, s in zip(audios, sims) if s >= corte]
    if sum(len(a) for a in buenas) / RATE < INSCRIBIR_MIN_S * 0.8:
        buenas = audios                          # muy dispares: mejor usar todas que quedarse sin huella
    extra = {'origen': 'pasiva', 'muestras': len(buenas), 'descartadas': len(audios) - len(buenas)}
    return v.inscribir(buenas, guardar=guardar, extra=extra)


class Pasivo:
    """Lo que Claudia usa (29-10). `frase()` no bloquea: mide, anota y guarda en un hilo propio (CPU, 1 hilo).
 `decidir()` es para "solo_mi_voz": true (bloquea ~150-250 ms, solo con huella).
 anotar(texto): registro (claudia.log). ocupado(): True mientras Claude se usa (la inscripción espera)."""

    def __init__(self, anotar=None, ocupado=None, carpeta=None, verif_fn=None):
        self.anotar = anotar or (lambda t: None)
        self.ocupado = ocupado or (lambda: False)
        self.carpeta = carpeta or CARPETA_MUESTRAS
        self._verif_fn = verif_fn or verificador
        self.cola = queue.Queue(maxsize=6)
        self.hilo = None
        self.nuevas = 0                          # muestras guardadas desde la última huella armada sola
        self.ultimo = None                       # último resultado (para pruebas): dict

    # -------- desde Claudia
    def frase(self, audio, texto='', guardar=True, parecido=None):
        """audio float32/int16 16 kHz de una frase tuya ya entendida. parecido: si decidir() ya lo midió."""
        try:
            self.cola.put_nowait((audio, texto, guardar, parecido))
        except queue.Full:
            return                               # mejor perder una muestra que atrasar a Claude
        if self.hilo is None or not self.hilo.is_alive():
            # 26-11 (_antes_atrasos, informes\atrasos_escucha_20261126.md): el 25-11 15:56 el bucle principal de Claudia
            # quedó 92 s parado AQUÍ (Thread.start) con la tarjeta de video trabada (Windows no deja arrancar hilos).
            # El hilo ya no se cierra solo; y si hubiera que crearlo justo en un trabón, se pierde esta muestra.
            try:
                import sys as _sys
                gt = _sys.modules.get('gpu_trabada')
                if gt is not None and gt.trabados():
                    return
            except Exception:
                pass
            self.hilo = threading.Thread(target=self._bucle, daemon=True, name='mi_voz')
            self.hilo.start()

    def decidir(self, audio):
        """(atender, parecido) para el modo "si". Sin huella, muy corta o con error -> se atiende."""
        try:
            if not os.path.exists(PERFIL):
                return True, None
            v = self._verif_fn()
            if v.perfil is None:
                return True, None
            voz = recortar_silencios(a_float(audio))[:int(JUZGAR_MAX_S * RATE)]
            if len(voz) / RATE < float(_cfg().get('solo_mi_voz_min_s', 0.8)):
                return True, None
            p = v.parecido(voz)
            return p >= float(_cfg().get('solo_mi_voz_umbral', 0.45)), p
        except Exception as e:
            self.anotar('Mi voz: no pude revisar (%s)' % str(e)[:80])
            return True, None

    # -------- hilo
    def _bucle(self):
        while True:
            try:
                item = self.cola.get(timeout=30)
            except queue.Empty:
                continue                         # 26-11 (_antes_atrasos): hilo fijo (antes se cerraba tras 30 s)
            try:
                self._procesar(*item)
            except Exception as e:
                self.anotar('Mi voz: error (%s)' % str(e)[:120])

    def _procesar(self, audio, texto, guardar, parecido):
        m = modo()
        umbral = float(_cfg().get('solo_mi_voz_umbral', 0.45))
        res = {'parecido': parecido, 'guardada': 0.0, 'inscrita': None}
        if parecido is None and m != 'no' and os.path.exists(PERFIL):
            v = self._verif_fn()
            if v.perfil is not None:
                voz = recortar_silencios(a_float(audio))[:int(JUZGAR_MAX_S * RATE)]
                if len(voz) / RATE >= float(_cfg().get('solo_mi_voz_min_s', 0.8)):
                    parecido = v.parecido(voz)
                    res['parecido'] = parecido
        if parecido is not None and m == 'anotar':
            self.anotar('Mi voz: parecido %s (%s): %s' % (('%.2f' % parecido).replace('.', ','),
                        'aceptaría' if parecido >= umbral else 'ignoraría', (texto or '')[:50]))
        if guardar and aprender_activo() and (parecido is None or parecido >= umbral):
            s = guardar_muestra(audio, self.carpeta)
            res['guardada'] = s
            if s:
                self.nuevas += 1
                res['inscrita'] = self._revisar_huella()
        self.ultimo = res

    def _revisar_huella(self):
        """Arma la huella si falta, o la renueva si la armó sola y hay RENOVAR_CADA muestras nuevas."""
        info = info_perfil()
        if info is not None and info.get('modelo') != self._verif_fn().modelo:
            info = None                          # huella de otro modelo (cambiaron "solo_mi_voz_modelo"): no sirve
        if info is not None:
            if info.get('origen') != 'pasiva' or self.nuevas < RENOVAR_CADA:
                return None                      # la de "graba mi voz" no se reemplaza sola
            if time.time() - float(info.get('t', 0) or 0) < RENOVAR_HORAS * 3600:
                return None
        if segundos_muestras(self.carpeta) < INSCRIBIR_MIN_S:
            return None
        hasta = time.time() + 600                # no molestar mientras se usa (máx. 10 min de espera)
        while self.ocupado() and time.time() < hasta:
            time.sleep(2)
        info2 = inscribir_muestras(self.carpeta, verif=self._verif_fn())
        self.nuevas = 0
        self.anotar('Mi voz: huella %s (%d muestras, %.0f s%s)' % (
            'lista' if info is None else 'actualizada', info2.get('muestras', 0), info2.get('segundos_voz', 0),
            (', %d descartadas' % info2['descartadas']) if info2.get('descartadas') else ''))
        return info2


if __name__ == '__main__':
    orden = sys.argv[1] if len(sys.argv) > 1 else 'estado'
    v = Verificador()
    if orden == 'inscribir':
        print(v.inscribir([leer_audio(r) for r in sys.argv[2:]]))
    elif orden == 'grabar':      # SOLO a pedido del usuario: usa el micrófono de verdad 30 s (Claudia puede seguir abierto)
        import sounddevice as sd
        seg = float(sys.argv[2]) if len(sys.argv) > 2 else 30.0
        print('Habla tranquilo durante %.0f s (lee algo en voz alta)...' % seg)
        x = sd.rec(int(seg * RATE), samplerate=RATE, channels=1, dtype='float32')
        sd.wait()
        print(v.inscribir([x[:, 0]]))
    elif orden == 'comparar':
        for r in sys.argv[2:]:
            print(r, v.es_usuario(leer_audio(r)))
    else:
        print('modelo:', v.modelo, '| huella guardada:', v.perfil is not None, '| modo:', modo(),
              '| muestras: %d (%.0f s de voz)' % (len(listar_muestras()), segundos_muestras()), '| info:', info_perfil())
