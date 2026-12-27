"""Pulso de la música para el baile de la chibi (11-11, "Claude baila con cualquier canción", _antes_baileritmo).

Proceso aparte (lo lanza y lo cierra claudia.py, `_revisar_baile_ritmo`, dentro del Job de Windows): escucha lo que
suena en los parlantes con WASAPI loopback (librería soundcard; nunca el micrófono), saca el pulso con un análisis
liviano en numpy (flujo espectral en bloques de 21 ms, autocorrelación cada 1 s; sin GPU) y escribe cada ~1 s
tmp\\ritmo.json:
 {"bpm": 120.1, "periodo": 0.4996, "t_golpe": <hora time.time() de un golpe>, "confianza": 0..1,
 "energia": 0..1, "t": <hora>}
bpm 0 = no hay un pulso claro (silencio, habla, música sin ritmo). main.js lo pasa a la chibi (orden "ritmo") y la
chibi calcula ella misma cada golpe (t_golpe + k * periodo), así no hace falta mandar los golpes uno por uno.

La clase Pulso no depende de la tarjeta de sonido: pruebas\\prueba_baile_ritmo.py le da audio sintético.
"""
import json
import os
import sys
import time

import numpy as np

SR = 12000                  # se trabaja a 12 kHz (48 kHz / 4)
HOP = 256                   # 21,3 ms por cuadro
VENT = 1024                 # ventana de 85 ms
FPS = SR / HOP              # 46,875 cuadros por segundo
BPM_MIN, BPM_MAX = 60.0, 200.0
HIST_S = 8.0                # segundos de envolvente para estimar el tempo
MIN_S = 4.0                 # mínimo de música seguida para dar un tempo
FASE_S = 4.0                # segundos que se miran para la fase
CONF_MIN = 0.18             # bajo esto no hay pulso claro
SILENCIO_RMS = 1e-4         # bajo esto el cuadro es silencio (-80 dBFS)
SILENCIO_RESET_S = 1.5      # silencio seguido que borra lo oído (cambio de canción)
# dónde cae el golpe dentro del cuadro: el flujo sube cuando el golpe entra a la ventana (calibrado con clicks
# sintéticos en la prueba: error medio ~0 ms)
RETRASO_MUESTRAS = 150
# zonas del espectro (índices de d = bandas 1..511 de 11,7 Hz): graves < 200 Hz, medios hasta 2 kHz, agudos
ZONAS = ((0, 16), (16, 170), (170, 510))
PESO_ZONA = (1.0, 0.6, 0.3)
PICO_BAJO, PICO_ALTO = 3.0, 20.0   # escala de "golpes" para la energía (ver _energia)


