# -*- coding: utf-8 -*-
"""Carga un paquete de personaje REAL (Miku, de D:\\claude\\Claudia-dlc\\miku) copiado a una carpeta
personajes\\ temporal, usando personajes_paquetes.py.

Comprueba que se lee, se suma a PERSONAJES, su nombre ("miku") despierta y trae imagenes.
subprocess.run se simula (no se crea el enlace real con mklink, no se toca nada del sistema).

    venv\\Scripts\\python.exe -m unittest tests.test_paquete_miku -v
"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

import personajes_paquetes as pp

DLC_MIKU = r'D:\claude\Claudia-dlc\miku'


class MikuTest(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.base, 'personajes'))

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def _copiar_miku(self):
        if not os.path.isdir(DLC_MIKU):
            self.skipTest('no esta el DLC de miku en %s (se salta)' % DLC_MIKU)
        dst = os.path.join(self.base, 'personajes', 'miku')
        shutil.copytree(DLC_MIKU, dst)
        return dst

    def test_carga_paquete_miku(self):
        dst = self._copiar_miku()
        paquetes, errores = pp.leer_paquetes(self.base)
        self.assertEqual(errores, [])
        claves = {p['clave'] for p in paquetes}
        self.assertIn('miku', claves)

        P, N = {}, {}
        with mock.patch('subprocess.run', return_value=mock.Mock(returncode=0)):
            cargadas = pp.aplicar(P, N, {}, self.base)
        self.assertIn('miku', cargadas)
        self.assertIn('miku', P)
        self.assertIn('miku', N)
        self.assertTrue(N['miku'].match('miku'))
        self.assertTrue(pp._tiene_imagenes(os.path.join(dst, 'chibi')),
                        'el paquete deberia traer imagenes en chibi/')

    def test_personaje_json_valido(self):
        self._copiar_miku()
        with open(os.path.join(self.base, 'personajes', 'miku', 'personaje.json'), encoding='utf-8-sig') as f:
            d = json.load(f)
        self.assertEqual(str(d.get('despierta', '')).strip().lower(), 'miku')
        self.assertTrue(str(d.get('nombre') or '').strip())


if __name__ == '__main__':
    unittest.main(verbosity=2)
