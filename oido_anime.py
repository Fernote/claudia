"""Oído del anime (12-11, idea 13 "Guardar frases de un anime", _antes_frases_anime).

Proceso aparte (lo abre y lo cierra frases_anime.Oido desde funciones_dia.py, dentro del Job de Windows, SOLO
mientras suena un video en Brave): escucha lo que suena en los parlantes con WASAPI loopback (librería soundcard,
como ritmo.py; nunca el micrófono) y guarda en MEMORIA los últimos ~20 s (16 kHz mono). No escribe nada al disco
salvo cuando Claudia lo pide: Claudia deja <carpeta>\\pedido.json {"id": n, "s": 16} y este proceso escribe
<carpeta>\\audio_<n>.npy (float32 16 kHz) y <carpeta>\\respuesta.json {"id", "ruta", "t_fin", "s", "rms"}.
Claudia transcribe el audio (Whisper en japonés) y lo borra.

El anillo (Anillo) no depende de la tarjeta de sonido: pruebas\\prueba_frases_anime.py le da audio sintético.
"""
import json
import os
import sys
import time

import numpy as np

RATE = 16000
GUARDA_S = 20.0


class Anillo:
    """Los últimos `segundos` de audio mono a 16 kHz (entra a 48 kHz: se promedia de a 3 = filtro simple)."""

    def __init__(self, segundos=GUARDA_S, rate=RATE):
        self.n = int(segundos * rate)
        self.rate = rate
        self.buf = np.zeros(self.n, np.float32)
        self.pos = 0            # muestras escritas en total
        self.t_fin = 0.0        # hora (time.time) de la última muestra
        self._resto = np.zeros(0, np.float32)

    def alimentar48(self, mono48, t):
        x = np.concatenate((self._resto, mono48.astype(np.float32))) if len(self._resto) else mono48.astype(np.float32)
        k = len(x) - len(x) % 3
        self._resto = x[k:].copy()
        self.alimentar(x[:k].reshape(-1, 3).mean(axis=1), t)

    def alimentar(self, mono16, t):
        m = np.asarray(mono16, np.float32)
        if len(m) >= self.n:
            m = m[-self.n:]
        i = self.pos % self.n
        fin = i + len(m)
        if fin <= self.n:
            self.buf[i:fin] = m
        else:
            corte = self.n - i
            self.buf[i:] = m[:corte]
            self.buf[:fin - self.n] = m[corte:]
        self.pos += len(m)
        self.t_fin = t

    def ultimos(self, segundos):
        k = min(int(segundos * self.rate), self.n, self.pos)
        if k <= 0:
            return np.zeros(0, np.float32)
        i = self.pos % self.n
        if k <= i:
            return self.buf[i - k:i].copy()
        return np.concatenate((self.buf[self.n - (k - i):], self.buf[:i]))


def atender(anillo, carpeta, ultimo_id):
    """Si hay un pedido nuevo en la carpeta, escribe el audio y la respuesta. Devuelve el id atendido."""
    ped = os.path.join(carpeta, 'pedido.json')
    try:
        with open(ped, encoding='utf-8') as f:
            p = json.load(f)
    except Exception:
        return ultimo_id
    pid = p.get('id')
    if pid is None or pid == ultimo_id:
        return ultimo_id
    seg = max(1.0, min(GUARDA_S, float(p.get('s') or 16)))
    audio = anillo.ultimos(seg)
    ruta = os.path.join(carpeta, 'audio_%s.npy' % pid)
    np.save(ruta, audio)
    rms = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
    datos = {'id': pid, 'ruta': ruta, 't_fin': anillo.t_fin, 's': round(len(audio) / anillo.rate, 2),
             'rms': round(rms, 5)}
    tmp = os.path.join(carpeta, 'respuesta.json.tmp')
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(datos, f)
    # 04-12 (_antes_suite): en Windows, si Claudia tiene respuesta.json abierto justo en ese instante (lo está
    # leyendo), os.replace da "Acceso denegado" y el oído se caía (suite 04-12, prueba_frases_anime). Se reintenta
    # un momento; si sigue tomado, se deja para la próxima vuelta (el pedido no se marca como atendido).
    for _ in range(25):
        try:
            os.replace(tmp, os.path.join(carpeta, 'respuesta.json'))
            return pid
        except PermissionError:
            time.sleep(0.02)
    return ultimo_id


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
    ap.add_argument('--carpeta', required=True)
    ap.add_argument('--padre', type=int, default=0)
    a = ap.parse_args(argv)
    os.makedirs(a.carpeta, exist_ok=True)
    import soundcard as sc
    warnings.filterwarnings('ignore')

    def log(m):
        print(time.strftime('%H:%M:%S ') + m, flush=True)

    anillo = Anillo()
    ultimo_id = None
    try:                                   # un pedido viejo no se atiende
        with open(os.path.join(a.carpeta, 'pedido.json'), encoding='utf-8') as f:
            ultimo_id = json.load(f).get('id')
    except Exception:
        pass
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
        revisado = ultimo_dato = time.time()
        try:
            with mic.recorder(samplerate=48000, blocksize=14400) as rec:
                ch = len(set(getattr(rec, 'channelmap', None) or [0, 1]))
                drenar = hasattr(rec, '_capture_available_frames') and hasattr(rec, '_record_chunk')
                while True:
                    if drenar:                     # como ritmo.py: dormir 40 ms y sacar todo lo que llegó
                        time.sleep(0.04)
                        partes = []
                        while rec._capture_available_frames() > 0:
                            partes.append(rec._record_chunk())
                        t = time.time()
                        if partes:
                            data = np.concatenate(partes).reshape(-1, ch)
                        elif t - ultimo_dato >= 0.15:          # nada suena: silencio
                            data = np.zeros((int(round((t - ultimo_dato) * 48000)), ch), np.float32)
                        else:
                            ultimo_id = atender(anillo, a.carpeta, ultimo_id)
                            continue
                        ultimo_dato = t
                    else:
                        data = rec.record(numframes=2048)
                        t = time.time()
                    mono = data.mean(axis=1) if data.ndim == 2 else data
                    anillo.alimentar48(mono, t)
                    ultimo_id = atender(anillo, a.carpeta, ultimo_id)
                    if t - revisado >= 5.0:
                        revisado = t
                        if not _padre_vivo(a.padre):
                            return
                        try:
                            if sc.default_speaker().id != parlante.id:
                                log('cambió la salida de audio')
                                break
                        except Exception:
                            pass
        except Exception as e:
            log('error al escuchar: %s' % e)
            time.sleep(2)


if __name__ == '__main__':
    sys.exit(main())
