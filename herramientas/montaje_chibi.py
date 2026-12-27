"""Junta varias imágenes chibi sobre un fondo de color (para revisarlas a ojo). Uso: montaje_chibi.py salida.png color img1 img2 ..."""
import sys
from PIL import Image, ImageDraw

salida, color, rutas = sys.argv[1], sys.argv[2], sys.argv[3:]
cols = min(6, len(rutas))
filas = (len(rutas) + cols - 1) // cols
T = 256
lienzo = Image.new('RGB', (cols * T, filas * (T + 16)), color)
d = ImageDraw.Draw(lienzo)
for i, r in enumerate(rutas):
    im = Image.open(r).convert('RGBA').resize((T, T), Image.LANCZOS)
    x, y = (i % cols) * T, (i // cols) * (T + 16)
    lienzo.paste(im, (x, y), im)
    d.rectangle((x, y, x + T - 1, y + T - 1), outline='#888')
    d.text((x + 4, y + T + 2), r.replace('\\', '/').split('/')[-1], fill='#000')
lienzo.save(salida)
