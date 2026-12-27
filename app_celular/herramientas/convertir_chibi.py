# Convierte las imágenes chibi de Claudia (PNG hechos por el usuario) a WebP para meterlas dentro del APK.
# Origen: avatar3d\chibi\ (todas las subcarpetas salvo "originales", que son las hojas grandes
# sin recortar que chibi.js no usa). Nunca toca avatar3d\modelos ni archivos .vrm.
# Destino: assets\chibi\ con la misma estructura y nombres (.png -> .webp) + assets\chibi\indice.json.
# Uso: python herramientas\convertir_chibi.py
import json
import os
import sys

from PIL import Image

ORIGEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'avatar3d', 'chibi')
DESTINO = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'assets', 'chibi')
ANCHO_MAX = 512
CALIDAD = 85


def main():
    nombres = []
    total = 0
    for raiz, dirs, archivos in os.walk(ORIGEN):
        dirs[:] = [d for d in dirs if d.lower() != 'originales']
        for a in archivos:
            if not a.lower().endswith('.png'):
                continue
            ruta = os.path.join(raiz, a)
            rel = os.path.relpath(ruta, ORIGEN).replace('\\', '/')
            sal = os.path.join(DESTINO, rel[:-4] + '.webp')
            os.makedirs(os.path.dirname(sal), exist_ok=True)
            if not (os.path.exists(sal) and os.path.getmtime(sal) >= os.path.getmtime(ruta)):
                im = Image.open(ruta).convert('RGBA')
                if im.width > ANCHO_MAX:
                    im = im.resize((ANCHO_MAX, round(im.height * ANCHO_MAX / im.width)), Image.LANCZOS)
                im.save(sal, 'WEBP', quality=CALIDAD, method=6)
            total += os.path.getsize(sal)
            nombres.append(rel)
    nombres.sort()
    with open(os.path.join(DESTINO, 'indice.json'), 'w', encoding='utf-8') as f:
        json.dump(nombres, f, ensure_ascii=False)
    print(f'{len(nombres)} imágenes, {total / 1048576:.1f} MB en {DESTINO}')


if __name__ == '__main__':
    sys.exit(main())
