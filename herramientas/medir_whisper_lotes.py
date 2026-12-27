"""Mide Whisper por lotes vs el modo de siempre en un tramo de una grabación (25-11).

Uso (desde la carpeta del proyecto):
 venv\\Scripts\\python.exe herramientas\\medir_whisper_lotes.py "<grabación>" [--desde 600] [--dur 480] [--lote 8]

Usa el MISMO proceso trabajador de resumenes_grabacion (prioridad baja, mismo modelo/idioma/beam/VAD). Todo lo que
escribe va a tmp\\resumenes_lotes\\ (nunca pisa memoria\\resumenes_auto\\transcripciones). No corre si hay un juego abierto o
el modo transmisión está activo (última línea de claudia.log).
"""
import argparse
import difflib
import json
import os
import re
import subprocess
import sys
import threading
import time

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
import resumenes_grabacion as AG  # noqa: E402
import resumenes_voces as AV  # noqa: E402

SALIDA = os.path.join(BASE, 'tmp', 'resumenes_lotes')


def ocupado():
    try:
        import horas
        import psutil
        for p in psutil.process_iter(['name']):
            if horas.es_juego_exe(p.info['name'] or ''):
                return 'juego abierto: ' + p.info['name']
    except Exception:
        pass
    try:
        with open(os.path.join(BASE, 'claudia.log'), encoding='utf-8', errors='replace') as f:
            ult = [x for x in f if 'Modo transmisión' in x]
        if ult and 'activado' in ult[-1] and 'desactivado' not in ult[-1]:
            return 'modo transmisión activo'
    except OSError:
        pass
    return ''


class Pico(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.max = 0
        self.seguir = True

    def run(self):
        while self.seguir:
            try:
                r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                                   capture_output=True, text=True, timeout=5, creationflags=AG._CREAR)
                self.max = max(self.max, int(r.stdout.strip().splitlines()[0]))
            except Exception:
                pass
            time.sleep(0.3)


def usada():
    r = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'],
                       capture_output=True, text=True, timeout=5, creationflags=AG._CREAR)
    return int(r.stdout.strip().splitlines()[0])


def correr(pcm, lote, trozo):
    base = usada()
    pico = Pico()
    pico.start()
    t0 = time.time()
    trab = AG._Trabajador(pcm, 'cuda', 'large-v3-turbo', 'int8_float16', lote=lote)
    trab.esperar(None, 120)
    trab.pedir(-1, 0.0, 2.0)                       # calienta: carga el modelo (no se cuenta)
    trab.esperar(None, 300)
    t_carga = time.time() - t0
    lim = AG.cortes(pcm, trozo)
    segs, t1, lotes = [], time.time(), set()
    for i in range(len(lim) - 1):
        trab.pedir(i, lim[i], lim[i + 1])
        r = trab.esperar(None, 1800)
        if r.get('error'):
            raise RuntimeError(r['error'])
        lotes.add(r.get('lote'))
        segs += r['seg']
    t_whisper = time.time() - t1
    t2 = time.time()
    trab.p.stdin.write(json.dumps({'voces': AV.ventanas(segs)}) + '\n')
    trab.p.stdin.flush()
    r = trab.esperar(None, 1800)
    t_voces = time.time() - t2
    trab.cerrar()
    pico.seguir = False
    pico.join(2)
    voces = AV.analizar(segs, r['emb'], AV.UMBRAL) if isinstance(r.get('emb'), list) else None
    return {'lote_pedido': lote, 'lotes_usados': sorted(x for x in lotes if x is not None), 'trozos': len(lim) - 1,
            'carga_s': round(t_carga, 1), 'whisper_s': round(t_whisper, 1), 'voces_s': round(t_voces, 1),
            'vram_base_mb': base, 'vram_pico_mb': pico.max, 'vram_extra_mb': pico.max - base,
            'segmentos': len(segs), 'seg_medio_s': round(sum(b - a for a, b, _ in segs) / max(1, len(segs)), 1),
            'seg_largos_8s': sum(1 for a, b, _ in segs if b - a > 8),
            'voces': len(voces['grupos']) if voces else None,
            'sin_voz': (sum(1 for e in voces['etiquetas'] if not e) if voces else None),
            'texto': AG.texto_de(segs), 'segs': segs}


def palabras(t):
    return re.findall(r"\w+", re.sub(r'\[\d\d:\d\d:\d\d\]', ' ', t.lower()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('ruta')
    ap.add_argument('--desde', type=float, default=600)
    ap.add_argument('--dur', type=float, default=480)
    ap.add_argument('--lote', type=int, default=8)
    ap.add_argument('--solo', choices=['normal', 'lotes'])
    a = ap.parse_args()
    motivo = ocupado()
    if motivo:
        print('No mido ahora:', motivo)
        return 2
    os.makedirs(SALIDA, exist_ok=True)
    pcm = os.path.join(SALIDA, 'tramo.pcm')
    subprocess.run([AG.ffmpeg_exe(), '-hide_banner', '-nostdin', '-loglevel', 'error', '-y', '-ss', str(a.desde),
                    '-t', str(a.dur), '-i', a.ruta, '-vn', '-ac', '1', '-ar', str(AG.RATE), '-f', 's16le', pcm],
                   check=True, creationflags=AG._CREAR)
    res = {}
    if a.solo != 'lotes':
        res['normal'] = correr(pcm, 0, AG.TROZO_S)
    if a.solo != 'normal':
        res['lotes'] = correr(pcm, a.lote, AG.TROZO_LOTES_S)
    for k, v in res.items():
        with open(os.path.join(SALIDA, k + '.txt'), 'w', encoding='utf-8') as f:
            f.write(v['texto'])
    if 'normal' in res and 'lotes' in res:
        p1, p2 = palabras(res['normal']['texto']), palabras(res['lotes']['texto'])
        res['parecido_palabras'] = round(difflib.SequenceMatcher(None, p1, p2, autojunk=False).ratio(), 3)
        res['palabras'] = [len(p1), len(p2)]
        res['acelera_x'] = round(res['normal']['whisper_s'] / max(0.1, res['lotes']['whisper_s']), 2)
    with open(os.path.join(SALIDA, 'medicion.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    for k, v in res.items():
        if isinstance(v, dict):
            print(k, {x: y for x, y in v.items() if x not in ('texto', 'segs')})
        else:
            print(k, v)
    os.remove(pcm)
    return 0


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    sys.exit(main())