class Pulso:
    def __init__(self):
        self.ventana = np.hanning(VENT).astype(np.float32)
        self.buf = np.zeros(VENT, np.float32)
        self.pend = np.zeros(0, np.float32)
        self._cero = np.zeros(VENT // 2 + 1)
        self.media_z = [1.0] * len(ZONAS)
        self.prev = None
        self.n = 0                             # cuadros procesados en total
        self.cap = int(HIST_S * FPS) + 8
        self.env = np.zeros(self.cap, np.float32)
        self.db = np.full(self.cap, -120.0, np.float32)
        self.validos = 0                        # cuadros de música desde el último silencio largo
        self.silencio = 0                       # cuadros de silencio seguidos
        self.muestras = 0
        self.t0 = None                          # hora del inicio del audio (None = reloj de muestras)
        self.reanclar = False
        self.bpm = 0.0
        self.periodo = 0.0
        self.t_golpe = 0.0
        self.conf = 0.0
        self.energia = 0.0
        self.max_db = -120.0
        self.cand, self.cand_n, self.bajas = 0.0, 0, 0
        self.ultima_est = 0

    # ----------------------------------------------------------------- entrada
    def alimentar(self, x, t_fin=None):
        """x = audio mono float a 12 kHz (cualquier largo). t_fin = hora (time.time) de su última muestra; sin ella
 el reloj es el de las muestras (pruebas: t = muestra / 12000)."""
        x = np.asarray(x, np.float32).ravel()
        self.muestras += len(x)
        if t_fin is not None:
            est = t_fin - self.muestras / SR    # cada bloque llega con algo de atraso: el menor atraso es el bueno
            if self.reanclar and len(x) and float(np.abs(x).max()) > SILENCIO_RMS:
                self.reanclar = False           # vuelve la música tras un silencio largo
                self.t0 = est
            elif self.t0 is None or est < self.t0:
                self.t0 = est
            else:
                self.t0 += (est - self.t0) * 0.002
        self.pend = np.concatenate((self.pend, x)) if len(self.pend) else x
        i = 0
        while len(self.pend) - i >= HOP:
            self._cuadro(self.pend[i:i + HOP])
            i += HOP
        self.pend = self.pend[i:].copy()

    def hora_cuadro(self, j):
        """Hora del golpe que se ve en el cuadro j (fin de su bloque menos el retraso calibrado)."""
        return (self.t0 or 0.0) + ((j + 1) * HOP - RETRASO_MUESTRAS) / SR

    def _cuadro(self, trozo):
        self.buf[:-HOP] = self.buf[HOP:]
        self.buf[-HOP:] = trozo
        rms = float(np.sqrt(np.mean(trozo * trozo)))
        k = self.n % self.cap
        if rms < SILENCIO_RMS:                  # sin FFT (ahorra CPU); el espectro anterior queda en cero
            self.silencio += 1
            self.env[k] = 0.0
            self.db[k] = -120.0
            self.prev = self._cero
            if self.silencio >= SILENCIO_RESET_S * FPS:
                if self.validos:                # silencio largo: lo oído antes ya no sirve (otra canción)
                    self.bpm = self.periodo = self.conf = 0.0
                    self.cand, self.cand_n, self.bajas = 0.0, 0, 0
                    self.reanclar = self.t0 is not None   # el silencio se rellenó a ojo: el reloj se vuelve a fijar
                self.validos = 0
            else:
                self.validos += 1
        else:
            self.silencio = 0
            mag = np.abs(np.fft.rfft(self.buf * self.ventana))
            lm = np.log1p(10.0 * mag)
            flujo = 0.0
            if self.prev is not None:
                p = self.prev                    # máximo de 3 bandas vecinas (no cuenta el vibrato como golpe)
                pm = np.maximum(np.maximum(p[:-2], p[1:-1]), p[2:])
                d = np.maximum(lm[1:-1] - pm, 0.0)
                # por zonas (graves / medios / agudos), cada una dividida por su promedio: los platillos (ruido en
                # muchas bandas) no tapan al bombo, y los graves pesan más (marcan el pulso)
                for z, (a, b) in enumerate(ZONAS):
                    fz = float(d[a:b].sum())
                    self.media_z[z] += (fz - self.media_z[z]) * (1.0 / (5 * FPS))
                    flujo += PESO_ZONA[z] * fz / (self.media_z[z] + 1e-3)
            self.prev = lm
            self.env[k] = flujo
            self.db[k] = 20.0 * np.log10(rms + 1e-9)
            self.validos += 1
        self.n += 1
        if self.n - self.ultima_est >= int(FPS):
            self.ultima_est = self.n
            self._estimar()

    # ----------------------------------------------------------------- tempo, fase y energía
    def _ultimos(self, arr, m):
        idx = (np.arange(self.n - m, self.n)) % self.cap
        return arr[idx]

    def _estimar(self):
        m = min(self.validos, self.cap - 8)
        if m < MIN_S * FPS:
            self.energia *= 0.5
            return
        e = self._ultimos(self.env, m).astype(np.float64)
        # quita el nivel de fondo (media móvil de 0,4 s) y deja solo los picos
        kk = max(3, int(FPS * 0.4))
        x = e - np.convolve(e, np.ones(kk) / kk, mode='same')
        x[x < 0] = 0.0
        x = np.convolve(x, (0.25, 0.5, 0.25), mode='same')        # suaviza: golpes entre cuadros
        xc = x - x.mean()
        nfft = 1 << int(np.ceil(np.log2(2 * m)))
        F = np.fft.rfft(xc, nfft)
        ac = np.fft.irfft(F * np.conj(F), nfft)[:m]
        if ac[0] <= 1e-12:
            self._sin_pulso()
            return
        ac = ac / (m - np.arange(m)) * m / ac[0]
        lo = int(np.floor(60.0 * FPS / BPM_MAX))
        hi = min(int(np.ceil(60.0 * FPS / BPM_MIN)), m // 2 - 1)
        lags = np.arange(lo, hi + 1)
        bpms = 60.0 * FPS / lags
        peso = np.exp(-0.5 * (np.log2(bpms / 120.0) / 0.9) ** 2)
        dobles = np.where(2 * lags < m, ac[np.minimum(2 * lags, m - 1)], 0.0)
        score = (ac[lags] + 0.5 * dobles) * peso
        b = int(np.argmax(score))
        lag = float(lags[b])
        if 0 < b < len(score) - 1:                                  # interpolación parabólica
            y0, y1, y2 = score[b - 1], score[b], score[b + 1]
            den = y0 - 2 * y1 + y2
            if den < 0:
                lag += 0.5 * (y0 - y2) / den
        conf = float(max(0.0, min(1.0, ac[lags[b]])))
        self.conf = 0.6 * self.conf + 0.4 * conf if self.bpm else conf
        if conf < CONF_MIN:
            self.bajas += 1
            if self.bajas >= 3:
                self._sin_pulso()
            self._energia(m)
            return
        self.bajas = 0
        nuevo = 60.0 * FPS / lag
        cambio = False
        if not self.bpm:
            self.bpm, cambio = nuevo, True
        elif abs(nuevo / self.bpm - 1) < 0.04:
            self.bpm = 0.7 * self.bpm + 0.3 * nuevo
            self.cand_n = 0
        else:                                    # otro tempo: lo cambia si se repite 3 veces seguidas
            if self.cand and abs(nuevo / self.cand - 1) < 0.04:
                self.cand_n += 1
            else:
                self.cand, self.cand_n = nuevo, 1
            if self.cand_n >= 3:
                self.bpm, cambio, self.cand_n = self.cand, True, 0
        self.periodo = 60.0 / self.bpm
        self._fase(x, m, 60.0 * FPS / self.bpm, cambio)
        self._energia(m)

    def _fase(self, x, m, P, directo):
        """Dónde cae el último golpe: el desfase que junta más picos de la envolvente cada P cuadros (los recientes
 pesan más)."""
        mf = min(m, int(FASE_S * FPS))
        fases = np.arange(0.0, P, 0.5)
        ks = np.arange(0, int(mf / P) + 1)
        pos = (m - 1) - fases[:, None] - ks[None, :] * P
        ok = pos >= (m - mf)
        pc = np.clip(pos, 0, m - 1)
        i0 = np.floor(pc).astype(int)
        fr = pc - i0
        i1 = np.minimum(i0 + 1, m - 1)
        val = (x[i0] * (1 - fr) + x[i1] * fr) * ok * (0.85 ** ks)[None, :]
        phi = float(fases[int(np.argmax(val.sum(axis=1)))])
        j = (self.n - 1) - phi                    # cuadro (con decimales) del último golpe
        tb = self.hora_cuadro(j)
        if directo or not self.t_golpe:
            self.t_golpe = tb
            return
        k = round((tb - self.t_golpe) / self.periodo)
        pred = self.t_golpe + k * self.periodo
        self.t_golpe = pred + 0.35 * (tb - pred)  # se acerca de a poco (sin saltos)

    def _energia(self, m):
        mm = min(m, int(3 * FPS))
        db = self._ultimos(self.db, mm)
        db = db[db > -100]
        if not len(db):
            self.energia *= 0.5
            return
        cur = float(np.mean(db))
        self.max_db = max(self.max_db - 0.2, cur)
        absoluto = min(1.0, max(0.0, (cur + 45.0) / 30.0))
        relativo = min(1.0, max(0.0, 1.0 - (self.max_db - cur) / 12.0))
        tempo = min(1.0, max(0.0, (self.bpm - 80.0) / 70.0)) if self.bpm else 0.0
        # golpes marcados: picos de la envolvente contra su mediana (batería ~15-20; acordes largos o ruido ~2)
        env = self._ultimos(self.env, mm)
        env = env[env > 0]
        self.pico = (float(np.mean(np.sort(env)[-max(1, len(env) // 10):]) / (float(np.median(env)) + 1e-6))
                     if len(env) >= 10 else 1.0)
        golpes = min(1.0, max(0.0, np.log(max(self.pico, 1e-3) / PICO_BAJO) / np.log(PICO_ALTO / PICO_BAJO)))
        e = 0.15 * absoluto + 0.05 * relativo + 0.4 * tempo + 0.4 * golpes
        self.energia = 0.5 * self.energia + 0.5 * e

    def _sin_pulso(self):
        self.bpm = self.periodo = 0.0
        self.cand, self.cand_n = 0.0, 0

    def estado(self, ahora=None):
        silencio = self.silencio >= FPS
        bpm = 0.0 if silencio else self.bpm
        return {'bpm': round(bpm, 2), 'periodo': round(60.0 / bpm, 5) if bpm else 0.0,
                't_golpe': round(self.t_golpe, 4) if bpm else 0.0, 'confianza': round(self.conf, 3),
                'energia': 0.0 if silencio else round(self.energia, 3),
                't': round(time.time() if ahora is None else ahora, 3)}


# --------------------------------------------------------------------- proceso aparte (lo lanza claudia.py)
def _escribir(ruta, datos):
    import archivo_seguro               # 26-11: guardado seguro (main.js lo lee seguido; mismo formato ASCII)
    archivo_seguro.escribir_json(ruta, datos, ensure_ascii=True)


def _padre_vivo(pid):
    if not pid:
        return True
    try:
        import psutil
        return psutil.pid_exists(pid)
    except Exception:
        return True


def main(argv=None):
    import argparse
    import warnings
    ap = argparse.ArgumentParser()
    ap.add_argument('--salida', required=True)
    ap.add_argument('--padre', type=int, default=0)
    ap.add_argument('--segundos', type=float, default=0.0)     # solo para medir (0 = hasta que lo cierren)
    a = ap.parse_args(argv)
    import soundcard as sc
    warnings.filterwarnings('ignore')       # después del import: soundcard pone 'always' para sus avisos de cortes

    def log(m):
        print(time.strftime('%H:%M:%S ') + m, flush=True)

    inicio, cpu0 = time.time(), time.process_time()
    pulso = Pulso()
    ultimo_bpm = -1.0
    while True:
        try:
            parlante = sc.default_speaker()
            mic = sc.get_microphone(parlante.id, include_loopback=True)
        except Exception as e:
            log('sin parlante para escuchar: %s' % e)
            time.sleep(5)
            if not _padre_vivo(a.padre):
                return
            continue
        log('escucho "%s"' % parlante.name)
        escrito = revisado = ultimo_dato = time.time()
        resto = np.zeros(0, np.float32)
        try:
            with mic.recorder(samplerate=48000, blocksize=14400) as rec:
                ch = len(set(getattr(rec, 'channelmap', None) or [0, 1]))
                # rec.record() espera mirando la tarjeta cada ~1 ms (~4 % de CPU): mejor dormir 40 ms y sacar de una
                # vez todo lo que llegó (funciones internas de soundcard 0.4.6; si no están, record() normal)
                drenar = hasattr(rec, '_capture_available_frames') and hasattr(rec, '_record_chunk')
                while True:
                    if drenar:
                        time.sleep(0.04)
                        partes = []
                        while rec._capture_available_frames() > 0:
                            partes.append(rec._record_chunk())
                        t = time.time()
                        if partes:
                            data = np.concatenate(partes).reshape(-1, ch)
                        elif t - ultimo_dato >= 0.15:     # nada suena: Windows no manda paquetes -> silencio
                            data = np.zeros((int(round((t - ultimo_dato) * 48000)), ch), np.float32)
                        else:
                            continue
                        ultimo_dato = t
                    else:
                        data = rec.record(numframes=2048)                # 42,7 ms
                        t = time.time()
                    mono = data.mean(axis=1) if data.ndim == 2 else data
                    mono = np.concatenate((resto, mono.astype(np.float32))) if len(resto) else mono
                    n = len(mono) - len(mono) % 4
                    resto = mono[n:].copy()                               # sin perder muestras (el reloj)
                    pulso.alimentar(mono[:n].reshape(-1, 4).mean(axis=1), t)
                    if t - escrito >= 1.0:
                        escrito = t
                        est = pulso.estado(t)
                        _escribir(a.salida, est)
                        if abs(est['bpm'] - ultimo_bpm) > 3:
                            ultimo_bpm = est['bpm']
                            log('pulso: %s BPM (confianza %.2f, energía %.2f)' % (
                                round(est['bpm']) if est['bpm'] else 'sin', est['confianza'], est['energia']))
                    if t - revisado >= 5.0:
                        revisado = t
                        if not _padre_vivo(a.padre):
                            return
                        if a.segundos and t - inicio >= a.segundos:
                            cpu = time.process_time() - cpu0
                            log('CPU: %.2f s en %.0f s (%.2f %% de un núcleo)' % (cpu, t - inicio,
                                                                                100 * cpu / (t - inicio)))
                            return
                        try:
                            if sc.default_speaker().id != parlante.id:      # cambió la salida de Windows
                                log('cambió la salida de audio')
                                break
                        except Exception:
                            pass
        except Exception as e:
            log('error al escuchar: %s' % e)
            time.sleep(2)


if __name__ == '__main__':
    sys.exit(main())
