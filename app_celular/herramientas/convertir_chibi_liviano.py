# Versión LIVIANA de convertir_chibi.py (06-11-2026). Mete en el APK solo las imágenes chibi que la app del celular
# de verdad muestra, achicadas al tamaño que pide (?w=360) y en WebP. Lo que no viene dentro del APK la app lo pide al
# PC (/chibi/img, caché propia de 20 MB en el celular), así que nada se rompe si falta alguna.
#
# Qué carpetas: las que nombra celular_servidor.cuadros_chibi (Claudia normal, variantes, hablando, durmiendo, cantando,
# Claude cantando, tsundere, yandere, bruja, Padoru, Navidad y Claude sin personalidades) + las que usa app.js sin
# conexión (cuadrosLocales). NO entran: originales\, Claude, Claude, Claude, personalidades nuevas (sensei,
# kuudere, genki, mayordoma), disfraces nuevos (playa, invierno, pijama, uniforme), bocas, esperando, extras: el
# servidor del celular no los pide hoy (si mañana los pide, la app los baja del PC).
#
# Arma todo en assets\chibi_nuevo\ y recién al final cambia: assets\chibi\ actual -> respaldos\antes_chibi_liviano_<fecha>\
# (así no quedan imágenes viejas sueltas y se puede volver atrás).
#
# Uso:
#   python -B herramientas\convertir_chibi_liviano.py --simular   (solo cuenta y estima)
#   python -B herramientas\convertir_chibi_liviano.py             (convierte de verdad)
#   Opciones: --ancho 360  --calidad 80  --todo (todas las carpetas salvo originales, como el script viejo)
# Solo CPU (Pillow). Nunca toca avatar3d\modelos ni archivos .vrm, ni escribe en la carpeta del proyecto.
import argparse
import io
import json
import os
import random
import shutil
import sys
import time

from PIL import Image

ORIGEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'avatar3d', 'chibi')
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DESTINO = os.path.join(APP, 'assets', 'chibi')
NUEVO = os.path.join(APP, 'assets', 'chibi_nuevo')

# carpetas SIN subcarpetas ('' = raíz: 00_reposo.png ... 12_centrada.png)
CARPETAS = [
    '', 'variantes', 'hablando', 'durmiendo', 'cantando', 'claude/cantando',
    'tsundere', 'tsundere/cantando', 'tsundere/durmiendo',
    'yandere', 'yandere/cantando', 'yandere/durmiendo',
    'halloween', 'halloween/brujita', 'halloween/cantando', 'halloween/durmiendo', 'halloween/hablando',
    'padoru', 'padoru/caras', 'padoru/cantando', 'padoru/durmiendo', 'padoru/hablando',
    'navidad', 'navidad/caras', 'navidad/cantando', 'navidad/durmiendo', 'navidad/hablando',
    'claude', 'claude/durmiendo', 'claude/cantando',
    # 06-11 (_antes_celular_completo): lo de uso más frecuente; el resto (personalidades, disfraces) lo pide al PC
    'claude', 'claude', 'playa',
    # 25-11 (app 1.19, antes_app119): Claude (su base, dormida y su disfraz propio de panadera); sus
    # personalidades y los demás disfraces los pide al PC como los de Claude/Claude
    'claude', 'claude/durmiendo', 'claude/panadera',
    # 25-11 (app 1.20, antes_claude_app): Claude (waifu): su base, dormida y cantando; personalidades y disfraces los
    # pide al PC (/chibi/img) como los de Claude
    'claude', 'claude/durmiendo', 'claude/cantando',
]
# 25-11: carpetas que NUNCA entran en la APK (aunque se use --todo): los cuadros de una canción son de
# otro artista (uso personal, solo los sirve el PC por /chibi/img, nunca se publican)
NUNCA = ('lalapipi_baile', 'lalapipi', 'originales')


def lista_png(todo):
    salida = []
    if todo:
        for raiz, dirs, archivos in os.walk(ORIGEN):
            dirs[:] = [d for d in dirs if d.lower() not in ('originales', 'tmp', 'pelo_largo')]
            for a in archivos:
                if a.lower().endswith('.png'):
                    salida.append(os.path.relpath(os.path.join(raiz, a), ORIGEN).replace('\\', '/'))
    else:
        for c in CARPETAS:
            d = os.path.join(ORIGEN, c)
            if not os.path.isdir(d):
                continue
            for a in os.listdir(d):
                if a.lower().endswith('.png') and os.path.isfile(os.path.join(d, a)):
                    salida.append((c + '/' if c else '') + a)
    salida = [n for n in salida if not any(p.lower() in NUNCA for p in n.split('/')[:-1])]
    return sorted(set(salida))


