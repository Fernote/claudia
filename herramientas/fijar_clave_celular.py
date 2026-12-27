"""Fija la "clave del celular" que levanta por 10 min los límites de las consolas desde la app (14-12).

La clave se pide con getpass (dos veces), NUNCA se imprime ni se registra y NO se guarda tal cual: solo su hash
PBKDF2-SHA256 con sal aleatoria (260000 iteraciones) en memoria\\clave_celular.bin, cifrado con secretos.py (DPAPI).
Mínimo 8 caracteres; se rechaza la clave '4261'. Después, en la app del celular, esa clave da un pase de 10 min.

Uso (desde la carpeta del proyecto): venv\\Scripts\\python.exe herramientas\\fijar_clave_celular.py
"""
import getpass
import os
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
sys.dont_write_bytecode = True
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass
import clave_celular  # noqa: E402


def main():
    print('Fijar la clave del celular (levanta 10 min los límites de las consolas desde la app).')
    print('La clave se guarda cifrada; nadie la puede volver a ver (ni yo).')
    try:
        clave = getpass.getpass('Clave nueva: ')
        clave2 = getpass.getpass('Repite la clave: ')
    except (KeyboardInterrupt, EOFError):
        print('\nCancelado: no se guardó nada.')
        return 1
    if clave != clave2:
        print('Las dos claves no coinciden. No se guardó nada.')
        return 1
    if len(clave) < clave_celular.MIN:
        print('Muy corta: mínimo %d caracteres. No se guardó nada.' % clave_celular.MIN)
        return 1
    if clave == clave_celular.PROHIBIDA:
        print('Esa clave está prohibida, elige otra. No se guardó nada.')
        return 1
    error = clave_celular.guardar(clave)
    if error:
        print(error + ' No se guardó nada.')
        return 1
    print('Listo: clave guardada cifrada en memoria\\clave_celular.bin. Ya sirve en la app del celular.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
