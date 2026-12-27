# -*- coding: utf-8 -*-
"""Comprueba que TODO compile: cada .py del proyecto (py_compile) y cada .js del avatar
(node --check, si node esta instalado).

Se saltan carpetas que no son codigo del programa: venv, __pycache__, respaldos,
pruebas/_tmp, node_modules.
"""
import os
import shutil
import subprocess
import sys
import unittest

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXCLUIR = ('venv', '__pycache__', 'node_modules', 'respaldos',
           os.path.join('pruebas', '_tmp'))


def _excluido(ruta):
    r = ruta.replace('/', os.sep)
    for x in EXCLUIR:
        if (os.sep + x + os.sep) in (os.sep + r + os.sep):
            return True
    return False


def _archivos(ext):
    out = []
    for raiz, dirs, archivos in os.walk(BASE):
        dirs[:] = [d for d in dirs if not _excluido(os.path.join(raiz, d))]
        for a in archivos:
            if a.lower().endswith(ext):
                out.append(os.path.join(raiz, a))
    return out


class CompilaTest(unittest.TestCase):
    def test_python_compila(self):
        malos = []
        for f in _archivos('.py'):
            r = subprocess.run([sys.executable, '-m', 'py_compile', f],
                               capture_output=True, text=True)
            if r.returncode != 0:
                malos.append((os.path.relpath(f, BASE), r.stderr.strip()[:200]))
        self.assertEqual(malos, [], 'no compilan:\n' + '\n'.join('%s: %s' % m for m in malos))

    def test_javascript_compila(self):
        node = shutil.which('node')
        if not node:
            self.skipTest('node no esta instalado')
        malos = []
        raiz_avatar = os.path.join(BASE, 'avatar3d')
        for a in os.listdir(raiz_avatar):
            if not a.lower().endswith('.js'):
                continue
            f = os.path.join(raiz_avatar, a)
            r = subprocess.run([node, '--check', f], capture_output=True, text=True)
            if r.returncode != 0:
                malos.append((a, (r.stderr or r.stdout).strip()[:200]))
        self.assertEqual(malos, [], 'no compilan:\n' + '\n'.join('%s: %s' % m for m in malos))


if __name__ == '__main__':
    unittest.main(verbosity=2)
