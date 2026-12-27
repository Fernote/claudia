"""Respaldo del instalador: con algunas versiones de Node, Electron queda a medio descomprimir.
Descomprime el zip que npm ya descargo (no descarga nada por su cuenta)."""
import glob
import os
import sys
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ELECTRON = os.path.join(BASE, 'avatar3d', 'node_modules', 'electron')


def main():
    exe = os.path.join(ELECTRON, 'dist', 'electron.exe')
    if os.path.isfile(exe):
        return 0
    with open(os.path.join(ELECTRON, 'package.json'), encoding='utf-8') as f:
        import json
        version = json.load(f)['version']
    cache = os.path.join(os.environ.get('LOCALAPPDATA', ''), 'electron', 'Cache')
    zips = glob.glob(os.path.join(cache, '**', 'electron-v%s-win32-x64.zip' % version), recursive=True)
    if not zips:
        print('No encontre el zip de Electron. Instala Node.js LTS y repite el instalador.')
        return 1
    with zipfile.ZipFile(zips[0]) as z:
        z.extractall(os.path.join(ELECTRON, 'dist'))
    with open(os.path.join(ELECTRON, 'path.txt'), 'w', encoding='ascii') as f:
        f.write('electron.exe')
    print('Electron listo.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