def convertir(ruta, ancho, calidad):
    im = Image.open(ruta).convert('RGBA')
    if im.width > ancho:
        im = im.resize((ancho, max(1, round(im.height * ancho / im.width))), Image.LANCZOS)
    b = io.BytesIO()
    im.save(b, 'WEBP', quality=calidad, method=4)    # method 6 = ~2x más lento por ~3 % menos peso
    return b.getvalue()


def _trabajo(t):
    n, ancho, calidad = t
    datos = convertir(os.path.join(ORIGEN, n), ancho, calidad)
    sal = os.path.join(NUEVO, n[:-4] + '.webp')
    os.makedirs(os.path.dirname(sal), exist_ok=True)
    with open(sal, 'wb') as f:
        f.write(datos)
    return len(datos)


NUCLEOS = max(1, (os.cpu_count() or 2) - 2)     # deja 2 núcleos libres para Claudia


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--simular', action='store_true', help='solo cuenta archivos y estima el peso (no escribe nada)')
    ap.add_argument('--ancho', type=int, default=360)
    ap.add_argument('--calidad', type=int, default=80)
    ap.add_argument('--todo', action='store_true', help='todas las carpetas (como convertir_chibi.py)')
    ap.add_argument('--muestra', type=int, default=25, help='imágenes de muestra para estimar en --simular')
    a = ap.parse_args()

    nombres = lista_png(a.todo)
    png_bytes = sum(os.path.getsize(os.path.join(ORIGEN, n)) for n in nombres)
    actual = 0
    if os.path.isdir(DESTINO):
        for r, _, fs in os.walk(DESTINO):
            actual += sum(os.path.getsize(os.path.join(r, f)) for f in fs)
    print(f'Imágenes elegidas: {len(nombres)} PNG ({png_bytes / 1048576:.1f} MB de PNG en Claudia)')
    print(f'assets\\chibi actual: {actual / 1048576:.1f} MB')

    if a.simular:
        random.seed(7)
        mu = random.sample(nombres, min(a.muestra, len(nombres))) if nombres else []
        t0 = time.time()
        pm = sum(os.path.getsize(os.path.join(ORIGEN, n)) for n in mu) or 1
        wm = sum(len(convertir(os.path.join(ORIGEN, n), a.ancho, a.calidad)) for n in mu)
        seg = (time.time() - t0) / max(1, len(mu))
        est = png_bytes * wm / pm
        print(f'Estimado WebP {a.ancho} px calidad {a.calidad}: {est / 1048576:.1f} MB '
              f'(muestra de {len(mu)}: {wm / max(1, len(mu)) / 1024:.0f} KB por imagen)')
        print(f'Tiempo estimado de conversión: {seg * len(nombres) / NUCLEOS / 60:.1f} min '
              f'({seg:.2f} s por imagen, {NUCLEOS} núcleos en paralelo)')
        print('SIMULACIÓN: no se escribió nada.')
        return 0

    if os.path.isdir(NUEVO):
        shutil.rmtree(NUEVO)
    total = 0
    t0 = time.time()
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(NUCLEOS) as ex:
        for i, tam in enumerate(ex.map(_trabajo, [(n, a.ancho, a.calidad) for n in nombres], chunksize=8), 1):
            total += tam
            if i % 100 == 0:
                print(f'  {i}/{len(nombres)} ({time.time() - t0:.0f} s)', flush=True)
    with open(os.path.join(NUEVO, 'indice.json'), 'w', encoding='utf-8') as f:
        json.dump(nombres, f, ensure_ascii=False)
    if '01_escuchando.png' not in nombres:
        print('FALTA 01_escuchando (la usa la alarma): no cambio nada.')
        return 1
    if os.path.isdir(DESTINO):
        resp = os.path.join(APP, 'respaldos', 'antes_chibi_liviano_' + time.strftime('%Y%m%d_%H%M'))
        os.makedirs(resp, exist_ok=True)
        shutil.move(DESTINO, os.path.join(resp, 'chibi'))
        print(f'Respaldo del chibi anterior: {resp}\\chibi')
    os.rename(NUEVO, DESTINO)
    print(f'{len(nombres)} imágenes, {total / 1048576:.1f} MB en {DESTINO} ({time.time() - t0:.0f} s)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
