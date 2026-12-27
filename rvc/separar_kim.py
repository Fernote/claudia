"""Separa voz y música con Mel-Band RoFormer de Kim (separador "Kim", elegido por el usuario el 04-11-2026).

Lo lanza rvc\\cantar.py como PROCESO APARTE con el Python de herramientas\\separador_venv (audio-separator 0.48,
torch 2.6 CUDA): así se puede cortar al tiro (cantar.cancelar mata el proceso) y la memoria de video se suelta
entera al terminar. Basado en tmp\\canto_fuentes\\a4_separar.py (prueba del 04-11).

Uso: <python de separador_venv> -B separar_kim.py <entrada.wav> <carpeta_salida> [--modelo X] [--cpu]
Deja en la carpeta voz.wav y musica.wav (mismo largo y frecuencia que la entrada; sin normalizar: la música es
exactamente la mezcla menos la voz) y resultado.json (tiempos). Código de salida: 0 bien, 3 sin memoria de video,
2 otro error (el motivo va en la última línea de la salida de errores).
"""
import json
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
CLAUDIA = os.path.dirname(AQUI)
VENV = os.path.join(CLAUDIA, 'herramientas', 'separador_venv')
MODELOS = os.path.join(VENV, 'modelos')
MODELO = 'vocals_mel_band_roformer.ckpt'
TMP = os.path.join(CLAUDIA, 'tmp')               # nada de temporales en C:
for _v in ('TMP', 'TEMP'):
    os.environ[_v] = TMP
os.environ['HF_HOME'] = os.path.join(MODELOS, 'hf')
os.environ['TORCH_HOME'] = os.path.join(MODELOS, 'torch')
os.environ['PATH'] = os.path.join(VENV, 'ffmpeg') + os.pathsep + os.environ.get('PATH', '')


def principal():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        return 2
    entrada, salida = args[0], args[1]
    modelo = MODELO
    if '--modelo' in sys.argv:
        modelo = sys.argv[sys.argv.index('--modelo') + 1]
        args = [a for a in args if a != modelo]
        entrada, salida = args[0], args[1]
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(salida, exist_ok=True)
    import tempfile
    tempfile.tempdir = TMP
    import soundfile as sf
    import torch
    from audio_separator.separator import Separator
    if '--cpu' in sys.argv:
        torch.cuda.is_available = lambda: False
    t0 = time.time()
    # audio-separator baja a 1,0 cada pista que pase de 1,0 por separado (voz y música quedarían a distinto
    # volumen): la entrada se escala aquí bajo 0,95 y la salida se devuelve a su nivel con la misma escala.
    mezcla, sr_in = sf.read(entrada, dtype='float32', always_2d=True)
    pico = float(abs(mezcla).max()) if mezcla.size else 0.0
    escala = pico / 0.95 if pico > 0.95 else 1.0
    if escala != 1.0:
        entrada = os.path.join(salida, 'entrada_escalada.wav')
        sf.write(entrada, mezcla / escala, sr_in, subtype='FLOAT')
    del mezcla
    # use_soundfile + entrada en coma flotante = salida en coma flotante (sin recortar picos ni bajar a 16 bits)
    sep = Separator(model_file_dir=MODELOS, output_dir=salida, output_format='WAV', log_level=30,
                    normalization_threshold=1.0, amplification_threshold=0.0, use_soundfile=True,
                    output_single_stem=None,
                    mdxc_params={"segment_size": 256, "override_model_segment_size": False, "batch_size": None,
                                 "overlap": None, "pitch_shift": 0})
    sep.load_model(model_filename=modelo)
    t_carga = time.time() - t0
    t0 = time.time()
    archivos = sep.separate(entrada)
    t_sep = time.time() - t0
    pico = torch.cuda.max_memory_allocated() / 2 ** 20 if torch.cuda.is_available() else 0
    res = {'modelo': modelo, 'carga_s': round(t_carga, 1), 'separar_s': round(t_sep, 1),
           'audio_s': round(sf.info(entrada).duration, 1), 'gpu_pico_mb': round(pico),
           'gpu': bool(torch.cuda.is_available()), 'archivos': []}
    for a in archivos:
        ruta = a if os.path.isabs(a) else os.path.join(salida, a)
        low = os.path.basename(ruta).lower()
        if '(vocals)' in low or '(noreverb)' in low:     # 03-12: con el modelo sin eco, la voz seca = voz.wav
            destino = 'voz.wav'
        elif '(reverb)' in low:                          # y el eco que le quitó = musica.wav (no se usa)
            destino = 'musica.wav'
        elif '(instrumental)' in low or '(other)' in low or '(no vocals)' in low:
            destino = 'musica.wav'
        else:
            destino = os.path.basename(ruta)
        if escala != 1.0 and destino in ('voz.wav', 'musica.wav'):
            x, sr_x = sf.read(ruta, dtype='float32', always_2d=True)
            sf.write(os.path.join(salida, destino), x * escala, sr_x, subtype='FLOAT')
            os.remove(ruta)
        else:
            os.replace(ruta, os.path.join(salida, destino))
        res['archivos'].append(destino)
    res['escala'] = round(escala, 4)
    if escala != 1.0:
        os.remove(entrada)
    if not {'voz.wav', 'musica.wav'} <= set(res['archivos']):
        raise RuntimeError('el separador no dejó voz y música: %s' % res['archivos'])
    with open(os.path.join(salida, 'resultado.json'), 'w', encoding='utf-8') as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res), flush=True)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(principal())
    except Exception as e:
        texto = '%s: %s' % (type(e).__name__, str(e)[:300])
        sin_memoria = 'out of memory' in texto.lower() or 'OutOfMemory' in texto
        sys.stderr.write('\nERROR_SEPARADOR %s\n' % texto.replace('\n', ' '))
        sys.stderr.flush()
        sys.exit(3 if sin_memoria else 2)
