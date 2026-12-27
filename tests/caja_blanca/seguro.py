# -*- coding: utf-8 -*-
"""Base segura de las pruebas de caja blanca: nada abre programas, sale a la red ni escribe fuera de temporales."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.dont_write_bytecode = True
BASE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if BASE not in sys.path:
    sys.path.insert(0, BASE)
AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:
    sys.path.insert(0, AQUI)


def _prohibido(*a, **k):
    raise AssertionError('la prueba intentó abrir un programa o salir a la red: %r' % (a[:1],))


class Seguro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='cb_')
        self.addCleanup(shutil.rmtree, self.tmp, True)
        for obj, nombre in ((subprocess, 'Popen'), (subprocess, 'run'), (os, 'system'), (os, 'startfile'),
                            (os, 'kill'), (socket, 'create_connection')):
            if hasattr(obj, nombre):
                self.parche(obj, nombre, _prohibido)

    def parche(self, obj, nombre, valor):
        p = mock.patch.object(obj, nombre, valor)
        p.start()
        self.addCleanup(p.stop)


class Guardia(Seguro):
    """guardia.py con permisos, registro y llave en una carpeta temporal."""

    def setUp(self):
        super().setUp()
        import guardia
        self.g = guardia
        self.parche(guardia, 'PERMISOS', os.path.join(self.tmp, 'permisos'))
        self.parche(guardia, 'LOG', os.path.join(self.tmp, 'guardia.log'))
        self.parche(guardia, '_clave_secreta', lambda: b'k' * 32)
        limpio = {k: v for k, v in os.environ.items() if not k.startswith(('CLAUDIA_', 'GUARDIA_'))}
        p = mock.patch.dict(os.environ, limpio, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def nivel(self, herramienta, entrada, cwd=None):
        c = self.g.clasificar(herramienta, entrada, cwd or BASE)
        return c['nivel'] if c else 'normal'

    def shell(self, orden, cwd=None):
        return self.nivel('Bash', {'command': orden}, cwd)
