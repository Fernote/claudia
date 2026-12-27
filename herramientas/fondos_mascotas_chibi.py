"""25-11 (_antes_fondos): copia a la chibi los fondos y las mascotas nuevas hechas con ComfyUI.

Origen: la carpeta de proyectos\\herramientas_ia\\imagenes\\fondos_y_mas_20261125\\ (fondos\\*.png 1216x832 y mascotas\\*_sinfondo.png).
 - fondos -> avatar3d\\chibi\\fondos\\<nombre>.webp (640 px de ancho, calidad 80: ~30-60 KB c/u; carga perezosa)
 - mascotas -> avatar3d\\chibi\\mascotas\\<tipo>\\sentado.png y sentado_2.png (512x512, la figura abajo al centro,
 como las del gato/puerro; tipos nuevos "simples": una sola pose, entran a saltitos; ver avatar3d\\mascotas.js)
Uso: venv\\Scripts\\python.exe herramientas\\fondos_mascotas_chibi.py
"""
import os
import sys

from PIL import Image

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIGEN = os.path.join(os.path.dirname(BASE), 'herramientas_ia', 'imagenes', 'fondos_y_mas_20261125')
CHIBI = os.path.join(BASE, 'avatar3d', 'chibi')
# tipo -> (archivo de la variante 1, variante 2, tamaño máximo de la figura en px dentro de 512)
MASCOTAS = {'gatito': ('gatito_1', 'gatito_2', 400), 'conejo': ('conejito_1', 'conejito_2', 400),
            'zorro': ('zorrito_1', 'zorrito_2', 410), 'pajaro': ('pajarito_1', 'pajarito_2', 330)}


def fondos():
    dest = os.path.join(CHIBI, 'fondos')
    os.makedirs(dest, exist_ok=True)
    for f in sorted(os.listdir(os.path.join(ORIGEN, 'fondos'))):
        if not f.lower().endswith('.png'):
            continue
        im = Image.open(os.path.join(ORIGEN, 'fondos', f)).convert('RGB')
        w = 640
        im = im.resize((w, round(im.height * w / im.width)), Image.LANCZOS)
        sal = os.path.join(dest, f[:-4] + '.webp')
        im.save(sal, 'WEBP', quality=80, method=6)
        print('fondo', sal, os.path.getsize(sal) // 1024, 'KB')


def figura(ruta, maximo):
    im = Image.open(ruta).convert('RGBA')
    caja = im.split()[-1].point(lambda a: 255 if a > 20 else 0).getbbox()
    if caja:
        im = im.crop(caja)
    k = min(maximo / im.width, maximo / im.height)
    im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
    lienzo = Image.new('RGBA', (512, 512), (0, 0, 0, 0))
    lienzo.paste(im, ((512 - im.width) // 2, 508 - im.height), im)
    return lienzo


def mascotas():
    for tipo, (v1, v2, maximo) in MASCOTAS.items():
        dest = os.path.join(CHIBI, 'mascotas', tipo)
        os.makedirs(dest, exist_ok=True)
        for nombre, v in (('sentado', v1), ('sentado_2', v2)):
            sal = os.path.join(dest, nombre + '.png')
            figura(os.path.join(ORIGEN, 'mascotas', v + '_sinfondo.png'), maximo).save(sal, optimize=True)
            print('mascota', sal, os.path.getsize(sal) // 1024, 'KB')


if __name__ == '__main__':
    if not os.path.isdir(ORIGEN):
        sys.exit('No encuentro ' + ORIGEN)
    fondos()
    mascotas()
