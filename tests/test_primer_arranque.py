# -*- coding: utf-8 -*-
"""Primer arranque con respuestas SIMULADAS (no toca el config.json real del proyecto).

Redirige primer_arranque.CONFIG a un archivo temporal, simula input() y getpass (PIN), corre
configurar() y revisa que la configuracion quede guardada como corresponde.

    venv\\Scripts\\python.exe -m unittest tests.test_primer_arranque -v
"""
import builtins
import contextlib
import io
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

import primer_arranque as pa


class PrimerArranqueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = os.path.join(self.tmp, 'config.json')
        self._o_conf, self._o_ej = pa.CONFIG, pa.EJEMPLO
        pa.CONFIG = self.cfg                                    # escribir en temporal, no en el real
        pa.EJEMPLO = os.path.join(BASE, 'config.ejemplo.json')

    def tearDown(self):
        pa.CONFIG, pa.EJEMPLO = self._o_conf, self._o_ej
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _correr(self, respuestas, pin=''):
        it = iter(respuestas)

        def fake_input(prompt=''):
            try:
                return next(it)
            except StopIteration:
                return ''                                       # resto: Enter (default)

        with mock.patch.object(builtins, 'input', fake_input), \
                mock.patch('getpass.getpass', return_value=pin):
            with contextlib.redirect_stdout(io.StringIO()):     # silenciar las preguntas por consola
                pa.configurar()
        self.assertTrue(os.path.isfile(self.cfg), 'no se escribio la configuracion')
        with open(self.cfg, encoding='utf-8') as f:
            return json.load(f)

    def test_defaults(self):
        d = self._correr([''] * 8)                              # todo Enter = valores por defecto
        self.assertTrue(d.get('primer_arranque_hecho'))
        self.assertEqual(d.get('idioma_interfaz'), 'en')
        self.assertEqual(d.get('motor_claude'), 'claude')
        self.assertEqual(d.get('voz_idioma'), 'ja')
        self.assertEqual(d.get('texto_idiomas'), 'es+en')
        self.assertEqual(d.get('pais'), 'CL')
        self.assertEqual(d.get('palabra_activacion'), 'claudia')

    def test_opencode_y_espanol(self):
        # 1) idioma=2 (es), 2) motor=2 (opencode) + modelo, 3) voz=2 (es), 4) texto es+ja, 5) pais ar, 6) palabra ana
        d = self._correr(['2', '2', 'mi-modelo', '2', 'es+ja', 'ar', 'ana'])
        self.assertEqual(d.get('idioma_interfaz'), 'es')
        self.assertEqual(d.get('motor_claude'), 'opencode')
        self.assertEqual(d.get('voz_idioma'), 'es')
        self.assertEqual(d.get('texto_idiomas'), 'es+ja')
        self.assertEqual(d.get('pais'), 'AR')
        self.assertEqual(d.get('palabra_activacion'), 'ana')
        self.assertTrue(d.get('primer_arranque_hecho'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
