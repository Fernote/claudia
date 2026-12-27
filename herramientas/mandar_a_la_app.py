"""Deja un texto (con sus enlaces) en el BUZÓN de la app de Claude del celular (15-11; botón aparte desde 15-11 tarde).

Deja un .json en memoria\\buzon_celular\\; Claudia (si está abierto, config "buzon_celular") lo guarda en ~3 s en el
historial del buzón (últimos 50) y la app 1.11 lo muestra en su botón "Buzón" (con una notificación "Nuevo en el
buzón: <título>"). NO va a la conversación ni por Discord. Si la app no está conectada, lo verá al abrirla.
Los enlaces (URL http/https y enlaces markdown [título](url)) se sacan solos del texto y salen como botones.

Uso (desde la carpeta del proyecto):
 venv\\Scripts\\python.exe herramientas\\mandar_a_la_app.py "Pendientes de hoy: ... https://..."
 venv\\Scripts\\python.exe herramientas\\mandar_a_la_app.py --archivo informes\\pendientes.txt
 venv\\Scripts\\python.exe herramientas\\mandar_a_la_app.py "Título" --archivo lista.txt (título + archivo)
 --titulo "..." título que se ve en la lista del buzón (si no, la primera línea del texto)
 --sin-enlaces no saca botones de enlaces (el texto llega igual)
Máximo 20 KB por mensaje. No ejecuta nada: solo deja el texto.
"""
import argparse
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import buzon_celular  # noqa: E402
import mandar_celu    # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description='Deja un texto con enlaces en el buzón de la app de Claude del celular.')
    p.add_argument('texto', nargs='?', default='', help='texto a mandar')
    p.add_argument('--archivo', help='archivo de texto (UTF-8) a mandar (se suma después del texto)')
    p.add_argument('--titulo', help='título para la lista del buzón (si no, la primera línea del texto)')
    p.add_argument('--sin-enlaces', action='store_true', help='no sacar botones de enlaces')
    a = p.parse_args(argv)
    partes = [a.texto.strip()] if a.texto.strip() else []
    if a.archivo:
        if os.path.getsize(a.archivo) > buzon_celular.TAMANO_MAX:
            print('El archivo es muy grande (máx. %d KB).' % (buzon_celular.TAMANO_MAX // 1024))
            return 2
        with open(a.archivo, encoding='utf-8-sig') as f:
            partes.append(f.read().strip())
    texto = '\n\n'.join(x for x in partes if x)
    if not texto:
        print('No hay nada que mandar: pasa un texto o --archivo.')
        return 2
    mandar_celu.ENLACES_MAX = 50              # una lista de pendientes puede traer más de 10
    enlaces = [] if a.sin_enlaces else [{'titulo': e['texto'], 'url': e['url']}
                                         for e in mandar_celu.extraer_enlaces(texto)]
    try:
        ruta = buzon_celular.dejar(texto, enlaces, titulo=a.titulo)
    except buzon_celular.Rechazado as e:
        print('No lo dejé en el buzón: %s' % e)
        return 2
    print('Listo: dejé el mensaje en el buzón (%d letras, %d enlace(s)).' % (len(texto), len(enlaces)))
    print(ruta)
    print('Claudia lo guarda en el buzón de la app en unos segundos (botón "Buzón"; si la app no está conectada, '
          'lo verá al abrirla).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
