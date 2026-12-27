"""Variantes del dibujo que muestra la chibi al terminar de dibujar (12-11, idea 60 "Vida propia", _antes_vidachibi).

El usuario pidió que "dibuje bien": en vez de pedir imágenes nuevas, se toma vida_propia\\muestra_dibujo.png de cada
personaje y se pega en la hoja del cuaderno una mascota ya dibujada del proyecto (avatar3d\\chibi\\mascotas\\<tipo>\\).
Resultado: vida_propia\\muestra_dibujo_2.png ... _5.png (la original queda igual y sigue siendo la 1.ª opción).
La chibi (avatar3d\\actividades.js) elige al azar entre muestra_dibujo y sus variantes.

Uso (desde la carpeta del proyecto): venv\\Scripts\\python.exe herramientas\\dibujos_chibi.py [--ver]
 --ver arma tmp\\vida_chibi\\dibujos_montaje.png con todas para mirarlas.
Volver a correrlo reescribe las variantes (las originales nunca se tocan).
"""
import os
import sys

from PIL import Image, ImageFilter

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHIBI = os.path.join(BASE, 'avatar3d', 'chibi')

# caja de la hoja (x0, y0, x1, y1 en la imagen de 512x512) donde va el dibujo nuevo; se midió a ojo sobre cada
# muestra_dibujo.png (tmp\vida_chibi\cajas.png). Claude: solo la página derecha (la del corazón se queda).
CAJAS = {
    '': (194, 288, 328, 402),            # Claude normal (chibi\vida_propia\)
    'claude': (268, 250, 356, 345),
    'claude': (296, 292, 404, 386),
    'claude': (312, 292, 378, 376),
    'claude': (314, 258, 420, 384),      # 25-11 noche (_antes_claude_extras): hoja inclinada entre sus dos manos
}
VARIANTES = {
    '': [('gato', 'sentado'), ('puerro', 'feliz'), ('gato', 'dormido'), ('puerro', 'sentado')],
    'claude': [('dragon', 'feliz'), ('dragon', 'dormido'), ('gato', 'sentado'), ('dragon', 'sentado')],
    'claude': [('murcielago', 'feliz'), ('murcielago', 'dormido'), ('gato', 'sentado'), ('murcielago', 'sentado')],
    'claude': [('gato', 'sentado'), ('murcielago', 'feliz'), ('dragon', 'sentado'), ('gato', 'feliz')],
    # 25-11 noche: Claude (su muestra original ya es un gato naranjo): puerro, dragoncito, gato blanco dormido, zorrito
    'claude': [('puerro', 'feliz'), ('dragon', 'sentado'), ('gato', 'dormido'), ('zorro', 'sentado')],
}


def color_papel(im, caja):
    """Color del papel: mediana de los píxeles claros del borde de la caja."""
    x0, y0, x1, y1 = caja
    px = []
    for x in range(x0, x1):
        for y in (y0, y0 + 1, y1 - 2, y1 - 1):
            px.append(im.getpixel((x, y)))
    for y in range(y0, y1):
        for x in (x0, x0 + 1, x1 - 2, x1 - 1):
            px.append(im.getpixel((x, y)))
    claros = [p for p in px if p[3] > 200 and sum(p[:3]) > 600] or px
    med = lambda i: sorted(p[i] for p in claros)[len(claros) // 2]
    return (med(0), med(1), med(2), 255)


def figura(tipo, pose):
    ruta = os.path.join(CHIBI, 'mascotas', tipo, pose + '.png')
    im = Image.open(ruta).convert('RGBA')
    bb = im.getchannel('A').point(lambda a: 255 if a > 20 else 0).getbbox()
    return im.crop(bb) if bb else im


def variante(base, caja, tipo, pose):
    im = base.copy()
    x0, y0, x1, y1 = caja
    w, h = x1 - x0, y1 - y0
    papel = color_papel(im, caja)
    # hoja limpia con bordes difusos (se funde con el papel de la imagen)
    parche = Image.new('RGBA', (w, h), papel)
    m = Image.new('L', (w, h), 0)
    m.paste(255, (3, 3, w - 3, h - 3))
    m = m.filter(ImageFilter.GaussianBlur(2))
    im.paste(parche, (x0, y0), m)
    # la mascota "dibujada", centrada y un poco abajo
    f = figura(tipo, pose)
    k = min(w * 0.86 / f.width, h * 0.86 / f.height)
    f = f.resize((max(1, int(f.width * k)), max(1, int(f.height * k))), Image.LANCZOS)
    fx = x0 + (w - f.width) // 2
    fy = y0 + (h - f.height) // 2 + int(h * 0.03)
    im.alpha_composite(f, (fx, fy))
    return im


def generar(solo=None):
    """solo = lista de personajes ('claude', 'claude'... ; '' = Claude) o None = todos (25-11 noche)."""
    hechas = []
    for pj, caja in CAJAS.items():
        if solo and pj not in solo:
            continue
        carpeta = os.path.join(CHIBI, pj, 'vida_propia') if pj else os.path.join(CHIBI, 'vida_propia')
        orig = os.path.join(carpeta, 'muestra_dibujo.png')
        if not os.path.exists(orig):
            print('falta', orig)
            continue
        base = Image.open(orig).convert('RGBA')
        for i, (tipo, pose) in enumerate(VARIANTES[pj], start=2):
            try:
                out = variante(base, caja, tipo, pose)
            except FileNotFoundError:
                print('falta la mascota', tipo, pose)
                continue
            destino = os.path.join(carpeta, 'muestra_dibujo_%d.png' % i)
            out.save(destino)
            hechas.append(destino)
    return hechas


def montaje(rutas):
    if not rutas:
        return
    lado = 256
    cols = 5
    filas = (len(rutas) + cols - 1) // cols
    hoja = Image.new('RGBA', (cols * lado, filas * lado), (70, 70, 70, 255))
    for i, r in enumerate(rutas):
        im = Image.open(r).convert('RGBA').resize((lado, lado), Image.LANCZOS)
        hoja.alpha_composite(im, ((i % cols) * lado, (i // cols) * lado))
    os.makedirs(os.path.join(BASE, 'tmp', 'vida_chibi'), exist_ok=True)
    hoja.save(os.path.join(BASE, 'tmp', 'vida_chibi', 'dibujos_montaje.png'))


if __name__ == '__main__':
    r = generar([a for a in sys.argv[1:] if a in CAJAS] or None)   # ej. "dibujos_chibi.py claude --ver"
    print('variantes:', len(r))
    if '--ver' in sys.argv:
        montaje(r)
