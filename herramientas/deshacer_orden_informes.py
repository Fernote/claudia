r"""Deshace el orden de la carpeta informes del 26-11-2026.

Lee informes\orden_informes_20261126.json y devuelve cada archivo o carpeta movida a la raíz de informes\.
Solo mueve (no borra nada). Si un archivo ya está de vuelta, o en la raíz ya hay uno con ese nombre, lo salta y avisa.
Las carpetas de tema quedan; se quitan solo si quedaron vacías.
No devuelve los cambios de rutas en los documentos (CLAUDE.md, historial, LEEME, memorias): sus copias previas
están en respaldos\*_antes_orden_informes_20261126.*

Uso: venv\Scripts\python.exe herramientas\deshacer_orden_informes.py [--seco]
"""
import os, sys, json

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INF = os.path.join(BASE, 'informes')
REG = os.path.join(INF, 'orden_informes_20261126.json')


def main():
    seco = '--seco' in sys.argv
    reg = json.load(open(REG, encoding='utf-8'))
    vueltos, saltados = 0, []
    for m in reg.get('movidos', []):
        actual = os.path.join(INF, m['a'])
        original = os.path.join(INF, m['de'])
        if not os.path.exists(actual):
            saltados.append((m['a'], 'ya no está ahí'))
            continue
        if os.path.exists(original):
            saltados.append((m['de'], 'en la raíz ya hay uno con ese nombre'))
            continue
        if not seco:
            os.rename(actual, original)
        vueltos += 1
    for carp in reg.get('carpetas_creadas', []):
        p = os.path.join(INF, carp)
        if not seco and os.path.isdir(p) and not os.listdir(p):
            os.rmdir(p)
    print('%s %d de vuelta en informes\\' % ('Se devolverían' if seco else 'Devueltos', vueltos))
    for n, motivo in saltados:
        print('  saltado:', n, '-', motivo)


if __name__ == '__main__':
    main()
